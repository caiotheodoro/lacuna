#!/usr/bin/env python3
"""Run one deterministic pytest share and write what ran.

`--shard I/K` deals tests by collection position, `--shard-by file` whole files. The
report lists collection, selection, outcomes and seconds, is rewritten after each test,
and is finished only at session end."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest

REPORT_VERSION = 3
LEGACY_REPORT_VERSION = 2

_SHA = re.compile(r"[0-9a-f]{40}")


def commit_state(root: Path, exclude: Path | None = None) -> dict:
    """HEAD of the git tree at `root` and whether it is dirty. Outside a git tree both
    are None, which the checker reads as unbound, never as another commit. `exclude` is
    the report file itself: writing evidence must not be what makes the evidence dirty."""

    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(
                ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=30
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    head = git("rev-parse", "HEAD")
    if head is None or not _SHA.fullmatch(head):
        return {"head": None, "dirty": None}
    status_args = ["status", "--porcelain"]
    if exclude is not None:
        try:
            rel = exclude.resolve().relative_to(root.resolve())
        except (OSError, ValueError):
            rel = None
        if rel is not None:
            status_args += ["--", ".", f":(exclude){rel.as_posix()}"]
    status = git(*status_args)
    return {"head": head, "dirty": None if status is None else bool(status)}


def commit_binding(root: Path, exclude: Path | None = None) -> dict:
    """The strict version-3 commit binding (D331): the state at session start, with the
    finish fields empty until `pytest_sessionfinish`. A strict report is evidence only of
    one commit whose tree was clean at both ends of the session; versions 1 and 2 keep
    their historical, weaker meaning."""

    return {**commit_state(root, exclude), "end_head": None, "end_dirty": None}


def parse_shard(text: str) -> tuple[int, int]:
    """`I/K` as (I, K), with 0 <= I < K. Anything else is an error, never a default."""
    index, sep, count = text.partition("/")
    if not sep or not index.isdigit() or not count.isdigit():
        raise ValueError(f"--shard wants I/K, got {text!r}")
    i, k = int(index), int(count)
    if k < 1 or not 0 <= i < k:
        raise ValueError(f"--shard wants 0 <= I < K, got {text!r}")
    return i, k


def share(nodeids: list[str], index: int, count: int) -> list[str]:
    """The tests of share `index` of `count`: those at positions index, index+count, ..."""
    return nodeids[index::count]


def files_of(nodeids: list[str]) -> list[str]:
    """The files of a collection, each once, in the order the collection first names them."""
    return list(dict.fromkeys(nodeid.split("::", 1)[0] for nodeid in nodeids))


def share_by_file(nodeids: list[str], index: int, count: int) -> list[str]:
    """The tests of share `index` of `count` when whole files are dealt: every test of the
    files at positions index, index+count, ... of `files_of`, in collection order."""
    mine = set(files_of(nodeids)[index::count])
    return [nodeid for nodeid in nodeids if nodeid.split("::", 1)[0] in mine]


SPLITS = {"position": share, "file": share_by_file}


def _cpu() -> float:
    """Processor seconds of this process and of the children it has waited for."""
    t = os.times()
    return t.user + t.system + t.children_user + t.children_system


class ShardPlugin:
    def __init__(
        self,
        index: int,
        count: int,
        report: Path | None,
        by: str = "position",
        root: Path | None = None,
    ) -> None:
        self.index, self.count, self.report, self.by = index, count, report, by
        self.collected: list[str] = []
        self.selected: list[str] = []
        self.results: dict[str, dict] = {}
        self.collect_only = False
        self.root = root
        self.commit = (
            commit_binding(root, report) if report is not None and root is not None else None
        )
        # Strict evidence is version 3 only when a commit exists to bind to. A source tree
        # without git metadata keeps the historical version-2 meaning rather than failing
        # ordinary shard mechanics for a proof it cannot possibly carry.
        self.report_version = (
            REPORT_VERSION
            if isinstance(self.commit, dict) and self.commit.get("head")
            else LEGACY_REPORT_VERSION
        )
        if self.report_version == LEGACY_REPORT_VERSION and isinstance(self.commit, dict):
            self.commit = {"head": self.commit.get("head"), "dirty": self.commit.get("dirty")}

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items) -> None:
        self.collect_only = bool(config.option.collectonly)
        self.collected = [item.nodeid for item in items]
        self.selected = SPLITS[self.by](self.collected, self.index, self.count)
        mine = set(self.selected)
        keep = [item for item in items if item.nodeid in mine]
        dropped = [item for item in items if item.nodeid not in mine]
        if dropped:
            config.hook.pytest_deselected(items=dropped)
        items[:] = keep

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item, nextitem):
        cpu, wall = _cpu(), time.monotonic()
        try:
            return (yield)
        finally:
            row = self.results.setdefault(item.nodeid, {"outcome": "not run"})
            row["cpu_s"] = round(_cpu() - cpu, 3)
            row["wall_s"] = round(time.monotonic() - wall, 3)

    def pytest_runtest_logreport(self, report) -> None:
        row = self.results.setdefault(report.nodeid, {"outcome": "not run"})
        if report.failed:
            row["outcome"] = "failed"
        elif report.skipped and row["outcome"] != "failed":
            row["outcome"] = "skipped"
        elif report.when == "call" and report.passed and row["outcome"] == "not run":
            row["outcome"] = "passed"

    def pytest_runtest_logfinish(self, nodeid, location) -> None:
        # After every test, so that a share stopped on the clock still says how far it got.
        self._write(finished=False, exitstatus=None)

    def pytest_sessionfinish(self, session, exitstatus) -> None:
        if (
            self.report_version == REPORT_VERSION
            and self.commit is not None
            and self.root is not None
        ):
            end = commit_state(self.root, self.report)
            self.commit["end_head"] = end["head"]
            self.commit["end_dirty"] = end["dirty"]
        self._write(finished=True, exitstatus=int(exitstatus))

    def _write(self, finished: bool, exitstatus: int | None) -> None:
        if self.report is None:
            return
        body = {
            "version": self.report_version,
            "shard": {"index": self.index, "count": self.count},
            "commit": self.commit,
            "by": self.by,
            "finished": finished,
            "exitstatus": exitstatus,
            "collect_only": self.collect_only,
            "collected": self.collected,
            "selected": self.selected,
            "results": self.results,
        }
        tmp = self.report.with_name(self.report.name + ".tmp")
        tmp.write_text(json.dumps(body, indent=1) + "\n")
        tmp.replace(self.report)


def pytest_addoption(parser) -> None:
    group = parser.getgroup("shard", "run one share of the collection")
    group.addoption("--shard", default=None, metavar="I/K", help="run share I of K (0-based)")
    group.addoption("--shard-report", default=None, metavar="PATH", help="write what was run")
    group.addoption(
        "--shard-by",
        default="position",
        choices=sorted(SPLITS),
        help="deal single tests by position (the default) or whole files",
    )


def pytest_configure(config) -> None:
    text = config.getoption("--shard")
    if text is None:
        return
    try:
        index, count = parse_shard(text)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None
    report = config.getoption("--shard-report")
    config.pluginmanager.register(
        ShardPlugin(
            index,
            count,
            Path(report) if report else None,
            config.getoption("--shard-by"),
            Path(str(config.rootdir)),
        ),
        "lacuna-shard",
    )
