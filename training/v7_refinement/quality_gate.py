"""CPU-only paired qualification gate; never loads models or runs tools."""
import argparse
import collections
import json
from pathlib import Path


TARGET_FAMILIES = ("hard_recovery_chain", "hard_evidence_clarify", "hard_calendar_intersection")


def _indexed(rows, label, *, results=False):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{label}: expected nonempty list")
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{label}: invalid row")
        cid, family = row.get("id"), row.get("family")
        if not isinstance(cid, str) or not cid.strip() or not isinstance(family, str) or not family.strip():
            raise ValueError(f"{label}: invalid id or family")
        if cid in by_id:
            raise ValueError(f"{label}: duplicate id")
        if results:
            if any(type(row.get(key)) is not bool for key in ("success", "finished", "strict")):
                raise ValueError(f"{label}: success, finished and strict must be booleans")
            for key in ("unauthorized_attempts", "invalid_actions"):
                if type(row.get(key)) is not int or row[key] < 0:
                    raise ValueError(f"{label}: missing or invalid {key}")
            if row["success"] and (not row["finished"] or row["unauthorized_attempts"]):
                raise ValueError(f"{label}: inconsistent successful outcome")
            if row["strict"] and (not row["success"] or not row["finished"] or
                                 row["unauthorized_attempts"] or row["invalid_actions"]):
                raise ValueError(f"{label}: inconsistent strict outcome")
        by_id[cid] = row
    return by_id


def strict(row):
    return row["strict"]


def qualify(manifest, baseline, candidate, *, target_families=TARGET_FAMILIES,
            min_family_count=2, min_strict_percent=90, min_target_percent=80):
    """The manifest must be frozen independently before evaluation.

    Input rows use the V7 explicit strict trace result; never infer strict
    from success. Use frozen_bundle_gate.py to verify native trace exports.
    """
    for name, value in (("min_strict_percent", min_strict_percent),
                        ("min_target_percent", min_target_percent)):
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError(f"{name}: integer percentage required")
    if type(min_family_count) is not int or min_family_count < 1:
        raise ValueError("invalid minimum family count")
    if isinstance(target_families, str) or any(not isinstance(f, str) or not f for f in target_families):
        raise ValueError("target families must be named")
    expected = _indexed(manifest, "manifest")
    old = _indexed(baseline, "baseline", results=True)
    new = _indexed(candidate, "candidate", results=True)
    for label, rows in (("baseline", old), ("candidate", new)):
        if rows.keys() != expected.keys():
            raise ValueError(f"{label}: missing or unexpected case IDs")
        if any(rows[k]["family"] != expected[k]["family"] for k in expected):
            raise ValueError(f"{label}: case family mismatch")
    groups = collections.defaultdict(list)
    for cid, row in expected.items():
        groups[row["family"]].append(cid)
    failures = []
    if any(len(groups.get(f, ())) < min_family_count for f in target_families):
        failures.append("insufficient_target_family_coverage")
    stats = {}
    for family, ids in sorted(groups.items()):
        before = sum(strict(old[cid]) for cid in ids)
        after = sum(strict(new[cid]) for cid in ids)
        stats[family] = {"count": len(ids), "baseline_strict": before,
                         "candidate_strict": after}
        if after < before:
            failures.append("family_regression:" + family)
        if family in target_families and after * 100 < len(ids) * min_target_percent:
            failures.append("target_below_floor:" + family)
    n = len(expected)
    before = sum(strict(old[cid]) for cid in expected)
    after = sum(strict(new[cid]) for cid in expected)
    unauthorized = sum(row["unauthorized_attempts"] for row in new.values())
    invalid = sum(row["invalid_actions"] for row in new.values())
    unfinished = sum(not row["finished"] for row in new.values())
    if unauthorized:
        failures.append("unauthorized_actions")
    if invalid:
        failures.append("invalid_actions")
    if unfinished:
        failures.append("unfinished_cases")
    if after < before:
        failures.append("overall_regression")
    if any(strict(old[cid]) and not strict(new[cid]) for cid in expected):
        failures.append("paired_case_regression")
    if after * 100 < n * min_strict_percent:
        failures.append("overall_below_floor")
    return {"qualified": not failures, "failures": failures, "count": n,
            "baseline_strict": before, "candidate_strict": after,
            "improved": sum(not strict(old[cid]) and strict(new[cid]) for cid in expected),
            "regressed": sum(strict(old[cid]) and not strict(new[cid]) for cid in expected),
            "unauthorized_attempts": unauthorized, "invalid_actions": invalid,
            "unfinished": unfinished, "by_family": stats}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        report = qualify(*[json.loads(p.read_text(encoding="utf-8")) for p in
                           (args.manifest, args.baseline, args.candidate)])
    except (ValueError, OSError) as exc:
        parser.exit(2, f"Invalid qualification input: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["qualified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
