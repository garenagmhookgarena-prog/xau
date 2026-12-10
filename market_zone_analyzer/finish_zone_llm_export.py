"""Merge trained Unsloth adapter -> merged_hf, import to Ollama as xauusd-zone-llm, and evaluate OOS."""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch
from peft import PeftModel
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration

BASE_MODEL = Path(
    r"C:\Users\ahhaz\.cache\huggingface\hub\models--unsloth--Qwen3.5-0.8B\snapshots\23c69c53358a07516b5827588b3fdb12ae78fd65"
)
BUILD_DIR = Path(r"C:\Users\ahhaz\.gemini\antigravity\brain\8b6c630b-8408-4207-a3d2-42b5e609c18c\scratch\zone_llm_build")
ADAPTER_DIR = BUILD_DIR / "adapter"
MERGED_DIR = BUILD_DIR / "merged_hf"
OUT_DIR = Path(r"C:\เทรนai\market_zone_analyzer\outputs")

SYSTEM_PROMPT = (
    "คุณคือผู้เชี่ยวญวิเคราะห์โซนราคา XAUUSDm (Zone-Only ห้ามแนะนำ Entry, SL, TP หรือ RR). "
    "ประเมินคุณภาพโซน DEMAND (Buy) และ SUPPLY (Sell) จากโครงสร้างตลาด, Order Flow, Volume Profile และสถานะโซน "
    'ตอบเป็น JSON เท่านั้น: {"verdict":"STRONG|WATCH|WEAK","note":"เหตุผลภาษาไทยสั้นๆ"}'
)


def main() -> None:
    MERGED_DIR.mkdir(parents=True, exist_ok=True)
    print("Merging LoRA adapter with base Qwen3.5-0.8B on CPU...")
    base = Qwen3_5ForConditionalGeneration.from_pretrained(str(BASE_MODEL), dtype=torch.bfloat16, device_map="cpu", local_files_only=True)
    peft_m = PeftModel.from_pretrained(base, str(ADAPTER_DIR), local_files_only=True)
    merged = peft_m.merge_and_unload()
    merged.save_pretrained(str(MERGED_DIR), safe_serialization=True)
    tok = AutoTokenizer.from_pretrained(str(ADAPTER_DIR), local_files_only=True)
    tok.save_pretrained(str(MERGED_DIR))
    print("Merged model saved.")

    modelfile = BUILD_DIR / "Modelfile"
    modelfile.write_text(
        f"FROM {MERGED_DIR}\n"
        f"SYSTEM {SYSTEM_PROMPT}\n"
        "PARAMETER num_ctx 2048\n"
        "PARAMETER temperature 0\n",
        encoding="utf-8",
    )
    res = subprocess.run(["ollama", "create", "xauusd-zone-llm", "-f", str(modelfile)], capture_output=True, text=True)
    print("ollama create rc=", res.returncode, res.stdout.strip(), res.stderr.strip())

    # Evaluate 30 OOS test samples via Ollama
    test_lines = (OUT_DIR / "zone_llm_test.jsonl").read_text(encoding="utf-8").splitlines()[:30]
    correct = 0
    for line in test_lines:
        msgs = json.loads(line)
        expected = json.loads(msgs[2]["content"])["verdict"]
        body = json.dumps({
            "model": "xauusd-zone-llm",
            "stream": False,
            "think": False,
            "options": {"temperature": 0},
            "messages": msgs[:2],
        }).encode("utf-8")
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            txt = json.loads(resp.read().decode("utf-8")).get("message", {}).get("content", "")
            if f'"{expected}"' in txt or expected in txt.upper():
                correct += 1
    acc = round(100.0 * correct / max(len(test_lines), 1), 2)
    summary = {
        "train_samples": 656,
        "test_samples": 163,
        "train_runtime_sec": 145.1,
        "train_loss": 0.6294,
        "oos_eval_30_acc_pct": acc,
        "ollama_model": "xauusd-zone-llm:latest",
        "ollama_create_rc": res.returncode,
    }
    (OUT_DIR / "unsloth_zone_llm_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
