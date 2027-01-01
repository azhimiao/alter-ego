"""Deterministic Chinese observations for the local journal and anatomy viewer.

Only a stated location can move the camera. The parser returns literal cues for
review, never an inferred emotion, diagnosis, severity or affected tissue.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterator

from ..ingest.daily import number


def _alternatives(words) -> str:
    return "|".join(map(re.escape, sorted(words, key=lambda w: (-len(w), w))))


# Additional colloquialisms for the catalog. A word cannot create an anchor.
# Single characters are opt-in to avoid matching 心情、开心、手机、手表 etc.
_WORDS = {
    "head": "头部 头顶 后脑勺 后脑 脑袋 脑壳 头",
    "brain": "大脑 脑部 脑子 脑",
    "prefrontal": "前额叶 前额皮质 前额区 前额叶皮层",
    "face": "脸部 脸 面部", "cheek": "脸颊 面颊 腮帮子",
    "forehead": "额头 前额 脑门", "temple": "太阳穴",
    "eye": "眼睛 眼部 眼", "ear": "耳朵 耳部 耳",
    "teeth": "牙齿 牙", "nose": "鼻子 鼻部 鼻", "jaw": "下巴 下颌",
    "tongue": "舌头 舌", "larynx": "喉", "pharynx": "咽", "diaphragm": "膈",
    "throat": "喉咙 嗓子 咽喉", "neck": "颈部 脖子 脖颈 颈",
    "nape": "后颈 后脖子 后脖颈 脖子后面",
    "shoulder": "肩膀 肩头 肩部 肩关节 肩",
    "trapezius": "斜方肌 上斜方肌", "scapula": "肩胛 肩胛骨",
    "arm": "手臂 胳膊 臂部", "upper_arm": "上臂 大臂", "forearm": "前臂 小臂",
    "elbow": "肘关节 肘部 胳膊肘 手肘 肘",
    "wrist": "腕关节 手腕 腕部 腕", "finger": "手指 指尖 手指头 拇指 食指 中指 无名指 小指",
    "hand": "手掌 手心 手背 手部 手",
    "chest": "胸口 心口 前胸 胸部 胸腔 胸",
    "heart": "心脏 心跳 心脏部位", "lung": "肺部 肺",
    "breathing": "呼吸 呼吸系统 喘不上气 喘不过气 透不过气 气短 气喘",
    "back": "背部 后背 脊背 背", "upper_back": "上背部 上背",
    "lower_back": "下背部 下背 腰背 腰背部", "waist": "腰部 腰间 腰",
    "abdomen": "肚子 肚皮 腹部 肚 腹", "upper_abdomen": "上腹部 上腹",
    "lower_abdomen": "下腹部 下腹 小肚子 小腹",
    "stomach": "胃部 胃里 胃", "kidney": "肾脏 肾", "liver": "肝脏 肝部 肝",
    "pancreas": "胰腺 胰", "gallbladder": "胆囊", "spleen": "脾脏 脾",
    "glute": "屁股 臀部 臀", "hip": "髋关节 髋部 胯部 髋 胯",
    "leg": "腿部 腿", "thigh": "大腿", "calf": "小腿 腿肚子 小腿肚",
    "knee": "膝盖 膝关节 膝部 膝", "ankle": "脚踝 踝关节 脚脖子 踝",
    "shin": "胫前区 小腿前侧", "foot": "脚底 脚背 脚掌 足部 脚 足", "toe": "脚趾 脚指头",
    "heel": "后脚跟 脚后跟 足跟 脚跟",
    "skin": "皮肤 体表 表皮", "fat": "脂肪 皮下脂肪 脂肪层",
    "whole_body": "全身 全身上下 浑身 整个身体",
}
_IGNORE = re.compile(
    r"心情|心率|心里|心态|心理|开心|担心|伤心|恶心|放心|手环|手表|手机|手术|手动|"
    r"手头|右手边|左手边|背包|背负|背诵|背景|背后|背着|肩负|头绪|开头|回头|"
    r"镜头|枕头|(?<![有一])点头(?![痛疼晕])|过头|钟头|电脑|脑海|脑力|脚步|脚本|脂肪肝|体脂率|"
    r"胃口|反胃|肝火|肝肠寸断|心肝|头等|手段|手工|手写|手边|石头|"
    r"低头|抬头|转头|抬手|举手|弯腰|(?<=以|饭|会|午|然|之)后(?=脖子|脑袋)|"
    r"骨头|手足无措|不足|满足|足够|十足|充足|足以|足足|足球|脾气|胰岛素|吞咽|哽咽|咽下|"
    r"整体感觉|整体来看|身体状况|身体状态|身体感觉|身体信号|身体数据"
)
_SIDE = re.compile(
    r"(?P<side>左\s*[/、和与及]?\s*右|右\s*[/、和与及]?\s*左|双|两|俩|左|右)"
    r"(?:两侧|两边|半边|边|侧|边儿|只|个|条)?(?:的)?\s*$"
)
_AFTER = re.compile(
    r"(?:(?:疼痛|疼|痛|酸|发紧|发麻)(?:的是|在|的位置是)|的)?"
    r"(?:(左|右|两|双)(?:边|侧|半边)|偏(左|右))"
)
_ELLIPSIS = re.compile(r"(?:应该是|还是|是|在|只有|就)?(左|右|两)(?:边|侧)")
_PLURAL = {"lungs": "lung", "kidneys": "kidney", "eyes": "eye", "adrenals": "adrenal"}
_JOINTS = {"shoulder", "elbow", "wrist", "hip", "knee", "ankle"}
_BONES = {"hand", "foot", "forearm"}
_BOUNDARY = re.compile(
    r"[,;。!?\n]+|不过(?!气)|但是|可是|而是|但|却|只是|其实|(?:说|搞|记)错了?|不对(?!劲)|更正为?|改成"
)
_REVISE = re.compile(r"(?:说|搞|记)错|更正|改成|不对(?!劲)")
_DENY = re.compile(
    r"(?:并非|并无|(?<!是)不是|(?<!有)没有|没|不再|不怎么|不存在|未见|否认|排除|(?<!会)不会|无|不|"
    r"(?:别|不要|不用)(?:看|标记?|定位|高亮)|(?:没|不)(?:发紧|疼|痛|酸|麻)的是)"
    r"(?:(?:出现|感到|感受到?|感觉到?|觉得|我的?|自己|任何|明显的?|什么|很|那么|太|再|怎么|一点|特别|的|\s)){0,5}$"
)
_POST_DENY = re.compile(
    r"\s*(?:也|都|已经|现在|这几天|最近|今天|昨晚|昨天|其实|目前|完全|一点|并|还|一直|根本|感觉|这里|那边)*"
    r"(?:没事|没问题|正常|很好|好了|没(?:有)?(?:问题|异常|感觉|症状|不适)?$|不(?:是|在)这里|"
    r"(?:没(?:有)?|不(?:再|是)?|无|未)(?:什么|明显|任何|感觉到?|觉得|很|那么|太|怎么|再|一点|特别|的|\s)*"
    r"(?:不适|不舒服|问题|异常|疼|痛|酸|发?紧|发?麻|肿|胀|痒|闷|僵|晕|难受))"
)
_LINK = re.compile(r"\s*(?:和|跟|与|、|或|及|以及|还有|也)\s*")
_RESOLVED = re.compile(
    r"(?:的症状|的感觉|感)?(?:现在|目前|早就|早已|已经|完全|都|也|已|并)*"
    r"(?:不存在|消失|没(?:有)?了|没(?:有)?再(?:发生|出现|发作)|已经好了|好了|不再出现)"
)
_NON_PHYSICAL = re.compile(
    r"痛快|痛苦|痛心|(?<![手脚掌])心[痛酸疼]|辛酸|酸奶|酸菜|柠檬酸|氨基酸|任务紧|时间紧|时间很紧|"
    r"日程紧|排得紧|手头紧|资金紧|紧迫|麻烦|烦闷|郁闷|苦闷|麻辣|麻雀|芝麻|"
    r"(?:心里|心理|心情|情绪|内心)(?:特别|有点|挺|很|好|非常)?(?:不太舒服|不舒服|难受|痛|发紧|酸|不适)|"
    r"痛点|痒点|疼爱|[心很]疼(?=父母|家人|孩子|朋友|妈妈|爸爸|他|她)"
)
_SYMPTOM = re.compile(
    r"喘不过气|喘不上气|呼吸困难|呼吸急促|呼吸不畅|气喘|透不过气|隐隐作痛|一阵阵疼|抽筋|不对劲|"
    r"不太舒服|不舒服|不适|难受|无力|没力气|乏力|很累|疲惫|疲劳|睡不着|没睡好|失眠|"
    r"灼热|发凉|发热|发冷|冒汗|出汗|心跳加快|耳鸣|发抖|脱皮|发红|起疹子?|长痘|干燥|刺痒|"
    r"恶心|想吐|反酸|心慌|心悸|气短|紧绷绷?|紧巴巴|发紧|绷紧|僵硬|僵直|发僵|紧张感|"
    r"麻木|发麻|发胀|发酸|发硬|发痒|瘙痒|干痒|红肿|肿胀|胀气|压迫感|压着|闷得慌|发闷|"
    r"眩晕|发晕|昏沉|疼痛|痛感|酸疼|酸痛|酸胀|[刺绞隐钝剧胀闷灼跳抽压]痛|"
    r"疼|痛(?!苦)|痒|麻(?!烦)|酸|胀|肿|僵|晕|(?<![抓赶要])紧(?!张|急|接|跟|要)|(?<![烦郁闷])闷(?!闷不乐)"
)
_GENERAL = {"很累", "疲惫", "疲劳", "睡不着", "没睡好", "失眠"}
# Only a local predicate may correct a denied location. In 没有头痛，但心慌
# the second symptom does not re-affirm the head.
_LOCAL_SIGN = re.compile(r"[痛疼酸紧绷麻胀痒肿僵]|抽筋|发硬|发凉|干燥")
_PHYSICAL = re.compile(
    r"(?:肌肉|肌|肌群|肩膀?|肩颈|脖子|颈部|神经|手臂|全身|身体|腰背)(?:很|太|挺|有点|一直)?$"
)
_NON_MOOD = re.compile(r"(?:时间|日程|工作安排|关系|经费|资金|气氛|局势|资源)(?:很|太|有点|一直|比较)?$")
_MOOD = re.compile(
    r"心情(?:很|挺|有点|不太|还)?(?:好|差|不好|不错|一般|糟糕)|闷闷不乐|平静|放松|安心|不开心|开心|高兴|快乐|"
    r"愉快|兴奋|轻松|踏实|焦虑|烦躁|烦闷|生气|害怕|紧张(?!感)|担心|恐惧|难过|"
    r"伤心|悲伤|低落|沮丧|失落|委屈|愤怒|不安|烦恼|压抑|孤独|担忧|生怕|(?<=我)怕|压力(?:很大|好大|山大|大)"
)
_CONTEXT = re.compile(
    r"(?:开[完了]?会|会议|例会|组会|周会|晨会|视频会|散会|两场会|汇报|演讲|答辩|面试|考试|"
    r"(?:和|与|跟)(?:领导|老板|老师|同事|家人|朋友|伴侣)(?:谈完话?|沟通完|谈过话|谈话|聊天)|"
    r"加班|赶稿|赶工|工作|上班|下班|通勤|久坐|坐久了|久站|低头|看手机|刷手机|看电脑|电脑前|"
    r"伏案|站起来|弯腰|抬手|转头|走路|爬楼|跑步|打球|散步|练瑜伽|"
    r"运动|锻炼|健身|训练|跳舞|开车|吵架|争吵|争执|聚餐|吃完?饭|喝咖啡|熬夜|躺下|"
    r"(?<!想)睡觉|入睡|睡醒|起床)(?:的时候|之后|之前|以后|以前|时(?!间)|后|前|中|完)?|饭后|饭前|睡前"
)


@dataclass(frozen=True)
class _Mention:
    start: int
    end: int
    base: str
    side: str
    word: str


def _side(raw: str) -> str:
    return {"左": "left", "右": "right", "": ""}.get(raw, "both")


class _Catalog:
    """Keep the patient's left/right independent of the current camera view."""

    def __init__(self, anchors: dict, sex: str):
        self.ids = set()
        self.parts = defaultdict(dict)
        names = {}
        for key, item in anchors.items():
            if not isinstance(item, dict) or (sex in item and item[sex] is None):
                continue
            self.ids.add(key)
            base = re.sub(r"^(?:left|right)_|_[lr]$", "", key)
            side = "left" if key.startswith("left_") or key.endswith("_l") else (
                "right" if key.startswith("right_") or key.endswith("_r") else ""
            )
            base = _PLURAL.get(base, base)
            if key == base or key.startswith(("left_", "right_")):
                self.parts[base][side] = key
            else:
                self.parts[base].setdefault(side, key)
            for alias in [item.get("label"), *(item.get("aliases") or [])]:
                if not isinstance(alias, str):
                    continue
                name = re.sub(r"^(?:左|右|双|两)(?:边|侧)?", "", alias.strip())
                # Accept labels such as 第一颈神经（C1）、第1颈神经、C1神经 and CN X.
                name = re.sub(r"[（(][^()（）]*[）)]$", "", name).lower()
                if len(name) >= 2 and re.fullmatch(r"[\u3400-\u9fff0-9ctv]+|cn [ivx]+", name):
                    names.setdefault(name, base)
                    if name.endswith("神经干"):
                        names.setdefault(name[:-1], base)
        for base, words in _WORDS.items():
            if base in self.parts:
                names.update(dict.fromkeys(words.split(), base))
        self.names = names
        self.pattern = re.compile(_alternatives(names) or r"(?!)", re.I | re.ASCII)

    def mentions(self, clause: str) -> list[_Mention]:
        # Mask words of the same shape, preserving offsets into the original.
        masked = _IGNORE.sub(lambda m: " " * len(m[0]), clause)
        result = []
        for match in self.pattern.finditer(masked):
            word = match[0]
            base = self.names[word.lower()]
            start, end = match.span()
            side = ""
            if before := _SIDE.search(clause[max(0, start - 10):start]):
                side, start = _side(before["side"]), start - len(before[0])
            elif after := _AFTER.match(clause, end):
                if not self.pattern.match(masked, after.end()):
                    side, end = _side(after[1] or after[2]), after.end()
            if result and side and result[-1].base == base and result[-1].side:
                prev = result[-1]
                if clause[prev.end:start].strip() in ("或", "还是", "或者") and prev.side != side:
                    start, side = result.pop().start, ""
            if result and not side:
                prev = result[-1]
                gap = clause[prev.end:start]
                nested = prev.side and gap in ("的", "上的", "里的") and prev.side in self.parts[base]
                if nested or (prev.base == "shoulder" and base == "trapezius" and gap in ("", "的", "上的", "后面")):
                    side, start = prev.side, result.pop().start
                elif prev.base == "shoulder" and base == "neck" and not gap:
                    side = prev.side
            elif result and base == "neck" and result[-1].base == "shoulder":
                prev = result[-1]
                if prev.end == match.start() and not prev.side:
                    result[-1] = _Mention(prev.start, prev.end, prev.base, side, prev.word)
            if word == "脸" and side and "cheek" in self.parts:
                base = "cheek"
            result.append(_Mention(start, end, base, side, word))
        return result

    def resolve(self, part: _Mention, *, explore: bool = False) -> tuple[list[str], bool]:
        family = self.parts[part.base]
        paired = "left" in family or "right" in family
        if paired and part.side:
            ids = []
            for side in ("left", "right") if part.side == "both" else (part.side,):
                precise = f"{part.base}_{side[0]}"
                joint = part.base in _JOINTS and "关节" in part.word
                bone = part.base in _BONES and part.word.endswith("骨")
                if (joint or bone) and precise in self.ids:
                    ids.append(precise)
                elif side in family:
                    ids.append(family[side])
            # A bilateral report must not appear as unilateral.
            if part.side != "both" or len(ids) == 2:
                return ids, False
        if explore and "" not in family and "left" in family and "right" in family:
            # For an anatomy tour, show both when no neutral mesh exists.
            return [family["left"], family["right"]], False
        return ([family[""]] if "" in family else []), paired and not part.side


