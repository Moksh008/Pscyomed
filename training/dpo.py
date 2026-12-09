"""Stage 2 (PRD §19): Direct Preference Optimization with LoRA on expert preference pairs.

    python -m training.dpo --data project_1_dpo.jsonl --output adapters/dpo-v1 [--init-adapter adapters/sft-v1]

The reference policy is the frozen base (or SFT) model: TRL disables the LoRA adapter to compute reference
log-probabilities, so no second model copy is held in memory.
"""
from training.common import base_args, load_jsonl, lora_config, precision_kwargs, write_card


def main() -> None:
    ap = base_args(__doc__)
    ap.add_argument("--beta", type=float, default=0.1)
    args = ap.parse_args()
    from datasets import Dataset
    from peft import PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import DPOConfig, DPOTrainer

    rows = [{"prompt": r["prompt"], "chosen": r["chosen"], "rejected": r["rejected"]} for r in load_jsonl(args.data)]
    tok = AutoTokenizer.from_pretrained(args.base_model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    base = AutoModelForCausalLM.from_pretrained(args.base_model)
    if args.init_adapter:
        model = PeftModel.from_pretrained(base, args.init_adapter, is_trainable=True)
    else:
        model = get_peft_model(base, lora_config(args))
    config = DPOConfig(output_dir=args.output, num_train_epochs=args.epochs, max_steps=args.max_steps,
                       learning_rate=args.lr if args.lr != 2e-4 else 5e-6, per_device_train_batch_size=args.batch_size,
                       gradient_accumulation_steps=args.grad_accum, max_length=args.max_length, beta=args.beta,
                       logging_steps=1, save_strategy="no", report_to=[], **precision_kwargs())
    trainer = DPOTrainer(model=model, ref_model=None, args=config, train_dataset=Dataset.from_list(rows),
                         processing_class=tok)
    trainer.train()
    trainer.save_model(args.output)
    write_card(args.output, "dpo", args, len(rows))
    print(f"Saved DPO LoRA adapter to {args.output}")


if __name__ == "__main__":
    main()
