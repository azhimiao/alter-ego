"""A sealed persona may quote dated diary evidence, without inventing a local score."""

from copy import deepcopy
import json

import pytest

from app.history import past_reply


END = "2024-03-01"


def note(text, region="left_knee", day=END, **extra):
    return {"id": text, "date": day, "text": text, "kind": "sense", "regionId": region, **extra}


def sealed(*notes, **extra):
    return {
        "isSimulatedPersonaAllowed": True,
        "date": END, "timestamp": f"{END}T12:00:00+08:00",
        "events": list(notes), "regionId": "left_knee",
        "summary": {"pain": 9.7, "hr": 72, "hrv": 51, "sleep": 6.4, "stress": 3.5,
                    "dates": dict.fromkeys(["pain", "hr", "hrv", "sleep", "stress"], END)},
        **extra,
    }


@pytest.mark.parametrize("question", [
    "左膝很痛吗？", "有没有胃痛", "左肩有没有疼痛？", "右手腕酸痛吗？",
    "当时关节痛吗？", "那时头痛睡不着吗？", "走路时右脚踝疼吗？", "左斜方肌痛吗？",
    "痛经吗？", "心里痛吗？",
])
def test_local_question_without_matching_diary_is_unknown(question):
    snapshot = sealed(note("右膝酸痛。", "right_knee"), note("膝盖痛。", "knee"),
                      note("左膝有点紧。"), note("肚子疼。", "abdomen"))
    answer = past_reply(snapshot, question)
    assert not answer["references"]
    assert any(word in answer["reply"] for word in ("没有", "不足", "不清楚"))
    assert "9.7" not in answer["reply"] and "全身疼痛" not in answer["reply"]


def test_exact_region_can_come_from_the_diary_or_the_tag():
    knee = note("下楼时有点疼。", "knee_l", "2024-02-29")
    stomach = note("昨晚胃隐隐作痛。", "")
    snapshot = sealed(knee, stomach, note("右膝很疼。", "left_knee"))
    before = deepcopy(snapshot)
    for question, expected, text in [
        ("左膝很痛吗？", knee, "下楼时有点疼"), ("有没有胃痛", stomach, "胃隐隐作痛"),
    ]:
        answer = past_reply(snapshot, question)
        assert answer["references"][0]["id"] == expected["id"]
        assert expected["date"] in answer["reply"] and text in answer["reply"]
        assert "9.7" not in answer["reply"]
        assert answer["asOf"] == END and answer["label"] == "基于历史记录的模拟推演，非原始实录"
        assert json.loads(json.dumps(answer, allow_nan=False)) == answer
    assert snapshot == before


def test_a_denial_is_quoted_as_written_and_not_promoted_to_a_symptom():
    mixed = note("左膝没有痛，右膝却很疼。", "right_knee")
    snapshot = sealed(mixed)
    left = past_reply(snapshot, "那时左膝痛吗？")
    right = past_reply(snapshot, "右膝呢？")
    assert "「左膝没有痛」" in left["reply"] and "右膝" not in left["reply"]
    assert "「右膝却很疼」" in right["reply"] and "左膝" not in right["reply"]
    assert not past_reply(sealed(note("左膝发麻，右膝疼痛。")), "左膝痛吗？")["references"]
    assert "没有胃痛" in past_reply(sealed(note("没有胃痛。", "")), "胃疼吗？")["reply"]
    both = past_reply(snapshot, "左膝和右膝痛吗？")
    assert "左膝没有痛" in both["reply"] and "右膝却很疼" in both["reply"]
    assert len(both["references"]) == 1


def test_earlier_record_is_scoped_to_the_seal_and_later_backfill_is_invisible():
    on_time = note("早上左膝有点酸疼。", timestamp="2024-03-01T04:00:00Z")
    later = [
        note("左膝疼，未来日记", day="2024-03-02"),
        note("左膝疼，后来补记", day="2024-02-29", timestamp="2024-03-02T09:00:00+08:00"),
        note("左膝疼，封存之后", timestamp="2024-03-01T04:00:01Z"),
        note("左膝疼，坏日期", day="2024-02-30"),
        note("左膝疼，坏时间", timestamp="坏时间"),
    ]
    expected = past_reply(sealed(on_time), "左膝很痛吗？")
    assert expected["references"] and "早上" in expected["reply"]
    assert past_reply(sealed(*later, on_time), "左膝很痛吗？") == expected
    assert not past_reply(sealed(*later), "左膝很痛吗？")["references"]


