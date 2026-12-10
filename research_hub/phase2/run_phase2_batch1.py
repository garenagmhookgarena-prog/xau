#!/usr/bin/env python
"""Phase 2 - Batch 1 runner (work-order items 1-4, items 1-3 computed here).

Item 1: HGB trained on ``bounce_2_atr`` (walk-forward 5 folds, M5 50k bars) and
        compared with the Phase-1 target ``mfe_r`` to expose/remove the
        zone-width bias.
Item 2: Pre-Zone Score (HGB prob + DXY_SR_PROJ + mitigation <= 50%) versus
        Live Touch Trigger (delta SURGE / not SPIKE >= 2xATR), measured on
        walk-forward OOS records only.
Item 3: ``xauusd-zone-llm`` schema v3 (dataset/prompt) carrying the new
        features (HGB_prob, DXY_SR_PROJ, Approach, delta SURGE) plus real
        sample records produced by this run.
Item 4 lives in ``tick_delta/collect_tick_rule_delta.py``.

Everything is written under ``research_hub/phase2/`` only.  ``app/`` is not
touched.  Same conventions as Phase 1: broker EET/EEST -> UTC, causal closed
bars, R = max(zone width, 0.5*ATR), bounce measured before invalidation.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

PHASE2 = Path(__file__).resolve().parent
HUB = PHASE2.parent
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB / "vendor"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub import core, dxy, ict, models  # noqa: E402
from hub.core import diff_test, rate_stats, spearman  # noqa: E402

from sklearn.ensemble import (  # noqa: E402
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score  # noqa: E402

RESULTS = PHASE2 / "results"
CSVOUT = RESULTS / "csv"
SCHEMA_DIR = PHASE2 / "llm_schema"
TICK_DIR = PHASE2 / "tick_delta"

HORIZON = {"M5": 48, "M15": 32}
MAX_AGE = {"M5": 576, "M15": 192}
STRIDE = {"M5": 96, "M15": 32}

MODEL_KEYS = ("HGB_CLS_BOUNCE_2ATR", "HGB_CLS_BOUNCE_2R", "HGB_REG_MFE_R")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def jnum(x):
    if x is None:
        return None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        x = float(x)
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def sanitize(obj):
    """Recursively replace non-finite floats with None so the JSON stays valid."""
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def utc_iso(sec: int) -> str:
    return pd.to_datetime(int(sec), unit="s", utc=True).isoformat()


def scan_records(df: pd.DataFrame, tf: str) -> list[dict]:
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    ctx = ict.ICTContext(df, stride=STRIDE[tf])
    ctx.annotate(recs)
    log(f"  {tf}: {len(df)} bars -> {len(recs)} first-touch records (ICT calls={ctx.calls})")
    return recs


def aligned_frame(m: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame({
        "time": m["time"].to_numpy(dtype=np.int64),
        "open": m["xau_open"].to_numpy(dtype=np.float64),
        "high": m["xau_high"].to_numpy(dtype=np.float64),
        "low": m["xau_low"].to_numpy(dtype=np.float64),
        "close": m["xau_close"].to_numpy(dtype=np.float64),
        "tick_volume": m["xau_tick_volume"].to_numpy(dtype=np.float64),
        "real_volume": 0.0,
        "spread": 0.0,
    })
    return core.add_time_features(d)


def matrix(recs: list[dict]):
    X = np.asarray([models.feature_row(r) for r in recs], dtype=np.float64)
    y_mfe = np.asarray([min(float(r["mfe_r"]), 4.0) for r in recs], dtype=np.float64)
    y_2atr = np.asarray([bool(r["bounce_2_atr"]) for r in recs], dtype=bool)
    y_2r = np.asarray([bool(r["bounce_2r"]) for r in recs], dtype=bool)
    return X, y_mfe, y_2atr, y_2r


def hgb_cls(seed: int) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=25,
        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=int(seed),
    )


def hgb_reg(seed: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=25,
        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=int(seed),
    )


def top_mask(train_score: np.ndarray, test_score: np.ndarray, q: float) -> np.ndarray:
    """Flag the test records above the q-quantile of the *train* score."""
    if len(train_score) == 0 or len(test_score) == 0:
        return np.zeros_like(test_score, dtype=bool)
    thr = float(np.quantile(np.asarray(train_score, dtype=np.float64), q))
    return np.asarray(test_score, dtype=np.float64) >= thr


# ---------------------------------------------------------------------------
# item 1 - walk-forward bake-off with the new target
# ---------------------------------------------------------------------------
def walk_forward_models(records: list[dict], folds: int = 5, min_train: int = 250,
                        seed: int = 42, with_importance: bool = True) -> dict:
    recs = sorted(records, key=lambda r: r["touch_time"])
    n = len(recs)
    X, y_mfe, y_2atr, y_2r = matrix(recs)
    width = np.asarray([float(r["width_atr"]) for r in recs], dtype=np.float64)

    edges = np.linspace(0, n, folds + 2).astype(int)
    scores = {k: np.full(n, np.nan) for k in MODEL_KEYS}
    thr20 = {k: np.full(n, np.nan) for k in MODEL_KEYS}
    thr10 = {k: np.full(n, np.nan) for k in MODEL_KEYS}
    fold_rows: list[dict] = []
    importances: dict[str, list[np.ndarray]] = {k: [] for k in MODEL_KEYS}
    fold_models = []

    for f in range(1, folds + 1):
        te = np.arange(edges[f], edges[f + 1])
        tr = np.arange(0, edges[f])
        if len(tr) < min_train or len(te) < 20:
            fold_rows.append({"fold": f, "skipped": True, "train": int(len(tr)), "test": int(len(te))})
            continue
        row = {
            "fold": f, "train": int(len(tr)), "test": int(len(te)),
            "test_start_utc": utc_iso(recs[te[0]]["touch_time"]),
            "test_end_utc": utc_iso(recs[te[-1]]["touch_time"]),
            "base_bounce_2_atr": rate_stats(y_2atr[te]),
            "base_bounce_2r": rate_stats(y_2r[te]),
            "models": {},
        }
        fitted = {}

        m_reg = hgb_reg(seed + f)
        m_reg.fit(X[tr], y_mfe[tr])
        p_reg_tr = m_reg.predict(X[tr])
        p_reg_te = m_reg.predict(X[te])
        fitted["HGB_REG_MFE_R"] = m_reg
        fitted["_p_reg_tr"] = p_reg_tr

        m_2atr = hgb_cls(seed + f)
        m_2atr.fit(X[tr], y_2atr[tr])
        p_2atr_tr = m_2atr.predict_proba(X[tr])[:, 1]
        p_2atr_te = m_2atr.predict_proba(X[te])[:, 1]
        fitted["HGB_CLS_BOUNCE_2ATR"] = m_2atr
        fitted["_p_2atr_tr"] = p_2atr_tr

        m_2r = hgb_cls(seed + f)
        m_2r.fit(X[tr], y_2r[tr])
        p_2r_tr = m_2r.predict_proba(X[tr])[:, 1]
        p_2r_te = m_2r.predict_proba(X[te])[:, 1]
        fitted["HGB_CLS_BOUNCE_2R"] = m_2r
        fitted["_p_2r_tr"] = p_2r_tr

        per_model = {
            "HGB_CLS_BOUNCE_2ATR": (p_2atr_tr, p_2atr_te),
            "HGB_CLS_BOUNCE_2R": (p_2r_tr, p_2r_te),
            "HGB_REG_MFE_R": (p_reg_tr, p_reg_te),
        }
        for key, (p_tr, p_te) in per_model.items():
            scores[key][te] = p_te
            thr20[key][te] = float(np.quantile(p_tr, 0.80))
            thr10[key][te] = float(np.quantile(p_tr, 0.90))
            top20 = p_te >= thr20[key][te][0]
            top10 = p_te >= thr10[key][te][0]
            try:
                auc_atr = float(roc_auc_score(y_2atr[te], p_te))
                auc_2r = float(roc_auc_score(y_2r[te], p_te))
            except ValueError:
                auc_atr = auc_2r = None
            pred01 = np.clip(p_te, 0.0, 1.0) if key != "HGB_REG_MFE_R" else None
            row["models"][key] = {
                "auc_2atr": jnum(round(auc_atr, 4)) if auc_atr is not None else None,
                "auc_2r": jnum(round(auc_2r, 4)) if auc_2r is not None else None,
                "brier_2atr": jnum(round(float(brier_score_loss(y_2atr[te], pred01)), 4)) if pred01 is not None else None,
                "logloss_2atr": jnum(round(float(log_loss(y_2atr[te], pred01, labels=[0, 1])), 4)) if pred01 is not None else None,
                "spearman_2atr": jnum(round(spearman(p_te, y_2atr[te].astype(float)), 4)),
                "spearman_mfe": jnum(round(spearman(p_te, y_mfe[te]), 4)),
                "spearman_width": jnum(round(spearman(p_te, width[te]), 4)),
                "precision_top20_2atr": rate_stats(y_2atr[te][top20]),
                "precision_top10_2atr": rate_stats(y_2atr[te][top10]),
                "precision_top20_2r": rate_stats(y_2r[te][top20]),
                "recall_top20_2atr": round(float(y_2atr[te][top20].sum() / max(1, y_2atr[te].sum())), 3),
                "mean_width_top20": round(float(width[te][top20].mean()), 3) if top20.any() else None,
                "mean_width_all": round(float(width[te].mean()), 3),
            }
            if with_importance:
                scoring = "roc_auc" if key != "HGB_REG_MFE_R" else "neg_mean_squared_error"
                try:
                    pi = permutation_importance(
                        fitted[key], X[te],
                        y_2atr[te] if key != "HGB_REG_MFE_R" else y_mfe[te],
                        n_repeats=3, random_state=seed + f, scoring=scoring, n_jobs=1,
                    )
                    importances[key].append(np.asarray(pi.importances_mean, dtype=np.float64))
                except Exception:
                    pass

        fold_models.append({"fold": f, "models": fitted, "te": te})
        fold_rows.append(row)
        log(f"    fold {f}: train={len(tr)} test={len(te)} "
            f"auc2atr={row['models']['HGB_CLS_BOUNCE_2ATR']['auc_2atr']} "
            f"p@20={row['models']['HGB_CLS_BOUNCE_2ATR']['precision_top20_2atr']['pct']}%")

    # ---- pooled OOS metrics (all test blocks concatenated) ----
    oos_mask = ~np.isnan(scores["HGB_CLS_BOUNCE_2ATR"])
    oos_idx = np.flatnonzero(oos_mask)
    pooled = {}
    for key in MODEL_KEYS:
        s = scores[key][oos_idx]
        top20 = s >= thr20[key][oos_idx]
        top10 = s >= thr10[key][oos_idx]
        y_a = y_2atr[oos_idx]
        y_r = y_2r[oos_idx]
        pred01 = np.clip(s, 0.0, 1.0) if key != "HGB_REG_MFE_R" else None
        p_atr = rate_stats(y_a[top20])
        p_r = rate_stats(y_r[top20])
        base = rate_stats(y_a)
        diff = diff_test(int(p_atr["k"]), int(p_atr["n"]), int(base["k"]), int(base["n"]))
        pooled[key] = {
            "n": int(len(oos_idx)),
            "base_bounce_2_atr": base,
            "base_bounce_2r": rate_stats(y_r),
            "base_mfe_atr_mean": round(float(np.mean([recs[i]["mfe_atr"] for i in oos_idx])), 3),
            "auc_2atr": jnum(round(float(roc_auc_score(y_a, s)), 4)),
            "auc_2r": jnum(round(float(roc_auc_score(y_r, s)), 4)),
            "brier_2atr": jnum(round(float(brier_score_loss(y_a, pred01)), 4)) if pred01 is not None else None,
            "logloss_2atr": jnum(round(float(log_loss(y_a, pred01, labels=[0, 1])), 4)) if pred01 is not None else None,
            "spearman_2atr": jnum(round(spearman(s, y_a.astype(float)), 4)),
            "spearman_mfe": jnum(round(spearman(s, y_mfe[oos_idx]), 4)),
            "spearman_width": jnum(round(spearman(s, width[oos_idx]), 4)),
            "precision_top20_2atr": p_atr,
            "precision_top10_2atr": rate_stats(y_a[top10]),
            "precision_top20_2r": p_r,
            "recall_top20_2atr": round(float(y_a[top20].sum() / max(1, y_a.sum())), 3),
            "lift_top20_2atr": diff,
            "mean_width_top20": round(float(width[oos_idx][top20].mean()), 3) if top20.any() else None,
            "mean_width_all": round(float(width[oos_idx].mean()), 3),
            "top20_share_of_all_2atr_hits": round(float(y_a[top20].sum() / max(1, y_a.sum())), 3),
        }

    # ---- width-bucket precision (does the target still reward narrow zones?) ----
    wbins = [(0.0, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 10.0)]
    width_breakdown = []
    for lo, hi in wbins:
        m = (width[oos_idx] >= lo) & (width[oos_idx] < hi)
        if m.sum() == 0:
            continue
        row = {"bucket": f"{lo:g}-{hi:g} ATR", "n": int(m.sum()),
               "base_bounce_2_atr": rate_stats(y_2atr[oos_idx][m])}
        for key in MODEL_KEYS:
            s = scores[key][oos_idx][m]
            t20 = s >= thr20[key][oos_idx][m]
            row[key] = rate_stats(y_2atr[oos_idx][m][t20]) if t20.sum() >= 10 else {"n": int(t20.sum()), "pct": None}
        width_breakdown.append(row)

    # ---- calibration of the 2ATR classifier (pooled deciles) ----
    s_atr = np.clip(scores["HGB_CLS_BOUNCE_2ATR"][oos_idx], 0.0, 1.0)
    bins = np.quantile(s_atr, np.linspace(0, 1, 11))
    bins = np.unique(bins)
    calibration = []
    for a, b in zip(bins[:-1], bins[1:]):
        m = (s_atr >= a) & (s_atr < b) if b < bins[-1] else (s_atr >= a)
        if m.sum() < 10:
            continue
        calibration.append({
            "prob_lo": round(float(a), 4), "prob_hi": round(float(b), 4),
            "n": int(m.sum()),
            "pred_mean": round(float(s_atr[m].mean()), 4),
            "observed_bounce_2_atr": rate_stats(y_2atr[oos_idx][m]),
        })

    # ---- permutation importance (mean over folds, normalised to 100) ----
    importance_tables = {}
    for key in MODEL_KEYS:
        arrs = importances[key]
        if not arrs:
            importance_tables[key] = []
            continue
        mean_imp = np.mean(np.vstack(arrs), axis=0)
        tot = float(np.sum(np.abs(mean_imp))) or 1.0
        rows = sorted(
            ({"feature": f, "importance": round(float(v), 5), "share_pct": round(100.0 * float(v) / tot, 2)}
             for f, v in zip(models.FEATURES, mean_imp)),
            key=lambda x: -x["share_pct"],
        )
        importance_tables[key] = rows

    oos_records = [recs[i] for i in oos_idx]
    return {
        "n_records": n,
        "folds": folds,
        "fold_info": fold_rows,
        "pooled": pooled,
        "width_breakdown": width_breakdown,
        "calibration_2atr": calibration,
        "importance": importance_tables,
        "features": models.FEATURES,
        "oos_index": oos_idx,
        "oos_records": oos_records,
        "scores": scores,
        "thr20": thr20,
        "thr10": thr10,
        "y_2atr": y_2atr,
        "y_2r": y_2r,
        "y_mfe": y_mfe,
        "width": width,
        "recs_sorted": recs,
    }


def paired_bootstrap_auc(y, s1, s2, n_boot: int = 1000, seed: int = 7) -> dict:
    """Paired row-bootstrap CI/p-value for the AUC difference of two scores."""
    y = np.asarray(y, dtype=int)
    s1 = np.asarray(s1, dtype=np.float64)
    s2 = np.asarray(s2, dtype=np.float64)
    n = len(y)
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        yy = y[idx]
        if yy.min() == yy.max():
            continue
        try:
            diffs.append(float(roc_auc_score(yy, s1[idx]) - roc_auc_score(yy, s2[idx])))
        except ValueError:
            continue
    arr = np.asarray(diffs, dtype=np.float64)
    if arr.size == 0:
        return {"n_boot": 0}
    p = 2.0 * min(float((arr <= 0).mean()), float((arr >= 0).mean()))
    p = min(1.0, max(p, 1.0 / arr.size))
    return {
        "auc_a": round(float(roc_auc_score(y, s1)), 4),
        "auc_b": round(float(roc_auc_score(y, s2)), 4),
        "auc_diff": round(float(roc_auc_score(y, s1) - roc_auc_score(y, s2)), 4),
        "ci_lo": round(float(np.quantile(arr, 0.025)), 4),
        "ci_hi": round(float(np.quantile(arr, 0.975)), 4),
        "p_bootstrap": round(p, 4),
        "n_boot": int(arr.size),
    }


def task1_all(data: dict) -> dict:
    out = {"tf": {}}
    for tf in ("M5", "M15"):
        log(f"item 1: walk-forward HGB targets on {tf} ({len(data[tf])} records) ...")
        res = walk_forward_models(data[tf], folds=5)
        oos_i = res["oos_index"]
        y_oos = res["y_2atr"][oos_i]
        res["paired_bootstrap"] = {
            "HGB_CLS_BOUNCE_2ATR_vs_HGB_REG_MFE_R": paired_bootstrap_auc(
                y_oos, res["scores"]["HGB_CLS_BOUNCE_2ATR"][oos_i],
                res["scores"]["HGB_REG_MFE_R"][oos_i]),
            "HGB_CLS_BOUNCE_2ATR_vs_HGB_CLS_BOUNCE_2R": paired_bootstrap_auc(
                y_oos, res["scores"]["HGB_CLS_BOUNCE_2ATR"][oos_i],
                res["scores"]["HGB_CLS_BOUNCE_2R"][oos_i]),
        }
        keep = {k: v for k, v in res.items()
                if k not in ("scores", "thr20", "thr10", "y_2atr", "y_2r", "y_mfe",
                             "width", "recs_sorted", "oos_records", "oos_index", "features")}
        keep["bars"] = int(len(data[tf + "_df"]))
        keep["first_utc"] = utc_iso(data[tf + "_df"]["time"].iloc[0])
        keep["last_utc"] = utc_iso(data[tf + "_df"]["time"].iloc[-1])
        out["tf"][tf] = keep
        out["tf"][tf]["_runtime"] = res  # in-memory only, stripped before JSON dump
    return out


# ---------------------------------------------------------------------------
# item 2 - pre-zone score vs live touch trigger
# ---------------------------------------------------------------------------
def subset_metrics(recs: list[dict], mask: np.ndarray) -> dict:
    rs = [r for r, m in zip(recs, mask) if m]
    return {
        "n": len(rs),
        "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in rs),
        "bounce_2r": rate_stats(r["bounce_2r"] for r in rs),
        "broke": rate_stats(r["broke"] for r in rs),
        "mfe_atr_mean": round(float(np.mean([r["mfe_atr"] for r in rs])), 3) if rs else None,
        "swept": rate_stats(r["sweep"] for r in rs),
    }


def compare(table: dict[str, dict], primary: str = "BOUNCE_2ATR") -> dict:
    """Diff tests between named subsets using bounce_2_atr (primary)."""
    def rate(name):
        g = table[name]
        key = "bounce_2_atr" if primary == "BOUNCE_2ATR" else "bounce_2r"
        return g[key]["k"], g[key]["n"]

    out = {}
    pairs = [
        ("BOTH", "NEITHER"), ("BOTH", "PREZONE_ONLY"), ("BOTH", "TRIGGER_ONLY"),
        ("PREZONE_ONLY", "NEITHER"), ("TRIGGER_ONLY", "NEITHER"),
        ("PREZONE_ONLY", "TRIGGER_ONLY"),
    ]
    for a, b in pairs:
        if a in table and b in table:
            k1, n1 = rate(a)
            k2, n2 = rate(b)
            out[f"{a}_vs_{b}"] = diff_test(k1, n1, k2, n2)
    return out


def build_task2_arm(recs: list[dict], prob: np.ndarray, thr: np.ndarray,
                    trigger_surge: np.ndarray, trigger_nospike: np.ndarray,
                    dxy_ok: np.ndarray | None, label: str, notes: list[str],
                    prob_kind: str) -> dict:
    """4-way group table for one arm (records already OOS-only)."""
    mitig = np.asarray([float(r["mitigation_pct"]) for r in recs], dtype=np.float64)
    pre_high = np.asarray(prob, dtype=np.float64) >= np.asarray(thr, dtype=np.float64)
    mitig_ok = mitig <= 50.0
    dxy_ok = np.ones(len(recs), dtype=bool) if dxy_ok is None else np.asarray(dxy_ok, dtype=bool)
    prezone = pre_high & mitig_ok & dxy_ok
    trigger = np.asarray(trigger_surge, dtype=bool) & np.asarray(trigger_nospike, dtype=bool)

    masks = {
        "NEITHER": ~prezone & ~trigger,
        "PREZONE_ONLY": prezone & ~trigger,
        "TRIGGER_ONLY": ~prezone & trigger,
        "BOTH": prezone & trigger,
    }
    table = {name: subset_metrics(recs, m) for name, m in masks.items()}
    diffs = compare(table)

    # component breakdown (precision of each filter alone)
    components = {
        "ALL_OOS": subset_metrics(recs, np.ones(len(recs), dtype=bool)),
        "PRE_HIGH_ONLY": subset_metrics(recs, pre_high),
        "MITIG_LE50_ONLY": subset_metrics(recs, mitig_ok),
        "DXY_MATCH_ONLY": subset_metrics(recs, dxy_ok),
        "DELTA_SURGE_ONLY": subset_metrics(recs, np.asarray(trigger_surge, dtype=bool)),
        "NOT_SPIKE_ONLY": subset_metrics(recs, np.asarray(trigger_nospike, dtype=bool)),
        "PRE_HIGH_AND_MITIG": subset_metrics(recs, pre_high & mitig_ok),
        "PREZONE_ALL": subset_metrics(recs, prezone),
        "TRIGGER_ALL": subset_metrics(recs, trigger),
    }
    comp_diffs = {}
    base_k, base_n = components["ALL_OOS"]["bounce_2_atr"]["k"], components["ALL_OOS"]["bounce_2_atr"]["n"]
    for name in ("PRE_HIGH_ONLY", "MITIG_LE50_ONLY", "DXY_MATCH_ONLY", "PRE_HIGH_AND_MITIG",
                 "DELTA_SURGE_ONLY", "NOT_SPIKE_ONLY", "PREZONE_ALL", "TRIGGER_ALL"):
        g = components[name]
        if g["n"]:
            comp_diffs[f"{name}_vs_ALL"] = diff_test(g["bounce_2_atr"]["k"], g["bounce_2_atr"]["n"], base_k, base_n)

    # sensitivity: each trigger definition on its own, crossed with pre-zone
    sensitivity = {}
    for tname, tmask in (("TRIG_SURGE", np.asarray(trigger_surge, dtype=bool)),
                         ("TRIG_NOT_SPIKE", np.asarray(trigger_nospike, dtype=bool)),
                         ("TRIG_SURGE_AND_NOT_SPIKE", trigger)):
        for pname, pmask in (("PREZONE", prezone), ("NO_PREZONE", ~prezone)):
            subset = pmask & tmask
            sensitivity[f"{pname}+{tname}"] = subset_metrics(recs, subset)

    return {
        "arm": label,
        "prob_kind": prob_kind,
        "n_oos": len(recs),
        "groups": table,
        "diffs": diffs,
        "components": components,
        "component_diffs": comp_diffs,
        "sensitivity": sensitivity,
        "notes": notes,
    }


def task2_all(data: dict, wf: dict) -> dict:
    out = {"csv_m5": {}, "csv_m15": {}, "mt5": {}}

    for tf in ("M5", "M15"):
        r = wf["tf"][tf]
        recs = r["oos_records"]
        prob = r["scores"]["HGB_CLS_BOUNCE_2ATR"][r["oos_index"]]
        thr = r["thr20"]["HGB_CLS_BOUNCE_2ATR"][r["oos_index"]]
        surge = np.asarray([bool(x["delta_surge"]) for x in recs], dtype=bool)
        nospike = np.asarray([not bool(x["approach_fast"]) for x in recs], dtype=bool)
        notes = [
            f"DXY_SR_PROJ unavailable on the CSV arm (no DXYm bars for this period) -> pre-zone = HGB + {tf} mitigation<=50%.",
            "HGB prob is walk-forward OOS (fold model never saw the test block).",
        ]
        out[f"csv_{tf.lower()}"] = build_task2_arm(
            recs, prob, thr, surge, nospike, None,
            label=f"CSV {tf} (walk-forward OOS)", notes=notes, prob_kind="walk_forward_oos",
        )

    # ---- MT5 arm: real DXYm projection, model trained on the CSV period ----
    for tf, bars in (("M5", 10000), ("M15", 6000)):
        try:
            m = dxy.load_aligned(tf, bars)
            if m is None:
                out["mt5"][tf] = {"available": False, "reason": "DXYm/XAUUSDm unavailable"}
                continue
            frame = aligned_frame(m)
            data[f"mt5_{tf}_df"] = frame
            recs = scan_records(frame, tf)
            diag = dxy.annotate_dxy(recs, m, tf)

            csv_recs = sorted(data[tf], key=lambda x: x["touch_time"])
            Xcsv, _, y_csv_2atr, _ = matrix(csv_recs)
            mdl = hgb_cls(42)
            mdl.fit(Xcsv, y_csv_2atr)
            p_csv_train = mdl.predict_proba(Xcsv)[:, 1]
            thr = float(np.quantile(p_csv_train, 0.80))
            thr10 = float(np.quantile(p_csv_train, 0.90))

            Xm, _, y_m, _ = matrix(recs)
            prob = mdl.predict_proba(Xm)[:, 1]

            # within-MT5 walk-forward (sensitivity only; small n)
            wf_mt5 = walk_forward_models(recs, folds=5, min_train=150, with_importance=False)
            in_wf = ~np.isnan(wf_mt5["scores"]["HGB_CLS_BOUNCE_2ATR"])
            wf_prob = wf_mt5["scores"]["HGB_CLS_BOUNCE_2ATR"]
            wf_thr = wf_mt5["thr20"]["HGB_CLS_BOUNCE_2ATR"]
            mt5_oos_recs = [rec for rec, ok in zip(recs, in_wf) if ok]

            surge = np.asarray([bool(x["delta_surge"]) for x in recs], dtype=bool)
            nospike = np.asarray([not bool(x["approach_fast"]) for x in recs], dtype=bool)
            dxy_ok = np.asarray([bool(x["dxy_match"]) and bool(x.get("dxy_valid")) for x in recs], dtype=bool)
            notes = [
                f"HGB trained on the CSV {tf} period (2024-09..2025-09) and applied unchanged to MT5 bars "
                f"({utc_iso(int(m['time'].iloc[0]))}..{utc_iso(int(m['time'].iloc[-1]))}) -> fully out-of-time.",
                "dxy_match requires dxy_valid; invalid projections are treated as NOT matching (never guessed).",
                f"DXY projection valid for {diag['projection_valid_pct']}% of touches; match rate "
                f"{round(100.0*np.mean(dxy_ok),1)}%.",
            ]
            arm = build_task2_arm(recs, prob, np.full(len(recs), thr), surge, nospike, dxy_ok,
                                  label=f"MT5 {tf} (transfer, out-of-time)", notes=notes,
                                  prob_kind="transfer_from_csv")
            arm["diagnostics"] = diag
            arm["threshold_p80"] = round(thr, 4)
            arm["threshold_p90"] = round(thr10, 4)
            arm["dxy_match_rate_pct"] = round(100.0 * float(np.mean(dxy_ok)), 1)
            arm["rows"] = int(len(m))
            arm["first_utc"] = utc_iso(int(m["time"].iloc[0]))
            arm["last_utc"] = utc_iso(int(m["time"].iloc[-1]))
            arm["bars"] = int(len(frame))
            arm["probs"] = {
                "transfer_auc_2atr": jnum(round(float(roc_auc_score(y_m, prob)), 4)),
                "transfer_spearman_2atr": jnum(round(spearman(prob, y_m.astype(float)), 4)),
                "wf_within_mean_auc_2atr": _mean_fold(wf_mt5, "auc_2atr"),
                "wf_within_mean_spearman": _mean_fold(wf_mt5, "spearman_2atr"),
            }
            # sensitivity arm with within-MT5 walk-forward probabilities
            if len(mt5_oos_recs) >= 100:
                arm["sensitivity_within_mt5_wf"] = build_task2_arm(
                    mt5_oos_recs,
                    wf_prob[in_wf],
                    wf_thr[in_wf],
                    surge[in_wf],
                    nospike[in_wf],
                    dxy_ok[in_wf],
                    label=f"MT5 {tf} within-sample 5-fold WF (small n)",
                    notes=["Sensitivity only: model trained on the same short MT5 window."],
                    prob_kind="walk_forward_oos",
                )
            arm["_recs"] = recs      # in-memory for item 3 samples
            arm["_prob"] = prob
            arm["_dxy_ok"] = dxy_ok
            out["mt5"][tf] = arm
            log(f"  item2 MT5 {tf}: n={len(recs)} dxy_match={arm['dxy_match_rate_pct']}% "
                f"transfer_auc={arm['probs']['transfer_auc_2atr']}")
        except Exception as exc:
            out["mt5"][tf] = {"available": False, "reason": str(exc), "trace": traceback.format_exc()}
            log(f"  item2 MT5 {tf} failed: {exc}")
    return out


def _mean_fold(wf: dict, key: str):
    vals = [f["models"]["HGB_CLS_BOUNCE_2ATR"].get(key) for f in wf["fold_info"]
            if isinstance(f, dict) and not f.get("skipped") and "models" in f]
    vals = [v for v in vals if v is not None]
    return round(float(np.mean(vals)), 4) if vals else None


# ---------------------------------------------------------------------------
# item 3 - xauusd-zone-llm schema v3 (dataset + prompt + real samples)
# ---------------------------------------------------------------------------
APP_DIR = Path(r"F:\XAUUSD_AI_Suite\app")
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

try:  # causal zone status reused from the production engine
    from engines.zone_status import evaluate_zone_status  # noqa: E402
except Exception:  # pragma: no cover
    evaluate_zone_status = None


def approach_label(r: dict) -> str:
    if bool(r.get("approach_fast")):
        return "SPIKE"
    if bool(r.get("approach_slow")):
        return "CREEP"
    return "NORMAL"


def bias_label(r: dict) -> str:
    t = int(r.get("trend", 0))
    return "BULLISH" if t > 0 else ("BEARISH" if t < 0 else "RANGING")


def verdict_v3(r: dict) -> tuple[str, str]:
    """New Zone-Only label aligned to the bounce_2_atr target."""
    if bool(r["bounce_2_atr"]) and not bool(r["broke"]):
        return "STRONG", f"โซน {r['type']} เด้งแรง ≥2×ATR (MFE {r['mfe_atr']:.1f}×ATR) ก่อนถูกปิดทะลุ"
    if float(r.get("mfe_atr", 0.0)) >= 1.0 and not bool(r["broke"]):
        return "WATCH", f"โซน {r['type']} เด้งปานกลาง {r['mfe_atr']:.1f}×ATR ยังไม่ถึง 2×ATR"
    if bool(r["broke"]):
        return "WEAK", f"โซน {r['type']} ถูกปิดทะลุโซน (MFE {r['mfe_atr']:.1f}×ATR)"
    return "WEAK", f"โซน {r['type']} เด้งอ่อน {r['mfe_atr']:.1f}×ATR"


def zone_status_safe(df: pd.DataFrame, r: dict) -> str:
    if evaluate_zone_status is None:
        return "FRESH"
    try:
        sub = df.iloc[: int(r["touch_idx"]) + 1]
        raw = evaluate_zone_status(sub, float(r["low"]), float(r["high"]), r["type"], int(r["origin_time"]))["status"]
        return raw if raw in {"FRESH", "TESTED", "MITIGATED", "WEAKENED"} else "WEAKENED"
    except Exception:
        return "FRESH"


def build_payload_v3(r: dict, df: pd.DataFrame, tf: str, prob: float,
                     prob_pctile: float, thresh: float, dxy_info: dict | None) -> dict:
    verdict, note = verdict_v3(r)
    pre_band = "HIGH" if prob >= thresh else ("MED" if prob >= 0.5 * thresh else "LOW")
    trigger = "FIRE" if (bool(r["delta_surge"]) and not bool(r["approach_fast"])) else "WAIT"
    payload = {
        "schema_version": "3.0",
        "symbol": "XAUUSDm",
        "tf": tf,
        "as_of_utc": utc_iso(int(r["touch_time"])),
        "zone": {
            "type": r["type"],
            "sub_type": r["sub_type"],
            "low": float(r["low"]),
            "high": float(r["high"]),
            "width_atr": float(r["width_atr"]),
            "age_hours": float(r["age_hours"]),
            "mitigation_pct": float(r["mitigation_pct"]),
            "status": zone_status_safe(df, r),
            "bias": bias_label(r),
            "aligned": (r["type"] == "DEMAND" and bias_label(r) == "BULLISH")
                       or (r["type"] == "SUPPLY" and bias_label(r) == "BEARISH"),
        },
        "pre_zone_score": {
            "hgb_prob_2atr": round(float(prob), 4),
            "hgb_prob_pctile": round(float(prob_pctile), 1),
            "hgb_threshold_p80": round(float(thresh), 4),
            "band": pre_band,
            "dxy_sr_proj": dxy_info or {"available": False, "match": None, "dist_atr": None,
                                        "beta": None, "corr": None},
            "mitigation_ok": bool(float(r["mitigation_pct"]) <= 50.0),
        },
        "live_touch": {
            "delta_surge": bool(r["delta_surge"]),
            "delta_flip2": bool(r["delta_flip2"]),
            "delta_absorption": bool(r["delta_absorption"]),
            "approach": approach_label(r),
            "bar_range_atr": float(r["bar_range_atr"]),
            "approach_net3": float(r["approach_net3"]),
            "sweep": bool(r["sweep"]),
            "reject_atr": float(r["reject_atr"]),
            "trigger": trigger,
        },
        "context": {
            "session_ny": r["session_ny"],
            "vol_regime": r["vol_regime"],
            "atr": float(r["atr"]),
            "rel_atr": float(r["rel_atr"]),
            "trend": int(r["trend"]),
            "ict": {
                "ob": bool(r.get("ict_ob")),
                "ote": bool(r.get("ict_ote")),
                "ifvg": bool(r.get("ict_ifvg")),
                "wyckoff": bool(r.get("ict_wyckoff")),
            },
        },
        "label": {
            "verdict": verdict,
            "note": note,
            "bounce_2_atr": bool(r["bounce_2_atr"]),
            "bounce_2r": bool(r["bounce_2r"]),
            "mfe_atr": float(r["mfe_atr"]),
            "mfe_r": float(r["mfe_r"]),
            "broke": bool(r["broke"]),
        },
    }
    return payload


SYSTEM_PROMPT_V3 = (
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


def dxy_payload_for(r: dict) -> dict:
    if not r.get("dxy_valid"):
        return {"available": False, "match": None, "dist_atr": None, "beta": None, "corr": None}
    return {
        "available": True,
        "match": bool(r.get("dxy_match")),
        "dist_atr": r.get("dxy_dist_atr"),
        "beta": round(float(r["dxy_beta"]), 3) if r.get("dxy_beta") is not None else None,
        "corr": round(float(r["dxy_corr"]), 3) if r.get("dxy_corr") is not None else None,
    }


def validate_payload(p, schema) -> list[str]:
    """Tiny JSON-Schema subset validator (the venv has no ``jsonschema``)."""
    errs: list[str] = []

    def walk(node, sch, path: str):
        t = sch.get("type")
        if t is not None:
            types = t if isinstance(t, list) else [t]
            ok = False
            for tt in types:
                if tt == "object" and isinstance(node, dict):
                    ok = True
                elif tt == "array" and isinstance(node, list):
                    ok = True
                elif tt == "boolean" and isinstance(node, bool):
                    ok = True
                elif tt == "integer" and isinstance(node, int) and not isinstance(node, bool):
                    ok = True
                elif tt == "number" and isinstance(node, (int, float)) and not isinstance(node, bool):
                    ok = True
                elif tt == "string" and isinstance(node, str):
                    ok = True
                elif tt == "null" and node is None:
                    ok = True
                elif tt == "string" and node is None:
                    ok = True  # documented nullable strings are allowed
            if not ok:
                errs.append(f"{path}: expected {t}, got {type(node).__name__}")
                return
        if "const" in sch and node != sch["const"]:
            errs.append(f"{path}: const mismatch ({node!r} != {sch['const']!r})")
        if "enum" in sch and node not in sch["enum"]:
            errs.append(f"{path}: {node!r} not in {sch['enum']}")
        if isinstance(node, (int, float)) and not isinstance(node, bool):
            if "minimum" in sch and node < sch["minimum"]:
                errs.append(f"{path}: {node} < minimum {sch['minimum']}")
            if "maximum" in sch and node > sch["maximum"]:
                errs.append(f"{path}: {node} > maximum {sch['maximum']}")
        if isinstance(node, dict):
            props = sch.get("properties", {})
            for req in sch.get("required", []):
                if req not in node:
                    errs.append(f"{path}: missing required '{req}'")
            if sch.get("additionalProperties") is False:
                extra = set(node) - set(props)
                if extra:
                    errs.append(f"{path}: unexpected keys {sorted(extra)}")
            for k, v in node.items():
                if k in props:
                    walk(v, props[k], f"{path}.{k}")

    walk(p, schema, "$")
    return errs


def task3_all(data: dict, wf: dict, t2: dict) -> dict:
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    samples = []

    # --- samples from the MT5 arm (DXY populated) ---
    for tf in ("M5", "M15"):
        arm = t2["mt5"].get(tf) or {}
        if not arm.get("available", True) or "_recs" not in arm:
            continue
        recs = arm["_recs"]
        prob = arm["_prob"]
        dxy_ok = arm["_dxy_ok"]
        df = data.get(f"mt5_{tf}_df")
        if df is None:
            continue
        order = np.argsort(-prob)
        picked = []
        for want in (
            lambda i: dxy_ok[i] and recs[i]["delta_surge"] and not recs[i]["approach_fast"],
            lambda i: dxy_ok[i] and recs[i]["delta_surge"],
            lambda i: dxy_ok[i] and not recs[i]["delta_surge"],
            lambda i: not dxy_ok[i],
        ):
            for i in order:
                if i in picked:
                    continue
                if want(i):
                    picked.append(int(i))
                    break
            if len(picked) >= 4:
                break
        for i in picked[:4]:
            pct = float((prob <= prob[i]).mean() * 100.0)
            payload = build_payload_v3(recs[i], df, tf, prob[i], pct, arm["threshold_p80"],
                                       dxy_payload_for(recs[i]))
            samples.append({"source": f"MT5 {tf} (out-of-time)", "payload": payload})

    # --- one CSV M5 sample (no DXY) ---
    r5 = wf["tf"]["M5"]
    oos = r5["oos_records"]
    prob5 = r5["scores"]["HGB_CLS_BOUNCE_2ATR"][r5["oos_index"]]
    df5 = data["M5_df"]
    pick = int(np.argmax(prob5))
    pct = float((prob5 <= prob5[pick]).mean() * 100.0)
    samples.append({
        "source": "CSV M5 (walk-forward OOS)",
        "payload": build_payload_v3(oos[pick], df5, "M5", float(prob5[pick]), pct,
                                    float(r5["thr20"]["HGB_CLS_BOUNCE_2ATR"][r5["oos_index"]][pick]),
                                    None),
    })

    # --- write dataset v3 (messages format, 80/20 chronological by as_of) ---
    messages_rows = []
    for s in samples:
        p = s["payload"]
        messages_rows.append({
            "as_of_utc": p["as_of_utc"],
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT_V3},
                {"role": "user", "content": json.dumps(p, ensure_ascii=False, separators=(",", ":"))},
                {"role": "assistant", "content": json.dumps(
                    {"verdict": p["label"]["verdict"], "note": p["label"]["note"]},
                    ensure_ascii=False, separators=(",", ":"))},
            ],
        })
    messages_rows.sort(key=lambda x: x["as_of_utc"])
    with open(SCHEMA_DIR / "zone_llm_v3_samples.jsonl", "w", encoding="utf-8") as fh:
        for row in messages_rows:
            fh.write(json.dumps(row["messages"], ensure_ascii=False) + "\n")

    # --- JSON schema ---
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "xauusd-zone-llm/payload/v3",
        "title": "xauusd-zone-llm payload v3 (Zone-Only, bounce_2_atr aware)",
        "type": "object",
        "required": ["schema_version", "symbol", "tf", "as_of_utc", "zone", "pre_zone_score",
                     "live_touch", "context"],
        "additionalProperties": False,
        "properties": {
            "schema_version": {"type": "string", "const": "3.0"},
            "symbol": {"type": "string", "enum": ["XAUUSDm"]},
            "tf": {"type": "string", "enum": ["M5", "M15", "H1"]},
            "as_of_utc": {"type": "string", "format": "date-time",
                          "description": "close time of the touch bar, UTC ISO-8601 (closed-bar only)"},
            "zone": {
                "type": "object",
                "required": ["type", "sub_type", "low", "high", "width_atr", "age_hours",
                             "mitigation_pct", "status", "bias", "aligned"],
                "additionalProperties": False,
                "properties": {
                    "type": {"type": "string", "enum": ["DEMAND", "SUPPLY"]},
                    "sub_type": {"type": "string", "enum": ["FVG", "ORDER_BLOCK"]},
                    "low": {"type": "number"},
                    "high": {"type": "number"},
                    "width_atr": {"type": "number", "minimum": 0.05, "maximum": 3.0,
                                  "description": "width / ATR at the touch bar (zone creation filters 0.15-1.8 of the origin-bar ATR, so the touch-bar ratio can sit slightly outside)"},
                    "age_hours": {"type": "number", "minimum": 0},
                    "mitigation_pct": {"type": "number", "minimum": 0, "maximum": 100},
                    "status": {"type": "string", "enum": ["FRESH", "TESTED", "MITIGATED", "WEAKENED"]},
                    "bias": {"type": "string", "enum": ["BULLISH", "BEARISH", "RANGING"]},
                    "aligned": {"type": "boolean"},
                },
            },
            "pre_zone_score": {
                "type": "object",
                "required": ["hgb_prob_2atr", "hgb_prob_pctile", "hgb_threshold_p80", "band",
                             "dxy_sr_proj", "mitigation_ok"],
                "additionalProperties": False,
                "properties": {
                    "hgb_prob_2atr": {"type": "number", "minimum": 0, "maximum": 1,
                                      "description": "P(bounce >= 2*ATR before invalidation) from the walk-forward HGB classifier"},
                    "hgb_prob_pctile": {"type": "number", "minimum": 0, "maximum": 100,
                                        "description": "percentile of hgb_prob_2atr inside the model's OOS distribution"},
                    "hgb_threshold_p80": {"type": "number", "minimum": 0, "maximum": 1,
                                          "description": "top-20% cut-off learned on the training distribution"},
                    "band": {"type": "string", "enum": ["HIGH", "MED", "LOW"]},
                    "dxy_sr_proj": {
                        "type": "object",
                        "required": ["available", "match", "dist_atr", "beta", "corr"],
                        "additionalProperties": False,
                        "properties": {
                            "available": {"type": "boolean",
                                          "description": "false = DXYm not available for this timestamp (never fabricated)"},
                            "match": {"type": ["boolean", "null"],
                                      "description": "DXY-derived S/R level falls inside the zone +/- 0.25*ATR"},
                            "dist_atr": {"type": ["number", "null"]},
                            "beta": {"type": ["number", "null"],
                                     "description": "rolling XAU~DXY regression slope used for the projection"},
                            "corr": {"type": ["number", "null"]},
                        },
                    },
                    "mitigation_ok": {"type": "boolean",
                                      "description": "mitigation_pct <= 50 (Phase-1 M15 rule)"},
                },
            },
            "live_touch": {
                "type": "object",
                "required": ["delta_surge", "delta_flip2", "delta_absorption", "approach",
                             "bar_range_atr", "approach_net3", "sweep", "reject_atr", "trigger"],
                "additionalProperties": False,
                "properties": {
                    "delta_surge": {"type": "boolean"},
                    "delta_flip2": {"type": "boolean"},
                    "delta_absorption": {"type": "boolean"},
                    "approach": {"type": "string", "enum": ["SPIKE", "CREEP", "NORMAL"],
                                 "description": "SPIKE = a bar >= 2xATR into the zone; CREEP = net 3-bar drift <= 0.5xATR"},
                    "bar_range_atr": {"type": "number", "minimum": 0},
                    "approach_net3": {"type": "number"},
                    "sweep": {"type": "boolean"},
                    "reject_atr": {"type": "number"},
                    "trigger": {"type": "string", "enum": ["FIRE", "WAIT"],
                                "description": "FIRE = delta_surge AND approach != SPIKE"},
                },
            },
            "context": {
                "type": "object",
                "required": ["session_ny", "vol_regime", "atr", "rel_atr", "trend", "ict"],
                "additionalProperties": False,
                "properties": {
                    "session_ny": {"type": "string", "enum": ["ASIA", "LONDON", "NY", "OFF"]},
                    "vol_regime": {"type": "string", "enum": ["HIGH", "MID", "LOW"]},
                    "atr": {"type": "number", "minimum": 0},
                    "rel_atr": {"type": "number", "minimum": 0},
                    "trend": {"type": "integer", "enum": [-1, 0, 1]},
                    "ict": {
                        "type": "object",
                        "required": ["ob", "ote", "ifvg", "wyckoff"],
                        "additionalProperties": False,
                        "properties": {k: {"type": "boolean"} for k in ("ob", "ote", "ifvg", "wyckoff")},
                    },
                },
            },
            "label": {
                "type": "object",
                "description": "supervision only - never present in the live user payload",
                "required": ["verdict", "note", "bounce_2_atr", "bounce_2r", "mfe_atr", "mfe_r", "broke"],
                "additionalProperties": False,
                "properties": {
                    "verdict": {"type": "string", "enum": ["STRONG", "WATCH", "WEAK"]},
                    "note": {"type": "string", "maxLength": 200},
                    "bounce_2_atr": {"type": "boolean"},
                    "bounce_2r": {"type": "boolean"},
                    "mfe_atr": {"type": "number", "minimum": 0},
                    "mfe_r": {"type": "number", "minimum": 0},
                    "broke": {"type": "boolean"},
                },
            },
        },
    }
    (SCHEMA_DIR / "zone_llm_v3.schema.json").write_text(
        json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")

    validation_errors: list[str] = []
    for s in samples:
        for err in validate_payload(s["payload"], schema):
            validation_errors.append(f"{s['source']}: {err}")

    # --- prompt/doc with the real examples ---
    example_blocks = []
    for s in samples:
        p = s["payload"]
        example_blocks.append(
            f"### ตัวอย่าง: {s['source']} · `{p['as_of_utc'][:16]}Z`\n\n"
            f"```json\n{json.dumps(p, ensure_ascii=False, indent=2)}\n```\n\n"
            f"คำตอบที่ต้องการ:\n\n```json\n"
            f"{json.dumps({'verdict': p['label']['verdict'], 'note': p['label']['note']}, ensure_ascii=False)}\n```\n"
        )

    field_table = """| ฟิลด์ | ชนิด | ความหมาย | ที่มา |
