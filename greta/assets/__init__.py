# GRETA v1.0 — GRETA Assets – экспорт вспомогательных модулей
# -*- coding: utf-8 -*-
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
# ============================================================================
# Файл: assets/__init__.py
# ============================================================================
#!/usr/bin/env python3
"""
GRETA Assets – экспорт вспомогательных модулей
================================================================================
Содержит утилиты для перевода новостей и другие статические ресурсы.
================================================================================
"""
import logging
logger = logging.getLogger(__name__)
from typing import Dict, List, Optional, Any

from .news_translator import (
    translate_news,
    get_translator,
    NewsTranslator,
    NeuralTranslator,
    NeuralTokenizer,
)

__all__: list = [
    'translate_news',
    'get_translator',
    'NewsTranslator',
    'NeuralTranslator',
    'NeuralTokenizer',
]