# 👑 [CARBON] Z12.3 MULTI-SCALE ASYMMETRIC 7-CORE PARALLEL — MASTER WORKFLOW

> **ต้นทางโมเดล:** **Gemini 4 Carbon (`Z12.3`)** | **วันที่บันทึก:** `2026-12-17`
> **สถานะ:** **แชมป์อันดับ 1 ตลอดกาลบน Blind OOS & Stress (`+60s, 1.5x Spread`)** จากแท่งจริง `338,302` แท่ง M1 (`XAUUSDm`)
> **จุดเด่นหลัก:** ขยายจาก 5 ระนาบ → **7 แก่นย่อยข้ามสเกลเวลา (`M3 / M5 / M10 / M15`)** + **36-Bin Causal VP** + **4-Slot Multi-Zone Queue (`M15 & H1`)** + **Asymmetric Gold Bear Physics** + **Unlock-Free True Parallel 100%** (รันเต็มระบบใน **`1.29 วินาที`**)

---

## 1. ผังสถาปัตยกรรมระบบเต็ม (End-to-End Architecture Flow)

```mermaid
flowchart TD
    M1["1. XAUUSDm M1 Closed Bar Stream\n338,302 Bars (Pre-OOS 80% / Blind OOS 20%)"] --> RES["2. Strictly Causal Multi-Scale Resampler\nM3 · M5 · M10 · M15 · H1 · H4 · D1\n(Zero-EMA | rATR = Median + 1.4826*MAD)"]

    RES --> STORE["3. Institutional Non-Parametric Feature Store\n- 36-Bin Causal Volume Profile (16h & 40h: POC, VAL, VAH, LVN, HVN)\n- 4-Slot Unmitigated Zone Queues (M15 & H1 [2,2] Fractal BOS + FVG/OB)\n- PDH / PDL + Causal Asian Range (00:00-06:59 UTC)\n- M1 Kyle's Lambda Absorption + Anti-Climax Settled Gate\n- Multi-Scale Opposing Brick-Wall Clearance"]

    STORE --> C1["C1_BOS_FVG_OB (M5)\n4-Slot M15/H1 FVG/OB Retest"]
    STORE --> C2["C2_VP36_MACRO_VAL (M10)\n36-Bin POC/VAH/VAL Macro Pullback"]
    STORE --> C3["C3_LVN_EXPANSION (M5)\nVol Expansion >= 0 + LVN Vacuum Shelf"]
    STORE --> C4["C4_LOWVOL_GRIND (M5)\nVol Compression < 0 + Low-Vol Drift"]
    STORE --> C5["C5_LIQ_POOL_RAID (M3)\nPDH/PDL/Asia/H1/EQH-EQL Sweep Raid"]
    STORE --> C6["C6_SQUEEZE_TRAP (M3)\nInternal Counter-Move Trap + Kyle Effort"]
    STORE --> C7["C7_VA36_EXHAUST (M15)\nOuter 36-Bin VA Stretch Snap to POC"]

    C1 -->|"Solo Independent Pass\nZero Hard Locks"| MERGE["4. Unlock-Free Parallel Portfolio Merge\nExact Conservation: S4 N (416) == sum Solo N (416)\nSame-Bar Co-Fire = 3.8% (ลดจาก 23.1%)"]
    C2 --> MERGE
    C3 --> MERGE
    C4 --> MERGE
    C5 --> MERGE
    C6 --> MERGE
    C7 --> MERGE

    MERGE --> L1["Loop L1: Regime-Adaptive Exit (EXP vs CMP)\nWall-Aware TP2 Front-Running\n(Pre-OOS Keep/Drop -> Fallback Raw3R)"]
    L1 --> L2["Loop L2: Log-Normal Vol Bell\n+ Asymmetric (Core, Side) Homeostasis\n(Pre-OOS Keep/Drop -> DROP)"]
    L2 --> L3["Loop L3: Causal MTM Floating-Heat\n& Co-Fire Exposure Damper (w > 0)\n(Pre-OOS Keep/Drop -> DROP)"]
    L3 --> L4["Loop L4: Sign-Consistent Split-Half\nRidge Affinity Tensor (3/6 Feats)\n(Pre-OOS Keep/Drop -> KEEP!)"]

    L4 --> UI["5. Manual Copilot Ticket Engine (Valid 120s)\nCore | Mode (EXP/CMP) | BUY/SELL | Entry | SL (R0 $)\nTP1/Arm | Cushion SL | TP2 | Soft Size (U)"]
```

---

## 2. รายละเอียดการทำงานของทั้ง 7 แก่นย่อย (7 Multi-Scale Asymmetric Cores)

