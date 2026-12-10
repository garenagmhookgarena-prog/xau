import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.trend_detector import analyze_multi_tf_trend, detect_tf_trend


class TestTrendDetector(unittest.TestCase):
    def test_bullish_and_bearish_trend_detection(self):
        n = 60
        up_close = np.linspace(3600.0, 3660.0, n)
        df_up = pd.DataFrame({
            "open": up_close - 0.5,
            "high": up_close + 0.8,
            "low": up_close - 0.8,
            "close": up_close,
            "tick_volume": np.full(n, 200),
        })
        res_up = detect_tf_trend(df_up, "BULLISH")
        self.assertEqual(res_up["direction"], "BULLISH")

        dn_close = np.linspace(3660.0, 3600.0, n)
        df_dn = pd.DataFrame({
            "open": dn_close + 0.5,
            "high": dn_close + 0.8,
            "low": dn_close - 0.8,
            "close": dn_close,
            "tick_volume": np.full(n, 200),
        })
        res_dn = detect_tf_trend(df_dn, "BEARISH")
        self.assertEqual(res_dn["direction"], "BEARISH")

        multi = analyze_multi_tf_trend(
            {"H4": df_up, "H1": df_up, "M15": df_up, "M5": df_up},
            {"H4": {"bias": "BULLISH"}, "H1": {"bias": "BULLISH"}},
        )
        self.assertEqual(multi["regime"], "UPTREND")
        self.assertEqual(len(multi["recent_candles"]), 10)


if __name__ == "__main__":
    unittest.main()
