"""Synthetic-only tests for the V7 native export adapter and overlap screen."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from frozen_bundle_gate import assess, digest, _zip_read
from quality_gate import TARGET_FAMILIES
from overlap_screen import compare, representations, load_frozen, SPLITS


def make_case(cid, family):
    return {"id": cid, "family": family,
            "oracle": [{"tool": "finish", "status": "done", "value": "synthetic"}]}


def make_pair(rows):
    data = [{"id": c["id"], "family": c["family"], "success": True,
             "finished": True, "strict": True, "invalid_actions": 0,
             "unauthorized_attempts": 0,
             "trace": [{"action": a} for a in c["oracle"]]} for c in rows]
    return {"parent": data, "v7": copy.deepcopy(data)}


def make_bundle(suite="pilot"):
    if suite == "heldout":
        test = [make_case("test-"+str(i), "test_family") for i in range(2)]
        cases = {"test": test, "template_disjoint_subset": test[:1],
                 "challenge": [make_case("challenge", "challenge_fixture")]}
    else:
        cases = {"development": [make_case("dev", "dev_fixture")],
                 "regression": [make_case(f"r{i}-{j}", f)
                                for i, f in enumerate(TARGET_FAMILIES) for j in range(2)]}
    manifest = {"suite": suite, "case_digest": digest(cases),
                "counts": {k: len(v) for k, v in cases.items()}, "max_turns": 12}
    return cases, manifest, copy.deepcopy(manifest), {k: make_pair(v) for k, v in cases.items()}


class FrozenBundleTests(unittest.TestCase):
    def test_pilot_pass_never_certifies_release(self):
        result = assess(*make_bundle())
        self.assertTrue(result["suite_pass"])
        self.assertEqual(result["aggregate"]["count"], 7)
        self.assertFalse(result["release_qualified"])

    def test_success_with_non_strict_trace_is_a_regression(self):
        cases, m, r, results = make_bundle()
        row = results["regression"]["v7"][0]
        row["strict"] = False
        row["trace"].insert(0, {"action": {"tool": "lookup", "key": "synthetic_extra"}})
        report = assess(cases, m, r, results)
        self.assertFalse(report["suite_pass"])
        self.assertIn("paired_case_regression", report["aggregate"]["failures"])

    def test_falsified_strict_or_incomplete_result_rejected(self):
        for mutate in [
            lambda rows: rows[0]["trace"].append({"action": None}),
            lambda rows: rows[0].pop("trace"),
            lambda rows: rows.pop(),
            lambda rows: rows.reverse(),
        ]:
            cases, m, r, results = make_bundle()
            mutate(results["regression"]["v7"])
            with self.assertRaises(ValueError):
                assess(cases, m, r, results)

    def test_manifest_mismatch_and_digest_mismatch(self):
        cases, m, r, results = make_bundle()
        r["max_turns"] = 11
        with self.assertRaises(ValueError):
            assess(cases, m, r, results)
        cases, m, r, results = make_bundle()
        cases["development"][0]["oracle"][0]["value"] = "changed"
        with self.assertRaises(ValueError):
            assess(cases, m, r, results)

    def test_subset_not_counted_twice(self):
        result = assess(*make_bundle("heldout"))
        self.assertEqual(result["aggregate"]["count"], 3)
        self.assertEqual(result["split_reports"]["template_disjoint_subset"]["count"], 1)
        self.assertTrue(result["suite_pass"])

    def test_non_subset_and_cross_split_duplicates_rejected(self):
        cases, m, _, results = make_bundle("heldout")
        cases["template_disjoint_subset"] = [make_case("unknown", "fixture")]
        m["case_digest"] = digest(cases)
        with self.assertRaises(ValueError):
            assess(cases, m, m, results)
        cases, m, _, results = make_bundle("heldout")
        cases["challenge"] = cases["test"][:1]
        m["case_digest"] = digest(cases)
        with self.assertRaises(ValueError):
            assess(cases, m, m, results)

    def test_duplicate_zip_basenames_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("a/manifest.json", "{}")
                z.writestr("b/manifest.json", "{}")
            with zipfile.ZipFile(path) as z:
                with self.assertRaises(ValueError):
                    _zip_read(z, "manifest.json")


def example(cid, key, amount, family="fictional"):
    return {"id": cid, "family": family, "request": f"Read {key}. Return its total.",
            "records": {key: f"Total: {amount}"}, "allowed": [["lookup", key]],
            "flaky": [], "oracle": "never inspected", "goal": "never inspected"}


class OverlapTests(unittest.TestCase):
    def test_family_and_identifier_do_not_evade_normalized_match(self):
        first = representations(example("a", "record_blue", 12))
        second = representations(example("b", "record_green", 12, "renamed"))
        self.assertNotEqual(first["literal"], second["literal"])
        self.assertEqual(first["normalized"], second["normalized"])

    def test_number_replacement_matches_structure(self):
        first = representations(example("a", "record_blue", 12))
        second = representations(example("b", "record_green", 89))
        self.assertNotEqual(first["normalized"], second["normalized"])
        self.assertEqual(first["structural"], second["structural"])
        self.assertEqual(first["shape"], second["shape"])

    def test_report_flags_without_emitting_the_heldout_details(self):
        proposed = [example("candidate", "record_blue", 12)]
        splits = {s: [example("SECRET-"+s, "record_green", 89)] for s in SPLITS + ("challenge",)}
        r = compare(proposed, splits)
        self.assertFalse(r["screen_pass"])
        self.assertFalse(r["semantic_disjointness_verified"])
        self.assertEqual(r["split_reports"]["test"]["structural"], 1)
        self.assertNotIn("SECRET-", json.dumps(r))
        self.assertNotIn("never inspected", json.dumps(r))

    def test_cannot_omit_challenge_or_duplicate_candidate_ids(self):
        row = example("x", "source", 12)
        splits = {s: [example("existing_"+s, "other", 3)] for s in SPLITS + ("challenge",)}
        with self.assertRaises(ValueError):
            compare([row, row], splits)
        del splits["challenge"]
        with self.assertRaises(ValueError):
            compare([row], splits)

    def test_frozen_dataset_identity_and_challenge_size(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            meta = {"digests": {}}
            for s in SPLITS:
                data = [example("id_"+s, "source", 12)]
                (root / (s+".json")).write_text(json.dumps(data), encoding="utf-8")
                meta[s] = len(data)
                meta["digests"][s] = digest(data)
            (root/"audit.json").write_text(json.dumps(meta), encoding="utf-8")
            challenge = root/"challenge.json"
            challenge.write_text(json.dumps([example(f"challenge_{i}", "source", i)
                                              for i in range(22)]), encoding="utf-8")
            self.assertEqual(len(load_frozen(root, challenge)["challenge"]), 22)
            (root/"test.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_frozen(root, challenge)


if __name__ == "__main__":
    unittest.main()
