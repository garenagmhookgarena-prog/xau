"""Causal Market Structure Detection Engine (per Timeframe, Zero Look-ahead):
- ATR-adaptive Swing High / Swing Low (confirmed only after right bars close)
- HH, HL, LH, LL classification
- BOS (Candle Close Break, deduplicated per swing)
- CHoCH (Significant swing break reversing prior trend)
- MSS (Liquidity Sweep + Displacement + Structure Break)
- Wick Liquidity Sweep vs Candle Close Break
- Internal Structure vs External Structure
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from engines.order_flow import compute_atr

TF_ROLE = {
    "H4": "MAJOR_MARKET_STRUCTURE",
    "H1": "PRIMARY_MARKET_STRUCTURE",
    "M15": "INTERMEDIATE_STRUCTURE",
    "M5": "INTERNAL_MARKET_STRUCTURE",
}


def detect_swings_causal(df: pd.DataFrame, left: int = 3, right: int = 3, atr_prom_mult: float = 0.8) -> list[dict[str, Any]]:
    """Detect ATR-adaptive swings causally. A pivot at bar j is confirmed at j + right."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    atr14 = compute_atr(df, 14)
    n = len(df)

    raw_pivots: list[dict[str, Any]] = []
    for j in range(left, n - right):
        atr = max(float(atr14[j]), 1e-6)
        win_lo = float(np.min(l[max(0, j - 15) : j + right + 1]))
        win_hi = float(np.max(h[max(0, j - 15) : j + right + 1]))

        if h[j] >= np.max(h[j - left : j + 1]) and h[j] > np.max(h[j + 1 : j + right + 1]):
            prom = float(h[j]) - win_lo
            if prom >= atr_prom_mult * atr:
                raw_pivots.append({
                    "kind": "HIGH",
                    "bar_idx": j,
                    "confirmed_idx": j + right,
                    "time": int(t[j]),
                    "price": round(float(h[j]), 3),
                    "prominence_atr": round(prom / atr, 2),
                })

        if l[j] <= np.min(l[j - left : j + 1]) and l[j] < np.min(l[j + 1 : j + right + 1]):
            prom = win_hi - float(l[j])
            if prom >= atr_prom_mult * atr:
                raw_pivots.append({
                    "kind": "LOW",
                    "bar_idx": j,
                    "confirmed_idx": j + right,
                    "time": int(t[j]),
                    "price": round(float(l[j]), 3),
                    "prominence_atr": round(prom / atr, 2),
                })

    raw_pivots.sort(key=lambda x: x["bar_idx"])

    # Label HH / HL / LH / LL causally
    last_hi: float | None = None
    last_lo: float | None = None
    for p in raw_pivots:
        if p["kind"] == "HIGH":
            if last_hi is None:
                p["label"] = "SH"
            elif p["price"] > last_hi:
                p["label"] = "HH"
            else:
                p["label"] = "LH"
            last_hi = p["price"]
        else:
            if last_lo is None:
                p["label"] = "SL"
            elif p["price"] > last_lo:
                p["label"] = "HL"
            else:
                p["label"] = "LL"
            last_lo = p["price"]

    return raw_pivots


