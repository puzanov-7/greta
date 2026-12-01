#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — словарный переводчик (ПУБЛИЧНАЯ ЗАГЛУШКА).

Механизм — коммерческая тайна:
  • словарь финансовых терминов
  • правила дообучения на парах (EN, RU)
  • эвристики склонения и согласования

Публичная версия возвращает исходный текст.
"""
from __future__ import annotations

import logging
from typing import Dict

logger = logging.getLogger(__name__)


def translate(text: str, max_length: int = 256) -> str:
    """Возвращает исходный текст без перевода."""
    return text or ""


def all_learned_terms() -> Dict[str, str]:
    """Словарь терминов недоступен в публичной сборке."""
    return {}


def learn_from_opus(en: str, ru_opus: str) -> int:
    """Дообучение словаря недоступно в публичной сборке."""
    return 0


def save_state() -> None:
    return None


def load_state() -> None:
    return None


__all__ = ["translate", "all_learned_terms", "learn_from_opus",
           "save_state", "load_state"]
