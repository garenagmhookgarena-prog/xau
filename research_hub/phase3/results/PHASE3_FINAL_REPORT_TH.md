# PHASE 3 — FINAL REPORT (TH)

> **XAUUSD AI Suite / Research Hub Phase 3** — Final Optimization & Model Artifacts  
> สร้างเมื่อ `2026-12-06T13:19:00.002897+00:00` · รันโดย `phase3/run_phase3.py`  
> ข้อมูล: `C:\ข้อมูลแท่ง` — XAUUSD M5 50,000 แท่ง และ M15 15,000 แท่ง (2024-09 → 2025-09)  
> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — Zone-Only; ทุก artifact อยู่ใน `phase3/results/artifacts/`

## 0. บทสรุปผู้บริหาร

**งานที่ 1 — Ablation & Unified Gate**

- M5: HGB top-20% เด้ง 59.7% (holdout n=591) → gate สั้น **HGB + Fakey/3-Bar + Cascade-safe** เด้ง 88.0% (n=50) → **+28.3 pp** (+18.4…+38.1), p<0.001
- M15: HGB top-20% เด้ง 61.1% (n=229) → gate **HGB + Cascade-safe + SNAP_1** เด้ง 67.9% (n=156) → **+6.8 pp** (-2.9…+16.5), p=0.1672
- **DXY_SR_PROJ ประเมินไม่ได้** ในหน้าต่าง CSV นี้ (ไม่มีประวัติ DXYm ทับซ้อน) — ไม่ใส่ใน gate

**งานที่ 2 — Negative Filters**

- M5: **TL_SWEPT ยืนยันเป็น negative filter** — โซนที่เส้นถูกกวาดเด้ง 34.7% vs 46.6% (**-11.9 pp** (-14.8…-8.9), p<0.001); OOS **-13.5 pp** (-18.2…-8.9), p<0.001, WF: -12.1 pp, 0/5 folds
- M5: ATR ≤1.25× median — **+1.5 pp** (-0.7…+3.8), p=0.1833 (OOS **+2.7 pp** (-0.8…+6.3), p=0.1307, WF: +0.9 pp, 2/5 folds)
- M15: **TL_SWEPT ยืนยันเป็น negative filter** — โซนที่เส้นถูกกวาดเด้ง 33.8% vs 48.1% (**-14.3 pp** (-19.8…-8.8), p<0.001); OOS **-15.5 pp** (-24.1…-6.8), p<0.001, WF: -14.6 pp, 0/5 folds
- M15: ATR ≤1.25× median — **+8.8 pp** (+4.4…+13.2), p<0.001 (OOS **+9.0 pp** (+2.2…+15.9), p=0.0098, WF: +7.2 pp, 4/5 folds)

**งานที่ 3 — Net Expectancy (หลังหัก spread $0.24 + slippage $0.06)**

- M5: baseline +0.091 ATR/ไม้ (PF 1.161) → HGB top20 +0.570 (PF 2.462, n=591) → HGB+Trigger-Negative +1.316 (n=39)
- M15: baseline +0.189 ATR/ไม้ (PF 1.368) → HGB top20 +0.621 (PF 2.555, n=229) → HGB+Trigger-Negative +1.138 (n=14)
- strict gate ให้ตัวเลขสูงมากแต่ n เล็ก (39/14 ไม้) — ใช้เป็นทิศทาง ไม่ใช่หลักฐานสรุป

**งานที่ 4 — Artifacts**

- `hgb_bounce_2atr_m5.joblib` — 8,388 records, base rate 0.390, WF AUC 0.6780, sklearn 1.9.1
- `hgb_bounce_2atr_m15.joblib` — 2,270 records, base rate 0.398, WF AUC 0.6856, sklearn 1.9.1
- `hgb_features_schema.json` (26 features) · `zone_llm_train_v3.jsonl` 7,105 ตัวอย่าง · `zone_llm_test_v3.jsonl` 1,777 ตัวอย่าง (schema errors = 0)

**งานที่ 5 — Accuracy Deep-Dive**

