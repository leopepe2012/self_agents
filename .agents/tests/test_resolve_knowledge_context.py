#!/usr/bin/env python3
"""Real CLI tests for bounded persistent knowledge selection and reported reads."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "resolve_knowledge_context.py"
INDEX = ".agents/domain/index.md"
CONFIG = ".agents/project-knowledge.json"
HEADER = "# Domain index\n\n| Capability | Doc | Sources |\n|---|---|---|\n"
A, B, C = "shop.coupon", "shop.order", "shop.refund"
DOC_A, DOC_B, DOC_C = (f".agents/domain/shop/{name}.md" for name in ("coupon", "order", "refund"))
SRC_A, SRC_B = "src/coupon/a.py", "src/order/b.py"
ROW_A = f"| {A} | {DOC_A} | src/coupon/** |\n"
ROW_B = f"| {B} | {DOC_B} | src/order/** |\n"
ROW_C = f"| {C} | {DOC_C} | src/coupon/**, src/order/** |\n"


class KnowledgeContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, path: str, data: str | bytes) -> str:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = data.encode("utf-8") if isinstance(data, str) else data
        target.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def save(self, path: str, value: dict) -> str:
        return self.write(path, json.dumps(value, sort_keys=True))

    def fixture(self, rows=ROW_A + ROW_B + ROW_C) -> None:
        self.write(INDEX, HEADER + rows)
        for path in (DOC_A, DOC_B, DOC_C):
            self.write(path, "# Capability\n\nVerified rules.\n")

    def cli(self, mode, *extra, role="planner", session="session-1", dispatch="dispatch-1",
            workflow="wf-demo", code=0) -> dict:
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        command = [sys.executable, str(SCRIPT), mode, "--root", str(self.root), "--contract", "v2",
                   "--workflow-id", workflow, "--role", role, "--session-id", session,
                   "--dispatch-id", dispatch, *extra]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, code, f"{command}\n{result.stdout}\n{result.stderr}")
        self.assertFalse(result.stderr, result.stderr)
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})
        data = json.loads(result.stdout)
        self.assertIs(data["dispatch_authorized"], False)
        return data

    def select(self, *args, **kwargs):
        return self.cli("select", *args, **kwargs)

    def selection_receipt(self, data: dict, reads: list[str]) -> tuple[str, str]:
        selection = "evidence/selection.json"
        report = "evidence/report.json"
        selection_hash = self.save(selection, data)
        report_hash = self.save(report, {
            "contract": "knowledge-read-report/v1", "binding": data["binding"],
            "selection_sha256": selection_hash,
            "reads": [{"path": item["path"], "sha256": item["sha256"]}
                      for item in data["selected"] if item["path"] in reads],
        })
        return selection_hash, report_hash

    def record(self, selection_hash, report_hash, **kwargs):
        return self.cli("record", "--selection", "evidence/selection.json",
                        "--selection-sha256", selection_hash, "--report", "evidence/report.json",
                        "--report-sha256", report_hash, **kwargs)

    def test_missing_registry_and_no_scan(self):
        data = self.select("--source-path", SRC_A, "--capability", A)
        self.assertEqual(data["outcome"], "no_context")
        self.assertEqual(data["registry_status"], "missing")
        self.assertEqual(data["unresolved_paths"], [SRC_A])
        self.assertEqual(data["unresolved_capabilities"], [A])
        self.assertFalse((self.root / INDEX).exists())
        self.assertEqual(data["optional_action"], "mandatory_only_source_verification")

    def test_exact_paths_overlap_and_explicit_priority(self):
        self.fixture()
        data = self.select("--source-path", SRC_A, "--source-path", SRC_B, "--capability", B)
        self.assertEqual([x["capability"] for x in data["selected"]], [B, C, A])
        self.assertEqual(data["selected"][1]["matched_paths"], [SRC_A, SRC_B])
        self.assertEqual(data["references"][0]["category"], "evidence")
        self.assertEqual(data["selected"][0]["freshness"], "not_assessed")
        self.assertNotIn("Verified rules", json.dumps(data))

    def test_mandatory_and_mutable_refs_not_injected(self):
        self.fixture()
        data = self.select("--source-path", SRC_A, "--mandatory-ref", DOC_A,
                           "--mutable-ref", DOC_C)
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["references"], [])
        self.assertEqual(data["mandatory_matches"], [{"capability": A, "path": DOC_A}])
        self.assertIn("mutable_reference_excluded", {x["code"] for x in data["gaps"]})

    def test_document_path_lookup_and_unmapped(self):
        self.fixture()
        data = self.select("--source-path", DOC_A, "--source-path", "src/unknown/x.py")
        self.assertEqual([x["capability"] for x in data["selected"]], [A])
        self.assertEqual(data["unresolved_paths"], ["src/unknown/x.py"])

    def test_role_budget_and_byte_budget(self):
        self.fixture()
        args = ("--source-path", SRC_A, "--source-path", SRC_B)
        data = self.select(*args, role="req_analyzer")
        self.assertEqual(len(data["selected"]), 2)
        self.assertEqual(data["budget"]["max_docs"], 2)
        self.assertIn("budget_exceeded", {x["code"] for x in data["gaps"]})
        data = self.select(*args, "--max-bytes", "1")
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["budget"]["selected_bytes"], 0)
        self.write(DOC_C, b"x" * 16385)
        data = self.select(*args, "--max-docs", "1")
        self.assertEqual(len(data["selected"]), 1)
        self.assertNotEqual(data["selected"][0]["path"], DOC_C)

    def test_missing_incomplete_empty_and_non_utf8_docs(self):
        self.fixture(ROW_A + ROW_B + f"| {C} | | src/coupon/** |\n")
        (self.root / DOC_A).unlink()
        self.write(DOC_B, "")
        data = self.select("--source-path", SRC_A, "--source-path", SRC_B)
        self.assertEqual({x["code"] for x in data["gaps"]}, {"doc_missing", "doc_empty", "row_incomplete"})
        self.write(DOC_A, b"\xff")
        data = self.select("--source-path", SRC_A)
        self.assertIn("doc_unusable", {x["code"] for x in data["gaps"]})

    def test_disabled_opt_in_and_invalid_registry(self):
        self.write(INDEX, "malformed")
        self.write(CONFIG, '{"mode":"disabled"}')
        self.assertEqual(self.select("--source-path", SRC_A)["outcome"], "not_enabled")
        self.write(CONFIG, '{"mode":"opt_in"}')
        self.assertEqual(self.select("--source-path", SRC_A, code=2)["outcome"], "fallback")
        (self.root / INDEX).unlink()
        self.assertEqual(self.select("--source-path", SRC_A)["outcome"], "not_enabled")
        self.write(CONFIG, '{"mode":"auto","mode":"disabled"}')
        self.assertEqual(self.select("--source-path", SRC_A, code=2)["references"], [])

    def test_unsafe_paths_and_symlink_docs(self):
        self.fixture()
        self.select("--source-path", "../escape", code=2)
        target = self.root / DOC_A
        target.unlink()
        try:
            target.symlink_to(self.root / DOC_B)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        data = self.select("--source-path", SRC_A)
        self.assertIn("doc_unusable", {x["code"] for x in data["gaps"]})
        self.assertNotIn(DOC_A, [x["path"] for x in data["selected"]])

    def test_optional_freshness_failure_without_git(self):
        self.fixture()
        data = self.select("--source-path", SRC_A, "--check-stale")
        self.assertEqual(data["outcome"], "selected")
        self.assertTrue(all(x["freshness"] == "unavailable" for x in data["selected"]))
        self.assertIn("freshness_unavailable", {x["code"] for x in data["gaps"]})

    def test_requested_freshness_failure_preserves_report_but_defers_reuse(self):
        self.fixture()
        data = self.select("--source-path", SRC_A, "--check-stale")
        self.assertEqual(data["optional_action"], "verify_optional_refs_against_source")
        self.assertIn("freshness_requires_source_verification", {x["code"] for x in data["gaps"]})
        sh, rh = self.selection_receipt(data, [DOC_A])
        receipt = self.record(sh, rh)
        self.assertEqual([x["path"] for x in receipt["reported_reads"]], [DOC_A])
        self.assertEqual(receipt["reusable_reads"], [])
        self.assertEqual(receipt["optional_action"], "defer_read_reuse")
        ph = self.save("evidence/receipt.json", receipt)
        later = self.select("--source-path", SRC_A, "--check-stale", "--prior-receipt",
                            "evidence/receipt.json", "--prior-receipt-sha256", ph, dispatch="dispatch-2")
        self.assertTrue(all(x["delivery"] == "reference" for x in later["selected"]))

    def test_current_registry_unavailable_keeps_read_report_without_reuse(self):
        self.fixture()
        data = self.select("--source-path", SRC_A)
        sh, rh = self.selection_receipt(data, [DOC_A])
        (self.root / INDEX).unlink()
        (self.root / INDEX).mkdir()
        receipt = self.record(sh, rh)
        self.assertEqual(receipt["outcome"], "recorded")
        self.assertIsNone(receipt["registry_unchanged"])
        self.assertEqual(receipt["read_provenance"], "agent_report_only")
        self.assertEqual([x["path"] for x in receipt["reported_reads"]], [DOC_A])
        self.assertEqual(receipt["reusable_reads"], [])
        self.assertIn("registry_unavailable", {x["code"] for x in receipt["gaps"]})
        self.assertEqual(receipt["optional_action"], "defer_read_reuse")
        failed = self.select("--source-path", SRC_A, code=2)
        self.assertEqual(failed["optional_action"], "mandatory_only_source_verification")
        self.assertEqual(failed["references"], [])
        self.assertEqual(failed["selected"], [])
        refused = self.record(sh, "0"*64, code=2)
        self.assertEqual(refused["reported_reads"], [])
        self.assertEqual(refused["reusable_reads"], [])
        self.assertEqual(refused["optional_action"], "defer_read_reuse")

    def test_reported_read_reuse_only_same_session_scope_and_hash(self):
        self.fixture()
        args = ("--source-path", SRC_A)
        data = self.select(*args)
        sh, rh = self.selection_receipt(data, [DOC_A])
        receipt = self.record(sh, rh)
        self.assertEqual(receipt["read_provenance"], "agent_report_only")
        self.assertEqual(receipt["unread_refs"], [DOC_C])
        prior = "evidence/receipt.json"
        ph = self.save(prior, receipt)
        opts = ("--prior-receipt", prior, "--prior-receipt-sha256", ph)
        data = self.select(*args, *opts, dispatch="dispatch-2")
        self.assertEqual([x["path"] for x in data["references"]], [DOC_C])
        self.assertEqual(next(x for x in data["selected"] if x["path"] == DOC_A)["delivery"],
                         "reuse_reported_read")
        self.assertEqual(len(self.select(*args, *opts, dispatch="dispatch-2",
                                         session="session-2")["references"]), 2)
        self.assertEqual(len(self.select(*args, "--capability", A, *opts,
                                         dispatch="dispatch-2")["references"]), 2)
        self.write(DOC_A, "# Changed\n")
        self.assertEqual(len(self.select(*args, *opts, dispatch="dispatch-2")["references"]), 2)

    def test_report_binding_and_changed_doc_invalidates_reuse(self):
        self.fixture()
        data = self.select("--source-path", SRC_A)
        sh, rh = self.selection_receipt(data, [DOC_A])
        self.record(sh, rh, dispatch="other", code=2)
        self.record("0" * 64, rh, code=2)
        self.write(DOC_A, "# Changed after dispatch\n")
        result = self.record(sh, rh)
        self.assertEqual(len(result["reported_reads"]), 1)
        self.assertEqual(result["reusable_reads"], [])
        self.assertIn("read_context_changed", {x["code"] for x in result["gaps"]})

    def test_pinned_policy_cannot_silently_disable(self):
        self.fixture()
        raw = (self.root / INDEX).read_bytes()
        snapshot = {"contract": "v2", "policy_mode": "auto", "policy_origin": "v2_default",
                    "initial_registry_status": "ready",
                    "initial_registry_digest": hashlib.sha256(raw).hexdigest()}
        path = "evidence/policy.json"
        digest = self.save(path, snapshot)
        self.write(CONFIG, '{"mode":"disabled"}')
        data = self.select("--source-path", SRC_A, "--policy-snapshot", path,
                           "--policy-snapshot-sha256", digest)
        self.assertTrue(data["enabled"])
        self.assertTrue(data["policy_drift"])
        self.assertEqual(data["outcome"], "selected")

    def test_report_rejects_unselected_refs_and_duplicate_reads(self):
        self.fixture()
        data = self.select("--source-path", SRC_A)
        sh, _ = self.selection_receipt(data, [DOC_A])
        report = {"contract": "knowledge-read-report/v1", "binding": data["binding"],
                  "selection_sha256": sh,
                  "reads": [{"path": DOC_B, "sha256": "0" * 64}]}
        rh = self.save("evidence/report.json", report)
        self.record(sh, rh, code=2)
        item = next(x for x in data["selected"] if x["path"] == DOC_A)
        report["reads"] = [{"path": DOC_A, "sha256": item["sha256"]}] * 2
        rh = self.save("evidence/report.json", report)
        self.record(sh, rh, code=2)

    def test_approved_opt_in_intent_resolves_only_actual_docs(self):
        # Exercise Batch C's actual CLI; no hand-built approval receipt.
        self.write(CONFIG, '{"mode":"opt_in"}')
        self.write(".gitignore", "evidence/\n")
        plan = "plans/p1/implementation-plan.md"
        plan_hash = self.write(plan, (
            "# Plan\n\n```yaml\nknowledge_bootstrap: true\nknowledge_targets:\n"
            f"  - capability: {A}\n    doc: {DOC_A}\n"
            "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
            "knowledge_registry_changes:\n"
            f"  - capability: {A}\n    doc: {DOC_A}\n"
            "    operation: register\n    sources: [src/coupon/**]\n    tasks: [TASK-001]\n```\n"
        ))
        def git(*args):
            return subprocess.run(["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0",
                                   "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                                   "-c", "commit.gpgsign=false", "-C", str(self.root), *args],
                                  capture_output=True, text=True, check=True).stdout.strip()
        git("init", "-q")
        git("config", "--local", "maintenance.auto", "false")
        git("config", "--local", "gc.auto", "0")
        git("add", ".")
        git("commit", "-qm", "fixture")
        checker = SCRIPT.with_name("check_knowledge_targets.py")
        def run_checker(*args):
            result = subprocess.run([sys.executable, str(checker), *args, "--root", str(self.root)],
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        policy = "evidence/policy.json"
        policy_hash = self.save(policy, run_checker("status", "--contract", "v2")["policy_snapshot"])
        baseline = "evidence/baseline.json"
        baseline_hash = self.save(baseline, run_checker("baseline", "--contract", "v2")["baseline"])
        args = ["intent", "--contract", "v2", "--workflow-id", "wf-demo",
                "--implementation-plan", plan, "--approved-plan-sha256", plan_hash,
                "--approval-ref", "approval-1", "--baseline", baseline, "--baseline-sha256", baseline_hash,
                "--policy-snapshot", policy, "--policy-snapshot-sha256", policy_hash,
                "--propose-opt-in-bootstrap"]
        for path in (INDEX, DOC_A, SRC_A):
            args.extend(("--planned-path", path))
        intent = "evidence/intent.json"
        intent_hash = self.save(intent, run_checker(*args)["knowledge_intent"])
        opts = ("--source-path", SRC_A, "--intent", intent, "--intent-sha256", intent_hash)
        data = self.select(*opts)
        self.assertTrue(data["enabled"])
        self.assertEqual(data["outcome"], "no_context")
        self.write(INDEX, HEADER + ROW_A)
        self.write(DOC_A, "# Actual doc\n")
        data = self.select(*opts)
        self.assertEqual([x["path"] for x in data["selected"]], [DOC_A])
        self.write(INDEX, HEADER + ROW_A + ROW_B)
        self.assertEqual(self.select(*opts, code=2)["references"], [])

    def test_registry_change_invalidates_prior_read(self):
        self.fixture()
        data = self.select("--source-path", SRC_A)
        sh, rh = self.selection_receipt(data, [DOC_A])
        receipt = self.record(sh, rh)
        prior = "evidence/receipt.json"
        ph = self.save(prior, receipt)
        self.write(INDEX, HEADER + ROW_A + ROW_C)
        data = self.select("--source-path", SRC_A, "--prior-receipt", prior,
                           "--prior-receipt-sha256", ph, dispatch="dispatch-2")
        self.assertEqual(len(data["references"]), 2)


if __name__ == "__main__":
    unittest.main()