def _locations(parts: list[_Mention], clause: str) -> Iterator[tuple[_Mention, bool]]:
    """Scope a shared predicate to an enumeration, but stop at new predicates."""
    i = 0
    while i < len(parts):
        j = i + 1
        negative_prefix = bool(_DENY.search(clause[:parts[i].start]))
        while j < len(parts):
            gap = clause[parts[j - 1].end:parts[j].start]
            if negative_prefix:
                gap = _SYMPTOM.sub("", gap)
            compound = not gap and parts[j - 1].base == "shoulder" and parts[j].base == "neck"
            if not compound and not _LINK.fullmatch(gap):
                break
            j += 1
        after = clause[parts[j - 1].end:parts[j].start if j < len(parts) else None]
        denied = negative_prefix or bool(_POST_DENY.match(after))
        if (sign := _SYMPTOM.search(after)) and _RESOLVED.match(after, sign.end()):
            denied = True
        for part in parts[i:j]:
            yield part, denied
        i = j


def _literal(pattern: re.Pattern, text: str, *, mood: bool = False) -> str:
    if pattern is _SYMPTOM:
        text = _NON_PHYSICAL.sub(lambda m: " " * len(m[0]), text)
    for match in pattern.finditer(text):
        prefix = text[:match.start()]
        if _DENY.search(prefix) or _RESOLVED.match(text, match.end()):
            continue
        if mood and match[0] in ("紧张", "放松") and (_PHYSICAL.search(prefix) or _NON_MOOD.search(prefix)):
            continue
        return match[0]
    if pattern is _SYMPTOM and any(_PHYSICAL.search(text[:m.start()]) for m in re.finditer("紧张", text)):
        return "紧张"
    return ""


