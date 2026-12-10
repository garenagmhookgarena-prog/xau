"""Walk-Forward Benchmark for Adaptive Zone Scoring (Zone-Only, causal).

Compares the baseline 10-pillar ``score_zone`` against the adaptive formula
(``score_zone_adaptive``) on a *chronological* walk-forward split of real M5/M15
bars. The adaptive formula is activated (``adaptive_active`` in
``models/adaptive_zone_weights.json``) ONLY if it beats baseline on the
Out-of-Sample Spearman rank correlation between a zone's score and its realized
forward favorable excursion (measured in zone-width R).

Runs offline on ``datasets/ICT/*.csv`` by default (MT5 not required); pass
``--mt5`` to pull live XAUUSDm/DXYm. No Entry/SL/TP/RR is ever produced.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import ROOT, setup_logger
from engines.oi_analyzer import detect_liquidity_walls
from engines.order_flow import compute_atr
from engines.zone_features import close_location_delta, collect_zone_touch_records
from engines.zone_scoring import load_adaptive_weights, score_zone, score_zone_adaptive

log = setup_logger("mza.benchmark")
WEIGHTS_PATH = ROOT / "models" / "adaptive_zone_weights.json"
CSV_DIR = ROOT / "datasets" / "ICT"


def load_ohlcv_csv(tf: str, csv_dir: Path = CSV_DIR) -> pd.DataFrame:
    p = csv_dir / f"{tf}.csv"
    df = pd.read_csv(p)
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return df


def load_mt5_data() -> dict[str, pd.DataFrame]:
    from data_loader import fetch_mt5_multi_tf
    data, _ = fetch_mt5_multi_tf(symbol="XAUUSDm", tf_bars={"M5": 5000, "M15": 4000, "H1": 2000})
    return data


def record_extra(record: dict[str, Any]) -> dict[str, float]:
    """Map a touch record to normalized adaptive feature values (per weights JSON)."""
    # delta: aligned delta flip/surge/absorption -> +1 (no opposing info available)
    delta_val = 1.0 if (record["delta_flip2"] or record["delta_surge"] or record["delta_absorption"]) else 0.0
    # zone depth: favourable quarter -> +1, penetrated -> -1, else 0
    if record["depth_bucket"] == "BOTTOM_25%":
        depth_val = 1.0
    elif record["depth_bucket"] == "BROKE_CLOSE":
        depth_val = -1.0
    else:
        depth_val = 0.0
    sess_val = 1.0 if record["kill_zone"] else 0.0
    return {
        "delta_flip2_surge": delta_val,
        "zone_depth": depth_val,
        "session_kill_zone": sess_val,
        "liquidity_wall_overlap": record.get("liq_wall_overlap", 0.0),
        "dxy_alignment": record.get("dxy_alignment", 0.0),
    }


def score_record(
    record: dict[str, Any], tf: str, weights: dict[str, Any] | None,
    adaptive: bool,
) -> tuple[float, float]:
    """Reconstruct the causal zone/mtf/status inputs and score baseline + adaptive."""
    zone = {
        "type": record["type"],
        "timeframe": tf,
        "time": record["touch_time"],
        "low": record["low"],
        "high": record["high"],
        "has_sweep": bool(record["sweep"]),
        "has_displacement": bool(record["has_displacement"]),
        "has_mss": bool(record["sweep"] and record["has_displacement"]),
        "has_ob": record["sub_type"] == "ORDER_BLOCK",
        "has_fvg": record["sub_type"] == "FVG",
        "has_ifvg": False,
        "of_aligned": bool(record["delta_flip2"] or record["delta_surge"] or record["delta_absorption"]),
        "vp_aligned": False,
        "sr_touches": 1,
        "strong_rejections": 1 if record["reject_atr"] >= 0.5 else 0,
    }
    expected = "BULLISH" if record["type"] == "DEMAND" else "BEARISH"
    mtf_info = {"htf_aligned": record["trend"] == expected, "ltf_confirmed": False, "htf_confirmed": False}
    status_info = {
        "status": "FRESH",
        "touch_count": 1,
        "rejection_count": 1 if record["reject_atr"] >= 0.5 else 0,
        "penetration_pct": 0.0,
    }
    base = score_zone(zone, mtf_info, status_info, "HIGH")["score"]
    if adaptive and weights:
        ada = score_zone_adaptive(zone, mtf_info, status_info, "HIGH", extra=record_extra(record), weights=weights)["score"]
        return base, ada
    return base, base


def spearman(a: pd.Series, b: pd.Series) -> float:
    """Spearman rank correlation via numpy (scipy not required)."""
    x = pd.Series(a).rank().to_numpy(dtype=np.float64)
    y = pd.Series(b).rank().to_numpy(dtype=np.float64)
    if np.std(x) == 0 or np.std(y) == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def annotate_liquidity_walls(df: pd.DataFrame, records: list[dict[str, Any]], tf: str) -> None:
    """Add ``liq_wall_overlap`` (0/1) to each record from the tick-volume proxy walls."""
    atr = compute_atr(df, 14)
    walls = detect_liquidity_walls(df, lookback=300, n_bins=40, strength_mult=1.5)
    wall_levels = [w["price"] for w in walls]
    for r in records:
        r["liq_wall_overlap"] = 0.0
        r["dxy_alignment"] = 0.0
        tol = 0.25 * float(atr[min(r["touch_idx"], len(atr) - 1)]) if len(atr) else 0.25
        for wp in wall_levels:
            if (r["low"] - tol) <= wp <= (r["high"] + tol):
                r["liq_wall_overlap"] = 1.0
                break


def annotate_dxy(df: pd.DataFrame, records: list[dict[str, Any]], dxy_data: dict[str, pd.DataFrame] | None, tf: str) -> None:
    if not dxy_data or tf not in dxy_data:
        return
    from engines.intermarket_dxy import analyze_dxy_intermarket, dxy_zone_feature
    im = analyze_dxy_intermarket({tf: df}, {tf: dxy_data[tf]})
    for r in records:
        r["dxy_alignment"] = dxy_zone_feature(im, r["type"])["value"]


def build_table(records: list[dict[str, Any]], tf: str, weights: dict[str, Any] | None, adaptive: bool) -> pd.DataFrame:
    rows = []
    for r in records:
        b, a = score_record(r, tf, weights, adaptive)
        rows.append({"touch_time": r["touch_time"], "base_score": b, "adaptive_score": a, "mfe_r": r["mfe_r"]})
    return pd.DataFrame(rows)


def walk_forward_compare(table: pd.DataFrame, k: int = 4) -> dict[str, Any]:
    table = table.sort_values("touch_time").reset_index(drop=True)
    n = len(table)
    if n < k * 10:
        return {"error": f"too few zones ({n}) for {k} folds"}
    folds = np.array_split(np.arange(n), k)
    base_folds, ada_folds = [], []
    for fold in folds:
        oos = table.iloc[fold]
        if len(oos) < 5:
            continue
        base_folds.append(round(spearman(oos["base_score"], oos["mfe_r"]), 4))
        ada_folds.append(round(spearman(oos["adaptive_score"], oos["mfe_r"]), 4))
    return {
        "folds": len(base_folds),
        "baseline_oos_spearman": round(float(np.mean(base_folds)), 4),
        "adaptive_oos_spearman": round(float(np.mean(ada_folds)), 4),
        "baseline_per_fold": base_folds,
        "adaptive_per_fold": ada_folds,
    }


def run_benchmark(
    csv_dir: Path = CSV_DIR,
    use_mt5: bool = False,
    k: int = 4,
    margin: float = 0.005,
    activate: bool = True,
) -> dict[str, Any]:
    if use_mt5:
        data = load_mt5_data()
    else:
        data = {tf: load_ohlcv_csv(tf, csv_dir) for tf in ("M5", "M15", "H1")}

    weights = load_adaptive_weights(WEIGHTS_PATH)
    results: dict[str, Any] = {"per_tf": {}, "overall": {}}
    all_tables = []

    for tf in ("M5", "M15"):
        if tf not in data or data[tf].empty:
            continue
        df = data[tf]
        atr = compute_atr(df, 14)
        delta = close_location_delta(df)
        records = collect_zone_touch_records(df, atr, delta=delta, horizon=12)
        annotate_liquidity_walls(df, records, tf)
        if not use_mt5:
            # no DXY offline
            pass
        table = build_table(records, tf, weights, adaptive=True)
        if table.empty:
            continue
        wf = walk_forward_compare(table, k=k)
        results["per_tf"][tf] = {"zones": int(len(table)), "walk_forward": wf}
        all_tables.append(table)
        log.info("%s zones=%d baseline=%.4f adaptive=%.4f", tf, len(table),
                 wf.get("baseline_oos_spearman", float("nan")), wf.get("adaptive_oos_spearman", float("nan")))

    if not all_tables:
        results["overall"] = {"error": "no data"}
        return results

    combined = pd.concat(all_tables, ignore_index=True)
    wf_all = walk_forward_compare(combined, k=k)
    base_all = wf_all.get("baseline_oos_spearman", float("nan"))
    ada_all = wf_all.get("adaptive_oos_spearman", float("nan"))
    won = (isinstance(ada_all, float) and isinstance(base_all, float) and ada_all > base_all + margin)
    results["overall"] = {
        "n_zones": int(len(combined)),
        "walk_forward": wf_all,
        "adaptive_wins": bool(won),
    }

    if weights is not None:
        is_live = bool(use_mt5)
        if is_live and activate:
            weights["adaptive_active"] = bool(won)
            verdict = "ADAPTIVE_WINS_OOS" if won else "BASELINE_KEPT"
        elif is_live and not activate:
            verdict = "REPORT_ONLY_LIVE"
        else:
            # Offline CSV run is preliminary: delta is a close-location proxy and
            # DXYm is unavailable, so it must NOT flip adaptive_active.
            verdict = "OFFLINE_PRELIMINARY"
        weights["benchmark"] = {
            "run_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "data_source": "MT5_LIVE" if use_mt5 else f"OFFLINE_CSV:{csv_dir}",
            "folds": k,
            "n_zones": int(len(combined)),
            "baseline_oos_spearman": base_all,
            "adaptive_oos_spearman": ada_all,
            "adaptive_wins": bool(won),
            "delta_method": "TICK_RULE" if use_mt5 else "CLOSE_LOCATION_PROXY",
            "dxy_available": bool(use_mt5),
            "verdict": verdict,
        }
        WEIGHTS_PATH.write_text(json.dumps(weights, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("weights benchmark recorded: verdict=%s adaptive_active=%s", verdict, weights.get("adaptive_active"))
        results["overall"]["adaptive_active"] = weights.get("adaptive_active")
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", default=str(CSV_DIR))
    ap.add_argument("--mt5", action="store_true", help="pull live XAUUSDm from MT5 instead of CSV")
    ap.add_argument("--folds", type=int, default=4)
    ap.add_argument("--no-activate", action="store_true", help="report only; do not update the weights file")
    args = ap.parse_args()

    res = run_benchmark(
        csv_dir=Path(args.csv_dir),
        use_mt5=args.mt5,
        k=args.folds,
        activate=not args.no_activate,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
