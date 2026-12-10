"""ICT / SMC Engine (Causal, Closed-Bar Only):
Detects Bullish/Bearish Order Blocks (quality-tiered by Sweep + Displacement + MSS),
FVG, IFVG, Breaker Blocks, Mitigation Blocks, EQH/EQL, BSL/SSL, and Premium/Discount.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from engines.order_flow import compute_atr


def analyze_ict_smc(df: pd.DataFrame, ms: dict[str, Any], tf: str) -> dict[str, Any]:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    atr14 = compute_atr(df, 14)
    n = len(df)
    c_last = float(c[-1])
    cur_atr = max(float(atr14[-1]), 1e-6)

    # Premium / Discount from latest 120-bar Dealing Range
    dr_hi = float(np.max(h[max(0, n - 120) :]))
    dr_lo = float(np.min(l[max(0, n - 120) :]))
    dr_mid = 0.5 * (dr_hi + dr_lo)
    pd_zone = "DISCOUNT" if c_last < dr_mid else "PREMIUM"

    # EQH / EQL (BSL / SSL) from external swings within 0.25 * ATR
    ext_swings = ms.get("external_swings", [])
    sw_highs = [s for s in ext_swings if s["kind"] == "HIGH"]
    sw_lows = [s for s in ext_swings if s["kind"] == "LOW"]
    eqh, eql = [], []
    for idx_a in range(len(sw_highs)):
        for idx_b in range(idx_a + 1, len(sw_highs)):
            if abs(sw_highs[idx_a]["price"] - sw_highs[idx_b]["price"]) <= 0.25 * cur_atr:
                eqh.append({"price": round(0.5 * (sw_highs[idx_a]["price"] + sw_highs[idx_b]["price"]), 3), "type": "BSL_EQH"})
    for idx_a in range(len(sw_lows)):
        for idx_b in range(idx_a + 1, len(sw_lows)):
            if abs(sw_lows[idx_a]["price"] - sw_lows[idx_b]["price"]) <= 0.25 * cur_atr:
                eql.append({"price": round(0.5 * (sw_lows[idx_a]["price"] + sw_lows[idx_b]["price"]), 3), "type": "SSL_EQL"})

    bsl = [s["price"] for s in sw_highs if s["price"] > c_last][-3:]
    ssl = [s["price"] for s in sw_lows if s["price"] < c_last][-3:]

    # Map sweep & structure break times for OB quality tiering
    sweep_times = {s["time"] for s in ms.get("sweeps", [])}
    break_times = {e["break_time"] for e in ms.get("events", [])}

    zones: list[dict[str, Any]] = []
    scan_start = max(3, n - 300)

    for i in range(scan_start, n):
        atr = max(float(atr14[i]), 1e-6)
        rng = float(h[i] - l[i])
        body = abs(float(c[i] - o[i]))

        # 1. FVG & IFVG
        if l[i] > h[i - 2] and (l[i] - h[i - 2]) >= 0.15 * atr:
            zlo, zhi = float(h[i - 2]), float(l[i])
            broken_down = any(c[k] < zlo for k in range(i + 1, n))
            if broken_down:
                zones.append({
                    "type": "SUPPLY", "sub_type": "IFVG", "timeframe": tf,
                    "origin_idx": i, "time": int(t[i]), "low": round(zlo, 3), "high": round(zhi, 3),
                    "has_displacement": body >= 1.1 * atr, "has_sweep": False, "has_mss": int(t[i]) in break_times,
                })
            else:
                zones.append({
                    "type": "DEMAND", "sub_type": "FVG", "timeframe": tf,
                    "origin_idx": i, "time": int(t[i]), "low": round(zlo, 3), "high": round(zhi, 3),
                    "has_displacement": body >= 1.1 * atr, "has_sweep": False, "has_mss": int(t[i]) in break_times,
                })

        if h[i] < l[i - 2] and (l[i - 2] - h[i]) >= 0.15 * atr:
            zlo, zhi = float(h[i]), float(l[i - 2])
            broken_up = any(c[k] > zhi for k in range(i + 1, n))
            if broken_up:
                zones.append({
                    "type": "DEMAND", "sub_type": "IFVG", "timeframe": tf,
                    "origin_idx": i, "time": int(t[i]), "low": round(zlo, 3), "high": round(zhi, 3),
                    "has_displacement": body >= 1.1 * atr, "has_sweep": False, "has_mss": int(t[i]) in break_times,
                })
            else:
                zones.append({
                    "type": "SUPPLY", "sub_type": "FVG", "timeframe": tf,
                    "origin_idx": i, "time": int(t[i]), "low": round(zlo, 3), "high": round(zhi, 3),
                    "has_displacement": body >= 1.1 * atr, "has_sweep": False, "has_mss": int(t[i]) in break_times,
                })

        # 2. Order Block + Breaker + Mitigation (displacement bar i preceded by opposing candle i-1)
        if body >= 1.2 * atr and body >= 0.55 * rng:
            if c[i] > o[i] and c[i - 1] < o[i - 1]:
                # Bullish OB = body/range of opposing bearish candle i-1
                ob_lo, ob_hi = float(min(o[i - 1], c[i - 1])), float(max(o[i - 1], c[i - 1]))
                if ob_hi > ob_lo:
                    had_sweep = any(int(t[k]) in sweep_times for k in range(max(0, i - 3), i + 1))
                    had_mss = any(int(t[k]) in break_times for k in range(i, min(n, i + 3)))
                    failed = any(c[k] < ob_lo for k in range(i + 1, n))
                    sub_t = "BREAKER" if (failed and had_sweep) else ("MITIGATION" if failed else "ORDER_BLOCK")
                    ztype = "SUPPLY" if failed else "DEMAND"
                    zones.append({
                        "type": ztype, "sub_type": sub_t, "timeframe": tf,
                        "origin_idx": i - 1, "time": int(t[i - 1]), "low": round(ob_lo, 3), "high": round(ob_hi, 3),
                        "has_displacement": True, "has_sweep": had_sweep, "has_mss": had_mss,
                    })

            elif c[i] < o[i] and c[i - 1] > o[i - 1]:
                ob_lo, ob_hi = float(min(o[i - 1], c[i - 1])), float(max(o[i - 1], c[i - 1]))
                if ob_hi > ob_lo:
                    had_sweep = any(int(t[k]) in sweep_times for k in range(max(0, i - 3), i + 1))
                    had_mss = any(int(t[k]) in break_times for k in range(i, min(n, i + 3)))
                    failed = any(c[k] > ob_hi for k in range(i + 1, n))
                    sub_t = "BREAKER" if (failed and had_sweep) else ("MITIGATION" if failed else "ORDER_BLOCK")
                    ztype = "DEMAND" if failed else "SUPPLY"
                    zones.append({
                        "type": ztype, "sub_type": sub_t, "timeframe": tf,
                        "origin_idx": i - 1, "time": int(t[i - 1]), "low": round(ob_lo, 3), "high": round(ob_hi, 3),
                        "has_displacement": True, "has_sweep": had_sweep, "has_mss": had_mss,
                    })

    return {
        "timeframe": tf,
        "dealing_range": {"high": round(dr_hi, 3), "low": round(dr_lo, 3), "mid": round(dr_mid, 3), "position": pd_zone},
        "eqh": eqh[-5:],
        "eql": eql[-5:],
        "bsl": bsl,
        "ssl": ssl,
        "zones": zones,
    }
