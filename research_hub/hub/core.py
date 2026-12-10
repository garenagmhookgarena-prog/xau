"""Core research primitives for the XAUUSD AI Suite research hub.

Design contract (matches DEEPSEEK_WORK_ORDER.md + PROJECT_MASTER_GUIDE.md):
  * Strictly causal / no look-ahead: every feature at bar ``i`` uses bars <= i,
    every label uses bars > i only.
  * Zone-Only: nothing here produces Entry / SL / TP / RR orders. ``R`` is a
    *research* unit equal to zone width for measuring bounce excursion.
  * Honest proxies: Delta is a CLOSE-LOCATION proxy on OHLC data (no tick tape
    in the CSV exports). DXY is real MT5 ``DXYm`` data or explicitly reported
    as unavailable - never fabricated.

Time convention
---------------
MT5 / CSV bar timestamps are broker **server wall-clock** (Exness = EET/EEST:
UTC+2 in winter, UTC+3 in EU summer time).  ``server_to_utc`` applies the EU
DST rule.  This is validated empirically: after conversion the New-York
08:30 data-release bar shows a 2x+ true-range spike vs the 08:00-08:20
baseline (see the report's methodology section).  Treating the raw stamps as
UTC (as ``app/test_raw_csv_tuning.py`` does) shifts every session by 2-3h.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
RESULTS = BASE / "results"
CACHE = BASE / "cache"
APP_DIR = Path(r"F:\XAUUSD_AI_Suite\app")
CSV_DIR = Path(r"C:\ข้อมูลแท่ง")

TF_MINUTES = {"M5": 5, "M15": 15, "H1": 60, "H4": 240, "D1": 1440}

# Same UTC session buckets as app/engines/zone_features.py (kept for comparability)
SESSION_BUCKETS_UTC = {"ASIAN": (0, 6), "LONDON": (7, 11), "NY": (12, 17), "OFF": (18, 23)}


# ---------------------------------------------------------------------------
# time helpers
# ---------------------------------------------------------------------------
def _last_weekday(year: int, month: int, weekday: int) -> pd.Timestamp:
    """Last given weekday (Mon=0) of a month, at 00:00."""
    d = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
    return d - pd.Timedelta(days=(d.day_of_week - weekday) % 7)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> pd.Timestamp:
    d = pd.Timestamp(year=year, month=month, day=1)
    first = d + pd.Timedelta(days=(weekday - d.day_of_week) % 7)
    return first + pd.Timedelta(weeks=n - 1)


def _utc_bounds_for_year(year: int) -> tuple[int, int, int, int]:
    """(eu_start, eu_end, us_start, us_end) as UTC epoch seconds for one year."""
    eu_s = _last_weekday(year, 3, 6) + pd.Timedelta(hours=1)
    eu_e = _last_weekday(year, 10, 6) + pd.Timedelta(hours=1)
    us_s = _nth_weekday(year, 3, 6, 2) + pd.Timedelta(hours=7)
    us_e = _nth_weekday(year, 11, 6, 1) + pd.Timedelta(hours=6)
    return tuple(int(x.timestamp()) for x in (eu_s, eu_e, us_s, us_e))


def server_to_utc(server_ts: Iterable) -> np.ndarray:
    """Broker server wall-clock (EET/EEST) -> UTC epoch seconds."""
    ts = pd.DatetimeIndex(server_ts)
    sec = ts.to_numpy().astype("datetime64[s]").astype(np.int64)
    years = ts.year.to_numpy()
    bounds = {int(y): _utc_bounds_for_year(int(y)) for y in np.unique(years)}
    summer = np.zeros(len(sec), dtype=bool)
    for y, (eu_s, eu_e, _us_s, _us_e) in bounds.items():
        m = years == y
        # add +3h because the bound is expressed in UTC while ``sec`` is server time
        summer[m] = (sec[m] >= eu_s + 3 * 3600) & (sec[m] < eu_e + 2 * 3600)
    return sec - np.where(summer, 3 * 3600, 2 * 3600)


def utc_to_ny(utc_sec: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """UTC epoch -> (NY minute-of-day 0..1439, NY day index)."""
    utc_sec = np.asarray(utc_sec, dtype=np.int64)
    years = pd.DatetimeIndex(pd.to_datetime(utc_sec, unit="s", utc=True)).year.to_numpy()
    bounds = {int(y): _utc_bounds_for_year(int(y)) for y in np.unique(years)}
    dst = np.zeros(len(utc_sec), dtype=bool)
    for y, (_eu_s, _eu_e, us_s, us_e) in bounds.items():
        m = years == y
        dst[m] = (utc_sec[m] >= us_s) & (utc_sec[m] < us_e)
    ny = utc_sec - np.where(dst, 4 * 3600, 5 * 3600)
    minute = ((ny % 86400) + 86400) % 86400 // 60
    return minute.astype(np.int32), (ny // 86400).astype(np.int64)


def _session_ny(minute: np.ndarray) -> np.ndarray:
    out = np.full(len(minute), "OFF", dtype=object)
    h = minute // 60
    out[(h >= 18) | (h <= 2)] = "ASIA"
    out[(h >= 3) & (h <= 7)] = "LONDON"
    out[(h >= 8) & (h <= 16)] = "NY"
    out[h == 17] = "OFF"
    return out


def _session_utc(utc_sec: np.ndarray) -> np.ndarray:
    h = (utc_sec % 86400) // 3600
    out = np.full(len(h), "OFF", dtype=object)
    for name, (lo, hi) in SESSION_BUCKETS_UTC.items():
        out[(h >= lo) & (h <= hi)] = name
    return out


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------
def ensure_dirs() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "csv").mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add NY clock / session columns derived from the UTC ``time`` column."""
    ny_min, ny_day = utc_to_ny(df["time"].to_numpy(dtype=np.int64))
    df["ny_min"] = ny_min
    df["ny_day"] = ny_day
    df["session_ny"] = _session_ny(ny_min)
    df["session_utc"] = _session_utc(df["time"].to_numpy(dtype=np.int64))
    return df


