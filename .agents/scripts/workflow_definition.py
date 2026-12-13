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


# Reader-first release switch; applies ONLY to fresh initialization.
B1_CONTRACT_PROFILE = "knowledge-core/b1-v1"
B1_PROFILE_WRITER_ENABLED = False
B2_CONTRACT_PROFILE = "knowledge-core/b2-v1"
B2_PROFILE_WRITER_ENABLED = False  # reader-first; no automatic migration
B3_CONTRACT_PROFILE = "knowledge-core/b3-v1"
B3_PROFILE_WRITER_ENABLED = False  # staged, explicit release/quiescence gate required
B4_CONTRACT_PROFILE = "knowledge-core/b4-v1"
B4_PROFILE_WRITER_ENABLED = False  # H6/H11 staged; no release or migration
HARNESS_CONTRACT_PROFILE = "knowledge-core/harness-v1"
HARNESS_ENROLLMENT_ENABLED = False
FLEX_CONTRACT_PROFILE = "knowledge-core/flex-v1"
S_CONTRACT_PROFILE = "knowledge-core/flex-v2"
S_PROFILE_WRITER_ENABLED = False  # isolated fixtures only; no release or migration
S_ONLY_FIELDS = ("correction_head", "deferred_obligations")


def s_profile(knowledge):
    return core_contract_profile(knowledge) == S_CONTRACT_PROFILE


def flex_profile(knowledge):
    """F tester-open/abandonment and publication-fence capability (F and S).

    The F-only ordinal retry rule keys on `FLEX_CONTRACT_PROFILE` directly.
    """
    return core_contract_profile(knowledge) in (FLEX_CONTRACT_PROFILE, S_CONTRACT_PROFILE)


def harness_profile(knowledge):
    return core_contract_profile(knowledge) == HARNESS_CONTRACT_PROFILE


def b_family_profile(knowledge):
    profile = core_contract_profile(knowledge)
    return profile if profile in (B1_CONTRACT_PROFILE, B2_CONTRACT_PROFILE, B3_CONTRACT_PROFILE, B4_CONTRACT_PROFILE) else None


def b2_profile(knowledge):
    return core_contract_profile(knowledge) in (B2_CONTRACT_PROFILE, B3_CONTRACT_PROFILE, B4_CONTRACT_PROFILE, S_CONTRACT_PROFILE)


def b3_profile(knowledge):
    """Typed retry accounting capability (B3, B4 and S)."""
    return core_contract_profile(knowledge) in (B3_CONTRACT_PROFILE, B4_CONTRACT_PROFILE, S_CONTRACT_PROFILE)


def b4_profile(knowledge):
    return core_contract_profile(knowledge)==B4_CONTRACT_PROFILE


