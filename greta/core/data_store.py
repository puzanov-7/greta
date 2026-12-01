#!/usr/bin/env python3
# GRETA v1.0 — Хранилище данных в памяти с gzip-снимками на диск
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e

# ============================================================================
# УСТАНОВКА ПУТИ ДЛЯ ИМПОРТА config.py
# ============================================================================
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.absolute()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# -*- coding: utf-8 -*-
"""
GRETA Data Store v3.14 – УСТРАНЕНИЕ ОШИБКИ stat() ПРИ СОХРАНЕНИИ
================================================================================
- Добавлена защита от FileNotFoundError при логировании размера файла после сохранения.
- Обработка PermissionError с fallback на /tmp.
- Повторные попытки с экспоненциальной задержкой.
- Все временные метки приведены к UTC.
================================================================================
"""

import threading
import logging
import pickle
import gzip
import atexit
import time
import os
import shutil
import tempfile
import queue
from typing import Any, Dict, List, Optional, Union, Callable
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

# Импорт конфигурации
try:
    from config import DATA_DIR, CACHE_DIR, PRODUCTION_MODE
    DATASTORE_BACKUP_PATH = getattr(__import__('config'), 'DATASTORE_BACKUP_PATH', None)
    DATASTORE_AUTOSAVE_INTERVAL = getattr(__import__('config'), 'DATASTORE_AUTOSAVE_INTERVAL', 300)
    MIN_CANDLES_IN_CACHE = getattr(__import__('config'), 'MIN_CANDLES_IN_CACHE', 10)
except ImportError:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent.absolute()
    # ВАЖНО: не делаем `DATA_DIR = DATA_DIR` (самоссылка на несуществующее
    # имя приводит к NameError в fallback-ветке). Задаём конкретные пути.
    DATA_DIR = PROJECT_ROOT.parent / "data"
    CACHE_DIR = DATA_DIR / "cache"
    DATASTORE_BACKUP_PATH = DATA_DIR / "datastore_backup.pkl"
    DATASTORE_AUTOSAVE_INTERVAL = 300
    MIN_CANDLES_IN_CACHE = 10
    logging.warning("config.py not found, using fallback DataStore backup settings")

logger = logging.getLogger(__name__)


def _dump_state(obj, f):
    """Сжатие состояния: pickle -> gzip. Экономит диск ~2-4x."""
    with gzip.GzipFile(fileobj=f, mode='wb', compresslevel=5) as gz:
        pickle.dump(obj, gz, protocol=pickle.HIGHEST_PROTOCOL)


def _load_state(f):
    """Чтение сжатого состояния с fallback на обычный pickle."""
    try:
        with gzip.GzipFile(fileobj=f, mode='rb') as gz:
            return pickle.load(gz)
    except OSError:
        f.seek(0)
        return pickle.load(f)


