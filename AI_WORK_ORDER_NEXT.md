# 🎯 AI WORK ORDER — NEXT SESSION (XAUUSD AI Suite)

> **วิธีใช้:** ก๊อปข้อความ**ทั้งหมดในไฟล์นี้** วางเป็น prompt แรกให้ AI ตัวถัดไป (Claude Code / Cursor / Codex / DeepSeek / Windsurf / Antigravity)
> **สร้างเมื่อ:** 2026-12-10 17:54 (+07:00) จากสถานะที่**วัดจริงในเครื่อง** ไม่ใช่จากเอกสาร
> **โปรเจกต์:** `F:\XAUUSD_AI_Suite\`

> ✅ **STATUS 2026-12-10 18:11 — P0 ปิดครบแล้ว (commit `d6329c0`)**
> - P0-1 แก้ `54/54` → `62/62` ครบ 5 จุด (GUIDE L9/L23/L42/L103 + AGENTS L21) ✅
> - P0-2 เติม MSS / Bar Replay / บล็อกเช็กไส้ / m30 model + trainer ✅
> - P0-3 cross-link GUIDE ↔ STATUS ✅
> - P0-4 Git repo มีแล้ว (`21f8b8b` baseline + `d6329c0`) — **330 ไฟล์ / 3.35 MiB** ✅
>   (หมายเหตุ: repo นี้ถูกสร้างโดยผู้ใช้/อีก session ก่อนหน้าผม · ผมแก้ต่อ: เพิ่ม ignore `**/*.log`, `**/logs/`, `app/outputs/`, `*.ex5` แล้วถอด log/output 14 ไฟล์ออกจาก index)
> - P0-5 `Ran 62 tests ... OK` (exit 0) ✅
>
> ⚠️ **แก้ข้อมูลที่ผมเคยรายงานผิด:** ภาพดีไซน์ UI 3 แบบ **มีอยู่จริง** ที่ `F:\XAUUSD_AI_Suite\docs\ui_mockups\` (1280×768, 3 ไฟล์) — รายงานรอบก่อนที่บอกว่า "ไม่มีในเครื่อง" เกิดจากคำสั่งค้นหา `Get-ChildItem -Recurse -Include` ของผม match ไม่ทำงาน ไม่ใช่ของไม่มี

---

## 0) บทบาทและกฎเหล็กที่ต้องยึด (อ่านก่อนแตะโค้ด)

คุณคือ Coding Agent ที่รับช่วงงานระบบ **XAUUSD AI Suite** ให้ทำตามลำดับงานด้านล่าง **ห้ามข้าม ห้ามคิดเองนอกขอบเขต**

1. **ตอบเป็นภาษาไทย** กระชับ ตรงไปตรงมา และรายงานตัวเลขจริงจากผลรันเท่านั้น (ห้ามเดา ห้ามอ้างตัวเลขที่ไม่ได้รัน)
2. **Zero Look-Ahead / Closed-Bar Only** — ห้ามใช้ข้อมูลอนาคตใน signal / pivot / backtest; swing pivot ต้องรอแท่งขวาปิดครบ (`i = p + swLen`)
3. **ห้ามทำระบบเทรดมือพัง** — คงปุ่ม `BUY/SELL/BUY LIMIT/SELL LIMIT`, เส้น `Entry/SL/TP` ลากได้, กล่อง Risk(แดง)/Reward(เขียว) + `RR 1:X.X`, คำนวณ Lot ตาม Risk%, และ sub-pane 3 โหมด (`Delta` | `MACD Leader` | `WT Pro`)
4. **กราฟต้องสะอาดเป็นค่าเริ่มต้น** — `Signals` และ overlay วิจัยทั้งหลาย default เป็น `false`; โทนสี `#131722` / เขียว `#089981` / แดง `#f23645`; **ห้ามใช้สีเหลืองกับลูกศรซิกเนล** และ **ห้ามใช้ EMA เป็นตัวกรองตัดสัญญาณสวนเทรนด์** (ผู้ใช้สั่งห้ามชัดเจน)
5. **Shell:** Windows PowerShell 5.1 — **ห้ามเชื่อมคำสั่งด้วย `&&` ให้ใช้ `;`**
6. **Python:** ใช้ `F:\XAUUSD_AI_Suite\venv\Scripts\python.exe` เท่านั้น (ห้ามใช้ python ระบบ)
7. งานวิจัยใหม่ต้องทดสอบใน `research_hub\` บนข้อมูล `C:\ข้อมูลแท่ง\` **ก่อน**แตะ `app\`

---

## 1) สถานะที่ยืนยันแล้ว (2026-12-10 17:54) — ห้าม re-verify ซ้ำ

| รายการ | ค่าจริง |
|---|---|
| Unit test | **Ran 62 tests — OK** (15 ไฟล์ใน `app\tests\`) |
| Dashboard | `http://127.0.0.1:8765` → **HTTP 200**, PID 1120, เริ่ม 15:41:12 |
| โค้ดล่าสุด | `footprint_dashboard.py` แก้ 15:39:53 · โปรเซส 33984 → 1120 สร้าง **15:41:12** (ช้ากว่าไฟล์ 1.3 นาที) → **โหลดโค้ดล่าสุดแล้ว ไม่ต้องรีสตาร์ท** · UI เปิดผ่าน `msedge --app=http://127.0.0.1:8765` |
| Ollama | `xauusd-zone-llm:latest` (752 MB, qwen35 Q8_0) พร้อมใช้ |
| Stack | Python 3.12.16 · torch 2.14.0+cu130 (CUDA ✅) · sklearn 1.9.1 · MetaTrader5 ✅ |
| โมเดล | `zone_ts_nn_csv_m5/m15/m30.pt`, `hgb_bounce_2atr_m5/m15.joblib`, `adaptive_zone_weights.json`, `xauusd-zone-llm-q8_0.gguf` |
| ขนาดโปรเจกต์ | 54.6 GB |
| Version control | **ไม่มี Git repo** |

