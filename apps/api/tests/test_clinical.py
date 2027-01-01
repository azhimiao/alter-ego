"""The ledger compares transcription versions and never infers a local score."""

import json
from copy import deepcopy
from datetime import date, timedelta

import pytest

from app.agents.clinical_audit import audit, brief


REGION = {"regionId": "left_shoulder", "label": "左肩"}


def visit(uid, day, **changes):
    return {
        "id": uid, "rootId": uid, "version": 1, "date": day,
        "timestamp": day + "T09:00:00+08:00", "regionId": REGION["regionId"],
        "institution": "甲机构", "diagnosis": "间歇发紧", "department": "全科",
        "evidenceAtTime": ["个人自述"], "prescriptionOrPlan": "未记录",
        "longitudinalStatus": "aligned", "source": "手工转录", **changes,
    }


def sample_days():
    pivot = date(2026, 3, 2)
    return [
        {"date": (pivot + timedelta(days=i)).isoformat(),
         "sleep": 6 if i < 0 else 8, "pain": 0 if i < 0 else 10}
        for i in (-14, -6, -1, 1, 10, 14)
    ]


def test_empty_snapshots_and_daily_only():
    empty = brief([], [], {})
    assert empty["redacted"] and not empty["demo"]
    assert empty["versionCount"] == 0
    assert empty["records"] == empty["findings"] == empty["rows"] == []
    assert empty["region"]["regionId"] == ""
    assert "未提供就诊记录" in empty["summary"]
    report = brief([], sample_days(), REGION, demo=True)
    assert report["source"] == "模拟记录"
    assert not report["findings"] and len(report["rows"]) == 5
    assert "5 天有记录" in report["summary"]


def test_latest_version_wins_without_mutating_sources_or_leaking_superseded_text():
    first = visit("v1", "2026-03-01", institution="旧机构", diagnosis="旧版私密字样",
                  longitudinalStatus="diverging_needs_review", symptomScore=9)
    corrected = visit("v2", "2026-02-28", rootId="v1", version=2,
                      timestamp="2026-02-28T22:00:00Z", symptomScore=2)
    second = visit("b", "2026-03-04", symptomScore=2)
    records = [second, corrected, first, deepcopy(first)]
    before = deepcopy(records)
    private = audit(records, [])
    assert private["versionCount"] == 3
    assert [entry["id"] for entry in private["records"]] == ["v2", "b"]
    assert not private["findings"]
    assert private == audit(records[::-1], [])
    full = brief(records, [], REGION, redacted=False)
    assert "旧版私密字样" not in json.dumps(full, ensure_ascii=False)
    full["records"][0]["evidenceAtTime"].append("额外注释")
    assert records == before


def test_order_by_visit_day_and_resolved_records_remain_future_baselines():
    a = visit("a", "2026-03-01", symptomScore=4)
    b = visit("b", "2026-03-02", symptomScore=6.5, institution="乙机构",
              diagnosis="白天不适", longitudinalStatus="resolved")
    c = visit("c", "2026-03-03", symptomScore=1.25,
              longitudinalStatus="diverging_needs_review")
    assert not audit([a, b], [])["findings"]
    result = audit([c, b, a], [])
    assert result == audit([a, b, c], [])
    assert [item["kind"] for item in result["findings"]] == ["institution", "symptom", "manual"]
    by_kind = {f["kind"]: f for f in result["findings"]}
    assert by_kind["manual"]["recordIds"] == ["c"]
    assert by_kind["symptom"]["recordIds"] == by_kind["institution"]["recordIds"] == ["b", "c"]
    assert "-5.25 分" in by_kind["symptom"]["detail"]
    assert all(k["question"].endswith("？") for k in by_kind.values())


@pytest.mark.parametrize("changes", [
    {"regionId": "stomach"}, {"regionId": ""}, {"regionId": "not_an_anchor"},
    {"institution": " 甲 机 构 "}, {"institution": "未提供"}, {"institution": ""},
    {"diagnosis": " 间歇 发紧。 "}, {"diagnosis": "未知"}, {"diagnosis": ""},
])
def test_do_not_infer_cross_site_disagreement_from_missing_or_equivalent_text(changes):
    other = visit("b", "2026-04-01", **{"institution": "乙机构", "diagnosis": "活动中不适", **changes})
    assert not audit([visit("a", "2026-03-31"), other], [])["findings"]


def test_same_day_scores_never_create_an_ordered_change_or_a_misleading_baseline():
    records = [
        visit("a", "2026-01-01", symptomScore=0),
        visit("b", "2026-01-02", symptomScore=1),
        visit("c", "2026-01-02", symptomScore=2),
        visit("d", "2026-01-03", symptomScore=10, regionId="stomach"),
        visit("e", "2026-01-04", symptomScore=3),
    ]
    result = audit(records[::-1], [])
    assert len(result["findings"]) == 1
    finding = result["findings"][0]
    assert finding["recordIds"] == ["a", "e"] and "+3 分" in finding["detail"]


def test_context_only_uses_same_metric_observed_days_and_never_supplies_local_pain():
    records = [visit("a", "2026-03-02", regionId="stomach"), visit("b", "2026-03-03", regionId="stomach")]
    days = sample_days() + [
        {"date": day, "sleep": 20, "pain": 5}
        for day in ("2026-03-02", "2026-02-15", "2026-03-17")
    ]
    result = audit(records, days[::-1])
    assert not result["findings"]
    entry = result["records"][0]
    assert "symptomScore" not in entry
    assert "睡眠日均 6.0 → 8.0 小时" in entry["context"]
    assert "全身疼痛自评日均 0.0 → 10.0 分（3 天 / 3 天）" in entry["context"]
    # The third day on one side cannot be replaced with copies of another day.
    days[0] = deepcopy(days[1])
    assert "context" not in audit(records, days)["records"][0]


