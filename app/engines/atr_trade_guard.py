"""ATR Auto-Breakeven & Chandelier ATR Trailing Stop Guard for MT5 Positions.

Runs in the background (when toggled ON by the user in the dashboard) to:
1. Auto-Breakeven: move SL to entry + spread buffer once profit >= be_trigger_mult * ATR.
2. ATR Trailing (Chandelier): ratchet SL to (peak_since_entry - trail_dist_mult * ATR)
   monotonically in the profitable direction — never moving SL backwards.
"""
from __future__ import annotations

import json
from typing import Any

import MetaTrader5 as mt5
import pandas as pd

from config import OUTPUT_DIR, SYMBOL, setup_logger
from engines.mt5_trader import modify_position_or_order
from engines.order_flow import compute_atr

log = setup_logger("mza.atr_guard")
ATR_GUARD_CFG_PATH = OUTPUT_DIR / "atr_guard_config.json"

DEFAULT_ATR_GUARD_CONFIG: dict[str, Any] = {
    "auto_be": False,
    "atr_trail": False,
    "atr_tf": "M15",
    "be_rr_trigger": 1.5,
    "half_be_trigger_mult": 0.0,
    "be_trigger_mult": 1.5,
    "be_lock_mult": 0.08,
    "trail_activate_mult": 2.0,
    "trail_dist_mult": 2.0,
}

_TF_MAP = {
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
}

# In-memory peak/trough & initial risk tracker keyed by position ticket
_PEAK_TRACKER: dict[int, float] = {}
_INIT_RISK_TRACKER: dict[int, float] = {}


