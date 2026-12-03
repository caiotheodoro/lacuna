#!/usr/bin/env python3
"""What a rig record that holds as `inputs-equal` says of a commit, and what it does not.

  uv run python scripts/rig_inputs_equal.py status [--ref REF] [--json] [--require a,b]
        # each rig-smoke record in REF: its word there, and, file by file, what a run
        # reads that the word does not compare. Reads git. Runs nothing, asks no docker.
  uv run python scripts/rig_inputs_equal.py preflight [--ref REF] [--out FILE]
        # the same, and what docker on this machine answers to questions that start
        # nothing: its version, whether the images a run needs are here, whether the
        # image the record ran is the one tagged here, whether a rig is up. Not a run.
  uv run python scripts/rig_inputs_equal.py doc [--check]
        # docs/RIG-INPUTS-EQUAL.md, written from the lists below and the records on file

D229. The verifier of the tenth wave: "The rig was not rerun; its record of `a729ad9`
holds as `inputs-equal`". `scripts/release_evidence.py` gives that word when files
moved between the record's commit and the ref and none of RIG_PATHS did. RIG_PATHS is
what the run's manifest hashes (scripts/rig_run.py), and a run reads more than it
hashes. This script lists the rest (READ_NOT_HASHED), says for a ref which of it moved,
and says what is outside the tree altogether (OUTSIDE_THE_TREE). It makes no record of
a run and gives none of its outputs the name of one: `preflight` starts no container,
builds no image and pulls nothing, and what it writes says so in its first field.

Claims (`--require`; `status` exits 1 unless each named is true; default `record-holds`):

  record-holds        a rig-smoke record in the ref holds there and passed
  run-at-this-holder  such a record is of this release: its word is exact, same-content
                      or evidence-only. False of a record that is `inputs-equal`
  unhashed-equal      no file of READ_NOT_HASHED that reaches the run differs between
                      the record's commit and the ref (the targets' recipes are compared
                      for the Makefile, not the file)
  target-asks-same    the parameters `make rig-smoke` passes at the ref are the ones the
                      record says it ran with
  images-pinned-same  every image the record ran that is not the one built from the tree
                      is pinned by that digest in rig/compose.yaml at the ref

None of these says the rig runs now. Only a run says that, and then of one machine once.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_evidence as ev  # noqa: E402

SCHEMA = "lacuna-rig-inputs-equal/1"
DECISION = "D229"
DOC = ROOT / "docs" / "RIG-INPUTS-EQUAL.md"
FIXTURES = "tests/fixtures/repro"
RAN_HERE = ("exact", "same-content", "evidence-only")
TARGETS = ("rig-smoke", "rig-smoke-record")
BUILT_TAG = "lacuna-rig:dev"
COMPOSE_PROJECT = "lacuna-rig"

# What the word compares: scripts/release_evidence.py RIG_PATHS, with where each goes.
HASHED = (
    ("src", "containers and host", "the image is built from it; the driver imports it"),
    ("rig/compose.yaml", "containers", "the services, their networks and the pinned images"),
    ("rig/Dockerfile", "containers", "the base image by digest and the two COPY lines"),
    ("rig/requirements.txt", "containers", "the image's packages, each with its hashes"),
    ("rig/config", "containers", "the gateway's and the three collectors' configuration"),
    ("scripts/rig_run.py", "host", "the driver: the schedule, the keys, the integrity check"),
    ("uv.lock", "host", "the packages of the driver's interpreter"),
)
# What a run by `make rig-smoke-record` reads in the tree and its manifest does not hash.
# `reaches` is whether a change could change what runs (run) or only what is written of
# it afterwards (record).
READ_NOT_HASHED = (
    (
        ".dockerignore",
        "run",
        "the build's context: it decides which files of the tree `COPY src` and "
        "`COPY rig/requirements.txt` can see. The manifest hashes `src` as the driver "
        "lists it, which follows this file only by convention (`source_files` in "
        "scripts/rig_run.py); a change here can change the image and leave "
        "`source_sha256` as it was. The id of the built image would show it.",
    ),
    (
        "Makefile",
        "run",
        "the recipes of `rig-smoke` and `rig-smoke-record`: the parameters of the run "
        "(sessions, pace, stagger) and the refusal of a working copy with changes. The "
        "record keeps the parameters it ran with, so they are compared with the recipe.",
    ),
    (
        "pyproject.toml",
        "run",
        "the project `uv run` makes the driver's environment for. `uv.lock` is hashed "
        "and is made from this file; a change here that leaves the lock as it was "
        "changes no package.",
    ),
    (
        "scripts/repro_record.py",
        "record",
        "writes the record from the files the run left, after the run. It decides what "
        "the record says, not what ran.",
    ),
    (
        "scripts/release_evidence.py",
        "record",
        "starts the target for `make release-evidence-run KIND=rig-smoke` and reads the "
        "record's verdict (`_rig`). It decides which record counts, not what ran.",
    ),
)
# Read by nothing a run starts (tests/test_repro_record.py holds that for the first two).
NOT_READ = ("rig/map.toml", "rig/spikes", "the two release records", "every other file")
OUTSIDE_THE_TREE = (
    "the docker server and its version. A record names the version it ran on; the word "
    "compares no version.",
    "the machine, its kernel and what else it was running. The run is timed against the "
    "wall clock (the lead, the warm-up, the lag allowed), and one attempt on a busy "
    "machine did not pass with nothing changed (tests/fixtures/repro/rig_failed_7e63ea4.json).",
    "the registries. The base image, the collector and the gateway are pinned by digest "
    "and the packages by hash, so a pull gives the same bytes or fails; whether it can "
    "be made at all on a given day is not in the tree.",
    "whether the same inputs build the same image. The record keeps the id of the image "
    "it ran; the records on file with the same container inputs are compared below, and "
    "a run now is the only thing that adds a row.",
    "the port on the host's loopback the kernel's admin route is published on, and "
    "whether another rig is up under the same compose project.",
    "the working copy. A record says whether src, rig or scripts had a change when it "
    "ran; the word reads commits.",
)
NOT_SAID = (
    "that the rig runs at the ref, on this machine or another: no container was started",
    "that a run now would pass: the records on file are passes and give no rate",
    "anything of study 5, whose runs are stressed, sealed and not compared with a smoke run",
    "that a record of this release exists: `inputs-equal` is the word for one that does not",
)
CLAIMS = (
    "record-holds",
    "run-at-this-holder",
    "unhashed-equal",
    "target-asks-same",
    "images-pinned-same",
)


class RigError(Exception):
    pass


# The Makefile's two targets -------------------------------------------------------------


def recipe(makefile: str, target: str) -> str | None:
    """The lines of a target's recipe, without the help text on its rule line."""
    lines = makefile.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(f"{target}:"):
            body = []
            for nxt in lines[i + 1 :]:
                if not nxt.startswith("\t"):
                    break
                body.append(nxt.strip())
            return "\n".join(body)
    return None


