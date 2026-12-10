"""Phase 4 ML layer — purged/embargoed walk-forward HGB + ZoneTimeSeriesNet.

Both models are re-fitted inside every fold (never trained on the test block and
never on records whose forward label window overlaps it).  The tabular branch of
the NN is standardised with train-only statistics, and the NN is weighted by
average-uniqueness sample weights (López de Prado).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

HUB_DIR = Path(__file__).resolve().parents[1]
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches  # noqa: E402
from research_neural_net import ZoneTimeSeriesNet, _auc, build_tensors  # noqa: E402

from p4_core import TF_CFG, purged_folds, utc_iso  # noqa: E402


def uniqueness_weights(touch_idxs: np.ndarray, horizon: int) -> np.ndarray:
    """Average uniqueness: w_i = 1 / mean concurrency over [ti, ti+horizon]."""
    n = len(touch_idxs)
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    max_t = int(np.max(touch_idxs)) + horizon + 2
    conc = np.zeros(max_t, dtype=np.float64)
    for ti in touch_idxs:
        conc[int(ti):int(ti) + horizon + 1] += 1.0
    w = np.ones(n, dtype=np.float32)
    for i, ti in enumerate(touch_idxs):
        w[i] = 1.0 / max(float(np.mean(conc[int(ti):int(ti) + horizon + 1])), 1.0)
    return (w / max(float(np.mean(w)), 1e-6)).astype(np.float32)


def hgb_fit(X, y, seed: int = 42):
    from sklearn.ensemble import HistGradientBoostingClassifier

    m = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=25,
        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=int(seed),
    )
    m.fit(X, y)
    return m


def _train_nn(seq_tr, tab_tr, y_tr, w_tr, seq_va, tab_va, y_va, epochs: int,
              seed: int, device: torch.device):
    torch.manual_seed(seed)
    model = ZoneTimeSeriesNet(seq_channels=seq_tr.shape[-1], tab_dim=tab_tr.shape[-1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    bce = nn.BCEWithLogitsLoss(reduction="none")
    ds = TensorDataset(torch.from_numpy(seq_tr), torch.from_numpy(tab_tr),
                       torch.from_numpy(y_tr), torch.from_numpy(w_tr))
    best, best_state = 1e9, None
    for _ in range(epochs):
        model.train()
        for bx, bt, by, bw in DataLoader(ds, batch_size=128, shuffle=True):
            bx, bt, by, bw = bx.to(device), bt.to(device), by.to(device), bw.to(device)
            opt.zero_grad()
            loss = (bce(model(bx, bt), by) * bw[:, None]).mean()
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vl = float(nn.BCEWithLogitsLoss()(
                model(seq_va.to(device), tab_va.to(device)),
                torch.from_numpy(y_va).to(device)).item())
        if vl < best:
            best = vl
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    return model


def wf_ml(recs: list[dict], tf_name: str, df, atr, source: str = "csv",
          folds: int = 5, epochs: int = 16, seed: int = 42,
          alphas: tuple[float, ...] = (0.10, 0.20)) -> dict:
    """Purged expanding walk-forward for HGB + NN (+ split-conformal abstain).

    Adds to every record: ``p_hgb``, ``p_nn_b2``, ``p_nn_t4`` and, for each
    alpha, ``nn_accept_a{alpha}`` (conformal-accepted trend signals).
    """
    recs = sorted(recs, key=lambda r: r["touch_time"])
    cfg = TF_CFG[tf_name]
    horizon = int(cfg["horizon"])
    seq_x, tab_x, yb2, yt4 = build_tensors(tf_name, cfg["bars"], horizon, source=source)
    n_reco = len(recs)

    # build_tensors skips touches with ti < max(seq_len,30); rebuild the same filter
    nn_idx = [i for i, r in enumerate(recs) if int(r["touch_idx"]) >= max(32, 30)]
    assert len(nn_idx) == len(yb2) == len(seq_x), (len(nn_idx), len(yb2), len(seq_x))

    X = np.asarray([r["_x"] for r in recs], dtype=np.float64)
    y_hgb = np.asarray([r["y2_touch"] for r in recs], dtype=int)
    touch_idx = np.asarray([int(r["touch_idx"]) for r in recs], dtype=np.int64)

    p_hgb = np.full(n_reco, np.nan)
    p_nn_b2 = np.full(n_reco, np.nan)
    p_nn_t4 = np.full(n_reco, np.nan)
    accept = {a: np.zeros(n_reco, dtype=bool) for a in alphas}
    hgb_thr = np.full(n_reco, np.nan)
    nn_thr = np.full(n_reco, np.nan)
    q_q = {a: np.full(n_reco, np.nan) for a in alphas}

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    fold_rows = []
    for fd in purged_folds(recs, tf_name, folds=folds):
        tr_i, te_i = fd["train_idx"], fd["test_idx"]
        # split the (already purged) train block into fit / conformal-calibration
        n_cal = max(40, int(0.20 * len(tr_i)))
        fit_i, cal_i = tr_i[:-n_cal], tr_i[-n_cal:]
        # purge the fit/cal boundary so fit labels never overlap the cal window
        cal_start = int(recs[int(cal_i[0])]["touch_time"])
        cut = cal_start - (horizon * 2 + cfg["embargo_bars"]) * cfg["bar_sec"]
        fit_i = np.asarray([i for i in fit_i if int(recs[int(i)]["touch_time"]) <= cut], dtype=np.int64)
        if fit_i.size < 50:
            fit_i = np.asarray([i for i in tr_i if int(recs[int(i)]["touch_time"]) <= cal_start - horizon * cfg["bar_sec"]],
                               dtype=np.int64)

        # ---------------- HGB ----------------
        m = hgb_fit(X[fit_i], y_hgb[fit_i], seed=seed + fd["fold"])
        p_fit = m.predict_proba(X[fit_i])[:, 1]
        thr = float(np.quantile(p_fit, 0.80))
        p_hgb[te_i] = m.predict_proba(X[te_i])[:, 1]
        hgb_thr[te_i] = thr

        # ---------------- NN ----------------
        pos = {ri: k for k, ri in enumerate(nn_idx)}
        fit_used = [i for i in fit_i if i in pos]
        cal_pos = [pos[i] for i in cal_i if i in pos]
        te_pos = [pos[i] for i in te_i if i in pos]
        if len(fit_used) < 50 or len(cal_pos) < 30 or not te_pos:
            continue
        fit_pos = np.asarray([pos[i] for i in fit_used], dtype=np.int64)
        cal_pos = np.asarray(cal_pos, dtype=np.int64)
        te_pos = np.asarray(te_pos, dtype=np.int64)

        mu = tab_x[fit_pos].mean(axis=0, keepdims=True)
        sd = np.maximum(tab_x[fit_pos].std(axis=0, keepdims=True), 1e-5)
        tab_s = (tab_x - mu) / sd
        w_tr = uniqueness_weights(touch_idx[fit_used], horizon)
        y_all = np.stack([yb2, yt4], axis=-1)
        model = _train_nn(seq_x[fit_pos], tab_s[fit_pos], y_all[fit_pos], w_tr,
                          torch.from_numpy(seq_x[cal_pos]), torch.from_numpy(tab_s[cal_pos]),
                          y_all[cal_pos], epochs, seed + fd["fold"], device)
        with torch.no_grad():
            p_cal = torch.sigmoid(model(torch.from_numpy(seq_x[cal_pos]).to(device),
                                        torch.from_numpy(tab_s[cal_pos]).to(device))).cpu().numpy()
            p_te = torch.sigmoid(model(torch.from_numpy(seq_x[te_pos]).to(device),
                                       torch.from_numpy(tab_s[te_pos]).to(device))).cpu().numpy()
        rec_te = np.asarray(nn_idx, dtype=np.int64)[te_pos]  # tensor pos -> record index
        p_nn_b2[rec_te] = p_te[:, 0]
        p_nn_t4[rec_te] = p_te[:, 1]
        nn_thr[te_i] = float(np.quantile(p_cal[:, 1], 0.75))

        # ---------------- split conformal (bounce head, per fold) ----------------
        # conformity score s = 1 - p(bounce_2ATR); accept the signal only when the
        # conformal p-value <= alpha (i.e. the sample is atypically bounce-like
        # relative to the fold's calibration slice).  The trend head (p_nn_t4) is
        # kept separately for position sizing.
        score = 1.0 - p_cal[:, 0]
        n_c = len(score)
        for a in alphas:
            s_new = 1.0 - p_te[:, 0]
            # one-sided conformal p-value for "score unusually small" (= high p)
            pval = (1.0 + np.sum(score[None, :] <= s_new[:, None], axis=1)) / (n_c + 1.0)
            accept[a][rec_te] = pval <= a
            q_q[a][te_i] = float(np.quantile(score, a))

        fold_rows.append({
            "fold": int(fd["fold"]), "train_n": int(tr_i.size), "fit_n": int(fit_i.size),
            "cal_n": int(cal_i.size), "test_n": int(te_i.size),
            "purged_n": int(fd["purged"]),
            "test_start": int(fd["test_start"]), "test_end": int(fd["test_end"]),
            "test_start_utc": utc_iso(int(fd["test_start"])),
            "test_end_utc": utc_iso(int(fd["test_end"])),
            "hgb_thr": round(thr, 4),
            "hgb_auc_test": round(float(_auc(y_hgb[te_i], p_hgb[te_i])), 4),
            "nn_auc_b2_test": round(float(_auc(yb2[te_pos], p_te[:, 0])), 4),
            "nn_auc_t4_test": round(float(_auc(y_all[te_pos][:, 1], p_te[:, 1])), 4),
            "accept_a020_pct": round(100.0 * float(np.mean(accept[0.20][rec_te])), 1),
        })

    return {
        "p_hgb": p_hgb, "p_nn_b2": p_nn_b2, "p_nn_t4": p_nn_t4,
        "accept": accept, "hgb_thr": hgb_thr, "nn_thr": nn_thr, "q": q_q,
        "folds": fold_rows, "device": str(device),
        "nn_idx": np.asarray(nn_idx, dtype=np.int64),
    }
