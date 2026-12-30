"""Disposable Git worktree and synthetic native records, never installed OMP evidence."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_knowledge_targets import digest_bytes
from knowledge_bootstrap import canonical_bytes
from knowledge_lifecycle import lifecycle_ref

WORKFLOW = "w1"
PREFIX = ".agents/orchestration/runtime/w1-evidence/"
STATE_REF = ".agents/orchestration/runtime/w1.json"
MODEL = "openai-codex/gpt-6-astra"


class NativeEvidenceFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        main = self.folder / "main"
        main.mkdir()
        subprocess.run(["git", "init", "-q", str(main)], check=True)
        (main / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        for ref in (".codex/AGENTS.md", ".claude/CLAUDE.md", "verification.md", "src.py"):
            target = main / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(main), "add", "."], check=True)
        subprocess.run(["git", "-C", str(main), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)
        self.root = self.folder / "linked"
        subprocess.run(["git", "-C", str(main), "worktree", "add", "--detach", str(self.root)],
                       check=True, capture_output=True)
        (self.root / PREFIX).mkdir(parents=True)

    def save(self, ref, value):
        raw = value if isinstance(value, bytes) else canonical_bytes(value)
        target = self.root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def store(self, kind, value):
        return self.save(f"{PREFIX}core-{kind}-{digest_bytes(canonical_bytes(value))}.json", value)

    def state(self):
        return json.loads((self.root / STATE_REF).read_bytes())

    def persist(self, state):
        return self.save(STATE_REF, state)

    def dispatch(self, did, role="tester", phase="PRE_IMPLEMENT_TESTING"):
        return self.store("fixture-dispatch", {"dispatch_id": did, "workflow_id": WORKFLOW,
            "agent": role, "current_state": phase, "receipt_policy": "model-gate/v1",
            "agent_config": {"model": MODEL}})

    def claim_pointer(self, active, boundary):
        return self.store("fixture-claim", {"contract": "knowledge-core-dispatch-claim/v1",
            "workflow_id": WORKFLOW, "boundary": active, "dispatch_id": boundary["dispatch_id"],
            "intent_digest": boundary["intent_digest"]})

    def chain(self, active, boundary, claim, *, status="completed", transcript=None, attempt_id=None):
        did = boundary["dispatch_id"]
        admission_value = {"workflow_id": WORKFLOW, "boundary": active, "claim": claim,
            "dispatch_id": did, "role": boundary["role"], "state": boundary["state"],
            "attempt_id": boundary["attempt_id"] if attempt_id is None else attempt_id,
            "tool_call_id": "call-" + did, "index": 0}
        if status == "vetoed":
            return self.save(lifecycle_ref(WORKFLOW, active, "vetoed"),
                {**admission_value, "contract": "knowledge-core-native-veto/v1", "reason": "fixture veto"})
        admission = self.save(lifecycle_ref(WORKFLOW, active, "admitted"),
            {**admission_value, "contract": "knowledge-core-native-admission/v1"})
        session = self.folder / (did + ".jsonl")
        session.write_bytes(transcript if transcript is not None else self.transcript())
        child = {"child_id": "child-" + did, "session_sha256": digest_bytes(str(session.resolve()).encode())}
        start = self.save(lifecycle_ref(WORKFLOW, active, "started"),
            {"contract": "knowledge-core-native-start/v1", "admission": admission, **child})
        if status != "started":
            self.save(lifecycle_ref(WORKFLOW, active, "terminal"),
                {"contract": "knowledge-core-native-terminal/v1", "admission": admission,
                 "started": start, **child, "status": status})
        return session

    @staticmethod
    def transcript(*, action="write", action_path=None, gate_error=False, late=False):
        def msg(identifier, parent, content):
            return {"type": "message", "id": identifier, "parentId": parent,
                    "message": {"role": "assistant", "provider": "openai-codex",
                                "model": "gpt-6-astra", "content": content}}
        gate = {"type": "toolCall", "id": "read-1", "name": "read", "arguments": {"path": ".codex/AGENTS.md"}}
        work = {"type": "toolCall", "id": "work-1", "name": action,
                "arguments": {"path": action_path or PREFIX + "pre-test-report.md"}}
        result = {"type": "message", "id": "r", "parentId": "g",
                  "message": {"role": "toolResult", "toolCallId": "read-1", "toolName": "read", "isError": gate_error}}
        records = [{"type": "model_change", "id": "m", "parentId": None, "model": MODEL},
                   msg("g", "m", [gate])]
        if late:
            records.extend([msg("w", "g", [work]), {**result, "parentId": "w"}])
        else:
            records.extend([result, msg("w", "r", [work])])
        return ("\n".join(json.dumps(row) for row in records) + "\n").encode()

    def capture(self, active, session, output="observation"):
        from capture_context_observation import capture
        return self.store(output, capture(self.root, WORKFLOW, active, session))
