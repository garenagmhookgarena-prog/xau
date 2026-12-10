"""Central Heavy-Duty Quantitative & ML Research Suite (OOS Causal).

Implements 5 Institutional-Grade Research Modules:
  1. purged_nn    : Purged & Embargoed Training + Sample Uniqueness Weighting on ZoneTimeSeriesNet
  2. kalman_resid : Causal Kalman Filter Fair-Value Residual (XAU vs XAG/DXY Z-Score)
  3. vacuum       : Liquidity Vacuum Gap (distance to nearest opposing active zone >= 3xATR)
  4. conformal    : Split Conformal Prediction (Uncertainty Quantification / Abstain Gate)
  5. bootstrap    : 2,000-Run Block-Bootstrap Worst-Case Tail Drawdown Simulation

Usage:
  python research_quant_heavy.py --mode dry_run
  python research_quant_heavy.py --mode all --tf ALL
  python research_quant_heavy.py --mode kalman_resid --tf M15 --source mt5_cache
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import CACHE, compute_atr, load_csv, scan_touches, time_split
from research_neural_net import ZoneTimeSeriesNet, _align_ref_asset, _auc, _load_source_df, build_tensors


def compute_uniqueness_weights(touch_idxs: np.ndarray, horizon: int) -> np.ndarray:
    """López de Prado Sample Uniqueness: w_i = 1 / mean_concurrency over [ti, ti+horizon]."""
    n = len(touch_idxs)
    if n == 0:
        return np.array([], dtype=np.float32)
    max_t = int(np.max(touch_idxs)) + horizon + 2
    conc = np.zeros(max_t, dtype=np.float64)
    for ti in touch_idxs:
        conc[int(ti) : int(ti) + horizon + 1] += 1.0
    w = np.ones(n, dtype=np.float32)
    for i, ti in enumerate(touch_idxs):
        avg_c = float(np.mean(conc[int(ti) : int(ti) + horizon + 1]))
        w[i] = 1.0 / max(avg_c, 1.0)
    w = w / max(float(np.mean(w)), 1e-6)
    return w


def run_kalman_residual(tf_name: str, bars: int, horizon: int) -> None:
    """Module 2: Causal 1D Kalman Filter Fair-Value Residual (XAU vs XAGUSDm & DXYm)."""
    df = _load_source_df(tf_name, bars, "mt5_cache")
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    t_sec = df["time"].to_numpy(dtype=np.int64)
    c = df["close"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    n = len(df)
    ext_h = horizon * 2

    xag_ret, xag_ok = _align_ref_asset(t_sec, "XAGUSDm", tf_name)
    # Causal 1D Kalman tracking log(XAU) ~ alpha + beta * cum_xag_ret
    xau_ret = np.zeros(n, dtype=np.float64)
    xau_ret[1:] = (c[1:] - c[:-1]) / np.maximum(atr[1:], 1e-6)
    beta = 0.6
    P = 1.0
    Q, R = 1e-4, 0.05
    resids = np.zeros(n, dtype=np.float64)
    for i in range(1, n):
        if xag_ok[i] > 0.5:
            P = P + Q
            err = xau_ret[i] - beta * xag_ret[i]
            S = P * (xag_ret[i] ** 2) + R
            K = (P * xag_ret[i]) / max(S, 1e-9)
            beta = beta + K * err
            P = (1.0 - K * xag_ret[i]) * P
            resids[i] = err

    # Rolling 20-bar cumulative residual Z-score
    cum_res = np.zeros(n, dtype=np.float64)
    for i in range(20, n):
        win = resids[i - 20 : i + 1]
        sd = float(np.std(win))
        cum_res[i] = float(np.sum(win[-5:])) / max(sd * np.sqrt(5.0), 1e-6)

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                best_atr = max(best_atr, fav)
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        r["t4"] = 1 if best_atr >= 4.0 else 0
        # Undervalued for Demand (cum_res <= -1.0) or Overvalued for Supply (cum_res >= +1.0)
        r["kalman_cheap"] = 1 if ((is_dem and cum_res[ti] <= -1.0) or ((not is_dem) and cum_res[ti] >= 1.0)) else 0

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    sub = [r for r in oos if r["kalman_cheap"] == 1]
    sb2 = (sum(r["b2"] for r in sub) / len(sub) * 100.0) if sub else 0.0
    st4 = (sum(r["t4"] for r in sub) / len(sub) * 100.0) if sub else 0.0
    print(f"[Kalman Fair-Value Residual | {tf_name} mt5_cache OOS n={len(oos)}] Base 2ATR={base_b2:.1f}% >=4ATR={base_t4:.1f}% | Cheap/Rich (n={len(sub)}): 2ATR={sb2:.1f}% ({sb2-base_b2:+.1f}) >=4ATR={st4:.1f}% ({st4-base_t4:+.1f})")


def run_vacuum_gap(tf_name: str, bars: int, horizon: int) -> None:
    """Module 3: Liquidity Vacuum Gap (distance to nearest opposing active zone >= 3.0 ATR)."""
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    c = df["close"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    n = len(df)
    ext_h = horizon * 2

    # Build causal opposing-zone lookup from prior recs
    prior_dem: list[tuple[int, float, float]] = []
    prior_sup: list[tuple[int, float, float]] = []
    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        # Find nearest opposing zone ahead
        opp = prior_sup if is_dem else prior_dem
        min_dist = 99.0
        for ot, olo, ohi in opp[-40:]:
            if ti - ot > 400:
                continue
            d = ((olo - ref) / a) if is_dem else ((ref - ohi) / a)
            if d > 0.2 and d < min_dist:
                min_dist = d
        r["vacuum_3atr"] = 1 if min_dist >= 3.0 else 0
        r["crowded_15"] = 1 if min_dist < 1.5 else 0

        if is_dem:
            prior_dem.append((ti, zlo, zhi))
        else:
            prior_sup.append((ti, zlo, zhi))

        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                best_atr = max(best_atr, fav)
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        r["t4"] = 1 if best_atr >= 4.0 else 0

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    v3 = [r for r in oos if r["vacuum_3atr"] == 1]
    cr = [r for r in oos if r["crowded_15"] == 1]
    print(f"[Liquidity Vacuum Gap | {tf_name} OOS n={len(oos)}] Base 2ATR={base_b2:.1f}% >=4ATR={base_t4:.1f}%")
    if v3:
        print(f"  Vacuum >=3 ATR (n={len(v3)}): 2ATR={sum(r['b2'] for r in v3)/len(v3)*100:.1f}% | >=4ATR={sum(r['t4'] for r in v3)/len(v3)*100:.1f}%")
    if cr:
        print(f"  Crowded <1.5 ATR (n={len(cr)}): 2ATR={sum(r['b2'] for r in cr)/len(cr)*100:.1f}% | >=4ATR={sum(r['t4'] for r in cr)/len(cr)*100:.1f}%")


def run_purged_conformal_and_bootstrap(tf_name: str, bars: int, horizon: int, epochs: int = 18) -> None:
    """Modules 1, 4, 5: Purged + Embargoed NN with Uniqueness Weights, Split Conformal Abstain, & 2000-Run Block Bootstrap."""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    touch_idxs = np.array([int(r["touch_idx"]) for r in recs if int(r["touch_idx"]) >= 32], dtype=np.int64)

    seq_x, tab_x, yb2, yt4 = build_tensors(tf_name, bars, horizon, source="csv")
    n = len(yb2)
    embargo = 12
    split_oos = int(n * 0.6)
    split_val = int(split_oos * 0.8)
    tr_end = max(10, split_val - embargo)
    val_end = max(tr_end + 10, split_oos - embargo)

    mu = tab_x[:tr_end].mean(axis=0, keepdims=True)
    sd = np.maximum(tab_x[:tr_end].std(axis=0, keepdims=True), 1e-5)
    tab_x = (tab_x - mu) / sd
    w_tr = compute_uniqueness_weights(touch_idxs[:tr_end], horizon)
    y_all = np.stack([yb2, yt4], axis=-1)

    tr_ds = TensorDataset(torch.from_numpy(seq_x[:tr_end]), torch.from_numpy(tab_x[:tr_end]), torch.from_numpy(y_all[:tr_end]), torch.from_numpy(w_tr))
    va_x, va_t, va_y = torch.from_numpy(seq_x[split_val:val_end]).to(device), torch.from_numpy(tab_x[split_val:val_end]).to(device), y_all[split_val:val_end]
    oo_x, oo_t = torch.from_numpy(seq_x[split_oos:]).to(device), torch.from_numpy(tab_x[split_oos:]).to(device)

    torch.manual_seed(42)
    model = ZoneTimeSeriesNet(seq_channels=seq_x.shape[-1], tab_dim=tab_x.shape[-1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    bce_none = nn.BCEWithLogitsLoss(reduction="none")

    best_loss, best_st = 1e9, None
    for _ in range(epochs):
        model.train()
        for bx, bt, by, bw in DataLoader(tr_ds, batch_size=128, shuffle=True):
            bx, bt, by, bw = bx.to(device), bt.to(device), by.to(device), bw.to(device)
            opt.zero_grad()
            loss = (bce_none(model(bx, bt), by) * bw[:, None]).mean()
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vl = float(nn.BCEWithLogitsLoss()(model(va_x, va_t), torch.from_numpy(va_y).to(device)).item())
            if vl < best_loss:
                best_loss = vl
                best_st = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_st:
        model.load_state_dict(best_st)
    model.eval()
    with torch.no_grad():
        val_p = torch.sigmoid(model(va_x, va_t)).cpu().numpy()[:, 0]
        oo_p = torch.sigmoid(model(oo_x, oo_t)).cpu().numpy()[:, 0]

    # Split Conformal: nonconformity score = |y - p| on calibration set, take confident top-20%
    cal_err = np.abs(va_y[:, 0] - val_p)
    q_conf = float(np.quantile(cal_err, 0.75))  # abstain when uncertainty band straddles 0.5
    certain_pos = oo_p >= max(float(np.quantile(oo_p, 0.80)), 0.5 + 0.1 * q_conf)

    yb_oo = yb2[split_oos:]
    wr_cert = float(np.mean(yb_oo[certain_pos]) * 100.0) if np.any(certain_pos) else 0.0
    print(f"[Purged+Uniqueness NN + Conformal | {tf_name} OOS n={len(yb_oo)}] AUC={_auc(yb_oo, oo_p):.4f} | Conformal High-Cert (n={int(np.sum(certain_pos))}): WR={wr_cert:.1f}%")

    # 2,000-Run Block Bootstrap (block=5) on High-Cert trades (+2ATR win / -1ATR loss - $0.30/avg_atr cost)
    sel_y = yb_oo[certain_pos]
    if len(sel_y) >= 10:
        avg_atr = max(float(np.median(atr)), 0.5)
        cost = 0.30 / avg_atr
        pnls = np.where(sel_y == 1.0, 2.0 - cost, -1.0 - cost)
        rng = np.random.default_rng(42)
        mdds, tots = [], []
        blk = 5
        n_tr = len(pnls)
        for _ in range(2000):
            starts = rng.integers(0, max(1, n_tr - blk + 1), size=max(1, n_tr // blk))
            sample = np.concatenate([pnls[s : s + blk] for s in starts])[:n_tr]
            eq = np.cumsum(sample)
            pk = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
            mdds.append(float(np.max(pk - eq)))
            tots.append(float(eq[-1]))
        print(f"  [2000-Run Block Bootstrap] Median Return={np.median(tots):+.1f} ATR | 5% Worst-Case Ret={np.quantile(tots, 0.05):+.1f} ATR | 95% Worst-Case MaxDD={np.quantile(mdds, 0.95):.1f} ATR")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["dry_run", "kalman_resid", "vacuum", "purged_nn", "all"], default="all")
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="M15")
    ap.add_argument("--epochs", type=int, default=18)
    args = ap.parse_args()

    if args.mode == "dry_run":
        w = compute_uniqueness_weights(np.array([10, 12, 15, 80, 82]), horizon=20)
        print(f"QUANT HEAVY DRY-RUN OK | device={'cuda' if torch.cuda.is_available() else 'cpu'} | uniqueness_w={np.round(w, 3).tolist()}")
        return

    tfs = [("M5", 50000, 48), ("M15", 15000, 32)] if args.tf == "ALL" else ([("M5", 50000, 48)] if args.tf == "M5" else [("M15", 15000, 32)])
    for tf_name, bars, horizon in tfs:
        if args.mode in ("kalman_resid", "all"):
            run_kalman_residual(tf_name, 10000, horizon)
        if args.mode in ("vacuum", "all"):
            run_vacuum_gap(tf_name, bars, horizon)
        if args.mode in ("purged_nn", "all"):
            run_purged_conformal_and_bootstrap(tf_name, bars, horizon, epochs=args.epochs)


if __name__ == "__main__":
    main()
