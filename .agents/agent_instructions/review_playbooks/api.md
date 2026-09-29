# code_reviewer playbook: API and serialized contracts

Load when the changed scope affects APIs, DTOs, schemas, wire formats, serialization, or external/client contracts.

Check:
- request and response compatibility;
- field names, required/optional behavior, defaults, nullability, and validation;
- enum evolution and unknown-value handling;
- status/error codes and error payload contracts;
- wire formats, content types, versioning, and backward compatibility;
- generated/client contracts and downstream consumers;
- mixed-version rollout behavior when producer and consumer versions can differ.
