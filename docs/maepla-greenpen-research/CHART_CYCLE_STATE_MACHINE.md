﻿รายงานวิจัยเชิงลึก: โครงสร้าง "วงจรกราฟ (Chart Cycle)" และ "3 รูปแบบการพักตัว" ระบบแม่ปลาปากกาเขียว (ระดับ State Machine เชิงคณิตศาสตร์)
สถานะเอกสาร: Research Specification สำหรับ F:\XAUUSD_AI_Suite (Strictly Causal 100% — ไม่มี Look-ahead Bias)
หมายเหตุขอบเขตข้อมูลตั้งต้น: รายงานนี้สังเคราะห์จากแหล่งข้อมูลสาธารณะปฐมภูมิและทุติยภูมิ (คลิปสอนสดและคลิปอธิบายของแม่ปลา, ครูลูกแก้ว, โปรแอ๊งค์ คนบ้ากราฟ, ครูมะเหมี่ยวครูแนน, เทรดเดอร์บ้านนอก, น้ำก้นแก้ว และบทความสรุประบบปากกาเขียว) เนื่องจากสภาพแวดล้อมนี้ไม่สามารถเข้าถึงไฟล์ภายในเครื่อง F:\XAUUSD_AI_Suite\docs\ ได้โดยตรง พารามิเตอร์ใดที่ยังไม่ปรากฏนิยามเชิงตัวเลขตายตัวในแหล่งสาธารณะจะถูกกำกับด้วย Class U [HYPOTHESIS] เพื่อให้สามารถนำค่าจาก MAEPLA_DEEP_RESEARCH_REPORT.md และ h4_sig_filter_playbook.md มาเทียบปรับ (Calibrate) และทดสอบต่อได้ทันที
มาตรฐานระดับหลักฐาน (Evidence Classification)
ระดับหลักฐาน
	นิยาม
	ตัวอย่างแหล่งอ้างอิงในรายงานนี้
	Class A
	คำอธิบายโดยตรงจากเจ้าของระบบ (แม่ปลา ปากกาเขียว)
	คลิปแม่ปลาอธิบาย OVL กรอบ (0V3goMB3i-c), คลิปแม่ปลาไล่วงจรกราฟและเขียนแผน (7gosxWxkA64)
	Class B
	ผู้สอนสายตรง/โค้ชในระบบปากกาเขียวหลายแหล่งยืนยันตรงกัน
	ครูลูกแก้ว (kbeTRMor0F4, ESHDuiVPJow, vMJt-gLxdZw), โปรแอ๊งค์ (BaH_DyHZ0EI), ครูมะเหมี่ยวครูแนน (-1ErrpgVhy0), น้ำก้นแก้ว (XwrEf4V-RMU), JingJai_Trader (jIEg_Xu2DuM), เทรดเดอร์บ้านนอก (CzsnaRh8egw)
	Class C
	สรุปโดยบุคคลที่สาม / บทความชุมชน
	บทความสรุปวงจรกราฟและกรอบวันบน Lemon8
	Class U [HYPOTHESIS]
	ไม่เปิดเผยค่าตัวเลขตายตัวในแหล่งสาธารณะ — เสนอเป็นสมมติฐานเชิงคณิตศาสตร์เพื่อทำ Ablation Test
	ค่าเกณฑ์ min_sw_bars, สัดส่วน doji_body_ratio, ขีดจำกัด ATR ของกรอบ SW แคบ/กว้าง
	________________


หมวด 1: สถานะทั้ง 4 ของ "วงจรกราฟ" (4-Stage Chart Cycle State Machine)
ในระบบแม่ปลาปากกาเขียว วงจรชีวิตของกราฟในทุก Timeframe (H1, H4, D1, W1) หมุนวนเป็นลำดับ 4 เฟสหลักอย่างต่อเนื่อง: Sideway (SW) → Breakout SIG → Cycle Run (TP1/TP2) → Cycle End / Rest (พักตัว) → กลับสู่ SW (Class A/B: 7gosxWxkA64, kbeTRMor0F4 [00:07:40–00:09:40], BaH_DyHZ0EI [00:00:10–00:00:30], jIEg_Xu2DuM [00:00:20–00:00:35])
1.1 เฟส Sideway (SW — กรอบสะสมแรง)
มิติการวิเคราะห์
	กฎและนิยามเชิงระบบ
	ระดับหลักฐาน
	Entry Condition (เข้าสู่ SW)
	1. เกิดหลังกราฟวิ่งครบรอบ TP แล้วพักตัวจนเกิด PA ฝั่งตรงข้ามที่มีไส้หลังซิกสมบูรณ์ ตามด้วย PA กลับมาอีกฝั่งที่มีไส้หลังซิกสมบูรณ์ ("ซิกชนซิก = ไซด์เวย์")<br>2. หรือเมื่อราคาวิ่งย้อนกลับมา ทำลายจุดเช็ค (ปลายไส้หลังซิก) ของชุด SIG ล่าสุด ให้ตีกรอบ SW ครอบสวิง High–Low นั้นทันที
	Class B (BaH_DyHZ0EI [00:01:40–00:02:30], ESHDuiVPJow [02:35:45], XwrEf4V-RMU [00:01:10–00:01:45])
	ลำดับการเกิดข้าม TF
	เมื่อ TF ใหญ่ครบรอบ TP กราฟจะเข้า SW ใน TF เล็กกว่าก่อน แล้วจึงเข้า SW ใน TF ตัวเอง (H1 ครบ → M5/M15/M30 SW ก่อน; H4 ครบ → H1 SW ก่อน; D1 ครบ → H4 SW ก่อน)
	Class B (kbeTRMor0F4 [00:17:05–00:19:45])
	การแยก SW แคบ vs SW กว้าง
	SW แคบ: ความกว้างกรอบ < target1_pts ของ TF นั้น (เช่น H1 กว้าง 800 จุด < 1,000 จุด) → "ไซด์เวย์มีแต่กรอบ ไม่มีรอบวิ่ง" ห้ามหวัง TP ตามรอบ<br>SW กว้าง: ความกว้างกรอบ >= target1_pts (เช่น H1 กว้าง 2,000 จุด หรือ H4 กว้าง 5,000 จุด) → ซิกภายในกรอบสามารถวิ่งครบรอบ TP1 ได้ แต่ต้องเก็บกำไรที่ขอบกรอบหรือ TP1 เท่านั้น
	Class B (kbeTRMor0F4 [00:50:00–00:54:50])
	จำนวนแท่งและเกณฑ์ ATR (สำหรับโค้ด)
	แหล่งสาธารณะไม่กำหนดจำนวนแท่งหรือตัวคูณ ATR ตายตัว จึงเสนอสมมติฐาน:<br>- min_sw_bars = 4 แท่งปิด (หรือเกิด PA สวนฝั่งครบ 1 คู่)<br>- narrow_sw: box_width_pts < target1_pts หรือ box_width <= 2.0 * ATR(14)<br>- แยก SW จริง vs พักตัวชั่วคราว: พักตัวชั่วคราวใช้เพียง 1–2 แท่งโดยไม่ทำลายจุดเช็คและไม่เกิด PA ฝั่งตรงข้ามที่มีไส้หลังซิก
	Class U [HYPOTHESIS]
	1.2 เฟส SIG พาหลุดกรอบ SW (BREAKOUT — Breakout SIG)
มิติการวิเคราะห์
	กฎและนิยามเชิงระบบ
	ระดับหลักฐาน
	องค์ประกอบของ SIG สมบูรณ์
	SIG = PA (5 รูปแบบ) + ไส้หลังซิก (Post-SIG Wick) โดยแท่ง PA ต้องมีเนื้อเทียนปิดคลุม/เกิน 50% ของแท่งก่อนหน้า (ตามเงื่อนไข PAT1–PAT5) และแท่งถัดไป (แท่งไส้หลังซิก) ต้อง ไม่ปิดเนื้อเทียนย้อนกลับเกิน 50% ของชุด PA และไม่ทำลายปลายไส้ของชุด PA
	Class A/B (7gosxWxkA64 [00:00:25–00:01:30], BaH_DyHZ0EI [00:03:00–00:03:25], kbeTRMor0F4 [00:10:25–00:10:45])
	เงื่อนไข "หลุดกรอบจริง" vs OVL/กวาดหลอก
	1. เนื้อเทียน (Body Close) ของแท่ง Breakout ต้อง ปิดทะลุเหนือขอบบน (ฝั่ง Buy) หรือ ต่ำกว่าขอบล่าง (ฝั่ง Sell) ของกรอบ SW อย่างชัดเจน<br>2. ก่อนหลุดหรือขณะหลุด มักเห็นพฤติกรรม ยกตัว/กดตัว ≥ 50% ของกรอบ SW และ TF ย่อย (เช่น M15) ยก High/Low นำก่อน<br>3. หากมีเพียงไส้เทียนทะลุกรอบแต่เนื้อเทียนปิดกลับเข้ามาในกรอบ ("ยืนกรอบไม่ได้") ถือเป็น OVL / หลุดหลอก ไม่นับเป็น BREAKOUT
	Class A/B (0V3goMB3i-c [00:05:10–00:05:30], kbeTRMor0F4 [00:22:30–00:24:55, 00:37:10], XwrEf4V-RMU [00:00:30, 00:01:25])
	เกณฑ์ความแรงของ Breakout (สำหรับโค้ด)
	close > sw_high (Buy) หรือ close < sw_low (Sell) ร่วมกับเกณฑ์กรองเพิ่มเติมที่ต้องทดสอบ: breakout_body_outside_ratio >= 0.50 ของเนื้อเทียนแท่งทะลุ หรือปิดเกินขอบกรอบอย่างน้อย 0.15 * ATR(14) เพื่อลดสัญญาณรบกวน
	Class U [HYPOTHESIS]
	1.3 เฟสวิ่งครบรอบ (RUN_EARLY / RUN_MID — Cycle Run → TP)
