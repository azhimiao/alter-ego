"""Test only synthetic bytes. No profile files, user records or images are read."""

import sys

import pytest

from app import protect


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows DPAPI")
@pytest.mark.parametrize("kind", ["empty", "json", "binary", "20MiB"])
def test_windows_round_trip(kind, monkeypatch):
    monkeypatch.setenv("ALTER_EGO_DEV_PLAINTEXT", "1")
    if kind == "20MiB":
        payload = bytes(range(256)) * (20 * 1024 * 1024 // 256)
    elif kind == "json":
        payload = '{"source":"模拟自述","mood":6,"sleep":7.5}'.encode("utf-8")
    elif kind == "binary":
        payload = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) + b"\x00\x00"
    else:
        payload = b""

    assert protect.protection_mode() == "windows-dpapi"
    stored = protect.seal(payload)
    assert stored.startswith(b"ALTER-EGO:DPAPI:1\0")
    if payload:
        assert payload not in stored
    assert protect.unseal(stored) == payload


def test_non_windows_requires_explicit_development_flag(monkeypatch):
    monkeypatch.setattr(protect, "_WINDOWS", False)
    monkeypatch.delenv("ALTER_EGO_DEV_PLAINTEXT", raising=False)
    assert protect.protection_mode() == "unavailable"
    with pytest.raises(protect.ProtectionError):
        protect.seal(b"{}")

    monkeypatch.setenv("ALTER_EGO_DEV_PLAINTEXT", "1")
    assert protect.protection_mode() == "dev-plaintext"
    sample = b'{"source":"synthetic"}'
    stored = protect.seal(sample)
    assert stored.startswith(b"ALTER-EGO:DEV-PLAINTEXT:1\0")
    assert stored.endswith(sample)
    assert protect.unseal(stored) == sample
    assert protect.unseal(protect.seal(b"")) == b""

    monkeypatch.setenv("ALTER_EGO_DEV_PLAINTEXT", "0")
    with pytest.raises(protect.ProtectionError):
        protect.unseal(stored)
    monkeypatch.setattr(protect, "_WINDOWS", True)
    with pytest.raises(protect.ProtectionError, match="模式"):
        protect.unseal(stored)


def test_reject_unrecognized_or_incomplete_storage(monkeypatch):
    monkeypatch.setattr(protect, "_WINDOWS", False)
    monkeypatch.setenv("ALTER_EGO_DEV_PLAINTEXT", "1")
    for data in (b"", b"{}", b"ALTER-EGO:DEV-PLAINTEXT:2\0", b"ALTER-EGO:DPAPI:1\0"):
        with pytest.raises(protect.ProtectionError):
            protect.unseal(data)
    partial = protect.seal(b"synthetic record")[:-1]
    with pytest.raises(protect.ProtectionError, match="校验失败"):
        protect.unseal(partial)


def test_native_failure_stops_read_and_write(monkeypatch):
    monkeypatch.setattr(protect, "_WINDOWS", True)
    monkeypatch.setenv("ALTER_EGO_DEV_PLAINTEXT", "1")
    monkeypatch.setattr(protect.ctypes, "get_last_error", lambda: 5, raising=False)
    sample = b"synthetic record"
    calls = []

    def unavailable(source, description, entropy, reserved, prompt, flags, result):
        calls.append((description, entropy, reserved, prompt, flags))
        return False

    monkeypatch.setattr(protect, "_windows_api", lambda: (unavailable, unavailable, None))
    stored = protect._DPAPI_PREFIX + protect.sha256(b"example").digest() + b"example"
    for operation, data in ((protect.seal, sample), (protect.unseal, stored)):
        with pytest.raises(protect.ProtectionError, match="系统错误 5") as error:
            operation(data)
        assert "synthetic record" not in str(error.value)
    assert calls == [(None, None, None, None, 1)] * 2
    assert protect.protection_mode() == "windows-dpapi"


@pytest.mark.parametrize("operation", [protect.seal, protect.unseal])
def test_binary_interface_requires_bytes(operation):
    with pytest.raises(TypeError):
        operation("example")
