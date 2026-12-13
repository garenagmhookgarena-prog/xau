import os
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUT_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(OUT_DIR, exist_ok=True)

# Hard Intraday Cutoff: Rollover is 04:00-07:00 TH (21:00-00:00 UTC)
NO_NEW_ENTRY_AFTER_UTC_MIN = 19 * 60 + 30   # 19:30 UTC (02:30 TH)
FORCE_CLOSE_UTC_MIN = 20 * 60 + 30          # 20:30 UTC (03:30 TH)


def compute_atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, period: int = 14) -> np.ndarray:
    pc = np.empty_like(c)
    pc[0] = c[0]
    pc[1:] = c[:-1]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = np.full(len(c), np.nan, dtype=np.float64)
    if len(c) <= period:
        return atr
    atr[period - 1] = np.mean(tr[:period])
    alpha = 1.0 / period
    for i in range(period, len(c)):
        atr[i] = (1.0 - alpha) * atr[i - 1] + alpha * tr[i]
    return atr


def compute_ema(arr: np.ndarray, period: int) -> np.ndarray:
    ema = np.full(len(arr), np.nan, dtype=np.float64)
    if len(arr) < period:
        return ema
    ema[period - 1] = np.mean(arr[:period])
    k = 2.0 / (period + 1.0)
    for i in range(period, len(arr)):
        ema[i] = arr[i] * k + ema[i - 1] * (1.0 - k)
    return ema


def compute_rsi(c: np.ndarray, period: int = 7) -> np.ndarray:
    rsi = np.full(len(c), np.nan, dtype=np.float64)
    if len(c) <= period:
        return rsi
    diff = np.diff(c)
    gain = np.where(diff > 0, diff, 0.0)
    loss = np.where(diff < 0, -diff, 0.0)
    avg_g = np.mean(gain[:period])
    avg_l = np.mean(loss[:period])
    rsi[period] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    for i in range(period, len(diff)):
        avg_g = (avg_g * (period - 1) + gain[i]) / period
        avg_l = (avg_l * (period - 1) + loss[i]) / period
        rsi[i + 1] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    return rsi


def clean_spread(df: pd.DataFrame, point: float) -> np.ndarray:
    sp = df["spread"].to_numpy(dtype=np.float64)
    pos = sp[sp > 0]
    fb = float(np.median(pos)) if len(pos) > 0 else 1.0
    return np.where(sp > 0, sp, fb) * point


def get_session(utc_hour: int) -> str:
    if 0 <= utc_hour < 7:
        return "Asia (00-07 UTC)"
    elif 7 <= utc_hour < 12:
        return "London (07-12 UTC)"
    elif 12 <= utc_hour < 16:
        return "LDN-NY Overlap (12-16 UTC)"
    elif 16 <= utc_hour < 21:
        return "New York (16-21 UTC)"
    return "Rollover"


