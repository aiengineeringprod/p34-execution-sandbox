"""Policy: filesystem scope. The root is read-only; writes stay inside the per-run workspace.

Reads are allowed only under the workspace and the interpreter's own prefixes (so the standard
library can load). Path-mutating calls must name paths inside the workspace. The container runner
additionally mounts the root filesystem read-only (`--read-only`) and gives /tmp a noexec tmpfs.
"""

MUTATION_EVENTS: frozenset[str] = frozenset(
    {
        "os.remove",
        "os.rename",
        "os.replace",
        "os.rmdir",
        "os.mkdir",
        "os.symlink",
        "os.link",
        "os.chmod",
        "os.chown",
        "os.truncate",
        "os.utime",
        "os.mknod",
    }
)
DOCKER_FILESYSTEM_ARGS: tuple[str, ...] = ("--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m")
DESCRIPTION = "read-only root; writes only in the run workspace"
