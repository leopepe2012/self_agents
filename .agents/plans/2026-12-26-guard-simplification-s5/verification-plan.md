# Bước 5 — Kiểm chứng S4

Theo [đặc tả](spec.md). Chỉ tạo dữ liệu trong fixture tạm. Không dùng pass cũ cho TESTING.

```json
{"planning_trace_version":1,"verification_plan":{
"objective":"Nhiễu ngoài phạm vi không chặn; writer không vượt quyền; chỉ kết quả chạy mới trên code cuối được nhận.","source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004"],"environment":{"prerequisites":["Python 3.12","Git","Node","OMP"],"constraints":["Git tạm, không mở workflow thật. Khởi động lại OMP trước TESTING."]},"cases":[
{"id":"VP-001","requirement_refs":["REQ-001","REQ-004"],"objective":"Đối chiếu đúng phạm vi và công bố đúng commit","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["scope-plan, bind, claim, review, complete, advisor, publish_plan và integrate"],"risk_tags":["role-boundary","public-contract"],"triggers":[],"setup":["Git tạm, plan đã duyệt và writer thật"],"inputs":"Staged khác file, gitlink, HEAD rỗng, đổi file được duyệt và delta vượt quyền","steps":["A1","B"],"expected_result":"Nhiễu không chặn, staged nguyên vẹn ngoài commit. Đổi file liên quan làm cũ; delta writer sai và CAS sai bị từ chối. Knowledge xét đúng nguồn.","evidence_required":["SHA tree, index trước/sau, delta, outcome và finding"]},
{"id":"VP-002","requirement_refs":["REQ-002","REQ-004"],"objective":"PRE theo file của từng unit","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["open, seal, skip, aggregate, pre_exit_proof"],"risk_tags":["public-contract"],"triggers":[],"setup":["Hai unit tuần tự trên host tạm"],"inputs":"Có và không có inputs, sửa ở unit khác và đổi input","steps":["A2","B"],"expected_result":"Chỉ unit có file liên quan đổi phải mở lại. Không tự làm cũ sau tích hợp, không mất skip hay thứ tự.","evidence_required":["unit_id, occurrence, slot, exit và aggregate"]},
{"id":"VP-003","requirement_refs":["REQ-003","REQ-004"],"objective":"Chạy mới mọi ca được chọn","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["builder, dispatch, tester, delivery, final_test, runner và hợp đồng"],"risk_tags":["public-contract"],"triggers":[],"setup":["Hai chu kỳ TESTING trên fixture có report và log đọc được"],"inputs":"Pass cũ hợp lệ, lỗi thật, blocked, sửa rồi chạy lại","steps":["A3","C"],"expected_result":"Chỉ execute và executed được dùng cho pass. Không thể lấy PRE, compile hoặc cache thay cho TESTING. Thiếu lần chạy thì không qua review.","evidence_required":["Lệnh, exit, log, cycle, kết quả từng ca và kết luận"]},
{"id":"VP-004","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"objective":"Giữ §2 và mọi caller gián tiếp","level":"regression","mandatory":true,"selection_policy":"trigger_based","freshness_policy":"fresh_required","impact_targets":["Host, fixture dùng chung, validator, CI"],"risk_tags":["global-runtime"],"triggers":["Bước 5 thay helper và contract dùng chung"],"setup":["OMP mới và SHA cuối"],"inputs":"Bản cuối và mốc f9a514d","steps":["B","C","D"],"expected_result":"Không import hỏng; N1–N3, host, kiểm kê, validator và suite liên quan đạt; script giảm ròng.","evidence_required":["SHA, log, số ca, số dòng, inventory và review độc lập"]}
],"execution_order":["VP-001","VP-002","VP-003","VP-004"],"verification_mapping":[
{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-004","VP-001"],"observable_surface":"scope-plan qua host, checkpoint advisor, tree và index sau tích hợp","expected_result":"A1: staged và gitlink khác file không chặn, không bị writer thay đổi. Đổi file hoặc input đã khai làm cũ; delta vượt quyền bị từ chối. Review không có danh sách chỉ cảnh báo thiếu phạm vi.","existing_check":"test_staged_only_and_unborn_repository_block, test_s3_rearm_unclaimed_same_work, workspace fingerprint catches content edits without HEAD movement","coverage_gap":"Thiếu nhiễu trước claim, delta thật, input sau PRE, khoảng TESTING đến review và cảnh báo review độc lập.","artifact_action":"extend","source_ref":"spec.md REQ-001, REQ-004"},
{"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-002","REQ-004","VP-002"],"observable_surface":"open, close và exit hai unit PRE","expected_result":"U1 thiếu inputs không chặn U2 sau thay đổi không liên quan. Đổi file của U1 hoặc input đã khai thì chỉ U1 mở lại.","existing_check":"test_p2_v014_own_delta_never_stales_a_unit_and_later_input_change_reopens_without_debt, test_pre_o_014_named_units_keep_order_slots_retry_skip_and_staleness","coverage_gap":"Thiếu quy trình nhiều unit phân biệt ghi nơi khác với input thật và trả byte về ban đầu.","artifact_action":"extend","source_ref":"spec.md REQ-002"},
{"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-003","REQ-004","VP-003"],"observable_surface":"prepare, accept và verify_final_report","expected_result":"Từ chối quyết định reuse và pass reused đủ origin, log và rationale. Chạy mới đạt; lỗi và blocked giữ đúng kết luận.","existing_check":"test_b2_final_delivery_outcomes_and_partial_observations, test_bind_and_accept_reject_frozen_input_drift","coverage_gap":"Thiếu ca pass cũ đầy đủ, quyết định reuse nhưng report executed, hai đầu assurance độc lập.","artifact_action":"extend","source_ref":"spec.md REQ-003"}
],"zero_obligation_rationale":null,"non_goals":["Không kiểm lại S2 như một tính năng mới; không di trú state hay chạy workflow thật."]}}
```

