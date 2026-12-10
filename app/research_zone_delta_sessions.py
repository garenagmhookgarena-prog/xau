"""Causal Research: Delta Patterns inside Supply/Demand Zones by Session (XAUUSDm M5)."""
from __future__ import annotations

import datetime as dt
import numpy as np
import pandas as pd
import MetaTrader5 as mt5

from engines.footprint import compute_footprint_from_data
from engines.order_flow import compute_atr
from research_delta_patterns import fetch_ticks_chunked, eval_signals


def detect_causal_zones_touch(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Detect causally whether closed bar i touches/reacts in a recent Supply/Demand pivot/FVG zone."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    atr = df["atr"].to_numpy(dtype=np.float64)
    n = len(df)

    in_demand = np.zeros(n, dtype=bool)
    in_supply = np.zeros(n, dtype=bool)
    demand_zones: list[tuple[float, float, int]] = []
    supply_zones: list[tuple[float, float, int]] = []

    for i in range(5, n):
        a = max(float(atr[i]), 0.1)
        # Causal FVG & Displacement OB creation from closed bars <= i-1 (so bar i can test it)
        k = i - 1
        # Bullish FVG: l[k] > h[k-2]
        if l[k] > h[k - 2] and (l[k] - h[k - 2]) >= 0.15 * a:
            demand_zones.append((float(h[k - 2]), float(l[k]), k))
        # Bearish FVG: h[k] < l[k-2]
        if h[k] < l[k - 2] and (l[k - 2] - h[k]) >= 0.15 * a:
            supply_zones.append((float(h[k]), float(l[k - 2]), k))
        # Causal 3-bar Pivot Low / High (confirmed at k = i-1 using k-2, k-1, k)
        if k >= 3 and l[k - 1] < l[k - 2] and l[k - 1] < l[k]:
            demand_zones.append((float(l[k - 1]) - 0.15 * a, float(l[k - 1]) + 0.35 * a, k - 1))
        if k >= 3 and h[k - 1] > h[k - 2] and h[k - 1] > h[k]:
            supply_zones.append((float(h[k - 1]) - 0.35 * a, float(h[k - 1]) + 0.15 * a, k - 1))

        # Prune invalidated or stale zones (> 120 bars old)
        demand_zones = [(zlo, zhi, idx) for (zlo, zhi, idx) in demand_zones if (i - idx) <= 120 and c[k] >= zlo - 0.1 * a]
        supply_zones = [(zlo, zhi, idx) for (zlo, zhi, idx) in supply_zones if (i - idx) <= 120 and c[k] <= zhi + 0.1 * a]

        # Check if bar i touched any active zone
        for zlo, zhi, idx in demand_zones[-12:]:
            if l[i] <= zhi and h[i] >= zlo:
                in_demand[i] = True
                break
        for zlo, zhi, idx in supply_zones[-12:]:
            if h[i] >= zlo and l[i] <= zhi:
                in_supply[i] = True
                break

    return in_demand, in_supply


def main() -> None:
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        rates = mt5.copy_rates_from_pos("XAUUSDm", mt5.TIMEFRAME_M5, 1, 4500)
        df = pd.DataFrame(rates).sort_values("time").drop_duplicates("time").reset_index(drop=True)
        end_dt = dt.datetime.fromtimestamp(int(df["time"].iloc[-1]) + 900)
        start_dt = end_dt - dt.timedelta(days=14)
        df = df[df["time"] >= int(start_dt.timestamp())].reset_index(drop=True)

        ticks_df = fetch_ticks_chunked("XAUUSDm", start_dt, end_dt, chunk_days=3)
        fp = compute_footprint_from_data(df, ticks_df, step=0.5)
        df["delta"] = np.array([float(x["delta"]) for x in fp["candles"]], dtype=np.float64)
        df["atr"] = compute_atr(df, 14)

        in_dem, in_sup = detect_causal_zones_touch(df)
        d = df["delta"].to_numpy(dtype=np.float64)
        d1 = np.roll(d, 1); d2 = np.roll(d, 2); d3 = np.roll(d, 3)
        abs_d = np.abs(d)
        mean_abs_20 = np.nan_to_num(pd.Series(abs_d).rolling(20, min_periods=10).mean().shift(1).to_numpy(dtype=np.float64), nan=1.0)
        mean_abs_20 = np.maximum(mean_abs_20, 1.0)
        valid = np.arange(len(df)) >= 25

        hrs = np.array([dt.datetime.fromtimestamp(int(t), tz=dt.timezone.utc).hour for t in df["time"]], dtype=np.int32)
        sessions = {
            "ALL": np.ones(len(df), dtype=bool),
            "ASIAN(00-06)": (hrs >= 0) & (hrs <= 6),
            "LONDON(07-11)": (hrs >= 7) & (hrs <= 11),
            "NY(12-17)": (hrs >= 12) & (hrs <= 17),
        }

        bull_flip2 = valid & (d > 0) & (d1 > 0) & (d2 < 0) & (d3 < 0)
        bull_surge = valid & (d >= 1.5 * mean_abs_20) & (d1 < 0) & (d2 < 0)
        bear_flip2 = valid & (d < 0) & (d1 < 0) & (d2 > 0) & (d3 > 0)
        bear_surge = valid & (d <= -1.5 * mean_abs_20) & (d1 > 0) & (d2 > 0)

        tests = [
            ("DEMAND_Touch_Only", 1, valid & in_dem),
            ("DEMAND + DeltaFlip2", 1, in_dem & bull_flip2),
            ("DEMAND + DeltaSurge1.5x", 1, in_dem & bull_surge),
            ("SUPPLY_Touch_Only", -1, valid & in_sup),
            ("SUPPLY + DeltaFlip2", -1, in_sup & bear_flip2),
            ("SUPPLY + DeltaSurge1.5x", -1, in_sup & bear_surge),
        ]

        print(f"=== M5 Zone + Delta by Session ({len(df)} bars, {len(ticks_df):,} ticks) ===")
        for sess_name, sess_mask in sessions.items():
            print(f"\n-- Session: {sess_name} --")
            print(f"{'Pattern':<26} | {'N':>4} {'Dir6%':>7} {'1:1_ATR%':>9} {'MFE_ATR':>8}")
            print("-" * 64)
            for pname, direction, pmask in tests:
                r = eval_signals(df, pmask & sess_mask, direction)
                print(f"{pname:<26} | {r['n']:>4} {r['dir_6']:>6.1f}% {r['atr_1_1']:>8.1f}% {r['mfe_atr']:>8.2f}")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
