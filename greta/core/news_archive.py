#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — архив новостей (ПУБЛИЧНАЯ ЗАГЛУШКА).

Механизм архивации — коммерческая тайна:
  • схема таблицы (колонки, индексы)
  • сжатие и хранение summary
  • оценка реализованного движения
  • привязка к активу и горизонту

Публичная версия не сохраняет и не возвращает данные.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def ensure_archive_schema() -> None:
    """Схема архива — приватная."""
    return None


def archive_article(article: Dict, *args, **kwargs) -> bool:
    """Архивация недоступна в публичной сборке."""
    return False


def get_archived_news(
    limit: int = 100, symbol: Optional[str] = None
) -> List[Dict[str, Any]]:
    return []


def label_pending(*args, **kwargs) -> int:
    """Разметка реализованных прогнозов — приватная."""
    return 0


__all__ = ["ensure_archive_schema", "archive_article",
           "get_archived_news", "label_pending"]
