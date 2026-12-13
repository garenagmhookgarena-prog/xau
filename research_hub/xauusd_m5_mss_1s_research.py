#!/usr/bin/env python3
r"""
XAUUSD M5 Market Structure Shift (MSS) — 1-Second Microstructure Research Engine (Iteration 3)
==============================================================================================
Central Research Hub: F:\XAUUSD_AI_Suite\research_hub\xauusd_m5_mss_1s_research.py
Strictly Closed-System | Utility-Based Top-4 Selection | Smart 15s-45s Execution
High-WR Asymmetric Two-Tranche (w1=0.65 @ +0.55R, BE +0.12R, w2=0.35 @ +1.10R, Mid-Trade Lock)
"""

from __future__ import annotations

import argparse
import math
import os
import time
import warnings
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

warnings.filterwarnings("ignore", category=RuntimeWarning)

try:
    from numba import njit
    HAS_NUMBA = True
except ImportError:
    HAS_NUMBA = False
    def njit(func=None, *args, **kwargs):
        if callable(func):
            return func
        return lambda f: f


@dataclass(frozen=True)
class ResearchConfig:
    gap_threshold_sec: int = 60
    m5_period_sec: int = 300
    pri_k_left: int = 3
    pri_k_right: int = 2
    int_k_left: int = 2
    int_k_right: int = 1
    max_swing_age_bars: int = 48

    pre_window_sec: int = 600
    pre_short_sec: int = 120
    vr_horizon: int = 10
    cross_window_sec: int = 30
    hawkes_beta: float = 0.25
    hawkes_alpha: float = 0.65
    post_feat_sec: int = 15
    trig_max_sec: int = 45
    max_hold_sec: int = 3600

    # Real Friction (150ms latency, $7/lot, +0.03R SL slippage, SL-First)
    latency_sec: float = 0.150
    commission_per_dollar: float = 0.07
    sl_slippage_r: float = 0.03
    min_r_spread_mult: float = 4.5

    # Iteration 3 Calibrated Two-Tranche + Mid-Trade Protection (NO Early -0.42R Scratch!)
    w1: float = 0.65
    w2: float = 0.35
    tp1_r: float = 0.55
    be_offset_r: float = 0.12
    tp2_r: float = 1.10
    mid_arm_r: float = 0.42
    mid_lock_sl_r: float = -0.35

    n_bootstrap: int = 5000
    random_seed: int = 42


@dataclass
class TradeRecord:
    model: str
    split: str
    direction: int
    entry_sec_idx: int
    exit_sec_idx: int
    r_price: float
    gross_r: float
    comm_r: float
    slip_r: float
    net_r: float
    outcome: str  # FULL_TP, TP1_BE, MID_SL, FULL_SL, TIME_EXIT


def load_and_map_ticks(filepath: str) -> pd.DataFrame:
    df = pd.read_csv(filepath)
    cols_lower = {c.lower().strip(): c for c in df.columns}
    ts_col = next(cols_lower[c] for c in ["timestamp_ms", "timestamp", "time_ms", "ts_ms", "time"] if c in cols_lower)
    bid_col = next(cols_lower[c] for c in ["bid", "bid_price", "b"] if c in cols_lower)
    ask_col = next(cols_lower[c] for c in ["ask", "ask_price", "a"] if c in cols_lower)

    raw_ts = df[ts_col].to_numpy(dtype=np.float64)
    max_ts = np.nanmax(raw_ts)
    ts_ms = (raw_ts * 1000.0).astype(np.int64) if max_ts < 1e11 else (raw_ts.astype(np.int64) if max_ts < 1e14 else (raw_ts / 1000.0).astype(np.int64))
    out = pd.DataFrame({
        "timestamp_ms": ts_ms,
        "bid": pd.to_numeric(df[bid_col], errors="coerce").to_numpy(dtype=np.float64),
        "ask": pd.to_numeric(df[ask_col], errors="coerce").to_numpy(dtype=np.float64),
    })
    valid = np.isfinite(out["timestamp_ms"]) & np.isfinite(out["bid"]) & np.isfinite(out["ask"]) & (out["bid"] > 0.0) & (out["ask"] >= out["bid"])
    out = out.loc[valid].reset_index(drop=True)
    if not out["timestamp_ms"].is_monotonic_increasing:
        out = out.sort_values("timestamp_ms", kind="mergesort").reset_index(drop=True)
    return out


