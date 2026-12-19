#!/usr/bin/env python3
"""Scoped diagnostics tests using real Git and the real audit/resolver CLIs."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
AUDIT = SCRIPTS / "audit_knowledge.py"
RESOLVER = SCRIPTS / "resolve_knowledge_context.py"
INDEX = ".agents/domain/index.md"
HEADER = "# Index\n\n| Capability | Doc | Sources |\n|---|---|---|\n"
CAP = "shop.refund"
OTHER = "shop.order"
DOC = ".agents/domain/shop/refund.md"
OTHER_DOC = ".agents/domain/shop/order.md"
SRC = "src/refund/a.py"
SECOND = "src/refund/b.py"
ROW = f"| {CAP} | {DOC} | src/refund/** |\n"
ROW_OTHER = f"| {OTHER} | {OTHER_DOC} | src/order/** |\n"


class ScopedKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.write(INDEX, HEADER + ROW + ROW_OTHER)
        self.write(DOC, "# Refund\n\nRules.\n")
        self.write(SRC, "initial\n")
        self.write(SECOND, "other\n")

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)

    def save(self, path, obj):
        self.write(path, json.dumps(obj, sort_keys=True))
        return hashlib.sha256((self.root / path).read_bytes()).hexdigest()

    def git(self, *args):
        return subprocess.run(["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0",
                               "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                               "-c", "commit.gpgsign=false", "-C", str(self.root), *args],
                              capture_output=True, text=True, check=True).stdout.strip()

    def init_git(self):
        self.git("init", "-q")
        self.git("config", "--local", "maintenance.auto", "false")
        self.git("config", "--local", "gc.auto", "0")
        self.git("config", "--local", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def cli(self, script, *args, code=0):
        # Git state must not change, including its index.
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, str(script), *args, "--root", str(self.root),
                                 "--contract", "v2"], capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertFalse(result.stderr, result.stderr)
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})
        return json.loads(result.stdout)

    def audit(self, *args, code=0):
        data = self.cli(AUDIT, *args, code=code)
        self.assertIs(data["advisory_only"], True)
        self.assertIs(data["coverage_certified"], False)
        return data

    def freshness(self, *args):
        data = self.audit("--capability", CAP, "--check-stale", *args)
        return data["capabilities"][0]["freshness"]

    def select(self, *args, dispatch="d1"):
        return self.cli(RESOLVER, "select", "--workflow-id", "wf-test",
                        "--role", "planner", "--session-id", "s1",
                        "--dispatch-id", dispatch, "--source-path", SRC, *args)

    def test_audit_requires_scope_and_does_not_inspect_unrelated_rows(self):
        self.audit(code=2)
        data = self.audit("--source-path", SRC)
        self.assertEqual(data["outcome"], "inspected")
        self.assertEqual([x["capability"] for x in data["capabilities"]], [CAP])
        self.assertEqual(data["findings"], [])
        self.assertEqual(data["capabilities"][0]["freshness"]["status"], "not_assessed")
        data = self.audit("--capability", OTHER)
        self.assertEqual(data["findings"][0]["code"], "doc_missing")

    def test_unmapped_overlap_unregistered_and_incomplete(self):
        self.write(INDEX, HEADER + ROW + f"| {OTHER} | | src/refund/** |\n")
        data = self.audit("--source-path", SRC, "--source-path", "src/unmapped.py",
                          "--source-path", OTHER_DOC, "--capability", "shop.unknown")
        self.assertEqual(set(data["path_matches"][SRC]), {CAP, OTHER})
        self.assertEqual({x["code"] for x in data["findings"]},
                         {"mapping_overlap", "path_unmapped", "doc_unregistered",
                          "capability_unknown", "row_incomplete"})

    def test_budget_reports_omissions_and_rejects_unbounded_scope(self):
        rows = "".join(f"| cap{i:02d} | .agents/domain/d{i}.md | src/refund/** |\n"
                       for i in range(14))
        self.write(INDEX, HEADER + rows)
        data = self.audit("--source-path", SRC, "--capability", "cap13")
        self.assertEqual(data["outcome"], "partial")
        self.assertEqual(len(data["capabilities"]), 12)
        self.assertEqual(len(data["omitted_capabilities"]), 2)
        self.assertEqual(data["capabilities"][0]["capability"], "cap13")
        self.audit(*(arg for i in range(65) for arg in ("--source-path", f"src/p{i}")), code=2)

    def test_document_limits_missing_registry_and_disabled(self):
        self.write(DOC, b"x" * 16385)
        self.assertEqual(self.audit("--capability", CAP)["findings"][0]["code"], "budget_exceeded")
        self.write(DOC, b"\xff")
        self.assertEqual(self.audit("--capability", CAP)["findings"][0]["code"], "doc_unusable")
        (self.root / INDEX).unlink()
        data = self.audit("--source-path", SRC)
        self.assertIn("registry_missing", {x["code"] for x in data["findings"]})
        self.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        self.write(INDEX, "malformed")
        self.assertEqual(self.audit("--capability", CAP)["outcome"], "not_enabled")
        self.audit("--source-path", "../escape", code=2)

    def test_freshness_checks_only_exact_sources(self):
        self.init_git()
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "no_scoped_change_detected")
        self.assertEqual(self.freshness()["status"], "source_scope_missing")
        self.write(SECOND, "unrelated change\n")
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "no_scoped_change_detected")
        self.write(SRC, "working change\n")
        data = self.freshness("--source-path", SRC)
        self.assertEqual(data["status"], "working_tree_changed")
        self.assertEqual(data["dirty_paths"], [SRC])
        self.git("add", SRC)
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "working_tree_changed")
        self.git("commit", "-qm", "source update")
        data = self.freshness("--source-path", SRC)
        self.assertEqual(data["status"], "source_newer")
        self.assertIsNotNone(data["source_commit"])
        self.write(DOC, "# Updated doc\n")
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "working_tree_changed")

    def test_staged_only_change_ignores_inherited_index(self):
        self.init_git()
        alternate = self.root / ".git/clean-index"
        alternate.write_bytes((self.root / ".git/index").read_bytes())
        self.write(SRC, "staged source\n")
        self.git("add", SRC)
        self.write(SRC, "initial\n")
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(alternate)}):
            data = self.freshness("--source-path", SRC)
        self.assertEqual(data["status"], "working_tree_changed")
        self.assertEqual(data["dirty_paths"], [SRC])

    def test_filter_cannot_be_hidden_by_inherited_config(self):
        self.write(".gitattributes", f"{SRC} filter=sentinel\n")
        self.init_git()
        with tempfile.TemporaryDirectory() as outside:
            sentinel = Path(outside) / "filter-ran"
            config = Path(outside) / "empty-config"
            config.write_text("", encoding="utf-8")
            program = (f"from pathlib import Path; import sys; "
                       f"Path({sentinel.as_posix()!r}).write_text('ran'); "
                       "sys.stdout.write(sys.stdin.read())")
            command = f"{shlex.quote(Path(sys.executable).as_posix())} -c {shlex.quote(program)}"
            self.git("config", "--local", "filter.sentinel.clean", command)
            self.write(SRC, "changed\n")
            with patch.dict(os.environ, {"GIT_CONFIG": str(config)}):
                data = self.freshness("--source-path", SRC)
            self.assertFalse(sentinel.exists(), "freshness must never execute Git clean filters")
            self.assertNotEqual(data["status"], "no_scoped_change_detected")

    def test_missing_untracked_ignored_and_hidden_index(self):
        self.init_git()
        alternate = self.root / ".git/clean-index"
        alternate.write_bytes((self.root / ".git/index").read_bytes())
        missing = "src/refund/missing.py"
        self.assertEqual(self.freshness("--source-path", missing)["status"], "scope_incomplete")
        self.write(missing, "new file")
        self.assertEqual(self.freshness("--source-path", missing)["status"], "working_tree_changed")
        self.write(".gitignore", missing + "\n")
        data = self.freshness("--source-path", missing)
        self.assertEqual(data["status"], "scope_incomplete")
        self.assertEqual(data["ignored_paths"], [missing])
        self.git("update-index", "--assume-unchanged", SRC)
        self.write(SRC, "hidden modification")
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(alternate)}):
            data = self.freshness("--source-path", SRC)
        self.assertEqual(data["status"], "scope_incomplete")
        self.assertEqual(data["unverified_index_paths"], [SRC])

    def test_no_git_and_shallow_history_are_not_clean(self):
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "unavailable")
        self.init_git()
        # A shallow boundary at HEAD is sufficient to make negative history uncertain.
        self.write(".git/shallow", self.git("rev-parse", "HEAD") + "\n")
        self.assertEqual(self.freshness("--source-path", SRC)["status"], "history_incomplete")

    def test_resolver_optional_freshness_and_reuse_invalidation(self):
        self.init_git()
        data = self.select("--check-stale")
        self.assertEqual(data["selected"][0]["freshness"], "no_scoped_change_detected")
        sh = self.save("evidence/selection.json", data)
        rh = self.save("evidence/report.json", {"contract": "knowledge-read-report/v1",
                       "binding": data["binding"], "selection_sha256": sh,
                       "reads": [{"path": DOC, "sha256": data["selected"][0]["sha256"]}]})
        recorded = self.cli(RESOLVER, "record", "--workflow-id", "wf-test", "--role", "planner",
                            "--session-id", "s1", "--dispatch-id", "d1",
                            "--selection", "evidence/selection.json", "--selection-sha256", sh,
                            "--report", "evidence/report.json", "--report-sha256", rh)
        ph = self.save("evidence/receipt.json", recorded)
        opts = ("--check-stale", "--prior-receipt", "evidence/receipt.json", "--prior-receipt-sha256", ph)
        self.assertEqual(self.select(*opts, dispatch="d2")["selected"][0]["delivery"], "reuse_reported_read")
        alternate = self.root / ".git/clean-index"
        alternate.write_bytes((self.root / ".git/index").read_bytes())
        self.write(SRC, "staged source, same doc\n")
        self.git("add", SRC)
        self.write(SRC, "initial\n")
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(alternate)}):
            staged = self.select(*opts, dispatch="staged")
        self.assertEqual(staged["selected"][0]["freshness"], "working_tree_changed")
        self.assertEqual(staged["selected"][0]["delivery"], "reference")
        self.assertEqual(staged["references"][0]["path"], DOC)
        self.git("reset", "HEAD", "--", SRC)
        self.write(SRC, "dirty source, same doc\n")
        changed = self.select(*opts, dispatch="d3")
        self.assertEqual(changed["selected"][0]["freshness"], "working_tree_changed")
        self.assertEqual(changed["selected"][0]["delivery"], "reference")
        self.assertEqual(changed["references"][0]["path"], DOC)
        self.assertEqual(self.select()["selected"][0]["freshness"], "not_assessed")


if __name__ == "__main__":
    unittest.main()