---

## 2) งานที่ต้องทำ — P0 (ทำทันที ไม่ต้องขออนุญาต)

> ⚠️ **P0 ทั้งหมดเป็นงานเอกสาร + git เท่านั้น ห้ามแก้โค้ดใน `app\*.py` แม้แต่บรรทัดเดียว**
> ⚠️ **ห้ามรีสตาร์ท `standalone_app.py`** (เซิร์ฟเวอร์กำลังรันโค้ดล่าสุดอยู่แล้ว การรีสตาร์ทจะทำให้ผู้ใช้เสีย session)

### P0-1 · แก้ตัวเลข baseline `54` → `62` (4 จุด ใน 2 ไฟล์)

เหตุผล: เอกสารเขียน `54/54` แต่ของจริงคือ `62/62` → AI ตัวถัดไปจะเข้าใจผิดว่ามี test หาย 8 ตัว

**ไฟล์ที่ 1: `F:\XAUUSD_AI_Suite\PROJECT_MASTER_GUIDE.md`**

| บรรทัด | ข้อความเดิม (บางส่วน) | แก้เป็น |
|---|---|---|
| 6 | `> **Unit Test Baseline**: \`54/54\` tests passing` | `> **Unit Test Baseline**: \`62/62\` tests passing (15 ไฟล์)` |
| 20 | `ชุดทดสอบอัตโนมัติ 12 ไฟล์ (\`54\` test cases — ต้องผ่าน \`54/54\` ทุกครั้งหลังแก้โค้ด)` | `ชุดทดสอบอัตโนมัติ 15 ไฟล์ (\`62\` test cases — ต้องผ่าน \`62/62\` ทุกครั้งหลังแก้โค้ด)` |
| 38 | `ต้องรัน \`unittest\` ให้ผ่านครบ \`54/54\`` | `ต้องรัน \`unittest\` ให้ผ่านครบ \`62/62\`` |

**ไฟล์ที่ 2: `F:\XAUUSD_AI_Suite\AGENTS.md`**

| บรรทัด | ข้อความเดิม | แก้เป็น |
|---|---|---|
| 21 | `5. **Run Unit Tests After Every \`app\\\` Edit** (must pass \`54/54\`):` | `5. **Run Unit Tests After Every \`app\\\` Edit** (must pass \`62/62\`):` |

**เกณฑ์ผ่าน:** `Select-String -Path F:\XAUUSD_AI_Suite\PROJECT_MASTER_GUIDE.md, F:\XAUUSD_AI_Suite\AGENTS.md -Pattern '54/54'` ต้องไม่คืนผลเลย (ห้ามเช็คด้วย `*.md` เพราะไฟล์ work order นี้และ `PROJECT_STATUS.md` อ้างตัวเลขเดิมในบริบทประวัติโดยเจตนา)

