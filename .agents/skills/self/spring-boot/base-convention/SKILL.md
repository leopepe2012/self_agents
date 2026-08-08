---
name: base-convention
description: Foundational iLMS backend conventions — JavaDoc/comment policy, shared JSON utilities (ObjectMapperUtil), centralized exception throwing via ExceptionFactory, AuthUtil for current user, entity ↔ JSON column mapping, and code cleanup (unused imports). Apply whenever editing Java code in this project, and always alongside build-rest-api or flyway.
---

# Base Convention

Use when writing or modifying any Java code in the iLMS backend. Other skills (`build-rest-api`, `flyway`) extend this baseline.

## Code cleanup

- **Luôn xóa unused imports** sau khi sửa code — tránh warning và giữ code sạch.
- Khi thêm/sửa/xóa code, kiểm tra và loại bỏ các import không còn sử dụng.
- Không để lại commented code hoặc debug statements (System.out.println, printStackTrace) trong production code.
- Xóa các biến, method, class không sử dụng nếu chắc chắn không còn reference.

## Documentation conventions

- Mọi class trong controller/service/serviceImpl/repository nên có JavaDoc mô tả trách nhiệm.
- Mọi public method trong controller/service nên có JavaDoc ngắn gọn; nếu có tham số thì ghi `@param`.
- Nếu method có return value thì ghi `@return`; nếu throw business exception thì ghi `@throws`.
- Inline comment chỉ dùng cho logic không hiển nhiên; không comment lại ý nghĩa của từng dòng code.
- Khi thay đổi logic, cập nhật JavaDoc/comment trong cùng commit.

## JSON / Object utilities

- Ưu tiên sử dụng các utils chung của project cho serialize/deserialize (ví dụ `ObjectMapperUtil`, `ObjectUtil`).
- Hạn chế tạo mới các instance `ObjectMapper` ở nhiều nơi khác nhau khi không thực sự cần wrap hay có lý do đặc biệt.
- Prefer shared utilities for JSON/object conversion instead of creating new `ObjectMapper` in feature code.
- For strict request/response processing, prefer `ObjectMapperUtil.toJson(...)` and `ObjectMapperUtil.fromJson(...)`.
- For logging/history where failure should not break main flow, use safe utility methods (for example `ObjectMapperUtil.toJson(...)`) when applicable.

## Exception throwing and handling

- Sử dụng tập trung service `ExceptionFactory` để throw exception cho các advice bắt và lưu lịch sử xảy ra.
- If conversion fails in business flow, convert that error to project-standard exception via `ExceptionFactory` + `MessageKeyConstant` / `ErrorKey` / `Resources` and `messages_{{lang}}.properties` for detail message mapping with `key = errorCode`.

## Authentication / current user

- For authenticated APIs, use `AuthUtil.getRequiredUserId()` to get the current user id.
- Do not inject or pass `Authentication authentication` into a controller method if it is only used to call `authentication.getName()` for the user id.
- Use `AuthUtil.getCurrentUserId()` only when the flow explicitly allows anonymous access and the code handles a `null` user id.
- Keep `Authentication` in a controller/service method only when the implementation truly needs the raw authentication object, principal details, or authorities.

## Entity mapping

- Ưu tiên dùng enum mapping (dạng raw String) giữa entity field và database column.
- Các field dạng object trong entity ↔ json/jsonb column cần define và mapping dưới dạng 1 class structure rõ ràng để dễ dàng xử lý thay vì để dạng raw string.