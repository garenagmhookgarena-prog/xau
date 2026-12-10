# Phase 2 — Batch 1 Summary (ข้อ 1–4)

> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS
> สร้างเมื่อ `2026-12-06T12:05:34.054024+00:00` · รันโดย `phase2/run_phase2_batch1.py`
> ข้อมูล: `C:\ข้อมูลแท่ง` (M5 50,000 แท่ง → 8,388 โซน; M15 15,000 แท่ง → 2,270 โซน)
> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกอย่างเป็นข้อเสนอ (`PROPOSED` / `NOT SUPPORTED`)

> ตัวเลขทุกตัวในรายงานนี้ถูกอ่านจาก `phase2_batch_1.json` โดยตรง ไม่มีการพิมพ์มือ; ทุกอัตรามี Wilson 95% CI และการเทียบกลุ่มใช้ two-proportion z-test (การเทียบ AUC ใช้ paired bootstrap 1,000 รอบ)

## 0. บทสรุปผู้บริหาร (Executive Summary)

**ข้อ 1 — เปลี่ยน Target เป็น `bounce_2_atr` (M5 50,000 แท่ง, 5 folds):**

- HGB ใหม่ทำ **AUC = 0.678** (M5) และ **0.6856** (M15) — เหนือโมเดลเดิมที่เทรน `mfe_r` (0.6379 / 0.6362) อย่างมีนัยสำคัญ: **ΔAUC = +0.040** (M5, 95% CI 0.029…0.051, p=0.001) และ **+0.050** (M15, CI 0.025…0.073, p=0.001)
- Precision@top-20% ของ `bounce_2_atr`: **57.2%** (M5, base 38.8%) และ **65.7%** (M15, base 40.5%) → lift **+18.4 pp** (95% CI 15.5…21.3, p<0.001) / **+25.2 pp** (95% CI 19.6…30.8, p<0.001)
- **อคติความกว้างโซนหายไปจริง**: โมเดลเดิมเลือกโซนแคบ (ความกว้างเฉลี่ย top-20% = 0.405×ATR เทียบฐาน 0.572×ATR, Spearman กับความกว้าง = -0.1455) ส่วนโมเดลใหม่กระจายไปโซนกว้างขึ้น (0.773×ATR) และสัดส่วน importance ของ `width_atr` ลดจาก 19.59% เหลือ 1.51%

**ข้อ 2 — แยก Pre-Zone Score vs Live Touch Trigger (OOS):**

- M5: กลุ่ม **BOTH** (Pre-Zone + Trigger) เด้ง ≥2×ATR **70.8% (59.5–80.1, n=72)** เทียบ **NEITHER** 35.6% → **+35.2 pp** (95% CI 24.6…45.8, p<0.001)
- Trigger เพิ่มอะไรเหนือ Pre-Zone อย่างมีนัยสำคัญที่ M5: **+13.2 pp** (95% CI 2.1…24.2, p=0.0197); ที่ M15 ไม่พอ (n=10): **+15.4 pp** (95% CI -10.2…41.0, p=0.2378)
- Pre-Zone เดี่ยว ๆ ก็แข็ง: PREZONE_ONLY 57.7% (M5) / 64.6% (M15) เทียบ NEITHER 35.6% / 36.4%
- MT5 (ข้อมูลจริงนอกช่วงเทรน, มี DXY): DXY ตรงกับโซนแค่ 15.9% ทำให้ Pre-Zone ครบ 3 เงื่อนไขเหลือ n=3 → **ยังสรุปไม่ได้** (underpowered) แต่ PREZONE_ONLY n=38 ให้ 65.8%

**ข้อ 3 — Schema `xauusd-zone-llm` v3:** ออกแบบ payload/prompt/dataset ใหม่ครบ (9 ตัวอย่างจริงจาก OOS) พร้อม JSON Schema และ label rule ใหม่ที่อิง `bounce_2_atr` — สถานะ `PROPOSED` (ยังไม่แตะ `app/`)

**ข้อ 4 — Tick-Rule Delta Collector:** สคริปต์เก็บรายวันทดสอบกับ MT5 จริงแล้ว (8 ไฟล์-วัน, 1,617,898 ticks ใน TF M5, build 6306); ค่า Spearman(proxy, tick-rule) = **0.71–0.776** สอดคล้องกับ Phase 1 (0.728) → พร้อมเดินสะสมข้อมูลรายวัน — สถานะ `PROPOSED / READY`

| ข้อ | สถานะ | หลักฐานย่อ |
|---|---|---|
| 1. HGB ทาย `bounce_2_atr` | **PROPOSED** | AUC 0.678 (M5) / 0.6856 (M15), lift +18.4 / +25.2 pp, ΔAUC vs target เดิม +0.040 / +0.050 |
| 2. Pre-Zone + Touch Trigger | **PROPOSED (M5)** / **NOT SUPPORTED (increment M15)** | BOTH 70.8% vs NEITHER 35.6%; increment M15 +15.4 pp ไม่มีนัยสำคัญ (n=10) |
| 3. LLM Schema v3 | **PROPOSED** | schema + prompt + 9 samples + label rule ใหม่ |
| 4. Tick-Rule Delta Store | **PROPOSED / READY** | 8 ไฟล์-วันจริง, rho 0.71–0.78, idempotent |

## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)

| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |
|---|---|
| Timezone | แปลง server EET/EEST → UTC ด้วยกฎ EU-DST ตัวเดียวกับ Phase 1 (`hub.core.server_to_utc`); session/TF ทั้งหมดคิดบน UTC |
| Causality | โซนสร้างจากแท่ง ≤ k, first-touch เท่านั้น, label ใช้แท่ง > touch; invalidation (close หลุดโซน) ชนะเป้าหมายในแท่งเดียวกัน |
| Walk-forward | expanding window 5 folds (block 0 = train แรก, block 1–5 = OOS ตามเวลา) — ไม่มีการ shuffle |
| Target ใหม่ | `bounce_2_atr` = ราคาวิ่ง ≥ 2×ATR(14) ก่อนถูก invalidation ภายใน 4 ชม. (M5) / 8 ชม. (M15) |
| R (อ้างอิง) | `R = max(ความกว้างโซน, 0.5×ATR)` — ยังรายงาน `bounce_2r` คู่กันเพื่อความต่อเนื่องกับ Phase 1 |
| สถิติ | Wilson 95% CI ต่อกลุ่ม, two-proportion z-test สำหรับผลต่าง, paired bootstrap (1,000 รอบ) สำหรับ ΔAUC |
| Delta | CSV = CLOSE_LOCATION_PROXY (ไม่มี tick); MT5 arm ใช้ proxy เดิมเพื่อเทียบกับ Phase 1; ข้อ 4 เก็บ tick จริงเพื่อทดแทนในอนาคต |
| DXY | ใช้ `DXYm` จริงจาก MT5 เท่านั้น; ถ้า projection ไม่ valid ถือว่าไม่ match (ไม่เดา) |

