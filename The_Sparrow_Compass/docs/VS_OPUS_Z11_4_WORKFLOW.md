# [VS] OPUS Z11.4 UNLOCK-FREE TRUE PARALLEL (vs CARBON Z12.2) — WORKFLOW & CHECKPOINT

> **คู่ดวล:** **Claude Opus 5.5 (`VS_OPUS_Z11_4`)** **VS** **Gemini 4 Carbon (`VS_CARBON_Z12_2`)** → ดูฝั่ง Carbon: [VS_CARBON_Z12_2_WORKFLOW.md](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z12_2_WORKFLOW.md)

> **สถานะ:** บันทึกจุดพักงาน (Checkpoint) วันที่ `2026-12-17` | สินทรัพย์: `XAUUSDm` (`338,302` แท่ง M1, Pre-OOS 80% `[0:270,641)` / Blind OOS 20% `[270,641:338,302)`)
> **เป้าหมายหลัก:** ระบบเทรดมือแบบ **Manual Copilot (Human-in-the-Loop)** ที่ระบบวิเคราะห์โซน + ตัดสินใจ `BUY/SELL` + คำนวณ `Entry / SL / TP / Ratchet / Lot` แทนมนุษย์ โดยใช้โครงสร้าง **Unlock-Free True Parallel (ไร้ Hard Lock ข้ามระนาบ)**

---

## 1. กฎเหล็กทางสถาปัตยกรรม (Iron Engineering Laws — พิสูจน์แล้วจากข้อมูลจริง)

1. **100% Zero-EMA / Zero-Oscillator:** ใช้เฉพาะ Non-Parametric Strictly Causal (`rATR = Median + 1.4826 * MAD`, Empirical Quantiles, `[2,2]` Causal Fractals, Tick-Volume Profile, `CLV`, `Kyle's Lambda`)
2. **100% Strictly Causal + Worst-Case M1 Intrabar:** ตรวจ `SL` ก่อน `TP` และก่อน `Trailing Ratchet` เสมอ ห้ามใช้ข้อมูลอนาคต
3. **Unlock-Free True Parallel (ห้ามใส่ Hard Lock ข้ามระนาบ!):**
   - ห้ามใช้ Global Mutex, Anti-Hedging `continue`, Cross-Plane Veto `continue` หรือ Hard Cooldown ข้ามระนาบ เพราะจะบิดเบือนจังหวะและทำลายสถิติของแต่ละระนาบ
   - การเชื่อมโยงข้ามระนาบทำผ่าน **Soft Continuous Weighting (`w in [0.25, 1.75]`)** เท่านั้น
4. **กายวิภาคจริงของ XAUUSDm (Pre-OOS Telemetry — Zero OOS Leakage):**
   - `rATR_M1` p50 = `$2.80` | `rATR_M15` p50 = `$11.81` | `rATR_H1` p50 = `$24.30` | `rATR_H4` p50 = `$49.03` | `rATR_D1` p50 = `$129.78`
   - **SL ต้องวางนอกโครงสร้างโซน** (`R0 >= 0.65 * rATR_M15`, p50 ≈ `$11.55`) — ห้ามวางแคบระดับแท่ง M1 (`0.5 * rATR_M1`) เพราะ MAE ของไม้ชนะ `+3R` อยู่ที่ `p50=0.43R / p75=0.70R / p90=0.87R`
   - **ห้ามล็อก Break-Even เร็วที่ `+1.0R`** — เพราะ **`41.5%` ของไม้ที่ไปถึง `+3.0R` ย่อกลับมา `<= +0.10R`** หลังแตะ `+1.0R` (`62.0%` ย่อกลับมา `<= +0.50R`) → ต้องให้พื้นที่หายใจถึง `>= +1.50R / +1.85R`

---

## 2. โครงสร้างระบบ Z11.4 Unlock-Free True Parallel (3 ระนาบตั้งฉาก + Soft Coupling)

