"""Self-contained language and spatial tests. No model, clock or GLB required."""

import copy
import json

import pytest

from app.agents.perceptor import parse_narrative


@pytest.fixture
def anchors():
    db = {k: {} for k in "head brain stomach abdomen skin fat breathing heart whole_body chest".split()}
    for base in "shoulder trapezius neck knee arm hand wrist ankle leg eye".split():
        db[base] = {}
        for side in ("left", "right"):
            db[f"{side}_{base}"] = {"side": side}
    db.update({
        "shoulder_l": {"label": "左肩关节", "aliases": ["左肩"]},
        "shoulder_r": {"label": "右肩关节"},
        "lung_l": {"label": "左肺"}, "lung_r": {"label": "右肺"}, "lungs": {},
        "scapula_l": {"label": "左肩胛骨"}, "scapula_r": {"label": "右肩胛骨"},
        "brainstem": {"label": "脑干", "aliases": ["脑干区"]},
        "hand_l": {"label": "左手骨", "aliases": ["左掌骨"]},
        "hand_r": {"label": "右手骨"},
        "cheek": {}, "left_cheek": {}, "right_cheek": {}, "face": {},
        "shin_muscles_l": {"aliases": ["左小腿前侧"]}, "left_shin": {},
        "spleen": {"label": "脾"}, "foot": {"label": "足部"},
        "vagus_nerve_l": {"label": "左迷走神经干", "aliases": ["左侧迷走神经", "左CN X"]},
        "vagus_nerve_r": {"label": "右迷走神经干", "aliases": ["右侧迷走神经", "右CN X"]},
        "cervical_nerve_5_l": {
            "label": "左第五颈神经干（C5）", "aliases": ["左第5颈神经", "左C5神经"],
        },
        "uterus": {"label": "子宫", "male": None, "female": [0, 0, 0]},
        "prostate": {"label": "前列腺", "male": [0, 0, 0], "female": None},
    })
    return db


def parse(text, anchors, **kwargs):
    return parse_narrative(text, anchors, today="2026-01-01", **kwargs)


def test_blueprint_example_is_literal_and_deterministic(anchors):
    text = "左肩一到深夜就发紧，但白天开会时明明觉得自己挺平静"
    before = copy.deepcopy(anchors)
    expected = {
        "regionIds": ["left_shoulder"], "symptom": "发紧", "context": "开会时",
        "timeCue": "深夜", "date": "2026-01-01", "moodCue": "平静", "negated": [],
        "metrics": {}, "intent": "sense", "needsSide": False,
    }
    assert parse(text, anchors) == parse(text, anchors) == expected
    assert json.loads(json.dumps(expected, allow_nan=False)) == expected
    assert anchors == before


@pytest.mark.parametrize(("text", "expected"), [
    ("从背后看左边的肩膀", ["left_shoulder"]),
    ("左膝和右脚踝痛，左膝还肿", ["left_knee", "right_ankle"]),
    ("手腕的右侧很酸", ["right_wrist"]),
    ("右侧的脖子和左边胳膊都不舒服", ["right_neck", "left_arm"]),
    ("双肩发紧", ["left_shoulder", "right_shoulder"]),
    ("左右两侧的膝盖疼", ["left_knee", "right_knee"]),
    ("左、右眼都发酸", ["left_eye", "right_eye"]),
    ("两条腿都有点麻", ["left_leg", "right_leg"]),
    ("右肩颈紧", ["right_shoulder", "right_neck"]),
    ("肩颈左边发紧", ["left_shoulder", "left_neck"]),
    ("我的肩膀很酸，左边", ["left_shoulder"]),
    ("右肩的斜方肌发紧", ["right_trapezius"]),
    ("看左肩关节和右肩胛骨", ["shoulder_l", "scapula_r"]),
    ("看看左肺、右肺和脑干区", ["lung_l", "lung_r", "brainstem"]),
    ("打开呼吸系统、皮肤、皮下脂肪和大脑", ["breathing", "skin", "fat", "brain"]),
    ("左脸干燥发红，皮肤也有点痒", ["left_cheek", "skin"]),
    ("我想看左手掌和右手骨", ["left_hand", "hand_r"]),
    ("定位左掌骨", ["hand_l"]),
    ("左小腿前侧酸痛", ["left_shin"]),
    ("看看脾", ["spleen"]),
    ("查看迷走神经", ["vagus_nerve_l", "vagus_nerve_r"]),
    ("请定位右cn x", ["vagus_nerve_r"]),
    ("请定位左第5颈神经", ["cervical_nerve_5_l"]),
    ("左C5神经", ["cervical_nerve_5_l"]),
    ("显示右第五颈神经干（C5）", []),
    ("昨晚睡眠不足，压力十足，我的脾气也不好", []),
    ("脑袋有点疼", ["head"]),
    ("有点头痛", ["head"]),
    ("胸口闷得慌", ["chest"]),
    ("抬手时右肩痛", ["right_shoulder"]),
    ("低头刷手机以后脖子疼", ["neck"]),
    ("左侧胸口像压着一块石头", ["chest"]),
    ("喘不过气", ["breathing"]),
    ("吃完饭肚子不舒服", ["abdomen"]),
    ("胃有点不舒服", ["stomach"]),
    ("看一下子宫和前列腺", ["uterus"]),
    ("我今天戴了手表、手环，看手机和电脑，心情不错", []),
])
def test_patient_side_longest_alias_and_no_inferred_organ(anchors, text, expected):
    assert parse(text, anchors)["regionIds"] == expected


