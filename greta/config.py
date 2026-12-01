#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — Конфигурация GRETA: таймфреймы, TTL, веса моделей, лимиты
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
"""
GRETA Configuration – единый файл конфигурации
================================================================================
Все настройки загружаются из переменных окружения (.env).
Значения по умолчанию указаны на случай отсутствия переменных.

ИЗМЕНЕНИЯ (2026-09-02):
- Добавлены словари FORECAST_CACHE_TTL_BY_TIMEFRAME и MODEL_RETRAIN_INTERVAL_BY_TIMEFRAME
  для индивидуальных настроек по таймфреймам.
- Добавлены функции-геттеры get_forecast_ttl() и get_model_retrain_interval().
- Увеличен FORECAST_OVERLAP_CANDLES до 4 для упреждающего запуска прогнозов.
- Уменьшен FORECAST_UPDATE_CHECK_INTERVAL до 10 секунд для приоритета прогнозов.
- Добавлена настройка TMPDIR для Prophet и других компонентов, использующих временные файлы.
- ДОБАВЛЕН словарь DISPLAY_LIMITS для ограничения отображаемых свечей на графике.
================================================================================
"""

import os
import json
import tempfile
import sys
import logging
from pathlib import Path
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*args, **kwargs):
        return False

# ----------------------------------------------------------------------------
# 0. ДИАГНОСТИКА ЗАГРУЗКИ .env
# ----------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.absolute()

ENV_FILE = PROJECT_ROOT / ".env"
ROOT_ENV_FILE = PROJECT_ROOT.parent / ".env"
for _env in (ROOT_ENV_FILE, ENV_FILE):
    if _env.exists():
        load_dotenv(_env, override=True)
        print(f"✅ .env файл загружен: {_env}", file=sys.stderr)
if not ENV_FILE.exists() and not ROOT_ENV_FILE.exists():
    print(f"⚠️ Файл .env не найден ({ENV_FILE}), используются значения по умолчанию", file=sys.stderr)
    load_dotenv(override=True)

# ----------------------------------------------------------------------------
# 1. ОСНОВНЫЕ ПАРАМЕТРЫ
# ----------------------------------------------------------------------------
VERSION = os.environ.get('GRETA_VERSION', '1.0')
PRODUCTION_MODE = os.environ.get('GRETA_PRODUCTION', 'false').lower() == 'true'
DEBUG = not PRODUCTION_MODE
BACKGROUND_RETRY_ATTEMPTS = int(os.environ.get('BACKGROUND_RETRY_ATTEMPTS', 5))
BACKGROUND_RETRY_BASE_DELAY = int(os.environ.get('BACKGROUND_RETRY_BASE_DELAY', 2))

# ----------------------------------------------------------------------------
# 2. КОМПАНИЯ
# ----------------------------------------------------------------------------
COMPANY_NAME = os.environ.get('COMPANY_NAME', 'ООО "КВАНТЪ"')
COMPANY_INN = os.environ.get('COMPANY_INN', '5024262519')
COMPANY_OGRN = os.environ.get('COMPANY_OGRN', '1265000044748')
COMPANY_EMAIL = os.environ.get('COMPANY_EMAIL', 'llc-kvantt@yandex.ru')
COMPANY_WEBSITE = os.environ.get('COMPANY_WEBSITE', 'www.квантъ.рф')

# ----------------------------------------------------------------------------
# 3. ПУТИ К ДИРЕКТОРИЯМ (единая папка данных проекта)
# ----------------------------------------------------------------------------
_UNIFIED_DATA = PROJECT_ROOT.parent / "data"
DATA_DIR = Path(os.environ.get('GRETA_DATA_DIR', str(_UNIFIED_DATA)))
CACHE_DIR = Path(os.environ.get('GRETA_CACHE_DIR', str(_UNIFIED_DATA / 'cache')))
LOGS_DIR = DATA_DIR / os.environ.get('GRETA_LOGS_DIR', 'logs')
MODELS_DIR = PROJECT_ROOT / os.environ.get('GRETA_MODELS_DIR', 'greta_models')
NEWS_CACHE_DIR = CACHE_DIR / 'news'
FORECAST_CACHE_DIR = CACHE_DIR / 'forecast'
MACRO_CACHE_DIR = CACHE_DIR / 'macro'

