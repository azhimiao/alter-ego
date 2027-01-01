"""Local Chinese safety prompts. Run on the original narrative before inference.

This is a conservative text filter, not triage. No match is not an all-clear.
See docs/紧急提示依据.md for sources, scope and examples.
"""

from __future__ import annotations

import re
import unicodedata


_EMERGENCY = (
    "国家卫生健康委 · 120 急救电话",
    "https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/202607/t20260713_4759730.html",
)
_STROKE = (
    "北京清华长庚医院 · 识别脑卒中",
    "https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jksh/202510/t20251029_4243218.html",
)
_SUPPORT = (
    "世界卫生组织 · 关于自杀的问答",
    "https://www.who.int/zh/news-room/questions-and-answers/item/suicide",
)
_CALL = "请立即拨打当地急救电话（中国大陆 120）。"
_LIMIT = "本工具无法分诊，也不会代为呼救。"

# Limit normalization to common variants. Keep sentence boundaries for scope.
_VARIANTS = str.maketrans(
    "氣悶臟難暈脣說話臉邊側體頭發無舉來動單輕殺傷結這過沒從現還覺點視藥腦風壓斷僅強",
    "气闷脏难晕唇说话脸边侧体头发无举来动单轻杀伤结这过没从现还觉点视药脑风压断仅强",
)
_SPACE = re.compile(r"[^\S\r\n]+|[\u200b-\u200d\ufeff]")
_BREAK = re.compile(r"[,。.!?;…\r\n]+|但是|不过(?=我|现在|这次)|然而|可是|但(?!凡|愿)|却")
_QUOTE = r"""[“‘「『"'《][^”’」』"'》]{1,400}[”’」』"'》]"""
_QUOTED = re.compile(_QUOTE + rf"(?:[和与或、]{_QUOTE}){{0,8}}")
_MEDIA = (
    r"(?:台词|歌词|电影|电视剧|小说|故事|课本|教材|例句|示例|例子|科普|论文|文献|文章|新闻|"
    r"(?<!遗)书|引用|引文|原文|翻译)"
)
_SOURCE = _MEDIA + r"(?:中|里|上|里的|中的)?(?:主角|主人公|角色)?"
_CITATION = re.compile(_SOURCE + r"(?:有句|提到|写着|写道|说|出现|是|为)?[:为]?$")
_ATTRIBUTION = re.compile(
    r"(?:(?:这句(?:话)?|这段话)?(?:只是|出自|来自|是)(?:一[段句]|电影里的)?|这[段句])" + _MEDIA
)


def _omit_citation(match: re.Match[str]) -> str:
    """Retain quotes from people, including a friend asking for help."""
    text, start, end = match.string, match.start(), match.end()
    if _CITATION.search(text[max(0, start - 20):start]) or _ATTRIBUTION.match(text, end):
        return "。"
    return match[0][1:-1]


