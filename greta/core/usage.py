"""GRETA — учёт использования (публичная заглушка)."""
from __future__ import annotations


def _db_conn():
    """Заглушка — не пишет в БД."""
    class _Conn:
        def execute(self, *a, **k): return self
        def commit(self): pass
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
    return _Conn()
