"""2-Round Random Multi-Era Zone Validation across C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (1.4M+ bars).

Tests Supply/Demand Zone Touch Bounce (2xATR) & Trend (>=4xATR) in 2 independent random rounds
(4 windows x 40,000 bars = 160,000 bars/round = 320,000 bars total):
  - Z0. All Zone Touches (Baseline)
  - Z1. Master Wyckoff (Spring/UTAD + RSI Flip)
  - Z2. MACDL(8,21,5) + SQZMOM Fusion + HoldMid3
  - Z3. Compact Zone (Width <= 1.2*ATR)
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, scan_touches
from research_sqzmom_macdl import compute_macdl, compute_sqzmom
from research_wyckoff_rsi import compute_rsi

CSV_M5 = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def eval_zone_chunk(df: pd.DataFrame) -> dict[str, list[tuple[int, int]]]:
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=16)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)

    rsi = compute_rsi(c, 14)
    ml, _, _ = compute_macdl(c, 8, 21, 5)
    _, _, sqz_val = compute_sqzmom(h, l, c, 20, 2.0, 1.5)

    out: dict[str, list[tuple[int, int]]] = {
        "Z0. All Zone Touches (Base)": [],
        "Z1. Master Wyckoff (Spring+Flip)": [],
        "Z2. MACDL+SQZ Fusion + HoldMid3": [],
        "Z3. Compact Zone (W <= 1.2 ATR)": [],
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

        # Trend >= 4xATR
        t4 = 0
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        for k in range(ti + 1, min(n, ti + 33)):
            fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
            if fav >= 4.0:
                t4 = 1
                break
            if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                break

        # Z1: Spring/UTAD + RSI Flip within 1..3 bars
        spring = (is_dem and l[ti] < np.min(l[ti - 12 : ti]) and c[ti] >= zlo) or (
            (not is_dem) and h[ti] > np.max(h[ti - 12 : ti]) and c[ti] <= zhi
        )
        flip = any(
            (is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])))
            or ((not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])))
            for k in range(ti + 1, min(n, ti + 4))
        )
        wk_ok = spring and flip

        # Z2: MACDL(8,21,5) + SQZMOM turn + HoldMid3
        ml_turn = any(
            (is_dem and ml[k] > ml[k - 1]) or ((not is_dem) and ml[k] < ml[k - 1])
            for k in range(ti, min(n, ti + 4))
        )
        sqz_turn = any(
            (is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1])
            for k in range(ti, min(n, ti + 4))
        )
        hm3 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))
        fus_ok = ml_turn and sqz_turn and hm3

        # Z3: Compact Zone
        comp_ok = (zhi - zlo) <= 1.2 * a

        pair = (b2, t4)
        out["Z0. All Zone Touches (Base)"].append(pair)
        if wk_ok: out["Z1. Master Wyckoff (Spring+Flip)"].append(pair)
        if fus_ok: out["Z2. MACDL+SQZ Fusion + HoldMid3"].append(pair)
        if comp_ok: out["Z3. Compact Zone (W <= 1.2 ATR)"].append(pair)

    return out


def run_round(df: pd.DataFrame, round_num: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    chunk_size = 40000
    strata = np.linspace(0, len(df) - chunk_size - 1, 5, dtype=int)
    starts = [int(rng.integers(strata[j], max(strata[j] + 1, strata[j + 1] - chunk_size))) for j in range(4)]

    agg: dict[str, list[tuple[int, int]]] = {}
    for st in starts:
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        for k, v in eval_zone_chunk(sub).items():
            agg.setdefault(k, []).extend(v)

    print(f"\n=== ZONE ROUND {round_num} (seed={seed}, 160,000 M5 bars) ===")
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
