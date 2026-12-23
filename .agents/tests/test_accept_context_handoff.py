#!/usr/bin/env python3
"""VP-001 (PRE-O-001): real-subprocess tests of the P1 accept helper `accept_context_handoff.py`.

Spec: DEC-001 (record), DEC-002 (trusted tuple), DEC-009 (helper CLI). Every case runs the real CLI against an
isolated temporary Git repository; nothing is mocked and the live workflow state is never touched. The helper
automates formal acceptance checks 2-4 and computes anchors only: receipt, root-call provenance, state
publication, supersession and reconciliation remain manual owner duties and are not asserted here.
"""

from __future__ import annotations

import base64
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
HELPER = REPO_ROOT / ".agents" / "scripts" / "accept_context_handoff.py"
ORCHESTRATION = REPO_ROOT / ".agents" / "orchestration"

WORKFLOW = "wf_hub_fixture"
TOKEN = "exp_001"
QUESTION = "q_paths"
STATE = "CODEBASE_EXPLORATION"
HANDOFF_REF = f".agents/orchestration/runtime/{WORKFLOW}-evidence/handoffs/{TOKEN}.md"
BEGIN = "CONTEXT_HUB_METADATA_BEGIN"
END = "CONTEXT_HUB_METADATA_END"
CITED = {"src/a.py": "print('a')\r\n# caf\u00e9\r\n".encode("utf-8"), "docs/b.md": b"# B\n\x00\xff binary-safe\n"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
         "-C", str(root), *args],
        capture_output=True, text=True, encoding="utf-8", check=True)
    return result.stdout.strip()