> **ทำไมต้องเปลี่ยน target:** `mfe_r` หารด้วย `R` ซึ่งมีส่วนประกอบความกว้างโซน → โซนแคบได้ค่า r สูงง่าย ทำให้โมเดลเรียนรู้ "โซนแคบ = ดี" ซึ่งเป็นอคติเชิงกลไก ไม่ใช่คุณภาพโซน `bounce_2_atr` วัดเป็นหน่วย ATR จึงไม่ผูกกับความกว้าง

## 2. ข้อ 1 — HGB ทาย `bounce ≥ 2×ATR` (Walk-Forward 5 Folds)

เทรน 3 โมเดลบน features ชุดเดียวกับ Phase 1 (26 ฟีเจอร์ + ICT confluence) เพื่อแยกผลของ target ออกจากผลของฟีเจอร์:

| โมเดล | Target | บทบาท |
|---|---|---|
| `HGB_CLS_BOUNCE_2ATR` | classification `bounce_2_atr` | **โมเดลใหม่ที่เสนอ** |
| `HGB_CLS_BOUNCE_2R` | classification `bounce_2r` | อ้างอิง (target ยังผูก R) |
| `HGB_REG_MFE_R` | regression `mfe_r` | **โมเดลเดิมของ Phase 1** |

### M5 — 50,000 แท่ง, 8,388 โซน (2024-09-08 → 2025-09-30, OOS = 6,990 โซน)

**ผลรวม OOS (pooled จาก 5 folds):**

| โมเดล | AUC(2ATR) | P@top20 | 95% CI | Lift vs base | p | Spearman(2ATR) | Spearman(width) | ความกว้างเฉลี่ย top20 (×ATR) |
|---|---|---|---|---|---|---|---|---|
| **HGB cls → bounce_2_atr** | 0.678 | 57.2% | 54.6–59.8 | +18.4 pp | p<0.001 | 0.3005 | 0.3852 | 0.773 |
| HGB cls → bounce_2r | 0.6565 | 56.9% | 54.2–59.5 | +18.0 pp | p<0.001 | 0.2643 | 0.0124 | 0.487 |
| HGB reg → mfe_r (เดิม) | 0.6379 | 53.8% | 51.1–56.5 | +15.0 pp | p<0.001 | 0.2328 | -0.1455 | 0.405 |

ฐาน (base) ของ `bounce_2_atr` = **38.8%** (CI 37.7–40.0), `bounce_2r` = 50.4%

**ผลราย fold (AUC บน `bounce_2_atr`):**

| Fold | Train | Test | AUC cls-2ATR | AUC cls-2R | AUC reg-mfe | P@20 (cls-2ATR) | Base 2ATR |
|---|---|---|---|---|---|---|---|
| 1 | 1398 | 1398 | 0.6797 | 0.6638 | 0.6399 | 60.1% | 38.1% |
| 2 | 2796 | 1398 | 0.6537 | 0.6441 | 0.6278 | 53.6% | 40.1% |
| 3 | 4194 | 1398 | 0.6678 | 0.6272 | 0.6122 | 57.0% | 38.9% |
| 4 | 5592 | 1398 | 0.7022 | 0.6641 | 0.6402 | 60.1% | 38.5% |
| 5 | 6990 | 1398 | 0.6919 | 0.6863 | 0.6695 | 56.2% | 38.6% |

**Paired bootstrap ของ ΔAUC (1,000 รอบ):**

| การเทียบ | AUC A | AUC B | ΔAUC | 95% CI | p |
|---|---|---|---|---|---|
| cls-2ATR vs reg-mfe_r | 0.678 | 0.6379 | +0.040 | 0.029…0.051 | p=0.001 |
| cls-2ATR vs cls-2R | 0.678 | 0.6565 | +0.021 | 0.013…0.031 | p=0.001 |

> p ในการทดสอบ bootstrap มีพื้น 0.001 จากการสุ่ม 1,000 รอบ → `p=0.001` หมายถึง ≤ 0.001

**Permutation importance (% ของผลรวม, เฉลี่ย 5 folds):**

| Feature | cls → 2ATR | reg → mfe_r |
|---|---|---|
| depth | 52.65 | 51.33 |
| reject_atr | 27.15 | 23.1 |
| delta_surge | 5.82 | 2.77 |
| is_demand | 1.75 | 0.19 |
| approach_maxrng3 | 1.72 | 0.19 |
| width_atr | 1.51 | 19.59 |
| log_age_hours | 1.5 | 0.71 |
| bar_range_atr | 1.28 | 0.72 |
| delta_absorption | 0.92 | 0.32 |
| sweep | 0.16 | 0.29 |

> ค่า importance ติดลบเล็กน้อย = การสลับค่านั้นแล้ว metric ไม่แย่ลง (สัญญาณรบกวน) ไม่ได้แปลว่า feature นั้นให้ผลลบ; ค่าที่ใกล้ 0 หมายถึงโมเดลไม่ได้ใช้ feature นั้นเป็นหลัก

**ความแม่นยำแยกตามความกว้างโซน:** (ฐาน 2ATR สูงขึ้นตามความกว้าง — เป็นคุณสมบัติจริงของข้อมูล ไม่ใช่ผลของโมเดล: 33.5% → 58.8%)

