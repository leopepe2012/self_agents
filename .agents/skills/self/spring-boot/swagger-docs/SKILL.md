---
name: swagger-docs
description: Use when the user adds/modifies a controller, DTO, or new module that needs to expose REST API documentation via Swagger/OpenAPI in the iLMS backend — including @Tag, @Operation, @Schema, @SecurityRequirement annotations, GroupedOpenApi grouping, and Swagger UI auth setup. Always apply the base-convention skill alongside this one.
---

# Swagger / OpenAPI Documenting Skill

Always read and apply `.claude/skills/base-convention/SKILL.md` before producing code.

## When to use

- Thêm/sửa controller, DTO, hoặc thêm module mới cần expose docs.
- Thay đổi grouping endpoint theo module trên Swagger UI.
- Cấu hình security scheme (bearer JWT) cho endpoint require auth.
- Review/improve mô tả API docs hiện có.

## When NOT to use

- Code generation client từ OpenAPI JSON (out of scope).
- Custom branding/CSS cho Swagger UI.
- Versioning v2/v3 endpoint mới chỉ thuần routing (xem `build-rest-api` skill).

## Architecture

- Stack: Spring Boot 3.2.5 + springdoc-openapi-starter-webmvc-ui 2.5.0.
- Config tập trung: `src/main/java/com/ilms/common/config/OpenApiConfig.java`.
- Tag name strings: `src/main/java/com/ilms/common/constant/SwaggerConstant.java` (không hard-code tag trong controller).
- UI URL: `http://<host>/<context-path>/swagger-ui/index.html` (default context-path là `/ilms`).
- Raw JSON per group: `http://<host>/<context-path>/v3/api-docs/<group-key>`.

## Rules

### Controller annotations

- Mọi `@RestController` BẮT BUỘC có:
  - `@Tag(name = "<vi-name>", description = SwaggerConstant.<KEY>)` — name tiếng Việt cho UI, description từ SwaggerConstant.
  - `@SecurityRequirement(name = "bearer")` ở class-level cho endpoint require auth. Bỏ nếu endpoint thực sự public (cần thêm `@SecurityRequirements({})` để override global).
- Mọi public method endpoint BẮT BUỘC có `@Operation(summary = "<mô tả 1 dòng>")`. Thêm `description` nếu logic phức tạp.
- `@ApiResponse` cho non-200 chỉ thêm khi business logic có response code lạ (vd: 202 Accepted, 207 Multi-Status). 4xx/5xx mặc định handle qua `ExceptionFactory` — không cần liệt kê.

### Request/Response DTO annotations

- Class-level: `@Schema(description = "<mô tả DTO>")`.
- Field-level: BẮT BUỘC `@Schema(description = "<ý nghĩa nghiệp vụ>", example = "<giá trị mẫu>")` cho mọi field public.
  - `example` ưu tiên giá trị realistic (vd: `101`, `"2026-05-25T09:00:00"`, `"DRAFT"`).
  - Enum field — không cần `example`, springdoc tự render dropdown.
- Validation annotation (`@NotNull`, `@NotBlank`, `@Size`, `@Min`, `@Max`) đã có sẵn message — không cần lặp lại trong `@Schema`.

### Hidden / Nullable fields

- Field nullable (vd: response marking trong take-view vs result-view): thêm `@JsonInclude(JsonInclude.Include.NON_NULL)` ở class-level → JSON không serialize khi null.
- Field cần ẩn hoàn toàn khỏi Swagger: `@Schema(hidden = true)` ở field hoặc `@Hidden` ở method/class.

### Bearer auth opt-out

- Endpoint public (vd: login, register, refresh): thêm `@SecurityRequirements({})` ở class hoặc method để remove lock icon.
- Mặc định `OpenApiConfig.customOpenAPI()` set global `addSecurityItem` → tất cả endpoint hiển thị 🔒 unless opt-out.

### GroupedOpenApi — chia route theo module

