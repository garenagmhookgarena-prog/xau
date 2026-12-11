# Mae Pla Green Pen (แม่ปลา ปากกาเขียว) — Source Register

> จัดทำ: 2026-12-10 (Asia/Bangkok). รวบรวมหลักฐานที่ยืนยันได้จากแหล่งสาธารณะเท่านั้น.
> Evidence Class: A = ยืนยันจากเจ้าของระบบโดยตรง · B = หลายแหล่งอิสระสนับสนุน · C = คำอธิบายบุคคลที่สามแหล่งเดียว · D = สมมติฐาน · U = ยังไม่มีข้อมูล

## สรุปสถานะสำคัญ (ก่อนเริ่มถอดรหัส)

1. **ยังไม่พบช่อง/เอกสารทางการของเจ้าของระบบที่ยืนยันได้** — แหล่งที่พบทั้งหมดเป็น "บุคคลที่สาม" (นักเรียนสรุป, ผู้ทำ Indicator, เพจสอนเทรด, ฟอรัม). กฎที่ระบุเป็น "ของต้นฉบับ" โดยตรงจึงยัง **U (UNKNOWN)** ในแง่หลักฐานจากเจ้าของ จนกว่าจะพบช่องทางการ.
2. แหล่งที่รวยที่สุดที่พบคือ fliphtml5 "เอกสาร สอนระบบแม่ปลา 2" (16 หน้า, เผยแพร่ Dec 19 2024) — เป็นเอกสารสอนที่อัปโหลดโดยบุคคลที่สาม แต่มีกฎตัวเลขจำนวนมาก.

## แหล่งที่พบและหลักฐาน (เรียงตามน้ำหนัก)

### [S1] fliphtml5 — "เอกสาร สอนระบบแม่ปลา 2" (16 หน้า) — Class C (เอกสารบุคคลที่สาม)
URL: https://fliphtml5.com/wondeun/cuhj/
ข้อความหน้าเอกสารถูกเข้ารหัสใน `fliphtml5_pages` (config.js) แต่ถูก index โดย search engine แล้ว.
คำพูดที่ยืนยันได้ (จาก snippet):
- "1.ตีกรอบปลายไส้H4 ตีกรอบบนก่อนแล้วตีกรอบล่างโดยใช้1,000 จุด ขยับเส้นกรอบล่างให้ได้ จุดสัมผัส 7-17 จุด(คือกรอบที่แข็งแรง) แล้ววัดระยะจากเส้นล่างไปเส้นบน1,000 จุด" — หน้า 2
- "H4=วิ่งรอบ1,500จุด(100%) /พักตัว 300-500จุด หรืออาจจะ H4= วิ่งรอบ 3,000จุด พักตัว500-1,000จุด" — หน้า 7
- "เข้าด้วยการพักตัวครบรอบ H1 H4 D1 W1 MN" 
- "สวนได้SL 300 จุดจากกรอบวัน"
- "พักตัวน้อยแล้วไปต่อ แต่ไม่ควรพักตัวเกินไส้หลังSig แล้วจะวิ่งต่อให้ครบ … ไส้หลังSigไม่ถูกทำลาย (Sigที่ดีควรเกิดใกล้กรอบ"
- "จุดสังเกต กรณีมี Sig ค้ำ Sig เช่นมี Sig H4 ค้ำ H1 ในทิศทางเดียวกันเมื่อครบรอบ H1 อาจจะทำให้ถูกลากได้ ควรเข้าการพักตัวของH4"

