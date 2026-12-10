# Phase 2 — Batch 6 Summary (ข้อ 23–26)

> **XAUUSD AI Suite / Research Hub Phase 2** — Zone-Only, closed-bar causal, walk-forward OOS  
> สร้างเมื่อ `2026-12-06T13:02:14.252557+00:00` · รันโดย `phase2/run_phase2_batch6.py`  
> ข้อมูล: CSV M5 50,000 แท่ง (2024-09-08 23:05 UTC → 2025-09-30 16:30 UTC) และ M15 15,000 แท่ง (2024-10-03 04:15 UTC → 2025-09-30 16:30 UTC)  
> **ไม่มีการแก้ `app/` แม้แต่ไฟล์เดียว** — ทุกข้อเป็นข้อเสนอ `PROPOSED` / `NOT SUPPORTED`

> ตัวเลขทุกตัวถูกอ่านจาก `phase2_batch_6.json`; trendline ใช้เฉพาะ pivot ที่ยืนยันแล้ว (j+2 ≤ touch) และข้อ 25 มีการวัดซ้ำแบบ 'remaining 2×ATR จากราคาที่แท่งสัมผัสปิด' เพื่อตัดอคติของแท่งยืนยันที่วิ่งไปแล้ว

## 0. บทสรุปผู้บริหาร (Executive Summary)

**ข้อ 23 — Trendline Touch #3 vs Sweep → `NOT SUPPORTED`**

- สร้างเส้นได้ 4,711 โซน (56.2% ของ M5) — TL_TOUCH 278 โซน, TL_SWEPT 3,073 โซน
- ชนเส้นครั้งที่ 3 ไม่ได้เด้งดีกว่า: TL_TOUCH 35.3% เทียบ TL_FAR 51.4% และ TL_NEAR 45.9% → touch vs rest **-3.8 pp** (-9.6…+2.0), p=0.1966
- แต่ 'เส้นถูกกวาด' แย่ชัด: TL_SWEPT 34.7% เทียบ TL_FAR 51.4% → **-16.7 pp** (-20.7…-12.7), p<0.001 (OOS **-17.6 pp** (-23.8…-11.3), p<0.001)
- ข้อสรุป: สมมติฐาน 'ชนครั้งที่ 3 แล้วเด้ง' ไม่จริง; ตัวที่มีประโยชน์คือ **หลีกเลี่ยงโซนที่เส้น trendline ถูกกวาด** (negative filter)

**ข้อ 24 — Quasimodo (QM) Pattern → `NOT SUPPORTED`**

- QM proxy (sweep + reclaim + displacement ที่ origin) เกิด 819 โซน (9.8% ของ M5) / 214 (9.4% ของ M15)
- เด้งไม่ต่างจากโซนทั่วไป: M5 38.2% vs 39.1% → **-0.8 pp** (-4.3…+2.7), p=0.6398; OOS **-4.6 pp** (-10.0…+0.8), p=0.0920
- M15 OOS **+2.1 pp** (-9.4…+13.6), p=0.7228 และ M5 WF (QM): lift เฉลี่ย **-1.1 pp**, เป็นบวก 2/5 folds

**ข้อ 25 — Fakey / 3-Bar Reversal Confirmation → `PROPOSED`**

- โซนที่มี confirmation ที่แท่งสัมผัส (fakey หรือ 3-bar reversal): 403 โซน เด้ง **62.3%** เทียบ NONE 36.5% → **+25.8 pp** (+20.9…+30.6), p<0.001
- ควบคุมอคติด้วย 'remaining 2×ATR จากราคาปิดแท่งสัมผัส' แล้วยังได้ **47.9%** เทียบ 33.4% → **+14.5 pp** (+9.5…+19.5), p<0.001; OOS **+16.9 pp** (+8.9…+25.0), p<0.001
- M15 ก็แรง: bounce 65.2% vs 36.5%; M5 WF (confirmed): lift เฉลี่ย **+20.0 pp**, เป็นบวก 5/5 folds
- confirmation ช้า 1–2 แท่งก็ยังดีกว่า NONE (**+15.6 pp** (+11.7…+19.6), p<0.001) แต่ไม่ต่างจากทันที (**-1.1 pp** (-7.3…+5.0), p=0.7181) — ใช้ 'มี confirmation ภายใน 2 แท่ง'

