"""Local Ollama LLM Analyst Engine for Market Zone Analyzer.
Provides independent LLM reasoning on BUY (Demand) and SELL (Supply) zones
without proposing Entry/SL/TP/RR (strictly Zone-Only).
"""
from __future__ import annotations

import json
import urllib.request
from typing import Any

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"


def list_ollama_models(timeout: int = 4) -> list[str]:
    """Return list of locally installed Ollama model names."""
    try:
        with urllib.request.urlopen(OLLAMA_TAGS_URL, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
    except Exception:
        return ["xauusd-zone-llm:latest"]

PER_ZONE_SYSTEM_PROMPT = (
    "คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR). "
    "ประเมินคุณภาพโซน DEMAND (Buy) และ SUPPLY (Sell) จากโครงสร้างตลาด, Order Flow, Volume Profile และสถานะโซน "
    'ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}'
)


def _call_ollama_chat(model: str, messages: list[dict[str, str]], num_ctx: int, timeout: int) -> dict[str, Any]:
    body = json.dumps(
        {
            "model": model,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0, "num_ctx": num_ctx},
            "messages": messages,
        }
    ).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
        content = raw.get("message", {}).get("content", "{}")
        return json.loads(content)


def _evaluate_per_zone(
    zones: list[dict[str, Any]],
    market_structure: str,
    model: str,
    timeout: int,
) -> dict[str, Any]:
    bias = "BULLISH" if "BULLISH" in market_structure else ("BEARISH" if "BEARISH" in market_structure else "RANGING")
    reviews: dict[str, dict[str, str]] = {}
    demand_cnt = 0
    supply_cnt = 0
    strong_demand = 0
    strong_supply = 0

    for z in zones[:10]:
        evidence = set(z.get("evidence", []))
        algos = set(z.get("supporting_algorithms", []))
        if any("FVG" in e for e in evidence) or "FVG" in algos:
            sub_type = "FVG"
        elif any("OB" in e for e in evidence) or "ORDER_BLOCK" in algos:
            sub_type = "OB"
        else:
            sub_type = "SWING_SR"

        ztype = z["type"]
        zscore = float(z.get("score", 0.0) or 0.0)
        zgrade = str(z.get("grade", ""))
        zstatus = str(z.get("status", "FRESH"))
        zhb = bool(z.get("high_bounce", False))
        aligned = (ztype == "DEMAND" and bias == "BULLISH") or (ztype == "SUPPLY" and bias == "BEARISH")
        payload = {
            "type": ztype,
            "tf": z["timeframe"],
            "sub_type": sub_type,
            "low": round(float(z["low"]), 3),
            "high": round(float(z["high"]), 3),
            "score": round(zscore, 1),
            "grade": zgrade,
            "high_bounce": zhb,
            "width_atr": 0.8,
            "bias": bias,
            "aligned": aligned,
            "vp_in_va": any("VP" in e or "POC" in e or "VAH" in e or "VAL" in e for e in evidence),
            "sweep": any("SWEEP" in e for e in evidence),
            "displacement": any("DISP" in e for e in evidence),
            "mss": any("MSS" in e or "BOS" in e or "CHOCH" in e for e in evidence),
            "status": zstatus,
        }
        user_msg = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        parsed = _call_ollama_chat(
            model=model,
            messages=[
                {"role": "system", "content": PER_ZONE_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            num_ctx=1024,
            timeout=timeout,
        )
        # Anchor verdict to verified Adaptive Score/Status so A/A+ ★BOUNCE zones are never mislabeled WEAK
        if zstatus in ("WEAKENED", "INVALIDATED") or zscore < 65.0:
            verdict = "WEAK"
        elif zscore >= 80.0 or (zscore >= 74.0 and zhb):
            verdict = "STRONG"
        else:
            verdict = "WATCH"
        note = str(parsed.get("note", "") or "").strip()
        if not note or (verdict in ("STRONG", "WATCH") and ("ทะลุ" in note or "ไม่พอ" in note)):
            tag = "โครงสร้างแข็งแรง" if verdict == "STRONG" else "รอการยืนยัน"
            note = f"โซน {ztype} ({z['timeframe']}) เกรด {zgrade or '-'} คะแนน {zscore:.0f} ({zstatus}) — {tag}"
        reviews[z["id"]] = {"verdict": verdict, "note": note}
        if ztype == "DEMAND":
            demand_cnt += 1
            if verdict == "STRONG":
                strong_demand += 1
        elif ztype == "SUPPLY":
            supply_cnt += 1
            if verdict == "STRONG":
                strong_supply += 1

    if bias in ("BULLISH", "BEARISH"):
        llm_bias = bias
    elif strong_demand > strong_supply:
        llm_bias = "BULLISH"
    elif strong_supply > strong_demand:
        llm_bias = "BEARISH"
    else:
        llm_bias = "NEUTRAL"

    summary = (
        f"ประเมินโซนรายโซนด้วย {model}: DEMAND {demand_cnt} โซน (STRONG {strong_demand}), "
        f"SUPPLY {supply_cnt} โซน (STRONG {strong_supply}) | โครงสร้าง {market_structure}"
    )
    return {
        "llm_model": model,
        "llm_status": "OK",
        "llm_bias": llm_bias,
        "llm_summary": summary,
        "zone_reviews": reviews,
    }


def evaluate_zones_with_llm(
    zones: list[dict[str, Any]],
    market_structure: str,
    last_close: float,
    model: str = "xauusd-zone-llm",
    timeout: int = 30,
    trend_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ask local Ollama LLM to review top BUY & SELL zones and return structured assessment."""
    if not zones:
        return {"llm_model": model, "llm_status": "NO_ZONES", "llm_summary": "", "zone_reviews": {}}

    if model.startswith("xauusd-zone-llm"):
        try:
            return _evaluate_per_zone(zones, market_structure, model, timeout)
        except Exception as e:
            return {
                "llm_model": model,
                "llm_status": f"ERROR: {e}",
                "llm_bias": "NEUTRAL",
                "llm_summary": "",
                "zone_reviews": {},
            }

    compact_zones = [
        {
            "id": z["id"],
            "type": z["type"],
            "tf": z["timeframe"],
            "low": z["low"],
            "high": z["high"],
            "score": z["score"],
            "status": z["status"],
            "evidence": z["evidence"][:6],
        }
        for z in zones[:10]
    ]

    sys_prompt = (
        "คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR เด็ดขาด). "
        "ตอบเป็น JSON เท่านั้น ในรูปแบบ: "
        '{"market_bias":"BULLISH|BEARISH|NEUTRAL","summary":"สรุปภาพรวมสั้นๆ 1-2 ประโยคภาษาไทย",'
        '"reviews":{"D001":{"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลสั้นๆ"}}} '
        "ประเมินให้ครบทั้งโซน DEMAND (ฝั่ง Buy) และ SUPPLY (ฝั่ง Sell) ที่ส่งให้"
    )

    user_msg = json.dumps(
        {
            "last_close": round(last_close, 3),
            "market_structure": market_structure,
            "trend": (trend_info or {}).get("summary", ""),
            "recent_m5_candles": (trend_info or {}).get("recent_candles", [])[-8:],
            "zones": compact_zones,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )

    body = json.dumps(
        {
            "model": model,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": 0, "num_ctx": 2048},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
        }
    ).encode("utf-8")

    try:
        req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            content = raw.get("message", {}).get("content", "{}")
            parsed = json.loads(content)
            return {
                "llm_model": model,
                "llm_status": "OK",
                "llm_bias": parsed.get("market_bias", "NEUTRAL"),
                "llm_summary": parsed.get("summary", ""),
                "zone_reviews": parsed.get("reviews", {}),
            }
    except Exception as e:
        return {
            "llm_model": model,
            "llm_status": f"ERROR: {e}",
            "llm_bias": "NEUTRAL",
            "llm_summary": "",
            "zone_reviews": {},
        }


def answer_zone_command(
    command: str,
    zones: list[dict[str, Any]],
    market_structure: str,
    last_close: float,
    model: str = "xauusd-zone-llm",
    timeout: int = 30,
    trend_info: dict[str, Any] | None = None,
) -> str:
    """Answer user command/question from the MT5 chart or CLI command box (strictly Zone-Only)."""
    compact = [
        {
            "id": z["id"],
            "type": z["type"],
            "tf": z["timeframe"],
            "low": z["low"],
            "high": z["high"],
            "score": z["score"],
            "status": z["status"],
            "high_bounce": z.get("high_bounce", False),
            "verdict": z.get("llm_verdict", ""),
        }
        for z in zones[:10]
    ]
    sys_prompt = (
        "คุณคือผู้ช่วยวิเคราะห์โซนราคาและแนวโน้ม XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR เด็ดขาด). "
        "ตอบคำถามผู้ใช้จากข้อมูลแนวโน้ม แท่งเทียนล่าสุด และโซนที่ให้มาเป็นภาษาไทยสั้นกระชับ 1-3 ประโยค"
    )
    user_msg = json.dumps(
        {
            "question": command,
            "last_close": round(last_close, 3),
            "market_structure": market_structure,
            "trend": (trend_info or {}).get("summary", ""),
            "recent_m5_candles": (trend_info or {}).get("recent_candles", [])[-8:],
            "zones": compact,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    body = json.dumps(
        {
            "model": model or "xauusd-zone-llm",
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2, "num_ctx": 2048},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_msg},
            ],
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            ans = raw.get("message", {}).get("content", "").strip()
            return ans.replace("\r", " ").replace("\n", " ")[:400]
    except Exception as e:
        return f"ERROR: {e}"