def core_contract_profile(knowledge):
    if knowledge.get("contract_profile") not in (FLEX_CONTRACT_PROFILE, S_CONTRACT_PROFILE) and any(key in knowledge for key in ("tester_open", "tester_abandonments")):
        raise ValueError("Tester retirement evidence requires explicit F profile")
    if knowledge.get("contract_profile") != S_CONTRACT_PROFILE and any(key in knowledge for key in S_ONLY_FIELDS):
        raise ValueError("Correction head and deferred obligations require explicit S profile")
    planning_fields=("plan_control_window","plan_control_registration","plan_control_history","plan_control_snapshots","plan_control_recoveries")
    if knowledge.get("contract_profile")!=B4_CONTRACT_PROFILE and any(key in knowledge for key in planning_fields):
        raise ValueError("H6 planning controls require explicit B4 profile")
    if "contract_profile" not in knowledge:
        if "retry_policy" in knowledge or "retry_policy_ref" in knowledge or "retry_extensions" in knowledge:
            raise ValueError("Retry accounting requires explicit B3 profile")
        return None
    value=knowledge["contract_profile"]
    if value not in (B1_CONTRACT_PROFILE,B2_CONTRACT_PROFILE,B3_CONTRACT_PROFILE,B4_CONTRACT_PROFILE,HARNESS_CONTRACT_PROFILE,FLEX_CONTRACT_PROFILE,S_CONTRACT_PROFILE):
        raise ValueError("Unsupported explicit core contract profile; compatible reader required")
    if value in (FLEX_CONTRACT_PROFILE, S_CONTRACT_PROFILE) and any(key in knowledge for key in ("worktree_identity", "native_guard", "native_adoption_ref")):
        raise ValueError("F profile cannot mix with Harness or native ownership")
    if value not in (B3_CONTRACT_PROFILE,B4_CONTRACT_PROFILE,S_CONTRACT_PROFILE) and ("retry_policy" in knowledge or "retry_policy_ref" in knowledge or "retry_extensions" in knowledge):
        raise ValueError("Retry accounting cannot mix with legacy profiles")
    if value in (B3_CONTRACT_PROFILE,B4_CONTRACT_PROFILE) and not isinstance(knowledge.get("retry_policy"), dict):
        raise ValueError("B3 profile requires pinned retry policy")
    if value == S_CONTRACT_PROFILE:
        # The bare identity is readable for inspection; pinned evidence is checked
        # by the retry-policy and lineage readers, never inferred from absence.
        if "retry_policy" in knowledge and not isinstance(knowledge["retry_policy"], dict):
            raise ValueError("S profile requires an object retry policy pin")
        if "deferred_obligations" in knowledge and (
                "correction_head" not in knowledge or not isinstance(knowledge["deferred_obligations"], list)):
            raise ValueError("Deferred obligations require a correction head and list projection")
        head = knowledge.get("correction_head")
        if "correction_head" in knowledge and not (
                isinstance(head, dict) and set(head) == {"ref", "sha256"}
                and isinstance(head["ref"], str) and head["ref"].strip()
                and isinstance(head["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", head["sha256"])):
            raise ValueError("Correction head must be an evidence pointer")
    return value


def plan_check_contract(knowledge):
    profile=b_family_profile(knowledge)
    if profile==B4_CONTRACT_PROFILE:
        return "knowledge-plan-check/v4"
    return "knowledge-plan-check/v3" if profile else "knowledge-plan-check/v2"


def profile_history_required(knowledge):
    # Preserve the unprofiled staged fixture lane; explicit B1 history is
    # independent of the future-enrollment switch and deployment version.
    return bool(b_family_profile(knowledge)) or default_history_required()


def require_profile_writer(knowledge):
    if s_profile(knowledge):
        if not S_PROFILE_WRITER_ENABLED:
            raise ValueError("S correction writer remains staged; historical read only")
        if not default_live_enabled():
            raise ValueError("Pinned S profile requires a compatible active v6 writer; historical read only")
        return
    if b4_profile(knowledge):
        if not B4_PROFILE_WRITER_ENABLED:
            raise ValueError("B4 planning writer remains staged; historical read only")
    elif b3_profile(knowledge) and not B3_PROFILE_WRITER_ENABLED:
        raise ValueError("B3 retry writer remains staged; historical read only")
    if b_family_profile(knowledge) and not default_live_enabled():
        raise ValueError("Pinned B1 profile requires a compatible active v6 writer; historical read only")


def s_fresh_eligible():
    """Fresh S needs its own switch alone; it never mixes with another writer."""
    return (S_PROFILE_WRITER_ENABLED and default_live_enabled()
            and not any((B1_PROFILE_WRITER_ENABLED, B2_PROFILE_WRITER_ENABLED, B3_PROFILE_WRITER_ENABLED,
                         B4_PROFILE_WRITER_ENABLED, HARNESS_ENROLLMENT_ENABLED)))


def fresh_core_profile():
    """Implicit fresh selection; S is only ever selected by its exact explicit fragment."""
    if S_PROFILE_WRITER_ENABLED and any((B1_PROFILE_WRITER_ENABLED, B2_PROFILE_WRITER_ENABLED, B3_PROFILE_WRITER_ENABLED,
                                         B4_PROFILE_WRITER_ENABLED, HARNESS_ENROLLMENT_ENABLED)):
        raise ValueError("S writer configuration cannot mix with other writer switches")
    if HARNESS_ENROLLMENT_ENABLED:
        if any((B1_PROFILE_WRITER_ENABLED, B2_PROFILE_WRITER_ENABLED,
                B3_PROFILE_WRITER_ENABLED, B4_PROFILE_WRITER_ENABLED)):
            raise ValueError("Harness enrollment configuration cannot mix with B-family writer switches")
        if default_live_enabled():
            return HARNESS_CONTRACT_PROFILE
    if B4_PROFILE_WRITER_ENABLED and default_live_enabled():
        return B4_CONTRACT_PROFILE
    if B3_PROFILE_WRITER_ENABLED and default_live_enabled():
        return B3_CONTRACT_PROFILE
    if B2_PROFILE_WRITER_ENABLED and default_live_enabled():
        return B2_CONTRACT_PROFILE
    return B1_CONTRACT_PROFILE if B1_PROFILE_WRITER_ENABLED and default_live_enabled() else None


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


def phase_kind(state, phase):
    """Select one adapter path; explicit staged APIs do not authorize resume."""
    bootstrap = phase in ("bootstrap","bootstrap-publish","core-recover-lock")
    kind = lifecycle_kind(state,bootstrap=bootstrap)
    terminal = state.get("current_state") in TERMINAL
    if core_phase(phase):
        if kind != "core":
            raise ValueError("Core phase requires default v6 delivery; native and legacy ownership are separate")
        if not terminal:
            require_profile_writer(state.get("execution",{}).get("project_knowledge",{}))
        if terminal and phase not in ("core-history","core-recover-lock","core-recover-binding","core-recover-occupant","activation-publish"):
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
