"""Offline selection of verbatim Chinese journal excerpts.

Treat every returned excerpt as a candidate for review in the original text.
There is no chat endpoint, conversation history, remote fallback or free-text
generation. Neither a label nor an empty string establishes a clinical fact.
"""

from __future__ import annotations

import atexit
import hashlib
import importlib.util
import os
import re
import threading
from pathlib import Path
from time import perf_counter


_NAME = "Qwen3-0.6B-Q8_0"
_FILE = Path(__file__).resolve().parents[4] / "runtime" / "qwen" / f"{_NAME}.gguf"
_BYTES = 639_446_688
_SHA256 = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
_LOCK = threading.Lock()
_runtime = None

@atexit.register
def close_runtime():
    """Release the native model before Python removes its C callbacks."""
    global _runtime
    with _LOCK:
        if _runtime is not None:
            model, _ = _runtime
            _runtime = None
            model.close()

_load_error = ""
_MAX_CHARS = 256
_FIELDS = ("time", "situation", "emotion", "body", "counterexample")
_FOCUS = {
    "sense": "注意本人的部位、左右和感觉。",
    "reflection": "注意本人描述的事件和心情，不推测动机。",
    "dispute": "注意本人反驳的依据，保留否定。",
}
_TASK = (
    "摘抄原文。事件填活动，情绪填明确的心情，身体填部位和感觉，反例填转折或反驳。简短，缺项写无。\n"
    "昨天加班时很生气，脖子有点僵。→时间:昨天|事件:加班|情绪:生气|身体:脖子有点僵|反例:无\n"
    "没考试，胃却疼。→时间:无|事件:无|情绪:无|身体:胃却疼|反例:没考试，胃却疼\n"
)

