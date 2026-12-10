"""2-Round Random Multi-Era Experiment: Chart-Style AMD (A-Box -> Multi-Bar M Sweep -> Reclaim/CHoCH D -> Post-D Entry)
on C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (320,000 bars total).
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


def eval_chunk(df: pd.DataFrame) -> dict[str, list[float]]:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    vol_ma = pd.Series(v).rolling(20, min_periods=1).mean().to_numpy()
    atr = _compute_atr(h, l, c, 14)
    n = len(df)

    out: dict[str, list[float]] = {
        "1. Post-D: Reclaim Inside A-Box": [],
        "2. Post-D: Break Opposite Edge of A": [],
        "3. Post-D: Break Opp + Strong Body": [],
        "4. Post-D: Break Opp + Vol >= 1.3x": [],
    }
    last_sig = -999
    box_len = 14

    for i in range(30, n - 40):
        if i - last_sig < 12:
            continue
        a = max(float(atr[i]), 0.1)
        b_hi = float(np.max(h[i - box_len : i]))
        b_lo = float(np.min(l[i - box_len : i]))
        b_w = b_hi - b_lo
        if b_w < 0.6 * a or b_w > 3.5 * a:
            continue

        # Multi-bar Manipulation M: price breaks outside A-Box for 1..8 bars, then reclaims/breaks D
        # Bullish M (sweep below b_lo)
        m_lo = float(np.min(l[i : min(n - 25, i + 8)]))
        m_hi = float(np.max(h[i : min(n - 25, i + 8)]))

        for d_mode in (1, -1):
            if d_mode == 1 and m_lo >= b_lo - 0.25 * a:
                continue
            if d_mode == -1 and m_hi <= b_hi + 0.25 * a:
                continue

            # Find D bar within i+1..i+14
            reclaim_bar = -1
            opp_bar = -1
            sw_ext = m_lo if d_mode == 1 else m_hi
            for k in range(i + 1, min(n - 24, i + 15)):
                if d_mode == 1:
                    sw_ext = min(sw_ext, float(l[k]))
                    if reclaim_bar == -1 and c[k] > b_lo + 0.25 * b_w:
                        reclaim_bar = k
                    if opp_bar == -1 and c[k] > b_hi:
                        opp_bar = k
                        break
                else:
                    sw_ext = max(sw_ext, float(h[k]))
                    if reclaim_bar == -1 and c[k] < b_hi - 0.25 * b_w:
                        reclaim_bar = k
                    if opp_bar == -1 and c[k] < b_lo:
                        opp_bar = k
                        break

            def _sim(entry_bar: int) -> float:
                ep = float(c[entry_bar])
                sl_px = (sw_ext - 0.2 * a) if d_mode == 1 else (sw_ext + 0.2 * a)
                sl_d = max(abs(ep - sl_px), 0.6 * a)
                tp_d = 1.5 * sl_d
                tp_px = (ep + tp_d) if d_mode == 1 else (ep - tp_d)
                cost = 0.30 / sl_d
                for m in range(entry_bar + 1, min(n, entry_bar + 24)):
                    if d_mode == 1:
                        if l[m] <= sl_px: return -1.0 - cost
                        if h[m] >= tp_px: return 1.5 - cost
                    else:
                        if h[m] >= sl_px: return -1.0 - cost
                        if l[m] <= tp_px: return 1.5 - cost
                return (((c[min(n - 1, entry_bar + 23)] - ep) / sl_d) if d_mode == 1 else ((ep - c[min(n - 1, entry_bar + 23)]) / sl_d)) - cost

            if reclaim_bar != -1:
                out["1. Post-D: Reclaim Inside A-Box"].append(_sim(reclaim_bar))
                last_sig = reclaim_bar
            if opp_bar != -1:
                pnl = _sim(opp_bar)
                out["2. Post-D: Break Opposite Edge of A"].append(pnl)
                if abs(c[opp_bar] - o[opp_bar]) >= 0.5 * a:
                    out["3. Post-D: Break Opp + Strong Body"].append(pnl)
                if v[opp_bar] >= 1.3 * max(vol_ma[opp_bar], 1.0):
                    out["4. Post-D: Break Opp + Vol >= 1.3x"].append(pnl)
                last_sig = opp_bar
            break
    return out


def run_round(df: pd.DataFrame, round_num: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    chunk_size = 40000
    strata = np.linspace(0, len(df) - chunk_size - 1, 5, dtype=int)
    starts = [int(rng.integers(strata[j], max(strata[j] + 1, strata[j + 1] - chunk_size))) for j in range(4)]

    agg: dict[str, list[float]] = {}
    for st in starts:
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        for k, v in eval_chunk(sub).items():
            agg.setdefault(k, []).extend(v)

    print(f"\n=== ROUND {round_num} (seed={seed}, 160,000 M5 bars, TP=1.5R / SL=1.0R, Cost=$0.30) ===")
    for k, pnls in agg.items():
        if not pnls: continue
        w = sum(1 for p in pnls if p > 0)
        ws = sum(p for p in pnls if p > 0); ls = -sum(p for p in pnls if p < 0)
        pf = ws / ls if ls > 1e-9 else 99.0
        print(f"  {k:36s} | n={len(pnls):4d} | WR={w/len(pnls)*100:5.1f}% | Exp={np.mean(pnls):+6.3f}R | PF={pf:4.2f}")


def main() -> None:
    df = pd.read_csv(CSV_M5)
    df.columns = [c.strip().lower() for c in df.columns]
    print(f"Loaded {len(df):,} M5 bars.")
    run_round(df, 1, seed=42)
    run_round(df, 2, seed=99)


if __name__ == "__main__":
    main()
