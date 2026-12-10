#!/usr/bin/env python
"""Render PHASE3_FINAL_REPORT_TH.md from phase3_summary.json."""
from __future__ import annotations

import json
from pathlib import Path

PHASE3 = Path(__file__).resolve().parent
RESULTS = PHASE3 / "results"
DATA = json.loads((RESULTS / "phase3_summary.json").read_text(encoding="utf-8"))
J = DATA["jobs"]
J1, J2, J3 = J["job1_ablation"], J["job2_negative"], J["job3_expectancy"]
J4, J5, J6 = J["job4_artifacts"], J["job5_accuracy"], J["job6_new_signals"]
DATA_META = DATA["data"] if "data" in DATA else {}


def pct(s):
    if not s or s.get("pct") is None:
        return "n/a"
    return f"{s['pct']:.1f}% ({s['ci_lo']:.1f}–{s['ci_hi']:.1f})"


def pct_plain(s):
    if not s or s.get("pct") is None:
        return "n/a"
    return f"{s['pct']:.1f}%"


def pf(p):
    if p is None:
        return "p=n/a"
    return "p<0.001" if p < 0.001 else f"p={p:.4f}"


def diff(d):
    if not d:
        return "n/a"
    x = d.get("diff") if "diff" in d else d
    if not x or x.get("diff_pp") is None:
        return "n/a"
    return f"**{x['diff_pp']:+.1f} pp** ({x['ci_lo']:+.1f}…{x['ci_hi']:+.1f}), {pf(x.get('p_value'))}"


def dnum(d):
    if not d:
        return None
    x = d.get("diff") if "diff" in d else d
    return None if not x else x.get("diff_pp")


def wf(w, label="WF"):
    if not w or w.get("mean_lift_pp") is None:
        return f"{label}: n/a"
    return (f"{label}: {w['mean_lift_pp']:+.1f} pp, "
            f"{w['folds_positive']}/{w['n_valid_folds']} folds")


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


L = []
def add(s=""):
    L.append(s)


add("# PHASE 3 — FINAL REPORT (TH)")
add()
add("> **XAUUSD AI Suite / Research Hub Phase 3** — Final Optimization & Model Artifacts  ")
add(f"> สร้างเมื่อ `{DATA['generated_utc']}` · รันโดย `phase3/run_phase3.py`  ")
add("> ข้อมูล: `C:\\ข้อมูลแท่ง` — XAUUSD M5 50,000 แท่ง และ M15 15,000 แท่ง (2024-09 → 2025-09)  ")
add("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — Zone-Only; ทุก artifact อยู่ใน `phase3/results/artifacts/`")
add()

# ---------------------------------------------------------------------------
# 0 executive
# ---------------------------------------------------------------------------
m1, q1 = J1["M5"], J1["M15"]
m5w = J5["M5"]
q5w = J5["M15"]
add("## 0. บทสรุปผู้บริหาร")
add()
add("**งานที่ 1 — Ablation & Unified Gate**")
add()
add(f"- M5: HGB top-20% เด้ง {pct_plain(m1['hold_base_precision'])} (holdout n={m1['hold_hgb_n']}) → "
    f"gate สั้น **HGB + Fakey/3-Bar + Cascade-safe** เด้ง "
    f"{pct_plain(m1['short_gate']['hold']['precision'])} "
    f"(n={m1['short_gate']['hold']['n']}) → {diff(m1['short_gate']['hold']['lift_vs_base'])}")
add(f"- M15: HGB top-20% เด้ง {pct_plain(q1['hold_base_precision'])} (n={q1['hold_hgb_n']}) → "
    f"gate **HGB + Cascade-safe + SNAP_1** เด้ง {pct_plain(q1['short_gate']['hold']['precision'])} "
    f"(n={q1['short_gate']['hold']['n']}) → {diff(q1['short_gate']['hold']['lift_vs_base'])}")