def test_catalog_filters_and_missing_sides(anchors):
    assert parse("看一下子宫和前列腺", anchors, sex="male")["regionIds"] == ["prostate"]
    assert parse("左肩痛，胃不舒服", {})["regionIds"] == []
    unpaired = parse("肩胛骨疼", anchors)
    assert unpaired["needsSide"] and unpaired["regionIds"] == []
    neutral = parse("肩膀酸痛", anchors)
    assert neutral["needsSide"] and neutral["regionIds"] == ["shoulder"]
    assert not parse("双肩酸痛", anchors)["needsSide"]
    assert not parse("胃疼", anchors)["needsSide"]
    assert parse("左肩痛", {"right_shoulder": {}})["regionIds"] == []
    assert parse("双肩痛", {"left_shoulder": {}})["regionIds"] == []
    uncertain = parse("记不清左肩还是右肩痛", anchors)
    assert uncertain["regionIds"] == ["shoulder"] and uncertain["needsSide"]
    unmarked = parse("迷走神经有点痛", anchors)
    assert unmarked["regionIds"] == [] and unmarked["needsSide"]


@pytest.mark.parametrize(("text", "yes", "no"), [
    ("不是左肩，是右肩", ["right_shoulder"], ["left_shoulder"]),
    ("不是右膝而是左膝", ["left_knee"], ["right_knee"]),
    ("右肩膀不痛，只有左肩发紧", ["left_shoulder"], ["right_shoulder"]),
    ("左肩没事右膝发酸", ["right_knee"], ["left_shoulder"]),
    ("右膝最近不痛了，还是左边有点酸", ["left_knee"], ["right_knee"]),
    ("左肩很僵硬，但右边没有", ["left_shoulder"], ["right_shoulder"]),
    ("左肩颈没有感觉发紧", [], ["left_shoulder", "left_neck"]),
    ("左肩和右肩都不疼，左腕酸", ["left_wrist"], ["left_shoulder", "right_shoulder"]),
    ("没有头痛和胸闷，胃不太舒服", ["stomach"], ["head", "chest"]),
    ("左肩疼，不对，是右边", ["right_shoulder"], ["left_shoulder"]),
    ("左肩不痛，只是发紧", ["left_shoulder"], []),
    ("左肩不疼，而是发紧", ["left_shoulder"], []),
    ("不疼的是右肩，疼的是左肩", ["left_shoulder"], ["right_shoulder"]),
    ("左边膝盖不疼，膝盖疼的是右边", ["right_knee"], ["left_knee"]),
    ("不是左肩，是右侧", ["right_shoulder"], ["left_shoulder"]),
    ("没有左肩痛，也别标右肩", [], ["left_shoulder", "right_shoulder"]),
    ("我不存在左肩痛", [], ["left_shoulder"]),
])
def test_negation_correction_and_scope(anchors, text, yes, no):
    result = parse(text, anchors)
    assert result["regionIds"] == yes
    assert result["negated"] == no
    if not yes:
        assert not result["symptom"] and not result["metrics"]


