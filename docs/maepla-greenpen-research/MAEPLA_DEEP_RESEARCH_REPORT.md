# รายงานวิจัยเชิงลึก (Technical Reverse Engineering): ระบบเทรด "แม่ปลาปากกาเขียว" (Mae Pla Green Pen)

> **วันที่จัดทำ:** 2026-12-12 (Asia/Bangkok)  
> **ขอบเขตงาน:** ถอดรหัสโครงสร้างทางเทคนิคของระบบ **"แม่ปลาปากกาเขียว"** สำหรับตลาดทองคำ (**XAUUSD**) จากแหล่งข้อมูลสาธารณะ (YouTube, TradingView, MQL5, Lemon8, Facebook สาธารณะ, เอกสารสรุป) ผนวกกับเอกสารวิจัยเดิม (`00`–`04`) และผล Backtest แบบ Strictly Causal (`h4_sig_filter_playbook.md`) เพื่อนำไปออกแบบกฎการเทรดและ Backtest แบบ **Zero Look-ahead Bias 100%**  
> **หลักความเป็นกลาง:** รายงานนี้วิเคราะห์เฉพาะโครงสร้างทางเทคนิค กฎคณิตศาสตร์ และหลักฐานที่ตรวจสอบได้เท่านั้น ไม่วิจารณ์ตัวบุคคล และไม่แต่งเติมตัวเลขที่ไม่มีหลักฐาน

---

## เกณฑ์จำแนกระดับความน่าเชื่อถือของหลักฐาน (Evidence Classification)

ทุกหัวข้อและพารามิเตอร์ในรายงานนี้กำกับระดับหลักฐานอย่างเคร่งครัด:

| ระดับ | นิยาม | ตัวอย่างแหล่งข้อมูลในงานวิจัยนี้ |
| :---: | :--- | :--- |
| **`Class A`** | เจ้าของระบบกล่าวถึง/สอนโดยตรง | ช่อง YouTube **`แม่ปลา ปากกาเขียว`** (`UCTfQKioyuGK_GzrAuOCnnQQ`) — คลิปสอนพื้นฐานฉบับ Original, คลิปกรอบสำคัญ, ไลฟ์วิเคราะห์หน้างาน |
| **`Class B`** | หลายแหล่งอิสระ/ผู้สอนและผู้เรียนหลายรายอธิบายตรงกัน | ความสอดคล้องระหว่างเอกสารศิษย์พี่ (`fliphtml5`), ช่องผู้สอนหลัก (`ครูลูกแก้ว`, `ผีเสื้อเทรดทอง`, `โปรแอ๊งค์ คนบ้ากราฟ`, `ครูมะเหมี่ยวครูแนน`), TradingView Indicators, MQL5 Framework, Lemon8 |
| **`Class C`** | บุคคลที่สามสรุปแหล่งเดียว / ค่า Default ของ Indicator / หลักการเทคนิคสากล | ค่า Default ของ `Mae Pla Green Pen Analysis Framework` (MQL5), โพสต์สรุปเดี่ยวบน Facebook/Lemon8, ผล Backtest เชิงประจักษ์ใน `h4_sig_filter_playbook.md` |
| **`Class U`** | ไม่เปิดเผยเป็นตัวเลขตายตัวในแหล่งสาธารณะ | ระบุ `UNKNOWN` หรือ `[HYPOTHESIS]` เพื่อนำไปทดสอบต่อใน Python Backtest บนข้อมูล MT5 จริง |

> [!IMPORTANT]
> **ความคืบหน้าสำคัญเทียบกับงานวิจัยรอบวันที่ 2026-12-10:**  
> ในการสืบค้นรอบนี้พบช่อง YouTube ทางการ **`แม่ปลา ปากกาเขียว`** (`Class A`) และสามารถปลดล็อกกฎสำคัญที่เดิมเคยเป็น `UNKNOWN` ได้หลายข้อ ได้แก่ **(1) สูตรตีกรอบวัน 07:00 น. (`Open H4 ปัด 0/5 ± 500 จุด`)**, **(2) กฎเนื้อเทียน 50% แยก "ไส้หลังซิกแท้ vs ไส้หลังซิกเทียม" และนิยาม "ซิกชนซิก"**, **(3) ลำดับชั้นอำนาจ `เทรน ชนะ กรอบ > กรอบ ชนะ Sig`**, **(4) เงื่อนไข `OVL` (เลยกรอบ ≤ 200–300 จุด)**, และ **(5) กฎเวลาท้ายชั่วโมง H1 (12 แท่ง M5) สำหรับแยกการเก็บ Body ลึก vs ตื้น** อย่างไรก็ตาม รายละเอียดตัวเลขต้นฉบับบางส่วน (เช่น Lot Sizing, Partial/Trailing ต้นฉบับ, นิยามเชิงตัวเลขของ PA ครบทั้ง 5 แบบจากคลิปเสียงต้นฉบับ) ยังคงติดสถานะ `Class U` / `[HYPOTHESIS]`

---

## หมวดที่ 1: โครงสร้างภาพรวมและปรัชญาระบบ (Core Framework)

### 1.1 แนวคิดหลักของ "ปากกาเขียว" (`Class A/B`)
ระบบ **"แม่ปลาปากกาเขียว"** (มีคำขอบคุณผู้ริเริ่มร่วมในกลุ่มผู้เรียนว่า *"พ่อชลแม่ปลา"* โดย "พ่อชล" เป็นผู้คิดค้นเทคนิคกรอบ ATH) เป็นระบบเทรดทองคำ **XAUUSD** แบบ **Price Action + Fixed-Step Price Framework + Multi-Timeframe Cycle** ที่มีคำขวัญประจำระบบว่า:

> **"ชิดขอบ · รู้รอบ · กรอบอมตะ"** (`Class B` — เอกสารศิษย์พี่ [S1], หลายช่องผู้สอน)

ระบบมองตลาดทองคำเป็น **วงจร (Cycle)** ที่เกิดซ้ำเป็นลำดับชั้นในทุก Timeframe ตามโครงสร้างมาตรฐาน 4 ขั้นตอน:

```mermaid
flowchart LR
    A["1. กรอบ Sideway (SW)<br/>สะสมแรงในกรอบ 1,000 จุด"] --> B["2. เกิด SIG (PA)<br/>พาหลุด/ออกจากกรอบ"]
    B --> C["3. วิ่งครบรอบ TP<br/>ตามระยะรอบของ TF นั้น"]
    C --> D["4. พักตัว (Rest)<br/>3 แบบ: กลับทิศ / ไปต่อ / Doji"]
    D -->|"พักตัวไปต่อ"| B
    D -->|"พักตัวกลับทิศ"| A
```

### 1.2 วิธีวาด/ขีดโซนบนกราฟ และความต่างจาก Supply/Demand หรือ Price Action ทั่วไป (`Class B`)

| มิติเปรียบเทียบ | Supply/Demand & PA ทั่วไป | ระบบแม่ปลาปากกาเขียว (Mae Pla Green Pen) |
| :--- | :--- | :--- |
| **การกำหนดกรอบราคา** | วาดกล่องโซนแบบอิสระตาม Base/Rally-Base-Drop (ขนาดโซนไม่คงที่) | ใช้ **กรอบระยะคงที่ (Fixed-Step Frame)** ที่ความกว้าง **1,000 จุด (`$10`)** และเส้นย่อย **500 จุด (`$5`)** อิงเลขจิตวิทยาลงท้าย **`0` และ `5`** (`Class B`) |
| **แกนเวลา (Time Anchor)** | ไม่บังคับโบรคเกอร์หรือเวลาปิดแท่ง | **บังคับ Server Time GMT+0 (UTC)** เพื่อให้แท่ง D1/H4/H1 ปิดตรง **07:00 น. เวลาไทย** (แนะนำ **Exness** หรือ **City Index**) (`Class B`) |
| **การใช้ Price Action** | ใช้ PA เพื่อเข้าเทรดทันทีเมื่อเกิดรูปแบบ | แยกชัดเจนระหว่าง **PA (ฟอร์มแท่ง)** → **SIG (สัญญาณที่ยืนยันแล้วด้วยแท่งนับ/กฎเนื้อเทียน 50%)** → **ไส้หลังซิก (Check Point)** สำหรับเริ่มนับระยะวิ่ง (`Class B`) |
| **การตั้งเป้าหมาย (TP)** | อิง Swing High/Low หรือ RR คงที่ | อิง **"รอบวิ่ง" (Cycle Run Distance)** ของแต่ละ TF เช่น H1 = 1,000 จุด, H4 = 1,500/3,000 จุด, D1 = 5,000 จุด (`Class B`) |
| **ลำดับอำนาจการตัดสินใจ** | มักขัดแย้งกันระหว่างแนวรับกับ PA | กำหนดลำดับชั้นชัดเจน: **`เทรน ชนะ กรอบ` > `กรอบ ชนะ Sig`** (`Class B`) |

### 1.3 การจับคู่ Timeframe (HTF → MTF → LTF) และหน้าที่ของแต่ละ Timeframe (`Class B`)
หลักการหลักของระบบคือ **"รอบเล็กส่งรอบใหญ่เสมอ"** และต้องวิเคราะห์แบบ Top-Down ก่อนตลาดเดิน (ก่อน 07:00 น. ไทย):

