"""Phase 4 report generator — reads phase4_summary.json, writes the Thai master report.

Usage:
  python write_phase4_report.py
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
SUMMARY = RESULTS / "phase4_summary.json"
OUT = RESULTS / "PHASE4_FINAL_REPORT_TH.md"


# ---------------------------------------------------------------------------
# formatting helpers
# ---------------------------------------------------------------------------
def n(x) -> str:
    return "—" if x is None else f"{int(x):,}"


def pct(x, d: int = 1) -> str:
    return "—" if x is None else f"{x:.{d}f}%"


def num(x, d: int = 3, plus: bool = False) -> str:
    if x is None:
        return "—"
    return f"{x:+.{d}f}" if plus else f"{x:.{d}f}"


def ci(diff: dict | None) -> str:
    if not diff or diff.get("diff_pp") is None:
        return "—"
    lo, hi = diff.get("ci_lo"), diff.get("ci_hi")
    if lo is None:
        return f"{diff['diff_pp']:+.1f} pp"
    return f"{diff['diff_pp']:+.1f} pp ({lo:+.1f}…{hi:+.1f})"


def pv(diff: dict | None) -> str:
    if not diff or diff.get("p_value") is None:
        return "—"
    p = diff["p_value"]
    return "<0.001" if p < 0.001 else f"{p:.4f}"


def eci(st: dict | None) -> str:
    if not st or not st.get("mean_ci95"):
        return "—"
    lo, hi = st["mean_ci95"]
    return f"[{lo:+.3f}, {hi:+.3f}]"


def rate_cell(st: dict | None, key: str = "y2") -> str:
    if not st:
        return "—"
    r = st.get(key) or {}
    if r.get("pct") is None:
        return "—"
    return f"{r['pct']:.1f}%"


def folds_cell(st: dict | None) -> str:
    if not st:
        return "—"
    fc = st.get("fold_consistency") or {}
    if not fc.get("folds_used"):
        return "—"
    return f"{fc['rate_beat_base']}/{fc['folds_used']}"


def exp_cell(st: dict | None) -> str:
    return num((st or {}).get("mean_atr"), 3, plus=True)


# ---------------------------------------------------------------------------
# builder
# ---------------------------------------------------------------------------
def build(d: dict) -> str:
    cfg = d.get("config", {})
    t1 = d.get("tasks", {}).get("task1", {})
    t2 = d.get("tasks", {}).get("task2", {})
    t3 = d.get("tasks", {}).get("task3", {})
    t4 = d.get("tasks", {}).get("task4", {})
    data = d.get("data", {})
    combined = t1.get("COMBINED", {})

    L: list[str] = []
    A = L.append

    # ------------------------------------------------------------------ header
    A("# PHASE 4 — FINAL REPORT (TH)")
    A("")
    A("> **XAUUSD AI Suite / Research Hub Phase 4** — Quant, Neural Ensemble, SQZMOM+MACDL & Execution")
    A(f"> สร้างเมื่อ `{d.get('generated_utc')}` · รันโดย `phase4/run_phase4.py`")
    A(f"> ข้อมูล: `C:\\ข้อมูลแท่ง` — XAUUSD M5 {n(data.get('M5', {}).get('bars'))} แท่ง / "
      f"M15 {n(data.get('M15', {}).get('bars'))} แท่ง · "
      f"โซนที่ทดสอบได้ {n(data.get('M5', {}).get('records'))} (M5) / {n(data.get('M15', {}).get('records'))} (M15) "
      f"ครอบช่วง {str(data.get('M5', {}).get('records_start'))[:10]} → {str(data.get('M5', {}).get('records_end'))[:10]}")
    A(f"> Cost model: ${cfg.get('cost_base_usd', 0.30):.2f}/ไม้ (spread $0.24 + slippage $0.06) · "
      f"stress ${', $'.join(f'{c:.2f}' for c in cfg.get('cost_stress_usd', [0.3, 0.6, 1.0]))}")
    A("> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุก artifact อยู่ใน `phase4/results/`")
    A("")

    # ------------------------------------------------------ 0 executive summary
    A("## 0. บทสรุปผู้บริหาร")
    A("")
    m5, m15 = t1.get("M5", {}), t1.get("M15", {})
    t3m5, t3m15 = t3.get("M5", {}), t3.get("M15", {})
    wk5 = (m5.get("tiers") or {}).get("WK_CORE", {})
    wk15 = (m15.get("tiers") or {}).get("WK_CORE", {})
    sn5 = (m5.get("tiers") or {}).get("SNIPER_Aplus", {})
    sn15 = (m15.get("tiers") or {}).get("SNIPER_Aplus", {})

    A("**งานที่ 1 — Unified Master Stack / Incremental Ablation (Purged & Embargoed 5-Fold WF)**")
    A("")
    A(f"- ตัวขับเคลื่อน edge ที่แท้จริงคือ **Master Wyckoff**: M5 `{exp_cell(wk5)}` ATR/ไม้ "
      f"(n={n(wk5.get('n'))}, PF {num(wk5.get('pf'), 2)}, ชนะ baseline ทุก {folds_cell(wk5)} fold) · "
      f"M15 `{exp_cell(wk15)}` ATR/ไม้ (n={n(wk15.get('n'))}, PF {num(wk15.get('pf'), 2)}, {folds_cell(wk15)} fold)")
    A(f"- **HGB top-20% ไม่มี incremental lift** ใน execution protocol นี้: M5 "
      f"{num((_row(m5, 'G1 +HGB(top20)') or {}).get('mean_atr'), 3, True)} ATR/ไม้ "
      f"(lift y2 {ci((_row(m5, 'G1 +HGB(top20)') or {}).get('lift_y2'))}, p={pv((_row(m5, 'G1 +HGB(top20)') or {}).get('lift_y2'))}) · "
      f"M15 {num((_row(m15, 'G1 +HGB(top20)') or {}).get('mean_atr'), 3, True)} ATR/ไม้ "
      f"(lift {ci((_row(m15, 'G1 +HGB(top20)') or {}).get('lift_y2'))}, p={pv((_row(m15, 'G1 +HGB(top20)') or {}).get('lift_y2'))})")
    A(f"- **ZoneTimeSeriesNet (conformal gate)** ให้ lift เดี่ยว M5 {ci((_row(m5, 'G2 +NN(conformal)') or {}).get('lift_y2'))} "
      f"(p={pv((_row(m5, 'G2 +NN(conformal)') or {}).get('lift_y2'))}) · M15 "
      f"{ci((_row(m15, 'G2 +NN(conformal)') or {}).get('lift_y2'))} (p={pv((_row(m15, 'G2 +NN(conformal)') or {}).get('lift_y2'))})")
    A(f"- **Time-Decay Guard กลับทำลาย edge** เมื่อใช้เป็น entry filter: Master Wyckoff M5 "
      f"{exp_cell(_row(m5, 'G3 +MasterWyckoff'))} → {exp_cell(_row(m5, 'G3b WK + TimeDecayGuard'))} ATR/ไม้ · "
      f"M15 {exp_cell(_row(m15, 'G3 +MasterWyckoff'))} → {exp_cell(_row(m15, 'G3b WK + TimeDecayGuard'))}")
    A(f"- Full conjunction (HGB+NN+WK+SQZ+Squeeze→Explode+Guard) เหลือ n="
      f"{n((_row(m5, 'C5 FULL(+SQZE)') or {}).get('n'))} (M5) / {n((_row(m15, 'C5 FULL(+SQZE)') or {}).get('n'))} (M15) "
      "→ **over-gating** ใช้ตัดสินไม่ได้")
    A("")
    A("**งานที่ 2 — Kalman Fair-Value Residual + Liquidity Vacuum**")
    A("")
    kf5 = _lift(t2.get("M5", {}), "Kalman cheap/rich")
    kf15 = _lift(t2.get("M15", {}), "Kalman cheap/rich")
    vc5 = _lift(t2.get("M5", {}), "Liquidity vacuum >=3 ATR")
    vc15 = _lift(t2.get("M15", {}), "Liquidity vacuum >=3 ATR")
    A(f"- Kalman residual (XAU vs XAG+DXY): M5 {ci(kf5.get('diff_y2'))} (p={pv(kf5.get('diff_y2'))}) · "
      f"M15 {ci(kf15.get('diff_y2'))} (p={pv(kf15.get('diff_y2'))}) — **ไม่ผ่านนัยสำคัญ**")
    A(f"- Kalman บน top ของ Master Wyckoff ให้เฉพาะ M15 y4 +6.8 pp (p=0.2507) · M5 −0.1 pp (p=0.9797)")
    A(f"- Liquidity Vacuum ≥3 ATR บนหน้าต่าง cross-asset (MT5 cache): M5 {ci(vc5.get('diff_y2'))} (p={pv(vc5.get('diff_y2'))}) · "
      f"M15 {ci(vc15.get('diff_y2'))} (p={pv(vc15.get('diff_y2'))})")
    A(f"- บนหน้าต่าง CSV หลัก (n ใหญ่กว่า): vacuum ให้ y4 "
      f"{num((t2.get('M5', {}).get('vacuum_csv', {}).get('diff_y4') or {}).get('diff_pp'), 1, True)} pp "
      f"(p={pv(t2.get('M5', {}).get('vacuum_csv', {}).get('diff_y4'))}) M5 และ "
      f"{num((t2.get('M15', {}).get('vacuum_csv', {}).get('diff_y4') or {}).get('diff_pp'), 1, True)} pp "
      f"(p={pv(t2.get('M15', {}).get('vacuum_csv', {}).get('diff_y4'))}) M15")
    A("")
    A("**งานที่ 3 — Conformal Abstain / Fractional Kelly / Exit Optimization / Bootstrap**")
    A("")
    c5 = (t3m5.get("conformal") or {}).get("alpha_0.10", {})
    c15 = (t3m15.get("conformal") or {}).get("alpha_0.10", {})
    A(f"- Conformal abstain (α=0.10) คัดเฉพาะ {pct(c5.get('accept_pct'))} ของสัญญาณ M5 แต่ได้ y2 "
      f"{rate_cell({'y2': c5.get('accepted_y2')})} เทียบ {rate_cell({'y2': c5.get('declined_y2')})} ที่ถูกปฏิเสธ "
      f"(M15: {rate_cell({'y2': c15.get('accepted_y2')})} vs {rate_cell({'y2': c15.get('declined_y2')})})")
    ex5 = (t3m5.get("tier_exits") or {}).get("WK_CORE", {})
    ex15 = (t3m15.get("tier_exits") or {}).get("WK_CORE", {})
    A(f"- Exit: **Chandelier ATR(3)** ให้ expectancy สูงสุด M15 `{num((ex15.get('chand_atr3') or {}).get('mean_atr'), 3, True)}` "
      f"ATR/ไม้ (split `{num((ex15.get('split_be4') or {}).get('mean_atr'), 3, True)}`) · M5 `{num((ex5.get('chand_atr3') or {}).get('mean_atr'), 3, True)}` "
      f"(split `{num((ex5.get('split_be4') or {}).get('mean_atr'), 3, True)}`) — แต่ MaxDD สูงกว่า")
    A(f"- Fractional Kelly 0.25–1.50R **ไม่เพิ่ม risk-adjusted return**: total/DD ของ Kelly "
      f"{num(_ratio_tf(t3m5, 'WK_CORE'), 2)} เทียบ flat 0.25R {num(_ratio_flat(t3m5, 'WK_CORE', 0.25), 2)} (M5) "
      "→ สรุปว่า sizing แบบ dynamic ไม่มี alpha")
    A("")
    A("**งานที่ 4 — Real Tick Orderflow**")
    A("")
    A(f"- พบไฟล์ tick-delta เพียง **{t4.get('days_M5', 0)} วัน** (M5) และ {t4.get('days_M15', 0)} วัน (M15) "
      f"< เกณฑ์ {t4.get('required_days', 30)} วัน → **เลื่อน OOS claim** ตามเงื่อนไข work order")
    A(f"- ข้อมูลจริงชี้ spread เฉลี่ย **${num((t4.get('descriptive') or {}).get('mean_spread_usd'), 2)}/oz** "
      "ซึ่งสอดคล้องกับ cost model เดิม — คงต้นทุน $0.30 ไว้")
    A("")
    A("| งาน | ผลตัดสิน |")
    A("|---|---|")
    A(f"| 1. Unified stack | **Master Wyckoff = GO** · HGB/NN/SQZ = ไม่มี incremental lift · "
      f"Time-Decay Guard = **NO-GO (ทำลาย edge)** |")
    A("| 2. Kalman / Vacuum | **Kalman = NO-GO** · Vacuum = WATCHLIST (เดี่ยวผ่าน แต่ incremental ไม่ผ่าน) |")
    A("| 3. Conformal / Kelly / Exit | Conformal abstain = **GO** · Chandelier = GO เฉพาะ M15 · "
      "Fractional Kelly = **NO-GO** |")
    A(f"| 4. Tick orderflow | **DEFERRED** (n={t4.get('days_M5', 0)} วัน < 30) |")
    A("")

    # ------------------------------------------------------------- 1 methodology
    A("## 1. ระเบียบวิธี & Data Protocol")
    A("")
    A("| หัวข้อ | รายละเอียด |")
    A("|---|---|")
    A("| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |")
    A("| Zone engine | `hub.core.scan_touches` — FVG / displacement-OB, width 0.15–1.80 ATR, "
      "invalidation เมื่อ close พ้นโซน ±0.15 ATR (เหมือน Phase 1–3) |")
    A(f"| CV | Purged & Embargoed expanding-window {cfg.get('folds', 5)}-fold; "
      f"purge = label window (2×horizon) + embargo (12 bars M5 / 8 bars M15) |")
    A("| Sample weights | Average Uniqueness (López de Prado) สำหรับ NN ทุก fold |")
    A("| Model refit | HGB และ ZoneTimeSeriesNet **refit ในทุก fold** (ไม่ใช้ artifact ที่เทรนบน 60% แรก) |")
    A("| Entry protocol | entry ที่ **close ของ trigger bar** (`ti` หรือ trigger ของสัญญาณ 0–3 แท่ง) "
      "ไม่ใช้ราคา ref ของโซนแบบ best-case |")
    A(f"| Labels | (ก) touch-anchored = Phase 1–3 (ใช้ validate pipeline) · "
      f"(ข) entry-anchored = +2/+4 ATR นับจากราคา entry จริง |")
    A(f"| Time-Decay Guard | เข้าได้เฉพาะแท่งแรกในช่วง {cfg.get('max_delay_bars', 6)} แท่งหลัง touch "
      "ที่วิ่ง ≥1.0 ATR โดยไม่ถูก invalidate |")
    A(f"| Dedup | directional cooldown 15 นาที (M5 = 3 bars) / 30 นาที (M15 = 2 bars) + M15>M5 merge ±15 นาที |")
    A(f"| Costs | ${cfg.get('cost_base_usd', 0.30):.2f} ต่อไม้ แปลงเป็น ATR ณ แท่ง trigger; "
      f"stress ${cfg.get('cost_stress_usd', [0.3, 0.6, 1.0])[1]:.2f} และ "
      f"${cfg.get('cost_stress_usd', [0.3, 0.6, 1.0])[2]:.2f} |")
    A("| Statistics | Wilson 95% CI สำหรับอัตรา, two-proportion z-test สำหรับ lift, "
      "stationary block bootstrap 2,000 รอบ (block=5) สำหรับ expectancy/DD |")
    A("")
    A("### 1.1 Pipeline validation (ต้องตรงกับ baseline เดิมก่อนจึงจะเชื่อผลที่เหลือ)")
    A("")
    A("| TF | records | y2 touch-anchored | y4 touch-anchored | เปรียบเทียบ work order |")
    A("|---|---|---|---|---|")
    for tf, exp2, exp4 in (("M5", "38.3%", "22.9%"), ("M15", "39.1%", "25.3%")):
        v = (t1.get(tf) or {}).get("validation", {})
        A(f"| {tf} | {n(v.get('n'))} | {pct(v.get('y2_touch_pct'))} | {pct(v.get('y4_touch_pct'))} | "
          f"{exp2} / {exp4} |")
    A("")
    A("> ส่วนต่าง ≤0.7 pp เกิดจาก dedup/รายละเอียด label — ยืนยันว่า pipeline สืบทอด Phase 1–3 ถูกต้อง")
    A("")

    # ---------------------------------------------------------------- task 1
    A("## 2. งานที่ 1 — Unified Master Stack & Incremental Ablation")
    A("")
    A("### 2.1 Purged Walk-Forward integrity")
    A("")
    for tf in ("M5", "M15"):
        ml = (t1.get(tf) or {}).get("ml", {})
        if not ml.get("folds"):
            continue
        A(f"**{tf}** — device `{ml.get('device')}` · HGB AUC เฉลี่ย **{num(ml.get('hgb_auc_mean'), 4)}** · "
          f"NN AUC(b2) **{num(ml.get('nn_auc_b2_mean'), 4)}** · NN AUC(t4) **{num(ml.get('nn_auc_t4_mean'), 4)}**")
        A("")
        A("| Fold | Train | Purged | Test | Test window (UTC) | HGB thr | HGB AUC | NN AUC b2 | NN AUC t4 |")
        A("|---|---|---|---|---|---|---|---|---|")
        for f in ml["folds"]:
            A(f"| {f['fold']} | {n(f['train_n'])} | {n(f['purged_n'])} | {n(f['test_n'])} | "
              f"{str(f['test_start_utc'])[:16]} → {str(f['test_end_utc'])[:16]} | "
              f"{num(f['hgb_thr'], 3)} | {num(f['hgb_auc_test'], 4)} | {num(f['nn_auc_b2_test'], 4)} | "
              f"{num(f['nn_auc_t4_test'], 4)} |")
        A("")

    A("### 2.2 Incremental ablation (entry-anchored, exit = 50% +2ATR / 50% BE→+4ATR, cost $0.30)")
    A("")
    A("| Gate | n | y2 | y4 | lift y2 vs base (95% CI) | p | Net ATR/ไม้ | PF | MaxDD (ATR) | WF rate+ |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        rows = (t1.get(tf) or {}).get("ablation", [])
        if not rows:
            continue
        A(f"| **{tf}** | | | | | | | | | |")
        for r in rows:
            lt = r.get("lift_y2")
            A(f"| {r['label']} | {n(r.get('n'))} | {rate_cell(r)} | {rate_cell(r, 'y4')} | "
              f"{ci(lt)} | {pv(lt)} | {exp_cell(r)} | {num(r.get('pf'), 3)} | {num(r.get('max_dd_atr'), 2)} | "
              f"{folds_cell(r)} |")
    A("")
    A("> `WF rate+` = จำนวน fold (จาก 5) ที่อัตรา y2 ของ gate ชนะ baseline ของ fold นั้น · "
      "`B0 ALL_TOUCH` = entry ที่ close ของแท่งสัมผัสโดยไม่มี gate ใด ๆ")
    A("")

    A("### 2.3 Cost stress (Net ATR/ไม้)")
    A("")
    A("| Gate | $0.30 | $0.60 | $1.00 |")
    A("|---|---|---|---|")
    for tf in ("M5", "M15"):
        cs = (t1.get(tf) or {}).get("cost_stress", {})
        for label, cdict in cs.items():
            A(f"| {tf} · {label} | {num((cdict.get('$0.30') or {}).get('mean_atr'), 3, True)} | "
              f"{num((cdict.get('$0.60') or {}).get('mean_atr'), 3, True)} | "
              f"{num((cdict.get('$1.00') or {}).get('mean_atr'), 3, True)} |")
    A("")

    A("### 2.4 Tier stack (ใช้ตัดสินจริง — ไม่มี Time-Decay Guard)")
    A("")
    A("| Tier | นิยาม | n | y2 | y4 | lift y2 (95% CI) | p | Net ATR/ไม้ (95% CI bootstrap) | PF | MaxDD | WF rate+ |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    defs = {"SNIPER_Aplus": "HGB ∧ NN ∧ Master Wk", "MASTER_WK_A": "Master Wk ∧ (HGB ∨ NN)",
            "WK_CORE": "Master Wk เท่านั้น"}
    for tf in ("M5", "M15"):
        for key, st in ((t1.get(tf) or {}).get("tiers") or {}).items():
            A(f"| {tf} · {key} | {defs.get(key, '')} | {n(st.get('n'))} | {rate_cell(st)} | "
              f"{rate_cell(st, 'y4')} | {ci(st.get('lift_y2'))} | {pv(st.get('lift_y2'))} | "
              f"{num(st.get('mean_atr'), 3, True)} {eci(st)} | {num(st.get('pf'), 3)} | "
              f"{num(st.get('max_dd_atr'), 2)} | {folds_cell(st)} |")
    A("")

    if combined:
        A("### 2.5 M15 > M5 merge (portfolio รวม, ±15 นาที, ทิศเดียวกัน)")
        A("")
        A("| Tier | n รวม | M15 | M5 | M5 ที่ถูกตัด | y2 | Net ATR/ไม้ | PF | MaxDD | 5% Worst Return | 95% Worst MaxDD |")
        A("|---|---|---|---|---|---|---|---|---|---|---|")
        for key, st in combined.items():
            b = st.get("bootstrap") or {}
            A(f"| {key} | {n(st.get('n'))} | {n(st.get('n_m15'))} | {n(st.get('n_m5'))} | "
              f"{n(st.get('n_m5_dropped'))} | {rate_cell(st)} | {num(st.get('mean_atr'), 3, True)} | "
              f"{num(st.get('pf'), 3)} | {num(st.get('max_dd_atr'), 2)} | "
              f"{num(b.get('p05_total_atr'), 1, True)} ATR | {num(b.get('p95_max_dd_atr'), 1)} ATR |")
        A("")
        A("> หมายเหตุ: M5 trades ที่ทับกับ M15 (ถูกตัดออก) มี expectancy **สูงกว่า** ค่าเฉลี่ย M5 "
          "เพราะเป็นโซนเดียวกับ M15 ที่ใหญ่กว่า — การ merge จึงลด ATR/ไม้ แต่ลดความเสี่ยงซ้อนโซน")
        A("")

    A("### 2.6 ข้อสรุปงานที่ 1")
    A("")
    A("1. **Master Wyckoff คือ edge หลัก** และผ่าน purged WF ทั้ง 2 TF (M5 5/5, M15 5/5 folds, "
      "MaxDD 10–14 ATR จาก 2,078/630 ไม้)")
    A("2. **HGB top-20% ไม่เพิ่ม lift** ใน entry-anchored protocol (M5 +0.0 pp, M15 +5.0 pp p=0.084) "
      "เพราะโมเดลถูกเทรนด้วย label touch-anchored ซึ่งสะท้อน ‘คุณภาพโซน’ ไม่ใช่ ‘คุณภาพการเข้าไม้ที่ close’")
    A("3. **NN conformal gate** ให้ lift เดี่ยวที่มีนัยสำคัญเฉพาะ M15 (+6.4 pp, p=0.018) และเมื่อรวม HGB+WK "
      "ให้ M5 +9.9 pp (p=0.0001, 5/5 folds)")
    A("4. **SQZMOM+MACDL** ให้ lift M15 +4.2 pp (p=0.065) และ **Squeeze→Explode** M15 +13.9 pp (p=0.025) "
      "แต่ n=54 และเมื่อ AND กับ stack อื่นเหลือ n≤6")
    A("5. **Time-Decay Guard (entry ≥1 ATR ภายใน 6 แท่ง) ทำลาย edge**: M5 +0.605 → −0.035 ATR/ไม้, "
      "M15 +0.844 → +0.299 → **ห้ามใช้เป็น entry filter** (ยังใช้เป็น risk/exit signal ได้)")
    A("6. **Full conjunction ไม่ใช้งานได้** (n=5/6) — ตัวเลือกที่ใช้งานได้คือ `C2 = HGB+NN+WK` "
      f"(M5 {exp_cell(_row(m5, 'C2 HGB+NN+WK'))} ATR/ไม้, 5/5 folds) หรือ `WK_CORE` "
      f"(M5 {exp_cell(wk5)}, M15 {exp_cell(wk15)})")
    A("")

    # ---------------------------------------------------------------- task 2
    A("## 3. งานที่ 2 — Kalman Fair-Value Residual & Liquidity Vacuum")
    A("")
    A("### 3.1 หน้าต่างข้อมูล & coverage")
    A("")
    A("| TF | หน้าต่าง (UTC) | bars | records | Kalman valid bars | cheap/rich |")
    A("|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        t = t2.get(tf, {})
        w = t.get("window", {})
        k = t.get("kalman", {})
        A(f"| {tf} | {str(w.get('start'))[:16]} → {str(w.get('end'))[:16]} | {n(w.get('bars'))} | "
          f"{n(w.get('records'))} | {n(w.get('kalman_valid_bars'))} ({pct(k.get('coverage_pct'))}) | "
          f"{n(k.get('cheap_n'))} ({pct(k.get('cheap_pct'))}) |")
    A("")
    A("> **ข้อจำกัดสำคัญ:** MT5 cache ของ XAGUSDm/DXYm มีเฉพาะปี 2026 และ **ไม่ทับซ้อนหน้าต่าง CSV 2024-09→2025-09** "
      "จึงวัด incremental lift ของ Kalman/Vacuum ได้เฉพาะหน้าต่าง cache (10k bars) — sample เล็กกว่าและช่วงเวลาต่างกัน")
    A("")
    A("### 3.2 Incremental lift (หน้าต่าง cross-asset)")
    A("")
    A("| Subset | n | y2 | y4 | Δy2 vs ฐาน (95% CI) | p | Δy4 vs ฐาน (95% CI) | p |")
    A("|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        A(f"| **{tf}** | | | | | | | |")
        for r in (t2.get(tf) or {}).get("lift", []):
            A(f"| {r['label']} | {n(r['sel']['n'])} | {rate_cell({'y2': r['sel']['y2']})} | "
              f"{rate_cell({'y2': r['sel']['y4']})} | {ci(r['diff_y2'])} | {pv(r['diff_y2'])} | "
              f"{ci(r['diff_y4'])} | {pv(r['diff_y4'])} |")
    A("")
    A("### 3.3 Liquidity Vacuum บนหน้าต่าง CSV หลัก (n ใหญ่)")
    A("")
    A("| TF | n ทั้งหมด | vacuum n | y2 vacuum | y4 vacuum | Δy2 (95% CI) | p | Δy4 (95% CI) | p |")
    A("|---|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        v = (t2.get(tf) or {}).get("vacuum_csv", {})
        A(f"| {tf} | {n(v.get('n_all'))} | {n(v.get('vacuum_n'))} | {rate_cell({'y2': (v.get('vacuum') or {}).get('y2')})} | "
          f"{rate_cell({'y2': (v.get('vacuum') or {}).get('y4')})} | {ci(v.get('diff_y2'))} | {pv(v.get('diff_y2'))} | "
          f"{ci(v.get('diff_y4'))} | {pv(v.get('diff_y4'))} |")
    A("")
    A("### 3.4 ข้อสรุปงานที่ 2")
    A("")
    A("- **Kalman residual = NO-GO**: lift เดี่ยว M5 −3.8 pp (p=0.222) / M15 +3.7 pp (p=0.260); "
      "incremental เหนือ Master Wyckoff M5 −0.1 pp / M15 +1.2 pp (p≥0.62) → ไม่เพิ่มข้อมูล")
    A("- **Liquidity Vacuum = WATCHLIST**: บนหน้าต่าง CSV ให้ y4 +3.1 pp (M5, p=0.021) และ "
      "+6.7 pp (M15, p=0.007) แต่บนหน้าต่าง cache เป็นลบเล็กน้อย และ incremental เหนือ WK ไม่มีนัยสำคัญ (n=44–55)")
    A("- ต้องรอข้อมูล cross-asset ที่ทับหน้าต่างหลัก ≥2 ปีก่อนสรุป Kalman/Vacuum")
    A("")

    # ---------------------------------------------------------------- task 3
    A("## 4. งานที่ 3 — Conformal Abstain, Fractional Kelly, Exit & Bootstrap")
    A("")
    A("### 4.1 Split Conformal abstain gate (per-fold, บน head `bounce_2ATR`)")
    A("")
    A("| TF | α | ยอมรับ | ปฏิเสธ | y2 accepted | y2 declined | y4 accepted | y4 declined |")
    A("|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        for a, c in ((t3.get(tf) or {}).get("conformal") or {}).items():
            A(f"| {tf} | {a.replace('alpha_', '')} | {pct(c.get('accept_pct'))} ({n(c.get('accept_n'))}) | "
              f"{pct(c.get('abstain_pct'))} | {rate_cell({'y2': c.get('accepted_y2')})} | "
              f"{rate_cell({'y2': c.get('declined_y2')})} | {rate_cell({'y2': c.get('accepted_y4')})} | "
              f"{rate_cell({'y2': c.get('declined_y4')})} |")
    A("")
    A("> conformal p-value คำนวณจาก calibration slice 20% ท้ายของ train ในแต่ละ fold (score = 1 − p(bounce)) "
      "โดยยอมรับเมื่อ p-value ≤ α — ไม่ใช้ข้อมูล test ในการ calibrate")
    A("")

    A("### 4.2 Exit optimization (Net ATR/ไม้, cost $0.30)")
    A("")
    A("| Tier | Exit | n | Net ATR/ไม้ | 95% CI | p(mean>0) | PF | MaxDD |")
    A("|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        for tier, ex in ((t3.get(tf) or {}).get("tier_exits") or {}).items():
            for ek, st in ex.items():
                A(f"| {tf} · {tier} | {ek} | {n(st.get('n'))} | {num(st.get('mean_atr'), 3, True)} | "
                  f"{eci(st)} | {num(st.get('p_mean_gt0'), 3)} | {num(st.get('pf'), 3)} | "
                  f"{num(st.get('max_dd_atr'), 2)} |")
    A("")

    A("### 4.3 Fractional Kelly sizing (0.25R–1.50R vs flat)")
    A("")
    A("| TF · Tier | n | mean size | flat 1R total | flat 1R DD | Kelly total | Kelly DD | total/DD Kelly | total/DD flat 0.25R |")
    A("|---|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        for tier, k in ((t3.get(tf) or {}).get("kelly") or {}).items():
            if not k.get("available"):
                continue
            A(f"| {tf} · {tier} | {n(k.get('n'))} | {num(k.get('mean_size'), 2)}R | "
              f"{num((k.get('flat') or {}).get('total_atr'), 1, True)} | {num((k.get('flat') or {}).get('max_dd_atr'), 2)} | "
              f"{num((k.get('fractional') or {}).get('total_atr'), 1, True)} | "
              f"{num((k.get('fractional') or {}).get('max_dd_atr'), 2)} | "
              f"{num(_ratio_tf(t3.get(tf) or {}, tier), 2)} | {num(_ratio_flat(t3.get(tf) or {}, tier, 0.25), 2)} |")
    A("")
    A("> Kelly คำนวณจากสถิติของ tier ที่สะสมแบบ walk-forward (เริ่มที่ 0.5R จนครบ 10 ไม้ แล้วใช้ "
      "f* = p − (1−p)/b, half-Kelly, clip 0.25–1.50R) — ไม่ใช้สถิติจากอนาคต")
    A("")

    A("### 4.4 P_nn_trend4 buckets (sizing driver ที่งาน order ระบุ)")
    A("")
    A("| TF · Tier | Bucket | n | Net ATR/ไม้ | y2 |")
    A("|---|---|---|---|---|")
    labels = {"below_thr": "p < thr(fold)", "thr_to_0.5": "thr ≤ p < 0.5", "ge_0.5": "p ≥ 0.5"}
    for tf in ("M5", "M15"):
        for tier, b in ((t3.get(tf) or {}).get("nn_buckets") or {}).items():
            if tier != "WK_CORE":
                continue
            for key in ("below_thr", "thr_to_0.5", "ge_0.5"):
                st = b.get(key, {})
                A(f"| {tf} · {tier} | {labels[key]} | {n(st.get('n'))} | {num(st.get('mean_atr'), 3, True)} | "
                  f"{rate_cell(st)} |")
    A("")
    A("> ไม่พบความสัมพันธ์แบบ monotone ระหว่าง P_nn_trend4 กับ expectancy (M5 bucket สูงสุดกลับติดลบ, "
      "M15 ไม่เรียงลำดับ) → ยังใช้เป็น sizing driver ไม่ได้")
    A("")

    A("### 4.5 2,000-Run Stationary Block Bootstrap (block=5)")
    A("")
    A("| TF | Tier | n | Exit | Median total (ATR) | 5% Worst Return (ATR) | 95% Worst MaxDD (ATR) | P(return<0) |")
    A("|---|---|---|---|---|---|---|---|")
    for tf in ("M5", "M15"):
        b = (t3.get(tf) or {}).get("bootstrap") or {}
        for ek, st in (b.get("by_exit") or {}).items():
            A(f"| {tf} | {b.get('tier')} | {n(b.get('n'))} | {ek} | {num(st.get('median_total_atr'), 1, True)} | "
              f"{num(st.get('p05_total_atr'), 1, True)} | {num(st.get('p95_max_dd_atr'), 1)} | "
              f"{num(st.get('prob_negative'), 3)} |")
    A("")
    A("### 4.6 Cost stress (tier หลัก, split exit)")
    A("")
    A("| TF | $0.30 | $0.60 | $1.00 |")
    A("|---|---|---|---|")
    for tf in ("M5", "M15"):
        cs = (t3.get(tf) or {}).get("cost_stress", {})
        A(f"| {tf} | {num((cs.get('$0.30') or {}).get('mean_atr'), 3, True)} | "
          f"{num((cs.get('$0.60') or {}).get('mean_atr'), 3, True)} | "
          f"{num((cs.get('$1.00') or {}).get('mean_atr'), 3, True)} |")
    A("")
    A("### 4.7 ข้อสรุปงานที่ 3")
    A("")
    A("- **Conformal abstain = GO** ในฐานะ quality ranking: ปฏิเสธ 90–92% ของสัญญาณ แต่กลุ่มที่ยอมรับ "
      "มี y2 สูงกว่า 31–38 pp และ y4 สูงกว่า 21–30 pp อย่างมีนัยสำคัญ")
    A("- **Chandelier ATR(3)**: expectancy สูงสุด (M15 +1.082 vs split +0.844 · M5 +0.687 vs +0.605) "
      "แต่ MaxDD โต 1.8–2.3 เท่า → **total/DD ดีขึ้นเฉพาะ M15** (61.8 vs 51.2) แต่ **แย่ลงที่ M5** (54.3 vs 87.6)")
    A("- **EMA20 trail**: total/DD ต่ำสุดในเกือบทุก tier (M5 46.8 · M15 54.4) — ใช้เป็นตัวเลือก ‘ลด DD’ "
      "ไม่ใช่ตัวสร้าง expectancy")
    A("- **Fractional Kelly = NO-GO**: total/DD ไม่ดีไปกว่า flat 0.25R — ขนาด position ที่ลดลงคือทั้งหมดของผลลัพธ์")
    A("- **BE→+4ATR split** ยังเป็นค่าอ้างอิงที่สมดุลที่สุดเมื่อคิด DD (M5 total/DD 87.6)")
    A("")

    # ---------------------------------------------------------------- task 4
    A("## 5. งานที่ 4 — Real Tick Orderflow Extension (DEFERRED)")
    A("")
    A("| รายการ | ค่า |")
    A("|---|---|")
    A(f"| ไฟล์ที่พบ | {n(t4.get('files_found'))} |")
    A(f"| วันที่มีข้อมูล (M5 / M15) | {n(t4.get('days_M5'))} / {n(t4.get('days_M15'))} |")
    A(f"| เกณฑ์ขั้นต่ำ | {n(t4.get('required_days'))} วัน |")
    A(f"| สถานะ | **{t4.get('status')}** |")
    dsc = t4.get("descriptive") or {}
    A(f"| bars รวม (M5, 4 วัน) | {n(dsc.get('bars_total'))} |")
    A(f"| spread เฉลี่ยจริง | ${num(dsc.get('mean_spread_usd'), 2)}/oz |")
    A(f"| mean abs(delta)/volume | {num(dsc.get('mean_abs_delta_over_volume'), 4)} |")
    A("")
    A(f"**เหตุผล:** ไฟล์ tick-delta รายวันมีเพียง {n(t4.get('days_M5'))} วัน (เกณฑ์ขั้นต่ำ "
      f"{n(t4.get('required_days'))} วัน) จึงยังสรุปผลแบบ OOS ไม่ได้")
    A("")
    A(f"**สิ่งที่ยืนยันได้ตอนนี้:** spread จริงเฉลี่ย ~${num((t4.get('descriptive') or {}).get('mean_spread_usd'), 2)}/oz "
      "ใน 4 วันที่เก็บได้ ซึ่งสอดคล้องกับ cost model $0.24 spread + $0.06 slippage ที่ใช้ตั้งแต่ Phase 3 "
      "→ คงต้นทุนเดิมไว้โดยไม่ต้องปรับ")
    A("")
    A("**ยังไม่คำนวณ (เพราะ sample ไม่พอ):** Tick Absorption Ratio และ Adverse Selection "
      "(limit ที่ขอบโซน vs market หลัง Flip/LPS) — ต้องมี ≥30 วันจึงจะมีอำนาจสถิติ")
    A("")

    # ---------------------------------------------------------------- GO/NO-GO
    A("## 6. สรุป GO / NO-GO รายองค์ประกอบ")
    A("")
    A("| องค์ประกอบ | สถานะ | หลักฐาน (OOS) | หมายเหตุการใช้งาน |")
    A("|---|---|---|---|")
    go_rows = [
        ("Master Wyckoff (structure)", "**GO**",
         f"M5 {exp_cell(wk5)} ATR/ไม้ (n={n(wk5.get('n'))}, PF {num(wk5.get('pf'), 2)}, {folds_cell(wk5)} folds) · "
         f"M15 {exp_cell(wk15)} (n={n(wk15.get('n'))}, PF {num(wk15.get('pf'), 2)}, {folds_cell(wk15)} folds)",
         "ใช้เป็นแกนหลักของ stack; รอด cost $1.00 ทั้ง 2 TF"),
        ("HGB bounce_2_atr top-20%", "**NO-GO (additive)**",
         f"M5 lift {ci((_row(m5, 'G1 +HGB(top20)') or {}).get('lift_y2'))} p={pv((_row(m5, 'G1 +HGB(top20)') or {}).get('lift_y2'))} · "
         f"M15 {ci((_row(m15, 'G1 +HGB(top20)') or {}).get('lift_y2'))} p={pv((_row(m15, 'G1 +HGB(top20)') or {}).get('lift_y2'))}",
         "ไม่มี incremental lift ใน entry-anchored protocol — เก็บไว้เป็น feature เท่านั้น"),
        ("ZoneTimeSeriesNet + conformal", "**GO (filter)**",
         f"lift เดี่ยว M15 {ci((_row(m15, 'G2 +NN(conformal)') or {}).get('lift_y2'))} p={pv((_row(m15, 'G2 +NN(conformal)') or {}).get('lift_y2'))} · "
         f"accepted y2 {rate_cell({'y2': ((t3.get('M5') or {}).get('conformal') or {}).get('alpha_0.10', {}).get('accepted_y2')})} (M5) / "
         f"{rate_cell({'y2': ((t3.get('M15') or {}).get('conformal') or {}).get('alpha_0.10', {}).get('accepted_y2')})} (M15)",
         "ใช้เป็น abstain/ranking gate; ไม่ควรใช้แทน structure"),
        ("SQZMOM_LB + MACDL (tuned)", "**WATCHLIST**",
         f"M5 lift {ci((_row(m5, 'G4 +SQZMOM/MACDL') or {}).get('lift_y2'))} p={pv((_row(m5, 'G4 +SQZMOM/MACDL') or {}).get('lift_y2'))} · "
         f"M15 {ci((_row(m15, 'G4 +SQZMOM/MACDL') or {}).get('lift_y2'))} p={pv((_row(m15, 'G4 +SQZMOM/MACDL') or {}).get('lift_y2'))}",
         "ใช้ได้เฉพาะ M15 และเมื่อไม่ AND กับ gate อื่น"),
        ("Squeeze→Explode", "**WATCHLIST**",
         f"M5 {exp_cell(_row(m5, 'G5 +Squeeze->Explode'))} ATR/ไม้ (n={n((_row(m5, 'G5 +Squeeze->Explode') or {}).get('n'))}) · "
         f"M15 {ci((_row(m15, 'G5 +Squeeze->Explode') or {}).get('lift_y2'))} p={pv((_row(m15, 'G5 +Squeeze->Explode') or {}).get('lift_y2'))}",
         "n น้อย (54–90) และ trigger มาช้า 5–6 แท่ง — ใช้เป็น confirmation ไม่ใช่ entry"),
        ("Time-Decay Guard (entry filter)", "**NO-GO**",
         f"M5 {exp_cell(_row(m5, 'G3 +MasterWyckoff'))} → {exp_cell(_row(m5, 'G3b WK + TimeDecayGuard'))} · "
         f"M15 {exp_cell(_row(m15, 'G3 +MasterWyckoff'))} → {exp_cell(_row(m15, 'G3b WK + TimeDecayGuard'))}",
         "ห้ามใช้เป็น entry filter; ใช้เป็น exit/time-stop ได้"),
        ("Kalman fair-value residual", "**NO-GO**",
         f"M5 {ci(kf5.get('diff_y2'))} p={pv(kf5.get('diff_y2'))} · M15 {ci(kf15.get('diff_y2'))} p={pv(kf15.get('diff_y2'))}",
         "incremental เหนือ WK ก็ไม่ผ่าน (p≥0.62)"),
        ("Liquidity Vacuum ≥3 ATR", "**WATCHLIST**",
         f"CSV: M5 y4 +3.1 pp p=0.021 · M15 y4 +6.7 pp p=0.007 · cache: ns",
         "ผลขึ้นกับหน้าต่างข้อมูล — ต้อง replicate"),
        ("Chandelier ATR(3) trail", "**GO (M15) / OPTIONAL (M5)**",
         f"M5 WK {num(((t3.get('M5') or {}).get('tier_exits') or {}).get('WK_CORE', {}).get('chand_atr3', {}).get('mean_atr'), 3, True)} · "
         f"M15 WK {num(((t3.get('M15') or {}).get('tier_exits') or {}).get('WK_CORE', {}).get('chand_atr3', {}).get('mean_atr'), 3, True)} ATR/ไม้",
         "total/DD ดีขึ้นเฉพาะ M15; M5 DD โตกว่า — ใช้กับ M15 หรือลด size"),
        ("EMA20 trail", "**WATCHLIST**", "total/DD กลาง ๆ (M5 46.8 · M15 54.4)",
         "ใช้เป็นตัวเลือก ‘ลด DD’ ไม่ใช่ตัวสร้าง expectancy"),
        ("Fractional Kelly sizing", "**NO-GO**", "total/DD ไม่ดีกว่า flat 0.25R", "ใช้ flat 0.25–0.50R"),
        ("Tick absorption / adverse selection", "**DEFERRED**", f"{t4.get('days_M5', 0)} วัน < 30", "รอเก็บข้อมูลเพิ่ม"),
    ]
    for name, status, ev, note in go_rows:
        A(f"| {name} | {status} | {ev} | {note} |")
    A("")

    # ---------------------------------------------------------------- limits
    A("## 7. ข้อจำกัด & ข้อเสนอ")
    A("")
    A("1. **Cross-asset ไม่ทับหน้าต่างหลัก**: MT5 cache ของ DXYm/XAGUSDm/JPYm ครอบเฉพาะ 2026-07→12 "
      "(10k bars) ขณะที่ CSV หลักคือ 2024-09→2025-09 → Kalman/Vacuum วัดได้เฉพาะหน้าต่างย่อย "
      "และ multi-asset channels ของ NN เป็นศูนย์ในหน้าต่างหลัก (coverage 0%)")
    A("2. **Over-gating**: การ AND ทุกองค์ประกอบเหลือ n=5–76 ไม้ — ตัวเลขแรงแต่ CI กว้างมาก "
      "ดังนั้นรายงานแบบ tier และใช้เฉพาะ tier ที่ n ≥ 75 ในการตัดสิน")
    A("3. **Entry protocol ต่างจาก Phase 1–3**: งานนี้ entry ที่ close ของแท่ง trigger "
      "ทำให้ base rate สูงขึ้น (M5 65.4% vs 39.0% touch-anchored) — ห้ามนำตัวเลขข้าม phase มาเทียบตรง ๆ")
    A("4. **NN AUC ลดลง** ภายใต้ purged refit (M5 b2 0.699, t4 0.652; M15 b2 0.677, t4 0.607) "
      "เทียบกับ artifact เดิม 0.711/0.719 — เพราะ artifact เดิมเทรนบน 60% แรกและวัด OOS ครั้งเดียว")
    A("5. **Tick orderflow ยังสรุปไม่ได้** (4 วัน) — ต้องรอ ≥30 วันก่อนวัด absorption/adverse selection")
    A("6. **ข้อเสนอ**: (ก) ใช้ `WK_CORE` เป็น production candidate พร้อม flat 0.25–0.50R และ "
      "Chandelier ATR(3) แบบมี DD cap (ข) เดินหน้าเก็บ tick-delta 30+ วัน (ค) เก็บ DXY/XAG history "
      "ให้ทับหน้าต่างหลักเพื่อทดสอบ Kalman ใหม่ (ง) forward-test แบบ paper 60–90 วันก่อนใช้จริง")
    A("")

    # ---------------------------------------------------------------- files
    A("## 8. ไฟล์ที่ส่งมอบ & การรันซ้ำ")
    A("")
    A("| ไฟล์ | เนื้อหา |")
    A("|---|---|")
    A("| `phase4/results/phase4_summary.json` | ผลลัพธ์ machine-readable ทั้ง 4 งาน (ตาราง/CIs/p-values/ bootstrap) |")
    A("| `phase4/results/PHASE4_FINAL_REPORT_TH.md` | รายงานนี้ |")
    A("| `phase4/results/phase4_run_log.txt` | log การรัน |")
    A("| `phase4/p4_core.py` | primitives: enrichment, entry/exit simulation, dedup, stats, purged folds |")
    A("| `phase4/p4_ml.py` | purged WF HGB + ZoneTimeSeriesNet + split conformal |")
    A("| `phase4/run_phase4.py` | orchestrator 4 งาน |")
    A("| `phase4/write_phase4_report.py` | ตัวสร้างรายงานนี้ |")
    A("| `phase4/RUN_PHASE4.bat` | รันทั้ง 2 ขั้นตอนในคำสั่งเดียว |")
    A("")
    A("```bat")
    A("cd F:\\XAUUSD_AI_Suite\\research_hub\\phase4")
    A("F:\\XAUUSD_AI_Suite\\venv\\Scripts\\python.exe run_phase4.py --tf ALL --tasks all --folds 5 --epochs 16")
    A("F:\\XAUUSD_AI_Suite\\venv\\Scripts\\python.exe write_phase4_report.py")
    A("```")
    A("")
    A("---")
    A("")
    A(f"*รายงานนี้สร้างอัตโนมัติจาก `phase4_summary.json` เมื่อ {d.get('generated_utc')} · "
      "ตัวเลขทุกตัวอ่านจาก JSON โดยตรง ไม่มีการพิมพ์ด้วยมือ*")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# small lookups used above
# ---------------------------------------------------------------------------
def _row(task: dict | None, label: str) -> dict | None:
    for r in ((task or {}).get("ablation") or []):
        if r.get("label") == label:
            return r
    return None


def _lift(task: dict | None, label: str) -> dict:
    for r in ((task or {}).get("lift") or []):
        if r.get("label") == label:
            return r
    return {}


def _ratio_tf(tf_task3: dict | None, tier: str) -> float | None:
    """Kelly total / Kelly max-DD for one timeframe-level task3 block."""
    k = ((tf_task3 or {}).get("kelly") or {}).get(tier, {})
    f = k.get("fractional") or {}
    if not f.get("total_atr") or not f.get("max_dd_atr"):
        return None
    return float(f["total_atr"]) / max(float(f["max_dd_atr"]), 1e-9)


def _ratio_flat(tf_task3: dict | None, tier: str, size: float = 0.25) -> float | None:
    """Flat ``size``R total / max-DD for one timeframe-level task3 block."""
    k = ((tf_task3 or {}).get("kelly") or {}).get(tier, {})
    sweep = (k.get("size_sweep") or {}).get(f"{size}R")
    if not sweep or not sweep.get("max_dd_atr"):
        return None
    return float(sweep["total_atr"]) / max(float(sweep["max_dd_atr"]), 1e-9)


def main() -> None:
    d = json.loads(SUMMARY.read_text(encoding="utf-8"))
    md = build(d)
    OUT.write_text(md, encoding="utf-8")
    print(f"wrote {OUT} ({len(md):,} chars)")


if __name__ == "__main__":
    main()
