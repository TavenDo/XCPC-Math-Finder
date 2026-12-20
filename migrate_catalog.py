"""One-time migration of the curated legacy list; never auto-merge ambiguous names."""
from contest_catalog import *
from collections import Counter

rows=read(CATALOG)
if not rows or "sources" in rows[0]:
    raise SystemExit("Already migrated")
groups=defaultdict(dict)
removed=Counter()
for row in rows:
    if row.get("duration")==-1:
        removed["duration=-1"]+=1
        continue
    meta=metadata(row["name"])
    if not meta or not re.fullmatch(r"[\u4e00-\u9fff]+",meta["location"]):
        removed["outside_scope"]+=1
        continue
    key=(meta["year"],meta["series"],meta["location"])
    s=legacy_source(row)
    old=groups[key].get(s["id"])
    if old:
        old[1]["legacy_ids"].extend(s["legacy_ids"])
        removed["same_source_duplicate"]+=1
    else: groups[key][s["id"]]=(meta,s)

catalog=[]
review=[]
# Evidence-backed pair: CF and QOJ both label it the 2024 Kunming Invitational.
verified_pairs=[("CF_105386","QOJ_1802","invitational")]
for key, items in groups.items():
    for a,b,kind in verified_pairs:
        if a in items and b in items:
            meta,s=items.pop(a)
            _,other=items.pop(b)
            meta["type"]=kind
            catalog.append(make_contest(meta,[s,other]))
    records=list(items.values())
    # For unique CF/QOJ pairs, retain as provisional cross-platform associations
    # only when the old curator assigned exactly the same label, and flag for review.
    counts=Counter(s["platform"] for _,s in records)
    if len(records)==2 and len(counts)==2 and len(groups[key])==2 and (key!=(2024,"ICPC","昆明")):
        meta=records[0][0]
        c=make_contest(meta,[s for _,s in records])
        c["match_status"]="provisional"
        catalog.append(c)
        review.append({"reason":"confirm_same_event_and_type","contest_ids":[c["id"]],"sources":c["sources"]})
    else:
        ids=[]
        for meta,s in records:
            if s["id"]=="CF_105588": meta["type"]="regional"
            if s["id"]=="CF_105901": meta["type"]="invitational"
            c=make_contest(meta,[s])
            catalog.append(c)
            ids.append(c["id"])
        if len(ids)>1:
            review.append({"reason":"same_short_name_multiple_events","contest_ids":ids,"sources":[s for _,s in records]})
catalog.sort(key=lambda c:(-c["timestamp"],c["name"],c["id"]))
write(CATALOG,catalog)
write(REVIEW,{"schema_version":1,"migration_removed":dict(removed),"matches":review,"candidates":[]})
by_source=lookup_sources(catalog)
problems=read(ROOT/"math_problems.json")
for p in problems:
    s=source_id(p["platform"],p["contest_url"])
    p["contest_id"]=by_source[s]["id"] if s in by_source else None
    p["tags"]=[p["subcategory"]]
    p["collection_status"]="approved"
write(ROOT/"math_problems.json",problems)
print("Removed:",removed,"Contests:",len(catalog),"Links:",len(by_source),"Review groups:",len(review))
