"""Fresh Zone Research across C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (1.4M+ bars, 2 Random Rounds = 320k bars).

Tests pure Zone Characteristics (Freshness, Departure Strength, Approach, HoldMid3, Master Wyckoff)
on 2xATR Bounce Rate & >=4xATR Trend Rate.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, scan_touches
from research_wyckoff_rsi import compute_rsi

CSV_M5 = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def eval_chunk(df: pd.DataFrame) -> dict[str, list[tuple[int, int]]]:
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=16)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    rsi = compute_rsi(c, 14)

    out: dict[str, list[tuple[int, int]]] = {
        "Z0. Baseline (All Touches)": [],
        "Z1. Fresh Zone (Touch #1)": [],
        "Z2. Retested Zone (Touch #2+)": [],
        "Z3. Strong Departure (>=2.5 ATR)": [],
        "Z4. V-Shape Fast Approach": [],
        "Z5. Compression Approach": [],
        "Z6. HoldMid3 (3-bar Hold)": [],
        "Z7. Master Wyckoff (Spring+Flip)": [],
        "Z8. Fresh + StrongDep + HoldMid3": [],
    }

    for r in recs:
        ti = int(r["touch_idx"])
        if ti < 30 or ti >= n - 35:
            continue
        a = max(float(atr[ti]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        b2 = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0

        t4 = 0
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        for k in range(ti + 1, min(n, ti + 33)):
            fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
            if fav >= 4.0:
                t4 = 1
                break
            if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                break

        touch_num = int(r.get("touch_num", 1))
        dep_atr = float(r.get("departure_atr", 0.0))
        app = str(r.get("approach", ""))
        hm3 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))

        spring = (is_dem and l[ti] < np.min(l[ti - 12 : ti]) and c[ti] >= zlo) or (
            (not is_dem) and h[ti] > np.max(h[ti - 12 : ti]) and c[ti] <= zhi
        )
        flip = any(
            (is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])))
            or ((not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])))
            for k in range(ti + 1, min(n, ti + 4))
        )
        wk_ok = spring and flip

        pair = (b2, t4)
        out["Z0. Baseline (All Touches)"].append(pair)
        if touch_num == 1: out["Z1. Fresh Zone (Touch #1)"].append(pair)
        else: out["Z2. Retested Zone (Touch #2+)"].append(pair)
        if dep_atr >= 2.5: out["Z3. Strong Departure (>=2.5 ATR)"].append(pair)
        if app == "V_SHAPE": out["Z4. V-Shape Fast Approach"].append(pair)
        elif app == "COMPRESSION": out["Z5. Compression Approach"].append(pair)
        if hm3: out["Z6. HoldMid3 (3-bar Hold)"].append(pair)
        if wk_ok: out["Z7. Master Wyckoff (Spring+Flip)"].append(pair)
        if touch_num == 1 and dep_atr >= 2.5 and hm3: out["Z8. Fresh + StrongDep + HoldMid3"].append(pair)

    return out


def run_round(df: pd.DataFrame, round_num: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    chunk_size = 40000
    strata = np.linspace(0, len(df) - chunk_size - 1, 5, dtype=int)
    starts = [int(rng.integers(strata[j], max(strata[j] + 1, strata[j + 1] - chunk_size))) for j in range(4)]

    agg: dict[str, list[tuple[int, int]]] = {}
    for st in starts:
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        for k, v in eval_chunk(sub).items():
            agg.setdefault(k, []).extend(v)

    print(f"\n=== ZONE ANATOMY ROUND {round_num} (seed={seed}, 160,000 M5 bars) ===")
    for k, rows in agg.items():
        if not rows: continue
        b2 = sum(r[0] for r in rows) / len(rows) * 100.0
        t4 = sum(r[1] for r in rows) / len(rows) * 100.0
        print(f"  {k:34s} | n={len(rows):5d} | 2ATR={b2:5.1f}% | >=4ATR={t4:5.1f}%")


def main() -> None:
    df = pd.read_csv(CSV_M5)
    df.columns = [c.strip().lower() for c in df.columns]
    for tc in ("time", "timestamp", "datetime", "date"):
        if tc in df.columns:
            df["time"] = df[tc]
            break
    if df["time"].dtype == object or str(df["time"].dtype).startswith("str"):
        df["time"] = pd.to_datetime(df["time"], utc=True).astype("int64") // 10**9
    dt_utc = pd.to_datetime(df["time"], unit="s", utc=True)
    df["utc_hr"] = dt_utc.dt.hour.astype(np.int32)
    df["ny_min"] = (dt_utc.dt.hour * 60 + dt_utc.dt.minute).astype(np.int32)
    df["session_ny"] = "ALL"
    df["session_utc"] = "ALL"
    print(f"Loaded {len(df):,} M5 bars.")
    run_round(df, 1, seed=42)
    run_round(df, 2, seed=99)


if __name__ == "__main__":
    main()
