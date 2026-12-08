"""D188: the window the stopped run's failure marks can have been in follows from its record."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stopped_marks", ROOT / "scripts/stopped_marks.py")
sm = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sm
spec.loader.exec_module(sm)


def _found() -> tuple[dict, dict]:
    return sm.load_json(sm.OUT), sm.load_json(sm.RECORD)


def test_the_committed_window_follows_from_the_record():
    found, record = _found()
    assert sm.problems(found, record) == []
    assert sm.main(["--check"]) == 0


def test_the_percentage_fixes_the_whole_lines():
    # 12 lines of 72 are 864 of 1980, 43%; 11 are 40% and 13 are 47%.
    assert sm.whole_lines(1980, 43) == [12]
    assert sm.window(1980, 43) == (864, 936)
    # A short run: several counts of whole lines can print one percentage; the window is wide.
    assert sm.whole_lines(72000, 1) == [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    assert sm.window(72000, 1) == (720, 1440)
    # The window never passes the end of the collection.
    assert sm.window(100, 72) == (72, 100)
    with pytest.raises(SystemExit):
        sm.window(1980, 44)


def test_it_names_no_test_and_keeps_no_path():
    found, _ = _found()
    text = sm.egp.decode_compressed(sm.OUT.read_text(), str(sm.OUT)).decode()
    assert json.loads(text) == found
    assert "::" not in text and "/home" not in text and "/tmp" not in text
    assert "names no test as failed" in found["about"]
    marks = found["from_the_record"]["failure_marks"]
    assert marks < found["window_end"]  # the bound is a set of tests, not a list of failures


def _spoil(found: dict, how: str) -> dict:
    bad = copy.deepcopy(found)
    if how == "window":
        bad["window_end"] -= 72
    elif how == "lines":
        bad["whole_lines_printed"] = [11]
    elif how == "marks":
        bad["from_the_record"]["failure_marks"] = 0
    elif how == "file":
        del bad["files_in_window"][3]
    elif how == "count":
        bad["files_in_window"][0]["tests_in_window"] += 1
        bad["files_in_window"][-1]["tests_in_window"] -= 1
    elif how == "whole":
        bad["tail_is_the_whole_output"] = not bad["tail_is_the_whole_output"]
    elif how == "commit":
        bad["commit"] = "0" * 40
    return bad


@pytest.mark.parametrize("how", ["window", "lines", "marks", "file", "count", "whole", "commit"])
def test_a_window_that_does_not_follow_is_refused(how):
    found, record = _found()
    assert sm.problems(_spoil(found, how), record)


def test_build_gives_the_committed_file_from_a_collection_of_the_same_shape():
    """The files and counts kept are enough to build the same window again."""
    found, record = _found()
    ids, sources = [], {}
    for f in found["files_in_window"]:
        ids += [f"{f['file']}::t{i}" for i in range(f["tests_in_window"])]
        sources[f["file"]] = "import subprocess" if f["starts_processes"] else ""
    ids += [f"tests/test_zz.py::t{i}" for i in range(found["collection"]["tests"] - len(ids))]
    again = sm.build(record, ids, sources)
    for key in ("whole_lines_printed", "marks_surely_printed", "window_end", "files_in_window"):
        assert again[key] == found[key]