- Threshold sweep M5: top-30% 54.7% → top-5% 63.0% (coverage 4.3%, 6.9 โซน/สัปดาห์)
- Threshold sweep M15: top-30% 59.4% → top-5% 76.7% (1.8 โซน/สัปดาห์)
- FP analysis: top-20% ที่พลาดมี **cascade 2+** สูงกว่า TP +8.9 pp (M5) และ +10.0 pp (M15); **confirm ที่แท่งสัมผัส** ต่ำกว่า -8.2 pp
- Ensemble 0.65×HGB+0.35×MLP: AUC 0.6842 vs HGB 0.6780 (M5, p<0.001) · M15 0.6916 vs 0.6856 (p=0.0780)

**งานที่ 6 — High-Accuracy Signals**

- M5: Nested H4 **+4.0 pp** (+1.0…+7.0), p=0.0082 (OOS **+5.1 pp** (+0.5…+9.6), p=0.0292, WF: +5.3 pp, 5/5 folds) · PD sweep **+4.7 pp** (-3.0…+12.4), p=0.2329 (OOS **+11.9 pp** (-1.3…+25.1), p=0.0778)
- M5: POC **-1.4 pp** (-7.3…+4.6), p=0.6512 · HVN **+0.7 pp** (-2.4…+3.8), p=0.6533 · LVN **+6.7 pp** (+3.8…+9.6), p<0.001 (OOS **+4.9 pp** (+0.3…+9.5), p=0.0388) · London Fix **-2.4 pp** (-6.0…+1.1), p=0.1797 (OOS **-1.1 pp** (-6.8…+4.5), p=0.6962)
- M15: Nested H4 **+10.1 pp** (+4.8…+15.4), p<0.001 (OOS **+19.4 pp** (+11.5…+27.3), p<0.001, WF: +12.8 pp, 3/5 folds) · PD sweep **-2.0 pp** (-13.9…+9.9), p=0.7410 (OOS **-5.7 pp** (-24.8…+13.4), p=0.5597)
- M15: POC **-3.1 pp** (-14.1…+8.0), p=0.5838 · HVN **-0.8 pp** (-6.6…+5.1), p=0.7989 · LVN **+5.3 pp** (-0.2…+10.9), p=0.0586 (OOS **+6.7 pp** (-2.0…+15.5), p=0.1327) · London Fix **-5.3 pp** (-11.5…+0.9), p=0.0942 (OOS **-7.7 pp** (-17.3…+1.9), p=0.1163)

| งาน | ผลตัดสิน |
|---|---|
| 1. Unified gate | M5 **ผ่าน OOS** (88.0%, n=50) · M15 +6.8 pp (ns, n=156) — ต้อง forward test |
| 2. Negative filters | **TL_SWEPT ยืนยัน** ทั้ง 2 TF · ATR compression ยืนยันเฉพาะ M15 |
| 3. Net expectancy | HGB top20 ชนะ baseline ชัดทั้ง 2 TF; strict gate n เล็ก |
| 4. Artifacts | **พร้อมใช้** (2 joblib + schema + JSONL 8,882 ตัวอย่าง) |
| 5. Accuracy | top-5% แม่นสุด (~63%/77%); ensemble ดีขึ้นเล็กน้อยแต่มีนัยสำคัญ M5 |
| 6. New signals | **H4-nested + LVN** เด่น · PD sweep เฉพาะ M5 · POC/HVN/London Fix ไม่ผ่าน |

## 1. ระเบียบวิธี & Data Protocol

| หัวข้อ | รายละเอียด |
|---|---|
| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |
| Causality | โซน/สัญญาณใช้แท่ง ≤ touch; label ใช้แท่ง > touch; trendline ใช้ pivot ที่ confirm แล้ว |
| Split | Dev 60% (2024-09 → 2025-03) สำหรับเลือกสัญญาณ; **Holdout 40% ท้าย (2025-04 → 2025-09)** แตะครั้งเดียว |
| HGB gate | เทรนบน dev เท่านั้น → ทำนาย holdout; dev OOF ใช้ 3-fold expanding ภายใน dev |
| WF metrics | 5-fold expanding walk-forward บนข้อมูลทั้งหมด (ใช้รายงาน accuracy/negative filters) |
| เป้าหมาย | `bounce_2_atr` = +2×ATR(14) ก่อน close-invalidation; รายงาน `bounce_2R` ประกอบ |
| Costs | spread $0.24 + slippage $0.06 = $0.30/ไม้ แปลงเป็น ATR ณ แท่งสัมผัส |
| Monte Carlo | 1,000 รอบ resample แบบมีคืน, max drawdown วัดจาก equity ATR ต่อเนื่อง |