| ช่วงความกว้าง | n | base 2ATR | cls-2ATR | reg-mfe |
|---|---|---|---|---|
| 0-0.5 ATR | 3649 | 33.5% | 57.9% | 52.4% |
| 0.5-1 ATR | 2483 | 42.5% | 55.4% | 57.3% |
| 1-1.5 ATR | 693 | 48.6% | 57.1% | n/a |
| 1.5-10 ATR | 165 | 58.8% | 64.1% | n/a |

**Calibration ของ P(bounce_2_atr)** (10 quantile bins):

| ช่วง prob | n | prob เฉลี่ย | อัตราจริง |
|---|---|---|---|
| 0.0278–0.1312 | 699 | 0.0811 | 8.4% |
| 0.1312–0.235 | 699 | 0.1846 | 20.0% |
| 0.235–0.2982 | 699 | 0.2678 | 32.0% |
| 0.2982–0.3497 | 699 | 0.3244 | 35.9% |
| 0.3497–0.3977 | 699 | 0.374 | 37.9% |
| 0.3977–0.4435 | 699 | 0.4203 | 41.2% |
| 0.4435–0.4892 | 699 | 0.4658 | 49.1% |
| 0.4892–0.5447 | 699 | 0.5164 | 49.6% |
| 0.5447–0.6188 | 699 | 0.5766 | 53.1% |
| 0.6188–0.9495 | 699 | 0.7191 | 60.8% |

**อ่านผล M5:** โมเดลใหม่จัดอันดับโซนได้ดีขึ้นชัดเจน และไม่ใช้ "ความกว้างโซน" เป็นทางลัดอีกต่อไป — ดูตัวเลข: AUC 0.678 (M5), P@top20 57.2% เทียบฐาน 38.8%, สัดส่วน `width_atr` 19.6% → 1.5%

### M15 — 15,000 แท่ง, 2,270 โซน (2024-10-03 → 2025-09-30, OOS = 1,892 โซน)

**ผลรวม OOS (pooled จาก 5 folds):**

| โมเดล | AUC(2ATR) | P@top20 | 95% CI | Lift vs base | p | Spearman(2ATR) | Spearman(width) | ความกว้างเฉลี่ย top20 (×ATR) |
|---|---|---|---|---|---|---|---|---|
| **HGB cls → bounce_2_atr** | 0.6856 | 65.7% | 60.4–70.6 | +25.2 pp | p<0.001 | 0.3156 | 0.3676 | 0.744 |
| HGB cls → bounce_2r | 0.6464 | 58.2% | 52.8–63.4 | +17.7 pp | p<0.001 | 0.249 | -0.0143 | 0.442 |
| HGB reg → mfe_r (เดิม) | 0.6362 | 55.8% | 50.4–61.1 | +15.3 pp | p<0.001 | 0.2315 | -0.1435 | 0.394 |

ฐาน (base) ของ `bounce_2_atr` = **40.5%** (CI 38.3–42.7), `bounce_2r` = 52.4%

**ผลราย fold (AUC บน `bounce_2_atr`):**

| Fold | Train | Test | AUC cls-2ATR | AUC cls-2R | AUC reg-mfe | P@20 (cls-2ATR) | Base 2ATR |
|---|---|---|---|---|---|---|---|
| 1 | 378 | 378 | 0.5989 | 0.5759 | 0.5849 | 54.7% | 41.8% |
| 2 | 756 | 379 | 0.6888 | 0.6739 | 0.6514 | 70.4% | 41.7% |
| 3 | 1135 | 378 | 0.7146 | 0.6517 | 0.6363 | 76.2% | 43.1% |
| 4 | 1513 | 378 | 0.7475 | 0.7233 | 0.7063 | 67.6% | 38.1% |
| 5 | 1891 | 379 | 0.6877 | 0.6199 | 0.6115 | 61.0% | 37.7% |

**Paired bootstrap ของ ΔAUC (1,000 รอบ):**

| การเทียบ | AUC A | AUC B | ΔAUC | 95% CI | p |
|---|---|---|---|---|---|
| cls-2ATR vs reg-mfe_r | 0.6856 | 0.6362 | +0.050 | 0.025…0.073 | p=0.001 |
| cls-2ATR vs cls-2R | 0.6856 | 0.6464 | +0.039 | 0.018…0.062 | p=0.002 |

> p ในการทดสอบ bootstrap มีพื้น 0.001 จากการสุ่ม 1,000 รอบ → `p=0.001` หมายถึง ≤ 0.001

**Permutation importance (% ของผลรวม, เฉลี่ย 5 folds):**

| Feature | cls → 2ATR | reg → mfe_r |
|---|---|---|
| depth | 52.47 | 48.81 |
| reject_atr | 18.08 | 22.47 |
| approach_maxrng3 | 7.5 | 0.0 |
| rel_atr | 6.37 | 0.98 |
| is_demand | 4.84 | -0.05 |
| log_age_hours | 2.12 | -0.49 |
| sweep | 0.96 | 0.24 |
| approach_net3 | 0.86 | -0.32 |
| width_atr | -2.97 | 22.11 |
| bar_range_atr | 0.31 | 0.97 |
| conf_wyckoff | 0.15 | 0.74 |

> ค่า importance ติดลบเล็กน้อย = การสลับค่านั้นแล้ว metric ไม่แย่ลง (สัญญาณรบกวน) ไม่ได้แปลว่า feature นั้นให้ผลลบ; ค่าที่ใกล้ 0 หมายถึงโมเดลไม่ได้ใช้ feature นั้นเป็นหลัก

**ความแม่นยำแยกตามความกว้างโซน:** (ฐาน 2ATR สูงขึ้นตามความกว้าง — เป็นคุณสมบัติจริงของข้อมูล ไม่ใช่ผลของโมเดล: 34.8% → 57.4%)

| ช่วงความกว้าง | n | base 2ATR | cls-2ATR | reg-mfe |
|---|---|---|---|---|
| 0-0.5 ATR | 1003 | 34.8% | 71.2% | 56.1% |
| 0.5-1 ATR | 649 | 45.5% | 57.6% | 54.7% |
| 1-1.5 ATR | 186 | 48.9% | 68.6% | n/a |
| 1.5-10 ATR | 54 | 57.4% | 81.0% | n/a |

**Calibration ของ P(bounce_2_atr)** (10 quantile bins):