---

### P0-2 · เติมฟีเจอร์ที่เอกสารยังขาด (มีโค้ดจริงแล้ว แต่ GUIDE ไม่รู้)

แก้ `PROJECT_MASTER_GUIDE.md` **ส่วน 3** ให้ตรงกับโค้ดจริง (ตรวจโค้ดก่อนเขียนทุกข้อ — `Select-String` ยืนยันว่ามีอยู่จริง):

1. **ส่วน 3-A (หน้ากราฟหลัก)** เพิ่มหัวข้อย่อย:
   - **Market Structure (MSS) + แจ้งเตือน Windows**: system emit `MSS` ครบทุกจุดกลับโครงสร้าง (ตัด `CHoCH` ออก) และยิง Windows notification ผ่าน `engines/market_structure.py` → `footprint_dashboard.py` / `standalone_app.py`
     - 🔍 **หลักฐานที่ตรวจแล้ว:** ใน `market_structure.py` ค่า `ev_type` ที่ถูก emit มีแค่ `"MSS"` (บรรทัด 159, 196) — **CHoCH ไม่ถูก emit แล้วจริง** แต่คำว่า `CHoCH` ยังค้างใน docstring บรรทัด 5, 94, 107 → ถ้าแก้เอกสารให้เขียนว่า "emit MSS เท่านั้น" และให้แก้ docstring ที่ค้างด้วย (ดู D9)
   - **Bar Replay (สมบูรณ์)**: แก้ `#ohlcHud` / `#tvQuickTrade` ที่เคยทับปุ่ม Replay, หักความสูง `#replayBar` ใน `resizeCanvases()`, Pan/Zoom ใช้ `getCandles().length`, ปุ่ม `✂ เลือกจุดตัดกราฟ` / `+5` / `↺ รีเซ็ตพอร์ต`, ปรับความเร็วสด, คีย์ลัด `Space` = เล่น/หยุด และ `←` / `→` = ทีละแท่ง
   - **บล็อกเช็กไส้ในกรอบสะสม**: `📦 บล็อกเช็กกวาด/พัง` + `🎯 ลากเช็กกรอบ` — แสดง**เฉพาะ 1 บล็อกล่าสุด** (ลบบล็อกเก่าอัตโนมัติ) + เส้น `POC` ข้างใน + ป้ายฟันธงไทย: `กรอบสะสม` / `กวาดหลอกล่าง · SPRING` / `กวาดหลอกบน · UTAD` / `กำลังแหย่...` / `พังจริง/ย้ายฐานขึ้น-ลง`; โทนซอฟโปร่งใส; มี guard กัน `ConnectionAbortedError`
2. **ส่วน 3-B (Engine)** เพิ่ม: `train_m30_nn.py` (เทรน `zone_ts_nn_csv_m30.pt`) — รองรับงานวิจัย Wyckoff 2.0 `80% Rule` บน `M30`
3. **ส่วน 1 (ตารางโฟลเดอร์)** แก้แถว `app\models\` ให้มี `zone_ts_nn_csv_m30.pt` และแถว `app\tests\` ให้เป็น 15 ไฟล์ / 62 cases

**เกณฑ์ผ่าน:** ทุกฟีเจอร์ที่เขียนในเอกสาร ต้องมีหลักฐานในโค้ด (`Select-String` เจอคำสำคัญ) — ถ้าอะไรไม่มีในโค้ด **ห้ามเขียนลงเอกสาร**

---

### P0-3 · เชื่อมเอกสาร 2 ไฟล์เข้าหากัน (กัน drift ซ้ำ)

เพิ่มบรรทัดต่อไปนี้ที่ **หัวไฟล์** (ใต้ blockquote) ของ `PROJECT_MASTER_GUIDE.md`:

```markdown
> **Changelog / สถานะล่าสุด:** ดู [`PROJECT_STATUS.md`](./PROJECT_STATUS.md) — ไฟล์นั้นอัปเดตถี่กว่าไฟล์นี้
> **ถ้าไฟล์สองไฟล์ขัดกัน ให้ยึด `PROJECT_STATUS.md` + ผลรันจริงในเครื่อง**
```

และเพิ่มที่ท้าย `PROJECT_STATUS.md` ส่วน 4 (Changelog) บรรทัดใหม่:

```markdown
- **2026-12-10 (AI work order):** ตรวจ baseline จริง = `62/62` OK; ซิงก์ `PROJECT_MASTER_GUIDE.md` + `AGENTS.md` ให้ตรงสถานะจริง (MSS / Bar Replay / บล็อกเช็กไส้ / m30 model)
```

---

### P0-4 · ใส่ Version Control (Git) — safety net ก่อนแก้อะไรจริง

ความเสี่ยง: 54.6 GB ไม่มี Git, `footprint_dashboard.py` ไฟล์เดียว 291 KB แก้พลาดคือย้อนไม่ได้ (ตอนนี้พึ่ง `.bak` มือ)

```powershell
Set-Location F:\XAUUSD_AI_Suite
git init
# สร้าง .gitignore ตามเนื้อหาด้านล่างก่อน add
git add -A
git status --short | Measure-Object -Line   # ต้องได้หลักสิบ-หลักร้อยไฟล์ ไม่ใช่หลักแสน
git commit -m "chore: baseline snapshot 62/62 tests OK (2026-12-10)"
```

**เนื้อหา `.gitignore` ที่ต้องสร้าง** (ห้าม commit ของหนัก):

```gitignore
# --- env / runtime (ห้าม commit) ---
venv/
hf_cache/
ollama_models/
**/__pycache__/
*.pyc