## 2. งานที่ 1 — Ablation & Unified Gate

### 2.1 สัญญาณที่ทดสอบ

| Signal | นิยาม |
|---|---|
| `FAKEY_3BAR` | fakey หรือ 3-bar reversal ที่แท่งสัมผัส |
| `PIN_FAV` | pin bar ไส้ฝั่งที่ต้องการ ≥60% |
| `SNAP_1` | close กลับพ้นทั้งโซนภายใน 1 แท่ง (post-touch) |
| `DELTA_SURGE` | Δ SURGE (close-location proxy) |
| `CASCADE_SAFE` | โซนใกล้พัง <2 โซนใน 24 ชม. |
| `STUCK_SAFE` | ไม่ stuck (มี excursion ≥0.5×ATR) ในแท่งแรก |
| `MITIG_50` | mitigation ≤50% |
| `M15_MITIG_50` | โซน M15 ที่ overlap ล่าสุดมี mitigation ≤50% |
| `DXY_SR_PROJ` | ไม่ประเมิน — ไม่มีประวัติ DXYm ทับซ้อนหน้าต่าง CSV |

### 2.2 ผลรายสัญญาณ (เทรน dev / ยืนยัน holdout)

| TF | Signal | n(dev) | Prec(dev) | lift dev | n(hold) | Prec(hold) | lift hold |
|---|---|---|---|---|---|---|---|
| M5 | FAKEY_3BAR | 81 | 66.7% | 10.2 | 72 | 80.6% | 20.8 |
| M5 | PIN_FAV | 221 | 55.7% | -0.8 | 185 | 62.2% | 2.4 |
| M5 | SNAP_1 | 685 | 59.4% | 3.0 | 547 | 62.0% | 2.2 |
| M5 | DELTA_SURGE | 91 | 65.9% | 9.5 | 98 | 64.3% | 4.6 |
| M5 | CASCADE_SAFE | 450 | 58.0% | 1.6 | 378 | 63.8% | 4.0 |
| M5 | STUCK_SAFE | 722 | 57.8% | 1.3 | 567 | 60.5% | 0.8 |
| M5 | MITIG_50 | 491 | 55.8% | -0.6 | 363 | 63.1% | 3.4 |
| M5 | M15_MITIG_50 | 189 | 60.3% | 3.9 | 175 | 62.3% | 2.6 |
| M15 | FAKEY_3BAR | 21 | 76.2% | 17.7 | 20 | 65.0% | 3.9 |
| M15 | PIN_FAV | 43 | 58.1% | -0.4 | 57 | 61.4% | 0.3 |
| M15 | SNAP_1 | 185 | 62.7% | 4.2 | 195 | 66.2% | 5.0 |
| M15 | DELTA_SURGE | 16 | 93.8% | 35.2 | 12 | 66.7% | 5.5 |
| M15 | CASCADE_SAFE | 171 | 59.1% | 0.5 | 185 | 62.2% | 1.0 |
| M15 | STUCK_SAFE | 188 | 62.8% | 4.2 | 209 | 65.1% | 3.9 |
| M15 | MITIG_50 | 143 | 59.4% | 0.9 | 159 | 59.1% | -2.0 |

> ตัวเลข lift ในตารางเป็น pp เทียบ HGB top-20% ของช่วงเดียวกัน

### 2.3 Greedy gate (เลือกบน dev, วัดบน holdout)

| TF | Step | เพิ่ม | dev n / prec | hold n / prec |
|---|---|---|---|---|
| M5 | 1 | FAKEY_3BAR | 81 / 66.7% | 72 / 80.6% |
| M5 | 2 | CASCADE_SAFE | 50 / 70.0% | 50 / 88.0% |
| M5 | 3 | SNAP_1 | 49 / 71.4% | 50 / 88.0% |
| M15 | 1 | STUCK_SAFE | 188 / 62.8% | 209 / 65.1% |
| M15 | 2 | SNAP_1 | 175 / 65.7% | 189 / 67.7% |
| M15 | 3 | CASCADE_SAFE | 146 / 66.4% | 151 / 69.5% |

