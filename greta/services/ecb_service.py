#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — GRETA ECB Service – экономический календарь и макроданные из Европейского центробанка
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e

# ============================================================================
# УСТАНОВКА ПУТИ ДЛЯ ИМПОРТА config.py
# ============================================================================
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.absolute()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

"""
GRETA ECB Service – экономический календарь и макроданные из Европейского центробанка
================================================================================
Использует публичный API ECB (без ключа).
Предоставляет:
- Исторические события (последние 3 месяца) с фактическими значениями
- Будущие даты публикаций на месяц вперёд (на основе расписания)
- Текущие макропоказатели (EUR/USD, HICP, M3, EURIBOR, EURO STOXX)

ИЗМЕНЕНИЯ v2.1:
- Добавлены повторные попытки при сетевых сбоях
- Таймауты и количество попыток загружаются из config.py (MACRO_API_TIMEOUT, MACRO_MAX_RETRIES)
- TTL кэша загружается из config.py (ECB_CACHE_TTL)
- Улучшена обработка ошибок и логирование

================================================================================
"""

import requests
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import calendar

# Импорт конфигурации
try:
    from config import MACRO_API_TIMEOUT, MACRO_MAX_RETRIES, ECB_CACHE_TTL
except ImportError:
    # Значения по умолчанию, если config не загружен
    MACRO_API_TIMEOUT = 30
    MACRO_MAX_RETRIES = 3
    ECB_CACHE_TTL = 3600
    logging.warning("config.py not found, using fallback ECB settings")

logger = logging.getLogger(__name__)

ECB_API_BASE = "https://data-api.ecb.europa.eu/service/data"

# Конфигурация рядов с указанием типа обновления и дня публикации
ECB_SERIES = {
    "EUR_USD": {
        "key": "EXR/D.USD.EUR.SP00.A",
        "name": "EUR/USD курс (спот)",
        "importance": 3,
        "unit": "USD",
        "frequency": "daily",
        "publication_day": None,
    },
    "HICP": {
        "key": "ICP/M.U2.N.000000.4.ANR",
        "name": "Гармонизированный ИПЦ (еврозона, г/г)",
        "importance": 3,
        "unit": "%",
        "frequency": "monthly",
        "publication_day": 20,
    },
    "M3": {
        "key": "BSI/M.U2.N.A.M30.X.1.Z0Z",
        "name": "Денежный агрегат M3 (еврозона, г/г)",
        "importance": 2,
        "unit": "%",
        "frequency": "monthly",
        "publication_day": 25,
    },
    "EURIBOR_3M": {
        "key": "IRS/M.U2.EUR.IR3TIB3M.CI.LE",
        "name": "EURIBOR 3 месяца",
        "importance": 2,
        "unit": "%",
        "frequency": "daily",
        "publication_day": None,
    },
    "EURO_STOXX": {
        "key": "SEC/ESTOXX.50.PS",
        "name": "EURO STOXX 50 (индекс)",
        "importance": 1,
        "unit": "пункты",
        "frequency": "daily",
        "publication_day": None,
    },
}


def parse_ecb_date(date_str: str) -> Optional[datetime]:
    """Парсит дату в формате ECB (YYYY-MM-DD или YYYY-MM)"""
    if not date_str:
        return None
    try:
        if len(date_str) == 10:  # YYYY-MM-DD
            return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        elif len(date_str) == 7:  # YYYY-MM
            # Приводим к первому числу месяца для визуализации
            return datetime.strptime(date_str, "%Y-%m").replace(day=1, tzinfo=timezone.utc)
        else:
            return None
    except ValueError:
        return None


def next_weekday(d: datetime, weekday: int) -> datetime:
    """Возвращает следующий заданный день недели (пн=0, вс=6)"""
    days_ahead = weekday - d.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return d + timedelta(days=days_ahead)


