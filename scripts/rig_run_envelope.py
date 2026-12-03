#!/usr/bin/env python3
"""What a run of the rig reads, by the byte, at a commit; whether a record on file is of
the commit it names; and what stops a run before it starts.

  uv run python scripts/rig_run_envelope.py status [--ref REF] [--json] [--require a,b]
        # the envelope of REF, and each rig-smoke record in REF held to it. Reads git.
  uv run python scripts/rig_run_envelope.py gate [--json]
        # every reason not to start a run in this working copy now, or none. Reads git,
        # the files on disk, and what docker answers to commands that read. Starts nothing.
  uv run python scripts/rig_run_envelope.py steps [--json]
        # the commands of a run at a holder, in order, each with what it must leave
  uv run python scripts/rig_run_envelope.py doc [--check]
        # docs/RIG-RUN-ENVELOPE.md, written from the lists below and the records on file

D241. `scripts/rig_inputs_equal.py` (D229) lists what a run reads and its manifest does
not hash, and says of each file whether its bytes moved. Three of its answers are
coarser than the question:

  .dockerignore  "moved" is of the file. What reaches the image is the set of files the
                 two COPY lines of rig/Dockerfile take once the file is applied. Here
                 that set is computed at a commit (COPIED), with each file's mode, which
                 the manifest's hash of contents does not hold and an image layer does.
  the recipes    two recipes and two variables are compared. A recipe also runs under
                 every line of the Makefile that sets the environment or the shell of
                 all recipes (MAKE_GLOBALS). Those lines are compared here as well.
  the record     a record says `source_worktree_dirty: false`, which is `git status` of
                 src, rig and scripts when it ran: not uv.lock, not .dockerignore, not
                 the Makefile, not pyproject.toml, and not a file .gitignore hides. Here
                 the four things the manifest hashes are made again from the blobs of
                 the commit the record names and compared with the record. Equal says
                 the run read that commit's bytes for all it hashed, whatever the
                 working copy was called.

Nothing here runs the rig, builds an image, pulls or starts a container, and nothing it
writes is a record of a run. Claims (`--require`; default `record-of-its-commit`):

  record-of-its-commit  the record `rig-inputs-equal` reads has the four hashes its own
                        commit gives
  copy-is-hashed        at the ref, the files the image copies are exactly the files the
                        manifest hashes (src as `source_files` lists it, and
                        rig/requirements.txt)
  copied-equal          the files the image copies, with their modes, are the same at
                        the record's commit and the ref
  recipes-equal         the two recipes, their variables and MAKE_GLOBALS are the same
  run-inputs-equal      the three above, pyproject.toml the same bytes, and no hashed
                        path moved
  run-at-this-holder    as in D229: the record is of this release. No claim above makes
                        this one true; only a run does
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_evidence as ev  # noqa: E402
import rig_inputs_equal as rie  # noqa: E402

SCHEMA = "lacuna-rig-run-envelope/1"
DECISION = "D241"
DOC = ROOT / "docs" / "RIG-RUN-ENVELOPE.md"
DOCKERFILE, IGNORE = "rig/Dockerfile", ".dockerignore"
GNU_TIME = Path("/usr/bin/time")
# Lines of the Makefile that every recipe runs under: what is exported to it, the shell
# it is given to, and other files read as part of this one.
MAKE_GLOBALS = re.compile(
    r"^(export|unexport|include|-include|sinclude|SHELL|\.SHELLFLAGS|\.ONESHELL|"
    r"\.EXPORT_ALL_VARIABLES|\.POSIX|MAKEFLAGS)\b"
)
CLAIMS = (
    "record-of-its-commit",
    "copy-is-hashed",
    "copied-equal",
    "recipes-equal",
    "run-inputs-equal",
    "run-at-this-holder",
)
# What the matcher below does not read. A .dockerignore with one of these is refused,
# not guessed at.
NOT_READ = (
    "a character class or an escape in a .dockerignore pattern ([ or \\)",
    "a COPY line with a flag, more than one source, or a wildcard",
    "a symbolic link among the files copied (git mode 120000)",
)
NOT_SAID = (
    "that the rig runs at the ref, or would pass: nothing was started",
    "that the image a build makes from equal inputs is the same image: the record keeps "
    "the id of the one it ran, and docs/RIG-INPUTS-EQUAL.md compares those on file",
    "that the working copy was clean when a record was made, beyond the files its "
    "manifest hashes: .dockerignore, the Makefile and pyproject.toml of the working copy "
    "are in no record on file",
    "anything of study 5, whose runs are sealed and are not smoke runs",
)


class EnvelopeError(Exception):
    pass


# .dockerignore ---------------------------------------------------------------------------


def _regex(pattern: str) -> re.Pattern:
    """One pattern as the builder reads it: `*` and `?` stay inside a path segment, `**`
    crosses them, everything else is itself."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**", i):
            i += 2
            if pattern.startswith("/", i):
                out, i = out + "(?:.*/)?", i + 1
            else:
                out += ".*"
            continue
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile(out)


