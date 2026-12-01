"""GRETA — асинхронный прогноз (публичная заглушка)."""
from enum import Enum

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"

class AsyncForecastExecutor:
    def submit(self, *a, **k):
        raise NotImplementedError("Асинхронный прогноз не входит в публичный репозиторий.")

def get_forecast_executor():
    return AsyncForecastExecutor()
