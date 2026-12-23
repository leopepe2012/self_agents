#!/usr/bin/env python3
"""PRE-O-006..009 (VP-006..VP-009): real-subprocess tests of the Phase 2 selector `select_optional_context.py`.

Spec: DEC-004 (CLI and rows), DEC-005 (eligibility, freshness, exclusions), DEC-010 (relation validity, S4-A),
DEC-011 (byte budget, display encoding, read-only). Every case runs the real CLI against an isolated temporary
Git workspace; nothing is mocked and live workflow state is never touched.

Missing selector: every selector-dependent test FAILS when `.agents/scripts/select_optional_context.py` is absent.
There is no readiness skip and no opt-in to one (review finding CR-003): a skip is not a pass and CI must never go
green without the production script. Only platform subcases the environment cannot create skip, with an
`unverified:` reason, and they must be reported unverified, never passed.

Pinned output details are listed in each helper docstring; where the plan leaves a detail open the assertion is
deliberately lenient and says so.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / ".agents" / "scripts"
SELECTOR = SCRIPTS / "select_optional_context.py"
ORCHESTRATION = REPO_ROOT / ".agents" / "orchestration"

WORKFLOW = "wf_hub_sel"
HUB_NOTE = "context_hub=selective_v1; approval_ref=user-approval-2026-11-16"
JEV_NOTE = "jev_optional_dispatch=shadow_v1; approval_ref=q; sidecar=evidence/jev; baseline_sha256=0"
CATEGORY = "accepted explorer evidence"
PURPOSE = "Original explorer handoff; verify cited evidence before relying on it."
SOURCES = {"src/a.py": "print('a')\r\n# caf\u00e9\r\n".encode("utf-8"), "docs/b.md": b"# B\n"}
STATE_NAME = "CODEBASE_EXPLORATION"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
         "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", check=True)
    return result.stdout.strip()


def handoff_ref(workflow: str, record_id: str) -> str:
    return f".agents/orchestration/runtime/{workflow}-evidence/handoffs/{record_id}.md"


def encode_display(text: str) -> str:
    """DEC-011 display encoding for path text in rows, stale annotations and path labels."""
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "&#124;")
            .replace("`", "&#96;").replace("\r", "&#13;").replace("\n", "&#10;"))


def state_template(workflow_name: str) -> dict:
    text = (ORCHESTRATION / workflow_name / "state-model.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text).group(1))


FENCE = re.compile(r"^(`{3,})([^`]*)$")


def parse_output(stdout: bytes) -> list[tuple[str, object]]:
    """Split raw stdout into ordered items: ("row", cells, line), ("gap", {label, fence, content, closed}), ("other", line).

    Models a Markdown table, not "any pipe-delimited line": a row is a line starting and ending with `|` that belongs
    to the unbroken run of pipe lines at the very start of stdout. The first non-row line (an empty line, a path label
    or a fence) ends the table, so a pipe-delimited line after it is "other", exactly as Markdown renders it. The parser
    is fence-aware so that gap text (pipes, backticks) can never be mistaken for rows. The path label of a gap block is
    its fence info string or the line immediately before the fence.
    """
    text = stdout.decode("utf-8")  # strict: stdout must be valid UTF-8 without a BOM
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    items: list[tuple[str, object]] = []
    in_table = True
    index = 0
    while index < len(lines):
        line = lines[index]
        match = FENCE.match(line)
        if match:
            width = len(match.group(1))
            body: list[str] = []
            cursor = index + 1
            while cursor < len(lines) and not re.fullmatch("`{%d,}" % width, lines[cursor].rstrip(" \t")):
                body.append(lines[cursor])
                cursor += 1
            in_table = False
            label = match.group(2).strip()
            if not label and items and items[-1][0] == "other":
                label = str(items.pop()[1])
            items.append(("gap", {"label": label, "fence": width, "content": "\n".join(body),
                                  "closed": cursor < len(lines)}))
            index = cursor + 1
            continue
        if in_table and line.startswith("|") and line.rstrip().endswith("|"):
            items.append(("row", [cell.strip() for cell in line.strip()[1:-1].split("|")], line))
        else:
            in_table = False
            items.append(("other", line))
        index += 1
    return items


def gaps_by_record(workflow: str, stdout: bytes, ids: list[str]) -> dict[str, list[dict]]:
    """Associate every gap block with its record by its path label line (never by the last preceding row)."""
    owners = {encode_display(handoff_ref(workflow, rid)): rid for rid in ids}
    blocks: dict[str, list[dict]] = {rid: [] for rid in ids}
    for item in parse_output(stdout):
        if item[0] == "gap":
            label = item[1]["label"]  # type: ignore[index]
            if label not in owners:
                raise AssertionError(f"gap block label {label!r} is not the path of any selected record")
            blocks[owners[label]].append(item[1])  # type: ignore[arg-type]
    return blocks


def rows_of(stdout: bytes) -> list[list[str]]:
    return [item[1] for item in parse_output(stdout) if item[0] == "row"]  # type: ignore[misc]


def record_id_of(cells: list[str]) -> str:
    """The record ID leads the section/IDs cell; a stale annotation may follow it (its position is not pinned)."""
    match = re.match(r"[A-Za-z0-9_-]+", cells[2])
    return match.group(0) if match else cells[2]


def expected_rows(workflow: str, ids: list[str]) -> bytes:
    """Pinned exact row text: one-space padded five cells, LF terminated, no header."""
    return "".join(f"| {handoff_ref(workflow, rid)} | {CATEGORY} | {rid} | {PURPOSE} | conditional |\n"
                   for rid in ids).encode("utf-8")


def longest_backtick_run(text: str) -> int:
    return max((len(run) for run in re.findall("`+", text)), default=0)


class SelectorFixture(unittest.TestCase):
    """An isolated Git workspace (`ws`), an outside directory for escape targets and a state builder."""

    workflow = WORKFLOW

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "ws"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        git(self.root, "init", "-q")
        for relative, data in SOURCES.items():
            self.write(relative, data)
        self.write("README.md", b"fixture\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "fixture")

    # ---- fixture builders ----------------------------------------------------------------------------------

    def write(self, relative: str, data: bytes, root: Path | None = None) -> str:
        path = (root or self.root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return relative

    def head(self) -> str:
        return git(self.root, "rev-parse", "HEAD")

    def record(self, rid: str, *, question: str = "q1", cited: tuple[str, ...] = ("src/a.py", "docs/b.md"),
               gaps: tuple[str, ...] | list[str] = (), supersedes: tuple[str, ...] | list[str] = (),
               handoff: bytes | None = None, write: bool = True, **overrides) -> dict:
        ref = handoff_ref(self.workflow, rid)
        data = handoff if handoff is not None else f"# Explorer handoff {rid}\n".encode("utf-8")
        if write:
            self.write(ref, data)
        record = {
            "context_hub": "explorer-evidence/v1", "record_id": rid, "workflow_id": self.workflow,
            "producer_role": "explorer",
            "dispatch": {"token": rid, "question_id": question, "origin": "root", "state": STATE_NAME},
            "handoff_ref": ref, "handoff_sha256": sha256(data), "head_commit": self.head(),
            "cited_sources": [{"path": path, "sha256": sha256((self.root / path).read_bytes())} for path in cited],
            "accepted_by": "orchestrator", "supersedes": list(supersedes), "producer_gaps": list(gaps),
        }
        record.update(overrides)
        return record

    def state(self, entries: list, *, name: str = "wf_feature_development", notes: tuple[str, ...] | list[str] = (HUB_NOTE,),
              mutate=None, workflow: str | None = None) -> Path:
        state = state_template(name)
        state["workflow_id"] = workflow or self.workflow
        state["metadata"]["updated_at"] = "2026-11-16T10:00:00+07:00"
        state["metadata"]["raw_context"]["agent_outputs"] = list(entries)
        state["metadata"]["additional_context"]["notes"] = list(notes)
        if mutate is not None:
            mutate(state)
        path = self.root / ".agents" / "orchestration" / "runtime" / f"{workflow or self.workflow}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def two(self) -> list:
        return [self.record("e1"), self.record("e2")]

    # ---- execution -------------------------------------------------------------------------------------------

    def require_selector(self) -> None:
        # CR-003: a missing production script is a failure, never a skip (no readiness opt-in exists).
        if not SELECTOR.is_file():
            self.fail(f"{SELECTOR.relative_to(REPO_ROOT).as_posix()} does not exist: selector tests cannot pass without it")

    def snapshot(self) -> dict[str, tuple]:
        """Recursive snapshot of the workspace (directories, links, bytes; .git excluded). Tolerates unreadable files."""
        result: dict[str, tuple] = {}
        for dirpath, dirnames, filenames in os.walk(self.base):
            if ".git" in dirnames:
                dirnames.remove(".git")
            for name in dirnames + filenames:
                path = Path(dirpath) / name
                relative = path.relative_to(self.base).as_posix()
                if path.is_symlink():
                    result[relative] = ("link", os.readlink(path))
                elif path.is_dir():
                    result[relative] = ("dir",)
                else:
                    try:
                        result[relative] = ("file", path.read_bytes())
                    except OSError:
                        result[relative] = ("unreadable",)
        return result

    def run_raw(self, argv_tail: list[str], *, script: Path | None = None, bytecode: bool = False,
                cwd: Path | None = None) -> subprocess.CompletedProcess:
        self.require_selector()
        argv = [sys.executable] + ([] if bytecode else ["-B"]) + [str(script or SELECTOR), *argv_tail]
        env = {key: value for key, value in os.environ.items() if key != "PYTHONDONTWRITEBYTECODE"}
        env["PYTHONIOENCODING"] = "utf-8"
        before = self.snapshot()
        result = subprocess.run(argv, cwd=cwd or self.root, capture_output=True, env=env, check=False)
        self.assertEqual(self.snapshot(), before, "the selector must not write any file")
        self.assertNotIn(b"Traceback", result.stderr, result.stderr.decode("utf-8", "replace"))
        return result

    def run_selector(self, state: Path, *, kind: str = "omp", role: str = "planner", mandatory: tuple[str, ...] | list[str] = (),
                     root: Path | None = None, script: Path | None = None, bytecode: bool = False) -> subprocess.CompletedProcess:
        tail = ["--root", str(root or self.root), "--runtime", str(state), "--runtime-kind", kind, "--consumer-role", role]
        for ref in mandatory:
            tail += ["--mandatory-ref", ref]
        return self.run_raw(tail, script=script, bytecode=bytecode)

    # ---- assertions ------------------------------------------------------------------------------------------

    def stderr_text(self, result: subprocess.CompletedProcess) -> str:
        return result.stderr.decode("utf-8", "replace")

    def ids(self, result: subprocess.CompletedProcess) -> list[str]:
        self.assertEqual(result.returncode, 0, self.stderr_text(result))
        rows = rows_of(result.stdout)
        for cells in rows:
            self.assertEqual(len(cells), 5, f"row must have exactly five columns: {cells}")
            self.assertEqual((cells[1], cells[4]), (CATEGORY, "conditional"), cells)
            if "stale_source" in " ".join(cells):
                # Lenient: where the stale annotation sits is not fixed by the plan; the fixed purpose must survive.
                self.assertIn(PURPOSE, " ".join(cells[2:4]), cells)
            else:
                self.assertEqual((cells[0], cells[2], cells[3]),
                                 (handoff_ref(self.workflow, cells[2]), cells[2], PURPOSE), cells)
        return [record_id_of(cells) for cells in rows]

    def assert_no_rows(self, result: subprocess.CompletedProcess, *, diagnostic: bool = True) -> None:
        self.assertEqual(result.returncode, 0, self.stderr_text(result))
        self.assertEqual(result.stdout, b"", "no optional rows may be emitted")
        if diagnostic:
            self.assertTrue(self.stderr_text(result).strip(), "an explanatory diagnostic is required on stderr")

    def assert_skipped_with_diagnostic(self, result: subprocess.CompletedProcess, rid: str) -> None:
        # Pinned: a per-record skip is exit 0 with a stderr diagnostic that names the skipped record ID.
        self.assertEqual(result.returncode, 0, self.stderr_text(result))
        self.assertIn(rid, self.stderr_text(result), "diagnostic must name the skipped record")


# ======================================================================================================== PRE-O-006


class SelectorActivationTests(SelectorFixture):
    """VP-006 (REQ-010, REQ-011, REQ-012): explicit activation and eligible consumer only."""

    def test_vp006_fixture_state_is_valid_under_the_real_runtime_validator(self) -> None:
        # Fixture integrity (not selector behavior): the persisted records used below are shape-valid.
        entries = [self.record("a"), self.record("b", supersedes=["a"]), self.record("c", question="q2")]
        from test_check_knowledge_targets import Workspace
        from test_runtime_state_schema import materialize_v6_policy
        with tempfile.TemporaryDirectory():
            validator_root = Workspace(self, index=False).root
            with (validator_root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                handle.write("\n.agents/orchestration/runtime/\n")
            target = validator_root / ".agents" / "orchestration"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(ORCHESTRATION, target, ignore=shutil.ignore_patterns("runtime"))
            (target / "runtime").mkdir()
            state = self.state(entries)
            copy = target / "runtime" / state.name
            candidate = json.loads(state.read_text(encoding="utf-8"))
            materialize_v6_policy(validator_root, candidate)
            copy.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "validate_runtime_state.py"), "--root", str(validator_root),
                 "--state", str(copy.relative_to(validator_root))],
                cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Runtime-state validation passed", result.stdout + result.stderr)

    def test_vp006_enabled_feature_and_bug_workflows_emit_rows(self) -> None:
        for name in ("wf_feature_development", "wf_bug_resolving"):
            with self.subTest(workflow=name):
                result = self.run_selector(self.state(self.two(), name=name))
                self.assertEqual(self.ids(result), ["e1", "e2"])
                self.assertEqual(result.stdout, expected_rows(self.workflow, ["e1", "e2"]))

    def test_vp006_pilot_sample_note_with_the_enabled_note_emits(self) -> None:
        result = self.run_selector(self.state(self.two(), notes=[HUB_NOTE, "context_hub_sample=pilot"]))
        self.assertEqual(self.ids(result), ["e1", "e2"])

    def test_vp006_baseline_sample_note_excludes_with_or_without_attribution_fields(self) -> None:
        """CR-002 / DEC-005 with DEC-007: the trimmed first '; ' field equals exactly the baseline assignment."""
        notes = (
            "context_hub_sample=baseline",
            "context_hub_sample=baseline; session_id=sample-1",
            "  context_hub_sample=baseline  ; session_id=sample-1",
        )
        for note in notes:
            with self.subTest(note=note):
                self.assert_no_rows(self.run_selector(self.state(self.two(), notes=[HUB_NOTE, note])))

    def test_vp006_near_match_baseline_notes_do_not_exclude(self) -> None:
        """CR-002: bounded field match, not substring matching; otherwise eligible workflows still emit rows."""
        notes = (
            "context_hub_sample=baseline_old",
            "xcontext_hub_sample=baseline",
            "context_hub_sample=pilot; note=baseline",
            "context_hub_sample=pilot; context_hub_sample=baseline",
        )
        for note in notes:
            with self.subTest(note=note):
                result = self.run_selector(self.state(self.two(), notes=[HUB_NOTE, note]))
                self.assertEqual(self.ids(result), ["e1", "e2"])
                self.assertEqual(result.stdout, expected_rows(self.workflow, ["e1", "e2"]))

    def test_vp006_eligible_workflow_without_records_exits_zero_with_no_rows(self) -> None:
        result = self.run_selector(self.state([], name="wf_bug_resolving"))
        self.assert_no_rows(result, diagnostic=False)

    def test_vp006_quick_update_requires_proven_targeted_exploration(self) -> None:
        explored_to = [{"event": "exploration_required", "from": "CONTEXT_ASSESSMENT", "to": "TARGETED_EXPLORATION"}]
        explored_from = [{"event": "context_ready", "from": "TARGETED_EXPLORATION", "to": "QUICK_PLANNING"}]
        shortcut = [{"event": "context_sufficient", "from": "CONTEXT_ASSESSMENT", "to": "QUICK_PLANNING"}]

        def artifact_only(state: dict) -> None:
            state["artifacts"]["exploration_report"] = ".agents/orchestration/runtime/x-evidence/targeted_exploration.md"

        def no_history(state: dict) -> None:
            del state["history"]

        cases = (
            ("history to", explored_to, "QUICK_PLANNING", None, True),
            ("history from", explored_from, "QUICK_PLANNING", None, True),
            ("current state", [], "TARGETED_EXPLORATION", None, True),
            ("context_sufficient shortcut", shortcut, "QUICK_PLANNING", None, False),
            ("event name only", [{"event": "exploration_required"}], "QUICK_PLANNING", None, False),
            ("non-object history entries", ["TARGETED_EXPLORATION"], "QUICK_PLANNING", None, False),
            ("partial token", [{"from": "NOT_TARGETED_EXPLORATION_X", "to": "QUICK_PLANNING"}], "QUICK_PLANNING", None, False),
            ("missing history", None, "QUICK_PLANNING", no_history, False),
            ("artifact name only", [], "QUICK_PLANNING", artifact_only, False),
        )
        for label, history, current, mutate, emits in cases:
            with self.subTest(case=label):
                def build(state: dict, history=history, current=current, mutate=mutate) -> None:
                    state["current_state"] = current
                    if history is not None:
                        state["history"] = history
                    if mutate is not None:
                        mutate(state)

                result = self.run_selector(self.state(self.two(), name="wf_quick_update", mutate=build))
                if emits:
                    self.assertEqual(self.ids(result), ["e1", "e2"])
                else:
                    self.assert_no_rows(result)

    def test_vp006_ineligible_dispatches_exit_zero_with_no_rows_and_a_diagnostic(self) -> None:
        def claims_omp_planner(state: dict) -> None:
            state["active_agent"] = "planner"
            state["metadata"]["correlation"] = {"runtime": "omp", "consumer_role": "planner"}

        cases = (
            ("absent note", dict(notes=["unrelated note"])),
            ("note without approval_ref", dict(notes=["context_hub=selective_v1"])),
            ("empty approval_ref", dict(notes=["context_hub=selective_v1; approval_ref="])),
            ("not the enabled value", dict(notes=["context_hub=off; approval_ref=x"])),
            ("duplicate identical notes", dict(notes=[HUB_NOTE, HUB_NOTE])),
            ("conflicting approval notes",
             dict(notes=[HUB_NOTE, "context_hub=selective_v1; approval_ref=another-approval"])),
            ("baseline sample", dict(notes=[HUB_NOTE, "context_hub_sample=baseline"])),
            ("jev note alongside hub note", dict(notes=[HUB_NOTE, JEV_NOTE])),
            ("jev substring with companion text",
             dict(notes=[HUB_NOTE, "pilot trace: jev_optional_dispatch=shadow_v1 recorded by owner"])),
            ("other workflow", dict(name="wf_code_review")),
            ("non-OMP runtime claude", dict(kind="claude")),
            ("non-OMP runtime codex", dict(kind="codex")),
            ("consumer implementer", dict(role="implementer")),
            ("consumer tester", dict(role="tester")),
            ("consumer explorer", dict(role="explorer")),
            ("consumer code_reviewer", dict(role="code_reviewer")),
            ("state claims omp planner but caller says otherwise", dict(role="tester", mutate=claims_omp_planner)),
        )
        for label, options in cases:
            with self.subTest(case=label):
                state = self.state(self.two(), name=options.get("name", "wf_feature_development"),
                                   notes=options.get("notes", [HUB_NOTE]), mutate=options.get("mutate"))
                result = self.run_selector(state, kind=options.get("kind", "omp"), role=options.get("role", "planner"))
                self.assert_no_rows(result)

    def test_vp006_a_state_that_claims_omp_does_not_override_a_non_omp_runtime_kind(self) -> None:
        """VP-006 Revision 3: actual runtime values are caller-supplied, never inferred from runtime-state hints.

        The existing matrix covers a fully eligible state with a non-OMP kind; this adds a state that itself claims
        an OMP planner dispatch, so only the caller-supplied kind can make the dispatch ineligible.
        """
        def claims_omp_planner(state: dict) -> None:
            state["active_agent"] = "planner"
            state["metadata"]["correlation"] = {"runtime": "omp", "consumer_role": "planner"}

        state = self.state(self.two(), mutate=claims_omp_planner)
        control = self.run_selector(state, kind="omp")
        self.assertEqual(self.ids(control), ["e1", "e2"], "control: the same state is fully eligible for an OMP planner")
        for kind in ("claude", "codex"):
            with self.subTest(runtime_kind=kind):
                self.assert_no_rows(self.run_selector(state, kind=kind))

    def test_vp006_unusable_cli_or_state_exits_two_with_no_rows(self) -> None:
        state = self.state(self.two())
        good = ["--root", str(self.root), "--runtime", str(state), "--runtime-kind", "omp", "--consumer-role", "planner"]

        def without(flag: str) -> list[str]:
            tail = list(good)
            at = tail.index(flag)
            return tail[:at] + tail[at + 2:]

        def with_value(flag: str, value: str) -> list[str]:
            tail = list(good)
            tail[tail.index(flag) + 1] = value
            return tail

        broken_json = self.root / "broken.json"
        broken_json.write_text("{not json", encoding="utf-8")
        not_object = self.root / "array.json"
        not_object.write_text("[]", encoding="utf-8")
        cases = (
            ("missing --root", without("--root")),
            ("missing --runtime", without("--runtime")),
            ("missing --runtime-kind", without("--runtime-kind")),
            ("missing --consumer-role", without("--consumer-role")),
            ("unknown argument", good + ["--bogus", "1"]),
            ("nonexistent state file", with_value("--runtime", str(self.root / "nope.json"))),
            ("state is not JSON", with_value("--runtime", str(broken_json))),
            ("state is not an object", with_value("--runtime", str(not_object))),
            ("nonexistent root", with_value("--root", str(self.base / "no-such-root"))),
        )
        for label, tail in cases:
            with self.subTest(case=label):
                result = self.run_raw(tail)
                self.assertEqual(result.returncode, 2, self.stderr_text(result))
                self.assertEqual(result.stdout, b"", "unusable input must emit no rows")
                self.assertTrue(self.stderr_text(result).strip(), "a diagnostic is required on stderr")


# ======================================================================================================== PRE-O-007


class SelectorMembershipTests(SelectorFixture):
    """VP-007 (REQ-013, REQ-015, REQ-018): membership, de-duplication, DEC-010 relations and declared exclusions."""

    def test_vp007_three_records_minus_one_mandatory_yield_two_rows_in_record_order(self) -> None:
        entries = [self.record("e3"), self.record("e1"), self.record("e2")]
        state = self.state(entries)
        before = state.read_bytes()
        self.write(".agents/plans/x/spec.md", b"# spec\n")
        mandatory = [handoff_ref(self.workflow, "e1"), ".agents/plans/x/spec.md", handoff_ref(self.workflow, "e1")]
        result = self.run_selector(state, mandatory=mandatory)
        self.assertEqual(self.ids(result), ["e3", "e2"])
        self.assertEqual(result.stdout, expected_rows(self.workflow, ["e3", "e2"]))
        self.assertNotIn(b"spec.md", result.stdout, "mandatory references are never echoed")
        self.assertEqual(state.read_bytes(), before)

    def test_vp007_mandatory_path_spellings_of_one_file_all_deduplicate(self) -> None:
        ref = handoff_ref(self.workflow, "e1")
        state = self.state(self.two())
        for label, spelling in (("absolute", str(self.root / ref)), ("dot prefix", "./" + ref)):
            with self.subTest(spelling=label):
                self.assertEqual(self.ids(self.run_selector(state, mandatory=[spelling])), ["e2"])

    @unittest.skipUnless(os.name == "nt", "unverified: Windows case/separator path identity is checked on native Windows only")
    def test_vp007_windows_case_and_separator_variants_of_one_mandatory_path_do_not_duplicate(self) -> None:
        ref = handoff_ref(self.workflow, "e1")
        state = self.state(self.two())
        variants = (ref.replace("/", "\\"), ref.upper(), ref.upper().replace("/", "\\"), ref.swapcase(),
                    str(self.root / ref).upper())
        for variant in variants:
            with self.subTest(variant=variant):
                self.assertEqual(self.ids(self.run_selector(state, mandatory=[variant])), ["e2"],
                                 "a case/separator variant of a mandatory path must not produce a duplicate row")

    @unittest.skipIf(os.name == "nt", "unverified: POSIX case-sensitive identity needs a Linux filesystem")
    def test_vp007_posix_paths_differing_only_by_case_stay_distinct(self) -> None:
        probe = self.root / "probe_case"
        probe.write_bytes(b"x")
        if (self.root / "PROBE_CASE").exists():
            self.skipTest("unverified: this filesystem is case-insensitive")
        entries = [self.record("ca"), self.record("CA")]
        result = self.run_selector(self.state(entries), mandatory=[handoff_ref(self.workflow, "ca")])
        self.assertEqual(self.ids(result), ["CA"])

    def test_vp007_valid_chain_emits_only_the_last_and_unrelated_question_still_emits(self) -> None:
        entries = [self.record("a"), self.record("b", supersedes=["a"]), self.record("c", supersedes=["b"]),
                   self.record("d", question="q2")]
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["c", "d"])

    def test_vp007_an_unusable_successor_hides_nothing(self) -> None:
        def tampered() -> list:
            entries = [self.record("a"), self.record("b", supersedes=["a"]),
                       self.record("c_tamper", supersedes=["b"])]
            self.write(handoff_ref(self.workflow, "c_tamper"), b"tampered after acceptance")
            return entries

        cases = (
            ("handoff hash mismatch", "c_tamper", tampered),
            ("handoff bytes missing", "c_missing", lambda: [
                self.record("a"), self.record("b", supersedes=["a"]),
                self.record("c_missing", supersedes=["b"], write=False)]),
            ("shape-invalid unsafe source path", "c_unsafe", lambda: [
                self.record("a"), self.record("b", supersedes=["a"]),
                self.record("c_unsafe", supersedes=["b"], cited=(),
                            cited_sources=[{"path": "../outside.txt", "sha256": "0" * 64}])]),
            ("invalid relation (dangling)", "c_dangling", lambda: [
                self.record("a"), self.record("b", supersedes=["a"]),
                self.record("c_dangling", supersedes=["b", "ghost"])]),
        )
        for label, bad_id, build in cases:
            with self.subTest(case=label):
                result = self.run_selector(self.state(build()))
                self.assertEqual(self.ids(result), ["b"], "valid B stays; A stays suppressed by valid B")
                self.assert_skipped_with_diagnostic(result, bad_id)

    def test_vp007_a_mandatory_successor_still_suppresses_its_predecessor(self) -> None:
        entries = [self.record("a"), self.record("b", supersedes=["a"])]
        result = self.run_selector(self.state(entries), mandatory=[handoff_ref(self.workflow, "b")])
        self.assert_no_rows(result, diagnostic=False)

    def test_vp007_invalid_relations_are_skipped_with_a_diagnostic_and_never_suppress_valid_a(self) -> None:
        def build(label: str) -> tuple[list, list[str]]:
            a = self.record("a")
            bad = f"bad_{label}"
            if label == "dangling":
                return [a, self.record(bad, supersedes=["a", "ghost"])], ["a"]
            if label == "forward":
                return [a, self.record(bad, supersedes=["a", "later"]), self.record("later")], ["a", "later"]
            if label == "self":
                return [a, self.record(bad, supersedes=["a", bad])], ["a"]
            if label == "duplicate":
                return [a, self.record(bad, supersedes=["a", "a"])], ["a"]
            if label == "cross_question":
                return [a, self.record(bad, question="q2", supersedes=["a"])], ["a"]
            if label == "cross_role":
                return [a, self.record(bad, supersedes=["a"], producer_role="tester")], ["a"]
            raise AssertionError(label)

        for label in ("dangling", "forward", "self", "duplicate", "cross_question", "cross_role"):
            with self.subTest(relation=label):
                entries, expected = build(label)
                result = self.run_selector(self.state(entries))
                self.assertEqual(self.ids(result), expected)
                self.assert_skipped_with_diagnostic(result, f"bad_{label}")

    def test_vp007_a_later_duplicate_record_id_is_skipped_and_the_first_occurrence_wins(self) -> None:
        first = self.record("dupe1")
        duplicate = dict(first, producer_gaps=["duplicate occurrence"])
        result = self.run_selector(self.state([first, duplicate]))
        self.assertEqual(self.ids(result), ["dupe1"])
        self.assertNotIn(b"duplicate occurrence", result.stdout, "the later duplicate must not be the emitted record")
        self.assertEqual([item for item in parse_output(result.stdout) if item[0] == "gap"], [])
        self.assert_skipped_with_diagnostic(result, "dupe1")

    def test_vp007_a_malformed_first_occurrence_reserves_the_id(self) -> None:
        malformed = self.record("resv1", handoff_sha256="0" * 63)
        valid_later = self.record("resv1")
        result = self.run_selector(self.state([malformed, valid_later]))
        self.assertEqual(self.ids(result), [], "the ID stays reserved by the first (malformed) occurrence")
        self.assert_skipped_with_diagnostic(result, "resv1")

    def test_vp007_declared_exclusions_never_emit_and_never_suppress(self) -> None:
        dual = dict(self.record("dual", supersedes=["ok"]), result_contract="result-contract/v1", dispatch_id="d1",
                    agent="explorer", variant="v", result_ref="r.json", acceptance_ref="a.json")
        legacy_marker = {"context_hub": "old-value", "note": "legacy object, never selectable"}
        index_only = {"result_contract": "result-contract/v1", "dispatch_id": "d2", "agent": "explorer",
                      "variant": "v", "result_ref": "r2.json", "acceptance_ref": "a2.json"}
        nested = {"token": "nest", "question_id": "q1", "origin": "nested", "state": STATE_NAME}
        entries = [
            self.record("ok"), dual, legacy_marker, index_only, "free text legacy string",
            self.record("not_accepted", accepted_by="explorer"),
            self.record("other_wf", workflow_id="wf_other"),
            self.record("nest", dispatch=nested),
            self.record("future_marker", context_hub="explorer-evidence/v2"),
        ]
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["ok"], "dual-key, legacy, unaccepted, other-workflow and nested are excluded")

    def test_vp007_phase_metadata_is_irrelevant_and_tester_dispatch_emits_none_by_role(self) -> None:
        baseline = self.run_selector(self.state(self.two()))
        self.assertEqual(self.ids(baseline), ["e1", "e2"])
        phased_entries = []
        for entry in self.two():
            entry = dict(entry, phase="PRE_IMPLEMENT_TESTING")
            entry["dispatch"] = dict(entry["dispatch"], phase="TESTING")
            phased_entries.append(entry)

        def tester_stage_metadata(state: dict) -> None:
            state["testing"]["pre_implementation"] = {"status": "completed", "source_state": "implementation"}
            state["testing"]["cycle"] = 2
            state["metadata"]["additional_context"]["notes"].append("tester stage cycle_token=pre-0123456789")
            state["metadata"]["correlation"] = {"stage": "PRE_IMPLEMENT_TESTING"}

        phased = self.run_selector(self.state(phased_entries, mutate=tester_stage_metadata))
        self.assertEqual(phased.stdout, baseline.stdout, "tester-stage phase metadata must change nothing")
        tester = self.run_selector(self.state(phased_entries, mutate=tester_stage_metadata), role="tester")
        self.assert_no_rows(tester)


# ======================================================================================================== PRE-O-008


class SelectorFreshnessTests(SelectorFixture):
    """VP-008 (REQ-016, REQ-015): stale-source delivery versus unsafe-path exclusion."""

    def row_line(self, result: subprocess.CompletedProcess, rid: str) -> str:
        for item in parse_output(result.stdout):
            if item[0] == "row" and record_id_of(item[1]) == rid:  # type: ignore[arg-type]
                return str(item[2])  # type: ignore[misc]
        self.fail(f"no row for {rid} in {result.stdout!r}")

    def assert_stale(self, line: str, changed: list[str], unaffected: list[str]) -> None:
        # Pinned: the stale annotation sits on the row itself (five cells kept) and names exactly the affected paths.
        self.assertIn("stale_source", line)
        for path in changed:
            self.assertIn(encode_display(path), line)
        for path in unaffected:
            self.assertNotIn(encode_display(path), line)

    def two_with_distinct_citations(self) -> list:
        return [self.record("both"), self.record("only_b", cited=("docs/b.md",))]

    def test_vp008_changed_source_keeps_the_row_labelled_stale_with_exactly_that_path(self) -> None:
        entries = self.two_with_distinct_citations()
        self.write("src/a.py", b"changed bytes\n")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["both", "only_b"])
        self.assert_stale(self.row_line(result, "both"), ["src/a.py"], ["docs/b.md"])
        self.assertEqual(self.row_line(result, "only_b"), expected_rows(self.workflow, ["only_b"]).decode().rstrip("\n"))

    def test_vp008_deleted_source_keeps_the_row_labelled_stale(self) -> None:
        entries = self.two_with_distinct_citations()
        (self.root / "src" / "a.py").unlink()
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["both", "only_b"])
        self.assert_stale(self.row_line(result, "both"), ["src/a.py"], ["docs/b.md"])

    def test_vp008_a_deleted_directory_is_stale_not_unsafe(self) -> None:
        entries = self.two_with_distinct_citations()
        shutil.rmtree(self.root / "docs")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["both", "only_b"])
        self.assert_stale(self.row_line(result, "both"), ["docs/b.md"], ["src/a.py"])
        self.assert_stale(self.row_line(result, "only_b"), ["docs/b.md"], ["src/a.py"])

    def test_vp008_changed_and_deleted_sources_are_both_listed(self) -> None:
        entries = [self.record("both")]
        self.write("src/a.py", b"changed bytes\n")
        (self.root / "docs" / "b.md").unlink()
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["both"])
        self.assert_stale(self.row_line(result, "both"), ["src/a.py", "docs/b.md"], [])

    def test_vp008_unchanged_bytes_are_never_stale_even_when_head_changes(self) -> None:
        entries = self.two()
        state = self.state(entries)
        baseline = self.run_selector(state)
        self.assertEqual(baseline.stdout, expected_rows(self.workflow, ["e1", "e2"]))
        git(self.root, "commit", "-q", "--allow-empty", "-m", "head moves")
        self.write("README.md", b"unrelated change\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "unrelated change")
        self.assertNotEqual(self.head(), entries[0]["head_commit"])
        moved = self.run_selector(state)
        self.assertEqual(moved.stdout, baseline.stdout, "a changed HEAD alone must not filter or stale-label")
        self.assertNotIn(b"stale_source", moved.stdout)

    def test_vp008_tampered_or_missing_handoff_bytes_exclude_the_record_as_not_usable(self) -> None:
        entries = [self.record("ok"), self.record("tampered"), self.record("gone", write=False)]
        self.write(handoff_ref(self.workflow, "tampered"), b"bytes changed after acceptance")
        self.write("src/a.py", b"also changed\n")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["ok"], "tampered/missing handoffs are not usable evidence")
        self.assert_stale(self.row_line(result, "ok"), ["src/a.py"], ["docs/b.md"])
        for rid in ("tampered", "gone"):
            self.assertIn(rid, self.stderr_text(result))
            self.assertNotIn(rid.encode(), result.stdout, "excluded records must not be delivered even as stale")

    def test_vp008_lexically_unsafe_paths_exclude_the_record(self) -> None:
        unsafe = (("absolute", "/etc/passwd"), ("traversal", "../outside.txt"), ("drive", "C:/Windows/win.ini"),
                  ("backslash", "src\\a.py"), ("dot segment", "src/./a.py"), ("empty segment", "src//a.py"))
        for label, path in unsafe:
            with self.subTest(path=label):
                rid = "u_" + label.replace(" ", "_")
                bad = self.record(rid, cited=(), cited_sources=[{"path": path, "sha256": "0" * 64}])
                result = self.run_selector(self.state([self.record("ok"), bad]))
                self.assertEqual(self.ids(result), ["ok"])
                self.assert_skipped_with_diagnostic(result, rid)
        with self.subTest(path="unsafe handoff_ref"):
            bad = self.record("u_ref", handoff_ref="../escape.md")
            result = self.run_selector(self.state([self.record("ok"), bad]))
            self.assertEqual(self.ids(result), ["ok"])
            self.assert_skipped_with_diagnostic(result, "u_ref")

    # ---- real filesystem subcases (Linux non-root for symlink and permission; native Windows for junction) ----

    def make_symlink(self, link: Path, target: Path) -> None:
        try:
            os.symlink(target, link, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"unverified: symlink creation is not permitted in this environment: {exc!r}")

    def make_junction(self, link: Path, target: Path) -> None:
        if os.name != "nt":
            self.skipTest("unverified: real directory junctions exist only on native Windows")
        completed = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True,
                                   text=True, check=False)
        if completed.returncode != 0:
            self.skipTest("unverified: directory junction creation failed (mklink /J): "
                          + (completed.stdout + completed.stderr).strip())
        # Remove the link itself first on cleanup (LIFO) so the temp tree removal never follows the junction.
        self.addCleanup(lambda: os.path.lexists(link) and os.rmdir(link))
        self.assertTrue(getattr(os.lstat(link), "st_file_attributes", 0) & 0x400,
                        "fixture self-check: the junction must be a reparse point")

    def escape_a(self) -> Path:
        self.write("a.py", SOURCES["src/a.py"], root=self.outside)
        return self.outside / "a.py"

    def assert_target_excluded_and_companion_kept(self, entries: list, target: str, companion: str = "ok") -> None:
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), [companion])
        self.assert_skipped_with_diagnostic(result, target)
        self.assertNotIn(target.encode(), result.stdout)

    def test_vp008_source_symlink_escaping_the_root_excludes_the_record(self) -> None:
        entries = [self.record("target", cited=("src/a.py",)), self.record("ok", cited=("docs/b.md",))]
        outside = self.escape_a()
        (self.root / "src" / "a.py").unlink()
        self.make_symlink(self.root / "src" / "a.py", outside)
        self.assert_target_excluded_and_companion_kept(entries, "target")

    def test_vp008_a_symlink_that_stays_inside_the_root_is_unsafe_too(self) -> None:
        entries = [self.record("target", cited=("src/a.py",)), self.record("ok", cited=("docs/b.md",))]
        self.write("alt/a.py", SOURCES["src/a.py"])
        (self.root / "src" / "a.py").unlink()
        self.make_symlink(self.root / "src" / "a.py", self.root / "alt" / "a.py")
        self.assert_target_excluded_and_companion_kept(entries, "target")

    def test_vp008_symlinked_source_ancestor_excludes_the_record(self) -> None:
        entries = [self.record("target", cited=("src/a.py",)), self.record("ok", cited=("docs/b.md",))]
        shutil.move(str(self.root / "src"), str(self.outside / "src"))
        self.make_symlink(self.root / "src", self.outside / "src")
        self.assert_target_excluded_and_companion_kept(entries, "target")

    def test_vp008_deleted_source_under_a_symlinked_ancestor_is_unsafe_not_stale(self) -> None:
        entries = [self.record("target", cited=("src/a.py",)), self.record("ok", cited=("docs/b.md",))]
        shutil.move(str(self.root / "src"), str(self.outside / "src"))
        (self.outside / "src" / "a.py").unlink()
        self.make_symlink(self.root / "src", self.outside / "src")
        self.assert_target_excluded_and_companion_kept(entries, "target")

    def test_vp008_symlinked_handoff_ancestor_excludes_the_record(self) -> None:
        entries = self.two()
        handoffs = self.root / Path(handoff_ref(self.workflow, "e1")).parent
        shutil.move(str(handoffs), str(self.outside / "handoffs"))
        self.make_symlink(handoffs, self.outside / "handoffs")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), [], "every handoff sits below the symlinked ancestor")
        for rid in ("e1", "e2"):
            self.assertIn(rid, self.stderr_text(result))

    def test_vp008_junction_source_ancestor_excludes_the_record_on_windows(self) -> None:
        entries = [self.record("target", cited=("src/a.py",)), self.record("ok", cited=("docs/b.md",))]
        shutil.move(str(self.root / "src"), str(self.outside / "src"))
        self.make_junction(self.root / "src", self.outside / "src")
        self.assert_target_excluded_and_companion_kept(entries, "target")

    def test_vp008_junction_handoff_ancestor_excludes_the_record_on_windows(self) -> None:
        entries = self.two()
        handoffs = self.root / Path(handoff_ref(self.workflow, "e1")).parent
        shutil.move(str(handoffs), str(self.outside / "handoffs"))
        self.make_junction(handoffs, self.outside / "handoffs")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), [])
        for rid in ("e1", "e2"):
            self.assertIn(rid, self.stderr_text(result))

    def unsafe_successor_entries(self) -> list:
        """A is valid and accepted; B is a shape- and relation-valid successor of A whose cited source will be unsafe."""
        return [self.record("pred_ok", cited=("docs/b.md",)),
                self.record("succ_unsafe", supersedes=["pred_ok"], cited=("src/a.py",))]

    def assert_unsafe_successor_suppresses_nothing(self, state: Path) -> None:
        """DEC-010 / VP-007 Revision 3: B is excluded with a diagnostic naming B, and A is still emitted."""
        result = self.run_selector(state)
        self.assertEqual(self.ids(result), ["pred_ok"], "an unusable successor suppresses nothing")
        self.assertEqual(result.stdout, expected_rows(self.workflow, ["pred_ok"]))
        self.assert_skipped_with_diagnostic(result, "succ_unsafe")
        self.assertNotIn(b"succ_unsafe", result.stdout)
        self.assertNotIn("pred_ok", self.stderr_text(result), "usable A must not be reported as skipped")

    def test_vp007_a_successor_with_a_symlink_escaping_source_suppresses_nothing(self) -> None:
        state = self.state(self.unsafe_successor_entries())
        control = self.run_selector(state)
        self.assertEqual(self.ids(control), ["succ_unsafe"], "control: while usable, valid B supersedes A")
        outside = self.escape_a()
        (self.root / "src" / "a.py").unlink()
        self.make_symlink(self.root / "src" / "a.py", outside)
        self.assert_unsafe_successor_suppresses_nothing(state)

    def test_vp007_a_successor_with_a_junction_escaping_source_ancestor_suppresses_nothing_on_windows(self) -> None:
        state = self.state(self.unsafe_successor_entries())
        control = self.run_selector(state)
        self.assertEqual(self.ids(control), ["succ_unsafe"], "control: while usable, valid B supersedes A")
        shutil.move(str(self.root / "src"), str(self.outside / "src"))
        self.make_junction(self.root / "src", self.outside / "src")
        self.assert_unsafe_successor_suppresses_nothing(state)

    def test_vp008_unreadable_in_workspace_source_stays_stale_on_posix(self) -> None:
        if os.name == "nt":
            self.skipTest("unverified: POSIX permission denial cannot be created on native Windows (needs Linux, non-root)")
        entries = self.two_with_distinct_citations()
        target = self.root / "src" / "a.py"
        os.chmod(target, 0)
        self.addCleanup(lambda: os.chmod(target, 0o644))  # runs before the temp-tree cleanup (LIFO)
        try:
            target.read_bytes()
        except OSError:
            pass
        else:
            self.skipTest("unverified: the file is still readable after chmod 000 (running as root or no POSIX modes)")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["both", "only_b"])
        self.assert_stale(self.row_line(result, "both"), ["src/a.py"], ["docs/b.md"])


# ======================================================================================================== PRE-O-009


class SelectorRenderingTests(SelectorFixture):
    """VP-009 (REQ-014, REQ-017, REQ-018): rows, verbatim gaps, warning-only budget and the read-only guarantee."""

    GAPS = (
        "Unicode: caf\u00e9 \u4e2d\u6587 \U0001f600 \u2014 pipes | a | b |\n\nline three  with trailing spaces  ",
        "backticks: ` `` ``` ````` and a fence\n```python\ncode\n```\nend",
        "crlf\r\nline\r\n",
        "| not | a | row |",
        "entities stay raw: &lt; &amp; <b>html</b> & <",
    )

    def warning_lines(self, result: subprocess.CompletedProcess) -> list[str]:
        return [line for line in self.stderr_text(result).splitlines() if "warn" in line.lower()]

    def test_vp009_rows_are_five_conditional_columns_with_the_fixed_purpose_and_exact_bytes(self) -> None:
        result = self.run_selector(self.state(self.two()))
        self.assertEqual(result.stdout, expected_rows(self.workflow, ["e1", "e2"]),
                         "pinned: one-space padded five-cell rows, LF only, no header, no BOM")
        self.assertFalse(result.stdout.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", result.stdout)

    def assert_layout(self, stdout: bytes, ids: list[str], *, gaps: bool) -> None:
        """CR-001 / DEC-004 / DEC-011: all rows contiguous first; one empty line only when gaps follow; no row after a gap."""
        rows = expected_rows(self.workflow, ids)
        self.assertTrue(stdout.startswith(rows), "every row must be a contiguous line at the start of stdout")
        rest = stdout[len(rows):]
        kinds = [item[0] for item in parse_output(stdout)]
        self.assertEqual(kinds[:len(ids)], ["row"] * len(ids))
        self.assertNotIn("row", kinds[len(ids):], "no row line may appear after the table or inside the gap region")
        if not gaps:
            self.assertEqual(rest, b"", "rows-only output has no separator and no trailing empty line")
            return
        self.assertTrue(rest.startswith(b"\n"), "exactly one empty line must follow the last row")
        self.assertNotEqual(rest[1:2], b"\n", "exactly one empty line, not two")
        self.assertTrue(rest.endswith(b"\n"))
        self.assertNotIn("row", [item[0] for item in parse_output(rest[1:])], "gap blocks contain no table rows")

    def test_vp009_producer_gaps_are_byte_for_byte_inside_longer_path_labelled_literal_fences(self) -> None:
        entries = [self.record("g1", gaps=list(self.GAPS)), self.record("g2")]
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["g1", "g2"], "gap text must never create or hide rows")
        self.assert_layout(result.stdout, ["g1", "g2"], gaps=True)
        blocks = gaps_by_record(self.workflow, result.stdout, ["g1", "g2"])
        self.assertEqual([block["content"] for block in blocks["g1"]], list(self.GAPS),
                         "one literal block per gap, in order, content byte-for-byte")
        self.assertEqual(blocks["g2"], [])
        for block, gap in zip(blocks["g1"], self.GAPS):
            self.assertTrue(block["closed"])
            self.assertGreaterEqual(block["fence"], 3)
            self.assertGreater(block["fence"], longest_backtick_run(gap), "fence must exceed every backtick run in the gap")

    def test_vp009_rows_stay_one_contiguous_table_when_a_non_final_record_has_gaps(self) -> None:
        """CR-001 regression: rows first, one empty line, then path-labelled gap blocks in record and gap order."""
        ids = ["t1", "t2", "t3", "t4"]
        first, third = (self.GAPS[0], self.GAPS[1]), (self.GAPS[3], self.GAPS[4])
        entries = [self.record("t1", gaps=list(first)), self.record("t2"),
                   self.record("t3", gaps=list(third)), self.record("t4")]
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ids, "every selected record keeps its row")
        self.assert_layout(result.stdout, ids, gaps=True)
        blocks = gaps_by_record(self.workflow, result.stdout, ids)
        self.assertEqual({rid: [block["content"] for block in found] for rid, found in blocks.items()},
                         {"t1": list(first), "t2": [], "t3": list(third), "t4": []})
        order = [item[1]["label"] for item in parse_output(result.stdout) if item[0] == "gap"]  # type: ignore[index]
        expected = [encode_display(handoff_ref(self.workflow, rid)) for rid in ("t1", "t1", "t3", "t3")]
        self.assertEqual(order, expected, "gap blocks follow record order, then gap order")

    def test_vp009_rows_only_and_empty_outputs_carry_no_separator(self) -> None:
        """CR-001: no gaps -> rows only without a trailing empty line; zero rows -> empty stdout."""
        result = self.run_selector(self.state(self.two()))
        self.assert_layout(result.stdout, ["e1", "e2"], gaps=False)
        self.assertFalse(result.stdout.endswith(b"\n\n"))
        # Gaps of a record that mandatory de-duplication removes must not leave a separator behind.
        entries = [self.record("m1", gaps=list(self.GAPS[:2])), self.record("m2")]
        result = self.run_selector(self.state(entries), mandatory=[handoff_ref(self.workflow, "m1")])
        self.assertEqual(self.ids(result), ["m2"])
        self.assert_layout(result.stdout, ["m2"], gaps=False)
        only = [self.record("m1", gaps=list(self.GAPS[:2]))]
        self.assert_no_rows(self.run_selector(self.state(only), mandatory=[handoff_ref(self.workflow, "m1")]),
                            diagnostic=False)
        self.assert_no_rows(self.run_selector(self.state([])), diagnostic=False)

    def test_vp009_stale_paths_use_display_encoding_without_changing_columns_or_lines(self) -> None:
        names = {"changed": "src/we&ird`name.txt", "kept": "src/keep&me`.txt"}
        encoded = "src/we&amp;ird&#96;name.txt"
        self.assertEqual(encode_display(names["changed"]), encoded)
        self.write(names["changed"], b"before\n")
        self.write(names["kept"], b"stay\n")
        entries = [self.record("enc", cited=("src/a.py", names["changed"], names["kept"]))]
        self.write(names["changed"], b"after\n")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["enc"], "punctuation alone never excludes a safe record")
        self.assertEqual(result.stdout.count(b"\n"), 1, "encoded paths must not add lines")
        line = result.stdout.decode("utf-8")
        self.assertIn("stale_source", line)
        self.assertIn(encoded, line)
        self.assertNotIn("keep", line.replace(handoff_ref(self.workflow, "enc"), ""), "unchanged paths are not listed")
        self.assertEqual(line.count("|"), 6, "five cells only: the encoded path must not add columns")
        self.assertNotRegex(line, r"[<>\r]")
        self.assertNotIn(names["changed"], line, "the raw path text must not appear in the row")

    @unittest.skipIf(os.name == "nt", "unverified: Windows forbids | < > CR LF in file names; run on Linux")
    def test_vp009_every_display_entity_is_applied_to_stale_paths_on_posix(self) -> None:
        name = "src/p|q&r<s>t`u\rv\nw.txt"
        self.write(name, b"before\n")
        entries = [self.record("enc", cited=("src/a.py", name))]
        self.write(name, b"after\n")
        result = self.run_selector(self.state(entries))
        self.assertEqual(self.ids(result), ["enc"])
        self.assertEqual(result.stdout.count(b"\n"), 1, "CR/LF in a path must be entity-encoded, not emitted")
        line = result.stdout.decode("utf-8")
        self.assertEqual(line.count("|"), 6, "the encoded pipe must not add columns")
        self.assertNotRegex(line, r"[<>\r]", "raw angle brackets and CR must not survive")
        self.assertIn("src/p&#124;q&amp;r&lt;s&gt;t&#96;u&#13;v&#10;w.txt", line)

    def fit(self, rows: int, target: int | None, gap_at: int = -1) -> subprocess.CompletedProcess:
        """Run with `rows` records; pad one multibyte-led gap on record `gap_at` until stdout is exactly `target` bytes."""
        entries = [self.record(f"b{index}") for index in range(rows)]
        gapped = entries[gap_at]
        pad = 0
        for _ in range(3):
            entries[gap_at] = dict(gapped, producer_gaps=["\u00e9" * 8 + "x" * pad])
            result = self.run_selector(self.state(list(entries)))
            self.assertEqual(result.returncode, 0, self.stderr_text(result))
            self.assertEqual(len(rows_of(result.stdout)), rows, "every record must be emitted; nothing is truncated")
            if target is None or len(result.stdout) == target:
                return result
            pad += target - len(result.stdout)
            self.assertGreaterEqual(pad, 0, "fixture cannot reach the target size (test artifact error)")
        self.fail(f"could not fit stdout to {target} bytes")

    def test_vp009_the_row_gap_separator_byte_counts_toward_the_2048_byte_budget(self) -> None:
        """CR-001: a non-final record's gap forces the separator; total stdout (separator included) is the budget."""
        ids = [f"b{index}" for index in range(6)]
        for target, warns in ((2048, False), (2049, True)):
            with self.subTest(target=target):
                result = self.fit(6, target, gap_at=0)
                self.assertEqual(len(result.stdout), target)
                self.assert_layout(result.stdout, ids, gaps=True)
                lines = self.warning_lines(result)
                if warns:
                    # Without the one separator byte this output would be exactly 2048 bytes and warn nothing.
                    self.assertEqual(len(lines), 1, lines)
                    self.assertRegex(lines[0], r"(?i)byte")
                else:
                    self.assertEqual(lines, [])

    def test_vp009_six_rows_and_2048_bytes_warn_nothing(self) -> None:
        result = self.fit(6, 2048)
        self.assertEqual(len(result.stdout), 2048)
        self.assertEqual(self.warning_lines(result), [])

    def test_vp009_6_rows_and_2049_bytes_warn_on_bytes_only_and_count_bytes_not_characters(self) -> None:
        result = self.fit(6, 2049)
        self.assertEqual(len(result.stdout), 2049)
        self.assertLessEqual(len(result.stdout.decode("utf-8")), 2048, "precondition: characters stay within 2048")
        lines = self.warning_lines(result)
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"(?i)byte")

    def test_vp009_seven_rows_below_the_byte_cap_warn_on_rows_only(self) -> None:
        result = self.fit(7, None)
        self.assertLess(len(result.stdout), 2048, "precondition: below the byte cap")
        lines = self.warning_lines(result)
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"(?i)row")

    def test_vp009_seven_rows_over_the_byte_cap_warn_independently_on_both_and_truncate_nothing(self) -> None:
        result = self.fit(7, 2100)
        lines = self.warning_lines(result)
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(any(re.search(r"(?i)row", line) for line in lines), lines)
        self.assertTrue(any(re.search(r"(?i)byte", line) for line in lines), lines)
        self.assertEqual(len(result.stdout), 2100)

    def test_vp009_selector_writes_nothing_even_without_dash_b_including_no_bytecode(self) -> None:
        self.require_selector()
        scripts = self.root / ".agents" / "scripts"
        scripts.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self.write(handoff_ref(self.workflow, "pre_existing"), b"already here\n")
        entries = [self.record("g1", gaps=["gap `x`"]), self.record("g2", cited=("docs/b.md",))]
        self.write("docs/b.md", b"changed so a stale row is rendered\n")
        state = self.state(entries)
        result = self.run_selector(state, script=scripts / "select_optional_context.py", bytecode=True)
        self.assertEqual(result.returncode, 0, self.stderr_text(result))
        self.assertEqual(self.ids(result), ["g1", "g2"])
        leftovers = [path for path in self.base.rglob("*") if path.name == "__pycache__" or path.suffix in {".pyc", ".pyo"}]
        self.assertEqual(leftovers, [], "the selector must not create __pycache__ or .pyc files")

    def test_vp009_selector_source_disables_bytecode_before_sibling_imports_and_uses_only_stdlib_or_siblings(self) -> None:
        self.require_selector()
        tree = ast.parse(SELECTOR.read_text(encoding="utf-8"))
        siblings = {path.stem for path in SCRIPTS.glob("*.py")} - {SELECTOR.stem}
        flag_lines = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assign)
                      and any(ast.unparse(target) == "sys.dont_write_bytecode" for target in node.targets)
                      and ast.unparse(node.value) == "True"]
        sibling_lines: list[int] = []
        for node in ast.walk(tree):
            names = [alias.name.split(".")[0] for alias in node.names] if isinstance(node, ast.Import) else (
                [(node.module or "").split(".")[0]] if isinstance(node, ast.ImportFrom) and not node.level else [])
            for name in names:
                if name in siblings:
                    sibling_lines.append(node.lineno)
                else:
                    self.assertIn(name, sys.stdlib_module_names, f"selector imports non-stdlib, non-sibling module {name!r}")
        self.assertTrue(flag_lines, "sys.dont_write_bytecode = True is required (DEC-011)")
        self.assertTrue(sibling_lines, "the selector must reuse the shared record-shape helper from a sibling script")
        self.assertLess(min(flag_lines), min(sibling_lines), "bytecode must be disabled before any sibling import")


if __name__ == "__main__":
    unittest.main()
