"""An offline, fictional demo profile. No file input, clock or persisted state."""

from __future__ import annotations

from datetime import date, timedelta
from math import sin, tau
from random import Random
from typing import Any

_DAYS = 180
_REGION = "left_shoulder"
_DEVICE = ("hr", "hrv", "sleep", "steps", "breathing")
_DIARY = ("stress", "pain", "mood")


def _clip(value: float, low: float, high: float) -> float:
    return round(max(low, min(value, high)), 1)


def _daily_rows(end: date) -> list[dict[str, Any]]:
    """Generate a continuous latent series before masking missed observations."""
    rng = Random(23071)
    rows: list[dict[str, Any]] = []
    sleep, stress, pain, workload = 7.0, 4.5, 3.5, 0.0
    for age in range(_DAYS - 1, -1, -1):
        # Shared, partly unobserved variation. The coefficients are storytelling
        # choices for this fixture, never fitted estimates or clinical cutoffs.
        workload = 0.56 * workload + rng.gauss(0, 0.68)
        load = workload + 0.45 * sin(tau * age / 37) + 0.34 * sin(tau * age / 7)
        prior_sleep, prior_stress, prior_pain = sleep, stress, pain
        shortfall = 7 - prior_sleep
        sleep = _clip(7 - 0.17 * shortfall - 0.22 * (prior_stress - 4.5)
                      - 0.18 * load + rng.gauss(0, 0.63), 4, 9.5)
        stress = _clip(4.5 + 0.90 * shortfall + 0.19 * (prior_stress - 4.5)
                       + 0.74 * load + rng.gauss(0, 0.99), 0, 10)
        pain = _clip(3.5 + 0.91 * shortfall + 0.20 * (prior_pain - 3.5)
                     + 0.43 * load + rng.gauss(0, 1.15), 0, 10)

        # The closing scene deliberately has low reported stress alongside
        # noticeable discomfort. Day-level values cannot time either experience.
        if age == 0:
            stress, pain = 2.4, 5.6

        activity = rng.gauss(0, 1) - 0.38 * load
        values = {
            "hr": _clip(76 + 2.8 * activity + 1.7 * load + rng.gauss(0, 3.6), 54, 102),
            "hrv": _clip(43 + 3 * (sleep - 7) - 2 * load + rng.gauss(0, 6), 15, 85),
            "sleep": sleep,
            "stress": stress,
            "pain": pain,
            "steps": round(max(840, 7350 + 2110 * activity)),
            "mood": _clip(6 - 0.30 * (stress - 4.5) + rng.gauss(0, 1.1), 0, 10),
            "breathing": _clip(15.4 + 0.30 * activity + rng.gauss(0, 0.76), 11, 21),
        }
        if age in (147, 97, 50):
            for key in _DEVICE:
                del values[key]
        if age in (130, 96, 67, 49, 29):
            for key in _DIARY:
                del values[key]
        if age in (159, 125, 104, 68, 33, 18):
            del values["hrv"]

        row: dict[str, Any] = {
            "date": (end - timedelta(days=age)).isoformat(),
            **values,
            "source": "模拟 · 独立演示档案",
            "sources": {k: "模拟 · 穿戴日汇总" if k in _DEVICE else "模拟 · 自述" for k in values},
            "sampleCounts": {k: 1 for k in values},
        }
        if "hr" in values:
            row["hrType"] = "heartRate"
        if "hrv" in values:
            row["hrvType"] = "RMSSD"
        rows.append(row)
    return rows