# --- Chromium / webview profiles: 883 MB / 3,871 ไฟล์! (ห้ามพลาด) ---
market_zone_analyzer/cache/
app/cache/
**/app_window_profile/
**/ProvenanceData/
**/component_crx_cache/

# --- น้ำหนักโมเดล / artifacts ---
*.gguf
*.pt
*.pth
*.joblib
*.safetensors
*.bin
**/tokenizer.json
**/vocab.json
**/merges.txt
**/merged_hf/
**/adapter/
**/ckpt/
app/models/zone_llm_build/
app/datasets/ICT/

# --- vendor ซ้ำกับ venv ---
research_hub/vendor/

# --- datasets / ผลรันขนาดใหญ่ ---
**/*.csv
**/*.jsonl
**/*.parquet
**/results/*.csv
**/results/*.parquet

# --- build / installer (ปัจจุบันยังไม่มี dist/ build/ — ใส่กันไว้ล่วงหน้า) ---
installer/
*.exe
dist/
build/

# --- backup files ---
*.bak
*.bak_*
_backup/
```

**เกณฑ์ผ่าน (ตัวเลขวัดจริงแล้ว 2026-12-10 — ห้ามตั้งเกณฑ์เดาเอง):**
- จำนวนไฟล์ที่จะ commit: **≈ 341 ไฟล์** (`<= 400` ผ่าน / `> 600` = มี cache หลุด ให้หยุดตรวจ)
- ขนาดรวม: **≈ 14.2 MB** (`git count-objects -vH` size-pack `<= 30 MB`)
- ต้องไม่มีไฟล์ staged ใดใหญ่กว่า **5 MB**:
  ```powershell
  git diff --cached --name-only | ForEach-Object { Get-Item $_ } | Where-Object Length -gt 5MB | Select-Object FullName,Length
  ```
  → ถ้ามีผล ให้ `git reset` แล้วแก้ `.gitignore` ก่อน ห้าม commit
- **ห้าม** `git add -f` ไฟล์ `*.gguf` / `*.pt` / `venv/` / `market_zone_analyzer/cache/` เด็ดขาด

> 🔴 **กับดักที่เคยพลาดมาแล้ว:** `market_zone_analyzer\cache\` = **883.9 MB / 3,871 ไฟล์** (Chromium profile) ถ้า `.gitignore` ไม่มีบรรทัดนี้ จะกลายเป็น repo บวมทันที — เช่นเดียวกับ `**/tokenizer.json` (10 MB+/ไฟล์ ใน `zone_llm_build\`, `datasets\ICT\`)

---

### P0-5 · Verify ปิดงาน

```powershell
Set-Location F:\XAUUSD_AI_Suite\app; F:\XAUUSD_AI_Suite\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

