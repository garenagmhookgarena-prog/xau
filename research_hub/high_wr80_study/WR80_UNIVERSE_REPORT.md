# All-Exness Universe Quantitative Research: High Win Rate (≥ 80%) + Positive OOS Expectancy (Intraday 0% Swap)
**Project:** `F:\XAUUSD_AI_Suite\research_hub\high_wr80_study` | **Broker:** Exness-MT5Trial7 (`mt5.symbols_get()`)

---

## 1. Executive Summary & Strict OOS Verdict

สแกนสินทรัพย์ทั้งหมดใน MT5 Exness อัตโนมัติ (**358 สัญลักษณ์ทั้งหมด → 137 สินทรัพย์ที่เทรดได้จริงไม่รวมหุ้นรายตัว** ครอบคลุมโลหะมีค่า พลังงาน ดัชนีโลก US/EU/Asia คริปโตทุกเหรียญ และ Forex Majors/Crosses) คัดกรองต้นทุน `Spread/ATR ≤ 25%` เหลือ **40 สินทรัพย์หลักที่ไม่ซ้ำฟีด** แล้วทดสอบแบบ **Strictly Causal 100% + Intraday Only (0% Swap ข้ามคืน)** รวม **800 combinations** (2 รอบ: TP1 `0.45R` & Asymmetric Partial TP1 `0.25R/0.30R`) รวม **147,437 เทรด**

> [!IMPORTANT]
> **ผลลัพธ์ตามเกณฑ์บังคับสุดเข้ม (`IS Avg R > 0` และ `OOS N ≥ 30`, `OOS Win Rate ≥ 80.0%`, `OOS Avg R > 0`):**
> จากทั้งหมด 800 combinations มีเพียง **3 คู่ "สินทรัพย์ + สูตร" เท่านั้นที่ผ่านเกณฑ์ครบทุกข้อ** — และทั้ง 3 ตัวล้วนอยู่ในกลุ่ม **Tier-1 Spread/ATR ต่ำที่สุดใน Exness (`3.07%–4.33%`)**:
> 1. 🥇 **`USOILm` (M15) + `S3_BAL80_TP025R_BE`** (Balanced-Day Value-Area 80% Rule + Partial 80% @ `0.25R` + BE + Runner 20% @ `1.50R`)
>    - **IS:** N=69 | WR `79.71%` | Avg R `+0.015R` | PF `1.08`
>    - **OOS:** **N=44 | WR `84.09%` | Avg R `+0.074R` | PF `1.52` | Max DD `2.03R`**
> 2. 🥈 **`JP225m` (M5) + `S4_H1DIP_TP025R_BE`** (Causal H1 Trend + M5 RSI(7) Dip Reclaim + Partial 80% @ `0.25R` + BE + Runner 20% @ `1.50R`)
>    - **IS:** N=112 | WR `81.25%` | Avg R `+0.021R` | PF `1.11`
>    - **OOS:** **N=62 | WR `80.65%` | Avg R `+0.041R` | PF `1.24` | Max DD `3.03R`**
> 3. 🥉 **`BTCUSDm` (M5) + `S4_H1DIP_TP025R_BE`** (Causal H1 Trend + M5 RSI(7) Dip Reclaim + Partial 80% @ `0.25R` + BE + Runner 20% @ `1.50R`)
>    - **IS:** N=117 | WR `82.91%` | Avg R `+0.039R` | PF `1.23`
>    - **OOS:** **N=62 | WR `80.65%` | Avg R `+0.029R` | PF `1.15` | Max DD `4.46R`**

---

## 2. Universe Screening: Top 15 สินทรัพย์ที่คุ้มค่าที่สุดใน Exness (Lowest Spread / ATR)

จากการสแกนครบ 137 สินทรัพย์ (ไม่รวมหุ้นรายตัว) พบว่า **ดัชนีเอเชีย/ยุโรป (`JP225m`, `DE30m`)** คุ้มค่าเทียบเท่าหรือดีกว่าดัชนีสหรัฐฯ และถูกกว่า Forex Majors ถึง **8–12 เท่า** บนบัญชี Standard (`m`):

