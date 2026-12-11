from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
STAKES = json.loads((ROOT / "artifacts" / "stakes.json").read_text())


def test_the_replay_is_the_registered_one():
    confirm = json.loads((ROOT / "artifacts" / "thinning" / "confirm.json").read_text())
    for key in confirm["configs"]:
        assert (
            round(STAKES["thinning"][key]["mean_unseen"], 2)
            == confirm["configs"][key]["mean_unseen_by_w1w2w3"]
        )


def test_the_artifact_is_what_the_script_writes(tmp_path):
    out = tmp_path / "stakes.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "stakes.py"), "--out", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.read_bytes() == (ROOT / "artifacts" / "stakes.json").read_bytes()


def test_money_is_never_called_usd_unless_it_is_a_wage():
    assert "synthetic currency" in STAKES["currency"]
    text = json.dumps(STAKES)
    assert "amount_usd" not in text and "refund_money_usd" not in text
    assert STAKES["users"]["engineer"]["echoed_inputs"]["hourly_rate_usd"]["assumed"] is True


def test_each_user_has_an_overcount_cost_in_money_and_hours():
    expected_hours = {"engineer": 0.25, "auditor": 0.5}
    for name, hours in expected_hours.items():
        cost = STAKES["users"][name]["overcount_cost_per_phantom_action"]
        assert cost["review_hours_spent"] == hours
        assert cost["usd"] == STAKES["users"][name]["overcount_cost_per_phantom_action_usd"]


def test_the_method_names_the_registered_draw_and_units():
    method = STAKES["method"]
    assert (method["run"], method["seed"], method["replicates"]) == ("confirm", 4242, 100)
    assert method["pool"] == "heldout" and method["bootstrap_episodes"] is True
    assert method["thinning_unit"] == "a thinning replicate"
    assert method["study5_unit"] == "a study 5 run"


def test_the_measurement_card_echoes_the_stakes_inputs_and_costs():
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())["stakes"]
    assert card["source"] == "artifacts/stakes.json"
    assert card["currency"] == STAKES["currency"]
    for name, row in STAKES["users"].items():
        got = card["users"][name]
        assert got["review_minutes_per_action"] == row["echoed_inputs"]["review_minutes_per_action"]
        assert got["hourly_rate_usd"] == row["echoed_inputs"]["hourly_rate_usd"]
        assert got["overcount_cost_per_phantom_action"] == row["overcount_cost_per_phantom_action"]


def test_every_assumed_value_is_marked_and_sourced():
    users = tomllib.loads((ROOT / "scripts" / "stakes_profiles.toml").read_text())["users"]

    def leaves(node, assumed: bool = False, path: tuple[str, ...] = ()):
        if isinstance(node, dict):
            assumed = assumed or node.get("assumed") is True
            for key, value in node.items():
                yield from leaves(value, assumed, (*path, key))
        elif isinstance(node, list):
            for i, value in enumerate(node):
                yield from leaves(value, assumed, (*path, str(i)))
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            yield path, node, assumed

    for name, user in users.items():
        for key in ("review_minutes_per_action", "hourly_rate_usd"):
            assert user[key]["assumed"] is True
        for path, _, assumed in leaves(user):
            assert assumed, f"{name}.{'.'.join(path)} is numeric but not marked assumed"
        assert "source" in user["hourly_rate_usd"]
        assert "accessed" in user["hourly_rate_usd"]


def test_the_ratio_reading_follows_the_rule():
    for row in STAKES["thinning"].values():
        expected = "holds" if row["ratio_to_average_action"]["q2_5"] > 1 else "does not hold"
        assert row["ratio_to_average_action"]["reading"] == expected


def test_study5_counts_match_the_sealed_rows():
    confirm = json.loads((ROOT / "artifacts" / "study5" / "confirm.json").read_text())
    rows = [r for r in confirm["runs"] if r["condition"] == "s1"]
    assert STAKES["study5_s1"]["runs"] == 277 == len(rows)
    got = {r["run"]: r["actions_in_no_log"] for r in STAKES["study5_s1"]["per_run"]}
    assert got == {r["run"]: r["actions"] - r["union_count"] for r in rows}
    assert sum(r["condition"] == "s1" for r in confirm["runs_set_aside"]) == 23
    assert STAKES["study5_s1"]["set_aside_not_scored"] == 23


def test_every_input_the_replay_reads_is_hashed():
    for name, digest in STAKES["inputs"].items():
        path = ROOT / name
        assert path.exists(), name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert "artifacts/episodes/confirm/episodes.jsonl" in STAKES["inputs"]


def test_per_run_shortfall_and_excess_are_the_registered_quantities():
    confirm = json.loads((ROOT / "artifacts" / "study5" / "confirm.json").read_text())
    rows = {r["run"]: r for r in confirm["runs"] if r["condition"] == "s1"}
    keys = ("ll_sa_hom", "union_count", "seq_gap_tail")
    for row in STAKES["study5_s1"]["per_run"]:
        source = rows[row["run"]]
        assert set(row["estimators"]) == set(keys)
        for key in keys:
            est = source["estimates"][key]
            hi = est["hi"]
            got = row["estimators"][key]
            assert got["shortfall"] == (source["actions"] - hi if hi < source["actions"] else 0.0)
            assert got["excess"] == (hi - source["actions"] if est["covers"] else 0.0)
            assert got["covers"] is est["covers"]
    false_alarm = rows["s5-s1-059"]["estimates"]["ll_sa_hom"]
    assert false_alarm["hi"] > rows["s5-s1-059"]["actions"] and not false_alarm["covers"]
    got = next(r for r in STAKES["study5_s1"]["per_run"] if r["run"] == "s5-s1-059")
    assert got["estimators"]["ll_sa_hom"]["excess"] == 0.0


def test_negative_ratio_sentence_has_the_required_negative_reading():
    assert all(
        row["ratio_to_average_action"]["reading"] == "does not hold"
        for row in STAKES["thinning"].values()
    )
    assert all(
        row["unseen_refund_amount_per_replicate"]["mean"] == 0.0
        for row in STAKES["thinning"].values()
    )


def _section(path: Path, end: str) -> str:
    text = path.read_text()
    return text.split("## Who uses the count, and what a wrong count costs", 1)[1].split(end, 1)[0]


def test_money_prose_implements_the_reading_the_artifact_rows_give():
    rows = STAKES["thinning"].values()
    negative = all(row["ratio_to_average_action"]["reading"] == "does not hold" for row in rows)
    positive = all(row["ratio_to_average_action"]["reading"] == "holds" for row in rows)
    assert negative or positive, "mixed rows need row-specific prose"
    readme_prose = _section(ROOT / "README.md", "## Status")
    sections = (
        readme_prose.lower(),
        _section(ROOT / "docs" / "GUIDE.md", "## What it answers").lower(),
    )
    for prose in sections:
        assert "dimensionless" in prose and "ratio" in prose
        if negative:
            assert "measured unseen refund money was zero" in prose
            assert re.search(r"missed action.{0,160}average action", prose, re.DOTALL)
            assert "about what an average action moves" in prose
        else:
            assert "measured unseen refund money was zero" not in prose
            assert "carried more refund money than the average action" in prose
    if negative:
        assert (
            "Actions no log recorded carried no more refund money than the average action "
            "(ratio 0, 95% interval 0 to 0; `artifacts/stakes.json`), so a missed action "
            "costs about what an average action moves."
        ) in readme_prose