def _finish_frame(server_ts: pd.Series, ohlcv: dict[str, np.ndarray]) -> pd.DataFrame:
    utc = server_to_utc(server_ts)
    df = pd.DataFrame(ohlcv)
    df.insert(0, "time", utc.astype(np.int64))
    df.insert(1, "server_time", pd.DatetimeIndex(server_ts).to_numpy())
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return add_time_features(df)


def load_csv(tf: str, bars: int, csv_dir: Path | None = None) -> pd.DataFrame:
    """Load the last ``bars`` closed bars of ``XAUUSD_<tf>.csv`` (broker time)."""
    path = (csv_dir or CSV_DIR) / f"XAUUSD_{tf}.csv"
    raw = pd.read_csv(path, usecols=["Date", "Open", "High", "Low", "Close", "Volume"])
    raw = raw.tail(int(bars)).reset_index(drop=True)
    server = pd.to_datetime(raw["Date"], format="%Y.%m.%d %H:%M")
    df = _finish_frame(server, {
        "open": raw["Open"].to_numpy(dtype=np.float64),
        "high": raw["High"].to_numpy(dtype=np.float64),
        "low": raw["Low"].to_numpy(dtype=np.float64),
        "close": raw["Close"].to_numpy(dtype=np.float64),
        "tick_volume": raw["Volume"].to_numpy(dtype=np.float64),
    })
    df["real_volume"] = 0.0
    df["spread"] = 0.0
    return df


MT5_TF = {"M5": 5, "M15": 15, "H1": 16385, "H4": 16388}


def fetch_mt5(symbol: str, tf: str, bars: int) -> pd.DataFrame:
    """Fetch real MT5 bars (needs the terminal; caller must tolerate failure)."""
    import MetaTrader5 as mt5

    tf_const = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1}[tf]
    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe", timeout=90000):
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    try:
        mt5.symbol_select(symbol, True)
        frames = []
        remaining = int(bars)
        start = 0
        while remaining > 0:
            chunk = min(remaining, 5000)
            rates = mt5.copy_rates_from_pos(symbol, tf_const, start, chunk)
            if rates is None or len(rates) == 0:
                break
            frames.append(pd.DataFrame(rates))
            if len(rates) < chunk:
                break
            remaining -= len(rates)
            start += len(rates)
        if not frames:
            raise RuntimeError(f"MT5 returned no rates for {symbol} {tf}: {mt5.last_error()}")
        raw = pd.concat(frames, ignore_index=True).drop_duplicates("time").sort_values("time")
    finally:
        mt5.shutdown()
    server = pd.to_datetime(raw["time"].to_numpy(), unit="s")
    df = _finish_frame(pd.Series(server), {
        "open": raw["open"].to_numpy(dtype=np.float64),
        "high": raw["high"].to_numpy(dtype=np.float64),
        "low": raw["low"].to_numpy(dtype=np.float64),
        "close": raw["close"].to_numpy(dtype=np.float64),
        "tick_volume": raw["tick_volume"].to_numpy(dtype=np.float64),
        "real_volume": raw["real_volume"].to_numpy(dtype=np.float64),
        "spread": raw["spread"].to_numpy(dtype=np.float64),
    })
    return df