คำตอบยืนยันจุดเริ่มวัดระยะ (Class A/B ตรงกันทุกแหล่ง 100%):
ระบบแม่ปลาปากกาเขียว ไม่ได้วัดจากราคา Open/Close ของแท่ง PA และไม่ได้วัดจากขอบกรอบ SW แต่วัดจาก "ปลายไส้หลังซิก" (Post-SIG Wick Extreme) ของแท่งเทียนถัดจากชุด PA (7gosxWxkA64 [00:01:25–00:01:55], -1ErrpgVhy0 [00:00:20–00:05:15], ESHDuiVPJow [02:13:25–02:13:40], jIEg_Xu2DuM [00:01:10–00:01:30]):
* ฝั่ง BUY: วัดจาก anchor_price = Low ของแท่งไส้หลังซิก (กรณีแท่งนั้นไม่มีไส้ล่าง ให้ใช้ราคาต่ำสุดของแท่งนั้นคือ Open ตาม kbeTRMor0F4 [00:26:10–00:26:40])
* ฝั่ง SELL: วัดจาก anchor_price = High ของแท่งไส้หลังซิก (กรณีไม่มีไส้บน ใช้ราคาสูงสุดของแท่งนั้นคือ Open)
* จุดเช็ค (Invalidation / SL Reference): ปลายไส้หลังซิก (anchor_price) คือ "จุดเช็ค" เดียวกันกับฐาน SL ของรอบวิ่งนั้น ตราบใดที่จุดเช็คยังไม่ถูกทำลาย ซิกนั้นยังคงมีสถานะทำงานอยู่ (ESHDuiVPJow [02:17:55–02:18:10, 02:46:40])
Timeframe
	TP1 (รอบ 100% / ครึ่งรอบใหญ่)
	TP2 (ตึงรอบ / 200%)
	สูตรคำนวณบนราคา XAUUSD (100 จุด = $1.00)
	ระดับหลักฐาน
	H1
	1,000 จุด ($10)
	— (รอบมาตรฐาน 100%)
	anchor ± 10.00
	Class A/B (0V3goMB3i-c [00:06:20], -1ErrpgVhy0 [00:05:05], kbeTRMor0F4 [00:11:15])
	H4
	1,500 จุด ($15)
	3,000 จุด ($30)
	TP1 = anchor ± 15.00, TP2 = anchor ± 30.00
	Class A/B (7gosxWxkA64 [00:01:40–00:01:55], -1ErrpgVhy0 [00:04:35], kbeTRMor0F4 [00:11:20])
	D1
	5,000 จุด ($50)
	10,000 จุด ($100)
	TP1 = anchor ± 50.00, TP2 = anchor ± 100.00
	Class B (-1ErrpgVhy0 [00:02:35–00:03:20], kbeTRMor0F4 [00:11:42])
	W1 (อ้างอิงเสริม)
	15,000 จุด ($150)
	30,000 จุด ($300)
	TP1 = anchor ± 150.00, TP2 = anchor ± 300.00
	Class B (-1ErrpgVhy0 [00:00:45–00:02:00], kbeTRMor0F4 [00:11:48])
	ข้อควรระวังเชิงปฏิบัติ (Class A/B): "ความเป๊ะของระบบคือ วิ่งเกินได้ แต่ไม่ขาด" (ESHDuiVPJow [02:17:40]) และเมื่อวิ่งครบ TP2 แล้วถือว่า จบรอบทันที ไม่นำซิกเดิมมานับรอบต่อ (ESHDuiVPJow [02:42:35–02:42:50])
1.4 เฟสจบรอบ / หมดแรง (EXHAUSTED — Cycle End / Exhaustion)
นอกจากการวิ่งครบระยะ TP1/TP2 แล้ว สัญญาณยืนยันว่า "จบรอบจริง / หมดแรง" ประกอบด้วย 4 องค์ประกอบหลัก:
1. การพักตัวหลังถึง TP เท่านั้น (Class B): แท่งที่ยังไม่แตะ TP1 จะไม่นับเป็นแท่งพักตัว (kbeTRMor0F4 [00:32:10]) หลังถึง TP แล้วจะพักได้ 2 ระดับ:
   * พักแบบถอดไส้ (Wick Rejection): พักไม่สมบูรณ์ อาจมีแรงดันไปต่อได้
   * พักแบบเปลี่ยนสี (Counter-PA): พักตัวสมบูรณ์ มีแนวโน้มเข้าสู่เฟสพักตัว/SW (kbeTRMor0F4 [00:29:35–00:33:25])
2. ชนแนวรับ-แนวต้านซ้ายมือ / กรอบสถิติ / กรอบวัน 1,000 จุด (Class A/B): เมื่อราคาวิ่งครบ TP แล้วไปซ้อนทับกับแนวรับ-แนวต้านสำคัญในอดีตและเนื้อเทียนปิดยืนเหนือ/ใต้กรอบไม่ได้ จะเกิดแรงเบรกที่แข็งแรงมาก (0V3goMB3i-c [00:05:10–00:05:50], ESHDuiVPJow [02:31:40–02:32:55])
3. นับชุด "ซิกค้ำซิก" ครบ 3–4 ชุด (Class B): จากสถิติของระบบใน H1/H4 เทรนมักวิ่งด้วยซิกค้ำซิกต่อเนื่องประมาณ 3–4 ชุด ไม่ค่อยเกินนี้ เมื่อครบชุดที่ 3–4 แล้วเริ่ม SW มักเตรียมเปลี่ยนโครงสร้าง/กลับทิศ (kbeTRMor0F4 [01:06:05–01:06:20, 01:07:50–01:08:00])
4. TF ย่อยเกิด SIG กลับตัวหลังเลย TP1 (Class A): แม่ปลาระบุชัดว่ากรณี H4 วิ่งเลย TP1 (1,500 จุด) ไปแล้วเช่น 2,000–2,500 จุด แม้ยังไม่ถึง TP2 (3,000 จุด) แต่หาก H1 ปิดชั่วโมงกลับตัวเป็น SIG ฝั่งตรงข้าม หรือติดกรอบวันไม่หลุด ให้ถือว่าจบรอบและออกทำกำไรทันที (7gosxWxkA64 [00:03:25–00:03:58])
________________


หมวด 2: "3 รูปแบบการพักตัว" ในวงจรกราฟ (Rest / Pullback Taxonomy)
หลังกราฟวิ่งออกจากกรอบ SW จนถึงหรือเกินเป้าหมาย TP แล้ว ระบบปากกาเขียวแบ่งรูปแบบการพักตัวหน้างานออกเป็น 3 รูปแบบหลัก (Class B: BaH_DyHZ0EI [00:01:02–00:07:20], vMJt-gLxdZw [00:17:30–00:31:20], kbeTRMor0F4 [00:13:30–00:15:00]):
2.1 แบบที่ 1: พักตัวเพื่อไปต่อ (REST_CONT — Continuation Rest)
* ลักษณะแท่ง (Class B — BaH_DyHZ0EI [00:02:37–00:04:40]): เกิดได้ 2 แบบย่อยหลังถึง TP:
   * แบบ 1A (Failed Counter-PA): เกิดแท่ง PA ฝั่งตรงข้าม (เช่น PA Sell) แต่แท่งถัดมา ไม่ทำไส้หลังซิกพาลง กลับปิดเนื้อเทียนย้อนกลืนเกิน 50% ของชุด PA Sell กลายเป็น PA Buy ดันขึ้นต่อทันที
   * แบบ 1B (Shallow Break Candle): เกิดแท่งสลับสีขนาดเล็กที่เนื้อเทียนปิด ไม่ถึง 50% ของแท่งนำ (จึงเป็นแค่แท่งเบรก ไม่ใช่ PA) แล้วแท่งถัดมาปิดทะลุกลับไปทางเดิมเป็น PA PAT2
* ระยะย่อลึกสุดที่ยอมรับได้:
   * Class B (vMJt-gLxdZw [00:25:40–00:31:15, 00:52:40–00:54:20]): คำนวณด้วย พักครึ่ง (PostSIG_Wick + Swing_Extreme) / 2 หรือ พักสวิง (Swing_Low + Swing_High) / 2 ซึ่งตรงกับ Fibo 50% – 61.8% (Golden Zone) ลึกสุดไม่เกิน 78.6% และ ห้ามทำลายจุดเช็ค (ปลายไส้หลังซิกเดิม)