class AcceptHandoffFixture(unittest.TestCase):
    """An isolated Git workspace with a known HEAD, two committed cited files and one received handoff."""

    @classmethod
    def setUpClass(cls) -> None:
        # Real runtime validator workspace, shared by the shape-compatibility checks (read-only afterwards).
        from test_check_knowledge_targets import Workspace
        case = unittest.TestCase()
        cls.addClassCleanup(case.doCleanups)
        cls.validator_root = Workspace(case, index=False).root
        with (cls.validator_root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        target = cls.validator_root / ".agents" / "orchestration"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ORCHESTRATION, target, ignore=shutil.ignore_patterns("runtime"))
        (target / "runtime").mkdir()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        git(self.root, "init", "-q")
        for relative, data in CITED.items():
            self.write(relative, data)
        self.write("README.md", b"fixture\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "fixture")
        self.head = git(self.root, "rev-parse", "HEAD")

    # ---- fixture helpers -------------------------------------------------------------------------------------

    def write(self, relative: str, data: bytes) -> str:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return relative

    @staticmethod
    def metadata(**changes) -> dict:
        meta = {"context_hub": "explorer-evidence/v1", "workflow_id": WORKFLOW, "producer_role": "explorer",
                "dispatch": {"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": STATE},
                "cited_paths": list(CITED), "producer_gaps": []}
        meta.update(changes)
        return {key: value for key, value in meta.items() if value is not None}

    @staticmethod
    def block(meta: dict | None = None, raw: str | None = None) -> str:
        body = raw if raw is not None else json.dumps(meta, ensure_ascii=False)
        return f"{BEGIN}\r\n{body}\r\n{END}\r\n"

    @staticmethod
    def handoff(*blocks: str, prefix: str = "") -> bytes:
        text = ("# Explorer handoff\r\nFindings: caf\u00e9 \u2713 \u4e2d\u6587 \U0001f600\r\n"
                "context_preflight:\r\n  status: complete\r\n\r\n") + prefix + "".join(blocks)
        return text.encode("utf-8")

    def stored(self, data: bytes, name: str = "incoming/exp_001.md") -> str:
        return self.write(name, data)

    @staticmethod
    def trusted(**changes) -> str:
        tuple_ = {"workflow_id": WORKFLOW, "producer_role": "explorer",
                  "dispatch": {"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": STATE}}
        tuple_.update(changes)
        return json.dumps({key: value for key, value in tuple_.items() if value is not None})

    def run_helper(self, *argv: str) -> subprocess.CompletedProcess[bytes]:
        self.assertTrue(HELPER.is_file(),
                        "planned_missing_contract: .agents/scripts/accept_context_handoff.py does not exist yet")
        return subprocess.run([sys.executable, str(HELPER), *argv], cwd=REPO_ROOT, capture_output=True, check=False,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def accept(self, handoff_rel: str, tuple_text: str | None = None, root: Path | None = None):
        return self.run_helper("--root", str(root or self.root), "--handoff", handoff_rel,
                               "--dispatch-json", self.trusted() if tuple_text is None else tuple_text)

    def snapshot(self, root: Path | None = None) -> dict[str, bytes]:
        base = root or self.root
        files = {}
        for path in sorted(base.rglob("*")):
            relative = path.relative_to(base).as_posix()
            if relative == ".git" or relative.startswith(".git/"):
                continue
            files[relative] = path.read_bytes() if path.is_file() and not path.is_symlink() else b"<non-file>"
        return files

    def assert_no_candidate(self, result: subprocess.CompletedProcess[bytes], code: int, before: dict) -> None:
        stderr = result.stderr.decode("utf-8", "replace")
        self.assertEqual(result.returncode, code, stderr)
        self.assertEqual(result.stdout.strip(), b"", "stdout must carry no candidate on failure")
        self.assertTrue(stderr.strip(), "a diagnostic is required on stderr")
        self.assertNotIn("Traceback", stderr, "diagnostic must be a handled error, not a crash")
        self.assertEqual(self.snapshot(), before, "failure must not write any file")

    def assert_intake_failure(self, handoff: bytes | None, tuple_text: str | None = None, code: int = 1,
                              name: str = "incoming/exp_001.md") -> None:
        rel = self.stored(handoff, name) if handoff is not None else name
        before = self.snapshot()
        self.assert_no_candidate(self.accept(rel, tuple_text), code, before)

    def expected_record(self, data: bytes, meta: dict) -> dict:
        return {
            "context_hub": "explorer-evidence/v1", "record_id": TOKEN, "workflow_id": WORKFLOW,
            "producer_role": "explorer",
            "dispatch": {"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": STATE},
            "handoff_ref": HANDOFF_REF, "handoff_sha256": sha256(data), "head_commit": self.head,
            "cited_sources": [{"path": path, "sha256": sha256((self.root / path).read_bytes())}
                              for path in meta.get("cited_paths", [])],
            "accepted_by": "orchestrator", "supersedes": [], "producer_gaps": meta.get("producer_gaps", []),
        }

    def accept_ok(self, data: bytes, expected_meta: dict) -> dict:
        rel = self.stored(data)
        before = self.snapshot()
        result = self.accept(rel)
        stderr = result.stderr.decode("utf-8", "replace")
        self.assertEqual(result.returncode, 0, stderr)
        self.assertEqual(self.snapshot(), before, "success must not write any file or state")
        output = json.loads(result.stdout.decode("utf-8"))  # whole stdout is exactly one JSON object
        self.assertEqual(set(output), {"record", "handoff_base64"})
        self.assertEqual(base64.b64decode(output["handoff_base64"], validate=True), data)
        record = output["record"]
        expected = self.expected_record(data, expected_meta)
        record_sorted = dict(record, cited_sources=sorted(record["cited_sources"], key=lambda item: item["path"]))
        expected["cited_sources"] = sorted(expected["cited_sources"], key=lambda item: item["path"])
        self.assertEqual(record_sorted, expected)
        self.assertRegex(record["head_commit"], r"^[0-9a-f]{40}$")
        return record

    def assert_shape_valid_in_real_validator(self, record: dict) -> None:
        template = (self.validator_root / ".agents/orchestration/wf_feature_development/state-model.md").read_text(
            encoding="utf-8")
        state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", template).group(1))
        state["workflow_id"] = record["workflow_id"]
        state["metadata"]["updated_at"] = "2026-11-16T10:00:00+07:00"
        state["metadata"]["raw_context"]["agent_outputs"] = [record]
        from test_runtime_state_schema import materialize_v6_policy
        materialize_v6_policy(self.validator_root, state)
        runtime = self.validator_root / ".agents/orchestration/runtime"
        path = runtime / f"{record['workflow_id']}.json"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(REPO_ROOT / ".agents/scripts/validate_runtime_state.py"), "--root",
             str(self.validator_root), "--state", str(path.relative_to(self.validator_root))],
            cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("Runtime-state validation passed", output)


class AcceptHandoffSuccessTests(AcceptHandoffFixture):
    def test_vp001_matching_tuple_returns_exact_bytes_digests_head_and_shape_valid_record(self) -> None:
        meta = self.metadata(producer_gaps=["unresolved: where is X?"])
        data = self.handoff(self.block(meta))
        record = self.accept_ok(data, meta)
        self.assertEqual(record["handoff_ref"], HANDOFF_REF)
        self.assertEqual(record["accepted_by"], "orchestrator")
        self.assertEqual(record["supersedes"], [])
        self.assert_shape_valid_in_real_validator(record)

    def test_vp001_empty_cited_paths_and_omitted_gaps_become_empty_arrays(self) -> None:
        meta = self.metadata(cited_paths=[], producer_gaps=None)
        record = self.accept_ok(self.handoff(self.block(meta)), {**meta, "cited_paths": [], "producer_gaps": []})
        self.assertEqual((record["cited_sources"], record["producer_gaps"]), ([], []))
        self.assert_shape_valid_in_real_validator(record)

    def test_vp001_producer_gaps_stay_literal_multiline_unicode(self) -> None:
        gaps = ["line one\nline two | `code` \u00e9\u4e2d", "```fence```\r\ncrlf  trailing  "]
        meta = self.metadata(producer_gaps=gaps)
        record = self.accept_ok(self.handoff(self.block(meta)), meta)
        self.assertEqual(record["producer_gaps"], gaps)
        self.assert_shape_valid_in_real_validator(record)

    def test_vp001_producer_supplied_acceptance_fields_cannot_override_the_constructed_record(self) -> None:
        forged = {"accepted_by": "main", "supersedes": ["exp_000"], "handoff_sha256": "0" * 64,
                  "head_commit": "1" * 40, "handoff_ref": "docs/forged.md", "record_id": "forged",
                  "cited_sources": [{"path": "x", "sha256": "2" * 64}]}
        meta = self.metadata(**forged)
        record = self.accept_ok(self.handoff(self.block(meta)), self.metadata())
        self.assert_shape_valid_in_real_validator(record)

    def test_vp001_original_bytes_survive_without_newline_normalization(self) -> None:
        meta = self.metadata()
        variants = {
            "crlf and no trailing newline": self.handoff(self.block(meta)).rstrip(b"\r\n"),
            "lf only": self.handoff(self.block(meta)).replace(b"\r\n", b"\n"),
            "mixed endings with trailing blanks": self.handoff(self.block(meta)).replace(b"\r\n", b"\n", 2) + b"\r\n\r\n",
            "utf-8 bom prefix text": "\ufeff".encode("utf-8") + self.handoff(self.block(meta)),
        }
        for name, data in variants.items():
            with self.subTest(case=name):
                self.accept_ok(data, meta)

    def test_vp001_marker_block_may_be_followed_by_report_text(self) -> None:
        meta = self.metadata()
        data = self.handoff(self.block(meta)) + "\r\nTrailing report text after the block.\r\n".encode("utf-8")
        self.accept_ok(data, meta)


class AcceptHandoffIntakeFailureTests(AcceptHandoffFixture):
    """Optional intake failures: exit 1, stderr diagnostic, no candidate, no writes."""

    def test_vp001_marker_failures_exit_1(self) -> None:
        meta = self.metadata()
        good = self.block(meta)
        cases = {
            "absent markers": self.handoff(prefix="no metadata here\r\n"),
            "duplicate block pairs": self.handoff(good, good),
            "BEGIN without END": self.handoff(f"{BEGIN}\r\n{json.dumps(meta)}\r\n"),
            "END without BEGIN": self.handoff(f"{json.dumps(meta)}\r\n{END}\r\n"),
            "nested BEGIN": self.handoff(f"{BEGIN}\r\n{BEGIN}\r\n{json.dumps(meta)}\r\n{END}\r\n"),
            "END before BEGIN": self.handoff(f"{END}\r\n{BEGIN}\r\n{json.dumps(meta)}\r\n"),
            "markers not standalone": self.handoff(prefix=f"see {BEGIN} {json.dumps(meta)} {END}\r\n"),
            "empty block": self.handoff(f"{BEGIN}\r\n{END}\r\n"),
        }
        for name, data in cases.items():
            with self.subTest(case=name):
                self.assert_intake_failure(data)

    def test_vp001_metadata_json_failures_exit_1(self) -> None:
        meta = self.metadata()
        duplicate_key = json.dumps(meta)[:-1] + ', "workflow_id": "wf_other"}'
        cases = {
            "invalid JSON": self.handoff(self.block(raw="{not json")),
            "array instead of object": self.handoff(self.block(raw=json.dumps([meta]))),
            "scalar instead of object": self.handoff(self.block(raw="42")),
            "duplicate JSON keys": self.handoff(self.block(raw=duplicate_key)),
            "duplicate nested JSON keys": self.handoff(self.block(
                raw=json.dumps(meta).replace('"origin": "root"', '"origin": "root", "origin": "root"'))),
        }
        for name, data in cases.items():
            with self.subTest(case=name):
                self.assert_intake_failure(data)

    def test_vp001_malformed_producer_fields_exit_1(self) -> None:
        cases = {
            "wrong marker value": self.metadata(context_hub="explorer-evidence/v0"),
            "missing marker": self.metadata(context_hub=None),
            "missing workflow_id": self.metadata(workflow_id=None),
            "missing producer_role": self.metadata(producer_role=None),
            "missing dispatch": self.metadata(dispatch=None),
            "dispatch not an object": self.metadata(dispatch="exp_001"),
            "dispatch missing question_id": self.metadata(dispatch={"token": TOKEN, "origin": "root", "state": STATE}),
            "dispatch empty state": self.metadata(
                dispatch={"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": ""}),
            "missing cited_paths": self.metadata(cited_paths=None),
            "cited_paths not a list": self.metadata(cited_paths="src/a.py"),
            "cited path not a string": self.metadata(cited_paths=[7]),
            "producer_gaps not a list": self.metadata(producer_gaps="gap"),
            "producer_gaps with non-string": self.metadata(producer_gaps=["ok", 3]),
        }
        for name, meta in cases.items():
            with self.subTest(case=name):
                self.assert_intake_failure(self.handoff(self.block(meta)))

    def test_vp001_echoed_tuple_mismatches_exit_1(self) -> None:
        d = {"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": STATE}
        cases = {
            "wrong token": self.metadata(dispatch={**d, "token": "exp_002"}),
            "wrong workflow": self.metadata(workflow_id="wf_other"),
            "wrong state": self.metadata(dispatch={**d, "state": "TARGETED_EXPLORATION"}),
            "wrong question": self.metadata(dispatch={**d, "question_id": "q_other"}),
            "wrong role": self.metadata(producer_role="planner"),
            "nested origin echoed": self.metadata(dispatch={**d, "origin": "nested"}),
        }
        for name, meta in cases.items():
            with self.subTest(case=name):
                self.assert_intake_failure(self.handoff(self.block(meta)))

    def test_vp001_cited_path_failures_exit_1(self) -> None:
        self.write("src/dir/placeholder.txt", b"x")
        cases = {
            "missing cited file": ["src/missing.py"],
            "cited path is a directory": ["src/dir"],
            "duplicate cited paths": ["src/a.py", "src/a.py"],
            "duplicate after one valid": ["docs/b.md", "src/a.py", "docs/b.md"],
            "absolute path": [str(self.root / "src/a.py"), ],
            "posix absolute path": ["/src/a.py"],
            "traversal": ["src/../src/a.py"],
            "leading traversal": ["../outside.txt"],
            "dot segment": ["./src/a.py"],
            "drive path": ["C:/Windows/win.ini"],
            "drive-relative path": ["C:src/a.py"],
            "backslash path": ["src\\a.py"],
            "uri path": ["file:///src/a.py"],
            "empty path": [""],
        }
        for name, paths in cases.items():
            with self.subTest(case=name):
                self.assert_intake_failure(self.handoff(self.block(self.metadata(cited_paths=paths))))

    def test_vp001_unreadable_cited_file_exits_1_when_the_platform_can_deny_reads(self) -> None:
        target = self.root / "src/a.py"
        original = target.read_bytes()
        rel = self.stored(self.handoff(self.block(self.metadata())))
        before = self.snapshot()  # taken while every fixture file is still readable
        os.chmod(target, 0)
        try:
            try:
                with open(target, "rb"):
                    pass
            except OSError:
                pass
            else:
                self.skipTest("unverified: this platform/user cannot make a file unreadable (POSIX permissions)")
            result = self.accept(rel)  # real helper while the cited file is unreadable
            stderr = result.stderr.decode("utf-8", "replace")
            self.assertEqual(result.returncode, 1, stderr)
            self.assertEqual(result.stdout.strip(), b"", "stdout must carry no candidate on failure")
            self.assertTrue(stderr.strip(), "a diagnostic is required on stderr")
            self.assertNotIn("Traceback", stderr, "diagnostic must be a handled error, not a crash")
        finally:
            os.chmod(target, 0o666)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(self.snapshot(), before, "failure must not write any file")

    def test_vp001_symlink_cited_paths_exit_1_when_the_platform_can_create_them(self) -> None:
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        secret = Path(outside.name) / "secret.txt"
        secret.write_bytes(b"outside the workspace")
        links = {}
        try:
            os.symlink(secret, self.root / "link_to_outside.txt")
            links["file symlink escaping the root"] = ["link_to_outside.txt"]
            os.symlink(self.root / "src" / "a.py", self.root / "link_inside.py")
            links["file symlink inside the root"] = ["link_inside.py"]
            os.symlink(outside.name, self.root / "link_dir", target_is_directory=True)
            (Path(outside.name) / "x.txt").write_bytes(b"x")
            links["ancestor directory symlink escaping the root"] = ["link_dir/x.txt"]
            os.symlink(self.root / "src", self.root / "link_src", target_is_directory=True)
            links["ancestor directory symlink inside the root"] = ["link_src/a.py"]
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"unverified: symlink/reparse fixtures cannot be created on this platform ({exc})")
        for name, paths in links.items():
            with self.subTest(case=name):
                self.assert_intake_failure(self.handoff(self.block(self.metadata(cited_paths=paths))))

    def test_vp001_invalid_utf8_handoff_exits_1(self) -> None:
        data = self.handoff(self.block(self.metadata()), prefix="").replace(b"Findings:", b"Findings: \xff\xfe")
        self.assert_intake_failure(data)

    def test_vp001_unavailable_head_exits_1(self) -> None:
        meta = self.metadata(cited_paths=[])
        data = self.handoff(self.block(meta))
        for name in ("not a git repository", "repository without commits"):
            with self.subTest(case=name):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                root = Path(tmp.name).resolve()
                if name == "repository without commits":
                    git(root, "init", "-q")
                (root / "incoming").mkdir()
                (root / "incoming/exp_001.md").write_bytes(data)
                before = self.snapshot(root)
                result = self.accept("incoming/exp_001.md", root=root)
                stderr = result.stderr.decode("utf-8", "replace")
                self.assertEqual(result.returncode, 1, stderr)
                self.assertEqual(result.stdout.strip(), b"")
                self.assertTrue(stderr.strip())
                self.assertNotIn("Traceback", stderr)
                self.assertEqual(self.snapshot(root), before)


