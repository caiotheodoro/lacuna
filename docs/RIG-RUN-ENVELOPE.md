# What a run of the rig reads, and whether a record is of its commit

Written by `scripts/rig_run_envelope.py doc`; `--check` fails if this file is not what the script writes. D241. Post hoc, AI-written, not read by the owner. No run of the rig was made to write it, and it is no record of one.

`docs/RIG-INPUTS-EQUAL.md` (D229) lists what a run reads and its manifest does not hash. This page is what `make rig-run-envelope` computes for three of those, where the earlier answer is `the file moved` and the question is finer.

## What is computed at a commit, from git alone

- **The files the image copies.** Every file of the commit under a source of a `COPY` line of `rig/Dockerfile`, less what `.dockerignore` of that commit keeps out of the build (the last pattern that matches a path or a folder above it decides). The digest is over each file's mode, blob and path. A manifest hashes contents, so a file made executable changes the image and no hash of the manifest; it changes this digest.
- **`copy-is-hashed`.** Those files against the ones the manifest hashes: `src` as `source_files` of `scripts/rig_run.py` lists it, and `rig/requirements.txt`. D229 called this a convention. Here it is a comparison, and a change to `.dockerignore` that lets in a file the driver skips, or the reverse, fails it.
- **The recipes.** `rig-smoke` and `rig-smoke-record`, the two variables of theirs, and every line of the Makefile that all recipes run under (`export`, `unexport`, `include`, `SHELL`, `.SHELLFLAGS`, `.ONESHELL`, `MAKEFLAGS`).
- **The manifest's four hashes**, made again from the commit's blobs: the hash of `src`, the driver, `uv.lock`, the files of `rig/`.

Not read, and refused where met: a character class or an escape in a .dockerignore pattern ([ or \); a COPY line with a flag, more than one source, or a wildcard; a symbolic link among the files copied (git mode 120000).

## The records on file, each held to the commit it names

`of its commit` is yes when the four hashes in the record are the ones its commit gives. A record says `source_worktree_dirty: false` from `git status` of `src`, `rig` and `scripts`; this column does not take its word and covers `uv.lock` and files `.gitignore` hides under `src` as well. It does not cover the `.dockerignore`, the Makefile or `pyproject.toml` of the working copy the run was made in, which no record on file holds; `make rig-run-gate` refuses a run in a working copy where they differ from the commit.

| Record | Commit | Of its commit | Files copied | Executable | Copied is hashed | Fingerprint |
|---|---|---|---|---|---|---|
| `rig_smoke.json` | `b9da59d` | yes | 52 | 0 | yes | `8e80c01d29c0` |
| `rig_smoke_2781158.json` | `2781158` | yes | 52 | 0 | yes | `12cc3523c13a` |
| `rig_smoke_43c0f17.json` | `43c0f17` | yes | 52 | 0 | yes | `12cc3523c13a` |
| `rig_smoke_61f205b.json` | `61f205b` | yes | 52 | 0 | yes | `dbd68b00dcaf` |
| `rig_smoke_7e63ea4.json` | `7e63ea4` | yes | 52 | 0 | yes | `12cc3523c13a` |
| `rig_smoke_8879672.json` | `8879672` | yes | 52 | 0 | yes | `12cc3523c13a` |
| `rig_smoke_a729ad9.json` | `a729ad9` | yes | 52 | 0 | yes | `12cc3523c13a` |
| `rig_smoke_ef56b0e.json` | `ef56b0e` | yes | 52 | 0 | yes | `4289ff87a2c5` |
| `rig_smoke_f00de30.json` | `f00de30` | yes | 52 | 0 | yes | `12cc3523c13a` |

Two records with one fingerprint ran commits whose envelope is the same to the byte. The fingerprint is over the four hashes, the files copied with their modes, the recipes and `pyproject.toml`; not over the docker server, the machine or the registries.

## What stops a run before it starts

`make rig-run-gate` exits 1, starting nothing, if any of these is so: a change in the working copy or a git operation in progress (as `release-evidence-run` refuses); a file on disk that the image would copy and the commit does not have, which `git status` does not show when `.gitignore` hides it; a copied file missing or with another mode; `copy-is-hashed` no at HEAD; a record of HEAD already on file; no GNU time; no recipe line for the driver; docker not answering; a container of the compose project `lacuna-rig` up. A pinned image that is absent is a note, since the run pulls it by digest. The docker commands it gives are the three of `make rig-preflight`, which read.

## The order of a run at a holder

`make rig-run-steps` prints these with where HEAD stands.

1. `make rig-run-gate`
   Leaves: exit 0. Any other exit: do not run; the lines say why.
2. `make release-evidence-run KIND=rig-smoke`
   Leaves: exit 0 and `attempt N ended: exit 0, passed`. Exit 1 is a run that did not pass: it stays in the note, is named where the record is registered, and `RELEASE_EVIDENCE_ARGS=--again` is a second attempt, not a replacement.
3. `make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke`
   Leaves: tests/fixtures/repro/rig_smoke_SHORT.json is in the working copy, and every attempt not copied is named.
4. (by hand) name the record in docs/REPRODUCE.md and tests/test_repro_record.py, with every attempt; an entry in docs/DECISIONS.md
   Leaves: the entry says one machine, one attempt or how many, and the load.
5. `make rig-inputs-equal-doc rig-run-envelope-doc`
   Leaves: the two pages list the new record.
6. `make release-evidence-commit`
   Leaves: a commit of records alone.
7. `make release-holder`
   Leaves: a holder on top of the commit of records.
8. `make rig-run-envelope RIG_RUN_ENVELOPE_ARGS="--require record-of-its-commit,run-at-this-holder"`
   Leaves: exit 0: only now may a page say the rig was run at this release.

## What none of this says

- that the rig runs at the ref, or would pass: nothing was started
- that the image a build makes from equal inputs is the same image: the record keeps the id of the one it ran, and docs/RIG-INPUTS-EQUAL.md compares those on file
- that the working copy was clean when a record was made, beyond the files its manifest hashes: .dockerignore, the Makefile and pyproject.toml of the working copy are in no record on file
- anything of study 5, whose runs are sealed and are not smoke runs
