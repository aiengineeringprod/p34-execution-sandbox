# ADR 0001: Two runner backends behind one contract

**Status:** accepted for this learning project.

**Context.** Local learners need a sandbox that runs on a laptop without a container engine. Production
needs isolation that the host kernel and interpreter cannot be trusted to provide alone.

**Decision.** Implement `SubprocessRunner` (host child with rlimits, guard and deadline) and
`DockerRunner` (short-lived container with `--network none`, read-only root and dropped capabilities).
Both implement the same `Runner` protocol, take an `Invocation` (never a shell string) and return the same
`RunOutput`. The container backend is opt-in and off by default.

**Consequences.** The host backend cannot enforce memory on macOS and is weaker than a container against
native code. The container backend is unit-tested for its argv but was not executed in this environment.
The service selects a backend per request and refuses one that is not enabled (`RUNNER_NOT_ENABLED`).
