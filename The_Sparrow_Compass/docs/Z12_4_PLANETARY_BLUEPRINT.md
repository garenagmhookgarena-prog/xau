# ⚙️ Z12.4 PLANETARY HYBRID ARCHITECTURE — BLUEPRINT (แผนผังโครงสร้างก่อนส่งเขียนโค้ด)

> **แก่นความคิดหลัก:** **"สภาวะตลาดไม่เหมือนกัน → สมการต้องไม่เหมือนกัน"**
> จัดโครงสร้างเป็น **วงกลมศูนย์กลาง (Planetary Regime Hub)** + **ทดฟันเฟืองลง 3 ชั้น (`D1/H4 → H1/M15 → 8 Cores`)** + **คลัตช์นุ่มนวล (`Slip Clutch`, Unlock-Free 100%)** + **วงแหวนป้อนกลับ (`Closed-Loop Ring`)**

---

## 1. แผนผังสถาปัตยกรรมเต็ม (Planetary Hub + Step-Down Gear + Hybrid P/E Cores)

```mermaid
flowchart TD
    subgraph G1["ชั้นเฟืองนอกสุด — Gear 1: Central Planetary Regime Hub (D1 / H4)"]
        HUB["🎯 CENTRAL REGIME & EQUILIBRIUM HUB\nZero-EMA Strictly Causal\n1. Volatility State: EXPANSION vs COMPRESSION\n2. Macro Torque: D1/H4 Bias + 40h Composite POC\n3. Bear-Squeeze Detector: Failed Reclaim / Distribution"]
    end

    subgraph G2["ชั้นเฟืองกลาง — Gear 2: Step-Down Institutional Zone Engine (H1 / M15)"]
        VP["36-Bin Causal Volume Profile\n16h & 40h POC / VAH / VAL / LVN / HVN"]
        ZQ["4-Slot Unmitigated Zone Queues\nM15 & H1 [2,2] Fractal BOS + FVG/OB"]
        LP["Liquidity Pools & Micro-Absorption\nPDH/PDL + Asian Range + M1 Kyle Churn"]
    end

    HUB -->|"Step-Down Torque & Regime State\n(Slip Clutch: ปรับสมการ ไม่ล็อกตาย)"| VP
    HUB -->|"Step-Down Torque & Regime State"| ZQ
    HUB -->|"Step-Down Torque & Regime State"| LP

    subgraph PC["🔥 4 P-CORES (Performance — ล่าเทรนด์หางยาว)"]
        C1["C1_BOS_FVG_OB (M10)\nDisplacement Retest"]
        C2["C2_VP36_MACRO_VAL (M10)\n36-Bin POC/VA Pullback"]
        C3["C3_LVN_EXPANSION (M5)\nVol Expansion >= 0 + LVN"]
        C8["C8_BEAR_FLIP_DIST (M10/M15)\nแก่นขาลงเฉพาะทาง: Failed Reclaim"]
    end

    subgraph EC["⚡ 4 E-CORES (Efficiency — เก็บสั้นตัดสตรีคแพ้)"]
        C4["C4_LOWVOL_GRIND (M5)\nVol Compression < 0 Drift"]
        C5["C5_LIQ_POOL_RAID (M3/M5)\nAnti-Knife BUY / Major Pool SELL"]
        C6["C6_SQUEEZE_TRAP (M3)\nShakeout Trap + Kyle Absorption"]
        C7["C7_VA36_EXHAUST (M15)\nH1/PDL Guarded VA Snapback"]
    end

    VP --> PC
    ZQ --> PC
    LP --> PC
    VP --> EC
    ZQ --> EC
    LP --> EC

    subgraph EX["🔀 แขนงสมการ Exit แยกอิสระ (Regime-Specific Exit Equations)"]
        EX_P["P-Branch Exit Equation\nFree-Flight ล่า 3.0R-3.2R\nArm @ +1.65R -> Cushion -0.20R\n(Independent Keep/Drop)"]
        EX_E["E-Branch Exit Equation\nCashflow Harvest: ปิด 60% @ +1.15R\nSL -> -0.15R | รัน 40% -> +2.25R\n(ตัดสตรีคแพ้ 22 ไม้ -> <= 8-10)"]
    end

    PC -->|"Unlock-Free 100%"| EX_P
    EC -->|"Unlock-Free 100%"| EX_E

    subgraph TD["🧠 DECOUPLED THREAD DIRECTOR (แขนงคุมน้ำหนักแยกอิสระ)"]
        TD_B["BUY Side-Loop\nSoft Sizing + Ridge Tensor\n(Keep/Drop เฉพาะฝั่ง BUY)"]
        TD_S["SELL Side-Loop\nSoft Sizing + Squeeze Guard\n(Keep/Drop เฉพาะฝั่ง SELL)"]
    end

    EX_P --> TD_B
    EX_P --> TD_S
    EX_E --> TD_B
    EX_E --> TD_S

    TD_B --> OUT["📋 MANUAL COPILOT TICKET (Valid 120s)\nCore | P/E Mode | Regime | BUY/SELL | Entry | SL | TP1/TP2 | Size"]
    TD_S --> OUT

    OUT -.->|"🔄 Closed-Loop Shadow Feedback Ring\n(ผลเทรดปิดแล้ว + Floating Heat วนกลับแกนกลาง)"| HUB
```