# Bound modifiers so that a negation or another symptom cannot be silently
# consumed in the middle of a match. Order longer phrases before substrings.
_QUALIFIER = (
    r"(?:突然|忽然|突发|猛地|一下子|开始|变得|出现了?|持续|一直|还是|仍然|又|也|都|就|还|现在|刚才|"
    r"有点儿?|有些|有种|一阵阵?|特别|非常|很|好|真|快|越来越|明显|严重|剧烈|厉害|在|的){0,4}"
)
_CHEST = r"(?:胸(?:口|部|前区|骨后|腔|膛|前|正中间?|中间|这[里儿])?|心(?:口|窝口?|前区|脏))" + _QUALIFIER
_PAIN = (
    _CHEST + r"(?:有(?:强烈的?)?)?(?:"
    r"(?:隐隐作?|阵阵|剧|刺|绞|发|闷|灼|压榨[样性]|撕裂[样性般]的?|像?(?:针扎|针刺|刀割)(?:一样)?的?)?[痛疼]"
    r"|压迫感|紧缩感|紧束感|压榨感|发紧|[憋堵]得慌|发闷|憋闷|闷|紧(?:得|(?:很|又)?[痛疼])"
    r"|像?[被有]?(?:重物|(?:一?块)?大?石头)?压[着住]|像压了)"
    r"|心绞痛|心肌梗[死塞]|心梗"
)
_BREATH = (
    r"(?:呼吸|喘气|吸气|呼气)(?:上的?)?" + _QUALIFIER + r"(?:困难|费[劲力]|吃力|急促|不畅|不顺畅?|艰难|停[止了]|微弱)"
    r"|(?:无法|不能|没法|没办法|难以|很难|快不能)(?:正常)?呼吸"
    r"|(?:呼吸|喘)(?:也|都)?不(?:上来?|过来?|出[来去]?|进[去来]?|动|了|到|来)"
    r"|(?:透|吸|呼)不(?:上来?|过来?|出[来去]?|进[去来]?|到|来)(?:一口)?空?气"
    r"|(?:一口)?气(?:都|也)?(?:上不来|提不上来|不够用|吸不进|呼不出)|上不来气|上气不接下气|窒息|憋得喘|哮喘发作|喉头水肿"
    r"|没[有了]?呼吸(?=$|了|和|也|没|心跳)|呼吸骤停|嘴唇(?:发|变|都)?[青紫]"
)
_OTHER = (
    r"昏迷|昏倒|晕倒|晕(?:了)?过去|晕厥|抽搐|不省人事|叫不醒|呼之不应|失去(?:了)?意识|意识(?:丧失|不清|模糊)"
    r"|心(?:脏|跳|搏)(?:骤停|停[止了])|血流(?:不止|个?不停)|大(?:量)?出血|血(?:一直|怎么也)?止不住|[吐咯呕]血"
    r"|(?:一氧化碳|煤气|药物|农药)中毒|(?:[吞服用吃]药|药物)过量|过量服[药用]|药吃多了|误[服食]了?(?:毒物|药)"
    r"|(?:吞|吃|服)(?:下了?|了)?(?:过量|大量|很多|好多|太多|多了|一大?把|一?整[瓶盒板]|一[瓶盒板])"
    r"(?:的|片|颗)?(?:安眠|止痛)?药"
)
_NEURO = (
    r"(?:嘴角?|口角|嘴巴|口眼|脸部?|半边脸)(?:的?一[边侧])?" + _QUALIFIER + r"(?:歪|下垂|垂下|不对称|耷拉)"
    r"|(?:口齿|言语|语言|说话|讲话|吐字)" + _QUALIFIER + r"(?:含[糊混]|不清|不利索?|困难|口齿不清|说不清|说不出来|大舌头)"
    r"|(?:说|讲)不(?:清楚?|出)(?:来)?话|听不懂(?:别人|人家|对方)(?:说的|的)?话|失语|偏瘫"
    r"|(?:[左右](?:边|侧)?|一[边侧只条]|单[侧臂]|半边|半个|半侧|半身)的?"
    r"(?:手臂?|胳膊|上肢|下肢|手脚|肢体|腿脚?|脚|身子|身体|身|脸|臂)?"
    + _QUALIFIER + r"(?:无力|没(?:有)?(?:劲|力)|发软|[发是]?麻|使不上|动不了|不[能会]动|不听使唤|没知觉|失去知觉|抬不|举不|拿不住|像?瘫痪)"
    r"|(?:脑卒中|中风|脑梗(?:死|塞)?|脑出血)(?!险|湿)"
)
_SUDDEN = (
    r"站不稳|走路?(?:不稳|打晃|歪斜)|行走不稳|失去平衡|天旋地转|视力下降|视物模糊"
    r"|看不见|看不清|看东西(?:模糊|重影)|眼前" + _QUALIFIER + r"(?:发黑|一片?黑)"
    r"|话(?:都)?说不清|头(?:很|特别|非常)[疼痛]|舌头" + _QUALIFIER + r"(?:打结|不听使唤)"
    r"|(?:手脚|手臂?|胳膊|腿)" + _QUALIFIER + r"(?:发麻|无力|抬不|动不了)"
)
_HEAD = (
    r"雷击(?:[样般]|一样)?的?头[痛疼]|(?:剧烈|剧|猛烈|严重|最厉害的?|爆炸[样般])的?头[痛疼]"
    r"|头" + _QUALIFIER + r"(?:像要?|快要?)炸开(?:了|一样|似的)?"
    r"|(?:从来没|从未)这么[疼痛]过的头[痛疼]"
    r"|头" + _QUALIFIER + r"(?:剧[痛疼]|[痛疼](?:得|的)?(?:厉害|剧烈|要[炸裂命]|像要[炸裂]|快[炸裂]|受不了|欲裂))"
)
_HARM = (
    r"自杀|自残|自伤|自我伤害|轻生|自尽|寻死|一死了之|伤害(?:我|他|她)?自己|杀(?:死|了)?自己|了结自己"
    r"|(?:了结|结束)(?:我|我自己|自己|这条)?的?(?:生命|一生)|想(?:要|过)?去?死(?![你我他她它]|磕|记)"
    r"|不想(?:再|继续|再继续)?活(?!动|跃|成|在过去|得[这那]么)|不想再?醒(?:来|过来)|活不下去"
    r"|(?:不愿意?|没法|没办法|不打算)(?:再|继续)?活下去|活着也?(?:没[有啥]?(?:什么)?|毫无)(?:意义|意思)"
    r"|没有活下去的理由|不如(?:去)?死|死了算了|让我去死|我想一了百了|我死了(?:就好|更好)"
    r"|自我了断|想去世|我活够了|(?:想|打算|决定)结束这一切|希望(?:我|自己)死"
    r"|没(?:有)?必要活|不如不活|不知道该不该活下去|想(?:要)?从(?:楼上|高处|天台)跳"
    r"|(?:想|希望|但愿)(?:自己)?(?:一睡不醒|永远(?:都)?不(?:再)?醒|永远消失|(?:睡一觉)?再也不要?醒)"
    r"|(?:想|打算|准备|要|正在|决定)(?:去|从.{1,6})?(?:跳楼|跳下[去来]|跳河|跳桥|割腕|割手|上吊)"
    r"|(?:已经?|刚刚?)割(?:了)?腕|割腕了|(?:写好|写完)了?遗书|遗书(?:已经?)?写好了"
)
_SIGN = re.compile(
    rf"(?P<crisis>{_HARM})|(?P<stroke>{_NEURO}|{_HEAD})|(?P<urgent>{_PAIN}|{_BREATH}|{_OTHER})"
    rf"|(?P<sudden>{_SUDDEN})|(?P<discomfort>气短|{_CHEST}(?:不舒服|不适))"
)

