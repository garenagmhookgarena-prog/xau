# 03b — Rule Formalization: Pseudocode (Phase 4)

> แปลงกฎที่ยืนยันได้ (Class B/C) เป็น Boolean/Math/Pseudocode เพื่อเขียนโปรแกรม.
> กฎ Class C ที่เป็นตัวเลขของบุคคลที่สามติดธง `[HYPOTHESIS]` — เป็น candidate เท่านั้น.
> กฎ Class U ถูกแยกออก ไม่ใส่ใน engine จนกว่าจะพบหลักฐาน.
> หน่วยภายใน: ราคาเป็น USD; "จุด" → ×0.01.

## 0. Constants (from Rule DB)

```
PT = 0.01                 # 1 จุด = 0.01 USD (Class B)
FRAME_PT   = 1000         # RNG-01/07  -> $10
SUB_SR_PT  = 500          # RNG-03     -> $5
TOUCH_MIN  = 7
TOUCH_MAX  = 17           # RNG-02 (H4 strong frame)
SUB_TOUCH  = 7..14        # RNG-03 (H1 sub S/R)
SL_FRAME_PT = 300         # RISK-01/02
SL_FIX_PT   = 200         # RISK-03 standard
SL_FIX_US   = 300         # RISK-03 US session
CYCLE = { H1:(1000, [300,500]), H4:(1500,[300,500],3000,[500,1000]),
          D1:(5000, max10000), W1:(10000..15000), MN:(100000) }  # MTF-01..06
TP_BY_TF = { H1:(10,0), H4:(15,30), D1:(50,100), W1:(150,300), MN:(300,1000) }  # [HYPOTHESIS] USD
```

## 1. Range Engine

```python
def build_h4_frame(bars_h4, price_grid):
    # RNG-01/02: wick-tip frame, top first, 1000pt, 7-17 touches
    swing_high = max(b.high for b in bars_h4.lookback(n))
    top = snap_to_05(swing_high)          # RNG-06 round to 0/5
    bottom = top - FRAME_PT*PT
    # adjust bottom for touch count
    for candidate in grid_levels_around(bottom):
        touches = count_wick_touches(bars_h4, candidate, tol=PT)
        if TOUCH_MIN <= touches <= TOUCH_MAX:
            bottom = candidate; break
    return Frame(top, bottom, touches)

def snap_to_05(price):
    # RNG-06: round to nearest $0.5 / $5 grid (ends in 0 or 5)
    return round(price * 2) / 2          # 0.5 steps -> ends in 0 or 5 cents
```

## 2. SIG Engine (state machine)

```python
class Sig:
    status: PENDING | CONFIRMED | INVALIDATED
    tf: str
    direction: BUY | SELL
    post_wick: float        # ไส้หลัง (SIG-10)
    sl: float

def scan_sig(bars):
    for pattern in [PAT1, PAT2, PAT3]:          # SIG-03..05 [HYPOTHESIS]
        if pattern.matches(bars.closed()):       # evaluate on CLOSED bars only
            yield Sig(status=PENDING)

def update_sig(sig, count_bar):
    # SIG-08/09: confirm on counting-bar close, invalidate on body violation
    if sig.status == PENDING and count_bar.is_closed:
        if body_violation(count_bar, sig):        # [HYPOTHESIS threshold]
            sig.status = INVALIDATED
        else:
            sig.status = CONFIRMED
            sig.post_wick = post_sig_wick(count_bar)  # SIG-10
            sig.sl = max(behind_swing(), sig.post_wick, frame_sl())  # RISK
```

> **ไม่มี Look-ahead:** `count_bar.is_closed` เป็นจริงเฉพาะเมื่อเวลา ≥ close time ของแท่ง. ห้ามใช้ high/low/close ของแท่งปัจจุบันในการ confirm แท่งเดียวกัน.

## 3. Entry (SIG + กรอบ)

```python
def entry_trigger(sig, frame, bar_m5):
    # SIG-13/14 + SET-01
    if sig.direction == BUY:
        return bar_m5.broke_price_up() or bar_m5.held_frame(frame.top)
    else:  # SELL
        return bar_m5.broke_price_down() or bar_m5.broke_frame(frame.bottom)
    # mode (SIG-22): enter_now | pullback | breakout ; conservative requires retest

def enter(sig, mode):
    entry_price = bar_m5.close                      # fill at bar close
    sl = sig.sl                                    # from SIG engine
    tp = TP_BY_TF[sig.tf]                          # MTF-15 [HYPOTHESIS]
    return Trade(entry_price, sl, tp, tf=sig.tf)
```

## 4. Cycle / MTF Engine

```python
def cycle_state(tf_bars, sig):
    origin = sig.post_wick                          # MTF-11
    leg, rest = CYCLE[sig.tf]
    # MTF-08: rest must not exceed post_wick
    rest_allowed = min(rest, distance(origin, sig.post_wick))
    # MTF-12: smaller cycles feed larger
    # MTF-14: cycle ends on reversal PA at key zone AND break of prior H4 swing
    return {'run': leg, 'rest': rest_allowed, 'origin': origin}

def multi_tf_confirm(sigs_by_tf):
    # SIG-16: same-direction sig on >=2 TFs raises TP probability
    return sum(1 for tf in sigs_by_tf if sigs_by_tf[tf].direction == d) >= 2
```

## 5. Risk & Fill (no look-ahead, worst-case intrabar)

```python
def fill_model(trade, intrabar_path):
    # intrabar_path = ordered M1 ticks/bars inside the entry bar
    for level in intrabar_path:
        if level <= trade.sl and level >= trade.tp:   # ambiguous bar
            return 'SL'                                # worst-case: SL first
        if level <= trade.sl: return 'SL'
        if level >= trade.tp: return 'TP'
    return 'OPEN'

def apply_costs(trade):
    trade.entry -= spread/2 + slippage               # buy@ask, sell@bid
    trade.pnl  -= commission
```

## 6. Validation (Walk-Forward)

```python
def walk_forward(bars, train_months=12, test_months=3):
    for (train, test) in rolling_windows(bars, train_months, test_months):
        params = fit(train)           # only B/C rules; NO overfit to test
        report(evaluate(test, params))  # report ONLY test folds
```

---

## หมายเหตุสำคัญ (ไม่ละเมิดโจทย์)
- ตัวเลข `PAT*` %, `$5 gap`, `TP_BY_TF`, `ATH $10` เป็น Class C (บุคคลที่สาม) → ตั้งค่าเป็น `[HYPOTHESIS]` และไม่ใช้อ้างว่าเป็นกฎต้นฉบับ.
- `verified_only` flag: เมื่อ true → ใช้เฉพาะ Class B rules (frame 1000, 07:00 UTC/Exness, 0/5, cycle H1/H4/D1, SL 300/200). Class C ที่เป็นเอกสารศิษย์พี่ถือเป็น "best-available" และต้องรายงานแยก.
- ไม่สรุป Edge จนกว่าจะรัน Out-of-sample จริง.
