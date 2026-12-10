"""Causal OOS Research: What Kind of AMD Box (Session-Agnostic) is Real vs Fake on XAUUSD M5 & M15?

Tests 6 Box Characteristics without relying on Asian session:
  1. Box Duration (Short 8b / Medium 15b / Long 28b)
  2. Box Height / Compression (Tight <=1.5 ATR / Normal 1.5-2.5 / Wide >2.5)
  3. Prior Trend Context (Continuation vs Reversal)
  4. Manipulation Sweep Depth (Shallow 0.1-0.4 ATR vs Deep >0.4 ATR)
  5. Reclaim Speed (1-bar instant vs 2-4 bar slow)
  6. Volume Spike on Reclaim (Vol >= 1.3x VolMA20 vs Normal)
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv


def _summarize(label: str, pnls: list[float]) -> str:
    if not pnls:
        return f"{label:38s} | n=  0 | WR=  0.0% | Exp= +0.000R | PF=0.00"
    w = sum(1 for p in pnls if p > 0)
    ws = sum(p for p in pnls if p > 0)
    ls = -sum(p for p in pnls if p < 0)
    pf = ws / ls if ls > 1e-9 else 99.0
    return f"{label:38s} | n={len(pnls):3d} | WR={w/len(pnls)*100:5.1f}% | Exp={np.mean(pnls):+7.3f}R | PF={pf:4.2f}"


def scan_amd_boxes(df: pd.DataFrame, atr: np.ndarray, box_len: int, oos_start: int) -> list[dict]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    vol_ma = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()
    n = len(df)

    recs: list[dict] = []
    last_sig = -999
    for i in range(max(oos_start, box_len + 25), n - 30):
        if i - last_sig < 10:
            continue
        a = max(float(atr[i]), 0.1)
        b_hi = float(np.max(h[i - box_len : i]))
        b_lo = float(np.min(l[i - box_len : i]))
        b_w = b_hi - b_lo
        if b_w < 0.4 * a or b_w > 4.0 * a:
            continue

        # Check Manipulation Sweep + Reclaim at bar i
        sig_dir = 0
        sweep_depth = 0.0
        reclaim_1bar = False

        if l[i] < b_lo - 0.1 * a and c[i] >= b_lo:
            sig_dir = 1
            sweep_depth = (b_lo - l[i]) / a
            reclaim_1bar = True
        elif h[i] > b_hi + 0.1 * a and c[i] <= b_hi:
            sig_dir = -1
            sweep_depth = (h[i] - b_hi) / a
            reclaim_1bar = True
        elif i >= 2 and l[i - 1] < b_lo - 0.1 * a and c[i - 1] < b_lo and c[i] > b_lo:
            sig_dir = 1
            sweep_depth = (b_lo - min(l[i - 1], l[i])) / a
            reclaim_1bar = False
        elif i >= 2 and h[i - 1] > b_hi + 0.1 * a and c[i - 1] > b_hi and c[i] < b_hi:
            sig_dir = -1
            sweep_depth = (max(h[i - 1], h[i]) - b_hi) / a
            reclaim_1bar = False

        if sig_dir == 0:
            continue

        last_sig = i
        ep = float(c[i])
        sl_px = (min(l[i - 1], l[i]) - 0.2 * a) if sig_dir == 1 else (max(h[i - 1], h[i]) + 0.2 * a)
        sl_dist = max(abs(ep - sl_px), 0.5 * a)
        tp_dist = 1.5 * b_w
        tp_px = (ep + tp_dist) if sig_dir == 1 else (ep - tp_dist)
        cost = 0.30 / sl_dist

        res_r = None
        for k in range(i + 1, min(n, i + 28)):
            if sig_dir == 1:
                if l[k] <= sl_px:
                    res_r = -1.0
                    break
                if h[k] >= tp_px:
                    res_r = tp_dist / sl_dist
                    break
            else:
                if h[k] >= sl_px:
                    res_r = -1.0
                    break
                if l[k] <= tp_px:
                    res_r = tp_dist / sl_dist
                    break
        if res_r is None:
            res_r = ((c[min(n - 1, i + 27)] - ep) / sl_dist) if sig_dir == 1 else ((ep - c[min(n - 1, i + 27)]) / sl_dist)

        prior_move = c[i - box_len] - c[i - box_len - 20]
        is_cont = (sig_dir == 1 and prior_move > 0) or (sig_dir == -1 and prior_move < 0)
        vol_spike = v[i] >= 1.3 * max(vol_ma[i], 1.0)

        recs.append({
            "pnl": res_r - cost,
            "comp": b_w / a,
            "sweep_depth": sweep_depth,
            "reclaim_1bar": reclaim_1bar,
            "is_cont": is_cont,
            "vol_spike": vol_spike,
        })
    return recs


def run_tf(tf: str, bars: int) -> None:
    df = load_csv(tf, bars)
    atr = compute_atr(df, 14)
    oos_start = int(len(df) * 0.6)

    print(f"\n=== {tf} OOS: SESSION-AGNOSTIC AMD BOX CHARACTERISTICS (TP=1.5x Box, Cost=$0.30) ===")
    for blen, bname in ((8, "Short Box (8b)"), (15, "Medium Box (15b)"), (28, "Long Box (28b)")):
        recs = scan_amd_boxes(df, atr, blen, oos_start)
        print(_summarize(f"  {bname} ALL", [r["pnl"] for r in recs]))

    # Deep dive on Medium Box (15b)
    recs15 = scan_amd_boxes(df, atr, 15, oos_start)
    print("  --- Breakdown on 15-bar Box ---")
    print(_summarize("  Tight Box (<=1.5 ATR)", [r["pnl"] for r in recs15 if r["comp"] <= 1.5]))
    print(_summarize("  Normal Box (1.5-2.5 ATR)", [r["pnl"] for r in recs15 if 1.5 < r["comp"] <= 2.5]))
    print(_summarize("  Wide Box (>2.5 ATR)", [r["pnl"] for r in recs15 if r["comp"] > 2.5]))
    print(_summarize("  Continuation (with prior trend)", [r["pnl"] for r in recs15 if r["is_cont"]]))
    print(_summarize("  Reversal (against prior trend)", [r["pnl"] for r in recs15 if not r["is_cont"]]))
    print(_summarize("  1-Bar Instant Reclaim", [r["pnl"] for r in recs15 if r["reclaim_1bar"]]))
    print(_summarize("  2-Bar Slow Reclaim", [r["pnl"] for r in recs15 if not r["reclaim_1bar"]]))
    print(_summarize("  Deep Sweep (>0.4 ATR)", [r["pnl"] for r in recs15 if r["sweep_depth"] > 0.4]))
    print(_summarize("  High Vol Reclaim (>=1.3x)", [r["pnl"] for r in recs15 if r["vol_spike"]]))


if __name__ == "__main__":
    run_tf("M5", 50000)
    run_tf("M15", 15000)