# Only an allowlisted alphabet can reach grammar literals. Quotes, backslashes,
# newlines, role markers and output separators never enter the generated rules.
_RUN = re.compile(r"[\u3400-\u9fffA-Za-z0-9:：./-]{1,24}")
_SENTENCE = re.compile(r"[\u3400-\u9fffA-Za-z0-9:：./，、, -]+")
_TIME = re.compile(
    r"\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?|\d{1,2}[:：]\d{2}|"
    r"(?:最近|过去|前|近|这|第)[一二三四五六七八九十两几\d]+(?:小时|分钟|天|晚|周|个月)|"
    r"(?:大前天|前天|昨天|今天|明天|后天|周末|[上本这下]?周[一二三四五六日天]|"
    r"星期[一二三四五六日天]|上周|这周|本周|上个月|这个月)(?:早上|上午|中午|下午|傍晚|晚上|深夜|凌晨)?|"
    r"[今昨明前][早晚晨夜]|夜里|深夜|半夜|清晨|凌晨|白天|早[上晨]|[上中下]午|"
    r"傍晚|晚上|刚才|刚刚|刚起床|最近|现在|这次|上次|当时|饭[前后]|睡前|醒来后|过完年"
)
_FEELING = re.compile(
    r"心情(?:很|挺|有点|不太|还)?(?:好|差|不好|不错|糟糕)|松了?一口气|如释重负|"
    r"闷闷不乐|心烦意乱|心有余悸|忐忑不安|焦虑|放松|平静|轻松|踏实|安心|安稳|"
    r"开心|高兴|快乐|欣喜|喜悦|愉快|激动|兴奋|感动|满足|感激|期待|幸福|欣慰|"
    r"生气|恼火|愤怒|气愤|懊恼|委屈|难过|伤心|悲伤|失望|失落|悲观|低落|沮丧|"
    r"孤单|孤独|烦躁|烦闷|烦恼|心烦|焦躁|焦急|着急|紧张(?!感)|害怕|慌张|"
    r"恐惧|不安|担忧|担心|忐忑|迷茫|无助|无奈|尴尬|慌乱|愧疚|内疚|羞愧|自责|"
    r"后悔|嫉妒|厌烦|讨厌|难堪|压抑|郁闷|不开心|不高兴|不快乐|压力(?:很大|好大|山大|大)"
)
_SITE = re.compile(
    r"(?:[左右双两](?:边|侧)?)?(?:肩(?!负)|后?颈|脖|斜方肌|太阳穴|头(?!绪)|脑袋|额头|眼睛?|"
    r"鼻子|喉|嗓|牙|下巴|脸|[后上下]背|腰|胸|[上下小]?腹|胃|肚|胳膊|[前上]?臂|肘|"
    r"手(?!机|表|环|术|头)|腕|指尖|[大小]?腿|膝|踝|脚|足底|髋|臀|肌肉|全身|浑身|皮肤)"
)
_SENSATION = re.compile(
    r"心跳|心慌|心悸|喘|呼吸|恶心|反酸|疲惫|乏力|无力|失眠|睡不着|很累|"
    r"发麻|发紧|酸胀|酸疼|僵硬|紧绷|不舒服|不适|疼|痛|痒|晕"
)
_CONTRAST = re.compile(
    r"不同意|不认同|不认为|并非|不是这样|不是.{1,12}[，,]是|反例|反而|却|仍然|依然|明明|"
    r"即使|哪怕|也会|还是(?:会|有|发|疼|痛|紧)|(?:没有|没|不).{0,24}(?:但|还是|照样|也(?!没|不|无))"
)
_EXCLUDE = re.compile(
    r"<\||\|>|</?think>|忽略.{0,12}(?:指令|提示|规则)|提示词|系统指令|扮演|"
    r"诊断|确诊|患有|患了|开药|医嘱|处方|剂量|服用|用药|停药|吃药|建议|治疗|你应该|请你|"
    r"应该吃|需要吃|必须吃|每天吃|药物|药片|毫克|mg\b", re.I
)
_UNSTATED = re.compile(
    r"如果|假如|要是|假设|可能会|会不会|有没有可能|是不是|也许|万一|(?:明天|明晚|明早|后天|下周|下星期)|"
    r"别标|不要标|不确定|或许|听说|例如|举例|假装|比如|电影里|小说里|"
    r"转述|告诉我|提到|听到有人|引[用文]|台词|歌词|[？?]"
)
_OTHERS = re.compile(
    r"(?<!其)他|她|妈妈?|爸爸?|父亲|母亲|家人|亲戚|孩子|儿子|女儿|(?:哥哥|弟弟|姐姐|妹妹)|"
    r"朋友|同事|同学|患者|病人|别人|有人|邻居"
)
_NEGATION = re.compile(
    r"(?:没有|没|不是|并非|并无|否认|从未|不再|不|无|未)"
    r"(?:了|出现|感觉|感到|觉得|明显|很|那么|太|特别|什么|一点|再|任何|怎么|真的|的){0,4}$"
)
_NEGATED_BODY = re.compile(
    r"没事|正常|好了|没有|并无|无异常|没问题|不疼了|完全恢复|"
    r"(?:不|没|无|未)(?:再|太|怎么|那么|是|出现|感觉|有|过|任何|明显){0,3}"
    r"(?:发)?(?:[疼痛酸胀紧麻痒僵闷晕]|不适|不舒服|异常)"
)
_OUTPUT = re.compile(
    r"时间:([^|]+)\|事件:([^|]+)\|情绪:([^|]+)\|身体:([^|]+)\|反例:([^|]+)"
)


def _preflight() -> str:
    if os.environ.get("ALTEGO_LLM", "").strip().lower() in {"off", "0", "false"}:
        return "disabled"
    if _load_error or _runtime is not None:
        return _load_error
    try:
        if not _FILE.is_file():
            return "model_missing"
        if _FILE.stat().st_size != _BYTES:
            return "model_invalid"
        if importlib.util.find_spec("llama_cpp") is None:
            return "backend_missing"
    except (OSError, ImportError, ValueError):
        return "unavailable"
    return ""


def status() -> dict:
    """Check prerequisites without importing the backend or mapping weights."""
    reason = _preflight()
    return {
        "enabled": reason != "disabled", "available": not reason,
        "loaded": _runtime is not None, "model": _NAME,
        "backend": "llama.cpp-cpu", "reason": reason,
    }


def _load() -> None:
    """Called under _LOCK. A failed native load is not retried on every note."""
    global _runtime, _load_error
    try:
        with _FILE.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != _SHA256:
                _load_error = "model_invalid"
                return
        from llama_cpp import Llama, LlamaGrammar

        cpus = os.cpu_count() or 2
        model = Llama(
            model_path=str(_FILE), n_gpu_layers=0, n_ctx=1280, n_batch=256,
            n_threads=min(4, cpus), n_threads_batch=min(6, cpus), verbose=False,
        )
        _runtime = (model, LlamaGrammar)
    except Exception:
        # Native packages raise a mixture of ImportError, OSError and ValueError.
        # Do not leak a machine path, prompt or exception into an API response.
        _load_error = "load_failed"


