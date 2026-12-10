import unittest
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from engines.ict_master_overlays import compute_ict_master_suite, compute_key_levels


class TestIctMasterOverlays(unittest.TestCase):
    def _make_bars(self, n: int = 120) -> pd.DataFrame:
        t0 = int(datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc).timestamp())
        times = [t0 + i * 300 for i in range(n)]
        # Create a clean down-then-up swing leg so swings & dealing range form
        closes = np.concatenate([
            np.linspace(3700.0, 3660.0, 40),
            np.linspace(3661.0, 3720.0, 50),
            np.linspace(3719.0, 3695.0, n - 90),
        ])
        opens = np.roll(closes, 1)
        opens[0] = closes[0]
        highs = np.maximum(opens, closes) + 1.5
        lows = np.minimum(opens, closes) - 1.5
        return pd.DataFrame({
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "tick_volume": np.full(n, 100.0),
        })

    def test_key_levels_no_na_ny_extremes(self):
        df = self._make_bars(120)
        d1 = pd.DataFrame({
            "time": [int(datetime(2026, 11, 29, tzinfo=timezone.utc).timestamp()),
                     int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp()),
                     int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp())],
            "open": [3680.0, 3690.0, 3700.0],
            "high": [3710.0, 3725.0, 3730.0],
            "low": [3670.0, 3680.0, 3655.0],
            "close": [3690.0, 3700.0, 3715.0],
        })
        kl = compute_key_levels(df, daily_df=d1)
        self.assertIsNotNone(kl["ny_high"])
        self.assertIsNotNone(kl["ny_low"])
        self.assertGreaterEqual(kl["ny_high"], kl["ny_low"])
        self.assertEqual(kl["pdh"], 3725.0)
        self.assertEqual(kl["pdl"], 3680.0)
        self.assertEqual(kl["pd_eq"], 3702.5)
        self.assertIn("adr_high", kl)

    def test_dealing_range_ote_and_wyckoff_output(self):
        df = self._make_bars(120)
        out = compute_ict_master_suite(df)
        dr = out["dealing_range"]
        self.assertTrue(dr["valid"])
        self.assertGreater(dr["high"], dr["low"])
        self.assertGreater(dr["ote_top"], dr["ote_bot"])
        self.assertIn("wyckoff", out)
        self.assertIn("cycle", out["wyckoff"])
        self.assertIn("fvgs", out)
        self.assertIn("ifvgs", out)
        self.assertIn("obs", out)


if __name__ == "__main__":
    unittest.main()
