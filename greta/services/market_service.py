#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — Сервис рыночных данных: OHLCV, текущая цена, индикаторы
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e

# ============================================================================
# УСТАНОВКА ПУТИ ДЛЯ ИМПОРТА config.py
# ============================================================================
import os
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.absolute()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

"""
GRETA Market Service v8.4 – ХРАНЕНИЕ ВСЕХ ДАННЫХ В DATASTORE
================================================================================
Сервис для управления рыночными данными (OHLCV) с поддержкой:
- Загрузки исторических данных из Binance (через XAUTUSDT для золота)
- Инкрементального обновления с динамическим порогом свежести для каждого таймфрейма
- Хранения данных в SQLite (основная БД) и DataStore (кэш)
- Предзагрузки всех таймфреймов при старте
- WebSocket ОТКЛЮЧЁН – обновление цены происходит через polling (запросы к API)
- Дозагрузки данных при прокрутке графика (параметр since в get_historical_data)
- ИНВАЛИДАЦИИ КЭША ИНДИКАТОРОВ ПРИ ОБНОВЛЕНИИ ДАННЫХ
- ОБЪЕДИНЕНИЕ данных в DataStore при сохранении
- УДАЛЕНИЕ дубликатов индекса и сортировка
- НОВОЕ v8.4: prepare_market_data теперь загружает ВСЕ доступные данные (limit=None)
  вместо ограничения 1000 свечами. Это гарантирует, что прогнозы будут обновляться
  корректно даже когда last_index превышает 1000.
================================================================================
"""

import logging
import threading
import time
import sqlite3
import json
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Any, List, Tuple, Union
import pandas as pd
import numpy as np

# Импорт конфигурации
try:
    from config import (
        DATA_DIR,
        TRADING_PAIRS,
        TIMEFRAMES,
        DEFAULT_SYMBOL,
        DEFAULT_TIMEFRAME,
        MIN_CANDLES_IN_CACHE,
        BTC_HISTORY_LIMIT,
        REQUEST_SLEEP_INTERVAL,
        MAX_RETRIES_ON_RATE_LIMIT,
        HISTORY_PRELOAD_LIMIT,
        UPDATE_INTERVAL_PRICE,
        DISPLAY_LIMITS,
    )
except ImportError:
    DATA_DIR = PROJECT_ROOT / "greta_data"
    TRADING_PAIRS = ['XAUUSDT', 'BTCUSDT']
    TIMEFRAMES = ['1m', '5m', '15m', '30m', '1h', '2h', '4h', '6h', '8h', '12h', '1d', '1w']
    DEFAULT_SYMBOL = 'XAUUSDT'
    DEFAULT_TIMEFRAME = '1m'
    MIN_CANDLES_IN_CACHE = 10
    BTC_HISTORY_LIMIT = 30000
    REQUEST_SLEEP_INTERVAL = 0.6
    MAX_RETRIES_ON_RATE_LIMIT = 5
    HISTORY_PRELOAD_LIMIT = 10000
    UPDATE_INTERVAL_PRICE = 60
    DISPLAY_LIMITS = {}
    logging.warning("config.py not found, using fallback constants")

# Фиксированное окно свечей для графика (chart_data не растёт бесконечно)
CHART_DISPLAY_FALLBACK = 1500


def _chart_window(timeframe: Optional[str]) -> int:
    """Окно свечей для сериализации графика. DISPLAY_LIMITS из config (или пустой fallback)."""
    return int(DISPLAY_LIMITS.get(timeframe, CHART_DISPLAY_FALLBACK) or CHART_DISPLAY_FALLBACK)


# Импорт зависимостей – ИСПРАВЛЕНО: прямое указание модулей для избежания циклических импортов
try:
    from core.db_pool import get_db_pool, DatabasePool
    from core.singletons import get_data_store, DataStore, get_cache_manager
    from core.ccxt_fetcher import get_unified_fetcher
    from services.chart_service import ChartService
    from core.di_container import get_greta
except ImportError as e:
    logging.error(f"Не удалось импортировать зависимости: {e}")
    raise

logger = logging.getLogger(__name__)


