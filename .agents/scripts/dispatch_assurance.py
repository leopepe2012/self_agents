#!/usr/bin/env python3
"""Local, fail-closed prepare/bind/accept assurance for an agent dispatch."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from check_knowledge_targets import link_ancestor
from validate_subagent_dispatch import STATES, validate as validate_legacy

VERSION = 1
FILES = {"prepare": ("bundle.json", "prompt.txt"), "bind": ("binding.json",), "accept": ("acceptance.json",)}
BOOKKEEPING = {"bundle.json", "prompt.txt", "binding.json", "handoff.json", "acceptance.json", "submitted-prompt.txt"}
TOP = {"assurance_version", "dispatch_id", "dispatch", "objective", "references", "agent_config", "mutation", "role_payload", "allowed_events", "skill_suggestions"}
INSTRUCTION = {".codex/AGENTS.md", ".claude/CLAUDE.md", ".omp/AGENTS.md", ".agents/agent_instructions/CONTEXT_GATE.md", ".agents/agent_instructions/SOURCE_TRUST.md", ".agents/orchestration/contracts/DISPATCH_CONTRACT.md", ".agents/orchestration/contracts/TESTING_CONTRACT.md"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def safe_path(value: Any, label: str, errors: list[str]) -> str | None:
    if not string(value) or "\\" in value or ":" in value or PureWindowsPath(value).drive:
        fail(errors, f"{label}: nonempty POSIX workspace-relative path required")
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(part in {"", ".", ".."} for part in value.split("/")):
        fail(errors, f"{label}: unsafe path")
        return None
    return value


def target(root: Path, relative: str, label: str, errors: list[str], exists: bool = True) -> Path | None:
    if safe_path(relative, label, errors) is None:
        return None
    candidate = root / relative
    # Resolve each ancestor: a final regular file is insufficient when an ancestor escapes.
    current = root
    for part in PurePosixPath(relative).parts:
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        except OSError as exc:
            fail(errors, f"{label}: cannot inspect path: {exc}")
            return None
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            fail(errors, f"{label}: symlink or reparse-point path is unsupported")
            return None
    if not candidate.resolve(strict=False).is_relative_to(root.resolve()):
        fail(errors, f"{label}: outside workspace")
        return None
    if exists:
        try:
            mode = candidate.stat().st_mode
            if not stat.S_ISREG(mode):
                fail(errors, f"{label}: readable regular file required")
                return None
            candidate.read_bytes()
        except OSError as exc:
            fail(errors, f"{label}: unreadable: {exc}")
            return None
    return candidate


def load_json(path: Path, label: str, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        fail(errors, f"{label}: cannot load JSON: {exc}")
        return None


def in_or_contains(left: str, right: str) -> bool:
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def evidence_dir(root: Path, value: str, errors: list[str]) -> Path | None:
    if safe_path(value, "evidence-dir", errors) is None:
        return None
    prefix = ".agents/orchestration/runtime/"
    if not value.startswith(prefix) or not value[len(prefix):] or "/" in value[len(prefix):]:
        fail(errors, "evidence-dir: must be a new narrow child under .agents/orchestration/runtime")
        return None
    candidate = target(root, value, "evidence-dir", errors, exists=False)
    if candidate is None:
        return None
    if candidate.exists() and (candidate.is_symlink() or not candidate.is_dir()):
        fail(errors, "evidence-dir: unsafe existing directory")
    if candidate.exists():
        names = {item.name for item in candidate.iterdir()}
        if not names <= BOOKKEEPING:
            fail(errors, "evidence-dir: pre-existing unrelated content")
    return candidate


def evidence_file(root: Path, directory: Path, name: str, errors: list[str]) -> Path | None:
    path = target(root, directory.relative_to(root).as_posix() + "/" + name, f"evidence {name}", errors, exists=False)
    if path is not None and path.exists():
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                fail(errors, f"evidence {name}: regular file required")
                return None
        except OSError as exc:
            fail(errors, f"evidence {name}: cannot inspect: {exc}")
            return None
    return path


def baseline(root: Path, ignored: set[str], errors: list[str]) -> dict[str, dict[str, Any]]:
    """Index and worktree identity of each tracked or nonignored path."""
    output: dict[str, dict[str, Any]] = {}
    for option in ("--stage", "--others"):
        result = subprocess.run(["git", "ls-files", option, "--exclude-standard", "-z"], cwd=root, capture_output=True, check=False)
        if result.returncode:
            fail(errors, "baseline: Git tracked/nonignored inventory unavailable")
            return {}
        for raw in result.stdout.split(b"\0"):
            if not raw:
                continue
            relative = raw.decode("utf-8", "surrogateescape")
            index = []
            if option == "--stage":
                identity, relative = relative.split("\t", 1)
                index = [identity]
            else:
                # Git lists untracked files behind a junction; only the link itself belongs to this checkout.
                relative = link_ancestor(root, relative) or relative
            if relative not in ignored:
                output.setdefault(relative, {"index": []})["index"] += index
    for relative, record in output.items():
        record["worktree"] = None
        link = link_ancestor(root, relative)
        if link:
            record["worktree"] = {"link": os.readlink(root / link)}
            continue
        try:
            entry = (root / relative).lstat()
        except FileNotFoundError:
            continue
        # A submodule directory is only its kind; never read inside it.
        if stat.S_ISDIR(entry.st_mode) and any(identity.startswith("160000 ") for identity in record["index"]):
            record["worktree"] = {"directory": True}
            continue
        file = target(root, relative, "baseline", errors)
        if file is not None:
            record["worktree"] = {"sha256": digest(file.read_bytes()), "mode": stat.S_IMODE(entry.st_mode)}
    return output


def validate_payload(data: Any, root: Path, runtime: dict[str, Any], errors: list[str], allow_missing_work: bool = False) -> dict[str, Any] | None:
    diagnostics: list[str] = []
    if not isinstance(data, dict):
        fail(errors, "input: JSON object required")
        return None
    unknown = set(data) - TOP
    if unknown:
        fail(errors, f"input: unknown top-level fields: {', '.join(sorted(unknown))}")
    if type(data.get("assurance_version")) is not int or data.get("assurance_version") != VERSION:
        fail(errors, "assurance_version: integer 1 required")
    if not string(data.get("dispatch_id")):
        fail(errors, "dispatch_id: nonempty string required")
    dispatch = data.get("dispatch")
    if not isinstance(dispatch, dict):
        fail(errors, "dispatch: object required")
        dispatch = {}
    else:
        try:
            errors.extend(validate_legacy(root, runtime, dispatch))
        except (AttributeError, TypeError, KeyError):
            fail(errors, "dispatch: malformed legacy envelope")
    if not string(data.get("objective")):
        fail(errors, "objective: nonblank string required")
    references = data.get("references")
    normalized: dict[str, dict[str, Any]] = {}
    if not isinstance(references, list):
        fail(errors, "references: array required")
        references = []
    for index, ref in enumerate(references):
        label = f"references[{index}]"
        if not isinstance(ref, dict):
            fail(errors, f"{label}: object required")
            continue
        path = safe_path(ref.get("path"), label + ".path", errors)
        if path is None:
            continue
        category = ref.get("category")
        if not isinstance(category, str) or category not in {"instruction", "work", "evidence"}:
            fail(errors, f"{label}.category: instruction, work, or evidence required")
        for key in ("required", "active"):
            if type(ref.get(key)) is not bool:
                fail(errors, f"{label}.{key}: boolean required")
        if ref.get("required") is True and ref.get("active") is not True:
            fail(errors, f"{label}: required implies active")
        if not string(ref.get("purpose")) or not isinstance(ref.get("section_or_ids"), list) or any(not string(item) for item in ref.get("section_or_ids", [])):
            fail(errors, f"{label}: purpose and string section_or_ids required")
        selected_role = f".agents/agent_instructions/{dispatch.get('agent')}.md" if isinstance(dispatch, dict) else ""
        runtime_name = data["agent_config"].get("runtime") if isinstance(data.get("agent_config"), dict) else None
        selected_gate = {"codex": ".codex/AGENTS.md", "claude": ".claude/CLAUDE.md", "omp": ".omp/AGENTS.md"}.get(runtime_name) if isinstance(runtime_name, str) else None
        allowed_instruction = (INSTRUCTION - {".codex/AGENTS.md", ".claude/CLAUDE.md", ".omp/AGENTS.md"}) | {selected_role, selected_gate}
        if ref.get("category") == "instruction" and path not in allowed_instruction:
            fail(errors, f"{label}: unapproved instruction path")
        old = normalized.get(path)
        clean = {key: ref.get(key) for key in ("path", "category", "section_or_ids", "purpose", "required", "active")}
        if old and old != clean:
            fail(errors, f"{label}: conflicting duplicate reference metadata")
        normalized[path] = clean
        if ref.get("active") is True and not (allow_missing_work and category == "work"):
            target(root, path, label, errors)
    role = dispatch.get("agent")
    state = dispatch.get("current_state")
    required_instruction = {
        ".agents/agent_instructions/CONTEXT_GATE.md", ".agents/agent_instructions/SOURCE_TRUST.md",
        ".agents/orchestration/contracts/DISPATCH_CONTRACT.md", ".agents/orchestration/contracts/TESTING_CONTRACT.md",
        f".agents/agent_instructions/{role}.md",
    }
    raw_config = data.get("agent_config") if isinstance(data.get("agent_config"), dict) else {}
    raw_runtime = raw_config.get("runtime")
    gate = {"codex": ".codex/AGENTS.md", "claude": ".claude/CLAUDE.md", "omp": ".omp/AGENTS.md"}.get(raw_runtime) if isinstance(raw_runtime, str) else None
    if not isinstance(raw_runtime, str) or raw_runtime not in {"codex", "claude", "omp"}:
        fail(errors, "agent_config.runtime: supported runtime required")
    if gate:
        required_instruction.add(gate)
    active_instruction = {path for path, ref in normalized.items() if ref.get("category") == "instruction" and ref.get("active")}
    missing = required_instruction - active_instruction
    if missing:
        fail(errors, "references: missing required instruction references: " + ", ".join(sorted(missing)))
    config = data.get("agent_config")
    if not isinstance(config, dict):
        fail(errors, "agent_config: object required")
        config = {}
    config_path = safe_path(config.get("path"), "agent_config.path", errors)
    for key in ("runtime", "model", "reasoning_effort", "access", "permission"):
        if not string(config.get(key)):
            fail(errors, f"agent_config.{key}: nonblank string required")
    if config_path:
        target(root, config_path, "agent_config.path", errors)
    controls = config.get("controls")
    if not isinstance(controls, list):
        fail(errors, "agent_config.controls: array required")
    else:
        for item in controls:
            if not isinstance(item, dict) or not string(item.get("name")) or type(item.get("required")) is not bool or type(item.get("supported")) is not bool:
                fail(errors, "agent_config.controls: typed control required")
            elif item["required"] and not item["supported"]:
                fail(errors, f"agent_config.controls: required control unavailable: {item['name']}")
            elif not item["required"] and not item["supported"]:
                diagnostics.append(f"agent_config.controls: advisory control unavailable: {item['name']}")
    mutation = data.get("mutation")
    allowed: list[str] = []
    if not isinstance(mutation, dict) or mutation.get("serialized_window") is not True:
        fail(errors, "mutation.serialized_window: true required")
    else:
        values = mutation.get("allowed_paths")
        if not isinstance(values, list) or not values:
            fail(errors, "mutation.allowed_paths: nonempty array required")
        else:
            for item in values:
                if safe_path(item, "mutation.allowed_paths", errors):
                    allowed.append(item)
                    target(root, item, "mutation.allowed_paths", errors, exists=(root / item).exists())
            if len(allowed) != len(set(allowed)):
                fail(errors, "mutation.allowed_paths: duplicates")
            approval = runtime.get("approval") if isinstance(runtime.get("approval"), dict) else {}
            approved = approval.get("approved_scope" if role == "implementer" else "approved_verification_scope")
            if not isinstance(approved, list) or not set(allowed).issubset(set(approved)):
                fail(errors, "mutation.allowed_paths: outside approved runtime scope")
    events = data.get("allowed_events")
    if not isinstance(events, list) or not events or any(not string(item) for item in events) or len(events) != len(set(events)):
        fail(errors, "allowed_events: nonempty unique string array required")
    payload = data.get("role_payload")
    if not isinstance(payload, dict):
        fail(errors, "role_payload: object required")
    elif role == "implementer":
        if not string(payload.get("compile_requirements")) or not string(payload.get("documentation_requirements")) or payload.get("impact_handoff_required") is not True:
            fail(errors, "role_payload: implementer fields required")
    elif role == "tester" and state == "PRE_IMPLEMENT_TESTING":
        obligations = payload.get("obligations")
        budget = payload.get("design_budget")
        lists = ("initial_read_targets", "post_only_deferrals", "constraints", "stop_conditions")
        pre_source = payload.get("pre_source")
        if not isinstance(pre_source, str) or pre_source not in {"implementation", "remediation"} or not isinstance(obligations, list) or not isinstance(budget, dict) or any(not isinstance(payload.get(key), list) for key in lists) or type(budget.get("max_batches")) is not int or budget.get("max_batches") != 1 or not isinstance(budget.get("estimate_minutes"), (int, float)) or isinstance(budget.get("estimate_minutes"), bool) or not math.isfinite(budget.get("estimate_minutes", 0)) or budget.get("estimate_minutes", 0) <= 0:
            fail(errors, "role_payload: PRE shape required")
        elif not obligations and not string(payload.get("zero_obligation_rationale")):
            fail(errors, "role_payload: PRE zero-obligation rationale required")
        for obligation in obligations if isinstance(obligations, list) else []:
            required = {"requirement_or_case_ids", "given_when_then", "expected_result", "existing_check", "coverage_gap", "artifact_action", "source_ref"}
            action = obligation.get("artifact_action") if isinstance(obligation, dict) else None
            if not isinstance(obligation, dict) or set(obligation) != required or not isinstance(obligation["requirement_or_case_ids"], list) or not obligation["requirement_or_case_ids"] or any(not string(item) for item in obligation["requirement_or_case_ids"]) or any(not string(obligation[key]) for key in ("given_when_then", "expected_result", "coverage_gap", "source_ref")) or obligation["existing_check"] is not None and not string(obligation["existing_check"]) or not isinstance(action, str) or action not in {"reuse", "extend", "create"}:
                fail(errors, "role_payload: invalid PRE obligation")
    elif role == "tester" and state == "TESTING":
        handoff = payload.get("verification_handoff")
        required = {"approved_expectations", "actual_delta_and_consumers", "coverage_gaps", "execution_and_evidence_decisions", "constraints", "source_refs", "existing_checks"}
        budget = payload.get("design_budget")
        selected = payload.get("selected_cases")
        decisions = payload.get("decisions")
        assigned_cases = dispatch.get("assignments", {}).get("case_ids") if isinstance(dispatch.get("assignments"), dict) else None
        valid_selected = isinstance(selected, list) and all(isinstance(case, str) for case in selected)
        valid_decisions = valid_selected and isinstance(decisions, list) and all(isinstance(item, dict) and {"case_id", "mode"}.issubset(item) and isinstance(item.get("case_id"), str) and item["case_id"] in selected and item["mode"] == "execute" for item in decisions) and {item["case_id"] for item in decisions} == set(selected) and len(decisions) == len(selected)
        if payload.get("testing_source_state") != dispatch.get("testing_source_state") or not isinstance(handoff, dict) or set(handoff) != required or any(not isinstance(handoff[key], list) for key in required) or not handoff["approved_expectations"] or not isinstance(payload.get("changed_files"), list) or not isinstance(selected, list) or selected != assigned_cases or not selected or not valid_decisions or not isinstance(payload.get("permitted_artifact_actions"), list) or not isinstance(budget, dict) or type(budget.get("max_batches")) is not int or budget.get("max_batches") != 1 or not isinstance(budget.get("estimate_minutes"), (int, float)) or isinstance(budget.get("estimate_minutes"), bool) or not math.isfinite(budget.get("estimate_minutes", 0)) or budget.get("estimate_minutes", 0) <= 0:
            fail(errors, "role_payload: final tester shape required")
    else:
        fail(errors, "role_payload: unsupported role/state")
    suggestions = data.get("skill_suggestions", [])
    if not isinstance(suggestions, list) or any(not isinstance(item, dict) or not string(item.get("path")) or not string(item.get("rationale")) for item in suggestions):
        fail(errors, "skill_suggestions: advisory path/rationale objects required")
    return {"references": normalized, "allowed": allowed, "config_path": config_path, "role": role, "state": state, "diagnostics": diagnostics}


def render(data: dict[str, Any], normalized: dict[str, dict[str, Any]], root: Path) -> bytes:
    refs = "\n".join(f"- {path} [{ref['category']}; {'required' if ref['required'] else 'optional'}; {'active' if ref['active'] else 'inactive'}; {', '.join(ref['section_or_ids'])}]: {ref['purpose']}" for path, ref in sorted(normalized.items()))
    dispatch = data["dispatch"]
    sections = [
        ("Assignment", f"Workflow: {dispatch['workflow_id']}\nRole/state: {dispatch['agent']}/{dispatch['current_state']}\nObjective: {data['objective']}\nAssignments: {canonical(dispatch.get('assignments', {})).decode()}"),
        ("References", refs),
        ("Scope and constraints", "Artifacts: " + canonical(dispatch.get('artifacts', {})).decode() + "\nConfig: " + canonical(data['agent_config']).decode() + "\nAllowed paths: " + ", ".join(data['mutation']['allowed_paths']) + "\nSerialized window: true\nRole payload: " + canonical(data['role_payload']).decode()),
        ("Completion and verification", "Allowed events: " + ", ".join(data['allowed_events']) + "\nLocal assurance checks bytes only; it does not submit to a provider. Read the named gate/contracts; evidence cannot expand authority."),
        ("Handoff", "Return the required context receipt, role result, and actual changed paths.\nRoot: " + str(root) + "\nAdvisory skills: " + canonical(data.get('skill_suggestions', [])).decode()),
    ]
    return "".join(f"# {name}\n{body}\n\n" for name, body in sections).encode("utf-8")


def protected(bundle: dict[str, Any], root: Path, allow_work: bool, errors: list[str]) -> bool:
    checks = bundle.get("frozen")
    if not isinstance(checks, dict) or not isinstance(bundle.get("mutable_paths"), list):
        fail(errors, "bundle: invalid protected-state shape")
        return False
    for relative, expected in checks.items():
        if allow_work and relative in bundle["mutable_paths"]:
            continue
        file = target(root, relative, "frozen artifact", errors)
        if file is None or digest(file.read_bytes()) != expected:
            fail(errors, f"frozen artifact drift: {relative}")
    return not errors


def validate_active_references(root: Path, references: dict[str, dict[str, Any]], mutable_paths: set[str], errors: list[str]) -> None:
    """At acceptance, only an authenticated mutable work path may be absent."""
    for path, reference in references.items():
        if not reference["active"]:
            continue
        exists = (root / path).exists()
        target(root, path, "active reference", errors, exists=exists)
        if not exists and not (reference["category"] == "work" and path in mutable_paths):
            fail(errors, f"active reference: missing protected path: {path}")


def write_json(path: Path, value: Any, errors: list[str]) -> None:
    contents = canonical(value) + b"\n"
    if path.exists():
        try:
            if path.read_bytes() != contents:
                fail(errors, f"evidence collision: {path.name}")
        except OSError as exc:
            fail(errors, f"evidence write: {exc}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)


def record_digest(record: dict[str, Any], field: str) -> str:
    copy = dict(record); copy.pop(field, None)
    return digest(canonical(copy))


def handoff_ok(handoff: Any, bundle: dict[str, Any], root: Path, changed: list[str], errors: list[str]) -> None:
    if not isinstance(handoff, dict):
        fail(errors, "handoff: object required"); return
    identities = {"dispatch_id": bundle["dispatch_id"], "bundle_sha256": bundle["bundle_sha256"], "prompt_sha256": bundle["prompt_sha256"], "agent": bundle["agent"], "current_state": bundle["state"]}
    for key, expected in identities.items():
        if handoff.get(key) != expected: fail(errors, f"handoff.{key}: identity mismatch")
    receipt = handoff.get("context_preflight")
    cfg = bundle["agent_config"]
    expected_role = f".agents/agent_instructions/{'implementer' if bundle['agent'] == 'implementer' else 'tester'}.md"
    bootstrap_ok = False
    if isinstance(receipt, dict):
        bootstrap_path, bootstrap_hash = receipt.get("bootstrap_gate_path"), receipt.get("bootstrap_gate_sha256")
        if bootstrap_path == "not_injected" and bootstrap_hash == "not_injected":
            bootstrap_ok = True
        elif safe_path(bootstrap_path, "bootstrap_gate_path", errors) and isinstance(bootstrap_hash, str) and __import__("re").fullmatch(r"[0-9a-f]{64}", bootstrap_hash):
            gate_file = target(root, bootstrap_path, "bootstrap_gate_path", errors)
            bootstrap_ok = gate_file is not None and digest(gate_file.read_bytes()) == bootstrap_hash
    if not isinstance(receipt, dict) or receipt.get("status") != "complete" or receipt.get("repository_root") != str(root) or receipt.get("runtime") != cfg["runtime"] or receipt.get("resolved_model") != cfg["model"] or receipt.get("authoritative_gate") != {"codex": ".codex/AGENTS.md", "claude": ".claude/CLAUDE.md", "omp": ".omp/AGENTS.md"}.get(cfg["runtime"]) or receipt.get("role_instruction") != expected_role or not isinstance(receipt.get("nested_instruction_paths"), list) or not isinstance(receipt.get("skills_loaded"), list) or not bootstrap_ok:
        fail(errors, "handoff.context_preflight: invalid canonical receipt")
    if handoff.get("changed_paths") != changed: fail(errors, "handoff.changed_paths: does not match actual delta")
    result = handoff.get("result")
    if not isinstance(result, dict): fail(errors, "handoff.result: object required"); return
    if bundle["agent"] == "implementer":
        compile_ = result.get("compile_validation", {}); impact = result.get("impact_handoff", {})
        mode = compile_.get("mode") if isinstance(compile_, dict) else None
        if not isinstance(compile_, dict) or not isinstance(impact, dict) or compile_.get("result") != "passed" or not isinstance(mode, str) or mode not in {"executed", "reused"} or not isinstance(compile_.get("commands"), list) or impact.get("changed_files") != changed or not isinstance(result.get("documentation_updates"), list) or not isinstance(result.get("comment_coverage"), list): fail(errors, "handoff.result: invalid implementer result")
    elif bundle["state"] == "PRE_IMPLEMENT_TESTING":
        report = result.get("pre_test_report", {})
        if not isinstance(report, dict) or report.get("status") != "ready" or not isinstance(report.get("manifest"), dict) or not string(report.get("manifest_ref")) or report.get("blockers") != []: fail(errors, "handoff.result: invalid PRE result")
    else:
        report = result.get("test_report", {}); cases = set(bundle["dispatch"]["assignments"].get("case_ids", []))
        rows = report.get("case_results") if isinstance(report, dict) else None
        valid_rows = isinstance(rows, list) and all(isinstance(row, dict) and isinstance(row.get("case_id"), str) and row.get("result") == "passed" and row.get("evidence_mode") == "executed" and isinstance(row.get("evidence_refs"), list) and row["evidence_refs"] for row in rows) and len(rows) == len(cases) and {row["case_id"] for row in rows} == cases
        if not valid_rows or report.get("status") != "passed" or report.get("testing_source_state") != bundle["dispatch"].get("testing_source_state") or report.get("verification_plan_ref") != bundle["dispatch"]["artifacts"].get("verification_plan") or report.get("test_execution_plan_ref") != bundle["dispatch"]["artifacts"].get("test_execution_plan"): fail(errors, "handoff.result: invalid final tester result")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "bind", "accept")); parser.add_argument("--root", type=Path, required=True); parser.add_argument("--runtime", required=True); parser.add_argument("--input", required=True); parser.add_argument("--evidence-dir", required=True); parser.add_argument("--bundle-sha256"); parser.add_argument("--binding-sha256"); parser.add_argument("--submitted-prompt")
    args = parser.parse_args(); errors: list[str] = []; root = args.root.resolve()
    runtime_path = target(root, args.runtime, "runtime", errors); input_path = target(root, args.input, "input", errors); evidence = evidence_dir(root, args.evidence_dir, errors)
    runtime = load_json(runtime_path, "runtime", errors) if runtime_path else None; data = load_json(input_path, "input", errors) if input_path else None
    normalized = validate_payload(data, root, runtime, errors, allow_missing_work=args.phase == "accept") if isinstance(runtime, dict) else None
    protected_paths = [args.runtime, args.input] + ([normalized["config_path"]] if normalized and normalized["config_path"] else []) + (list(normalized["references"]) if normalized else [])
    protected_nonwork = [args.runtime, args.input] + ([normalized["config_path"]] if normalized and normalized["config_path"] else [])
    if normalized:
        protected_nonwork += [path for path, ref in normalized["references"].items() if ref["category"] != "work"]
    if normalized and any(item in protected_nonwork for item in normalized["allowed"]):
        fail(errors, "mutation.allowed_paths: protected input, config, instruction, or evidence path")
    if evidence and any(in_or_contains(args.evidence_dir, item) for item in protected_paths + (normalized["allowed"] if normalized else [])):
        fail(errors, "evidence-dir: overlaps protected input, reference, config, or allowed work")
    if evidence:
        for name in BOOKKEEPING:
            evidence_file(root, evidence, name, errors)
    if errors or not normalized or not evidence or not isinstance(data, dict):
        print(json.dumps({"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": []}, indent=2)); return 1
    prompt = render(data, normalized["references"], root); ignored = {f"{args.evidence_dir}/{name}" for name in BOOKKEEPING}; current = baseline(root, ignored, errors)
    if errors:
        print(json.dumps({"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": []}, indent=2)); return 1
    diagnostics = normalized["diagnostics"]
    if args.phase == "prepare":
        frozen = {args.runtime: digest(runtime_path.read_bytes()), args.input: digest(input_path.read_bytes()), normalized["config_path"]: digest((root / normalized["config_path"]).read_bytes())}
        artifacts = data["dispatch"].get("artifacts", {})
        for key in ("spec", "implementation_plan", "tasks", "verification_plan"):
            artifact_path = artifacts.get(key) if isinstance(artifacts, dict) else None
            artifact_file = target(root, artifact_path, f"dispatch.artifacts.{key}", errors)
            if artifact_file is not None:
                frozen[artifact_path] = digest(artifact_file.read_bytes())
        for key in ("pre_test_execution_plan", "test_execution_plan", "implementation_or_remediation_report"):
            artifact_path = artifacts.get(key) if isinstance(artifacts, dict) else None
            if artifact_path is not None:
                artifact_file = target(root, artifact_path, f"dispatch.artifacts.{key}", errors)
                if artifact_file is not None:
                    frozen[artifact_path] = digest(artifact_file.read_bytes())
        for path, ref in normalized["references"].items():
            if ref["active"]: frozen[path] = digest((root / path).read_bytes())
        mutable_paths = [path for path, ref in normalized["references"].items() if ref["category"] == "work" and ref["active"] and path in normalized["allowed"]]
        bundle = {"assurance_version": VERSION, "root": str(root), "dispatch_id": data["dispatch_id"], "dispatch": data["dispatch"], "agent": normalized["role"], "state": normalized["state"], "agent_config": data["agent_config"], "allowed_paths": normalized["allowed"], "mutable_paths": mutable_paths, "frozen": frozen, "baseline": {path: current.get(path) for path in normalized["allowed"]}, "prompt_sha256": digest(prompt)}
        bundle["bundle_sha256"] = digest(canonical(bundle))
        bundle_path = evidence / "bundle.json"; prompt_path = evidence / "prompt.txt"
        if bundle_path.exists() and bundle_path.read_bytes() != canonical(bundle) + b"\n": fail(errors, "evidence collision: bundle.json")
        if prompt_path.exists() and prompt_path.read_bytes() != prompt: fail(errors, "evidence collision: prompt.txt")
        if not errors:
            write_json(bundle_path, bundle, errors)
            if not prompt_path.exists(): prompt_path.write_bytes(prompt)
        payload = {"valid": not errors, "dispatch_authorized": False, "errors": errors, "diagnostics": diagnostics, "bundle_sha256": bundle["bundle_sha256"], "prompt_sha256": bundle["prompt_sha256"]}
    else:
        bundle = load_json(evidence / "bundle.json", "bundle", errors)
        required_bundle = {"assurance_version", "root", "dispatch_id", "dispatch", "agent", "state", "agent_config", "allowed_paths", "mutable_paths", "frozen", "baseline", "prompt_sha256", "bundle_sha256"}
        if not isinstance(bundle, dict) or set(bundle) != required_bundle or bundle.get("assurance_version") != VERSION or not isinstance(bundle.get("dispatch"), dict) or not isinstance(bundle.get("agent_config"), dict) or not isinstance(bundle.get("allowed_paths"), list) or not isinstance(bundle.get("mutable_paths"), list) or not isinstance(bundle.get("frozen"), dict) or not isinstance(bundle.get("baseline"), dict) or not string(bundle.get("bundle_sha256")) or bundle.get("bundle_sha256") != record_digest(bundle, "bundle_sha256"):
            fail(errors, "bundle: invalid or tampered"); bundle = {}
        elif bundle.get("root") != str(root) or bundle.get("dispatch") != data.get("dispatch") or bundle.get("agent_config") != data.get("agent_config") or bundle.get("dispatch_id") != data.get("dispatch_id"):
            fail(errors, "bundle: current identity mismatch")
        if errors:
            print(json.dumps({"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": []}, indent=2)); return 1
        if args.phase == "bind":
            if not isinstance(args.bundle_sha256, str) or len(args.bundle_sha256) != 64 or args.bundle_sha256 != bundle.get("bundle_sha256"): fail(errors, "bundle_sha256: caller-held digest mismatch")
        else:
            binding = load_json(evidence / "binding.json", "binding", errors)
            if not isinstance(binding, dict) or set(binding) != {"bundle_sha256", "prompt_sha256", "prompt_bytes_checked", "baseline", "binding_sha256"} or binding.get("prompt_bytes_checked") is not True or not isinstance(binding.get("baseline"), dict) or not isinstance(args.binding_sha256, str) or len(args.binding_sha256) != 64 or binding.get("binding_sha256") != record_digest(binding, "binding_sha256") or args.binding_sha256 != binding.get("binding_sha256"): fail(errors, "binding_sha256: caller-held digest mismatch")
            elif binding.get("bundle_sha256") != bundle.get("bundle_sha256"): fail(errors, "binding: bundle mismatch")
        if errors:
            print(json.dumps({"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": diagnostics}, indent=2)); return 1
        if args.phase == "accept":
            mandatory = {value for value in bundle["dispatch"].get("artifacts", {}).values() if isinstance(value, str)}
            if mandatory & set(bundle["mutable_paths"]):
                fail(errors, "bundle: mandatory dispatch artifacts cannot be mutable")
            validate_active_references(root, normalized["references"], set(bundle["mutable_paths"]), errors)
        if errors:
            print(json.dumps({"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": diagnostics}, indent=2)); return 1
        submitted = target(root, args.submitted_prompt, "submitted-prompt", errors) if args.submitted_prompt else None
        stored_prompt = target(root, f"{args.evidence_dir}/prompt.txt", "stored prompt", errors)
        if submitted is None or stored_prompt is None or submitted.read_bytes() != prompt or submitted.read_bytes() != stored_prompt.read_bytes(): fail(errors, "submitted-prompt: exact prompt bytes required")
        if bundle:
            protected(bundle, root, args.phase == "accept", errors)
            if args.phase == "bind" and {path: current.get(path) for path in bundle["allowed_paths"]} != bundle["baseline"]: fail(errors, "allowed path drift before bind")
        if args.phase == "bind" and not errors:
            binding = {"bundle_sha256": bundle["bundle_sha256"], "prompt_sha256": bundle["prompt_sha256"], "prompt_bytes_checked": True, "baseline": current}; binding["binding_sha256"] = digest(canonical(binding)); write_json(evidence / "binding.json", binding, errors)
            payload = {"valid": not errors, "dispatch_authorized": False, "errors": errors, "diagnostics": diagnostics, **{key: value for key, value in binding.items() if key != "baseline"}}
        elif args.phase == "accept":
            before = binding["baseline"]
            changed = sorted(path for path in set(current) | set(before) if current.get(path) != before.get(path))
            if any(path not in bundle.get("allowed_paths", []) for path in changed): fail(errors, "postflight: actual delta outside exact allowed paths")
            handoff = load_json(evidence / "handoff.json", "handoff", errors); handoff_ok(handoff, bundle, root, changed, errors)
            if not errors:
                acceptance = {"binding_sha256": args.binding_sha256, "bundle_sha256": bundle["bundle_sha256"], "changed_paths": changed}; write_json(evidence / "acceptance.json", acceptance, errors)
            payload = {"valid": not errors, "dispatch_authorized": False, "errors": errors, "diagnostics": diagnostics, "changed_paths": changed}
        else: payload = {"valid": False, "dispatch_authorized": False, "errors": errors, "diagnostics": []}
    print(json.dumps(payload, indent=2)); return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
