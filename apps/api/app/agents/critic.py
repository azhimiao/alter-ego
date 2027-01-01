"""Revisable hypothesis weights, distinct from clinical probabilities."""
import re
from ..common import stamp

def rank(frame:dict, signals:list[dict], previous:dict|None, reason:str, reaction:dict)->dict:
    # Scores are ordinal priorities for which follow-up question to show.
    # They do not represent conditional probabilities or disease severity.
    if not frame["personal"]:
        return {"ranked":[],"history":[]}
    counts = {"mind":2.0, "body":2.0, "independent":2.0}
    if frame["cue"]:
        counts["body" if frame["physical"] else "mind"] += 1.5
    if frame["mood"] and frame["personal"]:
        counts["mind"] += 0.5
    if not frame["cue"] and not frame["mood"]:
        counts["independent"] += 1.5
    if frame["time"]:
        counts["body"] += .5
    if any(s["key"]=="sleep" for s in signals):
        counts["body"] += .5
    details = {
        "mind":(frame["mind"][0], "情境和身体感受是否在不同时间出现？",frame["mind"][1]),
        "body":(frame["body"][0], "相同的身体感受会不会更常出现在类似作息或活动之后？",frame["body"][1]),
        "independent":("两件事分开看","这些变化可能互相独立，也可能还有没记录的因素。","找一次只有其中一件事发生的日子。还有哪些条件和这次不同？")
    }
    if not frame["cue"] and not frame["mood"]:
        details["independent"]=("先记录这份感受","这次只提到身体感受。是否和情境或心情有关，还没有足够线索。","下次可以分开记下开始时间、当时的活动和心情。")
    history = list(previous.get("challengeHistory",[])) if previous else []
    if previous and reason:
        counts = {a["id"]:float(a["score"]) for a in previous["alternatives"]}
        rejected = previous["alternatives"][0]
        key = rejected["id"]
        counts[key] = max(.05,counts[key] * .25)
        options = {k:0 for k in counts if k!=key}
        for k, pattern in (("body", "运动|跑步|坐|姿势|电脑|游泳|球|背包|枕|饮食|吃|睡|训练|劳累|搬|受伤|抬|工作量"),
                           ("mind","焦虑|情绪|压力|紧张|冲突|心情|担心|注意|生气|考试|争吵|开会"),
                           ("independent","没关系|独立|不相关|不确定|不知道|偶然|不一定|无关")):
            if k in options:
                clues=[m for m in re.finditer(pattern,reason)
                       if not re.search("不是|不|并非|没|无|没有|并没有",reason[max(0,m.start()-4):m.start()])]
                options[k]=min(2,len(clues))
        if "independent" in options and re.search(r"无关|不相关|没有关系|没关系|没联系|不一定相关|完全独立",reason):
            options["independent"]=2
        choice=max(options,key=lambda k:(options[k],k=="independent",counts[k]))
        counts[choice] += 1.0 + options[choice]*.75
        if choice=="independent" and not any(options.values()):
            details[choice] = ("另找一条解释","先把刚才的关联放下，单独核对时间和其他条件。","如果没有原来的情境，这份感受还会出现吗？")
        history.append({"at":stamp(),"text":reason,"rejected":key,"label":rejected["title"],
                        "before":rejected["confidence"],"excerpt":reaction.get("counterexample","")})
    total=sum(counts.values())
    ranked=sorted(({"id":k,"title":details[k][0],"hypothesis":details[k][1],"check":details[k][2],
                    "score":round(n,5),"confidence":round(n/total,4)}
                  for k,n in counts.items()),key=lambda a:-a["score"])
    if previous and reason:
        history[-1]["after"]=next(x["confidence"] for x in ranked if x["id"]==history[-1]["rejected"])
        history[-1]["replacement"]=ranked[0]["title"]
    return {"ranked":ranked,"history":history}
