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
from config import MIN_RECOMMENDED_SCORE, SYMBOL, setup_logger
from data_loader import fetch_mt5_multi_tf
from engines.llm_analyst import answer_zone_command, evaluate_zones_with_llm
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

    while not stop_ev.is_set():
        try:
            with MT5_LOCK:
                data, reports = fetch_mt5_multi_tf(SYMBOL)
            dxy_data = _fetch_dxy_safe()
            res = analyze_snapshot(data, reports, SYMBOL, min_score=current_min_score, dxy_data=dxy_data)
            if current_model:
                llm_out = evaluate_zones_with_llm(
                    res["zones"], res["market_structure"], res["last_close"],
                    model=current_model, trend_info=res.get("trend"),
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
            log.info(
                "Updated %s: %d zones, structure=%s",
                SYMBOL,
                len(res["zones"]),
                res["market_structure"],
            )
        except Exception as e:
            log.error("Analyzer worker error: %s", e)
            res = {"zones": [], "market_structure": "-", "last_close": 0.0}

        for _ in range(max(1, interval)):
            if stop_ev.is_set():
                break
            cmd = _pop_pending_command(cmd_q)
            if cmd:
                low = cmd.lower()
                log.info("Command received: %s", cmd)
                if low in ("refresh", "scan", "reload"):
                    last_reply = "รีเฟรชโซนเรียบร้อย"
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
    ap.add_argument("--llm-model", default="qwen3.5:4b")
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
