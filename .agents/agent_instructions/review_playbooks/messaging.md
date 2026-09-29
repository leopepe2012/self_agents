# code_reviewer playbook: messaging and events

Load when the changed scope affects topics, queues, events, producers, consumers, schemas, or asynchronous delivery contracts.

Check:
- delivery semantics, acknowledgements/offsets, ordering, and partitioning;
- retry and dead-letter behavior;
- idempotency, duplicate processing, poison-message handling, and partial failure;
- event/schema evolution and producer-consumer compatibility;
- replay behavior and side effects;
- mixed-version deployment ordering.