| ระดับ | Timeframe | หน้าที่หลักในระบบ | ระยะรอบวิ่งมาตรฐาน (`Class B/C`) |
| :---: | :---: | :--- | :--- |
| **Macro HTF** | **`MN` / `W1`** | กำหนดทิศทางเทรนด์หลัก, ตรวจ "ซิกต้นเดือน/ต้นสัปดาห์", ดูว่าครบรอบใหญ่หรือยัง (ถ้าครบ TP ใหญ่ กราฟมักเข้า SW) | `W1`: 10,000–15,000 จุด (`$100–$150`)<br>`MN`: 100,000 จุด (`$1,000`) |
| **Bias & Frame HTF** | **`D1` / `H4`** | **หัวใจของระบบ:** ตีกรอบหลัก 1,000 จุดจากปลายไส้ H4, ตีกรอบวันเวลา 07:00 น., ตีกรอบ ATH พ่อชล, หา **SIG หลัก** และจุดเช็ค (ไส้หลังซิก) | `D1`: 5,000 จุด (สูงสุด 10,000 จุด)<br>`H4`: 1,500 จุด (100%) หรือ 3,000 จุด |
| **Structure MTF** | **`H1`** | ตีแนวรับ–แนวต้านย่อย (~500 จุด), ดูรอบวิ่งรายวัน, ตรวจการพักตัว 2 ระยะ, ตรวจ **Sig ค้ำ Sig** (H4 ค้ำ H1) | `H1`: 1,000 จุด (พักตัว 300–500 จุด) |
| **Trigger LTF** | **`M15` / `M5` / `M1`** | **หาจุดเข้าคม (Sniper Entry):** ใช้ **M5** เป็นตัวหลักสำหรับ "เบรก M5 / ยืนกรอบ / หลุดกรอบ" และดูช่วงท้ายชั่วโมง H1 (12 แท่ง M5); ใช้ **M1** ซูมลดระยะ SL ให้แคบลง | ใช้จับจังหวะเข้า ไม่ใช้นับรอบใหญ่ |

> **หน่วยวัดมาตรฐานที่ยืนยันแล้ว (`Class B`):** ในตลาด XAUUSD ทศนิยม 2 ตำแหน่งของระบบนี้ **`1 จุด (Point) = $0.01`**, **`1 Pip = $0.10 (10 จุด)`**, และ **`$1.00 = 100 จุด`** (ยืนยันตรงกันระหว่างระยะจุดในเอกสารศิษย์พี่กับหน่วย USD ใน Indicator MQL5)

---

## หมวดที่ 2: รูปแบบแท่งสัญญาณ (PA / SIG Patterns ทั้งหมด)

### 2.1 โครงสร้าง PA 5 รูปแบบ (`PAT1`, `PAT2`, `PAT3-1`, `PAT3-2`, `PAT3-3`)
ในระบบแม่ปลาปากกาเขียวมีการคัดกรอง Price Action ให้เหลือชุดใช้งานจริงเรียกว่า **"PA 5 รูปแบบ"** แบ่งกลุ่มตามจำนวนแท่งเทียนเป็น 3 ตระกูล (`PAT1`, `PAT2`, `PAT3`) โดยแหล่งสาธารณะ (`Class B/C`) และชุดทดสอบใน `h4_sig_filter_playbook.md` จำแนกโครงสร้างได้ดังนี้:

| รูปแบบ | จำนวนแท่ง | โครงสร้างแท่งเทียน (ตัวอย่างฝั่ง Buy — ฝั่ง Sell กลับด้าน) | เงื่อนไขเชิงปริมาณ (Indicator / Backtest) | สถานะหลักฐาน | ผลประเมิน Backtest H4 (`h4_sig_filter_playbook.md`) |
| :---: | :---: | :--- | :--- | :---: | :--- |
| **`PAT1`** | 1 แท่ง | แท่งปฏิเสธราคา/พินบาร์เดี่ยว เนื้อเทียนเล็กอยู่ชิดปลายด้านบน (Buy) หรือด้านล่าง (Sell) ของ Range | `Body / Range < 40%–50%` และตำแหน่งเนื้อเทียนอยู่ฝั่งปลาย `≥ 50%–60%` ของ Range (`[HYPOTHESIS]` จาก MQL5 [S2]) | `Class C` / `U` (ค่าต้นฉบับ) | *ยังไม่ได้รวมในชุด 4 รูปแบบของ Playbook* |
| **`PAT2`** | 2 แท่ง | **แท่ง 1 แดง → แท่ง 2 เขียวกลืนกิน/ปิดสวนเกิน 50%** ของเนื้อเทียนแท่ง 1 | แท่ง 2 ปิดสวนทาง `Close[i] > MidBody[i-1]` (หรือ Engulfing เต็มแท่ง), `Body[i] ≥ 50%` ของแท่ง 1, Gap ระหว่าง 2 แท่ง `≤ $5` | `Class B` (โครงสร้าง)<br>`Class C` (ตัวเลข) | 🥇 **ตัวหลัก:** IS `+0.201R` (PF `1.36`) / OOS `+0.214R`–`+0.572R` (PF `1.36–2.11`) |
| **`PAT3-1`** | 3 แท่ง | **แดง → โดจิ/แท่งพักเล็ก → เขียวปิดยืนยัน** (ทรง Morning/Evening Star) | แท่ง 2 เป็นแท่งพักเล็ก/Doji, แท่ง 3 ปิดสวนเกิน `50%` ของแท่ง 1, Gap `≤ $5` | `Class B` (โครงสร้าง)<br>`Class C` (ตัวเลข) | 🥈 **แม่นสุด:** IS WR `55.2%` (`+0.352R`, PF `1.76`) / OOS WR **`66.7%`** (`+0.514R`, PF `2.50`) |
| **`PAT3-2`** | 3 แท่ง | **แดง → แดง → เขียวแท่งเดียวดีดสวน** (เด้งสวนแรงขาย 2 แท่งติด) | แท่ง 1 และ 2 สีเดียวกัน, แท่ง 3 สวนทางปิดเกิน `50%` ของชุดก่อนหน้า | `Class C` (แตกย่อยใน Playbook) | ❌ **ควรตัดทิ้ง:** ติดลบ 8/8 สูตรกรองใน IS (`-0.12R` ถึง `-0.39R`) มักเป็น Dead Cat Bounce |
| **`PAT3-3`** | 3 แท่ง | **แดง → เขียวเล็ก → เขียวใหญ่** (เริ่มกลับตัวแล้วเร่งแรงส่งในแท่ง 3) | แท่ง 2 เริ่มเปลี่ยนสีขนาดเล็ก, แท่ง 3 สีเดียวกันขนาดใหญ่ (`≥ 1.0 ATR` เพื่อปลดล็อก Edge) | `Class C` (แตกย่อยใน Playbook) | 🥉 **ปลดล็อกได้ (ต้องแท่ง 3 `≥ 1 ATR`):** IS `+0.226R` (PF `1.40`) / OOS `+0.339R` (PF `1.77`) |
| **`PD` (Doji)** | 1 แท่ง | แท่ง Doji พักตัวรอเลือกทาง (ใช้เป็นตัวเตือนการพักตัวแบบที่ 3 ในวงจรกราฟ) | ใน MQL5 [S2] เป็นออปชันเสริม (Default OFF) | `Class C` | ใช้เป็น Filter พักตัว ไม่ใช่สัญญาณเข้าเดี่ยว |

> [!NOTE]
> **ข้อสังเกตเรื่อง `PAT4 / PAT5`:** ในแหล่งสาธารณะไม่พบชื่อ `PAT4` หรือ `PAT5` โดยตรง (`Class U`) แต่จำนวน **"PA 5 รูปแบบ"** สอดคล้องพอดีกับการแตกย่อย `PAT1 (1) + PAT2 (1) + PAT3 (3 รูปแบบย่อย: PAT3-1, PAT3-2, PAT3-3) = 5 รูปแบบ` ทั้งนี้ยังต้องยืนยันรายละเอียดครบทั้ง 5 รูปแบบจากเอกสาร/คลิปต้นฉบับ (`Class U`)

### 2.2 แผนภาพ ASCII แสดงโครงสร้างแท่งสัญญาณ, แท่งนับ และไส้หลังซิก (ฝั่ง Buy)

```text
  [PAT2: 2 แท่งกลืนกิน]         [PAT3-1: แดง-โดจิ-เขียว]         [กฎเนื้อเทียน 50%: ไส้หลังซิกแท้ vs เทียม]

      │                            │                                  แท่ง SIG (เขียว)     แท่งนับ (แท่งถัดมา)
    ┌─┴─┐     ┌───┐              ┌─┴─┐         ┌───┐                    ┌───┐             ┌───┐  (แท้: ปิดไม่เกิน
    │   │     │   │              │   │         │   │                    │   │             │   │   50% ของ SIG)
    │ R │     │ G │ ← SIG Bar    │ R │         │ G │ ← SIG Bar          │ G │ ─ ─ 50% ─ ─ └───┘   ✅ ไส้หลังซิกแท้
    │   │     │   │   (ปิด>50%)  │   │   ─┼─   │   │                    │   │               │     (ล็อก Check Point)
    └─┬─┘     └─┬─┘              └─┬─┘   Doji  └─┬─┘                    └─┬─┘               ┴ ← ไส้หลังซิก (SL/Origin)
      │         │                  │      │      │                        │
                ┴ ← ไส้หลังซิก                     ┴ ← ไส้หลังซิก          │             ┌───┐
                                                                        │             │ R │  ❌ ไส้หลังซิกเทียม
                                                                        │             │   │  (เนื้อปิดเกิน 50% SIG)
                                                                        │             └───┘  → เกิด "ซิกชนซิก" (หักล้าง!)
```

