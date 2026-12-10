"""Train 2-Sided (BUY Demand + SELL Supply) Zone-Only LLM via Unsloth QLoRA on RTX 3060 Ti,
evaluate OOS, merge, and register into Ollama as `xauusd-zone-llm`.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import unsloth  # noqa: F401 - must be imported before trl/transformers/peft
import numpy as np
import pandas as pd
import torch
from datasets import Dataset
from peft import PeftModel
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration
from trl import SFTConfig, SFTTrainer
from unsloth import FastLanguageModel, is_bfloat16_supported

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config import SYMBOL, setup_logger  # noqa: E402
from data_loader import fetch_mt5_multi_tf  # noqa: E402
from engines.ict_smc import analyze_ict_smc  # noqa: E402
from engines.market_structure import analyze_market_structure  # noqa: E402
from engines.order_flow import analyze_order_flow, compute_atr  # noqa: E402
from engines.zone_status import evaluate_zone_status  # noqa: E402

log = setup_logger("mza.unsloth")

BASE_MODEL = Path(
    os.environ.get("HF_HOME", r"F:\XAUUSD_AI_Suite\hf_cache")
) / "hub" / "models--unsloth--Qwen3.5-0.8B" / "snapshots" / "23c69c53358a07516b5827588b3fdb12ae78fd65"
# Use ASCII scratch dir for HF/GGUF export to avoid C++ Unicode path issues on Windows
BUILD_DIR = Path(r"C:\Users\ahhaz\.gemini\antigravity\brain\8b6c630b-8408-4207-a3d2-42b5e609c18c\scratch\zone_llm_build")
OUT_DIR = ROOT / "outputs"

SYSTEM_PROMPT = (
    "คุณคือผู้เชี่ยวชาญวิเคราะห์โซนราคา XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR). "
    "ประเมินคุณภาพโซน DEMAND (Buy) และ SUPPLY (Sell) จากโครงสร้างตลาด, Order Flow, Volume Profile และสถานะโซน "
    'ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}'
)


def build_dataset() -> tuple[list[dict], list[dict]]:
    data, _ = fetch_mt5_multi_tf(SYMBOL)
    all_rows: list[dict] = []

    for tf in ("M5", "M15", "H1", "H4"):
        df = data[tf]
        n = len(df)
        if n < 300:
            continue
        atr14 = compute_atr(df, 14)
        step = 20 if tf in ("M5", "M15") else 10
        seen: set[tuple[str, int]] = set()
        split_idx = int(n * 0.80)

        for i in range(150, n - 60, step):
            sub_df = df.iloc[: i + 1].copy()
            ms = analyze_market_structure(sub_df, tf)
            ict = analyze_ict_smc(sub_df, ms, tf)
            of = analyze_order_flow(sub_df, lookback=150)
            vp = of["volume_profile"]
            atr = max(float(atr14[i]), 1e-6)
            bias = ms.get("bias", "RANGING")

            for iz in ict["zones"]:
                if iz["origin_idx"] < i - 30:
                    continue
                key = (iz["type"], iz["time"])
                if key in seen:
                    continue
                seen.add(key)

                pre_st = evaluate_zone_status(sub_df, iz["low"], iz["high"], iz["type"], iz["time"])
                if pre_st["status"] == "INVALIDATED":
                    continue

                fwd_df = df.iloc[i + 1 : min(n, i + 61)]
                fwd_st = evaluate_zone_status(fwd_df, iz["low"], iz["high"], iz["type"], iz["time"])

                mid = 0.5 * (iz["low"] + iz["high"])
                vp_al = bool(vp.val <= mid <= vp.vah)
                aligned = (iz["type"] == "DEMAND" and bias == "BULLISH") or (iz["type"] == "SUPPLY" and bias == "BEARISH")

                # Label from actual forward reaction
                if fwd_st["status"] == "INVALIDATED" and fwd_st["rejection_count"] == 0:
                    verdict = "WEAK"
                    note = f"โซน {iz['type']} ({tf}) ถูกปิดทะลุเร็ว แรงต้าน/รับไม่พอ"
                elif fwd_st["rejection_count"] >= 1 and fwd_st["status"] != "INVALIDATED":
                    verdict = "STRONG"
                    note = f"โซน {iz['type']} ({tf}) มี Rejection ชัดเจน {'ตรงเทรนด์' if aligned else 'ในกรอบ'} {'และตรง Volume Profile' if vp_al else ''}".strip()
                else:
                    verdict = "WATCH"
                    note = f"โซน {iz['type']} ({tf}) สถานะ {pre_st['status']} รอการยืนยันจากแท่งปิด"

                user_payload = {
                    "type": iz["type"],
                    "tf": tf,
                    "sub_type": iz["sub_type"],
                    "low": iz["low"],
                    "high": iz["high"],
                    "width_atr": round((iz["high"] - iz["low"]) / atr, 2),
                    "bias": bias,
                    "aligned": aligned,
                    "vp_in_va": vp_al,
                    "sweep": bool(iz.get("has_sweep")),
                    "displacement": bool(iz.get("has_displacement")),
                    "mss": bool(iz.get("has_mss")),
                    "status": pre_st["status"],
                }
                all_rows.append({
                    "split": "train" if i < split_idx else "test",
                    "type": iz["type"],
                    "verdict": verdict,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, separators=(",", ":"))},
                        {"role": "assistant", "content": json.dumps({"verdict": verdict, "note": note}, ensure_ascii=False, separators=(",", ":"))},
                    ],
                })

    # Balance DEMAND and SUPPLY in train
    train_rows = [r for r in all_rows if r["split"] == "train"]
    test_rows = [r for r in all_rows if r["split"] == "test"]
    dem = [r for r in train_rows if r["type"] == "DEMAND"]
    sup = [r for r in train_rows if r["type"] == "SUPPLY"]
    rng = random.Random(42)
    m = min(len(dem), len(sup))
    rng.shuffle(dem)
    rng.shuffle(sup)
    bal_train = dem[:m] + sup[:m]
    rng.shuffle(bal_train)
    log.info("Dataset ready: train=%d (DEMAND=%d, SUPPLY=%d), test=%d", len(bal_train), m, m, len(test_rows))
    return bal_train, test_rows


def load_jsonl_dataset(train_file: str, test_file: str) -> tuple[list[dict], list[dict]]:
    """Load v2 JSONL files (one 3-message list per line) into SFT rows.

    Each returned row has ``messages`` (the 3-message list) plus ``verdict``
    parsed from the assistant message, because the OOS accuracy check reads
    ``r["verdict"]`` and ``r["messages"][:2]`` while the trainer consumes
    ``r["messages"]``.
    """
    def _read(path: str) -> list[dict]:
        rows: list[dict] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                messages = json.loads(line)
                verdict = ""
                if isinstance(messages, list) and len(messages) >= 3:
                    try:
                        verdict = json.loads(messages[2]["content"]).get("verdict", "")
                    except (json.JSONDecodeError, KeyError, TypeError, IndexError):
                        verdict = ""
                rows.append({"messages": messages, "verdict": verdict})
        return rows

    return _read(train_file), _read(test_file)


def main() -> None:
    ap = argparse.ArgumentParser(description="Train Zone-Only LLM via Unsloth QLoRA (from v2 JSONL or regenerated MT5 data).")
    ap.add_argument("--train-file", default="datasets/zone_llm_train_v2.jsonl",
                    help="Train JSONL (3-message list per line). If both train/test files exist, they are used instead of build_dataset().")
    ap.add_argument("--test-file", default="datasets/zone_llm_test_v2.jsonl",
                    help="Test JSONL (3-message list per line).")
    args = ap.parse_args()

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    train_path = Path(args.train_file)
    test_path = Path(args.test_file)
    if not train_path.is_absolute():
        train_path = ROOT / train_path
    if not test_path.is_absolute():
        test_path = ROOT / test_path

    if train_path.exists() and test_path.exists():
        train_rows, test_rows = load_jsonl_dataset(str(train_path), str(test_path))
        log.info("Loaded v2 JSONL dataset: train=%d, test=%d", len(train_rows), len(test_rows))
    else:
        train_rows, test_rows = build_dataset()
        (OUT_DIR / "zone_llm_train.jsonl").write_text(
            "\n".join(json.dumps(r["messages"], ensure_ascii=False) for r in train_rows), encoding="utf-8"
        )
        (OUT_DIR / "zone_llm_test.jsonl").write_text(
            "\n".join(json.dumps(r["messages"], ensure_ascii=False) for r in test_rows), encoding="utf-8"
        )

    log.info("Loading Qwen3.5-0.8B in 4-bit via Unsloth...")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(BASE_MODEL),
        max_seq_length=512,
        dtype=None,
        load_in_4bit=True,
        local_files_only=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=32,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    def fmt_row(ex):
        txt = tokenizer.apply_chat_template(ex["messages"], tokenize=False, add_generation_prompt=False)
        return {"text": txt}

    train_ds = Dataset.from_list([{"messages": r["messages"]} for r in train_rows]).map(fmt_row)

    adapter_dir = BUILD_DIR / "adapter"
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train_ds,
        dataset_text_field="text",
        max_seq_length=512,
        dataset_num_proc=1,
        args=SFTConfig(
            per_device_train_batch_size=4,
            gradient_accumulation_steps=4,
            warmup_steps=10,
            num_train_epochs=2,
            learning_rate=2e-4,
            fp16=not is_bfloat16_supported(),
            bf16=is_bfloat16_supported(),
            logging_steps=10,
            optim="adamw_8bit",
            weight_decay=0.01,
            lr_scheduler_type="linear",
            seed=42,
            output_dir=str(BUILD_DIR / "ckpt"),
            report_to="none",
        ),
    )
    stats = trainer.train()
    peak_vram = torch.cuda.max_memory_reserved() / (1024 ** 3)
    log.info("Unsloth training complete! Loss=%.4f, Peak VRAM=%.3f GB", stats.training_loss, peak_vram)

    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    # Quick OOS Eval on 30 test samples
    FastLanguageModel.for_inference(model)
    eval_sample = test_rows[:30]
    correct = 0
    for r in eval_sample:
        prompt_txt = tokenizer.apply_chat_template(r["messages"][:2], tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text=[prompt_txt], return_tensors="pt").to("cuda")
        with torch.no_grad():
            out_ids = model.generate(**inputs, max_new_tokens=96, do_sample=False)
        gen = tokenizer.decode(out_ids[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True)
        if f'"verdict":"{r["verdict"]}"' in gen or f'"verdict": "{r["verdict"]}"' in gen:
            correct += 1
    acc = round(100.0 * correct / max(len(eval_sample), 1), 2)
    log.info("OOS Test Sample Accuracy (%d samples): %.2f%%", len(eval_sample), acc)

    # Free GPU before CPU merge
    del model, trainer
    torch.cuda.empty_cache()

    merged_dir = BUILD_DIR / "merged_hf"
    merged_dir.mkdir(parents=True, exist_ok=True)
    base = Qwen3_5ForConditionalGeneration.from_pretrained(str(BASE_MODEL), dtype=torch.bfloat16, device_map="cpu", local_files_only=True)
    peft_m = PeftModel.from_pretrained(base, str(adapter_dir), local_files_only=True)
    merged = peft_m.merge_and_unload()
    merged.save_pretrained(str(merged_dir), safe_serialization=True)
    AutoTokenizer.from_pretrained(str(adapter_dir), local_files_only=True).save_pretrained(str(merged_dir))

    modelfile = BUILD_DIR / "Modelfile"
    modelfile.write_text(
        f'FROM {merged_dir}\n'
        f'SYSTEM {SYSTEM_PROMPT}\n'
        'PARAMETER num_ctx 2048\n'
        'PARAMETER temperature 0\n',
        encoding="utf-8",
    )
    res = subprocess.run(["ollama", "create", "xauusd-zone-llm", "-f", str(modelfile)], capture_output=True, text=True)
    log.info("Ollama create exit=%d stdout=%s stderr=%s", res.returncode, res.stdout.strip(), res.stderr.strip())

    summary = {
        "train_samples": len(train_rows),
        "test_samples": len(test_rows),
        "train_loss": round(float(stats.training_loss), 4),
        "peak_vram_gb": round(peak_vram, 3),
        "oos_eval_30_acc_pct": acc,
        "ollama_model": "xauusd-zone-llm:latest",
        "ollama_create_rc": res.returncode,
    }
    (OUT_DIR / "unsloth_zone_llm_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
