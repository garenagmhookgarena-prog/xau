"""MT5 Data Loader with strict causal validation (closed bars only, no duplicates, gap check)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

from config import SYMBOL, TF_SECONDS, TIMEFRAME_BARS, setup_logger

log = setup_logger("mza.data")

MT5_TF_MAP = {
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}


@dataclass
class DataQualityReport:
    timeframe: str
    requested_bars: int
    raw_bars: int
    closed_bars: int
    duplicates_removed: int
    missing_gaps: int
    has_spread: bool
    has_real_bid_ask_volume: bool
    confidence: str
    notes: list[str]


def validate_and_clean_bars(df: pd.DataFrame, tf: str, requested: int) -> tuple[pd.DataFrame, DataQualityReport]:
    """Validate OHLCV DataFrame: drop forming bar, sort, deduplicate, check gaps."""
    notes: list[str] = []
    if df is None or df.empty:
        raise ValueError(f"No data returned for {tf}")

    raw_len = len(df)
    # Drop last bar assuming it may still be forming (strict causal closed-bar rule)
    if len(df) > 1:
        df = df.iloc[:-1].copy()
        notes.append("Dropped latest forming bar; using closed bars only.")

    required_cols = {"time", "open", "high", "low", "close"}
    missing_cols = required_cols - set(df.columns)
    if missing_cols:
        raise ValueError(f"{tf} missing required columns: {missing_cols}")

    df = df.sort_values("time").reset_index(drop=True)
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)
    dups = before_dedup - len(df)

    # Ensure numeric types and drop NaNs
    for col in ("open", "high", "low", "close"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["time", "open", "high", "low", "close"]).reset_index(drop=True)

    if "tick_volume" not in df.columns:
        df["tick_volume"] = 0.0
        notes.append("tick_volume column missing; set to 0.")
    else:
        df["tick_volume"] = pd.to_numeric(df["tick_volume"], errors="coerce").fillna(0.0)

    has_spread = "spread" in df.columns and df["spread"].notna().any()
    if not has_spread:
        df["spread"] = 0.0
        notes.append("spread column unavailable.")

    # Check real_volume (MT5 Forex/CFD usually has real_volume == 0)
    has_real_vol = "real_volume" in df.columns and bool((df["real_volume"] > 0).any())
    if not has_real_vol:
        notes.append("Real Bid/Ask volume unavailable; Order Flow uses Tick Volume proxy.")

    # Check timestamp gaps (> 2x expected bar interval, excluding weekend > 48h)
    diffs = np.diff(df["time"].to_numpy(dtype=np.int64))
    tf_sec = TF_SECONDS.get(tf, 300)
    gaps = int(np.sum((diffs > tf_sec * 2) & (diffs < 48 * 3600)))

    closed_len = len(df)
    if closed_len >= int(0.9 * requested) and gaps <= 5:
        conf = "HIGH"
    elif closed_len >= 200:
        conf = "MEDIUM"
    else:
        conf = "LOW"

    report = DataQualityReport(
        timeframe=tf,
        requested_bars=requested,
        raw_bars=raw_len,
        closed_bars=closed_len,
        duplicates_removed=dups,
        missing_gaps=gaps,
        has_spread=has_spread,
        has_real_bid_ask_volume=has_real_vol,
        confidence=conf,
        notes=notes,
    )
    return df, report


def fetch_mt5_multi_tf(
    symbol: str = SYMBOL,
    tf_bars: dict[str, int] | None = None,
) -> tuple[dict[str, pd.DataFrame], dict[str, DataQualityReport]]:
    """Connect to MT5 and fetch M5, M15, H1, H4 closed bars."""
    tf_bars = tf_bars or TIMEFRAME_BARS
    if not mt5.initialize():
        err = mt5.last_error()
        log.error("MT5 initialize failed: %s", err)
        raise RuntimeError(f"MT5 initialize failed: {err}")

    data: dict[str, pd.DataFrame] = {}
    reports: dict[str, DataQualityReport] = {}
    try:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"Symbol {symbol} not found in MT5")
        if not info.visible:
            mt5.symbol_select(symbol, True)

        for tf_name, count in tf_bars.items():
            tf_code = MT5_TF_MAP[tf_name]
            # Request count + 1 so after dropping forming bar we still have ~count closed bars
            rates = mt5.copy_rates_from_pos(symbol, tf_code, 0, count + 1)
            if rates is None or len(rates) == 0:
                raise RuntimeError(f"Failed to fetch {symbol} {tf_name}: {mt5.last_error()}")
            raw_df = pd.DataFrame(rates)
            clean_df, rep = validate_and_clean_bars(raw_df, tf_name, count)
            data[tf_name] = clean_df
            reports[tf_name] = rep
            log.info(
                "Loaded %s %s: %d closed bars (dups=%d, gaps=%d, conf=%s)",
                symbol, tf_name, rep.closed_bars, rep.duplicates_removed, rep.missing_gaps, rep.confidence,
            )
    finally:
        mt5.shutdown()

    return data, reports