def test_relative_time_is_anchored_to_the_snapshot_and_not_current_clock():
    snapshot = sealed(note("左膝发紧。"), note("左膝隐隐作痛。", day="2024-02-29"))
    for query in ("昨天左膝怎么样？", "2024年2月29日左膝疼吗？", "2月29号左膝痛吗？"):
        assert "2024-02-29" in past_reply(snapshot, query)["reply"]
    for query in ("今天左膝痛吗？", "明天左膝痛吗？", "2024-03-02左膝怎么样？", "2月30号左膝痛吗？"):
        assert not past_reply(snapshot, query)["references"]
    assert "左膝发紧" in past_reply(snapshot, "那时左膝还会紧吗？")["reply"]


def test_simulated_content_and_other_peoples_reports_are_not_personal_diary_evidence():
    generated = [
        note("左膝痛", kind="simulation"), note("左膝很痛", isSimulated=True),
        note("左膝剧痛", source="平行支线推演"), note("模拟自述 · 左膝痛"),
        note("如果左膝疼该怎么办？"), note("我朋友左膝痛。"),
    ]
    assert not past_reply(sealed(*generated), "左膝疼吗？")["references"]
    demo = note("模拟自述 · 散会整理笔记时，左肩有点紧。", "left_shoulder")
    answer = past_reply(sealed(demo, demo=True), "那时左肩还会紧吗？")
    assert "左肩有点紧" in answer["reply"] and "模拟自述" in answer["reply"]
    assert "模拟自述" in answer["references"][0]["text"]
    snapshot = sealed(note("模拟考试时胃痛。", "stomach"))
    assert "模拟考试时胃痛" in past_reply(snapshot, "胃痛吗？")["reply"]
    snapshot["summary"]["sources"] = {"sleep": "模拟 · 预测"}
    assert "6.4" not in past_reply(snapshot, "睡了多久？")["reply"]


@pytest.mark.parametrize("text", [
    "左膝疼吗？", "左膝疼?", "如果左膝疼", "要是左膝疼", "不要记录左膝疼",
    "我朋友左膝疼了", "左膝疼是否需要休息", "文章里提到左膝疼",
])
def test_history_question_and_general_search_share_an_evidence_boundary(text):
    snapshot = sealed(note(text))
    for query in ("那时左膝疼吗？", "朋友", "休息", "文章", "记录"):
        assert not past_reply(snapshot, query)["references"]


@pytest.mark.parametrize("text", ["主要是左膝疼", "我左膝没有疼"])
def test_history_preserves_a_direct_statement(text):
    answer = past_reply(sealed(note(text)), "那时左膝痛吗？")
    assert text in answer["reply"] and len(answer["references"]) == 1


def test_global_metrics_are_dated_and_never_projected_into_other_days():
    snapshot = sealed(note("左膝疼。"))
    for query, expected in [
        ("全身疼痛评分多少？", "全身疼痛自评是 9.7 /10"),
        ("那时疼痛几分？", "全身疼痛自评是 9.7 /10"),
        ("当时睡得怎么样？", "总睡眠是 6.4 小时"),
        ("昨晚睡得怎么样？", "总睡眠是 6.4 小时"),
        ("那时压力是多少？", "压力自评是 3.5 /10"),
        ("当时心率变异性是多少？", "HRV是 51 ms"),
    ]:
        answer = past_reply(snapshot, query)
        assert END in answer["reply"] and expected in answer["reply"]
        assert not answer["references"]
    for query in ("昨天压力是多少？", "明天压力是多少？"):
        assert "3.5" not in past_reply(snapshot, query)["reply"]
    for bad_day in ("2024-03-02", "2024-02-30", None):
        snapshot["summary"]["dates"]["stress"] = bad_day
        assert "3.5" not in past_reply(snapshot, "压力多少？")["reply"]


def test_unauthorized_persona_never_returns_evidence():
    with pytest.raises(ValueError, match="没有授权"):
        past_reply(sealed(note("左膝酸疼。"), isSimulatedPersonaAllowed=False), "左膝疼吗？")