class AcceptHandoffMalformedInputTests(AcceptHandoffFixture):
    """Malformed CLI or trusted tuple: exit 2, stderr diagnostic, no candidate, no writes."""

    def stored_valid(self) -> str:
        return self.stored(self.handoff(self.block(self.metadata())))

    def test_vp001_malformed_trusted_tuple_exits_2(self) -> None:
        d = {"token": TOKEN, "question_id": QUESTION, "origin": "root", "state": STATE}
        cases = {
            "not JSON": "{not json",
            "empty string": "",
            "array": "[]",
            "scalar": "7",
            "duplicate keys": '{"workflow_id": "a", "workflow_id": "b"}',
            "missing workflow_id": self.trusted(workflow_id=None),
            "missing producer_role": self.trusted(producer_role=None),
            "missing dispatch": self.trusted(dispatch=None),
            "extra top-level key": self.trusted(extra="x"),
            "unsupported role": self.trusted(producer_role="planner"),
            "unsupported origin": self.trusted(dispatch={**d, "origin": "nested"}),
            "unsafe workflow_id": self.trusted(workflow_id="a/b"),
            "unsafe token": self.trusted(dispatch={**d, "token": "bad token!"}),
            "overlong token": self.trusted(dispatch={**d, "token": "x" * 81}),
            "empty question_id": self.trusted(dispatch={**d, "question_id": ""}),
            "empty state": self.trusted(dispatch={**d, "state": ""}),
            "missing dispatch key": self.trusted(dispatch={"token": TOKEN, "origin": "root", "state": STATE}),
            "extra dispatch key": self.trusted(dispatch={**d, "extra": 1}),
            "dispatch not an object": self.trusted(dispatch="exp_001"),
        }
        rel = self.stored_valid()
        for name, tuple_text in cases.items():
            with self.subTest(case=name):
                before = self.snapshot()
                self.assert_no_candidate(self.accept(rel, tuple_text), 2, before)

    def test_vp001_malformed_cli_arguments_exit_2(self) -> None:
        rel = self.stored_valid()
        root, tuple_text = str(self.root), self.trusted()
        cases = {
            "no arguments": [],
            "missing --root": ["--handoff", rel, "--dispatch-json", tuple_text],
            "missing --handoff": ["--root", root, "--dispatch-json", tuple_text],
            "missing --dispatch-json": ["--root", root, "--handoff", rel],
            "unknown option": ["--root", root, "--handoff", rel, "--dispatch-json", tuple_text, "--write"],
            "option without value": ["--root", root, "--handoff", rel, "--dispatch-json"],
        }
        for name, argv in cases.items():
            with self.subTest(case=name):
                before = self.snapshot()
                self.assert_no_candidate(self.run_helper(*argv), 2, before)

    def test_vp001_missing_handoff_file_is_refused_without_candidate(self) -> None:
        # The plan does not pin the exit code for an absent handoff file; either optional-intake (1) or CLI-input (2)
        # is a refusal. The no-candidate, diagnostic and no-write guarantees are what is asserted.
        before = self.snapshot()
        result = self.accept("incoming/absent.md")
        self.assertIn(result.returncode, (1, 2), result.stderr.decode("utf-8", "replace"))
        self.assertEqual(result.stdout.strip(), b"")
        self.assertTrue(result.stderr.strip())
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
