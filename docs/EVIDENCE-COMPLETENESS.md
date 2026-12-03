# What the evidence at a holder is complete for (D216)

`make release-evidence-status` (D202, `docs/RELEASE.md`) says yes or no: the commit is a
holder, and each of three runs (a clone reproduces, the rig runs, the dataset tests
timed) has a record that holds there and passed. This page says what that yes does not
say, and `make evidence-completeness` (`scripts/evidence_completeness.py`) says it of
any commit from the records, with no run and no network. Nothing here is a result of
the study, and no verdict, table or figure depends on it.

It is written after an independent reading of the tip of the first walk of D202's order
found the yes to hold three things together: the records were `evidence-only` and not
`exact`; each run was made once, on one machine; and the report of the clone had not
been asked for its `dataset` step.

## The claims

Each is true or false of a commit, with the reason, and the command prints the step
that would make a false one true. `--require a,b` exits 1 unless each named is true.

| claim | true when | what it adds to `held` |
|---|---|---|
| `held` | the status of D202 exits 0 | nothing: it is that status |
| `exact` | the strongest record of every kind is `exact` or `same-content` | the runs saw every file of the commit's content |
| `clone-dataset-step` | a report of a clone that holds and passed ran `dataset`, and the step passed | a clone with nothing but the committed tree built `dataset/` and passed the publisher's dry run |
| `dataset-dry-run` | the holder's rehearsal holds a dry run of the publisher that would upload, of the commit the holder releases | the build and the dry run were made of the released commit, in a worktree of it |
| `hosted-at-holder` | a hosted run of `validate.yml` on file concluded `success` and is of a commit with this content | `make validate` passed on a machine that is not the one the records were made on |
| `repeated` | every kind has two records in its strongest class | a run that passed, passed again |

## `exact` and `evidence-only`

The six words of D202 are unchanged. What follows is what two of them mean for a reader
of a release.

- **`exact`** (and `same-content`, which differs in the two release records alone): the
  run read the files the commit holds. Nothing was changed after it.
- **`evidence-only`**: after the run, the records of runs and the files that register
  them changed, and nothing else. The run did not see those changes.

`exact` is not to be had for a record in the tree of the last holder. A record is a
file; the commit that holds it comes after the commit it names; so the commit of
evidence lies between the commit the runs saw and the tip. The claim is here so that
`held` is not read as `exact`. A report made at the last holder and kept outside the
tree can be exact; it is then the integration's report that carries it, with its hash.
`docs/EVIDENCE-OUT-OF-TREE.md` (D230) is the rule for such a file and `make
evidence-out-of-tree` its reader. A record in the tree that reads as `exact` is not a
stronger record: it was not written by a run, and the command names it and says no.

What an `evidence-only` run did not see is of two sorts, and the command lists them
apart:

- **records and documents**: the records themselves, and the pages whose generated
  lines are made from them. No run reads a record of itself.
- **code**: the test files that name the records they hold. These changed after the
  run, so the run's `make test` did not run them as they are at the tip. They are
  named (`unseen.code`). The run that did see them is a run at the last holder: the
  hosted run, when `hosted-at-holder` is true, or the tests run by hand before the
  commit of evidence, which no record holds.

So `evidence-only` with `hosted-at-holder` says: the long runs saw everything but the
registration, and the tests of the registration passed on the host at the tip's content.
`evidence-only` without it leaves the changed tests unrun by any record on file.

## The `dataset` step

`dataset` is not one of the default steps of the clone (it runs the dataset tests inside
the publisher's dry run, and needs the dataset group's packages from the network). A
report without it says so under `not_requested`. The consequence is narrower than "the
dataset was not checked", and it is not nothing. The command reads the commands of
`make dataset` from the Makefile of the commit and says of each what else on file ran
it, where, and of which commit:

- the build and the dry run are also run by `make release-holder`, in a worktree of the
  commit the holder releases, and kept in `artifacts/release/rehearsal.json`
  (`dataset-dry-run`); the dataset tests of the dry run's second phase are also the ones
  the timed run runs;
