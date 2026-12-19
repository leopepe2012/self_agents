"""Shared workflow version, canonical state-model reading and lifecycle routing."""
import re
from typing import NamedTuple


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


# Reader-first release switch; applies ONLY to fresh initialization.
HARNESS_CONTRACT_PROFILE = "knowledge-core/harness-v1"
HARNESS_ENROLLMENT_ENABLED = False
S_CONTRACT_PROFILE = "knowledge-core/flex-v2"
S_PROFILE_WRITER_ENABLED = False  # Shipped hold when no worktree control is present.
S_ROLLOUT_REF = ".agents/orchestration/runtime/.s-rollout.local"
S_ONLY_FIELDS = ("correction_head", "deferred_obligations")


def s_profile(knowledge):
    return core_contract_profile(knowledge) == S_CONTRACT_PROFILE


def harness_profile(knowledge):
    return core_contract_profile(knowledge) == HARNESS_CONTRACT_PROFILE


def _evidence_pointer(value):
    return (isinstance(value, dict) and set(value) == {"ref", "sha256"}
            and isinstance(value["ref"], str) and value["ref"].strip()
            and isinstance(value["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", value["sha256"]))


def core_contract_profile(knowledge):
    value = knowledge.get("contract_profile")
    # Omission selects default. No explicit value, including null, may fall back.
    if "contract_profile" in knowledge and value not in (HARNESS_CONTRACT_PROFILE, S_CONTRACT_PROFILE):
        raise ValueError("Unsupported explicit core contract profile; compatible reader required")
    planning_fields=("plan_control_window","plan_control_registration","plan_control_history","plan_control_snapshots","plan_control_recoveries")
    if any(key in knowledge for key in planning_fields):
        raise ValueError("Unsupported planning control evidence")
    if value != S_CONTRACT_PROFILE:
        if any(key in knowledge for key in ("tester_open", "tester_abandonments")):
            raise ValueError("Tester retirement evidence requires explicit S profile")
        if any(key in knowledge for key in S_ONLY_FIELDS):
            raise ValueError("Correction head and deferred obligations require explicit S profile")
        if any(key in knowledge for key in ("retry_policy", "retry_policy_ref", "retry_extensions")):
            raise ValueError("Retry accounting requires explicit S profile")
    else:
        if any(key in knowledge for key in ("worktree_identity", "native_guard", "native_adoption_ref")):
            raise ValueError("S profile cannot mix with Harness or native ownership")
        # The bare identity is readable for inspection; pinned evidence is checked
        # by the retry-policy and lineage readers, never inferred from absence.
        if "retry_policy" in knowledge and not isinstance(knowledge["retry_policy"], dict):
            raise ValueError("S profile requires an object retry policy pin")
        if "retry_policy_ref" in knowledge and not _evidence_pointer(knowledge["retry_policy_ref"]):
            raise ValueError("Retry policy reference must be an evidence pointer")
        extensions = knowledge.get("retry_extensions", [])
        if not isinstance(extensions, list) or not all(_evidence_pointer(ref) for ref in extensions):
            raise ValueError("Retry extensions must be evidence pointers")
        if "correction_head" in knowledge and not _evidence_pointer(knowledge["correction_head"]):
            raise ValueError("Correction head must be an evidence pointer")
        if "deferred_obligations" in knowledge:
            rows = knowledge["deferred_obligations"]
            if "correction_head" not in knowledge or not isinstance(rows, list):
                raise ValueError("Deferred obligations require a correction head and list projection")
            if any(not isinstance(row, dict) or not _evidence_pointer(row.get("boundary"))
                   or not _evidence_pointer(row.get("proof")) for row in rows):
                raise ValueError("Deferred obligations require boundary and proof pointers")
    return value


def plan_check_contract(knowledge):
    core_contract_profile(knowledge)
    return "knowledge-plan-check/v2"


def profile_history_required(knowledge):
    core_contract_profile(knowledge)
    return default_history_required()


class SRollout(NamedTuple):
    writer_enabled: bool
    mode: str
    sha256: str | None


def s_rollout(root=None):
    """Only absence selects the shipped baseline. Never infer a root from cwd."""
    from check_knowledge_targets import (
        digest_bytes, git, optional_regular_path, require_git_root, strict_json, tracked_exact,
    )
    path = optional_regular_path(root, S_ROLLOUT_REF) if root is not None else None
    if path is None:
        return SRollout(S_PROFILE_WRITER_ENABLED, "opt_in", None)
    require_git_root(root)
    if tracked_exact(root, S_ROLLOUT_REF) or git(
            root, "check-ignore", "-q", "--", S_ROLLOUT_REF, allowed=(0, 1)).returncode:
        raise ValueError("Local S rollout must be ignored and untracked")
    if path.stat().st_nlink != 1:
        raise ValueError("Local S rollout requires a single-link file")
    with path.open("rb") as handle:
        raw = handle.read(1025)
    if len(raw) > 1024:
        raise ValueError("Local S rollout exceeds 1 KiB")
    value = strict_json(raw, S_ROLLOUT_REF, "s_rollout_invalid")
    if (not isinstance(value, dict) or set(value) != {"writer_enabled", "mode"}
            or type(value["writer_enabled"]) is not bool
            or value["mode"] not in ("opt_in", "default", "closed")
            or not value["writer_enabled"] and value["mode"] != "opt_in"):
        raise ValueError("Invalid local S rollout mode or writer permission")
    return SRollout(value["writer_enabled"], value["mode"], digest_bytes(raw))


def require_profile_writer(knowledge, *, root=None):
    if s_profile(knowledge):
        # Closing fresh enrollment must leave pinned S work operable.
        if not s_rollout(root).writer_enabled:
            raise ValueError("S correction writer remains staged; historical read only")
        if not default_live_enabled():
            raise ValueError("Pinned S profile requires a compatible active v6 writer; historical read only")


def s_fresh_eligible(rollout=None):
    rollout = rollout or s_rollout()
    return (rollout.writer_enabled and rollout.mode != "closed"
            and default_live_enabled() and not HARNESS_ENROLLMENT_ENABLED)


def fresh_core_profile(rollout=None):
    """Implicit selection must never downgrade an incompatible default."""
    rollout = rollout or s_rollout()
    if rollout.writer_enabled and HARNESS_ENROLLMENT_ENABLED:
        raise ValueError("S writer configuration cannot mix with other writer switches")
    if rollout.mode == "default":
        if not s_fresh_eligible(rollout):
            raise ValueError("Default S enrollment requires an active v6 writer")
        return S_CONTRACT_PROFILE
    if HARNESS_ENROLLMENT_ENABLED and default_live_enabled():
        return HARNESS_CONTRACT_PROFILE
    return None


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
            if "contract_profile" in k:
                core_contract_profile(k)
                raise ValueError("Core contract profile cannot enroll a native workflow")
            return "native"
        core_contract_profile(k)
        return "core"
    if version == DEFAULT_DEFINITION_VERSION:
        if present or notes:
            raise ValueError("Excluded v6 workflow cannot carry knowledge enrollment")
        return "excluded"
    if not present:
        if notes:
            raise ValueError("Pilot marker exists without project_knowledge state")
        return "legacy"
    if (not isinstance(k,dict) or k.get("mode") != "knowledge-v2-pilot"
            or state.get("workflow_name") not in DELIVERY or "native_adoption_ref" in k
            or "contract_profile" in k or k.get("adoption_ref") == DEFAULT_ADOPTION):
        raise ValueError("Invalid pilot enrollment or workflow")
    return "pilot"


def core_phase(phase):
    return phase in ("bootstrap","bootstrap-publish","scope-plan","transition-publish","ordinary-publish") or phase.startswith(("activation-","core-"))


def phase_kind(state, phase, *, root=None):
    """Select one adapter path; explicit staged APIs do not authorize resume."""
    bootstrap = phase in ("bootstrap","bootstrap-publish","core-recover-lock")
    kind = lifecycle_kind(state,bootstrap=bootstrap)
    terminal = state.get("current_state") in TERMINAL
    if core_phase(phase):
        if kind != "core":
            raise ValueError("Core phase requires default v6 delivery; native and legacy ownership are separate")
        if not terminal:
            require_profile_writer(state.get("execution",{}).get("project_knowledge",{}), root=root)
        if terminal and phase not in ("core-history","core-recover-lock","core-recover-binding","activation-publish"):
            raise ValueError("Historical state is read-only")
        return kind
    if kind == "core":
        if phase != "verify":
            raise ValueError("Default v6 requires core phases; legacy checkpoint cannot authorize delivery")
        if not terminal and not default_live_enabled():
            raise ValueError("Default v6 execution is staged; activation requires later batches")
        return kind
    if kind == "native":
        raise ValueError("Native v6 execution remains staged pending activation prerequisites")
    issue = definition_error(state,terminal)
    if issue:
        raise ValueError(issue)
    if terminal and phase != "verify":
        raise ValueError("Historical state is read-only")
    return kind
