#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — GRETA Interfaces Module v4.0 – ПОЛНОСТЬЮ ОБНОВЛЕННАЯ ВЕРСИЯ
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
"""
GRETA Interfaces Module v4.0 – ПОЛНОСТЬЮ ОБНОВЛЕННАЯ ВЕРСИЯ
================================================================================
Централизованное определение абстрактных интерфейсов для устранения
циклических импортов. Все компоненты системы импортируют только интерфейсы,
а не конкретные реализации.

ИЗМЕНЕНИЯ v4.0:
- Полная типизация всех интерфейсов
- Добавлены интерфейсы для сервисов (MarketService, ForecastService, NewsService, MacroService, ChartService)
- Добавлены интерфейсы для пула соединений и кэша
- Улучшена документация
- Добавлены новые типы данных

СООТВЕТСТВУЕТ СТРУКТУРЕ ПРОЕКТА:
├── core/                       # Ядро системы
│   ├── greta.py                # RealDataFetcher, TechnicalIndicators, BacktestEngine, ATE
│   ├── ccxt_fetcher.py         # FinamDataFetcher + SQLite хранилище OHLC
│   ├── index_fetcher.py        # IndexFetcher + SQLite хранилище индексов
│   ├── forecast.py             # Ансамбль прогнозов
│   ├── forecast_validator.py   # Запись прогнозов в БД, сверка с фактом
│   ├── optimizer.py            # Гибридный оптимизатор (QIO+BO+GA)
│   ├── optimization_metrics.py # Патентные метрики эффективности оптимизации
│   └── singletons.py           # Менеджеры глобального состояния
├── services/                   # НОВАЯ АРХИТЕКТУРА
│   ├── market_service.py       # Рыночные данные
│   ├── forecast_service.py     # Прогнозы
│   ├── news_service.py         # Новости и сентимент
│   ├── macro_service.py        # Макроэкономика
│   └── chart_service.py        # Построение графиков
├── data/                       # Управление данными
│   └── manager.py              # HybridNewsFetcher, DatabaseManager
├── ml/                         # Машинное обучение (сентимент)
│   └── models.py               # Мультиязычный Transformer для анализа сентимента
├── chat/                       # Чат‑ассистент
│   └── assistant.py            # GRETAChatEngine
├── macro/                      # Макроэкономические данные
│   └── macro_data_provider.py  # Макроэкономический провайдер (раздел частично удалён)
└── quantum/                    # Квантово‑вдохновлённые алгоритмы
    ├── quantum_optimizer.py    # Квантовый байесовский оптимизатор
    └── quantum_config.json     # Конфигурация квантового оптимизатора

ИСПОЛЬЗОВАНИЕ:
    from core.interfaces import IForecastEngine, IForecastValidator, IDataFetcher

    class MyComponent:
        def __init__(self, engine: IForecastEngine):
            self.engine = engine

================================================================================
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple, Union, Callable, TypeVar, Generic
from datetime import datetime
from datetime import timezone
from enum import Enum
from dataclasses import dataclass, field
import pandas as pd
import numpy as np


# ============================================================================
# БАЗОВЫЕ ТИПЫ ДАННЫХ
# ============================================================================

@dataclass
class OHLCV:
    """
    Стандартный формат OHLCV свечи.

    Attributes:
        timestamp: Время свечи
        open: Цена открытия
        high: Максимальная цена
        low: Минимальная цена
        close: Цена закрытия
        volume: Объём торгов
        turnover: Оборот (опционально)
    """
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    turnover: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует свечу в словарь."""
        return {
            'timestamp': self.timestamp.isoformat(),
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
            'turnover': self.turnover
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OHLCV':
        """Создаёт свечу из словаря."""
        return cls(
            timestamp=datetime.fromisoformat(data['timestamp']),
            open=float(data['open']),
            high=float(data['high']),
            low=float(data['low']),
            close=float(data['close']),
            volume=float(data['volume']),
            turnover=float(data['turnover']) if data.get('turnover') else None
        )


@dataclass
class TradeData:
    """
    Стандартный формат торговой сделки.

    Attributes:
        side: Сторона сделки ('LONG' или 'SHORT')
        entry_price: Цена входа
        entry_time: Время входа
        exit_price: Цена выхода
        exit_time: Время выхода
        pnl: Прибыль/убыток в абсолютном выражении
        pnl_pct: Прибыль/убыток в процентах
        closed_by: Причина закрытия ('signal', 'stop_loss', 'take_profit')
        position_size: Размер позиции
        sl_price: Цена стоп-лосса
        tp_price: Цена тейк-профита
    """
    side: str
    entry_price: float
    entry_time: datetime
    exit_price: float
    exit_time: datetime
    pnl: float
    pnl_pct: float
    closed_by: str
    position_size: float = 0.0
    sl_price: float = 0.0
    tp_price: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует сделку в словарь."""
        return {
            'side': self.side,
            'entry_price': self.entry_price,
            'entry_time': self.entry_time.isoformat(),
            'exit_price': self.exit_price,
            'exit_time': self.exit_time.isoformat(),
            'pnl': self.pnl,
            'pnl_pct': self.pnl_pct,
            'closed_by': self.closed_by,
            'position_size': self.position_size,
            'sl_price': self.sl_price,
            'tp_price': self.tp_price
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradeData':
        """Создаёт сделку из словаря."""
        return cls(
            side=data['side'],
            entry_price=float(data['entry_price']),
            entry_time=datetime.fromisoformat(data['entry_time']),
            exit_price=float(data['exit_price']),
            exit_time=datetime.fromisoformat(data['exit_time']),
            pnl=float(data['pnl']),
            pnl_pct=float(data['pnl_pct']),
            closed_by=data['closed_by'],
            position_size=float(data.get('position_size', 0)),
            sl_price=float(data.get('sl_price', 0)),
            tp_price=float(data.get('tp_price', 0))
        )


@dataclass
class BacktestMetrics:
    """
    Стандартный формат метрик бэктеста.

    Attributes:
        total_return_pct: Общая доходность в процентах
        sharpe_ratio: Коэффициент Шарпа
        max_drawdown_pct: Максимальная просадка в процентах
        win_rate_pct: Процент прибыльных сделок
        total_trades: Общее количество сделок
        profit_factor: Фактор прибыли (Gross Profit / Gross Loss)
        avg_win_pct: Средний процент прибыльной сделки
        avg_loss_pct: Средний процент убыточной сделки
        expectancy: Математическое ожидание на сделку
        calmar_ratio: Коэффициент Калмара (Return / Max Drawdown)
        sortino_ratio: Коэффициент Сортино
    """
    total_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate_pct: float = 0.0
    total_trades: int = 0
    profit_factor: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    expectancy: float = 0.0
    calmar_ratio: float = 0.0
    sortino_ratio: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует метрики в словарь."""
        return {
            'total_return_pct': round(self.total_return_pct, 2),
            'sharpe_ratio': round(self.sharpe_ratio, 3),
            'max_drawdown_pct': round(self.max_drawdown_pct, 2),
            'win_rate_pct': round(self.win_rate_pct, 2),
            'total_trades': self.total_trades,
            'profit_factor': round(self.profit_factor, 3),
            'avg_win_pct': round(self.avg_win_pct, 2),
            'avg_loss_pct': round(self.avg_loss_pct, 2),
            'expectancy': round(self.expectancy, 2),
            'calmar_ratio': round(self.calmar_ratio, 3),
            'sortino_ratio': round(self.sortino_ratio, 3)
        }

    def is_profitable(self) -> bool:
        """Проверяет, является ли стратегия прибыльной."""
        return self.total_return_pct > 0 and self.profit_factor > 1.0

    def get_risk_adjusted_return(self) -> float:
        """Возвращает доходность с поправкой на риск."""
        return self.sharpe_ratio * self.total_return_pct if self.sharpe_ratio > 0 else 0


@dataclass
class NewsArticle:
    """
    Стандартный формат новостной статьи.

    Attributes:
        title: Заголовок статьи
        published: Дата публикации
        source: Источник
        sentiment: Сентимент ('positive', 'negative', 'neutral')
        score: Числовая оценка сентимента (-1 до 1)
        confidence: Уверенность в оценке (0 до 1)
        summary: Краткое содержание
        link: Ссылка на полную статью
        ticker: Связанный тикер
        relevance: Релевантность (0 до 1)
    """
    title: str
    published: datetime
    source: str
    sentiment: str = "neutral"
    score: float = 0.0
    confidence: float = 0.5
    summary: str = ""
    link: str = ""
    ticker: str = "BTC"
    relevance: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует статью в словарь."""
        return {
            'title': self.title,
            'published': self.published.isoformat(),
            'source': self.source,
            'sentiment': self.sentiment,
            'score': self.score,
            'confidence': self.confidence,
            'summary': self.summary,
            'link': self.link,
            'ticker': self.ticker,
            'relevance': self.relevance
        }

    def get_sentiment_icon(self) -> str:
        """Возвращает иконку сентимента."""
        if self.score > 0.2:
            return "🟢"
        elif self.score < -0.2:
            return "🔴"
        return "🟡"

    def get_sentiment_text(self) -> str:
        """Возвращает текстовое описание сентимента."""
        if self.score > 0.2:
            return "ПОЛОЖИТЕЛЬНЫЙ"
        elif self.score < -0.2:
            return "ОТРИЦАТЕЛЬНЫЙ"
        return "НЕЙТРАЛЬНЫЙ"


@dataclass
class ForecastResult:
    """
    Стандартный формат результата прогноза.

    Attributes:
        median: Медианный прогноз (pandas Series или Dict)
        lower: Нижняя граница доверительного интервала
        upper: Верхняя граница доверительного интервала
        symbol: Торговая пара
        timeframe: Таймфрейм
        horizon: Горизонт прогноза в свечах
        model_weights: Веса моделей в ансамбле
        market_regime: Рыночный режим ('trending', 'ranging', 'volatile')
        sentiment_used: Использованный сентимент при прогнозе
        sentiment_corrected: Была ли применена коррекция по сентименту
        macro_used: Использованный макро-коэффициент
        last_price: Последняя известная цена
        first_prediction: Первое прогнозное значение
        timestamp: Время создания прогноза
        status: Статус ('success', 'error', 'cached')
    """
    median: Union[pd.Series, Dict[str, float]]
    lower: Union[pd.Series, Dict[str, float], None]
    upper: Union[pd.Series, Dict[str, float], None]
    symbol: str
    timeframe: str
    horizon: int
    model_weights: Dict[str, float]
    market_regime: str
    sentiment_used: float
    sentiment_corrected: bool
    macro_used: float
    last_price: float
    first_prediction: Optional[float] = None
    timestamp: str = ""
    status: str = "success"

    def __post_init__(self) -> None:
        """Пост-инициализация: устанавливает timestamp если не задан."""
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()
        if self.first_prediction is None and not self._is_empty(self.median):
            if isinstance(self.median, dict):
                self.first_prediction = float(next(iter(self.median.values()))) if self.median else None
            else:
                self.first_prediction = float(self.median.iloc[0])

    def _is_empty(self, data: Any) -> bool:
        """Проверяет, пусты ли данные."""
        if data is None:
            return True
        if isinstance(data, dict):
            return len(data) == 0
        if isinstance(data, pd.Series):
            return data.empty
        return False

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует прогноз в словарь для JSON сериализации."""
        return {
            'median': self._serialize_series(self.median),
            'lower': self._serialize_series(self.lower) if self.lower is not None else {},
            'upper': self._serialize_series(self.upper) if self.upper is not None else {},
            'symbol': self.symbol,
            'timeframe': self.timeframe,
            'horizon': self.horizon,
            'model_weights': self.model_weights,
            'market_regime': self.market_regime,
            'sentiment_used': self.sentiment_used,
            'sentiment_corrected': self.sentiment_corrected,
            'macro_used': self.macro_used,
            'last_price': self.last_price,
            'first_prediction': self.first_prediction,
            'timestamp': self.timestamp,
            'status': self.status
        }

    @staticmethod
    def _serialize_series(series: Union[pd.Series, Dict]) -> Dict[str, float]:
        """Сериализует pandas Series или dict в словарь."""
        if series is None:
            return {}
        if isinstance(series, dict):
            return {str(k): float(v) for k, v in series.items() if isinstance(v, (int, float))}
        if isinstance(series, pd.Series):
            if series.empty:
                return {}
            return {idx.strftime('%Y-%m-%d %H:%M:%S'): float(val)
                    for idx, val in series.items() if not pd.isna(val) and not pd.isna(idx)}
        return {}

    def get_expected_move_pct(self) -> float:
        """Возвращает ожидаемое движение в процентах."""
        if self.first_prediction and self.last_price > 0:
            return (self.first_prediction - self.last_price) / self.last_price * 100
        return 0.0

    def get_volatility_forecast(self) -> float:
        """Возвращает прогнозируемую волатильность."""
        if not self._is_empty(self.upper) and not self._is_empty(self.lower):
            upper = self.upper.iloc[0] if isinstance(self.upper, pd.Series) else next(iter(self.upper.values()))
            lower = self.lower.iloc[0] if isinstance(self.lower, pd.Series) else next(iter(self.lower.values()))
            mid = (upper + lower) / 2
            if mid > 0:
                return (upper - lower) / mid
        return 0.0


@dataclass
class OptimizationParams:
    """
    Параметры оптимизации стратегии.

    Attributes:
        sl_atr_mult: Множитель ATR для стоп-лосса
        tp_atr_mult: Множитель ATR для тейк-профита
        atr_period: Период ATR
        ema_short: Период быстрой EMA
        ema_long: Период медленной EMA
        rsi_os: Уровень перепроданности RSI
        rsi_ob: Уровень перекупленности RSI
        rsi_period: Период RSI
        adx_period: Период ADX
        adx_threshold: Порог ADX для подтверждения тренда
        sentiment_weight: Вес сентимента (0-1)
        use_adx_filter: Использовать ADX фильтр
        use_bb_filter: Использовать Bollinger Bands фильтр
        volume_filter: Использовать фильтр объёма
        use_ema200_filter: Использовать EMA200 фильтр
        use_sentiment: Использовать сентимент
        commission: Комиссия за сделку
        slippage: Проскальзывание
        risk_per_trade: Риск на сделку (% от капитала)
        initial_capital: Начальный капитал
    """
    sl_atr_mult: float = 2.0
    tp_atr_mult: float = 3.0
    atr_period: int = 14
    ema_short: int = 9
    ema_long: int = 50
    rsi_os: int = 40
    rsi_ob: int = 60
    rsi_period: int = 14
    adx_period: int = 14
    adx_threshold: int = 20
    sentiment_weight: float = 0.3
    use_adx_filter: bool = False
    use_bb_filter: bool = False
    volume_filter: bool = False
    use_ema200_filter: bool = False
    use_sentiment: bool = True
    commission: float = 0.0006
    slippage: float = 0.0005
    risk_per_trade: float = 0.02
    initial_capital: float = 10000.0

    def to_dict(self) -> Dict[str, Any]:
        """Преобразует параметры в словарь."""
        return {
            'sl_atr_mult': self.sl_atr_mult,
            'tp_atr_mult': self.tp_atr_mult,
            'atr_period': self.atr_period,
            'ema_short': self.ema_short,
            'ema_long': self.ema_long,
            'rsi_os': self.rsi_os,
            'rsi_ob': self.rsi_ob,
            'rsi_period': self.rsi_period,
            'adx_period': self.adx_period,
            'adx_threshold': self.adx_threshold,
            'sentiment_weight': self.sentiment_weight,
            'use_adx_filter': 1 if self.use_adx_filter else 0,
            'use_bb_filter': 1 if self.use_bb_filter else 0,
            'volume_filter': 1 if self.volume_filter else 0,
            'use_ema200_filter': 1 if self.use_ema200_filter else 0,
            'use_sentiment': 1 if self.use_sentiment else 0,
            'commission': self.commission,
            'slippage': self.slippage,
            'risk_per_trade': self.risk_per_trade,
            'initial_capital': self.initial_capital
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OptimizationParams':
        """Создаёт параметры из словаря."""
        return cls(
            sl_atr_mult=float(data.get('sl_atr_mult', 2.0)),
            tp_atr_mult=float(data.get('tp_atr_mult', 3.0)),
            atr_period=int(data.get('atr_period', 14)),
            ema_short=int(data.get('ema_short', 9)),
            ema_long=int(data.get('ema_long', 50)),
            rsi_os=int(data.get('rsi_os', 40)),
            rsi_ob=int(data.get('rsi_ob', 60)),
            rsi_period=int(data.get('rsi_period', 14)),
            adx_period=int(data.get('adx_period', 14)),
            adx_threshold=int(data.get('adx_threshold', 20)),
            sentiment_weight=float(data.get('sentiment_weight', 0.3)),
            use_adx_filter=bool(data.get('use_adx_filter', False)),
            use_bb_filter=bool(data.get('use_bb_filter', False)),
            volume_filter=bool(data.get('volume_filter', False)),
            use_ema200_filter=bool(data.get('use_ema200_filter', False)),
            use_sentiment=bool(data.get('use_sentiment', True)),
            commission=float(data.get('commission', 0.0006)),
            slippage=float(data.get('slippage', 0.0005)),
            risk_per_trade=float(data.get('risk_per_trade', 0.02)),
            initial_capital=float(data.get('initial_capital', 10000.0))
        )


class TrainingStatus(Enum):
    """Статусы обучения автономного движка."""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"
    ERROR = "error"

    def is_active(self) -> bool:
        return self in [TrainingStatus.RUNNING, TrainingStatus.PAUSED]

    def is_finished(self) -> bool:
        return self in [TrainingStatus.COMPLETED, TrainingStatus.STOPPED, TrainingStatus.ERROR]

    def get_icon(self) -> str:
        icons = {
            TrainingStatus.IDLE: "⚪",
            TrainingStatus.RUNNING: "🟢",
            TrainingStatus.PAUSED: "🟡",
            TrainingStatus.COMPLETED: "✅",
            TrainingStatus.STOPPED: "⏹️",
            TrainingStatus.ERROR: "🔴"
        }
        return icons.get(self, "⚪")

    def get_text(self) -> str:
        texts = {
            TrainingStatus.IDLE: "Ожидание",
            TrainingStatus.RUNNING: "Обучение активно",
            TrainingStatus.PAUSED: "Обучение на паузе",
            TrainingStatus.COMPLETED: "Обучение завершено",
            TrainingStatus.STOPPED: "Обучение остановлено",
            TrainingStatus.ERROR: "Ошибка обучения"
        }
        return texts.get(self, "Неизвестно")


# ============================================================================
# 1. ИНТЕРФЕЙСЫ ДЛЯ ЗАГРУЗКИ И ХРАНЕНИЯ ДАННЫХ
# ============================================================================

class IDataStorage(ABC):
    """Интерфейс для хранилища OHLC данных."""

    @abstractmethod
    def save_candles(self, symbol: str, timeframe: str, df: pd.DataFrame,
                     source: str = "api") -> int:
        """Сохраняет свечи в хранилище."""
        pass

    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str, limit: int = 1000,
                    since: Optional[datetime] = None) -> pd.DataFrame:
        """Получает свечи из хранилища."""
        pass

    @abstractmethod
    def get_last_timestamp(self, symbol: str, timeframe: str) -> Optional[datetime]:
        """Возвращает последний timestamp в хранилище."""
        pass

    @abstractmethod
    def get_candles_count(self, symbol: str, timeframe: str) -> int:
        """Возвращает общее количество свечей в хранилище."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш памяти."""
        pass


class IMarketDataProvider(ABC):
    """Интерфейс для получения рыночных данных с бирж."""

    @abstractmethod
    def fetch_historical(self, symbol: str, timeframe: str, limit: int = 1000,
                         force_refresh: bool = False) -> pd.DataFrame:
        """Загружает исторические данные с пагинацией."""
        pass

    @abstractmethod
    def fetch_incremental(self, symbol: str, timeframe: str,
                          max_candles: int = 100) -> pd.DataFrame:
        """Загружает только новые свечи (инкрементально)."""
        pass

    @abstractmethod
    def get_current_price(self, symbol: str) -> Optional[float]:
        """Возвращает текущую цену символа."""
        pass

    @abstractmethod
    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """Возвращает тикерную информацию."""
        pass

    @abstractmethod
    def fetch_funding_rate(self, symbol: str) -> Optional[float]:
        """Возвращает текущую ставку финансирования."""
        pass

    @abstractmethod
    def get_available_symbols(self) -> List[str]:
        """Возвращает список доступных торговых пар."""
        pass

    @abstractmethod
    def get_source_status(self) -> Dict[str, Any]:
        """Возвращает статус всех источников данных."""
        pass


class IDataFetcher(IMarketDataProvider, IDataStorage):
    """Полный интерфейс загрузчика данных."""
    pass


# ============================================================================
# 2. ИНТЕРФЕЙСЫ ДЛЯ ТЕХНИЧЕСКИХ ИНДИКАТОРОВ
# ============================================================================

class ITechnicalIndicators(ABC):
    """Интерфейс для расчёта технических индикаторов."""

    @abstractmethod
    def add_all(self, df: pd.DataFrame, params: Optional[Dict] = None) -> pd.DataFrame:
        """Добавляет все технические индикаторы в DataFrame."""
        pass

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame, params: Dict,
                         sentiment_series: Optional[pd.Series] = None) -> np.ndarray:
        """Генерирует торговые сигналы на основе индикаторов."""
        pass

    @abstractmethod
    def get_required_columns(self) -> List[str]:
        """Возвращает список обязательных колонок для расчёта индикаторов."""
        return ['open', 'high', 'low', 'close', 'volume']