@pytest.mark.parametrize(("text", "expected"), [
    ("左肩疼痛７．５／１０，压力八分，心情6", {"pain": 7.5, "stress": 8, "mood": 6}),
    ("痛感零分，情绪打10分，压力自评4分", {"pain": 0, "mood": 10, "stress": 4}),
    ("疼痛强度是三点五分", {"pain": 3.5}),
    ("疼痛大约是四分，压力自评分数8", {"pain": 4, "stress": 8}),
    ("昨晚只睡了五个半小时", {"sleep": 5.5}),
    ("昨天晚上睡了7小时30分钟", {"sleep": 7.5}),
    ("睡了6h15m", {"sleep": 6.25}),
    ("睡了半小时", {"sleep": 0.5}),
    ("昨夜睡眠时长390分钟", {"sleep": 6.5}),
    ("心率72bpm，呼吸频率18次/分钟，走了1.2万步", {
        "hr": 72, "hrType": "heartRate", "breathing": 18, "steps": 12_000,
    }),
    ("静息心率56，RMSSD 48毫秒，步数10,001", {
        "hr": 56, "hrType": "restingHeartRate", "hrv": 48, "hrvType": "RMSSD", "steps": 10001,
    }),
    ("HRV 42ms", {"hrv": 42, "hrvType": "unspecified"}),
    ("HRV（RMSSD）= 42ms", {"hrv": 42, "hrvType": "RMSSD"}),
    ("心率变异性（sdnn）54毫秒", {"hrv": 54, "hrvType": "SDNN"}),
    ("手表显示心率82", {"hr": 82, "hrType": "heartRate"}),
    ("压力八分，压力8分，左肩痛4分，右肩痛6分", {"stress": 8}),
])
def test_explicit_measurements(anchors, text, expected):
    result = parse(text, anchors)
    assert result["metrics"] == expected
    assert result["intent"] == "sense"


@pytest.mark.parametrize("text", [
    "心情低落，有点紧张，压力山大", "不焦虑，根本没压力，昨晚睡得不好",
    "心情一般，压力十足，情绪十分低落", "头痛一宿", "心情七上八下，疼一整天",
    "负面情绪打8分", "消极情绪评分7分", "坏心情4分", "HRV 43，SDNN 45",
    "痛了3天，已持续5分钟，痛7分钟", "头痛一阵，胃痛一晚上",
    "头痛2小时，胃痛2星期", "压力3—5分", "疼痛4整天，胃痛5年",
    "左肩痛11分，心情-1分，压力100分", "情绪低落8分", "疼痛7-8分，压力不到8分",
    "压力七八分，痛感3/5，心情约6到7分", "昨天没睡6小时，压力不是八分",
    "昨晚睡了五六小时，不到7小时", "睡了25小时，睡了7小时95分钟",
    "午睡30分钟，深睡2小时，呼吸5次", "走了4公里，心率43ms，HRV 8次/分",
    "不是左肩痛8分，是右肩酸", "今天走了8000步吗？", "打算今晚睡8小时",
    "如果睡了8小时，压力就会降到3分吗？", "我妈妈昨晚睡了六小时",
])
def test_no_inference_ranges_units_or_unobserved_numbers(anchors, text):
    assert parse(text, anchors)["metrics"] == {}