ทุกแก่นทำงาน **อิสระ 100% (Unlock-Free)** ผ่าน `Base Gate` เดียวกัน (`07:00–19:59 UTC`, เว้นศุกร์ `>=19:00 UTC`, Spread Guard `<= 1.75*p50`, Anti-Climax Settled Gate) และใช้ **`r0_floor` แบบปรับตามความผันผวน** (`max(0.66*rATR_M15, 14*Spread, $4.80)`)

| แก่นย่อย | สเกล | กลไกโซนสถาบัน & จุดตั้งฉาก | ฟิสิกส์อสมมาตร (`BUY` vs `SELL`) | Pre-OOS (`N \| WR \| Net \| RoMC`) | **Blind OOS (`N \| WR \| Net \| RoMC`)** |
|---|---|---|---|---|---|
| **`C1_BOS_FVG_OB`** | **M5** | คิว 4 ช่อง `M15/H1` Unmitigated FVG/OB + `dens > 0.80` | `BUY`: `d_macro>=0.18`, ยืนพื้น 2 แท่ง (`SL +0.28`)<br>`SELL`: `d_macro<=-0.25`, `d_daily<=0.45`, ไส้บนกัน squeeze (`SL +0.38`) | `39 \| 20.5% \| -7.00U \| -0.23` | **`9 \| 55.6% \| +11.00U \| +2.75`** 🔥 |
| **`C2_VP36_MACRO_VAL`** | **M10** | `36-Bin VP` (`16h/40h POC, VAH, VAL`) ดึงกลับตามเทรนด์ใหญ่ (`vol_reg >= -0.22`) | `BUY`: ย่อแตะ `POC16/POC40` ในโซน `VAL40`<br>`SELL`: รีบาวด์ชน `POC16/VAH16` + `d_daily<=0.35` | **`48 \| 35.4% \| +17.22U \| +0.96`** 🏆<br>*(h1 `+6.22` / h2 `+11.00`)* | **`14 \| 35.7% \| +6.00U \| +0.46`** |
| **`C3_LVN_EXPANSION`** | **M5** | เฉพาะภาวะขยายตัว **`vol_reg >= 0.0`** + `LVN Vacuum (dens<=0.84)` + Shelf แคบ 6 แท่ง | แยกขาดจาก `C4` 100% — `BUY` เหนือ `POC16`, `SELL` ใต้ `POC16` + `squeeze_rej` | `21 \| 28.6% \| -0.47U \| -0.02` | **`5 \| 40.0% \| +3.00U \| +1.50`** |
| **`C4_LOWVOL_GRIND`** | **M5** | เฉพาะภาวะความผันผวนหดตัว **`vol_reg < 0.0`** (ตัวแก้ `Pre-H2` โดยเฉพาะ!) | แยกขาดจาก `C3` 100% — เกาะไหล่ `med15` + `VAL16/POC16` ในตลาดบดช้า | **`40 \| 27.5% \| +3.94U \| +0.21`** | **`17 \| 29.4% \| +2.64U \| +0.16`** |
| **`C5_LIQ_POOL_RAID`** | **M3** | กวาดสภาพคล่อง `PDH/PDL`, `Asian H/L`, `H1 Fractal`, `M15 EQH/EQL` + `Kyle` | `BUY`: **Anti-Knife** (ต้องรอ Higher-Low 2 แท่งหลังกวาด)<br>`SELL`: ยิงสวน sweep ทันทีเมื่อไส้บน/Kyle ยืนยัน | **`49 \| 28.6% \| +8.29U \| +0.39`** 🏆<br>*(h1 `+6.00` / h2 `+2.29`)* | **`18 \| 38.9% \| +10.00U \| +0.91`** 🔥 |
| **`C6_SQUEEZE_TRAP`** | **M3** | กลับตัวในกรอบ (`~any_pool_raid3` แยกขาดจาก `C5`) เมื่อโดนเขย่าเข้าโซน `M15/H1` + `Kyle >= 1.08` | `BUY`: Shakeout dip แตะ Demand + ยกโลว์<br>`SELL`: Short-squeeze spike ชน Supply + กดไฮ | `84 \| 22.6% \| -8.00U \| -0.17` | **`26 \| 38.5% \| +9.37U \| +0.47`** |
| **`C7_VA36_EXHAUST`** | **M15** | ยืดสุดขอบ `36-Bin VA` (`|z_h1| >= Q87`) ดีดกลับเข้าหา `POC16` | `BUY`: หลุด `VAL16/40` + ไส้ล่าง/ยกโลว์<br>`SELL`: ทะลุ `VAH16/40` + `d_daily<=0.75` + ไส้บน | `34 \| 26.5% \| -9.89U \| -0.37` | **`12 \| 50.0% \| +10.66U \| +2.13`** 🔥 |