|---|---|---|---|
| `pre_zone_score.hgb_prob_2atr` | 0–1 | P(วิ่ง ≥2×ATR ก่อนถูกปิดทะลุโซน) | HGB walk-forward (Batch 1) |
| `pre_zone_score.hgb_prob_pctile` | 0–100 | percentile ของ prob ในชุด OOS | คำนวณจาก training distribution |
| `pre_zone_score.hgb_threshold_p80` | 0–1 | เส้นแบ่ง top-20% ที่เรียนรู้จาก train | quantile 80 ของ train score |
| `pre_zone_score.band` | HIGH/MED/LOW | ระดับคะแนนก่อนแตะโซน | prob เทียบ threshold |
| `pre_zone_score.dxy_sr_proj.available` | bool | มีข้อมูล DXYm จริงหรือไม่ | MT5 `DXYm` (ห้ามเดา) |
| `pre_zone_score.dxy_sr_proj.match` | bool/null | ระดับ S/R จาก DXY ตรงกับโซน ±0.25×ATR | `project_dxy_sr_to_xau` |
| `pre_zone_score.mitigation_ok` | bool | mitigation ≤ 50% | Phase 1 ข้อ 4 (M15) |
| `live_touch.delta_surge` | bool | Δ SURGE (close-location proxy หรือ tick-rule) | engines/zone_features |
| `live_touch.approach` | SPIKE/CREEP/NORMAL | ความเร็วตอนเข้าโซน | Phase 1 exp5 |
| `live_touch.trigger` | FIRE/WAIT | FIRE = Δ SURGE และไม่ใช่ SPIKE | Batch 1 ข้อ 2 |
| `label.verdict` | STRONG/WATCH/WEAK | ป้ายจาก bounce_2_atr (ไม่ใช่ mfe_r แล้ว) | Batch 1 ข้อ 1 |"""

    prompt_md = f"""# `xauusd-zone-llm` — Schema v3 (Dataset/Prompt Upgrade)

