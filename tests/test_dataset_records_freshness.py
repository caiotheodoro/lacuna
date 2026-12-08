"""Which records of the dataset are of this tree, what each reads, and the order (D242).

`scripts/dataset_records_freshness.py` judges each record by the rule its own script
already has and adds what lies between them: what a build reads (found by an audited
build, not typed), the order that follows from it, and what a branch would move.

Held here: the audit on a builder made for the test (a file read, a directory listed, a
module found, a file only tested for), the audit on the real builder (seconds), how a
branch's files are set against it, the order, the commands that are run and the ones
left. Nothing here runs the dataset tests.

Not held here, on purpose: that any record is current. That is a fact about a tree, and
this file holds only that the script's answer is the answer of each record's own rule.
"""

from __future__ import annotations

import importlib.util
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


fr = _load("dataset_records_freshness")
staleness = _load("dataset_tests_profile_staleness")
profile = _load("dataset_tests_profile")
egp = _load("evidence_growth_policy")

TOY_BUILDER = """
from pathlib import Path
import helper

ROOT = Path(__file__).resolve().parents[1]

def build(out):
    out.mkdir(parents=True)
    text = (ROOT / "data" / "a.txt").read_text() + helper.WORD
    names = sorted(p.name for p in (ROOT / "data").iterdir())
    there = (ROOT / "data" / "only-tested.txt").exists()
    (out / "built.txt").write_text(f"{text} {names} {there}")
    (out / "built.txt").read_text()
"""


@pytest.fixture
def toy(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "other").mkdir()
    (tmp_path / "scripts" / "build_dataset.py").write_text(TOY_BUILDER)
    (tmp_path / "scripts" / "helper.py").write_text("WORD = 'w'\n")
    (tmp_path / "data" / "a.txt").write_text("a")
    (tmp_path / "data" / "b.txt").write_text("b")
    (tmp_path / "other" / "c.txt").write_text("c")
    return tmp_path


def test_the_audit_names_what_a_builder_read_and_listed_and_nothing_it_wrote(toy):
    tr = fr.trace(toy)
    assert tr["files_read"] == ["data/a.txt", "scripts/build_dataset.py", "scripts/helper.py"]
    assert tr["directories_listed"] == ["data"]
    assert "scripts" in tr["directories_searched_for_modules"]
    assert tr["commands"] == [] and tr["outside_the_tree"] > 0
    # the scratch is gone, and the file only tested for is a limit that is said
    assert not list(toy.glob(fr.SCRATCH_PREFIX + "*"))
    assert any("presence is tested" in line for line in tr["limits"])


def test_a_builder_that_fails_is_no_trace(toy):
    (toy / "data" / "a.txt").unlink()
    with pytest.raises(RuntimeError, match="the audited build failed"):
        fr.trace(toy)
    assert not list(toy.glob(fr.SCRATCH_PREFIX + "*"))


def test_a_branch_is_set_against_what_the_builder_read(toy):
    tr = fr.trace(toy)
    tr["commands"] = [
        fr.git_question(["git", "log", "-1", "--format=%H", "--", "docs/FROZEN.md"]),
        fr.git_question(["git", "ls-files", "tracked"]),
    ]
    changes = [
        ("M", "data/a.txt"),  # read
        ("M", "data/b.txt"),  # listed and never opened: a change of content is not seen
        ("A", "data/new.txt"),  # added to a directory the build lists
        ("A", "data/sub/deep.txt"),  # in a new directory under one
        ("D", "data/b.txt"),
        ("A", "other/new.txt"),  # a directory the build never listed
        ("M", "other/c.txt"),
        ("A", "scripts/new_script.py"),  # listed by the import system alone
        ("M", "docs/FROZEN.md"),  # git is asked for its last commit
        ("A", "tracked/x.json"),  # git is asked which files it tracks there
        ("M", "tracked/y.json"),
        ("M", "uv.lock"),
    ]
    got = {(r["change"], r["path"]): r["why"] for r in fr.build_reasons(tr, changes, toy)}
    assert set(got) == {
        ("M", "data/a.txt"),
        ("A", "data/new.txt"),
        ("A", "data/sub/deep.txt"),
        ("D", "data/b.txt"),
        ("M", "docs/FROZEN.md"),
        ("A", "tracked/x.json"),
        ("M", "uv.lock"),
    }
    assert got[("M", "data/a.txt")] == "read by the build"
    assert "data/, which the build lists" in got[("A", "data/sub/deep.txt")]
    assert "last commit" in got[("M", "docs/FROZEN.md")]
    assert "environment" in got[("M", "uv.lock")]
    assert fr.build_reasons(tr, [("M", "other/c.txt"), ("M", "README.md")], toy) == []


