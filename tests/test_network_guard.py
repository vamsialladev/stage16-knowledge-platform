from __future__ import annotations

import socket

import pytest

from tests import conftest


def test_lookup_of_a_remote_host_is_blocked() -> None:
    with pytest.raises(conftest.NetworkBlocked):
        socket.getaddrinfo("example.com", 443)


def test_connect_to_a_remote_address_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(conftest.REAL, "connect", lambda self, address: None)
    sock = socket.socket()
    try:
        with pytest.raises(conftest.NetworkBlocked):
            sock.connect(("93.184.216.34", 443))
    finally:
        sock.close()


def test_localhost_stays_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(conftest.REAL, "getaddrinfo", lambda host, *a, **k: [("ok", host)])
    assert socket.getaddrinfo("localhost", 5432) == [("ok", "localhost")]
    assert socket.getaddrinfo("127.0.0.1", 5432) == [("ok", "127.0.0.1")]
