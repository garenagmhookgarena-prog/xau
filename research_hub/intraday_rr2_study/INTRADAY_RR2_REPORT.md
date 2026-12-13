# Quantitative Intraday Trading Research (RR 1:2.0 | 0% Overnight Swap)
**Project:** `F:\XAUUSD_AI_Suite\research_hub\intraday_rr2_study` | **Broker Data:** Exness-MT5Trial7 (Real Historical Spreads)

---

## 1. Executive Summary & Strict OOS Verdict

การทดสอบเชิงปริมาณแบบ **Strictly Causal 100%** บนข้อมูลจริง 10 สินทรัพย์ × 3 แนวทาง (A/B/C) × 2 Timeframe (`M5` ~7 สัปดาห์ และ `M15` ~5 เดือน) รวม **4,688 เทรด** ที่ **RR 1:2.0** โดยบังคับกฎ **Intraday Only (ห้ามเข้าหลัง `19:30 UTC` / `02:30 น. ไทย` และบังคับ Force Close ทุกออเดอร์ที่ค้างอยู่ก่อน `20:30–21:00 UTC` / `03:30–04:00 น. ไทย` เพื่อไม่เสียค่า Swap ข้ามคืน 0%)**

> [!IMPORTANT]
> **ข้อสรุปตามกฎ Strict OOS (ห้ามสรุปว่ามี Edge ถ้า OOS ไม่บวก และต้องบวกสอดคล้องทั้ง IS & OOS):**
> 1. **ไม่มีแนวทางใดที่มี Edge แบบครอบจักรวาล (Pooled All-10-Assets = NO EDGE)** — เมื่อรันเหมาทั้ง 10 สินทรัพย์พร้อมกัน ค่า IS ติดลบทุกแนวทาง (`-0.031R` ถึง `-0.153R`)
> 2. **4 คู่ "สินทรัพย์ + เทคนิค" ที่โดดเด่นที่สุด (ต้นทุนต่ำ + บวกทั้ง IS และ OOS + ถือจบในวันจริง):**
>    - 🥇 **`USTECm` + แนวทาง B (`Liquidity Sweep + Reclaim + MSS`) บน M5:** Spread/ATR ต่ำที่สุดอันดับ 1 (**2.90%**) | IS `+0.122R` (PF `1.21`, N=37) → OOS **`+0.262R` (PF `1.46`, WR `43.5%`, DD `5.03R`, N=23)** | โดน Force Close สิ้นวันเพียง `6.7%`
>    - 🥈 **`USTECm` + แนวทาง C (`Session Open Breakout`) บน M15:** Sample ใหญ่ที่สุด (150 เทรดใน 5 เดือน) | IS `+0.020R` (PF `1.04`, N=92) → OOS **`+0.117R` (PF `1.23`, WR `41.4%`, DD `4.34R`, N=58)**
>    - 🥉 **`XAUUSDm` + แนวทาง A (`H4/H1 PAT2-PAT3 + Retest + MSS`) บน M15:** Spread/ATR ต่ำ (**2.97%**) | IS `+0.097R` (PF `1.20`, N=54) → OOS **`+0.112R` (PF `1.23`, WR `37.5%`, DD `3.39R`, N=24)**
>    - 🏅 **`US500m` + แนวทาง B (`Liquidity Sweep + Reclaim + MSS`) บน M5:** Spread/ATR ต่ำ (**6.64%**) | IS `+0.015R` (PF `1.03`, N=35) → OOS **`+0.129R` (PF `1.23`, WR `40.9%`, DD `3.02R`, N=22)**
> 3. **คู่ที่บวกทั้ง IS+OOS แต่ต้องระวังต้นทุน Spread บัญชี Standard (`m`):**
>    - `GBPJPYm` + แนวทาง B (M5): IS `+0.083R` / OOS `+0.350R` (PF `1.76`, N=18) *(แต่ Spread/ATR สูงถึง **30.0%** — ควรใช้บัญชี Raw Spread)*
>    - `EURUSDm` + แนวทาง B (M15): IS `+0.205R` (PF `1.49`, N=64) / OOS `+0.065R` (PF `1.13`, N=34) *(Spread/ATR 17.0%)*
> 4. **สินทรัพย์ที่ยัง "ไม่มี Edge" ในทั้ง 3 แนวทาง (IS & OOS ไม่บวกพร้อมกันเลย):** `USOILm`, `US30m`, `BTCUSDm`, `GBPUSDm`, `USDJPYm`

---

