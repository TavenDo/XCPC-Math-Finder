"""Private local XCPC editor. Python standard library only; localhost access."""
import argparse
import hmac
import json
import re
import secrets
import subprocess
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from html.parser import HTMLParser

from contest_catalog import ROOT, EXCLUDED, legacy_source, lookup_sources, make_contest, read, source_id, write
from problem_catalog import enrich_problem, duplicate_problem, problem_key, split_tags, validate_url, tags_from_primary

CATEGORIES = ["计数问题", "纯数论", "线性代数", "概率与期望", "Ad-hoc", "每日一题"]
DIFFICULTIES = ["Template", "Easy", "Medium", "Hard"]
STATUSES = ["approved", "candidate", "archived"]
PLATFORMS = {"Codeforces","QOJ","Luogu","Nowcoder","AtCoder","HDU","PTA","Other"}
TYPES = {"provincial":"省/市赛","invitational":"邀请赛","regional":"区域赛"}
DATA_FILES = ("math_problems.json", "Math_work.json", "recent_xcpc_contests.json")

class InputError(ValueError): pass

def require(condition, message):
    if not condition: raise InputError(message)

def text(obj, key, default=""):
    value=obj.get(key,default)
    require(isinstance(value,str), f"{key} 必须是文本")
    return value.strip()

def parse_link(raw, mode="problem"):
    raw=raw.strip()
    require(validate_url(raw),"请粘贴完整的 HTTP(S) 链接")
    u=urlsplit(raw)
    host=(u.hostname or "").lower()
    path=u.path.rstrip("/")
    require(not u.username and not u.password and not u.port, "不支持带凭据或端口的链接")
    result={"platform":"","contest_url":"","problem_url":"","problem_id":"","contest_name":""}
    if host in ("codeforces.com","www.codeforces.com"):
        result["platform"]="Codeforces"
        m=re.fullmatch(r"/problemset/problem/(\d+)/([\w]+)",path)
        if m: path=f"/contest/{m[1]}/problem/{m[2]}"
        m=re.fullmatch(r"/(gym|contest)/(\d+)(?:/problem/([A-Za-z0-9]+))?",path)
        require(m,"未识别的 Codeforces 链接")
        kind, cid, idx=m.groups()
        result.update(contest_url=f"https://codeforces.com/{kind}/{cid}",contest_name=f"CF {cid}",problem_id=(idx or "").upper())
        if idx: result["problem_url"]=f"https://codeforces.com/{kind}/{cid}/problem/{idx.upper()}"
    elif host=="qoj.ac":
        result["platform"]="QOJ"
        m=re.fullmatch(r"/contest/(\d+)(?:/problem/(\d+))?",path)
        if m:
            cid,pid=m.groups()
            result.update(contest_url=f"https://qoj.ac/contest/{cid}"+("?" + u.query if u.query and not pid else ""),contest_name=f"QOJ {cid}")
            if pid: result["problem_url"]=f"https://qoj.ac/contest/{cid}/problem/{pid}"
            # Numeric QOJ problem id is not the contest's problem letter.
        else:
            m=re.fullmatch(r"/problem/(\d+)",path)
            require(m and mode=="problem","未识别的 QOJ 比赛链接")
            result.update(contest_url=f"https://qoj.ac/problem/{m[1]}",problem_url=f"https://qoj.ac/problem/{m[1]}",problem_id=m[1],contest_name="QOJ")
    elif host in ("www.luogu.com.cn","luogu.com.cn"):
        result["platform"]="Luogu"
        m=re.fullmatch(r"/problem/([A-Za-z0-9]+)",path)
        if m:
            require(mode=="problem","这是题目链接，不是比赛链接")
            pid=m[1].upper()
            result.update(contest_url=f"https://www.luogu.com.cn/problem/{pid}",problem_url=f"https://www.luogu.com.cn/problem/{pid}",problem_id=pid,contest_name="Luogu")
        else:
            m=re.fullmatch(r"/contest/(\d+)",path)
            require(m,"未识别的洛谷链接")
            result.update(contest_url=f"https://www.luogu.com.cn/contest/{m[1]}",contest_name=f"Luogu {m[1]}")
    elif host=="ac.nowcoder.com":
        m=re.fullmatch(r"/acm/contest/(\d+)(?:/([A-Za-z0-9]+))?",path)
        require(m,"未识别的牛客比赛/题目链接")
        cid,pid=m.groups()
        result.update(platform="Nowcoder",contest_url=f"https://ac.nowcoder.com/acm/contest/{cid}",contest_name=f"Nowcoder {cid}",problem_id=pid or "")
        if pid: result["problem_url"]=f"https://ac.nowcoder.com/acm/contest/{cid}/{pid}"
    elif host=="atcoder.jp":
        m=re.fullmatch(r"/contests/([A-Za-z0-9_-]+)(?:/tasks/([A-Za-z0-9_-]+))?",path)
        require(m,"未识别的 AtCoder 链接")
        cid,pid=m.groups()
        result.update(platform="AtCoder",contest_url=f"https://atcoder.jp/contests/{cid}",contest_name=cid,problem_id=pid or "")
        if pid: result["problem_url"]=f"https://atcoder.jp/contests/{cid}/tasks/{pid}"
    else:
        raise InputError("暂不支持自动识别此平台；可填写手动入口及平台")
    if mode=="contest":
        require(not (result["platform"]=="Codeforces" and "/gym/" not in result["contest_url"]), "国内 XCPC 请使用 Gym 比赛链接")
    return result

