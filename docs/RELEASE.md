# Release: what is built, how it is checked, and the commands that would publish it

Nothing here uploads anything. `scripts/release_bundle.py`, `scripts/release_manifest.py`,
`scripts/release_rehearsal.py` and `scripts/release_drift.py` have no code that could; `scripts/publish_dataset.py` uploads only with `--yes-upload`,
typed by the person who decided to publish. Publishing is the owner's step.

No hash, count or size is written in this file. They are in
`artifacts/release/manifest.json` and `artifacts/release/rehearsal.json`, for the commit
those files name, and in the index of a bundle (`release/RELEASE-INDEX.json`, not committed).

## What a commit builds

| Thing | Built by | From | Goes to |
| --- | --- | --- | --- |
| `release/`: one `.tar.gz` per component, `SHA256SUMS`, `RELEASE-INDEX.json`, `RELEASE-INDEX.md` | `make release-bundle` | the commit's tree, as git stores it | a GitHub release; `artifacts-open` may also go to Hugging Face |
| `dataset/`: the Hugging Face dataset | `make dataset` | the working copy, which the publisher requires to be a clean HEAD | `caiotheodoro/lacuna-capture-histories` |
| `artifacts/release/manifest.json` | `make release-manifest` | both of the above, each built twice in a clean worktree of the commit | this repository |
| `artifacts/release/rehearsal.json` | `make release-rehearsal` | the publisher's dry run in a clean worktree of the manifest's commit, and what the Hub and GitHub serve to anyone | this repository |

## The manifest

`make release-manifest` writes, for HEAD:

- the commit, its tree and its time, and `content_sha256` (below);
- `bundle`: the SHA-256 and size of every file of `release/`, each archive's hash before
  and after compression, and the SHA-256 of every frozen file (the registrations, `rig/`,
  `scripts/study5_lib.py`, `scripts/study5_posthoc3.py`) as that commit holds it;
- `dataset`: the SHA-256, size and git blob id of every file of `dataset/`, one `digest`
  over them, and `digest_without_card`. The card names the commit that built it, so the
  card and `digest` differ at every commit; `digest_without_card` is the same at any
  commit that changes no source of the dataset;
- `builds_compared`: each part was built twice and the two were equal byte for byte, or
  nothing is written. That is one machine and one zlib; across machines only the tar
  hashes and the dataset's file hashes are claimed (D123);
- `hub`: the dataset's files against the published revision `v1.0.0`, read from the Hub's
  public listing with no key: which are identical, which changed, which are on one side
  only, and the time of the lookup. A file in LFS is compared by the SHA-256 the Hub
  lists, any other by its git blob id; no file is downloaded. A lookup that fails is
  written as an `error`;
- `hub_credentials_present`: whether a Hub token was configured where the manifest was
  made, from the names of environment variables and the existence of the token file. No
  value is read. It is what decided that nothing was uploaded;
- `uploaded`: false.

## Which commit the manifest names

A commit cannot hold its own manifest: the file would carry the id of a commit that
contains the file. So there are two commits, and the rule between them is checked.

- **The release commit** is the one the manifest names in `commit`. The archives are
  named for it, the dataset's card names it, and a release is tagged at it.
- **The holder** is the next commit, which adds the manifest. It is the release commit
  plus `artifacts/release/manifest.json` and no other change.

`content_sha256` is the SHA-256 of the release commit's file listing (mode, blob id and
path of every file, as `git ls-tree -r` gives them) without the manifest's own path and
the path of the rehearsal read against it (`RECORD_PATHS`; D150): both are records about
the release commit, so the holder may add either and nothing else.
`tests/test_release_manifest.py` computes the same hash of HEAD. At a holder it keeps
the strict rule and fails if the two differ. The failures remain the ones a reader must
not miss:

- the manifest was committed together with another change;
- the manifest was written for an earlier commit than the tip's parent, or its
  `content_sha256` is not its commit's;
- a commit holder-shaped by git does not pass the records' own checks.

A commit of ordinary work after a holder is different: the manifest in its tree is
expected to be the earlier release's, so the strict mismatch is not itself a validation
failure there. Since D310 the test requires the machine-readable reconciliation state of
`scripts/release_holder.py reconcile` instead. In the state
`release-commit-missing-holder` the inherited manifest must still be well-formed, be the
bytes HEAD holds, name a commit of this history, have no tag at a holder, and carry the
strict `tip_problems` mismatch in the report. The report's `holder_manifest_blocked` is true and
its path is `make validate`, `make release-holder-predict`, `make
release-holder-preflight`, then `make release-holder`. A malformed, uncommitted or
unanchored inherited manifest fails validation. So does a holder-shaped tip whose
records do not check.

This is not release clearance for ordinary work and it does not weaken the holder rule:
`make release-reconcile RECONCILE_ARGS="--require holder-current"` is the exact phase
gate, `make release-holder-status` still exits 1 before the holder, and
`scripts/release_manifest.py --tip` remains the strict content check by hand, so it
exits 1 at ordinary work. The change lets `make validate` mean the worktree's own tests
at the last commit of work; the release is still blocked until the holder is actually
made. The manifest script refuses to write the manifest of a commit that is not HEAD's
content to the committed path (`--out` elsewhere takes it).

### What the content hash does not say

Three things can be wrong while every file of HEAD is the release commit's. Each has a
check, run by `make validate` (`tests/test_release_manifest.py`) and by `--tip` (D152).

- **The release commit is not in the history.** A rebase, a squash merge or a cherry-pick
  keeps the files and gives the commits other ids. The manifest then names a commit that
  a reader of the branch cannot fetch, and the archives are named for it. The check
  fails unless the named commit is an ancestor of HEAD. A shallow clone that does not
  reach the commit cannot tell: it passes there, and `--tip` prints that the history was
  not checked. Until D170 the CI of this repository checked out one commit and did not
  run this half; since D170 it checks out the history and the tags, as a full clone does.
- **The manifest on disk is not the one HEAD holds.** The checks read the file in the
  working copy against HEAD's tree. A manifest regenerated and left uncommitted would
  pass where it was made while the commit still holds the old one. The check fails
  unless the two are the same bytes.
- **A tag is at the holder.** The holder has the release commit's files under another id.
  A tag there gives a source download that carries the records and a commit id that no
  archive is named for. The check fails on any tag of the clone that is at a commit with
  the release commit's content and is not the release commit. It reads the clone's tags,
  not the remote's: a tag pushed from elsewhere is seen after a fetch.

`scripts/release_manifest.py --bundle release` holds a built `release/` to the manifest's
list of the bundle's files, by name and hash. `make release-bundle` packs HEAD, so run at
the holder it names its archives for the holder, and this refuses them. It is not in the
command lists below, which use `scripts/release_rehearsal.py --built` (D151) for
`release/` and `dataset/` together; `--bundle` refuses any file the bundle does not list,
so it is run before the holder's manifest is copied into `release/`, or not at all.

No archive carries a manifest or a rehearsal (`NOT_PACKED` in `scripts/release_bundle.py`).
The copies in the release commit's own tree describe an earlier commit, and unpacked beside
archives named for this one they would read as theirs. The bundle's index lists the files
with no component. The manifest of a release is the one the holder commits, published beside the
archives. A copy of the tree with no git (an unpacked archive) has no HEAD to compare
with, and there the tip test is skipped.

`make release-manifest-check` rebuilds the commit the manifest names and fails if a hash
differs; the script's `--check` does that and the tip check.

## The rehearsal

`make release-rehearsal` writes `artifacts/release/rehearsal.json` for the commit the
manifest names (D149). It has four parts, and none of them uploads.

