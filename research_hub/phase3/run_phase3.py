#!/usr/bin/env python
"""Phase 3 runner (work-order items 1-6).

1) Ablation + unified gate optimization on a chronological dev/holdout split.
2) Official confirmation of the Phase-2 salvage negative filters.
3) Net expectancy with real costs + Monte Carlo (1,000 resamples).
4) Production artifacts: HGB joblib models, feature schema, LLM v3 JSONL.
5) Accuracy deep-dive: threshold sweep, false-positive analysis, HGB+MLP ensemble.
6) Four new high-accuracy signals: HTF-nested zones, PDH/PDL & PWH/PWL sweep
   reclaim, volume-profile POC/HVN/LVN, London Fix windows.

Zone-Only: no Entry/SL/TP is written to ``app/``; the trade simulation is a
research measurement only and all outputs go to ``phase3/results/``.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

PHASE3 = Path(__file__).resolve().parent
HUB = PHASE3.parent
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB / "vendor"))
sys.path.insert(0, str(HUB / "phase2"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub import core, ict, models  # noqa: E402
from hub.core import diff_test, rate_stats, time_split  # noqa: E402

import run_phase2_batch5 as b5  # noqa: E402
import run_phase2_batch6 as b6  # noqa: E402

RESULTS = PHASE3 / "results"
ARTIFACTS = RESULTS / "artifacts"
CSVOUT = RESULTS / "csv"

CSV_BARS = {"M5": 50000, "M15": 15000}
HORIZON = {"M5": 48, "M15": 32}
MAX_AGE = {"M5": 576, "M15": 192}
STRIDE = {"M5": 96, "M15": 32}

SPREAD_USD = 0.24
SLIPPAGE_USD = 0.06
COST_USD = SPREAD_USD + SLIPPAGE_USD
MC_ROUNDS = 1000
MC_SEED = 20261206

SIGNALS = {
    "HGB": "HGB probability top-20% (dev threshold)",
    "FAKEY_3BAR": "fakey or 3-bar reversal at the touch bar",
    "PIN_FAV": "pin bar with the favourable wick >=60%",
    "SNAP_1": "close back beyond the whole zone within 1 bar",
    "DELTA_SURGE": "delta_surge (close-location proxy)",
    "CASCADE_SAFE": "fewer than 2 nearby zone failures in the prior 24h",
    "STUCK_SAFE": "not stuck (>=0.5xATR excursion) on the first bar",
    "MITIG_50": "mitigation_pct <= 50",
    "M15_MITIG_50": "latest overlapping M15 zone has mitigation <= 50 (M5 arm)",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def sanitize(obj):
    if isinstance(obj, dict):
        return {str(k): sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return sanitize(obj.tolist())
    return obj


def utc_iso(sec: int) -> str:
    return pd.to_datetime(int(sec), unit="s", utc=True).isoformat()


def rate_cmp(yes: list[dict], no: list[dict], key: str = "bounce_2_atr",
             label: str = "") -> dict:
    ry = rate_stats(bool(r[key]) for r in yes)
    rn = rate_stats(bool(r[key]) for r in no)
    out = {"label": label, "yes": ry, "no": rn}
    if ry.get("n") and rn.get("n") and min(ry["n"], rn["n"]) >= 10:
        out["diff"] = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])
    return out


def wf_flag(recs: list[dict], flag_key: str, target: str = "bounce_2_atr",
            folds: int = 5) -> dict:
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    n = len(ordered)
    edges = np.linspace(0, n, folds + 2).astype(int)
    rows = []
    for f in range(1, folds + 1):
        block = ordered[edges[f]:edges[f + 1]]
        yes = [r for r in block if r[flag_key]]
        no = [r for r in block if not r[flag_key]]
        row = {"fold": f, "n": len(block), "n_yes": len(yes), "n_no": len(no)}
        if len(yes) >= 10 and len(no) >= 10:
            ry = rate_stats(bool(r[target]) for r in yes)
            rn = rate_stats(bool(r[target]) for r in no)
            row.update({"pct_yes": ry["pct"], "pct_no": rn["pct"],
                        "lift_pp": round(ry["pct"] - rn["pct"], 1)})
            row["p_value"] = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])["p_value"]
        rows.append(row)
    lifts = [r["lift_pp"] for r in rows if r.get("lift_pp") is not None]
    return {"folds": rows, "n_valid_folds": len(lifts),
            "mean_lift_pp": round(float(np.mean(lifts)), 1) if lifts else None,
            "folds_positive": int(sum(1 for v in lifts if v > 0))}


def split_dev_hold(recs: list[dict], dev_frac: float = 0.6):
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    cut = int(len(ordered) * dev_frac)
    return ordered[:cut], ordered[cut:]


# ---------------------------------------------------------------------------
# data + signal construction
# ---------------------------------------------------------------------------
def build_records(tf: str) -> tuple[pd.DataFrame, np.ndarray, list[dict]]:
    df = core.load_csv(tf, CSV_BARS[tf])
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    ctx = ict.ICTContext(df, stride=STRIDE[tf])
    ctx.annotate(recs)
    log(f"  {tf}: {len(df)} bars -> {len(recs)} records (ICT calls={ctx.calls})")
    return df, atr, recs


def cascade_count(r: dict, by_type: dict[str, list[dict]],
                  times: dict[str, np.ndarray], hours: float = 24.0) -> int:
    import bisect
    dem = r["type"] == "DEMAND"
    a = max(float(r["atr"]), 1e-6)
    arr = by_type[r["type"]]
    tt = times[r["type"]]
    lo = bisect.bisect_left(tt, int(r["touch_time"] - hours * 3600))
    hi = bisect.bisect_left(tt, int(r["touch_time"]))
    cnt = 0
    for w in arr[lo:hi]:
        if not w["broke"]:
            continue
        gap_below = (r["low"] - w["high"]) if dem else (w["low"] - r["high"])
        gap_above = (w["low"] - r["high"]) if dem else (r["low"] - w["high"])
        if (0 <= gap_below <= 1.0 * a) or (0 <= gap_above <= 1.0 * a):
            cnt += 1
    return cnt


def annotate_all(df, atr, recs, tf, m15_zones=None):
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    # trendline (also used by job 2)
    b6.annotate_trendlines(df, recs, atr)
    for r in recs:
        r["tl_swept"] = r.get("tl_group") == "TL_SWEPT"
    # candle + confirmation
    for r in recs:
        i = int(r["touch_idx"])
        dem = r["type"] == "DEMAND"
        r["candle"] = b5.classify_candle(o, h, l, c, i, dem)
        r["pin_fav"] = r["candle"] == "PIN_FAV"
        ctype = b6.touch_confirmation(o, h, l, c, i, dem, atr[i])
        r["confirm_touch"] = bool(ctype)
        r["confirm_type"] = ctype
        p = b5.forward_path(df, r, atr)
        r["_path"] = p
        r["snap_1"] = False
        r["stuck_1"] = False
        if p is not None:
            zlo, zhi = float(r["low"]), float(r["high"])
            ref = p["ref"]
            a = p["a"]
            thr = (zhi - ref) / a if dem else (ref - zlo) / a
            touch_back = (c[i] >= zhi) if dem else (c[i] <= zlo)
            bar1_back = bool(len(p["close_ret"]) >= 1 and p["close_ret"][0] >= thr)
            r["snap_1"] = bool(touch_back or bar1_back)
            r["stuck_1"] = bool(len(p["fav"]) >= 1 and not p["invalid"][0]
                                and p["fav"][0] < 0.5 and p["near"][0])
        r["mitig_50"] = bool(float(r["mitigation_pct"]) <= 50.0)
        r["delta_surge_flag"] = bool(r["delta_surge"])
    # cascade
    by_type: dict[str, list[dict]] = {}
    for r in recs:
        by_type.setdefault(r["type"], []).append(r)
    for t in by_type:
        by_type[t] = sorted(by_type[t], key=lambda r: r["touch_time"])
    times = {t: np.asarray([r["touch_time"] for r in arr], dtype=np.int64)
             for t, arr in by_type.items()}
    for r in recs:
        r["prior_broken_near"] = cascade_count(r, by_type, times)
        r["cascade_safe"] = bool(r["prior_broken_near"] < 2)
    # ATR compression (job 2)
    for r in recs:
        i = int(r["touch_idx"])
        prev = atr[max(0, i - 50):i]
        r["atr_ratio"] = round(float(atr[i]) / max(float(np.median(prev)), 1e-9), 3) if len(prev) else 1.0
        r["atr_comp"] = bool(r["atr_ratio"] <= 1.25)
    # M15 mitigation context for the M5 arm
    if tf == "M5" and m15_zones:
        for r in recs:
            r["m15_mitig_50"] = False
            best = None
            for z in m15_zones.get(r["type"], []):
                if z["origin_time"] > r["touch_time"]:
                    break
                if z["touch_time"] > r["touch_time"]:
                    continue
                if r["touch_time"] - z["origin_time"] > 2 * 86400:
                    continue
                ov = min(r["high"], z["high"]) - max(r["low"], z["low"])
                if ov <= 0:
                    continue
                frac = ov / max(min(r["high"] - r["low"], z["high"] - z["low"]), 1e-9)
                if frac >= 0.5 and (best is None or z["touch_time"] > best["touch_time"]):
                    best = z
            if best is not None:
                r["m15_mitig_50"] = bool(float(best["mitigation_pct"]) <= 50.0)
    else:
        for r in recs:
            r["m15_mitig_50"] = False


# ---------------------------------------------------------------------------
# HGB helpers
# ---------------------------------------------------------------------------
def X_y(recs: list[dict]):
    X = np.asarray([models.feature_row(r) for r in recs], dtype=np.float64)
    y = np.asarray([bool(r["bounce_2_atr"]) for r in recs], dtype=bool)
    return X, y


def hgb_fit(X, y, seed=42):
    from sklearn.ensemble import HistGradientBoostingClassifier
    m = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=25,
        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=int(seed))
    m.fit(X, y)
    return m


def wf_scores(recs: list[dict], folds: int = 5, seed: int = 42) -> dict:
    """Expanding-window OOS probabilities + per-fold train thresholds."""
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    X, y = X_y(ordered)
    n = len(ordered)
    edges = np.linspace(0, n, folds + 2).astype(int)
    scores = np.full(n, np.nan)
    thr = {q: np.full(n, np.nan) for q in (0.70, 0.80, 0.85, 0.90, 0.95)}
    fold_rows = []
    for f in range(1, folds + 1):
        te = np.arange(edges[f], edges[f + 1])
        tr = np.arange(0, edges[f])
        m = hgb_fit(X[tr], y[tr], seed + f)
        p_tr = m.predict_proba(X[tr])[:, 1]
        p_te = m.predict_proba(X[te])[:, 1]
        scores[te] = p_te
        for q in thr:
            thr[q][te] = float(np.quantile(p_tr, q))
        fold_rows.append({"fold": f, "train": int(len(tr)), "test": int(len(te)),
                          "test_start_utc": utc_iso(ordered[te[0]]["touch_time"]),
                          "test_end_utc": utc_iso(ordered[te[-1]]["touch_time"]),
                          "base_bounce": rate_stats(y[te])})
    from sklearn.metrics import roc_auc_score
    mask = ~np.isnan(scores)
    auc = float(roc_auc_score(y[mask], scores[mask]))
    return {"recs": ordered, "X": X, "y": y, "scores": scores, "thr": thr,
            "fold_rows": fold_rows, "auc": round(auc, 4), "mask": mask}


def dev_hold_hgb(recs: list[dict], dev_frac: float = 0.6, seed: int = 42) -> dict:
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    X, y = X_y(ordered)
    cut = int(len(ordered) * dev_frac)
    dev = ordered[:cut]
    hold = ordered[cut:]
    Xd, Xh = X[:cut], X[cut:]
    yd, yh = y[:cut], y[cut:]
    # dev OOF via 3-fold expanding window (first block only used for training)
    dev_scores = np.full(len(dev), np.nan)
    edges = np.linspace(0, len(dev), 5).astype(int)
    for f in range(1, 4):
        tr = np.arange(0, edges[f])
        te = np.arange(edges[f], edges[f + 1])
        m = hgb_fit(Xd[tr], yd[tr], seed + f)
        dev_scores[te] = m.predict_proba(Xd[te])[:, 1]
    m_dev = hgb_fit(Xd, yd, seed + 17)
    hold_scores = m_dev.predict_proba(Xh)[:, 1]
    p80 = float(np.quantile(dev_scores[~np.isnan(dev_scores)], 0.80))
    from sklearn.metrics import roc_auc_score
    hold_auc = float(roc_auc_score(yh, hold_scores))
    return {"recs": ordered, "X": X, "y": y, "cut": cut,
            "dev": dev, "hold": hold, "Xd": Xd, "Xh": Xh, "yd": yd, "yh": yh,
            "dev_scores": dev_scores, "hold_scores": hold_scores,
            "p80": p80, "hold_auc": round(hold_auc, 4), "model": m_dev}


# ---------------------------------------------------------------------------
# job 1 - ablation + unified gate
# ---------------------------------------------------------------------------
def gate_lift(block: list[dict], mask: np.ndarray, base_mask: np.ndarray) -> dict:
    sel = [r for r, m in zip(block, mask) if m]
    base = [r for r, m in zip(block, base_mask) if m]
    return {
        "n": len(sel),
        "coverage_pct": round(100.0 * len(sel) / max(1, len(block)), 1),
        "precision": rate_stats([r["bounce_2_atr"] for r in sel]),
        "lift_vs_base": rate_cmp(sel, base, label="gate_vs_hgb"),
    }


def job1_ablation(pack: dict, tf: str, signals_available: list[str]) -> dict:
    recs = pack["recs"]
    cut = pack["cut"]
    dev, hold = recs[:cut], recs[cut:]
    dev_scores, hold_scores = pack["dev_scores"], pack["hold_scores"]
    p80 = pack["p80"]
    dev_mask = ~np.isnan(dev_scores)
    dev_hgb = dev_scores >= p80
    hold_hgb = hold_scores >= p80

    def sig_mask(block, key):
        return np.asarray([bool(r.get(_sig_field(key), False)) for r in block])

    dev_base = dev_hgb & dev_mask
    out = {"tf": tf, "dev_n": len(dev), "hold_n": len(hold),
           "dev_hgb_n": int(dev_base.sum()), "hold_hgb_n": int(hold_hgb.sum()),
           "dev_base_precision": rate_stats([r["bounce_2_atr"] for r, m in zip(dev, dev_base) if m]),
           "hold_base_precision": rate_stats([r["bounce_2_atr"] for r, m in zip(hold, hold_hgb) if m]),
           "dev_score_cut_p80": round(p80, 4), "hold_auc": pack["hold_auc"],
           "signals": {}, "greedy_order": [], "greedy_dev": [], "greedy_hold": []}
    dev_base_rate = out["dev_base_precision"]["pct"]
    for key in signals_available:
        field = _sig_field(key)
        m_dev = dev_base & sig_mask(dev, key)
        m_hold = hold_hgb & sig_mask(hold, key)
        gl_dev = gate_lift(dev, m_dev, dev_base)
        gl_hold = gate_lift(hold, m_hold, hold_hgb)
        out["signals"][key] = {"dev": gl_dev, "hold": gl_hold}

    # greedy forward selection on dev
    chosen = []
    cur = dev_base.copy()
    cur_rate = dev_base_rate
    remaining = [k for k in signals_available if out["signals"][k]["dev"]["n"] >= 30]
    while remaining:
        best, best_rate, best_mask = None, cur_rate, None
        for key in remaining:
            m = cur & sig_mask(dev, key)
            if int(m.sum()) < 30:
                continue
            rate = 100.0 * float(np.mean([r["bounce_2_atr"] for r, mm in zip(dev, m) if mm]))
            if rate > best_rate + 0.01:
                best, best_rate, best_mask = key, rate, m
        if best is None:
            break
        chosen.append(best)
        cur, cur_rate = best_mask, best_rate
        remaining.remove(best)
        out["greedy_dev"].append({"step": len(chosen), "signal": best,
                                  "n": int(cur.sum()),
                                  "precision": rate_stats([r["bounce_2_atr"] for r, mm in zip(dev, cur) if mm])})
        # holdout counterpart
        mh = hold_hgb.copy()
        for k in chosen:
            mh = mh & sig_mask(hold, k)
        out["greedy_hold"].append({"step": len(chosen), "signal": best,
                                   "n": int(mh.sum()),
                                   "precision": rate_stats([r["bounce_2_atr"] for r, mm in zip(hold, mh) if mm])})
    out["greedy_order"] = chosen

    # drop-one on dev from the chosen set
    drop = {}
    for k in chosen:
        others = [x for x in chosen if x != k]
        m = dev_base.copy()
        for x in others:
            m = m & sig_mask(dev, x)
        drop[k] = gate_lift(dev, m, dev_base)
    out["drop_one_dev"] = drop

    # short, non-redundant gate (chosen from the dev drop-one evidence)
    short = ["FAKEY_3BAR", "CASCADE_SAFE"] if tf == "M5" else ["CASCADE_SAFE", "SNAP_1"]
    md = dev_base.copy()
    mh = hold_hgb.copy()
    for k in short:
        md = md & sig_mask(dev, k)
        mh = mh & sig_mask(hold, k)
    out["short_gate"] = {
        "conditions": short,
        "dev": gate_lift(dev, md, dev_base),
        "hold": gate_lift(hold, mh, hold_hgb),
    }
    entry = ["FAKEY_3BAR", "CASCADE_SAFE"] if tf == "M5" else ["CASCADE_SAFE"]
    me = dev_base.copy()
    mhe = hold_hgb.copy()
    for k in entry:
        me = me & sig_mask(dev, k)
        mhe = mhe & sig_mask(hold, k)
    out["entry_gate"] = {"conditions": entry,
                         "dev": gate_lift(dev, me, dev_base),
                         "hold": gate_lift(hold, mhe, hold_hgb)}
    return out


def _sig_field(key: str) -> str:
    return {
        "FAKEY_3BAR": "confirm_touch", "PIN_FAV": "pin_fav", "SNAP_1": "snap_1",
        "DELTA_SURGE": "delta_surge_flag", "CASCADE_SAFE": "cascade_safe",
        "STUCK_SAFE": "not_stuck_1", "MITIG_50": "mitig_50",
        "M15_MITIG_50": "m15_mitig_50", "HGB": "hgb_top20",
    }.get(key, key)


# ---------------------------------------------------------------------------
# job 2 - negative filters
# ---------------------------------------------------------------------------
def job2_negative(recs: list[dict], tf: str) -> dict:
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    oos_cut = int(len(ordered) * 0.6)
    oos = ordered[oos_cut:]
    out = {"tf": tf, "n": len(ordered), "oos_n": len(oos), "filters": {}}

    valid = [r for r in ordered if r["tl_valid"]]
    valid_oos = [r for r in sorted(valid, key=lambda r: r["touch_time"])[int(len(valid) * 0.6):]]
    for r in valid:
        r["tl_swept"] = r["tl_group"] == "TL_SWEPT"
    out["filters"]["TL_SWEPT"] = {
        "definition": "close beyond the causal trendline by >0.1xATR",
        "n_valid": len(valid), "valid_pct": round(100.0 * len(valid) / len(ordered), 1),
        "n_swept": int(sum(1 for r in valid if r["tl_group"] == "TL_SWEPT")),
        "swept_share_pct": round(100.0 * sum(1 for r in valid if r["tl_group"] == "TL_SWEPT") / max(1, len(valid)), 1),
        "full": rate_cmp([r for r in valid if r["tl_group"] == "TL_SWEPT"],
                         [r for r in valid if r["tl_group"] != "TL_SWEPT"], label="swept_vs_not"),
        "oos": rate_cmp([r for r in valid_oos if r["tl_group"] == "TL_SWEPT"],
                        [r for r in valid_oos if r["tl_group"] != "TL_SWEPT"], label="swept_vs_not"),
        "walk_forward": wf_flag(valid, "tl_swept"),
    }
    for r in valid:
        r["tl_swept"] = r["tl_group"] == "TL_SWEPT"
    out["filters"]["ATR_COMPRESSION"] = {
        "definition": "ATR(14) at touch <= 1.25x median of the prior 50 bars",
        "n_comp": int(sum(1 for r in ordered if r["atr_comp"])),
        "share_pct": round(100.0 * sum(1 for r in ordered if r["atr_comp"]) / len(ordered), 1),
        "full": rate_cmp([r for r in ordered if r["atr_comp"]],
                         [r for r in ordered if not r["atr_comp"]], label="comp_vs_not"),
        "oos": rate_cmp([r for r in oos if r["atr_comp"]],
                        [r for r in oos if not r["atr_comp"]], label="comp_vs_not"),
        "walk_forward": wf_flag(ordered, "atr_comp"),
    }
    return out


# ---------------------------------------------------------------------------
# job 3 - net expectancy + Monte Carlo
# ---------------------------------------------------------------------------
def cohort_trades(recs: list[dict], mask: np.ndarray, atr_map: dict) -> list[float]:
    out = []
    for r, m in zip(recs, mask):
        if not m or r.get("_path") is None:
            continue
        sim = b5.simulate_path(r["_path"])
        cost = COST_USD / max(float(r["atr"]), 1e-9)
        out.append(float(sim["full_pnl"]) - cost)
    return out


def mc_stats(trades: list[float], rounds: int = MC_ROUNDS, seed: int = MC_SEED) -> dict:
    if not trades:
        return {"n": 0}
    v = np.asarray(trades, dtype=np.float64)
    rng = np.random.default_rng(seed)
    means, wins, pfs, dds = [], [], [], []
    n = len(v)
    for _ in range(rounds):
        s = rng.choice(v, size=n, replace=True)
        means.append(float(s.mean()))
        wins.append(float((s > 0).mean()))
        gp = float(s[s > 0].sum())
        gl = float(-s[s < 0].sum())
        pfs.append(gp / gl if gl > 0 else float("nan"))
        eq = np.cumsum(s)
        peak = np.maximum.accumulate(eq)
        dds.append(float(np.max(peak - eq)))
    def q(a, p):
        arr = np.asarray([x for x in a if x == x], dtype=np.float64)
        return round(float(np.percentile(arr, p)), 4) if len(arr) else None
    return {
        "n": n, "mean_trade_atr": round(float(v.mean()), 4),
        "net_win_rate": round(100.0 * float((v > 0).mean()), 1),
        "mc_mean": q(means, 50), "mc_mean_p5": q(means, 5), "mc_mean_p95": q(means, 95),
        "mc_win_median": round(100.0 * q(wins, 50), 1) if q(wins, 50) is not None else None,
        "mc_pf_median": q(pfs, 50), "mc_pf_p5": q(pfs, 5),
        "mc_maxdd_median": q(dds, 50), "mc_maxdd_p95": q(dds, 95),
        "total_atr": round(float(v.sum()), 2),
    }


def job3_expectancy(pack: dict, tf: str, j1: dict) -> dict:
    recs = pack["recs"]
    cut = pack["cut"]
    hold = recs[cut:]
    hold_scores = pack["hold_scores"]
    p80 = pack["p80"]
    hgb = hold_scores >= p80
    hold_idx = np.arange(len(hold))
    for r, i in zip(hold, hold_idx):
        r["hgb_top20"] = bool(hold_scores[i] >= p80)
        r["trigger"] = bool(r["confirm_touch"])
        r["negatives_clear"] = bool(
            not r.get("tl_swept", False) and r.get("cascade_safe", True)
            and not r.get("stuck_1", False)
            and (r.get("atr_comp", True) if tf == "M15" else True))
    baseline = np.ones(len(hold), dtype=bool)
    trig = np.asarray([r["trigger"] for r in hold])
    neg = np.asarray([r["negatives_clear"] for r in hold])
    cohorts = {
        "BASELINE_ALL": cohort_trades(hold, baseline, {}),
        "HGB_TOP20": cohort_trades(hold, hgb, {}),
        "HGB_TOP20_TRIGGER": cohort_trades(hold, hgb & trig, {}),
        "HGB_TOP20_NEG": cohort_trades(hold, hgb & neg, {}),
        "HGB_TOP20_TRIGGER_NEG": cohort_trades(hold, hgb & trig & neg, {}),
    }
    out = {"tf": tf, "holdout_n": len(hold),
           "cost": {"spread_usd": SPREAD_USD, "slippage_usd": SLIPPAGE_USD,
                    "total_usd": COST_USD,
                    "note": "cost per trade converted to ATR at the touch"},
           "cohorts": {}}
    for k, tr in cohorts.items():
        out["cohorts"][k] = {"n_trades": len(tr), **mc_stats(tr)}
        # deterministic (non-MC) too
        if tr:
            v = np.asarray(tr)
            gp = float(v[v > 0].sum())
            gl = float(-v[v < 0].sum())
            eq = np.cumsum(v)
            out["cohorts"][k].update({
                "net_win_rate_all": round(100.0 * float((v > 0).mean()), 1),
                "net_expectancy_atr": round(float(v.mean()), 4),
                "net_pf": round(gp / gl, 3) if gl > 0 else None,
                "max_drawdown_atr": round(float(np.max(np.maximum.accumulate(eq) - eq)), 2),
            })
    return out


# ---------------------------------------------------------------------------
# job 5 - accuracy deep-dive
# ---------------------------------------------------------------------------
def precision_at(block: list[dict], scores: np.ndarray, thr: float) -> dict:
    m = np.asarray(scores) >= thr
    sel = [r for r, mm in zip(block, m) if mm]
    return {"n": len(sel), "precision": rate_stats([r["bounce_2_atr"] for r in sel]),
            "coverage_pct": round(100.0 * len(sel) / max(1, len(block)), 1)}


def job5_accuracy(recs: list[dict], wf: dict, tf: str) -> dict:
    ordered = wf["recs"]
    scores, thr, y = wf["scores"], wf["thr"], wf["y"]
    mask = ~np.isnan(scores)
    idx = np.flatnonzero(mask)
    block = [ordered[i] for i in idx]
    s = scores[idx]
    yv = y[idx]
    base = rate_stats(yv)
    span_days = (ordered[-1]["touch_time"] - ordered[0]["touch_time"]) / 86400.0
    rows = []
    for q in (0.70, 0.80, 0.85, 0.90, 0.95):
        m = s >= thr[q][idx]
        sel = [r for r, mm in zip(block, m) if mm]
        rows.append({
            "top_pct": int(round((1 - q) * 100)),
            "threshold_mean": round(float(np.nanmean(thr[q][idx])), 4),
            "n": len(sel),
            "coverage_pct": round(100.0 * len(sel) / len(block), 1),
            "precision": rate_stats([r["bounce_2_atr"] for r in sel]),
            "lift_pp": round(rate_stats([r["bounce_2_atr"] for r in sel])["pct"] - base["pct"], 1)
            if sel else None,
            "zones_per_week": round(len(sel) / max(span_days / 7.0, 1e-9), 1),
        })
    # false positives inside top 20%
    top = s >= thr[0.80][idx]
    tp = [r for r, mm, yy in zip(block, top, yv) if mm and yy]
    fp = [r for r, mm, yy in zip(block, top, yv) if mm and not yy]
    def share(rows_, fn):
        return round(100.0 * sum(1 for r in rows_ if fn(r)) / max(1, len(rows_)), 1)
    def mean(rows_, fn):
        return round(float(np.mean([fn(r) for r in rows_])), 3) if rows_ else None
    fp_table = []
    feats = [
        ("trend_aligned", lambda r: (r["type"] == "DEMAND" and r["trend"] > 0) or (r["type"] == "SUPPLY" and r["trend"] < 0)),
        ("delta_surge", lambda r: bool(r["delta_surge"])),
        ("confirm_touch", lambda r: bool(r["confirm_touch"])),
        ("pin_fav", lambda r: bool(r["pin_fav"])),
        ("cascade_2plus", lambda r: not r["cascade_safe"]),
        ("stuck_1", lambda r: bool(r["stuck_1"])),
        ("is_demand", lambda r: r["type"] == "DEMAND"),
        ("session_ny_NY", lambda r: r["session_ny"] == "NY"),
        ("session_ny_ASIA", lambda r: r["session_ny"] == "ASIA"),
        ("vol_high", lambda r: r["vol_regime"] == "HIGH"),
        ("approach_fast", lambda r: bool(r["approach_fast"])),
    ]
    for name, fn in feats:
        fp_table.append({"feature": name, "tp_pct": share(tp, fn), "fp_pct": share(fp, fn),
                         "diff_pp": round(share(fp, fn) - share(tp, fn), 1)})
    nums = [("mitigation_pct", lambda r: float(r["mitigation_pct"])),
            ("rel_atr", lambda r: float(r["rel_atr"])),
            ("bar_range_atr", lambda r: float(r["bar_range_atr"])),
            ("width_atr", lambda r: float(r["width_atr"])),
            ("atr", lambda r: float(r["atr"])),
            ("reject_atr", lambda r: float(r["reject_atr"]))]
    for name, fn in nums:
        fp_table.append({"feature": name, "tp_mean": mean(tp, fn), "fp_mean": mean(fp, fn),
                         "diff": round((mean(fp, fn) or 0) - (mean(tp, fn) or 0), 3)})
    # hour-of-day distribution (UTC)
    def hour_bucket(r):
        hh = int(r["utc_hour"])
        return f"{hh // 4 * 4:02d}-{hh // 4 * 4 + 3:02d}"
    fp_table.append({"feature": "top_hour_bucket_FP", "value": max(
        ((b, share(fp, lambda r: hour_bucket(r) == b)) for b in
         {hour_bucket(r) for r in fp}), key=lambda x: x[1])[0] if fp else None})

    # ensemble HGB + MLP
    ens = {"available": False}
    try:
        import torch  # noqa: F401
        X = wf["X"]
        edges = np.linspace(0, len(ordered), 7).astype(int)
        mlp_scores = np.full(len(ordered), np.nan)
        for f in range(1, 6):
            tr = np.arange(0, edges[f])
            te = np.arange(edges[f], edges[f + 1])
            _, p_te = models._fit_mlp(X[tr], y[tr].astype(float), X[te], seed=42 + f,
                                      epochs=250, patience=30)
            mlp_scores[te] = p_te
        mm = ~np.isnan(mlp_scores)
        both = mm & mask
        from sklearn.metrics import roc_auc_score

        def pct_rank(a):
            r = np.argsort(np.argsort(a))
            return 100.0 * r / max(1, len(a) - 1)
        h = pct_rank(scores[both])
        ml = pct_rank(mlp_scores[both])
        comb = 0.65 * h + 0.35 * ml
        yb = y[both]
        ens = {
            "available": True, "n": int(both.sum()),
            "auc_hgb": round(float(roc_auc_score(yb, scores[both])), 4),
            "auc_mlp": round(float(roc_auc_score(yb, mlp_scores[both])), 4),
            "auc_ensemble": round(float(roc_auc_score(yb, comb)), 4),
            "precision_top10_hgb": rate_stats(yb[h >= 90]),
            "precision_top10_mlp": rate_stats(yb[ml >= 90]),
            "precision_top10_ens": rate_stats(yb[comb >= 90]),
            "precision_top20_hgb": rate_stats(yb[h >= 80]),
            "precision_top20_ens": rate_stats(yb[comb >= 80]),
            "auc_diff_vs_hgb": paired_bootstrap_auc(yb, comb, scores[both]),
        }
    except Exception as exc:
        ens = {"available": False, "reason": str(exc)}
    return {"tf": tf, "n_oos": len(block), "base": base,
            "span_days": round(span_days, 1), "threshold_sweep": rows,
            "false_positive_analysis": {"n_tp": len(tp), "n_fp": len(fp),
                                        "fp_rate_pct": round(100.0 * len(fp) / max(1, len(fp) + len(tp)), 1),
                                        "table": fp_table},
            "ensemble": ens}


def paired_bootstrap_auc(y, s1, s2, n_boot=1000, seed=7):
    from sklearn.metrics import roc_auc_score
    y = np.asarray(y, dtype=int)
    s1 = np.asarray(s1, dtype=np.float64)
    s2 = np.asarray(s2, dtype=np.float64)
    n = len(y)
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y[idx])) < 2:
            continue
        diffs.append(roc_auc_score(y[idx], s1[idx]) - roc_auc_score(y[idx], s2[idx]))
    d = np.asarray(diffs)
    return {"auc_diff": round(float(np.mean(d)), 4),
            "ci_lo": round(float(np.percentile(d, 2.5)), 4),
            "ci_hi": round(float(np.percentile(d, 97.5)), 4),
            "p_value": round(float(2 * min((d <= 0).mean(), (d >= 0).mean())), 4)}


# ---------------------------------------------------------------------------
# job 6 - new signals
# ---------------------------------------------------------------------------
def load_htf_zones():
    out = {}
    for tf, bars, hz, ma in (("H1", 20000, 24, 500), ("H4", 10000, 12, 200)):
        df = core.load_csv(tf, bars)
        atr = core.compute_atr(df, 14)
        recs = core.scan_touches(df, atr, horizon=hz, max_age=ma)
        log(f"  {tf}: {len(df)} bars -> {len(recs)} zones")
        out[tf] = recs
    return out


def annotate_nested(recs: list[dict], htf: dict) -> dict:
    stats = {}
    for tf, zones in htf.items():
        by_type = {}
        for z in zones:
            by_type.setdefault(z["type"], []).append(z)
        for t in by_type:
            by_type[t].sort(key=lambda z: z["origin_time"])
        stats[tf] = 0
        for r in recs:
            r[f"nested_{tf.lower()}"] = False
            best = None
            for z in by_type.get(r["type"], []):
                if z["origin_time"] > r["touch_time"]:
                    break
                if r["touch_time"] - z["origin_time"] > 4 * 86400:
                    continue
                ov = min(r["high"], z["high"]) - max(r["low"], z["low"])
                if ov <= 0:
                    continue
                frac = ov / max(min(r["high"] - r["low"], z["high"] - z["low"]), 1e-9)
                if frac >= 0.5 and (best is None or z["origin_time"] > best["origin_time"]):
                    best = z
            if best is not None:
                r[f"nested_{tf.lower()}"] = True
                stats[tf] += 1
    return stats


def prior_period_levels(df: pd.DataFrame) -> dict:
    t = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    day = t // 86400
    g = pd.DataFrame({"d": day, "h": h, "l": l}).groupby("d").agg(dh=("h", "max"), dl=("l", "min"))
    keys = g.index.to_numpy()
    pos = np.searchsorted(keys, day, side="left") - 1
    safe = np.clip(pos, 0, len(keys) - 1)
    pdh = np.where(pos >= 0, g["dh"].to_numpy()[safe], np.nan)
    pdl = np.where(pos >= 0, g["dl"].to_numpy()[safe], np.nan)
    # ISO week (Mon-based) from UTC dates
    dates = pd.to_datetime(t, unit="s", utc=True)
    week = (dates.year * 100 + dates.isocalendar().week.to_numpy()).astype(np.int64)
    gw = pd.DataFrame({"w": week, "h": h, "l": l}).groupby("w").agg(wh=("h", "max"), wl=("l", "min"))
    wkeys = gw.index.to_numpy()
    wpos = np.searchsorted(wkeys, week, side="left") - 1
    wsafe = np.clip(wpos, 0, len(wkeys) - 1)
    pwh = np.where(wpos >= 0, gw["wh"].to_numpy()[wsafe], np.nan)
    pwl = np.where(wpos >= 0, gw["wl"].to_numpy()[wsafe], np.nan)
    return {"pdh": pdh, "pdl": pdl, "pwh": pwh, "pwl": pwl}


def annotate_sweeps(df, recs):
    lv = prior_period_levels(df)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    for r in recs:
        k = int(r["origin_idx"])
        dem = r["type"] == "DEMAND"
        r["pd_sweep_rec"] = False
        r["pw_sweep_rec"] = False
        r["pd_side"] = None
        r["pw_side"] = None
        pdl, pdh = lv["pdl"][k], lv["pdh"][k]
        pwl, pwh = lv["pwl"][k], lv["pwh"][k]
        if dem and pdl == pdl and l[k] < pdl and c[k] > pdl:
            r["pd_sweep_rec"] = True
            r["pd_side"] = "PDL"
        if (not dem) and pdh == pdh and h[k] > pdh and c[k] < pdh:
            r["pd_sweep_rec"] = True
            r["pd_side"] = "PDH"
        if dem and pwl == pwl and l[k] < pwl and c[k] > pwl:
            r["pw_sweep_rec"] = True
            r["pw_side"] = "PWL"
        if (not dem) and pwh == pwh and h[k] > pwh and c[k] < pwh:
            r["pw_sweep_rec"] = True
            r["pw_side"] = "PWH"


def annotate_volume_profile(df, recs, lookback=500, bins=80):
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64)
    for r in recs:
        i = int(r["touch_idx"])
        lo = max(0, i - lookback)
        p = c[lo:i]
        vv = v[lo:i]
        r["poc_in"] = False
        r["hvn_in"] = False
        r["lvn_zone"] = False
        if len(p) < 100:
            continue
        pmin, pmax = float(p.min()), float(p.max())
        if pmax - pmin <= 1e-9:
            continue
        hist, edges = np.histogram(p, bins=bins, range=(pmin, pmax), weights=vv)
        centers = 0.5 * (edges[:-1] + edges[1:])
        poc = float(centers[int(np.argmax(hist))])
        hvn_thr = 0.70 * float(hist.max())
        hvn = centers[hist >= hvn_thr]
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        bin_idx = int(np.clip((mid - pmin) / (pmax - pmin) * bins, 0, bins - 1))
        r["poc_in"] = bool(zlo <= poc <= zhi)
        r["hvn_in"] = bool(np.any((hvn >= zlo) & (hvn <= zhi)))
        r["lvn_zone"] = bool(hist[bin_idx] <= 0.30 * float(np.median(hist[hist > 0])))
        r["vp_zone_volume_share"] = round(float(hist[bin_idx] / max(hist.sum(), 1e-9)), 5)


def analyse_new_signals(recs: list[dict], tf: str, nested_stats: dict) -> dict:
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    cut = int(len(ordered) * 0.6)
    oos = ordered[cut:]
    out = {"tf": tf, "n": len(ordered), "oos_n": len(oos)}

    def block(flag, label):
        return {
            "full": rate_cmp([r for r in ordered if r[flag]], [r for r in ordered if not r[flag]], label=label),
            "oos": rate_cmp([r for r in oos if r[flag]], [r for r in oos if not r[flag]], label=label),
            "walk_forward": wf_flag(ordered, flag),
            "n_flag": int(sum(1 for r in ordered if r[flag])),
        }

    out["nested"] = {}
    for htf in ("h1", "h4"):
        flag = f"nested_{htf}"
        out["nested"][htf] = block(flag, f"nested_{htf}")
    out["pd_sweep"] = block("pd_sweep_rec", "pd_sweep_reclaim")
    out["pw_sweep"] = block("pw_sweep_rec", "pw_sweep_reclaim")
    out["poc"] = block("poc_in", "poc_in_zone")
    out["hvn"] = block("hvn_in", "hvn_in_zone")
    out["lvn"] = block("lvn_zone", "lvn_zone")
    # London fix windows
    for r in recs:
        ts = pd.Timestamp(int(r["touch_time"]), unit="s", tz="UTC")
        mins = ts.hour * 60 + ts.minute
        r["london_fix"] = bool(abs(mins - 630) <= 30 or abs(mins - 900) <= 30)
    out["london_fix"] = block("london_fix", "london_fix_pm30")
    return out


# ---------------------------------------------------------------------------
# job 4 - artifacts + LLM dataset
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm แบบ Zone-Only "
    "(ห้ามแนะนำ Entry, SL, TP, RR หรือขนาดไม้). "
    "ประเมินคุณภาพโซน DEMAND/SUPPLY จาก 4 กลุ่มข้อมูล: "
    "(1) pre_zone_score = hgb_prob_2atr (ความน่าจะเป็นที่ราคาจะวิ่ง ≥2×ATR ก่อนถูกปิดทะลุโซน), "
    "DXY S/R projection ที่แปลงเป็นราคาทอง, และ mitigation %; "
    "(2) live_touch = Δ SURGE / Δ FLIP2 / Absorption, ชนิดการเข้าโซน (SPIKE/CREEP/NORMAL), sweep, reject; "
    "(3) context = session, volatility regime, ICT confluence; "
    "(4) zone = โครงสร้างโซนและสถานะ. "
    "กติกา: ถ้า trigger=WAIT หรือ band=LOW ให้ตอบได้ไม่เกิน WATCH. "
    'ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}'
)


def verdict_v3(r: dict) -> tuple[str, str]:
    if bool(r["bounce_2_atr"]) and not bool(r["broke"]):
        return "STRONG", f"โซน {r['type']} เด้งแรง ≥2×ATR (MFE {r['mfe_atr']:.1f}×ATR) ก่อนถูกปิดทะลุ"
    if float(r.get("mfe_atr", 0.0)) >= 1.0 and not bool(r["broke"]):
        return "WATCH", f"โซน {r['type']} เด้งปานกลาง {r['mfe_atr']:.1f}×ATR ยังไม่ถึง 2×ATR"
    if bool(r["broke"]):
        return "WEAK", f"โซน {r['type']} ถูกปิดทะลุโซน (MFE {r['mfe_atr']:.1f}×ATR)"
    return "WEAK", f"โซน {r['type']} เด้งอ่อน {r['mfe_atr']:.1f}×ATR"


def status_v3(r: dict) -> str:
    m = float(r["mitigation_pct"])
    if r["age_hours"] <= 6 and m <= 25:
        return "FRESH"
    if m <= 50:
        return "TESTED"
    if m <= 75:
        return "MITIGATED"
    return "WEAKENED"


def build_payload(r: dict, tf: str, prob: float, pct: float, p80: float) -> dict:
    verdict, note = verdict_v3(r)
    band = "HIGH" if prob >= p80 else ("MED" if prob >= 0.5 * p80 else "LOW")
    trigger = "FIRE" if (bool(r["delta_surge"]) and not bool(r["approach_fast"])) else "WAIT"
    return {
        "schema_version": "3.0", "symbol": "XAUUSDm", "tf": tf,
        "as_of_utc": utc_iso(int(r["touch_time"])),
        "zone": {
            "type": r["type"], "sub_type": r["sub_type"],
            "low": float(r["low"]), "high": float(r["high"]),
            "width_atr": float(min(3.0, max(0.05, r["width_atr"]))),
            "age_hours": float(max(0.0, r["age_hours"])),
            "mitigation_pct": float(min(100.0, max(0.0, r["mitigation_pct"]))),
            "status": status_v3(r),
            "bias": "BULLISH" if int(r["trend"]) > 0 else ("BEARISH" if int(r["trend"]) < 0 else "RANGING"),
            "aligned": (r["type"] == "DEMAND" and int(r["trend"]) > 0)
                       or (r["type"] == "SUPPLY" and int(r["trend"]) < 0),
        },
        "pre_zone_score": {
            "hgb_prob_2atr": round(float(prob), 4),
            "hgb_prob_pctile": round(float(pct), 1),
            "hgb_threshold_p80": round(float(p80), 4),
            "band": band,
            "dxy_sr_proj": {"available": False, "match": None, "dist_atr": None,
                            "beta": None, "corr": None},
            "mitigation_ok": bool(float(r["mitigation_pct"]) <= 50.0),
        },
        "live_touch": {
            "delta_surge": bool(r["delta_surge"]), "delta_flip2": bool(r["delta_flip2"]),
            "delta_absorption": bool(r["delta_absorption"]),
            "approach": "SPIKE" if r["approach_fast"] else ("CREEP" if r["approach_slow"] else "NORMAL"),
            "bar_range_atr": float(r["bar_range_atr"]), "approach_net3": float(r["approach_net3"]),
            "sweep": bool(r["sweep"]), "reject_atr": float(r["reject_atr"]), "trigger": trigger,
        },
        "context": {
            "session_ny": r["session_ny"], "vol_regime": r["vol_regime"],
            "atr": float(r["atr"]), "rel_atr": float(r["rel_atr"]), "trend": int(r["trend"]),
            "ict": {"ob": bool(r.get("ict_ob")), "ote": bool(r.get("ict_ote")),
                    "ifvg": bool(r.get("ict_ifvg")), "wyckoff": bool(r.get("ict_wyckoff"))},
        },
        "label": {"verdict": verdict, "note": note,
                  "bounce_2_atr": bool(r["bounce_2_atr"]), "bounce_2r": bool(r["bounce_2r"]),
                  "mfe_atr": float(r["mfe_atr"]), "mfe_r": float(r["mfe_r"]),
                  "broke": bool(r["broke"])},
    }


def validate_payload(p, schema) -> list[str]:
    errs = []
    def walk(node, sch, path):
        t = sch.get("type")
        if t is not None:
            types = t if isinstance(t, list) else [t]
            ok = False
            for tt in types:
                if tt == "object" and isinstance(node, dict): ok = True
                elif tt == "array" and isinstance(node, list): ok = True
                elif tt == "boolean" and isinstance(node, bool): ok = True
                elif tt == "integer" and isinstance(node, int) and not isinstance(node, bool): ok = True
                elif tt == "number" and isinstance(node, (int, float)) and not isinstance(node, bool): ok = True
                elif tt == "string" and isinstance(node, str): ok = True
                elif tt == "null" and node is None: ok = True
            if not ok:
                errs.append(f"{path}: expected {t}, got {type(node).__name__}")
                return
        if "const" in sch and node != sch["const"]:
            errs.append(f"{path}: const mismatch")
        if "enum" in sch and node not in sch["enum"]:
            errs.append(f"{path}: {node!r} not in enum")
        if isinstance(node, (int, float)) and not isinstance(node, bool):
            if "minimum" in sch and node < sch["minimum"]: errs.append(f"{path}: < min")
            if "maximum" in sch and node > sch["maximum"]: errs.append(f"{path}: > max")
        if isinstance(node, dict):
            props = sch.get("properties", {})
            for req in sch.get("required", []):
                if req not in node: errs.append(f"{path}: missing '{req}'")
            if sch.get("additionalProperties") is False:
                extra = set(node) - set(props)
                if extra: errs.append(f"{path}: extra {sorted(extra)}")
            for k, v in node.items():
                if k in props: walk(v, props[k], f"{path}.{k}")
    walk(p, schema, "$")
    return errs


def job4_artifacts(payload: dict, tf_data: dict, wf_by_tf: dict):
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    from sklearn import __version__ as skl_version
    import joblib

    schema = json.loads((HUB / "phase2" / "llm_schema" / "zone_llm_v3.schema.json").read_text(encoding="utf-8"))
    art_meta = {}
    for tf, (df, atr, recs) in tf_data.items():
        ordered = sorted(recs, key=lambda r: r["touch_time"])
        X, y = X_y(ordered)
        model = hgb_fit(X, y, seed=42)
        wf = wf_by_tf[tf]
        meta = {
            "model": "HistGradientBoostingClassifier",
            "target": "bounce_2_atr",
            "tf": tf,
            "features": models.FEATURES,
            "n_train": len(ordered),
            "train_start_utc": utc_iso(ordered[0]["touch_time"]),
            "train_end_utc": utc_iso(ordered[-1]["touch_time"]),
            "base_rate": round(float(y.mean()), 4),
            "walk_forward_auc": wf["auc"],
            "sklearn_version": skl_version,
            "params": {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 15,
                       "min_samples_leaf": 25, "l2_regularization": 1.0, "seed": 42},
            "created_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            "notes": "trained on all available CSV history; OOS metrics come from the 5-fold "
                     "expanding walk-forward, not from this full fit",
        }
        bundle = {"model": model, "metadata": meta}
        path = ARTIFACTS / f"hgb_bounce_2atr_{tf.lower()}.joblib"
        joblib.dump(bundle, path, compress=3)
        art_meta[tf] = {"path": path.name, "bytes": path.stat().st_size, **meta}
    (ARTIFACTS / "hgb_features_schema.json").write_text(json.dumps({
        "schema_version": "1.0",
        "features": models.FEATURES,
        "n_features": len(models.FEATURES),
        "target": "bounce_2_atr",
        "feature_row": "hub.models.feature_row (same order)",
        "models": {tf: {"file": f"hgb_bounce_2atr_{tf.lower()}.joblib"} for tf in tf_data},
        "notes": "DXY/ICT fields are already encoded inside the 26 features; "
                 "dxy_sr_proj is not a feature",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- LLM JSONL 80/20 chronological on records with OOF probs ----
    all_lines = {"train": [], "test": []}
    llm_meta = {"per_tf": {}}
    for tf in ("M5", "M15"):
        wf = wf_by_tf[tf]
        ordered = wf["recs"]
        scores = wf["scores"]
        mask = ~np.isnan(scores)
        rows = [r for r, m in zip(ordered, mask) if m]
        sc = scores[mask]
        p80 = float(np.quantile(sc, 0.80))
        order = np.argsort(sc)
        ranks = np.empty(len(sc), dtype=np.float64)
        ranks[order] = np.arange(len(sc))
        pct = 100.0 * ranks / max(1, len(sc) - 1)
        cut = int(len(rows) * 0.8)
        split = {"train": list(zip(rows[:cut], sc[:cut], pct[:cut])),
                 "test": list(zip(rows[cut:], sc[cut:], pct[cut:]))}
        stats = {}
        for part in ("train", "test"):
            bad = 0
            for r, prob, pc in split[part]:
                p = build_payload(r, tf, prob, pc, p80)
                errs = validate_payload(p, schema)
                if errs:
                    bad += 1
                    if bad <= 3:
                        log(f"    [schema] {tf} {part}: {errs[:3]}")
                    continue
                msgs = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(p, ensure_ascii=False, separators=(",", ":"))},
                    {"role": "assistant", "content": json.dumps(
                        {"verdict": p["label"]["verdict"], "note": p["label"]["note"]},
                        ensure_ascii=False)},
                ]
                all_lines[part].append(json.dumps(msgs, ensure_ascii=False))
            stats[part] = {"n": len(split[part]) - bad, "schema_errors": bad,
                           "p80": round(p80, 4)}
        llm_meta["per_tf"][tf] = stats
    for part in ("train", "test"):
        fn = ARTIFACTS / f"zone_llm_{part}_v3.jsonl"
        fn.write_text("\n".join(all_lines[part]) + "\n", encoding="utf-8")
        llm_meta[part] = {"file": fn.name, "n": len(all_lines[part]),
                          "bytes": fn.stat().st_size}
    return {"models": art_meta, "llm": llm_meta}


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ensemble", action="store_true")
    args = ap.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    log("loading M5/M15 + building signals ...")
    df5, atr5, recs5 = build_records("M5")
    df15, atr15, recs15 = build_records("M15")
    # M15 zones for the M5 mitigation context
    m15_by_type = {}
    for r in recs15:
        m15_by_type.setdefault(r["type"], []).append(r)
    for t in m15_by_type:
        m15_by_type[t].sort(key=lambda r: r["origin_time"])
    annotate_all(df5, atr5, recs5, "M5", m15_zones=m15_by_type)
    annotate_all(df15, atr15, recs15, "M15")
    for r in recs5:
        r["not_stuck_1"] = not r["stuck_1"]
    for r in recs15:
        r["not_stuck_1"] = not r["stuck_1"]
    log("  signals ready")

    payload = {"phase": 3, "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
               "data": {}, "jobs": {}}

    # ---------------- job 1 ----------------
    log("job 1: ablation + unified gate ...")
    packs = {}
    job1 = {}
    for tf, recs in (("M5", recs5), ("M15", recs15)):
        pack = dev_hold_hgb(recs)
        packs[tf] = pack
        sig = ["FAKEY_3BAR", "PIN_FAV", "SNAP_1", "DELTA_SURGE",
               "CASCADE_SAFE", "STUCK_SAFE", "MITIG_50"]
        if tf == "M5":
            sig.append("M15_MITIG_50")
        job1[tf] = job1_ablation(pack, tf, sig)
        job1[tf]["dxy_sr_proj"] = {"available": False,
                                   "reason": "no DXYm history overlaps the CSV 2024-09..2025-09 window"}
        log(f"  {tf}: dev HGB n={job1[tf]['dev_hgb_n']} hold n={job1[tf]['hold_hgb_n']} "
            f"greedy={job1[tf]['greedy_order']}")
    payload["jobs"]["job1_ablation"] = job1

    # ---------------- job 2 ----------------
    log("job 2: negative filters ...")
    payload["jobs"]["job2_negative"] = {
        "M5": job2_negative(recs5, "M5"), "M15": job2_negative(recs15, "M15")}

    # ---------------- job 3 ----------------
    log("job 3: net expectancy + Monte Carlo ...")
    payload["jobs"]["job3_expectancy"] = {
        "M5": job3_expectancy(packs["M5"], "M5", job1["M5"]),
        "M15": job3_expectancy(packs["M15"], "M15", job1["M15"]),
    }

    # ---------------- job 5 (needs WF; also supplies probs for job 4) ----------------
    log("job 5: accuracy deep-dive ...")
    wf_by_tf = {}
    job5 = {}
    for tf, recs in (("M5", recs5), ("M15", recs15)):
        wf = wf_scores(recs, folds=5)
        wf_by_tf[tf] = wf
        job5[tf] = job5_accuracy(recs, wf, tf)
        if args.skip_ensemble:
            job5[tf]["ensemble"] = {"available": False, "reason": "skipped"}
        log(f"  {tf}: WF AUC={wf['auc']} top20={job5[tf]['threshold_sweep'][1]['precision']['pct']}%")
    payload["jobs"]["job5_accuracy"] = job5

    # ---------------- job 6 ----------------
    log("job 6: new high-accuracy signals ...")
    htf = load_htf_zones()
    nested5 = annotate_nested(recs5, htf)
    nested15 = annotate_nested(recs15, htf)
    annotate_sweeps(df5, recs5)
    annotate_sweeps(df15, recs15)
    annotate_volume_profile(df5, recs5)
    annotate_volume_profile(df15, recs15)
    payload["jobs"]["job6_new_signals"] = {
        "M5": {**analyse_new_signals(recs5, "M5", nested5), "nested_counts": nested5},
        "M15": {**analyse_new_signals(recs15, "M15", nested15), "nested_counts": nested15},
    }
    log(f"  job6 done; nested M5={nested5}")

    # ---------------- job 4 ----------------
    log("job 4: artifacts + LLM dataset ...")
    payload["jobs"]["job4_artifacts"] = job4_artifacts(
        payload, {"M5": (df5, atr5, recs5), "M15": (df15, atr15, recs15)}, wf_by_tf)
    log(f"  artifacts: {payload['jobs']['job4_artifacts']['models']}")

    # ---------------- evidence tables ----------------
    (RESULTS / "phase3_summary.json").write_text(
        json.dumps(sanitize(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"wrote {RESULTS / 'phase3_summary.json'}")
    rows = []
    for tf, res in payload["jobs"]["job5_accuracy"].items():
        for x in res["threshold_sweep"]:
            rows.append({"tf": tf, "top_pct": x["top_pct"], "n": x["n"],
                         "coverage_pct": x["coverage_pct"],
                         "precision_pct": x["precision"]["pct"],
                         "lift_pp": x["lift_pp"]})
    pd.DataFrame(rows).to_csv(CSVOUT / "phase3_job5_threshold_sweep.csv", index=False)

    rows = []
    for tf, res in payload["jobs"]["job6_new_signals"].items():
        for key in ("nested", "pd_sweep", "pw_sweep", "poc", "hvn", "lvn", "london_fix"):
            v = res[key]
            items = v.items() if key == "nested" else [("all", v)]
            for name, b in items:
                if not b.get("n_flag"):
                    continue
                fy = b["full"]["yes"]
                oy = b["oos"]["yes"]
                if not fy.get("n") or not oy.get("n"):
                    continue
                rows.append({"tf": tf, "signal": f"{key}.{name}", "n_flag": b["n_flag"],
                             "full_pct": fy["pct"],
                             "oos_pct": oy["pct"],
                             "lift_oos_pp": (b["oos"]["diff"].get("diff_pp") if b["oos"].get("diff") else None)})
    pd.DataFrame(rows).to_csv(CSVOUT / "phase3_job6_new_signals.csv", index=False)

    rows = []
    for tf, res in payload["jobs"]["job1_ablation"].items():
        for k, v in res["signals"].items():
            rows.append({"tf": tf, "signal": k, "dev_n": v["dev"]["n"],
                         "dev_precision": v["dev"]["precision"]["pct"],
                         "dev_lift_pp": (v["dev"]["lift_vs_base"].get("diff", {}) or {}).get("diff_pp"),
                         "hold_n": v["hold"]["n"],
                         "hold_precision": v["hold"]["precision"]["pct"],
                         "hold_lift_pp": (v["hold"]["lift_vs_base"].get("diff", {}) or {}).get("diff_pp")})
    pd.DataFrame(rows).to_csv(CSVOUT / "phase3_job1_ablation.csv", index=False)

    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