def parse_shorthand(raw):
    lines=raw.strip().splitlines()
    require(lines,"请输入链接")
    first=lines.pop(0).strip()
    data={"link":first,"primary":"","tags":{"knowledge":[],"algorithms":[],"thinking":[],"other":[]},"difficulty":"","thinking":""}
    notes=[]
    for line in lines:
        stripped=line.strip()
        if stripped.startswith("#") and stripped[1:].strip() in DIFFICULTIES:
            data["difficulty"]=stripped[1:].strip()
        elif stripped.startswith("@"):
            # @GCD @算法:DP @思维:拆贡献; first unqualified tag becomes primary.
            for item in re.findall(r"@([^@]+)",stripped):
                item=item.strip()
                dim,sep,label=item.partition(":")
                key={"知识":"knowledge","算法":"algorithms","思维":"thinking","其他":"other"}.get(dim)
                if sep and key and label.strip(): data["tags"][key].extend(split_tags(label))
                elif item:
                    if not data["primary"]: data["primary"]=item
                    else:
                        inferred=tags_from_primary(item)
                        for k,values in inferred.items(): data["tags"][k].extend(values)
        else: notes.append(line)
    data["thinking"]="\n".join(notes).strip()
    return data

def normalized_direct(url):
    if not url: return ""
    u=urlsplit(url)
    host=(u.hostname or "").lower()
    if host=="qoj.ac":
        m=re.fullmatch(r"/(?:contest/\d+/)?problem/(\d+)/?",u.path)
        if m: return f"qoj:problem:{m[1]}"
    return (host+u.path.rstrip("/")).lower()

