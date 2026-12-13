import os
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
OUT_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(OUT_DIR, exist_ok=True)

SYMBOLS = [
    "XAUUSDm", "USOILm",
    "USTECm", "US30m", "US500m",
    "BTCUSDm",
    "EURUSDm", "GBPUSDm", "USDJPYm", "GBPJPYm"
]

RR_TARGET = 2.0
# Rollover window: 04:00 - 07:00 Thailand (UTC+7) == 21:00 - 00:00 UTC
NO_NEW_ENTRY_AFTER_UTC_MIN = 19 * 60 + 30   # 19:30 UTC (02:30 TH)
FORCE_CLOSE_UTC_MIN = 20 * 60 + 30          # 20:30 UTC (03:30 TH) -> guaranteed flat 30m before 21:00 UTC (04:00 TH)


def compute_atr(df: pd.DataFrame, period: int = 14) -> np.ndarray:
    high = df["high"].to_numpy(dtype=np.float64)
    low = df["low"].to_numpy(dtype=np.float64)
    close = df["close"].to_numpy(dtype=np.float64)
    prev_close = np.empty_like(close)
    prev_close[0] = close[0]
    prev_close[1:] = close[:-1]
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev_close), np.abs(low - prev_close)))
    atr = np.full(len(df), np.nan, dtype=np.float64)
    if len(df) <= period:
        return atr
    atr[period - 1] = np.mean(tr[:period])
    alpha = 1.0 / period
    for i in range(period, len(df)):
        atr[i] = (1.0 - alpha) * atr[i - 1] + alpha * tr[i]
    return atr


def causal_swings(high: np.ndarray, low: np.ndarray, left: int = 2, right: int = 2) -> Tuple[np.ndarray, np.ndarray]:
    n = len(high)
    last_sh = np.full(n, np.nan, dtype=np.float64)
    last_sl = np.full(n, np.nan, dtype=np.float64)
    cur_sh = np.nan
    cur_sl = np.nan
    for i in range(left + right, n):
        p = i - right
        wh = high[p - left: p + right + 1]
        wl = low[p - left: p + right + 1]
        if high[p] == np.max(wh) and np.sum(wh == high[p]) == 1:
            cur_sh = high[p]
        if low[p] == np.min(wl) and np.sum(wl == low[p]) == 1:
            cur_sl = low[p]
        last_sh[i] = cur_sh
        last_sl[i] = cur_sl
    return last_sh, last_sl


def get_session(utc_hour: int) -> str:
    if 0 <= utc_hour < 7:
        return "Asia (00-07 UTC / 07-14 TH)"
    elif 7 <= utc_hour < 12:
        return "London (07-12 UTC / 14-19 TH)"
    elif 12 <= utc_hour < 16:
        return "LDN-NY Overlap (12-16 UTC / 19-23 TH)"
    elif 16 <= utc_hour < 21:
        return "New York (16-21 UTC / 23-04 TH)"
    else:
        return "Rollover (21-00 UTC / 04-07 TH)"


def clean_spread_price(df_ltf: pd.DataFrame, point: float) -> np.ndarray:
    sp_pts = df_ltf["spread"].to_numpy(dtype=np.float64)
    pos = sp_pts[sp_pts > 0]
    fb = float(np.median(pos)) if len(pos) > 0 else 1.0
    return np.where(sp_pts > 0, sp_pts, fb) * point


