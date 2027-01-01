"""Read-only clinical ledger comparisons and allowlisted pre-visit snapshots.

No network, model or clock. The public view is a new projection, never an
edited copy of a stored record. Inputs are never modified.
"""

from __future__ import annotations

import json
import unicodedata
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import fmean


_METHOD = (
    "每次就诊只看最新版。同一部位按就诊日核对跨机构转录措辞及相邻两次疼痛自评（0–10 分）。"
    "同日自评分数冲突则跳过该日。已复核记录只作后续参照。"
    "就诊前后各 14 个日历日分别取日均值，不含就诊当天，每项两侧各至少 3 天，缺失不补。"
    "心率仅对照同一已知类型。"
)
_LIMITS = (
    "记录来自个人转录或模拟，未经医疗机构核验。文字差异可能源于记录方式、时间或检查依据。"
    "分数变化只反映自述，日记录中的疼痛为全身自评。仅供核对，不判断诊断对错、疗效、因果或责任。"
)
_EMPTY = {"", "无", "未知", "待定", "不详", "不确定", "未填", "未填写", "未提供", "未记录",
          "未录入", "无记录", "未明确", "n/a", "none", "null", "unknown", "-", "—", "?"}
_STATUS = ("aligned", "diverging_needs_review", "resolved")
# Input format guards, in the daily importer's units. These are not clinical cutoffs.
_METRICS = {
    "sleep": (0, 24), "pain": (0, 10), "stress": (0, 10), "mood": (0, 10),
    "hr": (1, 400), "hrv": (0, 5000), "steps": (0, 1_000_000), "breathing": (0.01, 200),
}
_ANCHORS = Path(__file__).resolve().parents[4] / "packages/shared-schema/anchors.json"


@lru_cache(maxsize=1)
def _labels() -> dict[str, str]:
    """Only bundled labels can reach the shared view, even with a forged input label."""
    try:
        anchors = json.loads(_ANCHORS.read_text(encoding="utf-8-sig"))
        if isinstance(anchors, dict):
            for filename in ("nerves.json", "extensions.json"):
                neuro = _ANCHORS.with_name(filename)
                if neuro.is_file():
                    anchors.update({entry["key"]: entry for entry in json.loads(neuro.read_text(encoding="utf-8-sig"))})
            return {key: item["label"] for key, item in anchors.items()
                    if isinstance(item, dict) and isinstance(item.get("label"), str)}
    except (OSError, ValueError):
        pass
    # Keep the demo and core anchors usable in a standalone API checkout.
    return {"left_shoulder": "左肩", "right_shoulder": "右肩", "left_trapezius": "左斜方肌",
            "right_trapezius": "右斜方肌", "stomach": "胃", "heart": "心脏", "brain": "脑"}


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _normalized(value: str) -> str:
    key = "".join(unicodedata.normalize("NFKC", value).casefold().split()).strip("。.,，;；")
    return "" if key in _EMPTY else key


def _day(value: object) -> int | None:
    if isinstance(value, str) and len(value) == 10:
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return parsed.toordinal()
        except ValueError:
            pass
    return None


def _timestamp(value: object) -> str:
    try:
        dt = datetime.fromisoformat(_text(value))
        return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return ""


def _valid(value: object, low: float, high: float) -> bool:
    # Explicit types reject booleans, strings, NaN and infinities.
    return type(value) in (float, int) and low <= value <= high


def _daily(rows: list[dict]) -> dict[int, dict]:
    """Merge complementary fields. Conflicting duplicates are not independent days."""
    days: dict[int, dict] = {}
    conflicts: set[tuple[int, str]] = set()
    for raw in rows:
        if not isinstance(raw, dict) or (day := _day(raw.get("date"))) is None:
            continue
        row = days.setdefault(day, {"date": raw["date"]})
        for key, bounds in _METRICS.items():
            value = raw.get(key)
            if not _valid(value, *bounds) or (day, key) in conflicts:
                continue
            if key == "steps" and value != int(value):
                continue
            kind = None
            if key == "hrv":
                tag = raw.get("hrvType")
                kind = tag if tag in ("RMSSD", "SDNN") else "unspecified"
            if key == "hr" and raw.get("hrType") in ("heartRate", "restingHeartRate"):
                kind = raw["hrType"]
            if key in row and (row[key] != value or row.get(key + "Type") != kind):
                conflicts.add((day, key))
                del row[key]
                row.pop(key + "Type", None)
                continue
            row[key] = int(value) if key == "steps" else value
            if kind:
                row[key + "Type"] = kind
    return {day: row for day, row in sorted(days.items()) if len(row) > 1}


