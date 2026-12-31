"""Spec-first tests for build_test_execution_plan.py (VP-009..VP-011, PRE-O-004).

The builder is invoked only by subprocess against a tempfile workspace; fixtures F1, H1, T1, P1, P2
live in fixtures/testing_efficiency/ and the projection's source sha256 is computed at run time.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".agents/scripts/build_test_execution_plan.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures/testing_efficiency"
ALL_CASES = ["FX-A1", "FX-A2", "FX-I1", "FX-I2", "FX-T1"]
BRACKET_ROUTES = ["src/app/[id]/page.tsx", "src/app/[...slug]/page.tsx", "src/app/[[...slug]]/page.tsx"]
ROUTE_SIBLING = "src/app/i/page.tsx"
TOP_LEVEL_KEYS = {"draft", "source_change_ref", "verification_plan_ref", "testing_source_state",
                  "selected_cases", "decisions", "excluded_cases", "unresolved_cases",
                  "runner_profile_gaps", "snapshot", "builder"}


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "plans").mkdir()
        self.plan_md = self.root / "plans/verification-plan.md"
        self.plan_md.write_text("verification plan fixture\n", encoding="utf-8")
        for source, target in (("h1_handoff.json", "handoff.json"), ("t1_triggers.json", "triggers.json"),
                               ("p1.json", "p1.json"), ("p2.json", "p2.json")):
            shutil.copy2(FIXTURES / source, self.root / target)
        self.cases = json.loads((FIXTURES / "f1_cases.json").read_text(encoding="utf-8"))
        self.write_projection()
        # Real pre-dispatch baseline; fixture input files are not delivery paths.
        subprocess.run(["git","init","-q"],cwd=self.root,check=True)
        subprocess.run(["git","config","user.email","fixture@example.invalid"],cwd=self.root,check=True)
        subprocess.run(["git","config","user.name","Fixture"],cwd=self.root,check=True)
        (self.root/".git/info/exclude").write_text("*\n!src/\n!src/**\n",encoding="utf-8")
        source=self.root/"src/pay/callback.py"
        source.parent.mkdir(parents=True)
        source.write_text("before\n",encoding="utf-8")
        consumer=source.parent/"consumer with spaces.py"
        consumer.write_text("consumer\n",encoding="utf-8")
        subprocess.run(["git","add","-f","src"],cwd=self.root,check=True)
        subprocess.run(["git","commit","-qm","baseline"],cwd=self.root,check=True)
        sys.path.insert(0,str(ROOT/".agents/scripts"))
        from check_knowledge_targets import capture_v2_baseline
        raw=json.dumps(capture_v2_baseline(self.root),sort_keys=True).encode()
        (self.root/"baseline.json").write_bytes(raw)
        self.baseline_sha=hashlib.sha256(raw).hexdigest()
        source.write_text("after\n",encoding="utf-8")

    def write_projection(self, cases=None):
        digest = hashlib.sha256(self.plan_md.read_bytes()).hexdigest()
        projection = {"source": {"path": "plans/verification-plan.md", "sha256": digest},
                      "verification_plan": cases if cases is not None else self.cases}
        (self.root / "projection.json").write_text(json.dumps(projection, indent=2), encoding="utf-8")

    def run_builder(self, *extra, base=True):
        command = [sys.executable, str(SCRIPT), "--root", str(self.root)]
        if base:
            command += ["--plan", "projection.json", "--source-change-ref", "plans/report.md",
                        "--testing-source-state", "IMPLEMENTATION",
                        "--delta-baseline","baseline.json","--delta-baseline-sha256",self.baseline_sha]
        result = subprocess.run(command + list(extra), capture_output=True, text=True,
                                encoding="utf-8", cwd=str(ROOT))
        return result

    def vp009(self, *overrides):
        args = ["--changed-file", "src/pay/callback.py", "--impact-handoff", "handoff.json",
                "--trigger-evaluation", "triggers.json", "--profiles", "p1.json"]
        return self.run_builder(*args, *overrides)

    def parsed(self, result, code=0):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    @contextlib.contextmanager
    def only_delta(self, path):
        """Make ``path`` the whole real Git delta against the fixture baseline."""
        (self.root / "src/pay/callback.py").write_text("before\n", encoding="utf-8")
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("route\n", encoding="utf-8")
        try:
            yield
        finally:
            target.unlink()

    def route_draft(self, changed, pattern, *, policy="impact_based", check=None, **handoff):
        """One case and one profile that both use ``pattern``; ``changed`` is delta, handoff and CLI path."""
        self.write_projection({"cases": [{"id": "FX-R", "selection_policy": policy, "impact_paths": [pattern],
                                          "existing_check": f"{check or changed}::item"}],
                               "verification_mapping": []})
        (self.root / "route-handoff.json").write_text(json.dumps(
            {"changed_files": [changed], "structural_completeness": "complete", **handoff}), encoding="utf-8")
        (self.root / "route-profiles.json").write_text(json.dumps({"version": 1, "profiles": [
            {"id": "route", "runner": "route-runner", "evidence": "scoped", "test_globs": [pattern]},
            {"id": "other", "runner": "other-runner", "evidence": "scoped", "test_globs": ["tests/**"]}]}),
            encoding="utf-8")
        return self.run_builder("--changed-file", changed, "--impact-handoff", "route-handoff.json",
                                "--profiles", "route-profiles.json")

    def assert_each_case_once(self, draft):
        listed = (draft["selected_cases"]["direct"] + draft["selected_cases"]["impacted_regression"]
                  + draft["selected_cases"]["conditional"]
                  + [item["case_id"] for item in draft["excluded_cases"]]
                  + [item["case_id"] for item in draft["unresolved_cases"]])
        self.assertEqual(sorted(listed), sorted(ALL_CASES))

    def drop_impact_paths(self, case_id):
        cases = copy.deepcopy(self.cases)
        for case in cases["cases"]:
            if case["id"] == case_id:
                case.pop("impact_paths")
        self.write_projection(cases)

    def decision(self, draft, case_id):
        return next(item for item in draft["decisions"] if item["case_id"] == case_id)

    def test_approved_markdown_evidence_requirement_projection(self):
        requirement={"artifact_slot":"test_report","binding":"current_cycle","case_id":"FX-A1"}
        declaration={"evidence_requirements":[{"phase":"TESTING","evidence_requirement":requirement}]}
        self.plan_md.write_text("# Verification\n```json\n"+json.dumps(declaration)+"\n```\n",encoding="utf-8")
        self.write_projection()
        draft=self.parsed(self.vp009())
        self.assertEqual(self.decision(draft,"FX-A1")["evidence_requirement"],requirement)
        cases=copy.deepcopy(self.cases)
        cases["cases"][0]["evidence_requirement"]={"artifact_slot":"verification_plan","binding":"approved_revision"}
        self.write_projection(cases)
        self.parsed(self.vp009(),1)

    def test_w05d_mandatory_approved_cases_cannot_be_excluded(self):
        # Source-owned mandatory case and optional regression have the same
        # nonmatching impact rule. Only the optional case can be excluded.
        plan={"cases":[
            {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001"],
             "selection_policy":"impact_based","impact_paths":["never/**"]},
            {"id":"VP-002","mandatory":False,"requirement_refs":["REQ-001"],
             "selection_policy":"impact_based","impact_paths":["never/**"]},
            {"id":"VP-003","mandatory":True,"requirement_refs":["REQ-001"],
             "selection_policy":"trigger_based","triggers":["unreported"]}],
             "verification_mapping":[]}
        declaration={"planning_trace_version":1,"verification_plan":plan}
        self.plan_md.write_text("\x60\x60\x60json\n"+json.dumps(declaration)+"\n\x60\x60\x60\n",encoding="utf-8")
        self.write_projection(plan)
        draft=self.parsed(self.vp009())
        self.assertEqual(draft["selected_cases"]["direct"],["VP-001","VP-003"])
        self.assertEqual([row["case_id"] for row in draft["excluded_cases"]],["VP-002"])
        self.assertTrue(draft["draft"])
        for kind in ("missing","changed","invented"):
            bad=copy.deepcopy(plan)
            if kind=="missing":
                bad["cases"].pop(0)
            elif kind=="changed":
                bad["cases"][0]["mandatory"]=False
            else:
                bad["cases"].append({**bad["cases"][0],"id":"VP-999"})
            self.write_projection(bad)
            self.parsed(self.vp009(),1)

    def test_unknown_current_mutation_cannot_use_caller_delta_or_exclude(self):
        from impact_handoff_normalization import normalize,ImpactError
        source={"identity":None,"baseline":None,"changed_paths":None,"mutation_lineage":[],
                "source_gap":"TEST_REMEDIATION_NOT_YET_SETTLED"}
        result=normalize(self.root,{"structural_completeness":"complete","changed_files":["src/pay/callback.py"]},[],source=source)
        self.assertEqual(result["changed_paths"],[])
        self.assertEqual(result["structural_completeness"]["effective"],"partial")
        self.assertIsNone(result["source_change_digest"])
        self.assertIn("TEST_REMEDIATION_NOT_YET_SETTLED",[g["code"] for g in result["verification_relevant_gaps"]])
        with self.assertRaises(ImpactError):
            normalize(self.root,{},[],source=source,baseline_ref="baseline.json",baseline_sha256=self.baseline_sha)

    def test_vp009_deterministic_draft_selects_and_excludes(self):
        first, second = self.vp009(), self.vp009()
        draft = self.parsed(first)
        self.parsed(second)
        self.assertEqual(first.stdout, second.stdout)
        self.assertTrue(first.stdout.endswith("\n"))
        self.assertEqual(first.stdout, json.dumps(draft, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        self.assertEqual(set(draft), TOP_LEVEL_KEYS)
        self.assertIs(draft["draft"], True)
        self.assertEqual(draft["selected_cases"],
                         {"direct": ["FX-A1", "FX-A2"], "impacted_regression": ["FX-I1"], "conditional": []})
        self.assertEqual([item["case_id"] for item in draft["excluded_cases"]], ["FX-I2", "FX-T1"])
        for item in draft["excluded_cases"]:
            self.assertTrue(item["reason"])
        self.assertEqual(draft["unresolved_cases"], [])
        self.assertEqual(draft["runner_profile_gaps"], [])
        self.assert_each_case_once(draft)
        self.assertEqual([item["case_id"] for item in draft["decisions"]], ["FX-A1", "FX-A2", "FX-I1"])
        for item in draft["decisions"]:
            self.assertEqual(item["selection_source"], "deterministic")
            self.assertEqual((item["runner_profile"], item["runner"]), ("py", "unittest"))
            self.assertTrue(item["reason"])
            self.assertIsNone(item["assessment_ref"])
            self.assertEqual(item["mode"], "execute")
        self.assertEqual(draft["verification_plan_ref"], "plans/verification-plan.md")
        self.assertEqual(draft["source_change_ref"], "plans/report.md")
        self.assertEqual(draft["testing_source_state"], "IMPLEMENTATION")
        plan_digest = hashlib.sha256(self.plan_md.read_bytes()).hexdigest()
        self.assertEqual(draft["snapshot"], {"files": [
            {"path":"plans/verification-plan.md","sha256":plan_digest},
            {"path":"src/pay/callback.py","sha256":hashlib.sha256((self.root/"src/pay/callback.py").read_bytes()).hexdigest()}]})
        self.assertEqual(draft["builder"]["inputs"]["changed_paths"], ["src/pay/callback.py"])
        self.assertRegex(draft["builder"]["inputs"]["plan_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(draft["builder"]["inputs"]["profiles_sha256"], r"^[0-9a-f]{64}$")

    def test_b4_delta_and_consumer_frontier_are_distinct(self):
        handoff=json.loads((self.root/"handoff.json").read_text())
        handoff["verified_consumer_paths"]=["src/pay/consumer with spaces.py"]
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        draft=self.parsed(self.vp009())
        impact=draft["builder"]["inputs"]["impact"]
        self.assertEqual(impact["changed_paths"],["src/pay/callback.py"])
        self.assertEqual(impact["verified_consumer_paths"],["src/pay/consumer with spaces.py"])
        self.assertEqual(len(impact["matching_paths"]),2)
        (self.root/"src/pay/callback.py").unlink()
        self.assertEqual(self.parsed(self.vp009())["builder"]["inputs"]["changed_paths"],["src/pay/callback.py"])
        handoff["changed_files"]=["src/pay/consumer with spaces.py"]
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        self.parsed(self.vp009(),2)

    def test_b4_unresolved_symbols_and_unsafe_paths(self):
        handoff=json.loads((self.root/"handoff.json").read_text())
        handoff["verified_consumer_symbols"]=["OrderService.run"]
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        draft=self.parsed(self.vp009())
        self.assertEqual(draft["builder"]["inputs"]["impact"]["structural_completeness"]["effective"],"partial")
        self.assertIn("FX-I2",[x["case_id"] for x in draft["unresolved_cases"]])
        self.assertEqual(draft["selected_cases"]["direct"],["FX-A1","FX-A2"])
        handoff["verified_consumer_paths"]=["../escape.py"]
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        self.parsed(self.vp009(),2)

    def test_vp016_exact_impact_paths(self):
        handoff = json.loads((self.root / "handoff.json").read_text())
        path = "src/pay/callback.py"
        for value in (path + "\r", path + ":12", "../escape.py"):
            with self.subTest(path=value):
                handoff["changed_files"] = [value]
                (self.root / "handoff.json").write_text(json.dumps(handoff))
                result = self.vp009()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                if value.endswith("\r"):
                    self.assertIn("impact_handoff.changed_files[0]", result.stderr + result.stdout)
                    self.assertIn("U+000D", result.stderr + result.stdout)
        result = self.run_builder("--changed-file", path + "\r")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("--changed-file[0]", result.stderr + result.stdout)
        self.assertIn("U+000D", result.stderr + result.stdout)
        handoff["changed_files"] = [path]
        (self.root / "handoff.json").write_text(json.dumps(handoff))
        self.assertEqual(self.parsed(self.vp009())["builder"]["inputs"]["changed_paths"], [path])

        # Brackets never relax the exact-path refusals; the same spellings without brackets are the control.
        for directory in ("src/[id]", "src/id"):
            for value in (f"{directory}/../x.ts", f"{directory}/*.ts", f"{directory}/x?.ts"):
                handoff["changed_files"] = [value]
                (self.root / "handoff.json").write_text(json.dumps(handoff))
                for origin, args in (("handoff", ("--impact-handoff", "handoff.json")),
                                     ("cli", ("--changed-file", value))):
                    with self.subTest(refused=value, origin=origin):
                        result = self.run_builder(*args)
                        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                        self.assertIn("unsafe", result.stdout.lower())

        # Identity of a not yet created route, outside the delta: a gap, not a refusal.
        handoff["changed_files"] = [path]
        for route in BRACKET_ROUTES:
            with self.subTest(absent=route):
                (self.root / "handoff.json").write_text(
                    json.dumps({**handoff, "verified_consumer_paths": [route]}))
                impact = self.parsed(self.vp009())["builder"]["inputs"]["impact"]
                self.assertIn({"code": "UNVERIFIED_CONSUMER_PATH", "value": route},
                              impact["verification_relevant_gaps"])

        for pattern, changed in (*((route, route) for route in BRACKET_ROUTES),
                                 ("src/app/[id]/*", "src/app/[id]/page.tsx"),
                                 ("src/app/[id]/*", "src/app/[id]/nested/a.tsx"),
                                 ("src/app/[id]/page?.tsx", "src/app/[id]/page1.tsx")):
            with self.subTest(pattern=pattern, changed=changed), self.only_delta(changed):
                draft = self.parsed(self.route_draft(changed, pattern))
                self.assertEqual(draft["builder"]["inputs"]["changed_paths"], [changed])
                self.assertEqual(draft["selected_cases"]["impacted_regression"], ["FX-R"])
                self.assertEqual(draft["runner_profile_gaps"], [])
                self.assertEqual(self.decision(draft, "FX-R")["runner_profile"], "route")

    def test_b4_legacy_without_baseline_cannot_exclude(self):
        result=self.run_builder("--plan","projection.json","--source-change-ref","plans/report.md",
            "--testing-source-state","IMPLEMENTATION","--impact-handoff","handoff.json",base=False)
        draft=self.parsed(result)
        self.assertEqual(draft["builder"]["inputs"]["changed_paths"],[])
        self.assertIn("FX-I2",[x["case_id"] for x in draft["unresolved_cases"]])

    def test_snapshot_refuses_linked_file(self):
        from build_test_execution_plan import snapshot_files,BuilderError
        import tempfile
        with tempfile.TemporaryDirectory() as outside:
            external=Path(outside)/"external.txt"
            external.write_text("not a workspace input",encoding="utf-8")
            target=self.root/"src/pay/linked.txt"
            try:
                target.symlink_to(external)
            except (OSError,NotImplementedError):
                self.skipTest("Symlink unavailable on this host")
            with self.assertRaisesRegex(BuilderError,"Unsafe or missing draft snapshot"):
                snapshot_files(self.root,"plans/verification-plan.md",["src/pay/linked.txt"])

    def test_b4_explicit_empty_delta_and_prior_completeness(self):
        handoff=json.loads((self.root/"handoff.json").read_text())
        handoff["changed_files"]=[]
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        self.parsed(self.vp009(),2)
        handoff.pop("changed_files")
        handoff["structural_completeness"]={"declared":"complete","effective":"unknown"}
        (self.root/"handoff.json").write_text(json.dumps(handoff))
        draft=self.parsed(self.vp009())
        self.assertEqual(draft["builder"]["inputs"]["impact"]["structural_completeness"]["effective"],"unknown")
        self.assertIn("FX-I2",[x["case_id"] for x in draft["unresolved_cases"]])
        self.assertEqual(draft["selected_cases"]["direct"],["FX-A1","FX-A2"])

    def test_b4_malformed_impact_and_trigger_fields_never_exclude(self):
        cases=copy.deepcopy(self.cases)
        for case in cases["cases"]:
            if case["id"]=="FX-I2":
                case["impact_paths"]=["src/ledger/**",42]
            if case["id"]=="FX-T1":
                case["triggers"]=["schema_changed",False]
        self.write_projection(cases)
        draft=self.parsed(self.vp009())
        self.assertEqual({x["case_id"] for x in draft["unresolved_cases"]},{"FX-I2","FX-T1"})
        self.assertEqual(draft["selected_cases"]["direct"],["FX-A1","FX-A2"])
        self.assertIn("FX-I1",draft["selected_cases"]["impacted_regression"])

    def test_b4_source_bound_symbol_mapping_freshness(self):
        from impact_handoff_normalization import normalize
        from check_knowledge_targets import canonical_digest
        file=self.root/"src/pay/consumer with spaces.py"
        source={"identity":{"workflow_id":"fixture","dispatch_id":"impl-1"},
                "baseline":{"ref":"baseline.json","sha256":self.baseline_sha},
                "changed_paths":["src/pay/callback.py"],"mutation_lineage":[]}
        evidence={"contract":"impact-symbol-evidence/v1","producer":"explorer",
            "source_change_digest":canonical_digest(source["identity"]),"symbol":"Example.consumer",
            "path":"src/pay/consumer with spaces.py","file_sha256":hashlib.sha256(file.read_bytes()).hexdigest(),
            "line":1,"line_sha256":hashlib.sha256(b"consumer").hexdigest()}
        raw=json.dumps(evidence).encode()
        (self.root/"mapping.json").write_bytes(raw)
        handoff={"structural_completeness":"complete","changed_files":["src/pay/callback.py"],
                 "verified_consumer_symbols":["Example.consumer"],
                 "symbol_mappings":[{"symbol":"Example.consumer","evidence":{
                     "ref":"mapping.json","sha256":hashlib.sha256(raw).hexdigest()}}]}
        view=normalize(self.root,handoff,[],source=source)
        self.assertEqual(view["verified_consumer_symbols"],["Example.consumer"])
        self.assertEqual(view["verified_consumer_paths"],["src/pay/consumer with spaces.py"])
        self.assertEqual(view["changed_paths"],["src/pay/callback.py"])
        foreign={**source,"identity":{"workflow_id":"fixture","dispatch_id":"impl-2"}}
        view=normalize(self.root,handoff,[],source=foreign)
        self.assertEqual(view["verified_consumer_symbols"],[])
        self.assertEqual(view["structural_completeness"]["effective"],"partial")
        evidence["line_sha256"]="0"*64
        raw=json.dumps(evidence).encode()
        (self.root/"mapping.json").write_bytes(raw)
        handoff["symbol_mappings"][0]["evidence"]["sha256"]=hashlib.sha256(raw).hexdigest()
        view=normalize(self.root,handoff,[],source=source)
        self.assertEqual(view["verified_consumer_symbols"],[])
        self.assertEqual(view["structural_completeness"]["effective"],"partial")

    def test_output_flag_writes_the_same_bytes_as_stdout(self):
        (self.root / "out").mkdir()
        result = self.vp009("--output", "out/draft.json")
        self.parsed(result)
        self.assertEqual((self.root / "out/draft.json").read_bytes(), result.stdout.encode("utf-8"))

    def test_vp010_unresolved_impact_is_never_excluded(self):
        def unresolved(draft, case_id):
            return {item["case_id"]: item["reason"] for item in draft["unresolved_cases"]}.get(case_id)

        partial = self.root / "handoff-partial.json"
        handoff = json.loads((self.root / "handoff.json").read_text(encoding="utf-8"))
        partial.write_text(json.dumps({**handoff, "structural_completeness": "partial"}), encoding="utf-8")
        gaps = self.root / "handoff-gaps.json"
        gaps.write_text(json.dumps({**handoff, "unknowns": ["dynamic dispatch"]}), encoding="utf-8")
        variants = []
        missing = self.root / "handoff-missing-completeness.json"
        missing.write_text(json.dumps({key: value for key, value in handoff.items()
                                       if key != "structural_completeness"}), encoding="utf-8")
        variants.append(("missing_structural_completeness", self.vp009("--impact-handoff", missing.name),
                         "FX-I2", "structural_completeness_not_complete"))
        variants.append(("partial", self.vp009("--impact-handoff", "handoff-partial.json"),
                         "FX-I2", "structural_completeness_not_complete"))
        variants.append(("gaps", self.vp009("--impact-handoff", "handoff-gaps.json"),
                         "FX-I2", "structural_completeness_not_complete"))
        no_triggers = self.run_builder("--changed-file", "src/pay/callback.py", "--impact-handoff", "handoff.json",
                                       "--profiles", "p1.json")
        variants.append(("no_triggers", no_triggers, "FX-T1", "trigger_not_evaluated"))
        self.drop_impact_paths("FX-I2")
        variants.append(("no_impact_paths", self.vp009(), "FX-I2", "impact_paths_missing"))
        for name, result, case_id, reason in variants:
            with self.subTest(variant=name):
                draft = self.parsed(result)
                self.assertEqual(unresolved(draft, case_id), reason)
                self.assertNotIn(case_id, [item["case_id"] for item in draft["excluded_cases"]])
                self.assertEqual(draft["selected_cases"]["direct"], ["FX-A1", "FX-A2"])
                self.assert_each_case_once(draft)

        # A literal bracket pattern misses its character-class sibling; only complete evidence excludes.
        for pattern, changed in (("src/app/x/page.tsx", ROUTE_SIBLING),
                                 ("src/app/[id]/page.tsx", ROUTE_SIBLING),
                                 ("src/app/[id]/*", ROUTE_SIBLING),
                                 ("src/app/[id]/page?.tsx", "src/app/[id]/page.tsx")):
            for name, extra, reason in (("complete", {}, None),
                                        ("partial", {"structural_completeness": "partial"},
                                         "structural_completeness_not_complete"),
                                        ("gaps", {"unknowns": ["dynamic dispatch"]},
                                         "structural_completeness_not_complete")):
                with self.subTest(pattern=pattern, evidence=name), self.only_delta(changed):
                    draft = self.parsed(self.route_draft(changed, pattern, **extra))
                    self.assertEqual(draft["selected_cases"]["impacted_regression"], [])
                    self.assertEqual([item["case_id"] for item in draft["excluded_cases"]],
                                     [] if reason else ["FX-R"])
                    self.assertEqual([(item["case_id"], item["reason"]) for item in draft["unresolved_cases"]],
                                     [("FX-R", reason)] if reason else [])

    def test_vp010_missing_or_unrecognized_selection_policy_is_selected_conservatively(self):
        # CR-004: a case with no selection_policy and one with an unrecognized policy are selected as direct
        # through the fallback and are never excluded.
        cases = copy.deepcopy(self.cases)
        cases["cases"].append({"id": "FX-N1", "freshness_policy": "fresh_required",
                               "existing_check": "tests/pay/test_callback.py::CallbackTests.test_n1"})
        cases["cases"].append({"id": "FX-N2", "selection_policy": "sometimes", "freshness_policy": "fresh_required",
                               "existing_check": "tests/pay/test_callback.py::CallbackTests.test_n2"})
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        for case_id in ("FX-N1", "FX-N2"):
            with self.subTest(case=case_id):
                self.assertIn(case_id, draft["selected_cases"]["direct"])
                self.assertEqual(self.decision(draft, case_id)["selection_source"], "fallback_conservative")
                self.assertNotIn(case_id, [item["case_id"] for item in draft["excluded_cases"]])
                self.assertNotIn(case_id, [item["case_id"] for item in draft["unresolved_cases"]])
        for case_id in ALL_CASES:
            if case_id in draft["selected_cases"]["direct"] + draft["selected_cases"]["impacted_regression"]:
                self.assertEqual(self.decision(draft, case_id)["selection_source"], "deterministic", case_id)

    def test_vp011_profiles_are_opaque_data(self):
        first = self.parsed(self.vp009())
        second = self.parsed(self.vp009("--profiles", "p2.json"))
        self.assertEqual(first["selected_cases"], second["selected_cases"])
        for item in second["decisions"]:
            self.assertEqual((item["runner_profile"], item["runner"]), ("jvm", "maven-surefire"))
        self.assertEqual(second["runner_profile_gaps"], [])

    def test_vp011_missing_profile_file_is_a_gap_not_a_default_runner(self):
        result = self.vp009("--profiles", "absent.json")
        draft = self.parsed(result)
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profiles_missing"), ("FX-A2", "profiles_missing"),
                          ("FX-I1", "profiles_missing")])
        self.assertIsNone(draft["builder"]["inputs"]["profiles_sha256"])
        for item in draft["decisions"]:
            self.assertNotIn("runner_profile", item)
            self.assertNotIn("runner", item)
        for forbidden in ('"command"', '"scoped_execution"', '"runner"', '"expected_test_ids"'):
            self.assertNotIn(forbidden, result.stdout)

    def test_vp011_unbound_ambiguous_and_unknown_profiles_are_gaps(self):
        cases = copy.deepcopy(self.cases)
        cases["cases"][0]["existing_check"] = "docs/checklist.md::item"
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profile_unbound")])
        self.assertNotIn("runner", self.decision(draft, "FX-A1"))
        self.assertEqual(self.decision(draft, "FX-A2")["runner"], "unittest")

        self.write_projection()
        both = {"version": 1, "profiles": [
            {"id": "one", "runner": "r1", "evidence": "scoped", "test_globs": ["tests/**"]},
            {"id": "two", "runner": "r2", "evidence": "scoped", "test_globs": ["tests/pay/*.py"]}]}
        (self.root / "both.json").write_text(json.dumps(both), encoding="utf-8")
        draft = self.parsed(self.vp009("--profiles", "both.json"))
        self.assertEqual({(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]},
                         {("FX-A1", "profile_ambiguous"), ("FX-A2", "profile_ambiguous"),
                          ("FX-I1", "profile_ambiguous")})

        cases = copy.deepcopy(self.cases)
        cases["cases"][0]["runner_profile"] = "nope"
        self.write_projection(cases)
        draft = self.parsed(self.vp009())
        self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                         [("FX-A1", "profile_unknown")])

        # Binding reads only the check path, so the delta stays the ordinary fixture file.
        changed = "src/pay/callback.py"
        for pattern, check, bound in (*((route, route, True) for route in BRACKET_ROUTES),
                                      ("src/app/[id]/*", "src/app/[id]/nested/a.tsx", True),
                                      ("src/app/[id]/page?.tsx", "src/app/[id]/page1.tsx", True),
                                      ("src/app/[id]/page?.tsx", "src/app/[id]/page.tsx", False),
                                      ("src/app/[id]/page.tsx", ROUTE_SIBLING, False),
                                      ("src/app/[id]/*", ROUTE_SIBLING, False)):
            with self.subTest(pattern=pattern, check=check):
                draft = self.parsed(self.route_draft(changed, pattern, policy="always", check=check))
                self.assertEqual([(item["case_id"], item["reason"]) for item in draft["runner_profile_gaps"]],
                                 [] if bound else [("FX-R", "profile_unbound")])
                self.assertEqual(self.decision(draft, "FX-R").get("runner_profile"), "route" if bound else None)

    def test_builder_source_names_no_runner_or_build_tool(self):
        source = SCRIPT.read_text(encoding="utf-8")
        for token in ("unittest", "maven", "mvn", "pytest", "npm", "gradle"):
            self.assertIsNone(re.search(token, source, re.IGNORECASE), token)

    def test_refusals_and_invalid_content_print_an_error_object(self):
        self.plan_md.write_text("verification plan fixture\nchanged\n", encoding="utf-8")
        stale = self.vp009()
        output = self.parsed(stale, 2)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        self.write_projection()
        mismatch = self.vp009("--verification-plan-ref", "plans/other.md")
        output = self.parsed(mismatch, 1)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        cases = copy.deepcopy(self.cases)
        cases["cases"].append(copy.deepcopy(cases["cases"][0]))
        self.write_projection(cases)
        output = self.parsed(self.vp009(), 1)
        self.assertIsNone(output["draft"])
        self.assertTrue(output["errors"])

        self.write_projection()
        output = self.parsed(self.vp009("--impact-handoff", "missing-handoff.json"), 2)
        self.assertIsNone(output["draft"])
        output = self.parsed(self.run_builder("--changed-file", "../escape.py"), 2)
        self.assertIsNone(output["draft"])


if __name__ == "__main__":
    unittest.main()