* วิธีเข้าต่อ (Class B): รอราคาย่อเข้าโซนเก็บบอดี้ / Fibo 50%–61.8% ที่ซ้อนทับกับแนวรับ-ต้านเดิม แล้วลง TF ย่อย (M5/M15) รอ PA หรือเบรก M5 เข้าไปตามเทรนเดิม
[แบบที่ 1: พักตัวเพื่อไปต่อ (REST_CONT) - ตัวอย่างฝั่งขาขึ้น]


  แบบ 1A: Failed Counter-PA                  แบบ 1B: Shallow Break (<50%)
               │                                          │
             ┌─┴─┐  (3) ปิดเขียวกลืน >50%               ┌─┴─┐ (3) ปิดเขียวทะลุเป็น PA Buy
       │     │███│      ทำลาย PA Sell → ไปต่อ      │    │███│     ยืนยันไปต่อ
     ┌─┴─┐ ┌─┴─┐ │                              ┌─┴─┐ ┌─┴─┐ │
     │███│ │░░░│ │  (2) PA Sell ไม่มีไส้หลังซิก    │███│ │░│ │  (2) แท่งแดง < 50% แท่ง (1)
     │███│ │░░░│                                │███│ └─┬─┘     (แค่แท่งเบรก ไม่ใช่ PA)
     │███│ └─┬─┘                                │███│   │
     └─┬─┘   │                                  └─┬─┘
       │  [ไม่หลุด Fibo 50%-61.8% / จุดเช็ค]       │  [จุดเข้า: รอย่อเก็บบอดี้ใน M5/M15]
2.2 แบบที่ 2: พักตัวแบบ Doji (REST_DOJI / PD — พักตัวเพื่อรอเลือกทาง)
* เงื่อนไขแท่ง Doji (Class B — BaH_DyHZ0EI [00:05:07–00:07:20]): หลังวิ่งถึง/เกิน TP แท่งเบรกสลับสีปิดเป็น Doji (เนื้อเทียนแคบมาก มีไส้บน-ล่าง ซึ่งสะท้อนว่า TF ย่อยลงไป 1–3 ระดับกำลัง Sideway)
   * เกณฑ์เชิงตัวเลขสำหรับโค้ด: abs(close - open) / (high - low) <= 0.15 (ช่วงทดสอบ 0.10–0.20) (Class U [HYPOTHESIS])
* วิธีรอแท่งถัดไปเพื่อเลือกทาง (Class B — BaH_DyHZ0EI [00:05:45–00:07:15], XwrEf4V-RMU [00:00:20], CzsnaRh8egw [02:12:40]):
   * ตีเส้นขอบบน (doji_high) และขอบล่าง (doji_low) ของแท่ง Doji
   * เลือกทางเดิม → "พิรัน / โดจิพิรัน (PD_RUN)": แท่งถัดไปปิดเนื้อเทียนทะลุ doji_high (ฝั่งขาขึ้น) หรือต่ำกว่า doji_low (ฝั่งขาลง) → แปลว่าแรง TF ใหญ่ยังค้ำรอบ ให้เล่นไปต่อตามทางเดิม
   * เลือกฝั่งตรงข้าม → "พิกลับตัว (PD_REV)": แท่งถัดไปปิดเนื้อเทียนทะลุฝั่งตรงข้าม (close < doji_low ในขาขึ้น) → เปลี่ยนสถานะเป็น พักตัวกลับทิศเพื่อลงมาทำกรอบ SW (รอไส้หลังซิกยืนยัน)
[แบบที่ 2: พักตัวแบบ Doji (REST_DOJI / PD) - ตีกรอบบน-ล่างรอเลือกทาง]


         กรณี A: พิรัน (PD_RUN - ไปต่อ)          กรณี B: พิกลับตัว (PD_REV - กลับทิศทำ SW)
                     │                                 │
                   ┌─┴─┐ (3) ปิดเขียวทะลุบน       ─────┼───── doji_high
        ─────┼─────┤███│     doji_high                 ─      (2) แท่ง Doji
             ─     │███│     (2) Doji            ─────┼───── doji_low
        ─────┼─────┴─┬─┘     doji_low            │   ┌┴┐
       ┌───┐ │       │                         ┌─┴─┐ │░│ (3) ปิดแดงทะลุล่าง → พิกลับตัว
       │███│                                   │███│ │░│     (รอแท่ง 4 เป็นไส้หลังซิก)
       │███│ (1) แท่งนำถึง TP                   │███│ └┬┘
       └───┘                                   └───┘  │
2.3 แบบที่ 3: พักตัวกลับทิศ (REST_REV — Reversal Rest / ทำกรอบ SW / พักตัว 2 ระยะ > 1,000 จุด)
* เงื่อนไขยืนยันว่าไม่ใช่แค่ย่อ แต่เปลี่ยนฝั่ง/เข้าทำกรอบ SW (Class B):
   1. เกิด PA ฝั่งตรงข้ามสมบูรณ์ ใน H1 ขึ้นไป และแท่งถัดมามี ไส้หลังซิกพาไปฝั่งตรงข้าม (เนื้อเทียนไม่ย้อนกลืนเกิน 50% ของชุด PA) (BaH_DyHZ0EI [00:01:40–00:02:20])
   2. ระยะการพักตัวตามสถิติระบบ (kbeTRMor0F4 [00:13:30–00:13:55]): H1 พัก 300–500 จุด, H4 พัก 500–1,000 จุด, D1 พัก 1,500–3,000 จุด, W1 พัก > 3,000 จุด
   3. การยืนยันเปลี่ยนฝั่ง (Reversal Confirmation): เมื่อพักตัวลงมาจน ทำลายจุดเช็ค (ไส้หลังซิกเดิม) หรือเกิด การพักตัว 2 ระยะลึกเกิน 1,000 จุด ร่วมกับมี เบรกโครงสร้าง + PA + SIG ฝั่งตรงข้ามใน H1+ (Class B สำหรับ PA+ไส้หลังซิก+ทำลายจุดเช็คจาก XwrEf4V-RMU [00:01:00–00:01:45]; Class U [HYPOTHESIS] สำหรับเกณฑ์ตัวเลขตายตัว 2 ขา > 1,000 จุด)
[แบบที่ 3: พักตัวกลับทิศ / ทำกรอบ SW (REST_REV) - ตัวอย่างกลับจากขึ้นเป็นลง]


           │ (2) PA Sell สมบูรณ์
         ┌─┴─┐
     │   │░░░│  │ (3) ไส้หลังซิกพาลง (ปิดไม่ย้อนเกิน 50%)
   ┌─┴─┐ │░░░│┌─┴─┐
   │███│ └─┬─┘│░░░│
   │███│   │  │░░░│  (4) ไหลลงเกิน 1,000 จุด / 2 ระยะ
   │███│      └─┬─┘   │
───┴─┬─┴────────┼───┌─┴─┐─── จุดเช็คเดิม (ถูกทำลาย = Invalidated!)
     │          │   │░░░│    → เปลี่ยนฝั่งเป็น REST_REV / เข้าตีกรอบ SW ใหม่
                    └─┬─┘      (เมื่อเกิด PA Buy + ไส้หลังซิก ครบคู่ = ตีกรอบ SW)

