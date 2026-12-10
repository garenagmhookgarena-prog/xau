#!/usr/bin/env python
"""Phase 2 - Batch 3 runner (work-order items 9-13).

Item 9  Abnormal spread guard.  Real MT5 tick tape (21 days of ``XAUUSDm``
        ticks) gives the true bid/ask spread inside every M5 bar.  A bar is
        "abnormal" when its maximum spread exceeds 2.5x the causal trailing
        reference spread (median of the previous 288 bars).  Zone first-touch
        outcomes on those bars are compared with normal bars, plus a continuous
        dose-response table in spread-ratio buckets.  Secondary check: the
        broker's own per-bar spread field over 10,000 M5 bars.
Item 10 Equal-tick bars (1,000 ticks/bar).  The same tick tape is resampled
        into 1,000-tick bars (equal-quote-tick, honest proxy) and the Phase-1
        causal zone engine is run on them with a wall-clock-matched horizon.
        ETB zone accuracy is compared with M5 zones over the same window, and
        an M5 x ETB confluence test measures whether ETB adds anything.
Item 11 Sweep snapback speed.  For swept first-touches, the first close back
        beyond the whole zone within 1 bar vs 2-3 bars vs stuck is measured
        against ``bounce_2_atr`` / ``broke`` on 50,000 M5 bars.
Item 12 Asian range compression (<25% ADR).  The Asian session (NY 18:00-02:00)
        range is compared with the causal 14-day ADR; post-Asia breakout,
        fakeout and day-direction rates are measured for compressed vs normal
        days, plus zone accuracy stratified on compression.
Item 13 Overtrade / tilt guard.  UI-only alert specification with an empirical
        calibration: failure-streak conditional probabilities, a Wald-Wolfowitz
        runs test for clustering and the observed-vs-independent streak rates.

Zone-Only research: no Entry/SL/TP/RR is produced, ``app/`` is never modified,
every proxy is labelled, and all outputs go to ``phase2/results/``.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

PHASE2 = Path(__file__).resolve().parent
HUB = PHASE2.parent
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB / "vendor"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub import core  # noqa: E402
from hub.core import diff_test, rate_stats, time_split  # noqa: E402

RESULTS = PHASE2 / "results"
CSVOUT = RESULTS / "csv"

MT5_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"
TICK_DAYS = 49                 # covers the full 10k-bar M5 window
ETB_TICKS = 1000
TICK_GAP_SPLIT_SEC = 900       # weekend / session gap: never merge across it
SPREAD_MULT = 2.5
SPREAD_REF_BARS = 288          # 1 trading day of M5 bars (24h)
SPREAD_WINDOW_BARS = 2         # event window: touch bar + 2 preceding bars
POINT_USD = 0.001              # XAUUSDm 3-digit point

CSV_M5_BARS = 50000
M5_HORIZON = 48
M5_MAX_AGE = 576
ETB_TARGET_MINUTES = 240       # match the 4h horizon used on M5 (48 x 5min)
ETB_MAXAGE_MINUTES = 2880      # match 2 days

CONFLUENCE_HOURS = 6.0
CONFLUENCE_OVERLAP = 0.50
ASIA_MIN_BARS = 48
ADR_DAYS = 14
COMPRESSION_FRAC = 0.25
ASIAN_EDGE_ATR = 0.10


# ---------------------------------------------------------------------------
# generic helpers (same conventions as Batch 1/2 runners)
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def sanitize(obj):
    if isinstance(obj, dict):
        return {str(k): sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return sanitize(obj.tolist())
    return obj


def utc_iso(sec: int) -> str:
    return pd.to_datetime(int(sec), unit="s", utc=True).isoformat()


def group_summary(recs: list[dict]) -> dict:
    if not recs:
        return {"n": 0}
    return {
        "n": len(recs),
        "bounce_1r": rate_stats(r["bounce_1r"] for r in recs),
        "bounce_2r": rate_stats(r["bounce_2r"] for r in recs),
        "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in recs),
        "broke": rate_stats(r["broke"] for r in recs),
        "mfe_r": round(float(np.mean([r["mfe_r"] for r in recs])), 3),
        "mfe_atr": round(float(np.mean([r["mfe_atr"] for r in recs])), 3),
    }


def compare(recs_yes: list[dict], recs_no: list[dict], label: str) -> dict:
    yes, no = group_summary(recs_yes), group_summary(recs_no)
    out = {"label": label, "yes": yes, "no": no}
    if yes.get("n") and no.get("n"):
        if min(yes["n"], no["n"]) < 10:
            out["note"] = "group n<10: descriptive only, no significance test"
            return out
        out["diff_2atr"] = diff_test(yes["bounce_2_atr"]["k"], yes["bounce_2_atr"]["n"],
                                     no["bounce_2_atr"]["k"], no["bounce_2_atr"]["n"])
        out["diff_2r"] = diff_test(yes["bounce_2r"]["k"], yes["bounce_2r"]["n"],
                                   no["bounce_2r"]["k"], no["bounce_2r"]["n"])
        out["diff_broke"] = diff_test(yes["broke"]["k"], yes["broke"]["n"],
                                      no["broke"]["k"], no["broke"]["n"])
    return out


def diff_test_min(k1: int, n1: int, k2: int, n2: int, min_n: int = 10) -> dict:
    """Two-proportion z-test, suppressed when either group is too small."""
    if n1 < min_n or n2 < min_n:
        return {"diff_pp": None, "p_value": None,
                "note": f"group n<{min_n}: descriptive only, no test"}
    return diff_test(k1, n1, k2, n2)


def split_by(recs: list[dict], key_fn) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for r in recs:
        buckets.setdefault(str(key_fn(r)), []).append(r)
    return buckets


def wf_lift(recs: list[dict], flag_key: str, folds: int = 5) -> dict:
    """Expanding-window 5-fold stability of the flag's 2ATR lift."""
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    n = len(ordered)
    edges = np.linspace(0, n, folds + 2).astype(int)
    rows = []
    for f in range(1, folds + 1):
        block = ordered[edges[f]:edges[f + 1]]
        yes = [r for r in block if r[flag_key]]
        no = [r for r in block if not r[flag_key]]
        row = {"fold": f, "n": len(block), "n_yes": len(yes), "n_no": len(no)}
        if len(yes) >= 10 and len(no) >= 10:
            ry = rate_stats(r["bounce_2_atr"] for r in yes)
            rn = rate_stats(r["bounce_2_atr"] for r in no)
            row.update({"pct_yes": ry["pct"], "pct_no": rn["pct"],
                        "lift_pp": round(ry["pct"] - rn["pct"], 1)})
            d = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])
            row["p_value"] = d["p_value"]
        rows.append(row)
    lifts = [r["lift_pp"] for r in rows if r.get("lift_pp") is not None]
    return {
        "folds": rows,
        "n_valid_folds": len(lifts),
        "mean_lift_pp": round(float(np.mean(lifts)), 1) if lifts else None,
        "folds_positive": int(sum(1 for v in lifts if v > 0)),
    }