def test_context_uses_only_one_known_pulse_definition():
    records = [visit("a", "2026-03-02", regionId="heart")]
    days = [{"date": row["date"], "hr": 60 + index, "hrType": "restingHeartRate"}
            for index, row in enumerate(sample_days())]
    result = audit(records, days)
    assert "静息心率日均 61.0 → 64.0 次/分" in result["records"][0]["context"]
    assert not result["findings"]
    days[-1]["hrType"] = "heartRate"
    assert "context" not in audit(records, days)["records"][0]
    for row in days:
        row.pop("hrType")
    assert "context" not in audit(records, days)["records"][0]


def test_most_recent_wording_per_institution_and_latest_questions_first():
    records = [
        visit("a", "2026-02-01", diagnosis="甲"),
        visit("b", "2026-02-02", diagnosis="乙"),
        visit("c", "2026-02-03", diagnosis="乙", institution="乙机构"),
        visit("d", "2026-02-04", diagnosis="丙", institution="丙机构"),
        visit("e", "2026-02-05", diagnosis="丁", institution="乙机构"),
    ]
    findings = audit(records[::-1], [])["findings"]
    assert [f["recordIds"] for f in findings] == [["d", "e"], ["c", "d"]]


def test_duplicate_version_timestamp_tie_uses_absolute_time_and_never_revives_an_invalid_revision():
    a = visit("a", "2026-02-01", timestamp="2026-02-02T09:00:00+08:00")
    b = visit("b", "2026-02-01", rootId="a", timestamp="2026-02-02T02:00:00Z")
    assert audit([b, a], [])["records"][0]["id"] == "b"
    invalid = visit("c", "2026-02-30", rootId="a", version=2)
    assert not audit([b, invalid, a], [])["records"]


def test_redacted_projection_allows_no_free_text_ids_or_unknown_fields():
    secret = "李某-13800000000-li@example.org"
    raw = {
        "department": secret, "prescriptionOrPlan": secret, "evidenceAtTime": [secret],
        "note": secret, "source": secret, "divergenceNote": secret, "context": secret,
        "regionLabel": secret, "attachments": [{"person": secret}], "regionId": "left_shoulder",
    }
    records = [
        visit(secret, "2026-02-17", **raw, institution=secret, diagnosis=secret, symptomScore=2),
        visit("2" + secret, "2026-02-19", **raw, institution="乙" + secret, diagnosis="新" + secret,
              symptomScore=4, longitudinalStatus="diverging_needs_review"),
        visit("3" + secret, "2026-02-20", **raw, institution=secret, diagnosis=secret),
        visit("4" + secret, "2026-02-21", regionId=secret, longitudinalStatus=secret, timestamp=secret),
    ]
    rows = [{"date": "2026-02-20", "sleep": 8, "hrType": secret, "source": secret,
             "hrv": 25, "hrvType": secret, "sampleCounts": {"hr": secret}, "sources": {"sleep": secret}}]
    focus = {"regionId": "left_shoulder", "label": secret, "extra": secret}
    snap = brief(records, rows, focus)
    assert secret not in json.dumps(snap, ensure_ascii=False, allow_nan=False)
    assert snap["region"]["regionId"] == "left_shoulder"
    assert snap["records"][-1]["regionId"] == ""
    assert [r["institution"] for r in snap["records"][:3]] == ["机构 A", "机构 B", "机构 A"]
    assert all(not r["evidenceAtTime"] and not r["timestamp"] for r in snap["records"])
    assert snap["rows"] == [{"date": "2026-02-20", "sleep": 8, "hrv": 25, "hrvType": "unspecified"}]
    assert {f["kind"] for f in snap["findings"]} == {"institution", "symptom", "manual"}
    assert all(set(f["recordIds"]) <= {r["id"] for r in snap["records"]} for f in snap["findings"])
    assert "可能被识别" in snap["limits"]
    for value in (None, "false", 0, []):
        assert brief(records, rows, focus, redacted=value) == snap
    full = brief(records, rows, focus, redacted=False)
    assert full["source"] == "持有人授权分享的个人转录"
    assert full["records"][0]["diagnosis"] == secret
    assert full["records"][0]["evidenceAtTime"] == [secret]
    assert full["records"][0]["source"] == full["source"]
    assert "attachments" not in full["records"][0]
    assert full["findings"] == snap["findings"]


def test_invalid_and_duplicate_observations_never_escape_as_values_or_dates():
    rows = [
        {"date": "2026-02-28", "steps": 0, "sleep": 0, "hrv": 10, "hrvType": "SDNN", "pain": True},
        {"date": "2026-02-28", "mood": 0, "hrv": 10, "hrvType": "RMSSD", "hr": float("inf")},
        {"date": "2026-02-29", "pain": 5}, {"date": "2026-03-02T10:00", "sleep": 7},
        {"date": "2026-03-01", "stress": 11, "sleep": -2, "steps": 1.1, "pain": float("nan")},
    ]
    records = [visit("a", "2026-02-28", symptomScore=False),
               visit("b", "2026-02-29", symptomScore=5),
               visit("c", "2026-03-01", symptomScore=float("nan"))]
    result = brief(records, rows, {"regionId": "private-alias", "label": "private-label"})
    assert result["rows"] == [{"date": "2026-02-28", "steps": 0, "sleep": 0, "mood": 0}]
    assert result == brief(records[::-1], rows[::-1], {})
    assert len(result["records"]) == 2 and not result["findings"]
    assert all("symptomScore" not in r for r in result["records"])
    assert "private-" not in json.dumps(result, allow_nan=False)