def _context(day: int, daily: dict[int, dict]) -> str:
    groups = [[daily[t] for t in span if t in daily]
              for span in (range(day - 14, day), range(day + 1, day + 15))]
    metrics = [("sleep", "睡眠", "小时"), ("pain", "全身疼痛自评", "分")]
    hr_types = {row.get("hrType") for group in groups for row in group if "hr" in row}
    if hr_types == {"heartRate"}:
        metrics.append(("hr", "心率", "次/分"))
    elif hr_types == {"restingHeartRate"}:
        metrics.append(("hr", "静息心率", "次/分"))
    comparisons = []
    for metric, label, unit in metrics:
        before, after = ([r[metric] for r in group if metric in r] for group in groups)
        if min(len(before), len(after)) >= 3:
            comparisons.append(
                f"{label}日均 {fmean(before):.1f} → {fmean(after):.1f} {unit}"
                f"（{len(before)} 天 / {len(after)} 天）"
            )
    if not comparisons:
        return ""
    return "就诊前后各 14 天，" + "，".join(comparisons) + "。仅供查看同期背景，不能判断该部位病情或疗效。"


def _current(records: list[dict], daily: dict[int, dict]) -> tuple[list[dict], int]:
    latest: dict[str, tuple[tuple[int, str, str], dict]] = {}
    versions = set()
    for raw in records:
        if not isinstance(raw, dict) or not (uid := _text(raw.get("id"))):
            continue
        root = _text(raw.get("rootId")) or uid
        version = raw.get("version", 1)
        if type(version) is not int or not 1 <= version <= 1_000_000:
            continue
        rank = version, _timestamp(raw.get("timestamp")), uid
        versions.add((root, version))
        if root not in latest or rank > latest[root][0]:
            latest[root] = rank, raw

    current = []
    for root, ((version, timestamp, uid), raw) in latest.items():
        # A malformed latest revision must not silently revive an earlier one.
        if (day := _day(raw.get("date"))) is None:
            continue
        region = _text(raw.get("regionId"))
        region = region if region in _labels() else ""
        evidence = raw.get("evidenceAtTime")
        status = raw.get("longitudinalStatus")
        entry = {
            "id": uid, "rootId": root, "version": version, "timestamp": timestamp,
            "date": raw["date"], "regionId": region, "regionLabel": _labels().get(region, "未标注部位"),
            "longitudinalStatus": status if status in _STATUS else "aligned",
            "evidenceAtTime": [_text(v) for v in evidence if _text(v)] if isinstance(evidence, list) else [],
        }
        for field in ("institution", "department", "diagnosis", "prescriptionOrPlan", "note", "source"):
            entry[field] = _text(raw.get(field))
        if note := _text(raw.get("divergenceNote")):
            entry["divergenceNote"] = note
        if region and _valid(raw.get("symptomScore"), 0, 10):
            entry["symptomScore"] = round(raw["symptomScore"], 2)
        if context := _context(day, daily):
            entry["context"] = context
        current.append(entry)
    current.sort(key=lambda r: (r["date"], r["timestamp"], r["id"]))
    return current, len(versions)


def _findings(entries: list[dict]) -> list[dict]:
    """All text is generated here. No diagnosis, institution or note is interpolated."""
    result = []
    institutions: dict[str, dict[str, dict]] = {}
    scores: dict[str, dict[str, list[dict]]] = {}
    priority = {"institution": 2, "symptom": 1, "manual": 0}

    def add(kind: str, refs: list[dict], title: str, detail: str, question: str) -> None:
        record = refs[-1]
        result.append({
            "kind": kind, "recordIds": [r["id"] for r in refs],
            "regionId": record["regionId"], "regionLabel": record["regionLabel"],
            "title": title, "detail": detail, "question": question,
        })

    for entry in entries:
        region = entry["regionId"]
        if entry["longitudinalStatus"] == "diverging_needs_review":
            add("manual", [entry], "持有人标记待复核", f"{entry['date']} 的就诊记录由持有人标记。",
                "希望这次优先核对哪一项记录或检查依据？")
        if not region:
            continue
        if "symptomScore" in entry:
            scores.setdefault(region, {}).setdefault(entry["date"], []).append(entry)
        institution = _normalized(entry["institution"])
        diagnosis = _normalized(entry["diagnosis"])
        if not institution or not diagnosis:
            continue
        # Use only the latest available wording at each other institution.
        others = institutions.setdefault(region, {})
        others.pop(institution, None)
        if entry["longitudinalStatus"] != "resolved":
            for other in reversed(others.values()):
                if _normalized(other["diagnosis"]) != diagnosis:
                    when = (f"{entry['date']} 当天" if other["date"] == entry["date"]
                            else f"{other['date']} 与 {entry['date']} ")
                    add("institution", [other, entry], "同部位的跨机构表述不同",
                        f"{when}的两份诊断转录文字有差异，系统未校验原件。",
                        "两次描述的是否为同一问题？当时的检查依据或观察时间有何不同？")
                    break
        others[institution] = entry

    for by_day in scores.values():
        previous = None
        for same_day in by_day.values():
            if len({entry["symptomScore"] for entry in same_day}) != 1:
                continue
            entry = same_day[-1]
            if previous and entry["longitudinalStatus"] != "resolved":
                before, after = previous["symptomScore"], entry["symptomScore"]
                if before != after:
                    add("symptom", [previous, entry], "同部位疼痛自评有变化",
                        f"{previous['date']} 为 {before:g} 分，{entry['date']} 为 {after:g} 分"
                        f"（变化 {after - before:+g} 分，满分 10 分）。",
                        "两次自评是否针对同一种不适？记录时的活动和评分条件是否相近？")
            previous = entry
    # Put the most recent questions first in the compact pre-visit view.
    dates = {entry["id"]: entry["date"] for entry in entries}
    result.sort(key=lambda f: (dates[f["recordIds"][-1]], priority[f["kind"]]), reverse=True)
    for index, finding in enumerate(result, 1):
        finding["id"] = f"review-{index}"
    return result


