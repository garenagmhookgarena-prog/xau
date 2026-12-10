"""Verify ICT-Master + Existing Adaptive Pipeline on raw historical CSVs in C:\ข้อมูลแท่ง."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analyzer import analyze_snapshot
from data_loader import DataQualityReport
from engines.ict_master_overlays import compute_ict_master_suite
from engines.order_flow import compute_atr
from engines.zone_features import collect_zone_touch_records


def load_csv_tail(path: str, n_rows: int) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = df.tail(n_rows).reset_index(drop=True)
    ts = pd.to_datetime(df["Date"], format="%Y.%m.%d %H:%M", utc=True).astype("int64") // 10**9
    return pd.DataFrame({
        "time": ts.astype(np.int64),
        "open": df["Open"].astype(np.float64),
        "high": df["High"].astype(np.float64),
        "low": df["Low"].astype(np.float64),
        "close": df["Close"].astype(np.float64),
        "tick_volume": df["Volume"].astype(np.float64),
        "real_volume": np.zeros(len(df), dtype=np.float64),
        "spread": np.zeros(len(df), dtype=np.float64),
    })


def eval_ict_confluence_on_csv(df: pd.DataFrame, tf: str) -> None:
    atr = compute_atr(df, 14)
    recs = collect_zone_touch_records(df, atr, horizon=24)
    if not recs:
        print(f"{tf}: no records")
        return
    # Split 60% IS / 40% OOS chronologically
    split = int(len(recs) * 0.6)
    oos = recs[split:]

    # Run ICT suite on rolling chunks (strictly causal: evaluate ICT OB/OTE/Wyckoff at touch_idx)
    cache_ict = {}
    base_wins = [r for r in oos if r["mfe_r"] >= 2.0 and not r["broke"]]
    base_rate = 100.0 * len(base_wins) / max(1, len(oos))

    # Measure ICT OB / OTE / Wyckoff hit rate on OOS touches
    ob_hits, ote_hits, wy_hits = [], [], []
    for r in oos:
        ti = int(r["touch_idx"])
        bucket = (ti // 150) * 150
        if bucket not in cache_ict and ti >= 120:
            cache_ict[bucket] = compute_ict_master_suite(df.iloc[max(0, bucket - 400):bucket + 1].reset_index(drop=True))
        ict = cache_ict.get(bucket)
        if not ict:
            continue
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = r["low"], r["high"]
        win2r = 1 if (r["mfe_r"] >= 2.0 and not r["broke"]) else 0
        if any(ob["bull"] == is_dem and ob["bot"] <= zhi and ob["top"] >= zlo for ob in ict.get("obs", [])):
            ob_hits.append(win2r)
        dr = ict.get("dealing_range", {})
        if dr.get("valid") and ((is_dem and dr.get("leg_up")) or ((not is_dem) and (not dr.get("leg_up")))):
            if dr["ote_bot"] <= zhi and dr["ote_top"] >= zlo:
                ote_hits.append(win2r)
        wy_st = int(ict.get("wyckoff", {}).get("state", 0) or 0)
        if (is_dem and wy_st in (1, 2)) or ((not is_dem) and wy_st in (-1, -2)):
            wy_hits.append(win2r)

    print(
        f"{tf} OOS (N={len(oos)}): Base_2R={base_rate:.1f}% | "
        f"ICT_OB_2R={100*np.mean(ob_hits) if ob_hits else 0:.1f}% (N={len(ob_hits)}) | "
        f"OTE_2R={100*np.mean(ote_hits) if ote_hits else 0:.1f}% (N={len(ote_hits)}) | "
        f"Wyckoff_2R={100*np.mean(wy_hits) if wy_hits else 0:.1f}% (N={len(wy_hits)})"
    )


def main() -> None:
    print("Loading C:\\ข้อมูลแท่ง ...")
    m5 = load_csv_tail(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv", 20000)
    m15 = load_csv_tail(r"C:\ข้อมูลแท่ง\XAUUSD_M15.csv", 15000)
    h1 = load_csv_tail(r"C:\ข้อมูลแท่ง\XAUUSD_H1.csv", 1500)
    h4 = load_csv_tail(r"C:\ข้อมูลแท่ง\XAUUSD_H4.csv", 1000)

    print(f"Loaded M5={len(m5)}, M15={len(m15)}, H1={len(h1)}, H4={len(h4)}")
    eval_ict_confluence_on_csv(m5, "M5")
    eval_ict_confluence_on_csv(m15, "M15")

    # Test full analyze_snapshot pipeline on CSV data
    data = {
        "M5": m5.tail(3000).reset_index(drop=True),
        "M15": m15.tail(2000).reset_index(drop=True),
        "H1": h1,
        "H4": h4,
    }
    reports = {
        tf: DataQualityReport(tf, len(df), len(df), len(df), 0, 0, False, False, "MEDIUM", [])
        for tf, df in data.items()
    }
    res = analyze_snapshot(data, reports, dxy_data=None)
    print(f"\nSnapshot zones={len(res['zones'])}, structure={res['market_structure']}")
    for z in res["zones"][:6]:
        ict_tags = [e for e in z["evidence"] if e.startswith(("ICT_", "OTE_", "WYCKOFF"))]
        print(f"  {z['id']} {z['type']} [{z['timeframe']}] score={z['score']} ({z['grade']}) ict_tags={ict_tags}")


if __name__ == "__main__":
    main()