### 2.3 นิยามศัพท์เทคนิคของแท่งสัญญาณ (`Class B`)
1. **แท่งสัญญาณ (SIG Bar):** แท่งที่ปิดจบโครงสร้าง PA (เช่น แท่ง 2 ของ `PAT2` หรือแท่ง 3 ของ `PAT3`) เมื่อเพิ่งปิดยังถือเป็นสถานะ **`Potential / Pending`** และไส้ที่เห็นยังเป็นเพียง **"ไส้อนุมาน"** (การคาดการณ์ ยังไม่ยืนยัน) (`Class B`)
2. **แท่งนับ / แท่งยืนยัน (Counting Bar / Confirmation Bar):** แท่งถัดจาก SIG Bar 1 แท่ง ทำหน้าที่ตัดสินว่า SIG สมบูรณ์หรือไม่ (`Class B/C`):
   - **กฎเนื้อเทียน 50% (Body Violation Rule — `Class B`):** หากแท่งนับปิดสวนทางด้วยเนื้อเทียน **ไม่เกิน 50%** ของเนื้อเทียนแท่ง SIG → สถานะเปลี่ยนเป็น **`Confirmed`** และไส้ด้านหลังของแท่งนับ/แท่ง SIG กลายเป็น **"ไส้หลังซิกแท้" (Check Point / จุดเช็ค)**
   - หากแท่งนับปิดเนื้อเทียนสวนทาง **เกิน 50%** ของแท่ง SIG → กลายเป็น **"ไส้หลังซิกเทียม"** และเกิดสภาวะ **"ซิกชนซิก"** (PA สวนทางหักล้างสัญญาณเดิม ต้องยกเลิกการนับรอบเดิมทันที) (`Class B` — ยืนยันตรงกันระหว่างโปรแอ๊งค์ [YT-3vifPuT3rGU] และ Body Violation ใน MQL5 [S2])
3. **Gap, ขนาดเนื้อเทียน และความยาวไส้:**
   - ระยะ Gap ระหว่างแท่งในชุด PA: ค่า Default ใน Indicator คือ `≤ $5` (500 จุด) (`Class C` `[HYPOTHESIS]`)
   - ขนาดเนื้อเทียนแท่ง SIG: แหล่งต้นฉบับไม่ระบุตัวเลข ATR ตายตัว (`Class U`), แต่ผล Backtest บน XAUUSD H4 พบว่า **ขนาดแท่ง SIG `≥ 1.0 ATR`** เป็นเกณฑ์คัดกรองที่มีประสิทธิภาพสูงสำหรับ `PAT2` และ `PAT3-3` ส่วน **`PAT3-1` ห้ามบังคับ `Body ≥ 60%`** เพราะโครงสร้างนี้มักมีไส้กวาดสภาพคล่องยาว (`Class C` — `h4_sig_filter_playbook.md`)
4. **ตำแหน่งที่เกิด SIG แล้วมีนัยสำคัญ (`Class B`):**
   - ต้องเกิด **ใกล้ขอบกรอบหลัก 1,000 จุด** หรือ **เส้นนัยยะเลขลงท้าย `0 / 5`** (*"Sig ที่ดีควรเกิดใกล้กรอบเท่านั้น"* — [S1])
   - เกิดบริเวณแนวรับ–แนวต้านที่มีจุดสัมผัสแข็งแรง หรือหลังจังหวะ **Sweep / OVL** (ราคาทะลุกรอบออกไปไม่เกิน 200–300 จุดแล้วดึงกลับ)
   - เกิด SIG ทิศเดียวกันตั้งแต่ **2 Timeframe ขึ้นไป** (Multi-TF Confirmation) เพิ่มโอกาสวิ่งครบ TP 100% (`Class B`)

---

## หมวดที่ 3: วิธีตีกรอบโซน (Zone Drawing) และเงื่อนไขโซนหมดอายุ / โซนพัง

### 3.1 วิธีตีกรอบและขอบบน–ขอบล่างของโซน (`Class B`)

ระบบแม่ปลาปากกาเขียวใช้กรอบราคา 4 ชั้นร่วมกัน โดยเน้น **"เส้นราคา"** มากกว่ากล่อง Supply/Demand แบบกว้าง:

1. **กรอบหลัก H4 (1,000 จุด / `$10`) — Morning Routine 07:00 น. (`Class B/C`):**
   - ใช้ **ปลายไส้ (Wick Tip)** ของแท่ง H4 (โบรค Exness, GMT+0) ตีเส้น **กรอบบนก่อน** แล้ววัดลงมาตี **กรอบล่างระยะ 1,000 จุด**
   - ขยับปรับกรอบล่างให้มี **จุดสัมผัส (Touches) 7–17 จุด** (= กรอบที่แข็งแรง) แล้วคงระยะห่างบน–ล่างไว้ที่ 1,000 จุด [S1]
2. **กรอบวัน 1,000 จุด (Daily Frame — Daily Battlefield) (`Class B`):**
   - ณ เวลา **07:00 น. ไทย (00:00 UTC)** ใช้ **ราคาเปิดแท่ง H4** ปัดเศษเข้าหาเลขลงท้าย **`0` หรือ `5`** เป็น **เส้นกลาง (Midline)**
   - **ขอบบน (Upper Frame)** = `เส้นกลาง + 500 จุด ($5)`
   - **ขอบล่าง (Lower Frame)** = `เส้นกลาง - 500 จุด ($5)`
   - ความกว้างกรอบรวม = **1,000 จุด (`$10`)** (`Class B` — ตรงกันใน Pro Anchor [YT-uV-XdijBJX0], MQL5 [S2], TradingView [S3, S4, S5])
3. **เส้นนัยยะเลขลงท้าย 0 และ 5 / แนวรับ–ต้านย่อย H1 (`Class B`):**
   - ตีเส้นทุกๆ **500 จุด (`$5`)** ที่ราคาลงท้าย `0` และ `5` (เช่น `2605, 2610, 2615, 2620`)
   - เส้นย่อย H1 ใช้ปลายไส้ H1 ที่มีจุดสัมผัส **7–14 จุด** [S1]
4. **กรอบ ATH (All-Time High Framework — "พ่อชล") (`Class C`):**
   - ใช้ตัดสินใจตาม/สวนเมื่อทองคำทำจุดสูงสุดใหม่เป็นประวัติการณ์ (ใน MQL5 [S2] สแกน H4 ลากเส้นทุก Step `$10` เมื่อ High ก่อนเวลาตัด `12:00 UTC` ทำลาย ATH เดิม — `[HYPOTHESIS]`)
5. **ขอบโซนสำหรับรอรีเทสหลังเกิด SIG (50% Body vs 60% High–Low vs ปลายไส้):**
   - ในการสอนภาคปฏิบัติ (`Class B`) ใช้ **"โซนเนื้อเทียน (Body)"** ของแท่ง SIG ("วิชาเก็บบอดี้") และ **"ไส้หลังซิก"** เป็นแนวรับ/ต้านสุดท้ายของโซน
   - ในการทดสอบเชิงปริมาณบน XAUUSD H4 (`Class C` — `h4_sig_filter_playbook.md`):
     - รีเทส **50% High–Low**: โอกาสถึง `74.1%` แต่ OOS ติดลบ (`-0.052R`, PF `0.93`)
     - รีเทส **60.0%–61.8% High–Low**: โอกาสถึง `68.7%–69.7%` (ลดลงแค่ ~3–4%) แต่ให้ SL แคบกว่าและพลิก OOS เป็นบวกชัดเจน (`+0.079R` ถึง `+0.148R`, PF `1.12–1.23` ที่ Fixed RR 1:2)

### 3.2 เงื่อนไขโซนพัง (Invalidation) และโซนหมดอายุ (Expiry)

| สถานะโซน / SIG | เงื่อนไขการเกิด | ผลต่อการเทรด | ระดับหลักฐาน |
| :--- | :--- | :--- | :---: |
| **พัง: ทำลายไส้หลังซิก** | แท่งราคาปิดทะลุปลาย **ไส้หลังซิก (Check Point)** ฝั่งตรงข้าม | ยกเลิก SIG/โซนนั้นทันที และเริ่มนับวงจรใหม่ได้ | `Class B` |
| **พัง: Body Violation (ซิกชนซิก)** | แท่งนับปิดเนื้อเทียนสวนทาง **เกิน 50%** ของเนื้อเทียนแท่ง SIG | ไส้หลังซิกกลายเป็นของเทียม หักล้างสัญญาณเดิม | `Class B` |
| **พัง: จบรอบวิ่ง (Cycle End)** | เกิด PA กลับตัวที่โซนสำคัญ **และ** เบรกสวิงหลักของรอบเดิมบน H4 | รอบเดิมจบลง เข้าสู่เฟสพักตัว/SW | `Class B/C` |
| **หมดอายุ: วิ่งหนีไกล (Distance Expiry)** | ราคาผลักหนีจาก Close ของแท่ง SIG เกิน **`1.2 ATR`** (`~$30` / 3,000 จุด) ก่อนกลับมารีเทส | Expectancy ลดลง ~26% และเสี่ยงโดนกวาดทะลุไส้ → **ควรยกเลิก Pending Order** | `Class C` *(Backtest Verified)* / `Class U` *(ต้นฉบับไม่ระบุตัวเลข)* |
| **หมดอายุ: เวลา (Time Expiry)** | ผ่านไปเกิน `N` แท่งโดยไม่มารีเทส (เช่น `12 แท่ง H4 = 48 ชม.` ในสคริปต์ Backtest) | ยกเลิกโซนเพื่อไม่ให้ค้างออเดอร์เก่า | `Class U` `[HYPOTHESIS]` |
| **กรอบพัง (Frame Break)** | แท่งเทียนปิดเบรกยืนเหนือ/หลุดใต้กรอบ 1,000 จุดเต็มแท่ง | ตัวเลขระยะเบรกตายตัวในต้นฉบับ = `UNKNOWN` (ใช้พฤติกรรมแท่งปิดยืน/หลุดกรอบ) | `Class U` (ตัวเลข) |

