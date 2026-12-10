# คำสั่งงานวิจัย Phase 3 (Final Optimization & Model Artifacts) — สำหรับ DeepSeek

> **โฟลเดอร์งาน Phase 3**: `F:\XAUUSD_AI_Suite\research_hub\phase3\`  
> **โฟลเดอร์ผลลัพธ์**: `F:\XAUUSD_AI_Suite\research_hub\phase3\results\`  
> **อ้างอิง Phase 2**: `F:\XAUUSD_AI_Suite\research_hub\phase2\results\PHASE2_FINAL_MASTER_SUMMARY.md`  
> **ข้อมูลดิบ**: `C:\ข้อมูลแท่ง\` (`XAUUSD_M5.csv`, `M15`) + MT5  
> **Python**: `F:\XAUUSD_AI_Suite\venv\Scripts\python.exe`

---

## กฎเหล็ก
1. **Closed-Bar Causal / Walk-Forward Out-of-Sample Only** (ห้าม Data Leakage ระหว่าง Feature Selection กับ Holdout)
2. **Zone-Only Strictly**: รายงานและการจำลองใช้เพื่อประเมินคุณภาพโซนเท่านั้น ห้ามแก้ไฟล์ใน `F:\XAUUSD_AI_Suite\app\` โดยพลการ
3. **ประหยัด Token**: เซฟตาราง/รายงานเต็มลงไฟล์ใน `phase3\results\` เท่านั้น ในแชทสรุปผลสั้นๆ ไม่เกิน 12 บรรทัด

---

## โจทย์วิจัย Phase 3 (4 งานหลัก)

### งานที่ 1: Ablation Study & Unified Gate Optimization
- ใช้ OOS Holdout ทดสอบรวมสัญญาณ Tier A จาก Phase 2 (`HGB_prob`, `DXY_SR_PROJ`, `M15 Mitigation <= 50%`, `Fakey/3-Bar`, `Pin Bar`, `SNAP_1`, `Δ SURGE`, `Cascade`, `Stuck bar 1`)
- วัด **Incremental Lift** ทีละตัวว่าเมื่อมีตัวอื่นอยู่แล้ว ตัวไหนยังเพิ่ม `bounce_2_atr` ได้จริง และตัวไหนซ้ำซ้อน (redundant)
- สรุปชุดกฎที่ **"สั้น คม ไม่ซ้ำซ้อน"** ที่สุดสำหรับ M5 และ M15

### งานที่ 2: ยืนยัน Negative Filters (Salvage List จาก Phase 2)
- ทดสอบ **Trendline Swept (`TL_SWEPT`)** เป็น Negative Filter อย่างเป็นทางการบน M5 และ M15 (OOS + 5-fold Walk-Forward)
- ทดสอบ **M15 ATR Compression (`ATR <= 1.25× median`)** บน OOS + 5-fold Walk-Forward

### งานที่ 3: Net Expectancy & Monte Carlo Stress Test (หัก Spread & Commission จริง)
- จำลองผลลัพธ์บน Out-of-Sample 40% ท้ายสุด โดยหักต้นทุนเทรดจริง (เช่น Spread `$0.24` + Slippage `$0.06`)
- เปรียบเทียบ: **Baseline ทุกโซน** vs **HGB Top 20%** vs **HGB Top 20% + Trigger - Negative Filters**
- รัน Monte Carlo (1,000 รอบ) รายงาน **Net Win Rate, Net Expectancy (ATR), Net Profit Factor, Max Drawdown**

### งานที่ 4: สร้าง Artifacts พร้อมใช้งานจริง (เซฟไว้ใน `phase3\results\artifacts\`)
1. เทรนและบันทึก **`hgb_bounce_2atr_m5.joblib`** และ **`hgb_bounce_2atr_m15.joblib`** (พร้อม `hgb_features_schema.json`) จาก `C:\ข้อมูลแท่ง` (คุม calibration + metadata ครบ)
2. สร้าง **`zone_llm_train_v3.jsonl`** และ **`zone_llm_test_v3.jsonl`** (Zone-Only, ใช้ Schema v3 + Label อิง `bounce_2_atr`, แบ่งตามเวลา 80/20 ห้าม Leak) พร้อมให้ `train_zone_llm_unsloth.py` รันเทรนได้ทันที

### งานที่ 5: Accuracy Deep-Dive (ยกระดับความแม่นยำสูงสุด)
- **Threshold Sweep (`Top 5% / 10% / 15% / 20% / 30%`)**: วัดความแม่นยำจริงของ `HGB` ในแต่ละระดับความมั่นใจ เพื่อหาจุดสมดุลระหว่าง "แม่นที่สุด" กับ "จำนวนโซนต่อสัปดาห์"
- **False-Positive Error Analysis**: ผ่าวิเคราะห์โซนที่ `HGB` มั่นใจสูง (Top 20%) แต่ **ทะลุพัง** ว่ามีลักษณะร่วมอะไร (เช่น สวนเทรนด์ใหญ่, ช่วงเวลา, Volatility, แท่งเทียน) เพื่อหาทางอุดรอยรั่ว
- **Ensemble Check (`HGB + MLP`)**: ทดสอบว่า `0.65×HGB + 0.35×MLP` ให้ AUC / Precision@Top10-20% สูงกว่า `HGB` เดี่ยวอย่างมีนัยสำคัญหรือไม่

### งานที่ 6: High-Accuracy Market Signals (4 สัญญาณเพิ่มความแม่นยำใหม่)
- **HTF–LTF Nested Zone (`M5` ซ้อนใน `H1/H4`)**: วัดว่าโซน M5 ที่เกิดซ้อนอยู่ภายในโซน H1/H4 สดๆ มีอัตราเด้ง `≥ 2×ATR` สูงกว่า M5 เดี่ยวๆ กี่ pp (OOS + WF 5 Folds)
- **PDH/PDL & PWH/PWL Sweep Reclaim**: วัดว่าโซน M5/M15 ที่เกิดหลังราคากวาด High/Low วันก่อนหน้าหรือสัปดาห์ก่อนหน้าแล้วกลับเข้ากรอบ เด้งแม่นกว่าโซนทั่วไปกี่ pp
- **Volume Profile (`POC / HVN / LVN`)**: วัดว่าโซนที่ทับซ้อนกับ HVN/POC เทียบกับ LVN แบบไหนเด้งจริงสูงกว่ากันบนข้อมูล 50,000 แท่ง
- **London Gold Fix (`10:30` & `15:00` UTC)**: วัดอัตราเด้งของโซนที่เกิด/ถูกทดสอบในช่วง `±30 นาที` รอบ London Fix เทียบเวลาอื่น

---

## ไฟล์ที่ต้องส่งมอบใน `F:\XAUUSD_AI_Suite\research_hub\phase3\results\`
- `PHASE3_FINAL_REPORT_TH.md`
- `phase3_summary.json`
- `artifacts\hgb_bounce_2atr_m5.joblib`, `hgb_bounce_2atr_m15.joblib`, `hgb_features_schema.json`
- `artifacts\zone_llm_train_v3.jsonl`, `artifacts\zone_llm_test_v3.jsonl`
