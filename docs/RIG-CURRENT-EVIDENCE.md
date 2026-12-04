# The rig at a release: how old its record is, and a run that is held

Written by `scripts/rig_current_evidence.py doc` (D266) from the lists in that script; `tests/test_rig_current_evidence.py` holds it to them. No run of the rig was made to write it, and it holds no figure of any run: the ages are printed by `make rig-current-evidence`, at the commit it is asked at.

## Why

`make release-evidence-plan` asks for a run of a kind when no record in HEAD holds there and passed. A rig record of an earlier release holds as `inputs-equal` (D229) for as long as nothing its manifest hashes moves, so the plan stops naming the rig after its first record, and a release can be walked by the plan to its end with no run of the rig. The word has no age. This page is the order that makes the run, and what is asked of what it writes.

## Where a run goes in the order (D202)

| HEAD is at | a run of the rig there |
|---|---|
| `content` | C, a commit of work: not the place. Make the holder first (`make release-holder-preflight`, `make release-holder`): the clone's run needs it, and the rig's is made with the others so that one commit of records holds all three |
| `runs` | H1, the holder before the records: the place. `make rig-current-evidence-run` here, alone on the machine, before or after the other two runs and not beside them; then `make rig-run-steps` from its third step `make release-evidence-plan` does not ask for the rig while a record of an earlier release holds as `inputs-equal` (D229): it is run here because this page says so, or not at all |
| `collected` | the records are in the working copy: no run can be made (the working copy has changes). If the rig's record is not among them, either commit these and take the cost below, or put them back (`git stash -u` keeps them) and run at H1 |
| `evidence` | E, the commit of the records: a run here is of E's files, which the holder made next holds (`same-content`). It still needs a second commit of records after that holder, and a third holder |
| `final` | H2, the tip: a run here costs a second commit of records E2 and a third holder H3, with that holder's `make validate` and its hosted run. Or it is left to the next release, at whose H1 it costs nothing more. Which, is the owner's |

The rig is timed against the wall clock (the lead, the warm-up, the lag allowed). `run` refuses while an attempt of another kind is being run at this tree, and with `--require-quiet` while the load is over the clone's own rule.

## The commands

| command | starts | what it does |
|---|---|---|
| `make rig-current-evidence` | nothing | each rig record in HEAD with the commits, the release manifests written and the days between its commit and HEAD; whether one is of this release; `RIG_CURRENT_EVIDENCE_ARGS="--require run-at-this-holder"` or `"--max-holders N --require within-holders"` makes an age a failure |
| `make rig-current-evidence-plan` | nothing | the table above with HEAD's row marked |
| `make rig-current-evidence-controls` | nothing | the acceptance check tried on records made in memory |
| `make rig-current-evidence-accept FILE=...` | nothing | every reason one file is not the record of a run at HEAD |
| `make rig-current-evidence-run` | the rig (docker) | the gate, the controls, `release_evidence.py run rig-smoke`, the acceptance check on the file the note names; `RIG_CURRENT_EVIDENCE_ARGS=--dry-run` starts nothing |

Exit status of the run: 0 a run ended and its record is taken; 1 it ended and is not a pass of this tree; 2 nothing was started; 3 it stopped; 4 the machine was not quiet and `--require-quiet` was given.

## What is asked of a record

| check | a record is refused unless |
|---|---|
| `shape` | the file is a JSON object and does not say of itself that it is a stand-in |
| `commit` | it names a commit by the 40 characters of its id, and the commit is in the clone |
| `release` | the files of that commit are the ref's, or differ from them in the release records, the records of runs and their registration alone (`exact`, `same-content`, `evidence-only`), and the commit is in the ref's history |
| `verdict` | the integrity check is ok with no problem listed, there is an agent and every agent exited 0, and src, rig and scripts had no change (what `release_evidence.py` asks) |
| `hashes` | the four things its manifest hashes (the source, the files of rig/, the driver, uv.lock) are the ones the blobs of its commit give |
| `parameters` | it ran with every number the recipe of `rig-smoke` at its commit passes to the driver, and under no stress condition |
| `images` | the services built from the tree ran one image, named by a whole id, and every other image is one rig/compose.yaml at its commit pins by that digest |
| `timing` | it holds what GNU time said of `make rig-smoke`: that command, exit status 0, an elapsed time |
| `sessions` | the ledger holds at least one action: a session ran |
| `docker` | it names the version of the docker server it ran on |
| `copy` | it is not, field for field but the commit and the note, a record already on file at the ref under another name |

## The controls

A record is made in memory from the commit (its hashes from the blobs, its parameters from the recipe, its pinned images from the compose file). The check must take it. Then it is broken one way at a time, and each break must be refused by the check named and by no other.

| control | the break | refused by |
|---|---|---|
| `of-another-commit` | it is the stand-in of the nearest commit below that is not of this release, whole and unbroken as a record of that one | `release` |
| `unknown-commit` | the commit is forty zeros | `commit` |
| `short-commit` | the commit is named by its first seven characters | `commit` |
| `integrity-not-ok` | the integrity check is not ok, with a problem listed | `verdict` |
| `agent-failed` | one agent exited 1 | `verdict` |
| `no-agent` | no agent is listed | `verdict` |
| `dirty-source` | src, rig or scripts had a change | `verdict` |
| `source-hash` | the hash of the source is another | `hashes` |
| `lock-hash` | the hash of uv.lock is another | `hashes` |
| `config-hash` | the hash of one file of rig/ is another | `hashes` |
| `other-sessions` | it ran with one session more than the target asks | `parameters` |
| `stressed` | it ran under a stress condition | `parameters` |
| `unpinned-image` | one service ran an image compose does not pin | `images` |
| `built-by-tag` | the built image is named by a tag and not an id | `images` |
| `untimed` | nothing of GNU time is in it | `timing` |
| `exit-status` | the timed command exited 1 | `timing` |
| `no-session` | the ledger holds no action | `sessions` |
| `no-docker-version` | the docker server is not named | `docker` |
| `stand-in` | it is the stand-in itself, given as a record and not as a control | `shape` |
| `empty` | it is an empty object | `shape` |

No control in memory for: `copy`. It needs a record on file to be a copy of, and is tried on a toy repository in the tests.

## Not said

- That the rig runs, or would pass: `age`, `plan`, `accept`, `controls` and `doc` start nothing, and `run` says only what its one run gave.
- That a file `accept` takes was written by a run: it reads a file. What ties a record to a run is the note of the runs in the git directory, which holds the hash of the file each attempt wrote; `run` asks that, and a file handed to `accept` by name is not asked it.
- That the stand-in of `controls` is a record: it is made from the commit and from nothing a run left, and is never written to disk.
- Which age is too old: no limit is in this script, and none is applied unless given.
- Anything of study 5, whose runs are stressed, sealed and not compared with a smoke run.
