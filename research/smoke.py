"""Exercise the actual query and ranking implementation using synthetic data."""
from pathlib import Path
import tempfile
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from research.archive import SCHEMA
from research.build_top import SQL, metric, scope

def main():
    records=[]
    for i in range(1,1102):
        records.append(dict(list_date="2026-01",line_no=i,fide_id=i,name=f"Player {i}",fed="ESP",rating=3001-i,rating_type="standard",source_db="test"))
    records.append(records[0].copy())
    records.append(dict(records[0],list_date="2025-01",rating=3500))
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"test.bin"
        pq.write_table(pa.Table.from_pylist(records,schema=SCHEMA),path)
        c=duckdb.connect()
        c.execute("CREATE TEMP TABLE candidates AS "+SQL,[str(path),"2026-01"])
        assert c.execute("SELECT count(*) FROM candidates").fetchone()[0]==1001
        assert c.execute("SELECT source_count FROM candidates WHERE ordinal=1").fetchone()[0]==2
        assert c.execute("SELECT rating FROM candidates WHERE ordinal=1000").fetchone()[0]==2001
        anchors=dict(c.execute("SELECT ordinal,rating FROM candidates WHERE ordinal<=1000 AND ordinal%5=0").fetchall())
        assert metric(anchors,100,5,None)=="2948.5"
        assert metric(anchors,100,5,3000) is None
        assert scope("1978-07")=="known_supplement"
        print("Research smoke tests passed")
if __name__=="__main__": main()
