"""Shared helpers for the free fine-tuning pipeline (PEFT/LoRA + TRL). No paid services are used."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

DEFAULT_BASE = "Qwen/Qwen2.5-1.5B-Instruct"  # small, multilingual, Apache-2.0; runs on a free Colab T4 or 6 GB GPU


def load_jsonl(path: str) -> List[Dict]:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise SystemExit(f"{path} is empty: export more expert-reviewed data from the platform first")
    return rows


def base_args(description: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--data", required=True, help="JSONL exported from /api/projects/{id}/training-data")
    ap.add_argument("--base-model", default=DEFAULT_BASE)
    ap.add_argument("--output", required=True, help="Directory for the LoRA adapter")
    ap.add_argument("--epochs", type=float, default=3.0)
    ap.add_argument("--max-steps", type=int, default=-1, help="Override epochs (useful for smoke tests)")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--batch-size", type=int, default=1)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-length", type=int, default=2048)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--init-adapter", default=None, help="Continue from an existing adapter (e.g. SFT before DPO)")
    return ap


def lora_config(args, task_type: str = "CAUSAL_LM"):
    from peft import LoraConfig
    return LoraConfig(r=args.lora_r, lora_alpha=args.lora_alpha, lora_dropout=0.05, task_type=task_type,
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])


def precision_kwargs() -> Dict:
    import torch
    if torch.cuda.is_available():
        return {"bf16": True, "fp16": False} if torch.cuda.is_bf16_supported() else {"bf16": False, "fp16": True}
    return {"bf16": False, "fp16": False}  # TRL defaults to bf16, which fails on CPU


def write_card(output: str, kind: str, args, n: int) -> None:
    Path(output).mkdir(parents=True, exist_ok=True)
    (Path(output) / "indopsyche_training.json").write_text(json.dumps({
        "kind": kind, "base_model": args.base_model, "records": n, "epochs": args.epochs, "max_steps": args.max_steps,
        "lr": args.lr, "lora_r": args.lora_r, "init_adapter": args.init_adapter,
        "usage": f"INDOPSYCHE_LLM_PROVIDER=transformers INDOPSYCHE_HF_MODEL={args.base_model} "
                 f"INDOPSYCHE_HF_ADAPTER_PATH={output}",
    }, indent=2), encoding="utf-8")