### 2.4 Gate สั้นที่แนะนำ

| TF | แบบ | เงื่อนไข | dev n / prec | hold n / prec | hold lift |
|---|---|---|---|---|---|
| M5 | Entry (known at touch) | FAKEY_3BAR + CASCADE_SAFE | 50 / 70.0% | 50 / 88.0% | **+28.3 pp** (+18.4…+38.1), p<0.001 |
| M5 | Short gate | FAKEY_3BAR + CASCADE_SAFE | 50 / 70.0% | 50 / 88.0% | **+28.3 pp** (+18.4…+38.1), p<0.001 |
| M15 | Entry (known at touch) | CASCADE_SAFE | 171 / 59.1% | 185 / 62.2% | **+1.0 pp** (-8.4…+10.4), p=0.8308 |
| M15 | Short gate | CASCADE_SAFE + SNAP_1 | 155 / 63.2% | 156 / 67.9% | **+6.8 pp** (-2.9…+16.5), p=0.1672 |

- M5 holdout AUC ของ HGB = 0.6954; HGB top-20% พื้นฐาน 59.7% (n=591)
- M15 holdout AUC = 0.7068; HGB top-20% พื้นฐาน 61.1% (n=229)
- **สรุป:** gate สั้นของ M5 เพิ่ม precision จาก ~60% เป็น ~88% แต่ n เหลือ 50 ไม้ (CI 76–94%) — ต้อง forward-test ก่อนใช้จริง; M15 ได้ ~68% จาก 61% (n=156)

## 3. งานที่ 2 — Negative Filters (Salvage List)

| TF | Filter | มี filter % | ไม่มี % | Δ full(pp) | Δ OOS(pp) | WF mean | folds + |
|---|---|---|---|---|---|---|---|
| M5 | TL_SWEPT | 34.7% | 46.6% | -11.9 | -13.5 | -12.1 | 0 |
| M5 | ATR_COMPRESSION | 39.4% | 37.9% | 1.5 | 2.7 | 0.9 | 2 |
| M15 | TL_SWEPT | 33.8% | 48.1% | -14.3 | -15.5 | -14.6 | 0 |
| M15 | ATR_COMPRESSION | 42.3% | 33.5% | 8.8 | 9.0 | 7.2 | 4 |

- TL_SWEPT: ครอบ 65.2% ของโซนที่มีเส้น (M5) และ 64.2% (M15)
- ATR compression: ครอบ 70.5% (M5) / 71.5% (M15)
- **สรุป:** TL_SWEPT ใช้เป็น negative filter ได้ทั้ง M5/M15 (WF ลบ 5/5); ATR compression เป็น positive filter เฉพาะ M15 (WF +7.2 pp, 4/5) — M5 ไม่ผ่าน

## 4. งานที่ 3 — Net Expectancy & Monte Carlo

### 4.1 กติกาจำลอง

- Entry = ref ที่แท่งสัมผัส (จุดลึกสุดของโซน) · Stop = close-invalidate โซน (±0.2×ATR) · TP = +1.5×ATR · Horizon 48 แท่ง M5 / 32 แท่ง M15
- ต้นทุน $0.30/ไม้ แปลงเป็น ATR ณ แท่งสัมผัส; ตัวเลขเป็น **gross − cost**
- Caveat: entry ที่ ref เป็น optimistic fill; ไม่มี slippage แบบไม่สมมาตร/swap

### 4.2 ผล OOS 40% ท้าย