@njit
def _aggregate_ticks_to_1s_kernel(ts_sec: np.ndarray, bid: np.ndarray, ask: np.ndarray, gap_threshold_sec: int):
    n_ticks = len(ts_sec)
    total_rows = 1
    for i in range(1, n_ticks):
        dt = ts_sec[i] - ts_sec[i - 1]
        if dt == 0: continue
        elif dt <= gap_threshold_sec: total_rows += dt
        else: total_rows += 1

    grid_sec = np.empty(total_rows, dtype=np.int64)
    seg_id = np.empty(total_rows, dtype=np.int32)
    last_bid = np.empty(total_rows, dtype=np.float64)
    last_ask = np.empty(total_rows, dtype=np.float64)
    high_mid = np.empty(total_rows, dtype=np.float64)
    low_mid = np.empty(total_rows, dtype=np.float64)
    tick_count = np.zeros(total_rows, dtype=np.int32)
    signed_qf = np.zeros(total_rows, dtype=np.float64)
    abs_qf = np.zeros(total_rows, dtype=np.float64)

    cur_row = 0; cur_seg = 0
    b0, a0 = bid[0], ask[0]; m0 = 0.5 * (b0 + a0)
    grid_sec[0] = ts_sec[0]; seg_id[0] = 0
    last_bid[0] = b0; last_ask[0] = a0; high_mid[0] = m0; low_mid[0] = m0; tick_count[0] = 1
    prev_b, prev_a, prev_s = b0, a0, ts_sec[0]

    for i in range(1, n_ticks):
        s, b, a = ts_sec[i], bid[i], ask[i]
        m = 0.5 * (b + a)
        dt = s - prev_s
        if dt == 0:
            q = (1.0 if b > prev_b else (-1.0 if b < prev_b else 0.0)) + (1.0 if a > prev_a else (-1.0 if a < prev_a else 0.0))
            signed_qf[cur_row] += q; abs_qf[cur_row] += abs(q)
            last_bid[cur_row] = b; last_ask[cur_row] = a
            if m > high_mid[cur_row]: high_mid[cur_row] = m
            if m < low_mid[cur_row]: low_mid[cur_row] = m
            tick_count[cur_row] += 1
        elif dt <= gap_threshold_sec:
            prev_m = 0.5 * (prev_b + prev_a)
            for step in range(1, dt):
                cur_row += 1
                grid_sec[cur_row] = prev_s + step; seg_id[cur_row] = cur_seg
                last_bid[cur_row] = prev_b; last_ask[cur_row] = prev_a
                high_mid[cur_row] = prev_m; low_mid[cur_row] = prev_m
                tick_count[cur_row] = 0; signed_qf[cur_row] = 0.0; abs_qf[cur_row] = 0.0
            cur_row += 1
            q = (1.0 if b > prev_b else (-1.0 if b < prev_b else 0.0)) + (1.0 if a > prev_a else (-1.0 if a < prev_a else 0.0))
            grid_sec[cur_row] = s; seg_id[cur_row] = cur_seg
            last_bid[cur_row] = b; last_ask[cur_row] = a
            high_mid[cur_row] = m; low_mid[cur_row] = m
            tick_count[cur_row] = 1; signed_qf[cur_row] = q; abs_qf[cur_row] = abs(q)
        else:
            cur_seg += 1; cur_row += 1
            grid_sec[cur_row] = s; seg_id[cur_row] = cur_seg
            last_bid[cur_row] = b; last_ask[cur_row] = a
            high_mid[cur_row] = m; low_mid[cur_row] = m
            tick_count[cur_row] = 1; signed_qf[cur_row] = 0.0; abs_qf[cur_row] = 0.0
        prev_b, prev_a, prev_s = b, a, s
    return grid_sec, seg_id, last_bid, last_ask, high_mid, low_mid, tick_count, signed_qf, abs_qf


