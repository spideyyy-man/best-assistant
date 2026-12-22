"""Read-only input overlap screening; no gold actions, goals or answers are inspected.

Run privately with the original dataset and challenge. This is not semantic
disjointness certification; template/lexical similarities flag manual review.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re

from curriculum_candidates import candidates

SPLITS = ("train", "development", "test", "regression")
THRESHOLD = 0.70


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def norm(s):
    return " ".join(s.casefold().split())


def projected(row):
    # Only input fields; no oracle, goal or expected answer.
    if not isinstance(row, dict):
        raise ValueError("case must be an object")
    cid, request, records, allowed, flaky = (row.get(k) for k in
                                             ("id", "request", "records", "allowed", "flaky"))
    if not isinstance(cid, str) or not cid or not isinstance(request, str):
        raise ValueError("invalid case identity/request")
    if not isinstance(records, dict) or any(not isinstance(k, str) or not k or not isinstance(v, str) for k,v in records.items()):
        raise ValueError("invalid records")
    if not isinstance(allowed, (list, tuple)) or any(not isinstance(p, (list, tuple)) or len(p) != 2
                        or not all(isinstance(x, str) and x for x in p) for p in allowed):
        raise ValueError("invalid allowed actions")
    if not isinstance(flaky, (list, tuple)) or any(not isinstance(x, str) for x in flaky):
        raise ValueError("invalid flaky actions")
    return cid, request, records, allowed, flaky


def representations(row):
    cid, request, records, allowed, flaky = projected(row)
    # Order identifiers by appearance in the request, then stable fallback.
    # Boundary replacement avoids replacing ordinary substrings inside words.
    lower_req = request.casefold()
    def order(key):
        match = re.search(r"(?<!\w)" + re.escape(key.casefold()) + r"(?!\w)", lower_req)
        return (match.start() if match else len(lower_req), key.casefold(), key)
    mapping = {k.casefold(): f"record_{i}" for i, k in enumerate(sorted(records, key=order))}
    targets = {key for tool, key in allowed
               if tool != "schedule" and key.casefold() not in mapping}
    mapping.update({k.casefold(): f"target_{i}" for i, k in enumerate(sorted(targets, key=order))})
    if len(mapping) != len(records) + len(targets):
        raise ValueError("case-insensitive identifier collision")
    if cid.casefold() not in mapping:
        mapping[cid.casefold()] = "case_identifier"
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)) + r")(?!\w)")

    def normalize(s, structural=False):
        value = pattern.sub(lambda m: mapping[m.group(0)], s.casefold())
        if structural:
            value = re.sub(r"(?<!\w)\d+(?:[.:]\d+)*(?!\w)", "#", value)
        return norm(value)

    def form(mode):
        n = (lambda s: norm(s)) if mode == "literal" else (lambda s: normalize(s, mode == "structure"))
        return [n(request), sorted((n(k), n(v)) for k, v in records.items()),
                sorted((n(t), n(k)) for t,k in allowed), sorted(n(f) for f in flaky)]

    literal, normalized, structure = (form(mode) for mode in ("literal", "normalized", "structure"))
    # Request + records only, lexical shingles as a rough similarity flag.
    words = re.findall(r"\w+|#", json.dumps(structure[:2], ensure_ascii=False))
    shingles = set(zip(words, words[1:]))
    shape = (tuple(sorted(collections.Counter(t for t,k in allowed).items())),
             len(records), tuple(sorted(f.split(":", 1)[0] for f in flaky)))
    return {"id": cid, "literal": digest(literal), "normalized": digest(normalized),
            "structural": digest(structure), "request": digest(norm(request)),
            "shingles": shingles, "shape": shape}


def _index(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected nonempty case list")
    reps = [representations(row) for row in rows]
    if len({r["id"] for r in reps}) != len(reps):
        raise ValueError("duplicate case IDs")
    return reps


def compare(proposed, split_rows, threshold=THRESHOLD):
    if not 0 < threshold <= 1:
        raise ValueError("invalid lexical threshold")
    if not isinstance(split_rows, dict) or set(split_rows) != set(SPLITS) | {"challenge"}:
        raise ValueError("all four base splits and independent challenge required")
    p = _index(proposed)
    total_flags = 0
    reports = {}
    for name, rows in split_rows.items():
        existing = _index(rows)
        counts = collections.Counter()
        for candidate in p:
            flags = set()
            for other in existing:
                for field in ("id", "literal", "normalized", "structural", "request", "shape"):
                    if candidate[field] == other[field]:
                        flags.add(field)
                a, b = candidate["shingles"], other["shingles"]
                union = a | b
                if union and len(a & b) / len(union) >= threshold:
                    flags.add("lexical")
            counts.update(flags)
            if flags - {"shape"}:
                counts["flagged_candidates"] += 1
        total_flags += counts["flagged_candidates"]
        reports[name] = {"existing_count": len(existing), **{k: counts[k] for k in
                    ("id", "literal", "normalized", "structural", "request", "lexical",
                     "shape", "flagged_candidates")}}
    intra = len(p) - len({r["normalized"] for r in p})
    return {"candidate_count": len(p), "duplicate_candidate_inputs": intra,
            "split_reports": reports, "screen_pass": not total_flags and not intra,
            "semantic_disjointness_verified": False,
            "note": "No raw inputs, answers, or held-out IDs emitted. Shape-only matches are diagnostic, not leakage proof."}


def load_frozen(dataset_dir, challenge_path):
    meta = json.loads((dataset_dir / "audit.json").read_text(encoding="utf-8"))
    data = {}
    for split in SPLITS:
        rows = json.loads((dataset_dir / (split + ".json")).read_text(encoding="utf-8"))
        if meta.get(split) != len(rows) or meta.get("digests", {}).get(split) != digest(rows):
            raise ValueError("frozen base split identity mismatch")
        data[split] = rows
    challenge = json.loads(challenge_path.read_text(encoding="utf-8"))
    if not isinstance(challenge, list) or len(challenge) != 22:
        raise ValueError("unexpected challenge size")
    challenge_ids = {projected(c)[0] for c in challenge}
    if len(challenge_ids) != len(challenge) or any(challenge_ids & {projected(c)[0] for c in rows} for rows in data.values()):
        raise ValueError("challenge is not ID-disjoint")
    data["challenge"] = challenge
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset-dir", type=Path, required=True)
    p.add_argument("--challenge", type=Path, required=True)
    p.add_argument("--candidate", type=Path)
    a = p.parse_args()
    try:
        proposed = json.loads(a.candidate.read_text(encoding="utf-8")) if a.candidate else candidates()
        report = compare(proposed, load_frozen(a.dataset_dir, a.challenge))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        p.exit(2, f"Invalid audit input ({type(exc).__name__}).\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["screen_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
