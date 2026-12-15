import sys
import unittest
import tempfile
import shutil
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from advisor_reconciliation_runtime import advisor_reconciliation_errors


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

    def test_no_unsafe_workflow_id(self):
        state = {'workflow_id': '../escape', 'execution': {'advisor_reconciliation': {'mode': 'observe'}}}
        self.assertIn('safe ledger identity', ' '.join(advisor_reconciliation_errors(Path('.'), state)))


if __name__ == '__main__':
    unittest.main()
