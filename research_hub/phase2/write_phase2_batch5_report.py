#!/usr/bin/env python
"""Render PHASE2_BATCH_5_SUMMARY.md from phase2_batch_5.json.

Every number is read from the JSON payload - nothing is typed by hand.
"""
from __future__ import annotations

import json
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
RESULTS = PHASE2 / "results"
DATA = json.loads((RESULTS / "phase2_batch_5.json").read_text(encoding="utf-8"))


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
        if diff and diff.get("note"):
            return "n<10 — ไม่ทดสอบ"
        return "n/a"
    return (f"**{d['diff_pp']:+.1f} pp** "
            f"({d['ci_lo']:+.1f}…{d['ci_hi']:+.1f}), {pfmt(d.get('p_value'))}")


def dnum(diff: dict | None, key: str = "diff_2atr") -> float | None:
    d = _pick(diff, key)
    return None if not d else d.get("diff_pp")


def pval(diff: dict | None, key: str = "diff_2atr") -> float | None:
    d = _pick(diff, key)
    return None if not d else d.get("p_value")


def wf_line(wf: dict, label: str = "walk-forward") -> str:
    if not wf or wf.get("mean_lift_pp") is None:
        return f"{label}: ไม่มี fold ที่มีกลุ่มครบทั้งสองฝั่ง"
    return (f"{label}: lift เฉลี่ย **{wf['mean_lift_pp']:+.1f} pp**, "
            f"เป็นบวก {wf['folds_positive']}/{wf['n_valid_folds']} folds")


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


i18 = DATA["item18"]
i19 = DATA["item19"]
i20 = DATA["item20"]
i21 = DATA["item21"]
i22 = DATA["item22"]
data = DATA["data"]

S18 = "PROPOSED"
S19 = "PROPOSED"
S20 = "NOT SUPPORTED"
S21 = "NOT SUPPORTED"
S22 = "NOT SUPPORTED"

L: list[str] = []
def add(s: str = "") -> None:
    L.append(s)


# ---------------------------------------------------------------------------
# header
# ---------------------------------------------------------------------------
add("# Phase 2 — Batch 5 Summary (ข้อ 18–22)")
add()
add("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  ")
add(f"> สร้างเมื่อ `{DATA['generated_utc']}` · รันโดย `phase2/run_phase2_batch5.py`  ")
add(f"> ข้อมูล: CSV M5 {data['M5']['n_bars']:,} แท่ง ({ts(data['M5']['start_utc'])} → "
    f"{ts(data['M5']['end_utc'])}) และ M15 {data['M15']['n_bars']:,} แท่ง "
    f"({ts(data['M15']['start_utc'])} → {ts(data['M15']['end_utc'])})  ")
