import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import Body, Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    AuditEvent,
    CommandCatalogEntry,
    DomainError,
    ErrorResponse,
    ExecutionRecord,
    ExecutionRequest,
    Principal,
    TaxonomyEntry,
)
from .runners.base import Runner
from .runners.docker_runner import DockerRunner
from .runners.subprocess_runner import SubprocessRunner
from .service import ExecutionService
from .telemetry import configure_tracing

logger = logging.getLogger("p34")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)

SOURCE_MODULES = {
    "service": "service.py",
    "lifecycle": "lifecycle.py",
    "command_allowlist": "policies/command_allowlist.py",
    "resource_limits": "policies/resource_limits.py",
    "process_guard": "policies/process_guard.py",
    "network_egress": "policies/network_egress.py",
    "filesystem_scope": "policies/filesystem_scope.py",
    "runner_base": "runners/base.py",
    "subprocess_runner": "runners/subprocess_runner.py",
    "docker_runner": "runners/docker_runner.py",
    "faults": "runners/faults.py",
    "contracts": "contracts.py",
    "db": "db.py",
    "main": "main.py",
}


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")]

EXECUTION_EXAMPLES = {
    "python_snippet": {
        "summary": "Run a small Python snippet in the sandbox",
        "value": {
            "tenant_id": "learning-lab",
            "caller_id": "local-engineer",
            "purpose": "Analyst checks a parser on a sample input",
            "command": "python",
            "code": "print(sum(range(10)))",
            "deadline_seconds": 2.0,
            "memory_mb": 128,
            "max_output_bytes": 4096,
            "runner": "subprocess",
        },
    },
    "echo_literal": {
        "summary": "Echo arguments as literals (no shell parsing)",
        "value": {
            "tenant_id": "learning-lab",
            "caller_id": "local-engineer",
            "purpose": "Show literal argv handling",
            "command": "echo",
            "args": ["hello", "; rm -rf /"],
            "deadline_seconds": 1.0,
        },
    },
    "fork_bomb_contained": {
        "summary": "A fork bomb is blocked by the process guard and killed",
        "value": {
            "tenant_id": "learning-lab",
            "caller_id": "local-engineer",
            "purpose": "Adversarial containment check",
            "command": "python",
            "code": "import os\nwhile True:\n    os.fork()",
            "deadline_seconds": 2.0,
        },
    },
}


