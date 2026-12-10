"""Multi-Period Sampled Research on C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv:
Which Accumulation Box (A) Characteristics Most Accurately Get Manipulated (M) -> Distributed (D)?

Samples 5 distinct chronological eras (40,000 M5 bars each = 200,000 bars total).
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

CSV_PATH = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def _compute_atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, period: int = 14) -> np.ndarray:
    pc = np.roll(c, 1)
    pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    return pd.Series(tr).ewm(alpha=1.0 / period, adjust=False).mean().to_numpy()


def analyze_chunk(df: pd.DataFrame, box_len: int = 12) -> dict[str, list[tuple[int, int]]]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    atr = _compute_atr(h, l, c, 14)

    # BB(20, 2.0) vs KC(20, 1.5) Squeeze
    s_c = pd.Series(c)
    dev = 2.0 * s_c.rolling(20, min_periods=1).std(ddof=0).fillna(0.0).to_numpy()
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    rangema = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()
    sqz_on = dev < (rangema * 1.5)

    hrs = pd.to_datetime(df["time"], unit="s", utc=True).dt.hour.to_numpy()

    stats: dict[str, list[tuple[int, int]]] = {
        "A0. Baseline (All Boxes)": [],
        "A1. Tight Box (<= 2.0 ATR)": [],
        "A2. Multi-Touch Edge (>=3x)": [],
        "A3. EQH/EQL Edge (<=0.12 ATR)": [],
        "A4. Squeeze ON in Box A": [],
        "A5. Pre-Session (06-08/12-14)": [],
        "A6. Tight + MultiTouch + Sqz": [],
    }

    for i in range(30, n - 30, 4):  # step=4 to avoid redundant overlapping boxes
        a = max(float(atr[i]), 0.1)
        b_hi = float(np.max(h[i - box_len : i]))
        b_lo = float(np.min(l[i - box_len : i]))
        b_w = b_hi - b_lo
        if b_w < 0.5 * a or b_w > 4.5 * a:
            continue

        # Characteristics of Box A
        is_tight = b_w <= 2.0 * a
        hi_touches = int(np.sum(h[i - box_len : i] >= b_hi - 0.15 * a))
        lo_touches = int(np.sum(l[i - box_len : i] <= b_lo + 0.15 * a))
        is_multi = (hi_touches >= 3) or (lo_touches >= 3)

        # EQH / EQL: at least 2 bars within 0.12*ATR of edge separated by >=2 bars
        hi_idx = np.where(h[i - box_len : i] >= b_hi - 0.12 * a)[0]
        lo_idx = np.where(l[i - box_len : i] <= b_lo + 0.12 * a)[0]
        is_eq = (len(hi_idx) >= 2 and (hi_idx[-1] - hi_idx[0]) >= 2) or (len(lo_idx) >= 2 and (lo_idx[-1] - lo_idx[0]) >= 2)

        is_sqz = bool(np.sum(sqz_on[i - box_len : i]) >= box_len // 2)
        hr = int(hrs[i])
        is_sess = (6 <= hr <= 8) or (12 <= hr <= 14)

        # Did Box A get Manipulated (M) within next 1..4 bars?
        m_hit = 0
        d_hit = 0
        m_dir = 0
        sw_ext = 0.0
        m_bar = -1
        for k in range(i, min(n - 20, i + 4)):
            if l[k] < b_lo - 0.1 * a and c[k] >= b_lo:
                m_hit = 1; m_dir = 1; sw_ext = float(l[k]); m_bar = k; break
            if h[k] > b_hi + 0.1 * a and c[k] <= b_hi:
                m_hit = 1; m_dir = -1; sw_ext = float(h[k]); m_bar = k; break

        if m_hit == 1:
            tgt = (b_hi + 0.5 * b_w) if m_dir == 1 else (b_lo - 0.5 * b_w)
            for k in range(m_bar + 1, min(n, m_bar + 20)):
                if m_dir == 1:
                    if l[k] < sw_ext: break
                    if h[k] >= tgt: d_hit = 1; break
                else:
                    if h[k] > sw_ext: break
                    if l[k] <= tgt: d_hit = 1; break

        res = (m_hit, d_hit)
        stats["A0. Baseline (All Boxes)"].append(res)
        if is_tight: stats["A1. Tight Box (<= 2.0 ATR)"].append(res)
        if is_multi: stats["A2. Multi-Touch Edge (>=3x)"].append(res)
        if is_eq: stats["A3. EQH/EQL Edge (<=0.12 ATR)"].append(res)
        if is_sqz: stats["A4. Squeeze ON in Box A"].append(res)
        if is_sess: stats["A5. Pre-Session (06-08/12-14)"].append(res)
        if is_tight and is_multi and is_sqz: stats["A6. Tight + MultiTouch + Sqz"].append(res)

    return stats


def main() -> None:
    print(f"Loading {CSV_PATH} ...")
    df = pd.read_csv(CSV_PATH)
    df.columns = [col.strip().lower() for col in df.columns]
    for tc in ("time", "timestamp", "datetime", "date"):
        if tc in df.columns:
            df["time"] = df[tc]
            break
    if df["time"].dtype == object or str(df["time"].dtype).startswith("str"):
        df["time"] = pd.to_datetime(df["time"], utc=True).astype("int64") // 10**9

    total = len(df)
    print(f"Total M5 bars: {total:,}")

    chunk_size = 40000
    starts = np.linspace(0, max(0, total - chunk_size - 1), 5, dtype=int)
    agg: dict[str, list[tuple[int, int]]] = {}

    for idx, st in enumerate(starts, 1):
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        res = analyze_chunk(sub)
        for k, v in res.items():
            agg.setdefault(k, []).extend(v)
        print(f"  Sampled Era {idx}/5: bars {st:,}..{st+chunk_size:,}")

    print("\n=== M5 MULTI-ERA (200,000 BARS): WHICH A-BOX GETS MANIPULATED (M) -> DISTRIBUTED (D)? ===")
    print(f"{'A-Box Characteristic':32s} | {'Boxes':>7s} | {'M Rate%':>8s} | {'Full A->M->D%':>13s}")
    print("-" * 70)
    for k, rows in agg.items():
        nb = len(rows)
        if nb == 0:
            continue
        m_rate = sum(r[0] for r in rows) / nb * 100.0
        amd_rate = sum(r[1] for r in rows) / nb * 100.0
        print(f"{k:32s} | {nb:7d} | {m_rate:7.1f}% | {amd_rate:12.1f}%")


if __name__ == "__main__":
    main()
