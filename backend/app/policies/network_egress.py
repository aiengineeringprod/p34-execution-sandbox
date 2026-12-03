"""Policy: no network egress. Two enforcement layers, both must hold.

1. Container runner: `--network none` gives the container no interface except loopback.
2. Process guard: every socket creation, bind, connect and name lookup raises an audit-hook
   violation before the kernel is asked. This is the layer that works on the subprocess backend.
"""

DOCKER_NETWORK_ARGS: tuple[str, ...] = ("--network", "none")

NETWORK_EVENTS: frozenset[str] = frozenset(
    {
        "socket.__new__",
        "socket.socketpair",
        "socket.bind",
        "socket.connect",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyname_ex",
        "socket.gethostbyaddr",
        "socket.getnameinfo",
    }
)
