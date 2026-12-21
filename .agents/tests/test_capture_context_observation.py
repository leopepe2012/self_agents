"""Metadata-only native fallback transcript used by VP-036 and VP-037."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from harness_evidence_fixture import NativeEvidenceFixture, PREFIX, STATE_REF, WORKFLOW, MODEL, SCRIPTS
from check_knowledge_targets import canonical_digest, digest_bytes
from knowledge_lifecycle import lifecycle_ref
from capture_context_observation import analyze
from check_result_contract import Findings, context_findings
from workflow_definition import default_live_enabled


FIXTURE = Path(__file__).parent / "fixtures/context_observation/fallback-gate-session.jsonl"


class ContextObservationFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]

    def test_fixture_omits_message_bodies_and_tool_arguments_other_than_path(self):
        for record in self.records:
            with self.subTest(record=record.get("id")):
                self.assertLessEqual(set(record), {"type", "id", "parentId", "timestamp", "version", "model",
                                                   "provider", "role", "resolvedModelIsFallback", "fallback", "message"})
                message = record.get("message", {})
                self.assertLessEqual(set(message), {"role", "provider", "model", "toolCallId", "toolName", "isError", "content"})
                for part in message.get("content", []):
                    self.assertLessEqual(set(part), {"type", "id", "name", "arguments"})
                    self.assertLessEqual(set(part.get("arguments", {})), {"path"})

    def test_fallback_gate_chronology_matches_native_evidence(self):
        def record(number):
            return self.records[number - 1]

        def call(number, tool, path=None):
            parts = record(number)["message"]["content"]
            return next(part for part in parts if part.get("type") == "toolCall" and part.get("name") == tool
                        and (path is None or part.get("arguments", {}).get("path") == path))

        first = call(27, "read", ".codex/AGENTS.md")
        self.assertEqual(record(34)["message"]["toolCallId"], first["id"])
        self.assertIs(record(34)["message"]["isError"], False)
        self.assertEqual(call(196, "write")["arguments"]["path"].split("/")[-1], "spec.md")
        fallback = record(199)
        self.assertEqual(fallback["type"], "model_change")
        self.assertEqual(fallback["model"], "anthropic/claude-opus-5-5")
        self.assertIs(fallback["resolvedModelIsFallback"], True)
        self.assertIn("usage_limit_reached", fallback["fallback"]["reason"])
        for number in (299, 314, 317):
            self.assertEqual(call(number, "write")["type"], "toolCall")
        late = call(328, "read", ".claude/CLAUDE.md")
        self.assertEqual(record(330)["message"]["toolCallId"], late["id"])
        self.assertIs(record(330)["message"]["isError"], False)


@unittest.skipUnless(default_live_enabled(), "Context observation producer requires active v6")
class ContextObservationProducerTests(NativeEvidenceFixture):
    def prepare_capture(self, transcript, *, status="completed"):
        dispatch = self.dispatch("observe-1")
        boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": WORKFLOW,
            "dispatch": dispatch, "dispatch_id": "observe-1", "role": "tester",
            "state": "PRE_IMPLEMENT_TESTING", "intent_digest": "b"*64,
            "attempt_id": canonical_digest({"workflow_id": WORKFLOW, "dispatch_id": "observe-1"})}
        active = self.store("fixture-observation-boundary", boundary)
        claim = self.claim_pointer(active, boundary)
        self.persist({"workflow_id": WORKFLOW, "execution": {"project_knowledge": {
            "outstanding_boundary": active, "dispatch_claim": claim}}})
        session = self.chain(active, boundary, claim, status=status, transcript=transcript)
        return active, boundary, session

    def cli(self, active, session, name="context"):
        ref = PREFIX + name + ".json"
        proc = subprocess.run([sys.executable, str(SCRIPTS / "capture_context_observation.py"),
            "--root", str(self.root), "--workflow-id", WORKFLOW, "--boundary", active["ref"],
            "--session-file", str(session), "--output", ref], capture_output=True, text=True, encoding="utf-8")
        return proc, json.loads(proc.stdout), ref

    def test_vp036_cli_binds_session_child_owner_and_is_exact_replay(self):
        active, boundary, session = self.prepare_capture(self.transcript())
        proc, value, ref = self.cli(active, session)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(value["verdict"], "evidenced")
        self.assertEqual(value["session_digest"], digest_bytes(session.read_bytes()))
        self.assertEqual(value["final_actual_model"], MODEL)
        before = (self.root / ref).read_bytes()
        self.assertEqual(self.cli(active, session)[0].returncode, 0)
        self.assertEqual((self.root / ref).read_bytes(), before)
        other = self.folder / "other.jsonl"
        other.write_bytes(session.read_bytes())
        proc, error, wrong = self.cli(active, other, "foreign-session")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertTrue(error["refused"])
        self.assertFalse((self.root / wrong).exists())
        terminal = lifecycle_ref(WORKFLOW, active, "terminal")
        changed = json.loads((self.root / terminal).read_bytes())
        self.save(terminal, {**changed, "child_id": "foreign-child"})
        proc, error, wrong = self.cli(active, session, "foreign-child")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse((self.root / wrong).exists())
        self.save(terminal, changed)
        admission = lifecycle_ref(WORKFLOW, active, "admitted")
        admitted = json.loads((self.root / admission).read_bytes())
        # Recreate a consistent chain with another attempt ID; it still cannot
        # stand in for the attempt identity pinned by the boundary.
        self.chain(active, boundary, admitted["claim"], attempt_id="c"*64)
        proc, error, wrong = self.cli(active, session, "foreign-attempt")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse((self.root / wrong).exists())

    def test_vp036_gate_order_failed_result_and_model_diagnostics(self):
        def encode(rows):
            return ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
        rows = [json.loads(line) for line in self.transcript().splitlines()]
        batched = json.loads(json.dumps(rows))
        batched[1]["message"]["content"].extend(batched[3]["message"]["content"])
        batched = batched[:3]
        no_model = json.loads(json.dumps(rows[1:]))
        no_model[0]["parentId"] = None
        for name, raw, verdict, reason in (
            ("valid", self.transcript(), "evidenced", None),
            ("failed-read", self.transcript(gate_error=True), "violated", "gate_read_after_work"),
            ("late-read", self.transcript(late=True), "violated", "gate_read_after_work"),
            ("same-batch", encode(batched), "violated", "gate_read_after_work"),
            ("malformed", b"{bad json", "not_verified", None),
            ("missing-model", encode(no_model), "not_verified", "missing_model"),
        ):
            with self.subTest(name=name):
                result = analyze(self.root, raw)
                self.assertEqual(result["verdict"], verdict, result)
                if reason is not None:
                    self.assertEqual(result["reason"], reason)

    def test_gate_read_path_forms_and_read_only_tool_parity(self):
        """Generic replacement for the retired correction path-parity check: the selected gate counts however its
        path is spelled, a different instruction file never stands in for it, and a read-only listing is task work."""
        import os
        gate = ".codex/AGENTS.md"

        def with_gate_path(value):
            rows = [json.loads(line) for line in self.transcript().splitlines()]
            rows[1]["message"]["content"][0]["arguments"]["path"] = value
            return ("\n".join(json.dumps(row) for row in rows) + "\n").encode()

        spellings = [gate, str(self.root / gate)]
        if os.name == "nt":
            spellings += [gate.replace("/", "\\"), str(self.root / gate).replace("/", "\\")]
        for value in spellings:
            with self.subTest(gate_path=value):
                result = analyze(self.root, with_gate_path(value))
                self.assertEqual(result["verdict"], "evidenced", result)
                self.assertIsNotNone(result["epochs"][0]["gate_read_call"], result)
        for value in (".claude/CLAUDE.md", str(self.root.parent / gate)):
            with self.subTest(wrong_gate_path=value):
                result = analyze(self.root, with_gate_path(value))
                self.assertEqual(result["verdict"], "violated", result)
                self.assertEqual(result["reason"], "gate_read_after_work", result)
        result = analyze(self.root, self.transcript(action="ls", action_path="."))
        self.assertEqual(result["verdict"], "evidenced", result)
        late = analyze(self.root, self.transcript(action="ls", action_path=".", late=True))
        self.assertEqual(late["reason"], "gate_read_after_work", late)

    def test_vp036_fallback_and_abandoned_branch(self):
        def encode(rows):
            return ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
        original = [json.loads(line) for line in self.transcript().splitlines()]
        fallback = {"type": "model_change", "id": "fallback", "parentId": "w",
            "model": "anthropic/claude-opus-5-5", "resolvedModelIsFallback": True,
            "fallback": {"from": MODEL, "reason": "quota"}}
        gate = {"type": "toolCall", "id": "new-gate", "name": "read", "arguments": {"path": ".claude/CLAUDE.md"}}
        work = {"type": "toolCall", "id": "new-work", "name": "write", "arguments": {"path": "src.py"}}
        def msg(identifier, parent, parts):
            return {"type": "message", "id": identifier, "parentId": parent,
                    "message": {"role": "assistant", "provider": "anthropic", "model": "claude-opus-5-5", "content": parts}}
        read = msg("new-read", "fallback", [gate])
        done = {"type": "message", "id": "new-done", "parentId": "new-read",
                "message": {"role": "toolResult", "toolCallId": "new-gate", "toolName": "read", "isError": False}}
        stale = {**original[3], "id": "empty-provider-error", "parentId": "fallback",
                 "message": {**original[3]["message"], "content": []}}
        late = analyze(self.root, encode(original + [fallback, stale, msg("new-action", "empty-provider-error", [work])]))
        nonempty = {**stale, "message": {**stale["message"], "content": [{"type": "text"}]}}
        self.assertEqual(analyze(self.root, encode(original + [fallback, nonempty]))["reason"], "model_mismatch")
        self.assertEqual(late["first_invalid_epoch"], 1)
        valid = analyze(self.root, encode(original + [fallback, read, done, msg("new-action", "new-done", [work])]))
        self.assertEqual(valid["verdict"], "evidenced", valid)
        # Before first tool call, a discarded branch's read is not evidence.
        abandoned = [*original[:3], {**original[3], "parentId": "m"}]
        self.assertEqual(analyze(self.root, encode(abandoned))["reason"], "gate_read_after_work")
        # A fork after actual tool work is ambiguous even if another branch has a gate read.
        ambiguous = [*original, {**original[3], "id": "fork", "parentId": "r",
                                 "message": {**original[3]["message"], "content": [{**original[3]["message"]["content"][0], "id": "fork-work"}]}}]
        self.assertEqual(analyze(self.root, encode(ambiguous))["reason"], "ambiguous_lineage")

    def test_vp037_actual_sanitized_fallback_transcript_and_receipt_rejection(self):
        active, boundary, session = self.prepare_capture(FIXTURE.read_bytes())
        proc, observed, ref = self.cli(active, session)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(observed["verdict"], "violated", observed)
        self.assertEqual(observed["reason"], "gate_read_after_work")
        self.assertEqual(observed["first_invalid_epoch"], 1)
        self.assertEqual(observed["epochs"][0]["gate_read_call"]["record_ordinal"], 26)
        self.assertEqual(observed["epochs"][0]["gate_read_result"]["record_ordinal"], 33)
        self.assertEqual(observed["epochs"][0]["verdict"], "evidenced")
        self.assertEqual(observed["final_actual_model"], "anthropic/claude-opus-5-5")
        self.assertEqual(observed["fallback_chain"][0]["start"], 198)
        self.assertIn("usage_limit_reached", observed["fallback_chain"][0]["reason"])
        from knowledge_core import pointer
        dispatch = pointer(self.root, WORKFLOW, boundary["dispatch"])
        for model, gate in (("anthropic/claude-opus-5-5", ".claude/CLAUDE.md"), (MODEL, ".codex/AGENTS.md")):
            with self.subTest(model=model):
                findings = Findings()
                verdict = context_findings({"context_preflight": {"resolved_model": model,
                    "authoritative_gate": gate}}, dispatch, observed, self.root, findings)
                self.assertEqual(verdict, "violated")
                self.assertEqual(findings.outcome(), "violated")
                self.assertIn("gate_read_after_work", findings.codes())
                if model == MODEL:
                    self.assertIn("gate_selection_mismatch", findings.codes())


    def test_p1_v004_capture_keeps_child_digest_and_refuses_substituted_attempt(self):
        active, session_boundary, session = self.prepare_capture(self.transcript())
        proc, observed, ref = self.cli(active, session)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(observed["verdict"], "evidenced")
        self.assertEqual(observed["session_digest"], digest_bytes(session.read_bytes()))
        terminal = lifecycle_ref(WORKFLOW, active, "terminal")
        original = json.loads((self.root / terminal).read_bytes())
        self.save(terminal, {**original, "child_id": "foreign-child"})
        proc, error, wrong_ref = self.cli(active, session, "foreign-attempt")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse((self.root / wrong_ref).exists())


if __name__ == "__main__":
    unittest.main()
