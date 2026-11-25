"""Shared definition policy; B01 stages v6 without activating delivery."""
CURRENT_DEFINITION_VERSION = 5
DEFAULT_DEFINITION_VERSION = 6
DELIVERY = frozenset({"wf_feature_development", "wf_bug_resolving", "wf_quick_update"})
TERMINAL = frozenset({"COMPLETED", "DEFERRED", "CANCELLED"})
DEFAULT_MODE = "knowledge-v2"
DEFAULT_ADOPTION = "workflow-definition:6/default-knowledge-v2"


def definition_error(state, terminal, *, current=CURRENT_DEFINITION_VERSION):
    version = state.get("workflow_definition_version")
    if not terminal and (type(version) is not int or version != current):
        return (f"$.workflow_definition_version: nonterminal record has {version!r}, current definition is "
                f"{current}; resume is blocked until the record is explicitly migrated "
                "(contracts/RUNTIME_CONTRACT.md, Definition-version resume and migration)")
    return None


def requires_default(state):
    return (state.get("workflow_definition_version") == DEFAULT_DEFINITION_VERSION
            and state.get("workflow_name") in DELIVERY)