def _clinical_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep both transcriptions of visit B and their original recording times."""
    def visit(age: int, key: str, institution: str, department: str,
              score: int, account: str) -> dict[str, Any]:
        day = rows[-1 - age]
        return {
            "id": f"demo-{key}-v1",
            "rootId": f"demo-{key}",
            "version": 1,
            "date": day["date"],
            "timestamp": day["date"] + "T10:00:00Z",
            "regionId": _REGION,
            "institution": institution,
            "department": department,
            "source": "模拟 · 个人转录",
            # Local scores are separately reported, never copied from daily pain.
            "symptomScore": score,
            "evidenceAtTime": [
                f"模拟自述 · {account}",
                f"模拟自述 · 就诊时左肩疼痛自评 {score}/10 分。",
            ],
            "prescriptionOrPlan": "模拟记录未收录处方或治疗方案。",
        }

    first = {
        **visit(164, "a1", "模拟甲医院", "全科门诊", 3, "坐在电脑前整理资料时注意到左肩发紧。"),
        "diagnosis": "左肩间歇发紧，原因未定",
        "longitudinalStatus": "aligned",
        "note": "仅记录感受和当时情境，没有检查结论。",
    }
    original = {
        **visit(91, "b1", "模拟乙医院", "康复医学门诊", 5, "夜里醒来，左肩发紧。"),
        "diagnosis": "左肩发紧后夜醒（初次转录）",
        "longitudinalStatus": "diverging_needs_review",
        "divergenceNote": "初稿把发紧写在夜醒之前，原句没有交代先后。",
        "note": "初次转录，待与当日自述核对。",
    }
    corrected = {
        **original,
        "id": "demo-b1-v2",
        "version": 2,
        "timestamp": rows[-1 - 90]["date"] + "T10:00:00Z",
        "diagnosis": "夜醒后察觉左肩发紧，起始时间不详",
        "evidenceAtTime": list(original["evidenceAtTime"]),
        "longitudinalStatus": "resolved",
        "divergenceNote": "已复核转录顺序。能够确认的是察觉时间，发紧何时开始仍不清楚。",
        "note": "次日由本人复核文字，保留原稿。复核完成仅指文字更正。",
    }
    follow_up = {
        **visit(7, "a2", "模拟甲医院", "全科门诊", 4, "散会整理笔记时，左肩有点紧。"),
        "diagnosis": "会议结束时左肩发紧，夜间情况未记",
        "longitudinalStatus": "diverging_needs_review",
        "divergenceNote": "这次只写了白天的感受。夜间还会发紧吗？两次记录的观察时段不同。",
        "note": "待本人补充夜间情况，暂不比较两家机构的判断。",
    }
    return [first, original, corrected, follow_up]


def build_seed(today: str) -> dict[str, Any]:
    """Build a fresh, deterministic 180-day case ending on the given ISO day."""
    if not isinstance(today, str):
        raise ValueError("演示日期应为 YYYY-MM-DD。")
    try:
        end = date.fromisoformat(today)
    except ValueError:
        raise ValueError("演示日期应为 YYYY-MM-DD。") from None
    if end.isoformat() != today or end.toordinal() < _DAYS:
        raise ValueError("请提供支持回溯 180 天的 YYYY-MM-DD 日期。")

    rows = _daily_rows(end)
    diary = (
        (164, "我在电脑前整理资料，抬手拿杯子时才注意到左肩发紧。"),
        (154, "今天开着视频会就觉出一点紧。我想把开会和没开会的日子都记下来。"),
        (142, "昨天那条睡眠记录挺短。今天事情多，左肩倒没怎么打扰我。"),
        (91, "夜里醒来，左肩发紧。"),
        (90, "回看昨天的记录，我只记得醒来后才注意到左肩紧，不知道自己为什么醒。"),
        (82, "没开会，下午大半时间在赶稿。心情挺好，左肩却紧得分心。"),
        (78, "昨天记的睡眠有七个多小时，今天左肩还是发紧。"),
        (7, "散会整理笔记时，左肩有点紧。"),
        (2, "今天也连着开了两场会，左肩只是偶尔有点感觉。"),
        (0, "白天开会时我挺平静，深夜左肩却又发紧了。"),
    )
    # Same self-rated stress, different daily pain and shoulder descriptions.
    memories = (
        (154, "视频会上有点紧", True),
        (82, "没开会，左肩也紧", False),
        (2, "两场会后，左肩还好", True),
    )
    return {
        "rows": rows,
        "records": _clinical_records(rows),
        "notes": [
            {"date": rows[-1 - age]["date"], "text": f"模拟自述 · {text}", "regionId": _REGION}
            for age, text in diary
        ],
        "checkpoints": [
            {
                "date": rows[-1 - age]["date"],
                "title": f"模拟 · {title}",
                "regionId": _REGION,
                "persona": persona,
            }
            for age, title, persona in memories
        ],
    }
