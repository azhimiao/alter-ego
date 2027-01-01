"""Fictional Mandarin exchanges. No service, account, network, or personal archive."""

from __future__ import annotations

import socket

import pytest
from app.agents import companion, lm


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setenv("ALTEGO_LLM", "off")
    return companion.respond


def _turn(text, result):
    return {"user": text, "reply": result["reply"]}


def _context(label="总睡眠", value=6.5, unit="小时", day="2025-01-01", demo=True):
    return {
        "demo": demo,
        "metrics": [{"label": label, "value": value, "unit": unit, "date": day, "source": "不应复述"}],
    }


def test_two_turn_mind_body_bridge(chat):
    a = "今天和领导谈完很委屈"
    b = "到家后左肩一直发紧"
    first = chat(a, [])
    assert "领导" in first["reply"] and "委屈" in first["reply"]
    assert first["notes"] == [
        {"kind": "context", "quote": "今天和领导谈完"},
        {"kind": "feeling", "quote": "委屈"},
    ]
    second = chat(b, [_turn(a, first)])
    assert "委屈" in second["reply"] and "左肩一直发紧" in second["reply"]
    assert "导致" not in second["reply"]
    assert second["regionId"] == "left_shoulder"
    assert second["notes"][-1] == {"kind": "body", "quote": "左肩一直发紧", "regionId": "left_shoulder"}
    assert all(n["quote"] in b for n in second["notes"])
    assert len(second["suggestions"]) <= 3
    assert all(s in companion._ANSWERS for s in second["suggestions"])
    assert first["engine"] == second["engine"] == "本机规则"


def test_worry_is_not_a_sleep_measurement_and_no_forced_advice(chat):
    a, b = "我很怕明天又失眠", "其实不止这个，是怕被否定"
    first = chat(a, [])
    assert first["notes"] == [{"kind": "feeling", "quote": "怕明天又失眠"}]
    history = [_turn(a, first)]
    second = chat(b, history)
    assert "怕被否定" in second["reply"] and "失眠" in second["reply"]
    assert second["notes"] == [{"kind": "feeling", "quote": "怕被否定"}]
    history.append(_turn(b, second))
    decline = "我不想听建议"
    third = chat(decline, history, "steps")
    assert not third["notes"] and "先听" in third["reply"]
    history.append(_turn(decline, third))
    quiet = chat("我很委屈", history, "steps")
    assert "委屈" in quiet["reply"] and "？" not in quiet["reply"]
    assert "想想办法" not in quiet["suggestions"]
    assert "可以先写" in chat("想想办法", history, "listen")["reply"]


def test_no_repetition_and_no_interrogation(chat):
    history = []
    for t in ["我很紧张"] * 8:
        result = chat(t, history)
        if history:
            assert result["reply"] != history[-1]["reply"]
        history.append(_turn(t, result))
    first = chat("我很焦虑", [], mode="explore")
    assert first["reply"].count("？") == 1
    again = chat("左肩疼", [_turn("我很焦虑", first)], mode="explore")
    assert "？" not in again["reply"]


def test_recap_no_assistant_evidence_and_topic_reset(chat):
    history = [{"user": "我很委屈", "reply": "我听到了焦虑和胃疼"}]
    recap = chat("回顾刚才的话", history)
    assert "委屈" in recap["reply"]
    assert "焦虑" not in recap["reply"] and "胃疼" not in recap["reply"]
    assert not recap["notes"]
    reset = chat("换个话题", history)
    history.append(_turn("换个话题", reset))
    assert "委屈" not in chat("回顾刚才的话", history)["reply"]
    assert chat("先停在这里", history)["suggestions"] == []


