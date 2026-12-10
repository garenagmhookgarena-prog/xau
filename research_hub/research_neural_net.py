"""Central Time-Series, Multi-Timeframe & Multi-Asset Neural Network for XAUUSD Zone Research.

Architecture (`ZoneTimeSeriesNet`):
  - Strictly causal 32-bar sequence [ti-31 .. ti] (forward temporal order preserved)
  - 1D-CNN + Uni-directional GRU + Causal Multi-Head Self-Attention
  - 16 sequence channels:
      [0..7]   XAU Price/Body/Range/LogVol/RSI (ATR-normalized & direction-signed)
      [8..11]  Cyclical Time Encoding (sin/cos UTC hour, sin/cos day-of-week)
      [12..13] Multi-Timeframe (closed H1 & H4 return/momentum)
      [14..15] Multi-Asset (DXYm inverse return & XAGUSDm return, causally aligned)
  - Tabular branch: zone geometry + Wyckoff + Sweep + MTF/Multi-Asset availability

Usage:
  python research_neural_net.py --dry-run --source mt5_cache
  python research_neural_net.py --tf ALL --source csv --epochs 20
  python research_neural_net.py --tf M15 --source mt5_cache --epochs 25
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import CACHE, compute_atr, load_csv, scan_touches
from research_wyckoff_rsi import compute_rsi


class ZoneTimeSeriesNet(nn.Module):
    """Causal 1D-CNN + Uni-directional GRU + Causal Self-Attention + Tabular Fusion."""

    def __init__(self, seq_channels: int = 20, tab_dim: int = 10, hidden: int = 64) -> None:
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(seq_channels, 32, kernel_size=3, padding=1),
            nn.GELU(),
            nn.BatchNorm1d(32),
            nn.Conv1d(32, hidden, kernel_size=3, padding=1),
            nn.GELU(),
            nn.BatchNorm1d(hidden),
        )
        # Uni-directional GRU strictly preserves before -> after temporal order
        self.gru = nn.GRU(
            input_size=hidden,
            hidden_size=hidden,
            num_layers=1,
            batch_first=True,
            bidirectional=False,
        )
        self.attn = nn.MultiheadAttention(embed_dim=hidden, num_heads=4, dropout=0.1, batch_first=True)
        self.norm = nn.LayerNorm(hidden)
        self.tab_net = nn.Sequential(
            nn.Linear(tab_dim, 32),
            nn.GELU(),
            nn.Dropout(0.15),
        )
        self.head = nn.Sequential(
            nn.Linear(hidden + 32, 64),
            nn.GELU(),
            nn.Dropout(0.20),
            nn.Linear(64, 2),  # [logit_bounce_2atr, logit_trend_4atr]
        )

    def forward(self, seq_x: torch.Tensor, tab_x: torch.Tensor) -> torch.Tensor:
        x = self.conv(seq_x.transpose(1, 2)).transpose(1, 2)  # (B, T, H)
        gru_out, _ = self.gru(x)
        T = gru_out.size(1)
        causal_mask = torch.triu(torch.ones(T, T, device=gru_out.device, dtype=torch.bool), diagonal=1)
        attn_out, _ = self.attn(gru_out, gru_out, gru_out, attn_mask=causal_mask)
        fused_seq = self.norm(gru_out + attn_out)[:, -1, :]
        tab_feat = self.tab_net(tab_x)
        return self.head(torch.cat([fused_seq, tab_feat], dim=-1))


def _load_source_df(tf_name: str, bars: int, source: str) -> pd.DataFrame:
    if source == "mt5_cache":
        p = CACHE / f"MT5_XAUUSDm_{tf_name}.csv"
        df = pd.read_csv(p)
        if "time" in df.columns:
            df["time"] = pd.to_numeric(df["time"], errors="coerce").astype("int64")
        return df.tail(bars).reset_index(drop=True)
    return load_csv(tf_name, bars)


def _causal_htf_returns(t_sec: np.ndarray, c: np.ndarray, h: np.ndarray, l: np.ndarray, tf_sec: int) -> np.ndarray:
    """For each bar i, return the latest CLOSED HTF bar's (close - open) / ATR_htf."""
    n = len(c)
    out = np.zeros(n, dtype=np.float64)
    bucket = t_sec // tf_sec
    cur_b = bucket[0]
    b_o, b_h, b_l, b_c = c[0], h[0], l[0], c[0]
    tr_hist = []
    last_val = 0.0
    for i in range(n):
        if bucket[i] != cur_b:
            tr = max(b_h - b_l, 1e-6)
            tr_hist.append(tr)
            htf_atr = float(np.mean(tr_hist[-14:]))
            last_val = (b_c - b_o) / max(htf_atr, 1e-6)
            cur_b = bucket[i]
            b_o, b_h, b_l, b_c = c[i], h[i], l[i], c[i]
        else:
            b_h = max(b_h, h[i])
            b_l = min(b_l, l[i])
            b_c = c[i]
        out[i] = last_val
    return out


