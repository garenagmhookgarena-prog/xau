"""Causal Time-Series Neural Network Scorer (ZoneTimeSeriesNet inference) for app/.

Provides `score_zone_neural(df, zone, dxy_df=None, xag_df=None)` returning:
  - `nn_available`: bool
  - `nn_prob_bounce`: float in [0, 1] (probability of >= +2xATR bounce)
  - `nn_prob_trend4`: float in [0, 1] (probability of >= +4xATR trend)
Gracefully falls back to `nn_available=False` if torch or model weights are absent.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

from config import ROOT
from engines.wyckoff_signals import compute_atr_series, compute_rsi

try:
    import torch
    import torch.nn as nn
    _HAS_TORCH = True
except Exception:
    _HAS_TORCH = False

_MODEL_CACHE: dict[str, tuple[Any, np.ndarray, np.ndarray]] = {}


if _HAS_TORCH:
    class ZoneTimeSeriesNet(nn.Module):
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
            self.gru = nn.GRU(input_size=hidden, hidden_size=hidden, num_layers=1, batch_first=True, bidirectional=False)
            self.attn = nn.MultiheadAttention(embed_dim=hidden, num_heads=4, dropout=0.1, batch_first=True)
            self.norm = nn.LayerNorm(hidden)
            self.tab_net = nn.Sequential(nn.Linear(tab_dim, 32), nn.GELU(), nn.Dropout(0.15))
            self.head = nn.Sequential(nn.Linear(hidden + 32, 64), nn.GELU(), nn.Dropout(0.20), nn.Linear(64, 2))

        def forward(self, seq_x: torch.Tensor, tab_x: torch.Tensor) -> torch.Tensor:
            x = self.conv(seq_x.transpose(1, 2)).transpose(1, 2)
            gru_out, _ = self.gru(x)
            T = gru_out.size(1)
            mask = torch.triu(torch.ones(T, T, device=gru_out.device, dtype=torch.bool), diagonal=1)
            attn_out, _ = self.attn(gru_out, gru_out, gru_out, attn_mask=mask)
            fused = self.norm(gru_out + attn_out)[:, -1, :]
            return self.head(torch.cat([fused, self.tab_net(tab_x)], dim=-1))


def _load_nn_model(tf_name: str) -> tuple[Any, np.ndarray, np.ndarray] | None:
    if not _HAS_TORCH:
        return None
    if tf_name == "M30" and (ROOT / "models" / "zone_ts_nn_csv_m30.pt").exists():
        tf_key = "m30"
    else:
        tf_key = "m15" if tf_name in ("M15", "M30", "H1", "H4", "D1") else "m5"
    if tf_key in _MODEL_CACHE:
        return _MODEL_CACHE[tf_key]
    pt_path = ROOT / "models" / f"zone_ts_nn_csv_{tf_key}.pt"
    if not pt_path.exists():
        return None
    try:
        ckpt = torch.load(pt_path, map_location="cpu", weights_only=False)
        model = ZoneTimeSeriesNet(seq_channels=20, tab_dim=10, hidden=64)
        model.load_state_dict(ckpt["state_dict"])
        model.eval()
        mu = np.asarray(ckpt["tab_mean"], dtype=np.float32)
        sd = np.asarray(ckpt["tab_std"], dtype=np.float32)
        _MODEL_CACHE[tf_key] = (model, mu, sd)
        return _MODEL_CACHE[tf_key]
    except Exception:
        return None


def _causal_htf_ret(t_sec: np.ndarray, c: np.ndarray, h: np.ndarray, l: np.ndarray, tf_sec: int) -> np.ndarray:
    n = len(c)
    out = np.zeros(n, dtype=np.float64)
    bucket = t_sec // tf_sec
    cur_b = bucket[0]
    b_o, b_h, b_l, b_c = c[0], h[0], l[0], c[0]
    tr_hist: list[float] = []
    last_val = 0.0
    for i in range(n):
        if bucket[i] != cur_b:
            tr_hist.append(max(b_h - b_l, 1e-6))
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


def score_zone_neural(
    df: pd.DataFrame,
    zone: dict[str, Any],
    touch_idx: int | None = None,
    dxy_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Run ZoneTimeSeriesNet inference on a zone at `touch_idx` (defaults to latest closed bar)."""
    fallback = {"nn_available": False, "nn_prob_bounce": 0.5, "nn_prob_trend4": 0.25}
    if df is None or len(df) < 35:
        return fallback
    loaded = _load_nn_model(str(zone.get("timeframe", "M5")))
    if loaded is None:
        return fallback

    model, mu, sd = loaded
    n = len(df)
    ti = (n - 1) if touch_idx is None else int(touch_idx)
    if ti < 31 or ti >= n:
        return fallback

    t_sec = df["time"].to_numpy(dtype=np.int64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(n)

    atr = compute_atr_series(df, 14)
    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(n, dtype=np.float64)
    csum = np.cumsum(v)
    vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    a = max(float(atr[ti]), 0.1)
    is_dem = zone["type"] == "DEMAND"
    sgn = 1.0 if is_dem else -1.0
    zlo, zhi = float(zone["low"]), float(zone["high"])
    mid = 0.5 * (zlo + zhi)
    ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
    broke_init = (c[ti] < zlo - 0.1 * a) if is_dem else (c[ti] > zhi + 0.1 * a)

    utc_hr = (t_sec % 86400) / 3600.0
    utc_dow = ((t_sec // 86400) + 3) % 7
    sin_hr = np.sin(2.0 * np.pi * utc_hr / 24.0)
    cos_hr = np.cos(2.0 * np.pi * utc_hr / 24.0)
    sin_dow = np.sin(2.0 * np.pi * utc_dow / 5.0)
    cos_dow = np.cos(2.0 * np.pi * utc_dow / 5.0)

    h1_ret = _causal_htf_ret(t_sec, c, h, l, 3600)
    h4_ret = _causal_htf_ret(t_sec, c, h, l, 14400)

    dxy_ret = np.zeros(n, dtype=np.float64)
    dxy_ok = 0.0
    if dxy_df is not None and len(dxy_df) >= 20:
        dt = dxy_df["time"].to_numpy(dtype=np.int64)
        dc = dxy_df["close"].to_numpy(dtype=np.float64)
        dh = dxy_df["high"].to_numpy(dtype=np.float64)
        dl = dxy_df["low"].to_numpy(dtype=np.float64)
        datr = pd.Series(np.maximum(dh - dl, 1e-6)).rolling(14, min_periods=1).mean().to_numpy()
        dret = np.zeros(len(dc), dtype=np.float64)
        dret[1:] = (dc[1:] - dc[:-1]) / np.maximum(datr[1:], 1e-6)
        idx = np.searchsorted(dt, t_sec, side="right") - 1
        valid = (idx >= 0) & (np.abs(t_sec - dt[np.maximum(idx, 0)]) <= 3600)
        dxy_ret = np.where(valid, dret[np.maximum(idx, 0)], 0.0)
        dxy_ok = float(valid[ti])

    tr_arr = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(tr_arr).rolling(5, min_periods=1).mean().to_numpy()
    atr20 = pd.Series(tr_arr).rolling(20, min_periods=1).mean().to_numpy()
    atr_ratio = atr5 / np.maximum(atr20, 1e-6)
    bb_std = pd.Series(c).rolling(20, min_periods=1).std().fillna(0.0).to_numpy()
    bb_width_atr = (4.0 * bb_std) / np.maximum(atr, 1e-6)
    box4_h = (pd.Series(h).rolling(4, min_periods=1).max().to_numpy() - pd.Series(l).rolling(4, min_periods=1).min().to_numpy()) / np.maximum(atr, 1e-6)
    bars_since_ext = np.zeros(n, dtype=np.float64)
    for i in range(max(10, ti - 31), ti + 1):
        hi_i = int(np.argmax(h[i - 10 : i + 1]))
        lo_i = int(np.argmin(l[i - 10 : i + 1]))
        bars_since_ext[i] = float(min(10 - hi_i, 10 - lo_i)) / 10.0

    sl = slice(ti - 31, ti + 1)
    win_o = (o[sl] - ref) * sgn / a
    win_h = (h[sl] - ref) * sgn / a
    win_l = (l[sl] - ref) * sgn / a
    win_c = (c[sl] - ref) * sgn / a
    seq_mat = np.stack(
        [
            win_o, np.maximum(win_h, win_l), np.minimum(win_h, win_l), win_c, win_c - win_o,
            np.maximum(h[sl] - l[sl], 1e-6) / a, np.log1p(v[sl] / np.maximum(vol_ma[sl], 1.0)),
            ((rsi[sl] - 50.0) / 50.0) * sgn, sin_hr[sl], cos_hr[sl], sin_dow[sl], cos_dow[sl],
            h1_ret[sl] * sgn, h4_ret[sl] * sgn, -dxy_ret[sl] * sgn, np.zeros(32, dtype=np.float64),
            atr_ratio[sl], bb_width_atr[sl], box4_h[sl], bars_since_ext[sl],
        ],
        axis=-1,
    ).astype(np.float32)
    seq_mat = np.clip(seq_mat, -10.0, 10.0)[None, :, :]

    dist_mid = float((c[ti] - mid) * sgn / a)
    spring = float(not broke_init and ((is_dem and l[ti] < zlo and c[ti] >= zlo) or ((not is_dem) and h[ti] > zhi and c[ti] <= zhi)))
    sw20 = float(not broke_init and ((is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti])) or ((not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti]))))
    net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
    vshape = float(net_disp >= 2.2)
    comp = float(float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a <= 0.75 and net_disp < 1.5)
    tab_vec = np.array(
        [[min((zhi - zlo) / a, 5.0), 0.0, dist_mid, spring, sw20, vshape, comp, float(broke_init), dxy_ok, 0.0]],
        dtype=np.float32,
    )
    tab_norm = (tab_vec - mu) / sd

    with torch.no_grad():
        logits = model(torch.from_numpy(seq_mat), torch.from_numpy(tab_norm))
        probs = torch.sigmoid(logits).squeeze(0).numpy()

    return {
        "nn_available": True,
        "nn_prob_bounce": round(float(probs[0]), 4),
        "nn_prob_trend4": round(float(probs[1]), 4),
        "touch_idx": ti,
    }
