"""Unit tests for engines.zone_features (causal zone detection + outcome)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

import numpy as np
import pandas as pd

from engines.order_flow import compute_atr
from engines.zone_features import (
    close_location_delta,
    collect_zone_touch_records,
    detect_causal_zones,
)


def _mk_df(n=400, base=3000.0, seed=0):
    rng = np.random.default_rng(seed)
    c = base + np.cumsum(rng.normal(0, 0.3, n))
    o = c + rng.normal(0, 0.1, n)
    h = np.maximum(o, c) + rng.uniform(0, 0.3, n)
    l = np.minimum(o, c) - rng.uniform(0, 0.3, n)
    t = np.arange(n) * 300 + 1700000000
    return pd.DataFrame({
        "time": t, "open": o, "high": h, "low": l, "close": c,
        "tick_volume": rng.integers(100, 2000, n), "spread": 30, "real_volume": np.zeros(n),
    })


class TestCloseLocationDelta(unittest.TestCase):
    def test_sign(self):
        df = pd.DataFrame({
            "open": [1, 1], "high": [3, 3], "low": [0, 0], "close": [2.9, 0.1],
            "tick_volume": [100, 100],
        })
        d = close_location_delta(df)
        self.assertGreater(d[0], 0)   # close near high -> buy pressure
        self.assertLess(d[1], 0)      # close near low -> sell pressure


class TestDetectCausalZones(unittest.TestCase):
    def test_types_and_subtypes(self):
        df = _mk_df()
        atr = compute_atr(df, 14)
        zones = detect_causal_zones(df, atr)
        self.assertTrue(len(zones) > 0)
        for z in zones:
            self.assertIn(z["type"], ("DEMAND", "SUPPLY"))
            self.assertIn(z["sub_type"], ("FVG", "ORDER_BLOCK"))
            self.assertLess(z["low"], z["high"])


class TestCollectZoneTouchRecords(unittest.TestCase):
    def test_records_structure_and_causal(self):
        df = _mk_df(n=500)
        atr = compute_atr(df, 14)
        delta = close_location_delta(df)
        recs = collect_zone_touch_records(df, atr, delta=delta, horizon=12)
        self.assertTrue(len(recs) > 0)
        keys = {"type", "low", "high", "depth_bucket", "delta_flip2", "delta_surge",
                "delta_absorption", "sweep", "reject_atr", "trend", "session",
                "kill_zone", "vol_regime", "mfe_r", "broke", "touch_idx", "origin_idx"}
        for r in recs:
            self.assertTrue(keys.issubset(r.keys()), f"missing keys: {keys - set(r.keys())}")
            # causal: touch happens strictly after zone origin
            self.assertGreater(r["touch_idx"], r["origin_idx"])
            # depth bucket valid
            self.assertIn(r["depth_bucket"], ("BOTTOM_25%", "MID_25_60%", "TOP_60_100%", "BROKE_CLOSE"))
            # mfe_r is a finite float
            self.assertTrue(np.isfinite(r["mfe_r"]))

    def test_mfe_r_nonnegative_when_zone_holds(self):
        df = _mk_df(n=500, seed=1)
        atr = compute_atr(df, 14)
        delta = close_location_delta(df)
        recs = collect_zone_touch_records(df, atr, delta=delta, horizon=12)
        # mfe_r is max favorable excursion, always >= 0 by construction
        for r in recs:
            self.assertGreaterEqual(r["mfe_r"], 0.0)


if __name__ == "__main__":
    unittest.main()