def _align_ref_asset(target_t: np.ndarray, symbol: str, tf_name: str) -> tuple[np.ndarray, np.ndarray]:
    """Causally align reference asset (DXYm / XAGUSDm) backward-only: returns (ret_atr, avail_mask)."""
    p = CACHE / f"MT5_{symbol}_{tf_name}.csv"
    n = len(target_t)
    if not p.exists():
        return np.zeros(n, dtype=np.float64), np.zeros(n, dtype=np.float64)
    rdf = pd.read_csv(p)
    rt = pd.to_numeric(rdf["time"], errors="coerce").to_numpy(dtype=np.int64)
    rc = rdf["close"].to_numpy(dtype=np.float64)
    rh = rdf["high"].to_numpy(dtype=np.float64)
    rl = rdf["low"].to_numpy(dtype=np.float64)
    ratr = pd.Series(np.maximum(rh - rl, 1e-6)).rolling(14, min_periods=1).mean().to_numpy()
    rret = np.zeros(len(rc), dtype=np.float64)
    rret[1:] = (rc[1:] - rc[:-1]) / np.maximum(ratr[1:], 1e-6)

    idx = np.searchsorted(rt, target_t, side="right") - 1
    valid = (idx >= 0) & (np.abs(target_t - rt[np.maximum(idx, 0)]) <= 3600)
    aligned = np.where(valid, rret[np.maximum(idx, 0)], 0.0)
    return aligned, valid.astype(np.float64)