| ช่วง prob | n | prob เฉลี่ย | อัตราจริง |
|---|---|---|---|
| 0.038–0.1312 | 190 | 0.0947 | 10.0% |
| 0.1312–0.2118 | 189 | 0.1712 | 25.4% |
| 0.2118–0.2816 | 189 | 0.2516 | 28.6% |
| 0.2816–0.3381 | 189 | 0.3099 | 37.6% |
| 0.3381–0.3891 | 189 | 0.3637 | 39.2% |
| 0.3891–0.4392 | 189 | 0.4142 | 43.4% |
| 0.4392–0.4939 | 189 | 0.4667 | 44.4% |
| 0.4939–0.5612 | 189 | 0.5263 | 51.3% |
| 0.5612–0.6432 | 189 | 0.6019 | 56.6% |
| 0.6432–0.8928 | 190 | 0.7159 | 68.4% |

**อ่านผล M15:** ผลไปทางเดียวกับ M5 และแรงกว่า (AUC สูงกว่า) แต่ n ต่อ fold เล็กกว่า — ดูตัวเลข: AUC 0.6856 (M15), P@top20 65.7% เทียบฐาน 40.5%, สัดส่วน `width_atr` 22.1% → ≈0%

**สรุปข้อ 1 — `PROPOSED`:** สลับ target ของ HGB จาก `mfe_r` เป็น `bounce_2_atr` (พร้อมใช้ `probability` เป็น `HGB_prob` ใน schema v3) เพราะ OOS ดีขึ้นทั้ง AUC และ precision และตัดอคติความกว้างโซนที่วัดได้จริง

## 3. ข้อ 2 — Pre-Zone Score vs Live Touch Trigger

**นิยามที่ใช้ (ตรงตามคำสั่งงาน):**

| องค์ประกอบ | เงื่อนไข |
|---|---|
| Pre-Zone Score | `HGB_prob ≥ threshold p80` **และ** `mitigation ≤ 50%` **และ** `DXY_SR_PROJ match` (เฉพาะ arm ที่มี DXYm) |
| Live Touch Trigger | `Δ SURGE = true` **และ** ไม่ใช่ `SPIKE ≥ 2×ATR` (`approach_fast == false`) |
| BOTH | เข้าเงื่อนไขทั้งสองฝั่ง (สัญญาณเต็ม) |

> หมายเหตุความซื่อสัตย์: ชุด CSV ไม่มีแท่ง `DXYm` ในช่วงเวลาเดียวกัน (CSV จบ 2025-09, MT5 เริ่ม 2026-09) ดังนั้น arm CSV จึงนิยาม Pre-Zone = `HGB_prob + mitigation ≤ 50%` เท่านั้น (ระบุไว้ในตาราง) ส่วน arm MT5 ใช้ DXY จริงครบ 3 เงื่อนไข

### 3.1 CSV M5 (walk-forward OOS, ไม่มี DXY)

- DXY_SR_PROJ unavailable on the CSV arm (no DXYm bars for this period) -> pre-zone = HGB + M5 mitigation<=50%.
- HGB prob is walk-forward OOS (fold model never saw the test block).

| กลุ่ม | n | เด้ง ≥2×ATR | 95% CI | เด้ง ≥2R | หลุดโซน | MFE เฉลี่ย (×ATR) |
|---|---|---|---|---|---|---|
| NEITHER | 6020 | 35.6% | 34.4–36.8 | 47.4% | 64.5% | 1.303 |
| PREZONE_ONLY | 775 | 57.7% | 54.2–61.1 | 66.1% | 43.6% | 2.168 |
| TRIGGER_ONLY | 123 | 56.9% | 48.1–65.3 | 87.8% | 43.1% | 1.958 |
| BOTH | 72 | 70.8% | 59.5–80.1 | 75.0% | 31.9% | 2.258 |

**ผลต่าง (two-proportion z-test บน `bounce_2_atr`):**

| การเทียบ | ผลต่าง |
|---|---|
| BOTH vs NEITHER | **+35.2 pp** (95% CI 24.6…45.8, p<0.001) |
| BOTH vs PREZONE_ONLY (trigger เพิ่มอะไร) | **+13.2 pp** (95% CI 2.1…24.2, p=0.0197) |
| BOTH vs TRIGGER_ONLY (pre-zone เพิ่มอะไร) | **+13.9 pp** (95% CI 0.3…27.6, p=0.0459) |
| PREZONE_ONLY vs NEITHER | **+22.0 pp** (95% CI 18.4…25.7, p<0.001) |
| TRIGGER_ONLY vs NEITHER | **+21.3 pp** (95% CI 12.4…30.1, p<0.001) |
| PREZONE_ONLY vs TRIGGER_ONLY | **+0.8 pp** (95% CI -8.7…10.2, p=0.8732) |

**แยกส่วนประกอบ (ดูว่าตัวไหนสร้าง lift):**

| กลุ่มย่อย | n | เด้ง ≥2×ATR | 95% CI | Δ vs ALL |
|---|---|---|---|---|
| ALL_OOS | 6990 | 38.8% | 37.7–40.0 | – |
| PRE_HIGH_ONLY | 1356 | 57.2% | 54.6–59.8 | +18.4 pp (p<0.001) |
| MITIG_LE50_ONLY | 2826 | 48.7% | 46.9–50.5 | +9.9 pp (p<0.001) |
| DELTA_SURGE_ONLY | 226 | 64.2% | 57.7–70.1 | +25.3 pp (p<0.001) |
| NOT_SPIKE_ONLY | 6192 | 38.7% | 37.5–39.9 | -0.1 pp (p=0.8601) |
| PRE_HIGH_AND_MITIG | 847 | 58.8% | 55.4–62.1 | +20.0 pp (p<0.001) |
| PREZONE_ALL | 847 | 58.8% | 55.4–62.1 | +20.0 pp (p<0.001) |
| TRIGGER_ALL | 195 | 62.1% | 55.1–68.6 | +23.2 pp (p<0.001) |

**Sensitivity ของนิยาม trigger:**