add(f"- **DXY_SR_PROJ ประเมินไม่ได้** ในหน้าต่าง CSV นี้ (ไม่มีประวัติ DXYm ทับซ้อน) — ไม่ใส่ใน gate")
add()
add("**งานที่ 2 — Negative Filters**")
add()
for tf in ("M5", "M15"):
    tl = J2[tf]["filters"]["TL_SWEPT"]
    ac = J2[tf]["filters"]["ATR_COMPRESSION"]
    add(f"- {tf}: **TL_SWEPT ยืนยันเป็น negative filter** — โซนที่เส้นถูกกวาดเด้ง "
        f"{pct_plain(tl['full']['yes'])} vs {pct_plain(tl['full']['no'])} "
        f"({diff(tl['full'])}); OOS {diff(tl['oos'])}, {wf(tl['walk_forward'])}")
    add(f"- {tf}: ATR ≤1.25× median — {diff(ac['full'])} (OOS {diff(ac['oos'])}, {wf(ac['walk_forward'])})")
add()
add("**งานที่ 3 — Net Expectancy (หลังหัก spread $0.24 + slippage $0.06)**")
add()
for tf in ("M5", "M15"):
    c = J3[tf]["cohorts"]
    add(f"- {tf}: baseline {c['BASELINE_ALL']['net_expectancy_atr']:+.3f} ATR/ไม้ "
        f"(PF {c['BASELINE_ALL']['net_pf']}) → HGB top20 "
        f"{c['HGB_TOP20']['net_expectancy_atr']:+.3f} (PF {c['HGB_TOP20']['net_pf']}, "
        f"n={c['HGB_TOP20']['n_trades']}) → HGB+Trigger-Negative "
        f"{c['HGB_TOP20_TRIGGER_NEG']['net_expectancy_atr']:+.3f} "
        f"(n={c['HGB_TOP20_TRIGGER_NEG']['n_trades']})")
add("- strict gate ให้ตัวเลขสูงมากแต่ n เล็ก (39/14 ไม้) — ใช้เป็นทิศทาง ไม่ใช่หลักฐานสรุป")
add()
add("**งานที่ 4 — Artifacts**")
add()
for tf in ("M5", "M15"):
    m = J4["models"][tf]
    add(f"- `{m['path']}` — {m['n_train']:,} records, base rate {m['base_rate']:.3f}, "
        f"WF AUC {m['walk_forward_auc']:.4f}, sklearn {m['sklearn_version']}")
add(f"- `hgb_features_schema.json` (26 features) · `zone_llm_train_v3.jsonl` "
    f"{J4['llm']['train']['n']:,} ตัวอย่าง · `zone_llm_test_v3.jsonl` "
    f"{J4['llm']['test']['n']:,} ตัวอย่าง (schema errors = 0)")
add()
add("**งานที่ 5 — Accuracy Deep-Dive**")
add()
add(f"- Threshold sweep M5: top-30% {m5w['threshold_sweep'][0]['precision']['pct']:.1f}% → "
    f"top-5% {m5w['threshold_sweep'][4]['precision']['pct']:.1f}% "
    f"(coverage {m5w['threshold_sweep'][4]['coverage_pct']:.1f}%, "
    f"{m5w['threshold_sweep'][4]['zones_per_week']:.1f} โซน/สัปดาห์)")
add(f"- Threshold sweep M15: top-30% {q5w['threshold_sweep'][0]['precision']['pct']:.1f}% → "
    f"top-5% {q5w['threshold_sweep'][4]['precision']['pct']:.1f}% "
    f"({q5w['threshold_sweep'][4]['zones_per_week']:.1f} โซน/สัปดาห์)")
add(f"- FP analysis: top-20% ที่พลาดมี **cascade 2+** สูงกว่า TP "
    f"+{m5w['false_positive_analysis']['table'][4]['diff_pp']:.1f} pp (M5) และ "
    f"+{q5w['false_positive_analysis']['table'][4]['diff_pp']:.1f} pp (M15); "
    f"**confirm ที่แท่งสัมผัส** ต่ำกว่า {m5w['false_positive_analysis']['table'][2]['diff_pp']:.1f} pp")
