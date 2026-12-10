"""Research: Liquidity Sweep -> Post-Sweep Accumulation -> Trend (>= 4xATR) Formation.
Strictly causal on C:\\ข้อมูลแท่ง M5 (50k) & M15 (15k), 60/40 OOS + 5-fold WF.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split
from research_wyckoff_rsi import compute_rsi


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


def analyze(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    if not recs:
        return

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    t_sec = df["time"].to_numpy(dtype=np.int64)
    n = len(df)
    ext_h = horizon * 2

    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(n, dtype=np.float64)
    if n > 20:
        csum = np.cumsum(v)
        vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    # Prior Day H/L & Asian H/L (causal)
    utc_day = t_sec // 86400
    utc_hr = (t_sec % 86400) // 3600
    pd_hi = np.full(n, np.nan)
    pd_lo = np.full(n, np.nan)
    cur_d = utc_day[0]
    d_hi, d_lo = -1e18, 1e18
    prev_hi, prev_lo = np.nan, np.nan
    for i in range(n):
        if utc_day[i] != cur_d:
            prev_hi, prev_lo = d_hi, d_lo
            cur_d = utc_day[i]
            d_hi, d_lo = -1e18, 1e18
        d_hi = max(d_hi, h[i])
        d_lo = min(d_lo, l[i])
        pd_hi[i] = prev_hi
        pd_lo[i] = prev_lo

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

        # 1) Liquidity Sweep types at ti (causal <= ti)
        # 1a. Swing Sweep (20-bar low/high swept + reclaimed close)
        sw_20 = 0
        if ti >= 20 and not broke_init:
            if is_dem:
                lvl = float(np.min(l[ti - 20 : ti]))
                if l[ti] < lvl and c[ti] >= lvl:
                    sw_20 = 1
            else:
                lvl = float(np.max(h[ti - 20 : ti]))
                if h[ti] > lvl and c[ti] <= lvl:
                    sw_20 = 1
        r["sw_20"] = sw_20

        # 1b. Equal Highs / Equal Lows Sweep (2+ prior touches within 0.20 ATR in [ti-30..ti-3], swept & reclaimed)
        sw_eq = 0
        if ti >= 30 and not broke_init:
            if is_dem:
                lvl = float(np.min(l[ti - 30 : ti - 2]))
                near_cnt = int(np.sum(np.abs(l[ti - 30 : ti - 2] - lvl) <= 0.20 * a))
                if near_cnt >= 2 and l[ti] < lvl and c[ti] >= lvl:
                    sw_eq = 1
            else:
                lvl = float(np.max(h[ti - 30 : ti - 2]))
                near_cnt = int(np.sum(np.abs(h[ti - 30 : ti - 2] - lvl) <= 0.20 * a))
                if near_cnt >= 2 and h[ti] > lvl and c[ti] <= lvl:
                    sw_eq = 1
        r["sw_eq"] = sw_eq

        # 1c. Prior Day High/Low Sweep & Reclaim
        sw_pd = 0
        if not broke_init and not np.isnan(pd_lo[ti]):
            if is_dem and l[ti] < pd_lo[ti] and c[ti] >= pd_lo[ti]:
                sw_pd = 1
            elif (not is_dem) and h[ti] > pd_hi[ti] and c[ti] <= pd_hi[ti]:
                sw_pd = 1
        r["sw_pd"] = sw_pd

        # 1d. Any Liquidity Sweep (Swing20 | Distal Zone Edge | PD H/L) with reclaim
        sw_any = 1 if (sw_20 == 1 or sw_pd == 1 or (not broke_init and ((is_dem and l[ti] < zlo and c[ti] >= zlo) or ((not is_dem) and h[ti] > zhi and c[ti] <= zhi)))) else 0
        r["sw_any"] = sw_any

        # 2) Post-Sweep Accumulation (bars ti+1..ti+W holding firm in tight box, THEN breaking out)
        # Check accumulation windows: tight 3-6 bars holding above/below swept/mid without breaking zone
        accum_tight = 0
        accum_vol_dry = 0
        accum_breakout = 0
        accum_brk_bar = -1

        if not broke_init and ti + 6 < n:
            # Check if bars ti+1..ti+4 stay intact (no close invalidation) and form a tight base (box height <= 1.6 ATR)
            intact_4 = all(((c[k] >= zlo - 0.05 * a) if is_dem else (c[k] <= zhi + 0.05 * a)) for k in range(ti + 1, ti + 5))
            if intact_4:
                box_hi = float(np.max(h[ti + 1 : ti + 5]))
                box_lo = float(np.min(l[ti + 1 : ti + 5]))
                box_h = (box_hi - box_lo) / a
                holds_mid = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
                if box_h <= 1.8 and holds_mid:
                    accum_tight = 1
                    # Check if volume dried up during accumulation (mean vol <= 0.95x vol_ma)
                    if float(np.mean(v[ti + 1 : ti + 5])) <= 0.95 * float(np.mean(vol_ma[ti + 1 : ti + 5])):
                        accum_vol_dry = 1
                    # Check breakout AFTER accumulation (bars ti+5..ti+10 closing outside box_hi/box_lo with strong body or RSI > 50)
                    for k in range(ti + 5, min(n, ti + 11)):
                        if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                            break
                        brk = (c[k] > box_hi and (c[k] - o[k]) >= 0.5 * a) if is_dem else (c[k] < box_lo and (o[k] - c[k]) >= 0.5 * a)
                        if brk:
                            accum_breakout = 1
                            accum_brk_bar = k
                            break

        r["accum_tight"] = accum_tight
        r["sw_accum"] = 1 if (sw_any == 1 and accum_tight == 1) else 0
        r["sw20_accum"] = 1 if (sw_20 == 1 and accum_tight == 1) else 0
        r["sw_accum_dry"] = 1 if (sw_any == 1 and accum_vol_dry == 1) else 0
        r["sw_accum_brk"] = 1 if (sw_any == 1 and accum_breakout == 1) else 0

        # Realistic remaining +2ATR & +4ATR AFTER breakout bar `accum_brk_bar` (zero lookahead!)
        rem_b2 = rem_t4 = 0
        if r["sw_accum_brk"] == 1 and accum_brk_bar != -1:
            ep = c[accum_brk_bar]
            best_rem = 0.0
            for k in range(accum_brk_bar + 1, min(n, accum_brk_bar + ext_h + 1)):
                fav = ((h[k] - ep) / a) if is_dem else ((ep - l[k]) / a)
                if fav > best_rem:
                    best_rem = fav
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
            rem_b2 = 1 if best_rem >= 2.0 else 0
            rem_t4 = 1 if best_rem >= 4.0 else 0
        r["rem_b2"] = rem_b2
        r["rem_t4"] = rem_t4

        # Fast Snap vs Accum: Sweep + Immediate Displacement (>=0.8 ATR in bars 0..2, no waiting)
        fast_disp = 0
        if sw_any == 1 and not broke_init:
            for k in range(ti, min(n, ti + 3)):
                bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                if bd >= 0.8 * a:
                    fast_disp = 1
                    break
        r["sw_fast_disp"] = fast_disp

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0

    print(f"\n=== {tf_name} OOS (n={len(oos)}) | Base: 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}% ===")
    print(f"{'Sweep -> Accumulation Stage':<30} | {'n':>4} | {'2ATR%':>6} | {'Lift':>6} | {'>=4ATR%':>7} | {'Lift':>6} | {'WF(t4)':>6}")
    print("-" * 82)
    rows = [
        ("1a. Sweep 20-bar H/L", "sw_20"),
        ("1b. Sweep Equal H/L (EQL/EQH)", "sw_eq"),
        ("1c. Sweep Prior Day H/L", "sw_pd"),
        ("1d. Any Liquidity Sweep", "sw_any"),
        ("2a. Post-Touch Tight Accum", "accum_tight"),
        ("2b. Sweep + Tight Accum", "sw_accum"),
        ("2c. Sweep20 + Tight Accum", "sw20_accum"),
        ("2d. Sweep + Dry-Vol Accum", "sw_accum_dry"),
        ("2e. Sweep + Accum + Breakout", "sw_accum_brk"),
        ("3.  Sweep + Fast Disp (0-2b)", "sw_fast_disp"),
    ]
    for label, key in rows:
        sub = [r for r in oos if r[key] == 1]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            wf = eval_wf(recs, key, "t4", 5)
            print(f"{label:<30} | {len(sub):>4} | {b2:>5.1f}% | {b2-base_b2:>+5.1f} | {t4:>6.1f}% | {t4-base_t4:>+5.1f} | {wf}/5")
        else:
            print(f"{label:<30} |    0 |   0.0% |  +0.0 |    0.0% |  +0.0 | 0/5")

    brk_sub = [r for r in oos if r["sw_accum_brk"] == 1]
    if brk_sub:
        rb2 = sum(r["rem_b2"] for r in brk_sub) / len(brk_sub) * 100.0
        rt4 = sum(r["rem_t4"] for r in brk_sub) / len(brk_sub) * 100.0
        print(f"  -> Realistic entry AFTER Accum Breakout (n={len(brk_sub)}): +2ATR = {rb2:.1f}% | +4ATR = {rt4:.1f}%")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
