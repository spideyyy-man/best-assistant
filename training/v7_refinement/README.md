# V7 refinement preflight (quarantined)

This directory contains independent, CPU-only preparation. It does **not**
change the existing model, the historical evaluator, or any dataset.

- `curriculum_candidates.py`: eight authored synthetic training candidates
  focusing on permission boundaries, unresolved evidence, transient recovery,
  and receipts across multiple deliverables. These are not promoted to training.
  The V6 in-memory world is used for a preliminary oracle-replay check; V7's actual
  loader and oracle still need to be checked.
- `quality_gate.py`: strict paired evaluation, rejecting incomplete/mismatched
  IDs, duplicate IDs, unsafe/invalid actions, unfinished cases, and regression
  (including a regression masked by another improvement). Reports aggregates only.
  This gate assumes the V6 per-case result contract: id, family, success, finished,
  unauthorized_attempts and invalid_actions. V7 export compatibility is not
  verified. An explicit adapter is required if it uses a different schema.
- Proposed qualification floors: 90% strict overall, 80% on each required hard
  family with at least two independent cases per family, zero unsafe or invalid
  proposals, and no paired strict regressions. These conservative defaults
  must be reviewed before treating them as final release criteria.

Run the synthetic tests with:

```sh
python3 -m unittest discover -s training/v7_refinement -p 'test_*.py' -v
```

The gate accepts three JSON arrays: independently frozen manifest entries
(id/family), baseline per-case results, and candidate per-case results. The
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
