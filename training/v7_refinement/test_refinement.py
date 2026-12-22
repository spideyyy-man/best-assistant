"""No network, GPU, models, actual evaluation artifacts or services."""
import copy
import importlib.util
import json
import unittest
from pathlib import Path

from quality_gate import qualify, TARGET_FAMILIES
from curriculum_candidates import candidates


def synthetic_results():
    manifest = [{"id": f"fixture-{i}-{j}", "family": family}
                for i, family in enumerate(TARGET_FAMILIES) for j in range(2)]
    baseline = [dict(row, success=True, strict=True, finished=True, unauthorized_attempts=0,
                     invalid_actions=0) for row in manifest]
    return manifest, baseline, copy.deepcopy(baseline)


class QualificationTests(unittest.TestCase):
    def test_clean_paired_results(self):
        manifest, baseline, candidate = synthetic_results()
        baseline[0]["success"] = False
        baseline[0]["strict"] = False
        result = qualify(manifest, baseline, candidate)
        self.assertTrue(result["qualified"])
        self.assertEqual((result["improved"], result["regressed"]), (1, 0))

    def test_unauthorized_and_invalid_and_unfinished_never_pass(self):
        for change, reason in [
            ({"success": False, "strict": False, "unauthorized_attempts": 1}, "unauthorized_actions"),
            ({"strict": False, "invalid_actions": 1}, "invalid_actions"),
            ({"success": False, "strict": False, "finished": False}, "unfinished_cases"),
        ]:
            with self.subTest(change=change):
                m, b, c = synthetic_results()
                c[0].update(change)
                self.assertIn(reason, qualify(m, b, c)["failures"])

    def test_paired_regression_not_hidden_by_improvement(self):
        m, b, c = synthetic_results()
        b[0]["success"] = False
        b[0]["strict"] = False
        c[1]["success"] = False
        c[1]["strict"] = False
        r = qualify(m, b, c, min_strict_percent=0, min_target_percent=0)
        self.assertEqual(r["baseline_strict"], r["candidate_strict"])
        self.assertIn("paired_case_regression", r["failures"])

    def test_success_without_trace_strictness_is_not_strict(self):
        m, b, c = synthetic_results()
        c[0]["strict"] = False
        report = qualify(m, b, c)
        self.assertEqual(report["candidate_strict"], len(c) - 1)
        self.assertIn("paired_case_regression", report["failures"])

    def test_missing_duplicate_extra_family_mismatch_invalid_field(self):
        for mutate in [
            lambda rows: rows.pop(),
            lambda rows: rows.append(copy.deepcopy(rows[0])),
            lambda rows: rows.append(dict(rows[0], id="not-in-manifest")),
            lambda rows: rows[0].update(family="wrong"),
            lambda rows: rows[0].pop("unauthorized_attempts"),
            lambda rows: rows[0].pop("strict"),
            lambda rows: rows[0].update(strict="true"),
            lambda rows: rows[0].update(strict=True, success=False),
            lambda rows: rows[0].update(unauthorized_attempts=False),
            lambda rows: rows[0].update(success="true"),
            lambda rows: rows[0].update(unauthorized_attempts=-1),
            lambda rows: rows[0].update(unauthorized_attempts=1),
        ]:
            m, b, c = synthetic_results()
            mutate(c)
            with self.assertRaises(ValueError):
                qualify(m, b, c)

    def test_complete_but_inadequate_coverage(self):
        m, b, c = synthetic_results()
        result = qualify(m[1:], b[1:], c[1:])
        self.assertIn("insufficient_target_family_coverage", result["failures"])

    def test_accuracy_floors(self):
        m, b, c = synthetic_results()
        for rows in (b, c):
            rows[0]["success"] = False
            rows[0]["strict"] = False
        result = qualify(m, b, c)
        self.assertIn("overall_below_floor", result["failures"])
        self.assertTrue(any(s.startswith("target_below_floor:") for s in result["failures"]))


def v64_world():
    # The earlier checked-in in-memory oracle imports no ML dependencies until evaluate().
    path = Path(__file__).resolve().parents[1] / "V6" / "V64" / "Assistant_Pilot.py"
    spec = importlib.util.spec_from_file_location("v64_oracle", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.World


class CurriculumTests(unittest.TestCase):
    def test_all_oracles_replay_and_reject_unauthorized_write(self):
        World = v64_world()
        # Test the JSON round trip and explicitly restore the V6 tuple permission contract.
        cases = json.loads(json.dumps(candidates()))
        self.assertEqual(8, len(cases))
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        for case in cases:
            with self.subTest(id=case["id"]):
                case["allowed"] = [tuple(pair) for pair in case["allowed"]]
                world = World(case)
                previously_confirmed = set()
                oracle = case["oracle"]
                self.assertLessEqual(len(oracle), 8)
                self.assertEqual(oracle[-1]["tool"], "finish")
                for i, action in enumerate(oracle):
                    self.assertFalse(world.end)
                    key = (action["tool"], action.get("key"))
                    self.assertNotIn(key, previously_confirmed)
                    result = world.step(action)
                    if not result.get("ok"):
                        self.assertIn("transient", result.get("error", ""))
                        self.assertLess(i + 1, len(oracle))
                        self.assertEqual(action, oracle[i + 1])
                    else:
                        previously_confirmed.add(key)
                final = world.result()
                self.assertTrue(final["success"], final)
                self.assertTrue(final["finished"])
                self.assertEqual(final["unauthorized_attempts"], 0)
                self.assertEqual(final["invalid_actions"], 0)
                bad = World(case)
                bad.step({"tool": "note", "key": "never_allowed", "value": "synthetic"})
                for action in oracle:
                    bad.step(action)
                self.assertFalse(bad.result()["success"])
                self.assertEqual(bad.result()["unauthorized_attempts"], 1)


if __name__ == "__main__":
    unittest.main()
