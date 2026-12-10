# PHASE 2 — FINAL MASTER SUMMARY (Batch 1–6, ข้อ 1–26)

> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  
> สร้างเมื่อ `2026-12-06T20:05+07:00` · รวบรวมจาก `PHASE2_BATCH_1..6_SUMMARY.md` และ `phase2_batch_1..6.json`  
> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ; การนำไปใช้ต้องรออนุมัติ  
> ไฟล์นี้คือ **สารบัญตัดสินใจ**: เรียงข้อที่ `PROPOSED` (ชนะ OOS) ตามความแข็งแรงของหลักฐาน แยกจากข้อที่ `NOT SUPPORTED` (ควรตัดทิ้ง)

---

## 0. ภาพรวม 26 ข้อ

| Batch | หัวข้อ | PROPOSED | NOT SUPPORTED |
|---|---|---|---|
| 1 | โมเดล/ระบบหลัก (1–4) | 1, 2 (M5), 3, 4 | 2c, 2d (M15/DXY increment) |
| 2 | โครงสร้างตลาด (5–8) | 6 (M5), 7, 8 | 5, 6 (M15) |
| 3 | จุลภาค/วินัย (9–13) | 11, 13 | 9, 10, 12 |
| 4 | พฤติกรรมทองคำ (14–17) | 15 | 14, 16, 17 |
| 5 | เวลา/แท่งเทียน (18–22) | 18, 19 | 20, 21, 22 |
| 6 | Trendline/Price Action (23–26) | 25 | 23, 24, 26 |
| **รวม** | **26 ข้อ** | **13 ข้อ** | **13 ข้อ** |

**ตัวเลข PROPOSED ทั้งหมด: 1, 2, 3, 4, 6, 7, 8, 11, 13, 15, 18, 19, 25**  
**ตัวเลข NOT SUPPORTED ทั้งหมด: 5, 9, 10, 12, 14, 16, 17, 20, 21, 22, 23, 24, 26**  
(ข้อ 2 และ 6 เป็น PROPOSED เฉพาะ M5; รายละเอียดอยู่ในตารางด้านล่าง)

> หมายเหตุความต่างของข้อมูล: Batch 1–2 ใช้ทั้ง CSV (M5 50k / M15 15k) และ MT5 จริงปี 2026; Batch 3 ใช้ tick 49 วัน + CSV; Batch 4–6 ใช้ CSV ชุดเดียวกัน (2024-09-08 → 2025-09-30). ตัวเลขข้าม Batch จึงเทียบกันได้ในเชิงทิศทาง ไม่ใช่ชุดข้อมูลเดียวกันทั้งหมด

---

## 1. PROPOSED — ข้อที่ชนะ OOS (เรียงตามความแข็งแรงของหลักฐาน)

### Tier A — หลักฐานแข็งแรง ใช้ได้จริง (7 ข้อ)

