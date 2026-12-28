"""D09 level-one draft normalization; no dispatch authority.

A caller must obtain the baseline pointer from the existing authoritative
mutation boundary, not capture it after execution. This adapter verifies
bytes and the observed Git delta; it does not authorize the supplied pointer.
Without that evidence, declarations cannot justify structural exclusions.
"""
from pathlib import PurePosixPath
import re
from check_knowledge_targets import (CheckError, evidence_bytes, digest_bytes,
    changed_paths_v2, optional_regular_path, tracked_exact, relative_posix,
    strict_json, canonical_digest, ignored_runtime_ref)


class ImpactError(Exception):
    pass


def path_identity(root, value, field="impact_handoff.changed_files", index=0):
    if isinstance(value, str):
        for char in value:
            if ord(char) < 32 or ord(char) == 127:
                raise ImpactError(f"{field}[{index}]: control character U+{ord(char):04X}")
    if (not isinstance(value,str) or not value or not relative_posix(value)
            or PurePosixPath(value).is_absolute()
            or any(c in value for c in ("*", "?", "[", "]"))
            or value.split("/")[0].casefold()==".git"):
        raise ImpactError(f"Unsafe or malformed impact path: {value!r}")
    try:
        # Inspect spelling on all platforms, including case-insensitive hosts.
        current=root
        for part in value.split("/"):
            if current.is_dir():
                matches=[p.name for p in current.iterdir() if p.name.casefold()==part.casefold()]
                if matches and matches!=[part]:
                    raise ImpactError(f"Case-alias impact path: {value!r}")
            current=current/part
        return optional_regular_path(root,value)
    except (CheckError,OSError) as exc:
        raise ImpactError(f"Unsafe impact path {value!r}: {exc}") from exc


def committed_delta(root,workflow,boundary,resolution):
    """Read actual changed paths from the retained ordinary diagnostic.

    An accepted delivery disposition records actual mutation even when the
    proposed event failed. Undelivered and rejected attempts have unknown
    delta here; never convert these to empty changes.
    """
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_pointer
    if (resolution.get("return_disposition","accepted")!="accepted"
            or resolution.get("outcome") not in ("accepted","failed") or not resolution.get("receipt")):
        return None
    ordinary=pointer(root,workflow,committed_pointer(root,workflow,boundary,resolution,"diagnostic"))
    delta=ordinary.get("actual_changed_paths")
    if (not isinstance(delta,list) or any(not isinstance(p,str) or not relative_posix(p) for p in delta)
            or len(set(delta))!=len(delta) or not set(delta).issubset(boundary["allowed_paths"])
            or ordinary.get("baseline_ref")!=boundary["baseline"]["ref"]):
        raise ImpactError("Committed source delta evidence is malformed")
    return sorted(delta)


