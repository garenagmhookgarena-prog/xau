"""Mae Pla Green Pen 8-State Chart Cycle Engine (Strictly Causal — Closed Bars Only).

States (per timeframe D1 / H4):
  SW         - Sideway / Accumulation box (ซิกชนซิก หรือทำลายจุดเช็ค)
  BREAKOUT   - SIG closed outside SW box (เนื้อเทียนปิดหลุดกรอบ SW)
  RUN_EARLY  - Confirmed Post-SIG Wick, run_pts < TP1 (ต้นรอบ — ห้ามสวน!)
  RUN_MID    - Reached TP1, run_pts < TP2 (ครึ่งรอบ — หน้าหลักยังตามเทรน)
  EXHAUSTED  - Reached TP2 (หมดแรงเต็มรอบ — รอเฉลยฝั่งใหม่)
  REST_CONT  - Post-TP pullback that holds anchor & resumes (พักตัวไปต่อ)
  REST_DOJI  - Post-TP Doji waiting for next bar break (พิรัน / พิกลับตัว)
  REST_REV   - Post-TP counter-PA with confirmed wick / anchor broken (พักตัวกลับทิศ)

Cycle Run Distance (Class A/B — measured strictly from Post-SIG Wick anchor_price):
  H1: TP1 = 1,000 pts ($10)
  H4: TP1 = 1,500 pts ($15), TP2 = 3,000 pts ($30)
  D1: TP1 = 5,000 pts ($50), TP2 = 10,000 pts ($100)
"""
from __future__ import annotations

import time
from typing import Any

_CYCLE_CACHE: dict[str, dict[str, Any]] = {}

TF_TARGETS_USD: dict[str, tuple[float, float]] = {
    "H1": (10.0, 10.0),
    "H4": (15.0, 30.0),
    "D1": (50.0, 100.0),
}

PHASE_TH: dict[str, str] = {
    "SW": "ไซด์เวย์ (SW)",
    "BREAKOUT": "หลุดกรอบ SW 🚀",
    "RUN_EARLY": "ต้นรอบวิ่ง (ห้ามสวน) 🔥",
    "RUN_MID": "ครึ่งรอบ (เลย TP1 แล้ว)",
    "EXHAUSTED": "หมดแรงครบรอบ TP2 ✅",
    "REST_CONT": "พักตัวเพื่อไปต่อ 🔄",
    "REST_DOJI": "พักตัว Doji รอเลือกทาง ⏳",
    "REST_REV": "พักตัวกลับทิศ ↩",
}


def _detect_pa_50pct(o: list[float], h: list[float], l: list[float], c: list[float], i: int, atr: float) -> tuple[str, str]:
    """Class A 50% body-close PA detection (PAT2, PAT3-1, PAT3-3; closed bars only)."""
    if i < 2:
        return "", ""
    rng_i = max(h[i] - l[i], 1e-6)
    rng_1 = max(h[i - 1] - l[i - 1], 1e-6)
    mid1 = (o[i - 1] + c[i - 1]) / 2.0
    mid0 = (o[i - 2] + c[i - 2]) / 2.0
    b0 = abs(c[i - 2] - o[i - 2])
    b1 = abs(c[i - 1] - o[i - 1])
    is_pause1 = b1 <= 0.35 * rng_1

    # PAT3-1
    if c[i - 2] < o[i - 2] and b0 > 0.35 * atr and is_pause1 and c[i] > o[i] and c[i] >= mid0:
        return "BUY", "PAT3-1"
    if c[i - 2] > o[i - 2] and b0 > 0.35 * atr and is_pause1 and c[i] < o[i] and c[i] <= mid0:
        return "SELL", "PAT3-1"
    # PAT3-3
    if c[i - 2] < o[i - 2] and c[i - 1] > o[i - 1] and c[i - 1] < mid0 and c[i] > o[i] and c[i] >= mid0:
        return "BUY", "PAT3-3"
    if c[i - 2] > o[i - 2] and c[i - 1] < o[i - 1] and c[i - 1] > mid0 and c[i] < o[i] and c[i] <= mid0:
        return "SELL", "PAT3-3"
    # PAT2 (>= 50% close)
    if c[i - 1] < o[i - 1] and c[i] > o[i] and abs(c[i] - o[i]) / rng_i >= 0.40 and abs(o[i] - c[i - 1]) <= 0.5 * atr and c[i] >= mid1:
        return "BUY", "PAT2"
    if c[i - 1] > o[i - 1] and c[i] < o[i] and abs(c[i] - o[i]) / rng_i >= 0.40 and abs(o[i] - c[i - 1]) <= 0.5 * atr and c[i] <= mid1:
        return "SELL", "PAT2"
    return "", ""