def variables(makefile: str, names: tuple[str, ...]) -> dict[str, str | None]:
    """The lines that set the variables a recipe uses, as written."""
    out: dict[str, str | None] = dict.fromkeys(names)
    for line in makefile.splitlines():
        m = re.match(r"([A-Z_]+) *[?:]?= *(.*)", line)
        if m and m.group(1) in out:
            out[m.group(1)] = m.group(2)
    return out


def smoke_params(makefile: str) -> dict[str, float] | None:
    """The numbers `make rig-smoke` passes to the driver: `--name value` pairs of the
    line that starts scripts/rig_run.py. None if there is no such line."""
    for line in (recipe(makefile, "rig-smoke") or "").splitlines():
        if "scripts/rig_run.py" not in line:
            continue
        words, out = shlex.split(line), {}
        for flag, value in zip(words, words[1:], strict=False):
            if flag.startswith("--"):
                try:
                    out[flag[2:].replace("-", "_")] = float(value)
                except ValueError:
                    pass
        return out
    return None


def targets_of(makefile: str) -> dict:
    return {
        "recipes": {t: recipe(makefile, t) for t in TARGETS},
        "variables": variables(makefile, ("RIG_RECORD_LOG", "RIG_RECORD_OUT")),
    }


# The images -----------------------------------------------------------------------------

