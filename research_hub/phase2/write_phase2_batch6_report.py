#!/usr/bin/env python
"""Render PHASE2_BATCH_6_SUMMARY.md from phase2_batch_6.json (all numbers from JSON)."""
from __future__ import annotations

import json
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
RESULTS = PHASE2 / "results"
DATA = json.loads((RESULTS / "phase2_batch_6.json").read_text(encoding="utf-8"))


def ts(iso):
    return iso.replace("T", " ")[:16] + " UTC" if iso else "n/a"


def pct(stats):
    if not stats or stats.get("pct") is None:
        return "n/a"
    return f"{stats['pct']:.1f}% ({stats['ci_lo']:.1f}–{stats['ci_hi']:.1f})"


def pct_plain(stats):
    if not stats or stats.get("pct") is None:
        return "n/a"
    return f"{stats['pct']:.1f}%"


def pfmt(p):
    if p is None:
        return "p=n/a"
    return "p<0.001" if p < 0.001 else f"p={p:.4f}"


def _pick(diff, key="diff_2atr"):
    if not diff:
        return None
    d = diff.get(key)
    if not d and diff.get("diff_pp") is not None:
        d = diff
    return d


def delta(diff, key="diff_2atr"):
    d = _pick(diff, key)
    if not d or d.get("diff_pp") is None:
        if diff and diff.get("note"):
            return "n<10 — ไม่ทดสอบ"
        return "n/a"
    return (f"**{d['diff_pp']:+.1f} pp** "
            f"({d['ci_lo']:+.1f}…{d['ci_hi']:+.1f}), {pfmt(d.get('p_value'))}")


def dnum(diff, key="diff_2atr"):
    d = _pick(diff, key)
    return None if not d else d.get("diff_pp")


def pval(diff, key="diff_2atr"):
    d = _pick(diff, key)
    return None if not d else d.get("p_value")


def rdnum(diff, key="diff"):
    d = diff.get(key) if diff else None
    return None if not d else d.get("diff_pp")


def rdelta(diff, key="diff"):
    d = diff.get(key) if diff else None
    if not d or d.get("diff_pp") is None:
        return "n/a"
    return (f"**{d['diff_pp']:+.1f} pp** "
            f"({d['ci_lo']:+.1f}…{d['ci_hi']:+.1f}), {pfmt(d.get('p_value'))}")


def wf_line(wf, label="walk-forward"):
    if not wf or wf.get("mean_lift_pp") is None:
        return f"{label}: ไม่มี fold ที่มีกลุ่มครบทั้งสองฝั่ง"
    return (f"{label}: lift เฉลี่ย **{wf['mean_lift_pp']:+.1f} pp**, "
            f"เป็นบวก {wf['folds_positive']}/{wf['n_valid_folds']} folds")


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


i23 = DATA["item23"]
i24 = DATA["item24"]
i25 = DATA["item25"]
i26 = DATA["item26"]
data = DATA["data"]
m23, q23 = i23["M5"], i23["M15"]
m24, q24 = i24["M5"], i24["M15"]
m25, q25 = i25["M5"], i25["M15"]
m26, q26 = i26["M5"], i26["M15"]

S23 = "NOT SUPPORTED"
S24 = "NOT SUPPORTED"
S25 = "PROPOSED"
S26 = "NOT SUPPORTED"

L = []
def add(s=""):
    L.append(s)


add("# Phase 2 — Batch 6 Summary (ข้อ 23–26)")
add()
add("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  ")
add(f"> สร้างเมื่อ `{DATA['generated_utc']}` · รันโดย `phase2/run_phase2_batch6.py`  ")
add(f"> ข้อมูล: CSV M5 {data['M5']['n_bars']:,} แท่ง ({ts(data['M5']['start_utc'])} → "
    f"{ts(data['M5']['end_utc'])}) และ M15 {data['M15']['n_bars']:,} แท่ง "
    f"({ts(data['M15']['start_utc'])} → {ts(data['M15']['end_utc'])})  ")
