#!/usr/bin/env python3
"""Validate cross-runtime agent contracts without generating any files."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
CANONICAL_DIR = ROOT / ".agents" / "agent_instructions"

SPECIAL_CANONICAL_FILES = {"README.md", "CONTEXT_GATE.md", "SOURCE_TRUST.md"}
READ_ONLY_ROLES = {"thinker", "uiux_designer"}
DELEGATED_WRITE_ROLES = {"worker"}
WORKSPACE_WRITE_ANALYSIS_ROLES = {"req_analyzer", "explorer"}
RETURN_ONLY_ROLES = {"code_reviewer"}
CODEX_READ_ONLY_ROLES = READ_ONLY_ROLES | RETURN_ONLY_ROLES
OMP_MODEL_ALIASES = {
    "req_analyzer": "analyze",
    "explorer": "explore",
    "thinker": "thinker",
    "worker": "worker",
    "planner": "plan",
    "implementer": "implement",
    "tester": "test",
    "code_reviewer": "review",
    "uiux_designer": "design",
}

errors: list[str] = []

# Two-phase testing contract markers: relative file -> ((marker, verification case), ...).
# Short stable strings that the canonical files must keep; they pin the role/orchestrator
# declarations that cannot be checked structurally (VP-005, VP-006, VP-008). The entries labelled
# VP-013 pin the testing-efficiency rules: PRE tier inputs, selective feedback, the draft-plan
# dispatch ban, the stage script's write boundary, and null-not-zero telemetry.
TWO_PHASE_MARKERS: dict[str, tuple[tuple[str, str], ...]] = {
    ".agents/agent_instructions/planner.md": (
        ("lacks a core requirement, behavior, observable interface, or deterministic expected result must not bypass planner revision", "VP-005"),
        ("When compile/build validation alone is sufficient, record `zero_obligation_rationale` instead", "VP-005"),
    ),
    ".agents/agent_instructions/implementer.md": (
        ("Approved baseline feedback is execute-only local feedback: re-run exactly the commands listed in the approved `base_spec_test_manifest`", "VP-005"),
        ("Record it under `implementation_feedback` as `[] {artifact_id, command, exit_code, result: passed | failed}`", "VP-005"),
        ("`implementation_feedback` is not final evidence, is not reusable by `TESTING`, and is never copied into `test_report.case_results`", "VP-005"),
        ("Selective feedback: run only the approved manifest commands that cover the behavior you are currently changing", "VP-013"),
    ),
    ".agents/agent_instructions/playbooks/tester/pre_implementation.md": (
        ("`expected_red` with reason `behavioral_mismatch`", "VP-006"),
        ("`expected_red` with reason `planned_missing_contract`", "VP-006"),
        ("a narrow readiness exception with a stated reason; `not_executed` creates no pass evidence", "VP-006"),
        ("arbitrary import error, missing tool/service/credential, and harness failure are not red", "VP-006"),
        ("PRE observations are not final evidence: they raise no final coverage counter and cannot satisfy `tests_passed`", "VP-005"),
    ),
    ".agents/orchestration/models/pre-test-report.sample.yaml": (
        ("observation: expected_red | passed | not_executed | blocked", "VP-006"),
    ),
    ".agents/agent_instructions/playbooks/tester/final_testing.md": (
        ("`new_harness_or_dependency` (a new harness, framework, dependency, or integration environment is needed)", "VP-008"),
        ("`unverified_behavior_or_consumer` (a new behavior/contract expectation or broader unverified consumer surface appears)", "VP-008"),
        ("`second_batch_required` (a second expanding amendment batch is needed)", "VP-008"),
        ("`budget_exhausted` (the cycle's finite design budget is used)", "VP-008"),
        ("1. Setup/fixture/adapter change with unchanged behavior and assertions: allowed within approved verification scope", "VP-008"),
        ("Retire a baseline artifact only when its requirement has an approved retirement or another artifact fully replaces its coverage", "VP-008"),
        ("design budget against actual usage with expansion reasons, runner time separately, and residual risks", "VP-008"),
        ("Stop and return `gap_report[] {gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason}`", "VP-008"),
    ),
    ".agents/orchestration/models/test-report.sample.yaml": (
        ("runner_seconds: 0", "VP-008"),
        ("action: kept | updated | added | retired", "VP-008"),
    ),
    ".agents/agent_instructions/tester.md": (
        ("Never report `passed` while a mandatory `gap_report` entry is unresolved or a mandatory core obligation lacks a concrete assertion", "VP-008"),
    ),
    ".agents/orchestration/contracts/TESTING_CONTRACT.md": (
        ("Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation.", "VP-002"),
        ("creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass", "VP-006"),
        ("`TESTING` performs one consolidated assessment/amendment batch by default", "VP-008"),
        ("Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly", "VP-008"),
        ("runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate", "VP-008"),
        ("a mandatory gap blocks completion and routes to `BLOCKED`/planning handling", "VP-008"),
        ("### Definition-version resume and migration", "VP-009"),
        ("PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta", "VP-013"),
        ("Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default", "VP-013"),
        ("A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable", "VP-013"),
    ),
    ".agents/orchestration/contracts/RUNTIME_CONTRACT.md": (
        ("`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`", "VP-013"),
        ("a value the runtime cannot supply is recorded as `null`, never `0`", "VP-013"),
    ),
}


def fail(path: Path | str, message: str) -> None:
    try:
        shown = Path(path).relative_to(ROOT).as_posix()
    except (TypeError, ValueError):
        shown = str(path)
    errors.append(f"{shown}: {message}")


def read_text(path: Path) -> str:
    if not path.is_file():
        fail(path, "missing required file")
        return ""
    return path.read_text(encoding="utf-8")


def canonical_roles() -> list[str]:
    if not CANONICAL_DIR.is_dir():
        fail(CANONICAL_DIR, "missing canonical instruction directory")
        return []
    return sorted(
        path.stem
        for path in CANONICAL_DIR.glob("*.md")
        if path.name not in SPECIAL_CANONICAL_FILES
    )


def parse_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    text = read_text(path)
    if not text:
        return {}, ""
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        fail(path, "missing Markdown frontmatter")
        return {}, text

    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        field = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if field:
            fields[field.group(1)] = field.group(2).strip()
    return fields, text


def parse_codex(path: Path) -> tuple[dict, str]:
    text = read_text(path)
    if not text:
        return {}, ""
    try:
        return tomllib.loads(text), text
    except tomllib.TOMLDecodeError as exc:
        fail(path, f"invalid TOML: {exc}")
        return {}, text


def require_pointer(path: Path, text: str, role: str) -> None:
    pointer = f".agents/agent_instructions/{role}.md"
    if pointer not in text:
        fail(path, f"does not reference canonical instruction {pointer}")


def validate_claude(role: str) -> None:
    path = ROOT / ".claude" / "agents" / f"{role}.md"
    fields, text = parse_frontmatter(path)
    if not text:
        return
    if fields.get("name") != role:
        fail(path, f"frontmatter name must be {role!r}, got {fields.get('name')!r}")
    require_pointer(path, text, role)

    if role in READ_ONLY_ROLES:
        denied = {
            item.strip()
            for item in fields.get("disallowedTools", "").split(",")
            if item.strip()
        }
        missing = {"Edit", "Write", "NotebookEdit"} - denied
        if missing:
            fail(path, f"read-only role must deny {sorted(missing)}")
        if fields.get("permissionMode") != "dontAsk":
            fail(path, "read-only role must use permissionMode: dontAsk")

    if role in DELEGATED_WRITE_ROLES:
        if fields.get("permissionMode") != "default":
            fail(path, "delegated writer must use permissionMode: default")
        denied = {item.strip() for item in fields.get("disallowedTools", "").split(",") if item.strip()}
        if {"Edit", "Write"} & denied:
            fail(path, "delegated writer must allow Edit and Write")

    if role in WORKSPACE_WRITE_ANALYSIS_ROLES:
        denied = {
            item.strip()
            for item in fields.get("disallowedTools", "").split(",")
            if item.strip()
        }
        unexpected = {"Edit", "Write"} & denied
        if unexpected:
            fail(path, f"workspace-write analysis role must not deny {sorted(unexpected)}")


def validate_codex(role: str) -> None:
    path = ROOT / ".codex" / "agents" / f"{role}.toml"
    data, text = parse_codex(path)
    if not text:
        return
    if data.get("name") != role:
        fail(path, f"name must be {role!r}, got {data.get('name')!r}")
    require_pointer(path, text, role)

    expected_sandbox = "read-only" if role in CODEX_READ_ONLY_ROLES else "workspace-write"
    if data.get("sandbox_mode") != expected_sandbox:
        fail(path, f"sandbox_mode must be {expected_sandbox!r}")
    if role in DELEGATED_WRITE_ROLES and (data.get("approval_policy") != "on-request" or data.get("model_reasoning_effort") != "max"):
        fail(path, "delegated writer requires on-request approval and max effort")

    if role in READ_ONLY_ROLES and data.get("approval_policy") != "never":
        fail(path, "read-only role must use approval_policy = 'never'")


def validate_omp(role: str) -> None:
    path = ROOT / ".omp" / "agents" / f"{role}.md"
    fields, text = parse_frontmatter(path)
    if not text:
        return
    if fields.get("name") != role:
        fail(path, f"frontmatter name must be {role!r}, got {fields.get('name')!r}")
    require_pointer(path, text, role)

    expected_alias = OMP_MODEL_ALIASES.get(role)
    if expected_alias is None:
        fail(path, "missing OMP model-role mapping in validator policy")
    elif fields.get("model") != f'"@{expected_alias}"':
        fail(path, f'model must resolve through "@{expected_alias}"')

    # OMP-only nested role allowlist; Claude and Codex adapters remain unchanged.
    expected_children = ["explorer", "worker"] if role == "implementer" else (["explorer"] if role in {"planner", "code_reviewer"} else [])
    match = re.search(r"(?m)^spawns:\s*(\[\])?\s*\n((?:[ \t]+-[^\n]+\n)*)", text)
    if match is None:
        fail(path, "missing OMP spawns declaration")
    else:
        actual_children = re.findall(r"(?m)^[ \t]+-\s*([A-Za-z_][\w-]*)\s*$", match.group(2))
        if (match.group(1) is not None and expected_children) or actual_children != expected_children:
            fail(path, f"OMP nested spawn allowlist expected {expected_children}, got {actual_children}")

    if role in READ_ONLY_ROLES:
        forbidden = re.findall(r"(?m)^\s+-\s+(edit|write|bash)\s*$", text)
        if forbidden:
            fail(path, f"read-only OMP role exposes mutating shell/write tools: {sorted(set(forbidden))}")

    if role in WORKSPACE_WRITE_ANALYSIS_ROLES:
        exposed = set(re.findall(r"(?m)^\s+-\s+(edit|write|bash)\s*$", text))
        missing = {"edit", "write", "bash"} - exposed
        if missing:
            fail(path, f"workspace-write analysis role missing tools: {sorted(missing)}")

    if role in DELEGATED_WRITE_ROLES:
        required_tools = {"edit", "write", "bash"}
        declared = set(re.findall(r"(?m)^\s+-\s+(edit|write|bash)\s*$", text))
        if not required_tools.issubset(declared):
            fail(path, f"delegated writer missing required tools: {sorted(required_tools - declared)}")

    if role in RETURN_ONLY_ROLES:
        forbidden = re.findall(r"(?m)^\s+-\s+(edit|write)\s*$", text)
        if forbidden:
            fail(path, f"return-only OMP role exposes workspace write tools: {sorted(set(forbidden))}")
        if not re.search(r"(?m)^\s+-\s+bash\s*$", text):
            fail(path, "return-only OMP role must expose bash for guarded Git inspection")


def validate_no_orphan_adapters(roles: list[str]) -> None:
    expected = set(roles)
    runtime_dirs = (
        (ROOT / ".claude" / "agents", ".md"),
        (ROOT / ".codex" / "agents", ".toml"),
        (ROOT / ".omp" / "agents", ".md"),
    )
    for directory, suffix in runtime_dirs:
        if not directory.is_dir():
            fail(directory, "missing runtime agent directory")
            continue
        actual = {path.stem for path in directory.glob(f"*{suffix}")}
        orphaned = sorted(actual - expected)
        if orphaned:
            fail(directory, f"orphan adapters without canonical roles: {orphaned}")


def validate_claude_hook_wiring() -> None:
    path = ROOT / ".claude" / "settings.json"
    text = read_text(path)
    if not text:
        return
    try:
        settings = json.loads(text)
    except json.JSONDecodeError as exc:
        fail(path, f"invalid JSON: {exc}")
        return

    pre_tool_use = settings.get("hooks", {}).get("PreToolUse", [])
    serialized = json.dumps(pre_tool_use)
    if "enforce-agent-boundaries.js" not in serialized:
        fail(path, "read-only boundary hook is not wired under hooks.PreToolUse")
    if "block-recursive-agent.js" not in serialized:
        fail(path, "same-type recursion hook is not wired under hooks.PreToolUse")


def validate_repository_hook_targets() -> None:
    """Check explicit repository script references without parsing shell commands."""
    pattern = re.compile(r"((?:\.agents|\.claude|\.codex|\.omp)(?:[\\/][A-Za-z0-9_.-]+)+\.(?:py|mjs|js))")

    def command_values(value: object) -> list[str]:
        if isinstance(value, list):
            return [item for entry in value for item in command_values(entry)]
        if not isinstance(value, dict):
            return []
        values = [str(value[key]) for key in ("command", "commandWindows") if isinstance(value.get(key), str)]
        return values + [item for entry in value.values() for item in command_values(entry)]

    for relative in (".codex/hooks.json", ".claude/settings.json"):
        path = ROOT / relative
        text = read_text(path)
        try:
            config = json.loads(text)
        except json.JSONDecodeError:
            continue
        for command in command_values(config.get("hooks", {})):
            for target in pattern.findall(command):
                normalized = target.replace("\\", "/")
                if not (ROOT / normalized).is_file():
                    fail(path, f"configured hook command target does not exist: {normalized}")


def validate_catalogs(roles: list[str]) -> None:
    claude_path = ROOT / ".claude" / "CLAUDE.md"
    codex_path = ROOT / ".codex" / "AGENTS.md"
    omp_path = ROOT / ".omp" / "AGENTS.md"
    shared_path = CANONICAL_DIR / "README.md"

    claude = read_text(claude_path)
    codex = read_text(codex_path)
    omp = read_text(omp_path)
    shared = read_text(shared_path)

    for role in roles:
        heading = re.compile(rf"(?m)^#{{2,3}}\s+`{re.escape(role)}`\s*$")
        if claude and not heading.search(claude):
            fail(claude_path, f"catalog missing role heading {role!r}")
        if codex and not heading.search(codex):
            fail(codex_path, f"catalog missing role heading {role!r}")
        if omp and f"`{role}`" not in omp:
            fail(omp_path, f"catalog/gate does not mention role {role!r}")

        if shared:
            required_fragments = (
                f"`{role}.md`",
                f"`.claude/agents/{role}.md`",
                f"`.codex/agents/{role}.toml`",
                f"`.omp/agents/{role}.md`",
            )
            for fragment in required_fragments:
                if fragment not in shared:
                    fail(shared_path, f"mapping missing {fragment}")


def validate_shared_policies() -> None:
    source_trust = CANONICAL_DIR / "SOURCE_TRUST.md"
    context_gate = CANONICAL_DIR / "CONTEXT_GATE.md"
    trust_text = read_text(source_trust)
    gate_text = read_text(context_gate)
    if trust_text and "Evidence-plane sources" not in trust_text:
        fail(source_trust, "missing evidence-plane source policy")
    if gate_text and "SOURCE_TRUST.md" not in gate_text:
        fail(context_gate, "context gate does not reference SOURCE_TRUST.md")


def validate_playbook_references(roles: list[str]) -> None:
    referenced: set[Path] = set()
    pattern = re.compile(
        r"`(\.agents/agent_instructions/(?:playbooks|review_playbooks)/[^`]+\.md)`"
    )

    for role in roles:
        role_path = CANONICAL_DIR / f"{role}.md"
        text = read_text(role_path)
        for match in pattern.findall(text):
            target = ROOT / match
            referenced.add(target)
            if not target.is_file():
                fail(role_path, f"references missing playbook {match}")

    existing: set[Path] = set()
    for directory_name in ("playbooks", "review_playbooks"):
        directory = CANONICAL_DIR / directory_name
        if directory.is_dir():
            existing.update(directory.rglob("*.md"))

    for path in sorted(existing - referenced):
        fail(path, "playbook is not referenced by any canonical role instruction")


def validate_read_only_hook() -> None:
    path = ROOT / ".claude" / "hooks" / "enforce-agent-boundaries.js"
    text = read_text(path)
    if not text:
        return
    for role in sorted(READ_ONLY_ROLES):
        if f'"{role}"' not in text:
            fail(path, f"read-only hook does not include role {role!r}")


def validate_omp_boundary_extension() -> None:
    config_path = ROOT / ".omp" / "config.yml"
    extension_path = ROOT / ".omp" / "extensions" / "enforce-agent-boundaries.mjs"
    config = read_text(config_path)
    extension = read_text(extension_path)

    if config and "./.omp/extensions/enforce-agent-boundaries.mjs" not in config:
        fail(config_path, "OMP boundary extension is not wired through project config")

    if extension:
        if not re.search(r"(?m)^export\s+default\s+function\b", extension):
            fail(extension_path, "OMP boundary extension must default-export a factory function")
        if "module.exports" in extension:
            fail(extension_path, "OMP boundary extension must not use CommonJS module.exports")
        if 'pi.on("tool_call"' not in extension:
            fail(extension_path, "OMP boundary extension does not register tool_call interception")
        for role in sorted(READ_ONLY_ROLES | RETURN_ONLY_ROLES):
            if f'"{role}"' not in extension:
                fail(extension_path, f"OMP boundary extension does not include protected role {role!r}")
        for tool in ("write", "edit"):
            if f'"{tool}"' not in extension:
                fail(extension_path, f"OMP boundary extension does not guard tool {tool!r}")


def validate_omp_model_roles(roles: list[str]) -> None:
    path = ROOT / ".omp" / "config.yml"
    text = read_text(path)
    if not text:
        return

    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "modelRoles:") + 1
    except StopIteration:
        fail(path, "missing modelRoles section")
        return

    aliases: set[str] = set()
    for line in lines[start:]:
        if line and not line.startswith((" ", "\t")):
            break
        match = re.match(r"^\s{2}([A-Za-z_][\w-]*):", line)
        if match:
            aliases.add(match.group(1))

    for role in roles:
        alias = OMP_MODEL_ALIASES.get(role)
        if alias is None:
            fail(path, f"validator has no OMP alias mapping for canonical role {role!r}")
        elif alias not in aliases:
            fail(path, f"modelRoles missing alias {alias!r} required by {role!r}")


def validate_tester_modularity() -> None:
    """Guard phase routing, PRE scoped evidence and final blocked decisions.

    Marker tests alone do not catch misplaced rules: the correct phase must load
    its own procedure and must not inherit unrelated write/report requirements.
    """
    core_path = CANONICAL_DIR / "tester.md"
    pre_path = CANONICAL_DIR / "playbooks" / "tester" / "pre_implementation.md"
    final_path = CANONICAL_DIR / "playbooks" / "tester" / "final_testing.md"
    pre_model_path = ROOT / ".agents/orchestration/models/pre-test-report.sample.yaml"
    final_model_path = ROOT / ".agents/orchestration/models/test-report.sample.yaml"
    core = read_text(core_path)
    pre = read_text(pre_path)
    final = read_text(final_path)
    pre_model = read_text(pre_model_path)
    final_model = read_text(final_model_path)

    def required(path: Path, content: str, marker: str, message: str) -> None:
        if content and marker not in content:
            fail(path, message)

    for profile, path, content, markers in (
        ("core", core_path, core, (
            "**Only for orchestrated `PRE_IMPLEMENT_TESTING` and final `TESTING`**",
            "**No PRE/final execution-plan references, `cycle_token`, liveness sidecar, or test-report slot are required for feasibility**",
            "**Only on a `PRE_IMPLEMENT_TESTING` or `TESTING` stage dispatch with a `cycle_token`**",
            "**Do not create or require this sidecar for feasibility or approved early preparation.**",
            "**stable interfaces, separate ownership, and a checked execution snapshot**",
            "**For every selected final case, verify an explicit `execute` or `reuse` decision",
            "**A selected required case that cannot execute and has no valid passed reuse evidence makes final `test_report.status: blocked`",
        )),
        ("PRE", pre_path, pre, (
            "## PRE scoped execution and evidence",
            "`expected_test_ids`",
            "`run_scoped_tests.py`",
            "`validate_test_scope_selector.py --root <workspace> --execution-plan <plan.json> --evidence <evidence.json>`",
            "`pre_classification: expected_red`",
            "`expected_red_reason: behavioral_mismatch`",
            "genuine failed assertion outcome",
            "file path, wildcard, or broad discovery result is never a fallback",
        )),
        ("final", final_path, final, (
            "current final `test_execution_plan`",
            "mapped executable check, valid reuse evidence, or an explicitly justified blocked result",
            "inactive conditional case is an exclusion",
            "final adopted scoped execution requires post-run input snapshot validation",
        )),
    ):
        for marker in markers:
            required(path, content, marker, f"tester {profile} missing mandatory guard: {marker}")

    for marker in (
        "## Phase resolution — before loading any phase playbook",
        "Read `current_state` from the orchestrator's **current dispatch envelope**",
        "`current_state: PRE_IMPLEMENT_TESTING` → `pre_implementation`",
        "`current_state: TESTING` → `post_implementation`",
        "Explicit standalone `profile: feasibility`",
        "a conflicting profile/runtime state",
        "**Never assume `TESTING` because it is the default profile",
        "`testing_source_state`, `source_state`, `tier: micro`",
        "do not load both phase playbooks as a default",
    ):
        required(core_path, core, marker, f"tester phase resolution guard missing: {marker}")

    prompt_path = ROOT / ".agents/orchestration/contracts/SUBAGENT_TASK_PROMPT_TEMPLATE.md"
    dispatch_path = ROOT / ".agents/orchestration/contracts/DISPATCH_CONTRACT.md"
    required(prompt_path, read_text(prompt_path),
             "state the exact `current_state: PRE_IMPLEMENT_TESTING` or `current_state: TESTING` from the validated dispatch envelope",
             "tester prompt must communicate the authoritative dispatch phase")
    required(dispatch_path, read_text(dispatch_path),
             "explicitly echo the validated envelope's `current_state`",
             "tester dispatcher must explicitly pass current_state")

    required(core_path, core,
             "**read in full** `.agents/agent_instructions/playbooks/tester/pre_implementation.md` before PRE actions",
             "tester must load PRE playbook before PRE actions")
    required(core_path, core,
             "**read in full** `.agents/agent_instructions/playbooks/tester/final_testing.md` before final testing actions",
             "tester must load final playbook before final testing actions")
    if final and any(marker in final for marker in (
        "`pre_classification: expected_red`",
        "`expected_red_reason: behavioral_mismatch`",
        "In PRE, follow the bounded main-case",
    )):
        fail(final_path, "PRE-only scoped classification must live in PRE playbook")

    for marker in ("context_preflight:", "repository_root:", "runtime:",
                   "resolved_model:", "authoritative_gate:", "bootstrap_gate_path:",
                   "bootstrap_gate_sha256:", "role_instruction:",
                   "nested_instruction_paths:", "skills_loaded:", "pre_test_report:",
                   "cycle_token:"):
        required(pre_model_path, pre_model, marker, f"PRE report model missing {marker}")
    for marker in ("test_report:", "cycle_token:", "case_results:", "execution:",
                   "failures:", "coverage:", "conclusion:"):
        required(final_model_path, final_model, marker, f"final report model missing {marker}")


def validate_two_phase_markers() -> None:
    for relative, markers in TWO_PHASE_MARKERS.items():
        path = ROOT / relative
        text = read_text(path)
        if not text:
            continue
        for marker, vp_case in markers:
            if marker not in text:
                fail(path, f"missing two-phase testing contract marker ({vp_case}): {marker!r}")


def configure_root(root: Path) -> None:
    global ROOT, CANONICAL_DIR
    ROOT = root.resolve()
    CANONICAL_DIR = ROOT / ".agents" / "agent_instructions"
    errors.clear()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Repository root to validate. Defaults to the validator's repository.",
    )
    return parser.parse_args()


def main(root: Path = DEFAULT_ROOT) -> int:
    configure_root(root)
    roles = canonical_roles()
    if not roles:
        fail(CANONICAL_DIR, "no canonical roles discovered")
    else:
        unknown_mappings = set(OMP_MODEL_ALIASES) - set(roles)
        if unknown_mappings:
            fail(
                ".agents/scripts/validate_agent_contracts.py",
                f"OMP alias policy contains non-canonical roles: {sorted(unknown_mappings)}",
            )

    for role in roles:
        validate_claude(role)
        validate_codex(role)
        validate_omp(role)

    validate_no_orphan_adapters(roles)
    validate_shared_policies()
    validate_playbook_references(roles)
    validate_catalogs(roles)
    validate_read_only_hook()
    validate_claude_hook_wiring()
    validate_repository_hook_targets()
    validate_omp_boundary_extension()
    validate_omp_model_roles(roles)
    validate_two_phase_markers()
    validate_tester_modularity()

    if errors:
        print("Agent contract validation FAILED:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(
        f"Agent contract validation passed: {len(roles)} canonical roles "
        f"are aligned across Claude, Codex, and OMP."
    )
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root))