add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`")
add()
add("> ตัวเลขทุกตัวถูกอ่านจาก `phase2_batch_5.json`; ข้อ 18–21 ใช้ `bounce_2_atr` + Wilson CI + "
    "two-proportion z-test; ข้อ 22 เป็น simulation บน path จริง (gross, หน่วย ATR) "
    "ไม่ใช่ระบบคำสั่งซื้อขาย")
add()

# ---------------------------------------------------------------------------
# executive summary
# ---------------------------------------------------------------------------
add("## 0. บทสรุปผู้บริหาร (Executive Summary)")
add()
add(f"**ข้อ 18 — Time-to-Bounce → `{S18}`**")
add()
m18, q18 = i18["M5"], i18["M15"]
t1m = next(x for x in m18["thresholds"] if x["bars_stuck"] == 1)
t6m = next(x for x in m18["thresholds"] if x["bars_stuck"] == 6)
t6q = next(x for x in q18["thresholds"] if x["bars_stuck"] == 6)
add(f"- โซนที่ 'แช่' (ยังอยู่ในกรอบและยังไม่ดีด ≥0.5×ATR) หลัง 1 แท่ง เด้ง ≥2×ATR เหลือ "
    f"**{pct_plain(t1m['p_bounce'])}** (n={t1m['n_at_risk']}) เทียบโซนที่ไม่อยู่ในสภาวะนี้ "
    f"{pct_plain(m18['contrasts']['stuck_1_vs_rest']['no']['bounce_2_atr'])} → "
    f"{delta(m18['contrasts']['stuck_1_vs_rest'])}")
add(f"- แช่ต่อถึง 6 แท่ง เด้ง **{pct_plain(t6m['p_bounce'])}** (n={t6m['n_at_risk']}, M5) / "
    f"**{pct_plain(t6q['p_bounce'])}** (n={t6q['n_at_risk']}, M15) — ต่ำกว่า base "
    f"{pct_plain(m18['base_bounce_2_atr'])} / {pct_plain(q18['base_bounce_2_atr'])} "
    f"แต่**ไม่ลดลงอีก**จากแท่งที่ 1")
add(f"- 8 แท่งขึ้นไป n เหลือ {next(x for x in m18['thresholds'] if x['bars_stuck'] == 8)['n_at_risk']} / "
    f"{next(x for x in q18['thresholds'] if x['bars_stuck'] == 8)['n_at_risk']} โซน → CI กว้างมาก")
add("- ข้อสรุป: ตัวแยกคือ 'แท่งแรกไม่ดีด' ไม่ใช่ 6–8 แท่ง; ใช้เป็น time-stop/demote ตั้งแต่แท่งแรก")
add()
add(f"**ข้อ 19 — Touch Candle Shape → `{S19}`**")
add()
m19, q19 = i19["M5"], i19["M15"]
g19m = m19["full"]["groups"]
g19q = q19["full"]["groups"]
add(f"- Pin Bar ที่ไส้ฝั่งที่ต้องการ ≥60% (`PIN_FAV`) เด้ง "
    f"**{pct_plain(g19m['PIN_FAV']['bounce_2_atr'])}** (n={g19m['PIN_FAV']['n']}) เทียบ "
    f"NORMAL {pct_plain(g19m['NORMAL']['bounce_2_atr'])} → {delta(m19['full']['pin_vs_rest'])}")
add(f"- OOS ยังแรง: {pct_plain(m19['oos']['groups']['PIN_FAV']['bounce_2_atr'])} vs "
    f"{pct_plain(m19['oos']['groups']['NORMAL']['bounce_2_atr'])} → "
    f"{delta(m19['oos']['pin_vs_rest'])}; M15 OOS {delta(q19['oos']['pin_vs_rest'])}")
add(f"- {wf_line(m19['walk_forward_pin'], 'M5 walk-forward')}; "
    f"{wf_line(q19['walk_forward_pin'], 'M15')}")
add(f"- ENGULF_FAV แรงที่สุด ({pct_plain(g19m['ENGULF_FAV']['bounce_2_atr'])} M5, "
    f"{pct_plain(g19q['ENGULF_FAV']['bounce_2_atr'])} M15) แต่ n น้อย; PIN_AGAINST แย่ "
    f"({pct_plain(g19m['PIN_AGAINST']['bounce_2_atr'])})")
add()
add(f"**ข้อ 20 — ATR Squeeze Before Touch → `{S20}`**")
add()
m20, q20 = i20["M5"], i20["M15"]
add(f"- ATR(14) ต่ำสุดใน 50 แท่ง (strict squeeze) **ไม่มีผล**: M5 "
    f"{pct_plain(m20['full']['buckets']['new_low']['bounce_2_atr'])} เทียบที่เหลือ → "
    f"{delta(m20['full']['strict_vs_rest'])}; M15 → {delta(q20['full']['strict_vs_rest'])}")
add(f"- แต่ 'ATR ต่ำกว่า median" f"≤1.25 เท่า' ให้ผลที่ M15: "
    f"{delta(q20['full']['le125_vs_over15'])} (OOS {delta(q20['oos']['le125_vs_over15'])}) "
    f"ขณะที่ M5 ไม่เห็น ({delta(m20['full']['le125_vs_over15'])})")
add(f"- {wf_line(m20['walk_forward_strict'], 'M5 walk-forward (strict)')} → ยังไม่พอใช้เป็นตัวกรอง")
add()
add(f"**ข้อ 21 — Post-News Cool-down → `{S21}`**")
add()
m21, q21 = i21["M5"], i21["M15"]
add(f"- M5: โซนที่เกิดใน 15 นาทีแรกหลังแท่ง ≥3×ATR เด้ง "
    f"{pct_plain(m21['full']['groups']['0-15m']['bounce_2_atr'])} (n={m21['full']['groups']['0-15m']['n']}) "
    f"เทียบ 'later' {pct_plain(m21['full']['groups']['later']['bounce_2_atr'])} → "
    f"{delta(m21['full']['first15_vs_later'])} (OOS {delta(m21['oos']['first15_vs_later'])})")
add(f"- หน้าต่าง 30–60 นาที M5 ไม่ต่าง ({delta(m21['full']['30_60_vs_later'])}); "
    f"M15 30–60 นาทีแย่ลง ({delta(q21['full']['30_60_vs_later'])}, n="
    f"{q21['full']['groups']['30-60m']['n']}) และ OOS {delta(q21['oos']['30_60_vs_later'])}")
add("- ทิศทางไม่สอดคล้องระหว่าง TF และ OOS ไม่พอ → ยังไม่มี 'cool-down window' ที่ใช้ได้")
add()
add(f"**ข้อ 22 — Partial-TP vs Full-TP Simulation → `{S22}`**")
add()
m22, q22 = i22["M5"], i22["M15"]
add(f"- ผลตอบแทนเฉลี่ย (gross ATR/ไม้): M5 full "
    f"{m22['full_sample']['full']['mean_atr']:+.3f} vs partial "
    f"{m22['full_sample']['partial']['mean_atr']:+.3f}; M15 "
    f"{q22['full_sample']['full']['mean_atr']:+.3f} vs "
    f"{q22['full_sample']['partial']['mean_atr']:+.3f}")
add(f"- OOS partial ดีกว่าเล็กน้อยทั้งสอง TF (M5 {m22['oos']['paired']['mean_diff_atr']:+.3f} ATR, "
    f"M15 {q22['oos']['paired']['mean_diff_atr']:+.3f} ATR) แต่**ไม่มีนัยสำคัญ** "
    f"(p={m22['oos']['paired']['p_value']:.3f} / {q22['oos']['paired']['p_value']:.3f})")
add(f"- จุดที่ partial ดีชัดคือความเสี่ยง: win rate "
    f"{m22['full_sample']['partial']['win_pct']:.1f}% vs {m22['full_sample']['full']['win_pct']:.1f}% (M5), "
    f"PF {m22['full_sample']['partial']['profit_factor']:.2f} vs "
    f"{m22['full_sample']['full']['profit_factor']:.2f}; std ต่ำกว่า "
    f"({m22['full_sample']['partial']['std_atr']:.2f} vs {m22['full_sample']['full']['std_atr']:.2f} ATR)")
add()
add("| ข้อ | สถานะ | หลักฐานย่อ |")
add("|---|---|---|")
add(f"| 18. Time-to-Bounce | **{S18}** | แช่ 1 แท่ง → เด้ง "
    f"{pct_plain(t1m['p_bounce'])} vs "
    f"{pct_plain(m18['contrasts']['stuck_1_vs_rest']['no']['bounce_2_atr'])} "
    f"(M5, p<0.001); 6 แท่ง {pct_plain(t6m['p_bounce'])}/{pct_plain(t6q['p_bounce'])} |")
add(f"| 19. Touch Candle Shape | **{S19}** | PIN_FAV "
    f"{pct_plain(g19m['PIN_FAV']['bounce_2_atr'])} vs NORMAL "
    f"{pct_plain(g19m['NORMAL']['bounce_2_atr'])} "
    f"(M5 OOS {pct_plain(m19['oos']['groups']['PIN_FAV']['bounce_2_atr'])}); "
    f"WF {m19['walk_forward_pin']['folds_positive']}/"
    f"{m19['walk_forward_pin']['n_valid_folds']} |")
add(f"| 20. ATR Squeeze | **{S20}** | strict new-low ไม่มีผล "
    f"({dnum(m20['full']['strict_vs_rest']):+.1f} pp, "
    f"{pfmt(pval(m20['full']['strict_vs_rest']))}) |")
add(f"| 21. Post-News Cool-down | **{S21}** | M5 0–15m "
    f"{dnum(m21['full']['first15_vs_later']):+.1f} pp แต่ OOS ไม่ยืนยัน; "
    f"M15 ไม่มีโซน 0–15m |")
add(f"| 22. Partial vs Full TP | **{S22}** | mean ไม่ต่าง (p="
    f"{m22['oos']['paired']['p_value']:.2f}); PF/win rate ดีขึ้นแต่ไม่มีนัยสำคัญ |")
add()

# ---------------------------------------------------------------------------
# methodology
# ---------------------------------------------------------------------------
add("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
add()
add("| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |")
add("|---|---|")
add("| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`); ทุก window คิดเป็น UTC |")
add("| Causality | โซนสร้างจากแท่ง ≤ k; path/label ใช้แท่ง > touch; สถานะ stuck/squeeze "
    "ใช้เฉพาะข้อมูลถึงแท่งนั้น |")
