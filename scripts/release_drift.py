#!/usr/bin/env python3
"""What has moved in public since a release rehearsal, and the publish runbook.

  uv run python scripts/release_drift.py [--record FILE] [--offline]
  uv run python scripts/release_drift.py --check FILE     # verify a record; no network
  uv run python scripts/release_drift.py --runbook --tag v9.9.9

This reads what `artifacts/release/rehearsal.json` read: the Hub dataset's head, tags,
visibility and listings, and GitHub's branches, tags and releases. It downloads no file,
uploads nothing, and has no code that could. A difference a publish depends on blocks;
ordinary branch movement is a note. The full rule is `docs/RELEASE.md` (D180).

Exit 0 is `unmoved`; exit 1 is `moved` or stale records; exit 2 is `unknown` or
`degraded`. Rate-limited JSON reads get bounded backoff. A complete live state is cached
in git metadata. If a later lookup fails or `--offline` is chosen, the cache may be
compared, but it is typed `cached-public-state`, its findings are typed with it, and the
verdict is `degraded`, never `unmoved`. A cache miss or corrupt cache is unavailable
evidence and remains `unknown`.

`--runbook` writes the rehearsal's publish commands as one guarded shell script and never
runs it. The dataset upload carries `--expect-hub-head`; the upload stages require
LACUNA_PUBLISH to be the release commit's first twelve digits, typed by the person who
decided to publish.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import release_bundle as rb  # noqa: E402
import release_holder as rh  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

SCHEMA = "lacuna-release-drift/1"
REHEARSAL_PATH = "artifacts/release/rehearsal.json"
RUNBOOK = ROOT / ".release-build-runbook" / "PUBLISH.sh"
IGNORE = (".gitattributes",)
_TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_HEX40 = re.compile(r"[0-9a-f]{40}")


class DriftError(Exception):
    pass


CACHE_SCHEMA = "lacuna-release-drift-cache/1"
EVIDENCE_LIVE = "live-public-state"
EVIDENCE_CACHED = "cached-public-state"
EVIDENCE_UNAVAILABLE = "unavailable-public-state"


def rate_limit_delay(error: urllib.error.HTTPError, now: float | None = None) -> float | None:
    """The delay before a retry, or None when this HTTP error is not rate limiting."""
    headers = error.headers or {}
    limited = error.code == 429 or (
        error.code == 403
        and (headers.get("x-ratelimit-remaining") == "0" or headers.get("retry-after") is not None)
    )
    if not limited:
        return None
    try:
        if headers.get("retry-after") is not None:
            return max(0.0, float(headers["retry-after"]))
        if headers.get("x-ratelimit-reset") is not None:
            now = time.time() if now is None else now
            return max(0.0, float(headers["x-ratelimit-reset"]) - now)
    except (TypeError, ValueError):
        pass
    return 1.0


class BackoffJSON:
    """A JSON GET with bounded retries of rate limiting; every attempt is counted."""

    def __init__(self, get_json=rr._get_json, max_sleep=2.0, attempts=3, sleeper=time.sleep):
        self.get_json, self.max_sleep, self.attempts, self.sleeper = (
            get_json,
            max_sleep,
            attempts,
            sleeper,
        )
        self.http_attempts = self.rate_limit_retries = 0
        self.slept = 0.0

    def __call__(self, url: str, headers: dict[str, str] | None = None):
        for attempt in range(self.attempts):
            self.http_attempts += 1
            try:
                return self.get_json(url, headers)
            except urllib.error.HTTPError as e:
                delay = rate_limit_delay(e)
                if delay is None or attempt + 1 == self.attempts:
                    raise
                budget = max(0.0, self.max_sleep - self.slept)
                if budget == 0.0:
                    raise
                delay = min(delay, budget)
                self.rate_limit_retries += 1
                self.slept += delay
                if delay:
                    self.sleeper(delay)
        raise AssertionError("the retry loop always returns or raises")

    def report(self) -> dict:
        return {
            "http_attempts": self.http_attempts,
            "rate_limit_retries": self.rate_limit_retries,
            "slept_seconds": round(self.slept, 3),
        }


def cache_key(parts: dict) -> str:
    return _sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode())


def default_cache_path(repo: Path) -> Path | None:
    """The cache is git metadata, never tracked content; no git directory means no cache."""
    git = repo / ".git"
    if git.is_dir():
        return git / "lacuna-release-drift-cache.json"
    try:
        line = git.read_text().strip()
    except OSError:
        return None
    if not line.startswith("gitdir:"):
        return None
    path = Path(line.removeprefix("gitdir:").strip())
    if not path.is_absolute():
        path = (repo / path).resolve()
    return path / "lacuna-release-drift-cache.json"


def read_cache(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if data.get("schema") == CACHE_SCHEMA else {}


def write_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cache, sort_keys=True, separators=(",", ":")) + "\n")
    tmp.replace(path)


def lookup_error(state: dict) -> str | None:
    return state.get("error") or state.get("releases_error")


def cache_entry(cache: dict, kind: str, key: str) -> dict | None:
    """One well-formed cached state; a corrupt cache is absence, never evidence."""
    states = cache.get("states")
    if not isinstance(states, dict) or not isinstance(states.get(kind), dict):
        return None
    entry = states[kind].get(key)
    if isinstance(entry, dict) and isinstance(entry.get("state"), dict):
        return entry
    return None


def evidence(type_: str, current: bool, backoff: dict, **extra) -> dict:
    return {
        "type": type_,
        "current": current,
        "degraded": not current,
        "backoff": backoff,
        **extra,
    }


def state_with_cache(
    kind: str,
    key: str,
    live: Callable[[], dict],
    cache_path: Path | None,
    offline: bool,
    backoff: BackoffJSON,
) -> dict:
    """A live state, or an explicitly degraded cached/unavailable one.

    The cache is an availability mechanism, never fresh evidence: a state read from it is
    marked `current: false`, and `verdict` refuses to call such a reading unmoved.
    """
    cache = read_cache(cache_path)
    entry = cache_entry(cache, kind, key)
    if offline:
        err = "offline: no live lookup was attempted"
        backoff_report = backoff.report()
    else:
        state = live()
        err = lookup_error(state)
        backoff_report = backoff.report()
        if err is None:
            state["evidence"] = evidence(EVIDENCE_LIVE, True, backoff.report())
            if cache_path is not None:
                stored = copy.deepcopy(state)
                stored.pop("evidence", None)
                cache["schema"] = CACHE_SCHEMA
                cache.setdefault("states", {}).setdefault(kind, {})[key] = {
                    "cached_utc": rr._now(),
                    "state": stored,
                }
                try:
                    write_cache(cache_path, cache)
                except OSError as e:
                    state["evidence"]["cache_write_error"] = f"{type(e).__name__}: {e}"
            return state
    if entry:
        state = copy.deepcopy(entry["state"])
        state["evidence"] = evidence(
            EVIDENCE_CACHED,
            False,
            backoff_report,
            observed_utc=state.get("checked_utc"),
            cache_written_utc=entry.get("cached_utc"),
            live_error=err,
        )
        return state
    if offline:
        state = {"checked_utc": rr._now(), "error": "offline: no cached state for this context"}
    state["evidence"] = evidence(EVIDENCE_UNAVAILABLE, False, backoff_report, live_error=err)
    return state


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _f(where: str, blocks: bool, what: str) -> dict:
    return {"where": where, "blocks": blocks, "what": what}


# The public state now ------------------------------------------------------------------


def hub_now(repo: str, revision: str, get_json=rr._get_json) -> dict:
    """The dataset repository as anyone sees it now. Listings only; no file is downloaded."""
    rec = {"repo": repo, "revision": revision, "checked_utc": rr._now()}
    try:
        info = get_json(f"{rm.HUB}/api/datasets/{repo}")
        refs = get_json(f"{rm.HUB}/api/datasets/{repo}/refs")
        at_rev = rm.hub_listing(repo, revision, get_json)
        at_main = rm.hub_listing(repo, "main", get_json)
    except (OSError, ValueError, KeyError, TypeError, rm.ManifestError, urllib.error.URLError) as e:
        return {**rec, "error": f"{type(e).__name__}: {e}"}
    return {
        **rec,
        "public": info.get("private") is False
        and not info.get("gated")
        and not info.get("disabled"),
        "head": info.get("sha"),
        "last_modified": info.get("lastModified"),
        "tags": {t["name"]: t["targetCommit"] for t in refs.get("tags", [])},
        "branches": {b["name"]: b["targetCommit"] for b in refs.get("branches", [])},
        "listing_at_revision": at_rev,
        "listing_at_main": at_main,
    }


# The comparison ------------------------------------------------------------------------


def _moved(where: str, kind: str, was: dict, now: dict, blocks_new: bool = False) -> list[dict]:
    out = []
    for name in sorted(set(was) | set(now)):
        if name not in now:
            out.append(_f(where, True, f"{kind} {name} was at {was[name][:12]} and is gone"))
        elif name not in was:
            out.append(_f(where, blocks_new, f"{kind} {name} is new, at {now[name][:12]}"))
        elif was[name] != now[name]:
            out.append(
                _f(where, True, f"{kind} {name} moved from {was[name][:12]} to {now[name][:12]}")
            )
    return out


def hub_drift(recorded: dict, now: dict, build: dict[str, dict]) -> list[dict]:
    """What the Hub shows now against the rehearsal's `hub`; `build` is the manifest's listing."""
    if "error" in recorded:
        return [_f("hub", True, "the rehearsal's own lookup of the Hub failed: nothing to hold to")]
    out = []
    if now["public"] != recorded["public"]:
        was, is_ = (("public" if x else "not public") for x in (recorded["public"], now["public"]))
        out.append(_f("hub", True, f"the dataset repository was {was} and is {is_}"))
    if now["head"] != recorded["head"]:
        out.append(
            _f(
                "hub",
                True,
                f"main was at {str(recorded['head'])[:12]} and is at {str(now['head'])[:12]}: "
                "the rehearsal's comparison and its commands were written against the other",
            )
        )
    out += _moved("hub", "tag", recorded["tags"], now["tags"])
    out += [
        f
        for f in _moved("hub", "branch", recorded["branches"], now["branches"])
        if not f["what"].startswith("branch main moved")  # said above, as the head
    ]
    served = recorded["downloaded"]["listing"]
    at_rev = now["listing_at_revision"]
    bad = sorted(set(rr.served_against_listing(served, at_rev)) | (set(served) - set(at_rev)))
    if bad:
        out.append(
            _f(
                "hub",
                True,
                f"revision {now['revision']} no longer lists the files the rehearsal "
                f"downloaded: {len(bad)} differ, the first {bad[0]}",
            )
        )
    holds = now["listing_at_main"] == at_rev
    if holds != recorded["main_holds_the_revisions_files"]:
        out.append(
            _f(
                "hub",
                True,
                f"main {'holds' if holds else 'no longer holds'} the files of "
                f"{now['revision']}: whether the current state has a tag has changed",
            )
        )
    diff = rm.compare(build, now["listing_at_main"], ignore=IGNORE)
    was = {k: recorded["against_build"][k] for k in diff}
    if diff != was:
        parts = [
            f"{k}: {len(was[k])} then, {len(diff[k])} now"
            for k in sorted(diff)
            if diff[k] != was[k]
        ]
        out.append(
            _f(
                "hub",
                True,
                "what an upload of the build would change on main is not what the "
                f"rehearsal found ({'; '.join(parts)})",
            )
        )
    return out


def github_drift(
    recorded: dict,
    now: dict,
    commit: str,
    archives: dict[str, str],
    content_of: Callable[[str], str | None],
    content: str,
) -> list[dict]:
    """What GitHub shows now against the rehearsal's `github`.

    `archives` is each archive's name and SHA-256 from the manifest. `content_of(sha)` is
    the content hash of a commit of this clone (release_manifest.content_digest), or None
    when the clone does not hold it; `content` is the release commit's.
    """
    if "error" in recorded or "releases_error" in recorded:
        return [_f("github", True, "the rehearsal's own lookup of GitHub failed")]
    out = []
    if now["public"] != recorded["public"]:
        out.append(_f("github", True, "the code repository's visibility changed"))
    out += _moved("github", "tag", recorded["tags"], now["tags"])
    for name, sha in sorted(now["tags"].items()):
        if sha == commit:
            if name not in recorded.get("tags_at_commit", []):
                out.append(
                    _f(
                        "github",
                        True,
                        f"tag {name} is at the release commit and was not when the "
                        "rehearsal was read: it may already be released under that name",
                    )
                )
            continue
        if recorded["tags"].get(name) == sha:
            continue  # seen by the rehearsal, at the same commit, which is not the release's
        held = content_of(sha)
        if held is None:
            out.append(
                _f(
                    "github",
                    True,
                    f"tag {name} is at {sha[:12]}, which this clone does not hold, so it "
                    "cannot be told from a holder of the release commit: fetch the tags",
                )
            )
        elif held == content:
            out.append(
                _f(
                    "github",
                    True,
                    f"tag {name} is at {sha[:12]}, which holds the records of {commit[:12]} "
                    "and is not that commit: a release is tagged at the commit the "
                    "archives are named for",
                )
            )
    for name, sha in sorted(recorded["branches"].items()):
        at = now["branches"].get(name)
        if at != sha:
            out.append(
                _f(
                    "github",
                    False,
                    f"branch {name} was at {sha[:12]} and is "
                    + (f"at {at[:12]}" if at else "gone"),
                )
            )
    new = sorted(set(now["branches"]) - set(recorded["branches"]))
    if new:
        out.append(_f("github", False, f"{len(new)} new branches, the first {new[0]}"))
    was = {r["tag"]: {a["name"]: a for a in r["assets"]} for r in recorded["releases"]}
    for r in now["releases"]:
        assets = {a["name"]: a for a in r["assets"]}
        for name, a in sorted(assets.items()):
            if name in archives:
                same = a.get("digest") == f"sha256:{archives[name]}"
                out.append(
                    _f(
                        "github",
                        True,
                        f"release {r['tag']} already has {name}"
                        + (
                            ", with the manifest's bytes: this commit is released"
                            if same
                            else f", with other bytes than the manifest's ({a.get('digest')}): "
                            "a file of this name that is not this build"
                        ),
                    )
                )
        if r["tag"] not in was:
            out.append(_f("github", False, f"release {r['tag']} is new"))
            continue
        before = was[r["tag"]]
        for name in sorted(set(before) | set(assets)):
            if name not in assets:
                out.append(_f("github", True, f"release {r['tag']} no longer has {name}"))
            elif name not in before:
                if name not in archives:
                    out.append(_f("github", False, f"release {r['tag']} gained {name}"))
            elif (before[name]["digest"], before[name]["bytes"]) != (
                assets[name].get("digest"),
                assets[name]["bytes"],
            ):
                out.append(
                    _f("github", True, f"release {r['tag']}: {name} was replaced by other bytes")
                )
    for tag in sorted(set(was) - {r["tag"] for r in now["releases"]}):
        out.append(_f("github", True, f"release {tag} is gone"))
    return out


def record_drift(manifest: dict, releases: str, holders: list[str], head: str) -> list[dict]:
    """Whether the records are of the commit HEAD releases (scripts/release_holder.py)."""
    if manifest["commit"] != releases:
        return [
            _f(
                "records",
                True,
                f"the records are of {manifest['commit'][:12]} and HEAD ({head[:12]}) "
                f"releases {releases[:12]}: they describe an earlier commit "
                "(`make release-holder` makes them again)",
            )
        ]
    if not holders:
        return [_f("records", True, "HEAD is the release commit and holds no record of itself")]
    return []


def degraded(state: dict) -> bool:
    evidence = state.get("evidence") or {}
    return bool(evidence and (evidence.get("degraded") or evidence.get("current") is False))


def verdict(findings: list[dict], states: list[dict]) -> str:
    if any("error" in s or "releases_error" in s for s in states):
        return "unknown"
    if any(degraded(s) for s in states):
        return "degraded"
    return "moved" if any(f["blocks"] for f in findings) else "unmoved"


def typed(finding: dict, state: dict) -> dict:
    """Attach the state's evidence type to a finding when it is not current evidence."""
    evidence = state.get("evidence") or {}
    if not degraded(state):
        return finding
    return {
        **finding,
        "evidence": {
            "type": evidence.get("type"),
            "current": evidence.get("current") is True,
        },
    }


