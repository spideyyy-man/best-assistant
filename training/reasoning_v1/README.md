# JARVIS reasoning curriculum v1

Base: Qwen/Qwen3-4B-Instruct-2507. The local Ollama alias jarvis-model was verified to share the weight reference with the installed 4B Instruct 2507 tag. The training script uses the upstream Hugging Face base, not the GGUF file.

This is a small supervised fine-tuning pilot, not a reproduction of frontier-model pretraining or RL. Examples are original deterministic math, logic, data, evidence and Python reasoning exercises, with concise solution explanations and checked final answers. No real user memories or private project contents are included.

## Files
- generate_dataset.py: reproducible 1,200 train / 120 validation / 120 test examples.
- train.jsonl, validation.jsonl, test.jsonl: separate prompt sets, disjoint numeric ranges; common templates.
- evaluate.py: local text-only Ollama baseline. Scores exact final-answer format, not full reasoning quality.
- train_qlora.py: GPU-only 4-bit LoRA pilot with assistant-only labels; before/after held-out evaluation; adapter is separate from production.
- requirements.txt: install into an isolated GPU notebook/environment, not the JARVIS runtime.

## GPU notebook (e.g. Colab with an allocated CUDA GPU)
Upload/extract the reasoning_v1.zip archive in your notebook. Change to the extracted directory and run:
    pip install -r requirements.txt
    python train_qlora.py --output pilot_run --max-steps 20
Then, if the smoke pilot succeeds and you have available GPU time:
    python train_qlora.py --output full_run --max-steps -1 --eval-per-category 20

Download adapter and evaluation reports after training. The script checks CUDA, does not modify production, and does not upload any private data. Package compatibility, VRAM and actual training are not yet verified on a GPU. Training may use considerable compute and model downloads; do not run it on the low-space project drive.

## Promotion gate
Compare base versus adapter on the entire held-out set and independently authored unfamiliar tasks. Check general instruction following, tool-call compatibility, refusals and approval boundaries, and latency. A better training loss or template score does not alone justify deployment. Keep original model, tokenizer, and existing authorization path intact. No automatic model deployment. Adapter must match exact base and conversion format before using it with Ollama.

References:
https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507
https://huggingface.co/docs/peft/developer_guides/quantization
https://huggingface.co/docs/transformers/main/chat_templating