def test_a_command_of_the_builder_is_read_by_its_words():
    q = fr.git_question
    assert q(["/usr/bin/git", "rev-parse", "--short", "HEAD"])["kind"] == "stamp"
    assert q(["git", "status", "--porcelain"])["kind"] == "stamp"
    assert q(["git", "ls-files", "artifacts"]) == {
        "argv": ["git", "ls-files", "artifacts"],
        "kind": "tracked",
        "path": "artifacts",
    }
    assert q(["git", "log", "-1", "--format=%H", "--", "docs/X.md"])["path"] == "docs/X.md"
    # a question this script does not know, and one that is not git's, are said as such
    assert q(["git", "log", "-3"])["kind"] == "unread"
    assert q(["git", "ls-files"])["kind"] == "unread"
    assert q(["curl", "https://example.invalid"])["kind"] == "not-git"
    # started inside the folder being built: it reads the build, and is cut to one line
    inside = q(["/some/where/python", "-c", "import json\nprint(1)"], in_the_build=True)
    assert inside == {"argv": ["python", "-c", "import json"], "kind": "in-the-build", "path": None}


def test_the_names_whose_code_differs_leave_comments_and_layout_aside():
    old = "A = {'x': 1}\n\n\ndef f():\n    return 1\n\n\ndef g():\n    return 2\n"
    assert fr.definitions_moved(old, old.replace("def f", "# a comment\ndef f")) == []
    assert fr.definitions_moved(old, old.replace("{'x': 1}", "{'x': 1, 'y': 2}")) == ["A"]
    assert fr.definitions_moved(old, old.replace("return 2", "return 3")) == ["g"]
    assert fr.definitions_moved(old, old + "\n\ndef h():\n    pass\n") == ["h"]
    assert fr.definitions_moved(old, old + "\nimport os\n") == ["<statement>"]
    assert fr.definitions_moved(None, old) is None
    assert fr.definitions_moved(old, "def (:\n") is None


@pytest.fixture(scope="module")
def real_trace():
    return fr.trace()


def test_the_real_build_reads_tracked_files_and_asks_nothing_this_script_cannot_read(real_trace):
    tr = real_trace
    read = set(tr["files_read"])
    assert {
        "scripts/build_dataset.py",
        "docs/DATASET-CAVEATS.md",
        "docs/PRE-REGISTRATION.md",
    } <= read
    assert any(p.startswith("src/lacuna/") for p in read)
    assert "artifacts" in tr["directories_listed"]
    # every command is one whose answer this script knows the cause of
    assert {c["kind"] for c in tr["commands"]} == {
        "in-the-build",
        "last-commit",
        "tracked",
        "stamp",
    }
    # nothing local: a build that read an untracked file could not be judged from git
    tracked = set(
        subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.splitlines()
    )
    if tracked:
        assert not sorted(read - tracked)


def test_the_order_puts_what_a_build_reads_before_the_dry_run_and_the_release_last(real_trace):
    got = fr.order(real_trace)
    assert sorted(got) == sorted(fr.RECORDS) and got[-1] == "release"
    assert got.index("caveats-page") < got.index("dry-run")
    assert got.index("profile") < got.index("profile-doc")
    assert got.index("one-share") < got.index("repeat")
    # read from the trace, not typed: a build that read the profile's lines would put
    # them before the dry run too
    assert got == fr.order(None)
    with_doc = {**real_trace, "files_read": [*real_trace["files_read"], "docs/REPRODUCE.md"]}
    later = fr.order(with_doc)
    assert later.index("profile-doc") < later.index("dry-run")
    assert "profile-doc" in fr._upstream("dry-run", with_doc)
    assert "profile-doc" not in fr._upstream("dry-run", real_trace)


