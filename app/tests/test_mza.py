"""Unit tests for Advanced AI Market Zone Analyzer (data, order flow, structure, scoring, schema)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyzer import analyze_snapshot
from data_loader import validate_and_clean_bars
from engines.market_structure import analyze_market_structure, detect_swings_causal
from engines.order_flow import analyze_order_flow
from engines.zone_clustering import cluster_zones
from engines.zone_scoring import grade_from_score, score_zone
from engines.zone_status import evaluate_zone_status


def make_synthetic_df(n: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    t = np.arange(n, dtype=np.int64) * 900 + 1790000000
    # Deterministic wave + drift so swings, BOS, FVG, and OB naturally form
    base = 3600.0 + 15.0 * np.sin(np.linspace(0, 6 * np.pi, n)) + np.linspace(0, 20.0, n)
    noise = rng.normal(0, 0.8, size=n)
    o = base + noise
    c = o + rng.normal(0, 1.5, size=n)
    h = np.maximum(o, c) + np.abs(rng.normal(0.8, 0.4, size=n))
    l = np.minimum(o, c) - np.abs(rng.normal(0.8, 0.4, size=n))
    v = rng.integers(500, 3000, size=n).astype(float)
    return pd.DataFrame({"time": t, "open": o, "high": h, "low": l, "close": c, "tick_volume": v, "spread": np.full(n, 200.0)})


class TestMarketZoneAnalyzer(unittest.TestCase):
    def test_data_loader_drops_forming_bar_and_dedups(self) -> None:
        df = make_synthetic_df(100)
        df_dup = pd.concat([df.iloc[:10], df.iloc[[9]], df.iloc[10:]], ignore_index=True)
        clean, rep = validate_and_clean_bars(df_dup, "M15", 100)
        self.assertEqual(rep.closed_bars, 99)
        self.assertEqual(rep.duplicates_removed, 1)
        self.assertFalse(rep.has_real_bid_ask_volume)

    def test_order_flow_proxy_disclosure(self) -> None:
        df = make_synthetic_df(200)
        of = analyze_order_flow(df, lookback=150)
        self.assertEqual(of["volume_source"], "TICK_VOLUME_PROXY")
        self.assertEqual(of["aggressive_buy_sell_status"], "UNAVAILABLE_NO_TICK_BID_ASK")
        vp = of["volume_profile"]
        self.assertLessEqual(vp.val, vp.poc)
        self.assertLessEqual(vp.poc, vp.vah)

    def test_market_structure_causality_no_lookahead(self) -> None:
        df = make_synthetic_df(250)
        sw_full = detect_swings_causal(df, left=3, right=3)
        # Confirmed index must always be strictly > bar_idx
        for sw in sw_full:
            self.assertGreater(sw["confirmed_idx"], sw["bar_idx"])
            self.assertIn(sw["label"], ("SH", "SL", "HH", "HL", "LH", "LL"))

    def test_zone_status_lifecycle(self) -> None:
        df = make_synthetic_df(50)
        t0 = int(df["time"].iloc[10])
        st = evaluate_zone_status(df, 100.0, 105.0, "DEMAND", t0)
        # Price is around 3600 -> DEMAND at 100..105 is untouched -> FRESH
        self.assertEqual(st["status"], "FRESH")
        # DEMAND at 5000..5010 -> closed below 5000 -> INVALIDATED
        st_inv = evaluate_zone_status(df, 5000.0, 5010.0, "DEMAND", t0)
        self.assertEqual(st_inv["status"], "INVALIDATED")

    def test_scoring_grades_and_zone_only_output(self) -> None:
        self.assertEqual(grade_from_score(95), "A+")
        self.assertEqual(grade_from_score(82), "A")
        self.assertEqual(grade_from_score(74), "B")
        self.assertEqual(grade_from_score(62), "C")
        self.assertEqual(grade_from_score(55), "D")

        df = make_synthetic_df(250)
        clean, rep = validate_and_clean_bars(df, "M15", 250)
        res = analyze_snapshot({"M15": clean}, {"M15": rep}, min_score=0.0)
        self.assertEqual(res["symbol"], "XAUUSDm")
        for z in res["zones"]:
            for forbidden in ("entry", "stop_loss", "sl", "take_profit", "tp", "risk_reward", "rr"):
                self.assertNotIn(forbidden, z)


if __name__ == "__main__":
    unittest.main()
