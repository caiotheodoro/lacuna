# Draft README migration and claims-split plan

Not integrated in wave 1. The move is deliberately deferred until the stakes,
reproducibility, prior-tools, L2 and study-8 branches land or close, because
those branches change README claims.

Planned deterministic check:

1. Freeze the current `readme_status` claims into
   `tests/fixtures/readme-claims-before-move.json` immediately before the move.
2. Move text verbatim into `docs/STUDY5.md`, `docs/LAYOUT.md`,
   `docs/REPRODUCE.md` and `docs/GUIDE.md` as issue #17 specifies.
3. Split `tests/claims_map.json` entries between `readme_status` and
   `study5_doc` without dropping context/source/path triples.
4. Extend `tests/test_published_claims.py` so the moved numbers are checked
   against the measurement card and mapped to artifact cells in their new
   location.
5. Merge only when the dropped-claim count and ungated-number count are both
   zero.