## Bảng dọn ở `f9a514d`

Tên rút gọn `x` là `.agents/tests/test_x.py`; JS ghi đuôi. DELETE chỉ xoá phần ghim hành vi bỏ, không viết lại thành test ngược. UPDATE giữ mục đích còn hiệu lực. KEEP không đổi. Ca vỡ ngoài bảng: dừng, xác định caller, bổ sung phân loại và duyệt scope trước khi sửa. Vỡ §2 là lỗi code.

| File / ca | Loại | Xử lý |
|---|---|---|
| `tester_stage:1853` | DELETE | `test_p2_v014_unit_without_declared_inputs_is_stale_after_any_later_write` chỉ ghim quét toàn cây. |
| `tester_stage:1457,1759,1827,1860` | UPDATE / KEEP | Bỏ giả định mọi file ngoài scope đều phải Git-exclude; giữ fixture ignored cho input khai rõ, replace sau tích hợp, skip và aggregate. Thêm A2 độc lập. |
| `knowledge_candidate_integration:531–539,603,995–1008,2337,2953,5811–5875,6686–6731,7253` | UPDATE | `_named_lifecycle` dùng cho PRE-O-012 và 014: khai file U2 làm input của U1 để stale thật. Quarantine skip dùng input production thật hoặc bỏ lần chạy U1 không còn lý do; vẫn kiểm cả hai nhánh và replay. HEAD rỗng không phải drift. Giữ helper `run_stages`, `exercise_disabled_intent`, capture và N3. Thêm A1. |
| `knowledge_recovery:1320–1328` | UPDATE | Dựng drift bằng thay đổi trong quyền rồi khôi phục trước re-arm, không dùng commit rỗng. Giữ stale revision, debt, N1 và N2. |
| `knowledge_scope:389,408,525–563` | UPDATE | Thêm A1; giữ hidden trên control, staged trùng source, unborn và dirty cũ. |
| `knowledge_plan_controls:28–72` | KEEP | Giữ nguyên staged control đã ghim, alias và sai byte; không giao quyền sửa file này. |
| `check_knowledge_targets:1361–1365,1451–1459,1563–1584,1642–1659,1698–1703` | UPDATE | Giữ `actual_path_unapproved` cho result của writer, mode và mapping conflict. Ở review/preflight, đưa ca hidden, xoá/khôi phục vào file thuộc scope; bỏ riêng assertion ngoài scope, giữ policy drift. Revision kiểm hai file mới xin thêm đã thay đổi, không dùng hai file không liên quan. Giữ `existing_registry_*`, `bad_evidence`, `revision_rejects_unreconciled_delta`, `accuracy_doc_changed`. |
| `knowledge_core:156–160,243,347,499–558` | UPDATE / KEEP | Đồng bộ mock tại chỗ nếu đổi helper, bỏ riêng ví dụ parser cũ nếu không còn cú pháp; giữ file ref, phân loại delta, completion, dependency và handover. |
| `knowledge_worktree:267–350,442,509,533` | UPDATE | Mở rộng staged đích khác file: so `ls-tree`, `ls-files --stage` và bytes qua plan publication, tích hợp, mất ACK. Giữ từ chối ngoài scope, CAS, filter, CRLF. |
| `advisor_reconciliation_batch_c.mjs:317–363` | UPDATE | Cho fixture scope thật; giữ bắt sửa byte tracked/untracked thuộc scope và bỏ qua sổ. A1 qua CLI, không chỉ gọi helper. |
| `advisor_reconciliation_f3.mjs:191`, `advisor_reconciliation_stage2.mjs:181–187` | UPDATE | Thay giả định không có Git là không đọc được bằng file được duyệt không an toàn/không đọc được. Giữ incomplete, transcript và SHA review. |
| `run_cached_check` và `.github/workflows/agent-contracts.yml:171–172` | DELETE | Xoá trọn test, helper riêng, cache, witness và bước CI chỉ chạy file này. Không để discovery rỗng. |
| `build_test_execution_plan:155–191,247–259,287–312`, `fixtures/testing_efficiency/f1_cases.json:5` | UPDATE | Bỏ null của FX-A2, field reuse và tham số glob. Truyền thẳng path link vào `snapshot_files`; giữ từ chối link, chọn ca, projection, tác động và hash. |
| `knowledge_activation:30–91,323–331`, `dispatch_assurance:241–242,459,518–544,838` | UPDATE | A3; thêm executed trong fixture final, giữ compile, frozen và kiểm binding mới. |
| `dispatch_assurance:544–567` | DELETE | Chỉ bỏ nhánh `baseline` đòi từ chối sửa `preexisting.txt` trước bind. |
| `dispatch_assurance:911–920` | KEEP | Vẫn từ chối sửa `preexisting.txt`, thêm hoặc xoá ngoài quyền sau bind. |
| `contract_validators:1130–1140,1691,1723–1726` | DELETE / UPDATE | Bỏ ca chỉ đòi khai báo reuse và marker hết hiệu lực trong ca hỗn hợp, giữ lỗi thiếu handoff, blocked, PRE và ma trận CI. |
| `knowledge_default_activation:16`, `knowledge_delivery:73`, `knowledge_round2:340`, `knowledge_crash_recovery:689`, `runtime_state_publication:141,1206–1392`, `runtime_state_schema:712–727`, `inventory_cr010_vectors.py:179`, `knowledge_core_task_guard.mjs:76–82` | KEEP | Cùng driver/capture, kể cả import trong thân hàm và subprocess. Không thay định dạng baseline gốc, fixture thiếu quyết định không phải quyền reuse. |
| `resolve_knowledge_context:303`, `audit_knowledge:154`, `test_scope_shadow:111,205,657–715`, `select_optional_context:710`, `accept_context_handoff`, `pre_partition_dispatch`, `pre_partition_aggregation`, `pre_partition_pilot` | KEEP | Audit, handoff, mô phỏng và delta worker riêng. Không xoá chữ reuse trong các nghĩa đó. |
| `advisor_reconciliation.mjs`, `advisor_reconciliation_{batch_b,f1,f2,html,report,stage3}.mjs`, `advisor_review_lifecycle.mjs`, `advisor_reconciliation_runtime`, `knowledge_scope_autoconfirm.mjs`, `knowledge_bootstrap`, `knowledge_runtime`, `knowledge_documentation`, `knowledge_candidate_routing`, `knowledge_smoke_setup` | KEEP | Checkpoint, khởi động, mô hình, tài liệu và quyền host dùng chung. |
| `scoped_test_execution`, `scoped_execution_post` | KEEP | `run_scoped_tests.py:41–70,157–160` chỉ đối chiếu input đã chọn trước/sau chạy, bắt buộc có file test; không phải phép so toàn cây. |
| `check_result_contract`, `test_scope_selector_contract`, `pre_report_diagnostics`, `planning_artifacts`, `pre_verification_plan`, `contract_fingerprints`, `workflow_lifecycle_smoke` và `workflow_smoke_harness.py`, `unittest_shard` | KEEP | Hợp đồng return, runner, baseline PRE, validator, model và phân shard. |

