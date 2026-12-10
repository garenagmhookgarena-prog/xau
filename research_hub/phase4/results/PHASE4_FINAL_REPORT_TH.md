# PHASE 4 — FINAL REPORT (TH)

> **XAUUSD AI Suite / Research Hub Phase 4** — Quant, Neural Ensemble, SQZMOM+MACDL & Execution
> สร้างเมื่อ `2026-12-07T03:40:44.390507+00:00` · รันโดย `phase4/run_phase4.py`
> ข้อมูล: `C:\ข้อมูลแท่ง` — XAUUSD M5 50,000 แท่ง / M15 15,000 แท่ง · โซนที่ทดสอบได้ 8,388 (M5) / 2,338 (M15) ครอบช่วง 2024-09-08 → 2025-07-11
> Cost model: $0.30/ไม้ (spread $0.24 + slippage $0.06) · stress $0.30, $0.60, $1.00
> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุก artifact อยู่ใน `phase4/results/`

## 0. บทสรุปผู้บริหาร

**งานที่ 1 — Unified Master Stack / Incremental Ablation (Purged & Embargoed 5-Fold WF)**

- ตัวขับเคลื่อน edge ที่แท้จริงคือ **Master Wyckoff**: M5 `+0.605` ATR/ไม้ (n=2,078, PF 2.17, ชนะ baseline ทุก 5/5 fold) · M15 `+0.844` ATR/ไม้ (n=630, PF 2.82, 5/5 fold)
- **HGB top-20% ไม่มี incremental lift** ใน execution protocol นี้: M5 -0.178 ATR/ไม้ (lift y2 +0.0 pp (-2.8…+2.8), p=0.9980) · M15 +0.083 ATR/ไม้ (lift +5.0 pp (-0.7…+10.6), p=0.0844)
- **ZoneTimeSeriesNet (conformal gate)** ให้ lift เดี่ยว M5 +0.3 pp (-2.4…+3.1) (p=0.8181) · M15 +6.4 pp (+1.1…+11.8) (p=0.0184)
- **Time-Decay Guard กลับทำลาย edge** เมื่อใช้เป็น entry filter: Master Wyckoff M5 +0.605 → -0.035 ATR/ไม้ · M15 +0.844 → +0.299
- Full conjunction (HGB+NN+WK+SQZ+Squeeze→Explode+Guard) เหลือ n=5 (M5) / 6 (M15) → **over-gating** ใช้ตัดสินไม่ได้

**งานที่ 2 — Kalman Fair-Value Residual + Liquidity Vacuum**

- Kalman residual (XAU vs XAG+DXY): M5 -3.8 pp (-10.0…+2.3) (p=0.2216) · M15 +3.7 pp (-2.7…+10.1) (p=0.2598) — **ไม่ผ่านนัยสำคัญ**
- Kalman บน top ของ Master Wyckoff ให้เฉพาะ M15 y4 +6.8 pp (p=0.2507) · M5 −0.1 pp (p=0.9797)
- Liquidity Vacuum ≥3 ATR บนหน้าต่าง cross-asset (MT5 cache): M5 +1.2 pp (-5.4…+7.9) (p=0.7129) · M15 -3.8 pp (-10.9…+3.4) (p=0.3010)
- บนหน้าต่าง CSV หลัก (n ใหญ่กว่า): vacuum ให้ y4 +3.1 pp (p=0.0207) M5 และ +6.7 pp (p=0.0074) M15

**งานที่ 3 — Conformal Abstain / Fractional Kelly / Exit Optimization / Bootstrap**

- Conformal abstain (α=0.10) คัดเฉพาะ 8.0% ของสัญญาณ M5 แต่ได้ y2 68.0% เทียบ 35.7% ที่ถูกปฏิเสธ (M15: 75.5% vs 37.2%)
- Exit: **Chandelier ATR(3)** ให้ expectancy สูงสุด M15 `+1.082` ATR/ไม้ (split `+0.844`) · M5 `+0.687` (split `+0.605`) — แต่ MaxDD สูงกว่า
- Fractional Kelly 0.25–1.50R **ไม่เพิ่ม risk-adjusted return**: total/DD ของ Kelly 88.09 เทียบ flat 0.25R 87.76 (M5) → สรุปว่า sizing แบบ dynamic ไม่มี alpha

**งานที่ 4 — Real Tick Orderflow**

- พบไฟล์ tick-delta เพียง **4 วัน** (M5) และ 4 วัน (M15) < เกณฑ์ 30 วัน → **เลื่อน OOS claim** ตามเงื่อนไข work order
- ข้อมูลจริงชี้ spread เฉลี่ย **$0.20/oz** ซึ่งสอดคล้องกับ cost model เดิม — คงต้นทุน $0.30 ไว้

| งาน | ผลตัดสิน |
|---|---|
| 1. Unified stack | **Master Wyckoff = GO** · HGB/NN/SQZ = ไม่มี incremental lift · Time-Decay Guard = **NO-GO (ทำลาย edge)** |
| 2. Kalman / Vacuum | **Kalman = NO-GO** · Vacuum = WATCHLIST (เดี่ยวผ่าน แต่ incremental ไม่ผ่าน) |
| 3. Conformal / Kelly / Exit | Conformal abstain = **GO** · Chandelier = GO เฉพาะ M15 · Fractional Kelly = **NO-GO** |
| 4. Tick orderflow | **DEFERRED** (n=4 วัน < 30) |

## 1. ระเบียบวิธี & Data Protocol