def build_gap_safe_1s_grid(ticks_df: pd.DataFrame, cfg: ResearchConfig) -> Dict[str, np.ndarray]:
    ts_sec = (ticks_df["timestamp_ms"].to_numpy(dtype=np.int64) // 1000)
    bid = ticks_df["bid"].to_numpy(dtype=np.float64)
    ask = ticks_df["ask"].to_numpy(dtype=np.float64)
    grid_sec, seg_id, last_bid, last_ask, high_mid, low_mid, tick_count, signed_qf, abs_qf = _aggregate_ticks_to_1s_kernel(ts_sec, bid, ask, cfg.gap_threshold_sec)
    mid = 0.5 * (last_bid + last_ask); spread = last_ask - last_bid; n = len(grid_sec)
    seg_change = np.flatnonzero(np.diff(seg_id) != 0) + 1
    seg_starts, seg_ends = np.concatenate(([0], seg_change)), np.concatenate((seg_change, [n]))
    row_seg_start, row_seg_end = np.empty(n, dtype=np.int64), np.empty(n, dtype=np.int64)
    for s_idx, e_idx in zip(seg_starts, seg_ends):
        row_seg_start[s_idx:e_idx] = s_idx; row_seg_end[s_idx:e_idx] = e_idx
    d_bid_1s = np.zeros(n); d_ask_1s = np.zeros(n); d_mid_1s = np.zeros(n)
    same_seg = seg_id[1:] == seg_id[:-1]
    d_bid_1s[1:][same_seg] = last_bid[1:][same_seg] - last_bid[:-1][same_seg]
    d_ask_1s[1:][same_seg] = last_ask[1:][same_seg] - last_ask[:-1][same_seg]
    d_mid_1s[1:][same_seg] = mid[1:][same_seg] - mid[:-1][same_seg]
    return {
        "sec": grid_sec, "seg_id": seg_id, "seg_start": row_seg_start, "seg_end": row_seg_end,
        "bid": last_bid, "ask": last_ask, "mid": mid, "spread": spread, "high_mid": high_mid,
        "low_mid": low_mid, "tick_count": tick_count, "signed_qf": signed_qf, "abs_qf": abs_qf,
        "d_bid_1s": d_bid_1s, "d_ask_1s": d_ask_1s, "d_mid_1s": d_mid_1s,
    }


def build_causal_m5_bars(grid: Dict[str, np.ndarray], cfg: ResearchConfig) -> pd.DataFrame:
    sec, seg_id, mid, high_mid, low_mid, tick_count = grid["sec"], grid["seg_id"], grid["mid"], grid["high_mid"], grid["low_mid"], grid["tick_count"]
    m5_bucket = sec // cfg.m5_period_sec
    bar_boundary = np.flatnonzero((np.diff(m5_bucket) != 0) | (np.diff(seg_id) != 0)) + 1
    starts, ends = np.concatenate(([0], bar_boundary)), np.concatenate((bar_boundary, [len(sec)]))
    n_bars = len(starts); b_seg = np.empty(n_bars, dtype=np.int32); b_end_idx = ends - 1
    b_high, b_low, b_ticks, b_complete = np.empty(n_bars), np.empty(n_bars), np.empty(n_bars, dtype=np.int64), np.empty(n_bars, dtype=bool)
    for i in range(n_bars):
        s, e = starts[i], ends[i]
        b_seg[i] = seg_id[s]; b_high[i] = np.max(high_mid[s:e]); b_low[i] = np.min(low_mid[s:e])
        b_ticks[i] = np.sum(tick_count[s:e]); b_complete[i] = ((sec[e - 1] - sec[s]) >= 270) and (b_ticks[i] >= 10)
    return pd.DataFrame({
        "bar_idx": np.arange(n_bars, dtype=np.int64), "seg_id": b_seg, "start_idx": starts, "end_idx": b_end_idx,
        "open": mid[starts], "high": b_high, "low": b_low, "close": mid[b_end_idx], "is_complete": b_complete,
    })


def detect_dual_causal_m5_mss(bars: pd.DataFrame, cfg: ResearchConfig) -> List[Dict]:
    n = len(bars)
    seg = bars["seg_id"].to_numpy(); high = bars["high"].to_numpy(); low = bars["low"].to_numpy()
    close = bars["close"].to_numpy(); open_p = bars["open"].to_numpy(); complete = bars["is_complete"].to_numpy()
    start_idx = bars["start_idx"].to_numpy(); end_idx = bars["end_idx"].to_numpy()
    pri_sh, pri_sh_b, pri_sh_brk = np.nan, -1, True
    pri_sl, pri_sl_b, pri_sl_brk = np.nan, -1, True
    int_sh, int_sh_b, int_sh_brk = np.nan, -1, True
    int_sl, int_sl_b, int_sl_brk = np.nan, -1, True
    events = []
    for t in range(5, n):
        if seg[t] != seg[t - 1]:
            pri_sh, pri_sh_b, pri_sh_brk = np.nan, -1, True; pri_sl, pri_sl_b, pri_sl_brk = np.nan, -1, True
            int_sh, int_sh_b, int_sh_brk = np.nan, -1, True; int_sl, int_sl_b, int_sl_brk = np.nan, -1, True
            continue
        p_pri = t - cfg.pri_k_right
        if p_pri - cfg.pri_k_left >= 0 and seg[p_pri - cfg.pri_k_left] == seg[t] and np.all(complete[p_pri - cfg.pri_k_left : t + 1]):
            wh, wl = high[p_pri - cfg.pri_k_left : t + 1], low[p_pri - cfg.pri_k_left : t + 1]
            if high[p_pri] == np.max(wh) and np.sum(wh == high[p_pri]) == 1: pri_sh, pri_sh_b, pri_sh_brk = high[p_pri], p_pri, False
            if low[p_pri] == np.min(wl) and np.sum(wl == low[p_pri]) == 1: pri_sl, pri_sl_b, pri_sl_brk = low[p_pri], p_pri, False
        p_int = t - cfg.int_k_right
        if p_int - cfg.int_k_left >= 0 and seg[p_int - cfg.int_k_left] == seg[t] and np.all(complete[p_int - cfg.int_k_left : t + 1]):
            wh, wl = high[p_int - cfg.int_k_left : t + 1], low[p_int - cfg.int_k_left : t + 1]
            if high[p_int] == np.max(wh) and np.sum(wh == high[p_int]) == 1: int_sh, int_sh_b, int_sh_brk = high[p_int], p_int, False
            if low[p_int] == np.min(wl) and np.sum(wl == low[p_int]) == 1: int_sl, int_sl_b, int_sl_brk = low[p_int], p_int, False
        if not complete[t]: continue

        bull_lvl = np.nan; bull_pbar = -1
        if not pri_sh_brk and np.isfinite(pri_sh) and (t - pri_sh_b) <= cfg.max_swing_age_bars and close[t] > pri_sh and close[t - 1] <= pri_sh:
            bull_lvl, bull_pbar = pri_sh, pri_sh_b; pri_sh_brk = True
        if not int_sh_brk and np.isfinite(int_sh) and (t - int_sh_b) <= cfg.max_swing_age_bars and close[t] > int_sh and close[t - 1] <= int_sh:
            if np.isnan(bull_lvl): bull_lvl, bull_pbar = int_sh, int_sh_b
            int_sh_brk = True
        if np.isfinite(bull_lvl) and close[t] > open_p[t]:
            events.append({"bar_idx": t, "seg_id": int(seg[t]), "direction": 1, "b_level": float(bull_lvl), "pivot_bar": int(bull_pbar), "struct_extreme": float(np.min(low[bull_pbar : t + 1])), "bar_start_idx": int(start_idx[t]), "bar_end_idx": int(end_idx[t])})
            continue

        bear_lvl = np.nan; bear_pbar = -1
        if not pri_sl_brk and np.isfinite(pri_sl) and (t - pri_sl_b) <= cfg.max_swing_age_bars and close[t] < pri_sl and close[t - 1] >= pri_sl:
            bear_lvl, bear_pbar = pri_sl, pri_sl_b; pri_sl_brk = True
        if not int_sl_brk and np.isfinite(int_sl) and (t - int_sl_b) <= cfg.max_swing_age_bars and close[t] < int_sl and close[t - 1] >= int_sl:
            if np.isnan(bear_lvl): bear_lvl, bear_pbar = int_sl, int_sl_b
            int_sl_brk = True
        if np.isfinite(bear_lvl) and close[t] < open_p[t]:
            events.append({"bar_idx": t, "seg_id": int(seg[t]), "direction": -1, "b_level": float(bear_lvl), "pivot_bar": int(bear_pbar), "struct_extreme": float(np.max(high[bear_pbar : t + 1])), "bar_start_idx": int(start_idx[t]), "bar_end_idx": int(end_idx[t])})
    return events


def extract_features_and_smart_entry(events: List[Dict], grid: Dict[str, np.ndarray], cfg: ResearchConfig) -> pd.DataFrame:
    mid, spread, high_mid, low_mid = grid["mid"], grid["spread"], grid["high_mid"], grid["low_mid"]
    d_mid_1s, tick_count, signed_qf, abs_qf = grid["d_mid_1s"], grid["tick_count"], grid["signed_qf"], grid["abs_qf"]
    seg_start, seg_end = grid["seg_start"], grid["seg_end"]
    rows = []; eps = 1e-12

    for ev in events:
        d = ev["direction"]; b_lvl = ev["b_level"]
        s_idx, e_idx = ev["bar_start_idx"], ev["bar_end_idx"]
        seg_lo, seg_hi = int(seg_start[s_idx]), int(seg_end[e_idx])
        pre_lo = s_idx - cfg.pre_window_sec; post_max_hi = e_idx + cfg.trig_max_sec + 5
        if pre_lo < seg_lo or post_max_hi >= seg_hi: continue

        # Pre-MSS
        m_pre = mid[pre_lo:s_idx]; r_pre = np.diff(m_pre); rv_600 = float(np.sum(r_pre * r_pre))
        if rv_600 <= eps: continue
        r_short = r_pre[-cfg.pre_short_sec:]
        c_rv = (float(np.sum(r_short * r_short)) * (float(len(r_pre)) / float(len(r_short)))) / (rv_600 + eps)
        bpv_600 = (math.pi / 2.0) * float(np.sum(np.abs(r_pre[1:]) * np.abs(r_pre[:-1])))
        j_bpv = max(0.0, 1.0 - (bpv_600 / (rv_600 + eps)))
        vr_10 = float(np.var(m_pre[cfg.vr_horizon:] - m_pre[:-cfg.vr_horizon])) / (cfg.vr_horizon * float(np.var(r_pre)) + eps)

        # Intra-Break
        sl_intra = slice(s_idx, e_idx + 1)
        m_intra, sp_intra, sqf_intra, aqf_intra = mid[sl_intra], spread[sl_intra], signed_qf[sl_intra], abs_qf[sl_intra]
        cross_rel = np.flatnonzero(m_intra > b_lvl) if d == 1 else np.flatnonzero(m_intra < b_lvl)
        if len(cross_rel) == 0: continue
        cross_idx = s_idx + int(cross_rel[0])
        c_lo, c_hi = max(s_idx, cross_idx - 15), min(e_idx + 1, cross_idx + 16)
        iqf_score = 0.65 * ((d * float(np.sum(signed_qf[c_lo:c_hi]))) / (float(np.sum(abs_qf[c_lo:c_hi])) + 1.0)) + 0.35 * ((d * float(np.sum(sqf_intra))) / (float(np.sum(aqf_intra)) + 1.0))
        quote_effort = float(np.sum(aqf_intra * sp_intra))
        net_disp = max(abs(float(m_intra[-1] - m_intra[0])), float(np.median(sp_intra)) * 0.25)
        abs_ratio = quote_effort / (net_disp + eps)
        r_intra = np.diff(m_intra)
        n_up, n_dn, n_fl = int(np.sum(r_intra > 0.0)), int(np.sum(r_intra < 0.0)), int(np.sum(r_intra == 0.0))
        n_tot = max(1, len(r_intra))
        shannon_h_norm = sum(-(cnt / n_tot) * math.log2(cnt / n_tot) for cnt in (n_up, n_dn, n_fl) if cnt > 0) / math.log2(3.0)

        # Post-MSS 15s Defense [e_idx+1, e_idx+15]
        tau_f = cfg.post_feat_sec
        p_sl = slice(e_idx + 1, e_idx + 1 + tau_f)
        m_post, h_post, l_post, sqf_post = mid[p_sl], high_mid[p_sl], low_mid[p_sl], signed_qf[p_sl]
        m_close = float(mid[e_idx]); med_sp = max(float(np.median(sp_intra)), 1e-6)
        m_at_15 = float(mid[e_idx + tau_f])
        if d == 1:
            occ_15 = float(np.mean(m_post > b_lvl))
            mfe_15 = max(0.0, float(np.max(h_post) - m_close))
            mae_15 = max(0.25 * med_sp, float(m_close - np.min(l_post)))
            veto_15 = m_at_15 < b_lvl
        else:
            occ_15 = float(np.mean(m_post < b_lvl))
            mfe_15 = max(0.0, float(m_close - np.min(l_post)))
            mae_15 = max(0.25 * med_sp, float(np.max(h_post) - m_close))
            veto_15 = m_at_15 > b_lvl
        exc_15 = mfe_15 / (mae_15 + eps)
        def_15 = ((d * float(m_at_15 - m_close) / med_sp) / tau_f) + 0.25 * (d * float(np.mean(sqf_post)))

        # Smart 15s-45s Execution Entry
        vol_1s = float(np.std(r_pre))
        r0_est = max(cfg.min_r_spread_mult * med_sp, abs(m_close - ev["struct_extreme"]) + 1.5 * vol_1s + 0.5 * med_sp)
        smart_entry_idx = -1
        if not veto_15:
            drift_15 = d * (m_at_15 - m_close)
            if drift_15 <= 0.20 * r0_est:
                smart_entry_idx = e_idx + tau_f
            else:
                # Wait for micro-pullback retest in [16s, 45s] + Quote Flow flip back
                saw_pb = False
                for tt in range(e_idx + tau_f + 1, e_idx + cfg.trig_max_sec + 1):
                    if (d == 1 and mid[tt] < b_lvl) or (d == -1 and mid[tt] > b_lvl):
                        break
                    if d * (mid[tt] - m_at_15) < -0.5 * med_sp:
                        saw_pb = True
                    if saw_pb and d * signed_qf[tt] >= 1.0 and d * d_mid_1s[tt] > 0.0:
                        smart_entry_idx = tt
                        break
                if smart_entry_idx < 0 and not ((d == 1 and mid[e_idx + cfg.trig_max_sec] < b_lvl) or (d == -1 and mid[e_idx + cfg.trig_max_sec] > b_lvl)):
                    smart_entry_idx = e_idx + cfg.trig_max_sec

        rows.append({
            "bar_idx": ev["bar_idx"], "seg_id": ev["seg_id"], "direction": d, "b_level": b_lvl,
            "struct_extreme": ev["struct_extreme"], "bar_end_idx": e_idx, "smart_entry_idx": smart_entry_idx,
            "veto_15": veto_15, "c_rv": c_rv, "j_bpv": j_bpv, "vr_10": vr_10, "iqf": iqf_score,
            "abs_ratio": abs_ratio, "entropy": shannon_h_norm, "occ_15": occ_15, "exc_15": exc_15, "def_15": def_15,
            "med_spread": med_sp, "vol_1s": vol_1s,
        })
    return pd.DataFrame(rows)


def simulate_trades(
    model_name: str, split_name: str, candidates: pd.DataFrame, mask: np.ndarray,
    grid: Dict[str, np.ndarray], med_spread: float, cfg: ResearchConfig,
    entry_mode: str = "close", exit_mode: str = "sym11", tp1_override: float | None = None,
) -> List[TradeRecord]:
    bid, ask, spread = grid["bid"], grid["ask"], grid["spread"]
    high_mid, low_mid, d_bid_1s, d_ask_1s, seg_end = grid["high_mid"], grid["low_mid"], grid["d_bid_1s"], grid["d_ask_1s"], grid["seg_end"]
    selected = candidates.loc[mask].reset_index(drop=True)
    trades: List[TradeRecord] = []
    last_exit_idx = -1
    min_r_price = cfg.min_r_spread_mult * med_spread
    tp1_r = tp1_override if tp1_override is not None else cfg.tp1_r

    for row in selected.itertuples(index=False):
        entry_idx = int(row.bar_end_idx) if entry_mode == "close" else int(row.smart_entry_idx)
        if entry_idx < 0 or entry_idx <= last_exit_idx: continue
        s_end = int(seg_end[entry_idx])
        if entry_idx + 2 >= s_end: continue

        d = int(row.direction); b_lvl = float(row.b_level); struct_ext = float(row.struct_extreme)
        vol_buf = 1.5 * float(row.vol_1s) + 0.5 * float(row.med_spread)
        if d == 1:
            entry_price = float(ask[entry_idx]) + cfg.latency_sec * max(0.0, float(d_ask_1s[entry_idx]))
            r_price = max(min_r_price, entry_price - (min(struct_ext, b_lvl) - vol_buf))
            sl_price = entry_price - r_price
        else:
            entry_price = float(bid[entry_idx]) - cfg.latency_sec * max(0.0, -float(d_bid_1s[entry_idx]))
            r_price = max(min_r_price, (max(struct_ext, b_lvl) + vol_buf) - entry_price)
            sl_price = entry_price + r_price

        comm_r = cfg.commission_per_dollar / r_price
        max_sim_end = min(s_end, entry_idx + 1 + cfg.max_hold_sec)
        tp1_hit = False; mid_armed = False; cur_sl = sl_price
        exit_idx = max_sim_end - 1; gross_r = 0.0; slip_r = 0.0; outcome = "TIME_EXIT"

        for t in range(entry_idx + 1, max_sim_end):
            hsp = 0.5 * float(spread[t])
            sha, sla = float(high_mid[t]) + hsp, float(low_mid[t]) + hsp
            shb, slb = float(high_mid[t]) - hsp, float(low_mid[t]) - hsp

            if exit_mode == "sym11":
                if d == 1:
                    if slb <= cur_sl: gross_r = -1.0; slip_r = cfg.sl_slippage_r; outcome = "FULL_SL"; exit_idx = t; break
                    if shb >= entry_price + r_price: gross_r = 1.0; outcome = "FULL_TP"; exit_idx = t; break
                else:
                    if sha >= cur_sl: gross_r = -1.0; slip_r = cfg.sl_slippage_r; outcome = "FULL_SL"; exit_idx = t; break
                    if sla <= entry_price - r_price: gross_r = 1.0; outcome = "FULL_TP"; exit_idx = t; break
            else:
                if d == 1:
                    tp1_p = entry_price + tp1_r * r_price
                    tp2_p = entry_price + cfg.tp2_r * r_price
                    be_p = entry_price + cfg.be_offset_r * r_price
                    mid_arm_p = entry_price + cfg.mid_arm_r * r_price
                    mid_sl_p = entry_price + cfg.mid_lock_sl_r * r_price
                    if not tp1_hit:
                        if slb <= cur_sl:
                            gross_r = cfg.mid_lock_sl_r if mid_armed else -1.0
                            slip_r = cfg.sl_slippage_r
                            outcome = "MID_SL" if mid_armed else "FULL_SL"
                            exit_idx = t; break
                        if not mid_armed and shb >= mid_arm_p:
                            mid_armed = True; cur_sl = mid_sl_p
                        if shb >= tp1_p:
                            tp1_hit = True; cur_sl = be_p
                            if shb >= tp2_p:
                                gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.tp2_r; outcome = "FULL_TP"; exit_idx = t; break
                    else:
                        if slb <= cur_sl:
                            gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.be_offset_r; slip_r = cfg.w2 * cfg.sl_slippage_r; outcome = "TP1_BE"; exit_idx = t; break
                        if shb >= tp2_p:
                            gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.tp2_r; outcome = "FULL_TP"; exit_idx = t; break
                else:
                    tp1_p = entry_price - tp1_r * r_price
                    tp2_p = entry_price - cfg.tp2_r * r_price
                    be_p = entry_price - cfg.be_offset_r * r_price
                    mid_arm_p = entry_price - cfg.mid_arm_r * r_price
                    mid_sl_p = entry_price - cfg.mid_lock_sl_r * r_price
                    if not tp1_hit:
                        if sha >= cur_sl:
                            gross_r = cfg.mid_lock_sl_r if mid_armed else -1.0
                            slip_r = cfg.sl_slippage_r
                            outcome = "MID_SL" if mid_armed else "FULL_SL"
                            exit_idx = t; break
                        if not mid_armed and sla <= mid_arm_p:
                            mid_armed = True; cur_sl = mid_sl_p
                        if sla <= tp1_p:
                            tp1_hit = True; cur_sl = be_p
                            if sla <= tp2_p:
                                gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.tp2_r; outcome = "FULL_TP"; exit_idx = t; break
                    else:
                        if sha >= cur_sl:
                            gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.be_offset_r; slip_r = cfg.w2 * cfg.sl_slippage_r; outcome = "TP1_BE"; exit_idx = t; break
                        if sla <= tp2_p:
                            gross_r = cfg.w1 * tp1_r + cfg.w2 * cfg.tp2_r; outcome = "FULL_TP"; exit_idx = t; break

        if outcome == "TIME_EXIT":
            rem_r = d * ((float(bid[exit_idx]) if d == 1 else float(ask[exit_idx])) - entry_price) / r_price
            gross_r = (cfg.w1 * tp1_r + cfg.w2 * rem_r) if (exit_mode == "two_tranche" and tp1_hit) else rem_r

        last_exit_idx = exit_idx
        trades.append(TradeRecord(model_name, split_name, d, entry_idx, exit_idx, r_price, gross_r, comm_r, slip_r, gross_r - comm_r - slip_r, outcome))
    return trades


def evaluate_performance(model_name: str, split_name: str, trades: List[TradeRecord], n_base: int, cfg: ResearchConfig) -> Dict:
    n = len(trades)
    ret_pct = (100.0 * n / n_base) if n_base > 0 else 0.0
    if n == 0:
        return {"Model": model_name, "Split": split_name, "N": 0, "Ret%": 0.0, "WR%": 0.0, "AvgW": 0.0, "AvgL": 0.0, "L/W": 0.0, "NetExp": 0.0, "NetPF": 0.0, "MaxDD": 0.0, "p_val": 1.0, "MC95_DD": 0.0}
    net_r = np.array([t.net_r for t in trades], dtype=np.float64)
    wins, losses = net_r[net_r > 0.0], net_r[net_r <= 0.0]
    wr_pct = 100.0 * len(wins) / n
    avg_w = float(np.mean(wins)) if len(wins) else 0.0
    avg_l = float(np.mean(losses)) if len(losses) else 0.0
    lw_cut = (abs(avg_l) / avg_w) if avg_w > 1e-12 else float("inf")
    net_exp = float(np.mean(net_r))
    gp, gl = float(np.sum(wins)), float(np.abs(np.sum(losses)))
    net_pf = (gp / gl) if gl > 1e-12 else (float("inf") if gp > 0 else 0.0)
    cum_eq = np.cumsum(net_r)
    max_dd = float(np.max(np.maximum.accumulate(np.concatenate(([0.0], cum_eq)))[1:] - cum_eq))

    rng = np.random.default_rng(cfg.random_seed + (101 if split_name == "OOS" else 0) + len(model_name))
    b_iter = cfg.n_bootstrap
    if n >= 5:
        centered = net_r - net_exp
        idx = rng.integers(0, n, size=(b_iter, n))
        p_val = float(np.mean(centered[idx].mean(axis=1) >= net_exp))
    else:
        p_val = 1.0

    if n >= 2:
        mc_dds = np.empty(b_iter, dtype=np.float64)
        for b in range(b_iter):
            eq = np.cumsum(rng.choice(net_r, size=n, replace=True))
            mc_dds[b] = np.max(np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:] - eq)
        mc_95_dd = float(np.quantile(mc_dds, 0.95))
    else:
        mc_95_dd = max_dd
    return {"Model": model_name, "Split": split_name, "N": n, "Ret%": ret_pct, "WR%": wr_pct, "AvgW": avg_w, "AvgL": avg_l, "L/W": lw_cut, "NetExp": net_exp, "NetPF": net_pf, "MaxDD": max_dd, "p_val": p_val, "MC95_DD": mc_95_dd}


