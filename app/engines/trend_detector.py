"""Multi-Timeframe Trend & Recent Candle Context Engine.
Combines Market Structure (HH/HL/LH/LL), EMA(20/50/200) alignment + slope,
and recent Order Flow momentum across M5, M15, H1, and H4.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _ema(arr: np.ndarray, period: int) -> np.ndarray:
    if len(arr) == 0:
        return arr
    k = 2.0 / (period + 1.0)
    out = np.empty_like(arr, dtype=np.float64)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = arr[i] * k + out[i - 1] * (1.0 - k)
    return out


def detect_tf_trend(df: pd.DataFrame, ms_bias: str = "RANGING") -> dict[str, Any]:
    if df is None or len(df) < 25:
        return {"direction": "SIDEWAY", "score": 0, "ema20": 0.0, "ema50": 0.0, "ema200": 0.0}

    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(c))

    e20 = _ema(c, 20)
    e50 = _ema(c, 50)
    e200 = _ema(c, min(200, len(c)))

    pts = 0
    # 1. Market structure bias (+/-2)
    if ms_bias == "BULLISH":
        pts += 2
    elif ms_bias == "BEARISH":
        pts -= 2

    # 2. EMA alignment (+/-2)
    last_c = float(c[-1])
    if last_c > e20[-1] > e50[-1]:
        pts += 2
    elif last_c < e20[-1] < e50[-1]:
        pts -= 2
    elif e20[-1] > e50[-1]:
        pts += 1
    elif e20[-1] < e50[-1]:
        pts -= 1

    # 3. EMA20 slope (+/-1)
    slope = float(e20[-1] - e20[max(0, len(e20) - 6)])
    if slope > 0.2:
        pts += 1
    elif slope < -0.2:
        pts -= 1

    # 4. Recent 10-bar pressure (+/-1)
    rng = np.maximum(h[-10:] - l[-10:], 1e-9)
    delta_10 = float(np.sum(((c[-10:] - o[-10:]) / rng) * v[-10:]))
    if delta_10 > 0:
        pts += 1
    elif delta_10 < 0:
        pts -= 1

    if pts >= 3:
        direction = "BULLISH"
    elif pts <= -3:
        direction = "BEARISH"
    else:
        direction = "SIDEWAY"

    return {
        "direction": direction,
        "score": pts,
        "ema20": round(float(e20[-1]), 2),
        "ema50": round(float(e50[-1]), 2),
        "ema200": round(float(e200[-1]), 2),
    }


def analyze_multi_tf_trend(
    data: dict[str, pd.DataFrame],
    ms_by_tf: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    by_tf: dict[str, dict[str, Any]] = {}
    for tf in ("H4", "H1", "M15", "M5"):
        if tf in data and not data[tf].empty:
            bias = ms_by_tf.get(tf, {}).get("bias", "RANGING")
            by_tf[tf] = detect_tf_trend(data[tf], bias)

    h4 = by_tf.get("H4", {}).get("direction", "SIDEWAY")
    h1 = by_tf.get("H1", {}).get("direction", "SIDEWAY")
    m15 = by_tf.get("M15", {}).get("direction", "SIDEWAY")
    m5 = by_tf.get("M5", {}).get("direction", "SIDEWAY")

    if h4 == "BULLISH" and h1 == "BULLISH":
        regime = "UPTREND" if m5 == "BULLISH" else "PULLBACK_IN_UPTREND"
    elif h4 == "BEARISH" and h1 == "BEARISH":
        regime = "DOWNTREND" if m5 == "BEARISH" else "BOUNCE_IN_DOWNTREND"
    elif h1 == "BULLISH" and m15 == "BULLISH":
        regime = "INTRADAY_UPTREND"
    elif h1 == "BEARISH" and m15 == "BEARISH":
        regime = "INTRADAY_DOWNTREND"
    else:
        regime = "SIDEWAY_CONFLICT"

    # Compact summary of last 10 closed M5 candles for LLM context
    recent_candles = []
    if "M5" in data and not data["M5"].empty:
        sub = data["M5"].tail(10)
        for _, r in sub.iterrows():
            recent_candles.append({
                "o": round(float(r["open"]), 2),
                "h": round(float(r["high"]), 2),
                "l": round(float(r["low"]), 2),
                "c": round(float(r["close"]), 2),
                "v": int(r.get("tick_volume", 0)),
            })

    summary_str = f"{regime} (H4:{h4} | H1:{h1} | M15:{m15} | M5:{m5})"
    return {
        "regime": regime,
        "summary": summary_str,
        "by_tf": by_tf,
        "recent_candles": recent_candles,
    }