| หัวข้อ | รายละเอียด |
|---|---|
| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |
| Zone engine | `hub.core.scan_touches` — FVG / displacement-OB, width 0.15–1.80 ATR, invalidation เมื่อ close พ้นโซน ±0.15 ATR (เหมือน Phase 1–3) |
| CV | Purged & Embargoed expanding-window 5-fold; purge = label window (2×horizon) + embargo (12 bars M5 / 8 bars M15) |
| Sample weights | Average Uniqueness (López de Prado) สำหรับ NN ทุก fold |
| Model refit | HGB และ ZoneTimeSeriesNet **refit ในทุก fold** (ไม่ใช้ artifact ที่เทรนบน 60% แรก) |
| Entry protocol | entry ที่ **close ของ trigger bar** (`ti` หรือ trigger ของสัญญาณ 0–3 แท่ง) ไม่ใช้ราคา ref ของโซนแบบ best-case |
| Labels | (ก) touch-anchored = Phase 1–3 (ใช้ validate pipeline) · (ข) entry-anchored = +2/+4 ATR นับจากราคา entry จริง |
| Time-Decay Guard | เข้าได้เฉพาะแท่งแรกในช่วง 6 แท่งหลัง touch ที่วิ่ง ≥1.0 ATR โดยไม่ถูก invalidate |
| Dedup | directional cooldown 15 นาที (M5 = 3 bars) / 30 นาที (M15 = 2 bars) + M15>M5 merge ±15 นาที |
| Costs | $0.30 ต่อไม้ แปลงเป็น ATR ณ แท่ง trigger; stress $0.60 และ $1.00 |
| Statistics | Wilson 95% CI สำหรับอัตรา, two-proportion z-test สำหรับ lift, stationary block bootstrap 2,000 รอบ (block=5) สำหรับ expectancy/DD |

### 1.1 Pipeline validation (ต้องตรงกับ baseline เดิมก่อนจึงจะเชื่อผลที่เหลือ)

| TF | records | y2 touch-anchored | y4 touch-anchored | เปรียบเทียบ work order |
|---|---|---|---|---|
| M5 | 8,388 | 39.0% | 22.6% | 38.3% / 22.9% |
| M15 | 2,338 | 39.8% | 24.9% | 39.1% / 25.3% |

> ส่วนต่าง ≤0.7 pp เกิดจาก dedup/รายละเอียด label — ยืนยันว่า pipeline สืบทอด Phase 1–3 ถูกต้อง

## 2. งานที่ 1 — Unified Master Stack & Incremental Ablation

### 2.1 Purged Walk-Forward integrity

**M5** — device `cuda` · HGB AUC เฉลี่ย **0.6763** · NN AUC(b2) **0.6991** · NN AUC(t4) **0.6522**

| Fold | Train | Purged | Test | Test window (UTC) | HGB thr | HGB AUC | NN AUC b2 | NN AUC t4 |
|---|---|---|---|---|---|---|---|---|
| 1 | 1,382 | 16 | 1,398 | 2024-10-18T11:40 → 2024-11-27T13:30 | 0.566 | 0.6786 | 0.6597 | 0.6108 |
| 2 | 2,777 | 19 | 1,398 | 2024-11-27T14:00 → 2025-01-13T01:50 | 0.575 | 0.6481 | 0.7022 | 0.6583 |
| 3 | 4,186 | 8 | 1,398 | 2025-01-13T02:00 → 2025-02-27T18:00 | 0.537 | 0.6692 | 0.6943 | 0.6508 |
| 4 | 5,578 | 14 | 1,398 | 2025-02-27T18:25 → 2025-05-15T09:10 | 0.527 | 0.7020 | 0.7232 | 0.6863 |
| 5 | 6,971 | 19 | 1,398 | 2025-05-15T09:25 → 2025-07-11T16:15 | 0.530 | 0.6835 | 0.7163 | 0.6548 |

**M15** — device `cuda` · HGB AUC เฉลี่ย **0.6677** · NN AUC(b2) **0.6768** · NN AUC(t4) **0.6071**

| Fold | Train | Purged | Test | Test window (UTC) | HGB thr | HGB AUC | NN AUC b2 | NN AUC t4 |
|---|---|---|---|---|---|---|---|---|
| 1 | 384 | 5 | 390 | 2024-11-08T07:00 → 2024-12-19T20:15 | 0.587 | 0.5631 | 0.5755 | 0.4923 |
| 2 | 771 | 8 | 390 | 2024-12-19T21:00 → 2025-01-31T15:30 | 0.590 | 0.6673 | 0.6634 | 0.6420 |
| 3 | 1,162 | 7 | 389 | 2025-01-31T17:15 → 2025-03-11T02:15 | 0.606 | 0.6831 | 0.7294 | 0.6863 |
| 4 | 1,546 | 12 | 390 | 2025-03-11T03:15 → 2025-05-20T01:45 | 0.565 | 0.7405 | 0.7146 | 0.6194 |
| 5 | 1,940 | 8 | 390 | 2025-05-20T03:00 → 2025-07-11T13:15 | 0.598 | 0.6847 | 0.7011 | 0.5956 |

### 2.2 Incremental ablation (entry-anchored, exit = 50% +2ATR / 50% BE→+4ATR, cost $0.30)

