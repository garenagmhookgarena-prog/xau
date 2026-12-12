"""Email / iCloud Mail SMTP Alert Notifier for XAUUSD AI Suite.

Supports:
- iCloud Mail (smtp.mail.me.com:587, STARTTLS + Apple App-Specific Password)
- Gmail (smtp.gmail.com:587, STARTTLS + Google App Password)
- Custom SMTP servers

Config is saved under OUTPUT_DIR/email_alert_config.json (gitignored).
"""
from __future__ import annotations

import json
import smtplib
import ssl
import threading
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

from config import OUTPUT_DIR, setup_logger

log = setup_logger("mza.email_notify")

EMAIL_CONFIG_PATH = OUTPUT_DIR / "email_alert_config.json"

SMTP_PRESETS: dict[str, dict[str, Any]] = {
    "icloud": {"host": "smtp.mail.me.com", "port": 587, "use_tls": True},
    "gmail": {"host": "smtp.gmail.com", "port": 587, "use_tls": True},
    "custom": {"host": "", "port": 587, "use_tls": True},
}

DEFAULT_EMAIL_CONFIG: dict[str, Any] = {
    "enabled": False,
    "provider": "icloud",
    "smtp_host": "smtp.mail.me.com",
    "smtp_port": 587,
    "use_tls": True,
    "username": "",
    "app_password": "",
    "to_email": "",
}

_LOCK = threading.Lock()


def load_email_config(mask_password: bool = False) -> dict[str, Any]:
    cfg = dict(DEFAULT_EMAIL_CONFIG)
    if EMAIL_CONFIG_PATH.exists():
        try:
            raw = json.loads(EMAIL_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception as exc:
            log.warning("Failed to load email_alert_config.json: %s", exc)
    cfg["enabled"] = bool(cfg.get("enabled", False))
    cfg["provider"] = str(cfg.get("provider", "icloud")).lower()
    cfg["smtp_port"] = int(cfg.get("smtp_port", 587) or 587)
    cfg["use_tls"] = bool(cfg.get("use_tls", True))
    cfg["has_password"] = bool(str(cfg.get("app_password", "")).strip())
    if mask_password:
        cfg["app_password"] = "••••••••" if cfg["has_password"] else ""
    return cfg


def save_email_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cfg = load_email_config(mask_password=False)
        if "enabled" in new_cfg:
            cfg["enabled"] = bool(new_cfg["enabled"])
        if "provider" in new_cfg:
            prov = str(new_cfg["provider"]).strip().lower()
            cfg["provider"] = prov if prov in SMTP_PRESETS else "custom"
            if prov in ("icloud", "gmail"):
                cfg["smtp_host"] = SMTP_PRESETS[prov]["host"]
                cfg["smtp_port"] = SMTP_PRESETS[prov]["port"]
                cfg["use_tls"] = SMTP_PRESETS[prov]["use_tls"]
        if "smtp_host" in new_cfg and str(new_cfg["smtp_host"]).strip():
            cfg["smtp_host"] = str(new_cfg["smtp_host"]).strip()
        if "smtp_port" in new_cfg:
            try:
                cfg["smtp_port"] = int(new_cfg["smtp_port"])
            except Exception:
                pass
        if "use_tls" in new_cfg:
            cfg["use_tls"] = bool(new_cfg["use_tls"])
        if "username" in new_cfg:
            cfg["username"] = str(new_cfg["username"]).strip()
        if "to_email" in new_cfg:
            cfg["to_email"] = str(new_cfg["to_email"]).strip()
        # Only overwrite password if caller provided a non-masked value
        if "app_password" in new_cfg:
            pw = str(new_cfg["app_password"]).strip()
            if pw and not pw.startswith("••"):
                cfg["app_password"] = pw

        EMAIL_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        to_write = {k: v for k, v in cfg.items() if k != "has_password"}
        EMAIL_CONFIG_PATH.write_text(json.dumps(to_write, indent=2, ensure_ascii=False), encoding="utf-8")
        return load_email_config(mask_password=True)


def send_email_sync(subject: str, body_text: str, cfg: dict[str, Any] | None = None) -> tuple[bool, str]:
    c = cfg if cfg is not None else load_email_config(mask_password=False)
    host = str(c.get("smtp_host", "")).strip()
    port = int(c.get("smtp_port", 587) or 587)
    user = str(c.get("username", "")).strip()
    pw = str(c.get("app_password", "")).strip()
    to_addr = str(c.get("to_email", "")).strip() or user

    if not host or not user or not pw or not to_addr:
        return False, "กรุณากรอก Email / App Password / ผู้รับ ให้ครบก่อน"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to_addr
    msg.set_content(body_text)

    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12, context=ctx) as server:
                server.login(user, pw)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=12) as server:
                server.ehlo()
                if c.get("use_tls", True):
                    server.starttls(context=ctx)
                    server.ehlo()
                server.login(user, pw)
                server.send_message(msg)
        log.info("Email alert sent to %s (%s)", to_addr, subject)
        return True, f"ส่งอีเมลสำเร็จไปที่ {to_addr}"
    except Exception as exc:
        log.warning("Email send failed: %s", exc)
        return False, f"ส่งไม่สำเร็จ: {exc}"