### 3.3 ลำดับความสำคัญเมื่อมีหลายโซนซ้อนกัน หรือ H4 สวนทางกับ D1 (`Class B`)
1. **กฎลำดับชั้นอำนาจ (Precedence Rule):** **`เทรน ชนะ กรอบ` > `กรอบ ชนะ Sig`** (`Class B` — ครูลูกแก้ว EP.2 [YT-ESHDuiVPJow])
   - หากเกิด SIG ที่ขัดแย้งกับกรอบหลัก 1,000 จุด → **ให้เชื่อกรอบก่อน** (ห้ามไล่ SIG ชนขอบกรอบ)
   - หากกรอบเล็กขัดแย้งกับเทรนด์ใหญ่ (D1/W1) → **ให้เชื่อเทรนด์ใหญ่ก่อน**
2. **กฎ "Sig ค้ำ Sig" (`Class B/C`):**
   - เมื่อมี **Sig TF ใหญ่ค้ำ TF เล็กในทิศทางเดียวกัน** (เช่น `Sig H4 Buy` ค้ำ `Sig H1 Buy`) → เมื่อ H1 วิ่งครบรอบ 1,000 จุด **ห้ามรีบสวน Sell** เพราะแรง H4 จะดันลากต่อ ให้รอจังหวะพักตัวของ H4 แทน [S1]
3. **กรณี H4 สวนทาง D1 (Conflict Resolution):**
   - ในระบบดั้งเดิม: นับตามลำดับ `MN → W1 → D1 → H4 → H1` โดยดูว่า D1 อยู่ในเฟสไหน (ต้นรอบ = ห้ามสวน D1; ปลายรอบ/ครบ TP D1 = H4 สามารถสวนเพื่อเข้าเฟสพักตัวได้) (`Class B/C`)
   - จากผล Backtest จริง (`h4_sig_filter_playbook.md`, `Class C`): **ห้ามบังคับให้สีแท่งล่าสุดของ `H6+H8+D1` ตรงกันทุกแท่ง** (ทำให้ OOS พังเป็น `-0.284R` เพราะเป็นการไล่ปลายรอบ) แต่ให้ใช้ **"มี Active Unbroken SIG ทิศเดียวกันอย่างน้อย 1 TF ใน `(H6 / H8 / D1)`"** → OOS พุ่งเป็น **`+0.518R` (PF `2.01`, WR `50.0%`)**

---

## หมวดที่ 4: กฎการหาจุดเข้าออเดอร์ (Entry Rules & Sniper Trigger)

### 4.1 โหมดการเข้าออเดอร์: Limit Order ที่โซน vs รอยืนยันใน LTF (`Class B`)

ระบบแบ่งลักษณะการเข้าเป็น 3 แบบหลัก (เข้าเลย / รอย่อ / รอเบรก) และแบ่งสไตล์เป็น 2 วิธีหลักเมื่อเกิด SIG บน HTF (`H4`/`H1`):

| โหมดการเข้า | วิธีการทำงาน | ข้อดี | ข้อเสีย / ความเสี่ยง | ระดับหลักฐาน |
| :--- | :--- | :--- | :--- | :---: |
| **วิธีที่ 1: Limit Order ("รับมีดด้วย Pending")** | ตั้ง Buy/Sell Limit รอที่โซนเนื้อเทียน SIG (วิชาเก็บบอดี้ 50%–60% Range) หรือโซน Liquidity ใน LTF | ไม่ตกรถ, ได้ราคาต้นโซน, RR สูง, ทำ Backtest อัตโนมัติได้แม่นยำ | เสี่ยงโดนลากทะลุถ้าโมเมนตัมสวนแรง (ต้องวาง SL นอกไส้หลังซิก) | `Class B/C` |
| **วิธีที่ 2: LTF Confirmation (Sniper Trigger ใน `M5`/`M1`)** | รอราคาย่อเข้าโซน/ชิดกรอบก่อน แล้วรอแท่งปิดยืนยันใน **`M5`** (และซูม **`M1`** เพื่อลด SL) | กรอง False Break ได้ดี, SL แคบมาก (200–300 จุด) | มีโอกาสตกรถถ้ากราฟดีดแรงไม่สร้างฐาน | `Class B` |
| **วิธีที่ 3: OVL (Over-Limit / Over-Level)** | ราคาเลยขอบกรอบ/แนวรับ–ต้านออกไป **ไม่เกิน 200–300 จุด** แล้วเกิด PA/SIG กลับเข้ากรอบ | จับจังหวะ Sweep ปลายกรอบได้ทันทีโดยไม่ต้องรอรีเทสลึก | หากเลยเกิน 300 จุดถือว่าเบรกจริง ห้ามสวน | `Class B/C` |

### 4.2 เงื่อนไขยืนยันใน LTF (`M5` / `M1`) ที่ระบบใช้จริง (`Class B`)
1. **เงื่อนไข "เบรก M5 / ยืนกรอบ / หลุดกรอบ" (M5 Trigger — `Class B`):**
   - **ฝั่ง Buy:** เกิด `Sig Buy` ใน HTF (หรือราคาชิดขอบกรอบล่าง) → ลง **`M5`** รอแท่ง M5 ปิด **เบรกโครงสร้างราคาขึ้น** หรือ **ปิดยืนเหนือขอบกรอบได้**
   - **ฝั่ง Sell:** เกิด `Sig Sell` ใน HTF (หรือราคาชิดขอบกรอบบน) → ลง **`M5`** รอแท่ง M5 ปิด **เบรกโครงสร้างราคาลง** หรือ **ปิดหลุดใต้ขอบกรอบ**
2. **เงื่อนไข Liquidity Sweep + แท่งเสาไฟฟ้า (Rejection / Engulfing — `Class C`):**
   - หลัง `SIG H4` ปิด → ตีเส้นแนวตั้งที่แท่งสุดท้ายของ SIG → ลง TF เล็กหาโซนรับราคาที่มี Liquidity/Imbalance → รอราคาลงมากวาด Liquidity Sweep แล้วเกิดแท่งกลับตัวทรงพลัง ("แท่งเสาไฟฟ้า" / Engulfing / MSS) [YT-90WkWBxzkYk]
3. **กฎเวลาท้ายชั่วโมง H1 (12 แท่ง M5) — แยก "เก็บ Body ลึก vs ตื้น" (`Class B/C`):**
   - `1 แท่ง H1 = 12 แท่ง M5` → สังเกตช่วงท้ายชั่วโมง (**ประมาณนาทีที่ 50**):
     - ถ้า M5 เกิด PA สวนทางช่วงท้ายชั่วโมง **และ** แท่งถัดไปปิดเป็น **ไส้หลังซิกแท้** (เนื้อปิด ≤ 50%) → ราคาจะ **ถอยลึก (เก็บ Body เต็ม)** → ให้รอรับลึกที่โซน Body
     - ถ้าแท่งถัดไป **ไม่ใช่ไส้หลังซิก** (ปิดเกิน 50% หรือทำลายไส้เดิม) → ราคาจะ **เก็บ Body ตื้นและไปต่อทันที** → เข้าตามได้เลย วาง SL หลังแท่งนั้น [YT-1PM2K77ibZ8]

### 4.3 การจัดการกรณีราคา "ไม่รีเทส" vs "รีเทสลึก / กวาดปลายไส้" (`Class B/C`)
- **กรณีราคาไม่รีเทส (วิ่งหนีทันที):** ห้ามไล่ราคาแท่งใหญ่กลางอากาศเด็ดขาด (`Class B`); หากวิ่งหนีเกิน `1.2 ATR` ให้ยกเลิกแผนรอรีเทสโซนเดิม แล้วรอจังหวะ "พักตัวหลังครบรอบ" หรือ "SW Breakout" รอบถัดไปแทน (`Class C`)
- **กรณีรีเทสลึกแต่ไม่หลุดไส้หลังซิก:** ถือเป็นการพักตัวที่ถูกต้องตามระบบ (*"ไม่ควรพักตัวเกินไส้หลัง Sig แล้วจะวิ่งต่อให้ครบ"* — [S1]) สามารถรับที่โซน 60%–61.8% หรือปลายไส้หลังได้
- **กรณีพักตัวลึกเกิน 1,000 จุด:** จะเกิดได้ต่อเมื่อมี **"เบรก + PA กลับตัว + Sig ฝั่งตรงข้ามใน TF H1 ขึ้นไป"** (พักตัว 2 ระยะ) — หากเกิดครบชุดนี้ให้หยุดถือหน้าเดิมและเปลี่ยนแผน [S11b]