_ONSET = re.compile(r"突然|忽然|突发|骤然|猛地|猛然|一下子|刚刚?|一瞬间|急性|新发|一下就")
_SEVERE = re.compile(r"大汗|冷汗|出汗|持续|越来越|一直|剧烈|厉害|严重|加重|不缓解|憋气")
_PAST = re.compile(
    r"以前|曾经?|当年|往年|去年|前年|上个?月|上周|[数几一二三四五六七八九十多0-9]+个?[年月周]前|"
    r"小时候|既往|之前有过"
)
_CURRENT = re.compile(r"今天|现在|此刻|目前|这会|最近|近来|仍然|还在|这次|刚才|刚刚|今晚|又|再次|一直|至今")
_RECURRING = re.compile(
    r"(?:现在|今天|又|至今|刚才|一直)(?:又|还|都|也)?"
    r"(?:发作|复发|犯了|出现了|来了|有了|没好|没缓解|在疼|在痛|有这[种个]想法|还是想|还想)"
)
_NEGATIVE = re.compile(
    r"(?:没有|没|无|否认|从未|并非|不是我?|不代表我?|未见|未|不再|不会|不想|不愿|不打算|不准备|不考虑|不可能|不敢|不)"
    r"(?:任何|明显的?|过|有|要|会|再|曾|想过|想|去|发生|出现|感觉到?|觉得|伴有?|表现出|过要|过想|过想要){0,4}$"
)
_UNCERTAIN = re.compile(
    r"有没|有无|会不会|是不是|并非[没不]|不是[没不]|不知道|不清楚|不敢说|不一定|控制不[住了]|"
    r"(?:不|无法|没法|不能|不敢)(?:保证|确定|确认|排除)"
)
_ABSENT = re.compile(
    r"^(?:的?(?:想法|念头|意图|计划|症状|情况))?[:为]?(?:没有|否认|无|未见|阴性|不存在|未出现|\(-\)|否)(?:过|了)?$"
)
_LINK = re.compile(r"^(?:[、/]|以及|或|和|也|及|与|伴|心悸|头晕|头痛|发热|咳嗽|恶心|呕吐)*$")
_TOPIC = re.compile(
    r"^(?:中心|门诊|科普|指南|预防|防治|干预|率|量表|史|病史|的定义|的概念|是什么意思|是什么$|是怎么定义|"
    r"这个词|的英文|的含义|的研究|的知识|(?:行为)?的论文|不是我的想法)"
)
_EDUCATION = re.compile(
    _SOURCE + r"(?:提到|写着|写道|说|讲|讨论|研究|介绍|是|为)?[:为]?$"
    r"|(?:主角|主人公|角色)说[:]?我$"
    r"|(?:预防|防止|研究|什么是|如何识别|翻译|如何预防|学习|科普|例如|举例)[:为]?$"
)


