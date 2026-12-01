"""GRETA — структура рынка (публичная заглушка)."""
from __future__ import annotations


def market_structure(df, symbol=None, **kw):
    """Заглушка: нейтральная структура."""
    return {"support": 0.0, "resistance": 0.0, "p_up": 0.5, "p_down": 0.5}


def structure_narrative(*a, **k) -> str:
    return "Расчёт структуры рынка не входит в публичный репозиторий."
