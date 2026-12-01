#!/usr/bin/env python3
"""Walk the rehearsal's commands at a holder, in a fresh clone, and record what each did.

  uv run python scripts/release_walk.py                 # HEAD is the holder; clone GitHub
  uv run python scripts/release_walk.py --source PATH   # clone another copy of the repository
  uv run python scripts/release_walk.py --check         # the file, no network, no build

Uploads nothing. The lines it runs are the two lists of checks that
artifacts/release/rehearsal.json carries (`check_at_the_holder`,
`check_at_the_release_commit`; docs/RELEASE.md gives the same lines), with `<holder>`
filled in. The lines that log in, upload, tag or release are never run: they are written
into the record as not run, and the tools they name are asked for their `--help` only.

Why a third record. The manifest names the release commit and cannot name the commit that
holds it; the rehearsal is read against the manifest and cannot either. So the lines an
owner is told to type carry `<holder>` as a blank, and nothing committed says which commit
it is or that the lines pass when typed. This file names the holder and holds what each
line returned there. It is written after the holder exists, so it is committed in a commit
after it, alone: a third path a commit may add to the release commit's content
(scripts/release_manifest.py, RECORD_PATHS; D162).

What is walked. A clone of `--source` (GitHub by default, so the holder has to be pushed
first; it is cloned without this machine's git configuration, as anyone would clone a
public repository) is made in a temporary directory, the holder's own manifest and
rehearsal are read from it with `git show`, and each line is given to `bash -c` in the
clone, in order, stopping at the first that fails. Before any line runs, the holder is
checked to be one
(the manifest's commit is its ancestor and its content but for the records), and the lines
are checked to be the ones scripts/release_rehearsal.py writes for that manifest: a
rehearsal edited to carry another line is refused, not run.

The environment the lines get is this process's without the variables that hold a
credential for the Hub or GitHub and without the ones that would point the clone at this
checkout (PYTHONPATH, VIRTUAL_ENV, PYTEST_ADDOPTS and make's own). The names taken out are
recorded; no value is read or written.

What is kept of a line: the line as the rehearsal has it, the line as run, its exit
status and the last line it printed, with the clone's path and any count of seconds taken
out. The whole output goes to `--logs DIR` when given, and is not committed.

`--check` holds a written walk to the manifest and the rehearsal beside it, and to the
holder it names where the clone has that commit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_bundle as rb  # noqa: E402
import release_manifest as rm  # noqa: E402
import release_rehearsal as rr  # noqa: E402

OUT = ROOT / rm.WALK_PATH
SCHEMA = "lacuna-release-walk/1"
REHEARSAL_PATH = "artifacts/release/rehearsal.json"
# The two lists that are run, in this order, and the three that never are.
WALKED = ("check_at_the_holder", "check_at_the_release_commit")
NOT_WALKED = {
    "login": "it asks for a credential, and none is given to anything here",
    "dataset": "it writes to the Hub: the tag of the published state and the upload are "
    "the owner's",
    "github_release": "it creates a tag and a release on GitHub: the owner's",
}
# Taken out of the environment of every line. The first two groups hold credentials.
WITHHELD = (
    *rm.TOKEN_VARS,
    *rr.GITHUB_TOKEN_VARS,
    "PYTHONPATH",
    "VIRTUAL_ENV",
    "PYTEST_ADDOPTS",
    "MAKEFLAGS",
    "MAKELEVEL",
    "MFLAGS",
    "SOURCE_DATE_EPOCH",
    "LACUNA_RELEASE_CHECK",
    "LACUNA_DIST_CHECK",
)
# A tool's own help, read to see that the words a line uses are words the tool has. A line
# here ends in --help and can do nothing else.
FORMS = (
    ("uv run --group dataset hf auth login --help", ()),
    ("uv run --group dataset hf repos tag create --help", ("--repo-type",)),
    (
        "uv run --group dataset python scripts/publish_dataset.py --help",
        ("--dry-run", "--yes-upload", "--public"),
    ),
    ("gh auth login --help", ()),
    ("gh release create --help", ("--notes-file", "--verify-tag")),
)
_SECONDS = re.compile(r"( in [0-9.]+ ?s\b( \([0-9:]+\))?|, [0-9.]+ s\b)")


class WalkError(Exception):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> str:
    return time.strftime("%FT%TZ", time.gmtime())


def clean_env(env: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """The environment a line gets, and the names taken out of it that were set."""
    env = dict(os.environ if env is None else env)
    taken = sorted(v for v in WITHHELD if v in env)
    for v in taken:
        del env[v]
    return env, taken


def last_line(output: str, clone: Path) -> str | None:
    """The last line a command printed, without the clone's path or a count of seconds."""
    for ln in reversed(output.splitlines()):
        if ln.strip():
            ln = ln.strip().replace(str(clone), "<clone>")
            return _SECONDS.sub("", ln)
    return None