**ข้อ 26 — Trendline Slope → `NOT SUPPORTED`**

- M5 ไม่มีความต่างตามความชัน: steep 39.0% vs flat 41.4% → **-2.4 pp** (-8.2…+3.3), p=0.4087; Spearman +0.003
- M15 เห็น steep แย่กว่า flat ใน full (**-17.2 pp** (-27.9…-6.6), p=0.0015) แต่ OOS หายไป (**-8.0 pp** (-26.4…+10.4), p=0.3944) → ไม่เสถียร

| ข้อ | สถานะ | หลักฐานย่อ |
|---|---|---|
| 23. Trendline #3 vs Sweep | **NOT SUPPORTED** | TL_TOUCH 35.3% vs TL_FAR 51.4%; TL_SWEPT -16.7 pp vs far |
| 24. Quasimodo | **NOT SUPPORTED** | QM 38.2% vs 39.1% (M5 OOS -4.6 pp, p=0.0920) |
| 25. Fakey / 3-bar confirm | **PROPOSED** | confirmation 62.3% vs 36.5%; remaining +14.5 pp; WF 5/5 |
| 26. Trendline Slope | **NOT SUPPORTED** | M5 no effect; M15 full -17.2 pp but OOS -8.0 pp |

## 1. ระเบียบวิธีและสิ่งที่ควบคุม (Methodology)

| หัวข้อ | วิธีที่ใช้ใน Batch นี้ |
|---|---|
| Timezone | server EET/EEST → UTC (`hub.core.server_to_utc`) |
| Causality | trendline ใช้ pivot ที่ confirm แล้ว (j+2 ≤ touch); QM ใช้แท่ง origin; confirmation ใช้แท่ง ≤ i หรือ i+1/i+2 ที่โซนยัง valid |
| OOS | 60% IS / 40% OOS ตามเวลา + walk-forward 5 folds |
| โซน | FVG / displacement-OB เดิม; R = max(width, 0.5×ATR) |
| Trendline | เส้นตรงผ่าน swing low/high ที่ confirm 2 ข้าง; DEMAND ต้องเป็น rising lows, SUPPLY falling highs; slope/ATR ต่อแท่ง |
| เป้าหมายคู่ | `bounce_2_atr` หลัก + `bounce_2R`; ข้อ 25 เพิ่ม `remaining 2×ATR` นับจากราคาปิดแท่งสัมผัส |
| สถิติ | Wilson 95% CI, two-proportion z-test, Spearman, walk-forward |

### 1.1 กติกาตัดสิน `PROPOSED` / `NOT SUPPORTED` (ประกาศล่วงหน้า)

- **ข้อ 23:** PROPOSED ต่อเมื่อ TL_TOUCH เด้งดีกว่า TL_FAR/NEAR อย่างมีนัยสำคัญ ทั้ง M5/M15 + OOS ไปทางเดียวกัน
- **ข้อ 24:** PROPOSED ต่อเมื่อ QM เด้งดีกว่า non-QM อย่างมีนัยสำคัญทั้งสอง TF และ OOS
- **ข้อ 25:** PROPOSED ต่อเมื่อ confirmation ที่แท่งสัมผัสให้ lift มีนัยสำคัญทั้งสอง TF, OOS ไปทางเดียวกัน, WF ≥4/5 **และ**ยังอยู่หลังควบคุม remaining-2ATR
- **ข้อ 26:** PROPOSED ต่อเมื่อ slope bucket ใดให้ผลต่างมีนัยสำคัญ ทิศเดียวกันทั้งสอง TF และ OOS

## 2. ข้อ 23 — Trendline Touch #3 vs Trendline Sweep

### 2.1 นิยาม

- เส้นแนวรับ/ต้านจาก swing low/high ที่ confirmed 2 แท่ง; ต้องมีทิศขึ้น (DEMAND) หรือลง (SUPPLY)
- TL_TOUCH = |distance| ≤ 0.2×ATR · TL_NEAR ≤0.75×ATR · TL_SWEPT = close เลยเส้น > 0.1×ATR · TL_FAR = อื่น ๆ

### 2.2 กลุ่มและอัตราเด้ง (เฉพาะโซนที่มีเส้น valid)

