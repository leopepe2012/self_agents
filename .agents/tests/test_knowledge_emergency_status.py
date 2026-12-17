"""Spec-first emergency snapshot checks; never use operational workflow state."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_emergency_status.py"
GUIDANCE = (
    "Inspect and reconcile; try full core-recovery-status if available. "
    "Involve an operator to establish cessation or isolate. "
    "No dispatch, retry, release, transition or binding bypass."
)
COMMON = {
    "writer_state": "not_assessed",
    "authority": "none",
    "transition_authorized": False,
    "guidance": GUIDANCE,
}

# Separate instrumented execution supplements, never replaces, the real CLI.
AUDIT_RUNNER = r'''
import builtins, contextlib, hashlib, io, json, os, pathlib, sys, sysconfig
script, root, state, second_hex, *invocation_args = sys.argv[1:]
source = pathlib.Path(script).read_bytes()
code = compile(source, script, "exec")
second = bytes.fromhex(second_hex)
canonical = os.path.normcase(os.path.abspath(state))
stdlib = os.path.normcase(sysconfig.get_path("stdlib"))
script_name = os.path.normcase(os.path.abspath(script))
opens, violations = [], []
active = False

def reject(message):
    violations.append(message)
    raise AssertionError(message)

def audit(event, args):
    if not active:
        return
    if event == "open":
        name, mode, flags = args
        if isinstance(name, int):
            reject("unexpected descriptor open")
        name = os.path.normcase(os.path.abspath(os.fsdecode(name)))
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            reject("write open: " + name)
        if name == canonical:
            opens.append(name)
        elif name != script_name and not name.startswith(stdlib + os.sep):
            reject("unrelated read: " + name)
    if event in {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.chmod", "os.chown", "os.truncate", "os.utime", "os.system", "subprocess.Popen", "fcntl.flock", "fcntl.lockf", "msvcrt.locking"}:
        reject("forbidden event: " + event)
    if event == "import" and str(args[0]).startswith(("knowledge_", "check_knowledge", "validate_")):
        reject("runtime import: " + str(args[0]))

original_builtin, original_io = builtins.open, io.open
served = 0

def revision_open(original, file, mode="r", *args, **kwargs):
    global served
    if not isinstance(file, int) and os.path.normcase(os.path.abspath(os.fsdecode(file))) == canonical:
        served += 1
        if served > 1 and second:
            # Supply a second real revision deterministically, without a race.
            opens.append(canonical)
            return io.BytesIO(second) if "b" in mode else io.StringIO(second.decode("utf-8-sig"))
    return original(file, mode, *args, **kwargs)

builtins.open = lambda file, mode="r", *a, **kw: revision_open(original_builtin, file, mode, *a, **kw)
io.open = lambda file, mode="r", *a, **kw: revision_open(original_io, file, mode, *a, **kw)
sys.addaudithook(audit)
sys.argv = [script, *invocation_args]
out, err = io.StringIO(), io.StringIO()
exit_code, error = 0, None
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    active = True
    try:
        exec(code, {"__name__": "__main__", "__file__": script})
    except SystemExit as exc:
        exit_code = exc.code if isinstance(exc.code, int) else 1
    except BaseException as exc:
        error = type(exc).__name__ + ": " + str(exc)
    finally:
        active = False
print(json.dumps({"stdout": out.getvalue(), "stderr": err.getvalue(), "exit_code": exit_code, "error": error, "state_opens": len(opens), "violations": violations}))
'''


def tree_snapshot(root):
    """Record entries without ever walking a symlink or reparse point."""
    result = {}
    def visit(directory):
        for entry in os.scandir(directory):
            path = Path(entry.path)
            metadata = entry.stat(follow_symlinks=False)
            name = path.relative_to(root).as_posix()
            attributes = getattr(metadata, "st_file_attributes", 0)
            if stat.S_ISLNK(metadata.st_mode) or attributes & 0x400:
                result[name] = ("link", os.readlink(path))
            elif stat.S_ISDIR(metadata.st_mode):
                result[name] = ("directory",)
                visit(path)
            elif stat.S_ISREG(metadata.st_mode):
                result[name] = ("file", path.read_bytes())
            else:
                result[name] = ("other", metadata.st_mode)
    visit(root)
    return result


class EmergencySnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="emergency-snapshot-")
        self.addCleanup(self.temporary.cleanup)
        self.sandbox = Path(self.temporary.name)
        self.root = self.sandbox / "checkout"
        self.runtime = self.root / ".agents" / "orchestration" / "runtime"
        self.runtime.mkdir(parents=True)
        self.state = self.runtime / "w.json"
        self.outside = self.sandbox / "outside"
        self.outside.mkdir()
        (self.outside / "canary.json").write_bytes(b"OUTSIDE_SECRET_MUST_NOT_BE_READ")
        (self.runtime / "marker.json").write_bytes(b"MISLEADING_LIVE_MARKER_SECRET")
        self.script = SOURCE
        if SOURCE.is_file():
            self.script = self.sandbox / "standalone" / SOURCE.name
            self.script.parent.mkdir()
            shutil.copyfile(SOURCE, self.script)

    @staticmethod
    def pointer(name="b", digest="a"):
        return {"ref": ".agents/orchestration/runtime/w-evidence/" + name + ".json", "sha256": digest * 64}

    @staticmethod
    def recorded(**overrides):
        result = dict.fromkeys(("current_state", "status", "outstanding_boundary", "expected_review", "dispatch_claim", "active_boundary", "dispatch_id"))
        result["workflow_id"] = "w"
        result.update(overrides)
        return result

    def publish(self, value):
        data = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
        self.state.write_bytes(data)
        return data

    def invoke(self, args=("--workflow-id", "w"), instrument=False, second=b""):
        before = tree_snapshot(self.sandbox)
        command = [sys.executable, "-I", "-B", str(self.script), *args]
        if instrument:
            command = [sys.executable, "-I", "-B", "-c", AUDIT_RUNNER, str(self.script), str(self.root), str(self.state), second.hex(), *args]
        completed = subprocess.run(command, cwd=self.root, input=b"", capture_output=True, timeout=5)
        self.assertEqual(tree_snapshot(self.sandbox), before, "inspection changed fixture entries, links or bytes")
        self.assertEqual(
            completed.stderr, b"",
            "Standalone CLI contract unavailable or emitted stderr at " + str(self.script) + ": " + completed.stderr.decode("utf-8", "replace"),
        )
        self.assertTrue(completed.stdout.endswith(b"\n"), "stdout must be one newline-terminated JSON record")
        self.assertEqual(len(completed.stdout.splitlines()), 1)
        # Assert before decoding so missing/invalid output is a failure, not a harness error.
        try:
            response = json.loads(completed.stdout)
        except (ValueError, UnicodeError) as exc:
            self.fail("CLI did not produce its JSON contract: " + str(exc))
        if instrument:
            self.assertEqual(completed.returncode, 0)
            self.assertIsNone(response["error"])
            self.assertEqual(response["violations"], [])
            return response
        return completed.returncode, response, completed.stdout

    def assert_record(self, data, recorded):
        expected = {**COMMON, "outcome": "recorded_snapshot", "state_sha256": hashlib.sha256(data).hexdigest(), "recorded": recorded}
        code, response, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(response, expected)
        audit = self.invoke(instrument=True)
        self.assertEqual(audit["exit_code"], 0)
        self.assertEqual(audit["stderr"], "")
        self.assertEqual(audit["state_opens"], 1)
        self.assertEqual(json.loads(audit["stdout"]), expected)
        return expected

    def assert_refused(self, code, args=("--workflow-id", "w"), state_opens=0):
        exit_code, response, raw = self.invoke(args)
        self.assertEqual(exit_code, 2)
        self.assertLess(len(raw), 1024)
        self.assertEqual(response, {**COMMON, "outcome": "refused", "code": code})
        audit = self.invoke(args, instrument=True)
        self.assertEqual(audit["exit_code"], 2)
        self.assertEqual(audit["stderr"], "")
        self.assertEqual(audit["state_opens"], state_opens)
        self.assertEqual(json.loads(audit["stdout"]), response)
        print(json.dumps({"refusal_args": list(args), "code": code,
                          "exit_code": exit_code, "output_bytes": len(raw),
                          "state_opens": audit["state_opens"],
                          "violations": audit["violations"]}), file=sys.stderr)

    def test_pre_o_001_named_same_read_snapshot_without_effects(self):
        # Catches normalized/re-read hashes, mixed revisions and runtime coupling.
        boundary, claim = self.pointer(), self.pointer("c", "b")
        value = {"workflow_id": "w", "current_state": "IMPLEMENTATION", "status": "running", "execution": {"project_knowledge": {"outstanding_boundary": boundary, "dispatch_claim": claim}}}
        first = b"\xef\xbb\xbf" + json.dumps(value, indent=2).replace("\n", "\r\n").encode()
        self.publish(first)
        expected = self.assert_record(first, self.recorded(current_state="IMPLEMENTATION", status="running", outstanding_boundary=boundary, dispatch_claim=claim, active_boundary="outstanding_boundary"))
        value["current_state"] = "TESTING"
        second = json.dumps(value).encode()
        audit = self.invoke(instrument=True, second=second)
        self.assertEqual(audit["state_opens"], 1)
        self.assertEqual(json.loads(audit["stdout"]), expected)
        self.publish(second)
        self.assert_record(second, self.recorded(current_state="TESTING", status="running", outstanding_boundary=boundary, dispatch_claim=claim, active_boundary="outstanding_boundary"))

    def test_pre_o_002_preserves_independent_facts_without_authority(self):
        # Catches treating unknown as idle, terminal as success, or competing refs as authority.
        boundary, review, claim = self.pointer(), self.pointer("r", "c"), self.pointer("c", "b")
        self.assert_record(self.publish({"workflow_id": "w"}), self.recorded())
        variants = [
            ({"execution": []}, {}),
            ({"current_state": "COMPLETED", "status": "completed", "execution": {"project_knowledge": {"expected_review": review}}}, {"current_state": "COMPLETED", "status": "completed", "expected_review": review, "active_boundary": "expected_review"}),
            ({"execution": {"project_knowledge": {"dispatch_claim": claim}}}, {"dispatch_claim": claim}),
            ({"execution": {"project_knowledge": {"outstanding_boundary": boundary, "expected_review": review}}}, {"outstanding_boundary": boundary, "expected_review": review}),
            ({"execution": {"project_knowledge": {"outstanding_boundary": boundary, "expected_review": {"bad": "SECRET"}}}}, {"outstanding_boundary": boundary}),
            ({"execution": {"project_knowledge": {"outstanding_boundary": boundary, "dispatch_claim": self.pointer("b", "b"), "expected_review": review}}}, {"expected_review": review}),
            ({"current_state": "../SECRET", "status": "blocked"}, {"status": "blocked"}),
            ({"current_state": "TESTING", "status": "untrusted"}, {"current_state": "TESTING"}),
        ]
        for extra, wanted in variants:
            with self.subTest(extra=extra):
                value = {"workflow_id": "w", "history": ["SECRET"], "dispatch_id": "FAKE", "writer_state": "ceased", **extra}
                self.assert_record(self.publish(value), self.recorded(**wanted))

    def test_pre_o_003_refuses_unsafe_malformed_and_foreign_inputs(self):
        # Catches interpreter exit 2 masquerading as refusal, leaks and path escapes.
        self.publish({"workflow_id": "w"})
        self.assert_refused("usage", ())
        for args in (("--workflow-id", "w", "extra"), ("w", "--workflow-id")):
            with self.subTest(args=args):
                self.assert_refused("usage", args)
        for identifier in ("../x", "back\\slash", "C:secret", "CON.txt", "w.", "x" * 251, "SHORT~1"):
            with self.subTest(identifier=identifier):
                self.assert_refused("unsafe_id", ("--workflow-id", identifier))
        self.state.unlink()
        self.assert_refused("state_unavailable")
        self.state.mkdir()
        self.assert_refused("unsafe_path")
        self.state.rmdir()
        for data in (b"\xffSECRET", b'{"workflow_id":', b'{"workflow_id":"w","nested":{"x":1,"x":2}}', b'{"workflow_id":"w","x":NaN}', b"[]"):
            with self.subTest(data=data):
                self.publish(data)
                self.assert_refused("invalid_state", state_opens=1)
        for value in ({}, {"workflow_id": "W"}, {"workflow_id": 1}):
            with self.subTest(value=value):
                self.publish(value)
                self.assert_refused("identity_mismatch", state_opens=1)
        self.state.unlink()
        try:
            self.state.symlink_to(self.outside / "canary.json")
        except OSError as exc:
            print("PLATFORM LIMITATION: real leaf/ancestor symlink variants unavailable: " + str(exc), file=sys.stderr)
        else:
            try:
                self.assert_refused("unsafe_path")
            finally:
                self.state.unlink()
            shutil.rmtree(self.runtime)
            self.runtime.symlink_to(self.outside, target_is_directory=True)
            try:
                self.assert_refused("unsafe_path")
            finally:
                self.runtime.unlink()
                self.runtime.mkdir()
            print("PLATFORM COVERAGE: real leaf and ancestor symlinks refused", file=sys.stderr)
        if os.name == "nt":
            # Junctions exercise real reparse metadata without symlink privilege.
            # A directory junction at the leaf is not a regular-file symlink.
            (self.outside / "w.json").write_bytes(b'{"workflow_id":"w","status":"completed"}')
            for label, link in (("directory leaf", self.state), ("ancestor", self.runtime)):
                with self.subTest(junction=label):
                    if link == self.runtime:
                        shutil.rmtree(self.runtime)
                    created = subprocess.run(
                        ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(self.outside)],
                        capture_output=True, timeout=5,
                    )
                    self.assertEqual(created.returncode, 0, created.stderr.decode("utf-8", "replace"))
                    try:
                        self.assertTrue(link.lstat().st_file_attributes & 0x400)
                        self.assert_refused("unsafe_path")
                    finally:
                        link.rmdir()
                    print("PLATFORM COVERAGE: real " + label + " junction refused; zero state opens", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
