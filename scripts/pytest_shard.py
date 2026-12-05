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

`--shard-by file` deals whole files and not single tests: the file at position f among the
files of the collection, in the order pytest first comes to them, belongs to share
f mod K, with every test of it. A fixture a file builds once is then built in one share
and not in each (D170). It is what CI's `make test-share` asks for; the publisher does not
pass it, and its split is by position as before. Either way the split is fixed by the
collection alone.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

try:  # direct unit tests load this file by path, without scripts/ on sys.path
    import optional_features
except ImportError:  # pragma: no cover - the pytest processes CI starts do import it
    optional_features = None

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
        matrix = (root or Path.cwd()) / "tests" / "optional_feature_matrix.json"
        self.optional_features = (
            optional_features.probe(matrix)
            if optional_features is not None
            else {"matrix": "probe unavailable", "features": {}}
        )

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
        self._write(finished=True, exitstatus=int(exitstatus))

    def _write(self, finished: bool, exitstatus: int | None) -> None:
        if self.report is None:
            return
        body = {
            "version": REPORT_VERSION,
            "shard": {"index": self.index, "count": self.count},
            "by": self.by,
            "finished": finished,
            "exitstatus": exitstatus,
            "collect_only": self.collect_only,
            "optional_features": self.optional_features,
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
            Path(str(config.rootpath)),
        ),
        "lacuna-shard",
    )
