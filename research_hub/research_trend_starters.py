"""Research: Post-Touch Behavior, Holding Strength & Confirmation Points of Trend-Starting Zones (>=4xATR)."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def analyze_post_touch(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    if not recs:
        return

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    ext_h = horizon * 2

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        # 1. Extended trend >= 4xATR
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav > best_atr:
                    best_atr = fav
                inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv:
                    break
        r["trend4"] = 1 if best_atr >= 4.0 else 0

        # 2. Bar 0 (touch bar) closes cleanly outside zone in bounce direction (Immediate Rejection)
        r["bar0_close_out"] = 1 if ((c[ti] > zhi) if is_dem else (c[ti] < zlo)) else 0

        # 3. SNAP_1: Bar 0 or Bar +1 closes cleanly outside zone without breaking
        snap1 = r["bar0_close_out"] == 1
        if not snap1 and not broke_init and ti + 1 < n:
            inv1 = (c[ti + 1] < zlo - 0.1 * a) if is_dem else (c[ti + 1] > zhi + 0.1 * a)
            if not inv1:
                snap1 = (c[ti + 1] > zhi) if is_dem else (c[ti + 1] < zlo)
        r["snap_0_or_1"] = 1 if snap1 else 0

        # 4. Immediate push >= 0.5 ATR on Bar 0 or Bar +1 (not stuck)
        push01 = False
        if not broke_init:
            for k in (ti, min(n - 1, ti + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav >= 0.5:
                    push01 = True
        r["fast_push_01"] = 1 if push01 else 0

        # 5. Displacement candle >= 1.0 ATR in bounce direction within bars 0..3
        disp3 = False
        if not broke_init:
            for k in range(ti, min(n, ti + 4)):
                body_dir = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                if body_dir >= 1.0 * a:
                    disp3 = True
                    break
        r["disp_within_3"] = 1 if disp3 else 0

        # 6. Pin Bar / Rejection >= 0.5 ATR at touch
        r["pin_reject_05"] = 1 if float(r.get("reject_atr", 0.0) or 0.0) >= 0.5 else 0

        # 7. Holds above/below zone midpoint for bars +1..+3 (standing firm)
        mid = 0.5 * (zlo + zhi)
        holds_mid = not broke_init and (ti + 3 < n)
        if holds_mid:
            for k in range(ti + 1, ti + 4):
                if (is_dem and c[k] < mid) or ((not is_dem) and c[k] > mid):
                    holds_mid = False
                    break
        r["holds_above_mid_3"] = 1 if holds_mid else 0

        # 8. Stuck in zone after bar 1 (did NOT leave & stayed inside)
        r["stuck_bar1"] = 1 if (not broke_init and not push01 and ti + 1 < n and zlo - 0.1 * a <= c[ti + 1] <= zhi + 0.1 * a) else 0

    _, oos = time_split(recs, 0.4)
    tr = [r for r in oos if r["trend4"] == 1]
    nt = [r for r in oos if r["trend4"] == 0]

    print(f"\n=== {tf_name} OOS Post-Touch Behavior: Trend >=4xATR (n={len(tr)}) vs Non-Trend (n={len(nt)}) ===")
    print(f"{'Post-Touch Behavior':<26} | {'Trend_4ATR':>10} | {'Non_Trend':>10} | {'Diff':>8} | {'P(Trend|Signal)':>15}")
    print("-" * 80)

    checks = [
        ("holds_above_mid_3", "ยืนเหนือกลางโซน 3 แท่ง"),
        ("disp_within_3", "แท่งพุ่ง ≥1ATR ใน 3 แท่ง"),
        ("snap_0_or_1", "ปิดพ้นโซนใน 0–1 แท่ง"),
        ("fast_push_01", "ดีด ≥0.5ATR ใน 0–1 แท่ง"),
        ("bar0_close_out", "แท่งชนปิดพ้นขอบโซนเลย"),
        ("pin_reject_05", "ไส้ปัด Rejection ≥0.5ATR"),
        ("delta_surge", "เกิด Δ SURGE ที่ขอบโซน"),
        ("trend_aligned", "ตามเทรนด์ EMA20/50"),
        ("stuck_bar1", "แช่ในโซนหลังแท่ง 1"),
    ]
    for key, label in checks:
        p_tr = 100.0 * np.mean([1 if r.get(key) else 0 for r in tr])
        p_nt = 100.0 * np.mean([1 if r.get(key) else 0 for r in nt])
        with_sig = [r["trend4"] for r in oos if r.get(key)]
        cond_rate = 100.0 * np.mean(with_sig) if with_sig else 0.0
        print(f"{label:<26} | {p_tr:9.1f}% | {p_nt:9.1f}% | {p_tr - p_nt:+7.1f}pp | {cond_rate:6.1f}% (n={len(with_sig)})")


if __name__ == "__main__":
    analyze_post_touch("M5", 50000, horizon=48)
    analyze_post_touch("M15", 15000, horizon=32)