| ชุด | n | เด้ง ≥2×ATR | 95% CI |
|---|---|---|---|
| PREZONE+TRIG_SURGE | 81 | 71.6% | 61.0–80.3 |
| NO_PREZONE+TRIG_SURGE | 145 | 60.0% | 51.9–67.6 |
| PREZONE+TRIG_NOT_SPIKE | 729 | 57.2% | 53.6–60.7 |
| NO_PREZONE+TRIG_NOT_SPIKE | 5463 | 36.2% | 34.9–37.5 |
| PREZONE+TRIG_SURGE_AND_NOT_SPIKE | 72 | 70.8% | 59.5–80.1 |
| NO_PREZONE+TRIG_SURGE_AND_NOT_SPIKE | 123 | 56.9% | 48.1–65.3 |

### 3.2 CSV M15 (walk-forward OOS, ไม่มี DXY)

- DXY_SR_PROJ unavailable on the CSV arm (no DXYm bars for this period) -> pre-zone = HGB + M15 mitigation<=50%.
- HGB prob is walk-forward OOS (fold model never saw the test block).

| กลุ่ม | n | เด้ง ≥2×ATR | 95% CI | เด้ง ≥2R | หลุดโซน | MFE เฉลี่ย (×ATR) |
|---|---|---|---|---|---|---|
| NEITHER | 1617 | 36.4% | 34.1–38.7 | 48.5% | 62.5% | 1.369 |
| PREZONE_ONLY | 226 | 64.6% | 58.2–70.5 | 74.3% | 35.4% | 2.18 |
| TRIGGER_ONLY | 39 | 61.5% | 45.9–75.1 | 82.1% | 35.9% | 2.014 |
| BOTH | 10 | 80.0% | 49.0–94.3 | 70.0% | 40.0% | 2.234 |

**ผลต่าง (two-proportion z-test บน `bounce_2_atr`):**

| การเทียบ | ผลต่าง |
|---|---|
| BOTH vs NEITHER | **+43.6 pp** (95% CI 18.7…68.5, p<0.001) |
| BOTH vs PREZONE_ONLY (trigger เพิ่มอะไร) | **+15.4 pp** (95% CI -10.2…41.0, p=0.2378) |
| BOTH vs TRIGGER_ONLY (pre-zone เพิ่มอะไร) | **+18.5 pp** (95% CI -10.7…47.6, p=0.214) |
| PREZONE_ONLY vs NEITHER | **+28.2 pp** (95% CI 21.6…34.9, p<0.001) |
| TRIGGER_ONLY vs NEITHER | **+25.2 pp** (95% CI 9.7…40.6, p=0.0014) |
| PREZONE_ONLY vs TRIGGER_ONLY | **+3.1 pp** (95% CI -13.4…19.6, p=0.7158) |

**แยกส่วนประกอบ (ดูว่าตัวไหนสร้าง lift):**

| กลุ่มย่อย | n | เด้ง ≥2×ATR | 95% CI | Δ vs ALL |
|---|---|---|---|---|
| ALL_OOS | 1892 | 40.5% | 38.3–42.7 | – |
| PRE_HIGH_ONLY | 329 | 65.7% | 60.4–70.6 | +25.2 pp (p<0.001) |
| MITIG_LE50_ONLY | 788 | 50.9% | 47.4–54.4 | +10.4 pp (p<0.001) |
| DELTA_SURGE_ONLY | 66 | 66.7% | 54.7–76.8 | +26.2 pp (p<0.001) |
| NOT_SPIKE_ONLY | 1579 | 39.1% | 36.7–41.5 | -1.4 pp (p=0.3975) |
| PRE_HIGH_AND_MITIG | 236 | 65.3% | 59.0–71.0 | +24.8 pp (p<0.001) |
| PREZONE_ALL | 236 | 65.3% | 59.0–71.0 | +24.8 pp (p<0.001) |
| TRIGGER_ALL | 49 | 65.3% | 51.3–77.1 | +24.8 pp (p<0.001) |

**Sensitivity ของนิยาม trigger:**

| ชุด | n | เด้ง ≥2×ATR | 95% CI |
|---|---|---|---|
| PREZONE+TRIG_SURGE | 15 | 86.7% | 62.1–96.3 |
| NO_PREZONE+TRIG_SURGE | 51 | 60.8% | 47.1–73.0 |
| PREZONE+TRIG_NOT_SPIKE | 181 | 61.3% | 54.1–68.1 |
| NO_PREZONE+TRIG_NOT_SPIKE | 1398 | 36.2% | 33.7–38.7 |
| PREZONE+TRIG_SURGE_AND_NOT_SPIKE | 10 | 80.0% | 49.0–94.3 |
| NO_PREZONE+TRIG_SURGE_AND_NOT_SPIKE | 39 | 61.5% | 45.9–75.1 |

### 3.3 MT5 M5 (DXYm จริง, โมเดลถ่ายโอนจาก CSV = out-of-time)

- ช่วงข้อมูล: `2026-10-18` → `2026-12-04` (9,550 แท่ง, 1,474 โซน)
- DXY projection ใช้ได้ 87.0% ของโซน (corr เฉลี่ย -0.342, beta เฉลี่ย -1.63), match 15.9%
- AUC ของ prob ที่ถ่ายโอนมา = 0.6798 (within-MT5 walk-forward เฉลี่ย 0.6399)

| กลุ่ม | n | เด้ง ≥2×ATR | 95% CI | เด้ง ≥2R | หลุดโซน |
|---|---|---|---|---|---|
| NEITHER | 1398 | 36.0% | 33.5–38.5 | 49.1% | 64.3% |
| PREZONE_ONLY | 38 | 65.8% | 49.9–78.8 | 63.2% | 36.8% |
| TRIGGER_ONLY | 35 | 77.1% | 61.0–87.9 | 94.3% | 22.9% |
| BOTH | 3 | 66.7% | 20.8–93.9 | 100.0% | 33.3% |

| การเทียบ | ผลต่าง |
|---|---|
| BOTH vs NEITHER | n/a (n<10) |
| BOTH vs PREZONE_ONLY (trigger เพิ่มอะไร) | n/a (n<10) |
| BOTH vs TRIGGER_ONLY (pre-zone เพิ่มอะไร) | n/a (n<10) |
| PREZONE_ONLY vs NEITHER | **+29.8 pp** (95% CI 14.5…45.1, p<0.001) |
| TRIGGER_ONLY vs NEITHER | **+41.2 pp** (95% CI 27.0…55.3, p<0.001) |
| PREZONE_ONLY vs TRIGGER_ONLY | **-11.4 pp** (95% CI -31.9…9.2, p=0.2782) |