# ============================================================================
# 3. ИНТЕРФЕЙСЫ ДЛЯ БЭКТЕСТИРОВАНИЯ
# ============================================================================

class IBacktestEngine(ABC):
    """Интерфейс движка бэктестирования."""

    @abstractmethod
    def run(self, df: pd.DataFrame, signals: np.ndarray,
            sl_atr_mult: float, tp_atr_mult: float) -> pd.Series:
        """Запускает бэктест на исторических данных."""
        pass

    @abstractmethod
    def calculate_metrics(self, equity: pd.Series,
                          price_series: Optional[pd.Series] = None) -> BacktestMetrics:
        """Рассчитывает метрики качества бэктеста."""
        pass

    @abstractmethod
    def get_trades(self) -> List[TradeData]:
        """Возвращает список совершённых сделок."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Сбрасывает состояние движка."""
        pass


# ============================================================================
# 4. ИНТЕРФЕЙСЫ ДЛЯ ПРОГНОЗИРОВАНИЯ
# ============================================================================

class IForecastEngine(ABC):
    """Интерфейс движка прогнозирования цен."""

    @abstractmethod
    def predict(self, symbol: str, timeframe: str, horizon: int = 24,
                df: Optional[pd.DataFrame] = None,
                use_sentiment: bool = True,
                use_macro: bool = False) -> ForecastResult:
        """Генерирует прогноз цены."""
        pass

    @abstractmethod
    def update_with_actual(self, symbol: str, timeframe: str,
                           actual_price: float, predicted_price: float) -> None:
        """Обновляет модель фактическими данными."""
        pass

    @abstractmethod
    def get_quality_report(self, symbol: str, timeframe: str) -> str:
        """Возвращает отчёт о точности прогнозов."""
        pass

    @abstractmethod
    def retrain(self, symbol: str, timeframe: str) -> None:
        """Принудительное переобучение моделей."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Сбрасывает состояние движка."""
        pass