def format_sig_email(symbol: str, tf_name: str, sig: dict[str, Any]) -> tuple[str, str]:
    direction = sig.get("direction", "BUY")
    sig_type = sig.get("sig_type", "PAT2")
    grade = sig.get("grade", "A")
    poc_label = sig.get("poc_label", "-")
    poc_price = sig.get("poc_price", "-")
    poc_pct = sig.get("poc_pct", "-")
    r50 = sig.get("retest_50", "-")
    r60 = sig.get("retest_60", "-")
    r618 = sig.get("retest_618", "-")
    r80 = sig.get("retest_80", "-")
    sl = sig.get("sl_price", sig.get("post_wick", "-"))
    tp1 = sig.get("tp1_price", "-")
    tp2 = sig.get("tp2_price", "-")
    htf = sig.get("htf_note", "-")
    advice = sig.get("entry_advice", "-")
    dt_th = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M น.")

    subject = f"[{grade}] {tf_name} {direction} {sig_type} · {symbol} | POC {poc_label}"
    body = (
        f"=== แจ้งเตือน H4 SIG ใหม่ ({dt_th}) ===\n"
        f"สินทรัพย์: {symbol} ({tf_name})\n"
        f"ทิศทาง / รูปแบบ: {direction} · {sig_type} (เกรด {grade})\n"
        f"ยืนยัน HTF (H6/H8/D1): {htf}\n"
        f"Volume Ratio: {sig.get('vol_ratio', '-')}x | ขนาดแท่ง: {sig.get('rng_atr', '-')} ATR\n\n"
        f"--- ตำแหน่งวอลุ่มภายในแท่ง SIG (POC) ---\n"
        f"POC ราคา: {poc_price} ({poc_pct}% จากฐานไส้)\n"
        f"ประเภท POC: {poc_label}\n"
        f"คำแนะนำการเข้า: {advice}\n\n"
        f"--- จุดคาดการณ์รีเทส (High-Low Range) ---\n"
        f"• รีเทส 50%: {r50}\n"
        f"• รีเทส 60% – 61.8% (โซนหลัก): {r60} – {r618}\n"
        f"• รอกวาดลึก 80%: {r80}\n"
        f"• แนวพังกรอบ (ปลายไส้): {sig.get('post_wick', '-')}\n\n"
        f"--- แผน SL / TP กันขายหมู ---\n"
        f"• SL แนะนำ: {sl}\n"
        f"• TP1 (RR 1:1.5 — ปิด 50% + เลื่อน BE): {tp1}\n"
        f"• TP2 (RR 1:2.0 / ปล่อยครึ่งหลัง Trail 2 แท่ง H4): {tp2}\n"
    )
    return subject, body


def send_sig_email_async(symbol: str, tf_name: str, sig: dict[str, Any]) -> None:
    cfg = load_email_config(mask_password=False)
    if not cfg.get("enabled"):
        return
    subject, body = format_sig_email(symbol, tf_name, sig)

    def _worker() -> None:
        send_email_sync(subject, body, cfg)

    threading.Thread(target=_worker, daemon=True).start()
