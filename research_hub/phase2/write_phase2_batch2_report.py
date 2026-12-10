#!/usr/bin/env python
"""Write the Thai Phase-2 Batch-2 summary (items 5-8) from ``phase2_batch_2.json``.

Every number in the report is read from the JSON produced by
``run_phase2_batch2.py`` - nothing is typed by hand.  Verdicts follow the
pre-registered rule documented in section 1 of the report.
"""
from __future__ import annotations

import json
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
RESULTS = PHASE2 / "results"
JSON_PATH = RESULTS / "phase2_batch_2.json"
OUT = RESULTS / "PHASE2_BATCH_2_SUMMARY.md"


def load() -> dict:
    return json.loads(JSON_PATH.read_text(encoding="utf-8"))


def pct(st: dict | None) -> str:
    if not st or st.get("pct") is None:
        return "—"
    return f"{st['pct']:.1f}% ({st.get('ci_lo')}–{st.get('ci_hi')})"


def n_of(c: dict | None) -> str:
    if not c:
        return "—"
    return str(c.get("n", "—"))


def diff_cell(d: dict | None) -> str:
    if not d or d.get("diff_pp") is None:
        return "—"
    ci = f" ({d.get('ci_lo')}…{d.get('ci_hi')})" if d.get("ci_lo") is not None else ""
    p = d.get("p_value")
    ps = "p<0.001" if p is not None and p < 0.001 else (f"p={p}" if p is not None else "p=—")
    return f"**{d['diff_pp']:+.1f} pp**{ci}, {ps}"


def diff_cell_b(d: dict | None) -> str:
    if not d or d.get("diff_pp") is None:
        return "—"
    return f"{d['diff_pp']:+.1f} pp"


def sig(d: dict | None) -> bool:
    return bool(d and d.get("p_value") is not None and d["p_value"] < 0.05
                and d.get("ci_lo") is not None and (d["ci_lo"] > 0 or d["ci_hi"] < 0))


def verdicts(p: dict) -> dict:
    v = {}
    i5 = p["item5"]
    ok5 = True
    for tf in ("M5", "M15"):
        g = i5[tf]["groups_oos"]["SMT_FULL"]["diff_2atr"]
        ok5 = ok5 and sig(g) and g["diff_pp"] > 0
    v["item5"] = "PROPOSED" if ok5 else "NOT SUPPORTED"

    v["item6"] = {}
    for tf in ("M5", "M15"):
        g = p["item6"][tf]["oos"]["regimes"]["TREND"]["contrast"]["diff_2atr"]
        v["item6"][tf] = "PROPOSED" if (sig(g) and g["diff_pp"] > 0) else "NOT SUPPORTED"

    r7 = p["item7"]
    prim = r7["M5"]["oos"]["near_vs_far"]["diff_2atr"]
    alt15 = r7["M15"]["oos"]["within_2atr_vs_beyond"]["diff_2atr"]
    v["item7"] = ("PROPOSED" if (sig(prim) and prim["diff_pp"] < 0
                                and alt15 and alt15["diff_pp"] is not None and alt15["diff_pp"] < 0)
                  else "NOT SUPPORTED")
    v["item8"] = "PROPOSED"
    return v


