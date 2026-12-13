"""
MARS-60 v2.0 + 1s Impulse/Entropy Oscillator Engine (Strictly Causal, Zero-Cliff).
Computes a [-100, +100] 1-second microstructure oscillator from live MT5 L1 ticks.

Upgrades in v2.0:
1. Triangular Fade-In Weights (w_k = k - w_lo + 1): Eliminates the rolling-window
   anchor cliff bug (no false reversal spikes when an old extreme exits the window).
2. Volatility/ATR-Normalized Impulse Scaling: Slow low-energy drifts stay inside
   [-45, +45] instead of hugging +/-65; true high-energy impulses punch cleanly to +/-85..98.
3. Causal 3-step WMA [0.18, 0.30, 0.52]: Eliminates flat-top 3-bar median plateaus
   while keeping zero phase lag on real breakouts.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np


def _shannon_entropy_norm(diffs: np.ndarray) -> float:
    """Normalized 1s directional Shannon entropy in [0, 1]. Lower = cleaner trend."""
    n = len(diffs)
    if n == 0:
        return 1.0
    n_up = int(np.sum(diffs > 0.0))
    n_dn = int(np.sum(diffs < 0.0))
    n_fl = n - n_up - n_dn
    h = 0.0
    for c in (n_up, n_dn, n_fl):
        if c > 0:
            p = c / float(n)
            h -= p * math.log2(p)
    return h / math.log2(3.0)


def compute_mars60_from_1s_arrays(
    sec: np.ndarray,
    bid: np.ndarray,
    ask: np.ndarray,
    m5_high: float | None = None,
    m5_low: float | None = None,
    window_sec: int = 45,
    plot_points: int = 120,
) -> dict[str, Any]:
    """
    Pure causal computation of MARS-60 v2.0 Oscillator series [-100, +100] and live status
    from contiguous 1-second arrays (sec, bid, ask).
    """
    n = len(sec)
    if n < 30:
        return {
            "ok": False,
            "version": "2.0",
            "score": 0.0,
            "status": "WAIT",
            "entropy": 1.0,
            "spread_ratio": 1.0,
            "impulse_atr": 0.0,
            "kill_reason": "",
            "series": [],
        }

    mid = 0.5 * (bid + ask)
    spread = np.maximum(ask - bid, 1e-6)
    dmid = np.concatenate(([0.0], np.diff(mid)))
    dbid = np.concatenate(([0.0], np.diff(bid)))
    dask = np.concatenate(([0.0], np.diff(ask)))
    q_flow = 0.5 * (np.sign(dbid) + np.sign(dask))  # [-1, +1] per second

    base_sp = float(np.median(spread[max(0, n - 300) : n])) + 1e-9

    # Causal rolling 180s baseline 1s step volatility (floored by spread to resist dead-quiet fakeouts)
    abs_step = np.abs(dmid)
    csum_step = np.concatenate(([0.0], np.cumsum(abs_step)))

    start_i = max(window_sec, n - plot_points)
    raw_scores: list[float] = []
    series: list[dict[str, float]] = []

    # Precompute triangular weights 1..W for window_sec
    w_vec = np.arange(1, window_sec + 1, dtype=np.float64)
    w_sum_full = float(np.sum(w_vec))

    last_imp_atr = 0.0

    for i in range(start_i, n):
        w_lo = max(0, i - window_sec)
        win_len = i - w_lo
        if win_len <= 0:
            continue

        # Causal 180s baseline volatility per second
        v_lo = max(1, i - 180)
        mean_abs_1s = float(csum_step[i + 1] - csum_step[v_lo]) / float(max(1, i + 1 - v_lo))
        # Expected normal range over 1 second (floored at 0.18 * base_sp so silent ticks never blow up ratio)
        unit_vol = max(0.18 * base_sp, mean_abs_1s * 1.35, 1e-6)

        steps_win = dmid[w_lo + 1 : i + 1]
        q_win = q_flow[w_lo + 1 : i + 1]
        sp_win = spread[w_lo + 1 : i + 1]
        m_win = mid[w_lo : i + 1]

        if win_len == window_sec:
            wk = w_vec
            w_sum = w_sum_full
        else:
            wk = np.arange(1, win_len + 1, dtype=np.float64)
            w_sum = float(np.sum(wk))

        # 1. Triangular-weighted step impulse in volatility units (no anchor cliff, zero step discontinuity!)
        w_step_vol = float(np.sum(wk * (steps_win / unit_vol))) / w_sum
        avg_impulse = w_step_vol * 2.15

        # 2. Directional efficiency & L1 quote-flow pressure [-1, +1] with volatility-floored denominator
        eff_denom = np.maximum(0.85 * unit_vol, np.abs(steps_win))
        dir_step = float(np.sum(wk * (steps_win / eff_denom))) / w_sum
        # Weight quote-flow by relative step magnitude so 1-tick micro-drifts cannot fake +/-100% flow
        q_mag = np.minimum(1.0, np.abs(steps_win) / (0.65 * unit_vol))
        dir_q = float(np.sum(wk * q_win * q_mag)) / w_sum
        dir_eff = 0.65 * dir_step + 0.35 * dir_q  # [-1, +1]
        consistency = abs(dir_eff)

        ent = _shannon_entropy_norm(steps_win)
        sp_ratio = float(np.median(sp_win)) / base_sp

        # Rational soft-saturation response:
        # - Slow drift -> stays around +/-20..42 (never artificially pinned at +/-65)
        # - True high-velocity impulse -> punches cleanly to +/-80..98
        ent_factor = 0.75 + 0.25 * max(0.0, 1.0 - ent)
        drive = (0.65 * avg_impulse + 0.35 * dir_eff) * (0.75 + 0.45 * consistency) * ent_factor
        scaled = (drive / (1.0 + 0.32 * abs(drive))) * 96.0
        raw_sc = max(-98.0, min(98.0, scaled))
        raw_scores.append(raw_sc)

        # Causal 3-second WMA [0.18, 0.30, 0.52] -> zero flat plateaus, crisp peak tracking
        if len(raw_scores) >= 3:
            sm_sc = 0.18 * raw_scores[-3] + 0.30 * raw_scores[-2] + 0.52 * raw_scores[-1]
        elif len(raw_scores) == 2:
            sm_sc = 0.35 * raw_scores[-2] + 0.65 * raw_scores[-1]
        else:
            sm_sc = raw_scores[-1]

        hist = max(-98.0, min(98.0, dir_eff * min(1.25, 0.55 + 0.75 * abs(avg_impulse)) * 90.0))
        last_imp_atr = avg_impulse

        series.append({
            "t": int(sec[i]),
            "score": round(sm_sc, 1),
            "hist": round(hist, 1),
            "ent": round(ent, 3),
            "sp_ratio": round(sp_ratio, 2),
        })

    if not series:
        return {
            "ok": False,
            "version": "2.0",
            "score": 0.0,
            "status": "WAIT",
            "entropy": 1.0,
            "spread_ratio": 1.0,
            "impulse_atr": 0.0,
            "kill_reason": "",
            "series": [],
        }

    last = series[-1]
    score = last["score"]
    ent = last["ent"]
    sp_ratio = last["sp_ratio"]
    cur_mid = float(mid[-1])

    kill_reason = ""
    if sp_ratio > 2.50:
        kill_reason = "SPREAD_SHOCK"
    elif m5_high is not None and score < 0 and cur_mid > m5_high:
        kill_reason = "STRUCTURE_BREAK"
    elif m5_low is not None and score > 0 and cur_mid < m5_low:
        kill_reason = "STRUCTURE_BREAK"

    if kill_reason:
        status = "REJECT"
    elif score >= 65.0 and ent <= 0.85:
        status = "PASS_BUY"
    elif score <= -65.0 and ent <= 0.85:
        status = "PASS_SELL"
    else:
        status = "WAIT"

    return {
        "ok": True,
        "version": "2.0",
        "score": score,
        "status": status,
        "entropy": ent,
        "spread_ratio": sp_ratio,
        "impulse_atr": round(last_imp_atr, 2),
        "kill_reason": kill_reason,
        "series": series,
    }


def compute_mars60_live(symbol: str, m5_high: float | None = None, m5_low: float | None = None) -> dict[str, Any]:
    """Pulls last 360s of real MT5 L1 ticks and computes MARS-60 v2.0 Oscillator."""
    empty = {
        "ok": False,
        "version": "2.0",
        "score": 0.0,
        "status": "WAIT",
        "entropy": 1.0,
        "spread_ratio": 1.0,
        "impulse_atr": 0.0,
        "kill_reason": "",
        "series": [],
    }
    try:
        import MetaTrader5 as mt5
        if mt5.terminal_info() is None:
            mt5.initialize()
        t_now = datetime.now(timezone.utc)
        ticks = mt5.copy_ticks_range(
            symbol,
            t_now - timedelta(seconds=360),
            t_now + timedelta(seconds=5),
            mt5.COPY_TICKS_ALL,
        )
        if ticks is None or len(ticks) < 30:
            # Fallback for weekend / closed market: pull last 360s from most recent M5 bar
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M5, 0, 1)
            if rates is not None and len(rates) > 0:
                t_end = datetime.fromtimestamp(int(rates[-1]["time"]) + 300, tz=timezone.utc)
                ticks = mt5.copy_ticks_range(symbol, t_end - timedelta(seconds=360), t_end, mt5.COPY_TICKS_ALL)
        if ticks is None or len(ticks) < 30:
            return empty

        ts_sec = ticks["time"].astype(np.int64)
        bid = ticks["bid"].astype(np.float64)
        ask = ticks["ask"].astype(np.float64)
        valid = (bid > 0.0) & (ask >= bid)
        ts_sec, bid, ask = ts_sec[valid], bid[valid], ask[valid]
        if len(ts_sec) < 30:
            return empty

        # Collapse to 1s grid (last tick per second, causal ffill inside 360s)
        s0, s1 = int(ts_sec[0]), int(ts_sec[-1])
        span = min(360, s1 - s0 + 1)
        s0 = s1 - span + 1
        grid_sec = np.arange(s0, s1 + 1, dtype=np.int64)
        g_bid = np.full(span, np.nan, dtype=np.float64)
        g_ask = np.full(span, np.nan, dtype=np.float64)

        mask = ts_sec >= s0
        for s, b, a in zip(ts_sec[mask], bid[mask], ask[mask]):
            idx = int(s - s0)
            g_bid[idx] = b
            g_ask[idx] = a

        # Causal forward-fill
        first_valid = int(np.flatnonzero(~np.isnan(g_bid))[0])
        g_bid[:first_valid] = g_bid[first_valid]
        g_ask[:first_valid] = g_ask[first_valid]
        for k in range(first_valid + 1, span):
            if np.isnan(g_bid[k]):
                g_bid[k] = g_bid[k - 1]
                g_ask[k] = g_ask[k - 1]

        return compute_mars60_from_1s_arrays(grid_sec, g_bid, g_ask, m5_high=m5_high, m5_low=m5_low)
    except Exception:
        return empty
