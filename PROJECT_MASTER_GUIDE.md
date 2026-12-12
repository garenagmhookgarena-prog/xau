# XAUUSD AI Suite — Master Guide & AI Handover Blueprint (Updated 2026-12-10)

> **Changelog / สถานะล่าสุด:** ดู [`PROJECT_STATUS.md`](./PROJECT_STATUS.md) — ไฟล์นั้นอัปเดตถี่กว่าไฟล์นี้
> **ถ้า 2 ไฟล์ขัดกัน:** ให้ยึด `PROJECT_STATUS.md` + ผลรันจริงในเครื่อง ไม่ใช่ไฟล์นี้

> **Primary Project Root**: `F:\XAUUSD_AI_Suite\`  
> **Historical OHLCV Dataset**: `C:\ข้อมูลแท่ง\` (`XAUUSD_M5.csv` 1,402,971 bars, `XAUUSD_M15.csv`, `H1`, `H4`, `D1`, `M1`)  
> **Live App URL**: `http://127.0.0.1:8765` (`standalone_app.py --port 8765 --interval 60 --llm-model xauusd-zone-llm`)  
> **Unit Test Baseline**: `73/73` tests passing — 16 ไฟล์ (`F:\XAUUSD_AI_Suite\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`)

ไฟล์นี้คือ **คัมภีร์กลางสำหรับส่งมอบงานให้ AI ตัวถัดไป** (Claude Code, Cursor, Codex, DeepSeek, Windsurf, หรือ Antigravity เซสชันใหม่) อ่านไฟล์นี้จบสามารถทำงานต่อได้ทันทีโดยไม่ทำระบบเดิมพังและไม่หลงไปวิจัยซ้ำสิ่งที่พิสูจน์แล้วว่าไม่เวิร์ก

---

## 1. โครงสร้างโฟลเดอร์ (`F:\XAUUSD_AI_Suite\`)