## 2. Causality & Intraday Rollover Compliance Audit

ก่อนสรุปผล ระบบผ่านการตรวจสอบอัตโนมัติ 2 ชั้น:
1. **Truncated-Prefix Causality Audit (70% vs 100% Data):**
   - `A_HTF_RETEST_MSS`: **PASSED** (58/58 เทรดก่อนจุดตัด ตรงกันทุกทศนิยม `< 1e-9`)
   - `B_LIQ_SWEEP_MSS`: **PASSED** (72/72 เทรดตรงกัน `< 1e-9`)
   - `C_SESSION_OPEN_BO`: **PASSED** (84/84 เทรดตรงกัน `< 1e-9`)
2. **Global Intraday-Only Compliance Audit (4,688 เทรด):**
   - **Overnight Holds (ถือข้ามวัน UTC):** `0 / 4,688` (0.00%)
   - **Exits Past 21:00 UTC (04:00 น. ไทย):** `0 / 4,688` (0.00%)

---

## 3. อันดับความคุ้มค่าต้นทุน Spread vs ATR (10 สินทรัพย์ Exness)

![10 Exness Assets: Spread vs ATR Cost Efficiency](C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f\intraday_chart1_spread_10assets.png)

| Rank | Symbol | Point | Median Spread (pts) | P90 Spread (pts) | Spread / M5 ATR | Active (07–20 UTC) M5 | Spread / M15 ATR | ระดับความคุ้มค่า (บัญชี `m`) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | **USTECm** | 0.01 | 112 | 112 | **2.90%** | 2.85% | **2.19%** | 🟢 Tier 1 (คุ้มค่าที่สุด) |
| **2** | **US30m** | 0.1 | 13 | 13 | **3.70%** | 3.18% | **2.51%** | 🟢 Tier 1 |
| **3** | **BTCUSDm** | 0.01 | 640 | 640 | **4.33%** | 4.10% | **2.96%** | 🟢 Tier 1 |
| **4** | **XAUUSDm** | 0.001 | 240 | 240 | **4.87%** | 4.94% | **2.97%** | 🟢 Tier 1 |
| **5** | **US500m** | 0.01 | 40 | 40 | **6.64%** | 6.20% | **5.27%** | 🟡 Tier 2 (พอใช้ได้) |
| **6** | **USOILm** | 0.001 | 14 | 14 | **7.57%** | 6.48% | **4.23%** | 🟡 Tier 2 (พอใช้ได้) |
| **7** | **USDJPYm** | 0.001 | 10 | 10 | **21.99%** | 20.71% | **11.93%** | 🔴 แพงเกินไปสำหรับ M5 |
| **8** | **EURUSDm** | 0.00001 | 8 | 8 | **26.77%** | 21.31% | **16.98%** | 🔴 แพงเกินไปสำหรับ M5 |
| **9** | **GBPUSDm** | 0.00001 | 10 | 10 | **26.99%** | 21.96% | **16.69%** | 🔴 แพงเกินไปสำหรับ M5 |
| **10** | **GBPJPYm** | 0.001 | 20 | 60 | **30.04%** | 26.01% | **18.07%** | 🔴 แพงมาก (P90 ถ่าง 3 เท่า) |

---

## 4. ผลเปรียบเทียบ 3 แนวทาง (A / B / C) ที่ RR 1:2.0 — IS vs OOS

### 4.1 ภาพรวมพอร์ตรวม 10 สินทรัพย์ (Pooled)

| LTF | Strategy | IS N | IS WR | IS Avg R | IS PF | IS MaxDD | OOS N | OOS WR | OOS Avg R | OOS PF | OOS MaxDD | EOD Force Close % |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M5** | A: HTF Retest + MSS | 237 | 30.0% | -0.153R | 0.77 | 39.6R | 151 | 35.8% | -0.072R | 0.89 | 15.3R | 13.2% |
| **M5** | B: Liq Sweep + MSS | 344 | 36.1% | -0.065R | 0.90 | 31.6R | 190 | 36.3% | +0.029R | 1.05 | 14.7R | 14.7% |
| **M5** | C: Session Open BO | 385 | 35.6% | -0.031R | 0.95 | 36.7R | 210 | 36.7% | -0.003R | 1.00 | 18.0R | 11.9% |
| **M15** | A: HTF Retest + MSS | 502 | 34.3% | -0.104R | 0.82 | 65.0R | 230 | 38.7% | +0.017R | 1.03 | 19.9R | 28.7% |
| **M15** | B: Liq Sweep + MSS | 652 | 36.0% | -0.115R | 0.79 | 85.6R | 343 | 38.5% | -0.017R | 0.97 | 26.7R | 34.4% |
| **M15** | C: Session Open BO | 899 | 38.0% | -0.051R | 0.91 | 62.0R | 545 | 38.0% | -0.044R | 0.92 | 42.5R | 25.0% |

