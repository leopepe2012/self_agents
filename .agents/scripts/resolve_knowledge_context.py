#!/usr/bin/env python3
"""Select bounded persistent capability references and check consumption reports.

Explicit knowledge-v2 rehearsal only. Read-only, no source scan, no prompt or
runtime mutation. A reported read is not independent proof of agent consumption.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import json
from pathlib import Path

sys.dont_write_bytecode = True
from check_knowledge_targets import (
    INDEX, CAPABILITY_ID, UNMAPPED, CheckError, ArgumentParser, canonical_digest,
    current_registry, digest_bytes, evidence_bytes, evidence_json, is_domain_doc,
    load_intent, optional_regular_path, registry_reconciliation, registry_from_data,
    resolve_knowledge_policy, sha_arg, stale_docs, status_preview, valid_workflow_id,
    workspace_path,
)

SELECTION = "knowledge-context/v1"
CONSUMPTION = "knowledge-consumption/v1"
READ_REPORT = "knowledge-read-report/v1"
ROLES = {"orchestrator": 6, "req_analyzer": 2, "explorer": 4, "planner": 6,
         "implementer": 4, "tester": 3, "code_reviewer": 6}
MAX_DOC_BYTES = 16 * 1024
DEFAULT_TOTAL_BYTES = 32 * 1024
MAX_TOTAL_BYTES = 128 * 1024
MAX_DOCS = 12


def gap(code: str, *, capability: str | None = None, path: str | None = None,
        detail: str = "") -> dict:
    return {"code": code, "capability": capability, "path": path, "detail": detail}


def identity(root: Path, path: str) -> str:
    # No file reads for source/mandatory paths, including absent planned files.
    optional_regular_path(root, path)
    return os.path.normcase(str(workspace_path(root, path, "Context path")))


def unique_paths(root: Path, paths: list[str]) -> dict[str, str]:
    result = {}
    for path in sorted(set(paths)):
        result.setdefault(identity(root, path), path)
    return result


def binding(args: argparse.Namespace) -> dict:
    valid_workflow_id(args.workflow_id)
    for value in (args.session_id, args.dispatch_id):
        if not value.strip() or len(value) > 512 or re.search(r"[\x00-\x1f\x7f]", value):
            raise CheckError("input_unreadable", "Invalid session or dispatch identity")
    return {"workflow_id": args.workflow_id, "role": args.role,
            "session_id": args.session_id, "dispatch_id": args.dispatch_id}


def paired(ref: str | None, digest: str | None) -> None:
    if (ref is None) != (digest is None):
        raise CheckError("evidence_unusable", "Evidence reference and SHA-256 are required together")


def policy_registry(root: Path, args: argparse.Namespace, output: dict) -> tuple[dict, str | None, str]:
    paired(args.policy_snapshot, args.policy_snapshot_sha256)
    paired(args.intent, args.intent_sha256)
    if args.intent and args.policy_snapshot:
        raise CheckError("evidence_unusable", "Use intent or policy snapshot, not both")
    if args.intent:
        receipt = load_intent(root, args.intent, args.intent_sha256, args.workflow_id)
        evidence_bytes(root, receipt["plan_ref"], receipt["plan_digest"])
        current_mode, _ = resolve_knowledge_policy(root)
        snapshot = receipt["policy_snapshot"]
        output.update(enabled=receipt["enabled"], policy_mode=snapshot["policy_mode"],
                      policy_drift=current_mode != snapshot["policy_mode"])
        if not receipt["enabled"]:
            return {}, None, "not_inspected"
        rows, digest = current_registry(root)
        before = registry_from_data(root, receipt["baseline_registry"])
        after = registry_from_data(root, receipt["prospective_registry"])
        conflicts, _ = registry_reconciliation(before, after, rows,
                                               receipt["initial_registry_digest"], digest)
        if conflicts:
            raise CheckError("registry_conflict", "Registry conflicts with pinned intent", INDEX)
        return rows, digest, "ready" if digest is not None else "missing"
    if args.policy_snapshot:
        evidence_bytes(root, args.policy_snapshot, args.policy_snapshot_sha256)
    status = {}
    rows = status_preview(root, args, status)
    output.update(enabled=status["enabled"], policy_mode=status["policy_mode"],
                  policy_drift=status["policy_drift"])
    if not status["enabled"]:
        return {}, status["registry_digest"], status["registry_status"]
    return rows, status["registry_digest"], status["registry_status"]


def read_doc(root: Path, path: str, limit: int) -> tuple[str | None, int, str | None]:
    """Bound file reads; no symlink traversal, no content in output."""
    try:
        target = optional_regular_path(root, path)
        if target is None:
            return None, 0, "doc_missing"
        if target.stat().st_size > limit:
            return None, 0, "budget_exceeded"
        with target.open("rb") as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            return None, 0, "budget_exceeded"
        if not data.strip():
            return None, 0, "doc_empty"
        data.decode("utf-8-sig")
        return digest_bytes(data), len(data), None
    except (CheckError, OSError, UnicodeError):
        return None, 0, "doc_unusable"


def prior_reads(root: Path, args: argparse.Namespace, output: dict) -> dict:
    paired(args.prior_receipt, args.prior_receipt_sha256)
    if not args.prior_receipt:
        return {}
    try:
        prior = evidence_json(root, args.prior_receipt, args.prior_receipt_sha256)
        if (prior.get("contract") != CONSUMPTION or prior.get("outcome") != "recorded"
                or not isinstance(prior.get("binding"), dict)
                or any(prior["binding"].get(key) != output["binding"][key]
                       for key in ("workflow_id", "role", "session_id"))
                or not isinstance(prior["binding"].get("dispatch_id"), str)
                or not prior["binding"]["dispatch_id"]
                or prior["binding"]["dispatch_id"] == output["binding"]["dispatch_id"]
                or prior.get("scope_digest") != output["scope_digest"]
                or prior.get("registry_digest") != output["registry_digest"]
                or not isinstance(prior.get("reusable_reads"), list)):
            raise ValueError("Prior receipt does not match this session, scope or registry")
        reads = {}
        for item in prior["reusable_reads"]:
            if (not isinstance(item, dict) or set(item) != {"path", "sha256", "origin_dispatch_id"}
                    or not isinstance(item["path"], str) or item["path"] in reads
                    or not isinstance(item["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                    or not isinstance(item["origin_dispatch_id"], str)
                    or not item["origin_dispatch_id"]):
                raise ValueError("Malformed reusable read")
            reads[item["path"]] = item
        return reads
    except (CheckError, ValueError, OSError):
        output["gaps"].append(gap("prior_receipt_unusable", detail="Select fresh references instead"))
        return {}


def select(root: Path, args: argparse.Namespace, output: dict) -> None:
    output.update(binding=binding(args), enabled=None, policy_mode=None, policy_drift=None,
                  registry_status=None, registry_digest=None, scope_digest=None,
                  selected=[], references=[], mandatory_matches=[], gaps=[],
                  unresolved_paths=[], unresolved_capabilities=[], budget=None)
    source_paths = list(unique_paths(root, args.source_path).values())
    mandatory = unique_paths(root, args.mandatory_ref)
    mutable = unique_paths(root, args.mutable_ref)
    explicit = set(args.capability)
    if any(not CAPABILITY_ID.fullmatch(cap) or cap == UNMAPPED for cap in explicit):
        raise CheckError("input_unreadable", "Expected canonical capability IDs")
    max_docs = ROLES[args.role] if args.max_docs is None else args.max_docs
    max_bytes = args.max_bytes
    if not (0 <= max_docs <= MAX_DOCS and 0 <= max_bytes <= MAX_TOTAL_BYTES):
        raise CheckError("input_unreadable", "Invalid context budget")
    rows, registry_digest, status = policy_registry(root, args, output)
    output.update(registry_status=status, registry_digest=registry_digest)
    output["scope_digest"] = canonical_digest({
        "source_paths": source_paths, "capabilities": sorted(explicit),
        "mandatory_refs": sorted(mandatory.values()), "mutable_refs": sorted(mutable.values()),
        "max_docs": max_docs, "max_bytes": max_bytes, "check_stale": args.check_stale,
        "policy_mode": output["policy_mode"], "enabled": output["enabled"],
        "intent_digest": args.intent_sha256, "policy_snapshot_digest": args.policy_snapshot_sha256,
    })
    output["budget"] = {"max_docs": max_docs, "max_bytes": max_bytes,
                        "max_doc_bytes": MAX_DOC_BYTES, "selected_docs": 0, "selected_bytes": 0}
    paired(args.prior_receipt, args.prior_receipt_sha256)
    if not output["enabled"]:
        output["outcome"] = "not_enabled"
        return
    matched = {}
    for path in source_paths:
        path_key = os.path.normcase(str(root / path)) if is_domain_doc(path) else None
        matched[path] = {cap for cap, row in rows.items()
                         if (row.doc and os.path.normcase(str(root / row.doc)) == path_key
                             if path_key is not None else path != INDEX and row.matches(path))}
    output["unresolved_paths"] = sorted(path for path, caps in matched.items() if not caps)
    output["unresolved_capabilities"] = sorted(explicit - rows.keys())
    for path in output["unresolved_paths"]:
        output["gaps"].append(gap("path_unmapped", path=path))
    for cap in output["unresolved_capabilities"]:
        output["gaps"].append(gap("capability_unknown", capability=cap))
    if status == "missing":
        output["gaps"].append(gap("registry_missing", path=INDEX))
        output["outcome"] = "no_context"
        return
    candidates = explicit.intersection(rows)
    candidates.update(cap for caps in matched.values() for cap in caps)
    by_cap = {cap: sorted(path for path, caps in matched.items() if cap in caps)
              for cap in candidates}
    # Explicit capability IDs first, then number of matching exact paths, then ID.
    ordered = sorted(candidates, key=lambda cap: (cap not in explicit, -len(by_cap[cap]), cap))
    previous = prior_reads(root, args, output)
    selected_ids = set()
    used_bytes = 0
    for cap in ordered:
        row = rows[cap]
        if not row.complete:
            output["gaps"].append(gap("row_incomplete", capability=cap, path=row.doc or None))
            continue
        try:
            key = identity(root, row.doc)
        except (CheckError, OSError):
            output["gaps"].append(gap("doc_unusable", capability=cap, path=row.doc))
            continue
        if key in selected_ids:
            output["gaps"].append(gap("doc_alias", capability=cap, path=row.doc))
            continue
        if key in mandatory:
            output["mandatory_matches"].append({"capability": cap, "path": mandatory[key]})
            selected_ids.add(key)
            continue
        if key in mutable:
            output["gaps"].append(gap("mutable_reference_excluded", capability=cap, path=row.doc))
            continue
        if len(output["selected"]) >= max_docs:
            output["gaps"].append(gap("budget_exceeded", capability=cap, path=row.doc))
            continue
        digest, size, problem = read_doc(root, row.doc, min(MAX_DOC_BYTES, max_bytes - used_bytes))
        if problem:
            output["gaps"].append(gap(problem, capability=cap, path=row.doc))
            continue
        entry = {"capability": cap, "path": row.doc, "sha256": digest, "bytes": size,
                 "matched_paths": by_cap[cap], "explicit_capability": cap in explicit,
                 "freshness": "not_assessed", "delivery": "reference", "origin_dispatch_id": None}
        output["selected"].append(entry)
        selected_ids.add(key)
        used_bytes += size

    if args.check_stale and output["selected"]:
        try:
            stale = {item["capability"]: item["reason"] for item in stale_docs(
                root, rows, {item["capability"] for item in output["selected"]})}
            for item in output["selected"]:
                item["freshness"] = stale.get(item["capability"], "no_committed_source_newer_found")
        except (CheckError, OSError, ValueError, RuntimeError):
            for item in output["selected"]:
                item["freshness"] = "unavailable"
            output["gaps"].append(gap("freshness_unavailable", detail="Verify against current source"))
    for item in output["selected"]:
        prior = previous.get(item["path"])
        if (prior and prior["sha256"] == item["sha256"]
                and item["freshness"] in ("not_assessed", "no_committed_source_newer_found")):
            item.update(delivery="reuse_reported_read", origin_dispatch_id=prior["origin_dispatch_id"])
            continue
        output["references"].append({
            "path": item["path"], "category": "evidence", "section_or_ids": [item["capability"]],
            "required": False, "active": True,
            "purpose": "Capability knowledge; verify relevant claims against current code.",
        })
    output["budget"].update(selected_docs=len(output["selected"]), selected_bytes=used_bytes)
    output["outcome"] = "selected" if output["selected"] or output["mandatory_matches"] else "no_context"


def record(root: Path, args: argparse.Namespace, output: dict) -> None:
    expected = binding(args)
    manifest = evidence_json(root, args.selection, args.selection_sha256)
    report = evidence_json(root, args.report, args.report_sha256)
    if (manifest.get("contract") != SELECTION or manifest.get("mode") != "select"
            or manifest.get("binding") != expected or manifest.get("outcome") != "selected"
            or not isinstance(manifest.get("selected"), list)
            or not isinstance(manifest.get("scope_digest"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", manifest["scope_digest"])
            or set(report) != {"contract", "binding", "selection_sha256", "reads"}
            or report.get("contract") != READ_REPORT or report.get("binding") != expected
            or report.get("selection_sha256") != args.selection_sha256
            or not isinstance(report.get("reads"), list)):
        raise CheckError("evidence_unusable", "Consumption report or selection identity mismatch")
    selected = {}
    for item in manifest["selected"]:
        if (not isinstance(item, dict) or not isinstance(item.get("path"), str)
                or not is_domain_doc(item["path"]) or not item["path"].endswith(".md")
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
                or item["path"] in selected or item.get("delivery") not in ("reference", "reuse_reported_read")
                or (item["delivery"] == "reuse_reported_read"
                    and (not isinstance(item.get("origin_dispatch_id"), str) or not item["origin_dispatch_id"]))):
            raise CheckError("evidence_unusable", "Malformed selected reference")
        selected[item["path"]] = item
    reads = {}
    for item in report["reads"]:
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise CheckError("evidence_unusable", "Invalid read report entry")
        path, digest = item["path"], item["sha256"]
        if (not isinstance(path, str) or path in reads or path not in selected
                or selected[path]["delivery"] != "reference" or digest != selected[path]["sha256"]):
            raise CheckError("evidence_unusable", "Reported read is not a selected reference/hash")
        reads[path] = digest

    raw_index = optional_regular_path(root, INDEX)
    current_digest = None if raw_index is None else digest_bytes(raw_index.read_bytes())
    unchanged = current_digest == manifest.get("registry_digest")
    output.update(binding=expected, selection_sha256=args.selection_sha256,
                  scope_digest=manifest["scope_digest"], registry_digest=manifest.get("registry_digest"),
                  registry_unchanged=unchanged, reported_reads=[], reused_reads=[], reusable_reads=[],
                  unread_refs=[], gaps=[])
    for path, item in sorted(selected.items()):
        reused = item["delivery"] == "reuse_reported_read"
        if not reused and path not in reads:
            output["unread_refs"].append(path)
            continue
        origin = item["origin_dispatch_id"] if reused else expected["dispatch_id"]
        entry = {"path": path, "sha256": item["sha256"], "origin_dispatch_id": origin}
        output["reused_reads" if reused else "reported_reads"].append(entry)
        digest, _, problem = read_doc(root, path, MAX_DOC_BYTES)
        if unchanged and not problem and digest == item["sha256"]:
            output["reusable_reads"].append(entry)
        else:
            output["gaps"].append(gap("read_context_changed", path=path,
                                      detail="Reported read is not reusable; resolve again"))
    if not unchanged:
        output["gaps"].append(gap("registry_changed", path=INDEX))
    output["outcome"] = "recorded"
    output["read_provenance"] = "agent_report_only"


def arguments(argv: list[str]) -> argparse.Namespace:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode in ("select", "record"):
        sub = commands.add_parser(mode, allow_abbrev=False)
        sub.add_argument("--root", type=Path, default=Path("."))
        sub.add_argument("--contract", choices=("v2",), required=True)
        sub.add_argument("--workflow-id", required=True)
        sub.add_argument("--role", choices=tuple(ROLES), required=True)
        sub.add_argument("--session-id", required=True)
        sub.add_argument("--dispatch-id", required=True)
        if mode == "select":
            for name in ("source-path", "capability", "mandatory-ref", "mutable-ref"):
                sub.add_argument("--" + name, action="append", default=[])
            sub.add_argument("--max-docs", type=int)
            sub.add_argument("--max-bytes", type=int, default=DEFAULT_TOTAL_BYTES)
            sub.add_argument("--check-stale", action="store_true")
            for name in ("policy-snapshot", "intent", "prior-receipt"):
                sub.add_argument("--" + name)
                sub.add_argument("--" + name + "-sha256", type=sha_arg)
        else:
            for name in ("selection", "report"):
                sub.add_argument("--" + name, required=True)
                sub.add_argument("--" + name + "-sha256", type=sha_arg, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv and argv[0] in ("select", "record") else None
    output = {"contract": CONSUMPTION if mode == "record" else SELECTION,
              "mode": mode, "outcome": "fallback", "references": [],
              "selected": [], "gaps": [], "dispatch_authorized": False}
    try:
        args = arguments(argv)
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise CheckError("input_unreadable", "Root must be a directory")
        (select if mode == "select" else record)(root, args, output)
        code = 0
    except (CheckError, OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError) as exc:
        # Optional context failure must never suppress mandatory References.
        output.update(outcome="fallback", references=[], selected=[], mandatory_matches=[], reusable_reads=[])
        output["gaps"].append(gap(exc.code if isinstance(exc, CheckError) else "context_unavailable",
                                  path=exc.path if isinstance(exc, CheckError) else None, detail=str(exc)))
        code = 2
    print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
