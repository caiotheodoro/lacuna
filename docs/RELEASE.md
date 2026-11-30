# Release: what is built, how it is checked, and the commands that would publish it

Nothing here uploads anything. `scripts/release_bundle.py` and `scripts/release_manifest.py`
have no code that could; `scripts/publish_dataset.py` uploads only with `--yes-upload`,
typed by the person who decided to publish. Publishing is the owner's step.

No hash, count or size is written in this file. They are in
`artifacts/release/manifest.json`, for the commit that file names, and in the index of a
bundle (`release/RELEASE-INDEX.json`, not committed).

## What a commit builds

| Thing | Built by | From | Goes to |
| --- | --- | --- | --- |
| `release/`: one `.tar.gz` per component, `SHA256SUMS`, `RELEASE-INDEX.json`, `RELEASE-INDEX.md` | `make release-bundle` | the commit's tree, as git stores it | a GitHub release; `artifacts-open` may also go to Hugging Face |
| `dataset/`: the Hugging Face dataset | `make dataset` | the working copy, which the publisher requires to be a clean HEAD | `caiotheodoro/lacuna-capture-histories` |
| `artifacts/release/manifest.json` | `make release-manifest` | both of the above, each built twice in a clean worktree of the commit | this repository |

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
path of every file, as `git ls-tree -r` gives them) without the manifest's own path.
`tests/test_release_manifest.py` computes the same hash of HEAD and fails if the two
differ, so it runs in `make validate` and reads nothing older than HEAD: a shallow clone
checks it. It fails when

- a commit made after the holder changes any other file, which is every commit of
  ordinary work: the manifest then names a commit that is not the one checked out;
- the manifest was committed together with another change;
- the manifest was written for an earlier commit than the tip's parent, or its
  `content_sha256` is not its commit's.

So `make validate` passes at a holder and at a commit that changes only the manifest
again, and fails everywhere else until `make release-manifest` is run at the tip and its
output committed alone. That is the cost of the rule and it is meant: a manifest that
names another commit is a failure a reader sees, and not a file that looks current. A
pull request whose base has moved fails for the same reason, since the commit CI checks
out is the merge. `scripts/release_manifest.py --tip` is the same check by hand, and the
script refuses to write the manifest of a commit that is not HEAD's content to the
committed path (`--out` elsewhere takes it).

No archive carries a manifest (`NOT_PACKED` in `scripts/release_bundle.py`). The copy in
the release commit's own tree describes an earlier commit, and unpacked beside archives
named for this one it would read as theirs. The bundle's index lists the file with no
component. The manifest of a release is the one the holder commits, published beside the
archives. A copy of the tree with no git (an unpacked archive) has no HEAD to compare
with, and there the tip test is skipped.

`make release-manifest-check` rebuilds the commit the manifest names and fails if a hash
differs; the script's `--check` does that and the tip check.

## Commands

Check, on a clean checkout of the commit to release. None of these uploads.

```sh
make validate
make release-bundle                     # release/, then rebuilt and compared
(cd release && sha256sum -c SHA256SUMS)
make dataset                            # dataset/, then the publisher's dry run
make release-manifest-check             # the committed manifest against a rebuild
```

To move the manifest to a new tip: commit everything else, run `make release-manifest`,
and commit `artifacts/release/manifest.json` alone. The release commit is the first of
the two, and the tag goes there.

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
gh release create <tag> release/*.tar.gz release/SHA256SUMS release/RELEASE-INDEX.json \
  artifacts/release/manifest.json \
  --notes-file release/RELEASE-INDEX.md --verify-tag
```

None of the three was run. The `hf` line was read against `--help` of the `hf` that
`uv.lock` pins; the `gh` line is written from that tool's documented form; the
`scripts/publish_dataset.py` line was run with `--dry-run` in place of
`--yes-upload --public`.

## Not checked

- No upload was made, so no host's handling of an archive or of a new dataset revision
  was seen.
- The comparison with the Hub reads the hashes the Hub lists. No published file was
  downloaded and hashed.
- Byte equality was shown on one machine. Another zlib may give other `.tar.gz` bytes
  (D123).
