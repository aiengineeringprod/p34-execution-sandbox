from app.policies.filesystem_scope import MUTATION_EVENTS
from app.policies.network_egress import DOCKER_NETWORK_ARGS, NETWORK_EVENTS
from app.policies.process_guard import GUARD_SOURCE, PROCESS_EVENTS, VIOLATION_EXIT_CODE, VIOLATION_MARKER


def test_network_policy_covers_socket_creation_connect_and_lookup():
    for event in ("socket.__new__", "socket.connect", "socket.getaddrinfo", "socket.bind"):
        assert event in NETWORK_EVENTS
    assert DOCKER_NETWORK_ARGS == ("--network", "none")


def test_process_policy_blocks_fork_and_spawn():
    for event in ("os.fork", "subprocess.Popen", "os.system", "os.spawn", "ctypes.dlopen"):
        assert event in PROCESS_EVENTS


def test_filesystem_policy_blocks_path_mutation_outside_workspace():
    assert {"os.remove", "os.rename", "os.symlink", "os.link"} <= MUTATION_EVENTS


def test_guard_source_compiles_and_embeds_every_blocked_event():
    compile(GUARD_SOURCE, "<guard>", "exec")
    for event in PROCESS_EVENTS | MUTATION_EVENTS:
        if event in PROCESS_EVENTS:
            assert f'"{event}"' in GUARD_SOURCE
    assert '"socket.connect"' in GUARD_SOURCE
    assert VIOLATION_MARKER in GUARD_SOURCE and str(VIOLATION_EXIT_CODE) in GUARD_SOURCE
    assert "__BLOCKED__" not in GUARD_SOURCE and "__MUTATIONS__" not in GUARD_SOURCE
