#!/usr/bin/env python3
"""Spec-first public-CLI checks for the dispatch assurance route."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "dispatch_assurance.py"
EVIDENCE_DIR = ".agents/orchestration/runtime/task-evidence"
SUPPLEMENTAL_WORK = "work/anchor/supplemental.txt"


def _write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(value)


def _write_json(path: Path, value: Any) -> None:
    _write_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


class CliFixture:
    """One isolated Git workspace and its frozen dispatch inputs."""

    def __init__(self, root: Path, role: str, state: str) -> None:
        self.root = root
        self.role = role
        self.state = state
        self.runtime_path = root / "runtime.json"
        self.input_path = root / "input.json"
        self.evidence_dir = EVIDENCE_DIR
        self._write_workspace(role, state)
        self._git("add", ".")
        self._git("commit", "-m", "fixture")
        _write_text(root / "preexisting.txt", "dirty tracked\n")
        _write_text(root / "preexisting-untracked.txt", "dirty untracked\n")

    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr}")
        return result

    def _write_workspace(self, role: str, state: str) -> None:
        self._git_init()
        _write_text(self.root / ".gitignore", ".agents/orchestration/runtime/*\n")
        files = {
            "plan/spec.md": "REQ-001 REQ-002 REQ-003 REQ-004 REQ-005 REQ-006 REQ-007\n",
            "plan/implementation.md": "REQ-001 REQ-002 REQ-003 REQ-004 REQ-005 REQ-006 REQ-007\n",
            "plan/tasks.md": "TASK-001 REQ-001 VP-001\n",
            "plan/verification.md": "VP-001 VP-002 VP-003 VP-004 VP-005 VP-006 VP-007 REQ-001\n",
            "plan/pre.json": '{"case_ids": ["VP-001"]}\n',
            "plan/final.json": '{"case_ids": ["VP-001"]}\n',
            "plan/implementation-report.md": "implementation report\n",
            ".codex/AGENTS.md": "project gate\n",
            ".codex/agents/tester.toml": "model = 'gpt-5.6-luna'\n",
            ".codex/agents/implementer.toml": "model = 'gpt-5.6-luna'\n",
            ".agents/agent_instructions/CONTEXT_GATE.md": "context gate\n",
            ".agents/agent_instructions/SOURCE_TRUST.md": "source trust\n",
            ".agents/agent_instructions/tester.md": "tester role\n",
            ".agents/agent_instructions/implementer.md": "implementer role\n",
            ".agents/orchestration/contracts/DISPATCH_CONTRACT.md": "dispatch contract\n",
            ".agents/orchestration/contracts/TESTING_CONTRACT.md": "testing contract\n",
        }
        for relative, contents in files.items():
            _write_text(self.root / relative, contents)
        _write_text(self.root / "preexisting.txt", "committed tracked\n")
        _write_text(self.root / SUPPLEMENTAL_WORK, "supplemental work\n")

        allowed = ["work/result.txt", SUPPLEMENTAL_WORK]
        artifacts = {
            "spec": "plan/spec.md",
            "implementation_plan": "plan/implementation.md",
            "tasks": "plan/tasks.md",
            "verification_plan": "plan/verification.md",
        }
        if role == "tester" and state == "PRE_IMPLEMENT_TESTING":
            artifacts["pre_test_execution_plan"] = "plan/pre.json"
        elif role == "tester" and state == "TESTING":
            artifacts["test_execution_plan"] = "plan/final.json"
            artifacts["implementation_or_remediation_report"] = "plan/implementation-report.md"

        runtime = {
            "runtime_schema_version": 1,
            "workflow_definition_version": 3,
            "workflow_id": "wf-fixture",
            "workflow_name": "wf_feature_development",
            "status": "running",
            "current_state": state,
            "active_agent": role,
            "artifacts": artifacts,
            "approval": {
                "status": "approved",
                "approved_scope": list(allowed),
                "approved_verification_scope": list(allowed),
            },
            "allowed_events": ["baseline_ready", "pre_testing_blocked", "tests_passed"],
        }
        dispatch = {
            "workflow_id": runtime["workflow_id"],
            "workflow_name": runtime["workflow_name"],
            "current_state": state,
            "agent": role,
            "artifacts": copy.deepcopy(artifacts),
            "assignments": {"requirement_ids": ["REQ-001"]},
        }
        if role == "implementer":
            dispatch["assignments"]["task_ids"] = ["TASK-001"]
        else:
            dispatch["assignments"]["case_ids"] = ["VP-001"]
            dispatch["cycle_token"] = "cycle-20261025-assurance-1"
        if state == "TESTING":
            dispatch["testing_source_state"] = "IMPLEMENTATION"

        _write_json(self.root / "runtime.json", runtime)
        self.runtime = runtime
        self.dispatch = dispatch
        _write_json(self.root / "input.json", self._input_for(role, state, dispatch, allowed))
    def _git_init(self) -> None:
        self._git("init", "--quiet")
        self._git("config", "user.email", "fixture@example.invalid")
        self._git("config", "user.name", "Dispatch Fixture")

    def _input_for(
        self,
        role: str,
        state: str,
        dispatch: dict[str, Any],
        allowed: list[str],
    ) -> dict[str, Any]:
        instruction_paths = [
            ".codex/AGENTS.md",
            ".agents/agent_instructions/CONTEXT_GATE.md",
            ".agents/agent_instructions/SOURCE_TRUST.md",
            f".agents/agent_instructions/{role}.md",
            ".agents/orchestration/contracts/DISPATCH_CONTRACT.md",
            ".agents/orchestration/contracts/TESTING_CONTRACT.md",
        ]
        references = [
            {
                "path": path,
                "category": "instruction",
                "section_or_ids": ["gate"],
                "purpose": "applicable project instruction",
                "required": True,
                "active": True,
            }
            for path in instruction_paths
        ]
        references.extend(
            {
                "path": path,
                "category": "work",
                "section_or_ids": ["REQ-001", "VP-001"],
                "purpose": "approved dispatch artifact",
                "required": True,
                "active": True,
            }
            for path in dispatch["artifacts"].values()
            if path is not None
        )
        references.append(
            {
                "path": SUPPLEMENTAL_WORK,
                "category": "work",
                "section_or_ids": ["REQ-004", "VP-004"],
                "purpose": "approved mutable supplemental work reference",
                "required": True,
                "active": True,
            }
        )
        references.append(
            {
                "path": "plan/conditional.md",
                "category": "work",
                "section_or_ids": ["VP-007"],
                "purpose": "post-only conditional reference",
                "required": False,
                "active": False,
            }
        )

        payload: dict[str, Any]
        if role == "implementer":
            payload = {
                "compile_requirements": "Run the approved standard-library compile check.",
                "documentation_requirements": "Return documentation and comment coverage assessments.",
                "impact_handoff_required": True,
            }
        elif state == "PRE_IMPLEMENT_TESTING":
            payload = {
                "pre_source": "implementation",
                "obligations": [
                    {
                        "requirement_or_case_ids": ["REQ-001", "VP-001"],
                        "given_when_then": "Given a complete envelope, when prepare runs, then it renders five sections.",
                        "expected_result": "Complete input renders five deterministic sections.",
                        "existing_check": None,
                        "coverage_gap": "The assurance CLI is new.",
                        "artifact_action": "create",
                        "source_ref": "spec REQ-001",
                    }
                ],
                "zero_obligation_rationale": None,
                "initial_read_targets": ["plan/spec.md"],
                "post_only_deferrals": ["VP-006", "VP-007"],
                "constraints": ["Use the public CLI only."],
                "stop_conditions": ["Stop after the mapped obligations are ready."],
                "design_budget": {"estimate_minutes": 35, "max_batches": 1},
            }
        else:
            payload = {
                "testing_source_state": "IMPLEMENTATION",
                "changed_files": [allowed[0]],
                "verification_handoff": {
                    "approved_expectations": ["VP-001"],
                    "actual_delta_and_consumers": [allowed[0]],
                    "coverage_gaps": [],
                    "execution_and_evidence_decisions": ["execute VP-001"],
                    "constraints": ["Focused execution."],
                    "source_refs": ["plan/verification.md"],
                    "existing_checks": [],
                },
                "selected_cases": ["VP-001"],
                "decisions": [{"case_id": "VP-001", "mode": "execute"}],
                "design_budget": {"estimate_minutes": 35, "max_batches": 1},
                "permitted_artifact_actions": [
                    {"requirement_or_case_ids": ["VP-001"], "action": "create"}
                ],
            }

        return {
            "assurance_version": 1,
            "dispatch_id": "dispatch-fixture-001",
            "dispatch": dispatch,
            "objective": "Run the bounded dispatch assurance check.",
            "references": references,
            "agent_config": {
                "path": f".codex/agents/{role}.toml",
                "runtime": "codex",
                "model": "gpt-5.6-luna",
                "reasoning_effort": "max",
                "access": "workspace-write",
                "permission": "on-request",
                "controls": [
                    {"name": "workspace_write", "required": True, "supported": True},
                    {"name": "provider_trace", "required": False, "supported": False},
                ],
            },
            "mutation": {"allowed_paths": list(allowed), "serialized_window": True},
            "role_payload": payload,
            "allowed_events": ["baseline_ready"],
            "skill_suggestions": [
                {"path": "skills/optional-missing.md", "rationale": "advisory only"}
            ],
        }

    def reload_input(self) -> dict[str, Any]:
        return json.loads(self.input_path.read_text(encoding="utf-8"))

    def save_input(self, value: dict[str, Any]) -> None:
        _write_json(self.input_path, value)

    def save_runtime(self, value: dict[str, Any]) -> None:
        _write_json(self.runtime_path, value)


class AssuranceTests(unittest.TestCase):
    """Observable CLI behavior mapped to VP-001 through VP-005."""

    def _fixture(self, role: str = "tester", state: str = "PRE_IMPLEMENT_TESTING") -> CliFixture:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return CliFixture(Path(temporary.name), role, state)

    def _run(
        self,
        fixture: CliFixture,
        phase: str,
        *extra: str,
        evidence_dir: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [
            sys.executable,
            str(SCRIPT),
            phase,
            "--root",
            str(fixture.root),
            "--runtime",
            "runtime.json",
            "--input",
            "input.json",
            "--evidence-dir",
            evidence_dir or fixture.evidence_dir,
            *extra,
        ]
        return subprocess.run(command, cwd=fixture.root, text=True, capture_output=True, check=False)

    @staticmethod
    def _payload(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        try:
            value = json.loads(result.stdout)
        except json.JSONDecodeError:
            return {}
        return value if isinstance(value, dict) else {}

    def _assert_success(self, result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertEqual(
            result.returncode,
            0,
            msg=f"stdout={result.stdout}\nstderr={result.stderr}",
        )
        payload = self._payload(result)
        self.assertIs(payload.get("valid"), True, msg=payload)
        self.assertIs(payload.get("dispatch_authorized"), False, msg=payload)
        return payload

    def _assert_rejected(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertNotEqual(
            result.returncode,
            0,
            msg=f"stdout={result.stdout}\nstderr={result.stderr}",
        )
        payload = self._payload(result)
        self.assertTrue(payload, msg=f"stdout={result.stdout}\nstderr={result.stderr}")
        self.assertIs(payload.get("valid"), False, msg=payload)
        errors = payload.get("errors") or payload.get("diagnostics")
        self.assertTrue(errors, msg=payload)

    @staticmethod
    def _record_digest(record: dict[str, Any]) -> str:
        unsigned = dict(record)
        unsigned.pop("bundle_sha256", None)
        canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def _prepare(self, fixture: CliFixture) -> dict[str, Any]:
        result = self._run(fixture, "prepare")
        payload = self._assert_success(result)
        self.assertRegex(payload.get("bundle_sha256", ""), r"^[0-9a-f]{64}$")
        self.assertRegex(payload.get("prompt_sha256", ""), r"^[0-9a-f]{64}$")
        self.assertTrue((fixture.root / fixture.evidence_dir / "bundle.json").is_file())
        self.assertTrue((fixture.root / fixture.evidence_dir / "prompt.txt").is_file())
        return payload

    def _bind(self, fixture: CliFixture, prepared: dict[str, Any]) -> dict[str, Any]:
        prompt = fixture.root / fixture.evidence_dir / "prompt.txt"
        submitted = fixture.root / fixture.evidence_dir / "submitted-prompt.txt"
        _write_text(submitted, prompt.read_bytes().decode("utf-8"))
        result = self._run(
            fixture,
            "bind",
            "--bundle-sha256",
            prepared["bundle_sha256"],
            "--submitted-prompt",
            f"{fixture.evidence_dir}/submitted-prompt.txt",
        )
        payload = self._assert_success(result)
        self.assertIs(payload.get("prompt_bytes_checked"), True, msg=payload)
        self.assertRegex(payload.get("binding_sha256", ""), r"^[0-9a-f]{64}$")
        self.assertTrue((fixture.root / fixture.evidence_dir / "binding.json").is_file())
        return payload

    def _handoff(
        self,
        fixture: CliFixture,
        prepared: dict[str, Any],
        binding: dict[str, Any],
        *,
        changed_paths: list[str] | None = None,
        result: dict[str, Any] | None = None,
        **overrides: Any,
    ) -> dict[str, Any]:
        role = fixture.role
        role_path = f".agents/agent_instructions/{'implementer' if role == 'implementer' else 'tester'}.md"
        handoff: dict[str, Any] = {
            "dispatch_id": "dispatch-fixture-001",
            "bundle_sha256": prepared["bundle_sha256"],
            "prompt_sha256": binding["prompt_sha256"],
            "agent": role,
            "current_state": fixture.state,
            "context_preflight": {
                "status": "complete",
                "repository_root": str(fixture.root),
                "runtime": "codex",
                "resolved_model": "gpt-5.6-luna",
                "authoritative_gate": ".codex/AGENTS.md",
                "bootstrap_gate_path": "not_injected",
                "bootstrap_gate_sha256": "not_injected",
                "role_instruction": role_path,
                "nested_instruction_paths": [],
                "skills_loaded": [],
            },
            "changed_paths": changed_paths or [],
            "result": self._successful_role_result(fixture) if result is None else result,
        }
        handoff.update(overrides)
        _write_json(fixture.root / fixture.evidence_dir / "handoff.json", handoff)
        return handoff

    @staticmethod
    def _successful_role_result(fixture: CliFixture) -> dict[str, Any]:
        if fixture.role == "implementer":
            return {
                "compile_validation": {
                    "result": "passed",
                    "mode": "executed",
                    "commands": ["python -m compileall .agents/scripts/dispatch_assurance.py"],
                },
                "impact_handoff": {
                    "changed_files": ["work/result.txt"],
                    "changed_symbols": [],
                    "verified_consumers": [],
                    "verified_dependencies": [],
                    "behavior_refs": ["plan/implementation.md"],
                    "risk_signals": [],
                    "verification_relevant_gaps": [],
                },
                "documentation_updates": [
                    {"path": "plan/implementation.md", "status": "not_required", "rationale": "fixture"}
                ],
                "comment_coverage": [
                    {"path": "work/result.txt", "status": "not_required", "rationale": "fixture"}
                ],
            }
        if fixture.state == "PRE_IMPLEMENT_TESTING":
            return {
                "pre_test_report": {
                    "status": "ready",
                    "manifest": {"entries": [{"artifact_id": "PRE-O-001"}]},
                    "manifest_ref": "base-spec-manifest.json",
                    "blockers": [],
                }
            }
        return {
            "test_report": {
                "status": "passed",
                "verification_plan_ref": "plan/verification.md",
                "test_execution_plan_ref": "plan/final.json",
                "testing_source_state": "IMPLEMENTATION",
                "case_results": [
                    {"case_id": "VP-001", "result": "passed", "evidence_mode": "executed",
                     "evidence_refs": ["evidence.json"]}
                ],
            }
        }

    def _accept(self, fixture: CliFixture, prepared: dict[str, Any], binding: dict[str, Any]) -> dict[str, Any]:
        self._handoff(fixture, prepared, binding, changed_paths=["work/result.txt"])
        _write_text(fixture.root / "work/result.txt", "approved work\n")
        result = self._run(
            fixture,
            "accept",
            "--binding-sha256",
            binding["binding_sha256"],
            "--submitted-prompt",
            f"{fixture.evidence_dir}/submitted-prompt.txt",
        )
        return self._assert_success(result)

    def test_prepare_references_payloads_and_deterministic_render(self) -> None:
        first = self._fixture()
        second = self._fixture()
        first_payload = self._prepare(first)
        second_payload = self._prepare(second)
        first_prompt = (first.root / first.evidence_dir / "prompt.txt").read_bytes()
        second_prompt = (second.root / second.evidence_dir / "prompt.txt").read_bytes()
        first_prompt = first_prompt.replace(str(first.root).encode(), b"<ROOT>").replace(first.root.as_posix().encode(), b"<ROOT>")
        second_prompt = second_prompt.replace(str(second.root).encode(), b"<ROOT>").replace(second.root.as_posix().encode(), b"<ROOT>")
        self.assertEqual(
            first_prompt,
            second_prompt,
        )
        self.assertNotEqual(first_payload["bundle_sha256"], second_payload["bundle_sha256"])
        prompt_lines = {line.strip("# ") for line in first_prompt.decode("utf-8").splitlines()}
        for heading in ("Assignment", "References", "Scope and constraints", "Completion and verification", "Handoff"):
            self.assertIn(heading, prompt_lines)

        cases: list[tuple[str, Any]] = [
            ("missing active ref", lambda value: value["references"].__setitem__(0, {**value["references"][0], "path": "missing.md"})),
            ("omitted active ref", lambda value: value["references"].pop(0)),
            ("missing role payload", lambda value: value.pop("role_payload")),
            ("unsupported role", lambda value: value["dispatch"].update({"agent": "reviewer", "current_state": "CODE_REVIEW"})),
            ("boolean version", lambda value: value.update({"assurance_version": True})),
            ("arbitrary prompt", lambda value: value.update({"prompt": "override"})),
            ("malformed reference category", lambda value: value["references"][0].update({"category": ["instruction"]})),
            ("malformed runtime value", lambda value: value["agent_config"].update({"runtime": []})),
            ("malformed section container", lambda value: value["references"][0].update({"section_or_ids": {"id": "REQ-001"}})),
            ("malformed PRE source", lambda value: value["role_payload"].update({"pre_source": []})),
            ("malformed PRE action", lambda value: value["role_payload"]["obligations"][0].update({"artifact_action": []})),
        ]
        for label, mutate in cases:
            with self.subTest(label=label):
                fixture = self._fixture()
                value = fixture.reload_input()
                mutate(value)
                fixture.save_input(value)
                self._assert_rejected(self._run(fixture, "prepare"))

        final_metadata = self._fixture("tester", "TESTING")
        value = final_metadata.reload_input()
        value["role_payload"]["decisions"][0]["review_metadata"] = {"finding": "CR-001"}
        final_metadata.save_input(value)
        self._prepare(final_metadata)

        final_cases: list[tuple[str, Any]] = [
            ("empty approved expectations", lambda value: value["role_payload"]["verification_handoff"].update({"approved_expectations": []})),
            ("empty decisions", lambda value: value["role_payload"].update({"decisions": []})),
            ("reuse decision", lambda value: value["role_payload"].update(
                {"decisions": [{"case_id": "VP-001", "mode": "reuse"}]})),
            ("malformed decision container", lambda value: value["role_payload"].update({"decisions": ["VP-001"]})),
            ("malformed final case id", lambda value: value["role_payload"]["decisions"][0].update({"case_id": []})),
        ]
        for label, mutate in final_cases:
            with self.subTest(label=label):
                fixture = self._fixture("tester", "TESTING")
                value = fixture.reload_input()
                mutate(value)
                fixture.save_input(value)
                self._assert_rejected(self._run(fixture, "prepare"))

        inactive = self._fixture()
        inactive_payload = self._prepare(inactive)
        inactive_prompt = (inactive.root / inactive.evidence_dir / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("conditional.md", inactive_prompt)
        self.assertIn("inactive", inactive_prompt.lower())
        advisory = inactive_payload.get("diagnostics", [])
        self.assertIsInstance(advisory, list)

    def test_bind_and_accept_reject_frozen_input_drift(self) -> None:
        cases = {
            "artifact": lambda fixture: _write_text(fixture.root / "plan/spec.md", "changed\n"),
            "config": lambda fixture: _write_text(fixture.root / ".codex/agents/tester.toml", "changed\n"),
            "input": lambda fixture: _write_text(fixture.root / "input.json", fixture.input_path.read_text(encoding="utf-8") + "\n"),
            "runtime": lambda fixture: _write_text(fixture.root / "runtime.json", fixture.runtime_path.read_text(encoding="utf-8") + "\n"),
            "prompt": lambda fixture: _write_text(fixture.root / EVIDENCE_DIR / "submitted-prompt.txt", fixture.root.joinpath(EVIDENCE_DIR, "prompt.txt").read_text(encoding="utf-8") + "tampered\n"),
        }
        for label, mutate in cases.items():
            with self.subTest(label=label):
                fixture = self._fixture()
                prepared = self._prepare(fixture)
                _write_text(fixture.root / EVIDENCE_DIR / "submitted-prompt.txt", (fixture.root / EVIDENCE_DIR / "prompt.txt").read_text(encoding="utf-8"))
                mutate(fixture)
                result = self._run(
                    fixture,
                    "bind",
                    "--bundle-sha256",
                    prepared["bundle_sha256"],
                    "--submitted-prompt",
                    f"{fixture.evidence_dir}/submitted-prompt.txt",
                )
                self._assert_rejected(result)

        forged = self._fixture()
        prepared = self._prepare(forged)
        _write_text(forged.root / EVIDENCE_DIR / "submitted-prompt.txt", (forged.root / EVIDENCE_DIR / "prompt.txt").read_text(encoding="utf-8"))
        self._assert_rejected(
            self._run(forged, "bind", "--bundle-sha256", "0" * 64, "--submitted-prompt", f"{forged.evidence_dir}/submitted-prompt.txt"),
        )

        forged_bundle = self._fixture()
        prepared = self._prepare(forged_bundle)
        _write_text(
            forged_bundle.root / EVIDENCE_DIR / "submitted-prompt.txt",
            (forged_bundle.root / EVIDENCE_DIR / "prompt.txt").read_text(encoding="utf-8"),
        )
        bundle_path = forged_bundle.root / EVIDENCE_DIR / "bundle.json"
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        bundle["frozen"] = None
        bundle["bundle_sha256"] = self._record_digest(bundle)
        _write_json(bundle_path, bundle)
        self._assert_rejected(
            self._run(
                forged_bundle,
                "bind",
                "--bundle-sha256",
                prepared["bundle_sha256"],
                "--submitted-prompt",
                f"{forged_bundle.evidence_dir}/submitted-prompt.txt",
            ),
        )

        accepted = self._fixture()
        prepared = self._prepare(accepted)
        binding = self._bind(accepted, prepared)
        runtime = json.loads(accepted.runtime_path.read_text(encoding="utf-8"))
        runtime["status"] = "changed"
        accepted.save_runtime(runtime)
        self._handoff(accepted, prepared, binding, changed_paths=[])
        self._assert_rejected(
            self._run(
                accepted,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{accepted.evidence_dir}/submitted-prompt.txt",
            ),
        )

    def test_accept_identity_receipt_and_role_results(self) -> None:
        role_cases = [
            ("implementer", "implementer", "IMPLEMENTATION"),
            ("tester-pre", "tester", "PRE_IMPLEMENT_TESTING"),
            ("tester-final", "tester", "TESTING"),
        ]
        for label, role, state in role_cases:
            with self.subTest(label=label):
                fixture = self._fixture(role, state)
                prepared = self._prepare(fixture)
                binding = self._bind(fixture, prepared)
                self._accept(fixture, prepared, binding)
                self.assertTrue((fixture.root / EVIDENCE_DIR / "acceptance.json").is_file())

        negative_cases = {
            "identity": {"dispatch_id": "wrong"},
            "root": {"context_preflight": {"repository_root": "C:/outside"}},
            "model": {"context_preflight": {"resolved_model": "wrong-model"}},
            "role": {"agent": "implementer"},
            "failed result": {"result": {"pre_test_report": {"status": "failed"}}},
            "missing result": {"result": {}},
            "malformed receipt container": {"context_preflight": []},
        }
        for label, overrides in negative_cases.items():
            with self.subTest(label=label):
                fixture = self._fixture()
                prepared = self._prepare(fixture)
                binding = self._bind(fixture, prepared)
                self._handoff(fixture, prepared, binding, changed_paths=["work/result.txt"], **overrides)
                _write_text(fixture.root / "work/result.txt", "approved work\n")
                self._assert_rejected(
                    self._run(
                        fixture,
                        "accept",
                        "--binding-sha256",
                        binding["binding_sha256"],
                        "--submitted-prompt",
                        f"{fixture.evidence_dir}/submitted-prompt.txt",
                    ),
                )

        missing_prompt = self._fixture()
        prepared = self._prepare(missing_prompt)
        binding = self._bind(missing_prompt, prepared)
        self._handoff(missing_prompt, prepared, binding, changed_paths=["work/result.txt"])
        _write_text(missing_prompt.root / "work/result.txt", "approved work\n")
        (missing_prompt.root / EVIDENCE_DIR / "prompt.txt").unlink()
        self._assert_rejected(
            self._run(
                missing_prompt,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{missing_prompt.evidence_dir}/submitted-prompt.txt",
            ),
        )

        malformed_compile = self._fixture("implementer", "IMPLEMENTATION")
        prepared = self._prepare(malformed_compile)
        binding = self._bind(malformed_compile, prepared)
        result = self._successful_role_result(malformed_compile)
        result["compile_validation"]["mode"] = []
        self._handoff(
            malformed_compile,
            prepared,
            binding,
            changed_paths=["work/result.txt"],
            result=result,
        )
        _write_text(malformed_compile.root / "work/result.txt", "approved work\n")
        self._assert_rejected(
            self._run(
                malformed_compile,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{malformed_compile.evidence_dir}/submitted-prompt.txt",
            )
        )

        malformed_case_id = self._fixture("tester", "TESTING")
        prepared = self._prepare(malformed_case_id)
        binding = self._bind(malformed_case_id, prepared)
        result = self._successful_role_result(malformed_case_id)
        result["test_report"]["case_results"][0]["case_id"] = []
        self._handoff(
            malformed_case_id,
            prepared,
            binding,
            changed_paths=["work/result.txt"],
            result=result,
        )
        _write_text(malformed_case_id.root / "work/result.txt", "approved work\n")
        self._assert_rejected(
            self._run(
                malformed_case_id,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{malformed_case_id.evidence_dir}/submitted-prompt.txt",
            )
        )

    def test_preparation_then_implementation_preserves_dispatch_delta_and_aggregate_refs(self) -> None:
        """VP-PREP-05: sequential handoffs contain only each dispatch's delta."""
        fixture = self._fixture("implementer", "PREPARE_CODEBASE")
        fixture.evidence_dir = ".agents/orchestration/runtime/wf-fixture-preparation-evidence"
        allowed = ["work/result.txt", SUPPLEMENTAL_WORK, "work/scaffold.py"]
        runtime = json.loads(fixture.runtime_path.read_text(encoding="utf-8"))
        runtime["approval"]["approved_scope"] = allowed
        runtime["approval"]["approved_verification_scope"] = allowed
        fixture.save_runtime(runtime)
        value = fixture.reload_input()
        value["mutation"]["allowed_paths"] = allowed
        value["dispatch_id"] = "dispatch-preparation"
        fixture.save_input(value)
        tracked_before = (fixture.root / "preexisting.txt").read_bytes()
        untracked_before = (fixture.root / "preexisting-untracked.txt").read_bytes()

        prepared = self._prepare(fixture)
        binding = self._bind(fixture, prepared)
        _write_text(fixture.root / "work/scaffold.py", "# prepared scaffold\n")
        preparation_result = self._successful_role_result(fixture)
        preparation_result["impact_handoff"]["changed_files"] = ["work/scaffold.py"]
        self._handoff(
            fixture,
            prepared,
            binding,
            changed_paths=["work/scaffold.py"],
            result=preparation_result,
            dispatch_id="dispatch-preparation",
        )
        accepted = self._assert_success(
            self._run(
                fixture,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{fixture.evidence_dir}/submitted-prompt.txt",
            )
        )
        self.assertEqual(accepted.get("changed_paths"), ["work/scaffold.py"])

        fixture.state = "IMPLEMENTATION"
        fixture.evidence_dir = ".agents/orchestration/runtime/wf-fixture-implementation-evidence"
        fixture.dispatch["current_state"] = "IMPLEMENTATION"
        fixture.runtime = json.loads(fixture.runtime_path.read_text(encoding="utf-8"))
        fixture.runtime["current_state"] = "IMPLEMENTATION"
        fixture.runtime["active_agent"] = "implementer"
        fixture.save_runtime(fixture.runtime)
        value = fixture._input_for("implementer", "IMPLEMENTATION", fixture.dispatch, allowed)
        value["dispatch_id"] = "dispatch-implementation"
        fixture.save_input(value)
        prepared = self._prepare(fixture)
        binding = self._bind(fixture, prepared)
        implementation_result = self._successful_role_result(fixture)
        implementation_result["impact_handoff"]["changed_files"] = ["work/result.txt"]
        self._handoff(
            fixture,
            prepared,
            binding,
            changed_paths=["work/result.txt"],
            result=implementation_result,
            dispatch_id="dispatch-implementation",
        )
        _write_text(fixture.root / "work/result.txt", "approved implementation\n")
        accepted = self._assert_success(
            self._run(
                fixture,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{fixture.evidence_dir}/submitted-prompt.txt",
            )
        )
        self.assertEqual(accepted.get("changed_paths"), ["work/result.txt"])
        self.assertEqual((fixture.root / "work/scaffold.py").read_text(encoding="utf-8"), "# prepared scaffold\n")
        self.assertEqual((fixture.root / "preexisting.txt").read_bytes(), tracked_before)
        self.assertEqual((fixture.root / "preexisting-untracked.txt").read_bytes(), untracked_before)

        forged = self._fixture("implementer", "IMPLEMENTATION")
        forged.evidence_dir = ".agents/orchestration/runtime/wf-fixture-forged-cumulative-evidence"
        forged_allowed = ["work/result.txt", SUPPLEMENTAL_WORK, "work/scaffold.py"]
        forged_runtime = json.loads(forged.runtime_path.read_text(encoding="utf-8"))
        forged_runtime["approval"]["approved_scope"] = forged_allowed
        forged_runtime["approval"]["approved_verification_scope"] = forged_allowed
        forged.save_runtime(forged_runtime)
        _write_text(forged.root / "work/scaffold.py", "prior accepted scaffold\n")
        forged_input = forged.reload_input()
        forged_input["mutation"]["allowed_paths"] = forged_allowed
        forged_input["dispatch_id"] = "dispatch-forged-cumulative"
        forged.save_input(forged_input)
        prepared = self._prepare(forged)
        binding = self._bind(forged, prepared)
        forged_result = self._successful_role_result(forged)
        forged_paths = ["work/result.txt", "work/scaffold.py"]
        forged_result["impact_handoff"]["changed_files"] = forged_paths
        self._handoff(
            forged,
            prepared,
            binding,
            changed_paths=forged_paths,
            result=forged_result,
            dispatch_id="dispatch-forged-cumulative",
        )
        _write_text(forged.root / "work/result.txt", "approved implementation\n")
        self._assert_rejected(
            self._run(
                forged,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{forged.evidence_dir}/submitted-prompt.txt",
            )
        )

    def test_postflight_tracks_real_delta_and_preserves_dirty_baseline(self) -> None:
        fixture = self._fixture()
        tracked_before = (fixture.root / "preexisting.txt").read_bytes()
        untracked_before = (fixture.root / "preexisting-untracked.txt").read_bytes()
        prepared = self._prepare(fixture)
        binding = self._bind(fixture, prepared)
        accepted = self._accept(fixture, prepared, binding)
        self.assertEqual((fixture.root / "preexisting.txt").read_bytes(), tracked_before)
        self.assertEqual((fixture.root / "preexisting-untracked.txt").read_bytes(), untracked_before)
        self.assertEqual(accepted.get("changed_paths"), ["work/result.txt"])

        deleted = self._fixture()
        prepared = self._prepare(deleted)
        binding = self._bind(deleted, prepared)
        (deleted.root / SUPPLEMENTAL_WORK).unlink()
        _write_text(deleted.root / "work/result.txt", "approved work\n")
        deleted_paths = sorted(["work/result.txt", SUPPLEMENTAL_WORK])
        self._handoff(deleted, prepared, binding, changed_paths=deleted_paths)
        accepted_deleted = self._assert_success(
            self._run(
                deleted,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{deleted.evidence_dir}/submitted-prompt.txt",
            )
        )
        self.assertEqual(accepted_deleted.get("changed_paths"), deleted_paths)

        missing_protected = self._fixture()
        prepared = self._prepare(missing_protected)
        binding = self._bind(missing_protected, prepared)
        (missing_protected.root / "plan/spec.md").unlink()
        self._assert_rejected(
            self._run(
                missing_protected,
                "accept",
                "--binding-sha256",
                binding["binding_sha256"],
                "--submitted-prompt",
                f"{missing_protected.evidence_dir}/submitted-prompt.txt",
            )
        )

        unsafe_ancestor = self._fixture()
        prepared = self._prepare(unsafe_ancestor)
        binding = self._bind(unsafe_ancestor, prepared)
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: outside.exists() and outside.rmdir())
        anchor = unsafe_ancestor.root / "work/anchor"
        (unsafe_ancestor.root / SUPPLEMENTAL_WORK).unlink()
        anchor.rmdir()
        try:
            os.symlink(outside, anchor, target_is_directory=True)
        except OSError as exc:
            self.assertIsInstance(exc, OSError)
        else:
            try:
                self._assert_rejected(
                    self._run(
                        unsafe_ancestor,
                        "accept",
                        "--binding-sha256",
                        binding["binding_sha256"],
                        "--submitted-prompt",
                        f"{unsafe_ancestor.evidence_dir}/submitted-prompt.txt",
                    )
                )
            finally:
                if anchor.is_symlink():
                    anchor.unlink()

        for label, action in {
            "out-of-scope addition": lambda root: _write_text(root / "outside.txt", "outside\n"),
            "out-of-scope modification": lambda root: _write_text(root / "preexisting.txt", "changed\n"),
            "out-of-scope deletion": lambda root: (root / "preexisting-untracked.txt").unlink(),
        }.items():
            with self.subTest(label=label):
                candidate = self._fixture()
                prepared = self._prepare(candidate)
                binding = self._bind(candidate, prepared)
                _write_text(candidate.root / "work/result.txt", "approved work\n")
                action(candidate.root)
                self._handoff(candidate, prepared, binding, changed_paths=["work/result.txt"])
                self._assert_rejected(
                    self._run(
                        candidate,
                        "accept",
                        "--binding-sha256",
                        binding["binding_sha256"],
                        "--submitted-prompt",
                        f"{candidate.evidence_dir}/submitted-prompt.txt",
                    ),
                )

    def _s4_submit_prompt(self, fixture: CliFixture) -> None:
        _write_text(fixture.root / EVIDENCE_DIR / "submitted-prompt.txt",
                    (fixture.root / EVIDENCE_DIR / "prompt.txt").read_bytes().decode("utf-8"))

    def _s4_accept_result(self, fixture: CliFixture, binding: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        return self._run(fixture, "accept", "--binding-sha256", binding["binding_sha256"],
                         "--submitted-prompt", f"{fixture.evidence_dir}/submitted-prompt.txt")

    def _s4_bound(self, fixture: CliFixture) -> tuple[dict[str, Any], dict[str, Any]]:
        prepared = self._prepare(fixture)
        return prepared, self._bind(fixture, prepared)

    def _s4_allowed_write(self, fixture: CliFixture, prepared: dict[str, Any], binding: dict[str, Any]) -> None:
        self._handoff(fixture, prepared, binding, changed_paths=["work/result.txt"])
        _write_text(fixture.root / "work/result.txt", "approved work\n")

    def test_s4_a1e_unrelated_change_between_prepare_and_bind_is_accepted(self) -> None:
        fixture = self._fixture()
        prepared = self._prepare(fixture)
        self._s4_submit_prompt(fixture)
        _write_text(fixture.root / "preexisting.txt", "changed by someone else after prepare\n")
        bound = self._run(fixture, "bind", "--bundle-sha256", prepared["bundle_sha256"],
                          "--submitted-prompt", f"{fixture.evidence_dir}/submitted-prompt.txt")
        binding = self._assert_success(bound)
        self._s4_allowed_write(fixture, prepared, binding)
        accepted = self._assert_success(self._s4_accept_result(fixture, binding))
        self.assertEqual(accepted.get("changed_paths"), ["work/result.txt"])

    def test_s4_a1e_change_after_bind_is_refused_even_on_a_path_changed_before_bind(self) -> None:
        fixture = self._fixture()
        prepared = self._prepare(fixture)
        _write_text(fixture.root / "preexisting.txt", "changed before bind\n")
        binding = self._bind(fixture, prepared)
        self._s4_allowed_write(fixture, prepared, binding)
        _write_text(fixture.root / "preexisting.txt", "changed again after bind\n")
        self._assert_rejected(self._s4_accept_result(fixture, binding))

    def test_s4_a1e_worktree_or_staged_mode_change_after_bind_is_refused(self) -> None:
        for label in ("worktree", "staged"):
            with self.subTest(label):
                fixture = self._fixture()
                prepared, binding = self._s4_bound(fixture)
                self._s4_allowed_write(fixture, prepared, binding)
                if label == "staged":
                    fixture._git("update-index", "--chmod=+x", ".gitignore")
                else:
                    # Windows exposes only the read-only bit as a worktree mode change.
                    os.chmod(fixture.root / "preexisting.txt", stat.S_IREAD if os.name == "nt" else 0o755)
                    self.addCleanup(os.chmod, fixture.root / "preexisting.txt", stat.S_IREAD | stat.S_IWRITE)
                self._assert_rejected(self._s4_accept_result(fixture, binding))

    def _s4_gitlink_fixture(self) -> CliFixture:
        fixture = self._fixture()
        head = fixture._git("rev-parse", "HEAD").stdout.strip()
        fixture._git("update-index", "--add", "--cacheinfo", f"160000,{head},vendor/other")
        return fixture

    def test_s4_a1e_gitlink_oid_change_after_bind_is_refused(self) -> None:
        control = self._s4_gitlink_fixture()
        prepared, binding = self._s4_bound(control)
        self._s4_allowed_write(control, prepared, binding)
        self._assert_success(self._s4_accept_result(control, binding))

        fixture = self._s4_gitlink_fixture()
        prepared, binding = self._s4_bound(fixture)
        self._s4_allowed_write(fixture, prepared, binding)
        fixture._git("update-index", "--cacheinfo", f"160000,{'1' * 40},vendor/other")
        self._assert_rejected(self._s4_accept_result(fixture, binding))

    def test_s4_a1e_unchanged_uninitialized_submodule_directory_is_accepted(self) -> None:
        # A gitlink unchanged since bind is accepted; a regular file taking its path afterwards is not.
        for label, directory, replaced in (("directory, unchanged", True, False),
                                           ("no directory, unchanged", False, False),
                                           ("directory replaced by a file", True, True),
                                           ("file created where nothing was", False, True)):
            with self.subTest(label):
                fixture = self._s4_gitlink_fixture()
                path = fixture.root / "vendor/other"
                (path if directory else path.parent).mkdir(parents=True)
                prepared, binding = self._s4_bound(fixture)
                self._s4_allowed_write(fixture, prepared, binding)
                if replaced:
                    if directory:
                        path.rmdir()
                    _write_text(path, "not a submodule\n")
                completed = self._s4_accept_result(fixture, binding)
                self._assert_rejected(completed) if replaced else self._assert_success(completed)

    def test_s4_a1e_swapped_baseline_in_binding_is_refused(self) -> None:
        fixture = self._fixture()
        prepared, binding = self._s4_bound(fixture)
        self._s4_allowed_write(fixture, prepared, binding)
        path = fixture.root / EVIDENCE_DIR / "binding.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        self.assertIsInstance(record.get("baseline"), dict, "the binding must hold the bind-time baseline")
        record["baseline"].pop("preexisting.txt")
        unsigned = {key: value for key, value in record.items() if key != "binding_sha256"}
        record["binding_sha256"] = hashlib.sha256(
            json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        _write_json(path, record)
        self._assert_rejected(self._s4_accept_result(fixture, binding))

    def test_s4_a3d_accept_takes_only_an_executed_case(self) -> None:
        executed = self._successful_role_result(self._fixture("tester", "TESTING"))["test_report"]["case_results"][0]
        row = {key: value for key, value in executed.items() if key != "evidence_mode"}
        reused = {**row, "evidence_mode": "reused", "origin_evidence_ref": "plan/implementation-report.md",
                  "validity_rationale": "unchanged"}
        unnamed = {key: value for key, value in executed.items() if key != "case_id"}
        for label, rows, ok in (
                ("executed control", [executed], True),
                ("reused", [reused], False),
                ("no mode", [row], False),
                ("reused then executed for one case", [reused, executed], False),
                ("executed then reused for one case", [executed, reused], False),
                ("row for an unassigned case", [executed, {**executed, "case_id": "VP-999"}], False),
                ("row without case_id", [executed, unnamed], False)):
            with self.subTest(label):
                fixture = self._fixture("tester", "TESTING")
                prepared, binding = self._s4_bound(fixture)
                result = self._successful_role_result(fixture)
                result["test_report"]["case_results"] = rows
                self._handoff(fixture, prepared, binding, changed_paths=["work/result.txt"], result=result)
                _write_text(fixture.root / "work/result.txt", "approved work\n")
                completed = self._s4_accept_result(fixture, binding)
                self._assert_success(completed) if ok else self._assert_rejected(completed)

    def test_paths_outputs_and_control_capabilities_fail_closed(self) -> None:
        cases = {
            "traversal": lambda value: value["mutation"].update({"allowed_paths": ["../escape.txt"]}),
            "outside approved scope": lambda value: value["mutation"].update({"allowed_paths": ["other.txt"]}),
            "required control": lambda value: value["agent_config"].update(
                {"controls": [{"name": "sandbox", "required": True, "supported": False}]}
            ),
        }
        for label, mutate in cases.items():
            with self.subTest(label=label):
                fixture = self._fixture()
                value = fixture.reload_input()
                mutate(value)
                fixture.save_input(value)
                self._assert_rejected(self._run(fixture, "prepare"))

        for evidence_dir in (".agents/orchestration/runtime", ".", "../outside"):
            with self.subTest(evidence_dir=evidence_dir):
                fixture = self._fixture()
                self._assert_rejected(self._run(fixture, "prepare", evidence_dir=evidence_dir))

        existing = self._fixture()
        evidence = existing.root / EVIDENCE_DIR
        evidence.mkdir(parents=True, exist_ok=True)
        _write_text(evidence / "unrelated.txt", "pre-existing\n")
        self._assert_rejected(self._run(existing, "prepare"))

        link_fixture = self._fixture()
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: outside.exists() and outside.rmdir())
        link = link_fixture.root / "linked"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError as exc:
            self.assertIsInstance(exc, OSError)
        else:
            value = link_fixture.reload_input()
            value["references"][0]["path"] = "linked/escape.md"
            link_fixture.save_input(value)
            self._assert_rejected(self._run(link_fixture, "prepare"))

    def test_cli_round_trip_and_invalid_inputs(self) -> None:
        fixture = self._fixture()
        prepared = self._prepare(fixture)
        binding = self._bind(fixture, prepared)
        accepted = self._accept(fixture, prepared, binding)
        self.assertIs(accepted.get("dispatch_authorized"), False)
        binding_file = json.loads((fixture.root / EVIDENCE_DIR / "binding.json").read_text(encoding="utf-8"))
        self.assertTrue(binding_file.get("prompt_bytes_checked"))
        self.assertNotIn("provider_submitted", binding_file)
        self.assertNotIn("provider_delivery", binding_file)

        invalid = self._run(fixture, "unknown-phase")
        self.assertNotEqual(invalid.returncode, 0)


if __name__ == "__main__":
    unittest.main()