add(f"- Ensemble 0.65×HGB+0.35×MLP: AUC {m5w['ensemble']['auc_ensemble']:.4f} vs HGB "
    f"{m5w['ensemble']['auc_hgb']:.4f} (M5, {pf(m5w['ensemble']['auc_diff_vs_hgb']['p_value'])}) · "
    f"M15 {q5w['ensemble']['auc_ensemble']:.4f} vs {q5w['ensemble']['auc_hgb']:.4f} "
    f"({pf(q5w['ensemble']['auc_diff_vs_hgb']['p_value'])})")
add()
add("**งานที่ 6 — High-Accuracy Signals**")
add()
for tf in ("M5", "M15"):
    r = J6[tf]
    add(f"- {tf}: Nested H4 {diff(r['nested']['h4']['full'])} (OOS {diff(r['nested']['h4']['oos'])}, "
        f"{wf(r['nested']['h4']['walk_forward'])}) · "
        f"PD sweep {diff(r['pd_sweep']['full'])} (OOS {diff(r['pd_sweep']['oos'])})")
    add(f"- {tf}: POC {diff(r['poc']['full'])} · HVN {diff(r['hvn']['full'])} · "
        f"LVN {diff(r['lvn']['full'])} (OOS {diff(r['lvn']['oos'])}) · "
        f"London Fix {diff(r['london_fix']['full'])} (OOS {diff(r['london_fix']['oos'])})")
add()
add("| งาน | ผลตัดสิน |")
add("|---|---|")
add(f"| 1. Unified gate | M5 **ผ่าน OOS** (88.0%, n=50) · M15 +6.8 pp (ns, n=156) — ต้อง forward test |")
add(f"| 2. Negative filters | **TL_SWEPT ยืนยัน** ทั้ง 2 TF · ATR compression ยืนยันเฉพาะ M15 |")
add(f"| 3. Net expectancy | HGB top20 ชนะ baseline ชัดทั้ง 2 TF; strict gate n เล็ก |")
add(f"| 4. Artifacts | **พร้อมใช้** (2 joblib + schema + JSONL 8,882 ตัวอย่าง) |")
add(f"| 5. Accuracy | top-5% แม่นสุด (~63%/77%); ensemble ดีขึ้นเล็กน้อยแต่มีนัยสำคัญ M5 |")
add(f"| 6. New signals | **H4-nested + LVN** เด่น · PD sweep เฉพาะ M5 · POC/HVN/London Fix ไม่ผ่าน |")
add()

# ---------------------------------------------------------------------------
# 1 method
# ---------------------------------------------------------------------------
add("## 1. ระเบียบวิธี & Data Protocol")
add()
add("| หัวข้อ | รายละเอียด |")
add("|---|---|")
add("| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |")
add("| Causality | โซน/สัญญาณใช้แท่ง ≤ touch; label ใช้แท่ง > touch; trendline ใช้ pivot ที่ confirm แล้ว |")
add("| Split | Dev 60% (2024-09 → 2025-03) สำหรับเลือกสัญญาณ; **Holdout 40% ท้าย (2025-04 → 2025-09)** แตะครั้งเดียว |")
add("| HGB gate | เทรนบน dev เท่านั้น → ทำนาย holdout; dev OOF ใช้ 3-fold expanding ภายใน dev |")
add("| WF metrics | 5-fold expanding walk-forward บนข้อมูลทั้งหมด (ใช้รายงาน accuracy/negative filters) |")
add("| เป้าหมาย | `bounce_2_atr` = +2×ATR(14) ก่อน close-invalidation; รายงาน `bounce_2R` ประกอบ |")
add("| Costs | spread $0.24 + slippage $0.06 = $0.30/ไม้ แปลงเป็น ATR ณ แท่งสัมผัส |")
add("| Monte Carlo | 1,000 รอบ resample แบบมีคืน, max drawdown วัดจาก equity ATR ต่อเนื่อง |")
add()

