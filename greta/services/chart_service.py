#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — Построение графиков: цена, индикаторы, аналитические линии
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

"""
GRETA Chart Service v3.26 – ИСПРАВЛЕННАЯ ПРИВЯЗКА КРУЖКА, ПРОГНОЗА И ОТОБРАЖЕНИЕ СТАРЫХ ПРОГНОЗОВ
================================================================================
- Синий кружок всегда отображается на последней свече (последняя цена из df).
- Прогноз начинается с цены и даты, указанных в самом прогнозе (last_price, last_timestamp).
- Если прогноз не содержит этих полей, используются последние данные из df.
- Горизонтальная линия текущей цены также привязана к последней свече.
- Возраст исторических прогнозов вычисляется по времени (разница между последней датой и датой прогноза),
  а не по индексу свечи, что позволяет корректно отображать старые прогнозы даже при ограниченном количестве свечей в df.
- ИСПРАВЛЕНИЕ v3.26 (2026-09-02): добавлен параметр historical в _prepare_forecast_series,
  чтобы не фильтровать точки исторических прогнозов по last_date.
  Теперь старые прогнозы отображаются пунктиром на всём протяжении.

ИЗМЕНЕНИЯ v3.25 (2026-09-02):
- Разделена логика отрисовки кружка и прогноза.
- Параметр current_price теперь влияет только на кружок и линию.
- Начальная точка прогноза вычисляется из forecast_data.get('last_price') и forecast_data.get('last_timestamp').
- Исправлено поведение при обновлении данных: кружок перемещается по вертикали вместе с ценой.
- ДОБАВЛЕНО: возраст прогнозов вычисляется по времени, а не по индексу.
- ДОБАВЛЕНА: поддержка параметра timeframe для определения длительности свечи.
- ДОБАВЛЕНА: константа FORECAST_HISTORY_LIMIT (по умолчанию 1000 свечей) для фильтрации старых прогнозов.

ИЗМЕНЕНИЯ v3.27 (2026-09-03):
- Увеличен вертикальный размер ценовой части графика (row_heights изменены).
- Добавлен отступ справа для графика сентимента новостей.
- Легенда основного графика перенесена влево.

================================================================================
© 2025-2026 ООО "КВАНТЪ" | ИНН 5024262519 | ОГРН 1265000044748
================================================================================
"""

