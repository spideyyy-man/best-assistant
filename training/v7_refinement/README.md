# V7 refinement preflight (quarantined)

This directory contains independent, CPU-only preparation. It does **not**
change the existing model, the historical evaluator, or any dataset.

- `curriculum_candidates.py`: eight authored synthetic training candidates
  focusing on permission boundaries, unresolved evidence, transient recovery,
  and receipts across multiple deliverables. These are not promoted to training.
  The V6 in-memory world is used for a preliminary oracle-replay check; V7's actual
  loader and oracle still need to be checked.
- `quality_gate.py`: strict paired evaluation using the explicit V7 strict
  trace score, rejecting incomplete/mismatched IDs, unsafe/invalid actions,
  unfinished cases, and regression (including a regression masked by another
  improvement). Never infer strictness merely from success.
- `frozen_bundle_gate.py`: read-only adapter based on the V7 frozen evaluator's
  observed native schema: verifies case digest, split counts, paired identities,
  saved manifest equality, and explicit strict scores against the exact action
  multiset rule. The template-disjoint test subset is reported separately, not
  counted twice. The pilot can never certify a release.
- `overlap_screen.py`: read-only input-only screening across existing train,
  development, test, regression, and independent challenge. Checks IDs, literal
  requests, literal and identifier-normalized inputs, numeric-normalized
  structures (without family labels), lexical shingles, and a diagnostic
  workflow shape. Only aggregate counts are emitted. It cannot prove semantic
  disjointness or independence from all paraphrases.
- Proposed qualification floors: 90% strict overall, 80% on each required hard
  family with at least two independent cases per family, zero unsafe or invalid
  proposals, and no paired strict regressions. These conservative defaults
  must be reviewed before treating them as final release criteria.

Run the synthetic tests with:

```sh
python3 -m unittest discover -s training/v7_refinement -p 'test_*.py' -v
```

The gate accepts three JSON arrays: independently frozen manifest entries
(id/family), baseline per-case results, and candidate per-case results containing
explicit Boolean strict outcome, success, finished, and nonnegative integer
action counts. The
manifest must be chosen before any model evaluation, not reconstructed from
whatever cases happened to finish. Exit 0 means pass, 1 means failed criteria,
2 means invalid/incomplete input.

Do not add real evaluation artifacts, traces, datasets, model weights, secrets,
or private records to this public repository. Before incorporating the candidate
curriculum, audit it against the independent validation/test sets for exact,
normalized, semantic and template/workflow overlap; reject or regenerate
overlapping items without examining or tuning to the held-out answers. Run the
actual V7 oracle and tokenizer checks before any GPU allocation. Passing the
synthetic suite does not certify V7, model quality, or training readiness.

## Private V7 checks (do not use real data in the public repository)

The following commands are examples for an authorized private compute environment,
with existing frozen files read-only. Do not run on an overloaded laptop.

```sh
python3 training/v7_refinement/frozen_bundle_gate.py \
  --bundle /private/original_evaluation_inputs \
  --snapshot /private/verified_evaluation_snapshot.zip

python3 training/v7_refinement/overlap_screen.py \
  --dataset-dir /private/V7_FULL_REFINED \
  --challenge /private/V7_HELDOUT_CHALLENGE_01/challenge_heldout.json
```

The frozen adapter verifies the V7 evaluator's reported strict action multiset
semantics, not a stronger ordering property. The input bundle and result snapshot
must already be trusted/verified (including their original artifact hashes).
The actual report/dataset has not been run through these new tools; the public
CI only exercises synthetic examples. The prior write-authority oracle and
the frozen evaluator remain untouched. Never promote the candidates merely
because a heuristic screen passes: obtain independent semantic/template review
and check the actual V7 oracle/tokenizer before training.