- Mỗi module có 1 `@Bean GroupedOpenApi` riêng trong `OpenApiConfig.java`.
- **Key** dùng format `<2-digit-prefix>-<kebab-name>` (vd: `03-course-content`) để UI dropdown auto-sort theo thứ tự nghiệp vụ.
- **displayName** dạng `<NN> - <Display Title>` cho UI dropdown human-friendly.
- **pathsToMatch** dùng Ant-style; có thể truyền multiple patterns nếu module gộp nhiều controller.
- Khi thêm module mới hoàn toàn:
  - Tăng prefix lên `10-...`, `11-...`, etc.
  - Thêm 1 entry vào bảng tóm tắt ở plan (nếu có).

### SwaggerConstant

- Mọi tag string đặt ở `com.ilms.common.constant.SwaggerConstant` với UPPER_SNAKE_CASE constant.
- Không hard-code string `@Tag(name = "Quản lý...")` trong controller; phải reference `SwaggerConstant.XYZ`.
- Khi cần tag mới, thêm constant vào `SwaggerConstant.java` trước, sau đó dùng trong controller.

### application.yml — Springdoc config

- Section `springdoc:` đặt cuối `application.yml`. Các key chính:
  - `api-docs.enabled: true` — bật JSON endpoint.
  - `swagger-ui.enabled: true` — bật UI.
  - `swagger-ui.operations-sorter: method` — order GET/POST/PUT/DELETE fixed.
  - `swagger-ui.tags-sorter: alpha` — tag trong mỗi group sort alpha.
  - `swagger-ui.persist-authorization: true` — Bearer token lưu localStorage qua F5.
  - `swagger-ui.doc-expansion: none` — collapse khi mở (tránh load chậm với module lớn).
- Whitelist `/swagger-ui/**`, `/v3/api-docs/**`, `/swagger-resources/**`, `/webjars/**` phải có ở `white-list.any` để SecurityConfig bỏ qua auth filter.

### Versioning

- Khi expose endpoint version mới (vd: `/api/v2/courses`), update `pathsToMatch` của group tương ứng để include cả 2 version.
- Nếu version mới thay đổi shape DTO đáng kể → tạo group riêng `<NN>-<module>-v2`.

## Verification checklist trước commit

1. [ ] Controller có `@Tag` + `@SecurityRequirement` đầy đủ.
2. [ ] Mọi `@Operation` có `summary`.
3. [ ] Mọi DTO field có `@Schema(description, example)`.
4. [ ] Endpoint mới được match bởi `pathsToMatch` của 1 group (không bị "orphan" trong default doc).
5. [ ] Public endpoint (nếu có) đã `@SecurityRequirements({})` opt-out.
6. [ ] `mvn -q -DskipTests compile` pass.
7. [ ] Boot app, mở `http://localhost:8080/<context-path>/swagger-ui/index.html`, verify endpoint mới xuất hiện đúng group + có lock icon đúng.
8. [ ] `curl http://localhost:8080/<context-path>/v3/api-docs/<group-key>` trả JSON có path mới.

## Example — thêm 1 endpoint mới

Giả sử thêm `GET /api/v1/courses/stats` vào CourseController:

```java
@GetMapping("/stats")
@Operation(summary = "Get aggregated course statistics for admin dashboard")
public ResponseEntity<CourseStatsRespDTO> getCourseStats() {
    return ResponseEntity.ok(courseService.getCourseStats());
}
```

Vì path `/api/v1/courses/**` đã match group `03-course-content`, endpoint mới tự động xuất hiện ở group đó — KHÔNG cần sửa `OpenApiConfig.java`.

DTO `CourseStatsRespDTO`:

```java
@Data
@Builder
@Schema(description = "Thống kê tổng quan các khoá học cho admin dashboard")
public class CourseStatsRespDTO {

    @Schema(description = "Tổng số course active", example = "42")
    private Long totalCourses;

    @Schema(description = "Tổng số học viên đã enroll", example = "1280")
    private Long totalEnrollments;
}
```

## Output format

- Modify `OpenApiConfig.java` để thêm `GroupedOpenApi @Bean`.
- Modify `application.yml` để cấu hình UI.
- Modify `SwaggerConstant.java` nếu thêm tag mới.
- Modify controller/DTO theo annotation convention trên.
- KHÔNG tạo skill file mới (dùng skill này).
