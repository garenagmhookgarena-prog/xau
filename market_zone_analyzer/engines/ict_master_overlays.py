"""ICT Master Suite Overlays (Causal, Closed-Bar Only, Zone-Only Context):
Ports Key Levels (PDH/PDL, PWH/PWL, True Day Open, 08:30/09:30, ADR),
Dealing Range + OTE (62-79%), and Wyckoff Price Cycle (Accumulation/Markup/Distribution/Markdown)
with bug fixes for na-initialization, timezone conversion, and Wyckoff state transitions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from engines.order_flow import compute_atr


def _safe_tz(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo("America/New_York")


def _extract_swing_extremes(
    df: pd.DataFrame,
    atr: np.ndarray,
    conf_n: int = 2,
    depth_mult: float = 1.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Pullback-confirmed swing highs/lows + trailing dealing range (no lookahead)."""
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    n = len(df)
    if n < 5:
        return [], [], {"valid": False}

    zz_dir = 0
    zz_hi = float(h[0])
    zz_hi_i = 0
    zz_lo = float(l[0])
    zz_lo_i = 0
    bear_run = 0
    bull_run = 0

    swing_highs: list[dict[str, Any]] = []
    swing_lows: list[dict[str, Any]] = []

    sw_hi = None
    sw_hi_i = None
    sw_hi_x = True
    sw_lo = None
    sw_lo_i = None
    sw_lo_x = True
    sw_trend = 0

    tr_hi = None
    tr_lo = None
    tr_hi_i = None
    tr_lo_i = None

    for i in range(n):
        bear_run = bear_run + 1 if c[i] < o[i] else 0
        bull_run = bull_run + 1 if c[i] > o[i] else 0

        if zz_dir != -1 and h[i] >= zz_hi:
            zz_hi = float(h[i])
            zz_hi_i = i
        if zz_dir != 1 and l[i] <= zz_lo:
            zz_lo = float(l[i])
            zz_lo_i = i

        a = max(float(atr[i]), 1e-6)
        depth_up = (zz_hi - c[i]) >= a * depth_mult
        depth_dn = (c[i] - zz_lo) >= a * depth_mult

        ph = None
        ph_i = None
        pl = None
        pl_i = None
        if zz_dir != -1 and bear_run >= conf_n and depth_up and zz_hi_i < i:
            ph = zz_hi
            ph_i = zz_hi_i
            zz_dir = -1
            zz_lo = float(l[i])
            zz_lo_i = i
            swing_highs.append({"idx": ph_i, "confirm_idx": i, "time": int(t[ph_i]), "price": round(ph, 3)})
        elif zz_dir != 1 and bull_run >= conf_n and depth_dn and zz_lo_i < i:
            pl = zz_lo
            pl_i = zz_lo_i
            zz_dir = 1
            zz_hi = float(h[i])
            zz_hi_i = i
            swing_lows.append({"idx": pl_i, "confirm_idx": i, "time": int(t[pl_i]), "price": round(pl, 3)})

        if ph is not None:
            sw_hi, sw_hi_i, sw_hi_x = ph, ph_i, False
        if pl is not None:
            sw_lo, sw_lo_i, sw_lo_x = pl, pl_i, False

        sw_bb = sw_bc = sw_sb = sw_sc = False
        if sw_hi is not None and not sw_hi_x and c[i] > sw_hi:
            sw_hi_x = True
            if sw_trend == -1:
                sw_bc = True
            else:
                sw_bb = True
            sw_trend = 1
        if sw_lo is not None and not sw_lo_x and c[i] < sw_lo:
            sw_lo_x = True
            if sw_trend == 1:
                sw_sc = True
            else:
                sw_sb = True
            sw_trend = -1

        if tr_hi is None and sw_hi is not None and sw_lo is not None:
            tr_hi, tr_lo, tr_hi_i, tr_lo_i = sw_hi, sw_lo, sw_hi_i, sw_lo_i
        if sw_bb or sw_bc:
            if sw_lo is not None:
                tr_lo, tr_lo_i = sw_lo, sw_lo_i
            tr_hi, tr_hi_i = float(h[i]), i
        elif sw_sb or sw_sc:
            if sw_hi is not None:
                tr_hi, tr_hi_i = sw_hi, sw_hi_i
            tr_lo, tr_lo_i = float(l[i]), i
        elif sw_trend == 1 and tr_hi is not None and h[i] > tr_hi:
            tr_hi, tr_hi_i = float(h[i]), i
        elif sw_trend == -1 and tr_lo is not None and l[i] < tr_lo:
            tr_lo, tr_lo_i = float(l[i]), i

    if tr_hi is None or tr_lo is None or tr_hi <= tr_lo or tr_hi_i is None or tr_lo_i is None:
        return swing_highs, swing_lows, {"valid": False}

    rng = tr_hi - tr_lo
    leg_up = tr_hi_i > tr_lo_i
    last_c = float(c[-1])
    eq_50 = 0.5 * (tr_hi + tr_lo)
    pd_pct = round(100.0 * (last_c - tr_lo) / rng, 1)
    ote_a = tr_hi - rng * 0.62 if leg_up else tr_lo + rng * 0.62
    ote_b = tr_hi - rng * 0.79 if leg_up else tr_lo + rng * 0.79
    ote_705 = tr_hi - rng * 0.705 if leg_up else tr_lo + rng * 0.705
    dr = {
        "valid": True,
        "high": round(tr_hi, 3),
        "low": round(tr_lo, 3),
        "eq_50": round(eq_50, 3),
        "pd_pct": pd_pct,
        "zone": "PREMIUM" if last_c > eq_50 else "DISCOUNT",
        "leg_up": bool(leg_up),
        "start_time": int(t[min(tr_hi_i, tr_lo_i)]),
        "ote_top": round(max(ote_a, ote_b), 3),
        "ote_bot": round(min(ote_a, ote_b), 3),
        "ote_705": round(ote_705, 3),
        "ext_27": round(tr_hi + rng * 0.27 if leg_up else tr_lo - rng * 0.27, 3),
        "ext_62": round(tr_hi + rng * 0.62 if leg_up else tr_lo - rng * 0.62, 3),
    }
    return swing_highs, swing_lows, dr


