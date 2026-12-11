# RULE DATABASE — แม่ปลา ปากกาเขียว (Mae Pla Green Pen) XAUUSD

> ฐานข้อมูลกฎทั้งหมด พร้อม Evidence และสถานะยืนยัน. วันที่ 2026-12-10.
> **Evidence Class:** A = เจ้าของระบบยืนยันโดยตรง · B = หลายแหล่งอิสระสนับสนุน · C = บุคคลที่สามแหล่งเดียว · D = สมมติฐานต้องทดลอง · U = ยังไม่มีข้อมูล
> **สำคัญ:** จากการสอบสวน **ไม่พบแหล่ง A (เจ้าของยืนยัน) เลย** — เจ้าของ "แม่ปลา" ยังยืนยันตัวตนไม่ได้. แหล่งหลักที่สุดคือเอกสาร "เอกสาร สอนระบบแม่ปลา 2" ของ **ศิษย์พี่ จ้าว (Senior Student)** = Class C แต่ถูก corroborate โดยหลายแหล่ง → บางกฎยกเป็น B.
> กฎ C/D/U **ไม่ใช่** กฎต้นฉบับที่ยืนยัน.
> หน่วย: จุด = 0.01 USD (B); $ = USD. รหัสแหล่ง S# ดู `00_SOURCE_REGISTER.md`.

## A. Range / Framework

| Rule ID | Rule | Source | Class | Conf. | Conflict | Backtest Impl |
|---|---|---|---|---|---|---|
| RNG-01 | ตีกรอบ H4 จากปลายไส้ (wick tip) — กรอบบนก่อน แล้วกรอบล่าง ระยะ 1,000 จุด | S1 p.2 | C | Med | — | frame from H4 swing high/low (wick), height 1000 pt |
| RNG-02 | ขยับกรอบล่างให้ได้จุดสัมผัส 7–17 = กรอบแข็งแรง | S1 p.2 | C | Med | ตัวเลขจากเอกสารศิษย์พี่เท่านั้น | count touches 7–17 |
| RNG-03 | เส้นย่อย S/R ~500 จุด จากปลายไส้ H1, จุดสัมผัส 7–14 | S1 p.2 | C | Med | — | sub-S/R 500 pt, H1 wick tips |
| RNG-04 | แท่ง D1/H4/H1 ปิดที่ 07:00 เวลาไทย = 00:00 UTC (GMT+0) | S1,S3,S5,S2 | B | High | — | candle boundary = 00:00 UTC |
| RNG-05 | Broker H4 ต้อง EXNESS; City Index แนะนำ | S1,S3 | B | High | — | UTC alignment |
| RNG-06 | ตีกรอบ/เส้นที่เลขลงท้าย 0 และ 5 (2605/2610/2615/2620…) | S1,S6,S7 | B | Med | step ไม่ระบุตัวเลข | round levels at 0/5 |
| RNG-07 | กรอบวัน 1,000 จุด | S3,S4,S1 | B | High | — | daily frame $10 |
| RNG-08 | ATH frame: สแกน H4, line เมื่อ high ก่อน 12:00 UTC เกิน ATH เดิม $10 | S2 (default) | C | Low | ค่า default ของ indicator | ATH step $10 |
| RNG-09 | Breakout: "ครบรอบการวิ่ง กราฟจะวิ่งหากรอบเสมอ มีแท่งเบรค"; "ชิดกรอบ มีแท่ง M5 เบรค" | S1 | C | Med | — | M5 break trigger |
| RNG-10 | เงื่อนไข "กรอบพัง" / false breakout เชิงตัวเลข | — | U | — | ไม่พบ | NOT FOUND |
| RNG-11 | พฤติกรรมกราฟรายชั่วโมง (07–23 น. ไทย) | S1 p.15 | C | Med | — | session filter/regime |

## B. SIG / PA / PAT Detection

