"""Read the account's own date and unit definitions; never infer arousal from HRV."""
from datetime import date, timedelta
from statistics import median
from ..common import METRICS, METRIC_NAMES

UNITS = {"sleep":"小时","hr":"次/分","hrv":"ms","breathing":"次/分","steps":"步","pain":"/10","stress":"/10","mood":"/10"}

def observe(rows: list[dict], when: str, demo: bool) -> list[dict]:
    row = next((r for r in rows if r["date"] == when), {})
    start = (date.fromisoformat(when) - timedelta(days=14)).isoformat()
    out = []
    for metric in ("sleep","hr","hrv","breathing","pain","stress","mood","steps"):
        value = row.get(metric)
        if value is None:
            continue
        def origin(r):
            return r.get("sources",{}).get(metric,r.get("source","未注明"))
        kind = row.get(metric+"Type","")
        previous = [r[metric] for r in rows if start<=r["date"]<when and r.get(metric) is not None
                    and r.get(metric+"Type","")==kind and origin(r)==origin(row)]
        base = round(median(previous),2) if len(previous)>=4 else None
        name = METRIC_NAMES[metric]
        if metric=="hrv" and kind in ("SDNN","RMSSD"):
            name += " · " + kind
        elif metric=="hr" and kind=="restingHeartRate":
            name = "静息心率"
        report = metric in ("stress","pain","mood") or "自述" in origin(row) or "自评" in origin(row)
        out.append({"key":metric, "label":name, "date":when, "unit":UNITS[metric], "value":value,
                    "source":origin(row),"grade":"self_report" if report else "measured","simulated":demo,
                    "median":base, "n":len(previous), "delta":round(value-base,2) if base is not None else None})
    return out

def comparison(signals:list[dict]) -> str:
    measured = [s for s in signals if s["grade"]=="measured"]
    if not measured:
        return "这一天还没有可并排核对的设备记录。"
    s = measured[0]
    detail = f'{s["date"]} · {s["label"]} {s["value"]:g} {s["unit"]}'
    if s["median"] is not None:
        detail += f'，此前 14 天中 {s["n"]} 天有记录，中位数 {s["median"]:g} {s["unit"]}'
    return detail+"。"
