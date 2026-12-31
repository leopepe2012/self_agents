"""Spec-first baseline for the read-only test scope shadow analyzer (`.agents/scripts/shadow_test_scope.py`).

Expectations come only from the approved verification plan (VP-001..VP-005). Tests drive the public surface
(`analyze(root, workflow_ids)`, the command, `classify`) over disposable retained evidence and assert only the output
fields named in the implementation plan. Evidence is written the way the core records it (exact ref and digest
pointers), without running the core, so the class stays within seconds.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WORKSPACE = Path(__file__).resolve().parents[2]
SCRIPTS = WORKSPACE / ".agents" / "scripts"
ANALYZER = SCRIPTS / "shadow_test_scope.py"
ANALYZER_REF = ".agents/scripts/shadow_test_scope.py"
sys.path.insert(0, str(SCRIPTS))
from check_knowledge_targets import digest_bytes  # noqa: E402
from knowledge_bootstrap import canonical_bytes  # noqa: E402
from knowledge_core import pointer as read_pointer  # noqa: E402
from knowledge_plan_trace import declaration  # noqa: E402

PREFIX = ".agents/orchestration/runtime/"
MUTATION = "knowledge-core-boundary/v1"  # knowledge_core.py:MUTATION
RESOLUTION = "knowledge-core-resolution/v1"  # knowledge_core.py:RESOLUTION
CLAIM = "knowledge-core-dispatch-claim/v1"  # knowledge_core.py:CLAIM
REVIEW = "knowledge-core-review-boundary/v1"  # knowledge_core.py:REVIEW
X = b"x = 1\n"
X_SHA = hashlib.sha256(X).hexdigest()
X_CRLF_SHA = hashlib.sha256(X.replace(b"\n", b"\r\n")).hexdigest()
ABSENT_HEAD = "0" * 39 + "1"


def load_analyzer():
    if not ANALYZER.is_file():
        raise AssertionError(f"planned_missing_contract: {ANALYZER_REF} does not exist yet")
    spec = importlib.util.spec_from_file_location("shadow_test_scope_under_test", ANALYZER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StdinGuard:
    """A stdin that fails and records every read, so an analysis that tokenizes absent text is caught."""

    def __init__(self):
        self.reads = []

    def read(self, *args):
        self.reads.append(args)
        raise OSError("stdin is not available")

    readline = read


def git(root, *args, data=None, store=False):
    """Run git in a checkout, or against a bare object store; stdin is closed unless data is given."""
    where = ["--git-dir", str(root)] if store else ["-C", str(root)]
    stdin = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
    return subprocess.run(["git", *where, *args], check=True, capture_output=True, timeout=60, **stdin).stdout


def build_repo(root):
    """One tiny repository, all commits in one fast-import stream; returns {name: commit}."""
    git(root, "init", "-q")
    (Path(root) / ".gitignore").write_text(PREFIX + "\n", encoding="utf-8")
    parts = []

    def commit(name, parent, files):
        message = name.encode()
        parts.append(f"commit refs/fixture/{name}\ncommitter F <f@example.invalid> 1700000000 +0000\ndata {len(message)}\n".encode()
                     + message + b"\n")
        if parent:
            parts.append(f"from refs/fixture/{parent}\n".encode())
        for path, value in files.items():
            if value is None:
                parts.append(f"D {path}\n".encode())
            else:
                data, mode = value if isinstance(value, tuple) else (value, "100644")
                parts.append(f"M {mode} inline {path}\ndata {len(data)}\n".encode() + data + b"\n")

    commit("base", None, {"src/a.py": b"a = 1\n", "src/pkg/b.py": b"b = 1\n", "src/m.py": X,
                          "tests/test_a.py": b"import unittest\n", "docs/readme.md": b"hi\n",
                          "pytest.ini": b"[pytest]\n", "tests/test_b.py": b"import unittest\n"})
    commit("modified", "base", {"src/pkg/b.py": b"b = 2\n"})
    commit("added", "base", {"src/c.py": b"c = 1\n"})
    commit("deleted", "base", {"src/a.py": None})
    commit("exec", "base", {"src/m.py": (X, "100755")})
    commit("exec_modified", "exec", {"src/pkg/b.py": b"b = 2\n"})
    commit("tests_modified", "base", {"tests/test_a.py": b"import unittest\n# edited\n"})
    commit("root_c1", "base", {"c1": b"c = 1\n"})
    commit("tool_a", "base", {"tools/check": b"check = 1\n"})
    commit("tool_b", "tool_a", {"tools/check": b"check = 2\n"})
    commit("app", "base", {"src/app/[id]/page.tsx": b"id = 1\n", "src/app/i/page.tsx": b"i = 1\n"})
    commit("app_route", "app", {"src/app/[id]/page.tsx": b"id = 2\n"})
    commit("app_sibling", "app", {"src/app/i/page.tsx": b"i = 2\n"})
    git(root, "-c", "core.autocrlf=false", "fast-import", "--quiet", data=b"".join(parts))
    refs = git(root, "for-each-ref", "--format=%(refname:strip=2) %(objectname)", "refs/fixture").decode()
    return dict(line.split() for line in refs.splitlines())


def case(case_id, *, mandatory=True, freshness="reuse_if_valid", impact=("src/*.py",), expected="ok"):
    return {"id": case_id, "mandatory": mandatory, "freshness": freshness, "expected": expected,
            "impact": None if impact is None else list(impact)}


def command(text, case_ids, seconds=1.0, cwd="."):
    entry = {"command": text, "cwd": cwd, "exit_code": 0}
    if case_ids is not None:
        entry["case_ids"] = list(case_ids)
    if seconds is not None:
        entry["runner_seconds"] = seconds
    return entry


def scoped(group="g1", cases=("c1",), methods=("test_a.A.test_one", "test_a.A.test_two"), cwd="tests", root="X:/ws-a",
           source_file="tests/test_a.py", **faults):
    return {"group": group, "cases": list(cases), "methods": list(methods), "cwd": cwd, "root": root,
            "source_file": source_file, **faults}


def cycle(did, **overrides):
    """One delivered TESTING cycle. `results` maps case -> (result, mode[, classification]); None omits the row."""
    spec = {"did": did, "phase": "TESTING", "head": "base", "entries": {}, "cases": [case("c1")], "commands": None,
            "results": None, "changes": [], "scoped": None, "delivered": True, "corrupt": False,
            "unversioned": False, "malformed": False,
            # `slot` writes the report to the one canonical path, which the next such cycle overwrites.
            "slot": False,
            # kind: tester | mutation | review. `unlisted` keeps the receipt link but drops the boundary history entry.
            "kind": "tester", "unlisted": False, "receiptless": False, "accepted": True, "unpinned": False}
    spec.update(overrides)
    ids = [item["id"] for item in spec["cases"]]
    if spec["commands"] is None:
        spec["commands"] = [command(f"pytest tests/test_a.py -k {item}", [item]) for item in ids]
    if spec["results"] is None:
        spec["results"] = {item: ("passed", "executed") for item in ids}
    return spec


class Retained:
    """Writes the evidence a delivered cycle leaves behind, shaped after knowledge_core (see lines cited inline)."""

    def __init__(self, root, heads):
        self.root = Path(root)
        self.heads = heads

    def raw(self, wid, name, data):
        target = self.root / PREFIX / f"{wid}-evidence" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return {"ref": f"{PREFIX}{wid}-evidence/{name}", "sha256": digest_bytes(data)}

    def put(self, wid, kind, value):
        data = canonical_bytes(value)
        return self.raw(wid, f"core-{kind}-{digest_bytes(data)}.json", data)

    def workflow(self, wid, cycles):
        history, results = [], []
        for spec in cycles:
            resolution, receipt = self.cycle(wid, spec)
            if not spec["unlisted"]:
                history.append(resolution)
            if receipt is not None:
                results.append({"dispatch_id": spec["did"], "evidence": receipt})
        state = {"workflow_id": wid, "workflow_name": "wf_feature_development", "current_state": "CODE_REVIEW",
                 "execution": {"project_knowledge": {"boundary_history": history, "results": results}}}
        (self.root / PREFIX).mkdir(parents=True, exist_ok=True)
        (self.root / PREFIX / f"{wid}.json").write_bytes(canonical_bytes(state))

    def cycle(self, wid, spec):
        if spec["kind"] != "tester":
            return self.other(wid, spec)
        did, token, phase = spec["did"], "token-" + spec["did"], spec["phase"]
        pre = phase == "PRE_IMPLEMENT_TESTING"
        failed = any(row and row[0] == "failed" for row in spec["results"].values())
        evidence = []
        if spec["malformed"]:
            return self.raw(wid, f"core-resolution-{did}.json", b"{not json"), None

        # Verification plan: retained bytes, version-1 planning trace declaration (knowledge_plan_trace.declaration).
        rows = []
        for item in spec["cases"]:
            row = {"id": item["id"], "mandatory": item["mandatory"], "selection_policy": "always",
                   "freshness_policy": item["freshness"]}
            if item["impact"] is not None:
                row["impact_paths"] = item["impact"]
            if item["expected"] is not None:
                row["expected_result"] = item["expected"]
            rows.append(row)
        body = {"verification_plan": {"cases": rows}}
        if not spec["unversioned"]:
            body = {"planning_trace_version": 1, **body}
        # The approved plan is a workspace file, outside the workflow's evidence directory.
        vplan_ref = f".agents/plans/{wid}/verification-plan-{did}.md"
        vplan_bytes = ("# Verification\n\n```json\n" + json.dumps(body) + "\n```\n").encode()
        (self.root / vplan_ref).parent.mkdir(parents=True, exist_ok=True)
        (self.root / vplan_ref).write_bytes(vplan_bytes)
        vplan = {"ref": vplan_ref, "sha256": digest_bytes(vplan_bytes)}
        source_change = self.raw(wid, f"core-input-source-change-{did}.md", b"implementation report\n")
        baseline = self.put(wid, "baseline", {"contract": "knowledge-baseline/v2",
                                              "head": self.heads.get(spec["head"], spec["head"]),
                                              "entries": spec["entries"]})  # check_knowledge_targets.capture_v2_baseline
        ids = [item["id"] for item in spec["cases"]]
        plan = self.put(wid, "test-execution", {
            "workflow_id": wid, "workflow_name": "wf_feature_development", "verification_plan_ref": vplan["ref"],
            "source_change_ref": source_change["ref"], "testing_source_state": "IMPLEMENTATION", "draft": False,
            "unresolved_cases": [], "selected_cases": {"always": ids}})

        commands = [dict(entry) for entry in spec["commands"]]
        scoped_rows = []
        if spec["scoped"]:
            group = spec["scoped"]
            # Optional call options: `prefix` (words before the runner), `runner`, `call_cwd`, `base` (directory the
            # arguments are written relative to), `plan_at` / `output_at` (prefixes), `tail` (redirection), `inputs`.
            snapshot = {"ref": "snapshot-" + did, "files": [{"path": group["source_file"], "sha256": X_SHA},
                                                           *({"path": p, "sha256": s} for p, s in group.get("inputs", ()))]}
            plan_group = {"id": group["group"], "case_ids": group["cases"], "cwd": group["cwd"], "granularity": "method",
                          "test_source": {"module": "test_a", "file": group["source_file"]},
                          "expected_test_ids": group["methods"], "input_snapshot": snapshot}
            plan_group.update(group.get("group_override", {}))
            groups = [plan_group] + ([dict(plan_group)] if group.get("duplicate") else [])
            plan_doc = {"interface_version": 1, "workflow_id": wid, "workflow_name": "wf_feature_development",
                        "phase": "TESTING", "workspace_root": group["root"], "source_snapshot_ref": "snap",
                        "groups": groups}
            plan_doc.update(group.get("plan_override", {}))
            plan_ptr = self.raw(wid, f"dispatch-{did}/scoped-plan.json", json.dumps(plan_doc).encode())
            outcome = {"interface_version": 1, "workflow_id": wid, "workflow_name": "wf_feature_development",
                       "phase": "TESTING", "group_id": group["group"], "case_ids": group["cases"],
                       "workspace_root": group["root"], "test_source": {"module": "test_a", "file": group["source_file"]},
                       "expected_test_ids": group["methods"], "resolved_test_ids": group["methods"],
                       "executed_test_ids": group["methods"], "outcomes": {m: "passed" for m in group["methods"]},
                       "input_snapshot": snapshot, "post_input_snapshot": snapshot, "snapshot_match": True,
                       "exit_code": 0, "duration_seconds": 1.0, "output": ""}
            outcome.update(group.get("evidence_override", {}))
            evidence_ptr = self.raw(wid, f"dispatch-{did}/scoped-evidence.json", json.dumps(outcome).encode())
            base = group.get("base", "")
            plan_arg = group.get("plan_at", "") + plan_ptr["ref"].removeprefix(base)
            output_arg = group.get("output_at", "") + evidence_ptr["ref"].removeprefix(base)
            commands = [command(f"{group.get('prefix', 'python')} {group.get('runner', '.agents/scripts/run_scoped_tests.py')} "
                                f"--plan {plan_arg} --group {group['group']} --output {output_arg}{group.get('tail', '')}",
                                group["cases"], cwd=group.get("call_cwd", "."))]
            count = len(group["methods"])
            scoped_rows = [{"group_id": group["group"], "case_ids": group["cases"], "evidence_ref": evidence_ptr["ref"],
                            "counts": {"expected": count, "resolved": count, "executed": count}}]
            evidence += [item["ref"] for item, drop in ((plan_ptr, group.get("drop_plan")),
                                                         (evidence_ptr, group.get("drop_evidence"))) if not drop]

        case_rows, failures = [], []
        expected = {item["id"]: item["expected"] for item in spec["cases"]}
        for item in ids:
            outcome_row = spec["results"].get(item)
            if outcome_row is None:
                continue
            result, mode = outcome_row[:2]
            log = self.raw(wid, f"dispatch-{did}/{item}.log", f"{item} {result}\n".encode())
            row = {"case_id": item, "result": result, "evidence_mode": mode, "observed_result": result,
                   "evidence_refs": [log["ref"], *evidence]}
            if expected[item] is not None:
                row["expected_result"] = expected[item]
            if result is None:
                del row["result"]  # an executed row that lost its result
            if mode == "reused":
                row.update(origin_evidence_ref=log["ref"], validity_rationale="inputs unchanged")
            case_rows.append(row)
            if result == "failed":
                failures.append({"case_id": item, "classification": outcome_row[2], "probable_cause": "fixture failure",
                                 "command": "fixture", "exit_code": 1})
        status = "failed" if failed else "passed"
        report = {"status": status, "cycle_token": token, "verification_plan_ref": vplan["ref"],
                  "test_execution_plan_ref": plan["ref"], "source_change_ref": source_change["ref"],
                  "testing_source_state": "IMPLEMENTATION", "artifact_changes": spec["changes"],
                  "scoped_execution": scoped_rows,
                  "execution": {"scope_mode": "focused", "commands": commands},
                  "case_results": case_rows, "failures": failures,
                  "conclusion": {"result": status, "blocking_failures": [row["case_id"] for row in failures]}}
        if pre:
            report_name, report_bytes = "pre-test-report.md", b"```yaml\npre_test_report:\n  status: ready\n```\n"
        else:
            report_name, report_bytes = "test-report.json", json.dumps(report).encode()
        delivery_name = report_name if spec["slot"] else f"dispatch-{did}/{report_name}"
        delivery = self.raw(wid, delivery_name, report_bytes)
        evidence_ptrs = []
        for row in case_rows:
            for ref in row["evidence_refs"]:
                data = (self.root / ref).read_bytes()
                evidence_ptrs.append({"ref": ref, "sha256": digest_bytes(data)})
        unique = {item["ref"]: item for item in evidence_ptrs}
        dependencies = {"plan": plan, "verification_plan": vplan, "source_change_ref": source_change,
                        "report_evidence": [unique[key] for key in sorted(unique)]}  # knowledge_stage_evidence.py:617-660

        # Boundary, claim, dispatch, return, acceptance (knowledge_core.prepare / actual_return / _resolve).
        dispatch = self.put(wid, "dispatch", {"dispatch_id": did, "workflow_id": wid, "agent": "tester",
                                              "current_state": phase, "variant": "tester.pre" if pre else "tester.verify"})
        preflight = self.put(wid, "preflight", {"workflow_id": wid, "dispatch_id": did})
        boundary_value = {"contract": MUTATION, "workflow_id": wid, "dispatch_id": did, "role": "tester", "state": phase,
                          "intent_digest": "1" * 64, "slot_id": "slot-" + did, "attempt": 1, "dispatch": dispatch,
                          "baseline": baseline, "preflight": preflight, "tester_cycle_token": token, "tester_plan": plan,
                          "allowed_paths": [".agents/tests/test_a.py"], "ownership": "test_only"}
        boundary = self.put(wid, "boundary", boundary_value)
        claim = self.put(wid, "claim", {"contract": CLAIM, "workflow_id": wid, "boundary": boundary, "dispatch_id": did,
                                        "intent_digest": "1" * 64})
        event = ("baseline_ready" if pre else "tests_passed") if status == "passed" else (
            "pre_testing_blocked" if pre else "production_failure")
        envelope = {"result_contract": "result-contract/v1", "variant": "tester.pre" if pre else "tester.verify", "invocation_kind": "workflow", "dispatch_id": did,
                    "agent": "tester", "executor_agent": "tester", "workflow_id": wid, "current_state": phase,
                    "proposed_event": event, "changed_paths": [], "gaps": [],
                    "result": {("pre_test_report" if pre else "test_report"): {"status": status, "cycle_token": token,
                                                                                "report_ref": delivery["ref"]}}}
        returned = self.raw(wid, f"core-return-{did}.md",
                            ("RESULT_CONTRACT_BEGIN\n" + json.dumps(envelope) + "\nRESULT_CONTRACT_END\n").encode())
        diagnostic = self.put(wid, "boundary-evidence", {"dispatch_id": did, "baseline_ref": baseline["ref"]})
        acceptance = self.put(wid, "acceptance", {  # check_result_contract.build_report
            "result_contract": "result-contract/v1", "dispatch_id": did, "variant": envelope["variant"],
            "schema": {"outcome": "valid", "errors": []}, "dispatch_boundary": {"outcome": "verified", "reasons": []},
            "transition": {"outcome": "not_evaluated", "proposed_event": event, "in_allowed_events": True},
            "context_preflight": {"receipt": "complete", "gate_performed": "verified"},
            "transition_authorized": False})
        receipt_value = {"dispatch_id": did, "intent_digest": "1" * 64, "boundary": boundary, "ordinary_return": returned,
                         "ordinary_evidence": diagnostic, "ordinary_acceptance": acceptance,
                         "ordinary_success": status == "passed", "dispatch_claim": claim, "outcome": "passed",
                         "tester_plan": plan}
        if spec["delivered"]:
            pinned = {**delivery, "sha256": None} if spec["unpinned"] else delivery
            receipt_value.update(tester_delivery=pinned, stage_dependencies=dependencies)
        receipt = self.put(wid, "receipt", receipt_value)
        resolution_value = {"contract": RESOLUTION, "workflow_id": wid, "dispatch_id": did, "boundary": boundary,
                            "outcome": "accepted" if status == "passed" else "failed", "diagnostic": diagnostic,
                            "return": returned, "acceptance": acceptance, "claim": claim, "receipt": receipt}
        resolution_ptr = self.put(wid, "resolution", resolution_value)
        if spec["corrupt"]:
            self.raw(wid, delivery_name, b"changed after delivery")
        else:
            self.check(wid, resolution_ptr, versioned=not spec["unversioned"])
        return resolution_ptr, receipt

    def other(self, wid, spec):
        """A boundary the analyzer must account for without reading its content: a mutation (receipt-bearing or
        retired without one) or a review, shaped after knowledge_core.prepare / _resolve."""
        did, phase, review = spec["did"], spec["phase"], spec["kind"] == "review"
        baseline = self.put(wid, "baseline", {"contract": "knowledge-baseline/v2", "head": self.heads["base"], "entries": {}})
        boundary_value = {"contract": REVIEW if review else MUTATION, "workflow_id": wid, "dispatch_id": did,
                          "role": "code_reviewer" if review else "implementer", "state": phase,
                          "intent_digest": "1" * 64, "slot_id": "slot-" + did, "attempt": 1}
        if review:
            boundary_value.update(readiness=baseline, cycle=0)
        else:
            boundary_value.update(baseline=baseline, preflight=self.put(wid, "preflight", {"workflow_id": wid, "dispatch_id": did}))
        boundary = self.put(wid, "boundary", boundary_value)
        resolution_value = {"contract": RESOLUTION, "workflow_id": wid, "dispatch_id": did, "boundary": boundary,
                            "outcome": "accepted" if spec["accepted"] else "failed", "receipt": None}
        receipt = None
        if not review and not spec["receiptless"]:
            claim = self.put(wid, "claim", {"contract": CLAIM, "workflow_id": wid, "boundary": boundary,
                                            "dispatch_id": did, "intent_digest": "1" * 64})
            returned = self.raw(wid, f"core-return-{did}.md", b"RESULT_CONTRACT_BEGIN\n{}\nRESULT_CONTRACT_END\n")
            diagnostic = self.put(wid, "boundary-evidence", {"dispatch_id": did, "baseline_ref": baseline["ref"]})
            event = "implementation_complete" if spec["accepted"] else "blocked"
            acceptance = self.put(wid, "acceptance", {
                "result_contract": "result-contract/v1", "dispatch_id": did, "variant": "implementer.implement",
                "schema": {"outcome": "valid", "errors": []}, "dispatch_boundary": {"outcome": "verified", "reasons": []},
                "transition": {"outcome": "not_evaluated", "proposed_event": event, "in_allowed_events": True},
                "context_preflight": {"receipt": "complete", "gate_performed": "verified"},
                "transition_authorized": False})
            receipt = self.put(wid, "receipt", {
                "dispatch_id": did, "intent_digest": "1" * 64, "boundary": boundary, "ordinary_return": returned,
                "ordinary_evidence": diagnostic, "ordinary_acceptance": acceptance,
                "ordinary_success": spec["accepted"], "dispatch_claim": claim, "outcome": "passed"})
            resolution_value.update({"claim": claim, "diagnostic": diagnostic, "return": returned,
                                     "acceptance": acceptance, "receipt": receipt})
        return self.put(wid, "resolution", resolution_value), receipt

    def check(self, wid, resolution_ptr, *, versioned):
        """Fixture self-check with the real readers: a drifting fixture fails here, not in the analyzer."""
        resolution = read_pointer(self.root, wid, resolution_ptr, historical=True)
        boundary = read_pointer(self.root, wid, resolution["boundary"], historical=True)
        receipt = read_pointer(self.root, wid, resolution["receipt"], historical=True)
        read_pointer(self.root, wid, boundary["baseline"], historical=True)
        if "stage_dependencies" in receipt:
            raw = (self.root / receipt["stage_dependencies"]["verification_plan"]["ref"]).read_bytes()
            if (declaration(raw, "verification_plan") is not None) is not versioned:
                raise AssertionError("fixture verification plan declaration differs from its spec")


def snapshot_tree(root):
    """Every file under root (including .git and ignored evidence) mapped to its bytes digest."""
    found = {}
    for current, _, names in os.walk(root):
        for name in names:
            path = Path(current) / name
            found[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def mandatory_of(row, case_id):
    value = row["mandatory"]
    if isinstance(value, dict):
        return value.get(case_id)
    if isinstance(value, (list, tuple, set)):
        return case_id in value
    return value


class ShadowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name) / "base"
        cls.base.mkdir()
        cls.heads = build_repo(cls.base)
        # Creating files beside a `.git` entry is slow on this host: keep the object store aside and attach it last.
        cls.gitstore = Path(cls._tmp.name) / "gitstore"
        os.rename(cls.base / ".git", cls.gitstore)
        shutil.rmtree(cls.gitstore / "hooks")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def fresh_root(self, *, scripts=False):
        root = Path(self._tmp.name) / f"root-{len(list(Path(self._tmp.name).iterdir()))}"
        shutil.copytree(self.base, root)
        if scripts:
            target = root / ".agents" / "scripts"
            target.mkdir(parents=True)
            for item in SCRIPTS.glob("*.py"):
                shutil.copy2(item, target / item.name)
        return root, Retained(root, self.heads)

    def attach_git(self, root, store=None):
        staging = Path(self._tmp.name) / f"git-{root.name}"
        shutil.copytree(store or self.gitstore, staging)
        os.rename(staging, root / ".git")
        self.addCleanup(lambda: os.rename(root / ".git", staging))  # deleting beside a `.git` entry is slow as well
    def workflow_of(self, report, wid):
        found = next((item for item in report["workflows"] if item["workflow_id"] == wid), None)
        self.assertIsNotNone(found, f"no workflow row for {wid}")
        return found

    def cycle_of(self, report, wid, did):
        found = next((item for item in self.workflow_of(report, wid)["cycles"] if item["dispatch_id"] == did), None)
        self.assertIsNotNone(found, f"{wid} has no row for {did}")
        return found

    @staticmethod
    def rows_of(entry):
        """Explicit (case ID, outcome) rows of one cycle."""
        return [(row["case_id"], row["outcome"]) for row in entry["cases"]]

    def analyzed(self, root, *ids):
        """Analysis that fails by assertion, not by error, when scoring one damaged cycle raises."""
        try:
            return load_analyzer().analyze(root, list(ids))
        except Exception as exc:  # the analyzer must degrade per cycle, never raise
            self.fail(f"analyze({', '.join(ids)}) raised {type(exc).__name__}: {exc}")

    @staticmethod
    def outcome_of(entry, case_id):
        """Decision for one case; None when the cycle has no row for it, whatever the cycle status."""
        row = next((item for item in entry.get("cases", []) if item["case_id"] == case_id), None)
        return None if row is None else row["outcome"]

    def run_cli(self, root, *ids):
        env = {key: value for key, value in os.environ.items()
               if key not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        done = subprocess.run([sys.executable, str(root / ANALYZER_REF), *ids], cwd=root, env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)

        def refuse(name):
            raise AssertionError(f"output is not strict JSON: {name}")

        report = json.loads(done.stdout, parse_constant=refuse)
        self.assertIsInstance(report, dict)
        return report

    # VP-001 -----------------------------------------------------------------------------------------------
    def test_read_only_replay(self):
        root, evidence = self.fresh_root(scripts=True)
        evidence.workflow("wf-a", [
            cycle("d1", cases=[case("c1"), case("c2")],
                  results={"c1": ("failed", "executed", "production_code"), "c2": ("passed", "executed")}),
            cycle("dpre", phase="PRE_IMPLEMENT_TESTING"),
            cycle("d2", cases=[case("c1"), case("c2")]),
            cycle("d3", delivered=False),
            cycle("d4", corrupt=True),
            cycle("d5", unversioned=True),
            cycle("d6", malformed=True),
            cycle("d7", cases=[case("c1"), case("c2")]),
        ])
        evidence.workflow("wf-b", [cycle("e1"), cycle("e2")])
        (root / PREFIX / "wf-c.json").write_bytes(b"not json")
        (root / PREFIX / ".hidden.json").write_bytes(b"{}")
        (root / PREFIX / "wf-a-evidence" / "test-report.json").write_bytes(
            json.dumps({"status": "failed", "cycle_token": "live", "case_results": []}).encode())
        self.attach_git(root)

        load_analyzer()
        before = snapshot_tree(root)
        everything = self.run_cli(root)
        again = self.run_cli(root)
        only_b = self.run_cli(root, "wf-b")
        reversed_ids = self.run_cli(root, "wf-b", "wf-a", "wf-a")
        self.assertEqual(snapshot_tree(root), before, "analysis must not create or change any file, cache or evidence")

        self.assertEqual(everything["rule_version"], 2)
        self.assertEqual(everything, again)
        self.assertEqual([item["workflow_id"] for item in everything["workflows"]], ["wf-a", "wf-b", "wf-c"])
        self.assertEqual(self.workflow_of(everything, "wf-c")["status"], "not_evaluable")
        self.assertEqual([item["workflow_id"] for item in only_b["workflows"]], ["wf-b"])
        self.assertEqual(only_b["workflows"][0], self.workflow_of(everything, "wf-b"))
        self.assertEqual([item["workflow_id"] for item in reversed_ids["workflows"]], ["wf-a", "wf-b"])

        cycles = self.workflow_of(everything, "wf-a")["cycles"]
        named = [item["dispatch_id"] for item in cycles if item.get("dispatch_id") is not None]
        self.assertEqual(named, ["d1", "d2", "d3", "d4", "d5", "d7"], "history order; PRE ignored; nothing lost")
        by_id = {item["dispatch_id"]: item for item in cycles if item.get("dispatch_id") is not None}
        for did in ("d1", "d2", "d7"):
            self.assertNotEqual(by_id[did]["status"], "not_evaluable", did)
        for did in ("d3", "d4", "d5"):
            self.assertEqual(by_id[did]["status"], "not_evaluable", did)
        self.assertTrue(all(item["status"] == "not_evaluable" for item in cycles if item.get("dispatch_id") is None))
        self.assertTrue(by_id["d1"]["commands"], "delivered failure stays visible")
        self.assertEqual(self.outcome_of(by_id["d2"], "c1"), "would_run", "retained failure, not the live report, decides")
        self.assertEqual(self.outcome_of(by_id["d2"], "c2"), "would_reuse")
        for item in ("c1", "c2"):
            self.assertEqual(self.outcome_of(by_id["d7"], item), "unknown", "an unreadable neighbor is never bridged")
        wf_b = self.workflow_of(everything, "wf-b")["cycles"]
        self.assertEqual(self.outcome_of(wf_b[1], "c1"), "would_reuse")
        with self.subTest("an unreadable neighbor leaves unknown rows"):
            self.assertEqual((by_id["d7"]["status"], self.rows_of(by_id["d7"])),
                             ("evaluated", [("c1", "unknown"), ("c2", "unknown")]))

        pre, failed = "PRE_IMPLEMENT_TESTING", {"c1": ("failed", "executed", "production_code")}
        overlays = {"digest and mode": {"sha256": "bad", "mode": -1}, "digest": {"sha256": "bad", "mode": 0o644},
                    "mode": {"sha256": X_SHA, "mode": -1}}
        histories = {
            # Links A, B, C with the boundary of B missing: C must not be compared with A.
            "wf-gap-passed": [cycle("a"), cycle("b", unlisted=True), cycle("c")],
            "wf-gap-failed": [cycle("a", results=failed), cycle("b", unlisted=True), cycle("c")],
            "wf-gap-pre": [cycle("a"), cycle("b", phase=pre, unlisted=True), cycle("c")],
            "wf-gap-implementation": [cycle("a"), cycle("b", kind="mutation", phase="IMPLEMENTATION", unlisted=True),
                                      cycle("c")],
            # Every explained phase between two TESTING deliveries leaves them adjacent.
            "wf-intact": [cycle("a"), cycle("pre0", phase=pre, delivered=False), cycle("pre1", phase=pre),
                          cycle("impl", kind="mutation", phase="IMPLEMENTATION", accepted=False),
                          cycle("rev", kind="review", phase="CODE_REVIEW"),
                          cycle("rem", kind="mutation", phase="REMEDIATION"),
                          cycle("ret", kind="mutation", phase="IMPLEMENTATION", receiptless=True, accepted=False),
                          cycle("t0", delivered=False), cycle("z")],
            **{f"wf-overlay-{label}": [cycle("a"), cycle("b", entries={"src/m.py": entry}), cycle("c"), cycle("d")]
               for label, entry in overlays.items()},
            "wf-overwritten": [cycle("a", slot=True), cycle("b", slot=True)],
            "wf-missing": [cycle("a"), cycle("b")],
            "wf-rewritten": [cycle("a"), cycle("b")],
            "wf-unpinned": [cycle("a", unpinned=True), cycle("b")],
        }
        replay, retained = self.fresh_root()
        for wid, history in histories.items():
            retained.workflow(wid, history)
        (replay / ".agents/plans/wf-missing/verification-plan-a.md").unlink()
        (replay / ".agents/plans/wf-rewritten/verification-plan-a.md").write_bytes(b"rewritten after delivery\n")
        self.attach_git(replay)

        def by_dispatch(wid):
            cycles = self.workflow_of(self.analyzed(replay, wid), wid)["cycles"]
            return {item["dispatch_id"]: item for item in cycles if item.get("dispatch_id") is not None}

        for wid in ("wf-gap-passed", "wf-gap-failed", "wf-gap-pre", "wf-gap-implementation"):
            with self.subTest(wid):
                seen = by_dispatch(wid)
                self.assertEqual(list(seen), ["a", "c"])
                self.assertEqual((seen["a"]["status"], self.rows_of(seen["a"])), ("evaluated", []))
                self.assertEqual((seen["c"]["status"], self.rows_of(seen["c"])), ("evaluated", [("c1", "unknown")]))
        for wid in ("wf-overwritten", "wf-missing", "wf-rewritten", "wf-unpinned"):
            with self.subTest(wid):
                seen = by_dispatch(wid)
                self.assertEqual((seen["a"]["status"], self.rows_of(seen["a"])), ("not_evaluable", []))
                self.assertEqual((seen["b"]["status"], self.rows_of(seen["b"])), ("evaluated", [("c1", "unknown")]))
        with self.subTest("explained phases and undelivered attempts"):
            seen = by_dispatch("wf-intact")
            self.assertEqual(list(seen), ["a", "t0", "z"])
            self.assertEqual((seen["a"]["status"], self.rows_of(seen["a"])), ("evaluated", []))
            self.assertEqual(seen["t0"]["status"], "not_evaluable")
            self.assertEqual((seen["z"]["status"], self.rows_of(seen["z"])), ("evaluated", [("c1", "would_reuse")]))
        for label in overlays:
            with self.subTest(f"invalid overlay: {label}"):
                seen = by_dispatch(f"wf-overlay-{label}")
                self.assertEqual(list(seen), ["a", "b", "c", "d"])
                self.assertEqual((seen["b"]["status"], seen["b"]["reason"], self.rows_of(seen["b"])),
                                 ("not_evaluable", "baseline_invalid", []))
                self.assertEqual((seen["c"]["status"], self.rows_of(seen["c"])), ("evaluated", [("c1", "unknown")]))
                self.assertEqual((seen["d"]["status"], self.rows_of(seen["d"])), ("evaluated", [("c1", "would_reuse")]))

    # VP-002 -----------------------------------------------------------------------------------------------
    def test_rerun_decisions(self):
        root, evidence = self.fresh_root()
        store = Path(self._tmp.name) / "gitstore-partial"
        shutil.copytree(self.gitstore, store)
        top = git(store, "ls-tree", self.heads["base"], store=True).decode().splitlines()
        src = git(store, "ls-tree", self.heads["base"] + ":src", store=True).decode()

        def partial(content):
            """A commit whose tree names src/p.py although this object store never held that blob."""
            oid = git(store, "hash-object", "--stdin", data=content, store=True).decode().strip()
            sub = git(store, "mktree", "--missing", data=(src + f"100644 blob {oid}\tp.py\n").encode(),
                      store=True).decode().strip()
            rows = [row for row in top if not row.endswith("\tsrc")] + [f"040000 tree {sub}\tsrc"]
            tree = git(store, "mktree", data=("\n".join(rows) + "\n").encode(), store=True).decode().strip()
            return git(store, "-c", "user.name=F", "-c", "user.email=f@example.invalid", "commit-tree", tree,
                       "-m", "partial", store=True).decode().strip()

        missing_a, missing_b = partial(b"p = 1\n"), partial(b"p = 2\n")

        def declared(freshness="fresh_required", **kwargs):
            return {"cases": [case("c1", freshness=freshness, **kwargs)]}

        run = "pytest tests/test_a.py -k c1"
        edit = [{"path": "tests/test_a.py", "action": "updated", "reason": "r"}]
        no_text = {key: value for key, value in command(run, ["c1"]).items() if key != "command"}
        config, bare, wrapped = (command("pytest -c pytest.ini", ["c1"]), command("pytest", ["c1"]),
                                 command("npm test -- tests/test_a.py", ["c1"]))
        hiding = command("npm test -- src/a.py", ["c1"])  # the wrapper never names the edited tests/test_a.py
        redirected = command("npm test > run.log -- tests/test_a.py", ["c1"])
        textless = ("missing command text", "blank command text")
        route = declared(impact=("src/app/[id]/page.tsx",))  # brackets are a directory name, not a character class
        route_before, route_edit = {**route, "head": "app"}, [{"path": "src/app/[id]/page.tsx", "action": "updated",
                                                               "reason": "r"}]
        variants = [
            ("bracket path, declared file changed", route_before, {**route, "head": "app_route"}, "would_run"),
            ("bracket path, only the sibling changed", route_before, {**route, "head": "app_sibling"}, "would_reuse"),
            ("bracket path, reported edit", route_before, {**route_before, "changes": route_edit}, "would_run"),
            ("identical fresh pass reuses even fresh_required", {}, {}, "would_reuse"),
            ("changed nested file", {}, {"head": "modified"}, "would_run"),
            ("added file", {}, {"head": "added"}, "would_run"),
            ("deleted file", {}, {"head": "deleted"}, "would_run"),
            ("test edit in previous cycle", {"changes": edit}, {}, "would_run"),
            ("test edit in current cycle", {}, {"changes": edit}, "would_run"),
            ("prior failure", {"results": {"c1": ("failed", "executed", "production_code")}}, {}, "would_run"),
            ("changed command", {}, {"commands": [command("pytest tests/test_a.py -k c1 -x", ["c1"])]}, "would_run"),
            ("changed cwd", {}, {"commands": [command(run, ["c1"], cwd="tests")]}, "would_run"),
            ("CRLF digest difference", {}, {"entries": {"src/m.py": {"sha256": X_CRLF_SHA, "mode": 0o644}}}, "would_run"),
            ("prior reuse", {"results": {"c1": ("passed", "reused")}}, {}, "unknown"),
            ("absent declaration", declared(impact=None), declared(impact=None), "unknown"),
            ("unmatched glob", declared(impact=("nomatch/*.py",)), declared(impact=("nomatch/*.py",)), "unknown"),
            ("missing object", {}, {"head": ABSENT_HEAD}, "unknown"),
            ("mode 0666 entry against Git 100644, current", {}, {"entries": {"src/m.py": {"sha256": X_SHA, "mode": 438}}},
             "would_reuse"),
            ("mode 0666 entry against Git 100644, previous", {"entries": {"src/m.py": {"sha256": X_SHA, "mode": 438}}}, {},
             "would_reuse"),
            ("mode 0666 entry against Git 100755", {"head": "exec"},
             {"head": "exec", "entries": {"src/m.py": {"sha256": X_SHA, "mode": 438}}}, "unknown"),
            ("entries 0666 and 0644", {"entries": {"src/m.py": {"sha256": X_SHA, "mode": 438}}},
             {"entries": {"src/m.py": {"sha256": X_SHA, "mode": 0o644}}}, "would_run"),
            ("proven change beats unknown", {"head": "exec"},
             {"head": "exec_modified", "entries": {"src/m.py": {"sha256": X_SHA, "mode": 438}}}, "would_run"),
            # REQ-001: both scopes and both expectations are compared.
            ("scope narrowed, nested file changed", {}, {**declared(impact=("src/a.py",)), "head": "modified"}, "would_run"),
            ("scope narrowed alone", {}, declared(impact=("src/a.py",)), "would_run"),
            ("expectation changed alone", {}, declared(expected="changed"), "would_run"),
            ("previous scope absent", declared(impact=None), {}, "unknown"),
            ("current scope absent", {}, declared(impact=None), "unknown"),
            ("previous expectation absent", declared(expected=None), {}, "unknown"),
            ("current expectation absent", {}, declared(expected=None), "unknown"),
            ("freshness relaxed alone", declared(freshness="reuse_if_valid"), {}, "would_reuse"),
            ("freshness tightened alone", {}, declared(freshness="reuse_if_valid"), "would_reuse"),
            ("unmatched glob beside a changed match", declared(impact=("nomatch/*.py", "src/*.py")),
             {**declared(impact=("nomatch/*.py", "src/*.py")), "head": "modified"}, "would_run"),
            ("prior failure with an unmapped command",
             {"results": {"c1": ("failed", "executed", "production_code")}, "commands": [command(run, None)]}, {},
             "would_run"),
            ("whitespace change in command text", {}, {"commands": [command("pytest tests/test_a.py  -k c1", ["c1"])]},
             "would_run"),
            # CR-103: only literal operands of an opaque command name its inputs; other words and programs do not.
            ("literal command, root file named like the case, baselines differ", {"head": "base"}, {"head": "root_c1"},
             "would_reuse"),
            ("literal command, root file named like the case, reported edit", {},
             {"changes": [{"path": "c1", "action": "updated", "reason": "r"}]}, "would_reuse"),
            ("literal command, tests file differs", {"head": "base"}, {"head": "tests_modified"}, "would_run"),
            ("option value naming a changed file", {"commands": [command("npm test --only tests/test_a.py", ["c1"])]},
             {"commands": [command("npm test --only tests/test_a.py", ["c1"])], "head": "tests_modified"}, "unknown"),
            ("script argument naming a changed root file", {"commands": [command("npm run c1", ["c1"])]},
             {"commands": [command("npm run c1", ["c1"])], "head": "root_c1"}, "unknown"),
            ("program path changed", {"commands": [command("tools/check c1", ["c1"])], "head": "tool_a"},
             {"commands": [command("tools/check c1", ["c1"])], "head": "tool_b"}, "unknown"),
            ("path after a directory change", {"commands": [command("cd sub && tool tests/test_a.py", ["c1"])]},
             {"commands": [command("cd sub && tool tests/test_a.py", ["c1"])], "head": "tests_modified"}, "unknown"),
            ("operand after a bare double dash", {"commands": [wrapped]}, {"commands": [wrapped], "head": "tests_modified"},
             "would_run"),
            ("operand after a redirection and a bare double dash", {"commands": [redirected]},
             {"commands": [redirected], "head": "tests_modified"}, "would_run"),  # CR-201
            # REQ-002: every command proves its own test files.
            ("hidden test beside a config argument", {"commands": [config]},
             {"commands": [config], "head": "tests_modified"}, "unknown"),
            ("bare pytest beside an explicit command", {"commands": [bare, command("pytest src/a.py -k c1", ["c1"])]},
             {"commands": [bare, command("pytest src/a.py -k c1", ["c1"])], "head": "tests_modified"}, "unknown"),
            ("wrapper hiding a changed test", {"commands": [hiding]}, {"commands": [hiding], "head": "tests_modified"},
             "unknown"),
            ("wrapper over unchanged files", {"commands": [wrapped]}, {"commands": [wrapped]}, "unknown"),
            # REQ-007: equal trees prove nothing without the relevant blob; differing OIDs prove a change.
            ("equal trees, relevant blob missing", {"head": missing_a}, {"head": missing_a}, "unknown"),
            ("differing OIDs, blobs missing", {"head": missing_a}, {"head": missing_b}, "would_run"),
            # REQ-009: absent command text is never tokenized from stdin.
            (textless[0], {"commands": [no_text]}, {"commands": [no_text]}, "unknown"),
            (textless[1], {"commands": [{**no_text, "command": "  "}]}, {"commands": [{**no_text, "command": "  "}]},
             "unknown"),
        ]
        defaults = declared()
        for number, (_, previous, current, _) in enumerate(variants):
            evidence.workflow(f"wf-r{number}", [cycle("p", **{**defaults, **previous}), cycle("n", **{**defaults, **current})])
        self.attach_git(root, store)
        for number, (label, _, current, expected) in enumerate(variants):
            with self.subTest(label):
                wid = f"wf-r{number}"
                guard = StdinGuard()
                with mock.patch.object(sys, "stdin", guard):
                    report = self.analyzed(root, wid)
                self.assertEqual(guard.reads, [], "absent command text must never be read from stdin")
                first, second = (self.cycle_of(report, wid, did) for did in ("p", "n"))
                self.assertEqual((first["status"], self.rows_of(first)), ("evaluated", []), "first delivery: no decision")
                self.assertEqual((second["status"], self.rows_of(second)), ("evaluated", [("c1", expected)]))
                if expected == "would_reuse":
                    self.assertEqual(second["cases"][0]["freshness_policy"], {**defaults, **current}["cases"][0]["freshness"])
                if label in textless:
                    self.assertEqual([row["classification"] for row in second["commands"]], ["unknown"])

    # VP-003 -----------------------------------------------------------------------------------------------
    def test_scoped_identity(self):
        root, evidence = self.fresh_root()
        methods = ["test_a.A.test_one", "test_a.A.test_two"]
        one, two = methods
        stale = {"ref": "snapshot-p", "files": [{"path": "tests/test_a.py", "sha256": "0" * 64}]}
        version_2 = {"plan_override": {"interface_version": 2}, "evidence_override": {"interface_version": 2}}
        # Shape faults break runner v1 identity; each is applied to both sides so no change is proven.
        shape = {
            "matching interface version 2": version_2,
            "duplicate method IDs": {"methods": [one, one]},
            "blank method ID": {"methods": [one, " "]},
            "class granularity": {"group_override": {"granularity": "class"}},
            "module and file mismatch": {"source_file": "tests/test_b.py"},
            "methods outside the module": {"methods": ["other.A.test_one", "other.A.test_two"]},
            "empty cwd": {"cwd": ""},
            "absolute cwd": {"cwd": "/tests"},
            "drive cwd": {"cwd": "C:/tests"},
            "parent cwd": {"cwd": "../tests"},
            "parent segment in cwd": {"cwd": "tests/../tests"},
        }
        current_failure = {"c1": ("failed", "executed", "production_code")}
        absolute = {"runner": "X:/ws-a/.agents/scripts/run_scoped_tests.py", "plan_at": "X:/ws-a/", "output_at": "X:/ws-a/"}
        absolute_b = {"runner": "Y:/ws-b/.agents/scripts/run_scoped_tests.py", "plan_at": "Y:/ws-b/", "output_at": "Y:/ws-b/"}
        outside = {**absolute, "call_cwd": "Y:/elsewhere"}
        failed_label = "current failed method, exit 1 and failed c1"
        variants = [  # (label, previous faults, current faults, expected)
            ("renamed groups", {}, {"group": "renamed"}, "would_reuse"),
            ("reordered methods", {}, {"methods": methods[::-1]}, "would_reuse"),
            ("different workspace root", {}, {"root": "Y:/ws-b"}, "would_reuse"),
            ("changed method under the same group", {}, {"methods": [one, "test_a.A.test_three"]}, "would_run"),
            ("changed cwd", {}, {"cwd": "tests/sub"}, "would_run"),
            # Interpreter call, caller directory and plan inputs belong to the identity of a scoped run.
            ("interpreter option added", {}, {"prefix": "python -O"}, "would_run"),
            ("interpreter option removed", {"prefix": "python -O"}, {}, "would_run"),
            ("interpreter renamed", {}, {"prefix": "python3"}, "would_run"),
            ("same interpreter option on both sides, -B", {"prefix": "python -B"}, {"prefix": "python -B"}, "would_reuse"),
            ("same interpreter option on both sides, -O", {"prefix": "python -O"}, {"prefix": "python -O"}, "would_reuse"),
            ("caller directory changed to .agents", {},
             {"call_cwd": ".agents", "base": ".agents/", "runner": "scripts/run_scoped_tests.py"}, "would_run"),
            ("caller directory spelled as the workspace root", {}, {"call_cwd": "X:/ws-a"}, "would_reuse"),
            ("plan input with another digest", {"inputs": [("docs/readme.md", "1" * 64)]},
             {"inputs": [("docs/readme.md", "2" * 64)]}, "would_run"),
            ("plan input with an equal digest", {"inputs": [("docs/readme.md", "1" * 64)]},
             {"inputs": [("docs/readme.md", "1" * 64)]}, "would_reuse"),
            ("current plan without an input snapshot", {}, {"group_override": {"input_snapshot": None}}, "unknown"),
            ("missing runner evidence", {}, {"drop_evidence": True}, "unknown"),
            ("missing scoped plan", {}, {"drop_plan": True}, "unknown"),
            ("mismatched executed methods", {}, {"evidence_override": {"executed_test_ids": methods[:1]}}, "unknown"),
            ("mismatched test source", {},
             {"evidence_override": {"test_source": {"module": "test_a", "file": "tests/other.py"}}}, "unknown"),
            ("mismatched case set", {}, {"evidence_override": {"case_ids": ["c9"]}}, "unknown"),
            ("ambiguous group join", {}, {"duplicate": True}, "unknown"),
            # REQ-003: the previous scoped pass must be a successful run.
            ("previous snapshot mismatch", {"evidence_override": {"snapshot_match": False}}, {}, "unknown"),
            ("previous exit 2", {"evidence_override": {"exit_code": 2}}, {}, "unknown"),
            ("previous snapshot mismatch and exit 2", {"evidence_override": {"snapshot_match": False, "exit_code": 2}}, {},
             "unknown"),
            ("previous skipped method", {"evidence_override": {"outcomes": {one: "skipped", two: "passed"}}}, {}, "unknown"),
            ("previous failed method", {"evidence_override": {"outcomes": {one: "failed", two: "passed"}}}, {}, "unknown"),
            ("previous missing method outcome", {"evidence_override": {"outcomes": {one: "passed"}}}, {}, "unknown"),
            ("previous inconsistent post snapshot", {"evidence_override": {"post_input_snapshot": stale}}, {}, "unknown"),
            (failed_label, {}, {"evidence_override": {"outcomes": {one: "failed", two: "passed"}, "exit_code": 1}},
             "would_reuse"),
            # REQ-004: both identities satisfy runner v1.
            ("interface version 2 on the previous side", {**version_2}, {}, "unknown"),
            ("interface version 2 on the current side", {}, {**version_2}, "unknown"),
            *[(label, faults, faults, "unknown") for label, faults in shape.items()],
            # CR-101: the words before the runner must provably run it; the same call on both sides proves no change.
            *[(label, {"prefix": prefix}, {"prefix": prefix}, "unknown") for label, prefix in (
                ("attached -m module before the runner", "python -mwrapper"),
                ("attached -c code before the runner", "python -cpass"),
                ("unknown option before the runner", "python -Z"),
                ("help option before the runner", "python -h"),
                ("expansion inside double quotes", 'python -W "error:$MSG"'))],  # CR-302
            ("expansion quoted on one side only", {"prefix": "python -W 'error:$MSG'"},
             {"prefix": 'python -W "error:$MSG"'}, "unknown"),
            # CR-304: bash passes a different word for each, though both read alike once the quotes are removed.
            ("backslash quoted on one side only", {"prefix": r"python -W error:\warning"},
             {"prefix": r'python -W "error:\warning"'}, "unknown"),
            # CR-305: bash joins the quoted and unquoted parts into one word, so quotes cover a word whole or not at all.
            ("quote closed inside a word", {"prefix": 'python -W "error:""warning"'},
             {"prefix": 'python -W "error:warning"'}, "unknown"),
            ("quoted interpreter path with a space", {"prefix": '"C:/Program Files/Python/python.exe" -B'},
             {"prefix": '"C:/Program Files/Python/python.exe" -B'}, "would_reuse"),
            ("runner script of another directory", {"runner": "other/run_scoped_tests.py"},
             {"runner": "other/run_scoped_tests.py"}, "unknown"),
            # CR-102: the runner, plan and output must be the paths the plan records, from the caller's directory.
            ("plan and output below another directory", {"plan_at": "other/", "output_at": "other/"},
             {"plan_at": "other/", "output_at": "other/"}, "unknown"),
            ("plan below another directory", {"plan_at": "other/"}, {"plan_at": "other/"}, "unknown"),
            ("output below another directory", {"output_at": "other/"}, {"output_at": "other/"}, "unknown"),
            ("plan and output through a parent segment", {"plan_at": "x/../", "output_at": "x/../"},
             {"plan_at": "x/../", "output_at": "x/../"}, "unknown"),
            ("absolute arguments below another root", {"plan_at": "Y:/other/", "output_at": "Y:/other/"},
             {"plan_at": "Y:/other/", "output_at": "Y:/other/"}, "unknown"),
            ("relative arguments from the tests directory", {"call_cwd": "tests"}, {"call_cwd": "tests"}, "unknown"),
            ("relative arguments from another workspace", {"call_cwd": "Y:/ws-b"}, {"call_cwd": "Y:/ws-b"}, "unknown"),
            ("plan and evidence record different roots", {"evidence_override": {"workspace_root": "Y:/ws-b"}},
             {"evidence_override": {"workspace_root": "Y:/ws-b"}}, "unknown"),
            ("relative arguments from the workspace root path", {"call_cwd": "X:/ws-a"}, {"call_cwd": "X:/ws-a"},
             "would_reuse"),
            ("absolute arguments below the workspace root", {"plan_at": "X:/ws-a/", "output_at": "X:/ws-a/"},
             {"plan_at": "X:/ws-a/", "output_at": "X:/ws-a/"}, "would_reuse"),
            ("input redirection", {"tail": " < a.txt"}, {"tail": " < a.txt"}, "unknown"),
            # CR-201: only the bare call, made from inside its workspace, proves what ran.
            ("output redirection with another plan operand", {"tail": " > runner.log --plan other/plan.json"},
             {"tail": " > runner.log --plan other/plan.json"}, "unknown"),
            ("output redirection", {"tail": " > runner.log"}, {"tail": " > runner.log"}, "unknown"),
            ("pipe to tee", {"tail": " 2>&1 | tee x"}, {"tail": " 2>&1 | tee x"}, "unknown"),
            ("outside caller directory, absolute arguments", outside, outside, "unknown"),
            ("sibling-prefixed caller directory, absolute arguments", {**outside, "call_cwd": "X:/ws-a-old"},
             {**outside, "call_cwd": "X:/ws-a-old"}, "unknown"),
            ("drive-relative caller directory, absolute arguments", {**absolute, "call_cwd": "D:tmp"},
             {**absolute, "call_cwd": "D:tmp"}, "unknown"),  # CR-301
            ("caller directory loses the root prefix", {**absolute, "call_cwd": "X:/ws-a/tmp"},
             {**absolute, "call_cwd": "/tmp"}, "unknown"),
            ("caller directory below each own root", {**absolute, "call_cwd": "X:/ws-a/tmp"},
             {**absolute_b, "call_cwd": "Y:/ws-b/tmp", "root": "Y:/ws-b"}, "would_reuse"),
        ]
        for number, (_, previous, current, _) in enumerate(variants):
            extra = {"results": current_failure} if variants[number][0] == failed_label else {}
            evidence.workflow(f"wf-s{number}", [cycle("p", scoped=scoped(**{"methods": methods, **previous})),
                                                cycle("n", scoped=scoped(**{"methods": methods, **current}), **extra)])
        self.attach_git(root)
        for number, (label, _, _, expected) in enumerate(variants):
            with self.subTest(label):
                wid = f"wf-s{number}"
                report = self.analyzed(root, wid)
                first, second = (self.cycle_of(report, wid, did) for did in ("p", "n"))
                self.assertEqual((first["status"], self.rows_of(first)), ("evaluated", []))
                self.assertEqual((second["status"], self.rows_of(second)), ("evaluated", [("c1", expected)]))
                if label == failed_label:
                    self.assertEqual((second["misses"], second["confirmed"]), (["c1"], []))

    # VP-004 -----------------------------------------------------------------------------------------------
    def test_shadow_results(self):
        root, evidence = self.fresh_root(scripts=True)
        exact = "python -m unittest test_a.A.test_one test_a.A.test_two"
        broad = ["python -m unittest tests/test_a.py", "python -m unittest test_a",
                 'python -m unittest discover -s tests -p "test_*.py"']
        names = [f"x{n}" for n in range(1, 7)]
        entries = [command(broad[0], ["x1"], 10.0), command(broad[1], ["x2"], 20.0), command(broad[2], ["x3"], None),
                   {**command("python -m unittest test_a", ["x4"], 40.0), "expansion_reason": "approved expansion"},
                   command(exact, ["x5"], 50.0), command("pytest tests/test_a.py", ["x6"], 60.0)]
        evidence.workflow("wf-broad", [cycle("b1", cases=[case(n, mandatory=n != "x2") for n in names], commands=entries)])
        ids = [f"c{n}" for n in range(1, 6)]
        cases = [case("c1"), case("c2"), case("c3", freshness="fresh_required"), case("c4"), case("c5", impact=None)]
        passing = {n: ("passed", "executed") for n in ids}
        timed = [command("pytest tests/test_a.py -k c1_c2", ["c1", "c2"], 6.0),
                 command("pytest tests/test_a.py -k c3", ["c3"], 2.0),
                 command("pytest tests/test_a.py -k c4_c5", ["c4", "c5"], 2.0)]
        variants = {
            "wf-base": (passing, timed),
            "wf-fail": ({**passing, "c1": ("failed", "executed", "production_code"),
                         "c2": ("failed", "executed", "environment_or_tooling")}, timed),
            "wf-reused": ({**passing, "c1": ("passed", "reused")}, timed),
            "wf-absent": ({**passing, "c2": None}, timed),
            "wf-untimed": (passing, [command("pytest tests/test_a.py -k c1_c2", ["c1", "c2"], None), *timed[1:]]),
            "wf-unmapped": (passing, [command("pytest tests/test_a.py -k c1_c2", None, 6.0), *timed[1:]]),
        }
        for wid, (current, commands) in variants.items():
            previous = {**passing, "c4": ("failed", "executed", "test_artifact")}
            evidence.workflow(wid, [cycle("p", cases=cases, results=previous, commands=commands),
                                    cycle("n", cases=cases, results=current, commands=commands)])
        # Damaged neighbours: each must disqualify only itself (REQ-006, REQ-008, REQ-009).
        one, two = [case("c1")], [case("c1"), case("c2")]
        run = "pytest tests/test_a.py -k c1"

        def timed(first, second):
            return [command(run, ["c1"], first), command("pytest tests/test_a.py -k c2", ["c2"], second)]

        damaged = {
            "wf-wrong-id": (one, [command(run, ["c1"], 6.0), command(run + " -x", ["wrong-id"], 4.0)]),
            "wf-blank-id": (one, [command(run, ["c1"], 6.0), command(run + " -x", [""], 4.0)]),
            "wf-duplicate-id": (one, [command(run, ["c1"], 6.0), command(run + " -x", ["c1", "c1"], 4.0)]),
            "wf-overflow": (two, timed(1e308, 1e308)),
            "wf-bigint": (two, timed(10 ** 400, 2.5)),
        }
        for wid, (selected, commands) in damaged.items():
            evidence.workflow(wid, [cycle("p", cases=selected, commands=commands),
                                    cycle("n", cases=selected, commands=commands)])
        evidence.workflow("wf-noresult", [cycle("p"), cycle("n", results={"c1": (None, "executed")}), cycle("q")])
        # An executed c1 without a result must disqualify a rerun whose other case was freshly confirmed.
        done = ("passed", "executed")
        unresulted = {"c1": (None, "executed"), "c2": done}
        silent = {  # wid: (previous c1, current results, expected c1 decision)
            "wf-silent-run": (("failed", "executed", "production_code"), unresulted, "would_run"),
            "wf-silent-unknown": (("passed", "reused"), unresulted, "unknown"),
            "wf-silent-control-run": (("failed", "executed", "production_code"),
                                      {"c1": ("failed", "executed", "production_code"), "c2": done}, "would_run"),
            "wf-silent-control-unknown": (("passed", "reused"),
                                          {"c1": ("failed", "executed", "production_code"), "c2": done}, "unknown"),
        }
        for wid, (first, current, _) in silent.items():
            evidence.workflow(wid, [cycle("p", cases=two, results={"c1": first, "c2": done}),
                                    cycle("n", cases=two, results=current)])
        self.attach_git(root)
        analyzer = load_analyzer()
        self.assertEqual(analyzer.classify("pytest tests/test_a.py"), "not_evaluated")
        self.assertEqual(analyzer.classify("python -m unittest test_a.A.test_one > run.log tests/test_a.py"), "whole_file")
        self.assertEqual(analyzer.classify("python -m unittest test_a.A.test_one > run.log"), "exact")
        for text in broad:
            self.assertNotIn(analyzer.classify(text), (analyzer.classify(exact), "not_evaluated", "unknown"), text)
        report = analyzer.analyze(root, ["wf-broad"])
        rows = self.cycle_of(report, "wf-broad", "b1")["commands"]
        self.assertEqual([row["index"] for row in rows], list(range(6)))
        self.assertEqual([row["classification"] for row in rows],
                         ["whole_file", "whole_file", "whole_file", "expanded", "exact", "not_evaluated"])
        self.assertEqual(report["totals"]["whole_file_runs"], 3)
        self.assertEqual([row["case_ids"] for row in rows[:3]], [["x1"], ["x2"], ["x3"]])
        self.assertEqual((rows[0]["runner_seconds"], rows[1]["runner_seconds"], rows[2]["runner_seconds"]), (10.0, 20.0, None))
        self.assertTrue(mandatory_of(rows[0], "x1"))
        self.assertFalse(mandatory_of(rows[1], "x2"))
        self.assertIsNone(report["totals"]["median_saving_fraction"])
        self.assertIsNone(report["totals"]["unknown_share"])

        def pair(wid):
            report = analyzer.analyze(root, [wid])
            return report, self.cycle_of(report, wid, "n")

        base_report, base = pair("wf-base")
        decisions = {n: self.outcome_of(base, n) for n in ids}
        self.assertEqual(self.rows_of(base), [("c1", "would_reuse"), ("c2", "would_reuse"), ("c3", "would_reuse"),
                                                ("c4", "would_run"), ("c5", "unknown")])
        self.assertEqual((base["confirmed"], base["misses"], base["environment_or_tooling"]), (["c1", "c2", "c3"], [], []))
        self.assertTrue(base["qualifies"])
        self.assertEqual((base["runner_seconds"], base["potential_seconds"], base["blocked_seconds"]), (10, 6, 2))
        self.assertAlmostEqual(base["saving_fraction"], 0.6)
        totals = base_report["totals"]
        self.assertEqual((totals["qualifying_reruns"], totals["qualifying_workflows"], totals["misses"]), (1, 1, 0))
        self.assertAlmostEqual(totals["median_saving_fraction"], 0.6)
        self.assertAlmostEqual(totals["unknown_share"], 0.2)

        _, failed = pair("wf-fail")
        self.assertEqual((failed["misses"], failed["environment_or_tooling"], failed["confirmed"]),
                         (["c1", "c2"], ["c2"], ["c3"]))
        _, reused = pair("wf-reused")
        _, absent = pair("wf-absent")
        for label, entry, confirmed in (("reused result", reused, ["c2", "c3"]), ("absent result", absent, ["c1", "c3"])):
            with self.subTest(label):
                self.assertEqual((entry["confirmed"], entry["misses"], entry["qualifies"]), (confirmed, [], False))
        for entry in (failed, reused, absent):
            self.assertEqual({n: self.outcome_of(entry, n) for n in ids}, decisions, "results never change predictions")

        _, untimed = pair("wf-untimed")
        self.assertEqual({n: self.outcome_of(untimed, n) for n in ids}, decisions)
        _, unmapped = pair("wf-unmapped")
        for label, entry in (("missing timing", untimed), ("missing mapping", unmapped)):
            with self.subTest(label):
                self.assertFalse(entry["qualifies"])
                self.assertIsNone(entry["potential_seconds"])
                self.assertIsNone(entry["saving_fraction"])

        for wid in ("wf-wrong-id", "wf-blank-id", "wf-duplicate-id"):
            with self.subTest(wid):
                entry = self.cycle_of(self.analyzed(root, wid), wid, "n")
                self.assertEqual((entry["status"], self.rows_of(entry)), ("evaluated", [("c1", "unknown")]))
                self.assertFalse(entry["qualifies"])
                self.assertIsNone(entry["potential_seconds"])
                self.assertIsNone(entry["saving_fraction"])
        for wid, seconds in (("wf-overflow", [1e308, 1e308]), ("wf-bigint", [None, 2.5])):
            with self.subTest(wid):
                entry = self.cycle_of(self.analyzed(root, wid), wid, "n")
                self.assertEqual((entry["status"], self.rows_of(entry)),
                                 ("evaluated", [("c1", "would_reuse"), ("c2", "would_reuse")]))
                self.assertEqual([row["runner_seconds"] for row in entry["commands"]], seconds)
                self.assertFalse(entry["qualifies"])
                for key in ("runner_seconds", "potential_seconds", "blocked_seconds", "saving_fraction"):
                    self.assertIsNone(entry[key], key)
        with self.subTest("executed row without a result"):
            report = self.analyzed(root, "wf-noresult")
            entry, after = (self.cycle_of(report, "wf-noresult", did) for did in ("n", "q"))
            self.assertEqual((entry["status"], self.rows_of(entry)), ("evaluated", [("c1", "would_reuse")]))
            self.assertEqual((entry["confirmed"], entry["misses"], entry["qualifies"]), ([], [], False))
            self.assertEqual((after["status"], self.rows_of(after)), ("evaluated", [("c1", "unknown")]))
        for wid, (_, _, decision) in silent.items():
            control = "control" in wid
            with self.subTest(wid):
                report = self.analyzed(root, wid)
                entry = self.cycle_of(report, wid, "n")
                self.assertEqual((entry["status"], self.rows_of(entry)),
                                 ("evaluated", [("c1", decision), ("c2", "would_reuse")]))
                self.assertEqual((entry["confirmed"], entry["misses"], entry["qualifies"]),
                                 (["c2"], [], control))
                self.assertEqual((report["totals"]["qualifying_reruns"], report["totals"]["qualifying_workflows"]),
                                 (int(control), int(control)))
                if not control:
                    self.assertIsNone(report["totals"]["median_saving_fraction"])

        healthy = ["wf-base", "wf-fail", "wf-reused", "wf-absent", "wf-untimed", "wf-unmapped", "wf-broad"]
        together_ids = [*healthy, *damaged, "wf-noresult"]
        with self.subTest("damaged workflows leave their neighbors unchanged"):
            together = self.analyzed(root, *together_ids)
            for wid in healthy:
                self.assertEqual(self.workflow_of(together, wid), self.workflow_of(self.analyzed(root, wid), wid), wid)
        with self.subTest("the command prints strict JSON for all of them"):
            strict = self.run_cli(root, *together_ids)
            self.assertEqual([item["workflow_id"] for item in strict["workflows"]], sorted(together_ids))
            self.assertEqual(strict["rule_version"], 2)

    # VP-005 -----------------------------------------------------------------------------------------------
    def test_optional_report_fields(self):
        from knowledge_stage_evidence import verify_final_report

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("source.md", "case.log", "scoped-plan.json", "scoped-evidence.json"):
                (root / name).write_text(name, encoding="utf-8")
            state = {"artifacts": {"verification_plan": "vp.md", "test_execution_plan": "plan.json"},
                     "testing": {"source_state": "IMPLEMENTATION"}}
            plan = {"source_change_ref": "source.md", "selected_cases": {"always": ["VP-001"]}}

            def report(extra_case=None, execution=None):
                value = {"status": "passed", "verification_plan_ref": "vp.md", "test_execution_plan_ref": "plan.json",
                         "source_change_ref": "source.md", "testing_source_state": "IMPLEMENTATION",
                         "case_results": [{"case_id": "VP-001", "result": "passed", "evidence_mode": "executed",
                                           "evidence_refs": ["case.log"], **(extra_case or {})}],
                         "failures": [], "conclusion": {"result": "passed", "blocking_failures": []}}
                if execution is not None:
                    value["execution"] = execution
                return value

            command_entry = {"command": "python .agents/scripts/run_scoped_tests.py --plan scoped-plan.json --group g "
                                        "--output scoped-evidence.json", "case_ids": ["VP-001"], "runner_seconds": 1.5}
            reports = {"without optional fields": report(),
                       "with optional fields": report({"evidence_refs": ["case.log", "scoped-plan.json", "scoped-evidence.json"]},
                                                      {"scope_mode": "focused", "commands": [command_entry]})}
            for label, value in reports.items():
                with self.subTest(label):
                    self.assertEqual(verify_final_report(root, state, plan, value), set())

    # VP-008 -----------------------------------------------------------------------------------------------
    def test_main_guard_allows_command(self):
        """The real main-agent guard lets both analyzer commands through and still refuses the runtime path."""
        commands = ["python .agents/scripts/shadow_test_scope.py", "python .agents/scripts/shadow_test_scope.py wf-x",
                    "cat .agents/orchestration/runtime/wf-x.json"]
        program = ("import {createCoreTaskGuard} from './.agents/scripts/knowledge-core-task-guard.mjs';"
                   "const guard=createCoreTaskGuard({});"
                   f"const out=[];for(const command of {json.dumps(commands)})"
                   "out.push(guard.guardWrite({toolName:'bash',input:{command}},{cwd:process.cwd(),agent:{kind:'main'}})??null);"
                   "console.log(JSON.stringify(out));")
        done = subprocess.run(["node", "--input-type=module", "-e", program], cwd=WORKSPACE, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        first, second, runtime = json.loads(done.stdout)
        self.assertIsNone(first)
        self.assertIsNone(second)
        self.assertIs(runtime["block"], True)
        self.assertRegex(runtime["reason"], r"(?i)runtime")


if __name__ == "__main__":
    unittest.main()
