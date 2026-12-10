"""Multi-Timeframe Engine: H4 (Major) -> H1 (Primary) -> M15 (Intermediate) -> M5 (Internal).
Checks spatial overlap and structural alignment without blindly merging different timeframes.
"""
from __future__ import annotations

from typing import Any


def check_mtf_confluence(
    zone_low: float,
    zone_high: float,
    zone_type: str,
    origin_tf: str,
    all_tf_structures: dict[str, dict[str, Any]],
    all_tf_candidates: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Check how higher/lower timeframes support a candidate zone."""
    h4_bias = all_tf_structures.get("H4", {}).get("bias", "RANGING")
    h1_bias = all_tf_structures.get("H1", {}).get("bias", "RANGING")
    expected_bias = "BULLISH" if zone_type == "DEMAND" else "BEARISH"

    supporting_tfs: list[str] = []
    for tf, cands in all_tf_candidates.items():
        if tf == origin_tf:
            continue
        for c in cands:
            if c["type"] != zone_type:
                continue
            # Spatial overlap check
            if min(zone_high, c["high"]) >= max(zone_low, c["low"]):
                supporting_tfs.append(tf)
                break

    htf_aligned = (h4_bias == expected_bias) or (h1_bias == expected_bias)
    ltf_confirmed = any(tf in ("M15", "M5") for tf in supporting_tfs)
    htf_confirmed = any(tf in ("H4", "H1") for tf in supporting_tfs)

    return {
        "h4_bias": h4_bias,
        "h1_bias": h1_bias,
        "htf_aligned": htf_aligned,
        "supporting_tfs": sorted(set(supporting_tfs)),
        "ltf_confirmed": ltf_confirmed,
        "htf_confirmed": htf_confirmed,
    }
