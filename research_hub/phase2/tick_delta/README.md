# Tick-Rule Delta Store (Phase 2 — Batch 1, ข้อ 4)

> สถานะ: **PROPOSED** — โครงสร้าง + สคริปต์พร้อมใช้ และทดสอบกับ MT5 จริงแล้ว
> ยังไม่มีการแก้ `app/` ใด ๆ

เป้าหมาย: แทนที่ **close-location proxy** ที่ใช้ในชุด CSV (ไม่มี tick) ด้วย
**tick-rule delta จริงจาก MT5** ที่เก็บสะสมรายวัน เพื่อให้งานวิจัยรอบถัดไป
ตรวจสอบ/เลิกใช้ proxy ได้โดยไม่ต้องโหลดประวัติซ้ำ

---

## 1. ทำไมต้องเก็บสะสมรายวัน

- CSV OHLC ไม่มี bid/ask → `delta` ใน Phase 1 เป็น *proxy* จากตำแหน่งปิดในแท่ง
  (Spearman กับ tick-rule จริง = **0.728** บน 414 แท่ง / 751k ticks)
- MT5 ให้ tick ย้อนหลังได้จำกัด และ `copy_ticks_range` ต่อวันใช้เวลา ~1–2 วินาที
  → เก็บวันละไฟล์แล้ว append manifest คือทางที่ถูกที่สุด
- เมื่อมีครบ 3–6 เดือน จะวัดได้ว่า `Δ SURGE` / `Δ FLIP2` จาก proxy ยังให้ผล
  เหมือน tick จริงหรือไม่ (โดยไม่ต้องรันใหม่ทั้งชุด)

## 2. โครงสร้างไฟล์

```
phase2/tick_delta/
├── collect_tick_rule_delta.py     # สคริปต์เก็บ (ตัวเดียวจบ)
├── RUN_TICK_DELTA_DAILY.bat       # เรียกจาก Task Scheduler
├── README.md                      # ไฟล์นี้
├── data/
│   └── <SYMBOL>/<TF>/<YYYY>/
│       └── <SYMBOL>_<TF>_<YYYY-MM-DD>.csv.gz    # 1 ไฟล์ = 1 วัน UTC
├── meta/
│   ├── manifest.jsonl             # append-only: provenance ต่อ (day, tf)
│   ├── daily_rollup.csv           # สรุปรายวัน (delta รวม, spread, rho)
│   └── state.json                 # ผลรันล่าสุด
└── logs/
    └── collect_YYYYMMDD.log
```

### คอลัมน์ในไฟล์รายวัน

| คอลัมน์ | ความหมาย |
|---|---|
| `time_utc` | เวลาเปิดแท่ง (UTC, ISO-8601) — แปลงจาก server EET/EEST ด้วยกฎ EU-DST เดียวกับทั้งระบบ |
| `bar_server_epoch` | epoch ดิบจาก MT5 (server) ใช้ join กับแท่งอื่นได้ตรง ๆ |
| `open…close` | OHLC ของแท่ง |
| `tick_volume` | tick count ของโบรกเกอร์ (ค่าที่ MT5 รายงาน) |
| `tick_count` | จำนวน tick ที่ match เข้าแท่งได้จริง |
| `buy_ticks` / `sell_ticks` | จำนวน uptick / downtick ตาม mid-price tick rule |
| `delta` | `buy_ticks - sell_ticks` (นับเป็น **จำนวน tick** ไม่ใช่สัญญา) |
| `delta_ratio` | `delta / tick_count` (−1…+1) — ตัวที่ควรใช้เทียบกับ proxy |
| `cvd` | ผลสะสมของ `delta` ตั้งแต่เปิดวัน (รีเซ็ตรายวัน) |
| `spread_mean_usd` | ค่าเฉลี่ย `ask - bid` ในแท่ง (USD) |
| `mid_open` / `mid_close` | mid ราคาเปิด/ปิดของแท่งจาก tick |
| `proxy_delta` | close-location proxy (volume-scaled) ของแท่งเดียวกัน |
| `proxy_delta_ratio` | proxy หารด้วยค่าเฉลี่ย |proxy| 20 แท่งก่อนหน้า (เทียบสเกลกับ `delta_ratio`) |

### manifest ต่อวัน (ตัวอย่างฟิลด์)

```json
{"status":"ok","day":"2026-12-03","symbol":"XAUUSDm","tf":"M5",
 "file":"data/XAUUSDm/M5/2026/XAUUSDm_M5_2026-12-03.csv.gz",
 "sha256":"…","bars":276,"ticks_fetched":942311,"ticks_in_day":510852,
 "ticks_matched_to_bars":510852,"bar_match_pct":100.0,"bars_with_20plus_ticks":276,
 "spearman_proxy_vs_tickrule":0.731,"delta_sum":1414,
 "spread_mean_usd":0.2,"mt5_build":6306,"collected_at_utc":"…"}
```

