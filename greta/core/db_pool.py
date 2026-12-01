#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — пул соединений с БД.

Публичная версия использует встроенный SQLite (файл на диске).
Никаких внешних серверов и сетевых протоколов — просто файл.

Приватная сборка может подменять реализацию на собственную СУБД
через core.private_db.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Каталог данных по умолчанию (рядом с пакетом)
_DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DEFAULT_DB_FILE = _DEFAULT_DATA_DIR / "greta.sqlite3"


def _db_file() -> Path:
    """Путь к файлу БД (env GRETA_DB_FILE или по умолчанию)."""
    import os
    raw = (os.environ.get("GRETA_DB_FILE") or "").strip()
    p = Path(raw) if raw else _DEFAULT_DB_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


class DatabasePool:
    """Пул соединений SQLite (thread-local)."""

    _instances: Dict[str, "DatabasePool"] = {}
    _lock = threading.Lock()

    def __new__(cls, db_path: Union[str, Path] = "", *args, **kwargs):
        key = str(_db_file())
        with cls._lock:
            if key not in cls._instances:
                inst = super().__new__(cls)
                inst._initialized = False
                cls._instances[key] = inst
            return cls._instances[key]

    def __init__(self, db_path: Union[str, Path] = "", **kwargs) -> None:
        if getattr(self, "_initialized", False):
            return
        self.db_path = _db_file()
        self._local = threading.local()
        self._initialized = True
        logger.info("DatabasePool (SQLite) ready: %s", self.db_path)

    # ── Соединения ──────────────────────────────────────────────────────
    def get_connection(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(
                str(self.db_path),
                timeout=30.0,
                check_same_thread=False,
                isolation_level=None,   # autocommit; транзакции явно
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return conn

    def close_connection(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.conn = None

    def close_all_connections_for_current_thread(self) -> None:
        self.close_connection()

    @contextmanager
    def using_connection(self) -> Iterator[sqlite3.Connection]:
        conn = self.get_connection()
        try:
            yield conn
        finally:
            pass  # соединение переиспользуется

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.get_connection()
        conn.execute("BEGIN")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def execute(self, sql: str, params=None):
        conn = self.get_connection()
        cur = conn.execute(sql, params or ())
        return cur

    def commit(self) -> None:
        try:
            self.get_connection().commit()
        except Exception:
            pass

    def rollback(self) -> None:
        try:
            self.get_connection().rollback()
        except Exception:
            pass


_pool: Optional[DatabasePool] = None


def get_db_pool(db_path: Union[str, Path] = "") -> DatabasePool:
    """Синглтон пула.

    Публично — SQLite. При наличии приватного модуля возвращает
    реализацию приватной СУБД.
    """
    global _pool
    if _pool is None:
        try:
            from core.private_db import PrivateDatabasePool  # type: ignore
            _pool = PrivateDatabasePool(db_path)  # type: ignore
        except ImportError:
            _pool = DatabasePool(db_path)
    return _pool


__all__ = ["DatabasePool", "get_db_pool"]
