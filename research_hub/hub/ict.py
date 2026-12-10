"""Causal ICT context (OB / OTE 62-79% / IFVG / Wyckoff) for zone touches.

Reuses the production engine ``app/engines/ict_master_overlays.py`` so the
research matches the live dashboard semantics.  The engine is a *state machine
over the whole input window*, so calling it once on the full dataset would only
describe the last bar.  We therefore recompute it on a trailing window ending at
a cached stride boundary ``<= touch_idx``: the returned state is always built
from bars at or before the touch bar (no look-ahead), at worst ``stride-1`` bars
stale, which is documented in the report.
"""
from __future__ import annotations

import sys
from typing import Any

import numpy as np
import pandas as pd

from .core import APP_DIR

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from engines.ict_master_overlays import compute_ict_master_suite  # noqa: E402

EMPTY_STATE: dict[str, Any] = {
    "obs": [],
    "ifvgs": [],
    "fvgs": [],
    "dealing_range": {"valid": False},
    "wyckoff": {"state": 0, "cycle": "No range"},
}


class ICTContext:
    """Lazy, causal, stride-cached ICT state provider."""

    def __init__(self, df: pd.DataFrame, window: int = 420, stride: int = 96):
        self.df = df
        self.window = int(window)
        self.stride = int(stride)
        self._cache: dict[int, dict[str, Any]] = {}
        self.calls = 0

    def state(self, idx: int) -> dict[str, Any]:
        bucket = (int(idx) // self.stride) * self.stride
        if bucket in self._cache:
            return self._cache[bucket]
        lo = max(0, bucket - self.window + 1)
        sub = self.df.iloc[lo:bucket + 1]
        state = dict(EMPTY_STATE)
        if len(sub) >= 60:
            try:
                state = compute_ict_master_suite(sub.reset_index(drop=True))
                self.calls += 1
            except Exception:  # pragma: no cover - engine guards its own inputs
                state = dict(EMPTY_STATE)
        self._cache[bucket] = state
        return state

    # -- matching against a zone -------------------------------------------
    def match(self, record: dict[str, Any]) -> dict[str, Any]:
        st = self.state(record["touch_idx"])
        zlo, zhi = float(record["low"]), float(record["high"])
        is_dem = record["type"] == "DEMAND"

        ob = any(
            bool(o.get("bull")) == is_dem and float(o.get("bot", 1e18)) <= zhi and float(o.get("top", -1e18)) >= zlo
            for o in st.get("obs", [])
        )
        dr = st.get("dealing_range") or {}
        ote = False
        if dr.get("valid") and bool(dr.get("leg_up")) == is_dem:
            ote = float(dr.get("ote_bot", -1e18)) <= zhi and float(dr.get("ote_top", 1e18)) >= zlo
        ifvg = any(
            bool(g.get("bull")) == is_dem and float(g.get("bot", 1e18)) <= zhi and float(g.get("top", -1e18)) >= zlo
            for g in st.get("ifvgs", [])
        )
        wy_state = int((st.get("wyckoff") or {}).get("state", 0) or 0)
        wyckoff = wy_state in ((1, 2) if is_dem else (-1, -2))

        flags = {"ict_ob": bool(ob), "ict_ote": bool(ote), "ict_ifvg": bool(ifvg), "ict_wyckoff": bool(wyckoff)}
        out = dict(flags)
        out["confluence"] = int(sum(flags.values()))
        out["wyckoff_state"] = wy_state
        out["ote_band"] = (dr.get("ote_bot"), dr.get("ote_top")) if ote else None
        return out

    def annotate(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for r in records:
            r.update(self.match(r))
        return records
