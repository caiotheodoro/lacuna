#!/usr/bin/env python3
"""Rehearse a release of one commit: the publisher's dry run, and what is public now.

  uv run --group dataset python scripts/release_rehearsal.py            # both parts, HEAD
  uv run --group dataset python scripts/release_rehearsal.py --no-dry-run   # the public state only
  uv run --group dataset python scripts/release_rehearsal.py --check    # the file, no network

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
and names in them. None is run.
"""

from __future__ import annotations

import argparse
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

import release_bundle as rb  # noqa: E402
import release_manifest as rm  # noqa: E402

OUT = ROOT / "artifacts" / "release" / "rehearsal.json"
MANIFEST = rm.OUT
# /1 gave one list of checks to run "from a clean checkout of the commit", where
# `make validate` cannot pass; /2 says which checkout each list is run from (D151).
SCHEMA = "lacuna-release-rehearsal/2"
# The commit that holds this file cannot be named in it. The commands say it like this.
HOLDER = "<holder>"
GITHUB_REPO = "caiotheodoro/lacuna"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}.git"
GITHUB_API = "https://api.github.com"
GITHUB_TOKEN_VARS = ("GH_TOKEN", "GITHUB_TOKEN")
# The publisher's own limit on its dataset tests is 1800 s and it lets the environment
# lengthen it. The rehearsal asks for this much, so a shared machine does not decide the
# outcome; the tests are the same tests and none is skipped.
TESTS_TIMEOUT_S = 14400
_PYTEST_TIME = re.compile(r" in [0-9.]+s( \([0-9:]+\))?\)$")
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


def _get_bytes(url: str, headers: dict[str, str] | None = None) -> bytes:
    req = urllib.request.Request(
        url, headers={"User-Agent": "lacuna-release-rehearsal", **(headers or {})}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _get_json(url: str, headers: dict[str, str] | None = None) -> object:
    return json.loads(_get_bytes(url, headers))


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


def _ls_remote(url: str) -> str:
    r = subprocess.run(
        ["git", "ls-remote", "--heads", "--tags", url],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    if r.returncode != 0:
        raise OSError((r.stderr.strip().splitlines() or ["git ls-remote failed"])[-1])
    return r.stdout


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
) -> dict:
    env = os.environ if env is None else env
    token = next((env[v] for v in GITHUB_TOKEN_VARS if env.get(v)), None)
    rec = {"repo": GITHUB_REPO, "checked_utc": _now()}
    try:
        refs = parse_ls_remote(ls_remote(url))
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
    try:
        info = get_json(f"{GITHUB_API}/repos/{GITHUB_REPO}", headers)
        rec["public"] = info["private"] is False
        rec["default_branch"] = info["default_branch"]
        rec["releases"] = release_rows(
            get_json(f"{GITHUB_API}/repos/{GITHUB_REPO}/releases?per_page=100", headers)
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


def commands(manifest: dict, hub: dict | None) -> dict:
    """The commands that would publish this commit's build. None is run by anything here."""
    commit = manifest["commit"]
    c12 = commit[:12]
    archives = sorted(c["archive"] for c in manifest["bundle"]["components"].values())
    open_archive = manifest["bundle"]["components"]["artifacts-open"]["archive"]
    delete = (hub or {}).get("against_build", {}).get("only_on_hub")
    return {
        "note": "Not run. <tag> is the owner's choice of name for the release. "
        f"{HOLDER} is the commit that holds this file and the manifest: the release commit "
        "below plus those two records and no other change. Its id cannot be written in a "
        "file it contains; `git log -1 --format=%H -- artifacts/release` at the tip gives "
        "it. Every other word is the release commit's. `run_from` says which of the two "
        "each list needs checked out, clean: `make validate` passes at the holder and not "
        "at the release commit, whose own copy of the manifest names an earlier commit; "
        "the dataset's card names the commit it was built at, so the dataset is built and "
        "published at the release commit. The archives are read from the commit and not "
        "from the working copy, so they are built at the holder with --ref.",
        "run_from": {
            "check_at_holder": HOLDER,
            "github_release": HOLDER,
            "check_at_release_commit": commit,
            "dataset": commit,
        },
        "check_at_holder": [
            f"git checkout --detach {HOLDER}",
            "uv run python scripts/release_manifest.py --tip",
            "make validate",
            "make release-manifest-check",
            "make release-rehearsal-check",
            f"uv run python scripts/release_bundle.py --ref {commit}",
            "uv run python scripts/release_bundle.py --check release",
            "(cd release && sha256sum -c SHA256SUMS)",
            "uv run python scripts/release_manifest.py --bundle release",
        ],
        "check_at_release_commit": [
            f"git checkout --detach {commit}",
            "make dataset",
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
            + " release/SHA256SUMS release/RELEASE-INDEX.json"
            + f" {rm.MANIFEST_PATH}"
            + " --notes-file release/RELEASE-INDEX.md --verify-tag",
        ],
        "open_archive_to_hub": f"release/{open_archive}",
        "archives": {a: manifest["bundle"]["files"][a]["sha256"] for a in archives},
        "sha256sums": manifest["bundle"]["files"]["SHA256SUMS"]["sha256"],
        "dataset_digest": manifest["dataset"]["digest"],
        "commit12": c12,
    }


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
    if r.get("commands") != commands(m, hub or None):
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
    a = p.parse_args(argv)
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
        rec["commands"] = commands(manifest, rec.get("hub"))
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