---

## 2. ตารางเปรียบเทียบ "สมการแยกตามสภาวะตลาด" (ไม่ใช้สมการเดียวเหมาทุกตลาด!)

| สภาวะตลาดจากแกนกลาง (`Hub`) | กลุ่มคอร์ที่รับโหลดหลัก | สมการจุดเข้า & SL (`Entry / R0`) | สมการปิดกำไร (`Exit Equation`) | เป้าหมายเชิงสถิติ |
|---|---|---|---|---|
| **1. High-Vol Expansion (เทรนด์วิ่งแรง)** | 🔥 **P-Cores** (`C1, C2, C3`) | ทดแรงจาก `D1/H4` → เข้าโซน `M10/M5` + `R0` กว้างตามแรงเหวี่ยง | **Free-Flight** ล่า `3.0R–3.2R` + เบาะ `-0.20R @ +1.65R` | เก็บหางกำไรก้อนโต (`Pre-H1` & `Blind OOS`) |
| **2. Low-Vol Compression (ตลาดบดช้า/ซึม)** | ⚡ **E-Cores** (`C4, C5, C6, C7`) | `R0` กระชับตาม `0.66*rATR_M15` + ดักขอบ `VA/Sweep` | **Cashflow Harvest** ปิด `60% @ +1.15R` + SL `-0.15R`, รัน `40% → +2.25R` | ดัน `WR >= 40%+`, ตัดสตรีคแพ้ `22 → <= 8-10`, หั่น `MC99` |
| **3. Bear Distribution / Short-Squeeze** | 🔥 **`C8_BEAR_FLIP_DIST`** + **`C5 SELL`** | รอหลุด `VAL/POC` แล้วเด้งเทสต์ไม่ผ่าน (**Failed Reclaim**) + เผื่อ SL กัน squeeze | แขนง **`SELL Side-Loop`** แยก Keep/Drop อิสระจาก `BUY` | พลิกฝั่ง `SELL` จาก `-22.75U` ให้กลับมาบวกและนิ่ง |

---

## 3. สิ่งที่เปลี่ยนจาก `Z12.3` (ทำไมผังนี้ถึงแก้ปัญหาทั้ง 4 ข้อได้ตรงจุด)

1. **เลิกต่อท่ออนุกรมเส้นเดียว (`L1 → L2 → L3 → L4`):** เปลี่ยนเป็น **แยกแขนง `P-Branch` vs `E-Branch`** และ **แยก `BUY Side-Loop` vs `SELL Side-Loop`** — `L1` จะไม่โดนโหวตคว่ำเหมาเข่งอีก
2. **มีวงแหวนป้อนกลับจริง (`Closed-Loop Shadow Feedback Ring`):** ผลเทรดปิดแล้ว + แรงตึงพอร์ตไหลวนกลับเข้า **Central Hub** เพื่อปรับอัตราทดน้ำหนัก (`w in [0.35, 1.45]`) แบบ **Slip Clutch** (ลดแรงต้านโดยไม่ล็อกตาย `S4 N == sum Solo N`)
3. **อุด 3 แผลใหญ่ของ `Z12.3`:**
   - แทนที่ `C6 SELL (-17U)` ด้วย **`C8_BEAR_FLIP_DIST`**
   - คัด `C5 SELL` เฉพาะสระใหญ่ `PDH/Asia/H1` + ปิด M5 กดทับ
   - ใส่ด่าน `H1 Demand / PDL` ให้ `C7 BUY` ห้ามรับมีดตอนขาลงแรง
