# JARVIS reasoning V2
Fresh Qwen/Qwen3-4B-Instruct-2507 QLoRA candidate; do not resume V1.
6,000 training examples, 600 development validation examples, 600 held-out structural variants.
Ten balanced categories. Synthetic templates are not an independent external benchmark.
Each final answer is checked by a separate parser/calculation routine. Exact format is scored separately from accepted answer content. Actual reasoning explanations are not comprehensively graded.
V1 had two false-negative arithmetic grades; corrected answer-content score base 12/12, adapter 9/12. V1 archive is unchanged.

## Run
Use a CUDA GPU, e.g. T4 in Colab. Upload the notebook and this archive. The notebook starts a fresh 50-step pilot at 2e-5, rank 16, 4-bit NF4, gradient accumulation 8. Development evaluation: 3 examples per category, 30 total. This is a small pilot, not a full epoch.
After reviewing development results, choose whether to run a full epoch fresh from base (750 optimizer steps with batch size 1 and accumulation 8). Use the held-out test only for the final comparison, not iterative tuning. All 600 final test examples can take substantial GPU time. Checkpoint every 25 optimizer steps; retain two. Resume with the same arguments and --resume when the run directory and checkpoint still exist. Colab runtime storage can disappear; download checkpoint archives when needed. The script does not automatically mount Drive.
## Promotion
No automatic deployment. Require wider independent math, coding and language evaluation, real function-call format and tool authorization tests in a sandbox, and accuracy retention by category. The planning/tool-selection exercises are text-only, not real tool integration tests. Keep original model and V1. GPU training, package compatibility and improvement are not yet validated.
