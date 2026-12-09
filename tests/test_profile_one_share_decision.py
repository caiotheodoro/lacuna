"""The owner's choices for the one-share record of the dataset tests (D254).

`scripts/profile_one_share_decision.py` runs no test unless it is told to refresh, and
nothing here runs the dataset tests: the profiler is replaced by a function that writes
a file, in a copy of the four files under a temporary directory.

Held here: that the committed page is what the records and the tree give; that the page
stores no answer about the tree's commit (D203); that what it says of the one-share
record against the record on file is what the comparison's own refusal says; that the
files of the profile that name the record are found and the page is not counted; that a
refresh is refused on a dirty tree and on a stale profile with nothing run; that a
refresh places nothing when the profiler fails, writes no record, or writes one of other
files or of more than one share; and that what it does place is the record on file byte
for byte, the new record byte for byte, and a comparison its own script accepts.

Not held here: that a refresh was ever run on this repository. It was not (D254).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


profile = _load("dataset_tests_profile")
repeat = _load("dataset_tests_profile_repeat")
fresh = _load("dataset_records_freshness")
dec = _load("profile_one_share_decision")
egp = _load("evidence_growth_policy")

FILES = (dec.ONE_SHARE, dec.PAIRED, dec.ON_FILE, dec.REPEAT)


@pytest.fixture(scope="module")
def facts() -> dict:
    return dec.facts()


@pytest.fixture
def tree(tmp_path) -> Path:
    """The four files, copied where a refresh may write."""
    for rel in FILES:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    return tmp_path


def _bytes(root: Path) -> dict[str, bytes]:
    return {rel: (root / rel).read_bytes() for rel in FILES}


def _in_one_share(body: dict) -> dict:
    """A record with its count of shares written as one. Not a record of a run."""
    out = copy.deepcopy(body)
    for run in out["runs"].values():
        run["shards"] = 1
    return out


def _profiler(writes: dict | None, returncode: int = 0):
    """Stands for the profiler: writes `writes` to the path after --out, or nothing."""
    calls = []

    def run(argv, cwd, env, check):
        calls.append({"argv": argv, "env": env})
        if writes is not None:
            Path(argv[argv.index("--out") + 1]).write_text(json.dumps(writes, indent=1) + "\n")
        return subprocess.CompletedProcess(argv, returncode)

    run.calls = calls
    return run


def test_the_committed_page_is_what_the_records_and_the_tree_give(facts):
    if facts["naming"] is None:
        pytest.skip("git does not answer here: the files that name the record are not known")
    assert (ROOT / dec.PAGE).read_text() == dec.page(facts), (
        "docs/PROFILE-ONE-SHARE-DECISION.md is stale: make dataset-tests-one-share-decision"
    )


def test_the_page_stores_no_answer_about_this_tree(facts):
    text = dec.page(facts)
    # the verdict of D203 is computed where it is asked; the page names the command
    assert "CURRENT" not in text and "is STALE for" not in text
    assert "computed, never stored" in text
    assert "make dataset-tests-one-share-decision" in text
    # and no key of the facts holds one
    assert "verdict" not in json.dumps(facts)
    now = dec.live()
    assert {row["verdict"] for row in now.values()} <= {"current", "stale", "contradicts itself"}


def test_every_choice_is_on_the_page_and_none_is_taken(facts):
    text = dec.page(facts)
    for option in dec.OPTIONS:
        assert f"### `{option}`" in text
    assert "the owner has not chosen" in text
    assert facts["decision"] == dec.DECISION and dec.DECISION in text


def test_what_is_said_of_the_two_records_is_what_the_comparison_says(facts):
    one = egp.read_json_representation(ROOT / dec.ONE_SHARE)
    paired = egp.read_json_representation(ROOT / dec.PAIRED)
    on_file = egp.read_json_representation(ROOT / dec.ON_FILE)
    pair, cur = facts["one_share_and_paired"], facts["one_share_and_on_file"]
    assert pair["refusals"] == repeat.refusals(paired, one)
    assert pair["same_hashed_inputs"] == (one["inputs"] == paired["inputs"])
    moved = sorted(k for k in one["inputs"] if one["inputs"][k] != on_file["inputs"].get(k))
    assert cur["hashed_inputs_that_differ"] == moved
    assert cur["comparison_would_be_refused"] == bool(repeat.refusals(on_file, one))
    if moved:
        assert cur["comparison_would_be_refused"]
    both = cur["tests_in_both"]
    assert both + cur["tests_only_in_one_share"] == one["runs"]["memo"]["collected"]
    assert both + cur["tests_only_on_file"] == on_file["runs"]["memo"]["collected"]


def test_the_figures_of_the_page_are_the_records(facts):
    text = dec.page(facts)
    for key, rel in (
        ("one_share", dec.ONE_SHARE),
        ("paired", dec.PAIRED),
        ("on_file", dec.ON_FILE),
    ):
        body = egp.read_json_representation(ROOT / rel)
        about = facts["records"][key]
        assert about["commit"] == body["commit"] and f"`{body['commit']}`" in text
        for name in dec.KINDS:
            run = body["runs"][name]
            assert about["runs"][name]["cpu_s"] == run["cpu_s"]
            assert f"{run['cpu_s']} processor s, {run['wall_s']} wall s" in text
    dealt = egp.read_json_representation(ROOT / dec.REPEAT)["dealt_again"]
    if facts["one_share_and_paired"]["comparison_is_what_the_two_give"]:
        for name in dec.KINDS:
            got = facts["one_share_and_paired"]["one_share_over_dealt"][name]
            assert got == dealt[name]["one_share_over_dealt"] and str(got) in text


def test_the_files_that_name_the_record_are_found_and_the_page_is_not_counted(facts):
    if facts["naming"] is None:
        pytest.skip("git does not answer here")
    names = {n["path"]: n["hashed_by_the_profile"] for n in facts["naming"]}
    assert dec.PAGE not in names
    assert "scripts/dataset_tests_profile_repeat.py" in names
    assert "tests/test_dataset_profile_repeat.py" in names
    assert "tests/fixtures/repro/owner_decision_packets.json" in names
    for rel, hashed in names.items():
        assert hashed == (rel in profile.INPUTS)
        text = (ROOT / rel).read_text()
        if any(schema in text for schema in egp.COMPRESSED_SCHEMAS) and rel.endswith(".json"):
            text = egp.decode_compressed(text, rel).decode()
        assert dec.NEEDLE in text
    assert facts["hashed_files_that_name_it"] == sorted(r for r, h in names.items() if h)
    # the cost of a removal on the page is the one these give
    text = dec.page(facts)
    if facts["hashed_files_that_name_it"]:
        assert "the record on file is then stale" in text
    else:
        assert "moves no record but the release records" in text


def test_a_refresh_is_refused_on_a_dirty_tree_and_on_a_stale_profile():
    current = {"verdict": "current"}
    assert dec.preflight(commit="abc1234", on_file_status=current) == []
    dirty = dec.preflight(commit="abc1234-dirty", on_file_status=current)
    assert len(dirty) == 1 and "not a clean commit" in dirty[0]
    unknown = dec.preflight(commit="unknown", on_file_status=current)
    assert len(unknown) == 1 and "not a clean commit" in unknown[0]
    stale = dec.preflight(commit="abc1234", on_file_status={"verdict": "stale"})
    assert len(stale) == 1 and "owed first" in stale[0] and dec.ON_FILE in stale[0]


def test_a_refused_refresh_runs_nothing_and_writes_nothing(tree, capsys):
    before, run = _bytes(tree), _profiler({})
    got = dec.refresh([], True, root=tree, run=run, refused=["no"], scratch=tree / "scratch")
    assert got == dec.REFUSED_EXIT and run.calls == [] and _bytes(tree) == before
    assert not (tree / "scratch").exists()
    assert "refused, nothing was run: no" in capsys.readouterr().out


def test_the_plan_runs_nothing_and_names_the_command(tree, capsys):
    before, run = _bytes(tree), _profiler({})
    got = dec.refresh(["--wait-quiet", "300"], False, root=tree, run=run, refused=["why"])
    out = capsys.readouterr().out
    assert got == 0 and run.calls == [] and _bytes(tree) == before
    assert "nothing is run" in out and "it would be refused now: why" in out
    assert "LACUNA_DATASET_TESTS_SHARDS=1" in out and "--wait-quiet 300" in out
    assert "scripts/dataset_tests_profile.py" in out


def test_the_profiler_is_started_in_one_share_with_the_longer_limit(tree, monkeypatch):
    monkeypatch.delenv("LACUNA_DATASET_TESTS_TIMEOUT", raising=False)
    monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", "8")
    run = _profiler(None, returncode=1)
    dec.refresh(["--wait-quiet", "5"], True, root=tree, run=run, refused=[], scratch=tree / "s")
    (call,) = run.calls
    assert call["env"]["LACUNA_DATASET_TESTS_SHARDS"] == "1"
    assert call["env"]["LACUNA_DATASET_TESTS_TIMEOUT"] == dec.REFRESH_TIMEOUT_S
    assert call["argv"][1] == "scripts/dataset_tests_profile.py"
    assert call["argv"][-2:] == ["--wait-quiet", "5"]
    out = Path(call["argv"][call["argv"].index("--out") + 1])
    assert tree / "s" in out.parents and not out.is_relative_to(tree / "artifacts")


@pytest.mark.parametrize(
    ("writes", "returncode"),
    [(None, 0), (None, 1), ("in_one_share", 1), ("in_eight", 0), ("other_files", 0)],
)
def test_nothing_is_placed_unless_the_new_record_is_one(tree, monkeypatch, writes, returncode):
    on_file = egp.read_json_representation(tree / dec.ON_FILE)
    body = None
    if writes == "in_one_share":
        body = _in_one_share(on_file)
    elif writes == "in_eight":
        body = copy.deepcopy(on_file)
    elif writes == "other_files":
        body = _in_one_share(on_file)
        body["inputs"]["tests/test_dataset.py"] = "0" * 64
    monkeypatch.setattr(profile, "record_problems", lambda body: [])
    if writes == "in_eight" and on_file["runs"]["memo"]["shards"] == 1:
        pytest.skip("the record on file was made in one share")
    before = _bytes(tree)
    run = _profiler(body, returncode)
    got = dec.refresh([], True, root=tree, run=run, refused=[], scratch=tree / "s")
    assert got == 1 and len(run.calls) == 1 and _bytes(tree) == before


def test_a_record_that_contradicts_itself_is_not_placed(tree):
    on_file = egp.read_json_representation(tree / dec.ON_FILE)
    body = _in_one_share(on_file)  # its shares are one and its rows are of several
    assert dec.accept(body, on_file) and dec.accept(body, on_file)[0].startswith("the new record")
    before = _bytes(tree)
    got = dec.refresh([], True, root=tree, run=_profiler(body), refused=[], scratch=tree / "s")
    assert got == 1 and _bytes(tree) == before


def test_what_a_refresh_places_is_the_record_on_file_the_new_one_and_their_comparison(
    tree, monkeypatch, capsys
):
    on_file_bytes = (tree / dec.ON_FILE).read_bytes()
    new = _in_one_share(egp.load_json_representation(on_file_bytes.decode(), dec.ON_FILE))
    monkeypatch.setattr(profile, "record_problems", lambda body: [])
    run = _profiler(new)
    got = dec.refresh([], True, root=tree, run=run, refused=[], scratch=tree / "s")
    assert got == 0
    assert (tree / dec.ON_FILE).read_bytes() == on_file_bytes  # read, never written
    assert (tree / dec.PAIRED).read_bytes() == on_file_bytes
    assert (tree / dec.ONE_SHARE).read_text() == json.dumps(new, indent=1) + "\n"
    # the comparison is the one its own script gives of the two files as they now are
    check = [
        "--check",
        "--first",
        str(tree / dec.PAIRED),
        "--second",
        str(tree / dec.ONE_SHARE),
        "--out",
        str(tree / dec.REPEAT),
    ]
    assert repeat.main(check) == 0
    body = egp.read_json_representation(tree / dec.REPEAT)
    assert body["first"]["commit"] == body["second"]["commit"] == new["commit"]
    assert body["same_hashed_inputs"] is True
    out = capsys.readouterr().out
    assert "owed now" in out and "by hand" in out
    # nothing but the three files was written under the tree's artifacts
    assert sorted(p.name for p in (tree / dec.DIR).iterdir()) == sorted(
        Path(rel).name for rel in FILES
    )


def test_the_refresh_moves_no_hashed_file_and_the_script_is_not_one():
    assert "scripts/profile_one_share_decision.py" not in profile.INPUTS
    assert not {dec.ONE_SHARE, dec.PAIRED, dec.REPEAT, dec.PAGE} & set(profile.INPUTS)
    # the paths a refresh writes are already placed by the builder: no row is added
    builder = (ROOT / "scripts" / "build_dataset.py").read_text()
    for rel in (dec.ONE_SHARE, dec.PAIRED, dec.REPEAT):
        assert f'"{rel.removeprefix("artifacts/")}"' in builder


def test_the_status_of_the_records_points_at_the_choice_and_the_makefile_names_the_commands():
    rec = fresh.RECORDS["one-share"]
    assert rec["asked"] is False  # D242's status is not changed: a stale one fails nothing
    assert dec.DECISION in rec["when_stale"] and dec.PAGE in rec["when_stale"]
    assert "make dataset-tests-one-share-refresh" in rec["refresh"][0]
    make = (ROOT / "Makefile").read_text()
    phony = make.split(".PHONY:", 1)[1].splitlines()[0].split()
    for target in (
        "dataset-tests-one-share-decision",
        "dataset-tests-one-share-decision-check",
        "dataset-tests-one-share-refresh",
    ):
        assert f"\n{target}:" in make and target in phony, target
    assert "\tuv run python scripts/profile_one_share_decision.py --check\n" in make
    page = (ROOT / "docs" / "REPRODUCE.md").read_text()
    assert dec.PAGE in page and "make dataset-tests-one-share-refresh" in page


def test_run_needs_refresh(capsys):
    with pytest.raises(SystemExit):
        dec.main(["--run"])
    capsys.readouterr()