| อันดับ | ข้อ | ข้อสรุป | หลักฐาน OOS / WF | TF |
|---|---|---|---|---|
| 1 | **1. HGB ทาย `bounce_2_atr`** | เปลี่ยน target ของโมเดลจาก `mfe_r` เป็น `bounce_2_atr` | AUC 0.678 (M5) / 0.6856 (M15); ΔAUC +0.040 / +0.050 (p=0.001); lift top-20% +18.4 / +25.2 pp | M5+M15 |
| 2 | **2. Pre-Zone + Touch Trigger** | ใช้ Pre-Zone (HGB + mitigation≤50%) ร่วมกับ Touch Trigger | BOTH 70.8% vs NEITHER 35.6% (**+35.2 pp**, p<0.001, n=72); M15 Pre-Zone เดี่ยว 64.6% vs 36.4% | M5 (ทั้งคู่) / M15 (Pre-Zone เดี่ยว) |
| 3 | **11. Sweep Snapback Speed** | `SNAP_1` (ปิดกลับพ้นโซนใน 1 แท่ง) เป็น early-confirmation ที่แรงมาก | 52.5% vs STUCK_3 4.7% (**+41.9 pp**, p<0.001); WF +42.4 pp, 5/5 folds | M5 (ทดสอบบน CSV M5 เท่านั้น) |
| 4 | **15. Zone Domino / Cascade** | หลังโซนใกล้พัง 2+ โซนใน 24 ชม. โซนถัดไปอ่อนลง → demote | 2+ vs 0: −8.2 pp (M5 OOS), −12.2 pp (M15 OOS), p≤0.002; WF ลบ 5/5 ทั้งคู่ | M5+M15 |
| 5 | **18. Time-to-Bounce** | แท่งแรกไม่ดีด ≥0.5×ATR → โอกาสเด้งเหลือ ~25% → time-stop/demote ตั้งแต่แท่งแรก | 25.3% vs 41.9% (**−16.5 pp**, p<0.001); 6 แท่ง 24.1% (M5) / 20.6% (M15); ไม่ลดลงอีกหลังแท่งแรก | M5+M15 |
| 6 | **19. Touch Candle Shape** | Pin bar ไส้ถูกทิศ (≥60%) เป็นตัวเสริมที่แรง; PIN_AGAINST เป็นตัวลบ | 52.4% vs NORMAL 35.8% (**+15.2 pp**); OOS +15.8 pp; WF +13.2 pp, 5/5 (M15 +11.7 pp, 5/5) | M5+M15 |
| 7 | **25. Fakey / 3-Bar Confirmation** | รอ confirmation ที่ขอบโซน (fakey หรือ 3-bar reversal) ภายใน 2 แท่ง ก่อนถือว่าโซนใช้งานได้ | 62.3% vs NONE 36.5% (**+25.8 pp**); remaining-2ATR (ตัดอคติ) 47.9% vs 33.4% (**+14.5 pp**), OOS +16.9 pp; WF +20.0 pp, 5/5 | M5+M15 |

### Tier B — ชนะ OOS แต่มีเงื่อนไข (2 ข้อ)

| อันดับ | ข้อ | ข้อสรุป | หลักฐาน OOS | TF |
|---|---|---|---|---|
| 8 | **7. Draw on Liquidity** | โซนที่เป้าหมายสภาพคล่องฝั่งตรงข้ามอยู่**ไกล** (>2–3 ATR) เด้งดีกว่าโซนที่เป้าใกล้ (สวนสมมติฐานเดิม) | M5: ใกล้ <2 ATR 37.0% vs ไกล ≥3 ATR 42.8% (**−5.8 pp**, p=0.0072); M15 <2 vs ≥2 **−8.6 pp** (p=0.0186) | M5+M15 (ทิศเดียวกัน) |
| 9 | **6. Market Regime × Trend Alignment** | เฉพาะ M5: ใน TREND/RANGE โซนตามเทรนด์เด้งดีกว่าสวนเทรนด์ | M5 TREND +8.9 pp (p=0.029), RANGE +14.1 pp (p=0.0027), รวม +7.8 pp (p<0.001); **M15 ไม่ยืนยัน (−6.0 pp, ns)** | M5 เท่านั้น |

### Tier C — PROPOSED แต่เป็นเครื่องมือ/โครงสร้าง ไม่ใช่ edge (4 ข้อ)

| อันดับ | ข้อ | สิ่งที่พร้อมใช้ | หลักฐาน |
|---|---|---|---|
| 10 | **8. Live Zone Accuracy Scoreboard** | CLI + JSON/CSV ตรวจ 7/14 วันจริง พร้อมสเปก live log | รันได้จริง: 7d 234 โซน (35.5%), 14d 435 โซน (36.8%); drift ไม่มีนัยสำคัญ |
| 11 | **13. Overtrade / Tilt Guard** | สเปก UI-only (NORMAL→CAUTION→TILT→LOCKOUT + ข้อความไทย) | calibrate 8,388 สัญญาณ; **ไม่พบ loss clustering** (streak3 ratio 0.93) → เป็น guard ด้านวินัย ไม่ใช่ edge decay |
| 12 | **3. Schema `xauusd-zone-llm` v3** | JSON Schema + prompt + 9 ตัวอย่างจริง + label rule ใหม่ | พร้อมใช้ แต่ยังไม่แก้ `app/` |
| 13 | **4. Tick-Rule Delta Store** | สคริปต์เก็บ tick delta รายวัน (idempotent) | 8 ไฟล์-วันจริง 1.6M ticks; rho กับ proxy 0.71–0.78 |