________________
หมวด 3: กฎเชื่อมวงจรข้าม Timeframe ("รอบเล็กส่งรอบใหญ่": D1 ↔ H4 ↔ H1 ↔ M5)
3.1 ตารางเมทริกซ์ตัดสินใจข้าม Timeframe (Multi-Timeframe Decision Matrix)
หลักการแกนกลางคือ "รอบเล็กส่งรอบใหญ่ / ความสัมพันธ์ TF ไปทางเดียวกัน" (Class B: kbeTRMor0F4 [00:08:30–00:09:50], ESHDuiVPJow [02:17:30–02:19:50], 0V3goMB3i-c [00:07:50–00:08:55]):
สถานะของ D1 (ภาพใหญ่)
	ระยะวิ่ง D1 จากไส้หลังซิก
	สถานะที่คาดใน H4 / H1
	หน้าเทรดที่อนุญาต (Allowed Side)
	เงื่อนไขปฏิบัติการใน H4 / H1 / M5
	ระดับหลักฐาน
	D1 ต้นรอบ (RUN_EARLY)
	< 5,000 จุด (< TP1 D1) และจุดเช็ค D1 ไม่แตก
	H4/H1 วิ่งตาม D1 หรือย่อพักตัวชั่วคราว
	ตามหน้า D1 เท่านั้น (BUY_ONLY หรือ SELL_ONLY) — ห้ามสวนเด็ดขาด
	ถ้า H4/H1 ย่อสวนมา ให้มองเป็นจังหวะ รอย่อเก็บบอดี้ / Fibo 50%–61.8% แล้วเข้าตามหน้า D1 เมื่อ M5/H1 เบรกกลับทางเดิม
	Class A/B (kbeTRMor0F4, 7gosxWxkA64)
	D1 ครึ่งรอบ (RUN_MID)
	5,000 – 9,999 จุด (ถึง TP1 แล้ว แต่ยังไม่ถึง TP2)
	H4 อาจเริ่มพักตัว 500–1,000 จุด หรือ SW เพื่อสะสมแรงไป TP2 D1
	หน้าหลักยังตาม D1 (สวนได้เฉพาะเงื่อนไขชาวสวนขั้นสูง)
	โหมดปลอดภัย (แนะนำ): รอ H4 พักจบแล้วตามหน้า D1 ต่อ<br>โหมดสวน (เสี่ยงสูง RR ~1:1): สวนเก็บสั้นได้เฉพาะเมื่อ H4 ครบ TP + ชนรับ/ต้านซ้ายมือ + M5 เบรก/รีเทส และต้องออกทันทีไม่ถือยาว (หมายเหตุ Class A: ช่วงตลาดวอลุ่มสูง แม่ปลาสั่ง งดเล่นพักตัว โฟกัสซิกเท่านั้น)
	Class A/B (0V3goMB3i-c [00:08:35–00:08:55], ESHDuiVPJow [02:14:25–02:19:30], kbeTRMor0F4 [00:13:30–00:16:50])
	D1 ครบ 10,000 จุด (EXHAUSTED)
	>= 10,000 จุด (ถึง TP2 D1 ตึงรอบ)
	H4 เข้าสู่ SW ก่อน แล้ว D1 ค่อย SW ตาม
	WAIT (หยุดไล่ตามหน้าเดิม) จนกว่า H4 จะเฉลยฝั่งใหม่
	เงื่อนไขเปลี่ยนหน้าหลัก: 1) H4 เกิด PA ฝั่งตรงข้าม + ไส้หลังซิกสมบูรณ์ 2) ทำลายจุดเช็ค H4 เดิม หรือปิดเนื้อเทียนทะลุกรอบ SW ฝั่งตรงข้าม 3) มีรับ/ต้าน TF ใหญ่ซัพพอร์ต
	Class A/B (kbeTRMor0F4 [00:18:30], XwrEf4V-RMU [00:00:50–00:01:40])
	D1 อยู่ในกรอบ SW
	ไม่มีซิกค้างหรือซิกเดิมจบรอบแล้ว
	H4/H1 วิ่งชนขอบกรอบ SW D1
	ขึ้นกับความกว้างกรอบ SW D1 (BOTH แบบเล่นกรอบ หรือ WAIT รอหลุด)
	หากกรอบ SW D1 กว้าง (>= 3,000 จุด) สามารถเล่นตามซิก H4 ภายในกรอบได้โดยเก็บ TP ที่ขอบกรอบ หากกรอบแคบให้ WAIT รอเนื้อเทียน D1/H4 ปิดทะลุกรอบ
	Class B (kbeTRMor0F4 [00:50:50–00:54:50])
	3.2 แปลงกฎเหล็กเป็นเงื่อนไข IF–THEN ที่ไม่มีความกำกวม
กฎที่ 1: "ซิกค้ำซิก = เทรน" vs "ซิกชนซิก = ไซด์เวย์" (Class B — kbeTRMor0F4 [00:21:30–00:21:55], ESHDuiVPJow [02:35:40–02:35:48, 02:39:25–02:39:50])
IF (count_consecutive_valid_SIG(same_side) >= 2)
   AND (side == BUY  AND new_sig.anchor_low  > prev_sig.anchor_low  AND low  > prev_sig.anchor_low)
   OR  (side == SELL AND new_sig.anchor_high < prev_sig.anchor_high AND high < prev_sig.anchor_high):
       trend_state = TREND_UP (or TREND_DOWN)   # "ซิกค้ำซิก = เทรน"
       sig_stack_count += 1


IF (exists valid SIG_BUY and valid SIG_SELL within the same price range)
   AND (neither closes body outside [sw_low, sw_high]):
       trend_state = SIDEWAY                    # "ซิกชนซิก = ไซด์เวย์"
กฎที่ 2: ลำดับศักดิ์ "เทรน ชนะ กรอบ > กรอบ ชนะ ซิก" (Class B — ESHDuiVPJow [02:34:30–02:38:25])
ระบบให้ค่าน้ำหนักเป็น 3 ชั้น (Tier 1 = เทรน 3 ดาว, Tier 2 = กรอบ 2 ดาว, Tier 3 = ซิก 1 ดาว โดยกรอบ 4 ประเภทคือ กรอบวัน 1,000 จุด, กรอบ SW, กรอบเกิดซิก และกรอบครบรอบ TP):
# Priority 1: เทรน ชนะ กรอบ
IF (higher_tf.trend_state in {TREND_UP, TREND_DOWN}) AND (higher_tf.phase == RUN_EARLY):
    IF (current_tf.signal_side != higher_tf.trend_side):
        BLOCK_ENTRY(reason="ห้ามสวนเทรนหลักต้นรอบ (เทรน ชนะ กรอบ)")


# Priority 2: กรอบ ชนะ ซิก
IF (current_tf.has_valid_SIG):
    IF (current_tf.phase == SW AND sw_box_width < target1_pts):
        BLOCK_ENTRY(reason="ซิกเกิดในกรอบ SW แคบ ไม่มีรอบวิ่ง (กรอบ ชนะ ซิก)")
    IF (distance_to_opposing_key_level_pts < min_room_pts):   # เช่น ซิก Buy แต่หัวโหม่งแนวต้าน
        BLOCK_ENTRY(reason="ซิกโหม่งกรอบแนวรับ-แนวต้าน (กรอบ ชนะ ซิก)")


# Priority 3: ซิกทำงานเต็มประสิทธิภาพ
IF (Pass Priority 1) AND (Pass Priority 2) AND (current_tf.has_valid_SIG):
    ALLOW_ENTRY(side=current_tf.signal_side)

________________
หมวด 4: กับดักของวงจรกราฟที่ทำให้แพ้บ่อย (Failure Modes)
กับดัก (Failure Mode)
	กลไกที่ทำให้เทรดเดอร์แพ้
	เงื่อนไขเชิงคณิตศาสตร์สำหรับคัดกรองออก (Causal Guard)
	ระดับหลักฐาน
	1. หลุด SW หลอก (Fakeout / OVL)
	ราคาแทงไส้ทะลุขอบกรอบ SW หรือเกินกรอบ TP ขึ้นไป 100–300 จุด ทำให้คนไล่ Breakout แต่เนื้อเทียนยืนไม่ได้แล้วตบกลับเข้ากรอบ
	1. ห้ามเข้าก่อนแท่งปิด: ตรวจเฉพาะ bar.close เท่านั้น<br>2. หาก bar.high > sw_high แต่ bar.close <= sw_high (ฝั่ง Buy) หรือ bar.low < sw_low แต่ bar.close >= sw_low (ฝั่ง Sell) → จัดเป็น OVL_FAKEOUT ไม่เปลี่ยนสถานะเป็น BREAKOUT<br>3. หากทะลุเกินกรอบ TP ≤ 200–300 จุดแล้วมีแท่งเบรกกลับ → เป็นสัญญาณหมดแรง ไม่ใช่ Breakout ใหม่
	Class A/B (0V3goMB3i-c [00:00:25–00:00:48, 00:05:10–00:05:30])
	2. ไล่ตามปลายรอบ (Late Trend Breakout)
	เข้าออเดอร์ช้าตอนราคาวิ่งใกล้ครบ TP2 เหลือระยะอีกเพียง 200–300 จุด หรือไล่ไม้ห่างกรอบ > 200 จุด หรือเข้าตอนซิกค้ำซิกครบชุดที่ 3–4 แล้ว โดนตบพักตัวกิน SL
	1. Remaining Room Filter: remaining_to_tp2_pts < 500 (หรือ < 0.35 * target1_pts) → BLOCK (Class B: ESHDuiVPJow [02:13:55–02:14:15]; ค่าตัวเลข 500 เป็น Class U [HYPOTHESIS])<br>2. Max Chase Rule: ระยะห่างจากกรอบ/จุดเข้าถึงราคาปัจจุบัน > 200 จุด → BLOCK (Class A: 0V3goMB3i-c [00:02:40])<br>3. Stack Exhaustion: sig_stack_count >= 3 → ลดขนาดไม้หรือรอรีเซ็ต SW (Class B: kbeTRMor0F4 [01:06:10, 01:07:50])
	Class A/B + Class U [HYPOTHESIS]
	3. ซิกชนซิก (Body 50% Violation & Wick Break)
	เห็น PA แท่งแรกแล้วรีบเข้าโดยไม่รอไส้หลังซิก หรือแท่งถัดมาปิดเนื้อเทียนย้อนกลืนเกิน 50% ของชุด PA ทำให้ซิกกลายเป็น "ซิกเก๊" วนอยู่ในกรอบ SW
	1. Body 50% Rule: แท่งไส้หลังซิก (แท่งยืนยัน) ต้องไม่ปิดเนื้อเทียนย้อนกลับเกิน 50% ของชุด PA (close_pullback_ratio <= 0.50)<br>2. Anchor Intact Rule: แท่งถัดไปต้องไม่ทำลายปลายไส้หลังซิก (low > anchor_low สำหรับ Buy; high < anchor_high สำหรับ Sell)<br>3. หากเกิด SIG ตรงข้ามซ้อนกันภายในกรอบเดิม → บังคับเปลี่ยนสถานะเป็น SW ทันที
	Class B (BaH_DyHZ0EI [00:03:05–00:03:25], kbeTRMor0F4 [00:36:45–00:37:05, 00:44:05])
	________________


