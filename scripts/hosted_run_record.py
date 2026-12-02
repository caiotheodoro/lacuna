#!/usr/bin/env python3
"""Record one run of `.github/workflows/validate.yml` on GitHub's machines, in a form the
tree can check after GitHub has dropped the run's files.

  uv run python scripts/hosted_run_record.py fetch RUN_ID      # read the host, write
                                                               # tests/fixtures/ci/
                                                               # hosted_run_<RUN_ID>.json
  uv run python scripts/hosted_run_record.py fetch RUN_ID --collect-here
                                                               # and collect tests/ of the run's
                                                               # commit in a worktree of this clone
  uv run python scripts/hosted_run_record.py check             # every committed record; no network
  uv run python scripts/hosted_run_record.py check PATH ...
  uv run python scripts/hosted_run_record.py reports PATH DIR  # write share-I.json as uploaded

Why. The workflow deals `make test` to K machines and a last job decides (D170). What a run
did is on the host: the run and its jobs for as long as GitHub keeps them, the share
reports for 14 days, the logs for the repository's retention. A sentence in the decision
log that a run was green then cites nothing in the tree. This writes the run down.

What `fetch` reads, with a token from `GITHUB_TOKEN` or `GH_TOKEN` if one is set (it is sent
to api.github.com only, never to the address a download is redirected to, and never written):
the run, its jobs, its artifacts, each `test-share-I` archive and each job's log. It refuses
a run that is not completed, an archive whose SHA-256 is not the digest the API gives for
it, an archive that holds anything but `share-I.json`, and a report it cannot write again
byte for byte.

What the record holds. The run and the jobs as the API gave them (the fields named in
`RUN_FIELDS` and `JOB_FIELDS`). For each archive: its digest, and the SHA-256 of the report
in it. The reports themselves, without loss and without their repetition: each report
carries the whole collection and its own selection, so the record keeps the collection
once and each share's results, and `rebuild_report` writes the file `scripts/pytest_shard.py`
wrote, byte for byte; `check` holds each to its SHA-256. From each log, its SHA-256 and the
lines `LOG_LINES` matches, without the host's time stamp: the interpreter, the machine
image, pytest's last line, the mutation gate's line, the last job's lines.

What `check` holds, with no network (`record_problems`):
- each rebuilt report has the recorded SHA-256, in `shares` and in `artifacts`;
- the check CI's last job runs (`shard_problems` of `scripts/publish_dataset.py` with the
  split by file, and `MUST_PASS`, both through `scripts/test_shares.py`) gives, on the
  rebuilt reports and the collection they carry, the problems and the counts the record
  states;
- the line that check prints for those counts is among the last job's recorded lines when
  the record says green, so the host's own check, which collected again at the commit,
  said the same of the same counts;
- `verdict` is what `verdict_of` works out: `green` only if the run and every job
  concluded `success`, the jobs are the K shares and `validate`, and the reports check;
- each job's `wall_s` is its end less its start; each archive is of this run's commit;
- when the run's commit is in this clone, the workflow file at that commit has the
  recorded SHA-256 and names as many shares as the record has. A clone without the commit
  says so in a note and is not failed for it.

What it cannot hold. That the record is what the host said: after the reports expire only
the run's page and its jobs remain to compare with, and after those nothing. The digests
are GitHub's of the archives, which the record does not keep. The collection is the one
the reports carry, taken on the host; `--collect-here` adds a collection of the same
commit made on this machine, under the interpreter that runs this script, and whether the
two are the same list. Times are of one run on machines shared with nothing this
repository controls, and are not effort.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import test_shares  # noqa: E402
from pytest_shard import share_by_file  # noqa: E402

RECORDS = ROOT / "tests" / "fixtures" / "ci"
PREFIX = "hosted_run_"
REPOSITORY = "caiotheodoro/lacuna"
API = "https://api.github.com"
WORKFLOW = ".github/workflows/validate.yml"
LAST_JOB = "validate"
VERSION = 1

RUN_FIELDS = (
    "id",
    "name",
    "path",
    "event",
    "run_attempt",
    "head_branch",
    "head_sha",
    "status",
    "conclusion",
    "created_at",
    "run_started_at",
    "updated_at",
    "html_url",
)
JOB_FIELDS = ("id", "name", "status", "conclusion", "run_attempt", "started_at", "completed_at")
# The lines of a job's log the record keeps, each without the host's time stamp.
LOG_LINES = (
    re.compile(r"Using CPython \S+"),
    re.compile(r"Image: \S+"),
    re.compile(r"Version: \S+"),
    re.compile(r"\d+ (passed|failed|skipped|error)\b.* in [0-9.]+s\b.*"),
    re.compile(r"dataset mutation tests, run in shares: .*"),
    re.compile(r"All checks passed!"),
    re.compile(r"\d+ files? already formatted"),
    re.compile(r"TEST SHARES: .*"),
    re.compile(r"privacy-gate: .*"),
)
_STAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ")
_SHARE_JOB = re.compile(r"tests \(share (0|[1-9][0-9]*)\)")
_SHARE_ARTIFACT = re.compile(r"test-share-(0|[1-9][0-9]*)")

ABOUT = (
    "Written by scripts/hosted_run_record.py fetch. One run of .github/workflows/validate.yml "
    "on GitHub's machines: the run and its jobs as GitHub's API gave them at `read_at`, the "
    "digest of each archive of a share report, the reports without loss (`collected` once, "
    "each share's results; `check` writes each file again and holds it to its SHA-256), and "
    "the lines of each job's log the script names. `check.collection` says which collection "
    "the shares are held to. GitHub keeps the reports 14 days; after that the record cannot "
    "be compared with them. Times are of one run on machines this repository does not "
    "control, and are not effort. A record, not an artifact: no table reads it."
)


class RecordError(Exception):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Reports ---------------------------------------------------------------------------------


def report_bytes(report: dict) -> bytes:
    """A report as scripts/pytest_shard.py writes it."""
    return (json.dumps(report, indent=1) + "\n").encode()


def split_report(report: dict) -> tuple[list[str], dict]:
    """The collection a report carries, and the rest of it for the record. `selected` is
    left out: it is the order of `results`, which `rebuild_report` holds."""
    if list(report) != [
        "version",
        "shard",
        "by",
        "finished",
        "exitstatus",
        "collect_only",
        "collected",
        "selected",
        "results",
    ]:
        raise RecordError(f"a report with other fields than the plugin writes: {list(report)}")
    if report["selected"] != list(report["results"]):
        raise RecordError("a report whose selection is not its results, in order")
    rest = {k: v for k, v in report.items() if k not in ("collected", "selected")}
    return report["collected"], rest


def rebuild_report(collected: list[str], share: dict) -> dict:
    """The report of one share, with the fields in the plugin's order."""
    return {
        "version": share["version"],
        "shard": share["shard"],
        "by": share["by"],
        "finished": share["finished"],
        "exitstatus": share["exitstatus"],
        "collect_only": share["collect_only"],
        "collected": collected,
        "selected": list(share["results"]),
        "results": share["results"],
    }