@pytest.mark.parametrize(("text", "when", "metrics"), [
    ("昨晚睡了7小时，今天左肩疼5分", "2026-01-01", {"sleep": 7, "pain": 5}),
    ("昨晚左肩疼5分", "2025-12-31", {"pain": 5}),
    ("前夜睡了六小时", "2025-12-31", {"sleep": 6}),
    ("昨天睡了四小时", "2025-12-31", {"sleep": 4}),
    ("前天开会后左肩疼，昨天压力8分", "2025-12-30", {}),
    ("2024年2月29日胃痛6分", "2024-02-29", {"pain": 6}),
    ("2025-12-27 右腕痛5分", "2025-12-27", {"pain": 5}),
    ("2025-02-29 压力3分", "2026-01-01", {}),
    ("上周六压力6分", "2025-12-27", {"stress": 6}),
    ("昨天压力7分今天右肩痛5分", "2026-01-01", {"pain": 5}),
    ("三天前左膝痛五分", "2025-12-29", {"pain": 5}),
    ("两周前压力6分", "2025-12-18", {"stress": 6}),
    ("前天压力6分昨天压力4分今天右肩痛2分", "2026-01-01", {"pain": 2}),
    ("昨晚左肩痛6分睡了五小时", "2025-12-31", {"pain": 6}),
    ("昨晚没睡好，左肩痛6分", "2026-01-01", {"pain": 6}),
])
def test_one_local_day_and_sleep_wake_date(anchors, text, when, metrics):
    result = parse(text, anchors)
    assert (result["date"], result["metrics"]) == (when, metrics)


def test_intent_and_emotional_boundaries(anchors):
    assert parse("请帮我看看右膝在哪里", anchors)["intent"] == "explore"
    assert parse("大脑", anchors)["intent"] == "explore"
    assert parse("为什么我一开会就肩膀痛？", anchors)["intent"] == "question"
    assert parse("是不是胃不舒服？", anchors)["regionIds"] == ["stomach"]
    muscle = parse("肩颈紧张，HRV 28ms", anchors)
    assert muscle["moodCue"] == "" and muscle["symptom"] == "紧张"
    assert parse("左肩很紧张", anchors)["intent"] == "sense"
    assert parse("我没觉得焦虑，只是心情低落", anchors)["moodCue"] == "低落"
    assert parse("今天很开心", anchors)["moodCue"] == "开心"
    assert parse("今天不开心", anchors)["moodCue"] == "不开心"
    assert parse("白天开会我没觉得紧张，到了深夜左肩却很紧", anchors)["timeCue"] == "深夜"
    assert parse("今天开会，我主要是左肩发紧", anchors)["intent"] == "sense"
    assert parse("昨晚没睡好，今天左肩发紧", anchors)["symptom"] == "发紧"
    assert parse("左肩没问题，但睡不着", anchors)["regionIds"] == []


@pytest.mark.parametrize("text", [
    "他昨天左肩痛8分，心情很差", "朋友开会后头痛，我来帮忙问一下", "如果左膝痛4分，压力是不是高？"
])
def test_not_my_observation(anchors, text):
    result = parse(text, anchors)
    assert result["intent"] == "question"
    for key in ("regionIds", "symptom", "metrics", "moodCue", "context", "needsSide"):
        assert not result[key]


@pytest.mark.parametrize("text", [
    "看手机时右手腕很酸", "看电脑时间长了左肩发紧", "回到家之后很开心，但左肩还是疼",
    "我观察到开会时肩膀发紧", "刚刚打开电脑，有点想睡觉",
])
def test_descriptions_of_actions_are_not_viewer_commands(anchors, text):
    assert parse(text, anchors)["intent"] == "sense"


@pytest.mark.parametrize("text", ["胃疼，想知道啥原因", "请问我心情和压力有关系吗", "为何肩膀发紧"])
def test_questions_without_question_marks(anchors, text):
    assert parse(text, anchors)["intent"] == "question"


def test_candidate_cannot_change_location_observation_or_date(anchors):
    text = "昨晚项目开会时左肩很紧，我没感觉焦虑"
    hints = {
        "used": True, "mode": "sense", "situation": "项目开会时", "body": "右肩痛",
        "time": "明晚", "emotion": "焦虑", "regionIds": ["heart"], "metrics": {"pain": 9},
    }
    plain = parse(text, anchors)
    assert parse(text, anchors, hints=hints) == {**plain, "context": "项目开会时"}
    assert parse(text, anchors, hints={**hints, "used": False}) == plain
    assert parse(text, anchors, hints={**hints, "situation": ["开会"]}) == plain


@pytest.mark.parametrize("text", [
    "今天我妈妈胃痛，我感觉很担心。", "我担心妈妈胃痛", "今天室友说‘我胃痛’，我很担心",
    "我很担心小王胃痛", "刚才朋友说她压力八分，我很担心",
    "我担心妈妈胃痛，疼痛8分，已经有两天了",
])
def test_family_member_is_not_the_diarist(anchors, text):
    result = parse(text, anchors)
    assert result["intent"] == "sense"
    assert result["moodCue"] == "担心"
    assert result["regionIds"] == result["negated"] == []
    assert result["symptom"] == result["context"] == ""
    assert result["metrics"] == {}


