"""Order Flow Footprint Engine (Tick-Rule Proxy for MT5 CFD).
Vectorized with NumPy to compute Footprint, Imbalances, Stacked Imbalances,
Absorption, Delta, CVD, POC, and +/- Hotspots across 300-2000+ candles fast.
Strictly discloses that MT5 CFD data is a Tick-Rule Proxy, not real exchange tape.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


TF_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}


def compute_footprint_from_data(
    bars_df: pd.DataFrame,
    ticks_df: pd.DataFrame,
    step: float = 0.5,
    imbalance_ratio: float = 2.5,
    min_imbalance_vol: int = 4,
) -> dict[str, Any]:
    """Build Footprint candles from OHLC bars and raw tick stream using vectorized Tick Rule."""
    if bars_df.empty:
        return {
            "source_note": "Tick-Rule Proxy (MT5 CFD real Bid/Ask volume unavailable)",
            "candles": [],
            "cvd": 0,
        }

    step = max(float(step), 0.1)
    bars = bars_df.sort_values("time").reset_index(drop=True)
    bar_times = bars["time"].to_numpy(dtype=np.int64)
    n_bars = len(bars)
    bar_secs = int(bar_times[-1] - bar_times[-2]) if n_bars >= 2 else 300

    # Group ticks by bar_idx and rounded price bin in vectorized NumPy
    bar_bins: list[dict[float, list[int]]] = [{} for _ in range(n_bars)]

    if not ticks_df.empty:
        t_df = ticks_df.sort_values("time_msc").reset_index(drop=True)
        if "bid" in t_df.columns and "ask" in t_df.columns:
            mid = 0.5 * (t_df["bid"].to_numpy(dtype=np.float64) + t_df["ask"].to_numpy(dtype=np.float64))
        else:
            mid = t_df["bid"].to_numpy(dtype=np.float64)

        diffs = np.diff(mid, prepend=mid[0])
        dirs = np.empty(len(mid), dtype=np.int8)
        last_dir = 1
        # Fast tick-rule direction propagation (only nonzero diffs flip state)
        nz_idx = np.flatnonzero(diffs != 0)
        dirs.fill(1)
        if len(nz_idx) > 0:
            prev_i = 0
            for idx in nz_idx:
                if idx > prev_i:
                    dirs[prev_i:idx] = last_dir
                last_dir = 1 if diffs[idx] > 0 else -1
                dirs[idx] = last_dir
                prev_i = idx + 1
            if prev_i < len(mid):
                dirs[prev_i:] = last_dir

        t_sec = t_df["time_msc"].to_numpy(dtype=np.int64) // 1000
        # Map each tick to its bar index
        b_idx = np.searchsorted(bar_times, t_sec, side="right") - 1
        valid = (b_idx >= 0) & (b_idx < n_bars) & (t_sec < bar_times[-1] + bar_secs)
        b_idx = b_idx[valid]
        p_bins = np.round(np.round(mid[valid] / step) * step, 2)
        d_val = dirs[valid]

        # Aggregate unique (bar_idx, price_bin, dir) counts in C-speed NumPy
        is_buy = (d_val >= 0).astype(np.int64)
        # Encode key for fast bincount/unique
        min_p = float(p_bins.min()) if len(p_bins) else 0.0
        p_int = np.round((p_bins - min_p) / step).astype(np.int64)
        stride = int(p_int.max()) + 2 if len(p_int) else 2
        keys = b_idx * stride + p_int

        uniq_keys, inv = np.unique(keys, return_inverse=True)
        ask_counts = np.bincount(inv, weights=is_buy, minlength=len(uniq_keys)).astype(np.int64)
        bid_counts = np.bincount(inv, weights=1 - is_buy, minlength=len(uniq_keys)).astype(np.int64)

        u_bar = uniq_keys // stride
        u_pint = uniq_keys % stride
        u_price = np.round(min_p + u_pint * step, 2)

        for bi, pr, bv, av in zip(u_bar.tolist(), u_price.tolist(), bid_counts.tolist(), ask_counts.tolist()):
            bar_bins[bi][pr] = [bv, av]

    candles_out: list[dict[str, Any]] = []
    cvd = 0

    opens = bars["open"].to_numpy(dtype=float)
    highs = bars["high"].to_numpy(dtype=float)
    lows = bars["low"].to_numpy(dtype=float)
    closes = bars["close"].to_numpy(dtype=float)

    for idx in range(n_bars):
        t_start = int(bar_times[idx])
        bins = bar_bins[idx]
        sorted_prices = sorted(bins.keys(), reverse=True)

        poc_price = None
        poc_vol = -1
        total_bid = 0
        total_ask = 0

        for p in sorted_prices:
            bv, av = bins[p]
            total_bid += bv
            total_ask += av
            if (bv + av) > poc_vol:
                poc_vol = bv + av
                poc_price = p

        levels = []
        for p in sorted_prices:
            bv, av = bins[p]
            p_below = round(p - step, 2)
            p_above = round(p + step, 2)
            bv_below = bins.get(p_below, [0, 0])[0]
            av_above = bins.get(p_above, [0, 0])[1]

            buy_imb = av >= min_imbalance_vol and av >= imbalance_ratio * max(bv_below, 1)
            sell_imb = bv >= min_imbalance_vol and bv >= imbalance_ratio * max(av_above, 1)

            levels.append({
                "price": p,
                "bid": bv,
                "ask": av,
                "vol": bv + av,
                "delta": av - bv,
                "is_poc": (p == poc_price and poc_vol > 0),
                "buy_imb": buy_imb,
                "sell_imb": sell_imb,
            })

        bar_delta = total_ask - total_bid
        cvd += bar_delta

        # Stacked Imbalances (3+ consecutive levels)
        stacked_imbs = []
        run_buy = []
        run_sell = []
        for lv in levels:
            if lv["buy_imb"]:
                run_buy.append(lv["price"])
            else:
                if len(run_buy) >= 3:
                    stacked_imbs.append({"side": "BUY", "price": run_buy[len(run_buy) // 2], "count": len(run_buy)})
                run_buy = []
            if lv["sell_imb"]:
                run_sell.append(lv["price"])
            else:
                if len(run_sell) >= 3:
                    stacked_imbs.append({"side": "SELL", "price": run_sell[len(run_sell) // 2], "count": len(run_sell)})
                run_sell = []
        if len(run_buy) >= 3:
            stacked_imbs.append({"side": "BUY", "price": run_buy[len(run_buy) // 2], "count": len(run_buy)})
        if len(run_sell) >= 3:
            stacked_imbs.append({"side": "SELL", "price": run_sell[len(run_sell) // 2], "count": len(run_sell)})

        # Absorption & +/- Hotspots
        signals = []
        bull_bar = closes[idx] >= opens[idx]
        if poc_vol > 0 and (total_bid + total_ask) > 0:
            if not bull_bar and bar_delta > 0 and abs(bar_delta) >= 0.12 * (total_bid + total_ask):
                signals.append("ABS_SELL")
            elif bull_bar and bar_delta < 0 and abs(bar_delta) >= 0.12 * (total_bid + total_ask):
                signals.append("ABS_BUY")

        active_cnt = max(1, len(levels))
        avg_lvl_vol = (total_bid + total_ask) / active_cnt
        delta_thresh = max(8, int(round(avg_lvl_vol * 0.35)))
        mid_bar = 0.5 * (highs[idx] + lows[idx])
        hotspots = []
        for lv in levels:
            if lv["delta"] >= delta_thresh and (lv["is_poc"] or lv["buy_imb"] or lv["price"] <= mid_bar):
                hotspots.append({"price": lv["price"], "sign": "+", "delta": lv["delta"], "poc": lv["is_poc"]})
            elif lv["delta"] <= -delta_thresh and (lv["is_poc"] or lv["sell_imb"] or lv["price"] >= mid_bar):
                hotspots.append({"price": lv["price"], "sign": "-", "delta": lv["delta"], "poc": lv["is_poc"]})

        candles_out.append({
            "time": datetime.fromtimestamp(t_start, tz=timezone.utc).strftime("%H:%M"),
            "timestamp": t_start,
            "open": round(float(opens[idx]), 3),
            "high": round(float(highs[idx]), 3),
            "low": round(float(lows[idx]), 3),
            "close": round(float(closes[idx]), 3),
            "bull": bool(bull_bar),
            "total_vol": total_bid + total_ask,
            "delta": bar_delta,
            "cvd": cvd,
            "poc": poc_price,
            "stacked_imbs": stacked_imbs,
            "signals": signals,
            "hotspots": hotspots,
            "levels": levels,
        })

    return {
        "source_note": "Tick-Rule Proxy (MT5 CFD real Bid/Ask volume unavailable)",
        "candles": candles_out,
        "cvd": cvd,
    }


def fetch_live_footprint(
    symbol: str = "XAUUSDm",
    timeframe: str = "M5",
    num_bars: int = 300,
    step: float = 0.5,
) -> dict[str, Any]:
    """Fetch live bars + raw ticks from MT5 and compute Footprint matrix."""
    tf_const = TF_MAP.get(timeframe.upper(), mt5.TIMEFRAME_M5)
    if not mt5.initialize():
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, max(10, min(num_bars, 2000)))
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"Failed to load {symbol} {timeframe} rates: {mt5.last_error()}")

    bars_df = pd.DataFrame(rates)
    start_dt = datetime.fromtimestamp(int(bars_df["time"].min()), tz=timezone.utc)
    end_dt = datetime.now(timezone.utc)
    ticks = mt5.copy_ticks_range(symbol, start_dt, end_dt, mt5.COPY_TICKS_ALL)
    ticks_df = pd.DataFrame(ticks) if ticks is not None and len(ticks) > 0 else pd.DataFrame()

    res = compute_footprint_from_data(bars_df, ticks_df, step=step)
    res["symbol"] = symbol
    res["timeframe"] = timeframe.upper()
    res["step"] = step
    res["last_close"] = round(float(bars_df["close"].iloc[-1]), 3)
    return res