### [S2] MQL5 — "Mae Pla Green Pen Analysis Framework" (Parinya Thipchart, v1.5) — Class C
URL: https://www.mql5.com/en/market/product/167379 (เผยแพร่ 2 มี.ค. 2026, อัปเดต 22 เม.ย. 2026)
เป็น Indicator บุคคลที่สาม (free) ที่แปลงกฎเป็นโค้ด. ตัวเลขสำคัญ (ทั้งหมดเป็นค่า default ที่ผู้เขียนกำหนดเอง = C, ไม่ใช่ค่าต้นฉบับที่ยืนยัน):
- ตรวจ 9 TF: M1,M5,M15,M30,H1,H4,D1,W1,MN
- PAT1 (แท่งเดียว): body < % ของ range (default 40% → เปลี่ยน 50% ใน v1.02), อยู่ใกล้สุดของ range (min body position default 60% → 50%)
- PAT2 (สองแท่ง): แท่งที่ 2 ปิดสวนทาง, body > % ของแท่งแรก (default 50%), gap ระหว่างสองแท่ง (default $5)
- PAT3 (สามแท่ง): แท่งวิ่ง + แท่งพักเล็ก + แท่งยืนยัน, gap $5, แท่งยืนยันปิดเกิน threshold (50%)
- "Confirmed vs Potential": หลังเกิด pattern ต้องรอ "แท่งนับ" (counting bar); แท่งนับยังไม่ปิด = Potential; ปิด = Confirmed (ล็อก SL)
- Body violation: body แท่งนับเกิน threshold → ยกเลิก pattern
- Daily frame: 3 เส้นรอบ daily open ปัดเป็น step (บน=open+step, กลาง=open, ล่าง=open−step)
- ATH lines: สแกน H4, ลากเส้นเมื่อ high ของแท่งก่อนชั่วโมงตัด (default 12:00 UTC) เกิน ATH เดิมเป็น step (default $10)
- Grid ราคา $5
- TP ต่อ TF: M1/M5/M15/M30 TP1=0 TP2=0; H1 TP1=10 TP2=0; H4 TP1=15 TP2=30; D1 TP1=50 TP2=100; W1 TP1=150 TP2=300; MN TP1=300 TP2=1000 (หน่วยใน indicator เป็น USD)
- แนะนำ: XAUUSD, broker server GMT+0

### [S3] TradingView — "Green Pen Indi by Wachi" (oriounited) — Class C
URL: https://www.tradingview.com/script/WlSAVZKx/
- พล็อต "1,000-Point Daily Range (กรอบวัน 1000 จุด)"
- "Broker Feed: City Index or Exness ... ensure the 07:00 AM candle closes align perfectly with the Green Pen system" → แท่ง H4/วัน ปิดที่ 07:00 (เวลาไทย) = 00:00 UTC

### [S4] TradingView — "Grob Wan 1000 Jood" (iCombOi) — Class C
URL: https://www.tradingview.com/script/Vbl1IzAX-Grob-Wan-1000-Jood-Mae-Pla-Pakka-Khiao-Green-Pen-System/
- Daily Support-Resistance channel กว้าง 1,000 จุด

### [S5] TradingView — "Mae pra prakka keaw Daily range 1000 points" (kramkrab) — Class C
URL: https://www.tradingview.com/script/VXOzXk73-Mae-pra-prakka-keaw-Daily-range-1000-points-Grob-wan-1000jud/
- วาดกรอบวันทุกวันเวลา 07:00 (เวลาไทย); H4 เปิด/ปิดที่ 07:00 เวลาไทย

### [S6] TradingView — "MPGP Dashboard ALL Frame V3.2" (jarayg) — Class C
URL: https://www.tradingview.com/script/SdVcmM4C-MPGP-Dashboard-ALL-Frame-Date-and-Time-V-3-2/
- "MPGP Journal Sync: บันทึกราคาไส้หลังซิก ... WK, D1, H4, H1 ... คำนวณ TP1/TP2 ให้ทันที"
- "ควบคุมเส้นนัยยะ 0 และ 5" → ยืนยันแนวคิด "เลขลงท้าย 0 และ 5"

### [S7] TradingView — "Round Levels 0/5 MotherFish by Pro Anchor" (sake.w) — Class C
URL: https://www.tradingview.com/script/WSdFPwwa-Round-Levels-0-5-MotherFish-by-Pro-Anchor/
- "กรอบนัยยะ 0/5 แม่ปลาปากกาเขียว by โปรแอ๊งค์", "ใช้ Step เป็นหน่วย 'จุด'"

