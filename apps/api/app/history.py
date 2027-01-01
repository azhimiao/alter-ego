"""Snapshots, dated rows and the boundary between a record and a simulation."""
from __future__ import annotations

from datetime import date, timedelta
from .common import METRICS, METRIC_NAMES, digest, last_known, stamp, today, uid
from .agents.memory import retrieve

def merge_rows(profile:dict, incoming:list[dict], replace:bool)->dict:
    row_map={r["date"]:r for r in profile["rows"]}
    n=skip=0
    for source in incoming:
        day=source["date"]
        if day>today() or day<"1900-01-01":
            raise ValueError("存在超出 1900 年至今天范围的记录，请先核对日期。")
        row=row_map.setdefault(day,{"date":day,"source":source.get("source","本机录入")})
        for name in METRICS:
            if source.get(name) is None:
                continue
            if row.get(name) is not None and not replace:
                skip+=1
                continue
            row[name]=source[name]
            if name in ("hr","hrv"):
                row[name+"Type"]=source.get(name+"Type","unspecified" if name=="hrv" else "heartRate")
            row.setdefault("sources",{})[name]=source.get("sources",{}).get(name,source.get("source","导入"))
            row.setdefault("sampleCounts",{})[name]=source.get("sampleCounts",{}).get(name,1)
            n+=1
    profile["rows"]=[row_map[d] for d in sorted(row_map)]
    return {"added":n,"skipped":skip}

def checkpoint(profile:dict,title:str,region:str,persona:bool,day:str|None=None)->dict:
    end=day or today()
    now=end+"T23:59:59+00:00" if day else stamp()
    clinical=[r for r in profile["records"] if r["date"]<=end and r["timestamp"][:10]<=end]
    journal=[e for e in profile["events"] if e["date"]<=end]
    events=sorted(journal,key=lambda e:(e["date"],e.get("timestamp","")))
    summary=last_known(profile["rows"],end)
    latest=events[-1] if events else {}
    state={
        "biological":{k:summary[k] for k in ("hr","hrv","breathing","sleep","pain") if k in summary},
        "neural":{}, # no neural sensors connected
        "psychological":{k:summary[k] for k in ("mood","stress") if k in summary},
        "cognitive":{"note":latest.get("text","")} if latest else {},
        "behavioral":{k:summary[k] for k in ("steps",) if k in summary},
        "social":{}, "environmental":{}
    }
    current=profile.get("current")
    if current and not day:
        cues=current["observations"]
        if cues.get("context"):
            state["social"]["context"]=cues["context"]
        if cues.get("moodCue"):
            state["psychological"]["selfReport"]=cues["moodCue"]
        if cues.get("timeCue"):
            state["environmental"]["timeCue"]=cues["timeCue"]
    snapshot={"id":uid(),"timestamp":now,"date":end,"title":title,"snapshotVersion":"1.0",
              "stateSummary":state,"shape":profile["shape"],"regionId":region or latest.get("regionId",""),
              "summary":summary,"clinicalRecords":clinical,"isSimulatedPersonaAllowed":persona,
              "events":events,"reportRefs":[r["id"] for r in profile["reports"] if r["date"]<=end],
              "eventCount":len(events),"recordCount":len(clinical),
              "parentHash":profile["checkpoints"][-1]["immutableHash"] if profile["checkpoints"] else "",
              "demo":profile["demo"]}
    snapshot["immutableHash"]=digest(snapshot)
    profile["checkpoints"].append(snapshot)
    return snapshot

def verified(profile:dict):
    parent=""
    for item in profile["checkpoints"]:
        data={k:v for k,v in item.items() if k!="immutableHash"}
        if item["parentHash"]!=parent or item["immutableHash"]!=digest(data):
            raise ValueError("存档完整性检查未通过，已停止读取，请保留数据库副本。")
        parent=item["immutableHash"]

def _past_day(question: str, end: str, *, sleep: bool = False) -> str | None:
    """Use the sealed calendar, never today's clock. Empty denotes an unavailable date."""
    import re
    from .agents.perceptor import _DAY, _day_value

    if re.search(r"以后|将来|未来|后来|之后会|接下来|下个月|下个星期", question):
        return ""
    cues = [m[0] for m in _DAY.finditer(question)
            if m[0] not in {"那时", "那时候", "那段时间", "以前", "曾经"}]
    if not cues:
        return None
    if len(cues) != 1:
        return ""
    when = date.fromisoformat(end)
    try:
        day = when if cues[0] == "那天" else _day_value(cues[0], when)
        if day and sleep and re.search(r"晚|夜", cues[0]):
            day += timedelta(days=1)  # sleep totals are filed on the awakening day
    except (ValueError, OverflowError):
        return ""
    return day.isoformat() if day and day <= when else ""


