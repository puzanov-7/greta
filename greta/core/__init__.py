#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — публичное ядро.

Публичные компоненты:
  • interfaces   — абстракции моделей
  • data_store   — хранилище данных
  • ccxt_fetcher — загрузка OHLCV
  • db_*         — клиент LAVINA
  • singletons   — синглтоны (DataStore, БД, кэш)
  • di_container — фасад публичных сервисов

Приватные модули (forecast, optimizer, ml) — заглушки с NotImplementedError.
"""
__version__ = "1.0.0"
__all__ = []
