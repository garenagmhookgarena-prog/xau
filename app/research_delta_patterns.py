"""Causal Out-of-Sample Research on Tick-Rule Delta Patterns (XAUUSDm M5 & M15).
Uses the exact same Tick-Rule Footprint Delta engine as the live dashboard.
"""
from __future__ import annotations

import datetime as dt
import numpy as np
import pandas as pd
import MetaTrader5 as mt5

from engines.footprint import compute_footprint_from_data
from engines.order_flow import compute_atr


def fetch_ticks_chunked(symbol: str, start_dt: dt.datetime, end_dt: dt.datetime, chunk_days: int = 3) -> pd.DataFrame:
    parts = []
    cur = start_dt
    while cur < end_dt:
        nxt = min(end_dt, cur + dt.timedelta(days=chunk_days))
        tk = mt5.copy_ticks_range(symbol, cur, nxt, mt5.COPY_TICKS_ALL)
        if tk is not None and len(tk) > 0:
            parts.append(pd.DataFrame(tk))
        cur = nxt
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True)
    df = df.drop_duplicates(subset=["time_msc"]).sort_values("time_msc").reset_index(drop=True)
    return df


def eval_signals(df: pd.DataFrame, mask: np.ndarray, direction: int, horizon: int = 12) -> dict[str, float]:
    """Strictly causal forward evaluation from closed bar i -> i+1..i+horizon."""
    c = df["close"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    atr = df["atr"].to_numpy(dtype=np.float64)
    n = len(df)

    idxs = np.flatnonzero(mask)
    idxs = idxs[idxs + horizon < n]
    if len(idxs) == 0:
        return {"n": 0, "dir_6": 0.0, "atr_1_1": 0.0, "mfe_atr": 0.0}

    dir_hits = 0
    atr_wins = 0
    atr_decided = 0
    mfes = []

    for i in idxs:
        a = max(float(atr[i]), 0.1)
        entry = c[i]
        # 6-bar directional close
        c6 = c[min(n - 1, i + 6)]
        if (direction > 0 and c6 > entry) or (direction < 0 and c6 < entry):
            dir_hits += 1

        # 1.0 ATR symmetric barrier within horizon
        outcome = 0
        best_fav = 0.0
        for k in range(i + 1, i + horizon + 1):
            if direction > 0:
                fav = (h[k] - entry) / a
                adv = (entry - l[k]) / a
            else:
                fav = (entry - l[k]) / a
                adv = (h[k] - entry) / a
            if fav > best_fav:
                best_fav = fav
            if outcome == 0:
                if adv >= 1.0 and fav >= 1.0:
                    outcome = -1  # conservative tie-break
                elif adv >= 1.0:
                    outcome = -1
                elif fav >= 1.0:
                    outcome = 1
        mfes.append(best_fav)
        if outcome != 0:
            atr_decided += 1
            if outcome == 1:
                atr_wins += 1

    return {
        "n": int(len(idxs)),
        "dir_6": round(100.0 * dir_hits / len(idxs), 1),
        "atr_1_1": round(100.0 * atr_wins / max(1, atr_decided), 1),
        "decided": int(atr_decided),
        "mfe_atr": round(float(np.mean(mfes)), 2),
    }


def build_patterns(df: pd.DataFrame) -> dict[str, tuple[int, np.ndarray]]:
    d = df["delta"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    n = len(df)

    abs_d = np.abs(d)
    mean_abs_20 = pd.Series(abs_d).rolling(20, min_periods=10).mean().shift(1).to_numpy(dtype=np.float64)
    mean_abs_20 = np.nan_to_num(mean_abs_20, nan=1.0)
    mean_abs_20 = np.maximum(mean_abs_20, 1.0)

    # Shifted delta values (strictly closed bars up to i)
    d1 = np.roll(d, 1); d2 = np.roll(d, 2); d3 = np.roll(d, 3); d4 = np.roll(d, 4)
    valid = np.arange(n) >= 25

    # Local 10-bar low/high (strictly causal)
    roll_low_10 = pd.Series(l).rolling(10).min().shift(1).to_numpy(dtype=np.float64)
    roll_high_10 = pd.Series(h).rolling(10).max().shift(1).to_numpy(dtype=np.float64)
    rng = np.maximum(h - l, 1e-6)
    close_pos = (c - l) / rng  # 1.0 = closed at top, 0.0 = closed at bottom

    # 1. Simple 1-bar Delta Flip (was negative >= 2 bars, now positive)
    bull_flip_1 = valid & (d > 0) & (d1 < 0) & (d2 < 0)
    bear_flip_1 = valid & (d < 0) & (d1 > 0) & (d2 > 0)

    # 2. Confirmed 2-bar Delta Flip (2+ negative -> 2 positive, expanding)
    bull_flip_2 = valid & (d > 0) & (d1 > 0) & (d2 < 0) & (d3 < 0)
    bear_flip_2 = valid & (d < 0) & (d1 < 0) & (d2 > 0) & (d3 > 0)

    # 3. Delta Surge Flip (was negative >= 2 bars, now positive >= 1.5x 20-bar avg |Delta|)
    bull_surge = valid & (d >= 1.5 * mean_abs_20) & (d1 < 0) & (d2 < 0)
    bear_surge = valid & (d <= -1.5 * mean_abs_20) & (d1 > 0) & (d2 > 0)

    # 4. Absorption + Flip: Bar i-1 had heavy sell delta (<= -1.3x avg) near 10-bar low without collapsing,
    #    followed by Bar i flipping to positive delta + bullish close
    bull_absorb = valid & (d1 <= -1.3 * mean_abs_20) & (np.minimum(l, np.roll(l, 1)) <= roll_low_10 + 0.2) & (d > 0) & (c > o) & (close_pos >= 0.55)
    bear_absorb = valid & (d1 >= 1.3 * mean_abs_20) & (np.maximum(h, np.roll(h, 1)) >= roll_high_10 - 0.2) & (d < 0) & (c < o) & (close_pos <= 0.45)

    # 5. Structure + Delta Confluence (Sweep of 10-bar Low/High + Delta Flip/Surge)
    swept_low_recently = (l <= roll_low_10) | (np.roll(l, 1) <= roll_low_10)
    swept_high_recently = (h >= roll_high_10) | (np.roll(h, 1) >= roll_high_10)
    ema50 = pd.Series(c).ewm(span=50, adjust=False).mean().to_numpy(dtype=np.float64)
    bull_sweep_delta = valid & swept_low_recently & (d > 0) & (d >= 0.8 * mean_abs_20) & (d1 < 0) & (c > o)
    bear_sweep_delta = valid & swept_high_recently & (d < 0) & (d <= -0.8 * mean_abs_20) & (d1 > 0) & (c < o)
    bull_trend_delta = valid & (c > ema50) & (d > 0) & (d1 > 0) & (d2 < 0)
    bear_trend_delta = valid & (c < ema50) & (d < 0) & (d1 < 0) & (d2 > 0)

    # 6. Baseline (all valid bars)
    base_up = valid.copy()
    base_dn = valid.copy()

    return {
        "Baseline_Up": (1, base_up),
        "Bull_DeltaFlip_2neg_1pos": (1, bull_flip_1),
        "Bull_DeltaFlip_2neg_2pos": (1, bull_flip_2),
        "Bull_DeltaSurge_1.5x": (1, bull_surge),
        "Bull_Absorb_AtLow_Flip": (1, bull_absorb),
        "Bull_Sweep_Plus_Delta": (1, bull_sweep_delta),
        "Bull_Trend_Plus_Delta2": (1, bull_trend_delta),
        "Baseline_Down": (-1, base_dn),
        "Bear_DeltaFlip_2pos_1neg": (-1, bear_flip_1),
        "Bear_DeltaFlip_2pos_2neg": (-1, bear_flip_2),
        "Bear_DeltaSurge_1.5x": (-1, bear_surge),
        "Bear_Absorb_AtHigh_Flip": (-1, bear_absorb),
        "Bear_Sweep_Plus_Delta": (-1, bear_sweep_delta),
        "Bear_Trend_Plus_Delta2": (-1, bear_trend_delta),
    }


def run_tf(tf_name: str, mt5_tf: int, days: int = 14) -> None:
    rates = mt5.copy_rates_from_pos("XAUUSDm", mt5_tf, 1, 4500)
    df = pd.DataFrame(rates)
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    end_dt = dt.datetime.fromtimestamp(int(df["time"].iloc[-1]) + 900)
    start_dt = end_dt - dt.timedelta(days=days)
    df = df[df["time"] >= int(start_dt.timestamp())].reset_index(drop=True)

    ticks_df = fetch_ticks_chunked("XAUUSDm", start_dt, end_dt, chunk_days=3)
    fp = compute_footprint_from_data(df, ticks_df, step=0.5)
    deltas = np.array([float(x["delta"]) for x in fp["candles"]], dtype=np.float64)
    df["delta"] = deltas
    df["atr"] = compute_atr(df, 14)

    split = int(len(df) * 0.6)
    patterns = build_patterns(df)

    print(f"\n=== {tf_name} ({len(df)} bars, {len(ticks_df):,} ticks) | IS={split} bars, OOS={len(df)-split} bars ===")
    print(f"{'Pattern':<28} | {'IS_N':>5} {'IS_Dir6%':>8} {'IS_1:1%':>8} | {'OOS_N':>5} {'OOS_Dir6%':>9} {'OOS_1:1%':>8} {'OOS_MFE':>7}")
    print("-" * 92)
    for name, (direction, mask) in patterns.items():
        is_m = mask.copy(); is_m[split:] = False
        oos_m = mask.copy(); oos_m[:split] = False
        r_is = eval_signals(df, is_m, direction)
        r_oos = eval_signals(df, oos_m, direction)
        print(
            f"{name:<28} | {r_is['n']:>5} {r_is['dir_6']:>7.1f}% {r_is['atr_1_1']:>7.1f}% | "
            f"{r_oos['n']:>5} {r_oos['dir_6']:>8.1f}% {r_oos['atr_1_1']:>7.1f}% {r_oos['mfe_atr']:>6.2f}"
        )


if __name__ == "__main__":
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        run_tf("M5", mt5.TIMEFRAME_M5, days=14)
        run_tf("M15", mt5.TIMEFRAME_M15, days=14)
    finally:
        mt5.shutdown()