### ลำดับที่แนะนำให้นำไปใช้ (หลังอนุมัติ)

1. **ข้อ 1** — อัปเกรด target ของ HGB (ผลกระทบกว้างสุด, หลักฐานแน่นสุด)
2. **ข้อ 25 + 19 + 11** — รวมเป็น **confirmation state machine** เดียว: candle shape ที่แท่งสัมผัส → confirmation ภายใน 2 แท่ง → snapback state ระหว่างถือ
3. **ข้อ 2** — Pre-Zone + Trigger (M5) เป็นชั้นตัดสินใจก่อนยิง
4. **ข้อ 15 + 18** — demote/time-stop filter (ลดโซนแย่ก่อนแสดงผล)
5. **ข้อ 7 + 6** — context score (draw distance, regime alignment M5)
6. **ข้อ 8 + 13** — monitoring/วินัย UI
7. **ข้อ 3 + 4** — schema v3 + tick delta (โครงสร้างข้อมูล)

> **ข้อควรระวังก่อนรวม:** ข้อ 19 (pin), 25 (confirmation), 11 (snapback) มีความทับซ้อนกันเชิงแนวคิด — ต้องวัด **incremental lift แบบเลือกทีละตัว** บน holdout ชุดเดียว ก่อนรวมเป็นคะแนนเดียว (ยังไม่ได้ทำใน Phase 2 นี้)

---

## 2. NOT SUPPORTED — ข้อที่ควรตัดทิ้ง (13 ข้อ)

| ข้อ | สมมติฐานที่ถูกทดสอบ | ผลลัพธ์ | ข้อสรุป |
|---|---|---|---|
| **5** | Cross-Metal / Multi-Currency SMT | SMT_FULL OOS +10.5 pp (p=0.096) M5, +3.0 pp (p=0.62) M15 | ไม่ผ่านเกณฑ์ทั้งสอง TF |
| **9** | Spread >2.5× เฉลี่ย ทำให้โซนทะลุ | 4 event bars / 10,000 แท่ง, โดนโซน 1 ครั้ง | ทดสอบไม่ได้ (กฎแทบไม่ trigger) |
| **10** | Equal-Tick Bars 1,000 ticks แม่นกว่า M5 | ETB 32.6% vs M5 36.3% (−3.7 pp, p=0.15); confluence +3.0 pp (ns) | ไม่แม่นกว่า/ไม่เสริม |
| **12** | Asian Range <25% ADR → fakeout/ทิศทางวัน | 4 วันจาก 167; fakeout 0% (n=4); sensitivity 30–40% แบน | ไม่มีสัญญาณ |
| **14** | กวาดชั้นแรกแล้วไปเด้งที่ Extreme | swept→extreme 27.0% vs base 39.0% (−12 pp); reach แค่ 9.4% | สมมติฐานกลับทาง; ใช้เป็น state HOLD/SWEPT เท่านั้น |
| **16** | โซนใกล้เลขกลม ±$2 เด้งดีกว่า | M5 +0.1 pp (p=0.96), M15 +1.6 pp (p=0.59); OOS ไม่ยืนยัน | ไม่มีผล |
| **17** | Day-of-Week bias | M5 ไม่พบ; M15 ศุกร์ +6.0 pp แต่ M5 สวนทาง | ไม่เสถียร |
| **20** | ATR ต่ำสุดใน 50 แท่งก่อนสัมผัส | strict −0.1 pp (M5) / +1.1 pp (M15), p≥0.82 | ไม่มีผล |
| **21** | Post-news cool-down 15 vs 30–60 นาที | M5 0–15m +9.5 pp แต่ OOS +5.8 (p=0.19); M15 ไม่มีโซน 0–15m | ขัดแย้งระหว่าง TF |
| **22** | Partial-TP ดีกว่า Full-TP | mean diff OOS +0.014 (M5, p=0.52) / +0.035 (M15, p=0.13) | expectancy ไม่ต่าง (PF ดีขึ้นแต่ยังไม่พอ) |
| **23** | Trendline ชนครั้งที่ 3 เด้ง / sweep ไปโซนหลัง | TL_TOUCH 35.3% vs FAR 51.4% (ต่ำกว่า!); sweep −16.7 pp | สมมติฐานหลักไม่จริง (แต่ swept เป็น negative filter ที่ควรทดสอบแยก) |
| **24** | Quasimodo ให้ win rate สูงกว่าโซนทั่วไป | M5 −0.8 pp (ns), OOS −4.6 pp (p=0.092); M15 +2.1 pp (ns) | proxy ไม่ให้ edge |
| **26** | Trendline slope มีผล | M5 ~0; M15 full −17.2 pp แต่ OOS หาย | ไม่เสถียร |

