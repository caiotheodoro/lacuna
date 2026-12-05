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
| `clone-dataset-exact` | such a report holds what the step printed and built (D253), every check of the publisher's dry run in the clone passed, the card names the report's commit, and the files built are the manifest's by name and, without the card, by hash | the dataset built from the committed tree alone is the dataset the release names, and not only a command that ended with status 0 |
| `dataset-dry-run` | the holder's rehearsal holds a dry run of the publisher that would upload, of the commit the holder releases | the build and the dry run were made of the released commit, in a worktree of it |
| `hosted-at-holder` | a hosted run of `validate.yml` on file concluded `success` and is of a commit with this content | `make validate` passed on a machine that is not the one the records were made on |
| `repeated` | every kind has two records in its strongest class | a run that passed, passed again |
| `repeated-agree` | two or more reports of a clone in the strongest class name one commit, were asked for the same steps, are not copies, and hold the same results (`scripts/repro_repeat.py`, D253) | the second run did not only pass: it gave the counts, the cells and the dataset the first gave |
| `load-disclosed` | every report of a clone in the strongest class holds the load averages read before its first step (D253) | the report says what the machine was doing when it began; one made before D253 says nothing, and is not read as quiet |
| `quiet-start` | every such report was quiet at the start by the rule in `scripts/fresh_clone_repro.py` | the seconds are of a machine that was doing little else, and no time limit was met for the load |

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

## The `dataset` step, exactly (D253)

`clone-dataset-step` is read from one word of the report: the step's status. Until D253
a report kept the last fifteen lines the step printed, which are the end of the file
listing and the words `Dry run. Nothing uploaded`: the line of the dataset tests and the
lines of the validator are above them and were not kept. So a report could show that
`make dataset` ended with status 0 in a clone and could not show what it ended on, or
that what it built is the dataset of the release.

`scripts/fresh_clone_repro.py` now writes `dataset` into that step's record: the count
the sharding tests printed, every line of the publisher's dry run as
`scripts/release_rehearsal.py` reads its own (`parse_dry_run`, the same function), and
the files of `dataset/` in the clone, counted and hashed as the manifest hashes its
build, with and without the card. `clone-dataset-exact` holds that reading to
`DATASET_EXACT` and to `artifacts/release/manifest.json` in the holder: the card names
the commit of the report, the files listed are the manifest's, and the hash without the
card is the manifest's `digest_without_card`. The card is left out of the hash because
it names the commit that built it, and the manifest's build is of the commit the holder
releases, which is the report's parent at best. When the claim is false the command
prints each reason. A report made before D253 has no reading, and that is the reason
printed; it cannot be given one afterwards.

`make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-dataset-step` exits 1
when the report it copies was not asked for the step, or ran it and did not pass.

## Two runs, set beside one another (D253)

`repeated` counts records. `make repro-repeat FILES="A B"` (`scripts/repro_repeat.py`)
reads two or more reports of one commit and says, apart: the results that are the same
in each (the verdict, each step's status and exit, the counts of tests, the cells of
the headline rerun, the reading of the dataset step), the results that differ, with
both values; the conditions that differ (interpreter, tools, declared variables, load
at the start), which are not disagreements; and the seconds as a ratio, which are
never judged. Two files with the same seconds for every step are one attempt, and
nothing is compared. `repeated-agree` is that verdict over the reports of a clone in
the strongest class at the holder. `make release-evidence-collect
RELEASE_EVIDENCE_ARGS=--repeats` copies every attempt of the clone that ended and
passed, not the last alone, and prints the comparison; an attempt that did not pass is
named as before, and `make evidence-out-of-tree` counts it against `repeated` (D230).

## The load, and what is said of the machine (D253)

