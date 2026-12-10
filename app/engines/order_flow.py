"""Order Flow Engine (Causal, Closed-Bar Only).
Strictly distinguishes Real Bid/Ask Volume from Tick Volume Proxy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass
class VolumeProfileResult:
    poc: float
    vah: float
    val: float
    bin_edges: np.ndarray
    bin_volumes: np.ndarray
    hvn_levels: list[float]
    is_tick_volume_proxy: bool


def compute_atr(df: pd.DataFrame, period: int = 14) -> np.ndarray:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    tr[0] = h[0] - l[0]
    return pd.Series(tr).rolling(period, min_periods=1).mean().to_numpy()


def compute_volume_profile(df: pd.DataFrame, lookback: int = 300, n_bins: int = 24) -> VolumeProfileResult:
    sub = df.tail(lookback)
    h = sub["high"].to_numpy(dtype=np.float64)
    l = sub["low"].to_numpy(dtype=np.float64)
    c = sub["close"].to_numpy(dtype=np.float64)
    has_real = "real_volume" in sub.columns and bool((sub["real_volume"] > 0).any())
    vol = sub["real_volume"].to_numpy(dtype=np.float64) if has_real else sub["tick_volume"].to_numpy(dtype=np.float64)

    p_min, p_max = float(np.min(l)), float(np.max(h))
    if p_max <= p_min:
        p_max = p_min + 0.1
    edges = np.linspace(p_min, p_max, n_bins + 1)
    bidx = np.clip(np.digitize(c, edges) - 1, 0, n_bins - 1)
    hist = np.bincount(bidx, weights=vol, minlength=n_bins).astype(np.float64)

    poc_bin = int(np.argmax(hist))
    poc = float(0.5 * (edges[poc_bin] + edges[poc_bin + 1]))

    tot = float(np.sum(hist))
    lo_b = hi_b = poc_bin
    acc = float(hist[poc_bin])
    while tot > 0 and acc < 0.70 * tot and (lo_b > 0 or hi_b < n_bins - 1):
        lv = hist[lo_b - 1] if lo_b > 0 else -1.0
        rv = hist[hi_b + 1] if hi_b < n_bins - 1 else -1.0
        if rv >= lv:
            hi_b += 1
            acc += float(hist[hi_b])
        else:
            lo_b -= 1
            acc += float(hist[lo_b])
    val = float(edges[lo_b])
    vah = float(edges[hi_b + 1])

    mean_v = float(np.mean(hist)) if n_bins > 0 else 0.0
    hvn_levels = [float(0.5 * (edges[b] + edges[b + 1])) for b in range(n_bins) if hist[b] >= 1.35 * mean_v]

    return VolumeProfileResult(
        poc=round(poc, 3),
        vah=round(vah, 3),
        val=round(val, 3),
        bin_edges=edges,
        bin_volumes=hist,
        hvn_levels=hvn_levels,
        is_tick_volume_proxy=not has_real,
    )


def analyze_order_flow(df: pd.DataFrame, lookback: int = 300) -> dict[str, Any]:
    """Analyze Order Flow signals causally on closed bars."""
    has_real = "real_volume" in df.columns and bool((df["real_volume"] > 0).any())
    vol_col = "real_volume" if has_real else "tick_volume"

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df[vol_col].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    atr14 = compute_atr(df, 14)

    rng = np.maximum(h - l, 1e-9)
    buy_ratio = (c - l) / rng
    sell_ratio = (h - c) / rng
    buy_pressure = v * buy_ratio
    sell_pressure = v * sell_ratio
    delta_proxy = buy_pressure - sell_pressure
    avg_vol = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()

    vp = compute_volume_profile(df, lookback=lookback, n_bins=24)
    events: list[dict[str, Any]] = []

    start_i = max(25, len(df) - lookback)
    for i in range(start_i, len(df)):
        atr = float(atr14[i])
        if atr <= 0 or avg_vol[i] <= 0:
            continue
        vol_ratio = float(v[i] / avg_vol[i])
        bar_rng = float(h[i] - l[i])
        body = abs(float(c[i] - o[i]))
        lo_wick = float(min(o[i], c[i]) - l[i])
        hi_wick = float(h[i] - max(o[i], c[i]))

        # 1. Volume Climax
        if vol_ratio >= 2.2:
            events.append({
                "bar_idx": i,
                "time": int(t[i]),
                "kind": "VOLUME_CLIMAX",
                "side": "BULLISH" if c[i] >= o[i] else "BEARISH",
                "price_low": round(float(l[i]), 3),
                "price_high": round(float(h[i]), 3),
                "vol_ratio": round(vol_ratio, 2),
            })

        # 2. Absorption (high volume + long rejection wick >= 55% of bar)
        if vol_ratio >= 1.6 and bar_rng >= 1.2 * atr:
            if lo_wick >= 0.55 * bar_rng:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "ABSORPTION_DEMAND",
                    "side": "BULLISH",
                    "price_low": round(float(l[i]), 3),
                    "price_high": round(float(l[i] + lo_wick), 3),
                    "vol_ratio": round(vol_ratio, 2),
                })
            elif hi_wick >= 0.55 * bar_rng:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "ABSORPTION_SUPPLY",
                    "side": "BEARISH",
                    "price_low": round(float(h[i] - hi_wick), 3),
                    "price_high": round(float(h[i]), 3),
                    "vol_ratio": round(vol_ratio, 2),
                })

        # 3. Exhaustion (high volume spike followed by reversal candle)
        if i >= start_i + 1 and (v[i - 1] / max(avg_vol[i - 1], 1.0)) >= 2.0:
            if c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] < (o[i - 1] + c[i - 1]) * 0.5:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "EXHAUSTION_TOP",
                    "side": "BEARISH",
                    "price_low": round(float(l[i]), 3),
                    "price_high": round(float(h[i - 1]), 3),
                    "vol_ratio": round(float(v[i - 1] / avg_vol[i - 1]), 2),
                })
            elif c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] > (o[i - 1] + c[i - 1]) * 0.5:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "EXHAUSTION_BOTTOM",
                    "side": "BULLISH",
                    "price_low": round(float(l[i - 1]), 3),
                    "price_high": round(float(h[i]), 3),
                    "vol_ratio": round(float(v[i - 1] / avg_vol[i - 1]), 2),
                })

        # 4. Volume Imbalance (strong directional delta proxy + displacement)
        if vol_ratio >= 1.4 and body >= 0.65 * bar_rng and bar_rng >= 1.3 * atr:
            events.append({
                "bar_idx": i,
                "time": int(t[i]),
                "kind": "VOLUME_IMBALANCE",
                "side": "BULLISH" if c[i] > o[i] else "BEARISH",
                "price_low": round(float(l[i]), 3),
                "price_high": round(float(h[i]), 3),
                "vol_ratio": round(vol_ratio, 2),
            })

        # 5. Volume Divergence (new 20-bar extreme with lower volume than prior extreme)
        if i >= start_i + 20:
            prev_hi_idx = int(np.argmax(h[i - 20 : i])) + (i - 20)
            prev_lo_idx = int(np.argmin(l[i - 20 : i])) + (i - 20)
            if h[i] > h[prev_hi_idx] and v[i] < 0.75 * v[prev_hi_idx]:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "VOLUME_DIVERGENCE_BEAR",
                    "side": "BEARISH",
                    "price_low": round(float(c[i]), 3),
                    "price_high": round(float(h[i]), 3),
                    "vol_ratio": round(vol_ratio, 2),
                })
            if l[i] < l[prev_lo_idx] and v[i] < 0.75 * v[prev_lo_idx]:
                events.append({
                    "bar_idx": i,
                    "time": int(t[i]),
                    "kind": "VOLUME_DIVERGENCE_BULL",
                    "side": "BULLISH",
                    "price_low": round(float(l[i]), 3),
                    "price_high": round(float(c[i]), 3),
                    "vol_ratio": round(vol_ratio, 2),
                })

    return {
        "volume_source": "REAL_VOLUME" if has_real else "TICK_VOLUME_PROXY",
        "volume_delta_method": "REAL_BID_ASK" if has_real else "CLOSE_LOCATION_PROXY",
        "aggressive_buy_sell_status": "AVAILABLE" if has_real else "UNAVAILABLE_NO_TICK_BID_ASK",
        "volume_profile": vp,
        "recent_delta_proxy_sum": round(float(np.sum(delta_proxy[-20:])), 2),
        "recent_buy_pressure_pct": round(
            100.0 * float(np.sum(buy_pressure[-20:])) / max(float(np.sum(v[-20:])), 1.0), 2
        ),
        "events": events,
    }