def compare(
    manifest: dict,
    rehearsal: dict,
    hub: dict,
    github: dict,
    content_of: Callable[[str], str | None],
) -> list[dict]:
    """Every finding of the two public states against one rehearsal and its manifest."""
    out = []
    if "error" in hub:
        out.append(typed(_f("hub", True, f"the Hub did not answer: {hub['error']}"), hub))
    else:
        out += [
            typed(f, hub) for f in hub_drift(rehearsal["hub"], hub, manifest["dataset"]["listing"])
        ]
    err = github.get("error") or github.get("releases_error")
    if err:
        out.append(typed(_f("github", True, f"GitHub did not answer: {err}"), github))
    else:
        archives = {
            c["archive"]: manifest["bundle"]["files"][c["archive"]]["sha256"]
            for c in manifest["bundle"]["components"].values()
        }
        out += [
            typed(f, github)
            for f in github_drift(
                rehearsal["github"],
                github,
                manifest["commit"],
                archives,
                content_of,
                manifest["content_sha256"],
            )
        ]
    return out


# The record ----------------------------------------------------------------------------


def _content_of(repo: Path, observed: str | None = None) -> Callable[[str], str | None]:
    """`observed` is the release commit: a commit of observations on top of its holder
    has its content too (D201), and a tag there is no more a release's than one at the
    holder."""

    def f(sha: str) -> str | None:
        if not rm._has_commit(repo, sha):
            return None
        return rm.content_digest(repo, sha, observed=observed)

    return f


