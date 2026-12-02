"""Build period-local top-1000 observations, rank anchors and coverage audit."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import duckdb

PARTIAL={"1978-07","1979-07","1980-07"}
SQL=r"""
WITH raw AS (
 SELECT list_date, line_no, fide_id, name, fed, sex, title, rating, birth_year, birth_date, flag, section,
        lower(trim(regexp_replace(coalesce(name,''),'\s+',' ','g'))) AS nn,
        lower(trim(coalesce(fed,''))) AS nf
 FROM read_parquet(?) WHERE rating_type='standard' AND rating>0
), keyed AS (
 SELECT *, CASE WHEN fide_id>0 THEN 'id:'||fide_id::VARCHAR
                WHEN nn<>'' THEN 'name:'||length(nn)::VARCHAR||':'||nn||':'||nf
                ELSE NULL END AS candidate_id
 FROM raw
), identity_overlaps AS (
 SELECT list_date, nn, nf
 FROM keyed WHERE nn<>'' GROUP BY ALL
 HAVING count(DISTINCT candidate_id)>1 AND count(*) FILTER(WHERE fide_id IS NULL OR fide_id<=0)>0
), marked AS (
 SELECT k.*, o.nn IS NOT NULL AS ambiguous
 FROM keyed k LEFT JOIN identity_overlaps o USING(list_date,nn,nf)
), grouped AS (
 SELECT list_date, candidate_id, min(rating) AS lo, max(rating) AS hi,
        bool_or(ambiguous) AS identity_overlap, count(*) AS source_count,
        count(DISTINCT CASE WHEN nn<>'' THEN nn END) AS names,
        first(fide_id ORDER BY line_no NULLS LAST, name, fed, flag) AS fide_id,
        first(name ORDER BY line_no NULLS LAST, name, fed, flag) AS name,
        first(fed ORDER BY line_no NULLS LAST, name, fed, flag) AS fed,
        first(sex ORDER BY line_no NULLS LAST, name, fed, flag) AS sex,
        first(title ORDER BY line_no NULLS LAST, name, fed, flag) AS title,
        first(birth_year ORDER BY line_no NULLS LAST, name, fed, flag) AS birth_year,
        first(birth_date ORDER BY line_no NULLS LAST, name, fed, flag) AS birth_date,
        first(flag ORDER BY line_no NULLS LAST, name, fed, flag) AS flag,
        count(DISTINCT coalesce(lower(trim(flag)),'')) AS flag_variants
 FROM marked GROUP BY list_date,candidate_id
), good AS (
 SELECT *, row_number() OVER(PARTITION BY list_date ORDER BY hi DESC, candidate_id) AS ordinal,
        rank() OVER(PARTITION BY list_date ORDER BY hi DESC) AS tied_rank,
        count(*) OVER(PARTITION BY list_date) AS eligible
 FROM grouped WHERE candidate_id IS NOT NULL AND lo=hi AND NOT identity_overlap
), problems AS (
 SELECT list_date, max(hi) AS max_conflict_rating,
        count(*) AS conflict_groups
 FROM grouped WHERE candidate_id IS NULL OR lo<>hi OR identity_overlap GROUP BY list_date
)
SELECT g.list_date,g.ordinal,g.tied_rank,g.eligible,g.candidate_id,g.fide_id,g.name,g.fed,g.sex,g.title,
       g.hi AS rating,g.birth_year,g.birth_date,g.flag,g.flag_variants,g.source_count,g.names,
       p.max_conflict_rating,coalesce(p.conflict_groups,0) AS conflict_groups
