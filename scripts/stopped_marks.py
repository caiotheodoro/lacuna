#!/usr/bin/env python3
"""Where the failure marks of the stopped lanes run at `7e63ea4` can have been (D188).

`tests/fixtures/repro/stopped_lanes_7e63ea4.json` (D185) is a `--lanes` run whose `test`
lane was killed by SIGTERM. Its output tail was removed before it was committed; what
is left is the number of lines of the tail, the number of `F` marks in it and the last
percentage pytest printed. This turns those three numbers and the commit's collection
into the set of tests the marks can have been, and nothing narrower:

    --collect FILE   FILE holds what `pytest --collect-only -q` printed in a checkout of
                     the record's commit; write tests/fixtures/repro/stopped_marks_7e63ea4.json
    --check          fail if the committed file does not follow from the record and from
                     the counts it holds (`make test` runs this; no checkout is needed)

Under `-q`, with no terminal, pytest prints 72 marks to a line and then the whole-number
percentage of the tests reported so far. The last percentage therefore fixes how many
whole lines were printed, and the line that was being printed when the signal came
holds fewer than 72 marks more. It does not name a test: the record keeps no position.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import evidence_growth_policy as egp

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "repro"
RECORD = FIXTURES / "stopped_lanes_7e63ea4.json"
OUT = FIXTURES / "stopped_marks_7e63ea4.json"
PER_LINE = 72  # marks on a whole line of pytest -q at 80 columns
STARTS_PROCESSES = ("subprocess", "run_in_shares", "Popen")


def whole_lines(collected: int, percent: int) -> list[int]:
    """Every count of whole lines after which pytest prints `percent`."""
    most = collected // PER_LINE
    return [k for k in range(1, most + 1) if k * PER_LINE * 100 // collected == percent]


def window(collected: int, percent: int) -> tuple[int, int]:
    """(marks surely printed, one more than the last position a mark can have had)."""
    lines = whole_lines(collected, percent)
    if not lines:
        raise SystemExit(f"no whole line of {PER_LINE} marks ends at {percent}% of {collected}")
    return min(lines) * PER_LINE, min((max(lines) + 1) * PER_LINE, collected)


def test_step(record: dict) -> dict:
    return next(s for s in record["steps"] if s["step"] == "test")


def build(record: dict, ids: list[str], sources: dict[str, str]) -> dict:
    step = test_step(record)
    percent = step["output_tail_last_percent_printed"]
    sure, end = window(len(ids), percent)
    files: list[dict] = []
    for i, test in enumerate(ids[:end]):
        name = test.split("::", 1)[0]
        if not files or files[-1]["file"] != name:
            text = sources.get(name, "")
            files.append(
                {
                    "file": name,
                    "first_position": i,
                    "tests_in_window": 0,
                    "starts_processes": any(w in text for w in STARTS_PROCESSES),
                }
            )
        files[-1]["tests_in_window"] += 1
    lines = whole_lines(len(ids), percent)
    return {
        "about": (
            "Written by scripts/stopped_marks.py --collect from "
            "tests/fixtures/repro/stopped_lanes_7e63ea4.json and the collection of its "
            "commit. It bounds where the F marks of that run's killed `test` step can "
            "have been. It names no test as failed: the record keeps no position, and "
            "nothing here says the commit failed or passed."
        ),
        "record": RECORD.name,
        "record_sha256": hashlib.sha256(RECORD.read_bytes()).hexdigest(),
        "commit": record["commit"],
        "from_the_record": {
            "failure_marks": step["output_tail_failure_marks"],
            "last_percent_printed": percent,
            "tail_lines": step["output_tail_lines_removed"],
            "names_sigterm": step["output_tail_names_sigterm"],
            "seconds_by_killed_step": {
                s["step"]: s["seconds"] for s in record["steps"] if s["status"] != "passed"
            },
        },
        "collection": {
            "command": "pytest --collect-only -q",
            "tests": len(ids),
            "ids_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(),
        },
        "marks_per_whole_line": PER_LINE,
        "whole_lines_printed": lines,
        "marks_surely_printed": sure,
        "window_end": end,
        # One line for the command make echoes, the whole lines, the line cut short.
        "lines_if_the_tail_is_the_whole_output": 1 + max(lines) + 1,
        "tail_is_the_whole_output": 1 + max(lines) + 1 == step["output_tail_lines_removed"],
        "files_in_window": files,
    }


def problems(found: dict, record: dict) -> list[str]:
    """What in the committed file does not follow from the record and its own counts."""
    out = []
    step = test_step(record)
    if found["record_sha256"] != hashlib.sha256(RECORD.read_bytes()).hexdigest():
        out.append("the record has changed since this was written")
    if found["commit"] != record["commit"]:
        out.append("not the record's commit")
    was = found["from_the_record"]
    if (was["failure_marks"], was["last_percent_printed"], was["tail_lines"]) != (
        step["output_tail_failure_marks"],
        step["output_tail_last_percent_printed"],
        step["output_tail_lines_removed"],
    ):
        out.append("the three numbers are not the record's")
    n, percent = found["collection"]["tests"], was["last_percent_printed"]
    if found["marks_per_whole_line"] != PER_LINE or found["whole_lines_printed"] != whole_lines(
        n, percent
    ):
        out.append("the whole lines do not follow from the count and the percentage")
    elif (found["marks_surely_printed"], found["window_end"]) != window(n, percent):
        out.append("the window does not follow from the whole lines")
    files = found["files_in_window"]
    if sum(f["tests_in_window"] for f in files) != found["window_end"]:
        out.append("the files do not add up to the window")
    at = 0
    for f in files:
        if f["first_position"] != at:
            out.append(f"{f['file']} does not start where the file before it ends")
            break
        at += f["tests_in_window"]
    whole = 1 + max(found["whole_lines_printed"] or [0]) + 1
    if found["lines_if_the_tail_is_the_whole_output"] != whole or found[
        "tail_is_the_whole_output"
    ] != (whole == was["tail_lines"]):
        out.append("the count of lines does not follow")
    return out


def load_json(path: Path) -> dict:
    """A plain or exact-byte compressed JSON record."""
    text = path.read_text()
    if egp.top_level_compressed_envelope(text) is not None:
        return egp.load_compressed_json(text, str(path))
    return json.loads(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--collect", type=Path, help="output of pytest --collect-only -q")
    ap.add_argument("--sources", type=Path, help="the checkout the collection was made in")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    record = load_json(RECORD)
    if args.check:
        if not OUT.exists():
            print(f"stopped-marks: {OUT.relative_to(ROOT)} is absent", file=sys.stderr)
            return 1
        bad = problems(load_json(OUT), record)
        for line in bad:
            print(f"stopped-marks: {line}", file=sys.stderr)
        print("stopped-marks: " + ("FAIL" if bad else "the window follows from the record"))
        return 1 if bad else 0
    if not args.collect or not args.sources:
        ap.error("--collect FILE and --sources DIR, or --check")
    ids = [x.strip() for x in args.collect.read_text().splitlines() if "::" in x]
    names = sorted({i.split("::", 1)[0] for i in ids})
    sources = {n: (args.sources / n).read_text() for n in names}
    raw = (json.dumps(build(record, ids, sources), indent=1) + "\n").encode()
    OUT.write_text(egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, str(OUT)))
    print(f"stopped-marks: wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
