# Review độc lập lượt 4 — Phase 2

**Verdict: `reconsider` — giữ kiến trúc, còn một blocker hẹp về recovery trong U5.**

Bản nháp 4 đã hội tụ phần lớn các vấn đề. Bỏ OC16 là đúng với quyết định mới, đóng B12 và không phá U1. Không cần mở lại các quyết định user.

Đã đọc bản nháp 4 và đối chiếu với `progress.md`, ba review trước, Phase 1 và source liên quan. SHA-256 `77b7f105…09ea` theo orchestrator và `progress.md`, chưa tự tính lại.

## 1. Trạng thái finding

`closed` ở đây nghĩa là đủ ở mức thiết kế, không phải đã kiểm chứng implementation.

| ID | Trạng thái | Design v4 | Nhận xét |
|---|---|---|---|
| B10 | closed | §4.4, §12.1–6 | Settlement hiệu lực, lineage, remediation nhiều receipt và replay. |
| B11 | closed | §5.1–5.4, §12.7,27 | Receipt ↔ delivery, cùng CAS, rewind gồm phase tạo target. |
| B12 | closed | §6.3–6.5, §12.21–22 | Bỏ OC16; giữ blanket gate trước terminal. |
| B13 | **partial** | §6.6, §7, §12.31 | Anchor giải quyết chain hỏng; pending effect không xác định còn thiếu đường settle. |
| M17 | closed | §4.2, §12.9–10 | Generation, occurrence nội phase, giữ head fresh và ngân sách. |
| M18 | closed | §4.4, §12.3–4 | Remediation có authority riêng, đúng role, path và lineage. |
| M19 | closed | §6.6, §12.23 | Tách nghĩa vụ writer/drift; giữ điều kiện host đã thoát. |
| M20 | closed | §8, §12.28–29 | Observation sau delta, stale không phải Git withdrawal, PRE rỗng vẫn cần tester. |
| M21 | closed | §4.2, §12.11 | Chặn auto-retry ngay sau no-start; có điều kiện mở lại khả thi. |
| B6 | closed | §4.3–4.4 | Phân biệt pending, non-delivery và remediation. |
| B8 | closed | §4.2, §8 | Work identity bền qua re-entry và stale nội phase. |
| M10 | closed | §6.3–6.5, §9 | Grant theo phạm vi đã thu gọn; V1 rõ ràng. |
| M11 | **partial** | §6.6, §7 | Maintenance thông thường đủ; còn trường hợp B13. |
| M12 | closed | §4.5, §5.4 | Tổng thứ tự, cutoff, atomic group và phase rewind. |
| M13 | **partial** | §7 | Quarantine và anchor đủ cho replay; còn B13. |
| M14 | closed | §8 | Freshness, retained Git effect, skip và zero-obligation. |
| B1 | closed | §6.1–6.5, §7 | Cancel có đường riêng, kể cả degraded control trong U5. |
| B2 | closed | §4.4, §5.3 | Không tự tạo delivery; remediation có settlement. |
| B3 | closed | §6.3–6.6 | Không coi worktree là sandbox; bảo vệ writer còn sống. |
| B4 | closed | §5.1–5.4 | Không replace trực tiếp; kiểm tra frontier và rewind. |
| B5 | **partial** | §7 | Còn trường hợp B13. |
| M1 | **partial** | §6.5–6.6, §7 | Phân loại inventory đủ; control bất định có thể tồn tại vĩnh viễn. |
| M3 | closed | §4.5, §5.4 | Seal/use và cutoff có thứ tự xác định. |
| M4, m2 | closed | §4.2 | Identity, spend, grant và pre-start thống nhất. |
| M5 | closed | §8 | PRE tuần tự, aggregate, freshness và manifest rỗng. |
| A7 | closed | §6.3–6.6, §12.22–23 | Writer fence theo tài nguyên; release theo nguyên nhân. |
| A12 | closed | §4.4, §12.3–4 | Remediation vượt đúng debt được duyệt. |
| A13 | **partial** | §7, §12.30–31 | Còn B13. |
| A14 | closed | §4.2, §8, §12.28 | Stale nội phase không tự revert delta. |
| A16, A17 | closed | §4.2, §12.9–11 | No-start và ngân sách qua occurrence. |
| A18 | closed | §6.5–6.6, §12.24 | Legacy terminal sạch control không chặn. |

Không có finding cũ hoàn toàn `open`. Các mục `partial` cùng quy về **một** vấn đề bên dưới.

## 2. Blocker còn lại — B13: pending effect bất định chưa có đường kết thúc

**§6.2b, §6.5–6.6, §7, §12.31; U5, P2-S2.**