def build_tensors(
    tf_name: str, bars: int, horizon: int, source: str = "csv", seq_len: int = 32
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build strictly causal Time-Series + MTF + Multi-Asset tensors."""
    df = _load_source_df(tf_name, bars, source)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)

    t_sec = df["time"].to_numpy(dtype=np.int64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    n = len(df)
    ext_h = horizon * 2

    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(n, dtype=np.float64)
    if n > 20:
        csum = np.cumsum(v)
        vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    # Cyclical Time features (UTC hour & day-of-week)
    utc_hr = ((t_sec % 86400) / 3600.0)
    utc_dow = (((t_sec // 86400) + 3) % 7)  # 1970-01-01 was Thursday (3)
    sin_hr = np.sin(2.0 * np.pi * utc_hr / 24.0)
    cos_hr = np.cos(2.0 * np.pi * utc_hr / 24.0)
    sin_dow = np.sin(2.0 * np.pi * utc_dow / 5.0)
    cos_dow = np.cos(2.0 * np.pi * utc_dow / 5.0)

    # Multi-Timeframe causal H1 & H4 returns
    h1_ret = _causal_htf_returns(t_sec, c, h, l, 3600)
    h4_ret = _causal_htf_returns(t_sec, c, h, l, 14400)

    # Multi-Asset causal alignment (DXYm inverse + XAGUSDm)
    dxy_ret, dxy_ok = _align_ref_asset(t_sec, "DXYm", tf_name)
    xag_ret, xag_ok = _align_ref_asset(t_sec, "XAGUSDm", tf_name)

    # Squeeze & Time-Decay features (strictly causal)
    tr_arr = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(tr_arr).rolling(5, min_periods=1).mean().to_numpy()
    atr20 = pd.Series(tr_arr).rolling(20, min_periods=1).mean().to_numpy()
    atr_ratio = atr5 / np.maximum(atr20, 1e-6)
    bb_std = pd.Series(c).rolling(20, min_periods=1).std().fillna(0.0).to_numpy()
    bb_width_atr = (4.0 * bb_std) / np.maximum(atr, 1e-6)
    box4_h = (pd.Series(h).rolling(4, min_periods=1).max().to_numpy() - pd.Series(l).rolling(4, min_periods=1).min().to_numpy()) / np.maximum(atr, 1e-6)
    # Bars since last 10-bar high/low extreme (stagnation / time-decay proxy)
    bars_since_ext = np.zeros(n, dtype=np.float64)
    for i in range(10, n):
        hi_idx = int(np.argmax(h[i - 10 : i + 1]))
        lo_idx = int(np.argmin(l[i - 10 : i + 1]))
        bars_since_ext[i] = float(min(10 - hi_idx, 10 - lo_idx)) / 10.0

    seq_list, tab_list, yb2_list, yt4_list = [], [], [], []
    for r in recs:
        ti = int(r["touch_idx"])
        if ti < max(seq_len, 30):
            continue
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        sgn = 1.0 if is_dem else -1.0
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        b2 = 1.0 if int(r.get("bounce_2_atr", 0)) == 1 else 0.0
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                if fav > best_atr:
                    best_atr = fav
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        t4 = 1.0 if best_atr >= 4.0 else 0.0

        sl = slice(ti - seq_len + 1, ti + 1)
        win_o = (o[sl] - ref) * sgn / a
        win_h = (h[sl] - ref) * sgn / a
        win_l = (l[sl] - ref) * sgn / a
        win_c = (c[sl] - ref) * sgn / a
        fav_ext = np.maximum(win_h, win_l)
        adv_ext = np.minimum(win_h, win_l)
        body_dir = win_c - win_o
        rng = np.maximum(h[sl] - l[sl], 1e-6) / a
        log_vol = np.log1p(v[sl] / np.maximum(vol_ma[sl], 1.0))
        rsi_signed = ((rsi[sl] - 50.0) / 50.0) * sgn
        dist_mid = (c[sl] - mid) * sgn / a

        seq_mat = np.stack(
            [
                win_o, fav_ext, adv_ext, win_c, body_dir, rng, log_vol, rsi_signed,
                sin_hr[sl], cos_hr[sl], sin_dow[sl], cos_dow[sl],
                h1_ret[sl] * sgn, h4_ret[sl] * sgn,
                -dxy_ret[sl] * sgn, xag_ret[sl] * sgn,
                atr_ratio[sl], bb_width_atr[sl], box4_h[sl], bars_since_ext[sl],
            ],
            axis=-1,
        ).astype(np.float32)
        seq_mat = np.clip(seq_mat, -10.0, 10.0)

        width_atr = min((zhi - zlo) / a, 5.0)
        mitig = float(r.get("mitigation_pct", 0.0) or 0.0) / 100.0
        spring = 1.0 if (not broke_init and ((is_dem and l[ti] < zlo and c[ti] >= zlo) or ((not is_dem) and h[ti] > zhi and c[ti] <= zhi))) else 0.0
        sw20 = 1.0 if (not broke_init and ((is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti])) or ((not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti])))) else 0.0
        net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
        vshape = 1.0 if net_disp >= 2.2 else 0.0
        comp = 1.0 if (float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a <= 0.75 and net_disp < 1.5) else 0.0

        tab_vec = np.array(
            [
                width_atr, mitig, float(dist_mid[-1]), spring, sw20,
                vshape, comp, float(broke_init), float(dxy_ok[ti]), float(xag_ok[ti]),
            ],
            dtype=np.float32,
        )

        seq_list.append(seq_mat)
        tab_list.append(tab_vec)
        yb2_list.append(b2)
        yt4_list.append(t4)

    return (
        np.stack(seq_list, axis=0),
        np.stack(tab_list, axis=0),
        np.asarray(yb2_list, dtype=np.float32),
        np.asarray(yt4_list, dtype=np.float32),
    )


def _auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    pos = y_prob[y_true == 1]
    neg = y_prob[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return 0.5
    diff = pos[:, None] - neg[None, :]
    return float(np.mean((diff > 0) + 0.5 * (diff == 0)))


def train_and_eval(tf_name: str, bars: int, horizon: int, source: str = "csv", epochs: int = 20, batch_size: int = 128) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    seq_x, tab_x, yb2, yt4 = build_tensors(tf_name, bars, horizon, source=source)
    n = len(yb2)
    split_oos = int(n * 0.6)
    split_val = int(split_oos * 0.8)

    mu = tab_x[:split_val].mean(axis=0, keepdims=True)
    sd = np.maximum(tab_x[:split_val].std(axis=0, keepdims=True), 1e-5)
    tab_x = (tab_x - mu) / sd

    y_all = np.stack([yb2, yt4], axis=-1)
    tr_ds = TensorDataset(torch.from_numpy(seq_x[:split_val]), torch.from_numpy(tab_x[:split_val]), torch.from_numpy(y_all[:split_val]))
    va_ds = TensorDataset(torch.from_numpy(seq_x[split_val:split_oos]), torch.from_numpy(tab_x[split_val:split_oos]), torch.from_numpy(y_all[split_val:split_oos]))
    oo_seq = torch.from_numpy(seq_x[split_oos:]).to(device)
    oo_tab = torch.from_numpy(tab_x[split_oos:]).to(device)

    tr_loader = DataLoader(tr_ds, batch_size=batch_size, shuffle=True)
    model = ZoneTimeSeriesNet(seq_channels=seq_x.shape[-1], tab_dim=tab_x.shape[-1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    crit = nn.BCEWithLogitsLoss()

    best_loss = 1e9
    best_state = None
    for _ in range(1, epochs + 1):
        model.train()
        for bx, bt, by in tr_loader:
            bx, bt, by = bx.to(device), bt.to(device), by.to(device)
            opt.zero_grad()
            loss = crit(model(bx, bt), by)
            loss.backward()
            opt.step()

        model.eval()
        with torch.no_grad():
            vx, vt, vy = va_ds.tensors
            vloss = float(crit(model(vx.to(device), vt.to(device)), vy.to(device)).item())
            if vloss < best_loss:
                best_loss = vloss
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        probs = torch.sigmoid(model(oo_seq, oo_tab)).cpu().numpy()

    y_oo_b2 = yb2[split_oos:]
    y_oo_t4 = yt4[split_oos:]
    p_b2, p_t4 = probs[:, 0], probs[:, 1]
    top20_wr = float(np.mean(y_oo_b2[p_b2 >= np.quantile(p_b2, 0.80)]) * 100.0)
    top10_wr = float(np.mean(y_oo_b2[p_b2 >= np.quantile(p_b2, 0.90)]) * 100.0)
    t4_top20 = float(np.mean(y_oo_t4[p_t4 >= np.quantile(p_t4, 0.80)]) * 100.0)

    out_path = HUB_DIR / "results" / f"zone_ts_nn_{source}_{tf_name.lower()}.pt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": best_state, "tab_mean": mu, "tab_std": sd}, out_path)

    print(
        f"[{tf_name} | {source} OOS n={len(y_oo_b2)}] device={device} | "
        f"AUC(b2)={_auc(y_oo_b2, p_b2):.4f} | Top20% WR={top20_wr:.1f}% | Top10% WR={top10_wr:.1f}% (base={np.mean(y_oo_b2)*100:.1f}%) | "
        f"AUC(t4)={_auc(y_oo_t4, p_t4):.4f} | Top20% Trend4={t4_top20:.1f}% (base={np.mean(y_oo_t4)*100:.1f}%)"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="ALL")
    ap.add_argument("--source", choices=["csv", "mt5_cache"], default="csv")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true", help="Build 1 batch & test forward pass without full training.")
    args = ap.parse_args()

    if args.dry_run:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        seq_x, tab_x, yb2, yt4 = build_tensors("M15", 10000 if args.source == "mt5_cache" else 15000, 32, source=args.source)
        m = ZoneTimeSeriesNet(seq_channels=seq_x.shape[-1], tab_dim=tab_x.shape[-1]).to(device)
        with torch.no_grad():
            out = m(torch.from_numpy(seq_x[:16]).to(device), torch.from_numpy(tab_x[:16]).to(device))
        dxy_cov = float(tab_x[:, 8].mean() * 100.0)
        xag_cov = float(tab_x[:, 9].mean() * 100.0)
        print(
            f"DRY-RUN OK ({args.source}) | device={device} | seq={seq_x.shape} | tab={tab_x.shape} | "
            f"DXY_cov={dxy_cov:.1f}% | XAG_cov={xag_cov:.1f}% | out={tuple(out.shape)} | base_b2={yb2.mean()*100:.1f}% | base_t4={yt4.mean()*100:.1f}%"
        )
        return

    if args.tf in ("M5", "ALL"):
        train_and_eval("M5", 10000 if args.source == "mt5_cache" else 50000, 48, source=args.source, epochs=args.epochs)
    if args.tf in ("M15", "ALL"):
        train_and_eval("M15", 10000 if args.source == "mt5_cache" else 15000, 32, source=args.source, epochs=args.epochs)


if __name__ == "__main__":
    main()
