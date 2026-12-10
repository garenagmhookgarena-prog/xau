"""Build Zone-Only LLM v4 Dataset combining Phase 3 v3 examples with
Master Wyckoff, RSI Flip, LPS, Sweep->Accum->Breakout, V-Shape, and Negative Filters.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path
import numpy as np

APP_DIR = Path(__file__).resolve().parent
HUB_DIR = APP_DIR.parent / "research_hub"
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(HUB_DIR))

from engines.llm_analyst import PER_ZONE_SYSTEM_PROMPT
from hub.core import compute_atr, load_csv, scan_touches, time_split
from research_wyckoff_rsi import compute_rsi


def _build_wyckoff_rows(tf_name: str, bars: int, horizon: int) -> tuple[list[str], list[str]]:
    df = load_csv(tf_name, bars)
    atr = compute_atr(df, 14)
    recs = scan_touches(df, atr, horizon=horizon)
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["tick_volume"].to_numpy(dtype=np.float64) if "tick_volume" in df.columns else np.ones(len(df))
    n = len(df)
    rsi = compute_rsi(c, 14)
    vol_ma = np.ones(n, dtype=np.float64)
    if n > 20:
        csum = np.cumsum(v)
        vol_ma[20:] = (csum[20:] - csum[:-20]) / 20.0

    train_lines: list[str] = []
    test_lines: list[str] = []
    split_idx = int(len(recs) * 0.8)

    for idx_r, r in enumerate(recs):
        ti = int(r["touch_idx"])
        a = max(float(r["atr"]), 0.1)
        is_dem = r["type"] == "DEMAND"
        zlo, zhi = float(r["low"]), float(r["high"])
        mid = 0.5 * (zlo + zhi)
        broke_init = bool(r.get("broke_close", False))
        b2 = int(r.get("bounce_2_atr", 0)) == 1

        # Approach
        approach = "NORMAL"
        if ti >= 8:
            avg_rng = float(np.mean(h[ti - 8 : ti] - l[ti - 8 : ti])) / a
            net_disp = abs(float(c[ti - 1] - c[ti - 8])) / a
            if avg_rng <= 0.75 and net_disp < 1.5:
                approach = "COMPRESSION"
            elif net_disp >= 2.2 or avg_rng >= 1.3:
                approach = "V_SHAPE"

        spring = (ti >= 12 and not broke_init and (
            (is_dem and ((l[ti] < np.min(l[ti - 12 : ti])) or l[ti] < zlo) and c[ti] >= zlo)
            or ((not is_dem) and ((h[ti] > np.max(h[ti - 12 : ti])) or h[ti] > zhi) and c[ti] <= zhi)
        ))
        rsi_div = False
        if ti >= 30:
            if is_dem:
                ci = ti - 2 + int(np.argmin(l[ti - 2 : ti + 1]))
                pi = (ti - 30) + int(np.argmin(l[ti - 30 : ti - 3]))
                rsi_div = l[ci] <= l[pi] + 0.15 * a and rsi[ci] >= rsi[pi] + 2.0 and rsi[pi] <= 45.0
            else:
                ci = ti - 2 + int(np.argmax(h[ti - 2 : ti + 1]))
                pi = (ti - 30) + int(np.argmax(h[ti - 30 : ti - 3]))
                rsi_div = h[ci] >= h[pi] - 0.15 * a and rsi[ci] <= rsi[pi] - 2.0 and rsi[pi] >= 55.0

        rsi_flip = False
        if not broke_init:
            for k in range(ti + 1, min(n, ti + 4)):
                if is_dem and ((rsi[k] - rsi[ti] >= 5.0) or (rsi[ti] < 50.0 <= rsi[k])):
                    rsi_flip = True
                    break
                if (not is_dem) and ((rsi[ti] - rsi[k] >= 5.0) or (rsi[ti] > 50.0 >= rsi[k])):
                    rsi_flip = True
                    break

        lps_ok = False
        if not broke_init:
            sos_b = -1
            for s in range(ti, min(n, ti + 5)):
                bd = (c[s] - o[s]) if is_dem else (o[s] - c[s])
                oz = (c[s] > zhi) if is_dem else (c[s] < zlo)
                if bd >= 0.8 * a and oz:
                    sos_b = s
                    break
            if sos_b != -1:
                for p in range(sos_b + 1, min(n, sos_b + 6)):
                    pul = (l[p] <= c[sos_b] - 0.2 * a) if is_dem else (h[p] >= c[sos_b] + 0.2 * a)
                    hld = (c[p] >= mid) if is_dem else (c[p] <= mid)
                    if pul and hld and v[p] < v[sos_b]:
                        lps_ok = True
                        break

        sw20 = (ti >= 20 and not broke_init and (
            (is_dem and l[ti] < np.min(l[ti - 20 : ti]) and c[ti] >= np.min(l[ti - 20 : ti]))
            or ((not is_dem) and h[ti] > np.max(h[ti - 20 : ti]) and c[ti] <= np.max(h[ti - 20 : ti]))
        ))
        sw_accum_brk = False
        if sw20 and ti + 5 < n:
            box_hi = float(np.max(h[ti + 1 : ti + 5]))
            box_lo = float(np.min(l[ti + 1 : ti + 5]))
            holds4 = all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 5))
            if (box_hi - box_lo) / a <= 1.8 and holds4:
                for k in range(ti + 5, min(n, ti + 11)):
                    if (is_dem and c[k] > box_hi and (c[k] - o[k]) >= 0.5 * a) or ((not is_dem) and c[k] < box_lo and (o[k] - c[k]) >= 0.5 * a):
                        sw_accum_brk = True
                        break

        holds_mid3 = (not broke_init and ti + 3 < n and all(((c[k] >= mid) if is_dem else (c[k] <= mid)) for k in range(ti + 1, ti + 4)))

        tags = []
        if spring:
            tags.append("WK_SPRING" if is_dem else "WK_UTAD")
        if rsi_div:
            tags.append("RSI_DIV")
        if rsi_flip:
            tags.append("RSI_FLIP")
        if lps_ok:
            tags.append("WK_LPS" if is_dem else "WK_LPSY")
        if sw_accum_brk:
            tags.append("SWEEP_ACCUM_BRK")
        if holds_mid3:
            tags.append("HOLDS_MID_3")
        if approach == "V_SHAPE":
            tags.append("V_SHAPE")

        neg = []
        if approach == "COMPRESSION" and not ((spring or rsi_div) and rsi_flip):
            neg.append("APPROACH_COMPRESSION")

        master_wk = ((spring or rsi_div) and rsi_flip) or lps_ok
        if not (master_wk or sw_accum_brk or spring or neg or broke_init):
            continue

        if broke_init or (neg and not b2):
            verdict = "WEAK"
            score = 52.0
            grade = "D"
            note = f"โซน {r['type']} ({tf_name}) เสี่ยงทะลุ ({', '.join(neg) if neg else 'ปิดทะลุโซน'})"
        elif (master_wk or sw_accum_brk) and b2:
            verdict = "STRONG"
            score = 86.0 if (sw_accum_brk or approach == "V_SHAPE") else 80.0
            grade = "A"
            sig_txt = "กวาดสภาพคล่องแล้วสะสมตัวเบรก (SWEEP_ACCUM_BRK)" if sw_accum_brk else ("Wyckoff LPS ย่อหลัง SOS" if lps_ok else "Wyckoff Spring/Div + RSI Flip")
            hold_txt = " ยืนกลางโซน 3 แท่ง" if holds_mid3 else ""
            note = f"โซน {r['type']} ({tf_name}) แข็งแรง: {sig_txt}{hold_txt}"
        else:
            verdict = "WATCH"
            score = 71.0
            grade = "B"
            note = f"โซน {r['type']} ({tf_name}) เกิด {'/'.join(tags[:2]) or 'การสัมผัสโซน'} รอ RSI Flip หรือแท่ง SOS ยืนยัน"

        tier = "A+ (SNIPER)" if (sw_accum_brk or (master_wk and approach == "V_SHAPE")) else ("A (MASTER_WK)" if master_wk else "B (WATCH)")
        sig_name = "SWEEP_ACCUM_BRK" if sw_accum_brk else ("WK_LPS" if lps_ok else ("MASTER_WYCKOFF" if master_wk else ""))
        payload = {
            "type": r["type"],
            "tf": tf_name,
            "sub_type": "OB",
            "low": round(zlo, 3),
            "high": round(zhi, 3),
            "score": score,
            "grade": grade,
            "high_bounce": verdict == "STRONG",
            "width_atr": round((zhi - zlo) / a, 2),
            "bias": "BULLISH" if is_dem else "BEARISH",
            "aligned": True,
            "vp_in_va": True,
            "sweep": bool(spring or sw20),
            "displacement": bool(lps_ok or sw_accum_brk),
            "mss": bool(master_wk),
            "status": "TESTED" if not broke_init else "WEAKENED",
            "signal_tier": tier,
            "signal_name": sig_name,
            "signal_tags": tags[:6],
            "negative_filters": neg,
            "approach": approach,
        }
        row = [
            {"role": "system", "content": PER_ZONE_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))},
            {"role": "assistant", "content": json.dumps({"verdict": verdict, "note": note}, ensure_ascii=False)},
        ]
        line = json.dumps(row, ensure_ascii=False)
        if idx_r < split_idx:
            train_lines.append(line)
        else:
            test_lines.append(line)

    return train_lines, test_lines


def main() -> None:
    rng = random.Random(42)
    tr_m5, te_m5 = _build_wyckoff_rows("M5", 50000, 48)
    tr_m15, te_m15 = _build_wyckoff_rows("M15", 15000, 32)
    wk_train = tr_m5 + tr_m15
    wk_test = te_m5 + te_m15

    # Include sampled Phase 3 v3 examples for broad Zone-Only schema coverage
    v3_tr_path = HUB_DIR / "phase3" / "results" / "artifacts" / "zone_llm_train_v3.jsonl"
    v3_te_path = HUB_DIR / "phase3" / "results" / "artifacts" / "zone_llm_test_v3.jsonl"
    v3_tr = v3_tr_path.read_text(encoding="utf-8").splitlines() if v3_tr_path.exists() else []
    v3_te = v3_te_path.read_text(encoding="utf-8").splitlines() if v3_te_path.exists() else []

    rng.shuffle(v3_tr)
    rng.shuffle(v3_te)
    all_train = wk_train + v3_tr[: min(1500, len(v3_tr))]
    all_test = wk_test + v3_te[: min(400, len(v3_te))]
    rng.shuffle(all_train)

    ds_dir = APP_DIR / "datasets"
    ds_dir.mkdir(parents=True, exist_ok=True)
    (ds_dir / "zone_llm_train_v4.jsonl").write_text("\n".join(all_train), encoding="utf-8")
    (ds_dir / "zone_llm_test_v4.jsonl").write_text("\n".join(all_test), encoding="utf-8")
    print(f"Built v4 dataset: train={len(all_train)} (Wyckoff/Sweep={len(wk_train)}), test={len(all_test)} (Wyckoff/Sweep={len(wk_test)})")


if __name__ == "__main__":
    main()