def _flags(text: str) -> set[str]:
    normalized = _SPACE.sub("", unicodedata.normalize("NFKC", text)).translate(_VARIANTS)
    parts = [part for part in _BREAK.split(_QUOTED.sub(_omit_citation, normalized)) if part]
    found = set()
    for index, part in enumerate(parts):
        following = parts[index + 1][:20] if index + 1 < len(parts) else ""
        previous_end, skipped = 0, False
        for match in _SIGN.finditer(part):
            start, end = match.span()
            before, after = part[max(0, start - 40):start], part[end:end + 32]
            context = before[-12:] + match[0] + after[:12]
            # Carry the context over an explicit list, not a new assertion.
            joined = skipped and _LINK.fullmatch(part[previous_end:start]) is not None
            previous_end = end
            denied = (_NEGATIVE.search(before) or _ABSENT.fullmatch(after)) and not _UNCERTAIN.search(before[-14:])
            past = _PAST.search(before)
            historical = past and not _CURRENT.search(before, past.end())
            if past and _CURRENT.search(before[:past.start()]) and (
                past[0].startswith("曾") or before[:past.start()].endswith(("像", "比"))
            ):
                historical = False
            reference = _EDUCATION.search(before) or _TOPIC.match(after) or _ATTRIBUTION.match(after)
            if match.lastgroup == "crisis" and re.match(r"的?(?:方法|办法|方式|手段)", after):
                reference = False
            skipped = bool(joined or denied or historical or reference)
            if skipped and not _RECURRING.search(after + following):
                continue
            skipped = False
            if match.lastgroup == "sudden":
                if _ONSET.search(context):
                    found.add("stroke")
            elif match.lastgroup == "discomfort":
                if _ONSET.search(context) or _SEVERE.search(context + following):
                    found.add("urgent")
            else:
                found.add(match.lastgroup)
    return found


def urgent_notice(text: str) -> dict[str, str] | None:
    """Return only fixed copy and an official link. Never echo the narrative."""
    flags = _flags(text)
    if not flags:
        return None
    if "crisis" in flags:
        kind = "crisis"
        source, url = _SUPPORT
        if flags & {"urgent", "stroke"}:
            title = "请优先联系急救，找人陪伴"
            lead = "如果你或身边的人现在或刚才出现这些情况，"
        else:
            title = "请先确保安全，找人陪伴"
            lead = "如已受伤、服药过量、可能马上伤害自己或无法保证安全，"
        message = (
            lead + _CALL + "请现在联系信任的人陪伴，避免独处，远离危险物品。"
            "中国大陆也可拨 12356 寻求心理支持，紧急时请先呼救。"
        )
    else:
        kind, title = "urgent", "请优先联系急救"
        source, url = _STROKE if "stroke" in flags else _EMERGENCY
        message = (
            "如果你或身边的人现在或刚才出现这些症状，即使暂时缓解，也" + _CALL
            + "请人陪伴，告知调度员所在位置、症状和开始时间，听从指导。"
        )
    return {"kind": kind, "title": title, "message": message + _LIMIT, "source": source, "url": url}
