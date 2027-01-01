"""Local, clothed surface estimation. Never store or return photograph pixels.

Widths and depths are fractions of apparent standing height, not anthropometry.
The model is used only for a silhouette and a short-lived pose quality check.
"""

from __future__ import annotations

import base64
import hashlib
import io
import threading
from functools import lru_cache
from typing import NamedTuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from .common import RUNTIME

_MAX_BYTES = 20 * 1024 * 1024
_PATH = RUNTIME / "models" / "segmentation" / "pose_estimation_mediapipe_2023mar.onnx"
_HASH = "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f"
_LOCK = threading.Lock()
_LEVELS = (0.94, 0.82, 0.73, 0.62, 0.53, 0.42, 0.20)
_LABELS = ("头部", "肩部", "胸部", "腰部", "髋部", "大腿", "小腿")
# Broad acceptance limits for bad silhouettes, not reference ranges or fitted values.
_FRONT_LIMITS = (
    (0.055, 0.18),
    (0.14, 0.40),
    (0.10, 0.36),
    (0.085, 0.35),
    (0.095, 0.35),
    (0.037, 0.175),
    (0.023, 0.14),
)
_SIDE_LIMITS = (
    (0.06, 0.21),
    (0.055, 0.27),
    (0.065, 0.29),
    (0.055, 0.31),
    (0.06, 0.31),
    (0.04, 0.215),
    (0.023, 0.15),
)
_CROP = "请拍一张完整的全身照，头顶、双脚和双手都要在画面内，四周留白。"
_POSE = "未识别到清晰的单人站姿。请在简洁背景前直立，镜头保持水平，让全身占画面高度约八成。"


class _Projection(NamedTuple):
    spans: list[float]
    preview: str
    warnings: list[str]


class _PhotoError(ValueError):
    """A message that is safe to surface without decoder or input metadata."""


@lru_cache(maxsize=1)
def _session():
    try:
        import onnxruntime as ort

        ort.disable_telemetry_events()
        data = _PATH.read_bytes()
        if hashlib.sha256(data).hexdigest() != _HASH:
            raise ValueError()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        return ort.InferenceSession(data, opts, providers=["CPUExecutionProvider"])
    except Exception:  # noqa: BLE001 - Keep native loader diagnostics off the API.
        raise ValueError("本地轮廓模型未能加载或校验失败，请检查离线包是否完整。") from None


def _image(data: bytes) -> np.ndarray:
    if not isinstance(data, bytes) or not data:
        raise ValueError("图片为空，请重新选择。")
    if len(data) > _MAX_BYTES:
        raise ValueError("每张照片最多 20 MiB，请先缩小原图。")
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as src:
            if src.width * src.height > 32_000_000 or max(src.size) > 16384:
                raise _PhotoError("照片过大，请缩小到 3200 万像素以内，单边不超过 16384 像素。")
            if getattr(src, "is_animated", False) or getattr(src, "n_frames", 1) != 1:
                raise _PhotoError("请选择一张静态图片。")
            width, height = src.size
            if src.getexif().get(274) in (5, 6, 7, 8):
                width, height = height, width
            if width < 240 or height < 480 or width > 1.3 * height or width < 0.23 * height:
                raise _PhotoError("请使用宽至少 240、高至少 480 像素的竖幅全身照，避免过窄或过宽。")
            src.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            rgb = ImageOps.exif_transpose(src)
            out = Image.new("RGB", rgb.size, "white")
            if "A" in rgb.getbands() or "transparency" in rgb.info:
                rgba = rgb.convert("RGBA")
                out.paste(rgba, mask=rgba.getchannel("A"))
            else:
                out.paste(rgb.convert("RGB"))
            return np.asarray(out, dtype=np.uint8)
    except _PhotoError:
        raise
    except Exception:  # noqa: BLE001 - Decoder errors can include image metadata.
        raise ValueError("无法读取照片，请使用完整的 JPEG、PNG 或 WebP 图片。") from None


def _largest(mask: np.ndarray):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if count < 2:
        raise ValueError(_POSE)
    order = np.argsort(stats[1:, cv2.CC_STAT_AREA])[::-1] + 1
    i = int(order[0])
    _, h, area = stats[i, 2:]
    for j in order[1:]:
        other = stats[j]
        if other[4] > area * 0.20 and other[3] > h * 0.48:
            raise ValueError("画面中有多个明显轮廓，请只拍一个人，避开镜子和大块阴影。")
    if area < mask.size * 0.03 or area > mask.size * 0.85 or h < 0.52 * mask.shape[0]:
        raise ValueError(_POSE)
    return (labels == i).astype(np.uint8)


