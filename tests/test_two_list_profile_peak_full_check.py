"""scripts/two_list_profile_peak_full_check.py: D234's whole check as one command (D252)."""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import two_list_profile_peak_full_check as fc  # noqa: E402

TIME = """the cause
D183: built again with the corrected listing
\tCommand being timed: "python x.py"
\tUser time (seconds): 12.50
\tSystem time (seconds): 1.25
\tPercent of CPU this job got: 99%
\tMaximum resident set size (kbytes): 2048
\tExit status: 0
"""


@pytest.fixture(scope="module")
def rec() -> dict:
    if not fc.OUT.is_file():
        pytest.skip("no record of a whole run is on file")
    return json.loads(fc.OUT.read_text())


def test_the_part_on_file_says_what_the_entry_says_and_claims_no_pass():
    part = json.loads(fc.PARTIAL.read_text())
    assert "passed" not in json.dumps(part) and "had not ended" in part["note"]
    fig, tab = part["figures"], part["tables"]
    assert fig["worlds"] > 0 and fig["figures"] >= fig["worlds"]
    assert fig["d233s_listed_coverage_is_not_the_file"] == 0
    assert all(n == 0 for n in fig["past_the_tolerance"].values())
    assert all(gap <= fc.TOL for gap in fig["furthest_apart"].values())
    assert fig["figures_only_one_of_them_moves"] == 0
    assert fig["figures_the_rebuilt_d183_puts_higher"] == 0
    assert tab["counts_both_give"] and tab["counts_that_differ"] == 0
    assert tab["furthest_tops_that_differ"] == 0
    # the tables' part needs no rebuilt record: computed again while the two records stand
    audit, d233 = (json.loads((ROOT / p).read_text()) for p in (fc.AUDIT, fc.D233))
    if part["pinned"][fc.D233] == fc.sha256(ROOT / fc.D233):
        assert fc.counts_part(d233, audit) == tab


def test_the_record_and_the_page_are_held(rec):
    problems, moved = fc.check(rec)
    assert problems == []
    # A record of an earlier tree is said, not hidden: the files named are the ones that moved.
    assert moved == fc.moved_since(rec)


def test_the_rebuilt_records_come_back_from_the_files_and_the_leaves(rec, tmp_path):
    if fc.moved_since(rec):
        pytest.skip("a pinned file moved since the run: the leaves are of the files it read")
    leaves = json.loads(fc.LEAVES.read_text())
    assert "Not records" in leaves["note"] and "Nothing is adopted" in leaves["note"]
    assert fc.from_leaves(leaves, tmp_path) == []
    for key in fc.KEYS:
        r, said = leaves["records"][key], rec["rebuilt"][key]
        assert fc.sha256(tmp_path / f"{key}.json") == r["rebuilt_sha256"] == said["sha256"]
        assert said["given_back_by_the_file_and_the_leaves"] is True
        assert len(r["leaves_that_differ"]) == said["leaves_that_are_not_the_files"]
        # the only change of shape is a list of the file that the rebuilt record has empty
        emptied = [path for path, v in r["leaves_only_rebuilt"]]
        assert all(v == [] for _, v in r["leaves_only_rebuilt"])
        assert all(any(g[: len(e)] == e for e in emptied) for g in r["leaves_only_on_file"])
        assert (
            len(r["leaves_only_on_file"])
            == said["leaves_of_the_file_under_a_list_the_rebuilt_record_has_empty"]
        )
        assert all(not fc._same(a, b) for _, a, b in r["leaves_that_differ"])
    # held with the folder as with the leaves
    assert fc.check(rec, tmp_path) == ([], [])


def test_a_leaf_that_is_not_the_runs_is_caught(rec, tmp_path, monkeypatch):
    if fc.moved_since(rec):
        pytest.skip("a pinned file moved since the run: the leaves are of the files it read")
    leaves = json.loads(fc.LEAVES.read_text())
    key = next(k for k in fc.KEYS if leaves["records"][k]["leaves_that_differ"])
    leaf = leaves["records"][key]["leaves_that_differ"][0]
    leaf[2] = leaf[1]  # the file's value put back
    assert fc.from_leaves(leaves, tmp_path) == [key]
    bent = tmp_path / "leaves.json"
    bent.write_text(json.dumps(leaves))
    monkeypatch.setattr(fc, "LEAVES", bent)
    problems, _ = fc.check(rec)
    assert any("do not give back" in p for p in problems)


