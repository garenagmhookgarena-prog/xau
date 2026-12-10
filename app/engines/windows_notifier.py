"""Windows Desktop Notification & MSS Alert Dispatcher for XAUUSD AI Suite.

Pops up native Windows Toast / Balloon notifications (with optional alert sound)
whenever a fresh MSS (Market Structure Shift) event is detected, with persistent
deduplication so each MSS only notifies once.
"""
from __future__ import annotations

import base64
import json
import subprocess
import threading
import time
from typing import Any

from config import OUTPUT_DIR, SYMBOL, TF_SECONDS, setup_logger

log = setup_logger("mza.win_notify")

MSS_ALERT_CONFIG_PATH = OUTPUT_DIR / "mss_alert_config.json"
MSS_NOTIFIED_STATE_PATH = OUTPUT_DIR / "mss_notified_state.json"

DEFAULT_MSS_ALERT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "sound": True,
    "timeframes": ["M5", "M15", "M30", "H1", "H4"],
}

_STATE_LOCK = threading.Lock()


def load_mss_alert_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_MSS_ALERT_CONFIG)
    if MSS_ALERT_CONFIG_PATH.exists():
        try:
            raw = json.loads(MSS_ALERT_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception as exc:
            log.warning("Failed to load mss_alert_config.json: %s", exc)
    cfg["enabled"] = bool(cfg.get("enabled", True))
    cfg["sound"] = bool(cfg.get("sound", True))
    tfs = cfg.get("timeframes")
    if not isinstance(tfs, list) or not tfs:
        cfg["timeframes"] = list(DEFAULT_MSS_ALERT_CONFIG["timeframes"])
    else:
        cfg["timeframes"] = [str(t).upper() for t in tfs]
    return cfg


def save_mss_alert_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
    cfg = load_mss_alert_config()
    if "enabled" in new_cfg:
        cfg["enabled"] = bool(new_cfg["enabled"])
    if "sound" in new_cfg:
        cfg["sound"] = bool(new_cfg["sound"])
    if "timeframes" in new_cfg and isinstance(new_cfg["timeframes"], list):
        cfg["timeframes"] = [str(t).upper() for t in new_cfg["timeframes"] if str(t).strip()]
    MSS_ALERT_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    MSS_ALERT_CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    return cfg


def _escape_ps_single(text: str) -> str:
    return str(text).replace("'", "''").replace("\r", " ").replace("\n", " ")


def _escape_xml(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def send_windows_notification(title: str, message: str, sound: bool = True, duration_ms: int = 6000) -> bool:
    """Display a native Windows 10/11 Toast notification (with NotifyIcon BalloonTip fallback)."""
    if sound:
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass

    safe_xml_title = _escape_xml(title)
    safe_xml_msg = _escape_xml(message)
    safe_ps_title = _escape_ps_single(title)
    safe_ps_msg = _escape_ps_single(message)

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$shown = $false
try {{
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
    $xmlStr = '<toast><visual><binding template="ToastText02"><text id="1">{safe_xml_title}</text><text id="2">{safe_xml_msg}</text></binding></visual></toast>'
    $doc = New-Object Windows.Data.Xml.Dom.XmlDocument
    $doc.LoadXml($xmlStr)
    $toast = [Windows.UI.Notifications.ToastNotification]::new($doc)
    $appId = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    $shown = $true
}} catch {{
    $shown = $false
}}
if (-not $shown) {{
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $n = New-Object System.Windows.Forms.NotifyIcon
    $n.Icon = [System.Drawing.SystemIcons]::Information
    $n.BalloonTipTitle = '{safe_ps_title}'
    $n.BalloonTipText = '{safe_ps_msg}'
    $n.Visible = $true
    $n.ShowBalloonTip({int(duration_ms)})
    Start-Sleep -Milliseconds 1800
    $n.Dispose()
}}
"""
    encoded = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
            creationflags=creation_flags,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            log.warning("Windows notification PS exited %d: %s", res.returncode, res.stderr.strip())
            return False
        return True
    except Exception as exc:
        log.warning("Windows notification failed: %s", exc)
        return False


def notify_windows_async(title: str, message: str, sound: bool = True) -> None:
    threading.Thread(
        target=send_windows_notification,
        args=(title, message, sound),
        daemon=True,
    ).start()


def _load_notified_state() -> dict[str, float]:
    if MSS_NOTIFIED_STATE_PATH.exists():
        try:
            raw = json.loads(MSS_NOTIFIED_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): float(v) for k, v in raw.items()}
        except Exception:
            pass
    return {}


def _save_notified_state(state: dict[str, float]) -> None:
    now_ts = time.time()
    # Keep state clean (retain 7 days)
    pruned = {k: v for k, v in state.items() if (now_ts - float(v)) < 7 * 86400}
    MSS_NOTIFIED_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    MSS_NOTIFIED_STATE_PATH.write_text(json.dumps(pruned, indent=2), encoding="utf-8")


def dispatch_mss_windows_alerts(res: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Check `res['_structure_by_tf']` for newly formed MSS events and pop up Windows alerts."""
    cfg = load_mss_alert_config()
    if not cfg.get("enabled", True) and not force:
        return {"ok": True, "enabled": False, "notified": []}

    ms_by_tf = res.get("_structure_by_tf") or {}
    if not isinstance(ms_by_tf, dict) or not ms_by_tf:
        return {"ok": True, "enabled": cfg["enabled"], "notified": []}

    symbol = str(res.get("symbol") or SYMBOL)
    last_close = res.get("last_close", "")
    allowed_tfs = set(cfg.get("timeframes") or ["M5", "M15", "M30", "H1", "H4"])
    now_ts = time.time()
    notified: list[dict[str, Any]] = []

    with _STATE_LOCK:
        first_boot = not MSS_NOTIFIED_STATE_PATH.exists()
        sent = _load_notified_state()
        changed = False

        for tf, ms_res in ms_by_tf.items():
            if tf not in allowed_tfs or not isinstance(ms_res, dict):
                continue
            tf_sec = TF_SECONDS.get(tf, 300)
            fresh_window = max(tf_sec * 3, 1800)

            for ev in ms_res.get("events", []):
                if ev.get("type") != "MSS":
                    continue
                b_time = int(ev.get("break_time", 0))
                direction = str(ev.get("direction", "")).upper()
                lvl = ev.get("level", "")
                key = f"{symbol}|{tf}|{direction}|{b_time}"

                if key in sent:
                    continue

                age_sec = now_ts - b_time
                # On very first boot, silently mark old historical MSS as seen; only alert fresh MSS
                if age_sec > fresh_window or (first_boot and age_sec > tf_sec * 2 and not force):
                    sent[key] = float(now_ts)
                    changed = True
                    continue

                tags = []
                if ev.get("after_sweep"):
                    tags.append("Sweep")
                if ev.get("displacement"):
                    tags.append("Disp")
                tag_str = "+".join(tags) if tags else "Structure"

                dir_th = "ขาขึ้น (BULLISH)" if direction == "BULLISH" else "ขาลง (BEARISH)"
                title = f"MSS {dir_th} [{symbol} {tf}]"
                msg = f"ทะลุระดับ {lvl} ({tag_str}) | ราคาล่าสุด {last_close}"

                notify_windows_async(title, msg, sound=bool(cfg.get("sound", True)))
                sent[key] = float(now_ts)
                changed = True
                notified.append({
                    "symbol": symbol,
                    "timeframe": tf,
                    "direction": direction,
                    "level": lvl,
                    "break_time": b_time,
                    "tags": tag_str,
                })

        if changed:
            _save_notified_state(sent)

    return {"ok": True, "enabled": cfg["enabled"], "notified": notified}
