"""Offline, read-only ingestion. Only validated bytes are passed to decoders."""

from __future__ import annotations

from typing import Any

from .common import (
    MAX_ARCHIVE,
    MAX_CSV,
    MAX_DOCUMENT,
    MAX_JSON,
    InputError,
    check_bytes,
)

__all__ = ["parse_file", "sanitize_photo"]


def sanitize_photo(data: bytes) -> bytes:
    """Re-encode the first still image with corrected orientation and no metadata."""
    from .reports import sanitize_photo as convert

    return convert(data)


def parse_file(filename: str, data: bytes) -> dict[str, Any]:
    """Parse a single upload. No database, temporary files or network calls."""
    try:
        check_bytes(data, MAX_ARCHIVE)
        ext = filename.rpartition(".")[2].lower().strip()
        if ext in {"csv", "tsv", "json"}:
            from .wearables import parse_table

            check_bytes(data, MAX_JSON if ext == "json" else MAX_CSV)
            return parse_table(data, ext)
        if ext in {"xml", "zip"}:
            from .wearables import parse_apple

            return parse_apple(data, archive=ext == "zip")
        if ext in {"pdf", "jpg", "jpeg", "png", "webp", "bmp", "tiff", "tif"}:
            from .reports import parse_image, parse_pdf

            check_bytes(data, MAX_DOCUMENT)
            return parse_pdf(data) if ext == "pdf" else parse_image(data)
        raise InputError("请选择 CSV、TSV、JSON、Apple 健康 XML 或 ZIP、PDF 或常见图片。")
    except InputError:
        raise
    except Exception:
        # Do not leak patient text, device names, file paths or parser details.
        raise InputError("未能读取这个文件。请检查格式、内容和文件完整性。") from None
