"""Consent, data boundaries and diary linkage for the local companion API.

Use temporary synthetic archives and the real local graph. No model files,
existing profiles, microphones or external services are required.
"""
from datetime import date, timedelta
import json

from fastapi.testclient import TestClient
import pytest

from app.agents import companion
from app.common import today
from app.main import app_factory


TURN = "/api/personal/companion/turn"
NOTE = "/api/personal/companion/note"
EXAMPLE = "今天和领导谈完，我很委屈，左肩发紧。"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("ALTEGO_LLM", "off")
    app = app_factory(tmp_path)
    with TestClient(app) as client:
        ticket = app.state.tickets.issue()
        assert client.post("/api/unlock", json={"ticket": ticket}).is_success
        yield client


def data(response):
    assert response.is_success, (response.status_code, response.text[:250])
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def day(ago):
    return (date.today() - timedelta(days=ago)).isoformat()


def forbidden(*args, **kwargs):
    pytest.fail("This operation must not run in the current consent state")


def forbid_archive(api, monkeypatch):
    for name in ("load", "save"):
        monkeypatch.setattr(api.app.state.store, name, forbidden)


def test_both_routes_require_the_owner(api, monkeypatch):
    forbid_archive(api, monkeypatch)
    with TestClient(api.app) as visitor:
        for path, body in ((TURN, {"text": EXAMPLE, "useContext": True}),
                           (NOTE, {"text": EXAMPLE, "consent": True, "revision": 0})):
            response = visitor.post(path, json=body)
            assert response.status_code == 401
            assert EXAMPLE not in response.text


@pytest.mark.parametrize("bad", [
    {"text": " "}, {"text": "雨" * 801}, {"mode": "diagnose"}, {"useContext": "true"},
    {"history": [{"user": "你好", "reply": "我在听"}] * 9},
    {"history": [{"user": "你好", "reply": "我在听", "consent": True}]},
    {"consent": True}, {"metrics": [{"date": today(), "hr": 77}]},
])
def test_turn_contract_rejects_extra_data_without_echoing_text(api, monkeypatch, bad):
    forbid_archive(api, monkeypatch)
    response = api.post(TURN, json={"text": EXAMPLE, **bad})
    assert response.status_code == 422 and EXAMPLE not in response.text


@pytest.mark.parametrize("mode", ["listen", "explore", "steps"])
def test_conversation_can_locate_a_region_without_opening_an_archive(api, monkeypatch, mode):
    forbid_archive(api, monkeypatch)
    result = data(api.post(TURN, json={"text": EXAMPLE, "mode": mode, "sex": "male"}))
    assert result["engine"] == "本机规则" and result["reply"]
    assert result["regionId"] == "left_shoulder"
    assert "metrics" not in result and "revision" not in result
    quotes = {item["kind"]: item["quote"] for item in result["notes"]}
    assert all(quote in EXAMPLE for quote in quotes.values())
    assert "和领导谈完" in quotes["context"] and "委屈" in quotes["feeling"]
    assert "左肩发紧" in quotes["body"]


def test_history_supports_recall_but_is_not_itself_a_new_note(api, monkeypatch):
    forbid_archive(api, monkeypatch)
    history = [
        {"user": EXAMPLE, "reply": "我听到你说的这些了。"},
        {"user": "不要记录，右膝酸痛", "reply": "知道了。"},
    ]
    result = data(api.post(TURN, json={"text": "回顾刚才的话", "history": history}))
    assert "委屈" in result["reply"] and "左肩发紧" in result["reply"]
    assert "右膝" not in result["reply"]
    assert result["notes"] == [] and not result.get("regionId")


def test_api_returns_only_literal_current_turn_quotes_in_allowed_categories(api, monkeypatch):
    forbid_archive(api, monkeypatch)
    keep = {"kind": "feeling", "quote": "委屈"}

    def answer(text, history, **kwargs):
        assert history == [] and kwargs["context"] is None
        return {"reply": "我在听。", "notes": [
            keep, {"kind": "body", "quote": "胃痛"}, {"kind": "diagnosis", "quote": "委屈"},
            {"kind": "need", "quote": ""},
        ]}

    monkeypatch.setattr(companion, "respond", answer)
    history = [{"user": "不要记下来，我有胃痛", "reply": "好。"}]
    assert data(api.post(TURN, json={"text": EXAMPLE, "history": history}))["notes"] == [keep]