def fill(line: str, holder: str) -> str:
    return line.replace("<holder>", holder)


def holder_records(repo: Path, holder: str) -> tuple[dict, bytes, dict, bytes]:
    """The manifest and the rehearsal a commit holds, and why it is not a holder if it is not."""
    try:
        m_bytes = rb._git(repo, "cat-file", "blob", f"{holder}:{rm.MANIFEST_PATH}")
        r_bytes = rb._git(repo, "cat-file", "blob", f"{holder}:{REHEARSAL_PATH}")
        manifest, rehearsal = json.loads(m_bytes), json.loads(r_bytes)
    except (rb.BundleError, ValueError) as e:
        raise WalkError(f"{holder[:12]} does not hold the two records: {e}") from e
    commit = manifest.get("commit")
    if manifest.get("schema") != rm.SCHEMA or not isinstance(commit, str):
        raise WalkError(f"the manifest {holder[:12]} holds is not of schema {rm.SCHEMA}")
    if rm.content_digest(repo, holder) != manifest.get("content_sha256"):
        raise WalkError(
            f"{holder[:12]} is not a holder: its content is not that of {commit[:12]}, the "
            "commit its manifest names, plus the records"
        )
    if commit == holder or not rm._has_commit(repo, commit):
        raise WalkError(f"{commit[:12]}, which the manifest names, is not behind {holder[:12]}")
    if (
        subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, holder],
            capture_output=True,
        ).returncode
        != 0
    ):
        raise WalkError(f"{commit[:12]}, which the manifest names, is not behind {holder[:12]}")
    if rehearsal.get("commit") != commit or rehearsal.get("manifest_sha256") != _sha256(m_bytes):
        raise WalkError(f"the rehearsal {holder[:12]} holds was not read against its manifest")
    want = rr.commands(manifest, rehearsal.get("hub"), _sha256(m_bytes))
    if rehearsal.get("commands") != want:
        raise WalkError(
            "the rehearsal's commands are not the ones scripts/release_rehearsal.py writes "
            "for that manifest: nothing is run"
        )
    return manifest, m_bytes, rehearsal, r_bytes