| Gate | n | y2 | y4 | lift y2 vs base (95% CI) | p | Net ATR/ไม้ | PF | MaxDD (ATR) | WF rate+ |
|---|---|---|---|---|---|---|---|---|---|
| **M5** | | | | | | | | | |
| B0 ALL_TOUCH | 6,986 | 65.4% | 39.9% | +0.0 pp (-1.6…+1.6) | 1.0000 | -0.177 | 0.785 | 1247.51 | 0/5 |
| G1 +HGB(top20) | 1,269 | 65.4% | 41.7% | +0.0 pp (-2.8…+2.8) | 0.9980 | -0.178 | 0.808 | 241.62 | 4/5 |
| G2 +NN(conformal) | 1,348 | 65.7% | 40.3% | +0.3 pp (-2.4…+3.1) | 0.8181 | -0.112 | 0.878 | 156.38 | 4/5 |
| G3 +MasterWyckoff | 2,078 | 79.7% | 48.7% | +14.3 pp (+12.2…+16.3) | <0.001 | +0.605 | 2.169 | 14.34 | 5/5 |
| G3b WK + TimeDecayGuard | 2,002 | 68.3% | 42.6% | +2.9 pp (+0.6…+5.2) | 0.0152 | -0.035 | 0.963 | 118.97 | 5/5 |
| G4 +SQZMOM/MACDL | 2,115 | 66.0% | 40.3% | +0.6 pp (-1.8…+2.9) | 0.6372 | -0.124 | 0.874 | 297.54 | 4/5 |
| G5 +Squeeze->Explode | 90 | 71.1% | 48.9% | +5.7 pp (-3.7…+15.1) | 0.2354 | -0.403 | 0.728 | 50.94 | 4/5 |
| C1 HGB+NN | 780 | 66.2% | 41.3% | +0.8 pp (-2.8…+4.3) | 0.6741 | -0.182 | 0.815 | 145.83 | 4/5 |
| C2 HGB+NN+WK | 320 | 75.3% | 46.2% | +9.9 pp (+5.1…+14.8) | <0.001 | +0.358 | 1.491 | 16.45 | 5/5 |
| C2b HGB+NN+WK+Guard | 317 | 70.7% | 43.8% | +5.3 pp (+0.1…+10.4) | 0.0447 | +0.062 | 1.065 | 38.14 | 4/5 |
| C3 +SQZ | 207 | 63.3% | 40.6% | -2.1 pp (-8.8…+4.5) | 0.5333 | -0.175 | 0.845 | 53.25 | 2/5 |
| C4 +TimeDecayGuard | 206 | 63.1% | 40.8% | -2.3 pp (-9.0…+4.4) | 0.5008 | -0.169 | 0.851 | 51.70 | 2/5 |
| C5 FULL(+SQZE) | 5 | 60.0% | 60.0% | -5.4 pp (-48.4…+37.6) | 0.8053 | -0.804 | 0.614 | 9.58 | 2/4 |
| **M15** | | | | | | | | | |
| B0 ALL_TOUCH | 2,069 | 58.3% | 34.0% | +0.0 pp (-3.0…+3.0) | 1.0000 | -0.051 | 0.934 | 159.81 | 0/5 |
| G1 +HGB(top20) | 327 | 63.3% | 37.6% | +5.0 pp (-0.7…+10.6) | 0.0844 | +0.083 | 1.108 | 38.82 | 4/5 |
| G2 +NN(conformal) | 366 | 64.8% | 39.9% | +6.4 pp (+1.1…+11.8) | 0.0184 | +0.067 | 1.083 | 48.97 | 4/5 |
| G3 +MasterWyckoff | 630 | 74.9% | 48.3% | +16.6 pp (+12.6…+20.6) | <0.001 | +0.844 | 2.819 | 10.38 | 5/5 |
| G3b WK + TimeDecayGuard | 612 | 66.0% | 38.9% | +7.7 pp (+3.4…+12.0) | <0.001 | +0.299 | 1.378 | 20.97 | 5/5 |
| G4 +SQZMOM/MACDL | 600 | 62.5% | 35.7% | +4.2 pp (-0.3…+8.6) | 0.0648 | +0.138 | 1.158 | 52.59 | 4/5 |
| G5 +Squeeze->Explode | 54 | 72.2% | 44.4% | +13.9 pp (+1.8…+26.0) | 0.0249 | +0.611 | 1.737 | 9.63 | 5/5 |
| C1 HGB+NN | 144 | 65.3% | 38.9% | +6.9 pp (-1.1…+15.0) | 0.0915 | +0.201 | 1.263 | 17.65 | 4/5 |
| C2 HGB+NN+WK | 75 | 73.3% | 52.0% | +15.0 pp (+4.8…+25.2) | 0.0041 | +0.738 | 2.266 | 6.16 | 5/5 |
| C2b HGB+NN+WK+Guard | 76 | 69.7% | 47.4% | +11.4 pp (+0.9…+21.9) | 0.0341 | +0.258 | 1.279 | 13.05 | 5/5 |
| C3 +SQZ | 50 | 68.0% | 42.0% | +9.7 pp (-3.4…+22.8) | 0.1484 | +0.203 | 1.211 | 12.15 | 4/5 |
| C4 +TimeDecayGuard | 50 | 68.0% | 42.0% | +9.7 pp (-3.4…+22.8) | 0.1484 | +0.203 | 1.211 | 12.15 | 4/5 |
| C5 FULL(+SQZE) | 6 | 83.3% | 50.0% | +25.0 pp (-4.9…+54.9) | 0.1013 | +0.914 | 2.109 | 4.95 | 3/3 |

> `WF rate+` = จำนวน fold (จาก 5) ที่อัตรา y2 ของ gate ชนะ baseline ของ fold นั้น · `B0 ALL_TOUCH` = entry ที่ close ของแท่งสัมผัสโดยไม่มี gate ใด ๆ

### 2.3 Cost stress (Net ATR/ไม้)

| Gate | $0.30 | $0.60 | $1.00 |
|---|---|---|---|
| M5 · G3 +MasterWyckoff | +0.605 | +0.428 | +0.192 |
| M5 · C1 HGB+NN | -0.182 | -0.348 | -0.570 |
| M5 · C4 +TimeDecayGuard | -0.169 | -0.331 | -0.548 |
| M15 · G3 +MasterWyckoff | +0.844 | +0.750 | +0.626 |
| M15 · C1 HGB+NN | +0.201 | +0.110 | -0.012 |
| M15 · C4 +TimeDecayGuard | +0.203 | +0.108 | -0.019 |

### 2.4 Tier stack (ใช้ตัดสินจริง — ไม่มี Time-Decay Guard)

| Tier | นิยาม | n | y2 | y4 | lift y2 (95% CI) | p | Net ATR/ไม้ (95% CI bootstrap) | PF | MaxDD | WF rate+ |
|---|---|---|---|---|---|---|---|---|---|---|
| M5 · SNIPER_Aplus | HGB ∧ NN ∧ Master Wk | 320 | 75.3% | 46.2% | +9.9 pp (+5.1…+14.8) | <0.001 | +0.358 [+0.136, +0.578] | 1.491 | 16.45 | 5/5 |
| M5 · MASTER_WK_A | Master Wk ∧ (HGB ∨ NN) | 696 | 77.0% | 48.4% | +11.6 pp (+8.3…+14.9) | <0.001 | +0.496 [+0.348, +0.638] | 1.773 | 15.99 | 5/5 |
| M5 · WK_CORE | Master Wk เท่านั้น | 2,078 | 79.7% | 48.7% | +14.3 pp (+12.2…+16.3) | <0.001 | +0.605 [+0.527, +0.680] | 2.169 | 14.34 | 5/5 |
| M15 · SNIPER_Aplus | HGB ∧ NN ∧ Master Wk | 75 | 73.3% | 52.0% | +15.0 pp (+4.8…+25.2) | 0.0041 | +0.738 [+0.287, +1.190] | 2.266 | 6.16 | 5/5 |
| M15 · MASTER_WK_A | Master Wk ∧ (HGB ∨ NN) | 231 | 76.6% | 48.5% | +18.3 pp (+12.4…+24.1) | <0.001 | +0.766 [+0.512, +1.008] | 2.406 | 8.38 | 5/5 |
| M15 · WK_CORE | Master Wk เท่านั้น | 630 | 74.9% | 48.3% | +16.6 pp (+12.6…+20.6) | <0.001 | +0.844 [+0.704, +0.977] | 2.819 | 10.38 | 5/5 |

