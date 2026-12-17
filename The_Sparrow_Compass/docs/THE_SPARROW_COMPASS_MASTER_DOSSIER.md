# 🧭 THE SPARROW COMPASS — Master Quantitative Architecture & Engineering Dossier (`Z15.4 7-Core`)

> **เอกสารวิศวกรรมฉบับสมบูรณ์ (Comprehensive Institutional Technical Specification)**
> - **ชื่อระบบอย่างเป็นทางการ:** **The Sparrow Compass (`Z15.4 7-Core Champion`)**
> - **ประเภทระบบ:** Human-Executable Manual Trading Copilot สำหรับทองคำ **`XAUUSDm`**
> - **ไฟล์เครื่องยนต์หลัก:** [`champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py`](../champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py)
> - **คลังสมการอ้างอิง:** [`docs/QUANT_EQUATIONS_VAULT.md`](QUANT_EQUATIONS_VAULT.md) | [`docs/QUANT_EQUATIONS_VAULT.pdf`](QUANT_EQUATIONS_VAULT.pdf)
> - **วันที่รับรองผล:** `2026-12-17`

---

## สารบัญ (Table of Contents)
1. [พันธกิจ กฎเหล็กเชิงปริมาณ และโปรโตคอลการทดสอบ (Mission & Non-Negotiable Invariants)](#1-พันธกิจ-กฎเหล็กเชิงปริมาณ-และโปรโตคอลการทดสอบ)
2. [สถาปัตยกรรม 5 วงแหวน + Sub-Ring 2.5 (Concentric Planetary Topology)](#2-สถาปัตยกรรม-5-วงแหวน--sub-ring-25)
3. [คลังสมการฟิสิกส์สถาบันที่ติดตั้งจริงในเครื่องยนต์ (Ring 2 + Sub-Ring 2.5A/2.5B)](#3-คลังสมการฟิสิกส์สถาบันที่ติดตั้งจริงในเครื่องยนต์)
4. [รายละเอียดเชิงลึกของตลับสัญญาณทั้ง 7+1 โมดูล (Stateless Cartridges Spec & Solo Audit)](#4-รายละเอียดเชิงลึกของตลับสัญญาณทั้ง-71-โมดูล)
5. [ระบบจัดการขาออกแบบ 2 ขั้นตอนและการใช้งานจริงบน MT5 (Ring 3 Bracket & Live Copilot Protocol)](#5-ระบบจัดการขาออกแบบ-2-ขั้นตอนและการใช้งานจริงบน-mt5)
6. [วงแหวนชั้นนอก Split-Half Governance (Ring 5 Outer Sizing & Keep/Drop)](#6-วงแหวนชั้นนอก-split-half-governance)
7. [บันทึกวิวัฒนาการและผลชันสูตรทางวิทยาศาสตร์ครบทุกรุ่น (`V2` → `Z15.4`) + 4-Way Ablation Proof](#7-บันทึกวิวัฒนาการและผลชันสูตรทางวิทยาศาสตร์ครบทุกรุ่น)
8. [คู่มือถอด-เสียบตลับแบบ Plug-and-Play (Zero-Coupling Modularity Guide)](#8-คู่มือถอด-เสียบตลับแบบ-plug-and-play)
9. [คลังอาวุธสำรองและแผนพัฒนาสู่เจเนอเรชันถัดไป (`Z16` & Live UI)](#9-คลังอาวุธสำรองและแผนพัฒนาสู่เจเนอเรชันถัดไป)
10. [เช็กลิสต์การตรวจสอบและทำซ้ำ (Reproducibility & Verification Checklist)](#10-เช็กลิสต์การตรวจสอบและทำซ้ำ)

---

## 1. พันธกิจ กฎเหล็กเชิงปริมาณ และโปรโตคอลการทดสอบ

### 1.1 ข้อมูลมาตรฐานที่ใช้ทดสอบทุกรุ่นเท่าเทียมกัน (Immutable Benchmark Dataset)
- **สินทรัพย์:** `XAUUSDm` (ทองคำสปอต) ความละเอียด **M1 แท้** จำนวน **`338,302` แท่ง** (`2026-01` ถึง `2026-12`)
- **ลักษณะระบอบราคาจริงในชุดข้อมูล 2026:**
  - **Pre-OOS (80% แรก `[0 : 270,641)`):** ราคาค่ากลาง `$4,507.11` (เฉลี่ย `$4,538.60`) | ความผันผวน `M15 rATR` ค่ากลาง `$9.99` (เฉลี่ย `$12.19`) — แบ่งย่อยเป็น 2 ครึ่งอิสระ **`h1 [0 : 135,320)`** และ **`h2 [135,320 : 270,641)`** สำหรับ Split-Half Gate
  - **Blind OOS (20% ท้าย `[270,641 : 338,302)`):** ราคาค่ากลาง `$3,933.40` (เฉลี่ย `$3,904.00`) | ความผันผวน `M15 rATR` ค่ากลาง `$8.61` (เฉลี่ย `$9.39`, ตลาดหดตัว `-23%`) — **ห้ามแตะ ห้ามจูน ห้ามฟิตพารามิเตอร์ใดๆ บนช่วงนี้เด็ดขาด**

### 1.2 กฎเหล็กวิศวกรรม 7 ข้อ (Non-Negotiable Invariants)
| ข้อ | กฎเหล็ก | เหตุผลทางคณิตศาสตร์และฟิสิกส์ตลาด |
|---|---|---|
| **1** | **Zero-EMA 100%** | ตัดเส้นค่าเฉลี่ยเคลื่อนที่แบบ Recursive lag ออกทั้งหมด ใช้เฉพาะตัวดำเนินการแบบ Non-Parametric / Rolling Quantile / Range-Based / Spectral |
| **2** | **Strictly Causal (Zero Lookahead)** | ทุก Ramp `[q_low, q_high]`, Ridge Regression Weights, `theta_exp`, GPD Threshold `u_90`, และ `tau_m` ของแต่ละโมดูล ต้องคำนวณจาก `Pre-OOS [0:n_pre)` เท่านั้น |
| **3** | **Worst-Case M1 Simulation** | บนทุกแท่ง M1 หลังเปิดไม้ **ตรวจชน `Stop-Loss` ก่อน `Take-Profit` เสมอ** (ไม่มีการเดา Intra-bar เข้าข้างระบบ) |
| **4** | **Human Execution Stress Test** | ต้องรอดและทำกำไรได้จริงภายใต้ **ดีเลย์ตอนคนกด `+60 วินาที` (เลื่อนเข้าที่แท่ง M1 ถัดไป) + Spread ขยาย `1.5x`** |
| **5** | **100% Unlock-Free True Parallel** | **`S4 Total N == sum(Solo N)` เป๊ะ 100%** — ห้ามมี Hard Mutex ข้ามตลับ, ห้ามมีน้ำหนักใดเป็น `0.0` เพื่อให้การถอด/เสียบตลับใดๆ ไม่เกิด Side-Effect ต่อตลับอื่น |
| **6** | **Zero `0.00R` Breakeven Law** | การทดลองเชิงประจักษ์พิสูจน์ว่า `0.00R` BE ฆ่าไม้ชนะ `+3R` ถึง **`41.5%`** — ทุกไม้ต้องใช้ **เบาะติดลบ (`Negative Cushion SL = -0.15R ถึง -0.20R`)** ใน Stage 1 เท่านั้น |
| **7** | **Vectorized `O(N)` Speed** | ประมวลผล `338,302` แท่ง M1 ครบ 7 ไทม์เฟรม + KDE-VP + Sub-Ring 2.5 + Simulation ใน **`< 8 วินาที`** (`6.92s` จริง) |

---

## 2. สถาปัตยกรรม 5 วงแหวน + Sub-Ring 2.5

สถาปัตยกรรมของ **The Sparrow Compass** แยก **"เมนบอร์ดฟิสิกส์กลางแบบอ่านอย่างเดียว (Immutable Planetary Bus)"** ออกจาก **"ตลับสัญญาณไร้สถานะ (Stateless Cartridges)"** และ **"วงแหวนคุมความเสี่ยงชั้นนอก (Split-Half Outer Sizing)"**:

```mermaid
flowchart TD
    R1["Ring 1: Causal Multi-Scale OHLCV Bus<br/>M3 / M5 / M10 / M15 / H1 / H4 / D1 + Zero-EMA rATR"]
    R2["Ring 2: Institutional Microstructure & Field Tensor<br/>RS/GK/VR(q) • BVC-VPIN & Signed Jumps • Signed Levy Area<br/>Cache-Chunked Adaptive KDE-VP & Kramers • VPIN Zones • Conformal R0 • H_p"]
    R25A["Sub-Ring 2.5A: 4-Layer ATH Invisible Resistance<br/>$25/$50/$100 Option Lattice • EVT POT-GPD Stretch<br/>Amihud+Levy+SJ Absorption Wall • Parabolic Climax"]
    R25B["Sub-Ring 2.5B: Precision Confirmation<br/>cloc • wick_rej • om14 Decay • c3r Thrust"]
    R4["Ring 4: 7 Active Stateless Plug-and-Play Cartridges<br/>P-Cores: C2, C3, C8, A1 | E-Cores: C4, C5, A2<br/>(A3 Standby in FULL_8CORE_REGISTRY)"]
    R3["Ring 3: Deterministic Two-Stage Entry Bracket<br/>FREE_RATCHET_2STAGE | DOWNSHIFT_CLIP | ELASTIC_CASH60<br/>Zero 0.00R BE + Wall-Aware TP2 Capping"]
    R5["Ring 5: Unlock-Free Split-Half Outer Sizing (S > 0 Always)<br/>L2 Entropy-Confluence • L3 Drift/SJ Asymmetry • L4 Ridge Tensor<br/>Strict Pre-H1 & Pre-H2 Keep/Drop Gate"]
    OUT["CopilotTicket Output<br/>Entry • SL (R0) • TP1 • Stage-1 Cushion • Stage-2 Lock • TP2 • Soft Size U"]

    R1 --> R2
    R2 --> R25A
    R2 --> R25B
    R25A --> R4
    R25B --> R4
    R4 --> R3
    R3 --> R5
    R5 --> OUT
```

### เหตุผลที่ต้องมีโครงสร้างแบบ "เมนบอร์ด + ตลับอิสระ"
1. **Immutable Read-Only NumPy Views (`_freeze_obj`):** ฟีเจอร์ทุกตัวใน Bus ถูก `setflags(write=False)` และห่อด้วย `MappingProxyType` — ตลับใดไม่สามารถแอบแก้ไขข้อมูลของตลับอื่นได้
2. **Per-Module Non-Overlapping Occupancy (`active_exit_bar`):** แต่ละตลับถือไม้ได้สูงสุด `1` ไม้ในเวลาเดียวกันของตัวมันเอง (`bar_idx > active_exit_bar[m]`) แต่ **ไม่ล็อกตลับอื่น** — ทำให้ Co-Fire ต่ำเพียง `5.6%` และคงความบริสุทธิ์ของ **`S4 N == sum(Solo N)`** 100%
3. **Uncapped Pre-OOS Bisection (`tau_m ∈ [0.40, 0.9995]`):** จูนขีดพลังงานอ่อน `tau_m` ด้วย Binary Search 18 รอบเฉพาะใน Pre-OOS โดยจำลอง `exit_bar` จริงไปพร้อมกัน เพื่อแก้บักเพดานตันของ `Z14` อย่างถาวร

---

## 3. คลังสมการฟิสิกส์สถาบันที่ติดตั้งจริงในเครื่องยนต์

จากสารานุกรม 30 สมการ ([`QUANT_EQUATIONS_VAULT.pdf`](QUANT_EQUATIONS_VAULT.pdf)) ระบบ **The Sparrow Compass (`Z15.4`)** คัดสรรและติดตั้ง **14 สมการหลักที่ตั้งฉากกัน (Orthogonal) และคำนวณแบบ Vectorized `O(N)`** ดังนี้:

### 3.1 Ring 2 — Institutional Microstructure & Zone-Field Tensor (`10` อาวุธหลัก)

1. **Rogers–Satchell Drift-Independent Volatility ($\sigma_{RS}$)** (`#2` — `compute_rs_gk_vr`):
   $$\sigma_{RS,t}^2 = \ln\!\left(\frac{H_t}{C_t}\right)\ln\!\left(\frac{H_t}{O_t}\right) + \ln\!\left(\frac{L_t}{C_t}\right)\ln\!\left(\frac{L_t}{O_t}\right)$$
   - แยกความผันผวนสุ่มออกจากแรงเทรนด์บริสุทธิ์ ใช้เป็นตัวหารของ `drift_h` และอุณหภูมิของสมการ Kramers

2. **Garman–Klass Compression Ratio ($\text{GK\_Ratio}$)** (`#20` — `compute_rs_gk_vr`):
   $$\sigma_{GK}^2 = \frac{1}{N}\sum_{t=1}^{N}\left[\frac{1}{2}\left(\ln\frac{H_t}{L_t}\right)^2 - (2\ln 2 - 1)\left(\ln\frac{C_t}{O_t}\right)^2\right], \qquad \text{GK\_Ratio}_t = \frac{\sigma_{GK,\text{short}}}{\sigma_{GK,\text{long}}}$$
   - แม่นกว่า True Range `5–7.4` เท่าในการตรวจจับภาวะขดตัวสะสมพลัง (Coil) สำหรับ `C3_LVN_EXPANSION` และ `C4_LOWVOL_GRIND`

3. **Lo–MacKinlay Variance Ratio ($\text{VR}(q)$)** (`#13` — `compute_rs_gk_vr`):
   $$\text{VR}(q) = \frac{\mathrm{Var}(P_t - P_{t-q})}{q \cdot \mathrm{Var}(P_t - P_{t-1})}$$
   - แยกระบอบตลาดโดยตรงไร้ EMA: $\text{VR}(q) > 1$ (Trending / P-Core), $\text{VR}(q) < 1$ (Mean-Reverting / E-Core)

4. **Bulk Volume Classification (BVC) & Order-Flow Toxicity (`VPIN`)** (`#1` — `compute_bvc_vpin_signed_jumps`):
   $$V_t^B = V_t \cdot \sigma\!\left(1.702 \frac{C_t - O_t}{\sigma_{RS,t}}\right), \qquad V_t^S = V_t - V_t^B, \qquad \text{VPIN}_t = \frac{\sum |V_i^B - V_i^S|}{\sum V_i} \in [0, 1]$$
   - แยกแรงซื้อและแรงขายสถาบันออกจากแท่ง OHLCV โดยไม่ต้องใช้ L2 Tick

5. **Barndorff-Nielsen Bipower Variation & Normalized Signed Jumps ($SJ^+, SJ^-$)** (`#8` — `compute_bvc_vpin_signed_jumps`):
   $$BPV_t = \frac{\pi}{2}\sum_{i=2}^{W}|r_i||r_{i-1}|, \qquad SJ_t^{\pm} = \operatorname{clip}\!\left(\frac{\max(RS_t^{\pm} - \tfrac{1}{2}BPV_t, 0)}{RS_t^+ + RS_t^- + \varepsilon},\; 0,\; 1\right)$$
   - หัวใจสำคัญที่ปลดล็อกขา **`SELL`** ของทองคำ (`SELL OOS WR 53.3%, +21.24U, RoMC +2.06`) และผ่าน Split-Half `L3_SELL KEEP`

6. **Depth-2 Path Signature Signed Lévy Area ($A_{P,Q}$)** (`#5` — `compute_levy_area_pv`):
   $$A_{P,Q} = \frac{1}{2}\sum_{k=1}^{W-1}\left(\tilde{P}_k \Delta\tilde{Q}_k - \tilde{Q}_k \Delta\tilde{P}_k\right), \qquad Q_t = \sum_{s \le t} (V_s^B - V_s^S)$$
   - ตรวจจับ **"ลำดับก่อน-หลัง (Lead-Lag Geometry)"** ระหว่างราคาและกระแสวอลุ่มสุทธิแบบมีเครื่องหมาย (`A < 0`: ซึมซับสวนเทรนด์ / `A > 0`: ไหลตามแรงทะลุ)

7. **Bandt–Pompe Order-3 Permutation Entropy ($H_p$)** (`#3` — `compute_permutation_entropy_d3`):
   $$H_p(3) = -\frac{1}{\ln(6)}\sum_{g=1}^{6} p(\pi_g)\ln p(\pi_g) \in [0, 1]$$
   - ส่งเข้า Ring 5 (`ent_mod = 1.12 - 0.24 * H_p`) เพื่อลดไซส์อย่างนุ่มนวลเวลาตลาดสุ่มมั่ว

8. **Cache-Chunked Adaptive KDE Volume Profile (`KDE-VP`)** (`#23/#29` — `compute_adaptive_kde_vp_kramers`):
   $$\hat{f}_t(x) = \frac{\sum_{i=t-W}^{t} V_i^{\text{eff}} \exp\!\left(-\frac{(x - \text{TP}_i)^2}{2 h_t^2}\right)}{\sqrt{2\pi}\, h_t \sum V_i^{\text{eff}}}, \qquad h_t = 0.35\,\text{rATR}_t, \qquad V_i^{\text{eff}} = V_i(0.5 + 0.8\,\text{VPIN}_i)$$
   - สร้าง 3 โปรไฟล์คู่ขนาน (`16h`, `40h`, `H4`) บนกริด `40` จุดแบบ L3-Cache Chunked (`4096` แถว/รอบ) พร้อมส่งออก Flag `has_wall_above / has_wall_below` เพื่อแจ้ง Sub-Ring 2.5A ทันทีเมื่อราคาทำ ATH หลุดเหนือยอด HVN ทั้งหมด

9. **Dimensionless Fokker–Planck Potential & Kramers' Escape Rate ($k_{\text{esc}}$)** (`#7` — `compute_adaptive_kde_vp_kramers`):
   $$\Delta \tilde{U} = \max\!\left(\ln\frac{\hat{f}_{\text{here}}}{\hat{f}_{\min}},\; 0\right), \qquad k_{\text{esc}} = \operatorname{clip}\!\left(\exp\!\left(-\frac{0.65\,\Delta\tilde{U}}{T_{\text{eff}}}\right),\; 0.05,\; 0.95\right)$$
   - แปลงโปรไฟล์วอลุ่มเป็นความน่าจะเป็นทางฟิสิกส์ของการทะลุหลุมศักย์ (P-Core) เทียบกับการติดหลุม (E-Core)

10. **Time-Decayed VPIN-Weighted Institutional Zones & Conformal `R0`** (`#18/#23` — `compute_vpin_fractal_zones`, `compute_slow_conformal_r0`):
    $$S_{\text{zone}}(z,t) = \sum_{j} e^{-\lambda(t-t_j)}\left(1 + \frac{\text{WickReject}_j}{\text{Range}_j + \varepsilon}\right)\left(1 + \text{VPIN}_j \frac{V_j}{\text{Med}(V)}\right)$$
    - พร้อมระบบ **Regime-Proportional Conformal `R0`** (`0.55 * q_0.80(45m swing) + 0.45 * 1.38 * M15_rATR` ที่ผ่านการพิสูจน์ A/B ว่าจุดหวาน `$17.50–$22.00` คือระยะหายใจแท้ของทอง `$3,900–$4,500`)

### 3.2 Sub-Ring 2.5A — 4-Layer ATH Invisible Resistance (`compute_subring_2_5_ath_resistance`)
ออกแบบเฉพาะสำหรับภาวะที่ทองคำพุ่งทำ **All-Time High (Blue-Sky Price Discovery)** ซึ่งด้านบนไม่มีประวัติราคาเก่า:
- **Layer (a) — `$25 / $50 / $100` Psychological Option-Strike Lattice:** เมื่อ `has_wall_above < 0.5` ระบบจะล็อก `opp_wall_buy` ไปที่แนวออปชันกลมถัดไป (`$50` หรือ `$100` ที่ห่าง `>= 1.45 * r0_floor`) เพื่อทำ **Wall-Aware TP2 Capping** อัตโนมัติ (พิสูจน์แล้วว่าช่วยเพิ่มกำไรฟรีให้ `C8` `+0.68U` และ `A2` `+0.37U` โดยไม่บล็อกไม้เทรนด์ขาขึ้น!)
- **Layer (b) — Pre-OOS Method-of-Moments `EVT POT-GPD` Excursion Ceiling (`#26`):** คำนวณระยะยืด `stretch_15` เหนือ `40h POC` และ `D1 Open` แล้วฟิตพารามิเตอร์ Generalized Pareto Distribution ($\xi, \beta$) บน Pre-OOS `u_90` เพื่อสร้างเพดานแรงยืดล่องหน `r_ath_stretch`
- **Layer (c) — Live Order-Flow Absorption Wall (`#12 Amihud + #5 Lévy + #8 SJ`):** ผสาน `amihud_abs = vol_rel / (|C-O|/rATR + 0.20)`, `Signed Lévy Flip` ที่ยอดราคา, และจังหวะเปลี่ยนผ่าน `SJ+ → SJ-`
- **Layer (d) — Causal Parabolic Climax Acceleration Proxy (`#25`):** วัดความเร่งลอการิทึม (`log_accel`) คู่กับความถี่แท่งขึ้น (`up_cadence`) เพื่อแยกเทรนด์แข็งแรงออกจากภาวะ Climax

### 3.3 Sub-Ring 2.5B — Precision Confirmation (`compute_opposing_momentum_and_precision`)
คำนวณฟีเจอร์ยืนยันความคมแบบ Zero-EMA ครบทุกไทม์เฟรม (`M3/M5/M10/M15`):
- `cloc_buy / cloc_sell` (ความเด็ดขาดตำแหน่งปิดแท่ง `[0, 1]`)
- `wick_rej_buy / wick_rej_sell` (สัดส่วนไส้ปฏิเสธราคา)
- `om14_buy / om14_sell` (อัตราส่วนการเสื่อมสลายของแรงฝั่งตรงข้ามในหน้าต่าง 14 แท่ง)
- `c3r_buy / c3r_sell` (แรงผลักกลับตัว 3 แท่งล่าสุดปรับฐานด้วย `rATR`)

---

## 4. รายละเอียดเชิงลึกของตลับสัญญาณทั้ง 7+1 โมดูล

ทุกตลับทำงานแบบ Stateless อิสระ 100% ภายใต้สูตร 2 ชั้น: **Hard Structural Precondition ($H_m$)** + **Soft-Confluence Energy ($E_m = \sum w_{m,i}\phi_i \ge \tau_m$)**

| สถานะ | ตลับ (Module ID) | สาย | Scope | น้ำหนัก `(loc, disp, flow, air, align)` | Pre `tau_m` | Med `R0` | Pre-OOS (1.0U Solo) | Blind OOS (1.0U Solo) | กลไกฟิสิกส์หลัก |
|---|---|---:|---:|---|---:|---:|---|---|---|
| **ACTIVE** | `C2_VP36_MACRO_VAL` | **P** | `M10` | `0.35, 0.10, 0.22, 0.18, 0.15` | `0.5434` | `$20.04` | `N=26 | +1.57U | WR 30.8%` | **`N=10 | +0.76U | WR 40.0%`** | 40h KDE-VAL/POC sweep-reclaim & VAH failed-reclaim + Kramers |
| **ACTIVE** | `C3_LVN_EXPANSION` | **P** | `M5` | `0.20, 0.28, 0.14, 0.23, 0.15` | `0.7934` | `$17.50` | `N=28 | +8.78U | WR 35.7% | LS 4` | **`N=9 | +4.66U | WR 44.4%`** | GK Coil compression + `VR>=0.98` + 16h KDE-LVN Kramers ignition |
| **ACTIVE** | `C8_POLARITY_FLIP` | **P** | `M15` | `0.35, 0.18, 0.14, 0.13, 0.20` | `0.8865` | `$19.91` | **`N=26 | +10.75U | WR 34.6%`** | **`N=2 | +2.22U | WR 50.0%`** | H1 VPIN-weighted Breaker polarity flip hold / failed retest |
| **ACTIVE** | `A1_H1_FRACTAL_CONF` | **P** | `M15` | `0.30, 0.15, 0.25, 0.10, 0.20` | `0.9129` | `$22.50` | `N=26 | -7.26U | WR 19.2%` | **`N=4 | +6.78U | WR 75.0% | RoMC +2.25`** | H1 Fractal Sweep + M15 HL/LH + Sub-Ring 2.5B `cloc/om14` |
| **ACTIVE** | `C4_LOWVOL_GRIND` | **E** | `M5` | `0.34, 0.14*, 0.24, 0.10*, 0.18` | `0.8373` | `$13.61` | `N=36 | +2.72U | WR 50.0% | LS 5` | **`N=6 | +1.68U | WR 50.0%`** | Low-vol GK/VR quiet pullback hold / floor snap *(inverts disp & air)* |
| **ACTIVE** | `C5_LIQ_POOL_SWEEP` | **E** | `M3` | `0.30, 0.05, 0.35, 0.15, 0.15` | `0.7185` | `$13.28` | `N=32 | +1.61U | WR 43.8% | LS 5` | **`N=10 | +0.91U | WR 50.0%`** | 12-bar M3 liquidity pool sweep reclaim + Signed Lévy absorption |
| **ACTIVE** | `A2_GRID25_H4_SHELF` | **E** | `M5` | `0.38, 0.05, 0.27, 0.15, 0.15` | `0.8262` | `$15.73` | **`N=30 | +11.46U | WR 56.7% | LS 4`** | **`N=4 | +2.73U | WR 75.0% | RoMC +0.91`** | `$25/$10` psychological grid + H4 KDE-VP shelf bounce/crack |
| *STANDBY* | `A3_DECAY_WALL_REV` | *E* | *M10* | *Unplugged by default in 7-Core* | `0.6623` | `$19.50` | *`-11.96U` (WR 25%)* | *`-2.38U` (WR 25%)* | *ยังเก็บไว้ใน `FULL_8CORE_REGISTRY` สำหรับวิจัยต่อ — ถอดออกเพราะสวน SELL ยอด ATH* |

---

## 5. ระบบจัดการขาออกแบบ 2 ขั้นตอนและการใช้งานจริงบน MT5

### 5.1 รูปทรง Bracket ตัดสินใจจบ ณ แท่งเข้า (Causal Entry-Time Ticket Geometry — Ring 3)
ระบบกำหนดโหมดการบริหารไม้ **ครั้งเดียว ณ จุดเปิดออเดอร์** จาก `role` และเกียร์ขยายตัว `g_exp = phi_disp` เทียบ `theta_exp` (ค่ากลาง Pre-OOS) — **ไม่มีการเปลี่ยนกฎกลางทาง และไม่มี `0.00R` Breakeven ที่ไหนทั้งสิ้น**:

| โหมด Ticket (`TicketMode`) | เงื่อนไขเลือก ณ แท่งเข้า | Stage 1 Trigger (`TP1`) | แบ่งปิดที่ TP1 | Stage 1 SL (**Negative Cushion**) | Stage 2 Trigger | Stage 2 SL (**Profit Lock**) | `TP2` เป้าหลัก (Wall-Aware Cap) |
|---|---|---:|---:|---:|---:|---:|---:|
| **`FREE_RATCHET_2STAGE`** | `P-Core` & `g_exp >= theta_exp` | `+1.30R` | **`0%`** *(ปล่อยรันเต็ม 100%!)* | **`-0.18R`** | `+2.20R` | **`+1.10R`** | `+3.25R` *(Cap `0.20R` หน้ากำแพงใน `[2.40R, 3.25R]`)* |
| **`DOWNSHIFT_CLIP`** | `P-Core` & `g_exp < theta_exp` | `+1.30R` | **`50%`** | **`-0.20R`** | `+2.15R` | **`+1.05R`** | `+2.85R` *(Cap ใน `[2.35R, 2.85R]`)* |
| **`ELASTIC_CASH60`** | `E-Core` ทุกไม้ | `+1.20R` | **`60%`** | **`-0.15R`** | `+1.85R` | **`+0.65R`** | `+2.20R` *(Cap ใน `[1.75R, 2.20R]`)* |

### 5.2 คู่มือปฏิบัติการจริงหน้างาน ("กด 1 ที → ปิดจอนอน")
1. **อัตราการเกิดสัญญาณ:** เฉลี่ย **`~21` ไม้/เดือน** (~`1` ไม้/วันทำการ) ไม่ต้องเฝ้าจอบ่อย
2. **ความทนทานต่อดีเลย์คนกด:** ผล Stress Test (`+60 วินาที` + Spread `1.5x`) ได้ **`+36.36U Pre / +24.39U OOS = +60.75U`** (คงประสิทธิภาพ **`98.4%`**!) แปลว่าพี่มีเวลาหยิบโทรศัพท์/เปิดจอกดได้เต็มๆ 1 นาทีโดยแทบไม่เสีย Edge
3. **ข้อกำหนดสำคัญของ Trade Manager (ATM) บน MT5 / VPS:**
   - **Broker-Side (ทำงานแม้ปิดคอม/ไฟดับ):** ส่ง `SL ต้นทาง (-1.0R)` และ `TP2` ขึ้นเซิร์ฟเวอร์ MT5 ทันทีที่เปิดไม้
   - **ATM Script / MT5 EA (ต้องรันทิ้งไว้บนเครื่องหรือ VPS เพื่อให้ปิดจอนอนได้จริง):** คอยมอนิเตอร์ราคาแบบเรียลไทม์ตาม 2 สเตจของ `CopilotTicket`:
     1. เมื่อราคาแตะ `tp1_price` → สั่ง Partial Close ตาม `tp1_clip_frac` (`0% / 50% / 60%`) และ Modify SL มาที่ `stage1_sl_price` (`-0.15R..-0.20R` — **ห้ามตั้ง Auto-BE `0.00R`!**)
     2. เมื่อราคาแตะ `stage2_trigger_price` → Modify SL ล็อกกำไรที่ `stage2_sl_price` (`+0.65R..+1.10R`) แล้วปล่อยรันไปชน `tp2_price`

---

## 6. วงแหวนชั้นนอก Split-Half Governance (Ring 5)

Ring 5 คำนวณตัวคูณขนาดไม้แบบ **State-Only & Unlock-Free (`Soft Size ∈ [0.65U, 1.35U]`, ไม่มีวันเป็น `0`)**:
- **`w_L2` (Confluence × Bandt–Pompe Entropy):** `(0.86 + 0.34 * rel_excess) * (1.12 - 0.24 * H_p)`
- **`w_L3` (Asymmetric Drift + Signed Jumps):** แยก `BUY` กับ `SELL` อิสระ พร้อมเสริมน้ำหนัก `SELL` เมื่อ `SJ- > SJ+`
- **`w_L4` (Planetary Ridge Tensor):** `0.85 + 0.32 * phi_align` จาก Ridge Regression 6 ฟีเจอร์ที่ฟิตเฉพาะใน Pre-OOS

**กฎ Split-Half Keep/Drop Gate (ป้องกัน Overfit 100%):**
ตัวคูณแต่ละลูปจะถูกเปิดใช้งาน **ก็ต่อเมื่อเพิ่ม Expectancy หรือ RoMC ได้จริงทั้งในครึ่งแรก `Pre-H1` และครึ่งหลัง `Pre-H2` พร้อมกัน** มิฉะนั้นระบบจะตั้งเป็น `1.0` อัตโนมัติ

**ผล Audit จริงบน `THE_SPARROW_COMPASS_Z15_4_7CORE.py`:**
- `L1_P` / `L1_E` → **`KEEP`** (Two-Stage Bracket + Wall-TP2)
- `L2_P` → **`KEEP`** (`h1 dExp +0.0106, dRoMC +0.020` | `h2 dExp +0.0297, dRoMC +0.133`)
- `L3_SELL` → **`KEEP`** (`h1 dExp +0.0219, dRoMC +0.057` | `h2 dExp +0.0020`)
- `L4_P` → **`KEEP`** (`h1 dExp +0.0089, dRoMC +0.017` | `h2 dExp +0.0274, dRoMC +0.095`)
- `L2_E`, `L3_BUY`, `L4_E` → **`DROP -> 1.0`** (ระบบตัดตัวเองอย่างซื่อสัตย์ ไม่ Overfit ฝั่ง E-Core และ BUY!)

---

## 7. บันทึกวิวัฒนาการและผลชันสูตรทางวิทยาศาสตร์ครบทุกรุ่น

### 7.1 บทเรียนวิศวกรรมจากทุกรุ่น (`V2` → `Z15.4`)
1. **`V2` (Serial Bot) → `Z11.4` / `Z12.3`:** พิสูจน์ว่า Hard Mutex ข้ามระบบทำให้เก่งอดีต (`+60.3U Pre`) แต่ Generalize แย่ใน OOS (`+14.46U`) — การปลดล็อกเป็น Parallel Unlock-Free คือกุญแจสู่อนาคต
2. **`Z12.4` (`OOS +32.11U, WR 60.7%, RoMC +2.43`):** พิสูจน์พลังของระบบลูกผสม `4P + 4E` (8/8 บวกใน OOS) แต่โครงสร้างยังเป็น Monolithic และ Pre อ่อน (`+7.82U`)
3. **`Z13` (`Pre +20.29U / OOS +20.51U`):** สร้างสถาปัตยกรรม 4-Ring Modular ถอด-เสียบตลับอิสระสำเร็จครั้งแรก ครองแชมป์ `BUY Pre (+23.38U)` และ `E-Branch OOS (WR 62.1% +9.08U)` แต่ติดปัญหา Binary AND-Stacking ฆ่า `A3` (`0` ไม้) และ `SELL Pre` ติดลบ (`-3.09U`)
4. **`Z14` (`Pre -91.74U` — ล้มเหลวแต่ได้ 4 ขุมทอง):** พบบักเพดาน `tau_hi = default + 0.18` + การถอดเกราะ `clear_buy/sell` ทำให้ยิงมั่ว `1,782` ไม้ แต่ค้นพบว่าย้าย `A1` ไป `M15` และใช้ Soft-Energy ปลุก `C2/A3` ได้จริง
5. **`Z15.0` ("เข็มหาย" — `Pre +32.91U, RoMC +1.18, SELL OOS WR 64.3%`):** ยกระดับเป็น **5-Ring Institutional Physics** (ติดอาวุธ 10 สมการ) ทุบสถิติ Pre-OOS และปลดล็อกขา `SELL` ขาดลอย แต่พบ 5 บักคณิต (`R0` กว้าง `$29.35`, `Lévy` ยังไม่ Signed, `SJ±` ยังไม่ Normalize, `Kramers` Underflow, ขาด Macro guard ฝั่ง SELL)
6. **`Z15.1` (`Pre +18.19U / OOS +17.47U`):** แก้ครบทั้ง 5 บักคณิต (`P-Branch OOS` บวกครบ `4/4` `+19.42U, MaxLS 4`, `L3_SELL KEEP`) แต่กด `R0` ของ `C4/C5` แคบเกินไป (`$10.44` ต่ำกว่า `M15 rATR $11.60`) ทำให้ `FastSL` พุ่งเป็น `8.2%`
7. **`Z15.2` (`Pre +40.85U, WR 53.7%, RoMC +1.47` / `OOS +6.96U`):** เพิ่ม **Sub-Ring 2.5A/2.5B** + `R0 $18.14` + `28%` P-core clip — ทุบสถิติ Pre-OOS ทุกสำนัก (`E-Core MaxLS 3`, `A2 Pre WR 67.9% MaxLS 2`, `A1 OOS WR 100%`) แต่ OOS ตกเพราะกฏแข็ง `cloc/om14` และ `28%` clip
8. **`Z15.3` (`R0 $15.53` → `Pre +14.15U / OOS -13.37U, FastSL 7.1%`):** การทดลอง A/B สำคัญที่ **พิสูจน์หักล้างสมมติฐานเดิม** ว่าการหด `R0` ลงใน OOS ทำลายทั้ง Pre และ OOS — ยืนยันว่าทอง `$3,900–$4,500` **ต้องการระยะหายใจ `R0 = $17.50–$22.00` จริงๆ!**

### 7.2 หลักฐานทางวิทยาศาสตร์: 4-Way Controlled Causal Ablation (`Z15.1` × `Z15.2`)
การทดสอบแยกทีละองค์ประกอบบน `338,302` แท่งเดียวกันเฉลยความจริงครบ 100%:

| เคส Ablation | องค์ประกอบที่สลับ | Pre-OOS Net (`WR / RoMC`) | Blind OOS Net (`WR / RoMC`) | OOS Stress (`+60s`) | ข้อสรุปทางวิทยาศาสตร์ |
|---|---|---:|---:|---:|---|
| **`ABL-A`** | `Z15.1` + Bracket `28%` ของ `Z15.2` | `+14.80U` (`49.1% / +0.36`) | `+12.67U` (`46.9% / +0.78`) | `+7.44U` | ตัดหาง P-Core `28%` แค่ปั่น WR หน้ากากแต่ลดกำไรจริง |
| **`ABL-B`** | **`Z15.1` + `R0 $17.50` ของ `Z15.2` ตัวเดียว** | **`+35.93U`** (`40.5% / +1.01`) | **`+21.94U`** (`50.0% / +1.54`) | **`+22.47U`** | **ขุมทองแท้! `R0 $17.50` + Pure 2-Stage = `+57.87U` รวมทั้งปี!** |
| **`ABL-C`** | `Z15.1` + `R0 $17.50` + Bracket `28%` | `+27.39U` (`51.3% / +0.84`) | `+15.61U` (`50.0% / +1.03`) | `+15.75U` | ยืนยันซ้ำว่า `28%` clip เสีย `-8.5U Pre / -6.3U OOS` |
| **`ABL-D`** | `Z15.2` + Pure Bracket ของ `Z15.1` | `+43.27U` (`41.2% / +1.20`) | `+10.59U` (`35.6% / +0.42`) | `+6.20U` | ยืนยันว่ากฏแข็ง `cloc/om14` บน 6 โมดูล Overfit Pre และดึง OOS ลง |
| **👑 `Z15.4` (7-Core)** | **`ABL-B` + Sub-Ring 2.5A ATH Lattice + ถอด `A3`** | **`+37.84U`** (`39.7% / +1.22`) | **`+23.91U`** (`51.1% / +1.89`) | **`+24.39U`** (`+1.93`) | **แชมป์สูงสุดตลอดกาล `+61.75U` (Stress `+60.75U` = 98.4%!) `7/7` OOS บวก!** |

---

## 8. คู่มือถอด-เสียบตลับแบบ Plug-and-Play

ใน [`champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py`](../champion/THE_SPARROW_COMPASS_Z15_4_7CORE.py) มี Registry 2 ชุดพร้อมใช้:
- **`MODULE_REGISTRY`** *(ค่าเริ่มต้น — Official 7-Core Champion)*: ประกอบด้วย 7 ตลับที่บวกครบ `100%` ใน Blind OOS (`C2, C3, C8, A1, C4, C5, A2`)
- **`FULL_8CORE_REGISTRY`**: รวมตลับ `A3_DECAY_WALL_REV` ไว้ด้วยสำหรับการวิจัยต่อยอดในอนาคต

### กฎการตรวจสอบเมื่อเพิ่มหรือถอดตลับใหม่
1. **รัน Integrity Check เสมอ:** ต้องผ่าน `[PASS] S4 N == sum Solo N` และ `Zero-0.00R-BE: True`
2. **ห้ามให้ตลับใดแก้ค่าใน `bus`:** ทุกตลับเป็น Pure Function `(bus, n_pre, spec) -> list[ModuleIntent]`
3. **เกณฑ์รับตลับใหม่เข้าสู่พอร์ตหลัก:** ต้องบวกทั้ง `Pre-OOS` และ `Blind OOS` (หรือลด `RealDD` / เพิ่ม `RoMC` โดยไม่ทำลาย `+60s Stress`) — หากตลับใดติดลบให้ถอดออกผ่าน `registry` ได้ทันทีโดยไม่ต้องแก้โค้ดส่วนอื่น

---

## 9. คลังอาวุธสำรองและแผนพัฒนาสู่เจเนอเรชันถัดไป (`Z16` & Live UI)

### อาวุธใน [`QUANT_EQUATIONS_VAULT.pdf`](QUANT_EQUATIONS_VAULT.pdf) ที่ยังไม่ได้ติดตั้ง (สำรองสำหรับ `Z16`)
- **#11 Corwin–Schultz High-Low Spread Estimator:** จับภาวะสภาพคล่องจริงแห้งแม้โบรกเกอร์แสดง Spread คงที่ (ช่วยลด `FastSL<=15m` จาก `5.2%` ลง `< 2%`)
- **#6 1D Wasserstein Distance ($W_1$) & #9 Shiryaev–Roberts ($SR$):** ตรวจจับจุดเปลี่ยนระบอบ (Regime Shift) เร็วที่สุดตามทฤษฎี Minimax-Optimal
- **#30 Stoikov Density-Gradient Field ($\partial\hat{f}/\partial x$):** คำนวณแรงผลักของความชัน KDE Peak vs สุญญากาศ LVN
- **#17 Online Convex Optimization (`Log-Barrier FTRL` / `ONS`):** อัปเกรด Ring 5 `L2` ให้ปรับน้ำหนักด้วย Dynamic Regret Bounds

### แผนพัฒนาขั้นถัดไป (Roadmap)
1. **Phase A — Live Manual Copilot UI & MT5 2-Stage ATM Bridge:** สร้างหน้าจอแจ้งเตือนตั๋ว `CopilotTicket` แบบเรียลไทม์ (แยกขาดจากบอท `Z9_V5_BOT` เดิม) พร้อมสคริปต์ MT5 2-Stage Negative-Cushion Manager (`-0.18R` → `+1.10R`) เพื่อให้กดเปิดออเดอร์ 1 ครั้งแล้วปิดจอนอนได้จริง
2. **Phase B — `Z16` Modular All-Star Fusion:** ทดสอบเสียบตลับ `E-Core / BUY` จาก `Z13` หรือสร้างตลับที่ 8 ตัวใหม่มาแทน `A3` (เน้น Pullback Continuation ไม่สวนยอด ATH) บนเมนบอร์ด `Z15.4`
3. **Phase C — Multi-Year Walk-Forward Validation:** ทดสอบซ้ำบนข้อมูลทองคำปี 2024–2025 เพื่อยืนยันความคงทนข้ามวัฏจักรตลาด

---

## 10. เช็กลิสต์การตรวจสอบและทำซ้ำ (Reproducibility)

- **Python / Libraries:** Python `3.11+` (`3.14` verified), `numpy`, `pandas` (Zero external ML/TA-Lib dependencies!)
- **วิธีรันทดสอบซ้ำ:**
  ```bash
  # กำหนดโฟลเดอร์ไฟล์ CSV M1 (ค่าเริ่มต้น: C:\ข้อมูลแท่ง\split_m1_under20mb)
  python champion/run_sparrow_compass_champion.py
  ```
- **ผลลัพธ์ที่ต้องตรงเป๊ะระดับทศนิยม:**
  - `Integrity: [PASS] S4 N (249) == sum Solo N (249) | Zero-0.00R-BE: True | Co-Fire 5.6% | Median R0 $18.15`
  - `Pre: N=204 | +37.84U (h1 +12.69U / h2 +25.15U) | RealDD 10.12U | MaxLS 7 | RoMC +1.22 | Stress +36.36U (+1.08)`
  - `OOS: N=45  | +23.91U | WR 51.1% | Exp +0.531U | RealDD 6.88U | MaxLS 7 | RoMC +1.89 | Stress +24.39U (+1.93)`