def compute_key_levels(
    bars_df: pd.DataFrame,
    daily_df: pd.DataFrame | None = None,
    weekly_df: pd.DataFrame | None = None,
    tz_name: str = "America/New_York",
    adr_len: int = 14,
) -> dict[str, Any]:
    """Compute PDH/PDL, PD50, PWH/PWL, True Day Open (00:00), 08:30, 09:30, and ADR levels."""
    if bars_df is None or bars_df.empty:
        return {}
    tz = _safe_tz(tz_name)
    ts_arr = bars_df["time"].to_numpy(dtype=np.int64)
    opens = bars_df["open"].to_numpy(dtype=np.float64)
    highs = bars_df["high"].to_numpy(dtype=np.float64)
    lows = bars_df["low"].to_numpy(dtype=np.float64)

    # Intraday session opens + NY-day high/low (with bug-fixed initialization on first bar)
    mid_open = None
    open_0830 = None
    open_0930 = None
    ny_h = float(highs[0])
    ny_l = float(lows[0])
    prev_day_key = None
    prev_hm = -1

    for i in range(len(bars_df)):
        dt_loc = datetime.fromtimestamp(int(ts_arr[i]), tz=timezone.utc).astimezone(tz)
        dkey = (dt_loc.year, dt_loc.month, dt_loc.day)
        hm = dt_loc.hour * 60 + dt_loc.minute
        if dkey != prev_day_key:
            prev_day_key = dkey
            mid_open = float(opens[i])
            ny_h = float(highs[i])
            ny_l = float(lows[i])
            open_0830 = None
            open_0930 = None
            prev_hm = hm
            if hm >= 8 * 60 + 30:
                open_0830 = float(opens[i])
            if hm >= 9 * 60 + 30:
                open_0930 = float(opens[i])
        else:
            ny_h = max(ny_h, float(highs[i]))
            ny_l = min(ny_l, float(lows[i]))
            if prev_hm < 8 * 60 + 30 <= hm and open_0830 is None:
                open_0830 = float(opens[i])
            if prev_hm < 9 * 60 + 30 <= hm and open_0930 is None:
                open_0930 = float(opens[i])
            prev_hm = hm

    out: dict[str, Any] = {
        "tz": tz_name,
        "true_day_open": round(mid_open, 3) if mid_open is not None else None,
        "open_0830": round(open_0830, 3) if open_0830 is not None else None,
        "open_0930": round(open_0930, 3) if open_0930 is not None else None,
        "ny_high": round(ny_h, 3),
        "ny_low": round(ny_l, 3),
    }

    # Previous Day & ADR from daily_df (closed daily bars)
    if daily_df is not None and len(daily_df) >= 2:
        d_closed = daily_df.sort_values("time").iloc[:-1].reset_index(drop=True)
        if not d_closed.empty:
            pdh = float(d_closed["high"].iloc[-1])
            pdl = float(d_closed["low"].iloc[-1])
            out["pdh"] = round(pdh, 3)
            out["pdl"] = round(pdl, 3)
            out["pd_eq"] = round(0.5 * (pdh + pdl), 3)
            tail_d = d_closed.tail(max(1, adr_len))
            adr = float((tail_d["high"] - tail_d["low"]).mean())
            out["adr"] = round(adr, 3)
            out["adr_high"] = round(ny_l + adr, 3)
            out["adr_low"] = round(ny_h - adr, 3)

    if weekly_df is not None and len(weekly_df) >= 2:
        w_closed = weekly_df.sort_values("time").iloc[:-1].reset_index(drop=True)
        if not w_closed.empty:
            out["pwh"] = round(float(w_closed["high"].iloc[-1]), 3)
            out["pwl"] = round(float(w_closed["low"].iloc[-1]), 3)

    return out