หมวด 5: แปลงเป็น State Machine & Pseudocode (Strictly Causal 100%)
5.1 Mermaid State Diagram (8 สถานะหลักของวงจรกราฟ)
```mermaid
stateDiagram-v2
    [*] --> SW : "เริ่มต้นไล่วงจรจากกรอบ SW เสมอ"


    SW --> BREAKOUT : "PA + เนื้อเทียนปิดทะลุขอบ SW (ไม่ OVL)"
    BREAKOUT --> SW : "แท่งยืนยันปิดย้อน >50% หรือทำลายจุดเช็ค"
    BREAKOUT --> RUN_EARLY : "ยืนยันไส้หลังซิกสมบูรณ์ (run_pts < TP1)"


    RUN_EARLY --> RUN_MID : "วิ่งถึง TP1 (จุดเช็คไม่แตก)"
    RUN_EARLY --> SW : "ราคาทำลายจุดเช็ค (Invalidation)"


    RUN_MID --> EXHAUSTED : "วิ่งถึง TP2 หรือ H1 กลับตัวหลังเลย TP1"
    RUN_MID --> REST_CONT : "แท่งพักไม่ทำลายจุดเช็ค + กลับทางเดิม"
    RUN_MID --> SW : "ราคาทำลายจุดเช็คก่อนถึง TP2"


    EXHAUSTED --> REST_CONT : "Failed Counter-PA หรือ แท่งเบรก <50%"
    EXHAUSTED --> REST_DOJI : "เกิดแท่ง Doji (PD) รอเลือกทาง"
    EXHAUSTED --> REST_REV : "เกิด Counter-PA + ไส้หลังซิกฝั่งตรงข้าม"


    REST_DOJI --> RUN_EARLY : "ปิดทะลุทางเดิม (พิรัน PD_RUN)"
    REST_DOJI --> REST_REV : "ปิดทะลุฝั่งตรงข้าม (พิกลับตัว PD_REV)"


    REST_CONT --> RUN_EARLY : "เกิด PA ใหม่ไปทางเดิม (ซิกค้ำซิก)"
    REST_CONT --> REST_REV : "ย่อลึกทำลายจุดเช็คเดิม"


    REST_REV --> SW : "เกิด PA กลับฝั่งคู่เดิม (ซิกชนซิก = ตีกรอบ SW)"
    REST_REV --> BREAKOUT : "พักลึก 2 ระยะ >1,000 จุด + ทะลุโครงสร้างเป็น SIG ใหม่"
```


5.2 ตาราง State Transition Table
Current State
	Trigger Event (ประเมินเมื่อแท่งปิดจริงเท่านั้น)
	Next State
	Allowed Action (บน TF ปัจจุบัน)
	SW
	เกิด PA + เนื้อเทียนปิดทะลุขอบบน/ล่าง SW (ไม่ใช่ OVL)
	BREAKOUT
	WAIT (รอยืนยันไส้หลังซิก 1 แท่ง หรือเข้าเก็บบอดี้ตาม M5)
	BREAKOUT
	แท่งถัดไปไม่ปิดย้อน >50% ของ PA และไม่ทำลายจุดเช็ค → ตั้ง anchor_price
	RUN_EARLY
	BUY_ONLY / SELL_ONLY (ตามทิศ SIG)
	BREAKOUT
	แท่งถัดไปปิดย้อน >50% ของ PA หรือทำลายปลายไส้ PA
	SW
	WAIT (ซิกเก๊ — กลับเข้ากรอบ SW)
	RUN_EARLY
	ระยะวิ่งจาก anchor_price แตะ target1_pts (TP1) โดยจุดเช็คไม่แตก
	RUN_MID
	ตามหน้าเดิม (เตือนห้ามไล่ปลายรอบหากใกล้ TP2)
	RUN_EARLY / RUN_MID
	ราคาทำลาย anchor_price (จุดเช็คแตก)
	SW
	WAIT (ตีกรอบ SW ใหม่ครอบสวิง)
	RUN_MID
	ระยะวิ่งแตะ target2_pts (TP2) หรือ TF ย่อยเกิด SIG สวนหลังเลย TP1
	EXHAUSTED
	WAIT (ปิดทำกำไร หยุดไล่ตามหน้าเดิม)
	EXHAUSTED
	เกิดแท่งสลับสี <50% หรือ Failed Counter-PA แล้วปิดกลับทางเดิม
	REST_CONT
	เตรียมเข้าตามเทรนเดิมเมื่อย่อไม่หลุด Fibo 61.8%
	EXHAUSTED
	เกิดแท่ง Doji (body/range <= doji_ratio)
	REST_DOJI
	WAIT (ตีกรอบ High/Low ของ Doji รอแท่งถัดไปปิด)
	EXHAUSTED
	เกิด Counter-PA + ไส้หลังซิกฝั่งตรงข้ามสมบูรณ์
	REST_REV
	WAIT หรือสวนสั้นเฉพาะเมื่อมีรับ/ต้าน (ไม่ถือยาว)
	REST_DOJI
	แท่งถัดไปปิดทะลุ doji_high (ขาขึ้น) / doji_low (ขาลง)
	RUN_EARLY
	ตามทางเดิม (PD_RUN พิรันรอบ)
	REST_DOJI
	แท่งถัดไปปิดทะลุฝั่งตรงข้าม
	REST_REV
	WAIT (PD_REV พิกลับตัว — รอไส้หลังซิก)
	REST_CONT
	เกิด PA ใหม่ไปทางเดิม + ยืนยันไส้หลังซิก (ซิกค้ำซิก)
	RUN_EARLY
	ตามทางเดิม (อัปเดต sig_stack_count += 1)
	REST_REV
	เกิด PA ฝั่งเดิมกลับเข้ามา + ไส้หลังซิก (ครบคู่ซิกชนซิก)
	SW
	WAIT (ตีกรอบ SW ใหม่)
	5.3 Python Pseudocode: คลาส ChartCycleEngine (Strictly Causal 100%)
โค้ดด้านล่างออกแบบให้รับเฉพาะ แท่งเทียนที่ปิดสมบูรณ์แล้ว (closed_bar) ทีละแท่งตามลำดับเวลาจริง (Zero Look-ahead Bias) และส่งออกสัญญาณควบคุมการเทรดพร้อมเหตุผลภาษาไทยสำหรับฝังใน F:\XAUUSD_AI_Suite:
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict


class Phase(str, Enum):
    SW = "SW"
    BREAKOUT = "BREAKOUT"
    RUN_EARLY = "RUN_EARLY"
    RUN_MID = "RUN_MID"
    EXHAUSTED = "EXHAUSTED"
    REST_CONT = "REST_CONT"
    REST_DOJI = "REST_DOJI"
    REST_REV = "REST_REV"


class AllowedSide(str, Enum):
    BUY_ONLY = "BUY_ONLY"
    SELL_ONLY = "SELL_ONLY"
    BOTH = "BOTH"
    WAIT = "WAIT"


@dataclass(frozen=True)
class Bar:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    atr14: float  # คำนวณจากแท่งปิดที่ผ่านมาเท่านั้น (Strictly Causal)


@dataclass
class CycleOutput:
    phase: Phase
    allowed_side: AllowedSide
    run_pts: float
    target1_pts: float
    target2_pts: float
    reason_th: str
    tf_phases: Dict[str, str] = field(default_factory=dict)


# -------------------------------------------------------------------------
# พารามิเตอร์มาตรฐาน (แยก Class A/B ออกจาก Class U [HYPOTHESIS] ชัดเจน)
# -------------------------------------------------------------------------
TF_TARGETS_PTS = {  # [Class A/B - ยืนยันจากแม่ปลาและครูลูกแก้ว] (1 pt = $0.01 บน XAUUSD)
    "H1": (1000.0, 1000.0),
    "H4": (1500.0, 3000.0),
    "D1": (5000.0, 10000.0),
}


@dataclass
class EngineConfig:
    # [Class A/B] กฎหลักจากระบบ
    pa_body_engulf_ratio: float = 0.50       # เนื้อเทียน PA ปิดเกิน 50% ของแท่งก่อนหน้า
    post_sig_max_retrace_ratio: float = 0.50 # ไส้หลังซิกห้ามปิดเนื้อย้อนเกิน 50% ของชุด PA
    max_chase_pts: float = 200.0             # [Class A] ห้ามไล่ไม้เกิน 200 จุดจากกรอบ
    max_sig_stack_warning: int = 3           # [Class B] ซิกค้ำซิก 3-4 ชุดมักใกล้จบรอบ
    allow_counter_on_d1_mid: bool = False    # [Class A] ช่วงวอลุ่มสูง แม่ปลางดเล่นพักตัว


    # [Class U - HYPOTHESIS] ค่าที่ต้องทำ Ablation Test บนข้อมูล XAUUSDm
    doji_body_to_range_max: float = 0.15     # เกณฑ์แท่ง Doji (ทดสอบ 0.10 - 0.20)
    min_sw_bars: int = 4                     # จำนวนแท่งขั้นต่ำยืนยันกรอบ SW (ทดสอบ 3 - 6)
    min_remaining_room_pts: float = 500.0    # ระยะคงเหลือขั้นต่ำถึง TP2 ก่อนห้ามไล่
    rev_deep_pullback_pts: float = 1000.0    # ระยะพักตัวกลับทิศ 2 ระยะ > 1,000 จุด
    points_per_dollar: float = 100.0         # XAUUSD: $1.00 = 100 จุด (ปรับตามทศนิยมโบรกเกอร์)