---

## หมวดที่ 5: กฎการวาง SL, TP และการบริหารไม้ (Risk, Exit & Money Management)

### 5.1 วิธีวาง Stop Loss (SL) (`Class B/C`)
ระบบมีการระบุจุดวาง SL 4 รูปแบบตามลักษณะการเข้า (แต่ต้นฉบับไม่ได้กำหนดลำดับ Precedence ตายตัวระหว่าง Fixed SL กับ Structural SL → เป็นจุดที่ต้องทดสอบใน Backtest):

| รูปแบบ SL | ระยะ / ตำแหน่ง | บริบทการใช้งาน | ระดับหลักฐาน |
| :--- | :--- | :--- | :---: |
| **1. SL ไส้หลังซิก (Post-SIG Wick)** | วางพ้นปลายไส้หลังซิก (Check Point) + Buffer เผื่อ Spread | ท่าเข้าตาม SIG H4 / H1 (จุดที่หากโดนทำลายถือว่าไอเดียผิด) | `Class B` |
| **2. SL จากกรอบ (Frame SL)** | **300 จุด (`$3`)** จากขอบกรอบวัน/กรอบหลัก | ท่าเข้าชิดกรอบวัน หรือท่าเข้าสวนที่ขอบกรอบ | `Class B/C` |
| **3. SL คงที่ (Fixed SL)** | **200 จุด (`$2`)** ช่วงตลาดปกติ / **300 จุด (`$3`)** ช่วงตลาดอเมริกา | ท่าเข้าสั้นใน M5 / M1 | `Class C` |
| **4. SL โครงสร้าง + ATR Buffer** | `ปลายไส้หลังซิก ± 0.15 ATR` (หรือหลังสวิง M5 `± 0.3 ATR`) | สูตรปรับตัวตามความผันผวน (Volatility-Adaptive) ใน Backtest จริง | `Class C` *(Backtest Verified)* |

### 5.2 วิธีวาง Take Profit (TP) และการบริหารไม้ระหว่างถือ (`Class B/C/U`)
1. **เป้า TP ตามรอบวิ่งของแต่ละ Timeframe (`Class B` โครงสร้าง / `Class C` ตาราง TP1–TP2):**
   - **H1:** TP1 = **1,000 จุด (`$10`)**
   - **H4:** TP1 = **1,500 จุด (`$15`)** (100% รอบปกติ) / TP2 = **3,000 จุด (`$30`)** (รอบขยาย)
   - **D1:** TP1 = **5,000 จุด (`$50`)** / TP2 = **10,000 จุด (`$100`)**
   - **W1:** รอบวิ่ง 10,000–15,000 จุด (หมายเหตุ: Indicator MQL5 ตั้ง TP1 `$150` / TP2 `$300` ซึ่ง TP2 เกินช่วงเอกสารศิษย์พี่ → ความมั่นใจต่ำ)
   - **MN:** รอบวิ่ง 100,000 จุด (`$1,000`) (Indicator ตั้ง TP1 `$300` / TP2 `$1,000`)
   - **กรอบวัน (สั้น):** เอกสารศิษย์พี่ระบุ `"TP 300 จุด 100%"` สำหรับท่าชิดกรอบวันสั้นๆ [S1]
2. **Risk-Reward Ratio (RR) มาตรฐาน (`Class B/C`):**
   - เน้น **SL สั้น TP ยาว** โดยเป้าหมายมาตรฐานคือ **`RR ≥ 1:3`** [S11]
3. **การแบ่งปิด (Partial Close), กันทุน (Break-Even) และ Trailing Stop:**
   - **ในแหล่งสาธารณะของต้นฉบับ:** **ไม่เปิดเผยสูตรตายตัว (`Class U` — `UNKNOWN`)**
   - **ข้อมูลเชิงประจักษ์จาก Backtest (`h4_sig_filter_playbook.md`, `Class C`):** การใช้ **`Partial 50% @ RR 1:1.5` + `เลื่อน SL กันทุน (BE)` + `Trail อีก 50% ตาม Low/High ของ 2 แท่ง H4 ล่าสุดที่ปิดแล้ว`** ชนะ Fixed RR 1:2 ขาดลอยใน OOS:
     - Fixed RR 1:2.0: OOS Avg R = `+0.113R`, Total R = `+4.7R`, PF = `1.18`
     - **Partial 50% @ 1:1.5 + BE + Trail 2 แท่ง H4:** OOS WR = **`50.0%`**, Avg R = **`+0.471R`**, Total R = **`+19.8R`**, PF = **`1.91`**, ไม้ใหญ่สุด `+5.0R`
   - **ป้าย "ชุดใหญ่ / ห้ามรีบปิด" (`Class C`):** เมื่อโครงสร้าง 5 แท่ง (`Bias`) ของ `H6 + H8 + D1` ตรงทางครบทั้ง 3 TF → ระยะผลักกลางพุ่งเป็น `$52–$74` (`1.86–2.20 ATR`), OOS WR `60.0%`, PF `2.24`

### 5.3 การบริหาร Lot / Risk per Trade / จำกัดจำนวนไม้ (`Class U`)
- แหล่งสาธารณะเน้นหลักวินัยทั่วไปว่าให้คำนวณ Lot สอดคล้องกับระยะ SL และควบคุมอารมณ์ แต่ **ไม่เปิดเผยตัวเลข `% Risk per Trade` ตายตัว, สูตรคำนวณ Lot, Max Daily Loss, หรือ Max Trades per Day/Zone** → กำหนดเป็น **`Class U` (`[HYPOTHESIS]` สำหรับ Backtest แนะนำเริ่มที่ `0.5%–1.0%` ต่อไม้, สูงสุด 1 ไม้ต่อ 1 โซน SIG)**

---

## หมวดที่ 6: ข้อห้าม, กับดัก และช่วงเวลาที่ควรเทรด / ควรเลี่ยง

### 6.1 ตารางพฤติกรรมตลาดตามช่วงเวลา (เวลาไทย, GMT+7) (`Class B/C`)

| ช่วงเวลา (ไทย) | ตลาด / เซสชัน | พฤติกรรมกราฟตามเอกสารระบบ [S1] | ผล Backtest H4 จริง (`h4_sig_filter_playbook.md`) | คำแนะนำเชิงปฏิบัติ |
| :---: | :---: | :--- | :--- | :--- |
| **`03:00 น.`** | ปลาย NY / Pre-Rollover | สภาพคล่องต่ำ เคลื่อนไหวช้า | **เวลาตาย (Dead Hour):** ระยะวิ่งสั้นสุด (`0.82–1.06 ATR`) | ❌ **ห้ามเข้าเทรด (NoDead Filter)** |
| **`07:00–08:00 น.`** | เปิดวันใหม่ (00:00 UTC) | วิ่งชะลอตัว กรอบแคบ 300–500 จุด | **แท่ง H4 เปิด 07:00 น. แรงสุด:** ค่ากลาง `2.12 ATR` (`$58`), P75 `$115` | ✅ ทำ Morning Routine ตีกรอบวัน 1,000 จุด รอจับรอบ |
| **`08:00–10:00 น.`** | Asia Open | วิ่งแรง 1,000–3,000 จุด (แรงสุด 2 ชม.แรก) | แรงส่งต่อเนื่องจากแท่ง 07:00 น. | ✅ ช่วงทำกำไรรอบเช้า |
| **`10:00–15:00 น.`** | ปลาย Asia / Pre-London | ชะลอตัวก่อนตลาดยุโรปเปิด | **แท่ง H4 เปิด 11:00 น. = เวลาตาย** | ❌ **ตัด SIG แท่ง 11:00 น. ทิ้ง (NoDead Filter)** |
| **`15:00–17:00 น.`** | London Open | ช่วงเปลี่ยนเฟส (มักย้อนเก็บ Body ของ Day/H4) | โอกาสเกิดจุดเช็ค (แท่ง 15:00 น.) | ✅ เฝ้าระวังจุดเช็คและเบรกกรอบ |
| **`17:00–19:00 น.`** | London Mid | ชะลอตัวตามเทรนด์เดิม | — | ⚠️ รอจังหวะพักตัว ไม่ไล่ราคา |
| **`19:00–23:00 น.`** | NY Open / Overlap | วิ่งแรงต่อเนื่อง 3,000–5,000 จุด | **แท่ง H4 เปิด 19:00 น. แรงรองลงมา:** ค่ากลาง `1.72 ATR` (`$48`) | ✅ ช่วงทำกำไรหลัก (ต้องเผื่อ SL เป็น 300 จุด) |
| **`หลัง 23:00 น.`** | Late NY / Rollover | วิ่งช้าลง Spread กว้าง | แท่ง 23:00 น. วิ่งสั้น (`0.82–1.06 ATR`) | ❌ **ควรหลีกเลี่ยง** (Spread ถ่าง + Rollover) |