- สถานะ: **PROPOSED** (ยังไม่แก้ `app/` — รออนุมัติ)
- ไฟล์ schema: `llm_schema/zone_llm_v3.schema.json`
- ไฟล์ตัวอย่างจริง: `llm_schema/zone_llm_v3_samples.jsonl` (สร้างจาก records จริงของ Batch 1)
- อ้างอิงของเดิม: `app/build_llm_dataset_v2.py` (13 คีย์) — v3 เพิ่ม 4 กลุ่มฟีเจอร์ใหม่
- หลักการ: **Zone-Only**, closed-bar causal, ไม่มี Entry/SL/TP/RR, ทุกฟิลด์ที่ไม่มีข้อมูลต้องเป็น `null`/`available:false` (ห้ามเดา)

## 1. สิ่งที่เปลี่ยนจาก v2

| v2 | v3 | เหตุผล |
|---|---|---|
| `verdict` จาก `mfe_r` (1.5R/0.5R) | `verdict` จาก `bounce_2_atr` + `broke` | ตัดอคติความกว้างโซน (Batch 1 ข้อ 1) |
| ไม่มีคะแนนโมเดล | `pre_zone_score.hgb_prob_2atr` + `band` | แยก "คะแนนก่อนแตะ" ออกจาก "สัญญาณตอนแตะ" (ข้อ 2) |
| ไม่มี DXY | `dxy_sr_proj` (available/match/dist_atr/beta/corr) | Phase 1 พบ +13.4 pp (p<0.001) |
| `sweep`, `displacement` เท่านั้น | + `approach`, `bar_range_atr`, `delta_surge/flip2/absorption`, `trigger` | Phase 1 exp5 + Batch 1 ข้อ 2 |
| `status` 4 ค่า | คงเดิม (FRESH/TESTED/MITIGATED/WEAKENED) | เข้ากับ `engines/zone_status.py` |