class IForecastValidator(ABC):
    """Интерфейс валидатора прогнозов."""

    @abstractmethod
    def set_forecast_engine(self, engine: IForecastEngine) -> None:
        """Устанавливает прогнозный движок."""
        pass

    @abstractmethod
    def record_forecast(self, symbol: str, timeframe: str,
                        predictions: List[Dict], horizon: int,
                        model_name: str = "ensemble") -> int:
        """Сохраняет прогноз для последующей проверки."""
        pass

    @abstractmethod
    def update_actuals(self, symbol: str, timeframe: str, df: pd.DataFrame) -> int:
        """Обновляет фактические цены для сохранённых прогнозов."""
        pass

    @abstractmethod
    def get_metrics(self, symbol: str, timeframe: str,
                    window_days: Optional[int] = None) -> Dict[str, Any]:
        """Возвращает метрики точности прогнозов."""
        pass

    @abstractmethod
    def check_and_retrain(self, symbol: str, timeframe: str) -> bool:
        """Проверяет качество прогнозов и инициирует переобучение."""
        pass

    @abstractmethod
    def save_aggregated_metrics(self, symbol: str, timeframe: str,
                                mae: float, rmse: float,
                                accuracy_pct: float, count: int,
                                **kwargs) -> None:
        """Сохраняет агрегированные метрики в базу."""
        pass

    @abstractmethod
    def get_last_aggregated_metrics(self, symbol: str, timeframe: str) -> Optional[Dict]:
        """Возвращает последние сохранённые агрегированные метрики."""
        pass

    @abstractmethod
    def cleanup_old_records(self, days: int = 30) -> int:
        """Удаляет старые записи из базы данных."""
        pass

    @abstractmethod
    def vacuum(self) -> None:
        """Выполняет VACUUM для базы данных."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш метрик."""
        pass


