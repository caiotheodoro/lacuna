"""The generated half of a registration, and where a record came in (D261).

The thirteenth wave made a timing of the dataset tests and a second run of the clone at
its first holder and could place neither: a generated page moved with the timing and
was no path a commit of records may change, and a test held the tree to no repeat
(D260). This file holds what was changed for that, on toy repositories: `register`
writes every generated file from the working copy, `commit` refuses a record that was
copied without the file that reads it, or a part of a repeat, and `status` says of a
record that counts whether it came in by the order.

The script that writes a generated file is a stand-in here, a few lines that copy the
profile's commit into a page. Nothing here runs a clone, a rig or a dataset test, and
nothing here is evidence that a run of this repository passes.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import evidence_growth_policy as egp  # noqa: E402
import owner_decision_packets as odp  # noqa: E402
import release_evidence as ev  # noqa: E402
import test_release_evidence as te  # noqa: E402
import test_repro_repeat as tr  # noqa: E402

repo = te.repo
_git, _commit, _holder = te._git, te._commit, te._holder

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")

SCRIPT = "scripts/profile_one_share_decision.py"
PAGE = "docs/PROFILE-ONE-SHARE-DECISION.md"
# What stands in for a script of GENERATED: one line read from the profile and the scan.
STAND_IN = """import json, sys
from pathlib import Path
sys.path.insert(0, @SCRIPTS@)
import owner_decision_packets as odp
import evidence_growth_policy as egp
body = egp.read_json_representation(Path("artifacts/dataset_tests/profile.json"))
scan = ",".join(odp.Tree(Path(".")).holders("src/a.py"))
text = f"the profile on file is of {body.get('commit')}; holders {scan}\\n"
page = Path("docs/PROFILE-ONE-SHARE-DECISION.md")
if "--check" in sys.argv:
    ok = page.is_file() and page.read_text() == text
    print("the page is current" if ok else "the page is not what the profile gives")
    sys.exit(0 if ok else 1)
