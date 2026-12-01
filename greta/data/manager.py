#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — менеджер данных (ПУБЛИЧНАЯ ЗАГЛУШКА).

Коммерческая тайна:
  • механизм загрузки новостей
  • агрегация источников
  • дедупликация и кэширование
  • расчёт сентимента
  • макроэкономические источники и их обновление

Публичная версия возвращает пустые данные. Приватная сборка
подменяет модуль полной реализацией (core.private_news).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# ── Утилиты (без бизнес-логики) ─────────────────────────────────────────
def ensure_utc(dt):
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean_html(text: Optional[str]) -> str:
    if not text:
        return ""
    import re
    return re.sub(r"<[^>]+>", "", str(text)).strip()


def normalize_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return " ".join(str(text).split())


def get_text_hash(text: Optional[str]) -> str:
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


# ── Менеджер новостей (заглушка) ────────────────────────────────────────
class HybridNewsFetcher:
    """Заглушка: загрузка новостей недоступна в публичной сборке."""

    def __init__(self, *args, **kwargs):
        self._initialized = True

    def fetch_news(self, max_articles: int = 200) -> List[Dict[str, Any]]:
        return []

    def load_news_from_db(self, limit: int = 200) -> List[Dict[str, Any]]:
        return []

    def get_sentiment_stats(self) -> Dict[str, Any]:
        return {}

    def get_source_stats(self) -> Dict[str, Any]:
        return {"working_sources": 0, "source_details": {}, "available": False}

    def clear_cache(self) -> None:
        return None


# ── Макроданные (заглушка) ──────────────────────────────────────────────
class RealMacroDataProvider:
    """Заглушка: макроданные недоступны в публичной сборке."""

    def __init__(self, *args, **kwargs):
        self._initialized = True

    def get_fed_rate(self) -> Optional[float]: return None
    def get_us_inflation(self) -> Optional[float]: return None
    def get_us_unemployment(self) -> Optional[float]: return None
    def get_us_gdp(self) -> Optional[float]: return None
    def get_us_dollar_index(self) -> Optional[float]: return None
    def get_us_treasury_10y(self) -> Optional[float]: return None
    def get_real_yield(self) -> Optional[float]: return None
    def get_m2_money_supply(self) -> Optional[float]: return None
    def get_nonfarm_payrolls(self) -> Optional[float]: return None
    def get_consumer_confidence(self) -> Optional[float]: return None
    def get_industrial_production(self) -> Optional[float]: return None
    def get_ppi(self) -> Optional[float]: return None
    def get_vix(self) -> Optional[float]: return None
    def get_sp500(self) -> Optional[float]: return None
    def get_nasdaq(self) -> Optional[float]: return None
    def get_djia(self) -> Optional[float]: return None

    def get_macro_snapshot(self) -> Dict[str, Any]:
        return {}


# ── Синглтоны ───────────────────────────────────────────────────────────
_fetcher: Optional[HybridNewsFetcher] = None
_macro: Optional[RealMacroDataProvider] = None


def get_news_fetcher(*args, **kwargs) -> HybridNewsFetcher:
    """Синглтон менеджера новостей.

    Публично — заглушка. При наличии приватного модуля возвращает
    полную реализацию.
    """
    global _fetcher
    if _fetcher is None:
        try:
            from core.private_news import get_private_news_fetcher  # type: ignore
            _fetcher = get_private_news_fetcher()
        except ImportError:
            _fetcher = HybridNewsFetcher()
    return _fetcher


def get_data_fetcher(*args, **kwargs) -> HybridNewsFetcher:
    """Совместимость: старый алиас для get_news_fetcher."""
    return get_news_fetcher(*args, **kwargs)


def get_macro_provider(*args, **kwargs) -> RealMacroDataProvider:
    global _macro
    if _macro is None:
        try:
            from core.private_news import get_private_macro_provider  # type: ignore
            _macro = get_private_macro_provider()
        except ImportError:
            _macro = RealMacroDataProvider()
    return _macro


__all__ = [
    "ensure_utc", "clean_html", "normalize_text", "get_text_hash",
    "HybridNewsFetcher", "RealMacroDataProvider",
    "get_news_fetcher", "get_macro_provider", "get_data_fetcher",
]
