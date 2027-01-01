"""One local, transactional SQLite archive. Raw photos are never server files."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import sqlite3
import time
import zlib
from typing import Iterator

from .common import DATA, digest, pack, stamp, today, uid
from .protect import seal, unseal
from .history import checkpoint, event, verified
from .agents.orchestrator import run
from .seed import build_seed

class Conflict(Exception):
    pass

def encode(obj:dict)->bytes:
    return seal(zlib.compress(pack(obj),3))

def decode(data:bytes)->dict:
    return json.loads(zlib.decompress(unseal(data)))

def initial(name:str)->dict:
    demo=name=="demo"
    data={"demo":demo,"revision":0,"shape":{"sex":"female","build":0,"posture":0,"height":None},
          "reports":[],"photos":[],"events":[],"records":[],"sessions":[],"current":None,
          "rows":[],"checkpoints":[],"plans":[],"forecasts":[],"imports":[],"createdAt":stamp()}
    if demo:
        source=build_seed(today())
        data.update(rows=source["rows"],records=source["records"])
        data["plans"].append({"id":uid(),"title":"模拟 · 睡眠与次日疼痛","x":"sleep","y":"pain",
            "lag":1,"days":30,"direction":"negative","createdAt":source["rows"][-32]["date"]+"T10:00:00+08:00",
            "start":source["rows"][-31]["date"],"archived":False})
        for n in source["notes"]:
            note=event(n["text"],n["date"],n["regionId"])
            note["timestamp"]=n["date"]+"T18:00:00+00:00"
            data["events"].append(note)
        for s in source["checkpoints"]:
            checkpoint(data,s["title"],s["regionId"],s["persona"],s["date"])
        data["current"]=run(data,source["notes"][-1]["text"].removeprefix("模拟自述 · "),seed=True)
        data["sessions"].append(data["current"])
    return data

def iso(ts:float)->str:
    return datetime.fromtimestamp(ts,tz=timezone.utc).isoformat()

class Archive:
    def __init__(self,directory:Path=DATA):
        directory.mkdir(exist_ok=True,parents=True)
        self.path=directory/"alter-ego.sqlite3"
        with self.db() as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS profiles (
                name TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload BLOB NOT NULL);
              CREATE TABLE IF NOT EXISTS files (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, data BLOB NOT NULL);
              CREATE TABLE IF NOT EXISTS shares (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, token_digest TEXT UNIQUE NOT NULL,
                created REAL NOT NULL, expires REAL NOT NULL, redacted INTEGER NOT NULL, snapshot BLOB NOT NULL);
            """)
            db.execute("DELETE FROM shares WHERE expires <= ?",(time.time(),))

    @contextmanager
    def db(self)->Iterator[sqlite3.Connection]:
        con=sqlite3.connect(self.path,timeout=8)
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA secure_delete = ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    def load(self,name:str,revision:int|None=None)->dict:
        if name not in ("personal","demo"): raise ValueError("档案不存在。")
        with self.db() as db:
            current=db.execute("SELECT * FROM profiles WHERE name=?",(name,)).fetchone()
            if not current:
                data=initial(name)
                db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?,?)",(name,0,encode(data)))
                current=db.execute("SELECT * FROM profiles WHERE name=?",(name,)).fetchone()
            if revision is not None and current["revision"]!=revision:
                raise Conflict()
            data=decode(current["payload"])
            if data["revision"]!=current["revision"] or data["demo"]!=(name=="demo"):
                raise ValueError("档案标识与版本不符，已停止读取。")
            verified(data)
            return data

    def save(self,name:str,p:dict,*,add_file:tuple|None=None,delete:str|None=None,reset:bool=False,
             grant:dict|None=None,revoke:str|None=None)->None:
        if p["demo"]!=(name=="demo"): raise ValueError("目标档案不符。")
        verified(p)
        expected=p["revision"]
        p["revision"]+=1
        payload=encode(p)
        with self.db() as db:
            # Compare-and-swap prevents lost edits when two tabs race or an import is stale.
            cursor=db.execute("UPDATE profiles SET revision=?,payload=? WHERE name=? AND revision=?",
                              (p["revision"],payload,name,expected))
            if cursor.rowcount!=1:
                raise Conflict()
            if reset:
                db.execute("DELETE FROM files WHERE owner=?",(name,))
                db.execute("DELETE FROM shares WHERE owner=?",(name,))
            if add_file:
                db.execute("INSERT INTO files VALUES(?,?,?)",(add_file[0],name,seal(add_file[1])))
            if delete:
                db.execute("DELETE FROM files WHERE owner=? AND id=?",(name,delete))
            if grant:
                db.execute("INSERT INTO shares VALUES(?,?,?,?,?,?,?)",
                           (grant["id"],name,digest(grant["token"]),grant["created"],grant["expires"],
                            int(grant["snapshot"]["redacted"]),encode(grant["snapshot"])))
            if revoke:
                db.execute("DELETE FROM shares WHERE owner=? AND id=?",(name,revoke))
            db.execute("DELETE FROM shares WHERE expires <= ?",(time.time(),))

    def file(self,name:str,id:str)->bytes:
        with self.db() as db:
            item=db.execute("SELECT data FROM files WHERE owner=? AND id=?",(name,id)).fetchone()
            if not item:
                raise KeyError(id)
            return unseal(item[0])

    def shares(self,name:str)->list:
        with self.db() as db:
            return [{"id":r["id"],"expiresAt":iso(r["expires"]),"createdAt":iso(r["created"]),"redacted":bool(r["redacted"])}
                    for r in db.execute("SELECT * FROM shares WHERE owner=? AND expires>? ORDER BY created DESC",(name,time.time()))]

    def shared(self,token:str)->dict:
        with self.db() as db:
            row=db.execute("SELECT snapshot,expires FROM shares WHERE token_digest=? AND expires>?",
                           (digest(token),time.time())).fetchone()
            if not row: raise KeyError("expired")
            return {"brief":decode(row["snapshot"]),"expiresAt":iso(row["expires"])}

def grant_for(snapshot:dict,minutes:int)->dict:
    now=time.time()
    return {"id":uid(),"token":secrets.token_urlsafe(32),"created":now,"expires":now+minutes*60,"snapshot":snapshot}
