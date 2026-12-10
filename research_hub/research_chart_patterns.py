"""Causal Out-of-Sample Accuracy Backtest for Auto Chart Patterns on XAUUSD M5 & M15.

Strictly Non-Repainting:
  - Swing pivots (left=sw, right=sw) are only confirmed at bar i = p + sw.
  - Pattern entry triggers ONLY when a closed candle breaks the pattern boundary/neckline.
  - Evaluates OOS (last 40% of bars) with SL = 1.0*ATR, TP = 1.5*ATR & 2.0*ATR, cost = $0.30/trade.
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))

from hub.core import compute_atr, load_csv


def _eval_trades(
    name: str,
    events: list[tuple[int, int]],  # (bar_idx, dir +1/-1)
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    atr: np.ndarray,
    oos_start: int,
    tp_r: float = 1.5,
    horizon: int = 24,
    cooldown: int = 10,
) -> dict:
    n = len(c)
    last_b = -999
    last_s = -999
    pnls: list[float] = []
    wins = 0
    folds = 5
    fold_len = max((n - oos_start) // folds, 1)
    fold_pnls: list[list[float]] = [[] for _ in range(folds)]

    for i, d in events:
        if i < oos_start or i >= n - horizon - 1:
            continue
        if d == 1 and (i - last_b < cooldown):
            continue
        if d == -1 and (i - last_s < cooldown):
            continue
        if d == 1:
            last_b = i
        else:
            last_s = i

        a = max(float(atr[i]), 0.1)
        ep = float(c[i])
        sl_px = ep - 1.0 * a if d == 1 else ep + 1.0 * a
        tp_px = ep + tp_r * a if d == 1 else ep - tp_r * a
        cost = 0.30 / a
        res_r = None
        for k in range(i + 1, i + horizon + 1):
            if d == 1:
                if l[k] <= sl_px:
                    res_r = -1.0
                    break
                if h[k] >= tp_px:
                    res_r = tp_r
                    break
            else:
                if h[k] >= sl_px:
                    res_r = -1.0
                    break
                if l[k] <= tp_px:
                    res_r = tp_r
                    break
        if res_r is None:
            res_r = ((c[i + horizon] - ep) / a) if d == 1 else ((ep - c[i + horizon]) / a)
        net = res_r - cost
        pnls.append(net)
        if net > 0:
            wins += 1
        f_idx = min(folds - 1, (i - oos_start) // fold_len)
        fold_pnls[f_idx].append(net)

    if not pnls:
        return {"name": name, "n": 0, "wr": 0.0, "exp": 0.0, "pf": 0.0, "wf": 0}
    w_sum = sum(p for p in pnls if p > 0)
    l_sum = -sum(p for p in pnls if p < 0)
    pf = w_sum / l_sum if l_sum > 1e-9 else 99.0
    wf = sum(1 for fp in fold_pnls if fp and np.mean(fp) > 0)
    return {"name": name, "n": len(pnls), "wr": wins / len(pnls) * 100.0, "exp": float(np.mean(pnls)), "pf": pf, "wf": wf}


def detect_patterns_causal(df, atr: np.ndarray, sw: int = 4) -> dict[str, list[tuple[int, int]]]:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(df)

    piv_h: list[tuple[int, float]] = []
    piv_l: list[tuple[int, float]] = []

    res: dict[str, list[tuple[int, int]]] = {
        "Double Top / Bottom": [],
        "Head & Shoulders": [],
        "Triangles (Asc/Desc/Sym)": [],
        "Wedges (Rising/Falling)": [],
        "Bull / Bear Flag": [],
        "Elliott Wave (W3/W5)": [],
    }
    used_tag: set[tuple[str, int]] = set()

    def _add(pat: str, idx: int, d: int, key_id: int) -> None:
        if (pat, key_id) not in used_tag:
            used_tag.add((pat, key_id))
            res[pat].append((idx, d))

    for i in range(sw * 2 + 2, n):
        p = i - sw
        if h[p] == np.max(h[p - sw : p + sw + 1]) and h[p] > np.max(h[p - sw : p]):
            piv_h.append((p, float(h[p])))
        if l[p] == np.min(l[p - sw : p + sw + 1]) and l[p] < np.min(l[p - sw : p]):
            piv_l.append((p, float(l[p])))

        a = max(float(atr[i]), 0.1)

        # 1. Double Top / Bottom
        if len(piv_h) >= 2 and len(piv_l) >= 1:
            p1, v1 = piv_h[-2]
            p2, v2 = piv_h[-1]
            if 6 <= (p2 - p1) <= 45 and abs(v1 - v2) <= 0.4 * a and (i - p2) <= 15:
                mids = [lv for li, lv in piv_l if p1 < li < p2]
                neck = min(mids) if mids else float(np.min(l[p1 : p2 + 1]))
                if (min(v1, v2) - neck) >= 0.8 * a and c[i - 1] >= neck > c[i]:
                    _add("Double Top / Bottom", i, -1, p2)

        if len(piv_l) >= 2 and len(piv_h) >= 1:
            p1, v1 = piv_l[-2]
            p2, v2 = piv_l[-1]
            if 6 <= (p2 - p1) <= 45 and abs(v1 - v2) <= 0.4 * a and (i - p2) <= 15:
                mids = [hv for hi, hv in piv_h if p1 < hi < p2]
                neck = max(mids) if mids else float(np.max(h[p1 : p2 + 1]))
                if (neck - max(v1, v2)) >= 0.8 * a and c[i - 1] <= neck < c[i]:
                    _add("Double Top / Bottom", i, 1, p2)

        # 2. Head & Shoulders / Inverse H&S
        if len(piv_h) >= 3:
            (i1, ls), (i2, hd), (i3, rs) = piv_h[-3], piv_h[-2], piv_h[-1]
            if 8 <= (i3 - i1) <= 75 and hd > ls + 0.4 * a and hd > rs + 0.4 * a and abs(ls - rs) <= 0.7 * a and (i - i3) <= 15:
                neck = float(np.min(l[i1 : i3 + 1]))
                if c[i - 1] >= neck > c[i]:
                    _add("Head & Shoulders", i, -1, i3)

        if len(piv_l) >= 3:
            (i1, ls), (i2, hd), (i3, rs) = piv_l[-3], piv_l[-2], piv_l[-1]
            if 8 <= (i3 - i1) <= 75 and hd < ls - 0.4 * a and hd < rs - 0.4 * a and abs(ls - rs) <= 0.7 * a and (i - i3) <= 15:
                neck = float(np.max(h[i1 : i3 + 1]))
                if c[i - 1] <= neck < c[i]:
                    _add("Head & Shoulders", i, 1, i3)

        # 3 & 4. Triangles & Wedges (last 2 highs + 2 lows)
        if len(piv_h) >= 2 and len(piv_l) >= 2:
            (hi1, hv1), (hi2, hv2) = piv_h[-2], piv_h[-1]
            (li1, lv1), (li2, lv2) = piv_l[-2], piv_l[-1]
            span = max(hi2, li2) - min(hi1, li1)
            if 10 <= span <= 65 and (i - max(hi2, li2)) <= 12 and hi2 > hi1 and li2 > li1:
                up_sl = (hv2 - hv1) / (hi2 - hi1)
                dn_sl = (lv2 - lv1) / (li2 - li1)
                up_line = hv2 + up_sl * (i - hi2)
                dn_line = lv2 + dn_sl * (i - li2)
                if up_line > dn_line + 0.3 * a:
                    # Triangle: converging (upper flat/down, lower flat/up)
                    is_tri = (up_sl <= 0.05 * a and dn_sl >= -0.05 * a) and ((up_sl < -0.01 * a) or (dn_sl > 0.01 * a))
                    if is_tri:
                        if c[i - 1] <= up_line and c[i] > up_line:
                            _add("Triangles (Asc/Desc/Sym)", i, 1, max(hi2, li2))
                        elif c[i - 1] >= dn_line and c[i] < dn_line:
                            _add("Triangles (Asc/Desc/Sym)", i, -1, max(hi2, li2))

                    # Wedge: both slopes same direction & converging
                    rising_w = up_sl > 0.01 * a and dn_sl > up_sl * 1.15
                    falling_w = dn_sl < -0.01 * a and up_sl < dn_sl * 1.15
                    if rising_w and c[i - 1] >= dn_line and c[i] < dn_line:
                        _add("Wedges (Rising/Falling)", i, -1, max(hi2, li2))
                    elif falling_w and c[i - 1] <= up_line and c[i] > up_line:
                        _add("Wedges (Rising/Falling)", i, 1, max(hi2, li2))

        # 5. Bull / Bear Flag (Pole >= 2.5*ATR in 3..8 bars + 5..15 bar tight pullback <= 50% retrace)
        if i >= 22:
            for flen in (6, 9, 12):
                p_end = i - flen
                p_start = p_end - 5
                pole_up = c[p_end] - c[p_start]
                pole_dn = c[p_start] - c[p_end]
                if pole_up >= 2.5 * a:
                    f_hi = float(np.max(h[p_end + 1 : i]))
                    f_lo = float(np.min(l[p_end + 1 : i]))
                    if f_lo >= c[p_end] - 0.5 * pole_up and (f_hi - f_lo) <= 2.2 * a and c[i] > f_hi and c[i - 1] <= f_hi:
                        _add("Bull / Bear Flag", i, 1, p_end)
                        break
                elif pole_dn >= 2.5 * a:
                    f_hi = float(np.max(h[p_end + 1 : i]))
                    f_lo = float(np.min(l[p_end + 1 : i]))
                    if f_hi <= c[p_end] + 0.5 * pole_dn and (f_hi - f_lo) <= 2.2 * a and c[i] < f_lo and c[i - 1] >= f_lo:
                        _add("Bull / Bear Flag", i, -1, p_end)
                        break

        # 6. Elliott Wave W3 / W5 Breakout (0 -> 1 -> 2 retrace 38.2%-78.6%, break W1)
        if len(piv_l) >= 2 and len(piv_h) >= 1:
            (i0, w0), (i2, w2) = piv_l[-2], piv_l[-1]
            mids = [(hi, hv) for hi, hv in piv_h if i0 < hi < i2]
            if mids:
                i1, w1 = max(mids, key=lambda x: x[1])
                w1_len = w1 - w0
                ret = (w1 - w2) / max(w1_len, 1e-6)
                if w1_len >= 1.2 * a and 0.35 <= ret <= 0.80 and w2 > w0 and (i - i2) <= 15:
                    if c[i - 1] <= w1 < c[i]:
                        _add("Elliott Wave (W3/W5)", i, 1, i2)

        if len(piv_h) >= 2 and len(piv_l) >= 1:
            (i0, w0), (i2, w2) = piv_h[-2], piv_h[-1]
            mids = [(li, lv) for li, lv in piv_l if i0 < li < i2]
            if mids:
                i1, w1 = min(mids, key=lambda x: x[1])
                w1_len = w0 - w1
                ret = (w2 - w1) / max(w1_len, 1e-6)
                if w1_len >= 1.2 * a and 0.35 <= ret <= 0.80 and w2 < w0 and (i - i2) <= 15:
                    if c[i - 1] >= w1 > c[i]:
                        _add("Elliott Wave (W3/W5)", i, -1, i2)

    return res


def run_tf(tf: str, bars: int) -> None:
    df = load_csv(tf, bars)
    atr = compute_atr(df, 14)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    oos_start = int(len(df) * 0.6)

    pats = detect_patterns_causal(df, atr, sw=4)
    print(f"\n=== {tf} OOS AUTO CHART PATTERNS (Causal Close Breakout, SL=1.0 ATR, Cost=$0.30) ===")
    print(f"{'Pattern':28s} | {'n':>4s} | {'1.5ATR WR%':>10s} | {'Exp(1.5)':>8s} | {'PF':>5s} | {'2.0ATR WR%':>10s} | {'WF'}")
    print("-" * 88)
    for name, evs in pats.items():
        r15 = _eval_trades(name, evs, h, l, c, atr, oos_start, tp_r=1.5, horizon=24)
        r20 = _eval_trades(name, evs, h, l, c, atr, oos_start, tp_r=2.0, horizon=32)
        print(
            f"{name:28s} | {r15['n']:4d} | {r15['wr']:9.1f}% | {r15['exp']:+8.3f} | {r15['pf']:5.2f} | "
            f"{r20['wr']:9.1f}% | {r15['wf']}/5"
        )


if __name__ == "__main__":
    run_tf("M5", 50000)
    run_tf("M15", 15000)
