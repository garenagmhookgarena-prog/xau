"""Chart, Liquidity Heatmap (Tick-Density & Zone Pool Proxy), Volume Profile,
and Footprint data aggregator for the TradingView-style Standalone Terminal.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

from config import OUTPUT_DIR, SYMBOL
from engines.footprint import TF_MAP, compute_footprint_from_data
from engines.ict_master_overlays import compute_ict_master_suite
from engines.wyckoff_signals import scan_chart_signals

COMMON_FILES = Path.home() / "AppData" / "Roaming" / "MetaQuotes" / "Terminal" / "Common" / "Files"


def compute_heatmap_and_vp(
    bars_df: pd.DataFrame,
    zones: list[dict[str, Any]],
    step: float = 0.5,
    heat_bars: int = 60,
) -> dict[str, Any]:
    """Compute thermal liquidity heatmap grid & Volume Profile from OHLCV + unmitigated zones."""
    if bars_df.empty:
        return {"step": step, "min_price": 0.0, "max_price": 0.0, "vp": [], "poc": 0.0, "heat_cells": []}

    step = max(float(step), 0.25)
    lo_all = float(bars_df["low"].min())
    hi_all = float(bars_df["high"].max())
    min_bin = round(np.floor(lo_all / step) * step, 2)
    max_bin = round(np.ceil(hi_all / step) * step, 2)

    # Cap total bins to <= 160 for fast Canvas rendering
    n_bins = int(round((max_bin - min_bin) / step)) + 1
    if n_bins > 160:
        step = round((hi_all - lo_all) / 120.0, 2)
        step = max(step, 0.5)
        min_bin = round(np.floor(lo_all / step) * step, 2)
        max_bin = round(np.ceil(hi_all / step) * step, 2)
        n_bins = int(round((max_bin - min_bin) / step)) + 1

    vp_bins = np.zeros(n_bins, dtype=float)
    n_bars = len(bars_df)
    # Heat matrix: [bar_idx, bin_idx]
    heat = np.zeros((n_bars, n_bins), dtype=float)

    highs = bars_df["high"].to_numpy(dtype=float)
    lows = bars_df["low"].to_numpy(dtype=float)
    closes = bars_df["close"].to_numpy(dtype=float)
    vols = bars_df["tick_volume"].to_numpy(dtype=float) if "tick_volume" in bars_df.columns else np.ones(n_bars)

    # 1. Distribute each bar's tick_volume across its high-low bins & build decaying forward liquidity trail
    for i in range(n_bars):
        b_lo = max(0, int(round((lows[i] - min_bin) / step)))
        b_hi = min(n_bins - 1, int(round((highs[i] - min_bin) / step)))
        span = max(1, b_hi - b_lo + 1)
        per_bin_v = vols[i] / span
        vp_bins[b_lo : b_hi + 1] += per_bin_v
        # Close bin gets extra weight (resting activity)
        b_cl = min(n_bins - 1, max(0, int(round((closes[i] - min_bin) / step))))
        vp_bins[b_cl] += per_bin_v * 0.5

        heat[i, b_lo : b_hi + 1] += per_bin_v
        heat[i, b_cl] += per_bin_v * 0.8

    # Subtle core-zone liquidity hint (0.25x, slim 1-2 bins around midpoint so it doesn't overpower ticks)
    for z in zones:
        if z.get("status") == "INVALIDATED":
            continue
        mid_b = int(round((float(z["midpoint"]) - min_bin) / step))
        z_lo = max(0, mid_b - 1)
        z_hi = min(n_bins - 1, mid_b + 1)
        boost = 0.25 * (float(z.get("score", 60.0)) / 100.0) * float(np.percentile(vols, 75) if len(vols) else 100.0)
        if z.get("status") == "WEAKENED":
            boost *= 0.35
        heat[:, z_lo : z_hi + 1] += boost

    # Rolling trail so tick liquidity clusters appear across the chart
    for i in range(1, n_bars):
        heat[i] = np.maximum(heat[i], heat[i - 1] * 0.78)

    # Normalize using 92nd percentile so real tick activity shows across the whole chart
    vmax = float(np.percentile(heat[heat > 0], 92)) if np.any(heat > 0) else 1.0
    vmax = max(vmax, 1e-6)
    norm_heat = np.clip(heat / vmax, 0.0, 1.0)

    # Export cells >= 0.10 for last `heat_bars` bars
    start_hm = max(0, n_bars - max(30, min(heat_bars, 300)))
    heat_cells = [[] for _ in range(start_hm)]
    for i in range(start_hm, n_bars):
        row_cells = []
        for b in range(n_bins):
            val = float(norm_heat[i, b])
            if val >= 0.10:
                row_cells.append([b, round(val, 2)])
        heat_cells.append(row_cells)

    vp_max = float(vp_bins.max()) if len(vp_bins) else 1.0
    vp_max = max(vp_max, 1e-6)
    poc_idx = int(np.argmax(vp_bins)) if len(vp_bins) else 0
    poc_price = round(min_bin + poc_idx * step, 2)

    # Compute VAH / VAL (70% Value Area)
    tot_vp = float(vp_bins.sum())
    lo_b = hi_b = poc_idx
    acc = float(vp_bins[poc_idx]) if n_bins > 0 else 0.0
    while tot_vp > 0 and acc < 0.70 * tot_vp and (lo_b > 0 or hi_b < n_bins - 1):
        lv = float(vp_bins[lo_b - 1]) if lo_b > 0 else -1.0
        rv = float(vp_bins[hi_b + 1]) if hi_b < n_bins - 1 else -1.0
        if rv >= lv:
            hi_b += 1
            acc += rv
        else:
            lo_b -= 1
            acc += lv
    val_price = round(min_bin + lo_b * step, 2)
    vah_price = round(min_bin + (hi_b + 1) * step, 2)

    # Extract top crisp horizontal liquidity bands (Bookmap/screenshot style)
    start_hm = max(0, n_bars - max(20, min(heat_bars, 300)))
    sub_heat = heat[start_hm:, :].mean(axis=0)
    sh_max = float(sub_heat.max()) if len(sub_heat) else 1.0
    sh_max = max(sh_max, 1e-6)
    # Pick top 7 well-spaced price bands
    ranked_bins = sorted(range(n_bins), key=lambda b: float(sub_heat[b]), reverse=True)
    heat_bands = []
    min_sep_bins = max(3, int(round(4.0 / step)))
    used_bins: list[int] = []
    for b in ranked_bins:
        strength = float(sub_heat[b] / sh_max)
        if strength < 0.18:
            break
        if any(abs(b - ub) < min_sep_bins for ub in used_bins):
            continue
        used_bins.append(b)
        p_mid = min_bin + b * step
        half_w = max(step * 1.2, 1.5 if strength >= 0.65 else 0.8)
        heat_bands.append({
            "low": round(p_mid - half_w, 2),
            "high": round(p_mid + half_w, 2),
            "price": round(p_mid, 2),
            "strength": round(strength, 2),
            "start_idx": start_hm,
            "end_idx": n_bars - 1,
        })
        if len(heat_bands) >= 7:
            break

    vp_out = [
        {"price": round(min_bin + b * step, 2), "vol": round(float(vp_bins[b]), 1), "norm": round(float(vp_bins[b] / vp_max), 3)}
        for b in range(n_bins)
    ]

    return {
        "step": step,
        "min_price": min_bin,
        "max_price": max_bin,
        "n_bins": n_bins,
        "poc": poc_price,
        "vah": vah_price,
        "val": val_price,
        "vp": vp_out,
        "heat_cells": heat_cells,
        "heat_bands": heat_bands,
    }


def _read_structure_csv(tf: str) -> list[dict[str, Any]]:
    sfile = COMMON_FILES / "mza_structure.csv"
    if not sfile.exists():
        sfile = OUTPUT_DIR / "mza_structure.csv"
    if not sfile.exists():
        return []
    out = []
    try:
        with sfile.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if row.get("tf") == tf.upper():
                    out.append({
                        "tf": row["tf"],
                        "category": row["category"],
                        "label": row["label"],
                        "direction": row["direction"],
                        "time1": int(row["time1"]),
                        "time2": int(row["time2"]),
                        "price": float(row["price"]),
                    })
    except Exception:
        pass
    return out


def fetch_tv_chart_bundle(
    symbol: str = SYMBOL,
    timeframe: str = "M5",
    num_bars: int = 1500,
    fp_bars: int = 500,
    step: float = 0.5,
    heat_bars: int = 60,
) -> dict[str, Any]:
    """Fetch candles, Tick-Rule Footprint for recent bars, Heatmap, VP, Zones, Structure, and AI info."""
    tf = timeframe.upper()
    tf_const = TF_MAP.get(tf, mt5.TIMEFRAME_M5)
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, max(100, min(num_bars, 3000)))
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"Failed to load {symbol} {tf} rates: {mt5.last_error()}")

    bars_df = pd.DataFrame(rates).sort_values("time").reset_index(drop=True)

    # Footprint on last fp_bars (skip tick fetch completely when fp_bars <= 0 for fast TF switching)
    if fp_bars > 0:
        fp_df = bars_df.tail(max(50, min(fp_bars, 2000))).reset_index(drop=True)
        start_dt = datetime.fromtimestamp(int(fp_df["time"].min()), tz=timezone.utc)
        end_dt = datetime.now(timezone.utc)
        ticks = mt5.copy_ticks_range(symbol, start_dt, end_dt, mt5.COPY_TICKS_ALL)
        ticks_df = pd.DataFrame(ticks) if ticks is not None and len(ticks) > 0 else pd.DataFrame()
        fp = compute_footprint_from_data(fp_df, ticks_df, step=step, min_imbalance_vol=4)
    else:
        fp = {"candles": [], "source_note": f"{tf} fast mode (Footprint OFF)"}

    # Map footprint delta/cvd back onto bars_df by timestamp
    fp_by_ts = {c["timestamp"]: c for c in fp.get("candles", [])}

    # Read zones & LLM
    zdata: dict[str, Any] = {}
    zfile = OUTPUT_DIR / "zones_output.json"
    if zfile.exists():
        try:
            zdata = json.loads(zfile.read_text(encoding="utf-8"))
        except Exception:
            pass

    zones = zdata.get("zones", [])
    if heat_bars <= 0:
        hm_vp = {"step": step, "min_price": 0.0, "max_price": 0.0, "vp": [], "poc": 0.0, "heat_cells": []}
    elif tf in ("M1", "M5", "M15"):
        # Compute Heatmap strictly on M30 candles + M30+ zones, then map onto M1/M5/M15 candle timestamps
        hm_zones = [z for z in zones if str(z.get("timeframe", "")).upper() in ("M30", "H1", "H4", "D1")]
        m30_rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M30, 0, max(120, heat_bars + 40))
        if m30_rates is not None and len(m30_rates) >= 20:
            m30_df = pd.DataFrame(m30_rates).sort_values("time").reset_index(drop=True)
            hm_vp = compute_heatmap_and_vp(m30_df, hm_zones, step=max(step, 1.5), heat_bars=heat_bars)
            m30_times = m30_df["time"].to_numpy(dtype=np.int64)
            m30_cells = hm_vp.get("heat_cells", [])
            bar_times = bars_df["time"].to_numpy(dtype=np.int64)
            idx_map = np.searchsorted(m30_times, bar_times, side="right") - 1
            mapped_cells = []
            n_m30 = len(m30_cells)
            for mi in idx_map:
                if 0 <= mi < n_m30:
                    mapped_cells.append(m30_cells[mi])
                else:
                    mapped_cells.append([])
            hm_vp["heat_cells"] = mapped_cells
            # Also remap heat_bands start_idx from M30 index -> M1/M5/M15 candle index & keep top 4 strongest
            remapped_bands = []
            for b in (hm_vp.get("heat_bands") or [])[:4]:
                m30_i = max(0, min(int(b.get("start_idx", 0)), len(m30_times) - 1))
                m30_t = int(m30_times[m30_i])
                bar_i = int(np.searchsorted(bar_times, m30_t, side="left"))
                nb = dict(b)
                nb["start_idx"] = max(0, min(bar_i, len(bar_times) - 1))
                remapped_bands.append(nb)
            hm_vp["heat_bands"] = remapped_bands
        else:
            hm_vp = compute_heatmap_and_vp(bars_df, hm_zones, step=step, heat_bars=heat_bars)
    else:
        hm_vp = compute_heatmap_and_vp(bars_df, zones, step=step, heat_bars=heat_bars)

    candles = []
    for idx, row in bars_df.iterrows():
        ts = int(row["time"])
        fpc = fp_by_ts.get(ts)
        # Approximate bar delta from candle body if outside recent tick window
        approx_delta = 0
        if fpc is not None:
            approx_delta = fpc["delta"]
        else:
            rng = max(float(row["high"] - row["low"]), 1e-6)
            tv = float(row.get("tick_volume", 0))
            approx_delta = int(round(((float(row["close"]) - float(row["open"])) / rng) * tv * 0.5))

        candles.append({
            "time": ts,
            "label": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%m-%d %H:%M"),
            "open": round(float(row["open"]), 3),
            "high": round(float(row["high"]), 3),
            "low": round(float(row["low"]), 3),
            "close": round(float(row["close"]), 3),
            "vol": int(row.get("tick_volume", 0)),
            "delta": approx_delta,
            "fp": fpc,
        })

    # Compute running CVD across the chart
    cvd = 0
    for c in candles:
        cvd += c["delta"]
        c["cvd"] = cvd

    # Compute ICT Master Suite overlays (PDH/PDL, PWH/PWL, True Day Open, ADR, OTE 62-79%, Wyckoff)
    d1_rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 30)
    w1_rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_W1, 0, 12)
    d1_df = pd.DataFrame(d1_rates) if d1_rates is not None and len(d1_rates) > 0 else None
    w1_df = pd.DataFrame(w1_rates) if w1_rates is not None and len(w1_rates) > 0 else None
    ict_suite = compute_ict_master_suite(bars_df.iloc[:-1] if len(bars_df) > 1 else bars_df, daily_df=d1_df, weekly_df=w1_df)

    return {
        "symbol": symbol,
        "timeframe": tf,
        "last_close": round(float(bars_df["close"].iloc[-1]), 3),
        "source_note": "Tick-Rule & Density Proxy (MT5 CFD real Bid/Ask volume unavailable)",
        "candles": candles,
        "heatmap_vp": hm_vp,
        "zones_data": zdata,
        "chart_signals": scan_chart_signals(bars_df.iloc[:-1] if len(bars_df) > 1 else bars_df),
        "structure": _read_structure_csv(tf),
        "ict_suite": ict_suite,
    }
