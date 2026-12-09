#!/usr/bin/env python3
"""Hosted workflow-run records and their prose-citation check (D178).

`--fetch` writes records, `--report` their page, `--check` holds both offline and
`--live` rereads the host. Times are of uncontrolled machines and are not effort;
retention expiry cannot be rewritten away."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evidence_growth_policy as egp  # noqa: E402
from endpoint_boundary import loads_without_duplicate_keys  # noqa: E402

FOLDER = ROOT / "tests" / "fixtures" / "ci"
RECORDS = FOLDER / "runs"
LEGACY = FOLDER / "shares_runs.json"
OBSERVATIONS = ROOT / "artifacts" / "release" / "observations"
PAGE = ROOT / "docs" / "CI-RUNS.md"
LOG = ROOT / "docs" / "DECISIONS.md"
REPOSITORY = "caiotheodoro/lacuna"
API = "https://api.github.com"
SCHEMA = "lacuna-ci-run/1"
RECORD_KEYS = {
    "schema",
    "what",
    "read_at",
    "repository",
    "workflow",
    "run",
    "jobs",
    "shares",
    "totals",
}
# The first entry of the decision log held to the third rule. Earlier entries are as
# written; those of them that cite a run are held to the first two rules like any line.
FIRST_HELD = 178
PROSE = ("README.md", "AGENTS.md", "llms.txt", "docs", "paper")
PROSE_SUFFIXES = {".md", ".tex", ".txt"}

WHAT = (
    "One run of a workflow of this repository on GitHub's machines, read once by "
    "scripts/ci_runs.py --fetch from GitHub's API (the run, its jobs and their steps), "
    "from each job's log (the lines under `lines`, the image and the interpreter) and from "
    "the report each share uploaded (scripts/pytest_shard.py: per test outcome, wall and "
    "processor seconds), reduced under `shares` to counts, sums and the names of what was "
    "skipped or failed. GitHub keeps the uploaded reports 14 days and the logs for its own "
    "retention; after that this file cannot be checked against them (--live says which it "
    "is). Times are of one run on machines shared with nothing this repository controls, "
    "and are not effort. A job's wall_s runs from its start to its end and includes "
    "checkout and install; wall_s_in_tests is the sum over the share's tests; "
    "pytest_wall_s is what pytest's last line says."
)

_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z ")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_PYTEST = re.compile(
    r"^(?:=+ )?((?:\d+ [a-z]+, )*\d+ [a-z]+ in ([\d.]+)s(?: \([\d:]+\))?)(?: =+)?$"
)
_COUNT = re.compile(r"(\d+) ([a-z]+)")
_GATE = re.compile(
    r"^dataset mutation tests, run in shares: (\d+) passed, (\d+) skipped, all (\d+) "
    r"collected, in (\d+) shares, (\d+) s$"
)
_CLOSING = re.compile(
    r"^TEST SHARES: PASS \((\d+) passed, (\d+) skipped, all (\d+) collected, each run once, "
    r"in (\d+) shares(?:; commit (?:[0-9a-f]{12}|unbound)"
    r"(?: (?:strict-endpoint-clean|strict-clean|legacy))?)?"
    r"(?:; skip causes: (?:none|package \d+, other \d+, unknown \d+))?\)$"
)
_FAIL_CLOSING = re.compile(r"^TEST SHARES: FAIL \(([1-9][0-9]*) found\)$")
_SHARE_JOB = re.compile(r"^tests \(share (\d+)\)$")
_VALIDATE_WORKFLOW = ".github/workflows/validate.yml"


# reading the host


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(url: str, token: str, accept: str = "application/vnd.github+json") -> bytes:
    """The body at `url`. A redirect (an archive, a log) is followed without the token,
    which is for GitHub's API and no other host."""
    head = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "lacuna-ci-runs"}
    if token:
        head["Authorization"] = f"Bearer {token}"
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=head), timeout=120) as resp:
            return resp.read()
    except urllib.error.HTTPError as err:
        where = err.headers.get("Location") if err.code in (301, 302, 303, 307, 308) else None
        if not where:
            raise
    plain = urllib.request.Request(where, headers={"User-Agent": "lacuna-ci-runs"})
    with urllib.request.urlopen(plain, timeout=300) as resp:
        return resp.read()


def _json(url: str, token: str) -> dict:
    return json.loads(_get(url, token))


