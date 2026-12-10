"""2-Round Random Multi-Era Test: Which Swept Level Gives Highest Accuracy After Reclaim & Hold?
Tested on C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (320,000 bars total).

Measures pure structural follow-through: after level is swept and price reclaims & holds above/below it,
does price reach +2.0*ATR in the reclaim direction BEFORE breaking the sweep extreme?
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

CSV_M5 = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def _compute_atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, period: int = 14) -> np.ndarray:
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    return pd.Series(tr).ewm(alpha=1.0 / period, adjust=False).mean().to_numpy()


def eval_chunk(df: pd.DataFrame) -> dict[str, list[int]]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    atr = _compute_atr(h, l, c, 14)
    n = len(df)

    out: dict[str, list[int]] = {
        "1. 12-Bar Swing Sweep + Reclaim": [],
        "2. 24-Bar Swing Sweep + Reclaim": [],
        "3. EQH / EQL Sweep + Reclaim": [],
        "4. Multi-Bar Sweep + Hold 2 Bars": [],
    }
    last_i = -999
    for i in range(30, n - 26):
        if i - last_i < 8:
            continue
        a = max(float(atr[i]), 0.1)

        lo12 = float(np.min(l[i - 12 : i]))
        hi12 = float(np.max(h[i - 12 : i]))
        lo24 = float(np.min(l[i - 24 : i]))
        hi24 = float(np.max(h[i - 24 : i]))

        sw12_b = l[i] < lo12 - 0.1 * a and c[i] >= lo12
        sw12_s = h[i] > hi12 + 0.1 * a and c[i] <= hi12
        sw24_b = l[i] < lo24 - 0.1 * a and c[i] >= lo24
        sw24_s = h[i] > hi24 + 0.1 * a and c[i] <= hi24

        if not (sw12_b or sw12_s):
            continue
        d = 1 if sw12_b else -1
        sw_ext = float(l[i]) if d == 1 else float(h[i])

        # EQH/EQL check: >=2 bars near lo12/hi12
        eq_b = d == 1 and int(np.sum(l[i - 12 : i] <= lo12 + 0.12 * a)) >= 2
        eq_s = d == -1 and int(np.sum(h[i - 12 : i] >= hi12 - 0.12 * a)) >= 2

        # Hold 2 bars above/below reclaimed level
        lvl = lo12 if d == 1 else hi12
        hold2 = (c[i + 1] > lvl and c[i + 2] > lvl) if d == 1 else (c[i + 1] < lvl and c[i + 2] < lvl)

        # Outcome: +2.0*ATR before breaking sw_ext
        hit = 0
        ep = float(c[i])
        for k in range(i + 1, i + 25):
            if d == 1:
                if l[k] < sw_ext: hit = 0; break
                if h[k] >= ep + 2.0 * a: hit = 1; break
            else:
                if h[k] > sw_ext: hit = 0; break
                if l[k] <= ep - 2.0 * a: hit = 1; break

        last_i = i
        out["1. 12-Bar Swing Sweep + Reclaim"].append(hit)
        if sw24_b or sw24_s:
            out["2. 24-Bar Swing Sweep + Reclaim"].append(hit)
        if eq_b or eq_s:
            out["3. EQH / EQL Sweep + Reclaim"].append(hit)
        if hold2:
            out["4. Multi-Bar Sweep + Hold 2 Bars"].append(hit)

    return out


def run_round(df: pd.DataFrame, round_num: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    chunk_size = 40000
    strata = np.linspace(0, len(df) - chunk_size - 1, 5, dtype=int)
    starts = [int(rng.integers(strata[j], max(strata[j] + 1, strata[j + 1] - chunk_size))) for j in range(4)]

    agg: dict[str, list[int]] = {}
    for st in starts:
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        for k, v in eval_chunk(sub).items():
            agg.setdefault(k, []).extend(v)

    print(f"\n=== SWEEP & RECLAIM ROUND {round_num} (seed={seed}, 160,000 M5 bars) ===")
    for k, hits in agg.items():
        if not hits: continue
        print(f"  {k:34s} | n={len(hits):5d} | +2ATR Before Break={sum(hits)/len(hits)*100:5.1f}%")


def main() -> None:
    df = pd.read_csv(CSV_M5)
    df.columns = [c.strip().lower() for c in df.columns]
    print(f"Loaded {len(df):,} M5 bars.")
    run_round(df, 1, seed=42)
    run_round(df, 2, seed=99)


if __name__ == "__main__":
    main()
