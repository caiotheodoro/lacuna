# Study 6S: the raw run folders

This branch holds one file and nothing of the code: `study6s-runs.tar.xz`, the 264 run
folders and four lane ledgers of study 6S exactly as the rig wrote them on 2026-12-03
(`docs/PREREG-STUDY6S.md`, `docs/STUDY6S.md`, D146, D148 and D149 on `main`). The analysis
cache (`_records/`) is left out; it is derived.

- SHA-256 `70138aaae4aab785df11a6d4771a691294d1b9e5a96e78ee0e3adec65fcf3942`, 15,439,804 bytes; unpacked about 300 MB, 3,964 files.
- Each folder's hash and each ledger's hash were committed with the results, before this
  archive existed, in `artifacts/study6s/runs-sha256.json` on `main`.
- To check the archive and re-derive the published artifact from it, on `main`:
  `make study6s-verify` (`scripts/study6s_verify.py`).

The traffic is scripted and synthetic: no model was called, no key was used, and there is
no person's or customer's data in it. The files were scanned for key-shaped strings with
the patterns of `make privacy-gate` before upload; none was found.

Made with `tar --sort=name --mtime='2026-12-03 00:00:00Z' --owner=0 --group=0
--numeric-owner --exclude=_records -cf - s6s | xz -T2 -6`. File times and owners are
therefore not the rig's; the seal does not cover them.

License: Apache-2.0, as the repository.
