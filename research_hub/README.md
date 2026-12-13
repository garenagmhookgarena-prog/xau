# Research Hub — XAUUSD AI Suite

โฟลเดอร์วิจัยสำหรับคำสั่งงาน `DEEPSEEK_WORK_ORDER.md` (7 การทดลอง) — **Zone-Only, Causal Closed-Bar, Walk-Forward OOS** และไม่แตะระบบเทรด/UI ใน `app/`

## รัน

```powershell
cd F:\XAUUSD_AI_Suite\research_hub
..\venv\Scripts\python.exe run_research.py --bars-m5 20000 --bars-m15 15000 --exp7-bars 50000 --folds 5
```

หรือดับเบิลคลิก `RUN_ALL_RESEARCH.bat` (bat เรียก `results\run_research.py` ซึ่งเป็น shim มาที่ตัวจริง)

ตัวเลือก: `--skip-mt5` (ไม่ดึง DXYm), `--refresh-mt5` (ดึง MT5 ใหม่), `--only 1,3,7` (รันบางการทดลอง)

## โครงสร้าง

| ไฟล์ / โฟลเดอร์ | หน้าที่ |
|---|---|
| `hub/core.py` | โหลดข้อมูล (แปลงเวลา broker EET/EEST → UTC → NY), สร้างโซนแบบ causal, วัดผล bounce 1R/2R + 2×ATR, สถิติ (Wilson CI, z-test, Spearman) |
| `hub/ict.py` | สถานะ ICT (OB / OTE 62–79% / IFVG / Wyckoff) จาก engine ของ `app` แบบ causal + cache ตาม stride |
| `hub/dxy.py` | ดึง MT5 `XAUUSDm`+`DXYm` จริง, proj DXY S/R → XAU (ใช้ `project_dxy_sr_to_xau` ของ app), ตรวจ proxy delta กับ tick-rule จริง |
| `hub/experiments.py` | การทดลอง 1–6 |
| `hub/models.py` | การทดลอง 7 (Adaptive Linear vs PyTorch MLP vs HistGradientBoosting, walk-forward) |
| `hub/report.py` | สร้าง `results/RESEARCH_SUMMARY_TH.md` จาก JSON เท่านั้น (ตัวเลขไม่ถูกพิมพ์มือ) |
| `run_research.py` | ตัวรันหลัก (เขียนผลลง `results/`) |
| `vendor/` | scikit-learn + joblib + cloudpickle ที่ฝังมากับโฟลเดอร์นี้ เพราะ venv ของโปรเจกต์ไม่มี pip/sklearn |
| `cache/` | CSV ของ MT5 ที่ดึงไว้ (ใช้ซ้ำได้, ลบได้) |
| `results/` | `RESEARCH_SUMMARY_TH.md`, `benchmark_summary.json`, `csv/*.csv`, `run_log.txt` |

## ข้อควรรู้

- **เวลา**: CSV/MT5 ของ Exness เป็นเวลา server (EET/EEST) ไม่ใช่ UTC — `hub/core.py` แปลงด้วยกฎ EU DST แล้วตรวจสอบด้วยพฤติกรรมราคา (แท่ง 08:30 NY มี TR พุ่ง ~2 เท่า)
- **R**: `R = max(ความกว้างโซน, 0.5×ATR14)` ตาม `app/engines/zone_features.py` จึงมีคอลัมน์เสริม `เด้ง ≥2×ATR` ที่ไม่ผูกกับความกว้างโซน
- **Delta**: ชุด CSV ไม่มี tick → ใช้ close-location proxy (มีสคริปต์ตรวจเทียบ tick-rule จริงใน `hub/dxy.py`)
- **DXY**: ใช้ `DXYm` จริงจาก MT5 เท่านั้น ถ้าเทอร์มินัลไม่พร้อมจะรายงาน NOT AVAILABLE ไม่เดาข้อมูล
- ผลวิจัยทั้งหมดเป็น **ข้อเสนอ** — ยังไม่มีการแก้ `app/` ใด ๆ


## สคริปต์วิจัยเพิ่มเติม (1-Second Microstructure Closed-System)
- `xauusd_m5_mss_1s_research.py` — เครื่องยนต์วิจัย M5 MSS + 1s Microstructure (Strictly Causal 100%, Real Friction 150ms + `\$7/lot` + `+0.03R` SL Slippage, SL-First):
  ```powershell
  F:\XAUUSD_AI_Suite\venv\Scripts\python.exe F:\XAUUSD_AI_Suite\research_hub\xauusd_m5_mss_1s_research.py --ticks F:\XAUUSD_AI_Suite\research_hub\xauusd_ticks.csv --is-ratio 0.70
  ```
