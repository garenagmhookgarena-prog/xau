#!/usr/bin/env python
"""Phase 2 - Batch 4 runner (work-order items 14-17).

Item 14 Extreme vs Inducement Zone.  For every first-touch record, the nearest
        same-type zone sitting <=1.0xATR deeper that already existed at the
        touch (causal) is the "extreme" candidate; the touched zone is the
        "inducement" layer.  When the inducement is swept, the share where the
        extreme is subsequently touched and bounces >=2xATR is measured, plus
        the reach rate and the base rates.
Item 15 Zone Domino / Cascade Filter.  Each zone is tagged with the number of
        same-type zones within 1.0xATR that were touched in the prior 24h and
        failed (close-invalidated).  Bounce rates are compared for 0 / 1 / 2+
        prior failures to test the "third zone is weaker" hypothesis.
Item 16 Psychological Round Numbers.  Distance from the zone mid to the nearest
        multiple of $25 (xx00/xx25/xx50/xx75) is bucketed (<=$2, $2-5, $5-10,
        >$10) and tested against bounce_2_atr / broke on M5 and M15.
Item 17 Day-of-Week Bias.  M5 and M15 bounce rates split into Monday, Tue-Thu,
        Friday (weekend shown separately), full sample and OOS.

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

CSV_BARS = {"M5": 50000, "M15": 15000}
HORIZON = {"M5": 48, "M15": 32}
MAX_AGE = {"M5": 576, "M15": 192}

STACK_MAX_GAP_ATR = 1.0
STACK_LOOKBACK_HOURS = 48.0
CASCADE_LOOKBACK_HOURS = 24.0
ROUND_STEP = 25.0
ROUND_NEAR_USD = 2.0
ROUND_BUCKETS = ["<=$2", "$2-5", "$5-10", ">$10"]
DOW_GROUPS = ["MON", "TUE_THU", "FRI", "WEEKEND"]


# ---------------------------------------------------------------------------
# generic helpers (same conventions as Batch 1-3 runners)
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
            d = diff_test(ry["k"], ry["n"], rn["k"], rn["n"])
            row["p_value"] = d["p_value"]
        rows.append(row)
    lifts = [r["lift_pp"] for r in rows if r.get("lift_pp") is not None]
    return {"folds": rows, "n_valid_folds": len(lifts),
            "mean_lift_pp": round(float(np.mean(lifts)), 1) if lifts else None,
            "folds_positive": int(sum(1 for v in lifts if v > 0))}


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------
def load_and_scan(tf: str, bars: int) -> tuple[pd.DataFrame, np.ndarray, list[dict]]:
    df = core.load_csv(tf, bars)
    atr = core.compute_atr(df, 14)
    recs = core.scan_touches(df, atr, horizon=HORIZON[tf], max_age=MAX_AGE[tf])
    log(f"  {tf}: {len(df)} bars -> {len(recs)} first-touch records")
    return df, atr, recs


# ---------------------------------------------------------------------------
# item 14 - extreme vs inducement zone
# ---------------------------------------------------------------------------
def _type_pools(recs: list[dict]) -> dict:
    pools: dict[str, dict] = {}
    for t in ("DEMAND", "SUPPLY"):
        arr = [r for r in recs if r["type"] == t]
        arr = sorted(arr, key=lambda r: (r["low"] if t == "DEMAND" else r["high"]))
        pools[t] = {
            "arr": arr,
            "keys": np.asarray([(r["low"] if t == "DEMAND" else r["high"]) for r in arr],
                               dtype=np.float64),
        }
    return pools


def _candidate_slice(a: dict, pools: dict) -> list[dict]:
    """Same-type zones that can sit <=1xATR deeper than ``a``."""
    dem = a["type"] == "DEMAND"
    atr_a = max(float(a["atr"]), 1e-6)
    pool = pools[a["type"]]
    keys, arr = pool["keys"], pool["arr"]
    if dem:
        i0 = int(np.searchsorted(keys, a["low"] - STACK_MAX_GAP_ATR * atr_a, side="left"))
        i1 = int(np.searchsorted(keys, a["low"], side="right"))
    else:
        i0 = int(np.searchsorted(keys, a["high"], side="left"))
        i1 = int(np.searchsorted(keys, a["high"] + STACK_MAX_GAP_ATR * atr_a, side="right"))
    out = []
    for j in range(i0, i1):
        b = arr[j]
        if b is a or b["origin_time"] > a["touch_time"]:
            continue
        gap = (a["low"] - b["high"]) if dem else (b["low"] - a["high"])
        if 0 <= gap <= STACK_MAX_GAP_ATR * atr_a:
            out.append((gap, b))
    return out


def build_extreme_pairs(recs: list[dict]) -> tuple[list[dict], dict]:
    """Pair each zone with the nearest same-type zone <=1xATR deeper.

    The deeper zone must already exist when the shallower zone is touched
    (origin_time <= touch_time), which keeps the stack causal.  The nearest
    deeper zone is tracked even if it is never touched, so the reach rate can
    be reported separately from the conditional bounce rate.
    """
    pools = _type_pools(recs)
    pairs: list[dict] = []
    with_extreme = 0
    broke_with_extreme = 0
    touched_later = 0
    bounced = 0
    for a in recs:
        cands = _candidate_slice(a, pools)
        if not cands:
            continue
        with_extreme += 1
        gap, b = min(cands, key=lambda x: x[0])
        if a["broke"]:
            broke_with_extreme += 1
        dt = b["touch_time"] - a["touch_time"]
        reached = 0 < dt <= STACK_LOOKBACK_HOURS * 3600
        if reached and a["broke"]:
            touched_later += 1
            if b["bounce_2_atr"]:
                bounced += 1
        if reached:
            pairs.append({
                "inducement": a, "extreme": b,
                "gap_atr": round(float(gap) / max(float(a["atr"]), 1e-6), 3),
                "dt_hours": round(dt / 3600.0, 2),
            })
    stats = {
        "n_with_extreme": with_extreme,
        "n_broke_with_extreme": broke_with_extreme,
        "n_extreme_touched_later": touched_later,
        "n_extreme_bounced": bounced,
        "reach_pct_of_swept": round(100.0 * touched_later / broke_with_extreme, 1)
        if broke_with_extreme else None,
        "extreme_bounce_unconditional_pct": round(100.0 * bounced / broke_with_extreme, 1)
        if broke_with_extreme else None,
        "extreme_bounce_given_touched_pct": round(100.0 * bounced / touched_later, 1)
        if touched_later else None,
    }
    return pairs, stats


def analyse_extreme(recs: list[dict], tf: str) -> dict:
    pairs, stats = build_extreme_pairs(recs)
    all_zones = group_summary(recs)
    swept = [p for p in pairs if p["inducement"]["broke"]]

    def pair_block(pairs_sub: list[dict]) -> dict:
        if not pairs_sub:
            return {"n": 0}
        return {
            "n_pairs": len(pairs_sub),
            "extreme_bounce": rate_stats(p["extreme"]["bounce_2_atr"] for p in pairs_sub),
            "extreme_2r": rate_stats(p["extreme"]["bounce_2r"] for p in pairs_sub),
            "extreme_broke": rate_stats(p["extreme"]["broke"] for p in pairs_sub),
            "inducement_bounce": rate_stats(p["inducement"]["bounce_2_atr"] for p in pairs_sub),
            "gap_atr_mean": round(float(np.mean([p["gap_atr"] for p in pairs_sub])), 2),
            "dt_hours_median": round(float(np.median([p["dt_hours"] for p in pairs_sub])), 2),
        }

    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)
    oos_ids = {id(r) for r in oos}
    pairs_oos = [p for p in pairs if id(p["inducement"]) in oos_ids]
    pairs_is = [p for p in pairs if id(p["inducement"]) not in oos_ids]

    out = {
        "tf": tf,
        "definition": {
            "inducement": "zone that is touched first (shallow layer)",
            "extreme": "nearest same-type zone <=1.0xATR deeper that already existed at touch",
            "swept": "the inducement zone's close-invalidation fired",
            "extreme_event": "extreme zone subsequently first-touched within 48h",
        },
        "n_records": len(recs),
        "n_pairs": len(pairs),
        "n_swept_pairs": len(swept),
        "reach": stats,
        "base_all_zones": all_zones,
        "pairs_full": pair_block(pairs),
        "pairs_oos": pair_block(pairs_oos),
        "pairs_is": pair_block(pairs_is),
        "swept_full": pair_block(swept),
        "swept_oos": pair_block([p for p in swept if id(p["inducement"]) in oos_ids]),
        "not_swept_full": pair_block([p for p in pairs if not p["inducement"]["broke"]]),
        "swept_vs_base": diff_test_min(
            sum(1 for p in swept if p["extreme"]["bounce_2_atr"]), len(swept),
            all_zones["bounce_2_atr"]["k"], all_zones["bounce_2_atr"]["n"]),
        "swept_vs_base_oos": diff_test_min(
            sum(1 for p in swept if p["extreme"]["bounce_2_atr"]
                and id(p["inducement"]) in oos_ids),
            sum(1 for p in swept if id(p["inducement"]) in oos_ids),
            rate_stats(r["bounce_2_atr"] for r in oos)["k"], len(oos)),
        "gap_buckets": {},
    }
    not_swept = [p for p in pairs if not p["inducement"]["broke"]]
    out["swept_vs_not_swept"] = diff_test_min(
        sum(1 for p in swept if p["extreme"]["bounce_2_atr"]), len(swept),
        sum(1 for p in not_swept if p["extreme"]["bounce_2_atr"]), len(not_swept))
    for lo, hi, name in ((0.0, 0.25, "<=0.25 ATR"), (0.25, 0.5, "0.25-0.5 ATR"),
                         (0.5, 1.01, "0.5-1.0 ATR")):
        out["gap_buckets"][name] = pair_block(
            [p for p in swept if lo <= p["gap_atr"] < hi])
    return out


# ---------------------------------------------------------------------------
# item 15 - zone domino / cascade
# ---------------------------------------------------------------------------
def analyse_cascade(recs: list[dict], tf: str) -> dict:
    by_type: dict[str, list[dict]] = {}
    for r in recs:
        by_type.setdefault(r["type"], []).append(r)
    # per type: chronological order for fast prior-window slicing
    for t in by_type:
        by_type[t] = sorted(by_type[t], key=lambda r: r["touch_time"])
    times = {t: np.asarray([r["touch_time"] for r in arr], dtype=np.int64)
             for t, arr in by_type.items()}

    import bisect
    for r in recs:
        dem = r["type"] == "DEMAND"
        atr_r = max(float(r["atr"]), 1e-6)
        arr, tt = by_type[r["type"]], times[r["type"]]
        lo = bisect.bisect_left(tt, int(r["touch_time"] - CASCADE_LOOKBACK_HOURS * 3600))
        hi = bisect.bisect_left(tt, int(r["touch_time"]))
        cnt = 0
        for w in arr[lo:hi]:
            if not w["broke"]:
                continue
            gap_below = (r["low"] - w["high"]) if dem else (w["low"] - r["high"])
            gap_above = (w["low"] - r["high"]) if dem else (r["low"] - w["high"])
            if (0 <= gap_below <= STACK_MAX_GAP_ATR * atr_r
                    or 0 <= gap_above <= STACK_MAX_GAP_ATR * atr_r):
                cnt += 1
        r["prior_broken_near"] = cnt
        r["cascade_2plus"] = bool(cnt >= 2)

    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        groups = {}
        for k in (0, 1, 2):
            sub = [r for r in block if (r["prior_broken_near"] >= 2 if k == 2
                                        else r["prior_broken_near"] == k)]
            if sub:
                groups["2+" if k == 2 else str(k)] = group_summary(sub)
        return {
            "groups": groups,
            "two_plus_vs_zero": compare([r for r in block if r["prior_broken_near"] >= 2],
                                        [r for r in block if r["prior_broken_near"] == 0],
                                        "CASCADE_2PLUS_vs_0"),
            "two_plus_vs_one": compare([r for r in block if r["prior_broken_near"] >= 2],
                                       [r for r in block if r["prior_broken_near"] == 1],
                                       "CASCADE_2PLUS_vs_1"),
            "one_vs_zero": compare([r for r in block if r["prior_broken_near"] == 1],
                                   [r for r in block if r["prior_broken_near"] == 0],
                                   "CASCADE_1_vs_0"),
        }

    out = {
        "tf": tf,
        "definition": {
            "prior_broken_near": f"same-type zones within 1.0xATR touched in the prior "
                                 f"{CASCADE_LOOKBACK_HOURS:.0f}h that were close-invalidated",
            "hypothesis": "2+ nearby failures -> weaker next zone (domino)",
        },
        "n_records": len(recs),
        "share_pct": {k: round(100.0 * len([r for r in recs
                                            if r["prior_broken_near"] >= 2]) / len(recs), 1)
                      if k == "2+" else
                      round(100.0 * len([r for r in recs
                                         if r["prior_broken_near"] == int(k)]) / len(recs), 1)
                      for k in ("0", "1", "2+")},
        "full": build(tr), "oos": build(oos),
    }
    out["walk_forward_cascade"] = wf_lift(recs, "cascade_2plus")

    def strat(key_fn):
        res = {}
        for name, sub in split_by(recs, key_fn).items():
            if len(sub) < 100:
                continue
            res[name] = compare([r for r in sub if r["prior_broken_near"] >= 2],
                                [r for r in sub if r["prior_broken_near"] == 0],
                                f"CASCADE_2PLUS_vs_0_{name}")
        return res

    out["stratified_trend"] = strat(lambda r: f"trend_{r['trend']}")
    out["stratified_session"] = strat(lambda r: r["session_ny"])
    return out


# ---------------------------------------------------------------------------
# item 16 - psychological round numbers
# ---------------------------------------------------------------------------
def round_distance(price: float) -> float:
    level = round(price / ROUND_STEP) * ROUND_STEP
    return abs(price - level)


def round_bucket(d: float) -> str:
    if d <= 2.0:
        return ROUND_BUCKETS[0]
    if d <= 5.0:
        return ROUND_BUCKETS[1]
    if d <= 10.0:
        return ROUND_BUCKETS[2]
    return ROUND_BUCKETS[3]


def analyse_round(recs: list[dict], tf: str) -> dict:
    for r in recs:
        mid = 0.5 * (r["low"] + r["high"])
        d = round_distance(mid)
        edge = min(round_distance(r["low"]), round_distance(r["high"]))
        r["round_dist"] = round(float(d), 3)
        r["round_dist_edge"] = round(float(edge), 3)
        r["round_bucket"] = round_bucket(d)
        r["round_near"] = bool(d <= ROUND_NEAR_USD)
        r["round_major_near"] = bool(abs(mid - round(mid / 50.0) * 50.0) <= ROUND_NEAR_USD)
        r["round_minor_near"] = bool(
            not r["round_major_near"]
            and d <= ROUND_NEAR_USD
            and int(round(mid / 25.0) * 25) % 50 == 25)

    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        buckets = {}
        for b in ROUND_BUCKETS:
            sub = [r for r in block if r["round_bucket"] == b]
            if sub:
                buckets[b] = group_summary(sub)
        return {
            "buckets": buckets,
            "near_vs_far": compare([r for r in block if r["round_near"]],
                                   [r for r in block if not r["round_near"]],
                                   "ROUND_NEAR_vs_FAR"),
            "edge_near_vs_far": compare([r for r in block if r["round_dist_edge"] <= ROUND_NEAR_USD],
                                        [r for r in block if r["round_dist_edge"] > ROUND_NEAR_USD],
                                        "ROUND_EDGE_NEAR_vs_FAR"),
            "within5_vs_over10": compare([r for r in block if r["round_dist"] <= 5.0],
                                         [r for r in block if r["round_dist"] > 10.0],
                                         "ROUND_LE5_vs_GT10"),
            "major_near_vs_far": compare([r for r in block if r["round_major_near"]],
                                         [r for r in block if not r["round_major_near"]],
                                         "ROUND_00_50_NEAR_vs_FAR"),
            "minor_near_vs_far": compare([r for r in block if r["round_minor_near"]],
                                         [r for r in block if not r["round_minor_near"]],
                                         "ROUND_25_75_NEAR_vs_FAR"),
        }

    out = {
        "tf": tf, "n_records": len(recs), "n_near": int(sum(1 for r in recs if r["round_near"])),
        "n_major_near": int(sum(1 for r in recs if r["round_major_near"])),
        "n_minor_near": int(sum(1 for r in recs if r["round_minor_near"])),
        "definition": {
            "level_step_usd": ROUND_STEP,
            "levels": "multiples of $25 -> xx00 / xx25 / xx50 / xx75",
            "distance": "zone mid to nearest level, USD",
            "near": f"distance <= ${ROUND_NEAR_USD:.0f}",
        },
        "full": build(tr), "oos": build(oos),
        "spearman_dist_vs_2atr_full": round(float(core.spearman(
            [r["round_dist"] for r in tr],
            [1.0 if r["bounce_2_atr"] else 0.0 for r in tr])), 4),
        "spearman_dist_vs_2atr_oos": round(float(core.spearman(
            [r["round_dist"] for r in oos],
            [1.0 if r["bounce_2_atr"] else 0.0 for r in oos])), 4),
    }
    out["walk_forward_near"] = wf_lift(recs, "round_near")
    return out


# ---------------------------------------------------------------------------
# item 17 - day-of-week bias
# ---------------------------------------------------------------------------
def dow_group(ts: int) -> str:
    wd = pd.Timestamp(int(ts), unit="s", tz="UTC").weekday()
    if wd == 0:
        return "MON"
    if wd in (1, 2, 3):
        return "TUE_THU"
    if wd == 4:
        return "FRI"
    return "WEEKEND"


def analyse_dow(recs: list[dict], tf: str) -> dict:
    for r in recs:
        r["dow_group"] = dow_group(r["touch_time"])
        r["dow_num"] = int(pd.Timestamp(int(r["touch_time"]), unit="s", tz="UTC").weekday())
        r["is_mon"] = r["dow_group"] == "MON"
        r["is_fri"] = r["dow_group"] == "FRI"
    tr = sorted(recs, key=lambda r: r["touch_time"])
    _is, oos = time_split(tr, 0.4)

    def build(block: list[dict]) -> dict:
        groups = {}
        for g in DOW_GROUPS:
            sub = [r for r in block if r["dow_group"] == g]
            if sub:
                groups[g] = group_summary(sub)
        return {
            "groups": groups,
            "mon_vs_tue_thu": compare([r for r in block if r["dow_group"] == "MON"],
                                      [r for r in block if r["dow_group"] == "TUE_THU"],
                                      "MON_vs_TUE_THU"),
            "fri_vs_tue_thu": compare([r for r in block if r["dow_group"] == "FRI"],
                                      [r for r in block if r["dow_group"] == "TUE_THU"],
                                      "FRI_vs_TUE_THU"),
            "mon_vs_fri": compare([r for r in block if r["dow_group"] == "MON"],
                                  [r for r in block if r["dow_group"] == "FRI"],
                                  "MON_vs_FRI"),
        }

    out = {
        "tf": tf, "n_records": len(recs),
        "definition": "weekday of the touch timestamp in UTC; Sat/Sun grouped as WEEKEND",
        "full": build(tr), "oos": build(oos),
        "share_pct": {k: round(100.0 * len(v) / len(recs), 1)
                      for k, v in split_by(recs, lambda r: r["dow_group"]).items()},
        "walk_forward_mon_vs_rest": wf_lift(recs, "is_mon"),
        "walk_forward_fri_vs_rest": wf_lift(recs, "is_fri"),
    }
    return out


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", type=str, default="", help="limit to one timeframe (M5/M15)")
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    CSVOUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    payload: dict = {
        "batch": 4,
        "work_order": "DEEPSEEK_WORK_ORDER_PHASE2.md items 14-17",
        "generated_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "method": {
            "timezone": "broker EET/EEST -> UTC via hub.core.server_to_utc (EU DST)",
            "causality": "zones use bars <= k; labels use bars > touch; deeper zone must exist at touch",
            "oos": "chronological 60% IS / 40% OOS by touch time + 5-fold expanding window",
            "target": "bounce_2_atr = +2xATR(14) before close-invalidation; bounce_2r reported too",
            "stats": "Wilson 95% CI, two-proportion z-test, Spearman, Wald-Wolfowitz",
            "app_modified": False,
        },
        "data": {},
    }

    tfs = [args.tf] if args.tf else ["M5", "M15"]
    sets = {}
    for tf in tfs:
        log(f"loading CSV {tf} ...")
        df, atr, recs = load_and_scan(tf, CSV_BARS[tf])
        sets[tf] = recs
        payload["data"][tf] = {
            "n_bars": len(df), "n_records": len(recs),
            "start_utc": utc_iso(int(df["time"].iloc[0])),
            "end_utc": utc_iso(int(df["time"].iloc[-1])),
        }

    log("item 14: extreme vs inducement zone ...")
    payload["item14"] = {}
    for tf in tfs:
        payload["item14"][tf] = analyse_extreme(sets[tf], tf)
        e = payload["item14"][tf]
        log(f"  {tf}: pairs={e['n_pairs']} swept={e['n_swept_pairs']} "
            f"extreme bounce={e['swept_full'].get('extreme_bounce', {}).get('pct')}%")

    log("item 15: zone domino / cascade ...")
    payload["item15"] = {}
    for tf in tfs:
        payload["item15"][tf] = analyse_cascade(sets[tf], tf)
        c = payload["item15"][tf]["full"]["groups"]
        log(f"  {tf}: " + ", ".join(f"{k} n={v['n']} 2ATR={v['bounce_2_atr']['pct']}%"
                                    for k, v in c.items()))

    log("item 16: psychological round numbers ...")
    payload["item16"] = {}
    for tf in tfs:
        payload["item16"][tf] = analyse_round(sets[tf], tf)
        r = payload["item16"][tf]
        log(f"  {tf}: near={r['n_near']} "
            f"near 2ATR={r['full']['near_vs_far']['yes']['bounce_2_atr']['pct']}% "
            f"far={r['full']['near_vs_far']['no']['bounce_2_atr']['pct']}%")

    log("item 17: day-of-week bias ...")
    payload["item17"] = {}
    for tf in tfs:
        payload["item17"][tf] = analyse_dow(sets[tf], tf)
        d = payload["item17"][tf]["full"]["groups"]
        log(f"  {tf}: " + ", ".join(f"{k} n={v['n']} 2ATR={v['bounce_2_atr']['pct']}%"
                                    for k, v in d.items()))

    # ---- evidence tables ----
    rows14 = []
    for tf, res in payload["item14"].items():
        for sample in ("pairs_full", "pairs_oos", "swept_full", "swept_oos"):
            g = res[sample]
            if not g.get("n_pairs"):
                continue
            rows14.append({
                "tf": tf, "sample": sample, "n_pairs": g["n_pairs"],
                "extreme_bounce_pct": g["extreme_bounce"]["pct"],
                "extreme_ci_lo": g["extreme_bounce"]["ci_lo"],
                "extreme_ci_hi": g["extreme_bounce"]["ci_hi"],
                "extreme_broke_pct": g["extreme_broke"]["pct"],
                "inducement_bounce_pct": g["inducement_bounce"]["pct"],
                "gap_atr_mean": g["gap_atr_mean"],
            })
    if rows14:
        pd.DataFrame(rows14).to_csv(CSVOUT / "batch4_item14_extreme_pairs.csv", index=False)

    rows15 = []
    for tf, res in payload["item15"].items():
        for sample in ("full", "oos"):
            for grp, g in res[sample]["groups"].items():
                rows15.append({"tf": tf, "sample": sample, "prior_broken_near": grp,
                               "n": g["n"], "pct_2atr": g["bounce_2_atr"]["pct"],
                               "ci_lo": g["bounce_2_atr"]["ci_lo"],
                               "ci_hi": g["bounce_2_atr"]["ci_hi"],
                               "broke_pct": g["broke"]["pct"]})
    if rows15:
        pd.DataFrame(rows15).to_csv(CSVOUT / "batch4_item15_cascade_groups.csv", index=False)

    rows16 = []
    for tf, res in payload["item16"].items():
        for sample in ("full", "oos"):
            for b, g in res[sample]["buckets"].items():
                rows16.append({"tf": tf, "sample": sample, "round_bucket": b,
                               "n": g["n"], "pct_2atr": g["bounce_2_atr"]["pct"],
                               "ci_lo": g["bounce_2_atr"]["ci_lo"],
                               "ci_hi": g["bounce_2_atr"]["ci_hi"],
                               "broke_pct": g["broke"]["pct"]})
    if rows16:
        pd.DataFrame(rows16).to_csv(CSVOUT / "batch4_item16_round_buckets.csv", index=False)

    rows17 = []
    for tf, res in payload["item17"].items():
        for sample in ("full", "oos"):
            for grp, g in res[sample]["groups"].items():
                rows17.append({"tf": tf, "sample": sample, "dow_group": grp,
                               "n": g["n"], "pct_2atr": g["bounce_2_atr"]["pct"],
                               "ci_lo": g["bounce_2_atr"]["ci_lo"],
                               "ci_hi": g["bounce_2_atr"]["ci_hi"],
                               "pct_2r": g["bounce_2r"]["pct"],
                               "broke_pct": g["broke"]["pct"]})
    if rows17:
        pd.DataFrame(rows17).to_csv(CSVOUT / "batch4_item17_dow_groups.csv", index=False)

    out_path = RESULTS / "phase2_batch_4.json"
    out_path.write_text(json.dumps(sanitize(payload), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    log(f"wrote {out_path}")
    log(f"finished in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
