"""Paths and cross-platform, JSON-safe primitives."""
from __future__ import annotations
from datetime import date, datetime, timezone
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[3]
SHARED = ROOT / "packages" / "shared-schema"
RUNTIME = ROOT / "runtime"
DATA = Path(os.environ.get("ALTER_EGO_DATA", ROOT / "data")).resolve()
METRICS = ("hr", "hrv", "sleep", "stress", "pain", "steps", "mood", "breathing")
METRIC_NAMES = dict(zip(METRICS, ("心率", "HRV", "总睡眠", "压力自评", "全身疼痛自评", "步数", "积极情绪自评", "呼吸频率")))

def stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")

def today() -> str:
    return date.today().isoformat()

def uid() -> str:
    return secrets.token_hex(12)

def pack(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def digest(data: object) -> str:
    return hashlib.sha256(pack(data)).hexdigest()

@lru_cache(maxsize=1)
def anchors() -> dict:
    source = SHARED / "anchors.json"
    out = json.loads(source.read_text(encoding="utf-8-sig"))
    for filename in ("nerves.json", "extensions.json"):
        neuro = SHARED / filename
        if neuro.exists():
            out.update({a["key"]: a for a in json.loads(neuro.read_text(encoding="utf-8-sig"))})
    return out

def anchor(key: str, sex: str) -> dict | None:
    item = anchors().get(key)
    if not item or not item.get(sex):
        return None
    return {"regionId": key, "label": item["label"], "position": item[sex], "recommendedLayer": item["layer"]}

def last_known(rows: list[dict], day: str | None = None) -> dict:
    result = {"dates": {}, "sources": {}}
    for row in reversed(rows):
        if day and row["date"] > day:
            continue
        for key in METRICS:
            if key not in result and row.get(key) is not None:
                result[key] = row[key]
                result["dates"][key] = row["date"]
                result["sources"][key] = row.get("sources", {}).get(key, row.get("source", "来源未标记"))
                if key in ("hr", "hrv"):
                    result[key+"Type"] = row.get(key+"Type", "unspecified")
        if len(result["dates"]) == len(METRICS):
            break
    return result
