# XAUUSD_AI_Suite — สถานะงานปัจจุบัน & บันทึกผลการวิจัย (Drive F Backup)

> **อัปเดตล่าสุด:** 2026-12-12 16:18 (+07:00)  
> **โปรเจกต์:** `F:\XAUUSD_AI_Suite\app`  
> **เซิร์ฟเวอร์ Dashboard:** `http://127.0.0.1:8765` (`standalone_app.py`)  
> **Local LLM (Ollama):** `xauusd-zone-llm:latest`  
> **UI Mockups (Drive F):** `F:\XAUUSD_AI_Suite\docs\ui_mockups\ui_mockup_1..3*.png`  
> **Git Repo:** `F:\XAUUSD_AI_Suite\.git` + `.gitignore` (Baseline commit 62/62 OK)

---

## 1. สิ่งที่แก้ไขและทำเสร็จแล้ว (Verified)
- **อัปเกรดระบบ H4 SIG + POC ภายในแท่ง + เด้ง 2 หน้าจอ + แจ้งเตือน Email / iCloud Mail:**
  - อัปเกรด `_compute_active_tf_sig` ใน `app/footprint_dashboard.py` ให้คำนวณ **Internal POC** (`ใต้แท่ง BASE 0-35%` / `ปลายแท่ง TIP 65-100% รอกวาด` / `กลางแท่ง MID 35-65%`), จุดคาดการณ์รีเทส **High–Low Range (`50%`, `60%–61.8%`, `80%`)**, แผน **SL / TP1 (1:1.5 Partial 50%+BE) / TP2 (1:2.0 + Trail H4)**, การยืนยัน **H6/H8/D1**, และตัด `PAT3-2` อ่อนออกจาก H4
  - สร้างหน้าต่างแจ้งรายละเอียดพร้อมเสียง **Window 1 (`/sig_alert`)** (`app/engines/sig_alert_page.py`) เด้งคู่อัตโนมัติกับหน้าจอกราฟปกติเมื่อเกิด H4 SIG ใหม่ + ปุ่ม `📢 หน้าต่าง SIG` บน Toolbar
  - สร้างโมดูล **`app/engines/email_notifier.py`** ส่งแจ้งเตือนอัตโนมัติผ่าน **iCloud Mail (`smtp.mail.me.com:587`) / Gmail / Custom SMTP** พร้อมฟอร์มตั้งค่าและปุ่มทดสอบส่งอีเมลใน `/sig_alert`
  - สร้างโมดูล **`app/engines/maepla_frames.py`** + ปุ่ม **`📏 กรอบวัน+ปลายไส้`** วาดกรอบวัน `07:00 ±$5`, เส้นประ `ATH`, กรอบปลายไส้สัมผัสหลายจุด + วงกลมส้ม, จุดเช็ค `H1`, แนวรับ–ต้านย่อย `H1 (7-14 จุด)`, เส้น `0/5` ภายในกรอบ H4 SIG, และช่องปรับสีกรอบ SIG/เส้น `0/5` เองได้สดๆ (จำค่าใน `localStorage`)
  - สร้างเอนจินวงจรกราฟ 8 สถานะ **`app/engines/chart_cycle.py`** (`D1` + `H4`: `SW / BREAKOUT / RUN_EARLY / RUN_MID / EXHAUSTED / REST_CONT / REST_DOJI / REST_REV`) + อัปเกรด H4/D1 SIG เป็นสูตร `Class A ≥ 50%` + วัด TP1/TP2 จาก **ปลายไส้หลังซิก (`anchor_price`)** + ชี้เป้า **`⭐ เส้น 0/5 หลัก`** ด้วยความหนาแน่นปลายไส้ซ้ายมือ (`D1×4 + H1×1`) + ตัวจับ **M5/M15 Frame Brake** แจ้งเตือนครบ 4 ช่องทาง
  - บันทึกคู่มือสูตรวิจัยไว้ที่ `docs/h4_sig_filter_playbook.md` และ `docs/maepla-greenpen-research/CHART_CYCLE_STATE_MACHINE.md`