FROM good g LEFT JOIN problems p USING(list_date)
WHERE g.ordinal<=1001 ORDER BY g.list_date,g.ordinal
"""

def scope(date):
    if date in PARTIAL: return "known_supplement"
    if date<"1971-07": return "pre_official"
    return "candidate_full_unverified"

def metric(anchors, high, low, conflict):
    keys=list(range(low,high+1,5))
    if any(k not in anchors for k in keys):
        return None
    if conflict is not None and conflict>=anchors[high]:
        return None
    return str(sum(Decimal(anchors[k]) for k in keys)/Decimal(len(keys)))

def build(raw, out, report_dir):
    manifest=json.loads((raw/"manifest.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True,exist_ok=True)
    report_dir.mkdir(parents=True,exist_ok=True)
    conn=duckdb.connect()
    conn.execute("SET threads=4")
    conn.execute("SET memory_limit='3GB'")
    coverage=[]
    total=0
    for f in manifest["files"]:
        path=raw/f["file"]
        conn.execute("CREATE OR REPLACE TEMP TABLE top_candidates AS "+SQL,[str(path)])
        dates=conn.execute("SELECT list_date,count(*),max(eligible), min(rating) FILTER(WHERE ordinal<=1000), max(rating) FILTER(WHERE ordinal=1001),max(max_conflict_rating),max(conflict_groups) FROM top_candidates GROUP BY list_date ORDER BY list_date").fetchall()
        found={r[0]:r[1:] for r in dates}
        aa={}
        for date,rk,rating in conn.execute("SELECT list_date,ordinal,rating FROM top_candidates WHERE ordinal<=1000 AND ordinal%5=0").fetchall():
            aa.setdefault(date,{})[rk]=rating
        for item in f["lists"]:
            date=item["date"]
            n,eligible,cutoff,next_rating,conflict,conflicts=found.get(date,(0,0,None,None,None,0))
            sc=scope(date)
            reliable=sc=="candidate_full_unverified" and (conflict is None or cutoff is not None and conflict<cutoff)
            a=aa.get(date,{})
            metrics={label:metric(a,hi,lo,conflict) if sc=="candidate_full_unverified" else None
                     for label,lo,hi in [("cei100",5,100),("rank_105_250",105,250),("rank_255_500",255,500),("rank_505_1000",505,1000),("rank_5_1000",5,1000)]}
            coverage.append({"period":date,"source_rows":item["rows"],"candidate_unique_players":eligible,
               "stored":min(n,1000),"scope":sc,"conflict_groups":conflicts,
               "max_conflict_rating":conflict,"cutoff":cutoff,"tie_at_1000":next_rating is not None and next_rating==cutoff,
               "candidate_rank_usable":reliable,"has_1000":eligible>=1000,**metrics})
            total+=min(n,1000)
        dest=out/(f["file"].replace(".bin",".parquet"))
        conn.execute("COPY (SELECT * FROM top_candidates WHERE ordinal<=1000) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",[str(dest)])
        print(f"Processed {f['file']}: {sum(min(v[0],1000) for v in found.values())} observations",flush=True)
    coverage.sort(key=lambda x:x["period"])
    base=next(r for r in coverage if r["period"]=="2026-01")
    for r in coverage:
        for k in ("cei100","rank_105_250","rank_255_500","rank_505_1000","rank_5_1000"):
            r[k+"_correction"]=str(Decimal(base[k])-Decimal(r[k])) if base[k] is not None and r[k] is not None else None
    report={"status":"provisional","source_rows":manifest["rows"],"source_lists":manifest["lists"],
            "top_observations":total,"periods_with_1000_candidates":sum(r["has_1000"] for r in coverage),
            "candidate_full_periods_with_1000":sum(r["has_1000"] and r["scope"]=="candidate_full_unverified" for r in coverage),
            "periods_with_cei100":sum(r["cei100"] is not None for r in coverage),
            "periods_with_cei1000":sum(r["rank_5_1000"] is not None for r in coverage),
            "periods":coverage}
    (report_dir/"coverage.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    with (report_dir/"all-period-indices.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(coverage[0]));w.writeheader();w.writerows(coverage)
    print(json.dumps({k:v for k,v in report.items() if k!="periods"}),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("research-data/raw"))
    p.add_argument("--top",type=Path,default=Path("research-data/top1000"))
    p.add_argument("--report",type=Path,default=Path("build/research"))
    a=p.parse_args()
    build(a.raw,a.top,a.report)

if __name__=="__main__":
    main()