# ---------------------------------------------------------------------------
# 2 job1
# ---------------------------------------------------------------------------
add("## 2. งานที่ 1 — Ablation & Unified Gate")
add()
add("### 2.1 สัญญาณที่ทดสอบ")
add()
add("| Signal | นิยาม |")
add("|---|---|")
sig_def = {
    "FAKEY_3BAR": "fakey หรือ 3-bar reversal ที่แท่งสัมผัส",
    "PIN_FAV": "pin bar ไส้ฝั่งที่ต้องการ ≥60%",
    "SNAP_1": "close กลับพ้นทั้งโซนภายใน 1 แท่ง (post-touch)",
    "DELTA_SURGE": "Δ SURGE (close-location proxy)",
    "CASCADE_SAFE": "โซนใกล้พัง <2 โซนใน 24 ชม.",
    "STUCK_SAFE": "ไม่ stuck (มี excursion ≥0.5×ATR) ในแท่งแรก",
    "MITIG_50": "mitigation ≤50%",
    "M15_MITIG_50": "โซน M15 ที่ overlap ล่าสุดมี mitigation ≤50%",
}
for k, v in sig_def.items():
    add(f"| `{k}` | {v} |")
add("| `DXY_SR_PROJ` | ไม่ประเมิน — ไม่มีประวัติ DXYm ทับซ้อนหน้าต่าง CSV |")
add()
add("### 2.2 ผลรายสัญญาณ (เทรน dev / ยืนยัน holdout)")
add()
rows = []
for tf in ("M5", "M15"):
    r = J1[tf]
    for k, v in r["signals"].items():
        rows.append([tf, k, v["dev"]["n"], pct_plain(v["dev"]["precision"]),
                     (dnum(v["dev"]["lift_vs_base"]) if v["dev"].get("lift_vs_base") else "—"),
                     v["hold"]["n"], pct_plain(v["hold"]["precision"]),
                     (dnum(v["hold"]["lift_vs_base"]) if v["hold"].get("lift_vs_base") else "—")])
add(table(["TF", "Signal", "n(dev)", "Prec(dev)", "lift dev", "n(hold)", "Prec(hold)", "lift hold"], rows))
add()
add("> ตัวเลข lift ในตารางเป็น pp เทียบ HGB top-20% ของช่วงเดียวกัน")
add()
add("### 2.3 Greedy gate (เลือกบน dev, วัดบน holdout)")
add()
rows = []
for tf in ("M5", "M15"):
    r = J1[tf]
    for d, h in zip(r["greedy_dev"], r["greedy_hold"]):
        rows.append([tf, d["step"], d["signal"], f"{d['n']} / {pct_plain(d['precision'])}",
                     f"{h['n']} / {pct_plain(h['precision'])}"])
add(table(["TF", "Step", "เพิ่ม", "dev n / prec", "hold n / prec"], rows))
add()
add("### 2.4 Gate สั้นที่แนะนำ")
add()
rows = []
for tf in ("M5", "M15"):
    r = J1[tf]
    for key, label in (("entry_gate", "Entry (known at touch)"), ("short_gate", "Short gate")):
        g = r[key]
        rows.append([tf, label, " + ".join(g["conditions"]),
                     f"{g['dev']['n']} / {pct_plain(g['dev']['precision'])}",
                     f"{g['hold']['n']} / {pct_plain(g['hold']['precision'])}",
                     diff(g["hold"]["lift_vs_base"])])
add(table(["TF", "แบบ", "เงื่อนไข", "dev n / prec", "hold n / prec", "hold lift"], rows))
add()
add(f"- M5 holdout AUC ของ HGB = {m1['hold_auc']:.4f}; HGB top-20% พื้นฐาน "
    f"{pct_plain(m1['hold_base_precision'])} (n={m1['hold_hgb_n']})")
add(f"- M15 holdout AUC = {q1['hold_auc']:.4f}; HGB top-20% พื้นฐาน "
    f"{pct_plain(q1['hold_base_precision'])} (n={q1['hold_hgb_n']})")
add("- **สรุป:** gate สั้นของ M5 เพิ่ม precision จาก ~60% เป็น ~88% แต่ n เหลือ 50 ไม้ "
    "(CI 76–94%) — ต้อง forward-test ก่อนใช้จริง; M15 ได้ ~68% จาก 61% (n=156)")
add()

