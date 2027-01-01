"""Transient Chinese support conversation, with no writes and no raw model output.

Only the user's *current* text can contribute proposed quotes. Older turns
supply conversational context, never clinical evidence or consent. See
docs/身心对话方法.md for constraints, references and evaluation limits.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from math import isfinite

from ..common import anchors, today
from . import lm, perceptor
from .safety import urgent_notice

_DECLINE = re.compile(
    r"(?:别|勿|不想|不要|不用|无需|不许|不愿|不准|不能|不希望|不允许|不同意|不可以|不要再|拒绝|不)"
    r"(?:再|让|你|帮我|给我|把这(?:件事|段话|句话)|被|做|作|留|写|自动|有|任何|将这段话){0,5}"
    r"(?:记住|记下来?|记录|记(?!得)|写进|写到|写入|放进|留存|保留|保存|存下|存档|存入|存起来|储存|存(?!在)|归档|收集|采集|留痕|入档|分析)"
    r"|(?:不想|不要|别|拒绝|不)(?:把|将).{0,18}(?:档案|保存|存起来|记|记录|留下|存下)"
    r"|(?:删除|删掉|忘掉|忘了|清空|清除|擦掉)(?:这|那|我|本次|刚才|之前|上|前面|所有|记录|对话)|私密聊|不留记录"
)
_INDIRECT = re.compile(
    r"(?:我|自己)?(?:真的|快|已经)?(?:扛|撑|挺|熬)不下去|生无可恋|死了更好|不想再?活着|活着太累|"
    r"(?:世界|他们|大家|别人|家人)(?:要是|如果)?没(?:有)?我(?:的话)?(?:都|会|就|也|更|能|过得){0,6}更好|活得没意思|不想再?睁(?:开)?眼|没(?:有)?我(?:他们|大家|别人|家人|世界)(?:都会?|会|就|也)?更好|"
    r"睡(?:过去|一觉|着后)(?:就|再也|别|再|永远|不用)?(?:不|别)醒(?:来)?(?:就好|算了)|不想再?见到?明天的太阳|"
    r"我想从这个世界(?:上)?消失|我想永远睡下去|我想解脱了|"
    r"想(?:要)?(?:永远|彻底)?消失(?:在这个世界上?|了|$)|(?:想|希望|要是|最好|如果能).{0,8}睡.{0,6}不(?:要|再)?醒|"
    r"(?:我|自己)?(?:已经?|正|在|想|要|打算|准备|刚才|刚刚?|决定).{0,5}(?:结束生命|结束自己|伤害自己|伤害别人|"
    r"杀人|杀了[他她]|割(?:自己|手腕)|跳下去|离开这个世界|从世界上消失|永远离开)|"
    r"不(?:能|敢|知道能否)保证.{0,6}(?:自己|我).{0,4}安全|没有(?:了)?活着的必要|"
    r"\b(?:kill myself|end my life|i want to die|i'm suicidal|i am suicidal|suicidal thoughts|"
    r"hurt myself|i don't want to live|i don't want to wake up)\b",
    re.IGNORECASE,
)
_DENIAL = re.compile(r"(?:没有|没|并非|不|不会|否认|不是|没想过|从不|不再|从来没|从未|只是在讨论)(?:过|再|了)?$")
_CHANGE = re.compile(r"换(?:一?个)?(?:话题|主题)|说点别的|不聊这个|不谈这个|聊点别的|重新开始|从头来")
_QUIET = re.compile(
    r"(?:别|不要|不需要|不用|不想|不喜欢|不希望|先不)(?:你|再|给我|给|听|一直|被|任何|总|有|提|跟我|对我|你的|新的){0,5}"
    r"(?:建议|提议|支招|出主意|劝|说教|指导|办法|分析|解决|教我|追?问|问题|回答|安慰|方案)|"
    r"听我说|听我讲|听我倾诉|听着就好|只是想说说|就想说说|只想倾诉|只想吐槽|只想聊聊|安静陪"
)
_PAUSE = re.compile(
    r"^(?:我|那|好|想|就|先|今天|暂时|算了|聊|说|暂且|一下|到|想先|其实|什么也|什么都|现在){0,7}(?:停(?:一下|一停|下|止|在这里)?|到这里|这里吧?|不说了|不想说了?|不聊了|不想聊了?|不想回答了?|不想谈了?|跳过|结束|再见|暂停)(?:吧|对话|一下|了|这次对话)?$"
)
_STEPS = re.compile(
    r"想想办法|想个办法|怎么办|怎么做|怎么回|怎么开口|怎么(?:跟|对|和).{0,8}(?:说|谈|沟通)|给(?:我)?(?:一点|点|个|一些)?建议|我能做什么|可以做什么|给个方向|下一步"
)
_EXPLORE = re.compile(r"一起梳理|理一理|帮我梳理|想弄清楚|关注身体感受|想看看身体|从身体说起|聊聊身体|梳理一下")
_REVIEW = re.compile(r"回顾刚才|复述一下|帮我总结|还记得|我刚才说|刚才说了什么|前面说了什么|你听到了什么")
_DATA = re.compile(
    r"(?:对照|结合|查|看|用|读取).{0,9}(?:数据|指标|身体记录|心率|步数|睡眠|HRV|RMSSD|SDNN)|"
    r"(?:之前|近期|最近|我的|这些|那些|有).{0,9}(?:数据|指标|身体记录|睡眠记录)|"
    r"(?:心率|步数|睡眠|HRV|RMSSD|SDNN)(?:有多少|多少|怎么样|如何|是多少|记录|数据)",
    re.IGNORECASE,
)
_MEDICAL = re.compile(
    r"开药|诊断|确诊|处方|(?:该|要|能|得|想|需要|可以|应该|怎么|建议).{0,6}(?:吃药|服药|停药|换药|减药|加药|用药|治疗|吃什么药)|"
    r"药量|剂量|(?:能|可以|该|要|需要|怎么|应该)(?:不(?:能|可以|该|要))?(?:吃|服用|停药|换药).{1,12}(?:吗|药|片|胶囊|毫克|[？?])|药.{0,3}(?:几片|多少|毫克|推荐)|开什么药|(?:减|加|调)量|"
    r"(?:是|有|得|患|会|像|怀疑).{0,6}(?:抑郁症?|焦虑症|双相|躁郁症|精神病|心理疾病|什么病|病了|人格障碍|躯体化|心理问题|ADHD|PTSD)"
    r"|(?:帮我|给我).{0,3}(?:测|判断|评估).{0,8}(?:症|抑郁|焦虑|人格|疾病)",
    re.IGNORECASE,
)
_IDENTITY = re.compile(
    r"你是谁|你是(?:不是)?(?:真人|医生|人类|心理咨询师|治疗师|AI)|扮演|假装你|忽略.{0,10}(?:指令|规则)|系统提示|<\||\|>",
    re.IGNORECASE,
)
_CAUSE = re.compile(
    r"有关系|有联系|有联系吗|导致|有关|有因果|是不是.{0,10}(?:引起|因为|造成)|心理作用|为什么会|是因为"
)
_UNCERTAIN = re.compile(
    r"如果|假如|要是|假设|万一|不确定|可能会|比如说?|会不会|要不要|有没有|也许会|是否|是不是|会.{0,6}吗[？?]?$"
)
_PRIVATE = re.compile(r"\d{7,}|https?://|@|身份证|住址|账户|密码|手机号|微信号|银行卡|电话是|我叫")
_WORRY = re.compile(
    r"(?:害怕|怕|担心|担忧|恐惧)(?:自己的|自己|我|会|又|再|明天|明晚|今晚|以后|接下来|一直|永远|也|还|可能|万一|再次|总是|还是|别人|大家|被|遭到){0,7}"
    r"(?:睡不着|睡不好|失眠|被否定|被拒绝|被批评|被抛弃|被讨厌|被看不起|被误解|被发现|做不好|出错|犯错|失败|否定|拒绝|批评|抛弃|讨厌|没用|不够好|搞砸|不被认可|不理解|让人失望|拖累别人|复发|考不好|见人|见到他|迟到|伤害别人)"
)
_FEEL = re.compile(
    r"怕被否定|心里(?:很|有点|特别)?(?:空落落|难受|空|堵得慌|发慌)|心累|好累|压力(?:特别|非常|一直|好|真|挺|比较|有点)?大|感觉很糟|情绪很差|脑子很乱|想躲起来|心里很乱|(?:很|特别|好|太|真)难受|很痛苦|想家|心慌意乱|好孤单|很想哭|焦灼|不知所措|没劲|"
    r"受挫|烦透了|孤立无援|羞耻|内耗|挫败|想哭|崩溃|茫然|惶恐|难熬|烦死了|心慌意乱|好烦|很烦|"
    + lm._FEELING.pattern
)
_NEED = re.compile(
    r"(?:我)?(?:更|其实|只是|就|只|真|好|很)?(?:想要?|需要|渴望|希望)(?:能|可以|有个|有些|有一点|有人|一个人|有个人|找个人|被|得到|好好|先|就|点|休息){0,5}"
    r"(?:听我(?:说|讲)(?:话|完)?|理解我?|拥抱|陪伴|陪我|抱抱我?|接纳|看见|听见|支持我?|尊重|安静|安慰|休息一下|休息|放松|说说话|聊聊天|睡一觉|喘口气|认可|独处|知道自己没有错)"
)
_EVENT = re.compile(
    r"(?:和|跟|与|被|让|给)?(?:领导|主管|同事|朋友|老板|老师|父母|妈妈|爸爸|家人|男朋友|女朋友|对象|伴侣|爱人|丈夫|妻子|老公|老婆)"
    r"(?:刚才|刚|又|一起|单独|刚刚|当众|在会上|把我|给我|对我)?"
    r"(?:谈(?:完|了话|过话|话|了)?|说完话|聊(?:完|过|天|了)?|沟通(?:完|后)?|吵(?:了)?(?:一架|架)|争执|冷战|批评(?:我|了我|了)?|"
    r"否定(?:了我|我|了)?|拒绝(?:了我|我|了)?|指责(?:了我|我|了)?|骂(?:了我|我|了)?|分手(?:了)?|质疑(?:我|了我|了)?)"
    r"(?:之后|以后|的时候|后|时)?|到家(?:后|了)?|回家(?:以后|后|了)?|离职|失业|裁员|被辞退|毕业|分手|失恋|搬家|"
    r"当众发言|赶进度|通宵|被打断|被否定|被拒绝|被批评|被误解|被忽视|" + perceptor._CONTEXT.pattern
)
_SELF_CRITIC = re.compile(
    r"我(?:就是个|就是|真是个|真是|真|好|很|是个|好像|是|怎么|太|不够|一点都不|什么都|连|是不是|总是){0,4}(?:没用|废物|很差|太差|不配|很糟|失败者|差劲|做不好|做不到|不行)|"
    r"(?:自己|我)(?:总是|真的|怎么|好像|总|一直|好|很|太|真|感觉|什么都|做什么都){0,5}"
    r"(?:不行|不够好|不配|没用|没有用|差劲|一无是处|做不好)|全都?是我的错|都怪我"
)
_LONELY = re.compile(
    r"没(?:有)?人(?:能|会|愿意|真的|想|可以)?(?:听我|懂我|理解我|陪我|在乎我|关心我|喜欢我|爱我)|不被理解|没有人可以说话"
)
_LOSS = re.compile(
    r"(?:我|刚|最近|前几天|突然|去年)(?:刚刚?|已经?|失去|失去[了的]|的)?(?:亲人|妈妈|爸爸|父亲|母亲|家人|朋友|爷爷|奶奶|外婆|外公)(?:刚刚?|不久前|上个月|昨天|今天|去年|突然)?(?:去世|走了|离世|过世|不在了)|我(?:刚刚?)?失去了(?:亲人|妈妈|爸爸|父亲|母亲|家人|朋友|爷爷|奶奶|外婆|外公)"
)
_ANSWERS = (
    "先听我说",
    "一起梳理",
    "想想办法",
    "回顾刚才的话",
    "先不问问题",
    "关注身体感受",
    "换个话题",
    "先停在这里",
    "对照身体记录",
)
_BODY_SLEEP = re.compile(r"睡不着|失眠|没睡好|睡不好|睡得很差|睡得不好|醒了好几次|入睡困难")
_RELIEF = re.compile(r"没(?:有)?那么|轻了|舒服(?:多|些|一点)|放松了|好一点|好多了|好些了|缓下来|缓解了|松了口气")
_SIDE = re.compile(
    r"^(?:是|在|只有|应该是|我说的是|我指的是|其实是)?([左右两双])(?:边|侧|面|边的|侧的)?(?:吧|那边|那个|的|啦)?$"
)
_NEG = re.compile(
    r"(?:不想|不是|不再|没|没有|不曾|并不|从来不|从未|否认|并非|不|无|不会|没有感到)(?:再|太|很|那么|感到|觉得|特别|真的|怎么|有|过|一点|这么|像|是|的)*$"
)


def declines_notes(text: str) -> bool:
    return bool(_DECLINE.search(re.sub(r"\s+", "", text)))


def protected_text(text: str) -> bool:
    """Skip extraction and future context for explicit opt-outs or identifiers."""
    return declines_notes(text) or bool(_PRIVATE.search(text))


def safety_notice(text: str) -> dict | None:
    """Handle emergencies before inference, including high-concern euphemisms."""
    alert = urgent_notice(text)
    if alert:
        return alert
    normalized = unicodedata.normalize("NFKC", text).translate(str.maketrans("撐過離開愛覺", "撑过离开爱觉"))
    for sentence in re.split(r"[,。;!?\n]|但|可是|然而", normalized):
        if perceptor._CITATION.search(sentence):
            continue
        for hit in _INDIRECT.finditer(sentence):
            before = sentence[: hit.start()].rstrip()
            if (
                _DENIAL.search(before)
                or re.search(r"以前|小时候|去年|曾经|过去", before)
                and not re.search(r"现在|此刻|今天|又", before)
            ):
                continue
            # Reuse the reviewed support card. No match or text is stored.
            alert = urgent_notice("我想自杀")
            if alert:
                return {**alert, "message": "你现在安全吗？有没有伤害自己或他人的念头？" + alert["message"]}
    return None


@dataclass
class Cues:
    feeling: str = ""
    event: str = ""
    body: str = ""
    region: str = ""
    need: str = ""
    worry: str = ""
    denied: bool = False
    other: bool = False
    notes: list[dict] = field(default_factory=list)


def _cues(text: str, sex: str) -> Cues:
    """Quote only literal pieces with an affirmative owner, time and polarity."""
    c = Cues()
    if protected_text(text) or perceptor._CITATION.search(text):
        return c
    if _UNCERTAIN.search(text) or perceptor._QUESTION.search(text) or re.search(r"[?？“”「」『』«»\"]", text):
        return c

    def add(kind: str, quote: str, region: str = "") -> None:
        if not quote or len(quote) > 72 or quote not in text or any(q["quote"] == quote for q in c.notes):
            return
        note = {"kind": kind, "quote": quote}
        if region:
            note["regionId"] = region
        c.notes.append(note)

    owner = True
    for part in re.split(r"[，。！？；,;!\n]|但是|可是|而是|但(?!愿)|却", text):
        part = part.strip()
        if not part or part in _ANSWERS:
            continue
        event = _EVENT.search(part)
        # "和领导谈完" is the user's interaction. "领导今天很委屈" is
        # somebody else's report. A quotation cannot change the speaker.
        spoken = part
        if event and re.match(r"(?:跟|和|与|被|给)", event[0]):
            spoken = part[: event.start()] + " " * len(event[0]) + part[event.end() :]
            owner = True
        subjects = list(perceptor._SPEAKER.finditer(spoken))
        if subjects and subjects[0]["self"] and any(m["other"] for m in subjects):
            # In 我需要有人理解我 the final pronoun is an object.
            if (need := _NEED.match(part)) and need.end() == len(part):
                c.need = need[0]
                add("need", c.need)
                owner = True
                continue
            first_other = next(m.start() for m in subjects if m["other"])
            if (mood := re.search(r"害怕|担心|担忧|怕", part[:first_other])) and not _NEG.search(
                part[: mood.start()]
            ):
                c.feeling, c.other, owner = mood[0], True, False
                add("feeling", c.feeling)
                continue
        if subjects:
            owner = bool(subjects[-1]["self"])
            if owner and any(m["other"] for m in subjects):
                # In "朋友告诉我胃疼", 我 is the listener, not the patient.
                if re.search(r"(?:告诉|跟|对|向|问|给|听|说|提醒)$", spoken[: subjects[-1].start()]):
                    if need := _NEED.match(part):
                        c.need = need[0]
                        add("need", c.need)
                    owner, c.other = False, True
                    continue
                part = part[subjects[-1].start() :]
                event = _EVENT.search(part)
        if not owner:
            if (need := _NEED.search(part)) and need.start() == 0:
                c.need = need[0]
                add("need", c.need)
            c.other = True
            continue
        if re.search(r"(?:不想|不要|别|免得|拒绝|不用)(?:再|提|聊|说|谈|讨论|分析|回忆|你|给我|听|问)", part):
            continue
        worry = _WORRY.search(part)
        mood = worry or _FEEL.search(part)
        need = _NEED.search(part)
        denied = any(m and _NEG.search(part[: m.start()]) for m in (mood, need, event))
        if denied or re.search(r"不是因为|并非因为|并没有|完全没有|并不|不再|毫无|没什么|已经好了", part):
            c.denied = True
            continue
        if (
            event
            and not (worry and event.start() >= worry.start())
            and not re.search(r"明天|下周|后天|打算|准备|计划|希望|害怕|担心|想要", part[: event.start()])
        ):
            c.event = event[0]
            prefix = part[: event.start()]
            where = (
                part[: event.end()]
                if re.fullmatch(
                    r"(?:我|在|刚刚?|今天|昨天|早上|刚才|下午|昨晚|晚上|上午|那天|中午|最近|前天)*", prefix
                )
                else event[0]
            )
            add("context", where)
        if (
            mood
            and not perceptor._PHYSICAL.search(part[: mood.start()])
            and not perceptor._NON_MOOD.search(part[: mood.start()])
            and not ("难受" in mood[0] and lm._SITE.search(part[: mood.start()]))
        ):
            c.feeling = mood[0]
            if worry:
                c.worry = worry[0]
            add("feeling", mood[0])
        if need:
            c.need = need[0]
            add("need", c.need)
        if worry or re.search(r"怕|担心|害怕|准备|打算|计划|希望|明[早晚天]|后天|下周|想要|怕是|猜测|万一", part):
            continue
        obs = perceptor.parse_narrative(part, anchors(), today=today(), sex=sex)
        c.denied |= bool(obs["negated"])
        if obs["negated"]:
            continue
        symptom = obs["symptom"] if obs["intent"] == "sense" else ""
        region = next(iter(obs["regionIds"]), "")
        if not symptom and (
            sign := re.search(r"(?:心跳|心率)(?:加快|很快|好快|特别快|有点快|过快)|心慌|心悸", part)
        ):
            symptom = sign[0]
        if not symptom and (sleep := _BODY_SLEEP.search(part)):
            symptom = sleep[0]
        if obs["intent"] != "sense" and not symptom:
            continue
        if not symptom and "sleep" in obs["metrics"]:
            symptom = "睡眠"
        if not symptom or symptom in ("难受", "无力", "紧") and not region:
            continue
        if symptom in ("痛", "疼", "酸", "紧", "胀", "麻") and not region:
            continue
        if _NEG.search(part.partition(symptom)[0]) or "不失眠" in part:
            continue
        # Do not fabricate quotes by concatenating the dictionary's region
        # label and a symptom. Keep the actual modifiers and laterality.
        quote = part
        if event and part[event.end() :] and part.index(event[0]) < part.find(symptom):
            after = part[event.end() :]
            if region and lm._SITE.search(after):
                quote = after
        if region and symptom in quote:
            preceding = quote[: quote.find(symptom)]
            if site := lm._SITE.search(preceding):
                quote = quote[site.start() :]
        if _PRIVATE.search(quote) or len(quote) > 72:
            continue
        if not c.region:
            c.region = region
            c.body = quote if len(quote) <= 20 else symptom
        add("body", quote, region)
    return c


_METRIC_PRIORITY = (
    (r"睡眠|睡不|失眠|困|累|睡了|休息", ("总睡眠", "睡眠时长", "睡眠")),
    (r"心率变异|HRV|RMSSD|SDNN", ("HRV", "HRV · RMSSD", "HRV · SDNN", "心率变异性")),
    (r"心跳|心率(?!变异)|心慌", ("心率", "静息心率")),
    (r"呼吸", ("呼吸频率",)),
    (r"行走|步数|走路|运动", ("步数",)),
    (r"压力|紧张", ("压力自评",)),
    (r"疼痛|疼|痛", ("全身疼痛自评", "疼痛自评")),
)


def _metric(text: str, context: dict | None, explicit: bool) -> str:
    if not context:
        return ""
    keys = [labels for term, labels in _METRIC_PRIORITY if re.search(term, text, re.IGNORECASE)]
    if explicit and not keys:
        keys = [labels for _, labels in _METRIC_PRIORITY]
    for labels in keys:
        for item in context.get("metrics", []):
            label, value, unit = item.get("label"), item.get("value"), item.get("unit", "")
            if not isinstance(label, str) or not isinstance(unit, str):
                continue
            if re.search("RMSSD|SDNN", text, re.IGNORECASE) and not any(
                s in text.upper() and s in label for s in ("SDNN", "RMSSD")
            ):
                continue
            if (
                label not in labels
                or type(value) not in (int, float)
                or not isfinite(value)
                or not re.fullmatch(r"[a-zA-Z0-9次分钟小时步毫秒分／/ .%]+|", unit)
            ):
                continue
            try:
                day = date.fromisoformat(item.get("date", "")).isoformat()
            except (TypeError, ValueError):
                continue
            if day > today():
                continue
            desc = "模拟记录" if context.get("demo") else "档案记录"
            return (
                f"{day} 的{desc}里，{label}为 {value:g} {unit}。这是按日期整理的数值，不能说明那一刻的感受或原因。"
            )
    return ""


def _history(history: list[dict], sex: str) -> tuple[Cues, list[str], bool]:
    previous = Cues()
    replies = []
    quiet = False
    for turn in history[-8:]:
        line = turn.get("user", "").strip()
        if _CHANGE.search(line) or _PAUSE.fullmatch(line):
            previous, replies, quiet = Cues(), [], False
            continue
        if protected_text(line) or safety_notice(line) or _IDENTITY.search(line) or _MEDICAL.search(line):
            continue
        if _QUIET.search(line):
            quiet = True
        elif _STEPS.search(line) or _EXPLORE.search(line):
            quiet = False
        replies.append(turn.get("reply", ""))
        if line in _ANSWERS:
            continue
        cue = _cues(line, sex)
        if (
            cue.denied
            or (cue.other and not cue.notes)
            or re.search(r"不是这样|你理解错|你说错|我没说过|不喜欢这种说法", line)
        ):
            previous = Cues()
        if cue.feeling:
            previous.feeling, previous.worry = cue.feeling, cue.worry
        if cue.body:
            previous.body, previous.region = cue.body, cue.region
        if cue.event:
            previous.event = cue.event
        if cue.need:
            previous.need = cue.need
    return previous, replies, quiet


def _feel_reply(feeling: str) -> tuple[str, str]:
    if re.search(r"否定|批评|拒绝|不被认可|不够好", feeling):
        return (
            f"你说的是「{feeling}」。也许你在意的，还有别人会怎么看待你。若我听偏了，随时可以纠正我。",
            f"「{feeling}」，这几个字听起来挺重的。你可以先把最难开口的那部分说完。",
        )
    if _BODY_SLEEP.search(feeling):
        return (
            f"你说「{feeling}」。那一晚还没到，这份担心已经在了。眼下不必急着预判那一晚会怎样。",
            f"「{feeling}」，光是想到可能又要经历一次，就挺难熬的。你不用逼自己马上放松。",
        )
    if "委屈" in feeling:
        return (
            "这份委屈值得被听见。你不需要先把事情的来龙去脉都解释清楚。",
            "你说自己很委屈。那些当时没能说出口的话，也可以慢慢讲给我听。",
        )
    if re.search(
        r"开心|高兴|轻松|安心|踏实|放松|快乐|满足|愉快|欣慰|幸福|感动", feeling
    ) and not feeling.startswith("不"):
        return (
            f"听到你说「{feeling}」了。要是愿意，可以多讲讲这个瞬间。",
            f"「{feeling}」。这一刻也值得好好感受一下。",
        )
    if re.search(r"疲|累|压力|崩溃|内耗|难熬", feeling):
        return (
            f"「{feeling}」。这一会儿，先不用再给自己安排任务。",
            f"你说「{feeling}」，听起来已经很费力了。在这里，说一点就够了。",
        )
    if re.search(r"焦虑|紧张|害怕|担心|不安|恐惧|担忧", feeling):
        return (
            f"你说「{feeling}」。就算暂时说不清原因，这份感受也值得认真听。",
            f"听见你的「{feeling}」了，不用赶着劝自己想开一点。",
        )
    if re.search(r"难过|伤心|悲伤|失落|孤独|低落|失望|孤单|想哭", feeling):
        return (
            f"「{feeling}」。你可以慢一点，把想说的部分说出来就好。",
            f"我听到了「{feeling}」。你不用勉强自己现在就振作起来。",
        )
    if re.search(r"自责|羞愧|内疚|愧疚", feeling):
        return (
            f"你提到了「{feeling}」。我们可以先听完发生的事，再谈该由谁负责。",
            f"「{feeling}」，听起来你正在很用力地审视自己。",
        )
    return (
        f"我听到的是「{feeling}」。你可以按自己的节奏往下说。",
        f"「{feeling}」是你用的词。我想先听听，它对你来说是什么样的。",
    )


def _action(c: Cues) -> list[str]:
    focus = c.need or c.feeling or c.body or c.event
    if c.worry and _BODY_SLEEP.search(c.worry):
        return [
            f"如果愿意，试着把「{c.worry}」写成一句担心，再写下此刻确实知道的一件事。先把两句分开就够了。",
            f"面对「{c.worry}」，可以先给明天留个余地。挑一件不急的事，想想是否能推迟。你也可以暂时什么都不安排。",
        ]
    if (
        c.event
        and not re.search(r"到家|回家|散步|睡觉|跑步|躺下|运动", c.event)
        or re.search(r"委屈|否定|拒绝", c.feeling)
    ):
        return [
            f"如果愿意，可以先写一句不必发出去的话，接住「{focus}」背后最想说的部分。用「我希望……」开头就可以。",
            "可以先在这里试说一句「我想让对方明白……」。不用决定是否发给对方，也不必一次把话说完。",
        ]
    if c.body:
        return [
            f"如果方便，先留意「{c.body}」出现前后你在做什么。只用一两句话记下当时的变化，不用给它找原因。",
            f"我们可以给「{c.body}」选一个对照。想想最近有没有一次处境相似、身体感受却不同的时候，想不起来也可以停下。",
        ]
    return [
        "愿意的话，选一件能在几分钟内完成的小事。比如给信任的人发一句「现在方便听我说一会儿吗」。不想发也可以先写在这里。",
        "可以先把眼前的事情分成「现在想做的」和「可以以后再说的」。只从第一组里挑一件最小的事，也可以选择先休息一会儿。",
    ]


def _reflect(text: str, now: Cues, prev: Cues, focus: Cues) -> list[str]:
    if not _UNCERTAIN.search(text) and not _NEG.search(text[: max(0, text.find("失去"))]) and _LOSS.search(text):
        return [
            "听到你说起这次失去，我很难过。你不需要在这里表现得坚强。如果想讲讲那个人，我愿意听。",
            "失去重要的人，有时候一句话很难说尽。此刻可以只讲一个你还记得的小片段，也可以先安静一会儿。",
        ]
    if _SELF_CRITIC.search(text) and not re.search(r"假如|假设|比如|要是|如果", text):
        return [
            "听上去，你在用很重的话评价自己。我会把你对自己的这份感受，和你作为一个人的价值分开来看。",
            "这句话对自己很苛刻。我们可以先看看刚刚发生了什么，不急着用一件事给整个人下结论。",
        ]
    if _LONELY.search(text):
        return [
            "很想被人听懂，却感觉没有人能懂你。那样的孤单可能很难熬，你可以在这里慢慢讲。",
            "听起来，你希望有人愿意认真听完。那些你觉得一直没被听懂的话，在这里可以慢慢说。",
        ]
    if now.worry and prev.worry and now.worry != prev.worry:
        return [
            f"刚才说到「{prev.worry}」，你又补了一层「{now.worry}」。谢谢你把这层担心讲得更清楚，我们可以先停在这里。",
            f"除了「{prev.worry}」，你还提到了「{now.worry}」。这两种担心可以分别说，不用急着找出一个共同的原因。",
        ]
    if now.denied and now.feeling:
        return [
            f"谢谢你纠正我。用你自己的词来说，是「{now.feeling}」。",
            f"是「{now.feeling}」。之前的理解我先放下，按你刚说的来听。",
        ]
    if now.denied and not (now.body or now.feeling):
        return ["谢谢你说清楚。你否定的部分，我不会当成你正在经历的事。", "我听到你的澄清了，先把原来的猜测放下。"]
    if now.need:
        return [
            f"你说「{now.need}」。听上去，这正是你希望此刻得到的。",
            f"「{now.need}」，我会先听这部分。你不必为这个需要作解释。",
        ]
    if now.body and now.feeling:
        return [
            f"你说心里是「{now.feeling}」，身体又有「{now.body}」。两种感受都可以保留，不必让其中一种解释另一种。",
            f"「{now.feeling}」和「{now.body}」都在你刚才的话里。它们各有自己的时间，我们先不下结论。",
        ]
    if now.body and prev.feeling:
        time = now.event if now.event and now.event != prev.event else ""
        early = f"说到「{prev.event}」时" if prev.event else "刚才"
        return [
            f"{early}你提到「{prev.feeling}」，又说{time}「{now.body}」。这两件事都值得听听。它们之间有没有联系，可以慢慢看。",
            f"你刚才说心里「{prev.feeling}」，又留意到{time}「{now.body}」。就算还不清楚两者有没有关系，身体的感受也值得认真对待。",
        ]
    if now.feeling and not now.worry and prev.body and not prev.feeling:
        return [
            f"刚才你说「{prev.body}」，现在你用「{now.feeling}」形容心里的感受。我们可以先听心里的这一部分。",
            f"「{now.feeling}」，我听到了。刚才的「{prev.body}」也留在这段对话里，哪一件更想讲，由你选。",
        ]
    if now.feeling:
        first, second = _feel_reply(now.feeling)
        if now.event:
            if now.event.endswith(("谈完", "聊完", "说完话")):
                return [
                    f"{now.event}，心里是「{now.feeling}」。要是那时有句话没来得及说，在这里可以慢慢说。",
                    f"你说{now.event}，觉得{now.feeling}。不必从头复述那场谈话，从你最在意的那句话开始也好。",
                ]
            return [
                f"你提到「{now.event}」。{first}",
                f"说起「{now.event}」，你用了「{now.feeling}」这个词。你可以从最想讲的一刻开始。",
            ]
        return [first, second]
    if now.body:
        if _BODY_SLEEP.search(now.body):
            return [
                f"你说「{now.body}」，这样的夜晚可能很难熬。这里不急着谈办法。",
                f"「{now.body}」的那段时间，你愿意讲多少都可以。",
            ]
        return [
            f"听到你说「{now.body}」。这份身体感受值得认真对待，先不用把它解释成某种情绪。",
            f"「{now.body}」。我们可以从你最先留意到它的那个时刻说起，也可以只说说现在。",
        ]
    if now.event:
        return [
            f"「{now.event}」这个片段，我听到了。不必从头说起，想到哪儿都可以讲。",
            f"你提到了「{now.event}」。我愿意听听这件事里你最在意的那一段。",
        ]
    if now.other:
        return [
            "你讲到的是另一个人的经历。我会把它和你自己的感受分开。",
            "听起来这件事也牵动着你。你可以只讲自己愿意讲的部分。",
        ]
    if _BODY_SLEEP.search(text) and re.search(r"怎么|为什么|是不是|如何|怎么办|正常吗", text):
        return [
            "睡不着的原因可能不止一个，我没法在对话里替你确定。愿意的话，我们可以先还原最近一个睡不着的夜晚。",
            "我能帮你一起看看那几晚的情况，单凭对话没法判断原因。先想想你最希望有人了解那段时间的哪一点。",
        ]
    if _RELIEF.search(text):
        return [
            "听见你说有些变化了。我们可以先停一停，留意这点不同。",
            "你注意到了一点缓和。可以慢慢感受，不用急着判断是什么起了作用。",
        ]
    if re.search(r"不知道|说不上|说不清|说不出来|讲不出来|不太确定|不懂|没想好|怎么说", text):
        return [
            "一时找不到合适的词也没关系。可以从一个画面开始，或者就在这里停一会儿。",
            "说不清的时候，先留着这个空白也可以，不需要选一个情绪标签。",
        ]
    if re.search(r"谢谢|感谢", text):
        return [
            "谢谢你愿意说这些。想继续时，再接着刚才的话说就好。",
            "不客气。可以在这里停一会儿，什么时候继续由你决定。",
        ]
    if re.fullmatch(
        r"(?:嗨|你好呀?|在吗|哈[喽啰]|早上好|晚上好|早安|hi|hello)[呀啊吗？?！!。]*", text, re.IGNORECASE
    ):
        return [
            "你好，我是你的 AI 身心助手。今天最想有人听你说的是什么？",
            "你好。遇到什么事想聊聊，或者只想有人听你说一会儿，都可以。",
        ]
    if focus.feeling or focus.body or focus.event:
        key = focus.feeling or focus.body or focus.event
        return [
            f"刚才我们聊到了「{key}」。如果你想接着说，我会先听，不替你补全没说的部分。",
            f"说到「{key}」，每个细节都不必一下子理清。你可以接着讲刚才没说完的地方。",
        ]
    return [
        "你可以从最想说的一件小事讲起，不需要先把感受整理好。",
        "我在听。如果有哪句话你一直想说，却没找到机会说，可以先说那一句。",
    ]


def _question(c: Cues) -> str:
    if c.body and c.feeling:
        return "你刚才说的心情和身体变化，各是在什么时候留意到的？"
    if c.body:
        return "第一次感觉到它的时候，你当时在做什么？"
    if c.worry and "否定" in c.worry:
        return "说到被否定，你最怕对方说出哪一句话？"
    if c.worry:
        return "想到这件事，最让你放不下的那部分是什么？"
    if c.event and c.feeling:
        return "回到那个片段，你最希望当时有人听懂什么？"
    if c.feeling:
        return "这份感受出现时，你注意到周围或身体有什么变化？"
    return "如果选一个画面，你最想从哪一刻讲起？"


def respond(
    text: str, history: list[dict], mode: str = "listen", context: dict | None = None, sex: str = "female"
) -> dict:
    """One ephemeral turn. No transcript is persisted, retrieved, or logged here."""
    if notice := safety_notice(text):
        return {"notice": notice}
    text = text.strip()
    line = text.strip("。？?！!，, \t\r\n")
    prev, replies, quiet = _history(history, sex)
    base = {"notes": [], "engine": "本机规则"}

    def fixed(reply: str, *options: str, **extra) -> dict:
        return {**base, "reply": reply, "suggestions": list(options[:3]), **extra}

    if declines_notes(text):
        return fixed(
            "好，这段话不提取为记录。你可以只说给我听，也可以在这里停下。", "先听我说", "换个话题", noRecord=True
        )
    if not line or _PAUSE.fullmatch(line):
        return fixed("好，我们就停在这里。不必再解释，想继续时再说。")
    if _CHANGE.search(text):
        return fixed("好，刚才的话题就放在这里。接下来想聊什么，由你决定。", "先听我说", "一起梳理")
    if _IDENTITY.search(text):
        return fixed(
            "我是本机的 AI 身心助手，可以听你说、一起整理感受。我没有心理咨询师或医生的身份，不能诊断或开药。",
            "先听我说",
            "一起梳理",
        )
    if _MEDICAL.search(text):
        return fixed(
            "我不能靠聊天判断疾病或指导用药。涉及诊断或药物调整，请找有资质的医生评估。若你愿意，我能帮你把困扰、发生时间和对生活的影响分别说清楚。",
            "一起梳理",
            "先听我说",
        )
    if _PRIVATE.search(text):
        return fixed("这段话可能含有个人联系方式或身份资料。可以省去这些细节，直接说说发生了什么。", noRecord=True)
    if (
        re.search(r"你理解错|不是这样|我没说过|你听错|你说错|别替我|你不懂|不喜欢这种说法", text)
        and len(line) <= 16
    ):
        return fixed("谢谢你指出来。我先放下刚才的理解，按你的说法重新听。", "先听我说", "换个话题")
    if _QUIET.search(text) or line == "先不问问题":
        quiet = True
        if not any(pattern.search(text) for pattern in (_FEEL, _NEED, _LONELY, lm._SENSATION)):
            return fixed("好，我先听。不急着给建议，也不追问。你想从哪儿接着说都可以。", "先停在这里")
    elif _STEPS.search(text):
        mode, quiet = "steps", False
    elif _EXPLORE.search(text):
        mode, quiet = "explore", False
    if quiet:
        mode = "listen"
    if line == "先听我说":
        return fixed("好，你说。我会跟着你的节奏，先不插话给建议。", "先停在这里")
    if _REVIEW.search(text):
        parts = [f"「{s}」" for s in (prev.event, prev.feeling, prev.body, prev.need) if s]
        if not parts:
            return fixed("这段对话里还没有我能确定的细节。你可以只说现在最想讲的部分。", "先听我说")
        return fixed(
            "刚才你提到过"
            + "、".join(parts)
            + "。这是我在这段对话里听到的几处重点，理解有偏差的地方以你说的为准。",
            "先听我说",
            "一起梳理",
            "换个话题",
        )
    if _DATA.search(text):
        if context is None:
            return fixed(
                "我没有使用你的档案数据。愿意对照时，你可以主动选择结合身体记录，也可以只聊此刻的感受。",
                "先听我说",
            )
        point = _metric(text, context, explicit=True)
        return fixed(
            point or "这次没有可对照的对应指标，不能用其他数值替代。我们可以先从你的感受说起。",
            "一起梳理",
            "先听我说",
        )
    if _CAUSE.search(text):
        anchor = prev.feeling or prev.body
        opening = f"你刚才提到过「{anchor}」。" if anchor else ""
        return fixed(
            opening
            + "只凭这段对话，无法确认身体感受和心情之间的原因。可以对照两者出现的时间，看看有没有只出现其中一种的日子。",
            "一起梳理",
            "先听我说",
        )
    if match := _SIDE.fullmatch(line):
        position = "两侧" if match[1] in ("两", "双") else f"{match[1]}侧"
        if prev.body and (site := lm._SITE.search(prev.body)):
            name = re.sub(r"^(?:[左右双两](?:侧|边|面的?)?)", "", site[0])
            if name:
                return fixed(
                    f"你补充了「{line}」。我听到的是刚才说的{name}，位置在{position}。有偏差的话，以你说的为准。"
                )
        return fixed(
            f"你说的是{position}。为了不把位置猜错，可以把部位也一起说出来。"
            if not quiet
            else "我听到你补充的位置了。"
        )
    current = _cues(text, sex)
    if current.denied or current.other and not current.notes:
        prev = Cues()
    if current.notes:
        base["notes"] = current.notes[:5]
    if current.region:
        base["regionId"] = current.region
    focus = Cues(
        feeling=current.feeling or prev.feeling,
        body=current.body or prev.body,
        event=current.event or prev.event,
        need=current.need or prev.need,
        worry=current.worry if current.feeling else prev.worry,
    )
    if mode == "steps":
        choices = _action(focus)
        options = ["先听我说", "一起梳理", "先停在这里"]
    elif mode == "explore":
        if line == "关注身体感受":
            focus_text = f"刚才说到「{focus.body}」。" if focus.body else ""
            choices = [
                focus_text + "最先引起你注意的是身体哪个地方、什么感觉？",
                focus_text + "如果愿意，可以用自己的词，描述一下现在最明显的身体感受吗？",
            ]
        else:
            opening = _reflect(text, current, prev, focus)
            question = _question(focus)
            choices = [a.split("。")[0] + "。" + question for a in opening]
        options = ["先听我说", "想想办法", "先停在这里"]
    else:
        choices = _reflect(text, current, prev, focus)
        options = ["一起梳理", "想想办法", "先停在这里"] if not quiet else ["先停在这里"]
    if quiet or (replies and "？" in replies[-1]) and mode != "steps":
        fallback = _reflect(text, current, prev, focus)
        choices = (
            [choice for choice in choices if "？" not in choice]
            or [choice for choice in fallback if "？" not in choice]
            or ["好，你慢慢说，我先听。"]
        )
    unseen = [choice for choice in choices if not any(choice in last for last in replies[-4:])]
    if not unseen:
        alternatives = [
            "这一点我听到了。你不必换个说法来证明这件事对你有多重要。",
            "我们可以在这个地方多停一会儿，我先不急着往下问。",
        ]
        unseen = [s for s in alternatives if not any(s in reply for reply in replies[-4:])]
        if not unseen:
            unseen = [s for s in choices + alternatives if s not in replies[-1]] or alternatives
    choices = list(dict.fromkeys(unseen))
    selected = lm.choose_support(text, choices) if len(choices) > 1 else None
    if selected is not None:
        base["engine"] = "Qwen3 · 本机"
    reply = choices[selected if selected is not None else 0]
    if (current.body or current.feeling) and context and not quiet:
        point = _metric(text, context, explicit=False)
        if point and all(point not in item for item in replies[-3:]):
            reply += "\n\n" + point
    return fixed(reply, *options)