class SingleTFStateMachine:
    """เครื่องสถานะแบบ Strictly Causal 100% สำหรับ 1 Timeframe"""
    def __init__(self, tf: str, cfg: EngineConfig):
        self.tf = tf
        self.cfg = cfg
        self.target1_pts, self.target2_pts = TF_TARGETS_PTS[tf]
        self.phase: Phase = Phase.SW
        self.side: Optional[str] = None          # "BUY" | "SELL" | None
        self.anchor_price: Optional[float] = None # ปลายไส้หลังซิก (จุดเช็ค)
        self.pa_bar: Optional[Bar] = None
        self.sw_high: Optional[float] = None
        self.sw_low: Optional[float] = None
        self.doji_high: Optional[float] = None
        self.doji_low: Optional[float] = None
        self.sig_stack_count: int = 0
        self.run_pts: float = 0.0
        self.bars: List[Bar] = []


    def _to_pts(self, price_diff: float) -> float:
        return abs(price_diff) * self.cfg.points_per_dollar


    def _is_doji(self, b: Bar) -> bool:
        rng = b.high - b.low
        if rng <= 0:
            return True
        return abs(b.close - b.open) / rng <= self.cfg.doji_body_to_range_max


    def _detect_pa(self, prev: Bar, curr: Bar) -> Optional[str]:
        """ตรวจจับ PA ฝั่ง BUY/SELL แบบ Strictly Causal (เนื้อปิดเกิน 50% ของแท่งก่อนหน้า)"""
        prev_mid = (prev.open + prev.close) / 2.0
        if prev.close < prev.open and curr.close > curr.open and curr.close > prev_mid:
            return "BUY"
        if prev.close > prev.open and curr.close < curr.open and curr.close < prev_mid:
            return "SELL"
        return None


    def _update_sw_box(self):
        window = self.bars[-self.cfg.min_sw_bars:]
        self.sw_high = max(b.high for b in window)
        self.sw_low = min(b.low for b in window)


    def on_bar_close(self, bar: Bar) -> Phase:
        """อัปเดตสถานะทันทีเมื่อแท่งเทียนปิดจริง 1 แท่ง"""
        self.bars.append(bar)
        if len(self.bars) < self.cfg.min_sw_bars:
            self._update_sw_box()
            return self.phase


        prev = self.bars[-2]
        pa = self._detect_pa(prev, bar)


        # 1) สถานะ SW: รอเนื้อเทียนปิดทะลุกรอบ SW พร้อม PA (กรอง OVL ที่ปิดกลับเข้ากรอบ)
        if self.phase == Phase.SW:
            if self.sw_high is None or self.sw_low is None:
                self._update_sw_box()
            if pa == "BUY" and bar.close > self.sw_high:
                self.phase, self.side, self.pa_bar = Phase.BREAKOUT, "BUY", bar
            elif pa == "SELL" and bar.close < self.sw_low:
                self.phase, self.side, self.pa_bar = Phase.BREAKOUT, "SELL", bar
            else:
                self._update_sw_box()  # ยังอยู่ในกรอบ SW หรือเป็น OVL หลุดหลอก


        # 2) สถานะ BREAKOUT: ยืนยันแท่งไส้หลังซิก (Body 50% Rule + จุดเช็คไม่แตก)
        elif self.phase == Phase.BREAKOUT and self.pa_bar is not None:
            pa_mid = (self.pa_bar.open + self.pa_bar.close) / 2.0
            if self.side == "BUY":
                if bar.close < pa_mid or bar.low < self.pa_bar.low:
                    self.phase, self.side, self.sig_stack_count = Phase.SW, None, 0
                    self._update_sw_box()
                else:
                    self.anchor_price = bar.low  # ปลายไส้หลังซิก (จุดเช็ค)
                    self.sig_stack_count += 1
                    self.phase = Phase.RUN_EARLY
            elif self.side == "SELL":
                if bar.close > pa_mid or bar.high > self.pa_bar.high:
                    self.phase, self.side, self.sig_stack_count = Phase.SW, None, 0
                    self._update_sw_box()
                else:
                    self.anchor_price = bar.high
                    self.sig_stack_count += 1
                    self.phase = Phase.RUN_EARLY


        # 3) สถานะ RUN_EARLY / RUN_MID: วัดระยะวิ่งจากปลายไส้หลังซิก
        elif self.phase in (Phase.RUN_EARLY, Phase.RUN_MID) and self.anchor_price is not None:
            # ตรวจจุดเช็คแตก (Invalidation)
            if (self.side == "BUY" and bar.low < self.anchor_price) or \
               (self.side == "SELL" and bar.high > self.anchor_price):
                self.phase, self.side, self.sig_stack_count = Phase.SW, None, 0
                self._update_sw_box()
                self.run_pts = 0.0
                return self.phase


            # คำนวณระยะวิ่งสูงสุดที่ทำได้จากปลายไส้หลังซิก (Strict Causal ถึงแท่งปัจจุบัน)
            dist = (bar.high - self.anchor_price) if self.side == "BUY" else (self.anchor_price - bar.low)
            self.run_pts = max(self.run_pts, self._to_pts(max(dist, 0.0)))


            if self.run_pts >= self.target2_pts:
                self.phase = Phase.EXHAUSTED
            elif self.run_pts >= self.target1_pts:
                self.phase = Phase.RUN_MID


        # 4) สถานะ EXHAUSTED: แยก 3 รูปแบบการพักตัว
        elif self.phase == Phase.EXHAUSTED:
            if self._is_doji(bar):
                self.phase = Phase.REST_DOJI
                self.doji_high, self.doji_low = bar.high, bar.low
            elif pa is not None and pa != self.side:
                self.phase = Phase.REST_REV
                self.pa_bar = bar
            elif (self.side == "BUY" and bar.close < bar.open) or \
                 (self.side == "SELL" and bar.close > bar.open):
                # แท่งสลับสี < 50% (ไม่ใช่ PA) → พักตัวเพื่อไปต่อ
                self.phase = Phase.REST_CONT


        # 5) สถานะ REST_DOJI (PD): รอแท่งถัดไปปิดเลือกทาง
        elif self.phase == Phase.REST_DOJI and self.doji_high is not None and self.doji_low is not None:
            if self.side == "BUY":
                if bar.close > self.doji_high:      # พิรัน (PD_RUN)
                    self.phase = Phase.RUN_EARLY
                elif bar.close < self.doji_low:     # พิกลับตัว (PD_REV)
                    self.phase = Phase.REST_REV
            elif self.side == "SELL":
                if bar.close < self.doji_low:       # พิรัน (PD_RUN)
                    self.phase = Phase.RUN_EARLY
                elif bar.close > self.doji_high:    # พิกลับตัว (PD_REV)
                    self.phase = Phase.REST_REV


        # 6) สถานะ REST_CONT: รอ PA กลับทางเดิม (ซิกค้ำซิก) หรือจุดเช็คแตก
        elif self.phase == Phase.REST_CONT:
            if self.anchor_price is not None and (
                (self.side == "BUY" and bar.low < self.anchor_price) or
                (self.side == "SELL" and bar.high > self.anchor_price)
            ):
                self.phase = Phase.REST_REV
            elif pa == self.side:
                self.phase, self.pa_bar = Phase.BREAKOUT, bar


        # 7) สถานะ REST_REV: รอครบคู่ซิกชนซิก (เข้า SW) หรือพักลึกเปลี่ยนฝั่ง
        elif self.phase == Phase.REST_REV:
            if pa == self.side:
                # เกิด PA ฝั่งเดิมกลับมา → ซิกชนซิก → เข้า SW
                self.phase, self.side, self.sig_stack_count = Phase.SW, None, 0
                self._update_sw_box()
            elif self.anchor_price is not None:
                pullback_pts = self._to_pts(bar.close - self.anchor_price)
                if pullback_pts >= self.cfg.rev_deep_pullback_pts:
                    self.phase, self.side, self.sig_stack_count = Phase.SW, None, 0
                    self._update_sw_box()


        return self.phase




