"""Independent S infrastructure signature verification; no execution authority."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

from check_knowledge_targets import CheckError
from knowledge_core import pointer
from workflow_definition import s_profile


def reject(message):
    raise CheckError("core_infrastructure_evidence_invalid", message)


def verify_signature(key, envelope):
    script = Path(__file__).with_name("knowledge_recovery_signature.mjs")
    try:
        result = subprocess.run(["node", str(script)], input=json.dumps({"key": key, "envelope": envelope}),
                                capture_output=True, text=True, encoding="utf-8", timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        reject("External signature verifier unavailable: " + str(exc))
    if result.returncode:
        reject("Infrastructure signature rejected: " + result.stderr[:300])
    return json.loads(result.stdout)


def authority(root, workflow, k, *, historical=False):
    """Only a workflow pin, never a key supplied with the failure, selects the verifier."""
    if not s_profile(k) or not k.get("infrastructure_authority"):
        reject("No independent S infrastructure key was provisioned")
    value = pointer(root, workflow, k["infrastructure_authority"], historical=historical)
    if (not isinstance(value, dict) or set(value) != {"contract", "workflow_id", "public_key"}
            or value["contract"] != "knowledge-core-infrastructure-authority/v1"
            or value["workflow_id"] != workflow or not isinstance(value["public_key"], str)):
        reject("Invalid pinned infrastructure key")
    return value
