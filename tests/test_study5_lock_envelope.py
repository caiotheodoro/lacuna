"""scripts/study5_lock_envelope.py: this tree's `uv.lock` against study 5's (D169, post hoc).

The registered hash is not this tree's and is not made to be. What is held here: the
record (`tests/fixtures/repro/study5_lock_envelope.json`) is what the two files give; the
registered file can be put together from the tree's file and the record, with the
registered SHA-256, in a clone that has no tag; the difference is inside the declared
envelope; and a lock file changed in any other way is outside it.

No test here is skipped where the tag is absent: the record carries what the tag would give,
and the hash says it is the same file.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study5_lock_envelope as env  # noqa: E402

RECOMPUTE = ROOT / "artifacts" / "robustness" / "study5-recompute.json"


@pytest.fixture(scope="module")
def record() -> dict:
    return json.loads(env.OUT.read_text())


@pytest.fixture(scope="module")
def hashes() -> dict:
    return env.registered_hashes()


@pytest.fixture(scope="module")
def current() -> str:
    return env.LOCK.read_bytes().decode()


@pytest.fixture(scope="module")
def registered(record, current) -> str:
    """The registered lock file, from the tree's file and the record alone."""
    return env.apply_patch(current, record["lines"]["differ"])


# The registered file --------------------------------------------------------------------


def test_the_registration_gives_one_hash_for_the_lock_file_in_both_places(hashes, record):
    reg = json.loads(env.REGISTERED.read_text())
    assert hashes["lock"] == reg["lock_sha256"] == hashes["listed"]["uv.lock"]
    assert record["registered"]["sha256"] == hashes["lock"]


def test_the_record_and_the_tree_give_back_the_registered_file(registered, hashes):
    assert hashlib.sha256(registered.encode()).hexdigest() == hashes["lock"]


def test_where_the_tag_is_there_it_holds_the_same_file(registered):
    blob = env.at_tag()
    if blob is not None:  # a clone of one commit has no tag; the hash above stands for it
        assert blob.decode() == registered


def test_with_no_tag_the_check_runs_from_the_record(monkeypatch, capsys):
    monkeypatch.setattr(env, "at_tag", lambda: None)
    assert env.main(["--check"]) == 0
    assert "uv.lock and the record's lines" in capsys.readouterr().out


def test_with_no_tag_and_no_record_nothing_is_claimed(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(env, "at_tag", lambda: None)
    assert env.main(["--check", "--out", str(tmp_path / "none.json")]) == 1
    assert "no record" in capsys.readouterr().err


def test_a_tag_with_another_file_is_refused(monkeypatch, current, hashes, record):
    monkeypatch.setattr(env, "at_tag", lambda: b"version = 1\n")
    with pytest.raises(env.Outside, match="registered hash"):
        env.registered_text(current, hashes["lock"], record)


# The record -----------------------------------------------------------------------------


def test_the_record_is_what_the_two_files_give(record, current, registered, hashes):
    assert env.dumps(env.build(current, registered, hashes)) == env.OUT.read_text()
    assert record["current"]["sha256"] == hashlib.sha256(env.LOCK.read_bytes()).hexdigest()


def test_the_difference_is_inside_the_envelope(record):
    assert record["envelope"] == {"inside": True, "outside": [], "allowed_and_not_seen": []}
    assert record["header"]["same"]
    assert record["packages_outside_the_project"] == {
        "same": True,
        "added": [],
        "removed": [],
        "changed": [],
    }
    assert record["registered"]["packages_sha256"] == record["current"]["packages_sha256"]


def test_every_line_that_differs_is_in_the_projects_table(record, current):
    lines = current.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln == 'source = { editable = "." }')
    end = next(i for i in range(start, len(lines)) if lines[i] == "[[package]]")
    for hunk in record["lines"]["differ"]:
        first = hunk["current_line"] - 1
        assert start - 3 <= first and first + len(hunk["current"]) <= end, hunk


def test_every_difference_names_the_entry_that_made_it(record):
    for d in record["project"]["differences"]:
        assert d["allowed_by"], d
    for a in record["project"]["added_to_a_group"]:
        assert a["locked_the_same_at_registration"] and a["allowed_by"], a
        assert a["imports"]["files_that_import_one"] == {}
        assert a["imports"]["files_under_src_lacuna"] > 0
        assert set(a["imports"]["registered_scripts"]) == {
            p for p in env.registered_hashes()["listed"] if p.endswith(".py")
        }


def test_what_make_install_resolves_from_gained_only_the_added_package(record):
    assert f"uv sync --{env.INSTALLED_BY_MAKE.replace(':', ' ')}" in (ROOT / "Makefile").read_text()
    added = {k for a in record["project"]["added_to_a_group"] for k in a["locked_as"]}
    for name, sets in record["installs"].items():
        assert sets["lost"] == [], name
        if name == env.INSTALLED_BY_MAKE:
            assert set(sets["gained"]) <= added
        else:
            assert sets["same"] and sets["gained"] == [], name


def test_the_recompute_record_sets_the_same_two_hashes_side_by_side(record):
    """D140's record carries both hashes too; D168 made it again when the lock file changed."""
    got = json.loads(RECOMPUTE.read_text())
    (lock,) = [v for v in _walk(got) if isinstance(v, dict) and "uv.lock" in v]
    assert lock["uv.lock"]["registered"] == record["registered"]["sha256"]
    assert lock["uv.lock"]["this_tree"] == record["current"]["sha256"]


