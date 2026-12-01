"""A pytest plugin that runs one share of a collection and writes down what it ran.

  python -m pytest -p pytest_shard --shard 2/8 --shard-report out.json tests/...

`scripts/publish_dataset.py` starts one pytest per share, side by side, and reads the
reports. The split is by position in pytest's own collection order: the test at position
p belongs to share p mod K. Nothing is chosen by time or by chance, so the same tree
splits the same way every time, and the shares of any K are disjoint and cover the
collection.

The plugin skips nothing on its own account. A test outside this share is deselected
here and is in exactly one other share; the report lists the whole collection as this
process saw it, so the caller can check that every share saw the same tests and that
each test was run once. It is rewritten after every test and marked `finished` only when
the session ends, so a share that was stopped is told from one that ran out its tests.
A test's outcome is pytest's: `failed` if any phase failed,
`skipped` if pytest skipped it, `passed` if its call passed.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

REPORT_VERSION = 1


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


def _cpu() -> float:
    """Processor seconds of this process and of the children it has waited for."""
    t = os.times()
    return t.user + t.system + t.children_user + t.children_system


class ShardPlugin:
    def __init__(self, index: int, count: int, report: Path | None) -> None:
        self.index, self.count, self.report = index, count, report
        self.collected: list[str] = []
        self.selected: list[str] = []
        self.results: dict[str, dict] = {}
        self.collect_only = False

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items) -> None:
        self.collect_only = bool(config.option.collectonly)
        self.collected = [item.nodeid for item in items]
        keep = items[self.index :: self.count]
        self.selected = [item.nodeid for item in keep]
        mine = set(self.selected)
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
        self._write(finished=True, exitstatus=int(exitstatus))

    def _write(self, finished: bool, exitstatus: int | None) -> None:
        if self.report is None:
            return
        body = {
            "version": REPORT_VERSION,
            "shard": {"index": self.index, "count": self.count},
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
        ShardPlugin(index, count, Path(report) if report else None), "lacuna-shard"
    )
