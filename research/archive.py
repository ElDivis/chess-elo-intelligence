"""Download the pinned archive and verified November supplement. Keep all original fields."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.request import Request, urlopen
import zipfile
import pyarrow as pa
import pyarrow.parquet as pq

PIN = "e1119655081c72f6eea95c17bb7f62c7f324ad89"
ROOT = f"https://raw.githubusercontent.com/ianrastall/fide-db-archive/{PIN}/data/"
NOV_URL = "https://github.com/ianrastall/fide-db-archive/releases/download/standard-sqlite-2026-11-monthly/fide-standard-2026-11.sqlite.zip"
NOV_SHA = "a1a195799297fc80e3574b719a9b6742bae5191fdfc4f65f7e02401381f952cd"
COLUMNS = "list_date line_no rank rank_note fide_id name fed sex title w_title o_title foa_title title_raw rating change games k birth_year birth_date birth_raw flag section".split()
INTS = set("line_no rank fide_id rating change games k birth_year".split())
SCHEMA = pa.schema([(k, pa.int64() if k in INTS else pa.string()) for k in COLUMNS+["rating_type","source_db"]])

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def fetch(url, path, expected=None, max_bytes=110_000_000):
    if path.exists() and expected and sha(path) == expected:
        return
    tmp = path.with_suffix(path.suffix+".part")
    try:
        h = hashlib.sha256()
        size = 0
        with urlopen(Request(url, headers={"User-Agent":"ChessEloIntelligence/0.3"}), timeout=120) as r, tmp.open("wb") as w:
            while chunk := r.read(1024*1024):
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError(f"Size limit exceeded: {path.name}")
                h.update(chunk)
                w.write(chunk)
        if expected and h.hexdigest() != expected:
            raise ValueError(f"SHA256 mismatch: {path.name}")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def get_binary(entry, directory):
    name = entry["file"]
    if not re.fullmatch(r"fide-\d{4}(?:-\d{2})?\.bin", name):
        raise ValueError("Invalid archive filename")
    path = directory / name
    fetch(ROOT+name, path, entry["sha256"])
    pf = pq.ParquetFile(path)
    if pf.metadata.num_rows != entry["rows"] or not pf.schema_arrow.equals(SCHEMA, check_metadata=False):
        raise ValueError(f"Schema or count mismatch: {name}")
    print(f"Verified {name}: {entry['rows']} rows", flush=True)
    return {"file":name,"rows":entry["rows"],"sha256":entry["sha256"],
            "lists":[{"date":l["list_date"],"rows":l["rows"],"source_db":l["source_db"]} for l in entry["lists"]]}

def november(directory):
    zpath = directory / "november-source.zip"
    fetch(NOV_URL,zpath,NOV_SHA)
    target = directory / "fide-2026-11.bin"
    with tempfile.TemporaryDirectory() as temp:
        dbpath = Path(temp)/"nov.sqlite"
        with zipfile.ZipFile(zpath) as z:
            members = [m for m in z.infolist() if not m.is_dir()]
            if len(members)!=1 or Path(members[0].filename).name!="fide-standard-2026-11.sqlite" or members[0].file_size>800_000_000:
                raise ValueError("Unexpected November ZIP")
            with z.open(members[0]) as src, dbpath.open("wb") as dst:
                while chunk:=src.read(1024*1024):
                    dst.write(chunk)
        tmp = target.with_suffix(".part")
        try:
            with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
                    raise ValueError("November SQLite integrity check failed")
                count = db.execute("SELECT COUNT(*) FROM players").fetchone()[0]
                cur = db.execute("SELECT "+",".join('"'+c+'"' for c in COLUMNS)+" FROM players")
                with pq.ParquetWriter(tmp,SCHEMA,compression="zstd") as writer:
                    while batch:=cur.fetchmany(25000):
                        if any(row[0]!="2026-11" for row in batch):
                            raise ValueError("November date mismatch")
                        cols=list(zip(*batch))
                        arrays=[pa.array(cols[i],type=SCHEMA.field(i).type) for i in range(len(COLUMNS))]
                        arrays.extend([pa.array(["standard"]*len(batch)),pa.array(["fide-standard-2026-11.sqlite"]*len(batch))])
                        writer.write_table(pa.Table.from_arrays(arrays,schema=SCHEMA))
            if pq.ParquetFile(tmp).metadata.num_rows!=count:
                raise ValueError("November Parquet row count mismatch")
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
    print(f"Verified November 2026: {count} rows",flush=True)
    return {"file":target.name,"rows":count,"sha256":sha(target),
            "source_zip_sha256":NOV_SHA,"source_url":NOV_URL,
            "lists":[{"date":"2026-11","rows":count,"source_db":"fide-standard-2026-11.sqlite"}]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,default=Path("research-data/raw"))
    p.add_argument("--workers",type=int,default=4)
    args=p.parse_args()
    args.directory.mkdir(parents=True,exist_ok=True)
    manifest_path=args.directory/"upstream-inventory.json"
    fetch(ROOT+"inventory.json",manifest_path,max_bytes=5_000_000)
    inventory=json.loads(manifest_path.read_text(encoding="utf-8"))
    if inventory["format_version"]!=1 or len(inventory["files"])!=69:
        raise ValueError("Unexpected pinned manifest")
    with ThreadPoolExecutor(max_workers=max(1,min(8,args.workers))) as ex:
        records=list(ex.map(lambda entry:get_binary(entry,args.directory),inventory["files"]))
    if sum(f["rows"] for f in records)!=62_312_616:
        raise ValueError("Unexpected pinned row total")
    records.append(november(args.directory))
    manifest={"upstream_commit":PIN,"files":records,"rows":sum(f["rows"] for f in records),
              "lists":sum(len(f["lists"]) for f in records)}
    (args.directory/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in manifest.items() if k!="files"}),flush=True)

if __name__=="__main__":
    main()
