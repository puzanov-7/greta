#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — сервис новостей и сентимента (ПУБЛИЧНАЯ ЗАГЛУШКА).

Полный конвейер обработки новостей — коммерческая тайна:
  • список источников
  • способ загрузки (RSS/API)
  • парсинг и нормализация
  • перевод
  • модель оценки сентимента
  • релевантность к активу
  • накопление истории

В публичной сборке сервис возвращает ПУСТЫЕ данные — UI рисует
заглушки вместо графика и таблицы. В приватной сборке подменяется
полной реализацией (core.private_news.PrivateNewsService).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class NewsService:
    """Публичная заглушка сервиса новостей.

    Методы сохраняют сигнатуры полного сервиса, чтобы UI не падал,
    но не содержат никакой логики получения или обработки данных.
    """

    _instance: Optional["NewsService"] = None

    def __new__(cls) -> "NewsService":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        self._tickers = ["XAUUSDT", "BTCUSDT"]

    # ── Данные ──────────────────────────────────────────────────────────
    def get_news_with_sentiment(
        self, max_articles: int = 100, ticker: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Список новостей с сентиментом — недоступен в публичной сборке."""
        return []

    def get_news(self) -> List[Dict[str, Any]]:
        return []

    def get_sentiment_series(
        self, max_articles: int = 100, ticker: Optional[str] = None
    ) -> Dict[str, List]:
        return {"timestamps": [], "scores": [], "weights": []}

    def get_sentiment_history(
        self, ticker: str = "XAUUSDT", limit: int = 10_000
    ) -> Dict[str, List]:
        return {"timestamps": [], "scores": [], "weights": []}

    def get_sentiment_stats(self, ticker: Optional[str] = None) -> Dict[str, Any]:
        return {}

    def get_source_stats(self) -> Dict[str, Any]:
        return {}

    def get_news_count(self) -> int:
        return 0

    def get_last_fetch_time(self):
        return None

    # ── Обновление ──────────────────────────────────────────────────────
    def fetch_and_store(self, max_articles: int = 200) -> List[Dict[str, Any]]:
        """Загрузка новостей недоступна в публичной сборке."""
        return []

    def refresh_news(self, max_articles: int = 200) -> bool:
        return False

    def backfill_translations(self, limit: int = 60) -> int:
        return 0

    def enrich_existing_news(self) -> int:
        return 0

    def cleanup_duplicates(self) -> int:
        return 0

    def clear_cache(self) -> None:
        return None

    # ── Обработка ───────────────────────────────────────────────────────
    def analyze_article(
        self, article: Dict, ticker: Optional[str] = None
    ) -> Dict:
        return dict(article or {})

    def translate_article(self, text: str) -> str:
        return text or ""


_service: Optional[NewsService] = None


def get_news_service() -> NewsService:
    """Синглтон сервиса новостей.

    Публично — заглушка. При наличии приватного модуля возвращает
    полноценный сервис.
    """
    global _service
    if _service is None:
        try:
            from core.private_news import PrivateNewsService  # type: ignore
            _service = PrivateNewsService()
        except ImportError:
            _service = NewsService()
    return _service


__all__ = ["NewsService", "get_news_service"]
