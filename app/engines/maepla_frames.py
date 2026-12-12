"""Mae Pla Green Pen Frame Engine (Strictly Causal — Closed Bars Only).

Computes the 4 signature horizontal reference layers shown on Mae Pla charts:
1. Daily Frame (07:00 Thai / 00:00 UTC Open rounded to nearest 0/5 -> Mid, +$5, -$5)
2. ATH Line (All-Time High from closed D1/H4 bars)
3. Multi-Touch Wick-Tip Frame (H4 wick tips with >= 4 touches near current price, with touch timestamps)
4. H1 Check Point (latest unbroken H1 SIG post-wick, fallback to latest causal H1 swing low/high)
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

_FRAME_CACHE: dict[str, dict[str, Any]] = {}


def compute_maepla_frames(symbol: str) -> dict[str, Any]:
    now = time.time()
    cached = _FRAME_CACHE.get(symbol)
    if cached and (now - float(cached.get("ts", 0.0))) < 30.0:
        return cached["data"]

    out: dict[str, Any] = {
        "daily_frame": None,
        "ath": None,
        "wick_frames": [],
        "h1_minor_sr": [],
        "h1_check": None,
    }
    try:
        import MetaTrader5 as mt5  # type: ignore

        r_h4 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H4, 0, 140)
        r_d1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 260)
        r_h1 = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 240)

        cur_price = float(r_h4[-1]["close"]) if (r_h4 is not None and len(r_h4) > 0) else 0.0

        # 1. Daily Frame (00:00 UTC / 07:00 Thai Open rounded to nearest 0/5 -> Mid, +5, -5)
        if r_h4 is not None and len(r_h4) >= 6:
            # Find latest H4 bar whose UTC hour == 0 (may be forming or closed, open is known immediately at 07:00)
            for k in range(len(r_h4) - 1, -1, -1):
                dt_u = datetime.fromtimestamp(int(r_h4[k]["time"]), tz=timezone.utc)
                if dt_u.hour == 0:
                    op = float(r_h4[k]["open"])
                    mid = round(op / 5.0) * 5.0
                    out["daily_frame"] = {
                        "day_time": int(r_h4[k]["time"]),
                        "open_0700": round(op, 2),
                        "mid": round(mid, 2),
                        "upper": round(mid + 5.0, 2),
                        "lower": round(mid - 5.0, 2),
                    }
                    break

        # 2. ATH (Highest closed D1/H4 high)
        ath_val = 0.0
        if r_d1 is not None and len(r_d1) > 1:
            ath_val = max(float(x["high"]) for x in r_d1[:-1])
        if r_h4 is not None and len(r_h4) > 1:
            ath_val = max(ath_val, max(float(x["high"]) for x in r_h4[:-1]))
        if ath_val > 0:
            out["ath"] = round(ath_val, 2)

        # 3. Multi-Touch Wick-Tip Frames on closed H4 bars (exclude forming bar)
        if r_h4 is not None and len(r_h4) >= 25:
            closed = r_h4[:-1]
            # Collect all H4 wick tips (lows & highs)
            tips: list[tuple[float, int, str]] = []
            for r in closed:
                rt = int(r["time"])
                tips.append((float(r["low"]), rt, "LOW"))
                tips.append((float(r["high"]), rt, "HIGH"))

            # Cluster wick tips within ±$2.50
            tol = 2.5
            used_levels: list[float] = []
            clusters: list[dict[str, Any]] = []
            for price_p, _rt, _kind in tips:
                if any(abs(price_p - ul) < 5.0 for ul in used_levels):
                    continue
                hits = [x for x in tips if abs(x[0] - price_p) <= tol]
                # Deduplicate same bar
                uniq_bars: dict[int, tuple[float, int, str]] = {}
                for h_item in hits:
                    uniq_bars[h_item[1]] = h_item
                if len(uniq_bars) >= 4:
                    avg_p = sum(x[0] for x in uniq_bars.values()) / len(uniq_bars)
                    used_levels.append(avg_p)
                    dist = abs(avg_p - cur_price) if cur_price > 0 else 0.0
                    clusters.append({
                        "price": round(avg_p, 2),
                        "touches": len(uniq_bars),
                        "touch_times": sorted(uniq_bars.keys())[-8:],
                        "dist": dist,
                    })

            # Pick top 3 strongest levels nearest to current price (within $120)
            near = [c for c in clusters if c["dist"] <= 120.0]
            near.sort(key=lambda c: (-c["touches"], c["dist"]))
            out["wick_frames"] = [
                {"price": c["price"], "touches": c["touches"], "touch_times": c["touch_times"]}
                for c in near[:3]
            ]

        # 4. H1 Check Point (latest unbroken H1 SIG post_wick; fallback to latest causal H1 swing)
        if r_h1 is not None and len(r_h1) >= 18:
            n1 = len(r_h1) - 1
            o1 = [float(r["open"]) for r in r_h1[:n1]]
            h1 = [float(r["high"]) for r in r_h1[:n1]]
            l1 = [float(r["low"]) for r in r_h1[:n1]]
            c1 = [float(r["close"]) for r in r_h1[:n1]]
            t1 = [int(r["time"]) for r in r_h1[:n1]]
            rng1 = [max(h1[k] - l1[k], 1e-6) for k in range(n1)]
            cur_c1 = float(r_h1[-1]["close"])

            found_h1 = None
            for i in range(n1 - 1, 11, -1):
                atr1 = sum(rng1[i - 10 : i]) / 10.0
                bp1 = abs(c1[i] - o1[i]) / rng1[i]
                sd1 = ""
                if c1[i - 1] < o1[i - 1] and c1[i] > o1[i] and bp1 >= 0.45 and c1[i] >= o1[i - 1]:
                    sd1 = "BUY"
                elif c1[i - 1] > o1[i - 1] and c1[i] < o1[i] and bp1 >= 0.45 and c1[i] <= o1[i - 1]:
                    sd1 = "SELL"
                if not sd1:
                    continue
                pw1 = l1[i] if sd1 == "BUY" else h1[i]
                broken1 = any((sd1 == "BUY" and c1[k] < pw1) or (sd1 == "SELL" and c1[k] > pw1) for k in range(i + 1, n1))
                if (sd1 == "BUY" and cur_c1 < pw1) or (sd1 == "SELL" and cur_c1 > pw1):
                    broken1 = True
                if not broken1:
                    found_h1 = {
                        "price": round(pw1, 2),
                        "direction": sd1,
                        "time": t1[i],
                        "label": f"จุดเช็ค H1 ({sd1})",
                    }
                    break
            if found_h1 is None and n1 >= 6:
                # Fallback: latest causal 2-bar H1 swing low/high
                for i in range(n1 - 3, 2, -1):
                    if l1[i] <= min(l1[i - 2 : i + 3]):
                        found_h1 = {"price": round(l1[i], 2), "direction": "BUY", "time": t1[i], "label": "จุดเช็ค H1"}
                        break
                    if h1[i] >= max(h1[i - 2 : i + 3]):
                        found_h1 = {"price": round(h1[i], 2), "direction": "SELL", "time": t1[i], "label": "จุดเช็ค H1"}
                        break
            out["h1_check"] = found_h1

            # 5. H1 Minor S/R (แนวรับ-ต้านย่อย H1: ปลายไส้ H1 สัมผัสซ้ำ >= 7 จุด, ช่วง 7-14+ จุด)
            closed_h1 = r_h1[:-1]
            tips_h1: list[tuple[float, int]] = []
            for r in closed_h1:
                rt = int(r["time"])
                tips_h1.append((float(r["low"]), rt))
                tips_h1.append((float(r["high"]), rt))
            tol_h1 = 1.8
            used_h1: list[float] = []
            h1_clusters: list[dict[str, Any]] = []
            for p_val, _rt in tips_h1:
                if any(abs(p_val - u) < 4.0 for u in used_h1):
                    continue
                uniq_h1: dict[int, float] = {}
                for p2, t2 in tips_h1:
                    if abs(p2 - p_val) <= tol_h1:
                        uniq_h1[t2] = p2
                if len(uniq_h1) >= 7:
                    avg_h1 = sum(uniq_h1.values()) / len(uniq_h1)
                    # Avoid duplicating an H4 wick frame already drawn within $3
                    if any(abs(avg_h1 - wf["price"]) <= 3.0 for wf in out["wick_frames"]):
                        continue
                    used_h1.append(avg_h1)
                    dist_h1 = abs(avg_h1 - cur_price) if cur_price > 0 else 0.0
                    if dist_h1 <= 85.0:
                        h1_clusters.append({
                            "price": round(avg_h1, 2),
                            "touches": len(uniq_h1),
                            "kind": "RES" if avg_h1 >= cur_price else "SUP",
                            "dist": dist_h1,
                        })
            h1_clusters.sort(key=lambda c: (-c["touches"], c["dist"]))
            out["h1_minor_sr"] = [
                {"price": c["price"], "touches": c["touches"], "kind": c["kind"]}
                for c in h1_clusters[:3]
            ]
    except Exception:
        pass

    _FRAME_CACHE[symbol] = {"ts": now, "data": out}
    return out
