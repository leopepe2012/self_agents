#!/usr/bin/env python3
"""Audit repository assumptions about Claude, Codex, and OMP runtime capabilities."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ".agents/runtime-compatibility.json"

READ_ONLY_ROLES = {"thinker", "uiux_designer"}
WORKSPACE_WRITE_ANALYSIS_ROLES = {"req_analyzer", "explorer"}
RETURN_ONLY_ROLES = {"code_reviewer"}
ALL_ROLES = {
    "req_analyzer",
    "explorer",
    "thinker",
    "uiux_designer",
    "planner",
    "implementer",
    "tester",
    "code_reviewer",
}


@dataclass
class Finding:
    level: str
    runtime: str
    check: str
    message: str


class Audit:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.findings: list[Finding] = []

    def pass_(self, runtime: str, check: str, message: str) -> None:
        self.findings.append(Finding("PASS", runtime, check, message))

    def warn(self, runtime: str, check: str, message: str) -> None:
        self.findings.append(Finding("WARN", runtime, check, message))

    def fail(self, runtime: str, check: str, message: str) -> None:
        self.findings.append(Finding("FAIL", runtime, check, message))

    def read_text(self, relative: str, runtime: str, check: str) -> str:
        path = self.root / relative
        if not path.is_file():
            self.fail(runtime, check, f"missing required file: {relative}")
            return ""
        return path.read_text(encoding="utf-8")

    def load_json(self, relative: str, runtime: str, check: str) -> dict[str, Any] | None:
        text = self.read_text(relative, runtime, check)
        if not text:
            return None
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            self.fail(runtime, check, f"invalid JSON in {relative}: {exc}")
            return None
        if not isinstance(value, dict):
            self.fail(runtime, check, f"{relative} must contain a JSON object")
            return None
        return value


def load_manifest(audit: Audit) -> dict[str, Any] | None:
    manifest = audit.load_json(MANIFEST_PATH, "shared", "manifest")
    if manifest is None:
        return None

    if manifest.get("schema_version") != 1:
        audit.fail("shared", "manifest", "schema_version must be 1")
    else:
        audit.pass_("shared", "manifest", "compatibility manifest schema_version=1")

    runtimes = manifest.get("runtimes")
    if not isinstance(runtimes, dict):
        audit.fail("shared", "manifest", "runtimes must be an object")
        return manifest

    expected = {"claude", "codex", "omp"}
    actual = set(runtimes)
    if actual != expected:
        audit.fail(
            "shared",
            "manifest",
            f"runtime catalog must be {sorted(expected)}, got {sorted(actual)}",
        )
    else:
        audit.pass_("shared", "manifest", "runtime catalog covers Claude, Codex, and OMP")

    reviewed_on = manifest.get("reviewed_on")
    policy = manifest.get("policy", {})
    warning_days = policy.get("source_review_warning_days", 120) if isinstance(policy, dict) else 120
    if not isinstance(warning_days, int) or warning_days < 1:
        audit.fail("shared", "freshness", "source_review_warning_days must be a positive integer")
        warning_days = 120

    try:
        reviewed = date.fromisoformat(str(reviewed_on))
        age = (date.today() - reviewed).days
        if age > warning_days:
            audit.warn(
                "shared",
                "freshness",
                f"runtime capability sources were last reviewed {age} days ago "
                f"(warning threshold {warning_days} days)",
            )
        else:
            audit.pass_(
                "shared",
                "freshness",
                f"runtime capability sources reviewed {age} days ago",
            )
    except ValueError:
        audit.fail("shared", "freshness", f"invalid reviewed_on date: {reviewed_on!r}")

    for runtime, spec in runtimes.items():
        if not isinstance(spec, dict):
            audit.fail(runtime, "manifest", "runtime entry must be an object")
            continue
        if not isinstance(spec.get("sources"), list) or not spec.get("sources"):
            audit.fail(runtime, "manifest", "at least one capability source is required")
        if not isinstance(spec.get("manual_runtime_probes"), list):
            audit.fail(runtime, "manifest", "manual_runtime_probes must be an array")
        bootstrap = spec.get("project_gate_bootstrap")
        if not isinstance(bootstrap, dict):
            audit.fail(runtime, "manifest", "project_gate_bootstrap must be an object")
        elif bootstrap.get("delivery_status") not in {"verified", "unsupported", "not_verified"}:
            audit.fail(runtime, "manifest", "project_gate_bootstrap.delivery_status must be verified, unsupported, or not_verified")
        elif bootstrap.get("registration") not in {"registered", "deferred"}:
            audit.fail(runtime, "manifest", "project_gate_bootstrap.registration must be registered or deferred")
        elif bootstrap.get("delivery_status") == "verified":
            evidence = bootstrap.get("evidence")
            if not isinstance(evidence, dict) or not all(isinstance(evidence.get(key), str) and evidence[key] for key in ("runtime_version", "source", "trace")):
                audit.fail(runtime, "manifest", "verified project_gate_bootstrap requires evidence.runtime_version, source, and trace")
            else:
                evidence_source = Path(evidence["source"])
                if evidence_source.is_absolute() or ".." in evidence_source.parts:
                    audit.fail(runtime, "manifest", "verified project_gate_bootstrap evidence source must be a workspace-contained relative file")
                else:
                    evidence_path = (audit.root / evidence_source).resolve()
                    try:
                        evidence_path.relative_to(audit.root)
                    except ValueError:
                        audit.fail(runtime, "manifest", "verified project_gate_bootstrap evidence source escapes the workspace")
                    else:
                        if not evidence_path.is_file():
                            audit.fail(runtime, "manifest", "verified project_gate_bootstrap evidence source does not exist")

    return manifest


def audit_bootstrap_wiring(audit: Audit, runtime: str, registered: bool) -> None:
    spec = getattr(audit, "bootstrap_manifest", {}).get("runtimes", {}).get(runtime, {})
    bootstrap = spec.get("project_gate_bootstrap", {}) if isinstance(spec, dict) else {}
    status = bootstrap.get("delivery_status") if isinstance(bootstrap, dict) else None
    declared_registration = bootstrap.get("registration") if isinstance(bootstrap, dict) else None
    if status == "verified" and (not registered or declared_registration != "registered"):
        audit.fail(runtime, "bootstrap_wiring", "verified bootstrap delivery is not registered")
    elif status in {"unsupported", "not_verified"} and (registered or declared_registration != "deferred"):
        audit.fail(runtime, "bootstrap_wiring", f"registered bootstrap requires verified delivery status, got {status}")
    elif status in {"verified", "unsupported", "not_verified"}:
        audit.pass_(runtime, "bootstrap_wiring", f"bootstrap delivery={status}; registration={registered}")


def audit_claude(audit: Audit) -> None:
    settings = audit.load_json(".claude/settings.json", "claude", "hook_wiring")
    if settings is not None:
        pre_tool = settings.get("hooks", {}).get("PreToolUse", [])
        serialized = json.dumps(pre_tool)
        required = ["enforce-agent-boundaries.js", "block-recursive-agent.js"]
        missing = [item for item in required if item not in serialized]
        if missing:
            audit.fail("claude", "hook_wiring", f"PreToolUse missing hooks: {missing}")
        else:
            audit.pass_("claude", "hook_wiring", "PreToolUse wires boundary and recursion guards")
        subagent_start = settings.get("hooks", {}).get("SubagentStart", [])
        audit_bootstrap_wiring(audit, "claude", "project-gate-bootstrap.mjs" in json.dumps(subagent_start))

    source = audit.read_text(
        ".claude/hooks/enforce-agent-boundaries.js",
        "claude",
        "hook_contract",
    )
    if source:
        checks = {
            "agent_type identity": "input.agent_type || input.agentType",
            "PreToolUse deny output": 'hookEventName: "PreToolUse"',
            "decision deny": 'permissionDecision: "deny"',
            "testable evaluate export": "module.exports = { classifyMcpTool, evaluate, isSafeShellCommand }",
        }
        for label, needle in checks.items():
            if needle not in source:
                audit.fail("claude", "hook_contract", f"missing {label}")
            else:
                audit.pass_("claude", "hook_contract", label)
        for role in sorted(READ_ONLY_ROLES):
            if f'"{role}"' not in source:
                audit.fail("claude", "hook_contract", f"hook missing protected role {role}")

    catalog = audit.read_text(".claude/CLAUDE.md", "claude", "child_preflight")
    required_phrases = [
        "A spawned Claude subagent runs as an independent context.",
        "CONTEXT_GATE.md",
        "repository/workspace root",
    ]
    missing = [item for item in required_phrases if item not in catalog]
    if missing:
        audit.fail("claude", "child_preflight", f"catalog missing child-preflight anchors: {missing}")
    else:
        audit.pass_("claude", "child_preflight", "spawned-agent gate preflight remains explicit")


def parse_codex_agent(audit: Audit, role: str) -> dict[str, Any] | None:
    relative = f".codex/agents/{role}.toml"
    text = audit.read_text(relative, "codex", "agent_profiles")
    if not text:
        return None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        audit.fail("codex", "agent_profiles", f"invalid TOML in {relative}: {exc}")
        return None


def audit_codex(audit: Audit) -> None:
    expected_read_only = READ_ONLY_ROLES | RETURN_ONLY_ROLES
    for role in sorted(ALL_ROLES):
        data = parse_codex_agent(audit, role)
        if data is None:
            continue

        expected_sandbox = "read-only" if role in expected_read_only else "workspace-write"
        sandbox = data.get("sandbox_mode")
        if sandbox != expected_sandbox:
            audit.fail(
                "codex",
                "sandbox_profiles",
                f"{role}: expected sandbox_mode={expected_sandbox!r}, got {sandbox!r}",
            )
        else:
            audit.pass_("codex", "sandbox_profiles", f"{role}: {sandbox}")

        approval = data.get("approval_policy")
        if approval not in {"never", "on-request"}:
            audit.fail(
                "codex",
                "approval_profiles",
                f"{role}: unsupported project approval_policy {approval!r}",
            )

    catalog = audit.read_text(".codex/AGENTS.md", "codex", "child_preflight")
    required_phrases = [
        "Every `spawn_agent(...)` invocation is an independent agent context.",
        "CONTEXT_GATE.md",
        "repository/workspace root",
    ]
    missing = [item for item in required_phrases if item not in catalog]
    if missing:
        audit.fail("codex", "child_preflight", f"catalog missing child-preflight anchors: {missing}")
    else:
        audit.pass_("codex", "child_preflight", "spawned-agent gate preflight remains explicit")

    hooks = audit.load_json(".codex/hooks.json", "codex", "bootstrap_wiring")
    if hooks is not None:
        subagent_start = hooks.get("hooks", {}).get("SubagentStart", [])
        audit_bootstrap_wiring(audit, "codex", "project-gate-bootstrap.mjs" in json.dumps(subagent_start))


def parse_omp_tools(text: str) -> set[str]:
    match = re.search(r"(?m)^tools:\s*\n([\s\S]*?)(?=^spawns:)", text)
    if not match:
        return set()
    return set(re.findall(r"(?m)^\s+-\s+([A-Za-z0-9_-]+)\s*$", match.group(1)))


def audit_omp(audit: Audit) -> None:
    config = audit.read_text(".omp/config.yml", "omp", "project_config")
    audit_bootstrap_wiring(audit, "omp", "./.omp/extensions/project-gate-bootstrap.mjs" in config)
    required_config = [
        "./.omp/extensions/enforce-agent-boundaries.mjs",
        "maxRecursionDepth: 2",
        "./.omp/extensions/nested-delegation-guard.mjs",
        "- task",
        "- sonic",
    ]
    missing = [item for item in required_config if item not in config]
    if missing:
        audit.fail("omp", "project_config", f"missing project runtime controls: {missing}")
    else:
        audit.pass_("omp", "project_config", "project extension and recursion/agent controls are wired")

    extension = audit.read_text(
        ".omp/extensions/enforce-agent-boundaries.mjs",
        "omp",
        "extension_contract",
    )
    if not re.search(r"(?m)^export\s+default\s+function\b", extension):
        audit.fail("omp", "extension_contract", "missing default-exported extension factory")
    else:
        audit.pass_("omp", "extension_contract", "default-exported extension factory")

    if "module.exports" in extension:
        audit.fail("omp", "extension_contract", "CommonJS module.exports is not a supported project extension contract")

    extension_needles = {
        "pre-exec tool_call interception": 'pi.on("tool_call"',
        "resolved agent identity": "ctx?.agent?.name",
        "blocking return": "return { block: true, reason }",
    }
    for label, needle in extension_needles.items():
        if needle not in extension:
            audit.fail("omp", "extension_contract", f"missing {label}")
        else:
            audit.pass_("omp", "extension_contract", label)

    gate = audit.read_text(".omp/AGENTS.md", "omp", "child_preflight")
    required_gate = [
        "Mandatory child gate preflight",
        "resolved task role",
        "model-sensitive gate resolution",
    ]
    missing_gate = [item for item in required_gate if item not in gate]
    if missing_gate:
        audit.fail("omp", "child_preflight", f"gate missing child-preflight anchors: {missing_gate}")
    else:
        audit.pass_("omp", "child_preflight", "child gate preflight remains explicit")

    for role in sorted(ALL_ROLES):
        relative = f".omp/agents/{role}.md"
        text = audit.read_text(relative, "omp", "agent_profiles")
        if not text:
            continue
        expected = ["explorer", "worker"] if role == "implementer" else (["explorer"] if role in {"planner", "code_reviewer"} else [])
        spawn_match = re.search(r"(?m)^spawns:\s*(\[\])?\s*\n((?:[ \t]+-[^\n]+\n)*)", text)
        if spawn_match is None:
            audit.fail("omp", "agent_profiles", f"{role}: missing spawn policy")
        else:
            actual = re.findall(r"(?m)^[ \t]+-\s*([A-Za-z_][\w-]*)\s*$", spawn_match.group(2))
            if actual != expected or (spawn_match.group(1) is not None and expected):
                audit.fail("omp", "agent_profiles", f"{role}: expected nested allowlist {expected}, got {actual}")
        tools = parse_omp_tools(text)

        if role in READ_ONLY_ROLES:
            forbidden = tools & {"bash", "edit", "write"}
            if forbidden:
                audit.fail(
                    "omp",
                    "agent_profiles",
                    f"{role}: read-only adapter exposes {sorted(forbidden)}",
                )
        elif role in WORKSPACE_WRITE_ANALYSIS_ROLES:
            missing_tools = {"bash", "edit", "write"} - tools
            if missing_tools:
                audit.fail(
                    "omp",
                    "agent_profiles",
                    f"{role}: workspace-write analysis profile missing {sorted(missing_tools)}",
                )
        elif role == "code_reviewer":
            if {"edit", "write"} & tools or "bash" not in tools:
                audit.fail(
                    "omp",
                    "agent_profiles",
                    "code_reviewer must be return-only with guarded bash and no edit/write",
                )
        elif role == "planner":
            missing_tools = {"bash", "edit", "write"} - tools
            if missing_tools:
                audit.fail(
                    "omp",
                    "agent_profiles",
                    f"planner write scope regressed; missing {sorted(missing_tools)}",
                )


def run_live_probe(
    audit: Audit,
    runtime: str,
    spec: dict[str, Any],
    *,
    strict_live: bool,
    env: dict[str, str] | None,
) -> None:
    executable = str(spec.get("executable", runtime))
    search_path = (env or os.environ).get("PATH")
    resolved = shutil.which(executable, path=search_path)
    if not resolved:
        message = f"{executable!r} is not installed on PATH; live probe skipped"
        if strict_live:
            audit.fail(runtime, "live_probe", message)
        else:
            audit.warn(runtime, "live_probe", message)
        return

    audit.pass_(runtime, "live_probe", f"found executable: {resolved}")

    for label, args_key in (("version", "version_args"), ("help", "help_args")):
        args = spec.get(args_key, [])
        if not isinstance(args, list):
            audit.fail(runtime, "live_probe", f"{args_key} must be an array")
            continue
        try:
            result = subprocess.run(
                [resolved, *map(str, args)],
                cwd=audit.root,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
                env=env,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            audit.fail(runtime, "live_probe", f"{label} probe failed to execute: {exc}")
            continue

        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0:
            audit.fail(
                runtime,
                "live_probe",
                f"{label} probe exited {result.returncode}: {output.strip()[:300]}",
            )
            continue
        if not output.strip():
            audit.fail(runtime, "live_probe", f"{label} probe returned no output")
            continue
        audit.pass_(runtime, "live_probe", f"{label} probe executed successfully")

        if label == "help":
            normalized = output.lower()
            for needle in spec.get("help_needles", []):
                if str(needle).lower() not in normalized:
                    audit.fail(runtime, "live_probe", f"help surface missing {needle!r}")
                else:
                    audit.pass_(runtime, "live_probe", f"help exposes {needle}")


def run_audit(
    root: Path,
    *,
    live: bool = False,
    strict_live: bool = False,
    env: dict[str, str] | None = None,
) -> Audit:
    audit = Audit(root)
    manifest = load_manifest(audit)
    audit.bootstrap_manifest = manifest or {}
    audit_claude(audit)
    audit_codex(audit)
    audit_omp(audit)

    if live and manifest is not None:
        runtimes = manifest.get("runtimes", {})
        if isinstance(runtimes, dict):
            for runtime in ("claude", "codex", "omp"):
                spec = runtimes.get(runtime)
                if isinstance(spec, dict):
                    run_live_probe(
                        audit,
                        runtime,
                        spec,
                        strict_live=strict_live,
                        env=env,
                    )

    return audit


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--live", action="store_true", help="Probe installed runtime executables.")
    parser.add_argument(
        "--strict-live",
        action="store_true",
        help="Treat missing runtime executables as failures. Implies --live.",
    )
    parser.add_argument("--json", action="store_true", dest="json_output")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    audit = run_audit(
        args.root,
        live=args.live or args.strict_live,
        strict_live=args.strict_live,
    )

    failures = [item for item in audit.findings if item.level == "FAIL"]
    warnings = [item for item in audit.findings if item.level == "WARN"]

    if args.json_output:
        print(
            json.dumps(
                {
                    "status": "fail" if failures else "pass",
                    "failures": len(failures),
                    "warnings": len(warnings),
                    "findings": [asdict(item) for item in audit.findings],
                },
                indent=2,
            )
        )
    else:
        for item in audit.findings:
            print(f"[{item.level}] {item.runtime}/{item.check}: {item.message}")
        print(
            f"Runtime compatibility audit: "
            f"{'FAILED' if failures else 'PASSED'} "
            f"({len(failures)} failures, {len(warnings)} warnings)."
        )

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
