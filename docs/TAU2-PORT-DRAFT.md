# τ²-bench retail port — pre-asset protocol draft

This is a draft outside every frozen registration. No upstream source, data,
license text or gold replay fixture has been fetched or copied in wave 1.

## Exact comparison planned after authorization

For every retail task in the pinned upstream release, replay its gold actions
in τ²-bench's own environment inside a separately locked fixture project and
in lacuna's port. Canonicalize each final database as UTF-8 JSON with sorted
keys and no whitespace, hash it with SHA-256, and compare exactly. Any task
that cannot match after repair is excluded before study-8 freeze, with a
committed reason.

## Planned provenance freeze

Before the first upstream execution, commit the source URL, release, commit,
per-file SHA-256 values, license hash, fixture-generation command and package
snapshot arguments. The first run must not choose outcomes or edit the list
after seeing mismatches.

## Currently blocked

- Reading/copying upstream τ²-bench source/data/license.
- Vendoring `db.json`, `tasks.json`, `policy.md` and `LICENSE`.
- Building `tools/tau2_fixture` and deriving gold replay hashes.
- Implementing or registering the kernel port.
- `artifacts/tau2/design.json` and every hidden-share/equivalence claim.
- Any stressed run, recorded model session or estimate on τ² data.

Trigger: explicit authorization to use pinned public MIT τ²-bench assets, or
pre-provisioned byte-pinned assets supplied in the workspace, followed by the
pre-outcome provenance freeze.
