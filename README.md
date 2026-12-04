# Study 7S: the raw run folders

This branch holds one file and nothing of the code: `study7s-runs.tar.xz`, the 96 run
folders and four lane ledgers of study 7S exactly as the rig wrote them on 2026-12-03
(`docs/PREREG-STUDY7S.md`, `docs/STUDY7S.md`, D150 and D152 on `main`). The analysis
cache (`_records/`) is left out; it is derived.

- SHA-256 `149cd61f8710ef442ae533166475d3e4c4258abb289eb9f912204e0e96a04186`, 5,349,232 bytes; unpacked about 103 MB, 1,444 files.
- Each folder's hash and each ledger's hash were committed with the results, before this
  archive existed, in `artifacts/study7s/runs-sha256.json` on `main`.
- To check the archive and re-derive the published artifact from it, on `main`:
  `make study7s-verify` (`scripts/study7s_verify.py`).

The traffic is scripted and synthetic: no model was called, no key was used, and there is
no person's or customer's data in it. The files were scanned for key-shaped strings with
the patterns of `make privacy-gate` before upload; none was found.

Made with `tar --sort=name --mtime='2026-12-04 00:00:00Z' --owner=0 --group=0
--numeric-owner --exclude=_records -cf - s7s | xz -T2 -6`. File times and owners are
therefore not the rig's; the seal does not cover them.

License: Apache-2.0, as the repository.