def _seconds(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return int((datetime.strptime(end, fmt) - datetime.strptime(start, fmt)).total_seconds())


def log_lines(text: str) -> list[str]:
    """A job's log without GitHub's time stamps and colour codes."""
    out = []
    for raw in text.splitlines():
        out.append(_ANSI.sub("", _STAMP.sub("", raw.lstrip("\ufeff"))).rstrip())
    return out


def read_log(text: str) -> dict:
    """What a job's log says of the machine and of the tests it ran. Each line is kept as
    printed; where a line appears more than once the last is kept."""
    found: dict = {}
    lines = log_lines(text)
    for i, line in enumerate(lines):
        if line.endswith("##[group]Runner Image"):
            for after in lines[i + 1 : i + 6]:
                if after.startswith("Image: "):
                    found["image"] = after.removeprefix("Image: ")
                elif after.startswith("Version: "):
                    found["image_version"] = after.removeprefix("Version: ")
        elif line.startswith("Using CPython "):
            found["python"] = line.removeprefix("Using CPython ").split()[0]
        elif _PYTEST.match(line):
            found.setdefault("lines", {})["pytest"] = _PYTEST.match(line).group(1)
        elif _GATE.match(line):
            found.setdefault("lines", {})["mutation_gate"] = line
        elif line.startswith("TEST SHARES: "):
            found.setdefault("lines", {})["test_shares"] = line
    return found


def artifact_report_match(artifact_name: str, member: str, index: int) -> bool:
    """Whether host artifact name, inner report name and report shard agree."""
    return member == f"share-{index}.json" and artifact_name == f"test-share-{index}"


def reduce_report(raw: bytes) -> dict:
    """A share's report (scripts/pytest_shard.py) as counts, sums and names."""
    body = loads_without_duplicate_keys(raw)
    results = body.get("results") or {}
    by_outcome: dict[str, list[str]] = {}
    for nodeid, row in results.items():
        by_outcome.setdefault(row.get("outcome") or "not run", []).append(nodeid)
    share = {
        "index": body["shard"]["index"],
        "of": body["shard"]["count"],
        "by": body.get("by"),
        "finished": bool(body.get("finished")),
        "exit": body.get("exitstatus"),
        "collected": len(body.get("collected") or []),
        "collected_sha256": hashlib.sha256(
            "\n".join(body.get("collected") or []).encode()
        ).hexdigest(),
        "tests": len(results),
        "passed": len(by_outcome.get("passed", [])),
        "skipped": sorted(by_outcome.get("skipped", [])),
        "failed": sorted(by_outcome.get("failed", [])),
        "not_run": sorted(by_outcome.get("not run", [])),
        "wall_s_in_tests": round(sum(float(r.get("wall_s") or 0) for r in results.values()), 1),
        "cpu_s_in_tests": round(sum(float(r.get("cpu_s") or 0) for r in results.values()), 1),
        "report_bytes": len(raw),
        "report_sha256": hashlib.sha256(raw).hexdigest(),
    }
    for nodeid, row in results.items():
        if nodeid.endswith("::test_every_dataset_mutation_test_runs_once_and_passes_in_shares"):
            share["mutation_gate"] = {
                "outcome": row.get("outcome"),
                "wall_s": row.get("wall_s"),
                "cpu_s": row.get("cpu_s"),
            }
    return share


def totals(record: dict) -> dict:
    """Sums and ranges written into a record and recomputed by its check."""
    jobs, shares = record["jobs"], record["shares"]
    share_jobs = [j["wall_s"] for j in jobs if _SHARE_JOB.match(j["name"]) and j["wall_s"]]
    pytest_s = [j["pytest_wall_s"] for j in jobs if j.get("pytest_wall_s") is not None]
    starts = [j["started"] for j in jobs if j.get("started")]
    ends = [j["completed"] for j in jobs if j.get("completed")]
    out: dict = {
        "wall_s_first_job_start_to_last_job_end": (
            _seconds(min(starts), max(ends)) if starts and ends else None
        ),
        "share_job_wall_s_min": min(share_jobs) if share_jobs else None,
        "share_job_wall_s_max": max(share_jobs) if share_jobs else None,
        "share_job_wall_s_sum": sum(share_jobs) if share_jobs else None,
        "pytest_wall_s_min": min(pytest_s) if pytest_s else None,
        "pytest_wall_s_max": max(pytest_s) if pytest_s else None,
    }
    if shares:
        out |= {
            "shares": len(shares),
            "collected": shares[0]["collected"],
            "tests": sum(s["tests"] for s in shares),
            "passed": sum(s["passed"] for s in shares),
            "skipped": sum(len(s["skipped"]) for s in shares),
            "failed": sum(len(s["failed"]) for s in shares),
            "wall_s_in_tests_all_shares": round(sum(s["wall_s_in_tests"] for s in shares), 1),
            "cpu_s_in_tests_all_shares": round(sum(s["cpu_s_in_tests"] for s in shares), 1),
            "wall_s_in_tests_min": min(s["wall_s_in_tests"] for s in shares),
            "wall_s_in_tests_max": max(s["wall_s_in_tests"] for s in shares),
        }
    return out


def fetch(
    run_id: int, token: str, repository: str = REPOSITORY, read_at: str | None = None
) -> dict:
    base = f"{API}/repos/{repository}/actions"
    run = _json(f"{base}/runs/{run_id}", token)
    if run.get("status") != "completed":
        raise SystemExit(f"ci-runs: run {run_id} is {run.get('status')}, not completed")
    jobs_body = _json(f"{base}/runs/{run_id}/jobs?per_page=100&filter=latest", token)
    arts = _json(f"{base}/runs/{run_id}/artifacts?per_page=100", token).get("artifacts") or []
    jobs = []
    for job in sorted(jobs_body.get("jobs") or [], key=lambda j: j["name"]):
        row = {
            "name": job["name"],
            "conclusion": job.get("conclusion"),
            "started": job.get("started_at"),
            "completed": job.get("completed_at"),
            "wall_s": _seconds(job.get("started_at"), job.get("completed_at")),
            "steps": [
                {
                    "name": s["name"],
                    "conclusion": s.get("conclusion"),
                    "wall_s": _seconds(s.get("started_at"), s.get("completed_at")),
                }
                for s in job.get("steps") or []
            ],
        }
        try:
            log = _get(f"{base}/jobs/{job['id']}/logs", token).decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            row["log"] = f"not read: HTTP {err.code}"
        else:
            row["log"] = "read"
            row |= read_log(log)
            line = (row.get("lines") or {}).get("pytest")
            if line:
                row["pytest_wall_s"] = float(_PYTEST.match(line).group(2))
        jobs.append(row)
    shares = []
    for art in sorted(arts, key=lambda a: a["name"]):
        if not re.fullmatch(r"test-share-\d+", art["name"]):
            continue
        about = {
            "name": art["name"],
            "id": art["id"],
            "digest": art.get("digest"),
            "bytes": art.get("size_in_bytes"),
            "created": art.get("created_at"),
            "expires": art.get("expires_at"),
        }
        if art.get("expired"):
            shares.append(
                {
                    "index": int(art["name"].rsplit("-", 1)[1]),
                    "artifact": about,
                    "report": "expired on the host, not read",
                }
            )
            continue
        blob = _get(art["archive_download_url"], token)
        got = "sha256:" + hashlib.sha256(blob).hexdigest()
        if about["digest"] and got != about["digest"]:
            raise SystemExit(
                f"ci-runs: {art['name']}: the archive is {got}, GitHub says {about['digest']}"
            )
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            names = [n for n in archive.namelist() if re.fullmatch(r"share-\d+\.json", n)]
            if len(names) != 1:
                raise SystemExit(f"ci-runs: {art['name']}: holds {archive.namelist()}")
            share = reduce_report(archive.read(names[0]))
        if not artifact_report_match(art["name"], names[0], share["index"]):
            raise SystemExit(f"ci-runs: {art['name']}: artifact/report share composition mismatch")
        share["artifact"] = about
        shares.append(share)
    shares.sort(key=lambda s: s["index"])
    record = {
        "schema": SCHEMA,
        "what": WHAT,
        "read_at": read_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repository": repository,
        "workflow": run.get("path"),
        "run": {
            "id": run["id"],
            "attempt": run.get("run_attempt"),
            "event": run.get("event"),
            "branch": run.get("head_branch"),
            "commit": run.get("head_sha"),
            "started": run.get("run_started_at"),
            "conclusion": run.get("conclusion"),
        },
        "jobs": jobs,
        "shares": shares,
    }
    record["totals"] = totals(record)
    return record


def dump(record: dict) -> str:
    """The plain representation post-holder evidence already pins."""
    return json.dumps(record, indent=1, ensure_ascii=False) + "\n"


def dump_compressed(record: dict) -> str:
    """The CI-run writer's lossless ordered compressed representation."""
    return egp.dumps_compressed_ordered(record)


def load_record_text(text: str, where: str) -> dict:
    """Plain JSON, or compressed only when its own top-level schema says so."""
    try:
        head = json.loads(text)
    except ValueError:
        head = None
    if egp.is_compressed_envelope_object(head):
        return egp.load_compressed_json(text, where)
    return json.loads(text)


# the records


def load_records(folder: Path = RECORDS) -> dict[int, dict]:
    out = {}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        out[int(path.stem) if path.stem.isdigit() else -1] = load_record_text(
            path.read_text(), str(path)
        )
    return out


def load_legacy(path: Path = LEGACY) -> dict[int, dict]:
    """The runs of `shares_runs.json`, the record D170 made by hand before this script."""
    if not path.is_file():
        return {}
    body = load_record_text(path.read_text(), str(path))
    return {int(r["run_id"]): r for r in body.get("runs") or []}


def load_observations(folder: Path = OBSERVATIONS) -> dict[int, dict]:
    """Post-send records (D201); scripts/post_holder_record.py checks them."""
    out = {}
    for path in sorted(folder.glob("*/*.json")) if folder.is_dir() else []:
        try:
            seen = json.loads(path.read_text()).get("observed")
        except (ValueError, AttributeError):
            continue
        if path.stem.isdigit() and isinstance(seen, dict):
            out[int(path.stem)] = seen
    return out


def record_problems(run_id: int, record: dict) -> list[str]:
    """Why a record does not agree with itself (empty if it does)."""
    p: list[str] = []

    def bad(why: str) -> None:
        p.append(f"run {run_id}: {why}")

    if record.get("schema") != SCHEMA:
        return [f"run {run_id}: schema {record.get('schema')!r}, not {SCHEMA!r}"]
    if set(record) != RECORD_KEYS:
        bad(
            "record keys are not exactly the schema's: "
            f"missing {sorted(RECORD_KEYS - set(record))}, "
            f"extra {sorted(set(record) - RECORD_KEYS)}"
        )
    if record.get("repository") != REPOSITORY:
        bad(f"repository {record.get('repository')!r}, not {REPOSITORY!r}")
    if not isinstance(record.get("workflow"), str) or not record["workflow"].startswith(
        ".github/workflows/"
    ):
        bad(f"workflow {record.get('workflow')!r} is not a workflow path of the repository")
    run, jobs, shares = record.get("run") or {}, record.get("jobs") or [], record.get("shares")
    shares = shares or []
    if run.get("id") != run_id:
        bad(f"the file is named for {run_id} and holds run {run.get('id')}")
    if not re.fullmatch(r"[0-9a-f]{40}", str(run.get("commit"))):
        bad(f"commit {run.get('commit')!r} is not a full hash")
    if record.get("what") != WHAT:
        bad("`what` is not the script's sentence")
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str(record.get("read_at"))):
        bad(f"read_at {record.get('read_at')!r}")
    if not jobs:
        bad("no job")
    if record.get("totals") != totals({"jobs": jobs, "shares": shares}):
        bad("`totals` is not what the jobs and shares give")
    for job in jobs:
        if job.get("wall_s") != _seconds(job.get("started"), job.get("completed")):
            bad(f"{job.get('name')}: wall_s is not its end less its start")
        line = (job.get("lines") or {}).get("pytest")
        if line and job.get("pytest_wall_s") != float(_PYTEST.match(line).group(2)):
            bad(f"{job.get('name')}: pytest_wall_s is not its line's")
    concl = run.get("conclusion")
    failed_jobs = [j["name"] for j in jobs if j.get("conclusion") != "success"]
    if concl == "success" and failed_jobs:
        bad(f"called a success with {failed_jobs} not a success")
    if concl != "success" and jobs and not failed_jobs:
        bad(f"called {concl!r} with every job a success")
    by_index = {}
    for job in jobs:
        m = _SHARE_JOB.match(job.get("name") or "")
        if m:
            by_index[int(m.group(1))] = job
    read = [s for s in shares if "tests" in s]
    for share in read:
        i = share["index"]
        if (
            share["passed"] + len(share["skipped"]) + len(share["failed"]) + len(share["not_run"])
            != share["tests"]
        ):
            bad(f"share {i}: its outcomes do not add up to its tests")
        if (
            share["collected"] != read[0]["collected"]
            or share["collected_sha256"] != read[0]["collected_sha256"]
        ):
            bad(f"share {i}: not the collection share {read[0]['index']} saw")
        if share["of"] != len(shares):
            bad(f"share {i}: one of {share['of']}, and the record holds {len(shares)}")
        job = by_index.get(i)
        if job is None:
            bad(f"share {i}: no job `tests (share {i})`")
            continue
        green = share["exit"] == 0 and share["finished"] and not share["failed"]
        if green != (job.get("conclusion") == "success"):
            bad(
                f"share {i}: exit {share['exit']}, {len(share['failed'])} failed, and its job "
                f"is {job.get('conclusion')!r}"
            )
        line = (job.get("lines") or {}).get("pytest")
        if line:
            said = {word: int(n) for n, word in _COUNT.findall(line.split(" in ")[0])}
            mine = {
                "passed": share["passed"],
                "skipped": len(share["skipped"]),
                "failed": len(share["failed"]),
                "deselected": share["collected"] - share["tests"],
            }
            for word in ("passed", "skipped", "failed", "deselected"):
                if said.get(word, 0) != mine[word]:
                    bad(
                        f"share {i}: pytest's line says {said.get(word, 0)} {word}, the "
                        f"report {mine[word]}"
                    )
        elif job.get("log") == "read":
            bad(f"share {i}: its log was read and holds no last line of pytest")
        gate_line = (job.get("lines") or {}).get("mutation_gate")
        if ("mutation_gate" in share) != bool(gate_line) and job.get("log") == "read":
            bad(f"share {i}: the mutation gate is in one of its report and its log, not both")
        # D340: the host's timestamps bind the report to the job window; still endpoint
        # evidence, transient edit-and-revert not excluded.
        pw = job.get("pytest_wall_s")
        if pw is not None and job.get("wall_s") is not None and pw > job["wall_s"] + 2:
            bad(f"share {i}: pytest's seconds are outside its job's window")
        if pw is not None and share["wall_s_in_tests"] > pw + 1:
            bad(f"share {i}: the tests' seconds are outside pytest's")
        artifact = share.get("artifact") or {}
        want = f"test-share-{i}"
        if artifact.get("name") != want:
            bad(f"share {i}: artifact is not {want}")
        shape = {
            "digest": re.fullmatch(r"sha256:[0-9a-f]{64}", str(artifact.get("digest"))),
            "bytes": type(artifact.get("bytes")) is int and artifact["bytes"] > 0,
            "id": type(artifact.get("id")) is int,
        }
        for key, ok in shape.items():
            if not ok:
                bad(f"share {i}: bad artifact {key}")
        created = artifact.get("created")
        if created and (
            (_seconds(job.get("started"), created) or 0) < 0
            or (_seconds(created, job.get("completed")) or 0) < -120
        ):
            bad(f"share {i}: its artifact was not created inside its job's window")
    ids = [(s.get("artifact") or {}).get("id") for s in read]
    if len(ids) != len(set(ids)):
        bad("two shares cite the same artifact id")
    if read and len(read) == len(shares):
        if sorted(s["index"] for s in shares) != list(range(len(shares))):
            bad("the shares are not 0 to K-1, each once")
        if sum(s["tests"] for s in shares) != shares[0]["collected"]:
            bad("the shares' tests are not as many as the collection")
    validate_jobs = [j for j in jobs if j.get("name") == "validate"]
    line = None
    if record.get("workflow") == _VALIDATE_WORKFLOW:
        if len(validate_jobs) != 1:
            bad(f"a validate-workflow record has {len(validate_jobs)} validate jobs")
        else:
            # A validate job that failed before its share check (lint, the byte cap) has no
            # closing line, and a record of that red is still a record: only a job called a
            # success over shares must show the line it passed on.
            job = validate_jobs[0]
            passed_over_shares = job.get("conclusion") == "success" and bool(shares)
            if job.get("log") == "read":
                line = (job.get("lines") or {}).get("test_shares")
                if line is None:
                    if passed_over_shares:
                        bad("the validate job's log was read and holds no closing test-shares line")
                elif not (_CLOSING.match(line) or _FAIL_CLOSING.match(line)):
                    bad("the closing test-shares line is neither the pass nor the fail form")
            elif passed_over_shares:
                bad("the validate job's log was not read, so its closing line cannot be checked")
    elif validate_jobs:
        line = (validate_jobs[0].get("lines") or {}).get("test_shares")
    if line and _CLOSING.match(line):
        said = tuple(int(n) for n in _CLOSING.match(line).groups())
        t = record.get("totals") or {}
        mine = (t.get("passed"), t.get("skipped"), t.get("collected"), t.get("shares"))
        if said != mine:
            bad(f"the closing check's line says {said}, the reports {mine}")
        if any(s.get("failed") for s in read):
            bad("the closing check passed and a share has a failed test")
    if concl == "success":
        if any(s.get("failed") or s.get("exit") != 0 for s in read):
            bad("called a success with a share that failed")
        if read and not (line and _CLOSING.match(line)):
            bad("called a success and the closing check's line is not a pass")
    return p


