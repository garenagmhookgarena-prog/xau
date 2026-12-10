"""Descriptive Anatomy: Real vs Fake AMD Box Characteristics on XAUUSD M5 (50,000 bars).

Definition (Pure Structural Outcome, No Trading/Cost):
  - Candidate Box: L=12 bars [i-12 .. i-1], Manipulation sweep + reclaim at bar i.
  - REAL AMD Box: Price distributes >= 1.5x Box_Width in the opposite direction within 24 bars
                  BEFORE breaking the Manipulation sweep extreme.
  - FAKE AMD Box: Price breaks the Manipulation sweep extreme first without reaching 1.5x Box_Width.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv


def analyze_m5_amd() -> None:
    df = load_csv("M5", 50000)
    atr = compute_atr(df, 14)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    vol_ma = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()
    n = len(df)

    box_len = 12
    real_rows: list[dict] = []
    fake_rows: list[dict] = []
    last_i = -999

    for i in range(box_len + 25, n - 26):
        if i - last_i < 8:
            continue
        a = max(float(atr[i]), 0.1)
        b_hi = float(np.max(h[i - box_len : i]))
        b_lo = float(np.min(l[i - box_len : i]))
        b_w = b_hi - b_lo
        if b_w < 0.5 * a or b_w > 5.0 * a:
            continue

        sig_dir = 0
        if l[i] < b_lo - 0.1 * a and c[i] >= b_lo:
            sig_dir = 1
            sw_ext = float(l[i])
            sw_depth = (b_lo - l[i]) / a
        elif h[i] > b_hi + 0.1 * a and c[i] <= b_hi:
            sig_dir = -1
            sw_ext = float(h[i])
            sw_depth = (h[i] - b_hi) / a
        else:
            continue

        last_i = i
        tgt = (b_hi + 1.0 * b_w) if sig_dir == 1 else (b_lo - 1.0 * b_w)
        outcome = 0  # 1 = Real, -1 = Fake
        for k in range(i + 1, i + 25):
            if sig_dir == 1:
                if l[k] < sw_ext:
                    outcome = -1
                    break
                if h[k] >= tgt:
                    outcome = 1
                    break
            else:
                if h[k] > sw_ext:
                    outcome = -1
                    break
                if l[k] <= tgt:
                    outcome = 1
                    break
        if outcome == 0:
            continue

        avg_body = float(np.mean(np.abs(c[i - box_len : i] - o[i - box_len : i]))) / b_w
        prior_move = c[i - box_len] - c[i - box_len - 20]
        is_cont = 1.0 if ((sig_dir == 1 and prior_move > 0) or (sig_dir == -1 and prior_move < 0)) else 0.0
        vol_ratio = float(v[i] / max(vol_ma[i], 1.0))
        reclaim_body = float(abs(c[i] - o[i]) / a)
        close_pos = float((c[i] - b_lo) / b_w) if sig_dir == 1 else float((b_hi - c[i]) / b_w)

        row = {
            "box_atr": b_w / a,
            "avg_body_pct": avg_body * 100.0,
            "sweep_atr": sw_depth,
            "reclaim_body_atr": reclaim_body,
            "close_pos_pct": close_pos * 100.0,
            "vol_ratio": vol_ratio,
            "is_cont_pct": is_cont * 100.0,
        }
        if outcome == 1:
            real_rows.append(row)
        else:
            fake_rows.append(row)

    print(f"=== M5 AMD BOX ANATOMY (Real={len(real_rows)} vs Fake={len(fake_rows)}) ===")
    print(f"{'Characteristic':28s} | {'REAL (Median)':>14s} | {'FAKE (Median)':>14s} | {'Diff'}")
    print("-" * 74)
    for k, lbl in (
        ("box_atr", "Box Height (x ATR)"),
        ("avg_body_pct", "Avg Candle Body (% Box)"),
        ("sweep_atr", "Manipulation Sweep (x ATR)"),
        ("reclaim_body_atr", "Reclaim Candle Body (ATR)"),
        ("close_pos_pct", "Reclaim Close Inside (% Box)"),
        ("vol_ratio", "Reclaim Volume (x VolMA20)"),
    ):
        rm = float(np.median([r[k] for r in real_rows]))
        fm = float(np.median([r[k] for r in fake_rows]))
        print(f"{lbl:28s} | {rm:14.2f} | {fm:14.2f} | {rm - fm:+.2f}")

    rc = float(np.mean([r["is_cont_pct"] for r in real_rows]))
    fc = float(np.mean([r["is_cont_pct"] for r in fake_rows]))
    print(f"{'With Prior Trend (%)':28s} | {rc:13.1f}% | {fc:13.1f}% | {rc - fc:+.1f}%")


if __name__ == "__main__":
    analyze_m5_amd()