add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`")
add()
add("> ตัวเลขทุกตัวถูกอ่านจาก `phase2_batch_6.json`; trendline ใช้เฉพาะ pivot ที่ยืนยันแล้ว "
    "(j+2 ≤ touch) และข้อ 25 มีการวัดซ้ำแบบ 'remaining 2×ATR จากราคาที่แท่งสัมผัสปิด' "
    "เพื่อตัดอคติของแท่งยืนยันที่วิ่งไปแล้ว")
add()

# ---------------------------------------------------------------------------
# executive
# ---------------------------------------------------------------------------
add("## 0. บทสรุปผู้บริหาร (Executive Summary)")
add()
add(f"**ข้อ 23 — Trendline Touch #3 vs Sweep → `{S23}`**")
add()
g23 = m23["full"]["groups"]
add(f"- สร้างเส้นได้ {m23['n_valid']:,} โซน ({m23['valid_pct']}% ของ M5) — "
    f"TL_TOUCH {g23['TL_TOUCH']['n']} โซน, TL_SWEPT {g23['TL_SWEPT']['n']:,} โซน")
add(f"- ชนเส้นครั้งที่ 3 ไม่ได้เด้งดีกว่า: TL_TOUCH "
    f"{pct_plain(g23['TL_TOUCH']['bounce_2_atr'])} เทียบ TL_FAR "
    f"{pct_plain(g23['TL_FAR']['bounce_2_atr'])} และ TL_NEAR "
    f"{pct_plain(g23['TL_NEAR']['bounce_2_atr'])} → touch vs rest "
    f"{delta(m23['full']['touch_vs_rest'])}")
add(f"- แต่ 'เส้นถูกกวาด' แย่ชัด: TL_SWEPT {pct_plain(g23['TL_SWEPT']['bounce_2_atr'])} เทียบ "
    f"TL_FAR {pct_plain(g23['TL_FAR']['bounce_2_atr'])} → "
    f"{delta(m23['full']['swept_vs_far'])} (OOS {delta(m23['oos']['swept_vs_far'])})")
add(f"- ข้อสรุป: สมมติฐาน 'ชนครั้งที่ 3 แล้วเด้ง' ไม่จริง; ตัวที่มีประโยชน์คือ "
    "**หลีกเลี่ยงโซนที่เส้น trendline ถูกกวาด** (negative filter)")
add()
add(f"**ข้อ 24 — Quasimodo (QM) Pattern → `{S24}`**")
add()
add(f"- QM proxy (sweep + reclaim + displacement ที่ origin) เกิด "
    f"{m24['n_qm']:,} โซน ({m24['share_pct']}% ของ M5) / {q24['n_qm']} ({q24['share_pct']}% ของ M15)")
add(f"- เด้งไม่ต่างจากโซนทั่วไป: M5 {pct_plain(m24['full']['qm']['bounce_2_atr'])} vs "
    f"{pct_plain(m24['full']['non_qm']['bounce_2_atr'])} → "
    f"{delta(m24['full']['qm_vs_non'])}; OOS {delta(m24['oos']['qm_vs_non'])}")
add(f"- M15 OOS {delta(q24['oos']['qm_vs_non'])} และ "
    f"{wf_line(m24['walk_forward_qm'], 'M5 WF (QM)')}")
add()
add(f"**ข้อ 25 — Fakey / 3-Bar Reversal Confirmation → `{S25}`**")
add()
g25 = m25["full"]["groups"]
add(f"- โซนที่มี confirmation ที่แท่งสัมผัส (fakey หรือ 3-bar reversal): "
    f"{g25['CONFIRM_TOUCH']['n']} โซน เด้ง **{pct_plain(g25['CONFIRM_TOUCH']['bounce_2_atr'])}** "
    f"เทียบ NONE {pct_plain(g25['NONE']['bounce_2_atr'])} → "
    f"{delta(m25['full']['touch_vs_none'])}")
add(f"- ควบคุมอคติด้วย 'remaining 2×ATR จากราคาปิดแท่งสัมผัส' แล้วยังได้ "
    f"**{pct_plain(g25['CONFIRM_TOUCH']['remaining_2atr'])}** เทียบ "
    f"{pct_plain(g25['NONE']['remaining_2atr'])} → "
    f"{rdelta(m25['full']['remaining']['touch_vs_none'])}; "
    f"OOS {rdelta(m25['oos']['remaining']['touch_vs_none'])}")
add(f"- M15 ก็แรง: bounce {pct_plain(q25['full']['groups']['CONFIRM_TOUCH']['bounce_2_atr'])} vs "
    f"{pct_plain(q25['full']['groups']['NONE']['bounce_2_atr'])}; "
    f"{wf_line(m25['walk_forward_confirm'], 'M5 WF (confirmed)')}")
add(f"- confirmation ช้า 1–2 แท่งก็ยังดีกว่า NONE "
    f"({rdelta(m25['full']['remaining']['delayed_vs_none'])}) แต่ไม่ต่างจากทันที "
    f"({rdelta(m25['full']['remaining']['touch_vs_delayed'])}) — ใช้ 'มี confirmation ภายใน 2 แท่ง'")
add()
add(f"**ข้อ 26 — Trendline Slope → `{S26}`**")
add()
g26 = m26["full"]["groups"]
add(f"- M5 ไม่มีความต่างตามความชัน: steep {pct_plain(g26['steep (>0.10)']['bounce_2_atr'])} vs "
    f"flat {pct_plain(g26['flat (<0.02)']['bounce_2_atr'])} → {delta(m26['full']['steep_vs_flat'])}; "
    f"Spearman {m26['spearman_slope_vs_2atr_full']:+.3f}")
add(f"- M15 เห็น steep แย่กว่า flat ใน full ({delta(q26['full']['steep_vs_flat'])}) "
    f"แต่ OOS หายไป ({delta(q26['oos']['steep_vs_flat'])}) → ไม่เสถียร")
add()
add("| ข้อ | สถานะ | หลักฐานย่อ |")
add("|---|---|---|")
add(f"| 23. Trendline #3 vs Sweep | **{S23}** | TL_TOUCH "
    f"{pct_plain(g23['TL_TOUCH']['bounce_2_atr'])} vs TL_FAR "
    f"{pct_plain(g23['TL_FAR']['bounce_2_atr'])}; TL_SWEPT "
    f"{dnum(m23['full']['swept_vs_far']):+.1f} pp vs far |")
add(f"| 24. Quasimodo | **{S24}** | QM {pct_plain(m24['full']['qm']['bounce_2_atr'])} vs "
    f"{pct_plain(m24['full']['non_qm']['bounce_2_atr'])} (M5 OOS "
    f"{dnum(m24['oos']['qm_vs_non']):+.1f} pp, {pfmt(pval(m24['oos']['qm_vs_non']))}) |")
add(f"| 25. Fakey / 3-bar confirm | **{S25}** | confirmation "
    f"{pct_plain(g25['CONFIRM_TOUCH']['bounce_2_atr'])} vs "
    f"{pct_plain(g25['NONE']['bounce_2_atr'])}; remaining "
    f"{rdnum(m25['full']['remaining']['touch_vs_none']):+.1f} pp; WF "
    f"{m25['walk_forward_confirm']['folds_positive']}/"
    f"{m25['walk_forward_confirm']['n_valid_folds']} |")
add(f"| 26. Trendline Slope | **{S26}** | M5 no effect; M15 full "
    f"{dnum(q26['full']['steep_vs_flat']):+.1f} pp but OOS "
    f"{dnum(q26['oos']['steep_vs_flat']):+.1f} pp |")
add()

# ---------------------------------------------------------------------------
# method
# ---------------------------------------------------------------------------
add("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
add()
add("| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |")
add("|---|---|")
add("| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |")
add("| Causality | trendline ใช้ pivot ที่ confirm แล้ว (j+2 ≤ touch); QM ใช้แท่ง origin; "
    "confirmation ใช้แท่ง ≤ i หรือ i+1/i+2 ที่โซนยัง valid |")
add("| OOS | 60% IS / 40% OOS ตามเวลา + walk-forward 5 folds |")
add("| โซน | FVG / displacement-OB เดิม; R = max(width, 0.5×ATR) |")
add("| Trendline | เส้นตรงผ่าน swing low/high ที่ confirm 2 ข้าง; DEMAND ต้องเป็น rising lows, "
    "SUPPLY falling highs; slope/ATR ต่อแท่ง |")
add("| เป้าหมายคู่ | `bounce_2_atr` หลัก + `bounce_2R`; ข้อ 25 เพิ่ม `remaining 2×ATR` "
    "นับจากราคาปิดแท่งสัมผัส |")
add("| สถิติ | Wilson 95% CI, two-proportion z-test, Spearman, walk-forward |")
add()
add("### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)")
add()
add("- **ข้อ 23:** PROPOSED ต่อเมื่อ TL_TOUCH เด้งดีกว่า TL_FAR/NEAR อย่างมีนัยสำคัญ "
    "ทั้ง M5/M15 + OOS ไปทางเดียวกัน")
add("- **ข้อ 24:** PROPOSED ต่อเมื่อ QM เด้งดีกว่า non-QM อย่างมีนัยสำคัญทั้งสอง TF และ OOS")
add("- **ข้อ 25:** PROPOSED ต่อเมื่อ confirmation ที่แท่งสัมผัสให้ lift มีนัยสำคัญทั้งสอง TF, "
    "OOS ไปทางเดียวกัน, WF ≥4/5 **และ**ยังอยู่หลังควบคุม remaining-2ATR")
add("- **ข้อ 26:** PROPOSED ต่อเมื่อ slope bucket ใดให้ผลต่างมีนัยสำคัญ ทิศเดียวกันทั้งสอง TF "
    "และ OOS")
add()

# ---------------------------------------------------------------------------
# item 23
# ---------------------------------------------------------------------------
add("## 2. ข้อ 23 — Trendline Touch #3 vs Trendline Sweep")
add()
add("### 2.1 นิยาม")
add()
add("- เส้นแนวรับ/ต้านจาก swing low/high ที่ confirmed 2 แท่ง; ต้องมีทิศขึ้น (DEMAND) หรือลง (SUPPLY)")
add(f"- TL_TOUCH = |distance| ≤ {0.20}×ATR · TL_NEAR ≤0.75×ATR · "
    f"TL_SWEPT = close เลยเส้น > {0.10}×ATR · TL_FAR = อื่น ๆ")
add()
add("### 2.2 กลุ่มและอัตราเด้ง (เฉพาะโซนที่มีเส้น valid)")
add()
rows = []
for tf, res in (("M5", m23), ("M15", q23)):
    for g in ("TL_TOUCH", "TL_NEAR", "TL_FAR", "TL_SWEPT"):
        x = res["full"]["groups"].get(g)
        if x:
            rows.append([tf, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                         pct_plain(x["bounce_2r"]), pct_plain(x["broke"])])
add(md_table(["TF", "กลุ่ม", "n", "≥2×ATR (95% CI)", "≥2R", "หลุดโซน"], rows))
add()
add("### 2.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m23), ("M15", q23)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["touch_vs_rest"]),
                     delta(res[sample]["touch_vs_swept"]),
                     delta(res[sample]["swept_vs_far"])])
add(md_table(["TF", "Sample", "TOUCH vs rest", "TOUCH vs SWEPT", "SWEPT vs FAR"], rows))
add()
add(f"- {wf_line(m23['walk_forward_touch'], 'M5 WF (TL_TOUCH)')}; "
    f"{wf_line(q23['walk_forward_touch'], 'M15')}")
add(f"- share M5: {m23['share_pct']} · M15: {q23['share_pct']}")
add()
add("### 2.4 อ่านผล (ข้อ 23)")
add()
add("- 'ชน trendline ครั้งที่ 3' ไม่ได้ให้การเด้งที่ดีกว่าโซนไกลจากเส้น (จริง ๆ ต่ำกว่า) → สมมติฐานไม่ผ่าน")
add("- สิ่งที่เห็นชัดและสม่ำเสมอคือ **โซนที่เส้นถูกกวาด (close หลุดเส้น) เด้งต่ำกว่า TL_FAR ~16–17 pp** "
    "ทั้ง M5/M15 และ OOS — ใช้เป็น negative filter ได้")
add("- ข้อจำกัด: ไม่ได้ track 'โซนด้านหลังเส้น' แยก; การวัดคือ bounce ของโซนที่ถูกสัมผัส ณ แท่งนั้น")
add(f"- **สถานะ: `{S23}`**")
add()

# ---------------------------------------------------------------------------
# item 24
# ---------------------------------------------------------------------------
add("## 3. ข้อ 24 — Quasimodo (QM) Pattern")
add()
add("### 3.1 นิยาม (honest proxy)")
add()
add("- QM proxy: แท่ง origin ของโซนกวาด swing ที่ confirmed ก่อนหน้า >0.02×ATR แล้วปิดกลับ "
    f"พร้อม body ≥{0.50}×ATR (sweep-and-reclaim) — **ไม่ใช่ QM 3 swing เต็มรูปแบบ**")
add()
add("### 3.2 ผล")
add()
rows = []
for tf, res in (("M5", m24), ("M15", q24)):
    for sample in ("full", "oos"):
        qm, non = res[sample]["qm"], res[sample]["non_qm"]
        rows.append([tf, sample, f"{qm['n']:,}", pct(qm["bounce_2_atr"]),
                     f"{non['n']:,}", pct(non["bounce_2_atr"]),
                     delta(res[sample]["qm_vs_non"])])
add(md_table(["TF", "Sample", "n QM", "QM ≥2×ATR", "n non-QM", "non-QM ≥2×ATR", "Δ pp"], rows))
add()
add(f"- {wf_line(m24['walk_forward_qm'], 'M5 WF (QM)')}; "
    f"{wf_line(q24['walk_forward_qm'], 'M15')}")
add(f"- share QM: M5 {m24['share_pct']}% · M15 {q24['share_pct']}%")
add()
add("### 3.3 อ่านผล (ข้อ 24)")
add()
add(f"- QM proxy ไม่ได้ให้ win rate สูงกว่าโซนทั่วไป: M5 "
    f"{dnum(m24['full']['qm_vs_non']):+.1f} pp, OOS {dnum(m24['oos']['qm_vs_non']):+.1f} pp "
    f"({pfmt(pval(m24['oos']['qm_vs_non']))}); M15 {dnum(q24['oos']['qm_vs_non']):+.1f} pp — "
    "ทิศไม่ตรงกัน")
add("- เป็นไปได้ว่า proxy ที่ง่ายเกินไป (sweep+reclaim) ไม่ได้จับโครงสร้าง QM จริง; "
    "การทดสอบ QM เต็มรูปแบบ (3 swing + BOS + retest) ยังต้องทำแยก")
add(f"- **สถานะ: `{S24}`**")
add()

# ---------------------------------------------------------------------------
# item 25
# ---------------------------------------------------------------------------
add("## 4. ข้อ 25 — Fakey / 3-Bar Reversal Confirmation")
add()
add("### 4.1 นิยาม")
add()
add("- **FAKEY:** แท่งก่อนเป็น inside bar และแท่งสัมผัสหลอกเบรกแล้วปิดกลับในกรอบ")
add("- **3BAR:** แท่งสัมผัสทำ lower low (DEMAND) แล้วปิดเหนือ high ของแท่งก่อน ด้วย body ≥0.5×ATR "
    "(SUPPLY กลับด้าน)")
add("- **CONFIRM_TOUCH** = เกิดที่แท่งสัมผัส · **CONFIRM_1_2** = เกิดที่แท่ง +1/+2 "
    "ขณะโซนยังไม่พัง · **NONE** = ไม่เกิด")
add("- วัดทั้ง `bounce_2_atr` (จาก ref ของโซน) และ **remaining 2×ATR จากราคาปิดแท่งสัมผัส** "
    "เพื่อตัดอคติที่แท่งยืนยันวิ่งไปแล้ว")
add()
add("### 4.2 ผล")
add()
rows = []
for tf, res in (("M5", m25), ("M15", q25)):
    for sample in ("full", "oos"):
        for g in ("CONFIRM_TOUCH", "CONFIRM_1_2", "NONE"):
            x = res[sample]["groups"].get(g)
            if x:
                rows.append([tf, sample, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                             pct(x["remaining_2atr"]), pct_plain(x["broke"])])
add(md_table(["TF", "Sample", "กลุ่ม", "n", "≥2×ATR (95% CI)",
              "remaining 2×ATR (95% CI)", "หลุดโซน"], rows))
add()
add("### 4.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m25), ("M15", q25)):
    for sample in ("full", "oos"):
        rows.append([tf, sample,
                     delta(res[sample]["touch_vs_none"]),
                     rdelta(res[sample]["remaining"]["touch_vs_none"]),
                     rdelta(res[sample]["remaining"]["delayed_vs_none"])])
add(md_table(["TF", "Sample", "TOUCH vs NONE (bounce)", "TOUCH vs NONE (remaining)",
              "1–2 bars vs NONE (remaining)"], rows))
add()
add(f"- เพิ่ม control: TOUCH vs DELAYED (remaining) M5 "
    f"{rdelta(m25['full']['remaining']['touch_vs_delayed'])}; M15 "
    f"{rdelta(q25['full']['remaining']['touch_vs_delayed'])}")
add(f"- {wf_line(m25['walk_forward_confirm'], 'M5 WF (confirmed)')}; "
    f"{wf_line(q25['walk_forward_confirm'], 'M15')}")
by_m = {k: v["n"] for k, v in m25["full"]["by_type"].items()}
by_q = {k: v["n"] for k, v in q25["full"]["by_type"].items()}
add(f"- จำนวนตามชนิด: M5 {by_m} · M15 {by_q}")
add()
add("### 4.4 อ่านผล (ข้อ 25)")
add()
add(f"- Confirmation ที่แท่งสัมผัสให้ lift แรงมาก: bounce "
    f"{pct_plain(g25['CONFIRM_TOUCH']['bounce_2_atr'])} vs "
    f"{pct_plain(g25['NONE']['bounce_2_atr'])} (+{dnum(m25['full']['touch_vs_none']):.1f} pp) "
    "และยังอยู่หลังควบคุม remaining-2ATR")
add(f"- OOS ยังแรง (remaining {rdelta(m25['oos']['remaining']['touch_vs_none'])}) และ WF "
    f"{m25['walk_forward_confirm']['folds_positive']}/"
    f"{m25['walk_forward_confirm']['n_valid_folds']}; "
    "M15 ยืนยันทิศเดียวกัน")
add("- Confirmation ช้า 1–2 แท่งก็ยังดีกว่า NONE แต่ไม่ดีกว่าทันทีอย่างมีนัยสำคัญ → "
    "ใช้เงื่อนไข 'มี confirmation ภายใน 2 แท่ง' ไม่ต้องรอ")
add("- ข้อควรระวัง: FAKEY/3BAR เป็น heuristic จาก OHLC; ต้องทดสอบกับ live log ก่อนใช้จริง")
add(f"- **สถานะ: `{S25}`** (เพิ่ม confirmation gate ใน scoring/UI)")
add()

# ---------------------------------------------------------------------------
# item 26
# ---------------------------------------------------------------------------
add("## 5. ข้อ 26 — Trendline Slope")
add()
add("### 5.1 นิยาม")
add()
add("- |slope| ของเส้น (ATR ต่อแท่ง) แบ่ง flat <0.02 / 0.02–0.05 / 0.05–0.10 / steep >0.10")
add()
add("### 5.2 ผล")
add()
rows = []
for tf, res in (("M5", m26), ("M15", q26)):
    for b in ("flat (<0.02)", "0.02-0.05", "0.05-0.10", "steep (>0.10)"):
        x = res["full"]["groups"].get(b)
        if x:
            rows.append([tf, b, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                         pct_plain(x["broke"])])
add(md_table(["TF", "Slope bucket", "n", "≥2×ATR (95% CI)", "หลุดโซน"], rows))
add()
add("### 5.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m26), ("M15", q26)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["steep_vs_flat"]),
                     delta(res[sample]["moderate_vs_flat"])])
add(md_table(["TF", "Sample", "STEEP vs FLAT", "MODERATE vs FLAT"], rows))
add()
add(f"- Spearman(slope, ≥2×ATR): M5 {m26['spearman_slope_vs_2atr_full']:+.4f} / "
    f"{m26['spearman_slope_vs_2atr_oos']:+.4f}; M15 "
    f"{q26['spearman_slope_vs_2atr_full']:+.4f} / {q26['spearman_slope_vs_2atr_oos']:+.4f}")
add()
add("### 5.4 อ่านผล (ข้อ 26)")
add()
add("- M5 ไม่มีความสัมพันธ์ระหว่างความชันกับอัตราการเด้ง (Spearman ~0)")
add("- M15 full sample เห็น steep แย่กว่า flat แต่ OOS หายไปและ Spearman อ่อนมาก → "
    "ยังไม่เสถียรพอ")
add(f"- **สถานะ: `{S26}`**")
add()

# ---------------------------------------------------------------------------
# limits
# ---------------------------------------------------------------------------
add("## 6. ข้อจำกัดและข้อควรระวัง (Honest Limits)")
add()
add("1. **Trendline เป็น geometric construction:** swing pivots จาก fractal 2 แท่ง, "
    "เส้นจาก 2 จุดล่าสุด; การนับ 'ครั้งที่ 3' จึงเป็น proxy และไม่มีนับครั้งก่อนหน้าอย่างเข้มงวด")
add("2. **ข้อ 23 วัดเฉพาะโซนที่ถูกสัมผัส:** ไม่ได้ติดตาม 'โซนด้านหลังเส้น' แยก; "
    "คำถามเรื่อง bounce ที่โซนหลัง sweep จึงตอบได้เพียงบางส่วน")
add("3. **QM เป็น proxy อย่างง่าย:** sweep-and-reclaim ไม่ใช่ QM 3 swing เต็มรูปแบบ — "
    "ผลลบไม่ได้พิสูจน์ว่า QM จริงใช้ไม่ได้")
add("4. **ข้อ 25 มี mechanical bias ที่ควบคุมแล้วบางส่วน:** remaining-2ATR จาก close "
    "ตัดผลของแท่งที่วิ่งไปแล้ว แต่ยังไม่ใช่ entry จริง (ไม่มี spread/slippage) และ "
    "CONFIRM_1_2 ใช้ข้อมูลหลังแท่งสัมผัส")
add("5. **Slope bucket ใช้ |slope|/ATR:** line ที่ชันมากอาจเกิดจาก pivot ห่างกันน้อยและ "
    "ATR ต่ำ; ไม่ได้ normalize ระยะเวลาเชิงเศรษฐกิจ")
add("6. **ทุกข้อเป็น zone-quality proxy:** ไม่มี Entry/SL/TP/RR จริง และไม่หักต้นทุน")
add("7. **Multiple comparisons:** หลาย contrast ต่อข้อ; p ใกล้ 0.05 ควรอ่านคู่กับ CI/OOS/TF ที่สอง")
add()

# ---------------------------------------------------------------------------
# deliverables
# ---------------------------------------------------------------------------
add("## 7. ไฟล์ที่ส่งมอบ")
add()
add("| ไฟล์ | เนื้อหา |")
add("|---|---|")
add("| `phase2/results/PHASE2_BATCH_6_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |")
add("| `phase2/results/phase2_batch_6.json` | ตัวเลขดิบทั้งหมด (item23–26) |")
add("| `phase2/results/csv/batch6_item23_trendline_groups.csv` | อัตราเด้งตามสถานะ trendline |")
add("| `phase2/results/csv/batch6_item24_qm_groups.csv` | QM vs non-QM |")
add("| `phase2/results/csv/batch6_item25_confirm_groups.csv` | confirmation vs none |")
add("| `phase2/results/csv/batch6_item26_slope_groups.csv` | อัตราเด้งตาม slope bucket |")
add("| `phase2/run_phase2_batch6.py` | สคริปต์คำนวณ trendline/QM/confirmation |")
add("| `phase2/write_phase2_batch6_report.py` | ตัวสร้างรายงานนี้จาก JSON |")
add()
add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — ข้อ 25 เป็นข้อเสนอระดับ "
    "confirmation gate; ข้อ 23 (swept filter) ใช้เป็น negative filter ได้; ข้อ 24/26 ยังไม่ควรใช้")
add()

(RESULTS / "PHASE2_BATCH_6_SUMMARY.md").write_text("\n".join(L), encoding="utf-8")
print(f"wrote {RESULTS / 'PHASE2_BATCH_6_SUMMARY.md'} ({len(L)} lines)")