@pytest.mark.parametrize("text", [
    "昨天同事说她早上很焦虑，有胃痛和头痛",
    "昨晚朋友头痛，今天说好多了。",
    "他跟我说左肩疼，压力7分", "我妈妈告诉我她昨晚只睡了五小时",
    "朋友说：我胃不舒服", "今天我朋友说我右膝不舒服",
    "我们培训中举了个例子，说有人左肩疼。", "资料里的案例写着‘今天右肩疼’。",
    "小说中的人说胃痛，工作时感到焦虑", "“我感觉很焦虑，昨天头痛。”",
])
def test_third_party_or_cited_examples_are_not_personal_events(anchors, text):
    result = parse(text, anchors)
    assert result["intent"] == "question"
    for key in ("regionIds", "negated", "metrics", "moodCue", "symptom", "context", "needsSide"):
        assert not result[key]


@pytest.mark.parametrize("text", [
    "今天我和同事开会时左肩发紧", "我今天跟妈妈说我左肩发紧", "我和朋友散步后左肩发紧",
    "小王胃疼，我今天左肩发紧", "昨天我妹妹胃痛。今天我自己左肩发紧",
    "我感觉“左肩发紧”", "左肩发紧，妈妈说她很焦虑，压力8分",
    "深夜左肩渐渐发紧，上午同事开会，我没参加。",
])
def test_self_report_survives_next_to_another_person(anchors, text):
    result = parse(text, anchors)
    assert result["intent"] == "sense"
    assert result["regionIds"] == ["left_shoulder"]
    assert result["symptom"] == "发紧"
    assert not result["metrics"] and not result["moodCue"]
    if "同事开会，我没参加" in text:
        assert not result["context"]


@pytest.mark.parametrize(("text", "day", "area", "sensation", "context", "mood"), [
    ("昨天很焦虑，今天左肩疼。", "2026-01-01", "left_shoulder", "疼", "", ""),
    ("昨天左肩疼，今天胃不舒服。", "2025-12-31", "left_shoulder", "疼", "", ""),
    ("昨天很紧张，今天右膝疼，昨天胃痛", "2026-01-01", "right_knee", "疼", "", ""),
    ("昨天肩膀发紧，上周二左膝酸痛。", "2025-12-31", "shoulder", "发紧", "", ""),
    ("昨晚焦虑，今天平静，下午右肩还是疼。", "2026-01-01", "right_shoulder", "疼", "", "平静"),
    ("昨天考试，今天上班，下午右膝疼。", "2026-01-01", "right_knee", "疼", "上班", ""),
    ("昨天吃饭后胃痛，今天午饭后没有，晚上左肩发紧。", "2025-12-31", "stomach", "痛", "吃饭后", ""),
    ("昨晚胃痛，明天希望好些", "2025-12-31", "stomach", "痛", "", ""),
    ("去年胃痛，现在左肩发紧", "2026-01-01", "left_shoulder", "发紧", "", ""),
    ("昨天深夜开会，第二天胃痛", "2026-01-01", "stomach", "痛", "", ""),
    ("上个星期一胃痛", "2025-12-22", "stomach", "痛", "", ""),
    ("昨天左膝没有痛，今天左肩疼", "2026-01-01", "left_shoulder", "疼", "", ""),
    ("2099-10-05头痛，今天右肩发紧", "2026-01-01", "right_shoulder", "发紧", "", ""),
    ("2025-02-29头痛，今天右肩发紧", "2026-01-01", "right_shoulder", "发紧", "", ""),
    ("2025-12-30胃酸胀，明天左肩疼", "2025-12-30", "stomach", "酸胀", "", ""),
])
def test_only_one_day_contributes_every_field(anchors, text, day, area, sensation, context, mood):
    result = parse(text, anchors)
    assert result["intent"] == "sense" and result["date"] == day
    assert result["regionIds"] == [area] and result["symptom"] == sensation
    assert result["context"] == context and result["moodCue"] == mood
    assert not result["negated"] and not result["metrics"]


