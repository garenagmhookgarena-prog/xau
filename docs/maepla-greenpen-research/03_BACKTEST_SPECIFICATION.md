# Backtest Specification — Mae Pla Green Pen (แม่ปลา ปากกาเขียว) XAUUSD

> **สถานะ**: Specification สำหรับเขียนโปรแกรม Backtest. ค่าพารามิเตอร์ของกฎทั้งหมดต้องดึงจาก `02_RULE_DATABASE.md` ที่ผ่านการยืนยัน (Evidence Class A/B เท่านั้น). กฎ Class C/D/U จะไม่ถูกใส่เป็น "กฎต้นฉบับ" แต่ใช้เป็น candidate ที่ติดธง `[HYPOTHESIS]` เพื่อทดสอบสมมุติฐานแยกต่างหาก.
> ข้อห้ามตามโจทย์: ไม่ใช้แท่งที่ยังไม่ปิดยืนยัน SIG, ไม่ Look-ahead, ไม่ Survivorship, ไม่เลือกเฉพาะเคสสวย, ไม่สรุปว่ามี Edge จนกว่าจะมีผลทดสอบ.

---

## 1. ข้อมูล (Data)

- Symbol: XAUUSD (Gold Spot)
- Timeframes: M1, M5, M15, H1, H4, D1 (และ W1/MN ถ้ามีข้อมูล)
- ใช้ OHLC **จริง** (แท่งที่ปิดแล้วเท่านั้น). รองรับการจำลอง intrabar เพื่อ worst-case fill (ดู §6).
- Alignment: broker server time **GMT+0 (UTC)** — แท่ง H4/D1 เปิด/ปิดที่ 00:00 UTC (= 07:00 เวลาไทย) ตาม RNG-03/04.
- ป้องกัน Survivorship Bias: ใช้ข้อมูลต่อเนื่องทั้งช่วง (ไม่ตัดช่วงขาดทุน), ไม่คัดเฉพาะช่วง trending.
- แยก **In-sample / Out-of-sample** ตามเวลา (ไม่สุ่มสลับ) และใช้ **Walk-Forward** (§7).

## 2. แนวคิดแกน: event-driven, bar-close-only

- สัญญาณทุกระดับถูกประเมิน **เมื่อแท่งปิด** เท่านั้น (close of bar t). ห้ามใช้ข้อมูล intrabar ของแท่ง t ในการตัดสินใจของแท่ง t.
- Pattern/SIG จะมีสถานะ:
  - `PENDING/POTENTIAL` — pattern เกิดแล้วแต่รอ "แท่งนับ" ปิด (SIG-04)
  - `ACTIVE/CONFIRMED` — แท่งนับปิดแล้ว, SL ถูกล็อก, เริ่มนับรอบ
  - `CANCELLED/INVALIDATED` — body violation หรือไส้หลังถูกทำลาย (SIG-05, MTF-03)
- ห้าม peek ค่า high/low/close ของแท่งที่ยังไม่ปิดเมื่อประเมิน/เข้า.

## 3. Engine Pipeline (ลำดับการประมวล)

```
for each bar t (across all TFs, aligned to UTC):
    1. UPDATE state: finalize bars that just closed at t
    2. RANGE engine: build/refresh H4 frame (RNG-01/02), daily frame (RNG-03), 0/5 grid (RNG-05), ATH (RNG-06)
    3. SIG engine: scan closed bars for PAT/PA/Sig patterns (SIG-01..03, SIG-06)
         -> classify PENDING / CONFIRMED / CANCELLED per TF
    4. MTF engine: map cycles per TF, origin = post-Sig wick (MTF-04), leg/rest distances (MTF-01..03), TP targets (MTF-05)
    5. SETUP engine: match active setups (SET-01..06) with HTF bias + trigger
    6. ENTRY: only on bar close; three modes: เข้าเลย / รอย่อ / รอเบรก (RISK-04)
    7. RISK: SL from swing/ไส้หลัง/frame (RISK-01..03); TP1/TP2/TP3; partial/BE/trail (RISK-05 — parameterize, mark U)
    8. FILL model: worst-case intrabar fill (§6)
    9. RECORD: signal, trade, P&L, MFE/MAE, per-setup, per-regime
```

## 4. Rule Parameters (interface — values come from Rule DB)

ทุกกฎเป็น parameter ที่มี `source` + `evidence_class` กำกับ:

| Param | Meaning | Default source | Class | Notes |
|---|---|---|---|---|
| `frame_height_pt` | H4 frame height (จุด) | RNG-01 = 1000 | C | $10 |
| `frame_touch_min/max` | จุดสัมผัสกรอบแข็งแรง 7–17 | RNG-02 | C | count-based |
| `daily_frame_height_pt` | กรอบวัน 1000 จุด | RNG-03 | B | $10 |
| `pat1_body_max_pct` | PAT1 body/range % | SIG-01 | C (indicator default) | [HYPOTHESIS] |
| `pat2_body_min_pct` | PAT2 % | SIG-02 | C | [HYPOTHESIS] |
| `pat2_gap_usd` | PAT2 gap $5 | SIG-02 | C | [HYPOTHESIS] |
| `pat3_gap_usd` / `pat3_close_pct` | PAT3 | SIG-03 | C | [HYPOTHESIS] |
| `h4_leg_pt` | H4 รอบวิ่ง 1500 (หรือ 3000) | MTF-01/02 | C | $15 / $30 |
| `h4_rest_pt` | H4 พักตัว 300–500 (หรือ 500–1000) | MTF-01/02 | C | $3–5 / $5–10 |
| `sl_frame_pt` | SL 300 จุดจากกรอบวัน | RISK-02 | C | $3 |
| `tp_by_tf` | TP1/TP2 ต่อ TF | MTF-05 | C (indicator default) | [HYPOTHESIS] |
| `ath_step_usd` | ATH step $10, cutoff 12:00 UTC | RNG-06 | C | [HYPOTHESIS] |

