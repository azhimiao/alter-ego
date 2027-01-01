"""Check a packaged Windows runtime without opening a UI or an owner profile."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib.metadata
import io
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import wave


PYTHON = Path(sys.executable).resolve().parent
ROOT = PYTHON.parents[1]
SITE = PYTHON / "Lib/site-packages"
VC = ("msvcp140.dll", "msvcp140_1.dll", "vcomp140.dll",
      "vcruntime140.dll", "vcruntime140_1.dll")
RELEASE_SHA256 = "7cb71c7b8845341f7b0f6f1f22e193f0a5fe5d3f61291f25ea6db61c84efcacf"


def require(value: object, error: str) -> None:
    if not value:
        raise RuntimeError(error)


def check_files() -> None:
    require(sys.platform == "win32" and sys.version_info[:3] == (3, 11, 15), "Use the packaged python.exe.")
    require(sys.flags.dont_write_bytecode, "Use -B to avoid writing caches.")
    require(sys.flags.isolated and sys.flags.no_site, "Expected python311._pth isolation.")
    expected_paths = (PYTHON, PYTHON / "Lib", PYTHON / "DLLs", SITE, ROOT / "apps/api")
    require(tuple(Path(p).resolve() for p in sys.path) == expected_paths, "Unexpected Python paths.")
    manifest = PYTHON / "SHA256SUMS.txt"
    fingerprint = hashlib.sha256(manifest.read_bytes()).hexdigest()
    require(fingerprint == RELEASE_SHA256, "Manifest differs from this Windows build.")
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        require(name not in expected, "Duplicate manifest entry.")
        expected[name] = digest
    files = {p.relative_to(PYTHON).as_posix(): p for p in PYTHON.rglob("*")
             if p.is_file() and p != manifest and not ("__pycache__" in p.parts and p.suffix == ".pyc")}
    diff = files.keys() ^ expected.keys()
    require(not diff, f"Runtime file list differs: {sorted(diff)[:8]}")
    for name, source in files.items():
        require(not source.is_symlink() and source.resolve().is_relative_to(PYTHON),
                f"Unexpected file location: {name}")
        with source.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == expected[name], f"Runtime checksum differs: {name}")
    print(f"Runtime files checked: {len(files)}")
    print("Manifest SHA-256:", fingerprint)


def check_imports() -> None:
    # Keep native import order independent of the rest of the workstation.
    for variable in ("CUDA_PATH", "HIP_PATH"):
        os.environ.pop(variable, None)
    os.environ["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    for variable in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[variable] = "1"
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    import cv2
    import llama_cpp
    import numpy
    import pypdfium2
    import rapidocr
    import uvicorn
    from app.main import app_factory
    from app.protect import protection_mode, seal, unseal
    from app.speech import status

    require(callable(app_factory), "The API import did not expose app_factory.")
    require(llama_cpp.__version__ == "0.3.19", "Unexpected llama.cpp Python binding.")
    require(protection_mode() == "windows-dpapi", "Windows data protection unavailable.")
    require(unseal(seal(b"runtime check")) == b"runtime check", "DPAPI roundtrip failed.")
    require(status()["available"], "Speech model unavailable.")
    loaded = ctypes.WinDLL("kernel32")
    loaded.GetModuleFileNameW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32)
    loaded.GetModuleFileNameW.restype = ctypes.c_uint32
    for dll in VC:
        handle = ctypes.WinDLL(dll)
        buf = ctypes.create_unicode_buffer(32768)
        n = loaded.GetModuleFileNameW(handle._handle, buf, len(buf))
        require(0 < n < len(buf) and Path(buf.value).resolve() == PYTHON / dll,
                f"VC runtime not app-local: {dll}")
    count = len(list(importlib.metadata.distributions(path=[str(SITE)])))
    print(f"Imports OK: {count} distributions, {len(VC)} local VC DLLs, DPAPI OK.")


def check_models() -> None:
    from app.agents.lm import extract
    from app.ingest import parse_file
    from app.speech import transcribe

    text = "昨晚开会后，我很焦虑，左肩有点发紧。"
    result = extract(text)
    require(result["used"], "Qwen did not perform real local inference.")
    print("Qwen CPU inference OK.")
    report = parse_file("report.png", (ROOT / "samples/report.png").read_bytes())
    require(report.get("isSynthetic") and len(report["markers"]) == 8, "OCR sample failed.")
    print("Offline OCR on synthetic report OK.")
    # A 440 Hz tone is sent through the full worker. No mic or user files.
    tone = [int(5000 * math.sin(math.tau * 440 * i / 16000)) for i in range(16000)]
    audio = io.BytesIO()
    with wave.open(audio, "wb") as stream:
        stream.setparams((1, 2, 16000, 16000, "NONE", "not compressed"))
        stream.writeframes(struct.pack("<16000h", *tone))
    try:
        transcribe(audio.getvalue())
    except ValueError as exc:
        require("没有听清" in str(exc), "Speech worker failed.")
    else:
        raise RuntimeError("Speech worker returned text for a pure tone.")
    print("Speech worker recognized no words in the synthetic tone, as expected.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Also run CPU model, OCR and speech.")
    args = parser.parse_args()
    check_files()
    with tempfile.TemporaryDirectory(prefix="alter-ego-runtime-") as private:
        # Never open an owner archive, even when the caller set a custom data path.
        os.environ["ALTER_EGO_DATA"] = private
        check_imports()
        if args.full:
            check_models()


if __name__ == "__main__":
    main()