Sensitivity (within-MT5 5-fold WF, n น้อย): NEITHER n=1169 → 36.6%, PREZONE_ONLY n=31 → 41.9%, TRIGGER_ONLY n=28 → 71.4%, BOTH n=1 → 100.0%

→ เมื่อใช้ prob จาก within-MT5 WF (แทนการถ่ายโอน) ส่วนต่าง PREZONE_ONLY vs NEITHER เหลือ **+5.3 pp** (95% CI -12.3…22.9, p=0.5531) — **บ่งชี้ว่า arm DXY ยังไม่เสถียร**

| กลุ่มย่อย | n | เด้ง ≥2×ATR | Δ vs ALL |
|---|---|---|---|
| ALL_OOS | 1474 | 37.8% | – |
| PRE_HIGH_ONLY | 243 | 60.1% | +22.3 pp (p<0.001) |
| MITIG_LE50_ONLY | 585 | 46.2% | +8.4 pp (p<0.001) |
| DXY_MATCH_ONLY | 234 | 48.3% | +10.5 pp (p=0.0027) |
| DELTA_SURGE_ONLY | 50 | 78.0% | +40.2 pp (p<0.001) |
| NOT_SPIKE_ONLY | 1290 | 37.7% | -0.1 pp (p=0.9508) |
| PREZONE_ALL | 41 | 65.9% | +28.1 pp (p<0.001) |
| TRIGGER_ALL | 38 | 76.3% | +38.5 pp (p<0.001) |

> ⚠️ **Underpowered:** กลุ่ม BOTH มี n=3 เท่านั้น — ตัวเลข 66.7% ห้ามใช้เป็นกฎ; ให้อ่าน PREZONE_ONLY (n=38) และ TRIGGER_ONLY แทน

### 3.4 MT5 M15 (DXYm จริง, โมเดลถ่ายโอนจาก CSV = out-of-time)

- ช่วงข้อมูล: `2026-09-09` → `2026-12-04` (5,737 แท่ง, 835 โซน)
- DXY projection ใช้ได้ 85.4% ของโซน (corr เฉลี่ย -0.459, beta เฉลี่ย -1.916), match 15.3%
- AUC ของ prob ที่ถ่ายโอนมา = 0.702 (within-MT5 walk-forward เฉลี่ย 0.6241)

| กลุ่ม | n | เด้ง ≥2×ATR | 95% CI | เด้ง ≥2R | หลุดโซน |
|---|---|---|---|---|---|
| NEITHER | 792 | 40.3% | 36.9–43.7 | 49.9% | 59.1% |
| PREZONE_ONLY | 20 | 70.0% | 48.1–85.5 | 90.0% | 30.0% |
| TRIGGER_ONLY | 22 | 77.3% | 56.6–89.9 | 95.5% | 22.7% |
| BOTH | 1 | 0.0% | 0.0–79.3 | 0.0% | 100.0% |

| การเทียบ | ผลต่าง |
|---|---|
| BOTH vs NEITHER | n/a (n<10) |
| BOTH vs PREZONE_ONLY (trigger เพิ่มอะไร) | n/a (n<10) |
| BOTH vs TRIGGER_ONLY (pre-zone เพิ่มอะไร) | n/a (n<10) |
| PREZONE_ONLY vs NEITHER | **+29.7 pp** (95% CI 9.3…50.1, p=0.0042) |
| TRIGGER_ONLY vs NEITHER | **+37.0 pp** (95% CI 19.2…54.8, p<0.001) |
| PREZONE_ONLY vs TRIGGER_ONLY | **-7.3 pp** (95% CI -33.9…19.4, p=0.5927) |

Sensitivity (within-MT5 5-fold WF, n น้อย): NEITHER n=533 → 43.0%, PREZONE_ONLY n=10 → 60.0%, TRIGGER_ONLY n=14 → 78.6%, BOTH n=0 → n/a

→ เมื่อใช้ prob จาก within-MT5 WF (แทนการถ่ายโอน) ส่วนต่าง PREZONE_ONLY vs NEITHER เหลือ **+17.0 pp** (95% CI -13.6…47.7, p=0.276) — **บ่งชี้ว่า arm DXY ยังไม่เสถียร**

| กลุ่มย่อย | n | เด้ง ≥2×ATR | Δ vs ALL |
|---|---|---|---|
| ALL_OOS | 835 | 41.9% | – |
| PRE_HIGH_ONLY | 131 | 66.4% | +24.5 pp (p<0.001) |
| MITIG_LE50_ONLY | 349 | 53.6% | +11.7 pp (p<0.001) |
| DXY_MATCH_ONLY | 128 | 46.9% | +5.0 pp (p=0.2944) |
| DELTA_SURGE_ONLY | 30 | 73.3% | +31.4 pp (p<0.001) |
| NOT_SPIKE_ONLY | 683 | 42.5% | +0.5 pp (p=0.8311) |
| PREZONE_ALL | 21 | 66.7% | +24.8 pp (p=0.0176) |
| TRIGGER_ALL | 23 | 73.9% | +32.0 pp (p<0.001) |

> ⚠️ **Underpowered:** กลุ่ม BOTH มี n=1 เท่านั้น — ตัวเลข 0.0% ห้ามใช้เป็นกฎ; ให้อ่าน PREZONE_ONLY (n=20) และ TRIGGER_ONLY แทน

**สรุปข้อ 2:**

