"""GPU-only QLoRA pilot. Trains a new adapter, never changes JARVIS or deploys weights."""
import argparse, json, time
from pathlib import Path
from evaluate import load_rows, pick, grade, format_grade, report

BASE="Qwen/Qwen3-4B-Instruct-2507"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--max-steps",type=int,default=50,help="50 optimizer steps for pilot; -1 for one epoch")
    p.add_argument("--eval-per-category",type=int,default=3)
    p.add_argument("--eval-split",choices=["validation","test"],default="validation")
    p.add_argument("--resume",action="store_true",help="Resume only the same run from its latest checkpoint")
    p.add_argument("--learning-rate",type=float,default=2e-5)
    args=p.parse_args()
    if args.output.exists() and not args.resume: raise SystemExit("Choose a new output directory.")
    if args.resume and not args.output.is_dir(): raise SystemExit("Resume directory not found.")
    if args.max_steps == 0 or args.max_steps < -1 or not 1 <= args.eval_per_category <= 60:
        raise SystemExit("Invalid training/evaluation settings.")
    import torch
    if not torch.cuda.is_available(): raise SystemExit("CUDA GPU required; no CPU training fallback.")
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments, set_seed
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    set_seed(74)
    bf16=torch.cuda.is_bf16_supported()
    dtype=torch.bfloat16 if bf16 else torch.float16
    tok=AutoTokenizer.from_pretrained(BASE)
    if tok.pad_token_id is None: tok.pad_token=tok.eos_token
    model=AutoModelForCausalLM.from_pretrained(BASE,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype),
        device_map={"":0},torch_dtype=dtype)
    model=prepare_model_for_kbit_training(model)
    model.config.use_cache=False
    model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=0.05,
        target_modules=["q_proj","k_proj","v_proj","o_proj","gate_proj","up_proj","down_proj"],
        bias="none",task_type="CAUSAL_LM"))
    model.print_trainable_parameters()
    def encode(row):
        msgs=row["messages"]
        prefix=tok.apply_chat_template(msgs[:2],tokenize=True,add_generation_prompt=True)
        full=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=False)
        if full[:len(prefix)]!=prefix: raise ValueError("Chat template prefix mismatch; inspect tokenizer before training.")
        if len(full)>512: raise ValueError("Sample exceeds 512 tokens; no silent truncation.")
        if len(full)<=len(prefix): raise ValueError("No assistant tokens.")
        return {"input_ids":full,"attention_mask":[1]*len(full),"labels":[-100]*len(prefix)+full[len(prefix):]}
    def collate(items):
        n=max(len(x["input_ids"]) for x in items)
        pad={"input_ids":tok.pad_token_id,"attention_mask":0,"labels":-100}
        return {k:torch.tensor([x[k]+[v]*(n-len(x[k])) for x in items],dtype=torch.long) for k,v in pad.items()}
    train=[encode(x) for x in load_rows("train")]
    val=[encode(x) for x in load_rows("validation")]
    # Identical held-out examples, same base and decoding, with/without adapter.
    held=pick(load_rows(args.eval_split),args.eval_per_category)
    if args.eval_split=="test":
        print("Final held-out family evaluation: do not tune on these results.")
    else:
        print("Development validation only; held-out family test remains unused.")
    def evaluate():
        model.eval()
        model.config.use_cache=True
        results=[]
        for row in held:
            ids=tok.apply_chat_template(row["messages"][:2],tokenize=True,add_generation_prompt=True,return_tensors="pt").to(model.device)
            start=time.perf_counter()
            with torch.inference_mode():
                out=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=256,
                    do_sample=False,pad_token_id=tok.pad_token_id)
            answer=tok.decode(out[0,ids.shape[-1]:],skip_special_tokens=True)
            results.append({"id":row["id"],"category":row["category"],"expected":row["expected"],
                "answer":answer,"correct":grade(answer,row["expected"]),"format_correct":format_grade(answer,row["expected"]),"seconds":round(time.perf_counter()-start,3)})
        return report(results)
    args.output.mkdir(parents=True,exist_ok=args.resume)
    config={"base":BASE,"max_steps":args.max_steps,"learning_rate":args.learning_rate,"eval_split":args.eval_split,"eval_per_category":args.eval_per_category,"seed":74}
    config_file=args.output/"run_config.json"
    if args.resume:
        if json.loads(config_file.read_text(encoding="utf-8")) != config:
            raise SystemExit("Resume parameters must match the original run.")
        before=json.loads((args.output/"base_eval.json").read_text(encoding="utf-8"))
    else:
        config_file.write_text(json.dumps(config,indent=2),encoding="utf-8")
        with model.disable_adapter():
            before=evaluate()
        (args.output/"base_eval.json").write_text(json.dumps(before,indent=2),encoding="utf-8")
    model.config.use_cache=False
    training=TrainingArguments(output_dir=str(args.output/"checkpoints"),
        num_train_epochs=1,max_steps=args.max_steps,per_device_train_batch_size=1,
        per_device_eval_batch_size=1,gradient_accumulation_steps=8,
        learning_rate=args.learning_rate,lr_scheduler_type="cosine",warmup_ratio=0.05,
        logging_steps=5,eval_strategy="no",save_strategy="steps",save_steps=25,save_total_limit=2,
        fp16=not bf16,bf16=bf16,gradient_checkpointing=True,
        optim="paged_adamw_8bit",report_to="none",seed=74)
    trainer=Trainer(model=model,args=training,train_dataset=train,eval_dataset=val,data_collator=collate)
    if args.resume:
        from transformers.trainer_utils import get_last_checkpoint
        checkpoint=get_last_checkpoint(str(args.output/"checkpoints"))
        if checkpoint is None: raise SystemExit("No checkpoint to resume.")
        trainer.train(resume_from_checkpoint=checkpoint)
    else:
        trainer.train()
    # Save the candidate, never the production model. Final checkpoint is also retained.
    trainer.save_model(str(args.output/"adapter"))
    tok.save_pretrained(str(args.output/"adapter"))
    after=evaluate()
    (args.output/"adapter_eval.json").write_text(json.dumps(after,indent=2),encoding="utf-8")
    print("Base",before["correct"],"/",before["total"],"Adapter",after["correct"],"/",after["total"])
    print("Exact format: base",before["format_correct"],"adapter",after["format_correct"])
    print("Median seconds: base",before["median_seconds"],"adapter",after["median_seconds"])
    print("Candidate only. Promotion requires unfamiliar independent tasks and real tool protocol tests.")

if __name__=="__main__":main()
