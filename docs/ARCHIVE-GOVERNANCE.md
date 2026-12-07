# Raw evidence archive governance, provenance and licensing

This document governs cleaned derivatives of the raw run archives. It does not mutate an
already published evidence object and it does not claim that the current repository has
produced externally verified immutable archives. The verifier is machinery; a first-machine
pass is deterministic structural verification only.

## 1. Immutability is not absolute against law or consent

Scientific immutability does not override privacy, redistribution rights, provider terms,
or a credible safety/legal takedown requirement. If an already-public transcript-bearing
object is impermissible to redistribute, the owner must follow this supersession policy:

1. record the object URI, bytes, SHA-256, publication date and reason for action in a
   dated decision entry;
2. stop or replace redistribution where the hosting service allows it;
3. publish a cleaned derivative or tombstone that carries hashes and provenance but not
   the impermissible content;
4. never rewrite the decision log or pretend the original object did not exist;
5. mark analyses derived from the object with the supersession state and exact artifact
   hashes;
6. distinguish service-imposed takedown, owner supersession and ordinary version replacement.

GitHub release assets are mutable by the account owner. Zenodo is durable but has version
and takedown processes. Neither may be described as absolutely immutable. The exact host
and persistence properties belong in `artifacts/release/evidence-archives.json` when such
a record exists. No such immutable release is claimed now.

## 2. Mixed-content license rule

Apache-2.0 covers repository-authored code, schemas, annotations and synthetic task
material. It does not by itself license provider-generated model reasoning or transcript
text. Every `lacuna.raw-archive/v1` manifest must carry a `license_scope` string making
that distinction explicit. Every model-generated file family in `PROVENANCE.json` carries
one of:

- `licensed`;
- `terms-cited-unresolved`;
- `withheld`;
- `not-present`.

The current default is `terms-cited-unresolved` when transcript text is referenced and
`withheld` when its content is intentionally absent. Unresolved or withheld transcript
content must not be present in a public cleaned archive. References, hashes and metadata
may remain. Hashes establish identity, not semantic auditability; the archive must say so.

## 3. Derivative transformations

The byte source is the original archive. A cleaned archive is a derivative and never
"byte-identical raw evidence". `ARCHIVE-MANIFEST.json` names the source URI, bytes and
SHA-256, every transformation, counts, creator, machine and commit. `SOURCE-SHA256SUMS`
retains original member hashes and `SHA256SUMS` the cleaned member hashes.

Permitted transformations are exact and grammar-aware:

- `drop` members matching an explicit glob, such as AppleDouble `._*` sidecars;
- `redact-json-string` at named JSON Pointer locations, replacing a private home-prefix
  value with `<home>` while preserving valid JSON and recording counts;
- `drop-payload` for unresolved transcript text, retaining a hash/reference record;
- `redact-bytes` only for a named binary media type with before/after hashes and a
  documented reason.

A generic text replacement across a JSON file is not acceptable: it can corrupt escaped
or nested JSON and legitimate data. Transformations must be reversible in accounting
(counts and hashes), not necessarily reversible in content.

## 4. Binary and secret inspection

"Every binary has an extension/hash/size" is not a safety decision. Every payload member
must be classified as text JSON, text JSONL, other UTF-8 text, image, audio/video, compressed
container, executable/binary, or unknown binary. Unknown binary is denied by default.
Binary inspection includes media-type sniffing/extension agreement, metadata inspection,
key-shaped-string scanning over raw bytes, size accounting, and an explicit allow/deny
review decision. Findings are fatal to archive acceptance until resolved. The verifier
itself checks media class, extension agreement and key-shaped bytes and requires the
review decision; extracting embedded metadata is the transformation producer's obligation
and must be attested in that decision.

`scripts/raw_archive_verify.py` implements the first structural layer without importing
lacuna analysis modules: schema shape, unsafe paths, duplicate/non-regular members,
hash membership, transformation rows, provenance classes, unresolved transcript presence,
privacy report status, media classes, JSON/JSONL parseability and key-shaped bytes.
Admission rules a producer must know:

- Canonical paths are tracked across every tar member type. A directory and a regular
  file at one canonical path is a duplicate and fatal, in either order. A cleaned
  archive is flat regular files: explicit directory members are never necessary and are
  fatal, as is any other non-regular member.
- A member whose name ends in `.json` is classified `text/json` only when its bytes parse
  as strict JSON; NaN and Infinity are not JSON. Anything else in a `.json` member is a
  classification mismatch and fatal.
- The key scan uses exactly the key-shape corpus of `scripts/hygiene.py`, which is the
  corpus the Makefile privacy gate greps and `tests/test_hygiene.py` plants. Because
  `PRIVACY-REPORT.json` is producer-supplied, an archive carrying any payload member
  without the report's `independent_key_scan` attestation is fatal even when the
  verifier's own scan finds nothing.
- Transformations are a closed vocabulary: `drop` (glob `pattern`), `redact-json-string`
  (JSON `pointer` plus before/after SHA-256), `drop-payload` (canonical `member` plus
  before SHA-256) and `redact-bytes` (canonical `member`, `media_type`, `reason`,
  before/after SHA-256). Unknown operations, negative or non-integer counts and missing
  required fields are fatal. Every manifest transformation row must bind one-to-one to a
  transform report row carrying the same operation, count and required fields; report
  rows that bind to nothing are as fatal as manifest rows with no report row.
- When `--records` is supplied the comparison is bound to the registered evidence shape:
  `--plan` takes a machine-readable planned-run manifest (a run-name list, or an object
  whose `runs` member is a list or keyed by run name, the `runs-sha256.json` shape) and
  `--exclusions` a machine-readable ledger mapping run names to non-empty evidence
  reasons (or an object with a `not_analysed` member of that shape, the study confirm
  artifact). Integrity/schedule-excluded runs are audit evidence: they must be present
  and reconstructable in the archive, never dropped to make a naive comparison pass.
  Analysed runs must match `records.json` exactly; duplicate record run names, runs that
  are both analysed and excluded, planned runs that are neither, and reconstructable
  archive runs that are neither analysed nor excluded are all fatal.

When raw witness layouts are present, it also reconstructs capture-history tables and
action/union counts through a small stdlib reimplementation of the witness reader/table
builder and compares `tables`, `actions`, `actions_by_plane` and `union_count` by exact
integer equality. Structural admission errors do not abort the read, so this
reconstruction layer also diagnoses raw evidence archives that are not — and are not
claimed to be — cleaned derivatives. That is still first-machine deterministic
verification, not independent scientific replication: independent human review and
second-host execution remain mandatory.

## 5. Independent verification

Independent verification requires both independent implementation review and execution:

1. a second technically competent operator reviews the verifier and transformations;
2. that operator runs the verifier on a second physical host;
3. the signed report names operator identity or accountable pseudonym, host facts, tool
   versions, archive hash, verifier hash and result;
4. the report is committed or deposited beside the archive.

A rerun by the same assistant on the same machine is deterministic rederivation only.
A verifier written by one assistant and merely executed by another person without review
is weaker independence and must be labelled as such.

## 6. Current state

No cleaned study-5/6S/7S public derivative is claimed by this branch. The raw run assets
remain outside the git tree on their existing branches/releases. This branch adds policy
and verifier machinery only. Any future archive that does not satisfy this document is
BLOCKED for public release.
