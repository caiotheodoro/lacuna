# τ²-bench retail fixture provenance schema — preparation only

No upstream τ²-bench bytes are vendored in this wave. This directory defines
what a later authorized fixture must contain before any port-equivalence or
design measurement runs.

Required future files:

- `PROVENANCE.md` — human-readable source record.
- `provenance.json` — machine-readable object with exactly these top-level
  fields:
  - `upstream_url`: `https://github.com/sierra-research/tau2-bench`
  - `release`: `v2.0.0` unless a dated pre-outcome decision changes it
  - `commit`: full lowercase 40-character upstream commit SHA
  - `license_sha256`: SHA-256 of upstream `LICENSE`
  - `files`: object mapping `db.json`, `tasks.json`, `policy.md` and
    `LICENSE` to their lowercase 64-character SHA-256 values
  - `fetched_at`: RFC-3339 UTC timestamp recorded by the fetching agent
  - `fetched_by`: opaque tool/agent identifier, never a human-attestation
    substitute for the hashes
- `gold_replay.json` — output of the separate locked fixture project, with
  `tau2_commit`, input hashes, canonicalization rule, per-task end-state
  hashes, and an exclusion list whose every entry names a task and reason.

The fixture is absent now. Tests must skip measurement assertions with an
explicit missing-input reason. Absence is not equivalence, failure, or a zero
hidden share.