- **Market Structure (`MSS`) & แจ้งเตือน Windows:**
  - แก้ `engines/market_structure.py` ให้ emit `MSS` ครบทุกจุดกลับโครงสร้าง (ตัด `CHoCH` ออก) และแก้ `footprint_dashboard.py` + `standalone_app.py` ให้เด้งแจ้งเตือน MSS ผ่าน Windows ได้ (ผ่าน 62 unit tests)
- **แก้ `HTTP Error 404` ปุ่มถาม AI:**
  - เพิ่ม `_resolve_ollama_model()` ใน `engines/llm_analyst.py` ให้สลับไปใช้ `xauusd-zone-llm:latest` อัตโนมัติ และแก้ค่า default ใน `standalone_app.py`, `analyzer.py`, `footprint_dashboard.py`
- **แก้ Bar Replay ให้ใช้งานได้สมบูรณ์ (`footprint_dashboard.py`):**
  - แก้แถบ `#ohlcHud` / `#tvQuickTrade` ที่เคยทับปุ่ม Replay, หักความสูง `#replayBar` ใน `resizeCanvases()`, แก้ Pan/Zoom ให้ใช้ `getCandles().length`
  - เพิ่มปุ่ม `✂ เลือกจุดตัดกราฟ`, `+5`, `↺ รีเซ็ตพอร์ต`, ปรับความเร็วสด, และคีย์ลัด (`Space` เล่น/หยุด, `←`/`→` ทีละแท่ง)
- **เพิ่มบล็อกเช็กไส้ในกรอบสะสม (`📦 บล็อกเช็กกวาด/พัง` + `🎯 ลากเช็กกรอบ`):**
  - แสดงเฉพาะ **1 บล็อกล่าสุด** (ลบบล็อกเก่าอัตโนมัติ) พร้อมเส้น `POC` ข้างใน และป้ายฟันธงภาษาไทย: `กรอบสะสม`, `กวาดหลอกล่าง · SPRING`, `กวาดหลอกบน · UTAD`, `กำลังแหย่...`, `พังจริง/ย้ายฐานขึ้น-ลง`
  - ปรับโทนสีกล่อง เส้นขอบ และป้ายคำอ่านให้ซอฟต์โปร่งใส สบายตา ไม่รกกราฟ และเพิ่ม guard กัน `ConnectionAbortedError` ตอนรีเฟรชหน้าเว็บ

---

## 2. สรุปผลการวิจัย & Backtest (Strictly Causal บนข้อมูล `XAUUSD`)
| แนวคิด / สูตรที่ทดสอบ | Timeframe | ความถี่ | ผลลัพธ์จริง | ข้อสรุป |
| :--- | :---: | :---: | :--- | :--- |
| **Wyckoff 2.0 `80% Rule` (วัน Balanced)** | `M30` (79 วัน) | 11 (~4/เดือน) | TP1(`VPOC`) **81.8%**, TP2 **63.6%**, MedMFE **3.31R**, AvgR **+1.31R** | เวิร์กจริง (เหมาะเสริมช่วงตลาดพักตัว) |
| **`M5 True MSS` (`H1 Aligned + 2-Move 50%`)** | `M5` (15 วัน) | 42 (~2.8/วัน) | WR@1:1.5 **52.4%** (**+0.33R**), WR@1:2 **38.1%**, MedMFE **1.59R** | เวิร์กจริง (ห้ามไล่แท่ง Displacement) |
| **`SOT` & `Weis Wave` (Tick Volume)** | `M5–H1` (427–473 โซน) | — | แทบไม่เพิ่ม Winrate เทียบ Baseline | ไม่คุ้มใส่ระบบ (MT5 CFD ไม่มี Real Volume) |
| **`VP Sweep -> MSS + Delta+`** | `M5/M15/M30` | — | ติดลบทุก TF (`-0.02R` ถึง `-0.21R`, MedMFE `0.72R`) | รอ `MSS` ในกรอบช้าไป จนชน `VPOC` |
| **บล็อกเช็กกวาด/พัง (`SPRING/UTAD` + `H1` + `Delta`)** | `M5` (14 วัน) | 27 (~1.9/วัน) | ถึง `POC` **74.1%**, WR@1:1.5 **48.1%–51.4%** (**+0.20R ถึง +0.28R**) | เวิร์กจริงบน `M5` |
| **บล็อกเช็กกวาด/พัง (`SPRING/UTAD` + `H1` + `Delta`)** | `M15` (41 วัน) | 30 (~0.7/วัน) | ถึง `POC` **70.0%**, WR@1:1.5 **60.0%–60.5%** (**+0.50R ถึง +0.51R**), MedMFE **1.92R** | คมที่สุดบน `M15` |
| **เทรด `M1` ล้วน (`XAUUSDm`)** | `M1` (4 วัน) | 79 (~20/วัน) | WR@1:1.5 **25.8%–29.1%** (**-0.25R ถึง -0.29R**) | ไม่ไหว — Spread `$1.99` เกือบเท่า M1 ATR (`$2.27`) |