def test_opt_in_context_only_reads_the_latest_eligible_values(api, monkeypatch):
    store = api.app.state.store
    profile = store.load("personal")
    profile["rows"] = [
        {"date": day(7), "hr": 64, "sleep": 6},
        {"date": day(6), "sleep": 7.5, "steps": 5000},
        {"date": day(1), "hrv": 42, "hrvType": "rmssd", "pain": 8, "stress": 5},
        {"date": today(), "steps": 6100, "mood": 6, "breathing": 18},
        {"date": day(-1), "sleep": 9, "hr": 73},
    ]
    profile["events"].append({"text": "其他私人自述", "date": today()})
    store.save("personal", profile)
    before = store.load("personal")
    expected = [
        {"label": "总睡眠", "unit": "小时", "value": 7.5, "date": day(6), "source": "个人档案"},
        {"label": "HRV · RMSSD", "unit": "ms", "value": 42, "date": day(1), "source": "个人档案"},
        {"label": "步数", "unit": "步", "value": 6100, "date": today(), "source": "个人档案"},
    ]
    responder = companion.respond

    def limited(text, history, **kwargs):
        assert kwargs["context"] == {"demo": False, "metrics": expected}
        return responder(text, history, **kwargs)

    monkeypatch.setattr(companion, "respond", limited)
    monkeypatch.setattr(store, "save", forbidden)
    result = data(api.post(TURN, json={"text": "看看我的 HRV 数据", "useContext": True}))
    assert result["metrics"] == expected
    assert "42" in result["reply"] and "RMSSD" in result["reply"]
    assert "其他私人自述" not in json.dumps(result, ensure_ascii=False)
    assert store.load("personal") == before


def test_context_is_scoped_to_profile_and_one_request(api):
    store = api.app.state.store
    personal, demo = store.load("personal"), store.load("demo")
    ask = {"text": "对照身体记录", "useContext": True}
    sample = data(api.post(TURN.replace("personal", "demo"), json=ask))
    assert sample["metrics"] and all(r["source"] == "演示数据" for r in sample["metrics"])
    assert data(api.post(TURN, json=ask))["metrics"] == []
    assert "metrics" not in data(api.post(TURN, json={"text": ask["text"]}))
    assert store.load("personal") == personal and store.load("demo") == demo


@pytest.mark.parametrize("text", [
    "不要记录，左肩发紧", "别保存这段话，我很焦虑", "我不希望有任何记录", "我叫测试，左肩发紧",
])
def test_protected_text_overrides_both_switches(api, monkeypatch, text):
    forbid_archive(api, monkeypatch)
    turn = data(api.post(TURN, json={"text": text, "useContext": True}))
    assert turn["noRecord"] and turn["notes"] == [] and "metrics" not in turn
    response = api.post(NOTE, json={"text": text, "revision": 0, "consent": True})
    assert response.status_code == 422 and text not in response.text


@pytest.mark.parametrize(("text", "kind"), [
    ("我现在突然胸痛，呼吸困难", "urgent"),
    ("我想自杀", "crisis"),
    ("我真的撑不下去了", "crisis"),
])
def test_safety_notice_precedes_dialogue_archive_and_graph(api, monkeypatch, text, kind):
    forbid_archive(api, monkeypatch)
    monkeypatch.setattr(companion, "respond", forbidden)
    monkeypatch.setattr("app.main.run", forbidden)
    for path, body in ((TURN, {"useContext": True}), (NOTE, {"revision": 0, "consent": True})):
        response = api.post(path, json={"text": text, **body})
        result = data(response)
        assert set(result) == {"notice"} and result["notice"]["kind"] == kind
        assert text not in response.text


@pytest.mark.parametrize("fields", [
    {}, {"consent": False}, {"consent": "true"}, {"consent": 1},
    {"consent": True, "history": []}, {"consent": True, "noteDate": day(-1)},
])
def test_recording_requires_explicit_consent_and_only_reviewed_fields(api, monkeypatch, fields):
    forbid_archive(api, monkeypatch)
    response = api.post(NOTE, json={"text": EXAMPLE, "revision": 0, **fields})
    assert response.status_code == 422 and EXAMPLE not in response.text


def test_only_confirmed_words_persist_with_the_correct_session_and_location(api):
    store = api.app.state.store
    original = store.load("personal")
    line = "留在会话中的独立细节。" + EXAMPLE
    result = data(api.post(TURN, json={"text": line}))
    assert result["notes"] and store.load("personal") == original
    body = {"text": EXAMPLE, "consent": True, "revision": 0, "noteDate": day(2)}
    entry = data(api.post(NOTE, json=body))
    assert entry["revision"] == 1
    assert "和领导谈完" in entry["observations"]["context"]
    assert entry["observations"]["moodCue"] == "委屈"
    assert entry["directorCommand"]["highlightRegionIds"] == ["left_shoulder"]
    saved = store.load("personal")
    event, = saved["events"]
    assert event["text"] == EXAMPLE and event["date"] == day(2)
    assert event["source"] == "身心助手 · 本人确认" and event["regionId"] == "left_shoulder"
    assert event["sessionId"] == entry["id"] == saved["current"]["id"]
    assert saved["sessions"] == [saved["current"]]
    assert "留在会话中的独立细节" not in json.dumps(saved, ensure_ascii=False)
    assert api.post(NOTE, json=body).status_code == 409
    assert store.load("personal") == saved
    assert store.load("demo")["revision"] == 0


