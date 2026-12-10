"""Manual MT5 Order Execution Helper (User-Initiated Only).
Supports Market BUY / SELL and Pending BUY LIMIT / SELL LIMIT on MT5.
AI/Zone engine remains strictly Zone-Only and never calls this module.
"""
from __future__ import annotations

from typing import Any

import MetaTrader5 as mt5


def _detect_filling_mode(symbol_info: Any) -> int:
    fm = int(getattr(symbol_info, "filling_mode", 0))
    if fm & 2:  # SYMBOL_FILLING_IOC
        return mt5.ORDER_FILLING_IOC
    if fm & 1:  # SYMBOL_FILLING_FOK
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_RETURN


def build_order_request(
    symbol: str,
    side: str,
    volume: float,
    ask: float,
    bid: float,
    digits: int = 3,
    limit_price: float | None = None,
    sl: float | None = None,
    tp: float | None = None,
    filling_mode: int = mt5.ORDER_FILLING_IOC,
    magic: int = 882026,
) -> dict[str, Any]:
    """Build a valid MT5 order_send request dict for BUY, SELL, BUY_LIMIT, SELL_LIMIT."""
    s = side.upper().strip()
    vol = round(max(float(volume), 0.01), 2)

    if s == "BUY":
        req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": vol,
            "type": mt5.ORDER_TYPE_BUY,
            "price": round(float(ask), digits),
            "deviation": 30,
            "magic": magic,
            "comment": "MZA Manual BUY",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling_mode,
        }
    elif s == "SELL":
        req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": vol,
            "type": mt5.ORDER_TYPE_SELL,
            "price": round(float(bid), digits),
            "deviation": 30,
            "magic": magic,
            "comment": "MZA Manual SELL",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling_mode,
        }
    elif s == "BUY_LIMIT":
        if limit_price is None or float(limit_price) <= 0:
            raise ValueError("BUY_LIMIT requires a valid limit_price")
        req = {
            "action": mt5.TRADE_ACTION_PENDING,
            "symbol": symbol,
            "volume": vol,
            "type": mt5.ORDER_TYPE_BUY_LIMIT,
            "price": round(float(limit_price), digits),
            "magic": magic,
            "comment": "MZA Manual BUY_LIMIT",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_RETURN,
        }
    elif s == "SELL_LIMIT":
        if limit_price is None or float(limit_price) <= 0:
            raise ValueError("SELL_LIMIT requires a valid limit_price")
        req = {
            "action": mt5.TRADE_ACTION_PENDING,
            "symbol": symbol,
            "volume": vol,
            "type": mt5.ORDER_TYPE_SELL_LIMIT,
            "price": round(float(limit_price), digits),
            "magic": magic,
            "comment": "MZA Manual SELL_LIMIT",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_RETURN,
        }
    else:
        raise ValueError(f"Unsupported order side: {side}")

    if sl is not None and float(sl) > 0:
        req["sl"] = round(float(sl), digits)
    if tp is not None and float(tp) > 0:
        req["tp"] = round(float(tp), digits)
    return req