def compute_tf_cycle(rates: Any, tf_name: str) -> dict[str, Any]:
    """Run strictly causal 8-state chart cycle machine across closed bars."""
    tp1_usd, tp2_usd = TF_TARGETS_USD.get(tf_name, (15.0, 30.0))
    if rates is None or len(rates) < 20:
        return {
            "tf": tf_name, "phase": "SW", "phase_th": PHASE_TH["SW"], "direction": "NONE",
            "anchor_price": 0.0, "run_pts": 0, "tp1_pts": int(tp1_usd * 100), "tp2_pts": int(tp2_usd * 100),
            "tp1_price": 0.0, "tp2_price": 0.0, "sig_stack_count": 0, "sw_lo": 0.0, "sw_hi": 0.0,
            "allowed_side": "WAIT", "reason_th": "ข้อมูลไม่พอ",
        }

    n = len(rates) - 1  # strictly closed bars
    o = [float(r["open"]) for r in rates[:n]]
    h = [float(r["high"]) for r in rates[:n]]
    l = [float(r["low"]) for r in rates[:n]]
    c = [float(r["close"]) for r in rates[:n]]
    rng = [max(h[k] - l[k], 1e-6) for k in range(n)]
    cur_hi = float(rates[-1]["high"])
    cur_lo = float(rates[-1]["low"])

    phase = "SW"
    side = "NONE"
    anchor = 0.0
    sig_origin_wick = 0.0
    sig_body_mid = 0.0
    sig_bar_idx = -1
    awaiting_wick = False
    max_run_usd = 0.0
    stack_count = 0
    prev_anchor = 0.0
    doji_hi = 0.0
    doji_lo = 0.0
    sw_lo = min(l[max(0, n - 8) : n])
    sw_hi = max(h[max(0, n - 8) : n])

    for i in range(12, n):
        atr = sum(rng[i - 10 : i]) / 10.0
        pa_dir, _pa_type = _detect_pa_50pct(o, h, l, c, i, atr)
        is_doji = abs(c[i] - o[i]) / rng[i] <= 0.18

        # Update recent SW box bounds when in SW
        if phase == "SW":
            sw_lo = min(l[max(0, i - 6) : i])
            sw_hi = max(h[max(0, i - 6) : i])

        # 1. Confirm Post-SIG Wick on bar right after PA
        if awaiting_wick and i == sig_bar_idx + 1:
            awaiting_wick = False
            # Body 50% violation ("ซิกชนซิก") or origin wick break -> back to SW!
            if (side == "BUY" and (c[i] < sig_body_mid or l[i] < sig_origin_wick)) or \
               (side == "SELL" and (c[i] > sig_body_mid or h[i] > sig_origin_wick)):
                phase = "SW"
                side = "NONE"
                stack_count = 0
                sw_lo = min(l[max(0, i - 5) : i + 1])
                sw_hi = max(h[max(0, i - 5) : i + 1])
                continue
            # Valid Post-SIG Wick! Anchor = Low (BUY) / High (SELL) of this confirmation bar
            anchor = l[i] if side == "BUY" else h[i]
            max_run_usd = max(0.0, (h[i] - anchor) if side == "BUY" else (anchor - l[i]))
            if max_run_usd >= tp2_usd:
                phase = "EXHAUSTED"
            elif max_run_usd >= tp1_usd:
                phase = "RUN_MID"
            else:
                phase = "RUN_EARLY"
            continue

        # 2. If active cycle, check anchor break & run distance
        if side in ("BUY", "SELL") and phase not in ("SW",):
            broke_anchor = (side == "BUY" and c[i] < anchor) or (side == "SELL" and c[i] > anchor)
            if broke_anchor:
                phase = "REST_REV" if pa_dir and pa_dir != side else "SW"
                if phase == "SW":
                    side = "NONE"
                    stack_count = 0
                    sw_lo = min(l[max(0, i - 5) : i + 1])
                    sw_hi = max(h[max(0, i - 5) : i + 1])
            else:
                run_now = (h[i] - anchor) if side == "BUY" else (anchor - l[i])
                if run_now > max_run_usd:
                    max_run_usd = run_now

                if phase == "REST_DOJI":
                    if (side == "BUY" and c[i] > doji_hi) or (side == "SELL" and c[i] < doji_lo):
                        phase = "REST_CONT"  # พิรัน -> ไปต่อ!
                    elif (side == "BUY" and c[i] < doji_lo) or (side == "SELL" and c[i] > doji_hi):
                        phase = "REST_REV"   # พิกลับตัว
                elif max_run_usd >= tp2_usd:
                    if is_doji:
                        phase = "REST_DOJI"
                        doji_hi, doji_lo = h[i], l[i]
                    elif pa_dir and pa_dir != side:
                        phase = "REST_REV"
                    else:
                        phase = "EXHAUSTED"
                elif max_run_usd >= tp1_usd:
                    if is_doji:
                        phase = "REST_DOJI"
                        doji_hi, doji_lo = h[i], l[i]
                    elif pa_dir and pa_dir == side:
                        phase = "REST_CONT"
                    else:
                        phase = "RUN_MID"
                else:
                    phase = "RUN_EARLY"

        # 3. New PA detected -> start BREAKOUT or stack SIG ("ซิกค้ำซิก")
        if pa_dir:
            broke_sw = (pa_dir == "BUY" and c[i] > sw_hi) or (pa_dir == "SELL" and c[i] < sw_lo)
            if phase in ("SW", "EXHAUSTED", "REST_REV") or pa_dir != side:
                if phase == "SW" and not broke_sw and (sw_hi - sw_lo) < tp1_usd:
                    # Narrow SW: stay SW (กรอบ ชนะ ซิก)
                    continue
                if pa_dir == side and anchor > 0:
                    if (pa_dir == "BUY" and l[i] > prev_anchor) or (pa_dir == "SELL" and h[i] < prev_anchor):
                        stack_count += 1
                    else:
                        stack_count = 1
                else:
                    stack_count = 1
                prev_anchor = l[i] if pa_dir == "BUY" else h[i]
                side = pa_dir
                sig_origin_wick = l[i] if pa_dir == "BUY" else h[i]
                anchor = sig_origin_wick  # provisional until bar i+1 closes
                sig_body_mid = (o[i] + c[i]) / 2.0
                sig_bar_idx = i
                awaiting_wick = True
                max_run_usd = 0.0
                phase = "BREAKOUT" if broke_sw else "RUN_EARLY"
            elif pa_dir == side and phase in ("RUN_MID", "REST_CONT"):
                # Same-side SIG stacking ("ซิกค้ำซิก")
                stack_count += 1
                prev_anchor = anchor
                sig_origin_wick = l[i] if pa_dir == "BUY" else h[i]
                sig_body_mid = (o[i] + c[i]) / 2.0
                sig_bar_idx = i
                awaiting_wick = True

    # Include live forming bar excursion for current run display (never changes closed phase)
    if side == "BUY" and anchor > 0:
        live_run = max(max_run_usd, cur_hi - anchor)
        tp1_p = anchor + tp1_usd
        tp2_p = anchor + tp2_usd
    elif side == "SELL" and anchor > 0:
        live_run = max(max_run_usd, anchor - cur_lo)
        tp1_p = anchor - tp1_usd
        tp2_p = anchor - tp2_usd
    else:
        live_run = 0.0
        tp1_p = 0.0
        tp2_p = 0.0

    if phase in ("RUN_EARLY", "BREAKOUT", "REST_CONT") and side in ("BUY", "SELL"):
        allowed = "BUY_ONLY" if side == "BUY" else "SELL_ONLY"
    elif phase == "RUN_MID" and side in ("BUY", "SELL"):
        allowed = "BUY_ONLY" if side == "BUY" else "SELL_ONLY"
    else:
        allowed = "WAIT"

    reason = f"{tf_name} {PHASE_TH.get(phase, phase)}"
    if side in ("BUY", "SELL"):
        reason += f" ({side})"
    if stack_count >= 3:
        reason += f" · ⚠ ซิกค้ำซิกชุดที่ {stack_count} (เตรียมหมดแรง)"

    return {
        "tf": tf_name,
        "phase": phase,
        "phase_th": PHASE_TH.get(phase, phase),
        "direction": side,
        "anchor_price": round(anchor, 2),
        "run_pts": int(round(live_run * 100.0)),
        "tp1_pts": int(tp1_usd * 100),
        "tp2_pts": int(tp2_usd * 100),
        "tp1_price": round(tp1_p, 2),
        "tp2_price": round(tp2_p, 2),
        "sig_stack_count": stack_count,
        "sw_lo": round(sw_lo, 2),
        "sw_hi": round(sw_hi, 2),
        "allowed_side": allowed,
        "reason_th": reason,
    }


