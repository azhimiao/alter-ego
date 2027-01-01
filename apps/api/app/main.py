"""A private loopback API. Only a scoped snapshot can be read without the owner session."""
from __future__ import annotations

import os
# No hosted tracing, including on workstations that have global LangChain settings.
for env in ("LANGSMITH_TRACING","LANGCHAIN_TRACING","LANGCHAIN_TRACING_V2","LANGSMITH_TRACING_V2"):
    os.environ[env]="false"
for env in ("LANGSMITH_API_KEY","LANGCHAIN_API_KEY"):
    os.environ.pop(env,None)

import hmac
import json
import secrets
import time
from collections import OrderedDict
from datetime import date, timedelta
from pathlib import Path
from threading import Lock
from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI, APIRouter, Response, Request, HTTPException, Depends, UploadFile, Form, File
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import history, models as m, service, speech, ingest
from .common import METRICS, ROOT, DATA, anchors, today, uid, stamp, pack
from .agents import memory, simulator, statistics
from .agents.orchestrator import run
from .agents.safety import urgent_notice
from .protect import ProtectionError
from .repository import Archive, Conflict, grant_for, iso, initial

class LaunchTickets:
    """Loopback handoff from the local process to its own browser tab."""
    def __init__(self):
        self.secret=secrets.token_urlsafe(32)
        self._pending=OrderedDict()
        self.lock=Lock()

    def issue(self)->str:
        with self.lock:
            token=secrets.token_urlsafe(32)
            while len(self._pending)>=6: self._pending.popitem(last=False)
            self._pending[token]=time.monotonic()+180
            return token

    def exchange(self,token:str)->bool:
        with self.lock:
            return self._pending.pop(token,0)>time.monotonic()

def find(items:list[dict],id:str)->dict:
    for item in items:
        if item["id"]==id:
            return item
    raise KeyError(id)

def first_region(output:dict)->str:
    items=output["directorCommand"]["highlightRegionIds"]
    return items[0] if items else ""

