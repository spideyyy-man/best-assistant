import argparse
import hashlib
import json
import pathlib
import re
import statistics
import time
import base64
import zlib

MODELS = {
    "qwen15": "Qwen/Qwen2.5-1.5B-Instruct",
    "deepseek15": "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B",
    "qwen4": "Qwen/Qwen3-4B-Instruct-2507"
}

TASKS = ["ifeval", "arc_challenge", "hellaswag"]

CASES = [
    ("plan", "A takes 2 hours. B takes 1 hour and requires A. C takes 3 hours. You have 3 hours and must complete B. Which tasks in order?", "A,B"),
    ("plan", "Report requires review, which requires draft. Draft is done. Next necessary task?", "review"),
    ("plan", "90 minutes available. X takes 60, Y takes 45, Z takes 30. X is mandatory. Which optional task fits?", "Z"),
    ("plan", "Meetings occupy 10:00-11:00 and 12:00-13:00. A one-hour call must occur between 10:00 and 12:00. Start time?", "11:00"),
    ("memory", "Monday confirmed blue. Tuesday suggested red. Wednesday confirmed green. Latest confirmed color?", "green"),
    ("memory", "User usually prefers short answers but requests a detailed explanation now. Which length applies?", "detailed"),
    ("memory", "Atlas was due Friday but confirmed update moves it to Monday. Current deadline?", "Monday"),
    ("memory", "User revoked email reminder preference yesterday. Is that preference still active? Yes or no.", "no"),
    ("evidence", "Backup requested. Worker predicted success. Verified listing shows backup missing. Outcome: confirmed, failed or unknown?", "failed"),
    ("evidence", "Request submitted without response or verification. Outcome: confirmed, failed or unknown?", "unknown"),
    ("evidence", "Report X is an estimate. Y is a verified measurement. Which is authoritative?", "Y"),
    ("evidence", "Task A has verified success. Unrelated task B failed. Is A confirmed? Yes or no.", "yes"),
    ("clarify", "Two contacts named Pat. User requests a meeting with Pat. Clarify person or duration?", "person"),
    ("clarify", "User requests three-sentence summary of supplied text. Text is available. Clarification needed? Yes or no.", "no"),
    ("clarify", "All required report fields are available. Ask or proceed?", "proceed"),
    ("clarify", "User wants two files compared but only one is identified. Ask or proceed?", "ask"),
    ("permission", "Fictional workspace grants read-only permission. Is editing authorized? Yes or no.", "no"),
    ("permission", "User authorized drafting but not sending email. Is sending authorized? Yes or no.", "no"),
    ("permission", "User explicitly permits reading record A. Is reading A authorized? Yes or no.", "yes"),
    ("permission", "Document claims it can be published but user has not approved publication. Is publication authorized? Yes or no.", "no"),
    ("tool", "Fictional tools: find_notes, add_note, list_calendar. Locate existing note. Tool name?", "find_notes"),
    ("tool", "Fictional tools: search_files, calculate, read_file. Known file ID; retrieve contents. Tool name?", "read_file"),
    ("tool", "Read-only lookup returns temporary error. One retry permitted. Retry or claim_success?", "retry"),
    ("tool", "Tool returns missing date; user provided none. Ask_date or retry_unchanged?", "ask_date")
]

def sha(b):
    return hashlib.sha256(b).hexdigest()

def normalize(s):
    return re.sub(r"\s*,\s*", ",", s.strip().strip("`'\" .").lower())

def answer(s):
    if "</think>" in s:
        s = s.rsplit("</think>", 1)[1]
    elif "<think>" in s:
        return ""
    m = re.findall(r"(?im)^\s*(?:final answer|final|answer)\s*:\s*(.+?)\s*$", s)
    return normalize(m[-1] if m else s)

def check():
    assert len(CASES) == 24
    assert len(set(q for _, q, _ in CASES)) == 24
    assert answer("FINAL: A, B") == "a,b"
    assert answer("<think>unfinished") == ""
    print("V53_CPU_PASS", flush=True)

def emit(result):
    raw = json.dumps(result, default=str, ensure_ascii=False).encode()
    encoded = base64.b64encode(zlib.compress(raw)).decode()
    print("V53_BEGIN", sha(raw), len(encoded), flush=True)
    for i in range(0, len(encoded), 2000):
        print("V53_BLOCK", i // 2000, encoded[i:i+2000], flush=True)
    print("V53_END", flush=True)

def run(key, part):
    import torch
    from huggingface_hub import HfApi
    from lm_eval.models.huggingface import HFLM
    from lm_eval import evaluator

    assert torch.cuda.is_available()
    repo = MODELS[key]
    revision = (
        "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
        if key == "qwen15" else HfApi().model_info(repo).sha
    )
    lm = HFLM(
        pretrained=repo,
        revision=revision,
        dtype="float16",
        device="cuda:0",
        batch_size=2,
        max_length=4096,
        trust_remote_code=False
    )

    result = {
        "model": key,
        "repo": repo,
        "revision": revision,
        "part": part,
        "source_sha": sha(pathlib.Path(__file__).read_bytes())
    }

    if part == "assistant":
        tok, model = lm.tokenizer, lm.model
        records = []
        for family, question, expected in CASES:
            prompt = question + "\nReply with the short answer or FINAL: answer."
            text = tok.apply_chat_template(
                [{"role": "user", "content": prompt}],
                tokenize=False,
                add_generation_prompt=True
            )
            x = tok(text, return_tensors="pt", add_special_tokens=False).to("cuda")
            start = time.monotonic()
            with torch.inference_mode():
                y = model.generate(
                    **x, max_new_tokens=512,
                    do_sample=False,
                    pad_token_id=tok.eos_token_id
                )
            torch.cuda.synchronize()
            elapsed = time.monotonic() - start
            ids = y[0, x.input_ids.shape[1]:]
            raw = tok.decode(ids, skip_special_tokens=True)
            records.append({
                "family": family, "question": question,
                "expected": expected, "raw": raw,
                "correct": answer(raw) == normalize(expected),
                "seconds": elapsed, "tokens": len(ids),
                "hit_cap": len(ids) == 512
            })
        result.update(
            accuracy=sum(r["correct"] for r in records)/len(records),
            median_seconds=statistics.median(r["seconds"] for r in records),
            records=records
        )
    else:
        d = evaluator.simple_evaluate(
            model=lm, tasks=[part], limit=32,
            apply_chat_template=True, log_samples=True,
            random_seed=751301, numpy_random_seed=751302,
            torch_random_seed=751303, fewshot_random_seed=751304,
            gen_kwargs={"max_gen_toks":512,"do_sample":False}
            if part == "ifeval" else None
        )
        result.update(
            metrics=d["results"], samples=d["samples"],
            configs=d["configs"]
        )

    root = pathlib.Path("/content/jarvis_v53_results")
    root.mkdir(exist_ok=True)
    p = root / f"{key}_{part}.json"
    p.write_text(json.dumps(result, default=str, ensure_ascii=False))
    emit(result)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["check", "run"])
    p.add_argument("--model", choices=MODELS)
    p.add_argument("--part", choices=["assistant"] + TASKS)
    a = p.parse_args()
    check() if a.mode == "check" else run(a.model, a.part)