def compute_mtf_chart_cycle(symbol: str) -> dict[str, Any]:
    """Compute strictly causal D1 + H4 Chart Cycle State Machine with MTF Decision Matrix."""
    now = time.time()
    cached = _CYCLE_CACHE.get(symbol)
    if cached and (now - float(cached.get("ts", 0.0))) < 30.0:
        return cached["data"]

    out: dict[str, Any] = {"d1": None, "h4": None, "summary_th": "-", "allowed_side": "WAIT"}
    try:
        import MetaTrader5 as mt5  # type: ignore

        r_d1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 80)
        r_h4 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, 140)
        d1_c = compute_tf_cycle(r_d1, "D1")
        h4_c = compute_tf_cycle(r_h4, "H4")

        # Priority 1: D1 RUN_EARLY (< 5,000 pts) dominates H4!
        if d1_c["phase"] in ("BREAKOUT", "RUN_EARLY") and d1_c["direction"] in ("BUY", "SELL"):
            allowed = "BUY_ONLY" if d1_c["direction"] == "BUY" else "SELL_ONLY"
            summary = f"D1 ต้นรอบ {d1_c['direction']} ({d1_c['run_pts']:,}/5,000 จุด) → เล่นเฉพาะ {d1_c['direction']}"
        elif d1_c["phase"] == "RUN_MID" and d1_c["direction"] in ("BUY", "SELL"):
            allowed = "BUY_ONLY" if d1_c["direction"] == "BUY" else "SELL_ONLY"
            summary = f"D1 ครึ่งรอบ {d1_c['direction']} ({d1_c['run_pts']:,}/10,000 จุด) · H4 {h4_c['phase_th']}"
        elif d1_c["phase"] == "EXHAUSTED":
            allowed = h4_c["allowed_side"]
            summary = f"D1 หมดแรงครบ 10,000 จุดแล้ว → ดู H4 {h4_c['phase_th']}"
        else:
            allowed = h4_c["allowed_side"]
            summary = f"D1 {d1_c['phase_th']} · H4 {h4_c['phase_th']}"

        out = {"d1": d1_c, "h4": h4_c, "summary_th": summary, "allowed_side": allowed}
    except Exception:
        pass

    _CYCLE_CACHE[symbol] = {"ts": now, "data": out}
    return out