The runs at the first holder of the twelfth wave were started beside `make validate`
and one another (D248). The entry of the log said so; the report did not, and could
not. A report now holds `load`: the processors, the load averages before the first
step and after the last, and the one-minute average at the start and end of each step.
One judgement is made of them, `quiet_at_start`, by a number fixed in the script (the
profiler's own for `--wait-quiet`): the reading before the first step, which is the one
reading that holds none of the run's own work. `--require-quiet` starts nothing on a
machine that is not quiet. `--disclose TEXT` writes into the report what the one who
starts the run says the machine is doing besides; `make release-evidence-run` adds, on
its own, a sentence for each other kind whose attempt a live process is running when
this one begins. What is said is printed as said: no reading shows it and it makes no
claim true.

What a load that is not quiet changes is the seconds, and the outcome of anything with
a time limit (the publisher's limit on its dataset tests is the one in these runs). It
does not change what a step that passed established. So `quiet-start` being false is a
statement about the seconds and about the risk of a failure that is the machine's, and
`held` does not ask for it.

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
5. For `exact`: a report made at the last holder with `--with-dataset` and `--report`
   outside the clone, and its SHA-256 in the integration's report. Most of an hour, and
   it is the only one of these that the tree cannot hold. `make evidence-out-of-tree
   FILES=<the report> OUT=<a path outside the clone>` reads it and writes the receipt
   (D230), asked for `exact-out-of-tree:repro-fresh` and `clone-dataset-exact` (D274).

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
    load: the report says nothing of it (before D253)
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
no  clone-dataset-exact: no report that holds ran `dataset`
yes dataset-dry-run: the rehearsal holds a dry run that would upload, of the commit released
yes hosted-at-holder: 1 hosted run(s) of this content concluded success
no  repeated: one record in its strongest class: repro-fresh, rig-smoke, dataset-profile
no  repeated-agree: fewer than two reports of a clone in the strongest class: nothing to compare
no  load-disclosed: no reading of the load in: fresh_clone_lanes_a729ad9.json
no  quiet-start: not told: fresh_clone_lanes_a729ad9.json hold no reading that the rule can be asked of
for exact: not to be had in the tree (D202). Out of the tree: at the last holder, `uv run python scripts/fresh_clone_repro.py --ref <its 40 characters> --lanes --with-dataset --report FILE` with FILE outside the clone, and the report named, with its SHA-256, in the integration's own report; `make evidence-out-of-tree FILES=FILE OUT=RECEIPT EVIDENCE_OUT_OF_TREE_ARGS="--ref <the same> --require no-impossible-record,exact-out-of-tree:repro-fresh,clone-dataset-exact"` reads it and writes that receipt (D230, D274)
for clone-dataset-step: at the first holder, `make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS=--with-dataset` in place of the run without it (the dataset group needs the network)
for clone-dataset-exact: the same run, made with this tree's scripts/fresh_clone_repro.py: its report holds what the step printed and built (D253). A report made before D253 cannot be made exact afterwards; `make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-dataset-step` exits 1 on a report without the step
for repeated: a second report of the same holder, made again or on another machine (`uv run python scripts/fresh_clone_repro.py --ref <first holder> --lanes --report tests/fixtures/repro/fresh_clone_<name>_<short>.json`), in the same commit of evidence; `collect` copies one attempt of a kind and names the others, so the second file is added by hand and registered like the first; a report kept outside the tree is read with the records by `make evidence-out-of-tree` (D230)
for repeated-agree: two attempts of repro-fresh that passed at the first holder (`make release-evidence-run KIND=repro-fresh RELEASE_EVIDENCE_ARGS="--with-dataset --again"` for the second), then `make release-evidence-collect RELEASE_EVIDENCE_ARGS=--repeats`, which copies both and prints the comparison; `make repro-repeat FILES="A B"` compares any two reports, in the tree or out
for load-disclosed: a report made with this tree's scripts/fresh_clone_repro.py holds the readings; one made before D253 cannot be given them afterwards
for quiet-start: start the run on a machine doing nothing else: `RELEASE_EVIDENCE_ARGS=--require-quiet` starts nothing unless the one-minute load average is low enough, and writes no attempt. On a machine that is never quiet the claim stays false and is said, with `--disclose TEXT` for what else ran
```

<!-- generated by scripts/evidence_completeness.py: end -->

The claims of D253 (`clone-dataset-exact`, `repeated-agree`, `load-disclosed`,
`quiet-start`) are all false at that tip, and the block says why: its one report was
made before the script wrote a reading of the dataset step or of the load. They were
shown true and false on toy repositories and with toy steps by the tests
(`tests/test_repro_repeat.py`, `tests/test_evidence_completeness.py`,
`tests/test_fresh_clone_repro.py`, `tests/test_release_evidence.py`), and on no run of
this repository: the worker that wrote D253 made no clone of it.

This worker's branch made no run for this page: no clone, no rig, no dataset test. The
order with `--with-dataset` has been run on a toy repository by the tests
(`tests/test_evidence_completeness.py`) and not on this one.