def get_account_and_orders(symbol: str) -> dict[str, Any]:
    if not mt5.initialize():
        return {"ok": False, "error": f"MT5 init failed: {mt5.last_error()}"}

    acc = mt5.account_info()
    term = mt5.terminal_info()
    tick = mt5.symbol_info_tick(symbol)
    pos_list = mt5.positions_get(symbol=symbol) or []
    ord_list = mt5.orders_get(symbol=symbol) or []

    positions = [
        {
            "ticket": int(p.ticket),
            "type": "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL",
            "volume": float(p.volume),
            "price_open": float(p.price_open),
            "price_current": float(getattr(p, "price_current", p.price_open)),
            "sl": float(p.sl),
            "tp": float(p.tp),
            "profit": round(float(p.profit), 2),
            "swap": round(float(getattr(p, "swap", 0.0)), 2),
        }
        for p in pos_list
    ]
    orders = [
        {
            "ticket": int(o.ticket),
            "type": (
                "BUY_LIMIT" if o.type == mt5.ORDER_TYPE_BUY_LIMIT else
                "SELL_LIMIT" if o.type == mt5.ORDER_TYPE_SELL_LIMIT else str(o.type)
            ),
            "volume": float(o.volume_current),
            "price_open": float(o.price_open),
            "sl": float(o.sl),
            "tp": float(o.tp),
        }
        for o in ord_list
    ]
    return {
        "ok": True,
        "algo_enabled": bool(getattr(term, "trade_allowed", False)) if term else False,
        "balance": round(float(acc.balance), 2) if acc else 0.0,
        "equity": round(float(acc.equity), 2) if acc else 0.0,
        "profit": round(float(acc.profit), 2) if acc else 0.0,
        "bid": float(tick.bid) if tick else 0.0,
        "ask": float(tick.ask) if tick else 0.0,
        "positions": positions,
        "orders": orders,
    }


def send_manual_order(
    symbol: str,
    side: str,
    volume: float,
    limit_price: float | None = None,
    sl: float | None = None,
    tp: float | None = None,
) -> dict[str, Any]:
    if not mt5.initialize():
        return {"ok": False, "error": f"MT5 init failed: {mt5.last_error()}"}
    term = mt5.terminal_info()
    if term and not getattr(term, "trade_allowed", False):
        return {"ok": False, "error": "กรุณาเปิดปุ่ม Algo Trading ใน MT5 ก่อนส่งคำสั่ง"}

    sym_info = mt5.symbol_info(symbol)
    if sym_info is None:
        return {"ok": False, "error": f"Symbol {symbol} not found"}
    if not sym_info.visible:
        mt5.symbol_select(symbol, True)

    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return {"ok": False, "error": f"No live tick for {symbol}"}

    req = build_order_request(
        symbol=symbol,
        side=side,
        volume=volume,
        ask=tick.ask,
        bid=tick.bid,
        digits=int(sym_info.digits),
        limit_price=limit_price,
        sl=sl,
        tp=tp,
        filling_mode=_detect_filling_mode(sym_info),
    )
    res = mt5.order_send(req)
    if res is None:
        return {"ok": False, "error": f"order_send returned None: {mt5.last_error()}"}
    ok = res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED)
    return {
        "ok": ok,
        "retcode": int(res.retcode),
        "order": int(res.order),
        "comment": str(res.comment),
        "price": float(res.price or req["price"]),
    }


def close_or_cancel(symbol: str, ticket: int, is_order: bool = False, close_volume: float | None = None) -> dict[str, Any]:
    if not mt5.initialize():
        return {"ok": False, "error": f"MT5 init failed: {mt5.last_error()}"}

    if is_order:
        req = {"action": mt5.TRADE_ACTION_REMOVE, "order": int(ticket)}
        res = mt5.order_send(req)
        if res is None:
            return {"ok": False, "error": f"Cancel failed: {mt5.last_error()}"}
        return {"ok": res.retcode == mt5.TRADE_RETCODE_DONE, "retcode": int(res.retcode), "comment": str(res.comment)}

    pos_list = mt5.positions_get(ticket=int(ticket))
    if not pos_list:
        return {"ok": False, "error": f"Position {ticket} not found"}
    pos = pos_list[0]
    tick = mt5.symbol_info_tick(symbol)
    sym_info = mt5.symbol_info(symbol)
    close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
    price = tick.bid if close_type == mt5.ORDER_TYPE_SELL else tick.ask
    vol_to_close = float(pos.volume)
    if close_volume is not None and float(close_volume) > 0:
        vol_to_close = round(min(float(pos.volume), max(0.01, float(close_volume))), 2)
    req = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": vol_to_close,
        "type": close_type,
        "position": int(pos.ticket),
        "price": float(price),
        "deviation": 30,
        "magic": 882026,
        "comment": "MZA Partial Close" if vol_to_close < float(pos.volume) else "MZA Manual Close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": _detect_filling_mode(sym_info) if sym_info else mt5.ORDER_FILLING_IOC,
    }
    res = mt5.order_send(req)
    if res is None:
        return {"ok": False, "error": f"Close failed: {mt5.last_error()}"}
    return {"ok": res.retcode == mt5.TRADE_RETCODE_DONE, "retcode": int(res.retcode), "comment": str(res.comment)}


