# The order of the evidence, step by step

`docs/RELEASE.md` says what the order of a release is and why (D202): the last commit of
work, its holder, three runs at the holder, the commit of their records, the second
holder. This page is the same order as commands, one row a step, with what is checked
before the next step is taken and what is done when a call stops. It adds no rule.
It is for the integration that walks the order; nothing on it was run on this
repository to write it.

Every row is taken, in this order, on a toy repository by
`tests/test_release_evidence_rehearsal.py` (`make release-evidence-rehearsal`), with the
holder's two builders, the three runs and the hosted run replaced by stand-ins. That
test fails if a row is added, taken out, moved or given another command and the walk
is not changed with it. It shows that the steps follow from one another and that each
check says what this page says it says. It does not show that a real run passes.

## The steps

| step | where HEAD is | command | before the next step |
|---|---|---|---|
| R0 | C, the last commit of work | `make release-reconcile RECONCILE_ARGS="--require release-commit-missing-holder"`, then `make release-evidence-plan` | The reconciliation state is exactly the missing holder; the arrow is at C. The working copy is the commit: the records of an earlier refused holder are taken back first (`git checkout -- artifacts/release/`). |
| R1 | C | `make release-reconcile RECONCILE_ARGS="--require release-commit-missing-holder"`, `make release-holder-preflight`, then `make release-holder` | Exit 0 and one new commit, H1. If it stops: `make release-holder-resume`. If it refuses, the tip is not a holder and the walk ends here; say so. |
| R2 | H1 | `make release-reconcile RECONCILE_ARGS="--require holder-current"`, `make release-holder-verify`, then `make validate` | All exit 0, before any long run and before H1 is sent. A holder can pass its own checks and fail a test that reads the release records; the report of the clone would find that most of an hour later and be `failed`. A failure here is fixed by a commit of work, which makes a new C: back to R0. |
| R3 | H1 | `make release-evidence-run KIND=repro-fresh` | Exit 0 and `reproduced`. Exit 3 is a call that stopped: the same command takes it up. |
| R4 | H1 | `make release-evidence-run KIND=dataset-profile` | Exit 0. One run at a time: the profile is a timing. |
| R5 | H1 | `make release-evidence-run KIND=rig-smoke` | Exit 0. `make rig-preflight` first, where docker may be missing. If `plan` did not ask for the rig, it may be left out, and R6 says so in one line (D229). |
| R6 | H1 | `make release-evidence-collect` | Exit 0. Every line it prints that ends `To be said where the record is registered` or begins `not copied` goes into the log entry of R7. |
| R7 | H1, records in the working copy | `make release-evidence-register`; then by hand: the rig record's name in `docs/REPRODUCE.md` and `tests/test_repro_record.py`, a test of a new report of a clone in `tests/test_repro_runs.py`, the entry in `docs/DECISIONS.md`; then `make release-evidence-register` again | The second call exits 0: every file a script writes from the records is what the script gives, and the reports of a clone are no part of a repeat (D261). `make release-evidence-plan` has the arrow at `the records are in the working copy` and names no change that is not a record. |
| R8 | H1 | `make release-evidence-commit` | Exit 0 and one new commit, E. It refuses a working copy that R7's check refuses, and is taken back if it is not of records alone. |
| R9 | E | `make release-reconcile RECONCILE_ARGS="--require release-commit-missing-holder"`, then `make release-holder` | Exit 0 and one new commit, H2. The cost of R1 again. |
| R10 | H2 | `make release-reconcile RECONCILE_ARGS="--require holder-current"`, `make release-holder-verify`, `make validate`, `make release-evidence-status`, `make release-evidence-plan` | All exit 0; each of the three kinds has a record that holds and passed, with the word `evidence-only`; the arrow is at H2. Then the branch is sent. No script here sends it. |
| R11 | H2, sent, its hosted run ended | `make post-holder-record RUN=<id>` | One new commit, O, that adds one file. `make release-evidence-status` exits 0 with the same words. O is sent. |
| R12 | O, sent, its hosted run ended | `make post-holder-last-link`, then `make post-holder-note RUN=<id>` | HEAD is O still. `make post-holder-notes-status` says the note is made and not yet due. `make post-holder-notes-export RUN=<id> OUT=<a path outside the working copy>` puts it beside the report, since a note is in no clone but the one that made it. |
| R13 | the next commit of work | `make post-holder-carry RUN=<id>` | `make post-holder-notes-status` owes nothing. This is the first step of the next release, not the last of this one. |