```mermaid
flowchart TD
    M1["XAUUSDm M1 Closed Bar (07:00-20:00 UTC)"] --> STORE["Causal Non-Parametric Feature Store\n(M1 / M15 / H1 / H4 / D1 | Zero-EMA)"]

    STORE --> P1["Plane P1: Continuation (Trend-Following)\nM15 Efficiency Ratio >= 0.30 + Leg >= 2*rATR_M15\n+ Shallow Pullback (3-15m, <=50%) + M1 Micro-Break"]
    STORE --> P2["Plane P2: PullbackRetest (Macro H1)\nH1 [2,2] Fractal BOS + FVG >= 0.08*rATR_H1\n+ Anti-Choke Wall >= 1.7R + M1 Rejection"]
    STORE --> P3["Plane P3: LiquidityShelf (Magnetic)\n$10/$25 Grid Sweep-Reclaim + M15 5-Touch Cluster\n+ H4 Volume Profile HVN Shelf <= 0.12*rATR_H4"]

    P1 -->|"Unblocked Fixed Signal Set (N=127)"| SOFT["Soft Continuous Weighting Layer\n(Zero Hard Locks! w in [0.25, 1.75])\n- L2: Inverse-Tail Parity + Vol Scaling\n- L3: Coherent Shadow CUSUM + 5m Brake\n- Tensor: Regime Affinity + Confluence + Soft Crowding\n(Split-Half Pre-OOS Keep/Drop Guard)"]
    P2 -->|"Unblocked Fixed Signal Set (N=63)"| SOFT
    P3 -->|"Unblocked Fixed Signal Set (N=83)"| SOFT

    SOFT --> EXIT["Loop 1 <-> 4 Fixed-Price Manual Exit Plan\n- LATE: Lock +0.15R @ 1.55R-1.85R, HTF [2,2] Trail >= 2.2R-2.4R\n- TWO_STATE: Clear Path Free-Flight (4R, Lock +1.15R @ 2.25R)\n  vs Normal (+0.20R @ 1.50R, +1.05R @ 2.10R)"]
    EXIT --> UI["Manual Copilot Ticket Output\nBUY/SELL | Entry | SL | TP | Risk $ | Locks | Trail"]
```

---

## 3. ผลทดสอบเปรียบเทียบทุกเวอร์ชันบนข้อมูลจริงชุดเดียวกัน (`338,302` แท่ง M1)