| Rule ID | Rule | Source | Class | Conf. | Conflict | Backtest Impl |
|---|---|---|---|---|---|---|
| SIG-01 | PA = โครงสร้างแท่ง/สวิง; Sig = PA ที่คอนเฟิร์มแล้ว | S9,S13 | B | Med | — | state machine PA→Sig |
| SIG-02 | "PA 5 รูปแบบ" มีจริง แต่รายละเอียด 5 แบบไม่เปิดเผย | S9,S10 | C | Low | ไม่พบรายละเอียด | NOT FOUND (details) |
| SIG-03 | PAT1 (แท่งเดียว) body<40→50% range, อยู่ใกล้สุด | S2 | C | Low | ค่า default indicator | body/range % |
| SIG-04 | PAT2 (2 แท่ง) แท่ง2 สวนทาง body≥50%, gap≤$5 | S2 | C | Low | — | 2-candle engulf |
| SIG-05 | PAT3 (3 แท่ง) วิ่ง+พัก+ยืนยัน, gap≤$5, close≥50% | S2 | C | Low | — | 3-candle structure |
| SIG-06 | PD (Doji) เพิ่มภายหลัง default off | S2 | C | Low | — | doji |
| SIG-07 | PAT 4 / PAT 5 | — | U | — | ไม่พบ | NOT FOUND |
| SIG-08 | แท่งนับ (counting bar): ยังไม่ปิด=Potential, ปิด=Confirmed (ล็อก SL) | S2 | C | Low | — | confirm on next close |
| SIG-09 | Body violation: body แท่งนับเกิน threshold → ยกเลิก | S2 | C | Low | — | invalidation |
| SIG-10 | "ไส้หลัง Sig" = วาง SL + จุดเริ่มนับรอบ + "จุดเช็ค" | S1,S9,S11 | B | Med | — | SL/origin = post-Sig wick |
| SIG-11 | "ไส้อนุมาน" = คาดการณ์ ยังไม่ยืนยัน; ไส้หลังสมบูรณ์ต้องคอนเฟิร์ม | S11 | C | Med | — | unconfirmed vs confirmed |
| SIG-12 | ไส้หลัง Sig ถูกทำลาย → นับรอบใหม่ได้ | S11 | C | Med | — | cycle reset |
| SIG-13 | Sig Buy → เข้า M5 เมื่อแท่งเบรคราคา/ยืนกรอบได้ | S1 | C | High | — | buy entry |
| SIG-14 | Sig Sell → เข้า M5 เมื่อแท่งเบรคราคา/หลุดกรอบ | S1 | C | High | — | sell entry |
| SIG-15 | "SIG + กรอบ" = เข้าด้วยสัญญาณคู่กรอบ | S1 | C | High | — | signal+frame |
| SIG-16 | Sig เหมือนกัน ≥2 TF → โอกาสถึง TP 100% สูงขึ้น | S1 | C | Med | — | multi-TF confirm |
| SIG-17 | "Sig ค้ำ Sig" (ค้ำ = prop) เช่น Sig H4 ค้ำ H1 ทิศเดียวกัน | S1 | C | Med | — | higher-TF props lower |
| SIG-18 | "Sig ชน Sig" | — | U | — | ไม่พบนิยาม | NOT FOUND |
| SIG-19 | "Sig สวนทาง" | — | U | — | มีแค่คำ "สวน" (SL) | NOT FOUND (def) |
| SIG-20 | "Sig ค้าง" | S10 (title) | U | Low | รายละเอียดไม่เปิดเผย | NOT FOUND (def) |
| SIG-21 | Active SIG / Pending SIG (นิยาม Mae Pla) | — | U | — | มีแค่ Potential/Confirmed (บุคคลที่สาม) | NOT FOUND |
| SIG-22 | เข้า 3 แบบ: เข้าเลย / รอย่อ / รอเบรก; Conservative(retest)/Aggressive | S9 | B | Med | — | 3 entry modes |

## C. Trading Setups

| Rule ID | Rule | Source | Class | Conf. | Conflict | Backtest Impl |
|---|---|---|---|---|---|---|
| SET-01 | กรอบวัน: ชิดกรอบ + แท่ง M5 เบรค → เข้า; SL 300 จุดจากกรอบ | S1 | C | Med | — | daily-frame break entry |
| SET-02 | Sig H4: เข้า M5 ตามเงื่อนไขเบรค/ยืน/หลุดกรอบ | S1,S9 | B | Med | — | H4 sig + M5 trigger |
| SET-03 | Sideway (SW): ย่อเข้าหาโซน SW แล้วเข้า ไม่ไล่แท่งใหญ่; SL หลังสวิงฐาน | S9 | C | Low | — | pullback to SW zone |
| SET-04 | พักตัวครบรอบ: "เข้าด้วยการพักตัวครบรอบ H1 H4 D1 W1 MN" | S1 | C | Med | — | rest-after-complete entry |
| SET-05 | ครบรอบ TP MN/Week → จะ SW | S11b | C | Med | — | post-TP sideway |
| SET-06 | ATH Framework (พ่อชล): ตาม/สวน ที่ ATH | S14,S2 | C | Low | ตัวเลข default indicator | ATH follow/fade |
| SET-07 | "TF Day Pa Sell P2 ต้องย้อนเก็บ Body" (เวลา 15:00) | S11 | C | Low | เวลา = ไทย? | D1 P2 body-retrace |
| SET-08 | จำนวนท่าทางการ (closed list) ของระบบ | — | U | — | ไม่มีแหล่ง | NOT FOUND |

## D. Multi-Timeframe Cycle