# Match only a named quantity with a compatible unit. Reject ranges, partial
# numbers and qualifiers that change a stated amount into a bound or a goal.
_DIGITS = dict(zip("零一二三四五六七八九〇两", [*range(10), 0, 2]))
_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
_CNUM = "".join(_DIGITS)
_NUM = rf"(?:[0-9]{{1,7}}(?:\.[0-9]{{1,4}})?|[{_CNUM}十百千万]{{1,12}}(?:点[{_CNUM}]{{1,3}})?)"
_SEP = r"\s*(?:大约|大概|差不多|约|只有|一共|总共)?(?:有|为|是|给|打|[:=])?\s*"
_END = (
    rf"(?!\s*(?:[0-9{_CNUM}十百千万点次步分时秒天周日月个钟年级度成会阵晚夜下%/~–—-]"
    r"|\.\d|、\d|小时|星期|到|至|以上|以下|多|左右|上下|[a-z]))"
)
_SCORE = re.compile(
    rf"(?P<label>疼痛|痛感|疼|痛|压力|心情|情绪)(?:强度|程度|水平|指数|感)?"
    rf"(?:自评(?:分数|分)?|评分|打分|分数|分值|值)?{_SEP}(?P<n>{_NUM})"
    rf"\s*(?:分)?(?:\s*/\s*10分?)?{_END}", re.I
)
_SLEEP = re.compile(
    rf"睡(?:眠(?:总?时长|时间)?|着了?|了)?{_SEP}"
    rf"(?:(?P<n>{_NUM})\s*个?\s*(?P<half>半)?(?:小时|钟头|h(?:ours?)?)"
    rf"(?:\s*(?:(?P<tail>半)|(?P<m>{_NUM})\s*(?:分钟?|m(?:in)?)))?"
    rf"|(?P<short>{_NUM})\s*(?:分钟|min)|(?P<half_only>半个?小时)){_END}", re.I
)
_OBS = re.compile(
    rf"(?P<label>静息心率|平均心率|心率变异性?|心率|心跳|呼吸频率|呼吸率|呼吸|"
    rf"步数|走了|步行了?|(?<![a-z])(?:rmssd|sdnn|hrv|hr)(?![a-z]))"
    rf"(?:\s*\(\s*(?P<kind>rmssd|sdnn)\s*\))?"
    rf"{_SEP}(?:每分钟)?\s*(?P<n>{_NUM})\s*(?P<unit>ms|毫秒|bpm|次/分钟?|次每分钟|"
    rf"下/分钟?|/min|次|下|万步|步)?{_END}", re.I
)
_UNOBSERVED = re.compile(
    r"不曾|不是|并非|没有|别记|不记录|不要记录|预计|计划|希望|目标|争取|假如|如果|假设|"
    r"要是|比如|例如|据说|应该|可能|准备|明天|明晚|后天|想(?:要)?睡|需要|不到|不足|至少|超过|"
    r"上限|下限|最高|最低|平均每|每晚|每次|午睡|小睡|补觉|打盹|深睡|浅睡|快动眼"
)


