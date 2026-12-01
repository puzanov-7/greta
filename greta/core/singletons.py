#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — синглтоны публичных сервисов.

Публичная версия: только DataStore и пул БД.
Приватные компоненты (движок прогноза, оптимизатор) отсутствуют —
не входят в публичный репозиторий.
"""
from __future__ import annotations

import logging
import threading
from typing import Optional

logger = logging.getLogger(__name__)

_lock = threading.Lock()

# ── DataStore ────────────────────────────────────────────────────────────────
# Реэкспорт класса DataStore (публичный, из core.data_store)
try:
    from core.data_store import DataStore  # type: ignore
except ImportError:
    try:
        from .data_store import DataStore  # type: ignore
    except ImportError:
        DataStore = None  # type: ignore

_data_store = None


def get_data_store():
    """Синглтон хранилища данных."""
    global _data_store
    if _data_store is None:
        with _lock:
            if _data_store is None:
                if DataStore is None:
                    raise RuntimeError("DataStore недоступен (core.data_store)")
                _data_store = DataStore()
                logger.info("DataStore инициализирован")
    return _data_store


# ── Пул БД ───────────────────────────────────────────────────────────────────
def get_db_pool():
    """Синглтон пула соединений с LAVINA."""
    try:
        from core.db_pool import get_db_pool as _gp
    except ImportError:
        from greta.core.db_pool import get_db_pool as _gp
    return _gp()


# ── Кэш (публичная заглушка) ─────────────────────────────────────────────────
class CacheManager:
    """Простой TTL-кэш в памяти."""

    def __init__(self):
        self._store: dict = {}
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            return self._store.get(key)

    def set(self, key: str, value, ttl: int = 60):
        import time
        with self._lock:
            self._store[key] = (value, time.time() + ttl)

    def clear(self):
        with self._lock:
            self._store.clear()


_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Синглтон кэша."""
    global _cache_manager
    if _cache_manager is None:
        with _lock:
            if _cache_manager is None:
                _cache_manager = CacheManager()
    return _cache_manager


# ── Движок прогноза — ПРИВАТНО ───────────────────────────────────────────────
def get_forecast_engine():
    """Движок прогноза не входит в публичный репозиторий."""
    raise NotImplementedError(
        "Движок прогноза — коммерческая тайна. "
        "Используйте greta.services.forecast_service.ForecastService "
        "с GRETA_API_URL и GRETA_API_TOKEN."
    )


__all__ = [
    "DataStore",
    "get_data_store",
    "get_db_pool",
    "get_cache_manager",
    "CacheManager",
    "get_forecast_engine",
]