# ============================================================================
# 5. ИНТЕРФЕЙСЫ ДЛЯ ОПТИМИЗАЦИИ (ATE)
# ============================================================================

class IOptimizer(ABC):
    """Интерфейс оптимизатора параметров."""

    @abstractmethod
    def optimize(self, objective_func: Callable[[Dict], float],
                 progress_callback: Optional[Callable[[int, int, float, float], None]] = None) -> Dict[str, Any]:
        """Запускает оптимизацию."""
        pass

    @abstractmethod
    def get_best_params(self) -> Dict:
        """Возвращает лучшие найденные параметры."""
        pass

    @abstractmethod
    def get_best_value(self) -> float:
        """Возвращает лучшее значение fitness."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Сбрасывает состояние оптимизатора."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Принудительная остановка оптимизации."""
        pass


class IAutonomousTrainingEngine(ABC):
    """Интерфейс автономного движка обучения."""

    @abstractmethod
    def start(self) -> None:
        """Запускает процесс оптимизации."""
        pass

    @abstractmethod
    def pause(self) -> None:
        """Приостанавливает оптимизацию."""
        pass

    @abstractmethod
    def resume(self) -> None:
        """Возобновляет оптимизацию."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Останавливает оптимизацию."""
        pass

    @abstractmethod
    def get_status(self) -> Dict[str, Any]:
        """Возвращает текущий статус обучения."""
        pass

    @abstractmethod
    def get_best_params(self) -> Dict:
        """Возвращает лучшие параметры."""
        pass


