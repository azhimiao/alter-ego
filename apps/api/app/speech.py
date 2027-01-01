"""Local speech-to-text. Only the browser captures audio, with the user's permission."""

from __future__ import annotations

from array import array
from functools import lru_cache
import hashlib
from importlib.util import find_spec
import os
from pathlib import Path
import struct
import subprocess
import sys
from threading import BoundedSemaphore


SAMPLE_RATE = 16_000
MAX_SECONDS = 40
MAX_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 4096  # Includes space for RIFF metadata.
_DEFAULT_DIR = Path(__file__).resolve().parents[3] / "runtime" / "models" / "speech"
_FILES = {
    "encoder": "encoder-epoch-99-avg-1.int8.onnx",
    "decoder": "decoder-epoch-99-avg-1.onnx",
    "joiner": "joiner-epoch-99-avg-1.int8.onnx",
    "tokens": "tokens.txt",
}
_HASHES = {
    "encoder": "db6f51551762e40e549166fe041ea3e45464370b595e9ad23f06478ec3794fbb",
    "decoder": "89be509a83175261695bdef5fd1c7b9ab1129a663d1284e7ba9f8507b21e0906",
    "joiner": "bdda356d6f9b8c2d7cee9ee0e26075fa537490f7fd06520be408d287073667b9",
    "tokens": "a8e0e4ec53810e433789b54a5c0134a7eaa2ffca595a6334d54c00da858841d3",
}
_SLOT = BoundedSemaphore(1)
# Mild decoding bias for commonly confused terms. Never rewrite a finished transcript.
_HOTWORDS = "心率/血压/血氧/睡眠/肩颈/呼吸/后背"
_BAD_WAV = "请使用单声道、16 kHz、16 位 PCM 格式的 WAV 录音。"
_NO_SPEECH = "没有听清语音，请靠近麦克风重录，或用键盘输入。"


@lru_cache(maxsize=8)
def _sha256(path: Path, size: int, mtime_ns: int) -> str:
    # A file change invalidates its cached checksum. Audio never enters this cache.
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _model_dir() -> Path:
    if not find_spec("sherpa_onnx") or not find_spec("numpy"):
        raise RuntimeError("缺少离线语音组件，请使用完整的本机启动包。")
    folder = Path(os.environ.get("ALTER_EGO_SPEECH_MODEL") or _DEFAULT_DIR)
    try:
        for key, name in _FILES.items():
            path = folder / name
            info = path.stat()
            if _sha256(path, info.st_size, info.st_mtime_ns) != _HASHES[key]:
                raise RuntimeError("语音模型校验未通过，请恢复完整的本机模型。")
    except OSError:
        raise RuntimeError("本机语音模型缺失或无法读取，请检查启动包。") from None
    return folder


def status() -> dict:
    """Check local dependencies and files without opening audio devices or loading ONNX."""
    reason = ""
    try:
        _model_dir()
    except RuntimeError as exc:
        reason = str(exc)
    return {
        "available": not reason,
        "engine": "sherpa-onnx",
        "model": "Zipformer Small zh-en",
        "offline": True,
        "reason": reason,
        "minSeconds": 1,
        "maxSeconds": MAX_SECONDS,
        "maxBytes": MAX_BYTES,
    }


def _extract_pcm(data: bytes) -> bytes:
    """Accept a single uncompressed PCM stream, including WAVEFORMATEX headers."""
    if not isinstance(data, bytes) or not 44 <= len(data) <= MAX_BYTES:
        raise ValueError("请录制 1 至 40 秒的 WAV 语音。")
    riff, length, kind = struct.unpack_from("<4sI4s", data)
    if riff != b"RIFF" or length != len(data) - 8 or kind != b"WAVE":
        raise ValueError(_BAD_WAV)
    cursor = 12
    formatted = False
    pcm = None
    while cursor + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, cursor)
        start = cursor + 8
        end = start + size
        if end > len(data):
            raise ValueError(_BAD_WAV)
        if tag == b"fmt ":
            if formatted or size not in (16, 18) or (size == 18 and data[end - 2:end] != b"\0\0"):
                raise ValueError(_BAD_WAV)
            fmt = struct.unpack_from("<HHIIHH", data, start)
            if fmt != (1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16):
                raise ValueError(_BAD_WAV)
            formatted = True
        elif tag == b"data":
            if not formatted or pcm is not None or size % 2:
                raise ValueError(_BAD_WAV)
            if not SAMPLE_RATE * 2 <= size <= SAMPLE_RATE * 2 * MAX_SECONDS:
                raise ValueError("录音时长应为 1 至 40 秒。")
            pcm = data[start:end]
        cursor = end + (size % 2)  # RIFF pads odd-length chunks to an even boundary.
    if cursor != len(data) or pcm is None:
        raise ValueError(_BAD_WAV)
    return pcm


def transcribe(data: bytes) -> str:
    """Decode one utterance. Invalid or silent input raises ValueError, service errors RuntimeError."""
    pcm = _extract_pcm(data)
    samples = array("h", pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    if max(samples) - min(samples) < 48:
        raise ValueError(_NO_SPEECH)
    folder = _model_dir()
    if not _SLOT.acquire(blocking=False):
        raise RuntimeError("正在处理另一段录音，请稍后再试。")
    try:
        # Relative names avoid Windows token-file encoding issues. An isolated worker
        # also keeps the ASR and OCR builds of onnxruntime.dll out of the same process.
        result = subprocess.run(
            [sys.executable, "-B", "-P", str(Path(__file__).resolve()), "--decode"],
            cwd=folder,
            input=pcm,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=45,
            check=True,
        )
        text = result.stdout.decode("utf-8").strip()
    except subprocess.TimeoutExpired:
        raise RuntimeError("本机语音识别超时，请尝试缩短录音。") from None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise RuntimeError("本机语音识别失败，请检查启动包或使用键盘输入。") from None
    finally:
        _SLOT.release()
    if not text:
        raise ValueError(_NO_SPEECH)
    return text


def _decode(pcm: bytes) -> str:
    import numpy as np
    import sherpa_onnx

    samples = np.frombuffer(pcm, dtype="<i2")
    recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
        **_FILES,
        model_type="zipformer",
        provider="cpu",
        num_threads=2,
        sample_rate=SAMPLE_RATE,
        decoding_method="modified_beam_search",
        hotwords_score=0.75,
        max_active_paths=4,
        enable_endpoint_detection=False,
    )
    stream = recognizer.create_stream(_HOTWORDS)
    stream.accept_waveform(SAMPLE_RATE, samples.astype(np.float32) / 32768.0)
    # Flush the last chunk even if the user stopped immediately after the last word.
    stream.accept_waveform(SAMPLE_RATE, np.zeros(int(0.8 * SAMPLE_RATE), dtype=np.float32))
    stream.input_finished()
    while recognizer.is_ready(stream):
        recognizer.decode_stream(stream)
    return recognizer.get_result(stream)


if __name__ == "__main__" and sys.argv[1:] == ["--decode"]:
    sys.stdout.buffer.write(_decode(sys.stdin.buffer.read(MAX_BYTES)).encode("utf-8"))
