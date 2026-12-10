import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from engines import windows_notifier
from engines.market_structure import analyze_market_structure


class TestMssAndWindowsNotifier(unittest.TestCase):
    def test_market_structure_emits_mss_without_choch_or_dropped_reversals(self):
        # Build synthetic zigzag series: downtrend (LL -> LH -> LL), then rally breaking LH (MSS BULLISH)
        n = 120
        t0 = int(time.time()) - n * 300
        times = [t0 + i * 300 for i in range(n)]
        # Waypoints (bar, price) -> piecewise linear zigzag with >=6 bar legs
        wps = [(0, 3820.0), (15, 3780.0), (24, 3800.0), (38, 3750.0), (48, 3775.0), (62, 3730.0), (85, 3830.0), (100, 3790.0), (119, 3710.0)]
        prices = np.interp(np.arange(n), [w[0] for w in wps], [w[1] for w in wps])
        df = pd.DataFrame({
            "time": times,
            "open": [float(p) - 0.3 for p in prices],
            "high": [float(p) + 1.0 for p in prices],
            "low": [float(p) - 1.0 for p in prices],
            "close": [float(p) + 0.3 for p in prices],
            "tick_volume": [100] * n,
        })
        res = analyze_market_structure(df, "M5")
        types = [e["type"] for e in res["events"]]
        self.assertNotIn("CHoCH", types)
        self.assertIn("MSS", types)

    def test_windows_notifier_dedup_and_fresh_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_p = tmp_path / "mss_alert_config.json"
            state_p = tmp_path / "mss_notified_state.json"
            now = int(time.time())

            res = {
                "symbol": "XAUUSDm",
                "last_close": 3805.5,
                "_structure_by_tf": {
                    "M5": {
                        "events": [
                            {"type": "MSS", "direction": "BULLISH", "level": 3800.0, "break_time": now - 60, "after_sweep": True, "displacement": True},
                            {"type": "MSS", "direction": "BEARISH", "level": 3790.0, "break_time": now - 7200, "after_sweep": False, "displacement": True},
                        ]
                    }
                },
            }

            with mock.patch.object(windows_notifier, "MSS_ALERT_CONFIG_PATH", cfg_p), \
                 mock.patch.object(windows_notifier, "MSS_NOTIFIED_STATE_PATH", state_p), \
                 mock.patch.object(windows_notifier, "notify_windows_async") as mock_notify:
                out1 = windows_notifier.dispatch_mss_windows_alerts(res, force=False)
                self.assertTrue(out1["ok"])
                self.assertEqual(len(out1["notified"]), 1)
                self.assertEqual(out1["notified"][0]["direction"], "BULLISH")
                mock_notify.assert_called_once()

                # Second call with same event must deduplicate
                out2 = windows_notifier.dispatch_mss_windows_alerts(res, force=False)
                self.assertEqual(len(out2["notified"]), 0)
                self.assertEqual(mock_notify.call_count, 1)


if __name__ == "__main__":
    unittest.main()
