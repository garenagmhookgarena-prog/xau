"""Telegram Signal Notifier for XAUUSD AI Suite.

Formats AI Demand/Supply zones into structured BUY LIMIT / SELL LIMIT signals
with Entry, SL, TP1, TP2, Score/Grade, Market Structure, Liquidity Wall, and
AI Verdict, and dispatches them via Telegram Bot API with deduplication.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import OUTPUT_DIR, SYMBOL, setup_logger

log = setup_logger("mza.telegram")
TG_CONFIG_PATH = OUTPUT_DIR / "telegram_config.json"
TG_SENT_STATE_PATH = OUTPUT_DIR / "telegram_sent_state.json"

DEFAULT_TG_CONFIG: dict[str, Any] = {
    "enabled": False,
    "bot_token": "",
    "chat_id": "",
    "min_score": 72.0,
    "use_atr": True,
    "atr_sl_mult": 0.5,
    "atr_tp1_mult": 1.5,
    "atr_tp2_mult": 2.5,
    "sl_buffer": 2.0,
    "rr_tp1": 1.5,
    "rr_tp2": 2.5,
    "include_summary": True,
}


def load_telegram_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_TG_CONFIG)
    if TG_CONFIG_PATH.exists():
        try:
            raw = json.loads(TG_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception as exc:
            log.warning("Failed to load telegram_config.json: %s", exc)
    return cfg


def save_telegram_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
    cfg = load_telegram_config()
    for k in DEFAULT_TG_CONFIG:
        if k in new_cfg:
            cfg[k] = new_cfg[k]
    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["bot_token"] = str(cfg.get("bot_token", "")).strip()
    cfg["chat_id"] = str(cfg.get("chat_id", "")).strip()
    cfg["min_score"] = float(cfg.get("min_score", 72.0))
    cfg["use_atr"] = bool(cfg.get("use_atr", True))
    cfg["atr_sl_mult"] = max(0.1, float(cfg.get("atr_sl_mult", 0.5)))
    cfg["atr_tp1_mult"] = max(0.5, float(cfg.get("atr_tp1_mult", 1.5)))
    cfg["atr_tp2_mult"] = max(1.0, float(cfg.get("atr_tp2_mult", 2.5)))
    cfg["sl_buffer"] = max(0.2, float(cfg.get("sl_buffer", 2.0)))
    cfg["rr_tp1"] = max(0.5, float(cfg.get("rr_tp1", 1.5)))
    cfg["rr_tp2"] = max(1.0, float(cfg.get("rr_tp2", 2.5)))
    cfg["include_summary"] = bool(cfg.get("include_summary", True))
    TG_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    TG_CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


def _load_sent_keys() -> dict[str, float]:
    if TG_SENT_STATE_PATH.exists():
        try:
            data = json.loads(TG_SENT_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): float(v) for k, v in data.items()}
        except Exception:
            pass
    return {}


def _save_sent_keys(keys: dict[str, float]) -> None:
    # Keep only recent 200 keys
    items = sorted(keys.items(), key=lambda kv: kv[1], reverse=True)[:200]
    TG_SENT_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TG_SENT_STATE_PATH.write_text(json.dumps(dict(items), indent=2), encoding="utf-8")


def build_limit_signal(zone: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Compute BUY LIMIT / SELL LIMIT levels using ATR-based SL & TP."""
    ztype = str(zone.get("type", "DEMAND")).upper()
    zlo = float(zone.get("low", 0.0))
    zhi = float(zone.get("high", 0.0))
    atr = float(zone.get("atr") or 0.0)
    use_atr = bool(cfg.get("use_atr", True)) and atr > 0.0

    if use_atr:
        sl_mult = float(cfg.get("atr_sl_mult", 0.5))
        tp1_mult = float(cfg.get("atr_tp1_mult", 1.5))
        tp2_mult = float(cfg.get("atr_tp2_mult", 2.5))
        sl_buf = atr * sl_mult
        if ztype == "DEMAND":
            order_type = "BUY LIMIT"
            entry = round(zhi, 2)
            sl = round(zlo - sl_buf, 2)
            risk = max(entry - sl, 0.5)
            tp1 = round(entry + atr * tp1_mult, 2)
            tp2 = round(entry + atr * tp2_mult, 2)
        else:
            order_type = "SELL LIMIT"
            entry = round(zlo, 2)
            sl = round(zhi + sl_buf, 2)
            risk = max(sl - entry, 0.5)
            tp1 = round(entry - atr * tp1_mult, 2)
            tp2 = round(entry - atr * tp2_mult, 2)
        rr1 = round(abs(tp1 - entry) / risk, 2)
        rr2 = round(abs(tp2 - entry) / risk, 2)
        mode_note = f"ATR={atr:.2f} | SL={sl_mult}x | TP={tp1_mult}x/{tp2_mult}x"
    else:
        buf = float(cfg.get("sl_buffer", 2.0))
        rr1 = float(cfg.get("rr_tp1", 1.5))
        rr2 = float(cfg.get("rr_tp2", 2.5))
        if ztype == "DEMAND":
            order_type = "BUY LIMIT"
            entry = round(zhi, 2)
            sl = round(zlo - buf, 2)
            risk = max(entry - sl, 1.0)
            tp1 = round(entry + risk * rr1, 2)
            tp2 = round(entry + risk * rr2, 2)
        else:
            order_type = "SELL LIMIT"
            entry = round(zlo, 2)
            sl = round(zhi + buf, 2)
            risk = max(sl - entry, 1.0)
            tp1 = round(entry - risk * rr1, 2)
            tp2 = round(entry - risk * rr2, 2)
        mode_note = f"Fixed Buf={buf:.1f}$"

    return {
        "order_type": order_type,
        "entry": entry,
        "zone_low": round(zlo, 2),
        "zone_high": round(zhi, 2),
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "risk_pts": round(risk, 2),
        "rr1": rr1,
        "rr2": rr2,
        "atr": round(atr, 2),
        "mode_note": mode_note,
    }


