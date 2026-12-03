"""`scripts/sim_ll_bic_extended.py`: the paired replay, on a few tables, and its artifact."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "sim_ll_bic_extended.json"


def _load():
    spec = importlib.util.spec_from_file_location(
        "sim_ll_bic_extended", ROOT / "scripts" / "sim_ll_bic_extended.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sim = _load()


def test_a_part_counts_every_table_once_and_is_reused(tmp_path):
    from lacuna.sim import SCENARIOS

    i = list(SCENARIOS).index("l0_independent")
    out = sim.one_scenario((i, "l0_independent", 6, 2026, str(tmp_path)))
    assert set(out) >= {"estimators", "first_500", "ll_bic_against_extended"}
    for cell, p in out["ll_bic_against_extended"].items():
        pairs = p["both_cover"] + p["only_ll_bic_covers"] + p["only_extended_covers"]
        assert pairs + p["neither_covers"] == 6, cell
    part = tmp_path / "l0_independent-2026-6.json"
    assert json.loads(part.read_text()) == out
    part.write_text(json.dumps({"reused": True}))
    assert sim.one_scenario((i, "l0_independent", 6, 2026, str(tmp_path))) == {"reused": True}


def test_the_first_tables_are_make_sims_tables(tmp_path):
    """Same generator, same order: `ll_bic` on these tables is `lacuna.coverage.sweep`'s."""
    import numpy as np

    from lacuna.coverage import run_once, summarise
    from lacuna.sim import SCENARIOS

    i = list(SCENARIOS).index("l0_siloed")
    out = sim.one_scenario((i, "l0_siloed", 5, 2026, str(tmp_path)))
    s = SCENARIOS["l0_siloed"]
    rng = np.random.default_rng([2026, i])
    rows: dict[str, list] = {}
    for _ in range(5):
        n_true, got = run_once(s, rng)
        for key, e in got.items():
            rows.setdefault(key, []).append((n_true, e))
    for key, v in rows.items():
        if key.startswith(("ll_bic@", "ll_independence@")):
            assert out["estimators"][key] == summarise(v), key


def test_the_artifact_is_post_hoc_and_agrees_with_make_sim_on_the_shared_tables():
    if not ARTIFACT.exists():
        pytest.skip("artifact not written")
    d = json.loads(ARTIFACT.read_text())
    assert d["post_hoc"] is True and d["decision"] == "D147"
    chk = d["check_against_sim_coverage"]
    assert chk["comparable"] and chk["cells"] > 0 and chk["cells_that_differ"] == []
    ref = json.loads((ROOT / "artifacts" / "sim_coverage.json").read_text())
    assert set(d["scenarios"]) == set(ref["scenarios"])