PINNED = re.compile(r"image:\s*(\S+)@(sha256:[0-9a-f]{64})")


def pinned(compose: str) -> dict[str, str]:
    """digest -> the image name rig/compose.yaml pins it under."""
    return {digest: name for name, digest in PINNED.findall(compose)}


def image_history(records: dict[str, dict]) -> list[dict]:
    """The records grouped by what goes into the containers (the hash of `src` and the
    hashes of the files of rig/), each group with the ids of the image built from the
    tree that its records ran. One id in a group of several records is that many builds
    of the same inputs giving the same image; it is not a proof that the next will."""
    groups: dict[str, dict] = {}
    for name, rec in sorted(records.items()):
        key = json.dumps([rec.get("source_sha256"), rec.get("configs")], sort_keys=True)
        images = rec.get("images") or {}
        ids = sorted(set(images.values()))
        # The built image is the one the python services share: kernel, mcp-a, mcp-b.
        own = images.get("kernel")
        pinned_ids = sorted(i for i in ids if i != own)
        g = groups.setdefault(
            key,
            {
                "source_sha256": rec.get("source_sha256"),
                "records": [],
                "built_image_ids": [],
                "docker_servers": [],
                "pinned_image_ids": [],
            },
        )
        g["records"].append(name)
        for field, values in (
            ("built_image_ids", [own]),
            ("docker_servers", [rec.get("docker_server")]),
            ("pinned_image_ids", pinned_ids),
        ):
            g[field] = sorted({*g[field], *(v for v in values if v)})
    return sorted(groups.values(), key=lambda g: g["records"])


# A record at a ref ----------------------------------------------------------------------


def _show(repo: Path, commit: str, path: str) -> str | None:
    return ev._try(repo, "show", f"{commit}:{path}")


def unhashed(repo: Path, commit: str, at: str) -> list[dict]:
    """READ_NOT_HASHED, file by file: whether its bytes differ between the two commits,
    and for the Makefile whether the two recipes and their variables do."""
    out = []
    for path, reaches, what in READ_NOT_HASHED:
        then, now = _show(repo, commit, path), _show(repo, at, path)
        row = {"path": path, "reaches": reaches, "what": what, "moved": then != now}
        row["in_the_record_commit"], row["in_the_ref"] = then is not None, now is not None
        row["matters"] = row["moved"] and reaches == "run"
        if path == "Makefile" and then is not None and now is not None:
            row["targets_moved"] = targets_of(then) != targets_of(now)
            row["matters"] = row["targets_moved"]
        out.append(row)
    return out


def record_at(repo: Path, path: str, body: dict, read: dict, at: str) -> dict:
    rel = read["relation"]
    out = {
        "record": path,
        "commit": read["commit"],
        "word": rel["class"],
        "holds": rel["holds"],
        "passed": read["passed"],
        "counts": read["counts"],
        "run_at_this_holder": bool(read["counts"] and rel["class"] in RAN_HERE),
        "docker_server_then": body.get("docker_server"),
        "built_image_then": (body.get("images") or {}).get("kernel"),
        "params_then": body.get("params"),
    }
    commit = rel.get("commit")
    if not commit:
        return out
    out["commits_since"] = int(ev._git(repo, "rev-list", "--count", f"{commit}..{at}").strip())
    out["paths_moved_since"] = len(ev.changed(repo, commit, at))
    out["hashed_moved"] = rel.get("inputs_moved")
    out["read_not_hashed"] = unhashed(repo, commit, at)
    out["unhashed_equal"] = not any(r["matters"] for r in out["read_not_hashed"])
    asked = smoke_params(_show(repo, at, "Makefile") or "")
    ran = body.get("params") or {}
    out["target_params_at_ref"] = asked
    out["target_asks_same"] = bool(asked) and all(
        k in ran and float(ran[k]) == v for k, v in asked.items()
    )
    here = pinned(_show(repo, at, "rig/compose.yaml") or "")
    others = sorted(
        {i for i in (body.get("images") or {}).values() if i != out["built_image_then"]}
    )
    out["pinned_images_then"] = others
    out["images_pinned_same"] = bool(others) and all(i in here for i in others)
    return out


