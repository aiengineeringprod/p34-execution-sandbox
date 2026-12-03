"""Policy: only allowlisted commands run, and only for tenants that were granted them.

The model never supplies a shell string. A request names a command; the command maps to a fixed
argv template owned by this service. Unknown and forbidden commands return the same code, so a
caller cannot probe which commands exist.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CommandSpec:
    name: str
    title: str
    description: str
    argv_template: str
    kind: Literal["echo", "python"]
    max_args: int


COMMANDS: dict[str, CommandSpec] = {
    "echo": CommandSpec(
        name="echo",
        title="Echo literal arguments",
        description="Prints its arguments. Arguments are passed as literal argv entries, never shell-parsed.",
        argv_template="/bin/echo <args...>",
        kind="echo",
        max_args=20,
    ),
    "python": CommandSpec(
        name="python",
        title="Run a Python snippet",
        description=(
            "Runs a snippet under the process guard: no sockets, no subprocesses, writes only inside the "
            "per-run workspace, reads only from the interpreter, and hard resource limits."
        ),
        argv_template="python -I -S -c <guard> <workspace> <code>",
        kind="python",
        max_args=0,
    ),
}


@dataclass(frozen=True)
class CommandDecision:
    allowed: bool
    code: str | None = None
    message: str | None = None


def spec_for(command: str) -> CommandSpec | None:
    return COMMANDS.get(command)


def evaluate(command: str, args: list[str], code: str | None, tenant_commands: frozenset[str]) -> CommandDecision:
    spec = spec_for(command)
    if spec is None or command not in tenant_commands:
        return CommandDecision(False, "COMMAND_NOT_ALLOWED", "Command is not on the allowlist for this tenant")
    if spec.kind == "echo":
        if code is not None:
            return CommandDecision(False, "ARGUMENTS_NOT_ALLOWED", "echo takes arguments, not code")
        if len(args) > spec.max_args:
            return CommandDecision(False, "ARGUMENTS_NOT_ALLOWED", f"echo accepts at most {spec.max_args} arguments")
        if any("\x00" in item for item in args):
            return CommandDecision(False, "ARGUMENTS_NOT_ALLOWED", "Arguments must not contain NUL bytes")
        return CommandDecision(True)
    if args:
        return CommandDecision(False, "ARGUMENTS_NOT_ALLOWED", "python takes code, not arguments")
    if code is None or not code.strip():
        return CommandDecision(False, "CODE_REQUIRED", "python requires a non-empty code field")
    if "\x00" in code:
        return CommandDecision(False, "ARGUMENTS_NOT_ALLOWED", "Code must not contain NUL bytes")
    return CommandDecision(True)