def _value(s: str) -> float | None:
    if s[0].isascii():
        return float(s)
    integer, _, fraction = s.partition("点")
    total, digit, limit = 0, None, 100_000
    for char in integer:
        if char in _DIGITS:
            if digit:  # 五六 is a range, not a numeral.
                return None
            digit = _DIGITS[char]
        else:
            unit = _UNITS[char]
            if unit >= limit or (digit is None and not (unit == 10 and not total)):
                return None
            total += (digit or 1) * unit
            digit, limit = None, unit
    if digit and limit in (100, 1000, 10000) and not re.search(r"[零〇].$", integer):
        return None  # e.g. 一万二 is colloquially ambiguous
    return float(f"{total + (digit or 0)}.{''.join(str(_DIGITS[c]) for c in fraction)}")


def _hours(m: re.Match) -> float | None:
    if m["half_only"]:
        return 0.5
    if m["short"]:
        minutes = _value(m["short"])
        return minutes / 60 if minutes is not None else None
    hours, minutes = _value(m["n"]), _value(m["m"] or "0")
    if hours is None or minutes is None or minutes >= 60:
        return None
    if sum(bool(m[k]) for k in ("half", "tail", "m")) > 1:
        return None
    if not hours.is_integer() and (minutes or m["half"] or m["tail"]):
        return None
    return hours + minutes / 60 + (0.5 if m["half"] or m["tail"] else 0)