def rebuilt(record: dict) -> list[dict]:
    return [rebuild_report(record["collected"], share) for share in record["shares"]]


def check_reports(reports: list[dict], collected: list[str]) -> dict:
    """What CI's last job works out, on reports in memory: the publisher's check with the
    split by file, and the tests that must pass. The collection is given, not made here."""
    problems = [
        f"share {i}/{len(reports)}: split by {rep.get('by')!r}, not by file"
        for i, rep in enumerate(reports)
        if rep.get("by") != "file"
    ]
    problems += test_shares.shard_problems(
        collected, reports, test_shares.exit_codes(reports), split=share_by_file
    )
    problems += test_shares.must_pass_problems(reports, test_shares.MUST_PASS)
    results = {k: v for rep in reports for k, v in rep["results"].items()}
    outcomes = [row.get("outcome") for row in results.values()]
    gate = {k: results.get(k) for k in test_shares.MUST_PASS}
    return {
        "shares": len(reports),
        "collected": len(collected),
        "with_an_outcome": len(results),
        "passed": outcomes.count("passed"),
        "skipped": sorted(k for k, row in results.items() if row.get("outcome") == "skipped"),
        "not_passed_or_skipped": sorted(
            k for k, row in results.items() if row.get("outcome") not in ("passed", "skipped")
        ),
        "must_pass": gate,
        "per_share": [
            {
                "index": i,
                "exit": rep.get("exitstatus"),
                "tests": len(rep["results"]),
                "passed": [r.get("outcome") for r in rep["results"].values()].count("passed"),
                "skipped": [r.get("outcome") for r in rep["results"].values()].count("skipped"),
                "cpu_s": round(test_shares._total(rep, "cpu_s"), 1),
                "wall_s": round(test_shares._total(rep, "wall_s"), 1),
            }
            for i, rep in enumerate(reports)
        ],
        "problems": problems,
    }


