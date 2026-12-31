#!/usr/bin/env python3
"""Focused regression tests for opt-in planning artifact ID checks."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".agents" / "scripts" / "validate_planning_artifacts.py"
# Match script execution's sibling-module import path for shared validators.
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("validate_planning_artifacts", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def package() -> dict[str, str]:
    return {
        "spec": "# Scope\n**REQ-001**: Keep a stable response.\n",
        "implementation_plan": "# How it works\n| Change | Target / action / intent | Requirement |\n|---|---|---|\n| CHG-001 | modify adapter for stable response | REQ-001 |\n",
        "tasks": "# Work\n- [ ] **TASK-001**: execute CHG-001 for REQ-001; verify VP-001.\n",
        "verification_plan": "# Checks\nverification_plan:\n  cases:\n    - id: VP-001\n      expected_result: stable response\n",
    }


class PlanningArtifactValidationTests(unittest.TestCase):
    def test_new_package_links_are_valid_without_fixed_headings(self) -> None:
        self.assertEqual(module.validate(package()), [])

    def test_preparation_shape_checked_in_new_package_but_not_legacy(self) -> None:
        files = package()
        files["implementation_plan"] += "\n\x60\x60\x60yaml\npreparation_targets: []\nno_preparation_rationale: >-\n  existing surfaces\n\x60\x60\x60\n"
        errors=module.validate(files)
        self.assertTrue(any("no_preparation_rationale" in e for e in errors),errors)
        self.assertEqual(module.validate(files,profile="legacy"),[])
        files["implementation_plan"]=files["implementation_plan"].replace(">-\n  existing surfaces","Existing surfaces")
        self.assertEqual(module.validate(files),[])

    def test_quick_yaml_change_map_is_valid(self) -> None:
        files = package()
        files["implementation_plan"] = (
            "quick_execution_brief:\n  objective: maintain response\n"
            "  change_map:\n    - id: CHG-001\n      requirement_refs: [REQ-001]\n"
            "      target: response adapter\n      action: modify\n      intent: preserve response\n"
        )
        self.assertEqual(module.validate(files), [])

    def test_missing_requirement_definition_is_rejected(self) -> None:
        files = package()
        files["tasks"] += "- [ ] TASK-002: extra requirement REQ-002.\n"
        errors = module.validate(files)
        self.assertTrue(any("unresolved REQ-002" in e for e in errors), errors)

    def test_unresolved_change_task_and_verification_references(self) -> None:
        files = package()
        files["tasks"] += "- [ ] Implement CHG-002 and verify VP-003.\n"
        files["implementation_plan"] += "See dependent TASK-004 for the review.\n"
        errors = module.validate(files)
        for token in ("CHG-002", "TASK-004", "VP-003"):
            self.assertTrue(any(f"unresolved {token}" in e for e in errors), errors)

    def test_malformed_and_zero_ids_are_rejected(self) -> None:
        files = package()
        files["spec"] += "REQ-1, REQ-000, REQ-0001 and REQ-XYZ are invalid.\n"
        errors = module.validate(files)
        for token in ("REQ-1", "REQ-000", "REQ-0001", "REQ-XYZ"):
            self.assertTrue(any(f"invalid canonical ID {token}" in e for e in errors), errors)

    def test_optional_decision_reference_must_resolve(self) -> None:
        files = package()
        files["tasks"] += "- [ ] Review DEC-001 with the implementer.\n"
        self.assertTrue(any("unresolved DEC-001" in e for e in module.validate(files)))
        files["implementation_plan"] += "\nDEC-001: preserve the existing client behavior.\n"
        self.assertEqual(module.validate(files), [])

    def test_missing_change_or_task_definition_is_rejected(self) -> None:
        files = package()
        files["implementation_plan"] = "No change IDs here; see REQ-001."
        files["tasks"] = "REQ-001 must be addressed."
        errors = module.validate(files)
        for kind in ("CHG", "TASK"):
            self.assertTrue(any(f"missing {kind}-NNN" in e for e in errors), errors)

    def test_no_verification_cases_require_explicit_rationale(self) -> None:
        files = package()
        files["tasks"] = files["tasks"].replace("VP-001", "build-only check")
        files["verification_plan"] = "verification_plan:\n  cases: []\n  zero_obligation_rationale: No behavior changed; static validation only.\n"
        self.assertEqual(module.validate(files), [])
        files["verification_plan"] = files["verification_plan"].replace(
            "No behavior changed; static validation only.", "null"
        )
        self.assertTrue(any("zero_obligation_rationale" in e for e in module.validate(files)))

    def test_legacy_package_does_not_migrate_historical_ids(self) -> None:
        files = package()
        files["spec"] = "# Scope\nR-BOOT-01 is the existing requirement.\n"
        files["implementation_plan"] = "# Legacy plan\nChange needed for R-BOOT-01.\n"
        files["tasks"] = "- [x] T0 for R-BOOT-01 and VP-001.\n"
        self.assertEqual(module.validate(files, profile="legacy"), [])
        self.assertNotEqual(module.validate(files, profile="new"), [])

    def test_historical_repository_package_remains_accepted(self) -> None:
        # Original approved four-file input, retained byte-for-byte as test data.
        # No dependency on the removed development package or network access.
        historical = Path(__file__).parent / "fixtures" / "legacy_planning" / "implementer-bootstrap"
        files = {name: (historical / path).read_text(encoding="utf-8") for name, path in (
            ("spec", "spec.md"),
            ("implementation_plan", "implementation-plan.md"),
            ("tasks", "tasks.md"),
            ("verification_plan", "verification-plan.md"),
        )}
        self.assertEqual(module.validate(files, profile="legacy"), [])

    def test_w05d_explicit_trace_dispositions_and_mandatory_coverage(self):
        import json
        from copy import deepcopy
        from check_knowledge_targets import CheckError
        from knowledge_plan_trace import projection
        docs={
            "spec":{"requirements":[{"id":"REQ-001","disposition":"change_required"},
                                    {"id":"REQ-002","disposition":"regression_only"}]},
            "implementation_plan":{"change_map":[{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":["src/a.py"]}]},
            "tasks":{"tasks":[
                {"id":"TASK-001","state":"IMPLEMENTATION","role":"implementer","paths":["src/a.py"],
                 "change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
                {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":["tests/a.py"],
                 "change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001"]},
                {"id":"TASK-003","state":"TESTING","role":"tester","paths":["tests/a.py"],
                 "change_refs":[],"verification_refs":["VP-001"],"pre_obligation_refs":[]}]},
            "verification_plan":{"verification_plan":{"cases":[
                {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001","REQ-002"]}],
                "verification_mapping":[{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","VP-001"],
                                         "expected_result":"fixture"}]}}}
        def encode(value):
            return {slot:("\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,**doc})+"\n\x60\x60\x60\n").encode()
                    for slot,doc in value.items()}
        for disposition in ("regression_only","unchanged","verification_only"):
            valid=deepcopy(docs)
            valid["spec"]["requirements"][1]["disposition"]=disposition
            encoded=encode(valid)
            graph=projection(encoded)
            self.assertEqual(graph["requirements"]["REQ-002"],disposition)
            self.assertEqual(module.validate({slot:raw.decode() for slot,raw in encoded.items()}),[])
        self.assertIsNone(projection({slot:text.encode() for slot,text in package().items()}))
        for label,slot,mutate in (
            ("orphan","spec",lambda d:d["requirements"].append({"id":"REQ-003","disposition":"regression_only"})),
            ("missing change","implementation_plan",lambda d:d["change_map"].clear()),
            ("contradictory mutation","implementation_plan",lambda d:d["change_map"][0]["requirement_refs"].append("REQ-002")),
            ("unknown REQ","implementation_plan",lambda d:d["change_map"][0]["requirement_refs"].append("REQ-999")),
            ("unknown CHG","tasks",lambda d:d["tasks"][0]["change_refs"].append("CHG-999")),
            ("unknown VP","tasks",lambda d:d["tasks"][0]["verification_refs"].append("VP-999")),
            ("optional only","verification_plan",lambda d:d["verification_plan"]["cases"][0].update(mandatory=False)),
            ("unowned case","tasks",lambda d:d["tasks"].pop(2)),
            ("wrong role","tasks",lambda d:d["tasks"][0].update(role="tester")),
            ("wrong phase","tasks",lambda d:d["tasks"][0].update(state="CODE_REVIEW")),
            ("wrong path","tasks",lambda d:d["tasks"][0].update(paths=["src/b.py"])),
            ("duplicate PRE owner","tasks",lambda d:d["tasks"].append({**d["tasks"][1],"id":"TASK-004"})),
            ("unknown PRE","verification_plan",lambda d:d["verification_plan"]["verification_mapping"][0]["requirement_or_case_ids"].append("VP-999")),
            ("duplicate","spec",lambda d:d["requirements"].append(d["requirements"][0])),
        ):
            invalid=deepcopy(docs)
            mutate(invalid[slot])
            with self.subTest(label=label),self.assertRaises(CheckError):
                projection(encode(invalid))
            self.assertTrue(module.validate({slot:raw.decode() for slot,raw in encode(invalid).items()}))
        def delivering(*paths):
            value=deepcopy(docs)
            value["implementation_plan"]["change_map"][0]["paths"]=list(paths)
            value["tasks"]["tasks"][0]["paths"]=list(paths)
            return encode(value)
        # Bracket-free and bracket spellings, so one refusal cannot hide the other.
        for paths in (("src/x/../a.py",),("src/*.py",),("src/a?.py",),(".git/config",),
                      (".agents/orchestration/runtime/a.py",),("src/a.py","SRC/a.py"),
                      ("src/[id]/../x.ts",),("src/[id]/*.ts",),("src/[id]/x?.ts",)):
            with self.subTest(paths=paths),self.assertRaisesRegex(CheckError,"expected distinct exact writable paths"):
                projection(delivering(*paths))
        from knowledge_plan_trace import verify_context,verify_dispatch,verify_tester_selection,verify_preparation_trace
        for route in ("src/app/[id]/page.tsx","src/app/[...slug]/page.tsx","src/app/[[...slug]]/page.tsx"):
            with self.subTest(route=route):
                encoded=delivering(route)
                try:
                    graph=projection(encoded)
                except CheckError as exc:
                    self.fail(f"{route} was refused: {exc}")
                self.assertEqual(graph["changes"]["CHG-001"]["paths"],[route])
                self.assertEqual(graph["tasks"]["TASK-001"]["paths"],[route])
                self.assertEqual(module.validate({slot:raw.decode() for slot,raw in encoded.items()}),[])
                routed={"planning_trace":{"sources":{slot:{"original":{"ref":"plans/"+slot+".md"}} for slot in docs}},
                        "planned_paths":[route,"tests/a.py"],
                        "execution_unit_projection":{"units":[{"unit_id":"TASK-001","change_ids":["CHG-001"],
                                                                 "paths":[route],"required":True}]}}
                verify_context(graph,routed,approval={"approved_scope":[route],
                                                      "approved_verification_scope":["tests/a.py"]})
                verify_dispatch(graph,routed,"IMPLEMENTATION","implementer",[route],unit_id="TASK-001")
        graph=projection(encode(docs))
        sources={slot:{"original":{"ref":"plans/"+slot+".md"}} for slot in docs}
        plan={"planning_trace":{"sources":sources},"planned_paths":["src/a.py","tests/a.py"],
              "execution_unit_projection":{"units":[{"unit_id":"TASK-001","change_ids":["CHG-001"],
                                                       "paths":["src/a.py"],"required":True}]}}
        approval={"approved_scope":["src/a.py"],"approved_verification_scope":["tests/a.py"]}
        verify_context(graph,plan,approval=approval)
        verify_dispatch(graph,plan,"IMPLEMENTATION","implementer",["src/a.py"],unit_id="TASK-001")
        verify_preparation_trace(graph,encode(docs)["implementation_plan"],plan["planned_paths"])
        prep=deepcopy(docs)
        prep["tasks"]["tasks"].append({"id":"TASK-004","state":"PREPARE_CODEBASE","role":"implementer",
                                      "paths":["src/a.py"],"change_refs":["CHG-001"],"verification_refs":[],
                                      "pre_obligation_refs":[]})
        prep_raw=encode(prep)
        prep_raw["implementation_plan"]+=b"\n```yaml\npreparation_targets:\n  - surface_id: fixture\n    path: src/a.py\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-004]\n    obligation_ids: [VP-001]\n```\n"
        prep_graph=projection(prep_raw)
        verify_preparation_trace(prep_graph,prep_raw["implementation_plan"],plan["planned_paths"])
        with self.assertRaises(CheckError):
            verify_preparation_trace(prep_graph,prep_raw["implementation_plan"].replace(b"task_ids: [TASK-004]",b"task_ids: [TASK-001]"),plan["planned_paths"])
        with self.assertRaises(CheckError):
            verify_preparation_trace(prep_graph,encode(prep)["implementation_plan"],plan["planned_paths"])
        for bad in ({"approved_scope":["tests/a.py"],"approved_verification_scope":["src/a.py"]},
                    {"approved_scope":[],"approved_verification_scope":["tests/a.py"]}):
            with self.assertRaises(CheckError):
                verify_context(graph,plan,approval=bad)
        for key,val in (("change_ids",["CHG-999"]),("paths",["tests/a.py"]),("required",False),
                        ("task_ids",["TASK-002"])):
            bad=deepcopy(plan)
            bad["execution_unit_projection"]["units"][0][key]=val
            with self.subTest(key=key),self.assertRaises(CheckError):
                verify_context(graph,bad,approval=approval)
        with self.assertRaises(CheckError):
            verify_dispatch(graph,plan,"TESTING","tester",["src/a.py"])
        with self.assertRaises(CheckError):
            verify_dispatch(graph,plan,"IMPLEMENTATION","implementer",[])
        pre={"verification_plan_ref":"plans/verification_plan.md","obligations":[
            {"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]}
        post={"verification_plan_ref":"plans/verification_plan.md","selected_cases":{"direct":["VP-001"]}}
        verify_tester_selection(graph,"PRE_IMPLEMENT_TESTING",pre,pre["verification_plan_ref"])
        verify_tester_selection(graph,"TESTING",post,post["verification_plan_ref"])
        for phase,value in (("PRE_IMPLEMENT_TESTING",{**pre,"obligations":[]}),
                            ("PRE_IMPLEMENT_TESTING",{**pre,"obligations":[{**pre["obligations"][0],"expected_result":"changed"}]}),
                            ("TESTING",{**post,"selected_cases":{"direct":[]}}),
                            ("TESTING",{**post,"selected_cases":{"direct":["VP-999"]}}),
                            ("TESTING",{**post,"excluded_cases":[{"case_id":"VP-001"}]})):
            with self.subTest(phase=phase,value=value),self.assertRaises(CheckError):
                verify_tester_selection(graph,phase,value,"plans/verification_plan.md")
        incomplete=encode(docs)
        incomplete.pop("tasks")
        with self.assertRaisesRegex(CheckError,"all four"):
            projection(incomplete)

    def test_cli_profiles_are_opt_in(self) -> None:
        files = package()
        with tempfile.TemporaryDirectory() as tmp:
            args = [sys.executable, str(SCRIPT)]
            for name, flag in (("spec", "spec"), ("implementation_plan", "implementation-plan"),
                               ("tasks", "tasks"), ("verification_plan", "verification-plan")):
                path = Path(tmp) / (name + ".md")
                path.write_text(files[name], encoding="utf-8")
                args += ["--" + flag, str(path)]
            run = subprocess.run(args, capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("no semantic readiness assessment", run.stdout)


if __name__ == "__main__":
    unittest.main()
