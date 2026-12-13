#!/usr/bin/env python3
"""Iteration 5: causal zero-delay MSS score, single TP, MFE ratchet and late rescue.

Uses the existing gap-safe 1-second tick grid and causal MSS detector.  The
Iteration 4 implementation was not present in this checkout, so this file
rebuilds the requested comparison from the available Iteration 3 pipeline.
"""
from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import xauusd_m5_mss_1s_research as base


FEATURES = ["c_rv", "j_bpv", "vr_10", "iqf", "abs_ratio", "entropy"]
QS = [0.40, 0.45, 0.50, 0.55, 0.60]
TPS = [0.62, 0.68, 0.72, 0.80]


def score_spec(is_df: pd.DataFrame, grid: dict, med_sp: float, cfg) -> tuple[pd.DataFrame, list]:
    """Fit an IS-only feature rank score using single-TP net trade outcomes."""
    labels = np.empty(len(is_df), dtype=np.float64)
    for i in range(len(is_df)):
        one = np.zeros(len(is_df), dtype=bool)
        one[i] = True
        tr = simulate(is_df, one, grid, med_sp, cfg, tp=0.72, ratchet=False,
                      rescue=False, microdip=False, split="IS", allow_overlap=True)
        labels[i] = tr[0]["net"] if tr else 0.0
    rows, spec = [], []
    total = 0.0
    for col in FEATURES:
        vals = is_df[col].to_numpy(dtype=float)
        ic = spearmanr(vals, labels).statistic
        ic = 0.0 if not np.isfinite(ic) else float(ic)
        rows.append({"Feature": col, "IS_Spearman": ic, "Abs_IC": abs(ic),
                     "Direction": "higher" if ic >= 0 else "lower"})
        total += abs(ic)
    ranked = sorted(rows, key=lambda x: x["Abs_IC"], reverse=True)
    selected = ranked[:4]
    selected_total = sum(x["Abs_IC"] for x in selected)
    for r in selected:
        spec.append((r["Feature"], 1.0 if r["IS_Spearman"] >= 0 else -1.0,
                     r["Abs_IC"] / selected_total if selected_total else 1.0 / len(selected)))
    # Fit empirical IS CDFs only; OOS rows never affect score direction or scale.
    for r in rows:
        r["Weight"] = next((w for c, _, w in spec if c == r["Feature"]), 0.0)
        r["Selected"] = "TOP-4" if r["Feature"] in [x[0] for x in spec[:4]] else ""
    return pd.DataFrame(rows).sort_values("Abs_IC", ascending=False), spec


def rank_score(df: pd.DataFrame, is_df: pd.DataFrame, spec: list) -> np.ndarray:
    out = np.zeros(len(df), dtype=float)
    for col, sign, weight in spec:
        ref = np.sort(is_df[col].to_numpy(dtype=float) * sign)
        out += weight * (np.searchsorted(ref, df[col].to_numpy(dtype=float) * sign,
                                         side="right") / max(1, len(ref)))
    return out


