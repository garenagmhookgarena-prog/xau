"""Zone Quality Scoring Engine (0-100):
Non-redundant evidence weighting across 10 independent dimensions.
Strictly separates Data Confidence from Zone Quality Score.
Never interprets score as Win Rate.
Grades: A+ (90-100), A (80-89), B (70-79), C (60-69), <60 excluded.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import ROOT

ADAPTIVE_WEIGHTS_DEFAULT = ROOT / "models" / "adaptive_zone_weights.json"


def grade_from_score(score: float) -> str:
    if score >= 90.0:
        return "A+"
    if score >= 80.0:
        return "A"
    if score >= 70.0:
        return "B"
    if score >= 60.0:
        return "C"
    return "D"


def score_zone(
    zone: dict[str, Any],
    mtf_info: dict[str, Any],
    status_info: dict[str, Any],
    data_confidence: str,
) -> dict[str, Any]:
    """Compute non-redundant 0-100 quality score from 10 distinct evidence pillars."""
    pts = 0.0

    # 1. Market Structure (max 12)
    if mtf_info.get("htf_aligned"):
        pts += 8.0
    if zone.get("has_mss"):
        pts += 4.0

    # 2. Liquidity (max 10)
    if zone.get("has_sweep"):
        pts += 10.0

    # 3. Displacement (max 10)
    if zone.get("has_displacement"):
        pts += 10.0

    # 4. Order Block / Breaker (max 10)
    if zone.get("has_ob"):
        pts += 10.0

    # 5. FVG / IFVG (max 10)
    if zone.get("has_fvg") or zone.get("has_ifvg"):
        pts += 10.0

    # 6. Order Flow (max 10)
    if zone.get("of_aligned"):
        pts += 10.0

    # 7. Volume Profile (max 10)
    if zone.get("vp_aligned"):
        pts += 10.0

    # 8. Multi-Timeframe Confluence (max 12)
    tf = zone.get("timeframe", "M15")
    if tf in ("H4", "H1"):
        pts += 6.0
    elif tf == "M15":
        pts += 4.0
    else:
        pts += 2.0
    if mtf_info.get("ltf_confirmed") or mtf_info.get("htf_confirmed") or len(zone.get("tfs_present", set())) >= 2:
        pts += 6.0

    # 9. Rejection History (max 10)
    rej = max(int(zone.get("strong_rejections", 0)), int(status_info.get("rejection_count", 0)))
    touches = int(zone.get("sr_touches", 0))
    if rej >= 2 or touches >= 4:
        pts += 10.0
    elif rej == 1 or touches >= 2:
        pts += 6.0

    # 10. Zone Freshness (max 8)
    st = status_info.get("status", "FRESH")
    if st == "FRESH":
        pts += 8.0
    elif st == "TESTED":
        pts += 5.0
    elif st == "MITIGATED":
        pts += 2.0
    elif st == "WEAKENED":
        pts -= 8.0
    elif st == "INVALIDATED":
        pts = 0.0

    # Kill Zone institutional liquidity bonus (London 07-11 UTC or NY 12-17 UTC; does not block non-KZ trading)
    z_time = int(zone.get("time", 0) or 0)
    in_kill_zone = False
    if z_time > 0:
        hr = datetime.fromtimestamp(z_time, tz=timezone.utc).hour
        if (7 <= hr <= 11) or (12 <= hr <= 17):
            in_kill_zone = True
            pts += 6.0

    final_score = round(max(0.0, min(100.0, pts)), 1)
    is_high_bounce = (
        st in ("FRESH", "TESTED")
        and zone.get("has_displacement", False)
        and (zone.get("has_sweep", False) or zone.get("of_aligned", False) or zone.get("vp_aligned", False))
        and final_score >= 72.0
    )
    return {
        "score": final_score,
        "grade": grade_from_score(final_score),
        "confidence": data_confidence,
        "kill_zone": in_kill_zone,
        "high_bounce": is_high_bounce,
    }


def load_adaptive_weights(path: str | Path | None = None) -> dict[str, Any] | None:
    """Load adaptive feature weights. Returns None if the file is missing."""
    p = Path(path) if path else ADAPTIVE_WEIGHTS_DEFAULT
    if not p.exists():
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def score_zone_adaptive(
    zone: dict[str, Any],
    mtf_info: dict[str, Any],
    status_info: dict[str, Any],
    data_confidence: str,
    extra: dict[str, Any] | None = None,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Adaptive score = baseline 10-pillar score + bounded feature adjustment.

    ``extra`` maps feature names (see models/adaptive_zone_weights.json) to
    values already normalized into each feature's declared range. The baseline
    score is preserved exactly and the features only add a bounded adjustment.
    """
    base = score_zone(zone, mtf_info, status_info, data_confidence)
    weights = weights or {}
    extra = extra or {}
    features = weights.get("features", {})
    adjustment = 0.0
    applied: dict[str, float] = {}
    for fname, fspec in features.items():
        w = float(fspec.get("weight", 0.0))
        lo, hi = fspec.get("range", [-1.0, 1.0])
        val = max(float(lo), min(float(hi), float(extra.get(fname, 0.0))))
        adjustment += w * val
        applied[fname] = round(val, 3)

    final_score = round(max(0.0, min(100.0, base["score"] + adjustment)), 1)
    st = status_info.get("status", "FRESH")
    is_high_bounce = (
        st in ("FRESH", "TESTED")
        and zone.get("has_displacement", False)
        and (zone.get("has_sweep", False) or zone.get("of_aligned", False) or zone.get("vp_aligned", False))
        and final_score >= 72.0
    )
    return {
        "score": final_score,
        "grade": grade_from_score(final_score),
        "confidence": data_confidence,
        "kill_zone": base.get("kill_zone", False),
        "high_bounce": is_high_bounce,
        "adaptive_adjustment": round(adjustment, 2),
        "adaptive_applied": list(applied.keys()) or None,
        "base_score": base["score"],
    }


