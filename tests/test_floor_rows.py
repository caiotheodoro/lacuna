"""The floor drawn again on a battery's own replicates (docs/DECISIONS.md D144).

`scripts/floor_rows.py` runs a robustness battery with its methods replaced by a stand-in
and keeps `trust_trace`, `union_count` and `union_bound`. These tests hold what makes
those rows the battery's and not a new draw's: the stand-in moves no random number, a cell
that does not match the stored artifact is not written, and the stored files still agree
with the artifacts they shadow. No battery is run here; the stored rows are checked.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

from lacuna.floor import FLOOR
from lacuna.thinning import HELDOUT

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _script(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def fr():
    return _script("floor_rows")


@pytest.fixture(scope="module")
def frb():
    return _script("floor_rows_bypass")


@pytest.fixture(scope="module")
def every(fr):
    return {p.stem: json.loads(p.read_text()) for p in sorted(fr.OUT.glob("*.json"))}


@pytest.fixture(scope="module")
def stored(fr, every):
    return {k: v for k, v in every.items() if k in fr.BATTERIES}


def test_every_battery_has_its_rows_and_they_agree_with_the_source(fr, frb, every, stored):
    # D144 drew eleven; D151 drew the ones D144 left, with the scripts and the check of D144.
    assert set(every) <= set(fr.BATTERIES) | set(frb.ANALYSES)
    assert len(stored) >= 8 and len(every) - len(stored) >= 3
    assert fr.check() == []
    assert frb.check() == []
    for name, doc in every.items():
        d = doc["draw_check"]
        assert doc["post_hoc"] is True and doc["decision"] == "D144"
        assert d["mismatched"] == 0 and d["cells"] == d["cells_in_source"] > 0, name
        assert d["stored_method_blocks_matched"] >= d["cells"], name
        assert d["cells"] == sum(1 for _ in fr.cells(doc["rows"])), name
        rel = fr.BATTERIES[name][1] if name in fr.BATTERIES else f"robustness/{name}.json"
        assert doc["source"] == f"artifacts/{rel}"


def test_the_bypass_rows_are_floors_and_their_union_count_is_the_stored_one(fr, frb, every):
    """The analyses store `union_count`; the row drawn again is that block, field for
    field, in every cell, which is what makes the two rows beside it the same draw's."""
    n = 0
    for name in sorted(set(frb.ANALYSES) & set(every)):
        src = json.loads((fr.ART / "robustness" / f"{name}.json").read_text())
        have = dict(fr.cells(every[name]["rows"]))
        for path, _, kept in frb.plan(name, src):
            c = have[path]
            n += 1
            assert c["union_count"] == kept["estimators"]["union_count"], (name, path)
            assert c["draw"]["hidden"] == kept["mean_hidden"], (name, path)
            assert c["union_bound"]["unbounded_rate"] == 1.0, (name, path)
            assert c["union_bound"]["coverage"] >= c["union_count"]["coverage"], (name, path)
            assert c["trust_trace"]["bias"] <= c["union_count"]["bias"], (name, path)
            assert all(c[f]["detects_gap"] == 0.0 for f in FLOOR), (name, path)
    assert n > 0


def test_a_bypass_cell_that_is_not_the_stored_draw_is_told_apart(fr, frb, every):
    name = "bypass-analysis-confirm"
    src = json.loads((fr.ART / "robustness" / f"{name}.json").read_text())
    path, _, kept = frb.plan(name, src)[0]
    c = dict(fr.cells(every[name]["rows"]))[path]
    assert frb.differs(c, kept) == {}
    moved = json.loads(json.dumps(kept))
    moved["estimators"]["union_count"]["bias"] += 0.01
    assert set(frb.differs(c, moved)) == {"union_count"}
    moved = {**kept, "mean_hidden": kept["mean_hidden"] + 0.01}
    assert set(frb.differs(c, moved)) == {"mean_hidden"}


def test_the_bypass_stand_in_moves_no_draw(frb):
    """`n` and each arm's union of every replicate are the same under the real
    `estimate_all` and under the one that returns the floor."""
    import bypass_analysis as ba

    cfg = ba.CONFIGS[0]
    real = ba.run_seed("confirm", cfg, 98000, 3, names=("union_count",))
    (_, _, name), shadow = frb._job(("cells", "confirm", None, cfg.name, 98000, 3))
    assert name == cfg.name and ba.estimate_all is not frb.floor_all
    assert [(r["n"], r["union"]) for r in real] == [(r["n"], r["union"]) for r in shadow]
    for a, b in zip(real, shadow, strict=True):
        for arm in ba.ARMS:
            assert set(b["est"][arm]) == set(FLOOR)
            assert b["est"][arm]["union_count"] == a["est"][arm]["union_count"]
            assert b["est"][arm]["trust_trace"].point <= a["union"][arm]