class DataStore:
    """
    Потокобезопасное хранилище данных с автоматическим сохранением на диск.
    Поддерживает TTL для ключей (время жизни).

    Использует RLock для защиты всех операций чтения/записи.
    Данные хранятся в словаре _data по ключам.
    Сроки годности хранятся в _expiry (timestamp истечения).

    Доступные ключи:
        - 'market_data': pd.DataFrame с колонками open, high, low, close, volume
        - 'ticker_info': Dict с полями price, change_24h, high_24h, low_24h, timestamp
        - 'news': List[Dict] – список новостей
        - 'macro': Dict – макроэкономические показатели
        - 'forecast': Dict – результат прогноза с полями median, lower, upper и др.
        - 'btc_history': List[Dict] – история BTC
        - 'last_update_time': str – время последнего обновления (ISO-строка)
        - 'chart_data_{symbol}_{timeframe}': Dict – подготовленные данные для графика
        - 'chart_data_timestamp_{symbol}_{timeframe}': str – временная метка свежести
    """

    _instance: Optional['DataStore'] = None
    _lock: threading.RLock = threading.RLock()

    def __new__(cls) -> 'DataStore':
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        # Определяем путь к файлу бэкапа
        if DATASTORE_BACKUP_PATH is None:
            self._backup_path: Path = DATA_DIR / "datastore_backup.pkl"
        else:
            self._backup_path = Path(DATASTORE_BACKUP_PATH)

        # Убедимся, что родительская директория существует
        self._backup_path.parent.mkdir(parents=True, exist_ok=True)

        self._data: Dict[str, Any] = {}
        self._expiry: Dict[str, float] = {}  # ключ -> timestamp истечения (unix time)
        self._data_lock: threading.RLock = threading.RLock()
        self._stats: Dict[str, Any] = {
            'created_at': datetime.now(timezone.utc).isoformat(),
            'last_clear': None,
            'total_sets': 0,
            'total_gets': 0,
            'last_save': None,
            'last_load': None,
        }

        self._autosave_interval: int = DATASTORE_AUTOSAVE_INTERVAL
        self._stop_autosave: bool = False
        self._autosave_thread: Optional[threading.Thread] = None

        # Воркер для сохранения (очередь)
        self._save_queue: queue.Queue = queue.Queue(maxsize=100)
        self._stop_save_worker: bool = False
        self._save_worker_thread: Optional[threading.Thread] = None
        self._start_save_worker()

        # Загружаем сохранённое состояние при инициализации
        self._load_from_disk()

        # Запускаем автосохранение
        self._start_autosave()

        # Регистрируем сохранение при завершении
        atexit.register(self._save_on_exit)

        logger.info(f"DataStore v3.14 initialized, backup file: {self._backup_path}, autosave interval: {self._autosave_interval}s, save queue worker started")

    # ========================================================================
    # ВОРКЕР ДЛЯ СОХРАНЕНИЯ (ОЧЕРЕДЬ)
    # ========================================================================

    def _start_save_worker(self) -> None:
        """Запускает фоновый поток-воркер для обработки команд сохранения."""
        self._stop_save_worker = False
        self._save_worker_thread = threading.Thread(target=self._save_worker_loop, daemon=True)
        self._save_worker_thread.start()
        logger.debug("Save worker thread started")

    def _save_worker_loop(self) -> None:
        """Цикл воркера: ждёт команды из очереди и выполняет сохранение."""
        while not self._stop_save_worker:
            try:
                command = self._save_queue.get(timeout=1.0)
                if command == 'save':
                    self._save_to_disk()
                elif command == 'shutdown':
                    self._save_to_disk()
                    break
                self._save_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error in save worker: {e}", exc_info=True)

    def _enqueue_save(self) -> None:
        """Ставит команду сохранения в очередь."""
        try:
            self._save_queue.put('save', block=False)
            logger.debug("Save command enqueued")
        except queue.Full:
            logger.warning("Save queue is full, performing synchronous save")
            self._save_to_disk()

    def stop_save_worker(self, timeout: float = 5.0) -> None:
        """Останавливает воркер сохранения."""
        self._stop_save_worker = True
        try:
            self._save_queue.put('shutdown', block=True, timeout=2.0)
        except queue.Full:
            while not self._save_queue.empty():
                try:
                    self._save_queue.get_nowait()
                    self._save_queue.task_done()
                except queue.Empty:
                    break
            self._save_queue.put('shutdown')
        if self._save_worker_thread and self._save_worker_thread.is_alive():
            self._save_worker_thread.join(timeout=timeout)
            if self._save_worker_thread.is_alive():
                logger.warning("Save worker did not stop in time")

    # ========================================================================
    # ВНУТРЕННИЕ МЕТОДЫ ДЛЯ РАБОТЫ С ДИСКОМ
    # ========================================================================

    def _load_from_disk(self) -> None:
        """Восстанавливает состояние хранилища из файла бэкапа (включая expiry)."""
        if not self._backup_path.exists():
            logger.info("No backup file found, starting with empty DataStore")
            return

        try:
            with open(self._backup_path, 'rb') as f:
                saved_data = _load_state(f)
            if not isinstance(saved_data, dict):
                logger.warning("Backup file does not contain a dictionary, ignoring")
                return

            with self._data_lock:
                self._data = saved_data.get('data', {})
                self._expiry = saved_data.get('expiry', {})
                # Если expiry отсутствует в старом бэкапе, создаём пустой
                if not isinstance(self._expiry, dict):
                    self._expiry = {}
                self._stats = saved_data.get('stats', self._stats)
                self._stats['last_load'] = datetime.now(timezone.utc).isoformat()

            logger.info(f"DataStore restored from backup: {len(self._data)} keys, {len(self._expiry)} expiry entries")
        except Exception as e:
            logger.error(f"Failed to load DataStore from backup: {e}", exc_info=True)

    def _save_direct(self, data_copy: Dict, expiry_copy: Dict, stats_copy: Dict) -> bool:
        """Прямая запись без временного файла (fallback)."""
        try:
            self._backup_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._backup_path, 'wb') as f:
                _dump_state({'data': data_copy, 'expiry': expiry_copy, 'stats': stats_copy}, f)
                f.flush()
                os.fsync(f.fileno())
            if self._backup_path.exists() and self._backup_path.stat().st_size > 0:
                with self._data_lock:
                    self._stats['last_save'] = stats_copy.get('last_save', datetime.now(timezone.utc).isoformat())
                logger.debug("DataStore saved directly (fallback) successfully")
                return True
            else:
                logger.error("Fallback save produced empty file")
                return False
        except PermissionError as e:
            logger.error(f"Permission error in direct save: {e}")
            # Попытка сохранить в /tmp
            try:
                tmp_path = Path('/tmp') / 'datastore_backup_fallback.pkl'
                with open(tmp_path, 'wb') as f:
                    _dump_state({'data': data_copy, 'expiry': expiry_copy, 'stats': stats_copy}, f)
                    f.flush()
                    os.fsync(f.fileno())
                logger.info(f"DataStore saved to fallback location: {tmp_path}")
                return True
            except Exception as e2:
                logger.error(f"Failed to save to fallback location: {e2}")
                return False
        except Exception as e:
            logger.error(f"Direct save failed: {e}")
            return False

    def _save_to_disk(self) -> None:
        """Сохраняет состояние хранилища на диск (включая expiry)."""
        data_copy = {}
        expiry_copy = {}
        stats_copy = {}
        temp_file = None
        try:
            self._backup_path.parent.mkdir(parents=True, exist_ok=True)

            with self._data_lock:
                data_copy = self._data.copy()
                expiry_copy = self._expiry.copy()
                stats_copy = self._stats.copy()
                stats_copy['last_save'] = datetime.now(timezone.utc).isoformat()

            # ИСПРАВЛЕНИЕ: если основная директория недоступна для записи, используем /tmp
            temp_dir = self._backup_path.parent
            if not os.access(str(temp_dir), os.W_OK):
                temp_dir = Path('/tmp')
                logger.warning(f"Основная директория недоступна для записи, используем {temp_dir} для временного файла")

            max_attempts = 5
            write_success = False

            for attempt in range(max_attempts):
                try:
                    temp_fd, temp_path = tempfile.mkstemp(
                        suffix='.tmp',
                        dir=str(temp_dir),
                        prefix='datastore_'
                    )
                    temp_file = Path(temp_path)
                    os.close(temp_fd)

                    with open(temp_path, 'wb') as f:
                        _dump_state({'data': data_copy, 'expiry': expiry_copy, 'stats': stats_copy}, f)
                        f.flush()
                        os.fsync(f.fileno())

                    if temp_file.exists() and temp_file.stat().st_size > 0:
                        write_success = True
                        break
                    else:
                        logger.warning(f"Temporary file {temp_path} is empty or missing, attempt {attempt+1}/{max_attempts}")
                        if temp_file.exists():
                            temp_file.unlink()
                        time.sleep(0.5 * (attempt + 1))
                except PermissionError as e:
                    logger.warning(f"Permission error on attempt {attempt+1}/{max_attempts}: {e}")
                    if temp_file and temp_file.exists():
                        temp_file.unlink()
                    if attempt == max_attempts - 1:
                        # Последняя попытка – пробуем сохранить напрямую в /tmp
                        try:
                            fallback_path = Path('/tmp') / 'datastore_backup_fallback.pkl'
                            with open(fallback_path, 'wb') as f:
                                _dump_state({'data': data_copy, 'expiry': expiry_copy, 'stats': stats_copy}, f)
                                f.flush()
                                os.fsync(f.fileno())
                            logger.info(f"DataStore saved to fallback location: {fallback_path}")
                            write_success = True
                            break
                        except Exception as e2:
                            logger.error(f"Fallback save to /tmp failed: {e2}")
                    else:
                        time.sleep(0.5 * (attempt + 1))
                except Exception as e:
                    logger.warning(f"Write attempt {attempt+1}/{max_attempts} failed: {e}")
                    if temp_file and temp_file.exists():
                        try:
                            temp_file.unlink()
                        except Exception:
                            pass
                    if attempt == max_attempts - 1:
                        # Последняя попытка – fallback на прямую запись
                        logger.error(f"Failed to write temporary file after {max_attempts} attempts")
                        self._save_direct(data_copy, expiry_copy, stats_copy)
                        return
                    time.sleep(0.5 * (attempt + 1))

            if not write_success or not temp_file or not temp_file.exists():
                logger.error(f"Failed to write temporary file after {max_attempts} attempts")
                self._save_direct(data_copy, expiry_copy, stats_copy)
                return

            # Перемещение (с fallback на shutil.copy2)
            move_success = False
            for attempt in range(3):
                try:
                    if os.name == 'nt' and self._backup_path.exists():
                        self._backup_path.unlink()
                    os.replace(str(temp_file), str(self._backup_path))
                    move_success = True
                    break
                except PermissionError as e:
                    logger.warning(f"Permission error on move attempt {attempt+1}/3: {e}")
                    time.sleep(0.5 * (attempt + 1))
                    if attempt == 2:
                        try:
                            shutil.copy2(str(temp_file), str(self._backup_path))
                            logger.info("Used shutil.copy2 fallback for save")
                            move_success = True
                            if temp_file.exists():
                                temp_file.unlink()
                            break
                        except Exception as e2:
                            logger.error(f"Fallback copy failed: {e2}")
                except Exception as e:
                    logger.warning(f"Move attempt {attempt+1}/3 failed: {e}")
                    if not temp_file.exists():
                        logger.error(f"Temporary file {temp_file} disappeared before move")
                        break
                    time.sleep(0.5 * (attempt + 1))
                    if attempt == 2:
                        try:
                            shutil.copy2(str(temp_file), str(self._backup_path))
                            logger.info("Used shutil.copy2 fallback for save")
                            move_success = True
                            if temp_file.exists():
                                temp_file.unlink()
                            break
                        except Exception as e2:
                            logger.error(f"Fallback copy failed: {e2}")

            if move_success:
                with self._data_lock:
                    self._stats['last_save'] = stats_copy['last_save']
                # ИСПРАВЛЕНИЕ: защита от FileNotFoundError при логировании размера
                try:
                    if self._backup_path.exists():
                        size = self._backup_path.stat().st_size / 1024
                        logger.debug(f"DataStore saved to disk: {len(data_copy)} keys, {len(expiry_copy)} expiry entries, size: {size:.2f} KB")
                    else:
                        logger.debug(f"DataStore saved to disk: {len(data_copy)} keys, {len(expiry_copy)} expiry entries (size unknown)")
                except Exception as e:
                    logger.warning(f"Could not stat backup file: {e}")
                    logger.debug(f"DataStore saved to disk: {len(data_copy)} keys, {len(expiry_copy)} expiry entries (size unavailable)")
            else:
                logger.error("Failed to move temporary file, trying direct write")
                self._save_direct(data_copy, expiry_copy, stats_copy)

        except Exception as e:
            logger.error(f"Failed to save DataStore to disk: {e}", exc_info=True)
            try:
                if temp_file and temp_file.exists():
                    temp_file.unlink()
            except Exception:
                pass
            try:
                self._save_direct(data_copy, expiry_copy, stats_copy)
            except Exception:
                pass

    def _save_on_exit(self) -> None:
        """Сохраняет состояние при завершении программы."""
        logger.info("Saving DataStore on exit...")
        self._stop_autosave = True
        if self._autosave_thread is not None and self._autosave_thread.is_alive():
            self._autosave_thread.join(timeout=2.0)
        self.stop_save_worker(timeout=5.0)
        self._save_to_disk()

    def _start_autosave(self) -> None:
        """Запускает периодическое автосохранение."""
        if self._autosave_interval <= 0:
            logger.info("Autosave disabled (interval <= 0)")
            return

        def _autosave_loop() -> None:
            while not self._stop_autosave:
                time.sleep(self._autosave_interval)
                if not self._stop_autosave:
                    self._enqueue_save()

        self._autosave_thread = threading.Thread(target=_autosave_loop, daemon=True)
        self._autosave_thread.start()
        logger.info(f"Autosave thread started (interval: {self._autosave_interval}s)")

    # ========================================================================
    # МЕТОД ДЛЯ ОЧИСТКИ ДАННЫХ (УДАЛЕНИЕ ДУБЛИКАТОВ ИНДЕКСА)
    # ========================================================================

    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Удаляет дубликаты индекса и сортирует DataFrame."""
        if df is None or not isinstance(df, pd.DataFrame) or df.empty:
            return df
        df_clean = df[~df.index.duplicated(keep='last')]
        df_clean = df_clean.sort_index()
        return df_clean

    # ========================================================================
    # ПУБЛИЧНЫЕ МЕТОДЫ (С СОХРАНЕНИЕМ ЧЕРЕЗ ОЧЕРЕДЬ)
    # ========================================================================

    def _ensure_initialized(self) -> None:
        """Защита от частичной инициализации."""
        if not hasattr(self, '_data'):
            self._data = {}
            self._expiry = {}
            self._data_lock = threading.RLock()
            self._stats = {
                'created_at': datetime.now(timezone.utc).isoformat(),
                'last_clear': None,
                'total_sets': 0,
                'total_gets': 0,
                'last_save': None,
                'last_load': None,
            }
            if not hasattr(self, '_save_queue'):
                self._save_queue = queue.Queue(maxsize=100)
                self._stop_save_worker = False
                self._start_save_worker()

    def set(self, key: str, value: Any, ttl: Optional[int] = None, autosave: bool = True) -> None:
        """
        Устанавливает значение по ключу.

        Args:
            key: Строковый ключ
            value: Любое значение
            ttl: Время жизни в секундах (None — бессрочно)
            autosave: Если True, инициирует сохранение на диск
        """
        self._ensure_initialized()
        if isinstance(value, pd.DataFrame):
            value = self._clean_dataframe(value)

        with self._data_lock:
            self._data[key] = value
            if ttl is not None and ttl > 0:
                self._expiry[key] = time.time() + ttl
            else:
                self._expiry.pop(key, None)
            self._stats['total_sets'] += 1
            logger.debug(f"DataStore set: {key} (type: {type(value).__name__}, ttl={ttl})")
            if autosave:
                self._enqueue_save()

    def get(self, key: str, default: Any = None) -> Any:
        """
        Возвращает значение по ключу, проверяя срок годности.

        Args:
            key: Строковый ключ
            default: Значение по умолчанию

        Returns:
            Значение или default
        """
        self._ensure_initialized()
        with self._data_lock:
            self._stats['total_gets'] += 1
            # Проверяем истечение срока
            if key in self._expiry and time.time() > self._expiry[key]:
                # Срок истёк — удаляем
                del self._data[key]
                del self._expiry[key]
                logger.debug(f"DataStore: key '{key}' expired and removed")
                return default
            return self._data.get(key, default)

    def delete(self, key: str, autosave: bool = True) -> None:
        """Удаляет ключ из хранилища."""
        self._ensure_initialized()
        with self._data_lock:
            if key in self._data:
                del self._data[key]
                self._expiry.pop(key, None)
                logger.debug(f"DataStore delete: {key}")
                if autosave:
                    self._enqueue_save()

    def delete_by_prefix(self, prefix: str, autosave: bool = True) -> int:
        """
        Удаляет все ключи, начинающиеся с указанного префикса.

        Args:
            prefix: Префикс для удаления
            autosave: Сохранять ли после удаления

        Returns:
            int: Количество удалённых ключей
        """
        self._ensure_initialized()
        with self._data_lock:
            keys_to_delete = [k for k in self._data if k.startswith(prefix)]
            for k in keys_to_delete:
                del self._data[k]
                self._expiry.pop(k, None)
            if keys_to_delete:
                logger.info(f"DataStore delete_by_prefix: удалено {len(keys_to_delete)} ключей с префиксом '{prefix}'")
                if autosave:
                    self._enqueue_save()
            return len(keys_to_delete)

    def clear(self, autosave: bool = True) -> None:
        """Очищает всё хранилище (включая expiry)."""
        self._ensure_initialized()
        with self._data_lock:
            self._data.clear()
            self._expiry.clear()
            self._stats['last_clear'] = datetime.now(timezone.utc).isoformat()
            logger.info("DataStore cleared")
            if autosave:
                self._enqueue_save()

    def get_all(self) -> Dict[str, Any]:
        """Возвращает копию всех данных (без учёта expiry)."""
        self._ensure_initialized()
        with self._data_lock:
            return self._data.copy()

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику использования хранилища."""
        self._ensure_initialized()
        with self._data_lock:
            stats = self._stats.copy()
            stats['current_keys'] = list(self._data.keys())
            stats['current_size'] = len(self._data)
            stats['expiry_count'] = len(self._expiry)
            if self._backup_path.exists():
                stats['backup_size_bytes'] = self._backup_path.stat().st_size
            else:
                stats['backup_size_bytes'] = 0
            stats['save_queue_size'] = self._save_queue.qsize()
            stats['save_worker_alive'] = self._save_worker_thread.is_alive() if self._save_worker_thread else False
            return stats

    # ========================================================================
    # МЕТОДЫ ДЛЯ ПРИНУДИТЕЛЬНОГО СОХРАНЕНИЯ/ЗАГРУЗКИ
    # ========================================================================

    def save_to_disk(self) -> None:
        """Принудительно сохраняет состояние на диск (синхронно)."""
        self._save_to_disk()

    def load_from_disk(self) -> bool:
        """Принудительно загружает состояние с диска (синхронно)."""
        self._load_from_disk()
        return self._backup_path.exists()

    # ========================================================================
    # МЕТОДЫ ДЛЯ ПРОВЕРКИ ЦЕЛОСТНОСТИ ДАННЫХ
    # ========================================================================

    def is_data_sufficient(self, key: str, min_rows: int = None) -> bool:
        if min_rows is None:
            min_rows = MIN_CANDLES_IN_CACHE
        data = self.get(key)
        if data is None:
            return False
        if isinstance(data, pd.DataFrame):
            return len(data) >= min_rows
        if isinstance(data, (list, dict)):
            return len(data) > 0
        return True

    def get_dataframe_length(self, key: str) -> int:
        data = self.get(key)
        if isinstance(data, pd.DataFrame):
            return len(data)
        return 0

    def ensure_data_integrity(self, keys: Optional[List[str]] = None,
                              min_rows: Optional[int] = None) -> Dict[str, bool]:
        if min_rows is None:
            min_rows = MIN_CANDLES_IN_CACHE
        result = {}
        with self._data_lock:
            if keys is None:
                for k, v in self._data.items():
                    if isinstance(v, pd.DataFrame):
                        result[k] = len(v) >= min_rows
            else:
                for k in keys:
                    data = self._data.get(k)
                    if isinstance(data, pd.DataFrame):
                        result[k] = len(data) >= min_rows
                    else:
                        result[k] = False
        return result

    # ========================================================================
    # Рыночные данные (OHLCV)
    # ========================================================================

    def get_market_data(self) -> pd.DataFrame:
        df = self.get('market_data')
        if df is None:
            return pd.DataFrame()
        if not isinstance(df, pd.DataFrame):
            logger.warning("market_data is not a DataFrame, returning empty")
            return pd.DataFrame()
        return df

    def set_market_data(self, df: pd.DataFrame) -> None:
        if df is not None and not isinstance(df, pd.DataFrame):
            raise TypeError("market_data must be a pandas DataFrame or None")
        if isinstance(df, pd.DataFrame):
            df = self._clean_dataframe(df)
        self.set('market_data', df)

    def update_market_data(self, updater: Callable[[pd.DataFrame], pd.DataFrame]) -> bool:
        self._ensure_initialized()
        with self._data_lock:
            try:
                df = self.get_market_data()
                new_df = updater(df)
                if new_df is not None:
                    if isinstance(new_df, pd.DataFrame):
                        new_df = self._clean_dataframe(new_df)
                    self._data['market_data'] = new_df
                    self._stats['total_sets'] += 1
                    logger.debug("Market data updated atomically")
                    self._enqueue_save()
                    return True
                return False
            except Exception as e:
                logger.error(f"Failed to update market data: {e}", exc_info=True)
                return False

    # ========================================================================
    # Информация о тикере
    # ========================================================================

    def get_ticker_info(self) -> Dict:
        info = self.get('ticker_info')
        if info is None:
            return {}
        if not isinstance(info, dict):
            logger.warning("ticker_info is not a dict, returning empty")
            return {}
        return info

    def set_ticker_info(self, info: Dict) -> None:
        if info is not None and not isinstance(info, dict):
            raise TypeError("ticker_info must be a dict or None")
        self.set('ticker_info', info)

    # ========================================================================
    # Новости
    # ========================================================================

    def get_news(self) -> List[Dict]:
        news = self.get('news')
        if news is None:
            return []
        if not isinstance(news, list):
            logger.warning("news is not a list, returning empty")
            return []
        return news

    def set_news(self, news: List[Dict]) -> None:
        if news is not None and not isinstance(news, list):
            raise TypeError("news must be a list or None")
        self.set('news', news)

    def add_news(self, new_articles: List[Dict]) -> int:
        self._ensure_initialized()
        with self._data_lock:
            current = self.get_news()
            existing_titles = {a.get('title', '') for a in current}
            added = 0
            for article in new_articles:
                title = article.get('title', '')
                if title and title not in existing_titles:
                    current.append(article)
                    existing_titles.add(title)
                    added += 1
            if added > 0:
                self._data['news'] = current
                self._stats['total_sets'] += 1
                logger.debug(f"Added {added} new articles")
                self._enqueue_save()
            return added

    # ========================================================================
    # Макроэкономические данные
    # ========================================================================

    def get_macro(self) -> Dict:
        macro = self.get('macro')
        if macro is None:
            return {}
        if not isinstance(macro, dict):
            logger.warning("macro is not a dict, returning empty")
            return {}
        return macro

    def set_macro(self, macro: Dict) -> None:
        if macro is not None and not isinstance(macro, dict):
            raise TypeError("macro must be a dict or None")
        self.set('macro', macro)

    # ========================================================================
    # Прогноз
    # ========================================================================

    def get_forecast(self) -> Optional[Dict]:
        forecast = self.get('forecast')
        if forecast is None:
            return None
        if not isinstance(forecast, dict):
            logger.warning("forecast is not a dict, returning None")
            return None
        return forecast

    def set_forecast(self, forecast: Dict) -> None:
        if forecast is not None and not isinstance(forecast, dict):
            raise TypeError("forecast must be a dict or None")
        self.set('forecast', forecast)

    def is_forecast_valid(self) -> bool:
        forecast = self.get_forecast()
        if not forecast:
            return False
        if forecast.get('status') != 'success':
            return False
        median = forecast.get('median')
        if median is None:
            return False
        if isinstance(median, dict) and not median:
            return False
        if isinstance(median, pd.Series) and median.empty:
            return False
        return True

    # ========================================================================
    # История индексов и активов
    # ========================================================================

    def get_indices_history(self, index_name: str) -> List[Dict]:
        key = f"{index_name}_history"
        history = self.get(key)
        if history is None:
            return []
        if not isinstance(history, list):
            logger.warning(f"{key} is not a list, returning empty")
            return []
        return history

    def set_indices_history(self, index_name: str, history: List[Dict]) -> None:
        key = f"{index_name}_history"
        if history is not None and not isinstance(history, list):
            raise TypeError(f"{key} must be a list or None")
        self.set(key, history)

    def get_btc_history(self) -> List[Dict]:
        return self.get_indices_history('btc')

    def set_btc_history(self, history: List[Dict]) -> None:
        self.set_indices_history('btc', history)

    def add_index_point(self, index_name: str, timestamp: str, price: float,
                        max_history: int = 500) -> bool:
        self._ensure_initialized()
        key = f"{index_name}_history"
        with self._data_lock:
            history = self.get(key)
            if history is None:
                history = []
            if not isinstance(history, list):
                history = []
            history.append({'timestamp': timestamp, 'price': price})
            if len(history) > max_history:
                history = history[-max_history:]
            self._data[key] = history
            self._stats['total_sets'] += 1
            self._enqueue_save()
            return True

    # ========================================================================
    # Прогноз для других символов (многомерный)
    # ========================================================================

    def get_forecast_for_symbol(self, symbol: str) -> Optional[Dict]:
        key = f"forecast_{symbol.lower()}"
        forecast = self.get(key)
        if forecast is not None and not isinstance(forecast, dict):
            logger.warning(f"forecast_{symbol} is not a dict, returning None")
            return None
        return forecast

    def set_forecast_for_symbol(self, symbol: str, forecast: Dict) -> None:
        if forecast is not None and not isinstance(forecast, dict):
            raise TypeError("forecast must be a dict or None")
        key = f"forecast_{symbol.lower()}"
        self.set(key, forecast)

    def get_all_multivariate_forecasts(self) -> Dict[str, Dict]:
        result = {}
        with self._data_lock:
            for key, value in self._data.items():
                if key.startswith('forecast_') and isinstance(value, dict):
                    symbol = key[9:]
                    result[symbol.upper()] = value
        return result

    # ========================================================================
    # Данные для других символов
    # ========================================================================

    def get_market_data_for_symbol(self, symbol: str) -> pd.DataFrame:
        key = f"market_data_{symbol.lower()}"
        df = self.get(key)
        if df is None:
            return pd.DataFrame()
        if not isinstance(df, pd.DataFrame):
            logger.warning(f"market_data_{symbol} is not a DataFrame, returning empty")
            return pd.DataFrame()
        return df

    def set_market_data_for_symbol(self, symbol: str, df: pd.DataFrame) -> None:
        if df is not None and not isinstance(df, pd.DataFrame):
            raise TypeError(f"market_data_{symbol} must be a pandas DataFrame or None")
        if isinstance(df, pd.DataFrame):
            df = self._clean_dataframe(df)
        key = f"market_data_{symbol.lower()}"
        self.set(key, df)

    # ========================================================================
    # Время последнего обновления
    # ========================================================================

    def get_last_update_time(self) -> Optional[str]:
        return self.get('last_update_time')

    def set_last_update_time(self, timestamp: str) -> None:
        if timestamp is not None and not isinstance(timestamp, str):
            raise TypeError("timestamp must be a string or None")
        self.set('last_update_time', timestamp)

    def update_last_update_time(self) -> None:
        self.set_last_update_time(datetime.now(timezone.utc).isoformat())

    # ========================================================================
    # МЕТОДЫ ДЛЯ РАБОТЫ С ПОДГОТОВЛЕННЫМИ ДАННЫМИ ГРАФИКОВ (chart_data)
    # ========================================================================

    def get_chart_data(self, symbol: str, timeframe: str) -> Optional[Dict]:
        key = f"chart_data_{symbol}_{timeframe}"
        return self.get(key)

    def set_chart_data(self, symbol: str, timeframe: str, data: Dict) -> None:
        key = f"chart_data_{symbol}_{timeframe}"
        data['_timestamp'] = datetime.now(timezone.utc).isoformat()
        self.set(key, data, autosave=False)
        ts_key = f"chart_data_timestamp_{symbol}_{timeframe}"
        self.set(ts_key, data['_timestamp'], autosave=False)

    def is_chart_data_fresh(self, symbol: str, timeframe: str, max_age_seconds: int = 120) -> bool:
        ts_key = f"chart_data_timestamp_{symbol}_{timeframe}"
        ts_str = self.get(ts_key)
        if not ts_str:
            return False
        try:
            dt = datetime.fromisoformat(ts_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - dt).total_seconds()
            return age < max_age_seconds
        except Exception:
            return False

    # ========================================================================
    # Методы для проверки наличия данных
    # ========================================================================

    def has_market_data(self) -> bool:
        df = self.get_market_data()
        return df is not None and not df.empty

    def has_news(self) -> bool:
        news = self.get_news()
        return news is not None and len(news) > 0

    def has_macro(self) -> bool:
        macro = self.get_macro()
        return macro is not None and len(macro) > 0

    def has_forecast(self) -> bool:
        return self.is_forecast_valid()

    # ========================================================================
    # Очистка устаревших данных
    # ========================================================================

    def cleanup_old_news(self, max_age_hours: int = 72) -> int:
        self._ensure_initialized()
        with self._data_lock:
            news = self.get_news()
            if not news:
                return 0
            cutoff = datetime.now(timezone.utc) - pd.Timedelta(hours=max_age_hours)
            removed = 0
            filtered = []
            for article in news:
                published = article.get('published')
                if published:
                    try:
                        pub_date = pd.to_datetime(published, utc=True)
                        if pub_date >= cutoff:
                            filtered.append(article)
                        else:
                            removed += 1
                    except Exception:
                        filtered.append(article)
                else:
                    filtered.append(article)
            if removed > 0:
                self._data['news'] = filtered
                self._stats['total_sets'] += 1
                logger.info(f"Cleaned up {removed} old news articles")
                self._enqueue_save()
            return removed

    def cleanup_old_indices(self, max_points: int = 500) -> Dict[str, int]:
        self._ensure_initialized()
        removed = {}
        index_names = ['btc']
        for index_name in index_names:
            key = f"{index_name}_history"
            with self._data_lock:
                history = self.get(key)
                if history and isinstance(history, list) and len(history) > max_points:
                    removed_count = len(history) - max_points
                    self._data[key] = history[-max_points:]
                    self._stats['total_sets'] += 1
                    removed[index_name] = removed_count
        if removed:
            self._enqueue_save()
        return removed


# ============================================================================
# ГЛОБАЛЬНЫЙ ЭКЗЕМПЛЯР И ФАБРИЧНАЯ ФУНКЦИЯ
# ============================================================================

_data_store: Optional[DataStore] = None
_data_store_lock: threading.Lock = threading.Lock()


def get_data_store() -> DataStore:
    """
    Возвращает глобальный экземпляр DataStore (синглтон).

    Returns:
        DataStore: Единственный экземпляр хранилища данных.
    """
    global _data_store
    if _data_store is None:
        with _data_store_lock:
            if _data_store is None:
                _data_store = DataStore()
                logger.info("Global DataStore instance created")
    return _data_store


# ============================================================================
# ЭКСПОРТ
# ============================================================================

__all__ = [
    'DataStore',
    'get_data_store',
]