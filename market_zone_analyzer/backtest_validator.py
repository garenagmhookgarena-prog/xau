"""Walk-forward Chronological Backtest & Validation for Market Zone Analyzer.
Strictly causal: detects zones at time T using ONLY bars <= T, then measures
future touch rate, rejection rate, and invalidation (break) rate on bars > T.
Splits Train (60%) / Validation (20%) / Test (20%) chronologically with zero leakage.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from config import OUTPUT_DIR, SYMBOL, setup_logger
from data_loader import fetch_mt5_multi_tf
from engines.ict_smc import analyze_ict_smc
from engines.market_structure import analyze_market_structure
from engines.order_flow import analyze_order_flow, compute_atr
from engines.zone_status import evaluate_zone_status

log = setup_logger("mza.backtest")


def validate_tf_chronological(df: pd.DataFrame, tf: str) -> dict:
    n = len(df)
    if n < 300:
        return {"timeframe": tf, "note": "insufficient bars"}

    atr14 = compute_atr(df, 14)
    atr50 = compute_atr(df, 50)
    t = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)

    # Walk forward at step=15 bars, evaluating ONLY causal zones formed up to bar i
    splits = {"train": [], "val": [], "test": []}
    s_val = int(n * 0.60)
    s_test = int(n * 0.80)
    seen_keys: set[tuple[str, int]] = set()

    for i in range(150, n - 60, 15):
        sub_df = df.iloc[: i + 1].copy()
        ms = analyze_market_structure(sub_df, tf)
        ict = analyze_ict_smc(sub_df, ms, tf)
        of = analyze_order_flow(sub_df, lookback=150)
        vp = of["volume_profile"]

        sp = "train" if i < s_val else ("val" if i < s_test else "test")
        regime = "TRENDING" if atr14[i] >= 1.05 * atr50[i] else "RANGING"

        for iz in ict["zones"]:
            if iz["origin_idx"] < i - 30:
                continue
            key = (iz["type"], iz["time"])
            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Must be detected BEFORE price responds (still FRESH/TESTED at detection bar i)
            pre_st = evaluate_zone_status(sub_df, iz["low"], iz["high"], iz["type"], iz["time"])
            if pre_st["status"] == "INVALIDATED":
                continue

            # Measure forward response strictly on bars > i (up to +60 bars)
            fwd_df = df.iloc[i + 1 : min(n, i + 61)]
            fwd_st = evaluate_zone_status(fwd_df, iz["low"], iz["high"], iz["type"], iz["time"])

            mid = 0.5 * (iz["low"] + iz["high"])
            vp_al = (vp.val <= mid <= vp.vah)
            splits[sp].append({
                "regime": regime,
                "vp_aligned": vp_al,
                "touched": fwd_st["touch_count"] > 0,
                "rejected": fwd_st["rejection_count"] > 0,
                "invalidated": fwd_st["status"] == "INVALIDATED",
            })

    def summarize(rows: list[dict]) -> dict:
        if not rows:
            return {"zones": 0, "test_rate_pct": 0.0, "rejection_rate_pct": 0.0, "break_rate_pct": 0.0}
        touched = [r for r in rows if r["touched"]]
        rej_of_touched = (100.0 * sum(1 for r in touched if r["rejected"]) / len(touched)) if touched else 0.0
        brk_of_touched = (100.0 * sum(1 for r in touched if r["invalidated"]) / len(touched)) if touched else 0.0
        return {
            "zones": len(rows),
            "touched": len(touched),
            "test_rate_pct": round(100.0 * len(touched) / len(rows), 2),
            "rejection_rate_pct": round(rej_of_touched, 2),
            "break_rate_pct": round(brk_of_touched, 2),
        }

    test_rows = splits["test"]
    return {
        "timeframe": tf,
        "train": summarize(splits["train"]),
        "validation": summarize(splits["val"]),
        "test_oos": summarize(test_rows),
        "test_by_regime": {
            "TRENDING": summarize([r for r in test_rows if r["regime"] == "TRENDING"]),
            "RANGING": summarize([r for r in test_rows if r["regime"] == "RANGING"]),
        },
    }


def main() -> None:
    data, _ = fetch_mt5_multi_tf(SYMBOL)
    report = {"symbol": SYMBOL, "timeframes": {}}
    for tf in ("M5", "M15", "H1", "H4"):
        if tf in data:
            report["timeframes"][tf] = validate_tf_chronological(data[tf], tf)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUTPUT_DIR / "validation_report.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
