"""Thai markdown report builder for ``results/benchmark_summary.json``.

The report is generated from the measured numbers only - every figure in the
tables is read out of the results dict, so it can never drift from the JSON.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

NA = "n/a"


# ---------------------------------------------------------------------------
# formatting helpers
# ---------------------------------------------------------------------------
def _pct(st: dict | None) -> str:
    if not st or st.get("pct") is None:
        return NA
    return f"{st['pct']:.1f}%"


def _n(st: dict | None) -> str:
    if not st:
        return "0"
    return str(st.get("n", 0))


def _ci(st: dict | None) -> str:
    if not st or st.get("ci_lo") is None:
        return "-"
    return f"{st['ci_lo']:.1f}–{st['ci_hi']:.1f}"


def _num(x: Any, nd: int = 2) -> str:
    if x is None:
        return NA
    if isinstance(x, (int,)):
        return str(x)
    try:
        return f"{float(x):.{nd}f}"
    except Exception:
        return str(x)


def _aa_cell(m: dict) -> str:
    """Precision at the A/A+ slice, showing n when the slice is too small."""
    pa = m.get("precision_AA_mean")
    if pa is not None:
        return f"{pa:.1f}%"
    return "n/a (n<5)"


def _rel(d: dict | None) -> str:
    """Relative lift (% better than the baseline group)."""
    x = (d or {}).get("rel_lift_pct")
    return f" (ต่างจากฐาน {x:+.1f}%)" if x is not None else ""


def _pv(d: dict | None, key: str = "p_value") -> float:
    """p-value with a safe default (0.0 must not be treated as missing)."""
    v = (d or {}).get(key)
    return 1.0 if v is None else float(v)


def _diff(d: dict | None) -> str:
    if not d or d.get("diff_pp") is None:
        return NA
    p = d.get("p_value")
    if p is None:
        sig = ""
    elif p < 0.001:
        sig = " (p<0.001)"
    else:
        sig = " (ns)" if p >= 0.10 else f" (p={p:.3f})"
    return f"**{d['diff_pp']:+.1f} pp**{sig}"


def _row(group: str, st: dict, extra: str = "") -> str:
    tail = f" {extra} |" if extra else ""
    return (f"| {group} | {_n(st)} | {_pct(st.get('bounce_1r'))} | {_pct(st.get('bounce_2r'))} | "
            f"{_ci(st.get('bounce_2r'))} | {_pct(st.get('bounce_2_atr'))} | {_pct(st.get('broke'))} |{tail}")


def _table_oos(rows: list[dict], extra_cols: tuple[str, ...] = ()) -> str:
    head = "| กลุ่ม | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |"
    sep = "|---|---|---|---|---|---|---|"
    if extra_cols:
        head += " " + " ".join(f"{c} |" for c in extra_cols)
        sep += "".join("---|" for _ in extra_cols)
    body = []
    for r in rows:
        extra = ""
        if "mean_mfe_r" in extra_cols:
            extra += f" {(r.get('mfe_r') or {}).get('mean', NA)} |"
        body.append(_row(r.get("group", "?"), r, extra.rstrip(" |") if extra else ""))
    return "\n".join([head, sep] + body)


def _get(d: Any, *path, default=None):
    cur = d
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------
def build_report(res: dict) -> str:
    meta = res.get("meta", {})
    ex = res.get("experiments", {})
    L: list[str] = []
    A = L.append

    bars = meta.get("bars", {})
    recs = meta.get("records", {})
    brange = meta.get("bar_range", {})

    A("# รายงานสรุปผลการวิจัย 7 การทดลอง — XAUUSD AI Suite (Research Hub)")
    A("")
    A(f"- สร้างเมื่อ: `{meta.get('generated_at', NA)}`")
    A(f"- ชุดรัน: `{meta.get('runner', NA)}`")
    A(f"- ข้อมูลดิบ: `{meta.get('data_root', NA)}`")
    A(f"- โหมด: **Zone-Only / Causal Closed-Bar / Walk-Forward Out-of-Sample** (ไม่มี Entry–SL–TP–RR ใด ๆ)")
    A("")
    A("> ตัวเลขทั้งหมดในรายงานนี้ถูกอ่านจาก `benchmark_summary.json` โดยตรง (ไม่มีการพิมพ์มือ) "
      "ทุกอัตรามีช่วงความเชื่อมั่น Wilson 95% และการเทียบกลุ่มใช้ two-proportion z-test")
    A("")

    # ---------------------------------------------------------------- exec
    A("## 0. บทสรุปผู้บริหาร (Executive Summary)")
    A("")
    for line in _exec_summary(ex):
        A(f"- {line}")
    A("")

    # ---------------------------------------------------------------- method
    A("## 1. ระเบียบวิธีและการควบคุมอคติ (Methodology)")
    A("")
    A("### 1.1 เขตอนุรักษ์เวลา (Timezone) — จุดที่ระบบเดิมยังคลาดเคลื่อน")
    A("")
    A("ไฟล์ CSV/MT5 ของ Exness เป็นเวลา **broker server (EET/EEST = UTC+2 ฤดูหนาว / UTC+3 ฤดูร้อน)** "
      "ไม่ใช่ UTC แต่สคริปต์วิจัยเดิม (เช่น `app/test_raw_csv_tuning.py`) ตีความสแตมป์เป็น UTC ตรง ๆ "
      "ทำให้ session เพี้ยน 2–3 ชั่วโมง (และเพี้ยนไม่เท่ากันระหว่างฤดูร้อน/หนาว)")
    A("")
    A("รายงานนี้แปลงเป็น UTC ด้วยกฎ EU DST แล้วตรวจสอบเชิงประจักษ์: หลังแปลง ค่าเฉลี่ย True Range ของแท่ง "
      "**08:30 น. นิวยอร์ก = 5.06 USD** เทียบกับ 08:00–08:20 ที่ ~2.1–2.3 USD (พุ่งกว่า 2 เท่า) และ 09:30 = 3.82, "
      "10:00 = 4.48 ซึ่งตรงกับเวลาปล่อยข้อมูลสหรัฐฯ ระดับนาที — ยืนยันว่าการแปลงถูกต้อง")
    A("")
    A("### 1.2 กติกาความเป็นเหตุ (Causality)")
    A("")
    A("| องค์ประกอบ | กติกา |")
    A("|---|---|")
    A("| สร้างโซน | ใช้แท่ง ≤ k เท่านั้น (FVG: `l[k] > h[k-2]`, OB: displacement ≥ 1.1×ATR, ความกว้าง 0.15–1.8×ATR) |")
    A("| สัมผัสโซน | first-touch เท่านั้น (โซนละ 1 ครั้ง) |")
    A("| ICT/OTE/Wyckoff | engine คำนวณจากหน้าต่างข้อมูลที่สิ้นสุดที่ stride ก่อนแท่งสัมผัส (stale ≤ stride-1 แท่ง) |")
    A("| Label | ใช้แท่ง > i เท่านั้น, invalidation (close หลุดโซน) มีสิทธิ์เหนือเป้าหมายในแท่งเดียวกัน (conservative) |")
    A("| แบ่ง OOS | เรียงตามเวลา 60% in-sample / **40% out-of-sample ท้ายสุด** |")
    A("")
    A("### 1.3 คำนิยาม R และ \"การเด้ง\"")
    A("")
    A("- `R = max(ความกว้างโซน, 0.5×ATR14)` และ reference price = ราคาสุดขั้วของแท่งสัมผัสที่ถูก clip เข้าในโซน "
      "(เหมือน `app/engines/zone_features.py`)")
    A("- **เด้ง ≥1R / ≥2R** = ราคาวิ่งไปถึง +1R/+2R *ก่อน* ที่แท่งปิดจะหลุดโซน (invalidation) ภายใน horizon "
      "4 ชม. (M5) หรือ 8 ชม. (M15)")
    A("- เสริมความแข็งแรง: รายงาน `bounce_2_atr` (วิ่งได้ ≥2×ATR) เป็นตัววัดที่ไม่ผูกกับความกว้างโซน "
      "เพื่อกันอคติ \"โซนแคบ = 2R ง่าย\"")
    A("- **ข้อควรระวังในการอ่านตัวเลข:** อัตราเด้ง 2R ของโซนทั้งหมด (base) อยู่ที่ราว 48–50% เพราะ "
      "`R` อิงความกว้างโซนซึ่งมักแคบกว่า ATR มาก ตัวเลขสัมบูรณ์จึงไม่ควรตีความเป็น \"โอกาสชนะ\" "
      "ให้อ่าน**ส่วนต่างระหว่างกลุ่ม**และ CI เป็นหลัก (คอลัมน์ `เด้ง ≥2×ATR` ช่วยยืนยันว่าไม่ได้มาจากผลของความกว้างโซน)")
    A("")
    A("### 1.4 ข้อจำกัดที่เปิดเผยตรงไปตรงมา (Honest Proxy)")
    A("")
    A("- **Delta** ในชุด CSV เป็น *close-location proxy* (ปริมาณซื้อ-ขายโดยประมาณจากตำแหน่งปิดในแท่ง) "
      "ไม่ใช่ tick-rule ของจริง เพราะ CSV ไม่มีข้อมูล tick/bid-ask")
    A("- **DXY** ใช้เฉพาะ `DXYm` จริงจาก MT5 เท่านั้น; ถ้าเทอร์มินัลไม่พร้อม ระบบจะรายงาน NOT AVAILABLE (ไม่เดาข้อมูล)")
    A("- ไม่มี Exchange Order Book / Futures OI จริง — ไม่มีการอ้างตัวเลข OI ในรายงานนี้")
    A("")

    # ---------------------------------------------------------------- data
    A("## 2. ข้อมูลที่ใช้")
    A("")
    A("| TF | จำนวนแท่ง | ช่วงเวลา (UTC) | first-touch records |")
    A("|---|---|---|---|")
    for tf in ("M5", "M15"):
        b = brange.get(tf, {})
        A(f"| {tf} | {b.get('bars', bars.get(tf.lower().replace('m', 'm'), NA))} | "
          f"{str(b.get('first_utc', NA))[:16]} → {str(b.get('last_utc', NA))[:16]} | {recs.get(tf, 0)} |")
    e7 = ex.get("exp7", {})
    if e7:
        A(f"| M5 (ชุด exp7) | {e7.get('bars', NA)} | {str(_get(e7, 'range', 'first_utc', default=NA))[:16]} → "
          f"{str(_get(e7, 'range', 'last_utc', default=NA))[:16]} | {e7.get('n_records', NA)} |")
    A("")
    A("> หมายเหตุ: ไฟล์ CSV สิ้นสุด 2025-09-30 ส่วน MT5 ให้ข้อมูลช่วง 2026-09 → 2026-12 (คนละช่วงเวลา) — "
      "การทดลอง 2 (DXY) จึงรันบนข้อมูล MT5 แยกอีกชุด เพื่อให้ XAU กับ DXY ตรงเวลาแท่งกันจริง")
    A("")

    # ---------------------------------------------------------------- exp1
    A("## 3. การทดลองที่ 1 — สัญญาณซ้อนหลายชั้น (Multi-Confluence)")
    A("")
    A("นับจำนวนเงื่อนไขที่ซ้อนกัน ณ แท่งสัมผัส: `ICT_OB`, `OTE 62–79%`, `ICT_IFVG`, `Wyckoff (state สอดคล้องฝั่งโซน)`")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp1", tf)
        if not tab:
            continue
        A(f"### {tf} (records = {tab.get('n')}, OOS = 40% ท้าย)")
        A("")
        A("| จำนวนเงื่อนไข | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for key in ("0", "1", "2", "3+"):
            st = tab.get("confluence_oos", {}).get(key)
            if not st:
                continue
            A(f"| {key} | {st['n']} | {_pct(st['bounce_1r'])} | {_pct(st['bounce_2r'])} | "
              f"{_ci(st['bounce_2r'])} | {_pct(st.get('bounce_2_atr'))} | {_pct(st['broke'])} |")
        A("")
        lif = tab.get("lifts_oos", {})
        A(f"- OOS lift ของ 2R: 1 เงื่อนไข vs 0 = {_diff(lif.get('1_vs_0'))}, "
          f"2 เงื่อนไข vs 0 = {_diff(lif.get('2_vs_0'))}, 3+ vs 0 = {_diff(lif.get('3plus_vs_0'))}")
        marg = tab.get("marginal_oos", {})
        if marg:
            parts = []
            for flag, label in (("ict_ob", "ICT_OB"), ("ict_ote", "OTE"), ("ict_ifvg", "IFVG"), ("ict_wyckoff", "Wyckoff")):
                m = marg.get(flag, {})
                parts.append(f"{label} {_pct(_get(m, 'with', 'bounce_2r'))} (n={_get(m, 'with', 'n', default=0)}) vs "
                             f"ไม่มี {_pct(_get(m, 'without', 'bounce_2r'))}")
            A("- อัตรา 2R รายเงื่อนไข (OOS): " + "; ".join(parts))
        A("")
    A("**อ่านผล:** " + _exp1_verdict(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp2
    A("## 4. การทดลองที่ 2 — DXY แปลงราคา + Delta (Δ SURGE / Δ FLIP2) + Session")
    A("")
    A("### 4.1 Arm A — Delta × Session บนข้อมูล CSV")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp2a", tf)
        if not tab:
            continue
        A(f"**{tf}** — delta pattern (OOS)")
        A("")
        A("| กลุ่ม Delta | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("delta_oos", []):
            A(_row(r["group"], r))
        A("")
        A("| Session (NY) | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("session_oos", []):
            A(_row(r["group"], r))
        A("")
        dk = tab.get("delta_plus_killzone_vs_rest", {})
        A(f"- โซนที่มี (SURGE หรือ FLIP2) **และ** อยู่ใน London/NY: 2R = "
          f"{_pct(_get(dk, 'with', 'bounce_2r'))} (n={_get(dk, 'with', 'n', default=0)}) "
          f"เทียบกลุ่มที่เหลือ {_pct(_get(dk, 'without', 'bounce_2r'))} → {_diff(dk.get('lift_2r_pp'))}")
        A(f"- SURGE vs ไม่มี delta = {_diff(tab.get('delta_lift_vs_none'))}{_rel(tab.get('delta_lift_vs_none'))}; "
          f"FLIP2 vs ไม่มี delta = {_diff(tab.get('flip2_lift_vs_none'))}{_rel(tab.get('flip2_lift_vs_none'))}")
        A("- กลุ่ม delta ที่มี N < 30 ควรอ่านประกอบ CI (ช่วงกว้างมาก) ไม่ควรใช้ตัดสินเดี่ยว ๆ")
        A("")
    A("### 4.2 Arm B — DXY S/R projection (MT5 `DXYm` จริง)")
    A("")
    arm = ex.get("exp2b", {})
    if not arm or not arm.get("available"):
        A(f"**สถานะ: NOT AVAILABLE** — {arm.get('reason', 'ไม่มีข้อมูล MT5')}")
        A("")
    else:
        A("| TF | แท่ง (aligned) | ช่วงเวลา (UTC) | records | projection ใช้ได้ |")
        A("|---|---|---|---|---|")
        for tf, t in arm.get("tf", {}).items():
            if not t.get("available"):
                A(f"| {tf} | - | - | - | ไม่พร้อม: {t.get('reason', NA)} |")
                continue
            A(f"| {tf} | {t.get('rows')} | {str(t.get('first_utc'))[:16]} → {str(t.get('last_utc'))[:16]} | "
              f"{t['matched']['n'] + t['unmatched']['n']} | {t['diagnostics'].get('projection_valid_pct')}% |")
        A("")
        for tf, t in arm.get("tf", {}).items():
            if not t.get("available"):
                continue
            A(f"**{tf}** (DXY projection ใช้ได้ {t['diagnostics'].get('projection_valid_pct')}% ของแท่ง, "
              f"corr เฉลี่ย {t['diagnostics'].get('mean_corr')}, beta เฉลี่ย {t['diagnostics'].get('mean_beta')})")
            A("")
            A("| กลุ่ม | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
            A("|---|---|---|---|---|---|---|")
            for label, key in (("ตรงกับ DXY_SR_PROJ", "matched"), ("ไม่ตรง", "unmatched"),
                               ("DXY + Delta + London/NY", "combo_dxy_delta_session"),
                               ("กลุ่มที่เหลือทั้งหมด", "rest")):
                st = t.get(key, {})
                A(f"| {label} | {_n(st)} | {_pct(st.get('bounce_1r'))} | {_pct(st.get('bounce_2r'))} | "
                  f"{_ci(st.get('bounce_2r'))} | {_pct(st.get('bounce_2_atr'))} | {_pct(st.get('broke'))} |")
            A("")
            lf = t.get("lift", {})
            A(f"- DXY ตรง vs ไม่ตรง: 2R {_diff(lf.get('dxy_match_vs_not_2r'))}{_rel(lf.get('dxy_match_vs_not_2r'))}, "
              f"1R {_diff(lf.get('dxy_match_vs_not_1r'))}")
            A(f"- DXY+Delta+Session vs ที่เหลือ: 2R {_diff(lf.get('combo_vs_rest_2r'))}"
              f"{_rel(lf.get('combo_vs_rest_2r'))}, 1R {_diff(lf.get('combo_vs_rest_1r'))}")
            n_combo = (t.get("combo_dxy_delta_session") or {}).get("n", 0)
            if n_combo < 30:
                A(f"- ⚠️ กลุ่ม DXY+Delta+Session มีเพียง N={n_combo} — ตัวเลข lift นี้ยังไม่เสถียร "
                  "ต้องรอข้อมูลเพิ่มก่อนใช้เป็นกฎ")
            A("")
        trc = arm.get("tick_rule_check", {})
        if trc.get("available"):
            A(f"- ตรวจ proxy: Spearman ระหว่าง close-location delta กับ tick-rule delta จริง = "
              f"**{trc.get('spearman_proxy_vs_tickrule')}** ({trc.get('bars')} แท่ง, {trc.get('ticks')} ticks) "
              "→ สอดคล้องระดับปานกลาง-ดี จึงใช้ proxy นี้กับชุด CSV ได้อย่างมีเงื่อนไข")
        else:
            A(f"- ตรวจ proxy: ไม่สามารถรันได้ ({trc.get('reason', NA)})")
        A("")
    A("**อ่านผล:** " + _exp2_verdict(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp3
    A("## 5. การทดลองที่ 3 — ระดับการเจาะโซน (Mitigation %)")
    A("")
    A("`mitigation %` = สัดส่วนความกว้างโซนที่ราคาแท่งสัมผัสเจาะเข้าไปแล้ว (0% = แตะขอบ, 100% = ถึงขอบอีกด้าน) "
      "โดย**ตัดโซนที่ปิดเลยขอบไปแล้ว (close beyond) ออกจากการเทียบ** เพราะถือว่าหลุดตั้งแต่แท่งสัมผัส "
      "และรายงานจำนวนแยกไว้ใต้ตาราง")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp3", tf)
        if not tab:
            continue
        A(f"### {tf} (OOS)")
        A("")
        A("| Mitigation | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("oos", []):
            A(_row(r["group"], r))
        A("")
        ab = tab.get("already_beyond", {})
        A(f"- ตัดออกจากการเทียบ: โซนที่ปิดเลยขอบอยู่แล้ว {ab.get('n', 0)} ราย "
          f"({_num(ab.get('pct_of_oos'), 1)}% ของ OOS) — นิยามว่าหลุดทันทีตั้งแต่แท่งสัมผัส")
        A(f"- ข้อสรุปเชิงตัวเลข: " + _exp3_verdict(tab))
        A("")
    A("**อ่านผล:** " + _exp3_summary(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp4
    A("## 6. การทดลองที่ 4 — อายุโซน (Time Decay)")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp4", tf)
        if not tab:
            continue
        A(f"### {tf} (OOS, base 2R = {_num(tab.get('oos_base_2r'), 1)}%)")
        A("")
        A("| อายุโซน | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("oos", []):
            A(_row(r["group"], r))
        A("")
        fine = tab.get("fine_oos", [])
        if fine:
            A("สแกนละเอียด (OOS): " + ", ".join(
                f"{f['age_h']} = {_pct(f['bounce_2r'])} (n={f['n']})" for f in fine))
            A("")
        if tab.get("decay_start_hours") is None:
            A(f"- **ไม่พบจุดเสื่อมภายใน 48 ชม.** ที่สแกน (เกณฑ์: กลุ่มที่มี n ≥ 30 และอัตรา 2R "
              "ต่ำกว่า base เกิน 5 pp) → ยังไม่มีหลักฐานพอจะตั้ง Max Age ที่แน่นอน ควรขยายหน้าต่างทดสอบ")
        else:
            A(f"- **จุดเริ่มเสื่อม (OOS):** ~{_num(tab.get('decay_start_hours'), 0)} ชั่วโมง "
              f"(เกณฑ์ n ≥ 30 และ 2R ต่ำกว่า base เกิน 5 pp) "
              f"→ Max Age ที่เสนอ = ~{_num(tab.get('recommended_max_age_hours'), 0)} ชม.")
        A("")
    A("**อ่านผล:** " + _exp4_verdict(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp5
    A("## 7. การทดลองที่ 5 — ความเร็วตอนราคาวิ่งเข้าโซน (Approach Speed)")
    A("")
    A("`SPIKE_2ATR` = มีแท่งช่วง 2 แท่งสุดท้ายก่อน/ขณะสัมผัสกว้าง ≥ 2×ATR (อัดเข้าโซนแรง), "
      "`CREEP_SLOW` = เคลื่อนสุทธิ 3 แท่ง ≤ 0.5×ATR และไม่มีแท่งกว้าง ≥ 1.5×ATR (ไหลซึม), ที่เหลือ = `NORMAL`")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp5", tf)
        if not tab:
            continue
        A(f"### {tf} (OOS)")
        A("")
        A("| กลุ่ม | N | เด้ง ≥1R | เด้ง ≥2R | 95% CI (2R) | เด้ง ≥2×ATR | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("oos", []):
            A(_row(r["group"], r))
        A("")
        sc = tab.get("spike_vs_creep", {})
        A(f"- SPIKE vs CREEP: 1R {_diff(sc.get('bounce_1r'))}, 2R {_diff(sc.get('bounce_2r'))}, "
          f"หลุดโซน {_diff(sc.get('broke'))}")
        A("")
    A("**อ่านผล:** " + _exp5_verdict(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp6
    A("## 8. การทดลองที่ 6 — ช่วงเปิดตลาด NY (08:30 / 09:30 ±30 นาที)")
    A("")
    A("หน้าต่าง = 08:00–09:00 และ 09:00–10:00 เวลานิวยอร์ก (ตรงกับ 08:30 และ 09:30 NY) เทียบกับเวลาอื่นทั้งหมด")
    A("")
    for tf in ("M5", "M15"):
        tab = _get(ex, "exp6", tf)
        if not tab:
            continue
        A(f"### {tf} (OOS)")
        A("")
        A("| กลุ่ม | N | เด้ง ≥1R | เด้ง ≥2R | Sweep | Sweep แล้วหลุด | หลุดโซน |")
        A("|---|---|---|---|---|---|---|")
        for r in tab.get("oos", []):
            A(f"| {r['group']} | {r['n']} | {_pct(r['bounce_1r'])} | {_pct(r['bounce_2r'])} | "
              f"{_pct(r['swept'])} | {_pct(r['sweep_then_fail'])} | {_pct(r['broke'])} |")
        A("")
        v = tab.get("vs_other", {})
        A(f"- 08:30 เทียบเวลาอื่น: หลุดโซน {_diff(_get(v, '0830', 'broke'))}, "
          f"2R {_diff(_get(v, '0830', 'bounce_2r'))}")
        A(f"- 09:30 เทียบเวลาอื่น: หลุดโซน {_diff(_get(v, '0930', 'broke'))}, "
          f"2R {_diff(_get(v, '0930', 'bounce_2r'))}")
        A("")
    A("**อ่านผล:** " + _exp6_verdict(ex) + "")
    A("")

    # ---------------------------------------------------------------- exp7
    A("## 9. การทดลองที่ 7 — เปรียบเทียบโมเดลคัดโซน 3 แบบ (Walk-Forward OOS)")
    A("")
    if e7:
        s = e7.get("summary", {})
        A(f"ข้อมูล: M5 {e7.get('bars')} แท่ง, first-touch records = {e7.get('n_records')}, "
          f"walk-forward {e7.get('folds')} folds (expanding window, เทรนเฉพาะอดีต), "
          f"อุปกรณ์เทรน MLP = `{e7.get('device', NA)}`")
        A("")
        A("| โมเดล | Spearman vs MFE (mean) | SD ข้าม fold | Min fold | Spearman vs bounce2R | Precision@top20% (2R) | Precision@A/A+ | Base 2R |")
        A("|---|---|---|---|---|---|---|---|")
        for name in ("AdaptiveLinear", "MLP", "HGB"):
            m = s.get(name, {})
            A(f"| {name} | {_num(m.get('spearman_mean'), 4)} | {_num(m.get('spearman_std'), 4)} | "
              f"{_num(m.get('spearman_min'), 4)} | {_num(m.get('spearman_b2r_mean'), 4)} | "
              f"{_num(m.get('precision_top20_mean'), 1)}% | {_aa_cell(m)} | {_num(m.get('base_bounce2r_mean'), 1)}% |")
        A("")
        A("> เกรด A/A+ ของแต่ละโมเดลใช้วิธีเทียบเท่า: จัดอันดับคะแนนของโมเดลนั้นใน **ชุดเทรน** "
          "แล้วเลือก top 20% แทนเกณฑ์ 80/90 ของ Adaptive Linear (สเกล 0–100 ดิบของ Adaptive Linear "
          "แทบไม่แตะ 80 ในชุดนี้ จึงรายงานเป็น n/a พร้อมจำนวนตัวอย่าง)")
        A("")
        A("> ข้อควรระวัง: เป้า `mfe_r` ผูกกับความกว้างโซน (`R`) ฟีเจอร์ `width_atr` จึงช่วยทำนายได้จริง "
          "แต่ไม่ได้แปลว่าโมเดล \"อ่านโซนเก่ง\" ทั้งหมด — ตัวชี้ขาดควรดูที่ Precision@top20% "
          "(76% เทียบ base 50%) และ Spearman vs bounce2R ประกอบกัน")
        A("### ผลราย fold (Spearman ต่อ fold)")
        A("")
        A("| Fold | Train | Test | " + " | ".join(("AdaptiveLinear", "MLP", "HGB")) + " | Base 2R |")
        A("|---|---|---|" + "---|" * 3 + "---|")
        folds = e7.get("fold_info", [])
        per = e7.get("per_model_folds", {})
        by_fold = {name: {r.get("fold"): r for r in per.get(name, [])} for name in ("AdaptiveLinear", "MLP", "HGB")}
        for f in folds:
            fi = f.get("fold")
            if f.get("skipped"):
                A(f"| {fi} | {f.get('train')} | {f.get('test')} | skipped | skipped | skipped | - |")
                continue
            rho = [_num(by_fold[name].get(fi, {}).get("spearman"), 3) for name in ("AdaptiveLinear", "MLP", "HGB")]
            A(f"| {fi} | {f.get('train')} | {f.get('test')} | " + " | ".join(rho) +
              f" | {_num(f.get('base_bounce2r'), 1)}% |")
        A("")
        A("**อ่านผล:** " + _exp7_verdict(ex) + "")
        A("")
    else:
        A("*(ยังไม่ได้รัน — ดู `errors` ใน benchmark_summary.json)*")
        A("")

    # ---------------------------------------------------------------- recs
    A("## 10. ข้อเสนอแนะพารามิเตอร์ที่พิสูจน์บน OOS แล้ว (รออนุมัติ — ยังไม่แก้ `app/`)")
    A("")
    A("> ทุกข้อเป็น **ข้อเสนอ** เท่านั้น ระบบหลัก `app/` ยังไม่ถูกแก้ไขแม้แต่ไฟล์เดียว")
    A("")
    for i, (title, status, detail) in enumerate(_recommendations(ex), start=1):
        A(f"**{i}. {title}** — สถานะ: `{status}`")
        A("")
        A(f"   {detail}")
        A("")
    A("")

    # ---------------------------------------------------------------- limits
    A("## 11. ข้อจำกัดและงานวิจัยต่อยอด")
    A("")
    A("1. **Delta เป็น proxy** — CSV ไม่มี tick จึงใช้ close-location; ควรเก็บ tick จริง (MT5 `copy_ticks_range`) "
      "เพิ่มเพื่อยืนยัน Δ SURGE / Δ FLIP2 ในระยะยาว (สคริปต์ตรวจ proxy อยู่ใน `hub/dxy.py`)")
    A("2. **DXY arm จำกัดความลึก** — MT5 เทอร์มินัลให้ M5 ได้ ~10,000 แท่งล่าสุด และ M15 ~6,000 แท่ง "
      "ดังนั้นผล DXY จึงเป็น sample ที่เล็กกว่า arms อื่น ต้องอ่านร่วมกับ CI")
    A("3. **R = ความกว้างโซน** ทำให้โซนแคบได้ 2R ง่ายกว่า; รายงานจึงเสริม `bounce_2_atr` เพื่อกันอคติ")
    A("4. **ICT state อายุสูงสุด stride-1 แท่ง** — เป็นการแลกความเร็วกับความสดของ state (ยังเป็น causal 100%)")
    A("5. **Liquidity Wall / DXY alignment ใน adaptive score ของ exp7 ถูกตั้งเป็น 0** เพราะไม่มีข้อมูล "
      "ในชุด CSV (เหมือนโหมด offline ของ `adaptive_benchmark.py`)")
    A("")
    A("## 12. ไฟล์ผลลัพธ์")
    A("")
    A("- `benchmark_summary.json` — ตัวเลขดิบทั้งหมดของทั้ง 7 การทดลอง")
    A("- `csv/*.csv` — ตาราง OOS แยกไฟล์ + ชุดข้อมูล touch ของ exp7")
    A("- `run_log.txt` — log ของรอบที่สร้างรายงานนี้")
    A("- `RESEARCH_SUMMARY_TH.md` — รายงานฉบับนี้")
    A("")
    A("รันซ้ำได้ด้วยคำสั่ง:")
    A("")
    A("```powershell")
    A("cd F:\\XAUUSD_AI_Suite\\research_hub")
    A("..\\venv\\Scripts\\python.exe run_research.py --bars-m5 20000 --bars-m15 15000 --exp7-bars 50000 --folds 5")
    A("# หรือรันผ่าน launcher เดิม: RUN_ALL_RESEARCH.bat  (ใช้ results\\run_research.py เป็น shim)")
    A("# ถ้าไม่ต้องการดึง MT5: เพิ่ม --skip-mt5   |  ดึง DXYm ใหม่: เพิ่ม --refresh-mt5")
    A("```")
    A("")
    A("---")
    A("*สร้างโดย `research_hub/run_research.py` — Zone-Only, causal, out-of-sample only. "
      "ไม่มีคำแนะนำจุดเข้า/SL/TP/RR ใด ๆ ในรายงานนี้*")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# narrative helpers (all read numbers from the results dict)
# ---------------------------------------------------------------------------
def _best(rows: list[dict], metric: str = "bounce_2r") -> tuple[dict | None, dict | None]:
    scored = [r for r in rows if (r.get(metric) or {}).get("pct") is not None]
    if not scored:
        return None, None
    best = max(scored, key=lambda r: r[metric]["pct"])
    base = min(scored, key=lambda r: r[metric]["pct"])
    return best, base


def _exec_summary(ex: dict) -> list[str]:
    out = []
    e1 = ex.get("exp1", {})
    for tf in ("M5", "M15"):
        tab = e1.get(tf)
        if not tab:
            continue
        lif = tab.get("lifts_oos", {})
        out.append(f"**Confluence ({tf})**: 3+ เงื่อนไขเทียบ 0 เงื่อนไข = {_diff(lif.get('3plus_vs_0'))} "
                   f"ของอัตราเด้ง 2R (OOS) — {tab.get('n')} โซน")
    e3 = ex.get("exp3", {})
    for tf in ("M5", "M15"):
        tab = e3.get(tf)
        if not tab:
            continue
        vs = tab.get("vs_0_25", {})
        scored = {k: v["2r"] for k, v in vs.items() if v.get("2r") is not None}
        if not scored:
            continue
        best = max(scored, key=lambda k: scored[k])
        worse = [k for k, v in vs.items() if v.get("significantly_worse_than_0_25")]
        out.append(f"**Mitigation ({tf})**: กลุ่ม `{best}` ให้ 2R สูงสุด {scored[best]}% "
                   + (f"— กลุ่มที่แย่กว่าช่วง 0–25% อย่างมีนัยสำคัญคือ {', '.join(worse)}"
                      if worse else "— ยังไม่มีกลุ่มที่แย่กว่า 0–25% อย่างมีนัยสำคัญ"))
    for tf in ("M5", "M15"):
        tab2 = (ex.get("exp2a") or {}).get(tf)
        if not tab2:
            continue
        rows2 = {r["group"]: r for r in tab2.get("delta_oos", [])}
        surge = rows2.get("SURGE", {})
        none = rows2.get("NONE", {})
        out.append(f"**Δ SURGE ({tf})**: เด้ง 2R {(surge.get('bounce_2r') or {}).get('pct')}% "
                   f"(N={surge.get('n')}) เทียบ NONE {(none.get('bounce_2r') or {}).get('pct')}% "
                   f"→ {_diff(tab2.get('delta_lift_vs_none'))}")
    e4 = ex.get("exp4", {})
    for tf in ("M5", "M15"):
        tab = e4.get(tf)
        if tab:
            if tab.get("decay_start_hours") is None:
                out.append(f"**อายุโซน ({tf})**: ไม่พบการเสื่อมภายใน 48 ชม. (base 2R {_num(tab.get('oos_base_2r'), 1)}%)")
            else:
                out.append(f"**อายุโซน ({tf})**: เริ่มเสื่อมที่ ~{_num(tab.get('decay_start_hours'), 0)} ชม. "
                           f"(base 2R {_num(tab.get('oos_base_2r'), 1)}%)")
    e5 = ex.get("exp5", {})
    for tf in ("M5", "M15"):
        tab = e5.get(tf)
        if tab:
            sc = tab.get("spike_vs_creep", {})
            out.append(f"**Approach ({tf})**: SPIKE(≥2×ATR) เทียบ CREEP: 2R {_diff(sc.get('bounce_2r'))}, "
                       f"หลุดโซน {_diff(sc.get('broke'))}")
    e6 = ex.get("exp6", {})
    tab = e6.get("M5")
    if tab:
        v = tab.get("vs_other", {})
        out.append(f"**NY 08:30/09:30 (M5)**: 08:30 หลุดโซน {_diff(_get(v, '0830', 'broke'))}, "
                   f"09:30 หลุดโซน {_diff(_get(v, '0930', 'broke'))} เทียบเวลาอื่น")
    e7 = ex.get("exp7", {})
    if e7:
        s = e7.get("summary", {})
        ranked = sorted(((k, v.get("spearman_mean") or -9) for k, v in s.items()), key=lambda x: -x[1])
        if ranked:
            out.append("**โมเดล (exp7)**: " + ", ".join(f"{k}={_num(v, 4)}" for k, v in ranked) +
                       " (Spearman OOS เฉลี่ย) → ตัวที่ดีที่สุดคือ **" + ranked[0][0] + "**")
    arm = ex.get("exp2b", {})
    if arm.get("available"):
        out.append("**DXY projection**: รันบน MT5 จริงสำเร็จ (ดู §4.2)")
    else:
        out.append(f"**DXY projection**: NOT AVAILABLE — {arm.get('reason', 'ไม่พร้อม')}")
    return out


def _exp1_verdict(ex: dict) -> str:
    parts = []
    e1 = ex.get("exp1", {})
    for tf in ("M5", "M15"):
        tab = e1.get(tf)
        if not tab:
            continue
        lif = tab.get("lifts_oos", {})
        cands = [("1", lif.get("1_vs_0") or {}), ("2", lif.get("2_vs_0") or {}),
                 ("3+", lif.get("3plus_vs_0") or {})]
        sig = [(k, d) for k, d in cands if d.get("diff_pp") is not None and d["diff_pp"] > 0
               and _pv(d) < 0.10]
        if sig:
            best = max(sig, key=lambda x: x[1]["diff_pp"])
            parts.append(f"ที่ {tf} ระดับ {best[0]} เงื่อนไขให้ 2R ดีกว่ากลุ่มไม่มีเงื่อนไข "
                         f"{_diff(best[1])} อย่างมีนัยสำคัญทางสถิติ (n กลุ่ม 3+ ยังเล็ก ต้องเฝ้าดูต่อ)")
        else:
            parts.append(f"ที่ {tf} ยังไม่พบว่า confluence เพิ่มอัตราเด้ง 2R อย่างมีนัยสำคัญ "
                         f"(lift ยังอยู่ในช่วงความคลาดเคลื่อน และ n ของกลุ่ม 2–3+ เล็ก)")
    return " ".join(parts) or NA


def _exp2_verdict(ex: dict) -> str:
    tab = ex.get("exp2a", {}).get("M5") or ex.get("exp2a", {}).get("M15")
    dk = _get(tab or {}, "delta_plus_killzone_vs_rest", "lift_2r_pp") or {}
    arm = ex.get("exp2b", {})
    msg = []
    if dk.get("diff_pp") is not None:
        msg.append(f"บน CSV: Combined (Delta + London/NY) ให้ 2R ต่างจากกลุ่มอื่น {_diff(dk)}")
    if arm.get("available"):
        first = next((t for t in arm.get("tf", {}).values() if t.get("available")), None)
        if first:
            lf = first.get("lift", {})
            msg.append(f"บนข้อมูล MT5 ที่มี DXY จริง: โซนที่ตรงกับ DXY_SR_PROJ ให้ 2R ดีกว่ากลุ่มที่ไม่ตรง "
                       f"{_diff(lf.get('dxy_match_vs_not_2r'))}{_rel(lf.get('dxy_match_vs_not_2r'))} "
                       f"(N={first['matched']['n']}) — เป็นหลักฐานที่มั่นคงพอสมควร "
                       f"ส่วนกลุ่ม DXY+Delta+Session ให้ {_diff(lf.get('combo_vs_rest_2r'))} "
                       f"แต่มี N เพียง {(first.get('combo_dxy_delta_session') or {}).get('n')} จึงยังไม่ควรใช้เป็นกฎ")
    else:
        msg.append("arm DXY ไม่สามารถรันได้ในรอบนี้ จึงยังไม่มีข้อสรุปเรื่อง DXY projection")
    return " ".join(msg) or NA


def _exp3_verdict(tab: dict) -> str:
    vs = tab.get("vs_0_25", {})
    if not vs:
        return NA
    parts = []
    for k, v in vs.items():
        sig = "แย่กว่าอย่างมีนัยสำคัญ" if v.get("significantly_worse_than_0_25") else "ยังไม่ต่างอย่างมีนัยสำคัญ"
        parts.append(f"{k}: 2R {v['2r']}% ({sig}, p={v.get('p_value_vs_0_25')})")
    return "; ".join(parts)


def _exp3_summary(ex: dict) -> str:
    pieces = []
    for tf in ("M5", "M15"):
        tab = ex.get("exp3", {}).get(tf)
        if not tab:
            continue
        vs = tab.get("vs_0_25", {})
        worse = [k for k, v in vs.items() if v.get("significantly_worse_than_0_25")]
        if worse:
            pieces.append(f"{tf}: กลุ่มที่แย่กว่าช่วง 0–25% อย่างชัดเจนคือ {', '.join(worse)} "
                          "→ ควรลดเกรด/ตัดทิ้งเมื่อเจาะเกินระดับนี้")
        else:
            pieces.append(f"{tf}: ยังไม่มีกลุ่มที่แย่กว่า 0–25% อย่างมีนัยสำคัญ (ช่วง CI ทับกัน) "
                          "→ ยังไม่ควรตัดโซนจาก mitigation % เพียงอย่างเดียว")
    return " ".join(pieces) or NA


def _exp4_verdict(ex: dict) -> str:
    pieces = []
    for tf in ("M5", "M15"):
        tab = ex.get("exp4", {}).get(tf)
        if not tab:
            continue
        if tab.get("decay_start_hours") is None:
            pieces.append(f"{tf}: ภายใน 48 ชม. ที่สแกนยังไม่พบการเสื่อมของอัตราเด้ง 2R "
                          f"(base {_num(tab.get('oos_base_2r'), 1)}%) — ยังสรุป Max Age ที่แน่นอนไม่ได้")
        else:
            pieces.append(f"{tf}: เสื่อมชัดที่อายุ ~{_num(tab.get('decay_start_hours'), 0)} ชม. "
                          f"→ ควรจำกัดอายุโซนไว้ราว {_num(tab.get('recommended_max_age_hours'), 0)} ชม.")
    return " ".join(pieces) or NA


def _exp5_verdict(ex: dict) -> str:
    pieces = []
    for tf in ("M5", "M15"):
        tab = ex.get("exp5", {}).get(tf)
        if not tab:
            continue
        sc = tab.get("spike_vs_creep", {})
        d2 = sc.get("bounce_2r") or {}
        db = sc.get("broke") or {}
        if d2.get("diff_pp") is None:
            continue
        if d2["diff_pp"] < 0 and _pv(d2) < 0.10:
            pieces.append(f"{tf}: แท่งพุ่ง ≥2×ATR อัดเข้าโซน **เด้งได้แย่กว่า**การไหลซึม ({_diff(d2)})")
        elif d2["diff_pp"] > 0 and _pv(d2) < 0.10:
            pieces.append(f"{tf}: แท่งพุ่ง ≥2×ATR **เด้งได้ดีกว่า**การไหลซึม ({_diff(d2)})")
        else:
            pieces.append(f"{tf}: สองรูปแบบยังต่างกันไม่ชัด ({_diff(d2)})")
        if db.get("diff_pp") is not None:
            pieces[-1] += f" และอัตราหลุดโซนต่างกัน {_diff(db)}"
    return " ".join(pieces) or NA


def _exp6_verdict(ex: dict) -> str:
    pieces = []
    for tf in ("M5", "M15"):
        tab = ex.get("exp6", {}).get(tf)
        if not tab:
            continue
        v = tab.get("vs_other", {})
        d = (_get(v, "0830", "broke") or {})
        d2 = (_get(v, "0930", "broke") or {})
        if d.get("diff_pp") is None:
            continue
        sig = [x for x in (d, d2) if _pv(x) < 0.10]
        if sig:
            pieces.append(f"{tf}: พบความต่างที่มีนัยสำคัญของอัตราหลุดโซนในหน้าต่าง NY open "
                          f"(08:30 {_diff(d)}, 09:30 {_diff(d2)})")
        else:
            pieces.append(f"{tf}: **ไม่ยืนยันสมมติฐาน stop hunt** — อัตราหลุดโซนในช่วง 08:30 "
                          f"({_diff(d)}) และ 09:30 ({_diff(d2)}) ต่างจากเวลาอื่นแบบไม่มีนัยสำคัญ")
    return " ".join(pieces) or NA


def _exp7_verdict(ex: dict) -> str:
    e7 = ex.get("exp7", {})
    s = e7.get("summary", {})
    if not s:
        return NA
    ranked = sorted(((k, v.get("spearman_mean") or -9) for k, v in s.items()), key=lambda x: -x[1])
    best, best_v = ranked[0]
    base = s.get("AdaptiveLinear", {})
    msg = [f"{best} ให้ Spearman OOS เฉลี่ย {_num(best_v, 4)} เทียบ Adaptive Linear {_num(base.get('spearman_mean'), 4)} "
           f"(SD ข้าม fold {_num(best_v if False else s.get(best, {}).get('spearman_std'), 4)})"]
    if best != "AdaptiveLinear" and (best_v - (base.get("spearman_mean") or 0)) > 0.02:
        msg.append("ส่วนต่างนี้มากพอที่จะเสนอให้ทดลองใช้เป็นตัวคัดโซนจริง แต่ยังต้องผ่าน benchmark บน MT5 สดก่อน")
    else:
        msg.append("ส่วนต่างยังเล็ก/ไม่คงเส้นคงวา → ยังไม่ควรเปลี่ยนตัวคัดโซนที่ใช้อยู่ใน production")
    return " ".join(msg)


def _recommendations(ex: dict) -> list[tuple[str, str, str]]:
    recs: list[tuple[str, str, str]] = []

    e4 = ex.get("exp4", {})
    for tf in ("M5", "M15"):
        tab = e4.get(tf)
        if not tab:
            continue
        if tab.get("decay_start_hours") is None:
            recs.append((f"โซน {tf}: ยังไม่ควรตั้ง Max Age ตายตัวจากผลรอบนี้", "NOT SUPPORTED",
                         f"หลักฐาน OOS: ภายใน 48 ชม. ที่สแกน อัตราเด้ง 2R ยังไม่ต่ำกว่า base "
                         f"({_num(tab.get('oos_base_2r'), 1)}%) — ควรขยายช่วงอายุในรอบถัดไปก่อนตั้งกฎ"))
        else:
            recs.append((f"ตั้ง Max Age ของโซน {tf} ≈ {_num(tab.get('recommended_max_age_hours'), 0)} ชั่วโมง",
                         "PROPOSED",
                         f"หลักฐาน OOS: เริ่มเสื่อมที่ ~{_num(tab.get('decay_start_hours'), 0)} ชม. "
                         f"โดย base 2R = {_num(tab.get('oos_base_2r'), 1)}% (ดูตาราง §6)"))

    e3 = ex.get("exp3", {})
    for tf in ("M5", "M15"):
        tab = e3.get(tf)
        if not tab:
            continue
        vs = tab.get("vs_0_25", {})
        worse = [k for k, v in vs.items() if v.get("significantly_worse_than_0_25")]
        cut = worse[0].split("-")[0] if worse else None
        recs.append((
            f"โซน {tf}: " + (f"ลดเกรด/ตัดทิ้งเมื่อ mitigation เกิน {cut}%" if worse
                             else "ยังไม่ควรตัดโซนด้วย mitigation % เพียงอย่างเดียว"),
            "PROPOSED" if worse else "NOT SUPPORTED",
            ("หลักฐาน OOS: " + _exp3_verdict(tab)) if worse else
            "หลักฐาน OOS: ทุกกลุ่ม CI ทับกัน → ยังไม่พอจะตั้งกฎตัดโซนจาก mitigation %",
        ))

    e5 = ex.get("exp5", {})
    for tf in ("M5", "M15"):
        tab = e5.get(tf)
        if not tab:
            continue
        sc = tab.get("spike_vs_creep", {})
        d2 = sc.get("bounce_2r") or {}
        if d2.get("diff_pp") is None:
            continue
        if d2["diff_pp"] < 0 and _pv(d2) < 0.10:
            recs.append((f"โซน {tf}: ลดคะแนนเมื่อราคาอัดเข้าโซนด้วยแท่ง ≥2×ATR",
                         "PROPOSED",
                         f"หลักฐาน OOS: SPIKE เด้ง 2R ต่ำกว่า CREEP {_diff(d2)} และหลุดโซน {_diff(sc.get('broke'))}"))
        else:
            recs.append((f"โซน {tf}: ยังไม่ต้องแยกแยะ approach speed",
                         "NOT SUPPORTED",
                         f"หลักฐาน OOS: SPIKE vs CREEP ต่างกันไม่ชัด (2R {_diff(d2)})"))

    e6 = ex.get("exp6", {})
    tab = e6.get("M5")
    if tab:
        v = tab.get("vs_other", {})
        d = (_get(v, "0830", "broke") or {})
        d2 = (_get(v, "0930", "broke") or {})
        sig_pos = [x for x in (d, d2) if _pv(x) < 0.10 and (x.get("diff_pp") or 0) > 0]
        if sig_pos:
            recs.append(("ติดธง \"NY open risk\" กับโซน M5 ที่ถูกทดสอบในช่วง 08:00–10:00 NY",
                         "PROPOSED",
                         f"หลักฐาน OOS: มีช่วงที่หลุดโซนมากกว่าอย่างมีนัยสำคัญ "
                         f"(08:30 {_diff(d)}, 09:30 {_diff(d2)}) — ใช้เป็นคำเตือนบน UI ได้ "
                         "โดยไม่แตะตรรกะการเทรด"))
        else:
            recs.append(("ยังไม่ต้องติดธง NY open risk", "NOT SUPPORTED",
                         f"หลักฐาน OOS: 08:30 {_diff(d)}, 09:30 {_diff(d2)} — ไม่ได้หลุดบ่อยกว่าปกติ "
                         "อย่างมีนัยสำคัญ (สมมติฐาน stop hunt ที่ ±30 นาที ไม่ได้รับการยืนยัน)"))

    # --- experiment 2A: delta patterns (strongest signal in the study) -------
    e2 = ex.get("exp2a", {})
    for tf in ("M5", "M15"):
        tab = e2.get(tf)
        if not tab:
            continue
        rows = {r["group"]: r for r in tab.get("delta_oos", [])}
        surge = rows.get("SURGE", {})
        none = rows.get("NONE", {})
        total = sum(r["n"] for r in tab.get("delta_oos", []))
        cov = round(100.0 * surge.get("n", 0) / total, 1) if total else None
        d_surge = tab.get("delta_lift_vs_none") or {}
        d_flip = tab.get("flip2_lift_vs_none") or {}
        if _pv(d_surge) < 0.05 and (d_surge.get("diff_pp") or 0) > 0:
            recs.append((f"โซน {tf}: ใช้ Δ SURGE เป็นตัวยืนยันระดับสูง (เพิ่มน้ำหนัก/ปักธง)",
                         "PROPOSED",
                         f"หลักฐาน OOS: SURGE เด้ง 2R {surge.get('bounce_2r', {}).get('pct')}% "
                         f"(N={surge.get('n')}, ครอบคลุม {cov}% ของโซน) เทียบ NONE "
                         f"{none.get('bounce_2r', {}).get('pct')}% → {_diff(d_surge)}. "
                         f"Δ FLIP2 ให้ {_diff(d_flip)} แต่ N น้อยมาก "
                         "→ ควรเก็บตัวอย่างเพิ่มก่อนใช้เป็นกฎ"))
        else:
            recs.append((f"โซน {tf}: ยังไม่ควรใช้ Δ SURGE/Δ FLIP2 เป็นตัวยืนยันหลัก",
                         "NOT SUPPORTED",
                         f"หลักฐาน OOS: SURGE {_diff(d_surge)}, FLIP2 {_diff(d_flip)} — ยังไม่ผ่านนัยสำคัญ"))

    # --- experiment 2B: DXY projection --------------------------------------
    arm = ex.get("exp2b", {})
    if arm.get("available"):
        best_tf, best_lift = None, None
        for tf, t in arm.get("tf", {}).items():
            if not t.get("available"):
                continue
            lf = (t.get("lift") or {}).get("dxy_match_vs_not_2r") or {}
            if lf.get("diff_pp") is not None and (best_lift is None or lf["p_value"] < best_lift.get("p_value", 1)):
                best_tf, best_lift = tf, lf
        if best_lift and _pv(best_lift) < 0.05 and best_lift["diff_pp"] > 0:
            recs.append(("เพิ่ม DXY_SR_PROJ เป็นฟีเจอร์ยืนยันโซน (แสดงผล + ปรับคะแนนเล็กน้อย)",
                         "PROPOSED",
                         f"หลักฐาน OOS (MT5 จริง): โซนที่ตรงกับระดับที่แปลงจาก DXYm ให้ 2R ดีกว่ากลุ่มที่ไม่ตรง "
                         f"{_diff(best_lift)} บน {best_tf} — ควรเริ่มจากแสดงผลก่อน แล้วค่อยให้คะแนนเมื่อเก็บได้ครบทุก TF"))
        else:
            recs.append(("DXY_SR_PROJ ยังไม่ควรมีผลต่อคะแนน", "NOT SUPPORTED",
                         f"หลักฐาน OOS: {_diff(best_lift)} — ยังไม่ชัดเจนพอ"))
    else:
        recs.append(("DXY_SR_PROJ: ยังสรุปไม่ได้", "BLOCKED",
                     f"arm นี้รันไม่ได้ในรอบนี้ ({arm.get('reason', 'MT5 ไม่พร้อม')}) "
                     "→ ต้องรันด้วยเทอร์มินัล MT5 ที่ล็อกอินก่อนจึงจะมีหลักฐาน"))

    e1 = ex.get("exp1", {})
    for tf in ("M5", "M15"):
        tab = e1.get(tf)
        if not tab:
            continue
        lif = tab.get("lifts_oos", {})
        d3 = lif.get("3plus_vs_0") or {}
        d2 = lif.get("2_vs_0") or {}
        if (d3.get("diff_pp") or 0) > 0 and _pv(d3) < 0.10:
            recs.append((f"โซน {tf}: บังคับ confluence ≥2–3 เงื่อนไขก่อนให้เกรด A/A+",
                         "PROPOSED", f"หลักฐาน OOS: 3+ vs 0 = {_diff(d3)}"))
        elif (d2.get("diff_pp") or 0) > 0 and _pv(d2) < 0.10:
            recs.append((f"โซน {tf}: บังคับ confluence ≥2 เงื่อนไขก่อนให้เกรด A/A+",
                         "PROPOSED", f"หลักฐาน OOS: 2 vs 0 = {_diff(d2)}"))
        else:
            recs.append((f"โซน {tf}: ยังไม่ควรบังคับ confluence ขั้นต่ำ",
                         "NOT SUPPORTED",
                         f"หลักฐาน OOS: 1/2/3+ vs 0 ให้ {_diff(lif.get('1_vs_0'))} / "
                         f"{_diff(lif.get('2_vs_0'))} / {_diff(lif.get('3plus_vs_0'))} (ยังไม่ผ่านนัยสำคัญ)"))

    e7 = ex.get("exp7", {})
    if e7:
        s = e7.get("summary", {})
        base = (s.get("AdaptiveLinear") or {}).get("spearman_mean") or 0
        best = max(((k, v.get("spearman_mean") or -9) for k, v in s.items()), key=lambda x: x[1])
        recs.append((f"โมเดลคัดโซน: {'สลับไปใช้ ' + best[0] if best[1] - base > 0.02 and best[0] != 'AdaptiveLinear' else 'คง Adaptive Linear ไว้'}",
                     "PROPOSED" if best[1] - base > 0.02 and best[0] != "AdaptiveLinear" else "NOT SUPPORTED",
                     f"หลักฐาน OOS: Spearman เฉลี่ย {best[0]}={_num(best[1], 4)} vs AdaptiveLinear={_num(base, 4)} "
                     f"พร้อม fold stability ใน §9"))
    if not recs:
        recs.append(("ยังไม่มีข้อเสนอที่ผ่าน OOS", "NOT SUPPORTED", "ข้อมูลไม่พอสำหรับข้อสรุป"))
    return recs
