---
name: build-rest-api
description: Use when the user asks to create, design, scaffold, or fix a Spring Boot REST API in the iLMS backend — including Controller, Service, Repository, DTO, Entity, CRUD operations, validation, or JPA/native query organization. Always apply the base-convention skill alongside this one.
---

# Spring Boot REST API Skill

Always read and apply `.claude/skills/base-convention/SKILL.md` before producing code.

## When to use

- Create a REST API
- Implement CRUD operations
- Fix controller / service issues
- Design an API structure

## When NOT to use

- UI / frontend tasks
- DevOps / deployment
- Non-Java backend

## Workflow

1. Identify entity and fields
2. Create Entity class
3. Create DTO (request/response)
4. Create Repository (`JpaRepository`)
5. Create Service layer
6. Create Controller
7. Add validation
8. Add exception handling
9. Return standardized response
10. Add JavaDoc and maintainability comments

## Rules

### Architecture

- Controller → Service → Repository
- No business logic in Controller
- Service handles logic

### DTO

- Always use DTO
- Separate request / response DTO
- Do not expose Entity

### Validation

- Use `@NotNull`, `@NotBlank`, `@Size`, `@Min`, `@Max` and basic validation annotations in request DTO instead of moving to service layer
- Validate business rules in service layer

### Database

- Use JPA (Hibernate)
- Avoid N+1 query problem
- Prefer native query for complex logic when needed
- Không viết query multi-line trực tiếp trong `@Query` của repository.
- Khi repository cần `@Query`, đặt query trong class constant thuộc package `com.ilms.common.sql`.
- Tên class query dùng format `SQL{{Feature}}`, ví dụ `SQLUser`, `SQLUserRole`, `SQLCourse`.
- Tên constant dùng UPPER_SNAKE_CASE theo mục đích query, ví dụ `GET_PAGE_ADMIN_USERS`, `FIND_PERMISSION_CODES_BY_USER_ID`.
- Repository chỉ import class SQL tương ứng và tham chiếu constant: `@Query(value = SQLUser.GET_PAGE_ADMIN_USERS, nativeQuery = true)`.
- Với query phân trang native, `value` và `countQuery` đều phải là constant trong cùng class SQL.
- Chỉ viết JPQL/native query inline trong repository nếu query là một dòng rất ngắn và không có khả năng tái sử dụng; nếu query có join, filter động, projection, `GROUP BY`, `ORDER BY`, hoặc nhiều hơn một dòng thì bắt buộc tách ra class `SQL{{Feature}}`.
- Sử dụng placeholder `{h-schema}` thay vì hard-code schema name hay bỏ qua schema name.

#### Native query format

- Các query trong class `SQL{{Feature}}` nên ưu tiên viết native SQL khi có join, filter động, pagination, projection, custom PostgreSQL enum/type, hoặc logic version/latest.
- Query trong class `SQL{{Feature}}` phải dùng tên bảng/cột database thật, không dùng entity name hoặc Java field name kiểu JPQL.
- Repository dùng native SQL phải khai báo rõ `nativeQuery = true`.
- Khi native query trả entity, dùng format `SELECT alias.* FROM {h-schema}table_name alias` để Hibernate map đủ cột về entity.
- Với native query phân trang, `value` và `countQuery` phải cùng bộ filter, cùng tên param, và `countQuery` dùng `SELECT COUNT(*)`.
- Mọi placeholder trong query phải khớp chính xác với `@Param` ở repository; kiểm tra kỹ khác biệt camelCase/snake_case và tên param bị thiếu/thừa.
- Với nullable params trong PostgreSQL native query, ưu tiên null-check có cast rõ kiểu để tránh lỗi infer type, ví dụ `CAST(:keyword AS text) IS NULL`.
- Với filter text, dùng format: `CAST(:keyword AS text) IS NULL OR LOWER(column_name) LIKE LOWER(CONCAT('%', CAST(:keyword AS text), '%'))`.
- Với PostgreSQL enum / custom type, repository nhận param dạng `String`, service convert enum bằng `value.name()`, query cast rõ DB type, ví dụ `column_name = CAST(CAST(:status AS text) AS {h-schema}course_status)`.
- Với native query dùng `Pageable`, chỉ cho phép sort field tương thích với query/table alias hoặc map sort input sang database column trước khi gọi repository.
- Không đặt JPQL vào class `SQL{{Feature}}`; nếu bắt buộc dùng JPQL ngắn, đặt inline trong repository và chỉ dùng cho query một dòng đơn giản.