def analyze_market_structure(df: pd.DataFrame, tf: str) -> dict[str, Any]:
    """Analyze Market Structure events (BOS, CHoCH, MSS, Liquidity Sweep) strictly causally."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    atr14 = compute_atr(df, 14)
    n = len(df)

    # External swings (wider left/right=5, higher ATR prominence) & Internal swings (left/right=2)
    ext_swings = detect_swings_causal(df, left=5, right=5, atr_prom_mult=1.2)
    int_swings = detect_swings_causal(df, left=2, right=2, atr_prom_mult=0.6)

    # Walk forward causally over bars to detect BOS, CHoCH, MSS, and Wick Sweeps
    events: list[dict[str, Any]] = []
    sweeps: list[dict[str, Any]] = []
    broken_high_ids: set[int] = set()
    broken_low_ids: set[int] = set()
    swept_high_ids: set[int] = set()
    swept_low_ids: set[int] = set()

    trend = 0  # 1 = BULLISH, -1 = BEARISH
    recent_bull_sweep_bar = -100
    recent_bear_sweep_bar = -100

    # Map confirmed_idx -> swings confirmed at that bar
    by_conf: dict[int, list[dict]] = {}
    for idx_s, sw in enumerate(ext_swings):
        sw_copy = dict(sw)
        sw_copy["uid"] = idx_s
        by_conf.setdefault(sw["confirmed_idx"], []).append(sw_copy)

    active_sh: dict | None = None
    active_sl: dict | None = None

    for i in range(10, n):
        for sw in by_conf.get(i, []):
            if sw["kind"] == "HIGH":
                active_sh = sw
            else:
                active_sl = sw

        atr = max(float(atr14[i]), 1e-6)
        disp = abs(float(c[i] - o[i])) >= 1.1 * atr

        # Check Wick Sweep vs Close Break on active_sh
        if active_sh is not None:
            uid = active_sh["uid"]
            lvl = active_sh["price"]
            if h[i] > lvl and c[i] <= lvl and uid not in swept_high_ids:
                swept_high_ids.add(uid)
                recent_bear_sweep_bar = i
                sweeps.append({
                    "type": "LIQUIDITY_SWEEP_BEAR",
                    "direction": "BEARISH",
                    "timeframe": tf,
                    "time": int(t[i]),
                    "swing_time": active_sh["time"],
                    "level": lvl,
                    "sweep_extreme": round(float(h[i]), 3),
                })
            elif c[i] > lvl and uid not in broken_high_ids:
                broken_high_ids.add(uid)
                had_sweep = (i - recent_bull_sweep_bar) <= 12
                if trend == -1:
                    ev_type = "MSS" if (had_sweep or disp) else "CHoCH"
                elif trend == 1:
                    ev_type = "BOS"
                else:
                    ev_type = "BOS"
                trend = 1
                events.append({
                    "type": ev_type,
                    "direction": "BULLISH",
                    "scope": "EXTERNAL",
                    "timeframe": tf,
                    "level": lvl,
                    "swing_time": active_sh["time"],
                    "break_time": int(t[i]),
                    "displacement": bool(disp),
                    "after_sweep": bool(had_sweep),
                })

        if active_sl is not None:
            uid = active_sl["uid"]
            lvl = active_sl["price"]
            if l[i] < lvl and c[i] >= lvl and uid not in swept_low_ids:
                swept_low_ids.add(uid)
                recent_bull_sweep_bar = i
                sweeps.append({
                    "type": "LIQUIDITY_SWEEP_BULL",
                    "direction": "BULLISH",
                    "timeframe": tf,
                    "time": int(t[i]),
                    "swing_time": active_sl["time"],
                    "level": lvl,
                    "sweep_extreme": round(float(l[i]), 3),
                })
            elif c[i] < lvl and uid not in broken_low_ids:
                broken_low_ids.add(uid)
                had_sweep = (i - recent_bear_sweep_bar) <= 12
                if trend == 1:
                    ev_type = "MSS" if (had_sweep or disp) else "CHoCH"
                elif trend == -1:
                    ev_type = "BOS"
                else:
                    ev_type = "BOS"
                trend = -1
                events.append({
                    "type": ev_type,
                    "direction": "BEARISH",
                    "scope": "EXTERNAL",
                    "timeframe": tf,
                    "level": lvl,
                    "swing_time": active_sl["time"],
                    "break_time": int(t[i]),
                    "displacement": bool(disp),
                    "after_sweep": bool(had_sweep),
                })

    bias_str = "BULLISH" if trend == 1 else ("BEARISH" if trend == -1 else "RANGING")
    return {
        "timeframe": tf,
        "role": TF_ROLE.get(tf, "STRUCTURE"),
        "bias": bias_str,
        "external_swings": ext_swings[-24:],
        "internal_swings": int_swings[-24:],
        "events": events[-20:],
        "sweeps": sweeps[-15:],
    }