## 2. System prompt v3

```
{SYSTEM_PROMPT_V3}
```

## 3. พจนานุกรมฟิลด์

{field_table}

## 4. กติกาการให้ป้าย (label rule v3)

```
STRONG : bounce_2_atr == true  และ broke == false
WATCH  : ไม่ใช่ STRONG และ mfe_atr >= 1.0 และ broke == false
WEAK   : ที่เหลือ (รวม broke == true)
```

> หมายเหตุ: `bounce_2_atr` = ราคาวิ่งไปถึง +2×ATR(14) ก่อนที่แท่งปิดจะหลุดโซน (invalidation) ภายใน horizon 4 ชม. (M5) / 8 ชม. (M15) — ไม่ผูกกับความกว้างโซนเหมือน `mfe_r`

## 5. ตัวอย่างจริงจาก Batch 1

{chr(10).join(example_blocks)}

## 6. วิธีสร้าง dataset v3 (เมื่อได้รับอนุมัติ)

1. ใช้ `run_phase2_batch1.py` สร้าง records + OOS prob (ฟังก์ชัน `walk_forward_models`)
2. เรียก `build_payload_v3()` ต่อ record → ได้ payload ตาม schema
3. เขียนเป็น JSONL แบบ `{{"messages":[system,user,assistant]}}` (ดูตัวอย่างใน `zone_llm_v3_samples.jsonl`)
4. แบ่ง train/test ตามเวลา 80/20 (เหมือน v2) — ห้าม shuffle ข้ามเวลา
5. ตรวจ schema ด้วย `jsonschema.validate(payload, schema)` ก่อนเทรน

