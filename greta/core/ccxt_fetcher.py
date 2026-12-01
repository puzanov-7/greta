#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — GRETA Unified Data Fetcher v4.1 – УНИВЕРСАЛЬНЫЙ ЗАГРУЗЧИК С ПАГИНАЦИЕЙ
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
"""
GRETA Unified Data Fetcher v4.1 – УНИВЕРСАЛЬНЫЙ ЗАГРУЗЧИК С ПАГИНАЦИЕЙ
================================================================================
Единый интерфейс для получения OHLCV данных и текущих цен с Binance.
Поддерживает все торговые пары и таймфреймы, использует CCXT с rate limiting.
Добавлена пагинация для загрузки больших объёмов исторических данных.

ИЗМЕНЕНИЯ v4.1 (2026-08-16):
- Добавлена пагинация в fetch_historical: автоматическая дозагрузка по 1000 свечей
- Добавлен параметр since для загрузки с определённой даты
- Добавлен вспомогательный метод _fetch_single
- Добавлены задержки между запросами для соблюдения rate limit
- Улучшена обработка ошибок при пагинации

ИСПРАВЛЕНИЕ (2026-09-02):
- В fetch_historical добавлена проверка limit на None. Если limit равен None или <=0,
  устанавливается значение по умолчанию 1000. Это предотвращает TypeError
  при сравнении None <= max_per_request.
================================================================================
"""

import logging
import time
import threading
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Callable

import ccxt
import pandas as pd

logger = logging.getLogger(__name__)


# ============================================================================
# ИСКЛЮЧЕНИЯ
# ============================================================================

class NoDataError(Exception):
    """Исключение при отсутствии данных."""
    pass


class SourceUnavailableError(Exception):
    """Исключение при недоступности источника."""
    pass


def _timeframe_to_ms(timeframe: str) -> int:
    """Переводит таймфрейм (например, '1h') в миллисекунды."""
    units = {'m': 60 * 1000, 'h': 60 * 60 * 1000, 'd': 24 * 60 * 60 * 1000,
             'w': 7 * 24 * 60 * 60 * 1000}
    tf = timeframe.strip().lower()
    if not tf:
        return 60 * 60 * 1000
    unit = tf[-1]
    num = tf[:-1]
    try:
        n = int(num) if num else 1
    except ValueError:
        n = 1
    return n * units.get(unit, 60 * 60 * 1000)


# ============================================================================
# ОСНОВНОЙ КЛАСС
# ============================================================================

