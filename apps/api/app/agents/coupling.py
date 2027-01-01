"""Build a hypothesis loop. Each arrow remains unconfirmed, independently of its end points."""
from .physiology import comparison

def graph(frame:dict, signals:list[dict], focus:dict|None, review:dict, text:str, ident:str)->dict:
    if not review["ranked"]:
        return {"nodes":[],"edges":[],"mismatch":{"id":ident,"subjectiveNarrative":text,
                "objectiveSignal":comparison(signals),"hypothesis":"未提取到明确的本人身体感受，不生成个人回路。",
                "confidence":0,"disputedByUser":False}}
    primary = review["ranked"][0]
    priority = primary["confidence"]
    duty = primary["id"]
    time, cue, mood = frame["time"],frame["cue"],frame["mood"]
    revised = bool(review["history"])
    status = "revised" if revised else "accepted"
    nodes=[]
    def add(name,label,domain,role,grade,metric=None,spatial=None):
        n={"id":name,"label":label,"domain":domain,"role":role,"evidenceGrade":grade,
           "confidence":priority if grade=="inferred" else 1, "metricDisplay":metric}
        if grade=="inferred" and revised:
            n["userOverrideStatus"]=status
        if spatial: n["spatialAnchor"]=spatial
        nodes.append(n)
    add("trigger",cue or "最初诱因待确认","social" if cue else "environmental","initial_trigger",
        "self_report" if cue else "inferred","提到的情境，起因未明" if cue else "待补充")
    add("mind",mood or "情境与注意","psychological","maintaining_factor",
        "self_report" if mood else "inferred","当时的心情" if mood else "未描述心情")
    add("signal","身体信号感知","neural","maintaining_factor","general_mechanism","未测量神经活动")
    add("body",frame["topic"][:32],"biological","symptom_manifestation","self_report",time or "本人表述",focus)
    measure = next((s for s in signals if s["key"]=="sleep"),None)
    if duty=="body" and measure:
        add("leverage","醒来日总睡眠","behavioral","leverage_node",measure["grade"],
            f'{measure["value"]:g} 小时 · 同日记录')
    else:
        add("leverage",primary["title"],"cognitive" if duty=="mind" else "behavioral","leverage_node","inferred","可核对的条件")
    # An independence hypothesis explicitly disconnects the causal cycle.
    pairs=[("trigger","mind","intra_domain","情境与自述的先后需要核对。"),
           ("mind","signal","psycho_to_soma","注意与感知是否一起变化？"),
           ("signal","body","intra_domain","感觉出现和注意到它的时刻可能不同。"),
           ("body","leverage","soma_to_psycho","身体感受出现后，行为或注意是否改变？"),
           ("leverage","mind","intra_domain","下一次遇到相似情境，感受有变化吗？")]
    if duty=="independent":
        pairs=[]
    elif duty=="body":
        pairs[3]=("leverage","body","intra_domain","先核对作息或活动的时间，再比较感受。")
        pairs[4]=("body","mind","soma_to_psycho","感受出现后，心情或关注点是否有变化？")
    edges=[{"id":f"{a}-{b}","fromNodeId":a,"toNodeId":b,"channel":ch,
            "mechanismSummary":meaning,"evidenceGrade":"inferred","confidence":priority}
           for a,b,ch,meaning in pairs]
    mismatch={"id":ident,"subjectiveNarrative":text,"objectiveSignal":comparison(signals),
              "hypothesis":primary["hypothesis"],"confidence":priority,"disputedByUser":revised}
    return {"nodes":nodes,"edges":edges,"mismatch":mismatch}

def trial(frame:dict, review:dict)->list[dict]:
    """One-step sensitivity demonstration on the candidate graph, not an outcome forecast."""
    if not review["ranked"] or review["ranked"][0]["id"]=="independent":
        return []
    weight = {item["id"]: item["confidence"] for item in review["ranked"]}
    result=[]
    for k,channel,target,name in [("mind","psychological","mind","心理通道"),("body","physiological","body","生理通道")]:
        direct=.30
        echo=direct*weight[k]*(1-weight["independent"])
        mind = direct if k=="mind" else echo
        body = direct if k=="body" else echo
        remaining={"mind":round(1-mind,4),"body":round(1-body,4),"signal":round(1-(mind+body)/2,4)}
        result.append({"id":k,"channel":channel,"title":name,"targetNodeId":target,
                       "actionDescription":frame[k][1],"predictedSomaticDelta":f"躯体节点 −{round(body*100)}%",
                       "predictedPsychoDelta":f"心理节点 −{round(mind*100)}%","remaining":remaining,"evidenceGrade":"inferred"})
    return result
