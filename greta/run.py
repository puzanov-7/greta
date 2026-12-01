#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GRETA — точка входа (CLI).

Запуск:
    python -m greta.run              # 127.0.0.1:8050
    python -m greta.run --host 0.0.0.0 --port 8050
    python -m greta.dashboard        # тоже работает
"""
from __future__ import annotations

import argparse
import os
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="GRETA dashboard")
    parser.add_argument("--host", default=os.getenv("GRETA_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("GRETA_PORT", "8050")))
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    # dashboard.py использует абсолютные импорты (core.*, services.*) —
    # поэтому каталог greta/ должен быть в sys.path.
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)

    from greta.dashboard import app  # noqa: E402

    app.run(host=args.host, port=args.port, debug=args.debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