def _past_generated(source: str, demo: bool) -> bool:
    import re

    if demo and source.startswith(("模拟自述", "模拟 · ")):
        source = source.removeprefix("模拟自述").removeprefix("模拟 · ")
    return bool(re.search(r"模拟(?!考试|面试|考)|推演|预测|假设|simulat|forecast", source, re.I))


def _past_sources(snapshot: dict, day: str | None) -> list[dict]:
    """Only original journal entries available at sealing, including earlier backfills."""
    from datetime import datetime
    from .agents.perceptor import (
        _CITATION, _CONDITIONAL, _HYPOTHETICAL, _NO_RECORD, _QUESTION, _SPEAKER,
    )

    end = snapshot["date"]
    cutoff = snapshot.get("timestamp")
    result = []
    for entry in snapshot.get("events", []):
        if not isinstance(entry, dict) or entry.get("kind", "sense") not in {"sense", "note", "journal", "challenge"}:
            continue
        text = entry.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        if any(entry.get(key) for key in ("simulated", "isSimulated", "predicted")):
            continue
        # Apply the same evidence boundary to regional excerpts and free-text
        # retrieval. A query or somebody else's experience cannot establish
        # that the author felt the symptom. Preserve explicit denials verbatim.
        if ("?" in text or "？" in text
                or any(rx.search(text) for rx in
                       (_CONDITIONAL, _HYPOTHETICAL, _CITATION, _NO_RECORD, _QUESTION))
                or any(m["other"] for m in _SPEAKER.finditer(text))):
            continue
        # The fictional demo has its own explicitly marked source diary.
        source = str(entry.get("source", ""))
        if any(_past_generated(value, snapshot.get("demo", False)) for value in (text, source)):
            continue
        try:
            recorded = entry["date"]
            if date.fromisoformat(recorded).isoformat() != recorded or recorded > end:
                continue
            if day and day != recorded:
                continue
            if "timestamp" in entry:
                written = datetime.fromisoformat(entry["timestamp"])
                if written.date().isoformat() > end or (cutoff and written > datetime.fromisoformat(cutoff)):
                    continue
        except (ValueError, KeyError, TypeError):
            continue
        result.append(entry)
    return sorted(result, key=lambda e: (e["date"], e.get("timestamp", "")), reverse=True)


def _past_sensation(text: str) -> str:
    """Match the stated sensation without changing its polarity or inferring intensity."""
    from .agents.perceptor import _SYMPTOM, _NON_PHYSICAL

    for match in _SYMPTOM.finditer(_NON_PHYSICAL.sub(" ", text)):
        word = match[0]
        if word in {"睡不着", "没睡好", "失眠", "疲惫", "疲劳", "很累"}:
            continue
        if "疼" in word or "痛" in word:
            return "疼痛"
        if "紧" in word:
            return "发紧"
        if word in {"难受", "不适", "不舒服", "不太舒服"}:
            return "不适"
        return word
    return ""


def _past_excerpt(entry: dict, catalog, target, sensation: str) -> str:
    """A region tag can supply a missing side, never replace an explicit location."""
    import re
    from .agents.memory import _region

    text = entry["text"]
    tag, side = _region(entry.get("regionId") or "")
    tagged_only = not catalog.mentions(text) and tag == target.base
    for clause in re.split(r"[，,；;。！？!?\n]", text):
        parts = catalog.mentions(clause)
        if tagged_only and (not target.side or target.side == side):
            cue = _past_sensation(clause)
            if cue and (not sensation or cue == sensation):
                return clause.strip()
        for i, part in enumerate(parts):
            if part.base != target.base:
                continue
            actual = part.side or (side if tag == part.base else "")
            if target.side and actual not in {target.side, "both"}:
                continue
            # Do not let a different location's predicate supply the symptom.
            until = parts[i + 1].start if i + 1 < len(parts) else len(clause)
            segment = clause[part.start:until] if len(parts) > 1 else clause
            if not sensation or _past_sensation(segment) == sensation:
                return clause.strip()
    return ""


def _past_global_pain(question: str) -> bool:
    """An unknown location must not silently turn into a whole-body rating."""
    import re
    from .agents.perceptor import _DAY

    if re.search(r"全身|整体|总体|浑身", question):
        return True
    rest = re.sub(
        r"当时|现在|那会儿|这一阶段|最近|感觉|身体|痛感|评分|自评|评估|"
        r"怎么样?|怎样|如何|多少|程度|严重|厉害|情况|指数|分数|记录",
        "", _DAY.sub("", question),
    )
    return bool(re.fullmatch(r"[我你会还否有没是多很不太几分疼痛的吗呢了啊，。？！?\s]*", rest))