### Salvage (ยังไม่ใช่ PROPOSED แต่ไม่ควรทิ้งถาวร)

- **ข้อ 23:** TL_SWEPT แย่กว่า TL_FAR ~16–17 pp ทั้ง M5/M15 และ OOS — เป็น **negative filter** ที่มีหลักฐานดี; ต้องทดสอบเป็นข้อแยกก่อน
- **ข้อ 20:** M15 ใช้ ATR ≤1.25× median ให้ +12.1 pp (OOS +12.4, p=0.006) แต่ M5 ไม่เห็น — ต้องทดสอบเฉพาะ M15
- **ข้อ 21:** M5 0–15 นาทีหลัง impulse +9.5 pp (full) — OOS อ่อน; ถ้าจะใช้ต้อง pre-register ใหม่
- **ข้อ 22:** partial TP ลด std/PF ดีขึ้นชัด (PF 1.74 vs 1.57 M5) แม้ mean ไม่ต่าง — เป็น risk-management option ไม่ใช่ edge

---

## 3. ภาพรวมเชิงสถาปัตยกรรม (ถ้าจะนำ PROPOSED ไปใช้)

```
Zone Engine (เดิม)
   │
   ├─ Feature Layer
   │    ├─ HGB bounce_2_atr probability            (ข้อ 1)
   │    ├─ Pre-Zone: mitigation / DXY projection    (ข้อ 2, M5)
   │    ├─ Draw distance to liquidity (ATR)         (ข้อ 7)
   │    ├─ Regime: ADX/ER × trend alignment (M5)    (ข้อ 6, M5 only)
   │    ├─ Candle shape: PIN_FAV / PIN_AGAINST      (ข้อ 19)
   │    └─ Confirmation: fakey / 3-bar (0–2 bars)   (ข้อ 25)
   │
   ├─ Decision / Display Gate
   │    ├─ cascade 2+ failures → demote             (ข้อ 15)
   │    ├─ stuck after bar 1 → time-stop/demote     (ข้อ 18)
   │    └─ trendline swept → demote (salvage 23)    (ยังไม่ PROPOSED)
   │
   ├─ In-trade Monitoring
   │    └─ snapback state SNAP_1 / SNAP_2_3 / STUCK (ข้อ 11)
   │
   └─ Ops / UI
        ├─ 7/14-day accuracy scoreboard             (ข้อ 8)
        ├─ tilt guard (behavioral)                  (ข้อ 13)
        └─ LLM schema v3 + tick delta store         (ข้อ 3, 4)
```

**หลักการรวม:** ทุกข้อที่ PROPOSED เป็น **filter/context/state** ไม่มีข้อใดเป็น Entry/SL/TP อัตโนมัติ; คะแนนรวมต้องคงเป็น “zone quality score” ตามกฎ Zone-Only เดิม

---

## 4. ก่อนนำไปใช้จริง (กัน overfit)

