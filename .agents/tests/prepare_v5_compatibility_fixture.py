"""Prepare an isolated pinned-v5 compatibility fixture, never a runtime option.

Run only in the CI compatibility checkout. The active v6 validation job uses
the untouched candidate. Retain the current Python/JS implementation except
the shared definition constant, and use the exact F03 v5 models/contracts for
legacy live fixtures whose expected topology/instructions are version-specific.
"""
import argparse
import subprocess
from pathlib import Path

PINNED="91c3c81815ee62389ee1b880f8f729561f6a7232"
FILES=[
    ".agents/orchestration/ORCHESTRATOR.md",
    *[".agents/orchestration/"+name+"/state-model.md" for name in (
        "wf_feature_development","wf_bug_resolving","wf_quick_update","wf_code_review")],
    *[".agents/orchestration/contracts/"+name+"_CONTRACT.md" for name in (
        "RUNTIME","PLANNING","DISPATCH","RESULT","TESTING")],
    ".agents/orchestration/contracts/ADVISOR_RECONCILIATION.md",
    *[".agents/agent_instructions/"+role+".md" for role in ("planner","implementer","code_reviewer","req_analyzer","explorer")],
    ".agents/skills/self/project-knowledge/SKILL.md",
]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture-root",required=True,type=Path)
    root=p.parse_args().fixture_root.resolve()
    if root.name!="v5-compatibility-fixture":
        p.error("This helper is restricted to the named disposable compatibility checkout")
    if subprocess.check_output(["git","status","--porcelain"],cwd=root).strip():
        p.error("Expected pristine compatibility fixture checkout")
    definition=root/".agents/scripts/workflow_definition.py"
    raw=definition.read_bytes()
    old=b"CURRENT_DEFINITION_VERSION = 6"
    if raw.count(old)!=1:
        p.error("Expected exact active v6 definition constant")
    data={name:subprocess.check_output(["git","show",PINNED+":"+name],cwd=root) for name in FILES}
    for name,value in data.items():
        (root/name).write_bytes(value)
    definition.write_bytes(raw.replace(old,b"CURRENT_DEFINITION_VERSION = 5"))
    print("Pinned-v5 fixture prepared with F03 contract/model bytes and current implementation; not active v6 certification.")

if __name__=="__main__":
    main()