## A — PRE rồi chạy lại sau triển khai

Dùng fixture đang chạy được, không tạo lỗi bằng gọi chữ ký mới. Đặt tên mới bắt đầu `test_s4_` và `S4 ` cho Node. Từng file phải có ca thật, không tính `Ran 0 tests`, skip, lỗi import hoặc lỗi dựng dữ liệu là đạt.

Mỗi dòng là ca riêng, khởi đầu từ đối chứng hợp lệ. “Đỏ” là dự đoán theo mã ở `f9a514d`, không phải kết quả chạy. Đối chứng có thể đã xanh; không sửa fixture để ép đỏ. Công thiết kế chính: các mốc host A1 và hai writer A2; dùng lại driver, không dựng harness mới.

### A1 · Phạm vi và audit

- **A1a–c** (`knowledge_scope`, `knowledge_candidate_integration`): ba repo riêng với (a) staged thường khác cả HEAD và worktree, (b) submodule đã commit và khởi tạo sạch, (c) gitlink chỉ có ở index (`git update-index --add --cacheinfo 160000,<HEAD>,vendor/other`). Đỏ ở `strict_v6_git_boundary:1357–1372`. Đưa từng ca qua bind, host claim, tích hợp, TESTING, review, complete. Index, mode và byte ngoài phạm vi nguyên vẹn; tree không nhận a/c, b giữ OID cũ. Đối chứng riêng trong `knowledge_candidate_integration`: stage plan hợp lệ, chụp baseline CLI trước khi biết P, bind → prepare → claim phải qua. Commit đúng byte/mode đã ghim trước claim vẫn qua; đổi riêng byte hoặc mode của plan thì bị từ chối.
- **A1d** (`host_attempts=True`): file dirty có trước; riêng từng khoảng prepare→arm và arm→claim, sửa file khác hoặc commit ngoài quyền. Đỏ do so cả baseline. Claim, preseal, resolve phải qua, kể cả delta rỗng và failed; `actual_changed_paths` đúng receipt writer. Đối chứng HEAD rỗng qua; commit sạch **trong** phạm vi, đổi mode hay mất file làm cũ. Đổi HEAD sau provision vẫn bị CAS chặn. Writer tự thêm/sửa/xoá ngoài quyền, rename qua biên hay đổi gitlink thật bị từ chối trước tích hợp.
- **A1e** (`dispatch_assurance`): đổi `preexisting.txt` giữa prepare và bind; hiện bind từ chối. Bind và accept phải qua nếu writer chỉ sửa file được phép. Tách các ca sau bind: đổi riêng mode worktree, staged mode, OID gitlink, sửa ngoài quyền hay tráo baseline trong binding đều bị từ chối; gitlink không đổi qua. Giữ đối chứng frozen.
- **A1f** (`advisor_reconciliation_batch_c.mjs`): qua CLI reconcile rồi check; sửa ngoài danh sách vẫn đạt (hiện hash đổi), sửa file duyệt trả `workspace_changed_since_review`. `DIFF_REVIEW` không có danh sách và đủ bằng chứng vẫn pass kèm `file_freshness_not_checked_no_approved_paths` trong `coverage_warnings` (hiện thiếu); sai report/transcript vẫn không qua.
- **A1g** (`knowledge_candidate_integration`): chạy với cả enabled và `not_enabled`. Mọi preflight thành công đều trả `snapshot_digest` của P và inputs hiện tại; không khai inputs vẫn có digest của P và đổi file trong P trước claim vẫn bị từ chối. Sau PRE, implementation đổi hợp lệ một input rồi TESTING trên bản mới phải qua. Với input ignored khớp glob, thay riêng byte, thêm match hoặc xoá match sau prepare trước claim, sau review-arm trước claim và sau review trước complete: từ chối vì khác mốc, khôi phục đúng thì qua. Hiện v2 bỏ qua ignored. Không khai input: nhiễu đó không chặn. Lặp đối chứng tên literal của A2c ở prepare → claim. Riêng enabled: nguồn đã sửa từ lượt trước + lượt cuối chỉ ghi test + nhiễu ngoài quyền: thiếu đúng doc nguồn đưa về REMEDIATION, không đòi doc khác.
- **A1-T5 · chỉ khi duyệt T5.** Sau TESTING accepted, trước `prepare(review=True)` sửa file nguồn đã duyệt nhưng giữ nguyên tập file đổi. Hiện vẫn tạo readiness; phải từ chối, không tự chuyển trạng thái hay chạy lại TESTING. Khôi phục đúng snapshot rồi thử lại phải qua. Lặp với input ignored. Đối chứng chỉ sửa ngoài phạm vi thì qua; giữ luồng knowledge tắt, POST revision, sửa doc rồi TESTING lại và advisor checkpoint.

