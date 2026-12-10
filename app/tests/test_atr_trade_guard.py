"""Unit tests for ATR Auto-Breakeven & Chandelier ATR Trailing Stop."""
from __future__ import annotations

import unittest

from engines.atr_trade_guard import compute_guarded_sl


class TestAtrTradeGuard(unittest.TestCase):
    def test_disabled_returns_none(self) -> None:
        sl = compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=2990.0,
            bid=3020.0, ask=3020.2, peak_price=3025.0, atr=8.0,
            auto_be=False, atr_trail=False,
        )
        self.assertIsNone(sl)

    def test_buy_auto_be_triggers_and_never_moves_backward(self) -> None:
        # Initial risk = 3000 - 2992 = 8.0 -> RR 1:1.5 needs +12.0 profit (bid >= 3012.0)
        # Profit +8.5 (< 1.5R) -> must NOT trigger BE too early!
        self.assertIsNone(compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=2992.0,
            bid=3008.5, ask=3008.7, peak_price=3008.5, atr=4.0,
            auto_be=True, atr_trail=False,
        ))
        # Profit +12.5 (>= 1.5R = 12.0) -> triggers Full BE above entry
        new_sl = compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=2992.0,
            bid=3012.5, ask=3012.7, peak_price=3012.5, atr=4.0,
            auto_be=True, atr_trail=False,
        )
        self.assertIsNotNone(new_sl)
        assert new_sl is not None
        self.assertGreater(new_sl, 3000.0)
        # Calling again with current_sl = new_sl should return None (no duplicate spam / no retreat)
        self.assertIsNone(compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=new_sl,
            bid=3012.2, ask=3012.4, peak_price=3012.5, atr=4.0,
            auto_be=True, atr_trail=False,
        ))

    def test_sell_auto_be_triggers(self) -> None:
        # Initial risk = 3008 - 3000 = 8.0 -> RR 1:1.5 needs +12.0 profit (ask <= 2988.0)
        new_sl = compute_guarded_sl(
            side="SELL", entry_price=3000.0, current_sl=3008.0,
            bid=2987.0, ask=2987.2, peak_price=2987.2, atr=4.0,
            auto_be=True, atr_trail=False,
        )
        self.assertIsNotNone(new_sl)
        assert new_sl is not None
        self.assertLess(new_sl, 3000.0)

    def test_buy_chandelier_trailing_ratchets_up_only(self) -> None:
        # Peak reaches 3022 (+22, ATR=8 -> Chandelier = 3022 - 16 = 3006.0)
        sl1 = compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=3000.64,
            bid=3020.0, ask=3020.2, peak_price=3022.0, atr=8.0,
            auto_be=True, atr_trail=True,
        )
        self.assertEqual(sl1, 3006.0)
        # Price pulls back to 3015 while peak stays 3022 -> SL must NOT move down
        sl_pullback = compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=3006.0,
            bid=3015.0, ask=3015.2, peak_price=3022.0, atr=8.0,
            auto_be=True, atr_trail=True,
        )
        self.assertIsNone(sl_pullback)
        # Peak extends to 3030 -> SL ratchets up to 3014.0
        sl2 = compute_guarded_sl(
            side="BUY", entry_price=3000.0, current_sl=3006.0,
            bid=3029.0, ask=3029.2, peak_price=3030.0, atr=8.0,
            auto_be=True, atr_trail=True,
        )
        self.assertEqual(sl2, 3014.0)

    def test_sell_chandelier_trailing_ratchets_down_only(self) -> None:
        # Trough drops to 2978 (ATR=8 -> Chandelier = 2978 + 16 = 2994.0)
        sl1 = compute_guarded_sl(
            side="SELL", entry_price=3000.0, current_sl=2999.36,
            bid=2979.0, ask=2979.2, peak_price=2978.0, atr=8.0,
            auto_be=True, atr_trail=True,
        )
        self.assertEqual(sl1, 2994.0)
        # Bounce to 2985 -> SL must NOT move up
        self.assertIsNone(compute_guarded_sl(
            side="SELL", entry_price=3000.0, current_sl=2994.0,
            bid=2984.8, ask=2985.0, peak_price=2978.0, atr=8.0,
            auto_be=True, atr_trail=True,
        ))


if __name__ == "__main__":
    unittest.main()
