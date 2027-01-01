"""Create a clean Windows release using only the project and Python 3.11+.

The runtime is bundled intact. We never traverse data/, browser profiles,
temporary test captures or dependency folders outside the release runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
NAME = "ALTER-EGO-Mobile"
TOP = (
    "ALTER EGO.exe", "启动备用.cmd", "连接安卓手机.cmd", "快速开始.txt", "README.md", "PRODUCT.md",
    "DESIGN.md", ".impeccable/design.json", "package.json", "package-lock.json",
    ".gitignore", ".gitattributes", "LICENSE", "NOTICE.md", "HANDOFF.md", "Prepare-Windows.cmd",
)
DIRS = ("apps", "docs", "packages", "references", "runtime", "samples", "scripts", "tools")
SKIP = frozenset({
    ".git", ".next", ".venv", "node_modules", ".cache", ".pytest_cache", ".ruff_cache",
    "__pycache__", "playwright-report", "test-results", ".turbo", ".check", ".mypy_cache",
})
TEMP = re.compile(r"(^\.env($|\.)|\.sqlite[0-9]*($|-)|\.(log|db|db-wal|db-shm|pyc|tsbuildinfo|tmp|pfx|pem|jks|keystore|p12)$)", re.I)


def is_link(path: Path) -> bool:
    return path.is_symlink() or bool(
        getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def select():
    for name in TOP:
        path = ROOT / name
        if not path.is_file() or is_link(path) or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Missing or unsafe release file {name}")
        yield path
    for tree in DIRS:
        base = ROOT / tree
        if not base.is_dir() or is_link(base):
            raise ValueError(f"Missing or unsafe directory {base}")
        for parent, dirs, files in os.walk(base):
            directory = Path(parent)
            dirs[:] = sorted(d for d in dirs if tree == "runtime" or d not in SKIP)
            for item in dirs:
                if is_link(directory / item):
                    raise ValueError(f"Linked directory not bundled: {directory / item}")
            for f in sorted(files):
                path = directory / f
                if tree != "runtime" and (TEMP.search(f) or f.startswith(("~$", ".DS_Store"))):
                    continue
                if is_link(path) or not path.is_file():
                    raise ValueError(f"Unsafe release file: {path}")
                yield path


def validate(files: list[Path]):
    names = {p.relative_to(ROOT).as_posix() for p in files}
    required = (
        "LICENSE", "NOTICE.md", "HANDOFF.md",
        "apps/web/out/index.html", "apps/web/out/phone/index.html", "apps/web/out/view/index.html",
        "tools/android/ALTER-EGO-Android.apk", "tools/android/host/phone_host.py",
        "apps/web/out/models/skin-female.glb", "apps/web/out/models/skin-male.glb", "apps/api/launch.py",
        "runtime/python/python.exe", "runtime/python/SHA256SUMS.txt",
        "runtime/qwen/Qwen3-0.6B-Q8_0.gguf", "runtime/models/speech/tokens.txt",
        "tools/scan/sample-front.png", "tools/scan/sample-side.png",
        "packages/shared-schema/extensions.json", "samples/ALTER-EGO-Avatar.glb",
    )
    for name in required:
        if name not in names:
            raise ValueError("Missing " + name)
    if len(names) != len(files) or len({n.casefold() for n in names}) != len(names):
        raise ValueError("Duplicate path")
    if not any(n.startswith("runtime/models/segmentation/") and n.endswith(".onnx") for n in names):
        raise ValueError("Missing pose model")
    for src in (ROOT / "apps/web/public").rglob("*"):
        if src.is_file():
            dst = ROOT / "apps/web/out" / src.relative_to(ROOT / "apps/web/public")
            if not dst.is_file() or digest(src) != digest(dst):
                raise ValueError(f"Rebuild the static application. Asset mismatch for {src.name}")
    for file in names:
        if PurePosixPath(file).parts[0].casefold() == "data":
            raise ValueError("Personal data must never be included.")


def digest(path: Path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(target: Path):
    target = target.resolve()
    if target.is_relative_to(ROOT) or target.suffix.lower() != ".zip":
        raise ValueError("Choose a ZIP path outside the application directory.")
    checksum = target.with_suffix(".zip.sha256")
    if target.exists() or checksum.exists():
        raise FileExistsError("Choose a new output name. No existing package will be overwritten.")
    files = list(select())
    validate(files)
    print("Release files", len(files), "bytes", sum(p.stat().st_size for p in files), flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ae-dist-", dir=target.parent) as temp:
        archive = Path(temp) / "build.zip"
        with ZipFile(archive, mode="x", compression=ZIP_DEFLATED, compresslevel=3, allowZip64=True) as out:
            for path in files:
                arc = NAME + "/" + path.relative_to(ROOT).as_posix()
                packed = path.suffix.lower() in {".gguf", ".mp4", ".zip", ".png", ".jpg", ".webp", ".npz", ".pdf"}
                out.write(path, arc, compress_type=ZIP_STORED if packed else ZIP_DEFLATED)
        with ZipFile(archive) as test:
            bad = test.testzip()
            if bad is not None or len(test.infolist()) != len(files):
                raise ValueError(f"ZIP integrity failed at {bad}")
            print("ZIP CRC OK", len(files), "entries", flush=True)
        value = digest(archive)
        archive.rename(target)
        checksum.write_text(f"{value}  {target.name}\n", encoding="utf-8")
        print("ZIP", target, target.stat().st_size, "bytes")
        print("SHA-256", value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT.parent / "ALTER-EGO-Mobile-Windows.zip")
    build(parser.parse_args().output)