def _measurement(m: re.Match) -> tuple[str, float, str] | None:
    kind = ""
    unit = ""
    if m.re is _SLEEP:
        key, value = "sleep", _hours(m)
    else:
        label, value = m["label"].lower(), _value(m["n"])
        if m.re is _SCORE:
            if label in ("情绪", "心情") and re.search(
                r"(?:负向|负面|负性|消极|低落|不良|糟糕|坏|差)(?:的)?\s*$", m.string[:m.start()]
            ):
                return None  # Never invert an uncalibrated negative-affect scale.
            # 一般、七上八下、十分低落 are words, not scale values.
            if (not m["n"].isascii() or "分" not in m[0] and "/" not in m[0]) and re.match(
                r"(?!压力|心情|情绪|疼痛|痛感|睡|心率|静息心率|呼吸|步数|和|了|吧|啊)[\u3400-\u9fff]",
                m.string[m.end():].strip(),
            ):
                return None
            key = {"压力": "stress", "情绪": "mood", "心情": "mood"}.get(label, "pain")
        else:
            unit = (m["unit"] or "").lower()
            if label in ("步数", "走了", "步行", "步行了"):
                if label != "步数" and not unit.endswith("步"):
                    return None
                if unit == "万步" and value is not None:
                    unit, value = "步", value * 10000
                key = "steps"
            elif label.startswith("呼吸"):
                key = "breathing"
            elif label in ("hrv", "sdnn", "rmssd", "心率变异性", "心率变异"):
                key = "hrv"
                kind = label.upper() if label in ("sdnn", "rmssd") else "unspecified"
            else:
                key = "hr"
                kind = "restingHeartRate" if label == "静息心率" else "heartRate"
            if m["kind"]:
                if key != "hrv" or kind != "unspecified":
                    return None
                kind = m["kind"].upper()
            if label in ("呼吸", "心跳") and not ("/" in unit or "每分钟" in m[0] or unit == "bpm"):
                return None
            if key in ("hr", "breathing") and unit in ("次", "下", "次每分钟", "下/分", "下/分钟"):
                unit = "次/分"
    if value is None or (valid := number(key, value, unit)) is None:
        return None
    return key, valid, kind


def _measurements(text: str) -> Iterator[tuple[str, float, str]]:
    if _UNOBSERVED.search(text):
        return
    for pattern in (_SLEEP, _SCORE, _OBS):
        for m in pattern.finditer(text):
            if _DENY.search(text[:m.start()]):
                continue
            if measurement := _measurement(m):
                yield measurement


def _unique(values: list[tuple[str, float, str]]) -> dict:
    grouped = defaultdict(set)
    for key, value, kind in values:
        grouped[key].add((value, kind))
    result = {}
    for key, items in grouped.items():
        if len(items) == 1:  # No silent averaging of different sites or scores.
            value, kind = next(iter(items))
            result[key] = value
            if kind:
                result[f"{key}Type"] = kind
    return result


