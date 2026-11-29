"""PRE report grammar diagnostics (PRE-O-013, REQ-009, VP-011): field path and original-document line.

Expected message: 'PRE report <field_path> at line <N>: <reason>' with N the 1-based line of the first offending
line in the ORIGINAL document (after BOM removal, one CRLF = one break), identical for LF, CRLF and BOM variants.
For a nested mapping the offending line is the line that introduces the nested construct (the key line).
"""
import re
import sys
import unittest

from test_check_knowledge_targets import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import CheckError
from knowledge_stage_evidence import pre_projection

PROSE = ["# PRE report", "", "Leading prose before any fence.", ""]
PREFLIGHT = ["```yaml", "context_preflight:", "  status: complete", "  runtime: omp", "```", ""]
HEAD = ["pre_test_report:", "  status: ready", "  cycle_token: pre-0123456789abcdef0123456789abcdef",
        "  pre_test_execution_plan_ref: .agents/orchestration/runtime/wf-x-evidence/pre-test-execution.json",
        "  manifest_ref: .agents/orchestration/runtime/wf-x-evidence/base-spec-manifest.json",
        "  source_snapshot_ref: .agents/orchestration/runtime/wf-x-evidence/pre-baseline.json"]
ROW = ["    - artifact_id: PRE-O-001", "      requirement_or_case_ids: [REQ-001, VP-001]",
       "      observation: passed", "      diagnostic: exact assertion", "      command: run it", "      exit_code: 0"]
TAIL = ["  blockers: []"]


def block(*, head=HEAD, rows=(ROW,), tail=TAIL):
    lines = list(head) + ["  observations:"]
    for row in rows:
        lines += row
    return lines + list(tail)


def document(pre_lines, *, second=None, close=True):
    lines = PROSE + PREFLIGHT + ["```yaml"] + pre_lines + (["```"] if close else [])
    if second is not None:
        lines += ["", "```yaml"] + second + ["```"]
    return lines


def variants(lines):
    text = "\n".join(lines) + "\n"
    return {"LF": text.encode("utf-8"), "CRLF": text.replace("\n", "\r\n").encode("utf-8"),
            "BOM": b"\xef\xbb\xbf" + text.encode("utf-8")}


def line_of(lines, needle, nth=1):
    hits = [i + 1 for i, line in enumerate(lines) if needle in line]
    return hits[nth - 1]


class PreReportDiagnosticsTests(unittest.TestCase):
    def test_valid_report_with_prose_and_preflight_fence_parses(self):
        lines = document(block())
        for name, raw in variants(lines).items():
            with self.subTest(variant=name):
                report = pre_projection(raw)
                self.assertEqual(report["status"], "ready")
                self.assertEqual(len(report["observations"]), 1)

    def assert_diagnostic(self, lines, field, expected_line):
        pattern = re.compile(r"^PRE report " + re.escape(field) + r" at line " + str(expected_line) + ": .+$")
        for name, raw in variants(lines).items():
            with self.subTest(variant=name, field=field):
                with self.assertRaises((CheckError, ValueError)) as caught:
                    pre_projection(raw)
                self.assertRegex(str(caught.exception), pattern)

    def test_flow_map_observation_row(self):
        row = ["    - {artifact_id: PRE-O-001, requirement_or_case_ids: [REQ-001], observation: passed}"]
        lines = document(block(rows=(row,)))
        self.assert_diagnostic(lines, "pre_test_report.observations[0]", line_of(lines, "- {artifact_id"))

    def test_nested_execution_summary_mapping(self):
        row = ROW + ["      execution_summary:", "        - 'nested item'"]
        lines = document(block(rows=(ROW, row)))
        self.assert_diagnostic(lines, "pre_test_report.observations[1].execution_summary",
                               line_of(lines, "execution_summary:"))

    def test_block_scalar(self):
        row = [ROW[0], ROW[1], ROW[2], "      diagnostic: >-", "        folded text", ROW[4], ROW[5]]
        lines = document(block(rows=(row,)))
        self.assert_diagnostic(lines, "pre_test_report.observations[0].diagnostic", line_of(lines, "diagnostic: >-"))

    def test_plain_null_outside_manifest_ref(self):
        head = HEAD[:-1] + ["  source_snapshot_ref: null"]
        lines = document(block(head=head))
        self.assert_diagnostic(lines, "pre_test_report.source_snapshot_ref", line_of(lines, "source_snapshot_ref: null"))

    def test_duplicate_key(self):
        lines = document(block(head=HEAD + ["  status: failed"]))
        self.assert_diagnostic(lines, "pre_test_report.status", line_of(lines, "status: failed"))

    def test_two_pre_blocks_name_document_and_second_fence(self):
        lines = document(block(), second=block())
        self.assert_diagnostic(lines, "pre_test_report", line_of(lines, "```yaml", 3))

    def test_unclosed_fence_names_opening_fence_line(self):
        lines = document(block(), close=False)
        self.assert_diagnostic(lines, "pre_test_report", line_of(lines, "```yaml", 2))


if __name__ == "__main__":
    unittest.main()