# ============================================================================
# 6. ИНТЕРФЕЙСЫ ДЛЯ АНАЛИЗА СЕНТИМЕНТА
# ============================================================================

class ISentimentAnalyzer(ABC):
    """Интерфейс анализатора сентимента."""

    @abstractmethod
    def predict_single(self, text: str, language: Optional[str] = None,
                       ticker: Optional[str] = None,
                       source: Optional[str] = None) -> Dict[str, Any]:
        """Анализирует сентимент одного текста."""
        pass

    @abstractmethod
    def predict_batch(self, texts: List[str],
                      languages: Optional[List[str]] = None,
                      ticker: Optional[str] = None) -> List[Dict]:
        """Анализирует сентимент нескольких текстов."""
        pass

    @abstractmethod
    def get_sentiment_series(self, df_index: pd.DatetimeIndex,
                             max_articles: int = 100,
                             use_smoothing: bool = True,
                             ticker: Optional[str] = None) -> pd.Series:
        """Возвращает временной ряд сентимента."""
        pass

    @abstractmethod
    def analyze_news_sync(self, max_articles: int = 100,
                          ticker: Optional[str] = None) -> List[Dict]:
        """Анализирует новости с кэшированием."""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику анализатора."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает все кэши предсказаний."""
        pass


# ============================================================================
# 7. ИНТЕРФЕЙСЫ ДЛЯ ЧАТ-АССИСТЕНТА
# ============================================================================

