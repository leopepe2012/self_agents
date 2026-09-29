# code_reviewer playbook: cache and distributed state

Load when the changed scope affects caches, distributed locks, leases, shared state, or cross-instance coordination.

Check:
- key construction, namespace collisions, TTL, eviction, and invalidation;
- serialization compatibility and stale-data behavior;
- cache stampedes and degraded/fallback behavior;
- consistency assumptions between cache and source of truth;
- lock ownership, lease expiry, fencing, release safety, and failure recovery;
- correctness under multi-instance concurrency.