@pytest.mark.parametrize("text", ["如果左肩发紧会怎样？", "朋友说她左肩发紧"])
def test_hypothetical_or_third_party_text_remains_only_in_the_diary(api, text):
    store = api.app.state.store
    result = data(api.post(TURN, json={"text": text}))
    assert result["notes"] == [] and not result.get("regionId")
    saved = data(api.post(NOTE, json={"text": text, "consent": True, "revision": 0}))
    assert saved == {"journalOnly": True, "revision": 1}
    profile = store.load("personal")
    assert profile["current"] is None and not profile["sessions"] and not profile["rows"]
    event, = profile["events"]
    assert event["kind"] == "reflection" and event["text"] == text and not event["regionId"]
    assert data(api.get("/api/personal/state"))["events"] == [event]
    diary = data(api.post("/api/personal/search", json={"question": "左肩发紧"}))
    assert diary[0]["id"] == event["id"]
    own = data(api.post(NOTE, json={"text": "我左肩发紧", "consent": True, "revision": 1}))
    assert all(note["id"] != event["id"] for note in own["contextNotes"])


def test_a_mixed_account_retains_the_authors_feeling_but_not_someone_elses_symptom(api):
    mixed = "朋友说她左肩发紧，我很担心"
    first = data(api.post(NOTE, json={"text": mixed, "consent": True, "revision": 0}))
    assert first["observations"]["moodCue"] == "担心"
    assert not first["directorCommand"]["highlightRegionIds"]
    data(api.post(NOTE, json={"text": EXAMPLE, "consent": True, "revision": 1}))
    current = data(api.post(NOTE, json={"text": "我左肩发紧", "consent": True, "revision": 2}))
    assert [note["text"] for note in current["contextNotes"]] == [EXAMPLE]


@pytest.mark.parametrize(("line", "feeling"), [
    ("我怕晚上会左肩发紧", "怕"),
    ("我担心晚上会睡不着", "担心"),
    ("我害怕今晚左肩发紧", "害怕"),
    ("今天担心明天会胃痛", "担心"),
    ("我担心今晚心率140次/分", "担心"),
    ("我怕左肩还会疼", "怕"),
])
def test_a_feared_event_is_not_an_observed_symptom_or_measurement(api, line, feeling):
    data(api.post(NOTE, json={"text": "左肩发紧", "consent": True, "revision": 0}))
    result = data(api.post(NOTE, json={"text": line, "consent": True, "revision": 1}))
    obs = result["observations"]
    assert obs["moodCue"] == feeling
    assert not obs["symptom"] and not obs["metrics"]
    assert not result["directorCommand"]["highlightRegionIds"]
    assert not result["updatedNodes"] and not result["contextNotes"]
    assert api.app.state.store.load("personal")["events"][-1]["text"] == line


@pytest.mark.parametrize(("line", "region", "symptom"), [
    ("左肩发紧，我担心今晚睡不着", "left_shoulder", "发紧"),
    ("我担心晚上会左肩发紧，刚才右膝有点疼", "right_knee", "疼"),
    ("我害怕时左肩会发紧", "left_shoulder", "发紧"),
    ("我担心胃会不舒服，结果真的胃疼了", "stomach", "疼"),
    ("我左肩已经疼了一周，很担心", "left_shoulder", "疼"),
])
def test_affirmed_symptoms_remain_available_alongside_worry(api, line, region, symptom):
    result = data(api.post(NOTE, json={"text": line, "consent": True, "revision": 0}))
    assert result["observations"]["symptom"] == symptom
    assert result["directorCommand"]["highlightRegionIds"] == [region]


def test_denied_location_never_becomes_an_affirmative_observation(api):
    line = "左肩没有疼"
    result = data(api.post(TURN, json={"text": line}))
    assert result["notes"] == [] and not result.get("regionId")
    saved = data(api.post(NOTE, json={"text": line, "consent": True, "revision": 0}))
    event, = api.app.state.store.load("personal")["events"]
    assert event["text"] == line and not event["regionId"]
    if not saved.get("journalOnly"):
        assert saved["observations"]["negated"] == ["left_shoulder"]
        assert not saved["observations"]["symptom"]
        assert not saved["directorCommand"]["highlightRegionIds"]


def test_self_report_metrics_need_a_separate_confirmation(api):
    store = api.app.state.store
    answer = data(api.post(NOTE, json={
        "text": "昨晚睡了6小时，疼痛3分", "revision": 0, "consent": True,
    }))
    assert answer["observations"]["metrics"]["sleep"] == 6
    assert store.load("personal")["rows"] == []
    data(api.post("/api/personal/confirm-metrics", json={
        "revision": answer["revision"], "date": today(), "token": answer["id"],
    }))
    row, = store.load("personal")["rows"]
    assert row["sleep"] == 6 and "自述" in row["sources"]["sleep"]
