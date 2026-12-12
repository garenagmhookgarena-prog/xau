"""Standalone MT5 Multi-Asset Backtester with Explicit Thai Timestamps (UTC+7).

Fetches live historical OHLCV + real spreads + real swap rates directly from MT5,
runs each asset's dedicated Strictly Causal strategy (6 distinct non-overlapping logics),
and outputs:
  1. Clear console summary with exact data start/end dates, IS/OOS date splits,
     Session breakdown (Asia / London / NY in Thai time), and per-asset metrics.
  2. Full Trade Log CSV with exact Thai entry/exit timestamps, hold duration,
     entry/SL/TP prices, R-multiple, and USD PnL on configurable starting capital ($300).
  3. Standalone HTML Report (app/outputs/backtest_reports/backtest_report_latest.html)
     with interactive Equity Curve (SVG) and timestamped trade table.

Usage:
  python tools/multi_asset_backtester.py
  python tools/multi_asset_backtester.py --symbols EURUSDm,DE30m,XAUUSDm --capital 300 --bars 5000
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    import MetaTrader5 as mt5
except Exception:  # pragma: no cover
    mt5 = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "app" / "outputs" / "backtest_reports"
THAI_TZ = timezone(timedelta(hours=7))


@dataclass(frozen=True)
class AssetSpec:
    symbol: str
    timeframe: str
    strategy: str
    rr: float
    force_eod: bool
    bars: int
    description: str


DEFAULT_ASSETS: list[AssetSpec] = [
    AssetSpec("XAUUSDm", "M30", "WYCKOFF80_VPOC",    1.6, True,  5000, "Gold M30: Wyckoff 80% VA Return -> Prev-Day VPOC"),
    AssetSpec("DE30m",   "M30", "NR7_IB_VOLSURGE",   2.0, True,  5000, "DAX M30: NR7/Inside-Bar Compression + Vol >= 1.25x Breakout"),
    AssetSpec("USTECm",  "M15", "DONCHIAN_PB",       1.5, True,  9999, "Nasdaq M15: ADX>=20 Donchian-20 Breakout + 1-Bar Pullback"),
    AssetSpec("EURUSDm", "M15", "SQUEEZE_BO",        2.0, True,  9999, "EURUSD M15: BB Squeeze (bottom 25%) + >=0.6 ATR Expansion"),
    AssetSpec("BTCUSDm", "M30", "BB_MIDBAND_ADX",    2.0, True,  5000, "BTC M30: Strong Trend ADX>=25 + Bollinger Mid-Band Bounce"),
    AssetSpec("USOILm",  "H1",  "DUAL_ATR_EXPANSION", 2.0, False, 2500, "WTI Oil H1: Range>=1.6 ATR + Close>=78% 10-bar Breakout"),
]

_TF_CONST: dict[str, int] = (
    {
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
    }
    if mt5 is not None
    else {"M5": 5, "M15": 15, "M30": 30, "H1": 16385, "H4": 16388}
)


def fmt_thai(epoch_sec: int) -> str:
    return datetime.fromtimestamp(int(epoch_sec), tz=THAI_TZ).strftime("%Y-%m-%d %H:%M")


def thai_session_label(epoch_sec: int) -> str:
    hr = datetime.fromtimestamp(int(epoch_sec), tz=THAI_TZ).hour
    if 7 <= hr < 13:
        return "ASIA (07:00-13:00 TH)"
    if 13 <= hr < 19:
        return "LONDON (13:00-19:00 TH)"
    if hr >= 19 or hr < 3:
        return "NEWYORK (19:00-02:30 TH)"
    return "OFF_HOURS (03:00-07:00 TH)"


def _calc_adx(h: np.ndarray, l: np.ndarray, c: np.ndarray, period: int = 14) -> np.ndarray:
    pc = np.roll(c, 1); pc[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    up = h - np.roll(h, 1); up[0] = 0.0
    dn = np.roll(l, 1) - l; dn[0] = 0.0
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    atr = pd.Series(tr).rolling(period).mean().values
    pdi = 100.0 * pd.Series(pdm).rolling(period).mean().values / np.maximum(atr, 1e-9)
    mdi = 100.0 * pd.Series(mdm).rolling(period).mean().values / np.maximum(atr, 1e-9)
    dx = 100.0 * np.abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-9)
    return pd.Series(dx).rolling(period).mean().values


def _day_vp(h: np.ndarray, l: np.ndarray, c: np.ndarray, v: np.ndarray, bins: int = 24) -> tuple[float, float, float]:
    lo, hi = float(np.min(l)), float(np.max(h))
    if hi <= lo:
        return float(c[-1]), hi, lo
    edges = np.linspace(lo, hi, bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    hist = np.zeros(bins, dtype=float)
    tp = (h + l + c) / 3.0
    idx = np.clip(np.searchsorted(edges, tp, side="right") - 1, 0, bins - 1)
    for k in range(len(tp)):
        hist[idx[k]] += float(max(v[k], 1.0))
    poc_i = int(np.argmax(hist))
    target = 0.70 * float(hist.sum())
    acc = float(hist[poc_i])
    li, ri = poc_i, poc_i
    while acc < target and (li > 0 or ri < bins - 1):
        lv = hist[li - 1] if li > 0 else -1.0
        rv = hist[ri + 1] if ri < bins - 1 else -1.0
        if rv >= lv and ri < bins - 1:
            ri += 1
            acc += hist[ri]
        elif li > 0:
            li -= 1
            acc += hist[li]
        else:
            break
    return float(mids[poc_i]), float(edges[ri + 1]), float(edges[li])


def _swap_px_per_night(swap_mode: int, swap_long: float, swap_short: float, point: float, tick_size: float, tick_value: float, side_dir: int, entry: float) -> float:
    sw = float(swap_long if side_dir == 1 else swap_short)
    if swap_mode == 0 or sw == 0.0:
        return 0.0
    if swap_mode == 1:
        return sw * point
    if swap_mode in (5, 6):
        return (sw / 100.0) * entry / 360.0
    if tick_value > 0 and tick_size > 0:
        return sw * (tick_size / tick_value)
    return 0.0


def run_backtest_on_dataframe(
    spec: AssetSpec,
    df: pd.DataFrame,
    meta: dict[str, Any],
    capital: float = 300.0,
    risk_pct: float = 1.0,
) -> dict[str, Any]:
    """Strictly causal backtest on an OHLCV DataFrame. Pure & testable without MT5."""
    if df is None or len(df) < 80:
        return {"spec": asdict(spec), "error": "insufficient_bars", "trades": []}

    o = df["open"].values.astype(float)
    h = df["high"].values.astype(float)
    l = df["low"].values.astype(float)
    c = df["close"].values.astype(float)
    v = np.maximum(df["tick_volume"].values.astype(float), 1.0) if "tick_volume" in df.columns else np.ones(len(df))
    t_sec = df["time"].values.astype(np.int64)
    days = t_sec // 86400
    wdays = (days + 3) % 7
    hrs = (t_sec % 86400) // 3600
    mins = (t_sec % 3600) // 60
    n_len = len(df)

    point = float(meta.get("point", 0.01))
    digits = int(meta.get("digits", 3))
    tick_size = float(meta.get("tick_size", point))
    tick_value = float(meta.get("tick_value", 1.0))
    vol_min = float(meta.get("volume_min", 0.01))
    vol_step = float(meta.get("volume_step", 0.01))
    sp_arr = (
        (df["spread"].values.astype(float) * point)
        if "spread" in df.columns
        else np.full(n_len, float(meta.get("spread", 10)) * point)
    )

    rng = np.maximum(h - l, 1e-9)
    atr = pd.Series(rng).rolling(14).mean().values
    sma20 = pd.Series(c).rolling(20).mean().values
    std20 = pd.Series(c).rolling(20).std().values
    bb_width = (4.0 * std20) / np.maximum(sma20, 1e-9)
    bb_pct = pd.Series(bb_width).rolling(60).rank(pct=True).values
    vol_ma = pd.Series(v).rolling(20).mean().values
    adx = _calc_adx(h, l, c, 14)

    prev_vp: dict[int, tuple[float, float, float]] = {}
    if spec.strategy == "WYCKOFF80_VPOC":
        dvp: dict[int, tuple[float, float, float]] = {}
        for d_id in np.unique(days):
            m = days == d_id
            if np.sum(m) >= 6:
                dvp[int(d_id)] = _day_vp(h[m], l[m], c[m], v[m])
        sd = sorted(dvp.keys())
        for idx in range(1, len(sd)):
            prev_vp[sd[idx]] = dvp[sd[idx - 1]]

    # 1) Strictly causal signal generation (signal evaluated on closed bar i, entered on bar i+1 open)
    trades: list[dict[str, Any]] = []
    used_day: set[int] = set()
    last_i = -99
    for i in range(62, n_len - 25):
        if i - last_i < 6:
            continue
        a = float(atr[i])
        if not np.isfinite(a) or a <= 0:
            continue
        hr = int(hrs[i])
        if spec.force_eod and (hr < 1 or hr >= 19):
            continue

        d = 0
        sl_px = 0.0
        custom_tp: float | None = None

        if spec.strategy == "WYCKOFF80_VPOC":
            d_id = int(days[i])
            if d_id in used_day or d_id not in prev_vp:
                continue
            vpoc, vah, val = prev_vp[d_id]
            if c[i - 1] < val and c[i] > val and c[i] < vpoc and c[i] > o[i]:
                d, sl_px, custom_tp = 1, min(l[i - 1], l[i]) - 0.50 * a, vpoc
            elif c[i - 1] > vah and c[i] < vah and c[i] > vpoc and c[i] < o[i]:
                d, sl_px, custom_tp = -1, max(h[i - 1], h[i]) + 0.50 * a, vpoc

        elif spec.strategy == "NR7_IB_VOLSURGE":
            if not np.isfinite(vol_ma[i]):
                continue
            is_ib = h[i - 1] <= h[i - 2] and l[i - 1] >= l[i - 2]
            is_nr7 = rng[i - 1] <= np.min(rng[i - 7 : i])
            if (is_ib or is_nr7) and v[i] >= 1.25 * vol_ma[i]:
                if c[i] > h[i - 1] and c[i] > o[i]:
                    d, sl_px = 1, l[i - 1] - 0.35 * a
                elif c[i] < l[i - 1] and c[i] < o[i]:
                    d, sl_px = -1, h[i - 1] + 0.35 * a

        elif spec.strategy == "DONCHIAN_PB":
            if not np.isfinite(adx[i]) or adx[i] < 20.0:
                continue
            hi20, lo20 = float(np.max(h[i - 22 : i - 2])), float(np.min(l[i - 22 : i - 2]))
            if c[i - 2] > hi20 and c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] > h[i - 1]:
                d, sl_px = 1, l[i - 1] - 0.40 * a
            elif c[i - 2] < lo20 and c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] < l[i - 1]:
                d, sl_px = -1, h[i - 1] + 0.40 * a

        elif spec.strategy == "SQUEEZE_BO":
            if not np.isfinite(bb_pct[i - 1]) or bb_pct[i - 1] > 0.25:
                continue
            hi12, lo12 = float(np.max(h[i - 12 : i])), float(np.min(l[i - 12 : i]))
            if c[i] > hi12 and (c[i] - o[i]) >= 0.60 * a:
                d, sl_px = 1, lo12 - 0.25 * a
            elif c[i] < lo12 and (o[i] - c[i]) >= 0.60 * a:
                d, sl_px = -1, hi12 + 0.25 * a

        elif spec.strategy == "BB_MIDBAND_ADX":
            if not np.isfinite(adx[i]) or adx[i] < 25.0 or not np.isfinite(sma20[i]):
                continue
            if c[i - 3] > sma20[i - 3] and l[i - 1] <= sma20[i - 1] and c[i - 1] > sma20[i - 1] and c[i] > o[i] and c[i] > h[i - 1]:
                d, sl_px = 1, l[i - 1] - 0.35 * a
            elif c[i - 3] < sma20[i - 3] and h[i - 1] >= sma20[i - 1] and c[i - 1] < sma20[i - 1] and c[i] < o[i] and c[i] < l[i - 1]:
                d, sl_px = -1, h[i - 1] + 0.35 * a

        elif spec.strategy == "DUAL_ATR_EXPANSION":
            if rng[i] >= 1.6 * a:
                pos_c = (c[i] - l[i]) / rng[i]
                if pos_c >= 0.78 and c[i] > float(np.max(h[i - 10 : i])):
                    d, sl_px = 1, l[i] - 0.25 * a
                elif pos_c <= 0.22 and c[i] < float(np.min(l[i - 10 : i])):
                    d, sl_px = -1, h[i] + 0.25 * a

        if d == 0:
            continue

        sp = float(sp_arr[i + 1])
        entry = float(o[i + 1]) + (sp if d == 1 else 0.0)
        risk = (entry - sl_px) if d == 1 else (sl_px - entry)
        if risk <= max(sp * 1.5, 0.5 * a) or risk > 3.8 * a:
            continue
        tp_px = custom_tp if custom_tp is not None else (entry + spec.rr * risk * d)
        reward = (tp_px - entry) if d == 1 else (entry - tp_px)
        eff_rr = reward / risk
        if eff_rr < 0.65:
            continue

        if spec.strategy == "WYCKOFF80_VPOC":
            used_day.add(int(days[i]))
        last_i = i

        # Simulate exit strictly causally (Worst-case SL before TP, real swap, EOD 03:30 Thai)
        sw_px = _swap_px_per_night(
            int(meta.get("swap_mode", 0)), float(meta.get("swap_long", 0.0)),
            float(meta.get("swap_short", 0.0)), point, tick_size, tick_value, d, entry,
        )
        sw_r_night = sw_px / risk
        swap_acc_r = 0.0
        prev_day = int(days[i + 1])
        exit_t = int(t_sec[min(i + 119, n_len - 1)])
        exit_px = float(c[min(i + 119, n_len - 1)])
        exit_reason = "MAX_HOLD"
        r_out: float | None = None

        for k in range(i + 1, min(i + 120, n_len)):
            cur_day = int(days[k])
            if cur_day > prev_day:
                mult = 3 if int(wdays[k - 1]) == 2 else 1
                swap_acc_r += sw_r_night * mult
                prev_day = cur_day
            k_sp = float(sp_arr[k])
            if d == 1:
                if l[k] <= sl_px:
                    r_out, exit_px, exit_t, exit_reason = -1.0 + swap_acc_r, sl_px, int(t_sec[k]), "SL"
                    break
                if h[k] >= tp_px:
                    r_out, exit_px, exit_t, exit_reason = eff_rr + swap_acc_r, tp_px, int(t_sec[k]), "TP"
                    break
            else:
                if (h[k] + k_sp) >= sl_px:
                    r_out, exit_px, exit_t, exit_reason = -1.0 + swap_acc_r, sl_px, int(t_sec[k]), "SL"
                    break
                if (l[k] + k_sp) <= tp_px:
                    r_out, exit_px, exit_t, exit_reason = eff_rr + swap_acc_r, tp_px, int(t_sec[k]), "TP"
                    break
            if spec.force_eod and int(hrs[k]) >= 20 and int(mins[k]) >= 30:
                px = float(c[k]) + (0.0 if d == 1 else k_sp)
                rem = (px - entry) / risk if d == 1 else (entry - px) / risk
                r_out, exit_px, exit_t, exit_reason = float(rem) + swap_acc_r, px, int(t_sec[k]), "EOD_0330TH"
                break

        if r_out is None:
            rem = (exit_px - entry) / risk if d == 1 else (entry - exit_px) / risk
            r_out = float(rem) + swap_acc_r

        entry_t = int(t_sec[i + 1])
        usd_per_lot = (risk / max(tick_size, 1e-9)) * tick_value
        raw_lot = (capital * (risk_pct / 100.0)) / max(usd_per_lot, 1e-9)
        lot = round(max(vol_min, math.floor(raw_lot / vol_step) * vol_step), 2)
        risk_usd = round(lot * usd_per_lot, 2)
        pnl_usd = round(risk_usd * r_out, 2)
        hold_min = max(1, int((exit_t - entry_t) // 60))

        trades.append({
            "symbol": spec.symbol,
            "timeframe": spec.timeframe,
            "strategy": spec.strategy,
            "side": "BUY" if d == 1 else "SELL",
            "entry_epoch": entry_t,
            "exit_epoch": exit_t,
            "entry_time_th": fmt_thai(entry_t),
            "exit_time_th": fmt_thai(exit_t),
            "session_th": thai_session_label(entry_t),
            "hold_min": hold_min,
            "lot": lot,
            "entry_price": round(entry, digits),
            "sl": round(sl_px, digits),
            "tp": round(tp_px, digits),
            "exit_price": round(exit_px, digits),
            "exit_reason": exit_reason,
            "r_result": round(float(r_out), 3),
            "risk_usd": risk_usd,
            "pnl_usd": pnl_usd,
        })

    # Split IS (65%) / OOS (35%) with explicit Thai dates
    n_tr = len(trades)
    split_idx = int(n_tr * 0.65)
    for idx, tr in enumerate(trades):
        tr["split"] = "IS" if idx < split_idx else "OOS"

    def _agg(trs: list[dict[str, Any]]) -> dict[str, Any]:
        if not trs:
            return {"n": 0, "wr": 0.0, "avg_r": 0.0, "tot_r": 0.0, "pf": 0.0, "dd_r": 0.0, "tot_usd": 0.0}
        rs = np.array([x["r_result"] for x in trs], dtype=float)
        eq = np.cumsum(rs)
        dd = float((np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:] - eq).max())
        w, ls = rs[rs > 0].sum(), abs(rs[rs <= 0].sum())
        pf = float(w / ls) if ls > 1e-9 else 9.99
        return {
            "n": len(trs),
            "wr": round(float((rs > 0).mean() * 100.0), 1),
            "avg_r": round(float(rs.mean()), 3),
            "tot_r": round(float(rs.sum()), 2),
            "pf": round(pf, 2),
            "dd_r": round(dd, 2),
            "tot_usd": round(float(sum(x["pnl_usd"] for x in trs)), 2),
        }

    # Session breakdown (Thai time)
    sessions: dict[str, dict[str, Any]] = {}
    for tr in trades:
        sessions.setdefault(tr["session_th"], []).append(tr)
    session_stats = {k: _agg(v_list) for k, v_list in sorted(sessions.items())}

    data_start_th = fmt_thai(int(t_sec[0]))
    data_end_th = fmt_thai(int(t_sec[-1]))
    span_days = round(float((t_sec[-1] - t_sec[0]) / 86400.0), 1)
    split_time_th = trades[split_idx]["entry_time_th"] if 0 < split_idx < n_tr else data_end_th

    return {
        "spec": asdict(spec),
        "bars": n_len,
        "data_start_th": data_start_th,
        "data_end_th": data_end_th,
        "span_days": span_days,
        "split_time_th": split_time_th,
        "all": _agg(trades),
        "is": _agg(trades[:split_idx]),
        "oos": _agg(trades[split_idx:]),
        "sessions": session_stats,
        "trades": trades,
    }


def fetch_mt5_and_run(spec: AssetSpec, capital: float = 300.0, risk_pct: float = 1.0, bars_override: int | None = None) -> dict[str, Any]:
    if mt5 is None:
        raise RuntimeError("MetaTrader5 package is not installed")
    info = mt5.symbol_info(spec.symbol)
    if info is None:
        return {"spec": asdict(spec), "error": f"symbol_not_found:{spec.symbol}", "trades": []}
    if not info.visible:
        mt5.symbol_select(spec.symbol, True)
    tf_c = _TF_CONST[spec.timeframe]
    bars = int(bars_override) if bars_override else spec.bars
    rates = mt5.copy_rates_from_pos(spec.symbol, tf_c, 0, bars)
    if rates is None or len(rates) < 80:
        return {"spec": asdict(spec), "error": "no_rates", "trades": []}
    df = pd.DataFrame(rates)
    meta = {
        "point": float(info.point),
        "digits": int(info.digits),
        "tick_size": float(info.trade_tick_size),
        "tick_value": float(info.trade_tick_value),
        "volume_min": float(info.volume_min),
        "volume_step": float(info.volume_step),
        "spread": float(info.spread),
        "swap_mode": int(info.swap_mode),
        "swap_long": float(info.swap_long),
        "swap_short": float(info.swap_short),
    }
    return run_backtest_on_dataframe(spec, df, meta, capital=capital, risk_pct=risk_pct)


def build_html_report(results: list[dict[str, Any]], all_trades: list[dict[str, Any]], capital: float, out_path: Path) -> Path:
    """Generate a self-contained HTML report with explicit Thai timestamps and SVG Equity Curve."""
    ordered = sorted(all_trades, key=lambda x: x["entry_epoch"])
    eq_pts = [capital]
    for tr in ordered:
        eq_pts.append(round(eq_pts[-1] + tr["pnl_usd"], 2))
    min_eq, max_eq = min(eq_pts), max(eq_pts)
    span_eq = max(max_eq - min_eq, 1.0)
    w_svg, h_svg = 920, 220
    poly = " ".join(
        f"{(idx / max(len(eq_pts) - 1, 1)) * w_svg:.1f},{h_svg - ((val - min_eq) / span_eq) * (h_svg - 24) - 12:.1f}"
        for idx, val in enumerate(eq_pts)
    )

    summary_rows = []
    for r in results:
        if r.get("error"):
            continue
        sp = r["spec"]
        is_s, oos_s = r["is"], r["oos"]
        summary_rows.append(
            f"<tr><td><b>{html.escape(sp['symbol'])}</b></td><td>{sp['timeframe']}</td>"
            f"<td><code>{sp['strategy']}</code></td>"
            f"<td>{r['data_start_th']} &rarr; {r['data_end_th']} ({r['span_days']}d)</td>"
            f"<td>{r['split_time_th']}</td>"
            f"<td>{is_s['n']} | WR {is_s['wr']}% | {is_s['avg_r']:+.3f}R</td>"
            f"<td><b>{oos_s['n']} | WR {oos_s['wr']}% | {oos_s['avg_r']:+.3f}R | PF {oos_s['pf']}</b></td>"
            f"<td>{r['all']['tot_r']:+.2f}R (${r['all']['tot_usd']:+.2f})</td></tr>"
        )

    trade_rows = []
    for tr in ordered[-200:]:  # latest 200 trades for fast browser rendering
        cls = "win" if tr["r_result"] > 0 else "loss"
        trade_rows.append(
            f"<tr class='{cls}'><td>{tr['split']}</td><td><b>{tr['symbol']}</b></td><td>{tr['strategy']}</td>"
            f"<td>{tr['side']}</td><td>{tr['entry_time_th']}</td><td>{tr['exit_time_th']}</td>"
            f"<td>{tr['session_th']}</td><td>{tr['hold_min']}m</td>"
            f"<td>{tr['entry_price']}</td><td>{tr['sl']}</td><td>{tr['tp']}</td>"
            f"<td>{tr['exit_reason']}</td><td><b>{tr['r_result']:+.2f}R</b></td><td>${tr['pnl_usd']:+.2f}</td></tr>"
        )

    now_th = datetime.now(THAI_TZ).strftime("%Y-%m-%d %H:%M:%S (+07:00)")
    doc = f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8"><title>Multi-Asset Backtest Report (Thai Time)</title>
<style>
body{{font-family:Segoe UI,Tahoma,sans-serif;background:#0f172a;color:#e2e8f0;margin:20px;}}
h1,h2{{color:#38bdf8;}} table{{border-collapse:collapse;width:100%;margin:14px 0;font-size:13px;}}
th,td{{border:1px solid #334155;padding:6px 8px;text-align:left;}} th{{background:#1e293b;color:#93c5fd;}}
tr.win td:nth-child(13),tr.win td:nth-child(14){{color:#4ade80;}}
tr.loss td:nth-child(13),tr.loss td:nth-child(14){{color:#f87171;}}
.card{{background:#1e293b;padding:14px;border-radius:8px;margin-bottom:16px;}}
</style></head><body>
<h1>Multi-Asset Strictly Causal Backtest Report (เวลาไทย UTC+7)</h1>
<div class="card">สร้างรายงานเมื่อ: <b>{now_th}</b> | ทุนเริ่มต้น: <b>${capital:.2f}</b> | เทรดรวม: <b>{len(ordered)}</b> | Equity สุดท้าย: <b>${eq_pts[-1]:.2f}</b></div>
<div class="card"><h2>Portfolio Equity Curve (${min_eq:.2f} &ndash; ${max_eq:.2f})</h2>
<svg width="{w_svg}" height="{h_svg}" style="background:#0b1120;border-radius:6px;">
<polyline fill="none" stroke="#38bdf8" stroke-width="2" points="{poly}" />
</svg></div>
<h2>1. สรุปรายสินทรัพย์ (พร้อมช่วงเวลาข้อมูลและจุดแบ่ง IS / OOS ชัดเจน)</h2>
<table><tr><th>Symbol</th><th>TF</th><th>Strategy</th><th>Data Window (Thai Time)</th><th>OOS Start (Thai)</th><th>IS (65%)</th><th>OOS (35%)</th><th>Total</th></tr>
{''.join(summary_rows)}</table>
<h2>2. รายการเทรดล่าสุด 200 ไม้ (ระบุเวลาเข้า-ออกเป็นเวลาไทย UTC+7)</h2>
<table><tr><th>Split</th><th>Symbol</th><th>Strategy</th><th>Side</th><th>Entry (TH)</th><th>Exit (TH)</th><th>Session (TH)</th><th>Hold</th><th>Entry</th><th>SL</th><th>TP</th><th>Reason</th><th>R</th><th>USD</th></tr>
{''.join(trade_rows)}</table>
</body></html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def save_trades_csv(all_trades: list[dict[str, Any]], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(all_trades, key=lambda x: x["entry_epoch"])
    fields = [
        "split", "symbol", "timeframe", "strategy", "side",
        "entry_time_th", "exit_time_th", "session_th", "hold_min",
        "lot", "entry_price", "sl", "tp", "exit_price", "exit_reason",
        "r_result", "risk_usd", "pnl_usd",
    ]
    with out_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(ordered)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="MT5 Multi-Asset Backtester with Thai Timestamps")
    parser.add_argument("--symbols", type=str, default="", help="Comma-separated symbols (default: all 6 core assets)")
    parser.add_argument("--capital", type=float, default=300.0, help="Starting capital USD (default: 300)")
    parser.add_argument("--risk", type=float, default=1.0, help="Risk %% per trade (default: 1.0)")
    parser.add_argument("--bars", type=int, default=0, help="Override bar count (0 = default per asset)")
    args = parser.parse_args()

    wanted = {s.strip() for s in args.symbols.split(",") if s.strip()} if args.symbols else None
    specs = [s for s in DEFAULT_ASSETS if wanted is None or s.symbol in wanted]
    if not specs:
        print("No matching symbols in DEFAULT_ASSETS.")
        return 1

    if mt5 is None or not mt5.initialize():
        print("ERROR: Failed to initialize MT5 terminal.")
        return 1

    results: list[dict[str, Any]] = []
    all_trades: list[dict[str, Any]] = []
    try:
        print(f"=== MT5 MULTI-ASSET BACKTESTER (เวลาไทย UTC+7 | ทุนเริ่มต้น ${args.capital:.2f} | Risk {args.risk:.1f}%) ===")
        for sp in specs:
            r = fetch_mt5_and_run(sp, capital=args.capital, risk_pct=args.risk, bars_override=(args.bars or None))
            results.append(r)
            if r.get("error"):
                print(f"\n[{sp.symbol}] ERROR: {r['error']}")
                continue
            all_trades.extend(r["trades"])
            is_s, oos_s, all_s = r["is"], r["oos"], r["all"]
            print(f"\n[{sp.symbol} | {sp.timeframe} | {sp.strategy}] — {sp.description}")
            print(f"  ช่วงข้อมูล (เวลาไทย): {r['data_start_th']} -> {r['data_end_th']} ({r['span_days']} วัน, {r['bars']} แท่ง)")
            print(f"  จุดแบ่ง OOS (เวลาไทย): ตั้งแต่ {r['split_time_th']} เป็นต้นไป")
            print(f"  IS  (65%): N={is_s['n']:3d} | WR={is_s['wr']:5.1f}% | Avg={is_s['avg_r']:+.3f}R | Total={is_s['tot_r']:+6.2f}R | PF={is_s['pf']:.2f}")
            print(f"  OOS (35%): N={oos_s['n']:3d} | WR={oos_s['wr']:5.1f}% | Avg={oos_s['avg_r']:+.3f}R | Total={oos_s['tot_r']:+6.2f}R | PF={oos_s['pf']:.2f} | MaxDD={oos_s['dd_r']:.2f}R")
            print(f"  รวมทั้งหมด : N={all_s['n']:3d} | Total={all_s['tot_r']:+6.2f}R (${all_s['tot_usd']:+.2f})")
            print("  แยกตามช่วงเวลา (เวลาไทย):")
            for sess_name, st in r["sessions"].items():
                print(f"    - {sess_name:24s}: N={st['n']:3d} | WR={st['wr']:5.1f}% | Avg={st['avg_r']:+.3f}R | Total={st['tot_r']:+6.2f}R")
    finally:
        mt5.shutdown()

    ts_tag = datetime.now(THAI_TZ).strftime("%Y%m%d_%H%M%S")
    csv_path = save_trades_csv(all_trades, REPORT_DIR / f"backtest_trades_{ts_tag}.csv")
    html_path = build_html_report(results, all_trades, args.capital, REPORT_DIR / "backtest_report_latest.html")
    print(f"\n=== บันทึกรายงานเรียบร้อย ===")
    print(f"  CSV Trade Log : {csv_path}")
    print(f"  HTML Report   : {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
