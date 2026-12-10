#!/usr/bin/env python3
"""Spec-first acceptance tests for check_result_contract.py (Block A, VP-001 to VP-009).

Every test drives the check through its CLI in a tempfile workspace W1 that has no `.git`. Fixtures
W1, D1 to D4, R1 to R4 and E1 come from the verification plan; argument names, exit codes, output keys
and codes come from the spec's frozen literals. No test imports the script.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_REL = Path(".agents/scripts/check_result_contract.py")
DATA_REL = Path(".agents/orchestration/result-contract")
CONTRACT = "result-contract/v1"
BEGIN, END = "RESULT_CONTRACT_BEGIN", "RESULT_CONTRACT_END"
IMPACT_ARRAYS = ("changed_symbols", "verified_consumers", "verified_dependencies", "behavior_refs",
                 "risk_signals", "verification_relevant_gaps")
GATE = ".claude/CLAUDE.md"


def drop_none(obj: dict) -> dict:
    return {key: value for key, value in obj.items() if value is not None}


def build_dispatch(**changes) -> dict:
    """D1; a keyword set to None removes the key."""
    base = {
        "result_contract": CONTRACT, "dispatch_id": "impl-001", "invocation_kind": "workflow",
        "agent": "implementer", "variant": "implementer.change", "workflow_id": "wf-fixture",
        "current_state": "IMPLEMENTATION",
        "allowed_events": ["implementation_ready", "compile_failed", "blocked"],
        "mutation_boundary": {"ownership": "approved_production", "write_intent": "production",
                              "baseline_required": True},
        "agent_config": {"runtime": "omp", "model": "m1", "repository_root": None},
    }
    base.update(changes)
    return drop_none(base)


def build_result(root: Path, **changes) -> dict:
    """R1; a keyword set to None removes the key."""
    base = {
        "result_contract": CONTRACT, "variant": "implementer.change", "invocation_kind": "workflow",
        "dispatch_id": "impl-001", "agent": "implementer", "executor_agent": "implementer",
        "workflow_id": "wf-fixture", "current_state": "IMPLEMENTATION",
        "proposed_event": "implementation_ready",
        "context_preflight": {
            "status": "complete", "repository_root": str(root), "runtime": "omp", "resolved_model": "m1",
            "authoritative_gate": GATE, "bootstrap_gate_path": "not_injected",
            "bootstrap_gate_sha256": "not_injected",
            "role_instruction": ".agents/agent_instructions/implementer.md",
            "nested_instruction_paths": [], "skills_loaded": [],
        },
        "changed_paths": ["src/a.py"], "gaps": [],
        "result": {
            "compile_validation": {"commands": ["c"], "result": "passed", "mode": "executed"},
            "impact_handoff": {"changed_files": ["src/a.py"], **{key: [] for key in IMPACT_ARRAYS},
                               "structural_completeness": "complete", "unknowns": []},
            "documentation_updates": [], "comment_coverage": [],
        },
    }
    base.update(changes)
    return drop_none(base)


def build_evidence(**changes) -> dict:
    """E1."""
    base = {"dispatch_id": "impl-001", "method": "baseline_comparison", "baseline_ref": "b.json",
            "actual_changed_paths": ["src/a.py"], "out_of_scope_paths": []}
    base.update(changes)
    return drop_none(base)


class CheckResultContractTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w1 = Path(tmp.name)
        (self.w1 / SCRIPT_REL).parent.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / SCRIPT_REL, self.w1 / SCRIPT_REL)
        shutil.copytree(REPO_ROOT / DATA_REL, self.w1 / DATA_REL)
        (self.w1 / ".claude").mkdir()
        shutil.copy2(REPO_ROOT / GATE, self.w1 / GATE)
        instructions = self.w1 / ".agents/agent_instructions"
        instructions.mkdir(parents=True)
        for role in ("implementer", "worker"):
            (instructions / f"{role}.md").write_text("", encoding="utf-8")
        (self.w1 / "work").mkdir()
        self.counter = 0

    # --- fixtures -------------------------------------------------------------------------------

    def d1(self, **changes) -> dict:
        dispatch = build_dispatch(**changes)
        if "agent_config" in dispatch:
            dispatch["agent_config"]["repository_root"] = str(self.w1)
        return dispatch

    def r1(self, **changes) -> dict:
        return build_result(self.w1, **changes)

    def with_result(self, result: dict, **changes) -> dict:
        """Copy of a result with `result.*` or top-level keys replaced; a None value removes the key."""
        updated = copy.deepcopy(result)
        for key, value in changes.items():
            updated[key] = value
        return drop_none(updated)

    def d2(self, **changes) -> dict:
        return self.d1(**{"dispatch_id": "wk-001", "agent": "worker", **changes})

    def r2(self, **changes) -> dict:
        result = self.r1(agent="worker", executor_agent="worker", dispatch_id="wk-001", status="completed",
                         proposed_event=None)
        result["context_preflight"]["role_instruction"] = ".agents/agent_instructions/worker.md"
        return self.with_result(result, **changes)

    def d3(self, **changes) -> dict:
        return self.d2(**{"invocation_kind": "direct", "workflow_id": None, "current_state": None,
                          "allowed_events": [], **changes})

    def r3(self, **changes) -> dict:
        return self.r2(**{"invocation_kind": "direct", "workflow_id": None, "current_state": None, **changes})

    def d4(self, **changes) -> dict:
        return self.d3(**{"invocation_kind": "nested", "parent": {"role": "implementer", "id": "p1"},
                          "dispatch_id": "wk-004", **changes})

    def r4(self, **changes) -> dict:
        return self.r3(**{"invocation_kind": "nested", "parent": {"role": "implementer", "id": "p1"},
                          "dispatch_id": "wk-004", **changes})

    # --- CLI driver -----------------------------------------------------------------------------

    def put(self, name: str, data) -> str:
        self.counter += 1
        rel = f"work/{self.counter:03d}-{name}"
        text = data if isinstance(data, str) else json.dumps(data, indent=2)
        (self.w1 / rel).write_text(text, encoding="utf-8")
        return rel

    def run_raw(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT_REL), "--root", str(self.w1), *args],
                              cwd=self.w1, capture_output=True, text=True, encoding="utf-8", check=False)

    def check(self, dispatch: dict, result, evidence: dict | None = None, *extra: str):
        """Run the check; `result` is a dict (JSON file) or a str (stored as text). Returns (code, out)."""
        args = ["--dispatch", self.put("dispatch.json", dispatch),
                "--result", self.put("result.json" if isinstance(result, dict) else "result.txt", result)]
        if evidence is not None:
            args += ["--boundary-evidence", self.put("boundary.json", evidence)]
        proc = self.run_raw(*args, *extra)
        self.last = proc
        return proc.returncode, self.parse(proc)

    def parse(self, proc: subprocess.CompletedProcess) -> dict:
        try:
            return json.loads(proc.stdout)
        except ValueError:
            self.fail(f"stdout is not JSON: {proc.stdout!r} stderr={proc.stderr!r}")

    @staticmethod
    def block(result: dict) -> str:
        return f"Prose before.\n{BEGIN}\n{json.dumps(result, indent=2)}\n{END}\nProse after.\n"

    def error_codes(self, out: dict) -> list:
        return [error["code"] for error in out["schema"]["errors"]]

    def assert_exit(self, outcome, code, expected_code, schema, boundary=None, reason=None, error=None) -> None:
        self.assertEqual(code, expected_code, self.last.stdout + self.last.stderr)
        self.assertEqual(outcome["schema"]["outcome"], schema)
        if boundary is not None:
            self.assertEqual(outcome["dispatch_boundary"]["outcome"], boundary)
        if reason is not None:
            self.assertIn(reason, outcome["dispatch_boundary"]["reasons"])
        if error is not None:
            self.assertIn(error, self.error_codes(outcome))

    def assert_valid(self, dispatch, result, evidence) -> dict:
        code, out = self.check(dispatch, result, evidence)
        self.assert_exit(out, code, 0, "valid", "verified")
        return out

    def assert_violated(self, dispatch, result, evidence, reason, boundary="violated") -> None:
        code, out = self.check(dispatch, result, evidence)
        self.assert_exit(out, code, 3, "valid", boundary, reason)

    def assert_invalid(self, dispatch, result, evidence, error) -> dict:
        code, out = self.check(dispatch, result, evidence)
        self.assert_exit(out, code, 1, "invalid", error=error)
        return out

    def invalid_vp001_result(self) -> dict:
        result = self.r1(changed_paths="src/a.py")
        del result["result"]["compile_validation"]
        return result

    def test_w05e_dispatch_description_uses_canonical_schema_and_registry(self):
        dispatches=[self.d1(),self.d1(current_state="REMEDIATION"),self.d2(),self.d3(),self.d4()]
        for variant,agent,state in (("implementer.prepare","implementer","PREPARE_CODEBASE"),
            ("tester.pre","tester","PRE_IMPLEMENT_TESTING"),("tester.verify","tester","TESTING"),
            ("reviewer.review","code_reviewer","CODE_REVIEW")):
            dispatches.append(self.d1(variant=variant,agent=agent,current_state=state))
        for dispatch in dispatches:
            with self.subTest(variant=dispatch["variant"],kind=dispatch["invocation_kind"],agent=dispatch["agent"]):
                ref=self.put("dispatch.json",dispatch)
                before=(self.w1/ref).read_bytes()
                names=set((self.w1/"work").iterdir())
                args=("--dispatch",ref,"--describe-dispatch")
                proc=self.run_raw(*args)
                self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                out=self.parse(proc)
                self.assertEqual(out["source"]["dispatch_sha256"],hashlib.sha256(before).hexdigest())
                self.assertEqual(out["identity"]["agent"],dispatch["agent"])
                self.assertEqual(out["identity"]["executor_agent"],dispatch["agent"])
                self.assertEqual(out["identity"]["dispatch_id"],dispatch["dispatch_id"])
                self.assertEqual(out["allowed_events"],dispatch["allowed_events"])
                for kind,name in (("envelope","envelope.schema.json"),("result",out["registry_row"]["schema"])):
                    self.assertEqual(out["schemas"][kind],json.loads((self.w1/DATA_REL/name).read_text()))
                self.assertEqual(set(out["factual_field_template"]["result"]),set(out["schemas"]["result"]["required"]))
                self.assertIn("gaps",out["factual_field_template"])
                self.assertEqual("status" in out["required_fields"],dispatch["agent"]=="worker")
                self.assertEqual("proposed_event" in out["forbidden_fields"],dispatch["agent"]=="worker")
                self.assertFalse(out["template_is_return"])
                self.assertFalse(out["transition_authorized"])
                self.assertEqual(out["dispatch_boundary"]["outcome"],"not_verified")
                self.assertEqual(self.run_raw(*args).stdout,proc.stdout)
                self.assertEqual((self.w1/ref).read_bytes(),before)
                self.assertEqual(set((self.w1/"work").iterdir()),names)
        ref=self.put("bad-dispatch.json",self.d1(variant="unknown"))
        proc=self.run_raw("--dispatch",ref,"--describe-dispatch")
        self.assertEqual(proc.returncode,2)
        self.assertTrue(self.parse(proc)["refused"])
        ref=self.put("dispatch.json",self.d1())
        for extra in (("--build-envelope",),("--validate-registry",),("--output","work/forbidden.json")):
            proc=self.run_raw("--dispatch",ref,"--describe-dispatch",*extra)
            self.assertEqual(proc.returncode,2)
        self.assertFalse((self.w1/"work/forbidden.json").exists())

    def test_w05a_build_envelope_derives_only_identity(self) -> None:
        for dispatch, complete in ((self.d1(), self.r1()), (self.d3(), self.r3()),
                                   (self.d4(), self.r4())):
            with self.subTest(kind=dispatch["invocation_kind"]):
                facts = {key: value for key, value in complete.items() if key not in
                         {"result_contract", "variant", "invocation_kind", "dispatch_id",
                          "agent", "executor_agent", "workflow_id", "current_state", "parent"}}
                dref = self.put("dispatch.json", dispatch)
                rref = self.put("raw.txt", self.block(facts))
                before = (self.w1 / rref).read_bytes()
                proc = self.run_raw("--dispatch", dref, "--result", rref, "--build-envelope")
                out = self.parse(proc)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(out["candidate_envelope"], complete)
                self.assertEqual(out["source"]["raw_return_sha256"], hashlib.sha256(before).hexdigest())
                self.assertEqual(out["source"]["dispatch_sha256"],
                                 hashlib.sha256((self.w1 / dref).read_bytes()).hexdigest())
                self.assertEqual(out["dispatch_boundary"]["outcome"], "not_verified")
                self.assertFalse(out["transition_authorized"])
                self.assertEqual((self.w1 / rref).read_bytes(), before)
                replay = self.run_raw("--dispatch", dref, "--result", rref, "--build-envelope")
                self.assertEqual(self.parse(replay), out)

    def test_w05a_build_envelope_rejects_conflicts_and_missing_facts(self) -> None:
        for result, expected in (
            (self.r1(dispatch_id="other"), "identity_mismatch"),
            (self.r1(executor_agent="worker"), "identity_mismatch"),
            (self.r1(parent={"role": "implementer", "id": "p"}), "identity_field_forbidden"),
            (self.r1(context_preflight=None), "schema_violation"),
            (self.r1(gaps=None), "schema_violation"),
            (self.r1(changed_paths=None), "schema_violation"),
            (self.r1(extra_field=True), "schema_violation"),
        ):
            with self.subTest(expected=expected, keys=list(result)):
                code, out = self.check(self.d1(), result, None, "--build-envelope")
                self.assertEqual(code, 1, self.last.stdout + self.last.stderr)
                self.assertIn(expected, self.error_codes(out))
                self.assertNotIn("candidate_envelope", out)
                self.assertFalse(out["transition_authorized"])
        facts = self.r1()
        del facts["dispatch_id"]
        # Existing acceptance semantics must not infer omitted identity.
        self.assert_invalid(self.d1(), facts, build_evidence(), "schema_violation")
        code, out = self.check(self.d1(), self.r1(), None, "--build-envelope",
                               "--output", "work/forbidden.json")
        self.assertEqual(code, 2, self.last.stdout + self.last.stderr)
        self.assertFalse((self.w1 / "work/forbidden.json").exists())

    def test_w05a_build_envelope_assurance_identity(self) -> None:
        assurance = {"bundle_sha256": "a" * 64, "prompt_sha256": "b" * 64}
        dispatch = self.d1(assurance=assurance)
        code, out = self.check(dispatch, self.r1(), None, "--build-envelope")
        self.assertEqual(code, 0, self.last.stdout + self.last.stderr)
        self.assertEqual(out["candidate_envelope"]["bundle_sha256"], assurance["bundle_sha256"])
        self.assertEqual(out["candidate_envelope"]["prompt_sha256"], assurance["prompt_sha256"])
        code, out = self.check(dispatch, self.r1(bundle_sha256="c" * 64), None, "--build-envelope")
        self.assertEqual(code, 1, self.last.stdout + self.last.stderr)
        self.assertIn("identity_mismatch", self.error_codes(out))
        self.assertNotIn("candidate_envelope", out)

    # --- VP-001 / PRE-O-001 ---------------------------------------------------------------------

    def test_vp001_transport_independence_and_payload_errors(self) -> None:
        dispatch, evidence = self.d1(), build_evidence()
        valid = self.r1()
        code_json, out_json = self.check(dispatch, valid, evidence)
        stdout_json = self.last.stdout
        code_text, out_text = self.check(dispatch, self.block(valid), evidence)
        self.assertEqual((code_json, code_text), (0, 0), self.last.stdout + self.last.stderr)
        self.assertEqual(stdout_json, self.last.stdout)
        self.assertEqual(out_json["schema"]["outcome"], "valid")

        invalid = self.invalid_vp001_result()
        code_json, out_json = self.check(dispatch, invalid, evidence)
        code_text, out_text = self.check(dispatch, self.block(invalid), evidence)
        self.assertEqual((code_json, code_text), (1, 1))
        self.assertEqual(out_json["schema"]["errors"], out_text["schema"]["errors"])
        violations = [error["path"] for error in out_json["schema"]["errors"]
                      if error["code"] == "schema_violation"]
        self.assertEqual(len(violations), 2, out_json["schema"]["errors"])
        self.assertTrue(any("changed_paths" in path for path in violations), violations)
        self.assertTrue(any("result.compile_validation" in path for path in violations), violations)

        self.assert_invalid(dispatch, "prose only, no marker block\n", evidence, "payload_not_found")
        two = self.block(valid) + self.block(valid)
        self.assert_invalid(dispatch, two, evidence, "payload_ambiguous")
        self.assert_invalid(dispatch, self.r1(result_contract=None), evidence, "contract_marker_missing")
        self.assert_invalid(dispatch, self.r1(result_contract="result-contract/v2"), evidence,
                            "contract_version_mismatch")

        # CR-001: a non-object `result` is a schema violation at `result`, not a crash.
        for bad in ("not an object", ["not", "an", "object"]):
            with self.subTest(result=bad):
                out = self.assert_invalid(dispatch, self.r1(result=bad), evidence, "schema_violation")
                self.assertEqual(set(out), {"result_contract", "dispatch_id", "variant", "schema",
                                            "dispatch_boundary", "transition", "context_preflight",
                                            "transition_authorized"})
                self.assertTrue(any(error["code"] == "schema_violation" and "result" in error["path"]
                                    for error in out["schema"]["errors"]), out["schema"]["errors"])

        # CR-005: a raw U+2028 inside a string value must not change the verdict between transports.
        raw = self.r1()
        raw["result"]["compile_validation"]["commands"] = ["c\u2028d"]
        raw_text = json.dumps(raw, indent=2, ensure_ascii=False)
        self.assertIn("\u2028", raw_text)
        code_json, _ = self.check(dispatch, raw_text, evidence)
        stdout_json = self.last.stdout
        code_text, _ = self.check(dispatch, f"Prose before.\n{BEGIN}\n{raw_text}\n{END}\nProse after.\n", evidence)
        self.assertEqual((code_json, code_text), (0, 0), self.last.stdout + self.last.stderr)
        self.assertEqual(stdout_json, self.last.stdout)

    # --- VP-002 / PRE-O-002 ---------------------------------------------------------------------

    def test_vp002_unregistered_combinations_are_refused_and_registry_is_validated(self) -> None:
        refused = {"agent tester": self.d1(agent="tester"),
                   "state PREPARE_CODEBASE": self.d1(current_state="PREPARE_CODEBASE"),
                   "variant worker.production": self.d1(variant="worker.production")}
        for name, dispatch in refused.items():
            with self.subTest(dispatch=name):
                output = "work/refused.out.json"
                code, out = self.check(dispatch, self.r1(), build_evidence(), "--output", output)
                self.assertEqual(code, 2, self.last.stdout + self.last.stderr)
                self.assertIs(out["refused"], True)
                codes = [error["code"] if isinstance(error, dict) else error for error in out["errors"]]
                self.assertIn("variant_not_registered", codes)
                self.assertFalse((self.w1 / output).exists())

        self.assert_invalid(self.d1(), self.r1(variant="other.variant"), build_evidence(), "variant_mismatch")

        self.assertEqual(self.run_raw("--validate-registry").returncode, 0)
        registry_path = self.w1 / DATA_REL / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        rows = registry if isinstance(registry, list) else next(
            value for value in registry.values()
            if isinstance(value, list) and value and isinstance(value[0], dict))
        rows.append(copy.deepcopy(rows[0]))
        registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
        proc = self.run_raw("--validate-registry")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    # --- VP-003 / PRE-O-003 ---------------------------------------------------------------------

    def test_vp003_direct_and_nested_identity_rules(self) -> None:
        self.assert_valid(self.d3(), self.r3(), build_evidence(dispatch_id="wk-001"))
        self.assert_valid(self.d4(), self.r4(), build_evidence(dispatch_id="wk-004"))

        self.assert_invalid(self.d3(), self.r3(workflow_id="x"), build_evidence(dispatch_id="wk-001"),
                            "identity_field_forbidden")
        self.assert_invalid(self.d4(), self.r4(parent=None), build_evidence(dispatch_id="wk-004"),
                            "identity_field_missing")

        for name, change in (("workflow_id", {"workflow_id": "wf-other"}),
                             ("current_state", {"current_state": "REMEDIATION"}),
                             ("dispatch_id", {"dispatch_id": "impl-999"})):
            with self.subTest(field=name):
                self.assert_violated(self.d1(), self.r1(**change), build_evidence(), "identity_mismatch")

    # --- VP-004 / PRE-O-004 ---------------------------------------------------------------------

    def test_vp004_non_success_results_are_valid_and_status_event_rules(self) -> None:
        worker_evidence = build_evidence(dispatch_id="wk-001")
        for status in ("needs_escalation", "blocked"):
            with self.subTest(status=status):
                out = self.assert_valid(self.d2(), self.r2(status=status), worker_evidence)
                self.assertEqual(out["transition"]["outcome"], "not_evaluated")

        blocked = self.r1(proposed_event="blocked")
        blocked["result"]["compile_validation"]["result"] = "blocked"
        out = self.assert_valid(self.d1(), blocked, build_evidence())
        self.assertEqual(out["transition"]["outcome"], "not_evaluated")
        self.assertIs(out["transition"]["in_allowed_events"], True)

        out = self.assert_valid(self.d1(), self.r1(proposed_event="not_an_event"), build_evidence())
        self.assertIs(out["transition"]["in_allowed_events"], False)
        self.assertIs(out["transition_authorized"], False)

        for name, dispatch, result, error in (
                ("event for worker", self.d2(), self.r2(proposed_event="implementation_ready"),
                 "proposed_event_forbidden"),
                ("status for implementer", self.d1(), self.r1(status="completed"), "status_not_allowed"),
                ("unknown worker status", self.d2(), self.r2(status="done"), "status_not_allowed"),
                ("worker executor", self.d2(), self.r2(executor_agent="implementer"),
                 "executor_agent_mismatch")):
            with self.subTest(case=name):
                self.assert_invalid(dispatch, result, worker_evidence if dispatch["agent"] == "worker"
                                    else build_evidence(), error)

    def test_vp004_data_directory_holds_exactly_the_registered_files(self) -> None:
        directory = REPO_ROOT / DATA_REL
        self.assertTrue(directory.is_dir(), f"{DATA_REL} is missing")
        self.assertEqual(sorted(path.name for path in directory.iterdir()),
                         ["envelope.schema.json", "implementer-change.schema.json", "implementer-prepare.schema.json",
                          "registry.json", "reviewer-review.schema.json", "tester-pre.schema.json", "tester-verify.schema.json"])

    def test_delivery_stage_variants_actual_checker(self):
        cases = [
            ("implementer.prepare", "implementer", "PREPARE_CODEBASE", "codebase_prepared", "preparation_blocked",
             {"codebase_preparation_manifest_ref": "manifest.json",
              "compile_validation": {"commands": ["compile"], "result": "passed", "mode": "executed"}},
             {"codebase_preparation_manifest_ref": None,
              "compile_validation": {"commands": [], "result": "blocked", "mode": "executed"}}),
            ("tester.pre", "tester", "PRE_IMPLEMENT_TESTING", "baseline_ready", "pre_testing_blocked",
             {"pre_test_report": {"status": "ready", "cycle_token": "pre-token", "report_ref": "pre.md", "manifest_ref": "manifest.json"}},
             {"pre_test_report": {"status": "blocked", "cycle_token": "pre-token", "report_ref": None, "manifest_ref": None}}),
            ("tester.verify", "tester", "TESTING", "tests_passed", "testing_blocked",
             {"test_report": {"status": "passed", "cycle_token": "test-token", "report_ref": "test.json"}},
             {"test_report": {"status": "blocked", "cycle_token": "test-token", "report_ref": None}}),
            ("reviewer.review", "code_reviewer", "CODE_REVIEW", "review_accepted", "blocked",
             {"review_summary": {"assessment": "no blocking findings"}, "review_findings": [], "documentation_comment_findings": []},
             {"review_summary": {"assessment": "block"}, "review_findings": [], "documentation_comment_findings": []}),
        ]
        for variant, agent, stage, success, failure, good, bad in cases:
            with self.subTest(stage=stage):
                review = agent == "code_reviewer"
                boundary = {"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review}
                dispatch = self.d1(variant=variant, agent=agent, current_state=stage,
                                   allowed_events=[success, failure], mutation_boundary=boundary)
                evidence = build_evidence(actual_changed_paths=[], method="tool_history" if review else "baseline_comparison",
                                          mutation_observed=False)
                result = self.r1(variant=variant, agent=agent, executor_agent=agent, current_state=stage,
                                 changed_paths=[], proposed_event=success, result=good)
                result["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                out = self.assert_valid(dispatch, result, evidence)
                self.assertFalse(out["transition_authorized"])
                failed = copy.deepcopy(result)
                failed.update(proposed_event=failure, result=bad)
                self.assert_valid(dispatch, failed, evidence)
                self.assert_invalid(dispatch, {**failed, "proposed_event": success}, evidence, "stage_result_inconsistent")
                missing = {**result, "result": {}}
                self.assert_invalid(dispatch, missing, evidence, "schema_violation")
                other = {**result, "dispatch_id": "different"}
                self.assert_violated(dispatch, other, evidence, "identity_mismatch")

    # --- VP-005 / PRE-O-005 ---------------------------------------------------------------------

    def test_vp005_three_outcomes_are_separate(self) -> None:
        code, out = self.check(self.d1(), self.r1())
        self.assert_exit(out, code, 3, "valid", "not_verified", "boundary_evidence_missing")
        self.assertEqual(out["transition"]["outcome"], "not_evaluated")
        self.assertNotIn("valid", out)
        self.assertNotIn("accepted", out)
        self.assertIs(out["transition_authorized"], False)

        code, out = self.check(self.d1(), self.invalid_vp001_result(), build_evidence())
        self.assert_exit(out, code, 1, "invalid", "not_verified", "schema_invalid")

    # --- VP-006 / PRE-O-005 ---------------------------------------------------------------------

    def test_vp006_boundary_evidence_methods_in_a_non_git_workspace(self) -> None:
        self.assertFalse((self.w1 / ".git").exists())
        worker_id = {"dispatch_id": "wk-001"}

        none_boundary = {"ownership": "approved_production", "write_intent": "none", "baseline_required": False}
        quiet = self.r2(changed_paths=[])
        quiet["result"]["impact_handoff"]["changed_files"] = []
        dispatch = self.d2(mutation_boundary=none_boundary)
        self.assert_valid(dispatch, quiet, build_evidence(method="tool_history", mutation_observed=False,
                                                          **worker_id, baseline_ref=None,
                                                          actual_changed_paths=None, out_of_scope_paths=None))
        self.assert_violated(dispatch, quiet, build_evidence(method="tool_history", mutation_observed=True,
                                                             **worker_id, baseline_ref=None,
                                                             actual_changed_paths=None, out_of_scope_paths=None),
                             "mutation_conflicts_with_write_intent_none")

        support = self.d2(mutation_boundary={"ownership": "approved_production",
                                             "write_intent": "support_artifacts", "baseline_required": False})
        iso_base = {"method": "isolation", "baseline_ref": None, "actual_changed_paths": None,
                    "out_of_scope_paths": None, **worker_id}
        self.assert_valid(support, self.r2(), build_evidence(isolation={"tool": "t", "path_scope": "p"},
                                                             **iso_base))
        self.assert_violated(support, self.r2(), build_evidence(**iso_base), "isolation_evidence_missing",
                             boundary="not_verified")

        self.assert_violated(self.d1(), self.r1(), build_evidence(method="tool_history", baseline_ref=None,
                                                                  actual_changed_paths=None,
                                                                  out_of_scope_paths=None),
                             "boundary_evidence_method_mismatch", boundary=None)

    # --- VP-007 / PRE-O-006 ---------------------------------------------------------------------

    def test_vp007_digest_and_delta_rules(self) -> None:
        digests = {"bundle_sha256": "a" * 64, "prompt_sha256": "b" * 64}
        assured = self.d1(assurance=dict(digests))
        self.assert_valid(assured, self.r1(**digests), build_evidence())
        for key in digests:
            with self.subTest(digest=key):
                self.assert_violated(assured, self.r1(**{**digests, key: "c" * 64}), build_evidence(),
                                     "identity_mismatch")
        self.assert_invalid(assured, self.r1(), build_evidence(), "identity_field_missing")

        self.assert_violated(self.d1(), self.r1(), build_evidence(actual_changed_paths=["src/a.py", "src/b.py"]),
                             "changed_paths_mismatch")
        self.assert_violated(self.d1(), self.r1(), build_evidence(out_of_scope_paths=["x"]), "out_of_scope_paths")

        # CR-004: a non-string element in the evidence path list makes the evidence unusable.
        self.assert_violated(self.d1(), self.r1(), build_evidence(actual_changed_paths=[{}]),
                             "boundary_evidence_missing", boundary="not_verified")

        empty_delta = self.r1()
        empty_delta["result"]["impact_handoff"]["changed_files"] = []
        self.assert_invalid(self.d1(), empty_delta, build_evidence(), "impact_changed_files_mismatch")

    # --- VP-008 / PRE-O-006 ---------------------------------------------------------------------

    def test_vp008_receipt_rules_and_gate_performed(self) -> None:
        out = self.assert_valid(self.d1(), self.r1(), build_evidence())
        self.assertEqual(out["context_preflight"], {"receipt": "valid", "gate_performed": "not_verified"})
        out = self.assert_valid(self.d1(), self.r1(), build_evidence(gate_paths_read=[GATE]))
        self.assertEqual(out["context_preflight"]["gate_performed"], "not_verified")

        self.assertFalse((self.w1 / ".codex/AGENTS.md").exists())
        for name, receipt, reason in (("absent gate", {"authoritative_gate": ".codex/AGENTS.md"},
                                       "gate_path_unresolvable"),
                                      ("status", {"status": "ok"}, "receipt_incomplete"),
                                      ("model", {"resolved_model": "m2"}, "receipt_mismatch")):
            with self.subTest(case=name):
                result = self.r1()
                result["context_preflight"].update(receipt)
                self.assert_violated(self.d1(), result, build_evidence(), reason, boundary="not_verified")

    # --- VP-009 / PRE-O-007 ---------------------------------------------------------------------

    def test_vp009_emit_impact_handoff(self) -> None:
        dispatch, evidence = self.d1(), build_evidence()
        valid = self.r1()
        emitted = "work/impact-1.json"
        code, _ = self.check(dispatch, valid, evidence, "--emit-impact-handoff", emitted)
        self.assertEqual(code, 0, self.last.stdout + self.last.stderr)
        self.assertEqual(json.loads((self.w1 / emitted).read_text(encoding="utf-8")),
                         valid["result"]["impact_handoff"])

        incomplete = self.r1()
        del incomplete["result"]["impact_handoff"]["structural_completeness"]
        emitted = "work/impact-2.json"
        code, _ = self.check(dispatch, incomplete, evidence, "--emit-impact-handoff", emitted)
        self.assertEqual(code, 0, self.last.stdout + self.last.stderr)
        handoff = json.loads((self.w1 / emitted).read_text(encoding="utf-8"))
        self.assertNotIn("structural_completeness", handoff)

        for name, result, evidence_arg, expected_code in (
                ("no evidence", valid, None, 3),
                ("invalid result", self.invalid_vp001_result(), evidence, 1)):
            with self.subTest(case=name):
                emitted = f"work/impact-{name.replace(' ', '-')}.json"
                code, _ = self.check(dispatch, result, evidence_arg, "--emit-impact-handoff", emitted)
                self.assertEqual(code, expected_code, self.last.stdout + self.last.stderr)
                self.assertFalse((self.w1 / emitted).exists())


if __name__ == "__main__":
    unittest.main()
