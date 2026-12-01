"""`make validate` runs the dataset mutation tests, every one, and none in line.

Until D163 `tests/test_dataset_mutations.py` skipped itself whole wherever `yaml` was
absent, which was every `make install`, every `make validate` and CI. A test of it broken
by a merge was seen only by `make dataset` (D161). Now the `dev` group installs `yaml`,
the file is an error without it, and the first test below runs the file as the publisher
does: one pytest collects, then several run side by side, the test at position p of the
collection in share p mod K (`scripts/pytest_shard.py`, `scripts/publish_dataset.py`).

The publisher's own check on the shares stands (`shard_problems`: each test collected is
run once, by its own share, and none failed). `refusals` adds what a gate needs and an
upload does not: a skipped test is a failure here, since a skip is how the file went
unrun; and every test the file defines must be among those run.

A run of the folder leaves the file out of its own collection (`tests/conftest.py`), so
the tests are run once, in shares. The rest of this file holds that arrangement: what is
left out is this one file and only when it is not named, nothing in the gate narrows what
pytest is given, and no test file skips itself whole for want of a package.

The mutation tests validate a clean build first, and the validator asks git where each
pre-registration was last touched and where its tag points. A clone without that history
(`git clone --depth 1`, which is what `actions/checkout` makes unless told otherwise)
cannot answer, so every mutation test fails there, after minutes. `history_refusals` asks
the same questions first, in under a second, and the gate fails on its answer with the
remedy in the line; it never skips. The last tests hold the workflow to a checkout with
the history and to a limit the gate's own wait fits in (D169).
"""

from __future__ import annotations

import ast
import datetime
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import conftest
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
MUTATIONS = "tests/test_dataset_mutations.py"


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


publish = _load("publish_dataset")
validator = _load("validate_dataset")
WORKFLOW = ROOT / ".github" / "workflows" / "validate.yml"


def defined_tests(path: Path) -> list[str]:
    """The test functions a file defines at its top level, as written."""
    tree = ast.parse(path.read_text())
    return [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test")
    ]


def refusals(ok: bool, tail: str, last: dict, files: tuple[str, ...], defined: list[str]) -> list:
    """Why a run of the shares is not `files` run whole and green; empty if it is.

    `ok`, `tail` and `last` are what `publish.run_tests()` returned and left in
    `publish.LAST_TESTS`. Nothing absent is read as fine: a count that is missing, a test
    with no outcome and a run with no test are each a refusal.
    """
    out = []
    if ok is not True:
        out.append(f"the shares did not pass: {tail}")
    if last.get("tests") != list(files):
        out.append(f"the shares ran {last.get('tests')}, not {list(files)}")
    if last.get("finished_inside_timeout") is not True:
        out.append("the shares did not finish inside the wait")
    if last.get("problems") != []:
        out.append(f"the shares do not add up: {last.get('problems')}")
    per_test = last.get("per_test") or {}
    if not per_test:
        out.append("no test was run, which is never a pass")
    if last.get("collected") != len(per_test) or last.get("passed") != len(per_test):
        out.append(
            f"{last.get('collected')} collected, {last.get('passed')} passed, "
            f"{len(per_test)} with an outcome: the three must be one number"
        )
    if last.get("skipped") != 0:
        out.append(f"{last.get('skipped')} skipped: a skipped mutation test is not a pass here")
    not_passed = sorted(k for k, row in per_test.items() if row.get("outcome") != "passed")
    if not_passed:
        out.append(f"not passed: {not_passed[:5]}")
    stray = sorted(k for k in per_test if k.split("::", 1)[0] not in files)
    if stray:
        out.append(f"tests of another file: {stray[:5]}")
    ran = {k.split("::", 1)[1].split("[", 1)[0] for k in per_test if "::" in k}
    unrun = sorted(set(defined) - ran)
    if not defined:
        out.append("the file defines no test, which is never a pass")
    if unrun:
        out.append(f"defined and not run: {unrun[:5]}")
    return out


def run_in_shares(files: tuple[str, ...], monkeypatch) -> tuple[bool, str, dict]:
    """`publish.run_tests()` on `files` alone: the publisher's split, wait and check."""
    monkeypatch.setattr(publish, "TESTS", files)
    # Options a caller gave this pytest are not passed down: each share must run its tests
    # as written, and an option that names a file or a directory would not mean there what
    # it means here.
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    ok, tail = publish.run_tests()
    return ok, tail, dict(publish.LAST_TESTS)