**Fact — design:**

- §7 cho phép cancel bằng recovery anchor khi operation chain/journal/marker hỏng. Nếu chưa xác định được effect nhưng biết các path, giữ reservation và đặt fence.
- §6.5 vẫn coi pending effect chưa ghi nhận là live control.
- §6.6 chỉ cho ghi nhận pending effect theo §6.2b, vốn cần marker chứng minh effect đã xảy ra. Hai nguyên nhân release được định nghĩa là `writer_alive_or_unknown` và `checkout_drift`.
- §12.31 dừng ở việc đặt fence, chưa có kết quả cuối cho reservation bất định.

**Fact — code hiện tại:**

- `.agents/scripts/knowledge_operations.py:345–357,1171–1177`: pending publication tiếp tục chặn cho tới khi được reconcile đúng.
- `.agents/scripts/knowledge_snapshot.py:694–702`: marker và intent không khớp dẫn tới pending, không tự suy diễn đã integrate.

**[Inference]** Workflow còn identity, CAS preimage, reservation và danh sách path xác định; publisher đã thoát nhưng marker hỏng, ref đã thay đổi nên không thể chứng minh effect xảy ra hay chưa. Trường hợp này không thuộc điều kiện ngoài U5 mà §7 hiện nêu. Cancel thành công nhưng reservation vẫn sống. Release writer hoặc xử lý checkout drift không tự settle reservation; không còn business action sau terminal. Tài nguyên liên quan có thể bị chặn vĩnh viễn.

**Sửa tối thiểu:** bổ sung một disposition maintenance cho pending effect bất định nhưng xác định được tài nguyên:

1. Giữ nguyên reservation/provenance lịch sử, không giả định Git effect đã xảy ra hoặc chưa xảy ra.
2. Sau khi loại trừ publisher/writer còn khả năng thực hiện effect, cho user xác nhận baseline hiện tại trên đúng ref/path đã kiểm, dưới CAS và publication exclusion.
3. Ghi settlement bất biến, replay được cho reservation; không tạo delivery, không chạy lại Git, không release các nghĩa vụ fence khác.
4. Mở rộng §12.31 tới kết quả cuối: replay ổn định, conflict được gỡ sau khi mọi nghĩa vụ đã settle.

Nếu chủ đích là coi **mất khả năng xác định effect** đồng nghĩa mất control thiết yếu theo U5, cần ghi rõ ranh giới đó thay vì chỉ dùng điều kiện mất danh sách path. Không được âm thầm coi effect chưa xảy ra.

## 3. Xác nhận riêng B12 và U1

**B12 đóng bằng thu gọn phạm vi.** `.agents/scripts/knowledge-scope-guard.mjs:95–108` xác nhận blanket gate hiện hành và ngoại lệ cho chính workflow. §6.5 giữ cơ chế này trước terminal, nên không cần xây reservation đa host mới để hỗ trợ OC16.

**U1 vẫn được giữ:** sau cancel, §6.3–6.6 chặn đúng tài nguyên còn nguy cơ, cho phép việc không xung đột, không biến ref chỉ host publish thành fence toàn checkout. V1 là ngoại lệ có chủ ý. §12.21–23 phân biệt được hai thời điểm.

## 4. Để planner

- Schema, field, module, mapping consumer và phân loại P2-T4 theo §14.
- Tách hiệu lực nghiệp vụ của receipt khỏi provenance Git cần giữ để settle debt sau invalidation.
- Mapping `work_id`, occurrence, failure route và quy tắc không cấp lại ngân sách.
- Fingerprint PRE, selector, vector coverage và fixture zero-obligation.
- Canonicalization path, adapter mutation, grant revalidation và inventory legacy.
- Kiểm thử race, crash, replay, cùng CAS, nhiều nguyên nhân fence; §12.12 cần fixture writer đã an toàn, trường hợp còn sống theo §12.22.
- Coverage và CI độc lập cho cutover A.

## 5. Kết luận

**Chưa đủ để giao planner lập implementation-ready plan hoàn chỉnh**, chỉ vì B13 còn thiếu semantics kết thúc reservation bất định. Sau khi khép điểm này, không thấy lý do cần thêm một vòng mở rộng kiến trúc hoặc mở lại các quyết định đã chốt.

**Câu hỏi user:** Không có câu hỏi chính sách mới bắt buộc.

Phạm vi: chỉ đọc; không sửa file, chạy test hoặc truy cập runtime/snapshot. CodeGraph bị guard từ chối; đã đối chiếu source trực tiếp.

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
  skills_loaded: [using-superpowers, codebase-design]
```