### 4.2 OOS Expectancy Heatmap (60 Combinations: 10 Assets × 3 Strategies × M15/M5)

![OOS Performance Matrix at RR 1:2.0](C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f\intraday_chart2_oos_heatmap.png)

### 4.3 รายชื่อคู่ "สินทรัพย์ + เทคนิค" ทั้งหมดที่ผ่านเกณฑ์ IS > 0 และ OOS > 0 (`CANDIDATE_EDGE`)

| LTF | Symbol | Strategy | IS N | IS WR | IS Avg R | IS PF | OOS N | OOS WR | OOS Avg R | OOS PF | OOS MaxDD | EOD Close % | หมายเหตุด้านต้นทุน |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **M5** | **GBPJPYm** | B: Liq Sweep + MSS | 33 | 42.4% | +0.083R | 1.14 | 18 | 50.0% | **+0.350R** | **1.76** | 4.07R | 17.6% | ⚠️ Spread/ATR 30% (ควรใช้ Raw) |
| **M5** | **USTECm** | **B: Liq Sweep + MSS** | 37 | 40.5% | **+0.122R** | **1.21** | 23 | 43.5% | **+0.262R** | **1.46** | 5.03R | **6.7%** | 🟢 **Top Pick (Spread 2.9%)** |
| **M5** | **EURUSDm** | C: Session Open BO | 38 | 44.7% | +0.105R | 1.19 | 19 | 42.1% | **+0.206R** | **1.35** | 6.13R | 14.0% | ⚠️ Spread/ATR 26.8% (ควรใช้ Raw) |
| **M5** | **US500m** | **B: Liq Sweep + MSS** | 35 | 31.4% | +0.015R | 1.03 | 22 | 40.9% | **+0.129R** | **1.23** | **3.02R** | 12.3% | 🟢 ต้นทุนต่ำ (Spread 6.6%) |
| **M15** | **USTECm** | **C: Session Open BO** | 92 | 41.3% | +0.020R | 1.04 | 58 | 41.4% | **+0.117R** | **1.23** | 4.34R | 24.7% | 🟢 **Top Pick M15 (N=150, Spread 2.2%)** |
| **M15** | **XAUUSDm** | **A: HTF Retest + MSS** | 54 | 38.9% | **+0.097R** | **1.20** | 24 | 37.5% | **+0.112R** | **1.23** | **3.39R** | 35.9% | 🟢 **Top Pick Gold (Spread 3.0%)** |
| **M15** | **EURUSDm** | B: Liq Sweep + MSS | 64 | 50.0% | +0.205R | 1.49 | 34 | 44.1% | +0.065R | 1.13 | 4.72R | 41.8% | 🟡 Spread 17.0% (ดีมากหากใช้ Raw) |
| **M5** | **US500m** | C: Session Open BO | 41 | 39.0% | +0.073R | 1.12 | 25 | 36.0% | +0.016R | 1.02 | 5.06R | 7.6% | 🟡 OOS ปริ่มน้ำ (Marginal) |

![Top Candidate Intraday Equity Curves (M15)](C:\Users\ahhaz\.gemini\antigravity\brain\acb9323f-1db5-48dc-964f-ce177bf7900f\intraday_chart3_top_equity.png)

> [!WARNING]
> **ข้อควรระวังเรื่อง Force Close สิ้นวันบน M15 vs M5:**
> การบังคับปิดก่อน `04:00 น. ไทย` ทำให้ **M15 โดน Force Close 25%–42% ของเทรด** (ตัดโอกาสวิ่งถึง RR 1:2.0 โดยเฉพาะเทรดที่เข้าช่วงบ่าย/ค่ำ) ขณะที่ **M5 โดน Force Close เพียง 6.7%–17.6%** เพราะระยะ SL/TP แคบกว่าและจบเกมได้เร็วภายใน Session เดียวกัน! นี่คือเหตุผลสำคัญที่ `USTECm + Strategy B (M5)` จบได้ในวันถึง **93.3%** ของเทรดทั้งหมด

---

## 5. ช่วงเวลา (Session) ที่ดีที่สุดและควรเลี่ยงของแต่ละสินทรัพย์ (Intraday M15, RR 1:2.0)