for d in [DATA_DIR, CACHE_DIR, LOGS_DIR, MODELS_DIR, NEWS_CACHE_DIR, FORECAST_CACHE_DIR, MACRO_CACHE_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# 4. ХРАНИЛИЩЕ ДАННЫХ
# ----------------------------------------------------------------------------
# Публичная сборка использует встроенный SQLite (один файл на диске).
# Приватная сборка подменяет реализацию через core.private_db.
DATA_ROOT = Path(os.environ.get(
    'GRETA_DATA_DIR',
    str(PROJECT_ROOT.parent / 'data')
))
DATA_ROOT.mkdir(parents=True, exist_ok=True)

DB_FILE = Path(os.environ.get(
    'GRETA_DB_FILE',
    str(DATA_ROOT / 'greta.sqlite3')
))

# Обратная совместимость (старые импорты)
DB_PATH = DB_FILE
LAVINA_DATA_DIR = DATA_ROOT
LAVINA_DB_URL = ''   # публично внешнего сервера нет
COMMERCIAL_DB_PATH = LAVINA_DATA_DIR
ECONOMIC_CALENDAR_DB = LAVINA_DATA_DIR

# ----------------------------------------------------------------------------
# 5. ПУЛ СОЕДИНЕНИЙ SQLITE
# ----------------------------------------------------------------------------
DB_POOL_SIZE = int(os.environ.get('DB_POOL_SIZE', 5))
DB_MAX_OVERFLOW = int(os.environ.get('DB_MAX_OVERFLOW', 10))
DB_POOL_TIMEOUT = int(os.environ.get('DB_POOL_TIMEOUT', 30))
DB_POOL_RECYCLE = int(os.environ.get('DB_POOL_RECYCLE', 3600))

# Настройки для коммерческой БД (WAL включён по умолчанию)
COMMERCIAL_DB_JOURNAL_MODE = os.environ.get('COMMERCIAL_DB_JOURNAL_MODE', 'WAL')
COMMERCIAL_DB_SYNCHRONOUS = os.environ.get('COMMERCIAL_DB_SYNCHRONOUS', 'NORMAL')

# ----------------------------------------------------------------------------
# 6. API КЛЮЧИ
# ----------------------------------------------------------------------------
ALPHA_VANTAGE_API_KEY = os.environ.get('ALPHA_VANTAGE_API_KEY', '')

# ----------------------------------------------------------------------------
# 7. ТОРГОВЫЕ ПАРЫ И ТАЙМФРЕЙМЫ
# ----------------------------------------------------------------------------
DEFAULT_SYMBOL = os.environ.get('GRETA_DEFAULT_SYMBOL', 'XAUUSDT')
DEFAULT_TIMEFRAME = os.environ.get('GRETA_DEFAULT_TIMEFRAME', '1h')
DEFAULT_LIMIT = int(os.environ.get('GRETA_DEFAULT_LIMIT', 3000))

_DEFAULT_PAIRS = ["XAUUSDT", "BTCUSDT"]
_pairs_raw = (os.environ.get('GRETA_TRADING_PAIRS') or '').strip()
if not _pairs_raw:
    TRADING_PAIRS = list(_DEFAULT_PAIRS)
elif _pairs_raw.startswith('['):
    try:
        TRADING_PAIRS = json.loads(_pairs_raw)
    except json.JSONDecodeError:
        TRADING_PAIRS = list(_DEFAULT_PAIRS)
        print("⚠️ Ошибка парсинга GRETA_TRADING_PAIRS, используется значение по умолчанию")
else:
    TRADING_PAIRS = [x.strip() for x in _pairs_raw.split(',') if x.strip()]

_DEFAULT_TIMEFRAMES = ["5m","15m","30m","1h","4h","1d","1w"]
_tf_raw = (os.environ.get('GRETA_TIMEFRAMES') or '').strip()
if not _tf_raw:
    TIMEFRAMES = list(_DEFAULT_TIMEFRAMES)
elif _tf_raw.startswith('['):
    try:
        TIMEFRAMES = json.loads(_tf_raw)
    except json.JSONDecodeError:
        TIMEFRAMES = list(_DEFAULT_TIMEFRAMES)
        print("⚠️ Ошибка парсинга GRETA_TIMEFRAMES, используется значение по умолчанию")
else:
    # CSV: "1h,4h,1d"
    TIMEFRAMES = [x.strip() for x in _tf_raw.split(',') if x.strip()]

# ----------------------------------------------------------------------------
# 8. ИНТЕРВАЛЫ ОБНОВЛЕНИЯ
# ----------------------------------------------------------------------------
UPDATE_INTERVAL_PRICE = int(os.environ.get('UPDATE_INTERVAL_PRICE', 30))
UPDATE_INTERVAL_NEWS = int(os.environ.get('UPDATE_INTERVAL_NEWS', 900))
UPDATE_INTERVAL_MACRO = int(os.environ.get('UPDATE_INTERVAL_MACRO', 900))
UPDATE_INTERVAL_CLEANUP = int(os.environ.get('UPDATE_INTERVAL_CLEANUP', 3600))
UPDATE_INTERVAL_CALENDAR = int(os.environ.get('UPDATE_INTERVAL_CALENDAR', 600))

BACKGROUND_UPDATE_INTERVAL_PRICE = int(os.environ.get('BACKGROUND_UPDATE_INTERVAL_PRICE', 30))
BACKGROUND_UPDATE_INTERVAL_NEWS = int(os.environ.get('BACKGROUND_UPDATE_INTERVAL_NEWS', 900))
BACKGROUND_UPDATE_INTERVAL_MACRO = int(os.environ.get('BACKGROUND_UPDATE_INTERVAL_MACRO', 900))
BACKGROUND_UPDATE_INTERVAL_FORECAST = int(os.environ.get('BACKGROUND_UPDATE_INTERVAL_FORECAST', 3600))
RELEVANCE_THRESHOLD = float(os.environ.get('RELEVANCE_THRESHOLD', 0.3))

# ----------------------------------------------------------------------------
# 9. ИНКРЕМЕНТАЛЬНЫЙ ЛИМИТ ЗАГРУЗКИ
# ----------------------------------------------------------------------------
INCREMENTAL_UPDATE_LIMIT = int(os.environ.get('INCREMENTAL_UPDATE_LIMIT', 500))

# ----------------------------------------------------------------------------
# 10. ФОНОВАЯ ОПТИМИЗАЦИЯ
# ----------------------------------------------------------------------------
BACKGROUND_OPTIMIZER_ENABLED = os.environ.get('BACKGROUND_OPTIMIZER_ENABLED', 'true').lower() == 'true'
BACKGROUND_OPTIMIZER_INTERVAL = int(os.environ.get('BACKGROUND_OPTIMIZER_INTERVAL', 86400))
OPTIMIZER_TRIGGER_ENABLED = os.environ.get('OPTIMIZER_TRIGGER_ENABLED', 'true').lower() == 'true'
OPTIMIZER_TRIGGER_MAE_MULTIPLIER = float(os.environ.get('OPTIMIZER_TRIGGER_MAE_MULTIPLIER', 1.5))
OPTIMIZER_MIN_INTERVAL_HOURS = int(os.environ.get('OPTIMIZER_MIN_INTERVAL_HOURS', 6))

# ----------------------------------------------------------------------------
# 11. ПРОГНОЗИРОВАНИЕ
# ----------------------------------------------------------------------------
FORECAST_HORIZON = int(os.environ.get('FORECAST_HORIZON', 24))
FORECAST_CACHE_TTL = int(os.environ.get('FORECAST_CACHE_TTL', 1800))   # общее значение по умолчанию
MODEL_RETRAIN_INTERVAL = int(os.environ.get('MODEL_RETRAIN_INTERVAL', 600))  # общее значение по умолчанию

# ============================================================================
# НОВЫЕ НАСТРОЙКИ ПО ТАЙМФРЕЙМАМ (индивидуальные TTL и интервалы ретренинга)
# ============================================================================
FORECAST_CACHE_TTL_BY_TIMEFRAME = {
    '1m': int(os.environ.get('FORECAST_CACHE_TTL_1M', 420)),
    '5m': int(os.environ.get('FORECAST_CACHE_TTL_5M', 600)),
    '15m': int(os.environ.get('FORECAST_CACHE_TTL_15M', 1200)),
    '30m': int(os.environ.get('FORECAST_CACHE_TTL_30M', 1600)),
    '1h': int(os.environ.get('FORECAST_CACHE_TTL_1H', 1800)),
    '2h': int(os.environ.get('FORECAST_CACHE_TTL_2H', 3600)),
    '4h': int(os.environ.get('FORECAST_CACHE_TTL_4H', 7200)),
    '6h': int(os.environ.get('FORECAST_CACHE_TTL_6H', 10800)),
    '8h': int(os.environ.get('FORECAST_CACHE_TTL_8H', 14400)),
    '12h': int(os.environ.get('FORECAST_CACHE_TTL_12H', 21600)),
    '1d': int(os.environ.get('FORECAST_CACHE_TTL_1D', 43200)),
    '1w': int(os.environ.get('FORECAST_CACHE_TTL_1W', 86400)),
}
FORECAST_CACHE_TTL_DEFAULT = FORECAST_CACHE_TTL

MODEL_RETRAIN_INTERVAL_BY_TIMEFRAME = {
    '1m': int(os.environ.get('MODEL_RETRAIN_INTERVAL_1M', 2200)),
    '5m': int(os.environ.get('MODEL_RETRAIN_INTERVAL_5M', 2600)),
    '15m': int(os.environ.get('MODEL_RETRAIN_INTERVAL_15M', 2800)),
    '30m': int(os.environ.get('MODEL_RETRAIN_INTERVAL_30M', 3000)),
    '1h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_1H', 900)),
    '2h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_2H', 3600)),
    '4h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_4H', 7200)),
    '6h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_6H', 10800)),
    '8h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_8H', 14400)),
    '12h': int(os.environ.get('MODEL_RETRAIN_INTERVAL_12H', 21600)),
    '1d': int(os.environ.get('MODEL_RETRAIN_INTERVAL_1D', 43200)),
    '1w': int(os.environ.get('MODEL_RETRAIN_INTERVAL_1W', 86400)),
}
MODEL_RETRAIN_INTERVAL_DEFAULT = MODEL_RETRAIN_INTERVAL

# Функции-геттеры для удобного доступа к настройкам по таймфрейму
def get_forecast_ttl(timeframe: str) -> int:
    """Возвращает TTL кэша прогноза для указанного таймфрейма."""
    return FORECAST_CACHE_TTL_BY_TIMEFRAME.get(timeframe, FORECAST_CACHE_TTL_DEFAULT)

def get_model_retrain_interval(timeframe: str) -> int:
    """Возвращает интервал переобучения моделей для указанного таймфрейма."""
    return MODEL_RETRAIN_INTERVAL_BY_TIMEFRAME.get(timeframe, MODEL_RETRAIN_INTERVAL_DEFAULT)

# ============================================================================

FORECAST_USE_SENTIMENT = os.environ.get('FORECAST_USE_SENTIMENT', 'true').lower() == 'true'
FORECAST_USE_MACRO = os.environ.get('FORECAST_USE_MACRO', 'true').lower() == 'true'

_fmw_raw = (os.environ.get('FORECAST_MODEL_WEIGHTS') or '').strip()
if not _fmw_raw:
    DEFAULT_MODEL_WEIGHTS = {}          # пусто — используется приватная сборка
else:
    try:
        DEFAULT_MODEL_WEIGHTS = json.loads(_fmw_raw)
    except json.JSONDecodeError:
        DEFAULT_MODEL_WEIGHTS = {}
        print("⚠️ Ошибка парсинга FORECAST_MODEL_WEIGHTS, используется значение по умолчанию")

SENTIMENT_IMPACT_MAX = float(os.environ.get('SENTIMENT_IMPACT_MAX', 0.0))
MACRO_IMPACT_MAX = float(os.environ.get('MACRO_IMPACT_MAX', 0.08))
VAR_WEIGHT = float(os.environ.get('VAR_WEIGHT', 0.1))

# Фиксация признаков и адаптивный VAR
FORECAST_FIXED_FEATURES = None
try:
    ff = os.environ.get('FORECAST_FIXED_FEATURES')
    if ff:
        FORECAST_FIXED_FEATURES = json.loads(ff)
except json.JSONDecodeError:
    pass

