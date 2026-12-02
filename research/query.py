"""Local read-only analytical SQL against the full raw archive and top1000 extracts."""
import argparse
import csv
import json
from pathlib import Path
import sys
import duckdb

def lit(s):
    return "'"+str(s).replace("'","''")+"'"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=Path("research-data"))
    p.add_argument("--sql",required=True,help="A trusted local SELECT query")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    raw=a.directory/"raw"
    manifest=json.loads((raw/"manifest.json").read_text(encoding="utf-8"))
    files=[raw/f["file"] for f in manifest["files"]]
    if not all(f.is_file() for f in files): raise SystemExit("Run research.archive first")
    c=duckdb.connect()
    c.execute("SET threads=4")
    c.execute("SET memory_limit='3GB'")
    c.execute("CREATE VIEW ratings_raw AS SELECT * FROM read_parquet(["+",".join(map(lit,files))+"])")
    top=a.directory/"top1000"
    if top.exists() and list(top.glob("*.parquet")):
        c.execute("CREATE VIEW top1000 AS SELECT * FROM read_parquet("+lit(top/"*.parquet")+")")
    statements=c.extract_statements(a.sql)
    if len(statements)!=1 or statements[0].type!=duckdb.StatementType.SELECT:
        raise SystemExit("Supply one SELECT statement")
    result=c.execute(a.sql)
    stream=a.output.open("w",encoding="utf-8",newline="") if a.output else sys.stdout
    try:
        w=csv.writer(stream);w.writerow([d[0] for d in result.description])
        while batch:=result.fetchmany(10000): w.writerows(batch)
    finally:
        if a.output: stream.close()

if __name__=="__main__":
    main()