class IChatEngine(ABC):
    """Интерфейс чат-ассистента."""

    @abstractmethod
    def process_message(self, message: str, context: Dict) -> Dict[str, Any]:
        """Обрабатывает сообщение пользователя."""
        pass

    @abstractmethod
    def clear_context(self, session_id: str) -> bool:
        """Очищает контекст диалога."""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику работы чата."""
        pass


# ============================================================================
# 8. ИНТЕРФЕЙСЫ ДЛЯ НОВОСТЕЙ
# ============================================================================

class INewsProvider(ABC):
    """Интерфейс провайдера новостей."""

    @abstractmethod
    def fetch_news(self, max_articles: int = 100,
                   force_refresh: bool = False) -> List[NewsArticle]:
        """Загружает новости из всех источников."""
        pass

    @abstractmethod
    def get_sentiment_stats(self) -> Dict[str, Any]:
        """Возвращает статистику сентимента по новостям."""
        pass

    @abstractmethod
    def get_source_stats(self) -> Dict[str, Any]:
        """Возвращает статистику работы источников новостей."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш новостей."""
        pass


# ============================================================================
# 9. ИНТЕРФЕЙСЫ ДЛЯ БАЗЫ ДАННЫХ
# ============================================================================

class IDatabaseManager(ABC):
    """Интерфейс менеджера базы данных."""

    @abstractmethod
    def save_strategy(self, name: str, params: Dict, symbol: str,
                      timeframe: str) -> bool:
        """Сохраняет стратегию в базу данных."""
        pass

    @abstractmethod
    def get_strategies(self, symbol: Optional[str] = None,
                       timeframe: Optional[str] = None) -> List[Dict]:
        """Возвращает список сохранённых стратегий."""
        pass

    @abstractmethod
    def delete_strategy(self, strategy_id: int) -> bool:
        """Удаляет стратегию по ID."""
        pass

    @abstractmethod
    def save_training_session(self, session_data: Dict) -> bool:
        """Сохраняет сессию обучения."""
        pass

    @abstractmethod
    def get_checkpoint(self, symbol: str, timeframe: str) -> Optional[Dict]:
        """Возвращает сохранённую контрольную точку обучения."""
        pass

    @abstractmethod
    def save_checkpoint(self, checkpoint: Dict) -> bool:
        """Сохраняет контрольную точку обучения."""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику базы данных."""
        pass


# ============================================================================
# 10. ИНТЕРФЕЙСЫ ДЛЯ МАКРОЭКОНОМИКИ
# ============================================================================

class IMacroDataProvider(ABC):
    """Интерфейс провайдера макроэкономических данных."""

    @abstractmethod
    def get_fed_rate(self) -> Optional[float]:
        """Возвращает текущую ключевую ставку ФРС."""
        pass

    @abstractmethod
    def get_inflation(self) -> Optional[float]:
        """Возвращает текущий уровень инфляции."""
        pass

    @abstractmethod
    def get_unemployment(self) -> Optional[float]:
        """Возвращает текущий уровень безработицы."""
        pass

    @abstractmethod
    def get_gdp_growth(self) -> Optional[float]:
        """Возвращает рост ВВП."""
        pass

    @abstractmethod
    def get_macro_score(self) -> Dict[str, Any]:
        """Рассчитывает общий макроэкономический скоринг."""
        pass

    @abstractmethod
    def get_all_indicators(self) -> Dict[str, Any]:
        """Возвращает все доступные индикаторы."""
        pass

    @abstractmethod
    def get_historical_macro(self, days: int = 7) -> Dict[str, Any]:
        """Возвращает исторические макроданные."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш макро-данных."""
        pass


# ============================================================================
# 11. ИНТЕРФЕЙСЫ ДЛЯ РИСК-МЕНЕДЖМЕНТА
# ============================================================================

class IRiskManager(ABC):
    """Интерфейс риск-менеджера."""

    @abstractmethod
    def can_trade(self, equity: float) -> Tuple[bool, str]:
        """Проверяет, можно ли совершать сделки."""
        pass

    @abstractmethod
    def calculate_position_size(self, equity: float, entry_price: float,
                                stop_loss_price: float) -> float:
        """Рассчитывает размер позиции на основе риска."""
        pass

    @abstractmethod
    def update_equity(self, equity: float) -> None:
        """Обновляет текущий капитал."""
        pass

    @abstractmethod
    def get_risk_metrics(self) -> Dict[str, Any]:
        """Возвращает текущие риск-метрики."""
        pass


# ============================================================================
# 12. ИНТЕРФЕЙСЫ ДЛЯ ПУЛА СОЕДИНЕНИЙ
# ============================================================================