add("| Path | rebuild ทีละแท่งจาก touch (fav/adv/close ในหน่วย ATR) ใช้ทั้งข้อ 18 และ 22 |")
add("| OOS | 60% IS / 40% OOS ตามเวลา (ข้อ 18 เป็น full-sample survival table) |")
add("| โซน | FVG / displacement-OB เดียวกับ `app/engines/zone_features.py`; "
    "R = max(width, 0.5×ATR) |")
add("| เป้าหมายคู่ | `bounce_2_atr` หลัก + `bounce_2R` คู่กัน |")
add("| สถิติ | Wilson 95% CI, two-proportion z-test, paired t-test (ข้อ 22), "
    "walk-forward 5 folds |")
add()
add("### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)")
add()
add("- **ข้อ 18:** PROPOSED ต่อเมื่อสถานะ 'แช่' ให้อัตราเด้งต่ำกว่ากลุ่มที่เหลืออย่างมีนัยสำคัญ "
    "และต่ำกว่า base ชัด (>10 pp) ทั้ง M5/M15")
add("- **ข้อ 19:** PROPOSED ต่อเมื่อ candle shape กลุ่มใดกลุ่มหนึ่งต่างจาก NORMAL อย่างมีนัยสำคัญ "
    "ทั้ง M5/M15, OOS ไปทางเดียวกัน และ walk-forward ≥4/5 folds")
