#!/usr/bin/env python3
"""Emit optional planner References from accepted same-workflow explorer evidence.

Read-only selection is not acceptance, access permission, or dispatch authorization.
The canonical caller procedure lives in DISPATCH_CONTRACT.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

# Read-only includes sibling imports, even when the caller omits -B.
sys.dont_write_bytecode = True
from accept_context_handoff import safe_target
from validate_runtime_state import CONTEXT_HUB_ID, context_hub_record_errors

PURPOSE = "Original explorer handoff; verify cited evidence before relying on it."


def diagnostic(message: str) -> None:
    print(message, file=sys.stderr)


def workspace_target(root: Path, value: str) -> Path:
    """Accept CLI path spellings, but inspect ancestors before resolving identity."""
    candidate = Path(value)
    if candidate.is_absolute():
        candidate = candidate.relative_to(root)
    return safe_target(root, candidate.as_posix(), exists=False)


def path_identity(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def ineligibility(state: dict[str, Any], runtime_kind: str, consumer_role: str) -> str | None:
    if runtime_kind != "omp" or consumer_role != "planner":
        return "optional context requires actual OMP runtime and planner consumer"
    name = state.get("workflow_name")
    if name not in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
        return "workflow is not eligible for optional context"
    metadata = state.get("metadata", {})
    additional = metadata.get("additional_context", {}) if isinstance(metadata, dict) else {}
    notes = additional.get("notes", []) if isinstance(additional, dict) else []
    if not isinstance(notes, list):
        return "optional context requires an enabled notes entry"
    strings = [note for note in notes if isinstance(note, str)]
    if any("jev_optional_dispatch=shadow_v1" in note for note in strings):
        return "Jev-opted workflows are excluded from optional context"
    if any(note.split("; ", 1)[0].strip() == "context_hub_sample=baseline" for note in strings):
        return "baseline samples receive no optional context"
    hub_notes = [note for note in strings if note.startswith("context_hub=")]
    match = re.fullmatch(r"context_hub=selective_v1; approval_ref=([^\r\n]+)", hub_notes[0]) if len(hub_notes) == 1 else None
    if match is None or not match.group(1).strip():
        return "optional context requires exactly one enabled Hub note with a nonempty approval_ref"
    if name == "wf_quick_update":
        history = state.get("history", [])
        explored = isinstance(history, list) and any(
            isinstance(entry, dict) and (entry.get("from") == "TARGETED_EXPLORATION"
                                        or entry.get("to") == "TARGETED_EXPLORATION")
            for entry in history
        )
        if state.get("current_state") != "TARGETED_EXPLORATION" and not explored:
            return "quick-update has no proven TARGETED_EXPLORATION"
    return None


def accepted_records(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Mirror persisted ordered relations without calling full-state validation (S4-A)."""
    metadata = state.get("metadata", {})
    raw = metadata.get("raw_context", {}) if isinstance(metadata, dict) else {}
    entries = raw.get("agent_outputs", []) if isinstance(raw, dict) else []
    if not isinstance(entries, list):
        raise ValueError("metadata.raw_context.agent_outputs must be an array")
    accepted: dict[str, dict[str, Any]] = {}
    seen_ids: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or "result_contract" in entry or entry.get("context_hub") != CONTEXT_HUB_ID:
            continue
        issues = context_hub_record_errors(entry, state.get("workflow_id"))
        record_id = entry.get("record_id")
        # Even malformed first occurrences reserve their ID, as in persisted validation.
        if isinstance(record_id, str):
            if record_id in seen_ids:
                issues.append("record_id must be unique within workflow")
            seen_ids.add(record_id)
        if not issues:
            for predecessor_id in entry["supersedes"]:
                predecessor = accepted.get(predecessor_id)
                if predecessor is None:
                    issues.append("supersedes must reference an earlier accepted record")
                elif (predecessor["dispatch"]["question_id"] != entry["dispatch"]["question_id"]
                      or predecessor["producer_role"] != entry["producer_role"]):
                    issues.append("supersedes requires the same question_id and producer_role")
        if issues:
            diagnostic(f"skip record {record_id!r} (entry {index}): {'; '.join(issues)}")
        else:
            accepted[record_id] = entry
    return list(accepted.values())


