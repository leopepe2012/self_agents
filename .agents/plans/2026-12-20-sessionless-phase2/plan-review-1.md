## Verdict: `reconsider`

Giữ nguyên design 4.3 + W4. Có **4 blocker ở plan thực thi**, không cần mở lại quyết định kiến trúc.

### B1 — Shadow không thực thi được PRE và verification theo guard đang cài

**TASK-001/005/013, VP-001–018** — `tasks.md:3,27–32`, `verification-plan.md:85–92`.

- **Fact:** Shadow không có workflow claim; ngoại lệ bash chỉ dành cho tài liệu trong package (`progress.md:10–11`). Guard hiện tại tách `tester:test-edit` và `tester:verify`, cấm shell của child có grant; mỗi grant chỉ dùng cho một dispatch (`.agents/scripts/knowledge-scope-guard.mjs:202–203,337–343,427–439`).
- **Fact:** `verification()` chỉ nhận file test chính xác, selector và validator `validate_*.py` (`:20,145–174`). Không nhận `unittest discover -s … -p …`, `PYTHONPATH=…` + dotted IDs, `audit_runtime_compatibility.py` hoặc `check_result_contract.py` như plan. Grant production cũng không cho child chạy `py_compile`/`node --check`.
- **Inference:** Không thể dùng chính W2 để giải quyết PRE/A20 vì W2 thuộc B, OMP hiện tại vẫn giữ guard cũ. Một dispatch vừa sửa test vừa đo baseline cũng không khả thi.
- **Sửa:** Chốt đường thực thi shadow trước PRE: tách dispatch edit/verify, chuyển selector sang argv được guard hiện tại chấp nhận, chỉ rõ runner có thẩm quyền cho phần còn lại và compile. Nếu cần ngoại lệ môi trường, xin user duyệt minh thị; không coi bash ngoài package đã được phép.

### B2 — Đợt A xóa appendix nhưng bỏ sót contract bắt buộc

**CHG-005/006, TASK-004, VP-003** — `implementation-plan.md:12–13`, `tasks.md:12`.

- **Fact:** `.agents/orchestration/contracts/ADVISOR_RECONCILIATION.md:66,124,129` còn mô tả enforce/legacy và link trực tiếp `RUNTIME_APPENDIX_S.md`. File này không có trong scope ghi A hoặc B.
- **Fact:** `.agents/scripts/validate_workflow_contracts.py:928–948,967–973` duyệt mọi contract Markdown và `fail()` khi link đích không tồn tại. CI chạy validator tại `.github/workflows/agent-contracts.yml:37`.
- **Inference:** A20 không thể xanh sau khi xóa appendix theo scope hiện tại.
- **Sửa:** Thêm contract advisor vào CHG-006 và TASK-004; chuyển sang checkpoint-only, bỏ link S trước khi xóa. Đồng thời chuyển phần domain còn mô tả helper bị xóa ở `knowledge-intent-binding.md:45`, `tester-report-validation.md:41` từ B sang A.

### B3 — Thiếu scope tester A cho assertion inventory bị cutover

**PRE-O-004/005, TASK-001/003, VP-003** — `verification-plan.md:61–62,71–73`, `tasks.md:27,29`.

- **Fact:** `.agents/tests/test_knowledge_round2.py:1094–1101,1217–1249` tạo và bắt buộc inventory nhận `correction_boundary` và `correction_claim`. Reader hiện tại đọc hai field ở `.agents/scripts/knowledge_runtime.py:542–543`.
- **Fact:** CHG-002 bỏ reader correction/profile trong A; `test_knowledge_round2.py` chỉ được ghi trong B03/B05, patch B không vào tree A. CI A vẫn chạy file này trên Linux và Windows (`agent-contracts.yml:66,254`).
- **Inference:** Hoặc A giữ reader đã quyết định bỏ, hoặc assertion cũ làm A20 đỏ.
- **Sửa:** Thêm unit tester A riêng cho inventory, chuyển assertion generic và bỏ hai expectation correction; giữ thay đổi `DEFERRED`/fence/projection ở B. Pin lại preimage B03/B05 trên test A đã chuyển.

### B4 — Thiếu scope tester B cho các assertion chỉ đúng ở A

**PRE-O-012/015/020, CHG-008/010/015–016, VP-018** — `verification-plan.md:69–77,87,91`, `tasks.md:27–32`.

- **Fact:** `.agents/tests/test_contract_validators.py:303,315–317` kiểm trực tiếp nội dung `RUNTIME_APPENDIX_RECOVERY.md`. A phải giữ recovery generic; B xóa file và thay bằng `RUNTIME_RECOVERY_CORRECTION.md`.
- **Fact:** `.agents/tests/test_knowledge_default_activation.py:172–199` dùng `transition-publish` để cancel, còn B chuyển sang action `cancel` riêng. Hai file trên chỉ được ghi trong A05/A01, không có unit B nào sở hữu chúng. TASK-013 cũng không cấp path ghi.
- **Inference:** Không có bước tester được phân quyền để chuyển các assertion này đúng thời điểm. Chuyển sớm làm sai A; giữ nguyên có thể làm final CI đỏ hoặc buộc giữ đường cũ.
- **Sửa:** Thêm unit tester B chuyển recovery contract và cancel fixture, có selector riêng. Gắn luôn migration assertion slot cũ ở `.agents/tests/test_knowledge_core.py:1003–1039,1182–1210` vào B01/B09 thay vì chỉ nói đổi expectation trong A1. Ghi rõ task tester tái áp patch B sau A20 với scope và fingerprint riêng, không giao implementer.

### Minor / để implementer

- Mapping §12 có đủ nhãn 1–34, 32a/b; chưa thấy lệch W4 hay vòng dependency giữa các TASK.
- Các selector hiện hữu A1/A2 kiểm tra tĩnh có tên tương ứng. `p2_vNNN` được ghi rõ là selector mới, không phải claim đã tồn tại.
- B04/B05 cao nhất về tải: tách race/cancel khỏi Git crash, inventory khỏi corruption nếu cần. Không coi số scenario con là vi phạm tự động vì user cho phép tiêu chí **hoặc** ≤3 file.
- CI cho commit A cần xác định ai cung cấp run cùng tree: workflow chỉ trigger push `main`, PR vào `main` hoặc manual (`agent-contracts.yml:3–22`); không tự push.
- Chưa chạy test, validator hay thay đổi file; CodeGraph bị guard read-only từ chối, đối chiếu bằng đọc source và tìm chuỗi trực tiếp.

### Câu hỏi user

Chỉ cần nếu không tìm được runner phù hợp B1: **User có duyệt môi trường thực thi shadow riêng, vẫn giữ implementer/tester đúng ownership và không dùng runtime thật, để chạy các lệnh guard hiện tại không hỗ trợ không?**

```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/self_agents
  runtime: omp
  resolved_model: openai-codex/gpt-6.3-astra
  authoritative_gate: .codex/AGENTS.md
  bootstrap_gate_path: not_injected
  bootstrap_gate_sha256: not_injected
  role_instruction: .agents/agent_instructions/thinker.md
  nested_instruction_paths: []
  skills_loaded: [using-superpowers]
```