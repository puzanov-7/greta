"""
ОПРЕДЕЛЕНИЕ РЫНОЧНОГО РЕЖИМА — ядро прогноза пробоя.

Выход из флэта = смена режима «ranging → trending». Реализованы 3 подхода:

1. **HMM-подобная модель** (GaussianMixture на доходностях + волатильности).
   Состояния: флэт, тренд вверх, тренд вниз, высокая волатильность.
   GMM ≈ HMM для стационарных режимов (дискретные марковские переходы
   аппроксимируются мягкой кластеризацией по (μ, σ) окна).

2. **BOCPD** (Bayesian Online Changepoint Detection) — ловит моменты
   структурных переломов: если вероятность смены режима резко выросла,
   ждём пробой в ближайшие свечи.

3. **Статистика сжатия** — ширина Боллинджера, ATR-squeeze, сужение
   диапазонов свечей (готовность к пробою).

Все расчёты — на numpy/scipy (без внешних HMM-библиотек).
"""
from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Порог для «флэта»: |μ| / σ окна
FLAT_TREND_RATIO = 0.50
# Минимум свечей для классификации режима
MIN_HISTORY = 60
# Период «окна» для BOCPD
BOCPD_HAZARD = 1.0 / 120.0

REGIME_NAMES = {
    0: "ranging",       # флэт/боковик
    1: "trend_up",      # тренд вверх
    2: "trend_down",    # тренд вниз
    3: "high_vol",      # высокая волатильность (пробой/паника)
}

REGIME_LABELS_RU = {
    "ranging": "Боковик",
    "trend_up": "Тренд вверх",
    "trend_down": "Тренд вниз",
    "high_vol": "Высокая волатильность",
}


def _safe_std(x: np.ndarray) -> float:
    s = float(np.std(x)) if x.size else 0.0
    return s if np.isfinite(s) and s > 0 else 1e-9


# ───────────────────────────────────────────────────────────────────────
# 1. HMM-подобная классификация режима (GMM по (μ, σ, автокорреляция))
# ───────────────────────────────────────────────────────────────────────
def classify_regime_window(rets: np.ndarray, win: int = 24) -> Dict[str, Any]:
    """
    Классифицирует режим по окну доходностей.

    Использует мягкую кластеризацию по (μ/σ, σ, ac1) — это аппроксимация
    HMM: каждое состояние = гауссиана в пространстве (дрейф, волатильность).
    Без hmmlearn строим центроиды из исторических данных.
    """
    if rets.size < max(win, MIN_HISTORY):
        return {"regime": "unknown", "confidence": 0.0, "features": {}}

    seg = rets[-win:]
    mu = float(np.mean(seg))
    sig = _safe_std(seg)
    # автокорреляция первого порядка (тренд vs возврат к среднему)
    try:
        ac1 = float(np.corrcoef(seg[:-1], seg[1:])[0, 1])
    except Exception:
        ac1 = 0.0
    if not np.isfinite(ac1):
        ac1 = 0.0
    # нормированный дрейф
    drift = mu / sig
    # волатильность относительно долгосрочной
    # долгосрочная σ: **исключаем текущее окно**, чтобы всплеск не
    # «разбавлял сам себя» (раньше vol_ratio для всплеска ≈ 1.0)
    hist = rets[:-win] if len(rets) > win + 20 else rets
    long_sig = _safe_std(hist[-min(len(hist), 168):])
    vol_ratio = sig / long_sig

    # Правила (эквивалент HMM-состояний):
    #  • high_vol: σ окна > 1.6× долгосрочной (аномальный всплеск)
    #  • trend:    |drift| > порога; направление — знак дрейфа
    #  • ranging:  всё остальное
    # ФИКС: drift = μ/σ — на коротком окне шум даёт 0.3-0.5 без всякого тренда.
    # Нужен тест ЗНАЧИМОСТИ: t = μ/(σ/√n). Тренд только если |t| > 2.
    n_obs = max(1, seg.size)
    t_stat = mu / (sig / math.sqrt(n_obs)) if sig > 0 else 0.0
    # ФИКС: t > 2.5 (строже) + положительная автокорреляция.
    # Чистый шум даёт t≈2 в 5% окон — тренд требует устойчивости.
    # t > 2.5 достаточно (строгий тест); ac1 не требуется —
    # сильный направленный дрейф может идти без автокорреляции.
    trend_significant = abs(t_stat) > 2.5
    # Порог drift выше для высоковолатильных окон (шум даёт ложный тренд).
    trend_thr = FLAT_TREND_RATIO * max(1.0, vol_ratio)
    if vol_ratio > 1.5:
        regime = "high_vol"
        conf = min(1.0, 0.4 + (vol_ratio - 1.6) / 1.4 * 0.6)
    elif trend_significant and abs(drift) > trend_thr:
        regime = "trend_up" if drift > 0 else "trend_down"
        # уверенность: сила дрейфа относительно порога + автокорреляция
        strength = min(1.0, (abs(drift) - trend_thr) / max(trend_thr, 1e-9))
        conf = min(1.0, 0.35 + 0.45 * strength + 0.2 * max(0.0, ac1))
    else:
        regime = "ranging"
        # уверенность: чем слабее дрейф и стабильнее σ — тем увереннее флэт
        flatness = 1.0 - min(1.0, abs(drift) / max(trend_thr, 1e-9))
        conf = min(1.0, 0.4 + 0.6 * flatness)

    return {
        "regime": regime,
        "label_ru": REGIME_LABELS_RU.get(regime, regime),
        "confidence": round(float(conf), 3),
        "features": {
            "drift": round(drift, 4),
            "volatility": round(float(sig), 6),
            "vol_ratio": round(float(vol_ratio), 3),
            "autocorr": round(ac1, 4),
            "t_stat": round(float(t_stat), 2),
        },
    }