_UNRESOLVED_DAY = (
    r"未来|明天|明晚|后天|明年|明日|下个?(?:月|周|星期|礼拜)|去年|前年|今年|上个?(?:月|周|星期|礼拜)|"
    r"曾经|(?<![会饭班睡])以前|小时候|前阵子|前段时间|前几天|那天|当年|那时候|那时|那段时间|"
    r"\d{4}年(?:\d{1,2}月)?|(?:\d+|[一二三四五六七八九十两]+)(?:年前|个月前|天后|周后)"
)
_NEXT_DAY = {"次日", "翌日", "第二天", "隔天"}
_DAY = re.compile(
    r"(?<!\d)(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)|(?:\d{4}年)?\d{1,2}月\d{1,2}[日号])"
    r"(?:晚上?|夜里)?|(?:大前天|前天|昨天|昨日|今天|今日)(?:晚上?|夜里|早上|上午|下午)?|"
    r"前晚|前夜|昨晚|昨夜|昨早|今早|今晨|今晚|今夜|上个?(?:周|星期|礼拜)[一二三四五六日天]|"
    r"最近|这几天|目前|此刻|现在|刚刚|刚才|"
    r"(?<![\d.零一二三四五六七八九十两])(?:\d{1,3}|[一二三四五六七八九十两]{1,3})[天周]前|"
    rf"{_alternatives(_NEXT_DAY)}|{_UNRESOLVED_DAY}"
)
_TIME = re.compile(
    r"深夜|半夜|夜里|夜间|凌晨|清晨|早晨|早上|上午|中午|下午|傍晚|晚上|白天|"
    r"睡前|睡醒后?|起床后?|饭后|刚刚|刚才|现在|最近|这几天|每晚|每天|"
    r"(?:持续|已经|近|这|过去)[一二三四五六七八九十两\d]+(?:天|周|个月|小时|分钟)"
)
_SPEAKER = re.compile(
    r"(?P<other>(?:我的?|咱们?的?)?(?:(?<!其)他|她|朋友|好友|同事|同学|妈妈?|爸爸?|父亲|母亲|"
    r"父母|小孩|孩子|家人|妻子|丈夫|老婆|老公|男友|女友|对象|亲人|亲戚|爱人|儿子|女儿|"
    r"哥哥?|姐姐?|弟弟?|妹妹?|奶奶|爷爷|外婆|外公|患者|病人|别人|他人|有人|某人|网友|同伴|"
    r"老师|医生|护士|同桌|同屋|室友|邻居|男朋友|女朋友|老板|领导|闺蜜|客人|阿姨|叔叔|"
    r"先生|女士|[小老][赵钱孙李周吴郑王冯陈杨何张徐朱林黄刘高马郭罗梁宋谢韩曹许邓胡方沈]))"
    r"|(?P<self>我(?!们)|本人)"
)
_CITATION = re.compile(
    r"案例|病例|举了?(?:一?个)?例子|举例|示例|例句|假想|(?:故事|电影|新闻|小说|文章|资料|论文|教材)(?:中|里)|"
    r"书里|书上|原文|引文|台词|转述|记录别人|听说"
)
_QUOTED = re.compile(r"""[“‘「『"'《][^”’」』"'》]{1,800}[”’」』"'》]""")
_SELF_QUOTE = re.compile(r"(?:我(?:有点|感觉|觉得|自述|记下|写下|想说)|我的感受是|帮我记录|记录一下)\s*:?\s*$")
_COMPANION = re.compile(r"(?:和|与|跟|陪|陪着|同|带着)$")
_OBJECT = re.compile(r"(?:说|讲|告诉|提醒|问|向|请|对|跟|和|与|帮|给|怀疑|担心|认为|觉得|表示)\s*:?\s*$")
_UNRELATED = re.compile(
    r"(?:焦虑|紧张|压力|情绪|心情|平静)(?:和|与|跟|同)(?:我|本人)(?:无关|没关系)|"
    r"(?:和|与|跟|同).{1,18}?(?:无关|(?:无|没有?)(?:什么|太大|任何|直接|明显|啥)?(?:关系|关联|联系)|不相关)|"
    r"(?:不觉得|不认为)(?:和|与|跟).{1,18}?(?:有关系|相关|有关)|(?:并非|不是|并不是)(?:因为|由于|由).{1,20}"
)
_NO_RECORD = re.compile(r"不要记录|别记|不记录|不想记")
_CONDITIONAL = re.compile(r"如果|假如|假设|(?<!主)要是|比如|例如")
# A worry can be present while its object is only anticipated. Remove
# only the projected span, stopping before a new clause or an actual event.
# "害怕时左肩会发紧" instead describes a recurring observation.
_ANTICIPATED = re.compile(
    r"(?P<worry>担心|担忧|害怕|生怕|(?<![哪可害生])怕)"
    r"(?=(?:我|自己|的|又|再|还|也|还是|到了?|等到){0,5}"
    r"(?:今晚|今天晚上|今夜|晚上|夜里|明[晚早天]|以后|下次|将来|接下来|过会儿|万一|可能|"
    r"会(?!议|场|面)|[左右]?(?:肩膀?|胃|头|肚子|膝盖?|腰|心率|心跳|血压)(?:又|还|也)?会|"
    r"睡不着|睡不好|失眠))"
    r"(?:(?!但是|可是|然而|实际|结果|后来|现在|此刻|已经|刚刚|刚才|所以|导致|却|但|而我)"
    r"[^，。！？；,;!?\n])+"
)
_HYPOTHETICAL = re.compile(
    r"应该(?!是[左右])|计划|打算|目标|"
    r"希望(?!你|看|查看)|准备睡|" + _ANTICIPATED.pattern
)
_QUESTION = re.compile(
    r"为什么|(?<![没不])怎么|(?<![没有])什么(?!都没)|是否|是不是|有没有|能不能|会不会|多久|多少|如何|有关吗|"
    r"正常吗|要不要|意味着|想知道|啥原因|请问|为何|该不该|想问|问一下|查一下记录"
)
_EXPLORE = re.compile(
    r"看看|看一下|看一看|看下|想看|帮我看|给我看|(?:^|请|帮我|给我)显示|展示|定位|放大|拉近|聚焦|高亮|切换|"
    r"切到|转到|回到(?!家|公司|学校|办公室)|转向|旋转|放到|打开(?!电脑|手机|电视)|"
    r"观察(?!到|了)|查看|探索|在哪里|在哪儿?|在哪边|^看(?!电脑|手机|书|电视|屏幕|电影)"
)
_RECORD = re.compile(r"记录|记下|记个|记一|自述|打卡|今天|昨天|昨晚|感到|觉得|感觉|睡了|失眠")


def _day_value(cue: str, today: date, previous: date | None = None) -> date | None:
    if not cue:
        return today
    if cue in _NEXT_DAY:
        return previous + timedelta(days=1) if previous and previous < today else None
    if re.fullmatch(_UNRESOLVED_DAY, cue):
        return None
    if cue.endswith("前"):
        amount = _value(cue[:-2])
        if not amount:
            return None
        days = int(amount) * (7 if cue[-2] == "周" else 1)
        return today - timedelta(days=days) if days < today.toordinal() else None
    if cue[0].isdigit():
        digits = [int(n) for n in re.findall(r"\d+", cue)]
        if len(digits) == 2:
            digits.insert(0, today.year)
        try:
            value = date(*digits)
        except ValueError:
            return None
        return value if value.year >= 1900 and value <= today else None
    if cue.startswith("上"):
        weekday = "一二三四五六日天".index(cue[-1])
        return today - timedelta(days=7 + today.weekday() - min(weekday, 6))
    days = 3 if cue.startswith("大前天") else 2 if cue.startswith("前") else int(cue.startswith("昨"))
    return today - timedelta(days=days)


def _chunks(text: str) -> Iterator[tuple[str, str]]:
    start = 0
    separator = ""
    for split in _BOUNDARY.finditer(text + "。"):
        clause = text[start:split.start()].strip()
        if clause:
            # A new date in the same sentence starts a separate observation.
            offsets = [m.start() for m in _DAY.finditer(clause)]
            left = 0
            for right in [*offsets[1:], len(clause)]:
                yield clause[left:right].strip(), separator
                left, separator = right, ""
            separator = ""
        separator += split[0]
        start = split.end()