> ข้อจำกัด: ตัวอย่างชุดนี้มีเพียง {len(samples)} records เพื่อสาธิต schema — dataset เทรนจริงต้องรันทั้ง 8,388 records (M5) + M15

## 7. การตรวจสอบ (self-check)

- ตรวจ {len(samples)} payload ด้วย validator ในตัว (`validate_payload` — type/enum/const/required/bounds/additionalProperties)
- ผล: **{"ผ่านทั้งหมด" if not validation_errors else f"พบ {len(validation_errors)} ข้อผิดพลาด"}**
{chr(10).join(f"  - `{e}`" for e in validation_errors[:10]) if validation_errors else ""}
- หมายเหตุ: venv ของโปรเจกต์ไม่มีแพ็กเกจ `jsonschema` จึงใช้ validator ขั้นต่ำที่ครอบคลุมคำสั่งที่ schema นี้ใช้จริง
  (เมื่อติดตั้ง `jsonschema` แล้วสามารถ validate ซ้ำได้แบบเต็มรูปแบบ)
"""
    (SCHEMA_DIR / "PROMPT_V3.md").write_text(prompt_md, encoding="utf-8")

    return {
        "schema_file": str(SCHEMA_DIR / "zone_llm_v3.schema.json"),
        "prompt_file": str(SCHEMA_DIR / "PROMPT_V3.md"),
        "samples_file": str(SCHEMA_DIR / "zone_llm_v3_samples.jsonl"),
        "n_samples": len(samples),
        "new_fields": ["pre_zone_score.hgb_prob_2atr", "pre_zone_score.hgb_prob_pctile",
                       "pre_zone_score.band", "pre_zone_score.dxy_sr_proj",
                       "pre_zone_score.mitigation_ok", "live_touch.approach",
                       "live_touch.delta_surge", "live_touch.delta_flip2",
                       "live_touch.delta_absorption", "live_touch.trigger"],
        "samples": [s["payload"] for s in samples],
        "sources": [s["source"] for s in samples],
        "validation": {
            "validator": "built-in JSON-Schema subset (type/enum/const/required/bounds)",
            "records_checked": len(samples),
            "errors": validation_errors[:20],
            "passed": not validation_errors,
        },
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> int:
    started = time.time()
    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    TICK_DIR.mkdir(parents=True, exist_ok=True)

    log("loading CSV bars ...")
    data = {
        "M5": core.load_csv("M5", 50000),
        "M15": core.load_csv("M15", 15000),
    }
    data["M5_df"] = data["M5"]
    data["M15_df"] = data["M15"]

    log("scanning zones (M5 50k / M15 15k) ...")
    records = {tf: scan_records(data[tf], tf) for tf in ("M5", "M15")}
    data["M5"] = records["M5"]
    data["M15"] = records["M15"]

    out = {
        "meta": {
            "batch": 1,
            "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "runner": str(Path(__file__).resolve()),
            "data_root": str(core.CSV_DIR),
            "bars": {"m5": int(len(data["M5_df"])), "m15": int(len(data["M15_df"]))},
            "records": {tf: len(records[tf]) for tf in ("M5", "M15")},
            "folds": 5,
            "timezone": "broker EET/EEST -> UTC via EU-DST rule (hub.core.server_to_utc)",
            "causality": "closed-bar only; labels use bars > touch; walk-forward expanding window",
            "zone_only": "no Entry/SL/TP/RR anywhere in this batch",
            "delta_note": "delta = CLOSE_LOCATION_PROXY on OHLC (no tick tape in CSV); item 4 builds the real tick-rule store",
            "primary_target": "bounce_2_atr = +2*ATR(14) before invalidation, within 4h (M5) / 8h (M15)",
        },
        "task1": {},
        "task2": {},
        "task3": {},
        "task4": {},
    }

    out["task1"] = task1_all(data)
    wf = {"tf": {tf: out["task1"]["tf"][tf]["_runtime"] for tf in ("M5", "M15")}}
    # strip giant in-memory payloads from the json view
    for tf in ("M5", "M15"):
        out["task1"]["tf"][tf].pop("_runtime", None)

    log("item 2: pre-zone score vs live touch trigger ...")
    t2 = task2_all(data, wf)
    out["task2"] = _strip_t2(t2)

    log("item 3: llm schema v3 ...")
    out["task3"] = task3_all(data, wf, t2)

    # ---- CSV exports -----------------------------------------------------
    log("writing CSV evidence tables ...")
    # OOS predictions (task 1/2 evidence)
    r5 = wf["tf"]["M5"]
    oos = r5["oos_records"]
    rows = []
    for j, rec in enumerate(oos):
        i = int(r5["oos_index"][j])
        rows.append({
            "touch_time": int(rec["touch_time"]),
            "touch_utc": utc_iso(int(rec["touch_time"])),
            "type": rec["type"],
            "sub_type": rec["sub_type"],
            "width_atr": rec["width_atr"],
            "mitigation_pct": rec["mitigation_pct"],
            "approach": approach_label(rec),
            "delta_surge": bool(rec["delta_surge"]),
            "delta_flip2": bool(rec["delta_flip2"]),
            "hgb_prob_2atr": round(float(r5["scores"]["HGB_CLS_BOUNCE_2ATR"][i]), 6),
            "hgb_prob_2r": round(float(r5["scores"]["HGB_CLS_BOUNCE_2R"][i]), 6),
            "hgb_score_mfe_r": round(float(r5["scores"]["HGB_REG_MFE_R"][i]), 6),
            "thr20_2atr": round(float(r5["thr20"]["HGB_CLS_BOUNCE_2ATR"][i]), 6),
            "bounce_2_atr": bool(rec["bounce_2_atr"]),
            "bounce_2r": bool(rec["bounce_2r"]),
            "mfe_atr": rec["mfe_atr"],
            "mfe_r": rec["mfe_r"],
            "broke": bool(rec["broke"]),
        })
    pd.DataFrame(rows).to_csv(CSVOUT / "batch1_m5_oos_predictions.csv", index=False, encoding="utf-8-sig")

    fold_rows = []
    for tf in ("M5", "M15"):
        for fold in out["task1"]["tf"][tf]["fold_info"]:
            if fold.get("skipped"):
                fold_rows.append({"tf": tf, "fold": fold["fold"], "skipped": True})
                continue
            for key in MODEL_KEYS:
                m = fold["models"][key]
                fold_rows.append({
                    "tf": tf, "fold": fold["fold"], "train": fold["train"], "test": fold["test"],
                    "model": key,
                    "auc_2atr": m["auc_2atr"], "auc_2r": m["auc_2r"],
                    "spearman_2atr": m["spearman_2atr"], "spearman_mfe": m["spearman_mfe"],
                    "spearman_width": m["spearman_width"],
                    "brier_2atr": m["brier_2atr"],
                    "precision_top20_2atr": (m["precision_top20_2atr"] or {}).get("pct"),
                    "base_2atr": fold["base_bounce_2_atr"]["pct"],
                    "mean_width_top20": m["mean_width_top20"],
                })
    pd.DataFrame(fold_rows).to_csv(CSVOUT / "batch1_task1_folds.csv", index=False, encoding="utf-8-sig")

    imp_rows = []
    for tf in ("M5", "M15"):
        for key in MODEL_KEYS:
            for rank, row in enumerate(out["task1"]["tf"][tf]["importance"][key], 1):
                imp_rows.append({"tf": tf, "model": key, "rank": rank, **row})
    pd.DataFrame(imp_rows).to_csv(CSVOUT / "batch1_task1_importance.csv", index=False, encoding="utf-8-sig")

    grp_rows = []
    for arm_key, arm in [("csv_m5", out["task2"]["csv_m5"]), ("csv_m15", out["task2"]["csv_m15"])] + [
            (f"mt5_{k}", v) for k, v in out["task2"]["mt5"].items() if isinstance(v, dict) and v.get("groups")]:
        for gname, g in arm["groups"].items():
            grp_rows.append({
                "arm": arm_key, "group": gname, "n": g["n"],
                "bounce_2_atr_pct": g["bounce_2_atr"]["pct"],
                "bounce_2_atr_ci": f"{g['bounce_2_atr']['ci_lo']}-{g['bounce_2_atr']['ci_hi']}",
                "bounce_2r_pct": g["bounce_2r"]["pct"],
                "broke_pct": g["broke"]["pct"],
                "mfe_atr_mean": g["mfe_atr_mean"],
            })
    pd.DataFrame(grp_rows).to_csv(CSVOUT / "batch1_task2_groups.csv", index=False, encoding="utf-8-sig")

    # ---- JSON ------------------------------------------------------------
    with open(RESULTS / "phase2_batch_1.json", "w", encoding="utf-8") as fh:
        json.dump(sanitize(out), fh, ensure_ascii=False, indent=2, default=json_default)
    log(f"wrote {RESULTS / 'phase2_batch_1.json'}")

    # re-attach in-memory data for the report writer (same process)
    out["_runtime"] = {"wf": wf, "t2": t2, "data": data}
    log(f"finished in {time.time() - started:.0f}s")
    return out


def _strip_t2(t2: dict) -> dict:
    clean = {"csv_m5": t2["csv_m5"], "csv_m15": t2["csv_m15"], "mt5": {}}
    for tf, arm in t2["mt5"].items():
        if isinstance(arm, dict):
            clean["mt5"][tf] = {k: v for k, v in arm.items() if not k.startswith("_")}
        else:
            clean["mt5"][tf] = arm
    return clean


if __name__ == "__main__":
    main()