`make evidence-completeness` at R10, and a report kept outside the tree
(`make evidence-out-of-tree`), are what `docs/EVIDENCE-COMPLETENESS.md` asks for beyond
this, and are not steps of the order.

## Before R0: what the commit of work owes the order (D261)

A file that a script writes from a record moves when the record moves. If a test holds
it to its script and a commit of records may not change it, R8 cannot carry the record,
and that is found at R7, after the holder and the runs. The thirteenth wave met it
twice (D260). So, at C and before R1:

- `make release-evidence-register REGISTER_ARGS=--check` exits 0: every generated file
  the order knows is current before any record is added.
- A branch that adds a generated file which reads `artifacts/dataset_tests/profile.json`,
  a report of a clone or a rig record adds it to `GENERATED` and `REGISTRATION` of
  `scripts/release_evidence.py` in the same commit; `tests/test_release_evidence_register.py`
  holds the two lists to one another and to the Makefile, and cannot find a file no
  list names.
- A record kept from an earlier walk is not copied into a commit of work. `commit`
  refuses a record of a commit whose files are not HEAD's; `make release-evidence-status`
  says of a record that counts where it came in, and
  `RELEASE_EVIDENCE_ARGS=--require-in-order` exits 1 for one of the clone or of the
  dataset profile that came in another way.

For a repeat of the clone, R3 is run twice (the second with `RELEASE_EVIDENCE_ARGS=--again`)
and R6 with `RELEASE_EVIDENCE_ARGS="--repeats --require-dataset-step"`: the earlier
attempt comes into the working copy under the name of an attempt, beside the last.
Only R6 places one, from the note of the runs; a file under that name without the
report it came before, a copy, or one that differs is refused at R7 and R8 and fails
`tests/test_repro_repeat.py`.

## The serialized heavy-evidence runner (D306)

At H1 after R2, the heavy evidence stages of R3-R6 can be emitted as one serialized
package. Choose an empty directory outside the working copy and git directory, then:

```
QSE_OUT=/scratch/lacuna-heavy-evidence
uv run python scripts/quiet_second_environment_plan.py --emit "$QSE_OUT"
python3 "$QSE_OUT/heavy_runner.py"
```

Before emitting, `uv run python scripts/quiet_second_environment_plan.py --preconditions`
(optionally `--alt-python`, `--alt-docker-host`, `--serial-custody DIR`) prints, and starts
nothing, the exact codes that stand before each stage on this tree and host (D370). It
shows no claim; a quiet reading there is not a quiet start.

Emission writes `emitted-plan.json` and `heavy_runner.py` and runs nothing. The runner
executes the curated stages in artifact order, one at a time: position, primary
repro-fresh with the dataset step, rig, dataset profile, the alternate-Python and
alternate-Docker repetitions, collection with repeats, and the out-of-tree reading.
It stops after the first nonzero exit, refusal, export failure or signal. After the
position stage it reads the release order without writing; unless HEAD is exactly at
the H1 `runs` stage, it journals `precondition_refused` and exits 2 before any heavy
evidence command is started. Before each release-evidence run it reads
`release_evidence.run_problems` without writing; a problem journals
`stage_precondition_refused` and exits 2 before that command, so dataset-profile is not
started before a passed repro-fresh attempt in the same holder note. Stage output
is under `$QSE_OUT/logs/`; orchestration events are append-only JSON lines in
`$QSE_OUT/journal.jsonl`; ended attempt records, failed attempts included, are copied
with hash checks under `$QSE_OUT/exports/`. Give `--alt-python` or
`--alt-docker-host` at emission when concrete alternates exist. Without one, that
alternate stage is journaled as unavailable and repeated/second-environment evidence is
not inferred. A nonzero reading is not a pass, but neither is it permission to delete
the logs or pretend the primary attempts were not made.

For the lawful scoped rehearsal on a shared machine, run the same entrypoint with
`QSE_SCOPED=1` in its environment. That mode executes the non-heavy `position` stage,
stops before the first stage outside the scoped list, and reads the release order
without writing. Only at H2 (`final`) does it run the exact package's preparation
command; before that it journals `precondition_refused` and `exact_prepare_not_started`.
It never executes `$QSE_OUT/exact/commands.sh`. A preparation exit of 1 is journaled
as a reported refusal, not as evidence; any other nonzero preparation exit fails the
rehearsal. The scoped mode makes no repeat, quiet-start, second-environment,
exact-out-of-tree or clone-dataset-exact claim.