| TF | กลุ่ม | n | ≥2×ATR (95% CI) | ≥2R | หลุดโซน |
|---|---|---|---|---|---|
| M5 | TL_TOUCH | 278 | 35.3% (29.9–41.0) | 45.7% | 65.5% |
| M5 | TL_NEAR | 615 | 45.9% (42.0–49.8) | 62.9% | 54.1% |
| M5 | TL_FAR | 745 | 51.4% (47.8–55.0) | 62.8% | 49.3% |
| M5 | TL_SWEPT | 3,073 | 34.7% (33.1–36.4) | 46.8% | 65.5% |
| M15 | TL_TOUCH | 75 | 40.0% (29.7–51.3) | 56.0% | 58.7% |
| M15 | TL_NEAR | 180 | 48.3% (41.1–55.6) | 60.6% | 52.2% |
| M15 | TL_FAR | 227 | 50.7% (44.2–57.1) | 64.8% | 48.9% |
| M15 | TL_SWEPT | 863 | 33.8% (30.8–37.1) | 46.5% | 65.2% |

### 2.3 Contrasts

| TF | Sample | TOUCH vs rest | TOUCH vs SWEPT | SWEPT vs FAR |
|---|---|---|---|---|
| M5 | full | **-3.8 pp** (-9.6…+2.0), p=0.1966 | **+0.5 pp** (-5.3…+6.4), p=0.8594 | **-16.7 pp** (-20.7…-12.7), p<0.001 |
| M5 | oos | **-2.4 pp** (-11.5…+6.7), p=0.6003 | **+2.4 pp** (-6.8…+11.6), p=0.6145 | **-17.6 pp** (-23.8…-11.3), p<0.001 |
| M15 | full | **+1.1 pp** (-10.3…+12.5), p=0.8498 | **+6.2 pp** (-5.4…+17.7), p=0.2946 | **-16.8 pp** (-24.1…-9.6), p<0.001 |
| M15 | oos | **+4.2 pp** (-14.2…+22.7), p=0.6511 | **+9.5 pp** (-9.1…+28.1), p=0.3172 | **-16.3 pp** (-28.2…-4.3), p=0.0076 |

- M5 WF (TL_TOUCH): lift เฉลี่ย **-3.2 pp**, เป็นบวก 2/5 folds; M15: lift เฉลี่ย **+3.9 pp**, เป็นบวก 3/5 folds
- share M5: {'TL_NEAR': 13.1, 'TL_SWEPT': 65.2, 'TL_TOUCH': 5.9, 'TL_FAR': 15.8} · M15: {'TL_SWEPT': 64.2, 'TL_FAR': 16.9, 'TL_TOUCH': 5.6, 'TL_NEAR': 13.4}

### 2.4 อ่านผล (ข้อ 23)

- 'ชน trendline ครั้งที่ 3' ไม่ได้ให้การเด้งที่ดีกว่าโซนไกลจากเส้น (จริง ๆ ต่ำกว่า) → สมมติฐานไม่ผ่าน
- สิ่งที่เห็นชัดและสม่ำเสมอคือ **โซนที่เส้นถูกกวาด (close หลุดเส้น) เด้งต่ำกว่า TL_FAR ~16–17 pp** ทั้ง M5/M15 และ OOS — ใช้เป็น negative filter ได้
- ข้อจำกัด: ไม่ได้ track 'โซนด้านหลังเส้น' แยก; การวัดคือ bounce ของโซนที่ถูกสัมผัส ณ แท่งนั้น
- **สถานะ: `NOT SUPPORTED`**

## 3. ข้อ 24 — Quasimodo (QM) Pattern

### 3.1 นิยาม (honest proxy)

- QM proxy: แท่ง origin ของโซนกวาด swing ที่ confirmed ก่อนหน้า >0.02×ATR แล้วปิดกลับ พร้อม body ≥0.5×ATR (sweep-and-reclaim) — **ไม่ใช่ QM 3 swing เต็มรูปแบบ**

### 3.2 ผล

