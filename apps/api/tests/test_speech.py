"""In-memory RIFF, service isolation and optional real ASR checks. No microphone."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import struct
import subprocess

import pytest

from app import speech


def _chunk(name: bytes, body: bytes) -> bytes:
    return name + struct.pack("<I", len(body)) + body + bytes(len(body) % 2)


def _riff(*chunks: bytes) -> bytes:
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


_FORMAT = struct.pack("<HHIIHH", 1, 1, 16000, 32000, 2, 16)
_FMT = _chunk(b"fmt ", _FORMAT)
_PCM = struct.pack("<hh", -1024, 1024) * 8000
_DATA = _chunk(b"data", _PCM)
_WAV = _riff(_FMT, _DATA)


def test_riff_accepts_boundary_lengths_and_standard_metadata():
    assert speech._extract_pcm(_WAV) == _PCM
    long_audio = _PCM * 40
    extended = _chunk(b"fmt ", _FORMAT + b"\0\0")
    audio = _riff(extended, _chunk(b"JUNK", b"odd"), _chunk(b"data", long_audio))
    assert speech._extract_pcm(audio) == long_audio


@pytest.mark.parametrize("invalid", [
    b"", b"x" * 60, _WAV[1:], _WAV[:-1], _WAV + b"x",
    _riff(_FMT, _DATA[:-2]), _riff(_DATA, _FMT), _riff(_FMT, _FMT, _DATA),
    _riff(_FMT, _DATA, _DATA), _riff(_FMT, _DATA, b"partial"),
    _riff(_FMT, _chunk(b"data", _PCM + b"a")),
    _riff(_FMT, _chunk(b"data", _PCM[:-2])),
    _riff(_FMT, _chunk(b"data", _PCM * 40 + b"xx")),
    _riff(_FMT, _DATA, _chunk(b"LIST", bytes(speech.MAX_BYTES))),
    _riff(_chunk(b"fmt ", _FORMAT + b"\x01\0"), _DATA),
])
def test_malformed_and_out_of_range_wavs_rejected_before_decoding(invalid):
    with pytest.raises(ValueError):
        speech.transcribe(invalid)


@pytest.mark.parametrize("field, value", [(0, 3), (1, 2), (2, 44100), (3, 1), (4, 4), (5, 8)])
def test_pcm_fields_are_checked_individually(field, value):
    fields = list(struct.unpack("<HHIIHH", _FORMAT))
    fields[field] = value
    with pytest.raises(ValueError, match="PCM"):
        speech.transcribe(_riff(_chunk(b"fmt ", struct.pack("<HHIIHH", *fields)), _DATA))


@pytest.mark.parametrize("silence", [bytes(32000), b"\xff\x7f" * 16000, b"\0\0\x05\0" * 8000])
def test_silence_and_constant_signal_do_not_start_worker(monkeypatch, silence):
    monkeypatch.setattr(speech, "_model_dir", lambda: pytest.fail("unnecessary model load"))
    with pytest.raises(ValueError, match="没有听清"):
        speech.transcribe(_riff(_FMT, _chunk(b"data", silence)))


def test_unavailable_model_and_dependencies_have_localized_status(monkeypatch, tmp_path):
    monkeypatch.setenv("ALTER_EGO_SPEECH_MODEL", str(tmp_path))
    monkeypatch.setattr(speech, "find_spec", lambda _: None)
    state = speech.status()
    assert state["offline"] and not state["available"] and "组件" in state["reason"]
    assert state["minSeconds"] == 1 and state["maxSeconds"] == 40
    assert str(tmp_path) not in json.dumps(state, ensure_ascii=False)
    monkeypatch.setattr(speech, "find_spec", lambda _: True)
    with pytest.raises(RuntimeError, match="模型缺失"):
        speech.transcribe(_WAV)
    (tmp_path / speech._FILES["encoder"]).write_bytes(b"partial model")
    assert "校验" in speech.status()["reason"]


def test_worker_input_is_only_pcm_and_unicode_output_is_preserved(monkeypatch, tmp_path):
    folder = tmp_path / "本地 语音"
    monkeypatch.setattr(speech, "_model_dir", lambda: folder)

    def run(command, **options):
        assert options["input"] == _PCM and options["cwd"] == folder
        assert command[-1] == "--decode" and not options.get("shell")
        assert options["timeout"] > 0 and options["check"]
        assert options["stderr"] == subprocess.DEVNULL
        with pytest.raises(RuntimeError, match="正在处理"):
            speech.transcribe(_WAV)
        return subprocess.CompletedProcess(command, 0, "  昨晚睡得很好  ".encode())

    monkeypatch.setattr(speech.subprocess, "run", run)
    assert speech.transcribe(_WAV) == "昨晚睡得很好"


@pytest.mark.parametrize("error", [
    subprocess.TimeoutExpired("local-worker", 45),
    subprocess.CalledProcessError(2, "local-worker"),
    OSError("private path"),
])
def test_worker_failure_is_sanitized_and_slot_released(monkeypatch, tmp_path, error):
    monkeypatch.setattr(speech, "_model_dir", lambda: tmp_path)

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(speech.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="本机语音识别") as exc:
        speech.transcribe(_WAV)
    assert "private path" not in str(exc.value)
    monkeypatch.setattr(
        speech.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0, b" ")
    )
    with pytest.raises(ValueError, match="没有听清"):
        speech.transcribe(_WAV)


def test_local_model_on_synthetic_input():
    """Exercise a real decoder without requiring access to a recording device."""
    file = os.environ.get("ALTER_EGO_SPEECH_TEST_WAV")
    state = speech.status()
    if not file and not state["available"]:
        pytest.skip(state["reason"])
    assert state["available"]
    # This tone clears the silence threshold, so the worker actually loads the model.
    tone = (int(5000 * math.sin(math.tau * 440 * i / 16000)) for i in range(16000))
    with pytest.raises(ValueError, match="没有听清"):
        speech.transcribe(_riff(_FMT, _chunk(b"data", struct.pack("<16000h", *tone))))
    if file:
        text = speech.transcribe(Path(file).read_bytes())
        assert "左肩" in text and "疼" in text
