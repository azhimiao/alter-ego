"""Semantic prompts grounded in the person's words and competing contexts."""
import re

def question_references(text:str)->list[str]:
    """Questions may look up a topic. They are not observations of the author."""
    if re.search(r"HRV|RMSSD|SDNN|LF/HF|心率变异|交感|迷走神经",text,re.I):
        return ["hrv-ratio","hrv-review","hrv-methods","hrv-limits","stress-hrv"]
    if re.search("相关|因果|关系|单人|对照|时序|统计|反例",text) and not re.search("胃|头痛|睡|肩|痛|疼",text):
        return ["individual","time-series","n-of-1"]
    if re.search("胃|腹|肠|反酸|消化",text):
        return ["gut-brain","gut-fmri","interoception"]
    if re.search("头痛|头疼|偏头",text):
        return ["headache","head-safety"]
    if re.search("睡|入眠|失眠|熬夜|早醒",text):
        return ["sleep-pain" if re.search("痛|疼",text) else "sleep-mood","sleep-device","sleep-objective"]
    if re.search("肩|颈|斜方肌",text):
        return ["trapezius-emg","pain-neural","dual-channel"]
    if re.search("痛|疼|酸胀",text):
        return ["pain-neural","pain-assessment","pain-diary"]
    if re.search(r"VR|虚拟现实|解剖|立体",text,re.I):
        return ["vr-anatomy","vr-review","visual-patient"]
    if re.search("情绪|压力|焦虑|心情|身心",text):
        return ["affect-network","stress-hrv","interoception","individual"]
    if re.search("神经|感知|大脑|内感受",text):
        return ["interoception","somatic-bias","pain-neural"]
    return []

def frame(obs:dict, label:str, layer:str, text:str)->dict:
    cue, mood, time = (obs[k] for k in ("context","moodCue","timeCue"))
    personal = obs["intent"] == "sense" and bool(obs["symptom"])
    # Use the parser's affirmed span only. Never re-scan a first-person note
    # containing negatives, relatives' conditions or different observation days.
    topic = label + obs["symptom"]
    gut = bool(re.search("胃|腹|肠|反酸|恶心|消化",topic))
    head = bool(re.search("头痛|头疼|偏头|前额|头部|太阳穴",topic))
    musculoskeletal = layer == "muscle" or bool(re.search("肩|颈|腰|背|膝|腿",topic))
    physical = bool(re.search("坐|久站|背包|运动|骑车|训练|走|抬|进食|吃|跑|饭|饮|喝|游泳|搬|球|健身|起床|睡前|入睡",cue))
    sources = ["affect-network","interoception","hrv-limits","individual"]
    if gut:
        sources[:0] = ["gut-brain","gut-fmri"]
        body = ("进食与作息","把进食时点和感受出现的时间分别记下，比较相似餐次。")
    elif head:
        sources[:0] = ["headache","head-safety"]
        body = ("醒来与发作时段","分开记早晨和午后的感受，再核对前夜睡眠。")
    elif musculoskeletal:
        sources[:0] = (["trapezius-emg"] if "肩" in label or "颈" in label else []) + ["pain-neural","sleep-pain"]
        body = ("活动与姿势","比较同一时间、活动时长不同的两天，留意是否也出现这份感觉。")
    elif label and ("心" in label or "呼吸" in label):
        sources[:0] = ["hrv-review","hrv-methods"]
        body = ("活动与采样条件","把当时活动、测量姿势和记录时间分开标注。")
    elif re.search("睡|醒|熬夜",topic+cue):
        sources[:0] = ["sleep-mood","sleep-device"]
        body = ("睡眠与日程","对照不同醒来日的总睡眠和当天感受。")
    else:
        body = ("日程与身体感受","比较活动量近似的几天，记录感觉出现和消失的时点。")
    if cue and not physical:
        title = f"「{cue[:14]}」" + ("" if re.search("前|后|时|期间",cue) else "前后")
        mind = (title,f"另找一天没有「{cue[:14]}」的记录，看看相近时刻是否也有同样感受。")
    else:
        mind = ("情境与注意变化","分开记下注意到感受的时刻、正在做的事和当时的心情。")
    if personal:
        sources+=["pain-diary","dual-channel","n-of-1"]
    elif obs["intent"]=="question":
        sources=question_references(text)
    elif obs["intent"]=="explore":
        sources=["vr-anatomy","visual-patient"]
    elif "hrv" in obs["metrics"] or "hr" in obs["metrics"]:
        sources=["hrv-methods","hrv-limits","hrv-review"]
    elif "sleep" in obs["metrics"]:
        sources=["sleep-device","sleep-objective","sleep-mood"]
    else:
        sources=["affect-network","individual"] if mood else ["individual","time-series"]
    return {"body":body,"mind":mind,"topic":topic,"physical":physical,
            "references":list(dict.fromkeys(sources)),
            "mood":mood,"time":time,"cue":cue,"personal":personal}