> `ticks_fetched` = tick ทั้งหมดที่ดึงมา (หน้าต่างเผื่อเวลา ±2–5 ชม.) ·
> `ticks_in_day` = tick ที่ตกในวัน UTC นั้นจริง · `bar_match_pct` = สัดส่วน tick ที่ map เข้าแท่งได้
> (ปกติ ~100%; ต่ำกว่า 100% ได้เมื่อ tick ช่วงต้นวันมาก่อนแท่งแรก)

## 3. วิธีใช้

```powershell
cd F:\XAUUSD_AI_Suite\research_hub\phase2\tick_delta

# เก็บ 5 วันล่าสุด (ค่าเริ่มต้น M5,M15)
..\..\..\venv\Scripts\python.exe collect_tick_rule_delta.py --days-back 5

# เก็บวันเดียว / ช่วงวันที่ (UTC)
..\..\..\venv\Scripts\python.exe collect_tick_rule_delta.py --date 2026-12-03 --tf M5
..\..\..\venv\Scripts\python.exe collect_tick_rule_delta.py --start 2026-11-01 --end 2026-11-30

# เก็บซ้ำทับ (เช่น หลังแก้สูตร)
..\..\..\venv\Scripts\python.exe collect_tick_rule_delta.py --date 2026-12-03 --force
```

- **Idempotent**: ไฟล์วันที่มีอยู่แล้วจะถูก `skip` (ไม่เขียนทับ/ไม่กินโควต้า)
- วันที่ไม่มีข้อมูล (เสาร์-อาทิตย์/วันหยุด) จะถูกบันทึก `status=no_data` — ไม่มีการเติมข้อมูลปลอม
- `--max-ticks-per-day` กันหน่วยความจำระเบิด (default 4,000,000 ticks)

### ตั้งเวลารายวัน (Task Scheduler)

`RUN_TICK_DELTA_DAILY.bat` เรียก `--days-back 2` (เผื่อกรณีเทอร์มินัลปิดเมื่อวาน)
แนะนำเวลารัน **07:00 น. เวลาไทย** หลังตลาดนิวยอร์กปิด:

```powershell
schtasks /Create /TN "XAUUSD TickDelta Daily" /SC DAILY /ST 07:00 ^
  /TR "F:\XAUUSD_AI_Suite\research_hub\phase2\tick_delta\RUN_TICK_DELTA_DAILY.bat"
```

## 4. การตรวจสอบคุณภาพ (ทำอัตโนมัติทุกวัน)

ทุกไฟล์จะคำนวณ `spearman_proxy_vs_tickrule` เฉพาะแท่งที่มี tick > 20:

- ค่าที่ควรได้: **0.65–0.80** (Phase 1 วัดได้ 0.728, การทดสอบจริงในโฟลเดอร์นี้ได้ 0.71–0.78)
- ถ้าค่าใดร่วงต่ำกว่า 0.5 ติดกันหลายวัน → proxy เริ่มใช้ไม่ได้ ต้องเปลี่ยนไปใช้ tick จริงในงานวิจัย

## 5. ข้อจำกัดที่ต้องบอกตรง ๆ (Honest Proxy)

1. **`delta` นับเป็นจำนวน tick ไม่ใช่สัญญา/ล็อต** — ขนาดจึงเล็กกว่า volume delta มาก
   ห้ามนำตัวเลขไปเทียบกับ volume delta ของฟิวเจอร์สหรือ exchange
2. Tick rule จาก mid-price เป็น *aggressor-side estimate* (Lee–Ready แบบง่าย)
   ไม่ใช่ order flow จริง และไม่รู้ว่าเป็น buy/sell limit ที่ถูกกิน
3. MT5 `tick_volume` ของ Exness เป็นจำนวน tick ของฟีดโบรกเกอร์ ไม่ใช่ปริมาณซื้อขายจริง
4. ช่วงที่เทอร์มินัลปิด/เน็ตหลุดจะไม่มี tick — ระบบบันทึก `no_data` ไม่เดาข้อมูล
5. วันหยุด/ศุกร์ปิดเร็ว จำนวนแท่งจะน้อยกว่าปกติ (เช่น 240 แท่งแทน 276) เป็นเรื่องปกติ

## 6. วิธีต่อยอดในงานวิจัยรอบถัดไป

1. โหลดไฟล์รายวัน → `pd.concat` → ได้ตาราง `delta` จริงต่อแท่ง
2. join กับ first-touch records ด้วย `bar_server_epoch` (หรือ `time_utc`)
3. คำนวณ `Δ SURGE` / `Δ FLIP2` / `ABSORB` ด้วยสูตรเดียวกับ `hub/core.py`
   แต่ใช้ `delta_ratio` จาก tick จริงแทน proxy → วัดว่า lift ของ Batch 2 เปลี่ยนไปหรือไม่
4. รายงานเทียบคู่ (proxy vs tick) พร้อม CI — ถ้าต่างกันไม่เกิน ±3 pp จึงสรุปว่า proxy ใช้ได้ต่อ
