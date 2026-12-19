import sys
import unittest
import tempfile
import shutil
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from advisor_reconciliation_runtime import advisor_reconciliation_errors, bootstrap_enrollment, enrollment_errors


class RuntimeIntegrationTests(unittest.TestCase):
    def test_legacy_is_untouched(self):
        self.assertEqual(advisor_reconciliation_errors(Path('.'), {'execution': {}}), [])

    def test_observe_is_non_blocking_even_without_ledger(self):
        state = {'workflow_id': 'WF_A', 'execution': {'advisor_reconciliation': {'mode': 'observe'}}}
        self.assertEqual(advisor_reconciliation_errors(Path('.'), state), [])

    def test_wrong_ledger_path_rejected(self):
        state = {'workflow_id': 'WF_A', 'execution': {'advisor_reconciliation': {'mode': 'observe', 'ledger_ref': '/tmp/evil'}}}
        self.assertIn('canonical', ' '.join(advisor_reconciliation_errors(Path('.'), state)))

    def test_enforce_fails_closed(self):
        state = {'workflow_id': 'WF_A', 'execution': {'advisor_reconciliation': {'mode': 'enforce'}}}
        self.assertIn('explicit canonical', ' '.join(advisor_reconciliation_errors(Path('.'), state)))

    def test_nonterminal_opt_in_does_not_block_workflow(self):
        ref = '.agents/orchestration/runtime/WF_A-evidence/advisor-concerns.json'
        state = {'workflow_id': 'WF_A', 'status': 'running', 'current_state': 'CODE_REVIEW',
                 'execution': {'advisor_reconciliation': {'mode': 'enforce', 'ledger_ref': ref}}}
        self.assertEqual(advisor_reconciliation_errors(Path('.'), state), [])

    def test_terminal_enforce_requires_a_valid_receipt(self):
        ref = '.agents/orchestration/runtime/WF_A-evidence/advisor-concerns.json'
        state = {'workflow_id': 'WF_A', 'status': 'completed', 'current_state': 'COMPLETED',
                 'execution': {'advisor_reconciliation': {'mode': 'enforce', 'ledger_ref': ref}}}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # Cannot complete while the shared deterministic engine is unavailable.
            self.assertIn('shared enforcement CLI unavailable', ' '.join(advisor_reconciliation_errors(root, state)))
            scripts = root / '.agents' / 'scripts'
            scripts.mkdir(parents=True)
            source = Path(__file__).resolve().parents[1] / 'scripts'
            for name in ('advisor-reconcile.mjs', 'advisor-reconciliation-core.mjs',
                         'advisor-reconciliation-enforcement.mjs',
                         'advisor-session.mjs',
                         'advisor-reconciliation-report.mjs'):
                shutil.copyfile(source / name, scripts / name)
            problems = advisor_reconciliation_errors(root, state)
            self.assertTrue(problems)
            self.assertIn('terminal reconciliation denied', ' '.join(problems))

    def test_checkpoint_requires_explicit_canonical_ledger(self):
        state = {'workflow_id': 'WF_A', 'execution': {'advisor_reconciliation': {'mode': 'checkpoint'}}}
        self.assertIn('explicit canonical', ' '.join(advisor_reconciliation_errors(Path('.'), state)))

    def test_nonterminal_checkpoint_remains_nonblocking(self):
        ref = '.agents/orchestration/runtime/WF_A-evidence/advisor-concerns.json'
        state = {'workflow_id': 'WF_A', 'status': 'running', 'current_state': 'CODE_REVIEW',
                 'execution': {'advisor_reconciliation': {'mode': 'checkpoint', 'ledger_ref': ref}}}
        self.assertEqual(advisor_reconciliation_errors(Path('.'), state), [])

    def test_terminal_checkpoint_missing_receipt_fails_closed(self):
        ref = '.agents/orchestration/runtime/WF_A-evidence/advisor-concerns.json'
        state = {'workflow_id': 'WF_A', 'status': 'completed', 'current_state': 'COMPLETED',
                 'execution': {'advisor_reconciliation': {'mode': 'checkpoint', 'ledger_ref': ref}}}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertIn('shared enforcement CLI unavailable', ' '.join(advisor_reconciliation_errors(root, state)))

    def test_p1_v010_checkpoint_is_workflow_scoped_and_enforce_is_retired(self):
        ref = '.agents/orchestration/runtime/WF_A-evidence/advisor-concerns.json'
        base = {'workflow_id': 'WF_A', 'workflow_name': 'wf_quick_update',
                'workflow_definition_version': 6, 'status': 'running',
                'current_state': 'QUICK_ANALYSIS', 'active_agent': 'req_analyzer',
                'history': [], 'previous_state': None,
                'metadata': {'raw_context': {'agent_outputs': []}}}
        checkpoint = {**base, 'execution': {'advisor_reconciliation': {
            'mode': 'checkpoint', 'ledger_ref': ref, 'completion_profile': 'advisor-completion/v1'}}}
        self.assertEqual(enrollment_errors(Path('.'), checkpoint, allow_pristine=True), [])
        enforce = {**base, 'execution': {'advisor_reconciliation': {
            'mode': 'enforce', 'ledger_ref': ref, 'completion_profile': 'advisor-completion/v1'}}}
        problems = enrollment_errors(Path('.'), enforce, allow_pristine=True)
        self.assertTrue(problems, 'fresh advisor enrollment must not offer an enforce entry')
        self.assertRegex(' '.join(problems), r'enforce|checkpoint|retired|unsupported|mode')
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                bootstrap_enrollment(Path(temporary), enforce)
    def test_no_unsafe_workflow_id(self):
        state = {'workflow_id': '../escape', 'execution': {'advisor_reconciliation': {'mode': 'observe'}}}
        self.assertIn('safe ledger identity', ' '.join(advisor_reconciliation_errors(Path('.'), state)))


if __name__ == '__main__':
    unittest.main()