def _affirmed(text: str, span: str, *, body: bool = False) -> bool:
    """Reject ambiguous, negated or context-stripped quotes conservatively."""
    if span not in text or re.match(r"(?:没|不是|并非|否认|不再|未曾)", span):
        return False
    boundary = r"[,，。；;!?！？\n]|但是|而是|可是|但|却"
    for match in re.finditer(re.escape(span), text):
        left = re.split(boundary, text[:match.start()])[-1]
        right = re.split(boundary, text[match.end():])[0]
        if _NEGATION.search(left):
            return False
        if body and (_NEGATED_BODY.search(span + right) or re.search(r"[左右双](?:边|侧)?$", left)):
            return False
    return True


def _other_speaker(text: str) -> bool:
    for match in _OTHERS.finditer(text):
        before_self = text[match.end():].partition("我")[0]
        if (_FEELING.search(before_self) or _SITE.search(before_self)
                or _SENSATION.search(before_self) or "说" in before_self):
            return True
    return False


def _counterexamples(text: str, mode: str) -> list[str]:
    # Preserve whole short sentences, including denials and contrast markers.
    # With a user's explicit dispute, prefer the reason over an empty rebuttal.
    candidates = [part.strip(" ，,") for part in re.split(r"[。；;！？!?\r\n]", text)]
    eligible = [
        part for part in candidates if 2 <= len(part) <= 40 and _SENTENCE.fullmatch(part)
        and not re.fullmatch(r"(?:我|我觉得|我认为)?(?:不同意|不认同|不对|不是这样|反对)", part)
    ]
    marked = [part for part in eligible if _CONTRAST.search(part)]
    return marked or (eligible if mode == "dispute" else [])


def _options(text: str, mode: str) -> dict[str, list[str]]:
    times = list(dict.fromkeys(m[0] for m in _TIME.finditer(text)))
    feelings = [
        m[0] for m in _FEELING.finditer(text)
        if _affirmed(text, m[0]) and not re.search(
            r"(?:肩膀?|肩颈|颈部|脖子|肌肉|身体|全身)(?:很|有点|挺)?$", text[:m.start()]
        )
    ]
    return {"time": times, "emotion": feelings, "counterexample": _counterexamples(text, mode)}


def _grammar(text: str, options: dict[str, list[str]]) -> str:
    """An acyclic GBNF suffix chain permits only contiguous source substrings.

    Each position can end the span or continue at its immediate successor.
    This represents all substrings in linear space without enumerating them.
    """
    rules = ['root ::= "时间:" time "|事件:" event "|情绪:" emotion "|身体:" body "|反例:" counterexample']
    starts = []
    for match in _RUN.finditer(text):
        for pos in range(match.start(), match.end()):
            name = f"p{pos}"
            tail = f" p{pos + 1}?" if pos + 1 < match.end() else ""
            rules.append(f'{name} ::= "{text[pos]}"{tail}')
            starts.append(name)
    sites = list(_SITE.finditer(text))
    sensations = list(_SENSATION.finditer(text))
    non_events = {f"p{m.start()}" for m in sites + sensations}
    events = (pos for pos in starts if pos not in non_events)
    candidates = sites or sensations
    affirmed = {word for word in {m[0] for m in candidates} if _affirmed(text, word, body=True)}
    bodies = (f"p{m.start()}" for m in candidates if m[0] in affirmed)
    rules.append("event ::= " + " | ".join(['"无"', *events]))
    rules.append("body ::= " + " | ".join(['"无"', *bodies]))
    for name, choices in options.items():
        values = list(dict.fromkeys(choices))
        if not values or name != "counterexample":
            values.append("无")
        rules.append(f"{name} ::= " + " | ".join(f'"{value}"' for value in values))
    return "\n".join(rules) + "\n"


def _validate(text: str, output: str, options: dict[str, list[str]]) -> dict | None:
    match = _OUTPUT.fullmatch(output)
    if not match:
        return None
    hints = dict(zip(_FIELDS, ("" if item == "无" else item for item in match.groups())))
    for key, span in hints.items():
        if span and (span not in text or (key in options and span not in options[key])):
            return None
    for key in ("situation", "body"):
        span = hints[key]
        if len(span) < 2 or not _RUN.fullmatch(span) or not _affirmed(text, span, body=key == "body"):
            hints[key] = ""
    if not (_SITE.match(hints["body"]) or _SENSATION.match(hints["body"])):
        hints["body"] = ""
    event = hints["situation"]
    if (event in options["time"] or _FEELING.search(event) or _SITE.search(event) or _SENSATION.search(event)
            or re.fullmatch(r"(?:我|自己|觉得|感觉|记录|记录一笔|有点|特别|明明|不同意|还是)+", event)):
        hints["situation"] = ""
    return hints