def _intent(text: str, has_body: bool, has_observation: bool) -> str:
    if not text or _HYPOTHETICAL.search(text) or _QUESTION.search(text):
        return "question"
    if _EXPLORE.search(text) and not re.search(r"记录一下|帮我记录|记下来?|记上一", text):
        return "explore"
    if "?" in text or re.search(r"吗[。!]*$|呢[。!]*$", text):
        return "question"
    if has_body and not has_observation and not _RECORD.search(text):
        return "explore"
    return "sense"


def _hint(hints: dict, key: str, original: str, cue: str) -> str:
    """A model may expand a verified literal cue, never supply a new fact."""
    candidate = hints.get(key)
    if not (cue and hints.get("used") is True and hints.get("mode", "sense") == "sense"):
        return cue
    if not isinstance(candidate, str) or not (len(cue) < len(candidate) <= 20):
        return cue
    if cue not in candidate or candidate not in original or original.count(cue) > 1 or _BOUNDARY.search(candidate):
        return cue
    if re.search(r"没|无|不|并非|否认|可能|[0-9]|[左右]", candidate):
        return cue
    if key == "emotion" and not re.fullmatch(r"(?:很|挺|非常|有点|特别|真的)" + re.escape(cue), candidate):
        return cue
    if key == "situation" and (_SYMPTOM.search(candidate) or _MOOD.search(candidate) or _SPEAKER.search(candidate)):
        return cue
    return candidate


def _personal_fragments(clause: str, own: bool) -> tuple[list[str], bool]:
    """A change of date alone does not turn a third party into the diarist."""
    if _CITATION.search(clause):
        return [], False
    fragments = []
    start = 0
    for actor in _SPEAKER.finditer(clause):
        myself = bool(actor["self"])
        if myself == own:
            continue
        prefix = clause[start:actor.start()]
        tail = clause[actor.end():]
        if myself and _OBJECT.search(prefix):
            # 我 is an object or quoted speech in 妈妈告诉我、同事说我...
            continue
        if not myself and _COMPANION.search(prefix) and (
            re.match(r"(?:一起|都|聊|通话|打电话|说话|说我|见面|谈完|谈过话|谈话|沟通完)", tail) or _CONTEXT.match(tail)
        ):
            continue
        # A time prefix (今天我妈妈...) belongs to the following subject.
        # A completed self-report (我很担心妈妈...) is retained independently.
        if own and any(pattern.search(prefix) for pattern in (_SYMPTOM, _MOOD, _SLEEP, _SCORE, _OBS)):
            fragments.append(prefix)
        denial = _DENY.search(prefix) if myself else None
        start = actor.start() - (len(denial[0]) if denial else 0)
        own = myself
    if own:
        fragments.append(clause[start:])
    return fragments, own


def _before_relation(match: re.Match) -> str:
    """Preserve an enumeration in 肩膀和脖子都疼和焦虑无关."""
    if match.start() and match[0][0] in "和与跟同":
        for connector in re.finditer(r"[和与跟]", match[0]):
            phrase = match[0][:connector.start()]
            if _SYMPTOM.search(phrase):
                return phrase
    return ""


@dataclass
class _JournalDay:
    """All fields in a returned observation must come from a single bucket."""

    excerpts: list[str] = field(default_factory=list)
    locations: list[tuple[_Mention, bool]] = field(default_factory=list)
    amounts: list[tuple[str, float, str]] = field(default_factory=list)
    symptom: str = ""
    context: str = ""
    mood: str = ""
    time: str = ""
    body_time: str | None = None
    body_order: int | None = None

    @property
    def has_body(self) -> bool:
        return any(not denied for _, denied in self.locations)

    def locate(self, clause: str, separator: str, catalog: _Catalog, adjacent: bool) -> tuple[str, bool]:
        """Mask denied locations before extracting symptoms and measurements."""
        parts = catalog.mentions(clause)
        previous = adjacent and bool(self.locations)
        if previous and _REVISE.search(separator):
            prior, _ = self.locations[-1]
            self.locations[-1] = (prior, True)
            self.symptom = ""
            self.body_time = None
            self.amounts = [item for item in self.amounts if item[0] != "pain"]
        if previous and not parts and (side := _ELLIPSIS.match(clause)):
            prior, denied = self.locations[-1]
            if denied or not prior.side or _POST_DENY.match(clause[side.end():]) or _SYMPTOM.search(clause):
                if not prior.side and not denied:
                    self.locations.pop()
                parts = [_Mention(0, side.end(), prior.base, _side(side[1]), prior.word)]
        affirmed = list(clause)
        has_part = False
        for i, (part, denied) in enumerate(_locations(parts, clause)):
            self.locations.append((part, denied))
            if denied:
                end = parts[i + 1].start if i + 1 < len(parts) else len(clause)
                affirmed[part.start:end] = " " * (end - part.start)
            else:
                has_part = True
        visible = "".join(affirmed)
        if (
            previous and not parts and self.locations[-1][1]
            and (re.search("但|只是|不过|而是", separator) or clause.startswith("是"))
            and _LOCAL_SIGN.search(_literal(_SYMPTOM, visible))
        ):
            # 左肩不痛，只是发紧 corrects the sensation at the same site.
            self.locations[-1] = (self.locations[-1][0], False)
            has_part = True
        return visible, has_part

    def regions(self, catalog: _Catalog, intent: str) -> tuple[list[str], list[str], bool]:
        positive, negative = [], []
        needs_side = False
        for part, denied in self.locations:
            ids, ambiguous = catalog.resolve(part, explore=intent == "explore" and not denied)
            if denied:
                negative.extend(ids)
            else:
                if part.word not in ("身体", "整体") or len(self.locations) == 1:
                    positive.extend(ids)
                needs_side |= ambiguous
        return (
            list(dict.fromkeys(positive)),
            list(dict.fromkeys(key for key in negative if key not in positive)),
            needs_side,
        )


