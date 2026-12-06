# Verification

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **130 backend, 15 frontend and 9 browser tests**,
with no skipped tests and successful owned-stack cleanup. This includes the Linux
address-space limit case previously skipped on macOS. Targeted Ruff checks passed
for both changed backend modules.

The shared Python guard explicitly disables bytecode writes because isolated mode
ignores `PYTHONDONTWRITEBYTECODE`. Importing `subprocess` now reaches the intended
spawn denial rather than failing first on an attempted interpreter-cache write.
The existing containment regression passes. The root-context test image includes
the committed OpenAPI snapshot, and explicit HTTP error descriptions preserve
parity across Python versions. Failed attempts and redacted logs remain recorded.

Twelve working captures are refreshed in `docs/screenshots/` and linked from the
README. The mandatory screenshot hook checks bounded subprocess execution,
policy refusal, guard containment, unknown outcome, live code/API content, quiz
grading and phone-width overflow of at most one pixel. Neither browser helper reads
`.env`; process credentials and output directories are supplied by the runner.

Evidence: [`results.json`](../../../quality/ci-checks/p34-browser-release/results.json).
Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p34 --browser
```

This is source-fingerprinted fixture worktree evidence using temporary databases.
The subprocess sandbox runs inside the API container; the opt-in nested Docker
runner was not executed, and no Docker socket was mounted. Clean-checkout
reproduction, hosted Actions, live Azure deployment, sustained capacity and
independent security acceptance remain unverified. Existing databases were preserved.

## Historical native verification

This file maps the PRD's functional requirements and acceptance criteria to tests, and records what was
run in the build environment (macOS, Apple Silicon, native Python 3.14 and Node 26, native PostgreSQL 17 on
127.0.0.1:55458). It also lists what was not verified. Nothing here is a production certification.

## Environment notes

- **Docker engine:** `timeout 15 docker info` exited 1 (no response). Per the build instructions it was not
  restarted. **`docker compose config` and `docker compose up --build -d` were not run.** The stack was run
  natively: API on 127.0.0.1:8234, UI on 127.0.0.1:5234 (Vite preview with `/api` proxied), PostgreSQL 17.
- **Colon in the workspace path:** Vitest runs from a colon-free mirror in the scratchpad
  (`sync-mirror.sh` copies the frontend there). `npm run build` and `tsc` ran in the project path.
- **Azure:** not reachable and not used. This project makes no model calls. Live Azure was not verified.

## Results

| Check | Command | Result |
|---|---|---|
| Backend, all | `pytest` with `TEST_DATABASE_URL` (p34_test) | **129 passed, 1 skipped** |
| Backend, unit | `pytest tests/unit` | 69 passed |
| Backend, integration | `pytest tests/integration` (incl. Postgres round trip, OpenAPI, 22 scenarios) | 46 passed |
| Backend, adversarial | `pytest tests/adversarial` | 14 passed, 1 skipped (`RLIMIT_AS` on macOS) |
| Backend lint | `ruff check app tests` | clean |
| Frontend types | `tsc --noEmit` | pass |
| Frontend unit | `vitest run` (colon-free mirror) | **15 passed** (3 files: quiz, journey, format) |
| Frontend build | `npm run build` | pass |
| End-to-end | Playwright `test` against the live stack, `node` directly | **9 passed** |
| Screenshots | `node scripts/screenshots.mjs` | **12 captured**, 0 console errors |
| OpenAPI | exported to `api/openapi.json`; `test_committed_contract_matches_live_spec` | 11 paths, 12 operations; in sync |
| Latency (sequential, 60 runs, native API, local Postgres) | `eval/latency_bench.py` | python snippet p50 40.7 ms, p95 50.9 ms, p99 60.3 ms, 23.5 runs/s; echo p50 20.0 ms, p95 27.6 ms, p99 32.3 ms, 47.3 runs/s; all completed |

## PRD functional requirements

| FR | Requirement | Evidence |
|---|---|---|
| FR1 | Validated request with tenant, caller, purpose, correlation | `test_contracts.py` boundaries; `test_identity_must_match_the_credential`; `X-Request-ID` header |
| FR2 | Explicit, versioned contracts | `CONTRACT_VERSION` 1.0.0, `policy_version`; `test_committed_contract_matches_live_spec` |
| FR3 | Validate model-supplied proposals | `test_command_allowlist.py`, S04–S09, `test_unknown_command_is_rejected_before_any_runner_call` |
| FR4 | Deadlines, budgets, retries, cancellation | `test_deadline_kills_an_infinite_loop`, S12, `test_spawn_failure_is_retried_within_budget`, `test_spawn_failure_on_every_attempt_ends_failed_and_retryable`, `test_six_concurrent_runs...` |
| FR5 | Persist idempotency, recovery and audit state | `test_replay_returns_stored_record_and_conflicting_payload_is_refused`, `test_api` replay/409, `test_round_trip_idempotency_audit_and_tenant_scope` (Postgres), `test_stale_in_flight_record_is_reported_as_unknown_outcome` |
| FR6 | Structured result with status, evidence and error codes | `ExecutionRecord` stages, limits, result, error; `test_allowed_run_completes_with_evidence` |
| FR7 | Health, readiness and metrics | `test_liveness_and_readiness_report_capacity`, `test_metrics_are_operator_only` |
| FR8 | Deterministic fixtures and replayable scenarios | `fixtures/scenarios.json` (22 cases) replayed by `test_scenarios.py` |

## PRD acceptance criteria (section 12)

| Criterion | Status | Evidence |
|---|---|---|
| Setup and execution work from a clean checkout using documented commands | **Partly verified.** Native run verified. Compose not run (Docker unresponsive). | README; native start of API and UI; e2e and screenshots |
| API contracts and configuration are versioned | Verified | `api/openapi.json` sync test; `CONTRACT_VERSION`; `policy_version`; `GET /api/v1/policy` |
| At least 10 positive, negative and boundary test cases | Verified: 22 scenarios plus boundary unit tests | S01–S22 in `fixtures/scenarios.json`; `test_contracts.py` (deadline 0.49/0.5/10.0/10.01, memory 31/32/256/257, output 255/256/65536/65537, code 4000/4001, args 20/21) |
| Authorization and tenant isolation tests pass | Verified | `test_tenant_isolation_hides_other_tenants_records`; `test_audit_is_scoped_by_role`; `test_viewer_cannot_simulate...`; S05 (partner, python not granted); `test_catalogue_shows_per_caller_grants`; `test_metrics_are_operator_only`; `test_identity_must_match...` |
| Timeout, retry and unknown-outcome behaviour demonstrated | Verified | S12 (timeout), S21 (spawn retry, attempts 2), S22 and `test_lost_result_is_unknown_outcome_and_never_retried` (not retried), `test_spawn_failure_on_every_attempt...` (failed, retryable); e2e "Unknown outcome" |
| Traces and operational metrics are queryable | **Partly verified.** `/metrics` (operator) exposes `p34_*` counters and histograms and was checked. Spans are created in code, but no OTLP exporter or Jaeger query was run. | `test_metrics_are_operator_only`; `docs/architecture.md` |
| README includes architecture, local run, test, security and troubleshooting | Verified by inspection | README sections and `docs/architecture.md` |
| Known limitations and deferred production controls are documented | Verified by inspection | README "Known limitations"; `docs/threat-model.md` residual risks; `deploy/azure/README.md` |

## Adversarial containment (all contained)

Each program ran on the real host backend in `tests/adversarial/test_containment.py`. Each was stopped by the
guard, a deadline, the output cap or a rlimit. The runner survived in every case.

| Attack | Test | Containment |
|---|---|---|
| Fork bomb | `test_fork_bomb_is_blocked_and_killed_quickly` | guard blocks `os.fork`; killed in < 5 s |
| Catch the violation and keep forking | `test_catching_the_violation_cannot_make_forks_succeed` | zero forks succeed |
| Infinite loop | `test_infinite_loop_is_killed_at_the_deadline` | deadline kills the group |
| Spawn a shell | `test_subprocess_spawning_is_blocked` | `subprocess.Popen` blocked |
| Network: socket, connect, DNS | `test_network_access_attempts_are_blocked` (3 cases) | `socket.__new__`, `socket.connect`, `socket.getaddrinfo` blocked |
| Read `/etc/passwd` | `test_reading_outside_the_sandbox_is_blocked` | read guard; no content returned |
| `chdir` then absolute read | `test_chdir_then_absolute_read_is_still_blocked` | path resolved by realpath; blocked |
| Write outside the workspace | `test_writing_outside_the_workspace_is_blocked` | write guard |
| Symlink out of the workspace | `test_symlink_and_rename_out_of_the_workspace_are_blocked` | path-mutation guard |
| Oversized output | `test_oversized_output_is_killed_and_capped` | output cap kills; stored bytes ≤ cap |
| Shell metacharacters in args | `test_shell_metacharacters_never_reach_a_shell` | literal text |
| Memory bomb | `test_memory_bomb_does_not_succeed_on_linux` | **skipped on macOS** (`RLIMIT_AS` not enforced) |
| Secrets in parent env | `test_secrets_in_the_parent_environment_do_not_reach_the_sandbox` | env cleared |
| Disallowed command through the API | `test_unknown_command...`, S04 | refused before any runner call |

## Not verified (explicit list)

1. **Docker Compose did not run.** `docker compose config --quiet`, `docker compose up --build -d` and the
   compose `/health/ready` check were not executed. Docker did not respond.
2. **The container backend (`DockerRunner`) was not executed.** Only its argv was unit-tested
   (`test_docker_runner.py`). `SANDBOX_DOCKER_ENABLED` stays `false` in Compose.
3. **Linux resource limits** (`RLIMIT_AS`, `RLIMIT_NPROC`) and the memory-bomb test were not run on Linux.
4. **Live Azure OpenAI** was not used or verified. This project makes no model calls.
5. **Azure Bicep** was not built with `az bicep build`, what-if, or deployed.
6. **Tracing export** to Jaeger was not exercised. Spans are created but not queried.
7. **Load and soak:** only sequential latency was measured (60 runs per workload). No concurrency load test beyond
   the six-run cap test, no soak test, no multi-replica test.
8. **Postgres 16 in Compose** was not run. Tests ran on native PostgreSQL 17.
9. **Playwright against the Compose stack** was not run. It ran against the native stack.
10. **Vitest from the workspace path** was not run (colon breaks jsdom), per the standing instruction.
11. **The API container runs `python` snippets as user `service` inside Compose,** which has not been exercised.