The runner ends before the manual registration of R7: generated files, test names,
the decision entry, the evidence commit and the second holder still follow this
runbook. After R10, the exact repro-fresh handoff is the existing preparation package:

```
uv run python scripts/evidence_out_of_tree.py --prepare "$QSE_OUT/exact"
sh "$QSE_OUT/exact/commands.sh"
```

That preparation or its shell refuses if HEAD is not the current final holder, the
tree is dirty, or the exact layout is not fresh. Its journal, report and receipt stay
outside the tree. None of these commands is run by emission, and none is evidence until
its own record exists and is read by the existing rules.

## What each word at the end means

- **Second holder (R9, R10).** H2 releases E, not H1 and not itself. The records in it
  name H1, and their word at H2 is `evidence-only`: the runs saw every file of the
  release but the records and the lines that register them. That is the strongest word
  the tree can hold.
- **The record on top (R11).** The hosted run at H2 is of a commit that was sent, so it
  is recorded after the send, in a commit that adds one file under
  `artifacts/release/observations/<E>/`. The tip is a holder still and no word changes.
  A red run is recorded as red.
- **The last link (R12).** The commit of R11 is sent and the host runs at it too. A
  record of that run would be one more commit with one more run. So the run at the tip
  is in no file of the tip's tree, whatever is done; `make release-evidence-plan` says
  so at H2 and at O, and `make post-holder-chain` gives the link the word
  `open-inherent`. The note of R12 keeps the run without a commit; the word is then
  `noted`, which is not `recorded`. The chain closes at R13, one release late.
- **What is said in the report of the integration at R12.** The commit ids of C, H1, E,
  H2 and O; the run ids of R11 and R12 with their conclusions; the lines of R6; and that
  the run at O is held by a note and by the file exported beside the report, not by the
  tree.
  How many commits the branch has over its base is not typed: after O exists,
  `make integration-counts-place BASE=<the base> REPORT=<the report>` writes the
  generated block into the report atomically and checks the file, then
  `make integration-counts-check BASE=<the base> REPORT=<the report>` is run before
  handoff (D263, D307, D361). The block carries the recorded failed hosted validate runs in
  the counted range, each scoped to its own run and commit; a count made before O is one
  short at O.

## A call that stopped

The three runs write nothing into the working copy, so nothing there shows a run that
stopped. The note of the runs is in the git directory, and `make release-evidence-plan`
prints it: every attempt of every kind, with one of these.

| what `plan` prints of the attempt | what happened | what to do |
|---|---|---|
| `ended, exit 0, ...` | the run ended and wrote its record | nothing: `plan` no longer asks for the kind, and R6 copies the record |
| `ended, exit 1, ...` | the run ended and did not pass, or wrote no record | the cause, then the command of the step with `RELEASE_EVIDENCE_ARGS=--again`; the first attempt stays in the note and R6 names it |
| `stopped (...)` | Ctrl-C, or the run ended with a partial report, or HEAD or the working copy moved while it ran | the command of the step again: the attempt is taken up, the clone from the step it was at, the other two from their start |
| `began ... and did not end: process N is gone and wrote no end` | the script itself was ended (a closed session, a kill) | the same: the command of the step again |
| `running in process N since ...` | it is running | wait; a second call is refused while process N is alive, since two would write the same clone |

A record of the rig or of the dataset profile does not say that its attempt was started
more than once. The note is the only place that does. R6 prints it for each record it
copies, and the log entry of R7 repeats it.

The note is of one tree. After R8 `plan` says that the note is of H1, whose files are not
HEAD's, and that nothing of it is used; that line is expected from R8 on and is not a
problem. The files the attempts wrote stay in the git directory.

An observation of H1 (H1 was sent and its hosted run ended before R8) may be recorded on
top of H1 with `make post-holder-record RUN=<id>`. From E on it is content of the
release, and the records' word at H2 is `evidence-only` with that file among the paths
listed. `tests/test_release_evidence.py` holds this; the walk above does not take it.

## What the rehearsal does not show

- Whether `make validate` passes at a holder of this repository. R2 is that, and it is
  run on the repository.
- Whether the clone reproduces, the rig runs or the dataset tests pass.
- Anything of the host: the stand-in for a hosted run is a record on file with the
  toy's commit id written into it.
- How long a step takes.