def status(repo: Path = ROOT, ref: str = "HEAD") -> dict:
    at = ev.rh.head_of(repo, ref)
    whole = ev.status(repo, ref)
    bodies = ev.records_at(repo, ref, "rig-smoke")
    rows = [
        record_at(repo, path, bodies[path], read, at)
        for path, read in whole["kinds"]["rig-smoke"]["records"].items()
    ]
    counting = [r for r in rows if r["counts"]]
    # The record a reader should look at: one of this release if there is one, else the
    # one fewest commits back.
    best = min(
        counting,
        key=lambda r: (not r["run_at_this_holder"], r.get("commits_since", 0), r["record"]),
        default=None,
    )
    claims = {
        "record-holds": bool(counting),
        "run-at-this-holder": any(r["run_at_this_holder"] for r in counting),
        "unhashed-equal": bool(best and best.get("unhashed_equal")),
        "target-asks-same": bool(best and best.get("target_asks_same")),
        "images-pinned-same": bool(best and best.get("images_pinned_same")),
    }
    return {
        "schema": SCHEMA,
        "decision": DECISION,
        "ref": at,
        "is_holder": whole["is_holder"],
        "releases": whole["releases"],
        "records": rows,
        "read": best["record"] if best else None,
        "claims": claims,
        "image_history": image_history(bodies),
        "not_said": list(NOT_SAID),
    }


def status_lines(report: dict) -> list[str]:
    lines = [f"rig: at {report['ref'][:12]} ({DECISION}); nothing was run to say this"]
    for r in report["records"]:
        mark = "counts" if r["counts"] else "does not count"
        lines.append(
            f"rig:   {r['record']}: of {str(r['commit'])[:12]}, {r['word']}, {mark}"
            + (f", {r['commits_since']} commits back" if "commits_since" in r else "")
        )
    best = next((r for r in report["records"] if r["record"] == report["read"]), None)
    if best is None:
        lines.append("rig: no rig-smoke record holds at this commit and passed")
    else:
        lines.append(
            f"rig: read here: {best['record']}. "
            + (
                "It is of this release."
                if best["run_at_this_holder"]
                else "It is not of this release: no run of the rig was made at this holder."
            )
        )
        lines.append(
            f"rig:   {best['paths_moved_since']} paths differ from its commit; of the "
            f"{len(HASHED)} its manifest hashes, {len(best['hashed_moved'] or [])} moved"
        )
        for row in best["read_not_hashed"]:
            if not row["moved"]:
                say = "the same bytes"
            elif "targets_moved" in row:
                say = "moved; the two recipes and their variables " + (
                    "moved" if row["targets_moved"] else "are the same"
                )
            else:
                say = "moved"
            where = "reaches the run" if row["reaches"] == "run" else "the record only"
            lines.append(f"rig:   read, not hashed: {row['path']} ({where}): {say}")
        lines.append(
            f"rig:   the target's parameters here {best['target_params_at_ref']}: "
            + ("the ones it ran with" if best["target_asks_same"] else "NOT the ones it ran with")
        )
        lines.append(
            f"rig:   it ran docker server {best['docker_server_then']}, built image "
            f"{str(best['built_image_then'])[7:19]}, and {len(best['pinned_images_then'])} "
            "pinned images, "
            + ("each" if best["images_pinned_same"] else "NOT each")
            + " pinned by that digest here"
        )
    for g in report["image_history"]:
        lines.append(
            f"rig: {len(g['records'])} records of source {str(g['source_sha256'])[:12]} and "
            f"the same files of rig/: {len(g['built_image_ids'])} built image id"
            + ("" if len(g["built_image_ids"]) == 1 else "s")
        )
    for name in CLAIMS:
        lines.append(f"rig: {name}: {'yes' if report['claims'][name] else 'no'}")
    lines += [f"rig: not said: {x}" for x in report["not_said"]]
    return lines


