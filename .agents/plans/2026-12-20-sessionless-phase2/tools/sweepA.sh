source /tmp/p2/env.sh; export PYTHON=python
nt(){ echo "\$ node --test '--test-name-pattern=$1' $2"; node --test "--test-name-pattern=$1" $2 2>&1; echo "exit=$?"; }
hdr; echo "env PYTHON=$PYTHON node=$(node --version)"
echo "## A1"; P test_knowledge_default_activation test_active_feature_with_preparation; P test_knowledge_default_activation test_active_bug; P test_knowledge_default_activation test_active_quick; P test_knowledge_bootstrap test_all_delivery_bootstrap_read_only; P test_knowledge_candidate_integration test_w04_sequential_explicit_units
echo "## A2-py"; P test_knowledge_recovery p1_v007; P test_knowledge_recovery committed_lease; P test_knowledge_core p1_v011; P test_knowledge_activation vp; P test_knowledge_core vp002
echo "## A2-host"; nt '^p1-v00[247]:|^VP-022' .agents/tests/test_knowledge_core_task_guard.mjs; P test_tester_stage ActiveV6OwnershipTests; P test_knowledge_worktree test_require_parent_idle_is_per_workflow
echo "## A2-vectors"; P test_tester_stage TesterStageReconcileGateTests
echo "## A2-adv1"; nt '^persistent ledger survives restart' .agents/tests/test_advisor_reconciliation.mjs; nt '^checkpoint requires|^single reviewer event' .agents/tests/test_advisor_reconciliation_stage2.mjs; P test_advisor_reconciliation_runtime checkpoint
echo "## A2-adv2"; nt '^review checkpoint' .agents/tests/test_advisor_reconciliation_batch_b.mjs; nt '^D4 lifecycle|^user acknowledgement' .agents/tests/test_advisor_reconciliation_batch_c.mjs; nt '^successful native review|^DIRECT session' .agents/tests/test_advisor_reconciliation_stage3.mjs
echo "## A2-adv3"; nt '^p1-v001:|^p1-v012:' .agents/tests/test_advisor_reconciliation_f1.mjs; nt '^F2 native batch|^F2 unobserved' .agents/tests/test_advisor_reconciliation_f2.mjs; nt '^F3 no inventory' .agents/tests/test_advisor_reconciliation_f3.mjs
echo "## A2-adv4"; nt '^valid zero notes' .agents/tests/test_advisor_reconciliation_html.mjs; nt '^report artifact written|^collection incomplete' .agents/tests/test_advisor_reconciliation_report.mjs; nt '^p1-v010:' .agents/tests/test_advisor_review_lifecycle.mjs
echo "## A3-model"; P test_knowledge_candidate_routing; P test_runtime_state_schema FullValidatorKnowledgeEvidenceTests; P test_runtime_state_schema ModelStateValidationTests
echo "## A3-contract"; P test_contract_validators test_default_load_path; P test_contract_validators test_workflow_validator_rejects_missing_required_appendix; P test_capture_context_observation ContextObservationFixtureTests
echo "## A3-inventory"; P test_knowledge_round2 test_cr015_default_and_audit_agree_on_live_controls_and_default_has_no_warnings
echo "## extra (tester-suggested, ngoài selector)"; P test_knowledge_runtime; P test_knowledge_delivery; P test_contract_validators test_validator_reports_cold_read_bytes; P test_capture_context_observation gate_read_path_forms
