"""在同一份本地档案中检索原始叙述。调用方负责隔离档案并传入归档日。

只按词面、少量同义词和部位标签找线索。分数只在本次检索中可比较，
不表示概率、诊断或因果。否定只识别邻近短语，反讽、引述、复杂转折和
多部位叙事需回看原文。日期以记录字段为准，不从“昨天”等字样推断。
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from math import fsum, log1p


# Keep the wording that actually occurred in the event for display.
_WORDS = {
    "开会": "开会 会议 例会 周会 晨会 组会 视频会 散会 两场会 一场会 开了会",
    "汇报": "汇报 述职 作报告 做报告",
    "赶稿": "赶稿 赶工 赶进度 赶截止日期",
    "加班": "加班 工作到深夜",
    "电脑前": "电脑前 用电脑 看电脑 对着电脑",
    "久坐": "久坐 坐太久 坐久了 坐了很久",
    "争吵": "争吵 吵架 争执 拌嘴",
    "锻炼": "锻炼 运动 健身",
    "跑步": "跑步 慢跑",
    "散步": "散步 遛弯",
    "咖啡": "咖啡 喝咖啡 喝了咖啡",
    "熬夜": "熬夜 晚睡",
    "睡眠": "睡眠 睡觉",
    "夜醒": "夜醒 夜里醒来 半夜醒来 夜间醒来 半夜醒 夜里醒",
    "失眠": "失眠 睡不着 难以入睡 入睡困难",
    "没睡好": "没睡好 没有睡好 睡不好 睡得不好",
    "焦虑": "焦虑 焦躁",
    "紧张": "紧张 紧张不安",
    "压力": "压力 压力大",
    "平静": "平静 平和",
    "开心": "开心 高兴 心情好 心情挺好",
    "低落": "低落 心情不好 心情差",
    "疲惫": "疲惫 疲劳 很累 好累",
    "发紧": "发紧 紧绷 绷紧 紧巴巴 绷得紧 紧",
    "疼痛": "疼痛 疼 痛 酸疼 酸痛 刺痛 隐隐作痛",
    "不适": "不舒服 不太舒服 不适 难受",
    "发麻": "发麻 麻木", "僵硬": "僵硬 发僵 僵",
    "心慌": "心慌 心悸", "胸闷": "胸闷 胸口闷",
}
_SYMPTOMS = {"发紧", "疼痛", "不适", "发麻", "僵硬", "心慌", "胸闷"}
_ALIASES = {word: key for key, words in _WORDS.items() for word in words.split()}
_PARTS = {
    "shoulder": "肩 肩膀 肩部 肩头 肩关节", "trapezius": "斜方肌 上斜方肌",
    "scapula": "肩胛骨 肩胛", "deltoid": "三角肌", "rotator_cuff": "肩袖",
    "shoulder_muscles": "肩部肌肉", "neck_muscles": "颈部肌肉",
    "neck": "颈部 脖子 脖颈 颈", "head": "头部 脑袋 头",
    "nape": "后颈 后脖子", "spine_cervical": "颈椎", "spine_lumbar": "腰椎",
    "chest": "胸口 胸部 胸", "back": "背部 后背 脊背 背",
    "waist": "腰 腰部", "lower_back": "腰背 下背", "stomach": "胃 胃部",
    "abdomen": "腹部 肚子 小腹 腹", "upper_abdomen": "上腹部 上腹",
    "knee": "膝盖 膝关节 膝",
    "wrist": "手腕 腕关节", "ankle": "脚踝 踝关节",
}
_BODY = {word: key for key, words in _PARTS.items() for word in words.split()}
_NEAR = (
    {"shoulder", "trapezius", "scapula", "deltoid", "shoulder_muscles", "rotator_cuff"},
    {"neck", "nape", "neck_muscles", "spine_cervical", "trapezius"},
    {"waist", "lower_back", "spine_lumbar"}, {"stomach", "abdomen", "upper_abdomen"},
)
_SIDE = {"左": "left", "右": "right", None: ""}
_Place = tuple[str, str]  # part, side


def _pattern(words: dict[str, str]) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


# Match longer fixed expressions before standalone cues such as 不、紧、头.
# Unmatched contiguous Chinese runs are indexed as character bigrams/trigrams.
_TOKEN = re.compile(
    r"(?P<ignore>紧急|紧接|赶紧|抓紧|要紧|痛苦|手头|开头|回头|钟头|镜头|点头|枕头|头绪|胃口|"
    r"肩负|背包|背负|背景|背后|背诵|背着|背书|"
    r"有没有|会不会|是不是|是否|模拟自述|自述|模拟|记录|以前|之前|最近|后来|当时|"
    r"今天|昨天|明天|那天|过去|现在|这次|上次|时候|什么|为什么|怎么|类似|情况|"
    r"觉得|感觉到?|感到过?|出现过?|明显|任何|一点|有点|特别|自己|还是|已经|想知道|有过|请问|"
    r"也会|发生过?|每次|那么|[我你了吗呢的太再]|很(?!累))"
    rf"|(?P<word>{_pattern(_ALIASES)})"
    rf"|(?P<region>(?:(?P<side>左|右)(?:边|侧)?的?)?(?P<part>{_pattern(_BODY)}))"
    r"|(?P<neg>并没有|没有|并未|并无|未曾|未见|不再有?|不是|不算|否认|没|不|无|未)"
    r"|(?P<latin>[A-Za-z][A-Za-z0-9]*)|(?P<break>[^\u3400-\u9fff])"
)


def _region(value: str) -> _Place:
    key = value.strip().lower()
    if key.startswith(("left_", "right_")):
        side, key = key.split("_", 1)
        return key, side
    if key.endswith(("_l", "_r")):
        return key[:-2], "left" if key.endswith("_l") else "right"
    return key, ""


def _affinity(target: _Place, place: _Place) -> int:
    a, side_a = target
    b, side_b = place
    if side_a and side_b and side_a != side_b:
        return 0
    if a == b:
        return 3 if side_a == side_b else 2
    return int(any(a in group and b in group for group in _NEAR))


def _label(place: _Place) -> str:
    part, side = place
    if part not in _PARTS:
        return f"{side}_{part}" if side else part
    return {"left": "左", "right": "右", "": ""}[side] + _PARTS[part].split()[0]


@dataclass
class _Doc:
    text: str
    counts: Counter[str]
    evidence: dict[str, tuple[int, int]]
    places: list[_Place]


def _parse(value: str, focus: list[_Place]) -> _Doc:
    text = unicodedata.normalize("NFKC", value) + "。"
    doc = _Doc(text, Counter(), {}, [])
    denied = None
    local = None
    pos = 0

    def add(key: str, start: int, end: int) -> None:
        if denied is not None:
            key = "!" + key
            start = denied
        doc.counts[key] += 1
        doc.evidence.setdefault(key, (start, end))

    for token in _TOKEN.finditer(text):
        if token.start() > pos:
            run = text[pos:token.start()]
            for size in (2, 3):
                for i in range(len(run) - size + 1):
                    add(run[i:i + size], pos + i, pos + i + size)
            denied = None
        pos = token.end()
        if token["neg"]:
            denied = token.start()
        elif token["region"]:
            local = (_BODY[token["part"]], _SIDE[token["side"]])
            doc.places.append(local)
        elif token["word"] or token["latin"]:
            key = _ALIASES.get(token[0], token[0].lower())
            if key not in _SYMPTOMS or not local or not focus or any(_affinity(p, local) for p in focus):
                add(key, token.start(), pos)
            denied = None
        elif token["break"] and not token[0].isspace():
            denied = local = None
    return doc


def _matches(doc: _Doc, shared: set[str]) -> list[str]:
    # Present overlapping n-grams once as an actual excerpt, in source order.
    spans = []
    for start, end in sorted(doc.evidence[k] for k in shared):
        if spans and start < spans[-1][1]:
            start, previous_end = spans.pop()
            end = max(previous_end, end)
        spans.append((start, end))
    return [doc.text[start:end] for start, end in spans]


def _day(value: object) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _eligible(event: dict, before: str | None) -> bool:
    if not isinstance(event, dict) or not _day(event.get("date")):
        return False
    if before is None:
        return True
    # A later transcription may refer to an earlier visit.
    stamp = event.get("timestamp", event["date"])
    return (event["date"] <= before and isinstance(stamp, str)
            and _day(stamp[:10]) and stamp[:10] <= before)


def retrieve(query: str, events: list[dict], *, before: str | None = None, limit: int = 5,
             regions: list[str] | None = None) -> list[dict]:
    """返回原记录及 score 和 matches。before 含当天，省略时检索整个传入档案。

    只指定部位时按标签或文中部位检索。另有关键词时还需词面命中。
    给出部位时排除异侧、无关或部位未知的记录。缺少词条不等于否定。
    """
    if limit <= 0 or not isinstance(query, str) or (before is not None and not _day(before)):
        return []
    request = _parse(query, [])
    focus = [_region(v) for v in regions or [] if isinstance(v, str) and v.strip()] or request.places
    terms = request.counts.keys()
    if not terms and not focus:
        return []
    concepts = {t for t in terms if t.removeprefix("!") in _WORDS}
    denied = {t for t in terms if t.startswith("!")}
    opposites = {t[1:] if t in denied else "!" + t for t in terms} - terms

    # Cut off before tokenization and corpus statistics, including document length.
    candidates = []
    df = Counter()
    total = size = 0
    for event in events:
        if not _eligible(event, before):
            continue
        text = event.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        doc = _parse(text, focus)
        length = doc.counts.total()
        total += length
        size += 1
        shared = terms & doc.counts.keys()
        df.update(shared)
        if terms and not shared:
            continue
        if not denied <= shared or opposites.intersection(doc.counts):
            continue
        # A compound search needs more than just one familiar word.
        if len(shared & concepts) < min(2, len(concepts)):
            continue
        tag = event.get("regionId")
        places = [_region(tag)] if isinstance(tag, str) and tag.strip() else doc.places
        affinity, place = max(((_affinity(a, b), b) for a in focus for b in places),
                              default=(0, None))
        if focus and not affinity:
            continue
        candidates.append((event, doc, length, shared, affinity, place))

    average = total / max(1, size) or 1.0
    idf = {t: log1p((size - n + 0.5) / (n + 0.5)) for t, n in df.items()}
    ranked = []
    for event, doc, length, shared, affinity, place in candidates:
        # BM25 with a binary query and k1=1.2, b=0.75.
        norm = 1.2 * (0.25 + 0.75 * length / average)
        score = fsum(idf[t] * doc.counts[t] * 2.2 / (doc.counts[t] + norm) for t in shared)
        matches = []
        if affinity:
            score += (0.0, 0.35, 0.7, 1.0)[affinity]
            matches.append(("相近部位·" if affinity == 1 else "") + _label(place))
        matches.extend(_matches(doc, shared))
        ranked.append({**event, "score": round(score, 8), "matches": matches[:6]})
    ranked.sort(key=lambda r: (-r["score"], -date.fromisoformat(r["date"]).toordinal(),
                               str(r.get("id", ""))))
    return ranked[:limit]