def legacy_problems(run_id: int, old: dict, new: dict) -> list[str]:
    """Where the older file and this script's record of the same run differ in what both
    hold. The older file was made by a script that is not in the tree; this is its check."""
    t = new["totals"]
    pairs = [
        ("commit", old.get("commit"), new["run"]["commit"]),
        ("branch", old.get("branch"), new["run"]["branch"]),
        ("started", old.get("started"), new["run"]["started"]),
        ("conclusion", old.get("conclusion"), new["run"]["conclusion"]),
        ("collected", old.get("collected"), t.get("collected")),
        (
            "wall_s_first_job_start_to_last_job_end",
            old.get("wall_s_first_job_start_to_last_job_end"),
            t["wall_s_first_job_start_to_last_job_end"],
        ),
        (
            "wall_s_in_tests_all_shares",
            old.get("wall_s_in_tests_all_shares"),
            t.get("wall_s_in_tests_all_shares"),
        ),
        (
            "jobs",
            sorted((j["name"], j["conclusion"], j["wall_s"]) for j in old.get("jobs") or []),
            sorted((j["name"], j["conclusion"], j["wall_s"]) for j in new["jobs"]),
        ),
    ]
    keys = ("index", "of", "by", "finished", "exit", "tests", "wall_s_in_tests", "cpu_s_in_tests")
    for mine in new["shares"]:
        theirs = next((s for s in old.get("shares") or [] if s.get("index") == mine["index"]), {})
        was = {k: theirs.get(k) for k in keys} | {
            "skipped": theirs.get("skipped"),
            "failed": sorted(theirs.get("failed") or []),
            "mutation_gate": theirs.get("mutation_gate"),
        }
        now = {k: mine.get(k) for k in keys} | {
            # A report from before the plugin wrote how it split has no `by`; the plugin
            # split by position then, and the older file says so.
            "by": mine.get("by") or "position",
            "skipped": len(mine["skipped"]),
            "failed": mine["failed"],
            "mutation_gate": mine.get("mutation_gate"),
        }
        pairs.append((f"share {mine['index']}", was, now))
    return [
        f"run {run_id}: shares_runs.json has {name} {was!r}, the record {now!r}"
        for name, was, now in pairs
        if was != now
    ]