def simulate(candidates: pd.DataFrame, mask: np.ndarray, grid: dict, med_sp: float, cfg,
             tp: float, ratchet: bool, rescue: bool, microdip: bool,
             split: str, allow_overlap: bool = False) -> list[dict]:
    """Conservative 1-second quote replay. Stops are evaluated before new MFE arms."""
    rows = candidates.loc[mask].reset_index(drop=True)
    out, last_exit = [], -1
    bid, ask, spread = grid["bid"], grid["ask"], grid["spread"]
    hi, lo = grid["high_mid"], grid["low_mid"]
    seg_end, secs = grid["seg_end"], grid["sec"]
    min_r = cfg.min_r_spread_mult * med_sp
    for row in rows.itertuples(index=False):
        entry = int(row.smart_entry_idx if microdip else row.bar_end_idx)
        if entry < 0 or (not allow_overlap and entry <= last_exit):
            continue
        end = int(seg_end[entry])
        if entry + 2 >= end:
            continue
        d = int(row.direction)
        buffer = 1.5 * float(row.vol_1s) + 0.5 * float(row.med_spread)
        if d == 1:
            ep = float(ask[entry]) + cfg.latency_sec * max(0.0, float(grid["d_ask_1s"][entry]))
            rp = max(min_r, ep - (min(float(row.struct_extreme), float(row.b_level)) - buffer))
        else:
            ep = float(bid[entry]) - cfg.latency_sec * max(0.0, -float(grid["d_bid_1s"][entry]))
            rp = max(min_r, (max(float(row.struct_extreme), float(row.b_level)) + buffer) - ep)
        comm = cfg.commission_per_dollar / rp
        stop = ep - d * rp
        target = ep + d * tp * rp
        horizon = min(end, entry + 1 + 900)
        exit_idx, gross, slip, state = horizon - 1, 0.0, 0.0, "TIME_EXIT"
        mfe, ratchet_state, rescued = 0.0, False, False
        for t in range(entry + 1, horizon):
            half = 0.5 * float(spread[t])
            bid_hi, bid_lo = float(hi[t]) - half, float(lo[t]) - half
            ask_hi, ask_lo = float(hi[t]) + half, float(lo[t]) + half
            stop_hit = (bid_lo <= stop) if d == 1 else (ask_hi >= stop)
            tp_hit = (bid_hi >= target) if d == 1 else (ask_lo <= target)
            # Same-second ambiguity is resolved against the trade (SL first).
            if stop_hit:
                gross = d * (stop - ep) / rp
                slip = cfg.sl_slippage_r
                if ratchet_state:
                    state = "RATCHET_LOCK_WIN" if gross - comm - slip > 0 else "RATCHET_LOCK_NONWIN"
                else:
                    state = "FULL_SL"
                exit_idx = t
                break
            if tp_hit:
                gross, state, exit_idx = tp, "FULL_TP", t
                break

            # Ratchets arm from executable-side MFE and are live from next second.
            favorable = (bid_hi - ep) if d == 1 else (ep - ask_lo)
            mfe = max(mfe, favorable / rp)
            if ratchet:
                floor = 0.28 if mfe >= 0.58 else (0.12 if mfe >= 0.45 else -1.0)
                if floor > -1.0:
                    ratchet_stop = ep + d * floor * rp
                    stop = max(stop, ratchet_stop) if d == 1 else min(stop, ratchet_stop)
                    ratchet_state = True

            if rescue and (int(secs[t]) - int(secs[entry]) >= 660):
                quote = float(bid[t] if d == 1 else ask[t])
                unreal = d * (quote - ep) / rp - comm
                prior = t - 60
                if prior >= entry and grid["seg_id"][prior] == grid["seg_id"][t]:
                    stagnation = d * (float(grid["mid"][t]) - float(grid["mid"][prior])) <= 0.0
                    if unreal > 0.05 and stagnation:
                        gross = d * (quote - ep) / rp
                        state, exit_idx, rescued = "LATE_RESCUE_WIN", t, True
                        break
        if state == "TIME_EXIT":
            quote = float(bid[exit_idx] if d == 1 else ask[exit_idx])
            gross = d * (quote - ep) / rp
            state = "TIME_EXIT_WIN" if gross - comm - slip > 0 else "TIME_EXIT_LOSS"
        net = gross - comm - slip
        out.append({"net": net, "gross": gross, "comm": comm, "slip": slip,
                    "state": state, "mfe": mfe, "exit_idx": exit_idx, "entry_idx": entry,
                    "rescue": rescued})
        if not allow_overlap:
            last_exit = exit_idx
    return out