def _collect(
    text: str, now: date, catalog: _Catalog, hints: dict
) -> dict[date, _JournalDay]:
    reports: dict[date, _JournalDay] = defaultdict(_JournalDay)
    day: date | None = now
    cue = ""
    own = True
    previous = None
    for index, (raw, separator) in enumerate(_chunks(text)):
        fragments, own = _personal_fragments(raw, own)
        if not fragments:
            # Somebody else's date cannot backdate a subsequent first-person
            # report. End the local day scope at an explicit change of speaker.
            if day is not None:
                day, cue = now, ""
            previous = None
            continue
        for fragment in fragments:
            clause = _UNRELATED.sub(_before_relation, fragment).strip()
            if not clause:
                continue
            if marker := _DAY.search(clause):
                cue = marker[0]
                day = _day_value(cue, now, day)
            if day is None:
                # Unresolved dates exclude subsequent undated details too.
                previous = None
                continue
            report = reports[day]
            report.excerpts.append(clause)
            visible, has_part = report.locate(clause, separator, catalog, previous is report)
            previous = report if own else None

            # Expand only the literal cue's own retained excerpt. Never search
            # the whole narrative for a longer model-proposed span.
            local_time = cue if marker else _literal(_TIME, clause)
            local_time = _hint(hints, "time", clause, local_time)
            report.time = report.time or local_time or cue
            if has_part and report.body_time is None:
                report.body_time = local_time or cue or report.time
                report.body_order = index
            if not report.context:
                report.context = _hint(hints, "situation", visible, _literal(_CONTEXT, clause))
            if not report.mood:
                report.mood = _hint(hints, "emotion", visible, _literal(_MOOD, clause, mood=True))

            symptom = _literal(_SYMPTOM, visible)
            amounts = list(_measurements(visible))
            if any(key == "pain" and value == 0 for key, value, _ in amounts):
                if re.search("痛|疼", symptom):
                    symptom = ""
            overnight = bool(re.search("晚|夜", cue))
            wake = None
            if overnight and day < now and (
                any(key == "sleep" for key, _, _ in amounts) or symptom in {"失眠", "没睡好", "睡不着"}
            ):
                wake = day + timedelta(days=1)
                waking = reports[wake]
                waking.time = waking.time or cue
                waking.excerpts.append(clause)
                if not has_part and symptom in {"失眠", "没睡好", "睡不着"}:
                    waking.symptom = waking.symptom or symptom
                    symptom = ""
            if not report.symptom or (report.symptom in _GENERAL and symptom and symptom not in _GENERAL):
                report.symptom = symptom
            for item in amounts:
                if item[0] == "sleep" and overnight:
                    if wake:
                        reports[wake].amounts.append(item)
                else:
                    report.amounts.append(item)
            if wake and not has_part:
                # An overnight sleep duration is dated to the wake day. Other
                # cues in its sentence stay on the stated evening.
                day, cue = wake, ""
    return reports


def parse_narrative(
    text: str, anchors: dict, *, today: str, sex: str = "female", hints: dict | None = None
) -> dict:
    """Extract the first personal location's day, then a measurement or cue day.

    Observations are literal language matches. An empty symptom means no
    affirmed phrase was found, not that the user is symptom-free.
    """
    now = date.fromisoformat(today)
    catalog = _Catalog(anchors, sex)
    text = re.sub(r"[^\S\n]+", " ", unicodedata.normalize("NFKC", text)).strip()
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = _QUOTED.sub(
        lambda m: m[0][1:-1] if _SELF_QUOTE.search(text[:m.start()]) else " ", text
    )
    # Strip before day selection so "今天担心今晚会失眠" retains today's
    # emotion without advancing to the feared event or its measurements.
    reports = _collect(_ANTICIPATED.sub(r"\g<worry>", text), now, catalog,
                       hints if isinstance(hints, dict) else {})
    # A day can occur again later in the text. Order by the first affirmative
    # location, not by the first mention of that day's mood or context.
    first_body = min(
        ((r.body_order, d) for d, r in reports.items() if r.has_body and r.body_order is not None),
        default=(None, None),
    )[1]
    selected = (
        first_body
        or next((d for d, r in reports.items() if r.amounts), None)
        or next((d for d, r in reports.items() if r.symptom or r.mood), None)
        or next(iter(reports), now)
    )
    report = reports.get(selected, _JournalDay())
    observed = bool(report.symptom or report.mood or report.amounts or report.locations and not report.has_body)
    retained = ",".join(report.excerpts)
    intent = _intent(retained, bool(report.locations), observed)
    if _NO_RECORD.search(text) or _CONDITIONAL.search(text) or _HYPOTHETICAL.search(retained):
        report, intent = _JournalDay(), "question"
    elif "?" in text and intent != "explore":
        intent = "question"
    positive, negative, needs_side = report.regions(catalog, intent)
    personal = intent == "sense"
    return {
        "regionIds": positive,
        "symptom": report.symptom if personal else "",
        "context": report.context if personal else "",
        "timeCue": report.body_time if report.body_time is not None else report.time,
        "date": selected.isoformat(),
        "moodCue": report.mood if personal else "",
        "negated": negative,
        "metrics": _unique(report.amounts) if personal else {},
        "intent": intent,
        "needsSide": needs_side,
    }
