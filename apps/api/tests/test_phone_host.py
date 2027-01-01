"""Isolated Android-host tests. All USB interactions use scripted replies."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import re
import subprocess

from fastapi.testclient import TestClient
import pytest

from app.main import app_factory

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("phone_host", ROOT / "tools/android/host/phone_host.py")
phone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phone)


@pytest.fixture(autouse=True)
def stop_real_processes(monkeypatch):
    monkeypatch.setenv("ALTEGO_LLM", "off")

    def unplanned(*args, **kwargs):
        raise AssertionError("No subprocess may be launched by the USB simulation")

    monkeypatch.setattr(subprocess, "Popen", unplanned)


@contextmanager
def isolated(tmp_path, gate):
    static = tmp_path / "www"
    static.mkdir()
    (static / "phone").mkdir()
    (static / "phone/index.html").write_text("pair-static", encoding="utf-8")
    app = phone.make_app(tmp_path / "scratch", static, gate)
    with TestClient(app, base_url=phone.ORIGIN, headers={"origin": phone.ORIGIN}) as api:
        yield app, api


def test_static_pair_and_isolated_archive(tmp_path, capsys):
    gate = phone.PairGate()
    original = gate.code
    assert re.fullmatch("[0-9]{8}", original)
    with isolated(tmp_path, gate) as (app, api):
        assert app.state.store.path.parent == tmp_path / "scratch"
        assert api.get("/phone/").text == "pair-static"
        assert api.get("/api/demo/state").status_code == 401
        assert api.post("/api/demo/pair", json={}).status_code == 401
        assert api.post("/api/unlock", json={"ticket": "x"}).status_code == 403
        response = api.post(phone.PAIR_PATH, json={"code": original})
        assert response.json() == {"ok": True}
        assert response.headers["cache-control"] == "no-store"
        cookie = response.headers["set-cookie"].lower()
        assert all(attr in cookie for attr in ["httponly", "samesite=strict", "path=/api/"])
        assert not gate.code
        state = api.get("/api/demo/state").json()
        assert state["demo"] is True and len(state["rows"]) == 180
        assert api.get("/api/personal/state").status_code == 403
        assert api.post("/api/demo/clinical/share", json={}).status_code == 403
        assert api.post("/api/shared", json={}).status_code == 403
        assert api.post(phone.PAIR_PATH, json={"code": original}).status_code == 410
        api.cookies.clear()
        assert api.get("/api/demo/state").status_code == 401
    output = "".join(capsys.readouterr())
    assert original not in output and app.state.tickets.secret not in output


def test_normal_desktop_unchanged(tmp_path):
    with TestClient(app_factory(tmp_path / "ordinary")) as desktop:
        response = desktop.post(phone.PAIR_PATH, json={"code": "12345678"})
        assert not response.is_success and "set-cookie" not in response.headers
        assert desktop.get("/api/demo/state").status_code == 401


def test_refuse_existing_archive(tmp_path):
    (tmp_path / "existing").write_text("unchanged", encoding="utf-8")
    with pytest.raises(phone.PhoneError):
        phone.make_app(tmp_path, tmp_path, phone.PairGate())
    assert (tmp_path / "existing").read_text(encoding="utf-8") == "unchanged"


@pytest.mark.parametrize("headers", [
    {"Origin": "https://example.invalid"},
    {"Origin": "null"},
    {"Host": "127.0.0.1:12345"},
    {"Host": "localhost:18739"},
    {"Origin": "http://127.0.0.1:2000"},
])
def test_phone_origin_and_host_required(tmp_path, headers):
    gate = phone.PairGate()
    with isolated(tmp_path, gate) as (_, api):
        response = api.post(phone.PAIR_PATH, json={"code": gate.code}, headers=headers)
        assert response.status_code == 403 and "set-cookie" not in response.headers
        api.headers.pop("origin")
        assert api.post(phone.PAIR_PATH, json={"code": gate.code}).status_code == 403
        assert gate.code


def test_malformed_and_limit(tmp_path):
    gate = phone.PairGate()
    with isolated(tmp_path, gate) as (_, api):
        for payload in ({"code": 12345678}, {"code": ""}, {"code": "0123456"},
                        {"code": gate.code, "unexpected": 1}, {"code": "１２３４５６７８"},
                        {"code": "x" * 200}, ["test"], {}):
            invalid = api.post(phone.PAIR_PATH, json=payload)
            assert invalid.status_code == 400 and "set-cookie" not in invalid.headers
        assert api.post(phone.PAIR_PATH, content=b"{}").status_code == 400
        wrong = str((int(gate.code) + 1) % 100000000).zfill(8)
        for _ in range(phone.GUESS_LIMIT - 1):
            assert api.post(phone.PAIR_PATH, json={"code": wrong}).status_code == 401
        assert api.post(phone.PAIR_PATH, json={"code": wrong}).status_code == 429
        assert gate.timed_out()
        assert api.post(phone.PAIR_PATH, json={"code": gate.code}).status_code == 429
        assert api.get("/api/demo/state").status_code == 401


def test_expiry_and_atomic_consumption():
    seconds = 1
    gate = phone.PairGate(clock=lambda: seconds)
    seconds += phone.CODE_TTL
    assert gate.timed_out() and gate.consume(gate.code) == 410
    gate = phone.PairGate(clock=lambda: seconds)
    code = gate.code
    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(gate.consume, [code] * 8))
    assert statuses.count(200) == 1 and statuses.count(410) == 7
    seconds += 999
    assert not gate.timed_out()


class FakeUSB:
    def __init__(self):
        self.calls = []
        self.serial = "sample"
        self.listing = "List of devices attached\nsample device model:Mock transport_id:7"
        self.targets = {"tcp:19000": "tcp:49701"}

    def __call__(self, *args):
        self.calls.append(args)
        if args == ("devices", "-l"):
            return self.listing
        if args == ("-d", "get-state"):
            return "device"
        if args in {("-d", "get-serialno"), ("-t", "7", "get-serialno")}:
            return self.serial
        assert args[:3] == ("-t", "7", "reverse")
        action = args[3]
        if action == "--list":
            return "\n".join(f"UsbFfs {src} {dst}" for src, dst in self.targets.items())
        assert args[4] == "tcp:18739"
        if action == "--no-rebind":
            assert args[4] not in self.targets
            self.targets[args[4]] = args[5]
        elif action == "--remove":
            del self.targets[args[4]]
        else:
            raise AssertionError(action)
        return ""


def test_link_cleanup_only_for_owned_pair():
    usb = FakeUSB()
    link = phone.ReverseLink(usb, 49238)
    link.create()
    assert link.connected()
    assert usb.targets == {"tcp:19000": "tcp:49701", "tcp:18739": "tcp:49238"}
    link.release()
    link.release()
    assert usb.targets == {"tcp:19000": "tcp:49701"}
    assert usb.calls.count(("-t", "7", "reverse", "--remove", "tcp:18739")) == 1


def test_conflict_does_not_replace_or_remove():
    usb = FakeUSB()
    usb.targets[phone.DEVICE] = "tcp:49110"
    link = phone.ReverseLink(usb, 49238)
    with pytest.raises(phone.PhoneError):
        link.create()
    link.release()
    assert usb.targets[phone.DEVICE] == "tcp:49110"
    assert not any("--remove" in a or "--no-rebind" in a for a in usb.calls)


@pytest.mark.parametrize("changed", ["target", "device"])
def test_changed_mapping_or_phone_is_left_alone(changed):
    usb = FakeUSB()
    link = phone.ReverseLink(usb, 49238)
    link.create()
    if changed == "target":
        usb.targets[phone.DEVICE] = "tcp:53555"
    else:
        usb.serial = "another"
    assert not link.connected()
    link.release()
    assert not any("--remove" in a for a in usb.calls)


@pytest.mark.parametrize("listing", [
    "", "test device transport_id:7", "sample unauthorized transport_id:7",
    "sample device transport_id:7\nsample device transport_id:10", "sample device",
])
def test_unknown_or_ambiguous_transport_is_rejected(listing):
    usb = FakeUSB()
    usb.listing = listing
    with pytest.raises(phone.PhoneError):
        phone.ReverseLink(usb, 49000)
    assert not any("reverse" in a for a in usb.calls)


def test_no_usb_is_rejected():
    def disconnected(*args):
        assert args == ("-d", "get-serialno")
        raise phone.PhoneError("USB unavailable")

    with pytest.raises(phone.PhoneError):
        phone.ReverseLink(disconnected, 49000)


def test_sdk_only_and_no_external_server(monkeypatch, tmp_path):
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path))
    monkeypatch.setenv("ANDROID_ADB_SERVER_PORT", "7012")
    monkeypatch.setenv("ADB_SERVER_SOCKET", "tcp:example.invalid:5037")
    monkeypatch.setenv("ANDROID_SERIAL", "other")
    platform = tmp_path / "platform-tools"
    platform.mkdir()
    fake_exe = platform / "adb.exe"
    fake_exe.write_bytes(b"placeholder")
    assert phone.local_adb() == fake_exe.resolve()

    def no_launch(command, **kwargs):
        assert command == [str(fake_exe), "-d", "get-state"]
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["stderr"] == subprocess.DEVNULL
        assert "ANDROID_SERIAL" not in kwargs["env"]
        assert "ADB_SERVER_SOCKET" not in kwargs["env"]
        assert "ANDROID_ADB_SERVER_PORT" not in kwargs["env"]
        return subprocess.CompletedProcess(command, 0, b"device\r\n")

    monkeypatch.setattr(subprocess, "run", no_launch)
    assert phone.adb_runner(fake_exe)("-d", "get-state") == "device"


def test_isolated_socket():
    with phone.loopback_socket() as sock:
        host, port = sock.getsockname()
        assert host == "127.0.0.1" and port > 0
