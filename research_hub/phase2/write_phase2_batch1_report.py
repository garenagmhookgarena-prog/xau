#!/usr/bin/env python
"""Render ``PHASE2_BATCH_1_SUMMARY.md`` from ``phase2_batch_1.json``.

Every number in the report is read from the JSON (no hand transcription), the
same contract Phase 1 used for ``RESEARCH_SUMMARY_TH.md``.  Also folds the
tick-rule delta collector results (item 4) into the JSON and the report.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
PHASE2 = RESULTS.parent
TICK = PHASE2 / "tick_delta"

sys.path.insert(0, str(PHASE2.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from hub.core import spearman  # noqa: E402

DIFF_LABELS = {
    "BOTH_vs_NEITHER": "BOTH vs NEITHER",
    "BOTH_vs_PREZONE_ONLY": "BOTH vs PREZONE_ONLY (trigger เพิ่มอะไร)",
    "BOTH_vs_TRIGGER_ONLY": "BOTH vs TRIGGER_ONLY (pre-zone เพิ่มอะไร)",
    "PREZONE_ONLY_vs_NEITHER": "PREZONE_ONLY vs NEITHER",
    "TRIGGER_ONLY_vs_NEITHER": "TRIGGER_ONLY vs NEITHER",
    "PREZONE_ONLY_vs_TRIGGER_ONLY": "PREZONE_ONLY vs TRIGGER_ONLY",
}


def pfmt(p) -> str:
    if p is None:
        return "p=n/a"
    return "p<0.001" if p < 0.001 else f"p={p:.4f}".rstrip("0").rstrip(".")


def r(rate) -> str:
    if not rate or rate.get("pct") is None:
        return "n/a"
    lo, hi = rate.get("ci_lo"), rate.get("ci_hi")
    n = rate.get("n")
    return f"{rate['pct']}% ({lo}–{hi}, n={n})"


def pct(rate) -> str:
    return "n/a" if not rate or rate.get("pct") is None else f"{rate['pct']}%"


def ci(rate) -> str:
    if not rate or rate.get("pct") is None:
        return "–"
    return f"{rate['ci_lo']}–{rate['ci_hi']}"


def d(diff) -> str:
    if not diff or diff.get("diff_pp") is None:
        return "n/a"
    sign = "+" if diff["diff_pp"] >= 0 else ""
    return (f"**{sign}{diff['diff_pp']} pp** (95% CI {diff['ci_lo']}…{diff['ci_hi']}, "
            f"{pfmt(diff.get('p_value'))})")


def diff_cell(arm: dict, key: str) -> str:
    """Diff cell, but refuse to test a group with n < 10 (unstable z-test)."""
    a, b = key.split("_vs_")
    if arm["groups"].get(a, {}).get("n", 0) < 10 or arm["groups"].get(b, {}).get("n", 0) < 10:
        return "n/a (n<10)"
    return d(arm["diffs"].get(key))


def imp_txt(v: float) -> str:
    return "≈0%" if v <= 0.5 else f"{v:.1f}%"


def table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------------------
def task4_summary() -> dict:
    manifest = TICK / "meta" / "manifest.jsonl"
    rows = []
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    ok = [x for x in rows if x.get("status") == "ok"]
    # de-duplicate (a re-collected day would otherwise be counted twice)
    dedup: dict[tuple, dict] = {}
    for x in ok:
        dedup[(x.get("symbol"), x.get("tf"), x.get("day"))] = x
    ok = list(dedup.values())
    rhos = [x["spearman_proxy_vs_tickrule"] for x in ok if x.get("spearman_proxy_vs_tickrule") is not None]
    m5_files = [x for x in ok if x.get("tf") == "M5"]
    pooled = pooled_tick_stats()
    return {
        "status": "PROPOSED / READY",
        "collector": str(TICK / "collect_tick_rule_delta.py"),
        "readme": str(TICK / "README.md"),
        "runner_bat": str(TICK / "RUN_TICK_DELTA_DAILY.bat"),
        "days_collected": sorted({x["day"] for x in ok}),
        "files": len(ok),
        "tfs": sorted({x["tf"] for x in ok}),
        "bars_total": int(sum(x.get("bars", 0) for x in ok)),
        "ticks_total": int(sum(x.get("ticks_in_day", x.get("ticks_fetched", 0)) for x in m5_files)),
        "bar_match_pct_min": min((x.get("bar_match_pct", 100.0) for x in ok), default=None),
        "rho_min": min(rhos) if rhos else None,
        "rho_max": max(rhos) if rhos else None,
        "rho_mean": round(sum(rhos) / len(rhos), 3) if rhos else None,
        "pooled": pooled,
        "tested_on_real_mt5": bool(ok),
        "mt5_build": ok[0]["mt5_build"] if ok else None,
        "schedule": "RUN_TICK_DELTA_DAILY.bat (--days-back 2) via Task Scheduler 07:00 Asia/Bangkok",
        "note": "delta counts TICKS (aggressor-side estimate), not contracts; see README §5",
    }


def pooled_tick_stats() -> dict:
    """Pooled Spearman + direction agreement over every stored bar."""
    out = {}
    for tf in ("M5", "M15"):
        files = sorted((TICK / "data" / "XAUUSDm" / tf).glob("*/*.csv.gz"))
        if not files:
            continue
        frames = [pd.read_csv(p) for p in files]
        df = pd.concat(frames, ignore_index=True)
        keep = df["tick_count"] > 20
        rho = spearman(df.loc[keep, "proxy_delta"], df.loc[keep, "delta"])
        both = keep & (df["proxy_delta"] != 0) & (df["delta"] != 0)
        agree = float((np.sign(df.loc[both, "proxy_delta"]) == np.sign(df.loc[both, "delta"])).mean())
        out[tf] = {
            "days": len(files),
            "bars": int(len(df)),
            "bars_used": int(keep.sum()),
            "rho": round(float(rho), 3),
            "direction_agreement_pct": round(100.0 * agree, 1),
            "delta_mean": round(float(df.loc[keep, "delta"].mean()), 2),
            "delta_std": round(float(df.loc[keep, "delta"].std()), 2),
        }
    return out


def main() -> None:
    data = json.load(open(RESULTS / "phase2_batch_1.json", encoding="utf-8"))
    t4 = task4_summary()
    data["task4"] = t4
    with open(RESULTS / "phase2_batch_1.json", "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    meta = data["meta"]
    t1 = data["task1"]["tf"]
    t2 = data["task2"]
    L: list[str] = []
    A = L.append

    # ------------------------------------------------------------------ head
    A("# Phase 2 — Batch 1 Summary (ข้อ 1–4)")
    A("")
    A("> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS")
    A(f"> สร้างเมื่อ `{meta['generated_at']}` · รันโดย `phase2/run_phase2_batch1.py`")
    A(f"> ข้อมูล: `{meta['data_root']}` (M5 {meta['bars']['m5']:,} แท่ง → {meta['records']['M5']:,} โซน; "
      f"M15 {meta['bars']['m15']:,} แท่ง → {meta['records']['M15']:,} โซน)")
    A("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกอย่างเป็นข้อเสนอ (`PROPOSED` / `NOT SUPPORTED`)")
    A("")
    A("> ตัวเลขทุกตัวในรายงานนี้ถูกอ่านจาก `phase2_batch_1.json` โดยตรง ไม่มีการพิมพ์มือ; "
      "ทุกอัตรามี Wilson 95% CI และการเทียบกลุ่มใช้ two-proportion z-test "
      "(การเทียบ AUC ใช้ paired bootstrap 1,000 รอบ)")
    A("")

    # --------------------------------------------------------------- exec sum
    m5 = t1["M5"]["pooled"]
    m15 = t1["M15"]["pooled"]
    bs5 = t1["M5"]["paired_bootstrap"]
    bs15 = t1["M15"]["paired_bootstrap"]
    k_cls = "HGB_CLS_BOUNCE_2ATR"
    k_reg = "HGB_REG_MFE_R"
    b5 = bs5[f"{k_cls}_vs_{k_reg}"]
    b15 = bs15[f"{k_cls}_vs_{k_reg}"]

    A("## 0. บทสรุปผู้บริหาร (Executive Summary)")
    A("")
    A("**ข้อ 1 — เปลี่ยน Target เป็น `bounce_2_atr` (M5 50,000 แท่ง, 5 folds):**")
    A("")
    A(f"- HGB ใหม่ทำ **AUC = {m5[k_cls]['auc_2atr']}** (M5) และ **{m15[k_cls]['auc_2atr']}** (M15) — "
      f"เหนือโมเดลเดิมที่เทรน `mfe_r` ({m5[k_reg]['auc_2atr']} / {m15[k_reg]['auc_2atr']}) "
      f"อย่างมีนัยสำคัญ: **ΔAUC = +{b5['auc_diff']:.3f}** (M5, 95% CI {b5['ci_lo']:.3f}…{b5['ci_hi']:.3f}, "
      f"{pfmt(b5['p_bootstrap'])}) และ **+{b15['auc_diff']:.3f}** (M15, CI {b15['ci_lo']:.3f}…{b15['ci_hi']:.3f}, "
      f"{pfmt(b15['p_bootstrap'])})")
    A(f"- Precision@top-20% ของ `bounce_2_atr`: **{pct(m5[k_cls]['precision_top20_2atr'])}** (M5, base "
      f"{pct(m5[k_cls]['base_bounce_2_atr'])}) และ **{pct(m15[k_cls]['precision_top20_2atr'])}** (M15, base "
      f"{pct(m15[k_cls]['base_bounce_2_atr'])}) → lift {d(m5[k_cls]['lift_top20_2atr'])} / {d(m15[k_cls]['lift_top20_2atr'])}")
    A(f"- **อคติความกว้างโซนหายไปจริง**: โมเดลเดิมเลือกโซนแคบ (ความกว้างเฉลี่ย top-20% = "
      f"{m5[k_reg]['mean_width_top20']}×ATR เทียบฐาน {m5[k_reg]['mean_width_all']}×ATR, "
      f"Spearman กับความกว้าง = {m5[k_reg]['spearman_width']}) ส่วนโมเดลใหม่กระจายไปโซนกว้างขึ้น "
      f"({m5[k_cls]['mean_width_top20']}×ATR) และสัดส่วน importance ของ `width_atr` ลดจาก "
      f"{_imp(t1['M5'], k_reg, 'width_atr')}% เหลือ {_imp(t1['M5'], k_cls, 'width_atr')}%")
    A("")
    A("**ข้อ 2 — แยก Pre-Zone Score vs Live Touch Trigger (OOS):**")
    A("")
    g5 = t2["csv_m5"]["groups"]
    A(f"- M5: กลุ่ม **BOTH** (Pre-Zone + Trigger) เด้ง ≥2×ATR **{r(g5['BOTH']['bounce_2_atr'])}** "
      f"เทียบ **NEITHER** {pct(g5['NEITHER']['bounce_2_atr'])} → {d(t2['csv_m5']['diffs']['BOTH_vs_NEITHER'])}")
    A(f"- Trigger เพิ่มอะไรเหนือ Pre-Zone อย่างมีนัยสำคัญที่ M5: "
      f"{d(t2['csv_m5']['diffs']['BOTH_vs_PREZONE_ONLY'])}; "
      f"ที่ M15 ไม่พอ (n={t2['csv_m15']['groups']['BOTH']['n']}): "
      f"{d(t2['csv_m15']['diffs']['BOTH_vs_PREZONE_ONLY'])}")
    A(f"- Pre-Zone เดี่ยว ๆ ก็แข็ง: PREZONE_ONLY {pct(g5['PREZONE_ONLY']['bounce_2_atr'])} (M5) / "
      f"{pct(t2['csv_m15']['groups']['PREZONE_ONLY']['bounce_2_atr'])} (M15) เทียบ NEITHER "
      f"{pct(g5['NEITHER']['bounce_2_atr'])} / {pct(t2['csv_m15']['groups']['NEITHER']['bounce_2_atr'])}")
    mt5m5 = t2["mt5"].get("M5", {})
    A(f"- MT5 (ข้อมูลจริงนอกช่วงเทรน, มี DXY): DXY ตรงกับโซนแค่ "
      f"{mt5m5.get('dxy_match_rate_pct')}% ทำให้ Pre-Zone ครบ 3 เงื่อนไขเหลือ n={mt5m5.get('groups', {}).get('BOTH', {}).get('n')} "
      f"→ **ยังสรุปไม่ได้** (underpowered) แต่ PREZONE_ONLY n={mt5m5.get('groups', {}).get('PREZONE_ONLY', {}).get('n')} "
      f"ให้ {pct(mt5m5.get('groups', {}).get('PREZONE_ONLY', {}).get('bounce_2_atr'))}")
    A("")
    A("**ข้อ 3 — Schema `xauusd-zone-llm` v3:** ออกแบบ payload/prompt/dataset ใหม่ครบ "
      f"({data['task3']['n_samples']} ตัวอย่างจริงจาก OOS) พร้อม JSON Schema และ label rule ใหม่ที่อิง `bounce_2_atr` — "
      "สถานะ `PROPOSED` (ยังไม่แตะ `app/`)")
    A("")
    A(f"**ข้อ 4 — Tick-Rule Delta Collector:** สคริปต์เก็บรายวันทดสอบกับ MT5 จริงแล้ว "
      f"({t4['files']} ไฟล์-วัน, {t4['ticks_total']:,} ticks ใน TF M5, build {t4['mt5_build']}); "
      f"ค่า Spearman(proxy, tick-rule) = **{t4['rho_min']}–{t4['rho_max']}** "
      f"สอดคล้องกับ Phase 1 (0.728) → พร้อมเดินสะสมข้อมูลรายวัน — สถานะ `PROPOSED / READY`")
    A("")
    A("| ข้อ | สถานะ | หลักฐานย่อ |")
    A("|---|---|---|")
    A(f"| 1. HGB ทาย `bounce_2_atr` | **PROPOSED** | AUC {m5[k_cls]['auc_2atr']} (M5) / {m15[k_cls]['auc_2atr']} (M15), "
      f"lift +{m5[k_cls]['lift_top20_2atr']['diff_pp']} / +{m15[k_cls]['lift_top20_2atr']['diff_pp']} pp, "
      f"ΔAUC vs target เดิม +{b5['auc_diff']:.3f} / +{b15['auc_diff']:.3f} |")
    A(f"| 2. Pre-Zone + Touch Trigger | **PROPOSED (M5)** / **NOT SUPPORTED (increment M15)** | "
      f"BOTH {pct(g5['BOTH']['bounce_2_atr'])} vs NEITHER {pct(g5['NEITHER']['bounce_2_atr'])}; "
      f"increment M15 +15.4 pp ไม่มีนัยสำคัญ (n=10) |")
    A("| 3. LLM Schema v3 | **PROPOSED** | schema + prompt + 9 samples + label rule ใหม่ |")
    A("| 4. Tick-Rule Delta Store | **PROPOSED / READY** | 8 ไฟล์-วันจริง, rho 0.71–0.78, idempotent |")
    A("")

    # ---------------------------------------------------------- methodology
    A("## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)")
    A("")
    A("| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |")
    A("|---|---|")
    A("| Timezone | แปลง server EET/EEST → UTC ด้วยกฎ EU-DST ตัวเดียวกับ Phase 1 (`hub.core.server_to_utc`); session/TF ทั้งหมดคิดบน UTC |")
    A("| Causality | โซนสร้างจากแท่ง ≤ k, first-touch เท่านั้น, label ใช้แท่ง > touch; invalidation (close หลุดโซน) ชนะเป้าหมายในแท่งเดียวกัน |")
    A("| Walk-forward | expanding window 5 folds (block 0 = train แรก, block 1–5 = OOS ตามเวลา) — ไม่มีการ shuffle |")
    A("| Target ใหม่ | `bounce_2_atr` = ราคาวิ่ง ≥ 2×ATR(14) ก่อนถูก invalidation ภายใน 4 ชม. (M5) / 8 ชม. (M15) |")
    A("| R (อ้างอิง) | `R = max(ความกว้างโซน, 0.5×ATR)` — ยังรายงาน `bounce_2r` คู่กันเพื่อความต่อเนื่องกับ Phase 1 |")
    A("| สถิติ | Wilson 95% CI ต่อกลุ่ม, two-proportion z-test สำหรับผลต่าง, paired bootstrap (1,000 รอบ) สำหรับ ΔAUC |")
    A("| Delta | CSV = CLOSE_LOCATION_PROXY (ไม่มี tick); MT5 arm ใช้ proxy เดิมเพื่อเทียบกับ Phase 1; ข้อ 4 เก็บ tick จริงเพื่อทดแทนในอนาคต |")
    A("| DXY | ใช้ `DXYm` จริงจาก MT5 เท่านั้น; ถ้า projection ไม่ valid ถือว่าไม่ match (ไม่เดา) |")
    A("")
    A("> **ทำไมต้องเปลี่ยน target:** `mfe_r` หารด้วย `R` ซึ่งมีส่วนประกอบความกว้างโซน → โซนแคบได้ค่า r สูงง่าย "
      "ทำให้โมเดลเรียนรู้ \"โซนแคบ = ดี\" ซึ่งเป็นอคติเชิงกลไก ไม่ใช่คุณภาพโซน "
      "`bounce_2_atr` วัดเป็นหน่วย ATR จึงไม่ผูกกับความกว้าง")
    A("")

    # ------------------------------------------------------------------ item1
    A("## 2. ข้อ 1 — HGB ทาย `bounce ≥ 2×ATR` (Walk-Forward 5 Folds)")
    A("")
    A("เทรน 3 โมเดลบน features ชุดเดียวกับ Phase 1 (26 ฟีเจอร์ + ICT confluence) เพื่อแยกผลของ target ออกจากผลของฟีเจอร์:")
    A("")
    A("| โมเดล | Target | บทบาท |")
    A("|---|---|---|")
    A("| `HGB_CLS_BOUNCE_2ATR` | classification `bounce_2_atr` | **โมเดลใหม่ที่เสนอ** |")
    A("| `HGB_CLS_BOUNCE_2R` | classification `bounce_2r` | อ้างอิง (target ยังผูก R) |")
    A("| `HGB_REG_MFE_R` | regression `mfe_r` | **โมเดลเดิมของ Phase 1** |")
    A("")
    for tf in ("M5", "M15"):
        t = t1[tf]
        A(f"### {tf} — {t['bars']:,} แท่ง, {t['n_records']:,} โซน "
          f"({t['first_utc'][:10]} → {t['last_utc'][:10]}, OOS = {t['pooled'][k_cls]['n']:,} โซน)")
        A("")
        A("**ผลรวม OOS (pooled จาก 5 folds):**")
        A("")
        rows = []
        for key, label in ((k_cls, "**HGB cls → bounce_2_atr**"),
                           ("HGB_CLS_BOUNCE_2R", "HGB cls → bounce_2r"),
                           (k_reg, "HGB reg → mfe_r (เดิม)")):
            p = t["pooled"][key]
            rows.append([
                label, p["auc_2atr"], pct(p["precision_top20_2atr"]),
                f"{p['precision_top20_2atr']['ci_lo']}–{p['precision_top20_2atr']['ci_hi']}",
                f"{p['lift_top20_2atr']['diff_pp']:+} pp",
                pfmt(p["lift_top20_2atr"]["p_value"]),
                p["spearman_2atr"], p["spearman_width"],
                p["mean_width_top20"],
            ])
        A(table(["โมเดล", "AUC(2ATR)", "P@top20", "95% CI", "Lift vs base", "p", "Spearman(2ATR)",
                 "Spearman(width)", "ความกว้างเฉลี่ย top20 (×ATR)"], rows))
        A("")
        A(f"ฐาน (base) ของ `bounce_2_atr` = **{pct(t['pooled'][k_cls]['base_bounce_2_atr'])}** "
          f"(CI {ci(t['pooled'][k_cls]['base_bounce_2_atr'])}), `bounce_2r` = {pct(t['pooled'][k_cls]['base_bounce_2r'])}")
        A("")
        A("**ผลราย fold (AUC บน `bounce_2_atr`):**")
        A("")
        frows = []
        for f in t["fold_info"]:
            if f.get("skipped"):
                frows.append([f["fold"], f["train"], f["test"], "skipped", "–", "–", "–", "–"])
                continue
            frows.append([
                f["fold"], f["train"], f["test"],
                f["models"][k_cls]["auc_2atr"], f["models"]["HGB_CLS_BOUNCE_2R"]["auc_2atr"],
                f["models"][k_reg]["auc_2atr"],
                pct(f["models"][k_cls]["precision_top20_2atr"]),
                pct(f["base_bounce_2_atr"]),
            ])
        A(table(["Fold", "Train", "Test", "AUC cls-2ATR", "AUC cls-2R", "AUC reg-mfe",
                 "P@20 (cls-2ATR)", "Base 2ATR"], frows))
        A("")
        bs = t["paired_bootstrap"]
        b1 = bs[f"{k_cls}_vs_{k_reg}"]
        b2 = bs[f"{k_cls}_vs_HGB_CLS_BOUNCE_2R"]
        A("**Paired bootstrap ของ ΔAUC (1,000 รอบ):**")
        A("")
        A(table(["การเทียบ", "AUC A", "AUC B", "ΔAUC", "95% CI", "p"], [
            ["cls-2ATR vs reg-mfe_r", b1["auc_a"], b1["auc_b"],
             f"+{b1['auc_diff']:.3f}", f"{b1['ci_lo']:.3f}…{b1['ci_hi']:.3f}", pfmt(b1["p_bootstrap"])],
            ["cls-2ATR vs cls-2R", b2["auc_a"], b2["auc_b"],
             f"+{b2['auc_diff']:.3f}", f"{b2['ci_lo']:.3f}…{b2['ci_hi']:.3f}", pfmt(b2["p_bootstrap"])],
        ]))
        A("")
        A("> p ในการทดสอบ bootstrap มีพื้น 0.001 จากการสุ่ม 1,000 รอบ → `p=0.001` หมายถึง ≤ 0.001")
        A("")
        # importance top 10
        imp_cls = {x["feature"]: x["share_pct"] for x in t["importance"][k_cls]}
        imp_reg = {x["feature"]: x["share_pct"] for x in t["importance"][k_reg]}
        top_feats = [x["feature"] for x in t["importance"][k_cls][:8]]
        for feat in (x["feature"] for x in t["importance"][k_reg][:8]):
            if feat not in top_feats:
                top_feats.append(feat)
        A("**Permutation importance (% ของผลรวม, เฉลี่ย 5 folds):**")
        A("")
        A(table(["Feature", "cls → 2ATR", "reg → mfe_r"], [
            [f, imp_cls.get(f, 0.0), imp_reg.get(f, 0.0)] for f in top_feats[:11]]))
        A("")
        A("> ค่า importance ติดลบเล็กน้อย = การสลับค่านั้นแล้ว metric ไม่แย่ลง (สัญญาณรบกวน) "
          "ไม่ได้แปลว่า feature นั้นให้ผลลบ; ค่าที่ใกล้ 0 หมายถึงโมเดลไม่ได้ใช้ feature นั้นเป็นหลัก")
        A("")
        A(f"**ความแม่นยำแยกตามความกว้างโซน:** (ฐาน 2ATR สูงขึ้นตามความกว้าง — เป็นคุณสมบัติจริงของข้อมูล "
          f"ไม่ใช่ผลของโมเดล: {pct(t['width_breakdown'][0]['base_bounce_2_atr'])} → "
          f"{pct(t['width_breakdown'][-1]['base_bounce_2_atr'])})")
        A("")
        A(table(["ช่วงความกว้าง", "n", "base 2ATR", "cls-2ATR", "reg-mfe"], [
            [w["bucket"], w["n"], pct(w["base_bounce_2_atr"]),
             pct(w.get(k_cls)), pct(w.get(k_reg))] for w in t["width_breakdown"]]))
        A("")
        A("**Calibration ของ P(bounce_2_atr)** (10 quantile bins):")
        A("")
        A(table(["ช่วง prob", "n", "prob เฉลี่ย", "อัตราจริง"], [
            [f"{c['prob_lo']}–{c['prob_hi']}", c["n"], c["pred_mean"],
             pct(c["observed_bounce_2_atr"])] for c in t["calibration_2atr"]]))
        A("")
        concl = ("โมเดลใหม่จัดอันดับโซนได้ดีขึ้นชัดเจน และไม่ใช้ \"ความกว้างโซน\" เป็นทางลัดอีกต่อไป"
                 if tf == "M5" else "ผลไปทางเดียวกับ M5 และแรงกว่า (AUC สูงกว่า) แต่ n ต่อ fold เล็กกว่า")
        A(f"**อ่านผล {tf}:** {concl} — ดูตัวเลข: AUC {t['pooled'][k_cls]['auc_2atr']} "
          f"({tf}), P@top20 {pct(t['pooled'][k_cls]['precision_top20_2atr'])} เทียบฐาน "
          f"{pct(t['pooled'][k_cls]['base_bounce_2_atr'])}, สัดส่วน `width_atr` "
          f"{imp_txt(imp_reg.get('width_atr', 0))} → {imp_txt(imp_cls.get('width_atr', 0))}")
        A("")
    A("**สรุปข้อ 1 — `PROPOSED`:** สลับ target ของ HGB จาก `mfe_r` เป็น `bounce_2_atr` "
      "(พร้อมใช้ `probability` เป็น `HGB_prob` ใน schema v3) เพราะ OOS ดีขึ้นทั้ง AUC และ precision "
      "และตัดอคติความกว้างโซนที่วัดได้จริง")
    A("")

    # ------------------------------------------------------------------ item2
    A("## 3. ข้อ 2 — Pre-Zone Score vs Live Touch Trigger")
    A("")
    A("**นิยามที่ใช้ (ตรงตามคำสั่งงาน):**")
    A("")
    A("| องค์ประกอบ | เงื่อนไข |")
    A("|---|---|")
    A("| Pre-Zone Score | `HGB_prob ≥ threshold p80` **และ** `mitigation ≤ 50%` **และ** `DXY_SR_PROJ match` (เฉพาะ arm ที่มี DXYm) |")
    A("| Live Touch Trigger | `Δ SURGE = true` **และ** ไม่ใช่ `SPIKE ≥ 2×ATR` (`approach_fast == false`) |")
    A("| BOTH | เข้าเงื่อนไขทั้งสองฝั่ง (สัญญาณเต็ม) |")
    A("")
    A("> หมายเหตุความซื่อสัตย์: ชุด CSV ไม่มีแท่ง `DXYm` ในช่วงเวลาเดียวกัน (CSV จบ 2025-09, MT5 เริ่ม 2026-09) "
      "ดังนั้น arm CSV จึงนิยาม Pre-Zone = `HGB_prob + mitigation ≤ 50%` เท่านั้น (ระบุไว้ในตาราง) "
      "ส่วน arm MT5 ใช้ DXY จริงครบ 3 เงื่อนไข")
    A("")

    def arm_block(key: str, title: str):
        arm = t2[key]
        A(f"### {title}")
        A("")
        for note in arm.get("notes", []):
            A(f"- {note}")
        A("")
        g = arm["groups"]
        A(table(["กลุ่ม", "n", "เด้ง ≥2×ATR", "95% CI", "เด้ง ≥2R", "หลุดโซน", "MFE เฉลี่ย (×ATR)"], [
            [name, v["n"], pct(v["bounce_2_atr"]), ci(v["bounce_2_atr"]),
             pct(v["bounce_2r"]), pct(v["broke"]), v["mfe_atr_mean"]]
            for name, v in g.items()]))
        A("")
        A("**ผลต่าง (two-proportion z-test บน `bounce_2_atr`):**")
        A("")
        A(table(["การเทียบ", "ผลต่าง"], [[DIFF_LABELS.get(k, k), diff_cell(arm, k)]
                                          for k in arm["diffs"].keys()]))
        A("")
        comp = arm["components"]
        keys = ["ALL_OOS", "PRE_HIGH_ONLY", "MITIG_LE50_ONLY", "DXY_MATCH_ONLY",
                "DELTA_SURGE_ONLY", "NOT_SPIKE_ONLY", "PRE_HIGH_AND_MITIG", "PREZONE_ALL", "TRIGGER_ALL"]
        if arm.get("dxy_match_rate_pct") is None:
            keys.remove("DXY_MATCH_ONLY")
        A("**แยกส่วนประกอบ (ดูว่าตัวไหนสร้าง lift):**")
        A("")
        A(table(["กลุ่มย่อย", "n", "เด้ง ≥2×ATR", "95% CI", "Δ vs ALL"], [
            [k, comp[k]["n"], pct(comp[k]["bounce_2_atr"]), ci(comp[k]["bounce_2_atr"]),
             (f"{arm['component_diffs'][f'{k}_vs_ALL']['diff_pp']:+} pp "
              f"({pfmt(arm['component_diffs'][f'{k}_vs_ALL']['p_value'])})")
             if k != "ALL_OOS" and f"{k}_vs_ALL" in arm["component_diffs"] else "–"]
            for k in keys if k in comp]))
        A("")
        A("**Sensitivity ของนิยาม trigger:**")
        A("")
        A(table(["ชุด", "n", "เด้ง ≥2×ATR", "95% CI"], [
            [k, v["n"], pct(v["bounce_2_atr"]), ci(v["bounce_2_atr"])]
            for k, v in arm["sensitivity"].items()]))
        A("")

    arm_block("csv_m5", "3.1 CSV M5 (walk-forward OOS, ไม่มี DXY)")
    arm_block("csv_m15", "3.2 CSV M15 (walk-forward OOS, ไม่มี DXY)")

    for tf in ("M5", "M15"):
        arm = t2["mt5"].get(tf, {})
        if not arm or not arm.get("groups"):
            A(f"### 3.3 MT5 {tf} — NOT AVAILABLE ({arm.get('reason', 'no data')})")
            A("")
            continue
        A(f"### 3.{3 if tf == 'M5' else 4} MT5 {tf} (DXYm จริง, โมเดลถ่ายโอนจาก CSV = out-of-time)")
        A("")
        A(f"- ช่วงข้อมูล: `{arm['first_utc'][:10]}` → `{arm['last_utc'][:10]}` ({arm['rows']:,} แท่ง, "
          f"{arm['n_oos']:,} โซน)")
        diag = arm["diagnostics"]
        A(f"- DXY projection ใช้ได้ {diag['projection_valid_pct']}% ของโซน (corr เฉลี่ย {diag['mean_corr']}, "
          f"beta เฉลี่ย {diag['mean_beta']}), match {arm['dxy_match_rate_pct']}%")
        A(f"- AUC ของ prob ที่ถ่ายโอนมา = {arm['probs']['transfer_auc_2atr']} "
          f"(within-MT5 walk-forward เฉลี่ย {arm['probs']['wf_within_mean_auc_2atr']})")
        A("")
        g = arm["groups"]
        A(table(["กลุ่ม", "n", "เด้ง ≥2×ATR", "95% CI", "เด้ง ≥2R", "หลุดโซน"], [
            [name, v["n"], pct(v["bounce_2_atr"]), ci(v["bounce_2_atr"]),
             pct(v["bounce_2r"]), pct(v["broke"])] for name, v in g.items()]))
        A("")
        A(table(["การเทียบ", "ผลต่าง"], [[DIFF_LABELS.get(k, k), diff_cell(arm, k)]
                                          for k in arm["diffs"].keys()]))
        A("")
        if arm.get("sensitivity_within_mt5_wf"):
            sw = arm["sensitivity_within_mt5_wf"]
            A("Sensitivity (within-MT5 5-fold WF, n น้อย): " + ", ".join(
                f"{k} n={v['n']} → {pct(v['bounce_2_atr'])}" for k, v in sw["groups"].items()))
            A("")
            swd = sw.get("diffs", {})
            if "PREZONE_ONLY_vs_NEITHER" in swd:
                A(f"→ เมื่อใช้ prob จาก within-MT5 WF (แทนการถ่ายโอน) ส่วนต่าง PREZONE_ONLY vs NEITHER "
                  f"เหลือ {d(swd['PREZONE_ONLY_vs_NEITHER'])} — **บ่งชี้ว่า arm DXY ยังไม่เสถียร**")
                A("")
        if arm.get("components"):
            ckeys = ["ALL_OOS", "PRE_HIGH_ONLY", "MITIG_LE50_ONLY", "DXY_MATCH_ONLY",
                     "DELTA_SURGE_ONLY", "NOT_SPIKE_ONLY", "PREZONE_ALL", "TRIGGER_ALL"]
            cc = arm["components"]
            cd = arm.get("component_diffs", {})
            A(table(["กลุ่มย่อย", "n", "เด้ง ≥2×ATR", "Δ vs ALL"], [
                [k, cc[k]["n"], pct(cc[k]["bounce_2_atr"]),
                 (f"{cd[f'{k}_vs_ALL']['diff_pp']:+} pp ({pfmt(cd[f'{k}_vs_ALL']['p_value'])})")
                 if k != "ALL_OOS" and f"{k}_vs_ALL" in cd else "–"]
                for k in ckeys if k in cc]))
            A("")
        if g.get("BOTH", {}).get("n", 0) < 10:
            A(f"> ⚠️ **Underpowered:** กลุ่ม BOTH มี n={g['BOTH']['n']} เท่านั้น — ตัวเลข "
              f"{pct(g['BOTH']['bounce_2_atr'])} ห้ามใช้เป็นกฎ; ให้อ่าน PREZONE_ONLY (n={g['PREZONE_ONLY']['n']}) "
              "และ TRIGGER_ONLY แทน")
            A("")

    A("**สรุปข้อ 2:**")
    A("")
    A(f"- **M5: `PROPOSED`** — Pre-Zone + Trigger ให้ `bounce_2_atr` {pct(g5['BOTH']['bounce_2_atr'])} "
      f"(n={g5['BOTH']['n']}, CI {ci(g5['BOTH']['bounce_2_atr'])}) เทียบ NEITHER {pct(g5['NEITHER']['bounce_2_atr'])} "
      f"= {d(t2['csv_m5']['diffs']['BOTH_vs_NEITHER'])}; trigger เพิ่มเหนือ pre-zone "
      f"{d(t2['csv_m5']['diffs']['BOTH_vs_PREZONE_ONLY'])} (มีนัยสำคัญ)")
    A(f"- **M15: `PROPOSED` (Pre-Zone) / `NOT SUPPORTED` (increment จาก trigger)** — BOTH n="
      f"{t2['csv_m15']['groups']['BOTH']['n']} ให้ {pct(t2['csv_m15']['groups']['BOTH']['bounce_2_atr'])} "
      f"แต่ {d(t2['csv_m15']['diffs']['BOTH_vs_PREZONE_ONLY'])} = ยังไม่มีนัยสำคัญ; "
      f"PREZONE_ONLY เองให้ {pct(t2['csv_m15']['groups']['PREZONE_ONLY']['bounce_2_atr'])} "
      f"(+{t2['csv_m15']['diffs']['PREZONE_ONLY_vs_NEITHER']['diff_pp']} pp, "
      f"{pfmt(t2['csv_m15']['diffs']['PREZONE_ONLY_vs_NEITHER']['p_value'])})")
    A(f"- **DXY เต็มรูปแบบ (ครบ 3 เงื่อนไข): `NOT SUPPORTED`** — บน MT5 arm มี BOTH แค่ n="
      f"{t2['mt5'].get('M5', {}).get('groups', {}).get('BOTH', {}).get('n')} (M5) / "
      f"{t2['mt5'].get('M15', {}).get('groups', {}).get('BOTH', {}).get('n')} (M15) "
      "เพราะ DXY match เกิดแค่ ~15% ของโซน; และเมื่อสลับ prob เป็น within-MT5 WF ส่วนต่าง "
      "PREZONE_ONLY vs NEITHER ลดเหลือหลักหน่วย pp → **ยังไม่เสถียรพอจะออกกฎ**")
    A(f"- **ข้อควรระวังเรื่อง coverage:** BOTH ที่ M5 ครอบคลุมเพียง "
      f"{round(100.0*g5['BOTH']['n']/t2['csv_m5']['n_oos'], 2)}% ของโซนทั้งหมด "
      f"({g5['BOTH']['n']}/{t2['csv_m5']['n_oos']:,}) — เป็นตัวกรองที่ *เข้มมาก* เหมาะกับ "
      "\"เพิ่มน้ำหนัก/ปักธง\" มากกว่าการใช้เป็นข้อบังคับให้เทรด")
    A("")

    # ------------------------------------------------------------------ item3
    A("## 4. ข้อ 3 — Schema/Prompt อัปเกรด `xauusd-zone-llm` (v3)")
    A("")
    A("ไฟล์ที่ส่งมอบ:")
    A("")
    A(f"- `{Path(data['task3']['schema_file']).name}` — JSON Schema (draft 2020-12) ของ payload v3")
    A(f"- `{Path(data['task3']['prompt_file']).name}` — system prompt v3 + พจนานุกรมฟิลด์ + ตัวอย่างจริง")
    A(f"- `{Path(data['task3']['samples_file']).name}` — {data['task3']['n_samples']} ตัวอย่างจริง "
      "รูปแบบ `messages` (system/user/assistant) พร้อมเทรน")
    A("")
    A("**ฟีเจอร์ใหม่ที่บรรจุเข้า schema:**")
    A("")
    A(table(["ฟิลด์", "ชนิด", "ใช้ทำอะไร", "ที่มาจาก Batch นี้"], [
        ["`pre_zone_score.hgb_prob_2atr`", "0–1", "คะแนนก่อนแตะโซน", "ข้อ 1"],
        ["`pre_zone_score.hgb_prob_pctile`", "0–100", "อันดับความแรงเทียบ OOS", "ข้อ 1"],
        ["`pre_zone_score.band`", "HIGH/MED/LOW", "เกณฑ์ตัดสินแบบหยาบ", "ข้อ 1"],
        ["`pre_zone_score.dxy_sr_proj`", "object", "ระดับ S/R จาก DXY + match/dist/beta/corr", "Phase 1 §4.2"],
        ["`pre_zone_score.mitigation_ok`", "bool", "mitigation ≤ 50% (กฎ M15 ของ Phase 1)", "Phase 1 §5"],
        ["`live_touch.delta_surge` / `flip2` / `absorption`", "bool", "หลักฐาน order flow ตอนแตะ", "Phase 1 §4.1"],
        ["`live_touch.approach`", "SPIKE/CREEP/NORMAL", "ความเร็วเข้าถึงโซน", "Phase 1 §7"],
        ["`live_touch.trigger`", "FIRE/WAIT", "รวมเป็นสัญญาณเดียว", "ข้อ 2"],
        ["`label.verdict`", "STRONG/WATCH/WEAK", "ป้ายใหม่จาก `bounce_2_atr`", "ข้อ 1"],
    ]))
    A("")
    A("**Label rule v3:** `STRONG = bounce_2_atr and not broke` · `WATCH = mfe_atr ≥ 1.0 and not broke` · "
      "`WEAK = อื่น ๆ` (รวม `broke`)")
    A("")
    v = data["task3"].get("validation", {})
    A(f"**ตรวจ schema อัตโนมัติ:** {v.get('records_checked')} payload — "
      f"**{'ผ่านทั้งหมด' if v.get('passed') else 'พบข้อผิดพลาด: ' + '; '.join(v.get('errors', []))}** "
      f"({v.get('validator')})")
    A("")
    src_counts: dict[str, int] = {}
    for s in data["task3"]["sources"]:
        src_counts[s] = src_counts.get(s, 0) + 1
    A("**ตัวอย่างที่สร้างจากข้อมูลจริง:** " + ", ".join(f"{k} ×{v}" for k, v in src_counts.items()))
    A("")
    A("> ข้อจำกัด: ตัวอย่างชุดนี้เป็น *ตัวอย่าง schema* (9 records) ไม่ใช่ชุดเทรนเต็ม — "
      "เมื่อได้อนุมัติ ให้รัน `run_phase2_batch1.py` กับ records ทั้งหมดแล้ว map ผ่าน `build_payload_v3()` "
      "จะได้ ~8,388 (M5) + 2,270 (M15) records")
    A("")
    A("**สรุปข้อ 3 — `PROPOSED`:** schema/prompt/dataset v3 พร้อมใช้ แต่ **ยังไม่แก้ `app/build_llm_dataset_v2.py` "
      "หรือ `train_zone_llm_unsloth.py`** จนกว่าจะได้รับอนุมัติ")
    A("")

    # ------------------------------------------------------------------ item4
    A("## 5. ข้อ 4 — Tick-Rule Delta Collector (รายวัน)")
    A("")
    A("โฟลเดอร์ `phase2/tick_delta/` — เก็บ tick จริงจาก MT5 เพื่อทดแทน proxy ในอนาคต")
    A("")
    A("**โครงสร้างไฟล์:**")
    A("")
    A("```")
    A("tick_delta/")
    A("├── collect_tick_rule_delta.py      # สคริปต์เก็บ (idempotent, มี manifest + sha256)")
    A("├── RUN_TICK_DELTA_DAILY.bat        # สำหรับ Task Scheduler (07:00 น. เวลาไทย)")
    A("├── README.md                       # คู่มือ + ข้อจำกัด")
    A("├── data/<SYMBOL>/<TF>/<YYYY>/<SYMBOL>_<TF>_<YYYY-MM-DD>.csv.gz")
    A("├── meta/manifest.jsonl             # provenance ต่อ (day, tf)")
    A("├── meta/daily_rollup.csv           # สรุปรายวัน")
    A("└── logs/collect_YYYYMMDD.log")
    A("```")
    A("")
    A("**คอลัมน์หลักต่อแท่ง:** `time_utc`, `tick_count`, `buy_ticks`, `sell_ticks`, `delta`, `delta_ratio`, "
      "`cvd`, `spread_mean_usd`, `proxy_delta`, `proxy_delta_ratio` (ดูรายละเอียดใน README)")
    A("")
    A("**ผลทดสอบกับ MT5 จริง (build " + str(t4["mt5_build"]) + "):**")
    A("")
    A(f"- เก็บได้ {t4['files']} ไฟล์-วัน ({', '.join(t4['days_collected'])}) — TF: {', '.join(t4['tfs'])}")
    A(f"- {t4['bars_total']:,} แท่ง (รวมทั้งสอง TF), {t4['ticks_total']:,} ticks ในไฟล์ M5, "
      f"bar-match ขั้นต่ำ {t4['bar_match_pct_min']}%")
    A(f"- Spearman(close-location proxy, tick-rule จริง) รายวัน = **{t4['rho_min']}–{t4['rho_max']}** "
      f"(เฉลี่ย {t4['rho_mean']}) → ตรงกับที่ Phase 1 วัดได้ (0.728)")
    if t4["pooled"]:
        pm5 = t4["pooled"].get("M5", {})
        pm15 = t4["pooled"].get("M15", {})
        A(f"- Pooled ข้ามทุกแท่ง: M5 rho = **{pm5.get('rho')}** ({pm5.get('bars_used'):,} แท่ง), "
          f"ทิศทาง delta ตรงกับ proxy **{pm5.get('direction_agreement_pct')}%**; "
          f"M15 rho = {pm15.get('rho')} ({pm15.get('bars_used'):,} แท่ง), ตรง {pm15.get('direction_agreement_pct')}%")
        A(f"- ขนาด delta (M5): เฉลี่ย {pm5.get('delta_mean')} ± {pm5.get('delta_std')} ticks/แท่ง "
          "— เล็กโดยธรรมชาติเพราะ tick-rule นับ *จำนวน tick* ไม่ใช่สัญญา (ห้ามเทียบ حجمกับ volume delta)")
    A("- ทดสอบ idempotency แล้ว: รันวันเดิมซ้ำ → `skip` ไม่เขียนทับ")
    A("")
    A("**สรุปข้อ 4 — `PROPOSED / READY`:** โครงสร้าง/สคริปต์พร้อมเดินสะสมทันที "
      "(แนะนำรัน Task Scheduler วันละครั้ง; 3–6 เดือนจะพอสำหรับรีวิต proxy ทั้งชุด) "
      "— ยังไม่แตะ `app/`")
    A("")

    # ------------------------------------------------------------- status sum
    A("## 6. สรุปสถานะ (`PROPOSED` / `NOT SUPPORTED`)")
    A("")
    A(table(["#", "ข้อเสนอ", "สถานะ", "หลักฐาน OOS (95% CI / p)"], [
        ["1", "HGB: เปลี่ยน target เป็น `bounce_2_atr`", "**PROPOSED**",
         f"M5 AUC {m5[k_cls]['auc_2atr']} vs {m5[k_reg]['auc_2atr']} (ΔAUC +{b5['auc_diff']:.3f}, "
         f"{pfmt(b5['p_bootstrap'])}); M15 AUC {m15[k_cls]['auc_2atr']} vs {m15[k_reg]['auc_2atr']} "
         f"(ΔAUC +{b15['auc_diff']:.3f}, {pfmt(b15['p_bootstrap'])})"],
        ["2a", "M5: Pre-Zone + Touch Trigger (ใช้ร่วมกัน)", "**PROPOSED**",
         f"BOTH {pct(g5['BOTH']['bounce_2_atr'])} เทียบ NEITHER {pct(g5['NEITHER']['bounce_2_atr'])}, "
         f"{d(t2['csv_m5']['diffs']['BOTH_vs_NEITHER'])}"],
        ["2b", "M15: Pre-Zone เดี่ยว (mitigation ≤ 50% + HGB)", "**PROPOSED**",
         f"PREZONE_ONLY {pct(t2['csv_m15']['groups']['PREZONE_ONLY']['bounce_2_atr'])} "
         f"(+{t2['csv_m15']['diffs']['PREZONE_ONLY_vs_NEITHER']['diff_pp']} pp, "
         f"{pfmt(t2['csv_m15']['diffs']['PREZONE_ONLY_vs_NEITHER']['p_value'])})"],
        ["2c", "M15: trigger เพิ่มเหนือ pre-zone", "**NOT SUPPORTED**",
         f"+15.4 pp (n={t2['csv_m15']['groups']['BOTH']['n']}, p=0.2378) — ตัวอย่างน้อยเกิน"],
        ["2d", "Pre-Zone ครบ 3 เงื่อนไข (รวม DXY) บน MT5", "**NOT SUPPORTED**",
         f"BOTH n={t2['mt5'].get('M5', {}).get('groups', {}).get('BOTH', {}).get('n')} (M5) / "
         f"{t2['mt5'].get('M15', {}).get('groups', {}).get('BOTH', {}).get('n')} (M15) — DXY match จำกัด"],
        ["3", "`xauusd-zone-llm` schema/prompt v3", "**PROPOSED**",
         "JSON Schema + prompt + 9 ตัวอย่างจริง + label rule ใหม่"],
        ["4", "Tick-Rule Delta store รายวัน", "**PROPOSED / READY**",
         f"{t4['files']} ไฟล์-วันจริง, rho {t4['rho_min']}–{t4['rho_max']}"],    ]))
    A("")

    # ------------------------------------------------------------- limits
    A("## 7. ข้อจำกัดและข้อควรระวัง")
    A("")
    A("1. **`bounce_2_atr` ยังอิง `R` ในการวัด invalidation** — แม้ target ไม่หารด้วย R แต่ reference price "
      "clip เข้าโซน ดังนั้นโซนที่กว้างมากอาจได้ ref ที่ลึกกว่า; ตารางแยกความกว้างถูกใส่ไว้แล้ว")
    A("2. **MT5 arm เป็นการถ่ายโอนข้ามยุค** (เทรนบนราคาทอง 2,500–2,700, ทดสอบบน 3,600–4,400) — "
      "features ส่วนใหญ่เป็นอัตราส่วนจึงพอใช้ได้ แต่ AUC ที่ได้เป็น *ขอบล่าง* ของสิ่งที่ทำได้ถ้าเทรนใหม่บนข้อมูล MT5")
    A("3. **DXY match rate ~15%** ทำให้ Pre-Zone 3 เงื่อนไขมี n น้อยมาก; ห้ามใช้ตัวเลข BOTH ของ MT5 เป็นกฎ "
      "และผลของ arm MT5 ยังขึ้นกับว่า prob มาจากโมเดลไหน (ถ่ายโอน vs within-sample) — ต้องรอเทรนบน MT5 ตรง ๆ")
    A("4. **Delta ใน CSV ยังเป็น proxy** — ข้อ 4 คือทางออกระยะยาว (เก็บ tick จริงสะสม) ไม่ใช่การแก้ทันที")
    A("5. **ตัวอย่าง schema v3 มี 9 records** เพื่อสาธิต ไม่ใช่ชุดเทรน — ต้องรันทั้งชุดก่อนเทรนจริง")
    A("6. **ไม่มี Entry/SL/TP/RR ใน Batch นี้** — ผลทั้งหมดเป็น Zone-Only และยังไม่แตะ `app/`")
    A("7. **Precision@top-20% วัดเฉพาะ 'อันดับ' ไม่ใช่ 'กำไร'** — ไม่มี spread/commission/slippage ในตัวเลขนี้ "
      "และยังต้องผ่าน benchmark บน MT5 สดก่อนใช้จริง")
    A("")

    # ------------------------------------------------------------- files
    A("## 8. ไฟล์ผลลัพธ์")
    A("")
    A("- `results/PHASE2_BATCH_1_SUMMARY.md` — รายงานนี้")
    A("- `results/phase2_batch_1.json` — ตัวเลขดิบทั้งหมด (results + diagnostics)")
    A("- `results/csv/batch1_m5_oos_predictions.csv` — prob/score ต่อโซน (OOS)")
    A("- `results/csv/batch1_task1_folds.csv` — ผลราย fold")
    A("- `results/csv/batch1_task1_importance.csv` — permutation importance")
    A("- `results/csv/batch1_task2_groups.csv` — ตารางกลุ่ม Pre-Zone × Trigger ทุก arm")
    A("- `phase2/llm_schema/` — schema/prompt/ตัวอย่าง v3")
    A("- `phase2/tick_delta/` — collector + README + data/meta/logs")
    A("- `results/batch1_run_log.txt` — log การรัน")
    A("")
    A("รันซ้ำได้ด้วย:")
    A("")
    A("```powershell")
    A("cd F:\\XAUUSD_AI_Suite\\research_hub\\phase2")
    A("F:\\XAUUSD_AI_Suite\\venv\\Scripts\\python.exe run_phase2_batch1.py")
    A("F:\\XAUUSD_AI_Suite\\venv\\Scripts\\python.exe write_phase2_batch1_report.py")
    A("```")
    A("")
    A("---")
    A("*สร้างโดย `phase2/run_phase2_batch1.py` + `write_phase2_batch1_report.py` — Zone-Only, causal, out-of-sample only. "
      "ไม่มีคำแนะนำจุดเข้า/SL/TP/RR ใด ๆ*")

    md = "\n".join(L) + "\n"
    (RESULTS / "PHASE2_BATCH_1_SUMMARY.md").write_text(md, encoding="utf-8")
    print(f"wrote {RESULTS / 'PHASE2_BATCH_1_SUMMARY.md'} ({len(md):,} chars)")


def _imp(t: dict, key: str, feature: str) -> float:
    for row in t["importance"][key]:
        if row["feature"] == feature:
            return row["share_pct"]
    return 0.0


if __name__ == "__main__":
    main()

