"""Liquidity Wall / Open-Interest Proxy Analyzer.

XAUUSDm is an MT5 CFD, so *real exchange Open Interest is not available*.
This module therefore derives Liquidity Walls from the Tick-Volume Proxy
(volume-profile of tick volume) and labels every level explicitly as a
``TICK_VOLUME_PROXY``. It never fabricates real OI data and never computes or
recommends Entry / SL / TP / RR (Zone-Only).
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from config import setup_logger

log = setup_logger("mza.oi")

PROXY_LABEL = "TICK_VOLUME_PROXY"


def _volume_column(df: pd.DataFrame) -> tuple[str, bool]:
    """Return the volume column and whether it is a proxy (not real bid/ask)."""
    if "real_volume" in df.columns and bool((df["real_volume"] > 0).any()):
        return "real_volume", False
    if "tick_volume" in df.columns:
        return "tick_volume", True
    return None, True


def detect_liquidity_walls(
    df: pd.DataFrame,
    lookback: int = 300,
    n_bins: int = 40,
    strength_mult: float = 1.5,
) -> list[dict[str, Any]]:
    """Detect price levels with above-average tick-volume (liquidity walls).

    A wall is any volume-profile bin whose volume >= ``strength_mult`` * mean
    bin volume. Each wall is labelled ``TICK_VOLUME_PROXY`` (never real OI).
    """
    sub = df.tail(lookback).reset_index(drop=True)
    if sub.empty or len(sub) < 10:
        return []

    vol_col, is_proxy = _volume_column(sub)
    if vol_col is None:
        v = np.ones(len(sub), dtype=np.float64)
    else:
        v = sub[vol_col].to_numpy(dtype=np.float64)

    h = sub["high"].to_numpy(dtype=np.float64)
    l = sub["low"].to_numpy(dtype=np.float64)
    c = sub["close"].to_numpy(dtype=np.float64)

    p_min, p_max = float(np.min(l)), float(np.max(h))
    if p_max <= p_min:
        p_max = p_min + 0.1
    edges = np.linspace(p_min, p_max, n_bins + 1)
    bidx = np.clip(np.digitize(c, edges) - 1, 0, n_bins - 1)
    hist = np.bincount(bidx, weights=v, minlength=n_bins).astype(np.float64)

    mean_v = float(np.mean(hist)) if n_bins > 0 else 0.0
    if mean_v <= 0:
        return []

    walls: list[dict[str, Any]] = []
    for b in range(n_bins):
        if hist[b] >= strength_mult * mean_v:
            walls.append({
                "price": round(float(0.5 * (edges[b] + edges[b + 1])), 3),
                "bin_low": round(float(edges[b]), 3),
                "bin_high": round(float(edges[b + 1]), 3),
                "volume": float(hist[b]),
                "strength": round(float(hist[b] / mean_v), 2),
                "source": PROXY_LABEL if is_proxy else "REAL_VOLUME",
                "is_proxy": is_proxy,
            })
    walls.sort(key=lambda w: (-w["strength"], w["price"]))
    return walls


def overlap_with_zones(
    walls: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    atr: float = 1.0,
    tolerance_atr: float = 0.25,
) -> list[dict[str, Any]]:
    """Annotate each wall with the Supply/Demand zones (and S/R levels) it overlaps."""
    tol = max(tolerance_atr * atr, 1e-6)
    for w in walls:
        hits = []
        for z in zones:
            zlo = float(z.get("low", z.get("high", w["price"])))
            zhi = float(z.get("high", z.get("low", w["price"])))
            if (zlo - tol) <= w["price"] <= (zhi + tol):
                hits.append({
                    "id": z.get("id"),
                    "type": z.get("type"),
                    "timeframe": z.get("timeframe"),
                })
        w["overlaps_zones"] = hits
        w["overlap_count"] = len(hits)
    return walls


def analyze_oi_proxy(
    df: pd.DataFrame,
    zones: list[dict[str, Any]],
    sr_levels: list[dict[str, Any]] | None = None,
    lookback: int = 300,
    n_bins: int = 40,
    strength_mult: float = 1.5,
    atr: float = 1.0,
    max_walls: int = 7,
) -> dict[str, Any]:
    """Full Liquidity-Wall (proxy) analysis for a timeframe.

    Returns walls (proxy-labelled), their overlap with zones and S/R levels,
    and an explicit disclosure that this is NOT real exchange OI.
    """
    walls = detect_liquidity_walls(df, lookback=lookback, n_bins=n_bins, strength_mult=strength_mult)
    overlap_with_zones(walls, zones, atr=atr)

    sr_hits = []
    for w in walls:
        matched = []
        for sr in (sr_levels or []):
            srlo = float(sr.get("low", sr.get("high", w["price"])))
            srhi = float(sr.get("high", sr.get("low", w["price"])))
            tol = max(0.25 * atr, 1e-6)
            if (srlo - tol) <= w["price"] <= (srhi + tol):
                matched.append({"type": sr.get("type"), "timeframe": sr.get("timeframe")})
        w["overlaps_sr"] = matched

    return {
        "source": PROXY_LABEL,
        "is_proxy": True,
        "disclosure": (
            "Liquidity Walls are derived from MT5 tick-volume profile, NOT real "
            "exchange Open Interest. All levels are proxies and must not be "
            "interpreted as actual OI."
        ),
        "n_bins": n_bins,
        "strength_mult": strength_mult,
        "walls": walls[:max_walls],
        "wall_count": len(walls),
    }
