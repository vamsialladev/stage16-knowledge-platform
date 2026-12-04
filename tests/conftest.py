from __future__ import annotations

import ipaddress
import socket
from typing import Any

import pytest


class NetworkBlocked(RuntimeError):
    """A test tried to resolve or reach a host other than this machine."""


# The real socket functions, looked up at call time. Adapted from Stage 14's conftest (owner's rule: tests never
# touch the network). Postgres in CI is reached on localhost, which stays allowed.
REAL: dict[str, Any] = {
    "getaddrinfo": socket.getaddrinfo,
    "connect": socket.socket.connect,
    "connect_ex": socket.socket.connect_ex,
}


def _local(host: Any) -> bool:
    if host is None or host in ("", "localhost"):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not _local(host):
            raise NetworkBlocked(f"tests never reach the network (lookup of {host!r})")
        return REAL["getaddrinfo"](host, *args, **kwargs)

    def check(address: Any) -> None:
        if isinstance(address, tuple) and not _local(address[0]):
            raise NetworkBlocked(f"tests never reach the network (connect to {address[0]!r})")

    def connect(self: socket.socket, address: Any) -> None:
        check(address)
        REAL["connect"](self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        check(address)
        return int(REAL["connect_ex"](self, address))

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