def test_the_rows_are_floors(fr, stored):
    """What a floor is, in every stored cell: the bound never has an upper end, none of the
    three puts its lower end above the union, the union's error is minus what was hidden,
    and the trace alone never counts more than the union does."""
    n = 0
    for name, doc in stored.items():
        for path, c in fr.cells(doc["rows"]):
            n += 1
            where = (name, path)
            assert c["union_bound"]["unbounded_rate"] == 1.0, where
            assert c["union_count"]["unbounded_rate"] == 0.0, where
            assert c["union_bound"]["coverage"] >= c["union_count"]["coverage"], where
            for f in FLOOR:
                assert c[f]["detects_gap"] == 0.0, where
                assert c[f]["reps"] == c["draw"]["reps"], where
                assert c[f]["hidden"] == c["draw"]["hidden"], where
            assert c["union_count"]["bias"] == -c["draw"]["hidden"], where
            assert c["trust_trace"]["bias"] <= c["union_count"]["bias"], where
    assert n == sum(d["draw_check"]["cells"] for d in stored.values())


def test_the_stand_in_moves_no_draw(fr):
    """The premise of the whole file: a battery's replicates are the same whether the real
    methods or the stand-in are scored. `n` and `union` of every replicate, for per-record
    loss and for a thinner that draws its own numbers."""
    import replay
    from burst_loss import burst_thinner
    from thin_episodes import load

    eps = load("confirm")
    cfg = next(c for c in HELDOUT if c.name == "fin_mid")
    cases = (
        {"cfg": cfg, "linkage": "signature"},
        {"cfg": None, "linkage": "oracle", "thinner": burst_thinner(3, True, "financial")},
    )
    for case in cases:
        kw = {k: v for k, v in case.items() if k == "thinner"}
        real = replay.replicates(
            eps, case["cfg"], case["linkage"], 4, 123, ("ll_independence",), **kw
        )
        keep = dict(replay.ESTIMATORS)
        try:
            for k in replay.ESTIMATORS:
                replay.ESTIMATORS[k] = fr.stand_in
            shadow = replay.replicates(
                eps, case["cfg"], case["linkage"], 4, 123, ("ll_independence", "ll_bic"), **kw
            )
        finally:
            replay.ESTIMATORS.update(keep)
        assert [(r["n"], r["union"]) for r in real] == [(r["n"], r["union"]) for r in shadow]
        for r in shadow:
            fl = r["ll_bic"].detail["__floor__"]
            assert fl == r["ll_independence"].detail["__floor__"]
            assert fl["union_count"].point == r["union"] == fl["union_bound"].lo
            assert math.isinf(fl["union_bound"].hi)
            assert fl["trust_trace"].point <= r["union"]
        s = fr.shadow_summarise(shadow, "ll_bic")
        assert s["__draw__"] == {
            k: replay.summarise(real, "ll_independence")[k] for k in ("reps", "hidden")
        }
        assert set(s["__floor__"]) == set(FLOOR)
    assert replay.ESTIMATORS == keep


def _block(draw: dict) -> dict:
    row = {"reps": draw["reps"], "hidden": draw["hidden"], "coverage": 1.0}
    return {**row, "__draw__": dict(draw), "__floor__": {f: dict(row) for f in FLOOR}}


def test_a_cell_that_is_not_the_stored_draw_is_not_written(fr):
    draw = {"reps": 100, "hidden": 3.25}
    sh = {"seed": 7, "cells": {"a": {"run": "x", "m1": _block(draw), "m2": _block(draw)}}}
    stored_ok = {"reps": 100, "hidden": 3.25, "coverage": 0.9}
    src = {"seed": 7, "cells": {"a": {"run": "x", "m1": stored_ok, "m2": stored_ok}}}
    log = {"cells": 0, "blocks_checked": 0, "mismatch": [], "not_kept": []}
    out = fr.mirror(sh, src, "", log)
    assert log == {"cells": 1, "blocks_checked": 2, "mismatch": [], "not_kept": []}
    cell = out["cells"]["a"]
    assert set(cell) == {"run", *FLOOR, "draw"} and out["seed"] == 7
    assert cell["draw"]["stored_method_blocks_matched"] == ["m1", "m2"]
    assert next(fr.cells(out))[0] == ("cells", "a")

    for wrong in ({"reps": 100, "hidden": 3.26}, {"reps": 99, "hidden": 3.25}):
        bad = json.loads(json.dumps(src))
        bad["cells"]["a"]["m2"].update(wrong)
        log = {"cells": 0, "blocks_checked": 0, "mismatch": [], "not_kept": []}
        out = fr.mirror(sh, bad, "", log)
        assert "cells" not in out and log["cells"] == 0
        assert [m["cell"] for m in log["mismatch"]] == ["/cells/a"]

    # A cell the stored artifact does not have is a mismatch, not a new row.
    log = {"cells": 0, "blocks_checked": 0, "mismatch": [], "not_kept": []}
    assert "cells" not in fr.mirror(sh, {"seed": 7, "cells": {}}, "", log)
    assert log["mismatch"][0]["stored"] == "no method block"

    # What depends on the methods (a value the stored run does not have) is dropped.
    log = {"cells": 0, "blocks_checked": 0, "mismatch": [], "not_kept": []}
    out = fr.mirror({**sh, "mean_phi": 1.0}, {**src, "mean_phi": 2.4}, "", log)
    assert "mean_phi" not in out and log["not_kept"] == ["/mean_phi"]


