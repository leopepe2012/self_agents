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
    resolve_knowledge_policy, sha_arg, status_preview, valid_workflow_id, transition_for,
    workspace_path,
)

from audit_knowledge import FRESHNESS_PROTOCOL, MAX_DOC_BYTES, read_doc, scope_matches, scoped_freshness
from knowledge_delivery import runtime_epoch, bound_references

SELECTION = "knowledge-context/v1"
CONSUMPTION = "knowledge-consumption/v1"
READ_REPORT = "knowledge-read-report/v1"
ROLES = {"orchestrator": 6, "req_analyzer": 2, "explorer": 4, "planner": 6,
         "implementer": 4, "tester": 3, "code_reviewer": 6}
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
        before, transition_digest = transition_for(root, receipt)
        after = registry_from_data(root, receipt["prospective_registry"])
        conflicts, _ = registry_reconciliation(before, after, rows,
                                               transition_digest, digest)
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


def prior_reads(root: Path, args: argparse.Namespace, output: dict) -> dict:
    paired(args.prior_receipt, args.prior_receipt_sha256)
    if not args.prior_receipt:
        return {}
    if args.runtime_state and output.get("mutation_epoch") is None:
        output["gaps"].append(gap("mutation_epoch_unverified", detail="Select fresh references"))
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
                or (args.runtime_state and (prior.get("mutation_epoch") != output["mutation_epoch"]
                    or prior.get("delivery_provenance") not in ("local_bound_prompt", "native_task_prompt_bound")))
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
    state, epoch = runtime_epoch(root, args.runtime_state, args.workflow_id)
    if state is not None and state.get("workflow_definition_version") == 6:
        k = state["execution"]["project_knowledge"]
        if k.get("intent"):
            if {"ref": args.intent, "sha256": args.intent_sha256} != k["intent"] or args.policy_snapshot:
                raise CheckError("knowledge_delivery_unverified", "Selection must use current pinned intent")
        elif {"ref": args.policy_snapshot, "sha256": args.policy_snapshot_sha256} != k["policy"] or args.intent:
            raise CheckError("knowledge_delivery_unverified", "Selection must use current pinned policy")
    rows, registry_digest, status = policy_registry(root, args, output)
    output.update(registry_status=status, registry_digest=registry_digest)
    output["mutation_epoch"] = epoch
    output["runtime_state"] = args.runtime_state
    output["scope_digest"] = canonical_digest({
        "source_paths": source_paths, "capabilities": sorted(explicit),
        "mandatory_refs": sorted(mandatory.values()), "mutable_refs": sorted(mutable.values()),
        "max_docs": max_docs, "max_bytes": max_bytes, "check_stale": args.check_stale,
        "policy_mode": output["policy_mode"], "enabled": output["enabled"],
        "intent_digest": args.intent_sha256, "policy_snapshot_digest": args.policy_snapshot_sha256,
        **({"freshness_protocol": FRESHNESS_PROTOCOL} if args.check_stale else {}),
        **({"mutation_epoch": epoch} if args.runtime_state else {}),
    })
    output["budget"] = {"max_docs": max_docs, "max_bytes": max_bytes,
                        "max_doc_bytes": MAX_DOC_BYTES, "selected_docs": 0, "selected_bytes": 0}
    paired(args.prior_receipt, args.prior_receipt_sha256)
    if not output["enabled"]:
        output["outcome"] = "not_enabled"
        return
    matched = scope_matches(root, rows, source_paths)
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
        diagnostics = scoped_freshness(root, rows, {
            item["capability"]: item["matched_paths"] for item in output["selected"]})
        for item in output["selected"]:
            diagnostic = diagnostics[item["capability"]]
            item["freshness"] = diagnostic["status"]
            item["freshness_diagnostic"] = diagnostic
        if any(item["freshness"] == "unavailable" for item in output["selected"]):
            output["gaps"].append(gap("freshness_unavailable", detail="Verify against current source"))
        for item in output["selected"]:
            if item["freshness"] not in ("not_assessed", "no_scoped_change_detected"):
                output["gaps"].append(gap("freshness_requires_source_verification",
                    capability=item["capability"], path=item["path"], detail=item["freshness"]))
    for item in output["selected"]:
        prior = previous.get(item["path"])
        if (prior and prior["sha256"] == item["sha256"]
                and item["freshness"] in ("not_assessed", "no_scoped_change_detected")):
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
    if manifest.get("runtime_state") != args.runtime_state:
        raise CheckError("knowledge_delivery_unverified", "Selection and report must use the same runtime-state binding")
    state, epoch = runtime_epoch(root, args.runtime_state, args.workflow_id)
    delivered, provenance = bound_references(root, args, manifest, state)
    reads = {}
    for item in report["reads"]:
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise CheckError("evidence_unusable", "Invalid read report entry")
        path, digest = item["path"], item["sha256"]
        if (not isinstance(path, str) or path in reads or path not in selected
                or selected[path]["delivery"] != "reference" or digest != selected[path]["sha256"]):
            raise CheckError("evidence_unusable", "Reported read is not a selected reference/hash")
        if delivered is not None and delivered.get(path) != digest:
            raise CheckError("knowledge_delivery_unverified", "Reported read was not in bound active references", path)
        reads[path] = digest

    # Read-report identity has already been verified. A current registry I/O
    # failure invalidates reuse, not the historical fact of a reported read.
    registry_issue = None
    try:
        raw_index = optional_regular_path(root, INDEX)
        current_digest = None if raw_index is None else digest_bytes(raw_index.read_bytes())
        unchanged = current_digest == manifest.get("registry_digest")
    except (CheckError, OSError) as exc:
        unchanged = None
        registry_issue = str(exc)
    output.update(binding=expected, selection_sha256=args.selection_sha256,
                  scope_digest=manifest["scope_digest"], registry_digest=manifest.get("registry_digest"),
                  registry_unchanged=unchanged, reported_reads=[], reused_reads=[], reusable_reads=[],
                  unread_refs=[], gaps=[], mutation_epoch=epoch, delivery_provenance=provenance)
    for path, item in sorted(selected.items()):
        reused = item["delivery"] == "reuse_reported_read"
        if not reused and path not in reads:
            output["unread_refs"].append(path)
            continue
        origin = item["origin_dispatch_id"] if reused else expected["dispatch_id"]
        entry = {"path": path, "sha256": item["sha256"], "origin_dispatch_id": origin}
        output["reused_reads" if reused else "reported_reads"].append(entry)
        digest, _, problem = read_doc(root, path, MAX_DOC_BYTES)
        epoch_ok = not args.runtime_state or (epoch is not None and epoch == manifest.get("mutation_epoch")
                                               and provenance in ("local_bound_prompt", "native_task_prompt_bound"))
        freshness_ok = item.get("freshness") in ("not_assessed", "no_scoped_change_detected")
        if unchanged is True and not problem and digest == item["sha256"] and epoch_ok and freshness_ok:
            output["reusable_reads"].append(entry)
        else:
            output["gaps"].append(gap("read_context_changed", path=path,
                                      detail="Reported read is not reusable; resolve again"))
    if registry_issue is not None:
        output["gaps"].append(gap("registry_unavailable", path=INDEX, detail=registry_issue))
    elif unchanged is False:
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
        sub.add_argument("--runtime-state")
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
            sub.add_argument("--assurance-dir")
            sub.add_argument("--assurance-input")
            sub.add_argument("--binding-sha256", type=sha_arg)
            for name in ("selection", "report"):
                sub.add_argument("--" + name, required=True)
                sub.add_argument("--" + name + "-sha256", type=sha_arg, required=True)
    return parser.parse_args(argv)


def optional_action(output: dict) -> str:
    """Advisory consumer routing; never a mandatory-context or dispatch decision."""
    if output["mode"] == "record":
        return "defer_read_reuse" if output["outcome"] != "recorded" or output["gaps"] else "record_only"
    if output["outcome"] == "not_enabled":
        return "omit_optional_context"
    if output["outcome"] in ("fallback", "no_context"):
        return "mandatory_only_source_verification"
    return "verify_optional_refs_against_source" if output["gaps"] else "use_advisory_refs"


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
        output.update(outcome="fallback", references=[], selected=[], mandatory_matches=[], reusable_reads=[],
                      reported_reads=[], reused_reads=[], unread_refs=[])
        if isinstance(output.get("budget"), dict):
            output["budget"].update(selected_docs=0, selected_bytes=0)
        output["gaps"].append(gap(exc.code if isinstance(exc, CheckError) else "context_unavailable",
                                  path=exc.path if isinstance(exc, CheckError) else None, detail=str(exc)))
        code = 2
    output["optional_action"] = optional_action(output)
    print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
