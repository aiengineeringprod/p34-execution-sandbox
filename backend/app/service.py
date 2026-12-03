"""Orchestrator. Owns the lifecycle, budget, retries, audit events and the per-run workspace.

Order of gates: ingress identity -> command allowlist -> tenant deadline -> runner enabled ->
concurrency cap -> sandbox prepare -> bounded spawn retries -> capture -> verdict -> persist.
A refusal before the sandbox is recorded as status rejected. Nothing else is ever retried.
"""

import asyncio
import hashlib
import json
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from .config import Settings
from .contracts import ErrorInfo, ExecutionRecord, ExecutionRequest, Principal, RunOutput, Stage
from .lifecycle import advance
from .policies import command_allowlist, resource_limits
from .runners.base import Invocation, Runner, RunnerLostError, RunSpec, SpawnError
from .runners.faults import FaultInjectingRunner
from .telemetry import attempts, concurrency_rejections, duration, executions, policy_denials, terminations, tracer

KILL_CODES = {
    "timeout": ("SANDBOX_TIMEOUT", "The run exceeded its deadline and was killed."),
    "output_limit": ("OUTPUT_LIMIT_EXCEEDED", "Output exceeded the byte cap and the run was killed."),
    "policy_violation": ("SANDBOX_POLICY_VIOLATION", "The process guard blocked an operation and the run was killed."),
    "signal": (
        "SANDBOX_SIGNALLED",
        "The sandbox killed the process with a signal (for example a CPU or memory limit).",
    ),
}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class ExecutionService:
    def __init__(self, settings: Settings, store: Any, runners: dict[str, Runner]):
        self.settings = settings
        self.store = store
        self.runners = runners
        self._active = 0

    @property
    def active_runs(self) -> int:
        return self._active

    def catalog(self, principal: Principal) -> list[dict[str, Any]]:
        allowed = self.settings.tenant_commands.get(principal.tenant_id, frozenset())
        rows = []
        for spec in command_allowlist.COMMANDS.values():
            ok = spec.name in allowed
            rows.append(
                {
                    "name": spec.name,
                    "title": spec.title,
                    "description": spec.description,
                    "argv_template": spec.argv_template,
                    "allowed_for_caller": ok,
                    "reason": None if ok else "Not on this tenant's allowlist",
                }
            )
        return rows

    def policy_summary(self) -> dict[str, Any]:
        return {
            "policy_version": self.settings.policy_version,
            "tenant_commands": {tenant: sorted(items) for tenant, items in self.settings.tenant_commands.items()},
            "tenant_max_deadline_seconds": self.settings.tenant_max_deadline,
            "bounds": {
                "deadline_seconds": [0.5, 10.0],
                "memory_mb": [32, 256],
                "max_output_bytes": [256, 65536],
                "code_chars": 4000,
                "args": 20,
            },
            "limits": {
                "max_concurrent_runs": self.settings.max_concurrent_runs,
                "max_processes": self.settings.max_processes,
                "max_file_bytes": self.settings.max_file_bytes,
                "max_runner_attempts": self.settings.max_runner_attempts,
                "network": "none",
            },
            "runners": {name: getattr(runner, "filesystem", "") for name, runner in self.runners.items()},
            "docker_enabled": self.settings.docker_enabled,
        }

    async def _audit(self, record: ExecutionRecord, event_type: str, detail: dict[str, Any] | None = None) -> None:
        await self.store.add_audit(
            {
                "id": str(uuid4()),
                "tenant_id": record.tenant_id,
                "caller_id": record.caller_id,
                "request_id": record.request_id,
                "execution_id": str(record.id),
                "event_type": event_type,
                "status": record.status,
                "code": record.error.code if record.error else None,
                "command": record.command,
                "created_at": datetime.now(UTC).isoformat(),
                "detail": detail or {},
            }
        )

    def _new_record(
        self, request: ExecutionRequest, principal: Principal, key: str, request_id: str, span_trace: str
    ) -> ExecutionRecord:
        now = datetime.now(UTC)
        return ExecutionRecord(
            id=uuid4(),
            request_id=request_id,
            tenant_id=request.tenant_id,
            caller_id=principal.caller_id,
            purpose=request.purpose,
            command=request.command,
            runner=request.runner,
            status="submitted",
            stages=[Stage(name="ingress.authenticated", outcome="pass", detail=f"role={principal.role}")],
            limits=resource_limits.describe(self._limits(request), request.runner, self._filesystem(request.runner)),
            attempts=0,
            idempotency_key=key,
            policy_version=self.settings.policy_version,
            trace_id=span_trace,
            args_sha256=_digest(request.args),
            code_sha256=_digest(request.code) if request.code else None,
            arg_count=len(request.args),
            created_at=now,
            updated_at=now,
        )

    def _limits(self, request: ExecutionRequest) -> resource_limits.ProcessLimits:
        return resource_limits.process_limits(
            request, self.settings.max_processes, self.settings.max_file_bytes, self.settings.kill_grace_seconds
        )

    def _filesystem(self, runner: str) -> str:
        runner_obj = self.runners.get(runner)
        return getattr(runner_obj, "filesystem", "workspace-only writes") if runner_obj else "unavailable"

    def _reject(
        self,
        record: ExecutionRecord,
        stage_name: str,
        code: str,
        message: str,
        category: str = "policy_denied",
        retryable: bool = False,
    ) -> ExecutionRecord:
        advance(record, "rejected", Stage(name=stage_name, outcome="fail", code=code, detail=message))
        record.error = ErrorInfo(category=category, code=code, message=message, retryable=retryable)
        policy_denials.labels(code=code).inc()
        return record

    async def execute(
        self, request: ExecutionRequest, principal: Principal, idempotency_key: str, request_id: str
    ) -> tuple[ExecutionRecord, bool]:
        fingerprint = _digest(request.model_dump(mode="json"))
        started = datetime.now(UTC)
        with tracer.start_as_current_span("sandbox.execute") as span:
            span_trace = format(span.get_span_context().trace_id, "032x")
            record = self._new_record(request, principal, idempotency_key, request_id, span_trace)
            stored, created = await self.store.begin(record, fingerprint)
            if not created:
                return stored, False
            await self._audit(record, "execution.submitted")
            with tracer.start_as_current_span("policy.check"):
                decision = command_allowlist.evaluate(
                    request.command,
                    request.args,
                    request.code,
                    self.settings.tenant_commands.get(request.tenant_id, frozenset()),
                )
                deadline = resource_limits.check_deadline(
                    request.deadline_seconds, request.tenant_id, self.settings.tenant_max_deadline
                )
            if not decision.allowed:
                self._reject(record, "policy.allowlist", decision.code or "COMMAND_NOT_ALLOWED", decision.message or "")
            elif not deadline.allowed:
                self._reject(record, "policy.limits", deadline.code or "LIMIT_EXCEEDED", deadline.message or "")
            elif request.runner not in self.runners or (
                request.runner == "docker" and not self.settings.docker_enabled
            ):
                self._reject(record, "policy.runner", "RUNNER_NOT_ENABLED", "That runner backend is not enabled here")
            elif self._active >= self.settings.max_concurrent_runs:
                concurrency_rejections.inc()
                self._reject(
                    record,
                    "policy.concurrency",
                    "RUNNER_BUSY",
                    "Concurrency cap reached. Nothing was started.",
                    category="rate_limit",
                    retryable=True,
                )
            if record.status == "rejected":
                await self._finish(record, started)
                return record, True
            self._active += 1
            workspace: Path | None = None
            try:
                workspace = self._make_workspace(record)
                advance(
                    record,
                    "sandboxed",
                    Stage(
                        name="sandbox.prepare",
                        outcome="pass",
                        detail=f"runner={request.runner}; env cleared; network none; workspace-only writes",
                    ),
                )
                await self._audit(record, "execution.sandboxed")
                await self._execute_in_sandbox(record, request, workspace)
            finally:
                self._active -= 1
                if workspace is not None:
                    shutil.rmtree(workspace, ignore_errors=True)
            await self._finish(record, started)
            return record, True

    def _make_workspace(self, record: ExecutionRecord) -> Path:
        root = self.settings.sandbox_root
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        return Path(tempfile.mkdtemp(prefix=f"run-{record.id.hex[:10]}-", dir=root))

    async def _execute_in_sandbox(self, record: ExecutionRecord, request: ExecutionRequest, workspace: Path) -> None:
        pending: list[str] = []

        def on_started() -> None:
            advance(record, "running", Stage(name="sandbox.exec", outcome="pass", detail="process started"))
            pending.append("execution.running")

        invocation = Invocation(command=request.command, args=tuple(request.args), code=request.code)  # type: ignore[arg-type]
        runner = self.runners[request.runner]
        if request.simulate != "none":
            runner = FaultInjectingRunner(runner, request.simulate)
        spec = RunSpec(
            run_id=record.id.hex,
            invocation=invocation,
            workspace=workspace,
            limits=self._limits(request),
            on_started=on_started,
        )
        budget_end = asyncio.get_running_loop().time() + request.deadline_seconds
        output: RunOutput | None = None
        for attempt in range(1, self.settings.max_runner_attempts + 1):
            record.attempts = attempt
            with tracer.start_as_current_span("sandbox.run") as span:
                span.set_attribute("p34.runner", request.runner)
                span.set_attribute("p34.attempt", attempt)
                try:
                    output = await runner.run(spec)
                    attempts.labels(runner=request.runner, outcome="ok").inc()
                    break
                except SpawnError as exc:
                    attempts.labels(runner=request.runner, outcome="spawn_failed").inc()
                    record.stages.append(
                        Stage(name="runner.spawn", outcome="fail", code="SPAWN_FAILED", detail=str(exc))
                    )
                    backoff = min(self.settings.retry_backoff_seconds * attempt, 1.0)
                    out_of_budget = asyncio.get_running_loop().time() + backoff >= budget_end
                    if attempt >= self.settings.max_runner_attempts or out_of_budget:
                        break
                    record.stages.append(
                        Stage(
                            name="runner.retry",
                            outcome="info",
                            detail=f"attempt {attempt + 1} after {backoff:.2f}s; process never started",
                        )
                    )
                    await asyncio.sleep(backoff)
                except RunnerLostError as exc:
                    attempts.labels(runner=request.runner, outcome="lost").inc()
                    await self._flush(record, pending)
                    advance(
                        record,
                        "unknown_outcome",
                        Stage(name="sandbox.lost", outcome="fail", code="SANDBOX_OUTCOME_UNKNOWN", detail=str(exc)),
                    )
                    record.error = ErrorInfo(
                        category="unknown_outcome",
                        code="SANDBOX_OUTCOME_UNKNOWN",
                        message=(
                            "The process may have run but its result was lost. "
                            "Do not rerun untrusted code blindly."
                        ),
                        retryable=False,
                    )
                    return
        await self._flush(record, pending)
        if output is None:
            advance(
                record,
                "failed",
                Stage(
                    name="sandbox.start",
                    outcome="fail",
                    code="RUNNER_FAILED",
                    detail="the runner could not start the process",
                ),
            )
            record.error = ErrorInfo(
                category="runner_failed",
                code="RUNNER_FAILED",
                message="The runner could not start the process. Nothing ran; safe to retry.",
                retryable=True,
            )
            attempts.labels(runner=request.runner, outcome="failed").inc()
            return
        record.result = output
        advance(
            record,
            "output_captured",
            Stage(
                name="output.capture",
                outcome="pass",
                detail=f"{len(output.stdout.encode())} stdout bytes; truncated={output.stdout_truncated}",
            ),
        )
        terminations.labels(termination=output.termination).inc()
        if output.termination in ("completed", "nonzero_exit"):
            advance(
                record, "completed", Stage(name="sandbox.verdict", outcome="pass", detail=f"exit {output.exit_code}")
            )
            return
        code, message = KILL_CODES.get(output.termination, ("SANDBOX_KILLED", "The sandbox killed the process."))
        if output.termination == "policy_violation" and output.violation:
            message = f"{message} Blocked: {output.violation}."
        advance(
            record,
            "killed",
            Stage(name="sandbox.verdict", outcome="fail", code=code, detail=f"termination={output.termination}"),
        )
        record.error = ErrorInfo(category="resource_limit", code=code, message=message, retryable=False)

    async def _flush(self, record: ExecutionRecord, pending: list[str]) -> None:
        for event in pending:
            await self._audit(record, event)
        pending.clear()

    async def _finish(self, record: ExecutionRecord, started: datetime) -> None:
        record.latency_ms = round((datetime.now(UTC) - started).total_seconds() * 1000, 2)
        if record.status in ("completed", "killed", "rejected", "failed", "unknown_outcome"):
            await self._audit(record, f"execution.{record.status}")
        executions.labels(command=record.command, status=record.status).inc()
        duration.labels(command=record.command).observe(record.latency_ms / 1000)
        await self.store.finish(record)