def load_mt5_cached(symbol: str, tf: str, bars: int, refresh: bool = False) -> pd.DataFrame | None:
    """Load MT5 bars from ``cache/MT5_<symbol>_<tf>.csv`` (fetch once, reuse)."""
    path = CACHE / f"MT5_{symbol}_{tf}.csv"
    if refresh or not path.exists():
        try:
            df = fetch_mt5(symbol, tf, bars)
        except Exception as exc:  # pragma: no cover - depends on terminal
            print(f"[warn] MT5 fetch failed for {symbol} {tf}: {exc}")
            return None
        df.to_csv(path, index=False)
        return df
    df = pd.read_csv(path, parse_dates=["server_time"])
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return df.tail(int(bars)).reset_index(drop=True)


def compute_atr(df: pd.DataFrame, period: int = 14) -> np.ndarray:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    tr[0] = h[0] - l[0]
    return pd.Series(tr).rolling(period, min_periods=1).mean().to_numpy(dtype=np.float64)


def close_location_delta(df: pd.DataFrame) -> np.ndarray:
    """Volume-scaled close-location delta PROXY (no bid/ask tape in OHLC data)."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(c))
    pos = (c - l) / np.maximum(h - l, 1e-9)
    return v * (2.0 * pos - 1.0)


# ---------------------------------------------------------------------------
# causal zone creation + first-touch scanning (research extended version)
# ---------------------------------------------------------------------------
ZONE_MIN_WIDTH_ATR = 0.15
ZONE_MAX_WIDTH_ATR = 1.80


def scan_touches(
    df: pd.DataFrame,
    atr: np.ndarray,
    delta: np.ndarray | None = None,
    horizon: int = 48,
    max_age: int = 576,
    min_origin_age: int = 2,
) -> list[dict[str, Any]]:
    """One causal pass: build FVG / displacement-OB zones, record the first touch
    of each, with zone context, approach speed, delta pattern and ordered outcome.

    Zone rules are identical to ``app/engines/zone_features.py`` (bull FVG
    ``l[k] > h[k-2]``, displacement OB with body >= 1.1*ATR, width in
    [0.15, 1.8] ATR, invalidation on close beyond zone +/- 0.15 ATR).
    """
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    ny_min = df["ny_min"].to_numpy(dtype=np.int32)
    sess_ny = df["session_ny"].to_numpy(dtype=object)
    sess_utc = df["session_utc"].to_numpy(dtype=object)
    n = len(df)

    d = close_location_delta(df) if delta is None else np.asarray(delta, dtype=np.float64)
    abs_d = np.abs(d)
    mean_abs_20 = np.maximum(
        np.nan_to_num(pd.Series(abs_d).rolling(20, min_periods=10).mean().shift(1).to_numpy(), nan=1.0),
        1e-6,
    )
    d1, d2, d3 = np.roll(d, 1), np.roll(d, 2), np.roll(d, 3)
    roll_low_10 = pd.Series(l).rolling(10).min().shift(1).to_numpy(dtype=np.float64)
    roll_high_10 = pd.Series(h).rolling(10).max().shift(1).to_numpy(dtype=np.float64)
    ema20 = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy(dtype=np.float64)
    ema50 = pd.Series(c).ewm(span=50, adjust=False).mean().to_numpy(dtype=np.float64)
    atr_roll = pd.Series(atr).rolling(200, min_periods=50).mean().to_numpy(dtype=np.float64)
    rng = np.maximum(h - l, 1e-9)
    close_pos = (c - l) / rng

    active: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []

    for i in range(3, n - horizon):
        a = max(float(atr[i]), 1e-6)
        k = i - 1
        disp_k = abs(float(c[k] - o[k])) >= 1.1 * a

        # ---- zone creation at bar k (uses bars <= k only) ----
        if l[k] > h[k - 2] and ZONE_MIN_WIDTH_ATR * a <= (l[k] - h[k - 2]) <= ZONE_MAX_WIDTH_ATR * a:
            active.append({"type": "DEMAND", "sub_type": "FVG", "low": float(h[k - 2]), "high": float(l[k]),
                           "origin_idx": k, "has_displacement": bool(disp_k), "tested": False})
        if h[k] < l[k - 2] and ZONE_MIN_WIDTH_ATR * a <= (l[k - 2] - h[k]) <= ZONE_MAX_WIDTH_ATR * a:
            active.append({"type": "SUPPLY", "sub_type": "FVG", "low": float(h[k]), "high": float(l[k - 2]),
                           "origin_idx": k, "has_displacement": bool(disp_k), "tested": False})
        if (c[k] - o[k]) >= 1.1 * a and c[k - 1] < o[k - 1]:
            zlo, zhi = float(l[k - 1]), float(max(o[k - 1], c[k - 1]))
            if ZONE_MIN_WIDTH_ATR * a <= (zhi - zlo) <= ZONE_MAX_WIDTH_ATR * a:
                active.append({"type": "DEMAND", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                               "origin_idx": k, "has_displacement": True, "tested": False})
        if (o[k] - c[k]) >= 1.1 * a and c[k - 1] > o[k - 1]:
            zlo, zhi = float(min(o[k - 1], c[k - 1])), float(h[k - 1])
            if ZONE_MIN_WIDTH_ATR * a <= (zhi - zlo) <= ZONE_MAX_WIDTH_ATR * a:
                active.append({"type": "SUPPLY", "sub_type": "ORDER_BLOCK", "low": zlo, "high": zhi,
                               "origin_idx": k, "has_displacement": True, "tested": False})

        # ---- prune invalid / stale / already-tested zones ----
        kept = []
        for z in active:
            if (i - z["origin_idx"]) > max_age or z["tested"]:
                continue
            if z["type"] == "DEMAND" and c[k] < z["low"] - 0.15 * a:
                continue
            if z["type"] == "SUPPLY" and c[k] > z["high"] + 0.15 * a:
                continue
            kept.append(z)
        active = kept

        # ---- first touch ----
        for z in active:
            if (i - z["origin_idx"]) < min_origin_age:
                continue
            touched = l[i] <= z["high"] and h[i] >= z["low"]
            if not touched:
                continue
            z["tested"] = True
            records.append(_record(i, z, df, atr, d, d1, d2, d3, mean_abs_20, roll_low_10,
                                   roll_high_10, ema20, ema50, atr_roll, close_pos,
                                   ny_min, sess_ny, sess_utc, horizon))
            break

    return records


def _record(i, z, df, atr, d, d1, d2, d3, mean_abs_20, roll_low_10, roll_high_10,
            ema20, ema50, atr_roll, close_pos, ny_min, sess_ny, sess_utc, horizon) -> dict[str, Any]:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    n = len(df)

    ztype, zlo, zhi = z["type"], z["low"], z["high"]
    width = max(zhi - zlo, 1e-9)
    a = max(float(atr[i]), 1e-6)
    R = max(width, 0.5 * a)
    is_bull = ztype == "DEMAND"

    # zone position / penetration at the touch bar
    if is_bull:
        depth_from_bottom = (l[i] - zlo) / width      # 0 = deep at bottom, 1 = at top
        mitigation = (zhi - l[i]) / width              # % of zone consumed from the top
        broke_close = bool(c[i] < zlo - 0.1 * a)
        ref = max(zlo, min(zhi, l[i]))
    else:
        depth_from_bottom = (zhi - h[i]) / width
        mitigation = (h[i] - zlo) / width
        broke_close = bool(c[i] > zhi + 0.1 * a)
        ref = max(zlo, min(zhi, h[i]))
    mitigation_pct = float(np.clip(100.0 * mitigation, 0.0, 100.0))
    depth = float(np.clip(depth_from_bottom, -0.5, 1.5))

    # delta patterns (same definitions as app/engines/zone_features.py)
    if is_bull:
        flip2 = bool(d[i] > 0 and d1[i] > 0 and d2[i] < 0 and d3[i] < 0)
        surge = bool(d[i] >= 1.5 * mean_abs_20[i] and d1[i] < 0 and d2[i] < 0)
        absorb = bool(d1[i] <= -1.3 * mean_abs_20[i] and min(l[i], l[i - 1]) <= roll_low_10[i] + 0.2
                      and d[i] > 0 and c[i] > o[i] and close_pos[i] >= 0.55)
    else:
        flip2 = bool(d[i] < 0 and d1[i] < 0 and d2[i] > 0 and d3[i] > 0)
        surge = bool(d[i] <= -1.5 * mean_abs_20[i] and d1[i] > 0 and d2[i] > 0)
        absorb = bool(d1[i] >= 1.3 * mean_abs_20[i] and max(h[i], h[i - 1]) >= roll_high_10[i] - 0.2
                      and d[i] < 0 and c[i] < o[i] and close_pos[i] <= 0.45)

    bar_rng = max(h[i] - l[i], 1e-9)
    reject_atr = ((min(o[i], c[i]) - l[i]) if is_bull else (h[i] - max(o[i], c[i]))) / a
    swept = bool((is_bull and l[i] <= roll_low_10[i]) or ((not is_bull) and h[i] >= roll_high_10[i]))
    trend = 0
    if c[i] > ema20[i] > ema50[i]:
        trend = 1
    elif c[i] < ema20[i] < ema50[i]:
        trend = -1
    rel_atr = a / max(float(atr_roll[i]) if not np.isnan(atr_roll[i]) else a, 1e-9)
    vol_regime = "HIGH" if rel_atr >= 1.25 else ("LOW" if rel_atr <= 0.80 else "MID")

    # ---- approach speed (bars i-3 .. i, all closed before the forward window) ----
    look = 3
    j0 = max(0, i - look)
    net3 = abs(float(c[i - 1] - c[j0])) / max(3.0 * a, 1e-9)   # normalised 3-bar drift
    max_rng3 = float(np.max((h[j0 + 1:i + 1] - l[j0 + 1:i + 1]))) / a
    bar_spike = float(bar_rng) / a
    approach_dir = 1 if (z["high"] + z["low"]) * 0.5 > c[i - 1] else -1  # +1 = coming from below
    fast = bool(bar_spike >= 2.0 or max_rng3 >= 2.0)
    slow = bool(not fast and net3 <= 0.5 and max_rng3 <= 1.5)

    # ---- forward outcome (ordered: invalidation beats objective on the same bar) ----
    mfe_r = 0.0
    mae_r = 0.0
    mfe_atr = 0.0
    hit1 = hit2 = False
    hit1_atr = hit2_atr = False
    bars_to_1: int | None = None
    bars_to_2: int | None = None
    broke = broke_close
    if not broke_close:
        for f in range(i + 1, min(n, i + 1 + horizon)):
            if is_bull:
                invalid = c[f] < zlo - 0.2 * atr[f]
                fav = (h[f] - ref) / R
                adv = (ref - l[f]) / R
            else:
                invalid = c[f] > zhi + 0.2 * atr[f]
                fav = (ref - l[f]) / R
                adv = (h[f] - ref) / R
            if invalid:
                broke = True
                break
            mfe_r = max(mfe_r, fav)
            mae_r = max(mae_r, adv)
            mfe_atr = max(mfe_atr, fav * R / a)
            if not hit1 and fav >= 1.0:
                hit1, bars_to_1 = True, f - i
            if not hit2 and fav >= 2.0:
                hit2, bars_to_2 = True, f - i
            if not hit1_atr and mfe_atr >= 1.0:
                hit1_atr = True
            if not hit2_atr and mfe_atr >= 2.0:
                hit2_atr = True
            if hit2 and hit2_atr:
                break

    minute = int(ny_min[i])
    return {
        "type": ztype,
        "sub_type": z["sub_type"],
        "low": round(zlo, 3),
        "high": round(zhi, 3),
        "zone_mid": round(0.5 * (zlo + zhi), 3),
        "width": round(width, 3),
        "width_atr": round(width / a, 3),
        "origin_idx": int(z["origin_idx"]),
        "origin_time": int(t[z["origin_idx"]]),
        "touch_idx": int(i),
        "touch_time": int(t[i]),
        "age_bars": int(i - z["origin_idx"]),
        "age_hours": round((t[i] - t[z["origin_idx"]]) / 3600.0, 2),
        "mitigation_pct": round(mitigation_pct, 1),
        "depth": round(depth, 3),
        "close_beyond": bool(broke_close),
        "has_displacement": bool(z["has_displacement"]),
        "delta_flip2": flip2,
        "delta_surge": surge,
        "delta_absorption": bool(absorb),
        "sweep": swept,
        "reject_atr": round(float(reject_atr), 3),
        "trend": trend,
        "session": str(sess_utc[i]),
        "session_ny": str(sess_ny[i]),
        "utc_hour": int((int(t[i]) % 86400) // 3600),
        "ny_minute": minute,
        "ny_hhmm": f"{minute // 60:02d}:{minute % 60:02d}",
        "vol_regime": vol_regime,
        "atr": round(a, 3),
        "rel_atr": round(rel_atr, 3),
        "dist_ema50_atr": round(abs(float(c[i] - ema50[i])) / a, 3),
        "approach_net3": round(net3, 3),
        "approach_maxrng3": round(max_rng3, 3),
        "bar_range_atr": round(bar_spike, 3),
        "approach_dir": int(approach_dir),
        "approach_fast": fast,
        "approach_slow": slow,
        "mfe_r": round(mfe_r, 3),
        "mae_r": round(mae_r, 3),
        "mfe_atr": round(mfe_atr, 3),
        "bounce_1r": bool(hit1),
        "bounce_2r": bool(hit2),
        "bounce_1_atr": bool(hit1_atr),
        "bounce_2_atr": bool(hit2_atr),
        "bars_to_1r": bars_to_1,
        "bars_to_2r": bars_to_2,
        "broke": bool(broke),
        "horizon_bars": int(horizon),
    }


# ---------------------------------------------------------------------------
# statistics helpers
# ---------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score 95% interval for a proportion (percent units)."""
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(100 * max(0.0, centre - half), 1), round(100 * min(1.0, centre + half), 1))