### [S8] TradingView — "MaPla Green Pen - PaTom Graded Zones" — Class C
URL: https://www.tradingview.com/script/... (จาก snippet หน้า pivot points)

### [S9] Lemon8 — @google_nine (หลายโพสต์, ก.ย. 2025) — Class C
- "PA 5 รูปแบบ (Pa/Sig)" — 7545138894090633744
- "ไส้หลัง Sig ... นับรอบวิ่ง" — 7545278942337434128
- "3 ท่าทำกำไร: กรอบวันเช้า, ครบรอบ TP, Sig H4" — 7547239703784030721
- "สรุปเงื่อนไขเข้าไม้ SW (ตัวอย่าง XAUUSD 1H)" — 7545839940236558864
- "วิธีเข้าออเดอร์เมื่อเกิด Sig: เข้าเลย / รอย่อ / รอเบรก" — 7545367674671383041
- "นับรอบวิ่ง TF H4 เมื่อเจอ PA" — 7543876916751630849

### [S10] Lemon8 — @userursdiwwff4 — Class C
- "ระบบเทรดแม่ปลาปากกาเขียว สรุปรอบวิ่ง H4 (1500–3000 จุด) + วิธีดู Sig ค้าง" — 7523984926556865032
- "รอบวิ่งคืออะไร + PA 5 รูปแบบ" — 7522655004285534728

### [S11] Facebook — "สองพี่น้องสอนเทรด" — Class C
URL: https://www.facebook.com/2twosiblings
- "ไส้อนุมาน = การคาดการณ์ ยังไม่ยืนยัน"; "ไส้หลัง Sig ที่สมบูรณ์ = ต้องรอให้คอนเฟิร์มก่อน"
- "TF Day Pa Sell P2: จะต้องย้อนเก็บ Body จากนั้น เวลา 15.00 น."

### [S11b] Facebook "สองพี่น้องสอนเทรด" — คำศัพท์เพิ่มเติม — Class C
- "การใช้งานไส้หลัง Sig **หรือ จุดเช็ค**" → "Check Point" = ไส้หลัง Sig (จุดเช็ค = จุดอ้างอิงนับรอบ/วาง SL)
- "การคาดการณ์เก็บ Body" → การฉาย/คาดการณ์จุดที่ราคาจะ "ย้อนเก็บ body"
- คำถามนักเรียน: "กราฟครบรอบแล้วมีแท่งต่อจะรู้ได้ยังไงว่าจะเข้าตอนไหน… ไส้หลัง sig เราจะรู้ตอนไหนว่าจุดนี้คือจะเริ่มนับไป TP"
- "ไส้อนุมาน = การคาดการณ์ ยังไม่ยืนยัน"; "ไส้หลัง Sig ที่สมบูรณ์ = ต้องรอให้คอนเฟิร์มก่อน"

### [S12] Facebook — "Pla Thanyawin" / "Fishy Academy: ลูกปลา ค้าทอง" — Class C
URL: https://www.facebook.com/fishy.thanyawin
- "หลักการตีกรอบวัน และวิธีใช้งาน ในระบบแม่ปลาปากกาเขียว"

### [S13] ฟอรัม thaiforextrading.com — Class C
URL: https://thaiforextrading.com/forum/... มีใครเคยเรียนกับแม่ปลาปากกาเขียวไหมครับ
- "ต้องดูซิก คือเกิด PA (ซึ่งมีรูปแบบเยอะมาก) และดูแต่ละ TF ว่าเกิดที่ไหนและเล่นเป็นรอบๆ ตาม TF"

