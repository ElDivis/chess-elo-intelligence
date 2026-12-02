"""Discover annual source links; this is an inventory, not a certified dataset."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

SOURCE = "https://chessnerd.net/fide-archive.html"
TARGETS = ["1971-07", "1972-07", "1973-07", "1974-05"] + [
    f"{year}-01" for year in range(1975, 2027)
]
PATTERN = re.compile(r"/fide-standard-(\d{4}-\d{2})\.sqlite\.zip$")


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if not href:
            return
        url = urljoin(SOURCE, href)
        parsed = urlsplit(url)
        match = PATTERN.search(parsed.path)
        if (match and parsed.scheme == "https" and parsed.netloc == "github.com"
                and parsed.path.startswith("/ianrastall/fide-db-archive/releases/download/")):
            self.links.setdefault(match.group(1), set()).add(url)


def inventory(html):
    parser = LinkParser()
    parser.feed(html)
    rows = []
    for period in TARGETS:
        urls = sorted(parser.links.get(period, set()))
        rows.append({"period": period, "candidate_urls": urls,
                     "status": "discovered_unverified" if len(urls) == 1 else
                     "ambiguous" if urls else "missing"})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("build/archive_inventory.json"))
    p.add_argument("--html", type=Path, help="Optional saved archive page for reproducibility")
    args = p.parse_args()
    if args.html:
        raw = args.html.read_bytes()
    else:
        with urlopen(Request(SOURCE, headers={"User-Agent": "ChessEloIntelligence/0.1"}), timeout=45) as r:
            raw = r.read(10_000_001)
    if len(raw) > 10_000_000:
        raise ValueError("Unexpected archive page size")
    rows = inventory(raw.decode("utf-8"))
    counts = {s: sum(r["status"] == s for r in rows) for s in ("discovered_unverified", "ambiguous", "missing")}
    result = {"source": SOURCE, "generated_utc": datetime.now(timezone.utc).isoformat(),
              "html_sha256": hashlib.sha256(raw).hexdigest(),
              "targets": len(TARGETS), "counts": counts, "periods": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts))
    if counts["discovered_unverified"] == 0:
        raise SystemExit("No archive links discovered; inspect archive format.")


if __name__ == "__main__":
    main()