| TF | Cohort | n | Net win% | Net exp (ATR) | Net PF | MaxDD | MC mean p5 | MC mean p95 | MC MaxDD p95 |
|---|---|---|---|---|---|---|---|---|---|
| M5 | BASELINE_ALL | 3356 | 48.2 | 0.0908 | 1.161 | 71.2 | 0.0419 | 0.1394 | 116.668 |
| M5 | HGB_TOP20 | 591 | 70.6 | 0.5702 | 2.462 | 18.24 | 0.4601 | 0.6644 | 25.8085 |
| M5 | HGB_TOP20_TRIGGER | 72 | 90.3 | 1.1211 | 11.136 | 2.59 | 0.9607 | 1.2598 | 3.7445 |
| M5 | HGB_TOP20_NEG | 260 | 72.7 | 0.6665 | 3.067 | 5.16 | 0.5466 | 0.7823 | 8.9835 |
| M5 | HGB_TOP20_TRIGGER_NEG | 39 | 97.4 | 1.316 | 70.922 | 0.73 | 1.2102 | 1.3822 | 0.734 |
| M15 | BASELINE_ALL | 908 | 49.3 | 0.1888 | 1.368 | 12.81 | 0.1175 | 0.2619 | 30.9657 |
| M15 | HGB_TOP20 | 229 | 72.1 | 0.6213 | 2.555 | 12.06 | 0.4511 | 0.7746 | 18.6157 |
| M15 | HGB_TOP20_TRIGGER | 20 | 75.0 | 0.9049 | 6.714 | 1.44 | 0.5806 | 1.2122 | 2.2549 |
| M15 | HGB_TOP20_NEG | 98 | 76.5 | 0.7856 | 3.606 | 2.85 | 0.5843 | 0.9771 | 7.3518 |
| M15 | HGB_TOP20_TRIGGER_NEG | 14 | 85.7 | 1.1381 | 16.211 | 0.73 | 0.8301 | 1.4203 | 1.463 |

- MC = 1,000 รอบ resample; p5/p95 คือช่วงความเชื่อมั่นของค่าเฉลี่ย/DD
- **หมายเหตุ:** strict gate (HGB+trigger−negatives) ให้ expectancy สูงมากแต่มีเพียง 39 (M5) / 14 (M15) ไม้ → ใช้เป็นหลักฐานเชิงทิศทางเท่านั้น

## 5. งานที่ 4 — Artifacts พร้อมใช้

| TF | ไฟล์ | ขนาด | n train | base rate | WF AUC | ช่วงเทรน |
|---|---|---|---|---|---|---|
| M5 | `artifacts/hgb_bounce_2atr_m5.joblib` | 93.7 KB | 8388 | 0.390 | 0.678 | 2024-09-08 → 2025-07-11 |
| M15 | `artifacts/hgb_bounce_2atr_m15.joblib` | 67.5 KB | 2270 | 0.398 | 0.6856 | 2024-10-03 → 2025-07-11 |

- Feature schema: `artifacts/hgb_features_schema.json` — 26 features (ลำดับเดียวกับ `hub.models.feature_row`)
- LLM dataset v3: train **7,105** / test **1,777** ตัวอย่าง (schema errors 0); payload ตรง schema v3 + label `bounce_2_atr`
- JSONL เป็น chat format (system/user/assistant) พร้อมรันกับ `train_zone_llm_unsloth.py`
- โมเดล joblib เป็น dict `{model, metadata}` — metadata มี features, ช่วงเทรน, base rate, AUC, seed

## 6. งานที่ 5 — Accuracy Deep-Dive

### 6.1 Threshold Sweep (walk-forward OOS)

| TF | Cut | n | Coverage % | Precision (95% CI) | Lift pp | โซน/สัปดาห์ |
|---|---|---|---|---|---|---|
| M5 | Top 30% | 2064 | 29.5 | 54.7% (52.5–56.8) | 15.9 | 47.3 |
| M5 | Top 20% | 1356 | 19.4 | 57.2% (54.6–59.8) | 18.4 | 31.1 |
| M5 | Top 15% | 970 | 13.9 | 59.6% (56.5–62.6) | 20.8 | 22.2 |
| M5 | Top 10% | 608 | 8.7 | 62.7% (58.8–66.4) | 23.9 | 13.9 |
| M5 | Top 5% | 303 | 4.3 | 63.0% (57.5–68.3) | 24.2 | 6.9 |
| M15 | Top 30% | 534 | 28.2 | 59.4% (55.1–63.4) | 18.9 | 13.3 |
| M15 | Top 20% | 329 | 17.4 | 65.7% (60.4–70.6) | 25.2 | 8.2 |
| M15 | Top 15% | 238 | 12.6 | 68.5% (62.3–74.1) | 28.0 | 5.9 |
| M15 | Top 10% | 146 | 7.7 | 70.5% (62.7–77.3) | 30.0 | 3.6 |
| M15 | Top 5% | 73 | 3.9 | 76.7% (65.8–84.9) | 36.2 | 1.8 |