class IDatabasePool(ABC):
    """Интерфейс пула соединений с базой данных."""

    @abstractmethod
    def get_connection(self) -> Any:
        """Возвращает соединение для текущего потока."""
        pass

    @abstractmethod
    def close_connection(self) -> None:
        """Закрывает соединение для текущего потока."""
        pass

    @abstractmethod
    def execute(self, sql: str, params: Union[tuple, dict, None] = None) -> Any:
        """Выполняет SQL-запрос."""
        pass

    @abstractmethod
    def executemany(self, sql: str, params_list: List[Union[tuple, dict]]) -> Any:
        """Выполняет массовую вставку."""
        pass

    @abstractmethod
    def commit(self) -> None:
        """Фиксирует текущую транзакцию."""
        pass

    @abstractmethod
    def rollback(self) -> None:
        """Откатывает текущую транзакцию."""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику пула."""
        pass

    @abstractmethod
    def vacuum(self) -> None:
        """Выполняет VACUUM для базы данных."""
        pass


# ============================================================================
# 13. ИНТЕРФЕЙСЫ ДЛЯ КЭША
# ============================================================================

class ICacheManager(ABC):
    """Интерфейс менеджера кэша."""

    @abstractmethod
    def get(self, key: str, use_disk: bool = True) -> Optional[Any]:
        """Получает значение из кэша."""
        pass

    @abstractmethod
    def set(self, key: str, value: Any, ttl: int = 3600, use_disk: bool = True) -> None:
        """Сохраняет значение в кэш."""
        pass

    @abstractmethod
    def delete(self, key: str) -> None:
        """Удаляет значение из кэша."""
        pass

    @abstractmethod
    def clear(self) -> None:
        """Очищает кэш."""
        pass

    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику кэша."""
        pass


# ============================================================================
# 14. ИНТЕРФЕЙСЫ ДЛЯ СЕРВИСОВ (НОВАЯ АРХИТЕКТУРА)
# ============================================================================

class IMarketService(ABC):
    """Интерфейс сервиса рыночных данных."""

    @abstractmethod
    def get_current_price(self) -> Optional[float]:
        """Возвращает текущую цену."""
        pass

    @abstractmethod
    def get_historical_data(self, limit: int = 3000) -> pd.DataFrame:
        """Возвращает исторические данные."""
        pass

    @abstractmethod
    def update_price(self, symbol: str = "XAUUSDT", timeframe: str = "1h") -> bool:
        """Обновляет последнюю свечу."""
        pass

    @abstractmethod
    def get_ticker_info(self) -> Dict[str, Any]:
        """Возвращает информацию о тикере."""
        pass

    @abstractmethod
    def get_last_update_time(self) -> Optional[str]:
        """Возвращает время последнего обновления."""
        pass

    @abstractmethod
    def is_data_fresh(self, max_age_seconds: int = 60) -> bool:
        """Проверяет актуальность данных."""
        pass

    @abstractmethod
    def refresh_market_data(self, symbol: str = "XAUUSDT", timeframe: str = "1h") -> bool:
        """Полное обновление рыночных данных."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш."""
        pass


class IForecastService(ABC):
    """Интерфейс сервиса прогнозов."""

    @abstractmethod
    def get_forecast(self) -> Optional[Dict]:
        """Возвращает последний прогноз."""
        pass

    @abstractmethod
    def update_forecast(self, symbol: str, timeframe: str,
                        df: pd.DataFrame, force: bool = False) -> bool:
        """Синхронное обновление прогноза."""
        pass

    @abstractmethod
    def submit_async_forecast(self, symbol: str, timeframe: str,
                              stored_data: Dict) -> str:
        """Отправляет задачу на асинхронное вычисление прогноза."""
        pass

    @abstractmethod
    def get_async_status(self, task_id: str) -> Optional[Dict]:
        """Возвращает статус асинхронной задачи."""
        pass

    @abstractmethod
    def is_forecast_valid(self, symbol: str, timeframe: str,
                          current_df: pd.DataFrame) -> bool:
        """Проверяет актуальность прогноза."""
        pass

    @abstractmethod
    def get_forecast_metrics(self, symbol: str, timeframe: str,
                             window_days: int = 7) -> Dict[str, Any]:
        """Возвращает метрики точности прогнозов."""
        pass

    @abstractmethod
    def refresh_forecast(self, symbol: str, timeframe: str,
                         df: pd.DataFrame) -> bool:
        """Обновляет прогноз, если он устарел."""
        pass

    @abstractmethod
    def clear_forecast(self) -> None:
        """Удаляет прогноз из DataStore."""
        pass


class INewsService(ABC):
    """Интерфейс сервиса новостей."""

    @abstractmethod
    def fetch_and_store(self, max_articles: int = 200) -> List[Dict]:
        """Загружает новости и сохраняет в DataStore."""
        pass

    @abstractmethod
    def get_news(self) -> List[Dict]:
        """Возвращает новости из DataStore."""
        pass

    @abstractmethod
    def translate_article(self, text: str) -> str:
        """Переводит текст."""
        pass

    @abstractmethod
    def get_sentiment_stats(self) -> Dict[str, Any]:
        """Возвращает статистику сентимента."""
        pass

    @abstractmethod
    def get_source_stats(self) -> Dict[str, Any]:
        """Возвращает статистику по источникам."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш новостей."""
        pass


class IMacroService(ABC):
    """Интерфейс сервиса макроданных."""

    @abstractmethod
    def update_macro_data(self) -> Dict[str, Any]:
        """Обновляет макроданные."""
        pass

    @abstractmethod
    def get_macro_data(self) -> Dict:
        """Возвращает макроданные."""
        pass

    @abstractmethod
    def get_macro_score(self) -> Dict:
        """Возвращает макро-скор."""
        pass

    @abstractmethod
    def refresh_macro_data(self) -> bool:
        """Полное обновление макроданных."""
        pass

    @abstractmethod
    def clear_cache(self) -> None:
        """Очищает кэш макроданных."""
        pass