# ---------------------------------------------------------------------------
# MT5 tick pipeline
# ---------------------------------------------------------------------------
def build_tick_artifacts(days_back: int = TICK_DAYS) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Stream the MT5 tick tape day by day and build both derived artefacts.

    Nothing keeps the whole tape in memory: each day is aggregated into M5
    spread stats and folded into 1,000-tick bars, with a <1,000-tick carry over
    day/session boundaries (flushed when the gap is a weekend/session break).
    """
    import MetaTrader5 as mt5

    if not mt5.initialize(path=MT5_TERMINAL, timeout=90000):
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    etb_parts: list[dict] = []
    spread_parts: list[pd.DataFrame] = []
    carry_mid = carry_sp = carry_t = None
    total = 0
    first_t = last_t = None
    last_msc = None
    try:
        mt5.symbol_select("XAUUSDm", True)
        rates = mt5.copy_rates_from_pos("XAUUSDm", mt5.TIMEFRAME_M5, 0, 5)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"MT5 rates unavailable: {mt5.last_error()}")
        end = pd.Timestamp(int(rates[-1]["time"]), unit="s")

        for d in range(days_back - 1, -1, -1):   # oldest -> newest keeps carry causal
            e = end - pd.Timedelta(days=d)
            s = e - pd.Timedelta(days=1)
            arr = mt5.copy_ticks_range("XAUUSDm", s.to_pydatetime(), e.to_pydatetime(),
                                       mt5.COPY_TICKS_ALL)
            if arr is None or len(arr) == 0:
                continue
            bid = arr["bid"].astype(np.float64)
            ask = arr["ask"].astype(np.float64)
            ok = (bid > 0) & (ask > 0) & (ask >= bid)
            if not ok.any():
                continue
            bid, ask = bid[ok], ask[ok]
            tsec = arr["time"].astype(np.int64)[ok]
            tmsec = arr["time_msc"].astype(np.int64)[ok]

            order = np.argsort(tmsec, kind="stable")
            bid, ask, tsec, tmsec = bid[order], ask[order], tsec[order], tmsec[order]
            keep = np.ones(len(tmsec), dtype=bool)
            keep[1:] = tmsec[1:] != tmsec[:-1]
            if last_msc is not None and len(tmsec):
                keep[0] = tmsec[0] != last_msc
            if not keep.any():
                continue
            bid, ask, tsec, tmsec = bid[keep], ask[keep], tsec[keep], tmsec[keep]
            last_msc = int(tmsec[-1])
            total += len(tsec)
            if first_t is None:
                first_t = int(tsec[0])
            last_t = int(tsec[-1])

            mid = 0.5 * (bid + ask)
            sp = (ask - bid) / POINT_USD

            # --- M5 bar spread aggregation (bar-open timestamps) ---
            bar = (tsec // 300) * 300
            spread_parts.append(pd.DataFrame({"time": bar, "sp": sp}))

            # --- equal-tick bars, split on weekend/session gaps ---
            gap_idx = np.where(np.diff(tsec) > TICK_GAP_SPLIT_SEC)[0] + 1
            starts = np.concatenate(([0], gap_idx))
            ends = np.concatenate((gap_idx, [len(tsec)]))
            for a, b in zip(starts, ends):
                st = tsec[a:b]
                if carry_t is not None and (int(st[0]) - int(carry_t[-1])) > TICK_GAP_SPLIT_SEC:
                    carry_mid = carry_sp = carry_t = None
                pm = [mid[a:b]] if carry_mid is None else [carry_mid, mid[a:b]]
                ps = [sp[a:b]] if carry_sp is None else [carry_sp, sp[a:b]]
                pt = [st] if carry_t is None else [carry_t, st]
                bm = np.concatenate(pm)
                bs = np.concatenate(ps)
                bt = np.concatenate(pt)
                n = (len(bm) // ETB_TICKS) * ETB_TICKS
                if n:
                    r = bm[:n].reshape(-1, ETB_TICKS)
                    q = bs[:n].reshape(-1, ETB_TICKS)
                    z = bt[:n].reshape(-1, ETB_TICKS)
                    etb_parts.append({
                        "time": z[:, 0].astype(np.int64),
                        "open": r[:, 0], "high": r.max(axis=1),
                        "low": r.min(axis=1), "close": r[:, -1],
                        "spread_max": q.max(axis=1), "spread_mean": q.mean(axis=1),
                    })
                carry_mid, carry_sp, carry_t = bm[n:], bs[n:], bt[n:]
                if len(carry_mid) == 0:
                    carry_mid = carry_sp = carry_t = None
    finally:
        mt5.shutdown()

    if not etb_parts or not spread_parts:
        raise RuntimeError("MT5 returned too few ticks")

    etb = pd.DataFrame({
        "time": np.concatenate([p["time"] for p in etb_parts]),
        "open": np.concatenate([p["open"] for p in etb_parts]),
        "high": np.concatenate([p["high"] for p in etb_parts]),
        "low": np.concatenate([p["low"] for p in etb_parts]),
        "close": np.concatenate([p["close"] for p in etb_parts]),
        "tick_volume": float(ETB_TICKS),
        "spread_max": np.concatenate([p["spread_max"] for p in etb_parts]),
        "spread_mean": np.concatenate([p["spread_mean"] for p in etb_parts]),
    }).sort_values("time").drop_duplicates("time").reset_index(drop=True)

    sp_all = pd.concat(spread_parts, ignore_index=True)
    spread_tbl = sp_all.groupby("time")["sp"].agg(
        tick_spread_max="max", tick_spread_mean="mean", tick_count="size").reset_index()

    meta = {"n_ticks": total,
            "start_utc": utc_iso(int(etb["time"].iloc[0])),
            "end_utc": utc_iso(int(etb["time"].iloc[-1])),
            "days_back": days_back,
            "note": "oldest->newest day chunks; <1000-tick carry is dropped at gaps >15min"}
    return etb, spread_tbl, meta


# ---------------------------------------------------------------------------
# item 9 - abnormal spread guard
# ---------------------------------------------------------------------------
SPREAD_BUCKETS = ["<1.1x", "1.1-1.5x", "1.5-2.0x", "2.0-2.5x", ">2.5x"]


def spread_bucket(ratio: float) -> str:
    if ratio < 1.1:
        return SPREAD_BUCKETS[0]
    if ratio < 1.5:
        return SPREAD_BUCKETS[1]
    if ratio < 2.0:
        return SPREAD_BUCKETS[2]
    if ratio <= SPREAD_MULT:
        return SPREAD_BUCKETS[3]
    return SPREAD_BUCKETS[4]


def causal_spread_ratio(df: pd.DataFrame, col: str) -> np.ndarray:
    s = df[col].to_numpy(dtype=np.float64)
    ref = pd.Series(s).rolling(SPREAD_REF_BARS, min_periods=72).median().shift(1).to_numpy()
    return s / np.maximum(ref, 1e-9)


def analyse_spread(df: pd.DataFrame, recs: list[dict], tf: str = "M5") -> dict:
    ratio_max = causal_spread_ratio(df, "tick_spread_max")
    ratio_mean = causal_spread_ratio(df, "tick_spread_mean")
    event = np.nan_to_num(ratio_max, nan=0.0) > SPREAD_MULT
    # broker bar-spread secondary series (points, untouched)
    bar_ratio = causal_spread_ratio(df, "spread_pts")

    for r in recs:
        i = int(r["touch_idx"])
        rm = float(ratio_max[i]) if i < len(ratio_max) else np.nan
        r["spread_ratio"] = round(rm, 3) if rm == rm else None
        r["spread_ratio_mean"] = (round(float(ratio_mean[i]), 3)
                                  if ratio_mean[i] == ratio_mean[i] else None)
        sp_usd = float(df["tick_spread_max"].iloc[i]) * POINT_USD
        r["spread_usd"] = round(sp_usd, 3) if sp_usd == sp_usd else None
        r["spread_bucket"] = spread_bucket(rm) if rm == rm else "NO_DATA"
        r["spread_event"] = bool(event[i])
        lo = max(0, i - SPREAD_WINDOW_BARS)
        r["spread_event_win"] = bool(event[lo:i + 1].any())

    valid = [r for r in recs if r["spread_ratio"] is not None]
    tr = sorted(valid, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        buckets = {}
        for b in SPREAD_BUCKETS:
            sub = [r for r in block if r["spread_bucket"] == b]
            if sub:
                buckets[b] = group_summary(sub)
        return {
            "buckets": buckets,
            "event_vs_normal": compare([r for r in block if r["spread_event"]],
                                       [r for r in block if not r["spread_event"]],
                                       "SPREAD_GT2.5x_vs_NORMAL"),
            "event_win_vs_normal": compare([r for r in block if r["spread_event_win"]],
                                           [r for r in block if not r["spread_event_win"]],
                                           "SPREAD_GT2.5x_WINDOW_vs_NORMAL"),
            "elevated_vs_normal": compare([r for r in block if r["spread_bucket"] in (">2.5x", "2.0-2.5x", "1.5-2.0x")],
                                          [r for r in block if r["spread_bucket"] == "<1.1x"],
                                          "SPREAD_GE1.5x_vs_BASE"),
        }

    out = {
        "tf": tf, "n_records": len(recs), "n_valid": len(valid), "n_oos": len(oos),
        "definition": {
            "spread_source": "real MT5 tick bid/ask (COPY_TICKS_ALL), max inside each bar",
            "abnormal_rule": f"max spread > {SPREAD_MULT}x causal trailing median of the "
                             f"previous {SPREAD_REF_BARS} bars",
            "event_window": f"touch bar and {SPREAD_WINDOW_BARS} preceding bars",
            "point_usd": POINT_USD,
        },
        "spread_stats": {
            "ref_median_pts": round(float(np.nanmedian(df["tick_spread_mean"])), 1),
            "pct_bars_gt_2_5x": round(100.0 * float(np.nanmean(event.astype(float))), 3),
            "n_bars": int(len(df)),
            "n_event_bars": int(event.sum()),
            "max_ratio": round(float(np.nanmax(ratio_max)), 2),
            "median_spread_usd": round(float(np.nanmedian(df["tick_spread_mean"])) * POINT_USD, 3),
            "max_spread_usd": round(float(np.nanmax(df["tick_spread_max"])) * POINT_USD, 3),
            "event_times_utc": [utc_iso(int(t)) for t in df["time"].to_numpy()[event][:20]],
        },
        "broker_bar_spread": {
            "max_ratio": round(float(np.nanmax(bar_ratio)), 3),
            "events_gt_2_5x": int((bar_ratio > SPREAD_MULT).sum()),
            "pct_bars_gt_2_5x": round(100.0 * float(np.mean(bar_ratio > SPREAD_MULT)), 2),
            "note": "broker per-bar spread field; almost constant on this feed",
        },
        "n_event": int(sum(1 for r in valid if r["spread_event"])),
        "n_event_win": int(sum(1 for r in valid if r["spread_event_win"])),
        "full": build(tr), "oos": build(oos),
    }
    out["walk_forward"] = wf_lift(recs, "spread_event")
    return out


# ---------------------------------------------------------------------------
# item 10 - equal-tick bars
# ---------------------------------------------------------------------------
def zone_overlap_frac(a: dict, b: dict) -> float:
    overlap = min(a["high"], b["high"]) - max(a["low"], b["low"])
    if overlap <= 0:
        return 0.0
    return overlap / max(min(a["high"] - a["low"], b["high"] - b["low"]), 1e-9)


def annotate_confluence(m5_recs: list[dict], etb_recs: list[dict],
                        etb_by_type: dict[str, list[dict]]) -> int:
    """ETB zone of the same type, created before the M5 touch, overlapping price."""
    n_hit = 0
    for r in m5_recs:
        best = 0.0
        for z in etb_by_type.get(r["type"], []):
            if z["origin_time"] >= r["touch_time"]:
                continue
            if r["touch_time"] - z["origin_time"] > CONFLUENCE_HOURS * 3600:
                continue
            frac = zone_overlap_frac(r, z)
            if frac > best:
                best = frac
        r["etb_confluence"] = bool(best >= CONFLUENCE_OVERLAP)
        r["etb_overlap"] = round(best, 3)
        n_hit += int(r["etb_confluence"])
    return n_hit


def analyse_etb(m5_df: pd.DataFrame, m5_recs: list[dict],
                etb_df: pd.DataFrame, etb_recs: list[dict], etb_meta: dict) -> dict:
    t0, t1 = int(etb_df["time"].iloc[0]), int(etb_df["time"].iloc[-1])
    window = [r for r in m5_recs if t0 <= int(r["touch_time"]) <= t1]
    tr_m5 = sorted(window, key=lambda r: r["touch_time"])
    _is, oos_m5 = time_split(tr_m5, 0.4)

    tr_etb = sorted(etb_recs, key=lambda r: r["touch_time"])
    _is, oos_etb = time_split(tr_etb, 0.4)

    etb_by_type: dict[str, list[dict]] = {}
    for z in etb_recs:
        etb_by_type.setdefault(z["type"], []).append(z)
    n_conf = annotate_confluence(window, etb_recs, etb_by_type)

    def build_m5(block: list[dict]) -> dict:
        return {
            "all": group_summary(block),
            "with_etb_confluence": group_summary([r for r in block if r["etb_confluence"]]),
            "without_etb_confluence": group_summary([r for r in block if not r["etb_confluence"]]),
            "confluence_vs_not": compare([r for r in block if r["etb_confluence"]],
                                         [r for r in block if not r["etb_confluence"]],
                                         "M5_WITH_ETB_vs_WITHOUT"),
        }

    def build_etb(block: list[dict]) -> dict:
        return {"all": group_summary(block),
                "broke": rate_stats(r["broke"] for r in block)}

    out = {
        "etb": {
            "ticks_per_bar": ETB_TICKS,
            "n_bars": len(etb_df),
            "n_zones": len(etb_recs),
            "n_oos_zones": len(oos_etb),
            "start_utc": utc_iso(t0), "end_utc": utc_iso(t1),
            "median_bar_minutes": etb_meta["median_minutes"],
            "horizon_bars": etb_meta["horizon"],
            "max_age_bars": etb_meta["max_age"],
            "full": build_etb(tr_etb), "oos": build_etb(oos_etb),
        },
        "m5_window": {
            "n_zones": len(window), "n_oos": len(oos_m5),
            "n_with_etb_confluence": n_conf,
            "full": build_m5(window), "oos": build_m5(oos_m5),
        },
        "accuracy_delta_oos": {},
        "note": "equal-tick bars use MT5 quote-update ticks (not trade-only); "
                "horizon/max-age are matched in wall-clock minutes, not bar counts",
    }
    e_oos = group_summary(oos_etb)["bounce_2_atr"]
    m_oos = group_summary(oos_m5)["bounce_2_atr"]
    if e_oos.get("n") and m_oos.get("n"):
        out["accuracy_delta_oos"] = diff_test(e_oos["k"], e_oos["n"],
                                              m_oos["k"], m_oos["n"])
        out["accuracy_delta_oos"]["label"] = "ETB_OOS_vs_M5_OOS"
    out["walk_forward_confluence"] = wf_lift(window, "etb_confluence")
    return out


# ---------------------------------------------------------------------------
# item 11 - sweep snapback speed
# ---------------------------------------------------------------------------
def recovery_bar(df: pd.DataFrame, i: int, rec: dict, look: int = 3) -> int | None:
    c = df["close"].to_numpy(dtype=np.float64)
    dem = rec["type"] == "DEMAND"
    zlo, zhi = float(rec["low"]), float(rec["high"])
    for f in range(i, min(len(df), i + look + 1)):
        if dem and c[f] >= zhi:
            return f - i
        if (not dem) and c[f] <= zlo:
            return f - i
    return None


def inside_recovery_bar(df: pd.DataFrame, i: int, rec: dict, look: int = 3) -> int | None:
    c = df["close"].to_numpy(dtype=np.float64)
    dem = rec["type"] == "DEMAND"
    zlo = float(rec["low"])
    for f in range(i, min(len(df), i + look + 1)):
        if dem and c[f] >= zlo:
            return f - i
        if (not dem) and c[f] <= float(rec["high"]):
            return f - i
    return None


def first_2atr_bar(df: pd.DataFrame, rec: dict, atr: np.ndarray) -> int | None:
    """Absolute bar index where the +2xATR objective is first reached (core logic)."""
    i = int(rec["touch_idx"])
    if rec.get("close_beyond"):
        return None
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    dem = rec["type"] == "DEMAND"
    zlo, zhi = float(rec["low"]), float(rec["high"])
    a = max(float(atr[i]), 1e-6)
    R = max(zhi - zlo, 0.5 * a)
    ref = max(zlo, min(zhi, l[i])) if dem else max(zlo, min(zhi, h[i]))
    mfe_atr = 0.0
    for f in range(i + 1, min(len(df), i + 1 + int(rec["horizon_bars"]))):
        if dem:
            if c[f] < zlo - 0.2 * atr[f]:
                return None
            fav = (h[f] - ref) / R
        else:
            if c[f] > zhi + 0.2 * atr[f]:
                return None
            fav = (ref - l[f]) / R
        mfe_atr = max(mfe_atr, fav * R / a)
        if mfe_atr >= 2.0:
            return f
    return None


def analyse_sweep(df: pd.DataFrame, recs: list[dict]) -> dict:
    swept = [r for r in recs if r["sweep"]]
    atr = core.compute_atr(df, 14)
    for r in swept:
        i = int(r["touch_idx"])
        rb = recovery_bar(df, i, r)
        rib = inside_recovery_bar(df, i, r)
        r["recover_bar"] = rb
        r["snap_1"] = bool(rb is not None and rb <= 1)
        r["snap_2_3"] = bool(rb is not None and 2 <= rb <= 3)
        r["stuck_3"] = bool(rb is None)
        r["inside_1"] = bool(rib is not None and rib <= 1)
        r["snap_group"] = ("SNAP_1" if r["snap_1"]
                           else "SNAP_2_3" if r["snap_2_3"] else "STUCK_3")
        f2 = first_2atr_bar(df, r, atr)
        r["first_2atr_bar"] = f2
        r["bars_to_2atr"] = (f2 - i) if f2 is not None else None
        r["bounce_after_confirm"] = bool(r["bounce_2_atr"] and f2 is not None
                                         and rb is not None and f2 > i + rb)

    tr = sorted(swept, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def group_extra(recs_g: list[dict]) -> dict:
        hits = [r for r in recs_g if r["bounce_after_confirm"]]
        b = [r["bars_to_2atr"] for r in recs_g if r["bars_to_2atr"] is not None]
        return {
            "post_confirm_bounce_pct": (round(100.0 * len(hits) / len(recs_g), 1)
                                        if recs_g else None),
            "post_confirm_bounce_of_bouncers_pct": (
                round(100.0 * len(hits) / sum(1 for r in recs_g if r["bounce_2_atr"]), 1)
                if sum(1 for r in recs_g if r["bounce_2_atr"]) else None),
            "median_bars_to_2atr": round(float(np.median(b)), 1) if b else None,
        }

    def build(block: list[dict]) -> dict:
        groups = {}
        for g in ("SNAP_1", "SNAP_2_3", "STUCK_3"):
            sub = [r for r in block if r["snap_group"] == g]
            if sub:
                groups[g] = {**group_summary(sub), **group_extra(sub)}
        return {
            "groups": groups,
            "snap1_vs_rest": compare([r for r in block if r["snap_1"]],
                                     [r for r in block if not r["snap_1"]],
                                     "SNAP_1_vs_REST"),
            "snap1_vs_slow": compare([r for r in block if r["snap_1"]],
                                     [r for r in block if r["snap_group"] != "SNAP_1"],
                                     "SNAP_1_vs_SLOW"),
            "inside1_vs_rest": compare([r for r in block if r["inside_1"]],
                                       [r for r in block if not r["inside_1"]],
                                       "INSIDE_1_vs_REST"),
        }

    out = {
        "n_records": len(recs), "n_sweeps": len(swept),
        "sweep_share_pct": round(100.0 * len(swept) / len(recs), 1) if recs else None,
        "n_oos": len(oos),
        "recover_bar_distribution": {
            str(b): int(sum(1 for r in swept if r["recover_bar"] == b))
            for b in (0, 1, 2, 3)
        },
        "stuck_pct": round(100.0 * sum(1 for r in swept if r["stuck_3"]) / len(swept), 1) if swept else None,
        "full": build(tr), "oos": build(oos),
    }
    out["walk_forward_snap1"] = wf_lift(swept, "snap_1")
    return out


# ---------------------------------------------------------------------------
# item 12 - Asian range compression
# ---------------------------------------------------------------------------
def session_date_arrays(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Trading-day anchor: the Asian session is grouped by its 02:00 NY close."""
    ny_day = df["ny_day"].to_numpy(dtype=np.int64)
    ny_min = df["ny_min"].to_numpy(dtype=np.int64)
    asia = (df["session_ny"].to_numpy(dtype=object) == "ASIA")
    sd = np.where((asia) & (ny_min > 120), ny_day + 1, ny_day)
    return sd, ny_min