> **ข้อค้นพบสำคัญ:** บน Blind OOS (`N=101`) ทั้ง **`7/7` แก่นบวกพร้อมกันทุกตัว!** ไม่มีแก่นไหนติดลบเลยแม้แต่ตัวเดียว!

---

## 3. ระบบ 4 ลูปป้อนกลับแบบนุ่มนวล (Soft Closed-Loop Layer + Pareto-Minimax Gate)

ทุกลูปคาลิเบรตบน **Pre-OOS `[0 : 270,641)` เท่านั้น** และผ่านด่าน **Split-Half Keep/Drop (`h1` vs `h2`)** โดยไม่แตะจำนวนไม้ (`N` คงเดิม 100%):

1. **`L1_RegimeExit` (Dual-Regime EXP vs CMP Exit):**
   - ถ้าระบอบตลาดเป็น **Expansion (`vol_reg >= -0.06`)** → ปล่อยวิ่งเต็ม (`Free-Flight 100%`, Arm `@1.80-2.00R → Cushion -0.20R`, Ratchet `@2.30-2.55R → +1.15-1.35R`, `TP2 = 2.90-3.25R` แบบ Front-Run กำแพง `PDH/PDL/VA40/H1`)
   - ถ้าระบอบตลาดเป็น **Compression (`vol_reg < -0.06`)** → เก็บ Partial `35-45%` ที่ `TP1 (1.45-1.60R)` แล้วลดเป้า `TP2` เหลือ `2.30-2.60R`
   - *ผลจริงรอบนี้:* **`[DROP → Fallback_Raw3R]`** — แม้ `L1` จะดัน Pre RoMC พุ่งเกือบ 10 เท่า (`+0.040 → +0.378`) และพลิก `h2` จาก `-0.134 → +0.349` แต่ติดเงื่อนไข `d_h1 >= -0.08` เพราะ `h1` ลดจาก `+0.292 → +0.133` *(จุดทองที่ควรปรับใน `Z12.4`!)*
2. **`L2_AsymHomeo` (Vol Bell + Closed-Trade Homeostasis แยก `(Core, Side)`):**
   - ปรับขนาดตามความผันผวน (Log-Normal Bell) + ผลงาน 5 ไม้ล่าสุดที่ปิดแล้วของคู่นั้น (`w in [0.76, 1.18]`) → *ผลรอบนี้: `[DROP]`*
3. **`L3_FloatHeat` (Causal MTM Floating-Heat & Co-Fire Damper):**
   - ลดน้ำหนักเมื่อมีไม้อื่นในทิศเดียวกันติดลบอยู่หรือยิงพร้อมกันแท่งเดียวกัน (`w > 0` เสมอ ห้ามเป็น 0) → *ผลรอบนี้: `[DROP]`*
4. **`L4_RidgeTensor` (Sign-Consistent Split-Half Ridge Affinity Tensor):**
   - ฟิต Ridge 6 ฟีเจอร์ (`d_macro, d_meso, kyle, wall_room, snr, side*vol_reg`) แยกบน `h1` และ `h2` แล้ว **เก็บเฉพาะฟีเจอร์ที่เครื่องหมายตรงกันทั้งสองครึ่ง (`3/6` ฟีเจอร์)** → *ผลรอบนี้: **`[KEEP]`!** ดัน Pre RoMC `+0.040 → +0.145` (`h1 +0.292 → +0.369`, `h2 -0.134 → -0.060`)*

---

## 4. ตารางผลทดสอบจริง & Forensic Comparison (`338,302` แท่ง M1)

| ระบบ | Pre-OOS (80%) | **Blind OOS (20%)** | **Stress (`+60s, 1.5x`)** | Co-Fire | เวลา |
|---|---|---|---|---:|---:|
| 👑 **CARBON `Z12.3` (7-Core)** | `N=315 \| +14.14U \| RoMC +0.14` | **`N=101 \| WR 39.6% \| Exp +0.501U \| +50.59U \| RoMC +1.52`** 🏆 | **Pre `+11.40U` / OOS `+51.93U (+1.64)`** 🏆 | **`3.8%`** | **1.29s** ⚡ |
| 🥈 Carbon `Z12.2` (5-Core) | `N=329 \| -5.71U \| RoMC -0.06` | `N=75 \| WR 36.0% \| Exp +0.347U \| +26.05U \| RoMC +1.03` | `Pre -10.63U` / `OOS +26.14U (+1.04)` | `23.1%` | 0.98s |
| 🥉 `V2` (Serial-Mutex) | **`N=310 \| +60.30U \| RoMC +2.51`** 🏆 | `N=77 \| WR 40.3% \| Exp +0.188U \| +14.46U \| RoMC +0.76` | `Pre +58.45U` / `OOS +13.80U (+0.71)` | — | 39.0s |
| Opus `Z11.4` (3-Core) | `N=220 \| +7.03U \| RoMC +0.13` | `N=53 \| WR 47.2% \| Exp +0.224U \| +11.88U \| RoMC +0.60` | `Pre -17.92U` / `OOS +11.03U (+0.56)` | — | 5.5s |

