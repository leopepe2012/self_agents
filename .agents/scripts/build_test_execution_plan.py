#!/usr/bin/env python3
"""Build a deterministic draft of a final test execution plan from declared data.

Input is the JSON projection of the approved verification plan (it records the
Markdown plan's sha256; a mismatch is a refusal), the changed paths, an optional
impact handoff, an optional trigger evaluation, and the declared profile file.
The builder decides only what those inputs decide:

- Explicit versioned planning trace binds the projection to approved case rows;
  mandatory cases cannot be excluded by impact or triggers.
- ``always`` and policy-less cases are selected as direct;
- an ``impact_based`` case is selected when one of its ``impact_paths`` globs
  matches a changed path, excluded only when nothing matches and the handoff is
  structurally complete with no gaps, and unresolved otherwise;
- a ``trigger_based`` case is selected or excluded only when every trigger has
  an explicit boolean, and unresolved otherwise.

An unresolved case is never excluded. Profile values are copied as opaque
strings; a case without exactly one bound profile gets a gap entry and no
profile value. The draft always carries ``draft: true`` and is not
dispatchable: the orchestrator still owns scope mode, confidence, reuse
validity, expansion triggers, budget, tier, and every unresolved case, and the
tester still resolves executable identifiers.

The output has no clock input: identical inputs give byte-identical output.
Globs use ``fnmatch.fnmatchcase`` on the POSIX path, so ``*`` also matches
``/``. Snapshot collection skips ``.git`` directories.

Exit codes: 0 draft produced (including drafts with unresolved cases or gaps);
1 invalid content (projection without ``source`` or ``cases``, duplicate case
ID, mismatched ``--verification-plan-ref``, malformed profile, handoff, or
trigger data, or an ``--output`` that cannot be written); 2 refusal (an
unreadable ``--plan``, an explicitly named handoff or trigger file that cannot
be read, an unsafe workspace path, or a ``source.sha256`` that does not match
the file at ``source.path``). Every run prints exactly one JSON object on
stdout; on exit 1 or 2 it is ``{"draft": null, "errors": [...]}``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any

from impact_handoff_normalization import normalize, authoritative_source, ImpactError

DEFAULT_PROFILES_REL = ".agents/runner-profiles.json"
SOURCE_STATES = ("IMPLEMENTATION", "REMEDIATION", "TEST_REMEDIATION")
EVIDENCE_KINDS = {"scoped", "standalone"}


class BuilderError(Exception):
    """Carries the exit code class (1 invalid content, 2 refusal) with its message."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def is_workspace_path(value: Any) -> bool:
    """Workspace-relative POSIX path: no backslash, not absolute, no empty, ``.`` or ``..`` segment."""
    if not isinstance(value, str) or not value or "\\" in value or PurePosixPath(value).is_absolute():
        return False
    return all(segment not in {"", ".", ".."} for segment in value.split("/"))


