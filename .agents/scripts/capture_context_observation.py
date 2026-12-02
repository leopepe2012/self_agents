#!/usr/bin/env python3
"""Capture model/gate chronology from one native child's active JSONL lineage.

The orchestrator runs this producer after native terminal; child-authored path
lists and ordinals are never evidence. Captures contain metadata, not bodies.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes, evidence_bytes,
                                     optional_regular_path, strict_json)

CONTRACT = "knowledge-core-context-observation/v1"


def selected_gate(root, model):
    if not isinstance(model, str) or not model:
        return None
    claude = "anthropic" in model.lower() or "claude" in model.lower()
    candidates = (["CLAUDE.md", ".claude/CLAUDE.md", ".cursor/CLAUDE.md", ".agents/CLAUDE.md", ".agent/CLAUDE.md"]
                  if claude else ["AGENTS.md", ".codex/AGENTS.md", ".cursor/AGENTS.md", ".agents/AGENTS.md", ".agent/AGENTS.md"])
    return next((ref for ref in candidates if (root / ref).is_file()), "not_found")


def gate_input(root, tool, arguments):
    if tool not in ("read", "grep", "glob", "find") or not isinstance(arguments, dict):
        return False
    path = arguments.get("path", "")
    if not isinstance(path, str):
        return False
    if path.startswith("skill://"):
        return True
    path = path.replace("\\", "/")
    if os.path.isabs(path):
        try:
            path = Path(path).relative_to(root).as_posix()
        except ValueError:
            return False
    # Native glob can discover multiple candidate instruction paths in one
    # semicolon-separated call. Only known instruction-discovery patterns
    # qualify; mixing in a task-source glob must count as task work.
    if tool == "glob":
        patterns = [part.strip() for part in path.split(";")]
        discovery = {"AGENTS.md", "CLAUDE.md", ".agents/**/AGENTS.md", "*GEMINI*",
                     ".omp/**", ".codex/**", ".claude/**", ".agents/skills/*",
                     ".agents/skills/**/SKILL.md", ".agents/orchestration/contracts/*"}
        if all(part in discovery or part.startswith(".agents/agent_instructions/") for part in patterns):
            return True
        if len(patterns) > 1:
            return False
    return (path in ("AGENTS.md", "CLAUDE.md", ".omp/AGENTS.md", ".codex/AGENTS.md", ".claude/CLAUDE.md",
                     ".cursor/AGENTS.md", ".cursor/CLAUDE.md", ".agents/AGENTS.md", ".agents/CLAUDE.md",
                     ".agent/AGENTS.md", ".agent/CLAUDE.md")
            or path.startswith((".agents/agent_instructions/", ".agents/skills/")))


def correction_write_ref(root, value):
    """Mirror native path.resolve/path.relative without following symlinks.

    Only canonical in-worktree paths to safe regular files (or absent files)
    can authorize a correction write. Use the local platform's separators.
    """
    if not isinstance(value, str) or not value or "\x00" in value:
        return None
    try:
        base = Path(root).resolve()
        target = Path(os.path.abspath(os.path.join(base, value)))
        ref = target.relative_to(base).as_posix()
        optional_regular_path(base, ref)
        return ref
    except (CheckError, OSError, ValueError):
        return None


def analyze(root, raw, *, correction_paths=None):
    result = {"epochs": [], "final_actual_model": None, "fallback_chain": [],
              "first_invalid_epoch": None, "verdict": "not_verified", "reason": None}
    try:
        records = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
        if any(not isinstance(row, dict) for row in records):
            raise ValueError("malformed_record")
        indexed = {}
        for ordinal, row in enumerate(records):
            if "id" in row:
                if row["id"] in indexed:
                    raise ValueError("duplicate_record_id")
                indexed[row["id"]] = (ordinal, row)
        active = set()
        current = next((row["id"] for row in reversed(records) if "id" in row), None)
        while current is not None:
            if current in active or current not in indexed:
                raise ValueError("malformed_lineage")
            active.add(current)
            current = indexed[current][1].get("parentId")
        branch = [(ordinal, row) for ordinal, row in enumerate(records) if row.get("id") in active]
        def calls(row):
            message = row.get("message", {})
            return [part for part in message.get("content", []) if isinstance(part, dict) and part.get("type") == "toolCall"] if isinstance(message.get("content"), list) else []
        first_call = next((ordinal for ordinal, row in branch if calls(row)), None)
        # A fork before any tool use can be ignored. Later divergent tool work
        # cannot be assigned to a single observed execution lineage.
        if first_call is not None:
            for ordinal, row in enumerate(records):
                if row.get("id") in active or not calls(row):
                    continue
                ancestor, seen = row.get("parentId"), set()
                while ancestor is not None and ancestor not in active:
                    if ancestor in seen or ancestor not in indexed:
                        raise ValueError("malformed_lineage")
                    seen.add(ancestor)
                    ancestor = indexed[ancestor][1].get("parentId")
                if ancestor is not None and indexed[ancestor][0] >= first_call:
                    raise ValueError("ambiguous_lineage")
        model = None
        previous_model = None
        epoch = None
        known_calls = {}
        completed_gates = {}
        results_seen = set()
        forbidden = False
        for ordinal, row in branch:
            if row.get("type") == "model_change":
                new_model = row.get("model")
                if not isinstance(new_model, str) or not new_model:
                    raise ValueError("missing_model")
                fallback = row.get("fallback") if row.get("resolvedModelIsFallback") else None
                # OMP emits both an initial model and a role initialization
                # marker for the same model before any task action.
                if new_model == model and epoch is not None and epoch["first_task_action"] is None and not fallback:
                    continue
                previous_model, model = model, new_model
                epoch = {"model": model, "start": ordinal, "fallback": fallback,
                         "selected_gate": selected_gate(root, model), "gate_read_call": None,
                         "gate_read_result": None, "first_task_action": None, "verdict": "not_verified"}
                result["epochs"].append(epoch)
                if fallback:
                    result["fallback_chain"].append({"model": model, "start": ordinal, **fallback})
                continue
            message = row.get("message", {})
            if message.get("role") == "toolResult":
                call_id = message.get("toolCallId")
                if call_id not in known_calls or call_id in results_seen:
                    raise ValueError("unmatched_result")
                results_seen.add(call_id)
                call = known_calls[call_id]
                if message.get("toolName") != call["name"]:
                    raise ValueError("unmatched_result")
                if call["name"] == "read" and message.get("isError") is False:
                    path = call["arguments"].get("path", "").replace("\\", "/")
                    if os.path.isabs(path):
                        try:
                            path = Path(path).relative_to(root).as_posix()
                        except ValueError:
                            path = ""
                    completed_gates[path] = (call["position"], {"record_ordinal": ordinal, "toolCallId": call_id})
                continue
            if message.get("role") != "assistant":
                continue
            actual = message.get("model")
            provider = message.get("provider")
            if not actual or not provider or epoch is None:
                raise ValueError("missing_model")
            actual = actual if actual.startswith(provider + "/") else provider + "/" + actual
            content = message.get("content", [])
            if actual != model:
                # A failed provider can emit its empty response after OMP's
                # fallback marker. It proves no action by either model.
                if (actual == previous_model and epoch.get("fallback")
                        and epoch["first_task_action"] is None and content == []):
                    continue
                raise ValueError("model_mismatch")
            if not isinstance(content, list):
                raise ValueError("malformed_content")
            for index, part in enumerate(content):
                if not isinstance(part, dict) or part.get("type") != "toolCall":
                    continue
                # Metadata-only records may omit the arguments of non-gate
                # actions. Absence proves no path/read, and still counts as work.
                call_id, name, arguments = part.get("id"), part.get("name"), part.get("arguments", {})
                if (not isinstance(call_id, str) or not call_id or call_id in known_calls
                        or not isinstance(name, str) or not name or not isinstance(arguments, dict)):
                    raise ValueError("duplicate_or_malformed_call")
                position = {"record_ordinal": ordinal, "content_part_index": index, "toolCallId": call_id}
                known_calls[call_id] = {"name": name, "arguments": arguments, "position": position}
                if correction_paths is not None and not gate_input(root, name, arguments):
                    if name not in ("read", "grep", "glob", "find", "ls") and not (
                            name in ("write", "edit")
                            and correction_write_ref(root, arguments.get("path")) in correction_paths):
                        forbidden = True
                if not gate_input(root, name, arguments) and epoch["first_task_action"] is None:
                    epoch["first_task_action"] = position
                    gate = epoch["selected_gate"]
                    completed = completed_gates.get(gate)
                    if gate == "not_found":
                        epoch["verdict"] = "evidenced"
                    elif completed and completed[1]["record_ordinal"] < ordinal:
                        epoch["gate_read_call"], epoch["gate_read_result"] = completed
                        epoch["verdict"] = "evidenced"
                    else:
                        epoch["verdict"] = "gate_read_after_work"
                        if result["first_invalid_epoch"] is None:
                            result["first_invalid_epoch"] = len(result["epochs"]) - 1
        if epoch is None:
            raise ValueError("missing_model")
        for item in result["epochs"]:
            if item["first_task_action"] is None:
                item["verdict"] = "no_task_action"
        result["final_actual_model"] = model
        result["verdict"] = "violated" if result["first_invalid_epoch"] is not None else "evidenced"
        if forbidden:
            result.update(verdict="violated", reason="correction_execution_forbidden")
        elif result["first_invalid_epoch"] is not None:
            result["reason"] = "gate_read_after_work"
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
        result.update(verdict="not_verified", reason=str(exc))
    return result


def capture(root, workflow, boundary_pointer, session_file):
    from knowledge_core import pointer
    from knowledge_lifecycle import inspect_lifecycle
    boundary = pointer(root, workflow, boundary_pointer)
    state_ref = f".agents/orchestration/runtime/{workflow}.json"
    state = strict_json(evidence_bytes(root, state_ref), state_ref, "context_observation_invalid")
    k = state["execution"]["project_knowledge"]
    correction = boundary.get("contract") == "knowledge-core-correction-boundary/v1"
    claim = k.get("correction_claim") if correction else k.get("dispatch_claim")
    if claim is None:
        for ref in k.get("boundary_history", []):
            resolution = pointer(root, workflow, ref)
            if resolution.get("boundary") == boundary_pointer:
                claim = resolution.get("claim")
                break
    chain = inspect_lifecycle(root, workflow, boundary_pointer, boundary, claim, owner=boundary.get("native_owner"))
    if chain["status"] not in ("completed", "failed", "aborted"):
        raise CheckError("context_observation_invalid", "Native start and terminal required")
    started = pointer(root, workflow, chain["started"])
    terminal = pointer(root, workflow, chain["terminal"])
    session = Path(session_file).resolve(strict=True)
    if digest_bytes(str(session).encode()) != started["session_sha256"] or terminal["child_id"] != started["child_id"]:
        raise CheckError("context_observation_invalid", "Session or child identity differs from native lifecycle")
    dispatch = pointer(root, workflow, boundary["dispatch"])
    raw = session.read_bytes()
    return {"contract": CONTRACT, "workflow_id": workflow, "dispatch_id": boundary["dispatch_id"],
            "dispatch": boundary["dispatch"], "boundary": boundary_pointer, "native_lifecycle": chain,
            "child_id": started["child_id"], "session_sha256": started["session_sha256"],
            "session_digest": digest_bytes(raw), "configured_model": dispatch.get("agent_config", {}).get("model"),
            **analyze(root, raw, correction_paths=boundary["allowed_paths"] if correction else None)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--workflow-id", required=True)
    parser.add_argument("--boundary", required=True, help="JSON evidence pointer or path to its immutable boundary")
    parser.add_argument("--session-file", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        if args.boundary.startswith("{"):
            boundary = json.loads(args.boundary)
        else:
            boundary = {"ref": args.boundary, "sha256": digest_bytes(evidence_bytes(root, args.boundary))}
        output = capture(root, args.workflow_id, boundary, args.session_file)
        from knowledge_worktree import retain_exact
        from check_knowledge_targets import ignored_runtime_ref
        from knowledge_bootstrap import canonical_bytes
        ignored_runtime_ref(root, args.workflow_id, args.output)
        retain_exact(root, args.output, canonical_bytes(output))
        print(json.dumps(output))
        return 0
    except (CheckError, OSError, ValueError) as exc:
        print(json.dumps({"refused": True, "code": getattr(exc, "code", "context_observation_invalid"), "detail": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
