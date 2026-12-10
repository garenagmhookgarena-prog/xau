"""Research: How to Couple Squeeze State (SQZ ON/OFF, BB/KC Ratio) Directly with MACD Leader [LazyBear].
Evaluates standalone bar-by-bar oscillator signals (causal, entry at close, cooldown=6, cost=$0.30)
on XAUUSD M5 and M15 Out-of-Sample (last 40% of bars).
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, time_split
from research_sqzmom_macdl import compute_macdl, compute_sqzmom


def _eval_standalone(
    name: str,
    sig_dir: np.ndarray,
    o: np.ndarray,
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    atr: np.ndarray,
    start_idx: int,
    horizon: int = 16,
    cooldown: int = 6,
) -> dict:
    n = len(c)
    last_b = -999
    last_s = -999
    pnls: list[float] = []
    wins = 0
    folds = 5
    fold_len = max((n - start_idx) // folds, 1)
    fold_pnls: list[list[float]] = [[] for _ in range(folds)]

    for i in range(start_idx, n - horizon - 1):
        d = int(sig_dir[i])
        if d == 0:
            continue
        if d == 1 and (i - last_b < cooldown):
            continue
        if d == -1 and (i - last_s < cooldown):
            continue
        if d == 1:
            last_b = i
        else:
            last_s = i

        a = max(float(atr[i]), 0.1)
        ep = float(c[i])
        sl_dist = 1.0 * a
        tp_dist = 1.5 * a
        cost = 0.30 / a
        res_r = None
        for k in range(i + 1, i + horizon + 1):
            if d == 1:
                if l[k] <= ep - sl_dist:
                    res_r = -1.0
                    break
                if h[k] >= ep + tp_dist:
                    res_r = 1.5
                    break
            else:
                if h[k] >= ep + sl_dist:
                    res_r = -1.0
                    break
                if l[k] <= ep - tp_dist:
                    res_r = 1.5
                    break
        if res_r is None:
            res_r = ((c[i + horizon] - ep) / a) if d == 1 else ((ep - c[i + horizon]) / a)
        net = res_r - cost
        pnls.append(net)
        if net > 0:
            wins += 1
        f_idx = min(folds - 1, (i - start_idx) // fold_len)
        fold_pnls[f_idx].append(net)

    if not pnls:
        return {"name": name, "n": 0, "wr": 0.0, "exp": 0.0, "pf": 0.0, "wf": 0}
    w_sum = sum(p for p in pnls if p > 0)
    l_sum = -sum(p for p in pnls if p < 0)
    pf = w_sum / l_sum if l_sum > 1e-9 else 99.0
    wf = sum(1 for fp in fold_pnls if fp and np.mean(fp) > 0)
    return {
        "name": name,
        "n": len(pnls),
        "wr": wins / len(pnls) * 100.0,
        "exp": float(np.mean(pnls)),
        "pf": pf,
        "wf": wf,
    }


def run_tf(tf: str, bars: int, horizon: int) -> None:
    df = load_csv(tf, bars)
    atr = compute_atr(df, 14)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    oos_start = int(n * 0.6)

    # 1. Classic MACDL (12,26,9)
    ml_cls, _, _ = compute_macdl(c, 12, 26, 9)
    # 2. Tuned MACDL (8,21,5)
    ml_tun, macd_t, macd_sig_t = compute_macdl(c, 8, 21, 5)
    # 3. SQZMOM (20, 2.0, 1.5)
    sqz_on, sqz_off, sqz_val = compute_sqzmom(h, l, c, 20, 2.0, 1.5)

    # BB / KC width ratio
    s_c = pd.Series(c)
    dev = 2.0 * s_c.rolling(20, min_periods=1).std(ddof=0).fillna(0.0).to_numpy()
    prev_c = np.roll(c, 1); prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    rangema = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()
    kc_half = np.maximum(rangema * 1.5, 1e-6)
    bb_kc_ratio = dev / kc_half  # < 1.0 means Squeeze ON, >= 1.0 means Squeeze OFF

    # Normalized & Squeeze-Weighted MACDL
    norm_ml = ml_tun / kc_half
    weighted_ml = ml_tun * np.clip(bb_kc_ratio, 0.25, 2.5)

    # Recent squeeze within 5 bars
    had_sqz = pd.Series(sqz_on.astype(int)).rolling(6, min_periods=1).max().to_numpy() > 0

    sigs: dict[str, np.ndarray] = {}

    # A. Classic MACDL Cross 0 (Unfiltered)
    s_a = np.zeros(n, dtype=int)
    for i in range(1, n):
        if ml_cls[i - 1] <= 0 < ml_cls[i]: s_a[i] = 1
        elif ml_cls[i - 1] >= 0 > ml_cls[i]: s_a[i] = -1
    sigs["1. Classic MACDL(12,26,9) Cross 0"] = s_a

    # B. Tuned MACDL(8,21,5) Cross 0 (Unfiltered)
    s_b = np.zeros(n, dtype=int)
    for i in range(1, n):
        if ml_tun[i - 1] <= 0 < ml_tun[i]: s_b[i] = 1
        elif ml_tun[i - 1] >= 0 > ml_tun[i]: s_b[i] = -1
    sigs["2. Tuned MACDL(8,21,5) Cross 0"] = s_b

    # C. MACDL(8,21,5) Cross 0 ONLY during SQZ Release (sqz_off & had_sqz)
    s_c_arr = np.zeros(n, dtype=int)
    for i in range(1, n):
        if sqz_off[i] and had_sqz[i]:
            if ml_tun[i - 1] <= 0 < ml_tun[i]: s_c_arr[i] = 1
            elif ml_tun[i - 1] >= 0 > ml_tun[i]: s_c_arr[i] = -1
    sigs["3. MACDL Cross0 + SQZ Release Gate"] = s_c_arr

    # D. Squeeze-Release + MACDL Turn + SQZMOM Agree (1st bar of sqz_off after sqz_on)
    s_d = np.zeros(n, dtype=int)
    for i in range(2, n):
        if sqz_on[i - 1] and sqz_off[i]:
            if ml_tun[i] > ml_tun[i - 1] and sqz_val[i] > sqz_val[i - 1] and ml_tun[i] > 0:
                s_d[i] = 1
            elif ml_tun[i] < ml_tun[i - 1] and sqz_val[i] < sqz_val[i - 1] and ml_tun[i] < 0:
                s_d[i] = -1
    sigs["4. Exact SQZ Release + MACDL/SQZ Agree"] = s_d

    # E. Squeeze-Normalized MACDL (ml / kc_half) Cross +-0.35 on sqz_off
    s_e = np.zeros(n, dtype=int)
    for i in range(1, n):
        if sqz_off[i] and had_sqz[i]:
            if norm_ml[i - 1] < 0.35 <= norm_ml[i] and sqz_val[i] > sqz_val[i - 1]:
                s_e[i] = 1
            elif norm_ml[i - 1] > -0.35 >= norm_ml[i] and sqz_val[i] < sqz_val[i - 1]:
                s_e[i] = -1
    sigs["5. Norm-MACDL(ml/KC) >= 0.35 + SQZ Rel"] = s_e

    # F. Squeeze-Weighted MACDL (ml * BB/KC) Cross Signal + SQZ OFF
    w_sig = pd.Series(weighted_ml).rolling(5, min_periods=1).mean().to_numpy()
    s_f = np.zeros(n, dtype=int)
    for i in range(1, n):
        if sqz_off[i] and had_sqz[i]:
            if weighted_ml[i - 1] <= w_sig[i - 1] and weighted_ml[i] > w_sig[i] and weighted_ml[i] > 0:
                s_f[i] = 1
            elif weighted_ml[i - 1] >= w_sig[i - 1] and weighted_ml[i] < w_sig[i] and weighted_ml[i] < 0:
                s_f[i] = -1
    sigs["6. Weighted MACDL*(BB/KC) + SQZ Rel"] = s_f

    print(f"\n=== {tf} OOS STANDALONE OSCILLATOR (Entry=Close, 1.5ATR TP / 1.0ATR SL, Cost=$0.30) ===")
    print(f"{'Method':42s} | {'n':>5s} | {'WR%':>6s} | {'Exp(R)':>7s} | {'PF':>5s} | {'WF'}")
    print("-" * 82)
    for k, arr in sigs.items():
        r = _eval_standalone(k, arr, o, h, l, c, atr, oos_start, horizon=horizon)
        print(f"{r['name']:42s} | {r['n']:5d} | {r['wr']:5.1f}% | {r['exp']:+7.3f} | {r['pf']:5.2f} | {r['wf']}/5")


if __name__ == "__main__":
    run_tf("M5", 50000, 16)
    run_tf("M15", 15000, 16)