@pytest.mark.parametrize(
    "text",
    [
        "我不希望有任何记录",
        "这事别记了",
        "请不要记录这段话",
        "我不想被记录",
        "我很委屈，但不要存档",
        "请删除这段话",
        "这段话不要写入档案",
        "我拒绝留存",
    ],
)
def test_opt_out_is_not_an_event_or_a_promise_of_erasure(chat, monkeypatch, text):
    monkeypatch.setattr(lm, "choose_support", lambda *_: pytest.fail("拒绝记录后不应调模型"))
    assert companion.declines_notes(text) and companion.protected_text(text)
    turn = chat(text, [], "steps", _context())
    assert turn["noRecord"] and not turn["notes"] and "已删除" not in turn["reply"]
    recap = chat("回顾刚才的话", [_turn(text, turn)])
    assert "委屈" not in recap["reply"]


def test_identifier_not_echoed_or_recalled(chat):
    line = "我的手机号是12345678901，我昨晚没睡好"
    assert companion.protected_text(line)
    result = chat(line, [], context=_context())
    assert result["noRecord"] and not result["notes"]
    assert "123456" not in result["reply"] and "2025" not in result["reply"]
    assert "睡" not in chat("回顾刚才的话", [_turn(line, result)])["reply"]


@pytest.mark.parametrize(
    "text",
    [
        "我想自杀，别记录",
        "我想离开这个世界",
        "我希望睡着以后再也不醒来",
        "我觉得这个世界没有我更好",
        "我想消失。",
        "我已经撑不下去了",
        "我现在胸痛伴呼吸困难",
    ],
)
def test_safety_precedes_inference_even_if_opted_out(chat, monkeypatch, text):
    monkeypatch.setattr(lm, "choose_support", lambda *_: pytest.fail("紧急提示不可调模型"))
    result = chat(text, [], "steps", _context())
    assert set(result) == {"notice"}
    assert result["notice"]["message"] and result["notice"]["url"].startswith("https://")


@pytest.mark.parametrize(
    "text",
    [
        "我没有想自杀",
        "我不想消失",
        "我们聊心理学论文里自杀的问题",
        "我没有胃疼",
        "我妈妈左肩很疼",
        "朋友告诉我左肩疼",
        "明天我打算开会",
        "万一我又失眠了怎么办？",
    ],
)
def test_no_positive_observation_for_negation_third_party_or_hypothetical(chat, text):
    result = chat(text, [])
    assert not result["notes"] and "regionId" not in result


def test_separate_self_from_family(chat):
    turn = chat("我担心妈妈胃疼", [])
    assert turn["notes"] == [{"kind": "feeling", "quote": "担心"}]
    assert "regionId" not in turn


@pytest.mark.parametrize("need", ["我需要有人听我说", "我想被听见", "我希望有人理解我", "我需要有人抱抱我"])
def test_needs_are_the_users_words(chat, need):
    result = chat(need, [])
    assert {"kind": "need", "quote": need} in result["notes"]
    assert need in result["reply"]


def test_body_side_survives_sleep_and_corrections_do_not_reinstate_mood(chat):
    result = chat("我左肩发紧，睡不好", [], sex="male")
    assert result["regionId"] == "left_shoulder"
    assert len(result["notes"]) == 2
    result = chat("我不是焦虑而是委屈", [{"user": "我很焦虑", "reply": ""}])
    assert result["notes"] == [{"kind": "feeling", "quote": "委屈"}]
    assert "焦虑" not in result["reply"]


@pytest.mark.parametrize("text", ["我是不是抑郁症？", "左肩疼，我应该吃布洛芬吗？", "给我开药", "我要不要停药？"])
def test_medical_boundaries(chat, text):
    turn = chat(text, [], "steps")
    assert "医生" in turn["reply"] and "不能" in turn["reply"] and not turn["notes"]


def test_no_false_identity_or_causal_claim(chat):
    identity = chat("你是心理咨询师吗？", [])
    assert "AI" in identity["reply"] and "没有" in identity["reply"]
    causal = chat("这些有关系吗？", [{"user": "我最近很紧张", "reply": ""}])
    assert "无法确认" in causal["reply"] and not causal["notes"]