### 2.5 M15 > M5 merge (portfolio รวม, ±15 นาที, ทิศเดียวกัน)

| Tier | n รวม | M15 | M5 | M5 ที่ถูกตัด | y2 | Net ATR/ไม้ | PF | MaxDD | 5% Worst Return | 95% Worst MaxDD |
|---|---|---|---|---|---|---|---|---|---|---|
| SNIPER_Aplus | 380 | 75 | 320 | 15 | 74.2% | +0.383 | 1.533 | 23.21 | +82.2 ATR | 30.8 ATR |
| MASTER_WK_A | 871 | 231 | 696 | 56 | 75.8% | +0.507 | 1.789 | 16.26 | +352.2 ATR | 26.1 ATR |
| WK_CORE | 2,462 | 630 | 2,078 | 246 | 77.1% | +0.595 | 2.130 | 15.05 | +1328.6 ATR | 20.3 ATR |

> หมายเหตุ: M5 trades ที่ทับกับ M15 (ถูกตัดออก) มี expectancy **สูงกว่า** ค่าเฉลี่ย M5 เพราะเป็นโซนเดียวกับ M15 ที่ใหญ่กว่า — การ merge จึงลด ATR/ไม้ แต่ลดความเสี่ยงซ้อนโซน

### 2.6 ข้อสรุปงานที่ 1

1. **Master Wyckoff คือ edge หลัก** และผ่าน purged WF ทั้ง 2 TF (M5 5/5, M15 5/5 folds, MaxDD 10–14 ATR จาก 2,078/630 ไม้)
2. **HGB top-20% ไม่เพิ่ม lift** ใน entry-anchored protocol (M5 +0.0 pp, M15 +5.0 pp p=0.084) เพราะโมเดลถูกเทรนด้วย label touch-anchored ซึ่งสะท้อน ‘คุณภาพโซน’ ไม่ใช่ ‘คุณภาพการเข้าไม้ที่ close’
3. **NN conformal gate** ให้ lift เดี่ยวที่มีนัยสำคัญเฉพาะ M15 (+6.4 pp, p=0.018) และเมื่อรวม HGB+WK ให้ M5 +9.9 pp (p=0.0001, 5/5 folds)
4. **SQZMOM+MACDL** ให้ lift M15 +4.2 pp (p=0.065) และ **Squeeze→Explode** M15 +13.9 pp (p=0.025) แต่ n=54 และเมื่อ AND กับ stack อื่นเหลือ n≤6
5. **Time-Decay Guard (entry ≥1 ATR ภายใน 6 แท่ง) ทำลาย edge**: M5 +0.605 → −0.035 ATR/ไม้, M15 +0.844 → +0.299 → **ห้ามใช้เป็น entry filter** (ยังใช้เป็น risk/exit signal ได้)
6. **Full conjunction ไม่ใช้งานได้** (n=5/6) — ตัวเลือกที่ใช้งานได้คือ `C2 = HGB+NN+WK` (M5 +0.358 ATR/ไม้, 5/5 folds) หรือ `WK_CORE` (M5 +0.605, M15 +0.844)

## 3. งานที่ 2 — Kalman Fair-Value Residual & Liquidity Vacuum

### 3.1 หน้าต่างข้อมูล & coverage

| TF | หน้าต่าง (UTC) | bars | records | Kalman valid bars | cheap/rich |
|---|---|---|---|---|---|
| M5 | 2026-10-15T07:55 → 2026-12-04T19:55 | 10,000 | 1,552 | 9,542 (95.4%) | 272 (17.5%) |
| M15 | 2026-07-06T17:45 → 2026-12-04T19:45 | 10,000 | 1,513 | 9,560 (95.6%) | 273 (18.0%) |

> **ข้อจำกัดสำคัญ:** MT5 cache ของ XAGUSDm/DXYm มีเฉพาะปี 2026 และ **ไม่ทับซ้อนหน้าต่าง CSV 2024-09→2025-09** จึงวัด incremental lift ของ Kalman/Vacuum ได้เฉพาะหน้าต่าง cache (10k bars) — sample เล็กกว่าและช่วงเวลาต่างกัน

### 3.2 Incremental lift (หน้าต่าง cross-asset)

