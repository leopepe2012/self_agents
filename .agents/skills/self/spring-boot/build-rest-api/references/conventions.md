# Spring Boot Conventions

## Package structure

```
com.ilms
├── controller
├── service
│   └── impl
├── repository
├── dto
│   ├── request
│   └── response
├── entity
├── common
│   └── sql
└── util
```

Per-feature folders are nested under the layer packages (e.g. `com.ilms.controller.course`, `com.ilms.service.course`, `com.ilms.service.course.impl`, `com.ilms.repository.course`). DTOs stay in shared `com.ilms.dto.request` / `com.ilms.dto.response` packages.

## Naming

- Controller: `CourseController`
- Service interface: `CourseService`
- Service impl: `CourseServiceImpl`
- Repository: `CourseRepository`
- Request DTO: `CourseReqDTO`
- Response DTO: `CourseRespDTO` / `CourseListRespDTO`
- Entity: `Course`
- SQL constant class: `SQLCourse` (in `com.ilms.common.sql`)