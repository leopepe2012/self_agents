# code_reviewer playbook: build, infrastructure, and configuration

Load when the changed scope affects build/dependency files, deployment, CI/CD, containers, infrastructure-as-code, permissions, secrets, or runtime configuration.

Check:
- environment-specific behavior and defaults;
- secret exposure, permissions, privilege expansion, and trust boundaries;
- startup/runtime compatibility and missing required configuration;
- dependency/build compatibility and reproducibility;
- deployment and rollout ordering, mixed-version behavior, and rollback;
- destructive or irreversible infrastructure/data effects.
