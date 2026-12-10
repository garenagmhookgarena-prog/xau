"""Causal Zone Status Engine (Closed-Bar Only):
FRESH -> TESTED -> MITIGATED -> WEAKENED -> INVALIDATED.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def evaluate_zone_status(
    df: pd.DataFrame,
    zone_low: float,
    zone_high: float,
    zone_type: str,
    origin_time: int,
) -> dict[str, int | str]:
    """Evaluate zone lifecycle strictly from closed bars AFTER origin_time."""
    t = df["time"].to_numpy(dtype=np.int64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    o = df["open"].to_numpy(dtype=np.float64)

    post_idxs = np.where(t > origin_time)[0]
    if len(post_idxs) == 0:
        return {"status": "FRESH", "touch_count": 0, "rejection_count": 0, "penetration_pct": 0.0}

    width = max(zone_high - zone_low, 1e-6)
    mid = 0.5 * (zone_low + zone_high)
    touches = 0
    rejections = 0
    max_pen = 0.0

    for k in post_idxs:
        bh, bl, bc, bo = float(h[k]), float(l[k]), float(c[k]), float(o[k])

        # Invalidation by candle close strictly beyond distal boundary
        if zone_type == "DEMAND" and bc < zone_low:
            return {"status": "INVALIDATED", "touch_count": touches, "rejection_count": rejections, "penetration_pct": 100.0}
        if zone_type == "SUPPLY" and bc > zone_high:
            return {"status": "INVALIDATED", "touch_count": touches, "rejection_count": rejections, "penetration_pct": 100.0}

        if bl <= zone_high and bh >= zone_low:
            touches += 1
            if zone_type == "DEMAND":
                pen = max(0.0, (zone_high - bl) / width * 100.0)
                if bc > zone_high or (bc > mid and (min(bo, bc) - bl) > 0.4 * max(bh - bl, 1e-6)):
                    rejections += 1
            else:
                pen = max(0.0, (bh - zone_low) / width * 100.0)
                if bc < zone_low or (bc < mid and (bh - max(bo, bc)) > 0.4 * max(bh - bl, 1e-6)):
                    rejections += 1
            if pen > max_pen:
                max_pen = pen

    if touches == 0:
        status = "FRESH"
    elif touches >= 3 or (touches >= 2 and max_pen >= 75.0 and rejections == 0):
        status = "WEAKENED"
    elif max_pen >= 50.0:
        status = "MITIGATED"
    else:
        status = "TESTED"

    return {
        "status": status,
        "touch_count": touches,
        "rejection_count": rejections,
        "penetration_pct": round(min(100.0, max_pen), 1),
    }
