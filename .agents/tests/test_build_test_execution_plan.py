"""Spec-first tests for build_test_execution_plan.py (VP-009..VP-011, PRE-O-004).

The builder is invoked only by subprocess against a tempfile workspace; fixtures F1, H1, T1, P1, P2
live in fixtures/testing_efficiency/ and the projection's source sha256 is computed at run time.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".agents/scripts/build_test_execution_plan.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures/testing_efficiency"
ALL_CASES = ["FX-A1", "FX-A2", "FX-I1", "FX-I2", "FX-T1"]
TOP_LEVEL_KEYS = {"draft", "source_change_ref", "verification_plan_ref", "testing_source_state",
                  "selected_cases", "decisions", "excluded_cases", "unresolved_cases",
                  "runner_profile_gaps", "snapshot", "builder"}


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "plans").mkdir()
        self.plan_md = self.root / "plans/verification-plan.md"
        self.plan_md.write_text("verification plan fixture\n", encoding="utf-8")
        for source, target in (("h1_handoff.json", "handoff.json"), ("t1_triggers.json", "triggers.json"),
                               ("p1.json", "p1.json"), ("p2.json", "p2.json")):
            shutil.copy2(FIXTURES / source, self.root / target)
        self.cases = json.loads((FIXTURES / "f1_cases.json").read_text(encoding="utf-8"))
        self.write_projection()

    def write_projection(self, cases=None):
        digest = hashlib.sha256(self.plan_md.read_bytes()).hexdigest()
        projection = {"source": {"path": "plans/verification-plan.md", "sha256": digest},
                      "verification_plan": cases if cases is not None else self.cases}
        (self.root / "projection.json").write_text(json.dumps(projection, indent=2), encoding="utf-8")

    def run_builder(self, *extra, base=True):
        command = [sys.executable, str(SCRIPT), "--root", str(self.root)]
        if base:
            command += ["--plan", "projection.json", "--source-change-ref", "plans/report.md",
                        "--testing-source-state", "IMPLEMENTATION"]
        result = subprocess.run(command + list(extra), capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT))
        return result

    def vp009(self, *overrides):
        args = ["--changed-file", "src/pay/callback.py", "--impact-handoff", "handoff.json",
                "--trigger-evaluation", "triggers.json", "--profiles", "p1.json"]
        return self.run_builder(*args, *overrides)

    def parsed(self, result, code=0):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def assert_each_case_once(self, draft):
        listed = (draft["selected_cases"]["direct"] + draft["selected_cases"]["impacted_regression"]
                  + draft["selected_cases"]["conditional"]
                  + [item["case_id"] for item in draft["excluded_cases"]]
                  + [item["case_id"] for item in draft["unresolved_cases"]])
        self.assertEqual(sorted(listed), sorted(ALL_CASES))

    def drop_impact_paths(self, case_id):
        cases = copy.deepcopy(self.cases)
        for case in cases["cases"]:
            if case["id"] == case_id:
                case.pop("impact_paths")
        self.write_projection(cases)

    def decision(self, draft, case_id):
        return next(item for item in draft["decisions"] if item["case_id"] == case_id)

    def test_vp009_deterministic_draft_selects_and_excludes(self):
        first, second = self.vp009(), self.vp009()
        draft = self.parsed(first)
        self.parsed(second)
        self.assertEqual(first.stdout, second.stdout)
        self.assertTrue(first.stdout.endswith("\n"))
        self.assertEqual(first.stdout, json.dumps(draft, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        self.assertEqual(set(draft), TOP_LEVEL_KEYS)
        self.assertIs(draft["draft"], True)
        self.assertEqual(draft["selected_cases"],
                         {"direct": ["FX-A1", "FX-A2"], "impacted_regression": ["FX-I1"], "conditional": []})
        self.assertEqual([item["case_id"] for item in draft["excluded_cases"]], ["FX-I2", "FX-T1"])
        for item in draft["excluded_cases"]:
            self.assertTrue(item["reason"])
        self.assertEqual(draft["unresolved_cases"], [])
        self.assertEqual(draft["runner_profile_gaps"], [])
        self.assert_each_case_once(draft)
        self.assertEqual([item["case_id"] for item in draft["decisions"]], ["FX-A1", "FX-A2", "FX-I1"])
        for item in draft["decisions"]:
            self.assertEqual(item["selection_source"], "deterministic")
            self.assertEqual((item["runner_profile"], item["runner"]), ("py", "unittest"))
            self.assertTrue(item["reason"])
            for key in ("assessment_ref", "evidence_ref", "validity_assessment"):
                self.assertIsNone(item[key])
        self.assertEqual(self.decision(draft, "FX-A1")["mode"], "execute")
        self.assertIsNone(self.decision(draft, "FX-A2")["mode"])
        self.assertEqual(self.decision(draft, "FX-I1")["mode"], "execute")
        self.assertEqual(draft["verification_plan_ref"], "plans/verification-plan.md")
        self.assertEqual(draft["source_change_ref"], "plans/report.md")
        self.assertEqual(draft["testing_source_state"], "IMPLEMENTATION")
        plan_digest = hashlib.sha256(self.plan_md.read_bytes()).hexdigest()
        self.assertEqual(draft["snapshot"], {"files": [{"path": "plans/verification-plan.md", "sha256": plan_digest}]})
        self.assertEqual(draft["builder"]["inputs"]["changed_paths"], ["src/pay/callback.py"])
        self.assertRegex(draft["builder"]["inputs"]["plan_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(draft["builder"]["inputs"]["profiles_sha256"], r"^[0-9a-f]{64}$")

    def test_output_flag_writes_the_same_bytes_as_stdout(self):
        (self.root / "out").mkdir()
        result = self.vp009("--output", "out/draft.json")
        self.parsed(result)
        self.assertEqual((self.root / "out/draft.json").read_bytes(), result.stdout.encode("utf-8"))

    def test_vp010_unresolved_impact_is_never_excluded(self):
        def unresolved(draft, case_id):
            return {item["case_id"]: item["reason"] for item in draft["unresolved_cases"]}.get(case_id)

        partial = self.root / "handoff-partial.json"
        handoff = json.loads((self.root / "handoff.json").read_text(encoding="utf-8"))
        partial.write_text(json.dumps({**handoff, "structural_completeness": "partial"}), encoding="utf-8")
        gaps = self.root / "handoff-gaps.json"
        gaps.write_text(json.dumps({**handoff, "unknowns": ["dynamic dispatch"]}), encoding="utf-8")
        variants = []
        missing = self.root / "handoff-missing-completeness.json"
        missing.write_text(json.dumps({key: value for key, value in handoff.items()
                                       if key != "structural_completeness"}), encoding="utf-8")
        variants.append(("missing_structural_completeness", self.vp009("--impact-handoff", missing.name),
                         "FX-I2", "structural_completeness_not_complete"))
        variants.append(("partial", self.vp009("--impact-handoff", "handoff-partial.json"),
                         "FX-I2", "structural_completeness_not_complete"))
        variants.append(("gaps", self.vp009("--impact-handoff", "handoff-gaps.json"),
                         "FX-I2", "verification_relevant_gaps_present"))
        no_triggers = self.run_builder("--changed-file", "src/pay/callback.py", "--impact-handoff", "handoff.json",
                                       "--profiles", "p1.json")
        variants.append(("no_triggers", no_triggers, "FX-T1", "trigger_not_evaluated"))
        self.drop_impact_paths("FX-I2")
        variants.append(("no_impact_paths", self.vp009(), "FX-I2", "impact_paths_missing"))
        for name, result, case_id, reason in variants:
            with self.subTest(variant=name):
                draft = self.parsed(result)
                self.assertEqual(unresolved(draft, case_id), reason)
                self.assertNotIn(case_id, [item["case_id"] for item in draft["excluded_cases"]])
                self.assertEqual(draft["selected_cases"]["direct"], ["FX-A1", "FX-A2"])
                self.assert_each_case_once(draft)

    def test_vp010_missing_or_unrecognized_selection_policy_is_selected_conservatively(self):
        # CR-004: a case with no selection_policy and one with an unrecognized policy are selected as direct
        # through the fallback and are never excluded.
        cases = copy.deepcopy(self.cases)
        cases["cases"].append({"id": "FX-N1", "freshness_policy": "fresh_required",
                               "existing_check": "tests/pay/test_callback.py::CallbackTests.test_n1"})
        cases["cases"].append({"id": "FX-N2", "selection_policy": "sometimes", "freshness_policy": "fresh_required",
                               "existing_check": "tests/pay/test_callback.py::CallbackTests.test_n2"})
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        for case_id in ("FX-N1", "FX-N2"):
            with self.subTest(case=case_id):
                self.assertIn(case_id, draft["selected_cases"]["direct"])
                self.assertEqual(self.decision(draft, case_id)["selection_source"], "fallback_conservative")
                self.assertNotIn(case_id, [item["case_id"] for item in draft["excluded_cases"]])
                self.assertNotIn(case_id, [item["case_id"] for item in draft["unresolved_cases"]])
        for case_id in ALL_CASES:
            if case_id in draft["selected_cases"]["direct"] + draft["selected_cases"]["impacted_regression"]:
                self.assertEqual(self.decision(draft, case_id)["selection_source"], "deterministic", case_id)

    def test_vp011_profiles_are_opaque_data(self):
        first = self.parsed(self.vp009())
        second = self.parsed(self.vp009("--profiles", "p2.json"))
        self.assertEqual(first["selected_cases"], second["selected_cases"])
        for item in second["decisions"]:
            self.assertEqual((item["runner_profile"], item["runner"]), ("jvm", "maven-surefire"))
        self.assertEqual(second["runner_profile_gaps"], [])

    def test_vp011_missing_profile_file_is_a_gap_not_a_default_runner(self):
        result = self.vp009("--profiles", "absent.json")
        draft = self.parsed(result)
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profiles_missing"), ("FX-A2", "profiles_missing"),
                          ("FX-I1", "profiles_missing")])
        self.assertIsNone(draft["builder"]["inputs"]["profiles_sha256"])
        for item in draft["decisions"]:
            self.assertNotIn("runner_profile", item)
            self.assertNotIn("runner", item)
        for forbidden in ('"command"', '"scoped_execution"', '"runner"', '"expected_test_ids"'):
            self.assertNotIn(forbidden, result.stdout)

    def test_vp011_unbound_ambiguous_and_unknown_profiles_are_gaps(self):
        cases = copy.deepcopy(self.cases)
        cases["cases"][0]["existing_check"] = "docs/checklist.md::item"
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profile_unbound")])
        self.assertNotIn("runner", self.decision(draft, "FX-A1"))
        self.assertEqual(self.decision(draft, "FX-A2")["runner"], "unittest")

        self.write_projection()
        both = {"version": 1, "profiles": [
            {"id": "one", "runner": "r1", "evidence": "scoped", "test_globs": ["tests/**"]},
            {"id": "two", "runner": "r2", "evidence": "scoped", "test_globs": ["tests/pay/*.py"]}]}
        (self.root / "both.json").write_text(json.dumps(both), encoding="utf-8")
        draft = self.parsed(self.vp009("--profiles", "both.json"))
        self.assertEqual({(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]},
                         {("FX-A1", "profile_ambiguous"), ("FX-A2", "profile_ambiguous"),
                          ("FX-I1", "profile_ambiguous")})

        cases = copy.deepcopy(self.cases)
        cases["cases"][0]["runner_profile"] = "nope"
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profile_unknown")])

    def test_builder_source_names_no_runner_or_build_tool(self):
        source = SCRIPT.read_text(encoding="utf-8")
        for token in ("unittest", "maven", "mvn", "pytest", "npm", "gradle"):
            self.assertIsNone(re.search(token, source, re.IGNORECASE), token)

    def test_refusals_and_invalid_content_print_an_error_object(self):
        self.plan_md.write_text("verification plan fixture\nchanged\n", encoding="utf-8")
        stale = self.vp009()
        output = self.parsed(stale, 2)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        self.write_projection()
        mismatch = self.vp009("--verification-plan-ref", "plans/other.md")
        output = self.parsed(mismatch, 1)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        cases = copy.deepcopy(self.cases)
        cases["cases"].append(copy.deepcopy(cases["cases"][0]))
        self.write_projection(cases)
        output = self.parsed(self.vp009(), 1)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        self.write_projection()
        output = self.parsed(self.vp009("--impact-handoff", "missing-handoff.json"), 2)
        self.assertIsNone(output["draft"])
        output = self.parsed(self.run_builder("--changed-file", "../escape.py"), 2)
        self.assertIsNone(output["draft"])


if __name__ == "__main__":
    unittest.main()
