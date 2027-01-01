"""Public projections deliberately exclude private files and unpublished snapshot contents."""
from __future__ import annotations
from collections import OrderedDict
from threading import Lock
from time import monotonic
from datetime import date, timedelta
from fastapi import HTTPException

from . import history
from .agents import clinical_audit, lm, statistics, simulator
from .agents.protocol import evaluate_plan
from .common import anchors, anchor, stamp, uid, last_known,today
from .models import Visit, ShareOptions
from .protect import protection_mode

def ensure_region(region:str, p:dict|None=None):
    if region and region not in anchors():
        raise ValueError("找不到该结构，请从解剖目录重新选择。")
    if region and p and not anchor(region,p["shape"]["sex"]):
        raise ValueError("当前分身没有这个结构，请切换模型。")

def dashboard(p:dict,shares:list[dict],speech:dict)->dict:
    checkpoints=[{k:v for k,v in c.items() if k not in ("events","clinicalRecords")} for c in reversed(p["checkpoints"])]
    audit=clinical_audit.audit(p["records"],p["rows"])
    summary={k:p[k] for k in ("demo","revision","shape","events","records","current","rows","photos","imports","createdAt")}
    summary["reports"]=[{k:v for k,v in item.items() if k!="text"} for item in p["reports"]]
    summary.update(checkpoints=checkpoints,clinical=audit,shares=shares,summary=last_known(p["rows"]),
                   plans=[{**m,"result":evaluate_plan(m,p["rows"],today())} for m in reversed(p["plans"])],
                   forecasts=[history.followup(s,p["rows"]) for s in reversed(p["forecasts"])],
                   analysis=statistics.analyze_series(p["rows"]),
                   settings={"today":today(),"speech":speech,"llm":lm.status(),"protection":protection_mode()},
                   sessions=[{"id":s["id"],"date":s["observations"]["date"],"text":s["mismatches"][0]["subjectiveNarrative"],
                              "challenges":len(s["challengeHistory"])} for s in reversed(p["sessions"])])
    return summary

def record_visit(p:dict,visit:Visit):
    ensure_region(visit.regionId)
    if visit.symptomScore is not None and not visit.regionId: raise ValueError("填写局部疼痛自评时需注明部位。")
    versions=[r["version"] for r in p["records"] if r["rootId"]==visit.rootId]
    if visit.rootId is not None and not versions: raise KeyError("visit")
    rec=visit.model_dump(exclude={"revision"},exclude_none=True)
    rec.update(id=uid(),rootId=visit.rootId or uid(),version=1+max(versions,default=0),
               timestamp=stamp(),source="演示转录" if p["demo"] else "个人转录",longitudinalStatus="aligned")
    p["records"].append(rec)

def make_brief(p:dict,options:ShareOptions):
    ensure_region(options.regionId)
    roots=options.roots
    selected=[r for r in p["records"] if roots is None or r["rootId"] in roots]
    rows=p["rows"] if options.includeSeries else []
    if not selected and not rows and not options.regionId:
        raise ValueError("请至少选一条就诊记录、日指标或部位。")
    return clinical_audit.brief(selected,rows,{"regionId":options.regionId},redacted=options.redacted,demo=p["demo"])

def save_fork(p:dict,branch:str,days:int):
    data=simulator.simulate(p["rows"],days)
    fork=next(f for f in data["forks"] if f["id"]==branch)
    if not fork["points"] or not p["rows"]:
        raise ValueError("样本不足，暂时无法保存数值随访。")
    if data["fit"]["asOf"]!=today():
        raise ValueError("最新数据不在今天。请先补齐今日数据，再登记明天开始的随访。")
    if any(f["registered"]==today() and f["fork"]["id"]==branch and f["fork"]["days"]==days for f in p["forecasts"]):
        raise ValueError("今天已登记这条支线，原试算已保留。")
    recent=p["rows"][-1]
    p["forecasts"].append({"id":uid(),"fork":fork,"fit":data["fit"],"registered":today(),
                            "source":recent.get("sources",{}).get("pain",recent.get("source",""))})

class StagedImports:
    """Expiring in-memory previews. No file writes or model context before consent."""
    def __init__(self):
        self.lock=Lock()
        self.pending=OrderedDict()

    def clear(self, name:str=""):
        with self.lock:
            for k,(owner,_,until,_) in list(self.pending.items()):
                if name==owner or until<=monotonic():
                    self.pending.pop(k)

    def stage(self,name:str,revision:int,parsed:dict)->dict:
        self.clear()
        token=uid()
        with self.lock:
            while len(self.pending)>=5:
                self.pending.popitem(last=False)
            self.pending[token]=(name,revision,monotonic()+900,parsed)
        return {**parsed,"token":token}

    def get(self,name:str,revision:int,token:str)->dict:
        self.clear()
        with self.lock:
            data=self.pending.get(token)
            if not data or data[0]!=name or data[1]!=revision:
                raise HTTPException(409,"预览已过期或档案内容已更新，请重新预览。")
            return data[3]

def commit(p:dict,data:dict,selected:list[int],day:str,replace:bool)->dict:
    if data.get("isSynthetic") and not p["demo"]:
        raise ValueError("此文件标有模拟样例，请切换到演示档案再导入。")
    batch={"id":uid(),"at":stamp(),"source":data["source"],"kind":data["kind"]}
    if data["kind"]=="series":
        batch.update(history.merge_rows(p,data["rows"],replace))
        batch["days"]=len(data["rows"])
    elif data["kind"]=="report":
        if any(i<0 or i>=len(data["markers"]) for i in selected):
            raise ValueError("选择的指标与预览不匹配。")
        chosen=[data["markers"][i] for i in sorted(set(selected))]
        batch["added"]=len(chosen)
        p["reports"].append({"date":day,**batch,"markers":chosen,"text":data["text"],"warnings":data.get("warnings",[])})
    else:
        raise ValueError("这是一张照片，请从照片对照入口存入。")
    p["imports"].append(batch)
    return batch
