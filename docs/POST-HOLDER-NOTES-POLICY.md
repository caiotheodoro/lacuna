# Post-holder notes: the owner's policy, what a send would do, and how a run is carried

Post hoc, about the release procedure only. Written by an AI assistant (D231); the owner
has not read it. It changes no result, table, verdict or check of a holder. It answers the
fourth nonblocking point of the wave-10 review: the hosted run at the wave-10 tip was kept
as a git note in the integrator's clone, and a fresh clone says "0 notes".

The program is `scripts/post_holder_notes.py`; its tests are
`tests/test_post_holder_notes.py`. It builds on `scripts/post_holder_chain.py` (D217),
which makes, checks and carries a note and is not changed here.

## 1. What is fixed and what is the owner's

Fixed by how the release is built (D201, D217), and not changed by anything on this page:

- At a tip that is a holder, the hosted run at the tip is in no file of the tip's tree. A
  commit that recorded it would be sent, and would have a run of its own.
- A note (`refs/notes/lacuna-post-holder`) is in no tree, no content hash and no archive.
  `make validate`, the holder checks and the manifest do not read it.

The owner's, and not decided here:

- whether the notes ref is ever sent to the host;
- whether the workflow's `push` trigger should name branches and tags (section 4);
- whether a release's report must quote `make post-holder-last-link`.

## 2. What was found at the wave-10 tip

Read on 2026-12-03 in a fresh clone of `hillclimb/w10-integrated-lacuna` at `8f963e5`:

- `make post-holder-notes-check` says 0 notes, as the review said. The clone that made the
  note was not on the machine any more. The note was in one place and that place is gone.
- `make post-holder-notes-remote` says `absent-both`: the host has no
  `refs/notes/lacuna-post-holder`. No one has sent it.
- `make post-holder-last-link` gave one run at `8f963e5`, completed, success. The host
  still served it, so the run could be read again.
- A note made again from the host is not the first note byte for byte. The record
  `scripts/ci_runs.py` makes of a run carries `read_at`, the time of the reading, so two
  readings of one run give two hashes. The SHA-256 of a note names a reading, not a run. A
  test holds this (`tests/test_post_holder_notes.py`). So a hash quoted in a report can be
  checked only against the bytes that report's clone had; an exported file keeps them.

What was then done with it is in D231 ("Made here"): the run was noted, exported, imported
into a clone without the note, and carried, and the wave-10 chain is closed in this tree.

So D217's carrier worked only while one clone lived from one release to the next. The
fallback (read the run from the host again) worked this time because the host still had
the run.

## 3. The choices

`make post-holder-notes-policy` prints these from the script, which holds them as data.

| Choice | A note is made | Leaves the clone as | Survives the loss of that clone | Needs the host later | Adds a ref on the host |
|---|---|---|---|---|---|
| `no-notes` | no | nothing | no: nothing was kept | yes, to read the run again | no |
| `keep-local` | yes | nothing | no | yes, if the clone is lost | no |
| `file-beside-report` | yes | a file beside the report, outside every working copy | yes, if the file is kept | no | no |
| `send-ref` | yes | the notes ref, sent | yes | no | yes |

**The default is `file-beside-report`.** It is in force until the owner chooses. It was
picked by the assistant that wrote this page, for three reasons: it sends nothing, so it
needs no permission; it does not depend on one clone living or on the host keeping the
run; and it puts no second statement about a release on the host. It is a default, not
the owner's decision.

**How the owner chooses.** Set `OWNER_CHOICE` in `scripts/post_holder_notes.py` to one of
the four names and write a decision entry that quotes the line (for example
`OWNER_CHOICE = "send-ref"`). A test fails if the line is set and no entry quotes it.
`make post-holder-notes-send-plan` refuses until the choice is `send-ref`. The default can
never be `send-ref`; a test holds that too.

## 4. What a send of the notes ref would do

Nothing was sent to write this section. What is read from documents is marked as read,
and what was not tried is marked as not tried.

**The command.** `make post-holder-notes-send-plan` prints it only when nothing stops it:

```sh
git push origin refs/notes/lacuna-post-holder:refs/notes/lacuna-post-holder
```