| ระบบ | โครงสร้าง | Pre-OOS (80%) | **Blind OOS (20%)** | **Stress (`+60s, 1.5x`)** |
|---|---|---|---|---|
| 🏆 **`V2`** ([z9_cybernetic_multiloop_v2.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/z9_cybernetic_multiloop_v2.py)) | Serial-Mutex + Cascade | `N=310 \| WR 44.8% \| +60.30U \| RoMC +2.51` | `N=77 \| WR 40.3% \| Exp +0.188U \| +14.46U \| RoMC +0.76` | `Pre +58.45U (+2.24)` / `OOS +13.80U (+0.71)` |
| 🔥 **Opus `Z11.4`** ([VS_OPUS_Z11_4.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_OPUS_Z11_4.py)) | **Unlock-Free True Parallel** | `N=220 \| WR 37.7% \| +7.03U \| RoMC +0.13` | **`N=53 \| WR 47.2% \| Exp +0.224U \| +11.88U \| RoMC +0.60`** | `Pre -17.92U (-0.25)` / **`OOS +11.03U (+0.56)`** |
| Opus `Z11.4` (`S0 Raw 3R`) | Unlock-Free Raw 3R | `N=220 \| -11.45U \| RoMC -0.16` | **`N=53 \| Exp +0.376U \| +19.91U \| RoMC +1.05`** | — |
| Opus `Z11.3` | Locked Parallel | `N=583 \| +13.15U \| RoMC +0.12` | `N=138 \| +1.42U \| RoMC +0.03` | `OOS +10.20U (+0.21)` |
| Carbon `Z11.3` ([snippet (14).py](file:///c:/Users/ahhaz/Downloads/snippet%20(14).py)) | Locked Parallel | `N=390 \| -13.45U \| RoMC -0.17` | `N=85 \| -0.07U \| RoMC -0.00` | `OOS +1.59U (+0.05)` |
| Carbon `Z11.2` / `Z11` / `Z10` / Claude `V3` | Early Iterations | ไม่ผ่านเกณฑ์ | ติดลบถึง `+2.26U` | ติดลบถึง `+0.07` |

### Breakdown รายระนาบของ Opus `Z11.4` (ผ่าน `[PASS]` Unlock-Free Integrity Check ครบ 100%)
- **`P1_Continuation_Solo`:** Pre `N=91, WR 38.5%, +1.67U (+0.04)` | **Blind OOS `N=36, WR 41.7%, Exp +0.101U, +3.65U (+0.19)`**
- **`P2_PullbackRetest_Solo`:** Pre `N=53, WR 37.7%, +3.76U (+0.15)` | **Blind OOS `N=10, WR 60.0%, Exp +0.354U, +3.54U (+0.51)`**
- **`P3_LiquidityShelf_Solo`:** Pre `N=76, WR 36.8%, +1.60U (+0.05)` | **Blind OOS `N=7, WR 57.1%, Exp +0.671U, +4.70U (+0.78)`**

---

## 4. แผนงานขั้นถัดไปเมื่อกลับมาทำต่อ (Roadmap → `Z11.5` & Live Manual Copilot App)

1. **Step 1 — แก้จุดอ่อน 3 ข้อใน `Z11.4 → Z11.5` (บน Pre-OOS 80% เท่านั้น, ห้ามใส่ Hard Lock!):**
   - **แก้ Stress Pre-OOS ของ `P1 (-13.48U)` และ `P3 (-6.22U)`:** ปรับเงื่อนไขเข้าไม่ให้ไล่แท่ง M1 climax ที่ยืดเกินไป (เพื่อทนดีเลย์กดมือ 60 วินาทีเหมือน `P2` ที่ยืนบวกทั้ง Pre `+1.78U` และ OOS `+4.11U`)
   - **แก้ Pre-OOS ครึ่งหลัง (`h2 -0.32` vs `h1 +0.86`):** ยกระดับคุณภาพโซน/การยืนยันของ `P1` (หรือผสานสนามกำแพงศักย์ `om14/c3r` + `Kyle` ที่พิสูจน์แล้ว) ให้ Pre-OOS `RoMC >= 1.50–2.50+`
   - **อัปเกรด Soft Loops (`L2 / L3 / Tensor`)** ให้ผ่านเกณฑ์ Split-Half Keep/Drop จริงโดยช่วยดันทั้ง `h1` และ `h2`
2. **Step 2 — ประกอบเป็นแอปหน้าจอเทรดมือ MT5 (`Z11_MANUAL_COPILOT_APP`):**
   - เชื่อม MT5 สด (โครงสร้างเดียวกับ `Z9_V5_BOT` บน Desktop)
   - วาดกรอบโซน 3 ระนาบบนกราฟจริง (`P1 Continuation` / `P2 H1 Pullback` / `P3 $10/$25 + H4 VP`)
   - ป้ายแจ้งเตือนตัดสินใจ **`WAIT → ARMED → BUY/SELL NOW`** + ตารางตั๋ว **`Entry / SL / TP / Lock Levels / Trail / Recommended Lot`** ให้กดเทรดมือได้ภายใน 60 วินาที

---

## 5. ไฟล์สำคัญที่เซฟเก็บไว้เรียบร้อยแล้ว
- โค้ด **[VS] OPUS Z11.4:** [VS_OPUS_Z11_4.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_OPUS_Z11_4.py) | ตัวรัน: [run_z11_4_opus.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/run_z11_4_opus.py)
- คู่ดวล **[VS] CARBON Z12.2:** [VS_CARBON_Z12_2_WORKFLOW.md](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z12_2_WORKFLOW.md) | [VS_CARBON_Z12_2.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/VS_CARBON_Z12_2.py)
- โค้ด **V2 (ตัวอ้างอิง #1 เดิม):** [z9_cybernetic_multiloop_v2.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/z9_cybernetic_multiloop_v2.py)
- สคริปต์ **Pre-OOS Telemetry Pack:** [extract_preoos_telemetry_pack.py](file:///F:/XAUUSD_Research_Clean/03_Z9_Pro/extract_preoos_telemetry_pack.py)
- ข้อมูลแท่งเทียน M1–D1: `C:\ข้อมูลแท่ง\split_m1_under20mb\`
- บอท 1s ที่ติดตั้งไว้บน Desktop (ยังอยู่ครบไม่แตะต้อง): `C:\Users\ahhaz\OneDrive\Desktop\Z9_V5_BOT.lnk`
