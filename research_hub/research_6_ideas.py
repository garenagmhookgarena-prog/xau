"""Research: Testing the 6 Proposed Ideas (OOS 60/40 Split on M5 50k & M15 15k).

1. Flip Zone (Broken zone -> Break & Retest from opposite side)
2. Delta Absorption & Divergence (causal Close-Location Volume Delta proxy on CSV)
3. Session Sweep (Asian High/Low swept during London/NY Open & reclaimed)
4. Approach Type: Compression vs V-Shape Exhaustion
5. First Pullback after H1 Break of Structure (BOS)
6. 2-Stage Exit (50% at +2ATR + 50% Trailing to +4ATR) vs Full-TP +2ATR
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def eval_stats(recs: list[dict], key: str, target: str) -> tuple[int, float, float]:
    sub = [r for r in recs if r[key] == 1]
    base = sum(r[target] for r in recs) / len(recs) * 100.0 if recs else 0.0
    if not sub:
        return 0, 0.0, 0.0
    win = sum(r[target] for r in sub) / len(sub) * 100.0
    return len(sub), win, win - base


def test_flip_zones(df: pd.DataFrame, atr: np.ndarray, recs: list[dict], horizon: int) -> tuple[int, float, float, int, float]:
    """Idea 1: Track broken zones and test their first retest from the flipped side (OOS only)."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    split_idx = int(n * 0.6)
    ext_h = horizon * 2

    # Collect broken zones from recs
    broken = []
    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        # Find exact break bar within horizon
        brk_bar = -1
        for k in range(ti, min(n, ti + horizon + 1)):
            if (is_dem and c[k] < zlo - 0.1 * a) or ((not is_dem) and c[k] > zhi + 0.1 * a):
                brk_bar = k
                break
        if brk_bar != -1 and brk_bar >= split_idx:
            broken.append((brk_bar, not is_dem, zlo, zhi, a))  # flipped direction!

    # Deduplicate by (zlo, zhi) and scan first retest after break
    seen_zones = set()
    b2_list, t4_list = [], []
    hold3_b2, hold3_t4 = [], []
    for brk_bar, flip_dem, zlo, zhi, a in broken:
        zkey = (round(zlo, 2), round(zhi, 2), flip_dem)
        if zkey in seen_zones:
            continue
        seen_zones.add(zkey)
        # Wait at least 2 bars after break, then look up to 120 bars for retest
        for k in range(brk_bar + 2, min(n - ext_h - 1, brk_bar + 120)):
            touched = (l[k] <= zhi and h[k] >= zlo) if flip_dem else (h[k] >= zlo and l[k] <= zhi)
            if not touched:
                continue
            # Check if bar k already invalidated the flipped zone
            inv0 = (c[k] < zlo - 0.1 * a) if flip_dem else (c[k] > zhi + 0.1 * a)
            if inv0:
                break
            ref = float(np.clip(l[k] if flip_dem else h[k], zlo, zhi))
            best_atr = 0.0
            for m in range(k + 1, min(n, k + ext_h + 1)):
                fav = ((h[m] - ref) / a) if flip_dem else ((ref - l[m]) / a)
                if fav > best_atr:
                    best_atr = fav
                inv = (c[m] < zlo - 0.1 * a) if flip_dem else (c[m] > zhi + 0.1 * a)
                if inv:
                    break
            b2 = 1 if best_atr >= 2.0 else 0
            t4 = 1 if best_atr >= 4.0 else 0
            b2_list.append(b2)
            t4_list.append(t4)

            # Check holds mid 3 bars
            mid = 0.5 * (zlo + zhi)
            hm3 = k + 3 < n and all(((c[m] >= mid) if flip_dem else (c[m] <= mid)) for m in range(k + 1, k + 4))
            if hm3:
                hold3_b2.append(b2)
                hold3_t4.append(t4)
            break

    n_flip = len(b2_list)
    wr_b2 = (sum(b2_list) / n_flip * 100.0) if n_flip else 0.0
    wr_t4 = (sum(t4_list) / n_flip * 100.0) if n_flip else 0.0
    n_h3 = len(hold3_b2)
    wr_h3_t4 = (sum(hold3_t4) / n_h3 * 100.0) if n_h3 else 0.0
    return n_flip, wr_b2, wr_t4, n_h3, wr_h3_t4