### A2 · PRE có tên

- **A2a** (`tester_stage:1451–1478`): U1 có `scope=[DELIVERY_SCOPE]`, thiếu inputs; sau close chỉ thêm file ignored không liên quan, open chọn U2, không phải U1 như hiện tại (hash toàn cây).
- **A2b** (`knowledge_candidate_integration:534–539,843–903,5652–5658,5811–5847`): `_pre_probe_run(..., host_attempts=True)` với U1 ghi `tests/test_refund.py`, U2 ghi `tests/test_second.py`, không khai inputs. Hai `settle_pre` thật, mỗi lần đúng scope. Aggregate và `baseline_ready` qua, không mở lại U1; hiện `written` loại U1 cả ở `pre_effective` và exit.
- **A2c**: đặt trực tiếp `unit["inputs"]=[]` vì `_unit` bỏ list rỗng. Đổi riêng file của U1 sau close → U1 occurrence 2 cùng slot; hiện hash danh sách rỗng không đổi. Với `test_write_scope` chỉ có `tests/test_[ab].py`, đổi `tests/test_a.py` ngoài phạm vi không làm cũ; đổi chính `tests/test_[ab].py` thì làm cũ.
- **A2d**: U1 khai file U2 làm input, U2 tích hợp thay đổi → chỉ U1 mở lại. Tách thêm/xoá/rename match glob ignored, marker không khớp, input chỉ đọc không cho ghi. Đây là đối chứng cho lỗi bỏ luôn inputs.
- **A2e**: như A2b, khôi phục file U2 đúng trạng thái trước lần ghi rồi open. U1 vẫn đủ, U2 cần chạy lại vì file của nó đổi; hiện `written` vẫn ép U1 dù byte đã trả về. Giữ skip, retry, thứ tự và replay sau đổi checkout.