VAR_WEIGHT_ADAPTIVE = os.environ.get('VAR_WEIGHT_ADAPTIVE', 'true').lower() == 'true'
VAR_WEIGHT_MIN = float(os.environ.get('VAR_WEIGHT_MIN', 0.02))
VAR_WEIGHT_MAX = float(os.environ.get('VAR_WEIGHT_MAX', 0.25))
FORECAST_CACHE_INDICATORS = os.environ.get('FORECAST_CACHE_INDICATORS', 'true').lower() == 'true'
FORECAST_INDICATOR_CACHE_TTL = int(os.environ.get('FORECAST_INDICATOR_CACHE_TTL', 60))

# Исключение плохих моделей
ENSEMBLE_EXCLUDE_BAD_MODELS = os.environ.get('ENSEMBLE_EXCLUDE_BAD_MODELS', 'true').lower() == 'true'
ENSEMBLE_BAD_MODEL_THRESHOLD = float(os.environ.get('ENSEMBLE_BAD_MODEL_THRESHOLD', 1.2))
ENSEMBLE_BAD_MODEL_WINDOW = int(os.environ.get('ENSEMBLE_BAD_MODEL_WINDOW', 7))

# Очистка кэша прогнозов
FORECAST_CACHE_CLEANUP_ENABLED = os.environ.get('FORECAST_CACHE_CLEANUP_ENABLED', 'true').lower() == 'true'
FORECAST_CACHE_MAX_AGE_DAYS = int(os.environ.get('FORECAST_CACHE_MAX_AGE_DAYS', 30))
FORECAST_CACHE_CLEANUP_INTERVAL_HOURS = int(os.environ.get('FORECAST_CACHE_CLEANUP_INTERVAL_HOURS', 24))

# Автоматическое прогнозирование всех таймфреймов
FORECAST_UPDATE_INTERVAL_ALL = int(os.environ.get('FORECAST_UPDATE_INTERVAL_ALL', 600))
FORECAST_TRAINING_LIMIT = int(os.environ.get('FORECAST_TRAINING_LIMIT', 360))
# ── Ограничение 95% коридора прогноза (разумные для трейдера пределы) ──
# Максимальная полуширина коридора в долях цены (напр. 0.02 = ±2%).
FORECAST_MAX_INTERVAL_PCT = float(os.environ.get('FORECAST_MAX_INTERVAL_PCT', 0.01))
# Минимальная полуширина (чтобы коридор не схлопывался).
FORECAST_MIN_INTERVAL_PCT = float(os.environ.get('FORECAST_MIN_INTERVAL_PCT', 0.0015))
# Динамическая полуширина как множитель ATR% (волатильность-адаптивная).
FORECAST_INTERVAL_ATR_MULT = float(os.environ.get('FORECAST_INTERVAL_ATR_MULT', 0.7))
# Потолок множителя калибровки (было 2.5 — слишком широко).
FORECAST_INTERVAL_SCALE_MAX = float(os.environ.get('FORECAST_INTERVAL_SCALE_MAX', 1.0))

# Список таймфреймов для автоматического прогнозирования (используем TIMEFRAMES)
FORECAST_AUTO_TIMEFRAMES = TIMEFRAMES

FORECAST_UPDATE_INTERVAL_BY_TIMEFRAME = {
    '1m': int(os.environ.get('FORECAST_UPDATE_INTERVAL_1M', 240)),
    '5m': int(os.environ.get('FORECAST_UPDATE_INTERVAL_5M', 300)),
    '15m': int(os.environ.get('FORECAST_UPDATE_INTERVAL_15M', 600)),
    '30m': int(os.environ.get('FORECAST_UPDATE_INTERVAL_30M', 900)),
    '1h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_1H', 900)),
    '2h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_2H', 3600)),
    '4h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_4H', 7200)),
    '6h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_6H', 10800)),
    '8h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_8H', 14400)),
    '12h': int(os.environ.get('FORECAST_UPDATE_INTERVAL_12H', 21600)),
    '1d': int(os.environ.get('FORECAST_UPDATE_INTERVAL_1D', 43200)),
    '1w': int(os.environ.get('FORECAST_UPDATE_INTERVAL_1W', 86400)),
}
FORECAST_UPDATE_INTERVAL_DEFAULT = int(os.environ.get('FORECAST_UPDATE_INTERVAL_DEFAULT', 600))

def get_forecast_update_interval(timeframe: str) -> int:
    return FORECAST_UPDATE_INTERVAL_BY_TIMEFRAME.get(timeframe, FORECAST_UPDATE_INTERVAL_DEFAULT)

# ----------------------------------------------------------------------------
# 12. ОПТИМИЗАТОР (общий)
# ----------------------------------------------------------------------------
FORECAST_OPTIMIZER_FAST_MODE = os.environ.get('FORECAST_OPTIMIZER_FAST_MODE', 'true').lower() == 'true'

FORECAST_OPTIMIZER_BO_EVALS = int(os.environ.get('FORECAST_OPTIMIZER_BO_EVALS', 40))
FORECAST_OPTIMIZER_GA_POPULATION = int(os.environ.get('FORECAST_OPTIMIZER_GA_POPULATION', 20))
FORECAST_OPTIMIZER_GA_GENERATIONS = int(os.environ.get('FORECAST_OPTIMIZER_GA_GENERATIONS', 10))


SENTIMENT_OPTIMIZER_BO_EVALS = int(os.environ.get('SENTIMENT_OPTIMIZER_BO_EVALS', 0))
SENTIMENT_OPTIMIZER_GA_POPULATION = int(os.environ.get('SENTIMENT_OPTIMIZER_GA_POPULATION', 0))
SENTIMENT_OPTIMIZER_GA_GENERATIONS = int(os.environ.get('SENTIMENT_OPTIMIZER_GA_GENERATIONS', 0))

OPTIMIZER_FAST_EVALS_REDUCTION = float(os.environ.get('OPTIMIZER_FAST_EVALS_REDUCTION', 0.6))
OPTIMIZER_WARM_START = os.environ.get('OPTIMIZER_WARM_START', 'true').lower() == 'true'
OPTIMIZER_WARM_START_PATH = PROJECT_ROOT / os.environ.get('OPTIMIZER_WARM_START_PATH', 'greta_data/optimizer_best_params.json')

# ----------------------------------------------------------------------------
# 13. МНОГОМЕРНЫЙ ПРОГНОЗ (VAR)
# ----------------------------------------------------------------------------
MULTIVARIATE_FORECAST_ENABLED = os.environ.get('MULTIVARIATE_FORECAST_ENABLED', 'true').lower() == 'true'
MULTIVARIATE_FORECAST_INTERVAL = int(os.environ.get('MULTIVARIATE_FORECAST_INTERVAL', 3600))

# ----------------------------------------------------------------------------
# 14. НОВОСТИ И СЕНТИМЕНТ
# ----------------------------------------------------------------------------
MAX_ARTICLES_PER_UPDATE = int(os.environ.get('MAX_ARTICLES_PER_UPDATE', 200))
MAX_ARTICLE_AGE_HOURS = int(os.environ.get('MAX_ARTICLE_AGE_HOURS', 72))
RSS_TIMEOUT = int(os.environ.get('RSS_TIMEOUT', 20))
RSS_CACHE_TTL = int(os.environ.get('RSS_CACHE_TTL', 300))
MAX_RETRIES_PER_SOURCE = int(os.environ.get('MAX_RETRIES_PER_SOURCE', 3))

SENTIMENT_DECAY_HOURS = int(os.environ.get('SENTIMENT_DECAY_HOURS', 0))
SENTIMENT_RELEVANCE_THRESHOLD = float(os.environ.get('SENTIMENT_RELEVANCE_THRESHOLD', 0.0))
SENTIMENT_MIN_MATCHES = int(os.environ.get('SENTIMENT_MIN_MATCHES', 0))
SENTIMENT_USE_ML_FALLBACK = os.environ.get('SENTIMENT_USE_ML_FALLBACK', 'false').lower() == 'true'
SENTIMENT_ML_CONFIDENCE_THRESHOLD = float(os.environ.get('SENTIMENT_ML_CONFIDENCE_THRESHOLD', 0.0))
SENTIMENT_CACHE_MAXSIZE = int(os.environ.get('SENTIMENT_CACHE_MAXSIZE', 0))

CACHE_TTL_DEFAULT = int(os.environ.get('CACHE_TTL_DEFAULT', 3600))

# Веса источников сентимента — коммерческая тайна, задаются
# в приватной сборке через SENTIMENT_SOURCE_WEIGHTS.
_ssw_raw = (os.environ.get('SENTIMENT_SOURCE_WEIGHTS') or '').strip()
if not _ssw_raw:
    SENTIMENT_SOURCE_WEIGHTS = {}
