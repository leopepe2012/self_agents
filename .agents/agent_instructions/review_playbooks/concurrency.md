# code_reviewer playbook: concurrency and asynchronous execution

Load when the changed scope introduces or modifies threads, coroutines/futures, callbacks, schedulers, async I/O, synchronization, retries, or parallel execution.

Check:
- races, unsafe shared state, atomicity, and visibility;
- deadlocks, lock ordering, blocking inside critical sections, and starvation;
- cancellation, interruption, timeout, and shutdown behavior;
- retry overlap, duplicate work, and partial failure;
- resource leaks and lifecycle ownership;
- deterministic cleanup and error propagation.