| โฟลเดอร์ / ไฟล์ | หน้าที่ |
|---|---|
| `F:\XAUUSD_AI_Suite\app\` | โค้ดแอปพลิเคชันหลัก (`standalone_app.py`, `footprint_dashboard.py`, `analyzer.py`, `data_loader.py`) |
| `F:\XAUUSD_AI_Suite\app\engines\` | Engine คำนวณทั้งหมด (`wyckoff_signals.py`, `neural_scorer.py`, `zone_scoring.py`, `ict_master_overlays.py`, `ict_smc.py`, `intermarket_dxy.py`, `oi_analyzer.py`, `footprint.py`, `mt5_trader.py`, `llm_analyst.py`, `market_structure.py` ฯลฯ) |
| `F:\XAUUSD_AI_Suite\app\models\` | โมเดลที่เทรนแล้ว: `zone_ts_nn_csv_m5.pt`, `zone_ts_nn_csv_m15.pt`, `zone_ts_nn_csv_m30.pt` (`ZoneTimeSeriesNet`), `hgb_bounce_2atr_m5/m15.joblib`, `adaptive_zone_weights.json`, `xauusd-zone-llm-q8_0.gguf` |
| `F:\XAUUSD_AI_Suite\app\indicators\` | อินดิเคเตอร์ Pine Script v5 สำหรับ TradingView (`SQZMOM_MACDL_Tuned.pine`, `MasterWyckoff_XAUUSD.pine`, `RSI_Flip_D_Visualizer.pine`, `AMD_Box_XAUUSD.pine`) |
| `F:\XAUUSD_AI_Suite\app\tests\` | ชุดทดสอบอัตโนมัติ 16 ไฟล์ (`73` test cases — ต้องผ่าน `73/73` ทุกครั้งหลังแก้โค้ด) |
| `F:\XAUUSD_AI_Suite\research_hub\` | ศูนย์วิจัยและแบ็คเทส Causal Out-of-Sample (Phase 1–4, วิจัยข้อมูล 1.4 ล้านแท่ง, Neural Net, EA Backtest) |
| `F:\XAUUSD_AI_Suite\venv\` | Python Virtual Environment หลัก (`PyTorch + CUDA + scikit-learn + joblib + MetaTrader5`) |
| `F:\XAUUSD_AI_Suite\ollama_models\` | โมเดล Ollama (`xauusd-zone-llm` v4) |
| `F:\XAUUSD_AI_Suite\SETUP_AFTER_WINDOWS_REINSTALL.bat` | สคริปต์กู้คืน Environment Variables (`OLLAMA_MODELS`, `HF_HOME`) และ Shortcut |

---

## 2. กฎเหล็กห้ามละเมิด (Non-Negotiable Rules for Any AI)

1. **Strictly Causal / Closed-Bar Only (Zero Look-Ahead)**:
   - ห้ามใช้ข้อมูลอนาคตเด็ดขาด Swing Pivot ต้องรอแท่งขวาปิดครบ (`i = p + swLen`) ก่อนยืนยันเสมอ
2. **Honest Proxy Disclosure**:
   - MT5 CFD ไม่มี Exchange Order Book / Futures OI จริง — Footprint ใช้ `Tick-Rule Proxy` และ Liquidity Wall ใช้ `TICK_VOLUME_PROXY` (ต้องติดป้ายกำกับตรงไปตรงมา)
3. **Preserve Manual Trading & Clean TradingView UI (`footprint_dashboard.py`)**:
   - ห้ามทำระบบเทรดมือพังเด็ดขาด: ปุ่ม `BUY / SELL / BUY LIMIT / SELL LIMIT`, เส้น `Entry / SL / TP` ลากปรับบนกราฟได้, กล่องแรเงาวัดระยะ **Risk (แดง) / Reward (เขียว) + `RR 1:X.X`**, และปุ่มคำนวณ Lot ตาม **Risk %**
   - รักษาความคลีนสไตล์ TradingView Dark (`#131722`, เขียว `#089981`, แดง `#f23645`): อินดิเคเตอร์เสริมและปุ่ม `Signals` บนกราฟต้อง **ปิดเป็นค่าเริ่มต้น (`false`)** ไม่รกกราฟ และห้ามใช้สีเหลืองกับลูกศรซิกเนลบนกราฟ
   - **ห้ามใช้ EMA มากรองตัดสัญญาณสวนเทรนด์** (ผู้ใช้สั่งห้ามชัดเจน — ใช้ `Asym-1` + `HoldMid3` แทน)
