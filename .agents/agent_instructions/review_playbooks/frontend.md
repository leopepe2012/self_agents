# code_reviewer playbook: frontend and clients

Load when the changed scope affects browser, mobile, desktop, UI, state-management, or client-side integration code.

Check:
- state transitions and stale/derived state;
- rendering regressions and loading/error/empty states;
- accessibility and keyboard/focus behavior where relevant;
- client-server contract changes;
- browser/platform/version compatibility;
- unintended network, cache, storage, or persistence behavior;
- race conditions between user actions, requests, and UI lifecycle.