def _git(*args: str, cwd: Path = ROOT) -> str | None:
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


REMEDY = (
    "this clone lacks history or tags the dataset validator reads: "
    "`git fetch --unshallow --tags` here, `fetch-depth: 0` in a workflow"
)


def history_refusals(root: Path = ROOT) -> list[str]:
    """What the validator will ask git about the frozen registrations and not be told.

    The questions are the validator's own (`check_docs_and_environment` and the Study 5
    check of `scripts/validate_dataset.py`): the commit that last touched each
    registration is its freeze, each registration's tag is at that commit, and the tag of
    the release that holds the raw runs exists. git absent or silent is a refusal. Empty
    means the clean build can pass on this score; it says nothing else about the build.
    """
    out = []
    for doc, commit in validator.FREEZES.items():
        last = _git("log", "-1", "--format=%H", "--", f"docs/{doc}", cwd=root)
        if not last or not last.startswith(commit):
            out.append(f"docs/{doc} last touched at {(last or 'nothing')[:7]}, not {commit}")
    tags = validator.PREREG_TAGS | {validator.STUDY5_PREREG: validator.STUDY5_PREREG_TAG}
    for doc, tag in tags.items():
        at = _git("rev-parse", f"{tag}^{{commit}}", cwd=root)
        if not at or not at.startswith(validator.FREEZES[doc]):
            out.append(f"tag {tag} at {(at or 'nothing')[:7]}, not {validator.FREEZES[doc]}")
    release = validator.STUDY5_RELEASE
    if not _git("rev-parse", "--verify", "--quiet", f"refs/tags/{release}", cwd=root):
        out.append(f"no tag {release}")
    if out:
        shallow = _git("rev-parse", "--is-shallow-repository", cwd=root)
        out.insert(0, f"{REMEDY} (shallow: {shallow or 'git did not say'})")
    return out