4. **Always Verify Before & After Editing**:
   - ทุกครั้งที่แก้โค้ดใน `app\` ต้องรัน `unittest` ให้ผ่านครบ `73/73` และรีสตาร์ท `standalone_app.py` (หากเป็น PowerShell 5.1 บน Windows ห้ามใช้ `&&` ให้ใช้ `;`)
   - มีไฟล์สำรองก่อนเพิ่มตัวกรอง `Asym-1` อยู่ที่ `app\footprint_dashboard.py.bak_pre_asym1`

---

## 3. ฟีเจอร์ปัจจุบันใน `app\` (สถานะล่าสุด)

### A. หน้ากราฟหลัก (`app\footprint_dashboard.py`)
- **ตัวนับเวลาถอยหลังปิดแท่งเทียน (Live Candle Countdown)**: แสดง `MM:SS` / `HH:MM:SS` ใต้ราคาปัจจุบันบนแกนขวา อัปเดตทุก 1 วินาที
- **เลเยอร์แถบบน**: `Heatmap`, `Zones`, `Signals` *(ปิดเป็นค่าเริ่มต้น)*, `Structure`, `VP Lines`, `VP Bars`, `Footprint`, `+/- Spots`, และโหมด `Backtest / Replay`
- **ตัวกรองระดับซิกเนล + Hover Tooltip** (ใน `+ Indicators` → `Signals (เลือกระดับ)`):
  - ติ๊กเปิด/ปิดแยกได้ทุกระดับ: `A+ (SNIPER)`, `A (MASTER_WK)`, `B (WATCH)`, `เฉพาะบนโซน`
  - มีปุ่มเปิด/ปิด **`Asym-1: สวนเทรนด์ต้องมี HoldMid3`** (ฝั่งตามเทรนด์ 20 แท่งปล่อยผ่าน 100%, ฝั่งสวนเทรนด์ต้องยืนครึ่งโซน 3 แท่ง)
  - **Hover Tooltip**: ชี้เมาส์ที่ลูกศร `▲ / ▼` เพื่อดูระดับ (`A+`/`A`), ชื่อสัญญาณ, `Tags`, และ `SL / TP1 / TP2`
- **Liquidity Wall Lines (2 ฝั่ง)**: วาดเส้นแนวนอนสีม่วง (`#a855f7`) ทั้งฝั่งบนและล่าง ปรับสี ความหนา รูปแบบเส้น (`ประ/ทึบ/จุด`) และเลือก TF (`M5/M15/H1/H4`) ได้ใน `+ Indicators`
- **ICT Master Suite & Research Overlays**: `PDH/PDL`, `PWH/PWL`, `Day/08:30/09:30 Opens`, `ADR`, `OTE`, `Wyckoff Cycle`, `FVG`, `IFVG`, `OB/iOB`, และตัวเลือก `Post-Sweep Squeeze Box`, `Midpoint Hold (3/3)`, `London Fix & Stall Guard`, `No-Trade Danger Filter`
- **หน้าต่างล่าง 3 โหมด (Sub-Pane Switcher)**:
  1. **`Delta`**: Delta Histogram / CVD / Volume
  2. **`MACD Leader`**: **Squeeze-Coupled MACD Leader `(8, 21, 5)`** + แท่ง `SQZMOM Histogram` + เส้น `Coupled Signal` สีส้ม + จุดบีบตัวบนเส้น `0` (**จุดสีฟ้าไซอัน `#22d3ee` = `SQZ ON`**, จุดเทาจาง = `SQZ OFF`, `KC=14` อัตโนมัติบน M15 / `20` บน M5)
  3. **`WT Pro`**: **Wave Trend Pro + Squeeze** (Non-Repainting) พร้อมตั้งค่าละเอียดทุกพารามิเตอร์ และติ๊กเปิด/ปิด + ปรับความยาว/สี/ความหนา/รูปแบบเส้นของ **`EMA 1–4` แยกอิสระทีละเส้น**, `Wave 1/2`, `S/R`, `Divergence`, `BOS/CHoCH`, `ATR SL/TP1/TP2`, `Dashboard`, และจุด `Squeeze`
- **Market Structure (MSS) + แจ้งเตือน Windows**: engine emit ค่า `ev_type="MSS"` ครบทุกจุดกลับโครงสร้าง (**ไม่ emit `CHoCH` แล้ว** — ดู `engines/market_structure.py` บรรทัด 159/196) และยิงแจ้งเตือนเดสก์ท็อปผ่าน Windows ได้ทั้งจาก `footprint_dashboard.py` และ `standalone_app.py`
- **Bar Replay (ใช้งานได้สมบูรณ์)**: แก้แถบ `#ohlcHud` / `#tvQuickTrade` ที่เคยทับปุ่ม Replay, หักความสูง `#replayBar` ใน `resizeCanvases()`, แก้ Pan/Zoom ให้ใช้ `getCandles().length`; ปุ่ม `✂ เลือกจุดตัดกราฟ`, `+5`, `↺ รีเซ็ตพอร์ต`, ปรับความเร็วสด; คีย์ลัด `Space` = เล่น/หยุด, `←` / `→` = ทีละแท่ง
- **บล็อกเช็กไส้ในกรอบสะสม (`📦 บล็อกเช็กกวาด/พัง` + `🎯 ลากเช็กกรอบ`)**: แสดง**เฉพาะ 1 บล็อกล่าสุด** (ลบบล็อกเก่าอัตโนมัติ) พร้อมเส้น `POC` ข้างใน และป้ายฟันธงภาษาไทย `กรอบสะสม` / `กวาดหลอกล่าง · SPRING` / `กวาดหลอกบน · UTAD` / `กำลังแหย่...` / `พังจริง/ย้ายฐานขึ้น-ลง`; โทนสีกล่อง/เส้นขอบ/ป้ายคำอ่านซอฟโปร่งใสไม่รกกราฟ และมี guard กัน `ConnectionAbortedError` ตอนรีเฟรชหน้าเว็บ

