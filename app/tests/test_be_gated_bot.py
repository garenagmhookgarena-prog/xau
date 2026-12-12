"""Unit tests for BE-Gated Multi-Asset Bot (Per-Asset Dedicated Strategy Engine)."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from engines.be_gated_bot import (
    BOT_MAGIC,
    DEFAULT_BOT_CONFIG,
    STRATEGY_REGISTRY,
    AssetProfile,
    BEGatedPortfolioBot,
    calculate_lot_size,
    compute_partial_close_volume,
    detect_h4_pat_signals,
    eval_h4_pat_retest,
    eval_liq20_sweep,
    eval_prevday_asia_sweep,
    eval_swing_sweep_pat2,
    eval_wyckoff80_vpoc,
    is_in_force_close_window,
    is_new_entry_time_allowed,
    load_bot_config,
)


def _make_liq20_buy_df(with_forming_tail: bool = True) -> pd.DataFrame:
    """Create deterministic OHLCV where closed bar -1 completes a BUY 20-bar sweep+reclaim+MSS."""
    base_t = 1765000000
    rows = []
    for k in range(30):
        # Range between 100.0 and 104.0
        rows.append({
            "time": base_t + k * 300,
            "open": 102.0, "high": 104.0, "low": 100.0, "close": 102.2, "tick_volume": 100,
        })
    # Bar 30 (sweep + reclaim): sweeps below 100.0 to 99.0, closes back above 100.0 at 101.0 (high 101.8)
    rows.append({
        "time": base_t + 30 * 300,
        "open": 101.5, "high": 101.8, "low": 99.0, "close": 101.0, "tick_volume": 180,
    })
    # Bar 31 (MSS confirm): bullish close > prev high (101.8) -> closes at 102.6
    rows.append({
        "time": base_t + 31 * 300,
        "open": 101.0, "high": 103.0, "low": 100.8, "close": 102.6, "tick_volume": 200,
    })
    if with_forming_tail:
        # Forming bar (must be ignored by strictly causal detector)
        rows.append({
            "time": base_t + 32 * 300,
            "open": 102.6, "high": 102.9, "low": 102.4, "close": 102.7, "tick_volume": 10,
        })
    return pd.DataFrame(rows)


def _make_prevday_asia_buy_df() -> pd.DataFrame:
    """Deterministic M5 DF with prev-day low=100.0, today Asia, then London sweep+reclaim+MSS."""
    day1 = int(datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc).timestamp())
    day2 = int(datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc).timestamp())
    rows = []
    # Day 1 bars (low = 100.0, high = 105.0)
    for k in range(20):
        rows.append({"time": day1 + k * 300, "open": 102.0, "high": 105.0, "low": 100.0, "close": 102.5, "tick_volume": 100})
    # Day 2 Asia bars (00:00..02:00 UTC, low = 101.0, high = 104.0)
    for k in range(20):
        rows.append({"time": day2 + k * 300, "open": 102.0, "high": 104.0, "low": 101.0, "close": 102.2, "tick_volume": 100})
    # Day 2 London 08:00 UTC: sweep below 100.0 to 99.2, reclaim to 100.8, then MSS close at 102.5
    t_lon = int(datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc).timestamp())
    rows.append({"time": t_lon, "open": 101.0, "high": 101.6, "low": 99.2, "close": 100.8, "tick_volume": 180})
    rows.append({"time": t_lon + 300, "open": 100.8, "high": 102.8, "low": 100.6, "close": 102.5, "tick_volume": 210})
    # Forming bar
    rows.append({"time": t_lon + 600, "open": 102.5, "high": 102.7, "low": 102.3, "close": 102.6, "tick_volume": 15})
    return pd.DataFrame(rows)


def _make_wyckoff80_buy_df() -> pd.DataFrame:
    """Prev day bell-shaped VP: VAL ~ 105, VPOC ~ 111, VAH ~ 114; today returns inside VA toward VPOC."""
    day1 = int(datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc).timestamp())
    day2 = int(datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc).timestamp())
    rows = []
    # Day 1: 30 bars forming a realistic bell-curve Value Area
    levels = [
        (101.0, 60), (102.0, 80), (103.5, 120), (105.0, 180), (106.5, 220),
        (108.0, 260), (109.5, 320), (111.0, 500), (112.5, 280), (114.0, 140),
    ]
    for k in range(30):
        px, vol = levels[k % len(levels)]
        rows.append({"time": day1 + k * 1800, "open": px - 0.5, "high": px + 1.0, "low": px - 1.0, "close": px + 0.3, "tick_volume": vol})
    # Day 2: steady bars below VAL (~105.5), then bullish close back inside VA (107.2 < VPOC ~111)
    for k in range(10):
        rows.append({"time": day2 + k * 1800, "open": 104.5, "high": 105.2, "low": 103.8, "close": 104.4, "tick_volume": 100})
    rows.append({"time": day2 + 10 * 1800, "open": 104.4, "high": 107.6, "low": 104.2, "close": 107.2, "tick_volume": 250})
    # Forming bar
    rows.append({"time": day2 + 11 * 1800, "open": 107.2, "high": 107.5, "low": 107.0, "close": 107.3, "tick_volume": 10})
    return pd.DataFrame(rows)


def _make_h4_and_ltf_retest() -> tuple[pd.DataFrame, pd.DataFrame]:
    """H4 PAT2 BUY zone [100..110], followed by M15 retest inside zone + bullish MSS."""
    t0 = int(datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc).timestamp())
    h4_rows = []
    for k in range(18):
        h4_rows.append({"time": t0 + k * 14400, "open": 104.0, "high": 106.0, "low": 102.0, "close": 103.5, "tick_volume": 100})
    # Bar 18: bearish bar
    h4_rows.append({"time": t0 + 18 * 14400, "open": 105.0, "high": 106.0, "low": 100.5, "close": 101.0, "tick_volume": 120})
    # Bar 19: strong PAT2 BUY engulfing closing above prev high (106.0) -> zone [100.0..110.0]
    h4_sig_t = t0 + 19 * 14400
    h4_rows.append({"time": h4_sig_t, "open": 101.0, "high": 110.0, "low": 100.0, "close": 109.5, "tick_volume": 300})
    # Forming H4 bar
    h4_rows.append({"time": h4_sig_t + 14400, "open": 109.5, "high": 110.2, "low": 108.0, "close": 108.5, "tick_volume": 50})

    # LTF bars strictly AFTER H4 bar 19 closes (ready_t = h4_sig_t + 14400)
    ltf_start = h4_sig_t + 14400
    ltf_rows = []
    for k in range(25):
        ltf_rows.append({"time": ltf_start + k * 900, "open": 108.0, "high": 109.5, "low": 107.0, "close": 108.2, "tick_volume": 80})
    # Retest into H4 zone [100..110] and MSS confirm
    ltf_rows.append({"time": ltf_start + 25 * 900, "open": 108.0, "high": 108.2, "low": 106.5, "close": 107.4, "tick_volume": 120})
    ltf_rows.append({"time": ltf_start + 26 * 900, "open": 107.4, "high": 109.4, "low": 107.2, "close": 109.0, "tick_volume": 180})
    # Forming LTF bar
    ltf_rows.append({"time": ltf_start + 27 * 900, "open": 109.0, "high": 109.2, "low": 108.8, "close": 109.1, "tick_volume": 10})
    return pd.DataFrame(h4_rows), pd.DataFrame(ltf_rows)


class TestBEGatedBot(unittest.TestCase):
    def test_defaults_enforce_dry_run_and_magic(self):
        self.assertTrue(DEFAULT_BOT_CONFIG["dry_run"])
        self.assertFalse(DEFAULT_BOT_CONFIG["enabled"])
        self.assertEqual(DEFAULT_BOT_CONFIG["magic"], BOT_MAGIC)
        self.assertEqual(DEFAULT_BOT_CONFIG["daily_loss_limit_r"], -2.0)
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_bot_config(Path(tmp) / "missing.json")
            self.assertTrue(cfg["dry_run"])
            self.assertGreaterEqual(len(cfg["assets"]), 5)

    def test_per_asset_strategies_registered_and_distinct(self):
        self.assertIn("PREVDAY_ASIA_SWEEP_MSS", STRATEGY_REGISTRY)
        self.assertIn("LIQ20_SWEEP_MSS", STRATEGY_REGISTRY)
        self.assertIn("H4_PAT_RETEST_MSS", STRATEGY_REGISTRY)
        self.assertIn("WYCKOFF80_VPOC", STRATEGY_REGISTRY)
        self.assertIn("SWING_SWEEP_PAT2", STRATEGY_REGISTRY)
        enabled_map = {a["symbol"]: a["strategy"] for a in DEFAULT_BOT_CONFIG["assets"] if a["enabled"]}
        self.assertEqual(enabled_map["DE30m"], "PREVDAY_ASIA_SWEEP_MSS")
        self.assertEqual(enabled_map["XAUUSDm"], "WYCKOFF80_VPOC")
        self.assertEqual(enabled_map["EURUSDm"], "SWING_SWEEP_PAT2")
        self.assertEqual(enabled_map["BTCUSDm"], "H4_PAT_RETEST_MSS")

    def test_strictly_causal_ignores_forming_last_bar(self):
        # Signal sits on the last row (forming bar) -> must return None when assume_last_closed=False
        df_forming_signal = _make_liq20_buy_df(with_forming_tail=False)
        prof = AssetProfile(symbol="USTECm", timeframe="M5", strategy="LIQ20_SWEEP_MSS")
        self.assertIsNone(eval_liq20_sweep(prof, df_forming_signal, spread=0.1, assume_last_closed=False))
        # Once bar closes (a new forming tail arrives), signal fires
        df_closed_signal = _make_liq20_buy_df(with_forming_tail=True)
        sig = eval_liq20_sweep(prof, df_closed_signal, spread=0.1, assume_last_closed=False)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.side, "BUY")

    def test_prevday_asia_sweep_signal(self):
        df = _make_prevday_asia_buy_df()
        prof = AssetProfile(symbol="DE30m", timeframe="M5", strategy="PREVDAY_ASIA_SWEEP_MSS")
        sig = eval_prevday_asia_sweep(prof, df, spread=0.1)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.side, "BUY")
        self.assertGreater(sig.tp, sig.entry_price)
        self.assertLess(sig.sl, sig.entry_price)

    def test_wyckoff80_vpoc_signal(self):
        df = _make_wyckoff80_buy_df()
        prof = AssetProfile(symbol="XAUUSDm", timeframe="M30", strategy="WYCKOFF80_VPOC")
        sig = eval_wyckoff80_vpoc(prof, df, spread=0.1)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.side, "BUY")
        self.assertGreater(sig.tp, sig.entry_price)

    def test_h4_pat_retest_signal_and_expiry(self):
        df_h4, df_ltf = _make_h4_and_ltf_retest()
        sigs = detect_h4_pat_signals(df_h4)
        self.assertGreaterEqual(len(sigs), 1)
        self.assertEqual(sigs[-1]["pattern"], "H4_PAT2")
        prof = AssetProfile(symbol="BTCUSDm", timeframe="M15", strategy="H4_PAT_RETEST_MSS")
        sig = eval_h4_pat_retest(prof, df_ltf, spread=0.1, df_h4=df_h4)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.side, "BUY")

        # If price already ran > 1.2 * H4 ATR above zone_hi, zone must expire -> None
        df_exp = df_ltf.copy()
        df_exp.loc[df_exp.index[-2], "close"] = 130.0
        self.assertIsNone(eval_h4_pat_retest(prof, df_exp, spread=0.1, df_h4=df_h4))

    def test_swing_sweep_pat2_signal(self):
        df = _make_liq20_buy_df(with_forming_tail=True)
        prof = AssetProfile(symbol="EURUSDm", timeframe="H1", strategy="SWING_SWEEP_PAT2", sl_atr_mult=0.50, force_close_eod=False)
        sig = eval_swing_sweep_pat2(prof, df, spread=0.05)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.side, "BUY")

    def test_time_guardrails_thai_cutoff_and_force_close(self):
        prof_intra = AssetProfile(symbol="DE30m", timeframe="M5", strategy="PREVDAY_ASIA_SWEEP_MSS", session_start_th=13, session_end_th=2, force_close_eod=True)
        # 20:00 Thai (13:00 UTC) -> allowed
        t_ok = datetime(2026, 12, 11, 13, 0, tzinfo=timezone.utc)
        self.assertTrue(is_new_entry_time_allowed(prof_intra, t_ok)[0])
        self.assertFalse(is_in_force_close_window(t_ok))

        # 02:35 Thai (19:35 UTC) -> blocked (after 02:30 cutoff)
        t_late = datetime(2026, 12, 11, 19, 35, tzinfo=timezone.utc)
        ok, reason = is_new_entry_time_allowed(prof_intra, t_late)
        self.assertFalse(ok)
        self.assertEqual(reason, "after_0230_thai_cutoff")

        # 03:26 Thai (20:26 UTC) -> Force Close window active
        t_eod = datetime(2026, 12, 11, 20, 26, tzinfo=timezone.utc)
        self.assertTrue(is_in_force_close_window(t_eod))

        # Weekend check: non-weekend asset blocked, BTCUSDm allowed
        t_sat = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)  # Saturday 17:00 Thai
        self.assertFalse(is_new_entry_time_allowed(prof_intra, t_sat)[0])
        prof_btc = AssetProfile(symbol="BTCUSDm", timeframe="M15", strategy="H4_PAT_RETEST_MSS", weekend_enabled=True)
        self.assertTrue(is_new_entry_time_allowed(prof_btc, t_sat)[0])

    def test_lot_sizing_and_partial_auto_fallback(self):
        # Small $300 account where raw_lot (0.003) < volume_min with force_min_lot=True -> returns 0.01
        lot, risk_u, reason = calculate_lot_size(
            equity=300.0, risk_pct=1.0, risk_price=10.0, tick_size=0.01, tick_value=1.0,
            volume_min=0.01, volume_step=0.01, force_min_lot=True,
        )
        self.assertEqual(lot, 0.01)
        self.assertEqual(reason, "ok")

        # With max_risk_usd_cap=6.0, $10 risk must be skipped
        lot_cap, _, reason_cap = calculate_lot_size(
            equity=300.0, risk_pct=1.0, risk_price=10.0, tick_size=0.01, tick_value=1.0,
            volume_min=0.01, volume_step=0.01, force_min_lot=True, max_risk_usd_cap=6.0,
        )
        self.assertEqual(lot_cap, 0.0)
        self.assertIn("exceeds_cap", reason_cap)

        # Partial close: 0.01 lot cannot split -> auto-fallback returns 0.0
        self.assertEqual(compute_partial_close_volume(0.01, 0.5, volume_min=0.01, volume_step=0.01), 0.0)
        # 0.10 lot splits cleanly to 0.05
        self.assertEqual(compute_partial_close_volume(0.10, 0.5, volume_min=0.01, volume_step=0.01), 0.05)

    def test_be_gate_lock_partial_unlock_and_dry_run_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_bot_config(Path(tmp) / "cfg.json")
            cfg["enabled"] = True
            cfg["dry_run"] = True
            cfg["partial_close_pct"] = 0.5
            cfg["assets"] = [
                {
                    "symbol": "DE30m", "timeframe": "M5", "strategy": "LIQ20_SWEEP_MSS",
                    "enabled": True, "rr_target": 2.0, "sl_atr_mult": 0.35,
                    "session_start_th": 8, "session_end_th": 2, "force_close_eod": True,
                    "allow_be_runner_overnight": False, "weekend_enabled": True, "notes": "",
                },
                {
                    "symbol": "USOILm", "timeframe": "M15", "strategy": "LIQ20_SWEEP_MSS",
                    "enabled": True, "rr_target": 2.0, "sl_atr_mult": 0.35,
                    "session_start_th": 8, "session_end_th": 2, "force_close_eod": True,
                    "allow_be_runner_overnight": False, "weekend_enabled": True, "notes": "",
                },
            ]
            bot = BEGatedPortfolioBot(
                config=cfg,
                state_path=Path(tmp) / "state.json",
                trades_log_path=Path(tmp) / "trades.jsonl",
            )
            called_live = {"count": 0}
            def _fail_if_called(*_a, **_kw):
                called_live["count"] += 1
                raise AssertionError("live_executor must NEVER be called in DRY_RUN mode")

            df = _make_liq20_buy_df(with_forming_tail=True)
            spec_big = {"volume_min": 0.01, "volume_step": 0.01, "volume_max": 10.0, "tick_size": 0.1, "tick_value": 0.5, "digits": 2}
            t_run = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)  # 19:00 Thai

            md = {
                "DE30m": {"df": df, "bid": 102.6, "ask": 102.7, "spec": spec_big},
                "USOILm": {"df": df, "bid": 102.6, "ask": 102.7, "spec": spec_big},
            }
            res1 = bot.evaluate_and_execute(md, now_utc=t_run, live_executor=_fail_if_called)
            self.assertEqual(called_live["count"], 0)
            self.assertEqual(len(res1["opened"]), 1)
            self.assertEqual(res1["opened"][0]["symbol"], "DE30m")
            self.assertEqual(res1["be_gate"], "LOCKED")
            # USOILm must have been blocked by BE Gate
            self.assertTrue(any(s["symbol"] == "USOILm" and "be_gate_locked" in s["reason"] for s in res1["skipped"]))

            # Now move DE30m to +1.1R -> triggers Partial Close + BE -> UNLOCKS BE Gate -> USOILm opens!
            pos_de30 = bot.get_open_positions()[0]
            px_1r = pos_de30.entry_price + 1.1 * pos_de30.initial_risk_price
            md2 = {
                "DE30m": {"df": df, "bid": px_1r, "ask": px_1r + 0.1, "spec": spec_big},
                "USOILm": {"df": df, "bid": 102.6, "ask": 102.7, "spec": spec_big},
            }
            res2 = bot.evaluate_and_execute(md2, now_utc=t_run, live_executor=_fail_if_called)
            self.assertEqual(len(res2["opened"]), 1)
            self.assertEqual(res2["opened"][0]["symbol"], "USOILm")
            positions = {p.symbol: p for p in bot.get_open_positions()}
            self.assertTrue(positions["DE30m"].be_triggered)
            self.assertGreater(positions["DE30m"].sl, positions["DE30m"].entry_price)

    def test_eod_force_close_and_daily_loss_halt_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_bot_config(Path(tmp) / "cfg.json")
            cfg["enabled"] = True
            cfg["dry_run"] = True
            cfg["assets"] = [
                {
                    "symbol": "DE30m", "timeframe": "M5", "strategy": "LIQ20_SWEEP_MSS",
                    "enabled": True, "rr_target": 2.0, "sl_atr_mult": 0.35,
                    "session_start_th": 8, "session_end_th": 2, "force_close_eod": True,
                    "allow_be_runner_overnight": False, "weekend_enabled": True, "notes": "",
                },
            ]
            bot = BEGatedPortfolioBot(config=cfg, state_path=Path(tmp) / "state.json", trades_log_path=Path(tmp) / "trades.jsonl")
            df = _make_liq20_buy_df(with_forming_tail=True)
            spec = {"volume_min": 0.01, "volume_step": 0.01, "volume_max": 10.0, "tick_size": 0.1, "tick_value": 1.0, "digits": 2}
            t_open = datetime(2026, 12, 11, 13, 0, tzinfo=timezone.utc)  # 20:00 Thai
            bot.evaluate_and_execute({"DE30m": {"df": df, "bid": 102.6, "ask": 102.7, "spec": spec}}, now_utc=t_open)
            self.assertEqual(len(bot.get_open_positions()), 1)

            # At 03:26 Thai (20:26 UTC) -> EOD Force Close closes position (0% Swap)
            t_eod = datetime(2026, 12, 11, 20, 26, tzinfo=timezone.utc)
            res_eod = bot.evaluate_and_execute({"DE30m": {"df": df, "bid": 103.0, "ask": 103.1, "spec": spec}}, now_utc=t_eod)
            self.assertEqual(len(bot.get_open_positions()), 0)
            self.assertTrue(any("EOD_FORCE_CLOSE" in a for a in res_eod["actions"]))

            # Simulate -2.0R loss -> bot must halt for the rest of the day
            bot._register_realized_pnl(-2.5, -7.5, now_utc=t_open)
            res_halt = bot.evaluate_and_execute({"DE30m": {"df": df, "bid": 102.6, "ask": 102.7, "spec": spec}}, now_utc=t_open)
            self.assertEqual(res_halt["status"], "DAILY_HALTED")

            # Next Thai trading day (09:00 Thai = 02:00 UTC next day) -> resets daily halt
            t_next = datetime(2026, 12, 12, 2, 0, tzinfo=timezone.utc)
            bot.roll_day_if_needed(t_next)
            self.assertFalse(bot.check_daily_loss_halt())
            self.assertEqual(bot.state["daily_realized_r"], 0.0)


if __name__ == "__main__":
    unittest.main()
