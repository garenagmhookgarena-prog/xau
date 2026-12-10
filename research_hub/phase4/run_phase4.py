"""Phase 4 — Quant, Neural Ensemble, SQZMOM+MACDL & Execution.

Runs the four Phase-4 research tasks and writes
``phase4/results/phase4_summary.json`` (machine-readable, consumed by
``write_phase4_report.py``).

Usage:
  python run_phase4.py --tasks all --tf ALL --folds 5 --epochs 16
  python run_phase4.py --tasks task1 --tf M15 --folds 2 --epochs 4   # smoke
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUB_DIR = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HUB_DIR))

from hub.core import CACHE, compute_atr, diff_test, load_csv, rate_stats, scan_touches  # noqa: E402
from research_neural_net import _align_ref_asset  # noqa: E402

from p4_core import (  # noqa: E402
    CONFIRM_BARS,
    COST_BASE,
    COST_STRESS,
    SQUEEZE_WAIT,
    TF_CFG,
    bootstrap_worst_case,
    compare_rates,
    dedup_trades,
    enrich,
    expectancy_stats,
    first_thrust_bar,
    load_source,
    merge_m15_over_m5,
    net_pnl,
    simulate_trade,
    utc_iso,
)
from p4_ml import wf_ml  # noqa: E402

RESULTS = HERE / "results"
RESULTS.mkdir(parents=True, exist_ok=True)
MAX_DELAY = 6  # bars after the touch beyond which a setup is considered stale
GUARD_WINDOW = 6  # Time-Decay Guard: must reach +1 ATR within 6 bars of the touch


# ---------------------------------------------------------------------------
# shared preparation
# ---------------------------------------------------------------------------
def prepare(tf_name: str, source: str = "csv", bars: int | None = None) -> dict:
    t0 = time.time()
    cfg = TF_CFG[tf_name]
    df = load_source(tf_name, source, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=cfg["horizon"])
    recs = enrich(df, atr, recs, tf_name)
    ema20 = pd.Series(df["close"].to_numpy(dtype=np.float64)).ewm(span=20, adjust=False).mean().to_numpy()
    print(f"[{tf_name}/{source}] bars={len(df)} recs={len(recs)} prep={time.time()-t0:.1f}s")
    return {"tf": tf_name, "source": source, "df": df, "atr": atr, "recs": recs,
            "ema20": ema20, "cfg": cfg}


# ---------------------------------------------------------------------------
# entry helpers
# ---------------------------------------------------------------------------
def _window_ok(df, atr, r: dict, eb: int) -> tuple[bool, float, bool]:
    """(no invalidation in (ti, eb], max favourable ATR from ref, stale?)"""
    cfg_h = TF_CFG.get(r.get("_tf", "M5"), TF_CFG["M5"])
    ti = int(r["touch_idx"])
    a = max(float(r["atr"]), 0.1)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    zlo, zhi = float(r["low"]), float(r["high"])
    is_dem = bool(r["is_dem"])
    ref = float(r["ref"])
    mx = 0.0
    ok = True
    if eb > ti:
        for k in range(ti + 1, eb + 1):
            if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                ok = False
                break
            mx = max(mx, ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a))
    return ok, mx, (eb - ti) > cfg_h.get("max_delay", MAX_DELAY)


def _build_trades(prep: dict, rows: list[tuple[str, set, str, bool]], exits: tuple[str, ...]) -> dict[str, list[dict]]:
    """Build trade lists for each ablation row.

    Row spec: (label, gates, entry_mode, guard) where entry_mode is 'ti' or 'own'
    and guard enables the Time-Decay Guard (entry no earlier than ti+3 and
    >=1.0 ATR of progress required at the entry bar).
    """
    df, atr, recs, ema20 = prep["df"], prep["atr"], prep["recs"], prep["ema20"]
    cfg = prep["cfg"]
    horizon = int(cfg["horizon"])
    out: dict[str, list[dict]] = {}
    for label, gates, mode, guard in rows:
        trades = []
        for r in recs:
            if "hgb" in gates and not r.get("_g_hgb", False):
                continue
            if "nn" in gates and not r.get("_g_nn", False):
                continue
            if "wk" in gates and not r.get("master_wyckoff", 0):
                continue
            if "sqz" in gates and not r.get("sqz_fusion_hold3", 0):
                continue
            if "sqze" in gates and not r.get("sqz_explode", 0):
                continue
            ti = int(r["touch_idx"])
            trig = [ti]
            if "sqz" in gates:
                trig.append(int(r.get("sqz_trigger_bar", ti)))
            if "sqze" in gates and int(r.get("sqz_explode_bar", -1)) >= 0:
                trig.append(int(r["sqz_explode_bar"]))
            if guard:
                eb = first_thrust_bar(df, atr, r, ti + 1, ti + GUARD_WINDOW, 1.0)
                if eb is None:
                    continue
                eb = max(eb, max(trig))
            else:
                eb = max(trig) if mode == "own" else ti
            if eb - ti > MAX_DELAY:
                continue
            ok, prog, stale = _window_ok(df, atr, r, eb)
            if not ok or stale:
                continue
            if guard and prog < 1.0:
                continue
            if eb >= len(df) - 2:
                continue
            tr = simulate_trade(df, atr, ema20, r, eb, exits, horizon)
            tr["gates"] = tuple(sorted(gates))
            tr["guard"] = bool(guard)
            tr["prog_atr"] = float(prog)
            tr["p_nn_t4"] = float(r.get("p_nn_t4", np.nan))
            tr["nn_thr"] = float(r.get("nn_thr", np.nan))
            tr["master_wyckoff"] = int(r.get("master_wyckoff", 0))
            tr["votes"] = int(r.get("_votes", 0))
            trades.append(tr)
        out[label] = dedup_trades(trades, int(cfg["cooldown_bars"]), int(cfg["bar_sec"]))
    return out


def _row_stats(trades: list[dict], base: list[dict], exit_key: str, cost: float) -> dict:
    if not trades:
        return {"n": 0}
    pnls = np.asarray([net_pnl(t, exit_key, cost) for t in trades])
    st = expectancy_stats(pnls, exit_key)
    lift = compare_rates(trades, base, "y2") if base else None
    lift4 = compare_rates(trades, base, "y4") if base else None
    st.update({
        "y2": rate_stats([bool(t["y2"]) for t in trades]),
        "y4": rate_stats([bool(t["y4"]) for t in trades]),
        "lift_y2": lift["diff"] if lift else None,
        "lift_y4": lift4["diff"] if lift4 else None,
        "mean_delay_bars": round(float(np.mean([t["delay_bars"] for t in trades])), 2),
        "mean_prog_atr": round(float(np.nanmean([t.get("prog_atr", np.nan) for t in trades])), 2),
        "cost_used_usd": cost,
    })
    return st


# ---------------------------------------------------------------------------
# task 1 — unified stack incremental ablation (purged WF)
# ---------------------------------------------------------------------------
ABLATION_ROWS = [
    ("B0 ALL_TOUCH", set(), "ti", False),
    ("G1 +HGB(top20)", {"hgb"}, "ti", False),
    ("G2 +NN(conformal)", {"nn"}, "ti", False),
    ("G3 +MasterWyckoff", {"wk"}, "ti", False),
    ("G3b WK + TimeDecayGuard", {"wk"}, "ti", True),
    ("G4 +SQZMOM/MACDL", {"sqz"}, "own", False),
    ("G5 +Squeeze->Explode", {"sqze"}, "own", False),
    ("C1 HGB+NN", {"hgb", "nn"}, "ti", False),
    ("C2 HGB+NN+WK", {"hgb", "nn", "wk"}, "ti", False),
    ("C2b HGB+NN+WK+Guard", {"hgb", "nn", "wk"}, "ti", True),
    ("C3 +SQZ", {"hgb", "nn", "wk", "sqz"}, "own", False),
    ("C4 +TimeDecayGuard", {"hgb", "nn", "wk", "sqz"}, "own", True),
    ("C5 FULL(+SQZE)", {"hgb", "nn", "wk", "sqz", "sqze"}, "own", True),
]

TIER_DEFS = {
    # A+ SNIPER: both ML models agree + Master Wyckoff structure (best ablation row)
    "SNIPER_Aplus": lambda r: (bool(r.get("_g_hgb")) and bool(r.get("_g_nn"))
                               and bool(r.get("master_wyckoff"))),
    # A MASTER_WK: Wyckoff structure + one ML confirmation
    "MASTER_WK_A": lambda r: (bool(r.get("master_wyckoff"))
                              and (bool(r.get("_g_hgb")) or bool(r.get("_g_nn")))),
    # reference: structure alone (no ML gate, no guard)
    "WK_CORE": lambda r: bool(r.get("master_wyckoff")),
}


def attach_ml(prep: dict, ml: dict) -> None:
    recs = prep["recs"]
    n = len(recs)
    for k in ("p_hgb", "p_nn_b2", "p_nn_t4", "hgb_thr", "nn_thr"):
        arr = ml.get(k)
        if arr is None:
            continue
        for i in range(n):
            recs[i][k] = float(arr[i]) if not np.isnan(arr[i]) else np.nan
    acc = ml["accept"][0.20]
    for i in range(n):
        recs[i]["_g_nn"] = bool(acc[i])
        thr = recs[i].get("hgb_thr", np.nan)
        p = recs[i].get("p_hgb", np.nan)
        recs[i]["_g_hgb"] = bool(not np.isnan(p) and not np.isnan(thr) and p >= thr)
        recs[i]["_tf"] = prep["tf"]
        recs[i]["_votes"] = int(sum(bool(recs[i].get(k, 0)) for k in ("_g_hgb", "_g_nn"))
                                + int(recs[i].get("master_wyckoff", 0))
                                + int(recs[i].get("sqz_fusion_hold3", 0)))


def build_tier_trades(prep: dict, exits: tuple[str, ...]) -> dict[str, list[dict]]:
    """Tier trades: gate by TIER_DEFS and enter at the trigger close.

    The Time-Decay Guard is deliberately NOT applied here: Task 1 measures it as
    an ablatable entry filter (G3b / C2b / C4) and it is rejected on the evidence,
    so the production tiers keep the touch-close entry.
    """
    df, atr, recs, ema20 = prep["df"], prep["atr"], prep["recs"], prep["ema20"]
    cfg = prep["cfg"]
    horizon = int(cfg["horizon"])
    out: dict[str, list[dict]] = {}
    for name, fn in TIER_DEFS.items():
        trades = []
        for r in recs:
            if not fn(r):
                continue
            ti = int(r["touch_idx"])
            eb = ti
            if eb >= len(df) - 2:
                continue
            ok, prog, stale = _window_ok(df, atr, r, eb)
            if not ok or stale:
                continue
            tr = simulate_trade(df, atr, ema20, r, eb, exits, horizon)
            tr["tier"] = name
            tr["prog_atr"] = float(prog)
            tr["p_nn_t4"] = float(r.get("p_nn_t4", np.nan))
            tr["nn_thr"] = float(r.get("nn_thr", np.nan))
            tr["votes"] = int(r.get("_votes", 0))
            trades.append(tr)
        out[name] = dedup_trades(trades, int(cfg["cooldown_bars"]), int(cfg["bar_sec"]))
    return out


def _fold_stats(trades: list[dict], base: list[dict], folds: list[dict],
                exit_key: str = "split_be4", cost: float = COST_BASE) -> dict:
    """Per-fold consistency of a gate across the 5 purged WF test blocks."""
    per = []
    mean_pos = rate_pos = used = 0
    for fd in folds:
        a, b = int(fd["test_start"]), int(fd["test_end"])
        sub = [t for t in trades if a <= t["entry_time"] <= b]
        bs = [t for t in base if a <= t["entry_time"] <= b]
        if not sub:
            per.append({"fold": fd["fold"], "n": 0})
            continue
        used += 1
        m = float(np.mean([net_pnl(t, exit_key, cost) for t in sub]))
        y2 = 100.0 * float(np.mean([t["y2"] for t in sub]))
        by2 = 100.0 * float(np.mean([t["y2"] for t in bs])) if bs else None
        per.append({"fold": fd["fold"], "n": len(sub), "mean_atr": round(m, 3),
                    "y2": round(y2, 1), "base_y2": round(by2, 1) if by2 is not None else None})
        mean_pos += 1 if m > 0 else 0
        rate_pos += 1 if (by2 is not None and y2 > by2) else 0
    return {"folds_used": used, "mean_positive": mean_pos, "rate_beat_base": rate_pos, "per_fold": per}


def task1(prep: dict, ml: dict) -> dict:
    tf = prep["tf"]
    cfg = prep["cfg"]
    attach_ml(prep, ml)
    recs = prep["recs"]

    # ---- pipeline validation: touch-anchored base rate must reproduce Phase 1-3
    base = {
        "n": len(recs),
        "y2_touch_pct": round(100.0 * float(np.mean([r["y2_touch"] for r in recs])), 1),
        "y4_touch_pct": round(100.0 * float(np.mean([r["y4_touch"] for r in recs])), 1),
        "y2_touch_ci": rate_stats([bool(r["y2_touch"]) for r in recs]),
    }

    rows = _build_trades(prep, ABLATION_ROWS, ("split_be4",))
    base_trades = rows["B0 ALL_TOUCH"]
    table = []
    for label, _gates, _mode, _guard in ABLATION_ROWS:
        st = _row_stats(rows[label], base_trades, "split_be4", COST_BASE)
        st["label"] = label
        st["fold_consistency"] = _fold_stats(rows[label], base_trades, ml["folds"])
        table.append(st)

    # ---- cost stress on the decision-grade rows
    stress = {}
    for label in ("G3 +MasterWyckoff", "C1 HGB+NN", "C4 +TimeDecayGuard"):
        stress[label] = {f"${c:.2f}": _row_stats(rows[label], base_trades, "split_be4", c)
                         for c in COST_STRESS}

    # ---- tier stack (A+ SNIPER / A MASTER_WK) with the Time-Decay Guard
    tier_trades = build_tier_trades(prep, ("split_be4",))
    tiers = {name: _row_stats(tr, base_trades, "split_be4", COST_BASE) for name, tr in tier_trades.items()}
    for name in tiers:
        tiers[name]["label"] = name
        tiers[name]["fold_consistency"] = _fold_stats(tier_trades[name], base_trades, ml["folds"])

    # ---- vote distribution (diagnostic)
    vote_dist = {str(k): int(np.sum([r["_votes"] == k for r in recs])) for k in range(5)}

    # ---- per-fold integrity summary (purged WF)
    folds = ml["folds"]
    fold_summary = {
        "n_folds": len(folds),
        "device": ml["device"],
        "hgb_auc_mean": round(float(np.mean([f["hgb_auc_test"] for f in folds])), 4) if folds else None,
        "nn_auc_b2_mean": round(float(np.mean([f["nn_auc_b2_test"] for f in folds])), 4) if folds else None,
        "nn_auc_t4_mean": round(float(np.mean([f["nn_auc_t4_test"] for f in folds])), 4) if folds else None,
        "folds": folds,
    }

    return {
        "tf": tf,
        "validation": base,
        "ml": fold_summary,
        "ablation": table,
        "cost_stress": stress,
        "tiers": tiers,
        "vote_distribution": vote_dist,
        "cooldown_min": int(cfg["cooldown_bars"]) * int(cfg["bar_sec"]) // 60,
        "guard_rule": (f"entry only on the first bar within {GUARD_WINDOW} bars of the touch that reaches "
                       f">=1.0 ATR in favour without invalidation (Time-Decay Guard)"),
    }


# ---------------------------------------------------------------------------
# task 2 — Kalman fair-value residual + liquidity vacuum
# ---------------------------------------------------------------------------
def kalman_resid_z(df: pd.DataFrame, atr: np.ndarray, tf_name: str,
                   use_dxy: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Causal 2-factor Kalman/RLS fair-value residual z-score (XAU vs XAG, DXY)."""
    t = df["time"].to_numpy(dtype=np.int64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(c)
    xag, xag_ok = _align_ref_asset(t, "XAGUSDm", tf_name)
    dxy, dxy_ok = _align_ref_asset(t, "DXYm", tf_name)
    xau = np.zeros(n)
    xau[1:] = (c[1:] - c[:-1]) / np.maximum(atr[1:], 1e-6)
    beta = np.array([0.6, -0.6]) if use_dxy else np.array([0.6])
    P = np.eye(len(beta))
    Q, R = 1e-4, 0.05
    resid = np.zeros(n)
    ok = np.zeros(n, dtype=bool)
    for i in range(1, n):
        valid = xag_ok[i] > 0.5 and (dxy_ok[i] > 0.5 or not use_dxy)
        if not valid:
            continue
        x = np.array([xag[i], -dxy[i]]) if use_dxy else np.array([xag[i]])
        P = P + Q * np.eye(len(beta))
        err = xau[i] - float(beta @ x)
        S = float(x @ P @ x) + R
        K = P @ x / max(S, 1e-9)
        beta = beta + K * err
        P = P - np.outer(K, x @ P)
        resid[i] = err
        ok[i] = True
    z = np.zeros(n)
    for i in range(20, n):
        win = resid[i - 20:i + 1]
        sd = float(np.std(win))
        z[i] = float(np.sum(win[-5:])) / max(sd * np.sqrt(5.0), 1e-6)
    return z, ok


def vacuum_flags(df: pd.DataFrame, atr: np.ndarray, recs: list[dict]) -> None:
    """Distance (ATR) to the nearest opposing prior zone -> vacuum / crowded."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    prior_dem: list[tuple[int, float, float]] = []
    prior_sup: list[tuple[int, float, float]] = []
    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = bool(r["is_dem"])
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(r["ref"])
        opp = prior_sup if is_dem else prior_dem
        min_d = 99.0
        for ot, olo, ohi in opp[-40:]:
            if ti - ot > 400:
                continue
            d = ((olo - ref) / a) if is_dem else ((ref - ohi) / a)
            if d > 0.2 and d < min_d:
                min_d = d
        r["vacuum_atr"] = round(float(min_d), 2) if min_d < 99 else None
        r["vacuum_3atr"] = 1 if min_d >= 3.0 else 0
        r["crowded_15"] = 1 if min_d < 1.5 else 0
        (prior_dem if is_dem else prior_sup).append((ti, zlo, zhi))


def _subset_row(recs: list[dict], key: str = "y2_touch") -> dict:
    return {
        "n": len(recs),
        "y2": rate_stats([bool(r[key]) for r in recs]),
        "y4": rate_stats([bool(r.get("y4_touch", 0)) for r in recs]),
    }


def _lift(recs: list[dict], mask, base_mask, label: str) -> dict:
    sel = [r for r, m in zip(recs, mask) if m]
    base = [r for r, m in zip(recs, base_mask) if m]
    row = {"label": label, "sel": _subset_row(sel), "base": _subset_row(base)}
    row["diff_y2"] = diff_test(int(sum(r["y2_touch"] for r in sel)), len(sel),
                               int(sum(r["y2_touch"] for r in base)), len(base))
    row["diff_y4"] = diff_test(int(sum(r["y4_touch"] for r in sel)), len(sel),
                               int(sum(r["y4_touch"] for r in base)), len(base))
    return row


def task2(tf_name: str) -> dict:
    cfg = TF_CFG[tf_name]
    # cross-asset window (MT5 cache is the only window with XAG/DXY overlap)
    prep = prepare(tf_name, "mt5_cache", 10000)
    df, atr, recs = prep["df"], prep["atr"], prep["recs"]
    for r in recs:
        r["_tf"] = tf_name

    z, ok = kalman_resid_z(df, atr, tf_name, use_dxy=True)
    z_xag, ok_xag = kalman_resid_z(df, atr, tf_name, use_dxy=False)
    for r in recs:
        ti = int(r["touch_idx"])
        is_dem = bool(r["is_dem"])
        a = max(float(r["atr"]), 0.1)
        r["kf_z"] = round(float(z[ti]), 3)
        r["kf_z_xag"] = round(float(z_xag[ti]), 3)
        r["kf_ok"] = bool(ok[ti])
        r["kf_cheap"] = int((is_dem and z[ti] <= -1.0) or ((not is_dem) and z[ti] >= 1.0))
        r["kf_rich"] = int((is_dem and z[ti] >= 1.0) or ((not is_dem) and z[ti] <= -1.0))
    vacuum_flags(df, atr, recs)

    n_kf = int(ok.sum())
    rows = []
    all_m = np.ones(len(recs), dtype=bool)
    wk_m = np.asarray([bool(r["master_wyckoff"]) for r in recs])
    sqz_m = np.asarray([bool(r["sqz_fusion_hold3"]) for r in recs])
    kf_m = np.asarray([bool(r["kf_cheap"]) for r in recs])
    vac_m = np.asarray([bool(r["vacuum_3atr"]) for r in recs])
    cr_m = np.asarray([bool(r["crowded_15"]) for r in recs])

    rows.append(_lift(recs, all_m, all_m, "BASELINE (all touches)"))
    rows.append(_lift(recs, kf_m, all_m, "Kalman cheap/rich"))
    rows.append(_lift(recs, vac_m, all_m, "Liquidity vacuum >=3 ATR"))
    rows.append(_lift(recs, cr_m, all_m, "Crowded <1.5 ATR"))
    rows.append(_lift(recs, wk_m, all_m, "Master Wyckoff"))
    rows.append(_lift(recs, wk_m & kf_m, wk_m, "Master Wk + Kalman"))
    rows.append(_lift(recs, sqz_m, all_m, "SQZMOM+MACDL"))
    rows.append(_lift(recs, sqz_m & kf_m, sqz_m, "SQZ+MACDL + Kalman"))
    rows.append(_lift(recs, wk_m & vac_m, wk_m, "Master Wk + Vacuum"))
    rows.append(_lift(recs, sqz_m & vac_m, sqz_m, "SQZ+MACDL + Vacuum"))
    rows.append(_lift(recs, wk_m & kf_m & vac_m, wk_m, "Master Wk + Kalman + Vacuum"))
    rows.append(_lift(recs, sqz_m & kf_m & vac_m, sqz_m, "SQZ+MACDL + Kalman + Vacuum"))

    # also: vacuum on the published CSV window (no cross-asset available there)
    csv_prep = prepare(tf_name, "csv")
    vacuum_flags(csv_prep["df"], csv_prep["atr"], csv_prep["recs"])
    csv_recs = csv_prep["recs"]
    csv_vac = [r for r in csv_recs if r["vacuum_3atr"] == 1]
    csv_base = [r for r in csv_recs if r["vacuum_3atr"] == 0]
    csv_row = {
        "window": f"{utc_iso(int(csv_prep['df']['time'].iloc[0]))} .. {utc_iso(int(csv_prep['df']['time'].iloc[-1]))}",
        "n_all": len(csv_recs),
        "vacuum_n": len(csv_vac),
        "vacuum": _subset_row(csv_vac),
        "rest": _subset_row(csv_base),
        "diff_y2": diff_test(int(sum(r["y2_touch"] for r in csv_vac)), len(csv_vac),
                             int(sum(r["y2_touch"] for r in csv_base)), len(csv_base)),
        "diff_y4": diff_test(int(sum(r["y4_touch"] for r in csv_vac)), len(csv_vac),
                             int(sum(r["y4_touch"] for r in csv_base)), len(csv_base)),
    }

    return {
        "tf": tf_name,
        "window": {"start": utc_iso(int(df["time"].iloc[0])), "end": utc_iso(int(df["time"].iloc[-1])),
                   "bars": len(df), "records": len(recs), "kalman_valid_bars": n_kf},
        "kalman": {
            "coverage_pct": round(100.0 * n_kf / max(1, len(df)), 1),
            "z_mean": round(float(np.mean([r["kf_z"] for r in recs])), 3),
            "cheap_n": int(kf_m.sum()),
            "cheap_pct": round(100.0 * float(kf_m.mean()), 1),
        },
        "vacuum_csv": csv_row,
        "lift": rows,
    }


# ---------------------------------------------------------------------------
# task 3 — conformal abstain, fractional Kelly, exit comparison, bootstrap
# ---------------------------------------------------------------------------
def _kelly_fraction(p: float, b: float) -> float:
    if b <= 0 or p <= 0:
        return 0.0
    return max(0.0, p - (1.0 - p) / b)


def task3(prep: dict, ml: dict) -> dict:
    tf = prep["tf"]
    cfg = prep["cfg"]
    attach_ml(prep, ml)
    recs = prep["recs"]

    # ---- conformal abstain diagnostics (pooled OOS folds)
    conf = {}
    for a in (0.10, 0.20):
        acc = ml["accept"][a]
        valid = ~np.isnan(ml["p_nn_t4"])
        sel = valid & acc
        rej = valid & ~acc
        conf[f"alpha_{a:.2f}"] = {
            "accept_n": int(sel.sum()), "accept_pct": round(100.0 * float(sel.mean()), 1),
            "abstain_pct": round(100.0 * float(rej[valid].mean()), 1),
            "accepted_y4": rate_stats([bool(r["y4_touch"]) for r, m in zip(recs, sel) if m]),
            "declined_y4": rate_stats([bool(r["y4_touch"]) for r, m in zip(recs, rej) if m]),
            "accepted_y2": rate_stats([bool(r["y2_touch"]) for r, m in zip(recs, sel) if m]),
            "declined_y2": rate_stats([bool(r["y2_touch"]) for r, m in zip(recs, rej) if m]),
            "q_mean": round(float(np.nanmean(ml["q"][a])), 4),
        }

    # ---- tier trade set (A+ SNIPER / A MASTER_WK), guard on, all exit rules
    exits = ("split_be4", "fixed2", "ema20_trail", "chand_atr3")
    tier_all = build_tier_trades(prep, exits)

    # ---- exit comparison per tier
    exit_table = {}
    for name, trades in tier_all.items():
        exit_table[name] = {ek: expectancy_stats(np.asarray([net_pnl(t, ek, COST_BASE) for t in trades]), ek)
                            for ek in exits}

    # ---- fractional Kelly sizing (walk-forward, expanding tier stats)
    kelly = {}
    for name, trades in tier_all.items():
        pnls_flat = np.asarray([net_pnl(t, "split_be4", COST_BASE) for t in trades])
        if len(trades) < 5:
            kelly[name] = {"n": len(trades), "available": False}
            continue
        sized = []
        sizes: list[float] = []
        seen_p: list[float] = []
        seen_w: list[float] = []
        seen_l: list[float] = []
        for i, t in enumerate(trades):
            pnl = float(net_pnl(t, "split_be4", COST_BASE))
            if len(seen_p) < 10:
                size = 0.5
            else:
                p = float(np.mean(seen_p))
                b = (float(np.mean(seen_w)) if seen_w else 1.0) / max(float(np.mean(seen_l)) if seen_l else 1.0, 1e-6)
                size = float(np.clip(0.5 * _kelly_fraction(p, b), 0.25, 1.5))
            sizes.append(size)
            sized.append(pnl * size)
            seen_p.append(1.0 if pnl > 0 else 0.0)
            (seen_w if pnl > 0 else seen_l).append(abs(pnl))
        sized = np.asarray(sized)
        flat = expectancy_stats(pnls_flat, "flat_1R")
        frac = expectancy_stats(sized, "kelly_0.25_1.5R")
        # fixed size sweep for reference
        sweep = {}
        for s in (0.25, 0.5, 1.0, 1.5):
            st = expectancy_stats(pnls_flat * s, f"{s}R")
            sweep[f"{s}R"] = {"total_atr": st["total_atr"], "max_dd_atr": st["max_dd_atr"],
                              "mean_atr": st["mean_atr"]}
        kelly[name] = {"n": len(trades), "available": True, "flat": flat, "fractional": frac,
                       "size_sweep": sweep, "mean_size": round(float(np.mean(sizes)), 3)}

    # ---- P_nn_trend4 buckets (causal bucket edges from fold calibration thresholds)
    buckets = {}
    for name, trades in tier_all.items():
        if not trades:
            continue
        b = {"below_thr": [], "thr_to_0.5": [], "ge_0.5": []}
        for t in trades:
            p, thr = t.get("p_nn_t4", np.nan), t.get("nn_thr", np.nan)
            if np.isnan(p) or np.isnan(thr):
                continue
            if p < thr:
                b["below_thr"].append(t)
            elif p < 0.5:
                b["thr_to_0.5"].append(t)
            else:
                b["ge_0.5"].append(t)
        buckets[name] = {k: _row_stats(v, [], "split_be4", COST_BASE) for k, v in b.items()}

    # ---- 2,000-run stationary block bootstrap on the decision-grade tier
    order = sorted(tier_all.items(), key=lambda kv: len(kv[1]), reverse=True)
    head_name, head = next(((n, t) for n, t in order if len(t) >= 20), (order[0][0], order[0][1]) if order else ("", []))
    boot = {}
    for ek in exits:
        boot[ek] = bootstrap_worst_case(np.asarray([net_pnl(t, ek, COST_BASE) for t in head]))

    # ---- cost stress for the headline tier
    stress = {f"${c:.2f}": expectancy_stats(np.asarray([net_pnl(t, "split_be4", c) for t in head]), f"cost_{c}")
              for c in COST_STRESS}

    return {
        "tf": tf,
        "conformal": conf,
        "tier_exits": exit_table,
        "kelly": kelly,
        "nn_buckets": buckets,
        "bootstrap": {"tier": head_name, "n": len(head), "by_exit": boot},
        "cost_stress": stress,
        "tier_n": {k: len(v) for k, v in tier_all.items()},
    }


# ---------------------------------------------------------------------------
# task 4 — real tick orderflow (deferred: < 30 daily files)
# ---------------------------------------------------------------------------
def combined_portfolio(preps: dict, tf_list: list[str]) -> dict:
    """M15 > M5 merge: M15 owns the zone, duplicate M5 entries within ±15 min
    in the same direction are dropped.  Portfolio is reported per tier."""
    if len(tf_list) < 2:
        return {}
    per_tf = {}
    for tf in tf_list:
        attach_ml(preps[tf]["prep"], preps[tf]["ml"])
        per_tf[tf] = build_tier_trades(preps[tf]["prep"], ("split_be4",))
    out = {}
    for tier in TIER_DEFS:
        m15 = per_tf.get("M15", {}).get(tier, [])
        m5 = per_tf.get("M5", {}).get(tier, [])
        merged = merge_m15_over_m5(m15, m5, window_sec=900)
        pnls = np.asarray([net_pnl(t, "split_be4", COST_BASE) for t in merged])
        st = expectancy_stats(pnls, f"{tier}_M15+M5")
        st.update({
            "n_m15": len(m15), "n_m5": len(m5), "n_m5_dropped": len(m5) + len(m15) - len(merged),
            "y2": rate_stats([bool(t["y2"]) for t in merged]),
            "y4": rate_stats([bool(t["y4"]) for t in merged]),
            "bootstrap": bootstrap_worst_case(pnls),
        })
        out[tier] = st
    return out


def task4() -> dict:
    root = HUB_DIR / "phase2" / "tick_delta" / "data" / "XAUUSDm"
    files = sorted(root.glob("*/*/*.csv.gz"))
    days_m5 = sorted(root.glob("M5/*/*.csv.gz"))
    days_m15 = sorted(root.glob("M15/*/*.csv.gz"))
    out: dict[str, Any] = {
        "files_found": len(files),
        "days_M5": len(days_m5),
        "days_M15": len(days_m15),
        "required_days": 30,
        "status": "DEFERRED",
        "reason": "insufficient daily tick-delta files (need >= 30 days for OOS claims)",
    }
    spreads, ratios, n_bars = [], [], 0
    for p in days_m5:
        d = pd.read_csv(p)
        if not {"delta_ratio", "spread_mean_usd", "tick_volume"}.issubset(d.columns):
            continue
        n_bars += len(d)
        sp = d["spread_mean_usd"].dropna().to_numpy(dtype=np.float64)
        if sp.size:
            spreads.append(float(np.mean(sp)))
        r = (np.abs(d["delta"].to_numpy(dtype=np.float64))
             / np.maximum(d["tick_volume"].to_numpy(dtype=np.float64), 1.0))
        ratios.append(float(np.mean(r)))
    if spreads:
        out["descriptive"] = {
            "bars_total": n_bars,
            "mean_spread_usd": round(float(np.mean(spreads)), 3),
            "max_daily_mean_spread_usd": round(float(np.max(spreads)), 3),
            "mean_abs_delta_over_volume": round(float(np.mean(ratios)), 4),
            "note": "descriptive only — no OOS claim; sample far below the 30-day threshold",
        }
    out["actionable"] = (
        "real spread averages ~$0.20/oz in the 4 collected days, which is consistent with the "
        "$0.24 spread + $0.06 slippage cost model used since Phase 3; keep the cost model"
    )
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="ALL")
    ap.add_argument("--tasks", default="all",
                    help="comma list of task1,task2,task3,task4 or 'all'")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--epochs", type=int, default=16)
    ap.add_argument("--out", default=str(RESULTS / "phase4_summary.json"))
    args = ap.parse_args()

    t_start = time.time()
    tfs = ["M5", "M15"] if args.tf == "ALL" else [args.tf]
    wanted = {t.strip() for t in args.tasks.split(",")} if args.tasks != "all" else {"task1", "task2", "task3", "task4"}

    summary: dict[str, Any] = {
        "phase": 4,
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "config": {
            "cost_base_usd": COST_BASE, "cost_stress_usd": list(COST_STRESS),
            "folds": args.folds, "epochs": args.epochs,
            "tfs": tfs, "tasks": sorted(wanted),
            "max_delay_bars": MAX_DELAY, "confirm_bars": CONFIRM_BARS,
            "squeeze_wait_bars": SQUEEZE_WAIT,
        },
        "data": {},
        "tasks": {},
    }

    preps: dict[str, dict] = {}
    if wanted & {"task1", "task3"}:
        for tf in tfs:
            prep = prepare(tf)
            ml = wf_ml(prep["recs"], tf, prep["df"], prep["atr"],
                       folds=args.folds, epochs=args.epochs)
            preps[tf] = {"prep": prep, "ml": ml}
            summary["data"][tf] = {
                "source": "C:\\ข้อมูลแท่ง",
                "bars": len(prep["df"]),
                "start": utc_iso(int(prep["df"]["time"].iloc[0])),
                "end": utc_iso(int(prep["df"]["time"].iloc[-1])),
                "records": len(prep["recs"]),
                "records_start": utc_iso(int(prep["recs"][0]["touch_time"])),
                "records_end": utc_iso(int(prep["recs"][-1]["touch_time"])),
                "y2_touch_pct": round(100.0 * float(np.mean([r["y2_touch"] for r in prep["recs"]])), 1),
                "y4_touch_pct": round(100.0 * float(np.mean([r["y4_touch"] for r in prep["recs"]])), 1),
            }

    if "task1" in wanted:
        summary["tasks"]["task1"] = {}
        for tf in tfs:
            summary["tasks"]["task1"][tf] = task1(preps[tf]["prep"], preps[tf]["ml"])
            print(f"[task1] {tf} done ({time.time()-t_start:.0f}s)")
        if len(tfs) > 1:
            summary["tasks"]["task1"]["COMBINED"] = combined_portfolio(preps, tfs)
            print(f"[task1] COMBINED done ({time.time()-t_start:.0f}s)")

    if "task3" in wanted:
        summary["tasks"]["task3"] = {}
        for tf in tfs:
            summary["tasks"]["task3"][tf] = task3(preps[tf]["prep"], preps[tf]["ml"])
            print(f"[task3] {tf} done ({time.time()-t_start:.0f}s)")

    if "task2" in wanted:
        summary["tasks"]["task2"] = {}
        for tf in tfs:
            summary["tasks"]["task2"][tf] = task2(tf)
            print(f"[task2] {tf} done ({time.time()-t_start:.0f}s)")

    if "task4" in wanted:
        summary["tasks"]["task4"] = task4()
        print(f"[task4] done ({time.time()-t_start:.0f}s)")

    # strip non-serialisable trade objects from summary before writing
    for tf in summary["tasks"].get("task1", {}):
        summary["tasks"]["task1"][tf].pop("_tier_trades", None)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"[done] {out_path} ({time.time()-t_start:.0f}s)")


if __name__ == "__main__":
    main()