| Cost Rank | Symbol | Category | Median Spread (pts) | Spread / M5 ATR | Spread / M15 ATR | ความคุ้มค่า |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| **1** | **JP225m** | Indices (Asia) | 31 | **3.07%** | **1.93%** | 🟢 Tier 1 (คุ้มค่าที่สุดใน Exness) |
| **2** | **DE30m** | Indices (EU) | 7 | **3.47%** | **2.19%** | 🟢 Tier 1 |
| **3** | **USTECm** | Indices (US) | 112 | **2.90%** | **2.19%** | 🟢 Tier 1 |
| **4** | **US30m** | Indices (US) | 13 | **3.70%** | **2.51%** | 🟢 Tier 1 |
| **5** | **BTCUSDm** | Crypto | 640 | **4.33%** | **2.96%** | 🟢 Tier 1 |
| **6** | **XAUUSDm** | Metals | 240 | **4.87%** | **2.97%** | 🟢 Tier 1 |
| **7** | **USOILm** | Energies | 14 | **7.57%** | **4.23%** | 🟢 Tier 1 |
| **8** | **BTCJPYm** | Crypto | 1,659 | 6.96% | **4.77%** | 🟢 Tier 1 |
| **9** | **BTCXAUm** | Crypto | 269 | 6.85% | **4.89%** | 🟢 Tier 1 |
| **10** | **UKOILm** | Energies | 17 | 8.56% | **5.00%** | 🟢 Tier 1 |
| **11** | **US500m** | Indices (US) | 40 | 6.64% | **5.27%** | 🟡 Tier 2 |
| **12** | **XAUGBPm** | Metals | 389 | 11.14% | **7.01%** | 🟡 Tier 2 |
| **13** | **XAUEURm** | Metals | 469 | 11.18% | **7.17%** | 🟡 Tier 2 |
| **14** | **UK100m** | Indices (EU) | 98 | 14.68% | **8.49%** | 🟡 Tier 2 |
| **15** | **USDJPYm** | Forex Major | 10 | 21.99% | **11.93%** | 🔴 แพงสำหรับ M5 |

*(ไฟล์อันดับครบทั้ง 137 สินทรัพย์บันทึกไว้ที่ `results/universe_spread_atr.csv`)*

---

## 3. ตารางจัดอันดับผู้ชนะที่ผ่านเกณฑ์ `OOS WR ≥ 80%`, `OOS Avg R > 0`, `OOS N ≥ 30`

![OOS Win Rate vs Expectancy Scatter](C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f\wr80_chart1_scatter.png)

### 3.1 STRICT WINNERS (บวกทั้ง IS และ OOS + OOS WR ≥ 80% + OOS N ≥ 30)

| Rank | LTF | Symbol | Category | Formula (Strategy) | Spread/ATR | IS N | IS WR | IS Avg R | IS PF | OOS N | OOS WR | OOS Avg R | OOS PF | OOS MaxDD |
| :---: | :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **M15** | **USOILm** | Energies | **S3_BAL80_TP025R_BE** | 4.23% | 69 | 79.71% | +0.0150R | 1.08 | **44** | **84.09%** | **+0.0738R** | **1.52** | **2.03R** |
| **2** | **M5** | **JP225m** | Indices | **S4_H1DIP_TP025R_BE** | 3.07% | 112 | 81.25% | +0.0205R | 1.11 | **62** | **80.65%** | **+0.0411R** | **1.24** | **3.03R** |
| **3** | **M5** | **BTCUSDm** | Crypto | **S4_H1DIP_TP025R_BE** | 4.33% | 117 | 82.91% | +0.0393R | 1.23 | **62** | **80.65%** | **+0.0290R** | **1.15** | **4.46R** |

![Top Strict High-WR Equity Curves](C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f\wr80_chart2_top_equity.png)

### 3.2 เปรียบเทียบกับกลุ่ม High-WR 73%–76.5% (TP1 `0.45R` — Expectancy ต่อไม้สูงกว่า!)
ในรอบที่ 1 (ใช้ Partial TP1 ที่ `0.45R` + BE, SL `2.2 × ATR`) ไม่มีคู่ใดถึง 80% แต่ได้ **Expectancy ต่อไม้สูงกว่าและทนทานต่อ Slippage มากกว่า**:

| LTF | Symbol | Formula | Spread/ATR | IS N | IS WR | IS Avg R | OOS N | OOS WR | OOS Avg R | OOS PF | OOS MaxDD |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M15** | **XAUEURm** | S3_BALANCED_80RULE_P80 | 7.17% | 77 | 67.5% | +0.003R | 34 | **76.47%** | **+0.1026R** | **1.43** | **1.66R** |
| **M15** | **BTCXAUm** | S4_H1_TREND_DIP_P80 | 4.89% | 63 | 69.8% | +0.038R | 41 | **75.61%** | **+0.0789R** | **1.32** | **2.12R** |
| **M15** | **XAUGBPm** | S3_BALANCED_80RULE_P80 | 7.01% | 81 | 71.6% | +0.092R | 34 | **73.53%** | **+0.0746R** | **1.28** | **2.71R** |

