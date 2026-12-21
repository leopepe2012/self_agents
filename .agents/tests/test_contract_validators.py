#!/usr/bin/env python3
"""Regression tests for the repository contract validators."""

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
SCRIPTS_DIR = REPO_ROOT / ".agents" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

FIXTURE_PATHS = (
    ".agents/domain",
    ".agents/agent_instructions",
    ".agents/orchestration",
    ".claude/agents",
    ".claude/hooks/block-recursive-agent.js",
    ".claude/hooks/enforce-agent-boundaries.js",
    ".claude/settings.json",
    ".claude/CLAUDE.md",
    ".codex/agents",
    ".codex/AGENTS.md",
    ".codex/hooks.json",
    ".omp/agents",
    ".omp/extensions/enforce-agent-boundaries.mjs",
    ".omp/AGENTS.md",
    ".omp/config.yml",
)


class ContractValidatorTests(unittest.TestCase):
    def make_fixture(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)

        for relative in FIXTURE_PATHS:
            source = REPO_ROOT / relative
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                # Live workflow runtime/evidence is not contract content and can exceed Windows path limits.
                shutil.copytree(source, target, ignore=shutil.ignore_patterns("runtime"))
            else:
                shutil.copy2(source, target)

        return root

    def run_validator(self, script_name: str, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / script_name),
                "--root",
                str(root),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_validator_passes(self, script_name: str, root: Path, expected: str) -> None:
        result = self.run_validator(script_name, root)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def assert_validator_fails(self, script_name: str, root: Path, expected: str) -> None:
        result = self.run_validator(script_name, root)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def replace_once(self, path: Path, old: str, new: str) -> None:
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"fixture mutation anchor missing in {path}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def remove_state_section(self, path: Path, state: str) -> None:
        text = path.read_text(encoding="utf-8")
        pattern = re.compile(
            rf"^### `{re.escape(state)}`\n[\s\S]*?(?=^### `|^## Transitions)",
            re.MULTILINE,
        )
        updated, count = pattern.subn("", text, count=1)
        self.assertEqual(count, 1, f"state section {state} not found in {path}")
        path.write_text(updated, encoding="utf-8")

    def test_kgf_normative_contract_and_checklist_semantics(self) -> None:
        """VP-016: normative contracts and knowledge docs carry the approved guard semantics."""
        runtime = (REPO_ROOT / ".agents/orchestration/contracts/RUNTIME_CONTRACT.md").read_text(encoding="utf-8")
        runtime_requirements = (
            (r"(?i)worktree_plan|worktree content identity", "content control identity"),
            (r"(?i)staged[^\n]{0,100}control|control[^\n]{0,100}staged", "staged control policy"),
            (r"amend-staging-schedule", "schedule amendment operation"),
            (r"(?i)verification[-_ ]revision", "verification-plan revision evidence"),
            (r"(?i)evidence[- ]bearing", "evidence-bearing case protection"),
            (r"(?i)profile[- ]independent|every (?:scheduled |dispatched )?profile|all profiles"
             r"|refuses an unscheduled pending PRE dispatch",
             "universal scheduled pending guard"),
        )
        for pattern, label in runtime_requirements:
            with self.subTest(contract="RUNTIME_CONTRACT.md", requirement=label):
                self.assertRegex(runtime, pattern, label)
        orchestrator = (REPO_ROOT / ".agents/orchestration/ORCHESTRATOR.md").read_text(encoding="utf-8")
        with self.subTest(contract="ORCHESTRATOR.md", requirement="reserved PRE retries"):
            self.assertRegex(orchestrator,
                             r"(?i)\breserved?\b[^\n]{0,160}(?:PRE|pre[-_ ]test)|(?:PRE|pre[-_ ]test)[^\n]{0,160}\breserved?\b",
                             "checklist reserves PRE retries before approval")
        with self.subTest(contract="ORCHESTRATOR.md", requirement="pre-index reconciliation"):
            self.assertRegex(orchestrator,
                             r"(?i)reconcil[^\n]{0,200}index|index[^\n]{0,200}reconcil",
                             "checklist runs result reconciliation before indexing")
        for relative in (".agents/domain/harness/core-admission.md",
                         ".agents/domain/harness/knowledge-intent-binding.md"):
            with self.subTest(document=relative):
                text = (REPO_ROOT / relative).read_text(encoding="utf-8")
                self.assertIn("2026-12-06-knowledge-guard-fixes", text)
        for script in ("validate_workflow_contracts.py", "validate_runtime_state.py"):
            with self.subTest(validator=script):
                result = self.run_validator(script, REPO_ROOT)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_testing_efficiency_validator_mutations(self) -> None:
        """VP-013: each new structural or marker violation is rejected."""
        markers = {
            ".agents/orchestration/ORCHESTRATOR.md": [
                'A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action"',
                "A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read",
            ],
            ".agents/orchestration/contracts/TESTING_CONTRACT.md": [
                "PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta",
                "Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default",
                "A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable",
            ],
            ".agents/agent_instructions/implementer.md": [
                "Selective feedback: run only the approved manifest commands that cover the behavior you are currently changing",
            ],
            ".agents/orchestration/contracts/RUNTIME_CONTRACT.md": [
                "`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`",
                "a value the runtime cannot supply is recorded as `null`, never `0`",
            ],
        }
        appendices = ("TESTING_APPENDIX_PRE.md", "TESTING_APPENDIX_SCOPED_UNITTEST.md")

        def fixture():
            root = self.make_fixture()
            for relative, strings in markers.items():
                path = root / relative
                text = path.read_text(encoding="utf-8")
                for marker in strings:
                    if marker not in text:
                        text += "\n" + marker + "\n"
                path.write_text(text, encoding="utf-8")
            orch = root / ".agents/orchestration/ORCHESTRATOR.md"
            core = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
            for name in appendices:
                appendix = root / ".agents/orchestration/contracts" / name
                if not appendix.exists():
                    appendix.write_text("# Appendix\n\n**Loading condition:** When applicable.\n\n" +
                                        "Unique appendix content " + name + " " + "x" * 90 + "\n",
                                        encoding="utf-8")
                for path, link in ((orch, f"[{name}](contracts/{name})"),
                                   (core, f"[{name}](./{name})")):
                    text = path.read_text(encoding="utf-8")
                    if name not in text:
                        addition = f"| Appendix | {link} |\n" if path == orch else f"\n{link}\n"
                        path.write_text(text + addition, encoding="utf-8")
            return root

        root = fixture()
        for script, message in (("validate_workflow_contracts.py", "Workflow contract validation passed"),
                                ("validate_agent_contracts.py", "Agent contract validation passed")):
            with self.subTest(mutation="unmutated", script=script):
                self.assert_validator_passes(script, root, message)

        for mutation in ("remove_condition", "double_condition", "remove_row",
                         "remove_link", "duplicate_text"):
            with self.subTest(mutation=mutation):
                root = fixture()
                name = appendices[0]
                appendix = root / ".agents/orchestration/contracts" / name
                orch = root / ".agents/orchestration/ORCHESTRATOR.md"
                core = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
                condition = next(line for line in appendix.read_text(encoding="utf-8").splitlines()
                                 if line.startswith("**Loading condition:**"))
                if mutation == "remove_condition":
                    self.replace_once(appendix, condition, "")
                    fragment = "appendix missing single loading condition"
                elif mutation == "double_condition":
                    self.replace_once(appendix, condition, condition + "\n" + condition)
                    fragment = "appendix missing single loading condition"
                elif mutation == "remove_row":
                    row = next(line for line in orch.read_text(encoding="utf-8").splitlines() if name in line)
                    self.replace_once(orch, row, "")
                    fragment = "appendix must be linked exactly once in the loading table"
                elif mutation == "remove_link":
                    text = core.read_text(encoding="utf-8")
                    link = re.search(r"\[[^\]]+\]\([^)]*" + re.escape(name) + r"[^)]*\)", text)
                    self.assertIsNotNone(link)
                    self.replace_once(core, link.group(), "")
                    fragment = "core contract missing appendix link"
                else:
                    line = next(line for line in appendix.read_text(encoding="utf-8").splitlines()
                                if len(line) >= 80 and line not in core.read_text(encoding="utf-8"))
                    core.write_text(core.read_text(encoding="utf-8") + "\n" + line + "\n", encoding="utf-8")
                    fragment = "appendix duplicates core contract text"
                self.assert_validator_fails("validate_workflow_contracts.py", root, fragment)

        for relative, strings in markers.items():
            for marker in strings:
                with self.subTest(marker=marker):
                    root = fixture()
                    self.replace_once(root / relative, marker, "")
                    script = ("validate_workflow_contracts.py" if relative.endswith("ORCHESTRATOR.md")
                              else "validate_agent_contracts.py")
                    fragment = "missing contract reload rule" if script.startswith("validate_workflow") else marker
                    self.assert_validator_fails(script, root, fragment)

    # Contract slimming PRE baseline (PRE-O-001..003). Expected outcomes come from the approved
    # contract-slimming plan, not from current production behavior.

    CONTRACT_DIR = ".agents/orchestration/contracts"
    # Đợt A (CHG-005/006): RECOVERY stays the one RUNTIME appendix until B replaces it; S, HARNESS and LEGACY are retired
    # together with the earlier B and FLEX owners and must be neither present, required nor linked.
    RECOVERY_APPENDIX = "RUNTIME_APPENDIX_RECOVERY.md"
    RECOVERY_OWNER = "RUNTIME_RECOVERY_CORRECTION.md"
    RETIRED_APPENDICES = ("RUNTIME_APPENDIX_B.md", "RUNTIME_APPENDIX_FLEX.md", "RUNTIME_APPENDIX_S.md",
                          "RUNTIME_APPENDIX_HARNESS.md", "RUNTIME_APPENDIX_LEGACY.md")
    ORCHESTRATOR_REL = ".agents/orchestration/ORCHESTRATOR.md"
    DEFAULT_CORES = ("ORCHESTRATOR.md", "PLANNING_CONTRACT.md", "RUNTIME_CONTRACT.md",
                     "DISPATCH_CONTRACT.md", "TESTING_CONTRACT.md", "RESULT_CONTRACT.md")
    # Frozen step-0 raw byte baselines, in implementation-plan step 5 order.
    LOAD_BASELINES = (64839, 302221, 344766, 351053, 261867)

    def contract_rel(self, name: str) -> str:
        return self.ORCHESTRATOR_REL if name == "ORCHESTRATOR.md" else f"{self.CONTRACT_DIR}/{name}"

    def normalized_contracts(self, root: Path, *names: str) -> str:
        """Whitespace-normalized text of the named files that exist (wrapping must not change meaning)."""
        parts = [(root / self.contract_rel(name)).read_text(encoding="utf-8")
                 for name in names if (root / self.contract_rel(name)).is_file()]
        return re.sub(r"\s+", " ", "\n".join(parts))

    def load_paths(self, root: Path) -> tuple[tuple[str, ...], ...]:
        """The five declared cold-read unions as workspace-relative POSIX paths (the S validation union is retired)."""
        o, p, r, d, t, x = (self.contract_rel(name) for name in self.DEFAULT_CORES)
        return ((o, p),
                (o, p, r, d),
                (o, r, d, t, x, self.contract_rel("TESTING_APPENDIX_PRE.md")),
                (o, r, d, t, x, self.contract_rel("TEST_SCOPE_SELECTOR.md")),
                (o, r, x, self.contract_rel("ADVISOR_RECONCILIATION.md")))

    RETIRED_APPENDIX_LINK = re.compile(r"\]\([^)\s]*RUNTIME_APPENDIX_(?:S|HARNESS|LEGACY|B|FLEX)\.md[^)]*\)")

    def retired_appendix_mentions(self, root: Path) -> list[str]:
        """Workspace-relative files that still name or link a retired appendix.

        Core contracts, the orchestrator guide and the state models must not name one at all; every other reader
        folder the workflow validator checks must not link one (a dead link is a stale appendix reference)."""
        names = "|".join(re.escape(name) for name in self.RETIRED_APPENDICES)
        bare = re.compile(names)
        found = []
        strict = [root / self.ORCHESTRATOR_REL, *sorted((root / self.CONTRACT_DIR).glob("*.md")),
                  *sorted((root / ".agents/orchestration").glob("wf_*/state-model.md"))]
        for path in strict:
            if path.is_file() and bare.search(path.read_text(encoding="utf-8")):
                found.append(path.relative_to(root).as_posix())
        for folder in (".agents/agent_instructions", ".agents/skills", ".omp/agents", ".codex/agents",
                       ".claude/agents", ".agents/maintenance", ".agents/domain"):
            for path in sorted((root / folder).rglob("*.md")):
                if self.RETIRED_APPENDIX_LINK.search(path.read_text(encoding="utf-8")):
                    found.append(path.relative_to(root).as_posix())
        return found

    def fingerprint_bytes(self, root: Path) -> dict[str, int]:
        result = subprocess.run([sys.executable, str(SCRIPTS_DIR / "contract_fingerprints.py"),
                                 "--root", str(root), "--json"],
                                cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return {item["path"]: item["bytes"] for item in json.loads(result.stdout)["files"]}

    def validator_stdout(self, root: Path) -> list[str]:
        result = self.run_validator("validate_workflow_contracts.py", root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.splitlines()

    def test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text(self) -> None:
        """PRE-O-005 / VP-003 and PRE-O-022 / VP-018: general rules stay on the default path, the B owner
        RUNTIME_RECOVERY_CORRECTION.md keeps all three recovery restrictions, and the old RECOVERY, S, HARNESS and
        LEGACY appendices are neither present nor referenced."""
        default = self.normalized_contracts(REPO_ROOT, *self.DEFAULT_CORES)
        general = (
            ("approval: PRE retries reserved before plan approval", r"Reserve PRE retry IDs before plan approval"),
            ("approval: staged schedule amendment wire term", r"`amend-staging-schedule`"),
            ("schedule: pending is never final success", r"Pending is never final TESTING, review or completion success"),
            ("retry: no slot, counter or ceiling reset", r"No slot, counter or retry ceiling resets"),
            ("refusal: unknown or duplicate IDs refuse", r"Unknown IDs, duplicate IDs and partial versioned packages refuse"),
            ("refusal: unresolved tester failures block", r"route to the workflow's `BLOCKED` handling instead of guessing or mutating production code"),
            ("finalization: lost acknowledgment looks up operation before reconciliation",
             r"After a lost acknowledgment, look up the operation before exact reconciliation"),
            ("finalization: unsupported review finalization refused", r"unsupported review (?:or profiled )?finalization is explicitly refused"),
            ("finalization: wire term", r"`finalize-return`"),
        )
        for label, pattern in general:
            with self.subTest(rule=label):
                self.assertRegex(default, pattern, f"{label} must be readable on the default load path")

        # Đợt B: RUNTIME_RECOVERY_CORRECTION.md replaces the old RECOVERY appendix and owns its three restrictions.
        recovery = self.RECOVERY_OWNER
        self.assertTrue((REPO_ROOT / self.contract_rel(recovery)).is_file(), f"{recovery} must own recovery text")
        self.assertFalse((REPO_ROOT / self.contract_rel(self.RECOVERY_APPENDIX)).exists(),
                         f"{self.RECOVERY_APPENDIX} must be absent after Đợt B")
        for retired in self.RETIRED_APPENDICES:
            with self.subTest(retired=retired):
                self.assertFalse((REPO_ROOT / self.contract_rel(retired)).exists(), f"{retired} is retired")
        recovery_text = self.normalized_contracts(REPO_ROOT, recovery)
        self.assertRegex(recovery_text, r"partial record is not rollback authority\.")
        self.assertRegex(recovery_text, r"Do not fabricate a diagnostic, result, acceptance, veto or terminal\.")
        self.assertRegex(recovery_text, r"No stage, scope or retry permission is implied\.")

        # Retired S/Harness identities, writer switches and appendix links must be gone from the load path.
        loaded = self.normalized_contracts(REPO_ROOT, *self.DEFAULT_CORES, recovery)
        for stale in ("`knowledge-core/flex-v2`", "`knowledge-core/harness-v1`", "S_PROFILE_WRITER_ENABLED",
                      "HARNESS_ENROLLMENT_ENABLED", ".s-rollout"):
            with self.subTest(retired_text=stale):
                self.assertNotIn(stale, loaded)
        self.assertEqual(self.retired_appendix_mentions(REPO_ROOT), [],
                         "no contract, guide, state model or reader may name or link a retired appendix")

        # Historical anchors consumers link to stay resolvable in the RUNTIME core.
        runtime = (REPO_ROOT / self.contract_rel("RUNTIME_CONTRACT.md")).read_text(encoding="utf-8")
        slugs = {re.sub(r"[\s]", "-", re.sub(r"[^\w\s-]", "", title.lower()))
                 for title in re.findall(r"^#{1,6}\s+(.+?)\s*$", runtime, re.MULTILINE)}
        slugs |= set(re.findall(r'(?:id="|\{#)([\w-]+)', runtime))
        for anchor in ("metadata-contract", "context-gap-measurement",
                       "content-controls-and-explicitly-approved-revisions", "default-v6-core-lifecycle",
                       "read-only-runtime-exit-inventory"):
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, slugs)

    def test_workflow_validator_rejects_missing_required_appendix_and_displaced_row(self) -> None:
        """PRE-O-002: exact appendix diagnostics for deleted files and a PRE row outside the loading table."""
        pre, scoped, recovery = "TESTING_APPENDIX_PRE.md", "TESTING_APPENDIX_SCOPED_UNITTEST.md", self.RECOVERY_OWNER

        def diagnostic(name: str, message: str) -> str:
            return f"  - {self.CONTRACT_DIR}/{name}: {message}"

        def displace(root: Path, destination: str, pre: str = pre) -> None:
            orch = root / self.ORCHESTRATOR_REL
            row = next((line for line in orch.read_text(encoding="utf-8").splitlines()
                        if line.startswith("|") and f"contracts/{pre})" in line), None)
            self.assertIsNotNone(row, f"loading table must link {pre} exactly once")
            self.replace_once(orch, row + "\n", "")
            tail = (f"\n## Fixture unrelated table\n\n| Topic | Note |\n|---|---|\n"
                    f"| Appendix | [`{pre}`](./contracts/{pre}) |\n") if destination == "table" else \
                   f"\n```text\n{row}\n```\n"
            orch.write_text(orch.read_text(encoding="utf-8") + tail, encoding="utf-8")

        def expect_lines(root: Path, label: str, expected: tuple[str, ...], absent: tuple[str, ...] = ()) -> None:
            result = self.run_validator("validate_workflow_contracts.py", root)
            self.assertEqual(result.returncode, 1, f"{label}: validator must exit 1\n{result.stdout}{result.stderr}")
            lines = result.stderr.splitlines()
            self.assertIn("Workflow contract validation FAILED:", lines, label)
            for line in expected:
                self.assertIn(line, lines, f"{label}: exact diagnostic line missing\n{result.stderr}")
            for line in absent:
                self.assertNotIn(line, lines, f"{label}: generic fault must not replace the specific one")

        self.assert_validator_passes("validate_workflow_contracts.py", self.make_fixture(),
                                     "Workflow contract validation passed")

        for label, deleted in (("delete PRE", (pre,)), ("delete SCOPED", (scoped,)), ("delete all", (pre, scoped)),
                               ("delete RECOVERY", (recovery,))):
            with self.subTest(mutation=label):
                root = self.make_fixture()
                for name in deleted:
                    self.assertTrue((root / self.CONTRACT_DIR / name).is_file(), f"{name} is a required appendix")
                    (root / self.CONTRACT_DIR / name).unlink()
                expect_lines(root, label, tuple(diagnostic(name, "missing required file") for name in deleted))

        for appendix in (pre, recovery):
            generic_missing = diagnostic(appendix, "appendix must be linked exactly once in the loading table: missing")
            for destination, message in (("table", "appendix row outside loading table"),
                                         ("fence", "appendix row in fence")):
                with self.subTest(mutation=f"{appendix} row displaced into {destination}"):
                    root = self.make_fixture()
                    displace(root, destination, appendix)
                    expect_lines(root, f"row in {destination}", (diagnostic(appendix, message),), (generic_missing,))

        with self.subTest(control="retired appendices are neither required nor linked"):
            root = self.make_fixture()
            for name in self.RETIRED_APPENDICES:
                retired = root / self.CONTRACT_DIR / name
                if retired.exists():
                    retired.unlink()
            self.assert_validator_passes("validate_workflow_contracts.py", root,
                                         "Workflow contract validation passed")

        with self.subTest(control="outside-table hold link plus single real row"):
            root = self.make_fixture()
            orch = root / self.ORCHESTRATOR_REL
            orch.write_text(orch.read_text(encoding="utf-8") +
                            f"\nSee also [`{pre}`](./contracts/{pre}) for PRE entry.\n", encoding="utf-8")
            self.assert_validator_passes("validate_workflow_contracts.py", root,
                                         "Workflow contract validation passed")

    LOAD_PATH_IDS = ("selection", "fresh_v6", "pre", "testing", "review")

    def cold_read_lines(self, root: Path, sizes: dict[str, int]) -> list[str]:
        """Expected plan step 5 `cold_read_bytes` lines from independent raw sums (members once, table order)."""
        lines = []
        for path_id, members, baseline in zip(self.LOAD_PATH_IDS, self.load_paths(root), self.LOAD_BASELINES):
            total = sum(sizes[path] for path in members)
            payload = {"path": path_id, "members": list(members), "total": total, "baseline": baseline,
                       "delta": f"{total - baseline:+d}"}
            lines.append("cold_read_bytes " + json.dumps(payload, separators=(",", ":")))
        return lines

    def test_validator_reports_cold_read_bytes_and_warns_without_failing(self) -> None:
        """PRE-O-003: exact cold_read_bytes lines and WARNING lines; growth and coded headings never fail."""
        root = self.make_fixture()
        for retired in self.RETIRED_APPENDICES:
            self.assertFalse((root / self.contract_rel(retired)).exists(), f"{retired} is retired")
        sizes = self.fingerprint_bytes(root)
        for path, size in sizes.items():  # fingerprint bytes are the raw file sizes
            self.assertEqual(size, (root / path).stat().st_size, path)
        clean = self.cold_read_lines(root, sizes)
        out = self.validator_stdout(root)
        success = next(i for i, line in enumerate(out) if line.startswith("Workflow contract validation passed"))
        self.assertEqual(out[success + 1:success + 1 + len(clean)], clean,
                         "five cold_read_bytes lines directly after success")
        for row in out[success + 1:]:
            if row.startswith("cold_read_bytes "):
                self.assertFalse([name for name in self.RETIRED_APPENDICES if name in row], row)

        # Growing DISPATCH moves only the three unions that contain it, each by the added raw bytes.
        dispatch = root / self.contract_rel("DISPATCH_CONTRACT.md")
        member_sets = self.load_paths(root)
        affected = [i for i, members in enumerate(member_sets) if self.contract_rel("DISPATCH_CONTRACT.md") in members]
        self.assertEqual([self.LOAD_PATH_IDS[i] for i in affected], ["fresh_v6", "pre", "testing"])
        added = max(self.LOAD_BASELINES[i] - sum(sizes[p] for p in member_sets[i]) for i in affected) + 2000
        dispatch.write_bytes(dispatch.read_bytes() + b"Growth control filler.\n" * (added // 23 + 1))
        grown_sizes = self.fingerprint_bytes(root)
        delta = grown_sizes[self.contract_rel("DISPATCH_CONTRACT.md")] - sizes[self.contract_rel("DISPATCH_CONTRACT.md")]
        self.assertGreaterEqual(delta, added)
        grown = self.cold_read_lines(root, grown_sizes)
        for index, (before, after) in enumerate(zip(clean, grown)):
            totals = [json.loads(line.split(" ", 1)[1])["total"] for line in (before, after)]
            self.assertEqual(totals[1] - totals[0], delta if index in affected else 0, self.LOAD_PATH_IDS[index])

        out = self.validator_stdout(root)  # exit 0: growth is advisory
        success = next(i for i, line in enumerate(out) if line.startswith("Workflow contract validation passed"))
        self.assertEqual(out[success + 1:success + 1 + len(grown)], grown)
        growth = [f"WARNING cold_read_bytes growth path={path_id} delta={json.loads(line.split(' ', 1)[1])['delta']}"
                  for path_id, line in zip(self.LOAD_PATH_IDS, grown) if json.loads(line.split(" ", 1)[1])["total"]
                  > json.loads(line.split(" ", 1)[1])["baseline"]]
        self.assertTrue({"fresh_v6", "pre", "testing"} <= {line.split()[3][5:] for line in growth})
        self.assertEqual([line for line in out[success + 1:]
                          if line.startswith("WARNING cold_read_bytes") and line.split()[3][5:] in self.LOAD_PATH_IDS],
                         growth)

        # A delivery-code core heading warns by exact line; ordinary terminology does not.
        root = self.make_fixture()
        runtime = root / self.contract_rel("RUNTIME_CONTRACT.md")
        runtime.write_bytes(runtime.read_bytes() +
                            b"\n### Synthetic coded heading (D99)\n\nFixture line.\n\n### Batch-first ordinary heading\n\nFixture line.\n")
        out = self.validator_stdout(root)
        coded = f"WARNING delivery-code core heading {self.contract_rel('RUNTIME_CONTRACT.md')}: Synthetic coded heading (D99)"
        self.assertIn(coded, out)
        self.assertFalse([line for line in out if "Batch-first ordinary heading" in line])
        order = [self.contract_rel(name) for name in ("PLANNING_CONTRACT.md", "RUNTIME_CONTRACT.md", "DISPATCH_CONTRACT.md",
                                                      "TESTING_CONTRACT.md", "RESULT_CONTRACT.md")]
        heading_paths = [line.split(": ", 1)[0].rsplit(" ", 1)[1] for line in out
                         if line.startswith("WARNING delivery-code core heading ")]
        self.assertEqual(heading_paths, sorted(heading_paths, key=order.index), "P/R/D/T/X order")
        first_heading = next(i for i, line in enumerate(out) if line.startswith("WARNING delivery-code core heading "))
        self.assertTrue(all(i < first_heading for i, line in enumerate(out) if line.startswith("WARNING cold_read_bytes")))

    # Agent contract validator.

    def test_agent_contract_validator_accepts_current_contract_tree(self) -> None:
        root = self.make_fixture()
        self.assert_validator_passes(
            "validate_agent_contracts.py",
            root,
            "Agent contract validation passed",
        )

    def test_contract_validator_rejects_missing_domain_link_target(self) -> None:
        root = self.make_fixture()
        (root / ".agents/domain/harness/result-contract-evidence.md").unlink()

        self.assert_validator_fails("validate_workflow_contracts.py", root, "stale contract file link")

    def test_agent_contract_validator_rejects_missing_adapter(self) -> None:
        root = self.make_fixture()
        (root / ".codex/agents/thinker.toml").unlink()

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            ".codex/agents/thinker.toml: missing required file",
        )

    def test_agent_contract_validator_rejects_orphan_adapter(self) -> None:
        root = self.make_fixture()
        orphan = root / ".omp/agents/orphan.md"
        orphan.write_text("---\nname: orphan\n---\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "orphan adapters without canonical roles: ['orphan']",
        )

    def test_agent_contract_validator_rejects_missing_playbook(self) -> None:
        root = self.make_fixture()
        playbook = root / ".agents/agent_instructions/review_playbooks/api.md"
        playbook.unlink()

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "references missing playbook .agents/agent_instructions/review_playbooks/api.md",
        )

    def test_agent_contract_validator_rejects_orphan_playbook(self) -> None:
        root = self.make_fixture()
        orphan = root / ".agents/agent_instructions/review_playbooks/orphan.md"
        orphan.write_text("# orphan playbook\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "playbook is not referenced by any canonical role instruction",
        )

    def test_agent_contract_validator_rejects_read_only_sandbox_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/thinker.toml"
        self.replace_once(
            path,
            'sandbox_mode = "read-only"',
            'sandbox_mode = "workspace-write"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'read-only'",
        )

    def test_agent_contract_validator_rejects_codex_reviewer_write_sandbox(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/code_reviewer.toml"
        self.replace_once(
            path,
            'sandbox_mode = "read-only"',
            'sandbox_mode = "workspace-write"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'read-only'",
        )

    def test_agent_contract_validator_preserves_codex_planner_write_scope(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/planner.toml"
        self.replace_once(
            path,
            'sandbox_mode = "workspace-write"',
            'sandbox_mode = "read-only"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'workspace-write'",
        )

    def test_agent_contract_validator_rejects_omp_return_only_write_tool(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/agents/code_reviewer.md"
        self.replace_once(
            path,
            "  - bash\n  - lsp",
            "  - bash\n  - write\n  - lsp",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "return-only OMP role exposes workspace write tools: ['write']",
        )

    def test_agent_contract_validator_rejects_omp_extension_without_default_factory(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/extensions/enforce-agent-boundaries.mjs"
        self.replace_once(
            path,
            "export default function enforceAgentBoundaries(pi) {",
            "function enforceAgentBoundaries(pi) {",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "OMP boundary extension must default-export a factory function",
        )

    def test_agent_contract_validator_rejects_unwired_omp_boundary_extension(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/config.yml"
        self.replace_once(
            path,
            "./.omp/extensions/enforce-agent-boundaries.mjs",
            "./.omp/extensions/disabled-agent-boundaries.js",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "OMP boundary extension is not wired through project config",
        )

    def test_agent_contract_validator_rejects_read_only_tool_metadata_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/agents/thinker.md"
        self.replace_once(
            path,
            "disallowedTools: Edit, Write, NotebookEdit",
            "disallowedTools: Edit, NotebookEdit",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "read-only role must deny ['Write']",
        )

    def test_agent_contract_validator_rejects_missing_boundary_hook_wiring(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/settings.json"
        self.replace_once(
            path,
            "enforce-agent-boundaries.js",
            "enforce-agent-boundaries-disabled.js",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "read-only boundary hook is not wired under hooks.PreToolUse",
        )

    def test_agent_contract_validator_rejects_missing_repository_hook_target(self) -> None:
        """VP-005: configured repository hook commands must resolve to files."""
        root = self.make_fixture()
        path = root / ".codex/hooks.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("hooks", {})["SessionStart"] = [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": "python .agents/scripts/missing-hook-target.py",
                    }
                ]
            }
        ]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "configured hook command target does not exist",
        )

    def test_worker_role_requires_writable_omp_adapter(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/agents/worker.md"
        self.replace_once(path, "  - edit\n  - write\n", "")
        self.assert_validator_fails("validate_agent_contracts.py", root, "delegated writer missing required tools")

    def test_worker_codex_approval_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/worker.toml"
        self.replace_once(path, 'approval_policy = "on-request"', 'approval_policy = "never"')
        self.assert_validator_fails("validate_agent_contracts.py", root, "delegated writer requires on-request approval")

    # Workflow contract validator.

    def test_preparation_declaration_readiness_and_provenance_policy(self) -> None:
        """VP-PREP-01/02/05/06: pin agent-operated routing, manifest and provenance rules."""
        root = self.make_fixture()
        testing = (root / ".agents/orchestration/contracts/TESTING_CONTRACT.md").read_text(encoding="utf-8")
        dispatch = (root / ".agents/orchestration/contracts/DISPATCH_CONTRACT.md").read_text(encoding="utf-8")
        pre_tester = (root / ".agents/agent_instructions/playbooks/tester/pre_implementation.md").read_text(encoding="utf-8")

        for marker in (
            "valid nonempty `preparation_targets`",
            "Missing legacy declarations and valid empty declarations use PRE only after required cleanup is absent or complete; malformed declarations return for revision rather than silently bypassing preparation.",
            "A neutral scaffold must be valid for its type, non-null/constructor invariants, and declared PRE usage; it must not invent business behavior, use null merely to compile, or manufacture an expected-red runtime failure.",
            "The canonical `<workflow_id>-evidence/codebase-preparation.json` records current plan identity, entries, gaps, zero-entry rationale, and executed compile evidence. Every target is accounted for by an entry, gap, or approved completed reconciliation disposition.",
            "Only a valid current-revision manifest narrows `planned_missing_contract` to declared gaps.",
            "Partial or zero-entry preparation may proceed when each obligation has valid readiness and current compile evidence; runtime errors are failures/blockers, never expected-red.",
            "Replanning preserves ownership/history: cleanup or replacement requires revised approved scope and fresh baseline, manifest, and PRE snapshots.",
            "the orchestrator derives aggregate workflow context from the trustworthy pre-preparation baseline and accepted reports, excluding preexisting/interleaved user work and net reversions.",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, testing)

        self.assertIn("preflight requires current approved target/task references", dispatch)
        self.assertIn("it does not require evidence that cannot exist before dispatch", dispatch)
        self.assertIn("postflight requires current executed compile evidence for the prepared snapshot plus a current manifest accounting for every target", dispatch)
        self.assertIn("Only a genuine legacy/no-preparation route falls back to existing classification", pre_tester)
        self.assertIn("a required or executed preparation with a missing, stale, malformed, or otherwise invalid canonical manifest blocks or repairs before PRE", pre_tester)
        self.assertIn("an empty `preparation_targets` declaration is no-preparation", pre_tester)

    def test_preparation_contract_rejects_pin_owner_slot_guard_and_event_drift(self) -> None:
        """VP-PREP-07: malformed preparation contracts and removed pinned gates fail closed."""
        cases = (
            (
                "owner",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "| `PREPARE_CODEBASE` | `implementer` | — | — |",
                    "| `PREPARE_CODEBASE` | `planner` | — | — |",
                ),
                "PREPARE_CODEBASE must be a non-approval, non-terminal implementer state",
            ),
            (
                "guard",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "_and_compile_evidence_valid",
                    "",
                ),
                "PREPARE_CODEBASE",
            ),
            (
                "slot",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    '"codebase_preparation_manifest": null,\n',
                    "",
                ),
                "artifacts.codebase_preparation_manifest",
            ),
            (
                "event",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "`preparation_blocked`",
                    "`unrecognized_preparation_event`",
                ),
                "PREPARE_CODEBASE",
            ),
            (
                "pinned routing marker",
                "validate_agent_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/contracts/TESTING_CONTRACT.md",
                    "Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation.",
                    "Initial plan approval enters PRE before implementation.",
                ),
                "missing two-phase testing contract marker (VP-002)",
            ),
        )
        for label, script, mutate, diagnostic in cases:
            with self.subTest(label=label):
                root = self.make_fixture()
                mutate(root)
                self.assert_validator_fails(script, root, diagnostic)

    def test_workflow_validator_rejects_inverted_or_contradictory_preparation_guards(self) -> None:
        """Preparation routing requires the exact, non-contradictory predicate on each route."""
        workflows = ("wf_feature_development", "wf_bug_resolving", "wf_quick_update")
        routes = (
            ("PREPARE_CODEBASE", "preparation_targets_declared", "no_preparation_targets_declared"),
            ("PRE_IMPLEMENT_TESTING", "no_preparation_targets_declared", "preparation_targets_declared"),
        )
        for workflow_name in workflows:
            for target, expected, opposite in routes:
                for mutation in ("inverted", "contradictory"):
                    with self.subTest(workflow=workflow_name, target=target, mutation=mutation):
                        root = self.make_fixture()
                        path = root / ".agents" / "orchestration" / workflow_name / "state-model.md"
                        prefix = (
                            "explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_"
                            "knowledge_declaration_valid_and_"
                        )
                        guard = prefix + expected
                        mutated_guard = prefix + opposite if mutation == "inverted" else guard + "_and_" + opposite
                        self.replace_once(
                            path,
                            f"| `PLAN_REVIEW` | `approved` | `{guard}` | `{target}` |",
                            f"| `PLAN_REVIEW` | `approved` | `{mutated_guard}` | `{target}` |",
                        )
                        self.assert_validator_fails(
                            "validate_workflow_contracts.py",
                            root,
                            expected if mutation == "inverted" else opposite,
                        )

    KNOWLEDGE_APPROVAL_PREFIX = "explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_"
    KNOWLEDGE_COMPLETED_GUARDS = {
        "wf_feature_development": "no_blocking_findings_and_completion_artifacts_present",
        "wf_bug_resolving": "expected_behavior_restored_and_no_blocking_findings",
        "wf_quick_update": "approved_expected_behavior_verified_and_no_blocking_findings",
    }

    def test_workflow_validator_requires_each_knowledge_predicate_exactly_once(self) -> None:
        """VP-012: each delivery model needs both predicates exactly once, as `_and_` elements; one mutation at a time."""
        declared = "knowledge_declaration_valid"
        reconciled = "knowledge_targets_reconciled"
        approval_routes = (
            ("PREPARE_CODEBASE", "preparation_targets_declared"),
            ("PRE_IMPLEMENT_TESTING", "no_preparation_targets_declared"),
        )
        for workflow, completed_base in self.KNOWLEDGE_COMPLETED_GUARDS.items():
            for target, preparation in approval_routes:
                guard = f"{self.KNOWLEDGE_APPROVAL_PREFIX}{declared}_and_{preparation}"
                mutations = {
                    "predicate removed": f"{self.KNOWLEDGE_APPROVAL_PREFIX}{preparation}",
                    "element renamed": f"{self.KNOWLEDGE_APPROVAL_PREFIX}not_{declared}_and_{preparation}",
                    "predicate twice": f"{guard}_and_{declared}",
                }
                for label, mutated in mutations.items():
                    with self.subTest(workflow=workflow, row=target, mutation=label):
                        root = self.make_fixture()
                        path = root / ".agents" / "orchestration" / workflow / "state-model.md"
                        self.replace_once(
                            path,
                            f"| `PLAN_REVIEW` | `approved` | `{guard}` | `{target}` |",
                            f"| `PLAN_REVIEW` | `approved` | `{mutated}` | `{target}` |",
                        )
                        self.assert_validator_fails(
                            "validate_workflow_contracts.py", root, f"guard must contain '{declared}' exactly once"
                        )
            with self.subTest(workflow=workflow, row="COMPLETED", mutation="predicate removed"):
                root = self.make_fixture()
                path = root / ".agents" / "orchestration" / workflow / "state-model.md"
                self.replace_once(
                    path,
                    f"| `CODE_REVIEW` | `review_accepted` | `{completed_base}_and_{reconciled}` | `COMPLETED` |",
                    f"| `CODE_REVIEW` | `review_accepted` | `{completed_base}` | `COMPLETED` |",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root, f"guard must contain '{reconciled}' exactly once"
                )

    def test_workflow_validator_forbids_knowledge_predicate_in_code_review_workflow(self) -> None:
        """VP-012: a wf_code_review transition into COMPLETED may not carry knowledge_targets_reconciled."""
        reconciled = "knowledge_targets_reconciled"
        rows = (
            ("DIFF_REVIEW", "no_actionable_findings_and_review_summary_present"),
            ("RE_REVIEW", "accepted_findings_resolved_and_no_blocking_regressions"),
        )
        for source, guard in rows:
            with self.subTest(source=source):
                root = self.make_fixture()
                path = root / ".agents" / "orchestration" / "wf_code_review" / "state-model.md"
                self.replace_once(
                    path,
                    f"| `{source}` | `review_accepted` | `{guard}` | `COMPLETED` |",
                    f"| `{source}` | `review_accepted` | `{guard}_and_{reconciled}` | `COMPLETED` |",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root, f"guard must not contain '{reconciled}'"
                )

    def test_workflow_contract_validator_accepts_current_contract_tree(self) -> None:
        root = self.make_fixture()
        self.assert_validator_passes(
            "validate_workflow_contracts.py",
            root,
            "Workflow contract validation passed",
        )

    def test_workflow_validator_rejects_missing_canonical_testing_contract(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
        path.unlink()

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            ".agents/orchestration/contracts/TESTING_CONTRACT.md: missing required file",
        )

    def test_workflow_validator_rejects_missing_reuse_contract_declarations(self) -> None:
        path = ".agents/orchestration/contracts/TESTING_CONTRACT.md"
        cases = (
            ("freshness_policy", "orchestrator missing reuse/freshness declaration"),
            ("original executed evidence", "orchestrator missing reuse origin declaration"),
            ("Reuse is invalid", "orchestrator missing reuse invalidation declaration"),
        )

        for marker, diagnostic in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                target = root / path
                if marker == "freshness_policy":
                    text = target.read_text(encoding="utf-8")
                    self.assertIn(marker, text)
                    target.write_text(text.replace(marker, ""), encoding="utf-8")
                else:
                    self.replace_once(target, marker, "")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    diagnostic,
                )

    def test_workflow_validator_rejects_missing_mapping_and_handoff_declarations(self) -> None:
        cases = (
            (
                ".agents/agent_instructions/planner.md",
                "verification_mapping:",
                2,
                "missing verification mapping declaration",
            ),
            (
                ".agents/orchestration/contracts/TESTING_CONTRACT.md",
                "verification_handoff:",
                1,
                "orchestrator missing verification handoff declaration",
            ),
        )

        for relative, marker, expected_count, diagnostic in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                path = root / relative
                text = path.read_text(encoding="utf-8")
                self.assertEqual(text.count(marker), expected_count)
                path.write_text(text.replace(marker, "", expected_count), encoding="utf-8")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    diagnostic,
                )

    def test_workflow_validator_rejects_missing_state_section(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.remove_state_section(path, "EVIDENCE_VERIFICATION")

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "states missing detailed sections: ['EVIDENCE_VERIFICATION']",
        )

    def test_workflow_validator_rejects_allowed_event_transition_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "- **Allowed events:** `requirements_ready`, `clarification_needed`, `blocked`, `cancelled`",
            "- **Allowed events:** `requirements_ready`, `clarification_needed`, `blocked`, `cancelled`, `ghost_event`",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "REQUIREMENT_ANALYSIS: allowed events without transitions: ['ghost_event']",
        )

    def test_workflow_validator_rejects_invalid_transition_target(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.replace_once(
            path,
            "| `REVIEW_INTAKE` | `review_scope_ready` | `review_target_and_scope_defined` | `DIFF_REVIEW` |",
            "| `REVIEW_INTAKE` | `review_scope_ready` | `review_target_and_scope_defined` | `MISSING_STATE` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "transition target 'MISSING_STATE' is not a declared state",
        )

    def test_workflow_validator_rejects_unreachable_state(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.replace_once(
            path,
            "| `DIFF_REVIEW` | `uncertain_findings` | `material_findings_require_additional_codebase_evidence` | `EVIDENCE_VERIFICATION` |",
            "| `DIFF_REVIEW` | `uncertain_findings` | `material_findings_require_additional_codebase_evidence` | `DIFF_REVIEW` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "state 'EVIDENCE_VERIFICATION' is unreachable from 'REVIEW_INTAKE'",
        )

    def test_workflow_validator_requires_explicit_user_approval_guard(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "`explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_"
            "knowledge_declaration_valid_and_preparation_targets_declared`",
            "`plan_approval_and_production_and_verification_scope_recorded_and_"
            "knowledge_declaration_valid_and_preparation_targets_declared`",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PLAN_REVIEW/approved must require explicit user approval in the guard",
        )

    def test_workflow_validator_rejects_implementer_bypassing_testing(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "| `IMPLEMENTATION` | `implementation_ready` | `approved_changes_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |",
            "| `IMPLEMENTATION` | `implementation_ready` | `approved_changes_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `CODE_REVIEW` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "implementer-owned IMPLEMENTATION may not transition directly to CODE_REVIEW",
        )

    def test_workflow_validator_rejects_implementation_cancel_without_exact_guard(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "| `IMPLEMENTATION` | `cancelled` | `user_cancelled_at_idle_frontier` | `CANCELLED` |",
            "| `IMPLEMENTATION` | `cancelled` | `user_cancelled` | `CANCELLED` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "IMPLEMENTATION/cancelled requires the user-consented host cancel guard 'user_cancelled_at_idle_frontier' and CANCELLED target",
        )

    def test_workflow_validator_rejects_tests_bypassing_reviewer(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `CODE_REVIEW` |",
            "| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `COMPLETED` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "TESTING/tests_passed must route to a code_reviewer-owned state",
        )

    def test_workflow_validator_requires_test_execution_plan_artifact(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '    "test_execution_plan": null,\n',
            "",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "workflow with tester states must expose artifacts.test_execution_plan",
        )

    def test_workflow_validator_rejects_malformed_runtime_template(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '"status": "running",',
            '"status": "running",,',
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "invalid runtime state template JSON",
        )

    def test_workflow_validator_rejects_inconsistent_runtime_template(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '"active_agent": "req_analyzer",',
            '"active_agent": "planner",',
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "runtime active_agent 'planner' != initial-state agent 'req_analyzer'",
        )

    def test_workflow_validator_rejects_schema_version_other_than_definition_version(self) -> None:
        """State-model schema_version must equal the current workflow definition version."""
        from workflow_definition import CURRENT_DEFINITION_VERSION
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                current = CURRENT_DEFINITION_VERSION
                path = root / ".agents" / "orchestration" / workflow / "state-model.md"
                anchor = f"`schema_version: {current}`"
                self.assertEqual(path.read_text(encoding="utf-8").count(anchor), 1)
                self.mutate_state_model(root, workflow, re.escape(anchor), f"`schema_version: {current - 1}`")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    f"schema_version must equal workflow definition version {current}, got {current - 1}",
                )

    # VP-002..VP-004 (CR-001): each negative fixture mutates one state-model row and is pinned to
    # the validator's row-specific message (validate_workflow_contracts.py), not a broad substring.

    def mutate_state_model(self, root: Path, workflow: str, pattern: str, replacement: str) -> None:
        path = root / ".agents" / "orchestration" / workflow / "state-model.md"
        text = path.read_text(encoding="utf-8")
        new_text, count = re.subn(pattern, replacement, text, count=1)
        self.assertEqual(count, 1, f"fixture mutation anchor missing in {path}")
        path.write_text(new_text, encoding="utf-8")

    PLAN_REVIEW_APPROVED_ROW = (
        r"(\| `PLAN_REVIEW` \| `approved` \| `[^`]*?)(`) \| `PRE_IMPLEMENT_TESTING` \|"
    )
    PLAN_REVIEW_BYPASS_MESSAGE = (
        "PLAN_REVIEW/approved -> IMPLEMENTATION: initial production mutation must follow PRE_IMPLEMENT_TESTING"
    )

    # VP-002: approval cannot bypass PRE_IMPLEMENT_TESTING.

    def test_workflow_validator_rejects_plan_review_approval_bypassing_pre(self) -> None:
        """VP-002: PLAN_REVIEW/approved -> IMPLEMENTATION is rejected in feature, bug and quick."""
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(root, workflow, self.PLAN_REVIEW_APPROVED_ROW, r"\1\2 | `IMPLEMENTATION` |")
                self.assert_validator_fails("validate_workflow_contracts.py", root, self.PLAN_REVIEW_BYPASS_MESSAGE)

    def test_workflow_validator_rejects_zero_obligation_approval_bypassing_pre(self) -> None:
        """VP-002: a PLAN_REVIEW/approved row whose guard contains zero_obligation may not route to IMPLEMENTATION."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            self.PLAN_REVIEW_APPROVED_ROW,
            r"\1_and_zero_obligation_scope_recorded\2 | `IMPLEMENTATION` |",
        )
        self.assert_validator_fails("validate_workflow_contracts.py", root, self.PLAN_REVIEW_BYPASS_MESSAGE)

    def test_workflow_validator_rejects_remediation_approval_to_initial_implementation(self) -> None:
        """Review remediation must use REMEDIATION, not the initial IMPLEMENTATION phase."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_code_review",
            r"(\| `REMEDIATION_APPROVAL` \| `approved` \| `[^`]*production_or_mixed[^`]*` \|) `REMEDIATION` \|",
            r"\1 `IMPLEMENTATION` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "transition target 'IMPLEMENTATION' is not a declared state",
        )

    def test_remediation_approval_requires_authorization_guard(self) -> None:
        """Removing approval authorization must invalidate each remediation route."""
        for workflow, fragment in (
            ("wf_feature_development", "explicit_user_remediation_approval"),
            ("wf_bug_resolving", "explicit_user_remediation_approval"),
            ("wf_quick_update", "explicit_user_remediation_approval"),
            ("wf_code_review", "explicit_user_approval"),
        ):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(
                    root, workflow,
                    rf"(\| `REMEDIATION_APPROVAL` \| `approved` \| `[^`]*?){fragment}",
                    r"\1authorization_removed",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root,
                    "guard must contain",
                )

    def test_review_remediation_requires_scope_containment(self) -> None:
        """Direct review CR cannot silently lose its approved-scope guard."""
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(
                    root, workflow,
                    r"(\| `CODE_REVIEW` \| `findings_found` \| `[^`]*?)approved_production_scope",
                    r"\1unverified_production_scope",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root,
                    "guard must contain 'approved_production_scope'",
                )

    # VP-003: baseline_ready, tests_passed routing and PRE agent ownership.

    def test_workflow_validator_rejects_baseline_ready_from_testing(self) -> None:
        """VP-003: baseline_ready emitted from final TESTING is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `TESTING` \| `tests_passed` \|[^\n]*\n)",
            r"\1| `TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded` | `IMPLEMENTATION` |\n",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "TESTING/baseline_ready: baseline_ready may only be emitted from PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_baseline_ready_to_code_review(self) -> None:
        """VP-003: baseline_ready routed to CODE_REVIEW is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \| `baseline_ready` \| `[^`]*pre_source_is_implementation` \|) `IMPLEMENTATION` \|",
            r"\1 `CODE_REVIEW` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/baseline_ready: baseline_ready must route to an implementer-owned state, got CODE_REVIEW",
        )

    def test_workflow_validator_rejects_tests_passed_from_pre_implement_testing(self) -> None:
        """VP-003: tests_passed must not be emitted from PRE_IMPLEMENT_TESTING."""
        root = self.make_fixture()
        path = root / ".agents" / "orchestration" / "wf_feature_development" / "state-model.md"
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \| `baseline_ready` \|[^\n]*\n)",
            r"\1| `PRE_IMPLEMENT_TESTING` | `tests_passed` | `some_guard` | `CODE_REVIEW` |\n",
        )
        # Also add tests_passed to allowed events so the allowed-events parity check passes.
        text = path.read_text(encoding="utf-8")
        new_text = re.sub(
            r"(### `PRE_IMPLEMENT_TESTING`[\s\S]*?- \*\*Allowed events:\*\*[^\n]*)",
            lambda m: m.group(0) + ", `tests_passed`",
            text,
            count=1,
        )
        path.write_text(new_text, encoding="utf-8")
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/tests_passed: tests_passed may only be emitted from final TESTING, never from PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_pre_implement_testing_with_non_tester_agent(self) -> None:
        """VP-003: PRE_IMPLEMENT_TESTING must be owned by tester; any other agent is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \|) `tester`",
            r"\1 `implementer`",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING must be owned by tester, got 'implementer'",
        )

    # VP-004: required transition rows from PRE_IMPLEMENT_TESTING.

    def test_workflow_validator_rejects_code_review_blocked_missing_resume_pre_testing(self) -> None:
        """VP-004: code_review BLOCKED without the resume_pre_testing row is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_code_review",
            r"\| `BLOCKED` \| `resume_pre_testing` \|[^\n]*\n",
            "",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "missing required transition BLOCKED/resume_pre_testing -> PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_bug_spec_change_missing_planning_mode_guard(self) -> None:
        """VP-004: bug spec_or_scope_change_required guard must include planning_mode."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_bug_resolving",
            r"spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_quick_fix",
            "spec_change_recorded_and_pre_source_is_implementation",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/spec_or_scope_change_required -> QUICK_FIX_PLANNING: "
            "guard must contain 'planning_mode_is_quick_fix'",
        )

    def test_workflow_validator_rejects_bug_provided_plan_missing_planning_mode_recorded(self) -> None:
        """VP-004: bug provided_plan_ready guard must end with _and_planning_mode_recorded."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_bug_resolving",
            r"_and_planning_mode_recorded(` \| `PLAN_REVIEW` \|)",
            r"\1",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "COMPLEXITY_ASSESSMENT/provided_plan_ready -> PLAN_REVIEW: guard must contain 'planning_mode_recorded'",
        )

    def test_workflow_validator_rejects_quick_plan_revision_missing_eligibility_guard(self) -> None:
        """VP-004: quick_update plan_revision_ready guard must include quick_eligibility_holds.

        Targets the plan_revision_ready row (QUICK_PLANNING) specifically, not the first
        occurrence of _and_quick_eligibility_holds which belongs to context_sufficient.
        """
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_quick_update",
            r"(\| `QUICK_PLANNING` \| `plan_revision_ready` \| `[^`]*?)_and_quick_eligibility_holds(`)",
            r"\1\2",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "QUICK_PLANNING/plan_revision_ready -> PRE_IMPLEMENT_TESTING: guard must contain 'quick_eligibility_holds'",
        )

    def test_workflow_validator_rejects_pre_blocker_resumed_via_resume_testing(self) -> None:
        """VP-004: a PRE blocker resumed through resume_testing is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `BLOCKED` \| `resume_testing` \| `[^`]*` \|) `TESTING` \|",
            r"\1 `PRE_IMPLEMENT_TESTING` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "BLOCKED/resume_testing: a PRE blocker may only resume through resume_pre_testing",
        )


    # VP-005: Role contract markers for supplied-plan revision and execute-only feedback.

    def test_agent_contract_validator_rejects_missing_vp005_markers(self) -> None:
        """VP-005: removing any two-phase marker for planner revision or execute-only feedback fails."""
        cases = [
            (".agents/agent_instructions/planner.md",
             "lacks a core requirement, behavior, observable interface, or deterministic expected result must not bypass planner revision",
             "VP-005"),
            (".agents/agent_instructions/planner.md",
             "When compile/build validation alone is sufficient, record `zero_obligation_rationale` instead",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "Approved baseline feedback is execute-only local feedback: re-run exactly the commands listed in the approved `base_spec_test_manifest`",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "Record it under `implementation_feedback` as `[] {artifact_id, command, exit_code, result: passed | failed}`",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "`implementation_feedback` is not final evidence, is not reusable by `TESTING`, and is never copied into `test_report.case_results`",
             "VP-005"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "PRE observations are not final evidence: they raise no final coverage counter and cannot satisfy `tests_passed`",
             "VP-005"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )

    # VP-006: PRE classification contract markers.

    def test_agent_contract_validator_rejects_missing_vp006_markers(self) -> None:
        """VP-006: removing any two-phase marker for PRE observation classification fails."""
        cases = [
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "`expected_red` with reason `behavioral_mismatch`", "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "`expected_red` with reason `planned_missing_contract`", "VP-006"),
            (".agents/orchestration/models/pre-test-report.sample.yaml",
             "observation: expected_red | passed | not_executed | blocked", "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "a narrow readiness exception with a stated reason; `not_executed` creates no pass evidence",
             "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "arbitrary import error, missing tool/service/credential, and harness failure are not red",
             "VP-006"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass",
             "VP-006"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )

    # VP-008: Bounded post-design, amendment/retirement and report field markers.

    def test_agent_contract_validator_rejects_missing_vp008_markers(self) -> None:
        """VP-008: removing any two-phase marker for design budget, stop conditions, or report fields fails."""
        cases = [
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`new_harness_or_dependency` (a new harness, framework, dependency, or integration environment is needed)",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`unverified_behavior_or_consumer` (a new behavior/contract expectation or broader unverified consumer surface appears)",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`second_batch_required` (a second expanding amendment batch is needed)", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`budget_exhausted` (the cycle's finite design budget is used)", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "1. Setup/fixture/adapter change with unchanged behavior and assertions: allowed within approved verification scope",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "Retire a baseline artifact only when its requirement has an approved retirement or another artifact fully replaces its coverage",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "design budget against actual usage with expansion reasons, runner time separately, and residual risks",
             "VP-008"),
            (".agents/orchestration/models/test-report.sample.yaml", "runner_seconds: 0", "VP-008"),
            (".agents/orchestration/models/test-report.sample.yaml",
             "action: kept | updated | added | retired", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "Stop and return `gap_report[] {gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason}`",
             "VP-008"),
            (".agents/agent_instructions/tester.md",
             "Never report `passed` while a mandatory `gap_report` entry is unresolved or a mandatory core obligation lacks a concrete assertion",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "`TESTING` performs one consolidated assessment/amendment batch by default", "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "a mandatory gap blocks completion and routes to `BLOCKED`/planning handling", "VP-008"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )


    # VP-TESTER-MODULAR: execute the guard checks against isolated tampered fixtures.

    def test_tester_modular_profiles_preserve_phase_boundary_and_evidence_gates(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        pre = ".agents/agent_instructions/playbooks/tester/pre_implementation.md"
        final = ".agents/agent_instructions/playbooks/tester/final_testing.md"
        cases = (
            (core, "**Only for orchestrated `PRE_IMPLEMENT_TESTING` and final `TESTING`**",
             "tester core missing mandatory guard"),
            (core, "**No PRE/final execution-plan references, `cycle_token`, liveness sidecar, or test-report slot are required for feasibility**",
             "tester core missing mandatory guard"),
            (core, "**Only on a `PRE_IMPLEMENT_TESTING` or `TESTING` stage dispatch with a `cycle_token`**",
             "tester core missing mandatory guard"),
            (core, "**stable interfaces, separate ownership, and a checked execution snapshot**",
             "tester core missing mandatory guard"),
            (core, "**For every selected final case, verify an explicit `execute` or `reuse` decision",
             "tester core missing mandatory guard"),
            (core, "**A selected required case that cannot execute and has no valid passed reuse evidence makes final `test_report.status: blocked`",
             "tester core missing mandatory guard"),
            (pre, "`pre_classification: expected_red`",
             "tester PRE missing mandatory guard"),
            (pre, "`expected_red_reason: behavioral_mismatch`",
             "tester PRE missing mandatory guard"),
            (pre, "`run_scoped_tests.py`",
             "tester PRE missing mandatory guard"),
            (final, "final adopted scoped execution requires post-run input snapshot validation",
             "tester final missing mandatory guard"),
        )
        for relative, marker, expected_error in cases:
            with self.subTest(path=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_GUARD")
                self.assert_validator_fails("validate_agent_contracts.py", root, expected_error)

    def test_tester_modular_reference_and_report_receipt_are_required(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        model = ".agents/orchestration/models/pre-test-report.sample.yaml"
        for relative, marker, expected_error in (
            (core, "**read in full** `.agents/agent_instructions/playbooks/tester/pre_implementation.md` before PRE actions",
             "tester must load PRE playbook before PRE actions"),
            (core, "**read in full** `.agents/agent_instructions/playbooks/tester/final_testing.md` before final testing actions",
             "tester must load final playbook before final testing actions"),
            (model, "context_preflight:", "PRE report model missing context_preflight:"),
            (model, "bootstrap_gate_sha256:", "PRE report model missing bootstrap_gate_sha256:"),
        ):
            with self.subTest(relative=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_REFERENCE")
                self.assert_validator_fails("validate_agent_contracts.py", root, expected_error)

    def test_tester_phase_resolution_and_handoff_are_mandatory(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        prompt = ".agents/orchestration/contracts/SUBAGENT_TASK_PROMPT_TEMPLATE.md"
        dispatch = ".agents/orchestration/contracts/DISPATCH_CONTRACT.md"
        cases = (
            (core, "## Phase resolution — before loading any phase playbook",
             "tester phase resolution guard missing"),
            (core, "`current_state: PRE_IMPLEMENT_TESTING` → `pre_implementation`",
             "tester phase resolution guard missing"),
            (core, "`current_state: TESTING` → `post_implementation`",
             "tester phase resolution guard missing"),
            (core, "**Never assume `TESTING` because it is the default profile",
             "tester phase resolution guard missing"),
            (core, "a conflicting profile/runtime state",
             "tester phase resolution guard missing"),
            (core, "do not load both phase playbooks as a default",
             "tester phase resolution guard missing"),
            (prompt, "state the exact `current_state: PRE_IMPLEMENT_TESTING` or `current_state: TESTING` from the validated dispatch envelope",
             "tester prompt must communicate the authoritative dispatch phase"),
            (dispatch, "explicitly echo the validated envelope's `current_state`",
             "tester dispatcher must explicitly pass current_state"),
        )
        for relative, marker, error in cases:
            with self.subTest(path=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_PHASE_RULE")
                self.assert_validator_fails("validate_agent_contracts.py", root, error)

    def test_tester_final_playbook_rejects_pre_only_evidence_rules(self) -> None:
        root = self.make_fixture()
        target = root / ".agents/agent_instructions/playbooks/tester/final_testing.md"
        with target.open("a", encoding="utf-8") as handle:
            handle.write("\n`pre_classification: expected_red`\n")
        self.assert_validator_fails(
            "validate_agent_contracts.py", root,
            "PRE-only scoped classification must live in PRE playbook",
        )

    # VP-014: knowledge wording in contracts, role files, policy and skill, as text on the real files.
    KNOWLEDGE_TEXT_LITERALS = (
        (".agents/orchestration/contracts/PLANNING_CONTRACT.md", (
            "knowledge_targets", "no_knowledge_rationale", "no_behavior_change", "no_capability",
            "docs_still_accurate", "unmapped", ".agents/domain/index.md", "check_knowledge_targets.py plan")),
        (".agents/agent_instructions/planner.md", ("knowledge_targets", "check_knowledge_targets.py stale")),
        (".agents/orchestration/contracts/RESULT_CONTRACT.md", ("check_knowledge_targets.py result",)),
        (".agents/agent_instructions/implementer.md", ("knowledge_targets", "project-knowledge")),
        (".agents/orchestration/wf_feature_development/state-model.md", (
            "knowledge_declaration_valid", "knowledge_targets_reconciled")),
        (".agents/orchestration/wf_bug_resolving/state-model.md", (
            "knowledge_declaration_valid", "knowledge_targets_reconciled")),
        (".agents/orchestration/wf_quick_update/state-model.md", (
            "knowledge_declaration_valid", "knowledge_targets_reconciled")),
        (".agents/agent_instructions/code_reviewer.md", ("no_knowledge_rationale",)),
        (".agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md", (".agents/domain/index.md",)),
        (".agents/skills/self/project-knowledge/SKILL.md", ("| Capability | Doc | Sources |",)),
    )
    KNOWLEDGE_PRIMARY_REVIEW_FILES = (
        ".agents/agent_instructions/code_reviewer.md",
        ".agents/orchestration/contracts/DISPATCH_CONTRACT.md",
        ".agents/orchestration/wf_code_review/WORKFLOW.md",
    )

    def markdown_section(self, text: str, heading: str) -> str:
        """Body of the section whose heading line is `heading`, up to the next heading of the same or a higher level."""
        lines = text.splitlines()
        start = next((i for i, line in enumerate(lines) if line.strip() == heading), None)
        self.assertIsNotNone(start, f"section {heading!r} not found")
        level = len(heading) - len(heading.lstrip("#"))
        end = len(lines)
        for i in range(start + 1, len(lines)):
            stripped = lines[i].lstrip("#")
            if lines[i].startswith("#") and stripped.startswith(" ") and len(lines[i]) - len(stripped) <= level:
                end = i
                break
        return "\n".join(lines[start + 1:end])

    def test_vp014_knowledge_contract_and_role_text_literals(self) -> None:
        """VP-014: every approved literal is present in its contract, role, policy or skill file."""
        for relative, literals in self.KNOWLEDGE_TEXT_LITERALS:
            path = REPO_ROOT / relative
            with self.subTest(file=relative, literal="the file exists"):
                self.assertTrue(path.is_file(), f"{relative} must exist")
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for literal in literals:
                with self.subTest(file=relative, literal=literal):
                    self.assertIn(literal, text)
        for relative in self.KNOWLEDGE_PRIMARY_REVIEW_FILES:
            with self.subTest(file=relative, literal="line with .agents/domain/ and primary"):
                text = (REPO_ROOT / relative).read_text(encoding="utf-8")
                self.assertTrue(
                    any(".agents/domain/" in line and "primary" in line for line in text.splitlines()),
                    f"{relative} needs one line naming .agents/domain/ as a primary review target",
                )

    def test_vp014_project_knowledge_skill_has_frontmatter(self) -> None:
        """VP-014: the skill starts with a frontmatter block holding name: project-knowledge and a nonblank description."""
        skill = REPO_ROOT / ".agents/skills/self/project-knowledge/SKILL.md"
        self.assertTrue(skill.is_file(), "the project-knowledge skill file must exist")
        text = skill.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertEqual(lines[0].strip(), "---", "the skill must start with a frontmatter block")
        closing = next((i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        self.assertIsNotNone(closing, "the frontmatter block must be closed")
        frontmatter = lines[1:closing]
        self.assertIn("name: project-knowledge", [line.strip() for line in frontmatter])
        descriptions = [line.split(":", 1)[1].strip() for line in frontmatter if line.startswith("description:")]
        self.assertEqual(len(descriptions), 1)
        self.assertTrue(descriptions[0].strip("\"'>|- "), "description must not be blank")

    def test_vp014_testing_contract_documents_current_version_without_micro_tier_exemption(self) -> None:
        """Migration text retains historical v5 wording; the micro-tier section has no knowledge exemption."""
        from workflow_definition import CURRENT_DEFINITION_VERSION
        text = (REPO_ROOT / ".agents/orchestration/contracts/TESTING_CONTRACT.md").read_text(encoding="utf-8")
        migration = self.markdown_section(text, "### Definition-version resume and migration")
        for literal in (f"current version is `{CURRENT_DEFINITION_VERSION}`", "workflow_definition_version: 5", "definition_migrated"):
            with self.subTest(section="migration", literal=literal):
                self.assertIn(literal, migration)
        self.assertNotIn("workflow_definition_version: 4", text)
        micro = self.markdown_section(text, "### Micro-tier testing cycle").lower()
        for literal in (".agents/domain", "knowledge"):
            with self.subTest(section="micro-tier", literal=literal):
                self.assertNotIn(literal, micro)


class ContextHubProcedureContractTests(unittest.TestCase):
    """VP-004 (REQ-020, REQ-021, REQ-008): text obligations of the P1 gap/fallback and reconciliation procedure.

    These assert that the canonical contract states each approved obligation; they do not demonstrate live
    classification accuracy, which stays a manual procedural replay.
    """

    CONTRACT = REPO_ROOT / ".agents/orchestration/contracts/RUNTIME_CONTRACT.md"

    def section(self, heading: str) -> str:
        text = self.CONTRACT.read_text(encoding="utf-8")
        match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
        self.assertIsNotNone(match, f"RUNTIME_CONTRACT.md has no '## {heading}' section")
        return match.group(1)

    def test_vp004_metadata_section_defines_gap_and_fallback_lines(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertIn("context-gaps.jsonl", metadata)
        self.assertIn("<workflow_id>-evidence/", metadata)
        for token in ("dispatch", "quote", '"a"', '"b"', '"c"', '"fallback"'):
            self.assertIn(token, metadata)
        for phrase in ("ordinary uncertainty", "new requirement", "implementation defect"):
            self.assertRegex(metadata, rf"(?i){phrase}")
        self.assertRegex(metadata, r"(?is)fallback.{0,240}(never|not|excluded).{0,160}(gap|numerator)")
        self.assertRegex(metadata, r"(?is)(once|single|one).{0,120}incident|incident.{0,120}(once|single)")
        self.assertRegex(metadata, r"(?i)retrospective")
        self.assertRegex(metadata, r"(?is)(unknown|incomplete).{0,200}zero")

    def test_vp004_contract_pins_the_approved_req020_gap_type_definitions(self) -> None:
        metadata = self.section("Metadata Contract")
        line = next((l for l in metadata.splitlines() if l.startswith("Gap minimum:")), "")
        self.assertTrue(line, "Gap minimum line missing")
        self.assertRegex(line, r'(?i)"a"[^.]{0,40}declared by the child under known gaps')
        self.assertRegex(line, r'(?i)"b"[^.]{0,40}orchestrator redispatch or clarification of the same assignment')
        self.assertRegex(line, r'(?i)"c"[^.]{0,40}reviewer or tester finding caused by evidence that existed but was not given to the child')
        self.assertRegex(line, r"(?i)counts only when attributable to missing context")

    def test_vp004_contract_states_the_measurement_log_has_no_runtime_authority(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertRegex(metadata, r"(?is)context-gaps\.jsonl.{0,600}(no|never|not).{0,160}(guard|validator|transition|verdict|authority)")

    def test_vp004_no_runtime_state_definition_or_decision_script_consumes_the_log(self) -> None:
        orchestration = REPO_ROOT / ".agents/orchestration"
        referenced = [path.relative_to(REPO_ROOT).as_posix()
                      for pattern in ("*/state-model.md", "*/runtime-state.schema.json", "runtime-state.common.schema.json")
                      for path in orchestration.glob(pattern) if "context-gaps" in path.read_text(encoding="utf-8")]
        self.assertEqual(referenced, [], "no runtime state definition may reference the measurement log")
        # Behavioral: the validator's verdict is identical with an absent, valid-looking or malformed measurement log.
        from test_check_knowledge_targets import Workspace
        from test_runtime_state_schema import materialize_v6_policy
        with tempfile.TemporaryDirectory():
            root = Workspace(self, index=False).root
            with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                handle.write("\n.agents/orchestration/runtime/\n")
            shutil.copytree(orchestration, root / ".agents" / "orchestration", ignore=shutil.ignore_patterns("runtime"))
            runtime = root / ".agents" / "orchestration" / "runtime"
            runtime.mkdir()
            template = (root / ".agents/orchestration/wf_feature_development/state-model.md").read_text(encoding="utf-8")
            state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", template).group(1))
            state["workflow_id"] = "wf_gap_log_fixture"
            state["metadata"]["updated_at"] = "2026-11-16T10:00:00+07:00"
            materialize_v6_policy(root, state)
            good = runtime / "wf_gap_log_fixture.json"
            good.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            bad_state = json.loads(json.dumps(state))
            bad_state["current_state"] = "NOT_A_REAL_STATE"
            bad_state["workflow_id"] = "wf_gap_log_bad"
            materialize_v6_policy(root, bad_state)
            bad = runtime / "wf_gap_log_bad.json"
            bad.write_text(json.dumps(bad_state, indent=2) + "\n", encoding="utf-8")

            def validate(path: Path) -> tuple[int, str]:
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / "validate_runtime_state.py"), "--root", str(root),
                     "--state", str(path.relative_to(root))],
                    cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
                return result.returncode, result.stdout + result.stderr

            baseline = {path.name: validate(path) for path in (good, bad)}
            self.assertEqual(baseline[good.name][0], 0, baseline[good.name][1])
            self.assertNotEqual(baseline[bad.name][0], 0, "fixture must exercise a failing verdict too")
            for wf in ("wf_gap_log_fixture", "wf_gap_log_bad"):
                log_dir = runtime / f"{wf}-evidence"
                log_dir.mkdir(exist_ok=True)
                (log_dir / "context-gaps.jsonl").write_bytes(b'{"dispatch": "d1", "type": "a", "quote": "q"}\n\xff not json {{{\n')
            for path in (good, bad):
                with self.subTest(state=path.name):
                    self.assertEqual(validate(path), baseline[path.name], "the measurement log must not change the verdict")

    def test_vp004_reconciliation_is_validator_triggered_and_not_proactive(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertRegex(metadata, r"(?is)only (when|after)[^.]{0,120}validator[^.]{0,60}report")
        self.assertRegex(metadata, r"(?i)withdr[ae]w")
        self.assertRegex(metadata, r"(?i)legacy string")
        for sentence in re.split(r"(?<=[.!?])\s+|\n", metadata):
            if re.search(r"(?i)proactive|every resume|each stage|before each stage|per-stage", sentence):
                self.assertRegex(sentence, r"(?i)\b(no|not|never|without)\b",
                                 f"proactive duty must be negated: {sentence!r}")

    def test_vp005_retention_section_names_the_gap_log_exception(self) -> None:
        retention = self.section("Runtime Artifact Retention")
        self.assertRegex(retention, r"context-gaps\.jsonl")
        self.assertIn("dispatch-metrics.jsonl", retention)


HUB_NOTE = "context_hub=selective_v1; approval_ref=user-approval-2026-11-16"
HUB_CATEGORY = "accepted explorer evidence"
HUB_PURPOSE = "Original explorer handoff; verify cited evidence before relying on it."
ACCEPT_HELPER = SCRIPTS_DIR / "accept_context_handoff.py"
SELECTOR = SCRIPTS_DIR / "select_optional_context.py"
ORCHESTRATION_DIR = REPO_ROOT / ".agents" / "orchestration"


def decode_received(kind: str | None, raw: bytes | None) -> bytes | None:
    """Reference model of the S6-A owner procedure (DEC-012): the bytes handed to the unchanged accept helper.

    Plain received text is used byte-identically. A transport value that is exactly one JSON string is decoded
    exactly once and strictly UTF-8 encoded without normalization. Everything else has no reconstruction path.
    """
    if raw is None:
        return None
    if kind == "plain_text":
        return raw
    if kind != "json_string":
        return None
    try:
        value = json.loads(raw.decode("utf-8"))
        return value.encode("utf-8") if isinstance(value, str) else None
    except (UnicodeError, ValueError):
        return None


def mandatory_prompt(extra_rows: tuple[str, ...] = ()) -> str:
    rows = ["| .agents/plans/p/spec.md | approved spec | DEC-004 | Approved behavior | required |",
            "| .agents/plans/p/tasks.md | approved tasks | TASK-007 | Your task and scope | required |", *extra_rows]
    return "\n".join(["## Assignment", "Role: planner. Draft the plan.", "", "## References",
                      "| Path | Category | Section/IDs | Purpose | Requiredness |", "|---|---|---|---|---|", *rows, "",
                      "## Scope and constraints", "- Stay inside the approved scope.", "",
                      "## Completion and verification", "- Return the plan.", "", "## Handoff",
                      "- Return a summary.", ""])


def references_block(prompt: str) -> tuple[list[str], int, int]:
    """(lines, index of the last References table row, index of the next section heading).

    The table is the contiguous run of `|` lines that starts at its header after `## References` and ends at the
    first line that does not start with `|`; a `|` line inside a later fenced gap block is never a row.
    """
    lines = prompt.split("\n")
    start = lines.index("## References")
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
    last_row = next(i for i in range(start + 1, end) if lines[i].startswith("|"))
    while last_row + 1 < end and lines[last_row + 1].startswith("|"):
        last_row += 1
    return lines, last_row, end


def mandatory_paths(prompt: str) -> list[str]:
    lines, last_row, _ = references_block(prompt)
    header = next(i for i in range(lines.index("## References") + 1, last_row + 1) if lines[i].startswith("|"))
    rows = lines[header + 2:last_row + 1]  # skip the table header and separator
    return [row.strip().strip("|").split("|")[0].strip() for row in rows]


def insert_conditional(prompt: str, selector_stdout: str) -> str:
    lines, last_row, _ = references_block(prompt)
    return "\n".join(lines[:last_row + 1]) + "\n" + selector_stdout + "\n".join(lines[last_row + 1:])


class HubWorkspace:
    """Isolated Git workspace plus the owner side of the S6-A/P1 intake procedure, replayed with the real helper."""

    WORKFLOW = "wf_hub_replay"
    QUESTION = "q_replay"
    CITED = {"src/a.py": "print('a')\r\n# caf\u00e9\r\n".encode("utf-8"), "docs/b.md": b"# B\n"}

    def __init__(self, case: unittest.TestCase, validator_root: Path) -> None:
        self.case = case
        self.validator_root = validator_root
        tmp = tempfile.TemporaryDirectory()
        case.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.git("init", "-q")
        for relative, data in {**self.CITED, "README.md": b"fixture\n", ".agents/plans/p/spec.md": b"# spec\n",
                               ".agents/plans/p/tasks.md": b"# tasks\n"}.items():
            self.write(relative, data)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixture")
        self.evidence = self.root / ".agents" / "orchestration" / "runtime" / f"{self.WORKFLOW}-evidence"
        self.state_path = self.root / ".agents" / "orchestration" / "runtime" / f"{self.WORKFLOW}.json"
        template = (ORCHESTRATION_DIR / "wf_feature_development" / "state-model.md").read_text(encoding="utf-8")
        state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", template).group(1))
        state["workflow_id"] = self.WORKFLOW
        state["metadata"]["updated_at"] = "2026-11-16T10:00:00+07:00"
        state["metadata"]["additional_context"]["notes"] = [HUB_NOTE]
        from test_runtime_state_schema import materialize_v6_policy
        materialize_v6_policy(self.validator_root, state)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.write_state(state)
        self.initial_state = self.state_path.read_bytes()
        self.calls: list[list[str]] = []

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
             "-C", str(self.root), *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()

    def write(self, relative: str, data: bytes) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def write_state(self, state: dict) -> None:
        self.state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def handoff_text(self, token: str, gaps: tuple[str, ...] = ()) -> str:
        meta = {"context_hub": "explorer-evidence/v1", "workflow_id": self.WORKFLOW, "producer_role": "explorer",
                "dispatch": {"token": token, "question_id": self.QUESTION, "origin": "root", "state": "CODEBASE_EXPLORATION"},
                "cited_paths": list(self.CITED), "producer_gaps": list(gaps)}
        return ("# Explorer handoff\r\nFindings: cafe\u0301 \u2028 \u4e2d\u6587 \U0001f600 \u00e9\r\n"
                "context_preflight:\r\n  status: complete\r\n\r\n"
                f"CONTEXT_HUB_METADATA_BEGIN\r\n{json.dumps(meta, ensure_ascii=False)}\r\nCONTEXT_HUB_METADATA_END\r\n")

    def trusted(self, token: str, **dispatch_changes: str) -> dict:
        dispatch = {"token": token, "question_id": self.QUESTION, "origin": "root", "state": "CODEBASE_EXPLORATION"}
        dispatch.update(dispatch_changes)
        return {"workflow_id": self.WORKFLOW, "producer_role": "explorer", "dispatch": dispatch}

    @staticmethod
    def utf8_env() -> dict[str, str]:
        return {**os.environ, "PYTHONIOENCODING": "utf-8"}

    def fall_back(self, outcome: dict, reason: str) -> dict:
        """Existing fallback measurement: exactly one `fallback` line; the mandatory dispatch continues unchanged."""
        self.evidence.mkdir(parents=True, exist_ok=True)
        with (self.evidence / "context-gaps.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({"dispatch": "planner-1", "type": "fallback", "quote": reason}) + "\n")
        outcome["reason"] = reason
        return outcome

    def owner_intake(self, token: str, kind: str | None, raw: bytes | None, *, trusted: dict | None = None,
                     receipt: bool = True, root_call: bool = True) -> dict:
        """Received transport -> intake file -> unchanged helper -> owner judgments -> staged validation -> publish."""
        outcome: dict = {"published": False, "helper": None, "reason": None, "intake": None}
        intake_dir = self.evidence / "intake"
        intake_dir.mkdir(parents=True, exist_ok=True)
        if raw is not None:
            (intake_dir / f"{token}.received.txt").write_bytes(raw)  # original serialized transport evidence
        data = decode_received(kind, raw)
        if data is None:
            return self.fall_back(outcome, f"unsupported or unavailable transport representation: {kind}")
        relative = f".agents/orchestration/runtime/{self.WORKFLOW}-evidence/intake/{token}.intake.md"
        (self.root / relative).write_bytes(data)
        outcome["intake"] = relative
        helper = subprocess.run(
            [sys.executable, "-B", str(ACCEPT_HELPER), "--root", str(self.root), "--handoff", relative,
             "--dispatch-json", json.dumps(trusted or self.trusted(token))],
            cwd=REPO_ROOT, capture_output=True, env=self.utf8_env(), check=False)
        outcome["helper"] = helper
        if helper.returncode != 0:
            line = helper.stderr.decode("utf-8", "replace").strip().splitlines()[-1]
            return self.fall_back(outcome, line)
        if not receipt or not root_call:  # manual owner judgments the helper cannot make
            return self.fall_back(outcome, "owner judgment refused: " + ("missing receipt" if not receipt else "forwarded-call provenance"))
        accepted = json.loads(helper.stdout.decode("utf-8"))
        record = accepted["record"]
        stored = base64.b64decode(accepted["handoff_base64"], validate=True)
        target = self.root / record["handoff_ref"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(stored)
        if hashlib.sha256(target.read_bytes()).hexdigest() != record["handoff_sha256"]:
            return self.fall_back(outcome, "stored handoff digest mismatch")
        candidate = json.loads(self.state_path.read_text(encoding="utf-8"))
        candidate["metadata"]["raw_context"]["agent_outputs"].append(record)
        staged = self.validator_root / ".agents" / "orchestration" / "runtime" / self.state_path.name
        staged.write_text(json.dumps(candidate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        validation = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "validate_runtime_state.py"), "--root", str(self.validator_root),
             "--state", str(staged.relative_to(self.validator_root))],
            cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
        if validation.returncode != 0:
            return self.fall_back(outcome, "staged candidate failed validation: " + validation.stdout + validation.stderr)
        self.write_state(candidate)
        outcome["published"] = True
        outcome["record"] = record
        return outcome

    def select(self, mandatory: list[str], *, runtime: Path | None = None) -> subprocess.CompletedProcess:
        if not SELECTOR.is_file():  # CR-003: a missing production script fails the suite; there is no readiness skip.
            self.case.fail(f"{SELECTOR.relative_to(REPO_ROOT).as_posix()} does not exist: the replay cannot pass without it")
        self.calls.append(list(mandatory))
        argv = [sys.executable, "-B", str(SELECTOR), "--root", str(self.root), "--runtime", str(runtime or self.state_path),
                "--runtime-kind", "omp", "--consumer-role", "planner"]
        for path in mandatory:
            argv += ["--mandatory-ref", path]
        return subprocess.run(argv, cwd=self.root, capture_output=True, env=self.utf8_env(), check=False)

    def compose(self, prompt: str, *, runtime: Path | None = None) -> tuple[str, subprocess.CompletedProcess]:
        """Replay of the DISPATCH procedure: mandatory prompt first, select with its final base paths, then append."""
        result = self.select(mandatory_paths(prompt), runtime=runtime)
        if result.returncode == 0:
            return insert_conditional(prompt, result.stdout.decode("utf-8")), result
        self.fall_back({}, result.stderr.decode("utf-8", "replace").strip())
        return prompt, result

    def fallback_lines(self) -> list[dict]:
        path = self.evidence / "context-gaps.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def row(self, token: str) -> str:
        ref = f".agents/orchestration/runtime/{self.WORKFLOW}-evidence/handoffs/{token}.md"
        return f"| {ref} | {HUB_CATEGORY} | {token} | {HUB_PURPOSE} | conditional |\n"


class ContextHubPhase2ContractTests(unittest.TestCase):
    """VP-015 / VP-016 (REQ-019): canonical optional-delivery procedure, S5-B phase wording and S6-A transport.

    Text assertions state what the canonical contracts must say; they do not prove live model compliance. The
    replays use the real accept helper, runtime validator and selector; a missing selector fails the suite (a skip
    is never a pass).
    """

    DISPATCH = REPO_ROOT / ".agents/orchestration/contracts/DISPATCH_CONTRACT.md"
    RUNTIME = REPO_ROOT / ".agents/orchestration/contracts/RUNTIME_CONTRACT.md"

    @classmethod
    def setUpClass(cls) -> None:
        from test_check_knowledge_targets import Workspace
        case = unittest.TestCase()
        cls.addClassCleanup(case.doCleanups)
        cls.validator_root = Workspace(case, index=False).root
        with (cls.validator_root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        target = cls.validator_root / ".agents" / "orchestration"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ORCHESTRATION_DIR, target, ignore=shutil.ignore_patterns("runtime"))
        (target / "runtime").mkdir()

    def section(self, path: Path, heading: str) -> str:
        text = path.read_text(encoding="utf-8")
        match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
        self.assertIsNotNone(match, f"{path.name} has no '## {heading}' section")
        return match.group(1)

    def dispatch(self) -> str:
        return self.section(self.DISPATCH, "Agent Dispatch Contract")

    def sentences(self, text: str) -> list[str]:
        return re.split(r"(?<=[.!?])\s+|\n", text)

    # B1: the one sentence of the optional-delivery subsection that keeps selector output out of assured dispatches.
    ASSURED_BINDING = re.compile(
        r"(?is)\b(?:never|must not|do not|not)\b[^.]{0,60}\binsert\w*\b[^.]{0,80}\b(?:optional|conditional|selector)\b"
        r"[^.]{0,40}\boutput\b[^.]{0,120}\bassured\b[^.]{0,40}\bimplementer\b[^.]{0,40}\btester\b")

    def assured_binding_statements(self, dispatch: str) -> list[str]:
        """Sentences of the 'Context Hub Lite optional planner delivery' subsection that forbid inserting optional
        selector output into assured implementer/tester dispatches. Other negated sentences never qualify."""
        match = re.search(r"^### Context Hub Lite optional planner delivery\n(.*?)(?=^#{2,3} |\Z)", dispatch, re.S | re.M)
        self.assertIsNotNone(match, "the Agent Dispatch section has no 'Context Hub Lite optional planner delivery' subsection")
        return [s for s in self.sentences(match.group(1)) if self.ASSURED_BINDING.search(s)]

    # VP-015 / VP-017 (FR-001): each delivery obligation is judged by meaning inside the optional planner delivery
    # subsection only, so the same wording elsewhere in the Agent Dispatch section can never stand in for it. An
    # obligation holds when one of its statement groups has every anchor in the subsection. Anchors bind key terms, not
    # whole sentences; no_authorization stays sentence-local through its [^.] spans.
    DELIVERY_OBLIGATIONS = {
        # the --mandatory-ref flag is given once per mandatory path; either existing sentence satisfies it
        "repetition": (
            (re.compile(r"(?is)\brepeated\s+`--mandatory-ref`\s+arguments?\b"),),
            (re.compile(r"(?is)(?:\brepeat\w*\b.{0,30}\bflag\b|\bflag\b.{0,30}\b(?:repeat\w*|once)\b)"
                        r".{0,40}\b(?:every|each)\b.{0,30}\bmandatory path\b"),),
        ),
        # each argument is a base file path and section/line selectors are not passed
        "base_path": (
            (re.compile(r"(?is)\bbase file paths?\b"),
             re.compile(r"(?is)\b(?:not|never|no|without|exclud\w+)\b.{0,40}\bsection/line selectors?\b")),
        ),
        "no_authorization": (
            (re.compile(r"(?is)\bselector success or failure\b[^.]{0,30}\b(?:not|never)\b[^.]{0,30}\bauthori[sz]ation\b"),),
        ),
    }

    def optional_delivery(self, dispatch: str) -> str:
        match = re.search(r"^### Context Hub Lite optional planner delivery\n(.*?)(?=^#{2,3} |\Z)", dispatch, re.S | re.M)
        self.assertIsNotNone(match, "the Agent Dispatch section has no 'Context Hub Lite optional planner delivery' subsection")
        return match.group(1)

    def missing_delivery_clauses(self, dispatch: str, *names: str) -> list[str]:
        subsection = self.optional_delivery(dispatch)
        return [name for name in names
                if not any(all(pattern.search(subsection) for pattern in group)
                           for group in self.DELIVERY_OBLIGATIONS[name])]

    def delivery_statements(self, subsection: str, name: str) -> list[str]:
        """Every sentence of the subsection that carries an anchor of the obligation."""
        patterns = [pattern for group in self.DELIVERY_OBLIGATIONS[name] for pattern in group]
        return [s for s in self.sentences(subsection) if any(pattern.search(s) for pattern in patterns)]

    def swap(self, text: str, old: str, new: str) -> str:
        """Replace the one occurrence of `old` in an in-memory copy; the copy must differ from the original."""
        self.assertEqual(text.count(old), 1, f"{old!r} must occur exactly once in the section")
        copy = text.replace(old, new)
        self.assertNotEqual(copy, text)
        return copy

    # VP-014 / VP-017: CI enrollment, parsed as text (standard library only; no YAML dependency). A suite is enrolled
    # when a step that is not commented out runs unittest with the exact file name and no glob.
    CI_WORKFLOW = REPO_ROOT / ".github/workflows/agent-contracts.yml"
    CI_ENROLLED = ("test_prune_runtime_artifacts.py", "test_accept_context_handoff.py", "test_select_optional_context.py",
                   "test_check_knowledge_targets.py")
    CI_STEP_ITEM = re.compile(r"\s*-\s+\S")

    def ci_step_spans(self, lines: list[str]) -> list[tuple[int, int]]:
        """(first, end) line indexes of every `- ...` list item (a step) with the deeper-indented lines that belong to it."""
        spans: list[tuple[int, int]] = []
        current = -1
        indent = 0
        for number, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            width = len(line) - len(line.lstrip())
            if current >= 0 and width > indent:
                spans[current] = (spans[current][0], number + 1)
            elif stripped.startswith("#"):
                continue
            elif self.CI_STEP_ITEM.match(line):
                current, indent = len(spans), width
                spans.append((number, number + 1))
            else:
                current = -1
        return spans

    def ci_step_blocks(self, text: str) -> list[list[str]]:
        lines = text.splitlines()
        return [lines[first:end] for first, end in self.ci_step_spans(lines)]

    def ci_split_commands(self, script: str) -> list[list[str]]:
        """Tokens of each shell command of `script`. `&&`, `||`, `;` and a newline end a command only outside quotes; a
        `#` that starts a word comments out the rest of its line. Bounded: no escapes, expansion or other shell syntax."""
        commands: list[list[str]] = []
        tokens: list[str] = []
        word: list[str] = []
        quote = ""
        started = False

        def end_word() -> None:
            nonlocal started
            if started:
                tokens.append("".join(word))
                word.clear()
                started = False

        def end_command() -> None:
            end_word()
            if tokens:
                commands.append(tokens[:])
                tokens.clear()

        index = 0
        while index < len(script):
            char = script[index]
            if quote:
                if char == quote:
                    quote = ""
                else:
                    word.append(char)
            elif char in "\"'":
                quote, started = char, True
            elif char == "#" and not started:
                newline = script.find("\n", index)
                if newline < 0:
                    break
                index = newline
                continue
            elif char in "\n;" or script[index:index + 2] in ("&&", "||"):
                end_command()
                index += 2 if char in "&|" else 1
                continue
            elif char.isspace():
                end_word()
            else:
                word.append(char)
                started = True
            index += 1
        end_command()
        return commands

    def ci_scalar_text(self, style: str, body: list[str]) -> str:
        """Text of a YAML block scalar: `|` keeps its lines, `>` joins consecutive lines of one indentation with spaces."""
        content = [line for line in body if line.strip()]
        if not content:
            return ""
        base = min(len(line) - len(line.lstrip()) for line in content)
        lines = [line[base:].rstrip() for line in body]
        if style == "|":
            return "\n".join(lines)
        folded: list[str] = []
        for text in lines:
            if folded and text and not text[0].isspace() and folded[-1] and not folded[-1][0].isspace():
                folded[-1] += " " + text
            else:
                folded.append(text)
        return "\n".join(folded)

    def ci_flow_scalar(self, value: str) -> str:
        """Content of a one-line YAML `run:` value, which is what the shell then reads. A quoted scalar is decoded (`''`
        in single quotes; `\\"`, `\\\\`, `\\/`, `\\n` and `\\t` in double quotes) and may be followed by a YAML comment; an
        unquoted scalar ends at a ` #` YAML comment. Bounded: one-line scalars and those escapes only."""
        single = re.fullmatch(r"'((?:[^']|'')*)'(?:\s+#.*)?", value)
        if single:
            return single.group(1).replace("''", "'")
        double = re.fullmatch(r'"((?:[^"\\]|\\.)*)"(?:\s+#.*)?', value)
        if double:
            escapes = {"n": "\n", "t": "\t"}
            return re.sub(r'\\(["\\/nt])', lambda found: escapes.get(found.group(1), found.group(1)), double.group(1))
        return re.sub(r"(?:^|\s)#.*", "", value)

    def ci_block_commands(self, block: list[str]) -> list[list[str]]:
        """Tokenized shell commands of the block's `run:` value. A line that starts with `#` is a YAML comment only
        outside the scalar. Inside a `|` or `>` body it is script content: it stays through folding and the shell
        tokenizer reads it as a shell comment. A quoted one-line value is decoded before tokenizing. A block scalar ends
        at the first line that is not indented deeper than the `run:` key."""
        for position, line in enumerate(block):
            match = re.match(r"(\s*(?:-\s+)?)run:\s*(.*)", line)
            if not match:
                continue
            value = match.group(2).strip()
            style = re.fullmatch(r"([|>])[+-]?\d*\s*(?:#.*)?", value)
            if not style:
                return self.ci_split_commands(self.ci_flow_scalar(value))
            body: list[str] = []
            for follower in block[position + 1:]:
                if follower.strip() and len(follower) - len(follower.lstrip()) <= len(match.group(1)):
                    break
                body.append(follower)
            return self.ci_split_commands(self.ci_scalar_text(style.group(1), body))
        return []

    def ci_block_files(self, block: list[str]) -> list[str]:
        """-p value of every `python -m unittest ... -p <value>` command that the block runs."""
        values = []
        for tokens in self.ci_block_commands(block):
            runs_unittest = re.fullmatch(r"python(?:3(?:\.\d+)?)?", tokens[0]) and "-m" in tokens \
                and tokens[tokens.index("-m") + 1:][:1] == ["unittest"]
            if runs_unittest and "-p" in tokens and tokens.index("-p") + 1 < len(tokens):
                values.append(tokens[tokens.index("-p") + 1])
        return values

    def ci_discover_steps(self, text: str) -> list[str]:
        """-p value of every `python -m unittest ... -p <value>` command that an active step runs."""
        return [value for block in self.ci_step_blocks(text) for value in self.ci_block_files(block)]

    def ci_enrollment_gaps(self, text: str) -> list[str]:
        steps = self.ci_discover_steps(text)
        return [name for name in self.CI_ENROLLED if name not in steps]

    def ci_step_span(self, lines: list[str], name: str) -> tuple[int, int]:
        """Line range of the first step block that enrolls `name`, found with the representation enrollment uses."""
        span = next((span for span in self.ci_step_spans(lines) if name in self.ci_block_files(lines[span[0]:span[1]])), None)
        self.assertIsNotNone(span, f"no step of the workflow enrolls {name}")
        return span

    # ---- VP-015: canonical DISPATCH_CONTRACT procedure -----------------------------------------------------------

    def test_vp015_dispatch_procedure_selects_with_the_final_mandatory_paths_then_appends_conditional_only(self) -> None:
        text = self.dispatch()
        self.assertIn("select_optional_context.py", text)
        self.assertRegex(text, r"(?is)mandatory[^.]{0,200}(preserv|retain|untouched|unchanged)")
        self.assertRegex(text, r"(?is)mandatory[^.]{0,160}first|before[^.]{0,120}select_optional_context")
        self.assertIn("--mandatory-ref", text)
        self.assertRegex(text, r"(?is)(exact|actual|complete)[^.]{0,120}final[^.]{0,240}--mandatory-ref|--mandatory-ref[^.]{0,300}final")
        self.assertEqual(self.missing_delivery_clauses(text, "repetition", "base_path"), [],
                         "the optional planner delivery subsection must state repeated --mandatory-ref arguments "
                         "and base file paths, not section/line selectors")
        self.assertRegex(text, r"(?is)(append\w*|insert\w*)[^.]{0,200}conditional")
        self.assertRegex(text, r"(?is)only[^.]{0,200}conditional")
        self.assertRegex(text, r"(?is)rows contiguous first[^.]{0,40}exactly one empty line[^.]{0,80}gap blocks in record and gap order")

    def test_vp015_dispatch_procedure_states_actual_runtime_consumer_and_exact_opt_in_and_jev_rules(self) -> None:
        text = self.dispatch()
        self.assertIn("--runtime-kind omp", text)
        self.assertIn("--consumer-role planner", text)
        self.assertRegex(text, r"(?is)actual[^.]{0,200}(runtime|consumer)")
        self.assertRegex(text, r"(?is)(not|never)[^.]{0,120}infer[^.]{0,120}(model|name)")
        self.assertIn("context_hub=selective_v1; approval_ref=", text)
        self.assertRegex(text, r"(?is)exactly one[^.]{0,200}(note|entry)")
        self.assertIn("jev_optional_dispatch=shadow_v1", text)
        self.assertIn("context_hub_sample=baseline", text)
        self.assertRegex(text, r"(?is)first[^.]{0,40}separated field[^.]{0,120}equals exactly[^.]{0,5}context_hub_sample=baseline")
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            self.assertIn(workflow, text)
        self.assertIn("TARGETED_EXPLORATION", text)

    def test_vp015_dispatch_procedure_cross_links_acceptance_instead_of_redefining_it(self) -> None:
        text = self.dispatch()
        self.assertRegex(text, r"(?is)accept\w*[^.]{0,240}RUNTIME_CONTRACT\.md|RUNTIME_CONTRACT\.md[^.]{0,240}accept")
        for redefinition in ("CONTEXT_HUB_METADATA_BEGIN", "handoff_sha256", "accept_context_handoff.py --root"):
            self.assertNotIn(redefinition, text, "acceptance mechanics are owned by RUNTIME_CONTRACT.md")

    def test_vp015_dispatch_procedure_reruns_on_prompt_edit_and_fails_open_on_exit_two(self) -> None:
        text = self.dispatch()
        self.assertRegex(text, r"(?is)(prompt|dispatch)[^.]{0,120}(chang\w*|edit\w*|updat\w*)[^.]{0,200}(rerun|re-run|run(s)? (the )?selector again|select\w* (again|anew))")
        self.assertRegex(text, r"(?is)exit(s|ed)? (code )?2[^.]{0,300}mandatory")
        self.assertRegex(text, r"(?is)(one|single)[^.]{0,100}fallback")
        self.assertRegex(text, r"(?is)(no|not|never)[^.]{0,80}redispatch")
        self.assertEqual(self.missing_delivery_clauses(text, "no_authorization"), [],
                         "the optional planner delivery subsection must state that selector success or failure "
                         "is not dispatch authorization")

    def test_vp015_dispatch_procedure_never_inserts_into_assured_implementer_or_tester_binding(self) -> None:
        statements = self.assured_binding_statements(self.dispatch())
        self.assertTrue(statements, "the optional planner delivery procedure must state that optional selector output is "
                                    "never inserted into assured implementer or tester dispatches")

    def test_vp015_assured_binding_check_fails_when_the_procedure_statement_is_absent(self) -> None:
        """B1 negative proof on in-memory copies only: other negated sentences must not stand in for the statement."""
        text = self.dispatch()
        statement = self.assured_binding_statements(text)[0]
        self.assertEqual(text.count(statement), 1)
        without = text.replace(statement, "")
        self.assertNotEqual(without, text)
        self.assertEqual(self.assured_binding_statements(without), [], "the statement was removed from the copy")
        self.assertTrue(any(re.search(r"(?i)\b(never|not|no)\b", s) and re.search(r"(?i)selector", s)
                            for s in self.sentences(without)), "negated selector sentences remain in the copy")
        decoys = (
            "Optional selector output is not authority for assured implementer or tester dispatches.",
            "Never insert optional selector output into assured implementer dispatches.",
            "Never insert optional selector output into planner dispatches.",
            "Never insert optional selector output into assured tester dispatches.",
        )
        for decoy in decoys:
            with self.subTest(decoy=decoy):
                self.assertEqual(self.assured_binding_statements(text.replace(statement, decoy)), [])
        with self.subTest(case="statement only outside the optional delivery subsection"):
            self.assertEqual(self.assured_binding_statements(without + "\n" + statement), [])
        with self.subTest(case="equivalent wording in the subsection still passes"):
            reworded = "Never insert selector output into assured implementer or tester dispatches."
            self.assertEqual(self.assured_binding_statements(text.replace(statement, reworded)), [reworded])
        with self.subTest(case="the check itself raises when asserted on the reduced copy"):
            with self.assertRaises(AssertionError):
                self.assertTrue(self.assured_binding_statements(without))

    def test_vp015_scoped_delivery_clause_checks_fail_when_the_subsection_sentence_is_absent(self) -> None:
        """T2 negative proof on in-memory copies only; the contract file is never edited. F-07 holds per obligation."""
        text = self.dispatch()
        subsection = self.optional_delivery(text)
        self.assertEqual(self.missing_delivery_clauses(text, *self.DELIVERY_OBLIGATIONS), [],
                         "the real subsection states every obligation")
        old_unscoped = {"repetition": r"(?i)repeat", "no_authorization": r"(?is)(no|not|never)[^.]{0,160}authoriz"}
        for name in self.DELIVERY_OBLIGATIONS:
            with self.subTest(clause=name, case="F-07"):
                statements = self.delivery_statements(subsection, name)
                self.assertTrue(statements, "the real subsection carries the obligation")
                without = text
                for statement in statements:
                    self.assertEqual(text.count(statement), 1)
                    without = without.replace(statement, "")
                self.assertNotEqual(without, text)
                self.assertIn(name, self.missing_delivery_clauses(without, name), "every statement was removed from the copy")
                if name in old_unscoped:
                    self.assertRegex(without, old_unscoped[name], "the former unscoped pattern would still have passed")
                decoy = without + "\n### Unrelated decoy heading\n" + "\n".join(statements) + "\n"
                self.assertIn(name, self.missing_delivery_clauses(decoy, name),
                              "the same wording outside the subsection must not satisfy the check")
                with self.assertRaises(AssertionError):
                    self.assertEqual(self.missing_delivery_clauses(without, name), [])
        with self.subTest(clause="base_path", removed="the section/line selector exclusion only"):
            reduced = text.replace("(not section/line selectors)", "")
            self.assertNotEqual(reduced, text)
            self.assertEqual(self.missing_delivery_clauses(reduced, *self.DELIVERY_OBLIGATIONS), ["base_path"])

    def test_vp017_delivery_clause_checks_accept_equivalent_wording(self) -> None:
        """F-01 to F-04 on in-memory copies: harmless rewording, and one surviving repetition statement, still pass."""
        text = self.dispatch()
        names = tuple(self.DELIVERY_OBLIGATIONS)
        flag = "repeat the flag for every actual mandatory path"
        repeated = "repeated `--mandatory-ref` arguments"
        with self.subTest(case="F-01"):
            self.assertEqual(self.missing_delivery_clauses(text, *names), [])
        with self.subTest(case="F-02"):
            reworded = self.swap(text, flag, "give the flag once for each actual mandatory path")
            self.assertEqual(self.missing_delivery_clauses(reworded, *names), [])
            flag_only = self.swap(reworded, repeated, "`--mandatory-ref` arguments")
            self.assertEqual(self.missing_delivery_clauses(flag_only, *names), [],
                             "the reworded flag sentence alone satisfies the repetition obligation")
        with self.subTest(case="F-03"):
            reworded = self.swap(text, " (not section/line selectors)", "; do not pass section/line selectors")
            self.assertEqual(self.missing_delivery_clauses(reworded, *names), [])
        with self.subTest(case="F-04", removed="the flag sentence"):
            sentence = next(s for s in self.sentences(self.optional_delivery(text)) if flag in s)
            self.assertEqual(self.missing_delivery_clauses(self.swap(text, sentence, ""), *names), [])
        with self.subTest(case="F-04", removed="the word 'repeated'"):
            self.assertEqual(self.missing_delivery_clauses(self.swap(text, repeated, "`--mandatory-ref` arguments"), *names), [])

    def test_vp017_relaxed_delivery_clause_checks_still_report_a_lost_obligation(self) -> None:
        """F-05, F-06 and F-08 on in-memory copies: the relaxation keeps every detection that matters."""
        text = self.dispatch()
        names = tuple(self.DELIVERY_OBLIGATIONS)
        with self.subTest(case="F-05"):
            copy = self.swap(text, "repeated `--mandatory-ref` arguments, one base file path per argument",
                             "a `--mandatory-ref` argument holding a base file path")
            copy = self.swap(copy, "repeat the flag for every actual mandatory path", "")
            self.assertEqual(self.missing_delivery_clauses(copy, *names), ["repetition"])
        with self.subTest(case="F-06"):
            copy = self.swap(text, "(not section/line selectors)", "")
            self.assertEqual(self.missing_delivery_clauses(copy, *names), ["base_path"])
        with self.subTest(case="F-08"):
            sentence = next(s for s in self.sentences(self.optional_delivery(text))
                            if self.DELIVERY_OBLIGATIONS["no_authorization"][0][0].search(s))
            self.assertEqual(self.missing_delivery_clauses(self.swap(text, sentence, ""), *names), ["no_authorization"])
        with self.subTest(case="F-08", split="the same words across two sentences"):
            split = "Selector success or failure is recorded. It is not authorization."
            self.assertEqual(self.missing_delivery_clauses(self.swap(text, sentence, split), *names), ["no_authorization"])

    # ---- VP-014: explicit CI enrollment of the prune, accept-helper and selector suites -----------------------------

    def test_vp014_ci_runs_prune_accept_and_selector_suites_as_separate_per_file_discover_steps(self) -> None:
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        steps = self.ci_discover_steps(text)
        for name in self.CI_ENROLLED:
            self.assertEqual(steps.count(name), 1, f"{name} needs its own `unittest discover -p \"{name}\"` CI step")
        self.assertEqual(self.ci_enrollment_gaps(text), [], "F-09")

    def test_vp014_ci_enrollment_check_fails_when_a_step_is_absent_or_only_implied(self) -> None:
        """T1 negative proof on in-memory copies only; the workflow file is never edited."""
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        lines = text.splitlines()
        for name in self.CI_ENROLLED:
            with self.subTest(removed_step=name):
                first, end = self.ci_step_span(lines, name)
                self.assertTrue(lines[first].lstrip().startswith("-"))
                without = "\n".join(lines[:first] + lines[end:])
                self.assertEqual(self.ci_enrollment_gaps(without), [name])
                with self.assertRaises(AssertionError):
                    self.assertEqual(self.ci_enrollment_gaps(without), [])
        selector = "test_select_optional_context.py"
        first, end = self.ci_step_span(lines, selector)
        step = lines[first:end]
        decoys = {
            "glob pattern instead of the file": [line.replace(selector, "test_select_*.py") for line in step],
            "commented out": [re.sub(r"\brun:", "# run:", line, count=1) if re.match(r"\s*(?:-\s+)?run:", line) else line
                              for line in step],
        }
        for label, replacement in decoys.items():
            with self.subTest(decoy=label):
                self.assertNotEqual(replacement, step)
                copy = lines[:first] + replacement + lines[end:]
                self.assertEqual(self.ci_enrollment_gaps("\n".join(copy)), [selector])

    CI_ENROLLED_FORMS = ("single-quoted pattern", "comment line between the name and the run line", "step without a name",
                         "followed by && echo done", "-p before -s", "python3 -B interpreter", "only line of a run block",
                         "multi-line folded command", "YAML single-quoted run value", "YAML double-quoted run value",
                         "literal block with a shell comment between two commands")
    CI_REJECTED_FORMS = ("step deleted", "run line commented out", "glob instead of the file name", "echo of the file name",
                         "echo of a quoted unittest command", "folded block whose shell comment swallows the -p argument")

    def ci_step_lines(self, indent: str, name: str, label: str) -> list[str]:
        """Lines of one explicit per-file unittest step of `name` in the stated form; `indent` precedes its `- `."""
        key = indent + "  "
        pattern = f'"{name}"'
        command = f"python -m unittest discover -s .agents/tests -p {pattern} -v"
        glob = "test_" + name[len("test_"):].split("_")[0] + "_*.py"
        header = [f"{indent}- name: Test {name}"]
        forms = {
            "single-quoted pattern": [*header, f"{key}run: " + command.replace(pattern, f"'{name}'")],
            "comment line between the name and the run line": [*header, f"{key}# note", f"{key}run: {command}"],
            "step without a name": [f"{indent}- run: {command}"],
            "followed by && echo done": [*header, f"{key}run: {command} && echo done"],
            "-p before -s": [*header, f"{key}run: python -m unittest discover -p {pattern} -s .agents/tests -v"],
            "python3 -B interpreter": [*header, f"{key}run: " + command.replace("python -m", "python3 -B -m")],
            "only line of a run block": [*header, f"{key}run: |", f"{key}  {command}"],
            "multi-line folded command": [*header, f"{key}run: >", f"{key}  python -m unittest discover -s .agents/tests",
                                          f"{key}  -p {pattern} -v"],
            "YAML single-quoted run value": [*header, f"{key}run: '{command}'"],
            "YAML double-quoted run value": [*header, f'{key}run: "' + command.replace('"', '\\"') + '"'],
            "literal block with a shell comment between two commands": [*header, f"{key}run: |", f"{key}  echo before",
                                                                        f"{key}  # explain the next command",
                                                                        f"{key}  {command}"],
            "step deleted": [],
            "run line commented out": [*header, f"{key}# run: {command}"],
            "glob instead of the file name": [*header, f"{key}run: " + command.replace(name, glob)],
            "echo of the file name": [*header, f'{key}run: echo "{name}"'],
            "echo of a quoted unittest command": [*header, f"{key}run: echo 'example; {command}'"],
            "folded block whose shell comment swallows the -p argument": [
                *header, f"{key}run: >", f"{key}  python -m unittest discover -s .agents/tests", f"{key}  # explain the pattern",
                f"{key}  -p {pattern} -v"],
        }
        return forms[label]

    def ci_step_variants(self, text: str, name: str) -> tuple[dict[str, str], dict[str, str]]:
        """In-memory copies of the workflow in which the whole step block of `name` is replaced by a generated step:
        (still enrolled, not enrolled). The block is located like enrollment reads it, whatever its own formatting."""
        lines = text.splitlines()
        first, end = self.ci_step_span(lines, name)
        indent = lines[first][:len(lines[first]) - len(lines[first].lstrip())]

        def build(label: str) -> str:
            return "\n".join(lines[:first] + self.ci_step_lines(indent, name, label) + lines[end:])

        enrolled = {label: build(label) for label in self.CI_ENROLLED_FORMS}
        rejected = {label: build(label) for label in self.CI_REJECTED_FORMS}
        for copy in rejected.values():
            self.assertNotEqual(copy, "\n".join(lines))
        return enrolled, rejected

    def test_vp017_ci_enrollment_accepts_equivalent_explicit_per_file_steps(self) -> None:
        """F-10: harmless formatting of an explicit per-file unittest step does not read as a missing suite."""
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        for name in self.CI_ENROLLED:
            enrolled, _ = self.ci_step_variants(text, name)
            for label, copy in enrolled.items():
                with self.subTest(case="F-10", suite=name, variant=label):
                    self.assertEqual(self.ci_enrollment_gaps(copy), [])

    def test_vp017_ci_enrollment_reports_exactly_the_suite_whose_step_is_missing_or_not_a_run(self) -> None:
        """F-11: a deleted, commented-out, glob-only or non-unittest step reports exactly that suite."""
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        for name in self.CI_ENROLLED:
            _, rejected = self.ci_step_variants(text, name)
            for label, copy in rejected.items():
                with self.subTest(case="F-11", suite=name, variant=label):
                    self.assertEqual(self.ci_enrollment_gaps(copy), [name])

    def test_vp017_ci_mutation_harness_works_when_the_workflow_itself_is_reformatted(self) -> None:
        """CR-002: the step is located, deleted and replaced as a block, so the deletion proof and every variant still
        work when the workflow writes the step with single quotes, a comment after its name, or no name."""
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        for name in self.CI_ENROLLED:
            written, _ = self.ci_step_variants(text, name)
            for form in ("single-quoted pattern", "comment line between the name and the run line", "step without a name",
                         "YAML single-quoted run value", "YAML double-quoted run value",
                         "literal block with a shell comment between two commands"):
                reformatted = written[form]
                lines = reformatted.splitlines()
                with self.subTest(suite=name, workflow_written_as=form):
                    self.assertEqual(self.ci_enrollment_gaps(reformatted), [])
                    first, end = self.ci_step_span(lines, name)
                    self.assertEqual(self.ci_enrollment_gaps("\n".join(lines[:first] + lines[end:])), [name])
                    enrolled, rejected = self.ci_step_variants(reformatted, name)
                    for label, copy in enrolled.items():
                        self.assertEqual(self.ci_enrollment_gaps(copy), [], label)
                    for label, copy in rejected.items():
                        self.assertEqual(self.ci_enrollment_gaps(copy), [name], label)

    def test_vp017_ci_enrollment_respects_scalar_and_shell_boundaries(self) -> None:
        """CR-004 on in-memory text: folded and literal scalars, quoted separators and the end of a run block."""
        name = "test_select_optional_context.py"
        command = f'python -m unittest discover -s .agents/tests -p "{name}" -v'

        def enrolled(*run_lines: str) -> list[str]:
            return self.ci_discover_steps("steps:\n  - name: step\n" + "\n".join(run_lines) + "\n")

        with self.subTest(case="a folded scalar joins its continuation lines with spaces"):
            self.assertEqual(enrolled("    run: >", "      python -m unittest discover -s .agents/tests", f'      -p "{name}" -v'), [name])
        with self.subTest(case="a literal scalar keeps its lines"):
            self.assertEqual(enrolled("    run: |", "      python -m unittest discover -s .agents/tests", f'      -p "{name}" -v'), [])
        with self.subTest(case="a quoted ';' does not start a command"):
            self.assertEqual(enrolled(f"    run: echo 'example; {command}'"), [])
        with self.subTest(case="a double-quoted '&&' does not start a command"):
            self.assertEqual(enrolled(f'    run: echo "example && {command}"'), [])
        with self.subTest(case="a separator outside quotes still starts a command"):
            self.assertEqual(enrolled(f"    run: echo start; {command}"), [name])
        with self.subTest(case="a run block ends at its indentation boundary"):
            block = ["- name: step", "  run: |", "    echo hi", "  env:", f"    {command}"]
            self.assertEqual(self.ci_block_commands(block), [["echo", "hi"]])
        with self.subTest(case="a single-quoted YAML scalar is decoded before the shell reads it"):
            self.assertEqual(enrolled(f"    run: '{command}'"), [name])
        with self.subTest(case="a double-quoted YAML scalar is decoded, escaped quotes included"):
            self.assertEqual(enrolled('    run: "' + command.replace('"', '\\"') + '"'), [name])
        with self.subTest(case="a doubled single quote inside a single-quoted YAML scalar"):
            self.assertEqual(enrolled(f"    run: 'echo ''hi''; {command}'"), [name])
        with self.subTest(case="a YAML comment after a quoted scalar"):
            self.assertEqual(enrolled(f"    run: '{command}' # note"), [name])
        with self.subTest(case="a YAML comment after an unquoted scalar"):
            self.assertEqual(enrolled(f"    run: {command} # note"), [name])
        with self.subTest(case="a folded scalar keeps a # line as content, which comments out the next folded line"):
            self.assertEqual(enrolled("    run: >", "      python -m unittest discover -s .agents/tests",
                                      "      # explain the pattern", f'      -p "{name}" -v'), [])
        with self.subTest(case="a literal scalar keeps a full-line shell comment between two commands"):
            self.assertEqual(enrolled("    run: |", "      echo before", "      # explain the next command",
                                      f"      {command}"), [name])
        with self.subTest(case="a shell comment hides the rest of its line in a literal scalar"):
            self.assertEqual(enrolled("    run: |", f'      python -m unittest discover -s .agents/tests # -p "{name}" -v'), [])

    # ---- CI-shard contract: default-activation and candidate-integration each run as one fail-fast:false matrix job ----
    # shortcut: matrix shard lists are read only as one-line flow sequences (`shard: [1, 2, 3]`), upgrade with a YAML parser.
    SHARD_JOBS = {"default-activation": None, "candidate-integration": "test_knowledge_candidate_integration.py"}

    def ci_runner_pattern(self, tokens: list[str]) -> str | None:
        return (re.search(r"--pattern (\S+)(?:\s|$)", " ".join(tokens)) or [None, None])[1]

    def ci_shard_job_gaps(self, text: str, runner: tuple, expected_pattern: str | None) -> list[str]:
        """Gaps of one unittest_shard.py step against its matrix job; expected_pattern None means the default pattern."""
        block, tokens = runner
        command = " ".join(tokens)  # the tokenizer splits `${{ matrix.shard }}` on spaces
        if self.ci_runner_pattern(tokens) != expected_pattern:
            return [f"expected --pattern {expected_pattern}"]
        gaps = []
        if not re.search(r"--shard \$\{\{ matrix\.shard \}\}(?:\s|$)", command):
            gaps.append("--shard must be ${{ matrix.shard }}")
        count = (re.search(r"--of (\d+)(?:\s|$)", command) or [None, None])[1]
        if count is None:
            return gaps + ["--of N missing"]
        lines = text.splitlines()
        start = next(i for i in range(len(lines)) if lines[i:i + len(block)] == block)
        header = re.compile(r"  [\w-]+:\s*$")
        first = max(i for i in range(start + 1) if header.match(lines[i]))
        last = next((i for i in range(start + 1, len(lines)) if header.match(lines[i])), len(lines))
        job = "\n".join(lines[first:last])
        matrix = re.search(r"^\s*shard:\s*\[([^\]]*)\]", job, re.M)
        if not matrix or [item.strip() for item in matrix.group(1).split(",")] != [str(n) for n in range(1, int(count) + 1)]:
            gaps.append("matrix shard list must equal [1..N]")
        if not re.search(r"^\s*fail-fast:\s*false\s*(?:#.*)?$", job, re.M):
            gaps.append("fail-fast: false missing")
        return gaps

    def ci_shard_gaps(self, text: str) -> list[str]:
        runners = [(block, tokens) for block in self.ci_step_blocks(text) for tokens in self.ci_block_commands(block)
                   if any(Path(token).name == "unittest_shard.py" for token in tokens)]
        gaps = []
        for job, expected_pattern in self.SHARD_JOBS.items():
            mine = [runner for runner in runners if self.ci_runner_pattern(runner[1]) == expected_pattern]
            if len(mine) != 1:
                gaps.append(f"expected one {job} unittest_shard.py step, found {len(mine)}")
                continue
            gaps += self.ci_shard_job_gaps(text, mine[0], expected_pattern)
        if len(runners) != len(self.SHARD_JOBS):
            gaps.append(f"expected exactly {len(self.SHARD_JOBS)} unittest_shard.py steps, found {len(runners)}")
        steps = self.ci_discover_steps(text)
        if "test_knowledge_default_activation.py" in steps:
            gaps.append("whole-file default-activation step still runs")
        if steps.count("test_unittest_shard.py") != 1:
            gaps.append("test_unittest_shard.py needs exactly one per-file discover step")
        if not re.search(r"^on:\s*\n(?:\s+.*\n)*?  pull_request:", text, re.M):
            gaps.append("pull_request trigger missing")
        return gaps

    def test_vp008_ci_runs_default_activation_as_a_fail_fast_false_shard_matrix(self) -> None:
        text = self.CI_WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(self.ci_shard_gaps(text), [])
        mutations = (
            ("default-activation", "a shard value removed", "shard: [1, 2, 3, 4]", "shard: [1, 2, 3]"),
            ("default-activation", "--of changed to 3", "--of 4", "--of 3"),
            ("default-activation", "fail-fast removed",
             "  default-activation:\n    runs-on: ubuntu-latest\n    strategy:\n      fail-fast: false",
             "  default-activation:\n    runs-on: ubuntu-latest\n    strategy:"),
            ("candidate-integration", "a shard value removed", "shard: [1, 2, 3]", "shard: [1, 2]"),
            ("candidate-integration", "--of changed to 4", "--of 3", "--of 4"),
            ("candidate-integration", "--pattern removed", "--pattern test_knowledge_candidate_integration.py", ""),
            ("candidate-integration", "fail-fast removed",
             "  candidate-integration:\n    runs-on: ubuntu-latest\n    strategy:\n      fail-fast: false",
             "  candidate-integration:\n    runs-on: ubuntu-latest\n    strategy:"),
        )
        for job, label, old, new in mutations:
            with self.subTest(job=job, mutation=label):
                self.assertNotEqual(self.ci_shard_gaps(self.swap(text, old, new)), [])

    # ---- VP-010 / VP-011 / VP-012 / VP-018 (CHG-020): meaning-level anchors for the clauses marked "auto" ----------
    # An anchor is an exact backticked literal, a decided number, or key terms close together. The values whose direction
    # decides a rule are bound to their predicate inside one clause: the negation of "guard regression", the lower bound
    # of `30%`, the upper bound of `15%` and the non-null token value. The anchors accept the two in-memory wordings
    # below and reject the inversions tested on the real subsection; that does not show every equivalent wording passes.
    # Each bound is also bound to the absence of a negation: "not at least `30%`" and "not at most `15%`" (and a negation
    # in front of any accepted bound wording) never satisfy it; only a negation directly before the bound is seen.
    # No anchor pins a whole sentence (FR-001 is the mistake to avoid). Scope: the pilot subsection (heading to the
    # next `##` or `###` heading), or the Phase 2 subsection for P2-D01. A clause holds when every required anchor
    # matches and no forbidden anchor does. Replay clauses and rows R-01..R-10 are judged by the tester, not here.
    PILOT_HEADING = "### Context Hub Lite pilot sampling and evaluation"
    PHASE2_HEADING = "### Context Hub Lite optional planner delivery"
    RETURN_HEADING = "### Return channel declaration"

    def _anchor(*alternatives: str) -> re.Pattern:
        return re.compile("|".join(alternatives), re.I | re.S)

    def _word(text: str) -> str:
        """Case-sensitive literal inside an otherwise case-insensitive anchor."""
        return "(?-i:" + re.escape(text) + ")"

    def _near(first: str, second: str, span: int = 160) -> str:
        return "(?:(?:%s).{0,%d}(?:%s)|(?:%s).{0,%d}(?:%s))" % (first, span, second, second, span, first)

    class _Bound:
        """Anchor for a bound predicate: an occurrence that a negation word directly precedes ("not", "never", "n't",
        optionally followed by "be", "a" or "an") does not count. Bounded to that adjacency; no parser."""
        NEGATED = re.compile(r"(?:\bnot|\bnever|n't)\s+(?:(?:be|an?)\s+)*$", re.I)

        def __init__(self, *alternatives: str) -> None:
            self.pattern = re.compile("|".join(alternatives), re.I | re.S)

        def search(self, text: str):
            return next((found for found in self.pattern.finditer(text) if not self.NEGATED.search(text[:found.start()])), None)

    # The decided predicates, each named once so that the clause check and the inversion proofs use one representation.
    PILOT_LOWER_BOUND = _Bound(
        r"(?:\bat\s+least\b|\bno\s+less\s+than\b|\bnot\s+less\s+than\b|\bminimum(?:\s+of)?\b)[\s`]*(?:(?:a|an)\s+)?"
        r"(?<![\d.])30%", r"`?(?<![\d.])30%`?\s+or\s+(?:more|higher|greater)\b")
    PILOT_UPPER_BOUND = _Bound(
        r"(?:\bat\s+most\b|\bno\s+more\s+than\b|\bnot\s+more\s+than\b|\bmaximum(?:\s+of)?\b)[\s`]*(?:(?:a|an)\s+)?"
        r"(?<![\d.])15%", r"`?(?<![\d.])15%`?\s+or\s+(?:less|lower|fewer)\b")
    PILOT_NO_GUARD_REGRESSION = _anchor(r"\b(?:no|without|absence\s+of|free\s+of)\b[^.;,]{0,20}\bguard\s+regress\w*",
                                        r"\bguard\s+regress\w*[^.;,]{0,20}\b(?:absent|none|not\s+present)\b")
    PILOT_NON_NULL_TOKEN = _anchor(r"\bnon-null\b(?:\s+\w+){0,2}\s+token\b",
                                   r"\btoken\b[^.;,]{0,30}\b(?:is|are|being)\s+not\s+null\b")

    PILOT_CLAUSES = {
        "P3-S01": ("pilot", (
            _anchor(_near(r"\bhistorical\b", r"\bbaseline\b", 160)),
            _anchor(_near(r"\bprospective\w*\b", r"\b(?:usable|unusable|available|unavailable)\b", 200)),
            _anchor(r"\btranscripts?\b"),
        ), (
            _anchor(_near(r"\bfall(?:s|ing)?\s+back\b|\bfallback\b", r"\bprospective\w*\b", 100)),
        )),
        "P3-S03": ("pilot", (
            _anchor(_near(r"\b(?:before|prior to|ahead of)\b", r"\bfirst\s+planner\s+dispatch\b", 40)),
            _anchor(_near(r"\balternat\w*\b", r"\bbaseline\b", 120)),
            _anchor(_near(r"\balternat\w*\b", r"\bpilot\b", 120)),
            _anchor(_near(r"\balternat\w*\b", r"\b(?:each|every|per|within)\b.{0,30}\btypes?\b", 160)),
            _anchor(_near(r"\bfirst\s+(?:sampled\s+|assigned\s+)?workflows?\b", r"\bbaseline\b", 100),
                    r"\b(?:start|begin)\w*\b.{0,30}\b(?:each|every)\s+(?:workflow\s+)?types?\b.{0,30}\bbaseline\b"),
            _anchor(_near(r"\b(?:meets?|satisf\w+|eligib\w+)\b", r"\b(?:conditions?|criteria|assign\w*)\b", 100)),
        ), ()),
        "P3-S04": ("pilot", (
            re.compile(re.escape("context_hub_sample=baseline")),
            re.compile(re.escape("context_hub_sample=pilot")),
            _anchor(_near(r"\b(?:one|single)\b", r"\bnotes?\s+entr(?:y|ies)\b", 40)),
            _anchor(_near(r"\bseparate\b", r"\bnotes?\s+entr(?:y|ies)\b", 40)),
        ), ()),
        "P3-S05": ("pilot", (
            re.compile(re.escape("`; `")),
            _anchor(_near(r"\bfirst\s+field\b", r"\b(?:group|assign\w*)\b", 100),
                    r"\bfirst\b.{0,20}" + re.escape("context_hub_sample=") + r"(?:baseline|pilot)"),
            _anchor(r"\bkey=value\b"),
            _anchor(_near(r"\b(?:required?|must|mandatory)\b", r"\b(?:form|format|separat\w+)\b", 100)),
        ), ()),
        "P3-S08": ("pilot", (
            _anchor(_near(r"(?<![\d.])10(?![\d.%])", r"\bmeasurable\b", 100)),
            _anchor(_near(r"\b(?:completed|finished|done)\b", r"\bmeasurable\b", 60)),
            _anchor(r"\bgap\b.{0,30}\blog\b.{0,40}\bcomplete\b", r"\bcomplete\b.{0,30}\bgap\b.{0,20}\blog\b"),
            PILOT_NON_NULL_TOKEN,
            _anchor(_near(r"\bnot\s+measurable\b|\bunmeasurable\b|\bnon-measurable\b", r"\bexclu\w+\b", 80)),
            _anchor(r"\b(?:not|never)\s+(?:be\s+)?count(?:s|ed)?\b"),
            _anchor(_near(r"\bcontinu\w+\b", r"\buntil\b", 60)),
        ), ()),
        "P3-T02": ("pilot", (
            re.compile(re.escape("session_id=")),
            re.compile(re.escape("planner_id=")),
            _anchor(_near(r"\bplanner_id\b", r"\bredispatch\w*\b", 300)),
            _anchor(r"\b(?:each|every)\b.{0,30}\bplanner\b.{0,30}\bdispatch\b"),
            _anchor(r"\bactual(?:ly)?\b.{0,40}\b(?:returns?|returned|results?|outputs?)\b"),
            _anchor(r"\bsame\b.{0,30}\b(?:notes?|entry)\b"),
        ), ()),
        "P3-T03": ("pilot", (
            re.compile(r"\binput\b"),
            re.compile(r"\bcacheRead\b"),
            re.compile(r"\bcacheWrite\b"),
            _anchor(r"\busage-bearing\b"),
            _anchor(_near(r"\bmessage\b", r"\brecords?\b", 40)),
            _anchor(_near(r"\brecords?\b", r"\bonce\b", 40)),
            _anchor(_near(_word("cacheWrite"), r"\+|\bsum(?:s|med)?\b|\bplus\b", 80)),
        ), ()),
        "P3-T04": ("pilot", (
            _anchor(_near(r"\b(?:not|never|exclud\w+|ignor\w+|neither|nor)\b", _word("totalTokens"), 120)),
            _anchor(_near(r"\b(?:not|never|exclud\w+|ignor\w+|neither|nor)\b", r"\boutput\s+tokens?\b", 120)),
            _anchor(_near(r"\b(?:not|never|exclud\w+|ignor\w+|neither|nor)\b", _word("model_usage"), 120)),
        ), ()),
        "P3-T07": ("pilot", (
            _anchor(_near(r"\bnull\b", r"\bambigu\w+\b|\bunclear\b", 250)),
            _anchor(_near(r"\bnull\b", r"\b(?:never|not|rather than|instead of)\b.{0,20}\bzero\b", 200)),
            _anchor(r"\bestimat\w+\b"),
            _anchor(r"\b(?:missing|absent|lacking)\b.{0,40}\bcomponents?\b", r"\bcomponents?\b.{0,40}\b(?:missing|absent|lacking)\b"),
            _anchor(_near(r"\bprovider\b", r"\bzero\b", 100)),
            _anchor(r"\bboundar\w+\b"),
        ), ()),
        "P3-E03": ("pilot", (
            re.compile(r"\bExpand\b"),
            re.compile(r"(?<![\d.])30%"),
            re.compile(r"(?<![\d.])15%"),
            _anchor(_near(r"(?<![\d.])30%", r"\b(?:gap|reduc\w+)\b", 160)),
            _anchor(_near(r"(?<![\d.])15%", r"\b(?:token|increase)\b", 160)),
            # direction-bearing: each bound word is bound to its decided value, "guard regression" to a negation
            PILOT_LOWER_BOUND,
            PILOT_UPPER_BOUND,
            PILOT_NO_GUARD_REGRESSION,
            _anchor(r"\b(?:no|any)\b.{0,60}\btypes?\b.{0,80}\bhigher\b"),
            _anchor(_near(_word("Expand"), r"\b(?:all|every|only)\b", 120)),
            _anchor(r"\bpooled\b"),
        ), ()),
        "P3-E04": ("pilot", (
            _anchor(_near(_word("Stop"), r"\bpooled\b", 160)),
            _anchor(_near(_word("Stop"),
                          r"\bnot\s+(?:fall|fell|decrease|drop|decline|reduc\w+)\b|\bno\s+(?:fall|reduction|decrease|drop)\b"
                          r"|\bfails?\s+to\s+(?:fall|drop|decrease|reduce)\b", 160)),
        ), ()),
        "P3-E06": ("pilot", (
            _anchor(r"\bnot\s+evaluable\b"),
            _anchor(r"\btypes?\b.{0,60}\b(?:coverage|missing|absent|one group)\b", r"\b(?:missing|absent)\b.{0,30}\btype\b", r"\bcoverage\b"),
            _anchor(_near(r"\bzero\b", r"\bbaseline\b", 60)),
            _anchor(r"\bdenominator\b"),
            _anchor(r"\bincomplete\b"),
            _anchor(r"\bunknown\b"),
            _anchor(r"\b(?:never|not)\b.{0,60}\bzero\b"),
            _anchor(_near(r"\bnot\s+evaluable\b", _word("Expand"), 300)),
        ), ()),
        "P3-X01": ("pilot", (
            re.compile(re.escape("RUNTIME_CONTRACT.md#context-gap-measurement")),
        ), (
            _anchor(r"\{dispatch:"),
            _anchor(r"[\"']a[\"']\s*\|\s*[\"']b[\"']"),
            _anchor(r"\btype:\s*[\"'](?:a|b|c|fallback)[\"']"),
            _anchor(r"\btype\s+[\"'`]?(?:a|b|c)[\"'`]?\s+is\b"),
        )),
        "P3-X02": ("pilot", (
            _anchor(r"\b(?:no|not|never|neither|nor|without|none)\b.{0,100}\bgate\b"),
            _anchor(_near(r"\bgate\b", r"\btransition\b", 80)),
            _anchor(_near(r"\bgate\b", r"\bapproval\b", 120)),
            _anchor(r"\bauthori[sz]\w*\b"),
            _anchor(r"\brecommend\w*\b"),
        ), ()),
        # P3-X07: literals that the Phase 2 text tests look for anywhere in the section must not come from this text
        "P3-X07": ("pilot", (), tuple(map(re.compile, map(re.escape, (
            "select_optional_context.py", "--mandatory-ref", "--runtime-kind omp", "--consumer-role planner",
            "context_hub=selective_v1; approval_ref=", "jev_optional_dispatch=shadow_v1", "wf_feature_development",
            "wf_bug_resolving", "wf_quick_update", "TARGETED_EXPLORATION"))))),
        "P2-D01": ("phase2", (
            _anchor(_near(r"\bselector\b", r"\b(?:block|output|rows?)\b", 80)),
            _anchor(_near(r"\b(?:directly|immediately)\b", r"\blast\b.{0,40}\bmandatory\b", 100)),
            _anchor(r"\blast\b.{0,40}\bmandatory\b.{0,40}\brows?\b"),
            _anchor(r"\b(?:no|without)\b.{0,20}\b(?:blank|empty)\s+line\b"),
            _anchor(r"\b(?:other|any)\s+text\b"),
        ), ()),
    }
    PILOT_AUTO_CLAUSES = tuple(PILOT_CLAUSES) + ("P3-X04",)

    def pilot_subsection(self, dispatch: str) -> str:
        match = re.search(rf"^{re.escape(self.PILOT_HEADING)}\n(.*?)(?=^#{{2,3}} |\Z)", dispatch, re.S | re.M)
        self.assertIsNotNone(match, f"the Agent Dispatch section has no '{self.PILOT_HEADING[4:]}' subsection")
        return match.group(1)

    def pilot_placement_problems(self, dispatch: str) -> list[str]:
        """P3-X04: the heading occurs once, after the Phase 2 subsection and directly before the return channel one."""
        headings = re.findall(r"^### .*$", dispatch, re.M)
        if headings.count(self.PILOT_HEADING) != 1:
            return [f"the heading occurs {headings.count(self.PILOT_HEADING)} times"]
        position = headings.index(self.PILOT_HEADING)
        problems = []
        if position == 0 or headings[position - 1] != self.PHASE2_HEADING:
            problems.append("it does not directly follow the optional planner delivery subsection")
        if position + 1 >= len(headings) or headings[position + 1] != self.RETURN_HEADING:
            problems.append("it is not directly followed by the return channel declaration")
        return problems

    def pilot_clause_gaps(self, dispatch: str, *ids: str) -> list[str]:
        gaps = []
        for clause in ids:
            if clause == "P3-X04":
                if self.pilot_placement_problems(dispatch):
                    gaps.append(clause)
                continue
            scope, required, forbidden = self.PILOT_CLAUSES[clause]
            text = self.optional_delivery(dispatch) if scope == "phase2" else self.pilot_subsection(dispatch)
            if not all(pattern.search(text) for pattern in required) or any(pattern.search(text) for pattern in forbidden):
                gaps.append(clause)
        return gaps

    def assert_clauses_stated(self, *ids: str) -> None:
        dispatch = self.dispatch()
        for clause in ids:
            with self.subTest(clause=clause):
                self.assertEqual(self.pilot_clause_gaps(dispatch, clause), [], f"clause {clause} is not stated in its subsection")

    def test_vp010_sampling_clauses_are_stated_in_the_pilot_subsection(self) -> None:
        """P3-S01, P3-S03, P3-S04, P3-S05, P3-S08 (REQ-023)."""
        self.assert_clauses_stated("P3-S01", "P3-S03", "P3-S04", "P3-S05", "P3-S08")

    def test_vp010_cross_cutting_clauses_hold_for_the_pilot_subsection(self) -> None:
        """P3-X01, P3-X02, P3-X04, P3-X07 (REQ-023). P3-X03 is the existing acceptance cross-link test."""
        with self.subTest(clause="P3-X01", part="the linked runtime heading exists"):
            self.assertRegex(self.RUNTIME.read_text(encoding="utf-8"), r"(?m)^#{2,4} Context-gap measurement[ \t]*$")
        self.assert_clauses_stated("P3-X01", "P3-X02", "P3-X04", "P3-X07")

    def test_vp011_evaluation_clauses_are_stated_in_the_pilot_subsection(self) -> None:
        """P3-E03, P3-E04, P3-E06 (REQ-024)."""
        self.assert_clauses_stated("P3-E03", "P3-E04", "P3-E06")

    def test_vp012_token_attribution_clauses_are_stated_in_the_pilot_subsection(self) -> None:
        """P3-T02, P3-T03, P3-T04, P3-T07 (REQ-025)."""
        self.assert_clauses_stated("P3-T02", "P3-T03", "P3-T04", "P3-T07")

    def test_vp018_optional_delivery_subsection_states_the_selector_block_paste_position(self) -> None:
        """P2-D01 (REQ-017, REQ-019): scoped to the Phase 2 subsection."""
        self.assert_clauses_stated("P2-D01")

    # Model text for the proofs below: in-memory stand-ins that state each clause once, in two different wordings. They
    # show what the anchors accept and reject; they are not the contract and make no claim about its wording.
    PILOT_MODEL = (
        ("P3-S01", "Use usable historical transcripts first, as the baseline group; when no usable historical transcript "
                   "exists, assign workflows prospectively."),
        ("P3-S03", "A workflow is assigned when it first meets the sampling conditions and before its first planner "
                   "dispatch. Assignments alternate between baseline and pilot within each workflow type, and the first "
                   "sampled workflow of each type is baseline."),
        ("P3-S04", "Each sampled workflow has one separate notes entry whose group field is `context_hub_sample=baseline` "
                   "or `context_hub_sample=pilot`."),
        ("P3-S05", "The entry is one string of fields separated by `; `: the first field is the group assignment, every "
                   "later field is key=value, and this form is required."),
        ("P3-S08", "Collection continues until each group has 10 completed measurable workflows. A workflow is measurable "
                   "when it is completed, its context-gap log is complete and its token value is not null; a workflow "
                   "that is not measurable is excluded, reported as an exclusion and does not count."),
        ("P3-T02", "The main session is recorded as `session_id=<value>` and every planner dispatch, redispatches "
                   "included, as `planner_id=<value>`; values are copied from the actual tool returns and appended to "
                   "the same sample note."),
        ("P3-T03", "The token value of a workflow is `input` + `cacheRead` + `cacheWrite` of each usage-bearing message "
                   "record, counted once and summed over the workflow."),
        ("P3-T04", "`totalTokens`, output tokens and `model_usage` records are not added."),
        ("P3-T07", "When a role or session boundary is ambiguous, or a component is missing and the provider does not "
                   "state it is zero, the token value is null, never zero or an estimate."),
        ("P3-E03", "Expand needs all four: a relative reduction of the pooled gap rate of at least 30%, a token mean "
                   "increase of at most 15%, no guard regression and no represented workflow type with a higher gap rate "
                   "in the pilot; both bounds are inclusive."),
        ("P3-E04", "Stop applies when the pooled gap rate does not fall."),
        ("P3-E06", "Missing type coverage, a zero baseline rate, a zero token denominator, an incomplete log or an "
                   "unknown token value cannot establish Expand; that criterion is reported as not evaluable, and "
                   "missing data is never treated as zero."),
        ("P3-X01", "Gap and fallback lines are recorded and classified under "
                   "[Context-gap measurement](./RUNTIME_CONTRACT.md#context-gap-measurement)."),
        ("P3-X02", "This procedure and its result create no gate, transition, approval or dispatch authorization; the "
                   "result is a recommendation to the user."),
    )
    PILOT_MODEL_REWORDED = (
        ("P3-S01", "Where a usable historical transcript exists, it serves as baseline evidence and is taken first; with "
                   "none available, sampling is prospective."),
        ("P3-S03", "Before the first planner dispatch of a workflow, once it meets the conditions, it receives a group. "
                   "Within each workflow type the groups alternate, pilot after baseline, and baseline goes to the first "
                   "sampled workflow of that type."),
        ("P3-S04", "One separate notes entry per sampled workflow carries the group: `context_hub_sample=pilot` or "
                   "`context_hub_sample=baseline`."),
        ("P3-S05", "Write the fields of that entry separated by `; ` (required form). The group assignment is the first "
                   "field; further fields are key=value pairs."),
        ("P3-S08", "Each group is complete at 10 measurable workflows that have finished; sampling continues until then. "
                   "Measurable means: finished, a complete gap log, and a token total that is not null. A workflow that "
                   "is not measurable is reported as an exclusion with its reason and is not counted."),
        ("P3-T02", "Attribution fields go into the same sample note: `session_id=<value>` for the dedicated main "
                   "session, and one `planner_id=<value>` for each planner dispatch (a redispatch is a new dispatch). "
                   "Copy the values from what the tools actually returned."),
        ("P3-T03", "Count `input`, `cacheRead` and `cacheWrite` from every usage-bearing message record, each record "
                   "once, and sum them for the workflow."),
        ("P3-T04", "Do not add `totalTokens`, output tokens or any `model_usage` record."),
        ("P3-T07", "The token value is null, not zero and not an estimate, whenever the role or session boundary is "
                   "unclear or a component is absent unless the provider states that the component is zero."),
        ("P3-E03", "Expand requires all of these: the pooled gap rate falls by 30% or more relative to baseline; the mean "
                   "token count rises by 15% or less; there is no guard regression; no workflow type represented in both "
                   "groups has a higher pilot gap rate."),
        ("P3-E04", "Stop applies if the pooled gap rate does not decrease."),
        ("P3-E06", "Expand cannot be established, and the criterion is reported as not evaluable, when a workflow type "
                   "is missing from one group, the baseline rate is zero, the token denominator is zero, a log is "
                   "incomplete or a token value is unknown; missing data is never counted as zero."),
        ("P3-X01", "Recording and classification of gaps and fallback stay in "
                   "[the runtime contract](./RUNTIME_CONTRACT.md#context-gap-measurement)."),
        ("P3-X02", "Neither the procedure nor its outcome is a gate, creates a transition, grants an approval or "
                   "authorizes a dispatch; the outcome is only a recommendation to the user."),
    )
    PASTE_MODEL = ("Place the emitted selector block directly after the last mandatory References row, with no blank "
                   "line or other text between.")
    PASTE_MODEL_REWORDED = ("The emitted selector rows are pasted immediately after the last mandatory References row; "
                            "no empty line and no other text may lie between.")

    def assemble(self, paste: str, pilot: str, order=("phase2", "pilot", "return"), tail: str = "") -> str:
        """An in-memory Agent Dispatch section: Phase 2 subsection, pilot subsection and the following heading."""
        parts = {
            "phase2": f"{self.PHASE2_HEADING}\n\nOpt-in model text. {paste}\n",
            "pilot": f"{self.PILOT_HEADING}\n\n{pilot}\n",
            "return": f"{self.RETURN_HEADING}\n\nModel tail text.\n{tail}",
        }
        return "Model intro.\n\n" + "\n".join(parts[key] for key in order)

    def models(self):
        return (("plan wording", self.PILOT_MODEL, self.PASTE_MODEL),
                ("reworded", self.PILOT_MODEL_REWORDED, self.PASTE_MODEL_REWORDED))

    def test_chg020_clause_anchors_accept_the_clauses_in_equivalent_wording(self) -> None:
        """Rewording proof: both in-memory wordings of every clause pass. This shows these two wordings are accepted,
        not that every equivalent wording is."""
        for label, model, paste in self.models():
            with self.subTest(wording=label):
                dispatch = self.assemble(paste, "\n\n".join(text for _, text in model))
                self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), [])

    def test_chg020_clause_anchors_fail_when_a_clause_is_deleted(self) -> None:
        """Deletion proof: removing the text of one clause reports exactly that clause, in either wording."""
        for label, model, paste in self.models():
            for clause, _ in model:
                with self.subTest(wording=label, deleted=clause):
                    pilot = "\n\n".join(text for other, text in model if other != clause)
                    dispatch = self.assemble(paste, pilot)
                    self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), [clause])
            with self.subTest(wording=label, deleted="P2-D01"):
                dispatch = self.assemble("", "\n\n".join(text for _, text in model))
                self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), ["P2-D01"])

    def test_chg020_clause_anchors_ignore_text_outside_their_subsection(self) -> None:
        """Scoping proof: the same text under another heading, or in the other subsection, does not satisfy a clause."""
        for label, model, paste in self.models():
            for clause, sentence in model:
                with self.subTest(wording=label, moved=clause):
                    pilot = "\n\n".join(text for other, text in model if other != clause)
                    dispatch = self.assemble(paste, pilot, tail="\n### Unrelated decoy heading\n" + sentence + "\n")
                    self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), [clause])
            pilot = "\n\n".join(text for _, text in model)
            with self.subTest(wording=label, moved="P2-D01 into the pilot subsection"):
                dispatch = self.assemble("", pilot + "\n\n" + paste)
                self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), ["P2-D01"])
            with self.subTest(wording=label, moved="P2-D01 under an unrelated heading"):
                dispatch = self.assemble("", pilot, tail="\n### Unrelated decoy heading\n" + paste + "\n")
                self.assertEqual(self.pilot_clause_gaps(dispatch, *self.PILOT_AUTO_CLAUSES), ["P2-D01"])

    # The words that turn a decided bound around, used to build inversions of whatever wording the contract has.
    BOUND_FLIPS = {
        "lower": ((re.compile(r"\bat\s+least\b|\bno\s+less\s+than\b|\bnot\s+less\s+than\b|\bminimum(?:\s+of)?\b", re.I),
                   "at most"), (re.compile(r"\bor\s+(?:more|higher|greater)\b", re.I), "or less")),
        "upper": ((re.compile(r"\bat\s+most\b|\bno\s+more\s+than\b|\bnot\s+more\s+than\b|\bmaximum(?:\s+of)?\b", re.I),
                   "at least"), (re.compile(r"\bor\s+(?:less|lower|fewer)\b", re.I), "or more")),
    }
    BOUND_WORDINGS = {
        "lower": ("at least `30%`", "no less than `30%`", "not less than `30%`", "a minimum of `30%`", "minimum `30%`",
                  "`30%` or more", "`30%` or higher", "`30%` or greater"),
        "upper": ("at most `15%`", "no more than `15%`", "not more than `15%`", "a maximum of `15%`", "maximum `15%`",
                  "`15%` or less", "`15%` or lower", "`15%` or fewer"),
    }
    # Stand-in rewordings of the four decided predicates; each is a wording that the anchors accept. The contract text is
    # not required to read like them.
    SYNONYM_REWORDINGS = (
        ("no less than / no more than", "no less than `30%`", "no more than `15%`", "guard regression: none",
         "token that is not null"),
        ("minimum of / maximum of", "a minimum of `30%`", "a maximum of `15%`", "absence of guard regression",
         "token being not null"),
        ("or more / or less", "`30%` or more", "`15%` or less", "without guard regression", "token that is not null"),
    )

    def rewrite_predicate(self, text: str, predicate, change) -> str:
        """In-memory copy of `text` in which the text that `predicate` matches in the pilot subsection is replaced by
        change(matched). The predicate is the representation the clause assertion uses, so no exact phrase is required."""
        subsection = self.pilot_subsection(text)
        self.assertEqual(text.count(subsection), 1)
        found = predicate.search(subsection)
        self.assertIsNotNone(found, "the pilot subsection has no text that the predicate accepts")
        offset = text.index(subsection)
        return text[:offset + found.start()] + change(found.group(0)) + text[offset + found.end():]

    def flipped_bound(self, matched: str, side: str) -> str:
        flipped = matched
        for words, opposite in self.BOUND_FLIPS[side]:
            flipped = words.sub(opposite, flipped)
        self.assertNotEqual(flipped, matched)
        return flipped

    def assert_inversions_reported(self, text: str, wording: str) -> None:
        """Each decided predicate of `text` is reversed or negated in turn; exactly the clause that decides it is reported."""
        ids = self.PILOT_AUTO_CLAUSES
        self.assertEqual(self.pilot_clause_gaps(text, *ids), [], "the contract text must pass before it is inverted")
        inversions = (
            ("P3-E03", "the guard-regression negation is removed", self.PILOT_NO_GUARD_REGRESSION, lambda matched: "a guard regression"),
            ("P3-E03", "the lower bound is turned into an upper bound", self.PILOT_LOWER_BOUND,
             lambda matched: self.flipped_bound(matched, "lower")),
            ("P3-E03", "the upper bound is turned into a lower bound", self.PILOT_UPPER_BOUND,
             lambda matched: self.flipped_bound(matched, "upper")),
            ("P3-E03", "the lower bound is negated", self.PILOT_LOWER_BOUND, lambda matched: "not " + matched),
            ("P3-E03", "the upper bound is negated", self.PILOT_UPPER_BOUND, lambda matched: "not " + matched),
            ("P3-S08", "the token value is null instead of non-null", self.PILOT_NON_NULL_TOKEN,
             lambda matched: re.sub(r"\bnon-null\b|\bnot\s+null\b", "null", matched, flags=re.I)),
        )
        for clause, label, predicate, change in inversions:
            with self.subTest(wording=wording, clause=clause, inversion=label):
                inverted = self.rewrite_predicate(text, predicate, change)
                self.assertNotEqual(inverted, text)
                self.assertEqual(self.pilot_clause_gaps(inverted, *ids), [clause])

    def test_chg020_inverting_a_decided_value_in_the_real_subsection_reports_exactly_that_clause(self) -> None:
        """CR-003 on in-memory copies of the real contract: the negation, a bound or the non-null predicate is reversed,
        and each bound is negated. Each predicate is located with the representation the clause assertion uses."""
        self.assert_inversions_reported(self.dispatch(), "the real contract")

    def test_chg020_inversion_proof_still_runs_when_the_contract_uses_a_supported_synonym(self) -> None:
        """CR-006: starting from the real subsection reworded to wordings that the anchors accept, the inversions are
        still located, applied and reported as exactly the clause. No exact phrase of the current contract is required."""
        text = self.dispatch()
        for label, lower, upper, guard, token in self.SYNONYM_REWORDINGS:
            reworded = text
            for predicate, wording in ((self.PILOT_LOWER_BOUND, lower), (self.PILOT_UPPER_BOUND, upper),
                                       (self.PILOT_NO_GUARD_REGRESSION, guard), (self.PILOT_NON_NULL_TOKEN, token)):
                reworded = self.rewrite_predicate(reworded, predicate, lambda matched, wording=wording: wording)
            self.assertNotEqual(reworded, text)
            self.assert_inversions_reported(reworded, label)

    def test_chg020_a_negation_before_any_accepted_bound_wording_reports_exactly_the_threshold_clause(self) -> None:
        """CR-003: each accepted wording of each bound passes, and the same wording behind a direct negation does not."""
        text = self.dispatch()
        ids = self.PILOT_AUTO_CLAUSES
        for side, predicate in (("lower", self.PILOT_LOWER_BOUND), ("upper", self.PILOT_UPPER_BOUND)):
            for wording in self.BOUND_WORDINGS[side]:
                with self.subTest(bound=side, wording=wording, negation="none"):
                    accepted = self.rewrite_predicate(text, predicate, lambda matched, wording=wording: wording)
                    self.assertEqual(self.pilot_clause_gaps(accepted, *ids), [])
                for negation in ("not ", "never ", "not be ", "not  ", "not\n"):
                    with self.subTest(bound=side, wording=wording, negation=negation):
                        negated = self.rewrite_predicate(text, predicate, lambda matched, wording=wording, negation=negation: negation + wording)
                        self.assertNotEqual(negated, text)
                        self.assertEqual(self.pilot_clause_gaps(negated, *ids), ["P3-E03"])

    def test_chg020_forbidden_text_and_misplacement_are_reported(self) -> None:
        """Negative proof for P3-S01, P3-X01, P3-X04 and P3-X07 on in-memory copies."""
        pilot = "\n\n".join(text for _, text in self.PILOT_MODEL)
        ids = self.PILOT_AUTO_CLAUSES
        with self.subTest(clause="P3-S01", text="the move to prospective sampling called a fallback"):
            copy = self.assemble(self.PASTE_MODEL, pilot + "\n\nIt then falls back to prospective sampling.")
            self.assertEqual(self.pilot_clause_gaps(copy, *ids), ["P3-S01"])
        for forbidden in ('{dispatch: "d1", type: "a", quote: "q"}', 'type "a" is a gap declared by the child',
                          'the gap types are "a"|"b"|"c"'):
            with self.subTest(clause="P3-X01", text=forbidden):
                copy = self.assemble(self.PASTE_MODEL, pilot + "\n\n" + forbidden)
                self.assertEqual(self.pilot_clause_gaps(copy, *ids), ["P3-X01"])
        for literal in ("select_optional_context.py", "--mandatory-ref", "--runtime-kind omp", "--consumer-role planner",
                        "context_hub=selective_v1; approval_ref=", "jev_optional_dispatch=shadow_v1",
                        "wf_feature_development", "wf_bug_resolving", "wf_quick_update", "TARGETED_EXPLORATION"):
            with self.subTest(clause="P3-X07", literal=literal):
                copy = self.assemble(self.PASTE_MODEL, pilot + "\n\nMentions " + literal + ".")
                self.assertEqual(self.pilot_clause_gaps(copy, *ids), ["P3-X07"])
        placements = {
            "after the return channel declaration": self.assemble(self.PASTE_MODEL, pilot, ("phase2", "return", "pilot")),
            "before the optional planner delivery": self.assemble(self.PASTE_MODEL, pilot, ("pilot", "phase2", "return")),
            "heading occurs twice": self.assemble(self.PASTE_MODEL, pilot) + "\n" + f"{self.PILOT_HEADING}\n\nSecond copy.\n",
        }
        for label, copy in placements.items():
            with self.subTest(clause="P3-X04", placement=label):
                self.assertEqual(self.pilot_clause_gaps(copy, "P3-X04"), ["P3-X04"])
        with self.subTest(clause="P3-X04", placement="correct position"):
            self.assertEqual(self.pilot_clause_gaps(self.assemble(self.PASTE_MODEL, pilot), "P3-X04"), [])

    def test_vp015_runtime_wording_distinguishes_phase_one_storage_from_phase_two_delivery(self) -> None:
        metadata = self.section(self.RUNTIME, "Metadata Contract")
        self.assertRegex(metadata, r"(?is)(P2|Phase 2)[^.]{0,240}delivery[^.]{0,240}DISPATCH_CONTRACT\.md|DISPATCH_CONTRACT\.md[^.]{0,240}(P2|Phase 2)[^.]{0,240}delivery")
        self.assertRegex(metadata, r"(?is)(P1|Phase 1)[^.]{0,160}(storage|persist)")
        for sentence in self.sentences(metadata):
            if re.search(r"(?i)no optional prompt delivery", sentence):
                self.assertRegex(sentence, r"(?i)\b(P1|Phase 1)\b", f"unscoped delivery claim: {sentence!r}")

    def test_vp015_composition_replay_appends_only_conditional_rows_after_the_mandatory_references(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        for token in ("e1", "e2"):
            self.assertTrue(ws.owner_intake(token, "plain_text", ws.handoff_text(token).encode("utf-8"))["published"])
        # e1 is also a mandatory reference in the final composed prompt; the selector must not echo it again.
        mandatory_row = f"| .agents/orchestration/runtime/{ws.WORKFLOW}-evidence/handoffs/e1.md | accepted explorer evidence | e1 | Mandatory inline context | required |"
        prompt = mandatory_prompt((mandatory_row,))
        composed, result = ws.compose(prompt)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertEqual(ws.calls[-1], mandatory_paths(prompt), "the exact final base paths feed --mandatory-ref, in order")
        self.assertEqual(result.stdout.decode("utf-8"), ws.row("e2"))
        self.assertEqual(composed.replace(ws.row("e2"), "", 1), prompt, "only conditional output is appended")
        self.assertEqual(composed.split("\n## ")[0], prompt.split("\n## ")[0])
        for before, after in zip(prompt.split("\n## ")[2:], composed.split("\n## ")[2:]):
            self.assertEqual(before, after, "sections other than References are untouched")
        for path in mandatory_paths(prompt):
            self.assertEqual(sum(1 for line in composed.split("\n") if line.startswith("| " + path + " |")), 1,
                             f"{path} must appear exactly once")

    def test_vp015_composition_replay_keeps_conditional_rows_one_contiguous_table_when_gaps_follow(self) -> None:
        """CR-001: a non-final selected record with producer gaps must not break the composed References table."""
        ws = HubWorkspace(self, self.validator_root)
        gap = "gap \u00e9 | `x`\nsecond line"
        for token, gaps in (("e1", (gap,)), ("e2", ())):
            self.assertTrue(ws.owner_intake(token, "plain_text", ws.handoff_text(token, gaps).encode("utf-8"))["published"])
        prompt = mandatory_prompt()
        composed, result = ws.compose(prompt)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        lines = composed.split("\n")
        start = lines.index("## References")
        end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## "))
        section = lines[start + 1:end]
        table = []
        for line in section:
            if not line.startswith("|"):
                break
            table.append(line)
        mandatory_rows = 2 + len(mandatory_paths(prompt))  # header, separator, mandatory rows
        self.assertEqual(table[mandatory_rows:], [ws.row("e1").rstrip("\n"), ws.row("e2").rstrip("\n")],
                         "both optional rows continue the one References table, in persisted order")
        rest = section[len(table):]
        self.assertEqual(rest[0], "", "exactly one empty line ends the table")
        self.assertEqual(rest[1], f".agents/orchestration/runtime/{ws.WORKFLOW}-evidence/handoffs/e1.md",
                         "the gap block is labelled with its record path")
        self.assertFalse([line for line in rest if line.startswith("| .agents/orchestration/runtime/")],
                         "no optional row may follow the gap blocks")
        self.assertIn(gap, "\n".join(rest), "the producer gap is delivered verbatim")
        self.assertEqual(composed.split("\n## ")[0], prompt.split("\n## ")[0])
        for before, after in zip(prompt.split("\n## ")[2:], composed.split("\n## ")[2:]):
            self.assertEqual(before, after, "sections other than References are untouched")

    def test_vp015_references_helpers_ignore_pipe_lines_inside_a_fenced_gap_block(self) -> None:
        """B2: only the contiguous table run counts as rows; a `|` line in a gap block is neither a row nor an insertion point."""
        ws = HubWorkspace(self, self.validator_root)
        gap = "| gap | looks | like | a row |\n| second pipe line |"
        for token, gaps in (("e1", (gap,)), ("e2", ())):
            self.assertTrue(ws.owner_intake(token, "plain_text", ws.handoff_text(token, gaps).encode("utf-8"))["published"])
        prompt = mandatory_prompt()
        composed, result = ws.compose(prompt)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        lines = composed.split("\n")
        gap_lines = [index for index, line in enumerate(lines) if line in gap.split("\n")]
        self.assertEqual(len(gap_lines), 2, "both pipe-led gap lines are delivered inside the composed References section")
        optional = [f".agents/orchestration/runtime/{ws.WORKFLOW}-evidence/handoffs/{token}.md" for token in ("e1", "e2")]
        self.assertEqual(mandatory_paths(composed), mandatory_paths(prompt) + optional,
                         "rows are the mandatory rows plus the optional rows, nothing from the gap block")
        _, last_row, _ = references_block(composed)
        self.assertEqual(lines[last_row], ws.row("e2").rstrip("\n"), "the insertion point is the last table row")
        self.assertLess(last_row, min(gap_lines), "the gap block lies after the table")
        extra = "| .agents/plans/p/extra.md | approved spec | X | Extra | conditional |\n"
        inserted = insert_conditional(composed, extra)
        self.assertEqual(inserted.split("\n")[last_row + 1], extra.rstrip("\n"), "the row lands right after the table")
        self.assertEqual(inserted.replace(extra, "", 1), composed, "the gap block is untouched")

    def test_vp015_a_prompt_edit_reruns_selection_so_no_row_is_duplicated(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        for token in ("e1", "e2"):
            self.assertTrue(ws.owner_intake(token, "plain_text", ws.handoff_text(token).encode("utf-8"))["published"])
        first_prompt = mandatory_prompt()
        _, first = ws.compose(first_prompt)
        self.assertEqual(first.stdout.decode("utf-8"), ws.row("e1") + ws.row("e2"))
        edit = f"| .agents/orchestration/runtime/{ws.WORKFLOW}-evidence/handoffs/e2.md | accepted explorer evidence | e2 | Added by the edit | required |"
        edited_prompt = mandatory_prompt((edit,))
        stale_composition = insert_conditional(edited_prompt, first.stdout.decode("utf-8"))
        self.assertEqual(stale_composition.count("handoffs/e2.md"), 2, "reusing the pre-edit selection would duplicate e2")
        composed, rerun = ws.compose(edited_prompt)
        self.assertEqual(len(ws.calls), 2, "the edit triggers a fresh selector run")
        self.assertEqual(ws.calls[-1], mandatory_paths(edited_prompt))
        self.assertEqual(composed.count("handoffs/e2.md"), 1)
        self.assertEqual(rerun.stdout.decode("utf-8"), ws.row("e1"))

    def test_vp015_selector_exit_two_keeps_the_mandatory_only_dispatch_with_one_fallback_and_no_redispatch(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        self.assertTrue(ws.owner_intake("e1", "plain_text", ws.handoff_text("e1").encode("utf-8"))["published"])
        prompt = mandatory_prompt()
        composed, result = ws.compose(prompt, runtime=ws.root / "no-such-state.json")
        self.assertEqual(result.returncode, 2, result.stderr.decode("utf-8", "replace"))
        self.assertEqual(result.stdout, b"")
        self.assertEqual(composed, prompt, "the mandatory-only dispatch is unchanged")
        lines = ws.fallback_lines()
        self.assertEqual([line["type"] for line in lines], ["fallback"], "exactly one fallback measurement")
        self.assertTrue(lines[0]["quote"].strip())
        self.assertEqual(len(ws.calls), 1, "the selector ran once; its failure triggered no second selection attempt")

    # ---- VP-016: single-string transport intake continuity (S6-A, finding F1) --------------------------------------

    def test_vp016_runtime_contract_defines_exactly_once_decoding_of_a_single_json_string_transport(self) -> None:
        metadata = self.section(self.RUNTIME, "Metadata Contract")
        self.assertRegex(metadata, r"(?is)exactly one JSON string")
        self.assertRegex(metadata, r"(?is)decod\w*[^.]{0,160}(exactly )?once")
        self.assertRegex(metadata, r"(?is)strict(ly)? UTF-8 encod")
        self.assertRegex(metadata, r"(?is)(without|no)[^.]{0,120}normaliz")
        self.assertRegex(metadata, r"(?is)serialized transport (evidence|representation)[^.]{0,240}(separate|retain|preserv|byte-identical)")
        self.assertRegex(metadata, r"(?is)(separate|named)[^.]{0,120}intake[^.]{0,40}file|intake[^.]{0,40}file[^.]{0,120}(separate|named)")
        self.assertRegex(metadata, r"(?is)(unchanged|existing)[^.]{0,120}(accept|intake)[^.]{0,40}helper|(accept|intake)[^.]{0,40}helper[^.]{0,80}unchanged")
        self.assertRegex(metadata, r"(?is)(object|array)[^.]{0,240}(fallback|no reconstruction|not reconstruct)")
        self.assertRegex(metadata, r"(?is)(nested|double)[^.]{0,80}encod")

    def test_vp016_single_string_transport_decodes_once_and_the_unchanged_helper_returns_matching_bytes(self) -> None:
        for ensure_ascii in (True, False):
            with self.subTest(ensure_ascii=ensure_ascii):
                ws = HubWorkspace(self, self.validator_root)
                text = ws.handoff_text("exp_s6", gaps=("gap \u00e9 | `x`\nsecond line",))
                raw = json.dumps(text, ensure_ascii=ensure_ascii).encode("utf-8")
                received = ws.evidence / "intake" / "exp_s6.received.txt"
                outcome = ws.owner_intake("exp_s6", "json_string", raw)
                value_bytes = text.encode("utf-8")
                self.assertEqual(received.read_bytes(), raw, "serialized transport evidence stays byte-identical")
                self.assertEqual((ws.root / outcome["intake"]).read_bytes(), value_bytes,
                                 "intake bytes equal the string value's UTF-8 bytes, no normalization")
                helper = outcome["helper"]
                self.assertEqual(helper.returncode, 0, helper.stderr.decode("utf-8", "replace"))
                accepted = json.loads(helper.stdout.decode("utf-8"))
                self.assertEqual(base64.b64decode(accepted["handoff_base64"]), value_bytes)
                self.assertEqual(accepted["record"]["handoff_sha256"], hashlib.sha256(value_bytes).hexdigest())
                self.assertTrue(outcome["published"], outcome["reason"])
                self.assertEqual((ws.root / accepted["record"]["handoff_ref"]).read_bytes(), value_bytes)
                self.assertEqual(ws.fallback_lines(), [])

    def test_vp016_plain_received_text_keeps_its_exact_bytes(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        data = ws.handoff_text("exp_plain").encode("utf-8")
        outcome = ws.owner_intake("exp_plain", "plain_text", data)
        self.assertEqual((ws.root / outcome["intake"]).read_bytes(), data)
        self.assertEqual(json.loads(outcome["helper"].stdout.decode("utf-8"))["record"]["handoff_sha256"],
                         hashlib.sha256(data).hexdigest())
        self.assertTrue(outcome["published"], outcome["reason"])

    def test_vp016_unsupported_or_unproven_inputs_publish_nothing_and_fall_back_once(self) -> None:
        def build(label: str, ws: HubWorkspace) -> tuple[dict, int | None]:
            text = ws.handoff_text("exp_neg")
            valid = json.dumps(text).encode("utf-8")
            if label == "json object":
                return ws.owner_intake("exp_neg", "json_object", json.dumps({"handoff": text}).encode("utf-8")), None
            if label == "json array":
                return ws.owner_intake("exp_neg", "json_array", json.dumps([text]).encode("utf-8")), None
            if label == "invalid unicode escape":
                return ws.owner_intake("exp_neg", "json_string", b'"lone surrogate \\ud800"'), None
            if label == "invalid utf-8 bytes":
                return ws.owner_intake("exp_neg", "json_string", b'"\xff\xfe"'), None
            if label == "double encoded":
                return ws.owner_intake("exp_neg", "json_string", json.dumps(json.dumps(text)).encode("utf-8")), 1
            if label == "missing representation":
                return ws.owner_intake("exp_neg", "json_string", None), None
            if label == "mismatched tuple":
                return ws.owner_intake("exp_neg", "json_string", valid, trusted=ws.trusted("exp_neg", question_id="other")), 1
            if label == "missing receipt":
                return ws.owner_intake("exp_neg", "json_string", valid, receipt=False), 0
            if label == "forwarded-call provenance":
                return ws.owner_intake("exp_neg", "json_string", valid, root_call=False), 0
            raise AssertionError(label)

        for label in ("json object", "json array", "invalid unicode escape", "invalid utf-8 bytes", "double encoded",
                      "missing representation", "mismatched tuple", "missing receipt", "forwarded-call provenance"):
            with self.subTest(case=label):
                ws = HubWorkspace(self, self.validator_root)
                outcome, helper_exit = build(label, ws)
                self.assertFalse(outcome["published"], "nothing may be published")
                if helper_exit is None:
                    self.assertIsNone(outcome["helper"], "no intake is attempted without a decodable representation")
                else:
                    self.assertEqual(outcome["helper"].returncode, helper_exit,
                                     "helper success alone must never be treated as approval" if helper_exit == 0
                                     else outcome["helper"].stderr.decode("utf-8", "replace"))
                self.assertEqual(ws.state_path.read_bytes(), ws.initial_state, "state must stay byte-identical")
                self.assertFalse((ws.root / f".agents/orchestration/runtime/{ws.WORKFLOW}-evidence/handoffs").exists(),
                                 "no handoff may be stored")
                lines = ws.fallback_lines()
                self.assertEqual([line["type"] for line in lines], ["fallback"], "exactly one fallback line")
                self.assertEqual(ws.calls, [], "a refused intake attempts no selection")
                prompt = mandatory_prompt()
                composed, selected = ws.compose(prompt)
                self.assertEqual(composed, prompt, "after a refused intake the mandatory-only dispatch composes unchanged")
                self.assertEqual(selected.returncode, 0, selected.stderr.decode("utf-8", "replace"))
                self.assertEqual(selected.stdout, b"", "a refused intake leaves nothing to append")
                self.assertEqual(ws.calls, [mandatory_paths(prompt)], "only the composition itself selects, with the mandatory paths")
                self.assertEqual([line["type"] for line in ws.fallback_lines()], ["fallback"],
                                 "composition adds no second fallback line")
                self.assertEqual(ws.state_path.read_bytes(), ws.initial_state, "state must stay byte-identical")

    def test_vp016_published_fixture_state_yields_exactly_one_optional_row(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        text = ws.handoff_text("exp_s6")
        outcome = ws.owner_intake("exp_s6", "json_string", json.dumps(text).encode("utf-8"))
        self.assertTrue(outcome["published"], outcome["reason"])
        result = ws.select([".agents/plans/p/spec.md"])
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertEqual(result.stdout.decode("utf-8"), ws.row("exp_s6"), "one eligible row, no stale label")

    def test_vp016_a_refused_intake_leaves_the_selector_nothing_to_select(self) -> None:
        ws = HubWorkspace(self, self.validator_root)
        outcome = ws.owner_intake("exp_s6", "json_string", json.dumps(ws.handoff_text("exp_s6")).encode("utf-8"),
                                  receipt=False)
        self.assertFalse(outcome["published"])
        result = ws.select([".agents/plans/p/spec.md"])
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertEqual(result.stdout, b"")


if __name__ == "__main__":
    unittest.main()
