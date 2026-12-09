"""Stage 1 (PRD §19): supervised fine-tuning with LoRA on expert-approved adaptations.

    python -m training.sft_lora --data project_1_sft.jsonl --output adapters/sft-v1
"""
from training.common import base_args, load_jsonl, lora_config, precision_kwargs, write_card


def main() -> None:
    args = base_args(__doc__).parse_args()
    from datasets import Dataset
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    rows = [{"messages": r["messages"]} for r in load_jsonl(args.data)]
    tok = AutoTokenizer.from_pretrained(args.base_model)
    config = SFTConfig(output_dir=args.output, num_train_epochs=args.epochs, max_steps=args.max_steps,
                       learning_rate=args.lr, per_device_train_batch_size=args.batch_size,
                       gradient_accumulation_steps=args.grad_accum, max_length=args.max_length,
                       assistant_only_loss=False, completion_only_loss=None, logging_steps=1, save_strategy="no",
                       report_to=[], **precision_kwargs())
    model = args.base_model
    peft_config = lora_config(args)
    if args.init_adapter:
        from peft import PeftModel
        from transformers import AutoModelForCausalLM
        model = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(args.base_model), args.init_adapter,
                                          is_trainable=True)
        peft_config = None
    trainer = SFTTrainer(model=model, args=config, train_dataset=Dataset.from_list(rows), processing_class=tok,
                         peft_config=peft_config)
    trainer.train()
    trainer.save_model(args.output)
    write_card(args.output, "sft", args, len(rows))
    print(f"Saved LoRA adapter to {args.output}")


if __name__ == "__main__":
    main()
