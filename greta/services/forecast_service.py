#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — сервис прогнозирования (публичный интерфейс-заглушка).

Этот модуль определяет ПУБЛИЧНЫЙ контракт для прогноза
(класс ForecastResult и абстрактный ForecastService).

Готовая реализация ансамбля (алгоритм взвешивания, оптимизация весов,
обучение моделей) — коммерческая тайна и НЕ публикуется.

Публичного API на данный момент нет. Расширение финансовых
инструментов и диапазонов таймфреймов — в разработке.

Пример использования собственной реализации:

    from greta.services.forecast_service import (
        ForecastService, ForecastResult, NotImplementedForecastService,
    )

    class MyService(ForecastService):
        def forecast(self, symbol, timeframe="1h", horizon=6):
            return ForecastResult(
                symbol=symbol, timeframe=timeframe, horizon=horizon,
                forecast=0.0, confidence=0.0, direction="unknown",
            )

    svc = MyService()
    print(svc.forecast("XAUUSDT").direction)
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ForecastResult:
    """Результат прогноза."""

    symbol: str
    timeframe: str
    horizon: int
    forecast: float
    confidence: float
    direction: str
    models: dict = field(default_factory=dict)
    explanation: str = ""


class ForecastService(ABC):
    """Абстрактный контракт сервиса прогнозирования."""

    @abstractmethod
    def forecast(
        self, symbol: str, timeframe: str = "1h", horizon: int = 6
    ) -> ForecastResult:
        """Вернуть прогноз для символа."""
        raise NotImplementedError


class NotImplementedForecastService(ForecastService):
    """Заглушка: реализация ансамбля не входит в публичный репозиторий."""

    def forecast(
        self, symbol: str, timeframe: str = "1h", horizon: int = 6
    ) -> ForecastResult:
        raise NotImplementedError(
            "Реализация ансамбля — коммерческая тайна и не публикуется. "
            "Публичного API пока нет. См. docs/MODELS.md."
        )


_service: ForecastService | None = None


def get_forecast_service() -> ForecastService:
    """Синглтон сервиса прогноза.

    В публичной сборке — NotImplementedForecastService (реализация
    ансамбля не входит в репозиторий). В приватной сборке возвращает
    полноценный сервис.
    """
    global _service
    if _service is None:
        try:
            from core.private_forecast import PrivateForecastService  # type: ignore
            _service = PrivateForecastService()
        except ImportError:
            _service = NotImplementedForecastService()
    return _service


__all__ = [
    "ForecastResult",
    "ForecastService",
    "NotImplementedForecastService",
    "get_forecast_service",
]