- base rate: M5 38.8% · M15 40.5%
- จุดสมดุลแนะนำ: M5 top-10–15% (60–63%, ~14–22 โซน/สัปดาห์); M15 top-10% (70.5%, ~3.6/สัปดาห์)

### 6.2 False-Positive Error Analysis (top-20%)

**M5: FP 580 / 1356 (42.8%)**
**M15: FP 113 / 329 (34.3%)**
| TF | Feature | TP %/mean | FP %/mean | FP − TP |
|---|---|---|---|---|
| M5 | trend_aligned | 39.8% | 39.7% | -0.1 |
| M5 | delta_surge | 15.7% | 11.2% | -4.5 |
| M5 | confirm_touch | 14.4% | 6.2% | -8.2 |
| M5 | pin_fav | 29.9% | 28.1% | -1.8 |
| M5 | cascade_2plus | 35.1% | 44.0% | +8.9 |
| M5 | stuck_1 | 3.0% | 7.4% | +4.4 |
| M5 | is_demand | 64.4% | 62.4% | -2.0 |
| M5 | session_ny_NY | 32.3% | 33.8% | +1.5 |
| M5 | session_ny_ASIA | 44.6% | 41.6% | -3.0 |
| M5 | vol_high | 22.4% | 22.6% | +0.2 |
| M5 | approach_fast | 18.4% | 14.8% | -3.6 |
| M5 | mitigation_pct | 41.310 | 43.098 | +1.788 |
| M5 | rel_atr | 0.999 | 1.013 | +0.014 |
| M5 | bar_range_atr | 1.428 | 1.294 | -0.134 |
| M5 | width_atr | 0.790 | 0.750 | -0.040 |
| M5 | atr | 2.226 | 2.210 | -0.016 |
| M5 | reject_atr | 0.654 | 0.573 | -0.081 |
| M5 | top FP hour (04-07) | — | — | — |
| M15 | trend_aligned | 34.7% | 33.6% | -1.1 |
| M15 | delta_surge | 9.3% | 6.2% | -3.1 |
| M15 | confirm_touch | 13.4% | 7.1% | -6.3 |
| M15 | pin_fav | 25.9% | 30.1% | +4.2 |
| M15 | cascade_2plus | 14.8% | 24.8% | +10.0 |
| M15 | stuck_1 | 2.8% | 13.3% | +10.5 |
| M15 | is_demand | 75.5% | 69.9% | -5.6 |
| M15 | session_ny_NY | 26.4% | 28.3% | +1.9 |
| M15 | session_ny_ASIA | 51.4% | 50.4% | -1.0 |
| M15 | vol_high | 8.3% | 7.1% | -1.2 |
| M15 | approach_fast | 37.0% | 18.6% | -18.4 |
| M15 | mitigation_pct | 39.294 | 36.954 | -2.340 |
| M15 | rel_atr | 0.889 | 0.896 | +0.007 |
| M15 | bar_range_atr | 1.643 | 1.367 | -0.276 |
| M15 | width_atr | 0.753 | 0.726 | -0.027 |
| M15 | atr | 3.779 | 3.839 | +0.060 |
| M15 | reject_atr | 0.678 | 0.513 | -0.165 |
| M15 | top FP hour (00-03) | — | — | — |

- FP มี **cascade 2+** และ **stuck bar 1** สูงกว่า TP ชัด; **confirmation ที่แท่งสัมผัส** มีต่ำกว่า → ตรงกับ gate/negative filter ที่แนะนำ

### 6.3 Ensemble HGB + MLP

| TF | AUC HGB | AUC MLP | AUC ENS | P@10 HGB | P@10 ENS | P@20 HGB | P@20 ENS | ΔAUC | CI lo | CI hi | p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M5 | 0.678 | 0.6782 | 0.6842 | 60.8% (57.1–64.4) | 64.0% (59.9–67.8) | 56.9% (54.3–59.5) | 57.9% (55.1–60.6) | 0.0062 | 0.0035 | 0.009 | p<0.001 |
| M15 | 0.6856 | 0.6744 | 0.6916 | 68.4% (61.5–74.6) | 73.2% (65.2–79.9) | 62.5% (57.6–67.3) | 64.5% (59.2–69.4) | 0.0061 | -0.0005 | 0.0126 | p=0.0780 |

