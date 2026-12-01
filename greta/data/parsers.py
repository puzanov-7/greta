#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — парсеры новостей (ПУБЛИЧНАЯ ЗАГЛУШКА).

Полный механизм загрузки и обработки новостей — коммерческая тайна:
  • список источников (вынесен в приватный конфиг)
  • способ получения (RSS/API/scraping)
  • нормализация, дедупликация, кэширование
  • обработка ошибок и «сломанных» источников

В публичной сборке парсер возвращает пустые списки. В приватной
сборке подменяется полной реализацией (core.private_news).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def ensure_utc(dt):
    """Приводит datetime к UTC (утилита без бизнес-логики)."""
    if dt is None:
        return None
    if isinstance(dt, str):
        return dt
    if getattr(dt, "tzinfo", None) is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean_html(text: Optional[str]) -> str:
    """Убирает HTML-теги (базовая утилита)."""
    if not text:
        return ""
    import re
    return re.sub(r"<[^>]+>", "", str(text)).strip()


def normalize_text(text: Optional[str]) -> str:
    """Схлопывает пробелы (базовая утилита)."""
    if not text:
        return ""
    return " ".join(str(text).split())


def get_text_hash(text: Optional[str]) -> str:
    """Хэш текста для дедупликации (базовая утилита)."""
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


class BaseNewsParser:
    """Базовый парсер — заглушка."""

    def __init__(self, *args, **kwargs):
        self.sources: List[Dict] = []

    def fetch(self, *args, **kwargs) -> List[Dict[str, Any]]:
        """Загрузка новостей недоступна в публичной сборке."""
        return []


class RSSNewsParser(BaseNewsParser):
    """RSS-парсер — заглушка."""

    def fetch(self, *args, **kwargs) -> List[Dict[str, Any]]:
        return []


class UniversalNewsParser:
    """Универсальный парсер — заглушка."""

    def __init__(self, *args, **kwargs):
        self.rss_parser = RSSNewsParser()

    def fetch(self, *args, **kwargs) -> List[Dict[str, Any]]:
        return []

    def get_all_news(self, *args, **kwargs) -> List[Dict[str, Any]]:
        return []


_parser: Optional[UniversalNewsParser] = None


def get_universal_news_parser(*args, **kwargs) -> UniversalNewsParser:
    """Синглтон парсера.

    Публично — заглушка. При наличии приватного модуля возвращает
    полноценный парсер.
    """
    global _parser
    if _parser is None:
        try:
            from core.private_news import get_private_news_parser  # type: ignore
            _parser = get_private_news_parser()
        except ImportError:
            _parser = UniversalNewsParser()
    return _parser


__all__ = [
    "ensure_utc", "clean_html", "normalize_text", "get_text_hash",
    "BaseNewsParser", "RSSNewsParser", "UniversalNewsParser",
    "get_universal_news_parser",
]