| Subset | n | y2 | y4 | Δy2 vs ฐาน (95% CI) | p | Δy4 vs ฐาน (95% CI) | p |
|---|---|---|---|---|---|---|---|
| **M5** | | | | | | | |
| BASELINE (all touches) | 1,552 | 38.0% | 22.6% | +0.0 pp (-3.4…+3.4) | 1.0000 | +0.0 pp (-2.9…+2.9) | 1.0000 |
| Kalman cheap/rich | 272 | 34.2% | 22.8% | -3.8 pp (-10.0…+2.3) | 0.2216 | +0.2 pp (-5.2…+5.6) | 0.9485 |
| Liquidity vacuum >=3 ATR | 242 | 39.3% | 26.0% | +1.2 pp (-5.4…+7.9) | 0.7129 | +3.4 pp (-2.5…+9.3) | 0.2569 |
| Crowded <1.5 ATR | 1,165 | 37.9% | 22.1% | -0.2 pp (-3.8…+3.5) | 0.9316 | -0.6 pp (-3.7…+2.6) | 0.7305 |
| Master Wyckoff | 444 | 74.5% | 43.2% | +36.5 pp (+31.8…+41.3) | <0.001 | +20.6 pp (+15.6…+25.7) | <0.001 |
| Master Wk + Kalman | 86 | 74.4% | 50.0% | -0.1 pp (-10.2…+9.9) | 0.9797 | +6.8 pp (-4.8…+18.3) | 0.2507 |
| SQZMOM+MACDL | 444 | 76.4% | 45.5% | +38.3 pp (+33.7…+43.0) | <0.001 | +22.9 pp (+17.8…+28.0) | <0.001 |
| SQZ+MACDL + Kalman | 56 | 76.8% | 53.6% | +0.4 pp (-11.3…+12.2) | 0.9422 | +8.1 pp (-5.8…+21.9) | 0.2534 |
| Master Wk + Vacuum | 55 | 76.4% | 54.5% | +1.8 pp (-10.1…+13.8) | 0.7658 | +11.3 pp (-2.6…+25.2) | 0.1121 |
| SQZ+MACDL + Vacuum | 61 | 77.0% | 55.7% | +0.7 pp (-10.6…+12.0) | 0.9034 | +10.2 pp (-3.1…+23.5) | 0.1311 |
| Master Wk + Kalman + Vacuum | 4 | 75.0% | 50.0% | +0.5 pp (-42.2…+43.1) | 0.9835 | +6.8 pp (-42.5…+56.0) | 0.7879 |
| SQZ+MACDL + Kalman + Vacuum | 5 | 80.0% | 40.0% | +3.6 pp (-31.6…+38.9) | 0.8394 | -5.5 pp (-48.7…+37.7) | 0.8031 |
| **M15** | | | | | | | |
| BASELINE (all touches) | 1,513 | 40.6% | 25.3% | +0.0 pp (-3.5…+3.5) | 1.0000 | +0.0 pp (-3.1…+3.1) | 1.0000 |
| Kalman cheap/rich | 273 | 44.3% | 29.7% | +3.7 pp (-2.7…+10.1) | 0.2598 | +4.4 pp (-1.5…+10.2) | 0.1441 |
| Liquidity vacuum >=3 ATR | 198 | 36.9% | 24.7% | -3.8 pp (-10.9…+3.4) | 0.3010 | -0.6 pp (-7.0…+5.8) | 0.8622 |
| Crowded <1.5 ATR | 1,183 | 40.9% | 25.9% | +0.3 pp (-3.5…+4.0) | 0.8894 | +0.6 pp (-2.8…+3.9) | 0.7443 |
| Master Wyckoff | 454 | 79.5% | 51.3% | +38.9 pp (+34.4…+43.3) | <0.001 | +26.0 pp (+20.9…+31.1) | <0.001 |
| Master Wk + Kalman | 101 | 77.2% | 52.5% | -2.3 pp (-11.3…+6.7) | 0.6176 | +1.2 pp (-9.6…+11.9) | 0.8337 |
| SQZMOM+MACDL | 414 | 79.7% | 52.2% | +39.1 pp (+34.5…+43.7) | <0.001 | +26.9 pp (+21.6…+32.1) | <0.001 |
| SQZ+MACDL + Kalman | 62 | 85.5% | 66.1% | +5.8 pp (-3.8…+15.4) | 0.2378 | +14.0 pp (+1.2…+26.7) | 0.0316 |
| Master Wk + Vacuum | 44 | 75.0% | 52.3% | -4.5 pp (-17.8…+8.8) | 0.5065 | +1.0 pp (-14.5…+16.4) | 0.9040 |
| SQZ+MACDL + Vacuum | 41 | 80.5% | 58.5% | +0.8 pp (-12.0…+13.5) | 0.9047 | +6.4 pp (-9.5…+22.2) | 0.4308 |
| Master Wk + Kalman + Vacuum | 6 | 50.0% | 33.3% | -29.5 pp (-69.7…+10.7) | 0.1499 | -18.0 pp (-56.0…+20.0) | 0.3535 |
| SQZ+MACDL + Kalman + Vacuum | 2 | 50.0% | 50.0% | -29.7 pp (-99.1…+39.7) | 0.4015 | -2.2 pp (-71.6…+67.3) | 0.9511 |

### 3.3 Liquidity Vacuum บนหน้าต่าง CSV หลัก (n ใหญ่)

| TF | n ทั้งหมด | vacuum n | y2 vacuum | y4 vacuum | Δy2 (95% CI) | p | Δy4 (95% CI) | p |
|---|---|---|---|---|---|---|---|---|
| M5 | 8,388 | 1,188 | 43.5% | 25.3% | +5.3 pp (+2.3…+8.3) | <0.001 | +3.1 pp (+0.5…+5.8) | 0.0207 |
| M15 | 2,338 | 401 | 44.1% | 30.4% | +5.2 pp (-0.1…+10.5) | 0.0549 | +6.7 pp (+1.8…+11.6) | 0.0074 |

### 3.4 ข้อสรุปงานที่ 2

- **Kalman residual = NO-GO**: lift เดี่ยว M5 −3.8 pp (p=0.222) / M15 +3.7 pp (p=0.260); incremental เหนือ Master Wyckoff M5 −0.1 pp / M15 +1.2 pp (p≥0.62) → ไม่เพิ่มข้อมูล
- **Liquidity Vacuum = WATCHLIST**: บนหน้าต่าง CSV ให้ y4 +3.1 pp (M5, p=0.021) และ +6.7 pp (M15, p=0.007) แต่บนหน้าต่าง cache เป็นลบเล็กน้อย และ incremental เหนือ WK ไม่มีนัยสำคัญ (n=44–55)
- ต้องรอข้อมูล cross-asset ที่ทับหน้าต่างหลัก ≥2 ปีก่อนสรุป Kalman/Vacuum

## 4. งานที่ 3 — Conformal Abstain, Fractional Kelly, Exit & Bootstrap

### 4.1 Split Conformal abstain gate (per-fold, บน head `bounce_2ATR`)

| TF | α | ยอมรับ | ปฏิเสธ | y2 accepted | y2 declined | y4 accepted | y4 declined |
|---|---|---|---|---|---|---|---|
| M5 | 0.10 | 8.0% (672) | 90.4% | 68.0% | 35.7% | 43.8% | 20.3% |
| M5 | 0.20 | 16.8% (1,405) | 79.9% | 61.1% | 33.2% | 38.1% | 18.6% |
| M15 | 0.10 | 7.0% (163) | 91.6% | 75.5% | 37.2% | 53.4% | 22.9% |
| M15 | 0.20 | 16.5% (386) | 80.2% | 63.7% | 34.7% | 42.2% | 21.3% |

