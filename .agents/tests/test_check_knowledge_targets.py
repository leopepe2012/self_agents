#!/usr/bin/env python3
"""PRE-O-001..009 (VP-001, VP-002, VP-004 .. VP-008, VP-010, VP-011): real-subprocess tests of
`.agents/scripts/check_knowledge_targets.py`.

Spec: the checker contract and decisions DEC-001 .. DEC-003, DEC-006, DEC-007, DEC-010 of
the historical implementation plan:
https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-21-project-knowledge/implementation-plan.md
Expected results come from the historical verification plan, never from the script:
https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-21-project-knowledge/verification-plan.md

Every case runs the real CLI against an isolated temporary Git
repository built from one shared fixture; nothing is mocked and no live workflow state is read.

A missing script is a failure, not a skip: a skip is not a pass and CI must not go green without the production
script. Assertions use the exit code, `outcome` and the set of `(code, capability)` pairs of `findings`, never the
`detail` text. The standard library and `unittest` only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / ".agents" / "scripts" / "check_knowledge_targets.py"

COUPON, ORDER, REFUND = "shop.coupon", "shop.order", "shop.refund"
DOCS = {
    COUPON: ".agents/domain/shop/coupon.md",
    ORDER: ".agents/domain/shop/order.md",
    REFUND: ".agents/domain/shop/refund.md",
}
INDEX = ".agents/domain/index.md"
SRC_A, SRC_B, SRC_MISC = "src/coupon/a.py", "src/order/b.py", "src/misc/c.py"
PLAN = "plans/p1/implementation-plan.md"
WORKFLOW_ID = "wf-demo-1"
LINK_REF = "[history](../../../plans/p1/)"

INDEX_HEAD = "# Domain index\n\n| Capability | Doc | Sources |\n|---|---|---|\n"
ROW_A = f"| {COUPON} | {DOCS[COUPON]} | src/coupon/** |\n"
ROW_B = f"| {ORDER} | {DOCS[ORDER]} | src/order/** |\n"
ROW_REFUND = f"| {REFUND} | {DOCS[REFUND]} | src/refund/** |\n"

Target = namedtuple("Target", "cap op doc tasks", defaults=(None, "[TASK-001]"))
Rationale = namedtuple("Rationale", "cap code note", defaults=("Because.",))

ERROR_CODES = {"input_unreadable", "baseline_unusable"}
DEFAULT_OUTCOME = {0: "passed", 1: "failed", 2: "error"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
         "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", check=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return result.stdout.strip()


def fence(body: str) -> str:
    return "```yaml\n" + body.rstrip("\n") + "\n```\n"


def declaration(targets=(), rationales=()) -> str:
    """One fenced knowledge declaration block in the grammar of design.md "Plan declaration"."""
    lines = ["knowledge_targets:" if targets else "knowledge_targets: []"]
    for target in targets:
        lines += [f"  - doc: {target.doc or DOCS[target.cap]}", f"    capability: {target.cap}",
                  f"    operation: {target.op}", f"    tasks: {target.tasks}"]
    if rationales:
        lines.append("no_knowledge_rationale:")
        for item in rationales:
            lines += [f"  - capability: {item.cap}", f"    code: {item.code}", f"    note: {item.note}"]
    return fence("\n".join(lines))


def plan_text(*blocks: str) -> str:
    return "# Implementation plan\n\n" + "\n".join(blocks)


def rationale_lines(cap: str, code: str) -> str:
    return f"  - capability: {cap}\n    code: {code}\n    note: Because.\n"


class Run:
    def __init__(self, args: list[str], completed: subprocess.CompletedProcess) -> None:
        self.args = args
        self.returncode = completed.returncode
        self.stdout = completed.stdout
        self.stderr = completed.stderr
        try:
            data = json.loads(completed.stdout)
        except ValueError:
            data = None
        self.data = data if isinstance(data, dict) else None

    def describe(self) -> str:
        return f"args={self.args}\nexit={self.returncode}\nstdout={self.stdout!r}\nstderr={self.stderr!r}"

    def pairs(self) -> set[tuple[str, str | None]]:
        return {(item["code"], item["capability"]) for item in self.data["findings"]}


_TEMPLATES: dict[tuple, Path] = {}
_TEMPLATE_DIR: tempfile.TemporaryDirectory | None = None


def _template(index: bool, git_repo: bool, commit_order_doc: bool, ignore_plans: bool) -> Path:
    """Build once per variant: the shared fixture of the verification plan, copied for every case."""
    global _TEMPLATE_DIR
    key = (index, git_repo, commit_order_doc, ignore_plans)
    if key in _TEMPLATES:
        return _TEMPLATES[key]
    if _TEMPLATE_DIR is None:
        _TEMPLATE_DIR = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    root = Path(_TEMPLATE_DIR.name) / f"template-{len(_TEMPLATES)}"
    files = {
        DOCS[COUPON]: "# Coupon\n\nCoupon rules.\n",
        DOCS[ORDER]: "# Order\n\nOrder rules.\n",
        SRC_A: "print('a')\n",
        SRC_B: "print('b')\n",
        SRC_MISC: "print('c')\n",
        PLAN: plan_text("No declaration yet.\n"),
    }
    if index:
        files[INDEX] = INDEX_HEAD + ROW_A + ROW_B
    if ignore_plans:
        files[".gitignore"] = "plans/\n"
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    if git_repo:
        git(root, "init", "-q")
        # The fixture is copied immediately after commit. Disable automatic maintenance
        # and legacy auto-GC locally so no background Git process can race copytree.
        # Copies inherit these settings; production repositories are unaffected.
        git(root, "config", "--local", "maintenance.auto", "false")
        git(root, "config", "--local", "gc.auto", "0")
        git(root, "config", "core.autocrlf", "false")
        # Production commits as the user (knowledge_snapshot.publish_plan); CI has no global identity.
        git(root, "config", "user.name", "Fixture")
        git(root, "config", "user.email", "fixture@example.invalid")
        exclude = root / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(".baselines/\n", encoding="utf-8")
        tracked = [name for name in files
                   if not (ignore_plans and name == PLAN) and not (not commit_order_doc and name == DOCS[ORDER])]
        git(root, "add", "--", *tracked)
        git(root, "commit", "-q", "-m", "fixture")
    _TEMPLATES[key] = root
    return root


class Workspace:
    """A private copy of the shared fixture. `index=False` omits .agents/domain/index.md; `git_repo=False` omits Git;
    `commit_order_doc=False` leaves B's doc untracked; `ignore_plans=True` ignores `plans/` and never commits it."""

    def __init__(self, case: unittest.TestCase, *, index=True, git_repo=True, commit_order_doc=True,
                 ignore_plans=False) -> None:
        self.case = case
        self.ignore_plans = ignore_plans
        self.base = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        case.addCleanup(self.base.cleanup)
        self.outside = Path(self.base.name).resolve()
        self.root = self.outside / "ws"
        shutil.copytree(_template(index, git_repo, commit_order_doc, ignore_plans), self.root)

    # -- fixture editing ---------------------------------------------------------------------------------------
    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def touch(self, relative: str, extra: str = "\n# changed\n") -> None:
        path = self.root / relative
        path.write_bytes(path.read_bytes() + extra.encode("utf-8"))

    def delete(self, relative: str) -> None:
        (self.root / relative).unlink()

    def declare(self, *blocks: str) -> None:
        self.write(PLAN, plan_text(*blocks))

    def history_text(self, ref: str | None = None) -> str:
        """The change-history reference this fixture's A5 form needs (the link, or the workflow ID when ignored)."""
        return ref if ref is not None else (f"Changed in {WORKFLOW_ID}.\n" if self.ignore_plans else LINK_REF + "\n")

    def edit_doc(self, capability: str, ref: str | None = None) -> None:
        self.touch(DOCS[capability], "\nEdited.\n\n" + self.history_text(ref))

    def commit(self, message: str) -> str:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)
        return git(self.root, "rev-parse", "HEAD")

    def capture(self, name: str) -> str:
        """Write a baseline `{head, hashes}` for the current tree and return its workspace-relative path."""
        modified = git(self.root, "diff", "--name-only", "-z", "HEAD").split("\0")
        untracked = git(self.root, "ls-files", "-o", "--exclude-standard", "-z").split("\0")
        hashes = {name: sha256((self.root / name).read_bytes())
                  for name in sorted({*modified, *untracked}) if name and (self.root / name).is_file()}
        relative = f".baselines/{name}.json"
        self.write(relative, json.dumps({"head": git(self.root, "rev-parse", "HEAD"), "hashes": hashes}))
        return relative

    def capture_v2(self, name: str) -> str:
        relative = f".baselines/{name}.json"
        result = subprocess.run([sys.executable, str(SCRIPT), "baseline", "--contract", "v2", "--root", str(self.root)],
                                capture_output=True, text=True, encoding="utf-8")
        self.case.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.write(relative, json.dumps(json.loads(result.stdout)["baseline"]))
        return relative

    # -- running the checker -----------------------------------------------------------------------------------
    def run(self, mode: str, *, plan: str | None = PLAN, baseline: str | None = None, planned=(),
            workflow_id: str | None = None, capabilities=(), script: Path = SCRIPT) -> Run:
        self.case.assertTrue(
            SCRIPT.is_file(), f"the approved contract {SCRIPT.relative_to(REPO_ROOT).as_posix()} does not exist")
        self.case.assertTrue(script.is_file(), f"checker script missing: {script}")
        args = [sys.executable, str(script), mode, "--root", str(self.root)]
        if mode != "stale" and plan is not None:
            args += ["--implementation-plan", plan]
        if baseline is not None:
            args += ["--baseline", baseline]
        for path in planned:
            args += ["--planned-path", path]
        if workflow_id is not None:
            args += ["--workflow-id", workflow_id]
        for capability in capabilities:
            args += ["--capability", capability]
        env = {key: value for key, value in os.environ.items()
               if key not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        completed = subprocess.run(args, cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                                   check=False, env=env)
        return Run(args, completed)

    def snapshot(self) -> dict:
        """Workspace file bytes, `git status --porcelain`, HEAD, the `.git` refs, the index and configuration."""
        files = {}
        for path in sorted(self.root.rglob("*")):
            relative = path.relative_to(self.root).as_posix()
            if path.is_file() and (not relative.startswith(".git/") or relative in (".git/index", ".git/config")):
                files[relative] = sha256(path.read_bytes())
        refs = {}
        for path in sorted((self.root / ".git" / "refs").rglob("*")):
            if path.is_file():
                refs[path.relative_to(self.root).as_posix()] = path.read_text(encoding="utf-8")
        packed = self.root / ".git" / "packed-refs"
        return {
            "files": files,
            "refs": refs,
            "packed_refs": packed.read_text(encoding="utf-8") if packed.exists() else None,
            "head_file": (self.root / ".git" / "HEAD").read_text(encoding="utf-8"),
            "head": git(self.root, "rev-parse", "HEAD"),
            "status": git(self.root, "status", "--porcelain"),
        }


class CheckKnowledgeTargetsTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        global _TEMPLATE_DIR
        if _TEMPLATE_DIR is not None:
            _TEMPLATE_DIR.cleanup()
            _TEMPLATE_DIR = None
            _TEMPLATES.clear()

    def assert_run(self, run: Run, exit_code: int, *, outcome: str | None = None, pairs=None, include=(),
                   codes=(), allow_findings: bool = False) -> None:
        """Exit code and `outcome`; `pairs` is the exact set of `(code, capability)`, `include` a subset of pairs and
        `codes` a subset of codes. An exit-0 run has no findings unless `allow_findings` (the stale rows, whose
        expected findings are then stated through `pairs`/`codes`). `detail` is never read."""
        self.assertEqual(run.returncode, exit_code, run.describe())
        self.assertIsNotNone(run.data, "stdout must be one JSON object\n" + run.describe())
        self.assertEqual(run.data.get("outcome"), outcome or DEFAULT_OUTCOME[exit_code], run.describe())
        self.assertIn("findings", run.data, run.describe())
        found = run.pairs()
        if exit_code == 0 and not allow_findings:
            self.assertEqual(found, set(), run.describe())
        if pairs is not None:
            self.assertEqual(found, set(pairs), run.describe())
        self.assertLessEqual(set(include), found, run.describe())
        self.assertLessEqual(set(codes), {code for code, _ in found}, run.describe())

    def assert_deviations(self, run: Run, expected: list[dict]) -> None:
        actual = [{key: item.get(key) for key in ("capability", "doc")} for item in run.data.get("deviations", [])]
        self.assertEqual(actual, expected, run.describe())

    # ---------------------------------------------------------------------------------------------------------
    def test_fixture_disables_automatic_git_maintenance(self) -> None:
        """The shared Git template and each copy must remain free of auto-maintenance."""
        template = _template(True, True, False, False)
        ws = Workspace(self, commit_order_doc=False)
        for root in (template, ws.root):
            with self.subTest(root=root):
                self.assertEqual(git(root, "config", "--local", "--get", "maintenance.auto"), "false")
                self.assertEqual(git(root, "config", "--local", "--get", "gc.auto"), "0")

    def test_vp001_not_enabled(self) -> None:
        """VP-001 (REQ-001, SC-1): without .agents/domain/index.md every mode exits 0 with `not_enabled`."""
        ws = Workspace(self, index=False)
        missing = ".baselines/does-not-exist.json"
        runs = {
            "plan": ws.run("plan", planned=[SRC_A]),
            "result": ws.run("result", baseline=missing),
            "complete": ws.run("complete", baseline=missing, workflow_id=WORKFLOW_ID),
            "stale": ws.run("stale"),
        }
        for mode, run in runs.items():
            with self.subTest(mode=mode):
                self.assert_run(run, 0, outcome="not_enabled", pairs=set())
                self.assertEqual(run.data.get("mode"), mode, run.describe())
                self.assertIs(run.data.get("enabled"), False, run.describe())
                self.assertEqual(run.data["findings"], [], run.describe())

    def test_domain_root_is_agents_domain(self) -> None:
        """The registry is read from .agents/domain/index.md only; a legacy docs/domain/index.md is ignored."""
        ws = Workspace(self)
        run = ws.run("plan", planned=[SRC_A])
        self.assertIs(run.data.get("enabled"), True, run.describe())
        self.assertNotEqual(run.data.get("outcome"), "not_enabled", run.describe())
        legacy = Workspace(self, index=False)
        legacy.write("docs/domain/index.md", INDEX_HEAD + ROW_A + ROW_B)
        run = legacy.run("plan", planned=[SRC_A])
        self.assert_run(run, 0, outcome="not_enabled", pairs=set())
        self.assertIs(run.data.get("enabled"), False, run.describe())

    def test_vp002_index_is_the_single_authority(self) -> None:
        """VP-002 (REQ-002): the index table alone maps paths to capabilities and a malformed index is refused."""
        rationale_a = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])
        with self.subTest(case="glob resolves a deep path to A"):
            ws = Workspace(self)
            ws.declare(rationale_a)
            self.assert_run(ws.run("plan", planned=["src/coupon/deep/x.py"]), 0)
        with self.subTest(case="path of B is not covered by A"):
            ws = Workspace(self)
            ws.declare(rationale_a)
            self.assert_run(ws.run("plan", planned=[SRC_B]), 1, pairs={("capability_uncovered", ORDER)})
        malformed = {
            "no table": "# Domain index\n\nNothing tabular here.\n",
            "duplicate capability ID": INDEX_HEAD + ROW_A + ROW_B + f"| {COUPON} | .agents/domain/shop/other.md | src/other/** |\n",
            "duplicate Doc": INDEX_HEAD + ROW_A + ROW_B + f"| shop.other | {DOCS[COUPON]} | src/other/** |\n",
            "Doc outside .agents/domain": INDEX_HEAD + ROW_A + ROW_B + "| shop.other | notes/other.md | src/other/** |\n",
            "ID unmapped": INDEX_HEAD + ROW_A + ROW_B + "| unmapped | .agents/domain/shop/unmapped.md | src/other/** |\n",
        }
        for label, index_text in malformed.items():
            with self.subTest(case=label):
                ws = Workspace(self)
                ws.declare(rationale_a)
                ws.write(INDEX, index_text)
                self.assert_run(ws.run("plan", planned=[SRC_A]), 1, codes={"index_malformed"})
        with self.subTest(case="incomplete row still maps paths"):
            ws = Workspace(self)
            ws.declare(rationale_a)
            ws.write(INDEX, INDEX_HEAD + ROW_A + ROW_B + f"| {REFUND} | | src/refund/** |\n")
            self.assert_run(ws.run("plan", planned=["src/refund/x.py"]), 1,
                            pairs={("capability_uncovered", REFUND)})

    def test_vp004_plan_declaration_and_coverage(self) -> None:
        """VP-004 (REQ-003, SC-2, SC-3, SC-4, SC-12): plan needs a well-formed declaration covering what it touches."""
        no_behavior_change = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])

        def plan(*blocks: str, planned=(SRC_A,), prepare=None) -> Run:
            ws = Workspace(self)
            ws.declare(*blocks)
            if prepare:
                prepare(ws)
            return ws.run("plan", planned=list(planned))

        with self.subTest(case="SC-2 no declaration block"):
            self.assert_run(plan(fence("preparation_targets: []")), 1, codes={"declaration_missing"})
        update_a = f"  - doc: {DOCS[COUPON]}\n    capability: {COUPON}\n    operation: update\n    tasks: [TASK-001]\n"
        rationale_a = "no_knowledge_rationale:\n" + rationale_lines(COUPON, "no_behavior_change")
        malformed = {
            "null targets": "knowledge_targets: null\n" + rationale_a,
            "scalar targets": f"knowledge_targets: {DOCS[COUPON]}\n" + rationale_a,
            "target without tasks": f"knowledge_targets:\n  - doc: {DOCS[COUPON]}\n    capability: {COUPON}\n"
                                    "    operation: update\n",
            "operation delete": "knowledge_targets:\n" + update_a.replace("update", "delete"),
            "rationale without note": "knowledge_targets: []\nno_knowledge_rationale:\n"
                                      f"  - capability: {COUPON}\n    code: no_behavior_change\n",
            "no_capability on a capability": "knowledge_targets: []\nno_knowledge_rationale:\n"
                                             + rationale_lines(COUPON, "no_capability"),
            "no_behavior_change on unmapped": "knowledge_targets: []\nno_knowledge_rationale:\n"
                                              + rationale_lines("unmapped", "no_behavior_change"),
            "capability in both keys": "knowledge_targets:\n" + update_a + rationale_a,
            "capability named twice": "knowledge_targets: []\nno_knowledge_rationale:\n"
                                      + rationale_lines(COUPON, "no_behavior_change")
                                      + rationale_lines(COUPON, "docs_still_accurate"),
            "empty targets without rationale": "knowledge_targets: []\n",
        }
        for label, body in malformed.items():
            with self.subTest(case=f"malformed: {label}"):
                self.assert_run(plan(fence(body)), 1, codes={"declaration_malformed"})
        with self.subTest(case="malformed: two declaration blocks"):
            self.assert_run(plan(no_behavior_change, no_behavior_change), 1, codes={"declaration_malformed"})

        with self.subTest(case="SC-3 only an unmapped rationale"):
            run = plan(declaration(rationales=[Rationale("unmapped", "no_capability")]))
            self.assert_run(run, 1, pairs={("capability_uncovered", COUPON)})
        with self.subTest(case="SC-4 no_behavior_change covers A"):
            self.assert_run(plan(no_behavior_change), 0, outcome="passed")
        with self.subTest(case="SC-12 target A and rationale B"):
            block = declaration([Target(COUPON, "update")], [Rationale(ORDER, "docs_still_accurate")])
            self.assert_run(plan(block, planned=[SRC_A, SRC_B, DOCS[COUPON]]), 0)
        with self.subTest(case="target outside .agents/domain"):
            block = declaration([Target(COUPON, "update", doc="notes/coupon.md")])
            self.assert_run(plan(block), 1, codes={"target_outside_docs_domain"})
        with self.subTest(case="create while the doc exists"):
            self.assert_run(plan(declaration([Target(COUPON, "create")])), 1, codes={"create_existing_doc"})
        with self.subTest(case="update after the doc is deleted"):
            run = plan(declaration([Target(COUPON, "update")]), prepare=lambda ws: ws.delete(DOCS[COUPON]))
            self.assert_run(run, 1, codes={"update_missing_doc"})
        with self.subTest(case="target doc differs from the row"):
            block = declaration([Target(COUPON, "create", doc=".agents/domain/shop/other.md")])
            self.assert_run(plan(block), 1, codes={"target_doc_mismatch"})
        with self.subTest(case="rationale for an unknown capability"):
            block = declaration(rationales=[Rationale(COUPON, "no_behavior_change"),
                                            Rationale("shop.unknown", "no_behavior_change")])
            self.assert_run(plan(block), 1, codes={"unknown_capability"})
        incomplete_b = lambda ws: ws.write(INDEX, INDEX_HEAD + ROW_A + f"| {ORDER} | | src/order/** |\n")
        for state, prepare in (("doc deleted", lambda ws: ws.delete(DOCS[ORDER])), ("row without Doc", incomplete_b)):
            with self.subTest(case=f"docs_still_accurate needs a doc ({state})"):
                block = declaration(rationales=[Rationale(ORDER, "docs_still_accurate")])
                self.assert_run(plan(block, planned=[SRC_B], prepare=prepare), 1,
                                pairs={("rationale_doc_missing", ORDER)})
            with self.subTest(case=f"no_behavior_change needs no doc ({state})"):
                block = declaration(rationales=[Rationale(ORDER, "no_behavior_change")])
                self.assert_run(plan(block, planned=[SRC_B], prepare=prepare), 0)
        with self.subTest(case="no planned path"):
            run = plan(no_behavior_change, planned=())
            self.assert_run(run, 2, codes={"planned_paths_missing"})

    def test_vp005_first_touch_at_plan_time(self) -> None:
        """VP-005 (REQ-004, SC-5 plan half): a path matching no row needs an unmapped entry or a create target."""
        unmatched = "src/refund/api.py"
        default = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])
        create = declaration([Target(REFUND, "create")])

        def plan(block: str, planned: list[str]) -> Run:
            ws = Workspace(self)
            ws.declare(block)
            return ws.run("plan", planned=planned)

        with self.subTest(case="neither an unmapped entry nor a target"):
            self.assert_run(plan(default, [unmatched]), 1, codes={"path_unmapped_uncovered"})
        with self.subTest(case="unmapped / no_capability"):
            block = declaration(rationales=[Rationale("unmapped", "no_capability")])
            self.assert_run(plan(block, [unmatched]), 0)
        with self.subTest(case="create target with the doc and the index planned"):
            self.assert_run(plan(create, [unmatched, DOCS[REFUND], INDEX]), 0)
        with self.subTest(case="create target without the index planned"):
            self.assert_run(plan(create, [unmatched, DOCS[REFUND]]), 1, codes={"index_row_not_planned"})

    def test_vp006_result_check(self) -> None:
        """VP-006 (REQ-005, REQ-006, SC-4, SC-6, SC-7, SC-10, SC-12): the delta since a baseline maps to capabilities."""

        def result(*blocks: str, edit) -> Run:
            ws = Workspace(self)
            ws.declare(*blocks)
            baseline = ws.capture("B0")
            edit(ws)
            return ws.run("result", baseline=baseline)

        with self.subTest(case="SC-4 source edit, no_behavior_change"):
            run = result(declaration(rationales=[Rationale(COUPON, "no_behavior_change")]),
                         edit=lambda ws: ws.touch(SRC_A))
            self.assert_run(run, 0, outcome="passed")
            self.assert_deviations(run, [])
        with self.subTest(case="SC-6 doc edited under docs_still_accurate is a deviation"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.edit_doc(COUPON)

            run = result(declaration(rationales=[Rationale(COUPON, "docs_still_accurate")]), edit=edit)
            self.assert_run(run, 0)
            self.assert_deviations(run, [{"capability": COUPON, "doc": DOCS[COUPON]}])
        with self.subTest(case="SC-7 doc of an undeclared capability"):
            run = result(declaration(rationales=[Rationale(COUPON, "no_behavior_change")]),
                         edit=lambda ws: ws.edit_doc(ORDER))
            self.assert_run(run, 1, pairs={("doc_capability_undeclared", ORDER)})
        with self.subTest(case="SC-10 source of an undeclared capability"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.touch(SRC_B)

            self.assert_run(result(declaration([Target(COUPON, "update")]), edit=edit), 1,
                            pairs={("capability_undeclared", ORDER)})
        with self.subTest(case="SC-12 target A and rationale B, both sources and A's doc"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.touch(SRC_B)
                ws.edit_doc(COUPON)

            block = declaration([Target(COUPON, "update")], [Rationale(ORDER, "no_behavior_change")])
            self.assert_run(result(block, edit=edit), 0)
        with self.subTest(case="declared doc not edited is not required by result"):
            self.assert_run(result(declaration([Target(COUPON, "update")]), edit=lambda ws: ws.touch(SRC_A)), 0)
        with self.subTest(case="a source path that matches no row"):
            block = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])
            self.assert_run(result(block, edit=lambda ws: ws.touch(SRC_MISC)), 0)
        with self.subTest(case="a new doc that no row or target names"):
            block = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])
            run = result(block, edit=lambda ws: ws.write(".agents/domain/shop/stray.md", "# Stray\n"))
            self.assert_run(run, 1, pairs={("doc_capability_undeclared", None)})

    def test_vp007_completion_check(self) -> None:
        """VP-007 (REQ-004, REQ-007, REQ-011, SC-4, SC-5, SC-8, SC-12): complete checks targets, rows and history."""

        def complete(*blocks: str, edit, **variant) -> Run:
            ws = Workspace(self, **variant)
            ws.declare(*blocks)
            baseline = ws.capture("B0")
            edit(ws)
            return ws.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID)

        update_a = declaration([Target(COUPON, "update")])
        with self.subTest(case="SC-8 target doc unchanged"):
            self.assert_run(complete(update_a, edit=lambda ws: ws.touch(SRC_A)), 1,
                            pairs={("target_doc_unchanged", COUPON)})
        with self.subTest(case="SC-12 target A and rationale B"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.touch(SRC_B)
                ws.edit_doc(COUPON)

            block = declaration([Target(COUPON, "update")], [Rationale(ORDER, "no_behavior_change")])
            self.assert_run(complete(block, edit=edit), 0)
        with self.subTest(case="SC-4 rationale only"):
            block = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])
            self.assert_run(complete(block, edit=lambda ws: ws.touch(SRC_A)), 0, outcome="passed")

        create_refund = declaration([Target(REFUND, "create")])

        def add_source(ws: Workspace) -> None:
            ws.write("src/refund/api.py", "print('refund')\n")

        def add_doc(ws: Workspace) -> None:
            ws.write(DOCS[REFUND], f"# Refund\n\nRefund rules.\n\n{LINK_REF}\n")

        def add_row(ws: Workspace) -> None:
            ws.touch(INDEX, ROW_REFUND)

        with self.subTest(case="SC-5 doc, source and index row in the delta"):
            self.assert_run(complete(create_refund, edit=lambda ws: (add_source(ws), add_doc(ws), add_row(ws))), 0)
        with self.subTest(case="SC-5 without the index row"):
            run = complete(create_refund, edit=lambda ws: (add_source(ws), add_doc(ws)))
            self.assert_run(run, 1, pairs={("index_row_missing", REFUND)})
        with self.subTest(case="SC-5 with the row and without the doc"):
            run = complete(create_refund, edit=lambda ws: (add_source(ws), add_row(ws)))
            self.assert_run(run, 1, include={("target_doc_unchanged", REFUND), ("target_doc_missing", REFUND)})
        with self.subTest(case="doc rewritten to whitespace only"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.write(DOCS[COUPON], " \n\n\t\n")

            self.assert_run(complete(update_a, edit=edit), 1, include={("target_doc_empty", COUPON)})
        with self.subTest(case="SC-6 deviation is printed and the exit is 0"):
            def edit(ws: Workspace) -> None:
                ws.touch(SRC_A)
                ws.edit_doc(COUPON)

            run = complete(declaration(rationales=[Rationale(COUPON, "docs_still_accurate")]), edit=edit)
            self.assert_run(run, 0)
            self.assert_deviations(run, [{"capability": COUPON, "doc": DOCS[COUPON]}])

        # Change-history reference, both A5 forms (former VP-009).
        history = (
            (False, "link to the planning folder", LINK_REF + "\n", 0),
            (False, "link to a file in the planning folder", "[spec](../../../plans/p1/spec.md)\n", 0),
            (False, "workflow ID without a link", f"Changed in {WORKFLOW_ID}.\n", 1),
            (True, "workflow ID", f"Changed in {WORKFLOW_ID}.\n", 0),
            (True, "link without the workflow ID", LINK_REF + "\n", 1),
            (True, "only a longer workflow ID", "Changed in wf-demo-10.\n", 1),
        )
        for ignored, label, text, exit_code in history:
            with self.subTest(case=f"history, plans {'ignored' if ignored else 'not ignored'}: {label}"):
                def edit(ws: Workspace, text=text) -> None:
                    ws.touch(SRC_A)
                    ws.edit_doc(COUPON, ref=text)

                run = complete(update_a, edit=edit, ignore_plans=ignored)
                if exit_code == 0:
                    self.assert_run(run, 0)
                elif ignored:
                    self.assert_run(run, 1, codes={"history_reference_missing"})
                else:
                    self.assert_run(run, 1, pairs={("history_reference_missing", COUPON)})

    def test_kgf_completion_link_matrix_uses_actual_git_ignore(self) -> None:
        """VP-006: the DEC-007 link rule follows real check-ignore, not index state."""
        update = declaration([Target(COUPON, "update")])

        def scenario(variant, plan_setup, history: str) -> Run:
            ws = Workspace(self, **variant)
            ws.declare(update)
            plan_setup(ws)
            baseline = ws.capture("B0")
            ws.touch(SRC_A)
            ws.edit_doc(COUPON, ref=history)
            return ws.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID)

        def untracked(ws: Workspace) -> None:
            git(ws.root, "rm", "--cached", "-q", "--", PLAN)

        def staged(ws: Workspace) -> None:
            ws.touch(PLAN, "\n# staged plan edit\n")
            git(ws.root, "add", "--", PLAN)

        cases = (
            ("untracked nonignored plan needs a link", {}, untracked, LINK_REF + "\n", 0),
            ("staged nonignored plan needs a link", {}, staged, LINK_REF + "\n", 0),
            ("committed nonignored plan needs a link", {}, lambda ws: None, LINK_REF + "\n", 0),
            ("nonignored plan rejects a bare workflow token", {}, untracked,
             f"Changed in {WORKFLOW_ID}.\n", 1),
        )
        for label, variant, setup, history, code in cases:
            with self.subTest(case=label):
                self.assert_run(scenario(variant, setup, history), code)
        ignored = Workspace(self, ignore_plans=True)
        ignored.declare(update)
        git(ignored.root, "add", "-f", "--", PLAN)
        ignored.commit("tracked plan matching ignore pattern")
        baseline = ignored.capture("B0")
        ignored.touch(SRC_A)
        ignored.write(DOCS[COUPON], "# Coupon\n\nCoupon rules.\n\n" + LINK_REF + "\n")
        # Git check-ignore reports the tracked path as nonignored: index
        # membership wins over the pattern, so the link rule applies.
        self.assert_run(ignored.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID), 0)
        ignored.write(DOCS[COUPON], "# Coupon\n\nCoupon rules.\n\n" + f"Changed in {WORKFLOW_ID}.\n")
        self.assert_run(ignored.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID), 1,
                        codes={"history_reference_missing"})
        untracked_ignored = Workspace(self, ignore_plans=True)
        untracked_ignored.declare(update)
        baseline = untracked_ignored.capture("B0")
        untracked_ignored.touch(SRC_A)
        untracked_ignored.write(DOCS[COUPON], "# Coupon\n\nCoupon rules.\n\n" + f"Changed in {WORKFLOW_ID}.\n")
        self.assert_run(untracked_ignored.run("complete", baseline=baseline,
                                              workflow_id=WORKFLOW_ID), 0)
        untracked_ignored.write(DOCS[COUPON], "# Coupon\n\nCoupon rules.\n\n" + LINK_REF + "\n")
        self.assert_run(untracked_ignored.run("complete", baseline=baseline,
                                              workflow_id=WORKFLOW_ID), 1,
                        codes={"history_reference_missing"})

    def test_vp008_aggregate_across_dispatches(self) -> None:
        """VP-008 (REQ-008, SC-11): complete judges the aggregate since B0; result judges one dispatch since B1."""

        def scenario(remediation_path: str) -> tuple[Run, Run, Run]:
            ws = Workspace(self)
            ws.declare(declaration([Target(COUPON, "update")]))
            b0 = ws.capture("B0")
            ws.touch(SRC_A)
            ws.edit_doc(COUPON)
            dispatch_one = ws.run("result", baseline=b0)
            b1 = ws.capture("B1")
            ws.touch(remediation_path)
            return (dispatch_one, ws.run("result", baseline=b1),
                    ws.run("complete", baseline=b0, workflow_id=WORKFLOW_ID))

        with self.subTest(case="remediation edits an undeclared capability"):
            dispatch_one, remediation, aggregate = scenario(SRC_B)
            self.assert_run(dispatch_one, 0)
            self.assert_run(remediation, 1, pairs={("capability_undeclared", ORDER)})
            self.assert_run(aggregate, 1, pairs={("capability_undeclared", ORDER)})
        with self.subTest(case="remediation edits only the declared capability"):
            dispatch_one, remediation, aggregate = scenario(SRC_A)
            self.assert_run(dispatch_one, 0)
            self.assert_run(remediation, 0)
            self.assert_run(aggregate, 0)

    def test_vp010_staleness_report(self) -> None:
        """VP-010 (REQ-012, SC-9): stale lists docs older than their sources and always exits 0."""
        coupon_entry = {"capability": COUPON, "doc": DOCS[COUPON], "reason": "source_newer"}

        def entries(run: Run) -> list[dict]:
            return [{key: item.get(key) for key in ("capability", "doc", "reason", "commit")}
                    for item in run.data["stale"]]

        with self.subTest(case="SC-9 source commit newer than the doc"):
            ws = Workspace(self)
            ws.touch(SRC_A)
            second = ws.commit("change a")
            run = ws.run("stale")
            self.assert_run(run, 0)
            self.assertEqual(entries(run), [{**coupon_entry, "commit": second}], run.describe())
            with self.subTest(case="a later doc commit clears it"):
                ws.edit_doc(COUPON)
                ws.commit("update doc")
                run = ws.run("stale")
                self.assert_run(run, 0)
                self.assertEqual(entries(run), [], run.describe())
        with self.subTest(case="SC-9 state with --capability shop.order"):
            ws = Workspace(self)
            ws.touch(SRC_A)
            ws.commit("change a")
            run = ws.run("stale", capabilities=[ORDER])
            self.assert_run(run, 0)
            self.assertEqual(entries(run), [], run.describe())
        with self.subTest(case="doc never committed"):
            ws = Workspace(self, commit_order_doc=False)
            run = ws.run("stale")
            self.assert_run(run, 0)
            self.assertEqual({(item["capability"], item["reason"]) for item in entries(run)},
                             {(ORDER, "doc_not_committed")}, run.describe())
        with self.subTest(case="not a Git repository"):
            ws = Workspace(self, git_repo=False)
            run = ws.run("stale")
            self.assert_run(run, 0, outcome="unavailable", allow_findings=True, codes={"git_unavailable"})
            self.assertEqual(run.data["stale"], [], run.describe())
        with self.subTest(case="CR-004 --capability that is not an index row"):
            ws = Workspace(self)
            run = ws.run("stale", capabilities=["shop.typo"])
            self.assert_run(run, 0, outcome="passed", allow_findings=True, pairs={("unknown_capability", "shop.typo")})
            self.assertEqual(run.data["stale"], [], run.describe())
        with self.subTest(case="CR-004 malformed index (no table)"):
            ws = Workspace(self)
            ws.write(INDEX, "# Domain index\n\nNo table here.\n")
            run = ws.run("stale")
            self.assert_run(run, 0, outcome="unavailable", allow_findings=True, codes={"index_malformed"})

    def test_vp011_missing_evidence_is_not_a_pass_and_the_script_is_read_only(self) -> None:
        """VP-011 (REQ-001, REQ-005, REQ-007): unusable evidence exits 2, an enabled project needs a declaration,
        and no mode changes the workspace or Git."""
        rationale_a = declaration(rationales=[Rationale(COUPON, "no_behavior_change")])

        def with_baseline(ws: Workspace, mode: str, baseline: str) -> Run:
            extra = {"workflow_id": WORKFLOW_ID} if mode == "complete" else {}
            return ws.run(mode, baseline=baseline, **extra)

        unusable = {
            "baseline path does not exist": None,
            "baseline is not a JSON object": "[]",
            "baseline without head": json.dumps({"hashes": {}}),
            "head Git cannot resolve": json.dumps({"head": "0" * 40, "hashes": {}}),
        }
        for mode in ("result", "complete"):
            for label, content in unusable.items():
                with self.subTest(mode=mode, case=label):
                    ws = Workspace(self)
                    ws.declare(rationale_a)
                    if content is not None:
                        ws.write(".baselines/bad.json", content)
                    run = with_baseline(ws, mode, ".baselines/bad.json")
                    self.assert_run(run, 2)
                    self.assertTrue(run.pairs(), run.describe())
                    self.assertLessEqual({code for code, _ in run.pairs()}, ERROR_CODES, run.describe())

        for label, form in (("relative", lambda path: "../" + path.name), ("absolute", lambda path: str(path))):
            with self.subTest(case=f"implementation plan outside the root ({label})"):
                ws = Workspace(self)
                ws.declare(rationale_a)
                baseline = ws.capture("B0")
                outside = ws.outside / "outside-plan.md"
                outside.write_bytes(plan_text(rationale_a).encode("utf-8"))
                self.assert_run(ws.run("result", plan=form(outside), baseline=baseline), 2)
            with self.subTest(case=f"baseline outside the root ({label})"):
                ws = Workspace(self)
                ws.declare(rationale_a)
                good = ws.capture("B0")
                outside = ws.outside / "outside-baseline.json"
                outside.write_bytes((ws.root / good).read_bytes())
                self.assert_run(ws.run("result", baseline=form(outside)), 2)

        with self.subTest(case="a file dirty before the baseline and unchanged since is not in the delta"):
            ws = Workspace(self)
            ws.declare(rationale_a)
            ws.touch(SRC_B)
            baseline = ws.capture("B0")
            ws.touch(SRC_A)
            self.assert_run(ws.run("result", baseline=baseline), 0)
        with self.subTest(case="in-flight opt-in: enabled project, plan without a declaration"):
            ws = Workspace(self)
            baseline = ws.capture("B0")
            self.assert_run(ws.run("result", baseline=baseline), 1, codes={"declaration_missing"})

        with self.subTest(case="CR-001 an mtime bump on a committed unchanged file leaves .git/index untouched"):
            def outcomes(ws: Workspace, baseline: str) -> list[tuple]:
                results = (ws.run("result", baseline=baseline),
                           ws.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID))
                for run in results:
                    self.assert_run(run, 0)
                return [(run.returncode, run.data["outcome"], run.pairs()) for run in results]

            clean = Workspace(self)
            clean.declare(rationale_a)
            clean.commit("plan")
            expected = outcomes(clean, clean.capture("B0"))

            ws = Workspace(self)
            ws.declare(rationale_a)
            ws.commit("plan")
            baseline = ws.capture("B0")
            bumped = ws.root / SRC_B
            stamp = bumped.stat().st_mtime + 3600
            os.utime(bumped, (stamp, stamp))
            index = ws.root / ".git" / "index"
            for mode in ("result", "complete"):
                before = index.read_bytes()
                run = ws.run(mode, baseline=baseline, **({"workflow_id": WORKFLOW_ID} if mode == "complete" else {}))
                self.assert_run(run, 0)
                self.assertEqual(index.read_bytes(), before, f"{mode} rewrote .git/index\n" + run.describe())
            os.utime(bumped, (stamp + 3600, stamp + 3600))
            self.assertEqual(outcomes(ws, baseline), expected)

        with self.subTest(case="CR-003 an untracked nested Git repository is not an unreadable input"):
            ws = Workspace(self)
            ws.declare(rationale_a)
            baseline = ws.capture("B0")
            nested = ws.root / "vendor_repo"
            nested.mkdir()
            git(nested, "init", "-q")
            (nested / "lib.txt").write_bytes(b"nested\n")
            git(nested, "add", "-A")
            git(nested, "commit", "-q", "-m", "nested")
            self.assertTrue((nested / ".git").is_dir())
            self.assert_run(ws.run("result", baseline=baseline), 0, outcome="passed", pairs=set())
            self.assert_run(ws.run("result", baseline=".baselines/does-not-exist.json"), 2)

        with self.subTest(case="no mode changes the workspace, Git state or the script's directory"):
            ws = Workspace(self)
            ws.declare(declaration([Target(COUPON, "update")], [Rationale(ORDER, "no_behavior_change")]))
            baseline = ws.capture("B0")
            ws.touch(SRC_A)
            ws.edit_doc(COUPON)
            # Other suites legitimately import the checker before this test.
            # Use exact source bytes in a cold, private scripts directory so
            # existing bytecode cannot make this read-only assertion order-dependent.
            scripts = ws.outside / "checker-scripts"
            shutil.copytree(SCRIPT.parent, scripts, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
            isolated = scripts / SCRIPT.name
            self.assertEqual(isolated.read_bytes(), SCRIPT.read_bytes())

            def script_snapshot():
                return {path.relative_to(scripts).as_posix():
                        sha256(path.read_bytes()) if path.is_file() else None
                        for path in scripts.rglob("*")}

            scripts_before = script_snapshot()
            self.assertFalse((scripts / "__pycache__").exists())
            runs = (
                lambda: ws.run("plan", planned=[SRC_A, DOCS[COUPON]], script=isolated),
                lambda: ws.run("result", baseline=baseline, script=isolated),
                lambda: ws.run("complete", baseline=baseline, workflow_id=WORKFLOW_ID, script=isolated),
                lambda: ws.run("stale", script=isolated),
            )
            for run_mode in runs:
                before = ws.snapshot()
                run = run_mode()
                self.assertIsNotNone(run.data, run.describe())
                self.assertEqual(ws.snapshot(), before, run.describe())
                self.assertEqual(script_snapshot(), scripts_before,
                                 "a run changed files or created bytecode beside the script")
            self.assertFalse((scripts / "__pycache__").exists())


class KnowledgeV2StatusTests(unittest.TestCase):
    """Batch A: exercise only the explicit preview; active v1 is unchanged."""

    CONFIG = ".agents/project-knowledge.json"
    SNAPSHOT = ".evidence/policy.json"

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name: str, value: str | bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value.encode("utf-8") if isinstance(value, str) else value)
        return path

    def run_cli(self, *args: str, code: int = 0) -> dict:
        command = [sys.executable, str(SCRIPT), *args, "--root", str(self.root)]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, code, f"{command}\n{result.stdout}\n{result.stderr}")
        self.assertFalse(result.stderr, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["outcome"], DEFAULT_OUTCOME[code] if code else "passed",
                         result.stdout)
        return data

    def status(self, *args: str, code: int = 0) -> dict:
        return self.run_cli("status", "--contract", "v2", *args, code=code)

    def pin(self) -> dict:
        snapshot = self.status()["policy_snapshot"]
        self.write(self.SNAPSHOT, json.dumps(snapshot))
        return snapshot

    def test_default_auto_missing_registry_is_read_only(self) -> None:
        before = list(self.root.rglob("*"))
        result = self.status()
        self.assertEqual(result["policy_mode"], "auto")
        self.assertEqual(result["policy_origin"], "v2_default")
        self.assertIs(result["enabled"], True)
        self.assertEqual(result["registry_status"], "missing")
        self.assertIsNone(result["registry_digest"])
        self.assertEqual(result["initialization_required"], "conditional")
        self.assertEqual(result["policy_snapshot"]["initial_registry_status"], "missing")
        self.assertEqual(result["findings"], [])
        self.assertEqual(list(self.root.rglob("*")), before)

    def test_explicit_modes_and_disabled_skips_registry(self) -> None:
        self.write(INDEX, "not a registry")
        self.write(self.CONFIG, '{"mode":"disabled"}')
        result = self.status()
        self.assertIs(result["enabled"], False)
        self.assertEqual(result["policy_origin"], "project_config")
        self.assertEqual(result["registry_status"], "not_inspected")
        self.assertIsNone(result["registry_digest"])
        self.write(self.CONFIG, '{"mode":"opt_in"}')
        result = self.status(code=1)
        self.assertIs(result["enabled"], True)
        self.assertEqual(result["registry_status"], "invalid")
        self.assertIsNone(result["policy_snapshot"])
        (self.root / INDEX).unlink()
        result = self.status()
        self.assertIs(result["enabled"], False)
        self.assertEqual(result["initialization_required"], "explicit_approval")
        self.write(INDEX, INDEX_HEAD)
        result = self.status()
        self.assertIs(result["enabled"], True)
        self.assertEqual(result["registry_status"], "ready")

    def test_invalid_policy_never_falls_back(self) -> None:
        for value in ("{", '{"mode":"required"}', '{"mode":"auto","mode":"disabled"}',
                      '{"mode":"auto","extra":true}', '{"mode":null}', '{"mode":[]}',
                      '[]', '{}', '{"mode":NaN}', b"\xff"):
            with self.subTest(value=value):
                self.write(self.CONFIG, value)
                result = self.status(code=1)
                self.assertIsNone(result["enabled"])
                self.assertEqual(result["findings"][0]["code"], "policy_malformed")
                self.assertIsNone(result["policy_snapshot"])

    def test_ready_registry_hashes_raw_bytes_and_does_not_require_docs(self) -> None:
        raw = (INDEX_HEAD + ROW_A).replace("\n", "\r\n").encode("utf-8")
        self.write(INDEX, raw)
        self.write(self.CONFIG, '{"mode":"auto"}')
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        result = self.status()
        self.assertEqual(result["registry_status"], "ready")
        self.assertEqual(result["registry_digest"], sha256(raw))
        self.assertEqual(result["policy_snapshot"]["initial_registry_digest"], sha256(raw))
        self.assertEqual(result["initialization_required"], "not_needed")
        self.assertEqual({p.relative_to(self.root): p.read_bytes()
                          for p in self.root.rglob("*") if p.is_file()}, before)

    def test_invalid_registry_is_not_disabled(self) -> None:
        for value in ("# no table", INDEX_HEAD + ROW_A + ROW_A, b"\xff"):
            with self.subTest(value=value):
                self.write(INDEX, value)
                result = self.status(code=1)
                self.assertIs(result["enabled"], True)
                self.assertEqual(result["registry_status"], "invalid")
                self.assertEqual(result["findings"][0]["code"], "index_malformed")

    def test_unsafe_paths_and_wrong_file_types(self) -> None:
        config = self.root / self.CONFIG
        config.parent.mkdir()
        config.mkdir()
        self.status(code=2)
        config.rmdir()
        self.write(".agents/domain", "not a directory")
        self.status(code=2)
        (self.root / ".agents/domain").unlink()
        index = self.root / INDEX
        index.parent.mkdir(parents=True)
        index.mkdir()
        self.status(code=2)

    def test_symlink_paths_rejected_if_supported(self) -> None:
        destination = self.write("elsewhere.json", '{"mode":"auto"}')
        config = self.root / self.CONFIG
        config.parent.mkdir()
        try:
            config.symlink_to(destination)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this host")
        self.status(code=2)
        config.unlink()
        real_dir = self.root / "real-domain"
        real_dir.mkdir()
        (real_dir / "index.md").write_text(INDEX_HEAD, encoding="utf-8")
        (self.root / ".agents/domain").symlink_to(real_dir, target_is_directory=True)
        self.status(code=2)

    def test_pin_mode_drift_and_missing_to_ready(self) -> None:
        snapshot = self.pin()
        self.write(self.CONFIG, '{"mode":"disabled"}')
        self.write(INDEX, INDEX_HEAD)
        result = self.status("--policy-snapshot", self.SNAPSHOT)
        self.assertEqual(result["policy_snapshot"], snapshot)
        self.assertIs(result["enabled"], True)
        self.assertIs(result["policy_drift"], True)
        self.assertEqual(result["registry_status"], "ready")
        self.write(self.CONFIG, '{ "mode" : "auto" }\n')
        result = self.status("--policy-snapshot", self.SNAPSHOT)
        self.assertIs(result["policy_drift"], False)

    def test_pinned_ready_registry_cannot_disappear(self) -> None:
        path = self.write(INDEX, INDEX_HEAD)
        self.pin()
        path.unlink()
        result = self.status("--policy-snapshot", self.SNAPSHOT, code=1)
        self.assertIs(result["enabled"], True)
        self.assertEqual(result["registry_status"], "missing")
        self.assertEqual(result["findings"][0]["code"], "registry_removed")

    def test_opt_in_pinned_missing_never_implicitly_activates(self) -> None:
        self.write(self.CONFIG, '{"mode":"opt_in"}')
        snapshot = self.pin()
        self.write(INDEX, INDEX_HEAD)
        result = self.status("--policy-snapshot", self.SNAPSHOT)
        self.assertIs(result["enabled"], False)
        self.assertEqual(result["registry_status"], "ready")
        self.assertEqual(result["policy_snapshot"], snapshot)

    def test_snapshot_shape_and_consistency(self) -> None:
        snapshot = self.pin()
        invalid = [[], {}, {**snapshot, "contract": "v1"},
                   {**snapshot, "policy_mode": "disabled"}, {**snapshot, "policy_origin": "unknown"},
                   {**snapshot, "initial_registry_status": "ready"},
                   {**snapshot, "initial_registry_digest": "a" * 64},
                   {**snapshot, "unknown": True}, {**snapshot, "policy_mode": []}]
        for value in invalid:
            with self.subTest(value=value):
                self.write(self.SNAPSHOT, json.dumps(value))
                result = self.status("--policy-snapshot", self.SNAPSHOT, code=1)
                self.assertEqual(result["findings"][0]["code"], "policy_snapshot_invalid")
        self.write(self.SNAPSHOT, '{"contract":"v2","contract":"v1"}')
        self.status("--policy-snapshot", self.SNAPSHOT, code=1)
        (self.root / self.SNAPSHOT).unlink()
        self.status("--policy-snapshot", self.SNAPSHOT, code=1)
        self.status("--policy-snapshot", "../outside.json", code=2)

    def test_status_requires_explicit_contract(self) -> None:
        self.run_cli("status", code=2)
        self.run_cli("status", "--contract", "v1", code=2)

    def test_v1_modes_ignore_v2_configuration(self) -> None:
        self.write(self.CONFIG, '{"mode":"auto"}')
        for mode in ("plan", "result", "complete", "stale"):
            with self.subTest(mode=mode):
                command = [sys.executable, str(SCRIPT), mode, "--root", str(self.root)]
                result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual(json.loads(result.stdout)["outcome"], "not_enabled")
        self.write(self.CONFIG, '{"mode":"disabled"}')
        self.write(INDEX, INDEX_HEAD + ROW_A)
        self.write(PLAN, plan_text(declaration(rationales=[Rationale(COUPON, "no_behavior_change")])))
        result = self.run_cli("plan", "--implementation-plan", PLAN, "--planned-path", SRC_A)
        self.assertIs(result["enabled"], True)



