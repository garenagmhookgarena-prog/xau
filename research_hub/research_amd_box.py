"""Causal OOS Backtest: ICT AMD Box (Power of 3: Accumulation -> Manipulation -> Distribution) on XAUUSD.

- Accumulation Box: Asian Session 00:00-06:00 UTC (07:00-13:00 TH) High/Low
- Manipulation (Judas Swing): Sweep above/below Asia Box during 06:00-15:00 UTC and reclaim inside
- Distribution: Target 1.0x / 1.5x / 2.0x Asia Box width in opposite direction
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv


def run_amd_backtest(tf: str, bars: int) -> None:
    df = load_csv(tf, bars)
    atr = compute_atr(df, 14)
    ts = pd.to_datetime(df["time"], unit="s", utc=True)
    hrs = ts.dt.hour.to_numpy()
    dates = ts.dt.date.to_numpy()
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    oos_start = int(n * 0.6)

    for tp_mult in (1.0, 1.5, 2.0):
        pnls: list[float] = []
        wins = 0
        asia_hi = -1.0
        asia_lo = 1e9
        cur_date = None
        traded_today = False
        swept_hi = False
        swept_lo = False

        for i in range(oos_start, n - 40):
            d = dates[i]
            hr = int(hrs[i])
            if d != cur_date:
                cur_date = d
                asia_hi = -1.0
                asia_lo = 1e9
                traded_today = False
                swept_hi = False
                swept_lo = False

            # Accumulation: 00:00 - 05:59 UTC
            if 0 <= hr < 6:
                asia_hi = max(asia_hi, float(h[i]))
                asia_lo = min(asia_lo, float(l[i]))
                continue

            if traded_today or asia_hi <= asia_lo:
                continue
            box_w = asia_hi - asia_lo
            a = max(float(atr[i]), 0.1)
            if box_w < 0.8 * a or box_w > 8.0 * a:
                continue

            # Manipulation: 06:00 - 15:00 UTC
            if 6 <= hr <= 15:
                if h[i] > asia_hi:
                    swept_hi = True
                if l[i] < asia_lo:
                    swept_lo = True

                sig_dir = 0
                if swept_hi and c[i] < asia_hi:
                    sig_dir = -1  # Bearish Distribution
                elif swept_lo and c[i] > asia_lo:
                    sig_dir = 1   # Bullish Distribution

                if sig_dir != 0:
                    traded_today = True
                    ep = float(c[i])
                    sl_px = (float(np.min(l[max(0, i - 3) : i + 1])) - 0.3 * a) if sig_dir == 1 else (float(np.max(h[max(0, i - 3) : i + 1])) + 0.3 * a)
                    sl_dist = max(abs(ep - sl_px), 0.5 * a)
                    tp_dist = tp_mult * box_w
                    tp_px = (ep + tp_dist) if sig_dir == 1 else (ep - tp_dist)
                    cost = 0.30 / sl_dist
                    res_r = None
                    for k in range(i + 1, min(n, i + 48)):
                        if sig_dir == 1:
                            if l[k] <= sl_px:
                                res_r = -1.0
                                break
                            if h[k] >= tp_px:
                                res_r = tp_dist / sl_dist
                                break
                        else:
                            if h[k] >= sl_px:
                                res_r = -1.0
                                break
                            if l[k] <= tp_px:
                                res_r = tp_dist / sl_dist
                                break
                    if res_r is None:
                        res_r = ((c[min(n - 1, i + 47)] - ep) / sl_dist) if sig_dir == 1 else ((ep - c[min(n - 1, i + 47)]) / sl_dist)
                    net = res_r - cost
                    pnls.append(net)
                    if net > 0:
                        wins += 1

        if pnls:
            w_sum = sum(p for p in pnls if p > 0)
            l_sum = -sum(p for p in pnls if p < 0)
            pf = w_sum / l_sum if l_sum > 1e-9 else 99.0
            print(f"{tf:3s} | TP={tp_mult:.1f}x Box | n={len(pnls):3d} | WR={wins/len(pnls)*100:5.1f}% | Exp={np.mean(pnls):+6.3f}R | PF={pf:4.2f}")


if __name__ == "__main__":
    print("=== ICT AMD BOX (Power of 3) OOS BACKTEST ===")
    run_amd_backtest("M5", 50000)
    run_amd_backtest("M15", 15000)