### 6.2 ข้อห้ามและกับดักที่พบบ่อย (`Class B/C`)
1. **ห้ามเทรดช่วงข่าวแดง (High-Impact News — NFP, CPI, FOMC):** ข่าวแรงทำให้เกิดไส้กวาดยาวผิดโครงสร้างและ Spread ถ่าง ทำให้กฎเนื้อเทียน 50% และ SL 200–300 จุดเสียหาย (`Class B/C`)
2. **กับดัก "ไส้หลังซิกเทียม / ซิกชนซิก":** เข้าเทรดตั้งแต่แท่ง SIG เพิ่งปิด (ไส้อนุมาน) โดยไม่รอแท่งนับปิด → หากแท่งนับปิดเนื้อเกิน 50% สวนทาง จะกลายเป็นการนับวงจรผิดทั้งกระดาน (`Class B`)
3. **กับดัก `PAT3-2` (แดง → แดง → เขียวแท่งเดียว):** เป็นการเด้งสวนแรงขาย 2 แท่งติด มักเป็น Dead Cat Bounce (Backtest พิสูจน์แล้วว่าติดลบ 8/8 สูตรกรองใน IS → **ต้องตัดทิ้ง**) (`Class C`)
4. **กับดัก "โซนกลางอากาศ" (Mid-Air SIG):** เกิด PA/SIG กลางกรอบโดยไม่อยู่ชิดขอบกรอบ 1,000 จุด หรือเส้น 0/5 → อัตราแพ้สูง (*"Sig ที่ดีควรเกิดใกล้กรอบเท่านั้น"*) (`Class B`)
5. **กับดัก "สวน Sig ค้ำ Sig / สวนภาพใหญ่":** เห็น H1 ครบรอบ 1,000 จุดแล้วกดสวนทันทีโดยไม่เช็กว่ามี `Sig H4` ค้ำทิศเดิมอยู่ → โดนลากยาวจนชน SL (`Class B`)
6. **กับดัก "ไล่ราคาปลายรอบ":** บังคับให้แท่งล่าสุดของทุก HTF (`H6+H8+D1`) เป็นสีเดียวกันก่อนเข้า H4 SIG → กลายเป็นเข้าปลายรอบที่กำลังจะพักตัว (OOS ติดลบ `-0.284R`) (`Class C`)

---

## หมวดที่ 7: ตารางแปลงเป็นกฎคณิตศาสตร์สำหรับ Backtest (Strictly Causal Specification)

### 7.1 Parameter Registry (แยกชัดเจนระหว่างหลักฐานยืนยัน vs สมมติฐาน)

| หมวด | Parameter | ค่าที่กำหนด | ระดับหลักฐาน | หมายเหตุสำหรับ Python Backtest |
| :--- | :--- | :--- | :---: | :--- |
| **Data** | `SYMBOL` / `POINT_SIZE` | `XAUUSDm` / `0.01 USD` | `Class B` | 100 จุด = `$1.00`, ห้ามปนหน่วย Pip (`$0.10`) |
| **Data** | `SERVER_TZ` / `DAILY_ANCHOR` | `UTC (GMT+0)` / `00:00 UTC` (07:00 น. ไทย) | `Class B` | ใช้ข้อมูล Exness GMT+0 เพื่อให้แท่ง H4 ตรงระบบ |
| **Frame** | `DAILY_FRAME_WIDTH_PT` | `1000` (`$10`: Mid ± `$5`) | `Class B` | `Mid = round(Open_H4_00UTC / 5) * 5` |
| **Frame** | `ROUND_LEVEL_STEP_USD` | `5.0` (เลขลงท้าย `0` และ `5`) | `Class B` | ใช้กรองระยะใกล้แนวสำคัญ |
| **Frame** | `H4_FRAME_TOUCH_RANGE` | `7..17` จุดสัมผัส (H1: `7..14`) | `Class C` | ใช้เมื่อสร้าง Dynamic H4 Wick Frame |
| **Frame** | `OVL_MAX_PT` | `200..300` จุด (`$2–$3`) | `Class B/C` | ระยะทะลุกรอบสูงสุดที่ยังอนุญาตให้ดึงกลับ |
| **SIG** | `ENABLED_PATTERNS` | `PAT2`, `PAT3-1`, `PAT3-3` *(ตัด `PAT3-2`)* | `Class C` | อ้างอิงผล Backtest OOS (`h4_sig_filter_playbook.md`) |
| **SIG** | `PAT1_BODY_MAX_PCT` | `0.40..0.50` | `Class U` `[HYPOTHESIS]` | ค่า Default จาก MQL5 [S2] — ต้องทดสอบแยก |
| **SIG** | `PAT_GAP_MAX_USD` | `5.0` | `Class U` `[HYPOTHESIS]` | ค่า Default จาก MQL5 [S2] |
| **SIG** | `SIG_MIN_RANGE_ATR` | `1.0 * ATR(14)` | `Class C` `[HYPOTHESIS]` | ผ่าน IS+OOS ทั้ง 3 รูปแบบใน Playbook |
| **SIG** | `COUNT_BAR_BODY_VIOLATION` | `> 50%` ของเนื้อเทียน SIG Bar | `Class B` | เกิน 50% = ไส้หลังซิกเทียม / ซิกชนซิก (ยกเลิก) |
| **Filter** | `DEAD_HOURS_TH` | `03:00` และ `11:00` น. ไทย (`20:00`, `04:00` UTC) | `Class C` | ตัดแท่ง H4 เวลาตาย (`NoDead`) |
| **Filter** | `HTF_CONFIRM_RULE` | `≥ 1 Active Unbroken SIG` ใน `(H6, H8, D1)` | `Class C` | OOS `+0.518R`, PF `2.01` (ห้ามใช้สีแท่งล่าสุดตรงกัน) |
| **Entry** | `RETEST_LEVEL_RANGE` | `60.0%–61.8%` ของ High–Low แท่ง SIG | `Class C` `[HYPOTHESIS]` | ชนะ 50% ใน OOS; เปรียบเทียบกับโหมด M5 Trigger |
| **Expiry** | `MAX_AWAY_ATR` | `1.2 * ATR(14)` จาก Close แท่ง SIG | `Class C` `[HYPOTHESIS]` | หนีเกิน 1.2 ATR → โซนหมดอายุ (ยกเลิก Limit) |
| **Risk** | `SL_MODE` | `post_wick ± 0.15 ATR` หรือ `300 pt จากกรอบ` | `Class B/C` | ต้องทดสอบ A/B ระหว่าง Structural vs Fixed |
| **Exit** | `EXIT_MODE` | `Partial 50% @ 1.5R + BE + Trail 2 H4 Bars` | `Class C` `[HYPOTHESIS]` | ชนะ Fixed RR 1:2 ใน OOS (ต้นฉบับไม่ระบุ = `Class U`) |
| **Cycle** | `CYCLE_RUN_USD` | `H1: 10`, `H4: 15/30`, `D1: 50/100` | `Class B` | ใช้คำนวณระยะเหลือถึง TP1/TP2 |
| **Costs** | `SPREAD_SLIPPAGE` | Exness Std `$1.99` / Raw `$0.25` + Slippage | `Class C` | บังคับคำนวณแบบ Buy@Ask, Sell@Bid |
| **MM** | `RISK_PER_TRADE_PCT` | `0.5%–1.0%` | `Class U` `[HYPOTHESIS]` | ต้นฉบับไม่เปิดเผยสูตรตายตัว |

### 7.2 Pseudocode แบบ Strictly Causal 100% (Zero Look-ahead Bias)

> **กฎเหล็กป้องกัน Look-ahead Bias ใน Pseudocode ด้านล่าง:**
> 1. **Closed Bar Only:** ประเมิน SIG, Counting Bar, ATR และ HTF Bias จากแท่งที่ปิดสมบูรณ์แล้วเท่านั้น (`close_time <= current_time`)
> 2. **HTF–LTF Alignment:** แท่ง H4 ที่เปิดเวลา `T` จะปิดและใช้งานได้จริงเมื่อเวลา `>= T + 4h` เท่านั้น (ห้ามใช้ `H4.close[T]` ภายในแท่ง M5 ระหว่าง `T` ถึง `T + 3h55m`)
> 3. **Worst-Case Intrabar Fill (SL-First):** หากแท่งเดียวกันแตะทั้ง SL และ TP (หรือแตะ Entry และ SL พร้อมกันในแท่งเดียว) ให้ตัดสินว่า **โดน SL ก่อนเสมอ**
> 4. **Realistic Costs:** Buy เข้าที่ `price + spread/2 + slippage`, ออกที่ `price - spread/2 - slippage` (Sell กลับด้าน)

