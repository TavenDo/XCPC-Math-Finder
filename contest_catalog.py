"""Shared contest catalogue schema and migration helpers."""
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "recent_xcpc_contests.json"
REVIEW = ROOT / "contest_review.json"
PROVINCES = set("北京 天津 上海 重庆 河北 山西 辽宁 吉林 黑龙江 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 海南 四川 贵州 云南 陕西 甘肃 青海 内蒙古 广西 西藏 宁夏 新疆 台湾 香港 澳门 东北".split())
EXCLUDED = re.compile(r"\b(?:WF|world finals?|finals?|online|qualif\w*|women|girls|vocational)\b|网络|预选|总决赛|决赛|女生|高职", re.I)

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def write(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def source_id(platform, url):
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    path = u.path.rstrip("/")
    match = re.fullmatch(r"/gym/(\d+)", path) if host == "codeforces.com" else None
    if match: return "CF_" + match[1]
    match = re.fullmatch(r"/contest/(\d+)", path) if host == "qoj.ac" else None
    if match: return "QOJ_" + match[1]
    return platform + ":" + host + path + ("?" + u.query if u.query else "")

def canonical_url(url):
    u = urlsplit(url)
    # Only remove query strings known to be view parameters, never arbitrary OJ IDs.
    if u.hostname in {"codeforces.com", "qoj.ac"}:
        return urlunsplit(("https", u.netloc, u.path.rstrip("/"), "", ""))
    return urlunsplit((u.scheme, u.netloc, u.path.rstrip("/"), u.query, ""))

def metadata(name):
    m = re.search(r"(20\d{2})\s*(ICPC|CCPC|IC|CC)\s*(.+)", name, re.I)
    if not m: return None
    year, series, place = m.groups()
    series = {"IC":"ICPC","CC":"CCPC"}.get(series.upper(),series.upper())
    place = place.strip()
    if EXCLUDED.search(place): return None
    if re.fullmatch(r"EC",place,re.I): return None
    kind = "unspecified"
    if re.search(r"省赛|省级|市赛|provincial",place,re.I): kind = "provincial"
    elif re.search(r"邀请赛|invitational",place,re.I): kind = "invitational"
    elif re.search(r"区域赛|regional",place,re.I): kind = "regional"
    place = re.sub(r"省赛|省级|市赛|邀请赛|区域赛|provincial|invitational|regional","",place,flags=re.I).strip()
    return {"year":int(year),"series":series,"location":place,"type":kind}

def legacy_source(row):
    url = row["url"]
    t = row.get("timestamp") or 0
    date = datetime.fromtimestamp(t, timezone.utc) if t else None
    return {"id":source_id(row["platform"],url),"platform":row["platform"],"url":url,
            "original_name":row["name"],"timestamp":t,"duration":row.get("duration",0),
            "date_precision":"unknown" if not date else "year" if date.month==date.day==1 and date.hour==date.minute==date.second==0 else "day",
            "legacy_ids":[row["id"]]}

def make_contest(meta, sources):
    sources = sorted(sources,key=lambda s:(s["platform"]!="Codeforces",s["id"]))
    preferred = sources[0]
    precise = next((s for s in sources if s["date_precision"]=="day"),preferred)
    return {"id":preferred["id"],"name":f'{meta["year"]} {meta["series"]} {meta["location"]}',
            **meta,"timestamp":precise["timestamp"],"date_precision":precise["date_precision"],
            "duration":preferred["duration"],"sources":sources,
            "legacy_ids":sorted({a for s in sources for a in [s["id"],*s["legacy_ids"]]})}

def lookup_sources(contests):
    return {s["id"]:c for c in contests for s in c["sources"]}

def add_manual(contests, row):
    meta = metadata(row["name"])
    if not meta: raise ValueError("请填写年份、ICPC/CCPC、国内赛站及赛事类型；不收录网络赛、总决赛等")
    source = legacy_source(row)
    if source["id"] in lookup_sources(contests): raise ValueError("该平台链接已收录")
    contests.append(make_contest(meta,[source]))
    return contests[-1]