def test_the_records_table_is_the_scripts_own(real_trace):
    assert fr.RECORDS["profile"]["reads"] == profile.INPUTS
    assert fr.RECORDS["one-share"]["asked"] is False
    assert all(rec["refresh"] and rec["when_stale"] for rec in fr.RECORDS.values())
    for rec in fr.RECORDS.values():
        for path in rec["paths"]:
            assert (ROOT / path).is_file(), path
        for argv in rec["light"] or []:
            assert (ROOT / argv[0]).is_file()
    # what a refresh in seconds runs is never the profile, the dry run or the holder
    assert {k for k, r in fr.RECORDS.items() if r["light"]} == {
        "caveats-page",
        "profile-doc",
        "repeat",
    }
    # this script and its tests are no input of a record: adding them makes none stale
    assert "scripts/dataset_records_freshness.py" not in profile.INPUTS
    assert "scripts/dataset_records_freshness.py" not in real_trace["files_read"]


def _judges(**verdicts):
    def judge(verdict):
        return lambda: {"verdict": verdict, "said": [f"said {verdict}"]}

    return {key: judge(verdicts.get(key, "current")) for key in fr.RECORDS}


def test_the_status_orders_the_plan_and_says_what_waits(real_trace):
    got = fr.status(
        _judges(profile="stale", **{"caveats-page": "stale", "one-share": "stale"}), real_trace
    )
    assert got["not_current"] == ["caveats-page", "profile"]  # one-share is not asked for
    by = {r["record"]: r for r in got["records"]}
    assert by["profile-doc"]["after_not_current"] == ["profile"]
    assert by["dry-run"]["after_not_current"] == ["caveats-page"]
    assert set(by["release"]["after_not_current"]) == {"caveats-page", "profile"}
    assert by["repeat"]["after_not_current"] == []
    said = "\n".join(fr.status_said(got))
    assert said.index("1. caveats-page") < said.index("2. profile")
    assert "then ask again" in said and "dry-run" in said.split("then ask again")[1]
    assert "make dataset-records-refresh-light" in said
    clean = fr.status(_judges(), real_trace)
    assert clean["not_current"] == []
    assert fr.plan_said(clean) == [
        "nothing to run: every record asked for is a record of this tree"
    ]


def test_the_refresh_in_seconds_runs_the_owning_scripts_in_order_and_leaves_what_waits(
    monkeypatch, real_trace
):
    monkeypatch.setattr(fr, "trace", lambda: real_trace)
    ran = []

    def run(*argv):
        ran.append(argv)
        return 0, ["wrote"]

    judges = _judges(
        profile="stale",
        repeat="stale",
        **{"caveats-page": "stale", "profile-doc": "stale", "dry-run": "stale"},
    )
    rc, said = fr.refresh_light(judges, run)
    # the page and the comparison are written; the profile's lines wait for the profile,
    # and the profile, the dry run and the holder are never run from here
    assert rc == 0
    assert ran == [
        ("scripts/dataset_card_caveats.py",),
        ("scripts/dataset_tests_profile_repeat.py",),
    ]
    assert any(line.startswith("profile-doc: left, it reads profile") for line in said)
    rc, said = fr.refresh_light(_judges(), run)
    assert (rc, said) == (0, ["nothing that takes seconds is stale"])
    rc, _ = fr.refresh_light(_judges(repeat="stale"), lambda *argv: (1, ["refused"]))
    assert rc == 1


def test_the_answer_at_this_tree_is_each_records_own(real_trace):
    """One real pass (seconds: one build). Nothing is asserted to be current."""
    got = fr.status(tr=real_trace)
    by = {r["record"]: r for r in got["records"]}
    assert {r["verdict"] for r in got["records"]} <= {"current", "stale"}
    body = egp.read_json_representation(ROOT / "artifacts" / "dataset_tests" / "profile.json")
    own = staleness.status(body)
    assert by["profile"]["verdict"] == own["verdict"]
    assert [m["path"] for m in by["profile"]["moved"]] == [m["path"] for m in own["moved_inputs"]]
    for m in by["profile"]["moved"]:
        assert m["names_moved"] is None or m["names_moved"] == sorted(m["names_moved"])
    # the generated files `make test` holds are held here to the same answer
    assert by["caveats-page"]["verdict"] == "current"
    assert by["profile-doc"]["verdict"] == "current"
    assert by["repeat"]["verdict"] == "current"
    assert got["build_reads"]["records_among_them"] == ["caveats-page"]
    assert got["not_current"] == [
        r["record"] for r in got["records"] if r["asked"] and r["verdict"] != "current"
    ]


