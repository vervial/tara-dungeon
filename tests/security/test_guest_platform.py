"""Linux guest capability is checked without executing guest setup on the host."""

import socket

import pytest

from infra.firecracker import guest_init


def test_missing_vsock_stops_before_mounting(monkeypatch):
    monkeypatch.delattr(socket, "AF_VSOCK", raising=False)
    called = []
    monkeypatch.setattr(guest_init.subprocess, "run", lambda *a, **kw: called.append(a))
    with pytest.raises(RuntimeError, match="requires Linux with AF_VSOCK"):
        guest_init.main()
    assert called == []


def test_vsock_uses_platform_constant_when_available(monkeypatch):
    monkeypatch.setattr(socket, "AF_VSOCK", 40, raising=False)
    assert guest_init.vsock_family() == 40
