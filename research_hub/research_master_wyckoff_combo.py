"""Master Research: Unified OOS Test of H4 BOS, Session Sweep, V-Shape vs Compression,
Wyckoff Suite (Spring, NoSupply, Absorption, LPS, RSI Div+Flip), and 2-Stage Exit.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split
from research_wyckoff_rsi import compute_rsi


def build_htf_bos_flags(df: pd.DataFrame, tf_seconds: int = 14400, max_bars_active: int = 12) -> tuple[np.ndarray, np.ndarray]:
    """Causal HTF (default H4=14400s) BOS direction (+1 bull, -1 bear, 0 none) & sequence id."""
    t_sec = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)

    htf_id = t_sec // tf_seconds
    bos_dir = np.zeros(n, dtype=np.int8)
    bos_seq = np.zeros(n, dtype=np.int32)

    htf_h, htf_l = [], []
    cur_id = htf_id[0]
    cur_h, cur_l, cur_c = h[0], l[0], c[0]
    last_sw_h = np.nan
    last_sw_l = np.nan
    active_dir = 0
    active_seq = 0
    bars_since = 999

    for i in range(n):
        if htf_id[i] != cur_id:
            htf_h.append(cur_h)
            htf_l.append(cur_l)
            m = len(htf_h)
            if m >= 3:
                if htf_h[-2] > htf_h[-3] and htf_h[-2] > htf_h[-1]:
                    last_sw_h = htf_h[-2]
                if htf_l[-2] < htf_l[-3] and htf_l[-2] < htf_l[-1]:
                    last_sw_l = htf_l[-2]
            if not np.isnan(last_sw_h) and cur_c > last_sw_h:
                active_dir = 1
                active_seq += 1
                bars_since = 0
                last_sw_h = np.nan
            elif not np.isnan(last_sw_l) and cur_c < last_sw_l:
                active_dir = -1
                active_seq += 1
                bars_since = 0
                last_sw_l = np.nan
            else:
                bars_since += 1
                if bars_since > max_bars_active:
                    active_dir = 0
            cur_id = htf_id[i]
            cur_h, cur_l, cur_c = h[i], l[i], c[i]
        else:
            if h[i] > cur_h:
                cur_h = h[i]
            if l[i] < cur_l:
                cur_l = l[i]
            cur_c = c[i]
        bos_dir[i] = active_dir
        bos_seq[i] = active_seq

    return bos_dir, bos_seq


def eval_row(recs: list[dict], key: str) -> tuple[int, float, float, float, float]:
    sub = [r for r in recs if r[key] == 1]
    if not sub:
        return 0, 0.0, 0.0, 0.0, 0.0
    b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
    t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
    ef = float(np.mean([r["pnl_full"] for r in sub]))
    es = float(np.mean([r["pnl_split"] for r in sub]))
    return len(sub), b2, t4, ef, es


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

    # Asian H/L causal
    utc_day = t_sec // 86400
    utc_hr = (t_sec % 86400) // 3600
    asia_hi = np.full(n, np.nan)
    asia_lo = np.full(n, np.nan)
    cur_d = utc_day[0]
    d_hi, d_lo = -1e18, 1e18
    for i in range(n):
        if utc_day[i] != cur_d:
            cur_d = utc_day[i]
            d_hi, d_lo = -1e18, 1e18
        if utc_hr[i] < 7:
            d_hi = max(d_hi, h[i])
            d_lo = min(d_lo, l[i])
        elif d_hi > -1e17:
            asia_hi[i] = d_hi
            asia_lo[i] = d_lo

    # H4 BOS causal (last 12 H4 bars = 48h)
    h4_dir, h4_seq = build_htf_bos_flags(df, tf_seconds=14400, max_bars_active=12)
    seen_h4_seq = set()

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav > best_atr:
                    best_atr = fav
                inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv:
                    break
        r["t4"] = 1 if best_atr >= 4.0 else 0

        # 1. H4 BOS
        bdir = int(h4_dir[ti])
        bseq = int(h4_seq[ti])
        aligned = (is_dem and bdir == 1) or ((not is_dem) and bdir == -1)
        r["h4_bos_aligned"] = 1 if aligned else 0
        first_pb = 0
        if aligned and bseq not in seen_h4_seq:
            first_pb = 1
            seen_h4_seq.add(bseq)
        r["h4_first_pb"] = first_pb

        # 2. Session Sweep (London/NY sweeping Asian H/L)
        s_sweep = 0
        if not broke_init and 7 <= utc_hr[ti] <= 16 and not np.isnan(asia_lo[ti]):
            if is_dem and l[ti] < asia_lo[ti] and c[ti] >= asia_lo[ti]:
                s_sweep = 1
            elif (not is_dem) and h[ti] > asia_hi[ti] and c[ti] <= asia_hi[ti]:
                s_sweep = 1
        r["session_sweep"] = s_sweep

        # 3. Approach V-Shape vs Compression
        comp, vshape = 0, 0
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(c[ti - 1] - c[ti - 8]) / a
            if avg_rng <= 0.75 and net_disp < 1.5:
                comp = 1
            if net_disp >= 2.2 or avg_rng >= 1.3:
                vshape = 1
        r["vshape"] = vshape
        r["comp"] = comp

        # 4. Wyckoff: Spring/UTAD, RSI Div, NoSupply/NoDemand, Absorption, RSI Flip <=3, LPS
        spring = 0
        if ti >= 12 and not broke_init:
            if is_dem and ((l[ti] < np.min(l[ti - 12 : ti])) or (l[ti] < zlo)) and c[ti] >= zlo:
                spring = 1
            elif (not is_dem) and ((h[ti] > np.max(h[ti - 12 : ti])) or (h[ti] > zhi)) and c[ti] <= zhi:
                spring = 1
        r["wk_spring"] = spring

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
        r["rsi_div"] = rsi_div

        no_sup = 0
        if not broke_init:
            for k in range(ti, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if (h[k] - l[k]) <= 0.7 * a and abs(c[k] - o[k]) <= 0.35 * a and v[k] <= 0.75 * max(vol_ma[k], 1.0):
                    no_sup = 1
                    break
        r["wk_nosup"] = no_sup

        wk_abs = 1 if (not broke_init and v[ti] >= 1.5 * max(vol_ma[ti], 1.0) and abs(c[ti] - o[ti]) <= 0.45 * a) else 0
        r["wk_abs"] = wk_abs

        flip_bar = -1
        if not broke_init:
            for k in range(ti + 1, min(n, ti + 4)):
                if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                    break
                if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
                    flip_bar = k
                    break
                if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
                    flip_bar = k
                    break
        r["rsi_flip3"] = 1 if flip_bar != -1 else 0

        # LPS after SOS
        lps_bar = -1
        if not broke_init:
            sos_bar = -1
            for s in range(ti, min(n, ti + 5)):
                if (is_dem and c[s] < zlo - 0.1 * a) or ((not is_dem) and c[s] > zhi + 0.1 * a):
                    break
                bdir_s = (c[s] - o[s]) if is_dem else (o[s] - c[s])
                out_z = (c[s] > zhi) if is_dem else (c[s] < zlo)
                if bdir_s >= 0.8 * a and out_z:
                    sos_bar = s
                    break
            if sos_bar != -1:
                for p in range(sos_bar + 1, min(n, sos_bar + 6)):
                    if (is_dem and c[p] < zlo - 0.1 * a) or ((not is_dem) and c[p] > zhi + 0.1 * a):
                        break
                    pulled = (l[p] <= c[sos_bar] - 0.2 * a) if is_dem else (h[p] >= c[sos_bar] + 0.2 * a)
                    held = (c[p] >= 0.5 * (zlo + zhi)) if is_dem else (c[p] <= 0.5 * (zlo + zhi))
                    if pulled and held and v[p] < v[sos_bar]:
                        lps_bar = p
                        break
        r["wk_lps"] = 1 if lps_bar != -1 else 0

        # Combined setups
        wk_base = (spring == 1 or rsi_div == 1 or no_sup == 1 or wk_abs == 1)
        r["wk_flip"] = 1 if (wk_base and r["rsi_flip3"] == 1) else 0
        r["vshape_wk_flip"] = 1 if (vshape == 1 and r["wk_flip"] == 1) else 0
        r["h4_wk_flip"] = 1 if (aligned and r["wk_flip"] == 1) else 0
        r["sweep_wk"] = 1 if (s_sweep == 1 and (wk_base or r["rsi_flip3"] == 1)) else 0
        r["master_wyckoff"] = 1 if (r["wk_flip"] == 1 or r["wk_lps"] == 1) else 0
        r["master_wyckoff_vshape"] = 1 if (vshape == 1 and r["master_wyckoff"] == 1) else 0
        r["master_wyckoff_h4"] = 1 if (aligned and r["master_wyckoff"] == 1) else 0

        # 2-Stage Exit Simulation (Full +2ATR vs Split 50% +2ATR / 50% BE+Trail +4ATR)
        cost_atr = 0.30 / a
        pnl_full = -cost_atr
        pnl_split = -cost_atr
        if broke_init:
            pnl_full += -1.0
            pnl_split += -1.0
        else:
            sl_px = min(zlo - 0.1 * a, ref - 1.0 * a) if is_dem else max(zhi + 0.1 * a, ref + 1.0 * a)
            sl_dist = max(abs(ref - sl_px) / a, 0.5)
            hit_2 = False
            a_done = b_done = False
            val_a = val_b = -sl_dist
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                adv_c = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                adv_sl = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)
                if not hit_2:
                    if adv_sl or adv_c:
                        val_a = val_b = -sl_dist
                        a_done = b_done = True
                        break
                    if fav >= 2.0:
                        hit_2 = True
                        val_a = 2.0
                        a_done = True
                        if fav >= 4.0:
                            val_b = 3.0
                            b_done = True
                            break
                else:
                    hit_be = (l[k] <= ref) if is_dem else (h[k] >= ref)
                    if fav >= 4.0:
                        val_b = 3.0
                        b_done = True
                        break
                    if hit_be:
                        val_b = 1.0
                        b_done = True
                        break
            if not a_done:
                end_px = c[min(n - 1, ti + ext_h)]
                val_a = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
            if not b_done:
                end_px = c[min(n - 1, ti + ext_h)]
                rem_v = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
                val_b = (1.0 + 0.5 * max(0.0, rem_v)) if hit_2 else rem_v
            pnl_full += val_a
            pnl_split += val_b

        r["pnl_full"] = pnl_full
        r["pnl_split"] = pnl_split

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    base_ef = float(np.mean([r["pnl_full"] for r in oos]))
    base_es = float(np.mean([r["pnl_split"] for r in oos]))

    print(f"\n=== {tf_name} OOS (n={len(oos)}) | Base: 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}% | Full={base_ef:+.3f} | Split={base_es:+.3f} ===")
    print(f"{'Strategy / Combo':<26} | {'n':>4} | {'2ATR%':>6} | {'>=4ATR%':>7} | {'Full_ATR':>8} | {'Split_ATR':>9}")
    print("-" * 76)
    rows = [
        ("H4 BOS Aligned", "h4_bos_aligned"),
        ("H4 BOS First Pullback", "h4_first_pb"),
        ("Session Sweep (LDN/NY)", "session_sweep"),
        ("Approach V-Shape", "vshape"),
        ("Approach Compression", "comp"),
        ("Wyckoff(Spr|Div|NS|Abs)+Fl", "wk_flip"),
        ("Wk LPS (Pullback SOS)", "wk_lps"),
        ("Master Wk (Flip | LPS)", "master_wyckoff"),
        ("V-Shape + Master Wk", "master_wyckoff_vshape"),
        ("H4 BOS + Master Wk", "master_wyckoff_h4"),
        ("Sweep + Wyckoff/Flip", "sweep_wk"),
    ]
    for label, key in rows:
        cnt, b2, t4, ef, es = eval_row(oos, key)
        print(f"{label:<26} | {cnt:>4} | {b2:>5.1f}% | {t4:>6.1f}% | {ef:>+8.3f} | {es:>+9.3f}")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