```python
# ==============================================================================
# MAE PLA GREEN PEN — STRICTLY CAUSAL 100% BACKTEST ENGINE (PSEUDOCODE)
# ==============================================================================

PT = 0.01  # 1 จุด = $0.01 (Class B)

def snap_to_05(price: float) -> float:
    """ปัดราคาเข้าเลขลงท้าย 0 หรือ 5 (ทุก $5.00 ตาม Class B)"""
    return round(price / 5.0) * 5.0

def build_daily_frame(h4_bar_00utc) -> dict:
    """ตีกรอบวัน 1,000 จุด ณ 00:00 UTC (07:00 น. ไทย) [Class B]"""
    mid = snap_to_05(h4_bar_00utc.open)
    return {"mid": mid, "top": mid + 5.0, "bottom": mid - 5.0}

def detect_closed_sig_h4(h4_bars, i: int, atr_i: float):
    """
    ตรวจ PA/SIG บนแท่ง H4 ที่ปิดแล้ว index = i เท่านั้น (ห้ามแตะ i+1)
    คืนค่า (direction: +1/-1/0, pattern_name: str)
    """
    b0, b1, b2 = h4_bars[i - 2], h4_bars[i - 1], h4_bars[i]
    # Filter เวลาตาย: 03:00 น. ไทย (20:00 UTC) และ 11:00 น. ไทย (04:00 UTC) [Class C]
    if b2.open_time_utc.hour in (20, 4):
        return 0, None
    # Filter ขนาดแท่ง SIG >= 1.0 ATR [Class C]
    if (b2.high - b2.low) < 1.0 * atr_i:
        return 0, None

    mid_b1 = (b1.open + b1.close) / 2.0
    mid_b0 = (b0.open + b0.close) / 2.0

    # --- PAT2 (2 แท่งกลืนกิน/ปิดสวน > 50% เนื้อแท่งก่อน) ---
    if b1.is_bear and b2.is_bull and b2.close > mid_b1 and abs(b2.open - b1.close) <= 5.0:
        return +1, "PAT2"
    if b1.is_bull and b2.is_bear and b2.close < mid_b1 and abs(b2.open - b1.close) <= 5.0:
        return -1, "PAT2"

    # --- PAT3-1 (แดง -> โดจิ/พักเล็ก -> เขียว; ห้ามกรอง Body>=60%) ---
    b1_is_doji = abs(b1.close - b1.open) <= 0.30 * max(b1.high - b1.low, 1e-6)
    if b0.is_bear and b1_is_doji and b2.is_bull and b2.close > mid_b0:
        return +1, "PAT3-1"
    if b0.is_bull and b1_is_doji and b2.is_bear and b2.close < mid_b0:
        return -1, "PAT3-1"

    # --- PAT3-3 (แดง -> เขียวเล็ก -> เขียวใหญ่ >= 1 ATR) ---
    if b0.is_bear and b1.is_bull and b2.is_bull and (b1.body < b2.body) and b2.close > mid_b0:
        return +1, "PAT3-3"
    if b0.is_bull and b1.is_bear and b2.is_bear and (b1.body < b2.body) and b2.close < mid_b0:
        return -1, "PAT3-3"

    # หมายเหตุ: PAT3-2 ถูกตัดทิ้งตามผล Backtest Playbook [Class C]
    return 0, None

def confirm_counting_bar(sig_bar, count_bar, direction: int):
    """
    กฎเนื้อเทียน 50% (Body Violation / ซิกชนซิก) [Class B]
    ประเมินหลัง count_bar (i+1) ปิดสมบูรณ์แล้วเท่านั้น!
    """
    sig_mid_body = (sig_bar.open + sig_bar.close) / 2.0
    if direction == +1:
        # ถ้าแท่งนับปิดเนื้อต่ำกว่า 50% ของแท่ง SIG -> ไส้หลังซิกเทียม (ซิกชนซิก)
        if count_bar.close < sig_mid_body:
            return False, None
        post_wick = min(sig_bar.low, count_bar.low)
        return True, post_wick
    else:
        if count_bar.close > sig_mid_body:
            return False, None
        post_wick = max(sig_bar.high, count_bar.high)
        return True, post_wick

def run_strictly_causal_backtest(h4_bars, m5_bars, htf_closed_sigs, spread_usd, slippage_usd):
    """
    Event-driven loop บนแกนเวลาจริง (M5) โดยดึงข้อมูล H4/HTF เฉพาะที่ปิดแล้ว ณ เวลานั้น
    """
    active_zones = []
    open_trade = None
    trades_log = []
    half_sp = spread_usd / 2.0

    for m5 in m5_bars:
        now = m5.close_time_utc

        # 1. อัปเดตสถานะ H4 ที่เพิ่งปิดสมบูรณ์ ณ เวลา <= now (Zero Look-ahead)
        if just_closed_h4_bar(now):
            idx = latest_closed_h4_index(now)
            # ตรวจ Counting Bar ของ Pending SIG จากแท่ง idx-1
            for z in pending_sigs_from(idx - 1):
                ok, post_wick = confirm_counting_bar(h4_bars[idx - 1], h4_bars[idx], z.dir)
                if ok and has_htf_active_unbroken_sig(htf_closed_sigs, now, z.dir, min_tfs=1):
                    z.status = "CONFIRMED"
                    z.active_from = now  # เริ่มใช้ได้ตั้งแต่แท่งถัดไปเป็นต้นไปเท่านั้น
                    z.post_wick = post_wick
                    # ระดับรีเทส 60% High-Low Range [Class C]
                    rng = z.sig_bar.high - z.sig_bar.low
                    z.entry_limit = (z.sig_bar.high - 0.60 * rng) if z.dir == +1 else (z.sig_bar.low + 0.60 * rng)
                    z.sl = (post_wick - 0.15 * z.atr) if z.dir == +1 else (post_wick + 0.15 * z.atr)
                    active_zones.append(z)
            # สแกน Pending SIG ใหม่จากแท่ง idx ที่เพิ่งปิด
            d, pat = detect_closed_sig_h4(h4_bars, idx, atr_h4[idx])
            if d != 0:
                register_pending_sig(idx, d, pat, h4_bars[idx], atr_h4[idx])

        # 2. จัดการออเดอร์ที่เปิดอยู่ (Worst-case SL-First + Partial 50% @ 1.5R + BE + Trail 2 H4)
        if open_trade is not None:
            # ตรวจ SL ก่อน TP เสมอในแท่งเดียวกัน (Pessimistic SL-First)
            hit_sl = (m5.low - half_sp <= open_trade.cur_sl) if open_trade.dir == +1 else (m5.high + half_sp >= open_trade.cur_sl)
            hit_tp1 = (not open_trade.partial_done) and (
                (m5.high - half_sp >= open_trade.tp1) if open_trade.dir == +1 else (m5.low + half_sp <= open_trade.tp1)
            )
            if hit_sl:
                close_remaining_position(open_trade, open_trade.cur_sl - open_trade.dir * slippage_usd)
                trades_log.append(open_trade)
                open_trade = None
                continue
            if hit_tp1:
                close_partial(open_trade, fraction=0.50, fill_price=open_trade.tp1)
                open_trade.partial_done = True
                open_trade.cur_sl = open_trade.entry_fill  # Move SL to Break-Even
            # อัปเดต Trailing Stop เมื่อแท่ง H4 ปิด (ใช้ Low/High ของ 2 แท่ง H4 ล่าสุดที่ปิดแล้ว)
            if open_trade.partial_done and just_closed_h4_bar(now):
                idx = latest_closed_h4_index(now)
                if open_trade.dir == +1:
                    trail = min(h4_bars[idx].low, h4_bars[idx - 1].low)
                    open_trade.cur_sl = max(open_trade.cur_sl, trail)
                else:
                    trail = max(h4_bars[idx].high, h4_bars[idx - 1].high)
                    open_trade.cur_sl = min(open_trade.cur_sl, trail)
            continue

        # 3. ตรวจหมดอายุ / พังของ Active Zones และหาจังหวะเข้า (Limit 60% หรือ M5 Trigger)
        for z in list(active_zones):
            # 3.1 พัง: ราคาปิดทะลุไส้หลังซิก [Class B]
            if (z.dir == +1 and m5.close < z.post_wick) or (z.dir == -1 and m5.close > z.post_wick):
                active_zones.remove(z); continue
            # 3.2 หมดอายุ: ราคาวิ่งหนีเกิน 1.2 ATR ก่อนมารีเทส [Class C]
            away = (m5.high - z.sig_bar.close) if z.dir == +1 else (z.sig_bar.close - m5.low)
            if away > 1.2 * z.atr:
                active_zones.remove(z); continue
            # 3.3 ตรวจเงื่อนไขเข้า Limit Order 60% (Worst-case: ถ้าแท่ง Fill ทะลุ SL ด้วย = แพ้ -1R ทันที)
            touched_entry = (m5.low <= z.entry_limit) if z.dir == +1 else (m5.high >= z.entry_limit)
            if touched_entry:
                entry_fill = z.entry_limit + z.dir * (half_sp + slippage_usd)
                risk = abs(entry_fill - z.sl)
                if risk <= spread_usd * 1.2:
                    active_zones.remove(z); continue
                hit_sl_same_bar = (m5.low <= z.sl) if z.dir == +1 else (m5.high >= z.sl)
                if hit_sl_same_bar:
                    trades_log.append(make_stopped_out_trade(z, entry_fill, risk))
                else:
                    open_trade = Trade(
                        dir=z.dir, entry_fill=entry_fill, cur_sl=z.sl, risk=risk,
                        tp1=entry_fill + z.dir * 1.5 * risk, partial_done=False
                    )
                active_zones.remove(z)
                break

    return trades_log
```

---

## รายการแหล่งอ้างอิงทั้งหมด (Reference Register)