def build_h1_bos_flags(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Causal H1 BOS direction (+1 bull, -1 bear, 0 none) and bos_id per bar."""
    t_sec = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)

    h1_id = t_sec // 3600
    bos_dir = np.zeros(n, dtype=np.int8)
    bos_seq = np.zeros(n, dtype=np.int32)

    # Aggregate completed H1 bars sequentially
    h1_h, h1_l, h1_c = [], [], []
    cur_id = h1_id[0]
    cur_h, cur_l, cur_c = h[0], l[0], c[0]
    last_sw_h = np.nan
    last_sw_l = np.nan
    active_dir = 0
    active_seq = 0
    bars_since_bos = 999

    for i in range(n):
        if h1_id[i] != cur_id:
            # Close previous H1 bar
            h1_h.append(cur_h)
            h1_l.append(cur_l)
            h1_c.append(cur_c)
            m = len(h1_h)
            if m >= 3:
                # Fractal confirmed at m-2 (closed bar!)
                if h1_h[-2] > h1_h[-3] and h1_h[-2] > h1_h[-1]:
                    last_sw_h = h1_h[-2]
                if h1_l[-2] < h1_l[-3] and h1_l[-2] < h1_l[-1]:
                    last_sw_l = h1_l[-2]
            # Check BOS on just-closed H1 bar
            if not np.isnan(last_sw_h) and cur_c > last_sw_h:
                active_dir = 1
                active_seq += 1
                bars_since_bos = 0
                last_sw_h = np.nan  # consume
            elif not np.isnan(last_sw_l) and cur_c < last_sw_l:
                active_dir = -1
                active_seq += 1
                bars_since_bos = 0
                last_sw_l = np.nan
            else:
                bars_since_bos += 1
                if bars_since_bos > 12:
                    active_dir = 0
            cur_id = h1_id[i]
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

    # Idea 2: Causal Close-Location Volume Delta + CVD
    rng = np.maximum(h - l, 1e-6)
    cl_delta = ((2.0 * c - h - l) / rng) * v
    cvd = np.cumsum(cl_delta)
    delta_abs_ma = pd.Series(np.abs(cl_delta)).rolling(20, min_periods=1).mean().to_numpy()

    # Idea 3: Causal Asian High/Low per UTC day (00:00..06:59 UTC)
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

    # Idea 5: H1 BOS causal
    h1_bos_dir, h1_bos_seq = build_h1_bos_flags(df)
    seen_bos_seq = set()

    # Track records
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

        # Idea 2: Delta Divergence & Absorption
        d_div = 0
        if ti >= 24:
            if is_dem:
                p_idx = (ti - 24) + int(np.argmin(l[ti - 24 : ti - 3]))
                if l[ti] <= l[p_idx] + 0.15 * a and cvd[ti] > cvd[p_idx]:
                    d_div = 1
            else:
                p_idx = (ti - 24) + int(np.argmax(h[ti - 24 : ti - 3]))
                if h[ti] >= h[p_idx] - 0.15 * a and cvd[ti] < cvd[p_idx]:
                    d_div = 1
        r["delta_div"] = d_div

        d_abs = 0
        if not broke_init and abs(cl_delta[ti]) >= 1.5 * max(delta_abs_ma[ti], 1.0):
            # Heavy opposing delta absorbed without breaking zone
            if (is_dem and cl_delta[ti] < 0) or ((not is_dem) and cl_delta[ti] > 0):
                d_abs = 1
        r["delta_absorb"] = d_abs

        # Idea 3: Session Sweep (London 7..11 or NY 12..16 UTC sweeping Asian Low/High & reclaiming)
        s_sweep = 0
        if not broke_init and 7 <= utc_hr[ti] <= 16 and not np.isnan(asia_lo[ti]):
            if is_dem and l[ti] < asia_lo[ti] and c[ti] >= asia_lo[ti]:
                s_sweep = 1
            elif (not is_dem) and h[ti] > asia_hi[ti] and c[ti] <= asia_hi[ti]:
                s_sweep = 1
        r["session_sweep"] = s_sweep

        # Idea 4: Compression vs V-Shape Approach (8 bars before touch)
        comp, vshape = 0, 0
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(c[ti - 1] - c[ti - 8]) / a
            if avg_rng <= 0.75 and net_disp < 1.5:
                comp = 1
            if net_disp >= 2.2 or avg_rng >= 1.3:
                vshape = 1
        r["approach_comp"] = comp
        r["approach_vshape"] = vshape

        # Idea 5: First Pullback after H1 BOS
        bdir = int(h1_bos_dir[ti])
        bseq = int(h1_bos_seq[ti])
        aligned = (is_dem and bdir == 1) or ((not is_dem) and bdir == -1)
        r["h1_bos_aligned"] = 1 if aligned else 0
        first_pb = 0
        if aligned and bseq not in seen_bos_seq:
            first_pb = 1
            seen_bos_seq.add(bseq)
        r["h1_first_pb"] = first_pb

        # Idea 6 helper: Holds mid 3 bars (trend confirmation)
        mid = 0.5 * (zlo + zhi)
        r["holds_mid3"] = 1 if (not broke_init and ti + 3 < n and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))) else 0

        # Simulate Strategy A (Full +2ATR vs -1ATR/zone-inv) & Strategy B (50% at +2ATR, 50% BE+Trail to +4ATR)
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
            pnl_a_done = False
            pnl_b_done = False
            val_a = -sl_dist
            val_b = -sl_dist
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                adv_close = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                adv_sl = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)

                if not hit_2:
                    if adv_sl or adv_close:
                        val_a = -sl_dist
                        val_b = -sl_dist
                        pnl_a_done = pnl_b_done = True
                        break
                    if fav >= 2.0:
                        hit_2 = True
                        val_a = 2.0
                        pnl_a_done = True
                        if fav >= 4.0:
                            val_b = 0.5 * 2.0 + 0.5 * 4.0  # +3.0 ATR
                            pnl_b_done = True
                            break
                else:
                    # 50% already banked at +2.0; remaining 50% at BE (ref) targeting +4.0
                    hit_be = (l[k] <= ref) if is_dem else (h[k] >= ref)
                    if fav >= 4.0:
                        val_b = 0.5 * 2.0 + 0.5 * 4.0  # +3.0 ATR
                        pnl_b_done = True
                        break
                    if hit_be:
                        val_b = 0.5 * 2.0 + 0.5 * 0.0  # +1.0 ATR
                        pnl_b_done = True
                        break
            if not pnl_a_done:
                end_px = c[min(n - 1, ti + ext_h)]
                val_a = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
            if not pnl_b_done:
                end_px = c[min(n - 1, ti + ext_h)]
                rem_val = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
                val_b = (0.5 * 2.0 + 0.5 * max(0.0, rem_val)) if hit_2 else rem_val
            pnl_full += val_a
            pnl_split += val_b

        r["pnl_full"] = pnl_full
        r["pnl_split"] = pnl_split

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0

    print(f"\n=== {tf_name} OOS (n={len(oos)}) | Baseline bounce_2_atr={base_b2:.1f}% | Trend >=4xATR={base_t4:.1f}% ===")
    print(f"{'Idea / Signal':<26} | {'n':>5} | {'bounce_2ATR':>11} | {'Lift':>7} | {'Trend>=4ATR':>11} | {'Lift':>7}")
    print("-" * 82)
    for label, key in [
        ("2a. Delta Divergence(CVD)", "delta_div"),
        ("2b. Delta Absorption", "delta_absorb"),
        ("3.  Session Sweep (LDN/NY)", "session_sweep"),
        ("4a. Approach Compression", "approach_comp"),
        ("4b. Approach V-Shape", "approach_vshape"),
        ("5a. H1 BOS Aligned", "h1_bos_aligned"),
        ("5b. H1 BOS First Pullback", "h1_first_pb"),
    ]:
        cnt, wb2, lb2 = eval_stats(oos, key, "b2")
        _, wt4, lt4 = eval_stats(oos, key, "t4")
        print(f"{label:<26} | {cnt:>5} | {wb2:>10.1f}% | {lb2:>+6.1f} | {wt4:>10.1f}% | {lt4:>+6.1f}")

    # Idea 1: Flip Zones
    nf, fb2, ft4, nh3, fh3t4 = test_flip_zones(df, atr, recs, horizon)
    print(f"{'1.  Flip Zone (Retest)':<26} | {nf:>5} | {fb2:>10.1f}% | {fb2-base_b2:>+6.1f} | {ft4:>10.1f}% | {ft4-base_t4:>+6.1f}")
    print(f"    -> Flip + HoldMid3     | {nh3:>5} | {'-':>11} | {'-':>7} | {fh3t4:>10.1f}% | {fh3t4-base_t4:>+6.1f}")

    # Idea 6: Exit Comparison (All OOS vs Trend-Holders)
    for grp_name, sub in [("All OOS", oos), ("Holds Mid 3 bars", [r for r in oos if r["holds_mid3"] == 1])]:
        ea = float(np.mean([r["pnl_full"] for r in sub]))
        eb = float(np.mean([r["pnl_split"] for r in sub]))
        print(f"  [6. Exit @ {grp_name:<16}] (n={len(sub)}): Full +2ATR = {ea:+.3f} ATR/trade | Split 50%+Trail = {eb:+.3f} ATR/trade (diff {eb-ea:+.3f})")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