else:
    try:
        SENTIMENT_SOURCE_WEIGHTS = json.loads(_ssw_raw)
    except json.JSONDecodeError:
        SENTIMENT_SOURCE_WEIGHTS = {}
        print("⚠️ Ошибка парсинга SENTIMENT_SOURCE_WEIGHTS")

# ----------------------------------------------------------------------------
# 15. МАКРОЭКОНОМИКА
# ----------------------------------------------------------------------------
MACRO_UPDATE_INTERVAL = int(os.environ.get('MACRO_UPDATE_INTERVAL', 3600))
MACRO_CACHE_TTL = int(os.environ.get('MACRO_CACHE_TTL', 86400))
MACRO_USE_WORLD_BANK = os.environ.get('MACRO_USE_WORLD_BANK', 'true').lower() == 'true'
MACRO_API_TIMEOUT = int(os.environ.get('MACRO_API_TIMEOUT', 30))
MACRO_MAX_RETRIES = int(os.environ.get('MACRO_MAX_RETRIES', 3))
MACRO_CALENDAR_WEIGHT = float(os.environ.get('MACRO_CALENDAR_WEIGHT', 0.2))
ECB_CACHE_TTL = int(os.environ.get('ECB_CACHE_TTL', 3600))
ECB_CALENDAR_MAX_EVENTS = int(os.environ.get('ECB_CALENDAR_MAX_EVENTS', 30))

# ----------------------------------------------------------------------------
# 16. ЛОГИРОВАНИЕ
# ----------------------------------------------------------------------------
LOG_LEVEL = os.environ.get('GRETA_LOG_LEVEL', 'INFO')
LOG_TO_FILE = os.environ.get('GRETA_LOG_TO_FILE', 'true').lower() == 'true'
MAX_LOG_SIZE_MB = int(os.environ.get('MAX_LOG_SIZE_MB', 10))
MAX_LOG_BACKUPS = int(os.environ.get('MAX_LOG_BACKUPS', 10))

SYSTEM_LOG_MAX_RECORDS = int(os.environ.get('SYSTEM_LOG_MAX_RECORDS', 10000))
SYSTEM_LOG_RETENTION_DAYS = int(os.environ.get('SYSTEM_LOG_RETENTION_DAYS', 90))

# ----------------------------------------------------------------------------
# 17. ВЕБ-ИНТЕРФЕЙС (DASH)
# ----------------------------------------------------------------------------
HOST = os.environ.get('GRETA_HOST', '127.0.0.1')
PORT = int(os.environ.get('GRETA_PORT', 8050))

# ----------------------------------------------------------------------------
# 18. АУТЕНТИФИКАЦИЯ
# ----------------------------------------------------------------------------
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
MAIL_SERVER = os.environ.get('MAIL_SERVER', 'smtp.yandex.ru')
MAIL_PORT = int(os.environ.get('MAIL_PORT', 465))
MAIL_USE_SSL = os.environ.get('MAIL_USE_SSL', 'true').lower() == 'false'
MAIL_USERNAME = os.environ.get('MAIL_USERNAME', '')
MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD', '')
MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER', 'llc-kvantt@yandex.ru')
ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL', 'admin@kvant.ru')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')

MAX_FAILED_LOGIN_ATTEMPTS = int(os.environ.get('MAX_FAILED_LOGIN_ATTEMPTS', 5))
LOGIN_LOCKOUT_MINUTES = int(os.environ.get('LOGIN_LOCKOUT_MINUTES', 15))

# ----------------------------------------------------------------------------
# 19. ПЛАТЕЖИ (OZON PAY)
# ----------------------------------------------------------------------------
OZONPAY_CLIENT_ID = os.environ.get('OZONPAY_CLIENT_ID', '')
OZONPAY_API_KEY = os.environ.get('OZONPAY_API_KEY', '')
OZONPAY_RETURN_URL = os.environ.get('OZONPAY_RETURN_URL', 'https://yourdomain.com/auth/payment/success')
OZONPAY_WEBHOOK_URL = os.environ.get('OZONPAY_WEBHOOK_URL', 'https://yourdomain.com/webhook/ozonpay')

PLANS = {
    'monthly': {'price': int(os.environ.get('PLAN_MONTHLY_PRICE', 5000)), 'days': 30, 'name': '1 месяц'},
    'quarterly': {'price': int(os.environ.get('PLAN_QUARTERLY_PRICE', 14000)), 'days': 90, 'name': '3 месяца'},
    'yearly': {'price': int(os.environ.get('PLAN_YEARLY_PRICE', 54000)), 'days': 365, 'name': '1 год'},
}

# ----------------------------------------------------------------------------
# 20. СТРАТЕГИЯ
# ----------------------------------------------------------------------------
SL_ATR_MULT = float(os.environ.get('SL_ATR_MULT', 2.0))
TP_ATR_MULT = float(os.environ.get('TP_ATR_MULT', 3.0))
ATR_PERIOD = int(os.environ.get('ATR_PERIOD', 14))
EMA_SHORT = int(os.environ.get('EMA_SHORT', 9))
EMA_LONG = int(os.environ.get('EMA_LONG', 50))
RSI_OS = int(os.environ.get('RSI_OS', 40))
RSI_OB = int(os.environ.get('RSI_OB', 60))
RSI_PERIOD = int(os.environ.get('RSI_PERIOD', 14))
ADX_PERIOD = int(os.environ.get('ADX_PERIOD', 14))
ADX_THRESHOLD = int(os.environ.get('ADX_THRESHOLD', 20))
SENTIMENT_WEIGHT = float(os.environ.get('SENTIMENT_WEIGHT', 0.0))
USE_ADX_FILTER = os.environ.get('USE_ADX_FILTER', '0').lower() in ('1', 'true')
USE_BB_FILTER = os.environ.get('USE_BB_FILTER', '0').lower() in ('1', 'true')
VOLUME_FILTER = os.environ.get('VOLUME_FILTER', '0').lower() in ('1', 'true')
USE_EMA200_FILTER = os.environ.get('USE_EMA200_FILTER', '0').lower() in ('1', 'true')
USE_SENTIMENT = os.environ.get('USE_SENTIMENT', '1').lower() in ('1', 'true')
COMMISSION = float(os.environ.get('COMMISSION', 0.0006))
SLIPPAGE = float(os.environ.get('SLIPPAGE', 0.0005))
RISK_PER_TRADE = float(os.environ.get('RISK_PER_TRADE', 0.02))
INITIAL_CAPITAL = float(os.environ.get('INITIAL_CAPITAL', 10000))

XAU_SL_ATR_MULT = float(os.environ.get('XAU_SL_ATR_MULT', 1.5))
XAU_TP_ATR_MULT = float(os.environ.get('XAU_TP_ATR_MULT', 2.0))
XAU_ATR_PERIOD = int(os.environ.get('XAU_ATR_PERIOD', 21))
XAU_EMA_SHORT = int(os.environ.get('XAU_EMA_SHORT', 12))
XAU_EMA_LONG = int(os.environ.get('XAU_EMA_LONG', 55))
XAU_RSI_OS = int(os.environ.get('XAU_RSI_OS', 30))
XAU_RSI_OB = int(os.environ.get('XAU_RSI_OB', 70))
XAU_RSI_PERIOD = int(os.environ.get('XAU_RSI_PERIOD', 18))
XAU_ADX_PERIOD = int(os.environ.get('XAU_ADX_PERIOD', 18))
XAU_ADX_THRESHOLD = int(os.environ.get('XAU_ADX_THRESHOLD', 18))
XAU_SENTIMENT_WEIGHT = float(os.environ.get('XAU_SENTIMENT_WEIGHT', 0.0))
XAU_USE_ADX_FILTER = os.environ.get('XAU_USE_ADX_FILTER', '1').lower() in ('1', 'true')
XAU_USE_BB_FILTER = os.environ.get('XAU_USE_BB_FILTER', '0').lower() in ('1', 'true')
XAU_VOLUME_FILTER = os.environ.get('XAU_VOLUME_FILTER', '0').lower() in ('1', 'true')
XAU_USE_EMA200_FILTER = os.environ.get('XAU_USE_EMA200_FILTER', '0').lower() in ('1', 'true')
XAU_USE_SENTIMENT = os.environ.get('XAU_USE_SENTIMENT', '1').lower() in ('1', 'true')
XAU_COMMISSION = float(os.environ.get('XAU_COMMISSION', 0.0004))
XAU_SLIPPAGE = float(os.environ.get('XAU_SLIPPAGE', 0.0003))
XAU_RISK_PER_TRADE = float(os.environ.get('XAU_RISK_PER_TRADE', 0.015))
XAU_INITIAL_CAPITAL = float(os.environ.get('XAU_INITIAL_CAPITAL', 8000))