def score_zone_v2(
    zone: dict[str, Any],
    mtf_info: dict[str, Any],
    status_info: dict[str, Any],
    data_confidence: str,
    extra: dict[str, Any] | None = None,
    weights_path: str | Path | None = None,
) -> dict[str, Any]:
    """Dispatcher: apply the adaptive formula ONLY when the weights file has
    ``adaptive_active`` true AND features are supplied; otherwise fall back to
    the unchanged baseline ``score_zone`` (preserves existing behaviour)."""
    w = load_adaptive_weights(weights_path)
    if w and w.get("adaptive_active") and extra:
        return score_zone_adaptive(zone, mtf_info, status_info, data_confidence, extra=extra, weights=w)
    return score_zone(zone, mtf_info, status_info, data_confidence)


def apply_research_adjustments(
    sc_info: dict[str, Any],
    sig_info: dict[str, Any] | None = None,
    nested_h4: bool = False,
    nn_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply Phase 3 + Master Wyckoff + Squeeze + Time-Decay + Neural Net adjustments."""
    pts = float(sc_info.get("score", 0.0))
    flags = (sig_info or {}).get("wyckoff_flags", {})
    neg = (sig_info or {}).get("negative_filters", [])
    approach = (sig_info or {}).get("approach", "NORMAL")

    if nested_h4:
        pts += 5.0
    if flags.get("master_wyckoff"):
        pts += 8.0
    if flags.get("lps"):
        pts += 4.0
    if flags.get("sweep_accum_breakout") or flags.get("squeeze_explode"):
        pts += 8.0
    elif flags.get("sweep_accum") or flags.get("sweep_fast_disp"):
        pts += 5.0
    if flags.get("holds_mid_3"):
        pts += 3.0
    if approach == "V_SHAPE":
        pts += 3.0

    # Neural Net Ensemble Adjustment (ZoneTimeSeriesNet)
    if nn_info and nn_info.get("nn_available"):
        pb = float(nn_info.get("nn_prob_bounce", 0.5))
        if pb >= 0.55:
            pts += 6.0
        elif pb >= 0.45:
            pts += 2.0
        elif pb < 0.30:
            pts -= 6.0

    # Negative Filters (Phase 3 + Wyckoff + Time-Decay)
    if "TL_SWEPT" in neg:
        pts -= 10.0
    if "CASCADE_2+" in neg:
        pts -= 8.0
    if "APPROACH_COMPRESSION" in neg:
        pts -= 6.0
    if "TIME_DECAY_STALL" in neg:
        pts -= 8.0
    if "LONDON_FIX_15_16" in neg:
        pts -= 4.0
    if "M15_HIGH_VOL" in neg:
        pts -= 4.0

    final_sc = round(max(0.0, min(100.0, pts)), 1)
    out = dict(sc_info)
    out["score"] = final_sc
    out["grade"] = grade_from_score(final_sc)
    if nn_info and nn_info.get("nn_available"):
        out["nn_prob_bounce"] = nn_info["nn_prob_bounce"]
        out["nn_prob_trend4"] = nn_info["nn_prob_trend4"]
    if sig_info and sig_info.get("has_signal") and final_sc >= 70.0 and not neg:
        out["high_bounce"] = True
    return out