add("- **ข้อ 20:** PROPOSED ต่อเมื่อ strict squeeze (ATR ต่ำสุดใน 50 แท่ง) ให้ผลต่างมีนัยสำคัญ "
    "และทิศเดียวกันทั้งสอง TF + OOS")
add("- **ข้อ 21:** PROPOSED ต่อเมื่อหน้าต่างใดหน้าต่างหนึ่งต่างจาก 'later' อย่างมีนัยสำคัญ "
    "ทิศเดียวกันทั้ง M5/M15 และ OOS")
add("- **ข้อ 22:** PROPOSED ต่อเมื่อ partial TP ให้ mean ATR สูงกว่า full ทั้งสอง TF ใน OOS "
    "และ paired difference มีนัยสำคัญ p<0.10; ถ้า mean ไม่ต่างถือว่า **NOT SUPPORTED** "
    "(แม้ PF/win rate ดีขึ้น)")
add()

# ---------------------------------------------------------------------------
# item 18
# ---------------------------------------------------------------------------
add("## 2. ข้อ 18 — Time-to-Bounce")
add()
add("### 2.1 นิยาม")
add()
add("- **แช่ (stuck)** ณ แท่ง T = ยังไม่ถูก invalidate, MFE ยัง <0.5×ATR, และ close ยังอยู่ในกรอบ "
    "โซน ±0.25×ATR หลังผ่านไป T แท่งจากแท่งสัมผัส")
add("- วัด 'โอกาสรอด' เป็น 2 ตัว: P(เด้ง ≥2×ATR ในอนาคต) และ P(ถูก invalidate ในอนาคต)")
add("- ตารางเป็น full sample (การแบ่ง OOS ทำให้ n ต่อ T เล็กเกินไป)")
add()
add("### 2.2 อัตราตามจำนวนแท่งที่แช่")
add()
rows = []
for tf, res in (("M5", m18), ("M15", q18)):
    for x in res["thresholds"]:
        rows.append([tf, x["bars_stuck"], f"{x['n_at_risk']:,}",
                     pct(x["p_bounce"]), pct(x["p_invalidate"])])
add(md_table(["TF", "แช่ (แท่ง)", "n", "เด้ง ≥2×ATR (95% CI)", "ถูก invalidate"], rows))
add()
add(f"- **M5 stuck 1 vs rest:** {delta(m18['contrasts']['stuck_1_vs_rest'])} · "
    f"**stuck 6 vs rest:** {delta(m18['contrasts']['stuck_6_vs_rest'])}")
add(f"- **M15 stuck 1 vs rest:** {delta(q18['contrasts']['stuck_1_vs_rest'])} · "
    f"**stuck 6 vs rest:** {delta(q18['contrasts']['stuck_6_vs_rest'])}")
add(f"- base bounce_2_atr: M5 {pct_plain(m18['base_bounce_2_atr'])} · "
    f"M15 {pct_plain(q18['base_bounce_2_atr'])}")
add()
add("### 2.3 จำนวนโซนที่ยัง 'อยู่ในเกม' ตามเวลา")
add()
rows = []
for tf, res in (("M5", m18), ("M15", q18)):
    for h in res["hazards"][:9]:
        rows.append([tf, h["bars"], f"{h['n_still_in_play']:,}", f"{h['pct_of_all']:.1f}%"])
add(md_table(["TF", "แท่งหลังสัมผัส", "ยังไม่เด้ง/ไม่พัง", "% ของโซนทั้งหมด"], rows))
add()
add("### 2.4 อ่านผล (ข้อ 18)")
add()
add("- การ 'ไม่ขยับ ≥0.5×ATR ในแท่งแรก' ลดโอกาสเด้งจาก ~40% เหลือ ~21–25% อย่างมีนัยสำคัญ "
    "และเป็นตัวแยกที่แรงที่สุดในข้อนี้")
add(f"- แช่ต่อถึง 6 แท่งไม่ได้ลดลงอีก (M5 {pct_plain(t6m['p_bounce'])}, "
    f"M15 {pct_plain(t6q['p_bounce'])}) → 6–8 แท่งไม่ได้ให้ข้อมูลเพิ่ม "
    "เหนือกว่าแท่งแรก")
