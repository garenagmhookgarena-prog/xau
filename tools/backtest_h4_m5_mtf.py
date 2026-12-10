"""Strictly causal MTF backtest: H4 SIG Zone + M5 Confirmation Entry on XAUUSDm.

- H4 SIG (Breakout/MSS, Engulfing, Piercing >50%) + H4 Counting-bar confirmation
- Price pulls back into H4 SIG zone -> look for M5 Trigger (Engulfing / Piercing / Local MSS)
- SL behind M5 trigger swing (tight) vs H4 wick (wide)
- Realistic Exness Std ($1.99) vs Raw ($0.25), worst-case SL-first, 70/30 OOS split
"""
from __future__ import annotations

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


def load_data(symbol: str = "XAUUSDm"):
    if not mt5.initialize():
        raise RuntimeError("MT5 initialize() failed")
    try:
        r_m5 = None
        for cnt in (30000, 20000, 10000, 5000):
            r_m5 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M5, 0, cnt)
            if r_m5 is not None and len(r_m5) > 500:
                break
        r_h4 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, 1500)
    finally:
        mt5.shutdown()
    m5 = pd.DataFrame(r_m5)
    h4 = pd.DataFrame(r_h4)
    m5["time"] = pd.to_datetime(m5["time"], unit="s", utc=True)
    h4["time"] = pd.to_datetime(h4["time"], unit="s", utc=True)
    return h4, m5


def build_h4_zones(h4: pd.DataFrame):
    o, h, l, c = h4["open"].values, h4["high"].values, h4["low"].values, h4["close"].values
    t = h4["time"].values
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-6)
    atr = pd.Series(rng).rolling(14).mean().values
    zones = []
    for i in range(20, len(h4) - 2):
        is_bos_b = c[i] > np.max(h[i - 10 : i]) and body[i] > 0.5 * atr[i]
        is_eng_b = c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= o[i - 1] and o[i] <= c[i - 1] and body[i] > 0.5 * atr[i]
        is_prc_b = c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] > (o[i - 1] + c[i - 1]) / 2.0 and body[i] > 0.45 * atr[i]
        is_bos_s = c[i] < np.min(l[i - 10 : i]) and body[i] > 0.5 * atr[i]
        is_eng_s = c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= o[i - 1] and o[i] >= c[i - 1] and body[i] > 0.5 * atr[i]
        is_prc_s = c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] < (o[i - 1] + c[i - 1]) / 2.0 and body[i] > 0.45 * atr[i]
        sig = 1 if (is_bos_b or is_eng_b or is_prc_b) else (-1 if (is_bos_s or is_eng_s or is_prc_s) else 0)
        if sig == 0:
            continue
        # Counting bar i+1 must close without violating SIG open
        cb = i + 1
        if sig == 1 and c[cb] < o[i]:
            continue
        if sig == -1 and c[cb] > o[i]:
            continue
        # Zone becomes active ONLY AFTER counting bar i+1 closes (= open time of bar i+2)
        active_from = t[i + 2]
        valid_until = t[min(i + 14, len(h4) - 1)]  # 12 H4 bars = 48h
        mid = (o[i] + c[i]) / 2.0
        post_wick = min(l[i], l[cb]) if sig == 1 else max(h[i], h[cb])
        z_lo = post_wick if sig == 1 else mid
        z_hi = mid if sig == 1 else post_wick
        zones.append((active_from, valid_until, sig, z_lo, z_hi, post_wick, atr[i]))
    return zones