class ChartCycleEngine:
    """เอนจินเชื่อมวงจรข้าม Timeframe (D1 ↔ H4 ↔ H1) แบบ Strictly Causal 100%"""
    def __init__(self, cfg: Optional[EngineConfig] = None):
        self.cfg = cfg or EngineConfig()
        self.sm = {
            "D1": SingleTFStateMachine("D1", self.cfg),
            "H4": SingleTFStateMachine("H4", self.cfg),
            "H1": SingleTFStateMachine("H1", self.cfg),
        }


    def update(self, d1_bar: Optional[Bar] = None,
               h4_bar: Optional[Bar] = None,
               h1_bar: Optional[Bar] = None) -> CycleOutput:
        if d1_bar: self.sm["D1"].on_bar_close(d1_bar)
        if h4_bar: self.sm["H4"].on_bar_close(h4_bar)
        if h1_bar: self.sm["H1"].on_bar_close(h1_bar)


        d1, h4, h1 = self.sm["D1"], self.sm["H4"], self.sm["H1"]
        tf_map = {"D1": d1.phase.value, "H4": h4.phase.value, "H1": h1.phase.value}


        # กฎที่ 1: D1 ต้นรอบ (< 5,000 จุด) → เทรนชนะกรอบ ห้ามสวนเด็ดขาด
        if d1.phase == Phase.RUN_EARLY and d1.side in ("BUY", "SELL"):
            side = AllowedSide.BUY_ONLY if d1.side == "BUY" else AllowedSide.SELL_ONLY
            return CycleOutput(
                phase=h4.phase, allowed_side=side,
                run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                reason_th=f"D1 ต้นรอบฝั่ง {d1.side} ({d1.run_pts:.0f}/5,000 จุด) — ห้ามสวน เล่นเฉพาะหน้า {d1.side}",
                tf_phases=tf_map
            )


        # กฎที่ 2: D1 จบรอบ/หมดแรง (>= 10,000 จุด) → หยุดไล่ รอ H4 เฉลย SW/กลับทิศ
        if d1.phase == Phase.EXHAUSTED:
            return CycleOutput(
                phase=h4.phase, allowed_side=AllowedSide.WAIT,
                run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                reason_th=f"D1 ครบ 10,000 จุด (EXHAUSTED) — หยุดไล่ตามหน้าเดิม รอ H4 สร้าง SW/PA ฝั่งตรงข้าม",
                tf_phases=tf_map
            )


        # กฎที่ 3: H4 อยู่ใน SW แคบ → กรอบชนะซิก
        if h4.phase == Phase.SW and h4.sw_high and h4.sw_low:
            sw_width = h4._to_pts(h4.sw_high - h4.sw_low)
            if sw_width < h4.target1_pts:
                return CycleOutput(
                    phase=Phase.SW, allowed_side=AllowedSide.WAIT,
                    run_pts=0.0, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                    reason_th=f"H4 อยู่ในกรอบ SW แคบ ({sw_width:.0f} < 1,500 จุด) — กรอบชนะซิก รอเนื้อปิดหลุดกรอบ",
                    tf_phases=tf_map
                )


        # กฎที่ 4: H4 วิ่งอยู่แต่ปลายรอบ (เหลือระยะถึง TP2 น้อยเกินไป หรือซิกค้ำซิก >= 3 ชุด)
        if h4.phase == Phase.RUN_MID:
            remaining = max(h4.target2_pts - h4.run_pts, 0.0)
            if remaining < self.cfg.min_remaining_room_pts:
                return CycleOutput(
                    phase=Phase.RUN_MID, allowed_side=AllowedSide.WAIT,
                    run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                    reason_th=f"H4 ปลายรอบ (เหลือ {remaining:.0f} จุดถึง TP2) — ห้ามไล่ราคา",
                    tf_phases=tf_map
                )
            # เงื่อนไขแม่ปลา: H4 เลย TP1 แล้ว แต่ H1 ปิดกลับตัวเป็น SIG ฝั่งตรงข้าม → ถือว่าจบรอบ
            if h1.phase == Phase.RUN_EARLY and h1.side is not None and h1.side != h4.side:
                return CycleOutput(
                    phase=Phase.EXHAUSTED, allowed_side=AllowedSide.WAIT,
                    run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                    reason_th=f"H4 เลย TP1 ({h4.run_pts:.0f} จุด) และ H1 กลับตัวเป็น SIG {h1.side} — ยืนยันจบรอบ",
                    tf_phases=tf_map
                )


        # กฎที่ 5: H4 อยู่ในโหมดวิ่งตามซิก หรือ พักตัวเพื่อไปต่อ
        if h4.phase in (Phase.RUN_EARLY, Phase.RUN_MID, Phase.REST_CONT) and h4.side in ("BUY", "SELL"):
            side = AllowedSide.BUY_ONLY if h4.side == "BUY" else AllowedSide.SELL_ONLY
            warn = " (ระวังซิกค้ำซิก >= 3 ชุด)" if h4.sig_stack_count >= self.cfg.max_sig_stack_warning else ""
            return CycleOutput(
                phase=h4.phase, allowed_side=side,
                run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
                reason_th=f"H4 อยู่ในเฟส {h4.phase.value} ฝั่ง {h4.side} ({h4.run_pts:.0f}/{h4.target2_pts:.0f} จุด){warn}",
                tf_phases=tf_map
            )


        return CycleOutput(
            phase=h4.phase, allowed_side=AllowedSide.WAIT,
            run_pts=h4.run_pts, target1_pts=h4.target1_pts, target2_pts=h4.target2_pts,
            reason_th=f"H4 อยู่ในเฟส {h4.phase.value} — รอการยืนยันแท่งปิดเลือกทาง",
            tf_phases=tf_map
        )
5.4 สรุปการแยกพารามิเตอร์: ยืนยันแล้ว (Class A/B) vs สมมติฐานต้องทดสอบ (Class U)
พารามิเตอร์
	ค่าเริ่มต้น
	ระดับหลักฐาน
	หมายเหตุ
	ระยะรอบวิ่ง H1 / H4 / D1 / W1
	1,000 / 1,500–3,000 / 5,000–10,000 / 15,000–30,000 จุด
	Class A/B
	ยืนยันตรงกันทุกแหล่งปฐมภูมิ
	จุดเริ่มวัดระยะ (Anchor)
	ปลายไส้หลังซิก (Low/High ของแท่งถัดจาก PA)
	Class A/B
	ยืนยันตรงกันทุกแหล่งปฐมภูมิ
	กฎเนื้อเทียน PA & ไส้หลังซิก 50%
	> 50% (PA) และ <= 50% (ไส้หลังซิกไม่ย้อนเกิน)
	Class B
	โปรแอ๊งค์ & ครูลูกแก้ว
	กฎห้ามไล่ไม้เกินกรอบ
	<= 200 จุด จากกรอบ
	Class A
	แม่ปลา (0V3goMB3i-c)
	กฎซิกค้ำซิกหมดแรง
	3–4 ชุด
	Class B
	ครูลูกแก้ว (kbeTRMor0F4)
	สัดส่วนเนื้อเทียน Doji (PD)
	body / range <= 0.15 (ช่วงทดสอบ 0.10–0.20)
	Class U [HYPOTHESIS]
	ไม่ระบุเป็นทศนิยมในคลิป
	จำนวนแท่งยืนยัน SW (min_sw_bars)
	4 แท่ง (ช่วงทดสอบ 3–6)
	Class U [HYPOTHESIS]
	ปรับตามพฤติกรรม XAUUSDm
	ระยะคงเหลือห้ามไล่ปลายรอบ
	< 500 จุด (ช่วงทดสอบ 300–600 จุด)
	Class U [HYPOTHESIS]
	ครูลูกแก้วระบุตัวอย่าง 200–300 จุด
	ระยะพักตัวกลับทิศ 2 ระยะ
	> 1,000 จุด
	Class U [HYPOTHESIS]
	ต้องเทียบกับ ATR ยุคทองคำ > $3,000–$4,500
	________________


หมวด 6: แผนการทดสอบ Backtest บนข้อมูลจริง XAUUSDm (MT5)
6.1 มาตรฐานการทดสอบแบบ Strictly Causal & Anti-Overfitting
* แหล่งข้อมูล: แท่งเทียนจริง XAUUSDm จาก MT5 (Exness) ครบ 4 Timeframe (D1, H4, H1, M5) ซิงค์เวลาตาม Server Time ของโบรกเกอร์
* การแบ่งช่วงข้อมูล (IS vs OOS):
   * In-Sample (IS): 60% แรกของชุดข้อมูล (ใช้ปรับจูนพารามิเตอร์ Class U เท่านั้น เช่น doji_body_to_range_max, min_sw_bars, min_remaining_room_pts)
   * Out-of-Sample (OOS): 40% หลังสุด (ล็อกพารามิเตอร์ทั้งหมด ห้ามแตะต้อง) + ทดสอบ Walk-Forward Rolling Window เพื่อตรวจความเสถียรข้ามยุคความผันผวน (Volatility Regime)