There is no `+` and no `--force`. Git then refuses a send that would drop a commit of the
ref on the host. The script prints the command for a person and runs no send; it has no
call that could, and a test reads its source for one.

**What stops it.** The owner has not chosen `send-ref`. A note of this clone does not
check (`make post-holder-notes-check`). The clone has no notes ref. The ref does not
stand to the remote as `local-only` or `local-ahead`. The words, from
`make post-holder-notes-remote`, which reads the remote with `git ls-remote` and fetches
nothing:

| Word | Meaning | A send without force would |
|---|---|---|
| `absent-both` | neither side has the ref | have nothing to send |
| `local-only` | this clone has it, the remote does not | create it |
| `local-ahead` | the remote's commit is in this clone's history of the ref | add notes, replace none |
| `equal` | both at the same commit | change nothing |
| `remote-only` | the remote has it, this clone does not | have nothing to send |
| `remote-ahead` | this clone's commit is in the remote's history | be refused by git; fetch first |
| `diverged` | each has a commit the other lacks | be refused by git |
| `remote-unread` | the remote's commit is not in this clone | not be judged; fetch first |

**Would the host start a run?** Not tried. What is known:

- `.github/workflows/validate.yml` says `on: push:` with no filter.
- GitHub's page "Events that trigger workflows", read on 2026-12-03, says of `push`: "Runs
  your workflow when you push a commit or tag". A notes ref is neither a branch nor a tag.
  The page does not name notes refs either way.
- The commit a notes ref points at has a tree of notes only. It holds no workflow file.

From these, no run is expected. That is a reading of a document and an inference, not an
observation. The observation is `make post-holder-notes-trigger-check`, run after a send.
It asks the host whether any workflow run names a commit of the notes ref. It exits 0 if
none does, 1 if one does, and 2 if the host does not hold the ref, because an empty
answer would then say nothing. Run before any send it exits 2, as it did here.

If the owner wants the answer in the workflow file and not in a reading of GitHub's page,
the edit is this, in `.github/workflows/validate.yml`. It is not made here:

```yaml
on:
  push:
    branches: ["**"]
    tags: ["**"]
  pull_request:
```

**What else a send changes.**

- The host holds a second statement about a release. No hash of the release covers it.
- Whoever can send to the repository can replace the ref with force. A fresh clone that
  fetches the replaced ref sees a clean history of it. The check
  (`make post-holder-notes-check`) reads only the history of the ref the clone has.
  Whether the repository's rules protect a notes ref was not read.
- A clone does not get the ref unless it asks:
  `git fetch origin 'refs/notes/lacuna-post-holder:refs/notes/lacuna-post-holder'`.
  A reader who does not know to ask sees what a reader sees now.
- An archive of a release (a tarball, a deposit) does not contain it.
- To take it back: `git push origin :refs/notes/lacuna-post-holder` deletes the ref on the
  host. Objects a reader already fetched stay with that reader.

## 5. How a run is carried forward

The rules, as `scripts/post_holder_chain.py carry` and `scripts/post_holder_record.py`
already hold them, and what this page adds.

1. **When it falls due.** While HEAD is a holder on the chain, nothing is due: the run at
   the tip cannot be filed. Once a commit of work is on top, the run at the last holder
   is due. `make post-holder-notes-status` lists it under `owed`, with the step that pays
   it. `make post-holder-notes-status REQUIRE=1` exits 1 while a run is due.
2. **What the carry is.** One commit, holding one file, alone: the record under
   `artifacts/release/observations/<the release commit the run's holder released>/`. It
   is ordinary work (`--carried`), next in that folder's sequence.
3. **What it is content of.** The next release, not the one it observed. The chain of the
   observed release is closed one release late. The release it observed never held the
   record and never will.
4. **Where the bytes come from, in order.** The note in this clone
   (`make post-holder-carry RUN=...`). Else the exported file
   (`make post-holder-notes-import FILE=...`, then carry). Else the host, while it serves
   the run (`make post-holder-record RUN=... CARRIED=1`). Else nothing: the link stays
   `open-carriable` and the chain says so. A record is never written from a report's
   prose.
