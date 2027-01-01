"""Local text extraction, explicitly offline OCR and photo re-encoding."""

from __future__ import annotations

import hashlib
import io
import math
import re
import threading
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .common import MAX_DOCUMENT, InputError, blank, check_bytes, flag_sample
from .markers import parse_line

# PDFium is not thread-safe even across separate documents. RapidOCR also
# updates per-request settings on the engine object. Serialize both engines.
_PDF_LOCK = threading.Lock()
_OCR_LOCK = threading.Lock()
_MAX_PAGES = 20
_MAX_CHARS = 60_000
_MAX_MARKERS = 256
_FORMATS = ("JPEG", "PNG", "WEBP", "BMP", "TIFF")
# Each tuple is one display line and its weakest OCR segment score, if known.
Lines = list[tuple[str, float | None]]


def _pixels(data: bytes, longest: int) -> Image.Image:
    check_bytes(data, MAX_DOCUMENT)
    try:
        with Image.open(io.BytesIO(data), formats=_FORMATS) as src:
            w, h = src.size
            if min(w, h) < 16 or max(w, h) > 16384 or w * h > 36_000_000:
                raise InputError("图片应不超过 3600 万像素，每边为 16 至 16384 像素。")
            if getattr(src, "is_animated", False) or getattr(src, "n_frames", 1) != 1:
                raise InputError("请选择单张静态图。多帧图片请拆分后导入。")
            src.thumbnail((longest, longest), Image.Resampling.LANCZOS)
            image = ImageOps.exif_transpose(src)
            # A new canvas cannot retain arbitrary EXIF, ICC, GPS or comments.
            rgb = Image.new("RGB", image.size, "white")
            if "A" in image.getbands() or "transparency" in image.info:
                layer = image.convert("RGBA")
                rgb.paste(layer, mask=layer.getchannel("A"))
            else:
                rgb.paste(image.convert("RGB"))
            return rgb
    except InputError:
        raise
    except Exception:
        raise InputError("无法读取这张静态图片。请使用完整的 JPEG、PNG、WebP、BMP 或 TIFF。") from None


def sanitize_photo(data: bytes) -> bytes:
    try:
        with _pixels(data, 1600) as rgb, io.BytesIO() as sink:
            rgb.save(sink, format="JPEG", quality=91, optimize=True, subsampling=0)
            return sink.getvalue()
    except InputError:
        raise
    except Exception:
        raise InputError("未能转换照片，请先缩小尺寸后再试。") from None


