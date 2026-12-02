"""scripts/study5_posthoc6.py: without the end state, where each relay has its own outage (D133)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lib as lib  # noqa: E402
import study5_posthoc6 as post  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "robustness" / "study5-posthoc6.json"
CONFIRM = ROOT / "artifacts" / "study5" / "confirm.json"
ALONE = "without_the_end_state"


def _ev(at: float, action: str, service: str) -> dict:
    return {"at_s": at, "action": action, "service": service}


def _schedule(gw: tuple[float, float], node: tuple[float, float]) -> list[dict]:
    return [
        _ev(gw[0], "kill", post.SPAN_RELAY),
        _ev(gw[1], "start", post.SPAN_RELAY),
        _ev(node[0], "kill", post.ACCESS_RELAY),
        _ev(node[1], "start", post.ACCESS_RELAY),
        _ev(1.0, "kill", "agent-a"),  # an originator's kill is not a relay's outage
    ]


def test_the_overlap_is_the_time_both_relays_were_down():
    assert post.overlap_s(_schedule((10, 30), (20, 50))) == 10
    assert post.overlap_s(_schedule((10, 30), (10, 30))) == 20
    assert post.overlap_s(_schedule((10, 20), (20, 50))) == 0
    assert post.overlap_s(_schedule((10, 20), (40, 50))) == 0
    assert post.overlap_s(_schedule((10, 60), (20, 30))) == 10


def test_a_relay_with_no_single_outage_is_refused():
    twice = [*_schedule((10, 30), (20, 50)), _ev(70, "kill", post.SPAN_RELAY)]
    for bad in (twice, [_ev(10, "kill", post.SPAN_RELAY), _ev(20, "start", post.SPAN_RELAY)]):
        try:
            post.overlap_s(bad)
        except SystemExit:
            pass
        else:
            raise AssertionError("an overlap was given to a run without one outage per relay")


def test_the_rank_correlation_is_spearman_s_with_ties_at_their_mean_rank():
    assert post.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1
    assert post.spearman([1, 2, 3, 4], [9, 7, 2, 1]) == -1
    # ranks 1, 2.5, 2.5, 4 against 1, 2, 3, 4
    assert abs(post.spearman([0, 5, 5, 9], [1, 2, 3, 4]) - 0.9486832980505138) < 1e-12
    same = post.rank_correlation([3, 1, 2, 5, 4], [1, 2, 3, 4, 5])
    assert same == post.rank_correlation([3, 1, 2, 5, 4], [1, 2, 3, 4, 5])
    assert same["p_takes_runs_as_independent"] is True and 0 < same["p_two_sided"] <= 1


def test_the_artifact_says_it_is_post_hoc_and_is_what_the_script_writes(tmp_path):
    confirm = json.loads(CONFIRM.read_text())
    post.main(["--out", str(tmp_path / "p.json")])
    made = json.loads((tmp_path / "p.json").read_text())
    assert made == json.loads(json.dumps(post.summarise(confirm)))
    assert made["note"].startswith("Post hoc") and "no registered criterion" in made["note"]
    assert "take runs as independent" in made["note"] and "shared sessions" in made["note"]
    assert made["post_hoc"] is True
    assert json.loads(ARTIFACT.read_text()) == made


def test_the_counts_it_restates_are_the_sealed_ones():
    made = json.loads(ARTIFACT.read_text())
    confirm = json.loads(CONFIRM.read_text())
    for c in post.CONDITIONS:
        for block, name in ((ALONE, post.NO_END_STATE), ("registered", post.PRIMARY)):
            sealed = confirm["by_condition"][c]["estimators"][name]
            here = made["by_condition"][c][block]
            assert here["estimator"] == name
            assert (here["runs"], here["covered"]) == (sealed["runs"], sealed["covered"])
            lo, hi = lib.wilson(sealed["covered"], sealed["runs"])
            assert (here["wilson_lo"], here["wilson_hi"]) == (round(lo, 4), round(hi, 4))


def test_the_sides_and_the_overlap_are_recounted_with_no_help_from_the_script():
    """Straight from the per-run rows and the schedules of the sealed analysis."""
    confirm = json.loads(CONFIRM.read_text())
    made = json.loads(ARTIFACT.read_text())
    for c in post.CONDITIONS:
        below = above = none = n = 0
        for r in confirm["runs"]:
            if r["condition"] != c:
                continue
            n += 1
            e = r["estimates"][post.NO_END_STATE]
            below += e["hi"] < r["actions"]
            above += e["lo"] > r["actions"]
            down = {}
            for ev in r["schedule"]:
                down.setdefault(ev["service"], {})[ev["action"]] = ev["at_s"]
            gw, node = down[post.SPAN_RELAY], down[post.ACCESS_RELAY]
            none += min(gw["start"], node["start"]) <= max(gw["kill"], node["kill"])
        here = made["by_condition"][c]
        assert here["runs"] == n
        assert here[ALONE]["interval_ends_below_the_true_count"] == below
        assert here[ALONE]["interval_starts_above_the_true_count"] == above
        assert here[ALONE]["covered"] + below + above == n
        assert here["both_relays_down_together_s"]["runs_with_none"] == none
    # s1 kills the two relays together: no run of it has them down apart.
    assert made["by_condition"]["s1"]["both_relays_down_together_s"]["runs_with_none"] == 0
    assert made["by_condition"]["s1"][ALONE]["interval_starts_above_the_true_count"] == 0


def test_the_script_reads_the_sealed_analysis_and_writes_nothing_else():
    source = (ROOT / "scripts" / "study5_posthoc6.py").read_text()
    assert "write_text" in source and source.count("write_text") == 1
    assert "artifacts/rig" not in source and "RUNS_DIR" not in source
    sealed = (
        "docs/PRE-REGISTRATION.md",
        "docs/PREREG-STUDY5.md",
        "rig",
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