def input_path(root: Path, value: str) -> Path:
    """Input and output files may be absolute; a relative one resolves against the root."""
    path = Path(value)
    return path if path.is_absolute() else root / path


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strings(value: Any) -> list[str]:
    """List entries that are strings; anything else is ignored."""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def load_object(
    path: Path, label: str, unreadable_code: int, unparseable_code: int = 1
) -> tuple[dict[str, Any], bytes]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise BuilderError(unreadable_code, f"{label}: cannot read {path}: {exc}") from exc
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BuilderError(unparseable_code, f"{label}: invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise BuilderError(1, f"{label}: JSON object required")
    return value, data


def load_projection(root: Path, plan_path: Path, *, source_bytes: bytes | None = None) -> tuple[str, list[dict[str, Any]], list[Any], str, str]:
    # A projection that cannot be parsed is unreadable (refusal), not malformed content.
    projection, data = load_object(plan_path, "--plan", 2, 2)
    source = projection.get("source")
    plan = projection.get("verification_plan")
    cases = plan.get("cases") if isinstance(plan, dict) else None
    if not isinstance(source, dict) or not isinstance(source.get("path"), str) or not isinstance(source.get("sha256"), str):
        raise BuilderError(1, "--plan: projection requires source.path and source.sha256")
    if not isinstance(cases, list):
        raise BuilderError(1, "--plan: projection requires verification_plan.cases")
    seen: set[str] = set()
    for case in cases:
        identifier = case.get("id") if isinstance(case, dict) else None
        if not isinstance(identifier, str) or not identifier:
            raise BuilderError(1, "--plan: every case requires a string id")
        if identifier in seen:
            raise BuilderError(1, f"--plan: duplicate case id {identifier}")
        seen.add(identifier)
    source_path = source["path"]
    if not is_workspace_path(source_path):
        raise BuilderError(2, f"source.path {source_path!r}: unsafe workspace path")
    target = root / source_path
    if source_bytes is None and (not target.is_file() or not target.resolve().is_relative_to(root)):
        raise BuilderError(2, f"source.path {source_path!r}: approved plan file not found in the workspace")
    actual_sha=hashlib.sha256(source_bytes).hexdigest() if source_bytes is not None else sha256_of(target)
    if actual_sha != source["sha256"]:
        raise BuilderError(2, f"source.sha256 does not match {source_path}; rebuild the projection from the approved plan")
    mapping = plan.get("verification_mapping")
    return source_path, cases, mapping if isinstance(mapping, list) else [], hashlib.sha256(data).hexdigest(), source["sha256"]


def load_profiles(path: Path) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Return the declared profiles and the file hash; a missing file is a gap source, not an error."""
    if not path.is_file():
        return None, None
    document, data = load_object(path, "--profiles", 1)
    profiles = document.get("profiles")
    if document.get("version") != 1 or not isinstance(profiles, list):
        raise BuilderError(1, "--profiles: version 1 and a profiles list are required")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for profile in profiles:
        if not isinstance(profile, dict):
            raise BuilderError(1, "--profiles: every profile must be an object")
        identifier, runner, globs = profile.get("id"), profile.get("runner"), profile.get("test_globs")
        if (
            not isinstance(identifier, str) or not identifier
            or not isinstance(runner, str) or not runner
            or profile.get("evidence") not in EVIDENCE_KINDS
            or not isinstance(globs, list) or any(not isinstance(item, str) for item in globs)
        ):
            raise BuilderError(1, "--profiles: id, runner, evidence (scoped | standalone) and test_globs are required")
        if identifier in seen:
            raise BuilderError(1, f"--profiles: duplicate profile id {identifier}")
        seen.add(identifier)
        normalized.append({"id": identifier, "runner": runner, "test_globs": globs,
                           "snapshot_globs": strings(profile.get("snapshot_globs"))})
    return normalized, hashlib.sha256(data).hexdigest()


def check_path(case: dict[str, Any], mapping: list[Any]) -> str | None:
    """Part of the case's ``existing_check`` before the first ``::``, else the mapped one."""
    check = case.get("existing_check")
    if not isinstance(check, str) or not check:
        check = next(
            (entry["existing_check"] for entry in mapping
             if isinstance(entry, dict) and isinstance(entry.get("existing_check"), str) and entry["existing_check"]
             and case["id"] in strings(entry.get("requirement_or_case_ids"))),
            None,
        )
    return check.split("::", 1)[0] if check else None


def bind_profile(
    case: dict[str, Any], mapping: list[Any], profiles: list[dict[str, Any]] | None
) -> tuple[dict[str, Any] | None, str | None]:
    """Return the single bound profile, or the gap reason."""
    if profiles is None:
        return None, "profiles_missing"
    named = case.get("runner_profile")
    if isinstance(named, str) and named:
        match = next((profile for profile in profiles if profile["id"] == named), None)
        return (match, None) if match else (None, "profile_unknown")
    path = check_path(case, mapping)
    matches = [
        profile for profile in profiles
        if path and any(fnmatchcase(path, glob) for glob in profile["test_globs"])
    ]
    if len(matches) == 1:
        return matches[0], None
    return None, "profile_ambiguous" if matches else "profile_unbound"


def classify(
    case: dict[str, Any],
    changed_paths: list[str],
    completeness: str,
    has_gaps: bool,
    triggers_evaluated: dict[str, Any] | None,
) -> tuple[str, str]:
    """Return (bucket, reason); bucket is a selected-cases key, ``excluded`` or ``unresolved``."""
    policy = case.get("selection_policy")
    if policy == "impact_based":
        globs = case.get("impact_paths")
        if not isinstance(globs,list) or not globs or any(not isinstance(g,str) or not g.strip() for g in globs):
            return "unresolved", "impact_paths_missing"
        for glob in globs:
            hit = next((path for path in changed_paths if fnmatchcase(path, glob)), None)
            if hit is not None:
                return "impacted_regression", f"impact_paths glob {glob} matches changed path {hit}"
        # Excluding needs positive evidence that the compared path set is the whole delta.
        if completeness != "complete":
            return "unresolved", "structural_completeness_not_complete"
        if has_gaps:
            return "unresolved", "verification_relevant_gaps_present"
        return "excluded", f"no changed path matches impact_paths {globs}; {len(changed_paths)} path(s) compared"
    if policy == "trigger_based":
        triggers = case.get("triggers")
        evaluated = triggers_evaluated or {}
        if (not isinstance(triggers,list) or not triggers
                or any(not isinstance(trigger,str) or not trigger.strip() or not isinstance(evaluated.get(trigger), bool) for trigger in triggers)):
            return "unresolved", "trigger_not_evaluated"
        active = [trigger for trigger in triggers if evaluated[trigger]]
        if active:
            return "conditional", f"active trigger(s) {active}"
        return "excluded", f"no active trigger among {triggers}"
    if policy == "always":
        return "direct", "selection_policy always"
    # A missing or unrecognized policy is selected conservatively rather than guessed away.
    return "direct", "selection_policy missing or unrecognized; selected conservatively"


def snapshot_files(
    root: Path, source_path: str, changed_paths: list[str], snapshot_globs: list[str]
) -> list[dict[str, str]]:
    paths = {source_path}
    for path in changed_paths:
        if is_workspace_path(path) and (root / path).is_file() and (root / path).resolve().is_relative_to(root):
            paths.add(path)
    if snapshot_globs:
        for directory, names, files in os.walk(root):
            names[:] = sorted(name for name in names if name != ".git")
            for name in files:
                relative = (Path(directory) / name).relative_to(root).as_posix()
                if any(fnmatchcase(relative, glob) for glob in snapshot_globs):
                    paths.add(relative)
    # Snapshot globs are not authority to follow links outside the workspace.
    from check_knowledge_targets import CheckError,evidence_bytes
    from impact_handoff_normalization import path_identity
    try:
        result=[]
        for path in sorted(paths):
            if path_identity(root,path) is None:
                raise ImpactError("Snapshot input disappeared: "+path)
            result.append({"path":path,"sha256":hashlib.sha256(evidence_bytes(root,path)).hexdigest()})
        return result
    except (CheckError,ImpactError,OSError,ValueError) as exc:
        raise BuilderError(2,f"Unsafe or missing draft snapshot input: {exc}") from exc


def build(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    for index, path in enumerate(args.changed_file):
        for char in path:
            if ord(char) < 32 or ord(char) == 127:
                raise BuilderError(2, f"--changed-file[{index}]: control character U+{ord(char):04X}")
        if not is_workspace_path(path):
            raise BuilderError(2, f"--changed-file {path!r}: unsafe workspace path")
    source_path, cases, mapping, plan_sha256, approved_sha256 = load_projection(root, input_path(root, args.plan))
    if args.verification_plan_ref is not None and args.verification_plan_ref != source_path:
        raise BuilderError(1, f"--verification-plan-ref {args.verification_plan_ref!r} differs from source.path {source_path!r}")

    from knowledge_stage_evidence import approved_evidence_requirements,logical_reference
    from check_knowledge_targets import CheckError,evidence_bytes
    try:
        approved_raw=evidence_bytes(root,source_path,approved_sha256)
    except (CheckError,OSError,ValueError) as exc:
        raise BuilderError(2,f"Approved verification input changed or is unsafe: {exc}") from exc
    try:
        from knowledge_plan_trace import approved_verification_projection
        mandatory=approved_verification_projection(approved_raw,cases,mapping)
        declarations=approved_evidence_requirements(approved_raw)
        reuse_policies=approved_evidence_requirements(approved_raw,reuse_policies=True)
        declared={case:requirement for (phase,case),requirement in declarations.items() if phase=="TESTING"}
        if not set(declared)<={case["id"] for case in cases}:
            raise BuilderError(1,"Approved evidence requirement is missing from verification projection")
        for case in cases:
            requirement=declared.get(case["id"])
            if case["id"] in reuse_policies:
                if case.get("freshness_policy","reuse_if_valid")!="reuse_if_valid":
                    raise BuilderError(1,f"Case {case['id']}: projection contradicts approved freshness policy")
                case["freshness_policy"]="reuse_if_valid"
            if requirement is not None:
                if "evidence_requirement" in case and case["evidence_requirement"]!=requirement:
                    raise BuilderError(1,f"Case {case['id']}: projection changes approved evidence requirement")
                case["evidence_requirement"]=requirement
            if "evidence_requirement" in case:
                slot,binding=logical_reference(case["evidence_requirement"])
                if (case["evidence_requirement"].get("case_id") not in (None,case["id"])
                        or binding=="current_cycle" and slot not in ("test_execution_plan","test_report")):
                    raise BuilderError(1,f"Case {case['id']}: invalid final evidence requirement identity")
    except (CheckError,ValueError,TypeError) as exc:
        raise BuilderError(1,f"Invalid approved evidence requirements: {exc}") from exc
    handoff: dict[str, Any] = {}
    if args.impact_handoff is not None:
        handoff, _ = load_object(input_path(root, args.impact_handoff), "--impact-handoff", 2)
    try:
        if bool(args.runtime_state)!=bool(args.runtime_state_sha256):
            raise ImpactError("Runtime state ref and hash must be supplied together")
        source=authoritative_source(root,args.runtime_state,args.runtime_state_sha256,
                  args.testing_source_state,args.source_change_ref) if args.runtime_state else None
        if source and source.get("verification_plan") is not None and source["verification_plan"]!={"ref":source_path,"sha256":approved_sha256}:
            raise ImpactError("Projection differs from the runtime approved verification revision")
        impact = normalize(root, handoff, args.changed_file,
                           baseline_ref=args.delta_baseline, baseline_sha256=args.delta_baseline_sha256,
                           source=source)
        if source and sha256_of(root/args.runtime_state)!=args.runtime_state_sha256:
            raise ImpactError("Runtime state changed while building draft")
    except ImpactError as exc:
        raise BuilderError(2, str(exc)) from exc
    changed_paths = impact["changed_paths"]
    frontier = impact["matching_paths"]
    completeness = impact["structural_completeness"]["effective"]
    has_gaps = bool(impact["verification_relevant_gaps"])
    triggers_evaluated = None
    if args.trigger_evaluation is not None:
        triggers_evaluated, _ = load_object(input_path(root, args.trigger_evaluation), "--trigger-evaluation", 2)
    profiles_path = input_path(root, args.profiles if args.profiles is not None else DEFAULT_PROFILES_REL)
    profiles, profiles_sha256 = load_profiles(profiles_path)

    selected: dict[str, list[str]] = {"direct": [], "impacted_regression": [], "conditional": []}
    decisions: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    unresolved: list[dict[str, str]] = []
    gaps: list[dict[str, str]] = []
    snapshot_globs: list[str] = []
    for case in cases:
        bucket, reason = classify(case, frontier, completeness, has_gaps, triggers_evaluated)
        if case["id"] in mandatory and bucket in ("excluded","unresolved"):
            bucket,reason="direct","approved mandatory verification; "+reason
        if bucket == "excluded":
            excluded.append({"case_id": case["id"], "reason": reason})
            continue
        if bucket == "unresolved":
            unresolved.append({"case_id": case["id"], "reason": reason})
            continue
        selected[bucket].append(case["id"])
        decision: dict[str, Any] = {
            "case_id": case["id"],
            "mode": None if case.get("freshness_policy") == "reuse_if_valid" else "execute",
            "selection_source": (
                "deterministic" if case.get("selection_policy") in ("always", "impact_based", "trigger_based")
                else "fallback_conservative"
            ),
            "assessment_ref": None,
            "reason": reason,
            "evidence_ref": None,
            "validity_assessment": None,
        }
        if "evidence_requirement" in case:
            decision["evidence_requirement"]=case["evidence_requirement"]
        profile, gap = bind_profile(case, mapping, profiles)
        if profile is None:
            gaps.append({"case_id": case["id"], "reason": gap})
        else:
            decision["runner_profile"] = profile["id"]
            decision["runner"] = profile["runner"]
            snapshot_globs.extend(profile["snapshot_globs"])
        decisions.append(decision)

    snapshot=snapshot_files(root,source_path,frontier,snapshot_globs)
    try:
        evidence_bytes(root,source_path,approved_sha256)
        if source:
            evidence_bytes(root,args.runtime_state,args.runtime_state_sha256)
            identity=source.get("identity") or {}
            if identity.get("mutation_delta"):
                from check_knowledge_targets import capture_v2_baseline,canonical_digest,strict_v6_git_boundary
                strict_v6_git_boundary(root,source.get("controls"))
                report=identity["source_report"]
                evidence_bytes(root,report["ref"],report["sha256"])
                if canonical_digest(capture_v2_baseline(root,controls=source.get("controls"),frontier=source["baseline"]))!=identity["mutation_delta"]["post_workspace_digest"]:
                    raise ImpactError("Source workspace drifted before draft publication")
    except (CheckError,ImpactError,OSError,ValueError) as exc:
        raise BuilderError(2,f"Draft source changed or is unsafe: {exc}") from exc
    return {
        "draft": True,
        "source_change_ref": args.source_change_ref,
        "verification_plan_ref": source_path,
        "testing_source_state": args.testing_source_state,
        "selected_cases": selected,
        "decisions": decisions,
        "excluded_cases": excluded,
        "unresolved_cases": unresolved,
        "runner_profile_gaps": gaps,
        "snapshot": {"files": snapshot},
        "builder": {
            "version": 1,
            "inputs": {"plan_sha256": plan_sha256, "profiles_sha256": profiles_sha256,
                       "changed_paths": changed_paths, "impact": impact},
        },
    }


def serialize(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def emit(data: bytes) -> None:
    """Write UTF-8 bytes directly so stdout and ``--output`` are identical on every platform."""
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument("--plan", required=True, help="Verification-plan projection JSON")
    parser.add_argument("--verification-plan-ref", help="Must equal the projection's source.path when given")
    parser.add_argument("--source-change-ref", required=True, help="Implementation/remediation report reference")
    parser.add_argument("--testing-source-state", required=True, choices=SOURCE_STATES)
    parser.add_argument("--changed-file", action="append", default=[], help="Changed workspace path. May be repeated.")
    parser.add_argument("--impact-handoff", help="Declared impact handoff JSON object")
    parser.add_argument("--runtime-state", help="Canonical live core runtime state for current accepted source")
    parser.add_argument("--runtime-state-sha256", help="Exact runtime state hash, paired with --runtime-state")
    parser.add_argument("--delta-baseline", help="Existing pre-dispatch knowledge-baseline/v2 evidence ref")
    parser.add_argument("--delta-baseline-sha256", help="Pinned hash of the existing baseline; required with ref")
    parser.add_argument("--trigger-evaluation", help="JSON object mapping trigger to boolean")
    parser.add_argument("--profiles", help=f"Profile file (default: <root>/{DEFAULT_PROFILES_REL})")
    parser.add_argument("--output", help="Also write the draft bytes to this file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    try:
        data = serialize(build(args, root))
        if args.output is not None:
            try:
                input_path(root, args.output).write_bytes(data)
            except OSError as exc:
                raise BuilderError(1, f"--output: cannot write {args.output}: {exc}") from exc
    except BuilderError as exc:
        emit(serialize({"draft": None, "errors": [str(exc)]}))
        return exc.code
    except OSError as exc:
        # A workspace file vanished or became unreadable while hashing the snapshot.
        emit(serialize({"draft": None, "errors": [f"cannot read a workspace input: {exc}"]}))
        return 2
    emit(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