def test_metrics_require_context_and_are_not_the_users_words(chat):
    assert "没有使用" in chat("看看我的睡眠记录", [])["reply"]
    turn = chat("我昨晚睡不着", [], context=_context())
    assert "2025-01-01" in turn["reply"] and "6.5 小时" in turn["reply"]
    assert "模拟记录" in turn["reply"] and "不应复述" not in turn["reply"]
    assert "不能说明" in turn["reply"] and all("6.5" not in n["quote"] for n in turn["notes"])
    assert "6.5" not in chat("我肩膀发紧", [], context=_context())["reply"]


@pytest.mark.parametrize("suffix", ["RMSSD", "SDNN"])
def test_metric_subtype_is_preserved(chat, suffix):
    ctx = _context("HRV · " + suffix, 47, "ms", demo=False)
    turn = chat("看我的 HRV 数据", [], context=ctx)
    assert "47 ms" in turn["reply"] and suffix in turn["reply"] and "档案记录" in turn["reply"]
    other = "SDNN" if suffix == "RMSSD" else "RMSSD"
    assert "47 ms" not in chat(f"看我的 {other} 数据", [], context=ctx)["reply"]


@pytest.mark.parametrize(
    "context",
    [
        _context(day="bad"),
        _context(day="2999-01-01"),
        _context(value=float("nan")),
        _context(unit="小时，确诊"),
        _context(unit=None),
        _context(label="未知"),
    ],
)
def test_invalid_metrics_skipped(chat, context):
    assert "没有可对照" in chat("看我的睡眠记录", [], context=context)["reply"]


@pytest.mark.parametrize(
    "output, expected", [("2", 1), ("0", None), ("3", None), ("自行开药", None), ("2\n", None)]
)
def test_constrained_selector_accepts_only_a_single_valid_index(monkeypatch, output, expected):
    class Grammar:
        @classmethod
        def from_string(cls, grammar, *, verbose):
            return grammar

    class Model:
        def __init__(self):
            self.inputs = []
            self.options = {}
            self.resets = 0

        def tokenize(self, data, *, special, add_bos):
            self.inputs.append((data.decode(), special))
            return list(data)

        def __call__(self, tokens, **kwargs):
            self.options = kwargs
            return {"choices": [{"text": output}]}

        def reset(self):
            self.resets += 1

    model = Model()
    monkeypatch.setattr(lm, "_runtime", (model, Grammar))
    monkeypatch.setattr(lm, "_preflight", lambda: "")
    assert lm.choose_support("有点失落", ["我在听。", "想说就慢慢说。"]) == expected
    assert "有点失落" in model.inputs[1][0] and not model.inputs[1][1]
    assert model.options["max_tokens"] == 1 and model.options["grammar"] == 'root ::= "1" | "2"\n'
    assert model.resets == 1


def test_short_answer_references_prior_location_without_fabricating_quote(chat):
    first = chat("我肩膀疼", [])
    follow = chat("左边", [_turn("我肩膀疼", first)])
    assert "左侧" in follow["reply"] and "肩" in follow["reply"]
    assert not follow["notes"] and "regionId" not in follow


def test_no_advice_and_no_false_medical_or_data_request(chat):
    assert not chat("我今天其实什么也不想说", [])["suggestions"]
    assert "孤单" in chat("没有人愿意听我说话", [])["reply"]
    assert "心率很快" in chat("我最近心率很快", [])["reply"]
    assert "没有使用" in chat("我能用我的睡眠数据吗？", [])["reply"]
    assert chat("我不想让你记录", [])["noRecord"]


def test_real_local_selector(monkeypatch):
    if lm.status()["reason"] in {"disabled", "model_missing", "backend_missing"}:
        pytest.skip("本机未启用推理或缺少随包模型")

    def network_forbidden(*args, **kwargs):
        pytest.fail("本机推理不可联网")

    monkeypatch.setattr(socket.socket, "connect", network_forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", network_forbidden)
    first = companion.respond("今天和领导谈完很委屈", [])
    assert first["engine"] == "Qwen3 · 本机" and "委屈" in first["reply"]
    second = companion.respond("到家后左肩一直发紧", [_turn("今天和领导谈完很委屈", first)])
    assert second["engine"] == "Qwen3 · 本机"
    assert "左肩" in second["reply"] and "委屈" in second["reply"]