def load_atr_guard_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_ATR_GUARD_CONFIG)
    if ATR_GUARD_CFG_PATH.exists():
        try:
            raw = json.loads(ATR_GUARD_CFG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception as exc:
            log.warning("Failed to read atr_guard_config.json: %s", exc)
    return cfg


def save_atr_guard_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
    cfg = load_atr_guard_config()
    for k in DEFAULT_ATR_GUARD_CONFIG:
        if k in new_cfg:
            cfg[k] = new_cfg[k]
    cfg["auto_be"] = bool(cfg.get("auto_be", False))
    cfg["atr_trail"] = bool(cfg.get("atr_trail", False))
    tf = str(cfg.get("atr_tf", "M15")).upper()
    cfg["atr_tf"] = tf if tf in _TF_MAP else "M15"
    cfg["be_rr_trigger"] = max(0.5, float(cfg.get("be_rr_trigger", 1.5)))
    cfg["half_be_trigger_mult"] = max(0.0, float(cfg.get("half_be_trigger_mult", 0.0)))
    cfg["be_trigger_mult"] = max(0.5, float(cfg.get("be_trigger_mult", 1.5)))
    cfg["be_lock_mult"] = max(0.0, float(cfg.get("be_lock_mult", 0.08)))
    cfg["trail_activate_mult"] = max(0.8, float(cfg.get("trail_activate_mult", 1.8)))
    cfg["trail_dist_mult"] = max(0.5, float(cfg.get("trail_dist_mult", 2.0)))
    ATR_GUARD_CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    ATR_GUARD_CFG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def compute_guarded_sl(
    side: str,
    entry_price: float,
    current_sl: float,
    bid: float,
    ask: float,
    peak_price: float,
    atr: float,
    auto_be: bool,
    atr_trail: bool,
    initial_risk: float = 0.0,
    be_rr_trigger: float = 1.5,
    half_be_trigger_mult: float = 0.0,
    be_trigger_mult: float = 1.5,
    be_lock_mult: float = 0.08,
    trail_activate_mult: float = 2.0,
    trail_dist_mult: float = 2.0,
    min_stop_dist: float = 0.30,
    min_step: float = 0.15,
    digits: int = 3,
) -> float | None:
    """Compute a strictly improving SL:
    - Auto-BE triggers when profit >= be_rr_trigger (1.5) * initial_risk (or 1.5x ATR if no SL).
    - Chandelier ATR Trail ratchets SL to peak - 2.0x ATR monotonically.
    """
    if (not auto_be and not atr_trail) or atr <= 0.0:
        return None

    s = side.upper().strip()
    spread = max(0.0, float(ask) - float(bid))
    be_pad = max(be_lock_mult * atr, spread + 0.15)
    # Effective initial risk: use passed initial_risk, else current SL distance if on losing side
    eff_risk = float(initial_risk)
    if eff_risk <= 0.0 and current_sl > 0.0:
        if s == "BUY" and current_sl < entry_price:
            eff_risk = entry_price - current_sl
        elif s == "SELL" and current_sl > entry_price:
            eff_risk = current_sl - entry_price
    be_needed = (be_rr_trigger * eff_risk) if eff_risk > 0.0 else (be_trigger_mult * atr)

    if s == "BUY":
        profit_dist = bid - entry_price
        peak = max(peak_price, bid, entry_price)
        cand_sl: float | None = None

        if auto_be:
            if profit_dist >= be_needed:
                cand_sl = entry_price + be_pad
            elif half_be_trigger_mult > 0 and profit_dist >= half_be_trigger_mult * atr and current_sl > 0.0 and current_sl < entry_price:
                half_sl = entry_price - 0.5 * (entry_price - current_sl)
                cand_sl = half_sl

        if atr_trail and (peak - entry_price) >= max(be_needed, trail_activate_mult * atr):
            tr_sl = peak - trail_dist_mult * atr
            if tr_sl >= entry_price:
                cand_sl = tr_sl if cand_sl is None else max(cand_sl, tr_sl)

        if cand_sl is None:
            return None
        if cand_sl > bid - min_stop_dist:
            return None
        if current_sl > 0.0 and cand_sl < current_sl + min_step:
            return None
        return round(cand_sl, digits)

    if s == "SELL":
        profit_dist = entry_price - ask
        init_trough = peak_price if peak_price > 0.0 else ask
        trough = min(init_trough, ask, entry_price)
        cand_sl = None

        if auto_be:
            if profit_dist >= be_needed:
                cand_sl = entry_price - be_pad
            elif half_be_trigger_mult > 0 and profit_dist >= half_be_trigger_mult * atr and current_sl > entry_price:
                half_sl = entry_price + 0.5 * (current_sl - entry_price)
                cand_sl = half_sl

        if atr_trail and (entry_price - trough) >= max(be_needed, trail_activate_mult * atr):
            tr_sl = trough + trail_dist_mult * atr
            if tr_sl <= entry_price:
                cand_sl = tr_sl if cand_sl is None else min(cand_sl, tr_sl)

        if cand_sl is None:
            return None
        if cand_sl < ask + min_stop_dist:
            return None
        if current_sl > 0.0 and cand_sl > current_sl - min_step:
            return None
        return round(cand_sl, digits)

    return None


def _fetch_live_atr(symbol: str, tf_name: str) -> float:
    tf_code = _TF_MAP.get(tf_name, mt5.TIMEFRAME_M15)
    rates = mt5.copy_rates_from_pos(symbol, tf_code, 1, 60)
    if rates is None or len(rates) < 16:
        return 0.0
    df = pd.DataFrame(rates)
    atr_arr = compute_atr(df, 14)
    return float(atr_arr[-1]) if len(atr_arr) else 0.0


def run_atr_guard_step(symbol: str = SYMBOL) -> dict[str, Any]:
    """Check open MT5 positions and apply Auto-BE / ATR Trailing SL updates."""
    cfg = load_atr_guard_config()
    if not cfg.get("auto_be") and not cfg.get("atr_trail"):
        return {"ok": True, "active": False, "modified": 0}

    if not mt5.initialize():
        return {"ok": False, "error": "MT5 init failed", "modified": 0}

    positions = mt5.positions_get(symbol=symbol) or []
    active_tickets = {int(p.ticket) for p in positions}
    for old_t in list(_PEAK_TRACKER.keys()):
        if old_t not in active_tickets:
            _PEAK_TRACKER.pop(old_t, None)
            _INIT_RISK_TRACKER.pop(old_t, None)

    if not positions:
        return {"ok": True, "active": True, "modified": 0, "positions": 0}

    tick = mt5.symbol_info_tick(symbol)
    sym_info = mt5.symbol_info(symbol)
    if tick is None or sym_info is None:
        return {"ok": False, "error": "No tick/symbol_info", "modified": 0}

    atr = _fetch_live_atr(symbol, cfg["atr_tf"])
    if atr <= 0.0:
        return {"ok": False, "error": "ATR unavailable", "modified": 0}

    digits = int(sym_info.digits)
    point = float(getattr(sym_info, "point", 0.01) or 0.01)
    stops_lvl = int(getattr(sym_info, "trade_stops_level", 0) or 0) * point
    min_stop_dist = max(0.25, stops_lvl + 0.10)

    # Fetch recent M1 bars once to reconstruct true high/low since entry
    m1_rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M1, 0, 240)
    m1_df = pd.DataFrame(m1_rates) if (m1_rates is not None and len(m1_rates) > 0) else None

    modified_count = 0
    actions: list[dict[str, Any]] = []
    for p in positions:
        ticket = int(p.ticket)
        is_buy = (p.type == mt5.POSITION_TYPE_BUY)
        side = "BUY" if is_buy else "SELL"
        entry = float(p.price_open)
        cur_sl = float(p.sl)
        cur_tp = float(p.tp)
        pos_time = int(getattr(p, "time", 0) or 0)

        prev_ext = _PEAK_TRACKER.get(ticket, tick.bid if is_buy else tick.ask)
        if m1_df is not None and pos_time > 0:
            sub = m1_df[m1_df["time"] >= (pos_time - 60)]
            if not sub.empty:
                bar_ext = float(sub["high"].max()) if is_buy else float(sub["low"].min())
                prev_ext = max(prev_ext, bar_ext) if is_buy else min(prev_ext, bar_ext)

        ext = max(prev_ext, float(tick.bid)) if is_buy else min(prev_ext, float(tick.ask))
        _PEAK_TRACKER[ticket] = ext

        if ticket not in _INIT_RISK_TRACKER and cur_sl > 0.0:
            if is_buy and cur_sl < entry:
                _INIT_RISK_TRACKER[ticket] = entry - cur_sl
            elif (not is_buy) and cur_sl > entry:
                _INIT_RISK_TRACKER[ticket] = cur_sl - entry
        init_risk = _INIT_RISK_TRACKER.get(ticket, 0.0)

        new_sl = compute_guarded_sl(
            side=side,
            entry_price=entry,
            current_sl=cur_sl,
            bid=float(tick.bid),
            ask=float(tick.ask),
            peak_price=ext,
            atr=atr,
            auto_be=bool(cfg["auto_be"]),
            atr_trail=bool(cfg["atr_trail"]),
            initial_risk=init_risk,
            be_rr_trigger=float(cfg.get("be_rr_trigger", 1.5)),
            half_be_trigger_mult=float(cfg.get("half_be_trigger_mult", 0.0)),
            be_trigger_mult=float(cfg["be_trigger_mult"]),
            be_lock_mult=float(cfg["be_lock_mult"]),
            trail_activate_mult=float(cfg["trail_activate_mult"]),
            trail_dist_mult=float(cfg["trail_dist_mult"]),
            min_stop_dist=min_stop_dist,
            digits=digits,
        )
        if new_sl is not None:
            mod_res = modify_position_or_order(
                symbol=symbol,
                ticket=ticket,
                is_order=False,
                sl=new_sl,
                tp=cur_tp if cur_tp > 0 else None,
            )
            if mod_res.get("ok"):
                modified_count += 1
                actions.append({"ticket": ticket, "side": side, "old_sl": cur_sl, "new_sl": new_sl})
                log.info(
                    "ATR Guard updated #%d (%s): SL %.3f -> %.3f (ATR[%s]=%.2f)",
                    ticket, side, cur_sl, new_sl, cfg["atr_tf"], atr,
                )

    return {
        "ok": True,
        "active": True,
        "atr_tf": cfg["atr_tf"],
        "atr": round(atr, 2),
        "modified": modified_count,
        "actions": actions,
    }
