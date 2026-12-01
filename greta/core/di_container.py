#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — DI-контейнер (публичная упрощённая версия).

Полный DI-контейнер с графом зависимостей — приватный.
Здесь только фасад для публичных сервисов.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class GRETAFacade:
    """Фасад публичных сервисов."""

    @property
    def data_store(self):
        from .singletons import get_data_store
        return get_data_store()

    @property
    def db_pool(self):
        from .singletons import get_db_pool
        return get_db_pool()

    @property
    def cache(self):
        from .singletons import get_cache_manager
        return get_cache_manager()

    def forecast(self, *args, **kwargs):
        """Прогноз — реализация не входит в публичный репозиторий."""
        from ..services.forecast_service import ForecastService
        return ForecastService().forecast(*args, **kwargs)


_facade: Optional[GRETAFacade] = None


def get_greta() -> GRETAFacade:
    """Синглтон фасада."""
    global _facade
    if _facade is None:
        _facade = GRETAFacade()
    return _facade


__all__ = ["GRETAFacade", "get_greta"]
