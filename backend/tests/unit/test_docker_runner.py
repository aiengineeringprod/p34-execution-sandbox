from pathlib import Path

from app.policies.resource_limits import ProcessLimits
from app.runners.base import Invocation, RunSpec
from app.runners.docker_runner import CONTAINER_WORKDIR, build_docker_argv


def _spec(invocation):
    limits = ProcessLimits(2.0, 96, 4096, 16, 1048576, 0.5)
    return RunSpec(run_id="abc123def456", invocation=invocation, workspace=Path("/var/tmp/run-x"), limits=limits)


def test_container_flags_enforce_no_network_read_only_root_and_caps():
    argv = build_docker_argv(_spec(Invocation("python", (), "print(1)")), "docker", "python:3.11-slim", "p34-x")
    pairs = list(zip(argv, argv[1:], strict=False))
    assert ("--network", "none") in pairs
    assert ("--read-only", argv[argv.index("--read-only") + 1]) or "--read-only" in argv
    assert ("--cap-drop", "ALL") in pairs
    assert ("--security-opt", "no-new-privileges") in pairs
    assert ("--user", "65534:65534") in pairs
    assert ("--pids-limit", "16") in pairs and ("--memory", "96m") in pairs
    assert ("--ulimit", "fsize=1048576") in pairs


def test_no_privileged_mode_no_docker_socket_and_no_shell():
    argv = build_docker_argv(_spec(Invocation("python", (), "print(1)")), "docker", "python:3.11-slim", "p34-x")
    assert "--privileged" not in argv
    assert not any("docker.sock" in item for item in argv)
    image_index = argv.index("python:3.11-slim")
    assert argv[image_index + 1] == "python" and "sh" not in argv[image_index : image_index + 3]


def test_workspace_is_the_only_mount_and_echo_args_stay_literal():
    argv = build_docker_argv(_spec(Invocation("echo", ("; rm -rf /",), None)), "docker", "python:3.11-slim", "p34-x")
    mounts = [argv[i + 1] for i, item in enumerate(argv) if item == "--mount"]
    assert mounts == [f"type=bind,source=/var/tmp/run-x,target={CONTAINER_WORKDIR}"]
    assert argv[-2:] == ["/bin/echo", "; rm -rf /"]
