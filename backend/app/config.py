"""Runtime configuration. Secrets arrive from the environment, never from source."""

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .contracts import Principal

DEFAULT_TENANT_COMMANDS = {"learning-lab": ["echo", "python"], "partner-tenant": ["echo"]}
DEFAULT_TENANT_MAX_DEADLINE = {"learning-lab": 10.0, "partner-tenant": 3.0}
POLICY_VERSION = "2026-12-03.1"


@dataclass(frozen=True)
class Settings:
    database_url: str
    auth_keys: dict[str, Principal]
    tenant_commands: dict[str, frozenset[str]] = field(default_factory=dict)
    tenant_max_deadline: dict[str, float] = field(default_factory=dict)
    policy_version: str = POLICY_VERSION
    max_body_bytes: int = 32768
    max_concurrent_runs: int = 4
    max_runner_attempts: int = 3
    retry_backoff_seconds: float = 0.05
    kill_grace_seconds: float = 0.5
    max_processes: int = 16
    max_file_bytes: int = 1_048_576
    stale_after_seconds: float = 120.0
    docker_enabled: bool = False
    docker_image: str = "python:3.11-slim"
    docker_binary: str = "docker"
    sandbox_root: Path = Path(tempfile.gettempdir()) / "p34-sandbox"
    fixtures_dir: Path = Path(__file__).resolve().parents[1] / "fixtures"

    @classmethod
    def from_env(cls) -> "Settings":
        keys = json.loads(os.environ["AUTH_KEYS"])
        if not isinstance(keys, dict) or not keys:
            raise ValueError("AUTH_KEYS must be a non-empty object")
        if any(len(key) < 32 or key.startswith("replace-") for key in keys):
            raise ValueError("Every API key must be random and at least 32 characters")
        commands = json.loads(os.getenv("TENANT_COMMAND_ALLOWLIST") or json.dumps(DEFAULT_TENANT_COMMANDS))
        return cls(
            database_url=os.environ["DATABASE_URL"],
            auth_keys={key: Principal.model_validate(value) for key, value in keys.items()},
            tenant_commands={name: frozenset(items) for name, items in commands.items()},
            tenant_max_deadline=dict(DEFAULT_TENANT_MAX_DEADLINE),
            max_concurrent_runs=int(os.getenv("MAX_CONCURRENT_RUNS", "4")),
            docker_enabled=os.getenv("SANDBOX_DOCKER_ENABLED", "false").lower() == "true",
            docker_image=os.getenv("SANDBOX_IMAGE", "python:3.11-slim"),
            sandbox_root=Path(os.getenv("SANDBOX_ROOT", str(Path(tempfile.gettempdir()) / "p34-sandbox"))),
        )
