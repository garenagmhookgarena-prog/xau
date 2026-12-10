# คำสั่งงานวิจัยกลางสำหรับ DeepSeek (XAUUSD AI Suite)

> **โฟลเดอร์งานวิจัย**: `F:\XAUUSD_AI_Suite\research_hub\`  
> **โปรเจกต์หลัก (ห้ามแก้พัง)**: `F:\XAUUSD_AI_Suite\app\` (อ่านคู่มือระบบหลักได้ที่ `F:\XAUUSD_AI_Suite\PROJECT_MASTER_GUIDE.md`)  
> **ข้อมูลดิบสำหรับทดสอบ**: `C:\ข้อมูลแท่ง\` (`XAUUSD_M5.csv`, `XAUUSD_M15.csv`, `XAUUSD_H1.csv`, `XAUUSD_H4.csv`, `XAUUSD_D1.csv`)  
> **Python Environment**: `F:\XAUUSD_AI_Suite\venv\Scripts\python.exe` (มี PyTorch + CUDA, NumPy, Pandas, scikit-learn, MetaTrader5 ครบ)

---

## กฎเหล็กห้ามละเมิด (Strict Rules)
1. **No Lookahead / No Data Leakage**: ทุกการทดสอบต้องใช้เฉพาะแท่งที่ปิดแล้ว (Closed-Bar Causal) และแบ่ง **Walk-Forward / Out-of-Sample** ตามเวลาจริงเท่านั้น
2. **Zone-Only Strictly**: วัดผลความแข็งแรง/อัตราการเด้งของโซนเท่านั้น ห้ามสร้างสัญญาณซื้อขายอัตโนมัติหรือ Entry/SL/TP/RR ในระบบหลัก
3. **ห้ามแก้ทับไฟล์ UI/เทรดเดิม**: เขียนสคริปต์วิจัยและผลลัพธ์ทั้งหมดไว้ใน `F:\XAUUSD_AI_Suite\research_hub\` (และเซฟรายงานลง `F:\XAUUSD_AI_Suite\research_hub\results\`) ห้ามแก้ไข `footprint_dashboard.py` หรือระบบเทรด Manual โดยไม่ได้รับอนุญาต

---

## โจทย์วิจัย 7 ข้อที่ต้องรันบน `C:\ข้อมูลแท่ง\` และ MT5 (`XAUUSDm` + `DXYm`)

### การทดลองที่ 1: ทดสอบสัญญาณซ้อนหลายชั้น (Multi-Confluence)
- รันบน `C:\ข้อมูลแท่ง\XAUUSD_M5.csv` (≥ 20,000 แท่ง) และ `XAUUSD_M15.csv` (≥ 15,000 แท่ง) (เริ่มจากตรวจสอบ/รัน `F:\XAUUSD_AI_Suite\app\test_raw_csv_tuning.py`)
- วัดอัตราเด้ง **≥ 1:1R** และ **≥ 1:2R** (Out-of-Sample) เมื่อโซนมี `ICT_OB`, `OTE 62–79%`, `ICT_IFVG`, `Wyckoff` ซ้อนกัน 1 / 2 / 3+ เงื่อนไข

### การทดลองที่ 2: DXY แปลงราคา + Delta (`Δ SURGE / Δ FLIP2`) + Session
- ใช้ข้อมูล MT5 (`XAUUSDm` + `DXYm`) ร่วมกับ `engines/intermarket_dxy.py` (`project_dxy_sr_to_xau`) และ Tick-Rule Delta
- วัดว่าโซนที่ตรงกับราคาที่แปลงมาจาก DXY (`DXY_SR_PROJ`) + มี `Δ SURGE` / `Δ FLIP2` ในช่วง `Asian / London / NY` เด้งดีกว่าโซนปกติกี่ %

### การทดลองที่ 3: ทดสอบระดับการเจาะโซน (`Mitigation %`)
- แบ่งกลุ่มโซนที่โดนเจาะไปแล้ว `0–25%`, `25–50%`, `50–75%`, `> 75%` เพื่อหาจุดตัดว่าเจาะเกินกี่ % ควรลดเกรดหรือตัดทิ้ง

### การทดลองที่ 4: ทดสอบอายุโซน (`Time Decay`)
- วัดอัตราการเด้งแยกตามอายุโซน M5/M15 (`1–4 ชม.`, `4–12 ชม.`, `12–24 ชม.`, `> 24 ชม.`) เพื่อหาค่า `Max Age` ที่เหมาะสมที่สุด

### การทดลองที่ 5: ทดสอบความเร็วตอนราคาวิ่งเข้าโซน (`Approach Speed`)
- เปรียบเทียบจังหวะราคา **ไหลซึมเข้าโซนช้าๆ** กับ **แท่งพุ่งแรง ≥ 2x ATR อัดเข้าโซน** ว่าแบบไหนเด้งกลับดีกว่าและแบบไหนทะลุบ่อยกว่า

### การทดลองที่ 6: ทดสอบผลกระทบช่วงเวลาเปิดตลาด NY (`08:30 / 09:30 NY`)
- วัดว่าโซน M5 ที่ถูกทดสอบในช่วง `±30 นาที` รอบ `08:30` และ `09:30 NY` โดนกวาด Stop Hunt / ทะลุบ่อยกว่าช่วงเวลาอื่นกี่ %

### การทดลองที่ 7: เปรียบเทียบโมเดลคัดโซน 3 แบบ (Walk-Forward Out-of-Sample บน 50,000 แท่ง)
- เปรียบเทียบ **1) Adaptive Linear (ตัวปัจจุบัน)** vs **2) Shallow Neural Network (PyTorch MLP 1–2 ชั้น + Dropout + Weight Decay บน RTX 3060 Ti)** vs **3) HistGradientBoosting / Tree-based**
- รายงานค่า Spearman Correlation, Precision @ Grade A/A+, Bounce@1:2R และ Fold Stability บน Out-of-Sample ครบทุก Fold

---

## สิ่งที่ต้องส่งมอบใน `F:\XAUUSD_AI_Suite\research_hub\results\`
1. ไฟล์รายงานสรุป `RESEARCH_SUMMARY_TH.md` (ภาษาไทย อ่านง่าย มีตารางตัวเลข OOS จริงครบทั้ง 7 การทดลอง)
2. ไฟล์ผลลัพธ์ JSON/CSV ดิบ (`benchmark_summary.json`)
3. ข้อเสนอแนะการปรับพารามิเตอร์ที่พิสูจน์แล้วว่าชนะ OOS จริง (พร้อมรอผู้ใช้อนุมัติก่อนนำไปอัปเดตใน `app\`)
