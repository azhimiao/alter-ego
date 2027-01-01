"""Local LangGraph. No model controls IO, record mutations or clinical conclusions."""
from __future__ import annotations

from typing import TypedDict
from langgraph.graph import START, END, StateGraph

from ..common import anchor, anchors, stamp, today, uid
from ..models import OrchestratorResponse
from . import clinical_audit, coupling, critic, lm, memory, perceptor, physiology, psychodynamics


class State(TypedDict, total=False):
    profile: dict
    text: str
    reason: str
    previous: dict
    reference: str
    seed: bool
    id: str
    obs: dict
    focus: dict
    hints: dict
    signals: list[dict]
    frame: dict
    memories: list[dict]
    review: dict
    graph: dict
    trial: list[dict]
    audit: int
    response: dict

def perceive(s:State):
    sex=s["profile"]["shape"]["sex"]
    prev=s.get("previous")
    if prev:
        hints=lm.extract(s["reason"], mode="dispute")
        obs=prev["observations"]
    else:
        hints=({"used":False,"reason":"synthetic"} if s.get("seed") else lm.extract(s["text"]))
        obs=perceptor.parse_narrative(s["text"],anchors(),today=s.get("reference") or today(),sex=sex,hints=hints)
    regions=[a for key in obs["regionIds"] if (a:=anchor(key,sex))]
    return {"hints":hints,"obs":obs,"focus":regions[0] if regions else None,"id":(prev or {}).get("id") or uid()}

def read_body(s:State):
    p=s["profile"]
    return {"signals":physiology.observe(p["rows"],s["obs"]["date"],p["demo"])}

def _personal_context(text: str) -> bool:
    """Free-text search matches the entire note, including discarded clauses."""
    if "?" in text or "？" in text or any(
        pattern.search(text) for pattern in (
            perceptor._CONDITIONAL, perceptor._HYPOTHETICAL, perceptor._NO_RECORD, perceptor._QUESTION
        )
    ):
        return False
    # “朋友左肩发紧，我很担心” can establish the author's worry, but must
    # not be retrieved as evidence of the author's left shoulder symptoms.
    fragments, own = perceptor._personal_fragments(text, True)
    return own and fragments == [text]

def read_context(s:State):
    a=s["focus"] or {}
    words=s["text"]
    context=psychodynamics.frame(s["obs"],a.get("label",""),a.get("recommendedLayer",""),words)
    # Excluded entries remain searchable in the original diary.
    candidates = [
        n for n in s["profile"]["events"]
        if n.get("kind") != "reflection"
        and n["text"].removeprefix("模拟自述 · ") != words
        and (not s.get("previous") or n.get("sessionId") != s["id"])
        and _personal_context(n["text"])
    ]
    query = words
    if s["obs"]["intent"] == "sense" and not _personal_context(words):
        # A relative's or an anticipated symptom must not drive retrieval in
        # the opposite direction either. Keep only the admitted personal cues.
        query = " ".join(s["obs"][k] for k in ("context", "moodCue", "symptom"))
    hits=memory.retrieve(query, candidates, before=s["obs"]["date"],regions=s["obs"]["regionIds"],limit=3)
    return {"frame":context,"memories":hits}

def criticize(s:State):
    return {"review":critic.rank(s["frame"],s["signals"],s.get("previous"),s.get("reason",""),s["hints"])}

def connect(s:State):
    return {"graph":coupling.graph(s["frame"],s["signals"],s["focus"],s["review"],s["text"],s["id"])}

def simulate_nodes(s:State):
    return {"trial":coupling.trial(s["frame"],s["review"])}

def check_ledger(s:State):
    profile=s["profile"]
    day=s["obs"]["date"]
    audit=clinical_audit.audit([r for r in profile["records"] if r["date"]<=day and r["timestamp"][:10]<=day],
                               [r for r in profile["rows"] if r["date"]<=day])
    return {"audit":len(audit["findings"])}

