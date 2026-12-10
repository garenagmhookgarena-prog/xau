# คำสั่งงานวิจัยกลาง Phase 2 (สำหรับ DeepSeek) — XAUUSD AI Suite

> **โฟลเดอร์งานวิจัย Phase 2**: `F:\XAUUSD_AI_Suite\research_hub\phase2\`  
> **โฟลเดอร์ผลลัพธ์**: `F:\XAUUSD_AI_Suite\research_hub\phase2\results\`  
> **อ้างอิง Phase 1 ที่ทำเสร็จแล้ว**: `F:\XAUUSD_AI_Suite\research_hub\results\RESEARCH_SUMMARY_TH.md`  
> **โปรเจกต์หลัก (ห้ามแก้พัง)**: `F:\XAUUSD_AI_Suite\app\` (คู่มือระบบ: `F:\XAUUSD_AI_Suite\PROJECT_MASTER_GUIDE.md`)  
> **ข้อมูลดิบ**: `C:\ข้อมูลแท่ง\` (`XAUUSD_M5.csv`, `M15`, `H1`, `H4`, `D1`) + MT5 (`XAUUSDm`, `DXYm`, `XAGUSDm`, `USDJPYm`)  
> **Python**: `F:\XAUUSD_AI_Suite\venv\Scripts\python.exe`

---

## กฎเหล็กห้ามละเมิด (Strict Rules)
1. **Timezone & Causality**: แปลงเวลา CSV/MT5 จาก EET/EEST (EU DST) เป็น UTC ให้ถูกต้อง (อ้างอิงวิธีใน Phase 1), ใช้ Closed-Bar Causal เท่านั้น และแบ่ง **Walk-Forward Out-of-Sample** ตามเวลาจริง
2. **Zone-Only & Honest Proxy**: วัดผลความแข็งแรง/อัตราการเด้งของโซนเท่านั้น (ไม่มี Entry/SL/TP/RR อัตโนมัติ) และระบุ Proxy ชัดเจนเสมอ
3. **ใช้เป้าหมาย `≥ 2×ATR` ควบคู่กับ `2R`**: เพื่อป้องกันอคติ "โซนแคบถึง 2R ง่ายกว่าโซนกว้าง"
4. **ห้ามแก้ทับ `app/` โดยพลการ**: ให้วิจัยและเซฟผลลัพธ์ลง `F:\XAUUSD_AI_Suite\research_hub\phase2\results\` เท่านั้น (รอผู้ใช้อนุมัติก่อนนำข้อที่ชนะ OOS ไปใช้ใน `app\`)
5. **ประหยัดโควต้า (Batch Mode)**: ให้ทำเฉพาะ **ชุด (Batch)** ที่ผู้ใช้สั่งในรอบนั้นๆ พร้อมสรุปตาราง 95% CI, p-value, และป้าย `PROPOSED` / `NOT SUPPORTED`

---

## รายการวิจัย Phase 2 ทั้งหมด (6 ชุด / 26 หัวข้อ)

### ชุดที่ 1 — ยกระดับโมเดลและระบบหลัก (`Batch 1`)
1. **HGB ทาย `bounce ≥ 2×ATR`**: เทรน `HistGradientBoosting` (Walk-Forward 5 Folds บน M5 50,000 แท่ง) โดยเปลี่ยน Target จาก `mfe_r` เป็น `bounce_2_atr` เพื่อตัดอคติความกว้างโซน
2. **แยก `Pre-Zone Score` vs `Live Touch Trigger`**: วัดความแม่นยำเมื่อรวม `Pre-Zone` (`HGB + DXY_SR_PROJ + M15 Mitigation <= 50%`) เข้ากับ `Touch Trigger` (`Δ SURGE` / ไม่เป็น `SPIKE >= 2×ATR`)
3. **เตรียม Schema อัปเกรด `xauusd-zone-llm`**: ออกแบบ Dataset/Prompt ตัวอย่างที่รวม Feature ใหม่ (`HGB_prob`, `DXY_SR_PROJ`, `Approach`, `Δ SURGE`)
4. **Tick-Rule Delta Collector**: ออกแบบโครงสร้างไฟล์/สคริปต์เก็บ Tick-Rule Delta สะสมรายวันจาก MT5 เพื่อทดแทน Proxy ในอนาคต

### ชุดที่ 2 — โครงสร้างตลาด & สินทรัพย์ร่วม (`Batch 2`)
5. **Cross-Metal & Multi-Currency SMT**: ดึง `XAGUSDm` และ `USDJPYm` จาก MT5 (ถ้ามี) เทียบกับ `XAUUSDm + DXYm` วัด OOS lift ของ Cross-Metal SMT
6. **Market Regime Switching**: แยกตลาด `TRENDING` vs `RANGING` (ADX / Efficiency Ratio) วัดว่าโซนตามเทรนด์ vs สวนเทรนด์ต่างกันกี่ pp ในแต่ละ Regime
7. **Draw on Liquidity Mapping**: วัดระยะทางจากโซนถึงเป้าหมายสภาพคล่องฝั่งตรงข้าม (`EQH/EQL`, `PDH/PDL`) ว่ามีผลต่อโอกาสวิ่ง `≥ 2×ATR` หรือไม่
8. **Live Zone Accuracy Scoreboard**: ออกแบบตัวตรวจความแม่นยำย้อนหลัง 7–14 วันล่าสุดของระบบ

### ชุดที่ 3 — จุลภาคตลาด & วินัย (`Batch 3`)
9. **Abnormal Spread Guard**: วัดผลกระทบช่วง `spread > 2.5×ค่าเฉลี่ย` ต่อการทะลุโซน M5
10. **Equal-Tick Bars (1,000 ticks/แท่ง)**: ทดสอบบน MT5 Ticks ว่าโซนบน Equal-Tick Bars แม่นกว่า/เสริม M5 ได้จริงหรือไม่
11. **Sweep Snapback Speed**: วัดความเร็วดีดกลับหลัง Sweep (ปิดกลับใน 1 แท่ง vs แช่ 2–3 แท่ง)
12. **Asian Range Compression (`< 25% ADR`)**: วัดอัตรา Fakeout / ทิศทางวันเมื่อกรอบ Asian แคบผิดปกติ
13. **Overtrade / Tilt Guard**: สเปกการแจ้งเตือนเมื่อแพ้ติดกัน ≥ 2–3 ไม้ (เฉพาะฝั่ง UI เตือน)

### ชุดที่ 4 — พฤติกรรมเฉพาะทองคำ (`Batch 4`)
14. **Extreme vs Inducement Zone**: เมื่อมีโซนเรียงซ้อนกัน ≤ `1.0×ATR` — วัดว่าโซนชั้นแรกโดนกวาดเพื่อไปเด้งที่โซนล่างสุด (Extreme) บ่อยกี่ %
15. **Zone Domino / Cascade Filter**: หลังโซนพังติดกัน 2 โซนซ้อน — โซนถัดไปมีอัตราเด้งเหลือเท่าไหร่
16. **Psychological Round Numbers (`xx00 / xx50 / xx25`)**: วัดความต่างของโซนที่อยู่ใกล้เลขกลม `±$2`
17. **Day-of-Week Bias**: วัดอัตราเด้ง M5/M15 แยกวันจันทร์ / อังคาร–พฤหัส / ศุกร์

### ชุดที่ 5 — เวลา, แท่งเทียน & บริหารกำไร (`Batch 5`)
18. **Time-to-Bounce**: วัดว่าโซนที่แช่อยู่ในโซนนาน `> 6–8 แท่ง` โดยไม่ดีด โอกาสรอดเหลือเท่าไหร่
19. **Touch Candle Shape**: เทียบ Pin Bar (ไส้ ≥ 60%) vs Engulfing vs Doji ที่ขอบโซน
20. **ATR Squeeze Before Touch**: วัดผลเมื่อ ATR(14) ต่ำสุดในรอบ 50 แท่งก่อนเข้าโซน
21. **Post-News Cool-down**: หลังแท่งกระชาก `≥ 3×ATR` — วัดโซนที่เกิดใน 15 นาทีแรก vs 30–60 นาทีถัดไป
22. **Partial-TP vs Full-TP Simulation**: จำลองบน `MFE/MAE` จริง เทียบปิดหมด `1.5×ATR` vs แบ่งปิด 50% ที่ `1×ATR` + กันทุนรัน `2.5×ATR`

### ชุดที่ 6 — Trendline & Price Action (`Batch 6`)
23. **Trendline Touch #3 vs Trendline Sweep**: ลาก Trendline Causal จาก 2 Swing — วัดชนครั้งที่ 3 เด้ง vs โดนกวาดไปเด้งที่ Zone ด้านหลัง
24. **Quasimodo (QM) Pattern**: วัด OOS Win Rate ของ QM เทียบกับโซน Demand/Supply ทั่วไป
25. **Fakey (Inside Bar Fakeout) & 3-Bar Reversal**: วัดเมื่อเกิด Price Action ยืนยันที่ขอบโซน vs เข้าทันที
26. **Trendline Slope**: วัดผลความชันของ Trendline ต่ออัตราการเด้งและการเบรก

---

## รูปแบบไฟล์ที่ต้องส่งมอบใน `F:\XAUUSD_AI_Suite\research_hub\phase2\results\`
- `PHASE2_BATCH_<N>_SUMMARY.md` (รายงานสรุปภาษาไทยของ Batch นั้นๆ + ตาราง 95% CI + `PROPOSED` / `NOT SUPPORTED`)
- `phase2_batch_<N>.json` (ตัวเลขดิบ)
