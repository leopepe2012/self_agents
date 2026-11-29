```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/vivas/2nd_brand_agent_be
  runtime: omp
  resolved_model: openai-codex/gpt-6.1-terra
  authoritative_gate: AGENTS.md
  bootstrap_gate_path: .omp/AGENTS.md
  bootstrap_gate_sha256: 92514a6dc8dadc8b76aeefe7e909a9b6265fcc3eeb27d8b5eb419d9d5f2be226
  role_instruction: .agents/agent_instructions/tester.md
  nested_instruction_paths: [ai-rules/AGENTS.md, ai-rules/cores/testing.md, ai-rules/workflows/qa.md, ai-rules/workflows/break-tasks.md, .agents/agent_instructions/SOURCE_TRUST.md, .agents/agent_instructions/playbooks/tester/pre_implementation.md]
  skills_loaded: [using-superpowers, test-driven-development, ponytail, systematic-debugging, verification-before-completion]
pre_test_report:
  status: ready
  cycle_token: pre-64ff1427b35a41f398b3c09ea85af6f1
  pre_test_execution_plan_ref: .agents/orchestration/runtime/wf-dayup-coupon-total-bill-products-20261128-evidence/pre-test-execution.json
  manifest_ref: .agents/orchestration/runtime/wf-dayup-coupon-total-bill-products-20261128-evidence/base-spec-manifest.json
  source_snapshot_ref: .agents/orchestration/runtime/wf-dayup-coupon-total-bill-products-20261128-evidence/pre-baseline.json
  preparation_intake: 'Orchestrator accepted preparation manifest with kind and task_ids supplied by approved implementation plan section 7; no preparation gap is asserted.'
  pin_correction: 'Additional authorized correction beyond plan 2.2: SQLCouponDayUpOrderPromotionTest.java:718 changed old negative :simType = ALL assertion to positive sentinel, as required by VP-010 and CHG-009; authorized by orchestrator.'
  observations:
    - {artifact_id: PRE-O-001, requirement_or_case_ids: [REQ-001, VP-001], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Admin rejects OPTION and Dev stores pricing 1, contrary to VP-001.', command: 'CouponServiceImplSimTypeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.coupon.impl.CouponServiceImplSimTypeTest.txt']}
    - {artifact_id: PRE-O-002, requirement_or_case_ids: [REQ-002, VP-002], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Admin create returns INVALID_DATA rather than NOT_NULL for empty mappings.', command: 'CouponServiceImplSimTypeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.coupon.impl.CouponServiceImplSimTypeTest.txt']}
    - {artifact_id: PRE-O-003, requirement_or_case_ids: [REQ-003, VP-003], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Cross-field create/update validation differs from required matrix.', command: 'CouponServiceImplSimTypeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.coupon.impl.CouponServiceImplSimTypeTest.txt']}
    - {artifact_id: PRE-O-004, requirement_or_case_ids: [REQ-004, REQ-005, VP-004, VP-005], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Mapped total detail remains NONE; update persists pricing 1.', command: 'CouponServiceImplSimTypeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.coupon.impl.CouponServiceImplSimTypeTest.txt']}
    - {artifact_id: PRE-O-005, requirement_or_case_ids: [REQ-007, VP-007], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Admin validation rejects total OPTION before SIM validation; Dev PRICE case stores pricing 1.', command: 'CouponServiceImplSimTypeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.coupon.impl.CouponServiceImplSimTypeTest.txt']}
    - {artifact_id: PRE-O-006, requirement_or_case_ids: [REQ-008, VP-008], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Scoped total does not consult mapping/SIM and accepts an unmapped package.', command: 'DayUpCouponArithmeticTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.dayup.coupons.impl.DayUpCouponArithmeticTest.txt']}
    - {artifact_id: PRE-O-007, requirement_or_case_ids: [REQ-009, VP-009], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Scoped total infers PRICING and is accepted in pricing cell.', command: 'DayUpCouponArithmeticTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.service.dayup.coupons.impl.DayUpCouponArithmeticTest.txt']}
    - {artifact_id: PRE-O-008, requirement_or_case_ids: [REQ-008, VP-010], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Old DayUp SQL lacks scoped predicates and ALL sentinel; CMS structural assertion also fails.', command: 'SQLCouponDayUpOrderPromotionTest command in manifest; same invocation with -Dtest=SimBundlePromotionServiceImplTest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.constant.sql.SQLCouponDayUpOrderPromotionTest.txt', 'vnpt-dx-app-service/target/surefire-reports/dayup.promotion.SimBundlePromotionServiceImplTest.txt']}
    - {artifact_id: PRE-O-009, requirement_or_case_ids: [REQ-006, REQ-010, VP-006, VP-012], observation: expected_red, reason: behavioral_mismatch, diagnostic: 'Missing scoped-total exclusions; unchanged-query hashes and repository binding checks pass.', command: 'SQLCouponTotalBillScopeTest command in manifest', exit_code: 1, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/com.constant.sql.SQLCouponTotalBillScopeTest.txt']}
    - {artifact_id: PRE-O-010, requirement_or_case_ids: [REQ-006, REQ-008, REQ-010, VP-011, VP-013], observation: not_executed, reason: 'PQ-3=B: user accepted pipeline risk; isolated PostgreSQL is mandatory before release.', diagnostic: 'Isolated-DB gate disabled; JUnit class skipped, never DB34/shared/prod.', command: 'Same Maven template with -Dtest=DayUpCouponCatalogRepositoryIntegrationTest and DAYUP_COUPON_CATALOG_IT_ISOLATED_DB unset', exit_code: 0, evidence_refs: ['vnpt-dx-app-service/target/surefire-reports/dayup.coupons.DayUpCouponCatalogRepositoryIntegrationTest.txt', '.agents/orchestration/runtime/wf-dayup-coupon-total-bill-products-20261127-evidence/plan-review-user-response-1.md']}
    - {artifact_id: PRE-O-011, requirement_or_case_ids: [REQ-011, VP-014], observation: passed, reason: 'All three activation mail parameter cases passed.', diagnostic: 'NONE/ALL deliver CP01 to enterprise and household and KM01 to personal; OPTION delivers CP01 only to selected enterprise; CP02/CP10 absent. Original isolated-run Surefire report timestamp 2026-11-28T10:32:26+07:00; runner summary preserved before the full-class rerun.', command: 'Maven template with -Dtest=CouponServiceImplSimTypeTest#vp014TotalActivationSelectsLegacyMailTemplates', exit_code: 0, evidence_refs: ['.agents/orchestration/runtime/wf-dayup-coupon-total-bill-products-20261128-evidence/results/pre-n4-mail.txt', 'vnpt-dx-app-service/target/surefire-reports/TEST-com.service.coupon.impl.CouponServiceImplSimTypeTest.xml']}
  artifact_changes:
    - {path: vnpt-dx-app-service/src/test/java/com/service/coupon/impl/CouponServiceImplSimTypeTest.java, action: extend, reason: 'Expanded validation, persistence, detail, SIM and activation-mail matrices.'}
    - {path: vnpt-dx-app-service/src/test/java/com/service/dayup/coupons/impl/DayUpCouponArithmeticTest.java, action: extend, reason: 'Scoped TOTAL eligibility, classification, and legacy behavior.'}
    - {path: vnpt-dx-app-service/src/test/java/com/constant/sql/SQLCouponDayUpOrderPromotionTest.java, action: extend, reason: 'Alias-independent VP-010 SQL scope assertions; extra authorized line 718 correction changes negative ALL-sentinel assertion to positive per VP-010 and CHG-009.'}
    - {path: vnpt-dx-app-service/src/test/java/com/constant/sql/SQLCouponTotalBillScopeTest.java, action: extend, reason: 'OneSME gates, five package branches, ON mutation and unchanged baseline byte hashes.'}
    - {path: vnpt-dx-app-service/src/test/java/dayup/promotion/SimBundlePromotionServiceImplTest.java, action: extend, reason: 'Replaced alias-pinned CMS literal with structural VP-010 assertions; exact final literal deferred per plan section 5.'}
    - {path: vnpt-dx-app-service/src/test/java/dayup/coupons/DayUpCouponCatalogRepositoryIntegrationTest.java, action: extend, reason: 'Isolated PostgreSQL DayUp and OneSME fixtures; gated by isolated-DB environment variable.'}
    - {path: vnpt-dx-app-service/src/test/java/dayup/coupons/DayUpPromotionHarness.java, action: existing_pin, reason: 'Previous cycle corrected ALL_PLANS_CONDITION mirror; retained without further changes.'}
  blockers: []
  compile_validation: 'test-compile -DskipTests, exit 0; subsequent selected test commands also compiled all test sources.'
  execution_summary:
    - 'CouponServiceImplSimTypeTest: exit 1; 45 tests, 14 failures, 0 errors, 0 skipped; separate VP-014 method run exit 0, 3 tests passed.'
    - 'DayUpCouponArithmeticTest: exit 1; 302 tests, 15 failures, 0 errors, 0 skipped.'
    - 'SQLCouponDayUpOrderPromotionTest: exit 1; 58 tests, 4 failures, 0 errors, 0 skipped.'
    - 'SQLCouponTotalBillScopeTest: exit 1; 8 tests, 6 failures, 0 errors, 0 skipped; two baseline/binding checks passed.'
    - 'SimBundlePromotionServiceImplTest: exit 1; 8 tests, 1 failure, 0 errors, 0 skipped.'
    - 'DayUpCouponCatalogRepositoryIntegrationTest: exit 0; class gate skipped, 1 skipped; no native SQL executed.'
```
