"""Experiments 1-6 (Experiment 7 lives in ``hub/models.py``).

Every table is reported on the chronological Out-of-Sample tail (last 40% of
touches) as the headline, with the full sample and the in-sample part kept for
transparency.  Bounce = favourable excursion of >= 1R / >= 2R reached *before*
the zone is invalidated by a close beyond it.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

import numpy as np

from .core import diff_test, group_rates, mean_stats, rate_stats, time_split


def _rows(records: list[dict[str, Any]], key_fn: Callable[[dict], str], order: list[str] | None = None) -> list[dict]:
    rows = group_rates(records, key_fn)
    if order:
        rank = {k: i for i, k in enumerate(order)}
        rows.sort(key=lambda r: rank.get(r["group"], 99))
    return rows


def _split_tables(records: list[dict[str, Any]], key_fn: Callable, order: list[str] | None = None) -> dict[str, Any]:
    is_rec, oos = time_split(records, 0.4)
    return {
        "full": _rows(records, key_fn, order),
        "is": _rows(is_rec, key_fn, order),
        "oos": _rows(oos, key_fn, order),
    }


def _lift(rows: list[dict], base_name: str, target_name: str, metric: str = "bounce_2r") -> dict[str, Any]:
    by = {r["group"]: r for r in rows}
    b, t = by.get(base_name), by.get(target_name)
    if not b or not t or b[metric]["n"] == 0 or t[metric]["n"] == 0:
        return {"diff_pp": None, "p_value": None}
    d = diff_test(t[metric]["k"], t[metric]["n"], b[metric]["k"], b[metric]["n"])
    d["base_pct"] = b[metric]["pct"]
    d["target_pct"] = t[metric]["pct"]
    d["rel_lift_pct"] = round(100.0 * (t[metric]["pct"] - b[metric]["pct"]) / b[metric]["pct"], 1) if b[metric]["pct"] else None
    return d


# ---------------------------------------------------------------------------
# Experiment 1: multi-confluence (ICT OB / OTE / IFVG / Wyckoff)
# ---------------------------------------------------------------------------
CONF_ORDER = ["0", "1", "2", "3", "4"]


def exp1_confluence(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "Multi-Confluence (ICT OB / OTE 62-79% / IFVG / Wyckoff)"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue
        tables = _split_tables(recs, lambda r: str(r["confluence"]), CONF_ORDER)
        by_oos = {r["group"]: r for r in tables["oos"]}
        merged = {
            "0": by_oos.get("0"),
            "1": by_oos.get("1"),
            "2": by_oos.get("2"),
            "3+": _merge_rows([by_oos.get(k) for k in ("3", "4")]),
        }
        lifts = {
            "1_vs_0": _lift(tables["oos"], "0", "1"),
            "2_vs_0": _lift(tables["oos"], "0", "2"),
            "3plus_vs_0": _lift(tables["oos"], "0", "3"),
        }
        # marginal value of each individual condition on OOS
        marginal = {}
        for flag in ("ict_ob", "ict_ote", "ict_ifvg", "ict_wyckoff"):
            with_f = [r for r in time_split(recs, 0.4)[1] if r[flag]]
            without = [r for r in time_split(recs, 0.4)[1] if not r[flag]]
            marginal[flag] = {
                "with": _metrics(with_f),
                "without": _metrics(without),
                "lift_2r_pp": _diff(with_f, without, "bounce_2r"),
            }
        out[tf] = {"n": len(recs), "confluence_oos": merged, "lifts_oos": lifts,
                   "marginal_oos": marginal, "full_table": tables["full"], "is_table": tables["is"]}
    return out


# ---------------------------------------------------------------------------
# Experiment 2 (arm A): delta patterns x session on CSV data
# ---------------------------------------------------------------------------
def exp2_delta_session(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "Delta SURGE/FLIP2 x Session (OHLC close-location proxy)"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue

        def delta_group(r: dict) -> str:
            if r["delta_surge"]:
                return "SURGE"
            if r["delta_flip2"]:
                return "FLIP2"
            if r["delta_absorption"]:
                return "ABSORB"
            return "NONE"

        def combo(r: dict) -> str:
            d = "DELTA+" if (r["delta_surge"] or r["delta_flip2"]) else "DELTA-"
            s = r["session_ny"]
            return f"{s}|{d}"

        delta_tab = _split_tables(recs, delta_group, ["SURGE", "FLIP2", "ABSORB", "NONE"])
        sess_tab = _split_tables(recs, lambda r: r["session_ny"], ["ASIA", "LONDON", "NY", "OFF"])
        combo_tab = _split_tables(recs, combo)
        oos = time_split(recs, 0.4)[1]

        # "zone that lines up with delta in its session" vs everything else
        hit = [r for r in oos if (r["delta_surge"] or r["delta_flip2"]) and r["session_ny"] in ("LONDON", "NY")]
        rest = [r for r in oos if r not in hit]
        out[tf] = {
            "n": len(recs),
            "delta_oos": delta_tab["oos"],
            "session_oos": sess_tab["oos"],
            "combo_oos": combo_tab["oos"],
            "delta_plus_killzone_vs_rest": {
                "with": _metrics(hit), "without": _metrics(rest),
                "lift_2r_pp": _diff(hit, rest, "bounce_2r"),
            },
            "delta_lift_vs_none": _lift(delta_tab["oos"], "NONE", "SURGE"),
            "flip2_lift_vs_none": _lift(delta_tab["oos"], "NONE", "FLIP2"),
            "full_delta_table": delta_tab["full"],
        }
    return out


# ---------------------------------------------------------------------------
# Experiment 3: mitigation % buckets
# ---------------------------------------------------------------------------
MIT_ORDER = ["0-25%", "25-50%", "50-75%", ">75%"]


def _mit_bucket(r: dict) -> str:
    if r.get("close_beyond"):
        return "CLOSE_BEYOND"
    m = float(r.get("mitigation_pct", 0.0))
    if m <= 25:
        return "0-25%"
    if m <= 50:
        return "25-50%"
    if m <= 75:
        return "50-75%"
    return ">75%"


def exp3_mitigation(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    """Penetration buckets.  Zones already closed beyond at the touch bar are
    excluded from the bounce comparison (they are invalidated by construction)
    and reported separately as ``already_beyond``."""
    out: dict[str, Any] = {"title": "Zone penetration / mitigation %"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue
        oos_all = time_split(recs, 0.4)[1]
        already = [r for r in oos_all if r.get("close_beyond")]
        oos_valid = [r for r in oos_all if not r.get("close_beyond")]
        tables = _split_tables([r for r in recs if not r.get("close_beyond")], _mit_bucket, MIT_ORDER)
        oos = tables["oos"]
        # find the cut-off where OOS 2R collapses: first bucket whose CI upper bound
        # falls below the 0-25% CI lower bound
        rec = {}
        by = {r["group"]: r for r in oos}
        base = by.get("0-25%")
        if base and base["bounce_2r"]["pct"] is not None:
            for name in MIT_ORDER[1:]:
                row = by.get(name)
                if row and row["bounce_2r"]["pct"] is not None:
                    pv = diff_test(base["bounce_2r"]["k"], base["bounce_2r"]["n"],
                                   row["bounce_2r"]["k"], row["bounce_2r"]["n"]).get("p_value")
                    worse = bool(pv is not None and pv < 0.05 and row["bounce_2r"]["pct"] < base["bounce_2r"]["pct"])
                    rec[name] = {
                        "2r": row["bounce_2r"]["pct"], "ci_hi": row["bounce_2r"]["ci_hi"],
                        "significantly_worse_than_0_25": worse,
                        "p_value_vs_0_25": pv,
                    }
        out[tf] = {
            "n": len(recs),
            "oos": oos, "is": tables["is"], "full": tables["full"],
            "vs_0_25": rec,
            "already_beyond": {
                "n": len(already),
                "pct_of_oos": round(100.0 * len(already) / len(oos_all), 1) if oos_all else None,
                "broke": rate_stats(r["broke"] for r in already),
                "note": "ปิดเลยขอบโซนตั้งแต่แท่งสัมผัส → นิยามว่าหลุดทันที จึงไม่นำมาเทียบอัตราเด้ง",
            },
            "oos_valid_n": len(oos_valid),
        }
    return out


# ---------------------------------------------------------------------------
# Experiment 4: zone age / time decay
# ---------------------------------------------------------------------------
AGE_ORDER = ["1-4h", "4-12h", "12-24h", ">24h"]


def _age_bucket(r: dict) -> str:
    h = float(r.get("age_hours", 0.0))
    if h < 1.0:
        return "<1h"
    if h <= 4.0:
        return "1-4h"
    if h <= 12.0:
        return "4-12h"
    if h <= 24.0:
        return "12-24h"
    return ">24h"


def exp4_age(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "Zone age / time decay"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue
        tables = _split_tables(recs, _age_bucket, ["<1h"] + AGE_ORDER)
        oos = tables["oos"]
        # fine decay scan for the recommended Max Age (cap = the scan's 48h lifetime)
        fine = []
        for lo, hi in [(0, 1), (1, 2), (2, 4), (4, 8), (8, 12), (12, 24), (24, 36), (36, 48), (48, 10**6)]:
            sub = [r for r in time_split(recs, 0.4)[1] if lo <= float(r["age_hours"]) < hi]
            if not sub:
                continue
            fine.append({"age_h": f"{lo}-{hi}h" if hi < 10**6 else f"{lo}h+", **_metrics(sub)})
        base = _metrics(time_split(recs, 0.4)[1])["bounce_2r"]["pct"]
        young = fine[0]["bounce_2r"]["pct"] if fine else None
        decay_start = None
        detail = []
        for idx, row in enumerate(fine):
            pct = row["bounce_2r"]["pct"]
            above = pct is not None and base is not None and pct >= base
            detail.append({"age_h": row["age_h"], "n": row["n"], "bounce_2r": pct, "above_base": bool(above)})
        # decay = first boundary after which at least two consecutive buckets (n>=30)
        # sit clearly (>5 pp) below the youngest bucket's 2R rate
        if young is not None:
            for idx in range(1, len(fine) - 1):
                a, b = fine[idx], fine[idx + 1]
                if (a["n"] >= 30 and b["n"] >= 30
                        and a["bounce_2r"]["pct"] is not None and b["bounce_2r"]["pct"] is not None
                        and a["bounce_2r"]["pct"] < young - 5.0
                        and b["bounce_2r"]["pct"] < young - 5.0):
                    decay_start = float(a["age_h"].split("-")[0])
                    break
        recommended = decay_start
        out[tf] = {"n": len(recs), "oos": oos, "is": tables["is"], "fine_oos": fine,
                   "oos_base_2r": base, "recommended_max_age_hours": recommended,
                   "decay_start_hours": decay_start, "decay_detail": detail}
    return out


# ---------------------------------------------------------------------------
# Experiment 5: approach speed
# ---------------------------------------------------------------------------
APPROACH_ORDER = ["SPIKE_2ATR", "CREEP_SLOW", "NORMAL"]


def _approach_bucket(r: dict) -> str:
    if r.get("approach_fast"):
        return "SPIKE_2ATR"
    if r.get("approach_slow"):
        return "CREEP_SLOW"
    return "NORMAL"


def exp5_approach(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "Approach speed (spike >= 2x ATR vs slow creep)"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue
        tables = _split_tables(recs, _approach_bucket, APPROACH_ORDER)
        oos = time_split(recs, 0.4)[1]
        rows = []
        for name in APPROACH_ORDER:
            sub = [r for r in oos if _approach_bucket(r) == name]
            if not sub:
                continue
            rows.append({
                "group": name, "n": len(sub),
                "bounce_1r": rate_stats(r["bounce_1r"] for r in sub),
                "bounce_2r": rate_stats(r["bounce_2r"] for r in sub),
                "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in sub),
                "broke": rate_stats(r["broke"] for r in sub),
                "mean_mitigation": mean_stats(r["mitigation_pct"] for r in sub),
                "mean_mfe_r": mean_stats(r["mfe_r"] for r in sub),
            })
        spike = [r for r in oos if _approach_bucket(r) == "SPIKE_2ATR"]
        creep = [r for r in oos if _approach_bucket(r) == "CREEP_SLOW"]
        out[tf] = {
            "n": len(recs), "oos": rows, "is": tables["is"], "full": tables["full"],
            "spike_vs_creep": {
                "bounce_1r": _diff(spike, creep, "bounce_1r"),
                "bounce_2r": _diff(spike, creep, "bounce_2r"),
                "broke": _diff(spike, creep, "broke"),
            },
        }
    return out


# ---------------------------------------------------------------------------
# Experiment 6: NY 08:30 / 09:30 windows
# ---------------------------------------------------------------------------
def _window(r: dict) -> str:
    m = int(r.get("ny_minute", -1))
    if 480 <= m < 540:   # 08:00-09:00 NY  (08:30 +/- 30m)
        return "0830_-30_+30"
    if 540 <= m < 600:   # 09:00-10:00 NY  (09:30 +/- 30m)
        return "0930_-30_+30"
    return "OTHER"


def exp6_ny_windows(records_by_tf: dict[str, list[dict]], tf_list: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"title": "NY 08:30 / 09:30 +/-30m sweep & failure rate"}
    for tf in tf_list:
        recs = records_by_tf.get(tf) or []
        if not recs:
            continue
        tables = _split_tables(recs, _window, ["0830_-30_+30", "0930_-30_+30", "OTHER"])
        oos = time_split(recs, 0.4)[1]
        rows = []
        for name in ("0830_-30_+30", "0930_-30_+30", "OTHER"):
            sub = [r for r in oos if _window(r) == name]
            if not sub:
                continue
            rows.append({
                "group": name, "n": len(sub),
                "bounce_1r": rate_stats(r["bounce_1r"] for r in sub),
                "bounce_2r": rate_stats(r["bounce_2r"] for r in sub),
                "broke": rate_stats(r["broke"] for r in sub),
                "swept": rate_stats(r["sweep"] for r in sub),
                "sweep_then_fail": rate_stats(r["sweep"] and r["broke"] for r in sub),
                "mean_mitigation": mean_stats(r["mitigation_pct"] for r in sub),
                "mean_bar_range_atr": mean_stats(r["bar_range_atr"] for r in sub),
            })
        w1 = [r for r in oos if _window(r) == "0830_-30_+30"]
        w2 = [r for r in oos if _window(r) == "0930_-30_+30"]
        other = [r for r in oos if _window(r) == "OTHER"]
        both = w1 + w2
        out[tf] = {
            "n": len(recs), "oos": rows, "is": tables["is"], "full": tables["full"],
            "vs_other": {
                "0830": {"broke": _diff(w1, other, "broke"), "bounce_2r": _diff(w1, other, "bounce_2r")},
                "0930": {"broke": _diff(w2, other, "broke"), "bounce_2r": _diff(w2, other, "bounce_2r")},
                "both": {"broke": _diff(both, other, "broke"), "bounce_2r": _diff(both, other, "bounce_2r")},
            },
        }
    return out


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _metrics(records: list[dict]) -> dict[str, Any]:
    return {
        "n": len(records),
        "bounce_1r": rate_stats(r["bounce_1r"] for r in records),
        "bounce_2r": rate_stats(r["bounce_2r"] for r in records),
        "bounce_2_atr": rate_stats(r["bounce_2_atr"] for r in records),
        "broke": rate_stats(r["broke"] for r in records),
        "swept": rate_stats(r["sweep"] for r in records),
        "mfe_r": mean_stats(r["mfe_r"] for r in records),
    }


def _diff(a: list[dict], b: list[dict], metric: str) -> dict[str, Any]:
    ma, mb = _metrics(a)[metric], _metrics(b)[metric]
    if not ma["n"] or not mb["n"] or ma["pct"] is None or mb["pct"] is None:
        return {"diff_pp": None, "p_value": None}
    d = diff_test(ma["k"], ma["n"], mb["k"], mb["n"])
    d["a_pct"] = ma["pct"]
    d["b_pct"] = mb["pct"]
    d["rel_lift_pct"] = round(100.0 * (ma["pct"] - mb["pct"]) / mb["pct"], 1) if mb["pct"] else None
    return d


def _merge_rows(rows: list[dict | None]) -> dict | None:
    rows = [r for r in rows if r]
    if not rows:
        return None
    n = sum(r["n"] for r in rows)
    k2 = sum(r["bounce_2r"]["k"] for r in rows)
    k1 = sum(r["bounce_1r"]["k"] for r in rows)
    kb = sum(r["broke"]["k"] for r in rows)
    k2a = sum(int(r.get("bounce_2_atr", {}).get("k", 0)) for r in rows)
    from .core import wilson
    lo2, hi2 = wilson(k2, n)
    lo1, hi1 = wilson(k1, n)
    lob, hib = wilson(kb, n)
    lo2a, hi2a = wilson(k2a, n)
    means = [r["mfe_r"]["mean"] for r in rows if r["mfe_r"]["mean"] is not None]
    return {
        "group": "3+",
        "n": n,
        "bounce_1r": {"n": n, "k": k1, "pct": round(100 * k1 / n, 1), "ci_lo": lo1, "ci_hi": hi1},
        "bounce_2r": {"n": n, "k": k2, "pct": round(100 * k2 / n, 1), "ci_lo": lo2, "ci_hi": hi2},
        "bounce_2_atr": {"n": n, "k": k2a, "pct": round(100 * k2a / n, 1), "ci_lo": lo2a, "ci_hi": hi2a},
        "broke": {"n": n, "k": kb, "pct": round(100 * kb / n, 1), "ci_lo": lob, "ci_hi": hib},
        "mfe_r": {"n": n, "mean": round(float(np.mean(means)), 3) if means else None},
    }
