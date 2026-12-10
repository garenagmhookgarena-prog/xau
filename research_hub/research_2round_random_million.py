"""2-Round Random Multi-Era Validation across C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv (1.4M+ bars).

Runs 2 independent random sampling rounds (Round 1: seed=42, Round 2: seed=99),
each sampling 4 non-overlapping 40,000-bar windows (160,000 bars/round = 320,000 bars total).
Tests:
  1. Squeeze-Coupled MACD Leader (Standalone Oscillator)
  2. AMD Box A->M->D (Tight Box <=2.0 ATR vs Tight+MultiTouch+Sqz vs Baseline)
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

CSV_M5 = Path(r"C:\ข้อมูลแท่ง\XAUUSD_M5.csv")


def _ema(arr: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(arr, dtype=np.float64)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out


def _compute_atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, period: int = 14) -> np.ndarray:
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    return pd.Series(tr).ewm(alpha=1.0 / period, adjust=False).mean().to_numpy()


def _eval_macdl_chunk(df: pd.DataFrame) -> dict[str, list[float]]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    atr = _compute_atr(h, l, c, 14)

    sema = _ema(c, 8); lema = _ema(c, 21)
    ml = (sema + _ema(c - sema, 8)) - (lema + _ema(c - lema, 21))

    s_c = pd.Series(c)
    dev = 2.0 * s_c.rolling(20, min_periods=1).std(ddof=0).fillna(0.0).to_numpy()
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    rangema = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()
    kc_half = np.maximum(rangema * 1.5, 1e-6)
    sqz_on = dev < kc_half
    sqz_off = dev > kc_half
    bb_kc = dev / kc_half
    w_ml = ml * np.clip(bb_kc, 0.25, 2.5)
    w_sig = pd.Series(w_ml).rolling(5, min_periods=1).mean().to_numpy()
    had_sqz = pd.Series(sqz_on.astype(int)).rolling(6, min_periods=1).max().to_numpy() > 0

    out: dict[str, list[float]] = {
        "MACDL(8,21,5) Cross0": [],
        "Weighted MACDL*(BB/KC) + SQZ Rel": [],
    }
    for key in out:
        last_b, last_s = -999, -999
        for i in range(30, n - 17):
            d = 0
            if key == "MACDL(8,21,5) Cross0":
                if ml[i - 1] <= 0 < ml[i]: d = 1
                elif ml[i - 1] >= 0 > ml[i]: d = -1
            else:
                if sqz_off[i] and had_sqz[i]:
                    if w_ml[i - 1] <= w_sig[i - 1] and w_ml[i] > w_sig[i] and w_ml[i] > 0: d = 1
                    elif w_ml[i - 1] >= w_sig[i - 1] and w_ml[i] < w_sig[i] and w_ml[i] < 0: d = -1
            if d == 0: continue
            if d == 1 and i - last_b < 6: continue
            if d == -1 and i - last_s < 6: continue
            if d == 1: last_b = i
            else: last_s = i
            a = max(float(atr[i]), 0.1)
            ep = float(c[i])
            res_r = None
            for k in range(i + 1, i + 17):
                if d == 1:
                    if l[k] <= ep - a: res_r = -1.0; break
                    if h[k] >= ep + 1.5 * a: res_r = 1.5; break
                else:
                    if h[k] >= ep + a: res_r = -1.0; break
                    if l[k] <= ep - 1.5 * a: res_r = 1.5; break
            if res_r is None:
                res_r = ((c[i + 16] - ep) / a) if d == 1 else ((ep - c[i + 16]) / a)
            out[key].append(res_r - 0.30 / a)
    return out


def _eval_amd_chunk(df: pd.DataFrame, box_len: int = 12) -> dict[str, list[tuple[int, int]]]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    atr = _compute_atr(h, l, c, 14)
    s_c = pd.Series(c)
    dev = 2.0 * s_c.rolling(20, min_periods=1).std(ddof=0).fillna(0.0).to_numpy()
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    rangema = pd.Series(tr).rolling(20, min_periods=1).mean().to_numpy()
    sqz_on = dev < (rangema * 1.5)

    stats: dict[str, list[tuple[int, int]]] = {
        "AMD Base (All Boxes)": [],
        "AMD Tight (<=2.0 ATR)": [],
        "AMD Tight+Multi+Sqz": [],
    }
    for i in range(30, n - 30, 4):
        a = max(float(atr[i]), 0.1)
        b_hi = float(np.max(h[i - box_len : i]))
        b_lo = float(np.min(l[i - box_len : i]))
        b_w = b_hi - b_lo
        if b_w < 0.5 * a or b_w > 4.5 * a:
            continue
        is_tight = b_w <= 2.0 * a
        is_multi = (int(np.sum(h[i - box_len : i] >= b_hi - 0.15 * a)) >= 3) or (int(np.sum(l[i - box_len : i] <= b_lo + 0.15 * a)) >= 3)
        is_sqz = bool(np.sum(sqz_on[i - box_len : i]) >= box_len // 2)

        m_hit, d_hit, m_dir, sw_ext, m_bar = 0, 0, 0, 0.0, -1
        for k in range(i, min(n - 20, i + 4)):
            if l[k] < b_lo - 0.1 * a and c[k] >= b_lo:
                m_hit, m_dir, sw_ext, m_bar = 1, 1, float(l[k]), k; break
            if h[k] > b_hi + 0.1 * a and c[k] <= b_hi:
                m_hit, m_dir, sw_ext, m_bar = 1, -1, float(h[k]), k; break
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
        stats["AMD Base (All Boxes)"].append(res)
        if is_tight: stats["AMD Tight (<=2.0 ATR)"].append(res)
        if is_tight and is_multi and is_sqz: stats["AMD Tight+Multi+Sqz"].append(res)
    return stats


def run_round(df: pd.DataFrame, round_num: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    chunk_size = 40000
    n_total = len(df)
    # Pick 4 random non-overlapping windows across the 1.4M bars
    strata = np.linspace(0, n_total - chunk_size - 1, 5, dtype=int)
    starts = [int(rng.integers(strata[j], max(strata[j] + 1, strata[j + 1] - chunk_size))) for j in range(4)]

    ml_agg: dict[str, list[float]] = {}
    amd_agg: dict[str, list[tuple[int, int]]] = {}
    for st in starts:
        sub = df.iloc[st : st + chunk_size].reset_index(drop=True)
        for k, v in _eval_macdl_chunk(sub).items():
            ml_agg.setdefault(k, []).extend(v)
        for k, v in _eval_amd_chunk(sub).items():
            amd_agg.setdefault(k, []).extend(v)

    print(f"\n=== ROUND {round_num} (seed={seed}, 4 random windows x 40k = 160,000 M5 bars) ===")
    for k, pnls in ml_agg.items():
        w = sum(1 for p in pnls if p > 0)
        ws = sum(p for p in pnls if p > 0); ls = -sum(p for p in pnls if p < 0)
        pf = ws / ls if ls > 1e-9 else 99.0
        print(f"  {k:34s} | n={len(pnls):5d} | WR={w/len(pnls)*100:5.1f}% | Exp={np.mean(pnls):+6.3f}R | PF={pf:4.2f}")
    for k, rows in amd_agg.items():
        m_r = sum(r[0] for r in rows) / len(rows) * 100.0
        d_r = sum(r[1] for r in rows) / len(rows) * 100.0
        print(f"  {k:34s} | n={len(rows):5d} | M={m_r:5.1f}% | A->M->D={d_r:5.1f}%")


def main() -> None:
    print(f"Loading {CSV_M5} ...")
    df = pd.read_csv(CSV_M5)
    df.columns = [c.strip().lower() for c in df.columns]
    print(f"Loaded {len(df):,} M5 bars.")
    run_round(df, 1, seed=42)
    run_round(df, 2, seed=99)


if __name__ == "__main__":
    main()