def build_modify_request(
    symbol: str,
    ticket: int,
    is_order: bool = False,
    price: float | None = None,
    sl: float | None = None,
    tp: float | None = None,
    digits: int = 3,
) -> dict[str, Any]:
    """Build MT5 modify request for position SL/TP or pending order price/SL/TP."""
    if is_order:
        if price is None or float(price) <= 0:
            raise ValueError("Pending order modify requires price")
        req: dict[str, Any] = {
            "action": mt5.TRADE_ACTION_MODIFY,
            "order": int(ticket),
            "price": round(float(price), digits),
            "type_time": mt5.ORDER_TIME_GTC,
        }
        if sl is not None and float(sl) > 0:
            req["sl"] = round(float(sl), digits)
        if tp is not None and float(tp) > 0:
            req["tp"] = round(float(tp), digits)
        return req

    req = {
        "action": mt5.TRADE_ACTION_SLTP,
        "symbol": symbol,
        "position": int(ticket),
        "sl": round(float(sl), digits) if sl and float(sl) > 0 else 0.0,
        "tp": round(float(tp), digits) if tp and float(tp) > 0 else 0.0,
    }
    return req


def modify_position_or_order(
    symbol: str,
    ticket: int,
    is_order: bool = False,
    price: float | None = None,
    sl: float | None = None,
    tp: float | None = None,
) -> dict[str, Any]:
    if not mt5.initialize():
        return {"ok": False, "error": f"MT5 init failed: {mt5.last_error()}"}
    term = mt5.terminal_info()
    if term and not getattr(term, "trade_allowed", False):
        return {"ok": False, "error": "กรุณาเปิดปุ่ม Algo Trading ใน MT5 ก่อนแก้ไขคำสั่ง"}
    sym_info = mt5.symbol_info(symbol)
    digits = int(sym_info.digits) if sym_info else 3
    req = build_modify_request(symbol, ticket, is_order=is_order, price=price, sl=sl, tp=tp, digits=digits)
    res = mt5.order_send(req)
    if res is None:
        return {"ok": False, "error": f"Modify failed: {mt5.last_error()}"}
    return {"ok": res.retcode == mt5.TRADE_RETCODE_DONE, "retcode": int(res.retcode), "comment": str(res.comment)}


def build_split_exit_plan(
    side: str,
    total_volume: float,
    entry_price: float,
    atr: float,
    sl_price: float,
    trail_mode: str = "EMA20_TRAIL",
    digits: int = 3,
) -> dict[str, Any]:
    """Compute 2-stage split exit legs (50% TP1 +2xATR, 50% BE + Trail/+4xATR)."""
    s = side.upper().strip()
    is_buy = s in ("BUY", "BUY_LIMIT", "DEMAND")
    a = max(float(atr), 0.1)
    half_vol = round(max(float(total_volume) * 0.5, 0.01), 2)
    rem_vol = round(max(float(total_volume) - half_vol, 0.01), 2)
    tp1 = round(entry_price + 2.0 * a if is_buy else entry_price - 2.0 * a, digits)
    tp2 = round(entry_price + 4.0 * a if is_buy else entry_price - 4.0 * a, digits)
    return {
        "side": "BUY" if is_buy else "SELL",
        "leg1_volume": half_vol,
        "leg1_tp": tp1,
        "leg2_volume": rem_vol,
        "leg2_tp_target": tp2,
        "leg2_be_trigger": tp1,
        "sl": round(float(sl_price), digits),
        "trail_mode": trail_mode,
    }