def simulate_high_wr_trade(
    entry_idx: int,
    direction: int,
    risk_mult_atr: float,
    a_j: float,
    t: np.ndarray,
    o: np.ndarray,
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    sp_price: np.ndarray,
    exit_mode: str = "PARTIAL_80_045_BE",  # or "FIXED_040R"
) -> Optional[Dict]:
    """
    Strictly causal Intraday High-WR simulator:
    - Enters at OPEN of entry_idx (next bar after closed signal bar j)
    - Real historical bar spread + slippage max(0.25*sp, 0.02*ATR)
    - Pessimistic tie-breaker: SL before TP1 on same bar; BE before TP2 on same bar
    - Hard Force-Close before Rollover (20:30 UTC / 03:30 TH, guaranteed < 21:00 UTC)
    """
    n = len(t)
    if entry_idx >= n - 1:
        return None

    entry_ts = int(t[entry_idx])
    entry_day = entry_ts // 86400
    entry_min = int((entry_ts % 86400) // 60)
    if entry_min >= NO_NEW_ENTRY_AFTER_UTC_MIN:
        return None

    entry_sp = float(sp_price[entry_idx])
    slip = max(0.25 * entry_sp, 0.02 * a_j)
    risk = risk_mult_atr * a_j

    if direction == 1:
        entry_fill = float(o[entry_idx]) + entry_sp + slip
        sl_price = entry_fill - risk
        tp1_r = 0.45 if exit_mode == "PARTIAL_80_045_BE" else 0.40
        tp1_price = entry_fill + tp1_r * risk
        tp2_price = entry_fill + 1.50 * risk
    else:
        entry_fill = float(o[entry_idx]) - slip
        sl_price = entry_fill + risk
        tp1_r = 0.45 if exit_mode == "PARTIAL_80_045_BE" else 0.40
        tp1_price = entry_fill - tp1_r * risk
        tp2_price = entry_fill - 1.50 * risk

    tp1_hit = False
    locked_r = 0.0
    rem_weight = 1.0
    exit_idx = entry_idx
    exit_reason = "FORCE_CLOSE_EOD"
    total_r = 0.0

    for m in range(entry_idx, n):
        ts_m = int(t[m])
        day_m = ts_m // 86400
        min_m = int((ts_m % 86400) // 60)
        sp_m = float(sp_price[m])

        # Day rollover or past 20:59 UTC -> close at previous bar's close
        if day_m != entry_day or min_m >= 21 * 60:
            prev_m = max(entry_idx, m - 1)
            exit_idx = prev_m
            sp_prev = float(sp_price[prev_m])
            ex_p = (float(c[prev_m]) - slip) if direction == 1 else (float(c[prev_m]) + sp_prev + slip)
            rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
            total_r = locked_r + rem_weight * rem_r
            exit_reason = "TP1_THEN_EOD" if tp1_hit else "FORCE_CLOSE_EOD"
            break

        if not tp1_hit:
            if direction == 1:
                hit_sl = l[m] <= sl_price
                hit_tp1 = h[m] >= tp1_price
            else:
                hit_sl = (h[m] + sp_m) >= sl_price
                hit_tp1 = (l[m] + sp_m) <= tp1_price

            # Pessimistic tie-breaker: SL first
            if hit_sl:
                ex_p = (sl_price - slip) if direction == 1 else (sl_price + slip)
                total_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
                exit_idx = m
                exit_reason = "SL_TIE" if hit_tp1 else "SL"
                break
            elif hit_tp1:
                if exit_mode == "FIXED_040R":
                    total_r = tp1_r
                    exit_idx = m
                    exit_reason = "TP"
                    break
                else:
                    # Close 80% at TP1, move SL to Breakeven (entry_fill) for remaining 20%
                    tp1_hit = True
                    locked_r = 0.80 * tp1_r
                    rem_weight = 0.20
                    sl_price = entry_fill  # Breakeven
                    # Conservatively do not allow TP2 on the same bar as TP1; check from bar m+1
        else:
            # Runner (20%) active with SL at BE (entry_fill) and TP2 at 1.50R
            if direction == 1:
                hit_be = l[m] <= sl_price
                hit_tp2 = h[m] >= tp2_price
            else:
                hit_be = (h[m] + sp_m) >= sl_price
                hit_tp2 = (l[m] + sp_m) <= tp2_price

            # Pessimistic tie-breaker: BE before TP2
            if hit_be:
                ex_p = (sl_price - slip) if direction == 1 else (sl_price + slip)
                rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
                total_r = locked_r + rem_weight * rem_r
                exit_idx = m
                exit_reason = "TP1_THEN_BE"
                break
            elif hit_tp2:
                total_r = locked_r + rem_weight * 1.50
                exit_idx = m
                exit_reason = "TP1_AND_TP2"
                break

        # Hard Intraday Force Close at 20:30 UTC (03:30 TH)
        if min_m >= FORCE_CLOSE_UTC_MIN or m == n - 1:
            exit_idx = m
            ex_p = (float(c[m]) - slip) if direction == 1 else (float(c[m]) + sp_m + slip)
            rem_r = ((ex_p - entry_fill) if direction == 1 else (entry_fill - ex_p)) / risk
            total_r = locked_r + rem_weight * rem_r
            exit_reason = "TP1_THEN_EOD" if tp1_hit else "FORCE_CLOSE_EOD"
            break

    return {
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry_time": entry_ts,
        "exit_time": int(t[exit_idx]),
        "exit_utc_min": int((int(t[exit_idx]) % 86400) // 60),
        "utc_hour": int((entry_ts // 3600) % 24),
        "session": get_session(int((entry_ts // 3600) % 24)),
        "entry_price": entry_fill,
        "risk_price": risk,
        "spread_to_atr": entry_sp / a_j,
        "hold_bars": exit_idx - entry_idx + 1,
        "exit_reason": exit_reason,
        "r_mult": float(total_r),
        "exit_idx": exit_idx,
    }


def run_all_5_strategies(
    symbol: str,
    df_ltf: pd.DataFrame,
    df_h1: Optional[pd.DataFrame],
    point: float,
    ltf_name: str,
    split_ratio: float = 0.65,
) -> Dict[str, pd.DataFrame]:
    t = df_ltf["time"].to_numpy(dtype=np.int64)
    o = df_ltf["open"].to_numpy(dtype=np.float64)
    h = df_ltf["high"].to_numpy(dtype=np.float64)
    l = df_ltf["low"].to_numpy(dtype=np.float64)
    c = df_ltf["close"].to_numpy(dtype=np.float64)
    sp = clean_spread(df_ltf, point)
    n = len(df_ltf)
    split_time = int(t[int(n * split_ratio)])

    atr = compute_atr(h, l, c, 14)
    ema20 = compute_ema(c, 20)
    rsi7 = compute_rsi(c, 7)

    days = t // 86400
    mins = (t % 86400) // 60

    # Precompute causal H1 trend array aligned to LTF (strictly closed H1 bars only!)
    h1_trend = np.zeros(n, dtype=np.int8)
    if df_h1 is not None and len(df_h1) > 60:
        h1_c = df_h1["close"].to_numpy(dtype=np.float64)
        h1_t_close = df_h1["time"].to_numpy(dtype=np.int64) + 3600
        h1_e20 = compute_ema(h1_c, 20)
        h1_e50 = compute_ema(h1_c, 50)
        idx_map = np.searchsorted(h1_t_close, t, side="right") - 1
        valid = idx_map >= 50
        v_idx = idx_map[valid]
        up = (h1_e20[v_idx] > h1_e50[v_idx]) & (h1_c[v_idx] > h1_e20[v_idx])
        dn = (h1_e20[v_idx] < h1_e50[v_idx]) & (h1_c[v_idx] < h1_e20[v_idx])
        tr_arr = np.zeros(len(v_idx), dtype=np.int8)
        tr_arr[up] = 1
        tr_arr[dn] = -1
        h1_trend[valid] = tr_arr

    # Track causal day levels & intraday mean/std for S3 & S5
    pdh = np.full(n, np.nan)
    pdl = np.full(n, np.nan)
    intra_mean = np.full(n, np.nan)
    intra_std = np.full(n, np.nan)

    cur_d = -1
    dh, dl = -np.inf, np.inf
    prev_dh, prev_dl = np.nan, np.nan
    tp_sum, tp_sq_sum, tp_cnt = 0.0, 0.0, 0

    for j in range(n):
        d_j = int(days[j])
        if d_j != cur_d:
            if cur_d != -1 and np.isfinite(dh):
                prev_dh, prev_dl = dh, dl
            cur_d = d_j
            dh, dl = h[j], l[j]
            tp_sum, tp_sq_sum, tp_cnt = 0.0, 0.0, 0
        else:
            if h[j] > dh:
                dh = h[j]
            if l[j] < dl:
                dl = l[j]
        pdh[j] = prev_dh
        pdl[j] = prev_dl
        typ = (h[j] + l[j] + c[j]) / 3.0
        tp_sum += typ
        tp_sq_sum += typ * typ
        tp_cnt += 1
        if tp_cnt >= 8:
            mu = tp_sum / tp_cnt
            var = max(tp_sq_sum / tp_cnt - mu * mu, 1e-12)
            intra_mean[j] = mu
            intra_std[j] = np.sqrt(var)

    # Helper to run each strategy with its own non-overlapping cursor
    results = {}
    strat_names = [
        "S1_MR_EXTREME_P80",
        "S2_SPRING_UTAD_P80",
        "S3_BALANCED_80RULE_P80",
        "S4_H1_TREND_DIP_P80",
        "S5_VWAP_SCALP_040R",
    ]
    flat_until = {s: 25 for s in strat_names}
    trade_lists = {s: [] for s in strat_names}

    for j in range(25, n - 1):
        a_j = atr[j]
        if np.isnan(a_j) or a_j <= 0 or mins[j] >= NO_NEW_ENTRY_AFTER_UTC_MIN:
            continue
        rng_j = max(h[j] - l[j], 1e-12)
        low_wick = (min(o[j], c[j]) - l[j]) / rng_j
        up_wick = (h[j] - max(o[j], c[j])) / rng_j

        # --- S1: Mean Reversion from 1.6-ATR EMA20 Stretch + Rejection (Partial 80% @ 0.45R + BE) ---
        if j >= flat_until["S1_MR_EXTREME_P80"] and not np.isnan(ema20[j]):
            d1 = 0
            dist_dn = ema20[j] - l[j]
            dist_up = h[j] - ema20[j]
            if 1.6 * a_j <= dist_dn <= 3.8 * a_j and c[j] > o[j] and low_wick >= 0.25:
                d1 = 1
            elif 1.6 * a_j <= dist_up <= 3.8 * a_j and c[j] < o[j] and up_wick >= 0.25:
                d1 = -1
            if d1 != 0:
                res = simulate_high_wr_trade(j + 1, d1, 2.2, a_j, t, o, h, l, c, sp, "PARTIAL_80_045_BE")
                if res is not None:
                    res["symbol"], res["strategy"], res["ltf"] = symbol, "S1_MR_EXTREME_P80", ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    flat_until["S1_MR_EXTREME_P80"] = res.pop("exit_idx") + 1
                    trade_lists["S1_MR_EXTREME_P80"].append(res)

        # --- S2: Liquidity Sweep SPRING / UTAD 16-bar extreme Snapback (Partial 80% @ 0.45R + BE) ---
        if j >= flat_until["S2_SPRING_UTAD_P80"]:
            prev_l16 = np.min(l[j - 16: j])
            prev_h16 = np.max(h[j - 16: j])
            d2 = 0
            if l[j] < prev_l16 - 0.10 * a_j and c[j] > prev_l16 and c[j] > o[j] and low_wick >= 0.30:
                d2 = 1
            elif h[j] > prev_h16 + 0.10 * a_j and c[j] < prev_h16 and c[j] < o[j] and up_wick >= 0.30:
                d2 = -1
            if d2 != 0:
                res = simulate_high_wr_trade(j + 1, d2, 2.2, a_j, t, o, h, l, c, sp, "PARTIAL_80_045_BE")
                if res is not None:
                    res["symbol"], res["strategy"], res["ltf"] = symbol, "S2_SPRING_UTAD_P80", ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    flat_until["S2_SPRING_UTAD_P80"] = res.pop("exit_idx") + 1
                    trade_lists["S2_SPRING_UTAD_P80"].append(res)

        # --- S3: Balanced-Day Previous Value-Area 80% Rule (2 closed bars back inside VA) ---
        if j >= flat_until["S3_BALANCED_80RULE_P80"] and not np.isnan(pdh[j]):
            pd_rng = pdh[j] - pdl[j]
            if pd_rng >= 3.0 * a_j:
                val = pdl[j] + 0.20 * pd_rng
                vah = pdl[j] + 0.80 * pd_rng
                mid = 0.5 * (pdh[j] + pdl[j])
                d3 = 0
                if (np.min(c[j - 6: j - 1]) < val and c[j - 1] > val and c[j] > val and c[j] < mid - 0.5 * a_j and c[j] > o[j]):
                    d3 = 1
                elif (np.max(c[j - 6: j - 1]) > vah and c[j - 1] < vah and c[j] < vah and c[j] > mid + 0.5 * a_j and c[j] < o[j]):
                    d3 = -1
                if d3 != 0:
                    res = simulate_high_wr_trade(j + 1, d3, 2.2, a_j, t, o, h, l, c, sp, "PARTIAL_80_045_BE")
                    if res is not None:
                        res["symbol"], res["strategy"], res["ltf"] = symbol, "S3_BALANCED_80RULE_P80", ltf_name
                        res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                        flat_until["S3_BALANCED_80RULE_P80"] = res.pop("exit_idx") + 1
                        trade_lists["S3_BALANCED_80RULE_P80"].append(res)

        # --- S4: Causal H1 Trend Alignment + LTF RSI(7) Dip Reclaim ---
        if j >= flat_until["S4_H1_TREND_DIP_P80"] and h1_trend[j] != 0 and not np.isnan(rsi7[j - 1]):
            d4 = 0
            if h1_trend[j] == 1 and min(rsi7[j - 1], rsi7[j]) <= 32.0 and c[j] > o[j] and c[j] > c[j - 1]:
                d4 = 1
            elif h1_trend[j] == -1 and max(rsi7[j - 1], rsi7[j]) >= 68.0 and c[j] < o[j] and c[j] < c[j - 1]:
                d4 = -1
            if d4 != 0:
                res = simulate_high_wr_trade(j + 1, d4, 2.2, a_j, t, o, h, l, c, sp, "PARTIAL_80_045_BE")
                if res is not None:
                    res["symbol"], res["strategy"], res["ltf"] = symbol, "S4_H1_TREND_DIP_P80", ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    flat_until["S4_H1_TREND_DIP_P80"] = res.pop("exit_idx") + 1
                    trade_lists["S4_H1_TREND_DIP_P80"].append(res)

        # --- S5: Intraday Session VWAP/Mean 1.8-Std Stretch -> Fast 0.40R Scalp ---
        if j >= flat_until["S5_VWAP_SCALP_040R"] and not np.isnan(intra_std[j]) and intra_std[j] >= 0.5 * a_j:
            d5 = 0
            if l[j] < intra_mean[j] - 1.8 * intra_std[j] and c[j] > o[j] and low_wick >= 0.25:
                d5 = 1
            elif h[j] > intra_mean[j] + 1.8 * intra_std[j] and c[j] < o[j] and up_wick >= 0.25:
                d5 = -1
            if d5 != 0:
                res = simulate_high_wr_trade(j + 1, d5, 2.4, a_j, t, o, h, l, c, sp, "FIXED_040R")
                if res is not None:
                    res["symbol"], res["strategy"], res["ltf"] = symbol, "S5_VWAP_SCALP_040R", ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    flat_until["S5_VWAP_SCALP_040R"] = res.pop("exit_idx") + 1
                    trade_lists["S5_VWAP_SCALP_040R"].append(res)

    for s in strat_names:
        results[s] = pd.DataFrame(trade_lists[s])
    return results


def compute_metrics(df: pd.DataFrame) -> Dict[str, float]:
    n = len(df)
    if n == 0:
        return {"trades": 0, "win_rate": np.nan, "expectancy_r": np.nan, "total_r": 0.0, "profit_factor": np.nan, "max_dd_r": 0.0}
    r = df["r_mult"].to_numpy(dtype=np.float64)
    wins = r[r > 0]
    losses = r[r <= 0]
    gp = float(np.sum(wins)) if len(wins) else 0.0
    gl = float(np.abs(np.sum(losses))) if len(losses) else 0.0
    pf = gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    return {
        "trades": int(n),
        "win_rate": round(len(wins) / n * 100.0, 2),
        "expectancy_r": round(float(np.mean(r)), 4),
        "total_r": round(float(np.sum(r)), 2),
        "profit_factor": round(pf, 3),
        "max_dd_r": round(dd, 2),
    }


def causality_audit(symbol: str = "USTECm"):
    univ = pd.read_csv(os.path.join(OUT_DIR, "universe_spread_atr.csv")).set_index("symbol")
    pt = float(univ.loc[symbol, "point"])
    df_m15 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_M15.pkl"))
    df_h1 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_H1.pkl"))

    cut_idx = int(len(df_m15) * 0.70)
    cut_time = int(df_m15["time"].iloc[cut_idx])
    safe_t = cut_time - 86400

    res_full = run_all_5_strategies(symbol, df_m15, df_h1, pt, "M15")
    res_cut = run_all_5_strategies(
        symbol,
        df_m15.iloc[:cut_idx + 1].copy().reset_index(drop=True),
        df_h1[df_h1["time"] + 3600 <= cut_time].copy().reset_index(drop=True),
        pt, "M15"
    )

    for s in res_full:
        f_df, c_df = res_full[s], res_cut[s]
        a = f_df[f_df["exit_time"] < safe_t].reset_index(drop=True) if len(f_df) else f_df
        b = c_df[c_df["exit_time"] < safe_t].reset_index(drop=True) if len(c_df) else c_df
        assert len(a) == len(b), f"{s}: count mismatch {len(a)} vs {len(b)}"
        if len(a) > 0:
            diff = np.max(np.abs(a[["entry_price", "r_mult"]].to_numpy() - b[["entry_price", "r_mult"]].to_numpy()))
            assert diff < 1e-9, f"{s}: value mismatch {diff}"
            same_day = ((f_df["entry_time"] // 86400) == (f_df["exit_time"] // 86400)).all()
            before_roll = (f_df["exit_utc_min"] < 21 * 60).all()
            assert same_day and before_roll, f"{s}: INTRADAY VIOLATION!"
        print(f"  [{s:24s}] CAUSALITY PASSED ({len(a):3d} trades exact < 1e-9) | 0 OVERNIGHT")


if __name__ == "__main__":
    print("=== CAUSALITY & INTRADAY AUDIT (USTECm M15) ===")
    causality_audit("USTECm")