def _report(records: list[dict], daily: dict[int, dict]) -> dict:
    entries, versions = _current(records, daily)
    return {"records": entries, "versionCount": versions, "findings": _findings(entries),
            "method": _METHOD, "limits": _LIMITS}


def audit(records: list[dict], rows: list[dict]) -> dict:
    """Private view. The caller owns version storage and authorization."""
    return _report(records, _daily(rows))


def _alias(index: int) -> str:
    suffix = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        suffix = chr(65 + remainder) + suffix
    return "机构 " + suffix


def brief(records: list[dict], rows: list[dict], region: dict, *,
          redacted: bool = True, demo: bool = False) -> dict:
    """Project a selected ledger into a snapshot. Only explicit False includes free text."""
    redacted = redacted is not False
    demo = demo is True
    daily = _daily(rows)
    report = _report(records, daily)
    source = "模拟记录" if demo else ("个人转录（已隐藏原文）" if redacted else "持有人授权分享的个人转录")
    uid_map = {}
    aliases = {}
    entries = []
    for index, record in enumerate(report["records"], start=1):
        uid_map[record["id"]] = uid = f"visit-{index}"
        # Construct from safe fields; never copy a stored record and remove known secrets.
        site = _normalized(record["institution"])
        item = {
            "id": uid, "rootId": uid, "date": record["date"], "version": record["version"],
            "regionId": record["regionId"], "regionLabel": record["regionLabel"],
            "longitudinalStatus": record["longitudinalStatus"], "source": source,
            "institution": aliases.setdefault(site, _alias(len(aliases) + 1)) if site else "",
            "department": "", "diagnosis": "", "evidenceAtTime": [], "prescriptionOrPlan": "",
            "note": "", "timestamp": "",
        }
        for field in ("symptomScore", "context"):
            if field in record:
                item[field] = record[field]
        if not redacted:
            for field in ("institution", "department", "diagnosis", "evidenceAtTime",
                          "prescriptionOrPlan", "note", "divergenceNote", "timestamp"):
                if field in record:
                    item[field] = record[field]
        entries.append(item)

    findings = []
    for finding in report["findings"]:
        item = {key: finding[key] for key in ("id", "kind", "regionId", "regionLabel",
                                              "title", "detail", "question")}
        item["recordIds"] = [uid_map[uid] for uid in finding["recordIds"]]
        findings.append(item)

    focus = _text(region.get("regionId")) if isinstance(region, dict) else ""
    focus = focus if focus in _labels() else ""
    end = max(daily, default=0)
    recent = [row for day, row in daily.items() if end - day < 28]
    summary = (f"共 {len(entries)} 次就诊，{len(findings)} 条核对线索。" if entries
               else "未提供就诊记录。")
    summary += (f"截至 {recent[-1]['date']} 的 28 个日历日中，{len(recent)} 天有记录。"
                if recent else "暂无可展示的日记录。")
    privacy = ("已隐藏原文和机构名称，仍保留就诊日期、部位和日指标，可能被识别。"
               if redacted else "此摘要含持有人授权展示的转录原文，可能包含身份信息。")
    return {
        "demo": demo, "redacted": redacted, "source": source, "summary": summary,
        "region": {"regionId": focus, "label": _labels().get(focus, "未标注部位")},
        "records": entries, "versionCount": report["versionCount"], "findings": findings,
        "rows": recent, "method": _METHOD, "limits": _LIMITS + privacy + "请仅向可信的人分享。",
    }
