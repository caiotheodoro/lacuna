# Repeated evidence under the tree-size limit (D274)

`tests/fixtures/repro/repeat_evidence_tree_design.json` is the byte-budget rehearsal;
`make repeat-evidence-tree-design` writes it and `make repeat-evidence-tree-design-check`
compares it. Figures live there, not here. The committed report it measures is only a size
proxy, not the missing first attempt.

The only compression adopted in this lane is lossless compact serialization of the
generated owner-decision-packet JSON: the parsed object is unchanged, no field is dropped,
and no raw scientific artifact is compacted.

The sound long-term representation is an in-tree, reproducible agreement packet with every
full payload content-addressed outside the tree. The packet names both SHA-256s and byte
counts and preserves the comparison's agreements, differences, absent fields and load
disclosure. An external reference is an index, never evidence by itself; it cannot make
`repeated` or `repeated-agree` true in the tree.

A checksummed xz/base64 JSON envelope is sound in principle but opaque to review and does
not scale to many attempts. Evidence expiration is never automatic. Any expiry or exclusion
needs an owner decision and a machine-readable tombstone or exclusion record with path,
bytes, SHA-256, last containing commit or external locator, reason and reversal path. Tests
must use synthetic fixtures rather than expired evidence. Git history makes expiry from the
tip reversible.

This lane deletes, expires and excludes nothing; does not move `MAX_TREE_BYTES`; does not
weaken a gate; and does not decide the owner's question.