def authoritative_source(root, state_ref, state_sha256, source_state, source_ref):
    """Read the current settled implementer boundary; never search for older passes."""
    from knowledge_core import context, closed, MUTATION
    from check_knowledge_targets import strict_v6_git_boundary
    import knowledge_worktree as worktree
    try:
        raw=evidence_bytes(root,state_ref,state_sha256)
        state=strict_json(raw,state_ref,"impact_state_invalid")
        k,intent,workflow=context(root,state)
        ignored_runtime_ref(root,workflow,state_ref)
        if (state_ref!=f".agents/orchestration/runtime/{workflow}.json"
                or state["current_state"]!="TESTING"
                or state.get("testing",{}).get("source_state")!=source_state
                or source_ref!=state["artifacts"].get("implementation_report")
                or any(k.get(key) for key in ("outstanding_boundary","expected_review",
                    "dispatch_claim"))):
            raise ImpactError("Expected settled current TESTING source and canonical runtime state")
        worktree.require_parent_idle(root,workflow)
        from knowledge_core import trusted_controls
        controls=trusted_controls(root,intent)
        strict_v6_git_boundary(root,intent["planned_paths"],controls)
        records=closed(root,workflow,k)
        if not records:
            raise ImpactError("No committed source dispatch")
        boundary,resolution=records[-1]
        lineage=[]
        for ordinal,(old,entry) in enumerate(records):
            if old["contract"]!=MUTATION:
                continue
            delta=committed_delta(root,workflow,old,entry)
            item={"dispatch_id":old["dispatch_id"],"state":old["state"],
                  "boundary":entry["boundary"],"resolution":k["boundary_history"][ordinal],
                  "outcome":entry["outcome"],"changed_paths":delta}
            lineage.append(item)
        if boundary["contract"]!=MUTATION:
            raise ImpactError("Latest resolution is not a mutation source")
        if boundary["intent_digest"]!=k["intent"]["sha256"]:
            raise ImpactError("Latest mutation belongs to a superseded intent")
        if boundary["role"]!="implementer":
            raise ImpactError("Unsupported current mutation source")
        if boundary["state"]!=source_state or resolution["outcome"]!="accepted":
            raise ImpactError("Latest resolution is not the accepted current production source")
        delta=lineage[-1]["changed_paths"]
        if delta is None:
            return {"identity":None,"baseline":None,"changed_paths":None,
                    "mutation_lineage":lineage,"source_gap":"UNSETTLED_OR_UNVERIFIED_MUTATION",
                    "state":{"ref":state_ref,"sha256":state_sha256}}
        report=path_identity(root,source_ref)
        if report is None:
            raise ImpactError("Current source report missing")
        report_pointer={"ref":source_ref,"sha256":digest_bytes(evidence_bytes(root,source_ref))}
        identity={"workflow_id":workflow,"dispatch_id":boundary["dispatch_id"],
                  "intent_digest":boundary["intent_digest"],"boundary":resolution["boundary"],
                  "resolution":k["boundary_history"][-1],"source_report":report_pointer}
        return {"identity":identity,"baseline":boundary["baseline"],"changed_paths":delta,
                "mutation_lineage":lineage,"source_gap":"UNPINNED_POST_MUTATION_SNAPSHOT",
                "controls":controls,"paths":intent["planned_paths"],
                "state":{"ref":state_ref,"sha256":state_sha256}}
    except (CheckError,OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ImpactError(f"Authoritative source unavailable: {exc}") from exc


def normalize(root, handoff, cli_paths, *, baseline_ref=None, baseline_sha256=None,
              source=None):
    gaps=[]
    def gap(code,value):
        gaps.append({"code":code,"value":value})
    def values(key):
        value=handoff.get(key,[])
        if not isinstance(value,list):
            gap("MALFORMED_HANDOFF_FIELD",key)
            return []
        return value
    def exact_paths(seq, field="impact_handoff.changed_files"):
        result=set()
        for index, value in enumerate(seq):
            path_identity(root,value,field,index)
            if any(p.casefold()==value.casefold() and p!=value for p in result):
                raise ImpactError("Case-alias impact paths")
            result.add(value)
        return result
    # Explicit empty arrays assert no change; omission is different.
    cli=list(cli_paths)
    declared_sets=[exact_paths(cli,"--changed-file")] if cli else []
    for key in ("changed_files","changed_paths"):
        if key in handoff:
            paths=values(key)
            if isinstance(handoff[key],list):
                declared_sets.append(exact_paths(paths,"impact_handoff.changed_files" if key=="changed_files" else "changed_paths"))
    declared=set().union(*declared_sets)
    if source is not None:
        if baseline_ref is not None or baseline_sha256 is not None:
            raise ImpactError("Do not combine runtime source and caller baseline")
        if source.get("source_gap"):
            gap(source["source_gap"],None)
        if source["baseline"] is not None:
            baseline_ref=source["baseline"]["ref"]
            baseline_sha256=source["baseline"]["sha256"]
    actual=set()
    baseline=None
    if bool(baseline_ref)!=bool(baseline_sha256):
        raise ImpactError("Delta baseline ref and hash must be supplied together")
    if baseline_ref:
        if not isinstance(baseline_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",baseline_sha256):
            raise ImpactError("Invalid delta baseline digest")
        try:
            raw=evidence_bytes(root,baseline_ref,baseline_sha256)
            actual=changed_paths_v2(root,baseline_ref,controls=source.get("controls") if source else None,
                                    paths=source.get("paths") if source else None)
            if digest_bytes(evidence_bytes(root,baseline_ref))!=digest_bytes(raw):
                raise ImpactError("Delta baseline changed during normalization")
            actual=exact_paths(actual)
        except (CheckError,OSError,ValueError) as exc:
            raise ImpactError(f"Delta evidence unusable: {exc}") from exc
        baseline={"ref":baseline_ref,"sha256":baseline_sha256}
        if any(paths!=actual for paths in declared_sets):
            raise ImpactError("Declared changed paths differ from verified Git delta")
        if source is not None and actual!=set(source["changed_paths"]):
            raise ImpactError("Workspace delta drifted after committed source resolution")
    else:
        gap("UNVERIFIED_ACTUAL_DELTA",sorted(declared))
    consumers=set()
    semantic=[]
    for item in values("verified_consumer_paths"):
        target=path_identity(root,item)
        try:
            verified=target is not None and (item in actual or tracked_exact(root,item))
        except CheckError:
            verified=False
        if verified:
            consumers.add(item)
        else:
            gap("UNVERIFIED_CONSUMER_PATH",item)
    for item in values("verified_consumers"):
        if not isinstance(item,str) or not item.strip():
            gap("MALFORMED_LEGACY_CONSUMER",item)
            continue
        # Legacy entries are ambiguous; preserve them as semantic evidence
        # unless their exact repository path can be verified.
        if (item.startswith(("/", "\\")) or ".." in item.split("/") or
                "\\" in item or re.match(r"^[A-Za-z]:",item)):
            raise ImpactError(f"Unsafe legacy consumer path: {item!r}")
        try:
            target=path_identity(root,item)
            verified=target is not None and (item in actual or tracked_exact(root,item))
        except ImpactError:
            raise
        except CheckError:
            verified=False
        if verified:
            consumers.add(item)
        else:
            semantic.append(item)
            gap("UNRESOLVED_LEGACY_CONSUMER",item)
    symbols=values("verified_consumer_symbols")
    mappings=values("symbol_mappings")
    verified_symbols=[]
    verified_mappings=[]
    by_symbol={}
    for mapping in mappings:
        if not isinstance(mapping,dict) or set(mapping)!={"symbol","evidence"} or not isinstance(mapping["symbol"],str):
            gap("MALFORMED_SYMBOL_MAPPING",mapping)
            continue
        by_symbol.setdefault(mapping["symbol"],[]).append(mapping["evidence"])
    for symbol in symbols:
        if not isinstance(symbol,str) or not symbol.strip() or source is None or source.get("identity") is None or source.get("source_gap") or len(by_symbol.get(symbol,[]))!=1:
            gap("UNRESOLVED_CONSUMER_SYMBOL",symbol)
            continue
        ref=by_symbol[symbol][0]
        try:
            if not isinstance(ref,dict) or set(ref)!={"ref","sha256"}:
                raise ImpactError("Invalid mapping evidence pointer")
            path_identity(root,ref["ref"])
            if ref["ref"].casefold().startswith(".agents/orchestration/runtime/"):
                ignored_runtime_ref(root,source["identity"]["workflow_id"],ref["ref"])
            if not isinstance(ref["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",ref["sha256"]):
                raise ImpactError("Invalid mapping evidence digest")
            raw=evidence_bytes(root,ref["ref"],ref["sha256"])
            evidence=strict_json(raw,ref["ref"],"impact_symbol_evidence_invalid")
            fields={"contract","producer","source_change_digest","symbol","path","file_sha256","line","line_sha256"}
            if (not isinstance(evidence,dict) or set(evidence)!=fields
                    or evidence["contract"]!="impact-symbol-evidence/v1"
                    or evidence["producer"] not in ("explorer","lsp","index","implementer")
                    or evidence["source_change_digest"]!=canonical_digest(source["identity"])
                    or evidence["symbol"]!=symbol or type(evidence["line"]) is not int
                    or evidence["line"]<1):
                raise ImpactError("Mapping source identity or shape differs")
            path=evidence["path"]
            file=path_identity(root,path)
            if file is None or (path not in actual and not tracked_exact(root,path)):
                raise ImpactError("Mapping file is not a verified repository location")
            raw_file=file.read_bytes()
            lines=raw_file.splitlines()
            if (digest_bytes(raw_file)!=evidence["file_sha256"] or evidence["line"]>len(lines)
                    or digest_bytes(lines[evidence["line"]-1])!=evidence["line_sha256"]):
                raise ImpactError("Mapping file or line evidence is stale")
            # The evidence producer owns symbol semantics. The deterministic
            # reader verifies the exact current location and token witness.
            leaf=re.split(r"[.#:]",symbol)[-1]
            if not leaf or not re.search(r"(?<![\w$])"+re.escape(leaf)+r"(?![\w$])",
                                         lines[evidence["line"]-1].decode("utf-8")):
                raise ImpactError("Mapping line does not witness the claimed symbol")
        except (ImpactError,CheckError,OSError,ValueError,TypeError,KeyError,UnicodeError) as exc:
            gap("UNVERIFIED_SYMBOL_MAPPING",{"symbol":symbol,"reason":str(exc)})
            continue
        consumers.add(path)
        verified_symbols.append(symbol)
        verified_mappings.append({"symbol":symbol,"path":path,"evidence":ref})
    for symbol in by_symbol:
        if symbol not in symbols:
            gap("UNDECLARED_SYMBOL_MAPPING",symbol)
    relationships=values("consumer_relationships")
    for relationship in relationships:
        gap("UNRESOLVED_CONSUMER_RELATIONSHIP",relationship)
    for key in ("unknowns","verification_relevant_gaps"):
        for item in values(key):
            gap("DECLARED_"+key.upper(),item)
    declared_completeness=handoff.get("structural_completeness","unknown")
    prior_effective=None
    if isinstance(declared_completeness,dict):
        prior_effective=declared_completeness.get("effective")
        declared_completeness=declared_completeness.get("declared","unknown")
        if prior_effective is not None and prior_effective not in ("complete","partial","unknown"):
            gap("INVALID_EFFECTIVE_COMPLETENESS",prior_effective)
            prior_effective="unknown"
    if declared_completeness not in ("complete","partial","unknown"):
        gap("INVALID_COMPLETENESS",declared_completeness)
        declared_completeness="unknown"
    effective=("partial" if gaps and declared_completeness=="complete" else declared_completeness)
    if prior_effective in ("partial","unknown"):
        gap("PRIOR_STRUCTURAL_COMPLETENESS",prior_effective)
        rank={"unknown":0,"partial":1,"complete":2}
        effective=min((effective,prior_effective),key=rank.__getitem__)
    return {"changed_paths":sorted(actual),"declared_changed_paths":sorted(declared),
            "verified_consumer_paths":sorted(consumers),"matching_paths":sorted(actual|consumers),
            "legacy_semantic_consumers":semantic,"verified_consumer_symbols":sorted(set(verified_symbols)),
            "symbol_mappings":verified_mappings,
            "source_change":source["identity"] if source else None,
            "source_change_digest":canonical_digest(source["identity"]) if source and source.get("identity") else None,
            "mutation_lineage":source["mutation_lineage"] if source else None,
            "consumer_relationships":relationships,"verification_relevant_gaps":gaps,
            "structural_completeness":{"declared":declared_completeness,"effective":effective},
            "delta_baseline":baseline}