def backtest_mtf(h4: pd.DataFrame, m5: pd.DataFrame, zones, spread_usd: float, rr: float, sl_mode: str = "m5_swing"):
    o, h, l, c = m5["open"].values, m5["high"].values, m5["low"].values, m5["close"].values
    t = m5["time"].values
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(rng).rolling(14).mean().values

    split_t = t[int(len(t) * 0.70)]
    half_sp = spread_usd / 2.0
    trades = []
    last_exit_idx = 0

    for (active_from, valid_until, sig, z_lo, z_hi, h4_wick, h4_atr) in zones:
        start_idx = int(np.searchsorted(t, active_from))
        end_idx = int(np.searchsorted(t, valid_until))
        if start_idx < last_exit_idx:
            start_idx = last_exit_idx
        if start_idx < 15 or start_idx >= len(m5) - 60:
            continue

        # Scan M5 bars inside [start_idx, end_idx] for retest + M5 SIG trigger
        entered = -1
        sl = 0.0
        entry_fill = 0.0
        for j in range(start_idx, min(end_idx, len(m5) - 60)):
            # Invalidate zone if M5 closes beyond H4 post_wick
            if sig == 1 and c[j] < h4_wick:
                break
            if sig == -1 and c[j] > h4_wick:
                break
            # Must have touched H4 zone within last 3 M5 bars
            touched = (np.min(l[j - 2 : j + 1]) <= z_hi) if sig == 1 else (np.max(h[j - 2 : j + 1]) >= z_lo)
            if not touched:
                continue
            # M5 Trigger: Engulfing or MSS (close beyond 5-bar high/low) in H4 direction
            if sig == 1:
                trig = (c[j] > o[j] and c[j] > np.max(h[j - 5 : j]) and body[j] > 0.5 * atr5[j]) or (
                    c[j - 1] < o[j - 1] and c[j] > o[j] and c[j] >= o[j - 1] and body[j] > 0.6 * atr5[j]
                )
            else:
                trig = (c[j] < o[j] and c[j] < np.min(l[j - 5 : j]) and body[j] > 0.5 * atr5[j]) or (
                    c[j - 1] > o[j - 1] and c[j] < o[j] and c[j] <= o[j - 1] and body[j] > 0.6 * atr5[j]
                )
            if not trig:
                continue

            entry_fill = (c[j] + half_sp) if sig == 1 else (c[j] - half_sp)
            if sl_mode == "m5_swing":
                sl = (np.min(l[j - 4 : j + 1]) - 0.3 * atr5[j]) if sig == 1 else (np.max(h[j - 4 : j + 1]) + 0.3 * atr5[j])
            else:
                sl = (h4_wick - 0.1 * h4_atr) if sig == 1 else (h4_wick + 0.1 * h4_atr)
            risk = (entry_fill - sl) if sig == 1 else (sl - entry_fill)
            if risk <= spread_usd * 1.2 or risk > 2.5 * h4_atr:
                continue
            entered = j
            break

        if entered < 0:
            continue

        risk = (entry_fill - sl) if sig == 1 else (sl - entry_fill)
        tp = (entry_fill + rr * risk) if sig == 1 else (entry_fill - rr * risk)
        max_hold = 144  # 12 hours on M5
        outcome_r = None
        exit_idx = entered + 1
        for k in range(entered + 1, min(entered + 1 + max_hold, len(m5))):
            exit_idx = k
            if sig == 1:
                if (l[k] - half_sp) <= sl:
                    outcome_r = -1.0; break
                if (h[k] - half_sp) >= tp:
                    outcome_r = rr; break
            else:
                if (h[k] + half_sp) >= sl:
                    outcome_r = -1.0; break
                if (l[k] + half_sp) <= tp:
                    outcome_r = rr; break
        if outcome_r is None:
            last_px = (c[exit_idx] - half_sp) if sig == 1 else (c[exit_idx] + half_sp)
            outcome_r = (last_px - entry_fill) / risk if sig == 1 else (entry_fill - last_px) / risk
        trades.append((t[entered], float(outcome_r)))
        last_exit_idx = exit_idx + 1

    def summ(sub):
        if not sub:
            return dict(n=0, wr=0.0, avg=0.0, tot=0.0, pf=0.0)
        rs = np.array([x[1] for x in sub])
        w, ls = rs[rs > 0], rs[rs <= 0]
        pf = float(w.sum() / abs(ls.sum())) if len(ls) and abs(ls.sum()) > 1e-9 else 9.99
        return dict(n=len(rs), wr=float((rs > 0).mean() * 100), avg=float(rs.mean()), tot=float(rs.sum()), pf=pf)

    return summ(trades), summ([x for x in trades if x[0] >= split_t])


def main():
    h4, m5 = load_data()
    zones = build_h4_zones(h4)
    print(f"M5 overlap: {m5['time'].iloc[0].date()} -> {m5['time'].iloc[-1].date()} ({len(m5)} bars), H4 zones={len(zones)}")
    print("-" * 100)
    for label, sp, rr, slm in [
        ("M5 Swing-SL RR 1:1.5 (Std $1.99)", 1.99, 1.5, "m5_swing"),
        ("M5 Swing-SL RR 1:2.0 (Std $1.99)", 1.99, 2.0, "m5_swing"),
        ("M5 Swing-SL RR 1:3.0 (Std $1.99)", 1.99, 3.0, "m5_swing"),
        ("M5 Swing-SL RR 1:2.0 (Raw $0.25)", 0.25, 2.0, "m5_swing"),
        ("H4 Wick-SL  RR 1:2.0 (Std $1.99)", 1.99, 2.0, "h4_wick"),
        ("H4 Wick-SL  RR 1:3.0 (Std $1.99)", 1.99, 3.0, "h4_wick"),
    ]:
        a, o = backtest_mtf(h4, m5, zones, sp, rr, slm)
        print(f"{label:35s} | ALL N={a['n']:3d} WR={a['wr']:4.1f}% Avg={a['avg']:+.3f}R PF={a['pf']:.2f} | OOS N={o['n']:2d} WR={o['wr']:4.1f}% Avg={o['avg']:+.3f}R")


if __name__ == "__main__":
    main()