| TF | Sample | n QM | QM ≥2×ATR | n non-QM | non-QM ≥2×ATR | Δ pp |
|---|---|---|---|---|---|---|
| M5 | full | 819 | 38.2% (35.0–41.6) | 7,569 | 39.1% (38.0–40.2) | **-0.8 pp** (-4.3…+2.7), p=0.6398 |
| M5 | oos | 331 | 34.1% (29.2–39.4) | 3,025 | 38.8% (37.1–40.5) | **-4.6 pp** (-10.0…+0.8), p=0.0920 |
| M15 | full | 214 | 37.4% (31.2–44.0) | 2,056 | 40.1% (38.0–42.2) | **-2.7 pp** (-9.5…+4.1), p=0.4387 |
| M15 | oos | 76 | 40.8% (30.4–52.0) | 832 | 38.7% (35.5–42.1) | **+2.1 pp** (-9.4…+13.6), p=0.7228 |

- M5 WF (QM): lift เฉลี่ย **-1.1 pp**, เป็นบวก 2/5 folds; M15: lift เฉลี่ย **-3.2 pp**, เป็นบวก 2/5 folds
- share QM: M5 9.8% · M15 9.4%

### 3.3 อ่านผล (ข้อ 24)

- QM proxy ไม่ได้ให้ win rate สูงกว่าโซนทั่วไป: M5 -0.8 pp, OOS -4.6 pp (p=0.0920); M15 +2.1 pp — ทิศไม่ตรงกัน
- เป็นไปได้ว่า proxy ที่ง่ายเกินไป (sweep+reclaim) ไม่ได้จับโครงสร้าง QM จริง; การทดสอบ QM เต็มรูปแบบ (3 swing + BOS + retest) ยังต้องทำแยก
- **สถานะ: `NOT SUPPORTED`**

## 4. ข้อ 25 — Fakey / 3-Bar Reversal Confirmation

### 4.1 นิยาม

- **FAKEY:** แท่งก่อนเป็น inside bar และแท่งสัมผัสหลอกเบรกแล้วปิดกลับในกรอบ
- **3BAR:** แท่งสัมผัสทำ lower low (DEMAND) แล้วปิดเหนือ high ของแท่งก่อน ด้วย body ≥0.5×ATR (SUPPLY กลับด้าน)
- **CONFIRM_TOUCH** = เกิดที่แท่งสัมผัส · **CONFIRM_1_2** = เกิดที่แท่ง +1/+2 ขณะโซนยังไม่พัง · **NONE** = ไม่เกิด
- วัดทั้ง `bounce_2_atr` (จาก ref ของโซน) และ **remaining 2×ATR จากราคาปิดแท่งสัมผัส** เพื่อตัดอคติที่แท่งยืนยันวิ่งไปแล้ว

### 4.2 ผล

| TF | Sample | กลุ่ม | n | ≥2×ATR (95% CI) | remaining 2×ATR (95% CI) | หลุดโซน |
|---|---|---|---|---|---|---|
| M5 | full | CONFIRM_TOUCH | 403 | 62.3% (57.5–66.9) | 47.9% (43.1–52.8) | 38.7% |
| M5 | full | CONFIRM_1_2 | 669 | 52.0% (48.2–55.8) | 49.0% (45.3–52.8) | 48.7% |
| M5 | full | NONE | 7,316 | 36.5% (35.4–37.6) | 33.4% (32.3–34.5) | 63.8% |
| M5 | oos | CONFIRM_TOUCH | 155 | 65.8% (58.0–72.8) | 49.7% (41.9–57.5) | 36.1% |
| M5 | oos | CONFIRM_1_2 | 270 | 50.0% (44.1–55.9) | 47.0% (41.2–53.0) | 50.4% |
| M5 | oos | NONE | 2,931 | 35.8% (34.1–37.5) | 32.8% (31.1–34.5) | 64.3% |
| M15 | full | CONFIRM_TOUCH | 132 | 65.2% (56.7–72.7) | 51.5% (43.1–59.9) | 33.3% |
| M15 | full | CONFIRM_1_2 | 192 | 55.7% (48.7–62.6) | 52.1% (45.0–59.0) | 42.7% |
| M15 | full | NONE | 1,946 | 36.5% (34.4–38.7) | 32.9% (30.9–35.1) | 62.6% |
| M15 | oos | CONFIRM_TOUCH | 49 | 59.2% (45.2–71.8) | 51.0% (37.5–64.4) | 38.8% |
| M15 | oos | CONFIRM_1_2 | 84 | 54.8% (44.1–65.0) | 52.4% (41.8–62.7) | 44.0% |
| M15 | oos | NONE | 775 | 35.9% (32.6–39.3) | 33.0% (29.8–36.4) | 63.6% |

