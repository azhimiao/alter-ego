"""Shared resource limits and outward-facing errors. No file system writes."""

from __future__ import annotations

from typing import Any

MIB = 1024 * 1024
MAX_ARCHIVE = 64 * MIB
MAX_DOCUMENT = 20 * MIB
MAX_CSV = 32 * MIB
MAX_JSON = 12 * MIB
MAX_EXPANDED = 256 * MIB
MAX_DAYS = 10_000
MAX_SERIES_ITEMS = 500_000


class InputError(ValueError):
    """Messages are fixed local strings, never raw data or parser errors."""


def check_bytes(data: bytes, limit: int) -> None:
    if not isinstance(data, bytes) or not data:
        raise InputError("文件为空，请选择有内容的文件。")
    if len(data) > limit:
        raise InputError(f"这类文件最多支持 {limit // MIB} MiB，请按日期或页码拆分。")


def blank(kind: str, source: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "rows": [],
        "text": "",
        "markers": [],
        "warnings": [],
        "source": source,
        "isSynthetic": False,
    }


def flag_sample(result: dict[str, Any]) -> None:
    """Retain the explicit simulation notice on bundled teaching material."""
    result["isSynthetic"] = True
    result["source"] = "模拟 · " + result["source"]
    result["warnings"].insert(0, "这是合成样例，请仅在演示档案中使用。")
    for row in result["rows"]:
        row["source"] = result["source"]
        row["sources"] = {k: "模拟 · " + v for k, v in row["sources"].items()}
