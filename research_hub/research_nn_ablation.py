"""Central Research File: Neural Network Ablation & Benchmark Runner.

Compares feature subsets on ZoneTimeSeriesNet:
  1. XAU Price Only (channels 0..7)
  2. + Cyclical Time (channels 0..11)
  3. + Multi-Timeframe H1/H4 (channels 0..13)
  4. + Multi-Asset DXYm/XAGUSDm (channels 0..15)
  5. + Squeeze & Time-Decay (all 20 channels)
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

from research_neural_net import ZoneTimeSeriesNet, _auc, build_tensors


def run_ablation(tf_name: str, bars: int, horizon: int, source: str, epochs: int = 12) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    seq_full, tab_x, yb2, yt4 = build_tensors(tf_name, bars, horizon, source=source)
    n = len(yb2)
    split_oos = int(n * 0.6)
    split_val = int(split_oos * 0.8)

    mu = tab_x[:split_val].mean(axis=0, keepdims=True)
    sd = np.maximum(tab_x[:split_val].std(axis=0, keepdims=True), 1e-5)
    tab_x = (tab_x - mu) / sd
    y_all = np.stack([yb2, yt4], axis=-1)

    configs = [
        ("1. XAU Price Only (8ch)", 8),
        ("2. + Time Encoding (12ch)", 12),
        ("3. + MTF H1/H4 (14ch)", 14),
        ("4. + Multi-Asset (16ch)", 16),
        ("5. + Squeeze & TimeDecay (20ch)", 20),
    ]
    print(f"\n=== NN ABLATION ({tf_name} | {source} | OOS n={n - split_oos}) ===")
    for label, ch in configs:
        torch.manual_seed(42)
        sx = seq_full[:, :, :ch]
        tr_ds = TensorDataset(torch.from_numpy(sx[:split_val]), torch.from_numpy(tab_x[:split_val]), torch.from_numpy(y_all[:split_val]))
        va_x = torch.from_numpy(sx[split_val:split_oos]).to(device)
        va_t = torch.from_numpy(tab_x[split_val:split_oos]).to(device)
        va_y = torch.from_numpy(y_all[split_val:split_oos]).to(device)
        oo_x = torch.from_numpy(sx[split_oos:]).to(device)
        oo_t = torch.from_numpy(tab_x[split_oos:]).to(device)

        model = ZoneTimeSeriesNet(seq_channels=ch, tab_dim=tab_x.shape[-1]).to(device)
        opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
        crit = nn.BCEWithLogitsLoss()
        loader = DataLoader(tr_ds, batch_size=128, shuffle=True)

        best_loss, best_st = 1e9, None
        for _ in range(epochs):
            model.train()
            for bx, bt, by in loader:
                bx, bt, by = bx.to(device), bt.to(device), by.to(device)
                opt.zero_grad()
                loss = crit(model(bx, bt), by)
                loss.backward()
                opt.step()
            model.eval()
            with torch.no_grad():
                vl = float(crit(model(va_x, va_t), va_y).item())
                if vl < best_loss:
                    best_loss = vl
                    best_st = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

        if best_st:
            model.load_state_dict(best_st)
        model.eval()
        with torch.no_grad():
            probs = torch.sigmoid(model(oo_x, oo_t)).cpu().numpy()

        yb, yt = yb2[split_oos:], yt4[split_oos:]
        pb, pt = probs[:, 0], probs[:, 1]
        top20_b2 = float(np.mean(yb[pb >= np.quantile(pb, 0.80)]) * 100.0)
        top20_t4 = float(np.mean(yt[pt >= np.quantile(pt, 0.80)]) * 100.0)
        print(f"  {label:<32} | AUC(b2)={_auc(yb, pb):.4f} Top20={top20_b2:>5.1f}% | AUC(t4)={_auc(yt, pt):.4f} Top20={top20_t4:>5.1f}%")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", choices=["M5", "M15", "ALL"], default="M15")
    ap.add_argument("--source", choices=["csv", "mt5_cache"], default="mt5_cache")
    ap.add_argument("--epochs", type=int, default=12)
    args = ap.parse_args()

    if args.tf in ("M5", "ALL"):
        run_ablation("M5", 10000 if args.source == "mt5_cache" else 50000, 48, args.source, args.epochs)
    if args.tf in ("M15", "ALL"):
        run_ablation("M15", 10000 if args.source == "mt5_cache" else 15000, 32, args.source, args.epochs)


if __name__ == "__main__":
    main()
