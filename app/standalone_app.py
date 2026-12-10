"""Standalone Desktop Program: XAUUSDm AI Zone Analyzer + Order Flow Footprint.
Runs everything in one independent process:
1. Background MT5 Zone + AI (qwen3.5:4b / xauusd-zone-llm) analyzer loop + command handler
2. Local Footprint & Zone UI server (http://127.0.0.1:8765)
3. Dedicated standalone app window (Edge/Chrome --app mode, fallback to browser)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from analyzer import COMMON_FILES, _fetch_dxy_safe, _pop_pending_command, analyze_snapshot, export_for_mt5
from config import MIN_RECOMMENDED_SCORE, OUTPUT_DIR, SYMBOL, setup_logger
from data_loader import fetch_mt5_multi_tf
from engines.atr_trade_guard import run_atr_guard_step
from engines.llm_analyst import answer_zone_command, evaluate_zones_with_llm
from engines.telegram_notifier import dispatch_telegram_signals
from engines.windows_notifier import dispatch_mss_windows_alerts
from footprint_dashboard import DashboardHandler, MT5_LOCK

import queue

log = setup_logger("mza.app")


def _ensure_ollama_running() -> None:
    import urllib.request
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2)
        return
    except Exception:
        pass
    try:
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creation_flags)
        time.sleep(2.5)
        log.info("Started Ollama background service.")
    except Exception as e:
        log.warning("Could not auto-start Ollama: %s", e)


def _analyzer_worker(interval: int, min_score: float, llm_model: str, stop_ev: threading.Event) -> None:
    cmd_q: queue.Queue[str] = queue.Queue()
    last_reply = ""
    current_model = llm_model
    current_min_score = min_score
    prev_zones: list[dict] = []
    z_out_path = OUTPUT_DIR / "zones_output.json"
    if z_out_path.exists():
        try:
            import json as _json
            prev_zones = list(_json.loads(z_out_path.read_text(encoding="utf-8")).get("zones") or [])
        except Exception:
            prev_zones = []
    last_m5_bar_time: int = 0
    force_refresh = True

    while not stop_ev.is_set():
        try:
            with MT5_LOCK:
                data, reports = fetch_mt5_multi_tf(SYMBOL)
            cur_m5_time = int(data["M5"]["time"].iloc[-1]) if ("M5" in data and not data["M5"].empty) else 0
            if (not force_refresh) and prev_zones and cur_m5_time > 0 and cur_m5_time == last_m5_bar_time:
                pass
            else:
                dxy_data = _fetch_dxy_safe()
                res = analyze_snapshot(
                    data, reports, SYMBOL, min_score=current_min_score,
                    dxy_data=dxy_data, prev_zones=prev_zones,
                )
                prev_zones = list(res.get("zones") or [])
                last_m5_bar_time = cur_m5_time
                force_refresh = False
                if current_model:
                    llm_out = evaluate_zones_with_llm(
                        res["zones"], res["market_structure"], res["last_close"],
                        model=current_model, trend_info=res.get("trend"), d1_regime=res.get("d1_regime"),
                    )
                    res["llm_analysis"] = {
                        "model": llm_out["llm_model"],
                        "status": llm_out["llm_status"],
                        "bias": llm_out.get("llm_bias", "NEUTRAL"),
                        "summary": llm_out.get("llm_summary", ""),
                        "reply": last_reply,
                    }
                    reviews = llm_out.get("zone_reviews", {})
                    for z in res["zones"]:
                        rev = reviews.get(z["id"], {})
                        if rev:
                            z["llm_verdict"] = rev.get("verdict", "")
                            z["llm_note"] = rev.get("note", "")

                export_for_mt5(res, copy_common=True)
                try:
                    dispatch_telegram_signals(res, force=False)
                except Exception as tg_exc:
                    log.warning("Telegram dispatch error: %s", tg_exc)
                try:
                    dispatch_mss_windows_alerts(res, force=False)
                except Exception as win_exc:
                    log.warning("Windows MSS alert error: %s", win_exc)
                log.info(
                    "Updated %s: %d zones (locked=%d), structure=%s",
                    SYMBOL,
                    len(res["zones"]),
                    sum(1 for z in res["zones"] if z.get("locked")),
                    res["market_structure"],
                )
        except Exception as e:
            log.error("Analyzer worker error: %s", e)
            res = {"zones": prev_zones, "market_structure": "-", "last_close": 0.0}

        for sec_i in range(max(1, interval)):
            if stop_ev.is_set():
                break
            if sec_i % 3 == 0:
                try:
                    with MT5_LOCK:
                        run_atr_guard_step(SYMBOL)
                except Exception as g_exc:
                    log.warning("ATR guard step error: %s", g_exc)
            cmd = _pop_pending_command(cmd_q)
            if cmd:
                low = cmd.lower()
                log.info("Command received: %s", cmd)
                if low in ("refresh", "scan", "reload"):
                    last_reply = "รีเฟรชโซนเรียบร้อย"
                    force_refresh = True
                    break
                elif low.startswith("model "):
                    current_model = cmd.split(None, 1)[1].strip()
                    last_reply = f"เปลี่ยนโมเดลเป็น {current_model}"
                    break
                elif low.startswith("minscore "):
                    try:
                        current_min_score = float(cmd.split(None, 1)[1].strip())
                        last_reply = f"ตั้งค่า minscore = {current_min_score:.0f}"
                        break
                    except ValueError:
                        last_reply = "รูปแบบไม่ถูกต้อง (ตัวอย่าง: minscore 65)"
                else:
                    ans = answer_zone_command(
                        cmd,
                        res.get("zones", []),
                        res.get("market_structure", "-"),
                        float(res.get("last_close", 0.0)),
                        model=current_model,
                        trend_info=res.get("trend"),
                        d1_regime=res.get("d1_regime"),
                    )
                    last_reply = f"[{cmd}] {ans}"
                    res.setdefault("llm_analysis", {})["reply"] = last_reply
                    export_for_mt5(res, copy_common=True)
            time.sleep(1)


def _open_standalone_window(url: str) -> subprocess.Popen | None:
    profile_dir = Path(__file__).resolve().parent / "cache" / "app_window_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if os.path.exists(exe):
            return subprocess.Popen([
                exe,
                f"--app={url}",
                f"--user-data-dir={profile_dir}",
                "--window-size=1380,860",
                "--no-first-run",
            ])
    webbrowser.open(url)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--min-score", type=float, default=MIN_RECOMMENDED_SCORE)
    ap.add_argument("--llm-model", default="xauusd-zone-llm")
    ap.add_argument("--no-window", action="store_true")
    args = ap.parse_args()

    _ensure_ollama_running()
    stop_ev = threading.Event()

    worker = threading.Thread(
        target=_analyzer_worker,
        args=(args.interval, args.min_score, args.llm_model, stop_ev),
        daemon=True,
    )
    worker.start()

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler)
    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()

    url = f"http://127.0.0.1:{args.port}"
    log.info("Standalone App running at %s", url)

    win_proc = None
    if not args.no_window:
        time.sleep(0.6)
        win_proc = _open_standalone_window(url)

    try:
        if win_proc is not None:
            t0 = time.time()
            win_proc.wait()
            # If browser handed off to an existing process and exited immediately, keep server alive
            if time.time() - t0 < 3.0:
                log.info("Window attached to existing browser; keeping server running. Press Ctrl+C to stop.")
                while True:
                    time.sleep(1)
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop_ev.set()
        srv.shutdown()


if __name__ == "__main__":
    main()