def record(ok: bool, tail: str, last: dict, found: list) -> dict:
    """What one run of the gate did, for LACUNA_MUTATION_SHARES_REPORT."""
    status = _git("status", "--porcelain")
    return {
        "what": (
            "one run of tests/test_mutations_in_validate.py::"
            "test_every_dataset_mutation_test_runs_once_and_passes_in_shares, written because "
            "LACUNA_MUTATION_SHARES_REPORT was set. wall_s is of one machine under whatever "
            "else it ran (see the load average); cpu_s is what the tests used, summed over "
            "tests, and leaves out each pytest's start and collection. Neither is effort."
        ),
        "made_at": {
            "commit": _git("rev-parse", "HEAD"),
            "tree_clean": None if status is None else status == "",
            "utc": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "ok": ok,
        "line": tail,
        "refusals": found,
        "run": last,
    }


# --- the gate itself -------------------------------------------------------------


def test_every_dataset_mutation_test_runs_once_and_passes_in_shares(monkeypatch, request):
    """The long one: minutes of processor time, split over the processors there are.

    LACUNA_DATASET_TESTS_SHARDS sets how many shares and LACUNA_DATASET_TESTS_TIMEOUT may
    lengthen the wait on a busy machine; neither can skip a test.
    """
    files = (MUTATIONS,)
    # Asked first: without the history every share fails on the clean build, minutes later
    # and with a line that names no remedy. A failure either way, never a skip.
    assert history_refusals() == []
    ok, tail, last = run_in_shares(files, monkeypatch)
    request.config.stash[conftest.SHARES_KEY] = {"line": tail}
    found = refusals(ok, tail, last, files, defined_tests(ROOT / MUTATIONS))
    report = os.environ.get("LACUNA_MUTATION_SHARES_REPORT", "").strip()
    if report:
        # A record of this run, passed or not. Nothing reads it to decide anything.
        Path(report).write_text(json.dumps(record(ok, tail, last, found), indent=1) + "\n")
    assert found == []
    assert last["shards"] == min(publish.tests_shards(), last["collected"])


# --- what `refusals` refuses -----------------------------------------------------

FILES = ("tests/t.py",)
NAMES = ["test_a", "test_b", "test_c"]


def _green() -> dict:
    ids = [
        "tests/t.py::test_a",
        "tests/t.py::test_b[x]",
        "tests/t.py::test_b[y]",
        "tests/t.py::test_c",
    ]
    return {
        "tests": list(FILES),
        "collected": 4,
        "passed": 4,
        "skipped": 0,
        "finished_inside_timeout": True,
        "problems": [],
        "per_test": {i: {"outcome": "passed"} for i in ids},
    }


def test_a_green_run_of_every_defined_test_is_not_refused():
    assert refusals(True, "4 passed", _green(), FILES, NAMES) == []


def _skip_one(last):
    last["per_test"]["tests/t.py::test_c"]["outcome"] = "skipped"
    last["passed"], last["skipped"] = 3, 1


def _skip_one_and_say_nothing(last):
    last["per_test"]["tests/t.py::test_c"]["outcome"] = "skipped"


def _fail_one(last):
    last["per_test"]["tests/t.py::test_a"]["outcome"] = "failed"


def _lose_an_outcome(last):
    del last["per_test"]["tests/t.py::test_a"]["outcome"]


def _run_nothing(last):
    last.update({"per_test": {}, "collected": 0, "passed": 0})


def _drop_a_defined_test(last):
    del last["per_test"]["tests/t.py::test_c"]
    last["collected"] = last["passed"] = 3


def _drop_the_counts(last):
    del last["collected"], last["passed"]


def _drop_the_skip_count(last):
    del last["skipped"]


def _leave_problems(last):
    last["problems"] = ["share 0/2: pytest exited 1"]


def _no_word_on_problems(last):
    del last["problems"]


def _run_out_the_wait(last):
    last["finished_inside_timeout"] = False


def _no_word_on_the_wait(last):
    del last["finished_inside_timeout"]


def _run_another_file(last):
    last["tests"] = ["tests/other.py"]


def _add_a_stray_test(last):
    last["per_test"]["tests/other.py::test_z"] = {"outcome": "passed"}
    last["collected"] = last["passed"] = 5


@pytest.mark.parametrize(
    "spoil",
    [
        _skip_one,
        _skip_one_and_say_nothing,
        _fail_one,
        _lose_an_outcome,
        _run_nothing,
        _drop_a_defined_test,
        _drop_the_counts,
        _drop_the_skip_count,
        _leave_problems,
        _no_word_on_problems,
        _run_out_the_wait,
        _no_word_on_the_wait,
        _run_another_file,
        _add_a_stray_test,
    ],
    ids=lambda f: f.__name__.lstrip("_"),
)
def test_a_run_that_is_not_whole_and_green_is_refused(spoil):
    last = _green()
    spoil(last)
    assert refusals(True, "4 passed", last, FILES, NAMES)


def test_a_run_the_publisher_failed_is_refused_whatever_else_it_says():
    assert refusals(False, "outlasted", _green(), FILES, NAMES)
    assert refusals(None, "", _green(), FILES, NAMES)
    assert refusals(True, "", {}, FILES, NAMES)
    assert refusals(True, "4 passed", _green(), FILES, [])
    assert refusals(True, "4 passed", _green(), FILES, [*NAMES, "test_never_collected"])


# --- end to end, on a test file made here ------------------------------------------

FIVE = "\n".join(f"def test_{c}():\n    assert True\n" for c in "abcde")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A tree with one test file, run in place of the mutation tests (as
    tests/test_dataset_shards.py does: the real file would take minutes each time)."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    monkeypatch.delenv("LACUNA_DATASET_TESTS_TIMEOUT", raising=False)
    monkeypatch.setenv("LACUNA_DATASET_TESTS_SHARDS", "2")
    files = ("tests/test_small.py",)

    def run(body: str) -> list:
        path = tmp_path / "tests" / "test_small.py"
        path.write_text(body)
        ok, tail, last = run_in_shares(files, monkeypatch)
        return refusals(ok, tail, last, files, defined_tests(path))

    return run


def test_a_small_green_file_passes_the_gate_and_is_split_the_same_way_twice(project):
    assert project(FIVE) == []
    first = {k: v["outcome"] for k, v in publish.LAST_TESTS["per_test"].items()}
    shares = [s["tests"] for s in publish.LAST_TESTS["per_shard"]]
    assert shares == [3, 2] and len(first) == 5
    assert project(FIVE) == []
    assert {k: v["outcome"] for k, v in publish.LAST_TESTS["per_test"].items()} == first
    assert [s["tests"] for s in publish.LAST_TESTS["per_shard"]] == shares


def test_a_skipped_test_passes_the_publisher_and_fails_the_gate(project):
    found = project("import pytest\n\n\ndef test_s():\n    pytest.skip('not here')\n\n\n" + FIVE)
    # The publisher counts it and goes on (tests/test_dataset_shards.py); the gate does not.
    assert publish.LAST_TESTS["problems"] == [] and publish.LAST_TESTS["skipped"] == 1
    assert any("skipped" in line for line in found), found


def test_a_file_that_skips_itself_whole_fails_the_gate(project):
    found = project("import pytest\n\npytest.importorskip('no_such_package_here')\n\n" + FIVE)
    assert found and any("did not pass" in line for line in found), found


def test_a_file_that_cannot_import_a_package_fails_the_gate(project):
    found = project("import no_such_package_here  # noqa: F401\n\n" + FIVE)
    assert found and any("collection failed" in line for line in found), found


def test_a_failing_test_fails_the_gate_and_is_named(project):
    found = project(FIVE.replace("def test_d():\n    assert True", "def test_d():\n    assert 0"))
    assert any("test_d: failed" in line for line in found), found


def test_options_given_to_the_outer_pytest_do_not_reach_the_shares(project, monkeypatch):
    # With `-k test_a` passed down, four of the five would be deselected in every share.
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k test_a")
    assert project(FIVE) == []
    assert publish.LAST_TESTS["passed"] == 5


# --- what a run of the folder leaves out, and only then ------------------------------


def _config(start: Path, *args: str) -> SimpleNamespace:
    return SimpleNamespace(args=list(args), invocation_params=SimpleNamespace(dir=start))


def test_the_one_file_left_out_is_the_one_run_in_shares():
    assert conftest.RUN_IN_SHARES == (Path(MUTATIONS).name,)
    assert (ROOT / MUTATIONS).is_file() and conftest.HERE == ROOT / "tests"
    assert MUTATIONS in publish.TESTS


@pytest.mark.parametrize("args", [(), ("tests",), ("tests/",), (".",), ("tests/test_dataset.py",)])
def test_the_file_is_left_out_when_pytest_walks_to_it(args):
    path = ROOT / MUTATIONS
    assert conftest.pytest_ignore_collect(path, _config(ROOT, *args)) is True


@pytest.mark.parametrize(
    ("start", "arg"),
    [
        (ROOT, MUTATIONS),
        (ROOT, f"{MUTATIONS}::test_the_clean_build_passes"),
        (ROOT, str(ROOT / MUTATIONS)),
        (ROOT / "tests", "test_dataset_mutations.py"),
        (ROOT / "docs", "../tests/test_dataset_mutations.py"),
    ],
    ids=["from-the-root", "one-test-of-it", "absolute", "from-its-folder", "from-a-sibling"],
)
def test_the_file_is_collected_when_it_is_named(start, arg):
    path = ROOT / MUTATIONS
    assert conftest.pytest_ignore_collect(path, _config(start, arg)) is None
    assert conftest.pytest_ignore_collect(path, _config(start, "tests/test_cli.py", arg)) is None


def test_no_other_file_is_ever_left_out():
    for path in sorted((ROOT / "tests").glob("*.py")):
        if path.name not in conftest.RUN_IN_SHARES:
            assert conftest.pytest_ignore_collect(path, _config(ROOT, "tests")) is None, path
    # A file of the same name somewhere else is not this one.
    other = ROOT / "scripts" / Path(MUTATIONS).name
    assert conftest.pytest_ignore_collect(other, _config(ROOT, "scripts")) is None


def test_this_run_did_not_also_collect_the_file_in_line(request):
    config = request.config
    inline = [i.nodeid for i in request.session.items if i.nodeid.startswith(MUTATIONS + "::")]
    if not conftest.named_on_the_command_line(ROOT / MUTATIONS, config):
        assert inline == []


def test_pytest_itself_leaves_the_file_out_of_a_folder_and_runs_it_by_name(tmp_path):
    """The hook, asked of a real pytest on a small tree with this folder's conftest."""
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "conftest.py").write_text((ROOT / "tests" / "conftest.py").read_text())
    (tests / Path(MUTATIONS).name).write_text("def test_long():\n    assert True\n")
    (tests / "test_other.py").write_text("def test_short():\n    assert True\n")
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}

    def collected(*args: str, cwd: Path = tmp_path) -> list[str]:
        cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
        done = subprocess.run(
            [*cmd, "--rootdir", str(tmp_path), *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return sorted(ln.rsplit("::", 1)[1] for ln in done.stdout.splitlines() if "::" in ln)

    assert collected() == ["test_short"]
    assert collected("tests") == ["test_short"]
    assert collected(MUTATIONS) == ["test_long"]
    assert collected(f"{MUTATIONS}::test_long") == ["test_long"]
    assert collected(Path(MUTATIONS).name, cwd=tests) == ["test_long"]
    assert collected("tests/test_other.py", MUTATIONS) == ["test_long", "test_short"]


# --- nothing in the gate narrows the run, and nothing skips a file whole -------------


def _recipe(target: str) -> list[str]:
    makefile = (ROOT / "Makefile").read_text()
    body = re.search(rf"(?m)^{re.escape(target)}:.*\n((?:\t.*\n)+)", makefile).group(1)
    return [line.strip() for line in body.splitlines()]


def test_make_validate_runs_the_whole_folder_with_nothing_narrowed():
    assert _recipe("test") == ["uv run pytest -q"]
    assert "$(MAKE) test" in _recipe("validate")
    ini = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]
    assert ini["testpaths"] == ["tests"]
    # No option of the project's own takes a test out of the run.
    assert "addopts" not in ini and not (ROOT / "pytest.ini").exists()
    assert not (ROOT / "tox.ini").exists() and not (ROOT / "setup.cfg").exists()
    assert not (ROOT / "conftest.py").exists()
    hooks = (ROOT / "tests" / "conftest.py").read_text()
    for word in ("collect_ignore", "pytest_collection_modifyitems", "pytest_deselected", "skip("):
        assert word not in hooks, word


def test_the_dev_group_installs_what_the_mutation_tests_import():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert any(re.match(r"pyyaml\b", dep) for dep in project["dependency-groups"]["dev"])
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    (own,) = [p for p in lock["package"] if p["name"] == "lacuna-mse"]
    assert {"name": "pyyaml"} in own["dev-dependencies"]["dev"]
    # The workflow installs that group and runs the gate (tests/test_ci_hermetic.py holds
    # the two commands); `make install` is the group.
    assert _recipe("install") == ["uv sync --group dev"]


def test_the_mutation_file_cannot_skip_itself_or_a_test():
    text = (ROOT / MUTATIONS).read_text()
    assert re.search(r"(?m)^import yaml\b", text)
    for shape in (r"importor" + "skip", r"pytest\.skip\(", r"mark\.skip", r"\bxfail\b"):
        assert not re.search(shape, text), shape


def test_no_test_file_skips_itself_whole_for_want_of_a_package():
    """A module-level `importorskip` turns a missing package into a file nobody ran, with
    exit status 0. Inside a test function it skips that test and pytest's count says so."""
    whole = [
        p.name
        for p in sorted((ROOT / "tests").glob("*.py"))
        if re.search(r"(?m)^(\w+ = )?pytest\.importor" + r"skip\(", p.read_text())
        or "allow_module_" + "level" in p.read_text()
    ]
    assert whole == []


# --- the history the mutation tests need, and the workflow that must fetch it (D169) --


def test_this_clone_has_the_history_and_tags_the_validator_reads():
    """Fast, and first to say why: in a shallow clone the long test fails on the same line."""
    assert history_refusals() == []


def test_the_history_check_asks_about_every_registration_the_validator_pins():
    assert set(validator.FREEZES) == {*validator.PREREGISTRATIONS, validator.STUDY5_PREREG}
    assert set(validator.PREREG_TAGS) <= set(validator.FREEZES)
    text = (SCRIPTS / "validate_dataset.py").read_text()
    # The validator's questions, by the words it asks them in. One added there is added here.
    assert len(re.findall(r"last_commit\(f\"docs/", text)) == 2
    # Three of a tag; the fourth `rev-parse` names HEAD for the report and needs no history.
    asked = re.findall(r"_git\(\"rev-parse\", ([^)]*)\)", text)
    assert len([a for a in asked if "HEAD" not in a]) == 3 and len(asked) == 4, asked
    # Every way the validator asks git anything: a new verb is read before it is allowed.
    verbs = set(re.findall(r"_git\(\"([a-z-]+)\"", text))
    assert verbs == {"log", "ls-files", "rev-parse", "show", "status"}, verbs
    assert validator.last_commit.__code__.co_names == ("_git", "strip")


def _clone(tmp_path: Path, name: str, *options: str) -> Path:
    """A clone of this repository's HEAD with no files checked out; git alone is asked."""
    if _git("rev-parse", "HEAD") is None:
        pytest.fail("git cannot read this repository, which the gate needs")
    there = tmp_path / name
    done = subprocess.run(
        ["git", "clone", "--quiet", "--no-checkout", *options, ROOT.as_uri(), str(there)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert done.returncode == 0, done.stderr
    return there


def test_a_clone_of_one_commit_without_tags_is_refused_and_told_the_remedy(tmp_path):
    """What `actions/checkout` gives by default, made here: the gate must fail on it."""
    there = _clone(tmp_path, "shallow", "--depth", "1", "--no-tags")
    assert _git("rev-parse", "--is-shallow-repository", cwd=there) == "true"
    found = history_refusals(there)
    assert found[0].startswith(REMEDY) and "shallow: true" in found[0], found
    assert "fetch-depth: 0" in found[0] and "--unshallow --tags" in found[0]
    # Every registration and every tag is named: none is found in one commit.
    wanted = len(validator.FREEZES) + len(validator.PREREG_TAGS) + 2
    assert len(found) == 1 + wanted, found


def test_the_history_without_the_tags_is_refused(tmp_path):
    there = _clone(tmp_path, "untagged", "--no-tags")
    found = history_refusals(there)
    assert found and all("tag" in line for line in found[1:]), found
    assert "shallow: false" in found[0]
    assert len(found) == 1 + len(validator.PREREG_TAGS) + 2, found


def test_a_folder_that_is_no_repository_is_refused(tmp_path):
    env_free = tmp_path / "plain"
    env_free.mkdir()
    # Under a parent that is a repository git would answer for the parent; tmp_path is not.
    if _git("rev-parse", "--show-toplevel", cwd=env_free) is not None:
        pytest.fail("the scratch folder is inside a repository; this test cannot ask its question")
    found = history_refusals(env_free)
    assert found and "git did not say" in found[0], found


def _workflow() -> dict:
    import yaml

    return yaml.safe_load(WORKFLOW.read_text())


def _steps() -> list[dict]:
    jobs = _workflow()["jobs"]
    assert list(jobs) == ["validate"], "a second job needs its own checkout held here"
    return jobs["validate"]["steps"]


def test_the_workflow_checks_out_the_whole_history_with_its_tags():
    """`fetch-depth: 0` is every commit and every tag; the default is one commit, in which
    the gate cannot pass (run 46612946496 of `61f205b`, D169)."""
    checkouts = [s for s in _steps() if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkouts) == 1
    given = checkouts[0].get("with") or {}
    assert given.get("fetch-depth") == 0, given
    # Nothing given narrows what depth 0 fetches.
    assert set(given) <= {"fetch-depth"}, given


def test_the_workflow_limit_is_twice_the_wait_of_the_shares():
    """The shares may take `TESTS_TIMEOUT_S` before the gate refuses them by name. A job
    cancelled sooner ends with no line from the gate, which is how D163's first run in CI
    ended. Twice the wait leaves the rest of the gate as long again."""
    job = _workflow()["jobs"]["validate"]
    limit = job.get("timeout-minutes")
    assert isinstance(limit, int) and limit * 60 >= 2 * publish.TESTS_TIMEOUT_S, limit
    # The workflow sets nothing that changes how the shares are split or how long they wait.
    text = WORKFLOW.read_text()
    assert "LACUNA_" not in text and "PYTEST_ADDOPTS" not in text


def test_no_step_of_the_workflow_may_fail_quietly_or_be_left_out():
    job = _workflow()["jobs"]["validate"]
    assert "continue-on-error" not in job and "if" not in job
    for step in _steps():
        assert "continue-on-error" not in step and "if" not in step, step
        assert "timeout-minutes" not in step, step


def test_the_subgroup_runs_this_file_whole_and_validate_does_not_lean_on_it():
    """`make validate-mutations` is the gate's long part alone, for a person at work on the
    dataset. `make validate` still reaches it through `make test`, not through this."""
    assert _recipe("validate-mutations") == ["uv run pytest -q tests/test_mutations_in_validate.py"]
    assert _recipe("validate") == ["$(MAKE) lint", "$(MAKE) test", "$(MAKE) privacy-gate"]
