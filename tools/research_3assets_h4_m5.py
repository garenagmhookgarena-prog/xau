"""Strictly causal multi-asset research: H4 SIG -> M5 MSS/Engulfing across XAUUSDm, BTCUSDm, USTECm.

Measures:
1. Baseline H4 SIG -> M5 Confirm (RR 1:2.0, real MT5 spread, M5 swing SL)
2. Thai-time Session breakdown (Asia 07-13, London 13-19, NY 19-01, Late 01-07)
3. Time-Stop test (exit at 6 M5 bars = 30 min if unrealized R < +0.3R)
"""
from __future__ import annotations

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


def eval_asset(symbol: str, rr: float = 2.0) -> None:
    info = mt5.symbol_info(symbol)
    sp = (info.spread * info.point) if info else 0.0
    r_h4 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, 1500)
    r_m5 = None
    for cnt in (15000, 10000, 5000):
        r_m5 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M5, 0, cnt)
        if r_m5 is not None and len(r_m5) > 500:
            break
    if r_h4 is None or r_m5 is None:
        print(f"{symbol}: failed to load data")
        return

    h4 = pd.DataFrame(r_h4)
    m5 = pd.DataFrame(r_m5)
    h4["time"] = pd.to_datetime(h4["time"], unit="s", utc=True)
    m5["time"] = pd.to_datetime(m5["time"], unit="s", utc=True)

    # 1) Build H4 SIG zones (PAT2 + PAT3-1/2/3)
    ho, hh, hl, hc, ht = h4["open"].values, h4["high"].values, h4["low"].values, h4["close"].values, h4["time"].values
    hrng = np.maximum(hh - hl, 1e-6)
    hatr = pd.Series(hrng).rolling(10).mean().values
    zones = []
    for i in range(15, len(h4) - 1):
        body = abs(hc[i] - ho[i])
        bp = body / hrng[i]
        gap = abs(ho[i] - hc[i - 1])
        b2, b1 = abs(hc[i - 2] - ho[i - 2]), abs(hc[i - 1] - ho[i - 1])
        d = 0
        if hc[i - 2] < ho[i - 2] and b2 > 0.35 * hatr[i] and b1 <= 0.35 * hrng[i - 1] and hc[i] > ho[i] and hc[i] >= ho[i - 2]:
            d = 1
        elif hc[i - 2] > ho[i - 2] and b2 > 0.35 * hatr[i] and b1 <= 0.35 * hrng[i - 1] and hc[i] < ho[i] and hc[i] <= ho[i - 2]:
            d = -1
        elif hc[i - 2] < ho[i - 2] and hc[i - 1] < ho[i - 1] and hc[i] > ho[i] and hc[i] >= ho[i - 2] and body >= 0.45 * hatr[i]:
            d = 1
        elif hc[i - 2] > ho[i - 2] and hc[i - 1] > ho[i - 1] and hc[i] < ho[i] and hc[i] <= ho[i - 2] and body >= 0.45 * hatr[i]:
            d = -1
        elif hc[i - 2] < ho[i - 2] and hc[i - 1] > ho[i - 1] and hc[i - 1] < ho[i - 2] and hc[i] > ho[i] and hc[i] >= ho[i - 2]:
            d = 1
        elif hc[i - 2] > ho[i - 2] and hc[i - 1] < ho[i - 1] and hc[i - 1] > ho[i - 2] and hc[i] < ho[i] and hc[i] <= ho[i - 2]:
            d = -1
        elif hc[i - 1] < ho[i - 1] and hc[i] > ho[i] and bp >= 0.45 and gap <= 1.5 * hatr[i] and hc[i] >= ho[i - 1]:
            d = 1
        elif hc[i - 1] > ho[i - 1] and hc[i] < ho[i] and bp >= 0.45 and gap <= 1.5 * hatr[i] and hc[i] <= ho[i - 1]:
            d = -1
        if d == 0:
            continue
        mid = (ho[i] + hc[i]) / 2.0
        pw = hl[i] if d == 1 else hh[i]
        z_lo, z_hi = (pw, mid) if d == 1 else (mid, pw)
        # Active immediately after H4 SIG bar closes
        active_from = ht[i] + np.timedelta64(4, "h")
        valid_until = ht[min(i + 12, len(h4) - 1)]
        zones.append((active_from, valid_until, d, z_lo, z_hi, pw, hatr[i]))

    # 2) Scan M5 for first retest + M5 MSS/Engulfing
    o, h, l, c, t = m5["open"].values, m5["high"].values, m5["low"].values, m5["close"].values, m5["time"].values
    rng = np.maximum(h - l, 1e-6)
    atr5 = pd.Series(rng).rolling(14).mean().values
    half_sp = sp / 2.0
    trades = []
    last_exit_idx = 0

    for (af, vu, d, zlo, zhi, pw, hatr_v) in zones:
        s_idx = max(int(np.searchsorted(t, af)), last_exit_idx)
        e_idx = int(np.searchsorted(t, vu))
        if s_idx < 15 or s_idx >= len(m5) - 60:
            continue
        entered = -1
        sl = entry = 0.0
        for j in range(s_idx, min(e_idx, len(m5) - 60)):
            if (d == 1 and c[j] < pw) or (d == -1 and c[j] > pw):
                break
            touched = (np.min(l[j - 2 : j + 1]) <= zhi) if d == 1 else (np.max(h[j - 2 : j + 1]) >= zlo)
            if not touched:
                continue
            body = abs(c[j] - o[j])
            if d == 1:
                trig = (c[j] > o[j] and c[j] > np.max(h[j - 5 : j]) and body > 0.5 * atr5[j]) or (
                    c[j - 1] < o[j - 1] and c[j] > o[j] and c[j] >= o[j - 1] and body > 0.6 * atr5[j]
                )
                sl_cand = np.min(l[j - 4 : j + 1]) - 0.3 * atr5[j]
            else:
                trig = (c[j] < o[j] and c[j] < np.min(l[j - 5 : j]) and body > 0.5 * atr5[j]) or (
                    c[j - 1] > o[j - 1] and c[j] < o[j] and c[j] <= o[j - 1] and body > 0.6 * atr5[j]
                )
                sl_cand = np.max(h[j - 4 : j + 1]) + 0.3 * atr5[j]
            if not trig:
                continue
            entry_cand = c[j] + (half_sp if d == 1 else -half_sp)
            risk = (entry_cand - sl_cand) if d == 1 else (sl_cand - entry_cand)
            if risk <= sp * 1.2 or risk > 2.5 * hatr_v:
                continue
            entered, sl, entry = j, sl_cand, entry_cand
            break
        if entered < 0:
            continue

        risk = (entry - sl) if d == 1 else (sl - entry)
        tp = entry + rr * risk * d
        res_base = None
        res_ts = None
        exit_idx = entered + 1
        for k in range(entered + 1, min(entered + 145, len(m5))):
            exit_idx = k
            if d == 1:
                if (l[k] - half_sp) <= sl:
                    res_base = -1.0
                    if res_ts is None:
                        res_ts = -1.0
                    break
                if (h[k] - half_sp) >= tp:
                    res_base = rr
                    if res_ts is None:
                        res_ts = rr
                    break
            else:
                if (h[k] + half_sp) >= sl:
                    res_base = -1.0
                    if res_ts is None:
                        res_ts = -1.0
                    break
                if (l[k] + half_sp) <= tp:
                    res_base = rr
                    if res_ts is None:
                        res_ts = rr
                    break
            # Time Stop check at bar 6 (30 min): if unrealized R < +0.3R, close early
            if res_ts is None and (k - entered) == 6:
                cur_px = c[k] + (-half_sp if d == 1 else half_sp)
                cur_r = (cur_px - entry) / risk if d == 1 else (entry - cur_px) / risk
                if cur_r < 0.30:
                    res_ts = float(cur_r)
        if res_base is None:
            px = c[exit_idx] + (-half_sp if d == 1 else half_sp)
            res_base = (px - entry) / risk if d == 1 else (entry - px) / risk
            if res_ts is None:
                res_ts = res_base

        th_hr = (pd.Timestamp(t[entered]).hour + 7) % 24
        sess = "Asia(07-13)" if 7 <= th_hr < 13 else ("London(13-19)" if 13 <= th_hr < 19 else ("NY(19-01)" if (th_hr >= 19 or th_hr < 1) else "Late(01-07)"))
        trades.append((sess, float(res_base), float(res_ts)))
        last_exit_idx = exit_idx + 1

    print(f"\n=== {symbol} (Spread=${sp:.2f}, M5 bars={len(m5)}, {m5['time'].iloc[0].date()} -> {m5['time'].iloc[-1].date()}) ===")
    if not trades:
        print("  No trades")
        return
    base_r = np.array([x[1] for x in trades])
    ts_r = np.array([x[2] for x in trades])
    for lbl, arr in [("Baseline (Hold)", base_r), ("TimeStop (30m)", ts_r)]:
        w, ls = arr[arr > 0], arr[arr <= 0]
        pf = float(w.sum() / abs(ls.sum())) if len(ls) and abs(ls.sum()) > 1e-9 else 9.99
        print(f"  {lbl:16s} | N={len(arr):2d} | WR={(arr>0).mean()*100:5.1f}% | Avg={arr.mean():+.3f}R | PF={pf:.2f}")
    for s_name in ("Asia(07-13)", "London(13-19)", "NY(19-01)", "Late(01-07)"):
        sub = np.array([x[1] for x in trades if x[0] == s_name])
        if len(sub):
            print(f"    - {s_name:14s}: N={len(sub):2d} | WR={(sub>0).mean()*100:5.1f}% | Avg={sub.mean():+.3f}R")


def main() -> None:
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        for sym in ("XAUUSDm", "BTCUSDm", "USTECm"):
            eval_asset(sym, rr=2.0)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