def figures(value) -> set[float]:
    """Every number a record holds, at any depth, but for the identifiers and sizes of
    the host's own objects, which are not measurements."""
    out: set[float] = set()
    if isinstance(value, bool) or value is None:
        return out
    if isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in ("artifact", "report_bytes", "id", "run_id"):
                out |= figures(v)
    elif isinstance(value, list):
        for v in value:
            out |= figures(v)
    return out


def lines_of(value) -> set[str]:
    """Every line of a log a record kept."""
    out: set[str] = set()
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "lines" and isinstance(v, dict):
                out |= {s for s in v.values() if isinstance(s, str)}
            else:
                out |= lines_of(v)
    elif isinstance(value, list):
        for v in value:
            out |= lines_of(v)
    return out


# the prose

# A run's number: GitHub's are eleven digits now; ten to twelve are taken, after the word.
_RUN = re.compile(r"(?i)\bruns?\b[^.;:\n]{0,40}?`?(?<![0-9])([0-9]{10,12})(?![0-9])`?")
_RUN_MORE = re.compile(r"(?<![0-9./-])([0-9]{11})(?![0-9])")
# `387, 291, 435 and 156 s`, `between 295 s and 470 s`, `139 to 416 s`, `286.2 s`.
_SECONDS = re.compile(
    r"(?<![\w.,-])((?:\d+(?:\.\d+)?(?:, | and | to | or |-))*\d+(?:\.\d+)?) s(?![\w-])"
)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_QUOTED = re.compile(r"`([^`\n]*\b\d+ (?:passed|failed)\b[^`\n]*)`")
_HOST = re.compile(
    r"(?i)(github's machines?|on the host\b|hosted run|workflow run|github actions|"
    r"\bactions run|\bCI\b|ubuntu-latest)"
)
_CLAIM = re.compile(
    r"(?<![\w.,-])\d+(?:\.\d+)? (?:s|min|minutes?|seconds?)(?![\w-])|"
    r"\b\d+ (?:passed|failed|skipped|collected)\b"
)
_ENTRY = re.compile(r"^\*\*D([1-9][0-9]*)\. ")
_RECORD_PATH = re.compile(r"tests/fixtures/ci/|docs/CI-RUNS\.md|artifacts/release/observations/")