---

## 4. รายละเอียด 2 สูตรที่ผ่านเกณฑ์จริง (Strictly Causal 100%)

1. **`S3_BAL80_TP025R_BE` (ชนะบน `USOILm` M15 — OOS WR `84.09%`, PF `1.52`)**
   - **โครงสร้างเข้า:** คำนวณ Previous Completed Day Range (`PDH`, `PDL`, `VAL = PDL + 20%`, `VAH = PDL + 80%`, `Mid = 50%`) แบบ Causal; เมื่อราคาหลุดต่ำกว่า `VAL` ใน 6 แท่งก่อนหน้า แล้วปิดกลับเข้าในกรอบ `VAL` ต่อเนื่อง **2 แท่งปิด** (Balanced-Day 80% Rule) โดยยังมีระยะถึง `Mid ≥ 0.5 × ATR` และแท่งล่าสุดปิดเขียว → เข้า **Buy ที่ Open แท่งถัดไป** (Sell ทำกลับด้านจาก `VAH`)
   - **การบริหารความเสี่ยง (ATR-Scaled):** `SL = 2.8 × ATR(14)` | **Partial TP1:** ปิด **80%** ที่ **`+0.25R`** แล้วย้าย SL ที่เหลือ 20% มาที่ **Breakeven (`entry_fill`)** ปล่อยวิ่งไป **TP2 ที่ `+1.50R`**
   - **Intraday Cutoff:** ห้ามเข้าใหม่หลัง `19:30 UTC` (`02:30 น. ไทย`) และบังคับ Force Close ทุกออเดอร์ก่อน `20:30–21:00 UTC` (`03:30–04:00 น. ไทย`)

2. **`S4_H1DIP_TP025R_BE` (ชนะบน `JP225m` M5 และ `BTCUSDm` M5 — OOS WR `80.65%`)**
   - **โครงสร้างเข้า:** ใช้เทรนด์ **H1 ที่ปิดแท่งแล้วเท่านั้น** (`H1 EMA20 > H1 EMA50` และ `H1 Close > H1 EMA20` สำหรับฝั่ง Buy; กลับด้านสำหรับ Sell) → รอ LTF ย่อตัว `RSI(7) ≤ 32` แล้วแท่งปิด LTF กลับตัวปิดเขียวสูงกว่าแท่งก่อนหน้า → เข้าที่ **Open แท่งถัดไป**
   - **การบริหารความเสี่ยง:** `SL = 2.8 × ATR(14)` | **Partial TP1:** ปิด **80%** ที่ **`+0.25R`** + ย้าย SL มา **BE** + ปล่อย 20% ไป **TP2 ที่ `+1.50R`** | Intraday Force Close ก่อน `04:00 น. ไทย`

---

## 5. คำเตือนเชิงปริมาณ (Multiple-Testing & Execution Fragility)

> [!WARNING]
> **ข้อควรระวังก่อนนำไปใช้เงินจริง (Honest Quant Warning):**
> 1. **Margin of Safety ที่ WR ≥ 80% แคบมาก:** เมื่อ TP1 อยู่ที่ `0.25R` (ปิด 80% + BE) จุดคุ้มทุน (Breakeven WR) จะอยู่ที่ประมาณ **77%–79%** แปลว่าหาก Slippage ในตลาดจริงแย่กว่าจำลองเพียงเล็กน้อย หรือ WR ตกลงแค่ 3–4% Expectancy อาจพลิกเป็นลบได้ทันที
> 2. **Multiple-Testing Risk:** การสแกน 800 combinations แล้วคัดเหลือ 3 ตัว มีโอกาสเกิด Selection Bias ได้บางส่วน ดังนั้นทั้ง 3 ตัวควรถือเป็น **Strong Candidate Edges** ที่ต้องผ่านการขยายข้อมูล M5 เป็น 1–2 ปี (ปรับ MT5 `Max bars in chart = Unlimited`) และทดสอบ **Forward Demo** อย่างน้อย 50–100 เทรดก่อนลงเงินจริง
> 3. **Trade-off เชิงกลยุทธ์:** หากไม่ยึดติดตัวเลขกลมๆ ที่ 80% พบว่าระบบ **RR 1:2.0 (`USTECm` Strat B-M5: OOS `+0.262R`, PF `1.46`)** หรือ **WR ~75% (`XAUEURm` TP1 `0.45R`: OOS `+0.103R`, PF `1.43`)** ให้ค่า Expectancy ต่อเทรดสูงกว่าและทนทานต่อต้นทุนจริงมากกว่าระบบ WR > 80% อย่างชัดเจน
