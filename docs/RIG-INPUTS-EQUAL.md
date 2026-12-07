# What a rig record that is `inputs-equal` says, and what it does not

Written by `scripts/rig_inputs_equal.py doc`; `--check` fails if this file is not what the script writes. D229. Post hoc, AI-written, not read by the owner. No run of the rig was made to write it.

`make release-evidence-status` gives a rig-smoke record one word at a commit. `inputs-equal` is the word when files moved since the record's commit and none of the files the run's manifest hashes did. It is weaker than `exact`, `same-content` and `evidence-only`, which are the words of a run made at this release. `make rig-inputs-equal` prints, for the commit it is asked of, each line of this page with the answer; `make rig-preflight` adds what docker on the machine says without starting anything.

## What the word compares

| Path | Goes to | What it is |
|---|---|---|
| `src` | containers and host | the image is built from it; the driver imports it |
| `rig/compose.yaml` | containers | the services, their networks and the pinned images |
| `rig/Dockerfile` | containers | the base image by digest and the two COPY lines |
| `rig/requirements.txt` | containers | the image's packages, each with its hashes |
| `rig/config` | containers | the gateway's and the three collectors' configuration |
| `scripts/rig_run.py` | host | the driver: the schedule, the keys, the integrity check |
| `uv.lock` | host | the packages of the driver's interpreter |

## What a run reads in the tree and the word does not compare

`make rig-inputs-equal` says of each whether it moved since the record's commit. `reaches` is `run` if a change could change what runs and `record` if it could change only what is written afterwards.

| Path | Reaches | What it is |
|---|---|---|
| `.dockerignore` | run | the build's context: it decides which files of the tree `COPY src` and `COPY rig/requirements.txt` can see. The manifest hashes `src` as the driver lists it, which follows this file only by convention (`source_files` in scripts/rig_run.py); a change here can change the image and leave `source_sha256` as it was. The id of the built image would show it. |
| `Makefile` | run | the recipes of `rig-smoke` and `rig-smoke-record`: the parameters of the run (sessions, pace, stagger) and the refusal of a working copy with changes. The record keeps the parameters it ran with, so they are compared with the recipe. |
| `pyproject.toml` | run | the project `uv run` makes the driver's environment for. `uv.lock` is hashed and is made from this file; a change here that leaves the lock as it was changes no package. |
| `scripts/repro_record.py` | record | writes the record from the files the run left, after the run. It decides what the record says, not what ran. |
| `scripts/release_evidence.py` | record | starts the target for `make release-evidence-run KIND=rig-smoke` and reads the record's verdict (`_rig`). It decides which record counts, not what ran. |

Read by nothing a run starts: rig/map.toml, rig/spikes, the two release records, every other file.

## What is not in the tree at all

- the docker server and its version. A record names the version it ran on; the word compares no version.
- the machine, its kernel and what else it was running. The run is timed against the wall clock (the lead, the warm-up, the lag allowed), and one attempt on a busy machine did not pass with nothing changed (tests/fixtures/repro/rig_failed_7e63ea4.json).
- the registries. The base image, the collector and the gateway are pinned by digest and the packages by hash, so a pull gives the same bytes or fails; whether it can be made at all on a given day is not in the tree.
- whether the same inputs build the same image. The record keeps the id of the image it ran; the records on file with the same container inputs are compared below, and a run now is the only thing that adds a row.
- the port on the host's loopback the kernel's admin route is published on, and whether another rig is up under the same compose project.
- the working copy. A record says whether src, rig or scripts had a change when it ran; the word reads commits.

## The records on file: the same inputs, the same image?

Each row is the records in `tests/fixtures/repro` (`rig_smoke*.json`) that have the same hash of `src` and the same hashes of the files of `rig/`, with the ids of the image built from the tree that they ran. One id in a row of several records is that many builds of the same inputs that gave the same image, on the docker server versions named. It is what was seen, not a proof that the next build gives it; a failed run is not among these files.

| Records | Source hash | Built image ids | Docker servers |
|---|---|---|---|
| 1: `rig_smoke.json` | `4eb67120ba28` | 1: `5e32673482cd` | 29.9.2 |
| 8: `rig_smoke_2781158.json`, `rig_smoke_43c0f17.json`, `rig_smoke_61f205b.json`, `rig_smoke_7e63ea4.json`, `rig_smoke_8879672.json`, `rig_smoke_a729ad9.json`, `rig_smoke_ef56b0e.json`, `rig_smoke_f00de30.json` | `946b4b031706` | 1: `bc890ed3fc39` | 29.9.2 |

## Preflights on file

`tests/fixtures/repro/rig_preflight_8f963e5.json`, of `8f963e5`, 2026-12-03T03:40:32Z. Ran the rig: no. Record read: `tests/fixtures/repro/rig_smoke_a729ad9.json`. Claims: record-holds yes, run-at-this-holder no, unhashed-equal yes, target-asks-same yes, images-pinned-same yes. Docker server 29.9.2 (the record); 2 of 2 pinned images on the machine; the image tagged `lacuna-rig:dev` there is the one the record ran; the base image of `rig/Dockerfile` is not there by its digest (a build then takes it from its cache or pulls it); 0 rig containers up; ready to run: yes. docker answers, the pinned images are on the machine so no pull is needed for them, and no container of the compose project is up. It does not mean the run would pass, and the image tagged here is built again by a run.

## What none of this says

- that the rig runs at the ref, on this machine or another: no container was started
- that a run now would pass: the records on file are passes and give no rate
- anything of study 5, whose runs are stressed, sealed and not compared with a smoke run
- that a record of this release exists: `inputs-equal` is the word for one that does not

## The run that would replace the word

`make release-evidence-run KIND=rig-smoke` at a holder (docker, about a minute), then `make release-evidence-collect`, the registration and `make release-evidence-commit`. Its record is then `evidence-only` at the second holder, and `run-at-this-holder` is yes. `make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke` exits 1 until that run has ended, for an owner who wants one at every release.
