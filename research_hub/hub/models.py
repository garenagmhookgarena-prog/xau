"""Experiment 7: model bake-off on walk-forward Out-of-Sample folds.

1. **Adaptive Linear (current production)** - deterministic 10-pillar score plus
   the bounded adaptive adjustment from ``models/adaptive_zone_weights.json``.
   Nothing is fitted here, so its OOS numbers are exactly what the dashboard
   would have produced.
2. **Shallow MLP** - PyTorch, 1-2 hidden layers + dropout + weight decay, CUDA
   when available, trained *only* on the fold's in-sample records.
3. **HistGradientBoosting** - scikit-learn tree ensemble (vendored, see
   ``research_hub/vendor`` when the venv lacks scikit-learn).

All three are scored on the same folds and the same target (forward MFE in zone
widths).  Predictions are mapped to a 0-100 score by their percentile inside the
*train* distribution so the "Grade A / A+" cut-offs (80 / 90) mean the same
thing for every model.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Any, Callable

import numpy as np

from .core import APP_DIR, BASE

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

VENDOR = BASE / "vendor"
if VENDOR.exists() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from engines.zone_scoring import load_adaptive_weights, score_zone, score_zone_adaptive  # noqa: E402

WEIGHTS_PATH = APP_DIR / "models" / "adaptive_zone_weights.json"

FEATURES = [
    "width_atr", "depth", "mitigation", "log_age_hours", "delta_flip2", "delta_surge",
    "delta_absorption", "sweep", "reject_atr", "trend", "dist_ema50_atr", "rel_atr",
    "bar_range_atr", "approach_net3", "approach_maxrng3", "is_demand", "is_ob",
    "conf_ob", "conf_ote", "conf_ifvg", "conf_wyckoff", "sess_asia", "sess_london",
    "sess_ny", "vol_high", "vol_low",
]


def feature_row(r: dict[str, Any]) -> list[float]:
    return [
        float(r.get("width_atr", 0.0)),
        float(r.get("depth", 0.0)),
        float(r.get("mitigation_pct", 0.0)) / 100.0,
        math.log1p(max(0.0, float(r.get("age_hours", 0.0)))),
        1.0 if r.get("delta_flip2") else 0.0,
        1.0 if r.get("delta_surge") else 0.0,
        1.0 if r.get("delta_absorption") else 0.0,
        1.0 if r.get("sweep") else 0.0,
        float(r.get("reject_atr", 0.0)),
        float(r.get("trend", 0)),
        float(r.get("dist_ema50_atr", 0.0)),
        float(r.get("rel_atr", 1.0)),
        float(r.get("bar_range_atr", 1.0)),
        float(r.get("approach_net3", 0.0)),
        float(r.get("approach_maxrng3", 0.0)),
        1.0 if r.get("type") == "DEMAND" else 0.0,
        1.0 if r.get("sub_type") == "ORDER_BLOCK" else 0.0,
        1.0 if r.get("ict_ob") else 0.0,
        1.0 if r.get("ict_ote") else 0.0,
        1.0 if r.get("ict_ifvg") else 0.0,
        1.0 if r.get("ict_wyckoff") else 0.0,
        1.0 if r.get("session_ny") == "ASIA" else 0.0,
        1.0 if r.get("session_ny") == "LONDON" else 0.0,
        1.0 if r.get("session_ny") == "NY" else 0.0,
        1.0 if r.get("vol_regime") == "HIGH" else 0.0,
        1.0 if r.get("vol_regime") == "LOW" else 0.0,
    ]


def build_matrix(records: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.asarray([feature_row(r) for r in records], dtype=np.float64)
    y_reg = np.asarray([min(float(r["mfe_r"]), 4.0) for r in records], dtype=np.float64)
    y_cls = np.asarray([bool(r["bounce_2r"]) for r in records], dtype=bool)
    return X, y_reg, y_cls


# ---------------------------------------------------------------------------
# 1) adaptive linear (production score)
# ---------------------------------------------------------------------------
def adaptive_score(r: dict[str, Any], tf: str, weights: dict | None) -> float:
    zone = {
        "type": r["type"],
        "timeframe": tf,
        "time": r["touch_time"],
        "low": r["low"],
        "high": r["high"],
        "has_sweep": bool(r["sweep"]),
        "has_displacement": bool(r["has_displacement"]),
        "has_mss": bool(r["sweep"] and r["has_displacement"]),
        "has_ob": r["sub_type"] == "ORDER_BLOCK",
        "has_fvg": r["sub_type"] == "FVG",
        "has_ifvg": bool(r.get("ict_ifvg")),
        "of_aligned": bool(r["delta_flip2"] or r["delta_surge"] or r["delta_absorption"]),
        "vp_aligned": False,
        "sr_touches": 1,
        "strong_rejections": 1 if r["reject_atr"] >= 0.5 else 0,
    }
    expected = 1 if r["type"] == "DEMAND" else -1
    mtf = {"htf_aligned": r["trend"] == expected, "ltf_confirmed": False, "htf_confirmed": False}
    status = {"status": "FRESH", "touch_count": 1, "rejection_count": 1 if r["reject_atr"] >= 0.5 else 0,
              "penetration_pct": r["mitigation_pct"]}
    delta_val = 1.0 if (r["delta_flip2"] or r["delta_surge"] or r["delta_absorption"]) else 0.0
    mitigation = float(r["mitigation_pct"])
    depth_val = 1.0 if mitigation <= 25.0 else (-1.0 if r["close_beyond"] else 0.0)
    extra = {
        "delta_flip2_surge": delta_val,
        "zone_depth": depth_val,
        "session_kill_zone": 1.0 if r["session"] in ("LONDON", "NY") else 0.0,
        "liquidity_wall_overlap": float(r.get("liq_wall_overlap", 0.0)),
        "dxy_alignment": float(r.get("dxy_alignment", 0.0)),
    }
    if weights:
        return float(score_zone_adaptive(zone, mtf, status, "HIGH", extra=extra, weights=weights)["score"])
    return float(score_zone(zone, mtf, status, "HIGH")["score"])


# ---------------------------------------------------------------------------
# model fitters
# ---------------------------------------------------------------------------
def _fit_mlp(Xtr: np.ndarray, ytr: np.ndarray, Xte: np.ndarray, seed: int = 42,
             hidden: tuple[int, int] = (32, 16), dropout: float = 0.2,
             weight_decay: float = 1e-3, epochs: int = 400,
             patience: int = 40) -> tuple[np.ndarray, np.ndarray]:
    import torch
    import torch.nn as nn

    torch.manual_seed(seed)
    np.random.seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    mu, sd = Xtr.mean(axis=0), Xtr.std(axis=0) + 1e-9
    Xs = (Xtr - mu) / sd
    Xt = (Xte - mu) / sd
    y_mu, y_sd = float(ytr.mean()), float(ytr.std() + 1e-9)
    ys = (ytr - y_mu) / y_sd

    n_val = max(20, int(0.15 * len(Xs)))
    Xf, yf = Xs[:-n_val], ys[:-n_val]
    Xv, yv = Xs[-n_val:], ys[-n_val:]

    model = nn.Sequential(
        nn.Linear(Xf.shape[1], hidden[0]), nn.ReLU(), nn.Dropout(dropout),
        nn.Linear(hidden[0], hidden[1]), nn.ReLU(), nn.Dropout(dropout),
        nn.Linear(hidden[1], 1),
    ).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=weight_decay)
    loss_fn = nn.MSELoss()

    tf_x = torch.tensor(Xf, dtype=torch.float32, device=device)
    tf_y = torch.tensor(yf, dtype=torch.float32, device=device).view(-1, 1)
    tv_x = torch.tensor(Xv, dtype=torch.float32, device=device)
    tv_y = torch.tensor(yv, dtype=torch.float32, device=device).view(-1, 1)

    best, best_state, bad = float("inf"), None, 0
    bs = 128
    for _ in range(epochs):
        model.train()
        perm = torch.randperm(len(tf_x), device=device)
        for s in range(0, len(tf_x), bs):
            idx = perm[s:s + bs]
            opt.zero_grad()
            loss = loss_fn(model(tf_x[idx]), tf_y[idx])
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vloss = float(loss_fn(model(tv_x), tv_y))
        if vloss < best - 1e-5:
            best, best_state, bad = vloss, {k: v.detach().clone() for k, v in model.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        p_tr = model(torch.tensor(Xs, dtype=torch.float32, device=device)).cpu().numpy().ravel()
        p_te = model(torch.tensor(Xt, dtype=torch.float32, device=device)).cpu().numpy().ravel()
    return p_tr * y_sd + y_mu, p_te * y_sd + y_mu


def _fit_hgb(Xtr: np.ndarray, ytr: np.ndarray, Xte: np.ndarray,
             seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    from sklearn.ensemble import HistGradientBoostingRegressor

    model = HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=25,
        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=seed,
    )
    model.fit(Xtr, ytr)
    return model.predict(Xtr), model.predict(Xte)


def _percentile_score(train_pred: np.ndarray, test_pred: np.ndarray) -> np.ndarray:
    """Map predictions to 0-100 by their rank inside the *train* distribution."""
    ref = np.sort(np.asarray(train_pred, dtype=np.float64))
    if ref.size == 0:
        return np.zeros_like(test_pred, dtype=np.float64)
    pos = np.searchsorted(ref, test_pred, side="right") / ref.size
    return 100.0 * np.clip(pos, 0.0, 1.0)


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------
def _fold_metrics(score: np.ndarray, y_reg: np.ndarray, y_cls: np.ndarray) -> dict[str, Any]:
    from .core import rate_stats, spearman

    rho = spearman(score, y_reg)
    n = len(score)
    if n == 0:
        return {"n": 0}
    top20 = score >= np.quantile(score, 0.80)
    aa = score >= 80.0
    aplus = score >= 90.0
    out = {
        "n": int(n),
        "spearman": round(float(rho), 4) if rho == rho else None,
        "spearman_bounce2r": round(spearman(score, y_cls.astype(float)), 4),
        "base_bounce2r": rate_stats(y_cls),
        "precision_top20": rate_stats(y_cls[top20]),
        "precision_AA": rate_stats(y_cls[aa]) if aa.sum() >= 5 else {"n": int(aa.sum()), "pct": None},
        "precision_Aplus": rate_stats(y_cls[aplus]) if aplus.sum() >= 5 else {"n": int(aplus.sum()), "pct": None},
        "recall_top20": round(float(y_cls[top20].sum() / max(1, y_cls.sum())), 3),
        "mean_mfe_top20": round(float(y_reg[top20].mean()), 3),
        "mean_mfe_all": round(float(y_reg.mean()), 3),
    }
    return out


def run_experiment7(records: list[dict[str, Any]], tf: str = "M5", folds: int = 5,
                    seed: int = 42, min_train: int = 250) -> dict[str, Any]:
    """Walk-forward expanding-window bake-off. Returns per-fold + summary tables."""
    records = sorted(records, key=lambda r: r["touch_time"])
    X, y_reg, y_cls = build_matrix(records)
    n = len(records)
    weights = load_adaptive_weights(WEIGHTS_PATH)
    adaptive = np.asarray([adaptive_score(r, tf, weights) for r in records], dtype=np.float64)

    # k+1 contiguous time blocks: block 0 is the initial training block, blocks
    # 1..k are the OOS test folds (expanding training window, never future data).
    edges = np.linspace(0, n, folds + 2).astype(int)
    per_model: dict[str, list[dict[str, Any]]] = {"AdaptiveLinear": [], "MLP": [], "HGB": []}
    fold_info = []
    try:
        import torch
        device = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
    except Exception:
        device = "unknown"

    for f in range(1, folds + 1):
        te = np.arange(edges[f], edges[f + 1])
        tr = np.arange(0, edges[f])
        if len(tr) < min_train or len(te) < 20:
            fold_info.append({"fold": f, "skipped": True, "train": int(len(tr)), "test": int(len(te))})
            continue
        m = {"fold": f, "train": int(len(tr)), "test": int(len(te)),
             "test_start": int(records[te[0]]["touch_time"]), "test_end": int(records[te[-1]]["touch_time"])}

        # Adaptive linear: production score, used as-is (no fitting)
        per_model["AdaptiveLinear"].append({"fold": f, **_fold_metrics(adaptive[te], y_reg[te], y_cls[te])})

        # The adaptive score is already 0-100; MLP/HGB are calibrated onto the
        # same 0-100 scale using their percentile inside the TRAIN distribution.
        ptr_mlp, pte_mlp = _fit_mlp(X[tr], y_reg[tr], X[te], seed=seed + f)
        per_model["MLP"].append({"fold": f, **_fold_metrics(_percentile_score(ptr_mlp, pte_mlp), y_reg[te], y_cls[te])})

        ptr_hgb, pte_hgb = _fit_hgb(X[tr], y_reg[tr], X[te], seed=seed + f)
        per_model["HGB"].append({"fold": f, **_fold_metrics(_percentile_score(ptr_hgb, pte_hgb), y_reg[te], y_cls[te])})

        m["base_bounce2r"] = per_model["AdaptiveLinear"][-1]["base_bounce2r"]["pct"]
        fold_info.append(m)

    summary = {}
    for name, rows in per_model.items():
        rhos = [r["spearman"] for r in rows if r.get("spearman") is not None]
        p20 = [r["precision_top20"]["pct"] for r in rows if r["precision_top20"].get("pct") is not None]
        paa = [r["precision_AA"]["pct"] for r in rows if (r.get("precision_AA") or {}).get("pct") is not None]
        pbase = [r["base_bounce2r"]["pct"] for r in rows if r["base_bounce2r"].get("pct") is not None]
        summary[name] = {
            "folds": len(rows),
            "spearman_mean": round(float(np.mean(rhos)), 4) if rhos else None,
            "spearman_std": round(float(np.std(rhos, ddof=0)), 4) if rhos else None,
            "spearman_min": round(float(np.min(rhos)), 4) if rhos else None,
            "spearman_per_fold": rhos,
            "spearman_b2r_mean": round(float(np.mean([r["spearman_bounce2r"] for r in rows
                                                      if r.get("spearman_bounce2r") is not None])), 4) if rows else None,
            "precision_top20_mean": round(float(np.mean(p20)), 1) if p20 else None,
            "precision_AA_mean": round(float(np.mean(paa)), 1) if paa else None,
            "base_bounce2r_mean": round(float(np.mean(pbase)), 1) if pbase else None,
            "n_test_total": int(sum(r["n"] for r in rows)),
        }
    return {
        "tf": tf,
        "n_records": n,
        "folds": folds,
        "device": device,
        "features": FEATURES,
        "fold_info": fold_info,
        "per_model_folds": per_model,
        "summary": summary,
    }