### A3 · TESTING cuối

- **A3a** (`knowledge_activation`): pass đủ ca, conclusion, nguồn, log thật và `executed` qua. Đổi một ca thành `reused` kèm `origin_evidence_ref` đọc được, `validity_rationale` không rỗng → từ chối, hiện `verify_final_report:343–346` nhận.
- **A3b**: plan chính thức, chỉ đổi `decisions[].mode` sang `reuse`, report vẫn `executed` → từ chối, hiện `:264–277` bỏ qua quyết định. Giữ từ chối draft, thiếu mode ở quan sát và sai cycle; failed hỗn hợp, blocked không quan sát giữ đúng phân loại.
- **A3c và A3d** (`dispatch_assurance`): từ fixture chạy mới hợp lệ, kiểm độc lập **prepare và accept**. Prepare với quyết định `reuse` phải bị từ chối (`:303` đang nhận). Lần khác prepare `execute`, bind đúng rồi accept pass `reused` hoặc thiếu mode phải bị từ chối (`:400–402` chưa xét mode). Đối chứng `execute` → `executed` qua cả hai, sau sửa phải chạy lại.

```bash
for f in knowledge_scope knowledge_candidate_integration tester_stage knowledge_activation dispatch_assurance; do python -B -m unittest discover -s .agents/tests -p "test_${f}.py" -k test_s4_ -v; done
node --test --test-name-pattern="^S4 " .agents/tests/test_advisor_reconciliation_batch_c.mjs
```

## B — Hồi quy đích trên bản cuối

Mỗi cặp dưới đây chạy `python -B -m unittest discover -s .agents/tests -p "test_<file>.py" -k <chuỗi> -v` một lần **cho từng chuỗi**. Chuỗi là substring của tên đã có, không phải regex. Ghi số ca, exit, lý do skip và bằng chứng từng nhóm.

| File | Chuỗi `-k` |
|---|---|
| `check_knowledge_targets` | `existing_registry_`, `bad_evidence`, `approved_bootstrap`, `revision_`, `scope_drift`, `pinned_mode_drift`, `strict_delta`, `dirty_deletion` |
| `knowledge_candidate_integration` | `test_s6_`, `test_s3_rearm_`, `test_p2_v003_named_pre`, `test_pre_o_012_`, `test_pre_o_014_`, `test_final_quarantined_skip_`, `test_final_one_named_pre_` |
| `knowledge_recovery` | `test_s6_`, `test_s3_rearm_` |
| `knowledge_worktree` | `test_p1_v009_` |
| `tester_stage` | `test_p2_v014_`, `test_s3_replace_named_pre_` |
| `knowledge_core` | `test_p1_v011_`, `test_w02_capture_` |
| `knowledge_scope` | `test_kgf_`, `test_staged_only_`, `test_sparse_and_hidden_` |