def _zone_key(zone: dict[str, Any]) -> str:
    return f"{zone.get('type')}|{zone.get('timeframe')}|{round(float(zone.get('low', 0.0)), 1)}|{round(float(zone.get('high', 0.0)), 1)}"


def format_signal_message(res: dict[str, Any], zones: list[dict[str, Any]], cfg: dict[str, Any]) -> str:
    symbol = res.get("symbol") or SYMBOL
    last_close = float(res.get("last_close") or 0.0)
    ms = res.get("market_structure") or "-"
    llm = res.get("llm_analysis") or {}
    llm_bias = llm.get("bias") or "-"
    llm_sum = (llm.get("summary") or "").strip()
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        f"<b>📊 {symbol} AI SIGNAL ALERT</b>",
        f"🕒 <code>{now_str}</code> | Price: <b>{last_close:.2f}</b>",
        f"🧭 Structure: <code>{ms}</code> | AI Bias: <b>{llm_bias}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]

    for z in zones:
        sig = build_limit_signal(z, cfg)
        icon = "🟢" if sig["order_type"] == "BUY LIMIT" else "🔴"
        lock_tag = " 🔒" if z.get("locked") else ""
        ev = ", ".join((z.get("evidence") or [])[:5])
        verdict = z.get("llm_verdict") or ""
        note = z.get("llm_note") or ""
        lines.append(
            f"{icon} <b>{sig['order_type']}</b> [{z.get('timeframe')}] "
            f"<b>Grade {z.get('grade', '-')}</b> ({float(z.get('score', 0)):.1f}){lock_tag}"
        )
        lines.append(f"• Entry Limit: <b>{sig['entry']:.2f}</b> (Zone {sig['zone_low']:.2f}–{sig['zone_high']:.2f})")
        lines.append(f"• SL: <code>{sig['sl']:.2f}</code> (Risk {sig['risk_pts']:.2f}$ | {sig['mode_note']})")
        lines.append(f"• TP1 (1:{sig['rr1']}): <code>{sig['tp1']:.2f}</code> | TP2 (1:{sig['rr2']}): <code>{sig['tp2']:.2f}</code>")
        lines.append(f"• Status: <code>{z.get('status', '-')}</code> | Tags: <i>{ev or '-'}</i>")
        if verdict or note:
            lines.append(f"• AI: <b>{verdict}</b> {note}".strip())
        lines.append("")

    if cfg.get("include_summary", True) and llm_sum:
        lines.append("━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"🤖 <b>AI Summary:</b> {llm_sum[:320]}")

    return "\n".join(lines).strip()


def send_telegram_text(bot_token: str, chat_id: str, html_text: str, timeout: int = 10) -> tuple[bool, str]:
    if not bot_token or not chat_id:
        return False, "กรุณากรอก Bot Token และ Chat ID ก่อน"
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": html_text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
            if body.get("ok"):
                return True, "ส่งซิกแนลเข้า Telegram สำเร็จ"
            return False, str(body.get("description", "Telegram API error"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(exc)
        return False, f"HTTP {exc.code}: {err_body[:180]}"
    except Exception as exc:
        return False, str(exc)


def dispatch_telegram_signals(res: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Send qualified BUY LIMIT / SELL LIMIT zone signals to Telegram."""
    cfg = load_telegram_config()
    if (not force) and (not cfg.get("enabled")):
        return {"ok": False, "skipped": True, "reason": "disabled", "sent_count": 0}
    if not cfg.get("bot_token") or not cfg.get("chat_id"):
        return {"ok": False, "skipped": True, "reason": "missing_credentials", "sent_count": 0}

    min_sc = float(cfg.get("min_score", 72.0))
    all_zones = list(res.get("zones") or [])
    qualified = [z for z in all_zones if float(z.get("score", 0.0)) >= min_sc]
    if not qualified and force and all_zones:
        qualified = all_zones[:4]
    if not qualified:
        return {"ok": False, "skipped": True, "reason": "no_qualified_zones", "sent_count": 0}

    sent_keys = _load_sent_keys()
    now_ts = datetime.now(timezone.utc).timestamp()
    if force:
        to_send = qualified[:6]
    else:
        to_send = [z for z in qualified if _zone_key(z) not in sent_keys][:6]
        if not to_send:
            return {"ok": True, "skipped": True, "reason": "already_sent", "sent_count": 0}

    msg = format_signal_message(res, to_send, cfg)
    ok, detail = send_telegram_text(cfg["bot_token"], cfg["chat_id"], msg)
    if ok:
        for z in to_send:
            sent_keys[_zone_key(z)] = now_ts
        _save_sent_keys(sent_keys)
        log.info("Telegram dispatched %d limit signals to chat %s", len(to_send), cfg["chat_id"])
        return {"ok": True, "skipped": False, "message": detail, "sent_count": len(to_send)}
    log.warning("Telegram send failed: %s", detail)
    return {"ok": False, "skipped": False, "error": detail, "sent_count": 0}