def test_check_fails_when_the_source_changes(fr, monkeypatch, tmp_path):
    name = "burst-loss"
    art = tmp_path / "artifacts"
    (art / "robustness").mkdir(parents=True)
    (art / "floor" / "rows").mkdir(parents=True)
    src = json.loads((fr.ART / fr.BATTERIES[name][1]).read_text())
    rows = (fr.OUT / f"{name}.json").read_text()
    (art / "floor" / "rows" / f"{name}.json").write_text(rows)
    monkeypatch.setattr(fr, "ART", art)
    monkeypatch.setattr(fr, "OUT", art / "floor" / "rows")
    (art / fr.BATTERIES[name][1]).write_text(json.dumps(src, indent=2) + "\n")
    assert fr.check() == []
    first = next(iter(src["cells"].values()))
    first["ll_bic"]["hidden"] += 1
    (art / fr.BATTERIES[name][1]).write_text(json.dumps(src, indent=2) + "\n")
    assert any("changed since" in b for b in fr.check())


# --- the tables ---------------------------------------------------------------------


def test_a_table_prints_the_floor_of_the_cells_it_read_and_no_other(fr, stored):
    pt = _script("paper_tables")
    pt._READ.clear()
    d = pt.load("robustness/burst-loss.json")
    assert d["p_drop"] == 0.5  # reading what is not a cell asks for no floor
    assert pt.floor_block() == ([], "")
    keys = ("confirm/financial/joint/w3", "transfer/full/indep/w12")
    for k in keys:
        assert d["cells"][k]["ll_bic"]["coverage"] is not None
    lines, note = pt.floor_block()
    body = [x for x in lines if x.startswith("\\texttt{")]
    assert len(body) == len(keys)
    for k, line in zip(keys, body, strict=True):
        c = stored["burst-loss"]["rows"]["cells"][k]
        want = [f"{c[f]['coverage']:.3f}" for f in FLOOR] + [f"{c['draw']['hidden']:.1f}"]
        assert line.replace(" \\\\", "").split(" & ")[2:] == want
        assert k.replace("_", "\\_") in line
    assert "artifacts/floor/rows/burst-loss.json" in note and "D144" in note
    assert pt.floor_block() == ([], "")  # and the next table starts with nothing read


def test_many_cells_are_set_as_ranges_over_groups(fr, stored):
    pt = _script("paper_tables")
    pt._READ.clear()
    d = pt.load("robustness/burst-loss.json")
    for c in d["cells"].values():
        assert c["ll_bic"]
    lines, _ = pt.floor_block()
    body = [x.replace(" \\\\", "").split(" & ") for x in lines if x.startswith("\\texttt{")]
    assert 1 < len(body) <= pt.FLOOR_BLOCK_ROWS
    cells = stored["burst-loss"]["rows"]["cells"]
    assert sum(int(r[1]) for r in body) == len(cells)
    for r in body:
        group = r[0].removeprefix("\\texttt{").removesuffix("}").replace("\\_", "_")
        mine = [c for k, c in cells.items() if k.startswith(group + "/")]
        assert len(mine) == int(r[1])
        lo = min(c["union_count"]["coverage"] for c in mine)
        hi = max(c["union_count"]["coverage"] for c in mine)
        assert r[3] in (f"{lo:.3f}", f"{lo:.3f}--{hi:.3f}")


def test_the_committed_tables_carry_the_block(fr):
    """Each table whose function reads a cell of a battery with drawn rows names the three
    floor rows and the rows file; scripts/paper_tables.py writes it (tests/test_paper.py
    holds the committed tables to the script's output)."""
    for name in ("bursts", "controls", "falsegap", "mnar_dose", "bypass_short"):
        text = (ROOT / "paper" / "tables" / f"{name}.tex").read_text()
        assert "cells read above" in text and "artifacts/floor/rows/" in text, name
        for f in FLOOR:
            assert f.replace("_", "\\_") in text, (name, f)
