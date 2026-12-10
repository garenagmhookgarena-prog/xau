"""Zone Clustering Engine:
Merges nearby same-type zones within ATR bounds (never exceeds MAX_ZONE_ATR_WIDTH).
Preserves origin timeframe and aggregates supporting evidence & algorithms.
"""
from __future__ import annotations

from typing import Any

from config import MAX_ZONE_ATR_WIDTH

TF_PRIORITY = {"H4": 4, "H1": 3, "M15": 2, "M5": 1}
TF_MAX_ABS_WIDTH = {"M5": 3.5, "M15": 5.5, "H1": 8.5, "H4": 12.0}


def cluster_zones(
    candidates: list[dict[str, Any]],
    atr_by_tf: dict[str, float],
) -> list[dict[str, Any]]:
    """Cluster overlapping/nearby same-type, same-timeframe zones without over-widening."""
    if not candidates:
        return []

    # Sort by TF priority desc, then low price asc
    ordered = sorted(candidates, key=lambda z: (-TF_PRIORITY.get(z["timeframe"], 0), z["low"]))
    clusters: list[dict[str, Any]] = []

    for z in ordered:
        z_atr = max(atr_by_tf.get(z["timeframe"], 2.0), 1e-6)
        tf_cap = TF_MAX_ABS_WIDTH.get(z["timeframe"], 8.5)
        max_w = min(0.9 * z_atr, tf_cap)
        if (z["high"] - z["low"]) > max_w:
            # Clamp overly wide raw zones around midpoint
            mid = 0.5 * (z["low"] + z["high"])
            z["low"] = round(mid - 0.5 * max_w, 3)
            z["high"] = round(mid + 0.5 * max_w, 3)

        merged = False
        for cl in clusters:
            if cl["type"] != z["type"] or cl["timeframe"] != z["timeframe"]:
                continue
            # Require overlap or proximity <= 0.25 * cl_atr AND combined width <= max_w
            cl_atr = max(atr_by_tf.get(cl["timeframe"], 2.0), 1e-6)
            cl_max_w = min(MAX_ZONE_ATR_WIDTH * cl_atr, TF_MAX_ABS_WIDTH.get(cl["timeframe"], 16.0))
            gap = max(z["low"] - cl["high"], cl["low"] - z["high"], 0.0)
            new_lo = min(cl["low"], z["low"])
            new_hi = max(cl["high"], z["high"])
            if gap <= 0.25 * cl_atr and (new_hi - new_lo) <= cl_max_w:
                cl["low"] = round(new_lo, 3)
                cl["high"] = round(new_hi, 3)
                cl["midpoint"] = round(0.5 * (new_lo + new_hi), 3)
                cl["evidence"].extend(z.get("evidence", []))
                cl["supporting_algorithms"].extend(z.get("supporting_algorithms", []))
                cl["sub_types"].add(z.get("sub_type", "ZONE"))
                cl["tfs_present"].add(z["timeframe"])
                cl["has_ob"] = cl["has_ob"] or z.get("has_ob", False)
                cl["has_fvg"] = cl["has_fvg"] or z.get("has_fvg", False)
                cl["has_ifvg"] = cl["has_ifvg"] or z.get("has_ifvg", False)
                cl["has_sweep"] = cl["has_sweep"] or z.get("has_sweep", False)
                cl["has_displacement"] = cl["has_displacement"] or z.get("has_displacement", False)
                cl["has_mss"] = cl["has_mss"] or z.get("has_mss", False)
                cl["sr_touches"] = max(cl["sr_touches"], z.get("sr_touches", 0))
                cl["strong_rejections"] = max(cl["strong_rejections"], z.get("strong_rejections", 0))
                cl["vp_aligned"] = cl["vp_aligned"] or z.get("vp_aligned", False)
                cl["of_aligned"] = cl["of_aligned"] or z.get("of_aligned", False)
                merged = True
                break

        if not merged:
            clusters.append({
                "type": z["type"],
                "timeframe": z["timeframe"],
                "time": z["time"],
                "low": round(z["low"], 3),
                "high": round(z["high"], 3),
                "midpoint": round(0.5 * (z["low"] + z["high"]), 3),
                "evidence": list(z.get("evidence", [])),
                "supporting_algorithms": list(z.get("supporting_algorithms", [])),
                "sub_types": {z.get("sub_type", "ZONE")},
                "tfs_present": {z["timeframe"]},
                "has_ob": z.get("has_ob", False),
                "has_fvg": z.get("has_fvg", False),
                "has_ifvg": z.get("has_ifvg", False),
                "has_sweep": z.get("has_sweep", False),
                "has_displacement": z.get("has_displacement", False),
                "has_mss": z.get("has_mss", False),
                "sr_touches": z.get("sr_touches", 0),
                "strong_rejections": z.get("strong_rejections", 0),
                "vp_aligned": z.get("vp_aligned", False),
                "of_aligned": z.get("of_aligned", False),
            })

    for cl in clusters:
        cl["evidence"] = sorted(set(cl["evidence"]))
        cl["supporting_algorithms"] = sorted(set(cl["supporting_algorithms"]))
    return clusters
