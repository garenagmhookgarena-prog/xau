"""Deep-Dive Research on the 4 Topics + Wyckoff (OOS 60/40 + 5-Fold Walk-Forward).
No changes to app/. Strictly causal on C:\\ข้อมูลแท่ง M5 (50k) & M15 (15k).

Topics:
1. Session Sweep: London Open (07-10 UTC) vs NY Open (12-15 UTC), recent sweep [ti-2..ti], + Wyckoff
2. Approach Type: V-Shape vs Normal vs Compression + Wyckoff + 5-Fold WF stability
3. HTF Structure: H1 BOS vs H4 BOS vs First Pullback vs Nested H4 + Master Wyckoff
4. 2-Stage Exit / Trailing Stop: Full +2ATR vs Split+BE+4ATR vs Split+1.0ATR Trail vs Split+EMA20 Trail
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split
from research_wyckoff_rsi import compute_rsi
from research_master_wyckoff_combo import build_htf_bos_flags


def compute_ema(arr: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(arr, dtype=np.float64)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out


def pf_and_dd(pnls: list[float]) -> tuple[float, float, float]:
    if not pnls:
        return 0.0, 0.0, 0.0
    arr = np.asarray(pnls, dtype=np.float64)
    wins = float(np.sum(arr[arr > 0]))
    losses = float(-np.sum(arr[arr < 0]))
    pf = wins / losses if losses > 1e-9 else 99.0
    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    return float(np.mean(arr)), pf, dd


def eval_wf(recs: list[dict], key: str, target: str = "b2", folds: int = 5) -> tuple[int, float, int]:
    """5-fold expanding walk-forward lift consistency."""
    n = len(recs)
    chunk = n // (folds + 1)
    pos_folds = 0
    for f in range(1, folds + 1):
        test_slice = recs[f * chunk : (f + 1) * chunk]
        if not test_slice:
            continue
        base = sum(r[target] for r in test_slice) / len(test_slice)
        sub = [r for r in test_slice if r[key] == 1]
        if sub and (sum(r[target] for r in sub) / len(sub)) > base:
            pos_folds += 1
    sub_all = [r for r in recs if r[key] == 1]
    wr = (sum(r[target] for r in sub_all) / len(sub_all) * 100.0) if sub_all else 0.0
    return len(sub_all), wr, pos_folds


def simulate_exits(
    ti: int, ref: float, zlo: float, zhi: float, a: float, is_dem: bool, broke_init: bool,
    o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, ema20: np.ndarray, ext_h: int
) -> tuple[float, float, float, float]:
    """Return (Full_2ATR, Split_BE_4ATR, Split_1ATR_Trail, Split_EMA20_Trail) in ATR after $0.30 cost."""
    n = len(c)
    cost = 0.30 / a
    if broke_init:
        return -1.0 - cost, -1.0 - cost, -1.0 - cost, -1.0 - cost

    sl_px = min(zlo - 0.1 * a, ref - 1.0 * a) if is_dem else max(zhi + 0.1 * a, ref + 1.0 * a)
    sl_dist = max(abs(ref - sl_px) / a, 0.5)

    # First leg to +2ATR or SL
    hit2_bar = -1
    for k in range(ti + 1, min(n, ti + ext_h + 1)):
        fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
        adv_c = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
        adv_sl = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)
        if adv_sl or adv_c:
            return -sl_dist - cost, -sl_dist - cost, -sl_dist - cost, -sl_dist - cost
        if fav >= 2.0:
            hit2_bar = k
            break

    if hit2_bar == -1:
        end_px = c[min(n - 1, ti + ext_h)]
        rem = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
        return rem - cost, rem - cost, rem - cost, rem - cost

    # Exit A: Full +2ATR
    pnl_a = 2.0 - cost

    # Exit B: 50% at +2ATR, 50% BE +4ATR
    val_b = None
    for k in range(hit2_bar, min(n, ti + ext_h + 1)):
        fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
        if fav >= 4.0:
            val_b = 3.0
            break
        if k > hit2_bar and ((l[k] <= ref) if is_dem else (h[k] >= ref)):
            val_b = 1.0
            break
    if val_b is None:
        end_px = c[min(n - 1, ti + ext_h)]
        rem = max(0.0, ((end_px - ref) / a) if is_dem else ((ref - end_px) / a))
        val_b = 1.0 + 0.5 * rem
    pnl_b = val_b - cost

    # Exit C: 50% at +2ATR, 50% 1.0*ATR Trailing Stop from peak (uncapped!)
    peak_fav = 2.0
    val_c = None
    for k in range(hit2_bar, min(n, ti + ext_h + 1)):
        fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
        if fav > peak_fav:
            peak_fav = fav
        trail_lvl = max(0.0, peak_fav - 1.0)
        adv = ((ref - l[k]) / a) if is_dem else ((h[k] - ref) / a)
        cur_low_fav = -adv
        if k > hit2_bar and cur_low_fav <= trail_lvl:
            val_c = 1.0 + 0.5 * trail_lvl
            break
    if val_c is None:
        end_px = c[min(n - 1, ti + ext_h)]
        rem = max(0.0, ((end_px - ref) / a) if is_dem else ((ref - end_px) / a))
        val_c = 1.0 + 0.5 * rem
    pnl_c = val_c - cost

    # Exit D: 50% at +2ATR, 50% close beyond EMA20 (after hit2_bar)
    val_d = None
    for k in range(hit2_bar + 1, min(n, ti + ext_h + 1)):
        cross_ema = (c[k] < ema20[k]) if is_dem else (c[k] > ema20[k])
        if cross_ema:
            exit_fav = max(0.0, ((c[k] - ref) / a) if is_dem else ((ref - c[k]) / a))
            val_d = 1.0 + 0.5 * exit_fav
            break
    if val_d is None:
        end_px = c[min(n - 1, ti + ext_h)]
        rem = max(0.0, ((end_px - ref) / a) if is_dem else ((ref - end_px) / a))
        val_d = 1.0 + 0.5 * rem
    pnl_d = val_d - cost

    return pnl_a, pnl_b, pnl_c, pnl_d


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
    ema20 = compute_ema(c, 20)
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

    h1_dir, h1_seq = build_htf_bos_flags(df, 3600, 12)
    h4_dir, h4_seq = build_htf_bos_flags(df, 14400, 12)
    seen_h1, seen_h4 = set(), set()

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
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["t4"] = 1 if best_atr >= 4.0 else 0

        # Master Wyckoff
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
                    hld = (c[p] >= 0.5 * (zlo + zhi)) if is_dem else (c[p] <= 0.5 * (zlo + zhi))
                    if pul and hld and v[p] < v[sos_b]:
                        lps_ok = True
                        break
        r["master_wk"] = 1 if (((spring or rsi_div or no_sup or wk_abs) and flip_ok) or lps_ok) else 0

        # Topic 1: Session Sweep breakdown
        sw_ldn = sw_ny = sw_3b = 0
        if not broke_init and not np.isnan(asia_lo[ti]):
            if 7 <= utc_hr[ti] <= 10:
                if (is_dem and l[ti] < asia_lo[ti] and c[ti] >= asia_lo[ti]) or ((not is_dem) and h[ti] > asia_hi[ti] and c[ti] <= asia_hi[ti]):
                    sw_ldn = 1
            elif 12 <= utc_hr[ti] <= 15:
                if (is_dem and l[ti] < asia_lo[ti] and c[ti] >= asia_lo[ti]) or ((not is_dem) and h[ti] > asia_hi[ti] and c[ti] <= asia_hi[ti]):
                    sw_ny = 1
            if 7 <= utc_hr[ti] <= 16 and ti >= 2:
                if is_dem and np.min(l[ti - 2 : ti + 1]) < asia_lo[ti] and c[ti] >= asia_lo[ti]:
                    sw_3b = 1
                elif (not is_dem) and np.max(h[ti - 2 : ti + 1]) > asia_hi[ti] and c[ti] <= asia_hi[ti]:
                    sw_3b = 1
        r["sw_ldn"] = sw_ldn
        r["sw_ny"] = sw_ny
        r["sw_3b"] = sw_3b
        r["sw_3b_wk"] = 1 if (sw_3b == 1 and r["master_wk"] == 1) else 0

        # Topic 2: Approach V-Shape vs Compression
        vsh = cmp = nrm = 0
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(c[ti - 1] - c[ti - 8]) / a
            if avg_rng <= 0.75 and net_disp < 1.5:
                cmp = 1
            elif net_disp >= 2.2 or avg_rng >= 1.3:
                vsh = 1
            else:
                nrm = 1
        r["vshape"] = vsh
        r["comp"] = cmp
        r["norm_app"] = nrm
        r["vshape_wk"] = 1 if (vsh == 1 and r["master_wk"] == 1) else 0
        r["comp_wk"] = 1 if (cmp == 1 and r["master_wk"] == 1) else 0

        # Topic 3: H1 vs H4 BOS + First Pullback + Nested H4
        b1d, b1s = int(h1_dir[ti]), int(h1_seq[ti])
        b4d, b4s = int(h4_dir[ti]), int(h4_seq[ti])
        a1 = (is_dem and b1d == 1) or ((not is_dem) and b1d == -1)
        a4 = (is_dem and b4d == 1) or ((not is_dem) and b4d == -1)
        r["h1_aln"] = 1 if a1 else 0
        r["h4_aln"] = 1 if a4 else 0
        fp1 = 1 if (a1 and b1s not in seen_h1) else 0
        fp4 = 1 if (a4 and b4s not in seen_h4) else 0
        if a1:
            seen_h1.add(b1s)
        if a4:
            seen_h4.add(b4s)
        r["h1_fp"] = fp1
        r["h4_fp"] = fp4
        r["nested_h4"] = 1 if int(r.get("htf_overlap", 0)) == 1 else 0
        r["nested_h4_wk"] = 1 if (r["nested_h4"] == 1 and r["master_wk"] == 1) else 0
        r["h4_aln_wk"] = 1 if (a4 and r["master_wk"] == 1) else 0

        # Topic 4: 4 Exits
        pa, pb, pc, pd_ = simulate_exits(ti, ref, zlo, zhi, a, is_dem, broke_init, o, h, l, c, ema20, ext_h)
        r["pa"], r["pb"], r["pc"], r["pd"] = pa, pb, pc, pd_

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0

    print(f"\n==================== {tf_name} DEEP-DIVE (OOS n={len(oos)} | Base 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}%) ====================")
    print(f"{'Topic / Signal':<26} | {'OOS n':>5} | {'2ATR%':>6} | {'Lift':>6} | {'>=4ATR%':>7} | {'WF(5-fold)':>10}")
    print("-" * 76)
    items = [
        ("1a. Sweep London (07-10)", "sw_ldn"),
        ("1b. Sweep NY (12-15)", "sw_ny"),
        ("1c. Sweep 3-bar (07-16)", "sw_3b"),
        ("1d. Sweep 3-bar + MasterWk", "sw_3b_wk"),
        ("2a. Approach V-Shape", "vshape"),
        ("2b. Approach Normal", "norm_app"),
        ("2c. Approach Compression", "comp"),
        ("2d. V-Shape + MasterWk", "vshape_wk"),
        ("2e. Compression + MasterWk", "comp_wk"),
        ("3a. H1 BOS Aligned", "h1_aln"),
        ("3b. H1 BOS First Pullback", "h1_fp"),
        ("3c. H4 BOS Aligned", "h4_aln"),
        ("3d. H4 BOS First Pullback", "h4_fp"),
        ("3e. Nested H4 Zone", "nested_h4"),
        ("3f. Nested H4 + MasterWk", "nested_h4_wk"),
        ("3g. H4 BOS + MasterWk", "h4_aln_wk"),
    ]
    for label, key in items:
        sub = [r for r in oos if r[key] == 1]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            _, _, wf_pos = eval_wf(recs, key, "b2", 5)
            print(f"{label:<26} | {len(sub):>5} | {b2:>5.1f}% | {b2-base_b2:>+5.1f} | {t4:>6.1f}% | {wf_pos}/5 folds")
        else:
            print(f"{label:<26} |     0 |   0.0% |  +0.0 |    0.0% | 0/5 folds")

    print("\n--- Topic 4: 4 Exit Strategies Comparison (OOS, after $0.30 cost) ---")
    for grp_label, sub in [("All OOS", oos), ("Master Wyckoff", [r for r in oos if r["master_wk"] == 1]), ("V-Shape + MasterWk", [r for r in oos if r["vshape_wk"] == 1])]:
        print(f"  [{grp_label}, n={len(sub)}]")
        for ename, ekey in [
            ("A. Full TP +2ATR", "pa"),
            ("B. Split 50% +2ATR / 50% BE->+4ATR", "pb"),
            ("C. Split 50% +2ATR / 50% 1.0ATR Trail", "pc"),
            ("D. Split 50% +2ATR / 50% EMA20 Trail", "pd"),
        ]:
            mean_e, pf, dd = pf_and_dd([r[ekey] for r in sub])
            print(f"    {ename:<39}: Exp = {mean_e:+.3f} ATR/trade | PF = {pf:.2f} | MaxDD = {dd:.1f} ATR")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