# ----------------------------------------------------------------------------
# 21. АТЕ
# ----------------------------------------------------------------------------
ATE_GA_POPULATION = int(os.environ.get('ATE_GA_POPULATION', 120))
ATE_GA_GENERATIONS = int(os.environ.get('ATE_GA_GENERATIONS', 50))
ATE_GA_MUTATION_RATE = float(os.environ.get('ATE_GA_MUTATION_RATE', 0.1))
ATE_GA_CROSSOVER_RATE = float(os.environ.get('ATE_GA_CROSSOVER_RATE', 0.8))
ATE_GA_ELITE_RATIO = float(os.environ.get('ATE_GA_ELITE_RATIO', 0.15))
ATE_GA_EARLY_STOP = int(os.environ.get('ATE_GA_EARLY_STOP', 10))
ATE_USE_HYBRID = os.environ.get('ATE_USE_HYBRID', 'true').lower() == 'true'
ATE_QUANTUM_EVALS = int(os.environ.get('ATE_QUANTUM_EVALS', 300))
ATE_BO_EVALS = int(os.environ.get('ATE_BO_EVALS', 150))
ATE_GA_POPULATION_HYBRID = int(os.environ.get('ATE_GA_POPULATION_HYBRID', 60))
ATE_GA_GENERATIONS_HYBRID = int(os.environ.get('ATE_GA_GENERATIONS_HYBRID', 25))
ATE_MIN_TRADES = int(os.environ.get('ATE_MIN_TRADES', 10))
ATE_MIN_TEST_BARS = int(os.environ.get('ATE_MIN_TEST_BARS', 100))
ATE_CACHE_FITNESS = os.environ.get('ATE_CACHE_FITNESS', 'true').lower() == 'true'
ATE_FITNESS_CACHE_TTL = int(os.environ.get('ATE_FITNESS_CACHE_TTL', 300))
ATE_MAX_PARALLEL = int(os.environ.get('ATE_MAX_PARALLEL', -1))
ATE_DEFAULT_LIMIT = int(os.environ.get('ATE_DEFAULT_LIMIT', 1000))

# ----------------------------------------------------------------------------
# 22. БЭКТЕСТ
# ----------------------------------------------------------------------------
BT_INITIAL_CAPITAL = float(os.environ.get('BT_INITIAL_CAPITAL', 10000))
BT_COMMISSION = float(os.environ.get('BT_COMMISSION', 0.0006))
BT_SLIPPAGE = float(os.environ.get('BT_SLIPPAGE', 0.0005))
BT_RISK_PER_TRADE = float(os.environ.get('BT_RISK_PER_TRADE', 0.02))
BT_BID_ASK_SPREAD = float(os.environ.get('BT_BID_ASK_SPREAD', 0.0005))
BT_ADAPTIVE_SLIPPAGE = os.environ.get('BT_ADAPTIVE_SLIPPAGE', 'true').lower() == 'true'
BT_USE_TRAILING_STOP = os.environ.get('BT_USE_TRAILING_STOP', 'true').lower() == 'true'
BT_TRAILING_STOP_PCT = float(os.environ.get('BT_TRAILING_STOP_PCT', 0.02))
BT_USE_KELLY = os.environ.get('BT_USE_KELLY', 'false').lower() == 'true'
BT_KELLY_FRACTION = float(os.environ.get('BT_KELLY_FRACTION', 0.25))
BT_MFE_MAE = os.environ.get('BT_MFE_MAE', 'true').lower() == 'true'

# ----------------------------------------------------------------------------
# 23. КВАНТОВАЯ ОПТИМИЗАЦИЯ
# ----------------------------------------------------------------------------
QUANTUM_ENABLED = os.environ.get('QUANTUM_ENABLED', 'true').lower() == 'true'
try:
    QUANTUM_CONFIG = json.loads(os.environ.get('QUANTUM_CONFIG', '{"n_qubits":6,"n_trials":180,"quantum_ratio":0.6,"temperature":1.0,"learning_rate":0.1,"use_quantum_reservoir":true,"use_amplitude_amplification":true,"use_multi_measurement":true,"measurement_shots":1024}'))
except json.JSONDecodeError:
    QUANTUM_CONFIG = {"n_qubits":6,"n_trials":180,"quantum_ratio":0.6,"temperature":1.0,"learning_rate":0.1,"use_quantum_reservoir":true,"use_amplitude_amplification":true,"use_multi_measurement":true,"measurement_shots":1024}
    print("⚠️ Ошибка парсинга QUANTUM_CONFIG, используется значение по умолчанию")
QUANTUM_CONFIG_FILE = os.environ.get('QUANTUM_CONFIG_FILE', 'quantum/quantum_config.json')

# ----------------------------------------------------------------------------
# 24. СЕРВИСЫ
# ----------------------------------------------------------------------------
SERVICES_CACHE_TTL = int(os.environ.get('SERVICES_CACHE_TTL', 300))
SERVICES_LOG_LEVEL = os.environ.get('SERVICES_LOG_LEVEL', 'INFO')
SERVICES_ENABLE_METRICS = os.environ.get('SERVICES_ENABLE_METRICS', 'true').lower() == 'true'

# ----------------------------------------------------------------------------
# 25. MQL5 ПАРСЕРЫ (отключены)
# ----------------------------------------------------------------------------
MQL5_TICK_INTERVAL = float(os.environ.get('MQL5_TICK_INTERVAL', 0.5))
MQL5_PLAYWRIGHT_TIMEOUT = int(os.environ.get('MQL5_PLAYWRIGHT_TIMEOUT', 60000))
MQL5_CANDLE_TIMEFRAME = os.environ.get('MQL5_CANDLE_TIMEFRAME', '1min')

# ----------------------------------------------------------------------------
# 26. ГРАФИКИ
# ----------------------------------------------------------------------------
CHART_DEFAULT_ZOOM = float(os.environ.get('CHART_DEFAULT_ZOOM', 0.75))
CHART_DEFAULT_Y_PADDING = float(os.environ.get('CHART_DEFAULT_Y_PADDING', 0.05))
INDICATOR_CACHE_TTL = int(os.environ.get('INDICATOR_CACHE_TTL', 3600))
INDICATOR_CACHE_MAX_KEYS = int(os.environ.get('INDICATOR_CACHE_MAX_KEYS', 200))

CHART_UPDATE_INTERVAL_1H = int(os.environ.get('CHART_UPDATE_INTERVAL_1H', 3600))
CHART_DATA_TTL = int(os.environ.get('CHART_DATA_TTL', 120))
FORECAST_UPDATE_INTERVAL = int(os.environ.get('FORECAST_UPDATE_INTERVAL', 3600))

# ============================================================================
# НОВЫЙ СЛОВАРЬ DISPLAY_LIMITS для ограничения отображаемых свечей на графике
# Используется в forecast_service.get_forecast_history() и dashboard.py для
# корректного вычисления возраста прогнозов и таймера.
# ============================================================================
DISPLAY_LIMITS = {
    '1m': 1000,
    '5m': 1000,
    '15m': 1000,
    '30m': 1000,
    '1h': 1000,
    '2h': 1000,
    '4h': 1000,
    '6h': 1000,
    '8h': 1000,
    '12h': 1000,
    '1d': 1000,
    '1w': 1000,
}

# ----------------------------------------------------------------------------
# 27. DATASTORE
# ----------------------------------------------------------------------------
DATASTORE_BACKUP_PATH = DATA_DIR / "datastore_backup.pkl"
DATASTORE_BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
DATASTORE_AUTOSAVE_INTERVAL = int(os.environ.get('DATASTORE_AUTOSAVE_INTERVAL', 600))

# ----------------------------------------------------------------------------
# 28. МОНИТОРИНГ ПАРСЕРОВ
# ----------------------------------------------------------------------------
PARSER_MONITOR_INTERVAL = int(os.environ.get('PARSER_MONITOR_INTERVAL', 30))
PARSER_MAX_RESTARTS = int(os.environ.get('PARSER_MAX_RESTARTS', 10))
PARSER_RESTART_DELAY = int(os.environ.get('PARSER_RESTART_DELAY', 5))

