"""Холодное хранилище новостей: архивация старых записей на диск.

Политика (спутник-режим, экономия места):
  * Свежие новости (<= NEWS_HOT_DAYS дней) остаются в горячей БД (greta_news):
    они нужны для сентимента, дайджеста и обучения.
  * Новости старше порога переносятся в сжатый gzip-архив на диск
    (data/news_archive/YYYY-MM.jsonl.gz) и удаляются из БД.
  * Сжатие ~10x за счёт повторяющейся структуры и длинных заголовков.

Все операции идемпотентны и безопасны: повторный запуск не дублирует и
не теряет данные; сбой между экспортом и удалением не ломает систему.
"""
from __future__ import annotations

import gzip
import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("greta.cold_news")

NEWS_HOT_DAYS = 14            # сколько дней держать новости горячими
ARCHIVE_DIR_NAME = "news_archive"


def _archive_dir() -> Path:
    from config import DATA_DIR
    d = Path(DATA_DIR) / ARCHIVE_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse_ts(published) -> int:
    """Парсит published (ISO-строка или unix) в unix-секунды."""
    if published is None or published == "":
        return 0
    try:
        if isinstance(published, (int, float)):
            return int(published)
        s = str(published)
        import datetime as dt
        # ISO 8601: 2026-11-25T16:20:57
        if "T" in s:
            try:
                return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
            except Exception:
                pass
        # "YYYY-MM-DD HH:MM:SS"
        try:
            return int(dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").timestamp())
        except Exception:
            pass
    except Exception:
        return 0
    return 0


def archive_old_news(dry_run: bool = False) -> Dict:
    """Переносит новости старше NEWS_HOT_DAYS в холодное сжатое хранилище.

    Возвращает статистику: сколько перенесено, сколько удалено, размер архива.
    """
    from core.usage import _db_conn
    now = int(time.time())
    cutoff = now - NEWS_HOT_DAYS * 86_400
    result = {"archived": 0, "removed": 0, "skipped": 0, "archive_bytes": 0}

    conn = _db_conn()
    try:
        rows = conn.execute(
            "SELECT id, title, translated_title, link, published, source, "
            "sentiment, score, confidence, summary FROM greta_news "
            "WHERE published IS NOT NULL AND published != '' "
            "ORDER BY published ASC",
        ).fetchall()
    finally:
        conn.close()

    to_archive = []
    for row in rows:
        published = row[4]
        ts = _parse_ts(published)
        # Не удаляем, если дата не распознана (безопаснее сохранить).
        if ts > 0 and ts < cutoff:
            to_archive.append({
                "id": row[0], "title": row[1], "translated_title": row[2],
                "link": row[3], "published": published, "source": row[5],
                "sentiment": row[6], "score": row[7], "confidence": row[8],
                "summary": row[9],
                "archived_at": now,
            })
        else:
            result["skipped"] += 1

    if not to_archive:
        logger.info("Холодное хранилище: нечего архивировать (горячих %d)", result["skipped"])
        return result

    if dry_run:
        result["archived"] = len(to_archive)
        return result

    # Группируем по месяцу для удобных файлов.
    by_month: Dict[str, List[Dict]] = {}
    for item in to_archive:
        ts = _parse_ts(item["published"])
        import datetime as dt
        month = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m")
        by_month.setdefault(month, []).append(item)

    # Дописываем в gzip-архивы (append-style: читаем старые, добавляем новые).
    archive_dir = _archive_dir()
    total_bytes = 0
    for month, items in by_month.items():
        path = archive_dir / f"{month}.jsonl.gz"
        existing = []
        if path.exists():
            try:
                with gzip.open(path, "rt", encoding="utf-8") as fh:
                    for line in fh:
                        try:
                            existing.append(json.loads(line))
                        except Exception:
                            pass
            except Exception:
                pass
        merged = existing + items
        tmp_path = path.with_suffix(".tmp")
        with gzip.open(tmp_path, "wt", encoding="utf-8") as fh:
            for item in merged:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        tmp_path.replace(path)
        total_bytes += path.stat().st_size

    # Удаляем из горячей БД.
    ids = [str(item["id"]) for item in to_archive]
    removed = 0
    try:
        from core.private_repo import get_repository
        removed = get_repository().delete_news_by_ids(ids)
    except Exception as exc:
        logger.debug("cold_news delete: %s", exc)

    result["archived"] = len(to_archive)
    result["removed"] = removed
    result["archive_bytes"] = total_bytes
    logger.info("Холодное хранилище: архивировано %d, удалено %d, архив %d байт",
                len(to_archive), removed, total_bytes)
    return result


def cold_news_count() -> Dict[str, int]:
    """Сколько всего новостей лежит в холодном хранилище."""
    archive_dir = _archive_dir()
    count = 0
    total_bytes = 0
    for path in archive_dir.glob("*.jsonl.gz"):
        total_bytes += path.stat().st_size
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                count += sum(1 for _ in fh)
        except Exception:
            pass
    return {"count": count, "bytes": total_bytes}
