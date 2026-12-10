"""Train dedicated ZoneTimeSeriesNet (zone_ts_nn_csv_m30.pt) on causal M30 + D1 samples."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engines.neural_scorer import ZoneTimeSeriesNet, _causal_htf_ret
from engines.wyckoff_signals import compute_atr_series, compute_rsi


def main() -> None:
    df = pd.read_csv(r"F:\XAUUSD_AI_Suite\app\datasets\ICT\M30.csv")
    t_s = pd.to_datetime(df["time"], utc=True).astype("int64") // 10**9
    df["time"] = t_s
    o = df["open"].to_numpy(np.float64)
    h = df["high"].to_numpy(np.float64)
    l = df["low"].to_numpy(np.float64)
    c = df["close"].to_numpy(np.float64)
    v = df["tick_volume"].to_numpy(np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    t_sec = t_s.to_numpy(np.int64)

    atr = compute_atr_series(df, 14)
    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(len(df), dtype=np.float64)
    csum = np.cumsum(v)
    vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    utc_hr = (t_sec % 86400) / 3600.0
    utc_dow = ((t_sec // 86400) + 3) % 7
    sin_hr = np.sin(2.0 * np.pi * utc_hr / 24.0)
    cos_hr = np.cos(2.0 * np.pi * utc_hr / 24.0)
    sin_dow = np.sin(2.0 * np.pi * utc_dow / 5.0)
    cos_dow = np.cos(2.0 * np.pi * utc_dow / 5.0)
    h1_ret = _causal_htf_ret(t_sec, c, h, l, 3600)
    h4_ret = _causal_htf_ret(t_sec, c, h, l, 14400)

    tr_arr = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(tr_arr).rolling(5, min_periods=1).mean().to_numpy()
    atr20 = pd.Series(tr_arr).rolling(20, min_periods=1).mean().to_numpy()
    atr_ratio = atr5 / np.maximum(atr20, 1e-6)
    bb_std = pd.Series(c).rolling(20, min_periods=1).std().fillna(0.0).to_numpy()
    bb_width_atr = (4.0 * bb_std) / np.maximum(atr, 1e-6)
    box4_h = (pd.Series(h).rolling(4, min_periods=1).max().to_numpy() - pd.Series(l).rolling(4, min_periods=1).min().to_numpy()) / np.maximum(atr, 1e-6)
    bars_since_ext = np.zeros(len(df), dtype=np.float64)
    for i in range(10, len(df)):
        hi_i = int(np.argmax(h[i - 10 : i + 1]))
        lo_i = int(np.argmin(l[i - 10 : i + 1]))
        bars_since_ext[i] = float(min(10 - hi_i, 10 - lo_i)) / 10.0

    seqs, tabs, ys = [], [], []
    n = len(df)
    for i in range(60, n - 50):
        p = i - 5
        if l[p] == np.min(l[p - 5 : p + 6]) and (c[i] - l[p]) >= 1.2 * atr[p]:
            is_dem, zlo, zhi = True, float(l[p]), float(max(o[p], c[p]))
        elif h[p] == np.max(h[p - 5 : p + 6]) and (h[p] - c[i]) >= 1.2 * atr[p]:
            is_dem, zlo, zhi = False, float(min(o[p], c[p])), float(h[p])
        else:
            continue
        if zhi <= zlo or (zhi - zlo) > 1.8 * atr[i]:
            continue

        for ti in range(i + 1, min(i + 90, n - 35)):
            touched = (is_dem and l[ti] <= zhi) or ((not is_dem) and h[ti] >= zlo)
            if not touched:
                continue
            if ti < 32:
                break
            a = max(float(atr[ti]), 0.1)
            sgn = 1.0 if is_dem else -1.0
            mid = 0.5 * (zlo + zhi)
            ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
            broke_init = (c[ti] < zlo - 0.1 * a) if is_dem else (c[ti] > zhi + 0.1 * a)

            sl = slice(ti - 31, ti + 1)
            win_o = (o[sl] - ref) * sgn / a
            win_h = (h[sl] - ref) * sgn / a
            win_l = (l[sl] - ref) * sgn / a
            win_c = (c[sl] - ref) * sgn / a
            seq_mat = np.stack([
                win_o, np.maximum(win_h, win_l), np.minimum(win_h, win_l), win_c, win_c - win_o,
                np.maximum(h[sl] - l[sl], 1e-6) / a, np.log1p(v[sl] / np.maximum(vol_ma[sl], 1.0)),
                ((rsi[sl] - 50.0) / 50.0) * sgn, sin_hr[sl], cos_hr[sl], sin_dow[sl], cos_dow[sl],
                h1_ret[sl] * sgn, h4_ret[sl] * sgn, np.zeros(32), np.zeros(32),
                atr_ratio[sl], bb_width_atr[sl], box4_h[sl], bars_since_ext[sl],
            ], axis=-1).astype(np.float32)
            seq_mat = np.clip(seq_mat, -10.0, 10.0)

            dist_mid = float((c[ti] - mid) * sgn / a)
            spring = float(not broke_init and ((is_dem and l[ti] < zlo and c[ti] >= zlo) or ((not is_dem) and h[ti] > zhi and c[ti] <= zhi)))
            sw20 = float(not broke_init and ((is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti])) or ((not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti]))))
            net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
            vshape = float(net_disp >= 2.2)
            comp = float(float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a <= 0.75 and net_disp < 1.5)
            tab_vec = np.array([min((zhi - zlo) / a, 5.0), 0.0, dist_mid, spring, sw20, vshape, comp, float(broke_init), 0.0, 0.0], dtype=np.float32)

            # Labels: bounce >= +2xATR before -1xATR break, trend4 >= +4xATR before break
            sl_p = (zlo - 0.5 * a) if is_dem else (zhi + 0.5 * a)
            y_b, y_t4 = 0.0, 0.0
            for k in range(ti + 1, min(ti + 35, n)):
                if is_dem:
                    if l[k] <= sl_p:
                        break
                    if h[k] >= ref + 2.0 * a:
                        y_b = 1.0
                    if h[k] >= ref + 4.0 * a:
                        y_t4 = 1.0
                        break
                else:
                    if h[k] >= sl_p:
                        break
                    if l[k] <= ref - 2.0 * a:
                        y_b = 1.0
                    if l[k] <= ref - 4.0 * a:
                        y_t4 = 1.0
                        break

            seqs.append(seq_mat)
            tabs.append(tab_vec)
            ys.append([y_b, y_t4])
            break

    X_seq = np.asarray(seqs, dtype=np.float32)
    X_tab = np.asarray(tabs, dtype=np.float32)
    Y = np.asarray(ys, dtype=np.float32)
    split = int(0.8 * len(Y))
    mu = X_tab[:split].mean(axis=0, keepdims=True)
    sd = np.maximum(X_tab[:split].std(axis=0, keepdims=True), 1e-4)
    X_tab_n = (X_tab - mu) / sd

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ZoneTimeSeriesNet(seq_channels=20, tab_dim=10, hidden=64).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = nn.BCEWithLogitsLoss()

    ds_tr = TensorDataset(torch.from_numpy(X_seq[:split]), torch.from_numpy(X_tab_n[:split]), torch.from_numpy(Y[:split]))
    dl_tr = DataLoader(ds_tr, batch_size=64, shuffle=True)

    best_loss = 1e9
    best_state = None
    X_vs = torch.from_numpy(X_seq[split:]).to(device)
    X_vt = torch.from_numpy(X_tab_n[split:]).to(device)
    Y_v = torch.from_numpy(Y[split:]).to(device)

    for epoch in range(18):
        model.train()
        for bs, bt, by in dl_tr:
            opt.zero_grad()
            out = model(bs.to(device), bt.to(device))
            loss = loss_fn(out, by.to(device))
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            v_logits = model(X_vs, X_vt)
            v_loss = float(loss_fn(v_logits, Y_v).item())
            probs = torch.sigmoid(v_logits[:, 0]).cpu().numpy()
            if v_loss < best_loss:
                best_loss = v_loss
                best_state = {k: v.cpu() for k, v in model.state_dict().items()}

    y_val = Y[split:, 0]
    hi_mask = probs >= 0.55
    hi_wr = float(y_val[hi_mask].mean()) if hi_mask.any() else 0.0
    base_wr = float(y_val.mean())

    out_path = Path(r"F:\XAUUSD_AI_Suite\app\models\zone_ts_nn_csv_m30.pt")
    torch.save({"state_dict": best_state, "tab_mean": mu.squeeze(0), "tab_std": sd.squeeze(0)}, out_path)
    print(f"Trained M30 NN on {len(Y)} samples (train={split}, val={len(Y)-split}) -> saved {out_path.name}")
    print(f"Val Base Bounce Rate = {base_wr:.1%} | NN>=0.55 Bounce Rate = {hi_wr:.1%} (n={int(hi_mask.sum())}) | best_val_loss={best_loss:.4f}")


if __name__ == "__main__":
    main()