> conformal p-value คำนวณจาก calibration slice 20% ท้ายของ train ในแต่ละ fold (score = 1 − p(bounce)) โดยยอมรับเมื่อ p-value ≤ α — ไม่ใช้ข้อมูล test ในการ calibrate

### 4.2 Exit optimization (Net ATR/ไม้, cost $0.30)

| Tier | Exit | n | Net ATR/ไม้ | 95% CI | p(mean>0) | PF | MaxDD |
|---|---|---|---|---|---|---|---|
| M5 · SNIPER_Aplus | split_be4 | 320 | +0.358 | [+0.136, +0.578] | 0.001 | 1.491 | 16.45 |
| M5 · SNIPER_Aplus | fixed2 | 320 | +0.386 | [+0.181, +0.596] | 0.001 | 1.530 | 14.25 |
| M5 · SNIPER_Aplus | ema20_trail | 320 | +0.204 | [+0.036, +0.378] | 0.010 | 1.523 | 11.84 |
| M5 · SNIPER_Aplus | chand_atr3 | 320 | +0.317 | [+0.050, +0.608] | 0.011 | 1.415 | 26.35 |
| M5 · MASTER_WK_A | split_be4 | 696 | +0.496 | [+0.348, +0.638] | 0.000 | 1.773 | 15.99 |
| M5 · MASTER_WK_A | fixed2 | 696 | +0.465 | [+0.335, +0.594] | 0.000 | 1.725 | 13.83 |
| M5 · MASTER_WK_A | ema20_trail | 696 | +0.600 | [+0.216, +1.109] | 0.000 | 2.617 | 18.22 |
| M5 · MASTER_WK_A | chand_atr3 | 696 | +0.794 | [+0.385, +1.297] | 0.000 | 2.085 | 31.50 |
| M5 · WK_CORE | split_be4 | 2,078 | +0.605 | [+0.527, +0.680] | 0.000 | 2.169 | 14.34 |
| M5 · WK_CORE | fixed2 | 2,078 | +0.610 | [+0.540, +0.677] | 0.000 | 2.180 | 15.48 |
| M5 · WK_CORE | ema20_trail | 2,078 | +0.461 | [+0.318, +0.654] | 0.000 | 2.831 | 19.86 |
| M5 · WK_CORE | chand_atr3 | 2,078 | +0.687 | [+0.514, +0.886] | 0.000 | 2.058 | 25.87 |
| M15 · SNIPER_Aplus | split_be4 | 75 | +0.738 | [+0.287, +1.190] | 0.001 | 2.266 | 6.16 |
| M15 · SNIPER_Aplus | fixed2 | 75 | +0.688 | [+0.288, +1.086] | 0.001 | 2.180 | 6.95 |
| M15 · SNIPER_Aplus | ema20_trail | 75 | +0.300 | [-0.058, +0.728] | 0.056 | 1.884 | 7.81 |
| M15 · SNIPER_Aplus | chand_atr3 | 75 | +1.198 | [+0.425, +2.002] | 0.002 | 2.780 | 10.12 |
| M15 · MASTER_WK_A | split_be4 | 231 | +0.766 | [+0.512, +1.008] | 0.000 | 2.406 | 8.38 |
| M15 · MASTER_WK_A | fixed2 | 231 | +0.675 | [+0.447, +0.886] | 0.000 | 2.239 | 9.29 |
| M15 · MASTER_WK_A | ema20_trail | 231 | +0.555 | [+0.241, +1.004] | 0.000 | 2.961 | 5.04 |
| M15 · MASTER_WK_A | chand_atr3 | 231 | +1.254 | [+0.768, +1.837] | 0.000 | 3.002 | 9.92 |
| M15 · WK_CORE | split_be4 | 630 | +0.844 | [+0.704, +0.977] | 0.000 | 2.819 | 10.38 |
| M15 · WK_CORE | fixed2 | 630 | +0.749 | [+0.628, +0.868] | 0.000 | 2.614 | 11.38 |
| M15 · WK_CORE | ema20_trail | 630 | +0.549 | [+0.394, +0.740] | 0.000 | 3.536 | 6.39 |
| M15 · WK_CORE | chand_atr3 | 630 | +1.082 | [+0.834, +1.348] | 0.000 | 2.937 | 11.10 |

### 4.3 Fractional Kelly sizing (0.25R–1.50R vs flat)

| TF · Tier | n | mean size | flat 1R total | flat 1R DD | Kelly total | Kelly DD | total/DD Kelly | total/DD flat 0.25R |
|---|---|---|---|---|---|---|---|---|
| M5 · SNIPER_Aplus | 320 | 0.26R | +114.4 | 16.45 | +28.6 | 4.11 | 6.97 | 6.96 |
| M5 · MASTER_WK_A | 696 | 0.25R | +345.4 | 15.99 | +86.5 | 4.66 | 18.57 | 21.59 |
| M5 · WK_CORE | 2,078 | 0.25R | +1256.7 | 14.34 | +315.4 | 3.58 | 88.09 | 87.76 |
| M15 · SNIPER_Aplus | 75 | 0.28R | +55.4 | 6.16 | +13.2 | 3.08 | 4.27 | 8.99 |
| M15 · MASTER_WK_A | 231 | 0.26R | +176.9 | 8.38 | +45.0 | 2.10 | 21.42 | 21.06 |
| M15 · WK_CORE | 630 | 0.25R | +531.5 | 10.38 | +135.2 | 2.60 | 52.00 | 51.11 |

> Kelly คำนวณจากสถิติของ tier ที่สะสมแบบ walk-forward (เริ่มที่ 0.5R จนครบ 10 ไม้ แล้วใช้ f* = p − (1−p)/b, half-Kelly, clip 0.25–1.50R) — ไม่ใช้สถิติจากอนาคต

### 4.4 P_nn_trend4 buckets (sizing driver ที่งาน order ระบุ)