def usable_record(root: Path, record: dict[str, Any]) -> tuple[Path, list[str]]:
    handoff = safe_target(root, record["handoff_ref"])
    if hashlib.sha256(handoff.read_bytes()).hexdigest() != record["handoff_sha256"]:
        raise ValueError("handoff digest does not match accepted bytes")
    stale: list[str] = []
    for source in record["cited_sources"]:
        relative = source["path"]
        # ValueError signals unsafe traversal and invalidates the record; ordinary
        # in-workspace read failures are stale evidence, not grounds for exclusion.
        try:
            target = safe_target(root, relative, exists=False)
            if not stat.S_ISREG(target.stat().st_mode):
                stale.append(relative)
                continue
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
        except OSError:
            stale.append(relative)
            continue
        if digest != source["sha256"]:
            stale.append(relative)
    return handoff, stale


def display(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("|", "&#124;").replace("`", "&#96;").replace("\r", "&#13;").replace("\n", "&#10;"))


def render_record(record: dict[str, Any], stale: list[str]) -> tuple[str, str]:
    path = display(record["handoff_ref"])
    section = record["record_id"]
    if stale:
        section += "; stale_source: " + ", ".join(display(path) for path in stale)
    output = f"| {path} | accepted explorer evidence | {section} | {PURPOSE} | conditional |\n"
    gaps: list[str] = []
    for gap in record["producer_gaps"]:
        fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", gap)), default=0))
        # Always add a framing LF, even after a gap's own final LF, to preserve it.
        gaps.append(f"{path}\n{fence}\n{gap}\n{fence}\n")
    return output, "".join(gaps)


def select(root: Path, state: dict[str, Any], mandatory: list[str]) -> tuple[bytes, int]:
    identities = {path_identity(workspace_target(root, value)) for value in mandatory}
    usable: list[tuple[dict[str, Any], Path, list[str]]] = []
    superseded: set[str] = set()
    for record in accepted_records(state):
        try:
            handoff, stale = usable_record(root, record)
        except (OSError, ValueError, RuntimeError) as exc:
            diagnostic(f"skip record {record['record_id']!r}: {exc}")
            continue
        usable.append((record, handoff, stale))
        # Usability and supersession precede mandatory de-duplication. A mandatory
        # successor still suppresses its predecessors; an unusable one never does.
        superseded.update(record["supersedes"])
    fragments: list[str] = []
    gap_fragments: list[str] = []
    rows = 0
    for record, handoff, stale in usable:
        if record["record_id"] in superseded or path_identity(handoff) in identities:
            continue
        row, gaps = render_record(record, stale)
        fragments.append(row)
        if gaps:
            gap_fragments.append(gaps)
        rows += 1
    # Keep the Markdown table contiguous; one blank line separates all gap blocks.
    if gap_fragments:
        fragments.append("\n")
        fragments.extend(gap_fragments)
    return "".join(fragments).encode("utf-8"), rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", required=True)
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--runtime-kind", required=True)
    parser.add_argument("--consumer-role", required=True)
    parser.add_argument("--mandatory-ref", action="append", default=[])
    args = parser.parse_args()
    try:
        root = Path(args.root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("root must be a directory")
        runtime = workspace_target(root, args.runtime)
        state = json.loads(runtime.read_bytes().decode("utf-8"))
        if not isinstance(state, dict):
            raise ValueError("runtime state must be a JSON object")
        reason = ineligibility(state, args.runtime_kind, args.consumer_role)
        if reason:
            diagnostic(reason)
            return 0
        output, rows = select(root, state, args.mandatory_ref)
    except (OSError, ValueError, RuntimeError) as exc:
        diagnostic(f"optional context input error: {exc}")
        return 2
    if rows > 6:
        diagnostic(f"warning: {rows} optional rows exceed the 6-row budget; output retained")
    if len(output) > 2048:
        diagnostic(f"warning: {len(output)} UTF-8 bytes exceed the 2048-byte budget; output retained")
    # Binary stdout prevents Windows newline translation and locale encoding loss.
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
