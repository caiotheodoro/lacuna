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

- the commit, its tree and its time;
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

The manifest of a commit is committed after it, so the commit that holds the manifest is
a later one, and a bundle of that later commit has other hashes (every archive's name and
prefix carry the commit). `make release-manifest-check` rebuilds the commit the manifest
names and fails if a hash differs.

## Commands

Check, on a clean checkout of the commit to release. None of these uploads.

```sh
make validate
make release-bundle                     # release/, then rebuilt and compared
(cd release && sha256sum -c SHA256SUMS)
make dataset                            # dataset/, then the publisher's dry run
make release-manifest-check             # the committed manifest against a rebuild
```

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
  --notes-file release/RELEASE-INDEX.md --verify-tag
```

None of the three was run. The `hf` line was read against `--help` of the `hf` that
`uv.lock` pins; the `gh` line is written from that tool's documented form; the
`scripts/publish_dataset.py` line was run with `--dry-run` in place of
`--yes-upload --public`.

## The wheel on PyPI is not this tree

PyPI serves one version of `lacuna-mse`, 1.0.0, built from commit `f06104a` (D103). The code
in this repository has changed since and still carries the number 1.0.0. The comparison is
`artifacts/release/pypi-diff.json`, written by `scripts/pypi_diff.py` (`make pypi-diff`
downloads the wheel; `make pypi-diff-check` and `tests/test_pypi_diff.py` hold the file to
the tree without the network):

- the wheel: `lacuna_mse-1.0.0-py3-none-any.whl`, SHA-256 `11ed13b3659046db12f3e425fded99b14a1a23cf7327dc2a4bfd39b87bf5f4c1`, not yanked when read;
- package files that differ: `lacuna/__init__.py`, `lacuna/cli.py`, `lacuna/core/tables.py`, `lacuna/coverage.py`, `lacuna/envs/base.py`, `lacuna/envs/bypass.py`, `lacuna/envs/churn.py`, `lacuna/envs/infra_tools.py`, `lacuna/envs/kernel.py`, `lacuna/envs/registry.py`, `lacuna/envs/tasks.py`, `lacuna/envs/tools.py`, `lacuna/estimators/loglinear.py`, `lacuna/estimators/stratified.py`, `lacuna/linkage.py`, `lacuna/mapfile.py`, `lacuna/rig/replay.py`, `lacuna/rig/witnesses.py`, `lacuna/thinning.py`, `lacuna/witnesses.py`; the typecheck lane's byte changes in `lacuna/core/tables.py`, `lacuna/coverage.py`, `lacuna/envs/bypass.py`, `lacuna/envs/churn.py`, `lacuna/envs/infra_tools.py`, `lacuna/envs/kernel.py`, `lacuna/envs/tasks.py`, `lacuna/envs/tools.py`, `lacuna/estimators/stratified.py`, `lacuna/mapfile.py`, `lacuna/rig/replay.py` and `lacuna/thinning.py` are type annotations, narrowing and proven casts only, never behaviour;
- package files only in this tree: `lacuna/_count_validation.py`, `lacuna/envs/organism_l2a.py`, `lacuna/envs/tau2_retail/__init__.py`, `lacuna/envs/tau2_retail/data/LICENSE`, `lacuna/envs/tau2_retail/data/PROVENANCE.md`, `lacuna/envs/tau2_retail/data/db.json`, `lacuna/envs/tau2_retail/data/exclusions.json`, `lacuna/envs/tau2_retail/data/policy.md`, `lacuna/envs/tau2_retail/data/provenance.json`, `lacuna/envs/tau2_retail/data/tasks.json`, `lacuna/envs/tau2_retail/env.py`, `lacuna/envs/tau2_retail/kernel.py`, `lacuna/envs/tau2_retail/tasks.py`, `lacuna/envs/tau2_retail/tools.py`, `lacuna/envs/tau2_retail/world.py`, `lacuna/estimators/existence.py`, `lacuna/estimators/fit_check.py`, `lacuna/fixtures/v1/three-witness-tables.json`, `lacuna/floor.py`, `lacuna/numerics.py`, `lacuna/public.py`, `lacuna/uncertainty.py`;
- package files only in the wheel: none.

What a user of the wheel does not have: `lacuna estimate` refusing a witness that read
nothing and the exit status that goes with it (D142), `ll_bic` naming the models it could
not fit (D142), `ll_bic_extended` (D145), the floor module, the fit check and `--version`
(D150, D151), the small public API and versioned wheel fixture, the numerical-behaviour
gate, the bounded whole-cluster bootstrap helper (D154), and the τ² retail port with its vendored data and witness-value interface (D164).

`lacuna --version` on this tree prints the number and a sentence that says it is not the
PyPI wheel. The two distributions both carry metadata version 1.0.0, but they do not
expose the same module attributes inside Python: the live old wheel's `lacuna` module has
no `__version__`, no `NOT_THE_PYPI_WHEEL` and no public API, while this tree has all three.
The version number alone therefore does not tell them apart; those attributes and the
public API do. No new release is claimed by this correction.

The number was not raised on this branch, for a reason that is a constraint and not a
preference: `uv.lock` holds the package's version, study 6S's registration hashes `uv.lock`
(`artifacts/study6s/registered.json`), and `tests/test_study6s_report.py` fails when the
hash moves. Raising it needs a decision entry that says the registration's lock hash is
superseded and why the resolved dependencies are the same.

What the owner would do, in order (D103's reversal clause: "A fault is fixed in 1.0.1 and
1.0.0 yanked"). None of it was done here; no key for PyPI was present and none was asked for.

1. Set `version = "1.0.1"` in `pyproject.toml`, `uv lock`, and record in a decision entry
   that `uv.lock` differs from study 6S's and study 7S's registered one in that line only.
2. `make dist-check`, tag, `uv publish` as in Commands below.
3. `make pypi-diff`; the file should then list no differing package file for the new version
   (`scripts/pypi_diff.py` names the version it compares).
4. Yank 1.0.0 on PyPI with the reason "superseded by 1.0.1; behaviour differs
   (docs/RELEASE.md)". A yank keeps pinned installs working and stops new resolutions.
5. Delete `NOT_THE_PYPI_WHEEL` from `src/lacuna/__init__.py`.

## Not checked

- No upload was made, so no host's handling of an archive or of a new dataset revision
  was seen.
- The comparison with the Hub reads the hashes the Hub lists. No published file was
  downloaded and hashed.
- Byte equality was shown on one machine. Another zlib may give other `.tar.gz` bytes
  (D123).
