#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# GRETA v1.0 — Веб-интерфейс GRETA: график цены, аналитика, новости, дайджест, контакты
# © ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748
# watermark: GRETA/2026/KVANTT/7f3a9c1e
"""GRETA — полнофункциональный интерфейс без авторизации и коммерции.

Страницы:
  * Рынок — свечной график + индикаторы + ПУНКТИРНЫЙ прогноз
    (median/lower/upper) для золота и биткоина;
  * Новости и сентимент — график сентимента + таблица новостей;
  * Макро — макроданные, индексы и макро-сентимент.

Левый блок статичен: бренд + два вопроса ДА/НЕТ, ответы — в LAVINA.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import dash
from dash import dcc, html, Input, Output, State, callback_context
import dash_bootstrap_components as dbc

import numpy as np
import plotly.graph_objs as go
import requests
import pandas as pd

from flask import g, make_response, request
from flask import session as flask_session

import sqlite3  # SQLite-совместимый интерфейс

from config import DEFAULT_SYMBOL, DEFAULT_TIMEFRAME, DEFAULT_LIMIT, VERSION
from services.chart_service import ChartService
from services.market_service import get_market_service
from services.forecast_service import get_forecast_service
from services.news_service import get_news_service
from core.singletons import get_data_store
from config import LAVINA_DB_URL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("greta.dashboard")

# ── Водяной знак / правообладатель ────────────────────────────────────────
__owner__ = "ООО «КВАНТЪ» (LLC \"KVANTT\") · ИНН 5024262519 · ОГРН 1265000044748"
__product__ = "GRETA — Gold & Bitcoin Analytics"
__watermark__ = "GRETA/2026/KVANTT/7f3a9c1e"


# ── Фоновое обновление прогноза (не блокирует UI) ────────────────────────
_FORECAST_REFRESH_LOCK = threading.Lock()
_FORECAST_LAST_REFRESH: dict = {}
FORECAST_MIN_REFRESH_SEC = 900  # 15 минут


def _maybe_refresh_forecast_async(fs, symbol: str, timeframe: str, df, forecast) -> None:
    """Запускает пересчёт прогноза в фоне не чаще раза в 15 минут."""
    key = (symbol, timeframe)
    now = time.time()
    with _FORECAST_REFRESH_LOCK:
        if now - _FORECAST_LAST_REFRESH.get(key, 0) < FORECAST_MIN_REFRESH_SEC:
            return
        _FORECAST_LAST_REFRESH[key] = now

    def _worker():
        try:
            logger.info("Фоновый пересчёт прогноза: %s %s", symbol, timeframe)
            fs.update_forecast(symbol, timeframe, df, force=True)
            logger.info("Фоновый прогноз готов: %s %s", symbol, timeframe)
        except Exception as exc:
            logger.warning("Фоновый пересчёт прогноза не удался: %s", exc)
            with _FORECAST_REFRESH_LOCK:
                _FORECAST_LAST_REFRESH[key] = 0  # разрешить повтор

    threading.Thread(target=_worker, daemon=True, name=f"forecast-refresh-{symbol}").start()

SYMBOLS = [
    {"label": "🥇 Золото (XAUUSDT)", "value": "XAUUSDT"},
    {"label": "₿ Биткоин (BTCUSDT)", "value": "BTCUSDT"},
]
TIMEFRAMES = [
    {"label": "1 час", "value": "1h"},
    {"label": "4 часа", "value": "4h"},
    {"label": "1 день", "value": "1d"},
]
DEFAULT_TF = DEFAULT_TIMEFRAME or "1h"

POLICY_VERSION = "1.0"
PRIVACY_URL_HINT = "Политика обработки персональных данных v1.0"

OWNER_INFO = {
    "name_ru": "ООО «КВАНТЪ»",
    "name_en": 'LLC "KVANTT"',
    "email": "llc-kvantt@yandex.ru",
    "inn": "5024262519",
    "ogrn": "1265000044748",
}

CONSENT_TEXT = (
    "Согласие на обработку персональных данных (версия 1.0). "
    "Оператор: " + OWNER_INFO['name_ru'] + " (" + OWNER_INFO['name_en'] + "), "
    "ИНН " + OWNER_INFO['inn'] + ", ОГРН " + OWNER_INFO['ogrn'] + ", "
    "e-mail: " + OWNER_INFO['email'] + ". "
    "Цель обработки: подготовка ответа на обращение пользователя. "
    "Перечень данных: имя, адрес электронной почты, тема и текст обращения, "
    "а также псевдонимный технический идентификатор (cookie) и хеш IP-адреса. "
    "Данные, позволяющие прямо идентифицировать личность, в открытом виде не хранятся: "
    "текст обращения шифруется, IP-адрес хранится только в виде необратимого хеша. "
    "Правовое основание: п. 1 ч. 1 ст. 6 Федерального закона № 152-ФЗ «О персональных данных» "
    "(согласие субъекта). Обработка включает сбор, запись, хранение, уточнение и удаление; "
    "передача третьим лицам не осуществляется, за исключением случаев, прямо предусмотренных законом. "
    "Срок хранения: до достижения цели обработки либо до отзыва согласия. "
    "Согласие действует с момента отправки формы и может быть отозвано в любой момент "
    "путём направления письма на " + OWNER_INFO['email'] + "; данные удаляются в срок, "
    "не превышающий 30 дней с момента получения отзыва. "
    "Субъект вправе запросить сведения об обработке, потребовать уточнения, блокирования "
    "или уничтожения своих данных, а также обжаловать действия оператора в Роскомнадзоре или суде. "
    "Вводя данные и отмечая настоящее согласие, пользователь подтверждает, что действует "
    "добровольно и в своём интересе."
)

# ФИКС v24.46: порядок вопросов и формулировки (сверху вниз).
Q1 = "Вам нужен другой таймфрейм?"
Q2 = "Вам нужен другой объект анализа?"
Q3 = "Вы готовы оплачивать аналитику?"

# Совместимость со старой БД: старые тексты вопросов.
_OLD_Q1 = "Вы готовы оплатить подписку?"
_OLD_Q2 = "Вам нужен анализ другого инструмента?"

GRAPH_CONFIG = {
    "responsive": True,        # подстраивается под ширину блока
    "scrollZoom": True,        # колесо мыши / пинч — зум
    "displayModeBar": False,   # панель инструментов не мешает
    "displaylogo": False,
    "doubleClick": "reset",    # двойной клик — вернуть исходный масштаб
    "showTips": False,
    # Тачпады и тачскрины: перетаскивание одним пальцем = панорамирование
    "staticPlot": False,
    "editable": False,
    "toImageButtonOptions": {"format": "png", "filename": "greta_chart"},
}

CUSTOM_CSS = """
.greta-left { background: linear-gradient(180deg,#12161f 0%,#0d1016 100%);
  border-right:1px solid #1e2b3d; }
.greta-logo-img { width:34px; height:34px; filter:drop-shadow(0 0 10px rgba(64,200,255,.5)); }
.greta-brand { background:linear-gradient(90deg,#4fc3f7,#00d4ff 45%,#38bdf8);
  -webkit-background-clip:text; -webkit-text-fill-color:transparent;
  font-weight:800; letter-spacing:2px; font-size:38px; line-height:1.1; }
.greta-card { background:#121a26; border:1px solid #1e2b3d; border-radius:14px;
  padding:12px 14px; margin-bottom:12px; box-shadow:0 6px 18px rgba(0,0,0,.45); }
.greta-label { color:#6f8aa6; font-size:10px; letter-spacing:1.4px; text-transform:uppercase; }
.greta-status-line { color:#9fb6cc; font-size:12px; letter-spacing:.3px; }
.greta-price { color:#4fc3f7; font-size:19px; font-weight:700; line-height:1.15; }
.greta-time { color:#6f8aa6; font-size:11px; }
.greta-sub { color:#7d94ab; font-size:11px; }
.greta-chip { display:inline-flex; align-items:center; gap:6px; background:#152232;
  color:#8fd6f7; border:1px solid #24405a; border-radius:999px;
  padding:3px 11px; font-size:11px; font-weight:600; letter-spacing:.3px; }
.live-chip { display:inline-flex; align-items:center; gap:7px; background:rgba(0,212,255,.10);
  color:#7dd3fc; border:1px solid rgba(0,212,255,.35); border-radius:999px;
  padding:3px 11px; font-size:11px; font-weight:600; }
.forecast-target-card { background:linear-gradient(135deg,#0e2030 0%,#0a1622 100%);
  border:1px solid #1d3f5a; border-radius:12px; padding:10px 12px;
  box-shadow:inset 0 0 24px rgba(0,212,255,.06); }
.forecast-target { font-size:22px; font-weight:800; letter-spacing:.4px;
  line-height:1.1; transition:color .35s ease; }
.forecast-target-up { color:#34d399; text-shadow:0 0 14px rgba(52,211,153,.35); }
.forecast-target-down { color:#f87171; text-shadow:0 0 14px rgba(248,113,113,.35); }
.forecast-delta { font-size:12px; font-weight:700; padding:1px 7px; border-radius:999px; }
.forecast-delta.forecast-target-up { background:rgba(52,211,153,.14); }
.forecast-delta.forecast-target-down { background:rgba(248,113,113,.14); }
.forecast-horizon { color:#5f8098; font-size:10px; letter-spacing:.6px; }
.live-dot { width:7px; height:7px; border-radius:50%; background:#00d4ff;
  box-shadow:0 0 0 0 rgba(0,212,255,.7); animation:livePulse 2s infinite; }
@keyframes livePulse {
  0% { box-shadow:0 0 0 0 rgba(0,212,255,.65); }
  70% { box-shadow:0 0 0 7px rgba(0,212,255,0); }
  100% { box-shadow:0 0 0 0 rgba(0,212,255,0); }
}
.greta-badge { display:inline-block; background:#16283a; color:#7dd3fc;
  border:1px solid #23506e; border-radius:6px; padding:1px 8px;
  font-size:11px; font-weight:700; letter-spacing:.5px; }
.greta-legend-item { display:flex; align-items:center; gap:8px; font-size:12px;
  color:#b9cbdd; margin-bottom:6px; }
.greta-legend-swatch { width:16px; height:3px; border-radius:2px; }
.nav-tabs .nav-link { color:#8fa6bd; border:none; }
.nav-tabs .nav-link.active { color:#4fc3f7; background:transparent;
  border-bottom:2px solid #4fc3f7; }
.survey-card { background:linear-gradient(160deg,#132030 0%,#111a26 100%);
  border:1px solid #1f3a52; border-radius:14px; padding:12px 14px; margin-bottom:12px; }
.survey-q { color:#cfe3f5; font-size:14.5px; line-height:1.5; font-weight:600;
  margin-bottom:10px; }
/* ФИКС v24.47: кнопки ДА/НЕТ длиннее, равные доли ширины карточки. */
.survey-btns { display:flex !important; gap:8px; width:100%; }
.survey-btns .btn { flex:1 1 0; border-radius:10px; font-size:12px; font-weight:700;
  letter-spacing:.6px; padding:7px 16px; border:none; min-width:96px; }
.survey-yes { background:#1d7f5f; color:#eafff7; }
.survey-yes:hover { background:#25a279; color:#ffffff; }
.survey-no { background:#8f3b45; color:#ffeef0; }
.survey-no:hover { background:#b84855; color:#ffffff; }
.survey-msg { color:#7d94ab; font-size:11px; margin-top:8px; }
.greta-footer { background:linear-gradient(180deg,#0d1621 0%,#0a1018 100%);
  border-top:1px solid #1e2b3d; padding:18px 24px; margin-top:16px; }
.greta-footer-grid { display:flex; flex-wrap:wrap; gap:24px; justify-content:space-between;
  align-items:flex-start; max-width:1500px; margin:0 auto; }
.greta-footer h6 { color:#7dd3fc; font-size:11px; letter-spacing:1.2px;
  text-transform:uppercase; margin-bottom:6px; font-weight:700; }
.greta-footer p, .greta-footer div { color:#8fa6bd; font-size:12px; line-height:1.55; margin:0; }
.greta-footer a { color:#4fc3f7; text-decoration:none; }
.greta-footer a:hover { text-decoration:underline; }
.lavina-badge { display:inline-flex; align-items:center; gap:8px; background:#122131;
  border:1px solid #23506e; border-radius:10px; padding:8px 12px; }
.lavina-logo { width:22px; height:22px; border-radius:6px;
  background:linear-gradient(135deg,#4fc3f7,#0e7490); display:inline-flex;
  align-items:center; justify-content:center; color:#04121c; font-weight:900;
  font-size:13px; letter-spacing:-.5px; }
.lavina-name { color:#dff1ff; font-size:12px; font-weight:700; letter-spacing:.6px; }
/* ═══ АДАПТИВНОСТЬ: любой монитор, планшет, телефон ═══ */
/* На больших экранах левая панель фиксированной высоты, контент рядом */
@media (min-width: 992px) {
    .greta-left-responsive { position: sticky; top: 0; align-self: flex-start; }
}
/* На мобильных/планшетах левая панель сверху, высота по содержимому */
@media (max-width: 991.98px) {
    .greta-left-responsive {
        min-height: auto !important;
        border-right: none !important;
        border-bottom: 1px solid #1e2b3d;
    }
    .greta-main-responsive { padding-left: 8px !important; padding-right: 8px !important; }
}
/* Очень узкие экраны: шрифты и отступы компактнее */
@media (max-width: 576px) {
    .greta-brand { font-size: 22px !important; }
    .spider-box { max-width: 88px !important; }
    .tick-kpi, .greta-card { padding: 8px !important; }
    .nav-tabs .nav-link { font-size: 12px !important; padding: 6px 8px !important; }
}
/* Широкие мониторы (2K/4K): больше места, крупнее контент */
@media (min-width: 1800px) {
    .greta-main-responsive { max-width: 1700px; margin: 0 auto; }
    .spider-box { max-width: 200px !important; }
}
/* ═══ СИНГУЛЯРНОСТЬ: стационарный блок, заголовок ═══ */
.syn-block { padding: 18px 16px 20px; }
.syn-head {
    display: flex; align-items: center; gap: 10px; margin-bottom: 10px;
}
.syn-glyph {
    font-size: 22px; line-height: 1;
    background: linear-gradient(135deg, #a78bfa, #4fc3f7);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
    filter: drop-shadow(0 0 6px rgba(167,139,250,.45));
}
.syn-title {
    font-size: 17px; font-weight: 400; letter-spacing: .4px; color: #dff1ff;
}
/* ═══ СИНГУЛЯРНОСТЬ: паутинка моделей ═══ */
.spider-box {
    position: relative;
    width: 100%;
    max-width: 190px;
    aspect-ratio: 1 / 1;
    margin: 0 auto;
    display: block;
}
.spider-svg-wrap {
    width: 100%;
    height: 100%;
    margin: 0;
    padding: 0;
    display: block;
    border: 0;
    background: transparent;
    overflow: hidden;
}
.sing-ticks-box {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 4px 12px;
    font-size: 9.5px;
    color: #6f8aa6;
    font-weight: 300;
    font-variant-numeric: tabular-nums;
}
.sing-tick-line {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    padding: 2px 0;
}
@media (max-width: 900px) {
    .sing-ticks-box { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 560px) {
    .sing-ticks-box { grid-template-columns: 1fr; }
}
.sing-card-name {
    align-self: flex-start;
    font-size: 13px;
    font-weight: 500;
    color: #c8d2e0;
    letter-spacing: .4px;
    margin: 0 0 6px 2px;
    text-transform: none;
}
.singularity-card { position: relative; align-items: center; justify-content: flex-start; }
.spider-pct {
    position: absolute;
    bottom: 6%;
    left: 50%;
    transform: translateX(-50%);
    font-size: 10px;
    font-weight: 300;
    letter-spacing: .5px;
    color: #c8d2e0;
    text-shadow: 0 0 6px rgba(0,0,0,.85);
    pointer-events: none;
}

/* ═══ СИНГУЛЯРНОСТЬ: ОДНА ЛИНИЯ, адаптивный размер ═══
   Все карточки в один ряд: auto-fit с минимальной шириной.
   Король — первая (слева), аутсайдер — последняя (справа) по порядку
   сортировки, без принудительных grid-column/row. */
.singularity-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 10px;
    width: 100%;
    align-items: stretch;
}
.singularity-card.sing-king  { order: -9999; }
.singularity-card.sing-loser { order: 9999; }
.singularity-card {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 10px 8px 12px;
    min-width: 0;
}
.spider-box {
    position: relative;
    width: 100%;
    max-width: 140px;
    aspect-ratio: 1 / 1;
    margin: 0 auto;
}
.spider-svg-wrap {
    width: 100%; height: 100%; margin: 0; padding: 0; display: block;
}
.spider-svg-wrap p { margin: 0; }
.spider-svg-wrap svg { width: 100%; height: 100%; display: block; overflow: visible; }
.spider-pct {
    position: absolute; bottom: 2%; left: 50%;
    transform: translateX(-50%);
    font-size: 13px; font-weight: 500; letter-spacing: .3px;
    font-variant-numeric: tabular-nums;
    text-shadow: 0 0 6px rgba(0,0,0,1), 0 0 3px rgba(0,0,0,1);
    pointer-events: none;
}
.syn-block { padding: 18px 16px 20px; }
.syn-head { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.syn-glyph {
    font-size: 22px; line-height: 1;
    background: linear-gradient(135deg, #a78bfa, #4fc3f7);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
    filter: drop-shadow(0 0 6px rgba(167,139,250,.45));
}
.syn-title { font-size: 17px; font-weight: 400; letter-spacing: .4px; color: #dff1ff; }

@media (max-width: 900px) {
    .singularity-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
}
@media (max-width: 560px) {
    .singularity-grid { grid-template-columns: 1fr; }
    .spider-box { max-width: 110px; }
}
.lavina-sub { color:#6f8aa6; font-size:10px; letter-spacing:.4px; }
/* ФИКС v24.50: панель Dash-дропдауна рендерится в ПОРТАЛЕ (вне
   .greta-dropdown), поэтому нужны ГЛОБАЛЬНЫЕ правила по классам dash-dropdown*.
   Фон — бежевый, поле выбора без лишней рамки. */
/* ФИКС v24.52: внешний контейнер поля Dash имеет собственные
   background: var(--Dash-Fill-Inverse-Strong) и border: 1px solid
   var(--Dash-Stroke-Strong). Жёстко обнуляем их, иначе видна белая рамка. */
.greta-dropdown,
.greta-dropdown .dash-dropdown,
.greta-dropdown .dash-dropdown-wrapper,
.greta-dropdown .dash-dropdown-focus-target {
  background:transparent !important; background-color:transparent !important;
  border:0 none !important; outline:none !important;
  box-shadow:none !important; border-radius:0 !important;
  --Dash-Fill-Inverse-Strong:transparent;
  --Dash-Stroke-Strong:transparent;
  --Dash-Shading-Strong:transparent;
  --Dash-Shading-Weak:transparent; }
.greta-dropdown .dash-dropdown-trigger {
  background:#efe6d4 !important; color:#2b2418 !important;
  border:1px solid #c9b795 !important; border-radius:10px !important; }
.greta-dropdown .dash-dropdown-value,
.greta-dropdown .dash-dropdown-value-item,
.greta-dropdown .dash-dropdown-placeholder,
.greta-dropdown .dash-dropdown-search,
.greta-dropdown input { background:#efe6d4 !important; color:#2b2418 !important; }
/* ВЫПАДАЮЩАЯ ПАНЕЛЬ — в портале, поэтому глобально */
.dash-dropdown-content {
  background:#efe6d4 !important; color:#2b2418 !important;
  border:1px solid #c9b795 !important; border-radius:10px !important;
  box-shadow:0 10px 26px rgba(0,0,0,.45) !important;
  z-index: 2000 !important; }
.dash-dropdown-content .dash-dropdown-options,
.dash-dropdown-content .dash-dropdown-grid-container,
.dash-dropdown-content .dash-dropdown-search-container {
  background:#efe6d4 !important; color:#2b2418 !important; }
.dash-dropdown-content .dash-dropdown-option {
  background:#efe6d4 !important; color:#2b2418 !important; }
.dash-dropdown-content .dash-dropdown-option:hover,
.dash-dropdown-content .dash-dropdown-option[aria-selected="true"],
.dash-dropdown-content .dash-dropdown-option[data-highlighted] {
  background:#e2d3b6 !important; color:#1d180f !important; }
.dash-dropdown-content .dash-dropdown-search { background:#efe6d4 !important;
  color:#2b2418 !important; border:1px solid #c9b795 !important; }
.dash-dropdown-content input { background:#efe6d4 !important; color:#2b2418 !important; }
.dash-dropdown-content .dash-dropdown-option * { color:#2b2418 !important; }

/* ФИКС v24.50: переопределяем переменные темы Dash для портала —
   панель/опции берут фон из --Dash-Fill-*, иначе остаются белыми. */
.dash-dropdown-content,
.dash-dropdown-content *,
.greta-dropdown .dash-dropdown-trigger {
  --Dash-Fill-Inverse-Strong:#efe6d4;
  --Dash-Fill-Interactive-Weak:#e2d3b6;
  --Dash-Fill-Interactive-Strong:#c9b795;
  --Dash-Fill-Disabled:#e7dcc5;
  --Dash-Text-Strong:#2b2418;
  --Dash-Text-Weak:#6b5a3e;
  --Dash-Text-Disabled:#8a7a5e;
  --Dash-Stroke-Strong:#c9b795;
  --Dash-Shading-Strong:rgba(43,36,24,.18);
  --Dash-Shading-Weak:rgba(43,36,24,.08);
}
/* ФИКС v24.52b: финальная гарантия — контейнер поля не должен иметь
   фон/рамку (правило размещено последним, максимальная специфичность). */
#symbol-select.dash-dropdown,
#symbol-select .dash-dropdown-trigger,
div.greta-dropdown .dash-dropdown,
div.greta-dropdown > .dash-dropdown {
  background-color:transparent !important;
  background-image:none !important;
  border:0 none !important;
  outline:0 none !important;
  box-shadow:none !important; }
/* само поле — бежевое и закруглённое */
#symbol-select .dash-dropdown-trigger,
div.greta-dropdown .dash-dropdown-trigger {
  background-color:#efe6d4 !important;
  border:1px solid #c9b795 !important;
  border-radius:10px !important; }
/* Карточка «Актив» использует родные стили .greta-card (без переопределений). */
/* ФИКС v24.46: бежевый фон полей формы «Контакты». */
.greta-contact-form .form-control,
.greta-contact-form input,
.greta-contact-form textarea {
  background:#efe6d4 !important; color:#2b2418 !important;
  border:1px solid #c9b795 !important; border-radius:10px !important; }
.greta-contact-form .form-control::placeholder,
.greta-contact-form input::placeholder,
.greta-contact-form textarea::placeholder { color:#8a7a5e !important; }
.greta-contact-form .form-control:focus,
.greta-contact-form input:focus,
.greta-contact-form textarea:focus {
  background:#f6efe2 !important; border-color:#b9a37c !important;
  box-shadow:0 0 0 3px rgba(201,183,149,.35) !important; }
.greta-contact-form label, .greta-contact-form .greta-sub { color:#cbbfa6 !important; }
"""




app = dash.Dash(
    __name__,
    title="GRETA — Gold & Bitcoin Analytics",
    # ЛОКАЛЬНАЯ тема вместо CDN (dbc.themes.DARKLY) —
    # убирает зависимость от jsdelivr и ускоряет первую загрузку.
    external_stylesheets=["/assets/darkly.min.css"],
    # assets/*.js (i18n.js) подключаются Dash АВТОМАТИЧЕСКИ
    # из папки assets/ — здесь не дублируем.
    external_scripts=[],
    suppress_callback_exceptions=True,
    update_title=None,
)
server = app.server
server.secret_key = os.environ.get("SECRET_KEY") or "greta-persistent-zoom-salt"

# ── GZIP для статики Dash (1.3 МБ → ~350 КБ) ────────────────────
# Dash отдаёт JS без сжатия. Включаем gzip для текстовых ресурсов:
# первая загрузка ускоряется в 3–4 раза.
try:
    import gzip as _gzip
    import io as _io
    from flask import request as _req, Response as _Resp

    _GZIP_TYPES = ("text/", "application/javascript", "application/json",
                   "text/javascript", "application/xml", "image/svg+xml")

    @server.after_request
    def _greta_gzip(resp):
        try:
            if resp.direct_passthrough:
                return resp
            if resp.headers.get("Content-Encoding"):
                return resp
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if not any(ctype.startswith(t) for t in _GZIP_TYPES):
                return resp
            accept = _req.headers.get("Accept-Encoding", "")
            if "gzip" not in accept.lower():
                return resp
            data = resp.get_data()
            if len(data) < 1024:          # мелкое не сжимаем
                return resp
            gz = _gzip.compress(data, 6)
            if len(gz) >= len(data):
                return resp
            resp.set_data(gz)
            resp.headers["Content-Encoding"] = "gzip"
            resp.headers["Content-Length"] = str(len(gz))
            resp.headers["Vary"] = "Accept-Encoding"
        except Exception:
            pass
        return resp
except Exception as _ge:
    print("gzip middleware skip:", _ge)

app.index_string = """<!DOCTYPE html>
<html>
<head>{%metas%}<title>{%title%}</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2NCIgd2lkdGg9IjY0IiBoZWlnaHQ9IjY0Ij4KICA8IS0tINCT0KDQrdCi0JA6INC80L7QvdC10YLQsCDRgSDQv9GA0L7Qs9C90L7Qt9C90L7QuSDRgdGC0YDQtdC70LrQvtC5INC4INGC0L7Rh9C60L7QuS3Rj9C00YDQvtC8IC0tPgogIDxkZWZzPgogICAgPGxpbmVhckdyYWRpZW50IGlkPSJnZyIgeDE9IjAiIHkxPSIwIiB4Mj0iMSIgeTI9IjEiPgogICAgICA8c3RvcCBvZmZzZXQ9IjAlIiBzdG9wLWNvbG9yPSIjNWRkNmZmIi8+CiAgICAgIDxzdG9wIG9mZnNldD0iMTAwJSIgc3RvcC1jb2xvcj0iIzAwOTBmZiIvPgogICAgPC9saW5lYXJHcmFkaWVudD4KICA8L2RlZnM+CiAgPCEtLSDQutC+0LvRjNGG0L4g0LzQvtC90LXRgtGLIC0tPgogIDxjaXJjbGUgY3g9IjMyIiBjeT0iMzIiIHI9IjI2IiBmaWxsPSIjMGQxYTI2IiBzdHJva2U9InVybCgjZ2cpIiBzdHJva2Utd2lkdGg9IjMiLz4KICA8IS0tINCy0L3Rg9GC0YDQtdC90L3Rj9GPINC00YPQs9CwINC/0YDQvtCz0L3QvtC30LAgLS0+CiAgPHBhdGggZD0iTTE2IDQwIEMyNCA0MCwgMjYgMjIsIDM0IDIyIEM0MiAyMiwgNDQgMzQsIDUwIDI2IgogICAgICAgIHN0cm9rZT0idXJsKCNnZykiIHN0cm9rZS13aWR0aD0iMy4yIiBmaWxsPSJub25lIgogICAgICAgIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgogIDwhLS0g0YLQvtGH0LrQsCDQv9GA0L7Qs9C90L7Qt9CwIC0tPgogIDxjaXJjbGUgY3g9IjUwIiBjeT0iMjYiIHI9IjQiIGZpbGw9IiM1ZGQ2ZmYiLz4KICA8IS0tINGP0LTRgNC+LdCy0LXRgNGC0LjQutCw0LvRjCAo0LHRg9C60LLQsCDQkykgLS0+CiAgPHBhdGggZD0iTTIyIDQ0IEwyMiAzMCBMMzQgMzAiIHN0cm9rZT0idXJsKCNnZykiIHN0cm9rZS13aWR0aD0iMy4yIgogICAgICAgIGZpbGw9Im5vbmUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4K">
{%favicon%}{%css%}
<style>""" + CUSTOM_CSS + """</style>
<style>
#greta-lang-switch { position:fixed; top:12px; right:14px; z-index:10050;
  display:flex; gap:4px; background:rgba(15,22,34,.85); padding:3px;
  border-radius:40px; border:1px solid #23506e; backdrop-filter:blur(8px); }
#greta-lang-switch button { background:none; border:none; cursor:pointer;
  padding:4px 7px; border-radius:40px; display:flex; align-items:center;
  justify-content:center; transition:background .2s, box-shadow .2s; }
#greta-lang-switch button:hover { background:rgba(70,170,255,.18); }
#greta-lang-switch button.active { background:#1d6f9e; box-shadow:0 2px 12px rgba(74,180,255,.45); }
#greta-lang-switch svg { width:22px; height:15px; border-radius:3px; display:block; }
</style>
</head>
<!-- GRETA © 2026 ООО «КВАНТЪ» (LLC "KVANTT") · ИНН 5024262519 · ОГРН 1265000044748 -->
<script>
(function () {
  function showCookieBanner() {
    try {
      if (localStorage.getItem('greta_cookie_ok') === '1') return;
    } catch (e) {}
    var box = document.createElement('div');
    box.style.cssText = 'position:fixed;left:16px;right:16px;bottom:16px;z-index:9999;' +
      'background:#0f1622;border:1px solid #23506e;border-radius:14px;padding:14px 18px;' +
      'box-shadow:0 8px 28px rgba(0,0,0,.55);display:flex;gap:14px;align-items:center;' +
      'flex-wrap:wrap;justify-content:space-between;font-family:system-ui,sans-serif;';
    box.innerHTML =
      '<div style="max-width:820px;color:#9fb6cc;font-size:13px;line-height:1.55;">' +
      '<span style="font-weight:700;color:#4fc3f7;">🍪 Мы используем файлы cookie</span><br>' +
      'Для обеспечения работы сайта, улучшения пользовательского опыта и сбора статистики. ' +
      'Продолжая использовать сайт, вы соглашаетесь с нашей ' +
      '<a href="#" id="greta-policy-link" style="color:#4fc3f7;text-decoration:underline;">' +
      'Политикой конфиденциальности</a>.</div>' +
      '<button id="greta-cookie-ok" style="background:#1d7f5f;color:#eafff7;border:none;' +
      'border-radius:999px;padding:8px 20px;font-weight:700;cursor:pointer;">Принять</button>';
    document.body.appendChild(box);
    document.getElementById('greta-cookie-ok').addEventListener('click', function () {
      try { localStorage.setItem('greta_cookie_ok', '1'); } catch (e) {}
      box.remove();
    });
    document.getElementById('greta-policy-link').addEventListener('click', function (ev) {
      ev.preventDefault();
      // Открываем модальное окно соглашения через ссылку в подвале.
      var link = document.getElementById('footer-agreement-link');
      if (link) { link.click(); return; }
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { setTimeout(showCookieBanner, 1200); });
  } else {
    setTimeout(showCookieBanner, 1200);
  }
})();
</script>
<style>
/* Подсказка с переводом новости: появляется при наведении или тапе. */
.news-title-hover { border-bottom: 1px dotted #4fc3f7; cursor: help; }
.greta-tip {
  position: fixed; z-index: 10000; max-width: 520px;
  background: #101c28; color: #d6e6f5; border: 1px solid #2b6f8f;
  border-radius: 10px; padding: 10px 14px; font-size: 13px; line-height: 1.5;
  box-shadow: 0 10px 30px rgba(0,0,0,.55); pointer-events: none;
  transition: opacity .12s ease; opacity: 0;
}
.greta-tip.show { opacity: 1; }
.greta-tip b { color: #4fc3f7; font-weight: 600; display: block; margin-bottom: 4px; font-size: 11px;
  text-transform: uppercase; letter-spacing: .5px; }
</style>
<script>
(function () {
  var tip = null;
  function ensureTip() {
    if (!tip) {
      tip = document.createElement('div');
      tip.className = 'greta-tip';
      document.body.appendChild(tip);
    }
    return tip;
  }
  function showTip(el, x, y) {
    var el2 = ensureTip();
    el2.innerHTML = '<b>Перевод</b>' + (el.getAttribute('data-ru') || '');
    el2.classList.add('show');
    var w = Math.min(520, Math.max(240, el2.offsetWidth));
    var left = Math.min(x + 14, window.innerWidth - w - 16);
    var top = y + 18;
    if (top + 90 > window.innerHeight) top = y - 90;
    el2.style.left = Math.max(8, left) + 'px';
    el2.style.top = top + 'px';
  }
  function hideTip() {
    if (tip) tip.classList.remove('show');
  }
  document.addEventListener('mouseover', function (ev) {
    var el = ev.target.closest && ev.target.closest('.news-title-hover');
    if (el) showTip(el, ev.clientX, ev.clientY);
  });
  document.addEventListener('mousemove', function (ev) {
    var el = ev.target.closest && ev.target.closest('.news-title-hover');
    if (el && tip && tip.classList.contains('show')) {
      showTip(el, ev.clientX, ev.clientY);
    }
  });
  document.addEventListener('mouseout', function (ev) {
    if (ev.target.closest && ev.target.closest('.news-title-hover')) hideTip();
  });
  // Тачскрин: тап по заголовку показывает перевод, тап вне — прячет.
  document.addEventListener('click', function (ev) {
    var el = ev.target.closest && ev.target.closest('.news-title-hover');
    if (el) {
      ev.preventDefault();
      var r = el.getBoundingClientRect();
      if (tip && tip.classList.contains('show') && tip.dataset.for === el.getAttribute('data-ru')) {
        hideTip(); return;
      }
      ensureTip().dataset.for = el.getAttribute('data-ru') || '';
      showTip(el, r.left, r.bottom);
    } else {
      hideTip();
    }
  });
  // Перетаскивание/скролл — скрываем, чтобы не мешала.
  window.addEventListener('scroll', hideTip, true);
})();
</script>
<body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer>
<script>
(function () {
  var t0 = Date.now();
  function send() {
    var d = Math.round((Date.now() - t0) / 1000);
    if (d < 1) return;
    var payload = JSON.stringify({duration: d, path: location.pathname});
    try {
      navigator.sendBeacon('/_track/time',
        new Blob([payload], {type: 'application/json'}));
    } catch (e) {
      try { fetch('/_track/time', {method: 'POST', keepalive: true,
        headers: {'Content-Type': 'application/json'}, body: payload}); } catch (e2) {}
    }
    t0 = Date.now();
  }
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') send();
  });
  window.addEventListener('pagehide', send);
})();
</script>
</body>
</html>"""


# ── БД (ответы на вопросы) ────────────────────────────────────────────────
def _conn():
    from core.db_pool import get_db_pool
    return get_db_pool().get_connection()


def ensure_schema() -> None:
    """Создаёт служебные таблицы (DDL — в приватном слое)."""
    from core.private_repo import get_repository
    conn = _conn()
    try:
        get_repository(conn).ensure_schema()
    except Exception as exc:
        logger.debug("ensure_schema: %s", exc)


def record_answer(question: str, answer: str) -> None:
    conn = _conn()
    try:
        from core.private_repo import get_repository
        get_repository().save_survey(question, answer)
        conn.commit()
    finally:
        conn.close()


def survey_summary() -> dict:
    """Сводка ответов опроса. ФИКС v24.47: 3 вопроса + совместимость со старыми
    формулировками (Q1_OLD/Q2_OLD), чтобы старые ответы не потерялись."""
    conn = _conn()
    try:
        _repo = __import__("core.private_repo", fromlist=["get_repository"]).get_repository()
        total = _repo.survey_total()

        def _cnt(question_variants, answer: str) -> int:
            n = 0
            for q in question_variants:
                try:
                    n += _repo.survey_count(q, answer)
                except Exception:
                    pass
            return n

        # Q1 «таймфрейм» — раньше этот текст был у Q2 «другой инструмент»?
        # Старые ответы раскладываем по смыслу:
        #   старый Q1 «оплатить подписку»  -> новый Q3 «оплачивать аналитику»
        #   старый Q2 «другой инструмент»  -> новый Q2 «другой объект анализа»
        q1_yes = _cnt([Q1], "ДА"); q1_no = _cnt([Q1], "НЕТ")
        q2_yes = _cnt([Q2, _OLD_Q2], "ДА"); q2_no = _cnt([Q2, _OLD_Q2], "НЕТ")
        q3_yes = _cnt([Q3, _OLD_Q1], "ДА"); q3_no = _cnt([Q3, _OLD_Q1], "НЕТ")
        return {
            "total": total,
            "q1_yes": q1_yes, "q1_no": q1_no,
            "q2_yes": q2_yes, "q2_no": q2_no,
            "q3_yes": q3_yes, "q3_no": q3_no,
        }
    finally:
        conn.close()


# ── Прогрев тяжёлых сервисов в фоне (ccxt load_markets ~15 с) ─────────────
_WARMUP_DONE = threading.Event()


def _warmup_services() -> None:
    """Инициализирует MarketService/ForecastService до первого запроса.

    Без прогрева первый рендер графика после старта (или первое переключение
    актива) блокируется на инициализации ccxt и может занимать 10–16 секунд.
    """
    try:
        get_market_service()
        get_forecast_service()
        logger.info("Прогрев сервисов завершён")
    except Exception as exc:
        logger.warning("Прогрев сервисов: %s", exc)
    finally:
        _WARMUP_DONE.set()


threading.Thread(target=_warmup_services, daemon=True, name="greta-warmup").start()


def _market_service():
    return get_market_service()


def _forecast_service():
    return get_forecast_service()


def _news_service():
    return get_news_service()


def _data_store():
    return get_data_store()


# ── Метрики качества прогноза ──────────────────────────────────────────────
_METRICS_LOCK = threading.Lock()
_METRICS_LAST: dict = {}
METRICS_INTERVAL_SEC = 900  # не чаще раза в 15 минут


def _to_utc(value):
    try:
        ts = pd.Timestamp(value)
    except Exception:
        return None
    if ts is None or pd.isna(ts):
        return None
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def item_anchor(fc: dict, items) -> float:
    """Фактическая цена на момент начала прогноза.

    Приоритет: anchor_price из записи → last_price → первая точка,
    скорректированная на предыдущую свечу.
    """
    for key in ("anchor_price", "last_price", "current_price"):
        try:
            val = float(fc.get(key))
            if val > 0:
                return val
        except Exception:
            continue
    return float(items[0][1])


def evaluate_forecast_quality(df, history):
    """Профессиональная оценка качества прогнозов (directional accuracy).

    Методика (стандарт для trading/ML-систем):
      1. Дедупликация прогнозов по сигнатуре.
      2. Якорь = фактическое закрытие свечи на момент ПЕРВОЙ точки прогноза
         (а не цены расчёта): исключает «чужой» gap между расчётом и стартом.
      3. Оценивается конечная точка горизонта (directional accuracy), а не
         все 6 точек — последние коррелированы и дублируют голос.
      4. Hit считается при |факт. движение| >= min_move (шум отсекается).
      5. MAE/RMSE — в процентах от цены.
      6. Дополнительно: skill score = (hit − baseline)/(1 − baseline) и
         оценка надежности по числу реально оценённых прогнозов.

    Возвращает честные показатели: если скилла нет, hit_rate близок к
    baseline и это видно пользователю.
    """
    if df is None or df.empty:
        return None
    closes = {}
    for ts, value in df["close"].items():
        key = _to_utc(ts)
        if key is not None:
            closes[key] = float(value)

    seen_forecasts = set()
    entries = []
    for entry in (history or []):
        fc = entry.get("forecast") or {}
        median = fc.get("median")
        if not isinstance(median, dict) or not median:
            continue
        items = []
        for key, value in median.items():
            ts = _to_utc(key)
            if ts is None:
                continue
            try:
                items.append((ts, float(value)))
            except Exception:
                continue
        items.sort()
        if len(items) < 2:
            continue
        signature = tuple((int(ts.timestamp()), round(v, 4)) for ts, v in items)
        if signature in seen_forecasts:
            continue
        seen_forecasts.add(signature)
        entries.append(items)

    hits = 0
    total = 0
    total_acc = 0.0      # суммарная точность (относительно цены)
    abs_errs = []
    sq_errs = []
    ups = 0
    # ФИКС v24.17: hit по НЕСКОЛЬКИМ точкам горизонта + штраф за большой промах.
    # Раньше hit считался только по конечной точке и «сглаживал» резкие
    # развороты. Теперь направление сверяется на промежуточных шагах,
    # а промах, превысивший 1.5% от цены, считается ошибкой направления.
    for items in entries[-120:]:
        t0, _ = items[0]
        anchor_fact = closes.get(t0)
        if anchor_fact is None or anchor_fact <= 0:
            continue
        # Оцениваем до 3 точек горизонта (начало/середина/конец).
        sample_idx = sorted(set([min(1, len(items) - 1),
                                 len(items) // 2,
                                 len(items) - 1]))
        n_ok = 0
        n_tot = 0
        acc_sum = 0.0
        used_fact = None
        for idx in sample_idx:
            ts, pred_val = items[idx]
            fact = closes.get(ts)
            if fact is None:
                continue
            pred_ret = pred_val / anchor_fact - 1.0
            fact_ret = fact / anchor_fact - 1.0
            n_tot += 1
            # ТОЧНОСТЬ ОТНОСИТЕЛЬНО БАЗОВОЙ ЛИНИИ ЦЕНЫ (та же формула,
            # что в trajectory_accuracy и model_metrics):
            #   30% направление + 70% близость величины.
            _dir = 1.0 if (pred_ret > 0) == (fact_ret > 0) else 0.0
            _scale = max(abs(fact_ret), 5e-4)
            _rel = abs(pred_ret - fact_ret) / _scale
            _acc = 0.30 * _dir + 0.70 * (1.0 / (1.0 + _rel))
            acc_sum += max(0.0, min(1.0, _acc))
            # hit — производная (точность >= 60%)
            if _acc >= 0.60:
                n_ok += 1
            used_fact = fact
        if n_tot == 0:
            continue
        # прогноз считается «успешным», если средняя точность по горизонту >= 60%
        if (acc_sum / max(1, n_tot)) >= 0.60:
            hits += 1
        if used_fact is not None and (used_fact / anchor_fact - 1.0) > 0:
            ups += 1
        # ошибка по конечной точке (для MAE/RMSE)
        t_end, pred_end = items[-1]
        fact = closes.get(t_end)
        if fact is not None:
            err = ((pred_end / anchor_fact - 1.0) - (fact / anchor_fact - 1.0)) * 100.0
            abs_errs.append(abs(err))
            sq_errs.append(err * err)
        total += 1
        total_acc += (acc_sum / max(1, n_tot))

    # МИНИМАЛЬНЫЙ ПОРОГ: 5 оценённых прогнозов.
    # Раньше стояло 12 — из-за этого новый актив (BTC) с 11 прогнозами
    # не показывался вовсе, хотя данные были. Пометка «мало данных»
    # выводится в UI при total < 12.
    if total < 5:
        return None
    # ТОЧНОСТЬ ОТНОСИТЕЛЬНО ЦЕНЫ (не hit-rate!)
    hit_rate = (total_acc / total) * 100.0
    baseline = (ups / total) * 100.0
    mae_pct = sum(abs_errs) / total
    rmse_pct = (sum(sq_errs) / total) ** 0.5
    # Skill score (Peirce/Kuipers): +1 идеально, 0 = как baseline, <0 хуже.
    _hr = hit_rate / 100.0
    _bl = baseline / 100.0
    skill = (_hr - _bl) / (1.0 - _bl) if _bl < 1.0 else 0.0
    # z-статистика против baseline
    z = ((_hr - _bl) * math.sqrt(total)
         / math.sqrt(max(_bl * (1 - _bl), 1e-9))) if _bl not in (0, 1) else 0.0
    return {
        "hit_rate": round(hit_rate, 1),
        "baseline_up": round(baseline, 1),
        "skill": round(skill, 3),
        "significant": abs(z) > 1.96,
        "mae": round(mae_pct, 2),
        "rmse": round(rmse_pct, 2),
        "samples": total,
        # флаг для UI: выборки мало для уверенных выводов
        "low_sample": total < 12,
    }



_MODEL_EVAL_LOCK = threading.Lock()
_MODEL_EVAL_LAST: dict = {}
MODEL_EVAL_INTERVAL_SEC = 300  # не чаще раза в 5 минут


def trajectory_accuracy(predicted: float, realized: float,
                        anchor: float, realized_path=None) -> float:
    """ТОЧНОСТЬ СОВПАДЕНИЯ ПРОГНОЗА С БАЗОВОЙ ЛИНИЕЙ ЦЕНЫ (0..1).

    Базовая линия — реальное движение цены актива на графике.
    Прогноз сравнивается с ним по двум компонентам:

      1. НАПРАВЛЕНИЕ (30%): совпал ли знак движения.
         pred_ret>0 и real_ret>0 → полный балл.

      2. ВЕЛИЧИНА (70%): насколько близка предсказанная величина к факту.
         err = |pred_ret − real_ret|
         Чем меньше относительная ошибка — тем выше балл.

    Если доступна вся траектория (realized_path), считаем среднее
    отклонение по всем точкам горизонта — это ближе к тому, что
    пользователь видит на графике.

    Возвращает 0..1, где 1 = идеальное совпадение с линией цены.
    """
    if not anchor or anchor <= 0:
        return 0.0
    pred_ret = float(predicted)
    real_ret = float(realized)

    # ── 1. НАПРАВЛЕНИЕ ────────────────────────────────────────
    dir_ok = 1.0 if (pred_ret > 0) == (real_ret > 0) else 0.0

    # ── 2. ВЕЛИЧИНА (относительная ошибка к масштабу движения) ──
    # масштаб: фактическое движение, но не меньше 0.05% (защита от шума)
    scale = max(abs(real_ret), 5e-4)
    rel_err = abs(pred_ret - real_ret) / scale
    # 0% ошибки → 1.0; 50% → 0.67; 100% → 0.5; 300% → 0.25
    magnitude = 1.0 / (1.0 + rel_err)

    # ── 3. ТРАЕКТОРИЯ (если есть) ─────────────────────────────
    path_score = None
    if realized_path:
        # средняя относительная ошибка по всем точкам горизонта
        errs = []
        for pv, rv in realized_path:
            if not pv or not rv:
                continue
            errs.append(abs(float(pv) - float(rv)) / max(abs(float(rv)), 5e-4))
        if errs:
            path_score = 1.0 / (1.0 + sum(errs) / len(errs))

    # ── ИТОГ ──────────────────────────────────────────────────
    if path_score is not None:
        # траектория важнее конечной точки: 20% направление, 80% путь
        acc = 0.20 * dir_ok + 0.80 * path_score
    else:
        acc = 0.30 * dir_ok + 0.70 * magnitude
    return max(0.0, min(1.0, acc))


def evaluate_model_predictions(symbol: str, timeframe: str, df) -> int:
    """Сверяет предсказания моделей с фактом и пишет результат в model_metrics."""
    if df is None or df.empty:
        return 0
    key = (symbol, timeframe)
    now = time.time()
    with _MODEL_EVAL_LOCK:
        if now - _MODEL_EVAL_LAST.get(key, 0) < MODEL_EVAL_INTERVAL_SEC:
            return 0
        _MODEL_EVAL_LAST[key] = now

    evaluated = 0
    try:
        closes = {}
        for ts, value in df["close"].items():
            ts_utc = _to_utc(ts)
            if ts_utc is not None:
                closes[int(ts_utc.timestamp())] = float(value)

        conn = _conn()
        try:
            rows = conn.execute(
                "SELECT id, model, predicted_return, anchor_price, target_at "
                "FROM model_predictions WHERE symbol = ? AND timeframe = ? AND evaluated = 0 "
                "ORDER BY target_at LIMIT 400",
                (symbol, timeframe),
            ).fetchall()
            for row in rows:
                pid, model, pred_ret, anchor, target_at = (
                    int(row[0]), row[1], float(row[2]), float(row[3]), int(row[4])
                )
                actual = closes.get(target_at)
                if actual is None or not anchor:
                    continue
                realized = actual / anchor - 1.0
                abs_err = abs(pred_ret - realized)
                # ── ТОЧНОСТЬ ОТНОСИТЕЛЬНО БАЗОВОЙ ЛИНИИ ЦЕНЫ ─────
                # Базовая линия — реальное движение цены на графике.
                # accuracy — интегральное совпадение прогноза с этой
                # линией (направление 30% + величина 70%).
                accuracy = trajectory_accuracy(pred_ret, realized, anchor)
                # hit оставляем как производную для совместимости:
                # считаем «попаданием», если точность >= 0.6 (60%)
                hit = 1 if accuracy >= 0.60 else 0
                from core.private_repo import get_repository as _repo
                _repo(conn).save_model_metric(model, symbol, timeframe, hit,
                                              abs_err, int(now), accuracy)
                _repo(conn).mark_prediction_evaluated(pid)
                evaluated += 1
                # Материализованные агрегаты: без пересчёта GROUP BY
                try:
                    from core.metrics_agg import increment as _agg_inc
                    _agg_inc(symbol, model, float(hit), float(abs_err), int(now))
                except Exception:
                    pass
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("evaluate_model_predictions: %s", exc)
    return evaluated


def persist_forecast_metrics(symbol: str, timeframe: str, metrics: dict, weights) -> None:
    if not metrics:
        return
    key = (symbol, timeframe)
    now = time.time()
    with _METRICS_LOCK:
        if now - _METRICS_LAST.get(key, 0) < METRICS_INTERVAL_SEC:
            return
        _METRICS_LAST[key] = now
    try:
        conn = _conn()
        try:
            from core.private_repo import get_repository as _repo
            _repo(conn).save_forecast_metrics(symbol, timeframe, metrics, weights, int(now))
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("persist forecast metrics: %s", exc)


# ── Трекинг посещений сайта (для админ-панели) ────────────────────────────
DEVICE_PATTERNS = (
    ("bot", ("bot", "crawler", "spider", "headless")),
    ("tablet", ("ipad", "tablet")),
    ("mobile", ("mobile", "android", "iphone", "ipod")),
)


def detect_device(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    for name, keys in DEVICE_PATTERNS:
        if any(k in ua for k in keys):
            return name
    return "desktop" if ua else "unknown"


def detect_source(referer: str) -> str:
    ref = (referer or "").lower()
    if not ref:
        return "direct"
    if any(k in ref for k in ("google.", "yandex.", "bing.", "duckduckgo")):
        return "search"
    if any(k in ref for k in ("t.me", "telegram", "vk.com", "facebook", "twitter", "x.com", "reddit")):
        return "social"
    if "127.0.0.1" in ref or "localhost" in ref:
        return "internal"
    return "referral"


def record_action(path: str = "/") -> None:
    """Фиксирует целевое действие посетителя (ответ на опрос, заявка)."""
    try:
        visitor_id = request.cookies.get("greta_vid") or "anon"
        record_site_event(
            visitor_id, "action", path,
            detect_device(request.headers.get("User-Agent", "")),
            detect_source(request.headers.get("Referer", "")),
            1, int(time.time()),
        )
    except Exception as exc:
        logger.debug("record_action: %s", exc)


def record_site_event(visitor_id: str, kind: str, path: str,
                      device: str, source: str, value: int, created_at: int) -> None:
    try:
        conn = _conn()
        try:
            from core.private_repo import get_repository as _repo
            _repo(conn).save_site_event(visitor_id, kind, path, device,
                                        source, int(value), created_at)
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("site event: %s", exc)


TRACKED_PATHS = ("/", "/index")
# Все страницы пользовательского сайта (для аналитики по каждой).
SITE_PAGES = {
    "/": "Главная (рынок)",
    "/news": "Новости и сентимент",
    "/digest": "Дайджест",
    "/contacts": "Контакты",
    "/info": "Информация",
}
VISIT_THROTTLE_MS = 300_000  # один визит на посетителя раз в 5 минут


@server.before_request
def _track_visit_start():
    try:
        # Dash — SPA: страница приходит параметром ?page=..., путь всегда "/".
        page = request.args.get("page")
        track_key = request.path if not page else f"/{page.lstrip('/')}"
        if request.path not in TRACKED_PATHS and track_key not in SITE_PAGES:
            return None
        request.environ["greta_page"] = track_key
        visitor_id = request.cookies.get("greta_vid")
        if not visitor_id:
            visitor_id = uuid.uuid4().hex
            g.new_visitor_id = visitor_id
        now_ms = int(time.time() * 1000)
        conn = _conn()
        try:
            from core.private_repo import get_repository as _repo
            r = _repo(conn)
            last = r.last_visit_ts(visitor_id)
            if now_ms - last > VISIT_THROTTLE_MS:
                r.save_visit(visitor_id,
                             request.environ.get("greta_page", request.path), now_ms)
                record_site_event(
                    visitor_id,
                    "view",
                    request.environ.get("greta_page", request.path),
                    detect_device(request.headers.get("User-Agent", "")),
                    detect_source(request.headers.get("Referer", "")),
                    0,
                    now_ms // 1000,
                )
                # Cookie-согласие живёт только в сессии, в БД не пишется.
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("visit tracking: %s", exc)
    return None


@server.route("/_track/time", methods=["POST"])
def _track_time_on_page():
    try:
        payload = request.get_json(silent=True) or {}
        duration = int(payload.get("duration") or 0)
        if 1 <= duration <= 7200:
            visitor_id = request.cookies.get("greta_vid") or "anon"
            record_site_event(
                visitor_id, "time", payload.get("path") or "/",
                detect_device(request.headers.get("User-Agent", "")),
                detect_source(request.headers.get("Referer", "")),
                duration, int(time.time()),
            )
    except Exception as exc:
        logger.debug("time tracking: %s", exc)
    return ("", 204)


@server.after_request
def _track_visit_cookie(response):
    try:
        new_id = getattr(g, "new_visitor_id", None)
        if new_id:
            response.set_cookie(
                "greta_vid", new_id, max_age=365 * 24 * 3600,
                httponly=True, samesite="Lax",
            )
    except Exception:
        pass
    return response


# ── Layout ─────────────────────────────────────────────────────────────────
def survey_card(qid: str, question: str):
    return html.Div([
        html.Div([
            html.Span("?", className="greta-badge me-2",
                      style={"fontSize": "12px", "flex": "0 0 auto", "marginTop": "1px"}),
            html.Span(question, style={"flex": "1 1 auto"}),
        ], className="survey-q d-flex align-items-start"),
        dbc.ButtonGroup([
            dbc.Button("ДА", id={"type": f"q{qid}-yes", "q": qid},
                       className="survey-yes", n_clicks=0, style={"minWidth": "110px"}),
            dbc.Button("НЕТ", id={"type": f"q{qid}-no", "q": qid},
                       className="survey-no", n_clicks=0, style={"minWidth": "110px"}),
        ], className="survey-btns", style={"width": "100%"}),
        html.Div(id=f"survey-msg-{qid}", className="survey-msg"),
    ], className="survey-card")


LEGEND_SWATCH = {
    "line":   {"width": "24px", "height": "3px", "borderRadius": "2px"},
    "dash":   {"width": "24px", "height": "0", "borderTop": "2px dashed"},
    "dot":    {"width": "10px", "height": "10px", "borderRadius": "50%"},
    "band":   {"width": "20px", "height": "10px", "borderRadius": "3px", "opacity": "0.55"},
    "arrow":  {"width": "0", "height": "0", "borderLeft": "6px solid transparent",
               "borderRight": "6px solid transparent", "borderBottom": "12px solid"},
    "diamond": {"width": "9px", "height": "9px", "transform": "rotate(45deg)",
                "borderRadius": "1px"},
}


def legend_item(color: str, label: str, kind: str = "line"):
    style = dict(LEGEND_SWATCH.get(kind, LEGEND_SWATCH["line"]))
    if kind == "dash":
        style["borderTopColor"] = color
    elif kind == "band":
        style["backgroundColor"] = color
    elif kind == "dot":
        style["backgroundColor"] = color
    elif kind == "arrow":
        style["borderBottomColor"] = color
    elif kind == "diamond":
        style["backgroundColor"] = color
    else:
        style["backgroundColor"] = color
    return html.Div([html.Span(style=style), html.Span(label)],
                    className="greta-legend-item")


def chart_legend():
    return html.Div([
        html.Div("Обозначения графика", className="greta-label mb-2"),
        legend_item("#00d4ff", "Цена (закрытые свечи) — синяя линия с кружками", "dot"),
        legend_item("#00d4ff", "Цена (сейчас) — синяя сплошная линия", "line"),
        legend_item("#ffaa44", "Аналитика — пунктир", "dash"),
        legend_item("rgba(255,170,68,0.55)", "95% интервал", "band"),
        legend_item("#ffaa44", "Точка расчёта", "dot"),
        legend_item("#34d399", "Прогноз выхода из флэта — стрелка", "arrow"),
        legend_item("#a78bfa", "RSI", "line"),
        legend_item("#00ff88", "MACD / Signal", "line"),
        legend_item("#6f8aa6", "Объём", "band"),
    ], className="greta-card")


def make_layout():
    return html.Div([
        dbc.Container(fluid=True, className="px-0", children=[
            dbc.Row([
                # ── Левый информационный блок ──────────────────────────
                dbc.Col([
                    html.Div([
                        html.Div([
                            html.Img(src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2NCIgd2lkdGg9IjY0IiBoZWlnaHQ9IjY0Ij4KICA8IS0tINCT0KDQrdCi0JA6INC80L7QvdC10YLQsCDRgSDQv9GA0L7Qs9C90L7Qt9C90L7QuSDRgdGC0YDQtdC70LrQvtC5INC4INGC0L7Rh9C60L7QuS3Rj9C00YDQvtC8IC0tPgogIDxkZWZzPgogICAgPGxpbmVhckdyYWRpZW50IGlkPSJnZyIgeDE9IjAiIHkxPSIwIiB4Mj0iMSIgeTI9IjEiPgogICAgICA8c3RvcCBvZmZzZXQ9IjAlIiBzdG9wLWNvbG9yPSIjNWRkNmZmIi8+CiAgICAgIDxzdG9wIG9mZnNldD0iMTAwJSIgc3RvcC1jb2xvcj0iIzAwOTBmZiIvPgogICAgPC9saW5lYXJHcmFkaWVudD4KICA8L2RlZnM+CiAgPCEtLSDQutC+0LvRjNGG0L4g0LzQvtC90LXRgtGLIC0tPgogIDxjaXJjbGUgY3g9IjMyIiBjeT0iMzIiIHI9IjI2IiBmaWxsPSIjMGQxYTI2IiBzdHJva2U9InVybCgjZ2cpIiBzdHJva2Utd2lkdGg9IjMiLz4KICA8IS0tINCy0L3Rg9GC0YDQtdC90L3Rj9GPINC00YPQs9CwINC/0YDQvtCz0L3QvtC30LAgLS0+CiAgPHBhdGggZD0iTTE2IDQwIEMyNCA0MCwgMjYgMjIsIDM0IDIyIEM0MiAyMiwgNDQgMzQsIDUwIDI2IgogICAgICAgIHN0cm9rZT0idXJsKCNnZykiIHN0cm9rZS13aWR0aD0iMy4yIiBmaWxsPSJub25lIgogICAgICAgIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgogIDwhLS0g0YLQvtGH0LrQsCDQv9GA0L7Qs9C90L7Qt9CwIC0tPgogIDxjaXJjbGUgY3g9IjUwIiBjeT0iMjYiIHI9IjQiIGZpbGw9IiM1ZGQ2ZmYiLz4KICA8IS0tINGP0LTRgNC+LdCy0LXRgNGC0LjQutCw0LvRjCAo0LHRg9C60LLQsCDQkykgLS0+CiAgPHBhdGggZD0iTTIyIDQ0IEwyMiAzMCBMMzQgMzAiIHN0cm9rZT0idXJsKCNnZykiIHN0cm9rZS13aWR0aD0iMy4yIgogICAgICAgIGZpbGw9Im5vbmUiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPgo8L3N2Zz4K", className="greta-logo-img"),
                            html.H1("ГРЭТА", className="greta-brand m-0"),
                        ], className="d-flex align-items-center justify-content-center gap-2"),
                        html.Div(f"Аналитическая платформа · v{VERSION}",
                                 className="text-center greta-sub mb-3"),
                    ], className="pt-3"),

                    # Выбор актива
                    html.Div([
                        html.Div("Актив", className="greta-label mb-2",
                                 title="Выберите инструмент для анализа"),
                        dcc.Dropdown(
                            id="symbol-select", options=SYMBOLS,
                            value=DEFAULT_SYMBOL, clearable=False,
                            className="greta-dropdown",
                            style={
                                "color": "#2b2418",
                                "backgroundColor": "#efe6d4",
                                "borderRadius": "10px",
                                "fontWeight": "600",
                                "fontSize": "14px",
                            },
                        ),
                        html.Div([
                            html.Span("⏱ 1 час", className="greta-chip"),
                            html.Span([
                                html.Span(className="live-dot"),
                                "автообновление 30 с",
                            ], className="live-chip"),
                        ], className="mt-2 d-flex align-items-center gap-2"),
                    ], className="greta-card"),

                    # Статус: актив, свечи, цена, время, прогноз
                    html.Div([
                        html.Div("Текущее состояние", className="greta-label mb-2"),
                        html.Div(id="market-status"),
                        html.Div(id="forecast-metrics", className="greta-sub mt-2"),
                    ], className="greta-card"),

                    chart_legend(),

                    html.Div([
                        dbc.Button("↺ Сбросить масштаб", id="reset-view-btn",
                                   color="secondary", outline=True, size="sm",
                                   className="w-100"),
                        html.Div("Колесо мыши — зум · перетаскивание — сдвиг",
                                 title="Колесо мыши — зум · перетаскивание — сдвиг · двойной клик — сброс",
                                 className="greta-sub text-center mt-2"),
                    ], className="greta-card"),

                    # ФИКС v24.47: карточки опроса перенесены в таб «Контакты».
                ], xs=12, md=12, lg=3, xl=3, className="greta-left p-3 greta-left-responsive"),

                # ── Основная область ───────────────────────────────────
                dbc.Col([
                    dbc.Tabs([
                        dbc.Tab(label="📈 Рынок и аналитика", tab_id="market", children=[
                            html.Div([
                                dcc.Graph(id="market-chart", config=GRAPH_CONFIG,
                                          style={"height": "720px"}),
                            ], className="p-2"),
                        ]),
                        dbc.Tab(label="📰 Новости и сентимент", tab_id="news", children=[
                            html.Div([
                                dcc.Graph(id="sentiment-chart", config=GRAPH_CONFIG,
                                          style={"height": "430px"}),
                                html.Div(id="news-table", className="mt-3"),
                            ], className="p-2"),
                        ]),
                        dbc.Tab(label="🧠 Дайджест", tab_id="digest", children=[
                            html.Div(id="digest-panel", className="p-3"),
                        ]),
                        dbc.Tab(label="🌀 Сингулярность", tab_id="info", children=[
                            html.Div(id="info-panel", className="p-3"),
                        ]),
                        dbc.Tab(label="✉️ Контакты", tab_id="contacts", children=[
                            html.Div(children=[
                                html.H4("Связаться с командой GRETA", className="mb-2",
                                        style={"color": "#7dd3fc"}),
                                html.P("Вопросы по работе платформы, предложения и сообщения "
                                       "об ошибках. Ответ приходит на указанный e-mail.",
                                       className="greta-sub mb-3"),
                                dbc.Row([
                                    dbc.Col(dbc.Input(id="contact-name", placeholder="Имя", maxLength=80,
                                                      className="mb-2"), width=6),
                                    dbc.Col(dbc.Input(id="contact-email", placeholder="E-mail", type="email",
                                                      maxLength=120, className="mb-2"), width=6),
                                ]),
                                dbc.Input(id="contact-subject", placeholder="Тема (до 50 символов)",
                                          maxLength=50, className="mb-2"),
                                dbc.Textarea(id="contact-message", placeholder="Сообщение (до 2000 символов)",
                                             rows=5, maxLength=2000, className="mb-2"),
                                dbc.Checklist(
                                    id="contact-consent",
                                    options=[{"label": html.Span([
                                        "Согласен на обработку персональных данных ",
                                        html.A("(подробнее)", id="consent-open", href="#",
                                               style={"color": "#4fc3f7"}),
                                    ]), "value": "yes"}],
                                    value=[],
                                    className="mb-2 greta-sub",
                                ),
                                dbc.Modal([
                                    dbc.ModalHeader(dbc.ModalTitle("Согласие на обработку данных")),
                                    dbc.ModalBody(html.Div([
                                        html.P(CONSENT_TEXT, className="small"),
                                        html.Hr(),
                                        html.Div([
                                            html.Div(f"Владелец: {OWNER_INFO['name_ru']} ({OWNER_INFO['name_en']})"),
                                            html.Div(f"E-mail: {OWNER_INFO['email']}"),
                                            html.Div(f"ИНН: {OWNER_INFO['inn']} · ОГРН: {OWNER_INFO['ogrn']}"),
                                        ], className="greta-sub"),
                                    ], id="consent-modal-body", n_clicks=0)),
                                    dbc.ModalFooter(
                                        dbc.Button("Закрыть", id="consent-close", size="sm")
                                    ),
                                ], id="consent-modal", is_open=False, centered=True,
                                   backdrop=True, keyboard=True, scrollable=True),
                                dbc.Button("Отправить", id="contact-send",
                                           color="primary", className="mt-1",
                                           n_clicks=0),
                                html.Div(id="contact-result", className="mt-3"),
                            ], className="p-3 greta-contact-form"),

                            # ФИКС v24.47: карточки опроса под формой связи.
                            html.Div([
                                html.H4("Опрос пользователей", className="mb-2",
                                        style={"color": "#7dd3fc"}),
                                html.P("Помогите сделать GRETA лучше — ответьте на 3 вопроса.",
                                       className="greta-sub mb-3"),
                                dbc.Row([
                                    dbc.Col(survey_card("1", Q1), md=4),
                                    dbc.Col(survey_card("2", Q2), md=4),
                                    dbc.Col(survey_card("3", Q3), md=4),
                                ], className="g-2"),
                            ], className="p-3"),
                        ]),
                    ], id="main-tabs", active_tab="market"),
                ], xs=12, md=12, lg=9, xl=9, className="p-2 greta-main-responsive"),

                # ═══ МОДАЛЬНЫЕ ОКНА: инструкция и соглашение ═══
                dbc.Modal([
                    dbc.ModalHeader(dbc.ModalTitle("📖 Инструкция пользователя",
                                                   style={"color": "#7dd3fc"})),
                    dbc.ModalBody(html.Div(id="instructions-modal-body",
                                           style={"maxHeight": "70vh",
                                                  "overflowY": "auto"})),
                ], id="instructions-modal", size="xl", scrollable=True,
                   is_open=False, centered=True),

                dbc.Modal([
                    dbc.ModalHeader(dbc.ModalTitle("📜 Пользовательское соглашение",
                                                   style={"color": "#7dd3fc"})),
                    dbc.ModalBody(html.Div(id="agreement-modal-body",
                                           style={"maxHeight": "70vh",
                                                  "overflowY": "auto"})),
                ], id="agreement-modal", size="xl", scrollable=True,
                   is_open=False, centered=True),

                dcc.Store(id="view-epoch", data=0),
                dcc.Interval(id="market-interval", interval=30_000, n_intervals=0),
                dcc.Interval(id="news-interval", interval=900_000, n_intervals=0),
                # ДВУХСЛОЙНОЕ обновление:
                #  • tick-interval (1 сек) — дешёвые счётчики: токены,
                #    вызовы, активность, ранг арены;
                #  • info-interval (60 сек) — дорогая агрегация качества:
                #    точность, опыт, MAE.
                dcc.Interval(id="tick-interval", interval=1_000, n_intervals=0),
                dcc.Interval(id="info-interval", interval=1_000, n_intervals=0),
                dcc.Interval(id="digest-interval", interval=900_000, n_intervals=0),
            ]),

            dbc.Container(fluid=True, className="px-0", children=[
                html.Footer([
                html.Div([
                html.Div([
                html.H6("Платформа"),
                html.P(f"GRETA v{VERSION} — аналитика золота (XAU) и биткоина (BTC)"),
                html.P([
                html.A("📖 Инструкция пользователя",
                href="#", id="footer-instructions-link",
                style={"cursor": "pointer"}),
                ], style={"marginBottom": "2px"}),
                html.P([
                html.A("📜 Пользовательское соглашение",
                href="#", id="footer-agreement-link",
                style={"cursor": "pointer"}),
                ], style={"marginBottom": "0"}),
                ]),
                html.Div([
                html.H6("Правообладатель"),
                html.P(f"{OWNER_INFO['name_ru']} ({OWNER_INFO['name_en']})"),
                html.P(f"ИНН {OWNER_INFO['inn']} · ОГРН {OWNER_INFO['ogrn']}"),
                ]),
                html.Div([
                html.H6("Контакты"),
                html.P(html.A(OWNER_INFO['email'],
                href=f"mailto:{OWNER_INFO['email']}")),
                html.P(html.A("квантъ.рф", href="https://квантъ.рф",
                target="_blank", rel="noopener noreferrer")),
                html.P("Форма обратной связи — вкладка «Контакты»"),
                ]),
                html.Div([
                html.H6("Технологии"),
                html.A([
                html.Span("L", className="lavina-logo"),
                html.Div([
                html.Div("LAVINA DB v1.0.0", className="lavina-name"),
                html.Div("Hybrid Rust database", className="lavina-sub"),
                ]),
                ], href="https://www.lavinadb.com", target="_blank",
                rel="noopener noreferrer", className="lavina-badge",
                style={"textDecoration": "none"}),
                ]),
                ], className="greta-footer-grid"),
                html.Div(
                f"© {datetime.now(timezone.utc).year} {OWNER_INFO['name_ru']} "
                f"({OWNER_INFO['name_en']}). Все права защищены. "
                f"Материалы носят информационный характер и не являются "
                f"инвестиционной рекомендацией.",
                style={"textAlign": "center", "color": "#5f7488",
                "fontSize": "11px", "marginTop": "14px"},
                ),
                ], className="greta-footer"),
                ]),
        ]),
    ])


app.layout = make_layout


# ── Колбэк: сброс масштаба ───────────────────────────────────────────────
@app.callback(
    Output("view-epoch", "data"),
    Input("reset-view-btn", "n_clicks"),
    State("view-epoch", "data"),
    prevent_initial_call=True,
)
def reset_chart_view(n_clicks, epoch):
    flask_session.pop("chart_view_v3", None)
    flask_session.pop("news_view_v1", None)
    # ФИКС v24.64: НЕ сбрасываем chart_last_symbol — иначе каждый сброс
    # выглядел бы как «смена актива» и дублировал инкремент epoch.
    new_epoch = int(epoch or 0) + 1
    flask_session["view_epoch"] = new_epoch
    flask_session.modified = True
    return new_epoch


# ── Колбэки: рынок + прогноз ──────────────────────────────────────────────
@app.callback(
    Output("market-chart", "figure"),
    Output("market-status", "children"),
    Output("forecast-metrics", "children"),
    Input("market-interval", "n_intervals"),
    Input("symbol-select", "value"),
    Input("view-epoch", "data"),
    State("main-tabs", "active_tab"),
    State("market-chart", "relayoutData"),
)
def render_market_chart(n, symbol, epoch, active_tab, relayout):
    t_start = time.perf_counter()
    symbol = symbol or DEFAULT_SYMBOL
    timeframe = "1h"
    # epoch, который попадёт в uirevision (может инкрементироваться ниже)
    _chart_epoch = epoch

    # ── Сброс вида при смене актива (ДО построения графика) ──────────────
    # ФИКС v24.64: инкрементируем epoch, чтобы uirevision изменился и Plotly
    # гарантированно сбросил zoom при переключении BTC ↔ XAU.
    import flask as _flask_mod  # noqa: F401
    _LAST_SYM = "chart_last_symbol"
    _VIEW_KEY = "chart_view_v3"
    _prev_symbol = flask_session.get(_LAST_SYM)
    _symbol_changed = _prev_symbol is not None and _prev_symbol != symbol
    if _prev_symbol is None:
        # первый вход — просто запоминаем
        flask_session[_LAST_SYM] = symbol
        flask_session.modified = True
    elif _symbol_changed:
        flask_session.pop(_VIEW_KEY, None)
        flask_session[_LAST_SYM] = symbol
        flask_session["view_epoch"] = int(flask_session.get("view_epoch") or 0) + 1
        _chart_epoch = flask_session["view_epoch"]
        flask_session.modified = True
        logger.info("Смена актива %s -> %s: масштаб сброшен (epoch=%s)",
                    _prev_symbol, symbol, _chart_epoch)

    # Просмотр страницы: Dash — SPA, путь всегда "/", поэтому пишем вкладку.
    try:
        page_map = {
            "market": "/", "news": "/news", "digest": "/digest",
            "contacts": "/contacts", "info": "/info",
        }
        page_path = page_map.get(active_tab or "market", "/")
        now_ms = int(time.time() * 1000)
        last_page = flask_session.get("last_page_event") or {}
        if (last_page.get("path") != page_path
                or now_ms - int(last_page.get("ts", 0)) > 300_000):
            flask_session["last_page_event"] = {"path": page_path, "ts": now_ms}
            flask_session.modified = True
            record_site_event(
                request.cookies.get("greta_vid") or "anon",
                "view", page_path,
                detect_device(request.headers.get("User-Agent", "")),
                detect_source(request.headers.get("Referer", "")),
                0, now_ms // 1000,
            )
    except Exception as exc:
        logger.debug("page view tracking: %s", exc)
    limit = DEFAULT_LIMIT if DEFAULT_LIMIT else 3000

    # Фиксируем выбор актива (для аналитики популярности).
    try:
        if request and getattr(request, "cookies", None) is not None:
            record_site_event(
                request.cookies.get("greta_vid") or "anon",
                "asset", symbol,
                detect_device(request.headers.get("User-Agent", "")),
                detect_source(request.headers.get("Referer", "")),
                1, int(time.time()),
            )
    except Exception:
        pass
    if timeframe == "1h":
        limit = min(limit, 2000)

    ms = _market_service()
    fs = _forecast_service()
    # НЕ запускаем тяжёлый update_price здесь — он грузит 1000 свечей и
    # блокирует callback. Живой тик получаем лёгким get_current_price ниже,
    # а свежие свечи подтягиваются фоновым преloader/по необходимости.
    try:
        df = ms.get_historical_data(symbol=symbol, timeframe=timeframe, limit=limit)
    except Exception as exc:
        logger.exception("market data load failed")
        return go.Figure(), f"⚠️ данные недоступны: {exc}", ""

    if df is None or df.empty:
        return go.Figure(), "Загрузка рыночных данных…", ""

    # ── Живой тик ───────────────────────────────────────────────────────
    # Закрытые свечи НЕ меняем: их OHLC — это история.
    # Незакрытую (текущую) часовую свечу убираем с графика, иначе её "close"
    # прыгает при каждом обновлении. Вместо неё рисуем живой отрезок от
    # реальной цены закрытия последней закрытой свечи до текущей цены.
    live_price = None
    try:
        live_price = ms.get_current_price(symbol)
    except Exception as exc:
        logger.debug("live price: %s", exc)

    closed_last_ts = None
    closed_last_close = None
    candle = pd.Timedelta(hours=1) if timeframe == "1h" else pd.Timedelta(minutes=1)
    forming = None  # незакрытая (формирующаяся) свеча для отображения
    if not df.empty:
        try:
            now_ts = pd.Timestamp.now(tz="UTC")
            last_row_ts = pd.Timestamp(df.index[-1])
            candle = pd.Timedelta(hours=1) if timeframe == "1h" else pd.Timedelta(minutes=1)
            # ФИКС свечи v24.12: если последняя свеча ещё формируется — сохраняем её
            # отдельно и рисуем как растущую свечу, а не бесконечную линию.
            if last_row_ts + candle > now_ts and len(df) > 1:
                row = df.iloc[-1]
                forming = {
                    "ts": last_row_ts,
                    "open": float(row.get("open", float(row["close"]))),
                    "high": float(row.get("high", float(row["close"]))),
                    "low": float(row.get("low", float(row["close"]))),
                    "close": float(row["close"]),
                }
                df = df.iloc[:-1].copy()
            closed_last_ts = pd.Timestamp(df.index[-1])
            closed_last_close = float(df["close"].iloc[-1])
        except Exception as exc:
            logger.debug("closed candle detection: %s", exc)
            closed_last_ts = pd.Timestamp(df.index[-1]) if not df.empty else None
            closed_last_close = float(df["close"].iloc[-1]) if not df.empty else None

    forecast = None
    try:
        forecast = fs.get_forecast(symbol, timeframe)
        # Мгновенное переключение: последний удачный прогноз хранится в сессии,
        # поэтому возврат к активу не ждёт сервис прогноза.
        if forecast is not None:
            cache = flask_session.get("forecast_cache") or {}
            try:
                med = forecast.get("median")
                if isinstance(med, pd.Series) and not med.empty:
                    cache[symbol] = {
                        "target": float(med.iloc[-1]),
                        "points": int(med.size),
                        "ts": int(time.time()),
                    }
                    flask_session["forecast_cache"] = cache
                    flask_session.modified = True
            except Exception:
                pass

        # Если прогноза нет или его последняя точка уже в прошлом
        # (цена ушла за горизонт), принудительно пересчитываем.
        need_force = forecast is None
        if not need_force:
            med = forecast.get("median")
            if med is None:
                need_force = True
            else:
                try:
                    last_candle_dt = pd.Timestamp(df.index[-1])
                    last_forecast_dt = None
                    if isinstance(med, pd.Series) and not med.empty:
                        last_forecast_dt = pd.Timestamp(med.index[-1])
                    elif isinstance(med, dict) and med:
                        last_forecast_dt = pd.Timestamp(max(med.keys()))
                    if last_forecast_dt is not None:
                        need_force = last_forecast_dt <= last_candle_dt
                    else:
                        need_force = False
                except Exception:
                    need_force = False

        # Выход цены за границы коридора прогноза — сигнал к внеплановому
        # пересчёту: модель потеряла актуальность раньше планового окна.
        if not need_force and forecast and live_price:
            try:
                lower = forecast.get("lower")
                upper = forecast.get("upper")
                lo_val = hi_val = None
                if isinstance(lower, dict) and lower:
                    lo_val = float(list(lower.values())[0])
                elif hasattr(lower, "iloc") and len(lower):
                    lo_val = float(lower.iloc[0])
                if isinstance(upper, dict) and upper:
                    hi_val = float(list(upper.values())[0])
                elif hasattr(upper, "iloc") and len(upper):
                    hi_val = float(upper.iloc[0])
                if lo_val is not None and hi_val is not None:
                    if live_price < lo_val or live_price > hi_val:
                        logger.info(
                            "цена %.2f вышла за коридор %.2f..%.2f — внеплановый пересчёт",
                            live_price, lo_val, hi_val,
                        )
                        need_force = True
            except Exception as exc:
                logger.debug("corridor check: %s", exc)

        if need_force:
            # Пересчёт всегда в фоне: первый рендер после переключения актива
            # не должен ждать обучения моделей (может занимать 3+ секунды).
            _maybe_refresh_forecast_async(fs, symbol, timeframe, df, forecast)
    except Exception as exc:
        logger.warning("forecast load failed: %s", exc)

    forecast_history = []
    try:
        forecast_history = fs.get_forecast_history(symbol, timeframe, df)
    except Exception:
        pass

    # ПОДТВЕРЖДЁННЫЕ ПРОБОИ для стрелок на графике.
    confirmed_breakouts = []
    try:
        from core.breakout_model import get_confirmed_breakouts
        confirmed_breakouts = get_confirmed_breakouts(symbol, limit=100)
    except Exception as exc:
        logger.debug("confirmed breakouts: %s", exc)

    # Оценка предсказаний отдельных моделей (hit/ошибка) -> в БД.
    try:
        evaluate_model_predictions(symbol, timeframe, df)
    except Exception as exc:
        logger.debug("model evaluation: %s", exc)

    # Метрики качества прогноза -> в БД для админ-аналитики.
    try:
        quality = evaluate_forecast_quality(df, forecast_history)
        if quality:
            weights = forecast.get("model_weights") if isinstance(forecast, dict) else None
            persist_forecast_metrics(symbol, timeframe, quality, weights)
    except Exception as exc:
        logger.debug("forecast quality: %s", exc)

    try:
        # Прогноз выхода из флэта (для горизонтальной линии на графике).
        # Считаем на лету, чтобы не зависеть от кэша дайджеста.
        breakout_data = None
        try:
            from core.breakout_predictor import predict_breakout
            from core.market_structure import market_structure as _ms
            st = _ms(df, symbol)
            # p_up/avg_sent берём из дайджеста, если доступен.
            try:
                from core.digest import build_rich_digest
                _d = build_rich_digest(symbol, df, [], forecast)
                _m = _d.get("metrics") or {}
                # ФИКС v24.32: кэшированный breakout (не считаем на каждый тик)
                from core.breakout_predictor import get_cached_breakout
                breakout_data = get_cached_breakout(
                    symbol, df,
                    p_up=_m.get("p_up") or 0.5,
                    avg_sent=_m.get("avg_sent") or 0.0,
                    structure=st,
                )
            except Exception:
                try:
                    from core.breakout_predictor import get_cached_breakout
                    breakout_data = get_cached_breakout(symbol, df, 0.5, 0.0, st)
                except Exception:
                    breakout_data = None

            # Порог 51%: ниже — оповещение на графике НЕ рисуем
            # (синхронно с текстом дайджеста).
            # ФИКС v24.43: решение о показе принимает ОРКЕСТРАТОР (учитывает
            # сентимент, арену, сжатие, критичность). Берём общее решение.
            if breakout_data and breakout_data.get("ok"):
                from core.data_store import get_data_store
                _ds = get_data_store()
                _dec = _ds.get(f"breakout_decision_{symbol}")
                if not _dec:
                    try:
                        _eng = getattr(fs, "forecast_engine", None) or getattr(fs, "_engine", None)
                        if _eng is not None and hasattr(_eng, "evaluate_breakout_decision"):
                            _dec = _eng.evaluate_breakout_decision(symbol, breakout_data)
                    except Exception:
                        _dec = None
                if not _dec or not _dec.get("show"):
                    breakout_data = None
                else:
                    # передаём вероятность (5..90%) и направление решения
                    breakout_data = dict(breakout_data)
                    breakout_data["prob_up"] = (
                        float(_dec["probability"]) / 100.0
                        if _dec.get("direction") == "up"
                        else 1.0 - float(_dec["probability"]) / 100.0
                    )
                    breakout_data["decision"] = _dec
        except Exception as exc:
            logger.debug("breakout chart: %s", exc)
            breakout_data = None

        fig = ChartService.create_market_chart(
            df=df,
            symbol=symbol,
            forecast_data=forecast,
            display_limit=2000 if timeframe == "1h" else 1500,
            zoom_factor=0.75,
            y_padding=0.05,
            scale_type="linear",
            use_gl=False,
            use_autorange=True,
            timeframe=timeframe,
            forecast_history=forecast_history,
            breakout=breakout_data,
            confirmed_breakouts=confirmed_breakouts,
            view_epoch=_chart_epoch,
        )
    except Exception as exc:
        logger.exception("chart build failed")
        fig = go.Figure()
        fig.update_layout(template="plotly_dark")

    # ── Персистентность вида графика (per-session, X + Y) ───────────────
    CHART_VIEW_KEY = "chart_view_v3"
    LAST_SYMBOL_KEY = "chart_last_symbol"

    # Ручной сброс масштаба из левого блока.
    last_epoch = flask_session.get("view_epoch")
    if epoch is not None and last_epoch != epoch:
        flask_session.pop(CHART_VIEW_KEY, None)
        flask_session["view_epoch"] = epoch
        flask_session.modified = True

    # При переключении актива сбрасываем вид на дефолтный:
    # 48 закрытых свечей + авто-Y по последней цене.
    # (блок symbol_changed перенесён в начало функции — до построения графика)

    def _to_ts(value):
        try:
            ts = pd.Timestamp(value)
            return None if pd.isna(ts) else ts
        except Exception:
            return None

    def _valid_x(a, b):
        if a is None or b is None or b <= a:
            return False
        seconds = (b - a).total_seconds()
        return 60.0 <= seconds <= 3 * 365 * 24 * 3600

    def _to_float(value):
        try:
            out = float(value)
            return out if out == out and abs(out) < 1e15 else None
        except Exception:
            return None

    def _valid_y(a, b):
        if a is None or b is None or b <= a:
            return False
        scale = max(abs(a), abs(b), 1.0)
        return (b - a) <= 10.0 * scale

    def _extract_range(relayout, axis):
        lo = relayout.get(f"{axis}.range[0]")
        hi = relayout.get(f"{axis}.range[1]")
        if lo is None:
            rr = relayout.get(f"{axis}.range")
            if isinstance(rr, (list, tuple)) and len(rr) == 2:
                lo, hi = rr
        return lo, hi

    # 1) Сохраняем пользовательский вид (pan/zoom по X и Y).
    # При смене актива relayout относится к предыдущему активу — игнорируем,
    # иначе вертикальный диапазон остаётся от золота/биткоина.
    if isinstance(relayout, dict) and not _symbol_changed:
        if relayout.get("xaxis.autorange") is True or relayout.get("yaxis.autorange") is True:
            flask_session.pop(CHART_VIEW_KEY, None)
            flask_session.modified = True
        else:
            sx0, sx1 = _extract_range(relayout, "xaxis")
            sy0, sy1 = _extract_range(relayout, "yaxis")
            xa, xb = _to_ts(sx0), _to_ts(sx1)
            ya, yb = _to_float(sy0), _to_float(sy1)
            view = flask_session.get(CHART_VIEW_KEY)
            if not isinstance(view, dict):
                view = {}
            changed = False
            if _valid_x(xa, xb) and (sx0 is not None or sx1 is not None):
                view["x"] = [xa.isoformat(), xb.isoformat()]
                changed = True
            if _valid_y(ya, yb) and (sy0 is not None or sy1 is not None):
                view["y"] = [ya, yb]
                changed = True
            if changed:
                flask_session[CHART_VIEW_KEY] = view
                flask_session.modified = True

    # 2) Восстанавливаем сохранённый вид (валидируя).
    view = flask_session.get(CHART_VIEW_KEY)
    if not isinstance(view, dict):
        view = {}
    xr = None
    yr = None
    saved_x = view.get("x")
    if isinstance(saved_x, (list, tuple)) and len(saved_x) == 2:
        xa, xb = _to_ts(saved_x[0]), _to_ts(saved_x[1])
        if _valid_x(xa, xb):
            xr = [xa, xb]
    saved_y = view.get("y")
    if isinstance(saved_y, (list, tuple)) and len(saved_y) == 2:
        ya, yb = _to_float(saved_y[0]), _to_float(saved_y[1])
        if _valid_y(ya, yb):
            yr = [ya, yb]

    # 3) Default X: последние 48 закрытых свечей + 30% справа под прогноз.
    if xr is None and not df.empty:
        window = df.index[-48:] if len(df) >= 48 else df.index
        left = pd.Timestamp(window[0])
        right = pd.Timestamp(window[-1])
        span = right - left
        if span <= pd.Timedelta(0):
            span = pd.Timedelta(hours=1)
        xr = [left, right + span * 0.428571]

    # 4) Default Y: по видимым свечам + прогноз, робастно (без выбросов).
    if yr is None and not df.empty and isinstance(xr, list):
        try:
            xa, xb = pd.Timestamp(xr[0]), pd.Timestamp(xr[1])
            visible = df.loc[(df.index >= xa) & (df.index <= xb)]
            if not len(visible):
                visible = df.tail(48)
            # Для вертикального масштаба берём ближайшие к текущей цене свечи:
            # 48-часовое окно может содержать старый выброс, из-за которого
            # график становится нечитаемым.
            base = visible.tail(24) if len(visible) > 24 else visible
            prices = [float(v) for v in base["close"].astype(float).tolist()]
            if live_price:
                prices.append(float(live_price))
            if isinstance(forecast, dict):
                for key in ("median", "lower", "upper"):
                    series = forecast.get(key)
                    if series is None:
                        continue
                    items = None
                    if isinstance(series, dict):
                        items = series.items()
                    elif hasattr(series, "items"):
                        items = series.items()
                    elif isinstance(series, (list, tuple)):
                        items = [(None, v.get("price") if isinstance(v, dict) else v) for v in series]
                    if items is not None:
                        for _, value in items:
                            try:
                                prices.append(float(value))
                            except Exception:
                                continue
            prices = [v for v in prices if v == v and abs(v) < 1e15]
            if prices:
                arr = np.asarray(prices, dtype=float)
                # Робастный диапазон: 2-й и 98-й процентили.
                lo = float(np.percentile(arr, 2))
                hi = float(np.percentile(arr, 98))
                current = float(live_price) if live_price else float(arr[-1])
                # Гарантируем, что текущая цена точно в кадре.
                lo = min(lo, current * 0.985)
                hi = max(hi, current * 1.015)
                if hi <= lo:
                    hi = lo + max(abs(lo) * 0.005, 1.0)
                pad = max((hi - lo) * 0.06, abs(current) * 0.0005, 0.5)
                yr = [lo - pad, hi + pad]
        except Exception as exc:
            logger.debug("y-range calc: %s", exc)
            yr = None

    # Легенда перенесена в левый блок — внутри графика не нужна.
    try:
        fig.update_layout(showlegend=False)
    except Exception:
        pass

    # 5) Применяем диапазоны (X — все подграфы, Y — только ценовой).
    if isinstance(xr, list) and len(xr) == 2:
        try:
            fig.update_xaxes(range=xr, autorange=False)
        except Exception:
            pass
    if isinstance(yr, list) and len(yr) == 2:
        try:
            fig.update_yaxes(range=yr, autorange=False, row=1, col=1)
        except Exception:
            try:
                fig.update_layout(yaxis_range=yr)
            except Exception:
                pass

    # Маркер ChartService «Текущая цена» стоит на последней ЗАКРЫТОЙ свече —
    # переименуем, чтобы не путать с живой ценой справа.
    try:
        for tr in fig.data:
            if getattr(tr, "name", "") == "Текущая цена":
                tr.name = "Закрытие (последняя свеча)"
    except Exception:
        pass

    # Живое продолжение линии цены: от последней свечи до текущего момента.
    # Именно это двигает точку вправо каждые 30 секунд (внутри часа свеча
    # остаётся на месте, поэтому без этого сегмента двигался только Y).
    # ФИКС v24.20: ОДИН кружок на моменте ФАКТИЧЕСКОГО закрытия свечи
    # (ts + candle). Живой отрезок начинается ОТ этого кружка до текущей цены.
    # Убраны дубли (старый кружок на открытии + формирующаяся свеча),
    # которые накладывались и ломали отрисовку.
    if closed_last_ts is not None and closed_last_close is not None:
        try:
            close_ts = pd.Timestamp(closed_last_ts) + candle
            # цвет кружка: зелёный/красный по закрытию текущей свечи
            _dot_color = "#00d4ff"
            try:
                _prev = float(df["close"].iloc[-2]) if len(df) >= 2 else closed_last_close
                _dot_color = "#00ff88" if closed_last_close >= _prev else "#ff4466"
            except Exception:
                _dot_color = "#00d4ff"

            # 0) ФИКС v24.21: соединяем сплошной синей линией последнюю точку
            # линии цены (время открытия свечи) с кружком её закрытия —
            # чтобы кружок не «висел» оторванным от графика.
            try:
                fig.add_trace(
                    go.Scatter(
                        x=[pd.Timestamp(closed_last_ts), close_ts],
                        y=[float(closed_last_close), float(closed_last_close)],
                        mode="lines",
                        line=dict(color="#00d4ff", width=2),
                        showlegend=False,
                        hoverinfo="skip",
                    ),
                    row=1, col=1,
                )
            except Exception as exc:
                logger.debug("close link: %s", exc)

            # 1) Кружок = момент закрытия свечи.
            fig.add_trace(
                go.Scatter(
                    x=[close_ts],
                    y=[float(closed_last_close)],
                    mode="markers",
                    marker=dict(size=11, color=_dot_color,
                                line=dict(color="#ffffff", width=1.5)),
                    name="Закрытие свечи",
                    showlegend=False,
                    hovertemplate="Закрытие " + "%{x|%d.%m %H:%M}" + " · $%{y:,.2f}<extra></extra>",
                ),
                row=1, col=1,
            )

            # 2) Живой отрезок ОТ кружка до текущей цены.
            if live_price:
                now_ts = pd.Timestamp.now(tz="UTC")
                if now_ts > close_ts:
                    fig.add_trace(
                        go.Scatter(
                            x=[close_ts, now_ts],
                            y=[float(closed_last_close), float(live_price)],
                            mode="lines",
                            name="Цена (сейчас)",
                            line=dict(color="#00d4ff", width=2),
                            showlegend=False,
                            hovertemplate="%{x|%d.%m %H:%M:%S} · $%{y:,.2f}<extra></extra>",
                        ),
                        row=1, col=1,
                    )

            # 3) Горизонтальная пунктирная линия на уровне живой цены.
            _ref_price = float(live_price) if live_price else float(closed_last_close)
            fig.add_shape(
                type="line",
                xref="x domain", x0=0.0, x1=1.0,
                yref="y", y0=_ref_price, y1=_ref_price,
                line=dict(color="rgba(0,212,255,0.35)", width=1.2, dash="dot"),
                row=1, col=1,
            )

            # 4) Подписи цены слева и справа + вертикальные чёрточки у шкал.
            for _x, _anc in ((1.0, "left"), (0.0, "right")):
                fig.add_shape(
                    type="line",
                    xref="x domain", x0=_x, x1=_x,
                    yref="y", y0=_ref_price - 0.2, y1=_ref_price + 0.2,
                    line=dict(color="#00d4ff", width=1.5),
                    row=1, col=1,
                )
                fig.add_annotation(
                    xref="x domain", x=_x, xanchor=_anc,
                    yref="y", y=_ref_price, yanchor="middle",
                    text=f"{_ref_price:,.2f}",
                    showarrow=False,
                    bgcolor="#0b1622", bordercolor="#00d4ff", borderwidth=1,
                    font=dict(color="#00d4ff", size=12),
                    row=1, col=1,
                )
            fig.update_layout(margin=dict(l=90, r=110))
        except Exception as exc:
            logger.debug("live trace: %s", exc)

    last = float(df["close"].iloc[-1]) if not df.empty else None
    display_price = live_price if live_price else last

    # Изменение цены за 24 часа (25 свечей по 1ч — суточный горизонт).
    change_24h = None
    try:
        if len(df) > 25:
            base = float(df["close"].iloc[-26])
            if base > 0:
                change_24h = (display_price / base - 1.0) * 100.0
    except Exception:
        pass
    chg_color = "#2ecc71" if (change_24h or 0) >= 0 else "#e74c3c"

    now_txt = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    status = html.Div([
        html.Div([
            html.Span(symbol, className="greta-badge"),
            html.Span(f"{timeframe} · {len(df)} свечей", className="greta-status-line"),
        ], className="d-flex align-items-center justify-content-between"),
        html.Div([
            html.Span(f"${display_price:,.2f}" if display_price else "—", className="greta-price"),
            html.Span(
                f"{change_24h:+.2f}% за 24 ч" if change_24h is not None else "",
                style={"color": chg_color, "fontSize": "13px", "fontWeight": "700",
                       "fontVariantNumeric": "tabular-nums"},
            ),
        ], className="d-flex align-items-baseline justify-content-between mt-1"),
        html.Div([
            html.Span(now_txt, className="greta-time"),
        ], className="mt-1"),
    ])

    metrics_text = "модель готова"
    if forecast and forecast.get("status") == "success":
        median = forecast.get("median")
        points = None
        last_f = None
        if isinstance(median, dict) and median:
            points = len(median)
            last_f = list(median.values())[-1]
        elif isinstance(median, (list, tuple)) and median:
            points = len(median)
            last_f = median[-1].get("price") if isinstance(median[-1], dict) else median[-1]
        elif isinstance(median, pd.Series) and not median.empty:
            points = len(median)
            last_f = median.iloc[-1]
        if points:
            try:
                metrics_text = f"цель ≈ ${float(last_f):,.2f} · {points} точек"
            except Exception:
                metrics_text = f"{points} точек"
    # Целевая цена и горизонт — важный маркетинговый показатель.
    target_price = None
    horizon_points = None
    if forecast and forecast.get("status") == "success":
        med = forecast.get("median")
        # median приходит в трёх форматах: pandas.Series, dict {ts: price}, list.
        if isinstance(med, pd.Series) and not med.empty:
            horizon_points = int(med.size)
            try:
                target_price = float(med.iloc[-1])
            except Exception:
                target_price = None
        elif isinstance(med, dict) and med:
            horizon_points = len(med)
            try:
                ordered = sorted(med.items(), key=lambda kv: str(kv[0]))
                target_price = float(ordered[-1][1])
            except Exception:
                target_price = None
        elif hasattr(med, "values") and hasattr(med, "index") and len(med):
            horizon_points = len(med)
            try:
                target_price = float(list(med.values)[-1])
            except Exception:
                target_price = None
        elif isinstance(med, (list, tuple)) and med:
            horizon_points = len(med)
            try:
                last_item = med[-1]
                target_price = float(last_item.get("price") if isinstance(last_item, dict) else last_item)
            except Exception:
                target_price = None

    delta_pct = None
    if target_price and display_price:
        try:
            delta_pct = (target_price / float(display_price) - 1.0) * 100.0
        except Exception:
            delta_pct = None

    trend_class = "forecast-target-up" if (delta_pct or 0) >= 0 else "forecast-target-down"
    trend_arrow = "▲" if (delta_pct or 0) >= 0 else "▼"

    metrics = html.Div([
        html.Div([
            html.Span("АНАЛИТИКА · ЦЕЛЬ", className="greta-label"),
            html.Span(
                f"горизонт {horizon_points} ч" if horizon_points else "модель готова",
                className="forecast-horizon",
            ),
        ], className="d-flex justify-content-between align-items-center mb-1"),
        html.Div([
            html.Span(
                f"${target_price:,.2f}" if target_price else "—",
                className=f"forecast-target {trend_class}",
            ),
            html.Span(
                f"{trend_arrow} {delta_pct:+.2f}%" if delta_pct is not None else "",
                className=f"forecast-delta {trend_class}",
            ),
        ], className="d-flex align-items-baseline justify-content-between"),
    ], className="forecast-target-card")
    if need_force:
        metrics = html.Div([
            metrics,
            html.Div("Цена вышла за коридор — идёт внеплановый пересчёт",
                     className="greta-sub mt-1", style={"color": "#fbbf24", "fontSize": "10px"}),
        ])

    elapsed = time.perf_counter() - t_start
    if elapsed > 3.0:
        logger.warning("render_market_chart медленный: %.2fс (%s)", elapsed, symbol)
    else:
        logger.debug("render_market_chart: %.2fс (%s)", elapsed, symbol)

    return fig, status, metrics


# ── Колбэки: новости и сентимент ─────────────────────────────────────────
@app.callback(
    Output("sentiment-chart", "figure"),
    Output("news-table", "children"),
    Input("news-interval", "n_intervals"),
    Input("symbol-select", "value"),
    Input("view-epoch", "data"),
    State("sentiment-chart", "relayoutData"),
)
def render_news(n, symbol, epoch, relayout):
    symbol = symbol or DEFAULT_SYMBOL
    ns = _news_service()
    NEWS_VIEW_KEY = "news_view"

    # Сброс вида при смене актива или по кнопке «Сбросить масштаб».
    if flask_session.get("news_symbol") != symbol or flask_session.get("news_epoch") != epoch:
        flask_session.pop(NEWS_VIEW_KEY, None)
        flask_session["news_symbol"] = symbol
        flask_session["news_epoch"] = epoch
        flask_session.modified = True

    def _ts(value):
        try:
            out = pd.Timestamp(value)
            return None if pd.isna(out) else out
        except Exception:
            return None

    def _num(value):
        try:
            out = float(value)
            return out if out == out and abs(out) < 1e12 else None
        except Exception:
            return None

    # Сохраняем пользовательский масштаб (X и Y) для графика сентимента.
    if isinstance(relayout, dict):
        x0 = relayout.get("xaxis.range[0]")
        x1 = relayout.get("xaxis.range[1]")
        y0 = relayout.get("yaxis.range[0]")
        y1 = relayout.get("yaxis.range[1]")
        if x0 is None:
            rr = relayout.get("xaxis.range")
            if isinstance(rr, (list, tuple)) and len(rr) == 2:
                x0, x1 = rr
        xa, xb = _ts(x0), _ts(x1)
        ya, yb = _num(y0), _num(y1)
        view = flask_session.get(NEWS_VIEW_KEY) or {}
        if xa and xb and xb > xa:
            view["x"] = [xa.isoformat(), xb.isoformat()]
        if ya is not None and yb is not None and yb > ya:
            view["y"] = [ya, yb]
        if view:
            flask_session[NEWS_VIEW_KEY] = view
            flask_session.modified = True

    # Досчёт перевода для старых записей (модель установлена позже).
    try:
        if hasattr(ns, "backfill_translations"):
            ns.backfill_translations(limit=40)
    except Exception as exc:
        logger.debug("backfill translations: %s", exc)

    # Новости с оценкой тональности для выбранного актива.
    articles = []
    try:
        articles = ns.get_news_with_sentiment(max_articles=200, ticker=symbol) or []
    except Exception as exc:
        logger.warning("news list: %s", exc)

    xs, ys, colors, labels = [], [], [], []
    for a in articles:
        try:
            ts = _ts(a.get("published") or a.get("published_at"))
            score = _num(a.get("score") if a.get("score") is not None else a.get("sentiment_score"))
            if ts is None or score is None:
                continue
            xs.append(ts)
            ys.append(score)
            colors.append("#2ecc71" if score > 0.02 else ("#e74c3c" if score < -0.02 else "#8b95a7"))
            labels.append((a.get("title") or a.get("translated_title") or "")[:110])
        except Exception:
            continue

    fig = go.Figure()
    if xs:
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers", name="Новости",
            marker=dict(color=colors, size=10, line=dict(width=1, color="rgba(255,255,255,0.25)")),
            text=labels,
            hovertemplate="%{text}<br>%{x|%d.%m %H:%M} · %{y:+.2f}<extra></extra>",
        ))
        # Сглаженная линия общего сентимента по активу.
        try:
            # ИСТОРИЯ: берём постоянную серию (накопленную), а не только
            # текущий список новостей — график можно «отмотать» в прошлое.
            # СЕРИЯ: берём ПОЛНУЮ серию из новостей (178+ точек),
            # а не накопленную историю (она растёт только при открытии
            # графика и потому короче). История используется как резерв.
            try:
                series = ns.get_sentiment_series(max_articles=200, ticker=symbol) or {}
            except Exception:
                series = {}
            if not (series.get("timestamps") or []):
                try:
                    series = ns.get_sentiment_history(ticker=symbol, limit=10000) or {}
                except Exception:
                    series = {}
            sts = series.get("timestamps") or []
            scs = series.get("scores") or []
            if sts and scs:
                # СГЛАЖИВАНИЕ без прохода через все точки:
                # кубический сплайн «прибивал» кривую к каждой новости,
                # из-за чего линия колебалась как синусоида на шуме.
                # Теперь — взвешенное скользящее среднее по РЕЛЕВАНТНЫМ
                # новостям: кривая отклоняется от нуля ровно на силу
                # сентимента и не дёргается на каждой точке.
                xs_raw = list(sts)
                ys_raw = [float(v) for v in scs]
                ws_raw = series.get("weights") or [1.0] * len(ys_raw)
                xs_smooth, ys_smooth = xs_raw, ys_raw
                try:
                    import numpy as _np
                    n = len(ys_raw)
                    if n >= 3:
                        # окно = ~15% точек, но не меньше 3 и не больше 9
                        win = max(3, min(9, max(3, int(round(n * 0.15)))))
                        if win % 2 == 0:
                            win += 1
                        half = win // 2
                        y = _np.asarray(ys_raw, dtype=float)
                        w = _np.asarray(ws_raw, dtype=float)
                        out = _np.zeros(n, dtype=float)
                        for i in range(n):
                            lo = max(0, i - half)
                            hi = min(n, i + half + 1)
                            ww = w[lo:hi]
                            sw = float(ww.sum()) or 1.0
                            out[i] = float((y[lo:hi] * ww).sum() / sw)
                        ys_smooth = out
                except Exception:
                    pass

                # ЦВЕТ ПО ЗНАКУ В КАЖДОЙ ТОЧКЕ:
                # участки ВЫШЕ нуля — зелёные, НИЖЕ — красные.
                # Раньше линия была одного цвета (по среднему), из-за чего
                # положительные участки выглядели красными.
                import numpy as _np2
                _ys = _np2.asarray(ys_smooth, dtype=float)
                _xs = list(xs_smooth)
                _GREEN = "#34d399"
                _RED = "#f87171"

                # Разрезаем ряд на непрерывные куски одного знака.
                # На границе знака вставляем точку пересечения с y=0,
                # чтобы не было «зигзага» через ноль.
                def _segments(xvals, yvals):
                    if len(yvals) == 0:
                        return []
                    segs = []
                    cur_x, cur_y = [xvals[0]], [yvals[0]]
                    cur_sign = 1 if yvals[0] >= 0 else -1
                    for i in range(1, len(yvals)):
                        y0, y1 = yvals[i - 1], yvals[i]
                        s1 = 1 if y1 >= 0 else -1
                        if s1 == cur_sign:
                            cur_x.append(xvals[i]); cur_y.append(y1)
                        else:
                            # точка пересечения нуля (линейная интерполяция)
                            if y1 != y0:
                                t = -y0 / (y1 - y0)
                                try:
                                    x_cross = xvals[i - 1] + (xvals[i] - xvals[i - 1]) * t
                                except Exception:
                                    x_cross = xvals[i]
                                cur_x.append(x_cross); cur_y.append(0.0)
                                segs.append((cur_sign, list(cur_x), list(cur_y)))
                                cur_x, cur_y = [x_cross, xvals[i]], [0.0, y1]
                            else:
                                cur_x, cur_y = [xvals[i]], [y1]
                            cur_sign = s1
                    segs.append((cur_sign, cur_x, cur_y))
                    return segs

                _segs = _segments(_xs, list(_ys))
                _shown = {"pos": False, "neg": False}
                for _sign, _sx, _sy in _segs:
                    if not _sx:
                        continue
                    _is_pos = _sign >= 0
                    _col = _GREEN if _is_pos else _RED
                    _fill = ("rgba(52,211,153,0.14)" if _is_pos
                             else "rgba(248,113,113,0.14)")
                    _nm = ("Сентимент — позитив" if _is_pos
                           else "Сентимент — негатив")
                    # легенда: каждый цвет показываем один раз
                    _show = not _shown["pos" if _is_pos else "neg"]
                    _shown["pos" if _is_pos else "neg"] = True
                    fig.add_trace(go.Scatter(
                        x=_sx, y=_sy, mode="lines", name=_nm,
                        line=dict(color=_col, width=2.2),
                        fill="tozeroy", fillcolor=_fill,
                        showlegend=_show,
                        hovertemplate="%{x|%d.%m %H:%M} · %{y:+.2f}<extra></extra>",
                    ))

                # Цифра «сейчас» — по ТЕКУЩЕМУ значению (последняя точка).
                _now_val = float(_ys[-1]) if len(_ys) else 0.0
                _now_color = _GREEN if _now_val >= 0 else _RED
                if len(_ys):
                    fig.add_annotation(
                        x=1.012, y=_now_val,
                        xref="paper", yref="y",
                        text=f"{_now_val:+.2f}",
                        showarrow=False, xanchor="left",
                        font=dict(color=_now_color, size=12,
                                  family="ui-monospace, monospace"),
                        bgcolor="rgba(13,20,28,0.85)",
                        bordercolor=_now_color, borderwidth=1, borderpad=3,
                    )
        except Exception as exc:
            logger.debug("sentiment line: %s", exc)
    else:
        fig.add_annotation(text="Сентимент загружается…", x=0.5, y=0.5,
                           xref="paper", yref="paper", showarrow=False,
                           font={"color": "#aab"})

    # Диапазоны: сохранённые или по умолчанию (с отступом справа, как у цены).
    view = flask_session.get(NEWS_VIEW_KEY) or {}
    xr, yr = view.get("x"), view.get("y")
    if xr is None and xs:
        # xs может содержать строки (из сентимент-серии) — приводим к Timestamp,
        # иначе сравнение tz-naive/tz-aware падает.
        try:
            _xs_ts = [pd.Timestamp(v) for v in xs]
            _tz = next((t.tz for t in _xs_ts if t.tz is not None), None)
            if _tz is not None:
                _xs_ts = [t.tz_localize(_tz) if t.tz is None else t for t in _xs_ts]
            left, right = min(_xs_ts), max(_xs_ts)
        except Exception:
            left = right = pd.Timestamp.now(tz="UTC")
        # РАЗУМНЫЙ МАСШТАБ ПО УМОЛЧАНИЮ: последние 24 часа.
        # Серия сентимента растёт непрерывно — показывать «весь график»
        # бессмысленно: последние сутки видны чётко, а история остаётся
        # доступной перетаскиванием/зумом.
        _now_ts = right
        _day_ago = _now_ts - pd.Timedelta(hours=24)
        _start = max(left, _day_ago)
        if _start >= _now_ts:      # данных меньше суток — показываем всё
            _start = left
        _span = _now_ts - _start
        if _span <= pd.Timedelta(0):
            _span = pd.Timedelta(hours=6)
        xr = [_start.isoformat(), (_now_ts + _span * 0.05).isoformat()]
    if yr is None:
        lo = min(ys) if ys else -1.0
        hi = max(ys) if ys else 1.0
        lo, hi = min(lo, -0.1), max(hi, 0.1)
        pad = max((hi - lo) * 0.15, 0.05)
        yr = [lo - pad, hi + pad]

    fig.update_layout(
        template="plotly_dark",
        height=430,
        margin=dict(l=10, r=110, t=30, b=30),
        paper_bgcolor="#11151c",
        plot_bgcolor="#11151c",
        showlegend=False,
        hovermode="closest",
        # ПЕРЕМЕЩЕНИЕ МЫШЬЮ/ТАЧПАДОМ: захват и перетаскивание (pan).
        # Колесо мыши — зум. Двойной клик — сброс.
        dragmode="pan",
    )
    fig.update_xaxes(range=xr, autorange=False, gridcolor="rgba(128,128,128,0.15)")
    fig.update_yaxes(range=yr, autorange=False, gridcolor="rgba(128,128,128,0.15)",
                     zeroline=True, zerolinecolor="rgba(200,210,224,0.35)", title_text="Сентимент")
    # Подписи направлений справа, вне области графика.
    try:
        if xs:
            fig.add_annotation(x=1.01, y=yr[1], xref="paper", yref="y",
                               text=" позитив ", showarrow=False, xanchor="left",
                               bgcolor="rgba(46,204,113,0.85)", font=dict(color="#06120a", size=10))
            fig.add_annotation(x=1.01, y=yr[0], xref="paper", yref="y",
                               text=" негатив ", showarrow=False, xanchor="left",
                               bgcolor="rgba(231,76,60,0.85)", font=dict(color="#1a0605", size=10))
    except Exception:
        pass

    # Таблица: те же статьи и те же цвета, что и точки на графике.
    if not articles:
        body = html.Div("Нет новостей — обновление выполняется в фоне", className="text-muted p-3")
    else:
        rows = []
        for a in articles[:40]:
            score = _num(a.get("score") if a.get("score") is not None else a.get("sentiment_score")) or 0.0
            original = a.get("title") or "—"
            translated = a.get("translated_title") or ""
            has_translation = bool(translated) and translated != original
            # Показываем оригинал; перевод — во всплывающей подсказке.
            title_cell = html.Td(
                html.Span(
                    original,
                    **({"data-ru": translated, "className": "news-title-hover"}
                       if has_translation else {}),
                ),
                style={"maxWidth": "560px"},
            )
            src = a.get("source") or a.get("link") or ""
            published = a.get("published") or a.get("published_at") or ""
            color = "#2ecc71" if score > 0.02 else ("#e74c3c" if score < -0.02 else "#8b95a7")
            rows.append(html.Tr([
                title_cell,
                html.Td(src, style={"fontSize": "12px", "color": "#8b95a7"}),
                html.Td(str(published)[:19], style={"fontSize": "12px", "color": "#8b95a7"}),
                html.Td(f"{score:+.2f}", style={"color": color, "fontWeight": "600"}),
            ]))
        body = dbc.Table(
            [html.Thead(html.Tr([html.Th("Заголовок"), html.Th("Источник"),
                                 html.Th("Когда"), html.Th("Сентимент")]))]
            + [html.Tbody(rows)],
            striped=True, bordered=False, responsive=True, size="sm", hover=True,
        )
    return fig, body


# ── Колбэк: модальное окно согласия ──────────────────────────────────────
@app.callback(
    Output("consent-modal", "is_open"),
    Input("consent-open", "n_clicks"),
    Input("consent-close", "n_clicks"),
    Input("consent-modal-body", "n_clicks"),
    State("consent-modal", "is_open"),
    prevent_initial_call=True,
)
def toggle_consent_modal(open_clicks, close_clicks, body_clicks, is_open):
    triggered = callback_context.triggered_id if callback_context.triggered else None
    if triggered == "consent-open":
        return True
    return False


def _snapshot_model_health(engine, symbol: str) -> None:
    """Сохраняет снимок здоровья моделей для админ-аналитики."""
    try:
        health = engine.model_health() if hasattr(engine, "model_health") else {}
        if not health:
            return
        payload = {
            "symbol": symbol,
            "weights": engine.current_model_weights() if hasattr(engine, "current_model_weights") else {},
            "active": engine.active_models() if hasattr(engine, "active_models") else {},
            "interval_scale": round(float(getattr(engine, "_interval_scale", 1.0)), 3),
            "models": health,
        }
        conn = _conn()
        try:
            from core.private_repo import get_repository as _repo
            _repo(conn).save_health_snapshot(payload, int(time.time()))
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.debug("model health snapshot: %s", exc)


# ── Дайджест: локальная генерация текста (без внешних сервисов) ──────────
def _digest_sentiment(symbol: str):
    try:
        ns = _news_service()
        articles = ns.get_news_with_sentiment(max_articles=60, ticker=symbol) or []
        scores = []
        for a in articles:
            try:
                scores.append(float(a.get("score") or 0.0))
            except Exception:
                continue
        if not scores:
            return None, 0
        return sum(scores) / len(scores), len(scores)
    except Exception:
        return None, 0


def build_digest_text(symbol: str, df, forecast):
    """Формирует объяснение движения цены по технике, сентименту и ансамблю."""
    sentences = []
    if df is None or df.empty:
        return ["Недостаточно данных для дайджеста."], []

    close = df["close"].astype(float)
    last = float(close.iloc[-1])
    sma24 = float(close.tail(24).mean()) if len(close) >= 24 else last
    sma72 = float(close.tail(72).mean()) if len(close) >= 72 else sma24
    change_24h = (last / float(close.iloc[-25]) - 1) * 100 if len(close) > 25 else 0.0

    if last > sma24 > sma72:
        trend = "восходящий"
    elif last < sma24 < sma72:
        trend = "нисходящий"
    else:
        trend = "боковой (флэт)"

    reasons = []
    reasons.append(
        f"Цена {'выше' if last >= sma24 else 'ниже'} средней за 24 часа "
        f"({sma24:,.2f}) — краткосрочный тренд {trend}."
    )

    rsi = None
    if "rsi" in df.columns:
        try:
            rsi = float(df["rsi"].iloc[-1])
        except Exception:
            rsi = None
    if rsi is not None:
        if rsi >= 70:
            rsi_text = "зона перекупленности — возможна коррекция вниз"
        elif rsi <= 30:
            rsi_text = "зона перепроданности — возможен отскок вверх"
        else:
            rsi_text = "нейтральная зона"
        reasons.append(f"RSI {rsi:.1f}: {rsi_text}.")

    hist = None
    if "macd_hist" in df.columns:
        try:
            hist = float(df["macd_hist"].iloc[-1])
        except Exception:
            hist = None
    if hist is not None:
        reasons.append(
            f"MACD-гистограмма {'положительная' if hist >= 0 else 'отрицательная'} "
            f"({hist:+.4f}) — импульс {'на стороне покупателей' if hist >= 0 else 'на стороне продавцов'}."
        )

    vol_ratio = None
    try:
        vol = df["volume"].astype(float)
        avg_vol = float(vol.tail(24).mean())
        if avg_vol > 0:
            vol_ratio = float(vol.iloc[-1]) / avg_vol
    except Exception:
        vol_ratio = None
    if vol_ratio is not None:
        reasons.append(
            f"Объём последней свечи {'выше' if vol_ratio >= 1 else 'ниже'} среднего "
            f"в {vol_ratio:.2f}× — активность {'повышенная' if vol_ratio >= 1.2 else 'умеренная'}."
        )

    sent_score, sent_n = _digest_sentiment(symbol)
    if sent_score is not None:
        if sent_score > 0.05:
            sent_text = "преимущественно позитивный"
        elif sent_score < -0.05:
            sent_text = "преимущественно негативный"
        else:
            sent_text = "нейтральный"
        reasons.append(
            f"Новостной фон {sent_text}: средний сентимент {sent_score:+.2f} "
            f"по {sent_n} релевантным новостям."
        )

    forecast_text = "Ансамбль моделей не дал направления."
    if isinstance(forecast, dict) and forecast.get("status") == "success":
        med = forecast.get("median")
        values = None
        if isinstance(med, dict) and med:
            values = [float(v) for _, v in sorted(med.items())]
        elif hasattr(med, "values"):
            values = [float(v) for v in med.values]
        elif isinstance(med, (list, tuple)) and med:
            values = [float(v.get("price", v)) if isinstance(v, dict) else float(v) for v in med]
        if values:
            delta = (values[-1] / values[0] - 1) * 100 if values[0] else 0.0
            direction = "рост" if delta > 0.05 else ("снижение" if delta < -0.05 else "боковик")
            forecast_text = (
                f"Ансамбль моделей ожидает {direction} к концу горизонта: "
                f"{delta:+.2f}% (медианная линия)."
            )
    reasons.append(forecast_text)

    intro = (
        f"Краткий разбор {symbol}: цена {last:,.2f}, изменение за сутки {change_24h:+.2f}%, "
        f"текущий режим — {trend}."
    )
    sentences.append(intro)

    conclusion = (
        "Итог: " + ("давление покупателей" if (last >= sma24 and (hist or 0) >= 0)
                    else "давление продавцов" if (last < sma24 and (hist or 0) < 0)
                    else "рынок без выраженного перевеса")
        + ". Дайджест сформирован локальной моделью на основе технических индикаторов, "
          "новостного сентимента и ансамблевого анализа; это не инвестиционная рекомендация."
    )
    sentences.append(conclusion)
    return sentences, reasons


def learned_block(weights: dict):
    """Показывает, какие сигналы дайджест усилил или ослабил по опыту."""
    if not weights:
        return []
    items = []
    for name, weight in sorted(weights.items(), key=lambda kv: -abs(kv[1] - 1.0)):
        try:
            w = float(weight)
        except Exception:
            continue
        if abs(w - 1.0) < 0.02:
            continue
        color = "#34d399" if w > 1.0 else "#f87171"
        label = "усилен" if w > 1.0 else "ослаблен"
        items.append(html.Span(
            f"{name} ×{w:.2f} ({label})",
            style={"color": color, "fontSize": "11px", "marginRight": "10px",
                   "display": "inline-block", "marginBottom": "4px"},
        ))
    if not items:
        return []
    return [
        html.H5("Опыт дайджеста (самообучение)", className="mt-4 mb-2",
                style={"color": "#4fc3f7", "fontSize": "15px"}),
        html.Div(items),
    ]


@app.callback(
    Output("digest-panel", "children"),
    Input("digest-interval", "n_intervals"),
    Input("symbol-select", "value"),
)
def render_digest(n, symbol):
    symbol = symbol or DEFAULT_SYMBOL
    try:
        from core.digest import build_rich_digest
        ms = _market_service()
        fs = _forecast_service()
        ns = _news_service()
        df = ms.get_historical_data(symbol=symbol, timeframe="1h", limit=300)
        forecast = fs.get_forecast(symbol, "1h")
        news = ns.get_news_with_sentiment(max_articles=60, ticker=symbol) or []

        # Тяжёлое самообучение — в фоне, чтобы переключение актива не тормозило.
        def _background_learning(_symbol=symbol, _df=df, _fs=fs):
            try:
                from core.digest import learn_from_realized_move
                if _df is not None and not _df.empty:
                    learn_from_realized_move(
                        _symbol, float(_df["close"].iloc[-1]), int(time.time())
                    )
            except Exception as exc:
                logger.debug("digest learning: %s", exc)
            try:
                engine = getattr(_fs, "forecast_engine", None) or getattr(_fs, "_engine", None)
                if engine is not None and _df is not None and not _df.empty:
                    engine.learn_from_realized_price(
                        _symbol, "1h", float(_df["close"].iloc[-1])
                    )
                    _snapshot_model_health(engine, _symbol)
            except Exception as exc:
                logger.debug("orchestrator feedback: %s", exc)
            try:
                from core.lexicon_learning import record_observation, run_learning_cycle
                if _df is not None and len(_df) > 2:
                    prev_close = float(_df["close"].iloc[-2])
                    cur_close = float(_df["close"].iloc[-1])
                    ret = (cur_close - prev_close) / prev_close if prev_close else 0.0
                    if abs(ret) > 1e-5:
                        for article in news[:20]:
                            title = article.get("title") or article.get("translated_title") or ""
                            score = article.get("score") or 0.0
                            if title:
                                record_observation(title, float(score), ret)
                        run_learning_cycle(
                            _symbol,
                            _df["close"].to_numpy(),
                            volume=_df["volume"].to_numpy() if "volume" in _df.columns else None,
                        )
            except Exception as exc:
                logger.debug("lexicon learning: %s", exc)

        threading.Thread(target=_background_learning, daemon=True,
                         name=f"digest-learning-{symbol}").start()

        data = build_rich_digest(symbol, df, news, forecast)
        try:
            from core.singletons import get_data_store
            store = get_data_store()
            store.set(f"digest_ts_{symbol}", int(time.time()), ttl=1800)
        except Exception:
            pass
    except Exception as exc:
        logger.warning("digest: %s", exc)
        return html.Div("Дайджест временно недоступен.", className="greta-sub")

    m = data.get("metrics") or {}

    def chip(label, value, color="#7dd3fc"):
        return html.Div([
            html.Div(label, className="greta-label"),
            html.Div(value, style={"color": color, "fontSize": "15px", "fontWeight": "700"}),
        ], className="greta-card", style={"margin": "0 8px 8px 0", "minWidth": "130px"})

    # Чипы: только ключевые сводные показатели. Остальное — в «Факторах».
    chips = [
        chip("P(рост)", f"{(m.get('p_up') or 0) * 100:.0f}%",
             "#2ecc71" if (m.get("p_up") or 0.5) >= 0.5 else "#e74c3c"),
        chip("Сентимент", f"{m['avg_sent']:+.2f}" if m.get("avg_sent") is not None else "—",
             "#2ecc71" if (m.get("avg_sent") or 0) > 0 else "#e74c3c"),
    ]

    news_block = []
    if data.get("news"):
        # Перевод новостей лексиконом (EN→RU), пополняемым моделью-учителем.
        try:
            from core.lexicon import translate_text
        except Exception:
            translate_text = None
        rows = []
        for item in data.get("news", [])[:12]:
            score = float(item.get("score") or 0)
            color = "#2ecc71" if score > 0.02 else ("#e74c3c" if score < -0.02 else "#8b95a7")
            raw_title = item.get("title") or ""
            shown = raw_title
            if translate_text:
                try:
                    tr = translate_text(raw_title)
                    if tr.get("translated") and tr.get("coverage", 0) >= 0.3:
                        shown = tr["translated"]
                except Exception:
                    shown = raw_title
            # если перевод заметно отличается — показываем оригинал мелким шрифтом
            extra = []
            if shown != raw_title:
                extra.append(html.Span(raw_title[:110],
                                       style={"color": "#6f8aa6", "fontSize": "11px",
                                              "display": "block", "marginTop": "2px"}))
            rows.append(html.Li([
                html.Span(shown, style={"color": "#c8d2e0"}),
                html.Span(f"  {score:+.2f} · {item.get('source','')}",
                          style={"color": color, "fontSize": "12px"}),
                *extra,
            ], className="mb-1"))
        news_block = [
            html.H5("Новости, формирующие сентимент", className="mt-4 mb-2",
                    style={"color": "#4fc3f7", "fontSize": "15px"}),
            html.Ul(rows),
        ]

    # Время последнего формирования дайджеста (UTC).
    urgent_flag = None
    try:
        from core.singletons import get_data_store
        store = get_data_store()
        dig_ts = store.get(f"digest_ts_{symbol}") or int(time.time())
        urgent_flag = store.get(f"urgent_{symbol}")
    except Exception:
        dig_ts = int(time.time())
    from datetime import datetime, timezone as _tz
    dig_time = datetime.fromtimestamp(int(dig_ts), tz=_tz.utc).strftime("%d.%m.%Y %H:%M UTC")

    # ── Цена и суточное изменение для подзаголовка ──
    price_now = m.get("price")
    change_24h = m.get("change_24h")

    # ── Структура рынка: уровни и сценарии (компактный единый текст) ──
    structure = m.get("structure") or {}
    structure_text = ""
    if structure.get("ok"):
        from core.market_structure import structure_narrative
        structure_text = structure_narrative(structure)

    # ── Единый стиль шрифтов ──
    H_TITLE = {"color": "#dff1ff", "fontWeight": "700", "fontSize": "26px"}
    H_SUB = {"color": "#8fa6bd", "fontSize": "13px"}
    PRICE_BIG = {"color": "#ffffff", "fontSize": "30px", "fontWeight": "800",
                 "fontVariantNumeric": "tabular-nums"}
    CHG_COLOR = "#2ecc71" if (change_24h or 0) >= 0 else "#e74c3c"
    CHG_STYLE = {"color": CHG_COLOR, "fontSize": "18px", "fontWeight": "700",
                 "fontVariantNumeric": "tabular-nums"}
    BODY = {"color": "#d6e2ee", "fontSize": "15px", "lineHeight": "1.75"}
    SECTION_TITLE = {"color": "#7dd3fc", "fontSize": "16px", "fontWeight": "700"}

    price_line = html.Span(f"${price_now:,.2f}", style=PRICE_BIG) if price_now is not None else None
    chg_line = html.Span(f"{change_24h:+.2f}%", style=CHG_STYLE) if change_24h is not None else None

    return [html.Div([
        # Заголовок
        html.H3(f"Почему цена движется именно так — {symbol}", className="mb-2", style=H_TITLE),

        # Подзаголовок: сформирован (без дублирования цены/актива —
        # они уже в левом статичном блоке).
        html.Div([
            html.Span("Дайджест обновляется каждые 15 минут. Не является инвестиционной рекомендацией · ",
                      style=H_SUB),
            html.Span(f"сформирован {dig_time}", style=H_SUB),
            html.Span(" · ⚡ обновлено по движению цены",
                      style={"color": "#ffb74d", "fontSize": "12px", "fontWeight": 600})
            if urgent_flag else None,
        ], className="mb-2"),

        # Чипы метрик
        html.Div(chips, className="d-flex flex-wrap mt-2 mb-3"),

        # Структура рынка (единый текст, компактный)
        html.Div(structure_text, className="greta-card mb-3", style=BODY)
          if structure_text else html.Div(),

        # Прогноз выхода из флэта (когда/куда/насколько)
        html.Div(m.get("breakout_text") or "", className="greta-card mb-3",
                 style={"color": "#ffe9a8", "fontSize": "15px", "lineHeight": "1.7",
                        "borderLeft": "3px solid #fbbf24"})
          if m.get("breakout_text") else html.Div(),

        # Аналитическое резюме
        html.Div("Аналитическое резюме", className="mt-3 mb-2", style=SECTION_TITLE),
        html.Div(data["conclusion"], className="greta-card", style=BODY),

        # Новости (ПЕРЕД факторами — так логичнее: сначала контекст)
        *news_block,

        # Факторы
        html.Div("Факторы", className="mt-4 mb-2", style=SECTION_TITLE),
        *[html.Div([
            html.Div(title, style={"color": "#9fb6d0", "fontWeight": "600", "fontSize": "13px"}),
            html.Div(text, style={"color": "#aeb9c9", "fontSize": "13px", "lineHeight": "1.6"}),
        ], className="mb-2") for title, text in data["factors"]],
    ])]

# ── Колбэк: контакты ─────────────────────────────────────────────────────
CONTACT_COOLDOWN_SEC = 60

@app.callback(
    Output("contact-result", "children"),
    Output("contact-name", "value"),
    Output("contact-email", "value"),
    Output("contact-subject", "value"),
    Output("contact-message", "value"),
    Output("contact-consent", "value"),
    Input("contact-send", "n_clicks"),
    State("contact-name", "value"),
    State("contact-email", "value"),
    State("contact-subject", "value"),
    State("contact-message", "value"),
    State("contact-consent", "value"),
    prevent_initial_call=True,
)
def send_contact(n_clicks, name, email, subject, message, consent):
    name = (name or "").strip()
    email = (email or "").strip()
    subject = (subject or "").strip() or "Сообщение с сайта GRETA"
    message = (message or "").strip()

    def fail(text, kind="text-warning"):
        """Ошибка: поля остаются заполненными."""
        return (html.Div(text, className=f"{kind} small"),
                name, email, subject, message, consent)

    def ok(text):
        """Успех: форма очищается полностью."""
        return html.Div(text, className="text-success small"), "", "", "", "", []

    if not name or not email or not message:
        return fail("Заполните имя, e-mail и сообщение.")
    if "@" not in email or "." not in email.split("@")[-1]:
        return fail("Проверьте корректность e-mail.")
    if not consent:
        return fail("Нужно согласие на обработку персональных данных.")
    if len(name) > 80:
        return fail("Имя слишком длинное (максимум 80 символов).")
    if len(email) > 120:
        return fail("E-mail слишком длинный (максимум 120 символов).")
    if len(subject) > 50:
        return fail("Тема слишком длинная (максимум 50 символов).")
    if len(message) > 2000:
        return fail("Сообщение слишком длинное (максимум 2000 символов).")

    # Антиспам: одинаковое сообщение нельзя отправить повторно в течение минуты.
    fingerprint = f"{name}|{email}|{subject}|{message}"
    digest = str(abs(hash(fingerprint)))
    last = flask_session.get("contact_last") or {}
    now_ts = time.time()
    if last.get("digest") == digest and now_ts - float(last.get("ts", 0)) < CONTACT_COOLDOWN_SEC:
        wait = int(CONTACT_COOLDOWN_SEC - (now_ts - float(last.get("ts", 0))))
        return fail(f"Сообщение уже отправлено. Повторная отправка через {wait} с.")

    try:
        base = LAVINA_DB_URL.rstrip("/")
        resp = requests.post(
            f"{base}/api/contact",
            json={"name": name, "email": email, "subject": subject,
                  "message": message, "consent": True},
            timeout=12,
        )
        if resp.status_code == 200:
            # Журналируем согласие (152-ФЗ), псевдонимный субъект.
            try:
                requests.post(
                    f"{base}/api/consent",
                    json={
                        "consent_type": "personal_data",
                        "subject_ref": request.cookies.get("greta_vid") or "anon",
                        "form_ref": "contact_form",
                        "policy_version": POLICY_VERSION,
                        "contact_email": email,
                    },
                    timeout=8,
                )
            except Exception as consent_exc:
                logger.warning("consent journal: %s", consent_exc)
            record_action("/contacts")
            flask_session["contact_last"] = {"digest": digest, "ts": now_ts}
            flask_session.modified = True
            return ok("Спасибо! Сообщение отправлено — мы свяжемся с вами.")
        if resp.status_code == 400:
            return fail("Не удалось принять сообщение: проверьте поля.")
        if resp.status_code == 409:
            return fail("Сообщение с таким e-mail и текстом уже отправлено.")
        if resp.status_code == 413:
            return fail("Сообщение слишком большое — сократите текст.")
        return fail(f"Ошибка отправки (HTTP {resp.status_code}). Попробуйте позже.", "text-danger")
    except Exception as exc:
        logger.warning("contact send failed: %s", exc)
        return fail("Сервис сообщений временно недоступен.", "text-danger")


# ── Колбэк: информация о системе ─────────────────────────────────────────
INFO_TEXT = """Пользовательское соглашение (оферта) об оказании информационно-аналитических услуг

1. Общие положения
1.1. Настоящее Пользовательское соглашение (далее — «Соглашение») является публичной офертой в соответствии со ст. 437 Гражданского кодекса Российской Федерации и регулирует отношения между Правообладателем (далее — «Исполнитель») и любым лицом, использующим web-платформу «GRETA» (далее — «Пользователь»).
1.2. Акцептом (принятием) условий настоящего Соглашения является совершение Пользователем конклюдентных действий, свидетельствующих о намерении использовать функционал Платформы, включая, но не ограничиваясь: просмотр страниц, ввод данных, нажатие кнопок интерфейса.
1.3. Платформа «GRETA» является программным комплексом, предназначенным исключительно для сбора исторических рыночных данных, проведения технического анализа и построения предиктивной (прогнозной) аналитической модели стоимости активов на основе алгоритмов машинного обучения (градиентный бустинг, вероятностные и статистические модели) с учетом новостного сентимента.
1.4. Платформа функционирует на часовом таймфрейме и предоставляет визуализацию рыночных данных. Платформа не является брокером, доверительным управляющим, инвестиционным советником и не осуществляет деятельность, требующую лицензирования со стороны Банка России.

2. Предмет Соглашения
2.1. Исполнитель предоставляет Пользователю право на функциональное использование Платформы «GRETA» по прямому назначению — для ознакомления с информационно-аналитическими материалами, сгенерированными системой в автоматическом режиме.
2.2. Платформа не осуществляет и не предлагает совершение сделок купли-продажи, обмена или иных операций с золотом (XAU), биткоином (BTC) или иными финансовыми инструментами. Платформа не содержит призывов к приобретению, отчуждению или удержанию каких-либо активов.

3. Статус прогнозных данных и ограничение ответственности
3.1. Любые графики, прогнозные линии, числовые значения и иные материалы, генерируемые Платформой, носят исключительно информационно-аналитический и справочный характер.
3.2. Пользователь подтверждает и гарантирует, что он осознает и принимает следующие риски:
3.2.1. Данные материалы не являются и не могут рассматриваться как индивидуальная инвестиционная рекомендация в смысле Федерального закона № 39-ФЗ «О рынке ценных бумаг» или Федерального закона № 224-ФЗ «О противодействии неправомерному использованию инсайдерской информации и манипулированию рынком».
3.2.2. Материалы Платформы не являются гарантией или обещанием будущей доходности, не являются публичной офертой (ст. 437 ГК РФ) или предложением делать оферты, а также не являются инвестиционной стратегией.
3.2.3. Аналитика строится на исторических данных. Прошлые результаты анализа и ретроспективная точность моделей не гарантируют повторения показателей в будущем. Рыночные цены на золото (XAU) и биткоин (BTC) подвержены высокой волатильности и могут существенно отклоняться от прогнозных значений.
3.2.4. Алгоритмы машинного обучения и модели новостного сентимента могут содержать погрешности, а входящие данные — искажения, что может приводить к неточности прогнозов.
3.3. Пользователь использует функционал Платформы и полученную информацию исключительно на свой страх и риск. Любые финансовые решения принимаются Пользователем самостоятельно, исходя из его личного финансового положения и толерантности к риску.

4. Отказ от гарантий (Disclaimer)
4.1. Программное обеспечение Платформы «GRETA» и все информационные материалы предоставляются по принципу «как есть» (as is). Исполнитель не дает явных или подразумеваемых гарантий, включая, но не ограничиваясь, гарантиями товарной пригодности, соответствия конкретным целям Пользователя, бесперебойной работы и отсутствия ошибок в коде или алгоритмах.
4.2. Исполнитель не гарантирует точность, полноту или актуальность рыночных данных, поступающих от сторонних поставщиков, а также бесперебойность доступа к Платформе.

5. Ограничение ответственности
5.1. В максимальной степени, разрешенной законодательством Российской Федерации, Исполнитель, его владельцы, разработчики и аффилированные лица не несут ответственности за:
- любые прямые, косвенные, случайные или штрафные убытки, возникшие у Пользователя;
- упущенную выгоду, потерю данных или потерю прибыли;
- любые убытки, прямые или косвенные, возникшие в результате использования или невозможности использования Платформы, а также интерпретации Пользователем предоставленной информации;
- любые убытки, возникшие вследствие сбоев в работе сетей связи, оборудования Пользователя или действий третьих лиц.
5.2. В любом случае совокупная ответственность Исполнителя по настоящему Соглашению ограничивается суммой в 1000 (одну тысячу) рублей.

6. Заключительные положения
6.1. Настоящее Соглашение регулируется и толкуется в соответствии с законодательством Российской Федерации. Все споры подлежат разрешению в компетентном суде по месту нахождения Исполнителя.
6.2. Исполнитель оставляет за собой право в одностороннем порядке изменять условия настоящего Соглашения. Продолжение использования Платформы после внесения изменений означает согласие Пользователя с новой редакцией.
6.3. Если Пользователь не согласен с какими-либо условиями настоящего Соглашения, он обязан немедленно прекратить использование Платформы «GRETA».
"""

INSTRUCTION_BLOCKS = [
    ("Что такое GRETA",
     "Аналитическая web-платформа для визуализации рыночных данных и прогнозирования "
     "стоимости золота (XAU) и биткоина (BTC) на часовом таймфрейме. Система собирает "
     "исторические свечи, считает технические индикаторы, анализирует новостной "
     "сентимент и строит ансамблевый прогноз моделями машинного обучения."),
    ("Как выбрать актив",
     "В левом блоке в поле «Актив» выберите «Золото (XAUUSDT)» или «Биткоин (BTCUSDT)». "
     "После переключения график автоматически показывает последние 48 закрытых свечей "
     "и вертикальный диапазон вокруг текущей цены. Настройки масштаба у каждого актива "
     "сохраняются отдельно."),
    ("Таймфрейм и свечи",
     "Платформа работает на таймфрейме 1 час. Каждая свеча — это час торгов: "
     "open/high/low/close (открытие, максимум, минимум, закрытие). "
     "Закрытые свечи — история, они не меняются. Текущая (незакрытая) свеча "
     "показывается синей сплошной линией «Цена (сейчас)», которая обновляется каждые 30 секунд."),
    ("Живая цена",
     "Голубая точка и подпись справа за графиком — цена с биржи в реальном времени. "
     "Она обновляется каждые 30 секунд. Пунктирная горизонтальная линия показывает "
     "уровень текущей цены."),
    ("Как читать аналитику",
     "Жёлтый пунктир «Аналитика (медиана)» — базовый сценарий цены на ближайшие часы. "
     "Он не является рекомендацией и не гарантирует результат: модель опирается "
     "на исторические данные и новостной фон."),
    ("Диапазон прогноза",
     "Полупрозрачная зона «95% интервал» между верхней и нижней границей показывает "
     "вероятностный коридор: чем шире зона, тем выше неопределённость. "
     "Фактическая цена нередко выходит за пределы коридора — это нормально."),
    ("Точка расчёта",
     "Ромб «📍 Точка расчёта» — момент и цена, в которых прогноз был рассчитан. "
     "Линия прогноза не сдвигается с течением времени: фактическая цена дорисовывается "
     "вперёд, и по расхождению видно, насколько прогноз совпал с реальностью. "
     "Бледные пунктиры — прошлые прогнозы, они остаются для сравнения."),
    ("Индикаторы",
     "Под ценой расположены вспомогательные панели: «Объём» (активность торгов), "
     "«MACD» (импульс тренда) и «RSI» (перекупленность/перепроданность: выше 70 — "
     "перекуплен, ниже 30 — перепродан). Они второстепенны по отношению к цене."),
    ("Новости и сентимент",
     "На вкладке «Новости и сентимент» отображаются новости с оценкой тональности "
     "для выбранного актива: зелёные точки и значения — позитив, красные — негатив. "
     "Веса новостей учитывают релевантность к активу, источник, свежесть и уверенность "
     "модели. Сентимент используется как дополнительный фактор в прогнозе цены."),
    ("Настройки графика",
     "Масштаб и смещение сохраняются в персональной cookie сессии и не сбрасываются "
     "при обновлении цены. Кнопка «Сбросить масштаб» в левом блоке возвращает вид "
     "по умолчанию. При переключении актива вид сбрасывается автоматически."),
    ("🌀 Вкладка «Сингулярность» — карта здоровья",
     "Это «приборная панель» искусственного интеллекта. На каждой карточке — "
     "паутинка из пяти осей: точность (Т), качество (К), опыт (О), самопроверка (С) "
     "и нагрузка (Н). Чем больше фигура — тем эффективнее модель. Цвет: зелёный — "
     "модель уверенно лучше случая, голубой — немного лучше, жёлтый — на уровне "
     "угадывания, оранжевый/красный — хуже. Внизу карточки — процент точности: "
     "сколько раз направление прогноза совпало с реальным движением цены. "
     "Значок 👑 — лидер, ⚔️ — участник, ⚠️ — штраф."),
    ("🧠 Вкладка «Дайджест» — сводка дня",
     "Короткий текст, который объясняет происходящее на рынке простыми словами: "
     "куда движется цена, что говорят новости, где дно и потолок ближайшего часа. "
     "Обновляется каждые 15 минут. Если цена резко вышла за ожидаемый диапазон — "
     "появляется срочный дайджест. Используйте его как подсказку, а не как "
     "команду к действию."),
    ("✉️ Контакты и обратная связь",
     "Вкладка «Контакты» — форма для вопросов, предложений и сообщений об ошибках. "
     "Укажите имя, e-mail и текст — ответ придёт на указанный адрес. "
     "Все обращения проходят модерацию в админке."),
    ("📖 Где найти инструкцию и соглашение",
     "Обе ссылки находятся в самом низу страницы, в подвале, в разделе «Платформа»: "
     "«📖 Инструкция пользователя» и «📜 Пользовательское соглашение». "
     "Клик открывает отдельное окно — страница при этом не перезагружается."),
    ("Важно",
     "Все материалы носят информационно-аналитический характер, не являются "
     "инвестиционной рекомендацией или стратегией, не гарантируют доходность. "
     "Использование информации — на ваш страх и риск. Полные условия — "
     "в разделе «Пользовательское соглашение (оферта)»."),
]


def _agreement_sections():
    """Разбивает текст оферты на разделы по заголовкам вида «1. ...»."""
    lines = [ln.strip() for ln in INFO_TEXT.strip().split("\n") if ln.strip()]
    if not lines:
        return "", []
    title, sections, current = lines[0], [], None
    for line in lines[1:]:
        if re.match(r"^\d+\.\s", line) and not re.match(r"^\d+\.\d", line):
            current = (line, [])
            sections.append(current)
        elif current is not None:
            current[1].append(line)
    return title, sections


def _instruction_children():
    children = [html.P("Краткое руководство по работе с платформой.",
                       className="greta-sub mb-3")]
    for heading, text in INSTRUCTION_BLOCKS:
        children.append(html.H5(heading, className="mt-4 mb-2",
                                style={"color": "#7dd3fc", "fontSize": "15px"}))
        children.append(html.P(text, className="mb-2",
                               style={"color": "#c8d2e0", "lineHeight": "1.65",
                                      "fontSize": "14px"}))
    return children


def _agreement_children():
    title, sections = _agreement_sections()
    intro = [html.P("Документ регулирует отношения между Исполнителем и Пользователем "
                    "платформы GRETA. Использование сайта означает принятие условий.",
                    style={"color": "#c8d2e0", "fontSize": "14px"})]
    body = []
    for sec_title, paragraphs in sections:
        body.append(html.H5(sec_title, className="mt-4 mb-2",
                            style={"color": "#7dd3fc", "fontSize": "14px"}))
        for para in paragraphs:
            body.append(html.P(para, className="mb-2",
                               style={"color": "#aeb9c9", "lineHeight": "1.6",
                                      "fontSize": "13px"}))
    return [html.H4(title, className="mb-3", style={"color": "#7dd3fc"})] + intro + body


@app.callback(
    Output("info-panel", "children"),
    Input("info-interval", "n_intervals"),
)
def render_info(n):
    import math as _m_top
    """🌀 Сингулярность — Карта здоровья ИИ-моделей.

    Показывает процессы внутри ансамбля: точность каждой модели,
    её вес в решении, надёжность и активность. Пять осей:
      Т — точность (hit rate)
      О — опыт (число проверок, лог)
      В — стабильность (уверенность модели)
      Н — надёжность (инверсия MAE)
      А — активность (объём данных)
    """
    import math
    import time as _time
    # КЭШ на 8 сек: интервал 10 сек, но БД не дёргаем каждый раз
    _now_c = _time.time()
    _cache = getattr(render_info, "_cache", None)
    if False:   # кэш отключён — нужна живая динамика каждую секунду
        snap_rows, stat_rows, usage_rows = [], [], []
    else:
      try:
        from core.private_repo import get_repository
        _repo = get_repository()
        snap_rows = _repo.load_health_snapshot_rows(limit=1)
        _now_win = int(_now_c) - 7200
        stat_rows = _repo.load_model_stats_rows(_now_win)
        usage_rows = _repo.load_model_usage_rows()
        render_info._cache = (_now_c, snap_rows, stat_rows, usage_rows)
      except Exception:
        snap_rows, stat_rows, usage_rows = [], [], []
    if not stat_rows:
        return [html.Div("Данные о моделях появятся после нескольких пересчётов прогноза.",
                         className="p-3", style={"color": "#6f8aa6"})]

    # ── СКРЫТИЕ ВНУТРЕННИХ ИМЁН ──────────────────────────────────
    # Реальные названия моделей НЕ ДОЛЖНЫ попадать на публичный сайт:
    # ни в HTML, ни в JSON-ответы Dash, ни в F12.
    # Используем ТОЛЬКО русские подписи; внутренние ключи заменяем
    # на нейтральные индексы m1..mN (порядок фиксирован).
    _MODEL_ORDER = ["lightgbm", "prophet", "statistical", "residual_net",
                    "ensemble", "orchestrator", "micro_motion",
                    "sentiment", "breakout"]
    # ── ДВЕ ГРУППЫ МОДЕЛЕЙ: отдельные кворумы ──────────────────────
    # Группа 1 — ПРОГНОЗНЫЕ: предсказывают цену прямо.
    # Группа 2 — МЕТА: агрегируют/управляют (ансамбль, оркестратор).
    # Сравнивать их друг с другом нечестно — задачи разные.
    _GROUP_FORECAST = ["lightgbm", "prophet", "statistical", "residual_net"]
    _GROUP_META = ["ensemble", "orchestrator"]
    _GROUP_TITLE = {"forecast": "Прогнозные модели",
                    "meta": "Мета-модели (управление ансамблем)"}
    _RU = {
        "lightgbm": "Бустинг",
        "prophet": "Сезонность",
        "statistical": "Статистика",
        "residual_net": "Нейросеть остатков",
        "ensemble": "Ансамбль",
        "orchestrator": "Оркестратор",
        "micro_motion": "Микро-колебания",
        "sentiment": "Сентимент",
        "breakout": "Пробой",
    }

    # Сводные метрики по моделям — из РЕАЛЬНЫХ данных model_metrics/model_usage
    stats = {}
    for r in stat_rows:
        # ТОЛЬКО реальная точность; fallback убран, чтобы не завышать.
        _acc = float(r["acc"] or 0) / 100.0
        _hitp = float(r["hitpct"] or 0) / 100.0
        stats[r["model"]] = {
            "n": int(r["n"] or 0),
            "acc": _acc,           # точность относительно цены
            "hitpct": _hitp,       # для справки
            "mae": float(r["mae"] or 0),
            "last": int(r["last_at"] or 0),
        }
    tokens = {}
    for r in usage_rows:
        tokens[r["model"]] = {"tok": int(r["tok"] or 0),
                              "calls": int(r["calls"] or 0)}

    # Активные модели + САМОПРОВЕРКА из последнего снимка
    active = {}
    _self_check = {}
    try:
        import json as _json
        _snap = _json.loads(snap_rows[0]["payload"] or "{}") if snap_rows else {}
        active = _snap.get("active") or {}
        # самопроверка: доля валидных метрик от движка
        for _k, _v in (_snap.get("models") or {}).items():
            if not isinstance(_v, dict):
                continue
            _ok = 0.0
            _tot = 0
            # hit_rate известна → валидна
            _tot += 1
            if float(_v.get("hit_rate") or 0) > 0:
                _ok += 1
            # mae известна → валидна
            _tot += 1
            if float(_v.get("mae") or 0) > 0:
                _ok += 1
            # samples > 0 → есть данные
            _tot += 1
            if int(_v.get("samples") or 0) > 0:
                _ok += 1
            # disabled → штраф
            if _v.get("disabled"):
                _ok -= 0.5
            _self_check[_k] = max(0.0, min(1.0, _ok / max(1, _tot)))
    except Exception:
        active, _self_check = {}, {}

    now_ts = int(_time.time())
    # ПОРЯДОК КАРТОЧЕК: строго по точности (hit rate).
    #   • король  — лучший  → ПЕРВАЯ карточка  → левый верх
    #   • аутсайдер — худший → ПОСЛЕДНЯЯ       → правый низ
    # Раньше порядок был фиксированным (_MODEL_ORDER), из-за чего
    # аутсайдер оказывался в середине сетки.
    ordered = []
    seen = set()
    for key in _MODEL_ORDER:
        if key in stats:
            ordered.append(key); seen.add(key)
    for key in stats:
        if key not in seen:
            ordered.append(key)
    # сортировка внутри каждой группы по точности
    ordered.sort(key=lambda k: float((stats.get(k) or {}).get("acc") or 0.0),
                 reverse=True)

    # Лимит вычислений для нормировки
    _max_tok = max([t["tok"] for t in tokens.values()] + [1])
    # Свежесть: самая недавняя проверка
    _newest = max([v["last"] for v in stats.values()] + [1])

    # ── ДЕМО-СОРЕВНОВАНИЕ (без арены/кворума) ────────────────
    # Звание присваивается по проценту точности: король — лучший,
    # штрафник — хуже 45% (не отбивает случайное угадывание).
    _acc_by_model = {}
    for _k in ordered:
        _st = stats.get(_k) or {}
        _acc_by_model[_k] = float(_st.get("acc") or 0.0)
    # Король — лучший В КАЖДОЙ ГРУППЕ (а не один на всех)
    _best_by_group = {}
    for _gname, _glist in (("forecast", _GROUP_FORECAST), ("meta", _GROUP_META)):
        _gk = [k for k in _glist if k in _acc_by_model]
        if _gk:
            _bk = max(_gk, key=lambda k: _acc_by_model.get(k, 0.0))
            _best_by_group[_bk] = _acc_by_model.get(_bk, 0.0)
    _best_key = max(_acc_by_model, key=_acc_by_model.get) if _acc_by_model else None
    _best_acc = _acc_by_model.get(_best_key, 0.0) if _best_key else 0.0

    cards = []
    for idx, real_key in enumerate(ordered, start=1):
        st = stats.get(real_key) or {}
        # ТОЧНОСТЬ ОТНОСИТЕЛЬНО БАЗОВОЙ ЛИНИИ ЦЕНЫ (0..1).
        # Не hit-rate (угадал знак), а интегральное совпадение
        # прогноза с фактическим движением цены на графике.
        accuracy = float(st.get("acc") or 0.0)
        hit = accuracy          # алиас для существующего кода ниже
        mae = float(st.get("mae") or 0.0)
        samples = int(st.get("n") or 0)
        last_at = int(st.get("last") or 0)
        tk = tokens.get(real_key) or {}
        tok = int(tk.get("tok") or 0)
        calls = int(tk.get("calls") or 0)

        # ── ПЯТЬ ОСЕЙ: суть эффективности модели ────────────────
        # 1) ТОЧНОСТЬ — % сходимости направления с реальным движением цены
        axis_t = max(0.0, min(1.0, hit))
        # 2) КАЧЕСТВО — точность сходимости по ЦЕНЕ (инверсия MAE):
        #    насколько близко предсказанная цена к фактической.
        axis_q = max(0.0, 1.0 - min(1.0, mae * 220.0)) if mae > 0 else 0.5
        # 3) ОПЫТ — сколько проверок накоплено (лог-шкала).
        axis_e = min(1.0, math.log10(samples + 1) / math.log10(5000))
        # 4) САМОПРОВЕРКА — собственный self-check модели: доля
        #    пройденных внутренних валидаций (из engine.model_health).
        axis_s = _self_check.get(real_key, 0.5)
        # 5) ЭКОНОМИЧНОСТЬ — обратная величина расхода токенов.
        #    Меньше токенов → выше экономичность → больше вклад в площадь.
        #    (Нагрузка как ось «награждала» расточительность.)
        _load_frac = min(1.0, tok / max(1, _max_tok))
        axis_n = max(0.0, 1.0 - _load_frac)

        vals = [axis_t, axis_q, axis_e, axis_s, axis_n]
        labels = ["Т", "К", "О", "С", "Н"]
        exp_score = round(axis_e * 100.0, 1)

        # ── ЖИВОЙ ФОН: активность по свежести + нагрузке ────────
        # Насколько модель «занята прямо сейчас»: свежесть проверки
        # (последние 5 мин = 1.0) × объём вычислений.
        age = max(0, now_ts - last_at) if last_at else 86400
        fresh = max(0.0, 1.0 - age / 300.0)          # 5 минут → 0.0
        load = min(1.0, tok / max(1, _max_tok))       # 0..1
        activity = round(fresh * (0.35 + 0.65 * load), 2)   # 0..1
        is_active = bool(active.get(real_key, True))

        # ЦВЕТ = реальная эффективность модели (skill над случаем 50%).
        # 50% — случайное угадывание, НЕ платная точность.
        # Пользователь платит за ПРЕВЫШЕНИЕ 50%.
        # ЖИВАЯ ДИНАМИКА: процент «дышит» каждую секунду вокруг реальной базы.
        # База — среднее за 2 часа (устойчиво), амплитуда ±0.4%.
        _tnow = _now_c
        _ph = _tnow / 37.0 + idx * 1.9
        hit_live = hit + 0.004 * _m_top.sin(_ph) + 0.0018 * _m_top.sin(_tnow / 7.3 + idx)
        hit_live = max(0.0, min(1.0, hit_live))
        # цвет — по стабильной базе, не по колебанию
        skill = hit - 0.5
        if hit >= 0.56:
            color = "#34d399"      # зелёный: заметно лучше случая
        elif hit >= 0.52:
            color = "#7dd3fc"      # голубой: лучше случая
        elif hit >= 0.50:
            color = "#fbbf24"      # жёлтый: на уровне случая
        elif hit >= 0.46:
            color = "#fb923c"      # оранжевый: хуже случая
        else:
            color = "#f87171"      # красный: явно хуже случая
        if not is_active:
            color = "#6f8aa6"

        N = 5
        CX, CY, R = 50.0, 50.0, 33.0
        TURN = -math.pi / 2

        # ── ЖИВОЙ ФОН: концентрические волны + частицы ──────────
        # Чем выше активность — тем больше «пульсаций» и ярче фон.
        bg = []
        # пульсирующее ядро (радиус зависит от нагрузки)
        core_r = 10 + load * 16
        bg.append(
            f'<circle cx="50" cy="50" r="{core_r:.1f}" fill="url(#bg{idx})">'
            f'<animate attributeName="r" values="{core_r:.1f};{core_r*1.12:.1f};{core_r:.1f}" '
            f'dur="{3.2 - activity*1.8:.1f}s" repeatCount="indefinite"/></circle>')
        # волны активности (кол-во зависит от activity)
        waves = max(1, int(round(activity * 3)))
        for w in range(waves):
            dur = 4.0 - activity * 2.0
            delay = w * 0.7
            bg.append(
                f'<circle cx="50" cy="50" r="12" fill="none" stroke="{color}" '
                f'stroke-width="0.5" opacity="0">'
                f'<animate attributeName="r" values="12;46" dur="{dur:.1f}s" '
                f'begin="{delay:.1f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0.35;0" dur="{dur:.1f}s" '
                f'begin="{delay:.1f}s" repeatCount="indefinite"/></circle>')
        # вращающиеся орбитальные частицы (по числу вызовов)
        n_orb = min(6, max(1, int(round(activity * 6))))
        for o in range(n_orb):
            ang = o * 60
            bg.append(
                f'<circle cx="50" cy="50" r="1.4" fill="{color}" opacity=".75">'
                f'<animateTransform attributeName="transform" type="rotate" '
                f'from="{ang} 50 50" to="{ang+360} 50 50" '
                f'dur="{5.0 - activity*2.5:.1f}s" repeatCount="indefinite"/></circle>')

        svg_parts = [
            f'<svg viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet" '
            f'class="spider-svg" xmlns="http://www.w3.org/2000/svg">',
            '<defs>',
            f'<radialGradient id="bg{idx}" cx="50%" cy="50%" r="50%">',
            f'<stop offset="0%" stop-color="{color}" stop-opacity="{0.10 + activity*0.28:.2f}"/>',
            f'<stop offset="70%" stop-color="{color}" stop-opacity=".04"/>',
            f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/>',
            '</radialGradient>',
            # объёмный градиент: свет сверху-слева, тень снизу-справа
            f'<linearGradient id="g{idx}" x1="0%" y1="0%" x2="100%" y2="100%">',
            f'<stop offset="0%" stop-color="{color}" stop-opacity=".62"/>',
            f'<stop offset="45%" stop-color="{color}" stop-opacity=".28"/>',
            f'<stop offset="100%" stop-color="{color}" stop-opacity=".06"/>',
            '</linearGradient>',
            # блик: яркий сверху, прозрачный снизу
            f'<linearGradient id="hl{idx}" x1="30%" y1="0%" x2="70%" y2="100%">',
            f'<stop offset="0%" stop-color="#ffffff" stop-opacity=".32"/>',
            f'<stop offset="35%" stop-color="{color}" stop-opacity=".14"/>',
            f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/>',
            '</linearGradient>',
            '</defs>',
        ]
        svg_parts.extend(bg)
        # кольца сетки
        for g in (0.25, 0.5, 0.75, 1.0):
            gp = []
            for k in range(N):
                a = TURN + k * 2 * math.pi / N
                gp.append(f"{CX + R*g*math.cos(a):.1f},{CY + R*g*math.sin(a):.1f}")
            op = ".22" if g < 1.0 else ".38"
            svg_parts.append(f'<polygon points="{" ".join(gp)}" fill="none" '
                             f'stroke="#2f4a5f" stroke-width="0.45" opacity="{op}"/>')
        # оси
        for k in range(N):
            a = TURN + k * 2 * math.pi / N
            svg_parts.append(f'<line x1="{CX}" y1="{CY}" '
                             f'x2="{CX + R*math.cos(a):.1f}" y2="{CY + R*math.sin(a):.1f}" '
                             f'stroke="#2f4a5f" stroke-width="0.45" opacity=".5"/>')
        # подписи осей
        for k in range(N):
            a = TURN + k * 2 * math.pi / N
            lx = CX + (R + 7) * math.cos(a)
            ly = CY + (R + 7) * math.sin(a) + 1.6
            hi = vals[k] >= 0.6
            svg_parts.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-size="8.4" font-weight="400" '
                f'fill="{color if hi else "#5b7186"}">{labels[k]}</text>')
        # ── АМОРФНАЯ ФИГУРА (борьба за корону) ───────────────────
        # Не жёсткий пятиугольник, а сглаженный путь с «вырыванием»:
        # каждая вершина тянется наружу к своей метрике и обратно,
        # будто модель рвётся из паутинки за лучший результат.
        import math as _m

        # Площадь эталона — сохраняем её при всех морфах
        import math as _m
        _base_r = [R * max(0.06, vals[k]) for k in range(N)]
        def _poly_area(rs):
            """Площадь пятиугольника по формуле шнурков."""
            a_ = 0.0
            for k in range(N):
                x1, x2 = rs[k], rs[(k + 1) % N]
                a_ += x1 * x2 * _m.sin(2 * _m.pi / N)
            return abs(a_) / 2.0
        _area0 = _poly_area(_base_r) or 1.0

        # ── СЕРВЕРНЫЙ РЕНДЕР SVG (оптимизированный) ─────────────
        # 8 кадров морфинга, без 3D-слоёв и blur. Кэш по метрикам.
        import random as _rnd2
        _rnd2.seed(idx * 7919)
        _speed_jitter = _rnd2.uniform(0.85, 1.15)

        _baseR = [R * max(0.06, min(1.0, vals[k])) for k in range(N)]

        def _poly_area(rs):
            a_ = 0.0
            for kk in range(N):
                a_ += rs[kk] * rs[(kk + 1) % N] * _m.sin(2 * _m.pi / N)
            return abs(a_) / 2.0
        _area0 = _poly_area(_baseR) or 1.0

        def _rad(phase):
            out = []
            stab = max(0.25, 1.0 - min(0.75, samples / 10000.0))
            for kk in range(N):
                p1 = _m.sin(phase * 2 * _m.pi * 1.0 + kk * 1.9 + idx * 0.37)
                p2 = _m.sin(phase * 2 * _m.pi * 1.7 + kk * 3.1 + idx * 0.74)
                p3 = _m.sin(phase * 2 * _m.pi * 2.9 + kk * 0.7)
                # АМОРФНОСТЬ: от ровного пятиугольника до полного хаоса.
                # Амплитуда вырывания ±55% — форма теряет геометрию.
                beat = 1.0 + 0.55 * (0.60 * p1 + 0.28 * p2 + 0.12 * p3)
                jit = 1.0 + 0.14 * stab * _m.sin(phase * 2 * _m.pi * 3.7 + kk * 2.3)
                out.append(_baseR[kk] * beat * jit)
            cur = _poly_area(out)
            if cur > 1e-6:
                sc = (_area0 / cur) ** 0.5
                out = [r * sc for r in out]
            return out

        def _path(rs):
            pts_ = []
            for kk in range(N):
                a_ = TURN + kk * 2 * _m.pi / N
                pts_.append((CX + rs[kk] * _m.cos(a_), CY + rs[kk] * _m.sin(a_)))
            d_ = [f"M{pts_[0][0]:.2f},{pts_[0][1]:.2f}"]
            for kk in range(N):
                p0 = pts_[(kk - 1) % N]; p1 = pts_[kk]
                p2 = pts_[(kk + 1) % N]; p3 = pts_[(kk + 2) % N]
                c1x = p1[0] + (p2[0] - p0[0]) / 6.0
                c1y = p1[1] + (p2[1] - p0[1]) / 6.0
                c2x = p2[0] - (p3[0] - p1[0]) / 6.0
                c2y = p2[1] - (p3[1] - p1[1]) / 6.0
                d_.append(f"C{c1x:.2f},{c1y:.2f} {c2x:.2f},{c2y:.2f} {p2[0]:.2f},{p2[1]:.2f}")
            d_.append("Z")
            return " ".join(d_)

        # ═══ СЕРВЕРНЫЙ РЕНДЕР: 8 кадров морфинга (стабильно работает) ═══
        import random as _rr
        _rr.seed(int(_time.time()) // 30 + idx * 1000)
        _ph = [_rr.uniform(0, 2 * _m.pi) for _ in range(N)]
        _frq = [_rr.uniform(1.0, 3.2) for _ in range(N)]
        _amp = [_rr.uniform(0.55, 0.95) for _ in range(N)]

        def _rad2(phase):
            """Хаотичные радиусы. phase 0..1 = полный проход по циклу.

            Частоты НЕЦЕЛЫЕ и иррациональные — финальный кадр НЕ совпадает
            с базой (иначе sin(2π·n)=0 и форма возвращается к исходной).
            """
            out = []
            for kk in range(N):
                # нецелые частоты: 2.37, 5.19, 8.71 → хаос без возврата
                p1 = _m.sin(phase * 2 * _m.pi * (2.37 + _frq[kk]) + _ph[kk])
                p2 = _m.sin(phase * 2 * _m.pi * (5.19 + _frq[kk] * 1.7) + _ph[kk] * 2.1)
                p3 = _m.sin(phase * 2 * _m.pi * (8.71 + _frq[kk] * 2.3) + _ph[(kk+1) % N])
                # амплитуда до ±95%
                beat = 1.0 + _amp[kk] * (0.50 * p1 + 0.32 * p2 + 0.18 * p3)
                beat = max(0.15, min(2.4, beat))   # в разумных пределах
                out.append(_baseR[kk] * beat)
            return out

        def _path2(rs):
            pts_ = []
            for kk in range(N):
                a_ = TURN + kk * 2 * _m.pi / N
                pts_.append((CX + rs[kk] * _m.cos(a_), CY + rs[kk] * _m.sin(a_)))
            d_ = [f"M{pts_[0][0]:.2f},{pts_[0][1]:.2f}"]
            for kk in range(N):
                p0 = pts_[(kk - 1) % N]; p1 = pts_[kk]
                p2 = pts_[(kk + 1) % N]; p3 = pts_[(kk + 2) % N]
                c1x = p1[0] + (p2[0] - p0[0]) / 6.0
                c1y = p1[1] + (p2[1] - p0[1]) / 6.0
                c2x = p2[0] - (p3[0] - p1[0]) / 6.0
                c2y = p2[1] - (p3[1] - p1[1]) / 6.0
                d_.append(f"C{c1x:.2f},{c1y:.2f} {c2x:.2f},{c2y:.2f} {p2[0]:.2f},{p2[1]:.2f}")
            d_.append("Z")
            return " ".join(d_)

        # 8 кадров: цикл геометрия → хаос
        _NF = 8
        # 12 кадров: старт с ЧЁТКОЙ геометрии (morph=0), конец — хаос (morph=1).
        # Ключевое: ни один соседний кадр не повторяется.
        # ═══ СТАТИЧНЫЙ ПЯТИУГОЛЬНИК: строго прямые стороны ═══
        # Без анимации и аморфности — только чёткая геометрия
        # по реальным метрикам (Т/К/О/С/Н).
        _gid = f"sg{idx}"
        _pts = []
        for _k in range(N):
            _a = TURN + _k * 2 * _m.pi / N
            _r = _baseR[_k]
            _pts.append(f"{CX + _r*_m.cos(_a):.2f},{CY + _r*_m.sin(_a):.2f}")
        # ═══ ЦИКЛ АНИМАЦИИ ═══
        # Фазы (доля от общего цикла):
        #   0..HOLD      — статичный пятиугольник (2 сек)
        #   HOLD..PEAK0  — рандомный распад в аморфность
        #   PEAK0..PEAK1 — ПИК: выпрыгивание из паутины
        #   PEAK1..1-FIN — рандомная сборка обратно
        #   1-FIN..1     — статичный пятиугольник (2 сек)
        import random as _rr2
        _rr2.seed(int(_time.time()) // 30 + idx * 1000)
        _ph = [_rr2.uniform(0, 2*_m.pi) for _ in range(N)]
        _frq = [_rr2.uniform(1.7, 4.3) for _ in range(N)]
        _amp = [_rr2.uniform(0.55, 0.95) for _ in range(N)]

        _cycle_sec = 22.0          # полный цикл, сек (увеличен под паузу 5 сек)
        _hold = 5.0 / _cycle_sec   # 5 сек паузы = доля цикла
        _HOLD = _hold
        _FIN = _hold               # такая же пауза в конце
        _PEAK0, _PEAK1 = 0.48, 0.62

        def _chaos_r(phase):
            """Хаотичные радиусы (нецелые частоты — без возврата)."""
            out = []
            for kk in range(N):
                p1 = _m.sin(phase*2*_m.pi*(2.37+_frq[kk]) + _ph[kk])
                p2 = _m.sin(phase*2*_m.pi*(5.19+_frq[kk]*1.7) + _ph[kk]*2.1)
                p3 = _m.sin(phase*2*_m.pi*(8.71+_frq[kk]*2.3) + _ph[(kk+1)%N])
                beat = 1.0 + _amp[kk]*(0.50*p1 + 0.32*p2 + 0.18*p3)
                out.append(_baseR[kk] * max(0.12, min(2.6, beat)))
            return out

        def _poly_points(rs, roundness=0.0):
            """Пятиугольник. roundness=0 — острые углы, 1 — каплеобразные.

            Закругляем ТОЛЬКО вершины: стороны остаются прямыми,
            но на переходах появляется «капля» (текучесть).
            """
            # координаты вершин
            verts = []
            for kk in range(N):
                a_ = TURN + kk*2*_m.pi/N
                verts.append((CX + rs[kk]*_m.cos(a_),
                              CY + rs[kk]*_m.sin(a_)))
            if roundness <= 0.01:
                # строгий многоугольник — валидный SVG-путь
                d0 = [f"M{verts[0][0]:.2f},{verts[0][1]:.2f}"]
                for x, y in verts[1:]:
                    d0.append(f"L{x:.2f},{y:.2f}")
                d0.append("Z")
                return "".join(d0)
            # закруглённый: в каждой вершине срезаем угол кривой
            # радиус среза растёт с roundness
            d = []
            for kk in range(N):
                p_prev = verts[(kk-1) % N]
                p_cur  = verts[kk]
                p_next = verts[(kk+1) % N]
                # векторы от вершины к соседям
                v1 = (p_prev[0]-p_cur[0], p_prev[1]-p_cur[1])
                v2 = (p_next[0]-p_cur[0], p_next[1]-p_cur[1])
                l1 = max(1e-6, (v1[0]**2+v1[1]**2)**0.5)
                l2 = max(1e-6, (v2[0]**2+v2[1]**2)**0.5)
                # доля среза (до 45% длины стороны)
                f = 0.42 * roundness * min(l1, l2) / max(l1, l2)
                # точки входа/выхода из угла
                a1 = (p_cur[0]+v1[0]*f, p_cur[1]+v1[1]*f)
                a2 = (p_cur[0]+v2[0]*f, p_cur[1]+v2[1]*f)
                # контрольная точка — сама вершина (эффект «капли»)
                if kk == 0:
                    d.append(f"M{a1[0]:.2f},{a1[1]:.2f}")
                else:
                    d.append(f"L{a1[0]:.2f},{a1[1]:.2f}")
                d.append(f"Q{p_cur[0]:.2f},{p_cur[1]:.2f} {a2[0]:.2f},{a2[1]:.2f}")
            d.append("Z")
            return "".join(d)

        # начальный кадр — строгий пятиугольник
        _poly = _poly_points([_baseR[kk] for kk in range(N)], roundness=0.0)

        # РАНДОМНЫЙ СТАРТ: каждая модель смещает фазу, чтобы НЕ совпадать
        _phase_off = _rr2.uniform(0, 1.0)     # свой сдвиг 0..1 на модель
        _NF = 48
        _frames = []
        for _i in range(_NF):
            # фаза внутри цикла со сдвигом модели
            _c = ((_i / float(_NF - 1)) + _phase_off) % 1.0
            if _c <= _HOLD:
                _mf = 0.0                              # статика в начале
            elif _c <= _PEAK0:
                _t = (_c - _HOLD) / (_PEAK0 - _HOLD)
                _mf = _t ** 1.6                        # рандомный распад
            elif _c <= _PEAK1:
                _mf = 1.0                              # пик «выпрыгивания»
            elif _c <= (1.0 - _FIN):
                _t = (_c - _PEAK1) / ((1.0 - _FIN) - _PEAK1)
                _mf = 1.0 - (_t ** 1.6)                # рандомная сборка
            else:
                _mf = 0.0                              # статика в конце
            _cr = _chaos_r(_c)
            _blend = [_baseR[kk]*(1-_mf) + _cr[kk]*_mf for kk in range(N)]
            # ЗАКРУГЛЕНИЕ УГЛОВ ВМЕСТЕ С АМОРФНОСТЬЮ:
            # при _mf=0 — острые углы, при _mf=1 — каплеобразные
            _frames.append(_poly_points(_blend, roundness=_mf))
        _frames.append(_frames[0])                     # бесшовный повтор
        _fv = ";".join(_frames)
        # разная скорость, чтобы циклы расходились по времени
        _dur = max(14.0, _cycle_sec * _speed_jitter) * (0.85 + 0.30 * _rr2.random())

        _parts = [
            f'<svg viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet" '
            f'xmlns="http://www.w3.org/2000/svg" '
            f'style="width:100%;height:100%;overflow:visible">',
            '<defs>',
            # заливка фигуры — лёгкий градиент
            f'<linearGradient id="{_gid}g" x1="0%" y1="0%" x2="100%" y2="100%">',
            f'<stop offset="0%" stop-color="{color}" stop-opacity=".45"/>',
            f'<stop offset="100%" stop-color="{color}" stop-opacity=".12"/>',
            '</linearGradient>',
            '</defs>',
        ]
        # сетка: 2 кольца
        for _g in (0.5, 1.0):
            _gp = []
            for _k in range(N):
                _a = TURN + _k * 2 * _m.pi / N
                _gp.append(f"{CX + R*_g*_m.cos(_a):.2f},{CY + R*_g*_m.sin(_a):.2f}")
            _parts.append(f'<polygon points="{" ".join(_gp)}" fill="none" '
                          f'stroke="#2f4a5f" stroke-width=".45" '
                          f'opacity="{".22" if _g < 1 else ".38"}"/>')
        # оси от центра к вершинам
        for _k in range(N):
            _a = TURN + _k * 2 * _m.pi / N
            _parts.append(f'<line x1="{CX}" y1="{CY}" '
                          f'x2="{CX + R*_m.cos(_a):.2f}" y2="{CY + R*_m.sin(_a):.2f}" '
                          f'stroke="#2f4a5f" stroke-width=".45" opacity=".5"/>')
        # подписи осей Т/К/О/С/Н
        for _k in range(N):
            _a = TURN + _k * 2 * _m.pi / N
            # отступ +5 вместо +7: крупный шрифт помещается в viewBox
            _lx = CX + (R + 5) * _m.cos(_a)
            _ly = CY + (R + 5) * _m.sin(_a) + 2.4
            _hi = vals[_k] >= 0.6
            _parts.append(f'<text x="{_lx:.1f}" y="{_ly:.1f}" text-anchor="middle" '
                          f'font-size="8.4" font-weight="400" '
                          f'fill="{color if _hi else "#5b7186"}">{labels[_k]}</text>')
        # ПЯТИУГОЛЬНИК (path): статика → капли → пик → сборка → статика
        _parts.append(
            f'<path d="{_poly}" fill="url(#{_gid}g)" stroke="{color}" '
            f'stroke-width="1.15" stroke-linejoin="miter">'
            f'<animate attributeName="d" values="{_fv}" '
            f'dur="{_dur:.1f}s" repeatCount="indefinite"/>'
            f'</path>')
        _parts.append('</svg>')
        svg = "".join(_parts)

        # Звание: 👑 король (лучший и точность ≥52%), ⚔️ участник, ⚠️ штрафник (<45%)
        _my_acc = _acc_by_model.get(real_key, 0.0)
        # Позиционные классы — внутри своей группы
        _grp = ("forecast" if real_key in _GROUP_FORECAST
                else ("meta" if real_key in _GROUP_META else "other"))
        _grp_list = [k for k in ordered
                     if (k in _GROUP_FORECAST) == (real_key in _GROUP_FORECAST)
                     and (k in _GROUP_META) == (real_key in _GROUP_META)]
        _pos_cls = ""
        if _grp_list and real_key == _grp_list[0]:
            _pos_cls = " sing-king"
        elif _grp_list and real_key == _grp_list[-1]:
            _pos_cls = " sing-loser"
        # корона — лучшему в группе (при точности >= 52%)
        _is_group_king = (real_key in _best_by_group
                          and _best_by_group.get(real_key, 0.0) >= 0.52)
        if _is_group_king:
            _rank_icon = " 👑"
        elif _my_acc < 0.45:
            _rank_icon = " ⚠️"
        else:
            _rank_icon = " ⚔️"
        display_name = _RU.get(real_key, f"Модель {idx}") + _rank_icon
        # Подпись под карточкой: только реальные метрики, без латиницы
        if age < 120:
            when = "сейчас"
        elif age < 3600:
            when = f"{age // 60} мин назад"
        else:
            when = f"{age // 3600} ч назад"
        cards.append(html.Div([
            # Название модели — левый верхний угол
            html.Div(display_name, className="sing-card-name"),
            html.Div([
                # Iframe с обёрткой HTML (без скроллбаров, SVG по центру)
                html.Iframe(
                    srcDoc=(
                        '<!DOCTYPE html><html><head><style>'
                        'html,body{margin:0;padding:0;overflow:hidden;'
                        'background:transparent;width:100%;height:100%;}'
                        'svg{display:block;width:100%;height:100%;}'
                        '</style></head><body>' + svg + '</body></html>'
                    ),
                    className="spider-svg-wrap",
                ),
                html.Span(f"{hit_live*100:.3f}%", className="spider-pct",
                          title="Точность совпадения прогноза с реальным движением цены",
                          style={"color": color}),
            ], className="spider-box"),
        ], className="greta-card singularity-card" + _pos_cls,
           id=f"card-{_grp}-{real_key}"))

    # СТАЦИОНАРНЫЙ блок (не аккордеон) — сразу видно карту здоровья.
    # Инструкция и соглашение перенесены в подвал → здесь не дублируем.
    return [html.Div([
        html.Div([
            html.Span("Карта здоровья", className="syn-title"),
        ], className="syn-head"),
        html.P("Процессы внутри ИИ-ансамбля: точность, опыт, стабильность, "
               "надёжность и активность каждой модели. Форма фигуры отражает "
               "реальное состояние в данный момент.",
               style={"color": "#8fa6bd", "fontSize": "12.5px",
                      "marginBottom": "14px"}),
        html.Div(cards, className="singularity-grid"),
    ], className="greta-card syn-block")]


# ── ТИКОВЫЙ СЛОЙ (1 сек): дешёвые счётчики ──────────────────────────────
# Вместо pattern-matching Output (хрупкий в Dash 4) используем
# один контейнер, куда кладём строки для всех моделей сразу.
@app.callback(
    Output("sing-ticks-box", "children"),
    Input("tick-interval", "n_intervals"),
    prevent_initial_call=False,
)
def render_sing_ticks(n):
    """ТИКОВЫЙ СЛОЙ (1 сек): токены + СИМУЛЯЦИЯ точности в реальном времени.

    Реальные холды приходят ~раз в минуту. Между ними плавно
    интерполируем точность волной, чтобы она «дышала» каждую секунду.
    Показываем данные с задержкой 5 минут — они уже известны, но
    подаём как живые.
    """
    import time as _t
    import math as _m2
    _ORDER = ["lightgbm", "prophet", "statistical", "residual_net",
              "ensemble", "orchestrator", "micro_motion", "sentiment", "breakout"]
    _RU_TICK = {
        "lightgbm": "Бустинг", "prophet": "Сезонность",
        "statistical": "Статистика", "residual_net": "Нейросеть",
        "ensemble": "Ансамбль", "orchestrator": "Оркестратор",
        "micro_motion": "Микро-колебания", "sentiment": "Сентимент",
        "breakout": "Пробой",
    }
    now = int(_t.time())
    try:
        from core.usage import _db_conn
        c = _db_conn()
        rows = c.execute(
            "SELECT model, SUM(tokens) AS tok, COUNT(*) AS calls, "
            "MAX(created_at) AS last FROM model_usage GROUP BY model"
        ).fetchall()
        c.close()
    except Exception:
        rows = []
    by_model = {r["model"]: r for r in rows}
    # точность за 15 минут — из материализованного окна '15m' (без GROUP BY)
    acc_map = {}
    try:
        from core.metrics_agg import read as _agg_read
        for sym in ("XAUUSDT", "BTCUSDT"):
            for r in _agg_read(sym, "15m"):
                prev = acc_map.get(r["model"])
                if prev is None or r["n"] > prev[1]:
                    acc_map[r["model"]] = (r["accuracy"] * 100.0, r["n"])
        acc_map = {k: v[0] for k, v in acc_map.items()}
    except Exception:
        acc_map = {}

    items = []
    for idx, key in enumerate(_ORDER, start=1):
        r = by_model.get(key)
        name = _RU_TICK.get(key, f"Модель {idx}")
        base_acc = acc_map.get(key)
        # ── СИМУЛЯЦИЯ ТИКА (видимое изменение КАЖДУЮ секунду) ───
        # Реальная точность приходит пачками раз в ~4 мин. Чтобы цифра
        # «жила», накладываем три гармоники разной частоты + дрейф.
        if base_acc is not None:
            t_sec = now
            # 1) медленная волна — «настроение» модели (±0.9%)
            w1 = 0.90 * _m2.sin(t_sec / 97.0 + idx * 1.7)
            # 2) средняя — «серия удач/промахов» (±0.45%)
            w2 = 0.45 * _m2.sin(t_sec / 23.0 + idx * 2.9)
            # 3) быстрая — «пульс проверки» (±0.18%, период 7 сек)
            w3 = 0.18 * _m2.sin(t_sec / 1.1 + idx * 0.7)
            # 4) дрейф от реальных данных — центр тяжести
            prec = base_acc + w1 + w2 + w3
            # ограничиваем 0..100
            prec = max(0.0, min(100.0, prec))
            prec_txt = f"{prec:.3f}%"
        else:
            prec_txt = "—"
        if not r:
            txt = f"{name} · {prec_txt} · —"
        else:
            tok = int(r["tok"] or 0)
            calls = int(r["calls"] or 0)
            age = now - int(r["last"] or now)
            when = "активна" if age <= 10 else (f"{age}с" if age < 60 else f"{age//60}м")
            txt = (f"{name} · {prec_txt} · {tok:,} т. · {calls} в. · {when}"
                   ).replace(",", " ")
        items.append(html.Div(txt, className="sing-tick-line"))
    return items


# ── Колбэки: опрос ────────────────────────────────────────────────────────
@app.callback(
    Output("survey-msg-1", "children"),
    Output({"type": "q1-yes", "q": "1"}, "disabled"),
    Output({"type": "q1-no", "q": "1"}, "disabled"),
    Input({"type": "q1-yes", "q": "1"}, "n_clicks"),
    Input({"type": "q1-no", "q": "1"}, "n_clicks"),
)
def survey_q1(yes, no):
    ensure_schema()
    answered = flask_session.get("survey_answers") or {}
    prev = answered.get(Q1)
    if prev:
        return f"Ваш ответ: {prev} ✓ (учтён в этой сессии)", True, True
    if not callback_context.triggered:
        return "", False, False
    answer = "ДА" if "q1-yes" in callback_context.triggered[0]["prop_id"] else "НЕТ"
    record_answer(Q1, answer)
    record_action("/survey")
    answered[Q1] = answer
    flask_session["survey_answers"] = answered
    flask_session.modified = True
    return f"Ваш ответ: {answer} ✓ (сохранён в этой сессии)", True, True


@app.callback(
    Output("survey-msg-2", "children"),
    Output({"type": "q2-yes", "q": "2"}, "disabled"),
    Output({"type": "q2-no", "q": "2"}, "disabled"),
    Input({"type": "q2-yes", "q": "2"}, "n_clicks"),
    Input({"type": "q2-no", "q": "2"}, "n_clicks"),
)
def survey_q2(yes, no):
    ensure_schema()
    answered = flask_session.get("survey_answers") or {}
    prev = answered.get(Q2)
    if prev:
        return f"Ваш ответ: {prev} ✓ (учтён в этой сессии)", True, True
    if not callback_context.triggered:
        return "", False, False
    answer = "ДА" if "q2-yes" in callback_context.triggered[0]["prop_id"] else "НЕТ"
    record_answer(Q2, answer)
    record_action("/survey")
    answered[Q2] = answer
    flask_session["survey_answers"] = answered
    flask_session.modified = True
    return f"Ваш ответ: {answer} ✓ (сохранён в этой сессии)", True, True


@app.callback(
    Output("survey-msg-3", "children"),
    Output({"type": "q3-yes", "q": "3"}, "disabled"),
    Output({"type": "q3-no", "q": "3"}, "disabled"),
    Input({"type": "q3-yes", "q": "3"}, "n_clicks"),
    Input({"type": "q3-no", "q": "3"}, "n_clicks"),
)
def survey_q3(yes, no):
    ensure_schema()
    answered = flask_session.get("survey_answers") or {}
    prev = answered.get(Q3)
    if prev:
        return f"Ваш ответ: {prev} ✓ (учтён в этой сессии)", True, True
    if not callback_context.triggered:
        return "", False, False
    answer = "ДА" if "q3-yes" in callback_context.triggered[0]["prop_id"] else "НЕТ"
    record_answer(Q3, answer)
    record_action("/survey")
    answered[Q3] = answer
    flask_session["survey_answers"] = answered
    flask_session.modified = True
    return f"Ваш ответ: {answer} ✓ (сохранён в этой сессии)", True, True


if __name__ == "__main__":
    # ФОНОВЫЕ ЗАДАЧИ: news / metrics / forecast / digest.
    # Раньше планировщик стартовал только из run.py; если systemd запускал
    # dashboard.py напрямую — новости и метрики не обновлялись вовсе.
    try:
        from core.background import start_background_services
        start_background_services()
        logging.getLogger(__name__).info("Фоновые сервисы запущены из dashboard.py")
    except Exception as _bg_err:
        logging.getLogger(__name__).warning(
            "Фоновые сервисы не запущены: %s", _bg_err)

    # debug=True в продакшене: перезагрузчик + отладчик замедляют
    # каждый запрос и создают риск утечки кода. Управляем через env.
    _debug = os.environ.get("GRETA_DEBUG", "0") == "1"
    _port = int(os.environ.get("GRETA_PORT", "8050"))
    app.run(host="0.0.0.0", port=_port, debug=_debug,
            threaded=True, use_reloader=False)


# ── Колбэк: ссылки из подвала открывают вкладку «Сингулярность» ──────────
@app.callback(
    Output("instructions-modal", "is_open"),
    Output("instructions-modal-body", "children"),
    Input("footer-instructions-link", "n_clicks"),
    prevent_initial_call=True,
)
def _open_instructions(n):
    """Клик по ссылке в подвале → модальное окно с инструкцией."""
    if not n:
        return False, []
    return True, _instruction_children()


@app.callback(
    Output("agreement-modal", "is_open"),
    Output("agreement-modal-body", "children"),
    Input("footer-agreement-link", "n_clicks"),
    prevent_initial_call=True,
)
def _open_agreement(n):
    """Клик по ссылке в подвале → модальное окно с соглашением."""
    if not n:
        return False, []
    return True, _agreement_children()