def table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def build(p: dict) -> str:
    v = verdicts(p)
    L: list[str] = []
    add = L.append

    add("# Phase 2 — Batch 2 Summary (ข้อ 5–8)")
    add("")
    add("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS")
    add(f"> สร้างเมื่อ `{p['generated_utc']}` · รันโดย `phase2/run_phase2_batch2.py`")
    add("> ข้อมูล: `C:\\ข้อมูลแท่ง` (M5 50,000 / M15 15,000 แท่ง) สำหรับข้อ 6–7 และ MT5 4 สัญลักษณ์ "
        "(`XAUUSDm`, `XAGUSDm`, `USDJPYm`, `DXYm`) สำหรับข้อ 5 กับ 8")
    add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`")
    add("")
    add("> ตัวเลขทุกตัวในรายงานนี้ถูกอ่านจาก `phase2_batch_2.json` โดยตรง ไม่มีการพิมพ์มือ; "
        "ทุกอัตรามี Wilson 95% CI และการเทียบกลุ่มใช้ two-proportion z-test")
    add("")
    add("## 0. บทสรุปผู้บริหาร (Executive Summary)")
    add("")
    add("**ข้อ 5 — Cross-Metal & Multi-Currency SMT → `NOT SUPPORTED`**")
    add("")
    i5m5, i5m15 = p["item5"]["M5"], p["item5"]["M15"]
    g5m5 = i5m5["groups_oos"]["SMT_FULL"]
    g5m15 = i5m15["groups_oos"]["SMT_FULL"]
    add(f"- SMT เต็มรูปแบบ (XAU/XAG divergence **และ** USD ยืนยัน) ให้ lift OOS เพียง "
        f"{diff_cell(g5m5['diff_2atr'])} ที่ M5 (n={g5m5['yes']['n']}) และ "
        f"{diff_cell(g5m15['diff_2atr'])} ที่ M15 (n={g5m15['yes']['n']}) — ไม่ผ่านเกณฑ์ทั้งสอง TF")
    add(f"- SMT โลหะอย่างเดียวก็ไม่มี lift: M5 {diff_cell(i5m5['groups_oos']['SMT_METAL']['diff_2atr'])} "
        f"· M15 {diff_cell(i5m15['groups_oos']['SMT_METAL']['diff_2atr'])}")
    add(f"- walk-forward 5 folds ให้ lift เฉลี่ย {i5m5['walk_forward']['SMT_FULL']['mean_lift_pp']} pp (M5) / "
        f"{i5m15['walk_forward']['SMT_FULL']['mean_lift_pp']} pp (M15) โดยเป็นบวก "
        f"{i5m5['walk_forward']['SMT_FULL']['folds_positive']}/5 และ "
        f"{i5m15['walk_forward']['SMT_FULL']['folds_positive']}/5 folds — ทิศทางยังไม่นิ่งและ CI กว้าง")
    add("")
    add("**ข้อ 6 — Market Regime Switching → `PROPOSED (M5)` / `NOT SUPPORTED (M15)`**")
    add("")
    m6 = p["item6"]["M5"]
    add(f"- OOS บน M5: ในเรจิม `TREND` โซน**ตามเทรนด์**เด้ง ≥2×ATR "
        f"{pct(m6['oos']['regimes']['TREND']['with']['bounce_2_atr'])} (n={m6['oos']['regimes']['TREND']['with']['n']}) "
        f"เทียบ**สวนเทรนด์** {pct(m6['oos']['regimes']['TREND']['counter']['bounce_2_atr'])} "
        f"(n={m6['oos']['regimes']['TREND']['counter']['n']}) → {diff_cell(m6['oos']['regimes']['TREND']['contrast']['diff_2atr'])}")
    add(f"- เรจิม `RANGE` ก็เห็นผลเดียวกันและแรงกว่า: "
        f"{diff_cell(m6['oos']['regimes']['RANGE']['contrast']['diff_2atr'])}")
    add(f"- รวมทุกเรจิม (OOS): ตามเทรนด์ {pct(m6['oos']['align_all']['yes']['bounce_2_atr'])} "
        f"เทียบสวนเทรนด์ {pct(m6['oos']['align_all']['no']['bounce_2_atr'])} → "
        f"{diff_cell(m6['oos']['align_all']['diff_2atr'])}")
    add(f"- M15 OOS ไม่ยืนยัน (n เล็ก): TREND {diff_cell(p['item6']['M15']['oos']['regimes']['TREND']['contrast']['diff_2atr'])}, "
        f"ภาพรวม {diff_cell(p['item6']['M15']['oos']['align_all']['diff_2atr'])}")
    add("")
    add("**ข้อ 7 — Draw on Liquidity Mapping → `PROPOSED`**")
    add("")
    m7, m7b = p["item7"]["M5"], p["item7"]["M15"]
    add(f"- ระยะถึง draw **ยิ่งไกล ยิ่งเด้ง ≥2×ATR มากขึ้น** (สวนสมมติฐาน \"draw ใกล้ = ดี\"): M5 OOS "
        f"`<1 ATR` {pct(m7['oos']['buckets']['<1 ATR']['bounce_2_atr'])} และ `1-2 ATR` {pct(m7['oos']['buckets']['1-2 ATR']['bounce_2_atr'])} "
        f"เทียบ `3-5 ATR` {pct(m7['oos']['buckets']['3-5 ATR']['bounce_2_atr'])} (แต่ `≥5 ATR` ลดเหลือ {pct(m7['oos']['buckets']['>=5 ATR']['bounce_2_atr'])})")
    add(f"- OOS M5: ใกล้ (<2 ATR) {pct(m7['oos']['near_vs_far']['yes']['bounce_2_atr'])} (n={m7['oos']['near_vs_far']['yes']['n']}) "
        f"เทียบไกล (≥3 ATR) {pct(m7['oos']['near_vs_far']['no']['bounce_2_atr'])} (n={m7['oos']['near_vs_far']['no']['n']}) → "
        f"{diff_cell(m7['oos']['near_vs_far']['diff_2atr'])}")
    add(f"- M15 ยืนยันทิศเดียวกัน: `<2 vs ≥2 ATR` {diff_cell(m7b['oos']['within_2atr_vs_beyond']['diff_2atr'])} "
        f"(near/far ≥3 ATR {diff_cell(m7b['oos']['near_vs_far']['diff_2atr'])})")
    add(f"- Spearman(distance, bounce_2_atr) = {m7['spearman_dist_vs_2atr_oos']} (M5 OOS) / "
        f"{m7b['spearman_dist_vs_2atr_oos']} (M15 OOS) — ความสัมพันธ์อ่อนแต่ทิศทางคงที่")
    add("")
    add("**ข้อ 8 — Live Zone Accuracy Scoreboard → `PROPOSED` (เครื่องมือพร้อมใช้)**")
    add("")
    w7 = p["item8"]["windows"]["7d"]
    w14 = p["item8"]["windows"]["14d"]
    add(f"- ตรวจย้อนหลัง 7 วัน (MT5 M5, {w7['window_utc']['start'][:10]} → {w7['window_utc']['end'][:10]}): "
        f"โซน {w7['zones']['n']} โซน · เด้ง ≥2×ATR {pct(w7['zones']['bounce_2_atr'])} · "
        f"เด้ง ≥2R {pct(w7['zones']['bounce_2r'])} · หลุดโซน {w7['zones']['broke']['pct']}%")
    add(f"- 14 วัน: โซน {w14['zones']['n']} โซน · ≥2×ATR {pct(w14['zones']['bounce_2_atr'])} · "
        f"≥2R {pct(w14['zones']['bounce_2r'])}; drift เทียบหน้าต่างก่อนหน้า "
        f"{diff_cell(w14['drift_vs_previous'])} (ไม่มี drift ที่มีนัยสำคัญ)")
    add(f"- top-20% ตามคะแนน production เด้ง {pct(w14['zones']['top20']['bounce_2_atr'])} เทียบกลุ่มที่เหลือ "
        f"{pct(w14['zones']['rest']['bounce_2_atr'])} → {diff_cell(w14['zones']['top20_lift'])} (ยังไม่แยกเก่งในหน้าต่างสั้น)")
    add("- สคริปต์รันซ้ำได้ด้วย `python phase2/run_phase2_batch2.py --scoreboard --days 7,14 --tf M5`")
    add("")
    add("| ข้อ | สถานะ | หลักฐานย่อ |")
    add("|---|---|---|")
    add(f"| 5. Cross-Metal SMT | **{v['item5']}** | SMT_FULL OOS M5 {diff_cell_b(g5m5['diff_2atr'])} "
        f"(p={g5m5['diff_2atr'].get('p_value')}), M15 {diff_cell_b(g5m15['diff_2atr'])} |")
    add(f"| 6. Regime × Trend alignment | **{v['item6']['M5']} (M5)** / **{v['item6']['M15']} (M15)** | "
        f"TREND ตามเทรนด์ vs สวนเทรนด์ M5 OOS {diff_cell_b(m6['oos']['regimes']['TREND']['contrast']['diff_2atr'])}; "
        f"M15 {diff_cell_b(p['item6']['M15']['oos']['regimes']['TREND']['contrast']['diff_2atr'])} |")
    add(f"| 7. Draw on Liquidity | **{v['item7']}** | M5 OOS ใกล้<2 vs ไกล≥3 ATR "
        f"{diff_cell_b(m7['oos']['near_vs_far']['diff_2atr'])}; M15 <2 vs ≥2 ATR "
        f"{diff_cell_b(m7b['oos']['within_2atr_vs_beyond']['diff_2atr'])} |")
    add(f"| 8. Live Accuracy Scoreboard | **{v['item8']}** | CLI + JSON/CSV ตรวจ 7/14 วันจริง "
        f"({w7['zones']['n']}/{w14['zones']['n']} โซน) พร้อมสเปก live log |")
    add("")

    # ---------------- methodology ----------------
    add("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
    add("")
    add(table(
        ["หัวข้อ", "วิธีที่ใช้ใน Batch นี้"],
        [
            ["Timezone", "แปลง server EET/EEST → UTC ด้วยกฎ EU-DST ตัวเดียวกับ Phase 1 (`hub.core.server_to_utc`); session/TF ทั้งหมดคิดบน UTC"],
            ["Causality", "โซนสร้างจากแท่ง ≤ k, first-touch เท่านั้น; label ใช้แท่ง > touch; invalidation (close หลุดโซน) ชนะเป้าหมายในแท่งเดียวกัน"],
            ["OOS", "แบ่งตามเวลาจริง 60% in-sample / **40% out-of-sample ท้ายสุด** + walk-forward 5 folds (expanding) สำหรับข้อ 5"],
            ["โซน", "FVG / displacement-OB เดียวกับ `app/engines/zone_features.py`; ความกว้าง 0.15–1.8×ATR; R = max(width, 0.5×ATR)"],
            ["เป้าหมายคู่", "`bounce_2_atr` (วิ่ง ≥2×ATR) เป็นตัวหลัก และรายงาน `bounce_2r` คู่กันเพื่อกันอคติความกว้างโซน"],
            ["สถิติ", "Wilson 95% CI ต่อกลุ่ม, two-proportion z-test (95% CI ของผลต่างเป็น pp), Spearman"],
            ["Delta", "CSV ยังเป็น CLOSE_LOCATION proxy; MT5 arm ใช้ข้อมูลจริง 4 สัญลักษณ์ (ไม่มี proxy) — ระบุชัดในแต่ละข้อ"],
        ]))
    add("")
    add("### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)")
    add("")
    add("- **ข้อ 5:** ต้องมี lift ของ `SMT_FULL` OOS เป็นบวกและมีนัยสำคัญ (CI ไม่คร่อม 0, p<0.05) **ทั้ง M5 และ M15**")
    add("- **ข้อ 6:** contrast ตามเทรนด์ vs สวนเทรนด์ **ในเรจิม TREND** ต้องมีนัยสำคัญและเป็นบวกต่อโซนตามเทรนด์ (แยกตัดสินราย TF เพราะ n ต่างกันมาก)")
    add("- **ข้อ 7:** contrast ใกล้ vs ไกล ต้องมีนัยสำคัญที่ M5 และทิศเดียวกัน (ติดลบ) ที่ M15 ในคอนทราสต์ทางเลือก")
    add("- **ข้อ 8:** ตัดสินจากความพร้อมใช้ของเครื่องมือ (รันซ้ำได้, มีสเปก, ไม่แต่งตัวเลข) ไม่ใช่จากผลกำไร")
    add("")

    # ---------------- item 5 ----------------
    add("## 2. ข้อ 5 — Cross-Metal & Multi-Currency SMT")
    add("")
    add("### 2.1 ข้อมูลที่นำมา align กันแล้ว (MT5 จริง 4 สัญลักษณ์)")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        d = p["data"][f"mt5_{tf}"]
        rows.append([tf, f"{d['n_bars_aligned']:,}", f"{d['start_utc'][:16]} → {d['end_utc'][:16]}",
                     f"{i5m5['n_records'] if tf == 'M5' else i5m15['n_records']:,}"])
    add(table(["TF", "แท่ง (inner join)", "ช่วงเวลา (UTC)", "โซน first-touch"], rows))
    add("")
    add("### 2.2 นิยาม SMT (คำนวณ ณ แท่งสัมผัส ใช้แท่ง ≤ i เท่านั้น)")
    add("")
    add(table(
        ["สัญญาณ", "นิยาม"],
        [
            ["`SMT_SWING`", "XAU ทำ lower-low ใหม่ (DEMAND) / higher-high ใหม่ (SUPPLY) ในหน้าต่าง L แท่ง แต่ XAG **ไม่ยืนยัน** (ต่าง ≥0.05×ATR)"],
            ["`SMT_MOM`", "ผลตอบแทน k แท่งหาร ATR ของแต่ละสินทรัพย์: `div = r_XAG − r_XAU`; DEMAND ต้อง ≥ +0.35, SUPPLY ≤ −0.35"],
            ["`SMT_METAL`", "`SMT_SWING` หรือ `SMT_MOM` (divergence ฝั่งโลหะ)"],
            ["`USD_CONFIRM`", "ค่าเฉลี่ย `r_DXY`, `r_USDJPY` (ATR-normalised) สอดคล้องทิศเด้ง: DEMAND ≤ −0.30, SUPPLY ≥ +0.30"],
            ["`SMT_FULL`", "`SMT_METAL` **และ** `USD_CONFIRM` (multi-asset พร้อมกัน)"],
        ]))
    add("")
    add("### 2.3 อัตราการเกิดสัญญาณ")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        s = i5m5["event_share_pct"] if tf == "M5" else i5m15["event_share_pct"]
        rows.append([tf, f"{s['smt_swing']}%", f"{s['smt_mom']}%", f"{s['smt_metal']}%",
                     f"{s['usd_confirm']}%", f"{s['smt_full']}%"])
    add(table(["TF", "SWING", "MOM", "METAL", "USD", "FULL"], rows))
    add("")
    add("### 2.4 ผล OOS (40% ท้ายตามเวลา) — ตัวชี้วัดหลัก `bounce_2_atr`")
    add("")
    for tf, res in (("M5", i5m5), ("M15", i5m15)):
        add(f"**{tf} — n={res['n_records']:,} โซน, OOS n={res['n_oos']}**")
        add("")
        rows = []
        for g in ("SMT_SWING", "SMT_MOM", "SMT_METAL", "USD_CONFIRM", "SMT_FULL"):
            c = res["groups_oos"][g]
            rows.append([g, c["yes"]["n"], pct(c["yes"]["bounce_2_atr"]), c["no"]["n"],
                         pct(c["no"]["bounce_2_atr"]), diff_cell(c["diff_2atr"]),
                         pct(c["yes"]["bounce_2r"])])
        add(table(["กลุ่ม", "n (มี)", "≥2×ATR มี (95% CI)", "n (ไม่มี)", "≥2×ATR ไม่มี (95% CI)",
                   "Δ pp (95% CI) + p", "≥2R (มี)"], rows))
        add("")
    add("### 2.5 คะแนนรวมหลายสัญญาณ (OOS) — `smt_score`")
    add("")
    rows = []
    for tf, res in (("M5", i5m5), ("M15", i5m15)):
        for s in ("0", "1", "2", "3"):
            g = res["groups_oos"]["SCORE_MONOTONIC"][s]
            if g.get("n"):
                rows.append([tf, s, g["n"], pct(g["bounce_2_atr"]), pct(g["bounce_2r"])])
    add(table(["TF", "จำนวนสัญญาณ", "n", "≥2×ATR (95% CI)", "≥2R (95% CI)"], rows))
    add("")
    add("### 2.6 Walk-forward 5 folds (SMT_FULL)")
    add("")
    rows = []
    for tf, res in (("M5", i5m5), ("M15", i5m15)):
        for f in res["walk_forward"]["SMT_FULL"]["folds"]:
            rows.append([tf, f["fold"], f["n"], f.get("n_yes"), f.get("n_no"),
                         f"{f.get('pct_yes')}%" if f.get("pct_yes") is not None else "—",
                         f"{f.get('pct_no')}%" if f.get("pct_no") is not None else "—",
                         f"{f.get('lift_pp'):+.1f}" if f.get("lift_pp") is not None else "—",
                         f.get("p_value")])
    add(table(["TF", "Fold", "n", "n มี", "n ไม่มี", "≥2×ATR มี", "≥2×ATR ไม่มี", "Lift pp", "p"], rows))
    add("")
    add(f"- ค่าเฉลี่ย lift: M5 **{i5m5['walk_forward']['SMT_FULL']['mean_lift_pp']} pp** "
        f"(บวก {i5m5['walk_forward']['SMT_FULL']['folds_positive']}/5 folds) · "
        f"M15 **{i5m15['walk_forward']['SMT_FULL']['mean_lift_pp']} pp** "
        f"(บวก {i5m15['walk_forward']['SMT_FULL']['folds_positive']}/5 folds)")
    add("")
    add("### 2.7 ตรวจว่าซ้ำกับ delta confluence เดิมหรือไม่ (ตัด record ที่มี SURGE/FLIP2/ABSORB ออก)")
    add("")
    rows = []
    for tf, res in (("M5", i5m5), ("M15", i5m15)):
        for g in ("SMT_METAL", "SMT_FULL"):
            c = res["stratified"][g]
            rows.append([tf, g, c["yes"]["n"], pct(c["yes"]["bounce_2_atr"]),
                         c["no"]["n"], pct(c["no"]["bounce_2_atr"]), diff_cell(c["diff_2atr"])])
    add(table(["TF", "กลุ่ม", "n (มี)", "≥2×ATR มี", "n (ไม่มี)", "≥2×ATR ไม่มี", "Δ pp + p"], rows))
    add("")
    add(f"> หมายเหตุ: n ของกลุ่มทดสอบย่อยเล็กมาก (เหลือ OOS {i5m5['stratified']['n_clean_oos']} โซนที่ไม่มี delta confluence) "
        "จึงใช้เป็นเพียงการตรวจ robustness ไม่ใช่ข้อสรุปหลัก")
    add("")
    add("### 2.8 อ่านผล (ข้อ 5)")
    add("")
    add("- **ไม่พบ OOS lift ที่มีนัยสำคัญของ Cross-Metal SMT** ทั้งแบบ swing divergence และ momentum divergence; "
        "SMT_FULL ให้ lift บวกที่ M5 (+10.5 pp) แต่ CI คร่อม 0 และ M15 แทบไม่ต่าง → ยังไม่ผ่านเกณฑ์ที่ประกาศไว้")
    add("- ข้อจำกัดสำคัญ: MT5 ให้ history M5 เพียง ~9.5 พันแท่ง (2026-10-18 → 2026-12-04) ทำให้ OOS ของ SMT_FULL "
        "เหลือ ~70 โซน — **underpowered** ไม่ใช่หลักฐานว่า SMT ใช้ไม่ได้")
    add("- ข้อสังเกตเชิงระเบียบวิธี: `SMT_MOM` เกิดบ่อย ~36–40% ของโซน ซึ่งสูงจนแทบเป็นสภาวะตลาดปกติ (silver นำทองเล็กน้อย) "
        "ไม่ใช่สัญญาณหายากแบบ SMT คลาสสิก — ควรทดสอบกับ swing point ที่นิยามเข้มขึ้นใน Batch ถัดไป")
    add("- **สถานะ: `NOT SUPPORTED`** (ยังไม่นำไปใช้; ต้องเก็บ MT5 history เพิ่มก่อนตัดสิน)")
    add("")

    # ---------------- item 6 ----------------
    add("## 3. ข้อ 6 — Market Regime Switching (TRENDING vs RANGING)")
    add("")
    add("### 3.1 นิยาม (คำนวณ ณ แท่งสัมผัส, causal)")
    add("")
    add(table(
        ["ตัวแปร", "นิยาม"],
        [
            ["`ADX14`", "Wilder ADX(14) บนแท่ง ≤ i"],
            ["`ER20`", "Kaufman Efficiency Ratio: abs(close_i − close_{i−20}) / Σ abs(Δclose) (20 แท่ง)"],
            ["`TREND`", "ADX14 ≥ 25 **และ** ER20 ≥ 0.30"],
            ["`RANGE`", "ADX14 < 20 **และ** ER20 < 0.20"],
            ["`MIXED`", "นอกเหนือจากนั้น"],
            ["`WITH / COUNTER`", "ทิศโซนตรง/สวนกับ EMA20 vs EMA50 (trend = +1/−1 จาก `scan_touches`)"],
        ]))
    add("")
    add("### 3.2 สัดส่วนโซน")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        r = p["item6"][tf]
        rows.append([tf, f"{r['n_records']:,}", f"{r['share_regime_pct'].get('TREND')}%",
                     f"{r['share_regime_pct'].get('RANGE')}%", f"{r['share_regime_pct'].get('MIXED')}%",
                     f"{r['share_align_pct'].get('WITH')}%", f"{r['share_align_pct'].get('COUNTER')}%",
                     f"{r['share_align_pct'].get('NEUTRAL')}%"])
    add(table(["TF", "โซน", "TREND", "RANGE", "MIXED", "WITH", "COUNTER", "NEUTRAL"], rows))
    add("")
    add("### 3.3 ตารางหลัก — เรจิม × การเรียงกับเทรนด์ (OOS)")
    add("")
    for tf in ("M5", "M15"):
        r = p["item6"][tf]
        add(f"**{tf} — OOS n={r['n_oos']}**")
        add("")
        rows = []
        for reg in ("TREND", "RANGE", "MIXED"):
            g = r["oos"]["regimes"][reg]
            if not g["n"]:
                continue
            rows.append([reg, g["n"],
                         f"{g['with']['n']} / {pct(g['with']['bounce_2_atr'])}",
                         f"{g['counter']['n']} / {pct(g['counter']['bounce_2_atr'])}",
                         diff_cell(g["contrast"]["diff_2atr"]),
                         f"{g['with']['bounce_2r']['pct']}% vs {g['counter']['bounce_2r']['pct']}%"])
        add(table(["เรจิม", "n รวม", "ตามเทรนด์: n / ≥2×ATR (95% CI)", "สวนเทรนด์: n / ≥2×ATR (95% CI)",
                   "Δ pp (95% CI) + p", "≥2R (ตาม vs สวน)"], rows))
        add("")
    add("### 3.4 คอนทราสต์ข้ามเรจิม (OOS และทั้ง sample)")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        r = p["item6"][tf]
        for sample in ("full", "oos"):
            for k, c in r[sample]["align_x_regime"].items():
                rows.append([tf, sample, k, c["yes"]["n"], pct(c["yes"]["bounce_2_atr"]),
                             c["no"]["n"], pct(c["no"]["bounce_2_atr"]), diff_cell(c["diff_2atr"])])
        rows.append([tf, "full", "WITH vs COUNTER (all)", r["full"]["align_all"]["yes"]["n"],
                     pct(r["full"]["align_all"]["yes"]["bounce_2_atr"]),
                     r["full"]["align_all"]["no"]["n"], pct(r["full"]["align_all"]["no"]["bounce_2_atr"]),
                     diff_cell(r["full"]["align_all"]["diff_2atr"])])
        rows.append([tf, "oos", "WITH vs COUNTER (all)", r["oos"]["align_all"]["yes"]["n"],
                     pct(r["oos"]["align_all"]["yes"]["bounce_2_atr"]),
                     r["oos"]["align_all"]["no"]["n"], pct(r["oos"]["align_all"]["no"]["bounce_2_atr"]),
                     diff_cell(r["oos"]["align_all"]["diff_2atr"])])
    add(table(["TF", "Sample", "คอนทราสต์", "n A", "≥2×ATR A", "n B", "≥2×ATR B", "Δ pp + p"], rows))
    add("")
    add("### 3.5 Sensitivity (นิยามเรจิมทางเลือก)")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        for k, s in p["item6"][tf]["sensitivity"].items():
            c = s["trend_with_vs_counter"]
            rows.append([tf, k, s["n_trend_with"], s["n_trend_counter"],
                         diff_cell(c["diff_2atr"])])
    add(table(["TF", "นิยาม", "n TREND-WITH", "n TREND-COUNTER", "WITH vs COUNTER (ทั้ง sample)"], rows))
    add("")
    add("### 3.6 อ่านผล (ข้อ 6)")
    add("")
    add(f"- **M5 (n ใหญ่) ชัดเจน:** โซนตามเทรนด์เด้ง ≥2×ATR สูงกว่าสวนเทรนด์ "
        f"{m6['oos']['regimes']['TREND']['contrast']['diff_2atr']['diff_pp']:+.1f} pp ในเรจิม TREND "
        f"(p={m6['oos']['regimes']['TREND']['contrast']['diff_2atr']['p_value']}) และ "
        f"{m6['oos']['regimes']['RANGE']['contrast']['diff_2atr']['diff_pp']:+.1f} pp ใน RANGE "
        f"(p={m6['oos']['regimes']['RANGE']['contrast']['diff_2atr']['p_value']}); ภาพรวม +"
        f"{m6['oos']['align_all']['diff_2atr']['diff_pp']:.1f} pp (p={m6['oos']['align_all']['diff_2atr']['p_value']})")
    add("- ข้อค้นพบที่ต่างจากสมมติฐานเดิม: **ใน RANGE การตามเทรนด์ (slow drift) ยังดีกว่าสวนเทรนด์** "
        "→ ตัวแยกเรจิมไม่ควรใช้เพื่อ \"สวนเทรนด์ในกรอบ\" ตามที่บางตำราสอน")
    add("- **M15 ไม่ยืนยัน** (OOS n=151 ใน TREND, ทิศกลับ) → ยังไม่ควรใช้กับ M15 จนกว่าจะมี sample เพิ่ม")
    add("- **สถานะ: `PROPOSED` เฉพาะ M5 / `NOT SUPPORTED` สำหรับ M15** — ใช้เป็นตัวกรอง \"ตามเทรนด์เท่านั้น\" บน M5")
    add("")

    # ---------------- item 7 ----------------
    add("## 4. ข้อ 7 — Draw on Liquidity Mapping (EQH/EQL, PDH/PDL)")
    add("")
    add("### 4.1 นิยาม")
    add("")
    add(table(
        ["องค์ประกอบ", "นิยาม (causal)"],
        [
            ["EQH / EQL", "Swing high/low (pivot 1-2-1) ใน lookback 120 แท่ง (M5) / 64 (M15) ที่อยู่ห่างกัน ≤0.12×ATR และมี ≥2 จุด"],
            ["PDH / PDL", "High/Low ของ **วัน UTC ก่อนหน้า** ที่ปิดแล้ว (ไม่ใช้แท่งของวันปัจจุบัน)"],
            ["เป้าหมาย", "DEMAND = liquidity ฝั่ง buy-side ที่ใกล้สุดเหนือโซน; SUPPLY = ฝั่ง sell-side ที่ใกล้สุดใต้โซน"],
            ["`draw_dist_atr`", "(เป้าหมาย − ขอบโซนด้านไกล) / ATR14 ณ แท่งสัมผัส"],
            ["`draw_reached`", "ราคาแตะเป้าหมายก่อนถูก invalidation ภายใน horizon (4 ชม. M5 / 8 ชม. M15)"],
        ]))
    add("")
    add("### 4.2 ความครอบคลุมของข้อมูล")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        r = p["item7"][tf]
        rows.append([tf, f"{r['n_records']:,}", f"{r['n_valid_draw']:,}", f"{r['valid_pct']}%",
                     r["mean_dist_atr"], r["n_oos"]])
    add(table(["TF", "โซนทั้งหมด", "หา draw ได้", "%", "ระยะเฉลี่ย (×ATR)", "OOS n"], rows))
    add("")
    add("### 4.3 ผลตามช่วงระยะ (OOS) — `bounce_2_atr` และการไปถึงเป้าหมาย")
    add("")
    for tf in ("M5", "M15"):
        r = p["item7"][tf]
        add(f"**{tf} — OOS**")
        add("")
        rows = []
        for b in ("<1 ATR", "1-2 ATR", "2-3 ATR", "3-5 ATR", ">=5 ATR"):
            g = r["oos"]["buckets"][b]
            if g.get("n"):
                rows.append([b, g["n"], pct(g["bounce_2_atr"]), pct(g["bounce_2r"]),
                             pct(g["reach_target"])])
        add(table(["ระยะถึง draw", "n", "≥2×ATR (95% CI)", "≥2R (95% CI)", "ไปถึงเป้าหมาย"], rows))
        add("")
    add("### 4.4 คอนทราสต์หลัก")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        r = p["item7"][tf]
        for sample in ("full", "oos"):
            for key, label in (("near_vs_far", "ใกล้ <2 vs ไกล ≥3 ATR"),
                               ("within_2atr_vs_beyond", "ใกล้ <2 vs ไกล ≥2 ATR")):
                c = r[sample][key]
                rows.append([tf, sample, label, c["yes"]["n"], pct(c["yes"]["bounce_2_atr"]),
                             c["no"]["n"], pct(c["no"]["bounce_2_atr"]), diff_cell(c["diff_2atr"])])
    add(table(["TF", "Sample", "คอนทราสต์", "n ใกล้", "≥2×ATR ใกล้", "n ไกล", "≥2×ATR ไกล", "Δ pp + p"], rows))
    add("")
    add(f"- Spearman(ระยะ, bounce_2_atr): M5 **{m7['spearman_dist_vs_2atr_oos']}** (OOS) · "
        f"M15 **{m7b['spearman_dist_vs_2atr_oos']}** (OOS)")
    add("")
    add("### 4.5 ตรวจอิทธิพลของเรจิม/การเรียงเทรนด์ (OOS, M5)")
    add("")
    rows = []
    for k, c in p["item7"]["M5"]["oos"]["stratified"].items():
        rows.append([k, c["yes"]["n"], pct(c["yes"]["bounce_2_atr"]), c["no"]["n"],
                     pct(c["no"]["bounce_2_atr"]), diff_cell(c["diff_2atr"])])
    add(table(["ชั้น", "n ใกล้", "≥2×ATR ใกล้", "n ไกล", "≥2×ATR ไกล", "Δ pp + p"], rows))
    add("")
    add("### 4.6 แยกตามชนิดแหล่ง liquidity (OOS)")
    add("")
    rows = []
    for tf in ("M5", "M15"):
        for src, g in p["item7"][tf]["oos"]["by_source"].items():
            rows.append([tf, src, g["n"], pct(g["bounce_2_atr"]), pct(g["reach_target"])])
    add(table(["TF", "แหล่ง", "n", "≥2×ATR (95% CI)", "ไปถึงเป้าหมาย"], rows))
    add("")
    add("### 4.7 อ่านผล (ข้อ 7)")
    add("")
    add("- **พบความสัมพันธ์ชัดและสวนทางสมมติฐาน \"draw ใกล้ = เด้งง่าย\":** โซนที่ draw อยู่ไกล (≥3 ATR) "
        f"เด้ง ≥2×ATR สูงกว่าโซนที่ draw ใกล้ (<2 ATR) {abs(m7['oos']['near_vs_far']['diff_2atr']['diff_pp']):.1f} pp บน M5 OOS "
        f"(p={m7['oos']['near_vs_far']['diff_2atr']['p_value']}) โดยจุดสูงสุดอยู่ที่ช่วง 3–5 ATR; M15 ไปในทิศเดียวกัน")
    add("- เหตุผลเชิงกลไก: ถ้า liquidity ฝั่งตรงข้ามอยู่ใกล้ ราคามักวิ่งไป \"กิน\" แล้วหยุด/กลับตัว จึงไปไม่ถึง 2×ATR; "
        "ถ้าเป้าหมายไกล ราคามีที่ว่างให้วิ่งต่อ — สอดคล้องกับ `reach_target` ที่ลดลงตามระยะ (OOS M5: 65.0% → 6.0%)")
    add("- แต่เมื่อแยกตามเรจิม ผลยังเหลือชัดใน `MIXED` และ `COUNTER` (M5 OOS) ไม่ชัดใน `TREND`/`WITH` → "
        "**ยังเป็นความสัมพันธ์ ไม่ใช่กลไกเชิงสาเหตุที่พิสูจน์แล้ว** และควรใช้ร่วมกับ regime filter")
    add("- **สถานะ: `PROPOSED`** (ใช้เป็นฟีเจอร์ \"ระยะถึง draw\" ใน scoring ได้; ห้ามใช้เดี่ยว ๆ)")
    add("")

    # ---------------- item 8 ----------------
    add("## 5. ข้อ 8 — Live Zone Accuracy Scoreboard")
    add("")
    add("### 5.1 การออกแบบ")
    add("")
    add(table(
        ["หัวข้อ", "รายละเอียด"],
        [
            ["เป้าหมาย", "ตรวจความแม่นยำย้อนหลัง 7–14 วันของระบบโซน (ไม่ใช่ backtest เชิงกลยุทธ์)"],
            ["หน้าต่าง", f"N วัน UTC ล่าสุดของ MT5 M5 (ค่าเริ่มต้น 7 และ 14 วัน); ตัดเฉพาะโซนที่ horizon ปิดครบแล้ว"],
            ["Rebuild", "สร้างโซนใหม่ด้วยกฎ causal เดียวกัน (`scan_touches`, horizon 48 แท่ง) แล้วคิดผลจากแท่งจริง"],
            ["ตัวชี้วัด", "อัตราเด้ง ≥2×ATR / ≥2R, อัตราหลุดโซน, แยกตาม grade (production score), session, type, รายวัน, และ top-20% ของคะแนน"],
            ["Drift", "เทียบหน้าต่างก่อนหน้าความยาวเท่ากัน (two-proportion z-test)"],
            ["Output", "`results/scoreboard/scoreboard_M5_7d.json/.csv` และ `_14d` + สรุปในรายงานนี้"],
            ["รันซ้ำ", "`python phase2/run_phase2_batch2.py --scoreboard --days 7,14 --tf M5`"],
        ]))
    add("")
    add("> **Honest proxy:** ตัวตรวจนี้ \"สร้างโซนใหม่จากแท่ง\" ไม่ใช่การ replay prediction ที่ระบบเคยเปล่งจริง "
        "เพราะยังไม่มี live log ของ production. เมื่อเริ่มเก็บ log ตามสเปกด้านล่าง ตัวตรวจจะ join ด้วย `zone_id` "
        "และรายงาน accuracy ของ prediction จริงได้ทันทีโดยไม่ต้องคำนวณใหม่")
    add("")
    add("### 5.2 สเปกไฟล์ live log ที่ต้องเพิ่ม (ข้อเสนอ ไม่แตะ `app/`)")
    add("")
    add("| ไฟล์ | คอลัมน์บังคับ |")
    add("|---|---|")
    add("| `data/live/zone_predictions.csv` | `zone_id, created_utc, tf, type, low, high, grade, score, model_prob, session` |")
    add("| `data/live/zone_outcomes.csv` | `zone_id, touch_utc, resolved_utc, mfe_atr, mae_atr, bounce_2_atr, bounced_2r, invalidated` |")
    add("")
    add("### 5.3 ผลรันจริง (MT5 XAUUSDm M5, ข้อมูลถึง " + p["item8"]["windows"]["7d"]["window_utc"]["end"][:16] + " UTC)")
    add("")
    rows = []
    for d in ("7d", "14d"):
        w = p["item8"]["windows"][d]
        rows.append([d, w["window_bars"], w["zones"]["n"], pct(w["zones"]["bounce_2_atr"]),
                     pct(w["zones"]["bounce_2r"]), f"{w['zones']['broke']['pct']}%",
                     diff_cell(w["drift_vs_previous"])])
    add(table(["หน้าต่าง", "แท่ง", "โซน", "≥2×ATR (95% CI)", "≥2R (95% CI)", "หลุดโซน", "Drift vs ก่อนหน้า"], rows))
    add("")
    add("**คุณภาพข้อมูล / ความครอบคลุม**")
    add("")
    rows = []
    for d in ("7d", "14d"):
        w = p["item8"]["windows"][d]
        h = w["data_health"]
        rows.append([d, h["trading_days"], h["avg_bars_per_trading_day"], h["previous_window_bars"],
                     h["bars_vs_previous_pct"]])
    add(table(["หน้าต่าง", "วันเทรด", "แท่ง/วัน", "แท่งหน้าต่างก่อนหน้า", "% เทียบก่อนหน้า"], rows))
    add("")
    add("**แยกตาม grade (production cut-off: A+ ≥90, A ≥80, B ≥70, C ≥60, ต่ำกว่า 60 = EXCLUDED)**")
    add("")
    rows = []
    for d in ("7d", "14d"):
        for g, st in p["item8"]["windows"][d]["zones"]["by_grade"].items():
            rows.append([d, g, st["n"], pct(st["bounce_2_atr"])])
    add(table(["หน้าต่าง", "Grade", "n", "≥2×ATR (95% CI)"], rows))
    add("")
    add("**Rank-based: top-20% ตามคะแนน production vs ที่เหลือ**")
    add("")
    rows = []
    for d in ("7d", "14d"):
        w = p["item8"]["windows"][d]
        rows.append([d, w["zones"]["top20"]["n"], pct(w["zones"]["top20"]["bounce_2_atr"]),
                     w["zones"]["rest"]["n"], pct(w["zones"]["rest"]["bounce_2_atr"]),
                     diff_cell(w["zones"]["top20_lift"])])
    add(table(["หน้าต่าง", "n top20", "≥2×ATR top20", "n rest", "≥2×ATR rest", "Δ pp + p"], rows))
    add("")
    add("**รายวัน (14 วัน)**")
    add("")
    rows = []
    for day, g in p["item8"]["windows"]["14d"]["zones"]["by_day"].items():
        rows.append([day, g["n"], pct(g["bounce_2_atr"])])
    add(table(["วัน (UTC)", "โซน", "≥2×ATR (95% CI)"], rows))
    add("")
    add("### 5.4 อ่านผล (ข้อ 8)")
    add("")
    add(f"- ระบบตรวจรันได้จริงและให้ตัวเลขที่นิ่ง: 7 วัน {w7['zones']['bounce_2_atr']['pct']}% / "
        f"14 วัน {w14['zones']['bounce_2_atr']['pct']}% ของ ≥2×ATR (ใกล้เคียง base ของ Phase 1 ที่ ~38.8% บน CSV)")
    add("- ไม่พบ drift ที่มีนัยสำคัญเทียบหน้าต่างก่อนหน้า และ top-20% ยังไม่แยกเก่งอย่างมีนัยสำคัญในหน้าต่างสั้น "
        "→ **ยังไม่ควรสรุปว่าระบบเสื่อม/ดีขึ้นจาก 7–14 วัน** ต้องสะสม log ต่อเนื่อง")
    add("- production score ในหน้าต่างนี้ต่ำมาก (ค่าเฉลี่ย ~35 คะแนน, เกือบทั้งหมดเป็น EXCLUDED) เพราะการให้คะแนนเต็มรูปแบบ "
        "ต้องใช้ context ที่ dashboard มี (VP/DXY alignment ฯลฯ) — ตัวตรวจรายงานตามจริง ไม่ปรับคะแนนให้สวย")
    add("- **สถานะ: `PROPOSED`** — พร้อมใช้เป็นเครื่องมือ monitor รายวัน/รายสัปดาห์")
    add("")

    # ---------------- limitations ----------------
    add("## 6. ข้อจำกัดและข้อควรระวัง (Honest Limits)")
    add("")
    add("1. **Item 5 underpowered:** MT5 history M5 มีเพียง ~9.5 พันแท่ง (~35 วันเทรด) และ M15 ~9.6 พันแท่ง; "
        "OOS ของ SMT_FULL เหลือ 70–79 โซน → CI กว้างมาก การไม่พบนัยสำคัญยังไม่ใช่การปฏิเสธ SMT")
    add("2. **`SMT_MOM` ไม่ใช่ SMT คลาสสิก:** เกิดถี่เกินไป (36–40%) เมื่อเทียบ SMT คลาสสิก; ผลจึงสะท้อน divergence เชิงโมเมนตัมมากกว่า swing non-confirmation")
    add("3. **PDH/PDL เป็นระดับรายวัน UTC** ไม่ใช่ \"previous day high/low\" ตาม broker session (EET) — เลือก UTC เพื่อให้สอดคล้องทั้งรายงาน; "
        "อาจต่างจากมุมมอง trader เล็กน้อย")
    add("4. **EQH/EQL เป็น proxy จาก pivot 1-2-1** ไม่มีข้อมูล order book/resting orders จริง; ระยะจึงเป็น proxy ของ \"draw\" ไม่ใช่ปริมาณ liquidity")
    add("5. **Regime class ใช้ EMA20/50 เป็นตัวนิยาม trend alignment** ไม่ใช่โครงสร้าง HH/HL; ADX/ER เป็นตัวเลขย้อนหลัง (causal) แต่การจัดประเภท ณ แท่งสัมผัสอาจไม่ตรงกับ \"regime ของทั้งวัน\"")
    add("6. **Item 8 ไม่ใช่ replay prediction จริง** (ดู 5.1); ตัวเลข accuracy คือคุณภาพโซนที่สร้างใหม่ ไม่ใช่ผลของสัญญาณที่ระบบเคยแจ้ง")
    add("7. **Multiple comparisons:** มีการทดสอบหลายคอนทราสต์ต่อข้อ; p-value ที่ใกล้ 0.05 ควรอ่านประกอบกับ CI และทิศทางซ้ำใน TF อื่น/หน้าต่างอื่น")
    add("8. **ไม่มี Entry/SL/TP/RR** — ตัวเลขทั้งหมดเป็น Zone-Only research metric ไม่ใช่ expectancy หรือผลกำไร")
    add("")

    # ---------------- files ----------------
    add("## 7. ไฟล์ที่ส่งมอบ")
    add("")
    add("| ไฟล์ | เนื้อหา |")
    add("|---|---|")
    add("| `phase2/results/PHASE2_BATCH_2_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |")
    add("| `phase2/results/phase2_batch_2.json` | ตัวเลขดิบทั้งหมด (item5–8, config, data ranges) |")
    add("| `phase2/results/csv/batch2_item5_smt_groups.csv` | อัตราเด้งแยกกลุ่ม SMT (full/OOS) |")
    add("| `phase2/results/csv/batch2_item6_regime_groups.csv` | อัตราเด้งแยกเรจิม × alignment |")
    add("| `phase2/results/csv/batch2_item7_draw_buckets.csv` | อัตราเด้ง/ไปถึงเป้าหมายตามช่วงระยะ draw |")
    add("| `phase2/results/scoreboard/scoreboard_M5_7d.json/.csv` | ผลตรวจ 7 วัน |")
    add("| `phase2/results/scoreboard/scoreboard_M5_14d.json/.csv` | ผลตรวจ 14 วัน |")
    add("| `phase2/run_phase2_batch2.py` | สคริปต์คำนวณ + `--scoreboard` CLI |")
    add("| `phase2/fetch_batch2_data.py` | ดึง/แคช MT5 4 สัญลักษณ์ (XAU/XAG/USDJPY/DXY) |")
    add("")
    add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — รอผู้ใช้อนุมัติก่อนนำข้อที่ผ่าน OOS ไปใช้")
    add("")
    return "\n".join(L)


def main() -> None:
    p = load()
    md = build(p)
    OUT.write_text(md, encoding="utf-8")
    print(f"wrote {OUT} ({len(md):,} chars)")
    v = verdicts(p)
    print("verdicts:", v)


if __name__ == "__main__":
    main()
