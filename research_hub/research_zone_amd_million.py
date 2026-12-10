"""2-Round Random Multi-Era Research: Zone + AMD Box on C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (320k bars).

Tests:
  - Z0. All Zone Touches (Base)
  - Z_AMD_M: Zone Touch + Tight A-Box (<=2.0 ATR) + Manipulation Sweep & Reclaim (M)
  - Z_AMD_D: Zone Touch + Tight A-Box + M + Post-D Breakout (D)
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, scan_touches

CSV_M5 = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def eval_chunk(df: pd.DataFrame) -> dict[str, list[tuple[int, int]]]:
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=16)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)

    out: dict[str, list[tuple[int, int]]] = {
        "Z0. All Zone Touches (Base)": [],
        "Z1. Zone + Tight A-Box + M": [],
        "Z2. Zone + Tight A-Box + M -> D": [],
    }

    for r in recs:
        ti = int(r["touch_idx"])
        if ti < 25 or ti >= n - 35:
            continue
        a = max(float(atr[ti]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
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

        # A-Box: 12 bars before touch [ti-12 .. ti-1]
        b_hi = float(np.max(h[ti - 12 : ti]))
        b_lo = float(np.min(l[ti - 12 : ti]))
        b_w = b_hi - b_lo
        tight_a = 0.4 * a <= b_w <= 2.2 * a

        # M: Manipulation sweep at ti (sweeps b_lo/b_hi and reclaims inside)
        m_ok = False
        if tight_a:
            if is_dem and l[ti] < b_lo - 0.05 * a and c[ti] >= b_lo:
                m_ok = True
            elif (not is_dem) and h[ti] > b_hi + 0.05 * a and c[ti] <= b_hi:
                m_ok = True

        # D: Post-D breakout (breaks opposite edge of A-Box within 1..5 bars after M)
        d_ok = False
        d_b2 = 0
        d_t4 = 0
        if m_ok:
            for k in range(ti + 1, min(n - 20, ti + 6)):
                if (is_dem and c[k] > b_hi) or ((not is_dem) and c[k] < b_lo):
                    d_ok = True
                    ep = float(c[k])
                    for m in range(k + 1, min(n, k + 25)):
                        fav = ((h[m] - ep) / a) if is_dem else ((ep - l[m]) / a)
                        if fav >= 2.0: d_b2 = 1
                        if fav >= 4.0: d_t4 = 1; break
                        if (c[m] < zlo - 0.1 * a) if is_dem else (c[m] > zhi + 0.1 * a):
                            break
                    break

        out["Z0. All Zone Touches (Base)"].append((b2, t4))
        if m_ok:
            out["Z1. Zone + Tight A-Box + M"].append((b2, t4))
        if d_ok:
            out["Z2. Zone + Tight A-Box + M -> D"].append((d_b2, d_t4))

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

    print(f"\n=== ZONE + AMD BOX ROUND {round_num} (seed={seed}, 160,000 M5 bars) ===")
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