### 4.3 Contrasts

| TF | Sample | TOUCH vs NONE (bounce) | TOUCH vs NONE (remaining) | 1–2 bars vs NONE (remaining) |
|---|---|---|---|---|
| M5 | full | **+25.8 pp** (+20.9…+30.6), p<0.001 | **+14.5 pp** (+9.5…+19.5), p<0.001 | **+15.6 pp** (+11.7…+19.6), p<0.001 |
| M5 | oos | **+30.0 pp** (+22.3…+37.7), p<0.001 | **+16.9 pp** (+8.9…+25.0), p<0.001 | **+14.3 pp** (+8.1…+20.5), p<0.001 |
| M15 | full | **+28.6 pp** (+20.2…+37.0), p<0.001 | **+18.6 pp** (+9.8…+27.4), p<0.001 | **+19.1 pp** (+11.8…+26.5), p<0.001 |
| M15 | oos | **+23.3 pp** (+9.1…+37.5), p=0.0013 | **+18.0 pp** (+3.6…+32.4), p=0.0142 | **+19.3 pp** (+8.2…+30.5), p<0.001 |

- เพิ่ม control: TOUCH vs DELAYED (remaining) M5 **-1.1 pp** (-7.3…+5.0), p=0.7181; M15 **-0.6 pp** (-11.6…+10.5), p=0.9199
- M5 WF (confirmed): lift เฉลี่ย **+20.0 pp**, เป็นบวก 5/5 folds; M15: lift เฉลี่ย **+22.6 pp**, เป็นบวก 5/5 folds
- จำนวนตามชนิด: M5 {'FAKEY': 618, 'FAKEY+3BAR': 72, '3BAR': 382} · M15 {'3BAR': 102, 'FAKEY': 198, 'FAKEY+3BAR': 24}

### 4.4 อ่านผล (ข้อ 25)

- Confirmation ที่แท่งสัมผัสให้ lift แรงมาก: bounce 62.3% vs 36.5% (+25.8 pp) และยังอยู่หลังควบคุม remaining-2ATR
- OOS ยังแรง (remaining **+16.9 pp** (+8.9…+25.0), p<0.001) และ WF 5/5; M15 ยืนยันทิศเดียวกัน
- Confirmation ช้า 1–2 แท่งก็ยังดีกว่า NONE แต่ไม่ดีกว่าทันทีอย่างมีนัยสำคัญ → ใช้เงื่อนไข 'มี confirmation ภายใน 2 แท่ง' ไม่ต้องรอ
- ข้อควรระวัง: FAKEY/3BAR เป็น heuristic จาก OHLC; ต้องทดสอบกับ live log ก่อนใช้จริง
- **สถานะ: `PROPOSED`** (เพิ่ม confirmation gate ใน scoring/UI)

## 5. ข้อ 26 — Trendline Slope

### 5.1 นิยาม

- |slope| ของเส้น (ATR ต่อแท่ง) แบ่ง flat <0.02 / 0.02–0.05 / 0.05–0.10 / steep >0.10

### 5.2 ผล

| TF | Slope bucket | n | ≥2×ATR (95% CI) | หลุดโซน |
|---|---|---|---|---|
| M5 | flat (<0.02) | 304 | 41.4% (36.0–47.1) | 59.9% |
| M5 | 0.02-0.05 | 497 | 38.8% (34.6–43.2) | 61.6% |
| M5 | 0.05-0.10 | 708 | 37.0% (33.5–40.6) | 63.1% |
| M5 | steep (>0.10) | 3,202 | 39.0% (37.3–40.7) | 61.2% |
| M15 | flat (<0.02) | 93 | 53.8% (43.7–63.5) | 46.2% |
| M15 | 0.02-0.05 | 154 | 43.5% (35.9–51.4) | 55.8% |
| M15 | 0.05-0.10 | 247 | 38.9% (33.0–45.1) | 61.1% |
| M15 | steep (>0.10) | 851 | 36.5% (33.4–39.8) | 62.5% |

### 5.3 Contrasts