def _show(repo: Path, commit: str, path: str) -> bytes:
    return rb._git(repo, "show", f"{commit}:{path}")


def read(
    repo: Path = ROOT,
    hub=None,
    github=None,
    cache_path: Path | None = None,
    offline: bool = False,
    backoff_seconds: float = 2.0,
    use_cache: bool = True,
    sleeper=time.sleep,
) -> dict:
    """Read the public state and write down what differs from the records at HEAD."""
    mpath, rpath = repo / rm.MANIFEST_PATH, repo / REHEARSAL_PATH
    manifest, rehearsal = json.loads(mpath.read_text()), json.loads(rpath.read_text())
    why = rr.problems(rpath, mpath)
    if why:
        raise DriftError("the rehearsal does not agree with the manifest: " + "; ".join(why))
    head = rh.head_of(repo)
    releases, holders = rh.release_commit(repo), rh.holders_of(repo)
    archives = [c["archive"] for c in manifest["bundle"]["components"].values()]
    cache = cache_path if cache_path is not None else default_cache_path(repo)
    if not use_cache:
        cache = None
    if hub is None:
        backoff = BackoffJSON(max_sleep=backoff_seconds, sleeper=sleeper)
        key = cache_key({"repo": rm.REPO, "revision": rm.HUB_REVISION})
        hub = state_with_cache(
            "hub",
            key,
            lambda: hub_now(rm.REPO, rm.HUB_REVISION, backoff),
            cache,
            offline,
            backoff,
        )
    if github is None:
        backoff = BackoffJSON(max_sleep=backoff_seconds, sleeper=sleeper)
        key = cache_key(
            {
                "repo": rr.GITHUB_REPO,
                "commit": manifest["commit"],
                "archives": sorted(archives),
            }
        )
        github = state_with_cache(
            "github",
            key,
            lambda: rr.github_state(manifest["commit"], archives, get_json=backoff),
            cache,
            offline,
            backoff,
        )
    findings = record_drift(manifest, releases, holders, head)
    findings += compare(manifest, rehearsal, hub, github, _content_of(repo, manifest.get("commit")))
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/release_drift.py: the public state read at the times "
        "below, against the rehearsal and the manifest named by hash. Nothing was uploaded, "
        "no tag or release was made and no command of the rehearsal was run. What is "
        "public can change after the lookups.",
        "head": head,
        "head_releases": releases,
        "commit": manifest["commit"],
        "manifest_sha256": _sha256(mpath.read_bytes()),
        "rehearsal_sha256": _sha256(rpath.read_bytes()),
        "rehearsal_checked_utc": {
            k: rehearsal[k].get("checked_utc") for k in ("hub", "github") if k in rehearsal
        },
        "uploaded": False,
        "credentials_present": {
            "hub": rm.credentials_present(),
            "github": rr.github_credentials_present(),
        },
        "dataset_compared_by": "the hashes the Hub lists; no file was downloaded",
        "lookup": {
            "offline": offline,
            "cache": cache is not None,
            "backoff_seconds": backoff_seconds,
        },
        "hub": hub,
        "github": github,
        "findings": findings,
        "blocking": sum(f["blocks"] for f in findings),
        "verdict": verdict(findings, [hub, github]),
    }