class Store:
    def __init__(self,root=ROOT):
        self.root=Path(root)
    def load(self,name): return read(self.root/name)
    def save(self,name,rows): write(self.root/name,rows)
    def state(self):
        return {"problems":self.load(DATA_FILES[0]),"notes":self.load(DATA_FILES[1]),"contests":self.load(DATA_FILES[2])}
    def resolve(self,raw,mode):
        parsed=parse_link(raw,mode)
        state=self.state()
        sid=source_id(parsed["platform"],parsed["contest_url"])
        contest=lookup_sources(state["contests"]).get(sid)
        if contest:
            parsed.update(contest_name=contest["name"],contest_id=contest["id"],year=contest["year"],series=contest["series"],location=contest["location"],type=contest["type"])
        else: parsed["contest_id"]=None
        if mode=="problem":
            matching=[p for p in state["problems"] if p["platform"]==parsed["platform"] and source_id(p["platform"],p["contest_url"])==sid]
            if not contest and matching: parsed["contest_name"]=matching[0]["contest_name"]
            key=problem_key(parsed["platform"],parsed["contest_url"],parsed["problem_id"]) if parsed["problem_id"] else None
            dupe=next((p for p in state["problems"] if (key and p.get("source_key")==key) or
                       (parsed["problem_url"] and normalized_direct(p.get("problem_url"))==normalized_direct(parsed["problem_url"]))),None)
            if dupe: parsed["existing_id"]=dupe["id"]
            if parsed["platform"]=="QOJ" and not parsed["problem_id"]:
                parsed["warning"]="QOJ 数字题号不等于 A/B/C，请填写比赛题号；已知直达链接会保留。"
        return parsed
    def save_problem(self,obj):
        rows=self.load(DATA_FILES[0])
        notes=self.load(DATA_FILES[1])
        oldid=text(obj,"edit_id")
        old=next((p for p in rows if p["id"]==oldid),None)
        require(not oldid or old,"原题目已不存在")
        platform=text(obj,"platform"); url=text(obj,"contest_url"); pid=text(obj,"problem_id").upper()
        category=text(obj,"category"); primary=text(obj,"subcategory"); diff=text(obj,"difficulty")
        name=text(obj,"contest_name"); status=text(obj,"collection_status","approved")
        require(platform in PLATFORMS and name and validate_url(url) and pid and re.fullmatch(r"[A-Za-z0-9_-]+",pid),"请填写平台、比赛名、有效链接及题号")
        require(not any(ch in name+primary+url for ch in "<>"),"名称和主标签不允许 HTML 标记")
        require(category in CATEGORIES and primary and diff in DIFFICULTIES and status in STATUSES,"请填写大类、主标签、难度及收录状态")
        direct=text(obj,"problem_url")
        require(not direct or validate_url(direct),"题目直达链接无效")
        if (urlsplit(url).hostname or "").lower() in ("codeforces.com","www.codeforces.com","qoj.ac","luogu.com.cn","www.luogu.com.cn","ac.nowcoder.com","atcoder.jp"):
            parsed=parse_link(url,"problem")
            require(parsed["platform"]==platform,"平台和比赛链接不匹配")
            require(not parsed["problem_id"] or parsed["problem_id"].upper()==pid,"链接题号与手动填写题号不一致")
            url=parsed["contest_url"]
            if not direct and parsed["problem_url"]: direct=parsed["problem_url"]
        sid=source_id(platform,url)
        linked=lookup_sources(self.load(DATA_FILES[2])).get(sid)
        # Old ID must stay unchanged even when metadata changes.
        if old: iid=old["id"]
        else:
            rawid=urlsplit(url).path.rstrip("/").split("/")[-1]
            iid=f"{platform}_{rawid}_{pid}"
            if not re.fullmatch(r"[A-Za-z0-9_-]+",iid): iid=f"{platform}_{secrets.token_hex(6)}_{pid}"
            if any(p["id"]==iid for p in rows): iid=f"{platform}_{secrets.token_hex(6)}_{pid}"
        candidate={**(old or {}),"id":iid,"platform":platform,"contest_name":name,"contest_url":url,
                   "problem_id":pid,"category":category,"subcategory":primary,"difficulty":diff,
                   "collection_status":status,"contest_id":linked["id"] if linked else None,"status": (old or {}).get("status",False)}
        # Explicitly allow clearing optional metadata.
        candidate["problem_url"]=direct or None
        if not direct: candidate.pop("problem_url")
        recommendation=obj.get("recommendation")
        candidate["recommendation"]=None
        rating=obj.get("platform_rating")
        require(rating is None or (type(rating) is int and rating>=0),"平台 Rating 必须是非负整数")
        candidate["platform_rating"]=rating
        rawtags=obj.get("tags",{})
        require(isinstance(rawtags,dict),"标签格式错误")
        tags={k:split_tags(text(rawtags,k)) for k in ("knowledge","algorithms","thinking","other")}
        candidate=enrich_problem(candidate,new=not old,extra_tags=tags,title=text(obj,"title"),problem_url=direct,recommendation=recommendation)
        other=[p for p in rows if p["id"]!=oldid]
        dupe=duplicate_problem(other,candidate)
        direct_key=normalized_direct(candidate.get("problem_url"))
        if not dupe and direct_key:
            dupe=next((p for p in other if normalized_direct(p.get("problem_url"))==direct_key),None)
        require(not dupe,f"题目已收录：{dupe['id']}" if dupe else "")
        newrows=[candidate if p["id"]==oldid else p for p in rows] if old else rows+[candidate]
        thought=text(obj,"thinking")
        newnotes=[n for n in notes if n["id"]!=iid]
        if thought: newnotes.append({"id":iid,"thinking":thought})
        # Write both; roll back first file if second write fails.
        self.save(DATA_FILES[0],newrows)
        try: self.save(DATA_FILES[1],newnotes)
        except Exception:
            self.save(DATA_FILES[0],rows)
            raise
        return candidate
    def set_status(self,obj):
        status=text(obj,"status"); iid=text(obj,"id")
        require(status in STATUSES,"无效状态")
        rows=self.load(DATA_FILES[0]); p=next((p for p in rows if p["id"]==iid),None)
        require(p,"未找到题目"); p["collection_status"]=status
        self.save(DATA_FILES[0],rows)
        return p
    def save_contest(self,obj):
        rows=self.load(DATA_FILES[2])
        platform=text(obj,"platform"); url=text(obj,"url"); location=text(obj,"location")
        series=text(obj,"series"); kind=text(obj,"type"); original=text(obj,"name")
        year=obj.get("year"); duration=obj.get("duration"); merge=text(obj,"merge_id")
        require(platform in PLATFORMS and validate_url(url),"请填写受支持的平台和比赛链接")
        require(type(year) is int and 2000<=year<=2100 and series in ("ICPC","CCPC") and kind in TYPES and location,"需确认年、系列、国内赛站和类型")
        require(not any(ch in location+original for ch in "<>"),"比赛名称不允许 HTML 标记")
        require(not EXCLUDED.search(location+" "+original),"不收录网络赛、总决赛等非目标赛事")
        require(type(duration) is int and 0<=duration<=86400,"时长不合法")
        if (urlsplit(url).hostname or "").lower() in ("codeforces.com","www.codeforces.com","qoj.ac","luogu.com.cn","www.luogu.com.cn","ac.nowcoder.com","atcoder.jp"):
            parsed=parse_link(url,"contest")
            require(parsed["platform"]==platform,"平台和比赛链接不匹配")
            url=parsed["contest_url"]
        sid=source_id(platform,url)
        require(sid not in lookup_sources(rows),"该平台比赛链接已经收录")
        date=text(obj,"date")
        try:
            d=datetime.strptime(date,"%Y-%m-%d") if date else datetime(year,1,1)
        except ValueError: raise InputError("日期格式错误")
        if date: require(d.year==year,"比赛日期年份与赛事年份不同")
        source=legacy_source({"id":sid,"platform":platform,"url":url,"name":original or f"{year} {series} {location} {TYPES[kind]}","timestamp":int(d.replace(tzinfo=timezone.utc).timestamp()),"duration":duration})
        source["date_precision"]="day" if date else "year"
        if merge:
            c=next((p for p in rows if p["id"]==merge),None)
            require(c,"关联赛事不存在")
            require((c["year"],c["series"],c["location"])==(year,series,location),"关联赛事的年份、系列、地点不一致")
            require(c["type"] in (kind,"unspecified"),"关联赛事类型不同")
            c["sources"].append(source); c["legacy_ids"]=sorted(set(c.get("legacy_ids",[])+[sid]))
            if c["type"]=="unspecified": c["type"]=kind
        else:
            matches=[c for c in rows if (c["year"],c["series"],c["location"])==(year,series,location)]
            require(not matches or obj.get("confirm_separate") is True,"已有同年同赛站赛事，请选择关联，或确认确实是另一场比赛")
            c=make_contest({"year":year,"series":series,"location":location,"type":kind},[source])
            rows.append(c)
        oldrows=self.load(DATA_FILES[2])
        # Backfill previously added problems of this exact platform competition.
        problems=self.load(DATA_FILES[0])
        touched=False
        for p in problems:
            if source_id(p["platform"],p["contest_url"])==sid and p.get("contest_id")!=c["id"]:
                p["contest_id"]=c["id"]; touched=True
        self.save(DATA_FILES[2],rows)
        if touched:
            try: self.save(DATA_FILES[0],problems)
            except Exception:
                self.save(DATA_FILES[2],oldrows)
                raise
        return c

class TitleParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.in_title=False; self.title=[]; self.in_problem=False; self.problem=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="title": self.in_title=True
        if tag=="div" and attrs.get("class","")=="title": self.in_problem=True
    def handle_endtag(self,tag):
        if tag=="title": self.in_title=False
        if tag=="div" and self.in_problem: self.in_problem=False
    def handle_data(self,data):
        if self.in_title: self.title.append(data)
        if self.in_problem: self.problem.append(data)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def online_title(url,mode):
    # Fetch only re-parsed known HTTPS OJ routes; never follow redirects to arbitrary URLs.
    parsed=parse_link(url,mode)
    target=parsed["problem_url"] if mode=="problem" and parsed["problem_url"] else parsed["contest_url"]
    req=Request(target,headers={"User-Agent":"XCPC-Math-Finder/1.0"})
    with build_opener(NoRedirect).open(req,timeout=5) as response:
        raw=response.read(400_000).decode("utf-8",errors="replace")
    p=TitleParser(); p.feed(raw)
    title=" ".join("".join(p.title).split()); problem=" ".join("".join(p.problem).split())
    if mode=="problem" and problem and parsed["platform"]=="Codeforces":
        return {"title":re.sub(r"^[A-Za-z0-9]+\.\s*","",problem)}
    if mode=="contest" and title.startswith("Dashboard - ") and title.endswith(" - Codeforces"):
        return {"name":title[len("Dashboard - "):-len(" - Codeforces")]}
    if mode=="problem" and parsed["platform"]=="Luogu" and " - 洛谷" in title:
        return {"title":title.split(" - 洛谷")[0]}
    if mode=="contest" and parsed["platform"]=="QOJ" and title.endswith(" - QOJ.ac"):
        name=title[:-len(" - QOJ.ac")]
        if re.search(r"ICPC|CCPC",name,re.I): return {"name":name}
    return {"warning":"未可靠识别网页元数据，请手动补充（可能需要登录）。"}