# ---------------------------------------------------------------------------
# 3 job2
# ---------------------------------------------------------------------------
add("## 3. งานที่ 2 — Negative Filters (Salvage List)")
add()
rows = []
for tf in ("M5", "M15"):
    for name in ("TL_SWEPT", "ATR_COMPRESSION"):
        f = J2[tf]["filters"][name]
        rows.append([tf, name, f"{f['full']['yes'].get('pct'):.1f}%",
                     f"{f['full']['no'].get('pct'):.1f}%",
                     dnum(f["full"]), dnum(f["oos"]),
                     f["walk_forward"]["mean_lift_pp"], f["walk_forward"]["folds_positive"]])
add(table(["TF", "Filter", "มี filter %", "ไม่มี %", "Δ full(pp)", "Δ OOS(pp)", "WF mean", "folds +"], rows))
add()
add(f"- TL_SWEPT: ครอบ {J2['M5']['filters']['TL_SWEPT']['swept_share_pct']:.1f}% ของโซนที่มีเส้น (M5) "
    f"และ {J2['M15']['filters']['TL_SWEPT']['swept_share_pct']:.1f}% (M15)")
add(f"- ATR compression: ครอบ {J2['M5']['filters']['ATR_COMPRESSION']['share_pct']:.1f}% (M5) / "
    f"{J2['M15']['filters']['ATR_COMPRESSION']['share_pct']:.1f}% (M15)")
add("- **สรุป:** TL_SWEPT ใช้เป็น negative filter ได้ทั้ง M5/M15 (WF ลบ 5/5); "
    "ATR compression เป็น positive filter เฉพาะ M15 (WF +7.2 pp, 4/5) — M5 ไม่ผ่าน")
add()

# ---------------------------------------------------------------------------
# 4 job3
# ---------------------------------------------------------------------------
add("## 4. งานที่ 3 — Net Expectancy & Monte Carlo")
add()
add("### 4.1 กติกาจำลอง")
add()
add("- Entry = ref ที่แท่งสัมผัส (จุดลึกสุดของโซน) · Stop = close-invalidate โซน (±0.2×ATR) · "
    "TP = +1.5×ATR · Horizon 48 แท่ง M5 / 32 แท่ง M15")
add("- ต้นทุน $0.30/ไม้ แปลงเป็น ATR ณ แท่งสัมผัส; ตัวเลขเป็น **gross − cost**")
add("- Caveat: entry ที่ ref เป็น optimistic fill; ไม่มี slippage แบบไม่สมมาตร/swap")
add()
add("### 4.2 ผล OOS 40% ท้าย")
add()
rows = []
for tf in ("M5", "M15"):
    for name, c in J3[tf]["cohorts"].items():
        rows.append([tf, name, c["n_trades"], c["net_win_rate_all"], c["net_expectancy_atr"],
                     c["net_pf"], c["max_drawdown_atr"], c["mc_mean_p5"], c["mc_mean_p95"],
                     c["mc_maxdd_p95"]])
add(table(["TF", "Cohort", "n", "Net win%", "Net exp (ATR)", "Net PF", "MaxDD",
           "MC mean p5", "MC mean p95", "MC MaxDD p95"], rows))
add()
add("- MC = 1,000 รอบ resample; p5/p95 คือช่วงความเชื่อมั่นของค่าเฉลี่ย/DD")
add("- **หมายเหตุ:** strict gate (HGB+trigger−negatives) ให้ expectancy สูงมากแต่มีเพียง "
    "39 (M5) / 14 (M15) ไม้ → ใช้เป็นหลักฐานเชิงทิศทางเท่านั้น")
add()

# ---------------------------------------------------------------------------
# 5 job4
# ---------------------------------------------------------------------------
add("## 5. งานที่ 4 — Artifacts พร้อมใช้")
add()
rows = []
for tf in ("M5", "M15"):
    m = J4["models"][tf]
    rows.append([tf, f"`artifacts/{m['path']}`", f"{m['bytes']/1024:.1f} KB", m["n_train"],
                 f"{m['base_rate']:.3f}", m["walk_forward_auc"],
                 f"{m['train_start_utc'][:10]} → {m['train_end_utc'][:10]}"])
add(table(["TF", "ไฟล์", "ขนาด", "n train", "base rate", "WF AUC", "ช่วงเทรน"], rows))
add()
add(f"- Feature schema: `artifacts/hgb_features_schema.json` — 26 features "
    f"(ลำดับเดียวกับ `hub.models.feature_row`)")