@lru_cache(maxsize=1)
def _ocr_engine() -> Any:
    # Import only on first use. Binding all three model_path values bypasses
    # the package's automatic model downloader, even if assets are missing.
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    import rapidocr

    model_dir = Path(rapidocr.__file__).resolve().parent / "models"
    paths = {
        "Det.model_path": model_dir / "PP-OCRv6_det_small.onnx",
        "Rec.model_path": model_dir / "PP-OCRv6_rec_small.onnx",
        "Cls.model_path": model_dir / "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
    }
    # The expected v3.10.1 recognition file carries its own character table.
    # Refuse a missing or replaced file instead of attempting a download.
    hashes = {
        "Det.model_path": "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
        "Rec.model_path": "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
        "Cls.model_path": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    }
    for key, asset in paths.items():
        if not asset.is_file():
            raise InputError("本地文字识别模型不完整，请修复离线运行包后重试。")
        with asset.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != hashes[key]:
                raise InputError("本地文字识别模型校验失败，请修复离线运行包后重试。")
    return rapidocr.RapidOCR(
        params={
            **{k: str(v) for k, v in paths.items()},
            "Global.log_level": "error",
            "Global.text_score": 0.55,
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
    )


def _clean_line(line: str) -> str:
    # Remove console and bidirectional control characters, preserve visible text.
    return " ".join(re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", line).split())


def _ocr(image: Image.Image) -> Lines:
    if max(image.size) / min(image.size) > 15:
        raise InputError("图片过长。请按页裁切，保留每项的名称、数值与单位。")
    try:
        with _OCR_LOCK:
            res = _ocr_engine()(image)
            if not res.txts or res.boxes is None:
                return []
            # OCR often returns test name, number and unit as different boxes.
            # Join only boxes at the same baseline, sorted from left to right.
            boxes = []
            for quad, text, confidence in zip(res.boxes, res.txts, res.scores, strict=True):
                xs, ys = quad[:, 0], quad[:, 1]
                line = _clean_line(text)
                if line:
                    boxes.append(
                        (
                            float(ys.mean()),
                            float(xs.min()),
                            float(ys.max() - ys.min()),
                            line,
                            float(confidence),
                        )
                    )
        rows: list[list[tuple[float, float, float, str, float]]] = []
        for box in sorted(boxes):
            if not rows or box[0] - rows[-1][0][0] > 0.46 * min(box[2], rows[-1][0][2]):
                rows.append([box])
            else:
                rows[-1].append(box)
        return [
            (" ".join(box[3] for box in sorted(row, key=lambda x: x[1])), min(box[4] for box in row))
            for row in rows
        ]
    except InputError:
        raise
    except Exception:
        raise InputError("本地文字识别未完成，请检查运行包或改用带可复制文字的 PDF。") from None


def _assemble(pages: list[tuple[str, Lines]], source: str) -> dict[str, Any]:
    result = blank("report", source)
    text: list[str] = []
    markers = result["markers"]
    warnings = result["warnings"]
    length = 0
    weak = 0
    clipped = False
    for page_number, (method, lines) in enumerate(pages, 1):
        if not lines:
            warnings.append(f"第 {page_number} 页未读到可靠文字。")
            continue
        text.append(f"〔第 {page_number} 页 · {method}〕")
        length += len(text[-1]) + 1
        for row_number, (line, confidence) in enumerate(lines, 1):
            length += len(line) + 1
            if length > _MAX_CHARS:
                clipped = True
                break
            text.append(line)
            if confidence is not None and confidence < 0.8:
                weak += 1
                continue
            markers.extend(parse_line(line, page_number, row_number, method))
        if clipped:
            break
    if clipped:
        warnings.append("可读文本超过 6 万字，后续内容未抽取。请按页拆分复查。")
    if len(markers) > _MAX_MARKERS:
        del markers[_MAX_MARKERS:]
        warnings.append("候选指标超过 256 项，仅展示前 256 项。")
    if not text:
        raise InputError("未读到可用文字。请检查页面方向、亮度和清晰度。")
    if any(method == "OCR" for method, _ in pages):
        warnings.append("已使用本地 OCR。小数点、单位和列位置可能识别有误，请对照原件逐项核对。")
    if weak:
        warnings.append(f"有 {weak} 行包含低把握的文字，仅保留文本，未提取数值。")
    if not markers:
        warnings.append("未发现名称、结果和单位齐全的已支持项目。可在抽取文本中核对。")
    else:
        warnings.append("抽取结果尚待核对。部位链接只用于浏览相关结构，不表示该部位存在异常。")
    result["text"] = "\n".join(text)
    result["pageCount"] = len(pages)
    compact = "".join(result["text"].upper().split())
    if any(notice in compact for notice in ("ALTEREGOSAMPLE", "仅供导入测试", "合成检查记录")):
        flag_sample(result)
    return result


def parse_image(data: bytes) -> dict[str, Any]:
    with _pixels(data, 2000) as rgb:
        lines = _ocr(rgb)
    if not lines:
        result = blank("photo", "静态图片")
        result["warnings"].append("未读到可靠文字。可用照片对照功能单独保存，图像内容不会被判读。")
        return result
    return _assemble([("OCR", lines)], "图片 · 离线 OCR")


def _scanned_body(page: Any) -> bool:
    """Detect a large embedded page image behind a selectable header."""
    import pypdfium2.raw as raw

    width, height = page.get_size()
    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=4):
        left, bottom, right, top = obj.get_bounds()
        if abs((top - bottom) * (right - left)) >= width * height * 0.35:
            return True
    return False


def _page(page: Any) -> tuple[str, Lines]:
    with closing(page.get_textpage()) as doc_text:
        if doc_text.count_chars() > 200_000:
            raise InputError("单页 PDF 文字过多，请拆分或另存为清晰图片。")
        text = doc_text.get_text_bounded()
    lines: Lines = [(s, None) for line in text.splitlines() if (s := _clean_line(line))]
    # A scanned page sometimes contains only a selectable page number.
    readable = sum(ch.isalnum() for ch in text)
    if any(parse_line(line, 1, 1, "PDF 文本") for line, _ in lines):
        return "PDF 文本", lines
    if readable >= 24 and not _scanned_body(page):
        return "PDF 文本", lines
    w, h = page.get_size()
    if not all(math.isfinite(x) and 8 <= x <= 14_400 for x in (w, h)) or max(w, h) / min(w, h) > 15:
        raise InputError("PDF 页面尺寸不适合本地文字识别，请另存为常规纸张尺寸。")
    scale = min(3.0, 2000 / max(w, h))
    with closing(page.render(scale=scale)) as bitmap, bitmap.to_pil() as image:
        scanned = _ocr(image.convert("RGB"))
    if scanned:
        return "OCR", scanned
    return ("PDF 文本" if lines else "OCR"), lines


def parse_pdf(data: bytes) -> dict[str, Any]:
    if b"%PDF-" not in data[:1024]:
        raise InputError("文件内容不是可识别的 PDF。")
    try:
        with _PDF_LOCK:
            import pypdfium2 as pdf

            with closing(pdf.PdfDocument(data)) as document:
                if not 1 <= len(document) <= _MAX_PAGES:
                    raise InputError("一次支持 1 至 20 页 PDF。请按页码拆分后再导入。")
                pages = []
                for i in range(len(document)):
                    with closing(document[i]) as page:
                        pages.append(_page(page))
    except InputError:
        raise
    except Exception:
        raise InputError("无法读取这份 PDF，请提供完整、未加密的报告。") from None
    source = "PDF · 离线 OCR" if any(m == "OCR" for m, _ in pages) else "PDF 文本"
    return _assemble(pages, source)
