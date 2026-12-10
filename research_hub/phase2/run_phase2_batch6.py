#!/usr/bin/env python
"""Phase 2 - Batch 6 runner (work-order items 23-26).

Item 23 Trendline Touch #3 vs Trendline Sweep.  A causal support/resistance line
        is fitted through the last two confirmed swing pivots (fractal, confirmed
        2 bars later).  At each zone first-touch the touch bar is classified as
        trendline touch (within 0.2xATR), trendline sweep (close beyond the line)
        or neither; bounce_2_atr is compared.
Item 24 Quasimodo (QM) proxy.  A zone whose origin bar swept the previous
        confirmed swing and closed back with displacement (sweep-and-reclaim) is
        tagged QM; QM vs ordinary zones is compared OOS.
Item 25 Fakey / 3-bar reversal confirmation.  Fakey (inside bar -> false break
        -> close back) and 3-bar reversal (lower low then strong close above the
        prior high) are checked at the touch bar and within two following bars;
        confirmation vs immediate entry is compared.
Item 26 Trendline slope.  The fitted line's slope in ATR/bar is bucketed and
        tested against bounce_2_atr and invalidation.

Zone-Only research: no Entry/SL/TP/RR, ``app/`` is never modified, every proxy
is labelled, and all outputs go to ``phase2/results/``.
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

PIVOT_K = 2
TL_TOUCH_TOL_ATR = 0.20
TL_SWEEP_ATR = 0.10
QM_SWING_LOOKBACK = 40
QM_MIN_BODY_ATR = 0.50
SLOPE_BUCKETS = ["flat (<0.02)", "0.02-0.05", "0.05-0.10", "steep (>0.10)"]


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
# data
# ---------------------------------------------------------------------------
def load_and_scan(tf: str, bars: int) -> tuple[pd.DataFrame, np.ndarray, list[dict]]:
    df = core.load_csv(tf, bars)
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    log(f"  {tf}: {len(df)} bars -> {len(recs)} first-touch records")
    return df, atr, recs


def find_pivots(arr: np.ndarray, k: int = PIVOT_K) -> tuple[list[int], list[int]]:
    """Fractal pivots and the bar at which each is confirmed (j + k)."""
    n = len(arr)
    idx, conf = [], []
    for j in range(k, n - k):
        window = arr[j - k:j + k + 1]
        if arr[j] <= window.min() + 1e-12:
            idx.append(j)
            conf.append(j + k)
    return idx, conf


def prior_two(piv: list[int], conf: list[int], i: int) -> tuple[int, int] | None:
    pos = int(np.searchsorted(conf, i, side="right")) - 1
    if pos < 1:
        return None
    return piv[pos - 1], piv[pos]


# ---------------------------------------------------------------------------
# item 23 / 26 - trendlines
# ---------------------------------------------------------------------------
def annotate_trendlines(df: pd.DataFrame, recs: list[dict], atr: np.ndarray) -> dict:
    lo = df["low"].to_numpy(dtype=np.float64)
    hi = df["high"].to_numpy(dtype=np.float64)
    cl = df["close"].to_numpy(dtype=np.float64)
    piv_lo, conf_lo = find_pivots(lo)
    piv_hi, conf_hi = find_pivots(hi)
    n_valid = 0
    for r in recs:
        i = int(r["touch_idx"])
        dem = r["type"] == "DEMAND"
        a = max(float(atr[i]), 1e-6)
        r["tl_valid"] = False
        r["tl_group"] = "NO_LINE"
        r["tl_slope_atr"] = None
        r["tl_dist_atr"] = None
        if dem:
            pair = prior_two(piv_lo, conf_lo, i)
            if pair is None:
                continue
            p1, p2 = pair
            if p2 - p1 < 3 or lo[p2] <= lo[p1]:
                continue
            slope = (lo[p2] - lo[p1]) / (p2 - p1)
            line = lo[p1] + slope * (i - p1)
            dist = (lo[i] - line) / a
            swept = bool(cl[i] < line - TL_SWEEP_ATR * a)
        else:
            pair = prior_two(piv_hi, conf_hi, i)
            if pair is None:
                continue
            p1, p2 = pair
            if p2 - p1 < 3 or hi[p2] >= hi[p1]:
                continue
            slope = (hi[p2] - hi[p1]) / (p2 - p1)
            line = hi[p1] + slope * (i - p1)
            dist = (line - hi[i]) / a
            swept = bool(cl[i] > line + TL_SWEEP_ATR * a)
        n_valid += 1
        r["tl_valid"] = True
        r["tl_slope_atr"] = round(float(slope) / a, 4)
        r["tl_dist_atr"] = round(float(dist), 3)
        if swept:
            r["tl_group"] = "TL_SWEPT"
        elif abs(dist) <= TL_TOUCH_TOL_ATR:
            r["tl_group"] = "TL_TOUCH"
        elif abs(dist) <= 0.75:
            r["tl_group"] = "TL_NEAR"
        else:
            r["tl_group"] = "TL_FAR"
    return {"n_valid": n_valid, "n_low_pivots": len(piv_lo), "n_high_pivots": len(piv_hi)}


def analyse_trendline(recs: list[dict], tf: str, diag: dict) -> dict:
    valid = [r for r in recs if r["tl_valid"]]
    tr = sorted(valid, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        groups = {}
        for g in ("TL_TOUCH", "TL_NEAR", "TL_FAR", "TL_SWEPT"):
            sub = [r for r in block if r["tl_group"] == g]
            if sub:
                groups[g] = group_summary(sub)
        return {
            "groups": groups,
            "touch_vs_rest": compare([r for r in block if r["tl_group"] == "TL_TOUCH"],
                                     [r for r in block if r["tl_group"] != "TL_TOUCH"],
                                     "TL_TOUCH_vs_REST"),
            "touch_vs_swept": compare([r for r in block if r["tl_group"] == "TL_TOUCH"],
                                      [r for r in block if r["tl_group"] == "TL_SWEPT"],
                                      "TL_TOUCH_vs_TL_SWEPT"),
            "swept_vs_far": compare([r for r in block if r["tl_group"] == "TL_SWEPT"],
                                    [r for r in block if r["tl_group"] == "TL_FAR"],
                                    "TL_SWEPT_vs_TL_FAR"),
        }

    out = {
        "tf": tf, "n_records": len(recs), "n_valid": len(valid),
        "valid_pct": round(100.0 * len(valid) / len(recs), 1) if recs else None,
        "diag": diag,
        "definition": {
            "trendline": "last two confirmed fractal swing pivots (2 bars each side), "
                         "rising lows for DEMAND / falling highs for SUPPLY",
            "touch": f"|distance low/high to line| <= {TL_TOUCH_TOL_ATR}xATR",
            "sweep": f"close beyond the line by > {TL_SWEEP_ATR}xATR",
        },
        "share_pct": {k: round(100.0 * len(v) / len(valid), 1)
                      for k, v in split_by(valid, lambda r: r["tl_group"]).items()},
        "full": build(tr), "oos": build(oos),
    }
    return out


def analyse_slope(recs: list[dict], tf: str) -> dict:
    valid = [r for r in recs if r["tl_valid"]]
    for r in valid:
        s = abs(float(r["tl_slope_atr"]))
        r["slope_abs"] = s
        if s < 0.02:
            r["slope_bucket"] = SLOPE_BUCKETS[0]
        elif s < 0.05:
            r["slope_bucket"] = SLOPE_BUCKETS[1]
        elif s < 0.10:
            r["slope_bucket"] = SLOPE_BUCKETS[2]
        else:
            r["slope_bucket"] = SLOPE_BUCKETS[3]
    tr = sorted(valid, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        groups = {}
        for b in SLOPE_BUCKETS:
            sub = [r for r in block if r["slope_bucket"] == b]
            if sub:
                groups[b] = group_summary(sub)
        return {
            "groups": groups,
            "steep_vs_flat": compare([r for r in block if r["slope_bucket"] == SLOPE_BUCKETS[3]],
                                     [r for r in block if r["slope_bucket"] == SLOPE_BUCKETS[0]],
                                     "SLOPE_STEEP_vs_FLAT"),
            "moderate_vs_flat": compare([r for r in block if r["slope_bucket"] in
                                         (SLOPE_BUCKETS[1], SLOPE_BUCKETS[2])],
                                        [r for r in block if r["slope_bucket"] == SLOPE_BUCKETS[0]],
                                        "SLOPE_MODERATE_vs_FLAT"),
        }

    out = {"tf": tf, "n_valid": len(valid),
           "definition": "|slope| in ATR per bar, from the last two confirmed pivots",
           "full": build(tr), "oos": build(oos),
           "spearman_slope_vs_2atr_full": round(float(core.spearman(
               [r["slope_abs"] for r in tr],
               [1.0 if r["bounce_2_atr"] else 0.0 for r in tr])), 4),
           "spearman_slope_vs_2atr_oos": round(float(core.spearman(
               [r["slope_abs"] for r in oos],
               [1.0 if r["bounce_2_atr"] else 0.0 for r in oos])), 4)}
    return out


# ---------------------------------------------------------------------------
# item 24 - Quasimodo proxy
# ---------------------------------------------------------------------------
def annotate_qm(df: pd.DataFrame, recs: list[dict], atr: np.ndarray) -> dict:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    piv_lo, conf_lo = find_pivots(l)
    piv_hi, conf_hi = find_pivots(h)
    n_qm = 0
    for r in recs:
        k = int(r["origin_idx"])
        a = max(float(atr[k]), 1e-6)
        r["qm"] = False
        if r["type"] == "DEMAND":
            pair = None
            pos = int(np.searchsorted(conf_lo, k, side="right")) - 1
            if pos >= 0:
                j = piv_lo[pos]
                if k - j <= QM_SWING_LOOKBACK:
                    pair = j
            if pair is None:
                continue
            j = pair
            swept = l[k] < l[j] - 0.02 * a
            reclaimed = c[k] > l[j]
            disp = (c[k] - o[k]) >= QM_MIN_BODY_ATR * a
            r["qm"] = bool(swept and reclaimed and disp)
        else:
            pos = int(np.searchsorted(conf_hi, k, side="right")) - 1
            if pos < 0:
                continue
            j = piv_hi[pos]
            if k - j > QM_SWING_LOOKBACK:
                continue
            swept = h[k] > h[j] + 0.02 * a
            reclaimed = c[k] < h[j]
            disp = (o[k] - c[k]) >= QM_MIN_BODY_ATR * a
            r["qm"] = bool(swept and reclaimed and disp)
        n_qm += int(r["qm"])
    return {"n_qm": n_qm, "share_pct": round(100.0 * n_qm / len(recs), 1) if recs else None}


def analyse_qm(recs: list[dict], tf: str, diag: dict) -> dict:
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        qm = [r for r in block if r["qm"]]
        other = [r for r in block if not r["qm"]]
        return {
            "qm": group_summary(qm), "non_qm": group_summary(other),
            "qm_vs_non": compare(qm, other, "QM_vs_NON_QM"),
        }

    out = {"tf": tf, "n_records": len(recs), **diag,
           "definition": {
               "qm_proxy": "zone origin sweeps the previous confirmed swing "
                           f"by >0.02xATR, closes back with body >= {QM_MIN_BODY_ATR}xATR",
               "honest_proxy": "simplified sweep-and-reclaim definition, not the full "
                               "3-swing Quasimodo structure",
           },
           "full": build(tr), "oos": build(oos)}
    return out


# ---------------------------------------------------------------------------
# item 25 - fakey / 3-bar reversal confirmation
# ---------------------------------------------------------------------------
def touch_confirmation(o, h, l, c, i: int, dem: bool, atr_i: float) -> str | None:
    a = max(float(atr_i), 1e-6)
    if i < 2:
        return None
    inside = (h[i - 1] <= h[i - 2] + 1e-12) and (l[i - 1] >= l[i - 2] - 1e-12)
    if dem:
        fakey = bool(inside and l[i] < l[i - 1] and c[i] > l[i - 1])
        three = bool(c[i] > o[i] and (c[i] - o[i]) >= 0.5 * a
                     and c[i] > h[i - 1] and l[i] < l[i - 1])
    else:
        fakey = bool(inside and h[i] > h[i - 1] and c[i] < h[i - 1])
        three = bool(c[i] < o[i] and (o[i] - c[i]) >= 0.5 * a
                     and c[i] < l[i - 1] and h[i] > h[i - 1])
    if fakey and three:
        return "FAKEY+3BAR"
    if fakey:
        return "FAKEY"
    if three:
        return "3BAR"
    return None


def remaining_2atr(df: pd.DataFrame, rec: dict, atr: np.ndarray) -> bool:
    """Does price run another 2xATR from the touch close before invalidation?

    This removes the mechanical advantage of a strong touch-bar close: the
    original bounce_2_atr is measured from the zone ref (the touch low/high), so
    a confirmed bar that already rallied would otherwise look better for free.
    """
    i = int(rec["touch_idx"])
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    dem = rec["type"] == "DEMAND"
    entry = float(c[i])
    a = max(float(atr[i]), 1e-6)
    zlo, zhi = float(rec["low"]), float(rec["high"])
    target = entry + 2.0 * a if dem else entry - 2.0 * a
    horizon = int(rec["horizon_bars"])
    for f in range(i + 1, min(len(df), i + 1 + horizon)):
        if (dem and c[f] < zlo - 0.2 * atr[f]) or ((not dem) and c[f] > zhi + 0.2 * atr[f]):
            return False
        if (dem and h[f] >= target) or ((not dem) and l[f] <= target):
            return True
    return False


def analyse_confirm(df: pd.DataFrame, recs: list[dict], atr: np.ndarray, tf: str) -> dict:
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    for r in recs:
        i = int(r["touch_idx"])
        dem = r["type"] == "DEMAND"
        r["confirm_type"] = touch_confirmation(o, h, l, c, i, dem, atr[i])
        r["confirm_delay"] = 0 if r["confirm_type"] else None
        if r["confirm_type"] is None:
            # look ahead up to 2 bars, but only while the zone is still valid
            for k in (1, 2):
                j = i + k
                if j >= len(df):
                    break
                invalid = (c[j] < r["low"] - 0.2 * atr[j]) if dem else \
                          (c[j] > r["high"] + 0.2 * atr[j])
                if invalid:
                    break
                ctype = touch_confirmation(o, h, l, c, j, dem, atr[j])
                if ctype:
                    r["confirm_type"] = ctype
                    r["confirm_delay"] = k
                    break
        if r["confirm_type"]:
            r["confirm_at_touch"] = r["confirm_delay"] == 0
            r["confirmed_any"] = True
        else:
            r["confirm_at_touch"] = False
            r["confirmed_any"] = False
        r["remaining_2atr"] = bool(remaining_2atr(df, r, atr))

    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def remaining_cmp(yes: list[dict], no: list[dict], label: str) -> dict:
        ry = rate_stats(r["remaining_2atr"] for r in yes)
        rn = rate_stats(r["remaining_2atr"] for r in no)
        out = {"label": label, "yes": ry, "no": rn}
        if ry.get("n") and rn.get("n") and min(ry["n"], rn["n"]) >= 10:
            out["diff"] = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])
        return out

    def build(block: list[dict]) -> dict:
        groups = {}
        for g, fn in (("CONFIRM_TOUCH", lambda r: r["confirm_delay"] == 0),
                      ("CONFIRM_1_2", lambda r: r["confirm_delay"] in (1, 2)),
                      ("NONE", lambda r: not r["confirmed_any"])):
            sub = [r for r in block if fn(r)]
            if sub:
                groups[g] = {**group_summary(sub),
                             "remaining_2atr": rate_stats(r["remaining_2atr"] for r in sub)}
        by_type = {k: group_summary(v) for k, v in
                   split_by([r for r in block if r["confirmed_any"]],
                            lambda r: r["confirm_type"]).items()}
        touch = [r for r in block if r["confirm_delay"] == 0]
        delayed = [r for r in block if r["confirm_delay"] in (1, 2)]
        none = [r for r in block if not r["confirmed_any"]]
        return {
            "groups": groups, "by_type": by_type,
            "touch_vs_none": compare(touch, none, "CONFIRM_TOUCH_vs_NONE"),
            "delayed_vs_none": compare(delayed, none, "CONFIRM_1_2_vs_NONE"),
            "touch_vs_delayed": compare(touch, delayed, "CONFIRM_TOUCH_vs_1_2"),
            "remaining": {
                "touch_vs_none": remaining_cmp(touch, none, "REMAINING_TOUCH_vs_NONE"),
                "delayed_vs_none": remaining_cmp(delayed, none, "REMAINING_1_2_vs_NONE"),
                "touch_vs_delayed": remaining_cmp(touch, delayed, "REMAINING_TOUCH_vs_1_2"),
            },
        }

    out = {"tf": tf, "n_records": len(recs),
           "n_confirm_touch": int(sum(1 for r in recs if r["confirm_delay"] == 0)),
           "n_confirm_1_2": int(sum(1 for r in recs if r["confirm_delay"] in (1, 2))),
           "n_none": int(sum(1 for r in recs if not r["confirmed_any"])),
           "definition": {
               "fakey": "previous bar is an inside bar and the touch bar false-breaks it "
                        "then closes back inside",
               "3bar": "touch bar makes a lower low (DEMAND) and closes above the prior "
                       "high with body >=0.5xATR",
               "delayed": "same confirmation on bar +1 or +2 while the zone is still valid",
           },
           "full": build(tr), "oos": build(oos)}
    out["walk_forward_confirm"] = wf_lift(recs, "confirmed_any")
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", type=str, default="")
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    payload: dict = {
        "batch": 6,
        "work_order": "DEEPSEEK_WORK_ORDER_PHASE2.md items 23-26",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "method": {
            "timezone": "broker EET/EEST -> UTC via hub.core.server_to_utc (EU DST)",
            "causality": "trendlines use confirmed pivots only (j+2 <= touch); QM uses "
                         "origin bar; confirmation at touch or +1/+2 bars",
            "oos": "60% IS / 40% OOS by touch time + 5-fold expanding window",
            "target": "bounce_2_atr = +2xATR(14); bounce_2r reported too",
            "app_modified": False,
        },
        "data": {},
    }

    tfs = [args.tf] if args.tf else ["M5", "M15"]
    sets = {}
    for tf in tfs:
        log(f"loading CSV {tf} ...")
        df, atr, recs = load_and_scan(tf, CSV_BARS[tf])
        sets[tf] = (df, atr, recs)
        payload["data"][tf] = {
            "n_bars": len(df), "n_records": len(recs),
            "start_utc": utc_iso(int(df["time"].iloc[0])),
            "end_utc": utc_iso(int(df["time"].iloc[-1])),
        }

    log("item 23/26: trendlines ...")
    payload["item23"] = {}
    payload["item26"] = {}
    for tf in tfs:
        df, atr, recs = sets[tf]
        diag = annotate_trendlines(df, recs, atr)
        for r in recs:
            r["tl_touch_flag"] = r["tl_group"] == "TL_TOUCH"
        payload["item23"][tf] = analyse_trendline(recs, tf, diag)
        payload["item26"][tf] = analyse_slope(recs, tf)
        log(f"  {tf}: valid lines {diag['n_valid']} "
            f"({payload['item23'][tf]['valid_pct']}% of zones)")

    log("item 24: Quasimodo proxy ...")
    payload["item24"] = {}
    for tf in tfs:
        df, atr, recs = sets[tf]
        diag = annotate_qm(df, recs, atr)
        payload["item24"][tf] = analyse_qm(recs, tf, diag)
        payload["item24"][tf]["walk_forward_qm"] = wf_lift(recs, "qm")
        log(f"  {tf}: QM {diag['n_qm']} ({diag['share_pct']}%)")

    log("item 25: fakey / 3-bar confirmation ...")
    payload["item25"] = {}
    for tf in tfs:
        df, atr, recs = sets[tf]
        payload["item25"][tf] = analyse_confirm(df, recs, atr, tf)
        log(f"  {tf}: touch {payload['item25'][tf]['n_confirm_touch']} "
            f"delayed {payload['item25'][tf]['n_confirm_1_2']} "
            f"none {payload['item25'][tf]['n_none']}")

    # add WF for trendline touch (within the valid-line subset)
    for tf in tfs:
        df, atr, recs = sets[tf]
        valid = [r for r in recs if r["tl_valid"]]
        payload["item23"][tf]["walk_forward_touch"] = wf_lift(valid, "tl_touch_flag")

    # ---- CSV evidence ----
    rows23 = []
    for tf, res in payload["item23"].items():
        for sample in ("full", "oos"):
            for g, x in res[sample]["groups"].items():
                rows23.append({"tf": tf, "sample": sample, "tl_group": g, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"],
                               "broke_pct": x["broke"]["pct"]})
    pd.DataFrame(rows23).to_csv(CSVOUT / "batch6_item23_trendline_groups.csv", index=False)

    rows24 = []
    for tf, res in payload["item24"].items():
        for sample in ("full", "oos"):
            for g in ("qm", "non_qm"):
                x = res[sample][g]
                if x.get("n"):
                    rows24.append({"tf": tf, "sample": sample, "group": g, "n": x["n"],
                                   "pct_2atr": x["bounce_2_atr"]["pct"],
                                   "ci_lo": x["bounce_2_atr"]["ci_lo"],
                                   "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows24).to_csv(CSVOUT / "batch6_item24_qm_groups.csv", index=False)

    rows25 = []
    for tf, res in payload["item25"].items():
        for sample in ("full", "oos"):
            for g, x in res[sample]["groups"].items():
                rows25.append({"tf": tf, "sample": sample, "group": g, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows25).to_csv(CSVOUT / "batch6_item25_confirm_groups.csv", index=False)

    rows26 = []
    for tf, res in payload["item26"].items():
        for sample in ("full", "oos"):
            for g, x in res[sample]["groups"].items():
                rows26.append({"tf": tf, "sample": sample, "slope_bucket": g, "n": x["n"],
                               "pct_2atr": x["bounce_2_atr"]["pct"],
                               "ci_lo": x["bounce_2_atr"]["ci_lo"],
                               "ci_hi": x["bounce_2_atr"]["ci_hi"]})
    pd.DataFrame(rows26).to_csv(CSVOUT / "batch6_item26_slope_groups.csv", index=False)

    out_path = RESULTS / "phase2_batch_6.json"
    out_path.write_text(json.dumps(sanitize(payload), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    log(f"wrote {out_path}")
    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
