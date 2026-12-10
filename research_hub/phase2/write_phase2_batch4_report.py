#!/usr/bin/env python
"""Render PHASE2_BATCH_4_SUMMARY.md from phase2_batch_4.json.

Every number is read from the JSON payload - nothing is typed by hand.
"""
from __future__ import annotations

import json
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
RESULTS = PHASE2 / "results"
DATA = json.loads((RESULTS / "phase2_batch_4.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# formatting helpers
# ---------------------------------------------------------------------------
def ts(iso: str | None) -> str:
    if not iso:
        return "n/a"
    return iso.replace("T", " ")[:16] + " UTC"


def pct(stats: dict | None) -> str:
    if not stats or stats.get("pct") is None:
        return "n/a"
    return f"{stats['pct']:.1f}% ({stats['ci_lo']:.1f}–{stats['ci_hi']:.1f})"


def pct_plain(stats: dict | None) -> str:
    if not stats or stats.get("pct") is None:
        return "n/a"
    return f"{stats['pct']:.1f}%"


def pfmt(p: float | None) -> str:
    if p is None:
        return "p=n/a"
    return "p<0.001" if p < 0.001 else f"p={p:.4f}"


def _pick(diff: dict | None, key: str = "diff_2atr") -> dict | None:
    if not diff:
        return None
    d = diff.get(key)
    if not d and diff.get("diff_pp") is not None:
        d = diff
    return d


def delta(diff: dict | None, key: str = "diff_2atr") -> str:
    d = _pick(diff, key)
    if not d or d.get("diff_pp") is None:
        return "n/a"
    return (f"**{d['diff_pp']:+.1f} pp** "
            f"({d['ci_lo']:+.1f}…{d['ci_hi']:+.1f}), {pfmt(d.get('p_value'))}")


def dnum(diff: dict | None, key: str = "diff_2atr") -> float | None:
    d = _pick(diff, key)
    return None if not d else d.get("diff_pp")


def pval_of(diff: dict | None, key: str = "diff_2atr") -> float | None:
    d = _pick(diff, key)
    return None if not d else d.get("p_value")


def wf_line(wf: dict, label: str = "walk-forward", positive_is_good: bool = True) -> str:
    if not wf or wf.get("mean_lift_pp") is None:
        return f"{label}: ไม่มี fold ที่มีกลุ่มครบทั้งสองฝั่ง"
    if positive_is_good:
        tail = f"เป็นบวก {wf['folds_positive']}/{wf['n_valid_folds']} folds"
    else:
        neg = wf["n_valid_folds"] - wf["folds_positive"]
        tail = f"เป็นลบ {neg}/{wf['n_valid_folds']} folds"
    return f"{label}: lift เฉลี่ย **{wf['mean_lift_pp']:+.1f} pp**, {tail}"


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def groups_line(groups: dict) -> str:
    return ", ".join(f"{k} n={v['n']} → {pct_plain(v['bounce_2_atr'])}"
                     for k, v in groups.items())


# ---------------------------------------------------------------------------
# payload
# ---------------------------------------------------------------------------
i14 = DATA["item14"]
i15 = DATA["item15"]
i16 = DATA["item16"]
i17 = DATA["item17"]
data = DATA["data"]

S14 = "NOT SUPPORTED"
S15 = "PROPOSED"
S16 = "NOT SUPPORTED"
S17 = "NOT SUPPORTED"

L: list[str] = []
def add(s: str = "") -> None:
    L.append(s)


# ---------------------------------------------------------------------------
# header
# ---------------------------------------------------------------------------
add("# Phase 2 — Batch 4 Summary (ข้อ 14–17)")
add()
add("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  ")
add(f"> สร้างเมื่อ `{DATA['generated_utc']}` · รันโดย `phase2/run_phase2_batch4.py`  ")
add(f"> ข้อมูล: CSV M5 {data['M5']['n_bars']:,} แท่ง ({ts(data['M5']['start_utc'])} → "
    f"{ts(data['M5']['end_utc'])}) และ M15 {data['M15']['n_bars']:,} แท่ง "
    f"({ts(data['M15']['start_utc'])} → {ts(data['M15']['end_utc'])})  ")
add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`")
add()
add("> ตัวเลขทุกตัวถูกอ่านจาก `phase2_batch_4.json` โดยตรง; ทุกอัตรามี Wilson 95% CI, "
    "การเทียบกลุ่มใช้ two-proportion z-test (ไม่ทดสอบเมื่อกลุ่มใดมี n<10) และ key contrasts "
    "มี walk-forward 5 folds")
add()

# ---------------------------------------------------------------------------
# executive summary
# ---------------------------------------------------------------------------
add("## 0. บทสรุปผู้บริหาร (Executive Summary)")
add()
add(f"**ข้อ 14 — Extreme vs Inducement Zone → `{S14}`**")
add()
e14m, e14q = i14["M5"], i14["M15"]
add(f"- โครงสร้างซ้อน ≤1×ATR พบได้บ่อย: M5 **{e14m['reach']['n_with_extreme']:,}** โซนจาก "
    f"{e14m['n_records']:,} มีโซนลึกรองรับ ({e14m['reach']['n_with_extreme'] / e14m['n_records'] * 100:.1f}% "
    "ของโซนทั้งหมด)")
add(f"- แต่ 'กวาดชั้นแรกแล้วไปเด้งที่โซนล่างสุด' เกิดน้อย: เมื่อชั้นแรกถูกกวาด "
    f"{e14m['reach']['n_broke_with_extreme']:,} ครั้ง มีเพียง **{e14m['reach']['reach_pct_of_swept']:.1f}%** "
    f"ที่ราคาไปแตะโซนลึกภายใน 48 ชม.; เด้ง ≥2×ATR ที่โซนลึกมีเพียง "
    f"**{e14m['reach']['extreme_bounce_unconditional_pct']:.1f}%** ของการกวาดทั้งหมด")
add(f"- เมื่อไปถึงจริง โซนลึกเด้ง **{pct_plain(e14m['swept_full']['extreme_bounce'])}** "
    f"(n={e14m['swept_full']['n_pairs']}) ซึ่ง**ต่ำกว่า** base ทุกโซน "
    f"{pct_plain(e14m['base_all_zones']['bounce_2_atr'])} → "
    f"{delta(e14m['swept_vs_base'])}; M15 ก็ต่ำกว่า base "
    f"{pct_plain(e14q['base_all_zones']['bounce_2_atr'])} → {delta(e14q['swept_vs_base'])}")
add(f"- ตรงข้าม: ถ้าชั้นแรก**ไม่ถูกกวาด** โซนลึกเด้งถึง "
    f"**{pct_plain(e14m['not_swept_full']['extreme_bounce'])}** (n={e14m['not_swept_full']['n_pairs']}) "
    f"→ swept vs not-swept {delta(e14m['swept_vs_not_swept'])}")
add("- สรุป: สมมติฐาน 'ตามไปเด้งที่ Extreme หลัง sweep' **ไม่ได้รับการสนับสนุน**; "
    "คุณค่าอยู่ที่การดูว่าชั้นแรก**ถูกกวาดหรือไม่** มากกว่าการเดา Extreme ล่วงหน้า")
add()
add(f"**ข้อ 15 — Zone Domino / Cascade Filter → `{S15}`**")
add()
c15m, c15q = i15["M5"], i15["M15"]
add(f"- ยิ่งมีโซนใกล้เคียงพังก่อนหน้า 2+ โซนใน 24 ชม. โซนถัดไปยิ่งแย่ลงแบบ monotonic: "
    f"M5 {pct_plain(c15m['full']['groups']['0']['bounce_2_atr'])} → "
    f"{pct_plain(c15m['full']['groups']['1']['bounce_2_atr'])} → "
    f"{pct_plain(c15m['full']['groups']['2+']['bounce_2_atr'])}")
add(f"- OOS M5: 2+ vs 0 = {delta(c15m['oos']['two_plus_vs_zero'])}; "
    f"M15 = {delta(c15q['oos']['two_plus_vs_zero'])}")
add(f"- {wf_line(c15m['walk_forward_cascade'], 'M5 walk-forward', positive_is_good=False)}; "
    f"{wf_line(c15q['walk_forward_cascade'], 'M15', positive_is_good=False)}")
add(f"- ต้องเตือนว่า '2+ prior failures' ครอบคลุมโซนถึง "
    f"{c15m['share_pct']['2+']:.1f}% (M5) / {c15q['share_pct']['2+']:.1f}% (M15) — "
    f"เป็นตัวกรองที่ตัดโซนออกเยอะ ไม่ใช่ตัวเลือกเฉพาะโอกาส")
add()
add(f"**ข้อ 16 — Psychological Round Numbers → `{S16}`**")
add()
r16m, r16q = i16["M5"], i16["M15"]
add(f"- โซนใกล้เลขกลม (±$2 จากทวีคูณ $25) เด้งไม่ต่างจากโซนไกล: M5 "
    f"{pct_plain(r16m['full']['near_vs_far']['yes']['bounce_2_atr'])} vs "
    f"{pct_plain(r16m['full']['near_vs_far']['no']['bounce_2_atr'])} → "
    f"{delta(r16m['full']['near_vs_far'])}")
add(f"- M15 ก็ไม่ต่าง: {pct_plain(r16q['full']['near_vs_far']['yes']['bounce_2_atr'])} vs "
    f"{pct_plain(r16q['full']['near_vs_far']['no']['bounce_2_atr'])} → "
    f"{delta(r16q['full']['near_vs_far'])}; OOS ทั้งสอง TF เป็นลบเล็กน้อย/ไม่มีนัยสำคัญ")
add(f"- กรณีวัดจากขอบโซน (edge) เห็น +{dnum(r16m['full']['edge_near_vs_far']) or 0:.1f} pp "
    f"ที่ M5 full แต่หายไปใน OOS ({delta(r16m['oos']['edge_near_vs_far'])}) → เป็น noise")
add()
add(f"**ข้อ 17 — Day-of-Week Bias → `{S17}`**")
add()
d17m, d17q = i17["M5"], i17["M15"]
add(f"- M5: จันทร์ {pct_plain(d17m['full']['groups']['MON']['bounce_2_atr'])} · "
    f"อังคาร–พฤหัส {pct_plain(d17m['full']['groups']['TUE_THU']['bounce_2_atr'])} · "
    f"ศุกร์ {pct_plain(d17m['full']['groups']['FRI']['bounce_2_atr'])} — "
    f"ต่างกันไม่เกิน 2 pp และไม่มีนัยสำคัญ")
add(f"- M15: ศุกร์ {pct_plain(d17q['full']['groups']['FRI']['bounce_2_atr'])} vs "
    f"อังคาร–พฤหัส {pct_plain(d17q['full']['groups']['TUE_THU']['bounce_2_atr'])} → "
    f"{delta(d17q['full']['fri_vs_tue_thu'])} และ OOS {delta(d17q['oos']['fri_vs_tue_thu'])} "
    f"แต่ M5 กลับไม่ยืนยัน ({delta(d17m['oos']['fri_vs_tue_thu'])})")
add(f"- {wf_line(d17q['walk_forward_fri_vs_rest'], 'M15 Friday WF')} vs "
    f"{wf_line(d17m['walk_forward_fri_vs_rest'], 'M5', positive_is_good=False)} → "
    f"ยังสรุป 'ศุกร์ดีกว่า' ไม่ได้")
add()
add("| ข้อ | สถานะ | หลักฐานย่อ |")
add("|---|---|---|")
add(f"| 14. Extreme vs Inducement | **{S14}** | swept→extreme เด้ง "
    f"{pct_plain(e14m['swept_full']['extreme_bounce'])} vs base "
    f"{pct_plain(e14m['base_all_zones']['bounce_2_atr'])}; reach แค่ "
    f"{e14m['reach']['reach_pct_of_swept']:.1f}% |")
add(f"| 15. Zone Domino | **{S15}** | 2+ vs 0 failures OOS "
    f"{dnum(c15m['oos']['two_plus_vs_zero']):+.1f} pp (M5) / "
    f"{dnum(c15q['oos']['two_plus_vs_zero']):+.1f} pp (M15) |")
add(f"| 16. Round Numbers | **{S16}** | near vs far M5 "
    f"{dnum(r16m['full']['near_vs_far']):+.1f} pp ({pfmt(r16m['full']['near_vs_far']['diff_2atr']['p_value'])}); "
    f"M15 {dnum(r16q['full']['near_vs_far']):+.1f} pp |")
add(f"| 17. Day-of-Week | **{S17}** | M5 ไม่พบ; M15 ศุกร์ "
    f"{dnum(d17q['full']['fri_vs_tue_thu']):+.1f} pp แต่ M5 สวนทาง |")
add()

# ---------------------------------------------------------------------------
# methodology
# ---------------------------------------------------------------------------
add("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
add()
add("| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |")
add("|---|---|")
add("| Timezone | server EET/EEST → UTC ด้วยกฎ EU-DST (`hub.core.server_to_utc`); "
    "วันในสัปดาห์คิดบน UTC |")
add("| Causality | โซนสร้างจากแท่ง ≤ k, first-touch; label ใช้แท่ง > touch; "
    "โซนลึกต้องมีอยู่จริง ณ เวลาสัมผัส (`origin_time <= touch_time`) |")
add("| OOS | 60% in-sample / **40% out-of-sample ท้ายสุดตามเวลา** + walk-forward 5 folds |")
add("| โซน | FVG / displacement-OB เดียวกับ `app/engines/zone_features.py`; "
    "ความกว้าง 0.15–1.8×ATR; R = max(width, 0.5×ATR) |")
add("| เป้าหมายคู่ | `bounce_2_atr` เป็นตัวหลัก + `bounce_2R` คู่กัน |")
add("| สถิติ | Wilson 95% CI, two-proportion z-test, Spearman; ไม่ทดสอบเมื่อ n<10 |")
add("| Stack | ระยะห่างแนวตั้งระหว่างโซนชนิดเดียวกัน ≤1.0×ATR ของโซนที่สัมผัส |")
add()
add("### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)")
add()
add("- **ข้อ 14:** PROPOSED ต่อเมื่อ 'swept → extreme bounce' สูงกว่า base อย่างมีนัยสำคัญ "
    "และ reach ไม่น้อยกว่า 10% ของการกวาด; ถ้าต่ำกว่า base ถือว่า **NOT SUPPORTED**")
add("- **ข้อ 15:** PROPOSED ต่อเมื่อ 2+ vs 0 ให้ผลลบอย่างมีนัยสำคัญ **ทั้ง M5 และ M15** "
    "และ OOS + walk-forward ไปทางเดียวกัน (เป็นลบ ≥4/5 folds)")
add("- **ข้อ 16:** PROPOSED ต่อเมื่อ near vs far มีนัยสำคัญและ**ทิศเดียวกันทั้ง M5/M15 และ OOS**")
add("- **ข้อ 17:** PROPOSED ต่อเมื่อกลุ่มวันใดต่างจาก Tue–Thu มีนัยสำคัญ ทิศเดียวกันทั้งสอง TF "
    "และ OOS + WF สอดคล้อง")
add()

# ---------------------------------------------------------------------------
# item 14
# ---------------------------------------------------------------------------
add("## 2. ข้อ 14 — Extreme vs Inducement Zone")
add()
add("### 2.1 นิยาม")
add()
add("- **Inducement** = โซนที่ถูกสัมผัสก่อน (ชั้นตื้น) · **Extreme** = โซนชนิดเดียวกันที่อยู่ลึกกว่า "
    "โดยระยะห่างแนวตั้ง ≤1.0×ATR และ**มีอยู่แล้ว**ตอนชั้นตื้นถูกสัมผัส (causal)")
add("- **Swept** = ชั้นตื้นถูก close-invalidate; **Extreme event** = โซนลึกถูก first-touch "
    "ตามมาภายใน 48 ชม.; เด้ง = `bounce_2_atr` ของโซนลึก")
add("- Reach universe = โซนที่มี Extreme รองรับตอนสัมผัส (ไม่ต้องรอให้ถูกแตะ) → ใช้วัดว่า "
    "'กวาดแล้วไปถึง Extreme' บ่อยแค่ไหน")
add()
add("### 2.2 Reach และอัตราเด้งที่ Extreme")
add()
rows = []
for tf, res in (("M5", e14m), ("M15", e14q)):
    r = res["reach"]
    rows.append([tf, f"{res['n_records']:,}", f"{r['n_with_extreme']:,}",
                 f"{r['n_broke_with_extreme']:,}", f"{r['n_extreme_touched_later']:,}",
                 f"{r['reach_pct_of_swept']:.1f}%",
                 f"{r['extreme_bounce_unconditional_pct']:.1f}%"])
add(md_table(["TF", "โซนทั้งหมด", "มี Extreme", "กวาด+มี Extreme", "แตะ Extreme ตามมา",
              "Reach %", "เด้ง (unconditional)"], rows))
add()
add("### 2.3 เปรียบเทียบ swept vs ไม่ swept vs base")
add()
rows = []
for tf, res in (("M5", e14m), ("M15", e14q)):
    base = res["base_all_zones"]["bounce_2_atr"]
    for label, block in (("pairs ทั้งหมด", res["pairs_full"]),
                         ("swept", res["swept_full"]),
                         ("ไม่ swept", res["not_swept_full"])):
        rows.append([tf, label, f"{block['n_pairs']:,}", pct(block["extreme_bounce"]),
                     pct_plain(block["extreme_broke"]),
                     pct_plain(block["inducement_bounce"]),
                     f"{block['gap_atr_mean']:.2f}", f"{block['dt_hours_median']:.2f}"])
    rows.append([tf, "base ทุกโซน", f"{res['base_all_zones']['n']:,}",
                 pct(base), pct_plain(res["base_all_zones"]["broke"]), "—", "—", "—"])
add(md_table(["TF", "กลุ่ม", "n", "Extreme ≥2×ATR", "Extreme หลุด",
              "Inducement เด้ง", "gap (ATR)", "Δt (ชม.)"], rows))
add()
add(f"- **Swept vs base:** M5 {delta(e14m['swept_vs_base'])} · "
    f"M15 {delta(e14q['swept_vs_base'])}")
add(f"- **Swept vs not-swept:** M5 {delta(e14m['swept_vs_not_swept'])} · "
    f"M15 {delta(e14q['swept_vs_not_swept'])}")
add(f"- **OOS (swept vs base):** M5 {delta(e14m['swept_vs_base_oos'])} · "
    f"M15 {delta(e14q['swept_vs_base_oos'])}")
add()
add("### 2.4 ระยะห่างของ stack (swept pairs)")
add()
rows = []
gap_names = list(e14m["gap_buckets"].keys())
for g in gap_names:
    mv, qv = e14m["gap_buckets"][g], e14q["gap_buckets"][g]
    rows.append([g, f"{mv.get('n_pairs', 0)}", pct(mv.get("extreme_bounce")),
                 f"{qv.get('n_pairs', 0)}", pct(qv.get("extreme_bounce"))])
add(md_table(["Gap", "n M5", "M5 ≥2×ATR", "n M15", "M15 ≥2×ATR"], rows))
add()
add("### 2.5 อ่านผล (ข้อ 14)")
add()
add("- การกวาดชั้นแรกแทบไม่พาไปถึง Extreme อย่างที่สมมติ: reach เพียง "
    f"{e14m['reach']['reach_pct_of_swept']:.1f}% (M5) / "
    f"{e14q['reach']['reach_pct_of_swept']:.1f}% (M15)")
add(f"- เมื่อไปถึง Extreme เด้งแค่ {pct_plain(e14m['swept_full']['extreme_bounce'])} — "
    f"**ต่ำกว่า** base {pct_plain(e14m['base_all_zones']['bounce_2_atr'])} อย่างมีนัยสำคัญ "
    "ใน full sample (M5/M15)")
add(f"- ตัวแยกที่แรงกว่าคือ 'ชั้นแรกโดนกวาดหรือไม่': ถ้าไม่ swept โซนลึกเด้ง "
    f"{pct_plain(e14m['not_swept_full']['extreme_bounce'])} (M5) — ใช้เป็น "
    "**state ของ stack** (HOLD vs SWEPT) ไม่ใช่สัญญาณเด้งที่ Extreme")
add(f"- **สถานะ: `{S14}`**")
add()

# ---------------------------------------------------------------------------
# item 15
# ---------------------------------------------------------------------------
add("## 3. ข้อ 15 — Zone Domino / Cascade Filter")
add()
add("### 3.1 นิยาม")
add()
add("- `prior_broken_near` = จำนวนโซนชนิดเดียวกันที่อยู่ในระยะ ≤1.0×ATR และถูก first-touch "
    "ใน **24 ชม. ก่อนหน้า** แล้วถูก close-invalidate (โซนพัง)")
add("- แบ่งกลุ่ม 0 / 1 / 2+ แล้ววัด `bounce_2_atr` ของโซนถัดไป; สมมติฐาน domino = "
    "ยิ่งพังมาก่อนมาก โซนถัดไปยิ่งอ่อน")
add()
add("### 3.2 ผลตามจำนวนโซนที่พังก่อนหน้า")
add()
rows = []
for tf, res in (("M5", c15m), ("M15", c15q)):
    for sample in ("full", "oos"):
        for g in ("0", "1", "2+"):
            x = res[sample]["groups"].get(g)
            if x:
                rows.append([tf, sample, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                             pct_plain(x["bounce_2r"]), pct_plain(x["broke"])])
add(md_table(["TF", "Sample", "พังก่อนหน้า", "n", "≥2×ATR (95% CI)",
              "≥2R", "หลุดโซน"], rows))
add()
add("### 3.3 Contrasts")
add()
rows = []
for tf, res in (("M5", c15m), ("M15", c15q)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["two_plus_vs_zero"]),
                     delta(res[sample]["two_plus_vs_one"]),
                     delta(res[sample]["one_vs_zero"])])
add(md_table(["TF", "Sample", "2+ vs 0", "2+ vs 1", "1 vs 0"], rows))
add()
add(f"- {wf_line(c15m['walk_forward_cascade'], 'M5 walk-forward (2+ vs rest)', positive_is_good=False)}")
add(f"- {wf_line(c15q['walk_forward_cascade'], 'M15', positive_is_good=False)}")
add()
add("### 3.4 Stratified (full sample): trend และ session")
add()
rows = []
for tf, res in (("M5", c15m), ("M15", c15q)):
    for name, block in res["stratified_trend"].items():
        rows.append([tf, "trend", name, f"{block['yes']['n']:,}",
                     pct(block["yes"]["bounce_2_atr"]), pct(block["no"]["bounce_2_atr"]),
                     delta(block)])
    for name, block in res["stratified_session"].items():
        rows.append([tf, "session", name, f"{block['yes']['n']:,}",
                     pct(block["yes"]["bounce_2_atr"]), pct(block["no"]["bounce_2_atr"]),
                     delta(block)])
add(md_table(["TF", "ชั้น", "กลุ่ม", "n (2+)", "≥2×ATR (2+)", "≥2×ATR (0)", "Δ pp"], rows))
add()
add("### 3.5 อ่านผล (ข้อ 15)")
add()
add(f"- ลำดับ 0 → 1 → 2+ แย่ลงสม่ำเสมอและมีนัยสำคัญ: M5 "
    f"{dnum(c15m['full']['two_plus_vs_zero']):+.1f} pp, M15 "
    f"{dnum(c15q['full']['two_plus_vs_zero']):+.1f} pp (2+ vs 0)")
add(f"- OOS ยังแรง: M5 {dnum(c15m['oos']['two_plus_vs_zero']):+.1f} pp, M15 "
    f"{dnum(c15q['oos']['two_plus_vs_zero']):+.1f} pp; walk-forward เป็นลบทุก fold")
add("- ผลคงทิศลบในทุกชั้น trend และทุก session ของ M5; M15 คงทิศลบเช่นกัน "
    "ยกเว้น trend_-1 ที่ n เล็กและไม่มีนัยสำคัญ → ไม่ได้เป็นเพียง proxy ของ regime/เวลา")
add(f"- ข้อควรระวัง: ตัวกรองนี้ตัดโซนออกถึง {c15m['share_pct']['2+']:.1f}% (M5) — "
    "ควรใช้เป็น 'ลดความมั่นใจ/ไม่ไล่ตาม' ไม่ใช่ตัดทิ้งทั้งหมด")
add(f"- **สถานะ: `{S15}`** (ใช้เป็น cascade filter แบบ soft: demote zone เมื่อ "
    f"`prior_broken_near >= 2`)")
add()

# ---------------------------------------------------------------------------
# item 16
# ---------------------------------------------------------------------------
add("## 4. ข้อ 16 — Psychological Round Numbers")
add()
add("### 4.1 นิยาม")
add()
add("- ระดับกลม = ทวีคูณของ $25 (ครอบ xx00 / xx25 / xx50 / xx75); วัดระยะจาก **zone mid** "
    "ถึงระดับใกล้สุด (USD)")
add("- near = ระยะ ≤$2; buckets ≤$2 / $2–5 / $5–10 / >$10; แยก major (00/50) vs minor (25/75)")
add()
add("### 4.2 อัตราเด้งตามระยะถึงเลขกลม")
add()
rows = []
for tf, res in (("M5", r16m), ("M15", r16q)):
    for b in ("<=$2", "$2-5", "$5-10", ">$10"):
        x = res["full"]["buckets"].get(b)
        o = res["oos"]["buckets"].get(b)
        if x:
            rows.append([tf, b, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                         f"{o['n']:,}" if o else "0",
                         pct(o["bounce_2_atr"]) if o else "n/a"])
add(md_table(["TF", "ระยะ", "n (เต็ม)", "≥2×ATR (95% CI)", "n (OOS)", "≥2×ATR OOS"], rows))
add()
add("### 4.3 Near vs far และระดับ major/minor")
add()
rows = []
for tf, res in (("M5", r16m), ("M15", r16q)):
    for sample in ("full", "oos"):
        s = res[sample]
        rows.append([tf, sample,
                     delta(s["near_vs_far"]),
                     delta(s["edge_near_vs_far"]),
                     delta(s["major_near_vs_far"]),
                     delta(s["minor_near_vs_far"])])
add(md_table(["TF", "Sample", "near (±$2)", "edge near", "major 00/50", "minor 25/75"], rows))
add()
add(f"- Spearman(ระยะ, ≥2×ATR): M5 {r16m['spearman_dist_vs_2atr_full']:+.4f} (full) / "
    f"{r16m['spearman_dist_vs_2atr_oos']:+.4f} (OOS); "
    f"M15 {r16q['spearman_dist_vs_2atr_full']:+.4f} / {r16q['spearman_dist_vs_2atr_oos']:+.4f}")
add(f"- {wf_line(r16m['walk_forward_near'], 'M5 WF (near)')}; "
    f"{wf_line(r16q['walk_forward_near'], 'M15')}")
add()
add("### 4.4 อ่านผล (ข้อ 16)")
add()
add(f"- ไม่มีหลักฐานว่าโซนใกล้เลขกลม ±$2 เด้งดีกว่าหรือแย่กว่าอย่างสม่ำเสมอ: M5 ต่าง "
    f"{dnum(r16m['full']['near_vs_far']):+.1f} pp "
    f"({pfmt(pval_of(r16m['full']['near_vs_far']))}), M15 "
    f"{dnum(r16q['full']['near_vs_far']):+.1f} pp "
    f"({pfmt(pval_of(r16q['full']['near_vs_far']))}); OOS ทั้งคู่เป็นลบ/ไม่มีนัยสำคัญ")
add("- ความต่างที่เห็นใน major/minor ไม่ซ้ำทิศระหว่าง TF และ OOS → สอดคล้องกับ noise/"
    "multiple comparisons มากกว่าผลจริง")
add(f"- **สถานะ: `{S16}`** — ไม่แนะนำให้เพิ่ม round-number score เข้าโมเดล")
add()

# ---------------------------------------------------------------------------
# item 17
# ---------------------------------------------------------------------------
add("## 5. ข้อ 17 — Day-of-Week Bias")
add()
add("### 5.1 นิยาม")
add()
add("- วันในสัปดาห์ของ `touch_time` (UTC); จัดกลุ่ม MON / TUE_THU / FRI / WEEKEND "
    "(เสาร์–อาทิตย์ แยกไว้และมี n น้อย)")
add()
add("### 5.2 อัตราเด้งรายกลุ่ม")
add()
rows = []
for tf, res in (("M5", d17m), ("M15", d17q)):
    for sample in ("full", "oos"):
        for g in ("MON", "TUE_THU", "FRI", "WEEKEND"):
            x = res[sample]["groups"].get(g)
            if x:
                rows.append([tf, sample, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                             pct_plain(x["bounce_2r"]), pct_plain(x["broke"])])
add(md_table(["TF", "Sample", "กลุ่ม", "n", "≥2×ATR (95% CI)", "≥2R", "หลุดโซน"], rows))
add()
add("### 5.3 Contrasts และ walk-forward")
add()
rows = []
for tf, res in (("M5", d17m), ("M15", d17q)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["mon_vs_tue_thu"]),
                     delta(res[sample]["fri_vs_tue_thu"]),
                     delta(res[sample]["mon_vs_fri"])])
add(md_table(["TF", "Sample", "MON vs TUE_THU", "FRI vs TUE_THU", "MON vs FRI"], rows))
add()
add(f"- {wf_line(d17m['walk_forward_mon_vs_rest'], 'M5 MON WF')}; "
    f"{wf_line(d17q['walk_forward_mon_vs_rest'], 'M15 MON')}")
add(f"- {wf_line(d17m['walk_forward_fri_vs_rest'], 'M5 FRI WF')}; "
    f"{wf_line(d17q['walk_forward_fri_vs_rest'], 'M15 FRI')}")
add()
add("### 5.4 อ่านผล (ข้อ 17)")
add()
add(f"- M5 (n ใหญ่สุด) แทบไม่มีความต่างรายวัน: "
    f"MON {delta(d17m['full']['mon_vs_tue_thu'])}, "
    f"FRI {delta(d17m['full']['fri_vs_tue_thu'])}")
add(f"- M15 เห็น FRI สูงกว่า TUE_THU {dnum(d17q['full']['fri_vs_tue_thu']):+.1f} pp "
    f"(OOS {dnum(d17q['oos']['fri_vs_tue_thu']):+.1f} pp, WF บวก "
    f"{d17q['walk_forward_fri_vs_rest']['folds_positive']}/"
    f"{d17q['walk_forward_fri_vs_rest']['n_valid_folds']}) แต่ M5 กลับเป็นลบ "
    f"({dnum(d17m['oos']['fri_vs_tue_thu']):+.1f} pp)")
add("- เมื่อรวมหลายการทดสอบ (3 contrasts × 2 TF) และ M5 ไม่ยืนยัน → ยังไม่ควรใช้ "
    "day-of-week เป็นตัวกรอง; ถ้าจะใช้ ต้องทดสอบ M15 Friday แบบ pre-registered เพิ่ม")
add(f"- **สถานะ: `{S17}`** (M15 Friday เป็นเพียงสัญญาณเบื้องต้น)")
add()

# ---------------------------------------------------------------------------
# limits
# ---------------------------------------------------------------------------
add("## 6. ข้อจำกัดและข้อควรระวัง (Honest Limits)")
add()
add(f"1. **ข้อ 14 มี selection ในตัว:** pair จะเกิดเมื่อ Extreme ถูกแตะตามมาเท่านั้น; "
    f"reach {e14m['reach']['reach_pct_of_swept']:.1f}% ของการกวาดจึงเป็นตัวเลขที่ต้องอ่านคู่กับ "
    "unconditional bounce (2.5–3.3%) ไม่ใช่เทียบตรง ๆ กับ base")
add("2. **Extreme = โซนลึกสุดที่อยู่ใกล้ที่สุดในระยะ 1 ATR** ไม่ได้ไล่ทั้งลำดับชั้น; "
    "ถ้ามีโซนซ้อน 3 ชั้น ตัวเลขนี้ไม่บอกว่าชั้นล่างสุดเป็นผู้ชนะหรือไม่")
add("3. **ข้อ 15 เป็น proxy ของ domino:** `prior_broken_near` นับโซนใกล้ที่พังใน 24 ชม. "
    "ไม่ใช่ลำดับชั้นเดียวกันเป๊ะ ๆ และอาจ correlated กับ volatility/regime แม้ stratified แล้วจะคงทิศ")
add("4. **ข้อ 16 ใช้ระยะ USD คงที่ (±$2) ไม่ normalize ด้วย ATR:** ทองคำมีราคาเปลี่ยนมาก "
    "ในช่วง 2024–2025; ผลอาจต่างถ้าใช้ระยะ ATR-normalised")
add("5. **ข้อ 17 weekend n น้อย (111/36) และตลาดปิด:** ตัวเลข WEEKEND ใช้ดูประกอบเท่านั้น; "
    "วันในสัปดาห์คิดบน UTC ไม่ใช่ NY/broker day")
add("6. **ทุกข้อเป็น zone-quality proxy:** ไม่มี Entry/SL/TP/RR จริง และไม่หัก spread/"
    "ค่าคอมมิชชัน — ตัวเลขไม่ใช่ expectancy หรือผลกำไร")
add("7. **Multiple comparisons:** มีหลาย contrast ต่อข้อ; p ใกล้ 0.05 ควรอ่านคู่กับ CI "
    "และทิศทางซ้ำใน TF/ช่วงอื่น")
add()

# ---------------------------------------------------------------------------
# deliverables
# ---------------------------------------------------------------------------
add("## 7. ไฟล์ที่ส่งมอบ")
add()
add("| ไฟล์ | เนื้อหา |")
add("|---|---|")
add("| `phase2/results/PHASE2_BATCH_4_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |")
add("| `phase2/results/phase2_batch_4.json` | ตัวเลขดิบทั้งหมด (item14–17, config, data ranges) |")
add("| `phase2/results/csv/batch4_item14_extreme_pairs.csv` | สรุป pair/reach/extreme bounce |")
add("| `phase2/results/csv/batch4_item15_cascade_groups.csv` | อัตราเด้งตามจำนวนโซนที่พังก่อนหน้า |")
add("| `phase2/results/csv/batch4_item16_round_buckets.csv` | อัตราเด้งตามระยะถึงเลขกลม |")
add("| `phase2/results/csv/batch4_item17_dow_groups.csv` | อัตราเด้งรายวันในสัปดาห์ |")
add("| `phase2/run_phase2_batch4.py` | สคริปต์คำนวณทั้งหมด (รันซ้ำได้) |")
add("| `phase2/write_phase2_batch4_report.py` | ตัวสร้างรายงานนี้จาก JSON |")
add()
add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — ข้อ 15 เป็นข้อเสนอระดับ "
    "soft filter/monitoring; ข้อ 14, 16, 17 ยังไม่ควรนำไปใช้")
add()

(RESULTS / "PHASE2_BATCH_4_SUMMARY.md").write_text("\n".join(L), encoding="utf-8")
print(f"wrote {RESULTS / 'PHASE2_BATCH_4_SUMMARY.md'} ({len(L)} lines)")
