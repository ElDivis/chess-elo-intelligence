# Historical import — provisional protocol

The importer downloads one independently archived SQLite ZIP per annual target, checks SQLite integrity and publication date, computes local SHA-256 fingerprints, and emits aggregate rank anchors, indexes and diagnostic counts. A computed hash records input identity; it is not independently verified against a publisher manifest yet. No raw databases or individual player records are committed or uploaded as artifacts. Rights and redistribution terms still require review.

Identity candidates: positive FIDE ID where available; otherwise normalized name plus federation within a single period. Multiple same-rating rows may be duplicate sections or distinct people. Name/federation merges affecting the elite are explicitly counted and require source review; no cross-period identity linking is inferred. Conflicting ratings and overlaps between ID-less and ID-bearing groups block a metric when they can affect its top 100.

Two independent populations are reported: all listed rated players and active-only, with separate fixed January 2026 baselines. No active index is produced before July 1999. OlimpBase warns that its player history does not preserve activity indicators before July 1999, although flag columns appeared in older publications. Unknown or conflicting flags can block active-only estimates near the cutoff. Historical flag interpretation is provisional (especially legacy compound flags). Neither series is certified or silently spliced into the other. See official FIDE download format and OlimpBase historical notes.

The published-list fixtures are compared to extracted anchors; mismatches are diagnostic, not silently overridden. Source completeness, historical women's list conventions, activity rules, source provenance and any identity ambiguities remain to be independently audited before editorial publication. The 56 annual targets are not a complete career peak history.

## Additional sensitivity diagnostic

The official FIDE format identifies I and WI as inactive flags, W as woman. Because the archive may encode a blank field as NULL, a third diagnostic population (not_flagged_inactive) includes NULL/blank/W and excludes explicit I/WI only when that period contains observed I/WI flags and is July 1999 or later. Unknown/conflicting codes at the top-100 cutoff block the index. This is not a certified active-only series and does not replace the strict version or the main all-listed series. Each series has its own January 2026 baseline; never splice them.

References: https://ratings.fide.com/download_lists.phtml and https://olimpbase.org/Elo/summary.html .

Each computable metric now includes the three predefined segment means (5–30, 35–60, 65–100) using the existing anchors, as diagnostics only. The workflow logs flag counts and candidate results for independent review.
