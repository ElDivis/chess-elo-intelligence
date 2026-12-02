"""Produce auditable player timelines from all rated records, not just top 1000."""
import argparse
from collections import defaultdict
from datetime import date
from decimal import Decimal
import csv
import json
from pathlib import Path
import re
import unicodedata
import duckdb
from research.query import lit

def normalize(name):
    value=unicodedata.normalize("NFKD",name or "")
    return " ".join(re.sub(r"[^a-z0-9]+"," ", "".join(c for c in value if not unicodedata.combining(c)).casefold()).split())

def match(row,p):
    period,fid,name,fed,rating,birth=row
    if fid==p["id"]:
        return "fide_id"
    if (p.get("historical_name") and period<=p["historical_until"] and
            normalize(name)==p["historical_name"] and fed==p["historical_fed"] and
            (birth is None or birth==int(p["birth_date"][:4]))):
        if fid is None or fid<=0:
            return "documented_historical_name"
        if fid==p.get("historical_id") and period==p.get("historical_id_period"):
            return "documented_historical_id"
    return None

def age_at(period,birth):
    if not birth or len(period)!=7:
        return None
    d=date.fromisoformat(period+"-01"); b=date.fromisoformat(birth)
    return d.year-b.year-((d.month,d.day)<(b.month,b.day))

def timeline(rows,p,coverage,top):
    groups=defaultdict(list)
    for row in rows:
        mode=match(row,p)
        if mode and isinstance(row[4],int) and row[4]>0:
            groups[row[0]].append((row,mode))
    records=[]
    for period,items in sorted(groups.items()):
        ratings={r[4] for r,_ in items}
        modes=sorted({m for _,m in items})
        federations=sorted({r[3] for r,_ in items if r[3]})
        c=coverage.get(period,{})
        base={"period":period,"age":age_at(period,p.get("birth_date")),
              "identity_methods":modes,"source_rows":len(items),"federations":federations,
              "scope":c.get("scope","unknown"),"rating":None,"adjusted":None,"world_rank":None}
        if len(ratings)!=1:
            records.append(dict(base,status="rating_conflict",rating_candidates=sorted(ratings)))
            continue
        r=next(iter(ratings))
        base["rating"]=r
        correction=c.get("cei100_correction")
        if correction is not None:
            base["adjusted"]=float(Decimal(r)+Decimal(correction))
        matches=[t for t in top.get(period,[]) if t[1]==r and
                 (t[0]==p["id"] or (p.get("historical_name") and period<=p["historical_until"]
                    and normalize(t[3])==p["historical_name"] and t[4]==p["historical_fed"]
                    and (t[0] is None or t[0]<=0 or (t[0]==p.get("historical_id") and period==p.get("historical_id_period")))))]
        if len(matches)==1 and c.get("scope")=="candidate_full_unverified" and (c.get("max_conflict_rating") is None or c["max_conflict_rating"]<r):
            base["world_rank"]=matches[0][2]
        records.append(dict(base,status="provisional"))
    return records

def summarize(records,annual):
    valid=[r for r in records if r["status"]=="provisional" and r["scope"]=="candidate_full_unverified"]
    def peak(key):
        eligible=[r for r in valid if r[key] is not None]
        if not eligible:return None
        best=max(r[key] for r in eligible)
        row=next(r for r in eligible if r[key]==best)
        return {"value":best,"period":row["period"],"age":row["age"],"rating":row["rating"]}
    ranks=[r for r in valid if r["world_rank"] is not None]
    annual_rows={int(r["period"][:4]):r for r in valid if r["period"] in annual and r["adjusted"] is not None}
    windows={}
    for n in (3,5,10):
        choices=[]
        for y in sorted(annual_rows):
            if all(y+i in annual_rows for i in range(n)):
                vals=[Decimal(str(annual_rows[y+i]["adjusted"])) for i in range(n)]
                choices.append({"start":y,"end":y+n-1,"mean":float(sum(vals)/n)})
        windows[str(n)]=max(choices,key=lambda w:w["mean"]) if choices else None
    return {"observations":len(valid),"first":valid[0]["period"] if valid else None,
            "last":valid[-1]["period"] if valid else None,"peak_raw":peak("rating"),"peak_adjusted":peak("adjusted"),
            "best_world_rank":min((r["world_rank"] for r in ranks),default=None),
            "best_annual_windows":windows,"conflicts":sum(r["status"]=="rating_conflict" for r in records)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",type=Path,default=Path("research/players.json"))
    parser.add_argument("--directory",type=Path,default=Path("research-data"))
    parser.add_argument("--report",type=Path,default=Path("build/research"))
    a=parser.parse_args()
    players=json.loads(a.registry.read_text(encoding="utf-8"))
    cov=json.loads((a.report/"coverage.json").read_text(encoding="utf-8"))
    coverage={r["period"]:r for r in cov["periods"]}
    raw=a.directory/"raw"
    manifest=json.loads((raw/"manifest.json").read_text(encoding="utf-8"))
    files=[raw/f["file"] for f in manifest["files"]]
    con=duckdb.connect()
    con.execute("SET threads=2")
    con.execute("SET memory_limit='3GB'")
    annual={r["period"] for r in csv.DictReader(open("data/annual-index-provisional.csv",encoding="utf-8"))}
    profiles=[]
    for p in players:
        # Exact FIDE ID is authoritative. Historical fallback is date-bounded and explicitly documented.
        query="SELECT list_date,fide_id,name,fed,rating,birth_year FROM read_parquet(?) WHERE fide_id=?"
        args=[[str(f) for f in files],p["id"]]
        if p.get("historical_name"):
            query+=" OR (list_date<=? AND fed=? AND (fide_id IS NULL OR fide_id<=0 OR fide_id=?))"
            args.extend([p["historical_until"],p["historical_fed"],p["historical_id"]])
        rows=con.execute(query,args).fetchall()
        rankquery="SELECT list_date,fide_id,rating,tied_rank,name,fed FROM read_parquet(?) WHERE fide_id=?"
        rankargs=[str(a.directory/"top1000"/"*.parquet"),p["id"]]
        if p.get("historical_name"):
            rankquery+=" OR (list_date<=? AND fed=? AND (fide_id IS NULL OR fide_id<=0 OR fide_id=?))"
            rankargs.extend([p["historical_until"],p["historical_fed"],p["historical_id"]])
        top=defaultdict(list)
        for period,fid,rating,rank,name,fed in con.execute(rankquery,rankargs).fetchall():
            top[period].append((fid,rating,rank,name,fed))
        records=timeline(rows,p,coverage,top)
        summary=summarize(records,annual)
        profile={"id":p["id"],"name":p["name"],"birth_date":p.get("birth_date"),"identity_source":p.get("identity_source"),"summary":summary,"records":records}
        profiles.append(profile)
        print(json.dumps({"player":p["name"],**summary},ensure_ascii=False),flush=True)
    data={"status":"provisional","population":"all_listed","baseline":"2026-01","profiles":profiles}
    (a.report/"player-comparison.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    fields=["id","player","period","age","rating","adjusted","world_rank","scope","status","identity_methods","federations"]
    with (a.report/"player-comparison.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");writer.writeheader()
        for p in profiles:
            for r in p["records"]:
                writer.writerow(dict(r,id=p["id"],player=p["name"]))
    from research.player_report import render
    (a.report/"player-comparison.html").write_text(render(data),encoding="utf-8")
    if any(p["summary"]["observations"]==0 for p in profiles):
        raise SystemExit("Pilot player missing from source")

if __name__=="__main__":
    main()