def compute_wyckoff_cycle(
    bars_df: pd.DataFrame,
    atr: np.ndarray,
    swing_highs: list[dict[str, Any]],
    swing_lows: list[dict[str, Any]],
    leg_mult: float = 3.0,
    min_range_mult: float = 1.5,
    fail_break_mult: float = 1.0,
) -> dict[str, Any]:
    """Swing-based Wyckoff Price Cycle (Accumulation/Markup/Distribution/Markdown, Phases A-E)."""
    n = len(bars_df)
    if n < 20:
        return {"cycle": "No range", "state": 0, "phase": 0, "events": []}

    c = bars_df["close"].to_numpy(dtype=np.float64)
    h = bars_df["high"].to_numpy(dtype=np.float64)
    l = bars_df["low"].to_numpy(dtype=np.float64)
    t = bars_df["time"].to_numpy(dtype=np.int64)

    ph_by_confirm: dict[int, dict[str, Any]] = {s["confirm_idx"]: s for s in swing_highs}
    pl_by_confirm: dict[int, dict[str, Any]] = {s["confirm_idx"]: s for s in swing_lows}

    wy_h1 = wy_h2 = wy_l1 = wy_l2 = None
    wy_cand = 0
    wy_cand_p = 0.0
    wy_cand_i = 0

    wy_state = 0
    wy_phase = 0
    wy_hi = None
    wy_lo = None
    wy_start_time = None
    wy_st = wy_spr = wy_test = wy_lps = False
    wy_spr_p = 0.0
    events: list[dict[str, Any]] = []

    def _ev(time_val: int, price: float, tag: str, bull: bool) -> None:
        events.append({"time": int(time_val), "price": round(float(price), 3), "tag": tag, "bull": bull})

    for i in range(n):
        a = max(float(atr[i]), 1e-6)
        if wy_state == 1 and wy_hi is not None and wy_lo is not None:
            if c[i] > wy_hi:
                wy_state, wy_phase, wy_lps = 2, 4, False
                _ev(t[i], l[i], "SOS", True)
            elif c[i] < wy_lo - a * fail_break_mult:
                wy_state, wy_phase = -2, 0
                _ev(t[i], h[i], "Fail", False)
            elif not wy_spr and l[i] < wy_lo and c[i] >= wy_lo:
                wy_spr, wy_spr_p = True, float(l[i])
                wy_phase = max(wy_phase, 3)
                _ev(t[i], l[i], "Shakeout" if l[i] < wy_lo - a * 0.8 else "Spring", True)
        elif wy_state == -1 and wy_hi is not None and wy_lo is not None:
            if c[i] < wy_lo:
                wy_state, wy_phase, wy_lps = -2, 4, False
                _ev(t[i], h[i], "SOW", False)
            elif c[i] > wy_hi + a * fail_break_mult:
                wy_state, wy_phase = 2, 0
                _ev(t[i], l[i], "Fail", True)
            elif not wy_spr and h[i] > wy_hi and c[i] <= wy_hi:
                wy_spr, wy_spr_p = True, float(h[i])
                wy_phase = max(wy_phase, 3)
                _ev(t[i], h[i], "UTAD" if wy_st else "UT", False)
        elif wy_state == 2 and wy_phase == 4 and wy_hi is not None and wy_lo is not None and c[i] > wy_hi + (wy_hi - wy_lo) * 0.5:
            wy_phase = 5
        elif wy_state == -2 and wy_phase == 4 and wy_hi is not None and wy_lo is not None and c[i] < wy_lo - (wy_hi - wy_lo) * 0.5:
            wy_phase = 5

        if wy_cand != 0 and (i - wy_cand_i) > 300:
            wy_cand = 0

        if i in pl_by_confirm:
            sw = pl_by_confirm[i]
            sw_l, sw_li = float(sw["price"]), int(sw["idx"])
            if wy_state == 1 and wy_hi is not None and wy_lo is not None:
                if not wy_spr and not wy_st and wy_lo <= sw_l <= wy_lo + (wy_hi - wy_lo) * 0.25:
                    wy_st = True
                    _ev(sw["time"], sw_l, "ST", True)
                elif wy_spr and not wy_test and sw_l > wy_spr_p:
                    wy_test = True
                    _ev(sw["time"], sw_l, "Test", True)
            elif wy_state == 2 and wy_phase == 4 and not wy_lps and wy_hi is not None and sw_l > wy_hi:
                wy_lps, wy_phase = True, 5
                _ev(sw["time"], sw_l, "LPS", True)

            if wy_cand == -1 and sw_li > wy_cand_i and wy_state in (0, 2) and (wy_cand_p - sw_l) >= a * min_range_mult:
                wy_state, wy_phase = -1, 2
                wy_hi, wy_lo = wy_cand_p, sw_l
                wy_start_time = int(t[wy_cand_i])
                wy_st = wy_spr = wy_test = wy_lps = False
                _ev(t[wy_cand_i], wy_cand_p, "BC", False)
                _ev(sw["time"], sw_l, "AR", True)
                wy_cand = 0

            if wy_state in (0, -2):
                if wy_cand == 1:
                    if sw_l < wy_cand_p:
                        wy_cand_p, wy_cand_i = sw_l, sw_li
                elif wy_cand == 0 and wy_l1 is not None and wy_h1 is not None and wy_h2 is not None and sw_l < wy_l1 and wy_h1 < wy_h2 and (wy_h1 - sw_l) >= a * leg_mult:
                    wy_cand, wy_cand_p, wy_cand_i = 1, sw_l, sw_li

            wy_l2, wy_l1 = wy_l1, sw_l

        if i in ph_by_confirm:
            sw = ph_by_confirm[i]
            sw_h, sw_hi = float(sw["price"]), int(sw["idx"])
            if wy_state == -1 and wy_hi is not None and wy_lo is not None:
                if not wy_spr and not wy_st and wy_hi >= sw_h >= wy_hi - (wy_hi - wy_lo) * 0.25:
                    wy_st = True
                    _ev(sw["time"], sw_h, "ST", False)
                elif wy_spr and not wy_test and sw_h < wy_spr_p:
                    wy_test = True
                    _ev(sw["time"], sw_h, "Test", False)
            elif wy_state == -2 and wy_phase == 4 and not wy_lps and wy_lo is not None and sw_h < wy_lo:
                wy_lps, wy_phase = True, 5
                _ev(sw["time"], sw_h, "LPSY", False)

            if wy_cand == 1 and sw_hi > wy_cand_i and wy_state in (0, -2) and (sw_h - wy_cand_p) >= a * min_range_mult:
                wy_state, wy_phase = 1, 2
                wy_hi, wy_lo = sw_h, wy_cand_p
                wy_start_time = int(t[wy_cand_i])
                wy_st = wy_spr = wy_test = wy_lps = False
                _ev(t[wy_cand_i], wy_cand_p, "SC", True)
                _ev(sw["time"], sw_h, "AR", False)
                wy_cand = 0

            if wy_state in (0, 2):
                if wy_cand == -1:
                    if sw_h > wy_cand_p:
                        wy_cand_p, wy_cand_i = sw_h, sw_hi
                elif wy_cand == 0 and wy_h1 is not None and wy_l1 is not None and wy_l2 is not None and sw_h > wy_h1 and wy_l1 > wy_l2 and (sw_h - wy_l1) >= a * leg_mult:
                    wy_cand, wy_cand_p, wy_cand_i = -1, sw_h, sw_hi

            wy_h2, wy_h1 = wy_h1, sw_h

    phase_map = {1: "A", 2: "B", 3: "C", 4: "D", 5: "E"}
    ph_txt = f" · Phase {phase_map[wy_phase]}" if wy_phase in phase_map else ""
    state_map = {
        1: "Accumulation",
        2: "Markup",
        -1: "Distribution",
        -2: "Markdown",
    }
    cycle_txt = state_map.get(wy_state, "No range") + (ph_txt if wy_state != 0 else "")
    return {
        "cycle": cycle_txt,
        "state": wy_state,
        "phase": wy_phase,
        "range_high": round(wy_hi, 3) if wy_hi is not None else None,
        "range_low": round(wy_lo, 3) if wy_lo is not None else None,
        "start_time": wy_start_time,
        "events": events[-16:],
    }