def record_value_and_writer_bytes(path: Path) -> tuple[dict, bytes]:
    """The record value and the exact bytes its writer form must preserve.

    A committed record may be a registered exact-byte compressed envelope. The envelope
    is evidence representation, not a summary: its decoded payload must be the writer's
    bytes byte-for-byte before the record's own semantic checks are made.
    """
    data = path.read_bytes()
    text = data.decode("utf-8")
    obj = json.loads(text)
    if egp.is_compressed_envelope_object(obj):
        raw = egp.decode_compressed(text, str(path))
        return json.loads(raw.decode("utf-8")), raw
    return obj, data


def record_problems(path: Path, repo: Path = ROOT) -> list[str]:
    """What is wrong with a written record. No network.

    The findings are made again from the states the record holds and the two records it
    names by hash, taken from the commit it was read at (`head`). A clone that does not
    hold that commit checks the form alone and says so.
    """
    try:
        d, stored_writer_bytes = record_value_and_writer_bytes(path)
    except (OSError, UnicodeDecodeError, ValueError, egp.PolicyError) as e:
        return [f"{path.name}: {e}"]
    if d.get("schema") != SCHEMA:
        return [f"schema is {d.get('schema')!r}, not {SCHEMA!r}"]
    why = []
    if stored_writer_bytes != rm.manifest_bytes(d):
        why.append("the file is not in the form artifacts are written in")
    if d.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    if d.get("blocking") != sum(f["blocks"] for f in d["findings"]):
        why.append("`blocking` is not the count of the findings that block")
    if d.get("verdict") != verdict(d["findings"], [d["hub"], d["github"]]):
        why.append("the verdict is not what the findings and the lookups give")
    if not rm._has_commit(repo, d["head"]):
        return why
    try:
        mb = _show(repo, d["head"], rm.MANIFEST_PATH)
        rbytes = _show(repo, d["head"], REHEARSAL_PATH)
    except rb.BundleError as e:
        return [*why, f"the records at {d['head'][:12]} cannot be read: {e}"]
    if (_sha256(mb), _sha256(rbytes)) != (d["manifest_sha256"], d["rehearsal_sha256"]):
        return [*why, f"the records at {d['head'][:12]} are not the ones the file names by hash"]
    manifest = json.loads(mb)
    releases = rh.release_commit(repo, d["head"])
    if (manifest["commit"], releases) != (d["commit"], d["head_releases"]):
        why.append("the commits the file names are not the ones the history gives")
    again = record_drift(manifest, releases, rh.holders_of(repo, d["head"]), d["head"])
    again += compare(
        manifest,
        json.loads(rbytes),
        d["hub"],
        d["github"],
        _content_of(repo, manifest.get("commit")),
    )
    if again != d["findings"]:
        why.append("the findings are not what the stored states and the records give")
    return why