def _matte(photo: np.ndarray, model_mask: np.ndarray) -> np.ndarray:
    """Snap to an observed boundary only for very uniform backgrounds."""
    h, w = photo.shape[:2]
    k = max(2, min(h, w) // 72)
    border = np.concatenate(
        [part.reshape(-1, 3) for part in (photo[:k], photo[-k:], photo[:, :k], photo[:, -k:])]
    )
    bg = np.median(border, axis=0).astype(np.int16)
    spread = np.percentile(np.abs(border.astype(np.int16) - bg).max(axis=1), 90)
    if spread > 15:
        return model_mask
    diff = np.abs(photo.astype(np.int16) - bg).max(axis=2)
    likely = (diff > max(24, 3 * spread)).astype(np.uint8)
    likely = cv2.morphologyEx(likely, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    intersection = np.count_nonzero(model_mask & likely)
    # A learned mask may complete a cropped head or bridge missing body parts.
    # On near-flat backgrounds check against the visible photograph before
    # using the model, including when that shortcut is ultimately discarded.
    _, top, _, stature = cv2.boundingRect(model_mask)
    visible = np.count_nonzero(model_mask & likely, axis=1)
    predicted = np.count_nonzero(model_mask, axis=1)
    missing = (predicted > 0.04 * stature) & (visible < 0.15 * predicted)
    if missing.sum() > 0.024 * stature:
        raise ValueError("轮廓有部分缺失或与背景过于相近，请完整取景，选择与衣物反差明显的背景。")
    crown = np.flatnonzero(visible[top : top + int(0.10 * stature)] > 1)
    if len(crown) and (crown[0] > 0.018 * stature or visible[top + crown[0]] > 0.063 * stature):
        raise ValueError(_CROP)
    if intersection < np.count_nonzero(model_mask) * 0.86:
        return model_mask
    # An extra distinct person can be absent from a single-person pose mask.
    refined = _largest(likely)
    overlap = np.count_nonzero(model_mask & refined)
    union = np.count_nonzero(model_mask | refined)
    if overlap / max(1, union) < 0.81:
        return model_mask
    # Limit changes to the vicinity of the network's silhouette.
    kernel = np.ones((2 * (h // 53) + 1,) * 2, np.uint8)
    return _largest((refined & cv2.dilate(model_mask, kernel)) | cv2.erode(model_mask, kernel))


def _infer(photo: np.ndarray):
    h, w = photo.shape[:2]
    if max(np.ptp(photo, axis=(0, 1))) < 16:
        raise ValueError("图片对比度过低，无法区分人物与背景。")
    size = max(w, h)
    x, y = (size - w) // 2, (size - h) // 2
    # Model expects an upright RGB square. Do not stretch portrait photographs.
    square = cv2.copyMakeBorder(photo, y, size - h - y, x, size - w - x, cv2.BORDER_REPLICATE)
    frame = cv2.resize(square, (256, 256), interpolation=cv2.INTER_AREA)
    model = _session()
    try:
        points, confidence, logits = model.run(
            ["Identity", "Identity_1", "Identity_2"],
            {"input_1": frame[None].astype(np.float32) / 255.0},
        )
    except Exception:  # noqa: BLE001 - Keep native provider diagnostics off the API.
        raise ValueError("本地轮廓识别失败，请尝试另一张照片。") from None
    if not np.isfinite(confidence).all() or confidence.item() < 0.65:
        raise ValueError(_POSE)
    joints = points.reshape(-1, 5)[:33].copy()
    if not np.isfinite(joints).all() or not np.isfinite(logits).all():
        raise ValueError(_POSE)
    joints[:, :2] = joints[:, :2] * (size / 256.0) - [x, y]
    predicted = cv2.resize(logits[0, :, :, 0], (size, size), interpolation=cv2.INTER_LINEAR)
    main = _largest(predicted[y : y + h, x : x + w] > 0)
    mask = _matte(photo, main)
    xx, yy, ww, hh = cv2.boundingRect(mask)
    margin = min(xx, yy, w - xx - ww, h - yy - hh)
    if margin < max(2, 0.007 * h):
        raise ValueError(_CROP)
    return mask, joints


def _quality(mask: np.ndarray, joints: np.ndarray, side: bool) -> None:
    x, y, w, h = cv2.boundingRect(mask)
    if not (0.52 <= h / mask.shape[0] <= 0.986) or not (0.09 <= w / h <= 0.84):
        raise ValueError(_POSE)
    # Presence logits are checked in addition to pose confidence. The hidden
    # leg in a profile need not have a high visibility score.
    for a, low, high in [(11, 0.69, 0.905), (23, 0.39, 0.655), (25, 0.13, 0.44), (27, 0.002, 0.18)]:
        center = joints[a : a + 2].mean(axis=0)
        if (
            max(joints[a : a + 2, 4]) < 0.1
            or not low < 1 - (center[1] - y) / h < high
            or not x < center[0] < x + w
        ):
            raise ValueError(_CROP)
    if not 0.015 < (joints[0, 1] - y) / h < 0.18:
        raise ValueError(_CROP)
    if joints[31:33, 1].mean() > y + 1.014 * h:
        raise ValueError(_CROP)
    if abs(joints[11, 1] - joints[12, 1]) > h * 0.09:
        raise ValueError("双肩倾斜较大，请站直，保持相机水平。")
    shoulder = abs(joints[11, 0] - joints[12, 0]) / h
    if side and shoulder > 0.103:
        raise ValueError("请完全侧身拍摄，保持肩膀前后重叠，也可以先只用正面照。")
    if not side and shoulder < 0.105:
        raise ValueError("请面向镜头站直，双肩平行于画面。")
    if abs(joints[11:13, 0].mean() - joints[23:25, 0].mean()) > 0.12 * h:
        raise ValueError(_POSE)
    if abs(joints[11:13, 0].mean() - joints[27:29, 0].mean()) > 0.13 * h:
        raise ValueError("身体或画面倾斜较大，请保持相机水平，站直后重拍。")


def _segments(row: np.ndarray) -> list[tuple[int, int]]:
    steps = np.flatnonzero(np.diff(row, prepend=0, append=0))
    return [(int(a), int(b)) for a, b in steps.reshape(-1, 2) if b - a >= 2]


def _widths(mask: np.ndarray, joints: np.ndarray, side: bool):
    _, y, _, h = cv2.boundingRect(mask)
    scale = int(h)
    shoulders = joints[11:13, :2].mean(axis=0)
    hips = joints[23:25, :2].mean(axis=0)
    warnings = []
    # For each row, identify the run that contains the projected trunk axis.
    # A separated hand, arm or other small contour cannot inflate its width.
    body = np.zeros((scale, 2), float)
    legs = np.zeros(scale, float)
    gaps = np.zeros(scale, bool)
    for r in range(scale):
        v = (y + r - shoulders[1]) / max(hips[1] - shoulders[1], 1)
        center = shoulders[0] + np.clip(v, 0, 1) * (hips[0] - shoulders[0])
        runs = _segments(mask[y + r])
        if not runs:
            continue
        trunk = min(runs, key=lambda ab: max(ab[0] - center, center - ab[1], 0))
        if r / h < 0.14 or (trunk[0] - 0.024 * h < center < trunk[1] + 0.024 * h):
            body[r] = trunk
            gaps[r] = any(b < trunk[0] and b - a > 0.012 * h for a, b in runs) and any(
                a > trunk[1] and b - a > 0.012 * h for a, b in runs
            )
        if 0.52 < r / h < 0.93:
            widths = sorted((b - a for a, b in runs if b - a > 0.018 * h), reverse=True)
            if side and widths:
                legs[r] = widths[0]
            elif len(widths) >= 2 and widths[1] > 0.48 * widths[0]:
                legs[r] = (widths[0] + widths[1]) / 2
    rows = np.arange(scale) / h
    width = body[:, 1] - body[:, 0]
    torso_band = (rows > 0.30) & (rows < 0.45) & (width > 0)
    if torso_band.sum() < 0.08 * h:
        raise ValueError("腰部边界不清，请露出躯干两侧轮廓。")
    baseline = np.percentile(width[torso_band], 35)
    if not side:
        free = gaps[int(0.32 * h) : int(0.46 * h)].sum()
        if free < 0.032 * h:
            raise ValueError("双臂遮住了躯干，请让手臂与腰部两侧留出明显空隙，再拍一张正面照。")
    else:
        # Suppress a crossing sleeve in the side view using the nearest clear
        # contour on that same side. No depth comes from a frontal template.
        left = body[torso_band, 0]
        right = body[torso_band, 1]
        edges = [np.percentile(left, 65), np.percentile(right, 35)]
        for edge, sign in ((0, -1), (1, 1)):
            excess = sign * (body[:, edge] - edges[edge])
            occluded = (
                (excess > max(0.039 * h, baseline * 0.28))
                & (rows > 0.135)
                & (rows < 0.49)
                & (width > 0)
            )
            if np.any(occluded):
                clear = (rows > 0.16) & (rows < 0.495) & (~occluded) & (width > 0)
                if clear.sum() < 0.08 * h:
                    raise ValueError("侧面手臂遮挡过多。请让手臂向前，露出腰臀轮廓。")
                body[occluded, edge] = np.interp(rows[occluded], rows[clear], body[clear, edge])
                warnings.append("侧面有手臂或衣物遮挡，肩胸部分边界取自相邻的清晰轮廓。")
        width = body[:, 1] - body[:, 0]

    results = []
    for i, level in enumerate(_LEVELS):
        values = width if i < 5 else legs
        valid = values > 0
        if not side and 2 <= i <= 4:
            # If sleeves join the torso at this level, interpolate from the
            # nearest unoccluded rows below the armpits rather than count arms.
            valid &= values < baseline * 1.34
            valid &= rows > 0.244
            if i == 2:
                valid &= gaps
        dist = np.abs(rows - (1 - level))
        good = valid & (dist < 0.009)
        if good.sum() < max(3, 0.008 * h):
            radius = 0.08 if i in (2, 5) else 0.04
            near = np.flatnonzero(valid & (dist < radius))
            if len(near) < 3:
                if i >= 5:
                    raise ValueError("双腿轮廓无法分开，请露出完整双腿，正面拍摄时两脚稍微分开。")
                raise ValueError(f"{_LABELS[i]}边界不清，请更换背景或调整站姿。")
            good = near[np.argsort(dist[near])[: max(3, h // 80)]]
            warnings.append(f"{_LABELS[i]}目标高度有遮挡，改用邻近可分辨的轮廓。")
        measure = float(np.median(values[good]) / h)
        lo, hi = (_SIDE_LIMITS if side else _FRONT_LIMITS)[i]
        if not lo <= measure <= hi:
            raise ValueError(f"{_LABELS[i]}轮廓无法可靠分离，请穿合身衣物，露出完整轮廓后重拍。")
        results.append(round(measure, 5))
    return results, list(dict.fromkeys(warnings))


def _preview(mask: np.ndarray) -> str:
    x, y, w, h = cv2.boundingRect(mask)
    # Fresh two-colour output, no input RGB, metadata or photo background.
    width = round(w * 260 / h)
    coverage = cv2.resize(
        mask[y : y + h, x : x + w] * 255, (width, 260), interpolation=cv2.INTER_AREA
    )
    shape = Image.new("RGBA", (width, 260), (31, 119, 171, 255))
    shape.putalpha(Image.fromarray(coverage))
    preview = Image.new("RGBA", (240, 276), (0, 0, 0, 0))
    preview.paste(shape, ((240 - width) // 2, 8))
    buf = io.BytesIO()
    preview.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _project(data: bytes, side: bool) -> _Projection:
    try:
        mask, joints = _infer(_image(data))
        _quality(mask, joints, side)
        spans, warnings = _widths(mask, joints, side)
        return _Projection(spans, _preview(mask), warnings)
    except ValueError as exc:
        raise ValueError(("侧面照" if side else "正面照") + " · " + str(exc)) from None


def fit_photos(front: bytes, side: bytes | None = None) -> dict:
    """Measure seven external sections. Originals and keypoints stay in RAM."""
    with _LOCK:
        f = _project(front, False)
        s = _project(side, True) if side is not None else None
    warnings = f.warnings + (s.warnings if s else ["仅正面照提供宽度，前后厚度沿用参考模型。"])
    warnings.append("截面取自穿衣轮廓，会受衣物、姿势和透视影响，只用于分身外观。")
    return {
        "sections": [
            {"level": level, "width": f.spans[i], "depth": s.spans[i] if s else None}
            for i, level in enumerate(_LEVELS)
        ],
        "warnings": list(dict.fromkeys(warnings)),
        "front": f.preview,
        "side": s.preview if s else None,
    }
