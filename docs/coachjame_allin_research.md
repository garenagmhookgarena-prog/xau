# รายงานวิเคราะห์เชิงเทคนิค (Technical Reverse Engineering): ระบบเทรดช่อง "โค้ชเจมส์สอนเทรดสั้น - All in" (`@CoachjameSB`)

- **วันที่บันทึก:** 2026-12-12
- **แกนหลัก (`Class A`):** ชุดเครื่องมือ Fibonacci 5 แบบ (`Retracement`, `Extension`, `Circles`, `Fans ทับซ้อน`, `Time Zones`) + `Market Structure` + `MACD / Divergence`
- **โซนเข้าลึก (`PRZ`):** `78.6%` (Gartley) – `88.6%` (Bat) ของขา `X -> A` + ยืนยันด้วย `MACD Divergence` หรือ `Reversal Candle / MSS`
- **SL / TP:** SL นอก `100%` (จุด `X` + buffer) | TP เก็บแรงรีบาวที่ `38.2%–61.8%` หรือ `RR 1:2`
- **นิยาม "All in" (`Class B`):** ไม่ใช่ทุ่มเงินต้นหมดหน้าตัก แต่คือ **`PROFIT_COMPOUND`** (กันเงินต้นไว้ แล้วนำ "กำไร" ที่ทำได้มาทบต้นในจุด High-Confluence)
- **ช่องว่าง `UNKNOWN` ที่ต้องทำ Sensitivity Test:** Custom ratios ของ Fibo Circle/Fan, ค่า MACD/EMA เฉพาะ, นิยาม Swing Anchor, Limit vs Confirmation, และสัดส่วน Profit Compounding