### B. Signal & AI Scoring Engines (`app\engines\`)
- **`wyckoff_signals.py`**: ประเมินสัญญาณบนโซนและประวัติกราฟ (`Master Wyckoff`: `Spring/UTAD | RSI Div | NoSupply | Absorption` + `RSI(14) Flip <= 3 bars` หรือ `WK_LPS/LPSY`, `SWEEP_ACCUM_BRK`, `SQUEEZE_EXPLODE`) แบ่งระดับ `A+ (SNIPER)`, `A (MASTER_WK)`, `B (WATCH)`
- **`neural_scorer.py`**: โหลด PyTorch `ZoneTimeSeriesNet` (`zone_ts_nn_csv_m5.pt` / `m15.pt`) ให้คะแนนความน่าจะเป็น `nn_prob_bounce` และ `nn_prob_trend4`
- **`zone_scoring.py`**: รวมคะแนน Adaptive Zone Weights + Wyckoff Adjustments + Negative Filters (`TL_SWEPT`, `CASCADE_2+`, `APPROACH_COMPRESSION`, `TIME_DECAY_STALL`, `LONDON_FIX_15_16`, `M15_HIGH_VOL`)
- **`llm_analyst.py`**: เชื่อมต่อโมเดล Ollama `xauusd-zone-llm` (v4) พร้อม `_resolve_ollama_model()` สลับไปใช้ tag `:latest` อัตโนมัติ (กัน `HTTP Error 404`)
- **`train_m30_nn.py`** (ที่ `app\`): สคริปต์เทรน `zone_ts_nn_csv_m30.pt` สำหรับงานวิจัย Wyckoff 2.0 `80% Rule` บน M30

---

## 4. สรุปผลวิจัยสำคัญ (สิ่งที่เวิร์ก vs สิ่งที่พับเก็บแล้ว — ห้ามทำซ้ำ)

### สิ่งที่พิสูจน์แล้วว่าเวิร์กจริง (Verified Winners บนข้อมูล 320,000–1,400,000 แท่ง)
1. **โซน + `Master Wyckoff` (`Spring/UTAD + RSI Flip`)**: อัตราเด้ง `2×ATR` นิ่งที่ **`71.3%–71.8%`** ข้ามทุกยุคสมัย (เทียบกับโซนเปล่าๆ ที่เด้งแค่ `36.3%–37.4%`)
2. **`HoldMid3` (ยืนเหนือ/ใต้ครึ่งโซน 3 แท่ง)** & **ตัวกรองแยกฝั่ง `Asym-1`**:
   - การใช้ตัวกรองเหมาเข่ง (เช่น `BOS Aligned` หรือ `EMA20 vs EMA50`) ผิดพลาดเพราะไปตัดไม้ TP ทิ้งถึง `2,719` ไม้
   - **`Asym-1` (ตามเทรนด์ปล่อยผ่าน 100% + สวนเทรนด์ต้องมี `HoldMid3`)** ดันอัตราเด้งขึ้นเป็น **`79.0%`** โดย **`CutWithTrendTP = 0`** และตัดไม้ SL กลางทางสวนเทรนด์ออกได้ `573` ไม้
3. **`Squeeze-Coupled MACD Leader (8, 21, 5)`**:
   - ถ้ายิงเดี่ยวๆ บนกราฟเปล่าไม่รอโซนจะขาดทุน แต่เมื่อใช้คู่กับโซน + `HoldMid3` ได้อัตราเด้ง **`72%–78.7%`** (และ `Cross 0 + SQZ(KC=14)` บน M15 ได้สูงถึง `87.5%`)
   - การเอา `BB_Width / KC_Width` มาคูณถ่วงน้ำหนักเข้ากับ `MACDL` ช่วยกดเส้นให้แบนลงช่วง `SQZ ON` และดีดออกช่วง `SQZ Release`
4. **EA Backtest พอร์ต `$1,000` (หักสเปรด+ค่าคอม `$0.30/oz` จริง, `Risk 1%`, `RR 1:3`)**:
   - **M15 ชนะ M5 ขาดลอย** เพราะ M5 โดนสเปรด `$0.30` กินสัดส่วนกำไรหนัก
   - การใส่ **`ZoneTimeSeriesNet` (`NN >= 0.55`)** ช่วยเพิ่มกำไรและลด Drawdown ได้จริงทั้งคู่:
     - `M5`: ไม่ใช้ NN `+4.8%` (DD `25.9%`) → **ใช้ NN `+8.6%` (DD `20.8%`)**
     - `M15`: ไม่ใช้ NN `+21.1%` (DD `17.3%`) → **ใช้ NN `+26.0%` (`$1,260.39`, DD `14.9%`)**

### สิ่งที่ทดสอบแล้วไม่เวิร์ก / พับเก็บแล้ว (Shelved — Do NOT Re-implement)
- **Auto Chart Patterns เดี่ยวๆ (`H&S`, `Triangle`, `Wedge`, `Flag`, `Double Top/Bottom`, `Elliott Wave`)**: ทดสอบ Causal Breakout OOS แล้ว `WR 35%–48%`, `PF ~0.73–1.09` (พับเก็บ ไม่ใส่ในแอป)
- **M5 AMD Box เพียวๆ แบบตีกรอบสี่เหลี่ยมโดยไม่ยึดโซน**: แม้ `Tight Box (<=2.0 ATR) + MultiTouch + Squeeze` จะโดนกวาด `41%–42%` (และคู่ `FVG` จะช่วยดัน RR ขึ้นเล็กน้อย) แต่พอนำไปวาดยิงสัญญาณบน M5 เพียวๆ ความแม่นยำอยู่แค่ `~42%–45%` โดนหลอกบ่อย (พับเก็บ)
- **การบล็อกสวนเทรนด์ด้วย `EMA20 vs EMA50`**: ผู้ใช้สั่งชัดเจนว่า **ห้ามใช้ EMA มากรองตัดสัญญาณ**

---

## 5. คำสั่งสำคัญสำหรับรันและทดสอบระบบ

> **หมายเหตุสำหรับ AI**: บน Windows PowerShell 5.1 ห้ามเชื่อมคำสั่งด้วย `&&` ให้ใช้ `;` แทน

```powershell
# 1. รัน Unit Tests ทั้งหมด (ต้องได้ Ran 73 tests ... OK)
Set-Location F:\XAUUSD_AI_Suite\app; F:\XAUUSD_AI_Suite\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"

# 2. รันเซิร์ฟเวอร์แอปหลัก (http://127.0.0.1:8765)
Set-Location F:\XAUUSD_AI_Suite\app; F:\XAUUSD_AI_Suite\venv\Scripts\python.exe standalone_app.py --port 8765 --interval 60 --llm-model xauusd-zone-llm

# 3. รันชุดวิจัยข้อมูล 1.4 ล้านแท่ง (C:\ข้อมูลแท่ง\XAUUSD_M5.csv)
F:\XAUUSD_AI_Suite\research_hub\RUN_MILLION_BAR_RESEARCH.bat

# 4. รันทดสอบ EA พอร์ต $1,000 (Neural Network + Master Wyckoff + Asym-1)
F:\XAUUSD_AI_Suite\research_hub\RUN_NN_EA_TEST.bat
```