# The runbook ---------------------------------------------------------------------------


def runbook_problems(
    manifest: dict, rehearsal: dict, manifest_sha256: str, tag: str, hub_tag: str | None
) -> list[str]:
    """Why no runbook is written from these records for this tag."""
    why = []
    if rehearsal.get("commit") != manifest.get("commit"):
        why.append("the rehearsal and the manifest name different commits")
    if rehearsal.get("manifest_sha256") != manifest_sha256:
        why.append("the manifest is not the one the rehearsal was read against")
    if not (rehearsal.get("dry_run") or {}).get("would_upload"):
        why.append("the rehearsal has no dry run that would upload")
    hub, github = rehearsal.get("hub") or {}, rehearsal.get("github") or {}
    if not hub or "error" in hub:
        why.append("the rehearsal has no answer from the Hub")
    elif not _HEX40.fullmatch(str(hub.get("head"))):
        why.append("the rehearsal's head of the Hub is not a commit id")
    if not github or "error" in github or "releases_error" in github:
        why.append("the rehearsal has no answer from GitHub")
    if github.get("archives_already_released"):
        why.append("an archive of this commit is already attached to a release")
    if github.get("tags_at_commit"):
        why.append(f"the release commit already has a tag: {github['tags_at_commit']}")
    if not _TAG.fullmatch(tag) or ".." in tag or tag.endswith((".", ".lock")):
        why.append(f"{tag!r} is not a tag name this script writes into a shell script")
    elif tag in github.get("tags", {}):
        why.append(f"tag {tag} exists on GitHub, at {github['tags'][tag][:12]}")
    cmds = rehearsal.get("commands") or {}
    if hub and "error" not in hub and not cmds.get("dataset_current_state_is_the_tagged_revision"):
        if hub_tag is None:
            why.append("main on the Hub has no tag of its state: give --hub-tag for it")
        elif not _TAG.fullmatch(hub_tag) or hub_tag in hub.get("tags", {}):
            why.append(f"{hub_tag!r} is not a new tag name for the Hub")
    return why


