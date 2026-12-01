"""What the floor of the last two tables rests on (docs/DECISIONS.md D169).

D167 set the floor in `cheaper_canary` and under `study5_predictions`. Two things it left
unchecked are held here, each against a committed artifact:

- `study5_predictions`: its floor block is the registered analysis's aggregate. These tests
  count it again from the sealed per-run rows of `artifacts/study5/confirm.json`, with a
  Wilson interval computed here, and hold that the recomputation of Study 5 from the
  deposit (D140) gave the three floor estimates identically in every run under both
  kernels it was made on. No sealed file is written or read differently.
- `cheaper_canary`: its floor columns were drawn on one machine under one OpenBLAS kernel.
  `artifacts/floor/canary/kernels.json` holds the same draw under other kernels
  (`scripts/floor_rows_canary_kernels.py`); the tests read that record and do not run the
  battery.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from lacuna.floor import FLOOR

ROOT = Path(__file__).resolve().parents[1]
TEX = {f: "\\texttt{" + f.replace("_", "\\_") + "}" for f in FLOOR}
RECOMPUTED = (
    "artifacts/robustness/study5-recompute.json",
    "tests/fixtures/repro/study5_recompute_nehalem.json",
)


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def _wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval, written here and not imported from the sealed library."""
    p = k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


@pytest.fixture(scope="module")
def confirm():
    return _load("artifacts/study5/confirm.json")


@pytest.fixture(scope="module")
def floor_block():
    """The lower block of the predictions table: its head, and {row: the four figures}."""
    tex = (ROOT / "paper/tables/study5_predictions.tex").read_text().splitlines()
    head = next(i for i, x in enumerate(tex) if x.startswith("floor, on the same runs"))
    rows = {}
    for line in tex[head + 2 : head + 2 + len(FLOOR)]:
        cols = [c.strip() for c in line.rstrip("\\ ").split(" & ")]
        rows[cols[0]] = cols[1:]
    return tex[head], rows


def test_the_floor_under_the_predictions_is_a_count_of_the_sealed_runs(confirm, floor_block):
    """Counted here run by run, not read from the analysis's aggregate: covered and
    unbounded of the s1 runs, a Wilson interval computed in this file, covered of s0."""
    head, rows = floor_block
    by = {c: [r for r in confirm["runs"] if r["condition"] == c] for c in ("s0", "s1")}
    assert f"covered of {len(by['s1'])} in \\texttt{{s1}}" in head
    assert f"covered of {len(by['s0'])} in \\texttt{{s0}}" in head
    assert list(rows) == [TEX[f] for f in FLOOR]
    for f in FLOOR:
        s1 = [r["estimates"][f] for r in by["s1"]]
        s0 = [r["estimates"][f] for r in by["s0"]]
        covered = sum(e["covers"] for e in s1)
        lo, hi = _wilson(covered, len(s1))
        assert rows[TEX[f]] == [
            str(covered),
            f"{lo:.3f} to {hi:.3f}",
            str(sum(not e["bounded"] for e in s1)),
            str(sum(e["covers"] for e in s0)),
        ], f
    # none of the runs set aside is among those counted
    aside = {r["run"] for r in confirm["runs_set_aside"]}
    assert aside and not aside & {r["run"] for c in by.values() for r in c}


def test_each_sealed_floor_estimate_is_a_count_of_its_runs_tables(confirm):
    """In every scored run the three rows are arithmetic on the run's capture tables: what
    any witness saw, that count as a lower bound with no upper end, and the trace's own
    count. Nothing is fitted, so no solver or kernel has a say in them."""
    for r in confirm["runs"]:
        cells = [sum(t[i] for t in r["tables"].values()) for i in range(8)]
        union, n = sum(cells[1:]), r["actions"]
        assert cells[0] == 0 and union == r["union_count"] <= n, r["run"]
        e = r["estimates"]
        uc, ub, tt = e["union_count"], e["union_bound"], e["trust_trace"]
        assert uc["point"] == uc["lo"] == uc["hi"] == union and uc["bounded"], r["run"]
        assert ub["point"] == ub["lo"] == union and ub["hi"] == "inf", r["run"]
        assert not ub["bounded"] and ub["covers"] is True, r["run"]
        assert uc["covers"] is (union == n), r["run"]
        assert tt["point"] == tt["lo"] == tt["hi"] and tt["bounded"], r["run"]
        assert tt["point"] == sum(cells[i] for i in range(8) if i & 1), r["run"]
        assert tt["covers"] is (tt["point"] == n), r["run"]


@pytest.mark.parametrize("rel", RECOMPUTED)
def test_the_recomputation_from_the_deposit_gave_the_same_floor_in_every_run(confirm, rel):
    """D140's record, post hoc, on the default kernel and on Nehalem: fitted estimators
    moved in some runs, the three floor rows in none."""
    again = _load(rel)["analysis_again"]
    assert again["scored_runs"]["sealed"] == again["scored_runs"]["again"] == len(confirm["runs"])
    for f in FLOOR:
        e = again["estimates"][f]
        assert e["runs"] == e["identical"] == e["same_ends_and_flags"] == len(confirm["runs"]), f
        assert e["covers_changed"] == e["bounded_changed"] == e["differing_runs"] == [], f
    assert len({_load(r)["machine"]["blas_kernel"] for r in RECOMPUTED}) == 2
    # the contrast that makes this worth holding: a fitted method did move
    assert any(e["identical"] < e["runs"] for k, e in again["estimates"].items() if k not in FLOOR)