@dataclass
class ECBSeries:
    series_key: str
    name: str
    importance: int
    unit: str
    frequency: str
    publication_day: Optional[int]
    last_value: Optional[float] = None
    last_date: Optional[datetime] = None
    previous_value: Optional[float] = None
    previous_date: Optional[datetime] = None
    history: List[Tuple[datetime, float]] = None  # список (дата, значение) за последние 3 месяца
    error: Optional[str] = None

    def __post_init__(self):
        if self.history is None:
            self.history = []

    def to_historical_events(self) -> List[Dict]:
        """
        Преобразует исторические данные в список событий для календаря.
        Возвращает все точки за последние 3 месяца с фактическими значениями.
        """
        events = []
        # Сортируем по дате (сначала новые)
        sorted_history = sorted(self.history, key=lambda x: x[0], reverse=True)
        for dt, val in sorted_history:
            events.append({
                "date": dt.strftime("%Y-%m-%d"),
                "event_name": f"{self.name} (факт)",
                "importance": self.importance,
                "actual": val,
                "consensus": None,
                "prior": None,
                "unit": self.unit,
                "source": "ECB",
                "type": "historical",
            })
        return events

    def get_next_publication_date(self, from_date: Optional[datetime] = None) -> Optional[datetime]:
        """
        Возвращает ожидаемую дату следующей публикации на основе расписания.
        """
        if self.frequency == "daily":
            # Для ежедневных рядов следующая дата = завтра (или сегодня, если ещё не вышло)
            if from_date is None:
                from_date = datetime.now(timezone.utc)
            return (from_date + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        elif self.frequency == "monthly" and self.publication_day is not None:
            if from_date is None:
                from_date = datetime.now(timezone.utc)
            # Следующий месяц после from_date
            year = from_date.year
            month = from_date.month
            # Если текущий день >= publication_day, то публикация была в этом месяце, следующая в следующем
            if from_date.day >= self.publication_day:
                month += 1
                if month > 12:
                    month = 1
                    year += 1
            # Берём publication_day следующего месяца
            try:
                pub_date = datetime(year, month, self.publication_day, tzinfo=timezone.utc)
            except ValueError:
                # Если день не существует (например, 31 февраля), берём последний день месяца
                last_day = calendar.monthrange(year, month)[1]
                pub_date = datetime(year, month, last_day, tzinfo=timezone.utc)
            # Если выпадает на выходной, переносим на следующий понедельник
            if pub_date.weekday() >= 5:  # суббота или воскресенье
                pub_date = next_weekday(pub_date, 0)  # понедельник
            return pub_date
        else:
            return None

    def to_future_event(self) -> Optional[Dict]:
        """
        Генерирует будущее событие (без фактического значения).
        """
        next_date = self.get_next_publication_date()
        if next_date is None:
            return None
        return {
            "date": next_date.strftime("%Y-%m-%d"),
            "event_name": f"{self.name} (ожидается)",
            "importance": self.importance,
            "actual": None,
            "consensus": None,
            "prior": None,
            "unit": self.unit,
            "source": "ECB",
            "type": "future",
        }


class ECBService:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "GRETA Trading System/1.0",
            "Accept": "text/csv",
        })
        self._cache: Dict[str, Tuple[ECBSeries, datetime]] = {}
        # Используем конфигурационный TTL
        self._cache_ttl = ECB_CACHE_TTL
        self._timeout = MACRO_API_TIMEOUT
        self._max_retries = MACRO_MAX_RETRIES
        logger.info(f"ECBService инициализирован (таймаут={self._timeout}с, retries={self._max_retries}, cache_ttl={self._cache_ttl}с)")

    def _request_with_retry(self, url: str, params: Optional[Dict] = None,
                           method: str = 'GET', timeout: Optional[int] = None) -> Optional[requests.Response]:
        """
        Выполняет HTTP-запрос с повторными попытками при сбоях.
        """
        if timeout is None:
            timeout = self._timeout

        last_exception = None
        for attempt in range(self._max_retries):
            try:
                if method.upper() == 'GET':
                    resp = self.session.get(url, params=params, timeout=timeout)
                elif method.upper() == 'POST':
                    resp = self.session.post(url, data=params, timeout=timeout)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")
                resp.raise_for_status()
                return resp
            except requests.exceptions.Timeout as e:
                last_exception = e
                logger.warning(
                    f"Timeout on attempt {attempt+1}/{self._max_retries} for {url}: {e}"
                )
                if attempt < self._max_retries - 1:
                    time.sleep(2 ** attempt)
                continue
            except requests.exceptions.RequestException as e:
                last_exception = e
                logger.warning(
                    f"Request error on attempt {attempt+1}/{self._max_retries} for {url}: {e}"
                )
                if attempt < self._max_retries - 1:
                    time.sleep(1)
                continue
        logger.error(f"All {self._max_retries} attempts failed for {url}: {last_exception}")
        return None

    def _get_cached(self, key: str) -> Optional[ECBSeries]:
        if key in self._cache:
            data, timestamp = self._cache[key]
            if (datetime.now(timezone.utc) - timestamp).total_seconds() < self._cache_ttl:
                return data
        return None

    def _set_cache(self, key: str, series: ECBSeries) -> None:
        self._cache[key] = (series, datetime.now(timezone.utc))

    def fetch_series(self, series_key: str) -> Optional[ECBSeries]:
        """
        Запрашивает временной ряд из ECB, возвращает объект ECBSeries
        с историей за последние 3 месяца (до ~90 дней).
        """
        cache_key = f"ecb_{series_key}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        # Запрашиваем данные за последние 4 месяца, чтобы точно покрыть 3 месяца
        start_date = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%d")
        url = f"{ECB_API_BASE}/{series_key}"
        params = {
            "format": "csvdata",
            "startPeriod": start_date,
            "endPeriod": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        }

        resp = self._request_with_retry(url, params=params, timeout=self._timeout)
        if resp is None:
            logger.warning(f"Не удалось получить ряд {series_key} после всех попыток")
            return None

        try:
            lines = resp.text.strip().split("\n")
            if len(lines) < 2:
                raise ValueError("Нет данных")

            header = lines[0].split(",")
            try:
                time_idx = header.index("TIME_PERIOD")
                value_idx = header.index("OBS_VALUE")
            except ValueError:
                raise ValueError("Не найдены колонки TIME_PERIOD или OBS_VALUE")

            # Парсим все строки
            rows = []
            for line in lines[1:]:
                cols = line.split(",")
                if len(cols) <= max(time_idx, value_idx):
                    continue
                date_str = cols[time_idx].strip()
                value_str = cols[value_idx].strip()
                if not date_str or not value_str:
                    continue
                dt = parse_ecb_date(date_str)
                if dt is None:
                    continue
                try:
                    val = float(value_str)
                except ValueError:
                    continue
                rows.append((dt, val))

            if len(rows) == 0:
                raise ValueError("Нет валидных наблюдений")

            # Сортируем по дате (старые -> новые)
            rows.sort(key=lambda x: x[0])

            # Берём последние 3 месяца (~90 дней)
            cutoff = datetime.now(timezone.utc) - timedelta(days=90)
            history = [(dt, val) for dt, val in rows if dt >= cutoff]
            if not history:
                # Если данных меньше 3 месяцев, берём всё что есть
                history = rows[-30:] if len(rows) >= 30 else rows

            # Последнее и предыдущее значения
            last_dt, last_val = history[-1] if history else (None, None)
            prev_dt, prev_val = history[-2] if len(history) >= 2 else (None, None)

            # Получаем информацию о ряде из конфигурации
            series_info = ECB_SERIES.get(series_key.replace("/", "_"), {})
            name = series_info.get("name", series_key)
            importance = series_info.get("importance", 1)
            unit = series_info.get("unit", "")
            frequency = series_info.get("frequency", "unknown")
            pub_day = series_info.get("publication_day", None)

            result = ECBSeries(
                series_key=series_key,
                name=name,
                importance=importance,
                unit=unit,
                frequency=frequency,
                publication_day=pub_day,
                last_value=last_val,
                last_date=last_dt,
                previous_value=prev_val,
                previous_date=prev_dt,
                history=history,
            )
            self._set_cache(cache_key, result)
            return result

        except Exception as e:
            logger.warning(f"Ошибка парсинга ответа ECB для {series_key}: {e}")
            return None

    def get_calendar_events(self) -> List[Dict]:
        """
        Возвращает список событий:
        - исторические (фактические значения) за последние 3 месяца
        - будущие даты публикаций на месяц вперёд
        """
        events = []
        for key, info in ECB_SERIES.items():
            series = self.fetch_series(info["key"])
            if series is None:
                continue

            # Исторические события (все точки за 3 месяца)
            hist_events = series.to_historical_events()
            events.extend(hist_events)

            # Будущее событие (одно на ряд)
            future = series.to_future_event()
            if future:
                events.append(future)

        # Сортируем по дате (сначала новые)
        events.sort(key=lambda x: x["date"], reverse=True)
        return events

    def get_macro_data(self) -> Dict[str, Optional[float]]:
        """Возвращает словарь с текущими значениями."""
        result = {}
        for key, info in ECB_SERIES.items():
            series = self.fetch_series(info["key"])
            if series and series.last_value is not None:
                short_name = key.lower()
                result[short_name] = series.last_value
        return result

    def clear_cache(self) -> None:
        self._cache.clear()
        logger.info("Кэш ECB очищен")


# Синглтон
_ecb_service = None
_ecb_lock = __import__('threading').Lock()

def get_ecb_service() -> ECBService:
    global _ecb_service
    if _ecb_service is None:
        with _ecb_lock:
            if _ecb_service is None:
                _ecb_service = ECBService()
    return _ecb_service