def cited_runs(line: str) -> list[int]:
    found = [int(n) for n in _RUN.findall(line)]
    if found:
        # A list after the word: `runs 46630516146 and 46635011823`.
        found += [int(n) for n in _RUN_MORE.findall(line)]
    return sorted(set(found))


def _matches(figure: float, have: set[float]) -> bool:
    """A figure of prose is a figure of the record, or one of them to the whole second."""
    if figure in have:
        return True
    if figure == int(figure):
        return any(int(v + 0.5) == figure for v in have)
    return any(round(v, 1) == figure for v in have)


def line_problems(line: str, known: dict[int, dict], held: bool = False) -> list[str]:
    """What one line of prose cites of the host that the records do not hold."""
    out = []
    runs = cited_runs(line)
    missing = [r for r in runs if r not in known]
    for r in missing:
        out.append(f"cites run {r}, which has no record under tests/fixtures/ci/")
    cited = [known[r] for r in runs if r in known]
    if cited:
        have: set[float] = set()
        kept: set[str] = set()
        for record in cited:
            have |= figures(record)
            kept |= lines_of(record)
        for group in _SECONDS.findall(line):
            for text in _NUMBER.findall(group):
                if not _matches(float(text), have):
                    out.append(f"{text} s is in no record of run {', '.join(map(str, runs))}")
        for quoted in _QUOTED.findall(line):
            if not any(quoted in k for k in kept):
                out.append(
                    f"`{quoted}` is no line the records of run {', '.join(map(str, runs))} kept"
                )
    elif held and not missing and _HOST.search(line) and _CLAIM.search(line):
        if not _RECORD_PATH.search(line):
            out.append(
                "speaks of the host's CI with a duration or a count of tests and "
                "cites no run and no record"
            )
    return out


