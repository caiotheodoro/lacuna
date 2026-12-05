#!/usr/bin/env python3
"""Rehearse a release of one commit: the publisher's dry run, and what is public now.

  uv run --group dataset python scripts/release_rehearsal.py            # both parts, HEAD
  uv run --group dataset python scripts/release_rehearsal.py --no-dry-run   # the public state only
  uv run --group dataset python scripts/release_rehearsal.py --check    # the file, no network
  uv run python scripts/release_rehearsal.py --built release/manifest.json   # what is built

Uploads nothing and has no code that could. It writes artifacts/release/rehearsal.json,
beside the manifest (scripts/release_manifest.py), which must name the same commit: the
manifest holds what the commit builds, this file holds whether the publisher would let
that build go up and what it would replace.

The dry run. The commit's own scripts/build_dataset.py and scripts/publish_dataset.py
--dry-run are run in a clean `git worktree` of the commit, never in the working copy. The
publisher runs the dataset tests, the validator and the privacy scan itself; its lines
are kept as it printed them, with its exit status. The files it listed are compared, by
hash, with the manifest's listing of the dataset.

The public state, read with no credential for the Hub:
- the dataset repository's head, tags and visibility, and its file listing at the
  published revision and at `main`;
- every file of the published revision, downloaded and hashed. The manifest compares the
  build with the hashes the Hub lists; this compares it with the bytes the Hub serves;
- the code repository's branches and tags (`git ls-remote`), which of them hold the
  commit, and its GitHub releases with their assets. The releases are read from GitHub's
  API; a token in GH_TOKEN or GITHUB_TOKEN is sent if one is set, for the rate limit
  only, and the file records whether one was. The repository is public and the same
  answer comes back without one, when the limit allows.

A lookup that fails is written as an `error` and never as an answer. Every lookup has
its time. What is public can change after it.

The commands that would publish are written into the file with the commit's own hashes
and names in them. None is run. They are in two places, because the records about a
commit are committed after it (the holder, docs/RELEASE.md): the checks that read the
committed records run at the holder, the build and the upload at the commit itself, where
the records in the tree are an earlier commit's. `--built` is the step between: it hashes
release/ and dataset/ as they lie in the working copy and holds them to a manifest given
by path, so what would go up is what the holder's manifest names. It builds nothing.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import host_read as hr  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_manifest as rm  # noqa: E402

OUT = ROOT / "artifacts" / "release" / "rehearsal.json"
MANIFEST = rm.OUT
# /1 told the owner to run `make validate` at the release commit, where the tip test of
# the manifest fails by its own rule, and attached no manifest to the release (D151).
SCHEMA = "lacuna-release-rehearsal/2"
# The holder's manifest, copied beside the archives it describes: release/ is ignored by
# git, so the working copy stays the clean HEAD the publisher asks for.
MANIFEST_COPY = "release/manifest.json"
GITHUB_REPO = "caiotheodoro/lacuna"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}.git"
GITHUB_API = "https://api.github.com"
GITHUB_TOKEN_VARS = ("GH_TOKEN", "GITHUB_TOKEN")
# The publisher's own limit on its dataset tests is 1800 s and it lets the environment
# lengthen it. The rehearsal asks for this much, so a shared machine does not decide the
# outcome; the tests are the same tests and none is skipped.
TESTS_TIMEOUT_S = 14400
# pytest's own ending, and the publisher's since it runs the tests in shares (D141).
_PYTEST_TIME = re.compile(r"( in [0-9.]+s( \([0-9:]+\))?|, [0-9.]+ s)\)$")
_LISTED = re.compile(r"^\s+[0-9.]+(B|KB|MB|GB)\s+(\S.*)$")


class RehearsalError(Exception):
    pass


def _now() -> str:
    return time.strftime("%FT%TZ", time.gmtime())


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# The dry run ---------------------------------------------------------------------------


def parse_dry_run(stdout: str) -> dict:
    """What scripts/publish_dataset.py printed, by the line each check ends in."""

    def line(prefix: str) -> str | None:
        return next((ln.strip() for ln in stdout.splitlines() if ln.startswith(prefix)), None)

    tests = line("TESTS: ")
    lines = stdout.splitlines()
    validation = []
    if "VALIDATION" in lines:
        for ln in lines[lines.index("VALIDATION") + 1 :]:
            if not ln.strip() or ln.startswith("="):
                break
            validation.append(ln.strip())
    return {
        "release_check": line("RELEASE CHECK: "),
        # pytest's last line without the seconds it took: a time is not a result.
        "tests": _PYTEST_TIME.sub(")", tests) if tests else None,
        "validation": validation,
        "target": next((ln.strip() for ln in lines if "(dataset, " in ln), None),
        "card": line("card built from lacuna commit "),
        "listed": sorted(m.group(2) for ln in lines if (m := _LISTED.match(ln))),
        "rescan": line("pre-upload re-scan: "),
        "upload_gate": line("upload gate: "),
        "last_line": next((ln.strip() for ln in reversed(lines) if ln.strip()), None),
    }


def dry_run_verdict(rec: dict, dataset: dict) -> list[str]:
    """Why this dry run does not show that an upload of the manifest's build would go ahead."""
    why = []
    if rec.get("exit_code") != 0:
        why.append(f"the publisher's dry run exited {rec.get('exit_code')}")
    if rec.get("release_check") != "RELEASE CHECK: PASS":
        why.append("the release check did not pass")
    if not (rec.get("tests") or "").startswith("TESTS: PASS"):
        why.append("the dataset tests did not pass")
    if not rec.get("validation") or not all(v.startswith("[PASS]") for v in rec["validation"]):
        why.append("a validator check did not pass")
    if not (rec.get("rescan") or "").startswith("pre-upload re-scan: [PASS]"):
        why.append("the privacy re-scan did not pass")
    if rec.get("upload_gate") != "upload gate: card matches a clean HEAD":
        why.append("the upload gate would refuse")
    if rec.get("listed") != sorted(dataset["listing"]):
        why.append("the files the publisher listed are not the manifest's")
    if rec.get("built_digest") != dataset["digest"]:
        why.append("the dataset the publisher checked is not the manifest's, by hash")
    return why


