#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — вспомогательные функции БД (ПУБЛИЧНАЯ ЗАГЛУШКА).

SQL-запросы и имена таблиц/колонок — коммерческая тайна.
Публичная версия возвращает пустые данные.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def save_system_log(level: str, module: str, message: str,
                    details: str = "", ip: str = "", user_id: str = "") -> None:
    return None


def get_system_logs(limit: int = 100) -> List[Dict]:
    return []


def count_system_logs() -> int:
    return 0


def cleanup_old_system_logs(days: int = 90) -> int:
    return 0


def ensure_tables() -> None:
    """DDL — приватный слой."""
    return None


def save_macro_snapshot(conn, macro_data: Dict) -> None:
    return None


def load_last_macro_snapshot(conn) -> Optional[Dict]:
    return None


def load_macro_history(conn, limit: int = 168) -> List[Dict]:
    return []


def save_index_points(conn, symbol: str, points: List[Dict]) -> int:
    return 0


def load_index_history(conn, symbol: str, limit: int = 500) -> List[Dict]:
    return []


def get_last_index_timestamp(conn, symbol: str) -> Optional[datetime]:
    return None


def cleanup_old_index_history(conn, symbol: str, max_points: int = 500) -> None:
    return None


__all__ = [
    "save_system_log", "get_system_logs", "count_system_logs",
    "cleanup_old_system_logs", "ensure_tables",
    "save_macro_snapshot", "load_last_macro_snapshot", "load_macro_history",
    "save_index_points", "load_index_history", "get_last_index_timestamp",
    "cleanup_old_index_history",
]
