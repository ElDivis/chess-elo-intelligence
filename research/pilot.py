"""Reconcile annual indices and generate a targeted identity discovery report."""
import csv
from decimal import Decimal
import json
from pathlib import Path
import duckdb
from research.query import lit

def main():
    report=Path("build/research")
    data=json.loads((report/"coverage.json").read_text(encoding="utf-8"))
    by_period={r["period"]:r for r in data["periods"]}
    comparisons=[]
    with open("data/annual-index-provisional.csv",newline="",encoding="utf-8") as f:
        for old in csv.DictReader(f):
            date=old["period"]
            actual=by_period.get(date,{}).get("cei100")
            expected=Decimal(old["index"])
            comparisons.append({"period":date,"expected":str(expected),"actual":actual,
                                "matches":actual is not None and Decimal(actual)==expected})
    result={"annual_comparisons":comparisons,"matched":sum(r["matches"] for r in comparisons),
            "total":len(comparisons)}
    (report/"annual-consistency.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="annual_comparisons"}),flush=True)
    # Search all available records, not only the top 1000. These are candidate names, not verified identities.
    root=Path("research-data/raw")
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    files=[root/f["file"] for f in manifest["files"]]
    con=duckdb.connect()
    con.execute("SET threads=2")
    con.execute("SET memory_limit='3GB'")
    con.execute("CREATE VIEW ratings_raw AS SELECT * FROM read_parquet(["+",".join(map(lit,files))+"])")
    q=con.execute("""SELECT fide_id,name,fed,birth_year,min(list_date) AS first_seen,
                    max(list_date) AS last_seen, count(*) AS source_rows,max(rating) AS observed_max
                    FROM ratings_raw
                    WHERE (lower(name) LIKE '%vallejo%' AND lower(name) LIKE '%francisco%')
                       OR (lower(name) LIKE '%illescas%' AND lower(name) LIKE '%miguel%')
                    GROUP BY ALL ORDER BY observed_max DESC NULLS LAST, source_rows DESC LIMIT 100""")
    cols=[d[0] for d in q.description]
    with (report/"pilot-identity-candidates.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f);writer.writerow(cols);writer.writerows(q.fetchall())
    if result["matched"]!=result["total"]:
        raise SystemExit("Annual indices differ: review annual-consistency.json; do not certify new series")

if __name__=="__main__":
    main()
