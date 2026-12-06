# P34 | Execution Sandbox

Runs allowlisted commands, including short Python snippets, inside per-run sandboxes. Each run gets a
fresh workspace, a deadline, memory and process caps, an output cap, no network and a workspace-only
filesystem. Every outcome is a record with stage evidence: `rejected` (policy), `killed` (sandbox limit),
`failed` (never started, safe to retry), `unknown_outcome` (result lost, never retried) or `completed`.

## Run it with Docker Compose (primary path)

```bash
cp .env.example .env            # then replace each value with: openssl rand -hex 32
docker compose up --build -d
curl -fsS http://127.0.0.1:5234/health/ready   # readiness, proxied through the UI
open http://127.0.0.1:5234                     # connect with P34_API_KEY (operator) or P34_VIEWER_KEY (viewer)
```

Swagger is at
`http://127.0.0.1:5234/docs`, the raw spec at `/openapi.json`, and Jaeger traces at `http://127.0.0.1:16734`.
Run the test profile with `docker compose --profile test run --rm tests` and
`docker compose --profile test run --rm ui-tests`.

The backend image builds from the project root with a restrictive `.dockerignore`.
Only the test stage includes the committed OpenAPI snapshot, so the contract-parity
test runs inside the image. The shared Python guard disables import bytecode writes
explicitly: isolated mode ignores the corresponding environment variable.
OpenAPI error descriptions are explicit so Python's changing HTTP reason phrases
do not change the published contract.

**Verification status:** current fixture container evidence and its limits are in
[docs/verification.md](docs/verification.md). The earlier native run is retained as historical evidence.

## Screenshots

| | |
|---|---|
| ![Sandbox console: a contained run](docs/screenshots/sandbox-console-contained.png) | ![Completed run with captured output](docs/screenshots/sandbox-console-completed.png) |
| Fork bomb contained: journey ends at *Killed*, with limits and the guard's verdict | Allowed Python run: captured stdout and evidence |
| ![Policy refusal](docs/screenshots/sandbox-console-denied.png) | ![Unknown outcome](docs/screenshots/sandbox-console-unknown-outcome.png) |
| Unlisted command refused before any process starts | Lost result shown as unknown outcome, not success |
| ![About with state machine](docs/screenshots/knowledge-about.png) | ![Audit trail](docs/screenshots/audit-trail.png) |
| Knowledge base: About, with the run journey and the state machine | Audit trail: structured events, digests only |
| ![Code explained](docs/screenshots/knowledge-code-explained.png) | ![API explorer](docs/screenshots/api-explorer.png) |
| Code Explained: allowlisted source read from the API | API Explorer: operations from the live OpenAPI schema |
| ![Check my understanding](docs/screenshots/check-my-understanding.png) | ![Phone layout](docs/screenshots/mobile-sandbox.png) |
| Check My Understanding: 4 tracks, 7 questions each | Phone width, no horizontal scroll |

More: [tools](docs/screenshots/knowledge-tools.png), [glossary](docs/screenshots/knowledge-glossary.png).

## What it does

1. `POST /api/v1/executions` takes a command name and literal arguments, or Python code. The
   service never accepts a shell string.
2. Policy gates run in order: API key and identity, command allowlist (per tenant), deadline cap,
   runner enabled, concurrency cap. A refusal is a record with `status: rejected`.
3. The sandbox starts the process with a cleared environment, a per-run workspace as cwd, rlimits,
   a new session, and the process guard (a CPython audit hook). The guard blocks fork, spawn,
   sockets, DNS, library loading, writes outside the workspace and reads outside the interpreter.
4. The verdict is one termination class: `completed`, `nonzero_exit`, `timeout`, `output_limit`,
   `policy_violation` or `signal`. Timeouts and output caps kill the whole process group.
5. Spawn failures are retried within an attempt budget and the deadline. A lost result is
   `unknown_outcome` and is never retried. Idempotency-Key replays return the stored record.

## Architecture

See [docs/architecture.md](docs/architecture.md) for the components, state machine and containment
layers, and [docs/ADR](docs/ADR) for the decisions. The threat model is in
[docs/threat-model.md](docs/threat-model.md).

