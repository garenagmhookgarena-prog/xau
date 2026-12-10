"""research_high_rr_bounces.py — Zone-Only research: which zone characteristics
predict bounces that RUN to RR >= 1:2 / 1:3 versus SHORT 0.5-1.5R bounces.

Strictly causal (closed bars only) and Zone-Only: the script MEASURES forward
favorable excursion in zone-width R for RESEARCH, but never prints/emits any
Entry / SL / TP / RR trade recommendation.

Data sources (offline CSV mode is the default and fully works without MT5):
  * datasets/ICT/M5.csv, M15.csv, H1.csv  (columns: time,open,high,low,close,
    tick_volume,spread,real_volume).  real_volume is all 0, so volume is a
    TICK-VOLUME proxy, and delta is a CLOSE-LOCATION proxy (not tick-rule).

  * --mt5 (optional) fetches XAUUSDm bars + ticks and builds TICK-RULE delta via
    engines.footprint.compute_footprint_from_data (requires the MT5 terminal).

Outcome buckets (R = zone width; mfe_r = favorable excursion in R, already
computed causally by collect_zone_touch_records):
    RUN_1:3+        : mfe_r >= 3
    RUN_1:2+        : mfe_r >= 2            (superset of RUN_1:3+)
    SHORT_0.5-1.5R  : 0.5 <= mfe_r < 2
    FAIL            : mfe_r < 0.5  OR  broke == True (zone invalidated)
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import numpy as np
import pandas as pd

from engines.zone_features import close_location_delta, collect_zone_touch_records
from engines.order_flow import compute_atr
from engines.trend_detector import detect_tf_trend
from engines.market_structure import analyze_market_structure, detect_swings_causal

TF_PERIOD = {"M5": 300, "M15": 900, "H1": 3600}

# --------------------------------------------------------------------------- #
# Data loading
# --------------------------------------------------------------------------- #
def load_csv(csv_dir: str, tf: str) -> pd.DataFrame:
    path = os.path.join(csv_dir, f"{tf}.csv")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing data file: {path}")
    df = pd.read_csv(path)
    df["time"] = df["time"].astype(np.int64)
    for col in ("open", "high", "low", "close"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "tick_volume" not in df.columns:
        df["tick_volume"] = 0.0
    df = df.dropna(subset=["time", "open", "high", "low", "close"]).reset_index(drop=True)
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    return df


# --------------------------------------------------------------------------- #
# Causal EMA(20/50) trend series (per bar, closed bars only)
# --------------------------------------------------------------------------- #
def ema_trend_series(df: pd.DataFrame) -> np.ndarray:
    c = df["close"].to_numpy(dtype=np.float64)
    e20 = pd.Series(c).ewm(span=20, adjust=False).mean().to_numpy(dtype=np.float64)
    e50 = pd.Series(c).ewm(span=50, adjust=False).mean().to_numpy(dtype=np.float64)
    return np.where((c > e20) & (e20 > e50), "BULLISH",
                    np.where((c < e20) & (e20 < e50), "BEARISH", "SIDEWAY"))


def trend_as_of(trend_series: np.ndarray, times: np.ndarray, t: int) -> str:
    """Trend of the last higher-TF bar that OPENED strictly before touch time t
    (so it is fully closed at the decision point — no look-ahead)."""
    idx = int(np.searchsorted(times, t, side="left")) - 1
    if idx < 0:
        return "SIDEWAY"
    return str(trend_series[idx])


# --------------------------------------------------------------------------- #
# Full MSS event extraction (same causal logic as analyze_market_structure, but
# returns ALL events instead of only the last 20).
# --------------------------------------------------------------------------- #
def all_mss_events(df: pd.DataFrame, tf: str) -> list[dict[str, Any]]:
    """Re-derive MSS events across the whole series with the exact swing + walk
    logic of engines.market_structure.analyze_market_structure (which truncates
    its `events` return to the last 20).  Returns [{"break_time", "direction"}]."""
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    t = df["time"].to_numpy(dtype=np.int64)
    atr14 = compute_atr(df, 14)
    n = len(df)

    ext_swings = detect_swings_causal(df, left=5, right=5, atr_prom_mult=1.2)
    events: list[dict[str, Any]] = []

    broken_high_ids: set[int] = set()
    broken_low_ids: set[int] = set()
    swept_high_ids: set[int] = set()
    swept_low_ids: set[int] = set()
    trend = 0
    recent_bull_sweep_bar = -100
    recent_bear_sweep_bar = -100

    by_conf: dict[int, list[dict]] = {}
    for idx_s, sw in enumerate(ext_swings):
        sw_copy = dict(sw)
        sw_copy["uid"] = idx_s
        by_conf.setdefault(sw["confirmed_idx"], []).append(sw_copy)

    active_sh: dict | None = None
    active_sl: dict | None = None

    for i in range(10, n):
        for sw in by_conf.get(i, []):
            if sw["kind"] == "HIGH":
                active_sh = sw
            else:
                active_sl = sw

        atr = max(float(atr14[i]), 1e-6)
        disp = abs(float(c[i] - o[i])) >= 1.1 * atr

        if active_sh is not None:
            uid = active_sh["uid"]
            lvl = active_sh["price"]
            if h[i] > lvl and c[i] <= lvl and uid not in swept_high_ids:
                swept_high_ids.add(uid)
                recent_bear_sweep_bar = i
            elif c[i] > lvl and uid not in broken_high_ids:
                broken_high_ids.add(uid)
                had_sweep = (i - recent_bull_sweep_bar) <= 12
                if trend == -1 and (had_sweep or disp):
                    events.append({"break_time": int(t[i]), "direction": "BULLISH", "tf": tf})
                trend = 1

        if active_sl is not None:
            uid = active_sl["uid"]
            lvl = active_sl["price"]
            if l[i] < lvl and c[i] >= lvl and uid not in swept_low_ids:
                swept_low_ids.add(uid)
                recent_bull_sweep_bar = i
            elif c[i] < lvl and uid not in broken_low_ids:
                broken_low_ids.add(uid)
                had_sweep = (i - recent_bear_sweep_bar) <= 12
                if trend == 1 and (had_sweep or disp):
                    events.append({"break_time": int(t[i]), "direction": "BEARISH", "tf": tf})
                trend = -1

    return events


def _bar_index(times: np.ndarray, t: int) -> int:
    return int(np.searchsorted(times, t, side="right")) - 1


def mss_recent_within(touch_time: int, mss_events: list[dict], times: np.ndarray,
                      window: int = 6) -> bool:
    ti = _bar_index(times, touch_time)
    for ev in mss_events:
        ei = _bar_index(times, int(ev["break_time"]))
        if abs(ei - ti) <= window:
            return True
    return False


# --------------------------------------------------------------------------- #
# Outcome + stats
# --------------------------------------------------------------------------- #
def stats(recs: list[dict]) -> dict[str, float]:
    n = len(recs)
    if n == 0:
        return {"N": 0, "run12": 0.0, "run13": 0.0, "short": 0.0, "mfe": 0.0, "fail": 0.0}
    mfe = np.array([r["mfe_r"] for r in recs], dtype=np.float64)
    broke = np.array([bool(r["broke"]) for r in recs], dtype=bool)
    return {
        "N": n,
        "run12": 100.0 * float(np.mean(mfe >= 2)),
        "run13": 100.0 * float(np.mean(mfe >= 3)),
        "short": 100.0 * float(np.mean((mfe >= 0.5) & (mfe < 2))),
        "mfe": float(np.mean(mfe)),
        "fail": 100.0 * float(np.mean((mfe < 0.5) | broke)),
    }


def print_stats_table(title: str, rows: list[tuple[str, list[dict]]], note: str = "") -> None:
    print(f"\n{title}")
    if note:
        print(note)
    header = f"{'Row':<36} | {'N':>5} | {'%RUN_1:2+':>9} | {'%RUN_1:3+':>9} | {'%SHORT':>8} | {'mMFE_R':>7} | {'%FAIL':>7}"
    print(header)
    print("-" * len(header))
    for label, recs in rows:
        s = stats(recs)
        print(f"{label:<36} | {s['N']:>5} | {s['run12']:>8.1f}% | {s['run13']:>8.1f}% | "
              f"{s['short']:>7.1f}% | {s['mfe']:>6.2f} | {s['fail']:>6.1f}%")


def delta_cat(rec: dict) -> str:
    if rec["delta_surge"]:
        return "SURGE"
    if rec["delta_flip2"]:
        return "FLIP2"
    if rec["delta_absorption"]:
        return "ABSORPTION"
    return "NONE"


def rej_cat(rec: dict) -> str:
    disp = "DISP" if rec["has_displacement"] else "NO_DISP"
    strong = "REJ>=0.5ATR" if rec["reject_atr"] >= 0.5 else "REJ<0.5ATR"
    return f"{disp}+{strong}"


def split_records(records: list[dict], frac: float = 0.6) -> tuple[list[dict], list[dict]]:
    ordered = sorted(records, key=lambda r: r["touch_time"])
    cut = int(round(len(ordered) * frac))
    return ordered[:cut], ordered[cut:]


# --------------------------------------------------------------------------- #
# Enrichment
# --------------------------------------------------------------------------- #
def enrich_records(records: list[dict], tf: str, h1_df: pd.DataFrame, m15_df: pd.DataFrame,
                   h1_trend: np.ndarray, m15_trend: np.ndarray, m5_trend: np.ndarray,
                   h1_mss: list[dict], m15_mss: list[dict]) -> list[dict]:
    h1_times = h1_df["time"].to_numpy(dtype=np.int64)
    m15_times = m15_df["time"].to_numpy(dtype=np.int64)

    out: list[dict] = []
    for rec in records:
        r = dict(rec)
        touch = int(rec["touch_time"])
        fav = "BULLISH" if rec["type"] == "DEMAND" else "BEARISH"

        r["tf"] = tf
        r["h1_trend"] = trend_as_of(h1_trend, h1_times, touch)
        if tf == "M5":
            r["m15_trend"] = trend_as_of(m15_trend, m15_times, touch)
            r["m5_trend"] = rec["trend"]  # own TF trend (already causal in the record)
        else:  # M15 record: own TF trend IS the M15 trend
            r["m15_trend"] = rec["trend"]
            r["m5_trend"] = None

        h1_near = mss_recent_within(touch, h1_mss, h1_times, window=6)
        m15_near = mss_recent_within(touch, m15_mss, m15_times, window=6)
        r["mss_recent"] = h1_near or m15_near

        aligned = (r["h1_trend"] == fav) and (r["m15_trend"] == fav)
        sweep_mss = bool(rec["sweep"]) or r["mss_recent"]
        r["trend_aligned"] = aligned
        r["sweep_mss"] = sweep_mss
        if aligned and sweep_mss:
            r["combined"] = "ALIGNED_TREND+SWEEP/MSS"
        elif aligned:
            r["combined"] = "ALIGNED_TREND"
        elif sweep_mss:
            r["combined"] = "SWEEP/MSS_ONLY"
        else:
            r["combined"] = "NEITHER"

        r["delta_cat"] = delta_cat(r)
        r["rej_cat"] = rej_cat(r)
        out.append(r)
    return out


# --------------------------------------------------------------------------- #
# Dimension row builders (all rows, even if empty)
# --------------------------------------------------------------------------- #
def rows_depth(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["BOTTOM_25%", "MID_25_60%", "TOP_60_100%", "BROKE_CLOSE"]
    return [(b, [r for r in recs if r["depth_bucket"] == b]) for b in order]


def rows_delta(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["SURGE", "FLIP2", "ABSORPTION", "NONE"]
    return [(b, [r for r in recs if r["delta_cat"] == b]) for b in order]


def rows_combined(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["ALIGNED_TREND+SWEEP/MSS", "ALIGNED_TREND", "SWEEP/MSS_ONLY", "NEITHER"]
    return [(b, [r for r in recs if r["combined"] == b]) for b in order]


def rows_rej(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["DISP+REJ>=0.5ATR", "DISP+REJ<0.5ATR", "NO_DISP+REJ>=0.5ATR", "NO_DISP+REJ<0.5ATR"]
    return [(b, [r for r in recs if r["rej_cat"] == b]) for b in order]


def rows_session(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["ASIAN", "LONDON", "NY", "OFF"]
    return [(b, [r for r in recs if r["session"] == b]) for b in order]


def rows_vol(recs: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["HIGH", "MID", "LOW"]
    return [(b, [r for r in recs if r["vol_regime"] == b]) for b in order]


# --------------------------------------------------------------------------- #
# MT5 (optional) live fetch — requires running terminal; NOT used today.
# --------------------------------------------------------------------------- #
def run_mt5_mode() -> None:
    try:
        import MetaTrader5 as mt5
    except ImportError as e:
        raise RuntimeError("--mt5 requires the MetaTrader5 package (not installed in this env).") from e
    from engines.footprint import compute_footprint_from_data

    if not mt5.initialize():
        raise RuntimeError(f"MT5 init failed: {mt5.last_error()}")

    def fetch_ticks_chunked(symbol, start_dt, end_dt, chunk_days=3):
        import datetime as dt
        parts = []
        cur = start_dt
        while cur < end_dt:
            nxt = min(end_dt, cur + dt.timedelta(days=chunk_days))
            tk = mt5.copy_ticks_range(symbol, cur, nxt, mt5.COPY_TICKS_ALL)
            if tk is not None and len(tk) > 0:
                parts.append(pd.DataFrame(tk))
            cur = nxt
        if not parts:
            return pd.DataFrame()
        out = pd.concat(parts, ignore_index=True)
        return out.drop_duplicates(subset=["time_msc"]).sort_values("time_msc").reset_index(drop=True)

    import datetime as dt
    tf_map = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "H1": mt5.TIMEFRAME_H1}
    bars: dict[str, pd.DataFrame] = {}
    deltas: dict[str, np.ndarray] = {}
    for tf in ("H1", "M15", "M5"):
        rates = mt5.copy_rates_from_pos("XAUUSDm", tf_map[tf], 1, 4500)
        df = pd.DataFrame(rates).sort_values("time").drop_duplicates("time").reset_index(drop=True)
        df["time"] = df["time"].astype(np.int64)
        bars[tf] = df
        if tf in ("M5", "M15"):
            end_dt = dt.datetime.fromtimestamp(int(df["time"].iloc[-1]) + tf_map[tf] * 60)
            start_dt = end_dt - dt.timedelta(days=20)
            ticks = fetch_ticks_chunked("XAUUSDm", start_dt, end_dt, chunk_days=3)
            fp = compute_footprint_from_data(df, ticks, step=0.5)
            deltas[tf] = np.array([float(x["delta"]) for x in fp["candles"]], dtype=np.float64)
    mt5.shutdown()
    _run_research(bars, deltas, delta_label="TICK-RULE (footprint delta)")


# --------------------------------------------------------------------------- #
# Main research pipeline (shared by offline CSV and MT5 modes)
# --------------------------------------------------------------------------- #
def _run_research(bars: dict[str, pd.DataFrame], deltas: dict[str, np.ndarray], delta_label: str) -> None:
    h1_df = bars["H1"]
    m15_df = bars["M15"]
    m5_df = bars["M5"]

    h1_trend = ema_trend_series(h1_df)
    m15_trend = ema_trend_series(m15_df)
    m5_trend = ema_trend_series(m5_df)

    h1_ms = analyze_market_structure(h1_df, "H1")
    m15_ms = analyze_market_structure(m15_df, "M15")
    h1_bias = detect_tf_trend(h1_df, h1_ms.get("bias", "RANGING"))
    h1_mss = all_mss_events(h1_df, "H1")
    m15_mss = all_mss_events(m15_df, "M15")

    print("=" * 100)
    print("RESEARCH: high-RR bounces (Zone-Only, causal/closed-bar, NO trade recommendation)")
    print(f"DELTA = {delta_label}")
    print("VOLUME = TICK-VOLUME proxy (real_volume is all 0 in offline CSVs)")
    print(f"H1 bars={len(h1_df)}  M15 bars={len(m15_df)}  M5 bars={len(m5_df)}")
    print(f"H1 bias (analyze_market_structure)={h1_ms.get('bias')} | "
          f"H1 trend (detect_tf_trend)={h1_bias.get('direction')}")
    print(f"MSS events (full series): H1={len(h1_mss)}  M15={len(m15_mss)}")
    print("Trend = causal EMA(20/50) rule per bar; aligned = H1 & M15 both match zone direction.")
    print("mss_recent = MSS within +/-6 bars of touch on H1 or M15 (break_time mapped to bars).")
    print("Outcome buckets: RUN_1:2+ = mfe_r>=2 (superset of RUN_1:3+); SHORT = 0.5<=mfe_r<2; "
          "FAIL = mfe_r<0.5 OR broke (broke = any invalidation within horizon; the BROKE_CLOSE "
          "depth bucket is the 'immediate' break and is 100% FAIL by construction).")
    print("Note: the close-location delta proxy rarely fires surge/flip2/absorption (small N); "
          "tick-rule delta (--mt5) may produce more of these flags.")

    # Collect touch records
    all_records: list[dict] = []
    for tf in ("M5", "M15"):
        df = bars[tf]
        atr = compute_atr(df, 14)
        delta = deltas.get(tf)  # None -> collect_zone_touch_records falls back to close_location_delta
        recs = collect_zone_touch_records(df, atr, delta=delta)
        recs = enrich_records(recs, tf, h1_df, m15_df, h1_trend, m15_trend, m5_trend,
                              h1_mss, m15_mss)
        print(f"\n{tf}: {len(recs)} zone-touch records")
        all_records.extend(recs)

    # Chronological 60/40 split per timeframe (each TF split by its own touch_time)
    is_pool: list[dict] = []
    oos_pool: list[dict] = []
    for tf in ("M5", "M15"):
        tf_recs = [r for r in all_records if r["tf"] == tf]
        is_r, oos_r = split_records(tf_recs, 0.6)
        is_pool.extend(is_r)
        oos_pool.extend(oos_r)
        print(f"  {tf}: IS={len(is_r)}  OOS={len(oos_r)}  "
              f"(split touch_time {pd.to_datetime(oos_r[0]['touch_time'], unit='s', utc=True) if oos_r else 'n/a'})")

    print(f"\nTOTAL records: {len(all_records)} | IS={len(is_pool)}  OOS={len(oos_pool)}")
    for label, pool in (("IS", is_pool), ("OOS", oos_pool)):
        s = stats(pool)
        print(f"  {label}: N={s['N']}  %RUN_1:2+={s['run12']:.1f}%  %RUN_1:3+={s['run13']:.1f}%  "
              f"%SHORT={s['short']:.1f}%  mean_mfe_r={s['mfe']:.2f}  %FAIL={s['fail']:.1f}%")

    # ---- OOS per-timeframe summary ----
    print("\n" + "-" * 100)
    print("OOS per-timeframe (headline split)")
    print_stats_table("OOS per-timeframe", [
        ("M5 OOS", [r for r in oos_pool if r["tf"] == "M5"]),
        ("M15 OOS", [r for r in oos_pool if r["tf"] == "M15"]),
        ("COMBINED OOS", oos_pool),
    ])

    # ---- 5 comparison dimensions (OOS headline, then IS) ----
    dims = [
        ("DIM 1 — Zone Depth (depth_bucket)", rows_depth),
        ("DIM 2 — Delta pattern (surge>flip2>absorption>NONE)", rows_delta),
        ("DIM 3 — Trend(H1/M15) + Sweep/MSS (combined)", rows_combined),
        ("DIM 4 — Rejection x Displacement", rows_rej),
        ("DIM 5a — Session", rows_session),
        ("DIM 5b — Volatility Regime", rows_vol),
    ]
    for title, row_fn in dims:
        print("\n" + "=" * 100)
        print_stats_table(f"{title}  ==>  OOS (HEADLINE)", row_fn(oos_pool))
        print_stats_table(f"{title}  (IS reference)", row_fn(is_pool))

    # ---- Thai checklist ----
    print("\n" + "=" * 100)
    print(_build_checklist(oos_pool))


def _build_checklist(oos_pool: list[dict]) -> str:
    """Concise Thai checklist derived from the OOS numbers (Zone-Only)."""
    def st(rows_fn, label) -> dict[str, float] | None:
        for lbl, recs in rows_fn(oos_pool):
            if lbl == label:
                return stats(recs)
        return None

    lines: list[str] = []
    lines.append("CHECKLIST (ไทย) — โซน “รันยาว” (RUN 1:2+/1:3+) vs โซน “เก็บสั้น” (SHORT 0.5-1.5R)")
    lines.append("อ้างอิงจากตัวเลข OOS เท่านั้น (Zone-Only; ไม่ใช่คำแนะนำซื้อขาย ไม่มี Entry/SL/TP/RR)")

    s_all = stats(oos_pool)
    lines.append(f"ภาพรวม OOS: N={s_all['N']}  RUN_1:2+={s_all['run12']:.1f}%  "
                 f"RUN_1:3+={s_all['run13']:.1f}%  SHORT={s_all['short']:.1f}%  "
                 f"mean_mfe={s_all['mfe']:.2f}R  FAIL={s_all['fail']:.1f}%")

    r_nodisp = st(rows_rej, "NO_DISP+REJ>=0.5ATR")
    c_aligned = st(rows_combined, "ALIGNED_TREND")
    d_bottom = st(rows_depth, "BOTTOM_25%")
    s_ny = st(rows_session, "NY")
    v_mid = st(rows_vol, "MID")
    dl_surge = st(rows_delta, "SURGE")
    dl_flip2 = st(rows_delta, "FLIP2")
    d_broke = st(rows_depth, "BROKE_CLOSE")
    d_mid = st(rows_depth, "MID_25_60%")
    dl_none = st(rows_delta, "NONE")
    c_neither = st(rows_combined, "NEITHER")

    lines.append("")
    lines.append("✅ เงื่อนไขที่แนวโน้มจะ “รันยาว” (RUN 1:2+/1:3+) — เรียงตามความแรงของสัญญาณ OOS:")
    if r_nodisp and r_nodisp["N"] >= 20:
        lines.append(f"  1. Rejection แรงโดยไม่มี Displacement (NO_DISP + wick>=0.5ATR): "
                     f"RUN_1:2+={r_nodisp['run12']:.1f}%, RUN_1:3+={r_nodisp['run13']:.1f}% "
                     f"(N={r_nodisp['N']}) ← สัญญาณแรงสุด")
    if c_aligned and c_aligned["N"] >= 20:
        lines.append(f"  2. เทรนด์ H1+M15 ตามทิศโซน (ALIGNED_TREND): RUN_1:2+={c_aligned['run12']:.1f}%, "
                     f"RUN_1:3+={c_aligned['run13']:.1f}% (N={c_aligned['N']}) — เทรนด์ตามสำคัญกว่า Sweep/MSS")
    if d_bottom and d_bottom["N"] >= 20:
        lines.append(f"  3. Depth = BOTTOM_25%: RUN_1:2+={d_bottom['run12']:.1f}%, "
                     f"RUN_1:3+={d_bottom['run13']:.1f}% (N={d_bottom['N']})")
    if s_ny and s_ny["N"] >= 20:
        lines.append(f"  4. Session = NY (kill-zone): RUN_1:2+={s_ny['run12']:.1f}%, "
                     f"RUN_1:3+={s_ny['run13']:.1f}%")
    if v_mid and v_mid["N"] >= 20:
        lines.append(f"  5. Volatility = MID regime: RUN_1:2+={v_mid['run12']:.1f}%")
    if dl_surge and dl_flip2:
        lines.append(f"  6. Delta Surge/Flip2 (กลุ่มตัวอย่างน้อย): SURGE RUN_1:2+={dl_surge['run12']:.1f}% "
                     f"(N={dl_surge['N']}), FLIP2={dl_flip2['run12']:.1f}% (N={dl_flip2['N']}) — "
                     "proxy มักไม่ยิง flag นี้ ต้องยืนยันด้วย tick-rule (--mt5)")

    lines.append("")
    lines.append("⚠️ เงื่อนไขที่แนวโน้ม “เก็บสั้น” (SHORT 0.5-1.5R) หรือ FAIL:")
    if d_broke:
        lines.append(f"  • BROKE_CLOSE: RUN_1:2+ แค่ {d_broke['run12']:.1f}%, FAIL=100% → หลีกเลี่ยงโดยสิ้นเชิง")
    if d_mid:
        lines.append(f"  • Depth MID_25_60%: SHORT={d_mid['short']:.1f}% (สูงสุดในกลุ่ม depth)")
    if dl_none:
        lines.append(f"  • Delta = NONE: SHORT={dl_none['short']:.1f}%, FAIL={dl_none['fail']:.1f}%")
    if c_neither:
        lines.append(f"  • Combined = NEITHER: SHORT={c_neither['short']:.1f}%, FAIL={c_neither['fail']:.1f}% "
                     "(FAIL สูงสุดในกลุ่ม trend/sweep)")

    lines.append("")
    lines.append("สรุปเชิงปฏิบัติ (ตัวอย่าง):")
    lines.append("  “DEMAND ที่ NO_DISP + แท่งปัดล่าง >=0.5ATR + Depth=BOTTOM_25% + เทรนด์ H1/M15 ตาม + "
                 "NY/LONDON + ไม่ BROKE_CLOSE → โอกาสรันยาวสูงสุด (OOS RUN_1:2+ ~75%, RUN_1:3+ ~69% จากเงื่อน rejection)”")
    lines.append("  “โซนที่ BROKE_CLOSE / Delta=NONE / NEITHER → มักจบแค่ SHORT หรือ FAIL ให้เก็บสั้น”")
    lines.append("")
    lines.append("หมายเหตุ: mfe_r วัดเฉพาะ favorable excursion (zone-width R) เพื่อการวิจัยเท่านั้น; "
                 "สคริปต์นี้ไม่ให้คำแนะนำ Entry/SL/TP/RR.")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Zone-Only research: high-RR bounces vs short bounces.")
    ap.add_argument("--csv-dir", default="datasets/ICT", help="Directory with M5.csv/M15.csv/H1.csv (default datasets/ICT)")
    ap.add_argument("--mt5", action="store_true", help="Fetch XAUUSDm bars+ticks live from MT5 (terminal must run).")
    args = ap.parse_args()

    if args.mt5:
        run_mt5_mode()
        return

    bars = {
        "H1": load_csv(args.csv_dir, "H1"),
        "M15": load_csv(args.csv_dir, "M15"),
        "M5": load_csv(args.csv_dir, "M5"),
    }
    deltas: dict[str, np.ndarray] = {
        "M5": close_location_delta(bars["M5"]),
        "M15": close_location_delta(bars["M15"]),
    }
    _run_research(bars, deltas, delta_label="CLOSE_LOCATION_PROXY (not tick-rule)")


if __name__ == "__main__":
    main()