- Ensemble ดีกว่า HGB เล็กน้อยแต่สม่ำเสมอ (M5 มีนัยสำคัญ; M15 p=0.078) — ใช้เป็นตัวเลือกเสริม ไม่ใช่ตัวแทน HGB

## 7. งานที่ 6 — High-Accuracy Market Signals

| TF | Signal | n | มี vs ไม่มี | Δ full | Δ OOS | WF mean | folds + |
|---|---|---|---|---|---|---|---|
| M5 | nested.h1 | 2722 | 40.9% vs 38.0% | +2.9 | +3.3 | 2.8 | 4/5 |
| M5 | nested.h4 | 1241 | 42.4% vs 38.4% | +4.0 | +5.1 | 5.3 | 5/5 |
| M5 | pd_sweep.all | 163 | 43.6% vs 38.9% | +4.7 | +11.9 | 7.5 | 4/5 |
| M5 | pw_sweep.all | 69 | 34.8% vs 39.0% | -4.2 | +1.0 | 0.5 | 2/3 |
| M5 | poc.all | 263 | 37.6% vs 39.0% | -1.4 | -1.5 | -2.6 | 2/5 |
| M5 | hvn.all | 1137 | 39.6% vs 38.9% | +0.7 | +0.9 | 0.6 | 3/5 |
| M5 | lvn.all | 1308 | 44.6% vs 37.9% | +6.7 | +4.9 | 7.7 | 5/5 |
| M5 | london_fix.all | 778 | 36.8% vs 39.2% | -2.4 | -1.1 | -2.4 | 2/5 |
| M15 | nested.h1 | 902 | 43.6% vs 37.4% | +6.2 | +9.3 | 5.8 | 4/5 |
| M15 | nested.h4 | 414 | 48.1% vs 38.0% | +10.1 | +19.4 | 12.8 | 3/5 |
| M15 | pd_sweep.all | 66 | 37.9% vs 39.9% | -2.0 | -5.7 | -0.2 | 1/2 |
| M15 | pw_sweep.all | 31 | 25.8% vs 40.0% | -14.2 | -10.5 | -7.9 | 0/1 |
| M15 | poc.all | 76 | 36.8% vs 39.9% | -3.1 | -2.6 | 0.8 | 1/4 |
| M15 | hvn.all | 314 | 39.2% vs 39.9% | -0.8 | -1.2 | -0.4 | 3/5 |
| M15 | lvn.all | 368 | 44.3% vs 39.0% | +5.3 | +6.7 | 9.7 | 5/5 |
| M15 | london_fix.all | 259 | 35.1% vs 40.4% | -5.3 | -7.7 | -1.7 | 3/5 |

### 7.1 อ่านผลรายสัญญาณ

- **HTF–LTF Nested:** H4 nested แข็งสุด — M5 **+5.1 pp** (+0.5…+9.6), p=0.0292 OOS, WF: +5.3 pp, 5/5 folds; M15 OOS **+19.4 pp** (+11.5…+27.3), p<0.001. H1 nested บวกเล็กน้อย (~+3–9 pp)
- **PDH/PDL Sweep Reclaim:** M5 **+11.9 pp** (-1.3…+25.1), p=0.0778 OOS (WF +7.5, 4/5) แต่ M15 **-5.7 pp** (-24.8…+13.4), p=0.5597 → ใช้เฉพาะ M5
- **PWH/PWL Sweep Reclaim:** ไม่ผ่าน — M5 **-4.2 pp** (-15.5…+7.1), p=0.4632, M15 **-14.2 pp** (-29.7…+1.3), p=0.0730
- **Volume Profile:** POC/HVN ไม่มี edge (ทั้งคู่ ~0); **LVN เด้งสูงกว่า** M5 **+6.7 pp** (+3.8…+9.6), p<0.001 (OOS **+4.9 pp** (+0.3…+9.5), p=0.0388, WF: +7.7 pp, 5/5 folds) — ตรงข้ามสมมติฐาน HVN/POC
- **London Fix ±30m:** ไม่ผ่าน — M5 **-2.4 pp** (-6.0…+1.1), p=0.1797, M15 **-5.3 pp** (-11.5…+0.9), p=0.0942 (OOS **-7.7 pp** (-17.3…+1.9), p=0.1163)
- Nested counts: M5 H1 2,722 / H4 1,241; M15 H1 902 / H4 414