**Definition of Done:**
- [ ] `Ran 62 tests ... OK` (หรือมากกว่า ถ้ามี test ใหม่)
- [ ] `54/54` ไม่หลงเหลือใน **2 ไฟล์นี้เท่านั้น**: `PROJECT_MASTER_GUIDE.md` + `AGENTS.md` (ไฟล์ work order นี้และ `PROJECT_STATUS.md` จงใจอ้างตัวเลขเดิมในบริบทประวัติ ไม่ต้องแก้)
  ```powershell
  Select-String -Path F:\XAUUSD_AI_Suite\PROJECT_MASTER_GUIDE.md, F:\XAUUSD_AI_Suite\AGENTS.md -Pattern '54/54'
  ```
- [ ] `PROJECT_MASTER_GUIDE.md` อธิบาย MSS / Bar Replay / บล็อกเช็กไส้ / m30 ครบ และตรงโค้ด
- [ ] มี Git repo + commit แรก + `git status` สะอาด
- [ ] **ไม่มีการแก้ `app\*.py`** และ **ไม่ได้รีสตาร์ทเซิร์ฟเวอร์**
- [ ] รายงานผลกลับเป็นภาษาไทย พร้อมแนบ output จริงของ `unittest` และ `git count-objects -vH`

---

## 3) งานที่ **ห้ามทำเอง** (ต้องรอผู้ใช้ตัดสินใจ — ห้ามเริ่มก่อนได้รับคำสั่ง)

