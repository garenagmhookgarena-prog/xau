"""Strictly causal backtest of Mae Pla Green Pen (H4 SIG + Retest) on XAUUSDm.

Follows 03_BACKTEST_SPECIFICATION.md:
- Bar-close-only evaluation (zero look-ahead)
- Counting-bar confirmation (SIG-08/09)
- Worst-case intrabar fill (SL before TP on ambiguous bars)
- Chronological 70/30 In-Sample / Out-of-Sample split
- Realistic Exness Standard spread ($1.99) vs Raw spread ($0.25)
"""
from __future__ import annotations

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


def load_h4(symbol: str = "XAUUSDm", n_bars: int = 3000) -> pd.DataFrame:
    if not mt5.initialize():
        raise RuntimeError("MT5 initialize() failed")
    try:
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, n_bars)
    finally:
        mt5.shutdown()
    if rates is None or len(rates) < 200:
        raise RuntimeError(f"Not enough H4 bars for {symbol}")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df


def run_backtest(
    df: pd.DataFrame,
    mode: str,
    spread_usd: float = 1.99,
    rr: float = 1.5,
    fixed_sl_usd: float | None = None,
    fixed_tp_usd: float | None = None,
    use_count_bar: bool = True,
    max_wait: int = 12,
    max_hold: int = 30,
) -> dict:
    o = df["open"].values
    h = df["high"].values
    l = df["low"].values
    c = df["close"].values
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-6)
    atr = pd.Series(rng).rolling(14).mean().values

    split_idx = int(len(df) * 0.70)
    trades = []  # (bar_idx, r_val, pnl_usd)

    i = 20
    n_len = len(df)
    while i < n_len - max_wait - max_hold - 2:
        # Scan closed H4 bar i for SIG (Breakout/MSS, Engulfing, Piercing >50%)
        sig = 0
        if mode == "bos_engulf_pierce":
            # Bullish
            is_bos_b = c[i] > np.max(h[i - 10 : i]) and body[i] > 0.5 * atr[i]
            is_eng_b = c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= o[i - 1] and o[i] <= c[i - 1] and body[i] > 0.5 * atr[i]
            is_prc_b = c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] > (o[i - 1] + c[i - 1]) / 2.0 and body[i] > 0.45 * atr[i]
            # Bearish
            is_bos_s = c[i] < np.min(l[i - 10 : i]) and body[i] > 0.5 * atr[i]
            is_eng_s = c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= o[i - 1] and o[i] >= c[i - 1] and body[i] > 0.5 * atr[i]
            is_prc_s = c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] < (o[i - 1] + c[i - 1]) / 2.0 and body[i] > 0.45 * atr[i]
            if is_bos_b or is_eng_b or is_prc_b:
                sig = 1
            elif is_bos_s or is_eng_s or is_prc_s:
                sig = -1
        if sig == 0:
            i += 1
            continue

        # SIG-08/09: Counting bar (bar i+1) must close without violating SIG origin
        start_wait = i + 1
        post_wick = l[i] if sig == 1 else h[i]
        if use_count_bar:
            cb = i + 1
            if sig == 1 and c[cb] < o[i]:
                i += 1
                continue
            if sig == -1 and c[cb] > o[i]:
                i += 1
                continue
            post_wick = min(l[i], l[cb]) if sig == 1 else max(h[i], h[cb])
            start_wait = i + 2

        mid = (o[i] + c[i]) / 2.0
        half_sp = spread_usd / 2.0
        if sig == 1:
            entry_lvl = mid
            sl = (entry_lvl - fixed_sl_usd) if fixed_sl_usd else (post_wick - 0.15 * atr[i])
            entry_fill = entry_lvl + half_sp
            risk = entry_fill - sl
            tp = (entry_fill + fixed_tp_usd) if fixed_tp_usd else (entry_fill + rr * risk)
        else:
            entry_lvl = mid
            sl = (entry_lvl + fixed_sl_usd) if fixed_sl_usd else (post_wick + 0.15 * atr[i])
            entry_fill = entry_lvl - half_sp
            risk = sl - entry_fill
            tp = (entry_fill - fixed_tp_usd) if fixed_tp_usd else (entry_fill - rr * risk)

        if risk <= spread_usd or risk > 3.5 * atr[i]:
            i += 1
            continue

        # Wait for retest of SIG mid
        filled = -1
        for j in range(start_wait, min(start_wait + max_wait, n_len - max_hold)):
            if sig == 1:
                if l[j] <= entry_lvl:
                    if l[j] <= sl:
                        filled = -2  # worst-case: stopped out on fill bar
                    else:
                        filled = j
                    break
            else:
                if h[j] >= entry_lvl:
                    if h[j] >= sl:
                        filled = -2
                    else:
                        filled = j
                    break

        if filled == -1:
            i += 1
            continue
        if filled == -2:
            trades.append((start_wait, -1.0, -risk))
            i = start_wait + 1
            continue

        # Evaluate outcome from bar filled+1 (worst-case: SL before TP on same bar)
        outcome_r = None
        exit_bar = filled + 1
        for k in range(filled + 1, min(filled + 1 + max_hold, n_len)):
            exit_bar = k
            if sig == 1:
                hit_sl = (l[k] - half_sp) <= sl
                hit_tp = (h[k] - half_sp) >= tp
            else:
                hit_sl = (h[k] + half_sp) >= sl
                hit_tp = (l[k] + half_sp) <= tp
            if hit_sl:
                outcome_r = -1.0
                break
            if hit_tp:
                outcome_r = (tp - entry_fill) / risk if sig == 1 else (entry_fill - tp) / risk
                break

        if outcome_r is None:
            last_px = (c[exit_bar] - half_sp) if sig == 1 else (c[exit_bar] + half_sp)
            outcome_r = (last_px - entry_fill) / risk if sig == 1 else (entry_fill - last_px) / risk

        trades.append((filled, float(outcome_r), float(outcome_r * risk)))
        i = filled + 2

    def summarize(sub: list[tuple[int, float, float]]) -> dict:
        if not sub:
            return {"n": 0, "wr": 0.0, "avg_r": 0.0, "tot_r": 0.0, "pf": 0.0}
        rs = np.array([x[1] for x in sub])
        wins = rs[rs > 0]
        losses = rs[rs <= 0]
        pf = float(wins.sum() / abs(losses.sum())) if len(losses) and abs(losses.sum()) > 1e-9 else 9.99
        return {
            "n": len(rs),
            "wr": float((rs > 0).mean() * 100.0),
            "avg_r": float(rs.mean()),
            "tot_r": float(rs.sum()),
            "pf": pf,
        }

    is_tr = [t for t in trades if t[0] < split_idx]
    oos_tr = [t for t in trades if t[0] >= split_idx]
    return {"all": summarize(trades), "is": summarize(is_tr), "oos": summarize(oos_tr)}