@pytest.mark.parametrize("text", [
    "2099-10-05我胃不舒服。", "2025-02-29 开会后焦虑，左肩疼痛8分，睡眠4小时",
    "2026/02/31我很难过，压力3分", "2025年13月10日开会，胃痛", "明天左肩发紧",
    "去年我左肩发紧，今年已经不疼了。", "2026.02.29右腕疼",
    "未来三天左肩可能疼", "下个星期一右膝酸痛",
])
def test_unresolved_dates_do_not_become_today(anchors, text):
    result = parse(text, anchors)
    assert result["intent"] == "question"
    for key in ("regionIds", "negated", "metrics", "moodCue", "symptom", "context", "timeCue", "needsSide"):
        assert not result[key]


@pytest.mark.parametrize("text", [
    "我觉得我肩部紧绷，和焦虑无关。", "我肩部紧绷，和焦虑无明显关系",
    "我肩部紧绷，跟开会没有关系", "肩部紧绷，并非因为紧张",
    "肩部紧绷，我不认为和焦虑有关", "肩部紧绷，与焦虑没有任何关联",
])
def test_irrelevant_alternatives_cannot_supply_a_mood(anchors, text):
    result = parse(text, anchors, hints={"used": True, "emotion": "焦虑", "situation": "开会"})
    assert result["regionIds"] == ["shoulder"] and result["symptom"] == "紧绷"
    assert not result["moodCue"] and not result["context"]


def test_model_cannot_expand_a_cue_into_filtered_material(anchors):
    text = "昨天部门开会时我特别平静，今天朋友开会时胃痛，我今天开会时平静，左肩发紧"
    hints = {
        "used": True, "mode": "sense", "time": "昨天", "emotion": "特别平静",
        "body": "胃痛", "situation": "部门开会时",
    }
    plain = parse(text, anchors)
    assert (plain["timeCue"], plain["moodCue"], plain["context"]) == ("今天", "平静", "开会时")
    assert plain["regionIds"] == ["left_shoulder"] and plain["symptom"] == "发紧"
    assert parse(text, anchors, hints=hints) == plain
    assert parse(text, anchors, hints={**hints, "situation": "朋友开会时"}) == plain


def test_relative_day_and_subject_scope(anchors):
    report = parse("深夜开会，第二天胃痛", anchors)
    assert not report["regionIds"] and not report["symptom"]
    report = parse("今天我心情六分，昨天妈妈胃痛，我左肩发紧", anchors)
    assert report["date"] == "2026-01-01" and report["regionIds"] == ["left_shoulder"]
    assert report["metrics"] == {"mood": 6}
    report = parse("我妈妈昨天压力7分，我今天心情3分", anchors)
    assert report["date"] == "2026-01-01" and report["metrics"] == {"mood": 3}
    report = parse("我妈妈昨天压力7分，我心情3分", anchors)
    assert report["date"] == "2026-01-01" and report["metrics"] == {"mood": 3}


@pytest.mark.parametrize("text", [
    "没有头痛，但心慌", "我没有胃痛，只是有点恶心", "我没有胃痛，但心里很难受",
])
def test_unrelated_symptom_does_not_reaffirm_denied_location(anchors, text):
    result = parse(text, anchors)
    assert result["negated"] and not result["regionIds"]


@pytest.mark.parametrize("text", [
    "今天有点头痛吗？", "看看胃痛的地方", "昨天压力五分", "今天很难过，我没有任何不舒服",
    "静息心率62次/分", "昨晚睡了7小时", "我头痛已经好了", "今天疼痛0分",
    "今天工作时间紧，觉得有点焦虑", "今天心酸，晚饭喝了酸奶", "我以前头疼，今天不疼了。",
    "上个月睡不着，今天精神很好。", "我没有感觉到任何不舒服",
    "心情不舒服，情绪很低落", "我很痛苦，心里难受",
    "如果昨天胃痛，今天压力应该降到几分", "如果昨天很焦虑，今天胃痛",
])
def test_symptom_requires_an_affirmed_literal_personal_phrase(anchors, text):
    assert not parse(text, anchors)["symptom"]
