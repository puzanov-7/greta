#!/usr/bin/env python3
"""Пример: перевод финансовых новостей EN→RU."""
from greta.assets.news_translator import translate

articles = [
    "Gold prices surge as Fed signals rate cuts",
    "Bitcoin drops below $90,000 amid market selloff",
    "Dollar strengthens on hawkish Fed commentary",
]

for a in articles:
    print(f"EN: {a}")
    print(f"RU: {translate(a)}\n")
