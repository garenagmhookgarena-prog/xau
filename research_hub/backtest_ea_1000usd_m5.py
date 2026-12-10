"""Realistic $1,000 EA Backtest on XAUUSD M5 (50,000 bars) using Master Wyckoff + Asym-1.

Rules:
  - Starting Balance: $1,000.00
  - Signal: Master Wyckoff (Spring/UTAD + RSI Flip <= 3 bars) at Demand/Supply Zone
  - Filter: Asym-1 (With-Trend 20b passes 100%; Counter-Trend requires HoldMid3)
  - Position Sizing: 1.0% and 2.0% risk per trade (min 0.01 lot, $100/pt per 1.0 lot)
  - Execution: Entry at causal confirmation close, SL = 1.0*ATR (or zone edge), TP = 2.0*ATR
  - Cost: $0.30/oz ($3.00 per 0.10 lot) deducted per trade
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches
from research_wyckoff_rsi import compute_rsi


def run_ea_sim(risk_pct: float) -> None:
    df = load_csv("M5", 50000)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=16)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    rsi = compute_rsi(c, 14)

    bal = 1000.0
    peak = 1000.0
    max_dd_pct = 0.0
    wins = 0
    losses = 0
    last_exit_bar = -1

    for r in recs:
        ti = int(r["touch_idx"])
        if ti < 50 or ti >= n - 25 or ti <= last_exit_bar:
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

        # Asym-1: With-Trend 20b passes; Counter-Trend requires HoldMid3
        wt = (is_dem and c[ti] > c[ti - 20]) or ((not is_dem) and c[ti] < c[ti - 20])
        hm3 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))
        if (not wt) and (not hm3):
            continue

        entry_bar = max(flip_bar, ti + 3) if (not wt) else flip_bar
        if entry_bar >= n - 20:
            continue

        ep = float(c[entry_bar])
        sl_px = (min(zlo - 0.1 * a, ep - 1.0 * a)) if is_dem else (max(zhi + 0.1 * a, ep + 1.0 * a))
        sl_dist = max(abs(ep - sl_px), 0.5 * a)
        tp_px = (ep + 2.0 * a) if is_dem else (ep - 2.0 * a)

        # Position size: risk_pct of current balance
        risk_usd = bal * (risk_pct / 100.0)
        lot = max(0.01, round(risk_usd / (sl_dist * 100.0), 2))
        cost_usd = 0.30 * lot * 100.0  # $0.30/oz

        pnl_usd = None
        exit_b = min(n - 1, entry_bar + 24)
        for k in range(entry_bar + 1, min(n, entry_bar + 25)):
            if is_dem:
                if l[k] <= sl_px:
                    pnl_usd = -sl_dist * lot * 100.0
                    exit_b = k
                    break
                if h[k] >= tp_px:
                    pnl_usd = 2.0 * a * lot * 100.0
                    exit_b = k
                    break
            else:
                if h[k] >= sl_px:
                    pnl_usd = -sl_dist * lot * 100.0
                    exit_b = k
                    break
                if l[k] <= tp_px:
                    pnl_usd = 2.0 * a * lot * 100.0
                    exit_b = k
                    break
        if pnl_usd is None:
            diff = (c[exit_b] - ep) if is_dem else (ep - c[exit_b])
            pnl_usd = diff * lot * 100.0

        last_exit_bar = exit_b
        net_usd = pnl_usd - cost_usd
        bal += net_usd
        if net_usd > 0:
            wins += 1
        else:
            losses += 1
        peak = max(peak, bal)
        dd = (peak - bal) / peak * 100.0 if peak > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd)

    tot = wins + losses
    wr = (wins / tot * 100.0) if tot else 0.0
    ret_pct = (bal - 1000.0) / 1000.0 * 100.0
    print(f"Risk {risk_pct:.1f}%/trade | Trades={tot:4d} (W={wins}, L={losses}) | WR={wr:5.1f}% | Final=${bal:9.2f} ({ret_pct:+6.1f}%) | MaxDD={max_dd_pct:5.1f}%")


if __name__ == "__main__":
    print("=== $1,000 EA BACKTEST ON XAUUSD M5 (50,000 BARS, Master Wyckoff + Asym-1) ===")
    run_ea_sim(1.0)
    run_ea_sim(2.0)
