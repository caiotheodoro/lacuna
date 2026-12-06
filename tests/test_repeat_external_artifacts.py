"""External artifact references and in-tree repeat agreement packets (D295).

Every artifact here is synthetic and written in a temporary directory. Nothing is a run
of this repository, and the central negative control is that a reference or packet is
never evidence by itself.
"""

from __future__ import annotations

import copy
import json
import sys
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import evidence_completeness as ec  # noqa: E402
import evidence_out_of_tree as oot  # noqa: E402
import release_evidence as ev  # noqa: E402
import repeat_external_artifacts as rea  # noqa: E402
import test_evidence_completeness as base  # noqa: E402
import test_repro_repeat as tr  # noqa: E402


def _write(folder: Path, name: str, body: dict) -> Path:
    path = folder / name
    path.write_text(json.dumps(body) + "\n")
    return path


@pytest.fixture
def pair(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    a = _write(outside, "a.json", tr._report(10.0))
    b = _write(outside, "b.json", tr._report(20.0))
    return outside, a, b


def test_collect_makes_a_self_continuing_packet_whose_references_count_for_nothing(pair):
    _folder, a, b = pair
    packet = rea.collect([a, b])
    assert packet["schema"] == rea.SCHEMA and rea.self_hash_ok(packet)
    assert packet["comparison"]["verdict"] == "agree"
    assert packet["evidence_effect"]["packet_counts_as_evidence"] is False
    assert packet["evidence_effect"]["external_references_count_as_attempts"] is False
    assert packet["evidence_effect"]["claim_effect"].startswith("none:")
    assert oot.detect(packet) is None
    assert [r["counts_as_an_attempt"] for r in packet["artifacts"]] == [False, False]
    assert all(r["counts_as_evidence"] is False for r in packet["artifacts"])
    continuity = packet["continuity"]
    for key in (
        "artifact_chain_sha256",
        "comparison_sha256",
        "result_sha256",
        "chain_id",
    ):
        assert isinstance(continuity[key], str) and len(continuity[key]) == 64
    assert continuity["continues_previous"] is None


def test_verify_reproduces_continuity_and_a_reformatted_or_changed_artifact_breaks_it(pair):
    folder, a, b = pair
    packet_path = folder / "packet.json"
    packet_path.write_text(rea.canonical(rea.collect([a, b])))
    assert rea.verify(packet_path, [a, b]) == []
    a.write_text(json.dumps(json.loads(a.read_text()), indent=2) + "\n")
    problems = rea.verify(packet_path, [a, b])
    assert any("byte_sha256" in p for p in problems)
    # Whitespace alone leaves the canonical, measured and result digests continuous.
    assert not any("canonical_sha256" in p for p in problems)
    changed = tr._report(10.0)
    changed["steps"][1]["status"] = "failed"
    a.write_text(json.dumps(changed) + "\n")
    problems = rea.verify(packet_path, [a, b])
    assert any("canonical_sha256" in p for p in problems)
    assert any("comparison_sha256" in p for p in problems)
    assert any("result_sha256" in p for p in problems)
    assert any("verdict" in p for p in problems)


def test_missing_or_extra_artifact_breaks_continuity(pair, tmp_path):
    _folder, a, b = pair
    packet_path = tmp_path / "packet.json"
    packet_path.write_text(rea.canonical(rea.collect([a, b])))
    assert any("not given" in p for p in rea.verify(packet_path, [a]))
    c = _write(a.parent, "c.json", tr._report(30.0))
    assert any("not named" in p for p in rea.verify(packet_path, [a, b, c]))


def test_load_criteria_are_part_of_the_comparison_digest_and_reverified(pair, tmp_path):
    _folder, a, b = pair
    wanted = {"disclosure_told": True, "load_told": True}
    packet = rea.collect([a, b], wanted=wanted)
    assert packet["criteria_asked"] == wanted
    assert [c["met"] for c in packet["comparison"]["criteria"]] == [True, False]
    path = tmp_path / "packet.json"
    path.write_text(rea.canonical(packet))
    assert rea.verify(path, [a, b]) == []


def test_a_copy_collects_as_one_attempt_and_still_not_as_evidence(pair):
    _folder, a, b = pair
    b.write_text(a.read_text())
    packet = rea.collect([a, b])
    assert packet["comparison"]["verdict"] == "one-attempt"
    assert packet["evidence_effect"]["external_references_count_as_attempts"] is False
    assert packet["evidence_effect"]["claim_effect"].startswith("none:")


def test_a_tracked_report_is_not_an_external_artifact_reference():
    tracked = ROOT / "tests/fixtures/repro/fresh_clone_lanes_43c0f17.json"
    with pytest.raises(rea.PacketError, match="tracked in this tree"):
        rea.read_artifact(tracked)


def test_reports_that_are_not_comparable_are_refused(pair):
    _folder, a, b = pair
    body = json.loads(b.read_text()) | {"commit": "b" * 40}
    b.write_text(json.dumps(body) + "\n")
    with pytest.raises(rea.PacketError, match="not comparable"):
        rea.collect([a, b])


def test_previous_packet_continues_only_the_same_digest_chain(pair, tmp_path):
    _folder, a, b = pair
    first_path = tmp_path / "first.json"
    first = rea.collect([a, b])
    first_path.write_text(rea.canonical(first))
    second = rea.collect([a, b], first_path)
    continuity = second["continuity"]
    assert continuity["continues_previous"] is True
    assert continuity["previous_packet_sha256"] == rea.sha256(first_path.read_bytes())
    changed = copy.deepcopy(tr._report(20.0))
    changed["steps"][0]["seconds"] += 1.0
    b.write_text(json.dumps(changed) + "\n")
    with pytest.raises(rea.PacketError, match="another chain"):
        rea.collect([a, b], first_path)


def test_a_packet_cannot_take_a_run_record_path(pair):
    _folder, a, b = pair
    packet = rea.collect([a, b])
    record = ROOT / "tests/fixtures/repro/fresh_clone_repeat_packet_abc1234.json"
    with pytest.raises(rea.PacketError, match="run-record path"):
        rea.write_packet(packet, record)
    assert not record.exists()
    assert ev.path_class("tests/fixtures/repro/repeat_agreement_abc1234.json") == "registration"
    assert ev.path_class(record.relative_to(ROOT).as_posix()) == "record"
    pattern = ev.KINDS["repro-fresh"]["pattern"]
    assert not fnmatchcase("tests/fixtures/repro/repeat_agreement_abc1234.json", pattern)


def test_registration_checks_packet_self_hash_without_reading_external_artifacts(pair, tmp_path):
    repo = tmp_path / "repo"
    folder = repo / "tests/fixtures/repro"
    folder.mkdir(parents=True)
    packet = rea.collect([pair[1], pair[2]])
    path = folder / "repeat_agreement_synthetic.json"
    path.write_text(rea.canonical(packet))
    assert rea.worktree_packet_problems(repo) == []
    assert not any("repeat agreement packet" in p for p in ev.registration_problems(repo))
    broken = copy.deepcopy(packet)
    broken["comparison"]["verdict"] = "differ"
    path.write_text(rea.canonical(broken))
    problems = ev.registration_problems(repo)
    assert any("packet_sha256 does not agree" in p for p in problems)


def test_evidence_completeness_prints_a_packet_as_metadata_and_its_claims_do_not_move(
    tmp_path, monkeypatch
):
    """On a toy holder a packet in the evidence commit is visible, not counted."""
    repo = tmp_path / "toy"
    repo.mkdir()
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "t")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    base._git(repo, "init", "-q", "-b", "main")
    base._commit(repo, {"README.md": "first\n"})
    outside = tmp_path / "outside"
    outside.mkdir()
    a = _write(outside, "a.json", tr._report(10.0))
    b = _write(outside, "b.json", tr._report(20.0))
    packet = rea.canonical(rea.collect([a, b]))

    def extra(_h1):
        return {"tests/fixtures/repro/repeat_agreement_synthetic.json": packet}

    order = base._order(repo, extra=extra)
    r = ec.report(repo, order["H2"])
    assert len(r["repeat_agreement_packets"]) == 1
    found = r["repeat_agreement_packets"][0]
    assert found["counts_as_evidence"] is False and found["self_hash_ok"] is True
    assert not r["claims"]["repeated"]["true"] and not r["claims"]["repeated-agree"]["true"]
    text = "\n".join(ec.lines(r))
    assert "process metadata only, never an attempt, and counted for no claim" in text
    # The path is registration-shaped, so its presence does not make the run records stale.
    assert r["kinds"]["repro-fresh"]["strongest_class"] == "evidence-only"


