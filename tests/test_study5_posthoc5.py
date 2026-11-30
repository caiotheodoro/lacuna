"""scripts/study5_posthoc5.py: the registered interval beside placebos of its width (D129)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_posthoc5 as post  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-posthoc5.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
SAME = "placebo_union_plus_the_run_s_registered_width"
FIT = "placebo_union_plus_a_constant_fitted_to_the_true_counts"


def _run(actions: int, union: int, lo: float, hi: float, bounded: bool = True) -> dict:
    e = {"lo": lo, "hi": hi, "bounded": bounded}
    return {
        "condition": "s1",
        "actions": actions,
        "union_count": union,
        "estimates": {"ll_sa_hom": e, "chapman_te": e},
    }


def test_the_interval_score_is_the_width_plus_forty_times_the_distance_outside():
    assert post.interval_score(10, 20, 15) == 10
    assert post.interval_score(10, 20, 22) == 10 + 40 * 2
    assert post.interval_score(10, 20, 7) == 10 + 40 * 3
    assert post.interval_score(10, 20, 20) == 10  # the ends are inside, as the rule counts


def test_the_placebo_starts_at_the_union_and_has_the_registered_width():
    runs = [
        _run(100, union=90, lo=95, hi=105),  # both hold it: placebo is [90, 100]
        _run(100, union=80, lo=95, hi=105),  # placebo [80, 90] ends below the truth
        _run(100, union=99, lo=101, hi=111),  # registered starts above; placebo [99, 109]
        _run(100, union=100, lo=100, hi=100),  # nothing hidden, width 0: both hold it
    ]
    c = post.condition(runs)
    reg, same = c["registered_interval"], c[SAME]
    assert (reg["covered"], same["covered"]) == (3, 3)
    assert same["interval_ends_below_the_true_count"] == 1
    assert same["interval_starts_above_the_true_count"] == 0
    assert reg["interval_starts_above_the_true_count"] == 1
    assert same["against_the_registered_interval"] == {
        "both_cover": 2,
        "registered_only": 1,
        "placebo_only": 1,
        "neither": 0,
    }
    assert same["width"] == reg["width"]
    assert reg["lower_end_above_the_union_count"] == 3
    assert reg["lower_end_is_the_union_count"] == 1
    assert c["actions_in_no_log"]["runs_with_any"] == 3
    # 10 + 10 + 10 + 40 * 1 + 0 over four runs, and 10 + (10 + 40 * 10) + 10 + 0.
    assert reg["mean_interval_score"] == 17.5
    assert same["mean_interval_score"] == 107.5


def test_the_fitted_length_is_the_shortest_that_holds_as_many_runs():
    assert post.smallest_constant([0, 3, 9, 40], 3) == 9
    hidden = [0, 3, 9, 40]
    for target in range(1, 5):
        c = post.smallest_constant(hidden, target)
        assert sum(h <= c for h in hidden) >= target
        assert sum(h <= c - 1 for h in hidden) < target


def test_a_placebo_is_never_built_on_an_interval_with_no_upper_end():
    runs = [_run(100, union=90, lo=95, hi=float("inf"), bounded=False)]
    try:
        post.condition(runs)
    except SystemExit as e:
        assert "unbounded" in str(e)
    else:
        raise AssertionError("an unbounded interval was given a width")


def test_the_artifact_says_it_is_post_hoc_and_is_what_the_script_writes(tmp_path):
    confirm = json.loads(CONFIRM.read_text())
    post.main(["--out", str(tmp_path / "p.json")])
    made = json.loads((tmp_path / "p.json").read_text())
    assert made == json.loads(json.dumps(post.summarise(confirm)))
    assert made["note"].startswith("Post hoc") and "no registered criterion" in made["note"]
    assert made["post_hoc"] is True
    assert json.loads(ARTIFACT.read_text()) == made


def test_the_registered_counts_it_restates_are_the_sealed_ones():
    """Nothing registered is recomputed differently: the registered interval's coverage
    here is the verdict artifact's, per condition, and the runs are those in the test."""
    made = json.loads(ARTIFACT.read_text())
    confirm = json.loads(CONFIRM.read_text())
    for c in post.CONDITIONS:
        sealed = confirm["by_condition"][c]["estimators"][post.PRIMARY]
        reg = made["by_condition"][c]["registered_interval"]
        assert (reg["runs"], reg["covered"]) == (sealed["runs"], sealed["covered"])
        assert reg["wilson_lo"] == round(lib.wilson(sealed["covered"], sealed["runs"])[0], 4)
    s1 = made["by_condition"]["s1"]
    assert s1[FIT]["covered"] >= s1["registered_interval"]["covered"]
    assert s1[FIT]["fitted_to_the_true_counts"] is True


def test_the_placebo_is_recounted_from_the_runs_with_no_help_from_the_script():
    """An independent count, straight from the per-run rows of the sealed analysis."""
    confirm = json.loads(CONFIRM.read_text())
    made = json.loads(ARTIFACT.read_text())
    for c in post.CONDITIONS:
        held = above = 0
        for r in confirm["runs"]:
            if r["condition"] != c:
                continue
            e = r["estimates"][post.PRIMARY]
            width = e["hi"] - e["lo"]
            held += r["union_count"] <= r["actions"] <= r["union_count"] + width
            above += e["lo"] > r["union_count"]
        assert made["by_condition"][c][SAME]["covered"] == held
        assert made["by_condition"][c]["registered_interval"][
            "lower_end_above_the_union_count"
        ] == (above)


def test_the_script_reads_the_sealed_analysis_and_writes_nothing_else():
    source = (ROOT / "scripts" / "study5_posthoc5.py").read_text()
    assert "write_text" in source and source.count("write_text") == 1
    assert "artifacts/rig" not in source and "RUNS_DIR" not in source
    sealed = (
        "scripts/study5_lib.py",
        "scripts/study5_posthoc3.py",
        "artifacts/study5/confirm.json",
    )
    changed = subprocess.run(
        ["git", "status", "--porcelain", "--", *sealed],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert not changed, f"sealed files differ from the commit: {changed}"


def test_the_placebo_is_written_outside_the_sealed_directory():
    """D130: `artifacts/study5/` holds what the frozen manifest records and nothing else."""
    sealed_dir = ROOT / "artifacts" / "study5"
    assert sealed_dir not in post.OUT.parents
    assert post.OUT == ARTIFACT and ARTIFACT.is_file()
    assert not (sealed_dir / "posthoc5.json").exists()
    recorded = json.loads((ROOT / "tests" / "fixtures" / "frozen-sha256.json").read_text())[
        "sha256"
    ]
    assert recorded, "the frozen manifest records no file"
    assert not any("posthoc5" in rel for rel in recorded)
    tracked = subprocess.run(
        ["git", "ls-files", "--", "artifacts/study5"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert tracked, "git lists no file under artifacts/study5"
    unrecorded = sorted(set(tracked) - set(recorded))
    assert unrecorded == [], f"under the sealed directory and not in the manifest: {unrecorded}"
    assert sorted(r for r in recorded if r.startswith("artifacts/study5/")) == sorted(tracked)