def test_a_change_of_shape_that_is_not_an_emptied_list_is_not_given_back(rec, tmp_path):
    if fc.moved_since(rec):
        pytest.skip("a pinned file moved since the run: the leaves are of the files it read")
    leaves = json.loads(fc.LEAVES.read_text())
    leaves["records"]["D183"]["leaves_only_on_file"].append(["no", "such", "leaf"])
    assert fc.from_leaves(leaves, tmp_path) == ["D183"]
    leaves = json.loads(fc.LEAVES.read_text())
    leaves["records"]["D183"]["leaves_only_rebuilt"].append([["a", "new", "leaf"], 1.0])
    assert fc.from_leaves(leaves, tmp_path) == ["D183"]


def test_leaves_are_every_leaf_and_types_count():
    d = {"a": [1, {"b": 2.0}], "c": {}, "d": []}
    assert dict(fc._flat(d)) == {("a", 0): 1, ("a", 1, "b"): 2.0, ("c",): {}, ("d",): []}
    assert fc._same(1.0, 1.0) and not fc._same(1, 1.0) and not fc._same(True, 1)


def test_the_earlier_run_is_held_to_this_one_and_not_counted_as_a_run(rec):
    early = rec["earlier_run"]
    part = json.loads(fc.PARTIAL.read_text())
    assert early["its_rebuilt_d183_sha256"] == part["rebuilt_d183_sha256"]
    assert early["the_same_bytes_as_this_runs"] == (
        part["rebuilt_d183_sha256"] == rec["rebuilt"]["D183"]["sha256"]
    )
    assert early["its_figures_are_this_runs"] == (
        part["figures"] == rec["d233_against_d234"]["figures"]
    )
    assert "not two runs of the check" in fc.PAGE.read_text()
    assert rec["run"]["machine"].endswith("one run")


def test_the_run_is_one_command_in_one_process_and_says_how_it_ended(rec):
    run = rec["run"]
    assert re.fullmatch(r"[0-9a-f]{40}", run["commit"])
    assert run["processes"] == 1 and run["make_target"] == fc.TARGET
    assert "--reuse" not in run["command"] and "--quick" not in run["command"]
    assert run["passed"] == (run["exit_status"] == 0 and run["last_line"] == fc.LAST_LINE)
    assert run["exit_status"] == run["processor"]["exit_status_time_saw"]
    assert run["started_utc"] < run["ended_utc"]
    assert all(
        re.fullmatch(r"[0-9a-f]{64}", run[k]) for k in ("output_sha256", "error_output_sha256")
    )
    assert run["records_the_run_said_it_built"] == list(fc.KEYS)
    # the last line is the one the audit's script prints when every part compared equal
    assert fc.LAST_LINE in (ROOT / fc.AUDIT_SCRIPT).read_text()


def test_what_the_record_says_of_this_run(rec):
    assert rec["run"]["passed"] is True
    for key in fc.KEYS:
        assert rec["rebuilt"][key]["compared_again_it_gives_the_audits_block"] is True, key
    fig = rec["d233_against_d234"]["figures"]
    assert fig["worlds"] > 0 and fig["figures"] >= fig["worlds"]
    assert fig["d233s_listed_coverage_is_not_the_file"] == 0
    assert all(n == 0 for n in fig["past_the_tolerance"].values())
    assert all(gap <= fc.TOL for gap in fig["furthest_apart"].values())
    assert fig["figures_only_one_of_them_moves"] == 0
    assert fig["figures_the_rebuilt_d183_puts_higher"] == 0
    tab = rec["d233_against_d234"]["tables"]
    assert tab["counts_both_give"] and tab["counts_that_differ"] == 0
    assert tab["furthest_top_both_give"] and tab["furthest_tops_that_differ"] == 0
    lib = tab["library_verdicts_against_the_corrected_listing"]
    assert lib["d233"] == 0 and lib["d234"] == 0 and lib["d233_asked"] and lib["d234_asked"]


def test_the_record_pins_what_the_audit_pins_and_the_two_audits(rec):
    audit = json.loads((ROOT / fc.AUDIT).read_text())
    assert set(rec["pinned"]) == {fc.AUDIT, fc.AUDIT_SCRIPT, fc.AUDIT_PAGE, fc.D233} | set(
        audit["pinned"]
    )
    # scripts/sim_gate_owner_package.py lists every record of this folder that has `pins`
    # on a file of src/ as a holder of that file; this record is not one of its holders.
    assert "pins" not in rec


