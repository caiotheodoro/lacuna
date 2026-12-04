"""A doc the dataset's card names is a file the dataset ships (D255).

D244 built the dataset with `DATASET-CAVEATS.md` dropped from the builder's and the
validator's lists alike (its option D): the card still sent a reader to
`docs/DATASET-CAVEATS.md`, the file was not in the build, and all 37 validator checks
passed. The validator walked its own list of docs and never read which docs the card
names. Each test here is that build, or a neighbour of it, and the validator has to fail.

Builds the dataset in a temporary folder (about a second each); reads no network. Kept
out of tests/test_dataset_mutations.py, whose tests are counted and dealt in shares.
"""

from __future__ import annotations

import inspect
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml  # noqa: F401 - the validator reads the card's front matter with it

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_dataset as build  # noqa: E402
import dataset_card_caveats as caveats  # noqa: E402
import dataset_upload_readiness as ready  # noqa: E402
import validate_dataset as gate  # noqa: E402

PAGE = "DATASET-CAVEATS.md"
CHECK = "docs and environment"
SAID = f"README.md names docs/{PAGE}, which the dataset does not ship"


def _failed(d: Path) -> dict[str, str]:
    return {name: detail for name, ok, detail in gate.validate(d, heavy=False) if not ok}


@pytest.fixture(scope="module")
def clean(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("named-docs") / "dataset"
    build.build(out)
    return out


@pytest.fixture(scope="module")
def without_the_page(tmp_path_factory) -> Path:
    """D244's option D: the page dropped from both lists for the length of one build."""
    out = tmp_path_factory.mktemp("named-docs-d") / "dataset"
    with ready._lists((), (PAGE,)):
        build.build(out)
    return out


@pytest.fixture
def copy(clean, tmp_path) -> Path:
    dst = tmp_path / "dataset"
    shutil.copytree(clean, dst)
    return dst


def test_the_clean_build_names_the_page_and_ships_every_doc_it_names(clean):
    card = (clean / "README.md").read_text()
    named = set(gate.NAMED_DOC.findall(card))
    # Not vacuous: the card's sentence is the generator's, and the pattern finds its page.
    assert " ".join(caveats.CARD_SENTENCE.split()) in " ".join(card.split())
    assert gate.NAMED_DOC.findall(caveats.CARD_SENTENCE) == [PAGE]
    assert PAGE in named
    shipped = {p.name for p in (clean / "docs").iterdir()}
    assert named - shipped == set(gate.NOT_SHIPPED_DOCS)
    assert shipped == set(gate.SHIPPED_DOCS) and not shipped & set(gate.NOT_SHIPPED_DOCS)
    assert gate.named_doc_problems(clean) == []
    assert CHECK not in _failed(clean)


def test_the_page_dropped_from_both_lists_fails_the_validator(without_the_page):
    """The wave-12 gap. Both lists agree, the build is whole by them, the card is the
    builder's own, and the one thing wrong is that the card names a file not shipped."""
    d = without_the_page
    assert not (d / "docs" / PAGE).exists()
    assert f"`docs/{PAGE}`" in (d / "README.md").read_text()
    with ready._lists((), (PAGE,)):
        assert PAGE not in gate.SHIPPED_DOCS and PAGE not in build.SHIPPED_DOCS
        assert gate.named_doc_problems(d) == [SAID]
        assert _failed(d) == {CHECK: SAID}
    assert PAGE in gate.SHIPPED_DOCS and PAGE in build.SHIPPED_DOCS


def test_the_new_rule_alone_is_what_fails_that_build(without_the_page, monkeypatch):
    """With the rule taken out the build passes every check, as it did in wave 12: the
    failure above is this rule's and no other check's."""
    monkeypatch.setattr(gate, "named_doc_problems", lambda d: [])
    with ready._lists((), (PAGE,)):
        assert _failed(without_the_page) == {}


def test_the_rule_is_inside_the_check_the_validator_runs():
    source = inspect.getsource(gate.check_docs_and_environment)
    assert "problems = named_doc_problems(dataset_dir)" in source
    steps = inspect.getsource(gate.validate)
    assert "check_docs_and_environment(dataset_dir, artifacts)" in steps


def test_the_page_dropped_with_the_cards_sentence_passes(without_the_page, tmp_path):
    """The rule asks that name and file agree, not that the page ships: a build that
    drops the page and no longer names it has nothing for this rule to say."""
    d = tmp_path / "dataset"
    shutil.copytree(without_the_page, d)
    card = d / "README.md"
    text = card.read_text()
    assert text.count(f"; `docs/{PAGE}`") == 1
    card.write_text(text.replace(f"; `docs/{PAGE}`", ""))
    assert gate.named_doc_problems(d) == []


def test_the_page_removed_from_a_clean_build_fails_twice_over(copy):
    (copy / "docs" / PAGE).unlink()
    detail = _failed(copy)[CHECK]
    assert SAID in detail and f"docs/{PAGE} missing or differs from the repo" in detail


@pytest.mark.parametrize("name", sorted(gate.SHIPPED_DOCS))
def test_each_shipped_doc_the_card_names_is_held_to_its_file(clean, copy, name):
    if name not in gate.NAMED_DOC.findall((clean / "README.md").read_text()):
        pytest.skip(f"the card does not name docs/{name}")
    (copy / "docs" / name).unlink()
    assert f"README.md names docs/{name}, which the dataset does not ship" in (
        gate.named_doc_problems(copy)
    )


def test_a_card_that_names_a_doc_nobody_placed_fails(copy):
    card = copy / "README.md"
    card.write_text(card.read_text() + "\nSee `docs/TWO-LIST-DEPENDENCE.md` for the rest.\n")
    said = "README.md names docs/TWO-LIST-DEPENDENCE.md, which the dataset does not ship"
    assert gate.named_doc_problems(copy) == [said]
    assert said in _failed(copy)[CHECK]


def test_a_row_of_runs_that_names_a_doc_not_shipped_fails(copy):
    path = copy / "runs.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    key = next(k for k, v in rows[0].items() if isinstance(v, str) and k != "run")
    rows[0][key] = rows[0][key] + " See docs/RIG-FINDINGS.md."
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert gate.named_doc_problems(copy) == [
        "runs.jsonl names docs/RIG-FINDINGS.md, which the dataset does not ship"
    ]


def test_runs_names_only_docs_that_ship(clean):
    named = set(gate.NAMED_DOC.findall((clean / "runs.jsonl").read_text()))
    assert named and named <= set(gate.SHIPPED_DOCS)


@pytest.mark.parametrize("name", gate.NOT_SHIPPED_DOCS)
def test_a_doc_placed_as_not_shipped_is_named_only_while_the_repo_has_it(
    clean, copy, name, tmp_path, monkeypatch
):
    assert name in gate.NAMED_DOC.findall((clean / "README.md").read_text())
    # in the dataset after all: the placing and the build disagree
    (copy / "docs" / name).write_text("x\n")
    assert f"README.md names docs/{name}, placed as not shipped; it is here" in (
        gate.named_doc_problems(copy)
    )
    # gone from the repository: the card sends a reader to nothing
    docs = tmp_path / "repo-docs"
    docs.mkdir()
    for p in (ROOT / "docs").glob("*.md"):
        if p.name != name:
            shutil.copy(p, docs / p.name)
    monkeypatch.setattr(gate, "DOCS", docs)
    assert gate.named_doc_problems(clean) == [
        f"README.md names docs/{name}, which the repo does not have"
    ]


def test_placing_the_page_as_not_shipped_does_not_quiet_the_rule_for_a_doc_never_made(
    without_the_page, tmp_path, monkeypatch
):
    """Naming a doc in NOT_SHIPPED_DOCS is the one way past the rule, and it is an edit of
    a pinned list in the open; even so the doc has to exist in the repository."""
    monkeypatch.setattr(gate, "NOT_SHIPPED_DOCS", (*gate.NOT_SHIPPED_DOCS, PAGE))
    assert gate.named_doc_problems(without_the_page) == []
    docs = tmp_path / "repo-docs"
    docs.mkdir()
    for name in gate.NOT_SHIPPED_DOCS[:-1]:
        shutil.copy(ROOT / "docs" / name, docs / name)
    monkeypatch.setattr(gate, "DOCS", docs)
    assert gate.named_doc_problems(without_the_page) == [
        f"README.md names docs/{PAGE}, which the repo does not have"
    ]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("see `docs/DATASET-CAVEATS.md`.", ["DATASET-CAVEATS.md"]),
        ("in docs/PREREG-STUDY4.md: the", ["PREREG-STUDY4.md"]),
        ("(docs/TRANSFER.md)", ["TRANSFER.md"]),
        ("git show abc1234:docs/PRE-REGISTRATION.md gives", ["PRE-REGISTRATION.md"]),
        ("`docs/` the earlier pre-registrations", []),
        ("https://example.invalid/repo/docs/OTHER.md", []),
        ("artifacts/docs/OTHER.md and mydocs/OTHER.md", []),
        ("docs/notes.txt", []),
        # The same file named from the card's own folder is a name (D261); a path that
        # climbs out of that folder, or has the dot as the end of another name, is not.
        ("[the caveats](./docs/DATASET-CAVEATS.md)", ["DATASET-CAVEATS.md"]),
        ("see ./docs/TRANSFER.md and docs/TRANSFER.md", ["TRANSFER.md", "TRANSFER.md"]),
        ("../docs/OTHER.md and a/./docs/OTHER.md and x./docs/OTHER.md", []),
    ],
)
def test_what_counts_as_naming_a_doc(text, found):
    assert gate.NAMED_DOC.findall(text) == found


