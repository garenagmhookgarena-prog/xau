#!/usr/bin/env python
"""Tick-Rule Delta collector (Phase 2 - Batch 1, item 4).

Goal: replace the *close-location proxy* used on OHLC-only CSV data with a real
per-bar tick-rule delta accumulated day by day from MT5, so future research can
validate (or retire) the proxy without re-downloading history.

What is stored per day and timeframe
------------------------------------
``data/<symbol>/<TF>/<YYYY>/<symbol>_<TF>_<YYYY-MM-DD>.csv.gz``
    one row per **closed** bar of that UTC day:
    time_utc, bar_server_epoch, o/h/l/c, tick_volume (broker),
    tick_count (ticks actually matched), buy_ticks, sell_ticks,
    delta, delta_ratio, cvd (cumulative delta from the day open),
    spread_mean_usd, proxy_delta, proxy_delta_ratio, mid_open/mid_close

``meta/manifest.jsonl``
    append-only provenance line per (symbol, tf, day): row counts, matched
    ticks, coverage %, Spearman(proxy, tick-rule), sha256 of the file, MT5 build,
    collection timestamp.  This is what makes the store auditable.

``meta/daily_rollup.csv``
    one row per day: total delta, buy/sell ticks, mean spread, proxy correlation.
    Cheap input for a future "proxy still valid?" check.

``meta/state.json``
    last run summary (days collected, skipped, failed).

Honest caveats (kept in the data, not hidden)
---------------------------------------------
* MT5's ``tick_volume`` is the broker's tick count, not traded contracts; the
  tick-rule delta is an *aggressor-side estimate* from bid/ask mid moves
  (zero-change ticks inherit the previous direction).  It is NOT real order flow
  and NOT a volume delta in contracts.
* Bars are matched by their raw MT5 (server) epoch, exactly like
  ``app``/Phase-1 code; the UTC columns are produced with the same EU-DST rule
  (``hub.core.server_to_utc``) used everywhere else.
* Days are written only when the terminal returned both rates and ticks.  A day
  with no data is recorded in the manifest as ``status=no_data`` - never padded.

Usage
-----
    python collect_tick_rule_delta.py --days-back 5
    python collect_tick_rule_delta.py --date 2026-12-03
    python collect_tick_rule_delta.py --start 2026-11-01 --end 2026-11-30 --tf M5,M15
    python collect_tick_rule_delta.py --days-back 90 --force
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUB = HERE.parents[1]  # research_hub/
sys.path.insert(0, str(HUB))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub.core import close_location_delta, server_to_utc, spearman  # noqa: E402

ROOT = HERE
DATA = ROOT / "data"
META = ROOT / "meta"
LOGS = ROOT / "logs"

TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
TF_CONST = {"M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15", "H1": "TIMEFRAME_H1"}


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / f"collect_{datetime.now(timezone.utc):%Y%m%d}.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def connect(mt5, terminal: str):
    if not mt5.initialize(path=terminal, timeout=90000):
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    info = mt5.terminal_info()
    return {
        "build": int(getattr(info, "build", 0)) if info else None,
        "company": getattr(info, "company", None) if info else None,
        "path": getattr(info, "path", None) if info else None,
    }


def tick_rule_direction(mid: np.ndarray) -> np.ndarray:
    """+1 uptick / -1 downtick; zero-move ticks inherit the previous direction."""
    diffs = np.diff(mid, prepend=mid[0] if len(mid) else 0.0)
    dirs = np.sign(diffs)
    nz = np.flatnonzero(dirs != 0)
    if len(nz) == 0:
        return np.zeros_like(dirs)
    filled = np.empty_like(dirs)
    for a, b in zip(nz, np.append(nz[1:], len(dirs))):
        filled[a:b] = dirs[a]
    filled[nz[0]:] = np.where(filled[nz[0]:] == 0, dirs[nz[0]], filled[nz[0]:])
    filled[: nz[0]] = dirs[nz[0]]
    return filled


def collect_day(mt5, symbol: str, tf: str, day: datetime, max_ticks: int) -> dict:
    """Collect one UTC day for one symbol/timeframe. Returns a manifest row."""
    utc_start = day.replace(tzinfo=timezone.utc)
    utc_end = utc_start + timedelta(days=1)
    tf_const = getattr(mt5, TF_CONST[tf])

    # Pad the request window by more than the max EU-DST offset (3h) so the
    # fetch is correct whether the terminal interprets the bounds as UTC or
    # server time; the UTC filter below is what actually defines the day.
    rates = mt5.copy_rates_range(symbol, tf_const, utc_start - timedelta(days=1),
                                 utc_end + timedelta(days=1))
    if rates is None or len(rates) == 0:
        return {"status": "no_data", "reason": "no rates", "day": utc_start.date().isoformat()}
    bars = pd.DataFrame(rates).sort_values("time").reset_index(drop=True)
    bars["time"] = bars["time"].astype(np.int64)

    ticks_parts = []
    got = 0
    chunk_start = utc_start - timedelta(hours=2)
    while chunk_start < utc_end + timedelta(hours=5):
        chunk_end = min(chunk_start + timedelta(hours=6), utc_end + timedelta(hours=5))
        ticks = mt5.copy_ticks_range(symbol, chunk_start, chunk_end, mt5.COPY_TICKS_ALL)
        if ticks is not None and len(ticks):
            ticks_parts.append(pd.DataFrame(ticks))
            got += len(ticks)
            if got >= max_ticks:
                log(f"  {symbol} {tf} {utc_start.date()}: tick budget {max_ticks} reached, "
                    f"truncating at {got} ticks")
                break
        chunk_start = chunk_end
    if not ticks_parts:
        return {"status": "no_data", "reason": "no ticks", "day": utc_start.date().isoformat()}

    tk = pd.concat(ticks_parts, ignore_index=True)
    for col in ("time", "time_msc", "bid", "ask", "last", "volume"):
        if col not in tk.columns:
            tk[col] = 0
    tk = tk.sort_values("time_msc").drop_duplicates("time_msc").reset_index(drop=True)

    # ---- UTC filter (server epoch -> UTC via the shared EU-DST rule) ----
    tk_utc = server_to_utc(pd.to_datetime(tk["time"].to_numpy(), unit="s"))
    utc_lo, utc_hi = int(utc_start.timestamp()), int(utc_end.timestamp())
    in_day = (tk_utc >= utc_lo) & (tk_utc < utc_hi)
    tk = tk.loc[in_day].reset_index(drop=True)
    if tk.empty:
        return {"status": "no_data", "reason": "no ticks in UTC day", "day": utc_start.date().isoformat()}

    bid = tk["bid"].to_numpy(dtype=np.float64)
    ask = tk["ask"].to_numpy(dtype=np.float64)
    mid = 0.5 * (bid + ask)
    dirs = tick_rule_direction(mid)
    spread = ask - bid
    tick_epoch = tk["time"].to_numpy(dtype=np.int64)

    # ---- select the bars whose UTC open falls inside the day ----
    bars_utc = server_to_utc(pd.to_datetime(bars["time"].to_numpy(), unit="s"))
    bar_in_day = (bars_utc >= utc_lo) & (bars_utc < utc_hi)
    bars = bars.loc[bar_in_day].reset_index(drop=True)
    if bars.empty:
        return {"status": "no_data", "reason": "no bars in UTC day", "day": utc_start.date().isoformat()}
    bars_utc = bars_utc[bar_in_day]

    # ---- map every tick to its bar using the raw (server) epoch ----
    bar_t = bars["time"].to_numpy(dtype=np.int64)
    bidx = np.searchsorted(bar_t, tick_epoch, side="right") - 1
    ok = (bidx >= 0) & (bidx < len(bar_t))

    n_bars = len(bars)
    tick_count = np.bincount(bidx[ok], minlength=n_bars)
    buy = np.bincount(bidx[ok], weights=(dirs[ok] > 0).astype(np.float64), minlength=n_bars)
    sell = np.bincount(bidx[ok], weights=(dirs[ok] < 0).astype(np.float64), minlength=n_bars)
    delta = buy - sell
    spread_sum = np.bincount(bidx[ok], weights=spread[ok], minlength=n_bars)
    with np.errstate(invalid="ignore", divide="ignore"):
        spread_mean = np.where(tick_count > 0, spread_sum / np.maximum(tick_count, 1), np.nan)
    mid_open = np.full(n_bars, np.nan)
    mid_close = np.full(n_bars, np.nan)
    for b in np.unique(bidx[ok]):
        m = bidx[ok] == b
        mid_open[b] = mid[ok][m][0]
        mid_close[b] = mid[ok][m][-1]

    frame = pd.DataFrame({
        "time_utc": pd.to_datetime(bars_utc, unit="s", utc=True).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bar_server_epoch": bar_t,
        "open": bars["open"].to_numpy(dtype=np.float64),
        "high": bars["high"].to_numpy(dtype=np.float64),
        "low": bars["low"].to_numpy(dtype=np.float64),
        "close": bars["close"].to_numpy(dtype=np.float64),
        "tick_volume": bars["tick_volume"].to_numpy(dtype=np.float64),
        "tick_count": tick_count.astype(np.int64),
        "buy_ticks": buy.astype(np.int64),
        "sell_ticks": sell.astype(np.int64),
        "delta": delta.astype(np.int64),
        "delta_ratio": np.where(tick_count > 0, delta / np.maximum(tick_count, 1), np.nan),
        "cvd": np.cumsum(delta).astype(np.int64),
        "spread_mean_usd": np.round(spread_mean, 5),
        "mid_open": np.round(mid_open, 3),
        "mid_close": np.round(mid_close, 3),
        "proxy_delta": np.nan,
        "proxy_delta_ratio": np.nan,
    })

    # ---- validate the OHLC close-location proxy against the real tick rule ----
    proxy = close_location_delta(bars)
    frame["proxy_delta"] = np.round(proxy, 3)
    abs_mean = pd.Series(np.abs(proxy)).rolling(20, min_periods=10).mean().shift(1)
    frame["proxy_delta_ratio"] = np.round(
        proxy / np.maximum(abs_mean.to_numpy(dtype=np.float64), 1e-6), 4)
    keep = tick_count > 20
    rho = spearman(proxy[keep], delta[keep]) if keep.sum() >= 3 else float("nan")

    out_dir = DATA / symbol / tf / f"{utc_start.year:04d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{symbol}_{tf}_{utc_start.date().isoformat()}.csv.gz"
    with gzip.open(out_path, "wt", encoding="utf-8", newline="") as fh:
        frame.to_csv(fh, index=False)

    matched = int(ok.sum())
    return {
        "status": "ok",
        "day": utc_start.date().isoformat(),
        "symbol": symbol,
        "tf": tf,
        "file": str(out_path.relative_to(ROOT)),
        "sha256": sha256_file(out_path),
        "bars": int(n_bars),
        "bars_total_day": int(len(bars)),
        "ticks_fetched": int(got),
        "ticks_in_day": int(len(tk)),
        "ticks_matched_to_bars": matched,
        "bar_match_pct": round(100.0 * matched / max(1, len(tk)), 2),
        "bars_with_20plus_ticks": int(keep.sum()),
        "spearman_proxy_vs_tickrule": round(float(rho), 3) if rho == rho else None,
        "delta_sum": int(delta.sum()),
        "buy_ticks": int(buy.sum()),
        "sell_ticks": int(sell.sum()),
        "spread_mean_usd": round(float(np.nanmean(spread)), 5) if len(spread) else None,
    }


def append_manifest(row: dict) -> None:
    META.mkdir(parents=True, exist_ok=True)
    with open(META / "manifest.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def append_rollup(rows: list[dict]) -> None:
    if not rows:
        return
    META.mkdir(parents=True, exist_ok=True)
    path = META / "daily_rollup.csv"
    df = pd.DataFrame(rows)
    header = not path.exists()
    df.to_csv(path, mode="a", header=header, index=False, encoding="utf-8-sig")


def existing_days(symbol: str, tf: str) -> set[str]:
    found = set()
    for path in (DATA / symbol / tf).glob("*/*.csv.gz"):
        # name is <symbol>_<TF>_<YYYY-MM-DD>.csv.gz -> strip BOTH suffixes
        base = path.name.split(".")[0]
        parts = base.split("_")
        if len(parts) >= 3:
            found.add(parts[-1])
    return found


def day_range(args) -> list[datetime]:
    if args.date:
        d = datetime.fromisoformat(args.date)
        return [datetime(d.year, d.month, d.day)]
    if args.start:
        start = datetime.fromisoformat(args.start)
        end = datetime.fromisoformat(args.end) if args.end else datetime.now(timezone.utc).date()
        if isinstance(end, datetime):
            end_d = end.date()
        else:
            end_d = end
        days = []
        cur = start.date()
        while cur <= end_d:
            days.append(datetime(cur.year, cur.month, cur.day))
            cur += timedelta(days=1)
        return days
    today = datetime.now(timezone.utc).date()
    return [datetime.combine(today - timedelta(days=i), datetime.min.time())
            for i in range(args.days_back, 0, -1)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Collect real tick-rule delta per bar/day from MT5.")
    ap.add_argument("--symbol", default="XAUUSDm")
    ap.add_argument("--tf", default="M5,M15", help="comma list, M5/M15/H1")
    ap.add_argument("--date", help="single UTC day, YYYY-MM-DD")
    ap.add_argument("--start", help="first UTC day, YYYY-MM-DD")
    ap.add_argument("--end", help="last UTC day, YYYY-MM-DD (default: today)")
    ap.add_argument("--days-back", type=int, default=3, help="collect the last N UTC days")
    ap.add_argument("--force", action="store_true", help="re-collect days that already exist")
    ap.add_argument("--max-ticks-per-day", type=int, default=4_000_000)
    ap.add_argument("--terminal", default=TERMINAL)
    ap.add_argument("--sleep", type=float, default=0.5, help="pause between days (terminal friendliness)")
    args = ap.parse_args()

    for d in (DATA, META, LOGS):
        d.mkdir(parents=True, exist_ok=True)

    tfs = [t.strip() for t in args.tf.split(",") if t.strip()]
    bad = [t for t in tfs if t not in TF_CONST]
    if bad:
        raise SystemExit(f"unsupported tf: {bad}")

    import MetaTrader5 as mt5

    info = connect(mt5, args.terminal)
    log(f"MT5 connected build={info['build']} company={info['company']}")
    mt5.symbol_select(args.symbol, True)

    days = day_range(args)
    rows, ok_n, skip_n, fail_n = [], 0, 0, 0
    try:
        for tf in tfs:
            have = existing_days(args.symbol, tf)
            for day in days:
                key = day.date().isoformat()
                if key in have and not args.force:
                    log(f"  {args.symbol} {tf} {key}: exists, skip")
                    skip_n += 1
                    continue
                t0 = time.time()
                try:
                    row = collect_day(mt5, args.symbol, tf, day, args.max_ticks_per_day)
                except Exception as exc:
                    fail_n += 1
                    row = {"status": "error", "day": key, "symbol": args.symbol, "tf": tf,
                           "reason": str(exc), "trace": traceback.format_exc()}
                    log(f"  {args.symbol} {tf} {key}: ERROR {exc}")
                row.update({
                    "collected_at_utc": datetime.now(timezone.utc).isoformat(),
                    "mt5_build": info["build"],
                    "source": "MetaTrader5 copy_ticks_range(COPY_TICKS_ALL) + COPY_RATES",
                    "tick_rule": "mid-price tick rule, zero-move inherits previous direction",
                })
                append_manifest(row)
                if row["status"] == "ok":
                    ok_n += 1
                    rows.append(row)
                    log(f"  {args.symbol} {tf} {key}: {row['bars']} bars, "
                        f"{row['ticks_matched_to_bars']} ticks, "
                        f"rho(proxy,tickrule)={row['spearman_proxy_vs_tickrule']} "
                        f"({time.time()-t0:.1f}s)")
                elif row["status"] == "no_data":
                    log(f"  {args.symbol} {tf} {key}: no_data ({row.get('reason')})")
                time.sleep(args.sleep)
    finally:
        mt5.shutdown()

    append_rollup(rows)
    state = {
        "last_run_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": args.symbol,
        "timeframes": tfs,
        "days_requested": len(days),
        "collected": ok_n,
        "skipped": skip_n,
        "failed": fail_n,
        "mt5_build": info["build"],
        "total_delta_sum": int(sum(r["delta_sum"] for r in rows)) if rows else 0,
        "note": "one file per UTC day and timeframe; see manifest.jsonl for provenance",
    }
    (META / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"done: collected={ok_n} skipped={skip_n} failed={fail_n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
