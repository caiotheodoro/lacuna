# Release: what is built, how it is checked, and the commands that would publish it

Nothing here uploads anything. `scripts/release_bundle.py`, `scripts/release_manifest.py`
and `scripts/release_rehearsal.py` have no code that could; `scripts/publish_dataset.py` uploads only with `--yes-upload`,
typed by the person who decided to publish. Publishing is the owner's step.

No hash, count or size is written in this file. They are in
`artifacts/release/manifest.json` and `artifacts/release/rehearsal.json`, for the commit
those files name, and in the index of a bundle (`release/RELEASE-INDEX.json`, not committed).
What the checks below returned when they were typed is in `artifacts/release/walk.json`,
for the holder that file names, when one is committed.

## What a commit builds

| Thing | Built by | From | Goes to |
| --- | --- | --- | --- |
| `release/`: one `.tar.gz` per component, `SHA256SUMS`, `RELEASE-INDEX.json`, `RELEASE-INDEX.md` | `make release-bundle` | the commit's tree, as git stores it | a GitHub release; `artifacts-open` may also go to Hugging Face |
| `dataset/`: the Hugging Face dataset | `make dataset` | the working copy, which the publisher requires to be a clean HEAD | `caiotheodoro/lacuna-capture-histories` |
| `artifacts/release/manifest.json` | `make release-manifest` | both of the above, each built twice in a clean worktree of the commit | this repository |
| `artifacts/release/rehearsal.json` | `make release-rehearsal` | the publisher's dry run in a clean worktree of the manifest's commit, and what the Hub and GitHub serve to anyone | this repository |
| `artifacts/release/walk.json` | `make release-walk` | the two lists of checks of the rehearsal, run in a fresh clone of GitHub at the commit that holds the two files above | this repository, in the commit after that one |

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
the release commit, so the holder may add either and nothing else. The walk of the
holder (below; D162) is the third path left out: it names the holder, so it is added by
the commit after the holder, alone, and the next holder removes it.
`tests/test_release_manifest.py` computes the same hash of HEAD and fails if the two
differ, so it runs in `make validate` and reads nothing older than HEAD: a shallow clone
checks it. It fails when

- a commit made after the holder changes any other file, which is every commit of
  ordinary work: the manifest then names a commit that is not the one checked out;
- the manifest was committed together with another change;
- the manifest was written for an earlier commit than the tip's parent, or its
  `content_sha256` is not its commit's.

So `make validate` passes at a holder and at a commit that changes only the manifest
or the rehearsal again, and fails everywhere else until `make release-manifest` is run at
the tip and its output committed alone, or with the rehearsal made after it. That is the cost of the rule and it is meant: a manifest that
names another commit is a failure a reader sees, and not a file that looks current. A
pull request whose base has moved fails for the same reason, since the commit CI checks
out is the merge. `scripts/release_manifest.py --tip` is the same check by hand, and the
script refuses to write the manifest of a commit that is not HEAD's content to the
committed path (`--out` elsewhere takes it).

### What the content hash does not say

Three things can be wrong while every file of HEAD is the release commit's. Each has a
check, run by `make validate` (`tests/test_release_manifest.py`) and by `--tip` (D152).

- **The release commit is not in the history.** A rebase, a squash merge or a cherry-pick
  keeps the files and gives the commits other ids. The manifest then names a commit that
  a reader of the branch cannot fetch, and the archives are named for it. The check
  fails unless the named commit is an ancestor of HEAD. A shallow clone that does not
  reach the commit cannot tell: it passes there, and `--tip` prints that the history was
  not checked. The CI of this repository checks out one commit, so CI does not run this
  half; a full clone does.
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

No archive carries a manifest, a rehearsal or a walk (`NOT_PACKED` in `scripts/release_bundle.py`).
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
the dry run would upload, the Hub serves the build but for the card, no file is on one
side only, no tag is at the commit and none of its archives is released.

## The walk

