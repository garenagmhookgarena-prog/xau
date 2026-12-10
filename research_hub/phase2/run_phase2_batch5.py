#!/usr/bin/env python
"""Phase 2 - Batch 5 runner (work-order items 18-22).

Item 18 Time-to-Bounce.  A bar-by-bar path is rebuilt from each first-touch so
        the "still inside the zone and has not bounced >=0.5xATR after k bars"
        state is observable in real time; eventual bounce / invalidation is
        measured conditional on surviving k = 1..10 bars.
Item 19 Touch Candle Shape.  The touch bar is classified as pin (dominant wick
        >=60% of range) in the favourable / adverse direction, engulfing,
        doji or normal, and tested against bounce_2_atr.
Item 20 ATR Squeeze Before Touch.  ATR(14) at the touch is compared with its
        lowest value over the previous 50 bars (strict squeeze) and with its
        percentile bucket; bounce rates are compared.
Item 21 Post-News Cool-down.  Bars with true range >=3x the prior ATR are
        "impulses"; zones whose origin falls in the first 0-15 min, 15-30 min,
        30-60 min or later are compared.
Item 22 Partial-TP vs Full-TP Simulation.  The same rebuilt path drives a
        gross P&L simulation (in ATR units, no spread/fees) for:
          A) full exit at +1.5xATR
          B) 50% at +1.0xATR, stop to breakeven, remainder to +2.5xATR
        Both use the structural zone-invalidation close as the stop.

Zone-Only research: the simulator is a research measurement on the price path,
not an order system; ``app/`` is never modified and all outputs go to
``phase2/results/``.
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

CSV_BARS = {"M5": 50000, "M15": 15000}
HORIZON = {"M5": 48, "M15": 32}
MAX_AGE = {"M5": 576, "M15": 192}

STUCK_BOUNCE_ATR = 0.5
STUCK_THRESHOLDS = [1, 2, 3, 5, 6, 8, 10]
PIN_WICK_FRAC = 0.60
DOJI_BODY_FRAC = 0.10
SQUEEZE_LOOKBACK = 50
IMPULSE_MULT = 3.0
NEWS_WINDOWS = [("0-15m", 0, 900), ("15-30m", 900, 1800),
                ("30-60m", 1800, 3600), ("later", 3600, 10 ** 9)]

TP_FULL = 1.5
TP_PARTIAL_FIRST = 1.0
TP_PARTIAL_RUNNER = 2.5


# ---------------------------------------------------------------------------
# helpers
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


def diff_test_min(k1: int, n1: int, k2: int, n2: int, min_n: int = 10) -> dict:
    if n1 < min_n or n2 < min_n:
        return {"diff_pp": None, "p_value": None,
                "note": f"group n<{min_n}: descriptive only, no test"}
    return diff_test(k1, n1, k2, n2)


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


def split_by(recs: list[dict], key_fn) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for r in recs:
        buckets.setdefault(str(key_fn(r)), []).append(r)
    return buckets


def wf_lift(recs: list[dict], flag_key: str, folds: int = 5) -> dict:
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
            row["p_value"] = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])["p_value"]
        rows.append(row)
    lifts = [r["lift_pp"] for r in rows if r.get("lift_pp") is not None]
    return {"folds": rows, "n_valid_folds": len(lifts),
            "mean_lift_pp": round(float(np.mean(lifts)), 1) if lifts else None,
            "folds_positive": int(sum(1 for v in lifts if v > 0))}


# ---------------------------------------------------------------------------
# data + path
# ---------------------------------------------------------------------------
def load_and_scan(tf: str, bars: int) -> tuple[pd.DataFrame, np.ndarray, list[dict]]:
    df = core.load_csv(tf, bars)
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    log(f"  {tf}: {len(df)} bars -> {len(recs)} first-touch records")
    return df, atr, recs


def forward_path(df: pd.DataFrame, rec: dict, atr: np.ndarray) -> dict | None:
    """Rebuild the forward path from the touch bar (bars > i only)."""
    i = int(rec["touch_idx"])
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    dem = rec["type"] == "DEMAND"
    zlo, zhi = float(rec["low"]), float(rec["high"])
    a = max(float(atr[i]), 1e-6)
    R = max(zhi - zlo, 0.5 * a)
    ref = max(zlo, min(zhi, l[i])) if dem else max(zlo, min(zhi, h[i]))
    horizon = int(rec["horizon_bars"])
    favs, advs, closes, invalids, nears = [], [], [], [], []
    invalid_bar = None
    for f in range(i + 1, min(len(df), i + 1 + horizon)):
        fav = ((h[f] - ref) if dem else (ref - l[f])) / a
        adv = ((ref - l[f]) if dem else (h[f] - ref)) / a
        inv = bool(c[f] < zlo - 0.2 * atr[f]) if dem else bool(c[f] > zhi + 0.2 * atr[f])
        near = bool((c[f] >= zlo - 0.25 * a) and (c[f] <= zhi + 0.25 * a)) if dem else \
               bool((c[f] >= zlo - 0.25 * a) and (c[f] <= zhi + 0.25 * a))
        favs.append(float(fav))
        advs.append(float(adv))
        closes.append(float((c[f] - ref) / a) * (1.0 if dem else -1.0))
        invalids.append(inv)
        nears.append(near)
        if inv:
            invalid_bar = f - i
            break
    if not favs:
        return None
    return {
        "i": i, "dem": dem, "zlo": zlo, "zhi": zhi, "a": a, "R": R, "ref": ref,
        "fav": np.asarray(favs), "adv": np.asarray(advs),
        "close_ret": np.asarray(closes), "invalid": np.asarray(invalids),
        "near": np.asarray(nears), "invalid_bar": invalid_bar,
        "n_bars": len(favs),
    }


def attach_paths(df, recs, atr) -> None:
    for r in recs:
        p = forward_path(df, r, atr)
        r["_path"] = p
        if p is None:
            continue
        r["stuck_bars"] = None
        r["path_n"] = p["n_bars"]
    log(f"  paths rebuilt for {sum(1 for r in recs if r.get('_path'))} records")


# ---------------------------------------------------------------------------
# item 18 - time to bounce
# ---------------------------------------------------------------------------
def analyse_time_to_bounce(recs: list[dict], tf: str) -> dict:
    def eligible_at(T: int) -> list[dict]:
        out = []
        for r in recs:
            p = r.get("_path")
            if p is None or p["n_bars"] < T:
                continue
            fav = p["fav"][:T]
            inv = p["invalid"][:T]
            if bool(inv.any()):
                continue
            if float(np.max(fav)) >= STUCK_BOUNCE_ATR:
                continue
            if not bool(p["near"][T - 1]):
                continue
            out.append(r)
        return out

    rows = []
    for T in STUCK_THRESHOLDS:
        eligible = eligible_at(T)
        bounced = sum(1 for r in eligible if r["bounce_2_atr"])
        invalid = sum(1 for r in eligible if r["broke"])
        rows.append({
            "bars_stuck": T,
            "n_at_risk": len(eligible),
            "n_bounced": bounced,
            "p_bounce": rate_stats([r["bounce_2_atr"] for r in eligible]) if eligible else {"n": 0},
            "p_invalidate": rate_stats([r["broke"] for r in eligible]) if eligible else {"n": 0},
        })
    contrasts = {}
    for T in (1, 6):
        stuck = eligible_at(T)
        stuck_ids = {id(r) for r in stuck}
        rest = [r for r in recs if r.get("_path") is not None and id(r) not in stuck_ids]
        contrasts[f"stuck_{T}_vs_rest"] = compare(stuck, rest, f"STUCK_{T}B_vs_REST")
    # hazard: of zones still valid and un-bounced at bar t, what happens next?
    hazards = []
    for t in range(0, 12):
        at_risk = 0
        for r in recs:
            p = r.get("_path")
            if p is None or p["n_bars"] <= t:
                continue
            fav = p["fav"][:t]
            inv = p["invalid"][:t]
            if bool(inv.any()) or float(np.max(fav) if len(fav) else 0.0) >= STUCK_BOUNCE_ATR:
                continue
            at_risk += 1
        hazards.append({"bars": t, "n_still_in_play": at_risk,
                        "pct_of_all": round(100.0 * at_risk / len(recs), 1)})
    base = group_summary(recs)["bounce_2_atr"]
    out = {
        "tf": tf, "n_records": len(recs),
        "definition": {
            "stuck": f"still close-inside the zone band and MFE < {STUCK_BOUNCE_ATR}xATR "
                     f"after T bars, not invalidated",
            "p_bounce": "eventual bounce_2_atr (from the touch, whole horizon)",
            "p_invalidate": "eventual close-invalidation",
        },
        "base_bounce_2_atr": base,
        "thresholds": rows,
        "contrasts": contrasts,
        "hazards": hazards,
    }
    return out


# ---------------------------------------------------------------------------
# item 19 - touch candle shape
# ---------------------------------------------------------------------------
def classify_candle(o, h, l, c, i: int, dem: bool) -> str:
    rng = max(h[i] - l[i], 1e-9)
    body = abs(c[i] - o[i])
    upper = h[i] - max(o[i], c[i])
    lower = min(o[i], c[i]) - l[i]
    fav_wick = lower if dem else upper
    adv_wick = upper if dem else lower
    if fav_wick / rng >= PIN_WICK_FRAC:
        return "PIN_FAV"
    if adv_wick / rng >= PIN_WICK_FRAC:
        return "PIN_AGAINST"
    if i >= 1:
        prev_body = abs(c[i - 1] - o[i - 1])
        bullish = c[i] > o[i]
        engulf = (body > prev_body
                  and min(o[i], c[i]) <= min(o[i - 1], c[i - 1])
                  and max(o[i], c[i]) >= max(o[i - 1], c[i - 1]))
        if engulf and ((dem and bullish) or ((not dem) and not bullish)):
            return "ENGULF_FAV"
    if body / rng <= DOJI_BODY_FRAC:
        return "DOJI"
    return "NORMAL"


def analyse_candles(df: pd.DataFrame, recs: list[dict], tf: str) -> dict:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    for r in recs:
        r["candle"] = classify_candle(o, h, l, c, int(r["touch_idx"]),
                                      r["type"] == "DEMAND")
        r["pin_fav"] = r["candle"] == "PIN_FAV"
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)
    groups = ["PIN_FAV", "PIN_AGAINST", "ENGULF_FAV", "DOJI", "NORMAL"]

    def build(block: list[dict]) -> dict:
        out = {"groups": {}, "pin_vs_rest": compare([r for r in block if r["pin_fav"]],
                                                    [r for r in block if not r["pin_fav"]],
                                                    "PIN_FAV_vs_REST")}
        for g in groups:
            sub = [r for r in block if r["candle"] == g]
            if sub:
                out["groups"][g] = group_summary(sub)
        out["pin_against_vs_fav"] = compare(
            [r for r in block if r["candle"] == "PIN_AGAINST"],
            [r for r in block if r["candle"] == "PIN_FAV"],
            "PIN_AGAINST_vs_PIN_FAV")
        return out

    out = {"tf": tf, "n_records": len(recs),
           "share_pct": {k: round(100.0 * len(v) / len(recs), 1)
                         for k, v in split_by(recs, lambda r: r["candle"]).items()},
           "full": build(tr), "oos": build(oos)}
    out["walk_forward_pin"] = wf_lift(recs, "pin_fav")
    return out


# ---------------------------------------------------------------------------
# item 20 - ATR squeeze before touch
# ---------------------------------------------------------------------------
def analyse_squeeze(recs: list[dict], tf: str) -> dict:
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        buckets = {}
        for b in ("new_low", "1.0-1.25x", "1.25-1.5x", ">1.5x"):
            sub = [r for r in block if r["squeeze_bucket"] == b]
            if sub:
                buckets[b] = group_summary(sub)
        return {
            "buckets": buckets,
            "strict_vs_rest": compare([r for r in block if r["squeeze"]],
                                      [r for r in block if not r["squeeze"]],
                                      "ATR_NEW_LOW_vs_REST"),
            "le125_vs_over15": compare([r for r in block if r["squeeze_ratio"] <= 1.25],
                                       [r for r in block if r["squeeze_ratio"] > 1.5],
                                       "ATR_LE1.25_vs_GT1.5"),
        }

    out = {"tf": tf, "n_records": len(recs),
           "n_new_low": int(sum(1 for r in recs if r["squeeze"])),
           "definition": {
               "squeeze": f"ATR(14) at touch <= min(ATR over previous {SQUEEZE_LOOKBACK} bars)",
               "ratio": "ATR at touch / median ATR of the previous 50 bars",
           },
           "full": build(tr), "oos": build(oos)}
    out["walk_forward_strict"] = wf_lift(recs, "squeeze")
    return out


# ---------------------------------------------------------------------------
# item 21 - post-news cool-down
# ---------------------------------------------------------------------------
def analyse_news(recs: list[dict], tf: str) -> dict:
    def window_of(r: dict) -> str:
        if r.get("last_impulse_age") is None:
            return "none"
        age = r["last_impulse_age"]
        for name, lo, hi in NEWS_WINDOWS:
            if lo <= age < hi:
                return name
        return "later"

    for r in recs:
        r["news_window"] = window_of(r)
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        groups = {}
        for name, _lo, _hi in NEWS_WINDOWS + [("none", 0, 0)]:
            sub = [r for r in block if r["news_window"] == name]
            if sub:
                groups[name] = group_summary(sub)
        return {
            "groups": groups,
            "first15_vs_later": compare(
                [r for r in block if r["news_window"] == "0-15m"],
                [r for r in block if r["news_window"] in ("30-60m", "later", "none")],
                "FIRST15_vs_LATER"),
            "30_60_vs_later": compare(
                [r for r in block if r["news_window"] == "30-60m"],
                [r for r in block if r["news_window"] in ("later", "none")],
                "MIN30_60_vs_LATER"),
            "first15_vs_30_60": compare(
                [r for r in block if r["news_window"] == "0-15m"],
                [r for r in block if r["news_window"] == "30-60m"],
                "FIRST15_vs_30_60"),
        }

    out = {"tf": tf, "n_records": len(recs),
           "n_impulse_bars": None,
           "share_pct": {k: round(100.0 * len(v) / len(recs), 1)
                         for k, v in split_by(recs, lambda r: r["news_window"]).items()},
           "definition": {
               "impulse": f"true range >= {IMPULSE_MULT}x ATR(14) of the previous bar",
               "age": "minutes from the last impulse bar to the zone origin",
               "windows": [w[0] for w in NEWS_WINDOWS],
           },
           "full": build(tr), "oos": build(oos)}
    return out


# ---------------------------------------------------------------------------
# item 22 - partial vs full TP simulation
# ---------------------------------------------------------------------------
def simulate_path(p: dict) -> dict:
    """Gross P&L in ATR units for the two exit rules (long/short symmetric)."""
    fav, adv, close_ret = p["fav"], p["adv"], p["close_ret"]
    inv = p["invalid"]
    n = len(fav)

    # --- A: full exit at +1.5xATR, structural invalidation as stop ---
    a_pnl, a_reason = None, None
    for f in range(n):
        if fav[f] >= TP_FULL:
            a_pnl, a_reason = TP_FULL, "tp"
            break
        if inv[f]:
            a_pnl, a_reason = float(close_ret[f]), "invalid"
            break
    if a_pnl is None:
        a_pnl, a_reason = float(close_ret[-1]), "timeout"

    # --- B: 50% at +1.0, stop to breakeven, runner to +2.5 ---
    b_pnl, b_reason = None, None
    partial = False
    armed_from = None
    for f in range(n):
        if not partial:
            if fav[f] >= TP_PARTIAL_FIRST:
                # take half at +1.0; if the same bar already reached +2.5, runner exits there
                if fav[f] >= TP_PARTIAL_RUNNER:
                    b_pnl, b_reason = 0.5 * TP_PARTIAL_FIRST + 0.5 * TP_PARTIAL_RUNNER, "tp2"
                    break
                partial = True
                armed_from = f + 1
                if inv[f]:
                    # close-invalidated on the trigger bar: runner exits at the close
                    half = 0.5 * close_ret[f]
                    b_pnl, b_reason = 0.5 * TP_PARTIAL_FIRST + half, "partial_then_invalid"
                    break
                continue
            if inv[f]:
                b_pnl, b_reason = float(close_ret[f]), "invalid"
                break
        else:
            if f >= armed_from:
                if fav[f] >= TP_PARTIAL_RUNNER:
                    b_pnl, b_reason = 0.5 * TP_PARTIAL_FIRST + 0.5 * TP_PARTIAL_RUNNER, "tp2"
                    break
                if adv[f] >= 0.0:
                    b_pnl, b_reason = 0.5 * TP_PARTIAL_FIRST + 0.0, "breakeven"
                    break
                if inv[f]:
                    b_pnl, b_reason = 0.5 * TP_PARTIAL_FIRST + 0.5 * close_ret[f], "runner_invalid"
                    break
    if b_pnl is None:
        if partial:
            b_pnl = 0.5 * TP_PARTIAL_FIRST + 0.5 * float(close_ret[-1])
            b_reason = "timeout_partial"
        else:
            b_pnl, b_reason = float(close_ret[-1]), "timeout"
    return {"full_pnl": float(a_pnl), "full_reason": a_reason,
            "partial_pnl": float(b_pnl), "partial_reason": b_reason,
            "partial_used": bool(partial)}


def paired_stats(full_vals: list[float], part_vals: list[float]) -> dict:
    from math import erfc, sqrt
    a = np.asarray(full_vals, dtype=np.float64)
    b = np.asarray(part_vals, dtype=np.float64)
    d = b - a
    n = len(d)
    if n < 2:
        return {"n": n}
    mean = float(d.mean())
    sd = float(d.std(ddof=1))
    se = sd / math.sqrt(n) if sd > 0 else 0.0
    z = mean / se if se > 0 else 0.0
    p = float(erfc(abs(z) / sqrt(2))) if se > 0 else 1.0
    return {
        "n": n,
        "mean_diff_atr": round(mean, 4),
        "sd_diff_atr": round(sd, 4),
        "t_stat": round(z, 2),
        "p_value": round(p, 4),
        "partial_better_pct": round(100.0 * float((d > 0).mean()), 1),
        "partial_worse_pct": round(100.0 * float((d < 0).mean()), 1),
    }


def pnl_stats(values: list[float]) -> dict:
    v = np.asarray(values, dtype=np.float64)
    if v.size == 0:
        return {"n": 0}
    wins = v[v > 0]
    losses = v[v < 0]
    gp = float(wins.sum())
    gl = float(-losses.sum())
    return {
        "n": int(v.size),
        "mean_atr": round(float(v.mean()), 4),
        "median_atr": round(float(np.median(v)), 4),
        "std_atr": round(float(v.std(ddof=1)), 4) if v.size > 1 else 0.0,
        "win_pct": round(100.0 * float((v > 0).mean()), 1),
        "avg_win": round(float(wins.mean()), 3) if wins.size else None,
        "avg_loss": round(float(losses.mean()), 3) if losses.size else None,
        "profit_factor": round(gp / gl, 3) if gl > 0 else None,
        "total_atr": round(float(v.sum()), 1),
    }


def analyse_tp(recs: list[dict], tf: str) -> dict:
    sims = []
    for r in recs:
        p = r.get("_path")
        if p is None:
            continue
        s = simulate_path(p)
        s["touch_time"] = r["touch_time"]
        s["type"] = r["type"]
        sims.append(s)
    tr = sorted(sims, key=lambda s: s["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def block(sub: list[dict]) -> dict:
        return {
            "n": len(sub),
            "full": pnl_stats([s["full_pnl"] for s in sub]),
            "partial": pnl_stats([s["partial_pnl"] for s in sub]),
            "paired": paired_stats([s["full_pnl"] for s in sub],
                                   [s["partial_pnl"] for s in sub]),
            "partial_used_pct": round(100.0 * sum(1 for s in sub if s["partial_used"]) / len(sub), 1)
            if sub else None,
        }

    out = {
        "tf": tf, "n_sims": len(sims), "horizon_bars": HORIZON[tf],
        "rules": {
            "full": f"exit all at +{TP_FULL}xATR",
            "partial": f"50% at +{TP_PARTIAL_FIRST}xATR, stop to breakeven, "
                       f"remainder at +{TP_PARTIAL_RUNNER}xATR",
            "stop": "structural close-invalidation; targets are intrabar limits",
            "units": "ATR (risk = 1 ATR); gross, no spread/fees",
        },
        "cost_proxy": {
            "median_atr": round(float(np.median([r["atr"] for r in recs])), 3),
            "assumed_spread_usd": 0.24,
            "spread_atr": round(0.24 / max(float(np.median([r["atr"] for r in recs])), 1e-9), 4),
            "note": "both rules pay one full spread on the whole position "
                    "(1 exit vs 2 exits of 50%), so the comparison is cost-neutral",
        },
        "full_sample": block(tr), "oos": block(oos),
    }
    for side in ("DEMAND", "SUPPLY"):
        sub = [s for s in sims if s["type"] == side]
        out[f"by_type_{side}"] = block(sub)
    for reason in ("tp", "tp2", "invalid", "breakeven", "partial_then_invalid",
                   "runner_invalid", "timeout", "timeout_partial"):
        c = sum(1 for s in sims if s["full_reason"] == reason)
        c2 = sum(1 for s in sims if s["partial_reason"] == reason)
        if c or c2:
            out.setdefault("exit_reasons", {})[reason] = {"full": c, "partial": c2}
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", type=str, default="", help="limit to one timeframe")
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    payload: dict = {
        "batch": 5,
        "work_order": "DEEPSEEK_WORK_ORDER_PHASE2.md items 18-22",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "method": {
            "timezone": "broker EET/EEST -> UTC via hub.core.server_to_utc (EU DST)",
            "causality": "zones use bars <= k; labels/paths use bars > touch; "
                         "stuck/squeeze states only use bars <= touch + elapsed bars",
            "oos": "60% IS / 40% OOS by touch time",
            "target": "bounce_2_atr = +2xATR(14); TP simulation is a research proxy",
            "app_modified": False,
        },
        "data": {},
    }

    tfs = [args.tf] if args.tf else ["M5", "M15"]
    sets: dict[str, tuple] = {}
    for tf in tfs:
        log(f"loading CSV {tf} ...")
        df, atr, recs = load_and_scan(tf, CSV_BARS[tf])
        attach_paths(df, recs, atr)
        sets[tf] = (df, atr, recs)
        payload["data"][tf] = {
            "n_bars": len(df), "n_records": len(recs),
            "start_utc": utc_iso(int(df["time"].iloc[0])),
            "end_utc": utc_iso(int(df["time"].iloc[-1])),
        }

    # ---- item 18: time to bounce ----
    log("item 18: time to bounce ...")
    payload["item18"] = {}
    for tf in tfs:
        payload["item18"][tf] = analyse_time_to_bounce(sets[tf][2], tf)
        tbl = payload["item18"][tf]["thresholds"]
        log(f"  {tf}: " + ", ".join(
            f"T={x['bars_stuck']} n={x['n_at_risk']} "
            f"2ATR={x['p_bounce'].get('pct')}%" for x in tbl))

    # ---- item 19: candle shape ----
    log("item 19: touch candle shape ...")
    payload["item19"] = {}
    for tf in tfs:
        df, _atr, recs = sets[tf]
        payload["item19"][tf] = analyse_candles(df, recs, tf)
        log(f"  {tf}: " + ", ".join(
            f"{k}={v}%" for k, v in payload["item19"][tf]["share_pct"].items()))

    # ---- item 20: ATR squeeze ----
    log("item 20: ATR squeeze before touch ...")
    for tf in tfs:
        df, atr, recs = sets[tf]
        atr_series = atr
        for r in recs:
            i = int(r["touch_idx"])
            lo = max(0, i - SQUEEZE_LOOKBACK)
            prev = atr_series[lo:i]
            if len(prev) == 0:
                r["squeeze"] = False
                r["squeeze_ratio"] = 1.0
                r["squeeze_bucket"] = ">1.5x"
                continue
            mn = float(np.min(prev))
            med = float(np.median(prev))
            ratio = float(atr_series[i]) / max(med, 1e-9)
            r["squeeze"] = bool(atr_series[i] <= mn + 1e-12)
            r["squeeze_ratio"] = round(ratio, 3)
            r["squeeze_bucket"] = ("new_low" if r["squeeze"]
                                   else "1.0-1.25x" if ratio <= 1.25
                                   else "1.25-1.5x" if ratio <= 1.5 else ">1.5x")
    payload["item20"] = {tf: analyse_squeeze(sets[tf][2], tf) for tf in tfs}
    for tf in tfs:
        log(f"  {tf}: new_low n={payload['item20'][tf]['n_new_low']}")

    # ---- item 21: post-news cool-down ----
    log("item 21: post-news cool-down ...")
    for tf in tfs:
        df, atr, recs = sets[tf]
        h = df["high"].to_numpy(dtype=np.float64)
        l = df["low"].to_numpy(dtype=np.float64)
        c = df["close"].to_numpy(dtype=np.float64)
        t = df["time"].to_numpy(dtype=np.int64)
        tr_ = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
        tr_[0] = h[0] - l[0]
        prev_atr = np.roll(atr, 1)
        prev_atr[0] = atr[0]
        impulse = tr_ >= IMPULSE_MULT * np.maximum(prev_atr, 1e-9)
        impulse_idx = np.where(impulse)[0]
        for r in recs:
            origin = int(r["origin_idx"])
            prior = impulse_idx[impulse_idx < origin]
            if len(prior) == 0:
                r["last_impulse_age"] = None
                continue
            j = int(prior[-1])
            r["last_impulse_age"] = int(t[origin] - t[j])
        payload["item21"] = payload.get("item21", {})
        payload["item21"][tf] = analyse_news(recs, tf)
        payload["item21"][tf]["n_impulse_bars"] = int(impulse.sum())
        log(f"  {tf}: impulses={payload['item21'][tf]['n_impulse_bars']} " + ", ".join(
            f"{k}={v}%" for k, v in payload["item21"][tf]["share_pct"].items()))

    # ---- item 22: partial vs full TP ----
    log("item 22: partial vs full TP simulation ...")
    payload["item22"] = {}
    for tf in tfs:
        payload["item22"][tf] = analyse_tp(sets[tf][2], tf)
        fs = payload["item22"][tf]["full_sample"]
        log(f"  {tf}: full mean={fs['full']['mean_atr']} ATR, "
            f"partial mean={fs['partial']['mean_atr']} ATR")

    # ---- evidence tables ----
    rows18 = []
    for tf, res in payload["item18"].items():
        for x in res["thresholds"]:
            rows18.append({"tf": tf, "bars_stuck": x["bars_stuck"], "n": x["n_at_risk"],
                           "pct_bounce": x["p_bounce"].get("pct"),
                           "bounce_ci_lo": x["p_bounce"].get("ci_lo"),
                           "bounce_ci_hi": x["p_bounce"].get("ci_hi"),
                           "pct_invalidate": x["p_invalidate"].get("pct")})
    pd.DataFrame(rows18).to_csv(CSVOUT / "batch5_item18_time_to_bounce.csv", index=False)

    rows19 = []
    for tf, res in payload["item19"].items():
        for sample in ("full", "oos"):
            for g, x in res[sample]["groups"].items():
                rows19.append({"tf": tf, "sample": sample, "candle": g, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows19).to_csv(CSVOUT / "batch5_item19_candle_groups.csv", index=False)

    rows20 = []
    for tf, res in payload["item20"].items():
        for sample in ("full", "oos"):
            for b, x in res[sample]["buckets"].items():
                rows20.append({"tf": tf, "sample": sample, "bucket": b, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows20).to_csv(CSVOUT / "batch5_item20_squeeze_groups.csv", index=False)

    rows21 = []
    for tf, res in payload["item21"].items():
        for sample in ("full", "oos"):
            for g, x in res[sample]["groups"].items():
                rows21.append({"tf": tf, "sample": sample, "window": g, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows21).to_csv(CSVOUT / "batch5_item21_news_groups.csv", index=False)

    rows22 = []
    for tf, res in payload["item22"].items():
        for sample in ("full_sample", "oos"):
            for rule in ("full", "partial"):
                x = res[sample][rule]
                rows22.append({"tf": tf, "sample": sample, "rule": rule,
                               "n": x["n"], "mean_atr": x["mean_atr"],
                               "win_pct": x["win_pct"], "profit_factor": x["profit_factor"],
                               "total_atr": x["total_atr"]})
    pd.DataFrame(rows22).to_csv(CSVOUT / "batch5_item22_tp_simulation.csv", index=False)

    out_path = RESULTS / "phase2_batch_5.json"
    out_path.write_text(json.dumps(sanitize(payload), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    log(f"wrote {out_path}")
    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