def analyse_asian(df: pd.DataFrame, recs: list[dict], atr: np.ndarray) -> dict:
    sd, ny_min = session_date_arrays(df)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)
    asia = df["session_ny"].to_numpy(dtype=object) == "ASIA"

    days = sorted(set(sd.tolist()))
    rows = []
    for d in days:
        m_asia = (sd == d) & asia
        m_post = (sd == d) & (~asia) & (ny_min > 120)
        if int(m_asia.sum()) < ASIA_MIN_BARS or int(m_post.sum()) < 24:
            continue
        a_hi = float(h[m_asia].max())
        a_lo = float(l[m_asia].min())
        a_open = float(o[m_asia][0])
        d_hi = float(h[sd == d].max())
        d_lo = float(l[sd == d].min())
        d_close = float(c[m_post][-1])
        post_idx = np.where(m_post)[0]
        a = float(np.median(atr[post_idx])) if len(post_idx) else float(np.median(atr))
        up_first, dn_first = None, None
        for j in post_idx:
            if up_first is None and h[j] > a_hi + ASIAN_EDGE_ATR * a:
                up_first = j
            if dn_first is None and l[j] < a_lo - ASIAN_EDGE_ATR * a:
                dn_first = j
            if up_first is not None and dn_first is not None:
                break
        side = "UP" if (up_first is not None and (dn_first is None or up_first < dn_first)) else \
               "DOWN" if dn_first is not None else "NONE"
        rows.append({
            "session_date": d,
            "asia_high": a_hi, "asia_low": a_lo, "asia_open": a_open,
            "asia_range": a_hi - a_lo,
            "day_high": d_hi, "day_low": d_lo, "day_close": d_close,
            "day_range": d_hi - d_lo,
            "post_bars": int(m_post.sum()),
            "atr": a, "break_side": side,
        })
    days_df = pd.DataFrame(rows).sort_values("session_date").reset_index(drop=True)
    days_df["adr14"] = days_df["day_range"].rolling(ADR_DAYS, min_periods=ADR_DAYS).mean().shift(1)
    days_df = days_df[days_df["adr14"] > 0].reset_index(drop=True)
    days_df["asia_vs_adr"] = days_df["asia_range"] / days_df["adr14"]
    days_df["compressed"] = days_df["asia_vs_adr"] < COMPRESSION_FRAC
    days_df["range_expansion"] = days_df["day_range"] / days_df["adr14"]

    def outcome(row) -> dict:
        broke = row["break_side"] != "NONE"
        inside = (row["asia_low"] <= row["day_close"] <= row["asia_high"])
        cont = ((row["break_side"] == "UP" and row["day_close"] > row["asia_high"]) or
                (row["break_side"] == "DOWN" and row["day_close"] < row["asia_low"]))
        return {"breakout": broke, "fakeout": bool(broke and inside),
                "continuation": bool(broke and cont),
                "close_outside": bool(not inside),
                "close_above": bool(row["day_close"] > row["asia_high"]),
                "close_below": bool(row["day_close"] < row["asia_low"])}

    outs = [outcome(r) for _, r in days_df.iterrows()]
    days_df["breakout"] = [x["breakout"] for x in outs]
    days_df["fakeout"] = [x["fakeout"] for x in outs]
    days_df["continuation"] = [x["continuation"] for x in outs]
    days_df["close_outside"] = [x["close_outside"] for x in outs]
    days_df["close_above"] = [x["close_above"] for x in outs]
    days_df["close_below"] = [x["close_below"] for x in outs]

    comp = days_df[days_df["compressed"]]
    norm = days_df[~days_df["compressed"]]

    def day_block(sub: pd.DataFrame) -> dict:
        if sub.empty:
            return {"n": 0}
        return {
            "n_days": int(len(sub)),
            "asia_range_usd": round(float(sub["asia_range"].mean()), 2),
            "asia_vs_adr_pct": round(100.0 * float(sub["asia_vs_adr"].mean()), 1),
            "breakout": rate_stats(sub["breakout"]),
            "fakeout": rate_stats(sub["fakeout"]),
            "continuation": rate_stats(sub["continuation"]),
            "close_outside": rate_stats(sub["close_outside"]),
            "close_above": rate_stats(sub["close_above"]),
            "close_below": rate_stats(sub["close_below"]),
            "mean_range_expansion": round(float(sub["range_expansion"].mean()), 2),
        }

    # zone-level: tag each touch with the trading day's compression flag
    comp_map = dict(zip(days_df["session_date"].tolist(), days_df["compressed"].tolist()))
    touch_sd = np.where(asia & (ny_min > 120), df["ny_day"].to_numpy(np.int64) + 1,
                        df["ny_day"].to_numpy(np.int64))
    tagged = []
    for r in recs:
        flag = comp_map.get(int(touch_sd[int(r["touch_idx"])]))
        if flag is None:
            continue
        r["asia_compressed"] = bool(flag)
        tagged.append(r)
    tr = sorted(tagged, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def zone_block(block: list[dict]) -> dict:
        return {
            "compressed": group_summary([r for r in block if r["asia_compressed"]]),
            "normal": group_summary([r for r in block if not r["asia_compressed"]]),
            "compressed_vs_normal": compare([r for r in block if r["asia_compressed"]],
                                            [r for r in block if not r["asia_compressed"]],
                                            "ASIA_COMPRESSED_vs_NORMAL"),
        }

    day_oos_cut = int(len(days_df) * 0.6)
    days_tr, days_oos = days_df.iloc[:day_oos_cut], days_df.iloc[day_oos_cut:]

    sens = {}
    for th in (0.25, 0.30, 0.35, 0.40):
        c = days_df[days_df["asia_vs_adr"] < th]
        nn = days_df[days_df["asia_vs_adr"] >= th]
        sens[f"lt_{int(round(th * 100))}pct"] = {
            "n_compressed": int(len(c)),
            "fakeout": rate_stats(c["fakeout"]),
            "fakeout_normal": rate_stats(nn["fakeout"]),
            "fakeout_diff": diff_test_min(int(c["fakeout"].sum()), len(c),
                                          int(nn["fakeout"].sum()), len(nn)),
            "continuation": rate_stats(c["continuation"]),
            "close_outside": rate_stats(c["close_outside"]),
            "mean_range_expansion": round(float(c["range_expansion"].mean()), 2) if len(c) else None,
            "mean_range_expansion_normal": round(float(nn["range_expansion"].mean()), 2),
        }

    # exploratory zone split at 35% ADR (n is still modest but reportable)
    comp35 = dict(zip(days_df["session_date"].tolist(),
                      (days_df["asia_vs_adr"] < 0.35).tolist()))
    tagged35 = []
    for r in recs:
        flag = comp35.get(int(touch_sd[int(r["touch_idx"])]))
        if flag is None:
            continue
        r["asia_compressed35"] = bool(flag)
        tagged35.append(r)

    out = {
        "definition": {
            "asian_session": "NY 18:00-02:00, grouped by the 02:00 NY close",
            "compression": f"asia_range < {COMPRESSION_FRAC:.0%} of causal ADR({ADR_DAYS})",
            "fakeout": "day breaks the Asian range by >0.1xATR then closes back inside it",
            "continuation": "day breaks the range and closes beyond that same side",
        },
        "n_days": int(len(days_df)),
        "n_compressed": int(len(comp)),
        "compressed_share_pct": round(100.0 * len(comp) / len(days_df), 1) if len(days_df) else None,
        "data_window": {"start_utc": utc_iso(int(df["time"].iloc[0])),
                        "end_utc": utc_iso(int(df["time"].iloc[-1]))},
        "days_full_compressed": day_block(comp),
        "days_full_normal": day_block(norm),
        "days_full_contrast": {
            "fakeout": diff_test_min(int(comp["fakeout"].sum()), len(comp),
                                     int(norm["fakeout"].sum()), len(norm)),
            "close_outside": diff_test_min(int(comp["close_outside"].sum()), len(comp),
                                           int(norm["close_outside"].sum()), len(norm)),
            "close_above": diff_test_min(int(comp["close_above"].sum()), len(comp),
                                         int(norm["close_above"].sum()), len(norm)),
        },
        "days_is": day_block(days_tr[days_tr["compressed"]]),
        "days_oos": day_block(days_oos[days_oos["compressed"]]),
        "days_oos_normal": day_block(days_oos[~days_oos["compressed"]]),
        "zones": {"n": len(tagged), "n_oos": len(oos),
                  "full": zone_block(tr), "oos": zone_block(oos)},
        "compression_sensitivity": sens,
        "zones_lt35": {
            "n": len(tagged35),
            "compressed": group_summary([r for r in tagged35 if r["asia_compressed35"]]),
            "normal": group_summary([r for r in tagged35 if not r["asia_compressed35"]]),
            "contrast": compare([r for r in tagged35 if r["asia_compressed35"]],
                                [r for r in tagged35 if not r["asia_compressed35"]],
                                "ASIA_LT35_vs_NORMAL"),
        },
        "daily_table": [
            {"session_date": int(r["session_date"]),
             "asia_range": round(float(r["asia_range"]), 2),
             "adr14": round(float(r["adr14"]), 2),
             "asia_vs_adr": round(float(r["asia_vs_adr"]), 3),
             "compressed": bool(r["compressed"]),
             "break_side": r["break_side"],
             "fakeout": bool(r["fakeout"]),
             "range_expansion": round(float(r["range_expansion"]), 2)}
            for _, r in days_df.iterrows()
        ],
    }
    out["walk_forward_zone_compressed"] = wf_lift(tagged, "asia_compressed")
    return out


# ---------------------------------------------------------------------------
# item 13 - overtrade / tilt guard
# ---------------------------------------------------------------------------
def runs_test(bits: np.ndarray) -> dict:
    """Wald-Wolfowitz runs test for the win/loss sequence."""
    n = len(bits)
    n1 = int(bits.sum())
    n0 = n - n1
    if n1 < 5 or n0 < 5:
        return {"available": False}
    runs = 1 + int(np.sum(bits[1:] != bits[:-1]))
    mu = 2.0 * n1 * n0 / n + 1.0
    var = 2.0 * n1 * n0 * (2.0 * n1 * n0 - n) / (n * n * (n - 1))
    z = (runs - mu) / math.sqrt(var)
    from math import erfc, sqrt
    p = float(erfc(abs(z) / sqrt(2)))
    return {"available": True, "runs": runs, "expected_runs": round(mu, 1),
            "z": round(z, 2), "p_value": round(p, 4),
            "interpretation": ("more runs than expected -> wins/losses alternate more "
                               "than random (no clustering)" if z > 0 else
                               "fewer runs than expected -> wins/losses cluster")}


def analyse_tilt(df: pd.DataFrame, recs: list[dict]) -> dict:
    ordered = sorted(recs, key=lambda r: r["touch_time"])
    wins = np.asarray([bool(r["bounce_2_atr"]) for r in ordered], dtype=bool)
    # one signal per M5 bar removes the artificial same-bar clustering
    seen, dedup = set(), []
    for r in ordered:
        if r["touch_time"] in seen:
            continue
        seen.add(r["touch_time"])
        dedup.append(r)
    dwins = np.asarray([bool(r["bounce_2_atr"]) for r in dedup], dtype=bool)

    def streak_stats(bits: np.ndarray) -> dict:
        n = len(bits)
        base_fail = 1.0 - float(bits.mean())
        # conditional P(fail at t | previous k all fail)
        cond = {}
        for k in range(0, 5):
            if k == 0:
                vals = [not bits[t] for t in range(n)]
            else:
                vals = [not bits[t] for t in range(k, n) if not bits[t - k:t].any()]
            cond[str(k)] = {
                "n": len(vals),
                "p_fail": round(100.0 * float(np.mean(vals)), 1) if vals else None,
                "expected_independent": round(100.0 * base_fail, 1),
            }
        # observed vs independent streak windows
        obs3 = sum(1 for t in range(2, n) if not bits[t - 2:t + 1].any())
        win3 = max(n - 2, 0)
        exp3 = win3 * base_fail ** 3
        obs4 = sum(1 for t in range(3, n) if not bits[t - 3:t + 1].any())
        exp4 = max(n - 3, 0) * base_fail ** 4
        return {
            "n": n, "base_fail_pct": round(100.0 * base_fail, 1),
            "conditional_fail": cond,
            "streak3": {"observed": int(obs3), "expected_independent": round(exp3, 1),
                        "ratio": round(obs3 / exp3, 2) if exp3 > 0 else None},
            "streak4": {"observed": int(obs4), "expected_independent": round(exp4, 1),
                        "ratio": obs4 / exp4 if exp4 > 0 else None},
            "runs_test": runs_test(bits),
        }

    full = streak_stats(wins)
    dedup_stats = streak_stats(dwins)
    cut = int(len(ordered) * 0.6)
    is_bits = wins[:cut]
    oos_bits = wins[cut:]

    out = {
        "proxy": "a zone first-touch counts as one 'trade'; failure = bounce_2_atr is False. "
                 "This is a zone-quality proxy, NOT a live trade log (no entry/SL/TP exists).",
        "n_signals": len(wins), "n_dedup_bars": len(dedup),
        "base_fail_pct": full["base_fail_pct"],
        "all_signals": full,
        "one_per_bar": dedup_stats,
        "is": streak_stats(is_bits), "oos": streak_stats(oos_bits),
        "ui_spec": {
            "scope": "UI alert only - no order blocking, no auto-disable of the engine",
            "states": [
                {"id": "NORMAL", "suggested_threshold": "fewer than 2 consecutive failures"},
                {"id": "CAUTION", "suggested_threshold": "2 consecutive failures",
                 "ui": "show a yellow banner + suggest a 30-minute cooldown"},
                {"id": "TILT", "suggested_threshold": "3 consecutive failures",
                 "ui": "red banner, require an explicit 'continue' acknowledgement"},
                {"id": "LOCKOUT", "suggested_threshold": "4 consecutive failures or 3 in 90 minutes",
                 "ui": "soft lock: disable new-zone highlighting until the next UTC day "
                       "or a manual reset"},
            ],
            "reset_rules": [
                "one bounce_2_atr zone resets the streak counter to 0",
                "streak counter resets at the UTC day boundary even without a win",
                "cooldown timer restarts on every new failure",
            ],
            "copy_th": {
                "CAUTION": "แพ้ติด 2 ไม้ — พัก 30 นาที แล้วค่อยดูใหม่",
                "TILT": "แพ้ติด 3 ไม้ — หยุดดูกราฟสักครู่ อย่าเพิ่มขนาด",
                "LOCKOUT": "แพ้ติด 4 ไม้ / 3 ไม้ใน 90 นาที — ระบบพักการแจ้งเตือนถึงวันถัดไป",
            },
            "inputs": ["zone_id", "touch_utc", "outcome (bounce_2_atr / broke / unresolved)",
                       "signal_seq", "streak_len", "last_fail_utc"],
            "storage": "data/live/zone_outcomes.csv already holds the outcome fields; "
                       "add streak_len + last_fail_utc as derived columns",
        },
        "calibration_note": "thresholds are proposed from the observed conditional failure "
                            "probabilities and the false-alarm rate under independence; "
                            "the guard must be validated against the live outcome log once it exists",
    }
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tick-days", type=int, default=TICK_DAYS)
    ap.add_argument("--rebuild-ticks", action="store_true",
                    help="ignore the derived tick artefacts and re-pull ticks")
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    etb_cache = CSVOUT / "batch3_item10_etb1000_bars.csv.gz"
    spread_cache = CSVOUT / "batch3_item9_m5_spread.csv.gz"
    tick_meta_path = CSVOUT / "batch3_tick_meta.json"

    payload: dict = {
        "batch": 3,
        "work_order": "DEEPSEEK_WORK_ORDER_PHASE2.md items 9-13",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "method": {
            "timezone": "broker EET/EEST -> UTC via hub.core.server_to_utc (EU DST)",
            "causality": "zones use bars <= k; labels use bars > touch; invalidation wins same-bar",
            "oos": "chronological 60% IS / 40% OOS by time + 5-fold expanding window",
            "target": "bounce_2_atr = +2xATR(14) before close-invalidation; bounce_2r reported too",
            "stats": "Wilson 95% CI, two-proportion z-test, Wald-Wolfowitz runs test",
            "app_modified": False,
        },
        "data": {},
    }

    # ---- tick tape -> derived artefacts (cached) ----
    if args.rebuild_ticks or not etb_cache.exists() or not spread_cache.exists():
        log(f"pulling {args.tick_days} days of MT5 XAUUSDm ticks (streamed) ...")
        etb, spread_tbl, tick_meta = build_tick_artifacts(args.tick_days)
        log(f"  ticks: {tick_meta['n_ticks']}  {tick_meta['start_utc']} -> {tick_meta['end_utc']}")
        etb.to_csv(etb_cache, index=False, compression="gzip")
        spread_tbl.to_csv(spread_cache, index=False, compression="gzip")
        tick_meta_path.write_text(json.dumps(tick_meta, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    else:
        etb = pd.read_csv(etb_cache)
        spread_tbl = pd.read_csv(spread_cache)
        if tick_meta_path.exists():
            tick_meta = json.loads(tick_meta_path.read_text(encoding="utf-8"))
            tick_meta["cached"] = True
        else:
            tick_meta = {"n_ticks": int(len(etb) * ETB_TICKS),
                         "start_utc": utc_iso(int(etb["time"].iloc[0])),
                         "end_utc": utc_iso(int(etb["time"].iloc[-1])),
                         "days_back": args.tick_days, "cached": True}
        log(f"reusing tick artefacts: {len(etb)} ETB bars, {len(spread_tbl)} M5 spread rows")
    payload["data"]["tick_tape"] = tick_meta

    etb = core.add_time_features(etb.sort_values("time").reset_index(drop=True))
    etb = etb.drop_duplicates("time").reset_index(drop=True)
    dur = np.diff(etb["time"].to_numpy(dtype=np.int64))
    dur = dur[dur > 0]
    med_min = float(np.median(dur)) / 60.0 if len(dur) else 5.0
    horizon_etb = int(np.clip(round(ETB_TARGET_MINUTES / max(med_min, 1e-6)), 24, 160))
    max_age_etb = int(np.clip(round(ETB_MAXAGE_MINUTES / max(med_min, 1e-6)), 288, 2000))
    etb_meta = {"median_minutes": round(med_min, 2), "horizon": horizon_etb,
                "max_age": max_age_etb}
    log(f"ETB: {len(etb)} bars, median {med_min:.2f} min/bar, horizon {horizon_etb} bars")

    # ---- MT5 M5 bars (last 10k) with the true tick spread merged in ----
    m5 = core.load_mt5_cached("XAUUSDm", "M5", 10000)
    if m5 is None:
        raise SystemExit("MT5 M5 cache unavailable")
    m5 = m5.sort_values("time").reset_index(drop=True)
    m5 = m5.merge(spread_tbl, on="time", how="left")
    m5 = core.add_time_features(m5)
    m5["spread_pts"] = m5["spread"].fillna(0.0)

    # ---- item 11 / 12 / 13: long CSV history ----
    log(f"loading CSV M5 ({CSV_M5_BARS} bars) for items 11-13 ...")
    csv_df = core.load_csv("M5", CSV_M5_BARS)
    csv_atr = core.compute_atr(csv_df, 14)
    csv_recs = core.scan_touches(csv_df, csv_atr, horizon=M5_HORIZON, max_age=M5_MAX_AGE)
    log(f"  CSV M5: {len(csv_df)} bars -> {len(csv_recs)} zone records")
    payload["data"]["csv_m5"] = {
        "n_bars": len(csv_df), "n_records": len(csv_recs),
        "start_utc": utc_iso(int(csv_df["time"].iloc[0])),
        "end_utc": utc_iso(int(csv_df["time"].iloc[-1])),
    }

    log("item 11: sweep snapback speed ...")
    payload["item11"] = analyse_sweep(csv_df, csv_recs)
    g = payload["item11"]["full"]["groups"]
    log(f"  sweeps n={payload['item11']['n_sweeps']} groups={ {k: v['n'] for k, v in g.items()} }")

    log("item 12: Asian range compression ...")
    payload["item12"] = analyse_asian(csv_df, csv_recs, csv_atr)
    log(f"  days={payload['item12']['n_days']} compressed={payload['item12']['n_compressed']}")

    log("item 13: overtrade / tilt guard calibration ...")
    payload["item13"] = analyse_tilt(csv_df, csv_recs)
    log(f"  signals={payload['item13']['n_signals']} base_fail={payload['item13']['base_fail_pct']}%")

    # ---- items 9 & 10: M5 zones on the tick window ----
    log("scanning MT5 M5 bars (tick spread merged) ...")
    m5 = m5.drop_duplicates("time").sort_values("time").reset_index(drop=True)
    m5_atr = core.compute_atr(m5, 14)
    m5_recs = core.scan_touches(m5, m5_atr, horizon=M5_HORIZON, max_age=M5_MAX_AGE)
    n_spread = int(m5["tick_count"].notna().sum())
    log(f"  MT5 M5: {len(m5)} bars ({n_spread} with tick spread) -> {len(m5_recs)} records")
    payload["data"]["mt5_m5"] = {
        "n_bars": len(m5), "n_records": len(m5_recs), "n_bars_with_tick_spread": n_spread,
        "start_utc": utc_iso(int(m5["time"].iloc[0])),
        "end_utc": utc_iso(int(m5["time"].iloc[-1])),
    }
    payload["data"]["etb"] = {"n_bars": len(etb), **etb_meta,
                              "start_utc": utc_iso(int(etb["time"].iloc[0])),
                              "end_utc": utc_iso(int(etb["time"].iloc[-1]))}

    log("item 9: abnormal spread guard ...")
    payload["item9"] = analyse_spread(m5, m5_recs)
    log(f"  events={payload['item9']['n_event']} of {payload['item9']['n_valid']} touches")

    log("item 10: equal-tick bars ...")
    etb_atr = core.compute_atr(etb, 14)
    etb_recs = core.scan_touches(etb, etb_atr, horizon=horizon_etb, max_age=max_age_etb)
    log(f"  ETB: {len(etb_recs)} zones (median {med_min:.2f} min/bar)")
    payload["item10"] = analyse_etb(m5, m5_recs, etb, etb_recs, etb_meta)
    log(f"  ETB confluence: {payload['item10']['m5_window']['n_with_etb_confluence']} of "
        f"{payload['item10']['m5_window']['n_zones']} M5 zones")

    # ---- CSV evidence tables ----
    rows9 = []
    for sample in ("full", "oos"):
        for b in SPREAD_BUCKETS:
            g = payload["item9"][sample]["buckets"].get(b)
            if g and g.get("n"):
                rows9.append({"sample": sample, "bucket": b, "n": g["n"],
                              "pct_2atr": g["bounce_2_atr"]["pct"],
                              "ci_lo": g["bounce_2_atr"]["ci_lo"],
                              "ci_hi": g["bounce_2_atr"]["ci_hi"],
                              "broke_pct": g["broke"]["pct"]})
    if rows9:
        pd.DataFrame(rows9).to_csv(CSVOUT / "batch3_item9_spread_buckets.csv", index=False)

    rows10 = []
    for side in ("all", "with_etb_confluence", "without_etb_confluence"):
        for sample in ("full", "oos"):
            g = payload["item10"]["m5_window"][sample][side]
            if g.get("n"):
                rows10.append({"series": "M5", "sample": sample, "group": side, "n": g["n"],
                               "pct_2atr": g["bounce_2_atr"]["pct"],
                               "ci_lo": g["bounce_2_atr"]["ci_lo"],
                               "ci_hi": g["bounce_2_atr"]["ci_hi"]})
    for sample in ("full", "oos"):
        g = payload["item10"]["etb"][sample]["all"]
        if g.get("n"):
            rows10.append({"series": "ETB1000", "sample": sample, "group": "all", "n": g["n"],
                           "pct_2atr": g["bounce_2_atr"]["pct"],
                           "ci_lo": g["bounce_2_atr"]["ci_lo"],
                           "ci_hi": g["bounce_2_atr"]["ci_hi"]})
    if rows10:
        pd.DataFrame(rows10).to_csv(CSVOUT / "batch3_item10_etb_vs_m5.csv", index=False)

    rows11 = []
    for sample in ("full", "oos"):
        for grp, g in payload["item11"][sample]["groups"].items():
            rows11.append({"sample": sample, "group": grp, "n": g["n"],
                           "pct_2atr": g["bounce_2_atr"]["pct"],
                           "ci_lo": g["bounce_2_atr"]["ci_lo"],
                           "ci_hi": g["bounce_2_atr"]["ci_hi"],
                           "broke_pct": g["broke"]["pct"]})
    if rows11:
        pd.DataFrame(rows11).to_csv(CSVOUT / "batch3_item11_snapback_groups.csv", index=False)

    pd.DataFrame(payload["item12"]["daily_table"]).to_csv(
        CSVOUT / "batch3_item12_asian_days.csv", index=False)

    rows13 = []
    for key in ("all_signals", "one_per_bar"):
        st = payload["item13"][key]
        for k, v in st["conditional_fail"].items():
            rows13.append({"series": key, "consecutive_fails": k, "n": v["n"],
                           "p_fail_pct": v["p_fail"],
                           "expected_independent_pct": v["expected_independent"]})
    pd.DataFrame(rows13).to_csv(CSVOUT / "batch3_item13_streak_calibration.csv", index=False)

    out_path = RESULTS / "phase2_batch_3.json"
    out_path.write_text(json.dumps(sanitize(payload), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    log(f"wrote {out_path}")
    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
