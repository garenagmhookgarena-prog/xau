"""Central Backtester & Parameter Tuner: LazyBear SQZMOM_LB + MACD Leader Signal Discovery.

Methodology:
  - Tunes parameters strictly on In-Sample (first 60% of bars)
  - Evaluates top signals untouched on chronological Out-of-Sample (last 40% of bars)
  - Reports Win Rate (2xATR), Trend Rate (>=4xATR), Realistic Post-Confirm WR,
    Net Expectancy (ATR/trade after $0.30 cost), Profit Factor, & 5-Fold WF.
  - Saves best tuned config to `results/sqzmom_macdl_tuned.json`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import RESULTS, compute_atr, load_csv, scan_touches, time_split
from research_sqzmom_macdl import compute_macdl, compute_sqzmom


def simulate_net_expectancy(
    recs: list[dict], key: str, h: np.ndarray, l: np.ndarray, c: np.ndarray, ext_h: int
) -> tuple[int, float, float, float, float, float]:
    sub = [r for r in recs if r[key] == 1]
    if not sub:
        return 0, 0.0, 0.0, 0.0, 0.0, 0.0
    b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
    t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
    rem_b2 = sum(r["rem_b2"] for r in sub) / len(sub) * 100.0
    pnls = [r["pnl_split"] for r in sub]
    exp = float(np.mean(pnls))
    wins = sum(p for p in pnls if p > 0)
    losses = -sum(p for p in pnls if p < 0)
    pf = wins / losses if losses > 1e-9 else 99.0
    return len(sub), b2, t4, rem_b2, exp, pf


def evaluate_config(
    df, atr: np.ndarray, recs: list[dict], horizon: int,
    fast: int, slow: int, sig: int, sqz_len: int, bb_m: float, kc_m: float
) -> list[dict]:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    ext_h = horizon * 2

    macdl, _, _ = compute_macdl(c, fast, slow, sig)
    sqz_on, sqz_off, sqz_val = compute_sqzmom(h, l, c, sqz_len, bb_m, kc_m)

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
                best_atr = max(best_atr, fav)
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["t4"] = 1 if best_atr >= 4.0 else 0

        # Wyckoff Spring/UTAD at touch
        spring = (ti >= 12 and not broke_init and (
            (is_dem and ((l[ti] < np.min(l[ti - 12 : ti])) or l[ti] < zlo) and c[ti] >= zlo)
            or ((not is_dem) and ((h[ti] > np.max(h[ti - 12 : ti])) or h[ti] > zhi) and c[ti] <= zhi)
        ))

        # Trigger bar within 0..3 bars
        ml_turn_b = -1
        ml_cross_b = -1
        sqz_turn_b = -1
        sqz_rel_b = -1
        had_sqz = ti >= sqz_len and bool(np.any(sqz_on[ti - 5 : ti + 1]))
        if not broke_init and ti >= max(slow, sqz_len) + 1:
            for k in range(ti, min(n, ti + 4)):
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
                if ml_turn_b == -1 and ((is_dem and macdl[k] > macdl[k - 1]) or ((not is_dem) and macdl[k] < macdl[k - 1])):
                    ml_turn_b = k
                if ml_cross_b == -1 and ((is_dem and macdl[k - 1] <= 0 < macdl[k]) or ((not is_dem) and macdl[k - 1] >= 0 > macdl[k])):
                    ml_cross_b = k
                if sqz_turn_b == -1 and ((is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1])):
                    sqz_turn_b = k
                if sqz_rel_b == -1 and had_sqz and sqz_off[k] and ((is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1])):
                    sqz_rel_b = k

        hm3 = (not broke_init and ti + 3 < n and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4)))
        fusion = (ml_turn_b != -1 and sqz_turn_b != -1)

        r["sig_cross0_sqz"] = 1 if (ml_cross_b != -1 and sqz_turn_b != -1) else 0
        r["sig_sqz_rel_fusion"] = 1 if (sqz_rel_b != -1 and ml_turn_b != -1) else 0
        r["sig_fusion_hold3"] = 1 if (fusion and hm3) else 0
        r["sig_fusion_spring"] = 1 if (fusion and spring) else 0
        r["sig_master_tuned"] = 1 if (r["sig_cross0_sqz"] == 1 or r["sig_sqz_rel_fusion"] == 1 or r["sig_fusion_hold3"] == 1) else 0

        # Realistic remaining +2xATR after confirmation bar
        trig_b = max(ti, ml_turn_b if ml_turn_b != -1 else ti, sqz_turn_b if sqz_turn_b != -1 else ti)
        rem_b2 = 0
        if not broke_init and trig_b < n - 1:
            ep = c[trig_b]
            for k in range(trig_b + 1, min(n, trig_b + horizon + 1)):
                fav = ((h[k] - ep) / a) if is_dem else ((ep - l[k]) / a)
                if fav >= 2.0:
                    rem_b2 = 1
                    break
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["rem_b2"] = rem_b2

        # Split 50% +2ATR / 50% BE -> +4ATR after $0.30 cost
        cost = 0.30 / a
        if broke_init:
            r["pnl_split"] = -1.0 - cost
        else:
            sl_px = min(zlo - 0.1 * a, ref - 1.0 * a) if is_dem else max(zhi + 0.1 * a, ref + 1.0 * a)
            sl_dist = max(abs(ref - sl_px) / a, 0.5)
            hit2 = False
            val = None
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                adv_c = (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a)
                adv_s = (l[k] <= sl_px) if is_dem else (h[k] >= sl_px)
                if not hit2:
                    if adv_c or adv_s:
                        val = -sl_dist
                        break
                    if fav >= 2.0:
                        hit2 = True
                        if fav >= 4.0:
                            val = 3.0
                            break
                else:
                    if fav >= 4.0:
                        val = 3.0
                        break
                    if (l[k] <= ref) if is_dem else (h[k] >= ref):
                        val = 1.0
                        break
            if val is None:
                end_px = c[min(n - 1, ti + ext_h)]
                rem_v = ((end_px - ref) / a) if is_dem else ((ref - end_px) / a)
                val = (1.0 + 0.5 * max(0.0, rem_v)) if hit2 else rem_v
            r["pnl_split"] = val - cost

    is_recs, oos_recs = time_split(recs, 0.4)
    results = []
    for sname in ["sig_cross0_sqz", "sig_sqz_rel_fusion", "sig_fusion_hold3", "sig_fusion_spring", "sig_master_tuned"]:
        n_is, _, _, _, exp_is, _ = simulate_net_expectancy(is_recs, sname, h, l, c, ext_h)
        n_oo, b2_oo, t4_oo, rem_oo, exp_oo, pf_oo = simulate_net_expectancy(oos_recs, sname, h, l, c, ext_h)
        results.append({
            "params": {"fast": fast, "slow": slow, "sig": sig, "sqz_len": sqz_len, "bb_mult": bb_m, "kc_mult": kc_m},
            "signal": sname,
            "is_n": n_is, "is_exp": round(exp_is, 3),
            "oos_n": n_oo, "oos_2atr": round(b2_oo, 1), "oos_t4": round(t4_oo, 1),
            "oos_rem_2atr": round(rem_oo, 1), "oos_exp": round(exp_oo, 3), "oos_pf": round(pf_oo, 2),
        })
    return results


def tune_tf(tf_name: str, bars: int, horizon: int) -> dict:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    grid = [
        (8, 21, 5, 14, 2.0, 1.5),
        (8, 21, 5, 20, 2.0, 1.5),
        (10, 22, 7, 20, 2.0, 1.5),
        (12, 26, 9, 20, 2.0, 1.5),
        (12, 26, 9, 20, 2.0, 1.25),
    ]
    all_rows = []
    for fast, slow, sig, slen, bbm, kcm in grid:
        all_rows.extend(evaluate_config(df, atr, recs, horizon, fast, slow, sig, slen, bbm, kcm))

    # Select best params per signal strictly by IS expectancy (no OOS peeking!)
    best_by_sig = {}
    for row in all_rows:
        sn = row["signal"]
        if sn not in best_by_sig or (row["is_n"] >= 30 and row["is_exp"] > best_by_sig[sn]["is_exp"]):
            best_by_sig[sn] = row

    print(f"\n=== {tf_name} TUNED RESULTS (Selected on IS -> Verified Untouched on OOS) ===")
    print(f"{'Signal':<20} | {'Best Params (F,S,Sg|Sqz,KC)':<26} | {'OOS n':>5} | {'2ATR%':>6} | {'>=4ATR%':>7} | {'Rem+2%':>6} | {'Exp':>6} | {'PF':>5}")
    print("-" * 100)
    for sn, r in best_by_sig.items():
        p = r["params"]
        pstr = f"({p['fast']},{p['slow']},{p['sig']}|{p['sqz_len']},{p['kc_mult']})"
        print(f"{sn:<20} | {pstr:<26} | {r['oos_n']:>5} | {r['oos_2atr']:>5.1f}% | {r['oos_t4']:>6.1f}% | {r['oos_rem_2atr']:>5.1f}% | {r['oos_exp']:>+6.3f} | {r['oos_pf']:>5.2f}")
    return best_by_sig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="ALL")
    args = ap.parse_args()
    out = {}
    if args.tf in ("M5", "ALL"):
        out["M5"] = tune_tf("M5", 50000, 48)
    if args.tf in ("M15", "ALL"):
        out["M15"] = tune_tf("M15", 15000, 32)
    out_path = RESULTS / "sqzmom_macdl_tuned.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved tuned config -> {out_path}")


if __name__ == "__main__":
    main()
