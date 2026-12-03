# ADR 0002: CPython audit hook as the in-process guard

**Status:** accepted.

**Context.** Python code can fork, spawn, open sockets and write files. Blocking those with OS
features alone needs privileges the learning environment does not have. Audit hooks run inside the
interpreter before the operation, cannot be removed by Python code, and see the operations that matter.

**Decision.** The bootstrap installs `sys.addaudithook` before user code runs and blocks the events in
`policies/process_guard.py` (process, network) and `policies/filesystem_scope.py` (path mutation, reads and
writes by path). A blocked operation raises `SandboxViolation`, a `BaseException`, so `except Exception` in
user code cannot swallow it. The bootstrap exits with 126 and writes a marker that the runner classifies as
`policy_violation`.

**Consequences.** Containment is defence in depth, not a boundary: native code and platforms that do not
emit an event are outside it, so rlimits, deadlines and output caps still apply. Adversarial tests cover fork
bombs (including catching the violation), network connects, DNS, subprocess spawning, reads and writes
outside the workspace, symlink escapes, and output floods.