class MarketService:
    """
    Сервис рыночных данных.
    Управляет загрузкой, хранением и обновлением OHLCV данных.
    Устойчив к ошибкам инициализации fetcher – при недоступности внешнего API
    продолжает работать с кэшированными данными.
    """

    _instance: Optional['MarketService'] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls) -> 'MarketService':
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

        # ====================================================================
        # ИНИЦИАЛИЗАЦИЯ ВСЕХ АТРИБУТОВ – ВСЕГДА ВЫПОЛНЯЕТСЯ, ДАЖЕ ПРИ СБОЯХ
        # ====================================================================
        self.data_store: DataStore = get_data_store()
        self.db_pool: DatabasePool = get_db_pool()

        # Инициализация fetcher с защитой от ошибок
        try:
            self.fetcher = get_unified_fetcher()
            logger.info("UnifiedDataFetcher успешно инициализирован")
        except Exception as e:
            logger.error(f"Не удалось инициализировать UnifiedDataFetcher: {e}", exc_info=True)
            self.fetcher = None

        # Кэш для текущих цен (обновляется через polling)
        self._current_prices: Dict[str, float] = {}
        self._price_cache_time: Dict[str, float] = {}
        self._price_cache_ttl: int = 10  # 10 секунд (соответствует интервалу polling)

        # Потокобезопасность
        self._lock = threading.RLock()

        # Инициализация таблиц в БД (если ещё нет)
        self._ensure_tables()

        # ====================================================================
        # WEBSOCKET ОТКЛЮЧЁН
        # ====================================================================
        # self._start_websocket()  # <-- УДАЛЕНО

        logger.info("MarketService v8.4 инициализирован (WebSocket отключён, используется polling, автоматическое обновление chart_data с полной историей)")

    # ========================================================================
    # ВСПОМОГАТЕЛЬНЫЙ МЕТОД ДЛЯ МАППИНГА ТИКЕРОВ
    # ========================================================================

    def _get_exchange_symbol(self, symbol: str) -> str:
        """
        Возвращает биржевой тикер для указанного символа.
        На Binance золото торгуется как XAUTUSDT, а не XAUUSDT.
        Для остальных символов оставляем без изменений.
        """
        if symbol == 'XAUUSDT':
            return 'XAUTUSDT'
        return symbol

    # ========================================================================
    # ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ
    # ========================================================================

    def _ensure_tables(self) -> None:
        """Создаёт таблицы, если они не существуют.

        DDL-схемы не входят в публичный репозиторий (ноу-хау).
        Приватный модуль предоставляет функцию ensure_market_schema(conn).
        """
        try:
            from core.private_schemas import ensure_market_schema
        except ImportError:
            from greta.core.private_schemas import ensure_market_schema
        with self.db_pool.using_connection() as conn:
            ensure_market_schema(conn)

    def _get_candle_seconds(self, timeframe: str) -> int:
        """
        Возвращает длительность одной свечи в секундах для указанного таймфрейма.

        Args:
            timeframe: Таймфрейм (например, '1m', '5m', '1h', '1d')

        Returns:
            int: Длительность в секундах
        """
        mapping = {
            '1m': 60,
            '5m': 300,
            '15m': 900,
            '30m': 1800,
            '1h': 3600,
            '2h': 7200,
            '4h': 14400,
            '6h': 21600,
            '8h': 28800,
            '12h': 43200,
            '1d': 86400,
            '1w': 604800,
        }
        return mapping.get(timeframe, 3600)  # по умолчанию 1 час

    def _get_freshness_threshold(self, timeframe: str) -> int:
        """
        Возвращает максимальный допустимый возраст последней свечи в секундах.
        Порог = длительность свечи * 1.5 (с запасом на задержки API).

        Args:
            timeframe: Таймфрейм

        Returns:
            int: Порог в секундах (минимум 30 секунд)
        """
        candle_sec = self._get_candle_seconds(timeframe)
        threshold = max(30, int(candle_sec * 1.5))
        return threshold

    # ========================================================================
    # ИНВАЛИДАЦИЯ КЭША ИНДИКАТОРОВ
    # ========================================================================

    def _invalidate_indicator_cache(self, symbol: str, timeframe: str) -> None:
        """
        Удаляет все кэши индикаторов для данного символа и таймфрейма.
        Вызывается после обновления рыночных данных, чтобы индикаторы пересчитывались
        на актуальных данных при следующем запросе.
        """
        try:
            cache_manager = get_cache_manager()
            prefix = f"indicators_{symbol}_{timeframe}_"
            deleted = cache_manager.delete_by_prefix(prefix)
            if deleted:
                logger.debug(f"Invalidated {deleted} indicator cache entries for {symbol} {timeframe}")
            else:
                logger.debug(f"No indicator cache entries to invalidate for {symbol} {timeframe}")
        except Exception as e:
            logger.warning(f"Failed to invalidate indicator cache for {symbol} {timeframe}: {e}")

    # ========================================================================
    # РАБОТА С SQLite (ЗАГРУЗКА/СОХРАНЕНИЕ)
    # ========================================================================

    def _load_from_db(self, symbol: str, timeframe: str, limit: int = 3000,
                      since: Optional[datetime] = None) -> pd.DataFrame:
        """
        Загружает данные из SQLite для указанного символа и таймфрейма.

        Args:
            symbol: Торговая пара
            timeframe: Таймфрейм
            limit: Максимальное количество свечей
            since: Загружать данные только с этой даты (включительно)

        Returns:
            pd.DataFrame: DataFrame с колонками open, high, low, close, volume
        """
        try:
            with self.db_pool.using_connection() as conn:
                if since is not None:
                    since_ts = int(since.timestamp())
                    cursor = conn.execute("""
                        SELECT timestamp, open, high, low, close, volume
                        FROM ohlcv
                        WHERE symbol = ? AND timeframe = ? AND timestamp >= ?
                        ORDER BY timestamp ASC
                    """, (symbol, timeframe, since_ts))
                else:
                    cursor = conn.execute("""
                        SELECT timestamp, open, high, low, close, volume
                        FROM ohlcv
                        WHERE symbol = ? AND timeframe = ?
                        ORDER BY timestamp DESC
                    """, (symbol, timeframe))
                rows = cursor.fetchall()
                if not rows:
                    return pd.DataFrame()
                if since is None:
                    # Запрос отсортирован DESC (новые сверху), поэтому берём
                    # ПЕРВЫЕ limit строк — это самые свежие свечи.
                    rows = list(rows)[:limit]
                else:
                    # Запрос отсортирован ASC (старые сверху), поэтому берём
                    # ПОСЛЕДНИЕ limit строк — это самые свежие в запрошенном
                    # диапазоне.
                    rows = list(rows)[-limit:]
                df = pd.DataFrame(rows, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s', utc=True)
                df.set_index('timestamp', inplace=True)
                if since is None:
                    df = df.sort_index()
                else:
                    # При запросе с since уже отсортировано по возрастанию
                    df = df.sort_index()
                return df
        except Exception as e:
            logger.error(f"Ошибка загрузки данных из SQLite: {e}", exc_info=True)
            return pd.DataFrame()

    def _save_to_db(self, symbol: str, timeframe: str, df: pd.DataFrame) -> int:
        """
        Сохраняет данные в SQLite (вставка или замена).
        ИСПРАВЛЕНИЕ v7.4: перед сохранением удаляем дубликаты индекса и сортируем.

        Args:
            symbol: Торговая пара
            timeframe: Таймфрейм
            df: DataFrame с колонками open, high, low, close, volume и индексом timestamp

        Returns:
            int: Количество сохранённых записей
        """
        if df is None or df.empty:
            return 0

        # Удаляем дубликаты индекса и сортируем
        df = df[~df.index.duplicated(keep='last')]
        df = df.sort_index()

        # Преобразуем индекс в timestamp (unix)
        df_copy = df.copy()
        if df_copy.index.tz is None:
            df_copy.index = df_copy.index.tz_localize('UTC')
        df_copy['timestamp'] = df_copy.index.astype('int64') // 10**9  # Unix timestamp

        # Переименовываем колонки для вставки
        data_to_insert = df_copy[['timestamp', 'open', 'high', 'low', 'close', 'volume']].values.tolist()

        saved = 0
        try:
            with self.db_pool.using_connection() as conn:
                conn.executemany("""
                    INSERT OR REPLACE INTO ohlcv (symbol, timeframe, timestamp, open, high, low, close, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, [(symbol, timeframe, row[0], row[1], row[2], row[3], row[4], row[5]) for row in data_to_insert])
                conn.commit()
                saved = len(data_to_insert)
                logger.debug(f"Сохранено {saved} свечей для {symbol} {timeframe} в SQLite")
        except Exception as e:
            logger.error(f"Ошибка сохранения данных в SQLite: {e}", exc_info=True)
        return saved

    def _get_last_timestamp(self, symbol: str, timeframe: str) -> Optional[datetime]:
        """Возвращает время последней свечи в БД для указанной связки."""
        try:
            with self.db_pool.using_connection() as conn:
                cursor = conn.execute("""
                    SELECT timestamp
                    FROM ohlcv
                    WHERE symbol = ? AND timeframe = ?
                    ORDER BY timestamp DESC
                    LIMIT 1
                """, (symbol, timeframe))
                row = cursor.fetchone()
                if row:
                    return datetime.fromtimestamp(row[0], tz=timezone.utc)
                return None
        except Exception as e:
            logger.error(f"Ошибка получения последней временной метки: {e}")
            return None

    # ========================================================================
    # ЗАГРУЗКА ДАННЫХ ИЗ BINANCE С ОБЪЕДИНЕНИЕМ В DATASTORE И АВТООБНОВЛЕНИЕМ CHART_DATA
    # ========================================================================

    def fetch_and_store_binance(self, symbol: str, timeframe: str, limit: int = 1000,
                                since: Optional[datetime] = None) -> int:
        """
        Загружает данные из Binance, сохраняет в SQLite и DataStore с объединением.
        ИСПРАВЛЕНИЕ v7.4: удаляем дубликаты индекса перед сохранением.
        v7.6: проверяет self.fetcher на None.
        v8.3: после успешного сохранения вызывает prepare_market_data для обновления chart_data,
              чтобы новые свечи сразу отображались на графике.
        v8.4: в вызове prepare_market_data передаётся limit=None, чтобы сохранить все данные.

        Args:
            symbol: Торговая пара (XAUUSDT или BTCUSDT)
            timeframe: Таймфрейм
            limit: Количество свечей для загрузки (если since не указан)
            since: Загружать данные с указанной даты (если указан, limit игнорируется)

        Returns:
            int: Количество загруженных и сохранённых свечей
        """
        logger.info(f"🔄 fetch_and_store_binance: {symbol} {timeframe}, limit={limit}, since={since}")
        start_time = time.perf_counter()

        if self.fetcher is None:
            logger.warning(f"Fetcher недоступен, невозможно загрузить данные для {symbol} {timeframe}")
            return 0

        try:
            # Для XAUUSDT используем XAUTUSDT (золото в USDT)
            exchange_symbol = self._get_exchange_symbol(symbol)
            if exchange_symbol != symbol:
                logger.debug(f"Загрузка {symbol} через {exchange_symbol} (лимит {limit})")

            # Загружаем данные через fetcher.
            if since is not None:
                # Явно передаём since (datetime), не полагаясь на последующую
                # фильтрацию: это корректно работает для пагинации глубокой
                # истории.
                df = self.fetcher.fetch_historical(
                    symbol=exchange_symbol,
                    timeframe=timeframe,
                    limit=max(limit, 1000),
                    since=since,
                    force_refresh=False
                )
                # Подстраховка: отфильтровать по since на случай границ свечей.
                if df is not None and not df.empty:
                    df = df[df.index >= since]
            else:
                df = self.fetcher.fetch_historical(
                    symbol=exchange_symbol,
                    timeframe=timeframe,
                    limit=limit,
                    force_refresh=False
                )

            if df is None or df.empty:
                # Фолбэк: WSL-прокси рыночных данных через reverse SSH-туннель
                # (через локальный прокси)
                # доступа к Binance, тогда история забирается через WSL.
                df = self._fetch_history_via_proxy(exchange_symbol, timeframe, limit)
                if df is None or df.empty:
                    logger.warning(f"Не удалось загрузить данные для {symbol} {timeframe} (прямой и прокси)")
                    return 0
                logger.info(f"Данные {symbol} {timeframe} загружены через WSL-прокси: {len(df)} свечей")

            # Проверяем, что данные содержат нужные колонки
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            for col in required_cols:
                if col not in df.columns:
                    logger.error(f"В данных отсутствует колонка {col} для {symbol} {timeframe}")
                    return 0

            # Приводим индекс к UTC
            if df.index.tz is None:
                df.index = df.index.tz_localize('UTC')
            else:
                df.index = df.index.tz_convert('UTC')

            # Удаляем дубликаты индекса перед сохранением
            df = df[~df.index.duplicated(keep='last')]
            df = df.sort_index()

            # Сохраняем в SQLite
            saved = self._save_to_db(symbol, timeframe, df)

            # ====================================================================
            # ОБЪЕДИНЯЕМ ДАННЫЕ В DATASTORE ВМЕСТО ЗАМЕНЫ
            # ====================================================================
            key = f"market_data_{symbol}_{timeframe}"
            existing = self.data_store.get(key)
            if existing is not None and isinstance(existing, pd.DataFrame) and not existing.empty:
                # ФИКС v24.21: новые данные ПРИОРИТЕТНЕЕ старых при дубликате
                # индекса (keep='last'). Иначе закрытая свеча сохраняла бы
                # устаревшее формирующееся значение close.
                combined = pd.concat([existing, df]).sort_index()
                combined = combined[~combined.index.duplicated(keep='last')]
                self.data_store.set(key, combined, autosave=False)
                logger.debug(f"Объединены данные для {symbol} {timeframe}: было {len(existing)} свечей, добавлено {len(df)}, стало {len(combined)}")
            else:
                self.data_store.set(key, df, autosave=False)
                logger.debug(f"Сохранены данные для {symbol} {timeframe}: {len(df)} свечей (новый ключ)")

            # Обновляем состояние загрузки
            if not df.empty:
                self._update_load_state(symbol, timeframe, df.index[-1])

            # Инвалидируем кэш индикаторов, так как данные обновились
            self._invalidate_indicator_cache(symbol, timeframe)

            elapsed = time.perf_counter() - start_time
            logger.info(f"✅ fetch_and_store_binance: {symbol} {timeframe} загружено и сохранено {saved} свечей за {elapsed:.3f}с")

            # ====================================================================
            # НОВОЕ v8.4: автоматическое обновление chart_data с полной историей
            # ====================================================================
            if saved > 0:
                logger.info(f"🔄 Автообновление chart_data для {symbol} {timeframe} (добавлено {saved} свечей)")
                try:
                    # Передаём фиксированное окно для графика, чтобы chart_data не рос бесконечно
                    self.prepare_market_data(symbol, timeframe, limit=_chart_window(timeframe))
                except Exception as e:
                    logger.error(f"Ошибка при автообновлении chart_data: {e}", exc_info=True)
            else:
                logger.debug(f"Новых свечей не добавлено, chart_data не обновляется")

            return saved

        except Exception as e:
            logger.error(f"Ошибка загрузки данных для {symbol} {timeframe}: {e}", exc_info=True)
            return 0

    def _update_load_state(self, symbol: str, timeframe: str, last_timestamp: datetime) -> None:
        """Обновляет состояние загрузки в таблице load_state."""
        try:
            ts = int(last_timestamp.timestamp())
            now = datetime.now(timezone.utc).isoformat()
            with self.db_pool.using_connection() as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO load_state (symbol, timeframe, last_loaded_timestamp, last_success)
                    VALUES (?, ?, ?, ?)
                """, (symbol, timeframe, ts, now))
                conn.commit()
        except Exception as e:
            logger.warning(f"Не удалось обновить состояние загрузки: {e}")

    # ========================================================================
    # ПОЛУЧЕНИЕ ТЕКУЩЕЙ ЦЕНЫ (С КЭШИРОВАНИЕМ)
    # ========================================================================

    def get_current_price(self, symbol: Optional[str] = None) -> Optional[float]:
        """
        Возвращает текущую цену для указанного символа.
        Использует кэширование с TTL = 10 секунд (соответствует polling-интервалу).
        Если кэш устарел, выполняет запрос к бирже.

        Args:
            symbol: Торговая пара

        Returns:
            float: Текущая цена или None
        """
        symbol = symbol or DEFAULT_SYMBOL
        now = time.time()

        # Проверяем кэш
        if symbol in self._current_prices:
            cache_time = self._price_cache_time.get(symbol, 0)
            if now - cache_time < self._price_cache_ttl:
                return self._current_prices[symbol]

        # Если кэш устарел или отсутствует – запрашиваем через fetcher
        if self.fetcher is None:
            logger.warning(f"Fetcher недоступен, не удалось получить цену для {symbol}")
            return None

        try:
            exchange_symbol = self._get_exchange_symbol(symbol)
            price = self.fetcher.get_current_price(exchange_symbol)
            if price is not None:
                self._current_prices[symbol] = price
                self._price_cache_time[symbol] = now
                return price
        except Exception as e:
            logger.warning(f"Не удалось получить цену для {symbol}: {e}")

        # Фолбэк: локальный прокси живых цен (WSL) через reverse SSH-туннель.
        price = self._get_proxy_price(exchange_symbol)
        if price is not None:
            self._current_prices[symbol] = price
            self._price_cache_time[symbol] = now
            return price

        return None

    def _get_proxy_price(self, exchange_symbol: str) -> Optional[float]:
        """Живая цена через локальный прокси."""
        try:
            import urllib.request
            sym = exchange_symbol.upper()
            base = os.getenv("GRETA_MARKET_PROXY", "http://127.0.0.1:8090")
            with urllib.request.urlopen(f"{base}/{sym}", timeout=5) as resp:
                data = json.loads(resp.read().decode())
            price = data.get("price")
            return float(price) if price else None
        except Exception as e:
            logger.debug(f"price proxy {exchange_symbol}: {e}")
            return None

    def _fetch_history_via_proxy(self, exchange_symbol: str, timeframe: str,
                                 limit: int = 1000) -> pd.DataFrame:
        """OHLCV-история через локальный прокси.

        Возвращает DataFrame с колонками open, high, low, close, volume и
        индексом timestamp (UTC), как это делает прямой ccxt-фетчер.
        """
        try:
            import urllib.request
            sym = exchange_symbol.upper()
            base = os.getenv("GRETA_MARKET_PROXY", "http://127.0.0.1:8090")
            url = f"{base}/klines/{sym}/{timeframe}?limit={int(limit)}"
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode())
            rows = data.get("klines") or []
            if not rows:
                return pd.DataFrame()
            recs = []
            for row in rows:
                recs.append({
                    "timestamp": pd.to_datetime(row["ts"], unit="ms", utc=True),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]),
                })
            df = pd.DataFrame(recs)
            df = df.set_index("timestamp").sort_index()
            df = df[~df.index.duplicated(keep="last")]
            return df
        except Exception as e:
            logger.debug(f"history proxy {exchange_symbol} {timeframe}: {e}")
            return pd.DataFrame()

    def get_ticker_info(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """
        Возвращает информацию о тикере (цена, изменение за 24ч, максимум/минимум).
        Если fetcher недоступен, возвращает пустой словарь.

        Args:
            symbol: Торговая пара

        Returns:
            Dict: Словарь с полями price, change_24h, high_24h, low_24h, volume
        """
        symbol = symbol or DEFAULT_SYMBOL

        if self.fetcher is None:
            logger.warning(f"Fetcher недоступен, не удалось получить ticker для {symbol}")
            return {'price': 0.0, 'change_24h': 0.0, 'high_24h': 0.0, 'low_24h': 0.0, 'volume': 0.0}

        try:
            exchange_symbol = self._get_exchange_symbol(symbol)
            ticker = self.fetcher.get_ticker(exchange_symbol)
            if ticker:
                result = {
                    'price': ticker.get('last', 0.0),
                    'change_24h': ticker.get('percentage', 0.0),
                    'high_24h': ticker.get('high', 0.0),
                    'low_24h': ticker.get('low', 0.0),
                    'volume': ticker.get('baseVolume', 0.0),
                }
                # Сохраняем в DataStore для быстрого доступа
                self.data_store.set_ticker_info(result)
                return result
        except Exception as e:
            logger.warning(f"Не удалось получить ticker для {symbol}: {e}")

        return {'price': 0.0, 'change_24h': 0.0, 'high_24h': 0.0, 'low_24h': 0.0, 'volume': 0.0}

    # ========================================================================
    # ОСТАЛЬНЫЕ МЕТОДЫ (БЕЗ ИЗМЕНЕНИЙ)
    # ========================================================================

    def get_historical_data(self, symbol: Optional[str] = None,
                            timeframe: Optional[str] = None,
                            limit: int = 3000,
                            interval: Optional[str] = None,
                            force_refresh: bool = False,
                            since: Optional[datetime] = None) -> pd.DataFrame:
        """
        Возвращает исторические данные.
        v8.2: добавлено диагностическое логирование.
        """
        symbol = symbol or DEFAULT_SYMBOL
        timeframe = timeframe or interval or DEFAULT_TIMEFRAME
        key = f"market_data_{symbol}_{timeframe}"
        
        logger.info(f"🔍 get_historical_data: {symbol} {timeframe}, limit={limit}, force_refresh={force_refresh}, since={since}")
        start_time = time.perf_counter()
        
        df = self.data_store.get(key)
        if df is not None and isinstance(df, pd.DataFrame) and not df.empty and not force_refresh:
            if since is not None:
                if df.index.min() <= since:
                    if limit is not None and len(df) > limit:
                        result = df.tail(limit)
                        logger.info(f"✅ get_historical_data: {symbol} {timeframe} возвращено {len(result)} свечей из DataStore (с since, ограничено) за {time.perf_counter()-start_time:.3f}с")
                        return result
                    logger.info(f"✅ get_historical_data: {symbol} {timeframe} возвращено {len(df)} свечей из DataStore (с since) за {time.perf_counter()-start_time:.3f}с")
                    return df
                else:
                    logger.debug(f"DataStore не покрывает since={since}, догружаем через MarketService")
                    df_new = self._load_from_db(symbol, timeframe, limit, since)
                    if not df_new.empty:
                        combined = pd.concat([df_new, df]).sort_index()
                        combined = combined[~combined.index.duplicated(keep='first')]
                        self.data_store.set(key, combined, autosave=False)
                        result = combined.tail(limit) if limit else combined
                        logger.info(f"✅ get_historical_data: {symbol} {timeframe} возвращено {len(result)} свечей (объединено с БД) за {time.perf_counter()-start_time:.3f}с")
                        return result
            else:
                last_ts = df.index[-1]
                now = datetime.now(timezone.utc)
                threshold = self._get_freshness_threshold(timeframe)
                if (now - last_ts).total_seconds() < threshold and len(df) >= MIN_CANDLES_IN_CACHE:
                    # ФИКС свечи v24.12: даже если кэш DataStore считается свежим,
                    # сверяемся с Lavina (СУБД) — там может быть уже новая закрытая
                    # свеча, которую фоновый апдейтер добавил, но cache ещё не прочитал.
                    db_last = self._get_last_timestamp(symbol, timeframe)
                    if db_last is not None and db_last > last_ts:
                        df_db = self._load_from_db(symbol, timeframe, limit)
                        if df_db is not None and not df_db.empty:
                            combined = pd.concat([df, df_db]).sort_index()
                            combined = combined[~combined.index.duplicated(keep='last')]
                            self.data_store.set(key, combined, autosave=False)
                            df = combined
                    result = df.tail(limit) if limit else df
                    logger.info(f"✅ get_historical_data: {symbol} {timeframe} возвращено {len(result)} свечей из DataStore (свежие, сверено с Lavina) за {time.perf_counter()-start_time:.3f}с")
                    return result

        # Если в DataStore нет или устарели – загружаем через fetch_and_store
        logger.info(f"🔄 get_historical_data: загрузка через fetch_and_store_binance для {symbol} {timeframe}")
        self.fetch_and_store_binance(symbol, timeframe, limit, since)
        df = self.data_store.get(key)
        if df is not None and not df.empty:
            result = df.tail(limit) if limit else df
            logger.info(f"✅ get_historical_data: {symbol} {timeframe} возвращено {len(result)} свечей (после загрузки) за {time.perf_counter()-start_time:.3f}с")
            return result
        logger.warning(f"⚠️ get_historical_data: {symbol} {timeframe} не удалось получить данные")
        return pd.DataFrame()

    def get_last_update_time(self, symbol: Optional[str] = None) -> Optional[str]:
        """Возвращает время последнего обновления данных для символа."""
        symbol = symbol or DEFAULT_SYMBOL
        key = f"last_update_{symbol}_1m"
        ts = self.data_store.get(key)
        return ts

    def update_price(self, symbol: str = DEFAULT_SYMBOL, timeframe: str = DEFAULT_TIMEFRAME) -> bool:
        """Принудительно обновляет последнюю свечу (добавляет новую, если требуется)."""
        if self.fetcher is None:
            logger.warning(f"Fetcher недоступен, невозможно обновить цену для {symbol} {timeframe}")
            return False
        try:
            self._check_and_refresh_if_needed(symbol, timeframe)
            return True
        except Exception as e:
            logger.error(f"Ошибка обновления цены для {symbol} {timeframe}: {e}")
            return False

    def refresh_market_data(self, symbol: str = DEFAULT_SYMBOL, timeframe: str = DEFAULT_TIMEFRAME) -> bool:
        """Полное обновление рыночных данных (принудительная перезагрузка)."""
        if self.fetcher is None:
            logger.warning(f"Fetcher недоступен, невозможно обновить данные для {symbol} {timeframe}")
            return False
        try:
            limit = HISTORY_PRELOAD_LIMIT if timeframe in ('1m', '5m') else 3000
            count = self.fetch_and_store_binance(symbol, timeframe, limit)
            return count > 0
        except Exception as e:
            logger.error(f"Ошибка полного обновления данных для {symbol} {timeframe}: {e}")
            return False

    # ========================================================================
    # ПОДГОТОВКА ГОТОВЫХ ДАННЫХ ДЛЯ ГРАФИКА (С ДИАГНОСТИЧЕСКИМ ЛОГИРОВАНИЕМ)
    # ИСПРАВЛЕНИЕ v8.4: загружаем ВСЕ данные (limit=None) для корректного обновления прогнозов
    # ========================================================================

    def prepare_market_data(self, symbol: str, timeframe: str, limit: Optional[int] = None) -> None:
        """
        Загружает OHLCV, вычисляет индикаторы и сохраняет готовые данные в DataStore.
        v8.2: добавлено подробное диагностическое логирование.
        v8.4: limit по умолчанию None.
        v8.5: при limit=None берётся ФИКСИРОВАННОЕ окно графика (DISPLAY_LIMITS),
              чтобы chart_data и payload не росли бесконечно при каждом обновлении.

        Args:
            symbol: Торговая пара
            timeframe: Таймфрейм
            limit: Количество свечей (None = фиксированное окно графика)
        """
        if limit is None:
            limit = _chart_window(timeframe)
        logger.info(f"🔄 prepare_market_data START: {symbol} {timeframe}, limit={limit}")
        start_time = time.perf_counter()

        try:
            # 1. Загружаем данные (если limit=None, загружаем все)
            logger.info(f"📊 prepare_market_data: загрузка данных для {symbol} {timeframe}")
            df = self.get_historical_data(symbol=symbol, timeframe=timeframe, limit=limit)
            if df is None or df.empty:
                logger.warning(f"❌ prepare_market_data: Нет данных для {symbol} {timeframe}")
                return

            logger.info(f"📊 prepare_market_data: загружено {len(df)} свечей")

            # 2. Вычисляем индикаторы
            logger.info(f"📈 prepare_market_data: вычисление индикаторов для {symbol} {timeframe}")
            df_with_indicators = ChartService.calculate_indicators(df)
            logger.info(f"✅ prepare_market_data: индикаторы вычислены, колонок: {len(df_with_indicators.columns)}")

            # 3. Получаем прогноз (если есть)
            from core.di_container import get_greta
            greta = get_greta()
            forecast_service = greta.forecast_service
            forecast = forecast_service.get_forecast(symbol, timeframe)
            logger.info(f"🔮 prepare_market_data: прогноз для {symbol} {timeframe} {'найден' if forecast else 'отсутствует'}")

            # 4. Сериализуем DataFrame в JSON-совместимый словарь
            df_json = {
                'timestamp': [ts.isoformat() for ts in df_with_indicators.index],
                'open': df_with_indicators['open'].tolist(),
                'high': df_with_indicators['high'].tolist(),
                'low': df_with_indicators['low'].tolist(),
                'close': df_with_indicators['close'].tolist(),
                'volume': df_with_indicators['volume'].tolist()
            }

            # 5. Формируем chart_data с сериализованным df
            chart_data = {
                'df': df_json,
                'forecast': forecast,
                'last_price': float(df['close'].iloc[-1]),
                'timestamp': datetime.now(timezone.utc).isoformat()
            }

            # 6. Сохраняем в DataStore
            data_store = get_data_store()
            data_store.set_chart_data(symbol, timeframe, chart_data)
            data_store.set(f"last_update_{symbol}_{timeframe}", chart_data['timestamp'])
            data_store.save_to_disk()

            elapsed = time.perf_counter() - start_time
            logger.info(f"✅ prepare_market_data COMPLETE: {symbol} {timeframe} ({len(df)} свечей) за {elapsed:.3f}с")

        except Exception as e:
            logger.error(f"❌ Ошибка подготовки данных для {symbol} {timeframe}: {e}", exc_info=True)

    # ========================================================================
    # ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ
    # ========================================================================

    def _check_and_refresh_if_needed(self, symbol: str, timeframe: str) -> None:
        """Проверяет актуальность данных и при необходимости обновляет."""
        if self.fetcher is None:
            return
        try:
            last_ts = self._get_last_timestamp(symbol, timeframe)
            if last_ts is None:
                limit = HISTORY_PRELOAD_LIMIT if timeframe in ('1m', '5m') else 3000
                self.fetch_and_store_binance(symbol, timeframe, limit)
                return
            now = datetime.now(timezone.utc)
            age_seconds = (now - last_ts).total_seconds()
            threshold = self._get_freshness_threshold(timeframe)
            if age_seconds > threshold:
                candle_sec = self._get_candle_seconds(timeframe)
                needed = int(age_seconds / candle_sec) + 5
                limit = min(needed, 1000)
                self.fetch_and_store_binance(symbol, timeframe, limit)
        except Exception as e:
            logger.error(f"Ошибка в _check_and_refresh_if_needed: {e}", exc_info=True)

    def clear_cache(self) -> None:
        """Очищает кэш в DataStore для рыночных данных."""
        all_data = self.data_store.get_all()
        for key in list(all_data.keys()):
            if key.startswith('market_data_'):
                self.data_store.delete(key)
        logger.info("Кэш рыночных данных очищен")

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику сервиса."""
        try:
            from core.private_repo import get_repository
            stock = get_repository().candle_stats()
        except Exception:
            stock = {}
        return {
            'total_candles': stock.get('total_candles', 0),
            'unique_symbols': stock.get('unique_symbols', 0),
            'unique_timeframes': stock.get('unique_timeframes', 0),
            'latest_timestamp': stock.get('latest_timestamp'),
            'cached_prices': len(self._current_prices),
            'websocket_active': False,
            'fetcher_available': self.fetcher is not None,
        }


# ============================================================================
# СИНГЛТОН
# ============================================================================

_market_service: Optional[MarketService] = None
_market_service_lock: threading.Lock = threading.Lock()


def get_market_service() -> MarketService:
    """Возвращает глобальный экземпляр MarketService."""
    global _market_service
    if _market_service is None:
        with _market_service_lock:
            if _market_service is None:
                _market_service = MarketService()
                logger.info("Global MarketService instance created")
    return _market_service


# ============================================================================
# ЭКСПОРТ
# ============================================================================

__all__ = [
    'MarketService',
    'get_market_service',
]