def ignore_rules(text: str) -> list[tuple[bool, re.Pattern, str]]:
    """(keeps, pattern, as written) for each line that is a pattern, in order."""
    rules = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        keeps = line.startswith("!")
        pat = line[1:].strip() if keeps else line
        if "[" in pat or "\\" in pat:
            raise EnvelopeError(f"{IGNORE}: `{line}` has a class or an escape: not read")
        pat = str(PurePosixPath(pat.lstrip("/")))
        rules.append((keeps, _regex(pat), line))
    return rules


def in_context(path: str, rules: list[tuple[bool, re.Pattern, str]]) -> bool:
    """Whether the build can see `path`: the last pattern that matches it or a folder
    above it decides, and a path no pattern matches is seen."""
    parts = path.split("/")
    prefixes = ["/".join(parts[: n + 1]) for n in range(len(parts))]
    seen = True
    for keeps, pattern, _ in rules:
        if any(pattern.fullmatch(p) for p in prefixes):
            seen = keeps
    return seen


def copy_sources(dockerfile: str) -> list[str]:
    """The first word after COPY on each such line: what the image takes from the tree."""
    out = []
    for line in dockerfile.splitlines():
        words = line.split()
        if not words or words[0].upper() != "COPY":
            continue
        if len(words) != 3 or words[1].startswith("--") or any(c in words[1] for c in "*?["):
            raise EnvelopeError(f"{DOCKERFILE}: `{line.strip()}` is not `COPY one-path dest`")
        out.append(str(PurePosixPath(words[1])))
    return out


def under(path: str, sources: list[str]) -> bool:
    return any(path == s or path.startswith(s + "/") for s in sources)


def hashed_rule(path: str) -> bool:
    """`source_files` of scripts/rig_run.py, asked of one path under src."""
    parts = path.split("/")
    return (
        parts[0] == "src"
        and not path.endswith(".pyc")
        and not {"__pycache__", ".DS_Store"} & set(parts)
    )


# A commit --------------------------------------------------------------------------------


def _tree(repo: Path, commit: str) -> dict[str, tuple[str, str]]:
    """path -> (mode, blob id) for every file of the commit."""
    out = {}
    for entry in ev._git(repo, "ls-tree", "-r", "-z", commit).split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            mode, _, oid = meta.split()
            out[path] = (mode, oid)
    return out


def _sha256_of(repo: Path, oids: list[str]) -> dict[str, str]:
    """sha256 of the bytes of each blob, read in one `git cat-file --batch`."""
    if not oids:
        return {}
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input="".join(o + "\n" for o in oids).encode(),
        capture_output=True,
        check=True,
    )
    out, data, at = {}, r.stdout, 0
    for oid in oids:
        end = data.index(b"\n", at)
        size = int(data[at:end].split()[2])
        out[oid] = hashlib.sha256(data[end + 1 : end + 1 + size]).hexdigest()
        at = end + 1 + size + 1
    return out


