"""Local API integration with separate, temporary archives and no physical input."""
from __future__ import annotations

from io import BytesIO
import os
import json
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app_factory
from app.common import ROOT, today, anchors
from app.repository import Archive, Conflict
from app import history

@pytest.fixture()
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("ALTEGO_LLM","off")
    app=app_factory(tmp_path)
    with TestClient(app) as api:
        assert api.get("/api/demo/state").status_code==401
        t=app.state.tickets.issue()
        assert api.post("/api/unlock",json={"ticket":t}).is_success
        assert api.post("/api/unlock",json={"ticket":t}).status_code==401
        yield api

def data(r):
    assert r.is_success,(r.status_code,r.text[:300])
    assert r.headers["cache-control"]=="no-store"
    return r.json()

def test_real_graph_and_counterexample(client):
    api=client
    assert len(data(api.get("/api/demo/state"))["rows"])==180
    assert data(api.get("/api/personal/state"))["rows"]==[]
    note="白天开会时很平静，但晚上左肩发紧"
    answer=data(api.post("/api/personal/chat-sense",json={"text":note,"revision":0}))
    assert len(answer["trace"])==8
    assert answer["directorCommand"]["highlightRegionIds"][0]=="left_shoulder"
    assert answer["directorCommand"]["activeXRayLayer"]=="muscle"
    assert answer["comparable"] is False
    assert all(x["evidenceGrade"]!="measured" for x in answer["updatedNodes"])
    assert answer["interventions"][0]["remaining"]!=answer["interventions"][1]["remaining"]
    assert api.post("/api/personal/chat-sense",json={"text":note,"revision":0}).status_code==409
    result=data(api.post("/api/personal/therapy/override",json={"id":answer["id"],"revision":1,"reason":"没开会也痛，是背包很重"}))
    change=result["challengeHistory"][-1]
    assert change["after"]<change["before"]
    assert result["alternatives"][0]["id"]!=answer["alternatives"][0]["id"]
    assert data(api.get("/api/demo/state"))["revision"]==0
    assert len(data(api.get("/api/personal/state"))["events"])==2

def test_urgent_no_inference_or_mutation(client):
    result=data(client.post("/api/personal/chat-sense",json={"revision":0,"text":"我现在突然胸痛，呼吸困难"}))
    assert "notice" in result and "updatedNodes" not in result
    assert data(client.get("/api/personal/state"))["revision"]==0

def test_seal_and_history_boundary(client):
    api=client
    note="今天胃不舒服，很焦虑"
    data(api.post("/api/personal/chat-sense",json={"text":note,"revision":0}))
    sealed=data(api.post("/api/personal/checkpoints",json={"revision":1,"title":"最初","persona":True}))
    path="/api/personal/checkpoints/"+sealed["id"]
    before=data(api.get(path))
    data(api.post("/api/personal/chat-sense",json={"text":"新事件是跑步和右膝酸痛","revision":2}))
    assert before==data(api.get(path))
    assert "新事件" not in json.dumps(data(api.post(path+"/talk",json={"question":"右膝怎么样"})),ensure_ascii=False)
    assert api.get(path.replace("/personal/","/demo/")).status_code==404
    with pytest.raises(ValueError):
        history.verified({"checkpoints":[{**before,"title":"altered"}]})

def test_snapshot_consent_revision_and_revoke(client):
    api=client
    draft=dict(date=today(),department="甲科",institution="可识别机构",diagnosis="不公开的原文",
               evidenceAtTime=["文字证据"],regionId="left_shoulder",symptomScore=3.5)
    data(api.post("/api/personal/clinical/entries",json={**draft,"revision":0}))
    root=data(api.get("/api/personal/state"))["records"][0]["rootId"]
    data(api.post("/api/personal/clinical/entries",json={**draft,"rootId":root,"revision":1,"diagnosis":"修订原文"}))
    complete=data(api.post("/api/personal/clinical/preview",json={"redacted":False}))
    assert complete["versionCount"]==2 and len(complete["records"])==1
    assert complete["records"][0]["diagnosis"]=="修订原文"
    a=data(api.post("/api/personal/clinical/share",json={"minutes":5,"revision":2}))
    with TestClient(api.app) as visitor:
        assert visitor.get("/api/personal/state").status_code==401
        snapshot=data(visitor.post("/api/shared",json={"ticket":a["token"]}))
        text=json.dumps(snapshot,ensure_ascii=False)
        for value in ("修订原文","可识别机构","文字证据",root):
            assert value not in text
        assert visitor.post("/api/personal/reset",json={"revision":3,"confirmation":"清空我的档案"}).status_code==401
        data(api.post("/api/personal/clinical/revoke/"+a["id"],json={"revision":3}))
        assert visitor.post("/api/shared",json={"ticket":a["token"]}).status_code==404

def test_import_gate_and_metric_source(client):
    api=client
    sample=data(api.post("/api/personal/imports/preview",data={"revision":0},files={"file":("test.csv",(ROOT/"samples/wearable-30d.csv").read_bytes())}))
    commit={"revision":0,"date":today(),"token":sample["token"]}
    assert api.post("/api/personal/imports/commit",json=commit).status_code==422
    assert api.post("/api/demo/imports/commit",json=commit).status_code==409
    note=data(api.post("/api/personal/chat-sense",json={"revision":0,"text":"昨晚睡了6小时，压力4分，疼痛3分"}))
    assert data(api.get("/api/personal/state"))["rows"]==[]
    data(api.post("/api/personal/confirm-metrics",json={"revision":1,"date":today(),"token":note["id"]}))
    row=data(api.get("/api/personal/state"))["rows"][0]
    assert row["sleep"]==6 and "自述" in row["sources"]["sleep"]
    assert api.post("/api/personal/confirm-metrics",json={"revision":2,"date":today(),"token":note["id"]}).status_code==422

def test_photos_are_private_and_removable(client):
    img=Image.new("RGB",(250,200),(40,120,243))
    blob=BytesIO()
    img.save(blob,format="PNG")
    form={"date":today(),"revision":0,"regionId":"heart","consent":"true"}
    pid=data(client.post("/api/personal/photos",data=form,files={"file":("c.png",blob.getvalue())}))["id"]
    url="/api/personal/photos/"+pid
    assert client.get(url).headers["content-type"]=="image/jpeg"
    assert client.get(url.replace("personal","demo")).status_code==404
    data(client.post(url+"/remove",json={"revision":1}))
    assert client.get(url).status_code==404

def test_forks_and_plan(client):
    api=client
    data(api.post("/api/demo/follow",json={"revision":0,"id":"body","days":14}))
    data(api.post("/api/demo/plans",json={"revision":1,"title":"测试","x":"sleep","y":"pain","lag":1,"days":14,"direction":"negative"}))
    p=data(api.get("/api/demo/state"))
    assert p["plans"][0]["result"]["status"]=="scheduled"
    assert p["forecasts"][0]["count"]==0
    sim=data(api.get("/api/demo/forks/90"))
    assert len(sim["forks"])==3 and len(sim["forks"][0]["points"])==90
    assert sim["fit"]["backtestN"]>0

def test_restart_and_reset(tmp_path):
    a=Archive(tmp_path)
    p=a.load("personal")
    old=a.load("personal")
    p["events"].append(history.event("只在这里",today(),""))
    a.save("personal",p)
    with pytest.raises(Conflict): a.save("personal",old)
    b=Archive(tmp_path)
    assert b.load("personal")["events"][0]["text"]=="只在这里"
    assert "只在这里".encode() not in a.path.read_bytes()
