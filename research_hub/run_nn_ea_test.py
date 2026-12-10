"""$1,000 EA Backtest: Neural Network (ZoneTimeSeriesNet) + Master Wyckoff + Asym-1 on M5 & M15.

Compares:
  1. Without NN (Master Wyckoff + Asym-1, RR 1:3, 1% Risk, $0.30/oz cost)
  2. With NN Gate (score_zone_neural nn_prob_bounce >= 0.55)
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
APP_DIR = HUB_DIR.parent / "app"
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(APP_DIR))

from hub.core import compute_atr, load_csv, scan_touches
from research_wyckoff_rsi import compute_rsi
from engines.neural_scorer import score_zone_neural


def run_sim(tf: str, bars: int, use_nn: bool, nn_thresh: float = 0.55) -> None:
    df = load_csv(tf, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=16)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    rsi = compute_rsi(c, 14)

    bal, peak, max_dd, wins, losses, last_ex = 1000.0, 1000.0, 0.0, 0, 0, -1
    for r in recs:
        ti = int(r["touch_idx"])
        if ti < 65 or ti >= n - 35 or ti <= last_ex:
            continue
        a = max(float(atr[ti]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)

        spring = (is_dem and l[ti] < np.min(l[ti - 12 : ti]) and c[ti] >= zlo) or (
            (not is_dem) and h[ti] > np.max(h[ti - 12 : ti]) and c[ti] <= zhi
        )
        flip_bar = -1
        for k in range(ti + 1, min(n, ti + 4)):
            if (is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k]))) or (
                (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k]))
            ):
                flip_bar = k
                break
        if not (spring and flip_bar != -1):
            continue

        wt = (is_dem and c[ti] > c[ti - 20]) or ((not is_dem) and c[ti] < c[ti - 20])
        hm3 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))
        if (not wt) and (not hm3):
            continue

        if use_nn:
            zone = {"type": r["type"], "low": zlo, "high": zhi, "timeframe": tf}
            nn = score_zone_neural(df, zone, touch_idx=ti)
            if nn.get("nn_available") and float(nn.get("nn_prob_bounce", 0.0)) < nn_thresh:
                continue

        eb = max(flip_bar, ti + 3) if (not wt) else flip_bar
        if eb >= n - 32:
            continue

        ep = float(c[eb])
        sl_px = (min(zlo - 0.1 * a, ep - 1.0 * a)) if is_dem else (max(zhi + 0.1 * a, ep + 1.0 * a))
        sl_d = max(abs(ep - sl_px), 0.5 * a)
        tp_px = (ep + 3.0 * sl_d) if is_dem else (ep - 3.0 * sl_d)
        lot = max(0.01, round((bal * 0.01) / (sl_d * 100.0), 2))
        cost = 0.30 * lot * 100.0

        pnl, ex_b = None, min(n - 1, eb + 32)
        for k in range(eb + 1, min(n, eb + 33)):
            if is_dem:
                if l[k] <= sl_px:
                    pnl, ex_b = -sl_d * lot * 100.0, k
                    break
                if h[k] >= tp_px:
                    pnl, ex_b = 3.0 * sl_d * lot * 100.0, k
                    break
            else:
                if h[k] >= sl_px:
                    pnl, ex_b = -sl_d * lot * 100.0, k
                    break
                if l[k] <= tp_px:
                    pnl, ex_b = 3.0 * sl_d * lot * 100.0, k
                    break
        if pnl is None:
            pnl = ((c[ex_b] - ep) if is_dem else (ep - c[ex_b])) * lot * 100.0

        last_ex = ex_b
        net = pnl - cost
        bal += net
        if net > 0:
            wins += 1
        else:
            losses += 1
        peak = max(peak, bal)
        max_dd = max(max_dd, (peak - bal) / peak * 100.0)

    tot = wins + losses
    wr = (wins / tot * 100.0) if tot else 0.0
    tag = f"NN>={nn_thresh:.2f}" if use_nn else "No NN    "
    print(f"{tf:3s} | {tag} | Trades={tot:3d} (W={wins:3d}, L={losses:3d}) | WR={wr:5.1f}% | Final=${bal:8.2f} ({(bal-1000)/10:+6.1f}%) | MaxDD={max_dd:5.1f}%")


if __name__ == "__main__":
    print("=== $1,000 EA BACKTEST: NEURAL NETWORK (ZoneTimeSeriesNet) + MASTER WYCKOFF ===")
    run_sim("M5", 50000, use_nn=False)
    run_sim("M5", 50000, use_nn=True, nn_thresh=0.55)
    run_sim("M15", 15000, use_nn=False)
    run_sim("M15", 15000, use_nn=True, nn_thresh=0.55)