page.write_text(text)
""".replace("@SCRIPTS@", repr(str(ROOT / "scripts")))
WORK = te.WORK | {SCRIPT: STAND_IN, PAGE: "the profile on file is of None; holders \n"}


def _report(commit: str, seconds: float) -> str:
    """A report of a clone of the shape scripts/repro_repeat.py reads, made here."""
    body = tr._report(seconds=seconds) | {"commit": commit, "source_worktree_dirty": False}
    return json.dumps(body) + "\n"


def _clone(repo: Path, seconds: float):
    def run(cmd: list[str], cwd: Path) -> int:
        Path(cmd[cmd.index("--report") + 1]).write_text(
            _report(_git(repo, "rev-parse", "HEAD"), seconds)
        )
        return 0

    return run


@pytest.fixture
def held(repo: Path) -> dict:
    c = _commit(repo, WORK, "work")
    return {"repo": repo, "C": c, "H1": _holder(repo, c)}


def _runs(repo: Path, repeat: bool = False) -> None:
    say: list[str] = []
    assert ev.run(repo, "repro-fresh", runner=_clone(repo, 10.0), say=say.append) == 0
    if repeat:
        again = _clone(repo, 14.0)
        assert ev.run(repo, "repro-fresh", again=True, runner=again, say=say.append) == 0
    for kind in ("rig-smoke", "dataset-profile"):
        assert ev.run(repo, kind, runner=te._runner(repo, []), say=say.append) == 0


def _by_hand(repo: Path) -> None:
    (repo / "docs/DECISIONS.md").write_text("log\nthe runs at the holder\n")


# The lists -------------------------------------------------------------------------------


def test_every_generated_file_is_a_path_a_commit_of_records_may_change():
    for name, script, write, check, paths in ev.GENERATED:
        assert (ROOT / script).is_file(), script
        assert "--check" in check and "--check" not in write, name
        for path in paths:
            assert ev.path_class(path) == "registration", path
            assert (ROOT / path).is_file(), path
    make = (ROOT / "Makefile").read_text()
    for name, script, write, _, _ in ev.GENERATED:
        recipe = re.search(rf"^{re.escape(name)}:.*\n\t(.*)$", make, re.M)
        assert recipe, name
        assert f"{script} {' '.join(write)}".strip() in recipe.group(1), name
    phony = next(ln for ln in make.splitlines() if ln.startswith(".PHONY:")).split()
    assert "release-evidence-register" in phony
    assert "uv run python scripts/release_evidence.py register $(REGISTER_ARGS)" in make


def test_the_three_files_the_thirteenth_wave_could_not_carry_are_carried_and_no_test_is():
    for path in (
        "docs/PROFILE-ONE-SHARE-DECISION.md",
        "tests/fixtures/repro/owner_decision_packets.json",
        "docs/OWNER-DECISION-PACKETS.md",
    ):
        assert ev.path_class(path) == "registration"
        assert any(path in paths for *_, paths in ev.GENERATED), path
    # The way out of D260 was not to let a commit of records change the test that failed.
    for path in (
        "tests/test_repro_repeat.py",
        "tests/test_profile_one_share_decision.py",
        "tests/test_owner_decision_packets.py",
        "scripts/repro_repeat.py",
        "scripts/release_evidence.py",
    ):
        assert ev.path_class(path) is None, path
    # The declared order writes the packets before the one-share page that scans their
    # compressed payload. Execution is still dependency-aware because the packet scan can
    # in turn read generated files, a cycle no one-pass ordering can promise.
    names = [r[0] for r in ev.GENERATED]
    assert names[-2:] == ["owner-decision-packets", "dataset-tests-one-share-decision"]
    components = ev.generated_components()
    cyclic = [c for c, ring in components if ring]
    assert len(cyclic) == 1
    assert set(cyclic[0]) == {
        "scripts/profile_one_share_decision.py",
        "scripts/owner_decision_packets.py",
    }
    assert components[-1][0] == cyclic[0]


def test_registration_iterates_a_compressed_cross_output_cycle_to_a_fixedpoint(tmp_path):
    owner = "tests/fixtures/repro/owner_decision_packets.json"
    page = "docs/PROFILE-ONE-SHARE-DECISION.md"
    generated = (
        ("one", "scripts/profile_one_share_decision.py", (), ("--check",), (page,)),
        ("owner", "scripts/owner_decision_packets.py", (), ("--check",), (owner,)),
    )

    def runner(repo: Path, script: str, args: tuple[str, ...]) -> tuple[int, str]:
        if script.endswith("owner_decision_packets.py"):
            seen = (repo / page).read_text() if (repo / page).is_file() else ""
            text = egp.dumps_compressed({"needle": "profile_one_share", "page": seen})
            (repo / owner).parent.mkdir(parents=True, exist_ok=True)
            (repo / owner).write_text(text)
        else:
            needle = False
            if (repo / owner).is_file():
                raw = egp.decode_compressed((repo / owner).read_text(), owner).decode()
                needle = "profile_one_share" in raw
            (repo / page).parent.mkdir(parents=True, exist_ok=True)
            (repo / page).write_text("needle yes\n" if needle else "needle no\n")
        return 0, ""

    (tmp_path / owner).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / page).parent.mkdir(parents=True, exist_ok=True)
    said: list[str] = []
    assert ev.regenerate_fixedpoint(tmp_path, said.append, runner, generated) == 0
    assert (tmp_path / page).read_text() == "needle yes\n"
    payload = egp.load_compressed_json((tmp_path / owner).read_text(), owner)
    assert payload["page"] == "needle yes\n"
    assert "generated fixedpoint reached after 3 pass(es)" in said[-1]


def test_plain_json_naming_a_compressed_schema_is_not_decoded_as_an_envelope(tmp_path):
    path = tmp_path / "plain.json"
    value = {"mentions": egp.COMPRESSED_SCHEMA, "adopted": []}
    path.write_text(json.dumps(value))
    assert odp.read_json(path) == value


# A record copied without the file that reads it --------------------------------------------


def test_a_record_copied_and_a_page_not_written_again_is_refused_and_then_carried(held):
    repo = held["repo"]
    said: list[str] = []
    assert ev.register(repo, say=said.append, check=True) == 0  # current before any record
    _runs(repo)
    assert ev.collect(repo, say=said.append) == 0
    assert "make release-evidence-register" in "\n".join(said)
    _by_hand(repo)
    # The partial copy: the record is in the working copy and the page is the old one.
    assert ev.commit_problems(repo) == []  # the paths alone are allowed
    (problem,) = ev.registration_problems(repo)
    assert PAGE in problem and "the page is not what the profile gives" in problem
    before = _git(repo, "rev-parse", "HEAD")
    refused: list[str] = []
    assert ev.commit(repo, say=refused.append) == 1
    assert _git(repo, "rev-parse", "HEAD") == before and PAGE in refused[0]
    assert ev.register(repo, say=refused.append, check=True) == 1
    assert (repo / PAGE).read_text() == "the profile on file is of None; holders \n"
    # The whole registration.
    wrote: list[str] = []
    assert ev.register(repo, say=wrote.append) == 0
    text = "\n".join(wrote)
    assert f"dataset-tests-one-share-decision: wrote {PAGE} again" in text
    assert "scripts/owner_decision_packets.py is not in this repository" in text
    assert (repo / PAGE).read_text() == f"the profile on file is of {held['H1'][:7]}; holders \n"
    # D273: a holder inside an evidence record is seen before the record is `git add`ed.
    rig = te.RIG.format(held["H1"][:7])
    body = json.loads((repo / rig).read_text())
    body["inputs"] = {"src/a.py": hashlib.sha256((repo / "src/a.py").read_bytes()).hexdigest()}
    (repo / rig).write_text(json.dumps(body))
    assert ev.register(repo, say=wrote.append, check=True) == 1
    assert ev.register(repo, say=wrote.append) == 0
    assert (repo / PAGE).read_text().endswith(f"; holders {rig}\n")
    assert ev.register(repo, say=wrote.append, check=True) == 0
    again: list[str] = []
    assert ev.register(repo, say=again.append) == 0
    assert again[0] == "evidence: dataset-tests-one-share-decision: nothing moved"
    assert ev.commit(repo, say=wrote.append) == 0
    e = _git(repo, "rev-parse", "HEAD")
    assert ev.evidence_only(repo, e) and PAGE in ev.changed(repo, held["H1"], e)
    _holder(repo, e)
    report = ev.status(repo)
    assert report["ok"]
    for kind in ev.RUNNABLE:
        k = report["kinds"][kind]
        assert k["out_of_order"] == [] and k["counting"]
        for path in k["counting"]:
            r = k["records"][path]
            assert r["relation"]["class"] == "evidence-only"
            assert r["entered"] == {"commit": e, "word": "in-order"}
    assert (
        PAGE
        in report["kinds"]["dataset-profile"]["records"][te.PROFILE]["relation"][
            "registration_moved"
        ]
    )


def test_a_change_that_is_not_of_records_is_said_by_register_and_refused_by_commit(held):
    repo = held["repo"]
    _runs(repo)
    assert ev.collect(repo, say=lambda _: None) == 0
    (repo / "src/a.py").write_text("a = 2\n")
    said: list[str] = []
    assert ev.register(repo, say=said.append) == 1
    assert "1 changes outside the paths of evidence, which `commit` refuses: src/a.py" in said[-1]
    assert ev.commit(repo, say=said.append) == 1


def test_a_script_that_fails_to_write_stops_the_registration(held):
    repo = held["repo"]

    def broken(repo_: Path, script: str, args: tuple[str, ...]) -> tuple[int, str]:
        return 3, "Traceback\nboom"

    said: list[str] = []
    assert ev.register(repo, say=said.append, runner=broken) == 1
    assert said == [f"evidence: {SCRIPT} did not write {PAGE} (exit 3): boom"]


# A repeat, and a part of one ---------------------------------------------------------------


def test_a_whole_repeat_from_the_note_of_the_runs_is_carried(held):
    repo, short = held["repo"], held["H1"][:7]
    _runs(repo, repeat=True)
    said: list[str] = []
    assert ev.collect(repo, say=said.append, repeats=True) == 0
    attempt = f"tests/fixtures/repro/fresh_clone_lanes_{short}_attempt1.json"
    assert attempt in ev.dirty(repo) and te.FRESH.format(short) in ev.dirty(repo)
    assert "AGREE" in "\n".join(said)
    _by_hand(repo)
    assert ev.register(repo, say=said.append) == 0
    assert ev.commit(repo, say=said.append) == 0
    e = _git(repo, "rev-parse", "HEAD")
    _holder(repo, e)
    k = ev.status(repo)["kinds"]["repro-fresh"]
    assert sorted(k["counting"]) == sorted([attempt, te.FRESH.format(short)])
    assert k["out_of_order"] == []


@pytest.mark.parametrize(
    ("part", "says"),
    [
        ("the attempt alone", "an attempt without the report it came before"),
        ("a copy of the last under the attempt's name", "one-attempt"),
        ("an attempt that differs", "differ"),
        ("an attempt that did not pass", "did not pass"),
    ],
)
def test_a_part_of_a_repeat_is_refused_by_register_and_by_commit(held, part, says):
    repo, short = held["repo"], held["H1"][:7]
    _runs(repo, repeat=True)
    assert ev.collect(repo, say=lambda _: None, repeats=True) == 0
    attempt = repo / f"tests/fixtures/repro/fresh_clone_lanes_{short}_attempt1.json"
    last = repo / te.FRESH.format(short)
    body = json.loads(attempt.read_text())
    if part == "the attempt alone":
        last.unlink()
    elif part == "a copy of the last under the attempt's name":
        shutil.copyfile(last, attempt)
    elif part == "an attempt that differs":
        body["steps"][1]["exit_status"] = 1
        attempt.write_text(json.dumps(body))
    else:
        attempt.write_text(json.dumps(body | {"verdict": "failed", "exit_status": 1}))
    _by_hand(repo)
    said: list[str] = []
    assert ev.register(repo, say=said.append) == 1
    assert "a part of a repeat" in said[-1] and says in said[-1]
    before = _git(repo, "rev-parse", "HEAD")
    assert ev.commit(repo, say=said.append) == 1 and _git(repo, "rev-parse", "HEAD") == before


# Where a record came in --------------------------------------------------------------------


def test_a_record_of_an_earlier_run_copied_into_a_commit_of_work_counts_and_is_out_of_order(held):
    """The way round the order that the words alone do not close: a timing kept from an
    earlier walk, whose hashed files have not moved, put into the tree by a commit of
    work. It reads `inputs-equal` and counts. `status` says where it came in."""
    repo, h1 = held["repo"], held["H1"]
    kept = te._profile(repo, h1)
    work = _commit(repo, {"src/a.py": "a = 2\n", te.PROFILE: kept}, "work, and a record in it")
    assert not ev.evidence_only(repo, work)
    _commit(repo, {PAGE: f"the profile on file is of {h1[:7]}\n"}, "the page")
    c = _git(repo, "rev-parse", "HEAD")
    _holder(repo, c)
    report = ev.status(repo)
    k = report["kinds"]["dataset-profile"]
    r = k["records"][te.PROFILE]
    assert r["relation"]["class"] == "inputs-equal" and r["counts"]
    assert r["entered"] == {"commit": work, "word": "out-of-order"}
    assert k["out_of_order"] == [te.PROFILE]
    text = "\n".join(ev.status_lines(report))
    assert f"it came into the tree in {work[:12]}" in text and "the order was not walked" in text
    # And `commit` does not take it either: it is a record of a commit whose files are
    # not HEAD's.
    (repo / te.PROFILE).write_text(kept.replace('"comparison": null', '"comparison":  null'))
    (problem,) = [p for p in ev.commit_problems(repo) if te.PROFILE in p]
    assert "whose files are not HEAD's" in problem


def test_a_commit_of_records_made_on_another_tree_than_the_records_is_out_of_order(held):
    repo, h1 = held["repo"], held["H1"]
    _commit(repo, {"README.md": "read again\n"}, "work")
    # By hand, past `commit`: records alone, of the first holder, on a later tree.
    e = _commit(repo, {te.PROFILE: te._profile(repo, h1), PAGE: "p\n"}, "records")
    assert ev.evidence_only(repo, e)
    assert ev.entered(repo, te.PROFILE, h1[:7])["word"] == "out-of-order"
    assert ev.entered(repo, "no/such/file.json", h1[:7]) == {"commit": None, "word": "unknown"}