# What docker answers without starting anything ------------------------------------------


def _docker(*args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return r.returncode, r.stdout.strip()


# Every docker command `preflight` may give. Each reads; none builds, pulls, creates,
# starts or removes. tests/test_rig_inputs_equal.py holds the calls to this list.
READ_ONLY = (("version",), ("image", "inspect"), ("ps",))


def preflight(
    repo: Path = ROOT,
    ref: str = "HEAD",
    docker: Callable[..., tuple[int, str]] = _docker,
) -> dict:
    report = status(repo, ref)
    best = next((r for r in report["records"] if r["record"] == report["read"]), None)
    code, version = docker("version", "--format", "{{.Server.Version}}")
    seen: dict = {"reachable": code == 0 and bool(version), "server": version or None}
    compose = _show(repo, report["ref"], "rig/compose.yaml") or ""
    docker_file = _show(repo, report["ref"], "rig/Dockerfile") or ""
    base = re.search(r"^FROM\s+(\S+)@(sha256:[0-9a-f]{64})", docker_file, re.M)
    needed = pinned(compose)
    if seen["reachable"]:
        here = {}
        for digest, name in sorted(needed.items()):
            c, out = docker("image", "inspect", "--format", "{{.Id}}", f"{name}@{digest}")
            here[digest] = c == 0 and bool(out)
        seen["pinned_images_here"] = here
        if base:
            c, out = docker("image", "inspect", "--format", "{{.Id}}", "@".join(base.groups()))
            # After a build the base may be held as layers of the built image alone.
            seen["base_image_here"] = c == 0 and bool(out)
        c, out = docker("image", "inspect", "--format", "{{.Id}}", BUILT_TAG)
        seen["built_tag_here"] = out if c == 0 and out else None
        c, out = docker(
            "ps", "-q", "--filter", f"label=com.docker.compose.project={COMPOSE_PROJECT}"
        )
        seen["rig_containers_up"] = len(out.split()) if c == 0 else None
    then = best or {}
    return {
        "about": "Written by scripts/rig_inputs_equal.py preflight. NOT a record of a run "
        "of the rig: no container was started, no image built and nothing pulled. What "
        "git says of the rig records at one commit, and what docker on one machine "
        "answered to questions that read. Not an artifact.",
        "ran_the_rig": False,
        "docker_commands_given": [" ".join(c) for c in READ_ONLY],
        "observed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": report,
        "docker": seen,
        "compared_with_the_record_read": {
            "record": then.get("record"),
            "server_is_the_records": seen.get("server") is not None
            and seen.get("server") == then.get("docker_server_then"),
            "image_tagged_here_is_the_one_it_ran": seen.get("built_tag_here") is not None
            and seen.get("built_tag_here") == then.get("built_image_then"),
        },
        "ready_to_run": bool(
            seen["reachable"]
            and all(seen.get("pinned_images_here", {}).values())
            and seen.get("rig_containers_up") == 0
        ),
        "the_run": "make release-evidence-run KIND=rig-smoke, at a commit with no change "
        "in the working copy; then make release-evidence-collect",
        "what_ready_means": "docker answers, the pinned images are on the machine so no "
        "pull is needed for them, and no container of the compose project is up. It does "
        "not mean the run would pass, and the image tagged here is built again by a run.",
    }


def preflight_lines(body: dict) -> list[str]:
    d, cmp = body["docker"], body["compared_with_the_record_read"]
    lines = status_lines(body["status"])
    lines.append("rig: preflight: no container started, no image built, nothing pulled")
    if not d["reachable"]:
        return [*lines, "rig: preflight: docker does not answer on this machine"]
    here = d["pinned_images_here"]
    lines += [
        f"rig: preflight: docker server {d['server']}"
        + (" (the record's)" if cmp["server_is_the_records"] else " (not the record's)"),
        f"rig: preflight: {sum(here.values())} of {len(here)} pinned images are on this machine",
        f"rig: preflight: {BUILT_TAG} here is {str(d['built_tag_here'])[7:19]}"
        + (
            ", the image the record ran"
            if cmp["image_tagged_here_is_the_one_it_ran"]
            else ", not the image the record ran"
        ),
        "rig: preflight: the base image of rig/Dockerfile "
        + (
            "is on this machine by its digest"
            if d.get("base_image_here")
            else "is not on this machine by its digest: the build takes it from its "
            "cache if the layers are there, and pulls it if not"
        ),
        f"rig: preflight: {d['rig_containers_up']} containers of the rig are up",
        f"rig: preflight: ready to run: {'yes' if body['ready_to_run'] else 'no'}. "
        + body["what_ready_means"],
        f"rig: preflight: the run: {body['the_run']}",
    ]
    return lines


# The page -------------------------------------------------------------------------------

PREFLIGHTS = "rig_preflight_*.json"


def working_records(root: Path) -> dict[str, dict]:
    folder = root / FIXTURES
    return {p.name: json.loads(p.read_text()) for p in sorted(folder.glob("rig_smoke*.json"))}


def doc_text(root: Path = ROOT) -> str:
    out = [
        "# What a rig record that is `inputs-equal` says, and what it does not",
        "",
        "Written by `scripts/rig_inputs_equal.py doc`; `--check` fails if this file is not "
        f"what the script writes. {DECISION}. Post hoc, AI-written, not read by the owner. "
        "No run of the rig was made to write it.",
        "",
        "`make release-evidence-status` gives a rig-smoke record one word at a commit. "
        "`inputs-equal` is the word when files moved since the record's commit and none of "
        "the files the run's manifest hashes did. It is weaker than `exact`, `same-content` "
        "and `evidence-only`, which are the words of a run made at this release. "
        "`make rig-inputs-equal` prints, for the commit it is asked of, each line of this "
        "page with the answer; `make rig-preflight` adds what docker on the machine says "
        "without starting anything.",
        "",
        "## What the word compares",
        "",
        "| Path | Goes to | What it is |",
        "|---|---|---|",
    ]
    out += [f"| `{p}` | {where} | {what} |" for p, where, what in HASHED]
    out += [
        "",
        "## What a run reads in the tree and the word does not compare",
        "",
        "`make rig-inputs-equal` says of each whether it moved since the record's commit. "
        "`reaches` is `run` if a change could change what runs and `record` if it could "
        "change only what is written afterwards.",
        "",
        "| Path | Reaches | What it is |",
        "|---|---|---|",
    ]
    out += [f"| `{p}` | {reaches} | {what} |" for p, reaches, what in READ_NOT_HASHED]
    out += ["", "Read by nothing a run starts: " + ", ".join(f"{p}" for p in NOT_READ) + "."]
    out += ["", "## What is not in the tree at all", ""]
    out += [f"- {x}" for x in OUTSIDE_THE_TREE]
    out += [
        "",
        "## The records on file: the same inputs, the same image?",
        "",
        "Each row is the records in `tests/fixtures/repro` (`rig_smoke*.json`) that have "
        "the same hash of `src` and the same hashes of the files of `rig/`, with the ids "
        "of the image built from the tree that they ran. One id in a row of several "
        "records is that many builds of the same inputs that gave the same image, on the "
        "docker server versions named. It is what was seen, not a proof that the next "
        "build gives it; a failed run is not among these files.",
        "",
        "| Records | Source hash | Built image ids | Docker servers |",
        "|---|---|---|---|",
    ]
    for g in image_history(working_records(root)):
        ids = ", ".join(f"`{i[7:19]}`" for i in g["built_image_ids"])
        out.append(
            f"| {len(g['records'])}: {', '.join(f'`{r}`' for r in g['records'])} | "
            f"`{str(g['source_sha256'])[:12]}` | {len(g['built_image_ids'])}: {ids} | "
            f"{', '.join(g['docker_servers']) or 'not recorded'} |"
        )
    pre = sorted((root / FIXTURES).glob(PREFLIGHTS))
    out += ["", "## Preflights on file", ""]
    if not pre:
        out.append("None.")
    for path in pre:
        b = json.loads(path.read_text())
        d, cmp, s = b["docker"], b["compared_with_the_record_read"], b["status"]
        claims = ", ".join(f"{k} {'yes' if v else 'no'}" for k, v in s["claims"].items())
        out += [
            f"`{FIXTURES}/{path.name}`, of `{s['ref'][:7]}`, {b['observed_utc']}. "
            f"Ran the rig: {'yes' if b['ran_the_rig'] else 'no'}. Record read: "
            f"`{cmp['record']}`. Claims: {claims}. Docker server {d.get('server')}"
            f"{' (the record)' if cmp['server_is_the_records'] else ''}; "
            f"{sum(d.get('pinned_images_here', {}).values())} of "
            f"{len(d.get('pinned_images_here', {}))} pinned images on the machine; the image "
            f"tagged `{BUILT_TAG}` there "
            f"{'is' if cmp['image_tagged_here_is_the_one_it_ran'] else 'is not'} the one the "
            f"record ran; the base image of `rig/Dockerfile` "
            f"{'is' if d.get('base_image_here') else 'is not'} there by its digest (a build "
            f"then takes it from its cache or pulls it); "
            f"{d.get('rig_containers_up')} rig containers up; ready to run: "
            f"{'yes' if b['ready_to_run'] else 'no'}. {b['what_ready_means']}",
            "",
        ]
    out += ["## What none of this says", ""]
    out += [f"- {x}" for x in NOT_SAID]
    out += [
        "",
        "## The run that would replace the word",
        "",
        "`make release-evidence-run KIND=rig-smoke` at a holder (docker, about a minute), "
        "then `make release-evidence-collect`, the registration and "
        "`make release-evidence-commit`. Its record is then `evidence-only` at the second "
        "holder, and `run-at-this-holder` is yes. "
        "`make release-evidence-collect RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke` "
        "exits 1 until that run has ended, for an owner who wants one at every release.",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="what", required=True)
    s = sub.add_parser("status")
    s.add_argument("--ref", default="HEAD")
    s.add_argument("--json", action="store_true")
    s.add_argument("--require", default="record-holds", metavar="CLAIM[,CLAIM]")
    p = sub.add_parser("preflight")
    p.add_argument("--ref", default="HEAD")
    p.add_argument("--out", type=Path)
    d = sub.add_parser("doc")
    d.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.what == "status":
            wanted = [c for c in args.require.split(",") if c]
            unknown = [c for c in wanted if c not in CLAIMS]
            if unknown:
                raise RigError(f"--require: {', '.join(unknown)} is not one of {', '.join(CLAIMS)}")
            report = status(ROOT, args.ref)
            print(json.dumps(report, indent=1) if args.json else "\n".join(status_lines(report)))
            return 0 if all(report["claims"][c] for c in wanted) else 1
        if args.what == "preflight":
            body = preflight(ROOT, args.ref)
            print("\n".join(preflight_lines(body)))
            if args.out:
                if not args.out.name.startswith("rig_preflight_"):
                    raise RigError("a preflight is written as rig_preflight_*.json: it is no run")
                args.out.write_text(json.dumps(body, indent=1) + "\n")
                print(f"wrote {args.out}")
            return 0 if body["ready_to_run"] else 1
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
    except (RigError, ev.EvidenceError, ev.rh.HolderError) as e:
        print(f"rig: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
