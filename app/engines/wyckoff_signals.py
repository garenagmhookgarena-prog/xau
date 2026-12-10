"""Master Wyckoff + Liquidity Sweep + RSI Flip Signal Engine (Strictly Causal).

Implements OOS-validated signals from research_hub:
  - Master Wyckoff: (Spring/UTAD | RSI Div | NoSupply/NoDemand | Absorption) + RSI Flip <= 3 bars, OR LPS Pullback after SOS
  - Liquidity Sweep -> Post-Sweep Tight Accumulation -> Breakout
  - Approach V-Shape (positive) vs Compression (negative filter)
  - Standing Firm (holds_mid_3, disp_within_3) & Negative Filters (TL_SWEPT, CASCADE_2+, ST)
  - Deduplication & Cooldown Lock (same-direction cooldown + cross-TF M5/M15 merge)
  - 2-Stage Exit Plan (50% at +2xATR, 50% EMA20 Trail or BE->+4xATR)
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


def compute_rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(close)
    rsi = np.full(n, 50.0, dtype=np.float64)
    if n <= period:
        return rsi
    diff = np.diff(close, prepend=close[0])
    gain = np.where(diff > 0.0, diff, 0.0)
    loss = np.where(diff < 0.0, -diff, 0.0)
    avg_g = float(np.mean(gain[1 : period + 1]))
    avg_l = float(np.mean(loss[1 : period + 1]))
    for i in range(period + 1, n):
        avg_g = (avg_g * (period - 1) + float(gain[i])) / period
        avg_l = (avg_l * (period - 1) + float(loss[i])) / period
        if avg_l <= 1e-12:
            rsi[i] = 100.0 if avg_g > 0.0 else 50.0
        else:
            rsi[i] = 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    return rsi


def compute_ema(arr: np.ndarray, period: int = 20) -> np.ndarray:
    if len(arr) == 0:
        return np.array([], dtype=np.float64)
    alpha = 2.0 / (period + 1.0)
    out = np.empty(len(arr), dtype=np.float64)
    out[0] = float(arr[0])
    for i in range(1, len(arr)):
        out[i] = alpha * float(arr[i]) + (1.0 - alpha) * out[i - 1]
    return out


def compute_atr_series(df: pd.DataFrame, period: int = 14) -> np.ndarray:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    n = len(c)
    if n == 0:
        return np.array([], dtype=np.float64)
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    atr = np.empty(n, dtype=np.float64)
    atr[: min(period, n)] = np.mean(tr[: min(period, n)])
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
    return np.maximum(atr, 0.1)


def _h4_bos_direction(h4_df: pd.DataFrame | None) -> int:
    """Return latest causal H4 BOS direction (+1 bull, -1 bear, 0 neutral)."""
    if h4_df is None or len(h4_df) < 5:
        return 0
    h = h4_df["high"].to_numpy(dtype=np.float64)
    l = h4_df["low"].to_numpy(dtype=np.float64)
    c = h4_df["close"].to_numpy(dtype=np.float64)
    last_sw_h = np.nan
    last_sw_l = np.nan
    bos_dir = 0
    bars_since = 999
    for i in range(2, len(c)):
        if h[i - 1] > h[i - 2] and h[i - 1] > h[i]:
            last_sw_h = h[i - 1]
        if l[i - 1] < l[i - 2] and l[i - 1] < l[i]:
            last_sw_l = l[i - 1]
        if not np.isnan(last_sw_h) and c[i] > last_sw_h:
            bos_dir = 1
            bars_since = 0
            last_sw_h = np.nan
        elif not np.isnan(last_sw_l) and c[i] < last_sw_l:
            bos_dir = -1
            bars_since = 0
            last_sw_l = np.nan
        else:
            bars_since += 1
            if bars_since > 12:
                bos_dir = 0
    return bos_dir


def evaluate_zone_signals(
    df: pd.DataFrame,
    zone: dict[str, Any],
    h4_df: pd.DataFrame | None = None,
    lookback_touch_bars: int = 80,
    tl_swept: bool = False,
    cascade_count: int = 0,
) -> dict[str, Any]:
    """Evaluate Master Wyckoff + Liquidity Sweep + Standing Firm signals for one zone.

    Strictly causal: operates only on closed bars present in `df`.
    """
    empty: dict[str, Any] = {
        "has_signal": False,
        "signal_tier": "NONE",
        "signal_name": "",
        "tags": [],
        "negative_filters": [],
        "wyckoff_flags": {},
        "approach": "NORMAL",
        "exit_plan": None,
        "signal_time": 0,
    }
    if df is None or len(df) < 35:
        return empty

    t_sec = df["time"].to_numpy(dtype=np.int64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    n = len(df)

    atr_arr = compute_atr_series(df, 14)
    rsi = compute_rsi(c, 14)
    ema20 = compute_ema(c, 20)
    vol_ma = np.ones(n, dtype=np.float64)
    csum = np.cumsum(v)
    vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    zlo = float(zone["low"])
    zhi = float(zone["high"])
    mid = 0.5 * (zlo + zhi)
    is_dem = zone["type"] == "DEMAND"
    origin_t = int(zone.get("time", 0) or 0)

    # Find the entry bar of the most recent valid touch within last `lookback_touch_bars`
    start_scan = max(30, n - lookback_touch_bars)
    last_touch = -1
    for k in range(n - 1, start_scan - 1, -1):
        if int(t_sec[k]) <= origin_t:
            continue
        if l[k] <= zhi and h[k] >= zlo:
            last_touch = k
            break

    if last_touch == -1:
        return empty

    # Walk back to the start of this contiguous touch cluster (so ti is the initial touch/sweep bar)
    ti = last_touch
    while ti > start_scan and int(t_sec[ti - 1]) > origin_t and (l[ti - 1] <= zhi and h[ti - 1] >= zlo):
        ti -= 1

    # Ensure not invalidated between ti and n-1
    for m in range(ti, n):
        a_m = max(float(atr_arr[m]), 0.1)
        if (is_dem and c[m] < zlo - 0.1 * a_m) or ((not is_dem) and c[m] > zhi + 0.1 * a_m):
            return empty

    a = max(float(atr_arr[ti]), 0.1)

    # 1. Approach Type (8 bars before touch)
    approach = "NORMAL"
    if ti >= 8:
        avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
        net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
        if avg_rng <= 0.75 and net_disp < 1.5:
            approach = "COMPRESSION"
        elif net_disp >= 2.2 or avg_rng >= 1.3:
            approach = "V_SHAPE"

    # 2. Wyckoff Components
    spring = False
    if ti >= 12:
        if is_dem and ((l[ti] < np.min(l[ti - 12 : ti])) or (l[ti] < zlo)) and c[ti] >= zlo:
            spring = True
        elif (not is_dem) and ((h[ti] > np.max(h[ti - 12 : ti])) or (h[ti] > zhi)) and c[ti] <= zhi:
            spring = True

    rsi_div = False
    if ti >= 30:
        if is_dem:
            ci = ti - 2 + int(np.argmin(l[ti - 2 : ti + 1]))
            pi = (ti - 30) + int(np.argmin(l[ti - 30 : ti - 3]))
            if l[ci] <= l[pi] + 0.15 * a and rsi[ci] >= rsi[pi] + 2.0 and rsi[pi] <= 45.0:
                rsi_div = True
        else:
            ci = ti - 2 + int(np.argmax(h[ti - 2 : ti + 1]))
            pi = (ti - 30) + int(np.argmax(h[ti - 30 : ti - 3]))
            if h[ci] >= h[pi] - 0.15 * a and rsi[ci] <= rsi[pi] - 2.0 and rsi[pi] >= 55.0:
                rsi_div = True

    no_sup = False
    for k in range(ti, min(n, ti + 4)):
        if (h[k] - l[k]) <= 0.7 * a and abs(c[k] - o[k]) <= 0.35 * a and v[k] <= 0.75 * max(vol_ma[k], 1.0):
            no_sup = True
            break

    absorption = bool(v[ti] >= 1.5 * max(vol_ma[ti], 1.0) and abs(c[ti] - o[ti]) <= 0.45 * a)

    flip_bar = -1
    for k in range(ti + 1, min(n, ti + 4)):
        if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
            flip_bar = k
            break
        if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
            flip_bar = k
            break
    rsi_flip = flip_bar != -1

    # LPS (Last Point of Support/Supply) after SOS
    lps_bar = -1
    sos_bar = -1
    for s in range(ti, min(n, ti + 5)):
        bd = (c[s] - o[s]) if is_dem else (o[s] - c[s])
        oz = (c[s] > zhi) if is_dem else (c[s] < zlo)
        if bd >= 0.8 * a and oz:
            sos_bar = s
            break
    if sos_bar != -1:
        for p in range(sos_bar + 1, min(n, sos_bar + 6)):
            pul = (l[p] <= c[sos_bar] - 0.2 * a) if is_dem else (h[p] >= c[sos_bar] + 0.2 * a)
            hld = (c[p] >= mid) if is_dem else (c[p] <= mid)
            if pul and hld and v[p] < v[sos_bar]:
                lps_bar = p
                break
    lps_ok = lps_bar != -1
    master_wyckoff = ((spring or rsi_div or no_sup or absorption) and rsi_flip) or lps_ok

    # 3. Liquidity Sweep -> Accumulation -> Breakout
    sw_20 = False
    if ti >= 20:
        if is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti]):
            sw_20 = True
        elif (not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti]):
            sw_20 = True
    sw_edge = (l[ti] < zlo and c[ti] >= zlo) if is_dem else (h[ti] > zhi and c[ti] <= zhi)
    liq_sweep = sw_20 or sw_edge

    sw_accum = False
    sw_accum_brk = False
    brk_bar = -1
    if liq_sweep and ti + 4 < n:
        box_hi = float(np.max(h[ti + 1 : ti + 5]))
        box_lo = float(np.min(l[ti + 1 : ti + 5]))
        holds_mid_4 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
        if (box_hi - box_lo) / a <= 1.8 and holds_mid_4:
            sw_accum = True
            for k in range(ti + 5, min(n, ti + 11)):
                if (is_dem and c[k] > box_hi and (c[k] - o[k]) >= 0.5 * a) or ((not is_dem) and c[k] < box_lo and (o[k] - c[k]) >= 0.5 * a):
                    sw_accum_brk = True
                    brk_bar = k
                    break

    sw_fast_disp = False
    if liq_sweep:
        for k in range(ti, min(n, ti + 3)):
            bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
            if bd >= 0.8 * a:
                sw_fast_disp = True
                break

    # 4. Standing Firm & Trend Confirmation
    holds_mid_3 = (ti + 3 < n) and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4))
    disp_within_3 = any((((c[k] - o[k]) if is_dem else (o[k] - c[k])) >= 1.0 * a) for k in range(ti, min(n, ti + 4)))

    # 5. Session Sweep (NY 12-16 UTC or London 7-11 UTC sweeping Asian H/L)
    utc_hr = int((t_sec[ti] % 86400) // 3600)
    session_sweep = False
    if 7 <= utc_hr <= 16:
        day_start = int(t_sec[ti] // 86400) * 86400
        asia_mask = (t_sec >= day_start) & (t_sec < day_start + 7 * 3600)
        if np.any(asia_mask):
            a_hi = float(np.max(h[asia_mask]))
            a_lo = float(np.min(l[asia_mask]))
            if (is_dem and l[ti] < a_lo and c[ti] >= a_lo) or ((not is_dem) and h[ti] > a_hi and c[ti] <= a_hi):
                session_sweep = True

    # 6. H4 BOS Alignment
    h4_bos_dir = _h4_bos_direction(h4_df)
    h4_bos_aligned = (is_dem and h4_bos_dir == 1) or ((not is_dem) and h4_bos_dir == -1)

    # 6b. Post-Touch Squeeze -> Explode (95.7% WR / 77-85% >=4xATR in OOS!)
    squeeze_explode = False
    sq_brk_bar = -1
    if ti + 6 < n:
        holds4 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
        box_hi = float(np.max(h[ti + 1 : ti + 5]))
        box_lo = float(np.min(l[ti + 1 : ti + 5]))
        if holds4 and (box_hi - box_lo) / a <= 1.6:
            for k in range(ti + 5, min(n, ti + 12)):
                bd = (c[k] - o[k]) if is_dem else (o[k] - c[k])
                out = (c[k] > box_hi) if is_dem else (c[k] < box_lo)
                if out and bd >= 0.6 * a and v[k] >= 1.2 * max(vol_ma[k], 1.0):
                    squeeze_explode = True
                    sq_brk_bar = k
                    break

    # 6c. Time-Decay Guard: stalled < 1.0 ATR after >= 6 bars
    time_decay_stall = False
    if ti + 6 < n and not squeeze_explode and not sw_accum_brk:
        ref_px_chk = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
        max_fav6 = max((((h[k] - ref_px_chk) / a) if is_dem else ((ref_px_chk - l[k]) / a)) for k in range(ti + 1, ti + 7))
        if max_fav6 < 1.0:
            time_decay_stall = True

    # 7. Negative Filters
    neg_filters: list[str] = []
    if tl_swept:
        neg_filters.append("TL_SWEPT")
    if cascade_count >= 2:
        neg_filters.append("CASCADE_2+")
    if approach == "COMPRESSION" and not master_wyckoff:
        neg_filters.append("APPROACH_COMPRESSION")
    if time_decay_stall:
        neg_filters.append("TIME_DECAY_STALL")
    if 15 <= utc_hr <= 16:
        neg_filters.append("LONDON_FIX_15_16")
    if str(zone.get("timeframe", "")) == "M15" and len(atr_arr) >= 50:
        med_atr = float(np.median(atr_arr[-100:]))
        if a > 1.25 * med_atr:
            neg_filters.append("M15_HIGH_VOL")

    # 8. Assemble Tags & Tier
    tags: list[str] = []
    if spring:
        tags.append("WK_SPRING" if is_dem else "WK_UTAD")
    if rsi_div:
        tags.append("RSI_DIV")
    if no_sup:
        tags.append("WK_NOSUP" if is_dem else "WK_NODEM")
    if absorption:
        tags.append("WK_ABSORB")
    if rsi_flip:
        tags.append("RSI_FLIP")
    if lps_ok:
        tags.append("WK_LPS" if is_dem else "WK_LPSY")
    if sw_accum_brk:
        tags.append("SWEEP_ACCUM_BRK")
    elif squeeze_explode:
        tags.append("SQUEEZE_EXPLODE")
    elif sw_accum:
        tags.append("SWEEP_ACCUM")
    elif sw_fast_disp:
        tags.append("SWEEP_FAST_DISP")
    if holds_mid_3:
        tags.append("HOLDS_MID_3")
    if disp_within_3:
        tags.append("DISP_1ATR")
    if approach == "V_SHAPE":
        tags.append("V_SHAPE")
    if h4_bos_aligned:
        tags.append("H4_BOS_ALIGNED")
    if session_sweep:
        tags.append("SESSION_SWEEP")

    has_signal = master_wyckoff or sw_accum or sw_fast_disp or squeeze_explode
    tier = "NONE"
    sig_name = ""
    if sw_accum_brk or squeeze_explode or (master_wyckoff and (approach == "V_SHAPE" or h4_bos_aligned or session_sweep)):
        tier = "A+ (SNIPER)"
        sig_name = "SWEEP_ACCUM_BRK" if sw_accum_brk else ("SQUEEZE_EXPLODE" if squeeze_explode else "MASTER_WYCKOFF_CONFLUENCE")
    elif master_wyckoff or sw_accum or sw_fast_disp:
        tier = "A (MASTER_WK)"
        sig_name = "WK_LPS" if lps_ok else ("MASTER_WYCKOFF" if master_wyckoff else ("SWEEP_ACCUM" if sw_accum else "SWEEP_DISP"))
    elif spring or liq_sweep or holds_mid_3:
        tier = "B (WATCH)"
        sig_name = "WATCH_SPRING_OR_HOLD"

    # Trigger timestamp (latest confirmation bar)
    trig_idx = max([idx for idx in (ti, flip_bar, lps_bar, brk_bar, sq_brk_bar) if idx >= 0])
    ref_px = float(np.clip(l[ti] if is_dem else h[ti], zlo, zhi))
    sl_px = (min(zlo - 0.1 * a, ref_px - 1.0 * a) if is_dem else max(zhi + 0.1 * a, ref_px + 1.0 * a))
    tp1_px = (ref_px + 2.0 * a) if is_dem else (ref_px - 2.0 * a)
    tp2_px = (ref_px + 4.0 * a) if is_dem else (ref_px - 4.0 * a)

    exit_plan = {
        "split_tp1_pct": 50,
        "tp1_price": round(tp1_px, 3),
        "tp2_target_4atr": round(tp2_px, 3),
        "sl_price": round(sl_px, 3),
        "trail_mode": "BE_TO_4ATR" if approach == "V_SHAPE" else "EMA20_TRAIL",
        "ema20_level": round(float(ema20[-1]), 3),
        "atr": round(a, 3),
    }

    return {
        "has_signal": bool(has_signal),
        "signal_tier": tier,
        "signal_name": sig_name,
        "tags": tags,
        "negative_filters": neg_filters,
        "wyckoff_flags": {
            "spring": bool(spring),
            "rsi_div": bool(rsi_div),
            "no_supply_demand": bool(no_sup),
            "absorption": bool(absorption),
            "rsi_flip": bool(rsi_flip),
            "lps": bool(lps_ok),
            "master_wyckoff": bool(master_wyckoff),
            "liq_sweep": bool(liq_sweep),
            "sweep_accum": bool(sw_accum),
            "sweep_accum_breakout": bool(sw_accum_brk),
            "sweep_fast_disp": bool(sw_fast_disp),
            "holds_mid_3": bool(holds_mid_3),
            "disp_within_3": bool(disp_within_3),
            "h4_bos_aligned": bool(h4_bos_aligned),
            "session_sweep": bool(session_sweep),
            "squeeze_explode": bool(squeeze_explode),
            "time_decay_stall": bool(time_decay_stall),
        },
        "approach": approach,
        "exit_plan": exit_plan,
        "signal_time": int(t_sec[trig_idx]),
        "touch_idx": int(ti),
    }


def deduplicate_signals(
    signals: list[dict[str, Any]],
    cooldown_sec: int = 900,
) -> list[dict[str, Any]]:
    """Apply the 3 research-backed anti-duplication rules:
    1. Only active signals (has_signal=True)
    2. Cross-TF priority within +-cooldown_sec (M15 absorbs M5 as MTF Confluence)
    3. Same-direction cooldown lock within cooldown_sec
    """
    active = [s for s in signals if s.get("has_signal")]
    # Sort by TF priority (M15 > H1 > H4 > M5), then tier, then latest time
    tf_prio = {"M15": 4, "H1": 3, "H4": 2, "M5": 1}
    tier_prio = {"A+ (SNIPER)": 3, "A (MASTER_WK)": 2, "B (WATCH)": 1, "NONE": 0}
    active.sort(
        key=lambda s: (
            tier_prio.get(s.get("signal_tier", "NONE"), 0),
            tf_prio.get(s.get("timeframe", "M5"), 0),
            int(s.get("signal_time", 0)),
        ),
        reverse=True,
    )

    kept: list[dict[str, Any]] = []
    for sig in active:
        st = int(sig.get("signal_time", 0))
        stype = sig.get("type", "")
        merged = False
        for k in kept:
            if k.get("type") == stype and abs(int(k.get("signal_time", 0)) - st) <= cooldown_sec:
                # Merge tags/MTF confluence into higher-priority signal
                if sig.get("timeframe") != k.get("timeframe"):
                    k["mtf_confluence"] = True
                    if "MTF_CONFIRMED" not in k["tags"]:
                        k["tags"].append("MTF_CONFIRMED")
                merged = True
                break
        if not merged:
            kept.append(sig)
    return kept


def scan_chart_signals(
    df: pd.DataFrame,
    cooldown_bars: int = 6,
    max_signals: int = 50,
) -> list[dict[str, Any]]:
    """Scan historical chart bars causally to display past Master Wyckoff & Sweep signals."""
    if df is None or len(df) < 40:
        return []

    t_sec = df["time"].to_numpy(dtype=np.int64)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    n = len(df)

    atr_arr = compute_atr_series(df, 14)
    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(n, dtype=np.float64)
    csum = np.cumsum(v)
    vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    out: list[dict[str, Any]] = []
    last_buy_bar = -999
    last_sell_bar = -999

    for ti in range(30, n - 3):
        a = max(float(atr_arr[ti]), 0.1)
        # Check bullish & bearish sweeps / springs at bar ti
        sw_low = float(np.min(l[ti - 20 : ti]))
        sw_high = float(np.max(h[ti - 20 : ti]))

        for is_dem in (True, False):
            if is_dem and (ti - last_buy_bar < cooldown_bars):
                continue
            if (not is_dem) and (ti - last_sell_bar < cooldown_bars):
                continue

            spring = (l[ti] < sw_low and c[ti] >= sw_low) if is_dem else (h[ti] > sw_high and c[ti] <= sw_high)
            # Check RSI divergence
            rsi_div = False
            if is_dem:
                pi = (ti - 24) + int(np.argmin(l[ti - 24 : ti - 2]))
                if l[ti] <= l[pi] + 0.15 * a and rsi[ti] >= rsi[pi] + 2.0 and rsi[pi] <= 45.0:
                    rsi_div = True
            else:
                pi = (ti - 24) + int(np.argmax(h[ti - 24 : ti - 2]))
                if h[ti] >= h[pi] - 0.15 * a and rsi[ti] <= rsi[pi] - 2.0 and rsi[pi] >= 55.0:
                    rsi_div = True

            if not (spring or rsi_div):
                continue

            # Approach V-Shape check
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
            vshape = (net_disp >= 2.2 or avg_rng >= 1.3)

            # Check RSI Flip within 1..3 bars after ti
            flip_bar = -1
            for k in range(ti + 1, min(n, ti + 4)):
                if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
                    flip_bar = k
                    break
                if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
                    flip_bar = k
                    break

            # Check Sweep -> Accum -> Breakout (4-bar tight box after sweep, then breakout)
            brk_bar = -1
            if spring and ti + 6 < n:
                box_hi = float(np.max(h[ti + 1 : ti + 5]))
                box_lo = float(np.min(l[ti + 1 : ti + 5]))
                if (box_hi - box_lo) / a <= 1.8:
                    for k in range(ti + 5, min(n, ti + 11)):
                        if (is_dem and c[k] > box_hi and (c[k] - o[k]) >= 0.5 * a) or (
                            (not is_dem) and c[k] < box_lo and (o[k] - c[k]) >= 0.5 * a
                        ):
                            brk_bar = k
                            break

            if brk_bar == -1 and flip_bar == -1:
                continue

            trig_idx = brk_bar if brk_bar != -1 else flip_bar
            tier = "A+ (SNIPER)" if (brk_bar != -1 or vshape) else "A (MASTER_WK)"
            sig_name = "SWEEP_ACCUM_BRK" if brk_bar != -1 else ("V_WK_FLIP" if vshape else "MASTER_WK")
            out.append({
                "has_signal": True,
                "type": "DEMAND" if is_dem else "SUPPLY",
                "signal_tier": tier,
                "signal_name": sig_name,
                "signal_time": int(t_sec[trig_idx]),
                "price": round(float(l[trig_idx] if is_dem else h[trig_idx]), 3),
            })
            if is_dem:
                last_buy_bar = trig_idx
            else:
                last_sell_bar = trig_idx

    return out[-max_signals:]
