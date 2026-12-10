"""Shared causal zone detection + touch/outcome feature extraction (Zone-Only).

Powers ``research_high_rr_bounces.py``, ``engines/adaptive_benchmark.py`` and
``build_llm_dataset_v2.py`` so they share one causal definition of:
  * zone creation (FVG + displacement Order Block)
  * first-touch detection
  * 5 feature dimensions (depth, delta, trend/sweep, rejection/displacement,
    session/volatility)
  * forward favorable excursion measured in zone-width R (research only)

Strictly causal (closed bars only) and Zone-Only (no Entry/SL/TP/RR).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from engines.order_flow import compute_atr

# Session buckets in UTC hours (matches existing research: research_zone_delta_sessions.py)
SESSION_BUCKETS = {
    "ASIAN": (0, 6),
    "LONDON": (7, 11),
    "NY": (12, 17),
    "OFF": (18, 23),
}


def close_location_delta(df: pd.DataFrame) -> np.ndarray:
    """Close-location delta proxy (volume-scaled): + = buy pressure, - = sell.

    Clearly a PROXY (no real bid/ask tape); used when tick data is unavailable.
    """
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    if "tick_volume" in df.columns:
        v = df["tick_volume"].to_numpy(dtype=np.float64)
    else:
        v = np.ones(len(c), dtype=np.float64)
    rng = np.maximum(h - l, 1e-9)
    pos = (c - l) / rng
    return v * (2.0 * pos - 1.0)


def _session_of(hour: int) -> str:
    for name, (lo, hi) in SESSION_BUCKETS.items():
        if lo <= hour <= hi:
            return name
    return "OFF"


def detect_causal_zones(
    df: pd.DataFrame,
    atr: np.ndarray,
    min_width_atr: float = 0.15,
    max_width_atr: float = 1.8,
) -> list[dict[str, Any]]:
    """Detect FVG + displacement OB zones causally (bar k uses bars <= k)."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    n = len(df)
    zones: list[dict[str, Any]] = []
    for k in range(2, n):
        a = max(float(atr[k]), 1e-6)
        disp = abs(float(c[k] - o[k])) >= 1.1 * a

        # Bullish FVG: l[k] > h[k-2]
        if l[k] > h[k - 2] and (l[k] - h[k - 2]) >= min_width_atr * a:
            zlo, zhi = float(h[k - 2]), float(l[k])
            if (zhi - zlo) <= max_width_atr * a:
                zones.append({"type": "DEMAND", "sub_type": "FVG", "low": zlo, "high": zhi,
                              "origin_idx": k, "time": int(t[k]), "has_displacement": disp, "has_sweep": False})
        # Bearish FVG: h[k] < l[k-2]
        if h[k] < l[k - 2] and (l[k - 2] - h[k]) >= min_width_atr * a:
            zlo, zhi = float(h[k]), float(l[k - 2])
            if (zhi - zlo) <= max_width_atr * a:
                zones.append({"type": "SUPPLY", "sub_type": "FVG", "low": zlo, "high": zhi,
                              "origin_idx": k, "time": int(t[k]), "has_displacement": disp, "has_sweep": False})
        # Bullish OB: bullish displacement bar k preceded by bearish bar k-1
        if (c[k] - o[k]) >= 1.1 * a and c[k - 1] < o[k - 1]:
            zlo, zhi = float(l[k - 1]), float(max(o[k - 1], c[k - 1]))
            if min_width_atr * a <= (zhi - zlo) <= max_width_atr * a:
                zones.append({"type": "DEMAND", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                              "origin_idx": k, "time": int(t[k]), "has_displacement": True, "has_sweep": False})
        # Bearish OB: bearish displacement bar k preceded by bullish bar k-1
        if (o[k] - c[k]) >= 1.1 * a and c[k - 1] > o[k - 1]:
            zlo, zhi = float(min(o[k - 1], c[k - 1])), float(h[k - 1])
            if min_width_atr * a <= (zhi - zlo) <= max_width_atr * a:
                zones.append({"type": "SUPPLY", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                              "origin_idx": k, "time": int(t[k]), "has_displacement": True, "has_sweep": False})
    return zones


