# Best Assistant ? JARVIS training lab

Historical training and evaluation workspace for the JARVIS assistant.

## Contents

- Training notebooks and Python scripts for the reasoning and cognitive-core experiments.
- Reasoning v1/v2 datasets, splits and archives.
- V3?V5.3 evaluation and launcher artifacts.
- V6, V6.2, V6.3 and V6.4 assistant protocol experiments, run logs and available reports.
- Benchmark integrity protocol, GPU preflight, checkpoint and transfer utilities.

The training directory preserves the historical structure. Some launchers assume the original Windows/WSL directory layout and authenticated Colab CLI. Review those paths and dependencies before executing. No credentials or model weights are intentionally included. Do not commit credentials or private data.

## Evaluation limitations

The V6.x suite is a synthetic development benchmark; it is not an independent external benchmark. V6.3 and V6.4 are execution-protocol/decoding experiments, not evidence of updated model weights. Reports should be interpreted alongside invalid-action and unauthorized-attempt counts and regression results.

See training/BENCHMARK_INTEGRITY_PROTOCOL.md for the benchmark protocol and the individual version run directories for saved reports.