### กลุ่ม Class A (ช่องเจ้าของระบบโดยตรง)
1. **YouTube — `แม่ปลา ปากกาเขียว`** (`UCTfQKioyuGK_GzrAuOCnnQQ`):
   - *สอนฟรี‼️ ตั้งแต่พื้นฐานระบบ ฉบับ Original* (1:43:04) — https://www.youtube.com/watch?v=FaCsLGRB2ps
   - *กรอบสำคัญระบบปากกาเขียว [16/10/69]* (1:28:02) — https://www.youtube.com/watch?v=BjamR3clED4
   - *วิเคราะห์กราฟหน้างานตามระบบปากกาเขียว [4/12/2569]* (1:52:01) — https://www.youtube.com/watch?v=oWkOmC8nRao

### กลุ่ม Class B (ผู้สอนหลักและชุมชนที่อธิบายสอดคล้องกันหลายแหล่ง)
2. **YouTube — `ครูลูกแก้ว #ลูกแก้วเทรดทอง`** (`UC9-rswmkOAioQwMpNdOT7ow`):
   - *EP.1 พื้นฐานระบบแม่ปลาปากกาเขียว* — https://www.youtube.com/watch?v=NwMl2cUMb-A
   - *EP.2 เทรน ชนะ กรอบ กรอบ ชนะ Sig* — https://www.youtube.com/watch?v=ESHDuiVPJow
   - *EP.3 แนวรับ - แนวต้าน* — https://www.youtube.com/watch?v=jBEM-vWYj_o
   - *EP.4 เบรก M5 เงินล้าน* — https://www.youtube.com/watch?v=UV5NijhjfJ8
   - *EP.1 วงจรกราฟ ระบบปากกาเขียว* — https://www.youtube.com/watch?v=Mn3WtkcwdWY
   - *EP.6 ขยี้จุดเข้า M1 M5* — https://www.youtube.com/watch?v=16KoS7d-koI
   - *EP.7 วิชาเก็บบอดี้ (เข้าจากไส้หลัง Sig)* — https://www.youtube.com/watch?v=h5EKh1EEPUc
3. **YouTube — `โปรแอ๊งค์ คนบ้ากราฟ`** (`UCNLMr9eyPUccQbNbx3YGNFQ`):
   - *ไส้หลังซิกแท้ vs ไส้หลังซิกเทียม แยกยังไง? กฎเนื้อเทียน 50%* — https://www.youtube.com/watch?v=3vifPuT3rGU
   - *3 รูปแบบการพักตัว ที่ต้องรู้เวลาดูวงจรกราฟ ในระบบปากกาเขียว* — https://www.youtube.com/watch?v=BaH_DyHZ0EI
   - *เทรดทอง H4 รอราคาย่อแล้วเข้าตรงไหน? 2 วิธีเก็บบอดี้ (SIG H4)* — https://www.youtube.com/watch?v=90WkWBxzkYk
   - *เงื่อนไขของเวลา กับการเก็บ Body เวลาเทรด SIG (เก็บลึกหรือตื้น?)* — https://www.youtube.com/watch?v=1PM2K77ibZ8
   - *วิธีเขียนแผนการเทรดทองคำ ทำเองได้ทันที (ตีกรอบ ATH + แนวรับแนวต้านเลข 0/5)* — https://www.youtube.com/watch?v=uV-XdijBJX0
   - *SIG หลุดกรอบไซด์เวย์แล้วย้อนทดสอบ เข้าตรงนี้มักวิ่งไกล* — https://www.youtube.com/watch?v=gGTJvODnMFM
4. **YouTube — `ผีเสื้อเทรดทอง`** (`UCiPNHr_X1BWqr6jgukyz5Hg`):
   - *Ep.1 พื้นฐานระบบแม่ปลาปากกาเขียว(แบบองค์รวม)* — https://www.youtube.com/watch?v=82t5p9BUcyU
   - *Ep.3 5 ท่าเทรด* — https://www.youtube.com/watch?v=Rczunj-R5HE
   - *ep.4 จุดเข้า 3 เงื่อนไข* — https://www.youtube.com/watch?v=nw6ZSioH7Hk
   - *เงื่อนไขวางแผนการเข้าเทรด โดยใช้ไส้หลัง Sig ระหว่าง tf เป็นจุดเช็ค* — https://www.youtube.com/watch?v=dergaxaJVUE
   - *การใช้งานกรอบ,รอบ,ซิก,กรอบATH ระบบปากกาเขียว* — https://www.youtube.com/watch?v=rFvCZVB6Vv8
5. **YouTube — `Swing Trade เปลี่ยนชีวิต by ครูมะเหมี่ยวครูแนน`**:
   - *Pa 5 รูปแบบ (Sig) ของระบบแม่ปลาปากกาเขียว* (`#ขอบคุณพ่อชลแม่ปลา`) — https://www.youtube.com/watch?v=Q1WJlGr04xI

### กลุ่ม Class C (เอกสารสรุปบุคคลที่สาม, Indicator และผล Backtest ภายใน)
6. **FlipHTML5 [S1]:** *เอกสาร สอนระบบแม่ปลา 2* (16 หน้า, ศิษย์พี่ "จ้าว") — https://fliphtml5.com/wondeun/cuhj/
7. **MQL5 [S2]:** *Mae Pla Green Pen Analysis Framework* (Parinya Thipchart) — https://www.mql5.com/en/market/product/167379
8. **TradingView [S3–S7, S14]:**
   - *Green Pen Indi by Wachi* — https://www.tradingview.com/script/WlSAVZKx/
   - *Grob Wan 1000 Jood* (iCombOi) — https://www.tradingview.com/script/Vbl1IzAX-Grob-Wan-1000-Jood-Mae-Pla-Pakka-Khiao-Green-Pen-System/
   - *Mae pra prakka keaw Daily range 1000 points* (kramkrab) — https://www.tradingview.com/script/VXOzXk73-Mae-pra-prakka-keaw-Daily-range-1000-points-Grob-wan-1000jud/
   - *MPGP Dashboard ALL Frame V3.2* (jarayg) — https://www.tradingview.com/script/SdVcmM4C-MPGP-Dashboard-ALL-Frame-Date-and-Time-V-3-2/
   - *Round Levels 0/5 MotherFish by Pro Anchor* — https://www.tradingview.com/script/WSdFPwwa-Round-Levels-0-5-MotherFish-by-Pro-Anchor/
   - *ATH_Por_Chon (กรอบ ATH พ่อชล)* — https://www.tradingview.com/script/qTE5O2oy-GRob-ATH-PhorChon/
9. **Lemon8 & Facebook [S9–S15]:** `@google_nine`, `@userursdiwwff4`, เพจ `สองพี่น้องสอนเทรด`, เพจ `Traderbannok`, ฟอรัม `thaiforextrading.com`
10. **เอกสารวิจัยและ Backtest ภายใน:** `F:\XAUUSD_AI_Suite\docs\maepla-greenpen-research\00..04` และ `F:\XAUUSD_AI_Suite\docs\h4_sig_filter_playbook.md`

---

## สรุปช่องว่างของข้อมูล (`Class U`) ที่ต้องนำไปพิสูจน์ด้วย Python Backtest บนข้อมูล MT5 จริง

รายการต่อไปนี้ยังไม่เปิดเผยตัวเลขตายตัวในแหล่งสาธารณะ และควรตั้งเป็น **Experiment Matrix** เพื่อทำ Walk-Forward Validation บนข้อมูลจริง (`XAUUSDm` Exness MT5, M1/M5/H1/H4/D1):

1. **นิยามเชิงตัวเลขของ `PAT1` (และตรวจสอบว่า `PAT1` มี Edge บน H4/H1 หรือไม่):** ทดสอบช่วง `Body/Range ∈ {0.30, 0.40, 0.50}` และตำแหน่งเนื้อเทียน `≥ 0.50..0.60`
2. **การเปรียบเทียบโหมดเข้า `Limit 60% High–Low` vs `M5 Break/Confirmation` vs `OVL (≤ 200–300 จุด)`:** วัด Trade-off ระหว่าง Win Rate, Missed Trades และ Net Expectancy หลังหัก Exness Standard Spread (`$1.99`) vs Raw Spread (`$0.25`)
3. **ลำดับความสำคัญของ Stop Loss (`Fixed 200/300 จุด` vs `300 จุดจากกรอบ` vs `ไส้หลังซิก ± 0.15 ATR`):** ทดสอบว่า SL แบบไหนทนทานต่อความผันผวนของทองคำยุค `$2,500–$3,000+` ได้ดีที่สุดใน OOS
4. **เกณฑ์ Time Expiry และกฎกรอบพังเชิงตัวเลข:** ทดสอบ `max_wait ∈ {6, 12, 18, 24}` แท่ง H4 และระยะเบรกกรอบวัน 1,000 จุดที่ให้สัญญาณ Breakout แม่นยำที่สุด
5. **กฎ "ซิกค้าง" และ "กฎเวลาท้ายชั่วโมง H1 (นาทีที่ 50)":** สร้างตัวแปร `h1_last_10m_counter_pa` บนข้อมูล M5 เพื่อวัดว่าแยกการเก็บ Body ลึก vs ตื้นได้จริงอย่างมีนัยสำคัญทางสถิติหรือไม่
6. **Position Sizing, Max Daily Loss และ Correlation Limit:** ทดสอบ Fixed Fractional Risk (`0.5%` vs `1.0%`) พร้อม Monte Carlo Simulation (1,000 รอบ) เพื่อประเมิน Max Drawdown ที่ระดับความเชื่อมั่น 95%