# ----------------------------------------------------------------------------
# 29. АЛИАСЫ ДЛЯ ОПТИМИЗАТОРА
# ----------------------------------------------------------------------------
ATE_CONFIG = {
    'ga_population': ATE_GA_POPULATION,
    'ga_generations': ATE_GA_GENERATIONS,
    'ga_mutation_rate': ATE_GA_MUTATION_RATE,
    'ga_crossover_rate': ATE_GA_CROSSOVER_RATE,
    'ga_elite_ratio': ATE_GA_ELITE_RATIO,
    'ga_early_stop': ATE_GA_EARLY_STOP,
    'use_hybrid': ATE_USE_HYBRID,
    'quantum_evals': ATE_QUANTUM_EVALS,
    'bo_evals': ATE_BO_EVALS,
    'ga_population_hybrid': ATE_GA_POPULATION_HYBRID,
    'ga_generations_hybrid': ATE_GA_GENERATIONS_HYBRID,
    'min_trades': ATE_MIN_TRADES,
    'min_test_bars': ATE_MIN_TEST_BARS,
    'cache_fitness': ATE_CACHE_FITNESS,
    'fitness_cache_ttl': ATE_FITNESS_CACHE_TTL,
    'max_parallel': ATE_MAX_PARALLEL,
    'default_limit': ATE_DEFAULT_LIMIT,
}
GA_POPULATION = ATE_GA_POPULATION
GA_GENERATIONS = ATE_GA_GENERATIONS
GA_MUTATION_RATE = ATE_GA_MUTATION_RATE
GA_CROSSOVER_RATE = ATE_GA_CROSSOVER_RATE
GA_ELITE_RATIO = ATE_GA_ELITE_RATIO
GA_EARLY_STOP = ATE_GA_EARLY_STOP
QUANTUM_EVALS_DEFAULT = ATE_QUANTUM_EVALS
BO_EVALS_DEFAULT = ATE_BO_EVALS
GA_POPULATION_HYBRID = ATE_GA_POPULATION_HYBRID
GA_GENERATIONS_HYBRID = ATE_GA_GENERATIONS_HYBRID
CACHE_FITNESS = ATE_CACHE_FITNESS
FITNESS_CACHE_TTL = ATE_FITNESS_CACHE_TTL

# ----------------------------------------------------------------------------
# 30. ИСТОРИЧЕСКИЕ ДАННЫЕ
# ----------------------------------------------------------------------------
MAX_HISTORY_CANDLES = int(os.environ.get('MAX_HISTORY_CANDLES', 100000))
HISTORY_LOAD_BATCH_SIZE = int(os.environ.get('HISTORY_LOAD_BATCH_SIZE', 1000))
REQUEST_SLEEP_INTERVAL = float(os.environ.get('REQUEST_SLEEP_INTERVAL', 0.2))
MAX_RETRIES_ON_RATE_LIMIT = int(os.environ.get('MAX_RETRIES_ON_RATE_LIMIT', 5))

# ----------------------------------------------------------------------------
# 31. АВТОНОМНЫЙ РЕЖИМ
# ----------------------------------------------------------------------------
SERVER_ONLY_MODE = os.environ.get('SERVER_ONLY_MODE', 'false').lower() == 'true'
HISTORY_PRELOAD_LIMIT = int(os.environ.get('HISTORY_PRELOAD_LIMIT', 10000))
HISTORY_BATCH_SIZE = int(os.environ.get('HISTORY_BATCH_SIZE', 1000))
RECONNECT_INTERVAL_MIN = float(os.environ.get('RECONNECT_INTERVAL_MIN', 5))
RECONNECT_INTERVAL_MAX = float(os.environ.get('RECONNECT_INTERVAL_MAX', 3600))
HEALTH_CHECK_INTERVAL = int(os.environ.get('HEALTH_CHECK_INTERVAL', 60))
MAX_DB_SIZE_MB = int(os.environ.get('MAX_DB_SIZE_MB', 1024))
SQLITE_JOURNAL_MODE = os.environ.get('SQLITE_JOURNAL_MODE', 'WAL')
SQLITE_SYNCHRONOUS = os.environ.get('SQLITE_SYNCHRONOUS', 'NORMAL')
MIN_CANDLES_IN_CACHE = int(os.environ.get('MIN_CANDLES_IN_CACHE', 10))

# ----------------------------------------------------------------------------
# 32. ДИНАМИЧЕСКИЙ ПОРОГ ПЕРЕОБУЧЕНИЯ (общий)
# ----------------------------------------------------------------------------
RETRAIN_MAE_WINDOW_DAYS = int(os.environ.get('RETRAIN_MAE_WINDOW_DAYS', 7))
RETRAIN_MAE_STD_MULTIPLIER = float(os.environ.get('RETRAIN_MAE_STD_MULTIPLIER', 2.0))

# ----------------------------------------------------------------------------
# 33. BTC СПЕЦИФИЧНЫЕ ПАРАМЕТРЫ
# ----------------------------------------------------------------------------
BTC_HISTORY_LIMIT = int(os.environ.get('BTC_HISTORY_LIMIT', 30000))
_bmw_raw = (os.environ.get('BTC_MODEL_WEIGHTS') or '').strip()
if not _bmw_raw:
    BTC_MODEL_WEIGHTS = {}
else:
    try:
        BTC_MODEL_WEIGHTS = json.loads(_bmw_raw)
    except json.JSONDecodeError:
        BTC_MODEL_WEIGHTS = {}
        print("⚠️ Ошибка парсинга BTC_MODEL_WEIGHTS, используется значение по умолчанию")

BTC_FORECAST_FEATURES = None
try:
    bff = os.environ.get('BTC_FORECAST_FEATURES')
    if bff:
        BTC_FORECAST_FEATURES = json.loads(bff)
except json.JSONDecodeError:
    pass

BTC_RETRAIN_MAE_WINDOW_DAYS = int(os.environ.get('BTC_RETRAIN_MAE_WINDOW_DAYS', 3))
BTC_RETRAIN_MAE_STD_MULTIPLIER = float(os.environ.get('BTC_RETRAIN_MAE_STD_MULTIPLIER', 1.5))
BTC_OUTLIER_ZSCORE_THRESHOLD = float(os.environ.get('BTC_OUTLIER_ZSCORE_THRESHOLD', 3.0))

# ----------------------------------------------------------------------------
# 34. ДИНАМИЧЕСКИЙ ГОРИЗОНТ (новые параметры)
# ----------------------------------------------------------------------------
FORECAST_INITIAL_HORIZON = int(os.environ.get('FORECAST_INITIAL_HORIZON', 6))
FORECAST_MAX_HORIZON_CANDLES = int(os.environ.get('FORECAST_MAX_HORIZON_CANDLES', 2000))
FORECAST_HORIZON_STEP = int(os.environ.get('FORECAST_HORIZON_STEP', 6))
FORECAST_HORIZON_STABILITY_WINDOW = int(os.environ.get('FORECAST_HORIZON_STABILITY_WINDOW', 10))
FORECAST_HORIZON_MAE_THRESHOLD = float(os.environ.get('FORECAST_HORIZON_MAE_THRESHOLD', 0.15))
FORECAST_HORIZON_MIN_VALIDATED = int(os.environ.get('FORECAST_HORIZON_MIN_VALIDATED', 20))

# ----------------------------------------------------------------------------
# 35. ИСТОРИЯ ПРОГНОЗОВ (новый параметр)
# ----------------------------------------------------------------------------
FORECAST_HISTORY_LIMIT = int(os.environ.get('FORECAST_HISTORY_LIMIT', 1000))

# ----------------------------------------------------------------------------
# 36. УПРЕЖДАЮЩИЙ ЗАПУСК ПРОГНОЗОВ (НОВЫЙ ПАРАМЕТР)
# ----------------------------------------------------------------------------
# Количество свечей до окончания текущего горизонта, за которое запускается новый прогноз
# Это обеспечивает перекрытие прогнозов и исключает разрывы на графике
FORECAST_OVERLAP_CANDLES = int(os.environ.get('FORECAST_OVERLAP_CANDLES', 4))