def _bash(line: str, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    r = subprocess.run(
        ["bash", "-c", line],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    return r.returncode, r.stdout


def walk_lines(
    commands: dict,
    holder: str,
    clone: Path,
    env: dict[str, str],
    run=_bash,
    logs: Path | None = None,
) -> dict[str, list[dict]]:
    """Run the two lists in order, stopping at the first line that fails."""
    out: dict[str, list[dict]] = {}
    failed = False
    for name in WALKED:
        out[name] = []
        for i, line in enumerate(commands[name]):
            ran = fill(line, holder)
            step = {"line": line, "ran": ran, "exit_code": None, "last_line": None}
            if not failed:
                code, output = run(ran, clone, env)
                step["exit_code"], step["last_line"] = code, last_line(output, clone)
                failed = code != 0
                if logs is not None:
                    logs.mkdir(parents=True, exist_ok=True)
                    (logs / f"{name}-{i:02d}.log").write_text(f"$ {ran}\n{output}\nexit {code}\n")
            out[name].append(step)
    return out


def read_forms(clone: Path, env: dict[str, str], run=_bash, which=shutil.which) -> list[dict]:
    """Each tool's --help, and whether it has the words the unrun lines use."""
    out = []
    for line, words in FORMS:
        tool = line.split()[0]
        if which(tool) is None:
            out.append(
                {"read": line, "exit_code": None, "why_not": f"{tool} is not installed here"}
            )
            continue
        code, output = run(line, clone, env)
        out.append({"read": line, "exit_code": code, "has": {w: w in output for w in words}})
    return out


def _version(*cmd: str) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except OSError:
        return None
    return (r.stdout.strip().splitlines() or [None])[0] if r.returncode == 0 else None


def all_passed(steps: dict[str, list[dict]]) -> bool:
    return all(s["exit_code"] == 0 for name in WALKED for s in steps.get(name, [{"exit_code": 1}]))


def walk(
    source: str,
    holder: str,
    source_is_github: bool,
    logs: Path | None = None,
    run=_bash,
    which=shutil.which,
) -> dict:
    env, taken = clean_env()
    with tempfile.TemporaryDirectory(prefix="lacuna-walk-") as tmp:
        clone = Path(tmp) / "lacuna"
        # GitHub is cloned as anyone would clone it: without this machine's git
        # configuration, which may rewrite the address or add a credential.
        anyone = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        r = subprocess.run(
            ["git", "clone", "--quiet", "--no-local", source, str(clone)],
            capture_output=True,
            text=True,
            env={**env, "GIT_TERMINAL_PROMPT": "0", **(anyone if source_is_github else {})},
        )
        if r.returncode != 0:
            raise WalkError(f"the clone failed: {(r.stderr.strip().splitlines() or ['?'])[-1]}")
        if not rm._has_commit(clone, holder):
            raise WalkError(
                f"{holder[:12]} is not in a clone of the source: push the holder first, or "
                "give --source"
            )
        manifest, m_bytes, rehearsal, r_bytes = holder_records(clone, holder)
        started = _now()
        steps = walk_lines(rehearsal["commands"], holder, clone, env, run, logs)
        forms = read_forms(clone, env, run, which)
        # The interpreter the clone's own environment got, which ran the lines above.
        python = last_line(run("uv run --no-sync python --version", clone, env)[1], clone)
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/release_walk.py. The lines under `steps` are the two "
        "lists of checks of the rehearsal the holder below holds, run in order in a fresh "
        "clone, with <holder> filled in; a line after one that failed was not run and has "
        "no exit status. The lines under `not_run` were not run by anything. Nothing was "
        "uploaded, tagged or released.",
        "commit": manifest["commit"],
        "holder": holder,
        "manifest_sha256": _sha256(m_bytes),
        "rehearsal_sha256": _sha256(r_bytes),
        "uploaded": False,
        "clone_of": rr.GITHUB_URL
        if source_is_github
        else "a copy of the repository on the machine of the walk, not GitHub",
        "cloned_with_no_git_configuration_and_no_credential": source_is_github,
        "walked_utc": started,
        "credentials_present": {
            "hub": rm.credentials_present(),
            "github": rr.github_credentials_present(),
        },
        "withheld_from_the_lines": taken,
        "where": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": python,
            "git": _version("git", "--version"),
            "uv": _version("uv", "--version"),
            "make": _version("make", "--version"),
        },
        "steps": steps,
        "all_passed": all_passed(steps),
        "not_run": {
            name: {"why": why, "lines": rehearsal["commands"][name]}
            for name, why in NOT_WALKED.items()
        },
        "forms_read": forms,
    }


def problems(
    path: Path = OUT,
    manifest_path: Path = rm.OUT,
    rehearsal_path: Path = rr.OUT,
    repo: Path | None = ROOT,
) -> list[str]:
    """What is wrong with a written walk, read against the two records. No network, no build."""
    try:
        w = json.loads(path.read_text())
        m_bytes, r_bytes = manifest_path.read_bytes(), rehearsal_path.read_bytes()
        m, r = json.loads(m_bytes), json.loads(r_bytes)
    except (OSError, ValueError) as e:
        return [f"{path.name}: {e}"]
    if w.get("schema") != SCHEMA:
        return [f"schema is {w.get('schema')!r}, not {SCHEMA!r}"]
    why = []
    if path.read_bytes() != rm.manifest_bytes(w):
        why.append("the file is not in the form artifacts are written in")
    if w.get("commit") != m.get("commit"):
        why.append("the walk and the manifest name different commits")
    if w.get("manifest_sha256") != _sha256(m_bytes):
        why.append("the manifest is not the one the walked holder holds")
    if w.get("rehearsal_sha256") != _sha256(r_bytes):
        why.append("the rehearsal is not the one the walked holder holds")
    if w.get("uploaded") is not False:
        why.append("`uploaded` is not false: this script uploads nothing")
    holder = w.get("holder")
    if not isinstance(holder, str) or not re.fullmatch(r"[0-9a-f]{40}", holder):
        return [*why, "no holder is named"]
    if holder == w.get("commit"):
        why.append("the holder is the release commit: a commit cannot hold its own manifest")
    steps, cmds = w.get("steps") or {}, r.get("commands") or {}
    for name in WALKED:
        got = steps.get(name) or []
        if [s.get("line") for s in got] != cmds.get(name):
            why.append(f"the lines of {name} are not the rehearsal's")
        if any(s.get("ran") != fill(s.get("line", ""), holder) for s in got):
            why.append(f"a line of {name} was not run as written, with the holder filled in")
        codes = [s.get("exit_code") for s in got]
        stopped = next((i for i, c in enumerate(codes) if c != 0), len(codes))
        if any(c is not None for c in codes[stopped + 1 :]):
            why.append(f"a line of {name} has an exit status after one that failed")
    if w.get("all_passed") is not all_passed(steps):
        why.append("`all_passed` is not what the exit statuses give")
    not_run = w.get("not_run") or {}
    if {k: v.get("lines") for k, v in not_run.items()} != {k: cmds.get(k) for k in NOT_WALKED}:
        why.append("the lines not run are not the rehearsal's")
    ran = [s.get("ran", "") for name in WALKED for s in steps.get(name) or []]
    if any(ln in ran for v in not_run.values() for ln in v.get("lines") or []):
        why.append("a line that uploads, tags or releases is among the lines run")
    if repo is not None and shutil.which("git") is not None:
        why += history_problems(holder, m, m_bytes, r_bytes, repo)
    return why


