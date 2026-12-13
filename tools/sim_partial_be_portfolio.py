"""Strictly causal portfolio simulation: Partial 50% @ +1.0R + BE Gate across 6 Exness assets.

Assets & their best OOS intraday strategies (from intraday_rr2_study):
- USTECm  (M5): Liq Sweep + Reclaim + MSS
- US500m  (M5): Liq Sweep + Reclaim + MSS
- XAUUSDm (M15): HTF Retest / Sweep + MSS
- BTCUSDm (M15): Liq Sweep + Reclaim + MSS
- EURUSDm (M15): Liq Sweep + Reclaim + MSS
- GBPJPYm (M5): Liq Sweep + Reclaim + MSS

Compares:
1. Full 1:2.0 Hold (BE Gate only @ +1.0R)
2. Partial 50% @ +1.0R + Move SL to BE -> Unlocks BE Gate for next asset!
"""
from __future__ import annotations

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


ASSETS = [
    ("USTECm", mt5.TIMEFRAME_M5, "M5"),
    ("US500m", mt5.TIMEFRAME_M5, "M5"),
    ("XAUUSDm", mt5.TIMEFRAME_M15, "M15"),
    ("BTCUSDm", mt5.TIMEFRAME_M15, "M15"),
    ("EURUSDm", mt5.TIMEFRAME_M15, "M15"),
    ("GBPJPYm", mt5.TIMEFRAME_M5, "M5"),
]


def generate_asset_trades(symbol: str, tf_const: int, tf_name: str, rr: float = 2.0):
    info = mt5.symbol_info(symbol)
    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 9999)
    if not info or rates is None or len(rates) < 500:
        return []
    df = pd.DataFrame(rates)
    df["dt"] = pd.to_datetime(df["time"], unit="s", utc=True)
    o, h, l, c, t = df["open"].values, df["high"].values, df["low"].values, df["close"].values, df["dt"].values
    rng = np.maximum(h - l, 1e-6)
    atr = pd.Series(rng).rolling(14).mean().values
    sp_arr = (df["spread"].values * info.point) if "spread" in df.columns else np.full(len(df), info.spread * info.point)
    trades = []
    i = 30
    n_len = len(df)
    while i < n_len - 30:
        hr = pd.Timestamp(t[i]).hour
        if hr >= 19 or hr < 1:
            i += 1
            continue
        hi20, lo20 = np.max(h[i - 21 : i - 1]), np.min(l[i - 21 : i - 1])
        d = 0
        if l[i - 1] < lo20 and c[i - 1] > lo20 and c[i] > o[i] and c[i] > h[i - 1]:
            d = 1
        elif h[i - 1] > hi20 and c[i - 1] < hi20 and c[i] < o[i] and c[i] < l[i - 1]:
            d = -1
        if d == 0:
            i += 1
            continue

        sp = float(sp_arr[i + 1])
        entry = o[i + 1] + (sp if d == 1 else 0.0)
        sl = (min(l[i - 1], l[i]) - 0.35 * atr[i]) if d == 1 else (max(h[i - 1], h[i]) + 0.35 * atr[i])
        risk = (entry - sl) if d == 1 else (sl - entry)
        if risk <= max(sp * 1.5, 0.5 * atr[i]) or risk > 3.5 * atr[i]:
            i += 1
            continue

        tp1 = entry + 1.0 * risk * d
        tp2 = entry + rr * risk * d
        be_sl = entry + (0.05 * risk * d)  # tiny buffer above BE

        # Simulate both modes (BE-only @ +1R vs Partial 50% @ +1R + BE)
        entry_t = t[i + 1]
        unlock_t = None
        exit_t = t[min(i + 119, n_len - 1)]
        hit_tp1 = False
        r_be_only = None
        r_partial = None

        for k in range(i + 1, min(i + 120, n_len)):
            k_ts = pd.Timestamp(t[k])
            k_sp = float(sp_arr[k])
            cur_sl = be_sl if hit_tp1 else sl

            if d == 1:
                if l[k] <= cur_sl:
                    r_be_only = 0.05 if hit_tp1 else -1.0
                    r_partial = (0.5 * 1.0 + 0.5 * 0.05) if hit_tp1 else -1.0
                    exit_t = t[k]
                    break
                if not hit_tp1 and h[k] >= tp1:
                    hit_tp1 = True
                    unlock_t = t[k]
                if h[k] >= tp2:
                    r_be_only = rr
                    r_partial = 0.5 * 1.0 + 0.5 * rr
                    exit_t = t[k]
                    break
            else:
                if (h[k] + k_sp) >= cur_sl:
                    r_be_only = 0.05 if hit_tp1 else -1.0
                    r_partial = (0.5 * 1.0 + 0.5 * 0.05) if hit_tp1 else -1.0
                    exit_t = t[k]
                    break
                if not hit_tp1 and (l[k] + k_sp) <= tp1:
                    hit_tp1 = True
                    unlock_t = t[k]
                if (l[k] + k_sp) <= tp2:
                    r_be_only = rr
                    r_partial = 0.5 * 1.0 + 0.5 * rr
                    exit_t = t[k]
                    break

            # EOD Force Close before 20:30 UTC (03:30 Thai) -> 0% Swap
            if k_ts.hour >= 20 and k_ts.minute >= 30:
                px = c[k] + (0.0 if d == 1 else k_sp)
                rem_r = (px - entry) / risk if d == 1 else (entry - px) / risk
                r_be_only = float(rem_r)
                r_partial = (0.5 * 1.0 + 0.5 * float(rem_r)) if hit_tp1 else float(rem_r)
                exit_t = t[k]
                break

        if r_be_only is None:
            px = c[min(i + 119, n_len - 1)]
            rem_r = (px - entry) / risk if d == 1 else (entry - px) / risk
            r_be_only = float(rem_r)
            r_partial = (0.5 * 1.0 + 0.5 * float(rem_r)) if hit_tp1 else float(rem_r)
        if unlock_t is None:
            unlock_t = exit_t

        trades.append({
            "symbol": symbol,
            "tf": tf_name,
            "entry_t": entry_t,
            "unlock_t": unlock_t,
            "exit_t": exit_t,
            "r_be": float(r_be_only),
            "r_part": float(r_partial),
        })
        i += 6
    return trades