# ----------------------------------------------------------------------------
# 37. ПРОВЕРКА НОВЫХ СВЕЧЕЙ (новый параметр)
# ----------------------------------------------------------------------------
FORECAST_UPDATE_CHECK_INTERVAL = int(os.environ.get('FORECAST_UPDATE_CHECK_INTERVAL', 10))

# ----------------------------------------------------------------------------
# 38. MACRO SENTIMENT UPDATE INTERVAL (новый параметр)
# ----------------------------------------------------------------------------
MACRO_SENTIMENT_UPDATE_INTERVAL = int(os.environ.get('MACRO_SENTIMENT_UPDATE_INTERVAL', 0))

# ----------------------------------------------------------------------------
# 39. ПРОВЕРКА РЕТРЕЙНИНГА (часы) (уже был, но переопределяем)
# ----------------------------------------------------------------------------
RETRAIN_CHECK_INTERVAL_HOURS = int(os.environ.get('RETRAIN_CHECK_INTERVAL_HOURS', 24))

# ----------------------------------------------------------------------------
# 40. ДОПОЛНИТЕЛЬНЫЕ ПАРАМЕТРЫ ДЛЯ DASH
# ----------------------------------------------------------------------------
TIMEFRAME_OPTIONS = [
    {'label': '1 минута', 'value': '1m'},
    {'label': '5 минут', 'value': '5m'},
    {'label': '15 минут', 'value': '15m'},
    {'label': '30 минут', 'value': '30m'},
    {'label': '1 час', 'value': '1h'},
    {'label': '4 часа', 'value': '4h'},
    {'label': '1 день', 'value': '1d'},
    {'label': '1 неделя', 'value': '1w'},
]
DROPDOWN_SYMBOLS = [
    {'label': '🥇 Золото (XAUUSD)', 'value': 'XAUUSDT'},
    {'label': '₿ Биткоин (BTCUSD)', 'value': 'BTCUSDT'},
]
FULL_REFRESH_INTERVAL_MS = int(os.environ.get('FULL_REFRESH_INTERVAL_MS', 60000))
CANDLE_UPDATE_INTERVAL = 60

# ----------------------------------------------------------------------------
# 41. ПРОВЕРКА КРИТИЧЕСКИХ НАСТРОЕК
# ----------------------------------------------------------------------------
if not SECRET_KEY or SECRET_KEY == 'dev-secret-key-change-in-production':
    print("⚠️ ВНИМАНИЕ: SECRET_KEY не задан или используется тестовый. Замените в .env на случайную строку.", file=sys.stderr)

# ============================================================================
# НАСТРОЙКА ВРЕМЕННОЙ ДИРЕКТОРИИ ДЛЯ PROPHET И ДРУГИХ КОМПОНЕНТОВ
# ============================================================================
# Определяем временную директорию для Prophet/cmdstanpy.
# Используем /tmp/greta_tmp: она надёжнее project-dir при ограниченных
# правах и квотах; при желании переопределяется env-переменной.
TEMP_DIR = Path(os.environ.get("LAVINA_TMPDIR", "/tmp/greta_tmp"))
try:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    TEMP_DIR = Path(tempfile.gettempdir()) / "greta_tmp"
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

# Устанавливаем переменные окружения для tempfile, cmdstanpy и др.
os.environ['TMPDIR'] = str(TEMP_DIR)
os.environ['CMDSTAN_TMP'] = str(TEMP_DIR)

# Логируем (используем print, если логгер ещё не настроен)
try:
    logger = logging.getLogger(__name__)
    logger.info(f"Временная директория для Prophet установлена: {TEMP_DIR}")
except Exception:
    print(f"✅ Временная директория для Prophet установлена: {TEMP_DIR}")