def simulate_intraday_trade(
    entry_idx: int,
    direction: int,
    raw_sl: float,
    a_j: float,
    t: np.ndarray,
    o: np.ndarray,
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    sp_price: np.ndarray,
    rr: float = RR_TARGET,
) -> Optional[Dict]:
    """
    Strictly causal Intraday trade execution:
    - Enters at OPEN of entry_idx with real bar spread + slippage
    - Blocks any entry after 19:30 UTC (02:30 TH)
    - Pessimistic tie-breaker: SL before TP on same bar
    - Hard Intraday Force Close at >= 20:45 UTC (03:45 TH) or UTC day rollover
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
    min_r, max_r = 1.0 * a_j, 3.5 * a_j

    if direction == 1:
        entry_fill = float(o[entry_idx]) + entry_sp + slip
        raw_risk = entry_fill - raw_sl
        risk = float(np.clip(raw_risk, min_r, max_r))
        sl_price = entry_fill - risk
        tp_price = entry_fill + rr * risk
    else:
        entry_fill = float(o[entry_idx]) - slip
        raw_risk = raw_sl - entry_fill
        risk = float(np.clip(raw_risk, min_r, max_r))
        sl_price = entry_fill + risk
        tp_price = entry_fill - rr * risk

    exit_idx = entry_idx
    exit_reason = "FORCE_CLOSE_EOD"
    exit_fill = entry_fill

    for m in range(entry_idx, n):
        ts_m = int(t[m])
        day_m = ts_m // 86400
        min_m = int((ts_m % 86400) // 60)
        sp_m = float(sp_price[m])

        # If market jumped to next UTC day or past 20:59 UTC, close at previous bar's close
        if day_m != entry_day or min_m >= 21 * 60:
            prev_m = max(entry_idx, m - 1)
            exit_idx = prev_m
            sp_prev = float(sp_price[prev_m])
            exit_fill = (float(c[prev_m]) - slip) if direction == 1 else (float(c[prev_m]) + sp_prev + slip)
            exit_reason = "FORCE_CLOSE_EOD"
            break

        # Check SL / TP intrabar on bar m (pessimistic tie-breaker: SL first)
        if direction == 1:
            hit_sl = l[m] <= sl_price
            hit_tp = h[m] >= tp_price
            if hit_sl and hit_tp:
                exit_idx, exit_reason, exit_fill = m, "SL_TIE", sl_price - slip
                break
            elif hit_sl:
                exit_idx, exit_reason, exit_fill = m, "SL", sl_price - slip
                break
            elif hit_tp:
                exit_idx, exit_reason, exit_fill = m, "TP", tp_price
                break
        else:
            hit_sl = (h[m] + sp_m) >= sl_price
            hit_tp = (l[m] + sp_m) <= tp_price
            if hit_sl and hit_tp:
                exit_idx, exit_reason, exit_fill = m, "SL_TIE", sl_price + slip
                break
            elif hit_sl:
                exit_idx, exit_reason, exit_fill = m, "SL", sl_price + slip
                break
            elif hit_tp:
                exit_idx, exit_reason, exit_fill = m, "TP", tp_price
                break

        # Hard Intraday Force Close before Rollover (20:45 UTC = 03:45 TH)
        if min_m >= FORCE_CLOSE_UTC_MIN or m == n - 1:
            exit_idx = m
            exit_fill = (float(c[m]) - slip) if direction == 1 else (float(c[m]) + sp_m + slip)
            exit_reason = "FORCE_CLOSE_EOD"
            break

    pnl_price = (exit_fill - entry_fill) if direction == 1 else (entry_fill - exit_fill)
    r_mult = pnl_price / risk
    utc_hour = int((entry_ts // 3600) % 24)

    return {
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry_time": entry_ts,
        "exit_time": int(t[exit_idx]),
        "entry_utc_min": entry_min,
        "exit_utc_min": int((int(t[exit_idx]) % 86400) // 60),
        "utc_hour": utc_hour,
        "session": get_session(utc_hour),
        "entry_price": entry_fill,
        "sl_price": sl_price,
        "tp_price": tp_price,
        "exit_price": exit_fill,
        "risk_price": risk,
        "spread_price": entry_sp,
        "atr_ltf": a_j,
        "spread_to_atr": entry_sp / a_j,
        "hold_bars": exit_idx - entry_idx + 1,
        "exit_reason": exit_reason,
        "r_mult": float(r_mult),
        "exit_idx": exit_idx,
    }


# ==============================================================================
# STRATEGY A: H4/H1 SIG (PAT2/PAT3) + Confirmation Count -> First Retest + MSS
# ==============================================================================
@dataclass
class HTFSetup:
    direction: int
    sig_type: str
    htf_tf: str
    active_from: int
    expires_at: int
    zone_low: float
    zone_high: float
    invalidation: float


def detect_htf_pat_setups(df_htf: pd.DataFrame, df_d1: pd.DataFrame, tf_sec: int, tf_name: str) -> List[HTFSetup]:
    o = df_htf["open"].to_numpy(dtype=np.float64)
    h = df_htf["high"].to_numpy(dtype=np.float64)
    l = df_htf["low"].to_numpy(dtype=np.float64)
    c = df_htf["close"].to_numpy(dtype=np.float64)
    t = df_htf["time"].to_numpy(dtype=np.int64)
    n = len(df_htf)

    atr = compute_atr(df_htf, 14)
    last_sh, last_sl = causal_swings(h, l, left=3, right=2)

    d1_close_t = df_d1["time"].to_numpy(dtype=np.int64) + 86400
    d1_h = df_d1["high"].to_numpy(dtype=np.float64)
    d1_l = df_d1["low"].to_numpy(dtype=np.float64)

    recent_sr: List[float] = []
    setups: List[HTFSetup] = []
    expiry_bars = 8 if tf_name == "H4" else 12

    for k in range(20, n - 1):
        if np.isnan(atr[k]) or atr[k] <= 0:
            continue
        if not np.isnan(last_sh[k]) and (not recent_sr or last_sh[k] != recent_sr[-1]):
            recent_sr.append(last_sh[k])
        if not np.isnan(last_sl[k]) and (not recent_sr or last_sl[k] != recent_sr[-1]):
            recent_sr = recent_sr[-12:]
            recent_sr.append(last_sl[k])

        k_close = int(t[k] + tf_sec)
        d_idx = int(np.searchsorted(d1_close_t, k_close, side="right")) - 1
        d1_lvls = [d1_h[d_idx], d1_l[d_idx]] if d_idx >= 0 else []

        a = atr[k]
        rng_k = max(h[k] - l[k], 1e-12)
        body_k = abs(c[k] - o[k])
        sig_dir = 0
        sig_type = ""

        # PAT2 (2-bar reversal)
        prev_mid = 0.5 * (h[k - 1] + l[k - 1])
        close_pos = (c[k] - l[k]) / rng_k
        if (c[k - 1] < o[k - 1] and c[k] > o[k]
                and c[k] > max(o[k - 1], prev_mid)
                and l[k] <= l[k - 1] + 0.15 * a
                and body_k >= 0.35 * a and close_pos >= 0.65):
            sig_dir, sig_type = 1, "PAT2"
        elif (c[k - 1] > o[k - 1] and c[k] < o[k]
              and c[k] < min(o[k - 1], prev_mid)
              and h[k] >= h[k - 1] - 0.15 * a
              and body_k >= 0.35 * a and close_pos <= 0.35):
            sig_dir, sig_type = -1, "PAT2"

        # PAT3 (3-bar sweep & reclaim)
        if sig_dir == 0 and k >= 2:
            mid_k2 = 0.5 * (o[k - 2] + c[k - 2])
            if (c[k - 2] < o[k - 2] and l[k - 1] < l[k - 2] and c[k] > o[k]
                    and c[k] > max(o[k - 1], c[k - 1], mid_k2) and body_k >= 0.30 * a):
                sig_dir, sig_type = 1, "PAT3"
            elif (c[k - 2] > o[k - 2] and h[k - 1] > h[k - 2] and c[k] < o[k]
                  and c[k] < min(o[k - 1], c[k - 1], mid_k2) and body_k >= 0.30 * a):
                sig_dir, sig_type = -1, "PAT3"

        if sig_dir == 0:
            continue

        # Causal S/R Confluence
        all_sr = recent_sr + d1_lvls
        ref_p = l[k] if sig_dir == 1 else h[k]
        if not any(abs(ref_p - lvl) <= 1.0 * a for lvl in all_sr):
            continue

        # Confirmation Count Bar (k+1)
        c_idx = k + 1
        a_c = atr[c_idx] if not np.isnan(atr[c_idx]) else a
        sig_mid = 0.5 * (h[k] + l[k])
        if sig_dir == 1:
            ok = (l[c_idx] >= l[k] - 0.15 * a) and (c[c_idx] >= max(sig_mid, o[k]))
        else:
            ok = (h[c_idx] <= h[k] + 0.15 * a) and (c[c_idx] <= min(sig_mid, o[k]))
        if not ok:
            continue

        active_from = int(t[c_idx] + tf_sec)
        expires_at = active_from + expiry_bars * tf_sec

        imp_l, imp_h = min(l[k], l[c_idx]), max(h[k], h[c_idx])
        imp_rng = max(imp_h - imp_l, 0.5 * a_c)
        if sig_dir == 1:
            z_low, z_high = imp_l - 0.15 * a_c, imp_l + 0.65 * imp_rng
            inval = imp_l - 0.45 * a_c
        else:
            z_low, z_high = imp_h - 0.65 * imp_rng, imp_h + 0.15 * a_c
            inval = imp_h + 0.45 * a_c

        setups.append(HTFSetup(sig_dir, sig_type, tf_name, active_from, expires_at, float(z_low), float(z_high), float(inval)))
    return setups


def run_strategy_a(symbol: str, df_ltf: pd.DataFrame, df_h1: pd.DataFrame, df_h4: pd.DataFrame, df_d1: pd.DataFrame, point: float, ltf_name: str, split_ratio: float = 0.65) -> pd.DataFrame:
    # Combine causal H4 & H1 PAT2/PAT3 setups (H4 prioritized when overlapping by sorting active_from)
    setups = detect_htf_pat_setups(df_h4, df_d1, 4 * 3600, "H4") + detect_htf_pat_setups(df_h1, df_d1, 3600, "H1")
    setups.sort(key=lambda s: s.active_from)

    t = df_ltf["time"].to_numpy(dtype=np.int64)
    o = df_ltf["open"].to_numpy(dtype=np.float64)
    h = df_ltf["high"].to_numpy(dtype=np.float64)
    l = df_ltf["low"].to_numpy(dtype=np.float64)
    c = df_ltf["close"].to_numpy(dtype=np.float64)
    sp_price = clean_spread_price(df_ltf, point)
    atr_ltf = compute_atr(df_ltf, 14)
    ltf_sh, ltf_sl = causal_swings(h, l, left=2, right=2)
    n = len(df_ltf)
    split_time = int(t[int(n * split_ratio)])

    max_retest_wait = 18 if ltf_name == "M5" else 8
    trades = []
    flat_until_idx = 20

    for s in setups:
        if s.expires_at < t[20] or s.active_from > t[-2]:
            continue
        start_idx = max(int(np.searchsorted(t, s.active_from, side="left")), flat_until_idx, 20)
        if start_idx >= n - 2:
            continue

        touched = False
        touch_idx = -1
        for j in range(start_idx, n - 1):
            if t[j] > s.expires_at:
                break
            a_j = atr_ltf[j]
            if np.isnan(a_j) or a_j <= 0:
                continue
            if (s.direction == 1 and c[j] < s.invalidation) or (s.direction == -1 and c[j] > s.invalidation):
                break

            if not touched:
                if (s.direction == 1 and l[j] <= s.zone_high and h[j] >= s.zone_low) or \
                   (s.direction == -1 and h[j] >= s.zone_low and l[j] <= s.zone_high):
                    touched = True
                    touch_idx = j
                continue

            if j - touch_idx > max_retest_wait:
                break

            # Strictly Causal MSS on closed LTF bar j
            body_j = abs(c[j] - o[j])
            mss_hit = False
            if s.direction == 1:
                if not np.isnan(ltf_sh[j - 1]) and c[j] > ltf_sh[j - 1] and c[j - 1] <= ltf_sh[j - 1] and c[j] > o[j] and body_j >= 0.30 * a_j:
                    mss_hit = True
            else:
                if not np.isnan(ltf_sl[j - 1]) and c[j] < ltf_sl[j - 1] and c[j - 1] >= ltf_sl[j - 1] and c[j] < o[j] and body_j >= 0.30 * a_j:
                    mss_hit = True

            if not mss_hit:
                continue

            raw_sl = (float(np.min(l[max(0, touch_idx - 2): j + 1])) - 0.30 * a_j) if s.direction == 1 else \
                     (float(np.max(h[max(0, touch_idx - 2): j + 1])) + 0.30 * a_j + sp_price[j + 1])

            res = simulate_intraday_trade(j + 1, s.direction, raw_sl, a_j, t, o, h, l, c, sp_price, RR_TARGET)
            if res is not None:
                res["symbol"] = symbol
                res["strategy"] = "A_HTF_RETEST_MSS"
                res["ltf"] = ltf_name
                res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                res["meta_tag"] = f"{s.htf_tf}_{s.sig_type}"
                flat_until_idx = res.pop("exit_idx") + 1
                trades.append(res)
            break

    return pd.DataFrame(trades)


# ==============================================================================
# STRATEGY B: Liquidity Sweep (Prev Day H/L or Asia H/L) + Reclaim + MSS
# ==============================================================================
def run_strategy_b(symbol: str, df_ltf: pd.DataFrame, point: float, ltf_name: str, split_ratio: float = 0.65) -> pd.DataFrame:
    t = df_ltf["time"].to_numpy(dtype=np.int64)
    o = df_ltf["open"].to_numpy(dtype=np.float64)
    h = df_ltf["high"].to_numpy(dtype=np.float64)
    l = df_ltf["low"].to_numpy(dtype=np.float64)
    c = df_ltf["close"].to_numpy(dtype=np.float64)
    sp_price = clean_spread_price(df_ltf, point)
    atr_ltf = compute_atr(df_ltf, 14)
    ltf_sh, ltf_sl = causal_swings(h, l, left=2, right=2)
    n = len(df_ltf)
    split_time = int(t[int(n * split_ratio)])

    days = t // 86400
    mins = (t % 86400) // 60

    # Strictly causal running day & Asia H/L tracking (updated ONLY with past closed bars)
    cur_day = -1
    cur_day_h, cur_day_l = -np.inf, np.inf
    pdh, pdl = np.nan, np.nan

    asia_h_run, asia_l_run = -np.inf, np.inf
    asia_h_done, asia_l_done = np.nan, np.nan

    # Pending sweep state: (direction, sweep_extreme, reclaim_idx, tag)
    pending = None
    traded_tags_today = set()
    flat_until_idx = 20
    max_mss_wait = 12 if ltf_name == "M5" else 6
    trades = []

    for j in range(20, n - 1):
        d_j = int(days[j])
        m_j = int(mins[j])

        # Day rollover -> finalize previous completed day H/L strictly causally
        if d_j != cur_day:
            if cur_day != -1 and np.isfinite(cur_day_h):
                pdh, pdl = cur_day_h, cur_day_l
            cur_day = d_j
            cur_day_h, cur_day_l = h[j], l[j]
            asia_h_run, asia_l_run = (-np.inf, np.inf)
            asia_h_done, asia_l_done = np.nan, np.nan
            pending = None
            traded_tags_today = set()
        else:
            cur_day_h = max(cur_day_h, h[j])
            cur_day_l = min(cur_day_l, l[j])

        # Track Asia session (00:00 - 07:00 UTC); finalize strictly once m_j >= 420 (07:00 UTC)
        if m_j < 420:
            asia_h_run = max(asia_h_run, h[j])
            asia_l_run = min(asia_l_run, l[j])
        elif np.isnan(asia_h_done) and np.isfinite(asia_h_run):
            asia_h_done, asia_l_done = asia_h_run, asia_l_run

        if j < flat_until_idx:
            continue
        a_j = atr_ltf[j]
        if np.isnan(a_j) or a_j <= 0:
            continue
        if m_j >= NO_NEW_ENTRY_AFTER_UTC_MIN:
            pending = None
            continue

        # Check active liquidity levels strictly known at bar j
        levels_hi = []
        levels_lo = []
        if not np.isnan(pdh):
            levels_hi.append(("PDH", pdh))
            levels_lo.append(("PDL", pdl))
        if m_j >= 420 and not np.isnan(asia_h_done):
            levels_hi.append(("ASIA_H", asia_h_done))
            levels_lo.append(("ASIA_L", asia_l_done))

        # Step 1: Detect Sweep + Reclaim (within last 3 closed bars, closed back inside on bar j)
        if pending is None:
            for tag, lvl in levels_lo:
                if tag in traded_tags_today:
                    continue
                recent_min = float(np.min(l[max(0, j - 2): j + 1]))
                if recent_min < lvl - 0.10 * a_j and c[j] > lvl and c[j] > o[j]:
                    pending = (1, recent_min, j, tag)
                    break
            if pending is None:
                for tag, lvl in levels_hi:
                    if tag in traded_tags_today:
                        continue
                    recent_max = float(np.max(h[max(0, j - 2): j + 1]))
                    if recent_max > lvl + 0.10 * a_j and c[j] < lvl and c[j] < o[j]:
                        pending = (-1, recent_max, j, tag)
                        break

        # Step 2: Confirm Causal MSS within max_mss_wait bars of reclaim
        if pending is not None:
            p_dir, p_ext, p_idx, p_tag = pending
            if j - p_idx > max_mss_wait:
                pending = None
                continue
            # Invalidated if price breaks sweep extreme again
            if (p_dir == 1 and c[j] < p_ext) or (p_dir == -1 and c[j] > p_ext):
                pending = None
                continue

            body_j = abs(c[j] - o[j])
            mss_hit = False
            if p_dir == 1:
                if not np.isnan(ltf_sh[j - 1]) and c[j] > ltf_sh[j - 1] and c[j] > o[j] and body_j >= 0.30 * a_j:
                    mss_hit = True
            else:
                if not np.isnan(ltf_sl[j - 1]) and c[j] < ltf_sl[j - 1] and c[j] < o[j] and body_j >= 0.30 * a_j:
                    mss_hit = True

            if mss_hit:
                raw_sl = (p_ext - 0.30 * a_j) if p_dir == 1 else (p_ext + 0.30 * a_j + sp_price[j + 1])
                res = simulate_intraday_trade(j + 1, p_dir, raw_sl, a_j, t, o, h, l, c, sp_price, RR_TARGET)
                traded_tags_today.add(p_tag)
                pending = None
                if res is not None:
                    res["symbol"] = symbol
                    res["strategy"] = "B_LIQ_SWEEP_MSS"
                    res["ltf"] = ltf_name
                    res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                    res["meta_tag"] = p_tag
                    flat_until_idx = res.pop("exit_idx") + 1
                    trades.append(res)

    return pd.DataFrame(trades)


# ==============================================================================
# STRATEGY C: Session Breakout / Volatility Expansion (London Open / US Open)
# ==============================================================================
def run_strategy_c(symbol: str, df_ltf: pd.DataFrame, point: float, ltf_name: str, split_ratio: float = 0.65) -> pd.DataFrame:
    t = df_ltf["time"].to_numpy(dtype=np.int64)
    o = df_ltf["open"].to_numpy(dtype=np.float64)
    h = df_ltf["high"].to_numpy(dtype=np.float64)
    l = df_ltf["low"].to_numpy(dtype=np.float64)
    c = df_ltf["close"].to_numpy(dtype=np.float64)
    sp_price = clean_spread_price(df_ltf, point)
    atr_ltf = compute_atr(df_ltf, 14)
    n = len(df_ltf)
    split_time = int(t[int(n * split_ratio)])

    days = t // 86400
    mins = (t % 86400) // 60

    # Two causal Opening Range sessions:
    # LDN: build OR 07:00-07:45 UTC (420..464), trade BO 07:45-10:30 UTC (465..630)
    # US : build OR 13:00-13:45 UTC (780..824), trade BO 13:45-16:30 UTC (825..990)
    sessions_cfg = [
        ("LDN_OPEN", 420, 465, 630),
        ("US_OPEN", 780, 825, 990),
    ]

    cur_day = -1
    or_state = {}
    traded_sess_today = set()
    flat_until_idx = 20
    trades = []

    for j in range(20, n - 1):
        d_j = int(days[j])
        m_j = int(mins[j])

        if d_j != cur_day:
            cur_day = d_j
            or_state = {name: [-np.inf, np.inf, False] for name, _, _, _ in sessions_cfg}
            traded_sess_today = set()

        # Update Opening Ranges strictly causally
        for name, or_start, or_end, bo_end in sessions_cfg:
            if or_start <= m_j < or_end:
                or_state[name][0] = max(or_state[name][0], h[j])
                or_state[name][1] = min(or_state[name][1], l[j])
            elif m_j >= or_end and not or_state[name][2] and np.isfinite(or_state[name][0]):
                or_state[name][2] = True  # OR finalized!

        if j < flat_until_idx:
            continue
        a_j = atr_ltf[j]
        if np.isnan(a_j) or a_j <= 0:
            continue

        for name, or_start, or_end, bo_end in sessions_cfg:
            if name in traded_sess_today:
                continue
            if not (or_end <= m_j <= bo_end):
                continue
            or_h, or_l, finalized = or_state[name]
            if not finalized:
                continue

            or_w = or_h - or_l
            if not (0.8 * a_j <= or_w <= 4.5 * a_j):
                continue

            rng_j = max(h[j] - l[j], 1e-12)
            body_j = abs(c[j] - o[j])
            # Volatility expansion breakout bar
            if rng_j < 1.15 * a_j or (body_j / rng_j) < 0.55:
                continue

            direction = 0
            if c[j] > or_h and c[j] > o[j]:
                direction = 1
            elif c[j] < or_l and c[j] < o[j]:
                direction = -1

            if direction == 0:
                continue

            or_mid = 0.5 * (or_h + or_l)
            raw_sl = (min(l[j], or_mid) - 0.25 * a_j) if direction == 1 else \
                     (max(h[j], or_mid) + 0.25 * a_j + sp_price[j + 1])

            res = simulate_intraday_trade(j + 1, direction, raw_sl, a_j, t, o, h, l, c, sp_price, RR_TARGET)
            traded_sess_today.add(name)
            if res is not None:
                res["symbol"] = symbol
                res["strategy"] = "C_SESSION_OPEN_BO"
                res["ltf"] = ltf_name
                res["split"] = "OOS" if res["entry_time"] >= split_time else "IS"
                res["meta_tag"] = name
                flat_until_idx = res.pop("exit_idx") + 1
                trades.append(res)
            break

    return pd.DataFrame(trades)


def compute_metrics(df: pd.DataFrame) -> Dict[str, float]:
    n = len(df)
    if n == 0:
        return {
            "trades": 0, "win_rate": np.nan, "expectancy_r": np.nan,
            "total_r": 0.0, "profit_factor": np.nan, "max_dd_r": 0.0,
            "eod_close_pct": np.nan
        }
    r = df["r_mult"].to_numpy(dtype=np.float64)
    wins = r[r > 0]
    losses = r[r <= 0]
    wr = len(wins) / n
    exp = float(np.mean(r))
    tot = float(np.sum(r))
    gp = float(np.sum(wins)) if len(wins) else 0.0
    gl = float(np.abs(np.sum(losses))) if len(losses) else 0.0
    pf = gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    eod_pct = float(np.mean(df["exit_reason"] == "FORCE_CLOSE_EOD") * 100.0)
    return {
        "trades": int(n),
        "win_rate": round(wr * 100.0, 2),
        "expectancy_r": round(exp, 4),
        "total_r": round(tot, 2),
        "profit_factor": round(pf, 3),
        "max_dd_r": round(dd, 2),
        "eod_close_pct": round(eod_pct, 1),
    }


def run_causality_and_intraday_audit(symbol: str = "XAUUSDm"):
    meta = pd.read_csv(os.path.join(DATA_DIR, "symbols_meta.csv")).set_index("symbol")
    point = float(meta.loc[symbol, "point"])
    df_m15 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_M15.pkl"))
    df_h1 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_H1.pkl"))
    df_h4 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_H4.pkl"))
    df_d1 = pd.read_pickle(os.path.join(DATA_DIR, f"{symbol}_D1.pkl"))

    cut_idx = int(len(df_m15) * 0.70)
    cut_time = int(df_m15["time"].iloc[cut_idx])
    safe_t = cut_time - 86400

    df_m15_cut = df_m15.iloc[:cut_idx + 1].copy().reset_index(drop=True)
    df_h1_cut = df_h1[df_h1["time"] + 3600 <= cut_time].copy().reset_index(drop=True)
    df_h4_cut = df_h4[df_h4["time"] + 4 * 3600 <= cut_time].copy().reset_index(drop=True)
    df_d1_cut = df_d1[df_d1["time"] + 86400 <= cut_time].copy().reset_index(drop=True)

    tests = [
        ("A_HTF_RETEST_MSS",
         run_strategy_a(symbol, df_m15, df_h1, df_h4, df_d1, point, "M15"),
         run_strategy_a(symbol, df_m15_cut, df_h1_cut, df_h4_cut, df_d1_cut, point, "M15")),
        ("B_LIQ_SWEEP_MSS",
         run_strategy_b(symbol, df_m15, point, "M15"),
         run_strategy_b(symbol, df_m15_cut, point, "M15")),
        ("C_SESSION_OPEN_BO",
         run_strategy_c(symbol, df_m15, point, "M15"),
         run_strategy_c(symbol, df_m15_cut, point, "M15")),
    ]

    for name, full_df, cut_df in tests:
        # 1. Causality check
        a = full_df[full_df["exit_time"] < safe_t].reset_index(drop=True) if len(full_df) else full_df
        b = cut_df[cut_df["exit_time"] < safe_t].reset_index(drop=True) if len(cut_df) else cut_df
        assert len(a) == len(b), f"{name}: count mismatch {len(a)} vs {len(b)}"
        if len(a) > 0:
            diff = np.max(np.abs(a[["entry_price", "sl_price", "tp_price", "r_mult"]].to_numpy() -
                                 b[["entry_price", "sl_price", "tp_price", "r_mult"]].to_numpy()))
            assert diff < 1e-9, f"{name}: value mismatch {diff}"

        # 2. Intraday rollover compliance check (0 trades held across UTC day or past 21:00 UTC)
        if len(full_df) > 0:
            same_day = ((full_df["entry_time"] // 86400) == (full_df["exit_time"] // 86400)).all()
            before_rollover = (full_df["exit_utc_min"] < 21 * 60).all()
            assert same_day, f"{name}: OVERNIGHT HOLD DETECTED!"
            assert before_rollover, f"{name}: EXIT PAST 21:00 UTC DETECTED!"
        print(f"  [{name}] CAUSALITY PASSED ({len(a)} trades exact < 1e-9) | INTRADAY-ONLY PASSED (0 overnight / 0 rollover)")


if __name__ == "__main__":
    print("=== CAUSALITY & INTRADAY COMPLIANCE AUDIT (XAUUSDm M15) ===")
    run_causality_and_intraday_audit("XAUUSDm")