### C1 · เลือกดีไซน์ UI ใหม่ (3 แบบ)
- ตัวเลือก: **1) Cyber Glass** (Floating Dock + แผงขวา 3 แท็บ) · **2) Gold Institutional Desk** (แถบบน 2 ชั้น โทนดำ-ทอง) · **3) Minimal Sniper Studio** (ย้ายแผงยิงออเดอร์ลงแถบล่าง)
- ภาพตัวอย่าง **มีอยู่จริง** ที่ `F:\XAUUSD_AI_Suite\docs\ui_mockups\` (1280×768):
  - `ui_mockup_1_cyber_glass.png` — Floating rail ซ้าย + แผงขวา 3 แท็บ (โทน/สถานะ, PORTFOLIO+BUY/SELL MKT, KEY AI ZONES), แถบบนมี Replay/VP Anchor/Layers
  - `ui_mockup_2_gold_institutional.png`
  - `ui_mockup_3_sniper_bottom_dock.png`
- แม้ภาพมีแล้ว **ห้ามเริ่ม implement ก่อนผู้ใช้เลือกแบบ** → หยุดและถามก่อนแตะ CSS/HTML

### C2 · วิจัย M1
- เงื่อนไขบังคับ: เทียบ spread จริง `$1.99` (XAUUSDm) vs raw `$0.25`; ใช้ M1 **เฉพาะเป็นไทม์มิ่งลั่นไกบนโซน M15/H1** เท่านั้น ห้ามเทรด M1 เดี่ยว
- ผลเดิมที่ต้องไม่ลืม: M1 ล้วน `WR@1:1.5` = 25.8%–29.1% (`-0.25R` ถึง `-0.29R`) เพราะ spread `$1.99` ≈ M1 ATR `$2.27`
- ต้องทำใน `research_hub\` และต้องมีข้อมูลต้นทุนจากโบรกจริงก่อน

---

## 4) งาน P2 — หนี้ทางเทคนิค (ทำเมื่อผู้ใช้สั่ง หรือทำต่อจาก P0 ถ้าเหลือเวลา)

| # | เรื่อง | สิ่งที่ต้องทำ |
|---|---|---|
| D1 | Test ใหม่ 3 ไฟล์ยังไม่ถูกอ้างในเอกสาร | ระบุชื่อใน GUIDE: `test_mza.py`, `test_windows_notifier.py`, `test_atr_trade_guard.py` |
| D2 | `train_m30_nn.py` + m30 model ไม่มี unit test | เขียน test ใหม่ใน `app\tests\` (baseline จะขยับเป็น >62 — ต้องอัปเดตตัวเลขในเอกสารตามจริง) |
| D3 | test หลุดนอก `tests\` | ย้าย/ตัดสินใจ `app\test_raw_csv_tuning.py` + `app\RUN_TEST_RAW_CANDLES.bat` |
| D4 | `RESEARCH_RESULTS.md` ซ้ำ 2 ที่ (5.2 KB เท่ากัน) | `app\` กับ `market_zone_analyzer\` — เลือกตัวหลัก แล้วทำ symlink/pointer |
| D5 | `app\cache\app_window_profile\` (profile Chromium) | ย้ายออกนอกโปรเจกต์ หรือเพิ่มใน `.gitignore` |
| D6 | `research_hub\vendor\sklearn\` ซ้ำกับ venv | ตรวจว่ามีโค้ดอ้างถึงจริงไหม ถ้าไม่ เก็บกวาด |
| D7 | `footprint_dashboard.py.bak_pre_asym1` (213 KB) อยู่ในโฟลเดอร์โค้ด | ย้ายไป `_backup\` แต่ **ต้องอัปเดต path ที่กฎข้อ 4/AGENTS.md อ้างถึงด้วย** |
| D8 | `app\cache\app_window_profile` = Chromium profile กินที่ (parent 883 MB อยู่ที่ `market_zone_analyzer\cache\`) | ย้ายออกนอกโปรเจกต์ หรือใช้ `--user-data-dir` ชี้ไป `%LOCALAPPDATA%` |
| D9 | docstring `market_structure.py` บรรทัด 5 / 94 / 107 ยังเขียนว่า analyze `CHoCH` แต่โค้ดไม่ emit แล้ว | แก้ docstring ให้ตรง (โค้ดจริง: emit แค่ `BOS` / `MSS` / wick sweep) |
| D10 | `.gitignore` รอบแรกตกหล่น `*.log` / `logs/` / `app/outputs/` → log+output 14 ไฟล์หลุดเข้า commit แรก | **แก้แล้ว** (ถอดจาก index ใน `d6329c0`, ไฟล์บนดิสก์ไม่หาย) — บทเรียน: `.gitignore` ต้องมี `**/*.log`, `**/logs/`, `app/outputs/`, `*.ex5` |

---

## 5) 🚫 ห้ามทำซ้ำ (Shelved — พิสูจน์แล้วว่าไม่เวิร์ก)

| แนวคิด | ผลที่วัดได้ |
|---|---|
| `SOT` & `Weis Wave` (Tick Volume) | แทบไม่เพิ่ม winrate (MT5 CFD ไม่มี real volume) |
| Auto Chart Patterns เดี่ยว (`H&S`, Triangle, Wedge, Flag, Double Top/Bottom, Elliott) | `WR 35%–48%`, `PF 0.73–1.09` |
| M5 AMD Box เดี่ยว (ไม่ยึดโซน) | ความแม่นยำ `~42%–45%` |
| `VP Sweep → MSS + Delta+` | ติดลบทุก TF (`-0.02R` ถึง `-0.21R`) |
| เทรด `M1` ล้วน | `WR@1:1.5` 25.8%–29.1% |
| **EMA20 vs EMA50 บล็อกสวนเทรนด์** | **ผู้ใช้สั่งห้ามเด็ดขาด** |

**ของที่เวิร์กแล้ว ห้ามรื้อ:** โซน + Master Wyckoff `71.3–71.8%` · `HoldMid3` + `Asym-1` = `79.0%` · MACD Leader `(8,21,5)` คู่โซน `72–78.7%` · EA `$1,000` M15 + NN `≥0.55` = `+26.0%` / `DD 14.9%`

---

## 6) จุดที่ต้อง **หยุดและถามผู้ใช้** ทันที (ห้ามเดา)

1. ต้องแก้ `app\*.py` หรือต้องรีสตาร์ทเซิร์ฟเวอร์ → ขออนุญาตก่อน
2. ไม่มีภาพดีไซน์ UI 3 แบบ → ถามก่อน implement
3. ตัวเลข test หลังเพิ่ม test ใหม่ ไม่ตรงกับ `62` → รายงานตามจริงแล้วถามว่าจะอัปเดตเอกสารเป็นเลขใหม่หรือไม่
4. งานวิจัยใหม่ที่ไม่มีผลยืนยัน causal → ต้องรันใน `research_hub\` แล้วรายงานผลจริงก่อน ห้ามใส่เข้า `app\`

---

**เริ่มงานที่ P0-1 ได้เลย — รายงานผลเป็นภาษาไทยเมื่อจบ P0 ทุกข้อยกเว้นข้อที่ต้องหยุดถาม**
