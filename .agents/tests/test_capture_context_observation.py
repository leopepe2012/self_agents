"""Metadata-only native fallback transcript used by VP-036 and VP-037."""
import json
import unittest
from pathlib import Path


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


if __name__ == "__main__":
    unittest.main()