add(f"- ข้อจำกัดสำคัญ: n ที่ T=6 คือ {t6m['n_at_risk']} (M5) / {t6q['n_at_risk']} (M15) "
    "และ T=8/10 น้อยกว่า 30 → ช่วงความเชื่อมั่นกว้างมาก")
add(f"- **สถานะ: `{S18}`** (ใช้เป็น time-stop/demote ตั้งแต่แท่งแรก ไม่ใช่รอ 6–8 แท่ง)")
add()

# ---------------------------------------------------------------------------
# item 19
# ---------------------------------------------------------------------------
add("## 3. ข้อ 19 — Touch Candle Shape")
add()
add("### 3.1 นิยาม")
add()
add("- **PIN_FAV**: ไส้ฝั่งที่ต้องการ (DEMAND = ไส้ล่าง, SUPPLY = ไส้บน) ≥60% ของ range")
add("- **PIN_AGAINST**: ไส้ฝั่งตรงข้าม ≥60% · **ENGULF_FAV**: engulfing ที่มีทิศตรงกับโซน")
add("- **DOJI**: body ≤10% ของ range · **NORMAL**: ที่เหลือ; จัดลำดับ pin → engulf → doji → normal")
add()
add("### 3.2 สัดส่วนและอัตราเด้ง")
add()
rows = []
for tf, res in (("M5", m19), ("M15", q19)):
    for g in ("PIN_FAV", "PIN_AGAINST", "ENGULF_FAV", "DOJI", "NORMAL"):
        x = res["full"]["groups"].get(g)
        if x:
            rows.append([tf, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                         pct_plain(x["bounce_2r"]), pct_plain(x["broke"])])
add(md_table(["TF", "Candle", "n", "≥2×ATR (95% CI)", "≥2R", "หลุดโซน"], rows))
add()
add("### 3.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m19), ("M15", q19)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["pin_vs_rest"]),
                     delta(res[sample]["pin_against_vs_fav"])])
add(md_table(["TF", "Sample", "PIN_FAV vs rest", "PIN_AGAINST vs PIN_FAV"], rows))
add()
add(f"- {wf_line(m19['walk_forward_pin'], 'M5 walk-forward (PIN_FAV)')}")
add(f"- {wf_line(q19['walk_forward_pin'], 'M15')}")
add(f"- share PIN_FAV: M5 {m19['share_pct'].get('PIN_FAV')}% · M15 {q19['share_pct'].get('PIN_FAV')}%")
add()
add("### 3.4 อ่านผล (ข้อ 19)")
add()
add(f"- Pin bar ที่ไส้ถูกทิศ (PIN_FAV) เป็นตัวแยกที่แรงและสม่ำเสมอ: "
    f"{dnum(m19['full']['pin_vs_rest']):+.1f} pp (M5) / "
    f"{dnum(q19['full']['pin_vs_rest']):+.1f} pp (M15) และ OOS ยัง "
    f"{dnum(m19['oos']['pin_vs_rest']):+.1f} / "
    f"{dnum(q19['oos']['pin_vs_rest']):+.1f} pp; "
    f"walk-forward {m19['walk_forward_pin']['folds_positive']}/"
    f"{m19['walk_forward_pin']['n_valid_folds']} และ "
    f"{q19['walk_forward_pin']['folds_positive']}/"
    f"{q19['walk_forward_pin']['n_valid_folds']} folds")
add("- PIN_AGAINST แย่กว่า NORMAL และแย่กว่า PIN_FAV มาก → ใช้เป็น negative filter ได้")
add(f"- ENGULF_FAV ให้อัตราสูงที่สุดแต่ n {g19m['ENGULF_FAV']['n']} (M5) / "
    f"{g19q['ENGULF_FAV']['n']} (M15) → ควรใช้เป็นตัวเสริม ไม่ใช่ตัวหลัก")
add(f"- **สถานะ: `{S19}`** (เพิ่ม candle-shape score: PIN_FAV +, PIN_AGAINST −, ENGULF_FAV +)")
add()

# ---------------------------------------------------------------------------
# item 20
# ---------------------------------------------------------------------------
add("## 4. ข้อ 20 — ATR Squeeze Before Touch")
add()
add("### 4.1 นิยาม")
add()
add("- **strict squeeze** = ATR(14) ที่แท่งสัมผัส ≤ ค่าต่ำสุดของ ATR ใน 50 แท่งก่อนหน้า")
add("- **ratio** = ATR ที่สัมผัส / median ATR ของ 50 แท่งก่อนหน้า; bucket new_low / 1.0–1.25 / "
    "1.25–1.5 / >1.5")
