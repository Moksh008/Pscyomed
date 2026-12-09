"""Stage 3 (PRD §19): learned reward model trained on expert preference pairs (Bradley-Terry objective).

    python -m training.reward_model --data project_1_dpo.jsonl --output adapters/rm-v1
    python -m training.reward_model --score adapters/rm-v1 --data project_1_dpo.jsonl   # pairwise accuracy

The learned reward complements the transparent heuristic reward engine; compare both against expert ratings in
the Experiments dashboard before relying on it (reward hacking risk, PRD §49).
"""
import json

from training.common import base_args, load_jsonl, lora_config, precision_kwargs, write_card


def _flatten(messages):
    return "\n".join(f"{m['role']}: {m['content']}" for m in messages)


def train(args) -> None:
    from datasets import Dataset
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    from trl import RewardConfig, RewardTrainer

    rows = load_jsonl(args.data)
    data = [{"chosen": r["prompt"] + r["chosen"], "rejected": r["prompt"] + r["rejected"]} for r in rows]
    tok = AutoTokenizer.from_pretrained(args.base_model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForSequenceClassification.from_pretrained(args.base_model, num_labels=1)
    model.config.pad_token_id = tok.pad_token_id
    config = RewardConfig(output_dir=args.output, num_train_epochs=args.epochs, max_steps=args.max_steps,
                          learning_rate=args.lr if args.lr != 2e-4 else 1e-4,
                          per_device_train_batch_size=args.batch_size, gradient_accumulation_steps=args.grad_accum,
                          max_length=args.max_length, logging_steps=1, save_strategy="no", report_to=[],
                          **precision_kwargs())
    trainer = RewardTrainer(model=model, args=config, train_dataset=Dataset.from_list(data), processing_class=tok,
                            peft_config=lora_config(args, task_type="SEQ_CLS"))
    trainer.train()
    trainer.save_model(args.output)
    tok.save_pretrained(args.output)
    write_card(args.output, "reward_model", args, len(data))
    print(f"Saved reward model adapter to {args.output}")


def score(args) -> None:
    import torch
    from peft import AutoPeftModelForSequenceClassification
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.score)
    model = AutoPeftModelForSequenceClassification.from_pretrained(args.score, num_labels=1).eval()
    model.config.pad_token_id = tok.pad_token_id

    def r(msgs):
        text = tok.apply_chat_template(msgs, tokenize=False)
        with torch.inference_mode():
            return model(**tok(text, return_tensors="pt", truncation=True, max_length=args.max_length)).logits[0, 0].item()

    rows = load_jsonl(args.data)
    correct = sum(r(x["prompt"] + x["chosen"]) > r(x["prompt"] + x["rejected"]) for x in rows)
    print(json.dumps({"pairs": len(rows), "pairwise_accuracy": round(correct / len(rows), 3)}))


def main() -> None:
    ap = base_args(__doc__)
    ap.add_argument("--score", default=None, help="Evaluate a trained reward model instead of training")
    for a in ap._actions:
        if a.dest == "output":
            a.required = False
    args = ap.parse_args()
    if args.score:
        score(args)
    else:
        if not args.output:
            ap.error("--output is required for training")
        train(args)


if __name__ == "__main__":
    main()