def past_reply(snapshot:dict,question:str)->dict:
    if not snapshot["isSimulatedPersonaAllowed"]:
        raise ValueError("这份存档封存时没有授权模拟对话。")
    from .agents.perceptor import _Catalog
    from .common import anchors

    end = snapshot["date"]
    # Resolve names independent of the currently displayed avatar's sex.
    catalog = _Catalog(anchors(), "all")
    local = [p for p in catalog.mentions(question) if p.base not in {"whole_body", "breathing"}]
    matches = []
    unknown = "在那个时间点，没有足够的记录回答这个问题。我不想替当时的自己补上没有说过的话。"
    words = {
        "hrv": ("心率变异", "hrv"), "hr": ("心率",), "sleep": ("睡", "休息"),
        "stress": ("压力",), "pain": ("疼", "痛"), "steps": ("步数", "走路"),
        "mood": ("情绪", "心情"), "breathing": ("呼吸",),
    }
    text = question.lower()
    metric = next((k for k, cues in words.items() if any(w in text for w in cues)), None)
    day = _past_day(question, end, sleep=metric == "sleep" and not local)
    entries = _past_sources(snapshot, day) if day != "" else []
    summary = snapshot.get("summary", {})
    measured = summary.get("dates", {}).get(metric)
    source = str(summary.get("sources", {}).get(metric, ""))
    try:
        dated = (isinstance(measured, str) and date.fromisoformat(measured).isoformat() == measured
                 and measured <= end and not _past_generated(source, snapshot.get("demo", False)))
    except (ValueError, TypeError):
        dated = False
    if day == "":
        reply = f"这份存档只到 {end}。我没有可用来回答所问日期的记录。"
    elif local:
        responses = []
        for i, target in enumerate(local[:2]):
            label = question[target.start:target.end]
            stop = local[i + 1].start if i + 1 < len(local) else len(question)
            sensation = _past_sensation(question[target.start:stop]) or _past_sensation(question)
            for entry in entries:
                excerpt = _past_excerpt(entry, catalog, target, sensation)
                if excerpt:
                    if entry not in matches:
                        matches.append(entry.copy())
                    source = "演示档案中的模拟自述" if snapshot.get("demo") else "我留下的原话"
                    responses.append(f'关于{label}，{entry["date"]} {source}是「{excerpt}」。')
                    break
            else:
                subject = label + ("是否" + sensation if sensation else "当时的感受")
                responses.append(f"我没有找到能说明 {day} 这天{subject}的记录。" if day
                                 else f"截至 {end}，我没有找到能说明{subject}的记录，当时的情况还不清楚。")
        reply = "".join(responses)
    elif metric == "pain" and not _past_global_pain(question):
        reply = "那时的记录不足以确认这份感受。"
    elif metric and metric in summary and dated and (not day or measured == day):
        unit={"hr":"次/分","hrv":"ms","sleep":"小时","steps":"步","breathing":"次/分"}.get(metric,"/10")
        reply=f'从当时能看到的记录来说，{summary["dates"][metric]} 的{METRIC_NAMES[metric]}是 {summary[metric]:g} {unit}。再往后的变化，我在这个阶段还不知道。'
    else:
        matches = retrieve(question, entries, before=end, limit=2)
        reply = unknown
        if matches:
            note = matches[0]
            reply = f'回到 {note["date"]}，我当时留下的是「{note["text"][:180]}」。至于这背后的原因，这段记录说不清。'
    return {"reply":reply,"asOf":end,"references":matches,"label":"基于历史记录的模拟推演，非原始实录"}

def followup(saved:dict,rows:list[dict])->dict:
    actual={r["date"]:r["pain"] for r in rows if r.get("pain") is not None and r["date"]<today()
            and r["date"]>saved["registered"] and r.get("sources",{}).get("pain",r.get("source",""))==saved["source"]}
    comparisons=[(p["date"],p["pain"],actual[p["date"]]) for p in saved["fork"]["points"] if p["date"] in actual]
    n=len(comparisons)
    return {"id":saved["id"],"registered":saved["registered"],"title":saved["fork"]["title"],
            "days":saved["fork"]["days"],"count":n,"dates":[r[0] for r in comparisons],
            "mae":round(sum(abs(a-b) for _,a,b in comparisons)/n,2) if n else None,
            "assumption":saved["fork"]["assumption"],"end":saved["fork"]["points"][-1]["date"]}

def event(text:str,when:str,region:str,kind:str="sense")->dict:
    return {"id":uid(),"text":text,"regionId":region,"kind":kind,"date":when,"timestamp":stamp()}