add(f"- LLM dataset v3: train **{J4['llm']['train']['n']:,}** / test "
    f"**{J4['llm']['test']['n']:,}** ตัวอย่าง "
    f"(schema errors 0); payload ตรง schema v3 + label `bounce_2_atr`")
add("- JSONL เป็น chat format (system/user/assistant) พร้อมรันกับ `train_zone_llm_unsloth.py`")
add("- โมเดล joblib เป็น dict `{model, metadata}` — metadata มี features, ช่วงเทรน, base rate, AUC, seed")
add()

# ---------------------------------------------------------------------------
# 6 job5
# ---------------------------------------------------------------------------
add("## 6. งานที่ 5 — Accuracy Deep-Dive")
add()
add("### 6.1 Threshold Sweep (walk-forward OOS)")
add()
rows = []
for tf in ("M5", "M15"):
    for x in J5[tf]["threshold_sweep"]:
        rows.append([tf, f"Top {x['top_pct']}%", x["n"], x["coverage_pct"],
                     pct(x["precision"]), x["lift_pp"], x["zones_per_week"]])
add(table(["TF", "Cut", "n", "Coverage %", "Precision (95% CI)", "Lift pp", "โซน/สัปดาห์"], rows))
add()
add(f"- base rate: M5 {pct_plain(J5['M5']['base'])} · M15 {pct_plain(J5['M15']['base'])}")
add("- จุดสมดุลแนะนำ: M5 top-10–15% (60–63%, ~14–22 โซน/สัปดาห์); M15 top-10% (70.5%, ~3.6/สัปดาห์)")
add()
add("### 6.2 False-Positive Error Analysis (top-20%)")
add()
rows = []
for tf in ("M5", "M15"):
    fp = J5[tf]["false_positive_analysis"]
    add(f"**{tf}: FP {fp['n_fp']} / {fp['n_fp'] + fp['n_tp']} ({fp['fp_rate_pct']:.1f}%)**")
    for row in fp["table"]:
        if "diff_pp" in row:
            rows.append([tf, row["feature"], f"{row['tp_pct']}%", f"{row['fp_pct']}%", f"{row['diff_pp']:+.1f}"])
        elif "diff" in row:
            rows.append([tf, row["feature"], f"{row['tp_mean']:.3f}", f"{row['fp_mean']:.3f}",
                         f"{row['diff']:+.3f}"])
        else:
            rows.append([tf, f"top FP hour ({row.get('value')})", "—", "—", "—"])
add(table(["TF", "Feature", "TP %/mean", "FP %/mean", "FP − TP"], rows))
add()
add("- FP มี **cascade 2+** และ **stuck bar 1** สูงกว่า TP ชัด; **confirmation ที่แท่งสัมผัส** มีต่ำกว่า "
    "→ ตรงกับ gate/negative filter ที่แนะนำ")
add()
add("### 6.3 Ensemble HGB + MLP")
add()
rows = []
for tf in ("M5", "M15"):
    e = J5[tf]["ensemble"]
    rows.append([tf, e["auc_hgb"], e["auc_mlp"], e["auc_ensemble"],
                 pct(e["precision_top10_hgb"]), pct(e["precision_top10_ens"]),
                 pct(e["precision_top20_hgb"]), pct(e["precision_top20_ens"]),
                 e["auc_diff_vs_hgb"]["auc_diff"], e["auc_diff_vs_hgb"]["ci_lo"],
                 e["auc_diff_vs_hgb"]["ci_hi"],
                 pf(e["auc_diff_vs_hgb"]["p_value"])])
add(table(["TF", "AUC HGB", "AUC MLP", "AUC ENS", "P@10 HGB", "P@10 ENS",
           "P@20 HGB", "P@20 ENS", "ΔAUC", "CI lo", "CI hi", "p"], rows))
add()
add("- Ensemble ดีกว่า HGB เล็กน้อยแต่สม่ำเสมอ (M5 มีนัยสำคัญ; M15 p=0.078) — "
    "ใช้เป็นตัวเลือกเสริม ไม่ใช่ตัวแทน HGB")
