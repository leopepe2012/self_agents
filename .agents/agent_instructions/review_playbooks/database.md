# code_reviewer playbook: database and persistence

Load when the changed scope affects database access, persistence models, queries, schemas, or migrations.

Check:
- transaction boundaries, isolation assumptions, and rollback behavior;
- locking, lock order, deadlocks, races, and long-held transactions;
- query semantics, cardinality, indexes, constraints, and execution-risk changes;
- migration ordering, compatibility with mixed application versions, and rollback safety;
- backfills, defaults, nullability, type conversions, and existing-row behavior;
- data integrity across partial failure and retry conditions.