def app_factory(directory:Path=DATA, *, static:Path|None=None)->FastAPI:
    tickets=LaunchTickets()
    store=Archive(directory)
    previews=service.StagedImports()

    @asynccontextmanager
    async def lifespan(app):
        async def clear():
            while True:
                await asyncio.sleep(60)
                previews.clear()
                with store.db() as db: db.execute("DELETE FROM shares WHERE expires<=?",(time.time(),))
        task=asyncio.create_task(clear())
        try: yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass

    app=FastAPI(title="ALTER EGO · Local", version="1.0", redoc_url=None,docs_url=None,openapi_url=None,lifespan=lifespan)
    app.state.tickets=tickets
    app.state.store=store
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])

    @app.middleware("http")
    async def local(req:Request,next_handler):
        if req.method not in ("GET","HEAD") and req.headers.get("origin") not in (None,str(req.base_url).rstrip("/")):
            return JSONResponse({"detail":"请从本地应用窗口操作。"},403)
        limit = {"preview":66, "photos":22, "fit-photos":40}.get(req.url.path.rsplit("/",1)[-1],2)*1024*1024
        length=req.headers.get("content-length","0")
        if not length.isdecimal() or int(length)>limit:
            return JSONResponse({"detail":"文件过大，请缩小或分批导入。"},413)
        res=await next_handler(req)
        res.headers["Referrer-Policy"]="no-referrer"
        res.headers["X-Content-Type-Options"]="nosniff"
        res.headers["X-Frame-Options"]="DENY"
        res.headers["Permissions-Policy"]="microphone=(self), camera=(), geolocation=(), xr-spatial-tracking=(self)"
        if req.url.path.startswith("/api/") or req.url.path.endswith(("/","html")):
            res.headers["Cache-Control"]="no-store"
        # Next emits inline hydration data. All model, font, worker and data loads stay local.
        if req.url.path.endswith(("/","html")):
            res.headers["Content-Security-Policy"]=("default-src 'self'; connect-src 'self' blob:; "
                "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' blob:; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self' data:; worker-src 'self' blob:; media-src 'self' blob:; "
                "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'")
        return res

    @app.exception_handler(RequestValidationError)
    async def invalid(req,error):
        return JSONResponse({"detail":"请核对日期、文本长度和数字范围，再试一次。"},422)

    @app.exception_handler(ValueError)
    async def invalid_value(req,error):
        msg=str(error)
        return JSONResponse({"detail":msg if len(msg)<230 and any("\u4e00"<=s<="\u9fff" for s in msg) else "格式或内容无法识别，请检查输入。"},422)

    @app.exception_handler(KeyError)
    async def missing(req,error):
        return JSONResponse({"detail":"记录已不存在，或链接已过期、被撤销。"},404)

    @app.exception_handler(Conflict)
    async def conflict(req,error):
        return JSONResponse({"detail":"档案已在另一处更新。请刷新再保存，你的改动还未写入。"},409)

    @app.exception_handler(ProtectionError)
    async def unreadable(req,error):
        return JSONResponse({"detail":"无法在当前账户打开本地档案。请使用创建它的 Windows 账户，原始文件已保留。"},503)

    @app.get("/api/health")
    def ok():
        return {"status":"ready","version":"1.0"}

    @app.post("/api/unlock")
    def unlock(body:m.Unlock,res:Response):
        if not tickets.exchange(body.ticket): raise HTTPException(401,"启动链接已经使用或过期，请从启动器重新打开。")
        res.set_cookie("ae_owner",tickets.secret,httponly=True,samesite="strict",path="/api/")
        return {"ok":True}

    @app.post("/api/shared")
    def shared(body:m.Unlock):
        return store.shared(body.ticket)

    def owner(req:Request):
        key=req.cookies.get("ae_owner","")
        if not key.isascii() or not hmac.compare_digest(key,tickets.secret):
            raise HTTPException(401,"请从本机 ALTER EGO 启动器打开档案。")

    private=APIRouter(prefix="/api",dependencies=[Depends(owner)])

    @private.get("/sample/{kind}")
    def sample(kind:str):
        filename={"series":"wearable-30d.csv","report":"report.pdf","apple":"apple-health.zip"}[kind]
        return FileResponse(ROOT/"samples"/filename,filename=filename)

    @private.post("/voice")
    async def voice(req:Request):
        content=await req.body()
        if len(content)>speech.MAX_BYTES: raise ValueError("录音不能超过 40 秒。")
        try:
            result=await run_in_threadpool(speech.transcribe,content)
        except RuntimeError:
            raise HTTPException(503,"语音模型暂不可用，可以改用键盘输入。")
        return {"transcript":result}

    @private.get("/{name}/state")
    def status(name:m.Profile):
        return service.dashboard(store.load(name),store.shares(name),speech.status())

    @private.post("/{name}/fit-photos")
    async def fit_photos(name:m.Profile,req:Request,frontBytes:int,consent:bool=False):
        """Transient preview. Two concatenated images never go through a disk upload."""
        if not consent:
            raise ValueError("请先确认同意在本机处理本人着装照片。")
        max_bytes=20*1024*1024
        if not 0<frontBytes<=max_bytes: raise ValueError("请提供一张 20 MiB 以内的正面全身照。")
        raw=bytearray()
        async for chunk in req.stream():
            if len(raw)+len(chunk)>frontBytes+max_bytes:
                raise HTTPException(413,"侧面照片不能超过 20 MiB。")
            raw.extend(chunk)
        if len(raw)<frontBytes: raise ValueError("图片不完整，请重试。")
        from .scan import fit_photos
        return await run_in_threadpool(fit_photos,bytes(raw[:frontBytes]),bytes(raw[frontBytes:]) or None)

    @private.post("/demo/fit-example")
    def fit_example():
        from .scan import fit_photos
        folder=ROOT/"tools"/"scan"
        return fit_photos((folder/"sample-front.png").read_bytes(),(folder/"sample-side.png").read_bytes())

    @private.post("/{name}/appearance")
    def set_shape(name:m.Profile,body:m.Appearance):
        p=store.load(name,body.revision)
        p["shape"]=body.shape.model_dump()
        store.save(name,p)
        return {"revision":p["revision"]}

    @private.post("/{name}/companion/turn")
    def listen(name: m.Profile, body: m.CompanionTurn):
        # No write path here. Even loading the archive requires an opt-in.
        from .agents import companion
        from .common import last_known, METRIC_NAMES

        if notice := companion.safety_notice(body.text):
            return {"notice": notice}
        private_turn = companion.protected_text(body.text)
        context = None
        if body.useContext and not private_turn:
            p = store.load(name)
            recent = last_known(p["rows"], today())
            start = (date.today() - timedelta(days=6)).isoformat()
            readings = []
            for key, unit in (("sleep", "小时"), ("hr", "次/分"), ("hrv", "ms"), ("steps", "步")):
                day = recent["dates"].get(key)
                if not day or day < start:
                    continue
                label = METRIC_NAMES[key]
                if key == "hrv" and recent.get("hrvType", "unspecified") != "unspecified":
                    label += " · " + recent["hrvType"].upper()
                readings.append({"label": label, "value": recent[key], "unit": unit, "date": day,
                                 "source": "演示数据" if p["demo"] else "个人档案"})
            context = {"metrics": readings, "demo": p["demo"]}

        past = [t.model_dump() for t in body.history if not companion.protected_text(t.user)]
        result = companion.respond(body.text, past, mode=body.mode, context=context, sex=body.sex)
        if "notice" in result:
            return {"notice": result["notice"]}
        result["notes"] = [
            item for item in result.get("notes", [])
            if not private_turn and not result.get("noRecord") and item.get("quote")
            and item["quote"] in body.text and item.get("kind") in {"body", "feeling", "context", "need"}
        ]
        if private_turn:
            result.update(noRecord=True, notes=[])
        if context is not None:
            result["metrics"] = context["metrics"]
        return result

    @private.post("/{name}/companion/note")
    def record_reflection(name: m.Profile, body: m.CompanionNote):
        from .agents import companion
        if not body.consent or companion.protected_text(body.text):
            raise ValueError("仅能将你明确同意的文字写入日记。")
        if notice := companion.safety_notice(body.text):
            return {"notice": notice}
        p = store.load(name, body.revision)
        output = run(p, body.text, reference=body.noteDate or today())
        obs = output["observations"]
        if obs["intent"] != "sense":
            # A confirmed personal reflection may lack a symptom. Do not
            # convert an open question or someone else's experience into one.
            p["events"].append({**history.event(body.text, body.noteDate or today(), "", "reflection"),
                                "source": "身心助手 · 本人确认"})
            store.save(name, p)
            return {"journalOnly": True, "revision": p["revision"]}
        entry = history.event(body.text, obs["date"], first_region(output))
        entry.update(sessionId=output["id"], source="身心助手 · 本人确认")
        p["events"].append(entry)
        p["sessions"].append(output)
        p["current"] = output
        store.save(name, p)
        return {**output, "revision": p["revision"]}

    @private.post("/{name}/chat-sense")
    def sense(name:m.Profile,body:m.Sense):
        p=store.load(name,body.revision)
        if notice:=urgent_notice(body.text):
            return {"notice":notice}
        output=run(p,body.text,reference=body.noteDate or today())
        obs=output["observations"]
        if obs["intent"]=="sense":
            e=history.event(body.text,obs["date"],first_region(output))
            e["sessionId"]=output["id"]
            p["events"].append(e)
            p["sessions"].append(output)
            p["current"]=output
            store.save(name,p)
        return {**output,"revision":p["revision"]}

    @private.post("/{name}/confirm-metrics")
    def confirm(name:m.Profile,body:m.MetricConfirmation):
        p=store.load(name,body.revision)
        session=find(p["sessions"],body.token)
        metrics=session["observations"]["metrics"]
        if not any(k in metrics for k in METRICS): raise ValueError("这条记录没有可核对的数值。")
        if any(entry.get("sessionId")==body.token for entry in p["imports"]):
            raise ValueError("这组数值已经确认过了。")
        available = {k for k in METRICS if metrics.get(k) is not None}
        keys = set(body.selectedMetrics) if body.selectedMetrics is not None else available
        if not keys or not keys.issubset(available):
            raise ValueError("请从原话提取的指标中选择要保存的数值。")
        if "pain" in keys and session["observations"]["regionIds"] and not body.globalPain:
            raise ValueError("请确认这项评分适用于全身，局部感受只保留在日记中。")
        selected = {k:metrics[k] for k in keys}
        for k in ("hr","hrv"):
            if k in keys and k+"Type" in metrics:
                selected[k+"Type"]=metrics[k+"Type"]
        delta=history.merge_rows(p,[{"date":body.date,**selected,"source":"日记 · 自述"}],body.replace)
        if not delta["added"]: raise ValueError("这一天已记录这些指标。如要更正，请先允许覆盖。")
        p["imports"].append({"id":uid(),"kind":"note","sessionId":body.token,"at":stamp(),"source":"日记 · 自述",**delta})
        store.save(name,p)
        return delta

    @private.post("/{name}/therapy/override")
    def dispute(name:m.Profile,body:m.Override):
        p=store.load(name,body.revision)
        if notice:=urgent_notice(body.reason): return {"notice":notice}
        old=find(p["sessions"],body.id)
        if not old["alternatives"]:
            raise ValueError("这条记录没有生成回路，无需提交反例。")
        result=run(p,old["mismatches"][0]["subjectiveNarrative"],previous=old,reason=body.reason)
        p["sessions"][p["sessions"].index(old)]=result
        p["current"]=result
        p["events"].append({**history.event(body.reason,today(),first_region(result),"challenge"),"sessionId":body.id})
        store.save(name,p)
        return {**result,"revision":p["revision"]}

    @private.get("/{name}/sessions/{id}")
    def session(name:m.Profile,id:str):
        return find(store.load(name)["sessions"],id)

    @private.post("/{name}/search")
    def search(name:m.Profile,body:m.Recall):
        return memory.retrieve(body.question,store.load(name)["events"],limit=30)

    @private.post("/{name}/checkpoints")
    def seal_memory(name:m.Profile,body:m.Seal):
        p=store.load(name,body.revision)
        service.ensure_region(body.regionId,p)
        item=history.checkpoint(p,body.title,body.regionId,body.persona)
        store.save(name,p)
        return {"id":item["id"],"hash":item["immutableHash"]}

    @private.get("/{name}/checkpoints/{id}")
    def snapshot(name:m.Profile,id:str):
        return find(store.load(name)["checkpoints"],id)

    @private.post("/{name}/checkpoints/{id}/talk")
    def talk(name:m.Profile,id:str,body:m.Recall):
        snap=find(store.load(name)["checkpoints"],id)
        if notice:=urgent_notice(body.question): return {"notice":notice}
        return history.past_reply(snap,body.question)

    @private.get("/{name}/forks/{days}")
    def fork(name:m.Profile,days:int):
        if days not in (14,90): raise ValueError("请选择 14 天或 90 天。")
        return simulator.simulate(store.load(name)["rows"],days)

    @private.post("/{name}/follow")
    def follow(name:m.Profile,body:m.SaveFork):
        p=store.load(name,body.revision)
        service.save_fork(p,body.id,body.days)
        store.save(name,p)
        return {"ok":True}

    @private.post("/{name}/pair")
    def pair(name:m.Profile,body:m.PairQuery):
        return statistics.pair_series(store.load(name)["rows"],body.x,body.y,body.lag)

    @private.post("/{name}/plans")
    def plan(name:m.Profile,body:m.Plan):
        p=store.load(name,body.revision)
        now=stamp()
        start=(date.fromisoformat(now[:10])+timedelta(days=1)).isoformat()
        p["plans"].append({**body.model_dump(exclude={"revision"}),"id":uid(),"archived":False,"createdAt":now,"start":start})
        store.save(name,p)
        return {"ok":True}

    @private.post("/{name}/plans/{id}/archive")
    def archive(name:m.Profile,id:str,body:m.Update):
        p=store.load(name,body.revision)
        find(p["plans"],id)["archived"]=True
        store.save(name,p)
        return {"ok":True}

    @private.post("/{name}/clinical/entries")
    def visit(name:m.Profile,body:m.Visit):
        p=store.load(name,body.revision)
        service.record_visit(p,body)
        store.save(name,p)
        return {"ok":True}

    @private.post("/{name}/clinical/preview")
    def preview_share(name:m.Profile,body:m.ShareOptions):
        return service.make_brief(store.load(name),body)

    @private.post("/{name}/clinical/share")
    def share(name:m.Profile,body:m.Share):
        p=store.load(name,body.revision)
        grant=grant_for(service.make_brief(p,body),body.minutes)
        store.save(name,p,grant=grant)
        return {"id":grant["id"],"token":grant["token"],"expiresAt":iso(grant["expires"])}

    @private.post("/{name}/clinical/revoke/{id}")
    def revoke(name:m.Profile,id:str,body:m.Update):
        p=store.load(name,body.revision)
        store.save(name,p,revoke=id)
        return {"ok":True}

    @private.post("/{name}/imports/preview")
    def preview_upload(name:m.Profile,revision:int=Form(...),file:UploadFile=File(...)):
        store.load(name,revision)
        parsed=ingest.parse_file(file.filename or "",file.file.read(64*1024*1024+1))
        return previews.stage(name,revision,parsed)

    @private.post("/{name}/imports/commit")
    def commit(name:m.Profile,body:m.Commit):
        p=store.load(name,body.revision)
        parsed=previews.get(name,body.revision,body.token)
        batch=service.commit(p,parsed,body.selected,body.date,body.replace)
        store.save(name,p)
        previews.clear(name)
        return batch

    @private.get("/{name}/reports/{id}")
    def report(name:m.Profile,id:str):
        return find(store.load(name)["reports"],id)

    @private.post("/{name}/photos")
    def photo(name:m.Profile,revision:int=Form(...),date:str=Form(...),regionId:str=Form(""),
              consent:bool=Form(False),file:UploadFile=File(...)):
        if not consent: raise ValueError("请先授权保存这张照片。")
        p=store.load(name,revision)
        date=m.DTO.actual_date(date)
        if not date: raise ValueError("请选择照片日期。")
        service.ensure_region(regionId)
        content=ingest.sanitize_photo(file.file.read(20*1024*1024+1))
        id=uid()
        p["photos"].append({"id":id,"date":date,"regionId":regionId,"url":f"/api/{name}/photos/{id}"})
        store.save(name,p,add_file=(id,content))
        return {"id":id}

    @private.get("/{name}/photos/{id}")
    def view_photo(name:m.Profile,id:str):
        return Response(store.file(name,id),media_type="image/jpeg")

    @private.post("/{name}/photos/{id}/remove")
    def remove(name:m.Profile,id:str,body:m.Update):
        p=store.load(name,body.revision)
        p["photos"].remove(find(p["photos"],id))
        store.save(name,p,delete=id)
        return {"ok":True}

    @private.get("/{name}/export")
    def export(name:m.Profile):
        p=store.load(name)
        # Photos are excluded from the structured data export by design.
        p.pop("photos",None)
        return Response(pack(p),media_type="application/json",
                     headers={"Content-Disposition":f'attachment; filename="ALTER-EGO-{name}-{today()}.json"'})

    @private.post("/{name}/reset")
    def reset(name:m.Profile,body:m.Reset):
        if body.confirmation != ("重置演示" if name=="demo" else "清空我的档案"):
            raise ValueError("输入的确认文字不匹配。")
        p=initial(name)
        p["revision"]=body.revision
        store.save(name,p,reset=True)
        previews.clear(name)
        return {"ok":True}

    app.include_router(private)
    if static and static.exists():
        app.mount("/",StaticFiles(directory=str(static),html=True),name="web")
    return app
