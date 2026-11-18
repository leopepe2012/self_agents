import sys
import unittest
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
        self.assertIn('not certified', ' '.join(advisor_reconciliation_errors(Path('.'), state)))

    def test_no_unsafe_workflow_id(self):
        state = {'workflow_id': '../escape', 'execution': {'advisor_reconciliation': {'mode': 'observe'}}}
        self.assertIn('safe ledger identity', ' '.join(advisor_reconciliation_errors(Path('.'), state)))


if __name__ == '__main__':
    unittest.main()
