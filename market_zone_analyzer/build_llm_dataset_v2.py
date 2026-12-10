"""Build "dataset v2" Zone-Only LLM JSONL (train/test) offline from MT5 CSV dumps.

Reads the legacy 3-message JSONL (``datasets/zone_llm_train.jsonl`` +
``datasets/zone_llm_test.jsonl``), detects fresh zones causally from the
offline ``datasets/ICT/{M5,M15,H1}.csv`` bars using the latest engine
(``engines.zone_features.collect_zone_touch_records``), maps each touch to the
12-key Zone-Only user payload, labels ``verdict`` causally from forward
favorable excursion (``mfe_r``) and invalidation (``broke``), then merges OLD +
NEW and writes a chronological 80/20 split.

Assumptions (documented on purpose):
  1. OLD legacy records carry NO timestamp. They are assigned synthetic
     timestamps starting at ``2020-01-01T00:00:00Z`` (epoch 1577836800),
     incremented in file order (train file then test file), so every OLD record
     sorts strictly BEFORE every NEW record (the CSVs are all 2026). This keeps
     the chronological split stable and reproducible.
  2. ``vp_in_va`` is set to ``False`` for NEW records. A full volume-profile
     value-area check is intentionally NOT recomputed offline (keeps the payload
     cheap and deterministic); this is an accepted simplification.
  3. ``status`` is computed causally via ``engines.zone_status.evaluate_zone_status``
     on the bars up to (and including) the touch bar. Because the schema forbids
     ``INVALIDATED``, any INVALIDATED result is coerced to ``WEAKENED``.
  4. ``random.Random(42)`` is available for optional shuffling, but the split is
     chronological-first (primary), so no shuffle is applied by default.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from engines.order_flow import compute_atr  # noqa: E402
from engines.zone_features import close_location_delta, collect_zone_touch_records  # noqa: E402
from engines.zone_status import evaluate_zone_status  # noqa: E402

SYSTEM_PROMPT = (
    "คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR). "
    "ประเมินคุณภาพโซน DEMAND (Buy) และ SUPPLY (Sell) จากโครงสร้างตลาด, Order Flow, Volume Profile และสถานะโซน "
    'ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}'
)

# 2020-01-01T00:00:00Z — synthetic epoch for OLD (timestamp-less) records.
OLD_EPOCH_BASE = 1577836800

LEGACY_FILES = (
    ROOT / "datasets" / "zone_llm_train.jsonl",
    ROOT / "datasets" / "zone_llm_test.jsonl",
)

# Offline CSVs to generate NEW samples from (zone detection is per-TF causal).
TF_FILES = {
    "M5": "M5.csv",
    "M15": "M15.csv",
    "H1": "H1.csv",
}

VALID_STATUS = {"FRESH", "TESTED", "MITIGATED", "WEAKENED"}

# Expected user-payload keys (verified against legacy schema; 13 keys even
# though the task prose says "12").
EXPECTED_USER_KEYS = {
    "type", "tf", "sub_type", "low", "high", "width_atr",
    "bias", "aligned", "vp_in_va", "sweep", "displacement", "mss", "status",
}


def _trend_to_bias(trend: str) -> str:
    """Map the engine's ``trend`` ("SIDEWAY") onto the schema's ``bias`` ("RANGING")."""
    if trend == "BULLISH":
        return "BULLISH"
    if trend == "BEARISH":
        return "BEARISH"
    return "RANGING"


def _safe_status(status: str) -> str:
    """Coerce INVALIDATED (or anything unexpected) into the 4 allowed statuses."""
    return status if status in VALID_STATUS else "WEAKENED"


def load_legacy_records() -> list[list[dict]]:
    """Read every legacy line (a 3-message list) in fixed file order."""
    messages_list: list[list[dict]] = []
    for path in LEGACY_FILES:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                messages_list.append(json.loads(line))
    return messages_list


def _build_note(ztype: str, tf: str, rec: dict, verdict: str) -> str:
    depth = float(rec.get("depth", 0.0))
    depth_pct = int(round(max(0.0, depth) * 100))
    mfe_r = float(rec["mfe_r"])
    broke = bool(rec["broke"])
    if verdict == "STRONG":
        return f"โซน {ztype} ({tf}) แตะโซนลึก {depth_pct}% เด้งกลับ {mfe_r:.1f}R"
    if verdict == "WEAK":
        if broke:
            return f"โซน {ztype} ({tf}) ถูกปิดทะลุโซน แรงต้าน/รับไม่พอ"
        return f"โซน {ztype} ({tf}) เด้งกลับอ่อน {mfe_r:.1f}R"
    return f"โซน {ztype} ({tf}) ตอบสนองปานกลาง {mfe_r:.1f}R"


def map_touch_record(rec: dict, tf: str, df: pd.DataFrame) -> dict | None:
    """Map one engine touch record to a v2 sample (messages list + sort key)."""
    ztype = rec["type"]
    low = round(float(rec["low"]), 3)
    high = round(float(rec["high"]), 3)
    width_atr = round(float(rec["width_atr"]), 3)

    bias = _trend_to_bias(rec["trend"])
    aligned = (ztype == "DEMAND" and bias == "BULLISH") or (ztype == "SUPPLY" and bias == "BEARISH")
    sweep = bool(rec["sweep"])
    displacement = bool(rec["has_displacement"])
    mss = sweep and displacement

    # Causal status on bars up to (and including) the touch bar.
    touch_idx = int(rec["touch_idx"])
    origin_time = int(rec["time"])
    sub_df = df.iloc[: touch_idx + 1]
    status = _safe_status(evaluate_zone_status(sub_df, low, high, ztype, origin_time)["status"])

    mfe_r = float(rec["mfe_r"])
    broke = bool(rec["broke"])
    if mfe_r >= 1.5 and not broke:
        verdict = "STRONG"
    elif broke or mfe_r < 0.5:
        verdict = "WEAK"
    else:
        verdict = "WATCH"

    note = _build_note(ztype, tf, rec, verdict)

    user_payload = {
        "type": ztype,
        "tf": tf,
        "sub_type": rec["sub_type"],
        "low": low,
        "high": high,
        "width_atr": width_atr,
        "bias": bias,
        "aligned": aligned,
        "vp_in_va": False,
        "sweep": sweep,
        "displacement": displacement,
        "mss": mss,
        "status": status,
    }
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, separators=(",", ":"))},
        {"role": "assistant", "content": json.dumps({"verdict": verdict, "note": note}, ensure_ascii=False, separators=(",", ":"))},
    ]
    return {"touch_time": int(rec["touch_time"]), "messages": messages}


def build_new_records(csv_dir: Path, new_limit: int) -> list[dict]:
    """Collect fresh-zone first-touch records across M5/M15/H1 and map to samples."""
    all_new: list[dict] = []
    for tf, fname in TF_FILES.items():
        csv_path = csv_dir / fname
        if not csv_path.exists():
            print(f"WARN: missing {csv_path}, skipping {tf}")
            continue
        df = pd.read_csv(csv_path)
        df["time"] = df["time"].astype("int64")
        df = df.sort_values("time").reset_index(drop=True)

        atr = compute_atr(df, 14)
        delta = close_location_delta(df)
        touch_records = collect_zone_touch_records(df, atr, delta)

        for rec in touch_records:
            item = map_touch_record(rec, tf, df)
            if item is not None:
                all_new.append(item)

    all_new.sort(key=lambda r: r["touch_time"])
    if new_limit and new_limit > 0 and len(all_new) > new_limit:
        all_new = all_new[:new_limit]
    return all_new


def write_jsonl(path: Path, messages_list: list[list[dict]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for messages in messages_list:
            f.write(json.dumps(messages, ensure_ascii=False) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build dataset v2 (Zone-Only LLM) from offline CSVs + legacy JSONL.")
    ap.add_argument("--csv-dir", default="datasets/ICT", help="Directory containing M5/M15/H1 CSV dumps.")
    ap.add_argument("--out-dir", default="datasets", help="Directory to write *_v2.jsonl files.")
    ap.add_argument("--new-limit", type=int, default=2000, help="Max NEW samples to generate (0 = unlimited).")
    args = ap.parse_args()

    csv_dir = (ROOT / args.csv_dir).resolve()
    out_dir = (ROOT / args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    legacy = load_legacy_records()
    old_count = len(legacy)

    # Seed reserved for optional shuffling; chronological split is primary.
    rng = random.Random(42)  # noqa: F841

    records: list[dict] = []
    for i, messages in enumerate(legacy):
        records.append({"messages": messages, "sort_key": OLD_EPOCH_BASE + i})

    new_items = build_new_records(csv_dir, args.new_limit)
    new_count = len(new_items)
    for item in new_items:
        records.append({"messages": item["messages"], "sort_key": item["touch_time"]})

    # Chronological order is the primary split; Python's stable sort keeps
    # deterministic insertion order for any equal timestamps.
    records.sort(key=lambda r: r["sort_key"])

    total = len(records)
    split_idx = int(total * 0.80)
    train_records = records[:split_idx]
    test_records = records[split_idx:]

    write_jsonl(out_dir / "zone_llm_train_v2.jsonl", [r["messages"] for r in train_records])
    write_jsonl(out_dir / "zone_llm_test_v2.jsonl", [r["messages"] for r in test_records])

    print(f"old_count={old_count}")
    print(f"new_count={new_count}")
    print(f"total={total}")
    print(f"train_v2={len(train_records)}")
    print(f"test_v2={len(test_records)}")
    print(f"train_v2_file={out_dir / 'zone_llm_train_v2.jsonl'}")
    print(f"test_v2_file={out_dir / 'zone_llm_test_v2.jsonl'}")


if __name__ == "__main__":
    main()
