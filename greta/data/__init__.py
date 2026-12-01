#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — GRETA Data Package – Экспорт модулей
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e

# ============================================================================
# УСТАНОВКА ПУТИ ДЛЯ ИМПОРТА config.py
# ============================================================================
import logging
logger = logging.getLogger(__name__)
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.absolute()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

"""
GRETA Data Package – Экспорт модулей
================================================================================
Экспортирует основные классы и функции из data.manager:
- HybridNewsFetcher
- RealMacroDataProvider
- get_news_fetcher
- get_macro_provider
- get_data_fetcher (заглушка для обратной совместимости)
================================================================================
"""

from .manager import (
    HybridNewsFetcher,
    RealMacroDataProvider,
    get_news_fetcher,
    get_macro_provider,
    get_data_fetcher,
)

__all__ = [
    'HybridNewsFetcher',
    'RealMacroDataProvider',
    'get_news_fetcher',
    'get_macro_provider',
    'get_data_fetcher',
]