def collect_zone_touch_records(
    df: pd.DataFrame,
    atr: np.ndarray,
    delta: np.ndarray | None = None,
    horizon: int = 12,
    min_origin_age: int = 2,
    max_age: int = 120,
) -> list[dict[str, Any]]:
    """Walk bars causally; for each *first touch* of a fresh zone record features
    and the forward favorable excursion measured in zone-width R (research only)."""
    n = len(df)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)

    if delta is None:
        delta = close_location_delta(df)
    d = np.asarray(delta, dtype=np.float64)

    abs_d = np.abs(d)
    mean_abs_20 = np.nan_to_num(
        pd.Series(abs_d).rolling(20, min_periods=10).mean().shift(1).to_numpy(dtype=np.float64),
        nan=1.0,
    )
    mean_abs_20 = np.maximum(mean_abs_20, 1e-6)
    d1 = np.roll(d, 1); d2 = np.roll(d, 2); d3 = np.roll(d, 3)

    roll_low_10 = pd.Series(l).rolling(10).min().shift(1).to_numpy(dtype=np.float64)
    roll_high_10 = pd.Series(h).rolling(10).max().shift(1).to_numpy(dtype=np.float64)
    ema20 = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy(dtype=np.float64)
    ema50 = pd.Series(c).ewm(span=50, adjust=False).mean().to_numpy(dtype=np.float64)
    atr_roll = pd.Series(atr).rolling(200, min_periods=50).mean().to_numpy(dtype=np.float64)

    hours = np.array([datetime.fromtimestamp(int(tt), tz=timezone.utc).hour for tt in t], dtype=np.int32)
    rng = np.maximum(h - l, 1e-9)
    close_pos = (c - l) / rng

    active: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []

    for i in range(3, n - horizon):
        a = max(float(atr[i]), 1e-6)
        k = i - 1

        # ---- create zones causally at bar k (uses bars <= k) ----
        disp_k = abs(float(c[k] - o[k])) >= 1.1 * a
        if l[k] > h[k - 2] and (l[k] - h[k - 2]) >= 0.15 * a and (l[k] - h[k - 2]) <= 1.8 * a:
            active.append({"type": "DEMAND", "sub_type": "FVG", "low": float(h[k - 2]), "high": float(l[k]),
                           "origin_idx": k, "time": int(t[k]), "has_displacement": disp_k, "tested": False})
        if h[k] < l[k - 2] and (l[k - 2] - h[k]) >= 0.15 * a and (l[k - 2] - h[k]) <= 1.8 * a:
            active.append({"type": "SUPPLY", "sub_type": "FVG", "low": float(h[k]), "high": float(l[k - 2]),
                           "origin_idx": k, "time": int(t[k]), "has_displacement": disp_k, "tested": False})
        if (c[k] - o[k]) >= 1.1 * a and c[k - 1] < o[k - 1]:
            zlo, zhi = float(l[k - 1]), float(max(o[k - 1], c[k - 1]))
            if 0.15 * a <= (zhi - zlo) <= 1.8 * a:
                active.append({"type": "DEMAND", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                               "origin_idx": k, "time": int(t[k]), "has_displacement": True, "tested": False})
        if (o[k] - c[k]) >= 1.1 * a and c[k - 1] > o[k - 1]:
            zlo, zhi = float(min(o[k - 1], c[k - 1])), float(h[k - 1])
            if 0.15 * a <= (zhi - zlo) <= 1.8 * a:
                active.append({"type": "SUPPLY", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                               "origin_idx": k, "time": int(t[k]), "has_displacement": True, "tested": False})

        # ---- prune stale / invalidated / already-tested zones ----
        kept: list[dict[str, Any]] = []
        for z in active:
            if (i - z["origin_idx"]) > max_age or z["tested"]:
                continue
            if z["type"] == "DEMAND" and c[k] < z["low"] - 0.15 * a:
                continue
            if z["type"] == "SUPPLY" and c[k] > z["high"] + 0.15 * a:
                continue
            kept.append(z)
        active = kept

        # ---- first touch detection ----
        for z in active:
            if (i - z["origin_idx"]) < min_origin_age:
                continue
            touched = (z["type"] == "DEMAND" and l[i] <= z["high"] and h[i] >= z["low"]) or \
                      (z["type"] == "SUPPLY" and h[i] >= z["low"] and l[i] <= z["high"])
            if not touched:
                continue
            z["tested"] = True
            records.append(_build_record(
                df, i, z, a, atr, d, d1, d2, d3, mean_abs_20, roll_low_10, roll_high_10,
                ema20, ema50, hours, close_pos, horizon, atr_roll,
            ))
            break  # at most one touch per bar (matches existing research)

    return records