def direct(s:State):
    obs=s["obs"]
    a=s["focus"] or {}
    layer=a.get("recommendedLayer","surface")
    primary=next(iter(s["review"]["ranked"]),{"check":"暂不生成个人回路。可补充感受的时间和当时在做的事。"})
    rid=a.get("regionId","")
    spot=a.get("label","")
    highlights=obs["regionIds"][:6] if rid else []
    preset="region" if rid else "full"
    if rid in ("heart","brain"): preset=rid
    elif "shoulder" in rid or "trapezius" in rid: preset="shoulder"
    elif layer=="visceral": preset="visceral"
    careful=any(t in obs["moodCue"] for t in ("平静","轻松","放松","安稳","安心"))
    measured=any(e["grade"]=="measured" for e in s["signals"])
    if s.get("reason"):
        before=s["review"]["history"][-1]
        reply=f'「{before["label"]}」的权重已调低。这次先看「{primary["title"]}」，你的反例也会留在这条记录里。'
    elif obs["intent"]=="explore":
        reply=f"已定位到{spot}。可以旋转分身查看深浅关系，或单独显示结构。" if spot else "还没有找到对应结构，可以从解剖目录里选择。"
    elif obs["intent"]=="question":
        reply=("找到相关研究，可以先查看研究对象和局限。" if s["frame"]["references"] else "这句话里还没有识别出明确的本人记录。请核对主语和日期，或查阅研究室。")
    elif obs.get("needsSide"):
        reply="我保留了你说的部位，暂时没区分左右。是哪一侧，还是两边都有？"
    elif careful and spot:
        reply=f"心情平静和{spot}的感受可以同时成立。"+("这一天的记录能作对照，没法还原当时的心情。" if measured else "还缺同一时段的记录，先把两件事分开看。")
    elif spot and obs["symptom"]:
        reply=f'记下了{spot}的感受。'+("有当天的记录可以对照，先别把同时出现当作因果。" if measured else "只有这段自述时，无法判断是什么让它持续。")
    elif obs["metrics"]:
        reply=f'读到了 {len([k for k in obs["metrics"] if not k.endswith("Type")])} 项数值。核对日期和单位后，再把它们加入日记录。'
    elif obs.get("negated"):
        reply="这次明确否定的部位已排除，没有替你新增不适点。"
    else:
        reply="我把原话记下来了。之后可以按这一天或这段经历回看。"
    hints=s["hints"]
    result=OrchestratorResponse(
        id=s["id"],assistantReply=reply,
        directorCommand={"cameraPreset":preset,"activeXRayLayer":layer,"highlightRegionIds":highlights},
        updatedNodes=s["graph"]["nodes"],updatedEdges=s["graph"]["edges"],
        mismatches=[s["graph"]["mismatch"]],interventions=s["trial"],observations=obs,
        alternatives=s["review"]["ranked"],signals=s["signals"],evidenceIds=s["frame"]["references"],
        challengeHistory=s["review"]["history"],question=primary["check"],comparable=measured,
        model={key:hints.get(key) for key in ("used","model","reason","elapsed_ms")},
        contextNotes=s["memories"],auditCount=s["audit"],
        logic=("每条解释从 2 分起。活动或饮食线索给身体方向加 1.5 分，其他明确情境给心理方向加 1.5 分，心情线索加 0.5 分。时间线索和当天睡眠记录各给身体方向加 0.5 分。没有情境和心情线索时，独立解释加 1.5 分。反驳后原分数乘 0.25（最低 0.05），另一方向加 1 至 2.5 分。按总分归一，仅用于决定先核对什么，与患病概率无关。" if s["frame"]["personal"] else "保留原话，未进行权重计算。"),
        trace=["perceptor","physiology","psychodynamics","critic","coupling","simulator","clinical_audit","director"],createdAt=stamp()
    )
    return {"response":result.model_dump(mode="json",exclude_none=True)}

def build():
    g=StateGraph(State)
    for key,func in [("perceptor",perceive),("physiology",read_body),("psychodynamics",read_context),
                     ("critic",criticize),("coupling",connect),("simulator",simulate_nodes),
                     ("clinical_audit",check_ledger),("director",direct)]:
        g.add_node(key,func)
    g.add_edge(START,"perceptor")
    for name in ("physiology","psychodynamics","clinical_audit"):
        g.add_edge("perceptor",name)
    g.add_edge(["physiology","psychodynamics"],"critic")
    g.add_edge("critic","coupling")
    g.add_edge("coupling","simulator")
    g.add_edge(["clinical_audit","simulator"],"director")
    g.add_edge("director",END)
    return g.compile()

_GRAPH=build()

def run(profile:dict,text:str,*,previous:dict|None=None,reason:str="",reference:str="",seed:bool=False)->dict:
    return _GRAPH.invoke({"profile":profile,"text":text,"reason":reason,"previous":previous,
                          "reference":reference,"seed":seed})["response"]
