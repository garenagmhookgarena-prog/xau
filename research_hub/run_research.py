#!/usr/bin/env python
"""XAUUSD AI Suite - Research Hub runner (work order experiments 1-7).

Usage
-----
    F:\\XAUUSD_AI_Suite\\venv\\Scripts\\python.exe run_research.py
    ... run_research.py --bars-m5 20000 --bars-m15 15000 --exp7-bars 50000
    ... run_research.py --skip-mt5              # CSV-only run (no DXY arm)
    ... run_research.py --refresh-mt5           # re-pull real DXYm/XAUUSDm bars

Everything is written to ``research_hub/results`` and nothing outside
``research_hub`` (plus the optional MT5 cache in ``research_hub/cache``) is
modified.  The production app and the manual trading UI are never touched.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

HUB = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub import core, dxy, experiments, ict, models  # noqa: E402
from hub.core import RESULTS, rate_stats  # noqa: E402

TF_HORIZON = {"M5": 48, "M15": 32}      # 4h on M5, 8h on M15 forward window
TF_MAX_AGE = {"M5": 576, "M15": 192}    # 48h zone lifetime cap (research setting)
TF_ICT_STRIDE = {"M5": 96, "M15": 32}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def scan(df: pd.DataFrame, tf: str, use_ict: bool = True) -> list[dict]:
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=TF_HORIZON[tf], max_age=TF_MAX_AGE[tf])
    log(f"  {tf}: {len(df)} bars -> {len(recs)} first-touch zone records")
    if use_ict and recs:
        t0 = time.time()
        ctx = ict.ICTContext(df, stride=TF_ICT_STRIDE[tf])
        ctx.annotate(recs)
        log(f"  {tf}: ICT context annotated ({ctx.calls} cached engine calls, {time.time()-t0:.1f}s)")
    return recs


def aligned_frame(m: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame({
        "time": m["time"].to_numpy(dtype=np.int64),
        "open": m["xau_open"].to_numpy(dtype=np.float64),
        "high": m["xau_high"].to_numpy(dtype=np.float64),
        "low": m["xau_low"].to_numpy(dtype=np.float64),
        "close": m["xau_close"].to_numpy(dtype=np.float64),
        "tick_volume": m["xau_tick_volume"].to_numpy(dtype=np.float64),
        "real_volume": 0.0,
        "spread": 0.0,
    })
    return core.add_time_features(d)


def to_csv(path: Path, rows: list[dict], cols: list[str] | None = None) -> None:
    if not rows:
        return
    df = pd.DataFrame(rows)
    if cols:
        df = df[[c for c in cols if c in df.columns]]
    df.to_csv(path, index=False, encoding="utf-8-sig")


def flatten_group_rows(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        out.append({
            "group": r.get("group"),
            "n": r.get("n"),
            "bounce_1r_pct": (r.get("bounce_1r") or {}).get("pct"),
            "bounce_1r_ci": f"{(r.get('bounce_1r') or {}).get('ci_lo')}-{(r.get('bounce_1r') or {}).get('ci_hi')}",
            "bounce_2r_pct": (r.get("bounce_2r") or {}).get("pct"),
            "bounce_2r_ci": f"{(r.get('bounce_2r') or {}).get('ci_lo')}-{(r.get('bounce_2r') or {}).get('ci_hi')}",
            "broke_pct": (r.get("broke") or {}).get("pct"),
            "swept_pct": (r.get("swept") or {}).get("pct"),
            "mfe_r_mean": (r.get("mfe_r") or {}).get("mean"),
            "mean_mitigation": (r.get("mean_mitigation") or {}).get("mean"),
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bars-m5", type=int, default=20000)
    ap.add_argument("--bars-m15", type=int, default=15000)
    ap.add_argument("--exp7-bars", type=int, default=50000)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--skip-mt5", action="store_true", help="skip the DXYm arm")
    ap.add_argument("--refresh-mt5", action="store_true", help="re-download MT5 bars")
    ap.add_argument("--only", default="1,2,3,4,5,6,7")
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    core.ensure_dirs()
    started = time.time()
    results: dict = {
        "meta": {
            "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
            "runner": str(Path(__file__).resolve()),
            "data_root": str(core.CSV_DIR),
            "bars": {"m5": args.bars_m5, "m15": args.bars_m15, "exp7": args.exp7_bars},
            "folds": args.folds,
            "timezone_note": "CSV/MT5 stamps are broker EET/EEST; converted to UTC with EU-DST rule",
            "delta_note": "Delta = CLOSE_LOCATION_PROXY (volume-scaled) on OHLC data",
            "zone_only": "no Entry/SL/TP/RR is produced anywhere in this research",
        },
        "experiments": {},
        "errors": {},
    }

    # ------------------------------------------------------------------ data
    log("loading CSV data ...")
    data = {
        "M5": core.load_csv("M5", args.bars_m5),
        "M15": core.load_csv("M15", args.bars_m15),
    }
    for tf, df in data.items():
        log(f"  {tf}: {df['server_time'].iloc[0]} .. {df['server_time'].iloc[-1]} ({len(df)} bars)")

    log("scanning zones + ICT context ...")
    records = {tf: scan(df, tf) for tf, df in data.items()}
    results["meta"]["records"] = {tf: len(r) for tf, r in records.items()}
    results["meta"]["bar_range"] = {
        tf: {"first_utc": pd.to_datetime(int(df["time"].iloc[0]), unit="s").isoformat(),
             "last_utc": pd.to_datetime(int(df["time"].iloc[-1]), unit="s").isoformat(),
             "bars": int(len(df))}
        for tf, df in data.items()
    }

    # ------------------------------------------------------- experiment 1
    if "1" in only:
        log("experiment 1: multi-confluence ...")
        results["experiments"]["exp1"] = experiments.exp1_confluence(records, ("M5", "M15"))
        for tf in ("M5", "M15"):
            tab = results["experiments"]["exp1"].get(tf, {})
            if tab:
                for grp, row in tab["confluence_oos"].items():
                    if row:
                        log(f"  {tf} confluence={grp} n={row['n']} 1R={row['bounce_1r']['pct']}% 2R={row['bounce_2r']['pct']}%")

    # ------------------------------------------------------- experiment 2A
    if "2" in only:
        log("experiment 2A: delta x session (CSV) ...")
        results["experiments"]["exp2a"] = experiments.exp2_delta_session(records, ("M5", "M15"))

    # ------------------------------------------------------- experiments 3-6
    if "3" in only:
        log("experiment 3: mitigation % ...")
        results["experiments"]["exp3"] = experiments.exp3_mitigation(records, ("M5", "M15"))
    if "4" in only:
        log("experiment 4: zone age / time decay ...")
        results["experiments"]["exp4"] = experiments.exp4_age(records, ("M5", "M15"))
    if "5" in only:
        log("experiment 5: approach speed ...")
        results["experiments"]["exp5"] = experiments.exp5_approach(records, ("M5", "M15"))
    if "6" in only:
        log("experiment 6: NY 08:30 / 09:30 windows ...")
        results["experiments"]["exp6"] = experiments.exp6_ny_windows(records, ("M5", "M15"))

    # ------------------------------------------------------- experiment 2B (MT5 DXYm)
    if "2" in only:
        results["experiments"]["exp2b"] = {"available": False, "reason": "skipped"}
        if args.skip_mt5:
            results["experiments"]["exp2b"]["reason"] = "MT5 disabled by --skip-mt5"
            log("experiment 2B: skipped (--skip-mt5)")
        else:
            log("experiment 2B: real MT5 XAUUSDm + DXYm projection ...")
            try:
                arm = {"available": False, "tf": {}}
                for tf, bars in (("M5", 10000), ("M15", 6000)):
                    m = dxy.load_aligned(tf, bars, refresh=args.refresh_mt5)
                    if m is None:
                        arm["tf"][tf] = {"available": False, "reason": "DXYm/XAUUSDm data unavailable"}
                        continue
                    frame = aligned_frame(m)
                    recs = scan(frame, tf)
                    diag = dxy.annotate_dxy(recs, m, tf)
                    matched = [r for r in recs if r["dxy_match"] and r["dxy_valid"]]
                    unmatched = [r for r in recs if not (r["dxy_match"] and r["dxy_valid"])]
                    combo = [r for r in matched if (r["delta_surge"] or r["delta_flip2"])
                             and r["session_ny"] in ("LONDON", "NY")]
                    rest = [r for r in recs if r not in combo]
                    is_rec, oos = core.time_split(recs, 0.4)
                    arm["tf"][tf] = {
                        "available": True,
                        "rows": len(m),
                        "first_utc": pd.to_datetime(int(m["time"].iloc[0]), unit="s").isoformat(),
                        "last_utc": pd.to_datetime(int(m["time"].iloc[-1]), unit="s").isoformat(),
                        "diagnostics": diag,
                        "n_matched": len(matched),
                        "matched": _metrics(matched),
                        "unmatched": _metrics(unmatched),
                        "combo_dxy_delta_session": _metrics(combo),
                        "rest": _metrics(rest),
                        "lift": {
                            "dxy_match_vs_not_2r": experiments._diff(matched, unmatched, "bounce_2r"),
                            "dxy_match_vs_not_1r": experiments._diff(matched, unmatched, "bounce_1r"),
                            "combo_vs_rest_2r": experiments._diff(combo, rest, "bounce_2r"),
                            "combo_vs_rest_1r": experiments._diff(combo, rest, "bounce_1r"),
                        },
                        "oos_n": len(oos),
                    }
                arm["available"] = any(v.get("available") for v in arm["tf"].values())
                try:
                    arm["tick_rule_check"] = dxy.tick_rule_delta_check(days=3)
                except Exception as exc:
                    arm["tick_rule_check"] = {"available": False, "reason": str(exc)}
                results["experiments"]["exp2b"] = arm
                log(f"  exp2B available={arm['available']} tick_rule={arm.get('tick_rule_check', {}).get('spearman_proxy_vs_tickrule')}")
            except Exception as exc:
                results["experiments"]["exp2b"] = {"available": False, "reason": f"{exc}"}
                results["errors"]["exp2b"] = traceback.format_exc()
                log(f"  exp2B failed: {exc}")

    # ------------------------------------------------------- experiment 7
    if "7" in only:
        log(f"experiment 7: model bake-off on {args.exp7_bars} M5 bars ...")
        try:
            big = core.load_csv("M5", args.exp7_bars)
            big_recs = scan(big, "M5")
            t0 = time.time()
            results["experiments"]["exp7"] = models.run_experiment7(big_recs, tf="M5", folds=args.folds)
            results["experiments"]["exp7"]["bars"] = int(len(big))
            results["experiments"]["exp7"]["range"] = {
                "first_utc": pd.to_datetime(int(big["time"].iloc[0]), unit="s").isoformat(),
                "last_utc": pd.to_datetime(int(big["time"].iloc[-1]), unit="s").isoformat(),
            }
            log(f"  exp7 done in {time.time()-t0:.0f}s: " + ", ".join(
                f"{k} rho={v['spearman_mean']}" for k, v in results["experiments"]["exp7"]["summary"].items()))
            big_recs_csv = [r for r in big_recs]
            to_csv(RESULTS / "csv" / "dataset_m5_exp7_touches.csv", big_recs_csv)
        except Exception as exc:
            results["errors"]["exp7"] = traceback.format_exc()
            log(f"  exp7 failed: {exc}")

    # ------------------------------------------------------- CSV exports
    log("writing CSV tables ...")
    csv_dir = RESULTS / "csv"

    def dump(groups: dict, name: str) -> None:
        for tf, tab in groups.items():
            if not isinstance(tab, dict):
                continue
            rows = tab.get("oos") or tab.get("full")
            if rows:
                to_csv(csv_dir / f"{name}_{tf}_oos.csv", flatten_group_rows(rows))

    if "1" in only:
        for tf, tab in results["experiments"]["exp1"].items():
            if isinstance(tab, dict) and "confluence_oos" in tab:
                to_csv(csv_dir / f"exp1_confluence_{tf}_oos.csv",
                       flatten_group_rows([r for r in tab["confluence_oos"].values() if r]))
    if "2" in only:
        for tf, tab in results["experiments"].get("exp2a", {}).items():
            if isinstance(tab, dict) and "delta_oos" in tab:
                to_csv(csv_dir / f"exp2a_delta_{tf}_oos.csv", flatten_group_rows(tab["delta_oos"]))
                to_csv(csv_dir / f"exp2a_session_{tf}_oos.csv", flatten_group_rows(tab["session_oos"]))
    if "3" in only:
        dump(results["experiments"].get("exp3", {}), "exp3_mitigation")
    if "4" in only:
        for tf, tab in results["experiments"].get("exp4", {}).items():
            if isinstance(tab, dict) and "fine_oos" in tab:
                to_csv(csv_dir / f"exp4_age_{tf}_oos.csv", tab["fine_oos"])
                to_csv(csv_dir / f"exp4_agebuckets_{tf}_oos.csv", flatten_group_rows(tab["oos"]))
    if "5" in only:
        for tf, tab in results["experiments"].get("exp5", {}).items():
            if isinstance(tab, dict) and "oos" in tab:
                to_csv(csv_dir / f"exp5_approach_{tf}_oos.csv", flatten_group_rows(tab["oos"]))
    if "6" in only:
        for tf, tab in results["experiments"].get("exp6", {}).items():
            if isinstance(tab, dict) and "oos" in tab:
                to_csv(csv_dir / f"exp6_nywindows_{tf}_oos.csv", flatten_group_rows(tab["oos"]))
    if "7" in only and "exp7" in results["experiments"]:
        e7 = results["experiments"]["exp7"]
        rows = []
        for model, folds in e7["per_model_folds"].items():
            for f, fm in enumerate(folds):
                rows.append({
                    "model": model, "fold": f, "n": fm.get("n"), "spearman": fm.get("spearman"),
                    "base_bounce2r": (fm.get("base_bounce2r") or {}).get("pct"),
                    "precision_top20": (fm.get("precision_top20") or {}).get("pct"),
                    "precision_AA": (fm.get("precision_AA") or {}).get("pct"),
                    "recall_top20": fm.get("recall_top20"),
                })
        to_csv(csv_dir / "exp7_folds.csv", rows)

    # ------------------------------------------------------- summary json
    def _json_default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return str(o)

    summary_path = RESULTS / "benchmark_summary.json"
    with open(summary_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2, default=_json_default)
    log(f"wrote {summary_path.name}")

    # ------------------------------------------------------- report
    try:
        from hub import report
        md = report.build_report(results)
        (RESULTS / "RESEARCH_SUMMARY_TH.md").write_text(md, encoding="utf-8")
        log("wrote RESEARCH_SUMMARY_TH.md")
    except Exception as exc:
        results["errors"]["report"] = traceback.format_exc()
        log(f"report failed: {exc}")
        with open(summary_path, "w", encoding="utf-8") as fh:
            json.dump(results, fh, ensure_ascii=False, indent=2, default=_json_default)

    log(f"finished in {time.time()-started:.0f}s")
    return 0


def _metrics(recs: list[dict]) -> dict:
    return {
        "n": len(recs),
        "bounce_1r": rate_stats(r["bounce_1r"] for r in recs),
        "bounce_2r": rate_stats(r["bounce_2r"] for r in recs),
        "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in recs),
        "broke": rate_stats(r["broke"] for r in recs),
        "swept": rate_stats(r["sweep"] for r in recs),
        "mfe_r": core.mean_stats(r["mfe_r"] for r in recs),
    }


if __name__ == "__main__":
    raise SystemExit(main())