def git_run(root,args,timeout=15):
    r=subprocess.run(["git",*args],cwd=root,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout)
    if r.returncode: raise InputError((r.stderr or r.stdout or "Git 命令失败").strip())
    return r.stdout.strip()

def git_preview(root):
    status=git_run(root,["status","--short"])
    diff=git_run(root,["diff","--stat","HEAD","--",*DATA_FILES])
    return {"status":status,"diff":diff}

def publish(root):
    # Block when first-stage code or any other tracked/untracked changes are pending.
    status=git_run(root,["status","--porcelain","--untracked-files=all"])
    dirty=[line[3:] for line in status.splitlines() if line.strip()]
    require(all(p in DATA_FILES for p in dirty),"存在非题库改动，请先在 Git 中检查并提交项目代码。")
    ahead=git_run(root,["rev-list","--count","@{upstream}..HEAD"])
    require(ahead=="0","存在未推送提交，请先检查并处理后再发布。")
    if dirty: git_run(root,["commit","--only","-m","Update XCPC catalogue","--",*dirty],30)
    return {"message":git_run(root,["push"],60) or "已发布"}

class Server(HTTPServer):
    def __init__(self,address,store):
        self.store=store
        self.token=secrets.token_urlsafe(32)
        super().__init__(address,Handler)

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(8)
        super().setup()
    def log_message(self, fmt, *args):
        pass
    def valid_host(self):
        return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"
    def authorized(self):
        return self.valid_host() and hmac.compare_digest(self.headers.get("X-XCPC-Token",""),self.server.token)
    def respond(self,status,data,mime="application/json; charset=utf-8"):
        content=json.dumps(data,ensure_ascii=False).encode("utf-8") if mime.startswith("application/json") else data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers(); self.wfile.write(content)
    def do_GET(self):
        if not self.valid_host(): return self.respond(403,{"error":"仅限本机访问"})
        if hmac.compare_digest(self.path,"/session/"+self.server.token):
            page=(ROOT/"admin_ui.html").read_text(encoding="utf-8-sig").replace("__ADMIN_TOKEN__",self.server.token)
            return self.respond(200,page,"text/html; charset=utf-8")
        if not self.authorized(): return self.respond(403,{"error":"会话无效，请重新打开管理端"})
        if self.path=="/api/state":
            try: return self.respond(200,self.server.store.state())
            except Exception as e: return self.respond(500,{"error":str(e)})
        return self.respond(404,{"error":"未找到"})
    def do_POST(self):
        if not self.authorized() or self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}":
            # Drain a bounded request body before closing, avoiding TCP reset on Windows.
            try:
                size=int(self.headers.get("Content-Length",0))
                if 0<size<=200_000: self.rfile.read(size)
            except (ValueError,OSError): pass
            return self.respond(403,{"error":"非本地会话请求"})
        try:
            size=int(self.headers.get("Content-Length",0))
            require(0<size<=200_000 and self.headers.get("Content-Type","").startswith("application/json"),"请求格式错误")
            obj=json.loads(self.rfile.read(size)); require(isinstance(obj,dict),"请求格式错误")
            store=self.server.store
            if self.path=="/api/parse":
                mode=text(obj,"mode"); require(mode in ("problem","contest"),"无效模式")
                if mode=="problem":
                    short=parse_shorthand(text(obj,"raw")); result={**store.resolve(short["link"],mode),"shorthand":short}
                    if short["primary"]:
                        categories={p["category"] for p in store.load(DATA_FILES[0]) if p["subcategory"].lower()==short["primary"].lower()}
                        if len(categories)==1: result["suggested_category"]=categories.pop()
                else: result=store.resolve(text(obj,"raw"),mode)
            elif self.path=="/api/online":
                mode=text(obj,"mode"); require(mode in ("contest","problem"),"无效模式")
                result=online_title(text(obj,"url"),mode)
            elif self.path=="/api/problems/save": result=store.save_problem(obj)
            elif self.path=="/api/problems/status": result=store.set_status(obj)
            elif self.path=="/api/contests/save": result=store.save_contest(obj)
            elif self.path=="/api/git/preview": result=git_preview(store.root)
            elif self.path=="/api/git/publish":
                require(obj.get("confirm") is True,"请先确认发布")
                result=publish(store.root)
            else: return self.respond(404,{"error":"未找到"})
            return self.respond(200,result)
        except (ValueError,KeyError,TypeError) as e: return self.respond(400,{"error":str(e)})
        except Exception as e: return self.respond(500,{"error":str(e)})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    server=Server(("127.0.0.1",args.port),Store())
    url=f"http://127.0.0.1:{server.server_port}/session/{server.token}"
    print("XCPC 私有管理端（会话链接请勿分享）:",url,"\n按 Ctrl+C 停止。")
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()
