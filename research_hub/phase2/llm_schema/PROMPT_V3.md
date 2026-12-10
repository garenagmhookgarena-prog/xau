# `xauusd-zone-llm` — Schema v3 (Dataset/Prompt Upgrade)

- สถานะ: **PROPOSED** (ยังไม่แก้ `app/` — รออนุมัติ)
- ไฟล์ schema: `llm_schema/zone_llm_v3.schema.json`
- ไฟล์ตัวอย่างจริง: `llm_schema/zone_llm_v3_samples.jsonl` (สร้างจาก records จริงของ Batch 1)
- อ้างอิงของเดิม: `app/build_llm_dataset_v2.py` (13 คีย์) — v3 เพิ่ม 4 กลุ่มฟีเจอร์ใหม่
- หลักการ: **Zone-Only**, closed-bar causal, ไม่มี Entry/SL/TP/RR, ทุกฟิลด์ที่ไม่มีข้อมูลต้องเป็น `null`/`available:false` (ห้ามเดา)

## 1. สิ่งที่เปลี่ยนจาก v2

| v2 | v3 | เหตุผล |
|---|---|---|
| `verdict` จาก `mfe_r` (1.5R/0.5R) | `verdict` จาก `bounce_2_atr` + `broke` | ตัดอคติความกว้างโซน (Batch 1 ข้อ 1) |
| ไม่มีคะแนนโมเดล | `pre_zone_score.hgb_prob_2atr` + `band` | แยก "คะแนนก่อนแตะ" ออกจาก "สัญญาณตอนแตะ" (ข้อ 2) |
| ไม่มี DXY | `dxy_sr_proj` (available/match/dist_atr/beta/corr) | Phase 1 พบ +13.4 pp (p<0.001) |
| `sweep`, `displacement` เท่านั้น | + `approach`, `bar_range_atr`, `delta_surge/flip2/absorption`, `trigger` | Phase 1 exp5 + Batch 1 ข้อ 2 |
| `status` 4 ค่า | คงเดิม (FRESH/TESTED/MITIGATED/WEAKENED) | เข้ากับ `engines/zone_status.py` |

## 2. System prompt v3

```
คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm แบบ Zone-Only (ห้ามแนะนำ Entry, SL, TP, RR หรือขนาดไม้). ประเมินคุณภาพโซน DEMAND/SUPPLY จาก 4 กลุ่มข้อมูล: (1) pre_zone_score = hgb_prob_2atr (ความน่าจะเป็นที่ราคาจะวิ่ง ≥2×ATR ก่อนถูกปิดทะลุโซน), DXY S/R projection ที่แปลงเป็นราคาทอง, และ mitigation %; (2) live_touch = Δ SURGE / Δ FLIP2 / Absorption, ชนิดการเข้าโซน (SPIKE/CREEP/NORMAL), sweep, reject; (3) context = session, volatility regime, ICT confluence; (4) zone = โครงสร้างโซนและสถานะ. กติกา: ถ้า trigger=WAIT หรือ band=LOW ให้ตอบได้ไม่เกิน WATCH. ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}
```

## 3. พจนานุกรมฟิลด์

| ฟิลด์ | ชนิด | ความหมาย | ที่มา |
|---|---|---|---|
| `pre_zone_score.hgb_prob_2atr` | 0–1 | P(วิ่ง ≥2×ATR ก่อนถูกปิดทะลุโซน) | HGB walk-forward (Batch 1) |
| `pre_zone_score.hgb_prob_pctile` | 0–100 | percentile ของ prob ในชุด OOS | คำนวณจาก training distribution |
| `pre_zone_score.hgb_threshold_p80` | 0–1 | เส้นแบ่ง top-20% ที่เรียนรู้จาก train | quantile 80 ของ train score |
| `pre_zone_score.band` | HIGH/MED/LOW | ระดับคะแนนก่อนแตะโซน | prob เทียบ threshold |
| `pre_zone_score.dxy_sr_proj.available` | bool | มีข้อมูล DXYm จริงหรือไม่ | MT5 `DXYm` (ห้ามเดา) |
| `pre_zone_score.dxy_sr_proj.match` | bool/null | ระดับ S/R จาก DXY ตรงกับโซน ±0.25×ATR | `project_dxy_sr_to_xau` |
| `pre_zone_score.mitigation_ok` | bool | mitigation ≤ 50% | Phase 1 ข้อ 4 (M15) |
| `live_touch.delta_surge` | bool | Δ SURGE (close-location proxy หรือ tick-rule) | engines/zone_features |
| `live_touch.approach` | SPIKE/CREEP/NORMAL | ความเร็วตอนเข้าโซน | Phase 1 exp5 |
| `live_touch.trigger` | FIRE/WAIT | FIRE = Δ SURGE และไม่ใช่ SPIKE | Batch 1 ข้อ 2 |
| `label.verdict` | STRONG/WATCH/WEAK | ป้ายจาก bounce_2_atr (ไม่ใช่ mfe_r แล้ว) | Batch 1 ข้อ 1 |