add()

# ---------------------------------------------------------------------------
# 7 job6
# ---------------------------------------------------------------------------
add("## 7. งานที่ 6 — High-Accuracy Market Signals")
add()
rows = []
for tf in ("M5", "M15"):
    r = J6[tf]
    for key in ("nested", "pd_sweep", "pw_sweep", "poc", "hvn", "lvn", "london_fix"):
        items = r[key].items() if key == "nested" else [("all", r[key])]
        for name, b in items:
            rows.append([tf, f"{key}.{name}", b["n_flag"],
                         f"{pct_plain(b['full']['yes'])} vs {pct_plain(b['full']['no'])}",
                         f"{dnum(b['full']):+.1f}" if dnum(b["full"]) is not None else "—",
                         f"{dnum(b['oos']):+.1f}" if dnum(b["oos"]) is not None else "—",
                         b["walk_forward"]["mean_lift_pp"],
                         f"{b['walk_forward']['folds_positive']}/{b['walk_forward']['n_valid_folds']}"])
add(table(["TF", "Signal", "n", "มี vs ไม่มี", "Δ full", "Δ OOS", "WF mean", "folds +"], rows))
add()
add("### 7.1 อ่านผลรายสัญญาณ")
add()
add(f"- **HTF–LTF Nested:** H4 nested แข็งสุด — M5 {diff(J6['M5']['nested']['h4']['oos'])} OOS, "
    f"{wf(J6['M5']['nested']['h4']['walk_forward'])}; M15 OOS {diff(J6['M15']['nested']['h4']['oos'])}. "
    "H1 nested บวกเล็กน้อย (~+3–9 pp)")
add(f"- **PDH/PDL Sweep Reclaim:** M5 {diff(J6['M5']['pd_sweep']['oos'])} OOS (WF +7.5, 4/5) "
    f"แต่ M15 {diff(J6['M15']['pd_sweep']['oos'])} → ใช้เฉพาะ M5")
add(f"- **PWH/PWL Sweep Reclaim:** ไม่ผ่าน — M5 {diff(J6['M5']['pw_sweep']['full'])}, "
    f"M15 {diff(J6['M15']['pw_sweep']['full'])}")
add(f"- **Volume Profile:** POC/HVN ไม่มี edge (ทั้งคู่ ~0); **LVN เด้งสูงกว่า** "
    f"M5 {diff(J6['M5']['lvn']['full'])} (OOS {diff(J6['M5']['lvn']['oos'])}, "
    f"{wf(J6['M5']['lvn']['walk_forward'])}) — ตรงข้ามสมมติฐาน HVN/POC")
add(f"- **London Fix ±30m:** ไม่ผ่าน — M5 {diff(J6['M5']['london_fix']['full'])}, "
    f"M15 {diff(J6['M15']['london_fix']['full'])} (OOS {diff(J6['M15']['london_fix']['oos'])})")
add(f"- Nested counts: M5 H1 {J6['M5']['nested_counts']['H1']:,} / H4 {J6['M5']['nested_counts']['H4']:,}; "
    f"M15 H1 {J6['M15']['nested_counts']['H1']:,} / H4 {J6['M15']['nested_counts']['H4']:,}")
add()

# ---------------------------------------------------------------------------
# 8 recommendations
# ---------------------------------------------------------------------------
add("## 8. ข้อเสนอการนำไปใช้ (ยังไม่แตะ `app/`)")
add()
add("1. **Entry gate M5:** `HGB_top20 AND Fakey/3-Bar AND NOT cascade_2plus` — precision ~88% บน holdout "
    "แต่ n=50 → ต้อง paper-trade/forward test 3–6 เดือนก่อน")