```text
UI (nginx, React)  ->  API (FastAPI)  ->  policies (allowlist, limits)  ->  runner
                                       ->  Postgres (executions, audit)     subprocess (host, default)
                                                                            docker (opt-in, --network none)
```

## Local development (without Docker)

```bash
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e '.[test]'
export DATABASE_URL=postgresql+asyncpg://p34:...@127.0.0.1:5432/p34   # any PostgreSQL 16
export AUTH_KEYS='{"<32+ char key>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"operator"}}'
uvicorn app.main:app --host 127.0.0.1 --port 8234
cd ../frontend && npm ci && P34_API_URL=http://127.0.0.1:8234 npm run dev   # UI on 127.0.0.1:5234
```

## Tests

```bash
cd backend && python -m pytest -q                                   # unit, contract, API, scenarios, adversarial
TEST_DATABASE_URL=postgresql+asyncpg://p34:...@127.0.0.1:5432/p34_test python -m pytest -q   # adds Postgres
cd frontend && npm run typecheck && npm test && npm run build
P34_E2E_KEY=<operator key> npm run test:e2e                          # Playwright, against the running UI
P34_OPERATOR_KEY=<operator key> node scripts/screenshots.mjs          # refreshes docs/screenshots; never reads .env
python3 eval/latency_bench.py --runs 60 --workload python           # p50/p95/p99 against the live API
```

Verification counts and what was not run are in [docs/verification.md](docs/verification.md).

## Security notes

- Keys: `AUTH_KEYS` maps random keys (32+ characters) to tenant, caller and role. `.env` is local and
  never committed. Only `.env.example` is in the repository.
- Tenant and caller in the body must match the credential (`403 IDENTITY_MISMATCH`). Model output is
  never trusted to name a tenant.
- Code and arguments are stored as SHA-256 digests and counts. Validation errors never echo them.
- Fault simulation and metrics are operator-only. The sandbox environment is cleared of all secrets.

## Troubleshooting

- **`422 VALIDATION_FAILED` on submit:** check bounds in the table at `GET /api/v1/policy`: deadline 0.5–10 s,
  memory 32–256 MB, output cap 256–65536 bytes, code up to 4000 characters, at most 20 args.
- **`rejected` with `LIMIT_EXCEEDED`:** the partner tenant is capped at 3 s; the lab tenant at 10 s.
- **`rejected` with `RUNNER_BUSY`:** four runs are already in flight. Retry after a short wait.
- **`failed` with `RUNNER_FAILED`:** the process never started. Safe to retry with the same payload and a
  new Idempotency-Key.
- **`unknown_outcome`:** the process may have run. Do not rerun untrusted code blindly. Inspect the
  audit trail for the execution ID first.
- **`killed` with `SANDBOX_POLICY_VIOLATION`:** the guard blocked an operation. The record names it
  (for example `os.fork` or `socket.__new__`).
- **Memory limit has no effect on macOS:** the host backend cannot enforce `RLIMIT_AS` there. Use the
  container backend or Linux for memory caps.
- **`RUNNER_NOT_ENABLED` for docker:** the container backend is opt-in (`SANDBOX_DOCKER_ENABLED=true`) and
  needs a Docker engine; the API container does not mount the Docker socket by default.

## Known limitations and deferred controls

- The host backend is a learning sandbox, not a security boundary. Containment depends on the CPython
  audit hook (bypassable by native code or ctypes-level tricks, which are blocked as events where the
  interpreter emits them) plus rlimits and deadlines. Production should use VM or container isolation.
- Docker backend is implemented and its argv is unit-tested, but it was not executed in this environment.
- macOS does not enforce `RLIMIT_AS` or every `RLIMIT_NPROC` case; the Linux container enforces memory and pids.
- Concurrency cap is per process. A shared limiter across replicas is deferred.
- No rate limiter, no per-tenant quotas, no output redaction beyond the environment clearing.
- Only Python snippets and literal `echo` are allowlisted. Adding a command means a new entry in
  `policies/command_allowlist.py` and a grant in configuration.
- Azure: `deploy/azure/main.bicep` is a template, not validated with `az bicep build` or deployed. Live
  Azure OpenAI is not used because this project makes no model calls.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p34 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