- **M5: `PROPOSED`** — Pre-Zone + Trigger ให้ `bounce_2_atr` 70.8% (n=72, CI 59.5–80.1) เทียบ NEITHER 35.6% = **+35.2 pp** (95% CI 24.6…45.8, p<0.001); trigger เพิ่มเหนือ pre-zone **+13.2 pp** (95% CI 2.1…24.2, p=0.0197) (มีนัยสำคัญ)
- **M15: `PROPOSED` (Pre-Zone) / `NOT SUPPORTED` (increment จาก trigger)** — BOTH n=10 ให้ 80.0% แต่ **+15.4 pp** (95% CI -10.2…41.0, p=0.2378) = ยังไม่มีนัยสำคัญ; PREZONE_ONLY เองให้ 64.6% (+28.2 pp, p<0.001)
- **DXY เต็มรูปแบบ (ครบ 3 เงื่อนไข): `NOT SUPPORTED`** — บน MT5 arm มี BOTH แค่ n=3 (M5) / 1 (M15) เพราะ DXY match เกิดแค่ ~15% ของโซน; และเมื่อสลับ prob เป็น within-MT5 WF ส่วนต่าง PREZONE_ONLY vs NEITHER ลดเหลือหลักหน่วย pp → **ยังไม่เสถียรพอจะออกกฎ**
- **ข้อควรระวังเรื่อง coverage:** BOTH ที่ M5 ครอบคลุมเพียง 1.03% ของโซนทั้งหมด (72/6,990) — เป็นตัวกรองที่ *เข้มมาก* เหมาะกับ "เพิ่มน้ำหนัก/ปักธง" มากกว่าการใช้เป็นข้อบังคับให้เทรด

## 4. ข้อ 3 — Schema/Prompt อัปเกรด `xauusd-zone-llm` (v3)

ไฟล์ที่ส่งมอบ:

- `zone_llm_v3.schema.json` — JSON Schema (draft 2020-12) ของ payload v3
- `PROMPT_V3.md` — system prompt v3 + พจนานุกรมฟิลด์ + ตัวอย่างจริง
- `zone_llm_v3_samples.jsonl` — 9 ตัวอย่างจริง รูปแบบ `messages` (system/user/assistant) พร้อมเทรน

**ฟีเจอร์ใหม่ที่บรรจุเข้า schema:**

| ฟิลด์ | ชนิด | ใช้ทำอะไร | ที่มาจาก Batch นี้ |
|---|---|---|---|
| `pre_zone_score.hgb_prob_2atr` | 0–1 | คะแนนก่อนแตะโซน | ข้อ 1 |
| `pre_zone_score.hgb_prob_pctile` | 0–100 | อันดับความแรงเทียบ OOS | ข้อ 1 |
| `pre_zone_score.band` | HIGH/MED/LOW | เกณฑ์ตัดสินแบบหยาบ | ข้อ 1 |
| `pre_zone_score.dxy_sr_proj` | object | ระดับ S/R จาก DXY + match/dist/beta/corr | Phase 1 §4.2 |
| `pre_zone_score.mitigation_ok` | bool | mitigation ≤ 50% (กฎ M15 ของ Phase 1) | Phase 1 §5 |
| `live_touch.delta_surge` / `flip2` / `absorption` | bool | หลักฐาน order flow ตอนแตะ | Phase 1 §4.1 |
| `live_touch.approach` | SPIKE/CREEP/NORMAL | ความเร็วเข้าถึงโซน | Phase 1 §7 |
| `live_touch.trigger` | FIRE/WAIT | รวมเป็นสัญญาณเดียว | ข้อ 2 |
| `label.verdict` | STRONG/WATCH/WEAK | ป้ายใหม่จาก `bounce_2_atr` | ข้อ 1 |

**Label rule v3:** `STRONG = bounce_2_atr and not broke` · `WATCH = mfe_atr ≥ 1.0 and not broke` · `WEAK = อื่น ๆ` (รวม `broke`)

**ตรวจ schema อัตโนมัติ:** 9 payload — **ผ่านทั้งหมด** (built-in JSON-Schema subset (type/enum/const/required/bounds))

**ตัวอย่างที่สร้างจากข้อมูลจริง:** MT5 M5 (out-of-time) ×4, MT5 M15 (out-of-time) ×4, CSV M5 (walk-forward OOS) ×1

> ข้อจำกัด: ตัวอย่างชุดนี้เป็น *ตัวอย่าง schema* (9 records) ไม่ใช่ชุดเทรนเต็ม — เมื่อได้อนุมัติ ให้รัน `run_phase2_batch1.py` กับ records ทั้งหมดแล้ว map ผ่าน `build_payload_v3()` จะได้ ~8,388 (M5) + 2,270 (M15) records

**สรุปข้อ 3 — `PROPOSED`:** schema/prompt/dataset v3 พร้อมใช้ แต่ **ยังไม่แก้ `app/build_llm_dataset_v2.py` หรือ `train_zone_llm_unsloth.py`** จนกว่าจะได้รับอนุมัติ

## 5. ข้อ 4 — Tick-Rule Delta Collector (รายวัน)

โฟลเดอร์ `phase2/tick_delta/` — เก็บ tick จริงจาก MT5 เพื่อทดแทน proxy ในอนาคต

**โครงสร้างไฟล์:**

```
tick_delta/
├── collect_tick_rule_delta.py      # สคริปต์เก็บ (idempotent, มี manifest + sha256)
├── RUN_TICK_DELTA_DAILY.bat        # สำหรับ Task Scheduler (07:00 น. เวลาไทย)
├── README.md                       # คู่มือ + ข้อจำกัด
├── data/<SYMBOL>/<TF>/<YYYY>/<SYMBOL>_<TF>_<YYYY-MM-DD>.csv.gz
├── meta/manifest.jsonl             # provenance ต่อ (day, tf)
├── meta/daily_rollup.csv           # สรุปรายวัน
└── logs/collect_YYYYMMDD.log
```

**คอลัมน์หลักต่อแท่ง:** `time_utc`, `tick_count`, `buy_ticks`, `sell_ticks`, `delta`, `delta_ratio`, `cvd`, `spread_mean_usd`, `proxy_delta`, `proxy_delta_ratio` (ดูรายละเอียดใน README)

**ผลทดสอบกับ MT5 จริง (build 6306):**