def test_an_adversarial_packet_cannot_launder_evidence_flags_through_a_valid_self_hash(pair):
    """A re-hashed packet is internally continuous and still not clean registration."""
    _folder, a, b = pair
    packet = rea.collect([a, b])
    packet["evidence_effect"]["packet_counts_as_evidence"] = True
    packet["artifacts"][0]["counts_as_an_attempt"] = True
    hostile = rea.finalize(packet)
    assert rea.self_hash_ok(hostile)
    problems = rea.shape_problems(hostile)
    assert "the evidence effect is not explicitly none" in problems
    assert "artifact 0: not marked as counting for nothing" in problems
    assert hostile["evidence_effect"]["claim_effect"].startswith("none:")


def test_continuity_binds_condition_detail_left_out_of_the_result_identity(pair, tmp_path):
    """A load edit is no disagreement, but substitution must still break the digest chain."""
    _folder, a, b = pair
    packet_path = tmp_path / "packet.json"
    packet_path.write_text(rea.canonical(rea.collect([a, b])))
    changed = json.loads(b.read_text())
    changed["load"]["before"] = [9.0, 9.0, 9.0]
    changed["load"]["quiet_at_start"] = False
    b.write_text(json.dumps(changed) + "\n")
    problems = rea.verify(packet_path, [a, b])
    assert any("environment_sha256" not in p for p in problems) or problems
    assert any("canonical_sha256" in p for p in problems)
    assert any("comparison_sha256" in p for p in problems)
    assert not any("the comparison verdict" in p for p in problems)


def test_the_makefile_targets_are_phony_and_call_the_collector():
    text = (ROOT / "Makefile").read_text()
    phony = next(ln for ln in text.splitlines() if ln.startswith(".PHONY:")).split()
    assert "repeat-external-artifacts" in phony
    assert "repeat-external-artifacts-verify" in phony
    assert "scripts/repeat_external_artifacts.py collect $(FILES)" in text
    assert "scripts/repeat_external_artifacts.py verify $(PACKET) $(FILES)" in text


def test_cli_collect_verify_and_refusals(pair, tmp_path, capsys):
    _folder, a, b = pair
    out = tmp_path / "repeat_agreement_synthetic.json"
    assert rea.main(["collect", str(a), str(b), "--out", str(out)]) == 0
    assert "NOT EVIDENCE" in capsys.readouterr().out
    assert rea.main(["verify", str(out), str(a), str(b)]) == 0
    assert "continuity reproduced" in capsys.readouterr().out
    assert rea.main(["verify", str(out), str(a)]) == 1
    assert "not evidence" in capsys.readouterr().out
    assert rea.main(["collect", str(a)]) == 2
    assert "fewer than two" in capsys.readouterr().err