class KnowledgeV2ProspectiveTests(unittest.TestCase):
    """Batch B: prospective planning is read-only and never a v1 approval gate."""

    setUp = KnowledgeV2StatusTests.setUp
    write = KnowledgeV2StatusTests.write

    def preview(self, body: str, paths: list[str], *extra: str, code: int = 0) -> dict:
        self.write(PLAN, plan_text(fence(body)))
        command = [sys.executable, str(SCRIPT), "prospective", "--root", str(self.root),
                   "--contract", "v2", "--implementation-plan", PLAN, *extra]
        for path in paths:
            command.extend(("--planned-path", path))
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, code, f"{result.stdout}\n{result.stderr}")
        self.assertFalse(result.stderr, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})
        return data

    def target(self, cap=REFUND, operation="create", kind="new_capability") -> str:
        return (f"  - capability: {cap}\n    doc: {DOCS[cap]}\n    operation: {operation}\n"
                f"    capture_class: {kind}\n    tasks: [TASK-001]\n")

    def change(self, cap=REFUND, operation="register", sources="src/refund/**") -> str:
        return (f"  - capability: {cap}\n    doc: {DOCS[cap]}\n    operation: {operation}\n"
                f"    sources: [{sources}]\n    tasks: [TASK-001]\n")

    def rationale(self, cap, code, kind, paths) -> str:
        return (f"  - capability: {cap}\n    code: {code}\n    capture_class: {kind}\n"
                f"    paths: [{', '.join(paths)}]\n    note: Verified task-local evidence.\n")

    def body(self, *, bootstrap=False, targets="", changes="", rationales="") -> str:
        return (f"knowledge_bootstrap: {str(bootstrap).lower()}\n"
                + ("knowledge_targets:\n" + targets if targets else "knowledge_targets: []\n")
                + ("knowledge_registry_changes:\n" + changes if changes else "")
                + ("no_knowledge_rationale:\n" + rationales if rationales else ""))

    def codes(self, data: dict) -> set[str]:
        return {item["code"] for item in data["findings"]}

    def test_new_feature_bootstrap_and_unmapped_path_bypass(self) -> None:
        source = "src/refund/new.py"
        paths = [INDEX, DOCS[REFUND], source]
        body = self.body(bootstrap=True, targets=self.target(), changes=self.change())
        data = self.preview(body, paths)
        self.assertEqual(data["outcome"], "passed")
        self.assertEqual(data["baseline_registry"], {})
        self.assertEqual(data["prospective_registry"][REFUND]["sources"], ["src/refund/**"])
        self.assertFalse((self.root / INDEX).exists())
        self.assertIn("path_unmapped_uncovered", self.codes(self.preview(body, paths + [SRC_MISC], code=1)))
        body = self.body(bootstrap=True, targets=self.target(), changes=self.change(),
                         rationales=self.rationale("unmapped", "no_capability", "non_capability", [SRC_MISC]))
        self.assertEqual(self.preview(body, paths + [SRC_MISC])["outcome"], "passed")

    def test_no_capture_and_scoped_legacy_deferral(self) -> None:
        for kind, code in (("mechanical", "no_capability"), ("legacy", "legacy_deferred")):
            with self.subTest(kind=kind):
                body = self.body(rationales=self.rationale("unmapped", code, kind, [SRC_MISC]))
                result = self.preview(body, [SRC_MISC])
                self.assertEqual(result["outcome"], "enabled_no_capture_required")
                self.assertFalse((self.root / INDEX).exists())
                self.assertIn("path_unmapped_uncovered", self.codes(self.preview(body, [SRC_MISC, SRC_A], code=1)))
        body = self.body(rationales=self.rationale("unmapped", "legacy_deferred", "new_behavior", [SRC_MISC]))
        self.assertIn("declaration_malformed", self.codes(self.preview(body, [SRC_MISC], code=1)))

    def test_bootstrap_requires_index_and_real_capture(self) -> None:
        body = self.body(targets=self.target(), changes=self.change())
        paths = [INDEX, DOCS[REFUND], "src/refund/x.py"]
        self.assertIn("bootstrap_mismatch", self.codes(self.preview(body, paths, code=1)))
        body = self.body(bootstrap=True, targets=self.target(), changes=self.change())
        self.assertIn("index_scope_mismatch", self.codes(self.preview(body, paths[1:], code=1)))
        body = self.body(bootstrap=True, rationales=self.rationale("unmapped", "no_capability", "mechanical", [SRC_MISC]))
        self.assertIn("bootstrap_mismatch", self.codes(self.preview(body, [INDEX, SRC_MISC], code=1)))

    def test_extend_existing_mapping_and_overlap(self) -> None:
        self.write(INDEX, INDEX_HEAD + ROW_A + ROW_B)
        self.write(DOCS[COUPON], "# Coupon")
        body = self.body(targets=self.target(COUPON, "update", "new_behavior"),
                         changes=self.change(COUPON, "extend_sources", "src/order/**"))
        paths = [INDEX, DOCS[COUPON], SRC_B]
        data = self.preview(body, paths, code=1)
        self.assertIn(("capability_uncovered", ORDER), {(x["code"], x["capability"]) for x in data["findings"]})
        body += "no_knowledge_rationale:\n" + self.rationale(ORDER, "no_behavior_change", "mechanical", [SRC_B])
        result = self.preview(body, paths)
        self.assertEqual(result["prospective_registry"][COUPON]["sources"], ["src/coupon/**", "src/order/**"])

    def test_register_existing_doc_without_forced_edit(self) -> None:
        self.write(DOCS[REFUND], "# Verified existing doc")
        body = self.body(bootstrap=True, changes=self.change(),
                         rationales=self.rationale(REFUND, "docs_still_accurate", "legacy", ["src/refund/x.py"]))
        self.assertEqual(self.preview(body, [INDEX, "src/refund/x.py"])["outcome"], "passed")
        self.assertIn("doc_capability_undeclared", self.codes(self.preview(body, [INDEX, "src/refund/x.py", DOCS[REFUND]], code=1)))
        body = self.body(bootstrap=True, changes=self.change(),
                         rationales=self.rationale(REFUND, "docs_still_accurate", "legacy", []))
        self.assertEqual(self.preview(body, [INDEX])["outcome"], "passed")
        self.assertIn("capability_uncovered", self.codes(self.preview(body, [INDEX, "src/refund/x.py"], code=1)))
        self.assertIn("rationale_path_mismatch", self.codes(self.preview(body, [INDEX, SRC_MISC], code=1)))

    def test_complete_incomplete_row_and_reject_replacement(self) -> None:
        self.write(INDEX, INDEX_HEAD + f"| {REFUND} | | src/refund/** |\n")
        body = self.body(targets=self.target(REFUND, "create", "legacy"), changes=self.change())
        paths = [INDEX, DOCS[REFUND], "src/refund/x.py"]
        self.assertEqual(self.preview(body, paths)["outcome"], "passed")
        bad = body.replace("src/refund/**", "src/other/**")
        self.assertIn("registry_operation_invalid", self.codes(self.preview(bad, paths, code=1)))
        self.write(INDEX, INDEX_HEAD + ROW_REFUND)
        self.assertIn("registry_operation_invalid", self.codes(self.preview(body, paths, code=1)))
        self.write(INDEX, INDEX_HEAD + f"| {REFUND} | | src/refund/**, src/old/** |\n")
        body = self.body(targets=self.target(REFUND, "create", "legacy"),
                         changes=self.change(sources="src/refund/**, src/old/**"))
        self.assertEqual(self.preview(body, paths)["outcome"], "passed")

    def test_exact_rationale_scope_and_classification(self) -> None:
        self.write(INDEX, INDEX_HEAD + ROW_A)
        for cap, code, kind, scoped in (
            (COUPON, "no_behavior_change", "new_behavior", [SRC_A]),
            ("unmapped", "no_capability", "mechanical", [SRC_A]),
            (COUPON, "no_behavior_change", "mechanical", [SRC_B]),
            ("unmapped", "no_capability", "mechanical", ["src/misc/**"]),
        ):
            with self.subTest(cap=cap, code=code, scoped=scoped):
                body = self.body(rationales=self.rationale(cap, code, kind, scoped))
                self.assertEqual(self.preview(body, [SRC_A, SRC_MISC], code=1)["outcome"], "failed")

    def test_missing_doc_and_unplanned_mapping_rejected(self) -> None:
        body = self.body(bootstrap=True, changes=self.change(),
                         rationales=self.rationale(REFUND, "docs_still_accurate", "legacy", ["src/refund/x.py"]))
        self.assertIn("rationale_doc_missing", self.codes(self.preview(body, [INDEX, "src/refund/x.py"], code=1)))
        body = self.body(bootstrap=True, targets=self.target(),
                         changes=self.change(sources="src/refund/**, src/unrelated/**"))
        self.assertIn("mapping_without_planned_source", self.codes(self.preview(body, [INDEX, DOCS[REFUND], "src/refund/x.py"], code=1)))

    def test_policy_disabled_and_explicit_opt_in(self) -> None:
        body = self.body(bootstrap=True, targets=self.target(), changes=self.change())
        paths = [INDEX, DOCS[REFUND], "src/refund/x.py"]
        self.write(KnowledgeV2StatusTests.CONFIG, '{"mode":"disabled"}')
        self.assertEqual(self.preview(body, paths)["outcome"], "not_enabled")
        self.write(KnowledgeV2StatusTests.CONFIG, '{"mode":"opt_in"}')
        self.assertEqual(self.preview(body, paths)["outcome"], "not_enabled")
        data = self.preview(body, paths, "--propose-opt-in-bootstrap")
        self.assertTrue(data["opt_in_approval_required"])
        self.assertFalse(data["enabled"])
        self.assertEqual(data["outcome"], "passed")

    def test_duplicate_and_unsafe_declaration(self) -> None:
        body = self.body(bootstrap=True, targets=self.target(), changes=self.change())
        paths = [INDEX, DOCS[REFUND], "src/refund/x.py"]
        for bad in (body + "knowledge_targets: []\n",
                    body.replace("tasks: [TASK-001]", "tasks: [TASK-001, TASK-001]"),
                    body.replace("sources: [src/refund/**]", "sources: [src/refund/**, src/refund/]"),
                    body.replace("sources: [src/refund/**]", 'sources: ["src/refund/a|b/**"]'),
                    body.replace("sources: [src/refund/**]", 'sources: ["src/refund/a,b/**"]')):
            with self.subTest(bad=bad):
                self.assertEqual(self.preview(bad, paths, code=1)["outcome"], "failed")
        bad = body.replace(DOCS[REFUND], ".agents/domain/../../outside.md")
        self.preview(bad, paths, code=2)