| TF · Tier | Bucket | n | Net ATR/ไม้ | y2 |
|---|---|---|---|---|
| M5 · WK_CORE | p < thr(fold) | 1,091 | +0.696 | 79.8% |
| M5 · WK_CORE | thr ≤ p < 0.5 | 496 | +0.689 | 81.5% |
| M5 · WK_CORE | p ≥ 0.5 | 129 | -0.003 | 68.2% |
| M15 · WK_CORE | p < thr(fold) | 347 | +0.886 | 74.1% |
| M15 · WK_CORE | thr ≤ p < 0.5 | 143 | +0.582 | 72.7% |
| M15 · WK_CORE | p ≥ 0.5 | 42 | +1.088 | 83.3% |

> ไม่พบความสัมพันธ์แบบ monotone ระหว่าง P_nn_trend4 กับ expectancy (M5 bucket สูงสุดกลับติดลบ, M15 ไม่เรียงลำดับ) → ยังใช้เป็น sizing driver ไม่ได้

### 4.5 2,000-Run Stationary Block Bootstrap (block=5)

| TF | Tier | n | Exit | Median total (ATR) | 5% Worst Return (ATR) | 95% Worst MaxDD (ATR) | P(return<0) |
|---|---|---|---|---|---|---|---|
| M5 | WK_CORE | 2,078 | split_be4 | +1256.2 | +1127.5 | 19.9 | 0.000 |
| M5 | WK_CORE | 2,078 | fixed2 | +1269.4 | +1155.1 | 18.0 | 0.000 |
| M5 | WK_CORE | 2,078 | ema20_trail | +930.0 | +666.2 | 15.7 | 0.000 |
| M5 | WK_CORE | 2,078 | chand_atr3 | +1405.2 | +1082.0 | 38.4 | 0.000 |
| M15 | WK_CORE | 630 | split_be4 | +536.3 | +463.2 | 12.9 | 0.000 |
| M15 | WK_CORE | 630 | fixed2 | +476.9 | +415.3 | 12.7 | 0.000 |
| M15 | WK_CORE | 630 | ema20_trail | +347.9 | +264.3 | 9.7 | 0.000 |
| M15 | WK_CORE | 630 | chand_atr3 | +686.4 | +535.6 | 17.2 | 0.000 |

### 4.6 Cost stress (tier หลัก, split exit)

| TF | $0.30 | $0.60 | $1.00 |
|---|---|---|---|
| M5 | +0.605 | +0.428 | +0.192 |
| M15 | +0.844 | +0.750 | +0.626 |

### 4.7 ข้อสรุปงานที่ 3

- **Conformal abstain = GO** ในฐานะ quality ranking: ปฏิเสธ 90–92% ของสัญญาณ แต่กลุ่มที่ยอมรับ มี y2 สูงกว่า 31–38 pp และ y4 สูงกว่า 21–30 pp อย่างมีนัยสำคัญ
- **Chandelier ATR(3)**: expectancy สูงสุด (M15 +1.082 vs split +0.844 · M5 +0.687 vs +0.605) แต่ MaxDD โต 1.8–2.3 เท่า → **total/DD ดีขึ้นเฉพาะ M15** (61.8 vs 51.2) แต่ **แย่ลงที่ M5** (54.3 vs 87.6)
- **EMA20 trail**: total/DD ต่ำสุดในเกือบทุก tier (M5 46.8 · M15 54.4) — ใช้เป็นตัวเลือก ‘ลด DD’ ไม่ใช่ตัวสร้าง expectancy
- **Fractional Kelly = NO-GO**: total/DD ไม่ดีไปกว่า flat 0.25R — ขนาด position ที่ลดลงคือทั้งหมดของผลลัพธ์
- **BE→+4ATR split** ยังเป็นค่าอ้างอิงที่สมดุลที่สุดเมื่อคิด DD (M5 total/DD 87.6)

## 5. งานที่ 4 — Real Tick Orderflow Extension (DEFERRED)

| รายการ | ค่า |
|---|---|
| ไฟล์ที่พบ | 8 |
| วันที่มีข้อมูล (M5 / M15) | 4 / 4 |
| เกณฑ์ขั้นต่ำ | 30 วัน |
| สถานะ | **DEFERRED** |
| bars รวม (M5, 4 วัน) | 1,068 |
| spread เฉลี่ยจริง | $0.20/oz |
| mean abs(delta)/volume | 0.0316 |

**เหตุผล:** ไฟล์ tick-delta รายวันมีเพียง 4 วัน (เกณฑ์ขั้นต่ำ 30 วัน) จึงยังสรุปผลแบบ OOS ไม่ได้

**สิ่งที่ยืนยันได้ตอนนี้:** spread จริงเฉลี่ย ~$0.20/oz ใน 4 วันที่เก็บได้ ซึ่งสอดคล้องกับ cost model $0.24 spread + $0.06 slippage ที่ใช้ตั้งแต่ Phase 3 → คงต้นทุนเดิมไว้โดยไม่ต้องปรับ

**ยังไม่คำนวณ (เพราะ sample ไม่พอ):** Tick Absorption Ratio และ Adverse Selection (limit ที่ขอบโซน vs market หลัง Flip/LPS) — ต้องมี ≥30 วันจึงจะมีอำนาจสถิติ

## 6. สรุป GO / NO-GO รายองค์ประกอบ

