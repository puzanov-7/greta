#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — индексы БД (ПРИВАТНО).

Список индексов (имена таблиц, колонок, порядок) отражает структуру БД
и является коммерческой тайной. Не публикуется.

Публичная версия — заглушка: индексы создаёт приватная схема
(`core.private_schemas`), если она доступна.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def ensure_indexes() -> dict:
    """Создаёт индексы БД.

    Возвращает {'created': n, 'skipped': m, 'errors': [...]}.
    В публичной версии — заглушка (индексы создаёт приватный модуль).
    """
    errors: list[str] = []
    try:
        from core.private_schemas import ensure_indexes as _impl
    except ImportError:
        try:
            from greta.core.private_schemas import ensure_indexes as _impl
        except ImportError:
            return {"created": 0, "skipped": 0, "errors": []}
    try:
        return _impl()
    except Exception as exc:
        errors.append(str(exc)[:120])
        return {"created": 0, "skipped": 0, "errors": errors}


__all__ = ["ensure_indexes"]