def runbook(manifest: dict, rehearsal: dict, holder: str, tag: str, hub_tag: str | None) -> str:
    """The shell script of one release. Every line of it is the rehearsal's, filled in."""
    c = rehearsal["commands"]
    c12, hub = c["commit12"], rehearsal["hub"]

    def fill(line: str) -> str:
        line = line.replace("<holder>", holder).replace("<tag-of-current-state>", hub_tag or "")
        return line.replace("<tag>", tag)

    def block(lines: list[str]) -> str:
        return "\n".join(f"  {fill(ln)}" for ln in lines)

    dataset = list(c["dataset"])
    if c["dataset_current_state_is_the_tagged_revision"]:
        dataset = dataset[1:]  # main holds the tagged revision's files: no new tag needed
    dataset[-1] += f" --expect-hub-head {hub['head']}"
    delete = c["dataset_files_to_delete_by_hand"] or []
    by_hand = [
        "# The publisher removes no file. After `dataset`, delete these on the Hub by",
        "# hand, in a commit of their own (D106):",
        *[f"#   {p}" for p in delete],
    ]
    lines = [
        "#!/bin/sh",
        "# Written by scripts/release_drift.py --runbook. Not run by the script that wrote it.",
        f"# Release commit {manifest['commit']}",
        f"# Holder         {holder}",
        f"# Manifest       sha256 {rehearsal['manifest_sha256']}",
        f"# Dataset        digest {c['dataset_digest']}",
        f"# Hub main       {hub['head']} (read {hub['checked_utc']})",
        f"# GitHub         read {rehearsal['github']['checked_utc']}",
        "#",
        "#   sh PUBLISH.sh check                           checks only; uploads nothing",
        f"#   LACUNA_PUBLISH={c12} sh PUBLISH.sh dataset   uploads the dataset to the Hub",
        f"#   LACUNA_PUBLISH={c12} sh PUBLISH.sh github    tags the commit, makes the release",
        "#",
        "# Run `check` first, in a clean clone with the history and the tags. `dataset` and",
        "# `github` need a login each: " + "; ".join(c["login"]) + ".",
        *(by_hand if delete else []),
        "set -eu",
        "",
        "publish_guard() {",
        f'  if [ "${{LACUNA_PUBLISH:-}}" != "{c12}" ]; then',
        f'    echo "refused: set LACUNA_PUBLISH={c12} to publish; nothing was run" >&2',
        "    exit 2",
        "  fi",
        "}",
        "",
        "at_release_commit() {",
        f'  if [ "$(git rev-parse HEAD)" != "{manifest["commit"]}" ]; then',
        '    echo "refused: HEAD is not the release commit; run the check stage" >&2',
        "    exit 1",
        "  fi",
        f"  uv run python scripts/release_rehearsal.py --built {rr.MANIFEST_COPY}",
        "}",
        "",
        'case "${1:-}" in',
        "check)",
        "  set -x",
        block(c["check_at_the_holder"]),
        "  # What is public now, against what the rehearsal read (D180).",
        "  make release-drift",
        block(c["check_at_the_release_commit"]),
        "  ;;",
        "dataset)",
        "  publish_guard",
        "  at_release_commit",
        "  set -x",
        block(dataset),
        "  ;;",
        "github)",
        "  publish_guard",
        "  at_release_commit",
        "  set -x",
        block(c["github_release"]),
        "  ;;",
        "*)",
        '  echo "usage: sh PUBLISH.sh check|dataset|github" >&2',
        "  exit 2",
        "  ;;",
        "esac",
    ]
    return "\n".join(lines) + "\n"