Kiểm N1 review thiếu completion, N2 debt hẹp và union đầy đủ (`knowledge_recovery:2300,2343,2386`), N3 giữ code đã bàn giao (`knowledge_candidate_integration:2144`). Bắt buộc kiểm file staged ngoài quyền còn đúng mode/OID và bytes, cả sau retry; commit chỉ chứa delta đã kiểm. Test mới không thay ca âm cũ.

## C — Host, kiểm kê và kích thước

Main chạy `node --check .agents/scripts/advisor-reconcile.mjs` và `node --check .agents/scripts/advisor-reconciliation-enforcement.mjs`, mở OMP mới, ghi bằng chứng host sẵn sàng. Sau khởi động:

```bash
python -B .agents/scripts/knowledge_inventory.py --inventory --root .
python -B -m unittest discover -s .agents/tests -p test_dispatch_assurance.py -v
python -B -m unittest discover -s .agents/tests -p test_pre_report_diagnostics.py -v
node --test .agents/tests/test_advisor_reconciliation_batch_c.mjs .agents/tests/test_advisor_reconciliation_stage2.mjs .agents/tests/test_advisor_reconciliation_f3.mjs
git diff --numstat f9a514d -- .agents/scripts
```

Đếm tổng dòng xoá lớn hơn thêm, không tính test. Inventory `complete:true`, `unsettled:false` ở checkout và `--root` trỏ tới bản sao riêng bảy CANCELLED có phép; chưa có bản sao thì báo thiếu và hỏi miễn riêng bước 5, không suy từ bước 4. Không đọc sâu hoặc sửa bản gốc. Kiểm không còn import/caller/cache trong mã, cấu hình, CI và hướng dẫn đang dùng. Không đếm ví dụ lưu trữ. Reviewer độc lập kiểm §2, staged và phần đụng S2.

## D — Suite đầy đủ và CI

Chỉ nhận log chạy mới đúng bản cuối. Khi CI chưa có, chạy local bằng lệnh B bỏ `-k`, Node dùng `node --test <file>`, không coi nhóm nhỏ thay toàn file. Ghi rõ phần chưa chạy. Không gửi PR hay merge nếu chưa được phép.

- `agent-contracts.yml:34–71` job `validate`: `python -B .agents/scripts/<tên>.py` với `validate_agent_contracts`, `validate_workflow_contracts`, `validate_test_scope_selector`, `validate_runtime_state`, `audit_runtime_compatibility`; `python -B .agents/scripts/check_result_contract.py --validate-registry --root .`. Full `knowledge_{candidate_routing,documentation,smoke_setup,bootstrap,scope,plan_controls,core,recovery,crash_recovery,round2}`, `runtime_state_publication`, Node `knowledge_core_task_guard`, `knowledge_scope_autoconfirm`.
- `default-activation:73–87` đủ 4 shard `knowledge_default_activation`; `candidate-integration:212–226` đủ 3 shard `knowledge_candidate_integration`. Giữ canary Windows `windows-knowledge-publication:228–253` và hook Node, không coi canary là full.
- `unit:116–210` full advisor Node và runtime, `contract_validators`, `planning_artifacts`, PRE partition, `runtime_state_schema`, `tester_stage`, `build_test_execution_plan`, `contract_fingerprints`, `check_result_contract`, `check_knowledge_targets`, `knowledge_{delivery,runtime,activation,worktree}`, `audit_knowledge`, `test_scope_shadow`, `resolve_knowledge_context`, `select_optional_context`, `accept_context_handoff`, `test_scope_selector_contract`, `scoped*`, `workflow_lifecycle_smoke`. `inventory_cr010_vectors` qua recovery và tester_stage.
- `lifecycle-diagnostics:100–114` chỉ chạy chọn lọc, đặc biệt `test_pre_report_diagnostics.py -k vp` và builder `-k vp016`. **Phải chạy nguyên file diagnostics và dispatch_assurance ở C**, không suy từ trạng thái xanh của CI. Khi sửa sau kiểm chứng, chạy lại trên code cuối, gồm các ca từng phát hiện lỗi.