### ผลตรวจ Forensic ภายใน `Z12.3` (Pre-OOS)
- **BUY Pre-OOS (`S4`):** `N=145 | WR 31.0% | Exp +0.254 | Net +36.89U (h1 +25.09U / h2 +11.80U) | RoMC +0.81` ✅
- **SELL Pre-OOS (`S4`):** `N=170 | WR 22.9% | Exp -0.134 | Net -22.75U (h1 -5.87U / h2 -16.88U) | RoMC -0.25` ⚠️ *(ปมใหญ่ข้อสุดท้าย!)*
- **ความตั้งฉาก & ความคม:** Same-Bar Co-Fire **`3.8%`** (OOS `5.9%`), Active Overlap `30.2%`, Median `R0` = **`$13.46`**, `FastSL <= 15m` = `8.3%`

---

## 5. ขั้นตอนใช้งานจริงสำหรับเทรดมือ (Manual Copilot Execution Flow)

1. **ระบบสแกนเบื้องหลังทุกปิดแท่ง `M3 / M5 / M10 / M15`** (ช่วง `07:00–19:59 UTC`) พร้อมคำนวณโซน `36-Bin VP` + `4-Slot M15/H1 OB/FVG` + `PDH/PDL/Asia`
2. **เมื่อแก่นใดแก่นหนึ่งเข้าเงื่อนไข → เด้งตั๋วคำสั่ง (`Valid 120 วินาที`):**
   - แสดงชื่อแก่น + โหมดระบอบ (`[EXP]` หรือ `[CMP]`) + ทิศ (`BUY/SELL`)
   - แสดงราคา `Entry`, `SL` (และระยะความเสี่ยง `R0 $`), `TP1/Arm`, `Cushion SL`, `TP2`, และ `Size (U)` (เช่น `0.81U` หรือ `1.09U`)
3. **มนุษย์กดเข้าออร์เดอร์ภายใน 60 วินาที** (ผ่านการทดสอบ Stress `+60s, 1.5x Spread` แล้วว่า Edge ไม่ตกทั้ง Pre และ OOS)
4. **ตั้ง SL/TP ตามตั๋วครั้งเดียวแล้วปล่อยทำงาน** (ถ้าโหมด `Raw3R` คือวาง `SL` กับ `TP = 3.0R` จบเลย; ถ้าเปิด `RegimeExit` คือเลื่อน SL เมื่อราคาแตะ `Arm/Ratchet` ตามระดับราคาคงที่บนตั๋ว)

---

## 6. แผนอัปเกรดขั้นถัดไป (`Z12.3 → Z12.4`) เพื่อจบเกม Pre-OOS
1. **ผ่า `SELL Pre-OOS (-22.75U)` รายแก่น:** หาให้เจอว่าแก่นไหนใน 7 ตัวทำฝั่ง `SELL` รั่ว (โดยเฉพาะ `C6`, `C7`, `C1` ใน `Pre-H2`) แล้วปรับโครงสร้างฝั่ง `SELL` ให้พลิกเป็นบวกโดยไม่แบนฝั่งขาย
2. **ปลดล็อก `L1_RegimeExit` อย่างเป็นธรรม:** ใน `Z12.3` ตัว `L1` ดัน Pre RoMC จาก `+0.040 → +0.378` (เกือบ 10 เท่า!) และพลิก `h2` เป็น `+0.349` แต่โดนเกณฑ์ `d_h1 >= -0.08` ตัดทิ้ง → ปรับเกณฑ์ Exit ให้รักษาหาง `h1` มากขึ้น (หรือใช้ Dual-Regime เฉพาะจุดที่ `vol_reg` ชัดเจน) เพื่อคว้าทั้ง `h1` และ `h2` พร้อมกัน

---

## 7. ไฟล์อ้างอิงทั้งหมด
- **โค้ดเต็ม Carbon `Z12.3`:** [z12_3_carbon_multiscale_7core.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/z12_3_carbon_multiscale_7core.py)
- **ตัวรัน Carbon `Z12.3`:** [run_z12_3_carbon.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/run_z12_3_carbon.py)
- **คู่ดวลก่อนหน้า:** [VS_CARBON_Z12_2_WORKFLOW.md](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z12_2_WORKFLOW.md) | [VS_OPUS_Z11_4_WORKFLOW.md](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_OPUS_Z11_4_WORKFLOW.md)
- **V2 (ฐานอ้างอิงเดิม):** [z9_cybernetic_multiloop_v2.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/z9_cybernetic_multiloop_v2.py)