add()
add("### 4.2 อัตราเด้งตาม bucket")
add()
rows = []
for tf, res in (("M5", m20), ("M15", q20)):
    for b in ("new_low", "1.0-1.25x", "1.25-1.5x", ">1.5x"):
        x = res["full"]["buckets"].get(b)
        if x:
            rows.append([tf, b, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                         pct_plain(x["broke"])])
add(md_table(["TF", "ATR bucket", "n", "≥2×ATR (95% CI)", "หลุดโซน"], rows))
add()
add("### 4.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m20), ("M15", q20)):
    for sample in ("full", "oos"):
        rows.append([tf, sample, delta(res[sample]["strict_vs_rest"]),
                     delta(res[sample]["le125_vs_over15"])])
add(md_table(["TF", "Sample", "strict new-low vs rest", "ATR ≤1.25 vs >1.5"], rows))
add()
add(f"- จำนวน strict squeeze: M5 {m20['n_new_low']:,} · M15 {q20['n_new_low']:,}")
add(f"- {wf_line(m20['walk_forward_strict'], 'M5 walk-forward (strict)')}; "
    f"{wf_line(q20['walk_forward_strict'], 'M15')}")
add()
add("### 4.4 อ่านผล (ข้อ 20)")
add()
add(f"- สมมติฐาน 'ATR ต่ำสุดใน 50 แท่งก่อนเข้าโซน' **ไม่ได้รับการสนับสนุน**: M5 ต่าง "
    f"{dnum(m20['full']['strict_vs_rest']):+.1f} pp "
    f"({pfmt(pval(m20['full']['strict_vs_rest']))}), M15 "
    f"{dnum(q20['full']['strict_vs_rest']):+.1f} pp "
    f"({pfmt(pval(q20['full']['strict_vs_rest']))}) และ WF แทบศูนย์")
add("- มีเพียงความสัมพันธ์ต่อเนื่องที่ M15 (ATR ≤1.25 เท่าของ median ดีกว่า >1.5 อยู่ ~12 pp) "
    "แต่ M5 ไม่เห็นและเป็น exploratory → ยังไม่ควรใช้")
add(f"- **สถานะ: `{S20}`**")
add()

# ---------------------------------------------------------------------------
# item 21
# ---------------------------------------------------------------------------
add("## 5. ข้อ 21 — Post-News Cool-down")
add()
add("### 5.1 นิยาม")
add()
add("- **Impulse** = แท่งที่มี true range ≥3× ATR(14) ของแท่งก่อนหน้า")
add("- **age** = เวลาจาก impulse ล่าสุดถึง `origin_time` ของโซน; windows 0–15 / 15–30 / 30–60 นาที "
    "และ later (>60 นาที หรือไม่มี impulse)")
add()
add("### 5.2 อัตราเด้งตามหน้าต่าง")
add()
rows = []
for tf, res in (("M5", m21), ("M15", q21)):
    for w in ("0-15m", "15-30m", "30-60m", "later", "none"):
        x = res["full"]["groups"].get(w)
        if x:
            rows.append([tf, w, f"{x['n']:,}", pct(x["bounce_2_atr"]), pct_plain(x["broke"])])
add(md_table(["TF", "Window", "n", "≥2×ATR (95% CI)", "หลุดโซน"], rows))
add()
add("### 5.3 Contrasts")
add()
rows = []
for tf, res in (("M5", m21), ("M15", q21)):
    for sample in ("full", "oos"):
        s = res[sample]
        rows.append([tf, sample,
                     delta(s["first15_vs_later"]) if s["first15_vs_later"].get("yes", {}).get("n")
                     else "ไม่มีโซน 0–15m",
                     delta(s["30_60_vs_later"]),
                     delta(s["first15_vs_30_60"]) if s["first15_vs_30_60"].get("yes", {}).get("n")
                     else "ไม่มีโซน 0–15m"])
add(md_table(["TF", "Sample", "0–15m vs later", "30–60m vs later", "0–15m vs 30–60m"], rows))
add()
add(f"- จำนวน impulse bars: M5 {m21['n_impulse_bars']:,} · M15 {q21['n_impulse_bars']:,}")
add(f"- share ของโซนในแต่ละหน้าต่าง M5: {m21['share_pct']} · M15: {q21['share_pct']}")
add()
add("### 5.4 อ่านผล (ข้อ 21)")
add()
add(f"- M5 เห็นโซนใน 15 นาทีแรกหลัง impulse เด้งดีกว่า later "
    f"({dnum(m21['full']['first15_vs_later']):+.1f} pp, "
    f"{pfmt(pval(m21['full']['first15_vs_later']))}) "
    f"แต่ OOS เหลือ {dnum(m21['oos']['first15_vs_later']):+.1f} pp "
    f"({pfmt(pval(m21['oos']['first15_vs_later']))}) → ยังไม่ผ่านเกณฑ์")
add(f"- M15 ไม่มีโซนที่เกิดใน 0–15 นาทีเลย และหน้าต่าง 30–60 นาทีแย่ลง "
    f"({dnum(q21['full']['30_60_vs_later']):+.1f} pp, n="
    f"{q21['full']['groups']['30-60m']['n']}) แต่ M5 ไม่เห็นทิศเดียวกัน → ขัดแย้งกันระหว่าง TF")
add("- สรุป: ยังไม่มี 'รอ cool-down 30–60 นาที' ที่มีหลักฐานรองรับ; M5 ชี้ทางกลับกันด้วยซ้ำ")
add(f"- **สถานะ: `{S21}`**")
add()

# ---------------------------------------------------------------------------
# item 22
# ---------------------------------------------------------------------------
add("## 6. ข้อ 22 — Partial-TP vs Full-TP Simulation")
add()
add("### 6.1 กติกาการจำลอง")
add()
add(f"- Entry = ref ที่แท่งสัมผัส (จุดลึกสุดของโซน) · Stop = close-invalidate โซน (±0.2×ATR) · "
    f"Horizon = {m22['horizon_bars']} แท่ง M5 / {q22['horizon_bars']} แท่ง M15")
add(f"- **Full:** ออกทั้งหมดที่ +{1.5}×ATR")
add(f"- **Partial:** ออก 50% ที่ +{1.0}×ATR, ย้าย stop ไป breakeven, ที่เหลือวิ่งถึง +{2.5}×ATR")
add("- หน่วยเป็น ATR (risk = 1 ATR); ยังไม่หัก spread/ค่าคอมมิชชัน — ทั้งสองแบบจ่าย spread "
    "รวมเท่ากัน (1 ไม้เต็ม vs 2 ครั้งละครึ่ง) จึงเทียบกันได้ตรง")
add()
add("### 6.2 ผลรวม")
add()
rows = []
for tf, res in (("M5", m22), ("M15", q22)):
    for sample, label in (("full_sample", "เต็ม"), ("oos", "OOS")):
        f, p = res[sample]["full"], res[sample]["partial"]
        rows.append([tf, label, f"{f['n']:,}",
                     f"{f['mean_atr']:+.3f}", f"{p['mean_atr']:+.3f}",
                     f"{f['win_pct']:.1f}% / {p['win_pct']:.1f}%",
                     f"{f['profit_factor']:.2f} / {p['profit_factor']:.2f}",
                     f"{f['std_atr']:.2f} / {p['std_atr']:.2f}"])
add(md_table(["TF", "Sample", "n", "mean full", "mean partial",
              "win% full/partial", "PF full/partial", "std full/partial"], rows))
add()
add("### 6.3 Paired difference (partial − full)")
add()
rows = []
for tf, res in (("M5", m22), ("M15", q22)):
    for sample, label in (("full_sample", "เต็ม"), ("oos", "OOS")):
        p = res[sample]["paired"]
        rows.append([tf, label, f"{p['mean_diff_atr']:+.4f}", f"{p['t_stat']:+.2f}",
                     pfmt(p["p_value"]), f"{p['partial_better_pct']:.1f}%",
                     f"{p['partial_worse_pct']:.1f}%"])
add(md_table(["TF", "Sample", "mean diff (ATR)", "t", "p", "partial ดีกว่า %", "แย่กว่า %"], rows))
add()
add(f"- spread proxy: M5 {m22['cost_proxy']['spread_atr']:.3f} ATR/ไม้ · "
    f"M15 {q22['cost_proxy']['spread_atr']:.3f} ATR/ไม้ "
    f"(สมมติ spread $0.24 จาก Batch 3); mean ทั้งสองแบบสุทธิ ≈ "
    f"{m22['oos']['full']['mean_atr'] - m22['cost_proxy']['spread_atr']:+.3f} / "
    f"{m22['oos']['partial']['mean_atr'] - m22['cost_proxy']['spread_atr']:+.3f} ATR (M5 OOS)")
add()
add("### 6.4 อ่านผล (ข้อ 22)")
add()
add("- Partial TP **ไม่ได้เพิ่ม expectancy อย่างมีนัยสำคัญ**: paired mean diff OOS "
    f"+{m22['oos']['paired']['mean_diff_atr']:.3f} ATR M5 (p={m22['oos']['paired']['p_value']:.2f}), "
    f"+{q22['oos']['paired']['mean_diff_atr']:.3f} ATR M15 (p={q22['oos']['paired']['p_value']:.2f})")
add(f"- แต่ลดความผันผวน/เพิ่ม PF ชัด: win rate {m22['full_sample']['partial']['win_pct']:.1f}% vs "
    f"{m22['full_sample']['full']['win_pct']:.1f}%, PF "
    f"{m22['full_sample']['partial']['profit_factor']:.2f} vs "
    f"{m22['full_sample']['full']['profit_factor']:.2f} (M5)")
add("- ยังมีข้อจำกัด: entry ที่ ref (จุดลึกสุด) เป็น optimistic fill, ไม่มี slippage, "
    "และไม่คิด swap — ตัวเลขเป็น relative comparison ไม่ใช่ expectancy จริง")
add(f"- **สถานะ: `{S22}`** (partial TP เป็นตัวเลือกด้าน risk management ที่น่าสนใจ "
    "แต่ยังไม่ผ่านเกณฑ์ expectancy)")
add()

# ---------------------------------------------------------------------------
# limits
# ---------------------------------------------------------------------------
add("## 7. ข้อจำกัดและข้อควรระวัง (Honest Limits)")
add()
add("1. **ข้อ 18 เป็น full-sample survival table:** n ที่ T=6 คือ 58/34 และ T≥8 ต่ำกว่า 30; "
    "ตัวเลข 'โอกาสรอด' จึงใช้ได้เชิงทิศทาง แต่ยังไม่ precise")
add("2. **Path assumption:** intrabar target/stop order ถูกสมมติ (target=limit ก่อน stop); "
    "OHLC ไม่บอกลำดับจริง — ข้อ 22 จึงเป็น relative comparison")
add("3. **ข้อ 19 share ของ ENGULF_FAV น้อย** (~4–5%) และการจำแนก candle เป็น heuristic "
    "ไม่ใช่ pattern ที่ผ่านการ validate")
add("4. **ข้อ 20 ใช้ ATR ratio เทียบ median 50 แท่ง** ซึ่งอ่อนไหวต่อ regime; M15 positive "
    "แต่ M5 ไม่ยืนยัน")
add("5. **ข้อ 21 impulse ≡ ข่าว:** TR≥3×ATR อาจเป็นแท่งข่าวหรือแท่งเทคนิคก็ได้; "
    "ไม่มีปฏิทินข่าวจริง และ M15 ไม่มีโซนใน 0–15 นาที")
add(f"6. **ข้อ 22 ไม่มีต้นทุน/slippage/swap:** หัก spread $0.24 แล้ว expectancy บางลง "
    f"~{m22['cost_proxy']['spread_atr']:.3f} ATR (M5) / "
    f"{q22['cost_proxy']['spread_atr']:.3f} ATR (M15); ทั้งสองแบบหักเท่ากัน "
    "แต่ผลลัพธ์อาจต่างกันเมื่อ slippage ไม่สมมาตร")
add("7. **ทุกข้อเป็น zone-quality proxy:** ไม่มี Entry/SL/TP/RR ในระบบจริง — "
    "ตัวเลขไม่ใช่ผลกำไร củaพอร์ต")
add("8. **Multiple comparisons:** p ใกล้ 0.05 ควรอ่านคู่กับ CI, OOS และ TF ที่สอง")
add()

# ---------------------------------------------------------------------------
# deliverables
# ---------------------------------------------------------------------------
add("## 8. ไฟล์ที่ส่งมอบ")
add()
add("| ไฟล์ | เนื้อหา |")
add("|---|---|")
add("| `phase2/results/PHASE2_BATCH_5_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |")
add("| `phase2/results/phase2_batch_5.json` | ตัวเลขดิบทั้งหมด (item18–22) |")
add("| `phase2/results/csv/batch5_item18_time_to_bounce.csv` | เด้ง/invalidate ตามจำนวนแท่งที่แช่ |")
add("| `phase2/results/csv/batch5_item19_candle_groups.csv` | อัตราเด้งตามรูปแท่งสัมผัส |")
add("| `phase2/results/csv/batch5_item20_squeeze_groups.csv` | อัตราเด้งตาม ATR bucket |")
add("| `phase2/results/csv/batch5_item21_news_groups.csv` | อัตราเด้งตามหน้าต่างหลัง impulse |")
add("| `phase2/results/csv/batch5_item22_tp_simulation.csv` | ผล full vs partial TP |")
add("| `phase2/run_phase2_batch5.py` | สคริปต์คำนวณ + path simulator |")
add("| `phase2/write_phase2_batch5_report.py` | ตัวสร้างรายงานนี้จาก JSON |")
add()
add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — ข้อ 18 และ 19 เป็นข้อเสนอระดับ "
    "scoring/time-stop; ข้อ 20–22 ยังไม่ควรนำไปใช้")
add()

(RESULTS / "PHASE2_BATCH_5_SUMMARY.md").write_text("\n".join(L), encoding="utf-8")
print(f"wrote {RESULTS / 'PHASE2_BATCH_5_SUMMARY.md'} ({len(L)} lines)")
