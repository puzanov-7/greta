#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — история свечей (ПУБЛИЧНАЯ ЗАГЛУШКА).

Механизм загрузки и хранения свечей — коммерческая тайна:
  • источник данных и параметры запросов
  • схема таблицы и индексы
  • инкрементальная догрузка
  • склейка и дедупликация

Публичная версия возвращает пустые данные.
В приватной сборке подменяется через core.private_db.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class CandleHistory:
    """Заглушка: история свечей недоступна в публичной сборке."""

    def __init__(self, *args, **kwargs):
        pass

    def ensure_schema(self) -> None:
        return None

    def get_history(
        self, symbol: str, timeframe: str, limit: int = 1000
    ) -> List[Dict[str, Any]]:
        return []

    def save(self, symbol: str, timeframe: str, rows: List) -> int:
        return 0

    def last_ts(self, symbol: str, timeframe: str) -> Optional[int]:
        return None

    def backfill(self, *args, **kwargs) -> int:
        return 0


_history: Optional[CandleHistory] = None


def get_candle_history(*args, **kwargs) -> CandleHistory:
    global _history
    if _history is None:
        try:
            from core.private_db import PrivateCandleHistory  # type: ignore
            _history = PrivateCandleHistory()
        except ImportError:
            _history = CandleHistory()
    return _history


def ensure_schema() -> None:
    get_candle_history().ensure_schema()


__all__ = ["CandleHistory", "get_candle_history", "ensure_schema"]