def compute_fvg_ifvg(
    bars_df: pd.DataFrame,
    atr: np.ndarray,
    min_atr: float = 0.25,
    max_active: int = 10,
    shrink: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Causal FVG & Inversion FVG (IFVG) detector with shrink-on-fill."""
    n = len(bars_df)
    if n < 5:
        return [], []
    h = bars_df["high"].to_numpy(dtype=np.float64)
    l = bars_df["low"].to_numpy(dtype=np.float64)
    c = bars_df["close"].to_numpy(dtype=np.float64)
    t = bars_df["time"].to_numpy(dtype=np.int64)

    active: list[dict[str, Any]] = []
    scan_start = max(2, n - 350)
    for i in range(scan_start, n):
        a = max(float(atr[i]), 1e-6)
        # Update existing FVGs / IFVGs first (causal)
        for g in active:
            if not g["inv"]:
                filled = (c[i] < g["o_bot"]) if g["bull"] else (c[i] > g["o_top"])
                if filled:
                    g["inv"] = True
                    g["bull"] = not g["bull"]
                    g["top"] = g["o_top"]
                    g["bot"] = g["o_bot"]
                elif shrink:
                    if g["bull"] and l[i] < g["top"]:
                        g["top"] = max(float(l[i]), g["bot"])
                    elif (not g["bull"]) and h[i] > g["bot"]:
                        g["bot"] = min(float(h[i]), g["top"])
            else:
                dead = (c[i] < g["o_bot"]) if g["bull"] else (c[i] > g["o_top"])
                if dead:
                    g["dead"] = True
        active = [g for g in active if not g.get("dead")]

        # Detect new FVG at bar i (using i-2, i-1, i)
        bull_gap = float(l[i] - h[i - 2])
        bear_gap = float(l[i - 2] - h[i])
        if l[i] > h[i - 2] and c[i - 1] > h[i - 2] and bull_gap >= a * min_atr:
            top, bot = float(l[i]), float(h[i - 2])
            if not any(g["bull"] and not g["inv"] and min(top, g["top"]) > max(bot, g["bot"]) for g in active):
                active.append({"top": round(top, 3), "bot": round(bot, 3), "o_top": top, "o_bot": bot, "start_time": int(t[i - 2]), "bull": True, "inv": False})
        elif h[i] < l[i - 2] and c[i - 1] < l[i - 2] and bear_gap >= a * min_atr:
            top, bot = float(l[i - 2]), float(h[i])
            if not any((not g["bull"]) and not g["inv"] and min(top, g["top"]) > max(bot, g["bot"]) for g in active):
                active.append({"top": round(top, 3), "bot": round(bot, 3), "o_top": top, "o_bot": bot, "start_time": int(t[i - 2]), "bull": False, "inv": False})

        if len(active) > max_active * 2:
            active = active[-max_active * 2 :]

    fvgs = [{"top": round(g["top"], 3), "bot": round(g["bot"], 3), "start_time": g["start_time"], "bull": g["bull"]} for g in active if not g["inv"]][-max_active:]
    ifvgs = [{"top": round(g["top"], 3), "bot": round(g["bot"], 3), "start_time": g["start_time"], "bull": g["bull"]} for g in active if g["inv"]][-max_active:]
    return fvgs, ifvgs


def compute_ict_obs(
    bars_df: pd.DataFrame,
    swing_highs: list[dict[str, Any]],
    swing_lows: list[dict[str, Any]],
    min_score: float = 65.0,
    int_len: int = 5,
    max_per_side: int = 8,
) -> list[dict[str, Any]]:
    """Causal Event-Driven Order Block Engine (Swing OB + Internal iOB, S/A/B/C, Mitigation %)."""
    n = len(bars_df)
    if n < 30:
        return []
    o = bars_df["open"].to_numpy(dtype=np.float64)
    h = bars_df["high"].to_numpy(dtype=np.float64)
    l = bars_df["low"].to_numpy(dtype=np.float64)
    c = bars_df["close"].to_numpy(dtype=np.float64)
    t = bars_df["time"].to_numpy(dtype=np.int64)
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-6)
    med_body = pd.Series(body).rolling(20, min_periods=5).median().to_numpy(dtype=np.float64)
    med_rng = pd.Series(rng).rolling(20, min_periods=5).median().to_numpy(dtype=np.float64)

    ph_map = {s["confirm_idx"]: s for s in swing_highs}
    pl_map = {s["confirm_idx"]: s for s in swing_lows}

    sw_hi = sw_lo = None
    sw_hi_i = sw_lo_i = 0
    sw_hi_x = sw_lo_x = True
    sw_trend = 0

    in_hi = in_lo = None
    in_hi_i = in_lo_i = 0
    in_hi_x = in_lo_x = True
    in_trend = 0

    active: list[dict[str, Any]] = []

    def _try_make_ob(bull: bool, from_idx: int, i: int, is_int: bool, choch: bool, brk_px: float) -> None:
        mb = max(float(med_body[i]) if not np.isnan(med_body[i]) else 0.5, 1e-6)
        mr = max(float(med_rng[i]) if not np.isnan(med_rng[i]) else 1.0, 1e-6)
        span = min(i - from_idx, 50)
        if span < 1:
            return
        leg_hi = float(np.max(h[i - span : i + 1]))
        leg_lo = float(np.min(l[i - span : i + 1]))
        leg_r = max(leg_hi - leg_lo, 1e-6)

        best_q = -1.0
        best_ob = None
        for k in range(1, span + 1):
            idx = i - k
            opp = (c[idx] < o[idx]) if bull else (c[idx] > o[idx])
            if not opp:
                continue
            top = float(o[idx]) if bull else float(h[idx])
            bot = float(l[idx]) if bull else float(o[idx])
            if top - bot < 1e-6:
                top, bot = float(h[idx]), float(l[idx])
            zh = max(top - bot, 1e-6)
            if zh > mr * 3.0:
                continue

            # Impulse metrics from idx+1 .. i
            imp_b = body[idx + 1 : i + 1]
            imp_r = rng[idx + 1 : i + 1]
            max_b = float(np.max(imp_b)) if len(imp_b) else 0.0
            path = float(np.sum(imp_r))
            net = float(c[i] - o[idx + 1]) if bull else float(o[idx + 1] - c[i])
            eff = max(0.0, min(1.0, net / max(path, 1e-6)))
            dist_n = ((c[i] - brk_px) if bull else (brk_px - c[i])) / mb
            has_fvg = any(
                (l[j] > h[j - 2] if bull else l[j - 2] > h[j])
                for j in range(idx + 2, i + 1)
            )
            s_brk = 10.0 * max(0.0, min(1.0, dist_n)) + (7.0 if choch else 4.0) + (2.0 if is_int else 5.0) + 3.0 * min(1.0, (body[i] / rng[i]) / 0.6)
            s_dsp = 10.0 * max(0.0, min(1.0, (max_b / mb - 1.0) / 2.0)) + 8.0 * min(1.0, eff / 0.7) + 4.0
            s_fvg = 10.0 if has_fvg else 0.0
            ext_p = (1.0 - (bot - leg_lo) / leg_r) if bull else (1.0 - (leg_hi - top) / leg_r)
            s_org = 3.0 + 4.0 * max(0.0, min(1.0, ext_p)) + 3.0 * min(1.0, (body[idx] / rng[idx]) / 0.6)
            pos = ((top + bot) * 0.5 - leg_lo) / leg_r
            s_pd = (5.0 if pos <= 0.5 else 2.0) if bull else (5.0 if pos >= 0.5 else 2.0)
            s_wid = 5.0 * max(0.0, min(1.0, (4.0 - zh / mr) / 2.5))
            q = min(100.0, s_brk + s_dsp + s_fvg + s_org + s_pd + s_wid + 4.0)
            if q > best_q:
                best_q = q
                best_ob = (top, bot, idx, has_fvg)

        if best_ob is not None and best_q >= min_score:
            top, bot, idx, has_fvg = best_ob
            if any(x["bull"] == bull and x["origin_idx"] == idx for x in active):
                return
            gr = "S" if best_q >= 90 else ("A" if best_q >= 80 else ("B" if best_q >= 70 else "C"))
            active.append({
                "top": round(top, 3),
                "bot": round(bot, 3),
                "origin_idx": int(idx),
                "start_time": int(t[idx]),
                "bull": bool(bull),
                "is_int": bool(is_int),
                "score": round(float(best_q), 0),
                "grade": gr,
                "touches": 0,
                "mit_pct": 0.0,
                "inside": False,
                "has_fvg": bool(has_fvg),
            })

    for i in range(max(20, int_len * 2), n):
        # Update existing OBs first
        for ob in active:
            inside = bool(l[i] <= ob["top"] and h[i] >= ob["bot"])
            if inside and not ob["inside"]:
                ob["touches"] += 1
            ob["inside"] = inside
            if inside:
                zh = max(ob["top"] - ob["bot"], 1e-6)
                pen = max(0.0, min(1.0, ((ob["top"] - l[i]) / zh) if ob["bull"] else ((h[i] - ob["bot"]) / zh))) * 100.0
                if pen > ob["mit_pct"]:
                    ob["mit_pct"] = round(pen, 0)
            inv = (c[i] < ob["bot"]) if ob["bull"] else (c[i] > ob["top"])
            if inv or (i - ob["origin_idx"]) > 800:
                ob["dead"] = True
        active = [ob for ob in active if not ob.get("dead")]

        # Swing pivots
        if i in ph_map:
            sw_hi, sw_hi_i, sw_hi_x = float(ph_map[i]["price"]), int(ph_map[i]["idx"]), False
        if i in pl_map:
            sw_lo, sw_lo_i, sw_lo_x = float(pl_map[i]["price"]), int(pl_map[i]["idx"]), False

        # Internal pivots (causal at i -> pivot at p = i - int_len)
        p = i - int_len
        if p >= int_len:
            if h[p] == float(np.max(h[p - int_len : i + 1])):
                in_hi, in_hi_i, in_hi_x = float(h[p]), p, False
            if l[p] == float(np.min(l[p - int_len : i + 1])):
                in_lo, in_lo_i, in_lo_x = float(l[p]), p, False

        if sw_hi is not None and not sw_hi_x and c[i] > sw_hi:
            sw_hi_x = True
            _try_make_ob(True, sw_hi_i, i, False, sw_trend == -1, sw_hi)
            sw_trend = 1
        if sw_lo is not None and not sw_lo_x and c[i] < sw_lo:
            sw_lo_x = True
            _try_make_ob(False, sw_lo_i, i, False, sw_trend == 1, sw_lo)
            sw_trend = -1

        if in_hi is not None and not in_hi_x and c[i] > in_hi:
            in_hi_x = True
            _try_make_ob(True, in_hi_i, i, True, in_trend == -1, in_hi)
            in_trend = 1
        if in_lo is not None and not in_lo_x and c[i] < in_lo:
            in_lo_x = True
            _try_make_ob(False, in_lo_i, i, True, in_trend == 1, in_lo)
            in_trend = -1

    bulls = [ob for ob in active if ob["bull"]][-max_per_side:]
    bears = [ob for ob in active if not ob["bull"]][-max_per_side:]
    return bulls + bears


def compute_ict_master_suite(
    bars_df: pd.DataFrame,
    daily_df: pd.DataFrame | None = None,
    weekly_df: pd.DataFrame | None = None,
    tz_name: str = "America/New_York",
    atr_len: int = 14,
    adr_len: int = 14,
    conf_n: int = 2,
    depth_mult: float = 1.0,
) -> dict[str, Any]:
    """Run all ICT Master Suite overlays (Key Levels, Dealing Range/OTE, Wyckoff, FVG/IFVG)."""
    if bars_df is None or bars_df.empty:
        return {"key_levels": {}, "dealing_range": {"valid": False}, "wyckoff": {"cycle": "No range", "events": []}, "fvgs": [], "ifvgs": []}
    atr = compute_atr(bars_df, atr_len)
    sw_h, sw_l, dr = _extract_swing_extremes(bars_df, atr, conf_n=conf_n, depth_mult=depth_mult)
    kl = compute_key_levels(bars_df, daily_df=daily_df, weekly_df=weekly_df, tz_name=tz_name, adr_len=adr_len)
    wy = compute_wyckoff_cycle(bars_df, atr, sw_h, sw_l)
    fvgs, ifvgs = compute_fvg_ifvg(bars_df, atr)
    obs = compute_ict_obs(bars_df, sw_h, sw_l)
    return {
        "key_levels": kl,
        "dealing_range": dr,
        "wyckoff": wy,
        "fvgs": fvgs,
        "ifvgs": ifvgs,
        "obs": obs,
    }