## 8. ข้อเสนอการนำไปใช้ (ยังไม่แตะ `app/`)

1. **Entry gate M5:** `HGB_top20 AND Fakey/3-Bar AND NOT cascade_2plus` — precision ~88% บน holdout แต่ n=50 → ต้อง paper-trade/forward test 3–6 เดือนก่อน
2. **Entry gate M15:** `HGB_top20 AND NOT cascade_2plus` (SNAP_1 ใช้ได้เฉพาะเป็น in-trade monitoring)
3. **Negative filters:** ใช้กับทุก TF — ตัด TL_SWEPT; M15 เพิ่ม ATR >1.25×median
4. **New signals:** เพิ่ม H4-nested เป็น context feature; LVN เป็น exploratory (ต้องยืนยันซ้ำ)
5. **Accuracy UI:** ใช้ top-10% เป็นโหมด 'แม่นสุด' และ top-20% เป็น 'สมดุล' ตามตาราง 6.1
6. **Model artifacts:** โหลด `hgb_bounce_2atr_*.joblib` ผ่าน `{model, metadata}`; ต้องเช็ค feature order กับ `hgb_features_schema.json`

## 9. ข้อจำกัด (Honest Limits)

1. **Holdout ซ้ำกับการเลือก?** เลือกสัญญาณ/ลำดับบน dev 60% แล้ววัด holdout 40% ครั้งเดียว; แต่ gate สั้นถูกเลือกจาก dev drop-one — ยังต้อง final forward test
2. **n ของ gate สั้นเล็กมาก** (M5 50, M15 156) — CI กว้าง; ห้ามใช้ตัวเลข 88% เป็นความจริงถาวร
3. **SNAP_1/STUCK_1 ใช้แท่ง +1** — ไม่ใช่ข้อมูล ณ แท่งสัมผัส; entry gate M15 จึงแยกเป็น entry-at-touch (CASCADE อย่างเดียว) กับ short gate
4. **DXY ไม่มีข้อมูลทับซ้อน** หน้าต่าง CSV; DXY_SR_PROJ ถูกตัดออกจาก gate ทั้งหมด
5. **Simulation entry ที่ ref** เป็น optimistic fill; ไม่มี spread/slippage ไม่สมมาตร และไม่มี swap — net expectancy จึงเป็น relative comparison
6. **HTF nested zone** ใช้ H1/H4 จาก CSV ชุดเดียวกัน; การ overlap ≥50% เป็น proxy ไม่ใช่การ align HTF/LTF แบบ production
7. **Volume Profile** ใช้ close-price histogram ถ่วง tick volume ไม่ใช่ profile bid/ask จริง; LVN positive อาจเป็นผลของความผันผวนต่ำ/โซนกว้าง
8. **Multiple comparisons:** งานที่ 6 ทดสอบ 7 signals × 2 TF; p ใกล้ 0.05 ควรถือว่า exploratory

## 10. ไฟล์ที่ส่งมอบ

| ไฟล์ | เนื้อหา |
|---|---|
| `phase3/results/PHASE3_FINAL_REPORT_TH.md` | รายงานนี้ |
| `phase3/results/phase3_summary.json` | ตัวเลขดิบทุกงาน |
| `phase3/results/csv/phase3_job1_ablation.csv` | ablation รายสัญญาณ |
| `phase3/results/csv/phase3_job5_threshold_sweep.csv` | threshold sweep |
| `phase3/results/csv/phase3_job6_new_signals.csv` | สรุปสัญญาณใหม่ |
| `phase3/results/artifacts/hgb_bounce_2atr_m5.joblib` | HGB M5 + metadata |
| `phase3/results/artifacts/hgb_bounce_2atr_m15.joblib` | HGB M15 + metadata |
| `phase3/results/artifacts/hgb_features_schema.json` | 26 features |
| `phase3/results/artifacts/zone_llm_train_v3.jsonl` | LLM train (chat format) |
| `phase3/results/artifacts/zone_llm_test_v3.jsonl` | LLM test |

> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — รออนุมัติก่อนนำ gate/negative filters ไปใช้
