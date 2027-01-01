"""Read common daily/long-format CSV, JSON and Apple Health exports in memory."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections.abc import Iterable, Iterator
from typing import Any, BinaryIO

from defusedxml import ElementTree as SafeXML

from .common import MAX_EXPANDED, MAX_SERIES_ITEMS, InputError
from .daily import Daily, as_time, clean, key, same_unit

# Tuples describe normalized field, default unit and HRV method. Sleep duration
# is total asleep time. Deep and REM alone are not accepted as a daily total.
_FIELDS: dict[str, tuple[str, str, str]] = {}


def labels(field: str, names: str, unit: str = "", method: str = "unspecified") -> None:
    for alias in names.split():
        _FIELDS[key(alias)] = field, unit, method


labels(
    "hr",
    "hr heartrate pulse bpm heartrateavg avgheartrate averageheartrate avghr hravg 心率 脉搏 平均心率 日均心率 心跳 心率均值 心率平均值",
)
labels(
    "hr",
    "hrbpm heartratebpm avgheartratebpm heartrateavgbpm avghrbpm 心率bpm 平均心率bpm 心率次分 平均心率次分 平均心率次分钟 心率次分钟 心率每分钟",
    "bpm",
)
labels("rest", "restingheartrate restinghr restinghrbpm rhr 静息心率 静息心率bpm 静息心率次分")
labels("hrv", "hrv heartratevariability 心率变异性 心率变异")
labels("hrv", "hrvms heartratevariabilityms 心率变异性ms 心率变异性毫秒", "ms")
labels("hrv", "sdnn hrvsdnn heartratevariabilitysdnn 心率变异性sdnn", method="SDNN")
labels("hrv", "hrvsdnnms sdnnms 心率变异性sdnnms", "ms", "SDNN")
labels("hrv", "rmssd hrvrmssd heartratevariabilityrmssd 心率变异性rmssd", method="RMSSD")
labels("hrv", "rmssdms hrvrmssdms 心率变异性rmssdms", "ms", "RMSSD")
labels(
    "sleep",
    "sleep sleepduration totalsleep totalsleeptime asleep sleeptime 睡眠 睡眠时长 睡眠时间 总睡眠 总睡眠时长 总睡眠时间 实际睡眠时长",
)
labels(
    "sleep",
    "sleeph sleephrs sleephours sleephour sleeptimeh sleepdurationh sleepdurationhours totalsleephours 总睡眠小时 睡眠小时 睡眠时长h 睡眠h 睡眠时长小时 睡眠时间小时 总睡眠时长小时",
    "h",
)
labels(
    "sleep",
    "sleepmin sleepminutes sleepdurationmin sleepdurationminutes 睡眠分钟 睡眠时长分钟 睡眠时长min 睡眠时间分钟",
    "min",
)
labels("sleep", "sleepseconds sleepdurationseconds 睡眠秒 睡眠时长秒", "s")
labels(
    "sleep",
    "totalsleeptimeh totalsleeptimehours totalsleeph sleepdurationhrs 总睡眠时间小时 实际睡眠时长小时",
    "h",
)
labels("sleep", "totalsleeptimemin totalsleeptimeminutes minutesasleep 总睡眠分钟 总睡眠时长分钟", "min")
labels("sleep", "totalsleepseconds totalsleeptimeseconds sleepdurationinseconds", "s")
labels("rest", "restingheartratebpm rhrbpm 静息心率次分钟", "bpm")
labels("hrv", "heartratevariabilitysdnnms", "ms", "SDNN")
labels("hrv", "heartratevariabilityrmssdms", "ms", "RMSSD")
labels("stage", "sleepanalysis sleepstage 睡眠阶段 睡眠分期")
labels("steps", "steps stepcount dailysteps numberofsteps 步数 步行步数 总步数 每日步数 今日步数 步数步")
labels("stepDelta", "stepdelta stepsdelta incrementalsteps 增量步数 步数增量")
labels(
    "breathing",
    "breathing respiratoryrate respirationrate breathingrate respiration brpm 呼吸 呼吸率 呼吸频率 呼吸次数 呼吸频率次分 呼吸次分 呼吸率次分钟",
)
labels("stress", "stress stressscore stresslevel 压力 压力评分 压力水平 主观压力 自述压力 自评压力")
labels("breathing", "respiratoryratebrpm respiratoryratebreathsmin 呼吸频率次分钟 呼吸率次分")
labels("pain", "pain painscore painlevel 疼痛 疼痛评分 疼痛程度 自述疼痛 自评疼痛 痛感")
labels("mood", "mood moodscore moodlevel 心情 情绪 心情评分 情绪评分 情绪效价")
for _name in ("stress", "pain", "mood", "压力", "疼痛", "情绪", "心情"):
    _FIELDS[key(_name + "(0-10)")] = _FIELDS[_name]

_DATE = [
    "date",
    "day",
    "datetime",
    "timestamp",
    "recordedat",
    "startdate",
    "starttime",
    "start",
    "calendardate",
    "日期",
    "记录日期",
    "测量日期",
    "时间戳",
    "日期时间",
    "记录时间",
    "测量时间",
    "开始时间",
    "起始时间",
    "时间",
    "time",
]
_END = ["enddate", "endtime", "end", "结束时间"]
_TYPE = ["type", "identifier", "name", "metric", "datatype", "类型", "指标", "项目", "名称"]
_VALUE = ["value", "quantity", "qty", "avg", "mean", "amount", "数值", "值", "结果", "平均值"]
_SOURCE = ["sourcename", "source", "device", "设备", "来源", "数据来源"]
_HRV_TYPE = ["hrvtype", "hrvmethod", "hrvmetric", "hrv算法", "hrv类型"]
_UNIT = ["unit", "units", "单位"]
_HEALTH_PREFIXES = ("hkquantitytypeidentifier", "hkcategorytypeidentifier")


def lookup(label: str) -> tuple[str, str, str] | None:
    for prefix in _HEALTH_PREFIXES:
        label = label.removeprefix(prefix)
    return _FIELDS.get(label)


def first(item: dict[str, Any], names: list[str], default: Any = None) -> Any:
    for name in names:
        if name in item and item[name] not in ("", None):
            return item[name]
    return default


def _record(daily: Daily, record: dict[str, Any]) -> None:
    if len(record) > 256:
        raise InputError("单条记录的字段超过 256 个。请只保留需要的指标。")
    item = {key(k): v for k, v in record.items() if len(k) <= 128}
    if any(item.get(k) is True for k in ("demo", "issynthetic", "synthetic")):
        daily.synthetic = True
    start = first(item, _DATE)
    clock = first(item, ["time", "时间"])
    if isinstance(clock, str) and len(clean(start)) <= 10 and ":" in clock:
        start = f"{start} {clock}"
    at = as_time(start)
    if at is None:
        daily.note("日期不完整或无效，已跳过整条记录")
        return
    end = as_time(first(item, _END))
    device = daily.device(first(item, _SOURCE))
    timestamped = len(clean(start)) > 10 or bool(end)
    hrv_type = clean(first(item, _HRV_TYPE)).upper()
    hr_type = key(clean(item.get("hrtype"))[:60])
    values: list[tuple[tuple[str, str, str], Any, str]] = []
    long_name = key(clean(first(item, _TYPE))[:128])
    if any(k in item or k == long_name for k in ("压力指数", "stressindex", "设备压力", "设备压力值")):
        daily.note("设备压力指数不等同本人自评，已跳过此指标")
    spec = lookup(long_name)
    supplied_unit = clean(first(item, _UNIT))
    if spec:
        raw = first(item, _VALUE)
        if spec[0] == "stage" and "asleep" in item and raw is None:
            # Daily Apple Health Auto Export uses "asleep", separately from "inBed".
            spec, raw = _FIELDS["sleep"], item["asleep"]
        if spec[0] == "steps" and end is not None and bool(end.tzinfo) == bool(at.tzinfo) and end > at:
            spec = _FIELDS["stepdelta"]
        values.append((spec, raw, supplied_unit))
    else:
        for name, raw in item.items():
            if (spec := lookup(name)) is not None:
                values.append((spec, raw, ""))
        if len(values) == 1 and supplied_unit:
            values[0] = values[0][0], values[0][1], supplied_unit
    if not values:
        daily.note("未识别到支持的指标，已跳过整条记录")
    for (field, implied_unit, method), raw, unit in values:
        if field == "stage":
            daily.sleep(at, end, raw, device, healthkit=long_name.startswith("hkcategorytypeidentifier"))
            continue
        if field == "hrv" and hrv_type:
            if hrv_type in {"SDNN", "RMSSD"}:
                if method != "unspecified" and method != hrv_type:
                    raise InputError("HRV 字段名与算法列不一致。请核对后再导入。")
                method = hrv_type
            elif hrv_type not in {"UNSPECIFIED", "未知", "未注明"}:
                daily.note("HRV 算法不是 SDNN 或 RMSSD，已忽略")
                continue
        if field == "hr" and hr_type in {"restingheartrate", "restinghr", "静息心率"}:
            field = "rest"
        if unit and implied_unit and not same_unit(field, unit, implied_unit):
            daily.note("字段名和单位列不一致，已跳过此指标")
            continue
        daily.add(at, field, raw, unit or implied_unit, device, method, end, timestamped)


def _decode(raw: bytes) -> str:
    encodings = ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "gb18030")
    for encoding in encodings:
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    raise InputError("请将表格另存为 UTF-8、GB18030 或带字节序标记的 UTF-16。")


def _table(text: str, ext: str) -> Iterator[dict[str, str]]:
    lines = io.StringIO(text.lstrip(), newline="")
    header = lines.readline(32769)
    if len(header) > 32768:
        raise InputError("表格的标题行过长。请核对分隔符和字段。")
    if header.lower().strip() in {"sep=,", "sep=;", "sep=\t"}:
        delimiter = header[4]
    else:
        lines.seek(0)
        delimiter = "\t" if ext == "tsv" else max((",", "\t", ";"), key=header.count)
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    names = next(reader, [])
    if not names or len(names) > 256 or any(len(s) > 128 for s in names):
        raise InputError("无法识别表头。请保留日期列及需要的指标列。")
    normalized = [key(s) for s in names if s.strip()]
    if len(set(normalized)) != len(normalized):
        raise InputError("表格含有重复列名。请为各列保留唯一的名称。")
    for row in reader:
        if not row:
            continue
        if len(row) > len(names):
            raise InputError("部分行的列数超过表头。请检查分隔符及带逗号的数值。")
        yield dict(zip(names, row, strict=False))


def _json_rows(payload: Any, depth: int = 0) -> Iterable[dict[str, Any]]:
    if depth > 6:
        raise InputError("JSON 层级过深。请改用按日期排列的记录数组。")
    if isinstance(payload, list):
        for obj in payload:
            if isinstance(obj, dict):
                yield from _json_rows(obj, depth + 1)
        return
    if not isinstance(payload, dict):
        return
    if first(payload, ["name", "metric", "type"]) and isinstance(payload.get("data"), list):
        meta = {
            k: payload[k]
            for k in ("name", "metric", "type", "units", "unit", "hrvType", "source")
            if k in payload
        }
        for item in payload["data"]:
            if isinstance(item, dict):
                yield {**meta, **item}
        return
    for k in ("rows", "records", "data", "metrics", "measurements", "samples", "events", "items"):
        if isinstance(payload.get(k), (dict, list)):
            yield from _json_rows(payload[k], depth + 1)
            return
    if any(key(k) in _DATE for k in payload):
        yield payload
        return
    for k, v in payload.items():
        if isinstance(v, dict) and as_time(k):
            yield {"date": k, **v}
        elif isinstance(v, list) and lookup(key(k)):
            for obj in v:
                if isinstance(obj, dict):
                    yield {"type": k, **obj}


def parse_table(data: bytes, ext: str) -> dict[str, Any]:
    text = _decode(data)
    if "\x00" in text:
        raise InputError("文件含有不可读字符，请重新导出为文本表格。")
    daily = Daily(f"穿戴 {ext.upper()}", data)
    try:
        if ext == "json":
            payload = json.loads(text)
            if isinstance(payload, dict):
                daily.synthetic = any(payload.get(k) is True for k in ("demo", "isSynthetic", "synthetic"))
                if {"rows", "checkpoints", "reports", "events", "revision"} <= payload.keys():
                    raise InputError(
                        "这是一份档案导出文件。此入口只导入穿戴日记录，无法还原档案。请保留原件，单独选取 rows 中需要的日指标。"
                    )
            rows = _json_rows(payload)
        else:
            rows = _table(text, ext)
        for i, item in enumerate(rows, 1):
            if i > MAX_SERIES_ITEMS:
                raise InputError("单次最多读取 50 万条记录。请按日期拆分。")
            _record(daily, item)
    except (json.JSONDecodeError, csv.Error, RecursionError):
        raise InputError("表格或 JSON 结构不完整，请检查引号、分隔符和日期列。") from None
    return daily.finish()


_HEALTH_FIELDS = {
    "HKQuantityTypeIdentifierHeartRate": ("hr", "unspecified"),
    "HKQuantityTypeIdentifierRestingHeartRate": ("rest", "unspecified"),
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": ("hrv", "SDNN"),
    "HKQuantityTypeIdentifierRespiratoryRate": ("breathing", "unspecified"),
    "HKQuantityTypeIdentifierStepCount": ("stepDelta", "unspecified"),
    "HKCategoryTypeIdentifierSleepAnalysis": ("stage", "unspecified"),
}


def _apple_record(daily: Daily, attrs: dict[str, str]) -> None:
    spec = _HEALTH_FIELDS.get(attrs.get("type", ""))
    if not spec:
        return
    at = as_time(attrs.get("startDate"))
    if not at:
        daily.note("日期不完整或无效，已跳过整条记录")
        return
    end = as_time(attrs.get("endDate"))
    device = daily.device(attrs.get("sourceName"))
    field, method = spec
    value = attrs.get("value")
    if field == "stage":
        daily.sleep(at, end, value, device, healthkit=True)
    else:
        daily.add(at, field, value, attrs.get("unit", ""), device, method, end, True)


def _apple_stream(stream: BinaryIO, daily: Daily) -> None:
    # Real Apple exports contain an inline DTD. It may describe elements, but
    # external references and entity declarations are never permitted.
    events = SafeXML.iterparse(
        stream,
        events=("start", "end"),
        forbid_entities=True,
        forbid_external=True,
    )
    root = None
    depth = 0
    elements = 0
    for event, node in events:
        if event == "start":
            elements += 1
            depth += 1
            if elements > 3_000_000 or depth > 32:
                raise InputError("XML 的记录数量或嵌套层级过大，请拆分后导入。")
            if root is None:
                root = node
                if root.tag != "HealthData":
                    raise InputError("这不是 Apple 健康的 HealthData 导出文件。")
        else:
            if node.tag == "Record":
                _apple_record(daily, node.attrib)
            node.clear()
            if depth == 2:
                # Drop completed children, not just their contents.
                root.clear()
            depth -= 1


def _select_export(archive: zipfile.ZipFile) -> zipfile.ZipInfo:
    members = archive.infolist()
    if len(members) > 20_000:
        raise InputError("压缩包条目过多。请仅保留 Apple 健康导出的 XML 文件。")
    choices = [
        x
        for x in members
        if x.filename.casefold().endswith(".xml")
        and not re.search(r"(^|[/\\])(__MACOSX[/\\]|\._)", x.filename)
    ]
    primary = [
        x
        for x in choices
        if re.split(r"[/\\]", x.filename)[-1].casefold()
        in {"export.xml", "导出.xml", "輸出.xml", "导出数据.xml", "匯出.xml"}
    ]
    chosen = primary or choices
    if len(chosen) != 1:
        raise InputError("压缩包中需要一份明确的 Apple 健康 export.xml 或导出.xml。")
    xml = chosen[0]
    if xml.flag_bits & 1 or xml.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
        raise InputError("请提供未加密、使用常规 ZIP 压缩的 Apple 健康文件。")
    if xml.file_size > MAX_EXPANDED or xml.file_size > 250 * max(1, xml.compress_size):
        raise InputError("XML 展开后超过 256 MiB 或压缩比过高，请按时间段拆分。")
    return xml


def parse_apple(data: bytes, *, archive: bool) -> dict[str, Any]:
    daily = Daily("Apple 健康 ZIP" if archive else "Apple 健康 XML", data)
    try:
        with io.BytesIO(data) as raw:
            if archive:
                # Read only the selected XML member, with no file extraction.
                with zipfile.ZipFile(raw) as z, z.open(_select_export(z)) as stream:
                    _apple_stream(stream, daily)
            else:
                _apple_stream(raw, daily)
    except InputError:
        raise
    except Exception:
        raise InputError("无法读取 Apple 健康导出文件。请确认 XML 或 ZIP 完整且不含扩展实体。") from None
    return daily.finish()