## หน่วยวัดที่ต้องระวัง (Point / Pip / USD)
- "จุด" (point) ใน XAUUSD ราคา 2 ตำแหน่ง = 0.01 USD. ดังนั้น "กรอบวัน 1000 จุด" = $10, "H4 วิ่งรอบ 1,500 จุด" = $15, "3,000 จุด" = $30.
- ค่านี้สอดคล้องกับ MQL5 [S2] ที่ให้ H4 TP1=15 / TP2=30 (USD) และ W1=150/300, MN=300/1000.
- สถานะ: เป็นการตีความจากหลายแหล่ง → สมเหตุสมผล แต่ยังต้องยืนยันหน่วยจากต้นฉบับ (U ในแง่เจ้าของระบบ).

### [S14] TradingView — "ATH_Por_Chon (กรอบ ATH พ่อชล)" (kramkrab) — Class C
URL: https://www.tradingview.com/script/qTE5O2oy-GRob-ATH-PhorChon/
- "เป็น indicator แสดงกรอบ All Time High ของพ่อชลในระบบเทรด แม่ปลาปากกาเขียว"
- → ระบุผู้คิดค้น "กรอบ ATH" = "พ่อชล" (Por Chon) — บุคคลที่สามอ้าง (ยังไม่ยืนยันตัวตน)

### [S15] Facebook — "Traderbannok (เทรดเดอร์บ้านนอก)" — Class C
URL: https://www.facebook.com/100077448827841
- "หลักการตีกรอบ ระบบเทรดแม่ปลาปากกาเขียว … ตีปลายไส้หรือเนื้อเทียน" → ยืนยันการตีกรอบเลือกได้จาก "ปลายไส้ (wick tip)" หรือ "เนื้อเทียน (body)"

### [S16] Fastwork — ebook สรุป ฿399 (puiONA) — Class C
URL: https://fastwork.co/user/ona0902/tutoring-19368730
- ขาย ebook สรุป "ระบบแม่ปลาปากกาเขียว" จากประสบการณ์ตรง (reseller, ไม่ใช่เจ้าของ)

### [S17] TradingView — "GreenPen 1.2" (anusorn_panya) — Class C
URL: https://www.tradingview.com/script/obW8ekJq/

### [S18] TradingView — "MaPla Green Pen – PaTom Graded Zones" (tomgoodcarkhonsan) — Class C
URL: https://www.tradingview.com/script/jla258Jh/

### [S19] Lemon8 — @tradedailyy (รีวิวหนังสือ ฿499) — Class C
URL: https://www.lemon8-app.com/@tradedailyy/7411026825532441089
- "เจอหนังสือนี้มาจากเพจใน Facebook … ราคา 499 บาท" → มีหนังสือขายผ่านเพจ Facebook (ชื่อเพจไม่เปิดเผย)

## ตัวตนเจ้าของระบบ (ผลการสอบสวน)
- **เจ้าของ = "แม่ปลา" (Mae Pla)** — ถูกอ้างโดยบุคคลที่สามเท่านั้น (iCombOi: "invented and discovered by Mae Pla"). ไม่พบชื่อจริง / เพจ / Line / academy ที่ยืนยัน → **U (UNKNOWN)**.
- **ผู้คิดค้น "กรอบ ATH" = "พ่อชล" (Por Chon)** — อ้างโดยบุคคลที่สาม (S14) → C.
- "Fishy Academy / ลูกปลา ค้าทอง" (Pla Thanyawin) = **นักเรียน ไม่ใช่เจ้าของ** (โพสต์ถามครู).
- ไม่พบช่อง YouTube / TikTok / Facebook / Line ทางการของระบบ.

## สิ่งที่ยังหาไม่พบ (UNKNOWN)
- ช่อง YouTube / เพจ / Line ทางการของ "แม่ปลา ปากกาเขียว" ที่ยืนยันตัวตนเจ้าของระบบ
- เอกสาร "สอนระบบแม่ปลา 1" และ "3" (ถ้ามี)
- ค่าตัวเลข PAT/PA/Sig ที่ยืนยันจากเจ้าของระบบโดยตรง