## 4. กติกาการให้ป้าย (label rule v3)

```
STRONG : bounce_2_atr == true  และ broke == false
WATCH  : ไม่ใช่ STRONG และ mfe_atr >= 1.0 และ broke == false
WEAK   : ที่เหลือ (รวม broke == true)
```

> หมายเหตุ: `bounce_2_atr` = ราคาวิ่งไปถึง +2×ATR(14) ก่อนที่แท่งปิดจะหลุดโซน (invalidation) ภายใน horizon 4 ชม. (M5) / 8 ชม. (M15) — ไม่ผูกกับความกว้างโซนเหมือน `mfe_r`

## 5. ตัวอย่างจริงจาก Batch 1

### ตัวอย่าง: MT5 M5 (out-of-time) · `2026-11-13T11:50Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M5",
  "as_of_utc": "2026-11-13T11:50:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "ORDER_BLOCK",
    "low": 3872.756,
    "high": 3874.005,
    "width_atr": 0.148,
    "age_hours": 16.17,
    "mitigation_pct": 100.0,
    "status": "MITIGATED",
    "bias": "BEARISH",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.8839,
    "hgb_prob_pctile": 99.7,
    "hgb_threshold_p80": 0.5277,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.24,
      "beta": -2.462,
      "corr": -0.479
    },
    "mitigation_ok": false
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": true,
    "approach": "NORMAL",
    "bar_range_atr": 1.583,
    "approach_net3": 0.556,
    "sweep": true,
    "reject_atr": 1.196,
    "trigger": "FIRE"
  },
  "context": {
    "session_ny": "LONDON",
    "vol_regime": "HIGH",
    "atr": 8.434,
    "rel_atr": 1.985,
    "trend": -1,
    "ict": {
      "ob": true,
      "ote": false,
      "ifvg": false,
      "wyckoff": true
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.3×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 2.266,
    "mfe_r": 4.533,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.3×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M5 (out-of-time) · `2026-11-16T03:45Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M5",
  "as_of_utc": "2026-11-16T03:45:00+00:00",
  "zone": {
    "type": "SUPPLY",
    "sub_type": "FVG",
    "low": 3866.97,
    "high": 3873.221,
    "width_atr": 1.064,
    "age_hours": 0.17,
    "mitigation_pct": 1.5,
    "status": "TESTED",
    "bias": "BEARISH",
    "aligned": true
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.9244,
    "hgb_prob_pctile": 100.0,
    "hgb_threshold_p80": 0.5277,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.56,
      "beta": -1.916,
      "corr": -0.349
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": false,
    "approach": "SPIKE",
    "bar_range_atr": 3.804,
    "approach_net3": 0.023,
    "sweep": false,
    "reject_atr": 0.02,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "ASIA",
    "vol_regime": "MID",
    "atr": 5.872,
    "rel_atr": 1.145,
    "trend": -1,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": false,
      "wyckoff": false
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน SUPPLY เด้งแรง ≥2×ATR (MFE 5.4×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 5.369,
    "mfe_r": 5.044,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน SUPPLY เด้งแรง ≥2×ATR (MFE 5.4×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M5 (out-of-time) · `2026-12-03T21:00Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M5",
  "as_of_utc": "2026-12-03T21:00:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "ORDER_BLOCK",
    "low": 3725.038,
    "high": 3728.885,
    "width_atr": 1.007,
    "age_hours": 10.75,
    "mitigation_pct": 66.7,
    "status": "MITIGATED",
    "bias": "BEARISH",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.8447,
    "hgb_prob_pctile": 99.2,
    "hgb_threshold_p80": 0.5277,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.1,
      "beta": -2.193,
      "corr": -0.335
    },
    "mitigation_ok": false
  },
  "live_touch": {
    "delta_surge": false,
    "delta_flip2": false,
    "delta_absorption": false,
    "approach": "NORMAL",
    "bar_range_atr": 1.701,
    "approach_net3": 0.103,
    "sweep": true,
    "reject_atr": 1.469,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "NY",
    "vol_regime": "LOW",
    "atr": 3.82,
    "rel_atr": 0.545,
    "trend": -1,
    "ict": {
      "ob": true,
      "ote": false,
      "ifvg": false,
      "wyckoff": false
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.2×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 2.19,
    "mfe_r": 2.175,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.2×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M5 (out-of-time) · `2026-10-27T03:30Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M5",
  "as_of_utc": "2026-10-27T03:30:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "FVG",
    "low": 3999.195,
    "high": 4000.36,
    "width_atr": 0.343,
    "age_hours": 15.33,
    "mitigation_pct": 29.3,
    "status": "TESTED",
    "bias": "BEARISH",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.923,
    "hgb_prob_pctile": 99.9,
    "hgb_threshold_p80": 0.5277,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": false,
      "dist_atr": 2.2,
      "beta": -1.33,
      "corr": -0.32
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": true,
    "approach": "SPIKE",
    "bar_range_atr": 2.523,
    "approach_net3": 0.304,
    "sweep": true,
    "reject_atr": 1.539,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "ASIA",
    "vol_regime": "MID",
    "atr": 3.396,
    "rel_atr": 0.945,
    "trend": -1,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": true,
      "wyckoff": true
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 3.3×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 3.319,
    "mfe_r": 6.638,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 3.3×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M15 (out-of-time) · `2026-09-14T04:00Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M15",
  "as_of_utc": "2026-09-14T04:00:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "FVG",
    "low": 4308.29,
    "high": 4319.269,
    "width_atr": 1.403,
    "age_hours": 74.75,
    "mitigation_pct": 16.8,
    "status": "MITIGATED",
    "bias": "BEARISH",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.6867,
    "hgb_prob_pctile": 93.2,
    "hgb_threshold_p80": 0.5793,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.62,
      "beta": -2.394,
      "corr": -0.406
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": true,
    "approach": "CREEP",
    "bar_range_atr": 0.883,
    "approach_net3": 0.339,
    "sweep": true,
    "reject_atr": 0.604,
    "trigger": "FIRE"
  },
  "context": {
    "session_ny": "ASIA",
    "vol_regime": "LOW",
    "atr": 7.827,
    "rel_atr": 0.792,
    "trend": -1,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": false,
      "wyckoff": true
    }
  },
  "label": {
    "verdict": "WEAK",
    "note": "โซน DEMAND ถูกปิดทะลุโซน (MFE 0.9×ATR)",
    "bounce_2_atr": false,
    "bounce_2r": false,
    "mfe_atr": 0.866,
    "mfe_r": 0.618,
    "broke": true
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "WEAK", "note": "โซน DEMAND ถูกปิดทะลุโซน (MFE 0.9×ATR)"}
```

### ตัวอย่าง: MT5 M15 (out-of-time) · `2026-11-03T21:45Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M15",
  "as_of_utc": "2026-11-03T21:45:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "FVG",
    "low": 3922.554,
    "high": 3926.945,
    "width_atr": 0.801,
    "age_hours": 2.25,
    "mitigation_pct": 11.3,
    "status": "TESTED",
    "bias": "BULLISH",
    "aligned": true
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.7785,
    "hgb_prob_pctile": 97.2,
    "hgb_threshold_p80": 0.5793,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.47,
      "beta": -1.854,
      "corr": -0.474
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": false,
    "approach": "SPIKE",
    "bar_range_atr": 2.584,
    "approach_net3": 0.203,
    "sweep": false,
    "reject_atr": 0.294,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "NY",
    "vol_regime": "LOW",
    "atr": 5.483,
    "rel_atr": 0.734,
    "trend": 1,
    "ict": {
      "ob": false,
      "ote": true,
      "ifvg": false,
      "wyckoff": false
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.6×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 2.557,
    "mfe_r": 3.193,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.6×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M15 (out-of-time) · `2026-10-09T09:45Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M15",
  "as_of_utc": "2026-10-09T09:45:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "FVG",
    "low": 4163.825,
    "high": 4169.284,
    "width_atr": 0.902,
    "age_hours": 11.0,
    "mitigation_pct": 16.7,
    "status": "TESTED",
    "bias": "RANGING",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.8972,
    "hgb_prob_pctile": 99.9,
    "hgb_threshold_p80": 0.5793,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": true,
      "dist_atr": 0.41,
      "beta": -1.972,
      "corr": -0.647
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": false,
    "delta_flip2": false,
    "delta_absorption": false,
    "approach": "SPIKE",
    "bar_range_atr": 2.321,
    "approach_net3": 0.101,
    "sweep": true,
    "reject_atr": 1.148,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "LONDON",
    "vol_regime": "MID",
    "atr": 6.054,
    "rel_atr": 0.832,
    "trend": 0,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": false,
      "wyckoff": false
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.1×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 2.132,
    "mfe_r": 2.365,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 2.1×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: MT5 M15 (out-of-time) · `2026-10-09T09:30Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M15",
  "as_of_utc": "2026-10-09T09:30:00+00:00",
  "zone": {
    "type": "SUPPLY",
    "sub_type": "FVG",
    "low": 4191.638,
    "high": 4194.893,
    "width_atr": 0.598,
    "age_hours": 3.75,
    "mitigation_pct": 0.0,
    "status": "TESTED",
    "bias": "RANGING",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.8982,
    "hgb_prob_pctile": 100.0,
    "hgb_threshold_p80": 0.5793,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": true,
      "match": false,
      "dist_atr": 2.86,
      "beta": -1.857,
      "corr": -0.631
    },
    "mitigation_ok": true
  },
  "live_touch": {
    "delta_surge": false,
    "delta_flip2": false,
    "delta_absorption": true,
    "approach": "SPIKE",
    "bar_range_atr": 2.189,
    "approach_net3": 0.064,
    "sweep": true,
    "reject_atr": 1.449,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "LONDON",
    "vol_regime": "LOW",
    "atr": 5.447,
    "rel_atr": 0.748,
    "trend": 0,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": false,
      "wyckoff": true
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน SUPPLY เด้งแรง ≥2×ATR (MFE 4.3×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 4.271,
    "mfe_r": 7.147,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน SUPPLY เด้งแรง ≥2×ATR (MFE 4.3×ATR) ก่อนถูกปิดทะลุ"}
```

### ตัวอย่าง: CSV M5 (walk-forward OOS) · `2025-05-30T12:10Z`

```json
{
  "schema_version": "3.0",
  "symbol": "XAUUSDm",
  "tf": "M5",
  "as_of_utc": "2025-05-30T12:10:00+00:00",
  "zone": {
    "type": "DEMAND",
    "sub_type": "FVG",
    "low": 3282.19,
    "high": 3284.9,
    "width_atr": 0.587,
    "age_hours": 26.08,
    "mitigation_pct": 76.8,
    "status": "MITIGATED",
    "bias": "RANGING",
    "aligned": false
  },
  "pre_zone_score": {
    "hgb_prob_2atr": 0.9495,
    "hgb_prob_pctile": 100.0,
    "hgb_threshold_p80": 0.5238,
    "band": "HIGH",
    "dxy_sr_proj": {
      "available": false,
      "match": null,
      "dist_atr": null,
      "beta": null,
      "corr": null
    },
    "mitigation_ok": false
  },
  "live_touch": {
    "delta_surge": true,
    "delta_flip2": false,
    "delta_absorption": true,
    "approach": "SPIKE",
    "bar_range_atr": 5.18,
    "approach_net3": 0.359,
    "sweep": true,
    "reject_atr": 1.367,
    "trigger": "WAIT"
  },
  "context": {
    "session_ny": "NY",
    "vol_regime": "HIGH",
    "atr": 4.616,
    "rel_atr": 1.859,
    "trend": 0,
    "ict": {
      "ob": false,
      "ote": false,
      "ifvg": false,
      "wyckoff": true
    }
  },
  "label": {
    "verdict": "STRONG",
    "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 4.6×ATR) ก่อนถูกปิดทะลุ",
    "bounce_2_atr": true,
    "bounce_2r": true,
    "mfe_atr": 4.558,
    "mfe_r": 7.764,
    "broke": false
  }
}
```

คำตอบที่ต้องการ:

```json
{"verdict": "STRONG", "note": "โซน DEMAND เด้งแรง ≥2×ATR (MFE 4.6×ATR) ก่อนถูกปิดทะลุ"}
```


## 6. วิธีสร้าง dataset v3 (เมื่อได้รับอนุมัติ)

1. ใช้ `run_phase2_batch1.py` สร้าง records + OOS prob (ฟังก์ชัน `walk_forward_models`)
2. เรียก `build_payload_v3()` ต่อ record → ได้ payload ตาม schema
3. เขียนเป็น JSONL แบบ `{"messages":[system,user,assistant]}` (ดูตัวอย่างใน `zone_llm_v3_samples.jsonl`)
4. แบ่ง train/test ตามเวลา 80/20 (เหมือน v2) — ห้าม shuffle ข้ามเวลา
5. ตรวจ schema ด้วย `jsonschema.validate(payload, schema)` ก่อนเทรน

> ข้อจำกัด: ตัวอย่างชุดนี้มีเพียง 9 records เพื่อสาธิต schema — dataset เทรนจริงต้องรันทั้ง 8,388 records (M5) + M15

## 7. การตรวจสอบ (self-check)

- ตรวจ 9 payload ด้วย validator ในตัว (`validate_payload` — type/enum/const/required/bounds/additionalProperties)
- ผล: **ผ่านทั้งหมด**

- หมายเหตุ: venv ของโปรเจกต์ไม่มีแพ็กเกจ `jsonschema` จึงใช้ validator ขั้นต่ำที่ครอบคลุมคำสั่งที่ schema นี้ใช้จริง
  (เมื่อติดตั้ง `jsonschema` แล้วสามารถ validate ซ้ำได้แบบเต็มรูปแบบ)
