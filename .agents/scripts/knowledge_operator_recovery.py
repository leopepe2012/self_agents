"""Read-only operator diagnostics. Mutations require a workflow operation."""
import argparse
import json
from pathlib import Path

from check_knowledge_targets import CheckError, digest_bytes, evidence_bytes, ignored_runtime_ref, strict_json, valid_workflow_id
from knowledge_recovery import recovery_status
from runtime_state_publication import lock_path
from workflow_definition import TERMINAL


def load(root, workflow):
    valid_workflow_id(workflow)
    ref = f".agents/orchestration/runtime/{workflow}.json"
    ignored_runtime_ref(root, workflow, ref)
    raw = evidence_bytes(root, ref)
    state = strict_json(raw, ref, "core_recovery_invalid")
    if state.get("workflow_id") != workflow:
        raise CheckError("core_recovery_invalid", "Workflow differs from canonical state")
    return state, digest_bytes(raw)


def classify(root, state):
    workflow = state["workflow_id"]
    target = root / f".agents/orchestration/runtime/{workflow}.json"
    result = ({"workflow_id": workflow, "status": state["current_state"]}
              if state["current_state"] in TERMINAL else recovery_status(root, state))
    result.update(publication_hold=lock_path(target).exists(), transition_authorized=False)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--workflow-id", required=True)
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        state, revision = load(root, args.workflow_id)
        print(json.dumps({**classify(root, state), "revision": revision}))
        return 0
    except (CheckError, OSError, ValueError) as error:
        print(json.dumps({"error": str(error), "transition_authorized": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