def is_utility_selection(is_df: pd.DataFrame, grid: Dict[str, np.ndarray], med_sp: float, cfg: ResearchConfig) -> Tuple[pd.DataFrame, List[Tuple[str, float, float]]]:
    bid, ask, spread = grid["bid"], grid["ask"], grid["spread"]
    high_mid, low_mid, d_ask_1s, d_bid_1s, seg_end = grid["high_mid"], grid["low_mid"], grid["d_ask_1s"], grid["d_bid_1s"], grid["seg_end"]
    min_r_price = cfg.min_r_spread_mult * med_sp

    ev_r = np.zeros(len(is_df), dtype=np.float64)
    for i, row in enumerate(is_df.itertuples(index=False)):
        e_idx = int(row.bar_end_idx); s_end = int(seg_end[e_idx]); d = int(row.direction)
        vol_buf = 1.5 * float(row.vol_1s) + 0.5 * float(row.med_spread)
        if d == 1:
            ep = float(ask[e_idx]) + cfg.latency_sec * max(0.0, float(d_ask_1s[e_idx]))
            rp = max(min_r_price, ep - (min(float(row.struct_extreme), float(row.b_level)) - vol_buf))
            slp, tpp = ep - rp, ep + rp
        else:
            ep = float(bid[e_idx]) - cfg.latency_sec * max(0.0, -float(d_bid_1s[e_idx]))
            rp = max(min_r_price, (max(float(row.struct_extreme), float(row.b_level)) + vol_buf) - ep)
            slp, tpp = ep + rp, ep - rp
        comm = cfg.commission_per_dollar / rp; gr = 0.0; slip = 0.0
        for t in range(e_idx + 1, min(s_end, e_idx + 1 + cfg.max_hold_sec)):
            hsp = 0.5 * float(spread[t])
            if d == 1:
                if float(low_mid[t]) - hsp <= slp: gr = -1.0; slip = cfg.sl_slippage_r; break
                if float(high_mid[t]) - hsp >= tpp: gr = 1.0; break
            else:
                if float(high_mid[t]) + hsp >= slp: gr = -1.0; slip = cfg.sl_slippage_r; break
                if float(low_mid[t]) + hsp <= tpp: gr = 1.0; break
        ev_r[i] = gr - comm - slip

    cols = ["j_bpv", "abs_ratio", "entropy", "occ_15", "exc_15", "def_15"]
    rows = []
    for col in cols:
        vals = is_df[col].to_numpy()
        ic, _ = spearmanr(vals, ev_r)
        ic = 0.0 if np.isnan(ic) else float(ic)
        med = float(np.median(vals))
        wr_hi = 100.0 * float(np.mean(ev_r[vals >= med] > 0)) if np.any(vals >= med) else 0.0
        wr_lo = 100.0 * float(np.mean(ev_r[vals < med] > 0)) if np.any(vals < med) else 0.0
        spread_wr = (wr_hi - wr_lo) / 100.0
        util = abs(ic) * max(0.02, abs(spread_wr))
        sgn = 1.0 if (wr_hi >= wr_lo) else -1.0
        rows.append({"Feature": col, "IS_IC": ic, "WR_High%": wr_hi, "WR_Low%": wr_lo, "WR_Spread%": wr_hi - wr_lo, "Utility": util, "Sign": sgn, "Selected": ""})

    ab_df = pd.DataFrame(rows).sort_values("Utility", ascending=False).reset_index(drop=True)
    ab_df.loc[:3, "Selected"] = "TOP-4"
    top4 = ab_df.iloc[:4]
    tot_u = float(top4["Utility"].sum()) + 1e-12
    spec = [(r.Feature, float(r.Sign), float(r.Utility) / tot_u) for r in top4.itertuples(index=False)]
    return ab_df, spec