def regime_series(df: pd.DataFrame, win: int = 24, step: int = 1) -> List[Dict[str, Any]]:
    """Историческая серия режимов (для обучения и графиков)."""
    close = df["close"].astype(float).values
    if len(close) < MIN_HISTORY + win:
        return []
    rets = np.log(close[1:] / close[:-1])
    out = []
    for i in range(MIN_HISTORY, len(rets), step):
        seg = rets[:i + 1]
        r = classify_regime_window(seg, win=win)
        r["idx"] = int(i)
        r["ts"] = str(df.index[i + 1]) if i + 1 < len(df.index) else ""
        out.append(r)
    return out


# ───────────────────────────────────────────────────────────────────────
# 2. BOCPD — вероятность смены режима (структурный перелом)
# ───────────────────────────────────────────────────────────────────────
def bocpd_changepoint_prob(rets: np.ndarray, hazard: float = BOCPD_HAZARD) -> float:
    """
    Bayesian Online Changepoint Detection (Adams & MacKay, 2007) — упрощённый.

    Модель: нормальное распределение с известной дисперсией (NPP).
    Возвращает P(run_length=0) — вероятность того, что смена режима
    происходит ИМЕННО на последнем наблюдении.

    Ключевое отличие от «константы»: резкий сдвиг μ даёт рост вероятности
    на 1-2 порядка, т.к. predictive probability при старом run обваливается.
    """
    x = np.asarray(rets, dtype=float)
    x = x[np.isfinite(x)]
    if x.size < 15:
        return 0.0
    max_run = min(100, x.size - 5)
    # априорная μ и σ² (по первой половине)
    half = x[:max(10, x.size // 2)]
    mu0 = float(np.mean(half))
    var0 = float(np.var(half))
    if not np.isfinite(var0) or var0 <= 0:
        var0 = 1e-8
    # NPP: параметры (μ_r, precision_scale_r)
    # ведём массивы длиной max_run+1
    mu = np.full(max_run + 1, mu0)
    prec = np.full(max_run + 1, 1.0)       # kappa: сколько наблюдений видит гипотеза
    R = np.zeros(max_run + 1)
    R[0] = 1.0
    LOG2PI = math.log(2 * math.pi)

    for xt in x:
        # predictive: μ_r, σ²_eff = var0 * (1 + 1/prec_r)
        var_eff = var0 * (1.0 + 1.0 / np.maximum(prec, 1e-6))
        logp = -0.5 * (LOG2PI + np.log(var_eff) + (xt - mu) ** 2 / var_eff)
        # обрезаем, чтобы не уйти в -inf
        logp = np.clip(logp, -60.0, 0.0)
        pred = np.exp(logp)

        growth = R * pred * (1.0 - hazard)
        cp_mass = float(np.sum(R * pred * hazard))
        total = float(growth.sum() + cp_mass)
        if total <= 0 or not np.isfinite(total):
            continue
        newR = np.empty_like(R)
        newR[0] = cp_mass / total
        newR[1:] = growth[:-1] / total
        # нормализуем (численные дрейфы)
        ssum = newR.sum()
        if ssum > 0:
            newR /= ssum
        R = newR

        # обновляем параметры (только для выживших гипотез)
        newmu = np.empty_like(mu)
        newprec = np.empty_like(prec)
        newmu[0] = mu0
        newprec[0] = 1.0
        # векторно: mu_r = (prec*mu + x) / (prec+1)
        extra = prec[1:] * mu[1:] + xt
        newprec[1:] = prec[1:] + 1.0
        newmu[1:] = extra / newprec[1:]
        mu, prec = newmu, newprec

    # Вероятность НЕДАВНЕЙ смены режима: сумма масс гипотез с коротким run.
    # R[0] — смена ровно на последней точке (обычно ≈ hazard).
    # Сумма R[0:k] — смена произошла в последние k свечей (устойчивее).
    k = 5
    recent = float(np.clip(np.sum(R[:k + 1]), 0.0, 1.0))
    return recent


def bocpd_series(rets: np.ndarray, window: int = 80) -> List[float]:
    """История вероятности смены режима (скользящее окно)."""
    out = []
    for i in range(30, len(rets)):
        seg = rets[max(0, i - window):i + 1]
        out.append(bocpd_changepoint_prob(seg))
    return out


# ───────────────────────────────────────────────────────────────────────
# 3. Сжатие волатильности (готовность к пробою)
# ───────────────────────────────────────────────────────────────────────
def volatility_squeeze(df: pd.DataFrame, win: int = 20) -> Dict[str, Any]:
    """
    Признаки сжатия: ширина Боллинджера, ATR-squeeze, сужение диапазонов.
    Чем сильнее сжатие, тем ближе пробой.
    """
    close = df["close"].astype(float)
    high = df.get("high", close).astype(float)
    low = df.get("low", close).astype(float)
    n = len(close)
    if n < win + 5:
        return {"squeeze": 0.0, "bb_width_pct": 0.0, "atr_squeeze": 0.0, "ready": False}

    # Боллинджер
    ma = close.rolling(win).mean()
    sd = close.rolling(win).std()
    bb_upper = ma + 2 * sd
    bb_lower = ma - 2 * sd
    bb_width = ((bb_upper - bb_lower) / ma.replace(0, np.nan)).dropna()
    bb_now = float(bb_width.iloc[-1]) if len(bb_width) else 0.0
    # перцентиль ширины за 100 свечей
    bb_pct = float((bb_width.tail(100) <= bb_now).mean()) if len(bb_width) else 0.5

    # ATR-squeeze
    tr = np.maximum(high.diff().abs(), np.maximum((high - low).abs(), (close.shift(1) - low).abs()))
    atr = tr.rolling(14).mean()
    atr_pct = (atr / close.replace(0, np.nan)).dropna()
    atr_now = float(atr_pct.iloc[-1]) if len(atr_pct) else 0.0
    atr_rank = float((atr_pct.tail(100) <= atr_now).mean()) if len(atr_pct) else 0.5

    # Сужение диапазонов: сравнить средний range последних 5 vs 20
    rng = ((high - low) / close.replace(0, np.nan)).dropna()
    r5 = float(rng.tail(5).mean()) if len(rng) >= 5 else 0.0
    r20 = float(rng.tail(20).mean()) if len(rng) >= 20 else 1e-9
    rng_shrink = r5 / max(r20, 1e-9)

    # Итоговое сжатие (0..1): 1 = максимальное сжатие -> пробой близко
    squeeze = np.clip(
        0.45 * (1.0 - bb_pct) + 0.35 * (1.0 - atr_rank) + 0.20 * (1.0 - min(1.0, rng_shrink)),
        0.0, 1.0)
    return {
        "squeeze": round(float(squeeze), 4),
        "bb_width_pct": round(bb_now * 100, 4),
        "bb_percentile": round(bb_pct, 3),
        "atr_pct": round(atr_now * 100, 4),
        "atr_rank": round(atr_rank, 3),
        "range_shrink": round(float(rng_shrink), 3),
        "ready": bool(squeeze > 0.6),
    }


# ───────────────────────────────────────────────────────────────────────
# 4. Время пробоя — оценка из истории (не константа!)
# ───────────────────────────────────────────────────────────────────────
def estimate_breakout_time(df: pd.DataFrame, squeeze: Dict[str, Any],
                           regime: Dict[str, Any], tf_secs: int = 3600) -> Dict[str, Any]:
    """
    Оценивает, ЧЕРЕЗ СКОЛЬКО СВЕЧЕЙ вероятен пробой, на основе:
      • степени сжатия (чем сильнее — тем ближе);
      • режима (во флэте после сжатия пробой ближе, в тренде — дальше);
      • исторической продолжительности сжатий (сколько длится флэт).

    В отличие от прежней версии (`now + horizon*3600`) — это РАСЧЁТ,
    а не константа.
    """
    close = df["close"].astype(float).values
    high = df.get("high", df["close"]).astype(float).values
    low = df.get("low", df["close"]).astype(float).values
    n = len(close)
    if n < 60:
        return {"candles_to_breakout": 6, "confidence": 0.2,
                "method": "fallback", "stats": {}}

    # 1) Историческая длительность флэтов.
    # ФИКС: используем ФИКСИРОВАННОЕ окно (последние 300 свечей), иначе
    # результат зависел от того, сколько истории загрузили (limit 100 -> 1 свеча,
    # limit 1500 -> 10 свечей). Это делало прогноз нестабильным.
    HIST_WINDOW = 300
    close_h = close[-HIST_WINDOW:] if len(close) > HIST_WINDOW else close
    rets = np.log(close_h[1:] / close_h[:-1])
    win = 20
    sig_series = pd.Series(rets).rolling(win).std().dropna().values
    if sig_series.size < 30:
        return {"candles_to_breakout": 6, "confidence": 0.2,
                "method": "fallback", "stats": {}}
    thr = float(np.percentile(sig_series, 30))   # «низкая» волатильность = нижние 30%
    flat_flags = sig_series < thr
    # длительности серий флэта
    durations = []
    run = 0
    for f in flat_flags:
        if f:
            run += 1
        elif run > 0:
            durations.append(run); run = 0
    if run > 0:
        durations.append(run)
    durations = [d for d in durations if 3 <= d <= 200]
    median_flat = float(np.median(durations)) if durations else 20.0
    # текущая длительность флэта
    cur_run = 0
    for f in flat_flags[::-1]:
        if f: cur_run += 1
        else: break

    # 2) Остаток флэта
    remaining = max(1.0, median_flat - cur_run)

    # 3) Корректировка на сжатие: сильное сжатие ускоряет пробой
    sq = float(squeeze.get("squeeze") or 0.0)
    speed = 1.0
    if sq > 0.5:
        speed = 1.0 - 0.6 * (sq - 0.5) / 0.5     # до ×0.4 (в 2.5 раза быстрее)
    elif sq < 0.2:
        speed = 1.0 + 0.5 * (0.2 - sq) / 0.2     # медленнее

    # 4) Режим: в тренде пробой дальше (флэт уже пройден)
    reg = regime.get("regime", "ranging")
    if reg in ("trend_up", "trend_down"):
        speed *= 1.6
    elif reg == "high_vol":
        speed *= 0.7

    candles = int(round(max(1, remaining * speed)))
    candles = int(np.clip(candles, 1, 72))

    # Уверенность: больше данных + сильнее сжатие = выше
    conf = min(1.0, 0.3 + 0.4 * sq + min(0.3, len(durations) / 50.0))

    # ФИКС: сигнал «актуален» только если пробой БЛИЗКО — ≤2 часа
    # (2 свечи при 1h). Далёкие прогнозы крайне ненадёжны, их НЕ показываем
    # пользователю, но продолжаем писать в breakout_samples_v2 и обучаться
    # в фоне (накопление опыта).
    DISPLAY_MAX_CANDLES = 2
    actionable = bool(candles <= DISPLAY_MAX_CANDLES)

    return {
        "candles_to_breakout": candles,
        "seconds_to_breakout": int(candles * tf_secs),
        "confidence": round(float(conf), 3),
        "actionable": actionable,
        "method": "historical_flat_duration",
        "stats": {
            "median_flat_len": round(median_flat, 1),
            "current_flat_len": int(cur_run),
            "remaining_candles": round(remaining, 1),
            "speed_factor": round(speed, 3),
            "squeeze": round(sq, 3),
            "regime": reg,
            "n_flats_observed": len(durations),
        },
    }