def rate_stats(flags: Iterable[bool]) -> dict[str, Any]:
    f = np.asarray(list(flags), dtype=bool)
    n = int(f.size)
    k = int(f.sum())
    lo, hi = wilson(k, n)
    return {"n": n, "k": k, "pct": round(100.0 * k / n, 1) if n else None, "ci_lo": lo, "ci_hi": hi}


def mean_stats(values: Iterable[float]) -> dict[str, Any]:
    v = np.asarray([x for x in values if x is not None], dtype=np.float64)
    if v.size == 0:
        return {"n": 0, "mean": None, "std": None}
    return {"n": int(v.size), "mean": round(float(v.mean()), 3), "std": round(float(v.std(ddof=1)) if v.size > 1 else 0.0, 3)}


def diff_test(k1: int, n1: int, k2: int, n2: int) -> dict[str, Any]:
    """Two-proportion z-test + 95% CI for (p1 - p2) in percentage points."""
    if n1 <= 0 or n2 <= 0:
        return {"diff_pp": None, "p_value": None, "ci_lo": None, "ci_hi": None}
    p1, p2 = k1 / n1, k2 / n2
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    diff = 100.0 * (p1 - p2)
    if se <= 0:
        return {"diff_pp": round(diff, 1), "p_value": None, "ci_lo": None, "ci_hi": None}
    z = (p1 - p2) / se
    from math import erfc, sqrt
    pv = float(erfc(abs(z) / sqrt(2)))
    return {
        "diff_pp": round(diff, 1),
        "z": round(float(z), 2),
        "p_value": round(pv, 4),
        "ci_lo": round(diff - 1.96 * 100 * se, 1),
        "ci_hi": round(diff + 1.96 * 100 * se, 1),
    }