- what no record then shows is what the script holds as `DATASET_NOT_SHOWN`, and the
  block below prints: the install of the dataset group from `uv.lock` in a clone that
  has nothing else, and the sharding tests under that group's packages.

A report that ran the step and passed it makes `clone-dataset-step` true and that list
empty. `make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset`
asks the clone for every step it has. A run that stopped is taken up with the steps it
was started with, whichever flag is given the second time: a step is not added to a run
that began without it.

## One attempt, one machine

- **Attempts.** `attempts_in_strongest_class` counts the records of a kind on file in
  its strongest class. It is not the count of attempts made: the note of the runs is in
  the git directory and is not committed, `collect` copies the last attempt of a kind,
  and an attempt that was not copied is on file only if the log entry names it. One
  record shows that the run can pass. It does not show that it passes every time, and
  for the rerun of the headline, which may end `envelope` and not `exact` on another
  BLAS kernel, the word it ended on is printed. The count is of records that passed: a
  run on file that did not pass, under a name the status does not read as a record of
  its kind, is not in it. `make evidence-out-of-tree` counts such a run against
  `repeated` (D230).
- **Machines.** A record holds a system, an architecture and for two kinds a Python
  version. None holds a host name, on purpose. So the records cannot show that two of
  them are of two machines, or that three are of one: that the three local runs of a
  release were made on one machine is the log entry's statement. The one record that is
  of another machine by what it is, is a hosted run.
- **What one machine leaves open.** A pass that depends on something of that machine
  which is not in the tree: a package cache that was already warm (the `install` step of
  a clone on a machine that already has the packages fetches nothing, and the report
  does not say whether it fetched), tools at the versions found there, the load
  at the time. The report records the tool versions; it cannot record what it did not
  need to fetch.

## What the integration runs for stronger evidence

In the order of D202, and cheapest first. Each is one command at one commit; none is
part of `make validate`.

1. At the first holder, the report of the clone with the dataset step:
   `make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset`.
   Makes `clone-dataset-step` true.
2. After the last holder is sent, its hosted run recorded on top of it:
   `make post-holder-record RUN=<id>` (D201). Makes `hosted-at-holder` true, and is the
   run that saw the test files the long runs did not.
3. `make evidence-completeness EVIDENCE_COMPLETENESS_ARGS="--require
   held,clone-dataset-step,dataset-dry-run,hosted-at-holder"` at the tip, and its output
   in the integration's report. The output cannot be committed at the tip: a commit
   that held it would not be a holder.
4. If a second machine is to be had: a second report of the first holder made there,
   added to the commit of evidence under a name of its own
   (`tests/fixtures/repro/fresh_clone_<name>_<short>.json`) and registered like the
   first, with the log entry saying that it is of another machine. `repeated` asks the
   same of all three kinds.
5. For `exact`: a report made at the last holder with `--report` outside the clone, and
   its SHA-256 in the integration's report. Most of an hour, and it is the only one of
   these that the tree cannot hold. `make evidence-out-of-tree FILES=<the report>
   OUT=<a path outside the clone>` reads it and writes the receipt (D230).

What is not asked for: a third holder, or any arrangement of commits meant to make a
record in the tree `exact`. There is none.

## The tip of the first walk

The commit is the second holder of that walk with its hosted run recorded on top
(D213, D201). `make evidence-completeness-doc` writes the block; a test holds it to the
script.

<!-- generated by scripts/evidence_completeness.py: begin -->

`uv run python scripts/evidence_completeness.py --ref 3dfca818e454`, unedited:

```
3dfca818e454 is a holder of 36d5cba544d4
  read at the holder 97ef80e44ae1; 1 commit(s) of observations above it add nothing a run reads (D201)
repro-fresh: evidence-only, of a729ad9349d9; 1 record(s) in that class, 1 that hold and passed in all; Linux x86_64, Python 3.15.2
  not seen by the run: 4 record(s), 3 document(s) (docs/CI-RUNS.md, docs/DECISIONS.md, docs/REPRODUCE.md), 2 file(s) of code (tests/test_repro_record.py, tests/test_repro_runs.py)
  tests/fixtures/repro/fresh_clone_lanes_a729ad9.json: 11 steps, not asked for: dataset; repro-headline ended `envelope`
rig-smoke: evidence-only, of a729ad9349d9; 1 record(s) in that class, 4 that hold and passed in all; Linux x86_64
  not seen by the run: 4 record(s), 3 document(s) (docs/CI-RUNS.md, docs/DECISIONS.md, docs/REPRODUCE.md), 2 file(s) of code (tests/test_repro_record.py, tests/test_repro_runs.py)
dataset-profile: evidence-only, of a729ad9; 1 record(s) in that class, 1 that hold and passed in all; Linux x86_64, Python 3.15.2
  not seen by the run: 4 record(s), 3 document(s) (docs/CI-RUNS.md, docs/DECISIONS.md, docs/REPRODUCE.md), 2 file(s) of code (tests/test_repro_record.py, tests/test_repro_runs.py)
the `dataset` step ran in no clone. Its commands, and what ran them:
  uv run --group dataset pytest -q tests/test_dataset_shards.py
    the `test` step of the same report (`make test` is the whole of tests/), under the default packages
  uv run --group dataset python scripts/build_dataset.py
    the rehearsal's dry run (scripts/build_dataset.py && scripts/publish_dataset.py --dry-run, in a clean worktree of the commit), of 36d5cba544d4, the commit the holder releases
  uv run --group dataset python scripts/publish_dataset.py --dry-run
    the rehearsal's dry run (scripts/build_dataset.py && scripts/publish_dataset.py --dry-run, in a clean worktree of the commit), of 36d5cba544d4, the commit the holder releases
    the dataset tests timed, which are the tests of its second phase, of a729ad9 (evidence-only)
  not shown by any record: that a clone holding nothing but the committed tree installs the dataset group from uv.lock, builds dataset/ and passes the dry run there: the rehearsal's dry run is in a worktree of the commit, with the environment of the working copy that made the holder
  not shown by any record: tests/test_dataset_shards.py under the dataset group's packages: `make test` runs it under the default ones
hosted runs on file: 14; of this content and concluded success: 1 (46931768754)
machines: not told by the records: none holds a host name. `environments` is what each holds. A hosted run is of GitHub's machines.
yes held: every kind has a record that holds and passed
no  exact: not of the whole content: repro-fresh, rig-smoke, dataset-profile
no  clone-dataset-step: no report that holds ran `dataset`
yes dataset-dry-run: the rehearsal holds a dry run that would upload, of the commit released
yes hosted-at-holder: 1 hosted run(s) of this content concluded success
no  repeated: one record in its strongest class: repro-fresh, rig-smoke, dataset-profile
for exact: not to be had in the tree (D202). Out of the tree: at the last holder, `uv run python scripts/fresh_clone_repro.py --lanes --report FILE` with FILE outside the clone, and the report named, with its SHA-256, in the integration's own report; `make evidence-out-of-tree FILES=FILE` reads it and writes that receipt (D230)
for clone-dataset-step: at the first holder, `make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset` in place of the run without it (the dataset group needs the network)
for repeated: a second report of the same holder, made again or on another machine (`uv run python scripts/fresh_clone_repro.py --ref <first holder> --lanes --report tests/fixtures/repro/fresh_clone_<name>_<short>.json`), in the same commit of evidence; `collect` copies one attempt of a kind and names the others, so the second file is added by hand and registered like the first; a report kept outside the tree is read with the records by `make evidence-out-of-tree` (D230)
```

<!-- generated by scripts/evidence_completeness.py: end -->

This worker's branch made no run for this page: no clone, no rig, no dataset test. The
order with `--with-dataset` has been run on a toy repository by the tests
(`tests/test_evidence_completeness.py`) and not on this one.