def test_the_record_and_the_page_of_the_options_say_d_fails_and_on_what():
    """D244's record is made again with the rule in place: option D builds and the
    validator fails it on this check alone; the other options pass as before."""
    record = json.loads(ready.RECORD.read_text())
    by = {o["option"]: o for o in record["options"]}
    assert by["D"]["builds"] and by["D"]["validator_checks_failed"] == [CHECK]
    assert all(by[k]["validator_checks_failed"] == [] for k in "ABC")
    assert len({o["validator_checks"] for o in by.values()}) == 1
    text = ready.PAGE.read_text()
    assert "no check holds that sentence of the card" not in text
    assert f"the validator fails on it (`{CHECK}`)" in text


def test_the_page_of_the_options_says_which_of_the_two_it_found():
    record = json.loads(ready.RECORD.read_text())
    passing = json.loads(json.dumps(record))
    next(o for o in passing["options"] if o["option"] == "D")["validator_checks_failed"] = []
    assert "no check holds that sentence of the card" in ready.page(passing)
    assert "the validator fails on it" not in ready.page(passing)


def test_the_page_named_from_the_cards_own_folder_is_held_like_any_other(copy):
    """D244's option D with the card's sentence written as a relative link: the rule read
    `./docs/NAME.md` as a path inside a longer one and passed the build (D261)."""
    card = copy / "README.md"
    assert f"docs/{PAGE}" in card.read_text()
    card.write_text(card.read_text().replace(f"docs/{PAGE}", f"./docs/{PAGE}"))
    assert gate.named_doc_problems(copy) == []
    (copy / "docs" / PAGE).unlink()
    assert gate.named_doc_problems(copy) == [
        f"README.md names docs/{PAGE}, which the dataset does not ship"
    ]
