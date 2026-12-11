# Release-prefreeze scratch fixtures

These are synthetic lock-shaped text fixtures for offline rehearsal only. They
are not `uv.lock`, do not represent a dependency resolution, and do not change
or authorize a release. `uv-lock-after-root-version-only.txt` differs from
`uv-lock-before.txt` in exactly the synthetic root package version line.
`uv-lock-after-dependency-change.txt` is the negative control: it changes a
dependency version as well and must be rejected.

`cost-trigger-template.json` intentionally contains null blanks. No price page
was read, no provider was chosen, no budget was authorized, and no paid call is
implied.
