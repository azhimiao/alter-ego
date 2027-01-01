"""Build ALTER EGO's application-local CPython from the tested Win64 virtualenv.

No network calls, no package installs, no deletion. All paths in the runtime
are relative. Use a fresh destination, then run verify.py with the new python.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
from importlib import metadata
from io import StringIO
from pathlib import Path, PurePosixPath
import re
import struct
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "apps/api/requirements.lock"
TARGET = ROOT / "runtime/python"
SITE = Path("Lib/site-packages")
BASE = Path(sys.base_prefix).resolve()
VENV = Path(sys.prefix).resolve()
PY_BUILD = "20260728"
INTERPRETER_HASHES = {
    "python.exe": "6765c6b1685c86877fabe14d82240f3fab2913a617a85e8d09e61dc40798013b",
    "python311.dll": "71ec92fb9efdf0bf9f8cc1780cf8be4ef7ba38bc1ff6d1d32ab13f24f2ded648",
}
WHEELS = {
    "llama_cpp_python-0.3.19-cp311-cp311-win_amd64.whl":
        "6ac5093812742a5b7c6836a7507404be6c143b60aa1281644039256abbbfd12a",
    "msvc_runtime-14.44.35112-cp311-cp311-win_amd64.whl":
        "aba7fbe71897d25ed53fbb7f391e9f50289378a8a9ae218ba18530c663448391",
}
MSVC_DLLS = {"msvcp140.dll", "msvcp140_1.dll", "vcomp140.dll"}
PY_FILES = (
    "python.exe", "python3.dll", "python311.dll", "vcruntime140.dll",
    "vcruntime140_1.dll", "LICENSE.txt",
)
OMIT_LIB = {
    "site-packages", "tkinter", "turtledemo", "turtle.py", "idlelib", "test",
    "ensurepip", "venv", "__pycache__", "__phello__", "sitecustomize.py",
    "usercustomize.py", "fetch_macholib", "fetch_macholib.bat", "EXTERNALLY-MANAGED",
}
SKIP_SITE = {
    "bin", "include", "lib", "jsonpatch_cli.py", "jsonpatch-stubs",
    "jsonpointer-stubs", "tests", "test", "__pycache__",
}
SKIP_INFO = {"direct_url.json", "uv_cache.json", "INSTALLER", "REQUESTED", "RECORD"}
BYTECODE = {".pyc", ".pyo"}
ISOLATION = ".\nLib\nDLLs\nLib\\site-packages\n..\\..\\apps\\api\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wheel_digest(data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii")
    return "sha256=" + digest.rstrip("=")


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_versions() -> dict[str, str]:
    versions = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("llama-cpp-python @ "):
            filename, digest = next(iter(WHEELS.items()))
            if not line.endswith("/" + filename + "#sha256=" + digest):
                raise ValueError("The llama-cpp-python lock no longer matches this build.")
            name, version = "llama-cpp-python", "0.3.19"
        else:
            name, version = line.split("==")
        versions[canonical(name)] = version
    return versions


def validate_environment() -> None:
    if (sys.platform != "win32" or sys.version_info[:3] != (3, 11, 15)
            or struct.calcsize("P") != 8 or BASE == VENV):
        raise RuntimeError("Use a clean Windows x64 CPython 3.11.15 virtualenv.")
    for filename, expected in INTERPRETER_HASHES.items():
        if sha((BASE / filename).read_bytes()) != expected:
            raise RuntimeError(f"Expected python-build-standalone {PY_BUILD} ({filename}).")
    versions = {canonical(d.name): d.version for d in
                metadata.distributions(path=[str(VENV / SITE)])}
    locked = locked_versions()
    if versions != locked:
        mismatch = sorted(key for key in versions.keys() | locked.keys()
                          if versions.get(key) != locked.get(key))
        raise RuntimeError(f"Virtualenv differs from requirements.lock: {mismatch}")


def check_wheel(wheel: Path, expected_name: str) -> None:
    if wheel.name != expected_name or sha(wheel.read_bytes()) != WHEELS[expected_name]:
        raise ValueError(f"Expected the exact wheel in README.md: {expected_name}")


def allowed_entry(entry: PurePosixPath) -> bool:
    parts = entry.parts
    if not parts or ".." in parts or entry.is_absolute() or ":" in str(entry):
        return False
    if parts[0].endswith(".dist-info"):
        return len(parts) != 2 or parts[-1] not in SKIP_INFO
    if parts[0] in SKIP_SITE or set(parts[1:-1]) & {"tests", "test", "__pycache__"}:
        return False
    if entry.suffix.lower() == ".lib" and parts[0] != "llama_cpp":
        return False
    if entry.suffix.lower() in BYTECODE | {".pth", ".exe", ".bat", ".cmd", ".sh"}:
        return False
    # Only static image recognition is used. FFmpeg is a separate video plug-in.
    return not str(entry).startswith("cv2/opencv_videoio_ffmpeg")


def emit_record(records: list[tuple[str, str, str]], name: str) -> bytes:
    buf = StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(sorted(records))
    writer.writerow([name, "", ""])
    return buf.getvalue().encode("utf-8")


class Builder:
    def __init__(self, target: Path):
        self.target = target
        self.manifest: dict[str, str] = {}
        self.size = 0

    def emit(self, relative: Path, data: bytes) -> None:
        name = relative.as_posix()
        if relative.anchor or ".." in relative.parts or name in self.manifest:
            raise ValueError(f"Invalid or duplicate output path: {relative}")
        destination = self.target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(data)
        self.manifest[name] = sha(data)
        self.size += len(data)

    def copy_stdlib(self) -> None:
        for filename in PY_FILES:
            self.emit(Path(filename), (BASE / filename).read_bytes())
        self.emit(Path("BUILD"), PY_BUILD.encode("ascii"))
        for source in (BASE / "DLLs").iterdir():
            if source.name.startswith(("_test", "_tkinter", "_ctypes_test", "tk86", "tcl86")):
                continue
            if source.suffix in {".dll", ".pyd"}:
                self.emit(source.relative_to(BASE), source.read_bytes())
        for source in (BASE / "Lib").rglob("*"):
            relative = source.relative_to(BASE)
            if (any(part in OMIT_LIB for part in relative.parts) or not source.is_file()
                    or source.suffix.lower() in BYTECODE | {".pth"}):
                continue
            self.emit(relative, source.read_bytes())
        # No import site. Ignore user site, PYTHONPATH, current working directory,
        # external virtualenv hooks and registry paths in the app's interpreter.
        self.emit(Path("python311._pth"), ISOLATION.encode("ascii"))

    def copy_dependencies(self, llama: Path) -> None:
        with ZipFile(llama) as archive:
            original_llama = {p: sha(archive.read(p)) for p in archive.namelist()
                              if p.startswith("llama_cpp/") and not p.endswith("/")}
        source = VENV / SITE
        for record in sorted(source.glob("*.dist-info/RECORD")):
            rows = []
            for filename, expected, size in csv.reader(record.read_text(encoding="utf-8").splitlines()):
                entry = PurePosixPath(filename)
                if not allowed_entry(entry):
                    continue
                file = source / entry
                if file.is_symlink() or not file.resolve().is_relative_to(source):
                    raise ValueError(f"External package path: {entry}")
                data = file.read_bytes()
                actual = wheel_digest(data)
                if actual != expected or str(len(data)) != size:
                    raise ValueError(f"Wheel RECORD mismatch: {entry}")
                if filename.startswith("llama_cpp/") and sha(data) != original_llama.pop(filename):
                    raise ValueError(f"llama-cpp-python mismatch: {entry}")
                self.emit(SITE / entry, data)
                rows.append((entry.as_posix(), actual, str(len(data))))
            filename = record.relative_to(source).as_posix()
            self.emit(SITE / filename, emit_record(rows, filename))
        if original_llama:
            raise RuntimeError(f"Incomplete llama-cpp-python installation: {sorted(original_llama)}")

    def install_local_cpp(self, archive: Path) -> None:
        # Install the native dependencies as app-local files for this machine.
        # Never take DLLs from a system folder or modify system-wide packages.
        info = "msvc_runtime-14.44.35112.dist-info"
        data = "msvc_runtime-14.44.35112.data/data"
        rows = []
        with ZipFile(archive) as package:
            for filename in sorted(MSVC_DLLS):
                self.emit(Path(filename), package.read(f"{data}/{filename}"))
            for filename in package.namelist():
                if (filename.startswith(info + "/") and not filename.endswith("/RECORD")
                        or filename == "msvc_runtime.cp311-win_amd64.pyd"):
                    content = package.read(filename)
                    self.emit(SITE / filename, content)
                    rows.append((filename, wheel_digest(content), str(len(content))))
        # DLLs outside site-packages are tracked in the top-level manifest.
        self.emit(SITE / info / "RECORD", emit_record(rows, info + "/RECORD"))

    def finish(self) -> None:
        lines = [f"{digest}  {name}\n" for name, digest in sorted(self.manifest.items())]
        self.emit(Path("SHA256SUMS.txt"), "".join(lines).encode("utf-8"))
        print(f"{len(self.manifest)} files, {self.size:,} bytes in {self.target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama-wheel", type=Path, required=True)
    parser.add_argument("--msvc-wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=TARGET)
    args = parser.parse_args()
    validate_environment()
    llama_name, cpp_name = WHEELS
    check_wheel(args.llama_wheel, llama_name)
    check_wheel(args.msvc_wheel, cpp_name)
    target = args.output.resolve()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise FileExistsError("Use an empty destination. Existing files are never removed.")
    if target.is_relative_to(BASE) or target.is_relative_to(VENV):
        raise ValueError("Output must be outside the interpreter and its virtualenv.")
    builder = Builder(target)
    builder.copy_stdlib()
    builder.copy_dependencies(args.llama_wheel)
    builder.install_local_cpp(args.msvc_wheel)
    builder.finish()


if __name__ == "__main__":
    main()
