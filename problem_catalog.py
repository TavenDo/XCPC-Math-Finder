"""Math problem metadata and legacy-compatible catalogue helpers."""
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote
from contest_catalog import CATALOG, ROOT, lookup_sources, read, source_id, write

PROBLEMS = ROOT / "math_problems.json"
TAG_DIMENSIONS = ("knowledge", "algorithms", "thinking", "other")
ALGORITHM_TAGS = {"DP", "概率DP", "期望DP", "背包", "笛卡尔树", "矩阵快速幂", "二分答案", "DSU", "贪心", "枚举因子"}
THINKING_TAGS = {"拆贡献", "鸽巢原理", "合法方案/全部方案"}
KNOWLEDGE_TAGS = {"组合数学", "GCD", "邻接矩阵", "欧拉函数", "生成函数", "卡特兰数",
                  "拉格朗日插值", "原根与阶", "欧拉反演", "拓展欧拉定理", "裴蜀定理", "乘法逆元"}

def split_tags(text):
    return list(dict.fromkeys(t.strip() for t in re.split(r"[,，;；、\n]", text) if t.strip()))

def tags_from_primary(primary):
    result = {k: [] for k in TAG_DIMENSIONS}
    for tag in split_tags(primary or ""):
        dimension = ("algorithms" if tag in ALGORITHM_TAGS else "thinking" if tag in THINKING_TAGS
                     else "knowledge" if tag in KNOWLEDGE_TAGS else "other")
        result[dimension].append(tag)
    return result

def merge_tags(primary, extra=None):
    """Primary tag is always retained. Explicit dimension overrides automatic categorisation."""
    result = tags_from_primary(primary)
    for k in TAG_DIMENSIONS:
        for tag in (extra or {}).get(k, []):
            if not isinstance(tag,str) or not tag.strip(): continue
            tag=tag.strip()
            for old in TAG_DIMENSIONS:
                if old!=k and tag in result[old]:
                    result[old].remove(tag)
            if tag not in result[k]:
                result[k].append(tag)
    return result

def problem_key(platform, contest_url, problem_id):
    """Stable same-platform identity independent of old internal ID and query views."""
    p = str(problem_id).strip().upper()
    u = urlsplit(contest_url)
    host = (u.hostname or "").lower()
    path = u.path.rstrip("/")
    if host in ("codeforces.com", "www.codeforces.com"):
        m = re.fullmatch(r"/(gym|contest)/(\d+)", path)
        if m: return f"Codeforces:{m[1]}:{m[2]}:{p}"
    if host == "qoj.ac":
        m = re.fullmatch(r"/contest/(\d+)", path)
        if m: return f"QOJ:contest:{m[1]}:{p}"
    if host in ("www.luogu.com.cn", "luogu.com.cn"):
        m = re.fullmatch(r"/problem/([A-Za-z0-9]+)", path)
        if m: return f"Luogu:problem:{m[1].upper()}"
    return f"{source_id(platform, contest_url)}:{p}"

def infer_problem_url(platform, contest_url, problem_id):
    """Only generate direct paths supported by the existing link format."""
    u = urlsplit(contest_url)
    host = (u.hostname or "").lower()
    path = u.path.rstrip("/")
    if host in ("codeforces.com", "www.codeforces.com") and re.fullmatch(r"/(?:gym|contest)/\d+",path):
        if re.fullmatch(r"[A-Za-z0-9]+",problem_id):
            return f"https://codeforces.com{path}/problem/{quote(problem_id.upper())}"
    if host in ("www.luogu.com.cn", "luogu.com.cn") and re.fullmatch(r"/problem/[A-Za-z0-9]+",path):
        return urlunsplit(("https",u.netloc,path,"",""))
    return None

def validate_url(url):
    u=urlsplit(url)
    return u.scheme in ("https","http") and bool(u.hostname) and not any(ch in url for ch in ("'","\"","<",">"," "))

def enrich_problem(problem, *, new=False, extra_tags=None, title=None, problem_url=None, recommendation=None):
    """Keep legacy display fields and internal ID stable; never infer unknown title/rating."""
    p = dict(problem)
    p["source_key"] = problem_key(p["platform"],p["contest_url"],p["problem_id"])
    if title is not None: p["title"] = title.strip() or None
    else: p.setdefault("title",None)
    if problem_url:
        if not validate_url(problem_url): raise ValueError("题目链接必须是有效的 HTTP(S) URL")
        p["problem_url"]=problem_url
    else:
        p.setdefault("problem_url",infer_problem_url(p["platform"],p["contest_url"],p["problem_id"]))
    old_tags=p.get("tags")
    tags=extra_tags if extra_tags is not None else old_tags if isinstance(old_tags,dict) else None
    p["tags"]=merge_tags(p.get("subcategory"),tags)
    # Preserve additional legacy labels even if they weren't the primary tag.
    if isinstance(old_tags,list):
        for tag in old_tags:
            if isinstance(tag,str) and tag and not any(tag in values for values in p["tags"].values()):
                p["tags"]["other"].append(tag)
    p.setdefault("collection_status","approved")
    p.setdefault("platform_rating",None)
    if recommendation is not None:
        if type(recommendation) is not int or not 1<=recommendation<=5: raise ValueError("推荐度应为 1–5")
        p["recommendation"]=recommendation
    else: p.setdefault("recommendation",None)
    p.setdefault("added_at",date.today().isoformat() if new else None)
    # Legacy status was always false and browser progress uses internal id, not this field.
    # Keep it to avoid breaking other consumers.
    return p

def duplicate_problem(problems, candidate):
    return next((p for p in problems if p["id"]==candidate["id"] or
                 (p.get("source_key") or problem_key(p["platform"],p["contest_url"],p["problem_id"]))==candidate["source_key"]),None)

if __name__=="__main__":
    rows=read(PROBLEMS)
    updated=[enrich_problem(p) for p in rows]
    keys=[p["source_key"] for p in updated]
    if len(set(keys))!=len(keys):
        raise SystemExit("Duplicate platform problem keys found, review before migrating")
    write(PROBLEMS,updated)
    print(f"Migrated {len(updated)} problems. Direct links: {sum(bool(p['problem_url']) for p in updated)}")