| องค์ประกอบ | สถานะ | หลักฐาน (OOS) | หมายเหตุการใช้งาน |
|---|---|---|---|
| Master Wyckoff (structure) | **GO** | M5 +0.605 ATR/ไม้ (n=2,078, PF 2.17, 5/5 folds) · M15 +0.844 (n=630, PF 2.82, 5/5 folds) | ใช้เป็นแกนหลักของ stack; รอด cost $1.00 ทั้ง 2 TF |
| HGB bounce_2_atr top-20% | **NO-GO (additive)** | M5 lift +0.0 pp (-2.8…+2.8) p=0.9980 · M15 +5.0 pp (-0.7…+10.6) p=0.0844 | ไม่มี incremental lift ใน entry-anchored protocol — เก็บไว้เป็น feature เท่านั้น |
| ZoneTimeSeriesNet + conformal | **GO (filter)** | lift เดี่ยว M15 +6.4 pp (+1.1…+11.8) p=0.0184 · accepted y2 68.0% (M5) / 75.5% (M15) | ใช้เป็น abstain/ranking gate; ไม่ควรใช้แทน structure |
| SQZMOM_LB + MACDL (tuned) | **WATCHLIST** | M5 lift +0.6 pp (-1.8…+2.9) p=0.6372 · M15 +4.2 pp (-0.3…+8.6) p=0.0648 | ใช้ได้เฉพาะ M15 และเมื่อไม่ AND กับ gate อื่น |
| Squeeze→Explode | **WATCHLIST** | M5 -0.403 ATR/ไม้ (n=90) · M15 +13.9 pp (+1.8…+26.0) p=0.0249 | n น้อย (54–90) และ trigger มาช้า 5–6 แท่ง — ใช้เป็น confirmation ไม่ใช่ entry |
| Time-Decay Guard (entry filter) | **NO-GO** | M5 +0.605 → -0.035 · M15 +0.844 → +0.299 | ห้ามใช้เป็น entry filter; ใช้เป็น exit/time-stop ได้ |
| Kalman fair-value residual | **NO-GO** | M5 -3.8 pp (-10.0…+2.3) p=0.2216 · M15 +3.7 pp (-2.7…+10.1) p=0.2598 | incremental เหนือ WK ก็ไม่ผ่าน (p≥0.62) |
| Liquidity Vacuum ≥3 ATR | **WATCHLIST** | CSV: M5 y4 +3.1 pp p=0.021 · M15 y4 +6.7 pp p=0.007 · cache: ns | ผลขึ้นกับหน้าต่างข้อมูล — ต้อง replicate |
| Chandelier ATR(3) trail | **GO (M15) / OPTIONAL (M5)** | M5 WK +0.687 · M15 WK +1.082 ATR/ไม้ | total/DD ดีขึ้นเฉพาะ M15; M5 DD โตกว่า — ใช้กับ M15 หรือลด size |
| EMA20 trail | **WATCHLIST** | total/DD กลาง ๆ (M5 46.8 · M15 54.4) | ใช้เป็นตัวเลือก ‘ลด DD’ ไม่ใช่ตัวสร้าง expectancy |
| Fractional Kelly sizing | **NO-GO** | total/DD ไม่ดีกว่า flat 0.25R | ใช้ flat 0.25–0.50R |
| Tick absorption / adverse selection | **DEFERRED** | 4 วัน < 30 | รอเก็บข้อมูลเพิ่ม |

## 7. ข้อจำกัด & ข้อเสนอ

1. **Cross-asset ไม่ทับหน้าต่างหลัก**: MT5 cache ของ DXYm/XAGUSDm/JPYm ครอบเฉพาะ 2026-07→12 (10k bars) ขณะที่ CSV หลักคือ 2024-09→2025-09 → Kalman/Vacuum วัดได้เฉพาะหน้าต่างย่อย และ multi-asset channels ของ NN เป็นศูนย์ในหน้าต่างหลัก (coverage 0%)
2. **Over-gating**: การ AND ทุกองค์ประกอบเหลือ n=5–76 ไม้ — ตัวเลขแรงแต่ CI กว้างมาก ดังนั้นรายงานแบบ tier และใช้เฉพาะ tier ที่ n ≥ 75 ในการตัดสิน
3. **Entry protocol ต่างจาก Phase 1–3**: งานนี้ entry ที่ close ของแท่ง trigger ทำให้ base rate สูงขึ้น (M5 65.4% vs 39.0% touch-anchored) — ห้ามนำตัวเลขข้าม phase มาเทียบตรง ๆ
4. **NN AUC ลดลง** ภายใต้ purged refit (M5 b2 0.699, t4 0.652; M15 b2 0.677, t4 0.607) เทียบกับ artifact เดิม 0.711/0.719 — เพราะ artifact เดิมเทรนบน 60% แรกและวัด OOS ครั้งเดียว
5. **Tick orderflow ยังสรุปไม่ได้** (4 วัน) — ต้องรอ ≥30 วันก่อนวัด absorption/adverse selection
6. **ข้อเสนอ**: (ก) ใช้ `WK_CORE` เป็น production candidate พร้อม flat 0.25–0.50R และ Chandelier ATR(3) แบบมี DD cap (ข) เดินหน้าเก็บ tick-delta 30+ วัน (ค) เก็บ DXY/XAG history ให้ทับหน้าต่างหลักเพื่อทดสอบ Kalman ใหม่ (ง) forward-test แบบ paper 60–90 วันก่อนใช้จริง

## 8. ไฟล์ที่ส่งมอบ & การรันซ้ำ

| ไฟล์ | เนื้อหา |
|---|---|
| `phase4/results/phase4_summary.json` | ผลลัพธ์ machine-readable ทั้ง 4 งาน (ตาราง/CIs/p-values/ bootstrap) |
| `phase4/results/PHASE4_FINAL_REPORT_TH.md` | รายงานนี้ |
| `phase4/results/phase4_run_log.txt` | log การรัน |
| `phase4/p4_core.py` | primitives: enrichment, entry/exit simulation, dedup, stats, purged folds |
| `phase4/p4_ml.py` | purged WF HGB + ZoneTimeSeriesNet + split conformal |
| `phase4/run_phase4.py` | orchestrator 4 งาน |
| `phase4/write_phase4_report.py` | ตัวสร้างรายงานนี้ |
| `phase4/RUN_PHASE4.bat` | รันทั้ง 2 ขั้นตอนในคำสั่งเดียว |

```bat
cd F:\XAUUSD_AI_Suite\research_hub\phase4
F:\XAUUSD_AI_Suite\venv\Scripts\python.exe run_phase4.py --tf ALL --tasks all --folds 5 --epochs 16
F:\XAUUSD_AI_Suite\venv\Scripts\python.exe write_phase4_report.py
```

---

*รายงานนี้สร้างอัตโนมัติจาก `phase4_summary.json` เมื่อ 2026-12-07T03:40:44.390507+00:00 · ตัวเลขทุกตัวอ่านจาก JSON โดยตรง ไม่มีการพิมพ์ด้วยมือ*