def _build_record(
    df: pd.DataFrame, i: int, z: dict[str, Any], a: float, atr: np.ndarray,
    d: np.ndarray, d1: np.ndarray, d2: np.ndarray, d3: np.ndarray, mean_abs_20: np.ndarray,
    roll_low_10: np.ndarray, roll_high_10: np.ndarray,
    ema20: np.ndarray, ema50: np.ndarray, hours: np.ndarray, close_pos: np.ndarray,
    horizon: int, atr_roll: np.ndarray,
) -> dict[str, Any]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    n = len(df)

    ztype = z["type"]
    zlo, zhi = z["low"], z["high"]
    width = max(zhi - zlo, 1e-9)
    R = max(width, 0.5 * a)

    # ---- dimension 1: zone depth ----
    if ztype == "DEMAND":
        depth_from_bottom = (l[i] - zlo) / width  # 0 = at bottom, 1 = at top
        broke_close = bool(c[i] < zlo - 0.1 * a)
    else:
        depth_from_bottom = (zhi - h[i]) / width  # 0 = at top (supply), 1 = at bottom
        broke_close = bool(c[i] > zhi + 0.1 * a)
    if broke_close:
        depth_bucket = "BROKE_CLOSE"
    elif depth_from_bottom <= 0.25:
        depth_bucket = "BOTTOM_25%"
    elif depth_from_bottom <= 0.60:
        depth_bucket = "MID_25_60%"
    else:
        depth_bucket = "TOP_60_100%"

    # ---- dimension 2: delta patterns at touch bar ----
    is_bull = ztype == "DEMAND"
    if is_bull:
        flip2 = bool(d[i] > 0 and d1[i] > 0 and d2[i] < 0 and d3[i] < 0)
        surge = bool(d[i] >= 1.5 * mean_abs_20[i] and d1[i] < 0 and d2[i] < 0)
        absorb = bool(d1[i] <= -1.3 * mean_abs_20[i] and min(l[i], l[i - 1]) <= roll_low_10[i] + 0.2
                      and d[i] > 0 and c[i] > o[i] and close_pos[i] >= 0.55)
    else:
        flip2 = bool(d[i] < 0 and d1[i] < 0 and d2[i] > 0 and d3[i] > 0)
        surge = bool(d[i] <= -1.5 * mean_abs_20[i] and d1[i] > 0 and d2[i] > 0)
        absorb = bool(d1[i] >= 1.3 * mean_abs_20[i] and max(h[i], h[i - 1]) >= roll_high_10[i] - 0.2
                      and d[i] < 0 and c[i] < o[i] and close_pos[i] <= 0.45)

    # ---- dimension 4: rejection / displacement ----
    bar_rng = max(h[i] - l[i], 1e-9)
    if is_bull:
        reject_atr = (min(o[i], c[i]) - l[i]) / a  # lower-wick rejection
    else:
        reject_atr = (h[i] - max(o[i], c[i])) / a  # upper-wick rejection

    # 10-bar sweep before touch
    swept = bool((is_bull and l[i] <= roll_low_10[i]) or ((not is_bull) and h[i] >= roll_high_10[i]))

    # ---- dimension 3: trend ----
    trend = "SIDEWAY"
    if c[i] > ema20[i] > ema50[i]:
        trend = "BULLISH"
    elif c[i] < ema20[i] < ema50[i]:
        trend = "BEARISH"

    # ---- dimension 5: session + volatility regime ----
    session = _session_of(int(hours[i]))
    kill_zone = session in ("LONDON", "NY")
    rel_atr = a / max(float(atr_roll[i]) if not np.isnan(atr_roll[i]) else a, 1e-9)
    if rel_atr >= 1.25:
        vol_regime = "HIGH"
    elif rel_atr <= 0.80:
        vol_regime = "LOW"
    else:
        vol_regime = "MID"

    # ---- forward outcome (favorable excursion in R) ----
    if is_bull:
        ref = max(zlo, min(zhi, l[i])) if not broke_close else c[i]
    else:
        ref = max(zlo, min(zhi, h[i])) if not broke_close else c[i]
    mfe_r = 0.0
    broke = broke_close
    for f in range(i + 1, min(n, i + 1 + horizon)):
        if is_bull:
            fav = (h[f] - ref) / R
            inval = c[f] < zlo - 0.2 * a
        else:
            fav = (ref - l[f]) / R
            inval = c[f] > zhi + 0.2 * a
        mfe_r = max(mfe_r, fav)
        if inval:
            broke = True
            break

    return {
        "type": ztype,
        "sub_type": z["sub_type"],
        "low": round(zlo, 3),
        "high": round(zhi, 3),
        "width": round(width, 3),
        "width_atr": round(width / a, 3),
        "origin_idx": int(z["origin_idx"]),
        "time": int(z["time"]),
        "touch_idx": int(i),
        "touch_time": int(df["time"].iloc[i]),
        "has_displacement": bool(z["has_displacement"]),
        "depth_bucket": depth_bucket,
        "depth": round(float(np.clip(depth_from_bottom, -0.5, 1.5)), 3),
        "delta_flip2": flip2,
        "delta_surge": surge,
        "delta_absorption": absorb,
        "sweep": swept,
        "reject_atr": round(reject_atr, 3),
        "trend": trend,
        "session": session,
        "kill_zone": kill_zone,
        "vol_regime": vol_regime,
        "mfe_r": round(mfe_r, 3),
        "broke": broke,
    }