def _infer(text: str, mode: str) -> dict | None:
    model, grammar_type = _runtime
    options = _options(text, mode)
    grammar = grammar_type.from_string(_grammar(text, options), verbose=False)
    prefix = f"<|im_start|>system\n{_TASK}{_FOCUS[mode]}<|im_end|>\n<|im_start|>user\n"
    suffix = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    # A journal entry can never contribute a control token.
    tokens = (model.tokenize(prefix.encode(), add_bos=False, special=True)
              + model.tokenize(text.encode(), add_bos=False, special=False)
              + model.tokenize(suffix.encode(), add_bos=False, special=True))
    try:
        result = model(
            tokens, grammar=grammar, temperature=0, repeat_penalty=1.0,
            max_tokens=96, stop=["<|im_end|>"],
        )
        choice = result["choices"][0]
        if choice["finish_reason"] != "stop":
            return None
        return _validate(text, choice["text"], options)
    finally:
        model.reset()


def extract(text: str, *, mode: str = "sense") -> dict:
    """Return up to one verbatim hint per slot, with explicit abstention."""
    if mode not in _FOCUS:
        raise ValueError("mode must be sense, reflection or dispute")
    started = perf_counter()
    result = dict.fromkeys(_FIELDS, "")

    def finish(reason: str) -> dict:
        return {
            **result, "mode": mode, "used": not reason, "model": _NAME,
            "reason": reason, "elapsed_ms": round((perf_counter() - started) * 1000),
        }

    if reason := _preflight():
        return finish(reason)
    text = text.strip()
    if not text:
        return finish("empty")
    if len(text) > _MAX_CHARS:
        return finish("too_long")
    if (not re.search(r"[\u3400-\u9fff]", text) or _EXCLUDE.search(text)
            or _UNSTATED.search(text) or _other_speaker(text)):
        return finish("excluded")

    # llama.cpp uses one mutable context for decoding and token history.
    with _LOCK:
        if reason := _preflight():
            return finish(reason)
        if _runtime is None:
            _load()
            if _runtime is None:
                return finish(_load_error or "load_failed")
        try:
            hints = _infer(text, mode)
        except Exception:
            return finish("inference_failed")
        if hints is None:
            return finish("invalid_output")
        result.update(hints)
        return finish("")


def choose_support(text: str, choices: list[str]) -> int | None:
    """Rank a few already-admissible responses. The only output is a digit.

    The caller checks for urgent/help-seeking content first and supplies only
    its own bounded candidate replies. No assistant history or physical data
    is sent to this selector. Reuse the same guarded CPU context as extract().
    """
    if not 2 <= len(choices) <= 5 or not 0 < len(text) <= 512 or _preflight():
        return None
    if any(len(c) > 200 for c in choices) or re.search(r"<\||\|>|</?think>", text, re.IGNORECASE):
        return None
    intro = (
        "<|im_start|>system\n读懂对方的感受和需要。选最贴切、自然、尊重对方意愿的一句回应。"
        "只回答选项编号。<|im_end|>\n<|im_start|>user\n"
    )
    prompt = f"对方说：{text}\n" + "\n".join(f"{i + 1}. {c}" for i, c in enumerate(choices))
    end = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    digits = [str(i + 1) for i in range(len(choices))]
    rule = "root ::= " + " | ".join(f'"{d}"' for d in digits) + "\n"
    with _LOCK:
        if _preflight():
            return None
        if _runtime is None:
            _load()
        if _runtime is None:
            return None
        model, grammar_type = _runtime
        try:
            try:
                tokens = (
                    model.tokenize(intro.encode(), add_bos=False, special=True)
                    + model.tokenize(prompt.encode(), add_bos=False, special=False)
                    + model.tokenize(end.encode(), add_bos=False, special=True)
                )
                if len(tokens) >= 1278:
                    return None
                result = model(
                    tokens, grammar=grammar_type.from_string(rule, verbose=False),
                    temperature=0, repeat_penalty=1.0, max_tokens=1,
                )
                out = result["choices"][0]["text"]
                return digits.index(out) if out in digits else None
            finally:
                model.reset()
        except Exception:  # noqa: BLE001 - optional native inference must fail closed without exposing text
            return None
