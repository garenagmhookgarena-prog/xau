"""Research: User's Hypothesis — RSI Momentum Divergence near Zone + Momentum Flip Back (Wyckoff Spring/UTAD + SOS/SOW)."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def compute_rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(close)
    rsi = np.full(n, 50.0, dtype=np.float64)
    if n <= period:
        return rsi
    diff = np.diff(close, prepend=close[0])
    gain = np.where(diff > 0, diff, 0.0)
    loss = np.where(diff < 0, -diff, 0.0)

    avg_g = np.mean(gain[1 : period + 1])
    avg_l = np.mean(loss[1 : period + 1])
    for i in range(period + 1, n):
        avg_g = (avg_g * (period - 1) + gain[i]) / period
        avg_l = (avg_l * (period - 1) + loss[i]) / period
        if avg_l == 0.0:
            rsi[i] = 100.0 if avg_g > 0 else 50.0
        else:
            rs = avg_g / avg_l
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def eval_stats(recs: list[dict], key: str, target: str) -> tuple[int, float, float]:
    sub = [r for r in recs if r[key] == 1]
    base = sum(r[target] for r in recs) / len(recs) * 100.0
    if not sub:
        return 0, 0.0, 0.0
    win = sum(r[target] for r in sub) / len(sub) * 100.0
    return len(sub), win, win - base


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
    rsi = compute_rsi(c, 14)

    # 20-bar rolling average volume (causal)
    vol_ma = np.ones(len(df), dtype=np.float64)
    if len(df) > 20:
        csum = np.cumsum(v)
        vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    n = len(df)
    ext_h = horizon * 2

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        # Target 1: bounce_2_atr from touch
        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0

        # Target 2: trend >= 4xATR from touch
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

        # 1) RSI Divergence near/at zone (lookback ti-30..ti-4 vs ti-2..ti, causal <= ti)
        rsi_div = 0
        if ti >= 30:
            if is_dem:
                cur_idx = ti - 2 + int(np.argmin(l[ti - 2 : ti + 1]))
                prev_win_l = l[ti - 30 : ti - 3]
                prev_idx = (ti - 30) + int(np.argmin(prev_win_l))
                # Price lower/equal low (within 0.15 ATR), RSI strictly higher by >= 2.0, oversold region <= 45
                if l[cur_idx] <= l[prev_idx] + 0.15 * a and rsi[cur_idx] >= rsi[prev_idx] + 2.0 and rsi[prev_idx] <= 45.0:
                    rsi_div = 1
            else:
                cur_idx = ti - 2 + int(np.argmax(h[ti - 2 : ti + 1]))
                prev_win_h = h[ti - 30 : ti - 3]
                prev_idx = (ti - 30) + int(np.argmax(prev_win_h))
                if h[cur_idx] >= h[prev_idx] - 0.15 * a and rsi[cur_idx] <= rsi[prev_idx] - 2.0 and rsi[prev_idx] >= 55.0:
                    rsi_div = 1
        r["rsi_div"] = rsi_div

        # 2) Wyckoff Spring / UTAD (sweeps prior 12-bar extreme or zone distal edge, then closes back inside/beyond zone)
        spring = 0
        if ti >= 12 and not broke_init:
            if is_dem:
                swept = (l[ti] < np.min(l[ti - 12 : ti])) or (l[ti] < zlo)
                reclaimed = c[ti] >= zlo
                if swept and reclaimed:
                    spring = 1
            else:
                swept = (h[ti] > np.max(h[ti - 12 : ti])) or (h[ti] > zhi)
                reclaimed = c[ti] <= zhi
                if swept and reclaimed:
                    spring = 1
        r["wyckoff_spring"] = spring

        # 3) Wyckoff Stopping Volume / Effort-vs-Result at touch (high vol >= 1.5x MA + closes without breaking)
        evr = 1 if (not broke_init and v[ti] >= 1.5 * max(vol_ma[ti], 1.0)) else 0
        r["wyckoff_evr"] = evr

        # 4) RSI Momentum Flip within 3 bars post-touch (RSI jumps >= +5 in direction OR crosses 50 in direction)
        flip_bar = -1
        if not broke_init:
            for k in range(ti + 1, min(n, ti + 4)):
                inv_k = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv_k:
                    break
                if is_dem:
                    cond = (rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])
                else:
                    cond = (rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])
                if cond:
                    flip_bar = k
                    break
        r["rsi_flip3"] = 1 if flip_bar != -1 else 0

        # Realistic remaining +2xATR AFTER flip_bar close (zero lookahead!)
        rem_b2 = 0
        if flip_bar != -1:
            entry_px = c[flip_bar]
            for k in range(flip_bar + 1, min(n, flip_bar + horizon + 1)):
                fav = ((h[k] - entry_px) / a) if is_dem else ((entry_px - l[k]) / a)
                if fav >= 2.0:
                    rem_b2 = 1
                    break
                inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv:
                    break
        r["rem_b2_after_flip"] = rem_b2

        # 5) Combined setups
        r["div_then_flip"] = 1 if (rsi_div == 1 and r["rsi_flip3"] == 1) else 0
        r["spring_div"] = 1 if (spring == 1 and rsi_div == 1) else 0
        r["wyckoff_sos"] = 1 if ((rsi_div == 1 or spring == 1) and r["rsi_flip3"] == 1) else 0
        r["all3_and"] = 1 if (rsi_div == 1 and spring == 1 and r["rsi_flip3"] == 1) else 0

        # --- NEW MISSING WYCKOFF CONCEPTS ---
        # 6) Wyckoff Absorption (Effort vs Result: High Vol >= 1.5x MA, narrow body <= 0.45 ATR, holds zone)
        body0 = abs(c[ti] - o[ti])
        r["wk_absorption"] = 1 if (not broke_init and v[ti] >= 1.5 * max(vol_ma[ti], 1.0) and body0 <= 0.45 * a) else 0

        # 7) No Supply / No Demand (bars ti..ti+3: narrow bar <= 0.7 ATR, low vol <= 0.75x MA, holds zone)
        no_sup = 0
        if not broke_init:
            for k in range(ti, min(n, ti + 4)):
                inv_k = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv_k:
                    break
                if (h[k] - l[k]) <= 0.7 * a and abs(c[k] - o[k]) <= 0.35 * a and v[k] <= 0.75 * max(vol_ma[k], 1.0):
                    no_sup = 1
                    break
        r["wk_no_sup_dem"] = no_sup
        r["wk_spr_nosup"] = 1 if (spring == 1 and no_sup == 1) else 0

        # 8) Secondary Test (ST): prior test in [ti-24..ti-4] near zone, ti holds >= prev low (or <= prev high) with lower vol or higher/lower RSI
        wk_st = 0
        if ti >= 24 and not broke_init:
            if is_dem:
                prev_idx = (ti - 24) + int(np.argmin(l[ti - 24 : ti - 3]))
                if abs(l[prev_idx] - l[ti]) <= 0.6 * a and l[ti] >= l[prev_idx] - 0.15 * a:
                    if v[ti] <= 0.85 * max(v[prev_idx], 1.0) or rsi[ti] > rsi[prev_idx]:
                        wk_st = 1
            else:
                prev_idx = (ti - 24) + int(np.argmax(h[ti - 24 : ti - 3]))
                if abs(h[prev_idx] - h[ti]) <= 0.6 * a and h[ti] <= h[prev_idx] + 0.15 * a:
                    if v[ti] <= 0.85 * max(v[prev_idx], 1.0) or rsi[ti] < rsi[prev_idx]:
                        wk_st = 1
        r["wk_sec_test"] = wk_st

        # 9) Cause Range (Phase A-B consolidation <= 3.5 ATR in [ti-30..ti-5] with prior Climax Vol >= 1.8x MA)
        wk_cause = 0
        if ti >= 30 and not broke_init:
            rng_w = (np.max(h[ti - 30 : ti - 4]) - np.min(l[ti - 30 : ti - 4])) / a
            max_v_ratio = np.max(v[ti - 30 : ti - 4] / np.maximum(vol_ma[ti - 30 : ti - 4], 1.0))
            if rng_w <= 3.5 and max_v_ratio >= 1.8:
                wk_cause = 1
        r["wk_cause_rng"] = wk_cause
        r["wk_cause_spr_flip"] = 1 if (wk_cause == 1 and spring == 1 and r["rsi_flip3"] == 1) else 0

        # 10) LPS / LPSY (Pullback after SOS >= 0.8 ATR closing outside zone, low-vol pullback holding zone)
        lps_bar = -1
        if not broke_init:
            sos_bar = -1
            for s in range(ti, min(n, ti + 5)):
                inv_s = (c[s] < zlo - 0.1 * a) if is_dem else (c[s] > zhi + 0.1 * a)
                if inv_s:
                    break
                body_dir = (c[s] - o[s]) if is_dem else (o[s] - c[s])
                out_z = (c[s] > zhi) if is_dem else (c[s] < zlo)
                if body_dir >= 0.8 * a and out_z:
                    sos_bar = s
                    break
            if sos_bar != -1:
                for p in range(sos_bar + 1, min(n, sos_bar + 6)):
                    inv_p = (c[p] < zlo - 0.1 * a) if is_dem else (c[p] > zhi + 0.1 * a)
                    if inv_p:
                        break
                    pulled = (l[p] <= c[sos_bar] - 0.2 * a) if is_dem else (h[p] >= c[sos_bar] + 0.2 * a)
                    held = (c[p] >= 0.5 * (zlo + zhi)) if is_dem else (c[p] <= 0.5 * (zlo + zhi))
                    if pulled and held and v[p] < v[sos_bar]:
                        lps_bar = p
                        break
        r["wk_lps"] = 1 if lps_bar != -1 else 0
        rem_b2_lps = 0
        if lps_bar != -1:
            entry_lps = c[lps_bar]
            for k in range(lps_bar + 1, min(n, lps_bar + horizon + 1)):
                fav = ((h[k] - entry_lps) / a) if is_dem else ((entry_lps - l[k]) / a)
                if fav >= 2.0:
                    rem_b2_lps = 1
                    break
                inv = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                if inv:
                    break
        r["rem_b2_after_lps"] = rem_b2_lps

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0

    print(f"\n=== {tf_name} OOS (n={len(oos)}) | Baseline bounce_2_atr={base_b2:.1f}% | Trend >=4xATR={base_t4:.1f}% ===")
    print(f"{'Concept / Signal':<24} | {'n':>5} | {'bounce_2ATR':>11} | {'Lift':>7} | {'Trend>=4ATR':>11} | {'Lift':>7}")
    print("-" * 80)
    signals = [
        ("RSI Divergence (touch)", "rsi_div"),
        ("Wyckoff Spring/UTAD", "wyckoff_spring"),
        ("Wyckoff High-Vol EvR", "wyckoff_evr"),
        ("RSI Flip <=3 bars", "rsi_flip3"),
        ("Wyckoff(Div|Spr)+Flip", "wyckoff_sos"),
        ("ALL 3 (Div+Spr+Flip)", "all3_and"),
        ("--- MISSING WYCKOFF ---", None),
        ("Wk Absorption (EvR)", "wk_absorption"),
        ("Wk NoSupply/NoDemand", "wk_no_sup_dem"),
        ("Wk Spring + NoSupply", "wk_spr_nosup"),
        ("Wk Secondary Test (ST)", "wk_sec_test"),
        ("Wk Cause Range+Climax", "wk_cause_rng"),
        ("Wk Cause+Spring+Flip", "wk_cause_spr_flip"),
        ("Wk LPS (Pullback SOS)", "wk_lps"),
    ]
    for label, key in signals:
        if key is None:
            print("-" * 80)
            continue
        cnt, wb2, lb2 = eval_stats(oos, key, "b2")
        _, wt4, lt4 = eval_stats(oos, key, "t4")
        print(f"{label:<24} | {cnt:>5} | {wb2:>10.1f}% | {lb2:>+6.1f} | {wt4:>10.1f}% | {lt4:>+6.1f}")

    for label, key, rem_key in [
        ("Wyckoff(Div|Spr)+Flip", "wyckoff_sos", "rem_b2_after_flip"),
        ("Wk LPS (Pullback SOS)", "wk_lps", "rem_b2_after_lps"),
    ]:
        sub = [r for r in oos if r[key] == 1]
        if sub:
            rem_wr = sum(r[rem_key] for r in sub) / len(sub) * 100.0
            print(f"  -> Realistic entry AFTER [{label}] (n={len(sub)}): +2xATR remaining = {rem_wr:.1f}%")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