- `dry_run`: the commit's own `scripts/build_dataset.py` and
  `scripts/publish_dataset.py --dry-run`, run in a clean worktree of the commit. The
  publisher runs the dataset tests, the validator and the privacy scan itself; its lines
  are kept as printed, without the seconds the tests took, with its exit status.
  `would_upload` is true only if every one of them passed, the upload gate said the card
  matches a clean HEAD, and the files the publisher checked are the manifest's by hash;
  `why_not` lists what was not so. The rehearsal lets the tests run for longer than the
  publisher's default limit, through the variable the publisher reads for that
  (`tests_timeout_s`); no test is skipped.
- `hub`: the dataset repository's head, tags and visibility, whether `main` still holds
  the files of the published revision, and every file of that revision downloaded and
  hashed. `against_build` compares the build with those bytes, where the manifest's `hub`
  compares it with the hashes the Hub lists; `agrees_with_comparison_by_listing` says
  whether the two give the same answer, and `not_what_the_listing_says` names any file
  the Hub serves with other bytes than it lists.
- `github`: the code repository's branches and tags from `git ls-remote`, which of them
  are at the commit, the releases with their assets, the tags that have no release, and
  whether an archive of this commit's bundle is already attached to one. The releases
  come from GitHub's API; a token is sent when the environment has one, for the rate
  limit, and `releases_read_with_a_token` records it. The repository is public.
- `commands`: the lines of the next section with this commit's hash and archive names
  in them, and the SHA-256 of each archive, of `SHA256SUMS`, of the manifest and the
  dataset's digest, copied from the manifest. `<tag>` stays the owner's to choose, and
  `<holder>` is the commit that holds the file, which the file cannot name (D151).

Every lookup has its time, and a lookup that fails is an `error`. `credentials_present`
is a yes or no from variable names, the Hub's token file and whether `gh` is installed;
no value is read. A credential for GitHub was present where the committed file was made
and was sent only to read the list of releases; no release, tag or branch was created
with it. No credential for the Hub was present.

