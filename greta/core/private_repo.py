#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — слой доступа к данным (ПУБЛИЧНАЯ ЗАГЛУШКА).

Все SQL-запросы (DDL и DML) и имена таблиц/колонок — коммерческая
тайна. Публичная версия возвращает пустые данные.

Приватная сборка подменяет модуль полной реализацией
(core.private_db.PrivateRepository).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class Repository:
    """Заглушка: операции с данными недоступны в публичной сборке."""

    def __init__(self, conn=None):
        self.conn = conn

    # ── Свечи ───────────────────────────────────────────────────────────
    def save_candles(self, symbol: str, timeframe: str, rows: List) -> int:
        return 0

    def load_candles(self, symbol: str, timeframe: str, limit: int = 1000) -> List:
        return []

    def last_candle_ts(self, symbol: str, timeframe: str) -> Optional[int]:
        return None

    def candle_stats(self) -> Dict[str, Any]:
        return {"total_candles": 0, "unique_symbols": 0,
                "unique_timeframes": 0, "latest_timestamp": None}

    # ── Новости ─────────────────────────────────────────────────────────
    def save_news(self, articles: List[Dict]) -> int:
        return 0

    def load_news(self, limit: int = 200, symbol: Optional[str] = None) -> List:
        return []

    def news_count(self) -> int:
        return 0

    # ── Прогнозы / метрики ──────────────────────────────────────────────
    def save_prediction(self, row: Dict) -> None:
        return None

    def save_metrics(self, row: Dict) -> None:
        return None

    def load_model_stats(self, symbol: Optional[str] = None) -> List:
        return []

    # ── Макро / индексы ─────────────────────────────────────────────────
    def save_macro(self, row: Dict) -> None:
        return None

    def load_macro_history(self, limit: int = 168) -> List:
        return []

    def save_index_points(self, symbol: str, points: List[Dict]) -> int:
        return 0

    def load_index_history(self, symbol: str, limit: int = 500) -> List:
        return []

    # ── UI-аналитика ────────────────────────────────────────────────────
    def save_survey(self, question: str, answer: str) -> None:
        return None

    def save_visit(self, visitor_id: str, path: str) -> None:
        return None

    def save_usage(self, subsystem: str, tokens: int) -> None:
        return None

    # ── Опрос ───────────────────────────────────────────────────────────
    def survey_total(self) -> int:
        return 0

    def survey_count(self, question: str, answer: str) -> int:
        return 0

    def survey_summary(self, **kwargs) -> Dict[str, int]:
        return {"q1_yes": 0, "q1_no": 0, "q2_yes": 0, "q2_no": 0,
                "q3_yes": 0, "q3_no": 0, "total": 0}

    # ── Посещения ───────────────────────────────────────────────────────
    def last_visit_ts(self, visitor_id: str) -> int:
        return 0

    def visits_for_visitor(self, visitor_id: str) -> List:
        return []

    def save_site_event(self, visitor_id: str, kind: str, path: str,
                        device: str, source: str, value: int,
                        created_at: int) -> None:
        return None

    # ── Метрики моделей ─────────────────────────────────────────────────
    def save_model_metric(self, model: str, symbol: str, timeframe: str,
                          hit: int, abs_err: float, created_at: int,
                          accuracy: float) -> None:
        return None

    def mark_prediction_evaluated(self, pid) -> None:
        return None

    def save_forecast_metrics(self, symbol: str, timeframe: str,
                              metrics: Dict, weights, created_at: int) -> None:
        return None

    # ── Health ──────────────────────────────────────────────────────────
    def save_health_snapshot(self, payload: Dict, created_at: int) -> None:
        return None

    def load_health_snapshot(self) -> Optional[Dict]:
        return None

    def load_health_snapshot_rows(self, limit: int = 1) -> List:
        return []

    def load_model_stats_rows(self, since_ts: int) -> List:
        return []

    def load_model_usage_rows(self) -> List:
        return []

    def delete_news_by_ids(self, ids: List[str]) -> int:
        return 0

    # ── Схема ───────────────────────────────────────────────────────────
    def ensure_schema(self) -> None:
        """DDL — коммерческая тайна."""
        return None


_repo: Optional[Repository] = None


def get_repository(conn=None) -> Repository:
    """Синглтон репозитория.

    Публично — заглушка. При наличии приватного модуля возвращает
    полную реализацию.
    """
    global _repo
    if _repo is None:
        try:
            from core.private_db import PrivateRepository  # type: ignore
            _repo = PrivateRepository(conn)
        except ImportError:
            _repo = Repository(conn)
    return _repo


__all__ = ["Repository", "get_repository"]