def prose_files(root: Path = ROOT) -> list[Path]:
    files = []
    for name in PROSE:
        path = root / name
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files += [
                p for p in sorted(path.rglob("*")) if p.is_file() and p.suffix in PROSE_SUFFIXES
            ]
    return files


def prose_problems(root: Path = ROOT, known: dict[int, dict] | None = None) -> list[str]:
    if known is None:
        known = (
            load_legacy(root / LEGACY.relative_to(ROOT))
            | load_observations(root / OBSERVATIONS.relative_to(ROOT))
            | load_records(root / RECORDS.relative_to(ROOT))
        )
    out = []
    log = root / LOG.relative_to(ROOT)
    for path in prose_files(root):
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        entry = 0
        for number, line in enumerate(text.splitlines(), 1):
            if path == log:
                m = _ENTRY.match(line)
                entry = int(m.group(1)) if m else entry
            held = path == log and entry >= FIRST_HELD
            for why in line_problems(line, known, held):
                out.append(f"{path.relative_to(root).as_posix()}:{number}: {why}")
    return out


# the page


def page(records: dict[int, dict]) -> str:
    """docs/CI-RUNS.md, every figure of it from the records."""
    rows = [
        "# Runs of the workflow on GitHub's machines",
        "",
        "Written by `scripts/ci_runs.py --report` from the records under "
        "`tests/fixtures/ci/runs/`, one file per run; `--check` fails if this page is not "
        "what they give. Not edited by hand. Each record was read once from GitHub's API, "
        "the jobs' logs and the reports the shares uploaded, and says when. A time is of "
        "one run on machines this repository does not control, and is not effort. "
        "`tests/fixtures/ci/shares_runs.json` is an older file of the first two runs, made "
        "by a script that is not in the tree; `--check` holds it to these records wherever "
        "both speak.",
        "",
        "Passed and skipped are raw environment-dependent counts, never compared bare. "
        "`tests/optional_feature_matrix.json` labels optional-group and other skip causes. "
        "Older records measured no package state.",
        "",
        "| run | commit | branch | started (UTC) | conclusion | share jobs, wall s | "
        "pytest, s | tests, s (sum) | first start to last end, s | passed | skipped | "
        "failed | collected |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    ordered = sorted(records.items(), key=lambda kv: (kv[1]["run"]["started"], kv[0]))
    for run_id, rec in ordered:
        t, run = rec["totals"], rec["run"]
        share_jobs = [j for j in rec["jobs"] if _SHARE_JOB.match(j["name"])]
        rows.append(
            f"| {run_id} | `{run['commit'][:7]}` | `{run['branch']}` | {run['started']} | "
            f"{run['conclusion']} | {', '.join(str(j['wall_s']) for j in share_jobs)} | "
            f"{', '.join(str(j.get('pytest_wall_s', 'no line')) for j in share_jobs)} | "
            f"{t.get('wall_s_in_tests_all_shares')} | "
            f"{t['wall_s_first_job_start_to_last_job_end']} | {t.get('passed')} | "
            f"{t.get('skipped')} | {t.get('failed')} | {t.get('collected')} |"
        )
    for run_id, rec in ordered:
        run = rec["run"]
        rows += ["", f"## Run {run_id}", ""]
        rows.append(
            f"Commit `{run['commit']}`, `{run['event']}` to `{run['branch']}`, attempt "
            f"{run['attempt']}, conclusion {run['conclusion']}; read {rec['read_at']}."
        )
        rows += [
            "",
            "| job | conclusion | wall s | image | Python | line of its log |",
            "|---|---|---|---|---|---|",
        ]
        for job in rec["jobs"]:
            kept = job.get("lines") or {}
            said = "<br>".join(
                f"`{kept[k]}`" for k in ("pytest", "mutation_gate", "test_shares") if k in kept
            )
            image = " ".join(x for x in (job.get("image"), job.get("image_version")) if x)
            rows.append(
                f"| {job['name']} | {job['conclusion']} | {job['wall_s']} | {image} | "
                f"{job.get('python', '')} | {said} |"
            )
        failed = [n for s in rec["shares"] for n in s.get("failed", [])]
        if failed:
            rows += ["", "Failed:", ""] + [f"- `{n}`" for n in failed]
    return "\n".join(rows) + "\n"


# commands


def check(root: Path = ROOT) -> list[str]:
    records = load_records(root / RECORDS.relative_to(ROOT))
    problems = []
    if -1 in records:
        problems.append("a file under tests/fixtures/ci/runs/ is not named for a run")
        records.pop(-1)
    for run_id, record in records.items():
        problems += record_problems(run_id, record)
    legacy = load_legacy(root / LEGACY.relative_to(ROOT))
    for run_id in sorted(set(records) & set(legacy)):
        problems += legacy_problems(run_id, legacy[run_id], records[run_id])
    if not problems:
        target = root / PAGE.relative_to(ROOT)
        if not target.is_file() or target.read_text() != page(records):
            problems.append("docs/CI-RUNS.md is not what the records give: run --report")
        problems += prose_problems(root)
    return problems


def live(token: str) -> list[str]:
    """Each record against the host now. A run the host no longer serves whole is named."""
    out = []
    for run_id, record in load_records().items():
        try:
            now = fetch(run_id, token, record["repository"], read_at=record["read_at"])
        except urllib.error.HTTPError as err:
            out.append(f"run {run_id}: the host answered HTTP {err.code}; not compared")
            continue
        if now != record:
            keys = [k for k in record if record.get(k) != now.get(k)]
            out.append(f"run {run_id}: the host now gives another {', '.join(keys)}")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument("--fetch", type=int, nargs="+", metavar="RUN", help="read runs, write records")
    p.add_argument("--live", action="store_true", help="compare every record with the host")
    p.add_argument("--report", action="store_true", help="write docs/CI-RUNS.md")
    p.add_argument("--check", action="store_true", help="records, page and prose; no network")
    args = p.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if args.fetch:
        RECORDS.mkdir(parents=True, exist_ok=True)
        for run_id in args.fetch:
            record = fetch(run_id, token)
            (RECORDS / f"{run_id}.json").write_text(dump_compressed(record))
            print(
                f"ci-runs: wrote tests/fixtures/ci/runs/{run_id}.json "
                f"({record['run']['conclusion']}, {len(record['shares'])} shares)"
            )
    if args.report:
        PAGE.write_text(page(load_records()))
        print("ci-runs: wrote docs/CI-RUNS.md")
    if args.live:
        found = live(token)
        for line in found:
            print(f"ci-runs: {line}", file=sys.stderr)
        if found:
            return 1
        print(f"ci-runs: {len(load_records())} records are what the host gives now")
    if args.check:
        found = check()
        for line in found:
            print(f"ci-runs: {line}", file=sys.stderr)
        if found:
            print(f"CI RUNS: FAIL ({len(found)} found)", file=sys.stderr)
            return 1
        print(
            f"CI RUNS: PASS ({len(load_records())} records, {len(load_legacy())} older, "
            f"{len(prose_files())} documents read)"
        )
    if not (args.fetch or args.report or args.live or args.check):
        p.print_help()
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