def dry_run_at(repo: Path, commit: str, timeout_s: int = TESTS_TIMEOUT_S) -> dict:
    """Build the dataset and run the commit's own publisher with --dry-run, in a clean worktree."""
    with tempfile.TemporaryDirectory(prefix="lacuna-rehearsal-") as tmp:
        tree = Path(tmp) / "tree"
        rb._git(repo, "worktree", "add", "--detach", "--force", str(tree), commit)
        try:
            env = {
                **os.environ,
                "PYTHONPATH": str(tree / "src"),
                "LACUNA_DATASET_TESTS_TIMEOUT": str(timeout_s),
            }
            b = subprocess.run(
                [sys.executable, str(tree / "scripts" / "build_dataset.py")],
                cwd=tree,
                env=env,
                capture_output=True,
                text=True,
            )
            if b.returncode != 0:
                tail = (b.stderr.strip().splitlines() or ["no output"])[-1]
                raise RehearsalError(f"the dataset does not build at {commit[:12]}: {tail}")
            r = subprocess.run(
                [sys.executable, str(tree / "scripts" / "publish_dataset.py"), "--dry-run"],
                cwd=tree,
                env=env,
                capture_output=True,
                text=True,
            )
            built = rm.folder_files(tree / "dataset")
        finally:
            rb._git(repo, "worktree", "remove", "--force", str(tree))
    return {
        "command": "scripts/build_dataset.py && scripts/publish_dataset.py --dry-run, "
        "in a clean worktree of the commit",
        "tests_timeout_s": timeout_s,
        "exit_code": r.returncode,
        **parse_dry_run(r.stdout),
        "stderr_last_line": (r.stderr.strip().splitlines() or [None])[-1],
        "built_files": len(built),
        "built_digest": rm.digest(built),
    }


# The Hub -------------------------------------------------------------------------------