class KnowledgeV2EnforcementTests(unittest.TestCase):
    """Real Git/CLI rehearsals; no live workflow authority is inferred."""

    def setUp(self) -> None:
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        self.policy = ".baselines/policy.json"
        self.intent = ".baselines/intent.json"
        self.review = ".baselines/review.json"
        self.source = "src/refund/new.py"
        self.doc = DOCS[REFUND]
        self.paths = [INDEX, self.doc, self.source]
        self.body = ("knowledge_bootstrap: true\nknowledge_targets:\n"
                     f"  - capability: {REFUND}\n    doc: {self.doc}\n"
                     "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
                     "knowledge_registry_changes:\n"
                     f"  - capability: {REFUND}\n    doc: {self.doc}\n"
                     "    operation: register\n    sources: [src/refund/**]\n    tasks: [TASK-001]\n")
        self.ws.declare(fence(self.body))
        self.save(self.policy, self.cli("status", "--contract", "v2")["policy_snapshot"])
        self.baseline = self.ws.capture_v2("aggregate")

    def save(self, path: str, obj: object) -> str:
        self.ws.write(path, json.dumps(obj, sort_keys=True))
        return self.digest(path)

    def digest(self, path: str) -> str:
        return sha256((self.root / path).read_bytes())

    def cli(self, *args: str, code: int = 0) -> dict:
        command = [sys.executable, str(SCRIPT), *args, "--root", str(self.root)]
        completed = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, code, f"{command}\n{completed.stdout}\n{completed.stderr}")
        self.assertFalse(completed.stderr, completed.stderr)
        return json.loads(completed.stdout)

    def bind(self, *extra: str, code: int = 0, paths=None) -> dict:
        args = ["intent", "--contract", "v2", "--workflow-id", WORKFLOW_ID,
                "--implementation-plan", PLAN, "--approved-plan-sha256", self.digest(PLAN),
                "--approval-ref", "approval-1", "--baseline", self.baseline,
                "--baseline-sha256", self.digest(self.baseline), "--policy-snapshot", self.policy,
                "--policy-snapshot-sha256", self.digest(self.policy), "--control-path", PLAN]
        for path in self.paths if paths is None else paths:
            args.extend(("--planned-path", path))
        return self.cli(*args, *extra, code=code)

    def pin(self, *extra: str, paths=None) -> dict:
        result = self.bind(*extra, paths=paths)
        if "--previous-intent" in extra:
            self.intent = self.intent.removesuffix(".json") + "-revision.json"
        self.intent_digest = self.save(self.intent, result["knowledge_intent"])
        return result["knowledge_intent"]

    def reconcile(self, phase: str, *extra: str, code: int = 0) -> dict:
        return self.cli("reconcile", "--contract", "v2", "--phase", phase,
                        "--workflow-id", WORKFLOW_ID, "--intent", self.intent,
                        "--intent-sha256", self.intent_digest, "--control-path", PLAN,
                        *extra, code=code)

    def result(self, baseline=None, *extra: str, code: int = 0) -> dict:
        baseline = baseline or self.baseline
        return self.reconcile("result", "--dispatch-baseline", baseline,
                              "--dispatch-baseline-sha256", self.digest(baseline), *extra, code=code)

    def write_feature(self) -> None:
        self.ws.write(self.source, "new behavior\n")
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND)
        self.ws.write(self.doc, "# Refund\n\n" + LINK_REF)

    def accept_review(self) -> str:
        result = self.reconcile("review")
        return self.save(self.review, result)

    def codes(self, data: dict) -> set[str]:
        return {item["code"] for item in data["findings"]}

    def test_bound_reconciliation_skips_only_live_policy_not_required_registry(self) -> None:
        import argparse
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import check_knowledge_targets as targets
        finally:
            sys.path.pop(0)
        self.pin()
        self.write_feature()
        args = argparse.Namespace(workflow_id=WORKFLOW_ID, intent=self.intent,
            intent_sha256=self.intent_digest, phase="review", control_path=[PLAN],
            dispatch_baseline=None, dispatch_baseline_sha256=None, allow_pending=False,
            dispatch_id=None, previous_result=None, previous_result_sha256=None,
            review_receipt=None, review_receipt_sha256=None)
        with patch.object(targets, "resolve_knowledge_policy",
                          side_effect=AssertionError("optional policy lookup")) as live_policy:
            output = {"outcome": "passed", "findings": []}
            targets.reconcile_intent(self.root, args, output, observe_policy_drift=False)
            self.assertEqual(output["outcome"], "passed")
            self.assertIsNone(output["policy_drift"])
            live_policy.assert_not_called()
            with patch.object(targets, "current_registry",
                              side_effect=targets.CheckError("index_malformed", "required registry unavailable")) as registry:
                with self.assertRaisesRegex(targets.CheckError, "required registry unavailable"):
                    targets.reconcile_intent(self.root, args, {"outcome": "passed", "findings": []},
                                             observe_policy_drift=False)
                registry.assert_called_once()
            self.ws.touch(SRC_MISC)
            output = {"outcome": "passed", "findings": []}
            targets.reconcile_intent(self.root, args, output, observe_policy_drift=False)
            self.assertIn("actual_path_unapproved", self.codes(output))
            live_policy.assert_not_called()
        # Standalone inspection retains its real drift diagnostic.
        with patch.object(targets, "resolve_knowledge_policy",
                          side_effect=targets.CheckError("policy_malformed", "live policy invalid")):
            with self.assertRaisesRegex(targets.CheckError, "live policy invalid"):
                targets.reconcile_intent(self.root, args, {"outcome": "passed", "findings": []})

    def test_standalone_staging_reader_and_reconcile_hold_without_runtime_import(self) -> None:
        import argparse
        from unittest.mock import patch
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import check_knowledge_targets as targets
        finally:
            sys.path.pop(0)
        legacy = {"writer_dispatch_id": "impl-1", "before_writer_dispatch_ids": ["pre-1"]}
        logical = {"contract": targets.UNIT_SCHEDULE_CONTRACT, "writer_unit_id": "TASK-001",
                   "allowed_before_writer_units": [],
                   "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"],
                   "must_reconcile_by": "IMPLEMENTATION_EXIT"}
        # Prohibit the runtime import explicitly, even when a broader test
        # runner has already inserted scripts/ into sys.path.
        with patch.dict(sys.modules, {"knowledge_staging_schedule": None}):
            with patch.object(targets, "evidence_bytes", return_value=json.dumps(legacy).encode()):
                self.assertEqual(targets.read_staging_schedule(self.root, "schedule.json"), legacy)
                self.assertEqual(targets.read_staging_schedule(self.root, "schedule.json",
                                                               planning_only=True), legacy)
            with patch.object(targets, "evidence_bytes", return_value=json.dumps(logical).encode()):
                with self.assertRaises(targets.CheckError) as caught:
                    targets.read_staging_schedule(self.root, "schedule.json")
                self.assertEqual(caught.exception.code, "unit_staging_not_enabled")
            for pinned, effective in ((logical, logical), (logical, legacy), (None, logical)):
                with self.subTest(pinned=pinned, effective=effective):
                    args = argparse.Namespace(workflow_id=WORKFLOW_ID,
                                              loaded_intent={"staging_schedule": pinned},
                                              verified_schedule=(effective, None))
                    output = {}
                    with self.assertRaises(targets.CheckError) as caught:
                        targets.reconcile_intent(self.root, args, output)
                    self.assertEqual(caught.exception.code, "unit_staging_not_enabled")
                    self.assertEqual(output, {})

    def test_approved_bootstrap_result_review_completion(self) -> None:
        self.pin()
        self.write_feature()
        self.assertEqual(self.result()["outcome"], "passed")
        digest = self.accept_review()
        self.assertEqual(self.reconcile("complete", "--review-receipt", self.review,
                                        "--review-receipt-sha256", digest)["outcome"], "passed")
        self.ws.touch(self.source)
        self.assertIn("review_snapshot_mismatch", self.codes(self.reconcile(
            "complete", "--review-receipt", self.review, "--review-receipt-sha256", digest, code=1)))

    def test_scope_drift_and_mapping_conflict(self) -> None:
        self.pin()
        self.write_feature()
        self.ws.touch(SRC_MISC)
        data = self.result(code=1)
        self.assertIn("actual_path_unapproved", self.codes(data))
        self.assertIn("actual_capability_uncovered", self.codes(data))
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND.replace("src/refund/**", "src/**"))
        self.assertIn("registry_conflict", self.codes(self.result(code=1)))

    def test_pending_is_explicit_and_never_review_ready(self) -> None:
        stage = ".baselines/staging.json"
        self.save(stage, {"writer_dispatch_id": "writer", "before_writer_dispatch_ids": ["early"]})
        self.baseline = self.ws.capture_v2("staged")
        self.pin("--staging-ref", stage)
        self.ws.write(self.source, "new behavior\n")
        self.assertEqual(self.result(None, "--allow-pending", "--dispatch-id", "early")["outcome"], "pending")
        self.assertIn("registry_operation_pending", self.codes(self.result(code=1)))
        self.assertIn("target_doc_pending", self.codes(self.reconcile("review", code=1)))
        self.write_feature()
        self.assertEqual(self.reconcile("review")["outcome"], "passed")

    def test_vp021_initial_bind_reports_pinned_registry_conflict(self) -> None:
        snapshot = (self.root / self.policy).read_bytes()
        self.ws.write(INDEX, INDEX_HEAD)
        observed = sha256((self.root / INDEX).read_bytes())
        self.baseline = self.ws.capture_v2("registry-appeared")
        output = self.bind(code=1)
        finding = next(item for item in output["findings"] if item["code"] == "registry_conflict")
        self.assertEqual((self.root / self.policy).read_bytes(), snapshot)
        self.assertFalse((self.root / self.intent).exists())
        self.assertIn("expected_registry_digest", finding)
        self.assertIsNone(finding["expected_registry_digest"])
        self.assertEqual(finding.get("observed_registry_digest"), observed)
        self.assertEqual(finding.get("policy_snapshot"), {"ref":self.policy, "sha256":sha256(snapshot)})
        self.assertEqual(finding.get("path"), INDEX)
        self.assertEqual(finding.get("recovery"), "successor_reapproval")

    def test_initial_registry_removal_and_byte_drift_require_successor(self) -> None:
        self.ws.write(INDEX, INDEX_HEAD + ROW_A)
        self.save(self.policy, self.cli("status", "--contract", "v2")["policy_snapshot"])
        original = (self.root / INDEX).read_bytes()
        snapshot = (self.root / self.policy).read_bytes()
        self.baseline = self.ws.capture_v2("pinned-registry")
        for observed in (None, original + b"\n"):
            with self.subTest(observed=observed):
                if observed is None:
                    self.ws.delete(INDEX)
                else:
                    self.ws.write(INDEX, observed.decode("utf-8"))
                # Keep original baseline: conflict must not be hidden by
                # baseline_not_current after an externally changed registry.
                output = self.bind(code=1)
                finding = output["findings"][0]
                self.assertEqual(finding["code"], "registry_conflict")
                self.assertEqual(finding["expected_registry_digest"], sha256(original))
                self.assertEqual(finding["observed_registry_digest"],
                                 None if observed is None else sha256(observed))
                self.assertEqual(finding["expected_registry_status"], "ready")
                self.assertEqual(finding["observed_registry_status"], "missing" if observed is None else "ready")
                self.assertEqual(finding["recovery"], "successor_reapproval")
                self.assertEqual((self.root / self.policy).read_bytes(), snapshot)
                self.assertNotIn("knowledge_intent", output)

    def test_preflight_and_accepted_result_rollback(self) -> None:
        stage = ".baselines/staging.json"
        self.save(stage, {"writer_dispatch_id": "writer", "before_writer_dispatch_ids": ["early"]})
        self.baseline = self.ws.capture_v2("staged")
        self.pin("--staging-ref", stage)
        self.assertEqual(self.reconcile("preflight")["outcome"], "ready")
        self.write_feature()
        previous = ".baselines/result.json"
        digest = self.save(previous, self.result())
        self.ws.delete(INDEX)
        self.ws.delete(self.doc)
        data = self.result(None, "--allow-pending", "--dispatch-id", "early", "--previous-result", previous,
                           "--previous-result-sha256", digest, code=1)
        self.assertIn("completed_obligation_rolled_back", self.codes(data))

    def test_extend_sources_intent_round_trip(self) -> None:
        self.ws.write(INDEX, INDEX_HEAD + ROW_A)
        self.save(self.policy, self.cli("status", "--contract", "v2")["policy_snapshot"])
        doc = DOCS[COUPON]
        self.ws.declare(fence("knowledge_bootstrap: false\nknowledge_targets:\n"
                              f"  - capability: {COUPON}\n    doc: {doc}\n"
                              "    operation: update\n    capture_class: new_behavior\n    tasks: [TASK-001]\n"
                              "knowledge_registry_changes:\n"
                              f"  - capability: {COUPON}\n    doc: {doc}\n"
                              "    operation: extend_sources\n    sources: [src/refund/**]\n"
                              "    tasks: [TASK-001]\n"))
        self.baseline = self.ws.capture_v2("extend")
        self.pin(paths=[INDEX, doc, self.source])
        self.ws.write(INDEX, INDEX_HEAD + ROW_A.rstrip()[:-1].rstrip() + ", src/refund/** |\n")
        self.ws.write(self.source, "new behavior\n")
        self.ws.edit_doc(COUPON)
        self.assertEqual(self.reconcile("review")["outcome"], "passed")

    def test_pending_without_staging_ref_and_bad_evidence(self) -> None:
        self.pin()
        self.result(None, "--allow-pending", code=2)
        self.reconcile("result", code=2)
        self.reconcile("complete", code=2)
        self.ws.touch(self.intent)
        self.reconcile("review", code=2)

    def test_plan_or_baseline_mutation_invalidates_receipt(self) -> None:
        self.pin()
        self.write_feature()
        self.ws.touch(PLAN)
        self.reconcile("review", code=2)
        self.ws.declare(fence(self.body))
        self.ws.touch(self.baseline)
        self.reconcile("review", code=2)

    def test_revision_preserves_obligations(self) -> None:
        self.pin()
        self.write_feature()
        old = self.intent_digest
        prior_result = ".baselines/previous-result.json"
        prior_digest = self.save(prior_result, self.result())
        self.body += ("no_knowledge_rationale:\n  - capability: unmapped\n"
                      "    code: no_capability\n    capture_class: mechanical\n"
                      f"    paths: [{SRC_MISC}]\n    note: Mechanical task.\n")
        self.ws.declare(fence(self.body))
        self.pin("--previous-intent", self.intent, "--previous-intent-sha256", old,
                 "--previous-result", prior_result, "--previous-result-sha256", prior_digest,
                 paths=self.paths + [SRC_MISC])
        self.ws.touch(SRC_MISC)
        self.assertEqual(self.reconcile("review")["outcome"], "passed")
        next_result = ".baselines/previous-result-next.json"
        next_digest = self.save(next_result, self.result())
        self.ws.declare(fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                              "no_knowledge_rationale:\n  - capability: unmapped\n"
                              "    code: no_capability\n    capture_class: mechanical\n"
                              f"    paths: [{SRC_MISC}]\n    note: Mechanical task.\n"))
        data = self.bind("--previous-intent", self.intent, "--previous-intent-sha256",
                         self.intent_digest, "--previous-result", next_result, "--previous-result-sha256", next_digest,
                         paths=self.paths + [SRC_MISC], code=1)
        self.assertIn("revision_obligation_removed", self.codes(data))

    def test_strict_delta_mode_and_hidden_index(self) -> None:
        self.pin()
        if os.name != "nt":
            target = self.root / SRC_MISC
            target.chmod(target.stat().st_mode | 0o111)
            self.assertIn("actual_path_unapproved", self.codes(self.result(code=1)))
            target.chmod(target.stat().st_mode & ~0o111)
        git(self.root, "update-index", "--assume-unchanged", SRC_MISC)
        self.ws.touch(SRC_MISC)
        self.assertIn("baseline_index_unverified", self.codes(self.reconcile("review", code=2)))
        git(self.root, "update-index", "--no-assume-unchanged", SRC_MISC)
        git(self.root, "update-index", "--skip-worktree", SRC_MISC)
        self.assertIn("baseline_index_unverified", self.codes(self.reconcile("review", code=2)))

    def test_v2_dirty_deletion_and_mode_baseline(self) -> None:
        original = (self.root / SRC_MISC).read_bytes()
        self.ws.delete(SRC_MISC)
        self.baseline = self.ws.capture_v2("deleted")
        self.pin()
        self.assertEqual(self.reconcile("preflight")["outcome"], "ready")
        (self.root / SRC_MISC).write_bytes(original)
        self.assertIn("actual_path_unapproved", self.codes(self.reconcile("preflight", code=1)))

    def test_revision_registry_transition_and_rollback(self) -> None:
        self.pin()
        self.write_feature()
        prior = ".baselines/accepted.json"
        digest = self.save(prior, self.result())
        old_intent = self.intent
        old_digest = self.intent_digest
        new_source = "src/ledger/a.py"
        self.ws.declare(fence(self.body.replace("sources: [src/refund/**]", "sources: [src/refund/**, src/ledger/**]")))
        self.pin("--previous-intent", old_intent, "--previous-intent-sha256", old_digest,
                 "--previous-result", prior, "--previous-result-sha256", digest,
                 paths=self.paths + [new_source])
        self.assertEqual(self.reconcile("preflight")["outcome"], "ready")
        self.ws.delete(INDEX)
        self.assertIn("registry_removed", self.codes(self.reconcile("preflight", code=1)))
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND.replace("src/refund/**", "src/refund/**, src/ledger/**"))
        self.ws.write(new_source, "new ledger behavior\n")
        self.assertEqual(self.result()["outcome"], "passed")
        self.ws.delete(self.doc)
        self.assertIn("completed_obligation_rolled_back", self.codes(self.reconcile("preflight", code=1)))

    def test_revision_explicit_rationale_promotion(self) -> None:
        initial = ("knowledge_bootstrap: false\nknowledge_targets: []\n"
                   "no_knowledge_rationale:\n  - capability: unmapped\n"
                   "    code: legacy_deferred\n    capture_class: legacy\n"
                   f"    paths: [{self.source}]\n    note: Evidence not yet sufficient.\n")
        self.ws.declare(fence(initial))
        self.baseline = self.ws.capture_v2("promotion")
        receipt = self.pin(paths=[self.source])
        item = receipt["declaration"]["rationales"][0]
        digest = sha256(json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))
        self.ws.write(self.source, "verified new behavior\n")
        prior = ".baselines/accepted.json"
        prior_digest = self.save(prior, self.result())
        self.ws.declare(fence(self.body))
        args = ("--previous-intent", self.intent, "--previous-intent-sha256", self.intent_digest,
                "--previous-result", prior, "--previous-result-sha256", prior_digest)
        self.assertIn("revision_obligation_removed", self.codes(self.bind(*args, code=1)))
        self.assertIn("revision_approval_required", self.codes(self.bind(*args, "--supersede-rationale", digest, code=1)))
        self.pin(*args, "--supersede-rationale", digest, "--approval-ref", "approval-2")
        self.write_feature()
        self.assertEqual(self.result()["outcome"], "passed")

    def test_revision_rejects_unreconciled_delta(self) -> None:
        self.pin()
        self.write_feature()
        prior = ".baselines/accepted.json"
        digest = self.save(prior, self.result())
        self.ws.touch(self.source)
        self.assertIn("revision_unreconciled_delta", self.codes(self.bind(
            "--previous-intent", self.intent, "--previous-intent-sha256", self.intent_digest,
            "--previous-result", prior, "--previous-result-sha256", digest, code=1)))

    def test_kgf_revision_delta_reports_all_sorted_paths(self) -> None:
        """VP-015: the first refusal lists every sorted exact offending path."""
        self.pin()
        self.write_feature()
        prior = ".baselines/accepted.json"
        digest = self.save(prior, self.result())
        self.ws.touch(SRC_A)
        self.ws.touch(SRC_MISC)
        data = self.bind(
            "--previous-intent", self.intent, "--previous-intent-sha256", self.intent_digest,
            "--previous-result", prior, "--previous-result-sha256", digest, code=1)
        finding = next(item for item in data["findings"] if item["code"] == "revision_unreconciled_delta")
        detail = finding["detail"]
        paths = sorted([SRC_A, SRC_MISC])
        for path in paths:
            self.assertIn(path, detail)
        self.assertEqual([detail.index(path) for path in paths],
                         sorted(detail.index(path) for path in paths))

    def test_kgf_snapshot_difference_reports_identifiable_or_unavailable_detail(self) -> None:
        """VP-015: snapshot-only disagreement names paths or says detail is unavailable."""
        self.pin()
        self.write_feature()
        prior = ".baselines/accepted.json"
        digest = self.save(prior, self.result())
        self.ws.touch(self.source)
        data = self.bind(
            "--previous-intent", self.intent, "--previous-intent-sha256", self.intent_digest,
            "--previous-result", prior, "--previous-result-sha256", digest, code=1)
        finding = next(item for item in data["findings"] if item["code"] == "revision_unreconciled_delta")
        detail = finding["detail"].lower()
        self.assertTrue(self.source in detail or "unavailable" in detail or "path detail" in detail)

    def test_kgf_raw_reconcile_accepts_verified_schedule_state(self) -> None:
        """VP-010: a lone schedule-state input is a structured refusal, never argparse."""
        self.pin()
        self.save(".baselines/schedule-state.json", {"contract": "knowledge-runtime-state/v1"})
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "reconcile", "--contract", "v2",
             "--workflow-id", WORKFLOW_ID, "--phase", "result",
             "--intent", self.intent, "--intent-sha256", self.intent_digest,
             "--control-path", PLAN, "--schedule-state", ".baselines/schedule-state.json",
             "--root", str(self.root)],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8")
        output = completed.stdout + completed.stderr
        self.assertNotIn("unrecognized arguments", output,
                         "reconcile must parse --schedule-state")
        self.assertNotIn("invalid choice", output)
        try:
            data = json.loads(completed.stdout)
        except ValueError:
            self.fail(f"reconcile --schedule-state was rejected before execution: {completed.stderr.strip()}")
        self.assertNotEqual(data.get("outcome"), "passed")
        self.assertTrue(data.get("findings"), "a lone schedule-state input must refuse")

    def test_kgf_effective_schedule_chain_applies_only_after_its_frontier(self) -> None:
        """VP-009/VP-010: exact approval and chronology gate the effective schedule."""
        sys.path.insert(0, str(SCRIPT.parent))
        from knowledge_staging_schedule import APPROVAL, CONTRACT, effective_schedule, read_chain
        from check_knowledge_targets import CheckError, canonical_digest

        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def write(name: str, value: object) -> dict:
            ref = folder + name
            self.ws.write(ref, json.dumps(value, sort_keys=True))
            return {"ref": ref, "sha256": sha256((self.root / ref).read_bytes())}

        prior = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P1"]}
        amended = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P1", "T2"]}
        intent_value = {"contract": "knowledge-intent/v2", "workflow_id": workflow,
                        "staging_schedule": prior}
        intent = write("kgf-intent.json", intent_value)
        provenance = write("kgf-provenance.json", {
            "intent": intent,
            "authorization": {
                "operation_id": f"{workflow}:bind-{'a' * 64}",
                "revision": "a" * 64,
            },
        })
        boundary = write("kgf-boundary.json", {"dispatch_id": "P1", "entry_sequence": 0})
        resolution = write("kgf-resolution.json", {"boundary": boundary})

        def amendment(name: str, *, count: int = 1, sequence: int = 0,
                      history=(), boundary_prefix=None, prior_digest=None,
                      approval_ref: str = "user-approval:amend-1",
                      previous=None, new_schedule=None) -> dict:
            body = {"contract": CONTRACT, "workflow_id": workflow, "intent": intent,
                    "prior_schedule_digest": prior_digest or canonical_digest(prior),
                    "new_schedule": new_schedule or amended,
                    "previous_amendment": previous, "after_boundary_count": count,
                    "boundary_prefix_digest": canonical_digest(
                        boundary_prefix if boundary_prefix is not None else [resolution][:count]),
                    "entry_sequence": sequence,
                    "history_digest": canonical_digest(list(history)),
                    "intent_provenance": provenance,
                    "authorization": {
                        "operation_id": f"{workflow}:amend-staging-schedule-{'c' * 64}",
                        "revision": "c" * 64,
                    },
                    "reason": "fixture amendment"}
            approval = write(name + "-approval.json", {"contract": APPROVAL,
                                                       "confirmed": True,
                                                       "approval_ref": approval_ref,
                                                       "amendment": body})
            return write(name + ".json", {**body, "approval": approval})

        record = amendment("kgf-amendment")
        knowledge = {"intent": intent, "boundary_history": [resolution],
                     "intent_provenance": [provenance], "staging_amendments": [record]}
        state = {"workflow_id": workflow, "history": [],
                 "execution": {"project_knowledge": knowledge}}
        self.assertEqual([ref for ref, _ in read_chain(self.root, state, historical=True)],
                         [record])
        self.assertEqual(effective_schedule(self.root, state, intent_value, frontier=0,
                                            historical=True), (prior, None))
        self.assertEqual(effective_schedule(self.root, state, intent_value, frontier=1,
                                            historical=True), (amended, record))
        unamended = {"workflow_id": workflow, "history": [],
                     "execution": {"project_knowledge": {**knowledge,
                                                         "staging_amendments": []}}}
        self.assertEqual(read_chain(self.root, unamended, historical=True), [])
        self.assertEqual(effective_schedule(self.root, unamended, intent_value, historical=True),
                         (prior, None))

        def refused(candidate: dict, pattern: str, state_value=state) -> None:
            with self.assertRaisesRegex(CheckError, pattern):
                read_chain(self.root, {**state_value,
                                       "execution": {"project_knowledge": {
                                           **state_value["execution"]["project_knowledge"],
                                           "staging_amendments": [candidate]}}}, historical=True)

        refused(amendment("kgf-wrong-approval", approval_ref="plan-approval"),
                "Exact user approval")
        refused(amendment("kgf-wrong-prior", prior_digest=canonical_digest(amended)),
                "prior schedule")
        history = [{"sequence": 1, "from_state": "PLANNING", "to_state": "PLAN_REVIEW"}]
        past = {"workflow_id": workflow, "history": history,
                "execution": {"project_knowledge": {**knowledge,
                                                    "staging_amendments": []}}}
        refused(amendment("kgf-past-boundary", count=0, sequence=1, history=history),
                "cannot authorize a boundary in the past", past)
        refused({"ref": folder + "missing.json", "sha256": "0" * 64},
                "Missing evidence or SHA-256 mismatch")


    def test_staging_rejects_writer_and_unknown_dispatch(self) -> None:
        stage = ".baselines/staging.json"
        self.save(stage, {"writer_dispatch_id": "writer", "before_writer_dispatch_ids": ["early"]})
        self.pin("--staging-ref", stage)
        for dispatch in ("writer", "unknown"):
            self.assertIn("staging_deadline_reached", self.codes(self.result(
                None, "--allow-pending", "--dispatch-id", dispatch, code=1)))
        self.assertEqual(self.result(None, "--allow-pending", "--dispatch-id", "early")["outcome"], "pending")

    def test_removed_existing_registry_cannot_disable(self) -> None:
        self.ws.write(INDEX, INDEX_HEAD + ROW_A)
        self.save(self.policy, self.cli("status", "--contract", "v2")["policy_snapshot"])
        self.ws.declare(fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                              "no_knowledge_rationale:\n"
                              f"  - capability: {COUPON}\n    code: no_behavior_change\n"
                              f"    capture_class: mechanical\n    paths: [{SRC_A}]\n    note: Mechanical.\n"))
        self.baseline = self.ws.capture_v2("existing")
        self.pin(paths=[SRC_A])
        self.ws.delete(INDEX)
        self.assertIn("registry_removed", self.codes(self.reconcile("review", code=1)))

    def test_no_capture_and_pinned_mode_drift(self) -> None:
        self.ws.declare(fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                              "no_knowledge_rationale:\n  - capability: unmapped\n"
                              "    code: no_capability\n    capture_class: mechanical\n"
                              f"    paths: [{SRC_MISC}]\n    note: Mechanical task.\n"))
        self.baseline = self.ws.capture_v2("no-capture")
        self.pin(paths=[SRC_MISC])
        self.ws.touch(SRC_MISC)
        result = self.reconcile("review")
        self.assertEqual(result["outcome"], "enabled_no_capture_required")
        self.assertFalse((self.root / INDEX).exists())
        # An actual config mutation is also scope drift, never an opt-out.
        self.ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        data = self.reconcile("review", code=1)
        self.assertTrue(data["enabled"])
        self.assertTrue(data["policy_drift"])
        self.assertIn("actual_path_unapproved", self.codes(data))

    def test_register_only_doc_is_pinned(self) -> None:
        self.ws.write(self.doc, "# Verified existing refund")
        self.ws.declare(fence("knowledge_bootstrap: true\nknowledge_targets: []\n"
                              "knowledge_registry_changes:\n"
                              f"  - capability: {REFUND}\n    doc: {self.doc}\n"
                              "    operation: register\n    sources: [src/refund/**]\n    tasks: [TASK-001]\n"
                              "no_knowledge_rationale:\n"
                              f"  - capability: {REFUND}\n    code: docs_still_accurate\n"
                              "    capture_class: legacy\n    paths: []\n    note: Verified existing doc.\n"))
        self.baseline = self.ws.capture_v2("register")
        self.pin(paths=[INDEX])
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND)
        self.assertEqual(self.reconcile("review")["outcome"], "passed")
        self.ws.touch(self.doc)
        self.assertIn("accuracy_doc_changed", self.codes(self.reconcile("review", code=1)))

    def test_explicit_opt_in_approval_and_unexpected_index(self) -> None:
        self.ws.write(".agents/project-knowledge.json", '{"mode":"opt_in"}')
        self.save(self.policy, self.cli("status", "--contract", "v2")["policy_snapshot"])
        self.baseline = self.ws.capture_v2("opt-in")
        self.pin()
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND)
        self.assertIn("registry_conflict", self.codes(self.reconcile("review", code=1)))
        self.ws.delete(INDEX)
        self.pin("--propose-opt-in-bootstrap")
        self.write_feature()
        self.assertEqual(self.reconcile("review")["outcome"], "passed")

    def test_no_blanket_control_artifact_exemptions(self) -> None:
        self.pin()
        self.write_feature()
        self.ws.touch(SRC_MISC)
        self.reconcile("review", "--control-path", SRC_MISC, code=2)
        self.reconcile("review", "--control-path", self.doc, code=2)

    def test_history_and_nonempty_target_required(self) -> None:
        self.pin()
        self.write_feature()
        self.ws.write(self.doc, "# No history\n")
        self.assertIn("history_reference_missing", self.codes(self.reconcile("review", code=1)))
        self.ws.write(self.doc, "")
        self.assertIn("target_doc_empty", self.codes(self.reconcile("review", code=1)))



if __name__ == "__main__":
    unittest.main()