# ============================================================================
# 15. КОМПОЗИТНЫЙ ИНТЕРФЕЙС ДЛЯ ВСЕЙ СИСТЕМЫ
# ============================================================================

class IGRETASystem(ABC):
    """Главный интерфейс всей системы GRETA."""

    @abstractmethod
    def get_data_fetcher(self) -> IDataFetcher:
        """Возвращает загрузчик рыночных данных."""
        pass

    @abstractmethod
    def get_data_store(self) -> Any:
        """Возвращает хранилище данных."""
        pass

    @abstractmethod
    def get_db_pool(self) -> IDatabasePool:
        """Возвращает пул соединений."""
        pass

    @abstractmethod
    def get_forecast_engine(self) -> IForecastEngine:
        """Возвращает движок прогнозирования."""
        pass

    @abstractmethod
    def get_forecast_validator(self) -> IForecastValidator:
        """Возвращает валидатор прогнозов."""
        pass

    @abstractmethod
    def get_sentiment_analyzer(self) -> ISentimentAnalyzer:
        """Возвращает анализатор сентимента."""
        pass

    @abstractmethod
    def get_chat_engine(self) -> IChatEngine:
        """Возвращает чат-ассистента."""
        pass

    @abstractmethod
    def get_news_provider(self) -> INewsProvider:
        """Возвращает провайдера новостей."""
        pass

    @abstractmethod
    def get_macro_provider(self) -> IMacroDataProvider:
        """Возвращает провайдера макро-данных."""
        pass

    @abstractmethod
    def get_risk_manager(self) -> IRiskManager:
        """Возвращает риск-менеджер."""
        pass

    @abstractmethod
    def get_ate_manager(self) -> IAutonomousTrainingEngine:
        """Возвращает менеджер автономного обучения."""
        pass

    @abstractmethod
    def get_market_service(self) -> IMarketService:
        """Возвращает сервис рыночных данных."""
        pass

    @abstractmethod
    def get_forecast_service(self) -> IForecastService:
        """Возвращает сервис прогнозов."""
        pass

    @abstractmethod
    def get_news_service(self) -> INewsService:
        """Возвращает сервис новостей."""
        pass

    @abstractmethod
    def get_macro_service(self) -> IMacroService:
        """Возвращает сервис макроданных."""
        pass

    @abstractmethod
    def create_optimizer(self, param_bounds: Dict, **kwargs) -> IOptimizer:
        """Создаёт оптимизатор параметров."""
        pass

    @abstractmethod
    def create_backtest_engine(self, **kwargs) -> IBacktestEngine:
        """Создаёт движок бэктестирования."""
        pass

    @abstractmethod
    def get_system_status(self) -> Dict[str, Any]:
        """Возвращает статус всех сервисов системы."""
        pass

    @abstractmethod
    def shutdown(self) -> None:
        """Корректно завершает работу системы."""
        pass


# ============================================================================
# 16. ФАБРИЧНЫЕ ИНТЕРФЕЙСЫ
# ============================================================================

T = TypeVar('T')


class IFactory(ABC, Generic[T]):
    """Базовый интерфейс фабрики."""

    @abstractmethod
    def create(self) -> T:
        """Создаёт экземпляр компонента."""
        pass


class IDataFetcherFactory(IFactory[IDataFetcher]):
    """Фабрика для создания загрузчиков данных."""

    @abstractmethod
    def create_for_exchange(self, exchange_name: str) -> IDataFetcher:
        """Создаёт загрузчик для конкретной биржи."""
        pass


class IOptimizerFactory(IFactory[IOptimizer]):
    """Фабрика для создания оптимизаторов."""

    @abstractmethod
    def create_ga_optimizer(self, param_bounds: Dict, **kwargs) -> IOptimizer:
        """Создаёт GA оптимизатор."""
        pass

    @abstractmethod
    def create_hybrid_optimizer(self, param_bounds: Dict, **kwargs) -> IOptimizer:
        """Создаёт гибридный оптимизатор."""
        pass


# ============================================================================
# ЭКСПОРТ
# ============================================================================

__all__ = [
    # Типы данных
    'OHLCV',
    'TradeData',
    'BacktestMetrics',
    'NewsArticle',
    'ForecastResult',
    'OptimizationParams',
    'TrainingStatus',

    # Интерфейсы данных
    'IDataStorage',
    'IMarketDataProvider',
    'IDataFetcher',

    # Интерфейсы индикаторов
    'ITechnicalIndicators',

    # Интерфейсы бэктеста
    'IBacktestEngine',

    # Интерфейсы прогноза
    'IForecastEngine',
    'IForecastValidator',

    # Интерфейсы оптимизации
    'IOptimizer',
    'IAutonomousTrainingEngine',

    # Интерфейсы сентимента
    'ISentimentAnalyzer',

    # Интерфейсы чата
    'IChatEngine',

    # Интерфейсы новостей
    'INewsProvider',

    # Интерфейсы БД
    'IDatabaseManager',

    # Интерфейсы макро
    'IMacroDataProvider',

    # Интерфейсы риск-менеджмента
    'IRiskManager',

    # Интерфейсы пула соединений
    'IDatabasePool',

    # Интерфейсы кэша
    'ICacheManager',

    # Интерфейсы сервисов
    'IMarketService',
    'IForecastService',
    'INewsService',
    'IMacroService',

    # Системный интерфейс
    'IGRETASystem',

    # Фабрики
    'IFactory',
    'IDataFetcherFactory',
    'IOptimizerFactory',
]