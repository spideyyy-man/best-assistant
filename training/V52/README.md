# JARVIS V5.2 — CLI-first assistant pilot

This package continues the verified V4 supervised adapter, not the lost V5 adapter. It is an experimental 1.5B Qwen-based LoRA pilot, not a production assistant. It never operates real accounts, desktop tools or user data.

## Run in WSL Ubuntu

1. Download `JARVIS_V52_Colab_Pilot.zip` to Windows Downloads.
2. Extract into a new subdirectory of the existing training directory:

```bash
cd "/mnt/d/spideyy/Automation and Agents/Jarvis/training"
python3 -m zipfile -e /mnt/c/Users/GOD/Downloads/JARVIS_V52_Colab_Pilot.zip V52
cd V52
python3 V52_Assistant_Lab.py check --v4 /mnt/c/Users/GOD/Downloads/jarvis_v4_warmup.zip
colab sessions
```

3. If no other session is active, create the dedicated T4 (once):

```bash
colab new -s jarvis-v52 --gpu T4
```

4. Run the launcher. It requires the existing `colab_transfer.py` in the parent directory.

```bash
set -o pipefail
python3 -u V52_Launch.py --transfer ../colab_transfer.py --budget-cu 5 | tee -a V52_Run.log
```

Use `--max-stage 1` for a one-stage smoke test if desired. The launcher stops the dedicated GPU after that verified backup. Default is eight stages. The five-CU guard checks balance between stages; it is approximate, per invocation, and cannot cap charges while a stage is running. Never run two launchers or browser training in parallel.

## Recovery

Local backups: `C:\Users\GOD\Downloads\jarvis_v52_checkpoints\stage_01.zip` ... `stage_08.zip`, followed by `evaluation.zip`. Each contains a manifest; each new stage is linked to the SHA256 of its input. Download and verification must succeed before a new stage starts. Local backups must not be renamed or modified. The optimizer is intentionally reset on every 16-update stage; resuming preserves the adapter, not optimizer moments.

If the launcher fails, inspect `colab status -s jarvis-v52`. If still idle, run the same launcher command (do NOT create another session). A complete remote archive is recovered without repeating training. If the remote run failed before finishing the archive, the launcher deliberately refuses to overwrite existing stage work. After inspecting the error, use `--retry-incomplete` to preserve incomplete files under a timestamp and rerun that stage. If the runtime expired, create a new dedicated session only after confirming no other session is active; the launcher resumes from the last verified local stage. If the final evaluation ZIP is present but GPU termination failed, inspect sessions and stop the dedicated idle session yourself. If a launch fails, the GPU may remain allocated to allow recovery; do not leave it unattended. The local lock protects against concurrent runs; only remove a stale lock after verifying that no launcher is running.

## Experiment

2,400 generated training rows (512 are used in the fixed 128-update pilot); 20 training mechanisms, 79 development, 78 same-generator test, 80 transfer rows across 8 separately authored task-combination types. Exact cross-split duplicates are removed; semantic similarity and template shortcuts remain possible. Answer letters are balanced in the training and transfer sets. All tasks are fictional. Short worked explanations are supervised; no intermediate reward or RL. The constrained next-token A/B/C/D comparison avoids JSON parse penalties; a separate free-generation sample measures answer accuracy and format. This is not unrestricted real-world reasoning or public leaderboard scoring. Base Qwen, V4 and V5.2 use the same prompts; the final checkpoint is fixed, not picked using test results. A preliminary dev gate requires +5 percentage points over both baselines. Public benchmark retention, true tool execution, broader structural generalization and safety require additional evaluation. No coding specialization or pruning.

The final stage checkpoint is backed up before the final evaluation. Per-stage checkpointing reduces loss to at most the current unbacked segment, but an expired remote runtime cannot be recovered if its ZIP was never downloaded.

## Tests completed here

CPU generation, reproducibility, prompt deduplication, answer balance, syntax compilation, local mock archive-chain checks, invalid parent/stage rejection, and subprocess output forwarding. The actual V4 archive, Colab CLI connectivity, transfer helper, GPU model loading, optimizer, training and final scores were not tested in this environment. Use the CPU preflight on your PC first.

The included notebook is a portable reference/preflight notebook with the exact training code embedded. The staged CLI launcher is the supported training route; do not also execute GPU training in a notebook. Its first code cell only writes the script, and its second runs the CPU dataset check.
