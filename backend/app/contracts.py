"""Versioned request and record contracts for the execution sandbox (contract 1.0.0).

Requests forbid unknown fields. Records are what the API returns, and they carry evidence
(stages, limits, termination) rather than raw secrets: code and arguments appear only as digests.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = "1.0.0"

ExecutionStatus = Literal[
    "submitted",
    "sandboxed",
    "running",
    "output_captured",
    "completed",
    "killed",
    "rejected",
    "failed",
    "unknown_outcome",
]
Termination = Literal[
    "completed", "nonzero_exit", "timeout", "output_limit", "policy_violation", "signal", "not_started"
]
RunnerName = Literal["subprocess", "docker"]
Simulation = Literal["none", "spawn_fail_once", "lost_after_start"]


class DomainError(Exception):
    """An expected failure with a stable code. Rendered as the error envelope by the API."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
    request_id: str


class Principal(BaseModel):
    tenant_id: str
    caller_id: str
    role: Literal["operator", "viewer"]


class ExecutionRequest(BaseModel):
    """A request to run one allowlisted command inside a sandbox. Never a shell string."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1, max_length=80, examples=["learning-lab"])
    caller_id: str = Field(min_length=1, max_length=80, examples=["local-engineer"])
    purpose: str = Field(min_length=5, max_length=200, examples=["Analyst checks a parser on a sample input"])
    command: str = Field(
        pattern=r"^[a-z_]{1,32}$",
        description="Name of an allowlisted command. Unknown names are denied as records, not 422 errors.",
        examples=["python"],
    )
    args: list[str] = Field(
        default_factory=list, max_length=20, description="Literal argv entries. Never shell-parsed."
    )
    code: str | None = Field(
        default=None,
        max_length=4000,
        description="Python source for the python command. Untrusted.",
        examples=["print(sum(range(10)))"],
    )
    deadline_seconds: float = Field(default=2.0, ge=0.5, le=10.0)
    memory_mb: int = Field(default=128, ge=32, le=256)
    max_output_bytes: int = Field(default=4096, ge=256, le=65536)
    runner: RunnerName = "subprocess"
    simulate: Simulation = "none"


class ResourceLimits(BaseModel):
    runner: RunnerName
    deadline_seconds: float
    memory_mb: int
    max_output_bytes: int
    max_processes: int
    max_file_bytes: int
    network: Literal["none"]
    filesystem: str


class Stage(BaseModel):
    name: str
    outcome: Literal["pass", "fail", "info"]
    code: str | None = None
    detail: str | None = None


class RunOutput(BaseModel):
    exit_code: int | None
    termination: Termination
    stdout: str
    stderr: str
    stdout_truncated: bool
    duration_ms: float
    violation: str | None = None


class ErrorInfo(BaseModel):
    category: str
    code: str
    message: str
    retryable: bool


class ExecutionRecord(BaseModel):
    id: UUID
    request_id: str
    tenant_id: str
    caller_id: str
    purpose: str
    command: str
    runner: RunnerName
    status: ExecutionStatus
    stages: list[Stage]
    limits: ResourceLimits
    result: RunOutput | None = None
    error: ErrorInfo | None = None
    attempts: int
    idempotency_key: str
    policy_version: str
    trace_id: str
    args_sha256: str
    code_sha256: str | None = None
    arg_count: int
    created_at: datetime
    updated_at: datetime
    latency_ms: float = 0.0


class CommandCatalogEntry(BaseModel):
    name: str
    title: str
    description: str
    argv_template: str
    allowed_for_caller: bool
    reason: str | None = None


class AuditEvent(BaseModel):
    id: str
    tenant_id: str
    caller_id: str
    request_id: str
    execution_id: str
    event_type: str
    status: str | None = None
    code: str | None = None
    command: str | None = None
    created_at: datetime
    detail: dict[str, Any] = Field(default_factory=dict)


class TaxonomyEntry(BaseModel):
    category: str
    retryable: bool
    http_status: int
    meaning: str


ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (False, 422, "Request shape or bounds are wrong. Nothing was run."),
    "authentication": (False, 401, "No valid X-API-Key was presented."),
    "authorization": (False, 403, "Credential does not match tenant or caller, or role is insufficient."),
    "not_found": (False, 404, "Execution does not exist in this tenant."),
    "conflict": (False, 409, "Idempotency-Key was reused with a different payload."),
    "payload_too_large": (False, 413, "Request body exceeds the size limit."),
    "rate_limit": (True, 429, "Concurrency cap reached. Nothing was started; retry later."),
    "policy_denied": (False, 201, "Recorded as status rejected: a policy refused it before any process started."),
    "resource_limit": (False, 201, "Recorded as status killed: the sandbox stopped it at a deadline or output cap."),
    "runner_failed": (True, 201, "Recorded as status failed: the runner could not start the process. Safe to retry."),
    "unknown_outcome": (
        False,
        201,
        "Recorded as unknown_outcome: the process started but its result was lost. Do not rerun blindly.",
    ),
    "internal": (False, 500, "Unexpected failure. See server logs with the request ID."),
}