def history_problems(holder: str, m: dict, m_bytes: bytes, r_bytes: bytes, repo: Path) -> list[str]:
    """Why the holder a walk names is not the holder of these records in this clone."""
    try:
        head = rb._git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        if not rm._has_commit(repo, holder):
            shallow = rb._git(repo, "rev-parse", "--is-shallow-repository").decode().strip()
            if shallow == "true":
                return []  # cut off before the holder: its absence says nothing
            return [
                f"the walk names holder {holder[:12]}, which is not in this clone: the "
                "history was rewritten after the walk, or the walk came from another branch"
            ]
    except (rb.BundleError, OSError):
        return []  # not a git checkout: nothing to compare with
    why = []
    for rel, data in ((rm.MANIFEST_PATH, m_bytes), (REHEARSAL_PATH, r_bytes)):
        r = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "blob", f"{holder}:{rel}"], capture_output=True
        )
        if r.returncode != 0 or r.stdout != data:
            why.append(f"{holder[:12]} does not hold this {Path(rel).name}")
    if rm.content_digest(repo, holder) != m.get("content_sha256"):
        why.append(f"{holder[:12]} has not the content of the commit the manifest names")
    r = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", holder, head], capture_output=True
    )
    if r.returncode != 0:
        why.append(f"holder {holder[:12]} is not HEAD or an ancestor of it")
    return why


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--holder", default="HEAD", help="the commit that holds the two records")
    p.add_argument("--source", help="what to clone (default: the repository on GitHub)")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--logs", type=Path, help="keep each line's whole output here (not committed)")
    p.add_argument("--check", action="store_true", help="verify --out; run nothing, write nothing")
    a = p.parse_args(argv)
    if a.check:
        why = problems(a.out)
        print("\n".join(why) if why else f"{a.out.name} is the walk of the holder of the manifest")
        return 1 if why else 0
    try:
        holder = rb._git(ROOT, "rev-parse", "--verify", f"{a.holder}^{{commit}}").decode().strip()
        if (
            a.out.resolve() == OUT.resolve()
            and rm.content_digest(ref=holder) != rm.content_digest()
        ):
            raise WalkError(
                f"{a.holder} is not HEAD's content, and {rm.WALK_PATH} is the walk of the "
                "tip's holder: give --out for the walk of another"
            )
        rec = walk(a.source or rr.GITHUB_URL, holder, a.source is None, a.logs)
    except (WalkError, rb.BundleError, OSError) as e:
        print(f"release-walk: {e}", file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(rm.manifest_bytes(rec))
    for name in WALKED:
        for s in rec["steps"][name]:
            code = "not run" if s["exit_code"] is None else f"exit {s['exit_code']}"
            print(f"{code:>8}  {s['ran']}")
    for f in rec["forms_read"]:
        print(f"    read  {f['read']}: {f.get('why_not') or f['has']}")
    print(f"holder {rec['holder']}  release commit {rec['commit']}")
    print(f"wrote {a.out}; nothing was uploaded, tagged or released")
    if a.out.resolve() == OUT.resolve():
        print("commit it alone, after the holder")
    return 0 if rec["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
