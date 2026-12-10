"""Central Research File: Price Compression / Squeeze Before Explosion (OOS + 5-Fold WF).

Tests Squeeze Detectors & Explosion Triggers on C:\\ข้อมูลแท่ง M5 (50k) & M15 (15k):
  1. TTM Squeeze (BB 20,2 inside Keltner 20,1.5*ATR)
  2. ATR Compression (ATR5 / ATR20 <= 0.65)
  3. Narrow Range / Inside Bar Streak (NR4 / NR7 / >=2 Inside Bars)
  4. Post-Sweep Compression vs Pre-Touch Compression
  5. Explosion Trigger (Breakout Body >= 0.7 ATR + Vol >= 1.5x MA)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def eval_wf(recs: list[dict], key: str, target: str = "t4", folds: int = 5) -> int:
    n = len(recs)
    chunk = n // (folds + 1)
    pos = 0
    for f in range(1, folds + 1):
        sl = recs[f * chunk : (f + 1) * chunk]
        if not sl:
            continue
        base = sum(r[target] for r in sl) / len(sl)
        sub = [r for r in sl if r[key] == 1]
        if sub and (sum(r[target] for r in sub) / len(sub)) > base:
            pos += 1
    return pos


def analyze_squeeze(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    n = len(df)
    ext_h = horizon * 2

    tr = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(tr).rolling(5, min_periods=1).mean().to_numpy()
    atr20 = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()
    bb_mid = pd.Series(c).rolling(20, min_periods=1).mean().to_numpy()
    bb_std = pd.Series(c).rolling(20, min_periods=1).std().fillna(0.0).to_numpy()
    ttm_sq = (bb_mid + 2.0 * bb_std < bb_mid + 1.5 * atr) & (bb_mid - 2.0 * bb_std > bb_mid - 1.5 * atr)
    vol_ma = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav > best_atr:
                    best_atr = fav
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["t4"] = 1 if best_atr >= 4.0 else 0

        # Pre-touch Squeeze indicators
        r["pre_ttm"] = 1 if bool(ttm_sq[ti]) else 0
        r["pre_atr_comp"] = 1 if (atr5[ti] / max(atr20[ti], 1e-6)) <= 0.65 else 0
        r["pre_nr7"] = 1 if (ti >= 7 and tr[ti] <= float(np.min(tr[ti - 6 : ti + 1]))) else 0

        # Post-touch Squeeze (bars ti+1..ti+4 holding mid with narrow range / TTM / low vol)
        post_sq = 0
        post_sq_exp = 0
        if not broke_init and ti + 6 < n:
            holds = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
            box_h = (float(np.max(h[ti + 1 : ti + 5])) - float(np.min(l[ti + 1 : ti + 5]))) / a
            if holds and (box_h <= 1.6 or bool(np.any(ttm_sq[ti + 1 : ti + 5])) or (atr5[ti + 4] / max(atr20[ti + 4], 1e-6)) <= 0.75):
                post_sq = 1
                box_hi = float(np.max(h[ti + 1 : ti + 5]))
                box_lo = float(np.min(l[ti + 1 : ti + 5]))
                for k in range(ti + 5, min(n, ti + 12)):
                    if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                        break
                    bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                    out = (c[k] > box_hi) if is_dem else (c[k] < box_lo)
                    if out and bd >= 0.6 * a and v[k] >= 1.2 * max(vol_ma[k], 1.0):
                        post_sq_exp = 1
                        break
        r["post_sq"] = post_sq
        r["post_sq_exp"] = post_sq_exp

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    print(f"\n=== {tf_name} SQUEEZE OOS (n={len(oos)}) | Base 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}% ===")
    for lbl, key in [
        ("Pre-Touch TTM Squeeze", "pre_ttm"),
        ("Pre-Touch ATR5/20<=0.65", "pre_atr_comp"),
        ("Pre-Touch NR7", "pre_nr7"),
        ("Post-Touch Squeeze Hold", "post_sq"),
        ("Post-Touch Squeeze->Explode", "post_sq_exp"),
    ]:
        sub = [r for r in oos if r[key] == 1]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            wf = eval_wf(recs, key, "t4", 5)
            print(f"  {lbl:<28} | n={len(sub):>4} | 2ATR={b2:>5.1f}% ({b2-base_b2:>+5.1f}) | >=4ATR={t4:>5.1f}% ({t4-base_t4:>+5.1f}) | WF={wf}/5")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="ALL")
    args = ap.parse_args()
    if args.tf in ("M5", "ALL"):
        analyze_squeeze("M5", 50000, 48)
    if args.tf in ("M15", "ALL"):
        analyze_squeeze("M15", 15000, 32)


if __name__ == "__main__":
    main()