| TF | Sample | STEEP vs FLAT | MODERATE vs FLAT |
|---|---|---|---|
| M5 | full | **-2.4 pp** (-8.2…+3.3), p=0.4087 | **-3.7 pp** (-9.9…+2.5), p=0.2419 |
| M5 | oos | **+0.6 pp** (-8.4…+9.5), p=0.9035 | **-0.2 pp** (-9.8…+9.5), p=0.9715 |
| M15 | full | **-17.2 pp** (-27.9…-6.6), p=0.0015 | **-13.1 pp** (-24.3…-1.9), p=0.0219 |
| M15 | oos | **-8.0 pp** (-26.4…+10.4), p=0.3944 | **-2.6 pp** (-21.9…+16.8), p=0.7945 |

- Spearman(slope, ≥2×ATR): M5 +0.0032 / +0.0061; M15 -0.0678 / -0.0556

### 5.4 อ่านผล (ข้อ 26)

- M5 ไม่มีความสัมพันธ์ระหว่างความชันกับอัตราการเด้ง (Spearman ~0)
- M15 full sample เห็น steep แย่กว่า flat แต่ OOS หายไปและ Spearman อ่อนมาก → ยังไม่เสถียรพอ
- **สถานะ: `NOT SUPPORTED`**

## 6. ข้อจำกัดและข้อควรระวัง (Honest Limits)

1. **Trendline เป็น geometric construction:** swing pivots จาก fractal 2 แท่ง, เส้นจาก 2 จุดล่าสุด; การนับ 'ครั้งที่ 3' จึงเป็น proxy และไม่มีนับครั้งก่อนหน้าอย่างเข้มงวด
2. **ข้อ 23 วัดเฉพาะโซนที่ถูกสัมผัส:** ไม่ได้ติดตาม 'โซนด้านหลังเส้น' แยก; คำถามเรื่อง bounce ที่โซนหลัง sweep จึงตอบได้เพียงบางส่วน
3. **QM เป็น proxy อย่างง่าย:** sweep-and-reclaim ไม่ใช่ QM 3 swing เต็มรูปแบบ — ผลลบไม่ได้พิสูจน์ว่า QM จริงใช้ไม่ได้
4. **ข้อ 25 มี mechanical bias ที่ควบคุมแล้วบางส่วน:** remaining-2ATR จาก close ตัดผลของแท่งที่วิ่งไปแล้ว แต่ยังไม่ใช่ entry จริง (ไม่มี spread/slippage) และ CONFIRM_1_2 ใช้ข้อมูลหลังแท่งสัมผัส
5. **Slope bucket ใช้ |slope|/ATR:** line ที่ชันมากอาจเกิดจาก pivot ห่างกันน้อยและ ATR ต่ำ; ไม่ได้ normalize ระยะเวลาเชิงเศรษฐกิจ
6. **ทุกข้อเป็น zone-quality proxy:** ไม่มี Entry/SL/TP/RR จริง และไม่หักต้นทุน
7. **Multiple comparisons:** หลาย contrast ต่อข้อ; p ใกล้ 0.05 ควรอ่านคู่กับ CI/OOS/TF ที่สอง

## 7. ไฟล์ที่ส่งมอบ

| ไฟล์ | เนื้อหา |
|---|---|
| `phase2/results/PHASE2_BATCH_6_SUMMARY.md` | รายงานนี้ (ภาษาไทย) |
| `phase2/results/phase2_batch_6.json` | ตัวเลขดิบทั้งหมด (item23–26) |
| `phase2/results/csv/batch6_item23_trendline_groups.csv` | อัตราเด้งตามสถานะ trendline |
| `phase2/results/csv/batch6_item24_qm_groups.csv` | QM vs non-QM |
| `phase2/results/csv/batch6_item25_confirm_groups.csv` | confirmation vs none |
| `phase2/results/csv/batch6_item26_slope_groups.csv` | อัตราเด้งตาม slope bucket |
| `phase2/run_phase2_batch6.py` | สคริปต์คำนวณ trendline/QM/confirmation |
| `phase2/write_phase2_batch6_report.py` | ตัวสร้างรายงานนี้จาก JSON |

> **ไม่มีการแก้ไข `app/` หรือไฟล์ production ใด ๆ** — ข้อ 25 เป็นข้อเสนอระดับ confirmation gate; ข้อ 23 (swept filter) ใช้เป็น negative filter ได้; ข้อ 24/26 ยังไม่ควรใช้