| Symbol | Best Session (เวลา UTC / เวลาไทย) | Performance (Best) | Avoid Session (เวลา UTC / เวลาไทย) | Performance (Avoid) |
| :--- | :--- | :--- | :--- | :--- |
| **XAUUSDm** | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `+0.152R` (WR 40.9%, N=66) | **LDN-NY Overlap** (`12–16 UTC` / `19:00–23:00 น.`) | `-0.085R` (N=104) |
| **USOILm** | **LDN-NY Overlap** (`12–16 UTC` / `19:00–23:00 น.`) | `+0.038R` (WR 49.5%, N=111) | **New York** (`16–21 UTC` / `23:00–04:00 น.`) | `-0.186R` (N=36) |
| **USTECm** | **London** (`07–12 UTC` / `14:00–19:00 น.`) | `+0.036R` (WR 36.0%, N=125) | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `-0.082R` (N=51) |
| **US30m** | **LDN-NY Overlap** (`12–16 UTC` / `19:00–23:00 น.`) | `-0.015R` (WR 43.6%, N=140) | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `-0.272R` (N=34) |
| **US500m** | **London** (`07–12 UTC` / `14:00–19:00 น.`) | `+0.001R` (WR 35.2%, N=122) | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `-0.359R` (N=33) |
| **BTCUSDm** | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `+0.079R` (WR 36.6%, N=41) | **New York** (`16–21 UTC` / `23:00–04:00 น.`) | `-0.252R` (N=43) |
| **EURUSDm** | **London** (`07–12 UTC` / `14:00–19:00 น.`) | `+0.173R` (WR 42.9%, N=147) | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `-0.145R` (N=52) |
| **GBPUSDm** | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `-0.070R` (WR 30.8%, N=39) | **New York** (`16–21 UTC` / `23:00–04:00 น.`) | `-0.274R` (N=21) |
| **USDJPYm** | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `+0.174R` (WR 39.2%, N=51) | **New York** (`16–21 UTC` / `23:00–04:00 น.`) | `-0.334R` (N=18) |
| **GBPJPYm** | **Asia** (`00–07 UTC` / `07:00–14:00 น.`) | `+0.233R` (WR 44.7%, N=47) | **New York** (`16–21 UTC` / `23:00–04:00 น.`) | `-0.409R` (N=21) |

*(หมายเหตุ: สำหรับ Intraday-Only สินทรัพย์อย่าง `XAUUSDm`, `USDJPYm`, `GBPJPYm`, `BTCUSDm` ทำกำไรได้ดีขึ้นเมื่อเข้าตั้งแต่ช่วง Asia/London เพราะมีระยะเวลาวิ่งถึง `2.0R` เหลือเฟือก่อนเวลา Force Close `03:30 น. ไทย` ต่างจากการเข้าช้าช่วง New York ดึกซึ่งมักโดนตัดจบก่อนถึงเป้า)*

---

## 6. แผนการต่อยอดสู่ระบบจริงใน `F:\XAUUSD_AI_Suite`

1. **เลือกพัฒนาต่อเฉพาะ Top 3 Candidate Edges (ต้นทุนต่ำ + OOS บวกจริง):**
   - `USTECm` → **Strategy B (Liquidity Sweep + Reclaim + MSS, M5)** และ **Strategy C (Session Open Breakout, M15)**
   - `XAUUSDm` → **Strategy A (H4/H1 PAT2-PAT3 + First Retest + MSS, M15)**
   - `US500m` → **Strategy B (Liquidity Sweep + Reclaim + MSS, M5)**
2. **ขยายความยาวข้อมูล M5 ก่อนตัดสินใจใช้เงินจริง:** ปรับ MT5 `Tools → Options → Charts → Max bars in chart = Unlimited` เพื่อดึง M5 ย้อนหลัง 1–2 ปี แล้วรัน `download_intraday_data.py` และ `run_intraday_study.py` ซ้ำ เพื่อทำ **Walk-Forward Validation** ยืนยันว่า `USTECm (B-M5)` และ `XAUUSDm (A-M15)` ยังคง OOS บวกบน sample size `> 200` เทรด
3. **หากต้องการเทรด `EURUSDm` หรือ `GBPJPYm`:** แนะนำเปลี่ยนจากบัญชี Standard (`m`) เป็น **Exness Raw Spread / Zero** จะลดต้นทุน Spread/ATR ลงจาก `26%–30%` เหลือ `< 8%` ทันที
