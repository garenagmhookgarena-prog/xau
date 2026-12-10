"""Central Research File: Time-Decay, Stagnation & Trend-Shift Timing (OOS).

Measures:
  1. Time-Decay Curve: If price has NOT moved >= 1.0*ATR after N bars (1, 3, 6, 12 bars),
     how does P(Trend >=4xATR) drop and P(Zone Break / Reversal) rise?
  2. Squeeze Duration Sweet-Spot: Short (3-5 bars) vs Medium (6-10 bars) vs Long (>10 bars)
  3. Session Clock Exhaustion Windows (Asia, London, NY Open, London Fix, NY Late)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def analyze_time_decay(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t_sec = df["time"].to_numpy(dtype=np.int64)
    n = len(df)
    ext_h = horizon * 2

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        best_atr = 0.0
        broke_any = broke_init
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav > best_atr:
                    best_atr = fav
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    broke_any = True
                    break
        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        r["t4"] = 1 if best_atr >= 4.0 else 0
        r["broke"] = 1 if broke_any else 0
        r["utc_hr"] = int((t_sec[ti] % 86400) // 3600)

        for N in (1, 3, 6, 12):
            # Has NOT yet hit +1.0 ATR and NOT yet invalidated by bar ti+N
            still_waiting = not broke_init and (ti + N < n)
            if still_waiting:
                max_fav_n = 0.0
                for k in range(ti + 1, ti + N + 1):
                    if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                        still_waiting = False
                        break
                    fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                    max_fav_n = max(max_fav_n, fav)
                r[f"stall_{N}"] = 1 if (still_waiting and max_fav_n < 1.0) else 0
            else:
                r[f"stall_{N}"] = 0

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    base_brk = sum(r["broke"] for r in oos) / len(oos) * 100.0

    print(f"\n=== {tf_name} TIME-DECAY OOS (n={len(oos)}) | Base: 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}% | Broke={base_brk:.1f}% ===")
    for N in (1, 3, 6, 12):
        sub = [r for r in oos if r[f"stall_{N}"] == 1]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            brk = sum(r["broke"] for r in sub) / len(sub) * 100.0
            print(f"  Stalled <1ATR after {N:>2} bars | n={len(sub):>4} | 2ATR={b2:>5.1f}% | >=4ATR={t4:>5.1f}% | TrendShift/Broke={brk:>5.1f}%")

    print("  [Session Clock Breakdown]:")
    for sname, lo_h, hi_h in [("Asia (00-06)", 0, 6), ("London (07-11)", 7, 11), ("NY Open (12-14)", 12, 14), ("London Fix (15-16)", 15, 16), ("NY Late (17-23)", 17, 23)]:
        sub = [r for r in oos if lo_h <= r["utc_hr"] <= hi_h]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            print(f"    {sname:<20} | n={len(sub):>4} | 2ATR={b2:>5.1f}% | >=4ATR={t4:>5.1f}%")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="ALL")
    args = ap.parse_args()
    if args.tf in ("M5", "ALL"):
        analyze_time_decay("M5", 50000, 48)
    if args.tf in ("M15", "ALL"):
        analyze_time_decay("M15", 15000, 32)


if __name__ == "__main__":
    main()
