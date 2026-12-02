"""Download and inspect annual SQLite candidates; emit aggregate research data only."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
import zipfile
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import anchors_from_ratings, index, load_anchors

MAX_ZIP = 100 * 1024**2
MAX_DB = 768 * 1024**2
ACTIVITY_START = "1999-07"  # OlimpBase warns that earlier activity flags are unavailable


def norm(value):
    return " ".join(str(value or "").casefold().split())


def flag_state(flag, period):
    if period < ACTIVITY_START:
        return "unknown"
    if flag is None:
        return "unknown"
    flag = norm(flag)
    if flag in ("i", "wi", "iw", "ie", "in", "win"):
        return "inactive"
    if flag in ("", "w"):
        return "active"
    return "unknown"


def inspect_rows(rows, period):
    groups = defaultdict(list)
    identity_pairs = defaultdict(set)
    flags = Counter()
    sections = Counter()
    rejected = Counter()
    source_rows = 0
    for row in rows:
        date, fid, name, fed, rating, flag, section = row
        source_rows += 1
        if str(date) != period:
            raise ValueError(f"Unexpected list_date: {date!r}")
        flags[str(flag)] += 1
        sections[str(section)] += 1
        if type(rating) is not int or rating <= 0:
            rejected["no_positive_integer_rating"] += 1
            continue
        pair = (norm(name), norm(fed))
        if not pair[0] and not (type(fid) is int and fid > 0):
            rejected["missing_identity"] += 1
            key = ("unidentified", source_rows)
        elif type(fid) is int and fid > 0:
            key = ("id", fid)
        else:
            key = ("name_fed", *pair)
        if pair[0]:
            identity_pairs[pair].add(key)
        groups[key].append((rating, flag_state(flag, period), norm(flag)))
    overlap = set()
    for keys in identity_pairs.values():
        if len(keys) > 1 and any(k[0] == "name_fed" for k in keys):
            overlap.update(keys)
    ratings = []
    active = []
    not_flagged = []
    not_flagged_uncertain = []
    conflicts = []
    active_uncertain = []
    provisional_merges = []
    for key, items in groups.items():
        vals = {r for r, _, _ in items}
        high = max(vals)
        if len(vals) != 1 or key in overlap or key[0] == "unidentified":
            conflicts.append(high)
            continue
        ratings.append(high)
        if key[0] == "name_fed" and len(items) > 1:
            provisional_merges.append(high)
        states = {s for _, s, _ in items}
        raw_flags = {f for _, _, f in items}
        # Diagnostic only: a NULL may be a blank original field, or missing data.
        if raw_flags <= {"", "w"}:
            not_flagged.append(high)
        elif not raw_flags <= {"i", "wi"}:
            not_flagged_uncertain.append(high)
        if states == {"active"}:
            active.append(high)
        elif states != {"inactive"}:
            active_uncertain.append(high)

    def metric(values, ambiguous):
        if len(values) < 100:
            return {"status": "insufficient_players", "players": len(values)}
        anchors = anchors_from_ratings(values)
        cutoff = anchors[100]
        if any(v >= cutoff for v in ambiguous):
            return {"status": "unresolved_elite_identity_or_activity", "players": len(values),
                    "cutoff": cutoff, "conflicts_at_cutoff": sum(v >= cutoff for v in ambiguous)}
        subindices = {}
        for label, lo, hi in (("5-30", 5, 30), ("35-60", 35, 60), ("65-100", 65, 100)):
            segment = [v for k, v in anchors.items() if lo <= k <= hi]
            subindices[label] = str(sum(map(Decimal, segment))/Decimal(len(segment)))
        return {"status": "provisional", "players": len(values), "index": str(index(anchors)),
                "anchors": anchors, "subindices": subindices,
                "name_fed_merges_at_cutoff": sum(v >= cutoff for v in provisional_merges)}
    # Require explicit inactivity evidence within the same source, not a calendar assumption alone.
    observed_inactive = sum(n for f, n in flags.items() if norm(f) in {"i", "wi"})
    sensitivity = (metric(not_flagged, conflicts + not_flagged_uncertain)
                   if period >= ACTIVITY_START and observed_inactive
                   else {"status": "inactivity_encoding_not_established"})
    return {"source_rows": source_rows, "rejected": dict(rejected), "flag_counts": dict(flags),
            "explicit_inactive_flag_rows": observed_inactive,
            "not_flagged_inactive": sensitivity,
            "section_counts": dict(sections), "identity_groups": len(groups),
            "duplicate_candidate_rows": sum(len(v)-1 for v in groups.values()),
            "identity_conflicts": len(conflicts),
            "all_listed": metric(ratings, conflicts),
            "active_only": metric(active, conflicts + active_uncertain) if period >= ACTIVITY_START
                           else {"status": "activity_not_documented"}}


def read_db(path, period):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        cols = {r[1] for r in db.execute("PRAGMA table_info(players)")}
        required = {"list_date", "fide_id", "name", "fed", "rating", "flag", "section"}
        if not required <= cols:
            raise ValueError(f"Missing columns: {sorted(required-cols)}")
        rows = db.execute("SELECT list_date,fide_id,name,fed,rating,flag,section FROM players")
        return inspect_rows(rows, period)


def download(url, period, directory):
    parsed = urlsplit(url)
    expected_name = f"fide-standard-{period}.sqlite"
    if parsed.scheme != "https" or parsed.netloc != "github.com" or not parsed.path.startswith(
            "/ianrastall/fide-db-archive/releases/download/") or not parsed.path.endswith("/"+expected_name+".zip"):
        raise ValueError("Unexpected archive URL")
    zipped = directory / "source.zip"
    digest = hashlib.sha256()
    total = 0
    with urlopen(Request(url, headers={"User-Agent": "ChessEloIntelligence/0.2"}), timeout=90) as response, zipped.open("wb") as out:
        while chunk := response.read(1024*1024):
            total += len(chunk)
            if total > MAX_ZIP:
                raise ValueError("ZIP too large")
            out.write(chunk)
            digest.update(chunk)
    db_path = directory / "source.sqlite"
    db_hash = hashlib.sha256()
    with zipfile.ZipFile(zipped) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) != 1 or Path(members[0].filename).name != expected_name:
            raise ValueError("Unexpected ZIP members")
        member = members[0]
        if member.file_size > MAX_DB:
            raise ValueError("SQLite too large")
        with archive.open(member) as src, db_path.open("wb") as dst:
            while chunk := src.read(1024*1024):
                dst.write(chunk)
                db_hash.update(chunk)
    return db_path, {"zip_sha256": digest.hexdigest(), "sqlite_sha256": db_hash.hexdigest(), "zip_bytes": total}


def summarize(results):
    base = next((r for r in results if r["period"] == "2026-01"), {})
    for variant in ("all_listed", "active_only", "not_flagged_inactive"):
        baseline = base.get(variant, {}).get("index")
        for r in results:
            metric = r.get(variant, {})
            if baseline is not None and metric.get("index") is not None:
                metric["correction_to_2026_01"] = str(Decimal(baseline)-Decimal(metric["index"]))
    return {"status": "provisional_not_certified", "periods": results,
            "downloaded": sum("source_rows" in r for r in results),
            "errors": sum("error" in r for r in results),
            "all_listed_indices": sum("index" in r.get("all_listed", {}) for r in results),
            "active_indices": sum("index" in r.get("active_only", {}) for r in results),
            "not_flagged_indices": sum("index" in r.get("not_flagged_inactive", {}) for r in results)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=Path("build/archive_inventory.json"))
    parser.add_argument("--output", type=Path, default=Path("build/historical_audit.json"))
    parser.add_argument("--period", action="append", help="Repeat to limit to pilot periods")
    args = parser.parse_args()
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    results = []
    for item in inventory["periods"]:
        period = item["period"]
        if args.period and period not in args.period:
            continue
        record = {"period": period, "source_status": "candidate_completeness_unverified"}
        try:
            if len(item["candidate_urls"]) != 1:
                raise ValueError("Expected one candidate source")
            url = item["candidate_urls"][0]
            record["source_url"] = url
            with tempfile.TemporaryDirectory() as temp:
                path, hashes = download(url, period, Path(temp))
                record.update(hashes)
                record.update(read_db(path, period))
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
        results.append(record)
        print(json.dumps({"period": period, "rows": record.get("source_rows"),
              "all": record.get("all_listed", {}).get("index"),
              "active": record.get("active_only", {}).get("index"),
              "not_flagged": record.get("not_flagged_inactive", {}).get("index"),
              "active_status": record.get("active_only", {}).get("status"),
              "flag_counts": record.get("flag_counts"),
              "subindices": record.get("all_listed", {}).get("subindices"),
              "error": record.get("error")}), flush=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(summarize(results), indent=2)+"\n", encoding="utf-8")
    if not results:
        raise SystemExit("No requested periods discovered")
    report = summarize(results)
    fixtures, _ = load_anchors(Path(__file__).resolve().parents[1] / "data/reference_anchors.csv")
    checks = []
    for r in results:
        if r["period"] not in fixtures:
            continue
        expected = fixtures[r["period"]]
        for variant in ("all_listed", "active_only", "not_flagged_inactive"):
            actual = r.get(variant, {}).get("anchors", {})
            if actual:
                checks.append({"period": r["period"], "variant": variant,
                               "fixture_index": str(index(expected)),
                               "archive_index": r[variant]["index"],
                               "differing_positions": [k for k in expected if expected[k] != actual[k]]})
    report["fixture_comparison"] = checks
    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "periods"}), flush=True)
    if report["errors"]:
        raise SystemExit("Some imports failed; inspect audit artifact")


if __name__ == "__main__":
    main()