def _tree_hash(digests: dict[str, str]) -> str:
    """`lacuna.rig.manifest.tree_hash`, over path -> sha256: the paths in the order
    `sorted` gives `Path` objects, which is by their parts."""
    lines = [f"{p} {digests[p]}" for p in sorted(digests, key=lambda p: p.split("/"))]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _digest(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def make_globals(makefile: str) -> list[str]:
    return [line.rstrip() for line in makefile.splitlines() if MAKE_GLOBALS.match(line)]


def envelope(repo: Path, commit: str) -> dict:
    """What a run made from a clean checkout of `commit` reads, from git alone."""
    tree = _tree(repo, commit)
    ignore = rie._show(repo, commit, IGNORE) or ""
    makefile = rie._show(repo, commit, "Makefile") or ""
    rules = ignore_rules(ignore)
    sources = copy_sources(rie._show(repo, commit, DOCKERFILE) or "")
    copied = {p: tree[p] for p in sorted(tree) if under(p, sources) and in_context(p, rules)}
    links = [p for p, (mode, _) in copied.items() if mode == "120000"]
    if links:
        raise EnvelopeError(f"a symbolic link is copied into the image: {', '.join(links)}")
    hashed_src = sorted(p for p in tree if hashed_rule(p))
    configs = sorted(
        p
        for p in tree
        if p in ("rig/compose.yaml", DOCKERFILE, "rig/requirements.txt")
        or (p.startswith("rig/config/") and p.count("/") == 2)
    )
    single = [p for p in ("scripts/rig_run.py", "uv.lock") if p in tree]
    sha = _sha256_of(repo, sorted({tree[p][1] for p in [*hashed_src, *configs, *single]}))
    hashed_set = {
        *hashed_src,
        *(["rig/requirements.txt"] if "rig/requirements.txt" in tree else []),
    }
    targets = rie.targets_of(makefile)
    lines_globals = make_globals(makefile)
    out = {
        "commit": commit,
        "manifest": {
            "source_sha256": _tree_hash({p: sha[tree[p][1]] for p in hashed_src}),
            "driver_sha256": sha.get(tree.get("scripts/rig_run.py", ("", ""))[1]),
            "lock_sha256": sha.get(tree.get("uv.lock", ("", ""))[1]),
            "configs": {p[len("rig/") :]: sha[tree[p][1]] for p in configs},
        },
        "copy_sources": sources,
        "copied_files": len(copied),
        "copied_digest": _digest([f"{m} {o} {p}" for p, (m, o) in copied.items()]),
        "copied_executable": sorted(p for p, (m, _) in copied.items() if m == "100755"),
        "copied_not_hashed": sorted(set(copied) - hashed_set),
        "hashed_not_copied": sorted(hashed_set - set(copied)),
        "dockerignore_sha256": hashlib.sha256(ignore.encode()).hexdigest(),
        "dockerignore_patterns": [line for _, _, line in rules],
        "recipes_digest": _digest([json.dumps(targets, sort_keys=True), *lines_globals]),
        "make_globals": lines_globals,
        "smoke_params": rie.smoke_params(makefile),
        "pyproject_sha256": hashlib.sha256(
            (rie._show(repo, commit, "pyproject.toml") or "").encode()
        ).hexdigest(),
    }
    out["copy_is_hashed"] = not out["copied_not_hashed"] and not out["hashed_not_copied"]
    out["fingerprint"] = _digest(
        [
            json.dumps(out["manifest"], sort_keys=True),
            out["copied_digest"],
            out["recipes_digest"],
            out["pyproject_sha256"],
        ]
    )
    return out


MANIFEST_KEYS = ("source_sha256", "driver_sha256", "lock_sha256", "configs")
SAME = ("copied_digest", "recipes_digest", "pyproject_sha256", "dockerignore_sha256")


def record_against(repo: Path, row: dict, body: dict, here: dict) -> dict:
    """One record of `rig_inputs_equal.status`, held to the envelope of its own commit
    and that envelope to the ref's."""
    out = {k: row.get(k) for k in ("record", "commit", "word", "counts", "run_at_this_holder")}
    commit = ev.resolve(repo, str(row.get("commit") or ""))
    if commit is None:
        return {**out, "of_its_commit": None, "why": "its commit is not in this clone"}
    then = envelope(repo, commit)
    differs = [k for k in MANIFEST_KEYS if body.get(k) != then["manifest"][k]]
    out["of_its_commit"] = not differs
    out["differs_from_its_commit"] = differs
    out["fingerprint_then"] = then["fingerprint"]
    out["copied_files_then"] = then["copied_files"]
    out["same"] = {k: then[k] == here[k] for k in SAME}
    out["hashed_moved"] = row.get("hashed_moved")
    out["run_inputs_equal"] = bool(
        out["of_its_commit"]
        and here["copy_is_hashed"]
        and out["same"]["copied_digest"]
        and out["same"]["recipes_digest"]
        and out["same"]["pyproject_sha256"]
        and row.get("hashed_moved") == []
    )
    return out


def status(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    base = rie.status(repo, ref)
    here = envelope(repo, base["ref"])
    bodies = ev.records_at(repo, ref, "rig-smoke")
    rows = [record_against(repo, r, bodies[r["record"]], here) for r in base["records"]]
    best = next((r for r in rows if r["record"] == base["read"]), None)
    same = (best or {}).get("same") or {}
    claims = {
        "record-of-its-commit": bool(best and best["of_its_commit"]),
        "copy-is-hashed": here["copy_is_hashed"],
        "copied-equal": bool(same.get("copied_digest")),
        "recipes-equal": bool(same.get("recipes_digest")),
        "run-inputs-equal": bool(best and best.get("run_inputs_equal")),
        "run-at-this-holder": base["claims"]["run-at-this-holder"],
    }
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "ran_the_rig": False,
        "ref": base["ref"],
        "is_holder": base["is_holder"],
        "envelope": here,
        "records": rows,
        "read": base["read"],
        "claims": claims,
        "not_said": list(NOT_SAID),
    }


def status_lines(report: dict) -> list[str]:
    e = report["envelope"]
    lines = [
        f"envelope: at {report['ref'][:12]} ({DECISION}); nothing was run to say this",
        f"envelope: the image copies {e['copied_files']} files ({', '.join(e['copy_sources'])}, "
        f"less what {IGNORE} keeps out); {len(e['copied_executable'])} executable; "
        f"digest {e['copied_digest'][:12]}",
        "envelope: they are "
        + (
            "exactly the files the manifest hashes"
            if e["copy_is_hashed"]
            else "NOT the files the manifest hashes: copied and not hashed "
            f"{e['copied_not_hashed'][:5]}, hashed and not copied {e['hashed_not_copied'][:5]}"
        ),
        f"envelope: recipes and {len(e['make_globals'])} lines every recipe runs under: "
        f"digest {e['recipes_digest'][:12]}; fingerprint of the whole {e['fingerprint'][:12]}",
    ]
    for r in report["records"]:
        if r["of_its_commit"] is None:
            lines.append(f"envelope:   {r['record']}: {r['why']}")
            continue
        own = (
            "its four hashes are its commit's"
            if r["of_its_commit"]
            else f"NOT its commit's: {', '.join(r['differs_from_its_commit'])}"
        )
        moved = [k.rsplit("_", 1)[0] for k, v in r["same"].items() if not v]
        lines.append(
            f"envelope:   {r['record']}: {r['word']}; {own}; since then "
            + (f"moved: {', '.join(moved)}" if moved else "nothing of the envelope moved")
            + ("" if r["run_inputs_equal"] or not r["counts"] else "; run inputs not equal")
        )
    lines += [f"envelope: {name}: {'yes' if report['claims'][name] else 'no'}" for name in CLAIMS]
    lines += [f"envelope: not said: {x}" for x in report["not_said"]]
    return lines


# The working copy, before a run -----------------------------------------------------------


def on_disk(repo: Path, sources: list[str], rules: list) -> dict[str, str]:
    """path -> the mode git would give it, for each file on disk the image would copy.
    Follows no link: a link is named as one."""
    out = {}
    for src in sources:
        top = repo / src
        walk = [top] if top.is_file() or top.is_symlink() else []
        if top.is_dir() and not top.is_symlink():
            for folder, _, files in os.walk(top):
                walk += [Path(folder) / f for f in files]
        for f in walk:
            rel = f.relative_to(repo).as_posix()
            if in_context(rel, rules):
                link = f.is_symlink()
                out[rel] = "120000" if link else "100755" if os.access(f, os.X_OK) else "100644"
    return out


def gate(
    repo: Path = ROOT,
    docker: Callable[..., tuple[int, str]] = rie._docker,
    gnu_time: Path = GNU_TIME,
) -> dict:
    """Every reason not to start `make release-evidence-run KIND=rig-smoke` here, now."""
    head = ev.rh.head_of(repo)
    here = envelope(repo, head)
    refusals = list(ev.run_problems(repo, "rig-smoke"))
    notes = []
    if not here["copy_is_hashed"]:
        refusals.append(
            "at this commit the image copies files the manifest does not hash, or the "
            f"reverse: {[*here['copied_not_hashed'], *here['hashed_not_copied']][:5]}"
        )
    # A file .gitignore hides is in no `git status` and can still be under src.
    tree = _tree(repo, head)
    rules = ignore_rules(rie._show(repo, head, IGNORE) or "")
    committed = {
        p: m
        for p, (m, _) in tree.items()
        if under(p, here["copy_sources"]) and in_context(p, rules)
    }
    disk = on_disk(repo, here["copy_sources"], rules)
    extra, gone = sorted(set(disk) - set(committed)), sorted(set(committed) - set(disk))
    modes = sorted(p for p in set(disk) & set(committed) if disk[p] != committed[p])
    filemode = (ev._try(repo, "config", "--get", "core.fileMode") or "true").strip() != "false"
    if extra:
        refusals.append(
            f"{len(extra)} files on disk would be copied into the image and are not in the "
            f"commit ({', '.join(extra[:5])}): `git status` does not show a file "
            ".gitignore hides"
        )
    if gone:
        refusals.append(f"{len(gone)} files the commit copies are not on disk ({gone[:5]})")
    if modes and filemode:
        refusals.append(f"{len(modes)} copied files have another mode on disk ({modes[:5]})")
    short = ev._git(repo, "rev-parse", "--short=7", head).strip()
    on_file = ev.KINDS["rig-smoke"]["tree_path"].format(short=short)
    if (repo / on_file).exists():
        refusals.append(f"{on_file} is on file: a record is not written over")
    if not (gnu_time.is_file() and os.access(gnu_time, os.X_OK)):
        refusals.append(f"GNU time ({gnu_time}) is not on this machine: the target needs it")
    if here["smoke_params"] is None:
        refusals.append("the recipe of rig-smoke has no line that starts scripts/rig_run.py")
    pre = rie.preflight(repo, "HEAD", docker)
    d = pre["docker"]
    if not d["reachable"]:
        refusals.append("docker does not answer on this machine")
    else:
        if d.get("rig_containers_up") != 0:
            refusals.append(
                f"{d.get('rig_containers_up')} containers of the compose project "
                f"{rie.COMPOSE_PROJECT} are up: a second run would share them"
            )
        absent = [k for k, v in d.get("pinned_images_here", {}).items() if not v]
        if absent:
            notes.append(
                f"{len(absent)} pinned images are not on this machine: the run pulls them, "
                "by digest, and fails if a registry does not answer"
            )
    notes.append(
        "HEAD is a holder: a record made here is of this release"
        if pre["status"]["is_holder"]
        else "HEAD is not a holder: a record made here is of this release only if the "
        "holder made next differs from HEAD by records alone (`evidence-only`)"
    )
    return {
        "schema": SCHEMA,
        "about": "Written by scripts/rig_run_envelope.py gate. NOT a record of a run of the "
        "rig: nothing was built, pulled or started. Reasons not to start one, read from "
        "git, the files on disk and docker commands that read.",
        "ran_the_rig": False,
        "head": head,
        "fingerprint": here["fingerprint"],
        "docker_commands_given": pre["docker_commands_given"],
        "refusals": refusals,
        "notes": notes,
        "go": not refusals,
        "what_go_means": "nothing listed stops a run. It does not mean the run would pass.",
    }


def gate_lines(body: dict) -> list[str]:
    lines = [
        f"gate: at {body['head'][:12]}, fingerprint {body['fingerprint'][:12]}; "
        "nothing built, pulled or started"
    ]
    lines += [f"gate: REFUSED: {r}" for r in body["refusals"]]
    lines += [f"gate: note: {n}" for n in body["notes"]]
    lines.append(
        f"gate: go: {body['what_go_means']}"
        if body["go"]
        else f"gate: no go: {len(body['refusals'])} reasons above"
    )
    return lines


# The order of a run at a holder -----------------------------------------------------------

STEPS = (
    (
        "make rig-run-gate",
        "exit 0. Any other exit: do not run; the lines say why",
    ),
    (
        "make release-evidence-run KIND=rig-smoke",
        "exit 0 and `attempt N ended: exit 0, passed`. Exit 1 is a run that did not pass: "
        "it stays in the note, is named where the record is registered, and "
        "`RELEASE_EVIDENCE_ARGS=--again` is a second attempt, not a replacement",
    ),
    (
        "make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke",
        "tests/fixtures/repro/rig_smoke_SHORT.json is in the working copy, and every "
        "attempt not copied is named",
    ),
    (
        "(by hand) name the record in docs/REPRODUCE.md and tests/test_repro_record.py, "
        "with every attempt; an entry in docs/DECISIONS.md",
        "the entry says one machine, one attempt or how many, and the load",
    ),
    (
        "make rig-inputs-equal-doc rig-run-envelope-doc",
        "the two pages list the new record",
    ),
    (
        "make release-evidence-commit",
        "a commit of records alone",
    ),
    (
        "make release-holder",
        "a holder on top of the commit of records",
    ),
    (
        "make rig-run-envelope "
        'RIG_RUN_ENVELOPE_ARGS="--require record-of-its-commit,run-at-this-holder"',
        "exit 0: only now may a page say the rig was run at this release",
    ),
)


def steps(repo: Path = ROOT) -> dict:
    report = status(repo)
    return {
        "schema": SCHEMA,
        "ran_the_rig": False,
        "head": report["ref"],
        "is_holder": report["is_holder"],
        "run_at_this_holder": report["claims"]["run-at-this-holder"],
        "read": report["read"],
        "steps": [{"n": i + 1, "command": c, "leaves": w} for i, (c, w) in enumerate(STEPS)],
    }


def steps_lines(body: dict) -> list[str]:
    lines = [
        f"steps: at {body['head'][:12]}; "
        + ("a holder" if body["is_holder"] else "not a holder")
        + "; a record of this release is "
        + ("on file: nothing below is owed" if body["run_at_this_holder"] else "NOT on file")
    ]
    for s in body["steps"]:
        lines += [f"steps: {s['n']}. {s['command']}", f"steps:      leaves: {s['leaves']}"]
    lines.append(
        "steps: until step 8 exits 0, the word for the rig is the record's "
        "(`make rig-inputs-equal`), and no page says the rig was run at this release"
    )
    return lines


# The page ---------------------------------------------------------------------------------


def doc_text(root: Path = ROOT) -> str:
    """The page. Read from the working copy's records and the commits they name; the
    envelope of HEAD is not on it, since the commit of the page would move it."""
    out = [
        "# What a run of the rig reads, and whether a record is of its commit",
        "",
        "Written by `scripts/rig_run_envelope.py doc`; `--check` fails if this file is not "
        f"what the script writes. {DECISION}. Post hoc, AI-written, not read by the owner. "
        "No run of the rig was made to write it, and it is no record of one.",
        "",
        "`docs/RIG-INPUTS-EQUAL.md` (D229) lists what a run reads and its manifest does not "
        "hash. This page is what `make rig-run-envelope` computes for three of those, "
        "where the earlier answer is `the file moved` and the question is finer.",
        "",
        "## What is computed at a commit, from git alone",
        "",
        f"- **The files the image copies.** Every file of the commit under a source of a "
        f"`COPY` line of `{DOCKERFILE}`, less what `{IGNORE}` of that commit keeps out of "
        "the build (the last pattern that matches a path or a folder above it decides). "
        "The digest is over each file's mode, blob and path. A manifest hashes contents, "
        "so a file made executable changes the image and no hash of the manifest; it "
        "changes this digest.",
        "- **`copy-is-hashed`.** Those files against the ones the manifest hashes: `src` "
        "as `source_files` of `scripts/rig_run.py` lists it, and `rig/requirements.txt`. "
        f"D229 called this a convention. Here it is a comparison, and a change to "
        f"`{IGNORE}` that lets in a file the driver skips, or the reverse, fails it.",
        "- **The recipes.** `rig-smoke` and `rig-smoke-record`, the two variables of "
        "theirs, and every line of the Makefile that all recipes run under (`export`, "
        "`unexport`, `include`, `SHELL`, `.SHELLFLAGS`, `.ONESHELL`, `MAKEFLAGS`).",
        "- **The manifest's four hashes**, made again from the commit's blobs: the hash of "
        "`src`, the driver, `uv.lock`, the files of `rig/`.",
        "",
        "Not read, and refused where met: " + "; ".join(NOT_READ) + ".",
        "",
        "## The records on file, each held to the commit it names",
        "",
        "`of its commit` is yes when the four hashes in the record are the ones its commit "
        "gives. A record says `source_worktree_dirty: false` from `git status` of `src`, "
        "`rig` and `scripts`; this column does not take its word and covers `uv.lock` and "
        "files `.gitignore` hides under `src` as well. It does not cover the "
        f"`{IGNORE}`, the Makefile or `pyproject.toml` of the working copy the run was "
        "made in, which no record on file holds; `make rig-run-gate` refuses a run in a "
        "working copy where they differ from the commit.",
        "",
        "| Record | Commit | Of its commit | Files copied | Executable | Copied is hashed | "
        "Fingerprint |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, body in rie.working_records(root).items():
        commit = ev.resolve(root, str(body.get("commit") or ""))
        if commit is None:
            out.append(f"| `{name}` | not in this clone | not read | | | | |")
            continue
        e = envelope(root, commit)
        differs = [k for k in MANIFEST_KEYS if body.get(k) != e["manifest"][k]]
        out.append(
            f"| `{name}` | `{commit[:7]}` | "
            + ("yes" if not differs else "no: " + ", ".join(differs))
            + f" | {e['copied_files']} | {len(e['copied_executable'])} | "
            f"{'yes' if e['copy_is_hashed'] else 'no'} | `{e['fingerprint'][:12]}` |"
        )
    out += [
        "",
        "Two records with one fingerprint ran commits whose envelope is the same to the "
        "byte. The fingerprint is over the four hashes, the files copied with their "
        "modes, the recipes and `pyproject.toml`; not over the docker server, the machine "
        "or the registries.",
        "",
        "## What stops a run before it starts",
        "",
        "`make rig-run-gate` exits 1, starting nothing, if any of these is so: a change in "
        "the working copy or a git operation in progress (as `release-evidence-run` "
        "refuses); a file on disk that the image would copy and the commit does not have, "
        "which `git status` does not show when `.gitignore` hides it; a copied file "
        "missing or with another mode; `copy-is-hashed` no at HEAD; a record of HEAD "
        "already on file; no GNU time; no recipe line for the driver; docker not "
        f"answering; a container of the compose project `{rie.COMPOSE_PROJECT}` up. A "
        "pinned image that is absent is a note, since the run pulls it by digest. The "
        "docker commands it gives are the three of `make rig-preflight`, which read.",
        "",
        "## The order of a run at a holder",
        "",
        "`make rig-run-steps` prints these with where HEAD stands.",
        "",
    ]
    for i, (command, leaves) in enumerate(STEPS):
        out += [f"{i + 1}. `{command}`" if not command.startswith("(") else f"{i + 1}. {command}"]
        out += [f"   Leaves: {leaves}."]
    out += ["", "## What none of this says", ""]
    out += [f"- {x}" for x in NOT_SAID]
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("status")
    s.add_argument("--ref", default="HEAD")
    s.add_argument("--json", action="store_true")
    s.add_argument("--require", default="record-of-its-commit", metavar="CLAIM[,CLAIM]")
    g = sub.add_parser("gate")
    g.add_argument("--json", action="store_true")
    t = sub.add_parser("steps")
    t.add_argument("--json", action="store_true")
    d = sub.add_parser("doc")
    d.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.what == "status":
            wanted = [c for c in args.require.split(",") if c]
            unknown = [c for c in wanted if c not in CLAIMS]
            if unknown:
                raise EnvelopeError(
                    f"--require: {', '.join(unknown)} is not one of {', '.join(CLAIMS)}"
                )
            report = status(ROOT, args.ref)
            print(json.dumps(report, indent=1) if args.json else "\n".join(status_lines(report)))
            return 0 if all(report["claims"][c] for c in wanted) else 1
        if args.what == "gate":
            body = gate(ROOT)
            print(json.dumps(body, indent=1) if args.json else "\n".join(gate_lines(body)))
            return 0 if body["go"] else 1
        if args.what == "steps":
            body = steps(ROOT)
            print(json.dumps(body, indent=1) if args.json else "\n".join(steps_lines(body)))
            return 0
        text = doc_text()
        if args.check:
            if not DOC.is_file() or DOC.read_text() != text:
                print(f"{DOC.relative_to(ROOT)} is not what the script writes: run `doc`")
                return 1
            print(f"{DOC.relative_to(ROOT)} is what the script writes")
            return 0
        DOC.write_text(text)
        print(f"wrote {DOC.relative_to(ROOT)}")
        return 0
    except (EnvelopeError, rie.RigError, ev.EvidenceError, ev.rh.HolderError) as e:
        print(f"envelope: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
