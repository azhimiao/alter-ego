"""Versioned, byte-oriented local storage protection for ALTER EGO."""

import ctypes
import os
import sys
from ctypes import wintypes
from functools import cache
from hashlib import sha256

_WINDOWS = sys.platform == "win32"
_DPAPI_PREFIX = b"ALTER-EGO:DPAPI:1\0"
_DEV_PREFIX = b"ALTER-EGO:DEV-PLAINTEXT:1\0"
_CHECKSUM_SIZE = sha256().digest_size
_CRYPTPROTECT_UI_FORBIDDEN = 0x01
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x0800


class ProtectionError(RuntimeError):
    """The caller must stop the read or write and preserve the existing record."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.c_void_p)]


@cache
def _windows_api():
    """Bind once. Each operation owns its buffers, including concurrent reads."""
    try:
        options = dict(use_last_error=True, winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
        crypt = ctypes.WinDLL("crypt32.dll", **options)
        free = ctypes.WinDLL("kernel32.dll", **options).LocalFree
        protect = crypt.CryptProtectData
        unprotect = crypt.CryptUnprotectData
    except (OSError, AttributeError) as exc:
        raise ProtectionError("无法加载 Windows DPAPI，已停止读写。") from exc

    blob = ctypes.POINTER(_DataBlob)
    for function, description in (
        (protect, wintypes.LPCWSTR),
        (unprotect, ctypes.POINTER(wintypes.LPWSTR)),
    ):
        function.argtypes = (
            blob, description, blob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, blob
        )
        function.restype = wintypes.BOOL
    free.argtypes = (wintypes.HLOCAL,)
    free.restype = wintypes.HLOCAL
    return protect, unprotect, free


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    if len(data) > 0xFFFFFFFF:
        raise ProtectionError("数据长度超出 Windows DATA_BLOB 范围。")
    protect, unprotect, free = _windows_api()
    function = unprotect if decrypt else protect
    source = ctypes.create_string_buffer(data)
    incoming = _DataBlob(len(data), ctypes.addressof(source))
    outgoing = _DataBlob()
    try:
        # No UI, description, or machine-wide access. Pass the exact byte length.
        if not function(
            ctypes.byref(incoming), None, None, None, None,
            _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(outgoing),
        ):
            error = ctypes.get_last_error()
            action = "解密" if decrypt else "加密"
            raise ProtectionError(f"Windows DPAPI {action}失败（系统错误 {error}）。")
        if not outgoing.pbData or (not decrypt and not outgoing.cbData):
            raise ProtectionError("Windows DPAPI 未返回有效数据。")
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        if not decrypt:
            ctypes.memset(incoming.pbData, 0, incoming.cbData)
        if outgoing.pbData:
            if decrypt:
                ctypes.memset(outgoing.pbData, 0, outgoing.cbData)
            if free(outgoing.pbData):
                raise ProtectionError("Windows DPAPI 缓冲区释放失败。")


def protection_mode() -> str:
    """Report the selected policy. A DPAPI failure never changes the mode."""
    if _WINDOWS:
        return "windows-dpapi"
    if os.environ.get("ALTER_EGO_DEV_PLAINTEXT") == "1":
        return "dev-plaintext"
    return "unavailable"


def _prefix(payload: bytes) -> bytes:
    if not isinstance(payload, bytes):
        raise TypeError("本地数据保护接口只接受 bytes。")
    mode = protection_mode()
    if mode == "windows-dpapi":
        return _DPAPI_PREFIX
    if mode == "dev-plaintext":
        return _DEV_PREFIX
    raise ProtectionError("此平台无法使用 Windows DPAPI，已停止本地数据读写。")


def seal(payload: bytes) -> bytes:
    """Return a versioned storage envelope, or raise before anything is written."""
    prefix = _prefix(payload)
    body = _dpapi(payload, decrypt=False) if prefix == _DPAPI_PREFIX else payload
    # The public checksum catches accidental storage damage, including truncation.
    return prefix + sha256(body).digest() + body


def unseal(payload: bytes) -> bytes:
    """Read only envelopes for the selected mode and supported version."""
    prefix = _prefix(payload)
    offset = len(prefix) + _CHECKSUM_SIZE
    if not payload.startswith(prefix) or len(payload) < offset:
        raise ProtectionError("本地数据格式、版本或保护模式不匹配。")
    body = payload[offset:]
    if sha256(body).digest() != payload[len(prefix):offset]:
        raise ProtectionError("本地数据校验失败，请保留原件并检查备份。")
    if prefix == _DEV_PREFIX:
        return body
    if not body:
        raise ProtectionError("本地数据缺少 DPAPI 密文。")
    return _dpapi(body, decrypt=True)