def main() -> None:
    df = load_h4()
    split_dt = df["time"].iloc[int(len(df) * 0.70)].date()
    print(f"XAUUSDm H4: {len(df)} bars ({df['time'].iloc[0].date()} -> {df['time'].iloc[-1].date()}), OOS from {split_dt}")
    print("-" * 105)
    configs = [
        ("A1. MaePla Fixed SL=$3 TP=$15 (Std $1.99)", dict(spread_usd=1.99, fixed_sl_usd=3.0, fixed_tp_usd=15.0)),
        ("A2. MaePla Fixed SL=$3 TP=$15 (Raw $0.25)", dict(spread_usd=0.25, fixed_sl_usd=3.0, fixed_tp_usd=15.0)),
        ("B1. H4 SIG+CountBar Wick-SL RR 1:1.5 (Std $1.99)", dict(spread_usd=1.99, rr=1.5)),
        ("B2. H4 SIG+CountBar Wick-SL RR 1:2.0 (Std $1.99)", dict(spread_usd=1.99, rr=2.0)),
        ("B3. H4 SIG+CountBar Wick-SL RR 1:3.0 (Std $1.99)", dict(spread_usd=1.99, rr=3.0)),
        ("B4. H4 SIG+CountBar Wick-SL RR 1:2.0 (Raw $0.25)", dict(spread_usd=0.25, rr=2.0)),
    ]
    for label, kw in configs:
        res = run_backtest(df, mode="bos_engulf_pierce", **kw)
        a, s, o = res["all"], res["is"], res["oos"]
        print(
            f"{label:48s} | ALL N={a['n']:3d} WR={a['wr']:4.1f}% Avg={a['avg_r']:+.3f}R PF={a['pf']:.2f} "
            f"| OOS N={o['n']:2d} WR={o['wr']:4.1f}% Avg={o['avg_r']:+.3f}R"
        )


if __name__ == "__main__":
    main()
