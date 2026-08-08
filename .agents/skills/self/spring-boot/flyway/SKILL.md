---
name: flyway
description: Use when the user asks to write, create, or modify a Flyway SQL migration for the iLMS backend database — schema changes, new tables/indexes, column additions, enum/type changes, or data migration. Always apply the base-convention skill alongside this one.
---

# Flyway Migration Skill

Always read and apply `.claude/skills/base-convention/SKILL.md` before producing SQL.

## When to use

- Tạo các file Flyway `.sql` để chạy migration các thay đổi vào database khi build và run ứng dụng.

## Architecture

- File `.sql` có các version tăng dần.
- Mỗi file Flyway cần có comment chức năng theo block query.
- Các hành động `create` các object trong database cần kiểm tra `IF EXISTS`; với các table, idx tạo mới lần đầu thì cần thêm `DROP` query đi kèm để rerun-safe.
- Các table đều có mapping tương ứng với `entity` trên Java — tham khảo entity để đảm bảo đồng bộ schema, kiểu dữ liệu, và tên cột mapping.
- Schema mặc định của project là `vnpt_ilms`. Mọi DDL phải qualify schema (`vnpt_ilms.<object>`).

## Rules

### File naming và versioning

- Các file Flyway không được trùng version.
- Các file Flyway được lưu vào folder `src/main/resources/db/migration`.
- Khi schema chưa được deploy (chưa chạy production), có thể sửa trực tiếp file migration hiện có thay vì tạo file mới. Trước khi sửa, **xác nhận với user** rằng migration chưa chạy ở môi trường nào khác (kiểm tra `flyway_schema_history` ở dev/staging) — sửa file đã chạy sẽ gây checksum mismatch.

### Naming convention cho object

| Object | Pattern | Ví dụ |
|---|---|---|
| Table | snake_case, số nhiều | `courses`, `exam_test_questions` |
| Primary key | `id` (BIGSERIAL) | |
| Foreign key column | `<ref_table_singular>_id` | `course_id`, `lesson_id` |
| Index | `idx_<table>_<columns>` | `idx_courses_status`, `idx_lessons_chapter_id` |
| Unique constraint | `uk_<table>_<columns>` hoặc `uq_<table>_<columns>` | `uk_course_tags`, `uk_lesson_questions` |
| Check constraint | `chk_<table>_<rule>` hoặc `chk_<rule>` | `chk_course_version`, `chk_passing_score` |
| Foreign key constraint | `fk_<table>_<ref_table>` | `fk_chapters_courses` (nếu add FK) |
| Enum / custom type | snake_case | `course_status`, `lesson_content_type` |

### Block-comment template

Mỗi file migration bắt buộc có header và comment block-by-block:

```sql
-- =============================================================================
-- MIGRATION V{N} — <Tên ngắn>
-- Mô tả      : <Mục đích nghiệp vụ, không lặp lại code>
-- Phụ thuộc  : <V đi trước có ràng buộc, ví dụ V1 (enum types), V3 (lessons)>
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Bảng: <table_name>
-- <Mô tả vai trò bảng + các cột non-trivial>
-- -----------------------------------------------------------------------------
DROP TABLE IF EXISTS vnpt_ilms.<table_name> CASCADE;
CREATE TABLE vnpt_ilms.<table_name> ( ... );

-- COMMENT ON TABLE + COMMENT ON COLUMN cho mọi cột (tiếng Việt)

DROP INDEX IF EXISTS vnpt_ilms.idx_<table>_<col>;
CREATE INDEX idx_<table>_<col> ON vnpt_ilms.<table_name>(<col>);
```

### Rerun-safety

- `CREATE TABLE`: kèm `DROP TABLE IF EXISTS ... CASCADE` ở trên.
- `CREATE INDEX`: kèm `DROP INDEX IF EXISTS ... ;` ở trên.
- `ALTER TABLE ADD COLUMN`: dùng `ADD COLUMN IF NOT EXISTS`.
- `CREATE TYPE` (enum): dùng `DO $$ BEGIN ... EXCEPTION WHEN duplicate_object THEN null; END $$;` pattern hoặc check `pg_type`.
- `ALTER TYPE ADD VALUE`: PostgreSQL 12+ hỗ trợ `ADD VALUE IF NOT EXISTS`.

### Data migration

- Khi thêm `NOT NULL` column vào bảng có sẵn dữ liệu, dùng 3 bước trong cùng file:
  1. `ADD COLUMN ... NULL` + `DEFAULT <giá trị tạm>` nếu có.
  2. `UPDATE` backfill dữ liệu cho row cũ (qua subquery / join nếu cần).
  3. `ALTER COLUMN ... SET NOT NULL` + optionally drop default.
- Backfill nên có comment `-- Backfill <lý do>` để reviewer biết block này không phải DDL bình thường.
- Backfill `UPDATE` bulk: cân nhắc dùng `WHERE` filter rõ ràng để tránh full-table update không cần thiết.
- Không bao giờ `DELETE` dữ liệu trong migration — chỉ archive/soft-delete bằng cờ.

### Comments

- `COMMENT ON TABLE` và `COMMENT ON COLUMN` bắt buộc cho mọi bảng/cột mới — viết tiếng Việt, mô tả nghiệp vụ (không lặp lại tên cột).
- Inline `--` comment cuối dòng dùng cho các cột non-trivial (default đặc biệt, ràng buộc nghiệp vụ).

### Schema và Hibernate

- Trong native query của repository, dùng placeholder `{h-schema}` thay vì hard-code `vnpt_ilms` — Hibernate sẽ resolve theo config.
- Trong file Flyway thì hard-code `vnpt_ilms.<object>` (vì Flyway chạy raw SQL).

## Output format

```
V{max_current_version + 0.1 hoặc + 1}_{Ngày tạo}_{Tên file flyway}.sql
```

Ví dụ: `V4.1__20260523__add_question_versioning.sql`

- Sử dụng `+ 0.1` (sub-version) cho các thay đổi nhỏ thuộc cùng module (vd: thêm cột vào bảng vừa tạo).
- Sử dụng `+ 1` (major) cho module mới.
- Phần `{Ngày tạo}` định dạng `YYYYMMDD`.
- Tên file viết snake_case, mô tả ngắn hành động (`add_<cột>`, `create_<bảng>`, `alter_<bảng>_<thay_đổi>`).

## Example checklist trước khi commit migration

1. [ ] Version chưa trùng với file hiện có (kiểm tra cả file mới nhất trên `master`).
2. [ ] Header block-comment đầy đủ (mô tả, phụ thuộc).
3. [ ] Mọi bảng/cột có `COMMENT ON`.
4. [ ] Mọi `CREATE` có `DROP IF EXISTS` đi kèm (trừ enum/type cần pattern khác).
5. [ ] Naming theo convention (`idx_*`, `chk_*`, `uk_*`, `fk_*`).
6. [ ] Mapping đồng bộ với entity Java (column name, kiểu, nullable).
7. [ ] Nếu có `NOT NULL` mới trên bảng cũ → có backfill 3 bước.
8. [ ] Schema qualifier `vnpt_ilms.` áp dụng cho mọi object DDL.
