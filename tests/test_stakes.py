from __future__ import annotations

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


def test_every_assumed_value_is_marked_and_sourced():
    users = tomllib.loads((ROOT / "scripts" / "stakes_profiles.toml").read_text())["users"]
    for user in users.values():
        for key in ("review_minutes_per_action", "hourly_rate_usd"):
            value = user[key]
            assert value["assumed"] is True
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


def test_negative_ratio_sentence_is_the_one_the_registered_rule_requires():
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
    sections = (
        _section(ROOT / "README.md", "## Status").lower(),
        _section(ROOT / "docs" / "GUIDE.md", "## What it answers").lower(),
    )
    for prose in sections:
        assert "dimensionless" in prose and "ratio" in prose
        if negative:
            assert "measured unseen refund money was zero" in prose
            assert re.search(r"missed action.{0,160}average action", prose, re.DOTALL)
            assert re.search(r"pric(?:ed|es).{0,160}average action", prose, re.DOTALL)
            assert "about what an average action moves" in prose
        else:
            assert "measured unseen refund money was zero" not in prose
            assert "carried more refund money than the average action" in prose