def _get_bytes(
    url: str,
    headers: dict[str, str] | None = None,
    provenance: list[dict] | None = None,
) -> bytes:
    req = urllib.request.Request(
        url, headers={"User-Agent": "lacuna-release-rehearsal", **(headers or {})}
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
            if provenance is not None:
                provenance.append(hr.row(url, status=r.status, headers=r.headers, body=body))
            return body
    except urllib.error.HTTPError as err:
        if provenance is not None:
            provenance.append(hr.http_error(url, err))
        raise
    except (urllib.error.URLError, OSError) as err:
        if provenance is not None:
            provenance.append(hr.transport_error(url, err))
        raise


def _get_json(
    url: str,
    headers: dict[str, str] | None = None,
    provenance: list[dict] | None = None,
) -> object:
    return json.loads(_get_bytes(url, headers, provenance))


def hub_served(repo: str, revision: str, paths: list[str], get=_get_bytes) -> dict[str, dict]:
    """Every named file as the Hub serves it at a revision: SHA-256, size, git blob id."""
    out = {}
    for p in paths:
        data = get(f"{rm.HUB}/datasets/{repo}/resolve/{revision}/{urllib.parse.quote(p)}")
        out[p] = {"sha256": _sha256(data), "bytes": len(data), "git_blob": rm.git_blob(data)}
    return out


def served_against_listing(served: dict[str, dict], listing: dict[str, dict]) -> list[str]:
    """Files whose served bytes are not what the Hub's own listing says they are."""
    bad = []
    for p, h in listing.items():
        s = served.get(p)
        said = h["lfs_sha256"] or h["git_blob"]
        if (
            s is None
            or s["bytes"] != h["bytes"]
            or said != s["sha256" if h["lfs_sha256"] else "git_blob"]
        ):
            bad.append(p)
    return sorted(bad)


def compare_bytes(local: dict[str, dict], served: dict[str, dict], ignore: tuple[str, ...]) -> dict:
    """Which files of a build are the ones the Hub serves, by SHA-256 of the bytes."""
    both = sorted(set(local) & set(served))
    return {
        "identical": sorted(p for p in both if local[p]["sha256"] == served[p]["sha256"]),
        "changed": sorted(p for p in both if local[p]["sha256"] != served[p]["sha256"]),
        "only_in_build": sorted(set(local) - set(served)),
        "only_on_hub": sorted(set(served) - set(local) - set(ignore)),
    }


def hub_state(
    local: dict[str, dict], repo: str, revision: str, get_json=_get_json, get_bytes=_get_bytes
) -> dict:
    rec = {"repo": repo, "revision": revision, "checked_utc": _now()}
    try:
        info = get_json(f"{rm.HUB}/api/datasets/{repo}")
        refs = get_json(f"{rm.HUB}/api/datasets/{repo}/refs")
        at_rev = rm.hub_listing(repo, revision, get_json)
        at_main = rm.hub_listing(repo, "main", get_json)
        served = hub_served(repo, revision, sorted(at_rev), get_bytes)
    except (OSError, ValueError, KeyError, TypeError, rm.ManifestError, urllib.error.URLError) as e:
        return {**rec, "error": f"{type(e).__name__}: {e}"}
    diff = compare_bytes(local, served, ignore=(".gitattributes",))
    by_listing = rm.compare(local, at_rev, ignore=(".gitattributes",))
    return {
        **rec,
        "public": info.get("private") is False
        and not info.get("gated")
        and not info.get("disabled"),
        "head": info.get("sha"),
        "last_modified": info.get("lastModified"),
        "tags": {t["name"]: t["targetCommit"] for t in refs.get("tags", [])},
        "branches": {b["name"]: b["targetCommit"] for b in refs.get("branches", [])},
        "files_at_revision": len(at_rev),
        # A tag is of use as "the state before an upload" only if main still holds its files.
        "main_holds_the_revisions_files": at_main == at_rev,
        "downloaded": {
            "files": len(served),
            "bytes": sum(f["bytes"] for f in served.values()),
            "digest": rm.digest(served),
            "not_what_the_listing_says": served_against_listing(served, at_rev),
            "listing": served,
        },
        "against_build": {"counts": {k: len(v) for k, v in diff.items()}, **diff},
        "agrees_with_comparison_by_listing": diff == by_listing,
    }


# GitHub --------------------------------------------------------------------------------


def parse_ls_remote(text: str) -> dict:
    """Branches and tags from `git ls-remote`: a tag's commit is its peeled line when it has one."""
    branches, tags = {}, {}
    for ln in text.splitlines():
        sha, _, ref = ln.partition("\t")
        if ref.startswith("refs/heads/"):
            branches[ref[len("refs/heads/") :]] = sha
        elif ref.startswith("refs/tags/"):
            name = ref[len("refs/tags/") :]
            if name.endswith("^{}"):
                tags[name[:-3]] = sha
            else:
                tags.setdefault(name, sha)
    return {"branches": branches, "tags": tags}


def _ls_remote(url: str, provenance: list[dict] | None = None) -> str:
    started = hr.now()
    r = subprocess.run(
        ["git", "ls-remote", "--heads", "--tags", url],
        capture_output=True,
        timeout=120,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    out, err = r.stdout, r.stderr
    if provenance is not None:
        err_lines = err.decode(errors="replace").strip().splitlines()
        provenance.append(
            hr.row(
                url,
                outcome="read" if r.returncode == 0 else "error",
                error=None if r.returncode == 0 else (err_lines or ["git ls-remote failed"])[-1],
                transport="git",
                method="ls-remote",
                command="git ls-remote --heads --tags",
                exit_code=r.returncode,
                started_utc=started,
                stdout_bytes=len(out),
                stdout_sha256=hashlib.sha256(out).hexdigest(),
                stderr_bytes=len(err),
                stderr_sha256=hashlib.sha256(err).hexdigest(),
            )
        )
    if r.returncode != 0:
        lines = err.decode(errors="replace").strip().splitlines()
        raise OSError((lines or ["git ls-remote failed"])[-1])
    return out.decode()


def release_rows(rows: object) -> list[dict]:
    if not isinstance(rows, list) or len(rows) >= 100:
        raise ValueError("GitHub's answer is not a complete list of releases")
    return [
        {
            "tag": r["tag_name"],
            "draft": r["draft"],
            "prerelease": r["prerelease"],
            "published_at": r["published_at"],
            "assets": [
                {"name": a["name"], "bytes": a["size"], "digest": a.get("digest")}
                for a in r["assets"]
            ],
        }
        for r in rows
    ]


def github_state(
    commit: str,
    archives: list[str],
    url: str = GITHUB_URL,
    ls_remote=_ls_remote,
    get_json=_get_json,
    env=None,
    provenance: list[dict] | None = None,
) -> dict:
    env = os.environ if env is None else env
    token = next((env[v] for v in GITHUB_TOKEN_VARS if env.get(v)), None)
    rec = {"repo": GITHUB_REPO, "checked_utc": _now()}
    if provenance is not None and ls_remote is _ls_remote:
        ls = lambda u: ls_remote(u, provenance)  # noqa: E731
    else:
        ls = ls_remote
    try:
        refs = parse_ls_remote(ls(url))
    except (OSError, subprocess.SubprocessError) as e:
        return {**rec, "error": f"{type(e).__name__}: {e}"}
    rec.update(
        refs,
        branches_at_commit=sorted(b for b, s in refs["branches"].items() if s == commit),
        tags_at_commit=sorted(t for t, s in refs["tags"].items() if s == commit),
    )
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    rec["releases_read_with_a_token"] = bool(token)
    if provenance is not None and get_json is _get_json:
        get = lambda u, h=None: get_json(u, h, provenance)  # noqa: E731
    else:
        get = get_json
    try:
        info = get(f"{GITHUB_API}/repos/{GITHUB_REPO}", headers)
        rec["public"] = info["private"] is False
        rec["default_branch"] = info["default_branch"]
        rec["releases"] = release_rows(
            get(f"{GITHUB_API}/repos/{GITHUB_REPO}/releases?per_page=100", headers)
        )
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError) as e:
        rec["releases_error"] = f"{type(e).__name__}: {e}"
        return rec
    released = {r["tag"] for r in rec["releases"]}
    rec["tags_with_no_release"] = sorted(set(refs["tags"]) - released)
    held = {a["name"] for r in rec["releases"] for a in r["assets"]}
    rec["archives_already_released"] = sorted(set(archives) & held)
    return rec


# The commands --------------------------------------------------------------------------


def commands(manifest: dict, hub: dict | None, manifest_sha256: str) -> dict:
    """The commands that would publish this commit's build. None is run by anything here."""
    commit = manifest["commit"]
    c12 = commit[:12]
    archives = sorted(c["archive"] for c in manifest["bundle"]["components"].values())
    open_archive = manifest["bundle"]["components"]["artifacts-open"]["archive"]
    sums = manifest["bundle"]["files"]["SHA256SUMS"]["sha256"]
    delete = (hub or {}).get("against_build", {}).get("only_on_hub")
    return {
        "note": "Not run. <tag> is the owner's choice of name for the release and <holder> "
        "is the commit that holds this file, which the file cannot name; every other word "
        "is the release commit's. The records are checked at the holder; the build, the "
        "dataset and the upload are the release commit's, from a clean checkout of it.",
        # `make validate` passes at the holder and not at the release commit, whose tree
        # holds the manifest of an earlier commit (the tip test, D148).
        "check_at_the_holder": [
            "git checkout --detach <holder>",
            "make validate",
            "make release-manifest-check",
            "make release-rehearsal-check",
        ],
        "check_at_the_release_commit": [
            f"git checkout --detach {commit}",
            "make release-bundle",
            "(cd release && sha256sum -c SHA256SUMS)",
            f'echo "{sums}  release/SHA256SUMS" | sha256sum -c',
            "make dataset",
            f"git show <holder>:{rm.MANIFEST_PATH} > {MANIFEST_COPY}",
            f'echo "{manifest_sha256}  {MANIFEST_COPY}" | sha256sum -c',
            f"uv run python scripts/release_rehearsal.py --built {MANIFEST_COPY}",
        ],
        "login": ["uv run --group dataset hf auth login", "gh auth login"],
        "dataset": [
            f"uv run --group dataset hf repos tag create {rm.REPO} "
            "<tag-of-current-state> --repo-type dataset",
            "uv run --group dataset python scripts/publish_dataset.py --yes-upload --public",
        ],
        # When `main` on the Hub still holds the published revision's files, that revision's
        # tag is already the tag of the current state and the first line is not needed.
        "dataset_current_state_is_the_tagged_revision": (hub or {}).get(
            "main_holds_the_revisions_files"
        ),
        "dataset_files_to_delete_by_hand": delete,
        "github_release": [
            f"git tag -s <tag> {commit}",
            "git push origin <tag>",
            "gh release create <tag> "
            + " ".join(f"release/{a}" for a in archives)
            + f" release/SHA256SUMS release/RELEASE-INDEX.json {MANIFEST_COPY}"
            + " --notes-file release/RELEASE-INDEX.md --verify-tag",
        ],
        "open_archive_to_hub": f"release/{open_archive}",
        "archives": {a: manifest["bundle"]["files"][a]["sha256"] for a in archives},
        "sha256sums": sums,
        "manifest_sha256": manifest_sha256,
        "dataset_digest": manifest["dataset"]["digest"],
        "commit12": c12,
    }


# What lies built in a working copy -----------------------------------------------------


def built_problems(manifest: dict, release: Path, dataset: Path) -> list[str]:
    """What differs between release/ and dataset/ as built and what a manifest names.

    Hashes files and builds nothing. The manifest is any file of that schema, so it can be
    the holder's, read at the release commit. A copy of the manifest inside release/ is
    not a file of the bundle and is not counted against it.
    """
    why = []
    want = manifest["bundle"]["files"]
    tars = {c["archive"]: c["tar_sha256"] for c in manifest["bundle"]["components"].values()}
    have = (
        {p.name: p for p in release.iterdir() if p.is_file() and p.name != Path(MANIFEST_COPY).name}
        if release.is_dir()
        else {}
    )
    if not have:
        why.append(f"{release.name}/ holds no bundle: run `make release-bundle`")
    else:
        for name in sorted(set(want) | set(have)):
            if name not in have:
                why.append(f"{release.name}/{name} is missing")
            elif name not in want:
                why.append(f"{release.name}/{name} is not a file of the manifest's bundle")
            elif _sha256(data := have[name].read_bytes()) != want[name]["sha256"]:
                same_tar = False
                if name in tars:
                    try:
                        same_tar = _sha256(gzip.decompress(data)) == tars[name]
                    except (OSError, EOFError):
                        pass
                why.append(
                    f"{release.name}/{name}: the tar inside is the manifest's, the gzip bytes "
                    "are not (another zlib; the manifest's archive hash is not this file's)"
                    if same_tar
                    else f"{release.name}/{name} is not the file the manifest names"
                )
    listing = manifest["dataset"]["listing"]
    built = rm.folder_files(dataset) if dataset.is_dir() else {}
    if not built:
        why.append(f"{dataset.name}/ holds no dataset: run `make dataset`")
    else:
        for path in sorted(set(listing) | set(built)):
            if path not in built:
                why.append(f"{dataset.name}/{path} is missing")
            elif path not in listing:
                why.append(f"{dataset.name}/{path} is not a file of the manifest's dataset")
            elif built[path]["sha256"] != listing[path]["sha256"]:
                why.append(f"{dataset.name}/{path} is not the file the manifest names")
        if not why and rm.digest(built) != manifest["dataset"]["digest"]:
            why.append(f"{dataset.name}/ does not hash to the manifest's digest")
    return why


def built_report(manifest_path: Path, release: Path, dataset: Path, repo: Path = ROOT) -> int:
    """Print the hashes of what is built, and what is wrong with it against the manifest."""
    try:
        manifest = json.loads(manifest_path.read_text())
        if not str(manifest.get("schema", "")).startswith("lacuna-release-manifest/"):
            raise ValueError(f"schema is {manifest.get('schema')!r}, not a release manifest")
        why = built_problems(manifest, release, dataset)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"release-rehearsal: {manifest_path}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    try:
        head = rb._git(repo, "rev-parse", "HEAD").decode().strip()
    except (rb.BundleError, OSError, subprocess.SubprocessError):
        head = None
    if head is not None and head != manifest["commit"]:
        why.append(
            f"HEAD is {head[:12]} and the manifest names {manifest['commit'][:12]}: the "
            "publisher uploads a card that names HEAD"
        )
    print(f"manifest {_sha256(manifest_path.read_bytes())}  commit {manifest['commit']}")
    for name, f in manifest["bundle"]["files"].items():
        print(f"{f['sha256']}  {release.name}/{name}")
    d = manifest["dataset"]
    print(f"{d['digest']}  {dataset.name}/ ({d['files']} files, {d['bytes']} bytes)")
    print("\n".join(why) if why else "what is built is what the manifest names; nothing uploaded")
    return 1 if why else 0


# The file ------------------------------------------------------------------------------


def github_credentials_present(env=None) -> bool:
    """Whether something that could write to GitHub is configured. Names only, no value read."""
    env = os.environ if env is None else env
    return any(env.get(v) for v in GITHUB_TOKEN_VARS) or shutil.which("gh") is not None


def problems(path: Path = OUT, manifest_path: Path = MANIFEST) -> list[str]:
    """What is wrong with a written rehearsal, read against the manifest. No network, no build."""
    try:
        r = json.loads(path.read_text())
        m = json.loads(manifest_path.read_text())
    except (OSError, ValueError) as e:
        return [f"{path.name}: {e}"]
    why = []
    if r.get("schema") != SCHEMA:
        return [f"schema is {r.get('schema')!r}, not {SCHEMA!r}"]
    if path.read_bytes() != rm.manifest_bytes(r):
        why.append("the file is not in the form artifacts are written in")
    if r.get("commit") != m["commit"]:
        why.append("the rehearsal and the manifest name different commits")
    if r.get("manifest_sha256") != _sha256(manifest_path.read_bytes()):
        why.append("the manifest is not the one the rehearsal was read against")
    if r.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    listing = m["dataset"]["listing"]
    if "dry_run" in r:
        said = r["dry_run"].get("would_upload")
        if said != (not dry_run_verdict(r["dry_run"], m["dataset"])):
            why.append("`would_upload` is not what the dry run's own lines give")
    hub = r.get("hub") or {}
    if "against_build" in hub:
        d = hub["downloaded"]
        if d["digest"] != rm.digest(d["listing"]) or d["files"] != len(d["listing"]):
            why.append("the downloaded files do not add up")
        again = compare_bytes(listing, d["listing"], ignore=(".gitattributes",))
        if {k: hub["against_build"][k] for k in again} != again:
            why.append("the comparison with the Hub is not what the two listings give")
    if r.get("commands") != commands(m, hub or None, _sha256(manifest_path.read_bytes())):
        why.append("the commands are not the ones the manifest and the Hub's state give")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--no-dry-run", action="store_true", help="keep the dry run already in --out")
    p.add_argument(
        "--no-remote", action="store_true", help="keep the public state already in --out"
    )
    p.add_argument(
        "--check", action="store_true", help="verify --out against the manifest; write nothing"
    )
    p.add_argument(
        "--built",
        type=Path,
        metavar="MANIFEST",
        help="hold release/ and dataset/ of the working copy to this manifest; build nothing",
    )
    a = p.parse_args(argv)
    if a.built:
        return built_report(a.built, rb.OUT, ROOT / "dataset")
    if a.check:
        why = problems(a.out)
        print("\n".join(why) if why else f"{a.out.name} agrees with the manifest")
        return 1 if why else 0
    try:
        manifest = json.loads(MANIFEST.read_text())
        old = json.loads(a.out.read_text()) if a.out.is_file() else {}
        if old.get("commit") not in (None, manifest["commit"]):
            old = {}
        listing = manifest["dataset"]["listing"]
        rec = {
            "schema": SCHEMA,
            "about": "Written by scripts/release_rehearsal.py for the commit below, which is "
            "the one artifacts/release/manifest.json names. Nothing was uploaded and no "
            "command under `commands` was run. Each lookup of a public state has its time.",
            "commit": manifest["commit"],
            "manifest_sha256": _sha256(MANIFEST.read_bytes()),
            "uploaded": False,
            "credentials_present": {
                "hub": rm.credentials_present(),
                "github": github_credentials_present(),
            },
        }
        if a.no_dry_run:
            if "dry_run" in old:
                rec["dry_run"] = old["dry_run"]
        else:
            d = dry_run_at(ROOT, manifest["commit"])
            d["why_not"] = dry_run_verdict(d, manifest["dataset"])
            d["would_upload"] = not d["why_not"]
            rec["dry_run"] = d
        if a.no_remote:
            for k in ("hub", "github"):
                if k in old:
                    rec[k] = old[k]
        else:
            rec["hub"] = hub_state(listing, rm.REPO, rm.HUB_REVISION)
            archives = [c["archive"] for c in manifest["bundle"]["components"].values()]
            rec["github"] = github_state(manifest["commit"], archives)
        rec["commands"] = commands(manifest, rec.get("hub"), rec["manifest_sha256"])
    except (RehearsalError, rm.ManifestError, rb.BundleError, OSError, ValueError, KeyError) as e:
        print(f"release-rehearsal: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(rm.manifest_bytes(rec))
    if "dry_run" in rec:
        d = rec["dry_run"]
        print(f"dry run: exit {d['exit_code']}; {d['tests']}; {d['upload_gate']}")
        print(f"would upload: {d['would_upload']} {d['why_not'] or ''}")
    if "hub" in rec:
        h = rec["hub"]
        print(f"hub {h['revision']}: {h.get('error') or h['against_build']['counts']}")
    if "github" in rec:
        g = rec["github"]
        tags = [r["tag"] for r in g.get("releases", [])]
        print(f"github: {g.get('error') or g.get('releases_error') or tags}")
    print(f"wrote {a.out}; nothing was uploaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
