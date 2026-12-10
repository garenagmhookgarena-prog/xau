# ชุดคำสั่งสั่งงานเต็มระบบ (เน้น M5 / M15 + ข้อมูลดิบ + สลับโมเดล)

## 1. คำสั่งในช่อง `Ask AI` (บนกราฟ / แผงขวา / MT5)
- **สลับโมเดล AI:**
  - `model qwen3.5:4b` (ค่าเริ่มต้น — แม่นยำ เร็ว 2–4 วิ)
  - `model qwen3:8b` (ฉลาดขึ้น ทันรอบ 1 นาที)
  - `model xauusd-zone-llm` (โมเดล Unsloth ที่เทรนเอง)
- **ควบคุมระบบ & กราฟ:**
  - `refresh` — สแกนข้อมูล MT5 + คำนวณโซน/แนวโน้มและให้ AI วิเคราะห์ใหม่ทันที
  - `tf M1` / `tf M5` / `tf M15` / `tf H1` / `tf H4` — สลับ Timeframe
  - `replay` — เข้าโหมด Backtest / Bar Replay (เทรดจำลอง)
  - `live` — กลับโหมด Live MT5
  - `minscore 70` — ปรับคะแนนขั้นต่ำของโซน
- **ถามวิเคราะห์จากข้อมูลดิบ M5 / M15 (Zone-Only):**
  - `สรุปแนวโน้ม M5 และ M15 ตอนนี้`
  - `โซน ★BOUNCE ใน M5/M15 ตัวไหนเด่นสุด`
  - `มีสัญญาณ Sweep หรือ Delta ขัดแย้งใน M5 ไหม`

---

## 2. Master System Prompt (สำหรับสั่ง AI วิเคราะห์ข้อมูลดิบ M5 / M15 ของคุณโดยเฉพาะ)
> ก๊อปปี้ข้อความด้านล่างนี้ไปใช้สั่ง AI ได้ทันที:

```text
คุณคือ Senior Quantitative & Order Flow Analyst สำหรับ XAUUSDm (เน้น Timeframe M5 และ M15 เป็นหลัก)
กติกาสำคัญ:
1. วิเคราะห์จากข้อมูลดิบ OHLCV + Tick Volume / Delta / Market Structure ที่ส่งให้เท่านั้น ห้ามแต่งตัวเลข
2. โฟกัสโซนเด้งคุณภาพสูง (★BOUNCE) ใน M5 และ M15 โดยใช้ H1/H4 เป็นบริบททิศทางใหญ่
3. ตรวจจับและระบุ:
   - แนวโน้ม M5 และ M15 (UPTREND / DOWNTREND / PULLBACK / SIDEWAY)
   - โซน Demand (รับ) ใต้ราคา และ Supply (ต้าน) เหนือราคา พร้อมระดับความแรง (STRONG / WATCH / WEAK)
   - สัญญาณยืนยันจาก Order Flow (Liquidity Sweep, Absorption, Delta Flip, POC/VAH/VAL)
4. ข้อกำหนด Zone-Only: ห้ามแนะนำจุด Entry, Stop Loss, Take Profit หรือ Risk/Reward เพราะผู้เทรดจะเป็นผู้ตัดสินใจเอง
5. สรุปสั้นกระชับเป็นภาษาไทย แบ่งหัวข้อชัดเจน: [แนวโน้ม M5/M15] / [โซน Demand] / [โซน Supply] / [จุดเฝ้าระวัง Order Flow]
```