def write_runbook(repo: Path, out: Path, tag: str, hub_tag: str | None, holder: str | None) -> int:
    """Refuse unless `holder` holds the two records of the commit it releases; then write."""
    try:
        holder = rh.head_of(repo, holder or "HEAD")
        mb, rbytes = _show(repo, holder, rm.MANIFEST_PATH), _show(repo, holder, REHEARSAL_PATH)
        manifest, rehearsal = json.loads(mb), json.loads(rbytes)
        why = runbook_problems(manifest, rehearsal, _sha256(mb), tag, hub_tag)
        releases = rh.release_commit(repo, holder)
        if releases != manifest.get("commit") or holder == releases:
            why.append(
                f"{holder[:12]} is not a holder of the commit its manifest names "
                f"({str(manifest.get('commit'))[:12]}): it releases {releases[:12]}"
            )
        elif rm.content_digest(repo, releases) != manifest.get("content_sha256"):
            why.append("the manifest's content hash is not its commit's")
        if rehearsal.get("commands") != rr.commands(
            manifest, rehearsal.get("hub") or None, _sha256(mb)
        ):
            why.append("the rehearsal's commands are not the ones its manifest gives")
    except (OSError, ValueError, KeyError, TypeError, rb.BundleError, rh.HolderError) as e:
        why = [f"{type(e).__name__}: {e}"]
    if why:
        print("release-drift: no runbook written:\n  " + "\n  ".join(why), file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(runbook(manifest, rehearsal, holder, tag, hub_tag))
    print(f"wrote {out} for {manifest['commit'][:12]} (holder {holder[:12]}, tag {tag})")
    print("nothing was run and nothing was uploaded")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--record", type=Path, help="write what was read and found to this file")
    p.add_argument("--check", type=Path, metavar="FILE", help="verify a record; no network")
    p.add_argument("--offline", action="store_true", help="read only the local cache; degraded")
    p.add_argument(
        "--cache", type=Path, help="the local public-state cache (default: git metadata)"
    )
    p.add_argument("--no-cache", action="store_true", help="neither read nor write the cache")
    p.add_argument(
        "--backoff-seconds",
        type=float,
        default=2.0,
        help="total bounded sleep budget for rate-limit retries",
    )
    p.add_argument("--runbook", action="store_true", help="write the runbook; no network")
    p.add_argument("--tag", help="with --runbook: the name of the release on GitHub")
    p.add_argument("--hub-tag", help="with --runbook: a tag for the Hub's state before the upload")
    p.add_argument("--holder", help="with --runbook: the commit that holds the records (HEAD)")
    p.add_argument("--out", type=Path, default=RUNBOOK, help="with --runbook: the file to write")
    a = p.parse_args(argv)
    if a.no_cache and (a.cache or a.offline):
        p.error("--no-cache cannot be combined with --cache or --offline")
    if a.backoff_seconds < 0:
        p.error("--backoff-seconds must not be negative")
    if a.check:
        why = record_problems(a.check)
        print("\n".join(why) if why else f"{a.check.name}: the findings are the record's own")
        return 1 if why else 0
    if a.runbook:
        if not a.tag:
            p.error("--runbook needs --tag")
        return write_runbook(ROOT, a.out, a.tag, a.hub_tag, a.holder)
    try:
        rec = read(
            ROOT,
            cache_path=a.cache,
            offline=a.offline,
            backoff_seconds=a.backoff_seconds,
            use_cache=not a.no_cache,
        )
    except (DriftError, rh.HolderError, rb.BundleError, OSError, ValueError, KeyError) as e:
        print(f"release-drift: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    for name in ("hub", "github"):
        evidence = rec[name].get("evidence") or {}
        if evidence.get("degraded"):
            print(
                f"evidence {name}: {evidence.get('type')}, not current "
                f"({evidence.get('live_error')})"
            )
    for f in rec["findings"]:
        print(f"{'BLOCKS' if f['blocks'] else 'note  '}  {f['where']}: {f['what']}")
    when = time.strftime("%FT%TZ", time.gmtime())
    print(
        f"release-drift: {rec['verdict']} ({rec['blocking']} blocking, "
        f"{len(rec['findings']) - rec['blocking']} notes) against the rehearsal of "
        f"{rec['commit'][:12]}, at {when}; nothing was uploaded"
    )
    if a.record:
        a.record.parent.mkdir(parents=True, exist_ok=True)
        a.record.write_bytes(rm.manifest_bytes(rec))
        print(f"wrote {a.record}")
    return {"unmoved": 0, "moved": 1, "unknown": 2, "degraded": 2}[rec["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
