# Reports kept outside the tree, and what "again" asks (D230)

`docs/EVIDENCE-COMPLETENESS.md` (D216) says of the records in the tree of a holder that
none is `exact` and, at both tips the order of D202 has been walked to, that none is
`repeated`. It names the step for each: a report made at the last holder and kept
outside the tree; a second report, made again or on another machine. It reads no such
file. This page is the rule for those files, and `make evidence-out-of-tree`
(`scripts/evidence_out_of_tree.py`) is its reader. Nothing here is a result of the
study, and no verdict, table or figure depends on it.

**No report was made for this page.** No clone, no rig, no dataset test was run, and
there is no second machine. The evidence at the tip of the tenth wave is what it was:
`evidence-only`, one attempt of the clone and of the timed dataset tests, on one
machine. What is added is the reader, the things it refuses, one thing found in the
tree (a rig run on file that did not pass, which D216's count does not read), one way
D216's `exact` could be made to say yes (closed), and the choices that are the owner's.

## Two words, two places

| | a record in the tree of the tip | a report kept outside the tree |
|---|---|---|
| can be `exact` at the tip | **no, ever** | yes, if made at the tip |
| can be `evidence-only` at the tip | yes (it is what the order of D202 gives) | yes, if made at the first holder |
| who can read it | anyone with the commit | only one who is handed the file |
| what the repository holds of it | the file | nothing; at most its receipt, outside every tree |

A record in the tree of a commit cannot be of that commit's whole content: the id of a
commit is a hash of its files, so no file can hold the id of the commit that holds it,
and a run cannot write a file into the commit it is a run of. This is not a matter of
arranging commits. The order of D202 gives `evidence-only` for that reason, and D216
says so.

A record that reads otherwise was not written by a run. It can be made: a record may
name its commit by a few characters, and a commit can be made again with another message
until its id begins with characters chosen before. The tests do it with five characters
on a toy repository; before D230 `make evidence-completeness` read that tip as `exact`.
Both commands now name such a record as impossible and count it for nothing
(`no-impossible-record`; the `exact` claim of D216 is false with that reason). At both
tips this repository has, no record reads so.

## What a file is held to

A file is one of the three records D202's runs write, in a place outside the clone. It
is read with the reader `scripts/release_evidence.py` has for its kind and given the
same six words. It is **refused**, printed with the reason, and the command exits 1,
when it is inside the clone (the working copy or the git directory), is not a JSON
object of a kind the script knows, names its commit by anything but the forty characters
of its id (with one exception, read for less: "A name shorter than the id" below), or
names a commit the clone does not have. It **counts** when its record holds at the
commit asked about and passed.

The claims, over the records in the tree and the files together:

| claim | true when | what it does not say |
|---|---|---|
| `no-impossible-record` | no record in the tree reads as of the whole content | that any record is true: a record is not signed |
| `exact-out-of-tree` | every kind has a file that counts and is `exact` or `same-content` | that a reader of the repository can see it |
| `clone-dataset-exact` | such a report of a clone ran `dataset`, and the report's reading of what it printed and built is the holder's manifest by the rule of D253 | that the dataset tests or the clone pass again now |
| `repeated` | every kind has two attempts that passed in its strongest class on hand, and none in that class that did not | how often the run passes: two of two is two |
| `second-environment` | every kind has two such attempts whose records differ in what they hold of where they ran | that there were two machines |

`exact-out-of-tree:<kind>` and `repeated:<kind>` ask one kind. `--require a,b` exits 1
unless each named is true; the default asks for `no-impossible-record` alone.

## A name shorter than the id (D262)

Added after the thirteenth wave. Its verifier gave this command the record of the timed
dataset tests made at the first holder of that wave, which D260 kept outside the tree,
and the command refused it: `scripts/dataset_tests_profile.py` writes the commit as
`git rev-parse --short` gives it, and no other field of the record holds the id. So no
record of that kind could be read here at all, and D230's receipt could not carry one.
The record is not changed, and neither is its writer (it is one of the files a record
of that kind hashes: to change it is to make every such record stale). The reader
changed.

A file that names its commit by fewer than forty characters is read only if all four
hold, and is refused with the reason if one does not:

| condition | refused when |
|---|---|
| the record holds the SHA-256 of each file its run read (`inputs`); today that is the timed dataset tests alone | a report of a clone or a record of a rig run gives a short name: their writers give forty characters, and nothing in them but the name says what they are of |
| the name is 7 to 39 characters of `0-9a-f` | it is shorter, or ends `-dirty`, or is `unknown`, a capital, a name of a branch |
| one commit of the clone has an id that begins so | none has; or two have, and the count is printed: none is chosen |
| every file `inputs` names has, in that commit, the bytes whose hash the record holds | `inputs` is empty or holds something that is no hash; a file has other bytes there, or is not there |

It is then read as of that commit, and its entry (and the receipt) says so under
`short_name`: the characters written, how many, the id they were read as, the class the
name alone would have given, and the class given.

**It is counted for less.** The class of such a file is never above `inputs-equal`: the
files the run hashed are the files of the commit asked about. The hashes in the record
show that, read against that commit, whichever commit the characters are of. `exact`,
`same-content` and `evidence-only` say more, that the run saw every file of a commit,
and for a file named short that would rest on the characters: a commit can be made
whose id begins with characters chosen before (the tests do it). So:

- a file named short is never of the whole content, and makes `exact-out-of-tree` true
  for no kind. For the timed dataset tests that claim stays false until a record is
  written with the forty characters, which is a change to the writer and not made here;
- it is not a second attempt beside a record of a stronger class: attempts are counted
  in the strongest class on hand;
- one that did not pass, and holds in the class, is counted against `repeated` like any
  other.

What the name still decides is which commit under the one asked about the run is said to
be of, and so whether the file holds at all. One who can put a commit into that history
can choose it. That is as true of every record in the tree that names its commit by
seven characters (D202), and no rule here ends it: a record is not signed.

The record this was made for is read so. It is not in this repository; the page gives
its name and hash so that one who is handed the file can check both.
`dataset-profile-d8d5b6c.json`, SHA-256
`bc3a698141c23294722d21f37f34bfdfbd65219c8b880420c1311c91ec4fc3d8`, read at the tip of
the thirteenth wave (`--ref 854f2f6`), the two lines of the command's output that are
of the file, unedited:

```
  dataset-profile-d8d5b6c.json sha256 bc3a698141c23294722d21f37f34bfdfbd65219c8b880420c1311c91ec4fc3d8: dataset-profile, of d8d5b6cfb5bf, `inputs-equal`, passed; counts
    names its commit by 7 characters (d8d5b6c), read as d8d5b6cfb5bf (D262): the one commit of the clone whose id begins so, and whose files have the hashes the record holds; counted for no more than the hashes show; `inputs-equal`, where the name alone would give `evidence-only`
```

Nothing of what that record measured is written here. The lines are of one reading on
one machine; `tests/test_evidence_out_of_tree.py` holds the rule on a toy repository and
does not read that file, which a clone does not have.

## One attempt, and two

Two files are two attempts only if what each run measured differs: the seconds and the
times of writing in the record. These are one attempt: the same bytes under two names,
a copy written out again with other spacing, a copy with another word in it and the
same seconds, a copy of the record the tree holds (named as that record), and a record
with no measurement in it. This catches a file given twice. It does not catch a
forgery: a report is not signed, and one who can write the seconds can write others.
The receipt carries the hash of what was read, so that a later reader can at least be
handed the same bytes.

An attempt that did not pass is not left out. D216's `repeated` counts the records that
passed. Here an attempt on hand that holds in the same class and did not pass makes the
claim false and is printed, whether it is a file outside the tree or a file the tree
keeps under a name the status does not read as a record of that kind
(`rig_failed_*`, `unfinished_*`). The block below shows the one case
this repository has: the records of the rig that passed number more than one, in the
class `inputs-equal`, and the run of the rig that did not pass (D184; the
file says of itself that it is the first of two attempts) is on file in that class too.
D216's count reads the passes alone.

## A second machine

No record holds a name of a machine, on purpose (D216). So a second machine cannot be
shown from the records, in the tree or out of it. What can be shown is that two attempts
differ in what the records do hold of where they ran (system, architecture, platform
string, Python, tool versions): `second-environment`. Two machines built alike give the
same fields, and one machine with a second Python gives two.

That a file is of another machine is the statement of the one who made it. It is given
with `--another-machine NAME`, written into the receipt as said, and makes no claim
true.

A report from a second machine is made there, in a clone of the commit, and sent back
as a file: `uv run python scripts/fresh_clone_repro.py --ref <holder> --lanes --report
<a path outside the clone>`. Nothing is pushed from that machine, and the file is not
put into its clone.

## The receipt

`make evidence-out-of-tree FILES="a.json b.json" OUT=<a path outside the clone>` writes
what the command prints as JSON: the commit, the hash of its content, each file's name
without its folder, its SHA-256 and how it was read, the claims, and the hash of the
script. It holds no time and no path: the same files at the same commit give the same
bytes. `--verify RECEIPT FILE ..` makes it again and exits 1 with what differs: a file
missing, a file with other bytes, a file added, a claim edited, another version of the
rule. The command refuses to write a receipt inside the clone.

A receipt is what an integration's report can carry. It shows a reader nothing without
the files.

## The exact path at a holder (D275, prepared by D285, execution package D295)

`make release-evidence-run` writes in the git directory, which this reader refuses. At
the current final holder, prepare an empty directory outside the clone and run what it
writes:

```
OUT=/scratch/lacuna-exact-$(git rev-parse HEAD)
uv run python scripts/evidence_out_of_tree.py --prepare "$OUT"
sh "$OUT/commands.sh"
```

On a shared machine the serial preparation is the scoped execution form:

```
uv run python scripts/evidence_out_of_tree.py --prepare "$OUT" --serial
```

`--serial` changes the execution shape alone: the same twelve clone steps run in one
clone one after another, without `--lanes`, so the reserve prices one checkout, one
object-payload copy and one environment reference rather than four of each. The generated
shell declares `LACUNA_DATASET_TESTS_SHARDS=1`, `OPENBLAS_NUM_THREADS=1` and
`OMP_NUM_THREADS=1` for the clone, so the dataset mutation tests still run every item but
in one share and the usual thread-pool variables do not create parallel work beside the
serial lane; all three declarations are recorded by the clone report. It does not drop or
reorder a step, does not make the run exact by itself, and is not a lesser claim: the
receipt still requires `exact-out-of-tree:repro-fresh` and `clone-dataset-exact`.

The preparation runs no clone, test or dataset step. It refuses a ref that is not HEAD's
current holder, a dirty source tree, a layout inside the clone, a non-empty layout, or
free disk under its reserve. The reserve is printed in `preflight.json`. In the default
parallel-lane form it prices four lane checkouts and their object payloads, an
environment reference per lane, and twenty-two small artifacts (fifteen step logs,
report, partial, receipt, refusals, journal, commands and preflight); in `--serial` form
it prices one checkout and object-payload copy, one environment reference, and nineteen
small artifacts (twelve step logs and the same seven orchestration files), each budgeted
at the repository's file-size limit. Either figure is an operational reserve, not a
prediction.

`preflight.json` is the executable integration package: final holder, outside-tree
layout, exact argv commands, byte reserve, refusal conditions, retention policy and the
`commands.sh` entrypoint. In the default form the shell runs `fresh_clone_repro.py
--ref <40 characters> --lanes --with-dataset` (without `--lanes` in the serial form),
then the receipt command requiring `no-impossible-record`,
`exact-out-of-tree:repro-fresh` and `clone-dataset-exact`, then `--verify`. It appends
`journal.jsonl` outside the git tree for shell start, command starts/exits, refusals,
HUP/INT/TERM traps and verification: durable orchestration evidence beside the clone's
partial report and step logs.

The shell refuses a moved HEAD, a dirty source tree, an existing report or receipt, and
non-empty clones or logs without a partial. A partial adds `--resume`; running the file
again takes the stopped run up. Exit 1 is a failed run/check, 2 a refusal before heavy
work, 3 stopped/unfinished, 4 a quiet-gate refusal where `--require-quiet` is added.
Keep failure/stop artifacts. After verification keep `preflight.json`, `commands.sh`,
`journal.jsonl`, `report.json` and `receipt.json`; clones and logs are diagnostic or
resumable artifacts. Nothing is written to the git tree. Only the clone is long;
preparation is not in `make validate`.

## Where a report kept outside the tree may be committed

Each line is held by a test on a toy repository (`PLACES` in the script names it).

| place | may it | why |
|---|---|---|
| the tree of the commit the report names | never | a commit that held it would be another commit, and the report would name its parent |
| a later commit of evidence, registered like the other records | yes, and it is then another thing | it stays of the whole content of the commit it names, now a past holder; at the new tip it is `evidence-only` at best. The tip of the day again has no `exact` record in its tree |
| the folder of observations on top of the holder (D201) | not as the rules stand | that folder holds records of hosted runs, each of which anyone can read again from the host; a local report there is refused by `make release-evidence-status` and the tip is no longer held |
| the receipt, in the integration's report outside the repository | yes | it changes no commit |
| the receipt, as a git note on the holder | yes | a note changes no commit and is in no tree; it reaches a reader only if the notes are sent, which nothing here does |

One thing is left as it was and is said here: at a tip that holds such a file under a
name of a run's number, `make evidence-completeness` still prints `yes held`, because it
reads the records at the holder under the commit and does not ask the holder's rule of
the folder above it. `make release-evidence-status` and this page's command do ask, and
say no. The test of D216 that would hold a stricter `held` uses a record of a hosted run
cut down to three fields, which the holder's rule refuses too, so the change is not made
on this branch.

So the sentence a release can honestly carry is one of two, and never a third:

- "The records in the tree are `evidence-only` at this commit" (true of both tips so far).
- "A report of this commit's whole content exists outside the repository, with this
  SHA-256, and is given on request" (true only once such a run is made and kept).
- Never: "the tree holds an exact record of this commit".

## For the owner

Nothing below is decided, and the tree does not depend on any of it.

1. **Is an `exact` report of the last holder worth its hour at each release?** It costs
   one more run of the clone after the tip is made, and the tree cannot hold it. Without
   it the release says `evidence-only`, with the hosted run at the tip as the run that
   saw the files the long runs did not (D216). With it, the integration's report carries
   a receipt and the owner keeps the file.
2. **Where is the file kept, if made?** The choices are: with the owner, given on
   request; beside a published release, outside the git tree (nothing here publishes);
   or committed in the next wave as a record of a past holder, where it is no longer of
   the tip. The last is the only one a reader of the repository alone can check.
3. **Should the folder of observations admit a local report?** It would put a record of
   the tip above the tip without changing what the tip releases. Against: a hosted
   record can be read again from the host by anyone and a local one cannot, D215
   narrowed that folder after it was attacked, and a wider folder is a wider way round
   the holder. Not done, and not recommended by the one who wrote this.
4. **Should `repeated` be asked for by a release?** As the claim is written here it is
   false for the rig at the tip of the tenth wave because a run that did not pass is on
   file in the same class as the runs that passed. Either that run is answered (it is
   the first of two attempts, and D184 gives the cause), or
   the claim stays false and is said. The script does not judge a cause.
5. **A second machine.** None is to be had from inside this work. If one is, the
   protocol above is the whole of it, and the word the release may use is
   `second-environment` where the records differ, and "said to be of another machine"
   where they do not.

## The tip of the tenth wave

The second holder of D226's walk with its hosted run recorded on top. No file is named:
none exists. `make evidence-out-of-tree-doc` writes the block; a test holds it to the
script.

<!-- generated by scripts/evidence_out_of_tree.py: begin -->

`uv run python scripts/evidence_out_of_tree.py --ref 8f963e57e865`, with no file named, unedited:

```
8f963e57e865 is a holder; content a022dbd37a75; held by the records in its tree (D202)
files read: 0; refused: 0
repro-fresh: strongest class `evidence-only`; 1 attempt(s) that passed in it, of 1 commit(s), 0 that did not; 0 file(s) of the whole content; 1 environment(s) recorded among the attempts
rig-smoke: strongest class `inputs-equal`; 4 attempt(s) that passed in it, of 4 commit(s), 1 that did not; 0 file(s) of the whole content; 1 environment(s) recorded among the attempts
  held and did not pass: tests/fixtures/repro/rig_failed_7e63ea4.json
dataset-profile: strongest class `evidence-only`; 1 attempt(s) that passed in it, of 1 commit(s), 0 that did not; 0 file(s) of the whole content; 1 environment(s) recorded among the attempts
yes no-impossible-record: no record in the tree reads as of the whole content
no  exact-out-of-tree: not for: repro-fresh, rig-smoke, dataset-profile
no  clone-dataset-exact: no report of a clone outside the tree is of the whole content and counts
no  repeated: not for: repro-fresh, rig-smoke, dataset-profile
no  second-environment: not for: repro-fresh, rig-smoke, dataset-profile
machines: no record holds a name of one. `second-environment` is of what the records hold; that a file is of another machine is said, not shown.
where a report kept outside the tree may be committed:
  never: the tree of the commit the report names
  yes, and it is then another thing: a later commit of evidence, under a name `release_evidence.py` reads as a record (tests/fixtures/repro/fresh_clone_<name>_<short>.json), registered like the others
  not as the rules stand: the folder of observations on top of the holder (D201)
  yes: the receipt, in the integration's report outside the repository
  yes: the receipt, as a git note on the holder (D217 keeps the last hosted run so)
```

<!-- generated by scripts/evidence_out_of_tree.py: end -->
