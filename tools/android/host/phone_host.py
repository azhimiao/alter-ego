"""Isolated phone demo via one explicitly authorised USB debugging transport.

The desktop server does not import this module. No ADB command is executed on
import, during TestClient tests, or when the main Windows app starts.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import contextmanager
import ctypes
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[3]
PHONE_PORT = 18739
DEVICE = f"tcp:{PHONE_PORT}"
HOST = f"127.0.0.1:{PHONE_PORT}"
ORIGIN = f"http://{HOST}"
PAIR_PATH = "/api/phone/pair"
CODE_TTL = 180
GUESS_LIMIT = 5


class PhoneError(Exception):
    """Only these short, fixed messages are displayed to the user."""


class PairGate:
    """A short-lived code in memory, with serialized one-shot consumption."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self.code = f"{secrets.randbelow(100_000_000):08d}"
        self._deadline = clock() + CODE_TTL
        self._remaining = GUESS_LIMIT
        self._paired = False

    def consume(self, code: str) -> int:
        with self._lock:
            if self._paired or self._clock() >= self._deadline:
                return 410
            if self._remaining <= 0:
                return 429
            if not secrets.compare_digest(self.code, code):
                self._remaining -= 1
                return 401 if self._remaining else 429
            self._paired = True
            self.code = ""
            return 200

    def timed_out(self) -> bool:
        with self._lock:
            return not self._paired and (self._remaining <= 0 or self._clock() >= self._deadline)


def error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status, headers={"Cache-Control": "no-store"})


def make_app(directory: Path, static: Path, gate: PairGate):
    """Build a fresh archive and expose only synthetic-profile operations."""
    from app.main import app_factory

    # Refuse to open even an existing *temporary* archive. Every launch starts empty.
    if directory.exists() and any(directory.iterdir()):
        raise PhoneError("手机演示需要新的空目录，现有资料未改动。")
    app = app_factory(directory=directory)

    @app.middleware("http")
    async def phone_only(request: Request, call_next):
        path = request.url.path.rstrip("/")
        if request.headers.getlist("host") != [HOST]:
            return error(403, "请使用手机演示入口。")
        origins = request.headers.getlist("origin")
        if (origins or request.method not in {"HEAD", "GET"}) and origins != [ORIGIN]:
            return error(403, "请在同一个手机窗口中操作。")
        if path.startswith("/api/"):
            allowed = (
                path in {PAIR_PATH, "/api/health", "/api/voice"}
                or path.startswith("/api/sample/")
                or path.startswith("/api/demo/")
            )
            if not allowed or path == "/api/demo/clinical/share":
                return error(403, "手机临时演示仅使用模拟资料，不能生成共享链接。")
        return await call_next(request)

    async def pair(request: Request):
        invalid = "请填写电脑窗口中的 8 位数字。"
        if (
            request.query_params
            or request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
        ):
            return error(400, invalid)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 128:
                return error(400, invalid)
            raw.extend(chunk)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except ValueError:
            return error(400, invalid)
        if not isinstance(payload, dict) or set(payload) != {"code"}:
            return error(400, invalid)
        code = payload["code"]
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{8}", code):
            return error(400, invalid)
        status = gate.consume(code)
        if status == 401:
            return error(status, "配对码不匹配，请重新核对。")
        if status == 410:
            return error(status, "配对码已使用或已到期，请重新启动电脑端手机演示。")
        if status == 429:
            return error(status, "输入错误次数过多，请重新启动电脑端手机演示。")
        response = JSONResponse({"ok": True})
        response.set_cookie(
            "ae_owner", app.state.tickets.secret, httponly=True, samesite="strict", path="/api/"
        )
        return response

    # The desktop application already has /api/{name}/pair for time series.
    # Register this exact route ahead of it in the isolated app only.
    app.router.routes.insert(0, Route(PAIR_PATH, pair, methods=["POST"]))
    app.mount("/", StaticFiles(directory=str(static), html=True), name="phone-web")
    return app