def compute_is_rank_score(df: pd.DataFrame, is_ref_df: pd.DataFrame, spec: List[Tuple[str, float, float]]) -> np.ndarray:
    score = np.zeros(len(df), dtype=np.float64); n_is = len(is_ref_df)
    for col, sign, weight in spec:
        is_sorted = np.sort(is_ref_df[col].to_numpy() * sign)
        ranks = np.searchsorted(is_sorted, df[col].to_numpy() * sign, side="right") / float(n_is)
        score += weight * np.clip(ranks, 0.0, 1.0)
    return score


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticks", type=str, required=True)
    parser.add_argument("--is-ratio", type=float, default=0.70)
    args = parser.parse_args()

    t0 = time.perf_counter(); cfg = ResearchConfig()
    ticks_df = load_and_map_ticks(args.ticks)
    grid = build_gap_safe_1s_grid(ticks_df, cfg)
    bars = build_causal_m5_bars(grid, cfg)
    events = detect_dual_causal_m5_mss(bars, cfg)
    feat_df = extract_features_and_smart_entry(events, grid, cfg)

    split_idx = int(len(feat_df) * args.is_ratio)
    is_df = feat_df.iloc[:split_idx].reset_index(drop=True)
    oos_df = feat_df.iloc[split_idx:].reset_index(drop=True)
    med_sp = float(np.median(is_df["med_spread"]))

    ab_df, top4_spec = is_utility_selection(is_df, grid, med_sp, cfg)
    print(f"Loaded {len(ticks_df):,} ticks -> {len(grid['sec']):,} 1s rows | Dual MSS: {len(feat_df)} (IS={len(is_df)}, OOS={len(oos_df)})")
    print("\n=== TABLE 1: IS FEATURE UTILITY & SELECTION REPORT ===")
    print(ab_df.drop(columns=["Sign"]).to_string(index=False, float_format=lambda x: f"{x:.4f}" if abs(x) < 1 else f"{x:.1f}"))

    is_scores = compute_is_rank_score(is_df, is_df, top4_spec)
    oos_scores = compute_is_rank_score(oos_df, is_df, top4_spec)
    ent_th = float(np.median(is_df["entropy"]))
    exc_th = float(np.median(is_df["exc_15"]))
    exc_veto_th = float(np.quantile(is_df["exc_15"], 0.15))

    sc_th_m5 = float(np.quantile(is_scores, 0.40))   # 60% IS retention
    sc_th_m6 = float(np.quantile(is_scores, 0.60))   # 40% IS high-precision tier

    results = []
    exit_store = {}
    for split_name, sub_df, scores in [("IS", is_df, is_scores), ("OOS", oos_df, oos_scores)]:
        m0_m = np.ones(len(sub_df), dtype=bool)
        m2_m = sub_df["entropy"].to_numpy() <= ent_th
        m3_m = (~sub_df["veto_15"].to_numpy()) & (sub_df["exc_15"].to_numpy() >= exc_th)
        valid_15 = (~sub_df["veto_15"].to_numpy()) & (sub_df["exc_15"].to_numpy() >= exc_veto_th) & (sub_df["smart_entry_idx"].to_numpy() >= 0)
        m4_m = valid_15 & (scores >= sc_th_m5)
        m6_m = valid_15 & (scores >= sc_th_m6)

        t0_tr = simulate_trades("M0", split_name, sub_df, m0_m, grid, med_sp, cfg, "close", "sym11")
        nb = len(t0_tr)
        results.append(evaluate_performance("M0: Baseline (1:1)", split_name, t0_tr, nb, cfg))
        results.append(evaluate_performance("M2: Entropy (1:1)", split_name, simulate_trades("M2", split_name, sub_df, m2_m, grid, med_sp, cfg, "close", "sym11"), nb, cfg))
        results.append(evaluate_performance("M3: Post15 Def (1:1)", split_name, simulate_trades("M3", split_name, sub_df, m3_m, grid, med_sp, cfg, "smart", "sym11"), nb, cfg))
        t4_tr = simulate_trades("M4", split_name, sub_df, m4_m, grid, med_sp, cfg, "smart", "sym11")
        t5_tr = simulate_trades("M5", split_name, sub_df, m4_m, grid, med_sp, cfg, "smart", "two_tranche")
        t6_tr = simulate_trades("M6", split_name, sub_df, m6_m, grid, med_sp, cfg, "smart", "two_tranche")
        results.append(evaluate_performance("M4: Comp+15s (1:1)", split_name, t4_tr, nb, cfg))
        results.append(evaluate_performance("M5: Full 2-Tranche", split_name, t5_tr, nb, cfg))
        results.append(evaluate_performance("M6: High-Prec Tier", split_name, t6_tr, nb, cfg))
        exit_store[(split_name, "M4")] = t4_tr
        exit_store[(split_name, "M5")] = t5_tr
        exit_store[(split_name, "M6")] = t6_tr

    print(f"\n=== TABLE 2: ITERATION 3 CLOSED-SYSTEM PROGRESSION ({time.perf_counter()-t0:.2f}s) ===")
    print(pd.DataFrame(results).to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print("\n=== TABLE 3: EXIT STATE BREAKDOWN (M4 vs M5 vs M6) ===")
    ex_rows = []
    for (sp, m_lbl), trs in exit_store.items():
        tot = max(1, len(trs))
        cnt = pd.Series([t.outcome for t in trs]).value_counts()
        ex_rows.append({"Model": m_lbl, "Split": sp, "N": len(trs), "FullTP%": 100*cnt.get("FULL_TP",0)/tot, "TP1_BE%": 100*cnt.get("TP1_BE",0)/tot, "MidSL%": 100*cnt.get("MID_SL",0)/tot, "FullSL%": 100*cnt.get("FULL_SL",0)/tot, "TimeExit%": 100*cnt.get("TIME_EXIT",0)/tot})
    print(pd.DataFrame(ex_rows).to_string(index=False, float_format=lambda x: f"{x:.1f}"))

    print("\n=== TABLE 4: FROZEN OOS PARAMETER ROBUSTNESS MATRIX ===")
    sens_rows = []
    valid_15_oos = (~oos_df["veto_15"].to_numpy()) & (oos_df["exc_15"].to_numpy() >= exc_veto_th) & (oos_df["smart_entry_idx"].to_numpy() >= 0)
    nb_oos = len([r for r in results if r["Split"] == "OOS" and r["Model"].startswith("M0")][0])
    nb_oos = [r["N"] for r in results if r["Split"] == "OOS" and r["Model"].startswith("M0")][0]
    for q_th in [0.35, 0.45, 0.55]:
        th_val = float(np.quantile(is_scores, q_th))
        mk = valid_15_oos & (oos_scores >= th_val)
        for tp1_v in [0.45, 0.55, 0.65]:
            tr_s = simulate_trades("SENS", "OOS", oos_df, mk, grid, med_sp, cfg, "smart", "two_tranche", tp1_override=tp1_v)
            ev = evaluate_performance(f"Q{int(q_th*100)}_TP{tp1_v:.2f}", "OOS", tr_s, nb_oos, cfg)
            sens_rows.append({"IS_Q": f"p{int(q_th*100)}", "TP1_R": tp1_v, "OOS_N": ev["N"], "WR%": ev["WR%"], "NetExp": ev["NetExp"], "NetPF": ev["NetPF"], "p_val": ev["p_val"]})
    print(pd.DataFrame(sens_rows).to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
