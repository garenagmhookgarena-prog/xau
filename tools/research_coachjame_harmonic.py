"""Strictly causal sensitivity test: Harmonic (Gartley 78.6% / Bat 88.6%)
combined with CoachjameSB components (MACD Divergence, Fibo Circle, Fibo Fan, Limit vs Confirmation)
on XAUUSDm & USTECm (M5 & M15, Real Historical Spreads, 65% IS / 35% OOS, RR 1:2.0).
"""
from __future__ import annotations

import MetaTrader5 as mt5
import numpy as np
import pandas as pd


def compute_macd(close: np.ndarray, fast: int = 12, slow: int = 26, sig: int = 9):
    s = pd.Series(close)
    ema_f = s.ewm(span=fast, adjust=False).mean()
    ema_s = s.ewm(span=slow, adjust=False).mean()
    macd = (ema_f - ema_s).values
    signal = pd.Series(macd).ewm(span=sig, adjust=False).mean().values
    return macd, signal


def has_fibo_circle(price: float, t: int, x_i: int, x_p: float, a_i: int, a_p: float, tol: float = 0.08) -> bool:
    dt = a_i - x_i
    dp = a_p - x_p
    if dt <= 0 or abs(dp) < 1e-9:
        return False
    nt = (t - x_i) / dt
    np_v = (price - x_p) / dp
    dist = float(np.hypot(nt, np_v))
    return any(abs(dist - r) <= tol for r in (0.786, 0.886, 1.0, 1.272, 1.618, 2.0, 2.618))


def has_fibo_fan(price: float, t: int, x_i: int, x_p: float, a_i: int, a_p: float, tol_px: float) -> bool:
    dt = a_i - x_i
    dp = a_p - x_p
    if dt <= 0 or abs(dp) < 1e-9:
        return False
    for r in (0.382, 0.500, 0.618, 0.786):
        fan_p = x_p + (r * dp / dt) * (t - x_i)
        if abs(price - fan_p) <= tol_px:
            return True
    return False