def local_adb() -> Path:
    folders = [Path(os.environ[k]) for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.environ.get(k)]
    if os.environ.get("LOCALAPPDATA"):
        folders.append(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk")
    for directory in folders:
        path = directory / "platform-tools" / "adb.exe"
        if path.is_absolute() and path.is_file():
            return path.resolve(strict=True)
    raise PhoneError("找不到 Android SDK Platform-Tools。请安装官方平台工具，或设置 ANDROID_HOME。")


def adb_runner(executable: Path) -> Callable[..., str]:
    # Ignore environment overrides that redirect to another ADB server,
    # pick a default serial, or enable wireless device discovery.
    env = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith(("ADB_", "ANDROID_ADB_", "ANDROID_SERIAL"))
    }
    env["ADB_MDNS_AUTO_CONNECT"] = "0"

    def run(*args: str) -> str:
        try:
            completed = subprocess.run(
                [str(executable), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, cwd=str(executable.parent), timeout=10, env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True,
            )
            return completed.stdout.decode("utf-8", errors="replace").strip()
        except (OSError, subprocess.SubprocessError):
            raise PhoneError(
                "请只连接一台已解锁的安卓手机，用数据线连接并确认这台电脑的 USB 调试授权。"
            ) from None

    return run


def choose_usb(run: Callable[..., str]) -> tuple[str, str]:
    # -d is the USB selector, including on Windows where devices -l may omit
    # the usb: field. Bind the forward to that exact transport across disconnects.
    serial = run("-d", "get-serialno")
    if not serial or serial == "unknown" or run("-d", "get-state") != "device":
        raise PhoneError("手机未授权，请在手机上确认 USB 调试。")
    matches = []
    for line in run("devices", "-l").splitlines():
        columns = line.split()
        if columns[:2] == [serial, "device"]:
            matches.extend(
                c.split(":")[1] for c in columns if re.fullmatch(r"transport_id:[1-9][0-9]*", c)
            )
    if len(matches) != 1 or run("-d", "get-serialno") != serial:
        raise PhoneError("无法确认唯一的 USB 连接，请检查手机并更新 Android 平台工具。")
    return serial, matches[0]


class ReverseLink:
    """A single owned mapping. Never replace or bulk-remove another tool's link."""

    def __init__(self, run: Callable[..., str], port: int):
        self.run = run
        self.target = f"tcp:{port}"
        self.serial, self.transport = choose_usb(run)
        self.created = False

    def reverse(self, *args: str) -> str:
        return self.run("-t", self.transport, "reverse", *args)

    def current(self) -> list[str]:
        targets = []
        for line in self.reverse("--list").splitlines():
            words = line.split()
            if len(words) >= 2 and words[-2] == DEVICE:
                targets.append(words[-1])
        return targets

    def connected(self) -> bool:
        return self.run("-d", "get-serialno") == self.serial and self.current() == [self.target]

    def create(self):
        if self.current():
            raise PhoneError("手机端口 18739 已有转发，请先关闭占用它的程序。现有映射未改动。")
        try:
            self.reverse("--no-rebind", DEVICE, self.target)
        except PhoneError:
            raise PhoneError("手机未能建立 USB 转发，请检查授权及端口 18739 是否可用。") from None
        self.created = True
        if not self.connected():
            raise PhoneError("未能确认 USB 转发，手机演示已停止。")

    def release(self):
        if not self.created:
            return
        try:
            # Verify the original transport, its serial and the exact endpoint.
            # The user may have changed the mapping since this process began.
            if (self.run("-t", self.transport, "get-serialno") == self.serial
                    and self.current() == [self.target]):
                self.reverse("--remove", DEVICE)
        except PhoneError:
            print("USB 连接已断开或转发无法确认，请拔下数据线并关闭 USB 调试。")
        finally:
            self.created = False


def loopback_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", 0))
        return sock
    except BaseException:
        sock.close()
        raise


class PhoneServer(uvicorn.Server):
    def __init__(self, app, link: ReverseLink, gate: PairGate):
        super().__init__(uvicorn.Config(
            app, host="127.0.0.1", port=0, access_log=False, log_level="critical",
            server_header=False, proxy_headers=False, ws="none", timeout_graceful_shutdown=15,
        ))
        self.link = link
        self.gate = gate
        self.reason = "手机演示已结束。"

    async def on_tick(self, counter: int) -> bool:
        if await super().on_tick(counter):
            return True
        if counter == 0:
            print(f"\n在手机的 ALTER EGO 中输入配对码    {self.gate.code}")
            print("配对码仅可使用一次，3 分钟内有效。请保持窗口打开。")
            print("结束演示请在这里按回车键，或按 Ctrl+C。", flush=True)
        if sys.platform == "win32" and sys.stdin.isatty():
            import msvcrt
            if msvcrt.kbhit() and msvcrt.getwch() in {"\r", "\x1b"}:
                return True
        if self.gate.timed_out():
            self.reason = "本次配对已关闭。请重新运行「连接安卓手机」。"
            return True
        if counter and counter % 50 == 0:
            try:
                if await asyncio.to_thread(self.link.connected):
                    return False
            except PhoneError:
                pass
            self.reason = "USB 转发已中断。请重新连接并启动手机演示。"
            return True
        return False


@contextmanager
def graceful_close(server: PhoneServer):
    """Allow a Windows console-close request a brief chance to unwind normally."""
    if sys.platform != "win32":
        yield
        return
    ended = threading.Event()

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def closing(event):
        if event != 2:  # CTRL_CLOSE_EVENT. Leave Ctrl+C to Uvicorn.
            return 0
        server.should_exit = True
        ended.wait(4)
        return 1

    register = ctypes.windll.kernel32.SetConsoleCtrlHandler
    installed = register(closing, True)
    try:
        yield
    finally:
        ended.set()
        if installed:
            register(closing, False)


def main() -> int:
    print("ALTER EGO  ·  安卓手机临时演示\n")
    print("仅供模拟资料体验，结束后临时档案会清除。请勿录入个人健康资料。")
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise PhoneError("请双击「连接安卓手机.cmd」在本机交互窗口中启动。")
    static = ROOT / "apps" / "web" / "out"
    if not (static / "phone" / "index.html").is_file() or not (static / "index.html").is_file():
        raise PhoneError("未找到手机页面，请完整解压新版程序。")
    runner = adb_runner(local_adb())
    for name in ("ALTER_EGO_DEV_PLAINTEXT", "CUDA_PATH", "HIP_PATH"):
        os.environ.pop(name, None)
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    with loopback_socket() as sock:
        link = ReverseLink(runner, sock.getsockname()[1])
        with tempfile.TemporaryDirectory(prefix="ALTER-EGO-Phone-") as directory:
            os.environ["ALTER_EGO_DATA"] = directory
            gate = PairGate()
            app = make_app(Path(directory), static, gate)
            server = PhoneServer(app, link, gate)
            with graceful_close(server):
                try:
                    link.create()
                    server.run(sockets=[sock])
                finally:
                    link.release()
            if not server.started:
                raise PhoneError("本机演示服务未能启动。请完整解压程序后重试。")
    print(server.reason)
    return 1 if server.gate.timed_out() else 0


if __name__ == "__main__":
    try:
        status = main()
    except KeyboardInterrupt:
        status = 0
    except PhoneError as exc:
        print(exc)
        status = 1
    except Exception:
        print("无法启动或结束临时演示，请确认文件完整，检查本机临时目录及 USB 连接。")
        status = 1
    sys.exit(status)
