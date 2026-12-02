# Chess Elo Intelligence — Divis TV

Historical chess rating intelligence, cross-era Elo normalization and player analytics.

**Status: research prototype v0.1.1.** Historical rankings are not yet certified.

## Method
Mean of ordinal positions 5, 10, 15, ..., 100 (20 equal weights). Adjusted Elo = original Elo + January 2026 index − period index. The index measures relative distance from a changing elite, not absolute playing strength or pure inflation. Ties occupy consecutive ordinal slots. Never interpolate missing anchors. See [methodology](docs/methodology.md).

## Run locally
Python 3.10+, no external dependencies.

```sh
python engine.py
python -m unittest discover -s tests -v
python scripts/archive_inventory.py
```

The two reference periods are preliminary transcription controls, not audited historical results. The inventory discovers links for 56 annual targets; discovery alone does not certify completeness.

## Roadmap
1. Audit source availability, dates, licenses, checksums and schemas.
2. Import annual lists and then every complete intermediate list.
3. Curate identity, rating, federation, birth information and activity with source provenance.
4. Calculate indices and sensitivity; verify historical player comparisons.
5. Build the bilingual historical dashboard and editorial exports.

Sources: [OlimpBase](https://www.olimpbase.org/Elo/summary.html), [FIDE](https://ratings.fide.com/download_lists.phtml), [Chess Nerd archive](https://chessnerd.net/fide-archive.html). Do not commit raw databases or republish third-party data without checking terms.
