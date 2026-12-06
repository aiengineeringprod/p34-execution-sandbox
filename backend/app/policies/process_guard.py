"""Policy: process guard. Builds the bootstrap that runs user code inside the Python interpreter.

The bootstrap installs a CPython audit hook before any user code runs. Audit hooks cannot be
removed from Python code, and the hook sees the operations that matter here (open, socket,
fork, spawn, library loading, path mutation). A blocked operation raises SandboxViolation, a
BaseException subclass, so an ordinary `except Exception` in user code does not swallow it, and
the bootstrap then exits with code 126 and a marker on stderr.

The guard is defence in depth. The rlimits and timeouts in the runner and the container flags
are the outer boundary, and they still hold if the guard is bypassed.
"""

import json

from .filesystem_scope import MUTATION_EVENTS
from .network_egress import NETWORK_EVENTS

PROCESS_EVENTS: frozenset[str] = frozenset(
    {
        "os.fork",
        "os.forkpty",
        "os.posix_spawn",
        "os.spawn",
        "os.exec",
        "os.system",
        "subprocess.Popen",
        "pty.spawn",
        "ctypes.dlopen",
        "ctypes.dlsym",
        "ctypes.call_function",
    }
)
VIOLATION_EXIT_CODE = 126
VIOLATION_MARKER = "SANDBOX_VIOLATION"

_TEMPLATE = r"""
import os as _os
import sys as _sys

# Isolated mode ignores PYTHONDONTWRITEBYTECODE; imports must not write outside the workspace.
_sys.dont_write_bytecode = True
_WS = _os.path.realpath(_sys.argv[1])
_CODE = _sys.argv[2]
_BLOCKED = frozenset(__BLOCKED__)
_MUTATIONS = frozenset(__MUTATIONS__)
_READ_ROOTS = tuple(_os.path.realpath(p) for p in (_sys.base_prefix, _sys.prefix, _sys.exec_prefix) if p)
_WRITE_ROOTS = (_WS, "/dev/null")
_WRITE_FLAGS = _os.O_WRONLY | _os.O_RDWR | _os.O_CREAT | _os.O_TRUNC | _os.O_APPEND


class SandboxViolation(BaseException):
    pass


def _inside(path, roots):
    for root in roots:
        if path == root or path.startswith(root.rstrip("/") + "/"):
            return True
    return False


def _path_of(value):
    if isinstance(value, bytes):
        value = _os.fsdecode(value)
    if isinstance(value, (str, _os.PathLike)):
        return _os.path.realpath(_os.fspath(value))
    return None


def _hook(event, args):
    if event in _BLOCKED:
        raise SandboxViolation(event)
    if event == "open":
        target = _path_of(args[0]) if args else None
        if target is None:
            return
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else 0
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and (flags & _WRITE_FLAGS) != 0
        )
        if writing:
            if not _inside(target, _WRITE_ROOTS):
                raise SandboxViolation("write outside workspace")
        elif not _inside(target, _READ_ROOTS + _WRITE_ROOTS):
            raise SandboxViolation("read outside sandbox roots")
        return
    if event in _MUTATIONS:
        for value in args:
            path = _path_of(value)
            if path is not None and not _inside(path, (_WS,)):
                raise SandboxViolation("path mutation outside workspace")


_sys.addaudithook(_hook)

try:
    exec(compile(_CODE, "<sandbox>", "exec"), {"__name__": "__sandbox__"})
except SandboxViolation as _exc:
    _sys.stderr.write("__MARKER__ " + str(_exc) + "\n")
    _sys.stderr.flush()
    _os._exit(__EXIT__)
"""


def build_guard_source() -> str:
    blocked = sorted(PROCESS_EVENTS | NETWORK_EVENTS)
    return (
        _TEMPLATE.replace("__BLOCKED__", json.dumps(blocked))
        .replace("__MUTATIONS__", json.dumps(sorted(MUTATION_EVENTS)))
        .replace("__MARKER__", VIOLATION_MARKER)
        .replace("__EXIT__", str(VIOLATION_EXIT_CODE))
    )


GUARD_SOURCE = build_guard_source()
