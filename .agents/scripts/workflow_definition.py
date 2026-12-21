"""Shared workflow version, canonical state-model reading and lifecycle routing."""
import re


def state_model_name(text):
    match = re.search(r"`name:\s*([^`\s]+)`", text)
    return match.group(1) if match else None


def state_model_states(text):
    """Read the authoritative States table, not examples elsewhere in the model.

    None means missing table section; an empty dict means no recognized rows.
    Keep existing (agent, approval, terminal) tuple shape.
    """
    table = re.search(r"## States\n\n([\s\S]*?)\n\n### `", text)
    if table is None:
        return None
    return {state: (agent, approval == "yes", terminal == "yes")
            for state, agent, approval, terminal in re.findall(
                r"^\| `([^`\n]+)` \| `([^`\n]+)` \| (yes|—) \| (yes|—) \|$",
                table.group(1), re.MULTILINE)}


def state_model_edges(text):
    """Read exact ordered transition rows; preserve duplicates for refusal."""
    table = re.search(
        r"## Transitions[\s\S]*?"
        r"\| From \| Event \| Guard \| To \|\n"
        r"\|[-| ]+\|\n"
        r"([\s\S]*?)(?=\n## Runtime state template)", text)
    if table is None:
        return None
    return re.findall(
        r"^\| `([^`\n]+)` \| `([^`\n]+)` \| `([^`\n]+)` \| `([^`\n]+)` \|$",
        table.group(1), re.MULTILINE)


def state_model_template_text(text):
    match = re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text)
    return match.group(1) if match else None


CURRENT_DEFINITION_VERSION = 6
DEFAULT_DEFINITION_VERSION = 6
DELIVERY = frozenset({"wf_feature_development", "wf_bug_resolving", "wf_quick_update"})
TERMINAL = frozenset({"COMPLETED", "DEFERRED", "CANCELLED"})
DEFAULT_MODE = "knowledge-v2"
DEFAULT_ADOPTION = "workflow-definition:6/default-knowledge-v2"


def definition_error(state, terminal, *, current=None):
    current = CURRENT_DEFINITION_VERSION if current is None else current
    version = state.get("workflow_definition_version")
    if not terminal and (type(version) is not int or version != current):
        return (f"$.workflow_definition_version: nonterminal record has {version!r}, current definition is "
                f"{current}; resume is blocked until the record is explicitly migrated "
                "(contracts/RUNTIME_CONTRACT.md, Definition-version resume and migration)")
    return None


def requires_default(state):
    return (state.get("workflow_definition_version") == DEFAULT_DEFINITION_VERSION
            and state.get("workflow_name") in DELIVERY)


def default_live_enabled():
    """The definition switch is the only release selector; no per-run bypass."""
    return CURRENT_DEFINITION_VERSION == DEFAULT_DEFINITION_VERSION


def default_history_required():
    """Retain the activated v6 history requirements on later definitions.

    Only the preactivation v5 development projection reads staged v6 fixtures
    without the final mandatory ordinary-plan provenance shape.
    """
    return CURRENT_DEFINITION_VERSION >= DEFAULT_DEFINITION_VERSION


def plan_check_contract(knowledge):
    reject_retired_knowledge(knowledge)
    return "knowledge-plan-check/v2"


def knowledge_markers(state):
    metadata = state.get("metadata")
    additional = metadata.get("additional_context") if isinstance(metadata, dict) else None
    notes = additional.get("notes") if isinstance(additional, dict) else None
    return [n for n in notes if isinstance(n,str) and n.startswith("project_knowledge=")] if isinstance(notes,list) else []


def lifecycle_kind(state, *, bootstrap=False):
    """Classify structured ownership; never infer adoption from policy/config."""
    execution = state.get("execution", {})
    if not isinstance(execution,dict):
        raise ValueError("Execution must be an object")
    present = "project_knowledge" in execution
    k = execution.get("project_knowledge")
    notes = knowledge_markers(state)
    version = state.get("workflow_definition_version")
    if requires_default(state):
        if notes:
            raise ValueError("Default v6 cannot carry a legacy knowledge enrollment marker")
        if not present and bootstrap:
            return "core"
        if not isinstance(k,dict) or k.get("mode") != DEFAULT_MODE or k.get("adoption_ref") != DEFAULT_ADOPTION:
            raise ValueError("Missing or incompatible default enrollment")
        if "native_guard" in k or "native_adoption_ref" in k:
            raise ValueError("Retired native pilot enrollment has no reader")
        reject_retired_knowledge(k)
        return "core"
    if version == DEFAULT_DEFINITION_VERSION:
        if present or notes:
            raise ValueError("Excluded v6 workflow cannot carry knowledge enrollment")
        return "excluded"
    # Pre-v6 envelopes keep their `legacy` classification; the retired pilot has no reader.
    if present or notes:
        raise ValueError("Retired knowledge pilot enrollment has no reader")
    return "legacy"


def core_phase(phase):
    return phase in ("bootstrap","bootstrap-publish","scope-plan","transition-publish","ordinary-publish") or phase.startswith(("activation-","core-"))


def phase_kind(state, phase):
    """Select one adapter path; explicit staged APIs do not authorize resume."""
    bootstrap = phase in ("bootstrap","bootstrap-publish","core-recover-lock")
    kind = lifecycle_kind(state,bootstrap=bootstrap)
    terminal = state.get("current_state") in TERMINAL
    if core_phase(phase):
        if kind != "core":
            raise ValueError("Core phase requires default v6 delivery; legacy ownership is separate")
        if terminal and phase not in ("core-history","core-recover-lock","activation-publish"):
            raise ValueError("Historical state is read-only")
        return kind
    if kind == "core":
        if phase != "verify":
            raise ValueError("Default v6 requires core phases; legacy checkpoint cannot authorize delivery")
        if not terminal and not default_live_enabled():
            raise ValueError("Default v6 execution is staged; activation requires later batches")
        return kind
    issue = definition_error(state,terminal)
    if issue:
        raise ValueError(issue)
    raise ValueError("Retired pre-v6 workflow has no phase reader")


# Profile-only evidence written by the retired S/Harness/planning-control readers.
RETIRED_KNOWLEDGE_FIELDS = (
    "retry_policy", "retry_policy_ref", "retry_extensions", "correction_head", "deferred_obligations",
    "correction_lineage", "correction_boundary", "correction_claim", "tester_open", "tester_abandonments",
    "infrastructure_authority", "worktree_identity", "plan_control_window", "plan_control_registration",
    "plan_control_history", "plan_control_snapshots", "plan_control_recoveries")


def reject_retired_knowledge(knowledge):
    """Only unprofiled delivery v6 has a reader; retired records fail closed, never migrate."""
    if "contract_profile" in knowledge:
        raise ValueError("Retired core contract profile has no reader; only unprofiled delivery v6 is supported")
    retired = sorted(key for key in RETIRED_KNOWLEDGE_FIELDS if key in knowledge)
    if retired:
        raise ValueError("Retired profile-only knowledge evidence has no reader: " + ", ".join(retired))