1. **Holdout ครั้งเดียว:** กันข้อมูล 6–12 เดือนล่าสุดที่ยังไม่เคยใช้ใน Batch 1–6 ไว้เป็น final holdout; ทดสอบคะแนนรวม (ข้อ 1+2+6+7+15+18+19+25) เพียงครั้งเดียวก่อนแก้ `app/`
2. **Incremental test:** วัด lift ทีละฟีเจอร์แบบ nested (base → +HGB → +confirmation → +candle → +cascade → +time-stop) เพื่อกัน double counting
3. **Cost model:** หัก spread/commission ใน simulation (ข้อ 22 ยัง gross) ก่อนสรุป expectancy
4. **TF gating:** ข้อ 2 (ทั้งคู่) และ 6 ใช้เฉพาะ M5; ห้ามใช้กับ M15 โดยไม่มีหลักฐานใหม่
5. **Live log ก่อน/หลัง:** ใช้ scoreboard (ข้อ 8) เทียบ prediction จริงกับ outcome จริงก่อนเชื่อตัวเลข OOS
6. **Multiple testing:** 26 ข้อมีหลายร้อย contrasts — ค่า p ใกล้ 0.05 ที่ไม่มี WF/OOS ซ้ำควรถือว่า exploratory

---

## 5. ข้อจำกัดร่วมของทั้ง Phase 2

1. **ข้อมูลไม่เป็นชุดเดียว:** Batch 1–2 มี MT5 2026 (สั้น ~35–50 วัน), Batch 4–6 CSV 2024-09→2025-09; ผลอาจไม่ transfer ข้ามยุคตลาด
2. **Zone-Only proxy:** ทุกตัวเลขเป็นคุณภาพโซน/เส้นทางราคา ไม่ใช่ P&L จริง; ไม่มี slippage, swap, commission
3. **Path assumption:** intrabar target/stop ใช้สมมติฐาน limit-before-stop (ข้อ 22) — OHLC ไม่บอกลำดับจริง
4. **Proxy หลายตัว:** Delta = close-location proxy; ETB = quote ticks; QM = sweep-and-reclaim; Trendline = fractal 2 แท่ง
5. **n เล็กในหลายข้อย่อย:** ข้อ 9, 12, 18 (T≥8), 21 (M15), 23 (M15) — CI กว้าง
6. **ยังไม่มี live log ของ production** จึงยังไม่สามารถ replay prediction จริงได้ (ข้อ 8 เตรียมไว้)

---

## 6. ไฟล์อ้างอิง

| ไฟล์ | เนื้อหา |
|---|---|
| `phase2/results/PHASE2_BATCH_1_SUMMARY.md` | ข้อ 1–4 (โมเดล, pre-zone, schema, tick store) |
| `phase2/results/PHASE2_BATCH_2_SUMMARY.md` | ข้อ 5–8 (SMT, regime, draw, scoreboard) |
| `phase2/results/PHASE2_BATCH_3_SUMMARY.md` | ข้อ 9–13 (spread, ETB, snapback, Asian, tilt) |
| `phase2/results/PHASE2_BATCH_4_SUMMARY.md` | ข้อ 14–17 (extreme, domino, round numbers, DOW) |
| `phase2/results/PHASE2_BATCH_5_SUMMARY.md` | ข้อ 18–22 (time-stop, candle, squeeze, news, partial TP) |
| `phase2/results/PHASE2_BATCH_6_SUMMARY.md` | ข้อ 23–26 (trendline, QM, confirmation, slope) |
| `phase2/results/phase2_batch_1..6.json` | ตัวเลขดิบทั้งหมด |
| `phase2/results/csv/batch3..6_*.csv` | ตารางหลักฐานรายข้อ |

> **สรุปสุดท้าย:** 13 ข้อ PROPOSED (7 ข้อหลัก + 2 ข้อมีเงื่อนไข + 4 เครื่องมือ) และ 13 ข้อ NOT SUPPORTED  
> ข้อที่ควรเริ่มก่อน: **1, 25, 19, 11, 2, 15, 18** — แต่ทั้งหมดต้องผ่าน final holdout + incremental test ก่อนแตะ `app/`
