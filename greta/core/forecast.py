"""GRETA — движок прогноза (публичная заглушка)."""
from __future__ import annotations


class ForecastEngine:
    def forecast(self, *a, **k):
        raise NotImplementedError(
            "Движок прогноза — коммерческая тайна. "
            "Используйте greta.services.forecast_service.ForecastService."
        )

class MultivariateForecastEngine(ForecastEngine):
    pass


def get_forecast_engine():
    raise NotImplementedError(
        "Движок прогноза — коммерческая тайна. "
        "Используйте greta.services.forecast_service.ForecastService."
    )
