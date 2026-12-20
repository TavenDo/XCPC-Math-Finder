"""Review the discovery queue. Only explicit approval can change the catalogue.

python ReviewContests.py list
python ReviewContests.py approve QOJ_1234 --type invitational --location 西安
python ReviewContests.py approve QOJ_1234 --merge CF_123456
python ReviewContests.py reject QOJ_1234
python ReviewContests.py confirm CF_123456 --type regional
python ReviewContests.py split CF_123456
"""
import argparse
from contest_catalog import *

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["list","approve","reject","confirm","split"])
    parser.add_argument("id",nargs="?")
    parser.add_argument("--type",choices=["provincial","invitational","regional"])
    parser.add_argument("--location")
    parser.add_argument("--merge",help="attach source to an existing event ID, after checking problem set")
    args=parser.parse_args()
    review=read(REVIEW)
    catalog=read(CATALOG)
    pending=[c for c in review["candidates"] if c.get("decision")=="pending"]
    if args.action=="list":
        for c in pending:
            print(c["id"],c["scope"],c["name"],c["url"],"matches:",",".join(c["possible_matches"]))
        for match in review["matches"]:
            if not match.get("resolved"):
                print("MATCH",match["reason"],",".join(match["contest_ids"]))
        print(f"{len(pending)} pending candidates")
        return
    if args.action in ("confirm","split"):
        c=next((c for c in catalog if c["id"]==args.id and c.get("match_status")=="provisional"),None)
        if not c: parser.error("Unknown provisional contest")
        if args.action=="confirm":
            if not args.type: parser.error("Confirm the event type with --type")
            c["type"]=args.type
            c["match_status"]="confirmed"
        else:
            # Keep old canonical ID on its own source; preserve all other platform IDs.
            meta={k:c[k] for k in ("year","series","location","type")}
            catalog.remove(c)
            catalog.extend(make_contest(meta,[s]) for s in c["sources"])
            problems=read(ROOT/"math_problems.json")
            mapping=lookup_sources(catalog)
            for p in problems:
                linked=mapping.get(source_id(p["platform"],p["contest_url"]))
                p["contest_id"]=linked["id"] if linked else None
            write(ROOT/"math_problems.json",problems)
        for match in review["matches"]:
            if match["contest_ids"]==[args.id]: match["resolved"]=args.action
        write(CATALOG,catalog)
        write(REVIEW,review)
        return
    item=next((c for c in pending if c["id"]==args.id),None)
    if item is None: parser.error("No pending candidate with that ID")
    if args.action=="reject":
        item["decision"]="rejected"
        write(REVIEW,review)
        return
    if item["id"] in lookup_sources(catalog): parser.error("This source is already in the catalogue")
    s=legacy_source({**item,"id":item["id"]})
    if args.merge:
        c=next((c for c in catalog if c["id"]==args.merge),None)
        if c is None: parser.error("Unknown merge target")
        if (c["year"],c["series"])!=(item["year"],item["series"]): parser.error("Year or series mismatch")
        c["sources"].append(s)
        c["legacy_ids"]=sorted(set(c["legacy_ids"]+[s["id"]]))
    else:
        kind=args.type or item["type"]
        location=args.location or item["location"]
        if not location or kind=="unspecified": parser.error("Confirm --location and --type before approving")
        meta={"year":item["year"],"series":item["series"],"location":location,"type":kind}
        c=make_contest(meta,[s])
        catalog.append(c)
    item["decision"]="approved"
    item["contest_id"]=c["id"]
    write(CATALOG,catalog)
    write(REVIEW,review)
    print("Approved:",item["id"],"->",c["id"])

if __name__=="__main__": main()