`make release-rehearsal-check` holds the file to the manifest with no network and no
build, and `tests/test_release_rehearsal.py` holds what this section says to the file:
the dry run would upload, the Hub serves the build but for the card and for one file the
build has and the Hub does not (`docs/DATASET-CAVEATS.md`, the page D236 added to the
dataset's `docs/`, which no upload has sent), no file is on the Hub only, no tag is at the
commit and none of its archives is released.

## After the rehearsal: what has moved, and the runbook

The rehearsal is true at the times it records. `make release-drift`
(`scripts/release_drift.py`, D180) reads the public state again and holds it to the
rehearsal, so that a publish is not carried out against a state other than the one it
was rehearsed against. It needs the network unless `--offline` is explicitly chosen,
uses no Hub key, downloads no file and uploads nothing.

- **What it reads.** The dataset repository's head, tags, branches and visibility and its
  listings at the published revision and at `main`; the code repository's branches and
  tags (`git ls-remote`) and its releases with their assets, as the rehearsal reads them.
  The dataset is compared by the hashes the Hub lists: the listing of now is held to the
  hashes of the bytes the rehearsal downloaded.
- **What blocks.** On the Hub: `main` at another commit; a tag moved or gone; the
  visibility changed; the published revision listing other files than were downloaded;
  `main` holding or no longer holding that revision's files; an upload of the build
  changing other files on `main` than the rehearsal found. On GitHub: a tag at the
  release commit that the rehearsal did not see; a tag at a commit that holds the
  release commit's records (the rule of D152, here read from the remote); a new or moved
  tag at a commit the clone does not hold, which cannot be told from a holder until it
  is fetched; a tag the rehearsal saw moved or gone; an archive of this commit's name
  attached to a release, with the manifest's bytes or with others; an asset of a release
  the rehearsal saw replaced or removed; a release gone; the visibility changed. And the
  records themselves: they name another commit than the one HEAD releases.
- **What is a note.** A branch that moved (the branch the release commit was on goes on
  to its holder), a new branch, a new tag at a commit that is not a holder, a new
  release, a new asset that is not an archive of this commit.
- **A lookup that fails** is neither. With no usable cache the verdict is `unknown` and
  the exit status 2. Rate-limited JSON reads are retried within a bounded budget. A
  coherent successful public state is cached in local git metadata, keyed by the release
  context; if a later lookup fails or `--offline` is chosen, that state may be compared,
  but it is typed `cached-public-state`, not current. Its verdict is `degraded` and exit
  2 even when the comparison is empty: cached evidence is never `unmoved`. Exit 0 is
  `unmoved`, exit 1 `moved`.
- `RELEASE_DRIFT_ARGS="--record FILE"` writes what was read and found; other options are
  `--offline`, `--cache FILE`, `--no-cache` and `--backoff-seconds N`.
  `scripts/release_drift.py --check FILE` makes the findings again from the states in
  the file and the two records of the commit it was read at, with no network.
  `tests/fixtures/release/` holds the records that are committed, each named for the
  release commit and the commit it was read at; `tests/test_release_drift.py` checks
  them. A record is of its time and replaces no rehearsal.

`make release-runbook TAG=<name>` writes `.release-build-runbook/PUBLISH.sh`, which git
ignores, from the two records HEAD holds: the lines of the next section with the
holder, the tag, the commit and every hash in them. It refuses unless HEAD is a holder
of the commit its manifest names, the rehearsal's dry run would upload, both lookups of
the rehearsal answered, no tag is at the commit, none of its archives is released, and
the tag is a new name with no character a shell reads. It runs nothing. The script has
three stages:

- `sh PUBLISH.sh check` runs the checks at the holder, `make release-drift`, and the
  build and its checks at the release commit. It uploads nothing.
- `LACUNA_PUBLISH=<first twelve digits of the release commit> sh PUBLISH.sh dataset`
  uploads the dataset. Without that word, typed by the person who decided to publish, or
  when HEAD is not the release commit or what is built is not what the manifest names,
  it stops before any command that sends. The upload line carries
  `--expect-hub-head <the Hub's head the rehearsal read>`: the publisher reads the
  Hub's head and refuses if it is another, and gives the head to the Hub as the parent
  of the commit, so the Hub refuses if the repository moves between the two.
- `LACUNA_PUBLISH=... sh PUBLISH.sh github` makes the tag, pushes it and makes the
  release, behind the same two checks.

No stage was run against a host. `tests/test_release_drift.py` runs each against
stand-in programs that record what was called, and runs the publisher's upload against a
stand-in for the Hub's client.

## Commands

The checks are in two places, because the records are committed after the commit they
describe (D151). None of these uploads. `<commit>` is the release commit, `<holder>` the
commit that adds its manifest and rehearsal; the rehearsal's `commands` carry the same
lines with the hashes written out.

At the holder, the committed records are checked. `make validate` belongs here: at the
release commit its tree holds the manifest of an earlier commit, and the tip test fails
there by the rule above.

```sh
git checkout --detach <holder>
make validate
make release-manifest-check
make release-rehearsal-check
```

`make release-manifest-check` rebuilds the release commit and compares it with the
manifest; `make release-rehearsal-check` holds the rehearsal to the manifest.

At the release commit, what would go up is built and held to the holder's manifest. The
copy of the manifest goes into `release/`, which git ignores, so the working copy stays
the clean HEAD the publisher asks for; it is the copy a release publishes beside the
archives.

```sh
git checkout --detach <commit>
make release-bundle
(cd release && sha256sum -c SHA256SUMS)
echo "<sha256 of SHA256SUMS>  release/SHA256SUMS" | sha256sum -c
make dataset
git show <holder>:artifacts/release/manifest.json > release/manifest.json
echo "<sha256 of the manifest>  release/manifest.json" | sha256sum -c
uv run python scripts/release_rehearsal.py --built release/manifest.json
```

`make release-bundle` writes `release/` and rebuilds it to compare; `make dataset` writes
`dataset/` and ends in the publisher's dry run. The last line builds nothing: it hashes
`release/` and `dataset/` as they lie and fails if a file is not the one the manifest
names, or if HEAD is not the commit the manifest names (the card the publisher uploads
names HEAD). An archive whose tar is the manifest's and whose gzip bytes are not is
reported as that and is still a failure: the hash the manifest carries would not be the
hash of the file uploaded (D123).

To move the manifest to a new tip: commit everything else, run `make release-manifest`,
then `make release-rehearsal` (which reads the manifest and records its hash), and commit
`artifacts/release/manifest.json` and `artifacts/release/rehearsal.json` with no other
file. The release commit is the first of
the two, and the tag goes there. Do it last on a branch: a rebase or a squash after it
leaves a manifest that names a commit the branch no longer has, and the history check
fails until it is made again (D152).

### The same, by one command

`make release-holder` (`scripts/release_holder.py make`, D174) is those steps with the
checks between them. It uploads nothing, pushes nothing and makes no tag; it makes one
local commit, or none.

- **Which commit.** A commit that differs from its one parent in the two records alone
  releases nothing of its own. The script walks back from HEAD over such commits and
  makes the records for the first that is not one, so run at a holder it names the commit
  the holder names and never the holder. A merge is never walked over.
- **Refused before anything is built:** a detached HEAD; a merge, rebase, cherry-pick,
  revert or bisect in progress; any change or untracked file besides the two records;
  a clone that does not reach the release commit; a credential for the Hub in the
  environment; a tag at a commit that has the release commit's files and is not it;
  another run of the script in the same clone.
- **Refused before anything is committed:** records that name another commit, a
  `content_sha256` that is not HEAD's, a rehearsal read against other bytes of the
  manifest, a lookup that did not answer, a dry run that would not upload, and a HEAD,
  branch or working copy that moved while the records were built. The records then stay
  on disk, uncommitted, with the reasons printed.
- **The commit** holds the two paths and nothing else, whatever else is staged. After it
  the script checks that its parent is the HEAD it started from, runs every check of the
  tip, and runs `tests/test_release_manifest.py`, `tests/test_release_rehearsal.py` and
  `tests/test_release_movement.py` (below) at it. If one fails and HEAD is still that commit, the commit is taken back and the
  branch is where it was.
- `make release-holder-status` says which commit HEAD releases, how many commits of
  records are on it, and whether HEAD is a holder whose records check. It builds
  nothing and exits 1 unless it is.
- `scripts/release_holder.py make --keep-dry-run` keeps the dry run of a rehearsal on
  disk when it is of the same commit, for a run that stopped at a lookup; the verdict is
  worked out again against the new manifest. `--no-commit` stops after the checks.
  `--again` makes the records again at a holder that already passes; a second commit of
  records follows only if a byte of them moved.

**Merging a branch that ends in a holder.** The records of two branches conflict in
every line that carries a hash, and neither side's are the merge's. Merge the branch
without them: `uv run python scripts/release_holder.py release-commit <branch>` prints
the commit the branch releases, which is the branch with its commits of records left
off. The records of the merged tip are made after the last merge, once.

It does not run `make validate` or `make release-manifest-check`; they are the next
steps at the holder.

### Before the hour, a run that stopped, and after the holder

Three commands of the same script (D191). None uploads, pushes or tags, and the two that
are not `make` write nothing.

**Before: `make release-holder-preflight`.** It builds nothing. It lists everything
`make release-holder` refuses before it builds (above), and what that command would
otherwise find out only by failing, some of it at the end of the hour:

- this interpreter cannot import a package of the `dataset` group of `pyproject.toml`,
  which the builders need (the Makefile's targets run under `uv run --group dataset`);
- git has no name and email to commit as, so the last step would fail;
- the folder the builds are made in has less room than the files of one worktree of the
  release commit. That is a lower bound of what is needed, not the need;
- a public source the rehearsal reads does not answer one question now: the Hub's
  listing of the published revision, GitHub's refs, GitHub's API
  (`scripts/release_holder.py preflight` without `--network` asks none). GitHub's API
  is asked as the rehearsal asks it, with the token of `GH_TOKEN` or `GITHUB_TOKEN` when
  one is set: without one the host allows few questions an hour from one address, and a
  rehearsal whose list of releases did not answer is not committed;
- another run holds the lock.

It prints the load average and the processor count, the worktrees git still lists whose
folder is gone, and what a run that stopped left behind. Exit 0 says nothing in the way
was found. It is not a statement that the run will end in a holder: the builds, the
dataset tests and the full lookups are not run by it.

**A run that stopped: `make release-holder-resume`.** `make release-holder` keeps a note
of its progress in the git directory, `lacuna-release-holder.progress.json`, beside its
lock: the release commit, the stage that is running (`manifest`, `dry_run`,
`public_state`, `checked`, `committed`, `tested`), and for each stage that ended the
hash of what it wrote. The note is never in the working copy, a commit or an archive,
and is not a record of the release. The rehearsal is now written in two halves: the
publisher's dry run first, with no lookup, and then the public state. So the dry run,
which is most of the hour, is on disk before the network is asked anything, and a
lookup that fails or a process killed after it costs the lookups alone.

`make release-holder-resume` (`make --resume`) reads the note and prints what it keeps
before it builds:

| Kept | Only if |
|---|---|
| the manifest | the note is of the same release commit; `artifacts/release/manifest.json` on disk has the hash the note has; and it passes every check a new manifest must (`manifest_record_problems`) |
| the dry run | the note is of the same release commit; the dry run in `artifacts/release/rehearsal.json` on disk has the hash the note has; that rehearsal is of the commit; and the dry run would upload. Its verdict is worked out again against the manifest, as `--keep-dry-run`'s is |
| the public state | never: it is read anew by every run |

A kept manifest carries the Hub's listing as it was read when it was built, which the
file's own comparison with the Hub is of; the rehearsal's reading of the Hub is the new
one. Everything after the stages is what `make release-holder` does: the same checks of
the records, of HEAD and of the working copy, the same commit of two paths, the same
tests, the same taking back. With no note, a note of another commit, or files that are
not the ones the note names, `--resume` builds everything and says so. Where the run
stopped tells which command is next:

| The run stopped | What is on disk | Next |
|---|---|---|
| before or in the manifest | HEAD's records, or nothing new | `make release-holder` |
| in the dry run | the new manifest | `make release-holder-resume` keeps the manifest |
| in or after the lookups, or at a check of the records | the manifest and a rehearsal with the dry run | `make release-holder-resume` keeps both and reads the public state again |
| after the commit, in its tests | the holder is HEAD | `make release-holder-verify` runs the checks and the tests the run did not finish |
| the commit was taken back | the records, uncommitted; HEAD as it was | read the reasons printed; `make release-holder-resume` if they were of the public state |

A dry run cannot be resumed inside itself: stopped in the dry run, the dataset tests
run again from their start.

**After: `make release-holder-verify`.** At a holder, made by this clone or another: the
script's checks of the holder (`holder_problems`), a working copy that is the commit,
and `tests/test_release_manifest.py` and `tests/test_release_rehearsal.py`, with no
build and no network. Exit 1 unless all pass. It then prints, with the holder's and the
release commit's ids in them, the steps that follow, and runs none:

1. Before it is sent (D246, "Before the holder is sent" below): `make
   release-holder-sweep`, then `make validate`, both at the holder, in a clone that has
   the history and the tags. Validate is the exit condition. A holder that fails either
   is not sent.
2. Send the holder and nothing after it: `git push origin <branch>`, then
   `git ls-remote origin refs/heads/<branch>` gives the holder's id. A commit of ordinary
   work after the holder is a release commit with no holder, and the records are made
   again.
3. `make release-manifest-check`: the commit the manifest names is rebuilt and its hashes
   are the manifest's. No network.
4. `make release-drift`: what is public has not moved since the rehearsal read it.
5. The hosted workflow's run at the holder ends. It is recorded, green or not, since a
   document cites a run only from its record (D178). On top of the holder, with
   `make post-holder-record RUN="<id>"` and `make post-holder-check`: one commit that adds
   one file under `artifacts/release/observations/<the release commit's id>/` and leaves
   the tip a holder of the same commit (D201, "A run at the holder" below). Or as
   ordinary work, with `make ci-runs RUNS="<id>"` and `make ci-runs-check`, on a later
   branch or before the next holder: a record under `tests/fixtures/ci/` on top of a
   holder unmakes it.
6. Not at a holder: amending it, rebasing it, squashing it into its parent, merging a
   branch that carries its own records (see below, and `release-commit`).

Publishing is not among them: `make release-runbook TAG=...` writes those commands.

### Before the holder is sent (D246)

A holder may change the two records and nothing else. A third committed file that
copies a value out of a record is therefore right until the next holder and wrong at
it, and the holder cannot repair it. The commit of work passes `make validate`, the
hour of `make release-holder` is spent, the holder's own three test files pass (they do
not read the third file), and `make validate` fails at the holder. Before D246 the
steps printed after a holder sent it first and ran validate second, so the failure was
found on the branch. The eleventh wave's tip had such a file: D227's record of the
availability plans copied the rehearsal's read time of GitHub. D246 says which runs
of these commands at that commit ended and which did not.

Two commands, `scripts/release_holder_prevalidate.py`. Neither sends, tags or moves a
branch; each reads commits and not the working copy, and runs tests in a worktree
inside the git directory that it removes.

| when | command | what it asks | exit 1 means |
|---|---|---|---|
| at the commit of work, before `make release-holder-preflight` | `make release-holder-predict` | which tests pass at HEAD and fail at the least holder there can be after it: HEAD's two records with the run's own times (keys ending `_utc`) a day later and the manifest's hash in the rehearsal worked out again, committed on no branch | a test fails at every holder whatever the hour builds: repair the commit of work first |
| at the holder, before it is sent | `make release-holder-sweep` | which committed files still hold a value the holder superseded (carriers), and whether any test that can read the records fails at the holder | the holder is stale: do not send it |

The tests either runs are the files of `tests/` that reach the path of a record, by
their own text or through a script they name (`uv run python
scripts/release_holder_prevalidate.py tests` lists them and why), less the three files
`make release-holder` runs itself (`--holder-tests` adds them). A carrier is not a
fault by itself: a record of a hosted run at an earlier holder and a decision entry
hold old values and are right to. It is stale when a test holds it to HEAD's records,
and the failing test is printed with the carriers its file reads.

The order for an integration, start to end:

1. At the last commit of work: `make release-reconcile
   RECONCILE_ARGS="--require release-commit-missing-holder"`, `make validate`, then
   `make release-holder-predict`. If the prediction exits 1, the file it names must stop
   copying what every holder rewrites; that is a commit of work with a decision entry,
   and this step is run again.
2. `make release-holder-preflight`, `make release-holder`.
3. At the holder: `make release-reconcile RECONCILE_ARGS="--require holder-current"`,
   `make release-holder-verify`, `make release-holder-sweep`, `make validate`. All exit
   0, or the holder is not sent.
4. If one fails: nothing was sent, so the branch on the remote is where it was. Leave
   the holder where it is until the cause is read (`git show --stat HEAD` is the two
   records), then put the branch back on the release commit `make
   release-holder-status` names, repair as a commit of work, and go to step 1. The
   records of the holder that failed are not kept: they are of a commit that is no
   longer the tip.
5. Send the holder; then the steps of the list above from its third.

What neither command is. Not `make validate`: a test that reads git's HEAD and not the
records is outside them, and step 3 runs validate for that reason. `predict` moves only
what a second run of the same commit would move; a file that copies the commit's id or
an archive's hash goes stale when the commit of work moves, which the order of D202
exists for. Values shorter than twelve characters and numbers are not looked for among
carriers. The made-up holder's records were never built, so the holder's own tests are
not judged at it.

The made-up holder is a holder, or `predict` says nothing (D251). At a commit of work
the records on file are about an earlier commit, and a commit that added them with only
the times moved is no holder by `scripts/release_holder.py`: the walk names the commit
of work and the manifest names the earlier one. The first run at this repository, at
`fae7dfb`, gave one flip for that reason, in a test that passes at the real holders. So
the made-up records are also made to be about the commit a holder would release, from
git alone: its id, its tree, the hash of its content, its time, the names of its
archives. The hashes and sizes of the archives and of the dataset stay the earlier
commit's, and the report says `built: false`. Before any test is run the made-up holder
is put to the checks `make release-holder-status` makes of a real one, which build
nothing. `predict` exits 2 and predicts nothing when it fails one, when the history is
cut off below the commit (a shallow clone) so that the commit a holder would release
cannot be told, or when the manifest names no commit. Exit 2 is not a pass: step 1 is
then not done. A test that holds a built hash to something other than the records could
still fail at the made-up holder alone; none is known.

A run written with `--out` under `tests/fixtures/release/prevalidate_*.json` is a
record: `make release-holder-prevalidate-check` makes the part of each that git alone
gives (the superseded values by where they were and by hash, the carriers) again and
compares; it does not run the tests again.

### A run at the holder (D201)

The hosted run at a holder ends after the holder is sent, so the holder cannot hold its
record. `scripts/post_holder_record.py` gives the record a place that does not change
what is released:

- **The folder.** `artifacts/release/observations/<C>/`, where `<C>` is the full id of
  the release commit. The check that the tip is C's content leaves that one folder out
  (`release_manifest.content_digest(observed=C)`), so a commit that adds a file there and
  nothing else is walked over as a commit of records is, and the tip is a holder of C
  before and after. C's own tree cannot hold a folder named for C, so no manifest's
  `content_sha256` changes. The folder of an earlier release commit is ordinary content:
  hashed by the manifest and packed in the source archive.
- **What it may hold.** Files named `<run id>.json`, each the bytes the script writes: the
  record `scripts/ci_runs.py --fetch` makes of the run, the holder the run was of, the
  release commit, and the place in a chain (`sequence`, and `previous` with the SHA-256
  of the record before). Anything else there fails the check of the tip, in a shallow
  clone too.
- **The stale holder.** A run is filed under C only if its commit releases C and holds
  C's manifest. A green run of an earlier release's holder cannot be put on top of this
  one: under this folder the history refuses it, and under its own folder the file is
  content and the tip is no holder. It is recorded as ordinary work before the next
  holder: `make post-holder-record RUN="<id>" CARRIED=1`.
- **The chain.** A record is added once, by a commit after the holder it names, and is
  never changed or removed; the history is read for that wherever the clone has it. The
  run of the commit that holds a record is again a run after it. Its record is the next
  link, or none: `make post-holder-status` names the commit whose run is not recorded.
- **What it is not.** Not a record of the release (the manifest and the rehearsal are),
  not a statement that the run was green (each conclusion is printed), and not checked
  against GitHub after the host stops serving the run (`make post-holder-live` while it
  does). `docs/CI-RUNS.md` lists none of these runs: the page is a file of the release.

#### The folder, attacked (D215)

The folder is the one place a commit on top of a holder may write, so each way of
writing something else there was tried on a toy repository
(`tests/test_post_holder_adversarial.py`). The ones below passed as a holder that
checks before D215 and are refused now. No check was loosened; every record committed
before D215 passes as it is.

- **A record with one more key.** `scripts/ci_runs.py`'s check holds a record of a run to
  agree with itself, not to its keys: a record with a key the script never writes, of
  any size, was passed, and could hold a file of source outside the content hash. A
  record now has the keys `--fetch` writes and no other at every level, strings of one
  printable line, finite numbers, and a bound on its bytes
  (`post_holder_record.shape_problems`). The two bounds are conventions of the script.
- **Two records in one commit, or the second before the first.** A chain in the tree
  that was never written as one. Each record is added by a commit after the one that
  added the record it names.
- **A history git was told to read otherwise.** With `git replace` or a file of grafts in
  the clone, the commit that removed a record is read as another and no command reaches
  it. Such a clone is refused, whether or not its tree holds an observation. A push
  sends neither, so this is a check of the clone at hand.
- **A record of the last release removed or rewritten as ordinary work.** That folder is
  content of the next release, so no hash the next holder compared moved, and the
  holder read the history of its own folder only. A holder is now held to every folder,
  `make release-holder-preflight` says so before a build, and `make release-holder`
  builds nothing there.
- **An entry that is no file** (a commit of another repository under a record's name) was
  refused by an exception; it is refused with its mode, as a link is.

**Removal.** There is none. A commit that removes or changes a record is refused and is
never made good by a later one: not by a revert, not by the same bytes added again, not
by a new record in its place, not by a new release on top. Every holder of that history
fails from then on, and so does `make test`. The way back is a branch without the
commit, which is possible until it is sent. After that it takes a rewritten history or
a dated decision that changes the rule; the script has no switch for either.

**What is still passed, and is asserted as passing.** A record forged whole, in the
script's bytes, of a run that never was: only `make post-holder-live` says otherwise,
while the host keeps the run. A last record rewritten in a commit that was amended or
dropped before it was sent: no later record names it and no history holds the commit.
What fits in the strings the script does write (names of jobs, steps and tests), one
bounded line each.

### The last link (D217)

The commit that holds a record is sent, and the host runs the workflow at it. A record of
that run is one more commit, with one more run. So at a tip that is a holder, the run at
the tip is in no file of the tip's tree. This is how the rule of D201 is built, not a
step left out, and nothing below changes it. `scripts/post_holder_chain.py` says it,
reads the run, and carries it to the next release:

- **`make post-holder-chain`** (no network, writes nothing; `JSON=1` for one object on
  standard output). For each release commit with a folder of observations, and for the
  commit HEAD releases, the commits on top of it that release it, what each added, the
  runs recorded at each, and one word:
  `recorded` (a record of a run at it is in this tree);
  `noted` (none in the tree; a note of this clone holds one);
  `open-inherent` (the last link, and HEAD is on the chain: a commit that recorded its
  run would be the new last link);
  `open-carriable` (the last link of a chain that work has followed: its run can be
  recorded now, with `CARRIED=1`);
  `open-earlier` (not the last link, no run recorded: commits sent together get one run,
  at the newest, so there may be none).
  A chain is closed when its last link is `recorded`. A chain HEAD is on is never
  closed, and a test holds that for this repository at every commit.
- **`make post-holder-last-link`** (GITHUB_TOKEN). What the host says ran at each last
  link the tree does not record: the run's id, attempt, status and conclusion. It
  writes nothing, and exits 1 unless each has one run and it succeeded. The report
  written outside the tree at the end of a release quotes this output and the JSON of
  the chain; neither can be a file of the release.
- **`make post-holder-note RUN="<id>"`.** The record of the run, kept as a git note on
  the commit the run was of, under `refs/notes/lacuna-post-holder`. A note is in no
  tree and changes no commit id: the tip is the tip it was and a holder still, and no
  commit is made for the host to run. `make post-holder-notes-check` holds a note to
  the script's bytes, to a holder of the release commit it names, and to having been
  added once.
- **`make post-holder-carry RUN="<id>"`.** The first step of the next release's work:
  with a commit of work on top, the noted record goes into the tree as ordinary work,
  by the rule of `CARRIED=1` above. The next release's content hash holds it, and the
  old chain is closed, one release late.
- **`make post-holder-carry-rehearsal RUN="<id>" FILE="<the exported note>"`** (D249; no
  network, writes nothing in this clone). The carry walked first in a clone of HEAD that
  is thrown away: the file and its note held to the two hashes the report names
  (`FILE_SHA256`, `NOTE_SHA256`), the note's commit held to being the last link with no
  record in the tree, the import, the refusal at a holder, the carry on a commit of work,
  and the checks after it. It prints the path and the SHA-256 of the record the carry
  will write, so the real commit, which is never undone (D215), can be held to them.
- **`make post-holder-carry-sequence CARRIES="<run>:<file>:<hex>:<hex> <run>:<file>:..."`**
  (D264; no network, writes nothing in this clone). For a wave that owes more than one
  carry: each rehearsed alone as above, then all made one after another in clones of HEAD
  that are thrown away, in the order given (oldest holder first) and in every other. Each
  record is held to the bytes its rehearsal alone foretold whichever carry is made first,
  and the tree after the last carry to being one tree in every order. It prints each path
  and SHA-256 and what `status` lists as owed after all of them.

What a note is worth. Less than a file. It is outside every content hash and every
archive; a clone has it only after
`git fetch origin 'refs/notes/lacuna-post-holder:refs/notes/lacuna-post-holder'`; it is
on the host only if someone sends that ref, and the script never does; whoever can send
the ref can replace it, and the check sees only the history of the ref that the clone
has. `make validate`, the holder checks and the manifest do not read notes: a holder is
not made or unmade by a ref outside its history. Whether sending a notes ref starts the
workflow was not tried (GitHub documents the push event for branches and tags). Without
a note, the same run is recorded from the host with
`make post-holder-record RUN="<id>" CARRIED=1` while the host serves it; the note only
removes the dependence on the host's retention and on someone remembering the id.

### Notes: who keeps them and whether the ref is sent (D231)

A note lives in the clone that made it. The wave-10 tip's note was in one clone, and a
fresh clone had none. `docs/POST-HOLDER-NOTES-POLICY.md` lays out the four choices for the
owner, what a send of the ref would do, how a run is carried, and what the last link
still cannot have. `scripts/post_holder_notes.py` holds to it:

- **`make post-holder-notes-policy`.** The choices, the default and the owner's choice.
  The default sends nothing. The ref may be sent only if the owner sets `send-ref`.
- **`make post-holder-notes-status`** (`REQUIRE=1` to fail while a run is due). The notes
  of this clone and every last link the tree does not record, with the step that pays it.
- **`make post-holder-notes-export RUN="<id>" OUT="<path>"`** and
  **`make post-holder-notes-import FILE="<path>"`.** The note as a file kept beside the
  report, outside every working copy, and attached in the clone that does the next
  release. Every change of the file is refused.
- **`make post-holder-notes-remote`**, **`make post-holder-notes-send-plan`**,
  **`make post-holder-notes-trigger-check`.** What the remote has, what stops a send or
  the one command for a person to run, and, after a send, whether the host started a run
  at a commit of the ref. The script runs no send.

`make dataset` ends in `scripts/publish_dataset.py --dry-run`, which runs the dataset
tests, the validator and the privacy scan itself, lists every file that would go up, and
exits 1 if a real upload would refuse (a card not built from a clean HEAD).

Publish. Not run here: no Hub credential was present (the manifest records it), and the
release is the owner's decision. Each needs a login first (`uv run --group dataset hf auth login`, `gh auth login`).

```sh
# The dataset. Tag the published state first, as D106 did, then upload.
uv run --group dataset hf repos tag create caiotheodoro/lacuna-capture-histories <tag-of-current-state> --repo-type dataset
uv run --group dataset python scripts/publish_dataset.py --yes-upload --public
# The publisher does not remove files. If the manifest's hub.only_on_hub is not empty,
# those files are deleted on the Hub by hand, in a commit of their own (D106).

# The archives, to a GitHub release of the tagged commit.
git tag -s <tag> <commit>
git push origin <tag>
gh release create <tag> release/*.tar.gz release/SHA256SUMS release/RELEASE-INDEX.json \
  release/manifest.json \
  --notes-file release/RELEASE-INDEX.md --verify-tag
```

None of these was run. The `hf` line was read against `--help` of the `hf` that
`uv.lock` pins; the `gh` line is written from that tool's documented form, and the
manifest it attaches is the holder's copy made above, not `artifacts/release/manifest.json`
of the release commit's checkout, which is an earlier commit's; the two `git` lines
create and send a tag and were not run; the
`scripts/publish_dataset.py` line was run with `--dry-run` in place of
`--yes-upload --public`, and the rehearsal holds what it printed. The same lines, with
the commit's hash and archive names filled in, are under `commands` in
`artifacts/release/rehearsal.json`. When its `dataset_current_state_is_the_tagged_revision`
is true, `main` on the Hub still holds the files of the published revision, that
revision's tag is the tag of the current state, and the `hf repos tag create` line is
not needed.

## The order of the evidence and the holders (D202)

Three runs say that a tree works, and none is part of `make validate`: `make repro-fresh`
(a clone reproduces), `make rig-smoke-record` (the rig runs) and `make
dataset-tests-profile` (the dataset tests, timed). Each writes a record that names the
commit it ran. Two rules above tie a knot around them:

- a record is a file, so the commit that holds it is not the commit it names, and a
  commit after the holder leaves a tip that is not one (D200 left `make repro-fresh`
  unrun for this reason);
- the evidence is to be evidence of the commit whose content is released. Since D310
  `make validate` can pass at ordinary work, so validation no longer forces this order;
  the order does. A run is therefore made at H1, and its record is carried into the tree
  only by E and H2. D188's report of `f00de30` remains the historical record of the old
  rule, when a report before the holder was `failed` on the two holder tests.

`scripts/release_evidence.py` is the order that unties it, with the checks between its
steps. It adds no run of its own and uploads, pushes and tags nothing.

| | commit | made by | holds |
|---|---|---|---|
| C | the last commit of work | the work | everything but records |
| H1 | the holder of C | `make release-holder` | C's files and the two release records |
| | | `make release-evidence-run KIND=...`, three times, at H1 | nothing in the tree: each record is written into the git directory |
| E | the evidence commit | `make release-evidence-collect`, `make release-evidence-register` and the written half of the registration by hand (D261), `make release-evidence-commit` | H1 plus the records of the runs and the lines that register them, and no other change |
| H2 | the holder of E, the tip | `make release-holder` | E's files and the two release records |

`make release-evidence-plan` says where HEAD is in this and what follows. The order costs
the holder twice, each most of an hour. Nothing cheaper leaves both a report that could
pass and a tip that is a holder: the report must be of a holder and must be committed
after it. `scripts/release_holder.py` is unchanged and its rule is unchanged: H2 releases
E, the archives are named for E, and a tag goes at E.

**What the records at H2 are records of.** They name H1. H1 is not H2 and is not the
commit H2 releases, and no arrangement of commits makes it so. What is true instead is
read from git and said in one word for each record (`make release-evidence-status`):

| word | the record's commit and the ref | holds |
|---|---|---|
| `exact` | are one commit | yes |
| `same-content` | differ in the two release records alone: one is a holder of the other, or both hold the same commit | yes |
| `evidence-only` | differ, beyond that, only in records of runs and in the files that must change to register one (`RECORD_PATTERNS`, `REGISTRATION` in the script); the paths are listed | yes |
| `inputs-equal` | other files moved, and none the kind reads: for the rig the four things its manifest hashes, for the dataset profile the files it holds hashes of. A report of a clone is of the whole tree and never gets this word | yes |
| `stale` | a file the run read has moved; the paths are named | no |
| `unknown` | the record's commit is not in the clone | no |

A record holds only if its commit is also in the ref's history: a squash keeps the files
and loses the commit, as it does for the manifest. So the records at H2 are
`evidence-only`: the runs saw every file of the release but the records themselves and
the lines that register them, and the status prints those paths. That is weaker than
`exact` and is all that can be had; it is said, not hidden.

What that yes does not say (how `evidence-only` differs from `exact` for a reader, the
`dataset` step a report was not asked for, one attempt, one machine) is said claim by
claim by `make evidence-completeness`, and `docs/EVIDENCE-COMPLETENESS.md` is the page
on it, with what an integration runs for stronger evidence (D216). A report kept
outside the tree, which is the only place an `exact` one can be, is read by `make
evidence-out-of-tree`; `docs/EVIDENCE-OUT-OF-TREE.md` says what such a file is held to,
when two are two attempts, and where it may be committed (D230).

**After a holder-only commit.** A commit that changes the two release records alone
(records made again, a third holder) changes no word and no verdict: the two paths are
left out of every comparison, as `content_sha256` leaves them out.
`tests/test_release_evidence.py` holds this. Any other commit after H2 makes the report
of the clone `stale` and unmakes the holder, and both say so.

**After a commit of observations (D201, D214).** `scripts/post_holder_record.py` records
the hosted run at a holder in a commit on top of it that adds one file under
`artifacts/release/observations/<the commit the holder releases>/`, and the holder's rule
walks over that commit: the tip is a holder still. The walk here now takes the holder's
word for it (`release_holder.release_commit` and `holders_of`, not a rule of its own):
such a commit is printed with the role `observation`, and that one folder is left out of
every comparison at a ref that releases the commit it is named for, as `content_sha256`
leaves it out. So no word, count or verdict changes between a holder and a commit of
observations on top of it. Three things keep this from being a hole:

- only the folder named for the commit the ref releases is left out. A file under the
  folder of any other commit is work, as it is for the holder, and makes the report of
  the clone `stale`; so is a commit that adds an observation and changes anything else;
- observations with no commit of the two release records under them make no holder;
- since the folder is outside the comparison, what it holds is checked instead: the
  status runs the checks of `scripts/post_holder_record.py` (the files, then the
  history) on the folder and exits 1, naming each problem, when one fails: a file that
  is not a record, a record changed after it was committed, a record taken out.

An observation made between H1 and E (the hosted run at H1 ended before the records were
committed) is, from E on, content of the release. A record of H1 is then `evidence-only`
at H2 with the observation's path among those listed, and only for a file with a
record's name in the folder of a commit that a holder in the ref's own chain releases;
`run`'s note of the tree and `commit` treat H1 and the commit of observations on it as
one tree. The status reads git and no network: whether an observation is what the host
holds is `make post-holder-live`'s to say.

Until D214 the walk did not know these commits. At `3dfca81`, the wave-9 tip (the second
holder `97ef80e` and one commit of observations), `make release-evidence-status` said
`is not a holder`, called the report of the clone `stale` for the one observation file,
and exited 1, while `release_holder.py status` and `verify` passed there; `plan` placed
that tip at C. Both now say what the holder says, and `tests/test_release_evidence.py`
holds the status to that commit. The walk also took a commit that changed only a file
that registers a record (one line of the log) for a commit of evidence, and so named a
commit before `d56382e` as the last commit of work at that tip; a commit of evidence now
needs a record of a run in it.

**A record that holds says what its verdict says.** A `failed` report that holds is a
failed report of this tree: the status names it and exits 1. Exit 0 needs a holder and,
for each of the three kinds, a record that holds and passed. A report says which steps
it was not asked for (`not requested`), and the status repeats it. Records of hosted runs
(`tests/fixtures/ci/runs`) are read and classified the same way when on file and are not
asked for: a hosted run is of a commit that was sent, and this script sends nothing.

**The runs, and a run that stopped.** `run` refuses a working copy with any change, and
refuses to reproduce a clone at a commit that is not a holder. Every path a run writes
is under the git directory, so the working copy is still the commit when the next run
starts and when the dataset profile asks for a clean tree. A note beside it (never in
the working copy, never committed) holds, for each kind, every attempt: its state, its
exit status, the file it wrote and that file's hash. A kind that ended, passed or not,
is not run again unless `--again` is given, and the earlier attempt then stays in the
note and on disk; `collect` names every attempt it does not copy so that the
registration can say it. A run that stopped is taken up: the clone with the report's own
`--resume` (no step that ended runs twice, D188), the other two from their start. A run
during which HEAD moved or the working copy changed is of no commit and is not kept as
ended. A note of a tree with other files is never used and never written over; `--new`
moves it aside. A holder made again has the same files, so the note stays.

**What is seen of a call that stopped (D240).** A Ctrl-C is written into the note as
`stopped`. A script that was itself ended (a closed session, a kill) writes nothing: the
attempt stays `running` with the id of the process that began it, and is known to have
stopped by that process being gone. Until D240 the note was shown by nothing but the
next `run`. `plan` now prints every attempt in it, reading the file and writing nothing;
it no longer asks for a kind whose last attempt ended at this tree; `run` refuses to take
up an attempt whose process is alive; and `collect` says of each record it copies how
many times its attempt stopped and why, and names an attempt that began after it and
did not end. A record of the rig or of the dataset profile does not say that its
attempt was started more than once, so that line of `collect` goes where the record is
registered. At the last holder `plan` also says, in the words of
`scripts/post_holder_chain.py`, what the tree holds of the hosted run at the tip: nothing,
and cannot (D217), or a note. `docs/EVIDENCE-ORDER-RUNBOOK.md` is the order as commands,
one row a step, with what is checked between two steps; `make release-evidence-rehearsal`
takes every row on a toy repository with stand-ins for the holder's builders, the runs
and the host. It holds the order and the words, and is not a run of anything.

**The order as a table, and what a walk left behind (D268).** `scripts/evidence_order.py`
holds the order as data: each step, the steps it needs and where it writes, with eight
rules. `make evidence-order-model` prints it, and `tests/test_evidence_order.py` fails
if the table, `scripts/release_evidence.py`, the registering commands and the rows of
`docs/EVIDENCE-ORDER-RUNBOOK.md` stop saying one order. Three commands follow from it;
none sends, tags or moves a branch.

| when | command | what it asks | exit 1 means |
|---|---|---|---|
| at the last commit of work, with `make release-holder-predict` | `make evidence-order-predict` | which tests pass at HEAD and fail once a record of a run is placed: in a worktree it places a made-up timing and a made-up second attempt of the clone as `collect` would, runs the registering commands and runs the test files that can read a record, before and after | a test, or a file a registering command writes, stands between a record and the tree and no entry says so: a commit of work repairs it now, not after the runs |
| between R6 and R8, records in the working copy | `make evidence-order-closure` | whether the changes are a whole commit of records: every record of this holder, whole, with its entry and its generated lines; a first attempt beside the report it repeats and not a copy of it; no record taken out; nothing changed that is not a path of evidence | the copy is partial, or a file follows from a record and the order cannot place it (rule 7) |
| at R10, and at any tip | `make evidence-order-walk` | the commits of the walk by role, what each commit of records placed, and for each kind whether a record that held and passed at the tip before this walk has one here | the walk is out of order, or a kind `regressed` (rule 8) |

A made-up record is not a run, and `predict` says nothing of whether a clone reproduces.
`walk` at the thirteenth wave's tip, `854f2f6`, says `dataset-profile` regressed against
`19a12b1`, which is what `make release-evidence-status` exiting 1 there meant and did not
say; at a commit of work it says what is owed and judges nothing. The tests `predict`
finds and an entry already names are listed in `OWED` of the script; the list is not a
waiver, and a line leaves it when its test no longer flips. None of the three is part
of `make validate`.

**A kind that was not run (D229).** `plan` asks for a kind only when no record of it in
HEAD holds there and passed. `collect` used to return 1 for every kind with no attempt
that ended, asked for or not, which is what D226 met for the rig. It now names such a
kind in one line (not run at this tree, no record copied, the record it stands on, that
record's commit and its word) and returns 0 if the kinds that were asked for were
copied. `--require-run KIND` keeps it at 1 until the kind has run at this tree. For the
rig, `make rig-inputs-equal` says what the word `inputs-equal` compared and what a run
reads beyond it, and `docs/RIG-INPUTS-EQUAL.md` is the page.

**A run of the rig at a holder (D241).** `make rig-run-steps` prints the commands in
order: `make rig-run-gate` (every reason not to start, read from git, the files on disk
and docker commands that read), the run, the collection with `--require-run=rig-smoke`,
the registration, `make rig-inputs-equal-doc rig-run-envelope-doc`, the commit, the
holder, and last `make rig-run-envelope` asked for `record-of-its-commit` and
`run-at-this-holder`. `docs/RIG-INPUTS-EQUAL.md` and `docs/RIG-RUN-ENVELOPE.md` list the
rig records on file and are held to their scripts by tests, so a new record changes
both; they are among the paths `commit` allows (`REGISTRATION`), which they were not
before D241, when a commit of a rig record would have left a holder at which
`tests/test_rig_inputs_equal.py` fails. No run of the rig was made for D241.

**A record that holds a hash of a file it read (D270).** The timing of the dataset tests
and a rig record hold the hashes of their inputs, and `make owner-decision-packets`
(D258, D274) lists, for each file one of its options edits, the working-copy files git sees that hold its
hash. A record of this tree placed in the tree is therefore a new name in those lists
wherever an input is such a file, and `tests/test_owner_decision_packets.py` holds the
record and the page to their script. `tests/fixtures/repro/owner_decision_packets.json`
and `docs/OWNER-DECISION-PACKETS.md` are among the paths `commit` allows
(`HOLDER_SCAN`, part of `REGISTRATION`); `collect` names the target.
`tests/test_evidence_placement.py` places a made-up timing of this tree over the file,
writing nothing, and holds that what moves is a path a commit of records may carry.

**The commit.** `commit` refuses any change outside the paths of evidence, a commit with
no record in it, and a record that names a commit whose files are not HEAD's; it commits
by path and takes the commit back if it is not one of records alone.

What it does not do: the written half of the registration (the names in
`tests/test_repro_record.py` and `tests/test_repro_runs.py`, the entry in the log) is
written by hand between `collect` and `commit`. The generated half (the tables of
`docs/REPRODUCE.md` and every other file a script writes from the records) is
`make release-evidence-register`, and `commit` refuses a working copy in which a record
was copied and a file that reads it was not written again (D261); whether a record's content is true is for the record's own tests;
the pass rule of the dataset profile here is the run's own flags, and whether the record
agrees with itself is `make dataset-tests-profile-check`'s. No run was made for D202
itself, which ran the order on a toy repository by the tests; D213 walked it on this
repository for the first time.

At `2e8523e`, the wave-8 tip, the status exits 1: of the records on file none of the
reports of a clone and not the dataset profile hold, and three rig records are
`inputs-equal` and passed (`tests/test_release_evidence.py` holds these to the commit).

## What moves when the holder is made again, and a stale holder

Every archive is named for the release commit, and every member of it has the commit's
id in its path and the commit's time as its mtime. The dataset's card names the commit.
So after any commit, making the holder again moves every hash of the bundle and the
dataset's digest, whether or not a file of that part changed. Two manifests side by side
say that everything moved and not what did. `make release-movement`
(`scripts/release_movement.py`, D190) reads it from git instead: for the release commit
and the commit that the manifest in its own tree names (the release before it), each
component moved in content if a member was added, removed or changed, and in label
alone if not. It prints the members that moved. It builds no dataset, makes no gzip,
reads no network and writes nothing.

Before this the tip was held to the manifest by `content_sha256` alone, which is read
from HEAD's tree. The hashes of the bundle beside it were checked only by the rebuild
(`make release-manifest-check`), which is not part of `make validate`. Records copied
from the last holder with the new commit's id, tree and content hash written over them
passed every check `make validate` ran; `tests/test_release_movement.py` builds that
copy on a toy repository and shows it. At a holder the script now checks, and
`make test` and `make release-holder` hold the records to:

- **The bundle.** The tar of every component is packed again from the release commit and
  its hash is the manifest's `tar_sha256`, with the number of members and the archive's
  name.
- **The label.** A component with no member moved, packed from this commit's files under
  the last release commit's name and time, has the `tar_sha256` the last manifest
  recorded. The two manifests are thereby held to agree on every byte they share.
- **Two manifests.** No archive name or hash of the last manifest is in this one; the
  dataset's digest and card differ; no frozen file's hash moved or left. Where the
  records were made again for one commit, the bundle and the dataset are the same.
- **The dataset.** A file that was a copy of a file of the last release commit, whose
  source did not move while `scripts/build_dataset.py` and `src/` did not either, has
  not moved; if nothing moved outside `tests/`, `paper/` and `.github/`, the card alone
  moved. The other files that moved are listed with whether a source of theirs moved.
- **The times.** Every lookup of a public state in the two records was made after the
  release commit and before the holder, with five minutes allowed for two clocks.
- **The rehearsal.** What `make release-rehearsal-check` holds, and: the dry run's card
  line names the commit, the branches and tags "at the commit" and the archives "already
  released" are what the recorded refs and releases give, and the lists of the comparison
  with the Hub are the manifest's where the rehearsal says the two comparisons agree.

At a commit with no holder the script says what will move when one is made and runs the
label check and the bundle check of the manifest in the tree; it exits 0 if they hold.
That the commit has no holder is `make release-holder-status`'s to say.

`tests/fixtures/release/holder_chain_7e63ea4.json` is the same report for every holder on
the first-parent line of `7e63ea4` whose two records have the present schemas, written by
`scripts/release_movement.py chain --through 7e63ea4 --out` and made again from the
history by `make release-movement-chain-check` and by `make test`. Its `left_out` names
the holders with records of an earlier schema, which are not held to these checks. The
record ends at a named commit, so a holder made later does not change it.

A holder made later is in no record until one is written that ends at it, and that is a
commit of ordinary work after the holder, since a holder holds the two release records
alone. `tests/fixtures/release/holder_chain_2e8523e.json` is the record through the
holder of the wave-8 tree (D211): its first rows are the earlier record's, unchanged, and
the same target and `make test` make it again from the history.

Not shown by any of this: the gzip bytes and the dataset are not built, so
`make release-manifest-check` is still the only check of them. The lookups cannot be made
again. Records forged in every field, times included, by someone who also packed the tars
pass; what is refused is a record that is stale, was edited in part, or was made at
another commit. The two rules about the dataset rest on what `scripts/build_dataset.py`
reads today, which no test derives from the script.

## Not checked

- No upload was made, so no host's handling of an archive or of a new dataset revision
  was seen.
- The manifest's comparison with the Hub reads the hashes the Hub lists. The rehearsal
  downloads the published revision and hashes it, at the time it records; what the Hub
  serves after that was not seen.
- The dry run stops before the upload: `create_repo`, the visibility check and
  `upload_folder` of `scripts/publish_dataset.py` were not exercised against the Hub.
  Since D180 they are run against a stand-in for the Hub's client
  (`tests/test_release_drift.py`), which shows the order of the calls and what is passed,
  not what the Hub does with them. That the Hub refuses a commit whose named parent is
  not the head is the documented behaviour of `upload_folder(parent_commit=...)` in the
  `huggingface_hub` that `uv.lock` pins, and was not seen.
- `make release-drift` compares listings and refs at the time it prints. It downloads
  no file, so a file the Hub serves with other bytes than it lists is seen by the
  rehearsal and not by it. It does not read the Hub's or GitHub's history: a state that
  moved and was moved back between two readings is not seen. Rate-limited JSON reads are
  retried only within the named backoff budget. A successful public state may be kept in
  the local git-metadata cache and `--offline` reads only that cache; either use is typed
  `cached-public-state` when live lookup fails, is never current evidence, and yields
  `degraded` (exit 2), never `unmoved`. A cache miss or corrupt cache is unavailable
  evidence and remains `unknown`.
- The runbook was run against stand-in programs only. Its `check` stage has not been
  run in a clone, and its upload stages have not been run at all.
- The `gh` and `hf` lines were not run, with or without a credential, and neither was
  `git tag` or `git push` of a tag.
- `make release-holder` reads the working copy and HEAD before and after it builds, not
  during: a change made and undone while it runs is not seen. Its lock is per clone; two
  clones of one branch can each make a holder, and the second push is refused by the
  host, not by the script.
- `make release-holder-preflight` asks each public source one question, at the time it
  is run; the rehearsal reads more (every published file, the list of releases) and
  later. Its disk figure is the bytes of the commit's files, less than a build uses. It
  does not build, import the builders or run a test. D191 did not run it, `--resume` or
  `verify` with the real builders: `tests/test_release_holder.py` runs them on toy
  repositories with stand-ins for the two scripts.
- `--resume` trusts the note in the git directory as far as the hashes in it: a manifest
  or a dry run on disk with the note's hash is taken to be the one that run built. A
  person who edits both the file and the note is not stopped by `--resume`; the records'
  own checks and tests still run on what is committed. A kept manifest's two builds were
  made before the stop and are not made again.
- Which commit is the holder is not written in any file: it is the commit that adds the
  two records, and `git show <holder>:...` followed by the hash line fails if the wrong
  one is given.
- The tags the tag check reads are the clone's. A tag on GitHub that the clone has not
  fetched is not seen by it; the rehearsal lists the remote's tags at the release commit
  at the time it records, and not those at a holder, which did not exist yet.
  `make release-drift` reads the remote's tags when it is run and holds each to the
  holders (D180).
- The history check does not run in a shallow clone that stops short of the release
  commit, which is what this repository's CI checked out until D170.
- Byte equality was shown on one machine. Another zlib may give other `.tar.gz` bytes
  (D123).