#### Paging repository — bắt buộc dùng interface projection

- Mọi repository method có `Pageable` (phân trang) **không được** trả `Page<Entity>`. Lý do: Spring Data append `ORDER BY <sortProperty>` dựa theo tên Java field, trong khi native query trả column name dạng snake_case — mismatch gây runtime error.
- Thay bằng **Spring Data interface projection** — standalone interface file, đặt trong package `com.ilms.dto.projection.{module}/`, đặt tên theo convention `I{Name}Projection` với prefix `I`:

  ```java
  // Trong dto/projection/enrollment/IEnrollmentSearchProjection.java
  package com.ilms.dto.projection.enrollment;

  public interface IEnrollmentSearchProjection {
      Long getId();
      String getEnrollmentStatus();   // enum field → String; service gọi EnrollmentStatus.valueOf(...)
      LocalDate getLastStreakDate();  // date column → LocalDate (không phải LocalDateTime)
      // ... các getter khác
  }

  // Trong UserCourseEnrollmentRepository.java
  @Query(value = SQLEnrollment.SEARCH_ENROLLMENTS, countQuery = SQLEnrollment.SEARCH_ENROLLMENTS_COUNT, nativeQuery = true)
  Page<IEnrollmentSearchProjection> searchEnrollments(..., Pageable pageable);
  ```

- **Quy tắc alias SQL — QUAN TRỌNG**: khi native query trả projection interface, **alias trong SQL phải là camelCase và khớp chính xác với tên getter (bỏ prefix `get`)**. Spring Data map alias → getter theo tên ký tự, không convert case.
  - `course_original_id AS courseOriginalId` → map vào `getCourseOriginalId()` ✓
  - `COUNT(*) AS enrollmentCount` → map vào `getEnrollmentCount()` ✓
  - `course_original_id AS course_original_id` → **không map** được vào `getCourseOriginalId()` ✗
  - `max_enrollments AS getMaxEnrollments` → **sai** — alias không được có prefix `get` ✗

  **Ví dụ đúng:**
  ```sql
  -- SQLEnrollment.java
  SELECT e.course_original_id AS courseOriginalId, COUNT(*) AS enrollmentCount
  FROM {h-schema}user_course_enrollments e
  GROUP BY e.course_original_id
  ```
  ```java
  // IEnrollmentCountByCourseProjection.java
  Long getCourseOriginalId();
  Long getEnrollmentCount();
  ```

  **Ngoại lệ `SELECT alias.*`**: với query `SELECT c.* FROM {h-schema}courses c` (trả entity fields), Spring Data map theo tên cột thật của bảng (snake_case) sang getter camelCase tự động — không cần alias thủ công.

- **Enum fields**: khai báo getter trả `String`, **không** trả enum type. Service convert bằng `Enum.valueOf(p.getFieldName())` với null-check nếu cần.
- **Nếu service không cần query thứ cấp** (không load entity phụ, không join thêm sau khi lấy page), trả thẳng `Page<Projection>` từ service và map trong `.map(this::toListRespFromProjection)`. Đặt tên method mapper là `toListRespFromProjection` để phân biệt với `toListResp(Entity)` dùng cho các flow không phân trang.
- **Ngoại lệ chấp nhận giữ `Page<Entity>`**: entity có field `Map<String, Object>` với `@JdbcTypeCode(SqlTypes.JSON)` (JSONB) — Spring Data projection không tự deserialize kiểu phức tạp này. Trong trường hợp đó, service cần strip sort trước khi gọi repository để tránh mismatch.

### API

- Use RESTful naming standard
- Use proper HTTP status codes

## Output format

- Provide full code (Controller, Service, Repository, DTO, Entity)
- Split service layer file by functionality if needed
- Separate each file clearly
- Use proper package structure

See `references/conventions.md` for package layout and naming.

## Example

CommissionPolicy: CRUD chính sách hoa hồng

Output:

- `CommissionPolicyController.java`
- `CommissionPolicyService.java`
- `CommissionPolicyRepository.java`
- `CommissionPolicyReqDTO.java` — request DTO cho tạo/chỉnh sửa chính sách
- `CommissionPolicyListDTO.java` — DTO cho list/page chính sách
- `CommissionPolicy.java` — Entity