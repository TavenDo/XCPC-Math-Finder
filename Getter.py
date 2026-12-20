"""Fetch source listings into a review queue; never overwrite curated contest data.

Usage: python Getter.py [--dry-run] [--source cf|qoj|all]
"""
import argparse
import re
from urllib.parse import urljoin
from contest_catalog import *

# English aliases for the domestic stations already present, plus common new stations.
PLACES = dict(zip(
    "beijing tianjin shanghai chongqing hebei shanxi liaoning jilin heilongjiang jiangsu zhejiang anhui fujian jiangxi shandong henan hubei hunan guangdong hainan sichuan guizhou yunnan shaanxi gansu qinghai guangxi xinjiang hong-kong macao macau taiwan taichung taoyuan taipei hsinchu nanjing hangzhou wuhan chengdu xian shenyang jinan qingdao kunming nanchang shenzhen zhengzhou harbin changchun hefei guilin qinhuangdao xiamen mianyang weihai xuzhou jiaozuo yinchuan nanning urumqi guangzhou changsha fuzhou suzhou ningbo dalian wenzhou lanzhou".split(),
    "北京 天津 上海 重庆 河北 山西 辽宁 吉林 黑龙江 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 海南 四川 贵州 云南 陕西 甘肃 青海 广西 新疆 香港 澳门 澳门 台湾 台中 桃园 台北 新竹 南京 杭州 武汉 成都 西安 沈阳 济南 青岛 昆明 南昌 深圳 郑州 哈尔滨 长春 合肥 桂林 秦皇岛 厦门 绵阳 威海 徐州 焦作 银川 南宁 乌鲁木齐 广州 长沙 福州 苏州 宁波 大连 温州 兰州".split()))
PLACES.update({"xi'an":"西安","hong kong":"香港","taipei-hsinchu":"台北新竹","taipei hsinchu":"台北新竹","inner mongolia":"内蒙古","northeast":"东北"})

def classify_candidate(name, known=False):
    if not re.search(r"\b(?:ICPC|CCPC)\b|(?:ICPC|CCPC)",name,re.I): return None
    # Universal Cup mirrors may contain a legitimate XCPC event; ignore the mirror suffix.
    main=re.split(r"\([^)]*Universal Cup",name,flags=re.I)[0]
    if EXCLUDED.search(main) or re.search(r"EC[- ]?Final|EC[- ]?Online",main,re.I): return None
    year=re.search(r"20\d{2}",main)
    if not year: return None
    series=re.search(r"CCPC|ICPC",main,re.I)[0].upper()
    kind="unspecified"
    for k,pat in [("provincial",r"省赛|省级|市赛|provincial"),("invitational",r"邀请赛|invitational"),("regional",r"区域赛|regional")]:
        if re.search(pat,main,re.I): kind=k; break
    location=None
    for alias,cn in sorted(PLACES.items(),key=lambda x:-len(x[0])):
        if re.search(r"(?<![A-Za-z])"+re.escape(alias)+r"(?![A-Za-z])",main,re.I):
            location=cn; break
    if not location:
        for cn in sorted(set(PLACES.values()),key=lambda x:-len(x)):
            if cn in main: location=cn; break
    # Unknown stations aren't discarded: China-marked or ICPC/CCPC candidates remain reviewable.
    scope="likely_domestic" if location or re.search(r"\bChina\b|中国|CCPC",main,re.I) else "unverified"
    return {"year":int(year[0]),"series":series,"location":location,"type":kind,"scope":scope}

def fetch_cf(session):
    r=session.get("https://codeforces.com/api/contest.list",params={"gym":"true"},timeout=30)
    r.raise_for_status()
    data=r.json()
    if data["status"]!="OK": raise RuntimeError(str(data.get("comment")))
    for c in data["result"]:
        if c.get("phase")!="FINISHED": continue
        yield {"platform":"Codeforces","name":c["name"],"url":f"https://codeforces.com/gym/{c['id']}",
               "timestamp":c.get("startTimeSeconds",0),"duration":c.get("durationSeconds",0)}

def fetch_qoj(session):
    from bs4 import BeautifulSoup
    r=session.get("https://qoj.ac/contests",timeout=30)
    r.raise_for_status()
    soup=BeautifulSoup(r.text,"html.parser")
    if not soup.select('a[href*="/contest/"]'):
        raise RuntimeError("QOJ returned no contest links; login or page layout may have changed")
    for a in soup.select('a[href*="/contest/"]'):
        href=a.get("href","")
        if not re.fullmatch(r"/contest/\d+(?:\?.*)?",href): continue
        name=a.get_text(" ",strip=True)
        if not name: continue
        row=a.find_parent("tr")
        cells=row.find_all("td",recursive=False) if row else []
        duration=0
        timestamp=0
        if len(cells)>=3:
            time_text=cells[1].get_text(" ",strip=True)
            date_match=re.search(r"20\d{2}-\d{2}-\d{2}",time_text)
            if date_match:
                # Keep calendar day; don't infer the listing's timezone.
                timestamp=int(datetime.strptime(date_match[0],"%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
            duration_text=cells[2].get_text(" ",strip=True)
            hours=re.search(r"(\d+)\s*hours?",duration_text,re.I)
            minutes=re.search(r"(\d+)\s*minutes?",duration_text,re.I)
            duration=(int(hours[1])*3600 if hours else 0)+(int(minutes[1])*60 if minutes else 0)
        yield {"platform":"QOJ","name":name,"url":urljoin("https://qoj.ac",href),
               "timestamp":timestamp,"duration":duration}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run",action="store_true")
    parser.add_argument("--source",choices=["cf","qoj","all"],default="all")
    args=parser.parse_args()
    try:
        import requests
        import bs4
    except ImportError:
        parser.exit(1,"Missing dependencies. Run: python -m pip install -r requirements.txt\n")
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    session=requests.Session()
    session.headers["User-Agent"]="XCPC-Math-Finder/2.0 (public contest catalogue)"
    session.mount("https://",HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504])))
    catalog=read(CATALOG)
    review=read(REVIEW)
    known=lookup_sources(catalog)
    candidates={c["id"]:c for c in review["candidates"]}
    errors={}
    seen=set()
    updated=0
    for label,fetch in [("cf",fetch_cf),("qoj",fetch_qoj)]:
        if args.source not in (label,"all"): continue
        try:
            for row in fetch(session):
                sid=source_id(row["platform"],row["url"])
                if sid in seen: continue
                seen.add(sid)
                meta=classify_candidate(row["name"])
                if sid in known:
                    # Preserve curator names and dates; queue observed source metadata for verification.
                    if meta:
                        review.setdefault("observations",{})[sid]={"name":row["name"],**meta,"timestamp":row["timestamp"]}
                    continue
                if not meta: continue
                existing=candidates.get(sid,{})
                if existing.get("decision")=="rejected": continue
                matches=[c["id"] for c in catalog if c["year"]==meta["year"] and c["series"]==meta["series"] and meta["location"] and c["location"]==meta["location"]]
                candidates[sid]={**existing,**row,**meta,"id":sid,"url":row["url"],"possible_matches":matches,"decision":existing.get("decision","pending")}
                updated+=1
        except Exception as exc:
            errors[label]=str(exc)
            print(label,"failed:",exc)
    review["candidates"]=sorted(candidates.values(),key=lambda c:(c["scope"]!="likely_domestic",-c["year"],c["id"]))
    if not args.dry_run: write(REVIEW,review)
    print(f"Seen {len(seen)}, queued/updated {updated}, failures {list(errors)}; catalogue unchanged.")
    return 1 if errors else 0

if __name__=="__main__":
    raise SystemExit(main())