def test_symbol_tf(symbol: str, tf_name: str, tf_const: int, rr: float = 2.0):
    info = mt5.symbol_info(symbol)
    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, 9999)
    if not info or rates is None or len(rates) < 500:
        return
    df = pd.DataFrame(rates)
    o, h, l, c = df["open"].values, df["high"].values, df["low"].values, df["close"].values
    sp_arr = (df["spread"].values * info.point) if "spread" in df.columns else np.full(len(df), info.spread * info.point)
    rng = np.maximum(h - l, 1e-6)
    atr = pd.Series(rng).rolling(14).mean().values
    macd, _ = compute_macd(c)
    n = len(df)
    split_i = int(n * 0.65)

    # Causal zigzag pivots (left=3, right=2 confirmed at i = p + 2)
    pivs: list[tuple[int, float, int]] = []
    variants = {
        "V1_Harmonic_Limit": ([], []),
        "V2_Harmonic_Confirm": ([], []),
        "V3_Harmonic_MACD_Div": ([], []),
        "V4_Harmonic_CircleFan": ([], []),
    }
    last_tr = {k: 0 for k in variants}

    for i in range(30, n - 40):
        p = i - 2
        is_h = h[p] == np.max(h[p - 3 : p + 3])
        is_l = l[p] == np.min(l[p - 3 : p + 3])
        if is_h and not is_l:
            if not pivs or pivs[-1][2] == -1:
                pivs.append((p, float(h[p]), 1))
            elif h[p] > pivs[-1][1]:
                pivs[-1] = (p, float(h[p]), 1)
        elif is_l and not is_h:
            if not pivs or pivs[-1][2] == 1:
                pivs.append((p, float(l[p]), -1))
            elif l[p] < pivs[-1][1]:
                pivs[-1] = (p, float(l[p]), -1)

        if len(pivs) < 4:
            continue
        X, A, B, C = pivs[-4], pivs[-3], pivs[-2], pivs[-1]
        xa = abs(A[1] - X[1])
        if xa < 2.2 * atr[i]:
            continue
        ab = abs(B[1] - A[1]) / xa
        bc = abs(C[1] - B[1]) / max(abs(B[1] - A[1]), 1e-6)
        # Gartley (B: 0.55..0.68 -> D: 0.786) or Bat (B: 0.35..0.55 -> D: 0.886)
        is_bat = (0.35 <= ab <= 0.55) and (0.38 <= bc <= 0.92)
        is_gart = (0.55 < ab <= 0.68) and (0.38 <= bc <= 0.92)
        if not (is_bat or is_gart):
            continue

        d = 1 if X[2] == -1 else -1
        lo_r, hi_r = (0.82, 0.96) if is_bat else (0.74, 0.86)
        if d == 1:
            prz_hi = A[1] - lo_r * xa
            prz_lo = A[1] - hi_r * xa
            in_prz = (l[i] <= prz_hi) and (l[i] >= X[1] - 0.1 * atr[i]) and (c[i] > X[1])
            conf_bar = (c[i] > o[i]) and ((c[i] - o[i]) > 0.25 * atr[i] or (min(o[i], c[i]) - l[i]) > 0.45 * rng[i])
            macd_div = (l[i] < B[1]) and (macd[i] > macd[B[0]])
            sl = X[1] - 0.15 * atr[i]
        else:
            prz_lo = A[1] + lo_r * xa
            prz_hi = A[1] + hi_r * xa
            in_prz = (h[i] >= prz_lo) and (h[i] <= X[1] + 0.1 * atr[i]) and (c[i] < X[1])
            conf_bar = (c[i] < o[i]) and ((o[i] - c[i]) > 0.25 * atr[i] or (h[i] - max(o[i], c[i])) > 0.45 * rng[i])
            macd_div = (h[i] > B[1]) and (macd[i] < macd[B[0]])
            sl = X[1] + 0.15 * atr[i]

        if not in_prz:
            continue

        circ_fan = has_fibo_circle(float(c[i]), i, X[0], X[1], A[0], A[1]) or has_fibo_fan(float(c[i]), i, X[0], X[1], A[0], A[1], 0.35 * atr[i])

        flags = {
            "V1_Harmonic_Limit": True,
            "V2_Harmonic_Confirm": conf_bar,
            "V3_Harmonic_MACD_Div": conf_bar and macd_div,
            "V4_Harmonic_CircleFan": conf_bar and circ_fan,
        }

        sp = float(sp_arr[i + 1])
        entry = o[i + 1] + (sp if d == 1 else 0.0)
        risk = (entry - sl) if d == 1 else (sl - entry)
        if risk <= max(sp * 1.2, 0.35 * atr[i]) or risk > 3.5 * atr[i]:
            continue
        tp = entry + rr * risk * d

        # Evaluate trade outcome once (shared across matching variants)
        res = None
        for k in range(i + 1, min(i + 48, n)):
            ksp = float(sp_arr[k])
            if d == 1:
                if l[k] <= sl:
                    res = -1.0
                    break
                if h[k] >= tp:
                    res = rr
                    break
            else:
                if (h[k] + ksp) >= sl:
                    res = -1.0
                    break
                if (l[k] + ksp) <= tp:
                    res = rr
                    break
        if res is None:
            px = c[min(i + 47, n - 1)] + (0.0 if d == 1 else float(sp_arr[min(i + 47, n - 1)]))
            res = (px - entry) / risk if d == 1 else (entry - px) / risk

        for vname, ok in flags.items():
            if ok and i >= last_tr[vname]:
                (variants[vname][0] if i < split_i else variants[vname][1]).append(float(res))
                last_tr[vname] = i + 8

    print(f"\n=== {symbol} {tf_name} (Harmonic Gartley 78.6% / Bat 88.6% | RR 1:{rr}) ===")
    for vname, (a_is, a_oos) in variants.items():
        def fmt(arr):
            if not arr:
                return "N=  0"
            a = np.array(arr)
            w, ls = a[a > 0], a[a <= 0]
            pf = float(w.sum() / abs(ls.sum())) if len(ls) and abs(ls.sum()) > 1e-9 else 9.99
            return f"N={len(a):3d} WR={(a>0).mean()*100:4.1f}% Avg={a.mean():+.3f}R PF={pf:.2f}"
        print(f"  {vname:22s} | IS: {fmt(a_is):32s} | OOS: {fmt(a_oos)}")


def main() -> None:
    if not mt5.initialize():
        raise RuntimeError("MT5 init failed")
    try:
        for sym in ("XAUUSDm", "USTECm"):
            for tfn, tfc in (("M5", mt5.TIMEFRAME_M5), ("M15", mt5.TIMEFRAME_M15)):
                test_symbol_tf(sym, tfn, tfc, rr=2.0)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