---

## 3. งานที่ค้าง / รอตัดสินใจ
1. **เลือกดีไซน์หน้าต่าง UI ใหม่ (ทำภาพตัวอย่างไว้แล้ว 3 แบบ):**
   - แบบที่ 1: Cyber Glass (Floating Dock + แผงขวา 3 แท็บ)
   - แบบที่ 2: Gold Institutional Desk (แถบบน 2 ชั้น + โทนดำ-ทอง)
   - แบบที่ 3: Minimal Sniper Studio (ย้ายแผงยิงออเดอร์ลงแถบล่าง)
2. **วิจัย `M1` (ถ้าจะทำต่อในอนาคต):** ใช้ Local Python/ML (`PyTorch` / `neural_scorer.py`) เทียบต้นทุน Spread `$1.99` กับ Raw Spread `$0.25` โดยใช้ M1 เฉพาะจุดลั่นไกบนโซน M15/H1

---

## 4. บันทึกการเปลี่ยนแปลง (Changelog)
- **2026-12-10 18:17:** สร้าง [tools/docs_check.py](file:///F:/XAUUSD_AI_Suite/tools/docs_check.py) ตรวจซิงค์จำนวน test/ไฟล์/เอกสารอัตโนมัติ (แก้ต้นเหตุเอกสารตามโค้ดไม่ทัน) และทำ Git baseline commit `21f8b8b`
- **2026-12-10 17:48:** สร้างไฟล์แบ็คอัปสถานะงาน `F:\XAUUSD_AI_Suite\PROJECT_STATUS.md` เป็นจุดบันทึกหลัก และจะอัปเดตทุกครั้งที่มีการแก้ไขโค้ดหรือสรุปผลการคุย/วิจัย
- **2026-12-10 18:22 (+07:00):** อุดช่องโหว่ `tools\docs_check.py` ครบ 3 จุด (จับรูปแบบ `15 ไฟล์ (62 test cases...)`, จับ ratio สลับเลขเช่น `62/54`, และเพิ่มการตรวจไฟล์โมเดลหลัก 6 ไฟล์บนดิสก์) พร้อม commit `PROJECT_STATUS.md` ให้ working tree สะอาด 100%
- **2026-12-10 18:37 (+07:00):** แก้ `tools\docs_check.py` ให้ warn แทน block บนเครื่องที่ clone ใหม่ (ยังไม่มีไฟล์โมเดล `.pt`/`.joblib` ที่ถูก gitignore) และเพิ่ม `git config core.hooksPath tools/hooks` ใน `SETUP_AFTER_WINDOWS_REINSTALL.bat`
- **2026-12-10 20:47 (+07:00):** รัน Causal Backtest ระบบแม่ปลาปากกาเขียว (`tools\backtest_maepla_h4.py`) บน `XAUUSDm` H4 3,000 แท่ง (OOS ตั้งแต่ 2026-05-21, Worst-case SL-first + Spread จริง): กฎ Fixed SL=\$3/TP=\$15 พัง (`WR=7.0%`, `-0.666R`) แต่โครงสร้าง `H4 SIG + CountBar + รอรีเทส + SL หลังไส้` บวกทั้ง ALL และ OOS (`RR 1:2` Std \$1.99: `+0.135R`, PF `1.22`, OOS `+0.066R`; `RR 1:3`: `+0.152R`, OOS `+0.070R`)
- **2026-12-10 20:52 (+07:00):** รัน Causal MTF Backtest (`tools\backtest_h4_m5_mtf.py`) สูตร `H4 SIG + CountBar → รอรีเทสกรอบ H4 → เข้าด้วย M5 Trigger (Engulfing/MSS)` บน `XAUUSDm` M5 5,000 แท่ง (2026-11-16 ถึง 2026-12-10, Spread \$1.99): `M5 Swing-SL RR 1:2` ได้ `WR=53.3%`, `+0.600R`, `PF=2.29` (`N=15`, OOS `+0.200R`); `H4 Wick-SL RR 1:3` ได้ `WR=64.3%`, `+0.771R`, `PF=3.88` (`N=14`, OOS `+0.169R`) — หมายเหตุ: N ยังน้อย (24 วัน) ควรเทสเพิ่มบน CSV ยาว
- **2026-12-10 21:03 (+07:00):** เพิ่มปุ่ม `🧭 H4 SIG` + วาดกรอบ **H4 SIG + แท่งนับ (Active)** อัตโนมัติบนกราฟใน `app\footprint_dashboard.py` (พร้อมเส้นแนวพังกรอบ `post_wick` และป้าย `🧭 H4 BUY/SELL SIG · รอรีเทสเข้า M5`)
- **2026-12-10 21:09 (+07:00):** อัปเกรด `app\footprint_dashboard.py`: (1) รองรับ SIG ครบทั้ง **5 รูปแบบ** (`BOS`, `ENGULFING`, `PIERCING`, `PINBAR`, `STAR`), (2) แยกปุ่มเปิด/ปิด **`🧭 H4 SIG`** และ **`🏛️ D1 SIG`** อิสระ, (3) ลดความรกของ Zones/OB ให้แสดงเฉพาะ **2 DEMAND + 2 SUPPLY** ที่สำคัญและใกล้ราคาสุด
- **2026-12-10 21:12 (+07:00):** แก้บั๊ก `NameError: name 'time' is not defined` ใน `_compute_active_tf_sig` (เพิ่ม `import time`) และย้อนกลับการกรอง Zones/OB ใน `app\footprint_dashboard.py` ให้แสดงเหมือนเดิมตามคำสั่งผู้ใช้
- **2026-12-10 21:18 (+07:00):** เปลี่ยนเงื่อนไข `H4 SIG` / `D1 SIG` ใน `app\footprint_dashboard.py` เป็นสูตร **`PAT1 / PAT2 / PAT3`** + สถานะแท่งนับ **`⏳ POTENTIAL` / `✅ CONFIRMED`** ตาม `02_RULE_DATABASE.md` (ใช้เฉพาะแท่งปิดแล้วเท่านั้น)
- **2026-12-10 21:20 (+07:00):** อัปเดตตัวตรวจ H4/D1 SIG ใน `app\footprint_dashboard.py` ให้ตรงตามแผนภาพต้นฉบับครบทั้ง **5 รูปแบบ** (`PAT1`, `PAT2`, `PAT3-1`, `PAT3-2`, `PAT3-3`) + แท่งนับถัดไป (`POTENTIAL` / `CONFIRMED`)
- **2026-12-10 21:24 (+07:00):** ตัด `PAT1` ออกจากตัวตรวจ H4/D1 SIG ใน `app\footprint_dashboard.py` ตามผล Backtest (เหลือเฉพาะ `PAT2`, `PAT3-1`, `PAT3-2`, `PAT3-3` ที่ดันแนวโน้มจริง ~57–61%)
- **2026-12-10 21:25 (+07:00):** ลบฟิล์มสีแดงแนวตั้ง (`stallGuard` background film) ออกจากหน้ากราฟใน `app\footprint_dashboard.py` ตามคำสั่งผู้ใช้
- **2026-12-10 21:30 (+07:00):** เพิ่มแจ้งเตือนผ่าน Windows อัตโนมัติ (`notify_windows_async`) ใน `app\footprint_dashboard.py` เมื่อเกิด **H4 SIG** หรือ **D1 SIG** ใหม่ (`POTENTIAL` / `CONFIRMED`) พร้อมบอกกรอบราคาและแนวพังกรอบ (กันแจ้งเตือนซ้ำตอนเปิดแอปครั้งแรก)
- **2026-12-10 21:55 (+07:00):** ปรับ `app\footprint_dashboard.py` ให้ตีโซนและแจ้งเตือนเฉพาะ **H4/D1 SIG ที่ปิดจบและผ่านแท่งนับ (`CONFIRMED`) แล้วเท่านั้น** (ตัด `POTENTIAL` ออก และเริ่มตีกรอบจากแท่ง SIG นั้นตรงๆ)
- **2026-12-10 22:07 (+07:00):** ปรับโทนสีโซน `🧭 H4 SIG` (ฟ้า Cyan สำหรับ BUY / ส้ม Amber สำหรับ SELL) และ `🏛️ D1 SIG` (ม่วง Violet / ชมพู Rose) ใน `app\footprint_dashboard.py` ให้แยกชัดจากโซนเขียว-แดงเดิมและสบายตาขึ้น
- **2026-12-10 22:18 (+07:00):** เพิ่มแจ้งเตือน **Sniper Entry (`🎯 SNIPER BUY/SELL: H4 SIG + M5 MSS/Engulfing`)** ใน `app\footprint_dashboard.py` เมื่อราคาย่อเข้ากรอบ H4 SIG ที่ยืนยันแล้ว + แท่ง M5 ปิดเป็น MSS/Engulfing ทิศเดียวกัน พร้อมคำนวณราคาเข้า, SL หลังสวิง M5, และ TP (1:2) ให้ในป๊อปอัป Windows ทันที
- **2026-12-11 09:41 (+07:00):** เร่งความเร็วการเปลี่ยน Timeframe ใน `app\footprint_dashboard.py`: ส่ง `fp=0` / `heat=0` เมื่อปิดเลเยอร์ Footprint/Heatmap (โหลดเฉพาะตอนกดเปิด) + เพิ่ม `_CHART_CACHE` 10 วินาทีต่อ TF ให้สลับ M5 ↔ H4 ↔ M15 ได้ทันที
- **2026-12-11 10:00 (+07:00):** เพิ่มกฎหมดอายุโซน SIG ใน `app\footprint_dashboard.py`: ถ้าราคาวิ่งออกจากโซน SIG เกิน **\$30** จะเปลี่ยนสถานะเป็น `EXPIRED` และลบกรอบออกจากกราฟอัตโนมัติเพื่อรอ SIG ใหม่
- **2026-12-11 10:47 (+07:00):** เพิ่มปุ่ม **`⚡ S1 Reject`** + `/api/s1_reject` + ป้ายไฟสถานะมุมขวาบน + แจ้งเตือน Windows ใน `app\footprint_dashboard.py` และปรับ Heatmap ใน `app\engines\chart_data.py` ให้ใช้ข้อมูล **`M30` ขึ้นไป** ตอนเปิดดูกราฟ `M1/M5/M15` (พร้อมข้ามการดึง Tick Footprint 100% เมื่อ `fp_bars <= 0`)
- **2026-12-11 10:50 (+07:00):** แก้ Heatmap ใน `app\engines\chart_data.py` ให้กรองแถบโซนใน Heatmap เหลือเฉพาะ **`M30, H1, H4, D1`** (ตัดแถบ M5/M15 ออก) พร้อมให้ดัชนีแท่งเทียนตรงกับกราฟ M5 100%
- **2026-12-11 10:55 (+07:00):** คำนวณ Heatmap บนแท่ง **M30 จริง** แล้ว map ตามเวลา (`searchsorted`) ลงบนแท่ง `M1/M5/M15` ใน `app\engines\chart_data.py` เพื่อให้ Heatmap บน M5 สะอาดและตรงกับ M30 100%
- **2026-12-11 10:57 (+07:00):** แก้ `heat_bands` ใน `app\engines\chart_data.py` ให้ map `start_idx` จากแท่ง M30 ลงบนแท่ง M5 ให้ตรงเวลา + จำกัดแสดงเฉพาะ **4 แถบ M30 ที่หนาสุด** (แก้ปัญหาแถบสีฟ้าพาดเต็มจอ)
- **2026-12-11 11:02 (+07:00):** แก้ path `zones_output.json` ใน `_check_s1_reject` ให้ใช้ `OUTPUT_DIR` เดียวกับ `chart_data.py` และแสดงป้าย `⚡ S1 Reject: กำลังเฝ้า N โซน...` ตอนเปิดใช้งานเพื่อให้เห็นสถานะสดตลอด
- **2026-12-11 11:04 (+07:00):** เพิ่ม `_compute_h4_sig_history` (`h4_sig_list`) ใน `app\footprint_dashboard.py` ให้ **กรอบ H4 SIG ขึ้นตามเวลาจริงในโหมด Bar Replay / Backtest** (โผล่ตอนแท่งนับปิด และหายอัตโนมัติเมื่อพังหรือวิ่งเกิน \$30 แบบไม่โกงอนาคต)
- **2026-12-11 11:14 (+07:00):** อัปเกรด `⚡ S1 Reject` ใน `app\footprint_dashboard.py` เป็น **Mini-Board `⚡ S1 MSS MONITOR`** มุมขวาบนของกราฟ แสดงสถานะโซนสด (อยู่ในโซน / ระยะห่างโซนใกล้สุด), `S1 MSS` ล่าสุด (`▲ Bullish` / `▼ Bearish`), และ `% Buy Tick` สดทุก 2 วินาที
- **2026-12-11 11:51 (+07:00):** ปรับ `_check_s1_reject` ใน `app\footprint_dashboard.py` จากแท่ง 1 วิ เป็น **15 วิ (`S15`) + ย้อนหลัง 6 แท่ง (90 วิ) + `body > 0.65 ATR`** เพื่อลดความไวเกินไปและตัดสัญญาณกระดิกมั่ว
- **2026-12-11 15:03 (+07:00):** ปรับ `_compute_active_tf_sig` และ `_compute_h4_sig_history` ใน `app\footprint_dashboard.py` ให้ **ตีโซนทันทีที่แท่ง SIG ปิดจบ** (ไม่ต้องรอแท่งนับปิดอีก 4 ชั่วโมง)
- **2026-12-11 17:31 (+07:00):** เพิ่มฟีเจอร์ SIG ข้อ 2 และ 3 ใน `app\footprint_dashboard.py`: (2) เตือน **SIG ค้าง/สวนทาง H4 vs D1** (`⚠ สวน D1 SELL (...)` หรือ `🔥 ตรงทาง D1`) และ (3) เช็ก **เกิดที่โซนสำคัญ (`★ที่โซน`) / กรอบเลขลงท้าย `0/5`** บนป้าย H4 SIG
- **2026-12-11 19:58 (+07:00):** เพิ่มแจ้งเตือนผ่าน Windows อัตโนมัติ (`POST /api/utad_spring_alert`) ใน `app\footprint_dashboard.py` เมื่อเกิด **`SPRING / UTAD + MSS`** ตรงทาง พร้อมบอกระดับ `POC` และเป้า `RR 1:1.5–1:2`
- **2026-12-11 20:03 (+07:00):** เพิ่มปุ่มเปิด/ปิด **`🔔 เตือนกล่อง+MSS`** ใน `app\footprint_dashboard.py` และขยายการแจ้งเตือนให้ครอบคลุมทั้ง **`SPRING`, `UTAD`, `BREAK_UP`, `BREAK_DOWN` + `MSS`**
- **2026-12-11 20:04 (+07:00):** แก้บั๊ก `activeBlk.coreStart` เป็น `undefined` ที่ทำให้การวาดแท่งเทียนหยุดกลางคันใน `app\footprint_dashboard.py` (เพิ่ม guard + `try/catch` รอบตัวเช็กแจ้งเตือนกล่อง+MSS)
- **2026-12-11 23:44 (+07:00):** คัดลอกเอกสารวิจัย `maepla-greenpen-research` ทั้ง 7 ไฟล์จาก OneDrive มาเก็บใน `F:\XAUUSD_AI_Suite\docs\maepla-greenpen-research\` เรียบร้อยแล้ว (โปรเจกต์ + โมเดล + เอกสารทั้งหมดอยู่บนไดร์ฟ F ครบ 100%)
- **2026-12-12 10:42 (+07:00):** เปลี่ยนค่าคงที่เหรียญ/จุดใน `app\footprint_dashboard.py` (`gap <= 5.0`, `expiry >= 30.0`, `sl ± 1.5`) เป็น **ATR-Normalized** (`gap <= 0.5*ATR`, `expiry >= 1.2*ATR`, `sl ± 1.5*ATR`) เพื่อรองรับหลายสินทรัพย์ (`XAUUSDm`, `USTECm`, `US500m`, `BTCUSDm`) อัตโนมัติ
- **2026-12-12 10:56 (+07:00):** บันทึกผลวิจัย `intraday_rr2_study` (10 สินทรัพย์ Exness, RR 1:2.0, 0% Overnight Swap, 4,688 เทรด, Strictly Causal): ผู้ชนะที่ผ่าน IS+OOS และต้นทุนต่ำคือ **`USTECm` (M5 Liq Sweep+MSS: OOS `+0.262R` PF `1.46`, จบในวัน `93.3%` / M15 Session BO: OOS `+0.117R`)**, **`XAUUSDm` (M15 HTF Retest+MSS: OOS `+0.112R` PF `1.23`)**, และ **`US500m` (M5 Liq Sweep+MSS: OOS `+0.129R` PF `1.23`)**
- **2026-12-12 11:41 (+07:00):** สร้าง **`[P0] app\engines\be_gated_bot.py`** + **`app\tests\test_be_gated_bot.py`** (11 test cases, รวมทั้งโปรเจกต์ **73/73 OK, 16 ไฟล์**): สถาปัตยกรรม **Per-Asset Dedicated Strategy** (`STRATEGY_REGISTRY` แยกโลจิกเฉพาะตัว: `DE30m` M5 `PREVDAY_ASIA_SWEEP_MSS`, `USOILm` M15 `PREVDAY_ASIA_SWEEP_MSS`, `XAUUSDm` M30 `WYCKOFF80_VPOC`, `EURUSDm` H1 `SWING_SWEEP_PAT2`, `BTCUSDm` M15 `H4_PAT_RETEST_MSS`), ระบบ **BE Gate (`magic=882027`)** + Partial 50% (Auto-Fallback BE-only เมื่อติด `minLot`), บังคับ `DRY_RUN=True`, ห้ามเข้าใหม่หลัง `02:30` น. ไทย, Force Close `03:25–03:30` น. ไทย (0% Swap), Daily Loss Limit `-2.0R` พร้อมผลสแกนครบ 5 หมวด (61 สินทรัพย์) และวิเคราะห์ทุนเริ่มต้น \$300 จริงบน Exness Standard
- **2026-12-12 11:56 (+07:00):** ย้ายโปรแกรมแบ็คเทสแยกเดี่ยวไปไว้บนไดร์ฟ **`D:\MultiAsset_Quant_Backtester\`** (`multi_asset_backtester.py`, `RUN_BACKTEST.bat`, `reports\`) แยกขาดจาก `F:\XAUUSD_AI_Suite` ตามคำสั่งผู้ใช้ (unit test ใน `F:\XAUUSD_AI_Suite` กลับมาที่ **73/73 OK, 16 ไฟล์**)
- **2026-12-12 13:48 (+07:00):** บันทึกรายงานวิเคราะห์เชิงเทคนิค `@CoachjameSB` (Fibo 5 แบบ, โซนลึก `78.6–88.6%`, `MACD Divergence`, `PROFIT_COMPOUND`) ไว้ที่ `F:\XAUUSD_AI_Suite\docs\coachjame_allin_research.md`
- **2026-12-13 15:32 (+07:00):** เพิ่ม **`app\engines\mars60_oscillator.py`** + ปุ่ม Sub-pane **`⚡ MARS-60 (1s)`** ใน `app\footprint_dashboard.py` + **`app\tests\test_mars60_oscillator.py`** (4 test cases, รวมทั้งโปรเจกต์ **77/77 OK, 17 ไฟล์**) และสคริปต์วิจัยระบบปิด 1 วินาที `research_hub\xauusd_m5_mss_1s_research.py` (พิสูจน์ 1s Intra-Break Entropy บน MT5 `XAUUSDm` 2.6M Ticks: OOS WR `71.4%`, Net PF `2.54`, `p = 0.021`)