5. **One writer.** One branch carries a run. Two branches that carry the same run from
   two readings write the same path with different bytes (`read_at`), and the merge
   conflicts. What `make post-holder-check` says of one file added with the same bytes in
   two branches and then merged was not tried. The integration carries, or names the one
   branch that does.
6. **A red run is carried red.** The note and the record say what the run did. Nothing
   here picks runs by conclusion.
7. **One note per commit.** A second attempt of a run at a noted commit is recorded in
   the tree, not as a second note (D217).
8. **A note whose holder has no folder.** `make post-holder-chain` lists a release commit
   only if the tree has a folder of observations for it or HEAD releases it. A note on a
   holder that no record followed drops off that list once work is on top.
   `make post-holder-notes-status` lists it as owed all the same; a test holds it.

## 6. The order at a release, under the default

At the tip, after the last holder is sent and its run has ended:

```sh
make post-holder-last-link                      # quote the output in the report
make post-holder-note RUN=<id>                  # the note, in this clone
make post-holder-notes-export RUN=<id> OUT=<the report's folder>/post-holder-note-<id>.json
```

The report names the file and both hashes the export prints. The export refuses a path
inside the working copy.

At the next release, after its first commit of work, in whichever clone does it:

```sh
make post-holder-notes-status                   # what is owed
make post-holder-carry-rehearsal RUN=<id> FILE=<that file> FILE_SHA256=<hex> NOTE_SHA256=<hex>
                                                # in a clone thrown away; writes nothing here
make post-holder-notes-import FILE=<that file>  # only if this clone lacks the note
make post-holder-carry RUN=<id>                 # one commit, alone
make post-holder-notes-status REQUIRE=1         # exit 0 if nothing is due (see below)
```

The rehearsal (D249) can be run at the holder too, before any commit of work: it shows the
refusal there, makes the commit of work in its own clone, and prints the path and the
SHA-256 of the record the carry will write. The record's bytes are fixed by the note and by
the folder in HEAD's tree, so the file the real carry commits is held to that hash; the
commit's id is not foretold.

When more than one carry is owed (a wave that made two holders and sent the commit of
records on top of the first one alone owes two), `make post-holder-carry-sequence
CARRIES="<id>:<file>:<hex>:<hex> <id>:<file>:<hex>:<hex>"` (D264) is the rehearsal of all of
them: each alone as above, then one after another in clones that are thrown away, in the
order given and in every other. The carries are then made oldest holder first, each by the
import and the carry above. That order is the command's, so the commits read in the order
of the runs; the records are the same bytes in any order, which the command checks.

`REQUIRE=1` exits 0 only if no chain HEAD has left has an unrecorded last link. A commit
of records that was sent together with later commits has no run of its own on the host
(the host runs the newest commit of a push). If it is the last link of its chain, it
stays `open-carriable` with nothing to carry (rule 4 of section 5, "else nothing"), and
`REQUIRE=1` exits 1 for it after every carry that can be made has been made. `make
post-holder-last-link` asks the host and says how many runs it has at that commit; no file
of the tree records the answer (D249).

## 7. What the last link still cannot have

- **At every tip.** The run at a tip that is a holder is in no file of that tip. A note,
  a file beside a report and the host's own page are where it is. None is in a hash.
- **At the last release.** If no release follows, nothing carries the last run. The
  archive of the final release holds records of every run up to the holder before the
  tip, and none of the run at the tip. A reader of the archive checks that run on the
  host, for as long as the host keeps it, and has no other way.
- **What a document in the tree may say.** That every chain HEAD has left is closed, when
  `make post-holder-chain` says so. Not that the run at the tip passed: no file can hold
  that, and `make ci-runs-check` fails a document that cites a run with no record.
- **What a note or a file proves.** That a clone once read this from the host. A record
  forged whole in the script's bytes passes every check that reads no network (D201 says
  the same of the tree's records). Only `make post-holder-live`, or reading the run on
  the host, says otherwise, while the host keeps the run.
- **Evidence strength.** One machine, one reading of each run. `trigger-check` has only
  ever been run with no ref on the host, where it declines to answer.