The manifest cannot name the commit that holds it, and the rehearsal cannot either, so
the lines under Commands carry `<holder>` as a blank. `make release-walk` fills it in and
types the lines (D162). Run at the holder, after the holder is pushed, it

- clones the repository from GitHub into a temporary directory, without the machine's
  git configuration (so with no rewritten address and no stored credential), with no
  credential in the environment it gives to any line, and reads the holder's own manifest and
  rehearsal from the clone;
- refuses unless the commit is a holder (its manifest's commit is behind it and is its
  content but for the records) and the rehearsal's commands are the ones
  `scripts/release_rehearsal.py` writes for that manifest, so an edited line is not run;
- runs `check_at_the_holder` and then `check_at_the_release_commit`, each line with
  `bash -c` in the clone, in order, and stops at the first that fails;
- runs no line of `login`, `dataset` or `github_release`. They are written into the file
  as not run. For the tools they name it reads `--help` and records whether the words
  the lines use are there; a tool that is not installed is recorded as not read.

`artifacts/release/walk.json` holds the holder's id, the release commit, the hashes of the
two records the holder holds, each line as written and as run, its exit status and the
last line it printed (without the clone's path or a count of seconds), the names of the
variables kept from the lines, and `all_passed`. A line after one that failed has no
exit status. `--logs DIR` keeps the whole output of each line; it is not committed.

The file is committed alone, in the commit after the holder. It is one of the three paths
a commit may add to the release commit's content, so `make validate` passes there as at
the holder. `make release-walk-check` and `tests/test_release_walk.py` hold a committed
walk to the two records beside it and to the holder it names where the clone has that
commit: every line of the two lists returned 0, the clone was of GitHub, and no line that
uploads was among those run. A holder that was not walked has no such file, and nothing
fails for its absence; `make release-manifest` removes the walk of an earlier holder, so
a walk in the tree is never of another holder than the one its hashes name.

What the walk is not: a second machine (it ran where the records were made, so the
`.tar.gz` bytes it compared came from the same zlib, D123), a publish, or a reading of
what the owner's login would be allowed to do.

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

To move the manifest to a new tip: commit everything else, run `make release-manifest`
(it removes the walk of the holder before, if one is there),
then `make release-rehearsal` (which reads the manifest and records its hash), and commit
`artifacts/release/manifest.json` and `artifacts/release/rehearsal.json`, and the removal
of `artifacts/release/walk.json`, with no other
file. Then push that commit, run `make release-walk`, and commit
`artifacts/release/walk.json` alone. The release commit is the first of
the two, and the tag goes there. Do it last on a branch: a rebase or a squash after it
leaves a manifest that names a commit the branch no longer has, and the history check
fails until it is made again (D152).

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

## Not checked

- No upload was made, so no host's handling of an archive or of a new dataset revision
  was seen.
- The manifest's comparison with the Hub reads the hashes the Hub lists. The rehearsal
  downloads the published revision and hashes it, at the time it records; what the Hub
  serves after that was not seen.
- The dry run stops before the upload: `create_repo`, the visibility check and
  `upload_folder` of `scripts/publish_dataset.py` were not exercised.
- The `gh` and `hf` lines were not run, with or without a credential, and neither was
  `git tag` or `git push` of a tag.
- Which commit is the holder is written in `artifacts/release/walk.json` when a walk is
  committed and in no file otherwise: it is the commit that adds the two records, and
  `git show <holder>:...` followed by the hash line fails if the wrong one is given.
- The walk types the checks and none of the lines that publish. Of those it reads the
  tools' `--help`, which shows that a word exists and not what the line would do.
- The tags the tag check reads are the clone's. A tag on GitHub that the clone has not
  fetched is not seen by it; the rehearsal lists the remote's tags at the release commit
  at the time it records, and not those at a holder, which did not exist yet.
- The history check does not run in a shallow clone that stops short of the release
  commit, which is what this repository's CI checks out.
- Byte equality was shown on one machine. Another zlib may give other `.tar.gz` bytes
  (D123).