## 5. ตัวเลขหน่วย (Point / Pip / USD) — ต้องแยกชัด

- Internal representation เก็บราคาเป็น USD (float) เสมอ.
- "จุด" 1 จุด = 0.01 USD (สมมุติฐาน D ที่ต้องยืนยันจากต้นฉบับ). แปลงเฉพาะตอนอ่าน parameter.
- 1 pip (XAUUSD 2dp) = 0.1 USD = 10 จุด. ห้ามปนหน่วยในโค้ด.
- ทุกเมตริกกำไร/ขาดทุนคำนวณเป็น USD แล้วค่อยแปลงเป็น R (multiples of risk).

## 6. Fill Model (Worst-case Intrabar, ป้องกัน Look-ahead)

- SL/TP ถูกตรวจบน **intrabar path** ของแท่ง ไม่ใช่แค่ high/low:
  - ใช้ข้อมูล M1 (หรือ M5 สำหรับ H4/D1) เพื่อเรียงลำดับว่าแตะ SL ก่อนหรือ TP ก่อนภายในแท่งเดียวกัน (Worst-case: SL ก่อน TP เมื่อกำกวม).
  - ถ้าไม่มี intrabar data → ใช้กฎ conservative: ถ้าแท่งเดียวแตะทั้ง SL และ TP → ถือว่า SL โดนก่อน (worst-case).
- ค่าใช้จ่าย:
  - `spread` (USD) — เข้า: ใช้ bid/ask ถูกต้อง (buy@ask, sell@bid); ออก: กลับทาง.
  - `commission` (USD/lot หรือ per-trade) — parameter.
  - `slippage` (points) — บวกลบกับ entry/SL/TP สำหรับ stop orders.
  - ใช้ worst-case (SL slip เข้าข้างเสีย, TP slip เข้าข้างเสีย).

## 7. Validation Protocol

- **In-sample / Out-of-sample** split ตามเวลา (เช่น 70/30), ห้ามสลับ.
- **Walk-Forward**: rolling window เช่น train 12 เดือน / test 3 เดือน / roll; รวมผลเฉพาะ test folds เพื่อวัด out-of-sample.
- ใช้ **same rule set** กับทุกช่วง (ไม่ curve-fit แยกช่วง).
- Monte-Carlo reshuffle ของ trades (สมมุติฐานความอิสระ) เพื่อดู distribution ของ expectancy/DD — รายงาน bootstrap CI.

## 8. Metrics ที่ต้องรายงาน

- Total Signals, Executed Trades, Cancelled/Invalidated Signals
- Win Rate, Expectancy (USD และ R), Profit Factor, Average R
- Maximum Drawdown (USD และ %), Max Consecutive Losses
- Max Favorable Excursion (MFE), Max Adverse Excursion (MAE) → วิเคราะห์ว่าควร take profit/trail ที่ไหน (ไม่ใช่ตั้ง TP เองโดยอ้างว่าเป็นต้นฉบับ)
- Compounded Growth (equity curve)
- **แยกตาม Setup** (SET-01..06) และ **แยกตาม Market Regime** (trend / range / break — ตามนิยามที่ระบุชัดเจน, ไม่ใช่ของต้นฉบับ)
- ตัวเลขทั้งหมด: Out-of-sample เป็นตัวหลัก, In-sample เป็นตัวอ้างอิง (เสี่ยง overfit)

## 9. ข้อจำกัดและการไม่ละเมิดโจทย์

- ยังไม่สามารถประกาศ "กฎต้นฉบับที่ยืนยัน" สำหรับตัวเลขส่วนใหญ่ (Class C เท่านั้น). Engine ต้องเปิด/ปิด parameter ด้วย flag `verified_only` = ใช้เฉพาะ Class A/B.
- ผล Backtest ใด ๆ เป็นเพียงสมมุติฐาน (D) จนกว่ากฎจะยืนยัน; ห้ามสรุปว่ามี Edge จากผลที่ใช้ค่าสมมุติฐาน.

## 10. Pseudocode (อ้างอิง)

```python
# ดูไฟล์ 03_BACKTEST_PSEUDOCODE.md
# สรุปสัญญาณหลัก:
def evaluate_sig(tf_bars):
    for closed_bar in tf_bars.closed():
        if matches_pat(closed_bar):            # SIG-01..03
            sig = Sig(status=PENDING)
        if sig.pending and count_bar_closed():  # SIG-04
            if body_violation(count_bar):       # SIG-05
                sig = INVALIDATED
            else:
                sig = CONFIRMED; lock_sl()
    return sigs

def evaluate_setup(sig, range_ctx, mtf_ctx):
    if setup.morning_frame() and sig.active and align_htf_bias():
        entry = choose_mode(เข้าเลย/รอย่อ/รอเบรก)  # RISK-04
        sl = max(behind_swing(), post_sig_wick(), frame_sl_300pt())  # RISK-01..03
        tp = tp_by_tf(sig.tf)                   # MTF-05
        return Trade(entry, sl, tp)
```

> ดูรายละเอียด pseudocode เต็มใน `03_BACKTEST_PSEUDOCODE.md` (จะเขียนหลังรวมผลหลักฐานจาก subagents).