def _walk(value):
    yield value
    for child in value.values() if isinstance(value, dict) else ():
        if isinstance(child, dict):
            yield from _walk(child)


# A lock file changed in another way is outside ------------------------------------------


def _outside(current: str, registered: str, hashes: dict, old: str, new: str) -> list[str]:
    assert current.count(old) >= 1, old
    return env.build(current.replace(old, new, 1), registered, hashes)["envelope"]["outside"]


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        # a locked package at another version
        ('name = "pyyaml"\nversion = "6.0.3"', 'name = "pyyaml"\nversion = "6.0.4"', "differs"),
        # the file's header
        ('requires-python = ">=3.11"', 'requires-python = ">=3.12"', "header"),
        # a runtime dependency of the project
        (
            'source = { editable = "." }\ndependencies = [\n',
            'source = { editable = "." }\ndependencies = [\n    { name = "pyyaml" },\n',
            "`dependencies` differs",
        ),
        # an extra
        (
            'agents = [\n    { name = "httpx" },\n]',
            'agents = [\n    { name = "idna" },\n]',
            "differs",
        ),
        # a package the dev group loses
        ('    { name = "pytest" },\n    { name = "pyyaml" },', '    { name = "pyyaml" },', "lost"),
        # a package the dev group gains with no entry
        (
            '    { name = "pytest" },\n    { name = "pyyaml" },',
            '    { name = "pillow" },\n    { name = "pytest" },\n    { name = "pyyaml" },',
            "no entry allows",
        ),
        # an allowed package in a group no entry names
        ('paper = [\n    { name = "matplotlib" },', 'paper = [\n    { name = "pyyaml" },', "paper"),
    ],
)
def test_a_change_of_another_kind_is_outside(current, registered, hashes, old, new, said):
    out = _outside(current, registered, hashes, old, new)
    assert out and any(said in line for line in out), out


def test_a_changed_archive_hash_is_outside(current, registered, hashes):
    at = current.index('name = "numpy"')
    old = current[current.index('hash = "sha256:', at) :][:20]
    flipped = old[:-1] + ("0" if old[-1] != "0" else "1")
    out = _outside(current, registered, hashes, old, flipped)
    assert "a locked package outside the project differs" in out


def test_the_registered_file_against_itself_has_nothing_to_allow(registered, hashes):
    same = env.build(registered, registered, hashes)
    assert same["current"]["same_as_registered"] and same["lines"]["differ"] == []
    assert same["envelope"]["inside"] and same["envelope"]["outside"] == []
    assert same["envelope"]["allowed_and_not_seen"] == ["dev:pyyaml", "name", "version"]
    assert all(s["same"] for s in same["installs"].values())


def test_a_stale_record_fails_the_check(monkeypatch, tmp_path, record, capsys):
    stale = json.loads(json.dumps(record))
    stale["installs"]["base"]["same"] = False
    out = tmp_path / "stale.json"
    out.write_text(env.dumps(stale))
    assert env.main(["--check", "--out", str(out)]) == 1
    assert "make it again" in capsys.readouterr().err


# The parts ------------------------------------------------------------------------------


def test_the_lines_that_differ_give_the_first_file_back():
    a = "one\ntwo\nthree\nfour\nfive\n"
    b = "one\n2\nthree\nfour\nfour and a half\nfive\n"
    patch = env.make_patch(a, b)
    assert [h["current_line"] for h in patch] == [2, 5]
    assert env.apply_patch(b, patch) == a
    assert env.make_patch(a, a) == [] and env.apply_patch(a, []) == a
    with pytest.raises(env.Outside):
        env.apply_patch(b.replace("2\n", "two!\n"), patch)


LOCK = """
version = 1
[[package]]
name = "proj"
version = "1"
source = { editable = "." }
dependencies = [{ name = "a", version = "1", source = { registry = "r" }, marker = "x" },
                { name = "a", version = "2", source = { registry = "r" }, marker = "y" }]
[package.optional-dependencies]
web = [{ name = "b", extra = ["fast"] }]
[package.dev-dependencies]
dev = [{ name = "d" }]
[[package]]
name = "a"
version = "1"
[[package]]
name = "a"
version = "2"
dependencies = [{ name = "c" }]
[[package]]
name = "b"
version = "1"
[package.optional-dependencies]
fast = [{ name = "e" }]
[[package]]
name = "c"
version = "1"
[[package]]
name = "d"
version = "1"
dependencies = [{ name = "a", version = "1", source = { registry = "r" } }]
[[package]]
name = "e"
version = "1"
[[package]]
name = "unused"
version = "1"
"""


def test_an_install_resolves_from_every_version_and_follows_extras():
    import tomllib

    _, project, others = env.split(tomllib.loads(LOCK))
    assert env.closures(project, others) == {
        "base": ["a==1", "a==2", "c==1"],
        "extra:web": ["a==1", "a==2", "b==1", "c==1", "e==1"],
        "group:dev": ["a==1", "a==2", "c==1", "d==1"],
    }


def test_an_import_inside_a_function_is_found(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("import os.path\nfrom . import x\ndef g():\n    from yaml.nodes import Node\n")
    assert env.imported_modules(f) == {"os", "yaml"}