- เก็บได้ 8 ไฟล์-วัน (2026-12-01, 2026-12-02, 2026-12-03, 2026-12-04) — TF: M15, M5
- 1,424 แท่ง (รวมทั้งสอง TF), 1,617,898 ticks ในไฟล์ M5, bar-match ขั้นต่ำ 100.0%
- Spearman(close-location proxy, tick-rule จริง) รายวัน = **0.71–0.776** (เฉลี่ย 0.75) → ตรงกับที่ Phase 1 วัดได้ (0.728)
- Pooled ข้ามทุกแท่ง: M5 rho = **0.757** (1,068 แท่ง), ทิศทาง delta ตรงกับ proxy **80.2%**; M15 rho = 0.741 (356 แท่ง), ตรง 81.4%
- ขนาด delta (M5): เฉลี่ย 3.78 ± 54.92 ticks/แท่ง — เล็กโดยธรรมชาติเพราะ tick-rule นับ *จำนวน tick* ไม่ใช่สัญญา (ห้ามเทียบ حجمกับ volume delta)
- ทดสอบ idempotency แล้ว: รันวันเดิมซ้ำ → `skip` ไม่เขียนทับ

**สรุปข้อ 4 — `PROPOSED / READY`:** โครงสร้าง/สคริปต์พร้อมเดินสะสมทันที (แนะนำรัน Task Scheduler วันละครั้ง; 3–6 เดือนจะพอสำหรับรีวิต proxy ทั้งชุด) — ยังไม่แตะ `app/`

## 6. สรุปสถานะ (`PROPOSED` / `NOT SUPPORTED`)

| # | ข้อเสนอ | สถานะ | หลักฐาน OOS (95% CI / p) |
|---|---|---|---|
| 1 | HGB: เปลี่ยน target เป็น `bounce_2_atr` | **PROPOSED** | M5 AUC 0.678 vs 0.6379 (ΔAUC +0.040, p=0.001); M15 AUC 0.6856 vs 0.6362 (ΔAUC +0.050, p=0.001) |
| 2a | M5: Pre-Zone + Touch Trigger (ใช้ร่วมกัน) | **PROPOSED** | BOTH 70.8% เทียบ NEITHER 35.6%, **+35.2 pp** (95% CI 24.6…45.8, p<0.001) |
| 2b | M15: Pre-Zone เดี่ยว (mitigation ≤ 50% + HGB) | **PROPOSED** | PREZONE_ONLY 64.6% (+28.2 pp, p<0.001) |
| 2c | M15: trigger เพิ่มเหนือ pre-zone | **NOT SUPPORTED** | +15.4 pp (n=10, p=0.2378) — ตัวอย่างน้อยเกิน |
| 2d | Pre-Zone ครบ 3 เงื่อนไข (รวม DXY) บน MT5 | **NOT SUPPORTED** | BOTH n=3 (M5) / 1 (M15) — DXY match จำกัด |
| 3 | `xauusd-zone-llm` schema/prompt v3 | **PROPOSED** | JSON Schema + prompt + 9 ตัวอย่างจริง + label rule ใหม่ |
| 4 | Tick-Rule Delta store รายวัน | **PROPOSED / READY** | 8 ไฟล์-วันจริง, rho 0.71–0.776 |

## 7. ข้อจำกัดและข้อควรระวัง

1. **`bounce_2_atr` ยังอิง `R` ในการวัด invalidation** — แม้ target ไม่หารด้วย R แต่ reference price clip เข้าโซน ดังนั้นโซนที่กว้างมากอาจได้ ref ที่ลึกกว่า; ตารางแยกความกว้างถูกใส่ไว้แล้ว
2. **MT5 arm เป็นการถ่ายโอนข้ามยุค** (เทรนบนราคาทอง 2,500–2,700, ทดสอบบน 3,600–4,400) — features ส่วนใหญ่เป็นอัตราส่วนจึงพอใช้ได้ แต่ AUC ที่ได้เป็น *ขอบล่าง* ของสิ่งที่ทำได้ถ้าเทรนใหม่บนข้อมูล MT5
3. **DXY match rate ~15%** ทำให้ Pre-Zone 3 เงื่อนไขมี n น้อยมาก; ห้ามใช้ตัวเลข BOTH ของ MT5 เป็นกฎ และผลของ arm MT5 ยังขึ้นกับว่า prob มาจากโมเดลไหน (ถ่ายโอน vs within-sample) — ต้องรอเทรนบน MT5 ตรง ๆ
4. **Delta ใน CSV ยังเป็น proxy** — ข้อ 4 คือทางออกระยะยาว (เก็บ tick จริงสะสม) ไม่ใช่การแก้ทันที
5. **ตัวอย่าง schema v3 มี 9 records** เพื่อสาธิต ไม่ใช่ชุดเทรน — ต้องรันทั้งชุดก่อนเทรนจริง
6. **ไม่มี Entry/SL/TP/RR ใน Batch นี้** — ผลทั้งหมดเป็น Zone-Only และยังไม่แตะ `app/`
7. **Precision@top-20% วัดเฉพาะ 'อันดับ' ไม่ใช่ 'กำไร'** — ไม่มี spread/commission/slippage ในตัวเลขนี้ และยังต้องผ่าน benchmark บน MT5 สดก่อนใช้จริง

## 8. ไฟล์ผลลัพธ์

- `results/PHASE2_BATCH_1_SUMMARY.md` — รายงานนี้
- `results/phase2_batch_1.json` — ตัวเลขดิบทั้งหมด (results + diagnostics)
- `results/csv/batch1_m5_oos_predictions.csv` — prob/score ต่อโซน (OOS)
- `results/csv/batch1_task1_folds.csv` — ผลราย fold
- `results/csv/batch1_task1_importance.csv` — permutation importance
- `results/csv/batch1_task2_groups.csv` — ตารางกลุ่ม Pre-Zone × Trigger ทุก arm
- `phase2/llm_schema/` — schema/prompt/ตัวอย่าง v3
- `phase2/tick_delta/` — collector + README + data/meta/logs
- `results/batch1_run_log.txt` — log การรัน

รันซ้ำได้ด้วย:

```powershell
cd F:\XAUUSD_AI_Suite\research_hub\phase2
F:\XAUUSD_AI_Suite\venv\Scripts\python.exe run_phase2_batch1.py
F:\XAUUSD_AI_Suite\venv\Scripts\python.exe write_phase2_batch1_report.py
```

---
*สร้างโดย `phase2/run_phase2_batch1.py` + `write_phase2_batch1_report.py` — Zone-Only, causal, out-of-sample only. ไม่มีคำแนะนำจุดเข้า/SL/TP/RR ใด ๆ*