def test_a_moved_file_is_named_and_fails_only_when_asked(rec, tmp_path, monkeypatch, capsys):
    d = copy.deepcopy(rec)
    d["pinned"][fc.D233] = "0" * 64
    assert fc.moved_since(d) == [fc.D233]
    out = tmp_path / "r.json"
    out.write_text(json.dumps(d))
    monkeypatch.setattr(sys, "argv", ["x", "--check", "--out", str(out)])
    assert fc.main() == 0
    assert "of an earlier tree" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["x", "--check", "--require-current", "--out", str(out)])
    assert fc.main() == 1


def test_a_page_that_is_not_the_records_is_a_problem(rec):
    d = copy.deepcopy(rec)
    d["run"]["exit_status"] = 1
    problems, _ = fc.check(d)
    assert any("page" in p for p in problems) and any("passed" in p for p in problems)
    assert "did not pass" in fc.page(d | {"run": d["run"] | {"passed": False}})


def test_time_is_read_from_what_time_printed():
    t = fc.parse_time(TIME)
    assert t == {
        "user_seconds": 12.5,
        "system_seconds": 1.25,
        "share_of_one_processor": "99%",
        "largest_resident_set_kb": 2048,
        "exit_status_time_saw": 0,
    }
    with pytest.raises(SystemExit):
        fc.parse_time("no such lines")


def _world(listed, corrected):
    return {
        "listed_coverage": listed,
        "coverage": corrected,
        "ends_below_the_true_count": 0.0,
        "starts_above_the_true_count": 0.0,
    }


def test_a_figure_the_two_audits_give_otherwise_is_counted():
    d233 = {
        "study5": [],
        "sim_anchor": [],
        "curve": {"rows": [{"n": 10, "ll_sa_hom": _world(0.9, 0.8)}]},
        "grid": {"rows": [{"n": 20, "p_logs": 0.5, "p_state": 0.2, "anchor_g1": _world(0.7, 0.7)}]},
    }

    def d183(curve, grid):
        cell = {"ends_below_the_true_count": 0.0, "starts_above_the_true_count": 0.0}
        return {
            "study5": {"exact": {"phi_1": {"phi": 1.0}, "phi_median": {"phi": 1.5}}},
            "sim_anchor": [],
            "curve": {"rows": [{"n": 10, "ll_sa_hom": cell | {"coverage": curve}}]},
            "grid": {
                "rows": [
                    {"n": 20, "p_logs": 0.5, "p_state": 0.2, "anchor_g1": cell | {"coverage": grid}}
                ]
            },
        }

    same = fc.figures_part(d233, d183(0.9, 0.7), d183(0.8, 0.7))
    assert same["worlds"] == 2 and same["figures"] == 2
    assert same["past_the_tolerance"]["coverage"] == 0
    assert same["figures_d233_moves"] == same["figures_the_rebuilt_d183_moves"] == 1
    assert same["figures_only_one_of_them_moves"] == 0
    other = fc.figures_part(d233, d183(0.9, 0.7), d183(0.9, 0.71))
    assert other["past_the_tolerance"]["coverage"] == 2
    assert other["figures_only_one_of_them_moves"] == 2
    assert other["figures_the_rebuilt_d183_puts_higher"] == 1
    assert (
        fc.figures_part(d233, d183(0.91, 0.7), d183(0.8, 0.7))[
            "d233s_listed_coverage_is_not_the_file"
        ]
        == 1
    )


def test_a_count_the_two_audits_give_otherwise_is_counted():
    audit = json.loads((ROOT / fc.AUDIT).read_text())
    d233 = json.loads((ROOT / fc.D233).read_text())
    base = fc.counts_part(d233, audit)
    bent = copy.deepcopy(d233)
    n, phi = base["counts_both_give"][0]["n"], base["counts_both_give"][0]["phi"]
    next(c for c in bent["counts"] if (c["n"], c["phi"]) == (n, phi))[
        "tables_the_true_top_moves"
    ] += 1
    assert fc.counts_part(bent, audit)["counts_that_differ"] == base["counts_that_differ"] + 1


def test_the_target_is_in_the_makefile():
    make = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    assert "two-list-profile-peak-full-check" in phony
    assert "\ntwo-list-profile-peak-full-check:" in make


def test_the_page_names_its_decision_and_its_commit(rec):
    text = fc.PAGE.read_text()
    assert fc.DECISION in text and "Post hoc" in text and "Nothing is adopted" in text
    assert rec["run"]["commit"] in text