class UnifiedDataFetcher:
    """
    Универсальный загрузчик данных с Binance через CCXT.
    Потокобезопасен, кэширует последние цены.
    """

    _instance: Optional['UnifiedDataFetcher'] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls) -> 'UnifiedDataFetcher':
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        # Инициализация CCXT для Binance (спот)
        self._exchange = ccxt.binance({
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        })
        # load_markets может быть медленным/недоступен; не роняем инициализацию,
        # для обычных спотовых тикеров ccxt сам подтянет рынок лениво.
        try:
            self._exchange.load_markets()
        except Exception as e:
            logger.warning(f"Binance load_markets failed (lazy mode): {e}")

        # Максимальное количество свечей за один запрос (Binance)
        self._max_per_request = 1000

        # Кэш текущих цен
        self._price_cache: Dict[str, float] = {}
        self._price_cache_time: Dict[str, float] = {}
        self._price_cache_ttl: int = 5  # секунд

        # Хранилище подписок (заглушка для обратной совместимости)
        self._subscriptions: Dict[str, List[Callable]] = {}

        logger.info("UnifiedDataFetcher v4.1 initialized (Binance spot, pagination support)")

    # ========================================================================
    # ОСНОВНЫЕ МЕТОДЫ
    # ========================================================================

    def _fetch_single(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 1000,
        since: Optional[int] = None,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """
        Выполняет один запрос к бирже и возвращает DataFrame.
        Используется внутри fetch_historical для пагинации.
        """
        timeframe_map = {
            '1m': '1m', '5m': '5m', '15m': '15m', '30m': '30m',
            '1h': '1h', '2h': '2h', '4h': '4h', '6h': '6h',
            '8h': '8h', '12h': '12h', '1d': '1d', '1w': '1w'
        }
        ccxt_tf = timeframe_map.get(timeframe, '1h')

        try:
            ohlcv = self._exchange.fetch_ohlcv(
                symbol,
                ccxt_tf,
                since=since,   # в миллисекундах (int)
                limit=limit
            )
            if not ohlcv:
                return pd.DataFrame()

            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
            df.set_index('timestamp', inplace=True)
            df = df.astype(float)
            logger.debug(f"Загружено {len(df)} свечей для {symbol} {timeframe} (since={since}, limit={limit})")
            return df
        except Exception as e:
            logger.error(f"Ошибка загрузки данных для {symbol} {timeframe} (since={since}): {e}")
            return pd.DataFrame()

    def fetch_historical(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 1000,
        since: Optional[datetime] = None,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """
        Загружает исторические OHLCV данные с Binance с поддержкой пагинации.
        Если запрашиваемый limit превышает максимальный размер одного запроса,
        выполняет несколько запросов, начиная с указанной даты (since) или с конца.

        ИСПРАВЛЕНИЕ: добавлена проверка limit на None. Если limit равен None или <= 0,
        устанавливается значение по умолчанию 1000.

        Args:
            symbol: Торговая пара (например, 'BTCUSDT', 'XAUUSDT' или 'XAUTUSDT')
            timeframe: Таймфрейм ('1m', '5m', '1h', '1d' и т.д.)
            limit: Желаемое количество свечей (может быть больше 1000)
            since: Начальная дата (datetime) – если указана, загружает данные с этой даты
            force_refresh: Игнорировать внутренний кэш (здесь не используется)

        Returns:
            pd.DataFrame с колонками open, high, low, close, volume и индексом timestamp (UTC)
        """
        # ====================================================================
        # ИСПРАВЛЕНИЕ: защита от None и неположительных значений
        # ====================================================================
        if limit is None or limit <= 0:
            limit = 1000
            logger.debug(f"limit was None or <=0, set to default {limit}")

        max_per_request = self._max_per_request

        # Преобразуем since в миллисекунды для CCXT
        since_ts = None
        if since is not None:
            # Приводим к UTC
            if since.tzinfo is None:
                since = since.replace(tzinfo=timezone.utc)
            else:
                since = since.astimezone(timezone.utc)
            since_ts = int(since.timestamp() * 1000)

        # Если запрашиваемый лимит не превышает максимальный, делаем один запрос
        if limit <= max_per_request:
            df = self._fetch_single(symbol, timeframe, limit, since_ts)
            return df

        # Пагинация. Используем свойство fetch_ohlcv: при `since` биржа
        # отдаёт `limit` свечей, начиная с `since` и далее вперёд.
        #
        # Случай A — задан since: движемся вперёд от since, перешагивая через
        # последний таймстамп предыдущего чанка.
        #
        # Случай B — since не задан (нужны самые последние `limit` свечей):
        # сначала берём свежайший чанк, затем отступаем назад целыми
        # интервалами и фильтруем всё, что старше уже собранного диапазона.
        dfs = []
        remaining = limit
        current_since = since_ts
        candle_ms = _timeframe_to_ms(timeframe)
        backward = since_ts is None
        oldest_collected_ms: Optional[int] = None

        while remaining > 0:
            chunk = min(max_per_request, remaining)
            df_chunk = self._fetch_single(symbol, timeframe, chunk, current_since)
            if df_chunk.empty:
                logger.debug(f"Достигнут конец истории для {symbol} {timeframe} (загружено {len(dfs)} чанков)")
                break

            if backward:
                # Оставляем только свечи, лежащие до уже собранного (более
                # свежего) окна — CCXT может возвращать перекрытие.
                if oldest_collected_ms is not None:
                    df_chunk = df_chunk[df_chunk.index < pd.to_datetime(
                        oldest_collected_ms, unit='ms', utc=True)]
                if df_chunk.empty:
                    break
                dfs.append(df_chunk)
                first_timestamp = df_chunk.index[0]
                oldest_collected_ms = int(first_timestamp.timestamp() * 1000)
                # Отступаем назад на целый блок свечей.
                current_since = oldest_collected_ms - chunk * candle_ms
            else:
                dfs.append(df_chunk)
                last_timestamp = df_chunk.index[-1]
                last_ts_ms = int(last_timestamp.timestamp() * 1000)
                # +1 мс, чтобы не дублировать последнюю свечу.
                current_since = last_ts_ms + 1

            remaining -= chunk

            # Задержка между запросами для соблюдения rate limit (0.5 секунды)
            if remaining > 0:
                time.sleep(0.5)

        if not dfs:
            logger.warning(f"Не удалось загрузить данные для {symbol} {timeframe} (пустые ответы)")
            return pd.DataFrame()

        # Объединяем все чанки, удаляем дубликаты по индексу и сортируем
        combined = pd.concat(dfs).sort_index()
        combined = combined[~combined.index.duplicated(keep='last')]

        logger.info(f"Загружено {len(combined)} свечей для {symbol} {timeframe} (пагинация, {len(dfs)} запросов)")
        return combined

    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Возвращает текущую цену символа (с кэшированием на 5 секунд).

        Args:
            symbol: Торговая пара

        Returns:
            float: Текущая цена или None
        """
        # Проверяем кэш
        now = time.time()
        if symbol in self._price_cache and (now - self._price_cache_time.get(symbol, 0)) < self._price_cache_ttl:
            return self._price_cache[symbol]

        try:
            ticker = self._exchange.fetch_ticker(symbol)
            price = ticker.get('last')
            if price is not None:
                self._price_cache[symbol] = float(price)
                self._price_cache_time[symbol] = now
                return price
        except Exception as e:
            logger.warning(f"Не удалось получить цену для {symbol}: {e}")
        return None

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """
        Возвращает полную информацию о тикере.

        Args:
            symbol: Торговая пара

        Returns:
            Dict: Словарь с полями last, high, low, baseVolume, percentage
        """
        try:
            ticker = self._exchange.fetch_ticker(symbol)
            return {
                'symbol': symbol,
                'last': float(ticker.get('last', 0.0)),
                'high': float(ticker.get('high', 0.0)),
                'low': float(ticker.get('low', 0.0)),
                'baseVolume': float(ticker.get('baseVolume', 0.0)),
                'percentage': float(ticker.get('percentage', 0.0)),
            }
        except Exception as e:
            logger.warning(f"Не удалось получить ticker для {symbol}: {e}")
            return {
                'symbol': symbol,
                'last': 0.0,
                'high': 0.0,
                'low': 0.0,
                'baseVolume': 0.0,
                'percentage': 0.0,
            }

    def subscribe_ticker(self, symbol: str, callback: Callable) -> None:
        """
        Заглушка для подписки на обновления тикера.
        В реальности можно использовать WebSocket, но здесь оставляем как заглушку.
        """
        if symbol not in self._subscriptions:
            self._subscriptions[symbol] = []
        self._subscriptions[symbol].append(callback)
        logger.debug(f"Подписка на тикер {symbol} добавлена (заглушка)")

    def get_available_symbols(self) -> List[str]:
        """Возвращает список доступных торговых пар (заглушка)."""
        return ['XAUUSDT', 'BTCUSDT']

    def get_source_status(self) -> Dict[str, Any]:
        """Возвращает статус источника данных."""
        return {
            'binance': {
                'available': True,
                'exchange': 'binance',
                'rate_limit': self._exchange.rateLimit,
                'max_per_request': self._max_per_request,
            }
        }


# ============================================================================
# ОБРАТНАЯ СОВМЕСТИМОСТЬ (FinamDataFetcher, FinamDataFetcher, get_unified_fetcher)
# ============================================================================

# Для обратной совместимости с кодом, который ожидает классы FinamDataFetcher
# используем алиасы
FinamDataFetcher = UnifiedDataFetcher
# Второй алиас (чтобы избежать ошибок, но это некрасиво)
# Лучше экспортировать UnifiedDataFetcher как FinamDataFetcher


class FinamDataFetcherAlias(UnifiedDataFetcher):
    """Алиас для обратной совместимости."""
    pass


# Экспортируем функции синглтонов
_gold_fetcher: Optional[UnifiedDataFetcher] = None
_unified_fetcher: Optional[UnifiedDataFetcher] = None


def get_gold_fetcher() -> UnifiedDataFetcher:
    """Возвращает экземпляр для золота (тот же универсальный)."""
    return get_unified_fetcher()


def get_unified_fetcher() -> UnifiedDataFetcher:
    """Возвращает глобальный экземпляр UnifiedDataFetcher."""
    global _unified_fetcher
    if _unified_fetcher is None:
        _unified_fetcher = UnifiedDataFetcher()
    return _unified_fetcher


def get_source_status() -> Dict[str, Any]:
    """Возвращает статус источника данных."""
    return get_unified_fetcher().get_source_status()


# ============================================================================
# ЭКСПОРТ
# ============================================================================

__all__ = [
    'UnifiedDataFetcher',
    'FinamDataFetcher',      # алиас
    'NoDataError',
    'SourceUnavailableError',
    'get_unified_fetcher',
    'get_gold_fetcher',
    'get_source_status',
]