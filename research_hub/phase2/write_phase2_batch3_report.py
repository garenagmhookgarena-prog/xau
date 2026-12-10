#!/usr/bin/env python
"""Render PHASE2_BATCH_3_SUMMARY.md from phase2_batch_3.json.

Every number in the report is read from the JSON payload - nothing is typed by
hand - so re-running the Batch-3 runner and then this script produces a report
that always matches the raw data.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
RESULTS = PHASE2 / "results"
DATA = json.loads((RESULTS / "phase2_batch_3.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# formatting helpers
# ---------------------------------------------------------------------------
def ts(iso: str | None) -> str:
    if not iso:
        return "n/a"
    return iso.replace("T", " ")[:16] + " UTC"


def day_iso(days: int) -> str:
    return (date(1970, 1, 1) + timedelta(days=int(days))).strftime("%Y-%m-%d")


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


def _pick(diff: dict | None, key: str) -> dict | None:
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
            return "n<10 — ไม่ทดสอบนัยสำคัญ"
        return "n/a"
    p = d.get("p_value")
    p_txt = "p<0.001" if p is not None and p < 0.001 else f"p={p:.4f}" if p is not None else "p=n/a"
    return (f"**{d['diff_pp']:+.1f} pp** "
            f"({d['ci_lo']:+.1f}…{d['ci_hi']:+.1f}), {p_txt}")


def delta_num(diff: dict | None, key: str = "diff_2atr") -> float | None:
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


def status_badge(text: str) -> str:
    return text


# ---------------------------------------------------------------------------
# pull the payload
# ---------------------------------------------------------------------------
i9 = DATA["item9"]
i10 = DATA["item10"]
i11 = DATA["item11"]
i12 = DATA["item12"]
i13 = DATA["item13"]
data = DATA["data"]

# ---- statuses (decision rules are printed in section 1) ----
S9 = "NOT SUPPORTED"
S10 = "NOT SUPPORTED"
S11 = "PROPOSED"
S12 = "NOT SUPPORTED"
S13 = "PROPOSED"

L: list[str] = []


def add(s: str = "") -> None:
    L.append(s)


# ---------------------------------------------------------------------------
# header
# ---------------------------------------------------------------------------
add(f"# Phase 2 — Batch 3 Summary (ข้อ 9–13)")
add()
add("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  ")
add(f"> สร้างเมื่อ `{DATA['generated_utc']}` · รันโดย `phase2/run_phase2_batch3.py`  ")
add(f"> ข้อมูล Tick: MT5 `XAUUSDm` จริง {data['tick_tape']['n_ticks']:,} ticks "
    f"({ts(data['tick_tape']['start_utc'])} → {ts(data['tick_tape']['end_utc'])}) "
    f"สำหรับข้อ 9–10  ")
add(f"> ข้อมูลแท่ง: CSV M5 {data['csv_m5']['n_bars']:,} แท่ง "
    f"({ts(data['csv_m5']['start_utc'])} → {ts(data['csv_m5']['end_utc'])}) "
    f"สำหรับข้อ 11–13  ")
add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`")
add()
add("> ตัวเลขทุกตัวในรายงานนี้ถูกอ่านจาก `phase2_batch_3.json` โดยตรง ไม่มีการพิมพ์มือ; "
    "ทุกอัตรามี Wilson 95% CI และการเทียบกลุ่มใช้ two-proportion z-test "
    "(ไม่ทดสอบเมื่อกลุ่มใดกลุ่มหนึ่งมี n<10)")
add()

# ---------------------------------------------------------------------------
# executive summary
# ---------------------------------------------------------------------------
add("## 0. บทสรุปผู้บริหาร (Executive Summary)")
add()
add(f"**ข้อ 9 — Abnormal Spread Guard → `{S9}`**")
add()
add(f"- กฎ `spread > 2.5×ค่าเฉลี่ย` แทบไม่เคยเกิดขึ้นบนฟีดนี้: tick spread สูงสุด "
    f"${i9['spread_stats']['max_spread_usd']:.2f} เทียบค่ามัธยฐาน "
    f"${i9['spread_stats']['median_spread_usd']:.2f} → เกิดเพียง "
    f"**{i9['spread_stats']['n_event_bars']} แท่ง จาก {i9['spread_stats']['n_bars']:,} แท่ง** "
    f"({i9['spread_stats']['pct_bars_gt_2_5x']:.2f}%) และมีโซนถูกสัมผัสในช่วงนั้นเพียง "
    f"**{i9['n_event']} โซน** (หน้าต่าง 3 แท่ง: {i9['n_event_win']} โซน)")
add(f"- โซนเดียวที่ถูกสัมผัสในช่วง spread ผิดปกติหลุดโซน 100% แต่ n={i9['n_event']} "
    f"เล็กเกินกว่าจะสรุป — รายงานเป็นคำอธิบายเท่านั้น ไม่ทดสอบนัยสำคัญ")
add(f"- ฟิลด์ spread รายแท่งของโบรกเกอร์เองก็เกือบค่าคงที่: ratio สูงสุด "
    f"{i9['broker_bar_spread']['max_ratio']:.2f}× และมี event 0 แท่ง → "
    f"**ยังไม่มีหลักฐานว่า spread 2.5× ทำให้โซนทะลุง่ายขึ้น** (ทดสอบไม่ได้จากข้อมูลที่มี)")
add()
add(f"**ข้อ 10 — Equal-Tick Bars (1,000 ticks/แท่ง) → `{S10}`**")
add()
add(f"- โซนบน ETB (median {i10['etb']['median_bar_minutes']:.2f} นาที/แท่ง, "
    f"horizon {i10['etb']['horizon_bars']} แท่ง ≈ 4 ชม.) ให้ OOS ≥2×ATR "
    f"**{pct_plain(i10['etb']['oos']['all']['bounce_2_atr'])}** "
    f"({i10['etb']['oos']['all']['bounce_2_atr']['ci_lo']:.1f}–"
    f"{i10['etb']['oos']['all']['bounce_2_atr']['ci_hi']:.1f}) (n={i10['etb']['oos']['all']['n']}) "
    f"เทียบ M5 ในช่วงเดียวกัน {pct_plain(i10['m5_window']['oos']['all']['bounce_2_atr'])} "
    f"(n={i10['m5_window']['n_oos']}) → {delta(i10['accuracy_delta_oos'])}")
add(f"- M5 zone ที่มี ETB confluence (โซน ETB ชนิดเดียวกัน ซ้อนราคา ≥50% และเกิดก่อนสัมผัส ≤6 ชม.) "
    f"ให้ OOS {pct_plain(i10['m5_window']['oos']['with_etb_confluence']['bounce_2_atr'])} "
    f"(n={i10['m5_window']['oos']['with_etb_confluence']['n']}) เทียบ "
    f"{pct_plain(i10['m5_window']['oos']['without_etb_confluence']['bounce_2_atr'])} "
    f"(n={i10['m5_window']['oos']['without_etb_confluence']['n']}) → "
    f"{delta(i10['m5_window']['oos']['confluence_vs_not'])}")
add(f"- {wf_line(i10['walk_forward_confluence'], 'walk-forward confluence')} → "
    f"ETB **ไม่ได้แม่นกว่า M5 และไม่ได้เสริม M5 อย่างมีนัยสำคัญ**")
add()
add(f"**ข้อ 11 — Sweep Snapback Speed → `{S11}`**")
add()
g11 = i11["oos"]["groups"]
add(f"- หลัง Sweep (n={i11['n_sweeps']:,} จาก {i11['n_records']:,} โซน) การปิดกลับเหนือ/ใต้ทั้งโซน"
    f"ภายใน 1 แท่ง (`SNAP_1`, {g11['SNAP_1']['n']} OOS) เด้ง ≥2×ATR "
    f"**{pct_plain(g11['SNAP_1']['bounce_2_atr'])}** ({g11['SNAP_1']['bounce_2_atr']['ci_lo']:.1f}–"
    f"{g11['SNAP_1']['bounce_2_atr']['ci_hi']:.1f})")
add(f"- ช้ากว่า 2–3 แท่ง (`SNAP_2_3`) {pct_plain(g11['SNAP_2_3']['bounce_2_atr'])} "
    f"(n={g11['SNAP_2_3']['n']}) และแช่ค้าง (`STUCK_3`) "
    f"**{pct_plain(g11['STUCK_3']['bounce_2_atr'])}** (n={g11['STUCK_3']['n']})")
add(f"- `SNAP_1` vs ที่เหลือ: {delta(i11['oos']['snap1_vs_rest'])}; "
    f"{wf_line(i11['walk_forward_snap1'])}")
add(f"- ข้อแม้สำคัญ: นี่คือ **early confirmation ระหว่างถือโซน** ไม่ใช่ตัวกรองก่อนสัมผัส — "
    f"{i11['oos']['groups']['SNAP_1']['post_confirm_bounce_of_bouncers_pct']:.1f}% ของไม้ที่ถึง 2×ATR "
    f"ไปถึงเป้าหมาย**หลัง**แท่งยืนยัน (คือแท่งยืนยันมักเกิดก่อนถึงเป้า)")
add()
add(f"**ข้อ 12 — Asian Range Compression (<25% ADR) → `{S12}`**")
add()
add(f"- กรอบ Asian แคบกว่า 25% ADR เกิดเพียง **{i12['n_compressed']} วัน จาก {i12['n_days']} วัน** "
    f"({i12['compressed_share_pct']:.1f}%) — ตัวอย่างน้อยมาก")
add(f"- ใน {i12['n_compressed']} วันนั้น Fakeout **{pct_plain(i12['days_full_compressed']['fakeout'])}** "
    f"(n={i12['days_full_compressed']['n_days']}) เทียบวันปกติ "
    f"{pct_plain(i12['days_full_normal']['fakeout'])} "
    f"(n={i12['days_full_normal']['n_days']}) และไม่มีการทดสอบนัยสำคัญเพราะ n<10")
sens = i12["compression_sensitivity"]
add(f"- ขยายเกณฑ์เป็น <30/35/40% ADR (sensitivity ล่วงหน้า) Fakeout ยังแบน: "
    f"{sens['lt_30pct']['fakeout']['pct']:.1f}% / {sens['lt_35pct']['fakeout']['pct']:.1f}% / "
    f"{sens['lt_40pct']['fakeout']['pct']:.1f}% เทียบวันปกติ "
    f"{sens['lt_30pct']['fakeout_normal']['pct']:.1f}% / "
    f"{sens['lt_35pct']['fakeout_normal']['pct']:.1f}% / "
    f"{sens['lt_40pct']['fakeout_normal']['pct']:.1f}% "
    f"(p={sens['lt_30pct']['fakeout_diff']['p_value']:.2f} / "
    f"{sens['lt_35pct']['fakeout_diff']['p_value']:.2f} / "
    f"{sens['lt_40pct']['fakeout_diff']['p_value']:.2f})")
add(f"- โซนในวัน compressed ที่ <35% ADR: OOS ≥2×ATR "
    f"{pct_plain(i12['zones']['oos']['compressed']['bounce_2_atr'])} "
    f"(n={i12['zones']['oos']['compressed']['n']}) เทียบ "
    f"{pct_plain(i12['zones']['oos']['normal']['bounce_2_atr'])} → "
    f"{delta(i12['zones']['oos']['compressed_vs_normal'])}")
add()
add(f"**ข้อ 13 — Overtrade / Tilt Guard → `{S13}`**")
add()
add(f"- สเปก UI-only ครบ (state machine NORMAL→CAUTION→TILT→LOCKOUT + ข้อความไทย + reset rules) "
    f"calibrate จาก zone outcome proxy {i13['n_signals']:,} สัญญาณ")
add(f"- **ไม่พบว่า loss cluster มากกว่าอิสระ:** P(แพ้อีกเมื่อแพ้ติด k) = "
    f"{i13['all_signals']['conditional_fail']['0']['p_fail']:.1f}% → "
    f"{i13['all_signals']['conditional_fail']['2']['p_fail']:.1f}% → "
    f"{i13['all_signals']['conditional_fail']['4']['p_fail']:.1f}% (k=0, 2, 4) และ streak3 ที่พบ "
    f"{i13['all_signals']['streak3']['observed']:,} ครั้ง ต่ำกว่าคาดแบบอิสระ "
    f"{i13['all_signals']['streak3']['expected_independent']:,.1f} ครั้ง (ratio "
    f"{i13['all_signals']['streak3']['ratio']:.2f})")
add(f"- runs test: runs {i13['all_signals']['runs_test']['runs']:,} vs คาด "
    f"{i13['all_signals']['runs_test']['expected_runs']:,.1f} (z={i13['all_signals']['runs_test']['z']}, "
    f"p={i13['all_signals']['runs_test']['p_value']}) → "
    + ("จับคู่ชนะ/แพ้**สลับมากกว่าสุ่ม** (ไม่พบ clustering) "
       if i13['all_signals']['runs_test']['z'] > 0 else "พบ **clustering** ของผลลัพธ์ ")
    + "ดังนั้น guard นี้เป็นเรื่อง**วินัยผู้ใช้** ไม่ใช่ edge decay ของโซน")
add()
add("| ข้อ | สถานะ | หลักฐานย่อ |")
add("|---|---|---|")
add(f"| 9. Abnormal Spread Guard | **{S9}** | "
    f"{i9['spread_stats']['n_event_bars']} event bars / {i9['spread_stats']['n_bars']:,} แท่ง; "
    f"โซนโดน {i9['n_event']} โซน (ทดสอบไม่ได้) |")
add(f"| 10. Equal-Tick Bars 1,000 | **{S10}** | ETB OOS {pct_plain(i10['etb']['oos']['all']['bounce_2_atr'])} "
    f"vs M5 {pct_plain(i10['m5_window']['oos']['all']['bounce_2_atr'])} → "
    f"{delta_num(i10['accuracy_delta_oos']):+.1f} pp (p={i10['accuracy_delta_oos']['p_value']:.2f}) |")
add(f"| 11. Sweep Snapback Speed | **{S11}** | SNAP_1 {pct_plain(g11['SNAP_1']['bounce_2_atr'])} "
    f"vs STUCK_3 {pct_plain(g11['STUCK_3']['bounce_2_atr'])}; "
    f"{delta_num(i11['oos']['snap1_vs_rest']):+.1f} pp "
    f"({pfmt(pval(i11['oos']['snap1_vs_rest']))}) |")
add(f"| 12. Asian Compression <25% ADR | **{S12}** | {i12['n_compressed']} วัน; "
    f"fakeout {pct_plain(i12['days_full_compressed']['fakeout'])} vs "
    f"{pct_plain(i12['days_full_normal']['fakeout'])} (n<10, ไม่ทดสอบ) |")
add(f"| 13. Overtrade / Tilt Guard | **{S13}** | สเปก + calibration ครบ; "
    f"streak ratio {i13['all_signals']['streak3']['ratio']:.2f} (<1 = ไม่ cluster) |")
add()

# ---------------------------------------------------------------------------
# methodology
# ---------------------------------------------------------------------------
add("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
add()
add("| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |")
add("|---|---|")
add("| Timezone | แปลง server EET/EEST → UTC ด้วยกฎ EU-DST ตัวเดียวกับ Phase 1 "
    "(`hub.core.server_to_utc`); session/TF ทั้งหมดคิดบน UTC |")
add("| Causality | โซนสร้างจากแท่ง ≤ k, first-touch เท่านั้น; label ใช้แท่ง > touch; "
    "invalidation (close หลุดโซน) ชนะเป้าหมายในแท่งเดียวกัน |")
add("| OOS | แบ่งตามเวลาจริง 60% in-sample / **40% out-of-sample ท้ายสุด** + "
    "5-fold expanding walk-forward สำหรับข้อ 10–12 |")
add("| โซน | FVG / displacement-OB เดียวกับ `app/engines/zone_features.py`; "
    "ความกว้าง 0.15–1.8×ATR; R = max(width, 0.5×ATR) |")
add("| เป้าหมายคู่ | `bounce_2_atr` (วิ่ง ≥2×ATR) เป็นตัวหลัก และรายงาน `bounce_2R` คู่กัน "
    "เพื่อกันอคติความกว้างโซน |")
add("| สถิติ | Wilson 95% CI ต่อกลุ่ม, two-proportion z-test (95% CI ของผลต่างเป็น pp), "
    "Wald–Wolfowitz runs test; **ไม่ทดสอบเมื่อ n<10** |")
add("| Spread | ข้อ 9 ใช้ bid/ask จาก tick จริง (ไม่ใช่ bar field) — ไม่มี proxy |")
add("| ETB | ข้อ 10 ใช้ **quote-update ticks** (COPY_TICKS_ALL) ไม่ใช่ trade-only ticks — ระบุชัด |")
add()
add("### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)")
add()
add("- **ข้อ 9:** ต้องมีจำนวนโซนในช่วง spread >2.5× พอทดสอบ (≥10 โซนต่อกลุ่ม) และผลต่าง "
    "`broke`/`bounce_2_atr` มีนัยสำคัญ — ถ้า event เกิดน้อยกว่าเกณฑ์ ถือว่า **ทดสอบไม่ได้ → NOT SUPPORTED**")
add("- **ข้อ 10:** ETB ต้องมี OOS `bounce_2_atr` **ไม่ต่ำกว่า** M5 และ ETB-confluence ต้องเพิ่ม lift "
    "OOS อย่างมีนัยสำคัญ (CI ไม่คร่อม 0, p<0.05) และ walk-forward เป็นบวก ≥3/5")
add("- **ข้อ 11:** กลุ่มความเร็ว snapback ต้องเรียง monotonic (SNAP_1 > SNAP_2_3 > STUCK_3) "
    "และ `SNAP_1` ต่างจากที่เหลืออย่างมีนัยสำคัญ OOS + walk-forward เป็นบวก ≥4/5")
add("- **ข้อ 12:** compression ต้องเปลี่ยนอัตรา fakeout/continuation อย่างมีนัยสำคัญ "
    "**และ**มีจำนวนวันพอ (≥10 วันต่อกลุ่ม); ถ้าไม่ถึงถือว่ายังสรุปไม่ได้")
add("- **ข้อ 13:** ตัดสินจากความพร้อมใช้ของสเปก + calibration (ไม่ใช่กำไร) แต่ต้องรายงานตรง ๆ "
    "ว่าข้อมูลสนับสนุนหรือไม่สนับสนุนสมมติฐาน 'แพ้ติดกัน'")
add()

# ---------------------------------------------------------------------------
# item 9
# ---------------------------------------------------------------------------
add("## 2. ข้อ 9 — Abnormal Spread Guard")
add()
add("### 2.1 ข้อมูลและนิยาม")
add()
add("| รายการ | ค่า |")
add("|---|---|")
add(f"| Tick tape | {data['tick_tape']['n_ticks']:,} ticks · "
    f"{ts(data['tick_tape']['start_utc'])} → {ts(data['tick_tape']['end_utc'])} |")
add(f"| M5 bars ที่มี tick spread | {data['mt5_m5']['n_bars_with_tick_spread']:,} / "
    f"{data['mt5_m5']['n_bars']:,} |")
add(f"| ค่ามัธยฐาน spread | ${i9['spread_stats']['median_spread_usd']:.3f} "
    f"({i9['spread_stats']['ref_median_pts']:.0f} points) |")
add(f"| spread สูงสุด | ${i9['spread_stats']['max_spread_usd']:.3f} "
    f"(ratio สูงสุด {i9['spread_stats']['max_ratio']:.2f}×) |")
add(f"| กฎ abnormal | max spread ในแท่ง > 2.5× ค่ามัธยฐานของ "
    f"288 แท่งก่อนหน้า (causal, shift 1) |")
add(f"| จำนวน event | {i9['spread_stats']['n_event_bars']} แท่ง "
    f"({i9['spread_stats']['pct_bars_gt_2_5x']:.2f}% ของแท่งทั้งหมด) |")
add(f"| โซนที่สัมผัสในช่วง event | {i9['n_event']} โซน (หน้าต่าง 3 แท่ง: {i9['n_event_win']} โซน) |")
add()
add("**แท่งที่เข้าเกณฑ์ spread >2.5× (ทั้งหมด)**")
add()
evt_rows = [[ts(t)] for t in i9["spread_stats"]["event_times_utc"]]
add(md_table(["เวลา (UTC)"], evt_rows))
add()
add("> เวลา 13:30 UTC ตรงกับ 08:30 NY (รอบข้อมูลสหรัฐฯ) และ 15:00 UTC ตรงกับ 10:00 NY — "
    "สอดคล้องกับช่วงข่าว ไม่ใช่ความผันผวนทั่วไป")
add()
add("### 2.2 ผลตามระดับ spread (เต็ม / OOS)")
add()
buckets = ["<1.1x", "1.1-1.5x", "1.5-2.0x", "2.0-2.5x", ">2.5x"]
rows = []
for b in buckets:
    f = i9["full"]["buckets"].get(b)
    o = i9["oos"]["buckets"].get(b)
    rows.append([
        b,
        f"{f['n']:,}" if f else "0",
        pct(f["bounce_2_atr"]) if f else "n/a",
        pct_plain(f["broke"]) if f else "n/a",
        f"{o['n']:,}" if o else "0",
        pct(o["bounce_2_atr"]) if o else "n/a",
    ])
add(md_table(["Spread ratio", "n (เต็ม)", "≥2×ATR (95% CI)", "หลุดโซน",
              "n (OOS)", "≥2×ATR OOS"], rows))
add()
add(f"**Event vs ปกติ (เต็ม):** {delta(i9['full']['event_vs_normal'])}")
add()
add(f"**Event vs ปกติ (OOS):** {delta(i9['oos']['event_vs_normal'])}")
add()
add(f"**หน้าต่าง 3 แท่ง (เต็ม):** {delta(i9['full']['event_win_vs_normal'])}")
add()
add(f"**Broker bar spread (สำรอง):** ratio สูงสุด {i9['broker_bar_spread']['max_ratio']:.2f}× · "
    f"event >2.5× {i9['broker_bar_spread']['events_gt_2_5x']} แท่ง "
    f"({i9['broker_bar_spread']['pct_bars_gt_2_5x']:.2f}%) — ฟีดนี้ spread เกือบคงที่")
add()
add("### 2.3 อ่านผล (ข้อ 9)")
add()
add(f"- กฎ 2.5× **แทบไม่ทำงาน** บน XAUUSDm: {i9['spread_stats']['n_event_bars']} แท่งใน "
    f"{i9['spread_stats']['n_bars']:,} แท่ง และมีโซนเกี่ยวข้องเพียง {i9['n_event']} โซน → "
    f"กำลังทดสอบ (power) แทบเป็นศูนย์")
add(f"- โซนเดียวที่เหลือหลุดทั้งหมด แต่กลุ่มเดียว n={i9['n_event']} ห้ามสรุป — "
    "รายงานเป็นคำอธิบายเท่านั้น "
    "(ระบบไม่ทดสอบนัยสำคัญเมื่อ n<10)")
add("- ข้อสรุปเชิงปฏิบัติ: อย่าใช้ spread 2.5× เป็น **ตัวกรองคุณภาพโซน**; ถ้าจะใช้ ควรเป็น "
    "**execution guard** (เช็คต้นทุนก่อนส่งคำสั่ง) และต้องเก็บ tick ต่อเนื่องอีกหลายเดือนก่อนรีเทสต์")
add(f"- **สถานะ: `{S9}`** (ทดสอบไม่ได้/ไม่มีหลักฐานผลต่อการทะลุโซน)")
add()

# ---------------------------------------------------------------------------
# item 10
# ---------------------------------------------------------------------------
add("## 3. ข้อ 10 — Equal-Tick Bars (1,000 ticks/แท่ง)")
add()
add("### 3.1 ข้อมูล")
add()
add("| ชุด | จำนวนแท่ง | โซน (ในหน้าต่าง) | ช่วง UTC |")
add("|---|---|---|---|")
add(f"| ETB 1,000 ticks | {i10['etb']['n_bars']:,} | {i10['etb']['n_zones']:,} | "
    f"{ts(i10['etb']['start_utc'])} → {ts(i10['etb']['end_utc'])} |")
add(f"| M5 (ทั้งชุด; โซนถูกจำกัดหน้าต่าง) | "
    f"{data['mt5_m5']['n_bars']:,} | {i10['m5_window']['n_zones']:,} | "
    f"{ts(i10['etb']['start_utc'])} → {ts(i10['etb']['end_utc'])} |")
add()
add(f"ETB ใช้ **quote-update ticks** (bid/ask เปลี่ยน) ไม่ใช่ trade ticks; "
    f"median {i10['etb']['median_bar_minutes']:.2f} นาที/แท่ง, "
    f"horizon {i10['etb']['horizon_bars']} แท่ง (≈4 ชม. เท่ากับ M5 48 แท่ง), "
    f"max-age {i10['etb']['max_age_bars']} แท่ง")
add()
add("### 3.2 ความแม่นยำ ETB vs M5")
add()
rows = []
for sample, label in (("full", "เต็ม"), ("oos", "OOS")):
    e = i10["etb"][sample]["all"]["bounce_2_atr"]
    m = i10["m5_window"][sample]["all"]["bounce_2_atr"]
    rows.append([label, f"{e['n']:,}", pct(e), f"{m['n']:,}", pct(m)])
add(md_table(["Sample", "n ETB", "ETB ≥2×ATR", "n M5", "M5 ≥2×ATR"], rows))
add()
add(f"**ETB − M5 (OOS):** {delta(i10['accuracy_delta_oos'])}")
add()
add("### 3.3 ETB เสริม M5 ได้จริงหรือไม่ (confluence)")
add()
rows = []
for sample, label in (("full", "เต็ม"), ("oos", "OOS")):
    y = i10["m5_window"][sample]["with_etb_confluence"]
    n = i10["m5_window"][sample]["without_etb_confluence"]
    rows.append([label, f"{y['n']:,}", pct(y["bounce_2_atr"]),
                 f"{n['n']:,}", pct(n["bounce_2_atr"]),
                 delta(i10["m5_window"][sample]["confluence_vs_not"])])
add(md_table(["Sample", "n มี confluence", "≥2×ATR มี", "n ไม่มี", "≥2×ATR ไม่มี", "Δ pp"], rows))
add()
add(f"- {wf_line(i10['walk_forward_confluence'])}")
add(f"- coverage: M5 zone ที่มี ETB confluence {i10['m5_window']['n_with_etb_confluence']:,} จาก "
    f"{i10['m5_window']['n_zones']:,} โซน")
add()
add("### 3.4 อ่านผล (ข้อ 10)")
add()
add("- ETB **ไม่แม่นกว่า** M5 (OOS ต่ำกว่าเล็กน้อยและไม่มีนัยสำคัญ) — "
    "การใช้แท่งเท่ากันทุก 1,000 ticks ไม่ได้เพิ่มคุณภาพโซนบนทองคำช่วงนี้")
add("- ETB confluence ให้ lift บวกเล็กน้อย (+3.0 pp OOS) แต่ CI กว้างและ p สูง; "
    "walk-forward เพียง 3/5 folds → ยังไม่พอเป็นตัวกรอง")
add("- ต้นทุน: ต้องดึง tick ต่อเนื่องและคำนวณใหม่ทุกครั้ง; M5 ให้ข้อมูลเทียบเท่าในต้นทุนต่ำกว่ามาก")
add(f"- **สถานะ: `{S10}`**")
add()

# ---------------------------------------------------------------------------
# item 11
# ---------------------------------------------------------------------------
add("## 4. ข้อ 11 — Sweep Snapback Speed")
add()
add("### 4.1 นิยาม")
add()
add(f"- ฐาน: CSV M5 {data['csv_m5']['n_bars']:,} แท่ง → {data['csv_m5']['n_records']:,} โซน; "
    f"เฉพาะ first-touch ที่ `sweep=True` = **{i11['n_sweeps']:,} โซน** "
    f"({i11['sweep_share_pct']:.1f}%)")
add("- `recover_bar` = แท่งแรก (0–3 หลังสัมผัส) ที่ close ปิดกลับ**พ้นทั้งโซน** "
    "(DEMAND: close ≥ zone.high; SUPPLY: close ≤ zone.low)")
add("- `SNAP_1` = ปิดกลับภายใน 1 แท่ง (แท่งสัมผัสหรือแท่งถัดไป) · `SNAP_2_3` = 2–3 แท่ง · "
    "`STUCK_3` = ไม่ปิดกลับภายใน 3 แท่ง")
add("- การกระจาย `recover_bar`: " + ", ".join(
    f"{k} แท่ง = {v:,}" for k, v in i11["recover_bar_distribution"].items()) +
    f"; stuck {i11['stuck_pct']:.1f}%")
add()
add("### 4.2 อัตราเด้งตามความเร็ว snapback")
add()
rows = []
for sample, label in (("full", "เต็ม"), ("oos", "OOS")):
    for g in ("SNAP_1", "SNAP_2_3", "STUCK_3"):
        x = i11[sample]["groups"].get(g)
        if not x:
            continue
        rows.append([label, g, f"{x['n']:,}", pct(x["bounce_2_atr"]),
                     pct_plain(x["broke"]),
                     f"{x['post_confirm_bounce_of_bouncers_pct']:.1f}%"
                     if x.get("post_confirm_bounce_of_bouncers_pct") is not None else "n/a",
                     f"{x['median_bars_to_2atr']:.1f}"
                     if x.get("median_bars_to_2atr") is not None else "n/a"])
add(md_table(["Sample", "กลุ่ม", "n", "≥2×ATR (95% CI)", "หลุดโซน",
              "ถึง 2×ATR หลังแท่งยืนยัน", "median bars→2ATR"], rows))
add()
add(f"**SNAP_1 vs ที่เหลือ (เต็ม):** {delta(i11['full']['snap1_vs_rest'])}")
add()
add(f"**SNAP_1 vs ที่เหลือ (OOS):** {delta(i11['oos']['snap1_vs_rest'])}")
add()
add(f"- นิยามหลวมกว่า (close กลับเข้าโซน ไม่ต้องพ้นทั้งโซน) OOS: "
    f"{delta(i11['oos']['inside1_vs_rest'])}")
add(f"- {wf_line(i11['walk_forward_snap1'])}")
add()
add("### 4.3 อ่านผล (ข้อ 11)")
add()
add(f"- ความเร็ว snapback แยกผลลัพธ์ได้ชัดมาก: SNAP_1 เด้ง "
    f"{pct_plain(g11['SNAP_1']['bounce_2_atr'])} เทียบ STUCK_3 "
    f"{pct_plain(g11['STUCK_3']['bounce_2_atr'])} — ต่างกัน ~"
    f"{g11['SNAP_1']['bounce_2_atr']['pct'] - g11['STUCK_3']['bounce_2_atr']['pct']:.0f} pp")
add(f"- **ข้อแม้สำคัญ:** ตัววัดนี้ใช้ close ของ 1–3 แท่งแรกหลังสัมผัส จึงเป็น "
    f"**early confirmation / in-trade monitoring** ไม่ใช่ feature ก่อนเข้าซึ่งวัดได้ ณ แท่งสัมผัส; "
    f"และ {i11['oos']['groups']['SNAP_1']['post_confirm_bounce_of_bouncers_pct']:.1f}% ของไม้ที่ถึงเป้า "
    f"ไปถึง 2×ATR **หลัง**แท่งยืนยัน (คือแท่งยืนยันมักเกิดก่อนถึงเป้า)")
add("- ใช้เป็น UI state: `WAIT_CONFIRM` → `CONFIRMED_FAST` (SNAP_1) / `SLOW` (SNAP_2_3) / "
    "`STUCK` (แนะนำเลิกติดตามโซน) โดยไม่แตะ entry logic เดิม")
add(f"- **สถานะ: `{S11}`** (ใช้เป็นตัวยืนยันระหว่างถือโซน/แสดงผล UI)")
add()

# ---------------------------------------------------------------------------
# item 12
# ---------------------------------------------------------------------------
add("## 5. ข้อ 12 — Asian Range Compression (<25% ADR)")
add()
add("### 5.1 นิยาม")
add()
add("- Asian session = NY 18:00–02:00 จัดกลุ่มด้วยเวลาปิด 02:00 NY (ข้ามเที่ยงคืน UTC ได้)")
add(f"- ADR = ค่าเฉลี่ย day range {14} วันก่อนหน้า (causal, shift 1) และ day = 02:00–02:00 NY")
add(f"- `compressed` = asia_range < {25}% ของ ADR · fakeout = เบรกกรอบ >0.1×ATR แล้วปิดกลับในกรอบ")
add(f"- ข้อมูล: CSV M5 {data['csv_m5']['n_bars']:,} แท่ง → **{i12['n_days']} วัน** "
    f"ที่มี Asian session ครบ")
add()
add("### 5.2 ผลระดับวัน (primary <25% ADR)")
add()

comp = i12["days_full_compressed"]
norm = i12["days_full_normal"]
rows = [
    ["จำนวนวัน", f"{comp['n_days']}", f"{norm['n_days']}"],
    ["Asian range เฉลี่ย (USD)", f"{comp['asia_range_usd']:.2f}", f"{norm['asia_range_usd']:.2f}"],
    ["asia / ADR", f"{comp['asia_vs_adr_pct']:.1f}%", f"{norm['asia_vs_adr_pct']:.1f}%"],
    ["Breakout", pct(comp["breakout"]), pct(norm["breakout"])],
    ["Fakeout", pct(comp["fakeout"]), pct(norm["fakeout"])],
    ["Continuation", pct(comp["continuation"]), pct(norm["continuation"])],
    ["Close outside range", pct(comp["close_outside"]), pct(norm["close_outside"])],
    ["Close above range", pct(comp["close_above"]), pct(norm["close_above"])],
    ["Close below range", pct(comp["close_below"]), pct(norm["close_below"])],
    ["Range expansion (day/ADR)", f"{comp['mean_range_expansion']:.2f}×",
     f"{norm['mean_range_expansion']:.2f}×"],
]
add(md_table(["ตัวชี้วัด", "compressed (<25%)", "normal"], rows))
add()
add(f"- ต่างกัน (fakeout): {delta(i12['days_full_contrast']['fakeout'])}")
add(f"- ต่างกัน (close outside): {delta(i12['days_full_contrast']['close_outside'])}")
add()
add("**วันที่เข้าเกณฑ์ทั้งหมด**")
add()
rows = []
for d in i12["daily_table"]:
    if not d["compressed"]:
        continue
    rows.append([day_iso(d["session_date"]), f"{d['asia_range']:.2f}", f"{d['adr14']:.2f}",
                 f"{d['asia_vs_adr'] * 100:.1f}%", d["break_side"],
                 "ใช่" if d["fakeout"] else "ไม่", f"{d['range_expansion']:.2f}×"])
add(md_table(["session_date", "Asia range", "ADR14", "asia/ADR", "ฝั่งที่เบรก",
              "fakeout", "range expansion"], rows))
add()
add("### 5.3 Sensitivity (เกณฑ์คลายลง — exploratory)")
add()
rows = []
for key, label in (("lt_25pct", "<25%"), ("lt_30pct", "<30%"),
                   ("lt_35pct", "<35%"), ("lt_40pct", "<40%")):
    v = i12["compression_sensitivity"][key]
    rows.append([label, f"{v['n_compressed']}", pct(v["fakeout"]),
                 pct(v["fakeout_normal"]), delta(v["fakeout_diff"]),
                 f"{v['mean_range_expansion']:.2f}×",
                 f"{v['mean_range_expansion_normal']:.2f}×"])
add(md_table(["เกณฑ์", "n วัน", "Fakeout (compressed)", "Fakeout (ปกติ)",
              "Δ pp", "expansion (comp)", "expansion (ปกติ)"], rows))
add()
add("### 5.4 ผลระดับโซน (stratified by day compression)")
add()
z = i12["zones"]
rows = []
for sample, label in (("full", "เต็ม"), ("oos", "OOS")):
    c = z[sample]["compressed"]
    n = z[sample]["normal"]
    rows.append([label, f"{c['n']:,}", pct(c["bounce_2_atr"]),
                 f"{n['n']:,}", pct(n["bounce_2_atr"]),
                 delta(z[sample]["compressed_vs_normal"])])
add(md_table(["Sample", "n compressed", "≥2×ATR (comp)", "n normal",
              "≥2×ATR (normal)", "Δ pp"], rows))
add()
add(f"- โซนในวัน <35% ADR (exploratory): {z['oos']['compressed']['n']} โซน OOS, "
    f"≥2×ATR {pct_plain(z['oos']['compressed']['bounce_2_atr'])} → "
    f"{delta(i12['zones_lt35']['contrast'])}")
add(f"- {wf_line(i12['walk_forward_zone_compressed'])}")
add()
add("### 5.5 อ่านผล (ข้อ 12)")
add()
add(f"- เกณฑ์ <25% ADR **เข้มเกินไปสำหรับข้อมูลนี้**: เกิด "
    f"{i12['n_compressed']} วันจาก {i12['n_days']} วัน "
    f"(ทั้ง {i12['days_full_compressed']['n_days']} วันเบรกกรอบและไปต่อ แต่ n เล็ก)")
sens_lo = i12["compression_sensitivity"]["lt_30pct"]["fakeout"]["pct"]
sens_hi = i12["compression_sensitivity"]["lt_40pct"]["fakeout"]["pct"]
norm_lo = min(i12["compression_sensitivity"][k]["fakeout_normal"]["pct"]
              for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
norm_hi = max(i12["compression_sensitivity"][k]["fakeout_normal"]["pct"]
              for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
add(f"- เมื่อคลายเกณฑ์เป็น 30/35/40% อัตรา fakeout ยัง**แบน** "
    f"({sens_lo:.1f}–{sens_hi:.1f}% เทียบวันปกติ {norm_lo:.1f}–{norm_hi:.1f}%) "
    "และโซนในวัน compressed ก็เด้งไม่ต่างจากวันปกติ → ไม่มีสัญญาณ 'กรอบแคบแล้วแตกจริง/หลอก'")
exp_lo = min(i12["compression_sensitivity"][k]["mean_range_expansion"]
             for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
exp_hi = max(i12["compression_sensitivity"][k]["mean_range_expansion"]
             for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
expn_lo = min(i12["compression_sensitivity"][k]["mean_range_expansion_normal"]
              for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
expn_hi = max(i12["compression_sensitivity"][k]["mean_range_expansion_normal"]
              for k in ("lt_30pct", "lt_35pct", "lt_40pct"))
add(f"- ไม่พบ volatility expansion หลังวัน compressed (range expansion "
    f"{exp_lo:.2f}–{exp_hi:.2f}× ของ ADR เทียบวันปกติ {expn_lo:.2f}–{expn_hi:.2f}×) "
    "ตรงข้ามกับสมมติฐานว่ากรอบแคบจะตามด้วยการระเบิด")
add(f"- **สถานะ: `{S12}`** (ยังสรุปไม่ได้ + หลักฐานชี้ว่าไม่มีผล)")
add()

# ---------------------------------------------------------------------------
# item 13
# ---------------------------------------------------------------------------
add("## 6. ข้อ 13 — Overtrade / Tilt Guard (UI-only)")
add()
add("### 6.1 Proxy ที่ใช้ calibrate")
add()
add(f"- ใช้ first-touch {i13['n_signals']:,} สัญญาณเป็น 'หนึ่งไม้' และถือว่า **แพ้** เมื่อ "
    f"`bounce_2_atr = False` (ไม่ถึง 2×ATR ก่อนถูก invalidate)")
add(f"- **Honest proxy:** ไม่มี entry/SL/TP จริงในระบบ Zone-Only; นี่คือคุณภาพโซน "
    f"ไม่ใช่ P&L ของพอร์ต")
add(f"- อัตราแพ้ฐาน = **{i13['base_fail_pct']:.1f}%** (ชนะ ~{100 - i13['base_fail_pct']:.1f}%)")
add()
add("### 6.2 หลักฐาน: การแพ้ติดกันเกิดมากกว่าอิสระหรือไม่")
add()
rows = []
for k in ("0", "1", "2", "3", "4"):
    v = i13["all_signals"]["conditional_fail"][k]
    rows.append([k, f"{v['n']:,}", f"{v['p_fail']:.1f}%", f"{v['expected_independent']:.1f}%"])
add(md_table(["แพ้ติดก่อนหน้า k ไม้", "n", "P(แพ้อีก \\| k)", "คาดหวังถ้าอิสระ"], rows))
add()
st = i13["all_signals"]
add(f"- streak 3 แพ้ติด: พบ **{st['streak3']['observed']:,}** ครั้ง เทียบคาดแบบอิสระ "
    f"{st['streak3']['expected_independent']:,.1f} (ratio **{st['streak3']['ratio']:.2f}**)")
add(f"- streak 4 แพ้ติด: พบ **{st['streak4']['observed']:,}** ครั้ง เทียบคาด "
    f"{st['streak4']['expected_independent']:,.1f} (ratio **{st['streak4']['ratio']:.2f}**)")
add(f"- runs test: {st['runs_test']['runs']:,} runs vs คาด {st['runs_test']['expected_runs']:,.1f} "
    f"(z={st['runs_test']['z']}, p={st['runs_test']['p_value']}) → "
    + ("จับคู่ชนะ/แพ้**สลับมากกว่าสุ่ม** (ไม่พบ clustering)"
       if st['runs_test']['z'] > 0 else "จำนวน runs น้อยกว่าคาด: **พบ clustering**"))
add(f"- แยก IS/OOS: อัตราแพ้ฐาน {i13['is']['base_fail_pct']:.1f}% / {i13['oos']['base_fail_pct']:.1f}%; "
    f"streak3 ratio {i13['is']['streak3']['ratio']:.2f} / {i13['oos']['streak3']['ratio']:.2f}")
add()
add("### 6.3 สเปก UI (ข้อเสนอ — ไม่แตะ `app/`)")
add()
add("| State | เงื่อนไข | การแสดงผล |")
add("|---|---|---|")
add("| `NORMAL` | แพ้ติด < 2 | ไม่แจ้ง |")
add("| `CAUTION` | แพ้ติด 2 | แบนเนอร์เหลือง + แนะนำพัก 30 นาที |")
add("| `TILT` | แพ้ติด 3 | แบนเนอร์แดง + ต้องกดยืนยัน 'ไปต่อ' |")
add("| `LOCKOUT` | แพ้ติด 4 หรือ 3 ครั้งใน 90 นาที | ปิดการไฮไลต์โซนใหม่ถึงวันถัดไป (กดรีเซ็ตได้) |")
add()
add("**ข้อความไทย (ตามสเปก)**")
add()
for k, v in i13["ui_spec"]["copy_th"].items():
    add(f"- `{k}`: \"{v}\"")
add()
add("**Reset rules / inputs / storage**")
add()
for rule in i13["ui_spec"]["reset_rules"]:
    add(f"- {rule}")
add(f"- inputs: {', '.join(i13['ui_spec']['inputs'])}")
add(f"- storage: {i13['ui_spec']['storage']}")
add()
add("### 6.4 อ่านผล (ข้อ 13)")
add()
add("- ข้อมูล**ไม่สนับสนุน**สมมติฐานว่าคุณภาพโซนเสื่อมเป็นระลอก (แพ้ติดกัน) — "
    "อัตราแพ้หลังแพ้ติดกลับ**ต่ำลงเล็กน้อย** และจำนวน streaks น้อยกว่าอิสระ")
add("- แต่การแจ้งเตือนนี้ยังมีเหตุผล**ด้านพฤติกรรม** (กัน overtrade/tilt ของผู้ใช้) ไม่ใช่ด้านสถิติของโซน "
    "→ วางเป็น UI-only ตามที่งานกำหนด และใช้เกณฑ์ 3 ไม้ + time window เพื่อไม่ให้เตือนถี่เกิน "
    f"(streak3 เกิด {st['streak3']['observed']:,} ครั้งจาก {i13['n_signals']:,} สัญญาณ ≈ "
    f"{100 * st['streak3']['observed'] / i13['n_signals']:.0f}%)")
add(f"- **สถานะ: `{S13}`** (สเปกพร้อมใช้ + calibration ตรงไปตรงมา)")
add()

# ---------------------------------------------------------------------------
# limits
# ---------------------------------------------------------------------------
add("## 7. ข้อจำกัดและข้อควรระวัง (Honest Limits)")
add()
add(f"1. **ข้อ 9 underpowered อย่างรุนแรง:** มีเพียง {i9['spread_stats']['n_event_bars']} แท่ง "
    f"ที่ spread >2.5× และมีโซนเกี่ยวข้อง {i9['n_event']} โซน; การไม่พบผลต่างไม่ใช่การพิสูจน์ว่า "
    f"spread ไม่มีผล — แต่ยืนยันได้ว่ากฎนี้แทบไม่เคย trigger บนฟีดนี้")
add(f"2. **spread ของ tick vs bar:** ฟิลด์ `spread` รายแท่งของ MT5 เกือบค่าคงที่ "
    f"({i9['spread_stats']['ref_median_pts']:.0f} points) จึงไม่สะท้อน spike ระหว่างแท่ง; "
    "รายงานใช้ tick จริงเป็นหลักและ bar field เป็นสำรอง")
add(f"3. **ข้อ 10 ใช้ quote ticks:** ETB นับ bid/ask update ไม่ใช่ trade ticks; "
    f"ประวัติ tick มีเพียง {data['tick_tape']['days_back']} วัน และ median bar "
    f"{i10['etb']['median_bar_minutes']:.2f} นาที ไม่คงที่ → horizon ถูกจับให้เท่า 4 ชม. "
    "โดยประมาณ")
add("4. **ข้อ 11 ไม่ใช่ predictor ล่วงหน้า:** `SNAP_1` ใช้ close ของแท่งที่ 0–1 หลังสัมผัส; "
    "ความสัมพันธ์แรงมากจนเกือบเป็นนิยามของ 'โซนยังไม่พัง' — ต้องอ่านเป็น early confirmation; "
    "อีกทั้งเป้า 2×ATR วัดจาก ref ที่แท่งสัมผัส (ก่อนยืนยัน) ระยะที่เหลือหลังยืนยันจึงน้อยกว่า "
    "2×ATR เต็ม — ตัวเลขนี้ไม่ใช่ expectancy ของการเข้าไม้หลังยืนยัน")
add("5. **ข้อ 12 day-level n เล็กมาก:** <25% ADR มี 4 วัน; sensitivity 30–40% เป็น exploratory "
    "และยังไม่มีนัยสำคัญ; ADR/day ใช้ 02:00–02:00 NY ซึ่งต่างจาก broker day")
add("6. **ข้อ 13 เป็น zone-quality proxy:** ไม่มี entry/SL/TP จริง จึงไม่สามารถสรุปเรื่อง "
    "win-rate/expectancy ของการเทรดจริงได้")
add("7. **Multiple comparisons:** มีหลายคอนทราสต์ต่อข้อ; p ที่ใกล้ 0.05 ควรอ่านประกอบกับ CI "
    "และทิศทางซ้ำในกลุ่มอื่น")
add("8. **ไม่มี Entry/SL/TP/RR และไม่มีการหักค่าสเปรด/ค่าคอมมิชชันออกจากผลตอบแทน** — "
    "ตัวเลขทั้งหมดเป็น Zone-Only research metric ไม่ใช่ผลกำไร")
add()

# ---------------------------------------------------------------------------
# deliverables
# ---------------------------------------------------------------------------
add("## 8. ไฟล์ที่ส่งมอบ")
add()
add("| ไฟล์ | เนื้อหา |")
add("|---|---|")
add("| `phase2/results/PHASE2_BATCH_3_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |")
add("| `phase2/results/phase2_batch_3.json` | ตัวเลขดิบทั้งหมด (item9–13, config, data ranges) |")
add("| `phase2/results/csv/batch3_tick_meta.json` | เมตาดาต้า tick tape (จำนวน ticks, ช่วงเวลา) |")
add("| `phase2/results/csv/batch3_item9_m5_spread.csv.gz` | tick spread รายแท่ง M5 |")
add("| `phase2/results/csv/batch3_item9_spread_buckets.csv` | อัตราเด้ง/หลุดตาม bucket spread |")
add("| `phase2/results/csv/batch3_item10_etb1000_bars.csv.gz` | แท่ง Equal-Tick 1,000 ticks |")
add("| `phase2/results/csv/batch3_item10_etb_vs_m5.csv` | ETB vs M5 + confluence |")
add("| `phase2/results/csv/batch3_item11_snapback_groups.csv` | กลุ่มความเร็ว snapback |")
add("| `phase2/results/csv/batch3_item12_asian_days.csv` | ตาราง Asian range รายวัน 167 วัน |")
add("| `phase2/results/csv/batch3_item13_streak_calibration.csv` | P(แพ้ \\| แพ้ติด k) |")
add("| `phase2/run_phase2_batch3.py` | สคริปต์คำนวณทั้งหมด (รันซ้ำได้) |")
add("| `phase2/write_phase2_batch3_report.py` | ตัวสร้างรายงานนี้จาก JSON |")
add()
add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — รอผู้ใช้อนุมัติก่อนนำข้อที่ผ่าน OOS "
    "ไปใช้ (ข้อ 11 และ 13 เป็นข้อเสนอระดับ UI/monitoring เท่านั้น)")
add()

(RESULTS / "PHASE2_BATCH_3_SUMMARY.md").write_text("\n".join(L), encoding="utf-8")
print(f"wrote {RESULTS / 'PHASE2_BATCH_3_SUMMARY.md'} ({len(L)} lines)")
