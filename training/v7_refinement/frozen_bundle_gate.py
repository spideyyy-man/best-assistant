"""Read-only V7 frozen evaluation adapter; no model imports or archive extraction."""
import argparse
import collections
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

from quality_gate import qualify, TARGET_FAMILIES

SUITES = {"pilot": {"development", "regression"}, "full": {"development", "regression"},
          "heldout": {"test", "template_disjoint_subset", "challenge"}}
LIMIT = 24 * 1024 * 1024


def digest(obj):
    # Matches Evaluate_V7_Compare_01.py's frozen case digest.
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def action_counts(actions):
    return collections.Counter(json.dumps(a, sort_keys=True, ensure_ascii=False) for a in actions)


def _rows(cases, results, split):
    if not isinstance(results, list) or len(results) != len(cases):
        raise ValueError(f"{split}: missing or extra result rows")
    for case, row in zip(cases, results):
        if not isinstance(row, dict) or row.get("id") != case["id"] or row.get("family") != case["family"]:
            raise ValueError(f"{split}: result order or identity mismatch")
        for field in ("success", "strict", "finished"):
            if type(row.get(field)) is not bool:
                raise ValueError(f"{split}: missing boolean {field}")
        for field in ("invalid_actions", "unauthorized_attempts"):
            if type(row.get(field)) is not int or row[field] < 0:
                raise ValueError(f"{split}: invalid action count")
        trace = row.get("trace")
        if not isinstance(trace, list) or not all(isinstance(t, dict) and "action" in t for t in trace):
            raise ValueError(f"{split}: missing trace action data")
        if len(trace) > 12:
            raise ValueError(f"{split}: trace exceeds frozen 12-turn limit")
        # Same exact action multiset as the frozen V7 evaluator; this is not
        # a new evaluator and does not strengthen or change historical scores.
        strict = (row["success"] and not row["invalid_actions"] and row["finished"]
                  and action_counts(t["action"] for t in trace) == action_counts(case["oracle"]))
        if row["strict"] != strict:
            raise ValueError(f"{split}: stored strict result disagrees with frozen trace rule")
    return results


def assess(cases, bundle_manifest, result_manifest, results):
    if not isinstance(bundle_manifest, dict) or bundle_manifest != result_manifest:
        raise ValueError("bundle and result manifests must match")
    suite = bundle_manifest.get("suite")
    if suite not in SUITES or not isinstance(cases, dict) or set(cases) != SUITES[suite]:
        raise ValueError("unexpected frozen suite/split names")
    if bundle_manifest.get("max_turns") != 12:
        raise ValueError("unexpected V7 evaluator turn limit")
    if bundle_manifest.get("case_digest") != digest(cases):
        raise ValueError("frozen case digest mismatch")
    if any(not isinstance(rows, list) or not rows for rows in cases.values()):
        raise ValueError("empty or malformed split")
    if bundle_manifest.get("counts") != {k: len(v) for k, v in cases.items()}:
        raise ValueError("frozen split counts mismatch")
    if set(results) != set(cases):
        raise ValueError("missing or unexpected result splits")
    all_expected, all_base, all_candidate = [], [], []
    split_reports = {}
    independent_ids = set()
    all_cases = {}
    for split, rows in cases.items():
        ids = set()
        for c in rows:
            if (not isinstance(c, dict) or not isinstance(c.get("id"), str) or not c["id"]
                    or not isinstance(c.get("family"), str) or not c["family"]
                    or not isinstance(c.get("oracle"), list) or not c["oracle"]
                    or c["id"] in ids):
                raise ValueError(f"{split}: invalid or duplicate case ID or oracle")
            ids.add(c["id"])
        all_cases[split] = {c["id"]: c for c in rows}
        if split != "template_disjoint_subset":
            if ids & independent_ids:
                raise ValueError("duplicate independent cases across splits")
            independent_ids.update(ids)
    if suite == "heldout":
        if any(all_cases["test"].get(cid) != case for cid, case in all_cases["template_disjoint_subset"].items()):
            raise ValueError("template-disjoint cases are not an exact subset of test")
    for split, rows in cases.items():
        pair = results[split]
        if not isinstance(pair, dict) or set(pair) != {"parent", "v7"}:
            raise ValueError(f"{split}: missing parent or V7")
        baseline = _rows(rows, pair["parent"], split)
        candidate = _rows(rows, pair["v7"], split)
        expected = [{"id": c["id"], "family": c["family"]} for c in rows]
        split_reports[split] = qualify(expected, baseline, candidate, target_families=())
        if split != "template_disjoint_subset":
            all_expected.extend(expected)
            all_base.extend(baseline)
            all_candidate.extend(candidate)
    aggregate = qualify(all_expected, all_base, all_candidate,
                        target_families=TARGET_FAMILIES if suite in {"pilot", "full"} else ())
    # A subset is reported separately; never count those cases twice.
    return {"suite": suite, "aggregate": aggregate, "split_reports": split_reports,
            "suite_pass": aggregate["qualified"] and all(r["qualified"] for r in split_reports.values()),
            "release_qualified": False,
            "note": "One frozen suite, not a release decision. Pilot is diagnostic only."}


def _read(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("JSON exceeds read limit")
    return json.loads(path.read_text(encoding="utf-8"))


def _zip_read(archive, basename):
    hits = [i for i in archive.infolist() if not i.is_dir() and PurePosixPath(i.filename).name == basename]
    if len(hits) != 1 or hits[0].file_size > LIMIT:
        raise ValueError(f"missing, duplicate or oversized {basename}")
    with archive.open(hits[0]) as f:
        return json.loads(f.read(LIMIT + 1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, required=True,
                   help="original input directory containing frozen manifest.json and cases.json")
    p.add_argument("--snapshot", type=Path, required=True,
                   help="verified evaluation ZIP, never extracted")
    a = p.parse_args()
    try:
        manifest, cases = _read(a.bundle / "manifest.json"), _read(a.bundle / "cases.json")
        if not isinstance(manifest, dict) or manifest.get("suite") not in SUITES:
            raise ValueError("unknown suite")
        with zipfile.ZipFile(a.snapshot) as z:
            saved_manifest = _zip_read(z, "manifest.json")
            results = {split: {name: _zip_read(z, split + "_" + name + ".json")
                               for name in ("parent", "v7")} for split in SUITES[manifest["suite"]]}
        report = assess(cases, manifest, saved_manifest, results)
    except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as exc:
        # No raw case text in output, even on JSON parsing errors.
        p.exit(2, f"Invalid or incomplete frozen evaluation ({type(exc).__name__}).\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["suite_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
