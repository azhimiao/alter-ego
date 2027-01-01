"""Normalize units and preserve how each daily observation was obtained."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .common import MAX_DAYS, MAX_SERIES_ITEMS, InputError, blank, flag_sample


def clean(value: Any) -> str:
    if value is None or isinstance(value, (bool, dict, list)):
        return ""
    return unicodedata.normalize("NFKC", str(value)).strip()


def key(value: str) -> str:
    return re.sub(r"[\s_\-./():（）\[\]]", "", clean(value).casefold())


def as_time(value: Any) -> datetime | None:
    """Keep the recorded local calendar day, including timestamps with an offset."""
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        try:
            if 1e12 <= value < 1e13:
                value /= 1000
            if 1e9 <= value < 1e10:
                return datetime.fromtimestamp(value, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    s = clean(value)
    if not 8 <= len(s) <= 48:
        return None
    if re.fullmatch(r"\d{10}|\d{13}", s):
        return as_time(int(s))
    s = s.replace("年", "-").replace("月", "-").replace("日", "").replace("/", "-")
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?=\D|$)", s)
    if m:
        s = f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" + s[m.end() :]
    s = re.sub(r"(?<=[T ])(\d)(?=:)", r"0\1", s)
    try:
        # datetime.fromisoformat also handles "YYYY-MM-DD hh:mm:ss +0800".
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def instant(at: datetime) -> float:
    # Unzoned stamps describe local wall time. Never apply the host's timezone.
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).timestamp()


# These are format and corruption guards, not clinical reference ranges.
_LIMITS = {
    "hr": (1, 400),
    "rest": (1, 400),
    "hrv": (0, 5000),
    "sleep": (0, 24),
    "asleep": (0, 24),
    "steps": (0, 1_000_000),
    "stepDelta": (0, 1_000_000),
    "stress": (0, 10),
    "mood": (0, 10),
    "pain": (0, 10),
    "breathing": (0.01, 200),
}
_FACTORS = {
    "hr": {1: ("bpm", "count/min", "beats/min", "beat/min", "次/分", "次/分钟", "每分钟", "/min", "1/min")},
    "hrv": {1: ("ms", "msec", "毫秒", "milliseconds"), 1000: ("s", "sec", "seconds", "秒")},
    "sleep": {
        1: ("h", "hr", "hours", "hour", "hrs", "小时", "时"),
        1 / 60: ("m", "min", "mins", "minutes", "minute", "分", "分钟"),
        1 / 3600: ("s", "sec", "seconds", "秒"),
    },
    "steps": {1: ("步", "步数", "steps", "step", "count", "counts")},
    "breathing": {1: ("count/min", "breaths/min", "/min", "次/分", "次/分钟", "rpm", "brpm", "1/min")},
    "score": {1: ("分", "score", "0-10", "/10", "0~10", "0–10", "0至10", "0-10分")},
}
_UNITS = {
    name: {unit: factor for factor, units in group.items() for unit in units}
    for name, group in _FACTORS.items()
}
_NUMERIC = re.compile(r"^\+?(\d+(?:\.\d+)?|\.\d+)\s*([^\d.].*)?$")
_DURATION = re.compile(r"^(\d{1,2})(?:小时|时|h)\s*(?:(\d{1,2})(?:分钟|分|m)?)?$")
_HH_MM = re.compile(r"^(\d{1,2}):(\d\d)(?::(\d\d))?$")


def _category(metric: str) -> str:
    category = {"rest": "hr", "stepDelta": "steps", "asleep": "sleep"}.get(metric, metric)
    if category in {"stress", "pain", "mood"}:
        return "score"
    return category


def same_unit(metric: str, given: str, expected: str) -> bool:
    units = _UNITS[_category(metric)]
    return units.get(clean(given).lower().replace(" ", "")) == units[expected]


def number(metric: str, raw: Any, unit: str = "") -> float | None:
    s = clean(raw).lower()
    if not s or len(s) > 72 or metric not in _LIMITS:
        return None
    category = _category(metric)
    units = _UNITS[category]
    if category == "sleep" and (duration := _HH_MM.fullmatch(s) or _DURATION.fullmatch(s)):
        if unit and units.get(clean(unit).lower()) != 1:
            return None
        h = int(duration[1])
        minutes = int(duration[2] or 0)
        seconds = int(duration[3] or 0) if duration.re is _HH_MM else 0
        if minutes >= 60 or seconds >= 60:
            return None
        v = h + minutes / 60 + seconds / 3600
    else:
        if category == "steps" and re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
            s = s.replace(",", "")
        if not (m := _NUMERIC.fullmatch(s)):
            return None
        suffix = (m[2] or "").strip()
        u = clean(unit).lower().replace(" ", "")
        if suffix and u and units.get(suffix) != units.get(u):
            return None
        suffix = suffix or u
        if suffix and suffix not in units:
            return None
        v = float(m[1]) * units.get(suffix, 1)
    low, high = _LIMITS[metric]
    if not math.isfinite(v) or not low <= v <= high:
        return None
    if category == "steps" and not v.is_integer():
        return None
    return v


@dataclass(slots=True)
class Samples:
    total: float = 0
    count: int = 0
    largest: float = 0

    def add(self, val: float) -> None:
        self.total += val
        self.count += 1
        self.largest = max(self.largest, val)

    def aggregate(self, metric: str) -> float:
        if metric in ("stepDelta", "asleep"):
            return self.total
        if metric in ("steps", "sleep"):
            # Repeated daily summaries are not independent segments.
            return self.largest
        return self.total / self.count


# Named sleep states and their HealthKit raw values. In-bed and awake are excluded.
_SLEEP = {
    "asleep",
    "asleepunspecified",
    "asleepcore",
    "asleepdeep",
    "asleeprem",
    "core",
    "deep",
    "rem",
    "light",
    "深睡",
    "浅睡",
    "核心睡眠",
    "快速眼动",
    "浅度睡眠",
    "深度睡眠",
    "快速眼动睡眠",
    "已睡",
    "睡着",
    "1",
    "3",
    "4",
    "5",
}
_AWAKE = {"2", "awake", "清醒"}
_IN_BED = {"0", "inbed", "卧床", "在床"}


class Daily:
    """A bounded accumulator. Device labels never contain names from the input."""

    def __init__(self, source: str, file_bytes: bytes) -> None:
        self.source = source
        self.synthetic = False
        self.fallback = "文件 · " + hashlib.sha256(file_bytes).hexdigest()[:12]
        self.days: dict[str, dict[tuple[str, int], Samples]] = defaultdict(dict)
        self.nights: dict[int, list[tuple[float, float, str]]] = defaultdict(list)
        self.awake: dict[int, list[tuple[float, float]]] = defaultdict(list)
        self.devices: dict[str, int] = {}
        self.labels: dict[int, str] = {}
        self.hrvs: set[str] = set()
        self.notes: Counter[str] = Counter()
        self.warnings: list[str] = []
        self.count = 0
        self.seen: set[tuple[Any, ...]] = set()

    def note(self, message: str) -> None:
        self.notes[message] += 1

    def device(self, name: Any) -> int:
        alias = clean(name)
        if alias in self.devices:
            return self.devices[alias]
        if len(self.devices) >= 128 or len(alias) > 1024:
            raise InputError("同一文件的记录来源过多。请按设备拆分后再导入。")
        device = len(self.devices) + 1
        self.devices[alias] = device
        # Keep the same pseudonym across batches, without retaining names.
        self.labels[device] = (
            "设备 · " + hashlib.sha256(alias.encode()).hexdigest()[:12] if alias else self.fallback
        )
        return device

    def _record(self, date: str, metric: str, device: int, value: float) -> None:
        values = self.days[date]
        if len(self.days) > MAX_DAYS:
            raise InputError(f"一次最多导入 {MAX_DAYS} 个日期。请按时间段拆分。")
        k = (metric, device)
        if k not in values:
            values[k] = Samples()
        values[k].add(value)

    def _tick(self) -> None:
        self.count += 1
        if self.count > MAX_SERIES_ITEMS:
            raise InputError("文件中可识别的测量值超过 50 万个。请按日期拆分。")

    def add(
        self,
        at: datetime,
        metric: str,
        raw: Any,
        unit: str,
        device: int,
        hrv_type: str = "unspecified",
        end: datetime | None = None,
        timestamped: bool = False,
    ) -> None:
        if raw is None or clean(raw).casefold() in {"", "null", "na", "n/a", "-", "--", "无", "缺失"}:
            return
        self._tick()
        val = number(metric, raw, unit)
        if val is None:
            self.note("单位、量表或数值不合格式，已忽略")
            return
        if metric == "hrv":
            self.hrvs.add(hrv_type)
            if len(self.hrvs) > 1:
                raise InputError(
                    "同一文件含多种 HRV 算法或混有未注明算法的记录。请按 SDNN、RMSSD 和未注明类型分别导入。"
                )
        if timestamped:
            item = (instant(at), instant(end) if end else None, metric, device, val)
            if item in self.seen:
                self.note("同一来源与时间的完全重复样本已去重")
                return
            self.seen.add(item)
        self._record(at.date().isoformat(), metric, device, val)

    def sleep(
        self, start: datetime, end: datetime | None, stage: Any, device: int, *, healthkit: bool = False
    ) -> None:
        state = key(clean(stage)[:80]).removeprefix("hkcategoryvaluesleepanalysis")
        if state.isdigit() and not healthkit:
            self.note("未指定编码表的数字睡眠分期已忽略")
            return
        if state in _IN_BED:
            return
        self._tick()
        if state not in _SLEEP | _AWAKE or not end or bool(start.tzinfo) != bool(end.tzinfo):
            self.note("无法确定睡眠阶段或起止时刻，已忽略")
            return
        t0, t1 = instant(start), instant(end)
        if not 0 < t1 - t0 <= 86400:
            self.note("睡眠片段时长超出可解析范围，已忽略")
            return
        if state in _AWAKE:
            self.awake[device].append((t0, t1))
        else:
            self.nights[device].append((t0, t1, end.date().isoformat()))

    def _remove_awake(
        self, device: int, spans: list[tuple[float, float, str]]
    ) -> list[tuple[float, float, str]]:
        """Compute sleep minus explicit same-source awake time in one sweep."""
        awake = sorted(self.awake.get(device, []))
        if not awake:
            return spans
        # Collapse overlapping asleep intervals before subtraction. Otherwise
        # duplicated nights could repeatedly revisit every awake event.
        union: list[tuple[float, float, str]] = []
        for a, b, wake in spans:
            if not union or a >= union[-1][1]:
                union.append((a, b, wake))
            else:
                self.note("同一来源的睡眠片段重叠，已合并重叠部分")
                if b > union[-1][1]:
                    union[-1] = (union[-1][0], b, wake)
        result = []
        i = 0
        for a, b, wake in union:
            while i < len(awake) and awake[i][1] <= a:
                i += 1
            while i < len(awake) and awake[i][0] < b:
                left, right = awake[i]
                if left > a:
                    result.append((a, left, wake))
                if right > a:
                    self.note("已扣除同一来源在已睡区间内标注的清醒时间")
                a = max(a, right)
                if a >= b:
                    break
                i += 1
            if a < b:
                result.append((a, b, wake))
        return result

    def _join_sleep(self) -> None:
        # Merge stage overlaps before assigning the *entire* sleep session to
        # its wake date. Gaps connect adjacent stages but never count as sleep.
        for device, intervals in self.nights.items():
            spans = self._remove_awake(device, sorted(intervals))
            if not spans:
                continue
            start, end, wake = spans[0]
            length = end - start
            for a, b, date in spans[1:]:
                if a - end > 7200 or b - start > 86400:
                    self._record(wake, "asleep", device, length / 3600)
                    start, end, wake = a, b, date
                    length = b - a
                else:
                    if a < end:
                        self.note("同一来源的睡眠片段重叠，已合并重叠部分")
                    if b > end:
                        length += b - max(a, end)
                        end, wake = b, date
            self._record(wake, "asleep", device, length / 3600)

    def finish(self) -> dict[str, Any]:
        self._join_sleep()
        result = blank("series", self.source)
        if self.hrvs:
            result["hrvType"] = next(iter(self.hrvs))
        for date, values in sorted(self.days.items()):
            grouped: dict[str, list[tuple[str, int, Samples, float]]] = defaultdict(list)
            for (field, device), stats in values.items():
                val = stats.aggregate(field)
                if val > _LIMITS[field][1]:
                    self.note("当日合计超出可解析范围，已忽略")
                    continue
                name = {"rest": "hr", "stepDelta": "steps", "asleep": "sleep"}.get(field, field)
                grouped[name].append((field, device, stats, val))
            if not grouped:
                continue
            row: dict[str, Any] = {
                "date": date,
                "source": self.source,
                "sources": {},
                "sampleCounts": {},
            }
            for name, candidates in grouped.items():
                # For pulse, prefer actual HR to resting-only records. Other
                # summaries take the densest source. Steps/sleep take the
                # largest same-source total, never a cross-source sum.
                if len(candidates) > 1:
                    self.note("同日同项有多个来源或口径，已选取一组")
                field, device, stats, val = max(
                    candidates,
                    key=lambda p: (
                        p[0] != "rest",
                        p[3] if name in ("sleep", "steps") else p[2].count,
                        -p[1],
                    ),
                )
                if field in ("sleep", "steps") and stats.count > 1:
                    self.note("同日重复的睡眠或步数汇总取最大值")
                if field == "rest":
                    self.note("当天只有静息心率，已单独标记")
                row[name] = int(val) if name == "steps" else round(val, 3)
                label = self.labels[device]
                if name in ("stress", "pain", "mood"):
                    label = "自述 · " + label.removeprefix("设备 · ")
                row["sources"][name] = label
                row["sampleCounts"][name] = stats.count
                if name == "hr":
                    row["hrType"] = "restingHeartRate" if field == "rest" else "heartRate"
                if name == "hrv":
                    row["hrvType"] = result["hrvType"]
            result["rows"].append(row)
        if not result["rows"]:
            raise InputError(
                "没有找到可用日期及测量值。请核对日期、字段名和单位，或参考 samples 文件夹里的样例。"
            )
        if self.hrvs == {"unspecified"}:
            self.warnings.append("文件未注明 HRV 算法，请勿与已知算法的记录直接对比。")
        if any(any(k in row for k in ("stress", "pain", "mood")) for row in result["rows"]):
            self.warnings.append(
                "压力、疼痛、心情按本人 0–10 分自述读取。若为设备估分、其他量表或心情高分代表消极，请先移除相应列。"
            )
        if self.nights:
            self.warnings.append(
                "睡眠按醒来日期汇总。只计已睡片段，相隔不超过两小时的片段归为同一段睡眠，间隔不计时。"
            )
        result["warnings"] = self.warnings + [f"{text}（{n} 项）。" for text, n in self.notes.items()]
        if self.synthetic or any(
            k.upper().startswith(("ALTER EGO SAMPLE", "模拟 · ")) for k in self.devices
        ):
            flag_sample(result)
        return result
