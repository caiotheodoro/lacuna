"""scripts/study5_recompute.py: the sealed analysis of study 5 made again (D140).

The raw runs are a release asset and are not in a clone, so no test here makes the
analysis again unless `LACUNA_STUDY5_RAW_RUNS` names the archive. What is tested without
it: the comparison finds a difference that is planted and none that is not, the seal check
tells a sidecar from another file, and the committed artifact is about the sealed files
and the library estimator this tree has.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import clean_sidecars  # noqa: E402
import study5_recompute as rec  # noqa: E402

from lacuna.rig.manifest import tree_hash  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "rig" / "run"
ARTIFACT = rec.OUT
RAW = os.environ.get("LACUNA_STUDY5_RAW_RUNS")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def sealed() -> dict:
    return json.loads(rec.CONFIRM.read_text())


@pytest.fixture(scope="module")
def made() -> dict:
    return json.loads(ARTIFACT.read_text())


# The comparison ----------------------------------------------------------------------


def test_a_gap_between_two_ends_knows_infinity():
    assert rec._gap(3.0, 3.25) == 0.25
    assert rec._gap("inf", "inf") == 0
    assert rec._gap("inf", 3.0) == math.inf
    assert rec._gap(None, None) == 0 and rec._gap(None, 1.0) == math.inf


def test_the_sealed_analysis_is_identical_to_itself(sealed):
    got = rec.compare_analysis(sealed, copy.deepcopy(sealed))
    assert got["identical"] and not got["top_level_fields_differing"]
    assert got["runs_set_aside"]["identical"]
    assert got["run_fields_other_than_estimates"]["runs_differing_by_field"] == {}
    for row in got["estimates"].values():
        assert row["identical"] == row["same_ends_and_flags"] == row["runs"] == 386
        assert not row["differing_runs"] and not row["covers_changed"]
        assert set(row["largest_difference"].values()) == {0.0}
    assert all(c["identical"] for c in got["by_condition"].values())


def test_a_planted_difference_is_found_where_it_was_planted(sealed):
    again = copy.deepcopy(sealed)
    first, second, third = again["runs"][0], again["runs"][100], again["runs"][200]
    first["estimates"]["ll_sa_hom"]["hi"] += 0.5
    second["estimates"]["chapman_te"]["covers"] = not second["estimates"]["chapman_te"]["covers"]
    third["estimates"]["ll_bic"]["detail"]["bic"] += 1e-9
    third["tables"]["a"][3] += 1
    again["by_condition"]["s1"]["estimators"]["ll_sa_hom"]["covered"] -= 1
    again["runs_set_aside"].pop()
    got = rec.compare_analysis(sealed, again)
    assert not got["identical"]
    assert got["top_level_fields_differing"] == ["runs_set_aside"]
    assert not got["runs_set_aside"]["identical"]
    assert got["run_fields_other_than_estimates"]["runs_differing_by_field"] == {"tables": 1}
    est = got["estimates"]
    assert est["ll_sa_hom"]["same_ends_and_flags"] == 385
    assert est["ll_sa_hom"]["largest_difference"] == {"point": 0.0, "lo": 0.0, "hi": 0.5}
    assert [d["run"] for d in est["ll_sa_hom"]["differing_runs"]] == [first["run"]]
    assert est["chapman_te"]["covers_changed"] == [second["run"]]
    # A difference in `detail` alone is not identical and changes no end or flag.
    assert est["ll_bic"]["identical"] == 385 and est["ll_bic"]["same_ends_and_flags"] == 386
    assert est["union_count"]["identical"] == 386
    assert got["by_condition"]["s1"]["coverage_counts_differing"] == ["ll_sa_hom"]
    assert got["by_condition"]["s0"]["identical"]


def test_the_verdicts_are_compared_but_for_the_hash_of_the_analysis():
    sealed = json.loads(rec.VERDICTS.read_text())
    again = copy.deepcopy(sealed)
    again["analysis"]["sha256"] = "0" * 64
    assert rec.compare_verdicts(sealed, again)["identical"]
    again["primary"]["coverage"]["covered"] -= 1
    got = rec.compare_verdicts(sealed, again)
    assert not got["identical"] and got["fields_differing"] == ["primary"]
    assert got["sealed"]["P1_coverage"]["covered"] == got["again"]["P1_coverage"]["covered"] + 1


def test_the_library_is_compared_with_the_sealed_primary_and_scored_as_it_is(sealed):
    same = {r["run"]: r["estimates"]["ll_sa_hom"] for r in sealed["runs"]}
    got = rec.compare_library(sealed, same)
    assert got["same_ends_and_flags"] == got["runs"] == 386
    for c, block in got["coverage_by_condition"].items():
        assert block["library"] == block["registered"]
        want = sealed["by_condition"][c]["estimators"]["ll_sa_hom"]
        assert (block["registered"]["covered"], block["registered"]["runs"]) == (
            want["covered"],
            want["runs"],
        )
    # An interval moved off the truth is a run the library does not cover.
    moved = copy.deepcopy(same)
    run = next(r for r in sealed["runs"] if r["condition"] == "s1" and same[r["run"]]["covers"])
    moved[run["run"]] |= {"lo": run["actions"] + 1.0, "covers": False}
    got = rec.compare_library(sealed, moved)
    s1 = got["coverage_by_condition"]["s1"]
    assert s1["library"]["covered"] == s1["registered"]["covered"] - 1
    assert got["covers_changed"] == [run["run"]]


# The seal ----------------------------------------------------------------------------


def _copy(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / "runs" / name
    shutil.copytree(FIXTURE, folder)
    return folder


def test_a_sidecar_breaks_the_seal_as_extracted_and_not_without_it(tmp_path):
    folder = _copy(tmp_path, "s5-s0-000")
    seal = {"s5-s0-000": tree_hash(folder, [f for f in folder.rglob("*") if f.is_file()])}
    runs = tmp_path / "runs"
    clean = rec.seal_check(runs, seal)
    assert (clean["matching_as_extracted"], clean["matching_without_sidecars"]) == (1, 1)
    assert clean["sidecars_in_sealed_folders"] == 0

    real = next(f for f in sorted(folder.rglob("*.jsonl")))
    (real.parent / f"._{real.name}").write_bytes(clean_sidecars.APPLEDOUBLE + b"\0" * 216)
    got = rec.seal_check(runs, seal)
    assert (got["matching_as_extracted"], got["matching_without_sidecars"]) == (0, 1)
    assert got["sidecars_in_sealed_folders"] == 1 and not got["other_dot_underscore_files"]

    # A file named like a sidecar that is not one is part of the folder: no match.
    (real.parent / "._notes").write_text("not AppleDouble")
    got = rec.seal_check(runs, seal)
    assert (got["matching_as_extracted"], got["matching_without_sidecars"]) == (0, 0)
    assert got["other_dot_underscore_files"] == [str((real.parent / "._notes").relative_to(runs))]
    assert got["not_matching_without_sidecars"] == ["s5-s0-000"]

    assert rec.remove_sidecars(runs) == 1
    assert (real.parent / "._notes").exists() and real.exists()


def test_a_folder_the_seal_names_and_the_copy_lacks_is_missing_not_matching(tmp_path):
    _copy(tmp_path, "extra")
    got = rec.seal_check(tmp_path / "runs", {"s5-s0-000": "0" * 64})
    assert got["folders_missing"] == ["s5-s0-000"]
    assert got["folders_not_in_the_seal"] == ["extra"]
    assert got["matching_as_extracted"] == got["matching_without_sidecars"] == 0


def test_the_registered_scripts_are_the_registered_ones_and_the_lock_file_is_not():
    got = rec.registered_hashes()
    assert set(got) == {
        "scripts/rig_run.py",
        "scripts/study5_runs.py",
        "scripts/study5_lib.py",
        "scripts/study5_analysis.py",
        "scripts/study5_verdicts.py",
        "uv.lock",
    }
    assert all(v["same"] for k, v in got.items() if k.startswith("scripts/"))
    # D94: the lock file changed after the study. The artifact must not say otherwise.
    assert not got["uv.lock"]["same"]


# The committed artifact --------------------------------------------------------------


def test_the_artifact_says_it_is_post_hoc(made):
    assert made["note"] == rec.NOTE and "Post hoc" in made["note"] and "D140" in made["note"]


def test_the_artifact_is_about_the_sealed_files_of_this_tree(made):
    s = made["sealed"]
    assert s["analysis"]["sha256"] == _sha(rec.CONFIRM)
    assert s["verdicts"]["sha256"] == _sha(rec.VERDICTS) and s["verdicts"]["names_the_analysis"]
    assert s["seal"]["sha256"] == _sha(rec.SEAL)
    assert s["registered"]["sha256"] == _sha(rec.REGISTERED)
    assert made["registered_code"] == rec.registered_hashes()
    assert not made["made_at"]["dirty"]


def test_the_artifact_is_about_the_library_estimator_of_this_tree(made):
    # A change to the estimator the tool ships makes the comparison stale: run it again.
    for path, digest in made["library_estimator"]["sources"].items():
        assert digest == _sha(ROOT / path), path
    assert set(made["library_estimator"]["sources"]) == set(rec.LIBRARY_SOURCES)


def test_the_artifact_holds_the_deposit_to_the_seal(made):
    d = made["deposit"]
    assert d["archive"]["sha256"] == rec.ASSET_SHA256 and d["archive"]["same"]
    seal = json.loads(rec.SEAL.read_text())["runs"]
    a = d["against_the_seal"]
    assert a["sealed_runs"] == len(seal) == 420
    assert not a["folders_missing"] and not a["not_matching_without_sidecars"]
    assert a["matching_without_sidecars"] == 420
    assert d["after_removal_matching_as_extracted"] == 420
    # As extracted, a folder with a sidecar in it cannot match.
    assert a["matching_as_extracted"] <= 420 - min(1, a["sidecars_in_sealed_folders"])
    assert d["sidecars_removed_before_the_analysis"] >= a["sidecars_in_sealed_folders"]


def test_the_artifacts_counts_are_the_sealed_analysis_s(made, sealed):
    an = made["analysis_again"]
    assert an["scored_runs"] == {
        "sealed": len(sealed["runs"]),
        "again": len(sealed["runs"]),
        "same_names_in_the_same_order": True,
    }
    assert an["runs_set_aside"]["sealed"] == len(sealed["runs_set_aside"])
    names = sorted({n for r in sealed["runs"] for n in r["estimates"]})
    assert sorted(an["estimates"]) == names
    for name, row in an["estimates"].items():
        assert row["runs"] == 386, name
        assert row["identical"] <= row["same_ends_and_flags"] <= row["runs"]
        assert len(row["differing_runs"]) == row["runs"] - row["same_ends_and_flags"]
    if an["identical"]:
        assert all(r["identical"] == r["runs"] for r in an["estimates"].values())
        assert all(c["identical"] for c in an["by_condition"].values())
    lb = made["library_estimator"]
    assert lb["runs"] == 386
    assert len(lb["differing_runs"]) == lb["runs"] - lb["same_ends_and_flags"]
    for c, block in lb["coverage_by_condition"].items():
        want = sealed["by_condition"][c]["estimators"]["ll_sa_hom"]
        assert block["registered"]["covered"] == want["covered"]
        assert block["registered"]["runs"] == block["library"]["runs"] == want["runs"]


def test_a_verdict_said_to_be_identical_is_the_sealed_one(made):
    v = made["verdicts_again"]
    sealed = json.loads(rec.VERDICTS.read_text())
    assert v["sealed"] == rec.compare_verdicts(sealed, sealed)["sealed"]
    if v["identical"]:
        assert v["again"] == v["sealed"] and not v["fields_differing"]


def test_nothing_frozen_is_written_by_the_script():
    text = (ROOT / "scripts" / "study5_recompute.py").read_text()
    assert "write_text" in text and text.count("write_text") == 1
    assert rec.OUT.parent.name == "robustness"
    assert ROOT / "artifacts" / "study5" not in rec.OUT.parents


@pytest.mark.skipif(not RAW, reason="LACUNA_STUDY5_RAW_RUNS does not name the raw-run archive")
def test_the_artifact_is_what_the_script_writes_from_the_archive(tmp_path, made):
    out = tmp_path / "again.json"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "study5_recompute.py"), "--archive", RAW,
         "--work", str(tmp_path / "work"), "--jobs", str(os.cpu_count() or 1), "--out", str(out)],
        check=True,
        cwd=ROOT,
    )  # fmt: skip
    again = json.loads(out.read_text())
    # The machine and the tree that ran it are its own; the comparison is not.
    for key in ("deposit", "verdicts_again", "library_estimator", "sealed", "registered_code"):
        assert again[key] == made[key], key
    same = {k: v for k, v in again["analysis_again"].items() if k not in ("how", "jobs")}
    assert same == {k: v for k, v in made["analysis_again"].items() if k not in ("how", "jobs")}


# What the docs say of it --------------------------------------------------------------

NEHALEM = ROOT / "tests" / "fixtures" / "repro" / "study5_recompute_nehalem.json"


def _table(made: dict) -> list[str]:
    """The rows `docs/REPRODUCE.md` carries for one run of the script."""
    return [
        f"| `{name}` | {r['identical']} | {r['same_ends_and_flags']} | "
        f"{len(r['covers_changed'])} | {len(r['bounded_changed'])} |"
        for name, r in made["analysis_again"]["estimates"].items()
        if r["identical"] != r["runs"]
    ]


def test_the_readme_s_sentence_is_what_the_artifact_holds(made):
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "gave that run a finite interval" in readme
    row = made["analysis_again"]["estimates"]["ll_sa_hom"]
    assert [d["run"] for d in row["differing_runs"]] == ["s5-s0-021"]
    again = row["differing_runs"][0]["again"]
    assert again["bounded"] and again["hi"] != "inf" and not row["covers_changed"]
    # "The verdicts ... came out as sealed": the four readings and P1's counts, not the
    # control block, which holds the run above.
    v = made["verdicts_again"]
    assert v["fields_differing"] == ["control"]
    for key in ("P1", "P2", "Q3_P1", "Q3_P2", "P1_coverage", "P1_not_in_test_as_uncovered"):
        assert v["again"][key] == v["sealed"][key], key
    # "every ll_sa_hom interval of the stressed conditions": no differing run outside s0.
    assert {d["condition"] for d in row["differing_runs"]} == {"s0"}
    # "the fits beside it that choose a model did not all".
    assert made["analysis_again"]["estimates"]["ll_bic_boot"]["covers_changed"]
    assert not made["analysis_again"]["identical"]


def test_the_reproduction_doc_carries_each_run_s_rows(made):
    doc = (ROOT / "docs" / "REPRODUCE.md").read_text()
    other = json.loads(NEHALEM.read_text())
    assert other["machine"]["blas_kernel"] == "Nehalem" != made["machine"]["blas_kernel"]
    assert other["made_at"] == made["made_at"] and other["sealed"] == made["sealed"]
    for rows in (_table(made), _table(other)):
        assert rows
        for row in rows:
            assert row in doc, row
    a = made["deposit"]["against_the_seal"]
    assert (
        f"{a['matching_as_extracted']} of the {a['sealed_runs']} sealed folders match the "
        f"seal as extracted and {a['matching_without_sidecars']} match once the "
        f"{a['sidecars_in_sealed_folders']} AppleDouble sidecars" in " ".join(doc.split())
    )