add("2. **Entry gate M15:** `HGB_top20 AND NOT cascade_2plus` (SNAP_1 ใช้ได้เฉพาะเป็น in-trade monitoring)")
add("3. **Negative filters:** ใช้กับทุก TF — ตัด TL_SWEPT; M15 เพิ่ม ATR >1.25×median")
add("4. **New signals:** เพิ่ม H4-nested เป็น context feature; LVN เป็น exploratory (ต้องยืนยันซ้ำ)")
add("5. **Accuracy UI:** ใช้ top-10% เป็นโหมด 'แม่นสุด' และ top-20% เป็น 'สมดุล' ตามตาราง 6.1")
add("6. **Model artifacts:** โหลด `hgb_bounce_2atr_*.joblib` ผ่าน `{model, metadata}`; ต้องเช็ค "
    "feature order กับ `hgb_features_schema.json`")
add()

# ---------------------------------------------------------------------------
# 9 limits
# ---------------------------------------------------------------------------
add("## 9. ข้อจำกัด (Honest Limits)")
add()
add("1. **Holdout ซ้ำกับการเลือก?** เลือกสัญญาณ/ลำดับบน dev 60% แล้ววัด holdout 40% ครั้งเดียว; "
    "แต่ gate สั้นถูกเลือกจาก dev drop-one — ยังต้อง final forward test")
add("2. **n ของ gate สั้นเล็กมาก** (M5 50, M15 156) — CI กว้าง; ห้ามใช้ตัวเลข 88% เป็นความจริงถาวร")
add("3. **SNAP_1/STUCK_1 ใช้แท่ง +1** — ไม่ใช่ข้อมูล ณ แท่งสัมผัส; entry gate M15 จึงแยกเป็น "
    "entry-at-touch (CASCADE อย่างเดียว) กับ short gate")
add("4. **DXY ไม่มีข้อมูลทับซ้อน** หน้าต่าง CSV; DXY_SR_PROJ ถูกตัดออกจาก gate ทั้งหมด")
add("5. **Simulation entry ที่ ref** เป็น optimistic fill; ไม่มี spread/slippage ไม่สมมาตร "
    "และไม่มี swap — net expectancy จึงเป็น relative comparison")
add("6. **HTF nested zone** ใช้ H1/H4 จาก CSV ชุดเดียวกัน; การ overlap ≥50% เป็น proxy "
    "ไม่ใช่การ align HTF/LTF แบบ production")
add("7. **Volume Profile** ใช้ close-price histogram ถ่วง tick volume ไม่ใช่ profile bid/ask จริง; "
    "LVN positive อาจเป็นผลของความผันผวนต่ำ/โซนกว้าง")
add("8. **Multiple comparisons:** งานที่ 6 ทดสอบ 7 signals × 2 TF; p ใกล้ 0.05 ควรถือว่า exploratory")
add()

# ---------------------------------------------------------------------------
# 10 files
# ---------------------------------------------------------------------------
add("## 10. ไฟล์ที่ส่งมอบ")
add()
add("| ไฟล์ | เนื้อหา |")
add("|---|---|")
add("| `phase3/results/PHASE3_FINAL_REPORT_TH.md` | รายงานนี้ |")
add("| `phase3/results/phase3_summary.json` | ตัวเลขดิบทุกงาน |")
add("| `phase3/results/csv/phase3_job1_ablation.csv` | ablation รายสัญญาณ |")
add("| `phase3/results/csv/phase3_job5_threshold_sweep.csv` | threshold sweep |")
add("| `phase3/results/csv/phase3_job6_new_signals.csv` | สรุปสัญญาณใหม่ |")
add("| `phase3/results/artifacts/hgb_bounce_2atr_m5.joblib` | HGB M5 + metadata |")
add("| `phase3/results/artifacts/hgb_bounce_2atr_m15.joblib` | HGB M15 + metadata |")
add("| `phase3/results/artifacts/hgb_features_schema.json` | 26 features |")
add("| `phase3/results/artifacts/zone_llm_train_v3.jsonl` | LLM train (chat format) |")
add("| `phase3/results/artifacts/zone_llm_test_v3.jsonl` | LLM test |")
add()
add("> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — รออนุมัติก่อนนำ gate/negative filters ไปใช้")
add()

(RESULTS / "PHASE3_FINAL_REPORT_TH.md").write_text("\n".join(L), encoding="utf-8")
print(f"wrote {RESULTS / 'PHASE3_FINAL_REPORT_TH.md'} ({len(L)} lines)")
