# XAUUSD AI System — High-RR Research + DXYm + Adaptive Scoring (v2) — ผลลัพธ์

สรุปผลงานที่ทำเสร็จและผลลัพธ์ (ข้อมูลออฟไลน์ `datasets/ICT/*.csv` เนื่องจาก MT5 ยังไม่เปิด
จึงเป็น **Preliminary** — delta ใช้ close-location proxy, ยังไม่มี DXYm จริงใน benchmark)

---

## 1. วิจัย High-RR (research_high_rr_bounces.py)

Outcome bucket (R = zone width; mfe_r = favorable excursion ใน R):
- `RUN_1:3+` (mfe_r ≥ 3) · `RUN_1:2+` (mfe_r ≥ 2) · `SHORT_0.5-1.5R` (0.5 ≤ mfe_r < 2) · `FAIL` (mfe_r < 0.5 หรือ broke)

**ภาพรวม OOS (N=360):** RUN_1:2+ = 50.3% · RUN_1:3+ = 38.9% · SHORT = 35.0% · mean mfe_r = 3.35R · FAIL = 59.2%
(IS N=540: RUN_1:2+ 50.4% / RUN_1:3+ 37.2% / SHORT 37.0% — IS/OOS ใกล้เคียงกัน = ไม่ overfit)

| มิติ | แถว "รันยาว" ที่สุด | %RUN_1:2+ / %RUN_1:3+ | แถว "เก็บสั้น" ที่สุด |
|---|---|---|---|
| 1. Zone Depth | **BOTTOM_25%** (N=133) | 60.2 / 49.6 (mFE 4.33R) | BROKE_CLOSE (N=41): 14.6 / 9.8, FAIL 100% |
| 2. Delta | **SURGE** (N=15): 80.0/66.7 · **FLIP2** (N=8): 100/62.5 | (ตัวอย่างน้อย = proxy จำกัด) | NONE (N=334): 47.6 / 36.8 |
| 3. Trend+Sweep/MSS | **ALIGNED_TREND** (N=67) | 62.7 / 47.8 | NEITHER (N=120): 45.0/33.3, FAIL 65% |
| 4. Rejection×Displacement | **NO_DISP + wick ≥0.5ATR** (N=49) | **75.5 / 69.4** (แรงสุด) | DISP + wick<0.5ATR (N=96): 38.5/27.1 |
| 5a. Session | **NY** (N=94) | 54.3 / 46.8 | OFF (N=66): 45.5/34.8 |
| 5b. Volatility | **MID** (N=151) | 54.3 / 42.4 | HIGH (N=95): 44.2/33.7 |

**Checklist (จาก OOS):**
- ✅ รันยาว: ① แท่งปัด (wick) ≥0.5ATR ที่ไม่มี displacement (75.5%) ② เทรนด์ H1+M15 ตามทิศโซน (62.7%)
  ③ Depth=BOTTOM_25% (60.2%) ④ NY/LONDON ⑤ Volatility=MID ⑥ DeltaSurge/Flip2
- ⚠️ เก็บสั้น/เลี่ยง: BROKE_CLOSE (FAIL 100%) · Delta=NONE · NEITHER (เทรนด์ไม่ตาม+ไม่มี Sweep/MSS, FAIL 65%)

---

## 2. DXYm + Liquidity Wall + Adaptive Scoring

- `engines/intermarket_dxy.py` — rolling corr (20/50/100) ของ XAUUSDm vs DXYm returns, DXY S/R alignment, SMT divergence.
- `engines/oi_analyzer.py` — Liquidity Wall จาก tick-volume profile **ติดป้าย `TICK_VOLUME_PROXY`** (ไม่ fabricate OI จริง).
- `engines/zone_scoring.py` + `models/adaptive_zone_weights.json` + `adaptive_benchmark.py` — Walk-Forward Benchmark.

**Benchmark (offline, 900 โซน, 4-fold):**
- Baseline OOS Spearman = **0.0885** → Adaptive = **0.126** (adaptive ชนะบน OOS)
- แต่ `adaptive_active = false` (verdict = `OFFLINE_PRELIMINARY`) เพราะยังไม่มี DXYm จริง + delta เป็น proxy
  → จะเปิดเมื่อรัน `python adaptive_benchmark.py --mt5` แล้วชนะบน OOS จริงเท่านั้น

**End-to-end (analyzer บนข้อมูลจริงออฟไลน์):** 8 โซน · intermarket.available + corr=-1.0 (inverse ถูกต้อง)
· SMT ตรวจเจอ · liquidity wall ครบ H4/H1/M15/M5 · export `zones_output.json` มี key `intermarket`/`liquidity_wall`/`adaptive` ครบ

---

## 3. Dataset v2

- `build_llm_dataset_v2.py` → 819 legacy + 1,341 ใหม่ = **2,160 records**
  → `datasets/zone_llm_train_v2.jsonl` (1,728) / `datasets/zone_llm_test_v2.jsonl` (432) แบ่งเวลา 80/20
- Schema Zone-Only 13-key (ตรง legacy): `type,tf,sub_type,low,high,width_atr,bias,aligned,vp_in_va,sweep,displacement,mss,status` — ไม่มี entry/SL/TP/RR
- `train_zone_llm_unsloth.py` เพิ่ม `--train-file`/`--test-file` + `load_jsonl_dataset()` (เทรนจาก v2 ได้, เก็บ `build_dataset()` ไว้เป็น fallback)

---

## 4. Tests

`python -m unittest discover -s tests -v` → **48/48 ผ่าน 100%** (เดิม 10 + ใหม่ 38)

---

## วิธีรันจริง (เมื่อเปิด MT5)
```powershell
cd D:\XAUUSD_AI_System
python research_high_rr_bounces.py --mt5          # research ด้วย tick-rule delta จริง
python adaptive_benchmark.py --mt5                 # benchmark พร้อม DXYm จริง → เปิด adaptive ถ้าชนะ OOS
python standalone_app.py                           # หน้าเว็บโหลด DXYm + โซนจริง
python build_llm_dataset_v2.py                     # สร้าง dataset v2 ใหม่จากข้อมูลสด
python train_zone_llm_unsloth.py                   # เทรน LLM (ต้องมี torch/unsloth + GPU)
```

## Sync ไป D:\ และ C:\เทรนai
รัน `sync_to_drive.ps1` (คัดลอก 20 ไฟล์ใหม่/แก้ ไปทั้ง `D:\XAUUSD_AI_System` และ `C:\เทรนai\market_zone_analyzer`)
หรืออนุมัติสิทธิ์ write แล้วให้ agent sync ให้