def create_app(
    settings: Settings | None = None, store: Any | None = None, runners: dict[str, Runner] | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        if store is not None:
            app.state.store = store
        else:
            from .db import Store

            app.state.store = Store(configured.database_url, configured.stale_after_seconds)
        available = runners or {
            "subprocess": SubprocessRunner(),
            "docker": DockerRunner(configured.docker_binary, configured.docker_image),
        }
        app.state.service = ExecutionService(configured, app.state.store, available)
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            await app.state.store.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P34 | Execution Sandbox",
        version="1.0.0",
        description=(
            "Runs allowlisted commands inside per-run sandboxes. Requests name a command; they never carry a "
            "shell string. Each run has a deadline, memory and process caps, an output cap, a workspace-only "
            "filesystem and no network. Every outcome is a record with stage evidence: rejected (policy), "
            "killed (sandbox limit), failed (never started, safe to retry), unknown_outcome (result lost, "
            "never retried) or completed. All operations require X-API-Key. POST /api/v1/executions requires "
            "Idempotency-Key. Denials return 201 with status rejected, not an HTTP error."
        ),
        lifespan=lifespan,
        responses={
            code: {"model": ErrorResponse, "description": description}
            for code, description in (
                (401, "Unauthorized"), (403, "Forbidden"), (404, "Not Found"), (409, "Conflict"),
                (413, "Content Too Large"), (422, "Unprocessable Content"),
                (429, "Too Many Requests"), (500, "Internal Server Error"),
            )
        },
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "Executions", "description": "Submit a command to a sandbox and read its records."},
            {"name": "Catalogue", "description": "Allowlisted commands and whether this caller may use each."},
            {"name": "Audit", "description": "Structured audit events. Tenant-scoped; viewers see their own calls."},
            {"name": "Policy", "description": "Active policy version, allowlists, bounds and limits. No secrets."},
            {"name": "Contracts", "description": "Error taxonomy and contract version."},
            {"name": "Operations", "description": "Health, readiness and metrics."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        limit = request.app.state.settings.max_body_bytes if hasattr(request.app.state, "settings") else 32768
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > limit:
            response = error_response(request, 413, "PAYLOAD_TOO_LARGE", f"Request body exceeds {limit} bytes")
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: code and arguments are untrusted content.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())[:300]
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0", "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness and sandbox capacity")
    async def ready(request: Request) -> dict[str, Any]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        service: ExecutionService = request.app.state.service
        return {
            "status": "ready",
            "active_runs": service.active_runs,
            "max_concurrent_runs": service.settings.max_concurrent_runs,
        }

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity")
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/commands",
        response_model=list[CommandCatalogEntry],
        tags=["Catalogue"],
        summary="Allowlisted commands and whether this caller may run each",
        description="Each entry shows the fixed argv template. Model output never becomes a shell string.",
    )
    async def commands(request: Request, principal: Identity) -> list[dict[str, Any]]:
        return request.app.state.service.catalog(principal)

    @app.get(
        "/api/v1/policy",
        tags=["Policy"],
        summary="Active policy version, allowlists, bounds and limits",
        description="Per-tenant command grants, per-tenant deadline caps, input bounds and runtime limits.",
    )
    async def policy(request: Request, principal: Identity) -> dict[str, Any]:
        return request.app.state.service.policy_summary()

    @app.get(
        "/api/v1/taxonomy", response_model=list[TaxonomyEntry], tags=["Contracts"], summary="Normalised error taxonomy"
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=c, retryable=r, http_status=s, meaning=m) for c, (r, s, m) in ERROR_TAXONOMY.items()
        ]

    @app.post(
        "/api/v1/executions",
        response_model=ExecutionRecord,
        status_code=201,
        tags=["Executions"],
        summary="Run one allowlisted command in a sandbox",
        description=(
            "Runs the full pipeline and returns the record with stage evidence. Policy refusals, sandbox kills, "
            "spawn failures and unknown outcomes are records with status set, returned with 201. A replay with "
            "the same Idempotency-Key and payload returns 200 with the stored record. Reusing the key with a "
            "different payload returns 409. Fault simulation requires the operator role."
        ),
        responses={200: {"description": "Replay of a stored execution", "model": ExecutionRecord}},
    )
    async def create_execution(
        body: Annotated[ExecutionRequest, Body(openapi_examples=EXECUTION_EXAMPLES)],
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> ExecutionRecord:
        if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
            raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")
        if body.simulate != "none" and principal.role != "operator":
            raise DomainError(403, "SIMULATION_NOT_PERMITTED", "Fault simulation requires the operator role")
        record, created = await request.app.state.service.execute(
            body, principal, idempotency_key=idempotency_key, request_id=request.state.request_id
        )
        if not created:
            response.status_code = 200
        response.headers["Location"] = f"/api/v1/executions/{record.id}"
        return record

    @app.get(
        "/api/v1/executions",
        response_model=list[ExecutionRecord],
        tags=["Executions"],
        summary="Latest 50 executions in the authenticated tenant",
    )
    async def list_executions(request: Request, principal: Identity) -> list[ExecutionRecord]:
        return await request.app.state.store.list(principal.tenant_id)

    @app.get(
        "/api/v1/executions/{execution_id}",
        response_model=ExecutionRecord,
        tags=["Executions"],
        summary="One execution with stages, limits, result and error",
    )
    async def get_execution(execution_id: UUID, request: Request, principal: Identity) -> ExecutionRecord:
        return await request.app.state.store.get(str(execution_id), principal.tenant_id)

    @app.get(
        "/api/v1/audit",
        response_model=list[AuditEvent],
        tags=["Audit"],
        summary="Latest 100 audit events visible to the caller",
        description="Operators see every event in their tenant. Viewers see events for their own caller ID only.",
    )
    async def audit(request: Request, principal: Identity) -> list[dict]:
        caller = None if principal.role == "operator" else principal.caller_id
        return await request.app.state.store.list_audit(principal.tenant_id, caller)

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in SOURCE_MODULES:
            raise DomainError(404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(SOURCE_MODULES)}")
        path = Path(__file__).parent / SOURCE_MODULES[module]
        return {"module": f"app/{SOURCE_MODULES[module]}", "source": path.read_text(encoding="utf-8")}

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        if principal.role != "operator":
            raise DomainError(403, "OPERATOR_REQUIRED", "Metrics require the operator role")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    return app


app = create_app()
