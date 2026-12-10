"""Dynamic Support & Resistance Engine (A through J):
A. Swing Pivot Detection, B. ATR Adaptive Zones, C. Price Clustering,
D. Volume Profile Levels, E. Session VWAP, F. EMA Dynamic S/R,
G. Rejection Strength, H. Touch Count, I. Breakout Detection, J. Failed Breakout Detection.
Never outputs single-point levels; all levels are clustered into ATR-adaptive zones.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from engines.order_flow import VolumeProfileResult, compute_atr


def compute_session_vwap(df: pd.DataFrame) -> np.ndarray:
    t = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = np.maximum(df["tick_volume"].to_numpy(dtype=np.float64), 1.0)
    typ = (h + l + c) / 3.0
    days = t // 86400
    vwap = np.zeros(len(df), dtype=np.float64)
    cum_pv = cum_v = 0.0
    cur_d = -1
    for i in range(len(df)):
        if days[i] != cur_d:
            cur_d = int(days[i])
            cum_pv = cum_v = 0.0
        cum_pv += typ[i] * v[i]
        cum_v += v[i]
        vwap[i] = cum_pv / cum_v
    return vwap


def analyze_support_resistance(df: pd.DataFrame, vp: VolumeProfileResult, tf: str) -> dict[str, Any]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    n = len(df)
    atr14 = compute_atr(df, 14)
    cur_atr = max(float(atr14[-1]), 1e-6)
    c_last = float(c[-1])

    # F. EMA Dynamic S/R
    ema20 = float(pd.Series(c).ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = float(pd.Series(c).ewm(span=50, adjust=False).mean().iloc[-1])
    ema200 = float(pd.Series(c).ewm(span=200, adjust=False).mean().iloc[-1])

    # E. Session VWAP
    vwap_arr = compute_session_vwap(df)
    cur_vwap = float(vwap_arr[-1])

    # A. Causal Swing Pivot Detection (left=3, right=3 confirmed only at j+3 < n)
    pivots: list[tuple[str, int, float]] = []
    scan_start = max(3, n - 400)
    for j in range(scan_start, n - 3):
        if h[j] >= np.max(h[j - 3 : j + 1]) and h[j] > np.max(h[j + 1 : j + 4]):
            pivots.append(("RES", j, float(h[j])))
        if l[j] <= np.min(l[j - 3 : j + 1]) and l[j] < np.min(l[j + 1 : j + 4]):
            pivots.append(("SUP", j, float(l[j])))

    # Add Volume Profile levels (D), Session VWAP (E), EMA Dynamic S/R (F) into candidate level pool
    raw_levels: list[tuple[float, str]] = [(p[2], f"PIVOT_{p[0]}") for p in pivots]
    raw_levels.extend([
        (vp.poc, "VP_POC"),
        (vp.vah, "VP_VAH"),
        (vp.val, "VP_VAL"),
        (cur_vwap, "SESSION_VWAP"),
        (ema50, "EMA50_DYNAMIC"),
        (ema200, "EMA200_DYNAMIC"),
    ])
    for hv in vp.hvn_levels:
        raw_levels.append((hv, "VP_HVN"))

    # C. Price Clustering + B. ATR Adaptive Zones (merge levels within 0.65 * cur_atr)
    raw_levels.sort(key=lambda x: x[0])
    clusters: list[list[tuple[float, str]]] = []
    tol = 0.65 * cur_atr
    for lvl, tag in raw_levels:
        if not clusters or (lvl - clusters[-1][-1][0]) > tol:
            clusters.append([(lvl, tag)])
        else:
            clusters[-1].append((lvl, tag))

    zones: list[dict[str, Any]] = []
    for cl in clusters:
        prices = [x[0] for x in cl]
        tags = sorted(set(x[1] for x in cl))
        mid = float(np.mean(prices))
        # B. ATR Adaptive width: expand single-point cluster to at least 0.35*ATR, cap at 1.2*ATR
        half_w = max(0.20 * cur_atr, min(0.60 * cur_atr, 0.5 * (max(prices) - min(prices)) + 0.15 * cur_atr))
        zlo = round(mid - half_w, 3)
        zhi = round(mid + half_w, 3)

        # H. Touch Count & G. Rejection Strength & I/J. Breakout / Failed Breakout
        touches = 0
        strong_rejections = 0
        breakouts = 0
        failed_breakouts = 0
        win_bars = range(max(0, n - 250), n)
        for k in win_bars:
            if l[k] <= zhi and h[k] >= zlo:
                touches += 1
                bar_rng = max(float(h[k] - l[k]), 1e-9)
                lw = min(o[k], c[k]) - l[k]
                hw = h[k] - max(o[k], c[k])
                if (c[k] > zhi and lw >= 0.45 * bar_rng) or (c[k] < zlo and hw >= 0.45 * bar_rng):
                    strong_rejections += 1
            if k >= 1:
                if (c[k - 1] <= zhi < c[k]) or (c[k - 1] >= zlo > c[k]):
                    breakouts += 1
                # Failed breakout: closed back inside/opposite within 2 bars
                if k >= 2 and ((c[k - 1] > zhi and c[k] < zlo) or (c[k - 1] < zlo and c[k] > zhi)):
                    failed_breakouts += 1

        # Require multi-source or multi-touch (never single high/low point)
        if len(cl) < 2 and touches < 2:
            continue

        ztype = "DEMAND" if mid <= c_last else "SUPPLY"
        zones.append({
            "type": ztype,
            "timeframe": tf,
            "low": zlo,
            "high": zhi,
            "midpoint": round(mid, 3),
            "cluster_density": len(cl),
            "touches": touches,
            "strong_rejections": strong_rejections,
            "breakouts": breakouts,
            "failed_breakouts": failed_breakouts,
            "tags": tags,
        })

    return {
        "timeframe": tf,
        "atr14": round(cur_atr, 4),
        "vwap": round(cur_vwap, 3),
        "ema20": round(ema20, 3),
        "ema50": round(ema50, 3),
        "ema200": round(ema200, 3),
        "zones": zones,
    }
