"""Synthetic-only contract fixtures; these are NOT measured live OMP samples."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'evaluate_pre_efficiency_pilot.py'
spec = importlib.util.spec_from_file_location('evaluate_pre_efficiency_pilot', SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def trial(profile: str, label: str) -> dict:
    return {
        'run_id': f'{profile}-{label}-synthetic', 'policy_ref': f'instructions-{label}-synthetic',
        'approved_plan_fingerprint': f'{profile}-plan',
        'source_snapshot_fingerprint': f'{profile}-snapshot',
        'provider': 'fixture-provider', 'model': 'fixture-model', 'runtime_version': 'fixture-1',
        'approved_scope_ref': f'{profile}-approval', 'trace_ref': f'{profile}-{label}-trace',
        'pre_manifest_ref': f'{profile}-{label}-manifest', 'pre_report_ref': f'{profile}-{label}-report',
        'usage_ref': f'{profile}-{label}-usage', 'timing_ref': f'{profile}-{label}-time',
        'artifact_evidence_ref': f'{profile}-{label}-artifact-diff',
        'approved_core_ids': ['PRE-O-001', 'PRE-O-002'],
        'accounted_core_ids': ['PRE-O-001', 'PRE-O-002'],
        'pre_status': 'baseline_ready',
        'metrics': {'input_tokens': 200 if label == 'baseline' else 130,
                    'output_tokens': 100 if label == 'baseline' else 65,
                    'wall_ms': 4000 if label == 'baseline' else 3000,
                    'runner_ms': 1000},
        'read_paths': ['tests/main.py', 'src/extra.py'] if label == 'baseline' else ['tests/main.py'],
        'initial_read_targets': ['tests/main.py'],
        'test_artifact_actions': [],
        'post_review': {'status': 'complete', 'defects_linked_to_pre_gap': 0,
                        'review_ref': f'{profile}-{label}-post-review'},
    }


def fixture() -> dict:
    return {'protocol_version': 1, 'origin': 'live_omp', 'pilot_id': 'SYNTHETIC-NOT-A-LIVE-RESULT',
            'cases': [{'workflow': wf, 'trials': {'baseline': trial(wf, 'baseline'),
                                                 'optimized': trial(wf, 'optimized')}}
                      for wf in sorted(module.PROFILES)]}


class SequentialPREPilotTests(unittest.TestCase):
    def setUp(self):
        self.pilot = fixture()

    def check(self):
        return module.evaluate(self.pilot)

    def test_valid_synthetic_structure_and_no_activation(self):
        output = self.check()
        self.assertEqual(output['errors'], [])
        self.assertEqual(output['status'], 'structurally_complete_unverified')
        self.assertFalse(output['activation_allowed'])
        self.assertFalse(output['savings_verified'])
        self.assertFalse(output['live_runtime_certified'])
        self.assertEqual(len(output['comparisons']), 3)
        self.assertEqual(output['comparisons'][0]['delta_optimized_minus_baseline']['input_tokens'], -70)
        self.assertEqual(output['comparisons'][0]['delta_optimized_minus_baseline']['read_fanout'], -1)

    def test_three_profiles_required(self):
        self.pilot['cases'].pop()
        self.assertIn('missing representative workflow', str(self.check()['errors']))

    def test_approved_core_obligations_are_never_silently_dropped(self):
        self.pilot['cases'][0]['trials']['optimized']['accounted_core_ids'].pop()
        self.assertIn('not exactly accounted', str(self.check()['errors']))

    def test_independent_requirement_case_can_map_to_same_artifact(self):
        result = self.check()
        self.assertEqual(result['comparisons'][0]['optimized']['created_total'], 0)
        self.assertEqual(result['errors'], [])

    def test_helper_tests_detected_without_false_equivalence_to_main(self):
        run = self.pilot['cases'][0]['trials']['optimized']
        run['test_artifact_actions'] = [{'action': 'create', 'kind': 'method',
                                        'identity': 'tests/test_utils.py::test_helper',
                                        'role': 'supporting_dependency',
                                        'obligation_ids': ['PRE-O-001'],
                                        'coverage_gap': 'called in flow',
                                        'why_not_reuse_or_extend': 'none'}]
        self.assertIn('incidental supporting-method tests created', str(self.check()['errors']))

    def test_direct_component_contract_is_allowed(self):
        run = self.pilot['cases'][0]['trials']['optimized']
        run['test_artifact_actions'] = [{'action': 'create', 'kind': 'method',
                                        'identity': 'tests/test_utils.py::test_formatter',
                                        'role': 'direct_component',
                                        'obligation_ids': ['PRE-O-001'],
                                        'coverage_gap': 'public normalization change',
                                        'why_not_reuse_or_extend': 'not covered',
                                        'approved_contract_ref': 'approved-spec-formatter'}]
        self.assertEqual(self.check()['errors'], [])

    def test_create_without_gap_or_existing_artifact_review_is_invalid(self):
        run = self.pilot['cases'][0]['trials']['optimized']
        run['test_artifact_actions'] = [{'action': 'create', 'kind': 'file', 'identity': 'tests/extra.py',
                                        'role': 'primary_behavior', 'obligation_ids': ['PRE-O-002']}]
        self.assertIn('unjustified create', str(self.check()['errors']))

    def test_metric_missing_is_unknown_not_zero(self):
        self.pilot['cases'][0]['trials']['optimized']['metrics']['input_tokens'] = None
        result = self.check()
        self.assertEqual(result['errors'], [])
        self.assertIsNone(result['comparisons'][0]['delta_optimized_minus_baseline']['input_tokens'])
        self.assertIn('unmeasured', str(result['warnings']))

    def test_missing_reads_is_unknown_not_zero(self):
        self.pilot['cases'][0]['trials']['optimized']['read_paths'] = None
        result = self.check()
        self.assertEqual(result['errors'], [])
        self.assertIsNone(result['comparisons'][0]['delta_optimized_minus_baseline']['read_fanout'])

    def test_uncontrolled_model_or_snapshot_reject_comparison(self):
        run = self.pilot['cases'][0]['trials']['optimized']
        run['source_snapshot_fingerprint'] = 'different-snapshot'
        self.assertIn('not controlled and comparable', str(self.check()['errors']))

    def test_no_policy_difference_rejects(self):
        pair = self.pilot['cases'][0]['trials']
        pair['optimized']['policy_ref'] = pair['baseline']['policy_ref']
        self.assertIn('distinct pre/post', str(self.check()['errors']))

    def test_downstream_review_missing_blocks_false_negative_assessment(self):
        self.pilot['cases'][0]['trials']['optimized']['post_review'] = {'status': 'pending'}
        output = self.check()
        self.assertEqual(output['errors'], [])
        self.assertIsNone(output['comparisons'][0]['post_review_gap_defects_not_increased'])
        self.assertIn('risk unresolved', str(output['warnings']))

    def test_defects_increased_are_visible_not_silently_passed(self):
        self.pilot['cases'][0]['trials']['optimized']['post_review']['defects_linked_to_pre_gap'] = 1
        out = self.check()
        self.assertEqual(out['errors'], [])
        self.assertFalse(out['comparisons'][0]['post_review_gap_defects_not_increased'])

    def test_synthetic_origin_explicitly_rejected(self):
        self.pilot['origin'] = 'synthetic_fixture'
        self.assertIn('non-live evidence', str(self.check()['errors']))

    def test_cli_advisory_and_strict(self):
        self.pilot['cases'][0]['trials']['optimized']['accounted_core_ids'] = []
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'pilot.json'
            source.write_text(json.dumps(self.pilot), encoding='utf-8')
            cmd = [sys.executable, str(SCRIPT), '--evidence', str(source)]
            soft = subprocess.run(cmd, capture_output=True, text=True)
            strict = subprocess.run([*cmd, '--strict'], capture_output=True, text=True)
            self.assertEqual(soft.returncode, 0, soft.stderr)
            self.assertEqual(strict.returncode, 1, strict.stderr)
            self.assertFalse(json.loads(soft.stdout)['activation_allowed'])

    def test_bad_bool_numeric_value_cannot_be_counted(self):
        self.pilot['cases'][0]['trials']['optimized']['metrics']['wall_ms'] = True
        self.assertIn('invalid wall_ms', str(self.check()['errors']))


if __name__ == '__main__':
    unittest.main()
