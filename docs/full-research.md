# Full research archive — local analytical layer

The pinned independent archive contains 69 Parquet binaries, 283 standard rating lists and 62,312,616 raw source rows through October 2026. A separate verified SQLite ZIP adds November 2026. The December 2026 FIDE publication exists, but its full source is not yet incorporated here.

Run Python 3.12:
```sh
python -m pip install -r requirements-research.txt
python -m research.smoke
python -m research.archive
python -m research.build_top
python -m research.query --sql "SELECT list_date, count(*) FROM ratings_raw GROUP BY 1 ORDER BY 1"
```
Original records, including unrated/duplicate/null fields where present, remain untouched. Parquet is a lossless analytical format. The upstream .bin extension is intentional. The local manifest contains upstream revision, SHA-256 fingerprints and source counts. Data paths are excluded from Git. The workflow reuses a temporary GitHub Actions cache; this is not durable storage or a database service. For durable access keep a local copy or arrange private object storage after reviewing source terms. No bulk player data are published as artifacts.

Top 1000 is a period-local, all-listed candidate ranking, not a global person identity registry. Positive FIDE IDs are preferred, name/federation is a provisional fallback; ties at the cutoff and unresolved conflicts are reported. Pre-official and known supplementary lists (July 1978/1979/1980) are retained but excluded from global index calculation. Other sources remain candidate full, unverified. Historical gaps and unknown activity are not imputed. January 2026 is the fixed baseline; the CEI 100 formula is unchanged. Segment indices use every fifth position within 105–250, 255–500, 505–1000; additional 5–1000 index is diagnostic, not a replacement. A missing rank or conflict affecting the segment blocks its calculation.

The query tool is intended for trusted local SQL; it exposes ratings_raw and top1000 views. Example: 
```sql
SELECT list_date, name, fed, rating, title, birth_year
FROM ratings_raw
WHERE fide_id = 2209390
ORDER BY list_date;
```
This is an illustrative numeric ID filter, not an asserted player identity. For career analysis first audit identity and list completeness; do not assume same-name observations are one person. Query results can be exported to CSV. No results from source rows should be called a certified historical ranking until audited.

Source: https://github.com/ianrastall/fide-db-archive ; https://chessnerd.net/fide-archive.html ; https://ratings.fide.com/download_lists.phtml .

## Memory-bounded execution
The top 1000 calculation now filters to one publication period at a time; per-period Parquet extracts replace annual extracts. Run against a clean output directory when upgrading from the old layout. The verified source cache is saved independently before ranking; it can still expire. A pilot report checks the original 56 annual indices against the expanded engine and discovers candidate identity records for Vallejo and Illescas from the full raw archive. Names are discovery candidates only; no career is linked automatically.