# ----------------------------------------------------------------------------
# ЭКСПОРТ
# ----------------------------------------------------------------------------
__all__ = [
    'PROJECT_ROOT', 'VERSION', 'PRODUCTION_MODE', 'DEBUG', 'get_forecast_update_interval',
    'COMPANY_NAME', 'COMPANY_INN', 'COMPANY_OGRN', 'COMPANY_EMAIL', 'COMPANY_WEBSITE',
    'DATA_DIR', 'CACHE_DIR', 'LOGS_DIR', 'MODELS_DIR', 'NEWS_CACHE_DIR', 'FORECAST_CACHE_DIR', 'MACRO_CACHE_DIR', 'TEMP_DIR',
    'DB_PATH', 'COMMERCIAL_DB_PATH', 'ECONOMIC_CALENDAR_DB',
    'DB_POOL_SIZE', 'DB_MAX_OVERFLOW', 'DB_POOL_TIMEOUT', 'DB_POOL_RECYCLE',
    'COMMERCIAL_DB_JOURNAL_MODE', 'COMMERCIAL_DB_SYNCHRONOUS',
    'ALPHA_VANTAGE_API_KEY',
    'DEFAULT_SYMBOL', 'DEFAULT_TIMEFRAME', 'DEFAULT_LIMIT', 'TRADING_PAIRS', 'TIMEFRAMES',
    'UPDATE_INTERVAL_PRICE', 'UPDATE_INTERVAL_NEWS', 'UPDATE_INTERVAL_MACRO', 'UPDATE_INTERVAL_CLEANUP', 'UPDATE_INTERVAL_CALENDAR',
    'BACKGROUND_UPDATE_INTERVAL_PRICE', 'BACKGROUND_UPDATE_INTERVAL_NEWS', 'BACKGROUND_UPDATE_INTERVAL_MACRO',
    'BACKGROUND_UPDATE_INTERVAL_FORECAST', 'RELEVANCE_THRESHOLD',
    'BACKGROUND_OPTIMIZER_ENABLED', 'BACKGROUND_OPTIMIZER_INTERVAL',
    'OPTIMIZER_TRIGGER_ENABLED', 'OPTIMIZER_TRIGGER_MAE_MULTIPLIER', 'OPTIMIZER_MIN_INTERVAL_HOURS',
    'FORECAST_HORIZON', 'FORECAST_CACHE_TTL', 'MODEL_RETRAIN_INTERVAL',
    'FORECAST_CACHE_TTL_BY_TIMEFRAME', 'FORECAST_CACHE_TTL_DEFAULT', 'get_forecast_ttl',
    'MODEL_RETRAIN_INTERVAL_BY_TIMEFRAME', 'MODEL_RETRAIN_INTERVAL_DEFAULT', 'get_model_retrain_interval',
    'FORECAST_USE_SENTIMENT', 'FORECAST_USE_MACRO', 'DEFAULT_MODEL_WEIGHTS',
    'SENTIMENT_IMPACT_MAX', 'MACRO_IMPACT_MAX',
    'VAR_WEIGHT', 'VAR_WEIGHT_ADAPTIVE', 'VAR_WEIGHT_MIN', 'VAR_WEIGHT_MAX',
    'FORECAST_FIXED_FEATURES', 'FORECAST_CACHE_INDICATORS', 'FORECAST_INDICATOR_CACHE_TTL',
    'ENSEMBLE_EXCLUDE_BAD_MODELS', 'ENSEMBLE_BAD_MODEL_THRESHOLD', 'ENSEMBLE_BAD_MODEL_WINDOW',
    'FORECAST_CACHE_CLEANUP_ENABLED', 'FORECAST_CACHE_MAX_AGE_DAYS', 'FORECAST_CACHE_CLEANUP_INTERVAL_HOURS',
    'FORECAST_UPDATE_INTERVAL_ALL', 'FORECAST_TRAINING_LIMIT', 'FORECAST_AUTO_TIMEFRAMES',
    'BTC_HISTORY_LIMIT', 'BTC_MODEL_WEIGHTS', 'BTC_FORECAST_FEATURES',
    'BTC_RETRAIN_MAE_WINDOW_DAYS', 'BTC_RETRAIN_MAE_STD_MULTIPLIER',
    'BTC_OUTLIER_ZSCORE_THRESHOLD',
    'FORECAST_INITIAL_HORIZON', 'FORECAST_MAX_HORIZON_CANDLES', 'FORECAST_HORIZON_STEP',
    'FORECAST_HORIZON_STABILITY_WINDOW', 'FORECAST_HORIZON_MAE_THRESHOLD', 'FORECAST_HORIZON_MIN_VALIDATED',
    'FORECAST_HISTORY_LIMIT',
    'FORECAST_OVERLAP_CANDLES',
    'FORECAST_UPDATE_CHECK_INTERVAL',
    'RETRAIN_CHECK_INTERVAL_HOURS',
    'FORECAST_OPTIMIZER_FAST_MODE', 'FORECAST_OPTIMIZER_QUANTUM_EVALS',
    'FORECAST_OPTIMIZER_BO_EVALS', 'FORECAST_OPTIMIZER_GA_POPULATION', 'FORECAST_OPTIMIZER_GA_GENERATIONS',
    'SENTIMENT_OPTIMIZER_QUANTUM_EVALS', 'SENTIMENT_OPTIMIZER_BO_EVALS',
    'SENTIMENT_OPTIMIZER_GA_POPULATION', 'SENTIMENT_OPTIMIZER_GA_GENERATIONS',
    'OPTIMIZER_FAST_EVALS_REDUCTION', 'OPTIMIZER_WARM_START', 'OPTIMIZER_WARM_START_PATH',
    'MULTIVARIATE_FORECAST_ENABLED', 'MULTIVARIATE_FORECAST_INTERVAL',
    'MAX_ARTICLES_PER_UPDATE', 'MAX_ARTICLE_AGE_HOURS', 'RSS_TIMEOUT', 'RSS_CACHE_TTL', 'MAX_RETRIES_PER_SOURCE',
    'SENTIMENT_DECAY_HOURS', 'SENTIMENT_RELEVANCE_THRESHOLD', 'SENTIMENT_MIN_MATCHES',
    'SENTIMENT_USE_ML_FALLBACK', 'SENTIMENT_ML_CONFIDENCE_THRESHOLD', 'SENTIMENT_CACHE_MAXSIZE',
    'CACHE_TTL_DEFAULT', 'SENTIMENT_SOURCE_WEIGHTS',
    'MACRO_UPDATE_INTERVAL', 'MACRO_CACHE_TTL', 'MACRO_USE_WORLD_BANK',
    'MACRO_API_TIMEOUT', 'MACRO_MAX_RETRIES', 'MACRO_CALENDAR_WEIGHT',
    'ECB_CACHE_TTL', 'ECB_CALENDAR_MAX_EVENTS',
        'LOG_LEVEL', 'LOG_TO_FILE', 'MAX_LOG_SIZE_MB', 'MAX_LOG_BACKUPS',
    'SYSTEM_LOG_MAX_RECORDS', 'SYSTEM_LOG_RETENTION_DAYS',
    'HOST', 'PORT',
    'SECRET_KEY', 'MAIL_SERVER', 'MAIL_PORT', 'MAIL_USE_SSL', 'MAIL_USERNAME', 'MAIL_PASSWORD',
    'MAIL_DEFAULT_SENDER', 'ADMIN_EMAIL', 'ADMIN_PASSWORD',
    'MAX_FAILED_LOGIN_ATTEMPTS', 'LOGIN_LOCKOUT_MINUTES',
    'OZONPAY_CLIENT_ID', 'OZONPAY_API_KEY', 'OZONPAY_RETURN_URL', 'OZONPAY_WEBHOOK_URL',
    'PLANS',
    'SL_ATR_MULT', 'TP_ATR_MULT', 'ATR_PERIOD', 'EMA_SHORT', 'EMA_LONG',
    'RSI_OS', 'RSI_OB', 'RSI_PERIOD', 'ADX_PERIOD', 'ADX_THRESHOLD',
    'SENTIMENT_WEIGHT', 'USE_ADX_FILTER', 'USE_BB_FILTER', 'VOLUME_FILTER',
    'USE_EMA200_FILTER', 'USE_SENTIMENT', 'COMMISSION', 'SLIPPAGE',
    'RISK_PER_TRADE', 'INITIAL_CAPITAL',
    'XAU_SL_ATR_MULT', 'XAU_TP_ATR_MULT', 'XAU_ATR_PERIOD', 'XAU_EMA_SHORT', 'XAU_EMA_LONG',
    'XAU_RSI_OS', 'XAU_RSI_OB', 'XAU_RSI_PERIOD', 'XAU_ADX_PERIOD', 'XAU_ADX_THRESHOLD',
    'XAU_SENTIMENT_WEIGHT', 'XAU_USE_ADX_FILTER', 'XAU_USE_BB_FILTER', 'XAU_VOLUME_FILTER',
    'XAU_USE_EMA200_FILTER', 'XAU_USE_SENTIMENT', 'XAU_COMMISSION', 'XAU_SLIPPAGE',
    'XAU_RISK_PER_TRADE', 'XAU_INITIAL_CAPITAL',
    'ATE_GA_POPULATION', 'ATE_GA_GENERATIONS', 'ATE_GA_MUTATION_RATE',
    'ATE_GA_CROSSOVER_RATE', 'ATE_GA_ELITE_RATIO', 'ATE_GA_EARLY_STOP',
    'ATE_USE_HYBRID', 'ATE_QUANTUM_EVALS', 'ATE_BO_EVALS',
    'ATE_GA_POPULATION_HYBRID', 'ATE_GA_GENERATIONS_HYBRID',
    'ATE_MIN_TRADES', 'ATE_MIN_TEST_BARS', 'ATE_CACHE_FITNESS',
    'ATE_FITNESS_CACHE_TTL', 'ATE_MAX_PARALLEL', 'ATE_DEFAULT_LIMIT',
    'ATE_CONFIG', 'GA_POPULATION', 'GA_GENERATIONS', 'GA_MUTATION_RATE',
    'GA_CROSSOVER_RATE', 'GA_ELITE_RATIO', 'GA_EARLY_STOP',
    'QUANTUM_EVALS_DEFAULT', 'BO_EVALS_DEFAULT',
    'GA_POPULATION_HYBRID', 'GA_GENERATIONS_HYBRID',
    'CACHE_FITNESS', 'FITNESS_CACHE_TTL',
    'BT_INITIAL_CAPITAL', 'BT_COMMISSION', 'BT_SLIPPAGE', 'BT_RISK_PER_TRADE',
    'BT_BID_ASK_SPREAD', 'BT_ADAPTIVE_SLIPPAGE', 'BT_USE_TRAILING_STOP',
    'BT_TRAILING_STOP_PCT', 'BT_USE_KELLY', 'BT_KELLY_FRACTION', 'BT_MFE_MAE',
    'QUANTUM_ENABLED', 'QUANTUM_CONFIG', 'QUANTUM_CONFIG_FILE',
    'SERVICES_CACHE_TTL', 'SERVICES_LOG_LEVEL', 'SERVICES_ENABLE_METRICS',
    'MQL5_TICK_INTERVAL', 'MQL5_PLAYWRIGHT_TIMEOUT', 'MQL5_CANDLE_TIMEFRAME',
    'CHART_DEFAULT_ZOOM', 'CHART_DEFAULT_Y_PADDING',
    'INDICATOR_CACHE_TTL', 'INDICATOR_CACHE_MAX_KEYS',
    'DATASTORE_BACKUP_PATH', 'DATASTORE_AUTOSAVE_INTERVAL',
    'PARSER_MONITOR_INTERVAL', 'PARSER_MAX_RESTARTS', 'PARSER_RESTART_DELAY',
    'MAX_HISTORY_CANDLES', 'HISTORY_LOAD_BATCH_SIZE', 'REQUEST_SLEEP_INTERVAL', 'MAX_RETRIES_ON_RATE_LIMIT',
    'SERVER_ONLY_MODE', 'HISTORY_PRELOAD_LIMIT', 'HISTORY_BATCH_SIZE',
    'RECONNECT_INTERVAL_MIN', 'RECONNECT_INTERVAL_MAX', 'HEALTH_CHECK_INTERVAL',
    'MAX_DB_SIZE_MB', 'SQLITE_JOURNAL_MODE', 'SQLITE_SYNCHRONOUS',
    'MIN_CANDLES_IN_CACHE',
    'RETRAIN_MAE_WINDOW_DAYS', 'RETRAIN_MAE_STD_MULTIPLIER',
    'BTC_RETRAIN_MAE_WINDOW_DAYS', 'BTC_RETRAIN_MAE_STD_MULTIPLIER',
    'BTC_OUTLIER_ZSCORE_THRESHOLD',
    'MACRO_SENTIMENT_UPDATE_INTERVAL',
    'TIMEFRAME_OPTIONS', 'DROPDOWN_SYMBOLS', 'FULL_REFRESH_INTERVAL_MS',
    'CHART_UPDATE_INTERVAL_1H',
    'CHART_DATA_TTL', 'FORECAST_UPDATE_INTERVAL',
    # НОВЫЙ ЭКСПОРТ
    'DISPLAY_LIMITS',
]