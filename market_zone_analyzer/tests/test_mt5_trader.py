import sys
import unittest
from pathlib import Path

import MetaTrader5 as mt5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.footprint import TF_MAP
from engines.mt5_trader import build_modify_request, build_order_request


class TestMt5TraderAndM1(unittest.TestCase):
    def test_m1_timeframe_supported(self):
        self.assertIn("M1", TF_MAP)
        self.assertEqual(TF_MAP["M1"], mt5.TIMEFRAME_M1)

    def test_build_market_and_limit_orders(self):
        r_buy = build_order_request("XAUUSDm", "BUY", 0.02, ask=3650.5, bid=3650.2, sl=3645.0, tp=3660.0)
        self.assertEqual(r_buy["action"], mt5.TRADE_ACTION_DEAL)
        self.assertEqual(r_buy["type"], mt5.ORDER_TYPE_BUY)
        self.assertEqual(r_buy["price"], 3650.5)
        self.assertEqual(r_buy["sl"], 3645.0)

        r_sell = build_order_request("XAUUSDm", "SELL", 0.01, ask=3650.5, bid=3650.2)
        self.assertEqual(r_sell["type"], mt5.ORDER_TYPE_SELL)
        self.assertEqual(r_sell["price"], 3650.2)

        r_bl = build_order_request("XAUUSDm", "BUY_LIMIT", 0.01, ask=3650.5, bid=3650.2, limit_price=3640.0)
        self.assertEqual(r_bl["action"], mt5.TRADE_ACTION_PENDING)
        self.assertEqual(r_bl["type"], mt5.ORDER_TYPE_BUY_LIMIT)
        self.assertEqual(r_bl["price"], 3640.0)

        r_sl = build_order_request("XAUUSDm", "SELL_LIMIT", 0.01, ask=3650.5, bid=3650.2, limit_price=3665.0)
        self.assertEqual(r_sl["action"], mt5.TRADE_ACTION_PENDING)
        self.assertEqual(r_sl["type"], mt5.ORDER_TYPE_SELL_LIMIT)
        self.assertEqual(r_sl["price"], 3665.0)

        with self.assertRaises(ValueError):
            build_order_request("XAUUSDm", "BUY_LIMIT", 0.01, ask=3650.5, bid=3650.2, limit_price=None)

    def test_build_modify_sl_tp_and_pending(self):
        m_pos = build_modify_request("XAUUSDm", 12345, is_order=False, sl=3642.5, tp=3665.0)
        self.assertEqual(m_pos["action"], mt5.TRADE_ACTION_SLTP)
        self.assertEqual(m_pos["position"], 12345)
        self.assertEqual(m_pos["sl"], 3642.5)
        self.assertEqual(m_pos["tp"], 3665.0)

        m_ord = build_modify_request("XAUUSDm", 54321, is_order=True, price=3638.0, sl=3630.0)
        self.assertEqual(m_ord["action"], mt5.TRADE_ACTION_MODIFY)
        self.assertEqual(m_ord["order"], 54321)
        self.assertEqual(m_ord["price"], 3638.0)


if __name__ == "__main__":
    unittest.main()