def pass_line(found: dict) -> str:
    """The last line of scripts/test_shares.py for a pass with these counts."""
    return (
        f"TEST SHARES: PASS ({found['passed']} passed, {len(found['skipped'])} skipped, all "
        f"{found['collected']} collected, each run once, in {found['shares']} shares)"
    )


# The verdict -----------------------------------------------------------------------------


def job_names(count: int) -> list[str]:
    return sorted([f"tests (share {i})" for i in range(count)] + [LAST_JOB])


def verdict_of(record: dict, found: dict) -> str:
    run = record["run"]
    if run.get("status") != "completed":
        return "unfinished"
    names = sorted(job.get("name") for job in record["jobs"])
    green = (
        run.get("conclusion") == "success"
        and names == job_names(len(record["shares"]))
        and all(job.get("conclusion") == "success" for job in record["jobs"])
        and not found["problems"]
    )
    return "green" if green else "not green"


def _seconds(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    a = dt.datetime.fromisoformat(start.replace("Z", "+00:00"))
    b = dt.datetime.fromisoformat(end.replace("Z", "+00:00"))
    return int((b - a).total_seconds())


def _git(repo: Path, *args: str) -> bytes | None:
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def workflow_at(repo: Path, commit: str) -> bytes | None:
    return _git(repo, "show", f"{commit}:{WORKFLOW}")


def workflow_shares(text: str) -> int | None:
    m = re.search(r"^\s*share: \[([0-9, ]+)\]\s*$", text, re.M)
    return len(m.group(1).split(",")) if m else None


# The check -------------------------------------------------------------------------------


def record_problems(record: dict, repo: Path | None = ROOT) -> tuple[list[str], list[str]]:
    """Why the record does not hold together (empty if it does), and what could not be
    looked at here."""
    problems: list[str] = []
    notes: list[str] = []
    if record.get("version") != VERSION:
        return [f"a record of version {record.get('version')!r}, not {VERSION}"], notes
    run, shares = record["run"], record["shares"]
    count = len(shares)
    if not count:
        return ["no share"], notes
    reports = rebuilt(record)

    by_share = {a.get("share"): a for a in record["artifacts"]}
    if sorted(by_share) != list(range(count)) or len(record["artifacts"]) != count:
        problems.append("the archives are not one for each share")
    for i, (share, report) in enumerate(zip(shares, reports, strict=True)):
        digest = sha256(report_bytes(report))
        if share.get("report_sha256") != digest:
            problems.append(f"share {i}: the report written again is not the one recorded")
        art = by_share.get(i) or {}
        if art.get("report_sha256") != digest:
            problems.append(f"share {i}: its archive held another report")
        if art.get("digest") != f"sha256:{art.get('zip_sha256')}":
            problems.append(f"share {i}: the archive read is not the one the host names")
        if art.get("head_sha") != run.get("head_sha"):
            problems.append(f"share {i}: its archive is of another commit")

    found = check_reports(reports, record["collected"])
    stated = record.get("check") or {}
    for key in found:
        if stated.get(key) != found[key]:
            problems.append(f"check.{key}: the record says other than its reports give")
    if stated.get("line") != (None if found["problems"] else pass_line(found)):
        problems.append("check.line is not the line these counts print")

    want = verdict_of(record, found)
    if record.get("verdict") != want:
        problems.append(f"verdict {record.get('verdict')!r}, and the record gives {want!r}")
    last = [job for job in record["jobs"] if job.get("name") == LAST_JOB]
    if want == "green" and (len(last) != 1 or pass_line(found) not in last[0].get("lines", [])):
        problems.append("green, and the last job's log does not hold the line of these counts")

    for job in record["jobs"]:
        if job.get("wall_s") != _seconds(job.get("started_at"), job.get("completed_at")):
            problems.append(f"{job.get('name')}: wall_s is not its end less its start")
        if job.get("run_attempt") != run.get("run_attempt"):
            problems.append(f"{job.get('name')}: of another attempt than the run")
    if run.get("path") != WORKFLOW:
        problems.append(f"a run of {run.get('path')!r}, not of {WORKFLOW}")

    here = record.get("collection_here")
    if here is not None:
        same = here.get("collected") == "as the reports'"
        if here.get("same_list") != same or (
            same and here.get("tests") != len(record["collected"])
        ):
            problems.append("collection_here contradicts itself")

    body = workflow_at(repo, run["head_sha"]) if repo is not None else None
    if body is None:
        notes.append(f"{run['head_sha'][:7]} is not in this clone: its workflow file was not read")
    else:
        if sha256(body) != record.get("workflow_sha256"):
            problems.append("the workflow file at the run's commit is not the one recorded")
        if workflow_shares(body.decode()) != count:
            problems.append("the workflow at the run's commit names another number of shares")
    return problems, notes


# Reading the host ------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None


def _get(url: str, timeout: float = 120.0) -> bytes:
    """The bytes at a URL of the API. A redirect is followed once, by hand and without
    the token: a download is served from another host, which must not be sent it."""
    if not url.startswith(API + "/"):
        raise RecordError(f"not a URL of the API: {url}")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "lacuna-hosted-run-record"}
    if _token():
        headers["Authorization"] = "Bearer " + _token()
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        where = exc.headers.get("Location") if exc.code in (301, 302, 303, 307, 308) else None
        if not where:
            raise RecordError(f"{url}: the host answered {exc.code}") from None
    plain = urllib.request.Request(where, headers={"User-Agent": headers["User-Agent"]})
    try:
        with urllib.request.urlopen(plain, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        raise RecordError(f"{url}: the download answered {exc.code}") from None


def _pages(url: str, key: str) -> list[dict]:
    out: list[dict] = []
    for page in range(1, 20):
        body = json.loads(_get(f"{url}?per_page=100&page={page}"))
        out += body.get(key, [])
        if len(out) >= body.get("total_count", 0) or not body.get(key):
            return out
    raise RecordError(f"{url}: more pages than a run of this workflow has")


def log_lines(log: bytes) -> list[str]:
    out = []
    for raw in log.decode("utf-8", "replace").splitlines():
        line = _STAMP.sub("", raw).strip()
        if any(p.fullmatch(line) for p in LOG_LINES):
            out.append(line)
    return out


def report_of(archive: bytes, index: int) -> bytes:
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        names = z.namelist()
        if names != [f"share-{index}.json"]:
            raise RecordError(f"the archive of share {index} holds {names}")
        return z.read(names[0])


def collect_here(repo: Path, commit: str, collected: list[str]) -> dict:
    """Collect tests/ of the commit in a worktree of this clone, under this interpreter."""
    with tempfile.TemporaryDirectory(prefix="lacuna-hosted-run-") as scratch:
        tree = Path(scratch) / "tree"
        if _git(repo, "worktree", "add", "--detach", str(tree), commit) is None:
            raise RecordError(f"no worktree of {commit}: is the commit in this clone?")
        try:
            here, why = test_shares.collect(tree)
        finally:
            _git(repo, "worktree", "remove", "--force", str(tree))
            _git(repo, "worktree", "prune")
    same = not why and here == collected
    return {
        "what": "pytest's collection of tests/ at the run's commit, made on the machine "
        "that wrote this record, in a worktree, under the interpreter named",
        "python": ".".join(str(v) for v in sys.version_info[:3]),
        "failed": why or None,
        "tests": len(here),
        "same_list": same,
        "collected": "as the reports'" if same else here,
    }


def fetch(run_id: int, repository: str = REPOSITORY, collect: bool = False) -> dict:
    base = f"{API}/repos/{repository}/actions"
    run = json.loads(_get(f"{base}/runs/{run_id}"))
    if run.get("status") != "completed":
        raise RecordError(f"run {run_id} is {run.get('status')}, not completed")
    if run.get("path") != WORKFLOW:
        raise RecordError(f"run {run_id} is of {run.get('path')}, not of {WORKFLOW}")
    jobs = []
    for job in sorted(_pages(f"{base}/runs/{run_id}/jobs", "jobs"), key=lambda j: j["name"]):
        log = _get(f"{base}/jobs/{job['id']}/logs")
        row = {k: job.get(k) for k in JOB_FIELDS}
        row["wall_s"] = _seconds(job.get("started_at"), job.get("completed_at"))
        row["log_sha256"] = sha256(log)
        row["lines"] = log_lines(log)
        jobs.append(row)

    found_artifacts = {}
    for art in _pages(f"{base}/runs/{run_id}/artifacts", "artifacts"):
        m = _SHARE_ARTIFACT.fullmatch(art.get("name", ""))
        if m is None:
            raise RecordError(f"an artifact that is no share's: {art.get('name')}")
        found_artifacts[int(m.group(1))] = art
    count = len(found_artifacts)
    if sorted(found_artifacts) != list(range(count)) or not count:
        raise RecordError(f"the artifacts are of shares {sorted(found_artifacts)}")

    artifacts, shares, collected = [], [], None
    for i in range(count):
        art = found_artifacts[i]
        if art.get("expired"):
            raise RecordError(f"the report of share {i} has expired on the host")
        archive = _get(f"{base}/artifacts/{art['id']}/zip")
        if art.get("digest") != f"sha256:{sha256(archive)}":
            raise RecordError(f"the archive of share {i} is not the one the host names")
        raw = report_of(archive, i)
        mine, rest = split_report(json.loads(raw))
        if collected is None:
            collected = mine
        elif mine != collected:
            raise RecordError(f"share {i} collected other tests than share 0")
        if report_bytes(rebuild_report(collected, rest)) != raw:
            raise RecordError(f"the report of share {i} is not written again byte for byte")
        shares.append({**rest, "report_sha256": sha256(raw)})
        artifacts.append(
            {
                "share": i,
                "id": art["id"],
                "name": art["name"],
                "size_in_bytes": art.get("size_in_bytes"),
                "digest": art.get("digest"),
                "zip_sha256": sha256(archive),
                "created_at": art.get("created_at"),
                "expires_at": art.get("expires_at"),
                "head_sha": (art.get("workflow_run") or {}).get("head_sha"),
                "member": f"share-{i}.json",
                "report_sha256": sha256(raw),
            }
        )

    record = {
        "about": ABOUT,
        "version": VERSION,
        "repository": repository,
        "read_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run": {k: run.get(k) for k in RUN_FIELDS},
        "wall_s_first_job_start_to_last_job_end": _seconds(
            min(j["started_at"] for j in jobs), max(j["completed_at"] for j in jobs)
        ),
        "jobs": jobs,
        "artifacts": artifacts,
        "collected": collected,
        "shares": shares,
    }
    body = workflow_at(ROOT, run["head_sha"])
    if body is None:
        raise RecordError(f"{run['head_sha']} is not in this clone: fetch it first")
    record["workflow_sha256"] = sha256(body)
    found = check_reports(rebuilt(record), collected)
    record["check"] = {
        "collection": "the one the reports carry, which every share took on the host; "
        "the host's last job collected again at the commit, and its line is in its `lines`",
        **found,
        "line": None if found["problems"] else pass_line(found),
    }
    if collect:
        record["collection_here"] = collect_here(ROOT, run["head_sha"], collected)
    record["verdict"] = verdict_of(record, found)
    return record


# Command line ----------------------------------------------------------------------------


def record_paths() -> list[Path]:
    return sorted(RECORDS.glob(f"{PREFIX}*.json"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="read a run from the host and write its record")
    f.add_argument("run_id", type=int)
    f.add_argument("--repository", default=REPOSITORY)
    f.add_argument("--out", type=Path, default=None)
    f.add_argument("--collect-here", action="store_true")
    c = sub.add_parser("check", help="hold committed records to themselves; no network")
    c.add_argument("paths", nargs="*", type=Path)
    r = sub.add_parser("reports", help="write a record's share reports as they were uploaded")
    r.add_argument("path", type=Path)
    r.add_argument("folder", type=Path)
    args = p.parse_args(argv)

    if args.cmd == "fetch":
        try:
            record = fetch(args.run_id, args.repository, args.collect_here)
        except RecordError as exc:
            print(f"hosted-run-record: {exc}", file=sys.stderr)
            return 1
        out = args.out or RECORDS / f"{PREFIX}{args.run_id}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, indent=1) + "\n")
        problems, _ = record_problems(record)
        for line in problems:
            print(f"hosted-run-record: {line}", file=sys.stderr)
        print(f"{out}: run {args.run_id} at {record['run']['head_sha'][:7]}, {record['verdict']}")
        return 1 if problems else 0

    if args.cmd == "reports":
        record = json.loads(args.path.read_text())
        args.folder.mkdir(parents=True, exist_ok=True)
        for i, report in enumerate(rebuilt(record)):
            (args.folder / f"share-{i}.json").write_bytes(report_bytes(report))
        print(f"{args.folder}: {len(record['shares'])} reports")
        return 0

    paths = args.paths or record_paths()
    if not paths:
        print("hosted-run-record: no record to check", file=sys.stderr)
        return 1
    bad = 0
    for path in paths:
        record = json.loads(path.read_text())
        problems, notes = record_problems(record)
        for line in notes:
            print(f"{path.name}: note: {line}")
        for line in problems:
            print(f"{path.name}: {line}", file=sys.stderr)
        bad += bool(problems)
        run = record["run"]
        state = "does not hold" if problems else "holds"
        print(
            f"{path.name}: run {run['id']} at {run['head_sha'][:7]}, {record['verdict']}; {state}"
        )
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