def eval_portfolio(all_trades: list[dict], use_be_gate: bool, col: str) -> dict:
    # Sort chronologically by entry_t
    ordered = sorted(all_trades, key=lambda x: x["entry_t"])
    taken = []
    locked_until = None
    for tr in ordered:
        if use_be_gate and locked_until is not None and tr["entry_t"] < locked_until:
            continue
        taken.append(tr)
        if use_be_gate:
            locked_until = tr["unlock_t"]
    rs = np.array([x[col] for x in taken]) if taken else np.array([0.0])
    eq = np.cumsum(rs)
    dd = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:] - eq
    w, ls = rs[rs > 0], rs[rs <= 0]
    pf = float(w.sum() / abs(ls.sum())) if len(ls) and abs(ls.sum()) > 1e-9 else 9.99
    return {
        "n": len(taken),
        "wr": float((rs > 0).mean() * 100.0),
        "avg": float(rs.mean()),
        "tot": float(rs.sum()),
        "pf": pf,
        "dd": float(dd.max()) if len(dd) else 0.0,
    }


def main() -> None:
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        all_tr = []
        print("=== Per-Asset Contribution (Partial 50% @ +1R + BE, Intraday 0% Swap) ===")
        for sym, tfc, tfn in ASSETS:
            trs = generate_asset_trades(sym, tfc, tfn)
            if not trs:
                continue
            rs = np.array([x["r_part"] for x in trs])
            w, ls = rs[rs > 0], rs[rs <= 0]
            pf = float(w.sum() / abs(ls.sum())) if len(ls) and abs(ls.sum()) > 1e-9 else 9.99
            print(f"  {sym:8s} ({tfn:3s}) | N={len(rs):3d} | WR={(rs>0).mean()*100:5.1f}% | Avg={rs.mean():+.3f}R | Total={rs.sum():+6.1f}R | PF={pf:.2f}")
            all_tr.extend(trs)

        # Split chronologically 65% IS / 35% OOS on overlapping period
        all_tr.sort(key=lambda x: x["entry_t"])
        if not all_tr:
            return
        split_t = all_tr[int(len(all_tr) * 0.65)]["entry_t"]
        is_tr = [x for x in all_tr if x["entry_t"] < split_t]
        oos_tr = [x for x in all_tr if x["entry_t"] >= split_t]

        print("\n=== 6-Asset Portfolio Simulation (Max Risk = 1R with BE Gate) ===")
        for label, gate, col in [
            ("1. BE Gate Only (No Partial)", True, "r_be"),
            ("2. Partial 50% + BE Gate    ", True, "r_part"),
            ("3. Partial 50% (No BE Gate) ", False, "r_part"),
        ]:
            s_is = eval_portfolio(is_tr, gate, col)
            s_oos = eval_portfolio(oos_tr, gate, col)
            print(
                f"{label} | IS: N={s_is['n']:3d} WR={s_is['wr']:4.1f}% Avg={s_is['avg']:+.3f}R Tot={s_is['tot']:+5.1f}R DD={s_is['dd']:4.1f}R "
                f"| OOS: N={s_oos['n']:3d} WR={s_oos['wr']:4.1f}% Avg={s_oos['avg']:+.3f}R Tot={s_oos['tot']:+5.1f}R PF={s_oos['pf']:.2f} DD={s_oos['dd']:4.1f}R"
            )
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
