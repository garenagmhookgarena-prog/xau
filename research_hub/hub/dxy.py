"""Experiment 2 support: real MT5 ``DXYm`` -> XAUUSD S/R projection + tick-rule check.

The DXY arm is only ever computed from **real MT5 DXYm bars**.  When the
terminal is unreachable the arm is reported as NOT AVAILABLE (never fabricated),
and the CSV-only delta/session arm still runs.

``project_dxy_sr_to_xau`` is imported from ``app/engines/intermarket_dxy.py`` so
the projection math is identical to the dashboard's.
"""
from __future__ import annotations

import sys
from typing import Any

import numpy as np
import pandas as pd

from .core import APP_DIR, load_mt5_cached

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from engines.intermarket_dxy import project_dxy_sr_to_xau  # noqa: E402

DXY_LOOKBACK = {"M5": 240, "M15": 96, "H1": 72}


def load_aligned(tf: str, bars: int, refresh: bool = False) -> pd.DataFrame | None:
    """Inner-join real XAUUSDm + DXYm bars on ``time`` (both from MT5)."""
    xau = load_mt5_cached("XAUUSDm", tf, bars, refresh)
    dxy = load_mt5_cached("DXYm", tf, bars, refresh)
    if xau is None or dxy is None or xau.empty or dxy.empty:
        return None
    keep = ["time", "open", "high", "low", "close", "tick_volume", "ny_min", "ny_day", "session_ny", "session_utc"]
    x = xau[keep].rename(columns={c: f"xau_{c}" for c in keep if c != "time"})
    d = dxy[keep].rename(columns={c: f"dxy_{c}" for c in keep if c != "time"})
    m = pd.merge(x, d, on="time", how="inner").sort_values("time").reset_index(drop=True)
    return m if len(m) > 50 else None


def project_for_touch(m: pd.DataFrame, idx: int, lookback: int) -> dict[str, Any]:
    """Causal DXY->XAU projection using only bars <= idx."""
    sub = m.iloc[max(0, idx - lookback + 1): idx + 1]
    if len(sub) < 25:
        return {"valid": False, "reason": "insufficient bars"}
    return project_dxy_sr_to_xau(sub, lookback=lookback)


def annotate_dxy(records: list[dict[str, Any]], m: pd.DataFrame, tf: str) -> dict[str, Any]:
    """Add ``dxy_match`` / distances to each record; return arm-level diagnostics."""
    lookback = DXY_LOOKBACK.get(tf, 96)
    valid_n = 0
    corrs: list[float] = []
    betas: list[float] = []
    for r in records:
        proj = project_for_touch(m, r["touch_idx"], lookback)
        r["dxy_valid"] = bool(proj.get("valid"))
        r["dxy_match"] = False
        r["dxy_dist_atr"] = None
        r["dxy_beta"] = proj.get("beta")
        r["dxy_corr"] = proj.get("corr")
        if not proj.get("valid"):
            continue
        valid_n += 1
        corrs.append(float(proj["corr"]))
        betas.append(float(proj["beta"]))
        tol = 0.25 * max(float(r["atr"]), 1e-9)
        if r["type"] == "DEMAND":
            level = float(proj["xau_sup_from_dxy_res"])
        else:
            level = float(proj["xau_res_from_dxy_sup"])
        dist = abs(level - float(r["zone_mid"]))
        r["dxy_dist_atr"] = round(dist / max(float(r["atr"]), 1e-9), 2)
        r["dxy_match"] = bool((float(r["low"]) - tol) <= level <= (float(r["high"]) + tol))
    return {
        "n_records": len(records),
        "n_projection_valid": valid_n,
        "projection_valid_pct": round(100.0 * valid_n / len(records), 1) if records else None,
        "mean_corr": round(float(np.mean(corrs)), 3) if corrs else None,
        "mean_beta": round(float(np.mean(betas)), 3) if betas else None,
        "lookback": lookback,
    }


def tick_rule_delta_check(days: int = 3, symbol: str = "XAUUSDm") -> dict[str, Any]:
    """Compare a true tick-rule delta against the OHLC close-location proxy.

    Honest-proxy validation: if the two rank-correlate strongly, the OHLC proxy
    is a defensible stand-in for the CSV arms.
    """
    try:
        import MetaTrader5 as mt5
    except Exception as exc:  # pragma: no cover
        return {"available": False, "reason": f"MetaTrader5 import failed: {exc}"}

    from datetime import datetime, timedelta, timezone
    from .core import close_location_delta, compute_atr

    if not mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe", timeout=60000):
        return {"available": False, "reason": f"MT5 init failed: {mt5.last_error()}"}
    try:
        mt5.symbol_select(symbol, True)
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=days)
        rates = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M5, start, now)
        ticks = mt5.copy_ticks_range(symbol, start, now, mt5.COPY_TICKS_ALL)
    finally:
        mt5.shutdown()
    if rates is None or len(rates) == 0 or ticks is None or len(ticks) == 0:
        return {"available": False, "reason": "no rates/ticks returned"}

    bars = pd.DataFrame(rates).sort_values("time").reset_index(drop=True)
    tk = pd.DataFrame(ticks)
    if "bid" not in tk.columns or "ask" not in tk.columns:
        return {"available": False, "reason": "ticks lack bid/ask"}
    mid = 0.5 * (tk["bid"].to_numpy(dtype=np.float64) + tk["ask"].to_numpy(dtype=np.float64))
    diffs = np.diff(mid, prepend=mid[0])
    dirs = np.sign(diffs)
    # forward-fill zero moves (tick rule keeps the last direction)
    nz = np.flatnonzero(dirs != 0)
    if len(nz) == 0:
        return {"available": False, "reason": "flat tape"}
    filled = np.empty_like(dirs)
    last = 1.0
    for a, b in zip(nz, np.append(nz[1:], len(dirs))):
        filled[a:b] = dirs[a]
        last = dirs[a]
    filled[nz[-1]:] = last

    t_sec = tk["time_msc"].to_numpy(dtype=np.int64) // 1000
    bar_t = bars["time"].to_numpy(dtype=np.int64)
    bidx = np.searchsorted(bar_t, t_sec, side="right") - 1
    ok = (bidx >= 0) & (bidx < len(bars))
    tick_delta = np.bincount(bidx[ok], weights=filled[ok], minlength=len(bars))
    bar_count = np.bincount(bidx[ok], minlength=len(bars))

    frame = pd.DataFrame({
        "time": bars["time"], "open": bars["open"], "high": bars["high"],
        "low": bars["low"], "close": bars["close"],
        "tick_volume": bars["tick_volume"].astype(float),
    })
    proxy = close_location_delta(frame)
    keep = bar_count > 20
    from .core import spearman
    rho = spearman(proxy[keep], tick_delta[keep])
    return {
        "available": True,
        "n_bars": int(keep.sum()),
        "spearman_proxy_vs_tickrule": round(float(rho), 3) if rho == rho else None,
        "note": "CLOSE_LOCATION_PROXY vs true tick-rule delta on identical M5 bars",
        "bars": int(len(bars)),
        "ticks": int(len(tk)),
    }