| Rule ID | Rule | Source | Class | Conf. | Conflict | Backtest Impl |
|---|---|---|---|---|---|---|
| MTF-01 | H1 รอบวิ่ง 1,000 จุด / พัก 300–500 จุด | S1 p.7 | B | High | — | H1 leg $10 |
| MTF-02 | H4 รอบวิ่ง 1,500 จุด (100%) หรือ 3,000 จุด | S1 p.7, S10 | B | High | สองโหมด (ไม่ขัดแย้ง) | H4 leg $15/$30 |
| MTF-03 | H4 พัก 300–500 หรือ 500–1,000 จุด | S1 p.7 | C | Med | — | H4 rest $3–5/$5–10 |
| MTF-04 | D1 รอบวิ่ง 5,000 จุด (2,500=100%), สูงสุด 10,000 | S1 p.7, S11b | B | Med | — | D1 leg $50–100 |
| MTF-05 | W1 รอบวิ่ง 10,000–15,000 จุด | S1 p.7 | C | Med | thipchart W1 TP2=$300 เกินช่วง | W1 leg $100–150 |
| MTF-06 | MN รอบวิ่ง 100,000 จุด | S1 p.7 | C | Med | — | MN leg $1000 |
| MTF-07 | "กราฟจะไม่วิ่งที่เดียวครบรอบ" (มีพักระหว่างทาง) | S1 p.7 | C | Med | — | allow intra-leg rest |
| MTF-08 | พักไม่เกินไส้หลัง Sig; ไส้หลังไม่ถูกทำลาย; Sig ดีเกิดใกล้กรอบ | S1 | C | Med | — | rest depth ≤ post-Sig wick |
| MTF-09 | พักตัว 2 ระยะ: 300–500 ปกติ; >1000 ต้อง เบรก+PAกลับ+Sigตรงข้าม H1+ | S11b | C | Med | — | 2-phase rest |
| MTF-10 | พักตัว 50% = ครึ่งสวิงจาก Sig ชุด | S11b | C | Low | — | 50% retrace |
| MTF-11 | เริ่มนับรอบจากไส้หลัง Sig | S9 | C | Med | — | origin = post-Sig wick |
| MTF-12 | รอบเล็กส่งรอบใหญ่ (H1/H4 → Day) | S11b | B | Med | — | cycle nesting |
| MTF-13 | H4 ครบรอบ → H1 SW | S1 | C | Med | — | post-H4 sideway |
| MTF-14 | รอบจบเมื่อ (ก) PA กลับตัวที่โซนสำคัญ + (ข) เบรกสวิงหลัก H4 | S9 | C | Med | — | cycle end = PA + swing break |
| MTF-15 | TP ต่อ TF (ตัวเลขบุคคลที่สาม): H1=10/0, H4=15/30, D1=50/100, W1=150/300, MN=300/1000 (USD) | S2 | C | Low | ต้นฉบับไม่มีตาราง TP ชัดเจน | per-TF TP [HYPOTHESIS] |
| MTF-16 | TP1/TP2/TP3 ตัวเลขจากต้นฉบับ | — | U | — | มีแค่ "TP 300 จุด 100%" | NOT FOUND |
| MTF-17 | ลำดับ priority TF ที่เป็นทางการ (W1→…→M1) | — | U | — | อนุมานเท่านั้น | NOT FOUND |

## E. Risk Management

| Rule ID | Rule | Source | Class | Conf. | Conflict | Backtest Impl |
|---|---|---|---|---|---|---|
| RISK-01 | SL 300 จุดจากกรอบ (ชิดกรอบ/เข้าเฟรม) | S1 | C | Med | — | SL = frame ±300 pt |
| RISK-02 | SL 300 จุดจากกรอบ (ฝั่งสวน/counter) | S1 | C | Med | — | SL = frame ±300 pt |
| RISK-03 | SL คงที่ 200 จุด (ปกติ) / 300 จุด (ตลาดอเมริกา) | S1 | C | Med | ไม่ชัดว่า fixed vs จากกรอบ อันไหนก่อน | fixed SL |
| RISK-04 | SL หลังโครงสร้าง/สวิงที่ "ไอเดียผิด" | S9 | C | Low | — | SL behind swing |
| RISK-05 | SL จากไส้หลัง Sig (ด้านล่างสำหรับ SELL) | S9,S11 | B | Med | — | SL = post-Sig wick |
| RISK-06 | RR ≥ 1:3, SL สั้น TP ยาว | S11 | C | Med | — | RR filter |
| RISK-07 | Partial close / Break-even / Trailing / ยกเลิก / Position sizing / lot | — | U | — | ไม่พบ | NOT FOUND |
| RISK-08 | Spread / Commission / Slippage ที่ระบบกำหนด | — | U | — | มีแค่แนะนำ broker | NOT FOUND |
| RISK-09 | ตัวอย่างเวลาเข้า 15:00 (ไทย) / H1 16:00 (SL ใต้แท่ง 15:00=จุดเช็ค) | S11b | C | Low | เวลา=ไทย? | time filter [HYPOTHESIS] |

## หน่วยวัด (Point/Pip/USD) — สรุป

| ข้อสรุป | ค่า | Class |
|---|---|---|
| 1 จุด (point) | 0.01 USD | B (สอดคล้องหลายแหล่ง) |
| 1 pip | 0.1 USD = 10 จุด | B |
| $1 | 100 จุด | B |

## สรุปสถิติฐานข้อมูล
- รวมกฎที่ระบุได้: ~55 Rule IDs
- Class A (เจ้าของยืนยัน): **0** (ไม่พบแหล่งเจ้าของ)
- Class B (หลายแหล่งอิสระ): ~13
- Class C (บุคคลที่สาม): ~30
- Class D (สมมติฐาน): 0 (ยังไม่สร้างสมมติฐานตัวเลขเพิ่ม)
- Class U (UNKNOWN/NOT FOUND): ~12