def spearman(x: Iterable[float], y: Iterable[float]) -> float:
    a = pd.Series(list(x), dtype="float64").rank().to_numpy()
    b = pd.Series(list(y), dtype="float64").rank().to_numpy()
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def time_split(records: list[dict[str, Any]], oos_frac: float = 0.4) -> tuple[list, list]:
    """Chronological IS/OOS split on touch time (records must be time ordered)."""
    ordered = sorted(records, key=lambda r: r["touch_time"])
    cut = int(len(ordered) * (1.0 - oos_frac))
    return ordered[:cut], ordered[cut:]


def group_rates(records: list[dict[str, Any]], key_fn, label: str = "group") -> list[dict[str, Any]]:
    buckets: dict[str, list[dict]] = {}
    for r in records:
        buckets.setdefault(str(key_fn(r)), []).append(r)
    out = []
    for name, rs in buckets.items():
        row = {"group": name, "n": len(rs)}
        row["bounce_1r"] = rate_stats(r["bounce_1r"] for r in rs)
        row["bounce_2r"] = rate_stats(r["bounce_2r"] for r in rs)
        row["bounce_2_atr"] = rate_stats(r["bounce_2_atr"] for r in rs)
        row["broke"] = rate_stats(r["broke"] for r in rs)
        row["mfe_r"] = mean_stats(r["mfe_r"] for r in rs)
        out.append(row)
    out.sort(key=lambda r: r["group"])
    return out