def _git(repo, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip


def test_a_branch_is_read_against_its_merge_base(tmp_path, monkeypatch):
    doc = _load("dataset_tests_profile_doc")
    page = f"words\n{doc.BEGIN}\nthe lines\n{doc.END}\nmore\n"
    repo = tmp_path
    _git(repo, "init", "-q", "-b", "main")
    for rel, text in {
        "docs/REPRODUCE.md": page,
        "scripts/build_dataset.py": "NOT_SHIPPED = {'a': 'why'}\n\n\ndef build():\n    return 1\n",
        "artifacts/robustness/one.json": "{}\n",
        "README.md": "x\n",
    }.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "lane")
    (repo / "docs/REPRODUCE.md").write_text(page.replace("more", "more words"))
    (repo / "scripts/build_dataset.py").write_text(
        "NOT_SHIPPED = {'a': 'why', 'b': 'why'}\n\n\ndef build():\n    return 1\n"
    )
    (repo / "artifacts/robustness/two.json").write_text("{}\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "lane")
    _git(repo, "checkout", "-q", "-b", "prose", "main")
    (repo / "README.md").write_text("y\n")
    _git(repo, "commit", "-q", "-am", "prose")
    _git(repo, "checkout", "-q", "-b", "lines", "main")
    (repo / "docs/REPRODUCE.md").write_text(page.replace("the lines", "other lines"))
    _git(repo, "commit", "-q", "-am", "lines")
    _git(repo, "checkout", "-q", "main")
    (repo / "README.md").write_text("z\n")
    _git(repo, "commit", "-q", "-am", "main moves on")
    monkeypatch.setattr(fr, "ROOT", repo)
    tr = {
        "files_read": ["scripts/build_dataset.py", "artifacts/robustness/one.json"],
        "directories_listed": ["artifacts", "artifacts/robustness"],
        "commands": [],
    }
    fork, changes = fr.changes_of("lane", "main")
    assert len(fork) == 40 and sorted(changes) == [
        ("A", "artifacts/robustness/two.json"),
        ("M", "docs/REPRODUCE.md"),
        ("M", "scripts/build_dataset.py"),
    ]
    got = fr.forecast(["lane", "prose", "lines"], "main", tr)
    lane, prose, lines = got["branches"]
    # the page edited outside the generated lines moves nothing; the builder's table does
    assert set(lane["moves"]) == {"profile", "one-share", "dry-run", "release"}
    assert lane["moves"]["profile"] == [
        {
            "path": "scripts/build_dataset.py",
            "why": "read by the record's rule",
            "names_moved": ["NOT_SHIPPED"],
        }
    ]
    assert {r["path"] for r in lane["moves"]["dry-run"]} == {
        "artifacts/robustness/two.json",
        "scripts/build_dataset.py",
    }
    assert set(prose["moves"]) == {"release"}
    assert set(lines["moves"]) == {"profile-doc", "release"}
    assert got["records_a_merge_moves"] == [
        "profile",
        "profile-doc",
        "one-share",
        "dry-run",
        "release",
    ]
    assert got["branches_by_record"]["profile"] == ["lane"]
    said = "\n".join(fr.forecast_said(got))
    assert "prose at" in said and "moves no dataset record but the release records" in said
    assert "top-level names whose code differs: NOT_SHIPPED" in said
    assert "alone decides" in said and "inferred" in said
    assert "nothing is said" in "\n".join(fr.forecast_said(fr.forecast([], "main", tr)))


def test_the_makefile_and_the_page_name_the_commands():
    make = (ROOT / "Makefile").read_text()
    phony = make.split(".PHONY:", 1)[1].splitlines()[0].split()
    for target in (
        "dataset-records-status",
        "dataset-records-forecast",
        "dataset-records-trace",
        "dataset-records-refresh-light",
    ):
        assert f"\n{target}:" in make and target in phony, target
    assert "scripts/dataset_records_freshness.py" in (ROOT / "docs" / "REPRODUCE.md").read_text()
    # every command a record names for its refresh is a target of the Makefile
    for rec in fr.RECORDS.values():
        for line in rec["refresh"]:
            for word in line.replace("`", " ").split("make ")[1:]:
                target = word.split()[0]
                assert f"\n{target}:" in make, target
