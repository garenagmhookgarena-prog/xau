"""Causal Research: Bounce Rate of M5 Demand Zones by Depth (especially Bottom-most part of Zone)."""
from __future__ import annotations

import datetime as dt
import numpy as np
import pandas as pd
import MetaTrader5 as mt5

from engines.footprint import compute_footprint_from_data
from engines.order_flow import compute_atr
from research_delta_patterns import fetch_ticks_chunked


def main() -> None:
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        rates = mt5.copy_rates_from_pos("XAUUSDm", mt5.TIMEFRAME_M5, 1, 5000)
        df = pd.DataFrame(rates).sort_values("time").drop_duplicates("time").reset_index(drop=True)
        end_dt = dt.datetime.fromtimestamp(int(df["time"].iloc[-1]) + 900)
        start_dt = end_dt - dt.timedelta(days=14)

        # Fetch ticks for last 14 days for Delta confirmation
        ticks_df = fetch_ticks_chunked("XAUUSDm", start_dt, end_dt, chunk_days=3)
        df_14d = df[df["time"] >= int(start_dt.timestamp())].reset_index(drop=True)
        fp = compute_footprint_from_data(df_14d, ticks_df, step=0.5)
        delta_map = {int(df_14d["time"].iloc[k]): float(fp["candles"][k]["delta"]) for k in range(len(df_14d))}

        df["delta"] = np.array([delta_map.get(int(t), np.nan) for t in df["time"]], dtype=np.float64)
        df["atr"] = compute_atr(df, 14)

        o = df["open"].to_numpy(dtype=np.float64)
        h = df["high"].to_numpy(dtype=np.float64)
        l = df["low"].to_numpy(dtype=np.float64)
        c = df["close"].to_numpy(dtype=np.float64)
        atr = df["atr"].to_numpy(dtype=np.float64)
        d = df["delta"].to_numpy(dtype=np.float64)
        n = len(df)

        # Build causal M5 Demand Zones (Bullish FVG + Bullish OB/Pivot) and track first touch depth
        active_zones: list[dict] = []
        touches: list[dict] = []

        for i in range(20, n - 18):
            a = max(float(atr[i]), 0.1)
            k = i - 1

            # 1. Bullish FVG created at k (causal)
            if l[k] > h[k - 2] and (l[k] - h[k - 2]) >= 0.2 * a:
                zlo, zhi = float(h[k - 2]), float(l[k])
                if 0.15 * a <= (zhi - zlo) <= 1.8 * a:
                    active_zones.append({"low": zlo, "high": zhi, "idx": k, "kind": "FVG", "tested": False})

            # 2. Bullish Order Block (last bearish candle before >=1.1*ATR bullish displacement)
            body_k = c[k] - o[k]
            if body_k >= 1.1 * a and (c[k - 1] < o[k - 1]):
                zlo, zhi = float(l[k - 1]), float(max(o[k - 1], c[k - 1]))
                if 0.15 * a <= (zhi - zlo) <= 1.8 * a:
                    active_zones.append({"low": zlo, "high": zhi, "idx": k, "kind": "OB", "tested": False})

            # Remove invalidated or old (>120 bars) zones
            active_zones = [
                z for z in active_zones
                if (i - z["idx"]) <= 120 and c[k] >= z["low"] - 0.15 * a and not z["tested"]
            ]

            # Check if bar i enters any fresh demand zone (and didn't already close way below it on bar i)
            for z in active_zones:
                if (i - z["idx"]) < 2:
                    continue
                zw = max(z["high"] - z["low"], 0.1)
                if l[i] <= z["high"] and h[i] >= z["low"]:
                    z["tested"] = True
                    # Depth from bottom: 0.0 = right at z.low (bottom-most), 1.0 = at z.high (top)
                    # Clamp to [0, 1] if wick touched inside/near bottom; track if close broke below z.low
                    broke_close = c[i] < z["low"] - 0.1 * a
                    depth_from_bottom = (l[i] - z["low"]) / zw  # <= 0.25 means reached bottom 25% of zone (or wicked bottom)
                    if broke_close:
                        bucket = "BROKE_CLOSE"
                    elif depth_from_bottom <= 0.25:
                        bucket = "BOTTOM_25%"
                    elif depth_from_bottom <= 0.60:
                        bucket = "MID_25_60%"
                    else:
                        bucket = "TOP_60_100%"

                    # Measure forward bounce over next 12 bars (1 hour M5) BEFORE breaking z.low - 0.2*a
                    ref_price = max(z["low"], min(z["high"], l[i])) if not broke_close else c[i]
                    max_up_atr = 0.0
                    broken_later = broke_close
                    for f in range(i + 1, min(n, i + 13)):
                        up_atr = (h[f] - ref_price) / a
                        if up_atr > max_up_atr:
                            max_up_atr = up_atr
                        if c[f] < z["low"] - 0.2 * a:
                            broken_later = True
                            break

                    has_pos_delta = bool(not np.isnan(d[i]) and d[i] > 0)
                    touches.append({
                        "bucket": bucket,
                        "kind": z["kind"],
                        "b05": max_up_atr >= 0.5,
                        "b10": max_up_atr >= 1.0,
                        "b15": max_up_atr >= 1.5,
                        "survived": not broken_later,
                        "max_up_atr": max_up_atr,
                        "pos_delta": has_pos_delta,
                    })
                    break

        tdf = pd.DataFrame(touches)
        print(f"=== M5 Fresh Demand Zones Tested ({len(df)} bars, {len(tdf)} zone touches) ===")
        print(f"{'Zone Depth':<16} | {'N':>5} {'Bounce>=0.5ATR':>14} {'Bounce>=1.0ATR':>14} {'Bounce>=1.5ATR':>14} {'AvgMaxATR':>10}")
        print("-" * 82)
        for b in ["TOP_60_100%", "MID_25_60%", "BOTTOM_25%", "BROKE_CLOSE"]:
            sub = tdf[tdf["bucket"] == b]
            if len(sub) == 0:
                continue
            print(
                f"{b:<16} | {len(sub):>5} "
                f"{100*sub['b05'].mean():>13.1f}% "
                f"{100*sub['b10'].mean():>13.1f}% "
                f"{100*sub['b15'].mean():>13.1f}% "
                f"{sub['max_up_atr'].mean():>9.2f}"
            )

        # Also check BOTTOM_25% with Positive Delta (if available)
        bot = tdf[tdf["bucket"] == "BOTTOM_25%"]
        bot_d = bot[bot["pos_delta"]]
        if len(bot_d) > 0:
            print("-" * 82)
            print(
                f"{'BOTTOM_25%+Delta+':<16} | {len(bot_d):>5} "
                f"{100*bot_d['b05'].mean():>13.1f}% "
                f"{100*bot_d['b10'].mean():>13.1f}% "
                f"{100*bot_d['b15'].mean():>13.1f}% "
                f"{bot_d['max_up_atr'].mean():>9.2f}"
            )
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
