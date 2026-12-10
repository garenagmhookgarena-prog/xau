"""Measure exact OOS frequency (signals/week, signals/day, median & mean wait hours) for >60% WR signals."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split
from research_wyckoff_rsi import compute_rsi
from research_master_wyckoff_combo import build_htf_bos_flags


def analyze_freq(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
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

    h4_dir, _ = build_htf_bos_flags(df, 14400, 12)

    # Prior Day H/L
    utc_day = t_sec // 86400
    pd_hi = np.full(n, np.nan)
    pd_lo = np.full(n, np.nan)
    cur_d = utc_day[0]
    d_hi, d_lo = -1e18, 1e18
    p_hi, p_lo = np.nan, np.nan
    for i in range(n):
        if utc_day[i] != cur_d:
            p_hi, p_lo = d_hi, d_lo
            cur_d = utc_day[i]
            d_hi, d_lo = -1e18, 1e18
        d_hi = max(d_hi, h[i])
        d_lo = min(d_lo, l[i])
        pd_hi[i], pd_lo[i] = p_hi, p_lo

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
        r["ts"] = int(t_sec[ti])

        # Wyckoff components
        spring = 0
        if ti >= 12 and not broke_init:
            if is_dem and ((l[ti] < np.min(l[ti - 12 : ti])) or (l[ti] < zlo)) and c[ti] >= zlo:
                spring = 1
            elif (not is_dem) and ((h[ti] > np.max(h[ti - 12 : ti])) or (h[ti] > zhi)) and c[ti] <= zhi:
                spring = 1
        rsi_div = 0
        if ti >= 30:
            if is_dem:
                ci = ti - 2 + int(np.argmin(l[ti - 2 : ti + 1]))
                pi = (ti - 30) + int(np.argmin(l[ti - 30 : ti - 3]))
                if l[ci] <= l[pi] + 0.15 * a and rsi[ci] >= rsi[pi] + 2.0 and rsi[pi] <= 45.0:
                    rsi_div = 1
            else:
                ci = ti - 2 + int(np.argmax(h[ti - 2 : ti + 1]))
                pi = (ti - 30) + int(np.argmax(h[ti - 30 : ti - 3]))
                if h[ci] >= h[pi] - 0.15 * a and rsi[ci] <= rsi[pi] - 2.0 and rsi[pi] >= 55.0:
                    rsi_div = 1
        no_sup = 0
        if not broke_init:
            for k in range(ti, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if (h[k] - l[k]) <= 0.7 * a and abs(c[k] - o[k]) <= 0.35 * a and v[k] <= 0.75 * max(vol_ma[k], 1.0):
                    no_sup = 1
                    break
        wk_abs = 1 if (not broke_init and v[ti] >= 1.5 * max(vol_ma[ti], 1.0) and abs(c[ti] - o[ti]) <= 0.45 * a) else 0
        flip_ok = False
        if not broke_init:
            for k in range(ti + 1, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
                    flip_ok = True
                    break
                if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
                    flip_ok = True
                    break
        lps_ok = False
        if not broke_init:
            sos_b = -1
            for s in range(ti, min(n, ti + 5)):
                if (is_dem and c[s] < zlo - 0.1 * a) or ((not is_dem) and c[s] > zhi + 0.1 * a):
                    break
                bd = (c[s] - o[s]) if is_dem else (o[s] - c[s])
                oz = (c[s] > zhi) if is_dem else (c[s] < zlo)
                if bd >= 0.8 * a and oz:
                    sos_b = s
                    break
            if sos_b != -1:
                for p in range(sos_b + 1, min(n, sos_b + 6)):
                    if (is_dem and c[p] < zlo - 0.1 * a) or ((not is_dem) and c[p] > zhi + 0.1 * a):
                        break
                    pul = (l[p] <= c[sos_b] - 0.2 * a) if is_dem else (h[p] >= c[sos_b] + 0.2 * a)
                    hld = (c[p] >= mid) if is_dem else (c[p] <= mid)
                    if pul and hld and v[p] < v[sos_b]:
                        lps_ok = True
                        break

        r["master_wk"] = 1 if (((spring or rsi_div or no_sup or wk_abs) and flip_ok) or lps_ok) else 0
        r["wk_lps"] = 1 if lps_ok else 0

        vsh = 0
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(c[ti - 1] - c[ti - 8]) / a
            if net_disp >= 2.2 or avg_rng >= 1.3:
                vsh = 1
        r["vshape_wk"] = 1 if (vsh == 1 and r["master_wk"] == 1) else 0
        b4d = int(h4_dir[ti])
        r["h4_wk"] = 1 if (((is_dem and b4d == 1) or ((not is_dem) and b4d == -1)) and r["master_wk"] == 1) else 0

        # Liquidity Sweep + Accum / Fast Disp
        sw_20 = 0
        if ti >= 20 and not broke_init:
            if is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti]):
                sw_20 = 1
            elif (not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti]):
                sw_20 = 1
        sw_pd = 0
        if not broke_init and not np.isnan(pd_lo[ti]):
            if (is_dem and l[ti] < pd_lo[ti] and c[ti] >= pd_lo[ti]) or ((not is_dem) and h[ti] > pd_hi[ti] and c[ti] <= pd_hi[ti]):
                sw_pd = 1
        sw_any = 1 if (sw_20 == 1 or sw_pd == 1 or (not broke_init and ((is_dem and l[ti] < zlo and c[ti] >= zlo) or ((not is_dem) and h[ti] > zhi and c[ti] <= zhi)))) else 0

        sw_accum = sw_accum_brk = sw_fast = 0
        if sw_any == 1 and not broke_init and ti + 6 < n:
            intact_4 = all(((c[k] >= zlo - 0.05 * a) if is_dem else (c[k] <= zhi + 0.05 * a)) for k in range(ti + 1, ti + 5))
            if intact_4:
                box_hi = float(np.max(h[ti + 1 : ti + 5]))
                box_lo = float(np.min(l[ti + 1 : ti + 5]))
                holds_mid = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
                if (box_hi - box_lo) / a <= 1.8 and holds_mid:
                    sw_accum = 1
                    for k in range(ti + 5, min(n, ti + 11)):
                        if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                            break
                        if (is_dem and c[k] > box_hi and (c[k] - o[k]) >= 0.5 * a) or ((not is_dem) and c[k] < box_lo and (o[k] - c[k]) >= 0.5 * a):
                            sw_accum_brk = 1
                            break
            for k in range(ti, min(n, ti + 3)):
                bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                if bd >= 0.8 * a:
                    sw_fast = 1
                    break

        r["sw_accum"] = sw_accum
        r["sw_accum_brk"] = sw_accum_brk
        r["sw_fast"] = sw_fast
        r["unified_60plus"] = 1 if (r["master_wk"] == 1 or sw_accum == 1 or sw_fast == 1) else 0

    _, oos = time_split(recs, 0.4)
    span_days = (oos[-1]["ts"] - oos[0]["ts"]) / 86400.0
    span_weeks = span_days / 7.0
    print(f"\n=== {tf_name} OOS Span: {span_days:.1f} days ({span_weeks:.1f} weeks) | Total Touches = {len(oos)} ===")
    print(f"{'Signal (>60% WR)':<28} | {'n':>4} | {'2ATR%':>6} | {'>=4ATR%':>7} | {'/Week':>6} | {'/Day':>5} | {'Wait (Med/Avg)':>16}")
    print("-" * 88)

    for label, key in [
        ("Unified (>60% Engine)", "unified_60plus"),
        ("Master Wyckoff (Flip|LPS)", "master_wk"),
        ("Wk LPS (Pullback SOS)", "wk_lps"),
        ("H4 BOS + Master Wyckoff", "h4_wk"),
        ("V-Shape + Master Wyckoff", "vshape_wk"),
        ("Sweep + Fast Disp (0-2b)", "sw_fast"),
        ("Sweep + Tight Accum", "sw_accum"),
        ("Sweep -> Accum -> Breakout", "sw_accum_brk"),
    ]:
        sub = [r for r in oos if r[key] == 1]
        if not sub:
            continue
        b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
        t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
        per_wk = len(sub) / span_weeks
        per_day = len(sub) / span_days
        if len(sub) >= 2:
            gaps_hr = np.diff([r["ts"] for r in sub]) / 3600.0
            med_h = float(np.median(gaps_hr))
            avg_h = float(np.mean(gaps_hr))
            wait_str = f"{med_h:.1f}h / {avg_h:.1f}h"
        else:
            wait_str = "-"
        print(f"{label:<28} | {len(sub):>4} | {b2:>5.1f}% | {t4:>6.1f}% | {per_wk:>5.1f} | {per_day:>5.2f} | {wait_str:>16}")

    # Duplicate / Overlap analysis on Unified (>60% Engine)
    uni = [r for r in oos if r["unified_60plus"] == 1]
    if uni:
        zkeys = [(round(float(r["low"]), 2), round(float(r["high"]), 2), r["type"]) for r in uni]
        unique_zones = len(set(zkeys))
        dup_zone_pct = (len(uni) - unique_zones) / len(uni) * 100.0
        gaps_min = np.diff([r["ts"] for r in uni]) / 60.0
        within_15m = int(np.sum(gaps_min <= 15.0))
        within_60m = int(np.sum(gaps_min <= 60.0))
        within_4h = int(np.sum(gaps_min <= 240.0))
        # Sub-signal overlap on same touch
        multi_rule = sum(1 for r in uni if (r["master_wk"] + r["sw_accum"] + r["sw_fast"]) >= 2)
        both_wk_sw = sum(1 for r in uni if r["master_wk"] == 1 and (r["sw_accum"] == 1 or r["sw_fast"] == 1))
        print(f"  [Duplicate/Overlap @ {tf_name} Unified n={len(uni)}]:")
        print(f"    - Unique Zones = {unique_zones}/{len(uni)} (Same-zone repeat = {dup_zone_pct:.1f}%)")
        print(f"    - Time clustering: <=15m = {within_15m} ({within_15m/len(uni)*100:.1f}%), <=1h = {within_60m} ({within_60m/len(uni)*100:.1f}%), <=4h = {within_4h} ({within_4h/len(uni)*100:.1f}%)")
        print(f"    - Multi-rule on same touch (>=2 rules): {multi_rule}/{len(uni)} ({multi_rule/len(uni)*100:.1f}%) | Wyckoff+Sweep overlap: {both_wk_sw}/{len(uni)} ({both_wk_sw/len(uni)*100:.1f}%)")
    return uni


def main() -> None:
    u_m5 = analyze_freq("M5", 50000, 48)
    u_m15 = analyze_freq("M15", 15000, 32)
    if u_m5 and u_m15:
        ts15 = np.array([r["ts"] for r in u_m15], dtype=np.int64)
        overlap_m5_m15 = 0
        for r in u_m5:
            if np.any(np.abs(ts15 - r["ts"]) <= 900):  # within +-15 min
                overlap_m5_m15 += 1
        print(f"\n[Cross-TF Overlap M5 vs M15 within +-15 min]: {overlap_m5_m15}/{len(u_m5)} M5 signals ({overlap_m5_m15/len(u_m5)*100:.1f}%) match an M15 signal")


if __name__ == "__main__":
    main()