def metrics(name: str, split: str, trades: list[dict], nbase: int, seed: int = 42) -> dict:
    n = len(trades)
    vals = np.array([x["net"] for x in trades], dtype=float)
    wins, losses = vals[vals > 0], vals[vals <= 0]
    exp = float(vals.mean()) if n else 0.0
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) and losses.sum() else (math.inf if len(wins) else 0.0)
    eq = np.cumsum(vals)
    dd = float(np.max(np.maximum.accumulate(np.r_[0.0, eq])[1:] - eq)) if n else 0.0
    pval, mcdd = 1.0, dd
    if n >= 5:
        rng = np.random.default_rng(seed + (101 if split == "OOS" else 0) + len(name))
        b = 5000
        ix = rng.integers(0, n, size=(b, n))
        pval = float(np.mean((vals[ix] - exp).mean(axis=1) >= exp))
        sim = rng.choice(vals, size=(b, n), replace=True).cumsum(axis=1)
        peaks = np.maximum.accumulate(np.c_[np.zeros(b), sim], axis=1)[:, 1:]
        mcdd = float(np.quantile((peaks - sim).max(axis=1), 0.95))
    avgw = float(wins.mean()) if len(wins) else 0.0
    avgl = float(losses.mean()) if len(losses) else 0.0
    return {"Model": name, "Split": split, "N": n,
            "Ret%": 100 * n / nbase if nbase else 0.0,
            "WR%": 100 * len(wins) / n if n else 0.0,
            "AvgW": avgw, "AvgL": avgl,
            "L/W": abs(avgl) / avgw if avgw > 0 else math.inf,
            "NetExp": exp, "NetPF": pf, "MaxDD": dd, "p_val": pval, "MC95_DD": mcdd}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticks", required=True)
    ap.add_argument("--is-ratio", type=float, default=0.70)
    args = ap.parse_args()
    t0 = time.perf_counter()
    cfg = base.ResearchConfig()
    ticks = base.load_and_map_ticks(args.ticks)
    grid = base.build_gap_safe_1s_grid(ticks, cfg)
    bars = base.build_causal_m5_bars(grid, cfg)
    events = base.detect_dual_causal_m5_mss(bars, cfg)
    feat = base.extract_features_and_smart_entry(events, grid, cfg)
    split_i = int(len(feat) * args.is_ratio)
    is_df, oos_df = feat.iloc[:split_i].reset_index(drop=True), feat.iloc[split_i:].reset_index(drop=True)
    med_sp = float(np.median(is_df["med_spread"]))
    ab, spec = score_spec(is_df, grid, med_sp, cfg)
    is_score, oos_score = rank_score(is_df, is_df, spec), rank_score(oos_df, is_df, spec)
    print(f"Loaded {len(ticks):,} ticks -> {len(grid['sec']):,} 1s rows | MSS={len(feat)} (IS={len(is_df)}, OOS={len(oos_df)})")
    print("\n[Table 1: Zero-Delay Feature Ablation & Locked IS Parameters]")
    print(ab.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    # Find IS-only production calibration. M5 is the selection objective; criteria
    # are precisely the user's IS expectancy/WR/payoff constraints.
    valid_is = (is_df["smart_entry_idx"].to_numpy() >= 0)
    calib = []
    for q in QS:
        threshold = float(np.quantile(is_score, q))
        sel = (is_score >= threshold)
        for tp in TPS:
            tr = simulate(is_df, sel, grid, med_sp, cfg, tp, True, True, True, "IS")
            m = metrics("M5", "IS", tr, max(1, len(base.simulate_trades("BASE", "IS", is_df, np.ones(len(is_df), bool), grid, med_sp, cfg, "close", "sym11"))))
            m.update({"q": q, "tp": tp, "threshold": threshold})
            calib.append(m)
    eligible = [x for x in calib if x["NetExp"] > 0 and x["WR%"] > 65 and x["L/W"] <= 1.15]
    chosen = max(eligible, key=lambda x: x["NetExp"]) if eligible else max(calib, key=lambda x: (x["NetExp"], x["WR%"], -x["L/W"]))
    q_lock, tp_lock, threshold = chosen["q"], chosen["tp"], chosen["threshold"]
    print(f"Locked IS calibration: q={q_lock:.2f}, TP={tp_lock:.2f}R, ratchet steps=0.45R to +0.12R / 0.58R to +0.28R; IS gates={'PASS' if eligible else 'FAIL'}")

    models = []
    stores = {}
    for split, df, scores in [("IS", is_df, is_score), ("OOS", oos_df, oos_score)]:
        nbase_tr = simulate(df, np.ones(len(df), bool), grid, med_sp, cfg, 1.0, False, False, False, split)
        nbase = len(nbase_tr)
        ent_cut = float(np.quantile(is_df["entropy"], 0.50))
        masks = {
            "M0: Baseline M5 MSS (0s, 1:1)": np.ones(len(df), bool),
            "M1: Pure Entropy Filter (0s, 1:1)": df["entropy"].to_numpy() <= ent_cut,
            "M2: Zero-Delay Composite Score (0s, 1:1)": scores >= threshold,
            "M3: Zero-Delay Score + Single TP (no ratchet)": scores >= threshold,
            "M4: Zero-Delay Score + Single TP + MFE Ratchet": scores >= threshold,
            "M5: Score + Micro-Dip + TP + Ratchet + Late Rescue": scores >= threshold,
        }
        for name, mask in masks.items():
            index = list(masks).index(name)
            tp = 1.0 if index <= 2 else tp_lock
            ratchet = index in (4, 5)
            rescue = index == 5
            micro = index == 5
            tr = simulate(df, mask, grid, med_sp, cfg, tp, ratchet, rescue, micro, split)
            models.append(metrics(name, split, tr, nbase))
            if index >= 3:
                stores[(f"M{index}", split)] = tr

    tab2 = pd.DataFrame(models)
    print(f"\n[Table 2: Iteration 5 Final Closed-System Progression (IS vs Frozen OOS)] ({time.perf_counter()-t0:.1f}s)")
    print(tab2.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    print("\n[Table 3: Exit State Breakdown (M3 vs M4 vs M5 on IS & OOS)]")
    ex = []
    for (model, split), tr in stores.items():
        n = len(tr) or 1
        counts = pd.Series([x["state"] for x in tr]).value_counts()
        ex.append({"Model": model, "Split": split, "N": len(tr),
                   "Full_TP%": 100*counts.get("FULL_TP", 0)/n,
                   "Ratchet_Lock_Win%": 100*counts.get("RATCHET_LOCK_WIN", 0)/n,
                   "Ratchet_Lock_NonWin%": 100*counts.get("RATCHET_LOCK_NONWIN", 0)/n,
                   "Late_Rescue_Win%": 100*counts.get("LATE_RESCUE_WIN", 0)/n,
                   "TimeExit_Win%": 100*counts.get("TIME_EXIT_WIN", 0)/n,
                   "Full_SL%": 100*counts.get("FULL_SL", 0)/n,
                   "TimeExit_Loss%": 100*counts.get("TIME_EXIT_LOSS", 0)/n})
    print(pd.DataFrame(ex).to_string(index=False, float_format=lambda x: f"{x:.1f}"))

    print("\n[Table 4: True 2D Sensitivity Matrix on Frozen OOS (Score Quantile x TP*)]")
    sens = []
    nbase_oos = int(tab2[(tab2.Split == "OOS") & tab2.Model.str.startswith("M0")].iloc[0]["N"])
    for q in QS:
        qthreshold = float(np.quantile(is_score, q))
        mask = oos_score >= qthreshold
        for tp in TPS:
            tr = simulate(oos_df, mask, grid, med_sp, cfg, tp, True, True, True, "OOS")
            m = metrics(f"q{q:.2f}/tp{tp:.2f}", "OOS", tr, nbase_oos)
            sens.append({"IS_Quantile": q, "TP*R": tp, "OOS_N": m["N"], "WR%": m["WR%"],
                         "Full_TP%": 100*sum(x["state"] == "FULL_TP" for x in tr)/max(1, len(tr)),
                         "NetExp": m["NetExp"], "NetPF": m["NetPF"], "p_val": m["p_val"]})
    print(pd.DataFrame(sens).to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    oos_m5 = tab2[(tab2.Split == "OOS") & tab2.Model.str.startswith("M5:")].iloc[0]
    checks = [
        ("OOS Win Rate > 80.0%", oos_m5["WR%"] > 80),
        ("OOS Net Expectancy >= +0.15R", oos_m5["NetExp"] >= 0.15),
        ("OOS Net Profit Factor >= 1.50", oos_m5["NetPF"] >= 1.50),
        ("OOS Bootstrap p-value < 0.05", oos_m5["p_val"] < 0.05),
    ]
    m5o = stores[("M5", "OOS")]
    tp_share = 100*sum(x["state"] == "FULL_TP" for x in m5o)/max(1, len(m5o))
    lw_pass = oos_m5["L/W"] <= 1.25
    checks.append(("Healthy Payoff Geometry (Full_TP% >= 40% and L/W <= 1.25)", tp_share >= 40 and lw_pass))
    print("\n[Final Chief Quant Sign-Off Checklist]")
    for label, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} | {label}")
    print(f"M5 OOS Full_TP%={tp_share:.1f}; M5 OOS L/W={oos_m5['L/W']:.3f}; IS gate={'PASS' if eligible else 'FAIL'}")


if __name__ == "__main__":
    main()
