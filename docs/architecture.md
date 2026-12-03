# Architecture

## Components

| Component | Where | Responsibility |
|---|---|---|
| Ingress | `app/main.py` | Authenticates the key, checks tenant and caller identity, bounds the body, returns the error envelope. |
| Orchestrator | `app/service.py` | Gates in order, workspace lifecycle, bounded spawn retries, verdict mapping, audit, metrics. |
| Lifecycle | `app/lifecycle.py` | The only path to a status change. Illegal moves raise. |
| Command allowlist | `app/policies/command_allowlist.py` | Per-tenant grants; fixed argv templates. |
| Limits | `app/policies/resource_limits.py` | Tenant deadline caps and the process limits the runner applies. |
| Network policy | `app/policies/network_egress.py` | No sockets: guard events plus `--network none`. |
| Filesystem policy | `app/policies/filesystem_scope.py` | Writes inside the workspace; read-only container root. |
| Process guard | `app/policies/process_guard.py` | Bootstrap that installs the audit hook before user code runs. |
| Subprocess runner | `app/runners/subprocess_runner.py` | Host child: rlimits, new session, cleared env, kill-the-group. |
| Docker runner | `app/runners/docker_runner.py` | Short-lived container with the same guard inside. Opt-in. |
| Fault injection | `app/runners/faults.py` | Operator-only spawn failure and lost-result simulation. |
| Store | `app/db.py`, `app/memory_store.py` | Idempotent executions and append-only audit. Postgres or in-memory. |

## Run flow

```text
submitted --policy refuses--> rejected
submitted --> sandboxed --> running --> output_captured --> completed | killed
sandboxed --spawn fails (retry within budget)--> failed
sandboxed | running --result lost--> unknown_outcome     (never retried)
```

Each arrow writes an audit event (`execution.submitted`, `execution.sandboxed`, `execution.running`,
`execution.<terminal>`). Stages on the record show the same path with evidence.

## Containment layers

1. **Command allowlist:** no shell; only fixed templates run.
2. **Process guard:** audit hook blocks fork, spawn, sockets, DNS, dlopen, path mutation outside the
   workspace, and reads outside the interpreter roots. Raises `SandboxViolation` (a `BaseException`).
3. **rlimits (host):** CPU seconds, file size, open files, address space (Linux), process count.
4. **Deadline:** the process group is killed when the deadline passes.
5. **Output cap:** combined stdout and stderr; exceeding it kills the group.
6. **Container flags (docker):** `--network none`, `--read-only`, `--cap-drop ALL`,
   `no-new-privileges`, `--pids-limit`, `--memory`, `--user 65534`, bind mount of the workspace only.

## Verdict mapping

| Termination | Status | Error code |
|---|---|---|
| `completed` / `nonzero_exit` | `completed` | none (exit code shown) |
| `timeout` | `killed` | `SANDBOX_TIMEOUT` |
| `output_limit` | `killed` | `OUTPUT_LIMIT_EXCEEDED` |
| `policy_violation` | `killed` | `SANDBOX_POLICY_VIOLATION` |
| `signal` | `killed` | `SANDBOX_SIGNALLED` |
| spawn failed on every attempt | `failed` | `RUNNER_FAILED` (retryable) |
| lost after start | `unknown_outcome` | `SANDBOX_OUTCOME_UNKNOWN` (not retryable) |

## Persistence

`executions` holds the record (JSONB) with a unique `(tenant_id, idempotency_key)`. A replay with the same
fingerprint returns the stored record; a different payload is `409`. An in-flight record older than the
stale window reconciles to `unknown_outcome`. `audit_events` is append-only in application code.

## Observability

OpenTelemetry spans: `sandbox.execute`, `policy.check`, `sandbox.run` (per attempt). Prometheus:
`p34_executions`, `p34_policy_denials`, `p34_runner_attempts`, `p34_terminations`,
`p34_concurrency_rejections`, `p34_execution_duration_seconds`. `/metrics` is operator-only.
