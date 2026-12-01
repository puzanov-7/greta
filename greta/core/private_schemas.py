#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — DDL-схемы БД (ПРИВАТНО).

Полные схемы таблиц (структура, индексы, миграции) — коммерческая
тайна и не публикуются.

Этот модуль-заглушка оставляет публичный код работоспособным:
дашборд запускается, но коммерческие таблицы не создаются.

В приватной сборке файл заменяется полной реализацией.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def ensure_market_schema(conn) -> None:
    """Рыночные таблицы (OHLCV и т.п.) — приватная схема."""
    logger.debug("ensure_market_schema: приватная схема недоступна")


def ensure_news_archive_schema() -> None:
    """Таблица архива новостей — приватная схема."""
    logger.debug("ensure_news_archive_schema: приватная схема недоступна")


def ensure_helpers_schema(conn) -> None:
    """Вспомогательные таблицы (новости, макроснимки, индексы) — приватная схема."""
    logger.debug("ensure_helpers_schema: приватная схема недоступна")


def ensure_news_schema(conn) -> None:
    """Таблицы новостей — приватная схема."""
    logger.debug("ensure_news_schema: приватная схема недоступна")


def ensure_macro_schema(conn) -> None:
    """Таблицы макроданных — приватная схема."""
    logger.debug("ensure_macro_schema: приватная схема недоступна")


def ensure_candle_schema() -> None:
    """Таблица истории свечей — приватная схема."""
    logger.debug("ensure_candle_schema: приватная схема недоступна")


def ensure_indexes() -> dict:
    """Индексы БД — приватная схема."""
    logger.debug("ensure_indexes: приватная схема недоступна")
    return {"created": 0, "skipped": 0, "errors": []}


def ensure_app_schema(conn) -> None:
    """Служебные таблицы приложения — приватная схема."""
    logger.debug("ensure_app_schema: приватная схема недоступна")


__all__ = [
    "ensure_market_schema",
    "ensure_news_archive_schema",
    "ensure_helpers_schema",
    "ensure_news_schema",
    "ensure_macro_schema",
    "ensure_candle_schema",
    "ensure_indexes",
    "ensure_app_schema",
]