* การตรวจสอบ Strictly Causal 100%: ทุกฟีเจอร์ของ D1/H4/H1 ต้องอัปเดตเมื่อแท่งปิด (bar_close_time <= current_m5_time) เท่านั้น และทำ Look-ahead Sanity Test โดยรันแบบ Streaming ทีละแท่งเทียบกับ Batch ต้องได้ลำดับสัญญาณตรงกัน 100%
* ต้นทุนจำลองจริง: คิด Spread เฉลี่ย + ช่วงข่าว, Slippage ขั้นต่ำ 20–50 จุด และ Commission (ถ้ามี)
6.2 ตาราง Ablation Test (พิสูจน์มูลค่าเพิ่มของ ChartCycleEngine บน H4 SIG)
รหัสการทดลอง
	องค์ประกอบที่เปิดใช้งาน
	สิ่งที่ต้องการพิสูจน์
	ตัวชี้วัดหลัก (วัดแยก IS vs OOS)
	Exp-0 (Baseline)
	H4 SIG เดิม (PA + ไส้หลังซิก โดยไม่กรองวงจร)
	ค่ามาตรฐานตั้งต้นของระบบ H4 SIG ล้วน
	Win Rate, Expectancy (R/$), Profit Factor, Max DD%, จำนวนไม้
	Exp-1 (+SW & Breakout Filter)
	Exp-0 + กรอง SW แคบ (กรอบชนะซิก) + กรอง OVL Fakeout
	ลดการโดนฟันหลอในกรอบ SW แคบและหลุดหลอกได้จริงหรือไม่
	Δ Win Rate, Δ Max DD%, สัดส่วนไม้แพ้ที่ถูกตัดออก
	Exp-2 (+D1/H4 MTF Matrix)
	Exp-1 + ล็อกหน้าตาม D1 ต้นรอบ (<5,000 จุด) และ WAIT เมื่อ D1 ครบ 10,000 จุด
	กฎ "เทรนชนะกรอบ" และ "รอบเล็กส่งรอบใหญ่" เพิ่ม Profit Factor หรือไม่
	Δ Profit Factor, Δ Expectancy (IS vs OOS)
	Exp-3 (+3 Rest & Doji Filter)
	Exp-2 + แยก REST_CONT / REST_DOJI (PD_RUN vs PD_REV) / REST_REV
	การรอ Doji เลือกทางและคัดกรองพักตัวกลับทิศช่วยลด False Reversal หรือไม่
	Δ Win Rate หลังชน TP1, Δ Avg Winner / Avg Loser
	Exp-4 (+Failure Mode Guards)
	Exp-3 + กรองปลายรอบ (remaining < 500 จุด), ห้ามไล่ >200 จุด, และ H1 กลับตัวหลังเลย TP1
	การป้องกันปลายรอบลด Drawdown และ Tail Loss ได้มากน้อยแค่ไหน
	Δ Max DD%, Δ Worst Loss Streak, Calmar Ratio
	Exp-5 (Full ChartCycleEngine + Sensitivity)
	Exp-4 ครบระบบ + ทดสอบความไวพารามิเตอร์ Class U (±20%)
	ผลลัพธ์ OOS ยังคงเหนือ Baseline อย่างมีนัยสำคัญแม้เปลี่ยนค่า Class U หรือไม่
	OOS Profit Factor, OOS Expectancy, Parameter Stability
	6.3 เกณฑ์การตัดสินผ่าน (Pass Criteria สำหรับนำขึ้น Real-time ใน F:\XAUUSD_AI_Suite)
1. OOS Profit Factor ของ Exp-4/5 ต้องสูงกว่า Exp-0 (Baseline) อย่างน้อย +15% และมีค่าไม่ต่ำกว่า 1.40
2. OOS Max Drawdown ลดลงจาก Baseline อย่างน้อย 20% โดยจำนวนไม้เทรดยังคงมากพอทางสถิติ (เช่น >= 100 ไม้ใน OOS)
3. IS-to-OOS Degradation: ค่า Expectancy ใน OOS ไม่ลดลงเกิน 30% เมื่อเทียบกับ IS (ป้องกัน Overfitting พารามิเตอร์ Class U)
________________


รายการแหล่งอ้างอิงทั้งหมด
ลำดับ
	ชื่อคลิป / แหล่งข้อมูล
	ช่อง / ผู้เผยแพร่
	ระดับหลักฐาน
	ช่วงเวลาสำคัญในคลิป
	URL
	1
	เข้า OVL ยังไงไม่หลงกรอบ? แม่ปลาอธิบายให้เข้าใจในคลิปเดียว
	สำนักลูกศิษย์แม่ปลาปากกาเขียว (แม่ปลาอธิบายเอง)
	Class A
	00:00:12–00:00:50 (OVL กรอบ TP ≤300 จุด), 00:02:40 (กฎห้ามไล่ไม้เกิน 200 จุด), 00:05:10–00:06:30 (ยืนกรอบไม่ได้ / นับไส้หลังซิก), 00:07:50–00:08:55 (วอลุ่มสูงงดเล่นพักตัว)
	https://www.youtube.com/watch?v=0V3goMB3i-c
	2
	คลิปนี้ดี เห็นภาพชัดไล่วงจรกราฟ เขียนแผนเทรดกับแม่ปลาปากกาเขียว
	WiRynn Happy Zone (แม่ปลาสอนสด)
	Class A
	00:00:25–00:01:55 (นับรอบ H4 1,500/3,000 จากไส้หลังซิก), 00:02:00–00:02:45 (จุดเช็ค), 00:03:25–00:04:05 (H4 เลย 1,500 แล้ว H1 กลับตัวให้ออก)
	https://www.youtube.com/watch?v=7gosxWxkA64
	3
	📊 3 รูปแบบการพักตัว ที่ต้องรู้เวลาดูวงจรกราฟ 🤔 ในระบบปากกาเขียว
	โปรแอ๊งค์ คนบ้ากราฟ
	Class B
	00:00:00–00:01:10 (วงจรเริ่มที่ SW), 00:01:18–00:02:35 (พักกลับทิศทำ SW), 00:02:37–00:04:45 (พักเพื่อไปต่อ & กฎ 50%), 00:05:07–00:07:20 (พักแบบ Doji / พิรัน / พิกลับตัว)
	https://www.youtube.com/watch?v=BaH_DyHZ0EI
	4
	EP.5 วงจรกราฟ ความสัมพันธ์ TF #ระบบแม่ปลาปากกาเขียว
	ครูลูกแก้ว #ลูกแก้วเทรดทอง
	Class B
	00:07:40–00:12:15 (วงจร 4 เฟส & รอบวิ่งทุก TF), 00:13:30–00:19:45 (ระยะพักตัว & ลำดับ SW ข้าม TF), 00:21:30–00:34:00 (ซิกค้ำซิก & พักถอดไส้/เปลี่ยนสี), 00:50:00–00:54:50 (SW แคบ vs กว้าง), 01:06:05–01:08:00 (ซิกค้ำซิก 3–4 ชุด)
	https://www.youtube.com/watch?v=kbeTRMor0F4
	5
	EP.2 เทรน ชนะ กรอบ กรอบ ชนะ Sig #ระบบแม่ปลาปากกาเขียว
	ครูลูกแก้ว #ลูกแก้วเทรดทอง
	Class B
	02:13:20–02:19:50 (ไส้หลังซิก / ปลายรอบไม่คุ้ม / เงื่อนไขสวน TP), 02:34:30–02:39:50 (เทรนชนะกรอบ กรอบชนะซิก / ซิกค้ำซิก / ซิกชนซิก), 02:42:35 (ครบ TP2 = จบ)
	https://www.youtube.com/watch?v=ESHDuiVPJow
	6
	EP.6 พักครึ่ง พักสวิง #ระบบแม่ปลาปากกาเขียว
	ครูลูกแก้ว #ลูกแก้วเทรดทอง
	Class B
	00:17:30–00:31:20 (สูตรคำนวณพักครึ่งจากไส้หลังซิก vs พักสวิง), 00:52:40–00:58:50 (Fibo 50%–61.8% + รับต้าน + PA)
	https://www.youtube.com/watch?v=vMJt-gLxdZw
	7
	การนับรอบวิ่งระบบแม่ปลา
	Swing Trade เปลี่ยนชีวิต by ครูมะเหมี่ยวครูแนน
	Class B
	00:00:20–00:05:15 (ตัวอย่างการนับรอบ W1/D1/H4/H1 จากปลายไส้หลังซิก)
	https://www.youtube.com/watch?v=-1ErrpgVhy0
	8
	ไล่วงจรกราฟยังไง ให้รอด #ระบบแม่ปลาปากกาเขียว
	น้ำก้นแก้ว
	Class B
	00:00:15–00:01:55 (พิรัน, ปิดเนื้อต่ำกว่า SW Day, ซิกชนซิก & แตะจุดเช็คตีกรอบ SW)
	https://www.youtube.com/watch?v=XwrEf4V-RMU
	9
	วงจรกราฟ คีย์สำคัญของระบบ!!💚
	JingJai_Trader
	Class B
	00:00:20–00:03:15 (ลำดับวงจร 4 ขั้นตอนและตัวอย่าง H4 ↔ H1)
	https://www.youtube.com/watch?v=jIEg_Xu2DuM
	10
	Part 3 วงจรกราฟ และกรอบ SW ระบบเทรดแม่ปลาปากกาเขียว
	เทรดเดอร์บ้านนอก
	Class B
	00:07:10–00:07:50 (อ้างอิงหนังสือเล่ม 3 หัวใจวงจรกราฟ), 02:11:50–02:13:05 (จุดเช็ค & พิกลับตัว)
	https://www.youtube.com/watch?v=CzsnaRh8egw
	11
	วงจรกราฟระบบแม่ปลาปากกาเขียว: PA 5 รูปแบบ (SIG) + TP + ช่วงพักตัว/SW
	Lemon8 (@userursdiwwff4)
	Class C
	สรุปบทความภาพรวมวงจรกราฟและกรอบวัน 1,000 จุด
	https://www.lemon8-app.com/@userursdiwwff4/7561980084588921362?region=th