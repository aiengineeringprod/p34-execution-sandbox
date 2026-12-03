# ADR 0003: Literal argv and a server-side command allowlist

**Status:** accepted.

**Context.** A model may produce text that looks like a shell command. Passing that text to a shell would
chain commands and reach files and networks.

**Decision.** A request names a command matching `^[a-z_]{1,32}$`. The command must be allowlisted for the
tenant; unknown and forbidden commands return the same `COMMAND_NOT_ALLOWED` code and message. Each command
maps to a fixed argv template. Arguments are literal list entries; no shell runs. `echo` prints its arguments
as text, which the test suite checks with `$(id)`, backticks and `; rm -rf /`.

**Consequences.** New capabilities need a code change and a configured grant, which is deliberate. The
command set is intentionally tiny: Python snippets and echo.