import logging
import pandas as pd
import numpy as np
import plotly.graph_objs as go
from plotly.subplots import make_subplots
from typing import Dict, Any, List, Optional, Tuple, Union
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class ChartService:
    """
    Сервис построения графиков.
    Все методы статические, не требуют инициализации экземпляра.
    """

    # Лимит для отображения исторических прогнозов (в свечах)
    FORECAST_HISTORY_LIMIT = 1000

    @staticmethod
    def _get_candle_seconds(timeframe: str) -> int:
        """
        Возвращает длительность одной свечи в секундах для указанного таймфрейма.
        Если timeframe не распознан, возвращается 3600 (1 час).

        Args:
            timeframe: Таймфрейм (например, '1m', '5m', '1h', '1d')

        Returns:
            int: Длительность в секундах
        """
        mapping = {
            '1m': 60,
            '5m': 300,
            '15m': 900,
            '30m': 1800,
            '1h': 3600,
            '2h': 7200,
            '4h': 14400,
            '6h': 21600,
            '8h': 28800,
            '12h': 43200,
            '1d': 86400,
            '1w': 604800,
        }
        return mapping.get(timeframe, 3600)

    @staticmethod
    def _apply_default_layout(fig: go.Figure, height: Optional[int] = None, uirevision: str = 'chart') -> go.Figure:
        """
        Применяет общие настройки к фигуре: autosize, отступы,
        а также принудительно устанавливает тёмную тему.
        uirevision задаётся извне, чтобы обеспечить перерисовку при изменении данных.
        Легенда перенесена влево.
        """
        fig.update_layout(
            template='plotly_dark',
            autosize=True,
            uirevision=uirevision,
            dragmode='pan',
            margin=dict(l=10, r=10, t=40, b=30),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="left",
                x=0.02,
                bgcolor='rgba(0,0,0,0.5)'
            ),
            hovermode='x unified',
        )
        if height:
            fig.update_layout(height=height)
        return fig

    @staticmethod
    def _format_price(price: float) -> str:
        """Форматирует цену с символом доллара."""
        return f"${price:.2f}"

    @staticmethod
    def _add_current_price_indicator(fig: go.Figure, current_price: float, last_date: datetime,
                                     yaxis_ref: str = 'y',
                                     line_color: str = 'rgba(0, 212, 255, 0.6)',
                                     dot_color: str = '#00d4ff') -> None:
        """
        Горизонтальная пунктирная линия цены последнего закрытия (слева) +
        точка на последней закрытой свече. Цвет передаётся извне:
        зелёный/красный в зависимости от закрытия к предыдущей свече.
        """
        if current_price is None or current_price <= 0:
            return

        # Кружок на последней закрытой свече (слева).
        fig.add_trace(
            go.Scatter(
                x=[last_date],
                y=[current_price],
                mode='markers',
                marker=dict(
                    color=dot_color,
                    size=10,
                    symbol='circle',
                    line=dict(color='#ffffff', width=1.2)
                ),
                showlegend=False,
                hoverinfo='skip',
                name='Закрытие (последняя свеча)'
            ),
            row=1, col=1
        )

    @staticmethod
    def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
        """
        Рассчитывает технические индикаторы: RSI, MACD, скользящие средние.
        Используется для построения графика.
        """
        df = df.copy()

        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))
        df['rsi'] = df['rsi'].fillna(50)

        # MACD
        exp1 = df['close'].ewm(span=12, adjust=False).mean()
        exp2 = df['close'].ewm(span=26, adjust=False).mean()
        df['macd'] = exp1 - exp2
        df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()
        df['macd_hist'] = df['macd'] - df['macd_signal']
        df['macd'] = df['macd'].fillna(0)
        df['macd_signal'] = df['macd_signal'].fillna(0)
        df['macd_hist'] = df['macd_hist'].fillna(0)

        return df

    @staticmethod
    def _prepare_forecast_series(series, current_price: Optional[float] = None,
                                 start_date: Optional[datetime] = None,
                                 last_date: Optional[datetime] = None,
                                 historical: bool = False):
        """
        Подготавливает серию прогноза для добавления на график.
        Все временные метки приводятся к UTC.
        Начальная точка берётся из start_price и start_date.
        Если historical=True, фильтрация по last_date не применяется (показываем все точки).
        Возвращает (xs, ys) – списки координат.
        """
        if series is None:
            return [], []
        if isinstance(series, dict):
            xs = list(series.keys())
            ys = list(series.values())
        elif isinstance(series, pd.Series):
            xs = series.index.tolist()
            ys = series.values.tolist()
        else:
            return [], []

        if not xs or not ys:
            return [], []

        # Приводим к UTC с помощью pandas
        try:
            xs = pd.to_datetime(xs, utc=True)
        except Exception:
            xs = pd.to_datetime(xs, errors='coerce')

        # Фильтруем только будущие точки (строго позже last_date, если он передан и не historical)
        if last_date is not None and not historical:
            filtered = [(x, y) for x, y in zip(xs, ys) if isinstance(x, pd.Timestamp) and x > last_date]
        else:
            filtered = [(x, y) for x, y in zip(xs, ys) if isinstance(x, pd.Timestamp)]

        if not filtered:
            return [], []

        filtered.sort(key=lambda t: t[0])

        # Если заданы start_date и current_price, добавляем начальную точку
        if start_date is not None and current_price is not None:
            xs_ext = [start_date] + [x for x, _ in filtered]
            ys_ext = [current_price] + [y for _, y in filtered]
            return xs_ext, ys_ext
        else:
            xs_ext = [x for x, _ in filtered]
            ys_ext = [y for _, y in filtered]
            return xs_ext, ys_ext

    @staticmethod
    def create_market_chart(
        df: pd.DataFrame,
        symbol: str,
        forecast_data: Optional[Dict] = None,
        change_24h: float = 0.0,
        current_price: Optional[float] = None,
        current_date: Optional[datetime] = None,  # больше не используется для прогноза, оставлен для совместимости
        display_limit: int = 1500,
        zoom_factor: float = 0.75,
        y_padding: float = 0.05,
        scale_type: str = 'linear',
        use_gl: bool = False,
        use_autorange: bool = False,
        timeframe: Optional[str] = None,
        forecast_history: Optional[List[Dict]] = None,
        breakout: Optional[Dict] = None,
        confirmed_breakouts: Optional[List[Dict]] = None,
        view_epoch: Optional[int] = None,
    ) -> go.Figure:
        """
        Строит основной график с ценой, объёмом, MACD, RSI, прогнозом и текущей ценой.
        Текущая цена отображается как горизонтальная линия с подсветкой на шкале Y.
        Если данные отображения устарели (>300 секунд), начальная дата прогноза
        устанавливается на текущее время, чтобы линия не отрывалась от кружка.

        Аргументы:
            current_price: Цена для отображения синего кружка (последняя цена из df).
            forecast_data: прогноз, содержащий поля median, lower, upper, а также
                           last_price и last_timestamp для начальной точки прогноза.
            forecast_history: список исторических прогнозов.
            timeframe: Таймфрейм для вычисления длительности свечи (используется для расчёта возраста прогноза).
        """
        if df is None or df.empty:
            fig = go.Figure()
            fig.update_layout(
                title="Нет данных",
                template='plotly_dark',
                dragmode='pan',
                hovermode='x unified',
                uirevision='chart'
            )
            return ChartService._apply_default_layout(fig, uirevision='chart')

        # Удаляем строки с NaN индексами
        df = df[df.index.notna()]
        if df.empty:
            fig = go.Figure()
            fig.update_layout(
                title="Нет данных после фильтрации",
                template='plotly_dark',
                dragmode='pan',
                hovermode='x unified',
                uirevision='chart'
            )
            return ChartService._apply_default_layout(fig, uirevision='chart')

        # Ограничиваем количество отображаемых точек для производительности
        if len(df) > display_limit:
            df = df.tail(display_limit)

        # Рассчитываем индикаторы (только для отображаемой части)
        df = ChartService.calculate_indicators(df)

        last_price = float(df['close'].iloc[-1])
        last_date = df.index[-1]
        now = datetime.now(timezone.utc)

        # Используем переданный current_price для кружка, если он не None, иначе last_price
        price_for_indicator = current_price if current_price is not None else last_price

        # ── Точка привязки прогноза ──────────────────────────────────────
        # Прогноз ЖЁСТКО привязан к моменту своего расчёта (last_timestamp /
        # last_price). Мы НЕ переносим его к текущей цене: линия остаётся на
        # месте, а фактическая цена дорисовывается вперёд — так видно,
        # совпадает ли прогноз с реальным движением.
        forecast_start_price = None
        forecast_start_date = None
        if forecast_data and forecast_data.get('status') == 'success':
            forecast_start_price = forecast_data.get('last_price')
            forecast_start_date = forecast_data.get('last_timestamp')

            # Если в прогнозе нет anchor-полей — берём первую точку медианы.
            median_series = forecast_data.get('median')
            first_ts = None
            first_val = None
            try:
                if isinstance(median_series, dict) and median_series:
                    first_ts = min(median_series.keys())
                    first_val = median_series[first_ts]
                elif isinstance(median_series, pd.Series) and not median_series.empty:
                    first_ts = median_series.index[0]
                    first_val = median_series.iloc[0]
            except Exception:
                first_ts, first_val = None, None

            if forecast_start_date:
                try:
                    forecast_start_date = pd.to_datetime(forecast_start_date, utc=True)
                except Exception:
                    forecast_start_date = None
            if forecast_start_date is None and first_ts is not None:
                try:
                    forecast_start_date = pd.to_datetime(first_ts, utc=True)
                except Exception:
                    forecast_start_date = None
            if forecast_start_price is None and first_val is not None:
                try:
                    forecast_start_price = float(first_val)
                except Exception:
                    forecast_start_price = None

        # Fallback только если прогноз вообще без данных.
        if forecast_start_price is None:
            forecast_start_price = last_price
            forecast_start_date = last_date
        if forecast_start_date is None:
            forecast_start_date = last_date

        # Для исторических прогнозов (пунктир) начало не требуется

        has_volume = 'volume' in df.columns
        has_macd_hist = 'macd_hist' in df.columns

        # Определяем количество строк и высоты
        # Увеличена ценовая часть
        if has_volume:
            rows = 4
            row_heights = [0.74, 0.09, 0.09, 0.08]   # цена 74%, индикаторы второстепенны
            subplot_titles = ["", "📊 Объём", "📉 MACD", "📊 RSI"]
        else:
            rows = 3
            row_heights = [0.80, 0.12, 0.08]         # цена 80%
            subplot_titles = ["", "📉 MACD", "📊 RSI"]

        fig = make_subplots(
            rows=rows, cols=1, shared_xaxes=True,
            vertical_spacing=0.05,
            row_heights=row_heights,
            subplot_titles=subplot_titles
        )

        # uirevision: символ + таймфрейм + epoch сброса.
        # ФИКС v24.64: при нажатии «Сбросить масштаб» epoch меняется ->
        # uirevision меняется -> Plotly гарантированно сбрасывает zoom.
        uirevision = f"chart_{symbol}_{timeframe or '1m'}"
        if view_epoch is not None:
            uirevision += f"_e{view_epoch}"

        # Выбираем класс трассы (Scatter или Scattergl)
        trace_cls = go.Scattergl if use_gl else go.Scatter

        # --------------------------------------------------------------------
        # Основной график цены
        # --------------------------------------------------------------------
        row = 1
        fig.add_trace(
            trace_cls(
                x=df.index,
                y=df['close'],
                mode='lines+markers',
                name='Цена (закрытые свечи)',
                line=dict(color='#00d4ff', width=2),
                marker=dict(size=6, color='#00d4ff', symbol='circle',
                            line=dict(color='#ffffff', width=0.8)),
                fill='tozeroy',
                fillcolor='rgba(0,212,255,0.05)',
                uirevision=uirevision
            ),
            row=row, col=1
        )

        # --- Настройка оси X (управляется параметром use_autorange) ---
        if use_autorange or len(df) <= 4:
            x_range = None
        else:
            start_idx = int(len(df) * (1 - zoom_factor))
            x_range = [df.index[start_idx], df.index[-1]]

        # --- Настройка оси Y (отступы) ---
        y_min = df['close'].min()
        y_max = df['close'].max()
        y_padding_abs = max(1.0, (y_max - y_min) * y_padding)

        if scale_type == 'log':
            y_type = 'log'
        else:
            y_type = 'linear'

        fig.update_yaxes(
            title_text="Цена (USD)",
            row=row, col=1,
            tickformat="$.2f",
            gridcolor='rgba(128,128,128,0.2)',
            range=[y_min - y_padding_abs, y_max + y_padding_abs],
            type=y_type,
            uirevision=uirevision
        )

        # Применяем настройки оси X ко всем подграфикам
        for r in range(1, rows + 1):
            if x_range is not None:
                fig.update_xaxes(range=x_range, row=r, col=1, uirevision=uirevision)
            else:
                fig.update_xaxes(autorange=True, row=r, col=1, uirevision=uirevision)

        # --------------------------------------------------------------------
        # Объём (Bar — не поддерживает Scattergl, оставляем как есть)
        # --------------------------------------------------------------------
        row += 1
        if has_volume:
            colors = [
                '#00ff88' if df['close'].iloc[i] >= df['close'].iloc[i-1]
                else '#ff4466' if i > 0
                else '#00ff88'
                for i in range(len(df))
            ]
            fig.add_trace(
                go.Bar(
                    x=df.index,
                    y=df['volume'],
                    marker_color=colors,
                    opacity=0.6,
                    showlegend=False,
                    name='Объём',
                    uirevision=uirevision
                ),
                row=row, col=1
            )
            fig.update_yaxes(
                title_text="Объём",
                row=row, col=1,
                range=[0, df['volume'].max() * 1.1 if df['volume'].max() > 0 else 1],
                tickformat=",.0f",
                gridcolor='rgba(128,128,128,0.2)',
                uirevision=uirevision
            )
            row += 1

        # --------------------------------------------------------------------
        # MACD
        # --------------------------------------------------------------------
        if 'macd' in df.columns:
            fig.add_trace(
                trace_cls(
                    x=df.index,
                    y=df['macd'],
                    mode='lines',
                    name='MACD',
                    line=dict(color='#00ff88', width=1.5),
                    uirevision=uirevision
                ),
                row=row, col=1
            )
            fig.add_trace(
                trace_cls(
                    x=df.index,
                    y=df['macd_signal'],
                    mode='lines',
                    name='Signal',
                    line=dict(color='#ff4466', width=1.5),
                    uirevision=uirevision
                ),
                row=row, col=1
            )
            if has_macd_hist:
                hist_colors = ['#00ff88' if val >= 0 else '#ff4466' for val in df['macd_hist']]
                fig.add_trace(
                    go.Bar(
                        x=df.index,
                        y=df['macd_hist'],
                        name='Hist',
                        marker_color=hist_colors,
                        opacity=0.6,
                        uirevision=uirevision
                    ),
                    row=row, col=1
                )

            # Определяем диапазон
            all_vals = pd.concat([df['macd'], df['macd_signal']], axis=0).dropna()
            if has_macd_hist:
                all_vals = pd.concat([all_vals, df['macd_hist']], axis=0).dropna()
            macd_max = 1.0
            if not all_vals.empty:
                macd_max = max(abs(all_vals.min()), abs(all_vals.max()), 1.0)

            fig.update_yaxes(
                title_text="MACD",
                row=row, col=1,
                range=[-macd_max * 1.2, macd_max * 1.2],
                gridcolor='rgba(128,128,128,0.2)',
                zeroline=True,
                uirevision=uirevision
            )
            row += 1

        # --------------------------------------------------------------------
        # RSI
        # --------------------------------------------------------------------
        if 'rsi' in df.columns:
            fig.add_trace(
                trace_cls(
                    x=df.index,
                    y=df['rsi'],
                    mode='lines',
                    name='RSI',
                    line=dict(color='#a78bfa', width=2),
                    uirevision=uirevision
                ),
                row=row, col=1
            )
            fig.add_hrect(y0=70, y1=100, fillcolor="rgba(255,68,102,0.1)", line_width=0, row=row, col=1)
            fig.add_hrect(y0=0, y1=30, fillcolor="rgba(0,255,136,0.1)", line_width=0, row=row, col=1)
            fig.add_hline(y=70, line_dash="dash", line_color="rgba(255,68,102,0.6)", row=row, col=1)
            fig.add_hline(y=30, line_dash="dash", line_color="rgba(0,255,136,0.6)", row=row, col=1)
            fig.update_yaxes(
                range=[0, 100],
                title_text="RSI",
                row=row, col=1,
                tickvals=[0, 30, 50, 70, 100],
                gridcolor='rgba(128,128,128,0.2)',
                uirevision=uirevision
            )

        # --------------------------------------------------------------------
        # ПРОГНОЗ (текущий)
        # --------------------------------------------------------------------
        if forecast_data and forecast_data.get('status') == 'success':
            median = forecast_data.get('median')
            lower = forecast_data.get('lower')
            upper = forecast_data.get('upper')

            # Используем start_price и start_date, вычисленные выше
            median_x, median_y = ChartService._prepare_forecast_series(
                median, forecast_start_price, forecast_start_date, None
            )
            lower_x, lower_y = ChartService._prepare_forecast_series(
                lower, forecast_start_price, forecast_start_date, None
            )
            upper_x, upper_y = ChartService._prepare_forecast_series(
                upper, forecast_start_price, forecast_start_date, None
            )

            if median_x and median_y:
                fig.add_trace(
                    trace_cls(
                        x=median_x, y=median_y,
                        mode='lines',
                        name='📈 Прогноз (медиана)',
                        line=dict(color='#ffaa44', width=2, dash='dot'),
                        showlegend=True,
                        uirevision=uirevision
                    ),
                    row=1, col=1
                )
            if lower_x and lower_y:
                fig.add_trace(
                    trace_cls(
                        x=lower_x, y=lower_y,
                        mode='lines',
                        name='📉 Нижняя граница',
                        line=dict(color='rgba(255,170,68,0.2)'),
                        showlegend=False,
                        uirevision=uirevision
                    ),
                    row=1, col=1
                )
            if upper_x and upper_y:
                fig.add_trace(
                    trace_cls(
                        x=upper_x, y=upper_y,
                        fill='tonexty' if upper_y else None,
                        fillcolor='rgba(255,170,68,0.1)',
                        mode='lines',
                        line=dict(color='rgba(255,170,68,0.2)'),
                        name='📊 95% интервал',
                        showlegend=True,
                        uirevision=uirevision
                    ),
                    row=1, col=1
                )

            # Точка, в которой прогноз был рассчитан (визуальный якорь).
            if forecast_start_date is not None and forecast_start_price is not None:
                try:
                    fig.add_trace(
                        trace_cls(
                            x=[forecast_start_date],
                            y=[forecast_start_price],
                            mode='markers',
                            name='📍 Точка прогноза',
                            marker=dict(color='#ffaa44', size=9, symbol='diamond'),
                            showlegend=True,
                            uirevision=uirevision
                        ),
                        row=1, col=1
                    )
                except Exception:
                    pass

        # ====================================================================
        # НОВОЕ: ОТРИСОВКА ИСТОРИЧЕСКИХ ПРОГНОЗОВ (ПУНКТИР С ЗАТУХАНИЕМ)
        # Вычисление возраста по времени, а не по индексу
        # ====================================================================
        if forecast_history:
            # Получаем длительность свечи в секундах для текущего таймфрейма
            candle_seconds = ChartService._get_candle_seconds(timeframe) if timeframe else 3600
            history_limit_candles = ChartService.FORECAST_HISTORY_LIMIT

            # Сортируем историю по индексу (свежие ближе к концу)
            sorted_history = sorted(forecast_history, key=lambda x: x.get('index', 0))
            # ИСТОРИЯ ПРОГНОЗОВ: последние 100 линий (запрос пользователя).
            # Раньше было 5 — недостаточно, чтобы «отмотать» и увидеть,
            # как менялся прогноз. 100 линий остаются читаемыми за счёт
            # низкой прозрачности (см. opacity ниже).
            _MAX_HISTORY_TRACES = 100
            _unique = {}
            for _e in sorted_history:
                _ix = int(_e.get('index') or 0)
                _unique[_ix] = _e          # последняя запись для этого index
            sorted_history = [v for _, v in sorted(_unique.items())][-_MAX_HISTORY_TRACES:]

            for entry in sorted_history:
                hist_forecast = entry.get('forecast')
                if hist_forecast is None:
                    continue
                median = hist_forecast.get('median')
                if median is None:
                    continue

                # Извлекаем дату первого прогнозного значения
                first_date = None
                if isinstance(median, dict):
                    if median:
                        first_key = next(iter(median.keys()))
                        try:
                            first_date = pd.to_datetime(first_key, utc=True)
                        except:
                            continue
                elif isinstance(median, pd.Series):
                    if not median.empty:
                        first_date = median.index[0]
                else:
                    continue

                if first_date is None:
                    continue

                # Вычисляем возраст в свечах
                age_seconds = (last_date - first_date).total_seconds()
                age_in_candles = int(age_seconds / candle_seconds) if candle_seconds > 0 else 0

                # Если возраст отрицательный (прогноз в будущем) или больше лимита – пропускаем
                if age_in_candles < 0 or age_in_candles > history_limit_candles:
                    continue

                # Непрозрачность: свежий старый прогноз едва заметен (0.22),
                # старые ещё мягче (0.05). Новый прогноз рисуется отдельно
                # и остаётся ярким (#ffaa44).
                # История должна читаться: свежие прошлые прогнозы ярче,
                # совсем старые — бледнее, но не исчезают.
                # Затухание по ВОЗРАСТУ + позиции: самые свежие прошлые
                # прогнозы ярче (0.55), старые плавно гаснут (0.10).
                # 5 линий читаются как «хвост» истории.
                _pos = sorted_history.index(entry)          # 0 = самая старая
                _rank = (_pos + 1) / max(1, len(sorted_history))  # 0..1
                _age_fade = max(0.0, 1.0 - age_in_candles / max(1, history_limit_candles))
                opacity = 0.10 + 0.45 * _rank * (0.5 + 0.5 * _age_fade)
                opacity = round(min(0.65, max(0.10, opacity)), 2)

                # Подготавливаем данные для медианы
                # Используем historical=True, чтобы не фильтровать по last_date
                median_x, median_y = ChartService._prepare_forecast_series(
                    median,
                    current_price=None,  # не добавляем начальную точку
                    start_date=None,
                    last_date=None,      # не фильтруем по дате
                    historical=True      # новый флаг
                )
                if median_x and median_y:
                    fig.add_trace(
                        trace_cls(
                            x=median_x, y=median_y,
                            mode='lines',
                            name=f'Прогноз ({age_in_candles} св. назад)',
                            line=dict(
                                color=f'rgba(255,170,68,{opacity})',
                                width=1.5,
                                dash='dot'
                            ),
                            showlegend=False,  # чтобы не перегружать легенду
                            uirevision=uirevision
                        ),
                        row=1, col=1
                    )

        # --------------------------------------------------------------------
        # ПРОФЕССИОНАЛЬНЫЙ ИНДИКАТОР ТЕКУЩЕЙ ЦЕНЫ (горизонтальная линия + шкала)
        # Точка всегда на последней свече (last_date)
        # --------------------------------------------------------------------
        # Цвет закрытия: зелёный если последнее закрытие >= предыдущего, иначе красный.
        try:
            if len(df) >= 2 and float(df['close'].iloc[-1]) >= float(df['close'].iloc[-2]):
                close_line_color, close_dot_color = "rgba(0,255,136,0.85)", "#00ff88"
            else:
                close_line_color, close_dot_color = "rgba(255,68,102,0.85)", "#ff4466"
        except Exception:
            close_line_color, close_dot_color = "rgba(0,212,255,0.6)", "#00d4ff"
        # ФИКС v24.20: кружок закрытия теперь рисует dashboard на моменте
        # ФАКТИЧЕСКОГО закрытия свечи (ts + candle), чтобы не было дублей.
        # Старый кружок на времени открытия отключён.
        _ = (close_line_color, close_dot_color)

        # Прогноз выхода из флэта: ВЕКТОРНАЯ СТРЕЛКА (размер не зависит от зума).
        # ФИКС: показываем ТОЛЬКО если пробой ≤2 часов (далёкие прогнозы
        # ненадёжны; они всё равно пишутся в БД и проверяются в фоне).
        _bk_show = bool(breakout and breakout.get("ok") and breakout.get("target"))
        if _bk_show:
            try:
                import datetime as _dt
                _cc = int(breakout.get("candles_to_breakout") or 0)
                _et = int(breakout.get("expected_time") or 0)
                _dh = (_et - _dt.datetime.now(tz=_dt.timezone.utc).timestamp()) / 3600.0 if _et else 99
                # ФИКС: если время пробоя ПРОШЛО (>15 мин) — не рисуем стрелку.
                # Раньше проверки не было, и предупреждение висело вечно.
                _expired = _dh < -0.25
                # ВРЕМЯ — главный критерий: показываем только если пробой
                # в пределах 2.5 часов И ещё не наступил.
                _soon = (_dh <= 2.5)
                _bk_show = bool((not _expired) and _soon
                                and breakout.get("breakout_imminent", True))
            except Exception:
                _bk_show = True
        if _bk_show:
            try:
                bk_dir = breakout.get("direction") == "up"
                bk_color = "#34d399" if bk_dir else "#f87171"
                # Человекочитаемое время пробоя: «в ближайший час»,
                # «через ~2 часа», иначе точная дата.
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now(tz=_dt.timezone.utc)
                    exp_ts = int(breakout.get("expected_time") or 0)
                    _candles = int(breakout.get("candles_to_breakout") or 0)
                    _diff_h = (exp_ts - _now.timestamp()) / 3600.0 if exp_ts else 0
                    if _candles <= 1 or _diff_h <= 1.5:
                        exp_str = "в ближайший час"
                    else:
                        exp_str = "в ближайшие 2 часа"
                except Exception:
                    exp_str = f"~{int(breakout.get('horizon_candles') or 0)} св."
                # Стрелка из текущей цены к целевой (фиксированный пиксельный сдвиг
                # по Y, чтобы длина не зависела от масштаба; направление — знаком).
                last_y = float(price_for_indicator) if price_for_indicator else float(breakout["target"])
                # ФИКС v24.43: процент вероятности для подписи на графике.
                _bk_prob = float(breakout.get("prob_up", 0.5))
                _bk_dir_prob = _bk_prob if bk_dir else (1.0 - _bk_prob)
                _bk_pct = int(min(90, max(10, round(_bk_dir_prob * 100))))
                # Пиксельная стрелка: конец смещён на +72px вверх / -72px вниз,
                # значение показывает направление и цель пробоя.
                fig.add_annotation(
                    x=last_date,
                    y=last_y,
                    ax=last_date,
                    ayref="pixel",
                    ay=(-72 if bk_dir else 72),
                    xref="x",
                    yref="y",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.4,
                    arrowwidth=3,
                    arrowcolor=bk_color,
                    text=(f"{'▲' if bk_dir else '▼'} пробой {_bk_pct}% "
                          f"{exp_str} · к ${float(breakout['target']):,.2f}"),
                    font=dict(size=12, color=bk_color),
                    bgcolor="rgba(10,16,24,0.85)",
                    bordercolor=bk_color,
                    borderwidth=1,
                    borderpad=4,
                    opacity=0.95,
                    row=1, col=1,
                )
            except Exception:
                pass

        # --------------------------------------------------------------------
        # Применяем общие настройки (с динамическим uirevision)
        # Легенда уже настроена в _apply_default_layout
        # --------------------------------------------------------------------
        ChartService._apply_default_layout(fig, height=None, uirevision=uirevision)

        # ── СТРЕЛКИ ПОДТВЕРЖДЁННЫХ ПРОБОЕВ ───────────────────────
        # Показываем ТОЛЬКО реально случившиеся пробои (breakout_happened=1).
        # Зелёная стрелка вверх = пробой вверх, красная вниз = пробой вниз.
        # Без подписей — чтобы не засорять график.
        if confirmed_breakouts:
            try:
                up_x, up_y, dn_x, dn_y = [], [], [], []
                # последние 100 меток пробоя (запрос пользователя)
                for cb in confirmed_breakouts[:100]:
                    at = int(cb.get("at") or 0)
                    px = float(cb.get("price") or 0)
                    if at <= 0 or px <= 0:
                        continue
                    ts = pd.Timestamp(at, unit="s", tz="UTC")
                    if cb.get("direction") == "up":
                        up_x.append(ts); up_y.append(px)
                    else:
                        dn_x.append(ts); dn_y.append(px)
                if up_x:
                    fig.add_trace(trace_cls(
                        x=up_x, y=up_y, mode="markers",
                        marker=dict(symbol="triangle-up", size=15,
                                    color="#34d399",
                                    line=dict(width=1, color="#0f2a20")),
                        name="", showlegend=False, hoverinfo="skip",
                        uirevision=uirevision,
                    ))
                if dn_x:
                    fig.add_trace(trace_cls(
                        x=dn_x, y=dn_y, mode="markers",
                        marker=dict(symbol="triangle-down", size=15,
                                    color="#f87171",
                                    line=dict(width=1, color="#2a0f12")),
                        name="", showlegend=False, hoverinfo="skip",
                        uirevision=uirevision,
                    ))
            except Exception as _cbe:
                logger.debug("confirmed breakouts draw: %s", _cbe)

        # Фиксируем диапазон X, если он был установлен
        if x_range is not None:
            fig.update_xaxes(range=x_range, autorange=False)

        if symbol == "XAUUSDT":
            fig.update_layout(
                title_font_color='#ffd700',
                legend=dict(font_color='#ffd700')
            )

        return fig

    @staticmethod
    def create_news_sentiment_chart(
        articles: List[Dict],
        zoom_factor: float = 0.75,
        y_padding: float = 0.1
    ) -> go.Figure:
        """
        Строит график сентимента новостей с отступом справа.
        """
        fig = go.Figure()
        fig.update_layout(
            template='plotly_dark',
            height=400,
            dragmode='pan',
            hovermode='x unified',
            uirevision='chart'
        )

        fig.add_trace(
            go.Scatter(
                x=[], y=[],
                mode='lines',
                name='Сентимент (сглаженный, релевантные)',
                line=dict(color='#00d4ff', width=2.5),
                hovertemplate='<b>%{x|%Y-%m-%d %H:%M}</b><br>Сентимент: %{y:.3f}<extra></extra>',
                uirevision='chart'
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[], y=[],
                mode='markers',
                name='Точки',
                marker=dict(size=8, color='#ffaa44'),
                text=[],
                hovertemplate='%{text}<br>%{x|%Y-%m-%d %H:%M}<extra></extra>',
                uirevision='chart'
            )
        )

        if not articles:
            logger.info("Нет статей для построения графика сентимента")
            ChartService._apply_default_layout(fig, height=400, uirevision='chart')
            fig.update_layout(title="Нет данных для сентимента")
            return fig

        try:
            df = pd.DataFrame(articles)
            if 'published' not in df.columns:
                logger.warning("В данных новостей отсутствует колонка 'published'")
                ChartService._apply_default_layout(fig, height=400, uirevision='chart')
                fig.update_layout(title="Нет данных (отсутствует поле published)")
                return fig

            df['published_dt'] = pd.to_datetime(df['published'], errors='coerce', utc=True)
            df = df.dropna(subset=['published_dt'])
            if df.empty:
                logger.warning("Все даты новостей не удалось распарсить")
                ChartService._apply_default_layout(fig, height=400, uirevision='chart')
                fig.update_layout(title="Нет данных (ошибка парсинга дат)")
                return fig

            df = df.sort_values('published_dt')
            df['score'] = pd.to_numeric(df.get('score', 0), errors='coerce').fillna(0)
            df['relevance'] = pd.to_numeric(df.get('relevance', 0), errors='coerce').fillna(0)

            threshold = 0.3
            df_relevant = df[df['relevance'] >= threshold].copy()
            if not df_relevant.empty:
                df_relevant['score_smooth'] = df_relevant['score'].ewm(span=24).mean()
                fig.data[0].x = df_relevant['published_dt']
                fig.data[0].y = df_relevant['score_smooth']

            hover_texts = []
            marker_colors = []
            marker_sizes = []
            for _, row in df.iterrows():
                title = row.get('title', '')
                if len(title) > 60:
                    title = title[:60] + '...'
                hover_texts.append(
                    f"<b>{title}</b><br>"
                    f"Оценка: {row['score']:.3f}<br>"
                    f"Релевантность: {row['relevance']:.2f}"
                )
                rel = row['relevance']
                if rel >= 0.5:
                    marker_colors.append('#00ff88')
                    marker_sizes.append(12)
                elif rel >= threshold:
                    marker_colors.append('#ffaa44')
                    marker_sizes.append(9)
                else:
                    marker_colors.append('#666666')
                    marker_sizes.append(6)

            fig.data[1].x = df['published_dt']
            fig.data[1].y = df['score']
            fig.data[1].marker.color = marker_colors
            fig.data[1].marker.size = marker_sizes
            fig.data[1].text = hover_texts

            # --- Настройка диапазона оси X (с отступом справа) ---
            if len(df) > 4:
                start_idx = int(len(df) * (1 - zoom_factor))
                x_start = df['published_dt'].iloc[start_idx]
                x_end = df['published_dt'].iloc[-1]
                # Добавляем отступ справа: 5% от длительности диапазона
                padding = (x_end - x_start) * 0.05
                x_range = [x_start, x_end + padding]
                fig.update_xaxes(range=x_range, uirevision='chart')

            # --- Настройка оси Y (растяжение с отступами) ---
            y_min = df['score'].min()
            y_max = df['score'].max()
            y_padding_abs = (y_max - y_min) * y_padding if (y_max - y_min) > 0 else 0.2
            fig.update_yaxes(range=[y_min - y_padding_abs, y_max + y_padding_abs], uirevision='chart')

            fig.add_hline(y=0, line_dash="dash", line_color="gray", opacity=0.5)
            fig.add_hline(y=0.2, line_dash="dash", line_color="rgba(0,255,136,0.3)", opacity=0.5)
            fig.add_hline(y=-0.2, line_dash="dash", line_color="rgba(255,68,102,0.3)", opacity=0.5)

        except Exception as e:
            logger.error(f"Ошибка построения графика сентимента: {e}", exc_info=True)
            ChartService._apply_default_layout(fig, height=400, uirevision='chart')
            fig.update_layout(title="Ошибка загрузки данных сентимента")
            return fig

        ChartService._apply_default_layout(fig, height=400, uirevision='chart')
        fig.update_layout(
            title="📊 Сентимент новостей о золоте (релевантные выделены)",
            xaxis_title="Дата (UTC)",
            yaxis_title="Оценка",
            hoverlabel=dict(
                bgcolor='rgba(0,0,0,0.85)',
                font_color='white',
                font_size=13,
                bordercolor='#00d4ff',
                font_family='Inter, sans-serif'
            ),
        )
        return fig

    @staticmethod
    def create_macro_chart(
        gold_df: pd.DataFrame,
        sp500_df: pd.DataFrame,
        nasdaq_df: pd.DataFrame,
        score: Dict,
        btc_df: Optional[pd.DataFrame] = None,
        djia_df: Optional[pd.DataFrame] = None,
        vix_df: Optional[pd.DataFrame] = None
    ) -> go.Figure:
        """
        Строит макро-график с золотом, индексами и биткоином.
        """
        fig = go.Figure()
        fig.update_layout(template='plotly_dark', uirevision='macro_chart')

        trace_cls = go.Scatter

        def resample_to_hourly(df: pd.DataFrame) -> pd.DataFrame:
            if df is None or df.empty:
                return df
            if len(df) < 3:
                return df
            if pd.infer_freq(df.index) == 'D' or len(df) < 2:
                df = df.resample('1h').ffill()
            return df

        # Золото
        if gold_df is not None and not gold_df.empty:
            gold_df = gold_df[gold_df.index.notna()]
            if not gold_df.empty:
                fig.add_trace(
                    trace_cls(
                        x=gold_df.index,
                        y=gold_df['close'],
                        mode='lines',
                        name='XAUUSD',
                        line=dict(color='#ffd700', width=2.5),
                        yaxis='y',
                        uirevision='macro_chart'
                    )
                )

        # S&P 500
        if sp500_df is not None and not sp500_df.empty:
            sp500_df = sp500_df[sp500_df.index.notna()]
            if not sp500_df.empty:
                sp500_df = resample_to_hourly(sp500_df)
                if len(sp500_df) > 1:
                    base_sp = sp500_df['close'].iloc[0]
                    if base_sp > 0:
                        fig.add_trace(
                            trace_cls(
                                x=sp500_df.index,
                                y=sp500_df['close'] / base_sp * 100,
                                mode='lines',
                                name='S&P 500 (норм.)',
                                line=dict(color='#00d4ff', width=2, dash='dash'),
                                yaxis='y2',
                                uirevision='macro_chart'
                            )
                        )

        # NASDAQ
        if nasdaq_df is not None and not nasdaq_df.empty:
            nasdaq_df = nasdaq_df[nasdaq_df.index.notna()]
            if not nasdaq_df.empty:
                nasdaq_df = resample_to_hourly(nasdaq_df)
                if len(nasdaq_df) > 1:
                    base_nq = nasdaq_df['close'].iloc[0]
                    if base_nq > 0:
                        fig.add_trace(
                            trace_cls(
                                x=nasdaq_df.index,
                                y=nasdaq_df['close'] / base_nq * 100,
                                mode='lines',
                                name='NASDAQ (норм.)',
                                line=dict(color='#ff6b6b', width=2, dash='dot'),
                                yaxis='y2',
                                uirevision='macro_chart'
                            )
                        )

        # Dow Jones
        if djia_df is not None and not djia_df.empty:
            djia_df = djia_df[djia_df.index.notna()]
            if not djia_df.empty:
                djia_df = resample_to_hourly(djia_df)
                if len(djia_df) > 1:
                    base_djia = djia_df['close'].iloc[0]
                    if base_djia > 0:
                        fig.add_trace(
                            trace_cls(
                                x=djia_df.index,
                                y=djia_df['close'] / base_djia * 100,
                                mode='lines',
                                name='Dow Jones (норм.)',
                                line=dict(color='#ffa500', width=2, dash='dashdot'),
                                yaxis='y2',
                                uirevision='macro_chart'
                            )
                        )

        # VIX
        if vix_df is not None and not vix_df.empty:
            vix_df = vix_df[vix_df.index.notna()]
            if not vix_df.empty:
                vix_df = resample_to_hourly(vix_df)
                if len(vix_df) > 1:
                    base_vix = vix_df['close'].iloc[0]
                    if base_vix > 0:
                        fig.add_trace(
                            trace_cls(
                                x=vix_df.index,
                                y=vix_df['close'] / base_vix * 100,
                                mode='lines',
                                name='VIX (норм.)',
                                line=dict(color='#00cc88', width=2, dash='dot'),
                                yaxis='y2',
                                uirevision='macro_chart'
                            )
                        )

        # BTC
        if btc_df is not None and not btc_df.empty:
            btc_df = btc_df[btc_df.index.notna()]
            if not btc_df.empty:
                if len(btc_df) > 1:
                    base_btc = btc_df['close'].iloc[0]
                    if base_btc > 0:
                        fig.add_trace(
                            trace_cls(
                                x=btc_df.index,
                                y=btc_df['close'] / base_btc * 100,
                                mode='lines',
                                name='BTC (норм.)',
                                line=dict(color='#f7931a', width=2, dash='solid'),
                                yaxis='y2',
                                uirevision='macro_chart'
                            )
                        )

        # Сентимент
        sentiment = score.get('gold_sentiment')
        if sentiment is not None:
            fig.add_hline(
                y=sentiment,
                line_dash="dash",
                line_color="#00d4ff",
                opacity=0.5,
                annotation_text=f"Сентимент: {sentiment:+.2f}",
                annotation_position="bottom right"
            )

        # Настройка осей и оформления
        ChartService._apply_default_layout(fig, height=500, uirevision='macro_chart')
        fig.update_layout(
            xaxis=dict(
                title="Дата (UTC)",
                rangeslider=dict(visible=False),
                uirevision='macro_chart'
            ),
            yaxis=dict(
                title="Цена XAU (USD)",
                tickformat="$.2f",
                side="left",
                gridcolor='rgba(128,128,128,0.2)',
                uirevision='macro_chart'
            ),
            yaxis2=dict(
                title="Индексы/Активы (база 100)",
                tickformat=".0f",
                overlaying="y",
                side="right",
                position=0.85,
                gridcolor='rgba(128,128,128,0.1)',
                autorange=True,
                uirevision='macro_chart'
            ),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="left",
                x=0.02,
                bgcolor='rgba(0,0,0,0.5)'
            )
        )

        # Круг-индикатор сентимента
        if sentiment is not None:
            norm = (sentiment + 1) / 2
            if norm < 0.5:
                r = 1.0
                g = norm * 2
                b = 0.0
            else:
                r = 1.0 - (norm - 0.5) * 2
                g = 1.0
                b = 0.0
            color_rgb = f"rgb({int(r * 255)},{int(g * 255)},{int(b * 255)})"

            fig.add_shape(
                type="circle",
                xref="paper", yref="paper",
                x0=0.02, x1=0.08,
                y0=0.02, y1=0.08,
                fillcolor=color_rgb,
                line_color=color_rgb,
                opacity=0.9,
                layer="above"
            )
            fig.add_annotation(
                x=0.10, y=0.05,
                xref="paper", yref="paper",
                text=f"{sentiment:+.2f}",
                showarrow=False,
                font=dict(color="white", size=14, family="Arial Black"),
                align="left",
                bgcolor="rgba(0,0,0,0.5)",
                borderpad=4
            )

        return fig

    @staticmethod
    def create_empty_figure(message: str = "Нет данных") -> go.Figure:
        """
        Создаёт пустую фигуру с сообщением.
        """
        fig = go.Figure()
        ChartService._apply_default_layout(fig, uirevision='chart')
        fig.update_layout(
            title=message,
            uirevision='chart'
        )
        fig.add_annotation(
            x=0.5, y=0.5,
            text=message,
            showarrow=False,
            font=dict(size=16, color="#a8b3c7"),
            xref="paper", yref="paper"
        )
        return fig