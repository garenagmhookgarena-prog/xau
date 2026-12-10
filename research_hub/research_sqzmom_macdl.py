"""Research: Tuning & Testing LazyBear SQZMOM_LB + MACD Leader Variations on XAUUSD M5/M15 OOS."""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv, scan_touches, time_split


def _ema(arr: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(arr, dtype=np.float64)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out


def compute_macdl(c: np.ndarray, short: int = 12, long: int = 26, sig: int = 9) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    sema = _ema(c, short)
    lema = _ema(c, long)
    i1 = sema + _ema(c - sema, short)
    i2 = lema + _ema(c - lema, long)
    macdl = i1 - i2
    macd = sema - lema
    signal = pd.Series(macd).rolling(sig, min_periods=1).mean().to_numpy()
    return macdl, macd, signal


def _linreg_0(src: np.ndarray, length: int = 20) -> np.ndarray:
    """Exact PineScript linreg(src, length, 0) causal rolling OLS endpoint."""
    n = len(src)
    out = np.zeros(n, dtype=np.float64)
    x = np.arange(length, dtype=np.float64)
    xm = x.mean()
    denom = float(np.sum((x - xm) ** 2))
    for i in range(length - 1, n):
        y = src[i - length + 1 : i + 1]
        ym = float(np.mean(y))
        slope = float(np.sum((x - xm) * (y - ym))) / denom
        intercept = ym - slope * xm
        out[i] = intercept + slope * (length - 1)
    return out


def compute_sqzmom(
    h: np.ndarray, l: np.ndarray, c: np.ndarray, length: int = 20, bb_mult: float = 2.0, kc_mult: float = 1.5
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    s_c = pd.Series(c)
    basis = s_c.rolling(length, min_periods=1).mean().to_numpy()
    dev = bb_mult * s_c.rolling(length, min_periods=1).std(ddof=0).fillna(0.0).to_numpy()
    upper_bb = basis + dev
    lower_bb = basis - dev

    rangema = pd.Series(tr).rolling(length, min_periods=1).mean().to_numpy()
    upper_kc = basis + rangema * kc_mult
    lower_kc = basis - rangema * kc_mult

    sqz_on = (lower_bb > lower_kc) & (upper_bb < upper_kc)
    sqz_off = (lower_bb < lower_kc) & (upper_bb > upper_kc)

    hh = pd.Series(h).rolling(length, min_periods=1).max().to_numpy()
    ll = pd.Series(l).rolling(length, min_periods=1).min().to_numpy()
    mid_hl = 0.5 * (hh + ll)
    mid_avg = 0.5 * (mid_hl + basis)
    val = _linreg_0(c - mid_avg, length)
    return sqz_on, sqz_off, val


def eval_wf(recs: list[dict], key: str, target: str = "b2", folds: int = 5) -> int:
    n = len(recs)
    chunk = n // (folds + 1)
    pos = 0
    for f in range(1, folds + 1):
        sl = recs[f * chunk : (f + 1) * chunk]
        if not sl:
            continue
        base = sum(r[target] for r in sl) / len(sl)
        sub = [r for r in sl if r[key] == 1]
        if sub and (sum(r[target] for r in sub) / len(sub)) > base:
            pos += 1
    return pos


def analyze(tf_name: str, bars: int, horizon: int) -> None:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)
    ext_h = horizon * 2

    macdl, macd, macd_sig = compute_macdl(c, 12, 26, 9)
    sqz_on_20, sqz_off_20, sqz_val = compute_sqzmom(h, l, c, 20, 2.0, 1.5)
    sqz_on_15, sqz_off_15, _ = compute_sqzmom(h, l, c, 20, 1.5, 1.5)

    for r in recs:
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        ref = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        broke_init = bool(r.get("broke_close", False))

        r["b2"] = 1 if int(r.get("bounce_2_atr", 0)) == 1 else 0
        best_atr = 0.0
        if not broke_init:
            for k in range(ti + 1, min(n, ti + ext_h + 1)):
                fav = ((h[k] - ref) / a) if is_dem else ((ref - l[k]) / a)
                best_atr = max(best_atr, fav)
                if (c[k] < zlo - 0.1 * a) if is_dem else (c[k] > zhi + 0.1 * a):
                    break
        r["t4"] = 1 if best_atr >= 4.0 else 0

        # 1. SQZ ON at touch (2.0 vs 1.5 BB mult)
        r["sqz_on_bb20"] = 1 if (ti >= 20 and bool(sqz_on_20[ti])) else 0
        r["sqz_on_bb15"] = 1 if (ti >= 20 and bool(sqz_on_15[ti])) else 0

        # 2. SQZ Release (sqz_on within ti-5..ti-1, then sqz_off in ti..ti+2 with sqz_val aligned)
        rel_dir = 0
        if not broke_init and ti >= 25:
            had_sqz = bool(np.any(sqz_on_20[ti - 5 : ti + 1]))
            for k in range(ti, min(n, ti + 3)):
                if had_sqz and sqz_off_20[k]:
                    if (is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1]):
                        rel_dir = 1
                        break
        r["sqz_release_dir"] = rel_dir

        # 3. SQZMOM Momentum Turn within 0..2 bars (val rising/falling in bounce direction)
        sqz_turn = 0
        if not broke_init and ti >= 21:
            for k in range(ti, min(n, ti + 3)):
                if (is_dem and sqz_val[k] > sqz_val[k - 1]) or ((not is_dem) and sqz_val[k] < sqz_val[k - 1]):
                    sqz_turn = 1
                    break
        r["sqzmom_turn"] = sqz_turn

        # 4. MACD Leader Turn within 0..2 bars (macdl rising/falling in bounce direction)
        ml_turn = 0
        ml_cross_zero = 0
        if not broke_init and ti >= 26:
            for k in range(ti, min(n, ti + 3)):
                if (is_dem and macdl[k] > macdl[k - 1]) or ((not is_dem) and macdl[k] < macdl[k - 1]):
                    ml_turn = 1
                if (is_dem and macdl[k - 1] <= 0 < macdl[k]) or ((not is_dem) and macdl[k - 1] >= 0 > macdl[k]):
                    ml_cross_zero = 1
        r["macdl_turn"] = ml_turn
        r["macdl_cross0"] = ml_cross_zero

        # 5. Tuned Fusion: SQZMOM Turn + MACDL Turn (within 0..2 bars)
        r["fusion_sqz_macdl"] = 1 if (sqz_turn == 1 and ml_turn == 1) else 0

        # 6. Tuned Fusion + Squeeze Release (had sqzOn in last 5 bars)
        had_sqz_recent = ti >= 25 and bool(np.any(sqz_on_20[ti - 5 : ti + 2]))
        r["fusion_with_sqz"] = 1 if (r["fusion_sqz_macdl"] == 1 and had_sqz_recent) else 0

        # 7. Tuned Fusion + Holds Mid 3 bars
        hm3 = (not broke_init and ti + 3 < n and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4)))
        r["fusion_hold3"] = 1 if (r["fusion_sqz_macdl"] == 1 and hm3) else 0

    _, oos = time_split(recs, 0.4)
    base_b2 = sum(r["b2"] for r in oos) / len(oos) * 100.0
    base_t4 = sum(r["t4"] for r in oos) / len(oos) * 100.0
    print(f"\n=== {tf_name} OOS (n={len(oos)}) | Base: 2ATR={base_b2:.1f}% | >=4ATR={base_t4:.1f}% ===")
    print(f"{'Variation':<26} | {'n':>4} | {'2ATR%':>6} | {'Lift':>6} | {'>=4ATR%':>7} | {'Lift':>6} | {'WF(b2)':>6}")
    print("-" * 78)
    for lbl, key in [
        ("1a. SQZ ON (BB 2.0)", "sqz_on_bb20"),
        ("1b. SQZ ON (BB 1.5)", "sqz_on_bb15"),
        ("2.  SQZ Release + Dir", "sqz_release_dir"),
        ("3.  SQZMOM Turn (0-2b)", "sqzmom_turn"),
        ("4a. MACDL Turn (0-2b)", "macdl_turn"),
        ("4b. MACDL Cross 0 (0-2b)", "macdl_cross0"),
        ("5.  SQZMOM + MACDL Fusion", "fusion_sqz_macdl"),
        ("6.  Fusion + SQZ On", "fusion_with_sqz"),
        ("7.  Fusion + HoldMid3", "fusion_hold3"),
    ]:
        sub = [r for r in oos if r[key] == 1]
        if sub:
            b2 = sum(r["b2"] for r in sub) / len(sub) * 100.0
            t4 = sum(r["t4"] for r in sub) / len(sub) * 100.0
            wf = eval_wf(recs, key, "b2", 5)
            print(f"{lbl:<26} | {len(sub):>4} | {b2:>5.1f}% | {b2-base_b2:>+5.1f} | {t4:>6.1f}% | {t4-base_t4:>+5.1f} | {wf}/5")


def main() -> None:
    analyze("M5", 50000, 48)
    analyze("M15", 15000, 32)


if __name__ == "__main__":
    main()
