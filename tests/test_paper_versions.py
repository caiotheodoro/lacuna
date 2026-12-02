"""One version label, one text (D134).

The tag `paper-v2.2` names a commit; the paper's source was edited after it and the
tree went on calling itself `paper-v2.2`. `scripts/paper_versions.py` writes, for each
`paper-v*` tag, git's blob id of every file the paper's build reads at that commit, into
artifacts/paper_versions.json. These tests read that file and no network. They fail when
the tree's label is the name of a tag whose sources the tree does not have, when a text
with no tag carries a label that is not a draft's, and when a document calls a draft's
label a tag. Where git and the tags are at hand, the artifact is also held to them; in a
copy without them that one check skips and the rest still run.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "paper_versions.json"
DOCS = ("README.md", "CITATION.cff", "llms.txt")

_spec = importlib.util.spec_from_file_location(
    "paper_versions", ROOT / "scripts" / "paper_versions.py"
)
pv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pv)


def _recorded() -> dict:
    return json.loads(ARTIFACT.read_text())


def _docs() -> dict[str, str]:
    return {name: (ROOT / name).read_text() for name in DOCS}


def _tex() -> str:
    return (ROOT / "paper" / "lacuna-v1.tex").read_text()


def _problems(recorded=None, label=None, tree=None, tex=None, docs=None) -> str:
    return "\n".join(
        pv.version_problems(
            recorded or _recorded(),
            label or pv.tree_label(),
            tree or pv.tree_sources(),
            tex or _tex(),
            docs or _docs(),
        )
    )


def test_the_tree_s_label_names_one_text():
    assert not _problems(), _problems()


def test_the_label_is_the_same_in_every_file_that_states_it():
    label = pv.tree_label()
    cff = (ROOT / "CITATION.cff").read_text()
    assert f"\nversion: {label}\n" in cff
    lookup = json.loads((ROOT / "artifacts" / "availability.json").read_text())
    assert lookup["tree"]["paper_version"] == label


def test_the_blob_id_is_git_s():
    # `git hash-object` of an empty file and of "hello\n", as git documents them.
    assert pv.blob_id(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    assert pv.blob_id(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_the_sources_are_the_ones_the_build_manifest_hashes():
    spec = importlib.util.spec_from_file_location("bm", ROOT / "paper" / "build_manifest.py")
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    assert sorted(pv.tree_sources()) == bm.sources()
    assert None not in pv.tree_sources().values()


def test_the_recorded_tags_are_the_ones_the_remote_answered_with():
    """Two artifacts, two lookups: the commits of the paper tags agree."""
    remote = json.loads((ROOT / "artifacts" / "availability.json").read_text())["git"]["tags"]
    recorded = {tag: entry["commit"] for tag, entry in _recorded()["tags"].items()}
    assert recorded == {t: c for t, c in remote.items() if t.startswith("paper-v")}


def test_the_artifact_is_what_the_tags_give_where_git_has_them():
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("no git checkout here")
    listed = subprocess.run(
        [git, "tag", "-l", pv.TAG_PATTERN], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.split()
    if set(listed) != set(_recorded()["tags"]):
        # A shallow or tagless clone (CI) cannot say; a copy with other tags is stale.
        if not listed:
            pytest.skip("this clone has no paper-v* tag")
        pytest.fail(f"tags here {sorted(listed)} are not the recorded ones: rerun the script")
    for tag in listed:
        probe = subprocess.run(
            [git, "cat-file", "-e", f"{tag}^{{commit}}"], cwd=ROOT, capture_output=True, check=False
        )
        if probe.returncode != 0:
            pytest.skip(f"the commit of {tag} is not in this clone")
    assert pv.collect() == _recorded(), "rerun scripts/paper_versions.py"


def test_the_tree_is_not_the_text_of_the_tag_before_it():
    """What D134 rests on, read from the artifact: the tree differs from `paper-v2.2`."""
    tagged = _recorded()["tags"]["paper-v2.2"]["sources"]
    assert "lacuna-v1.tex" in pv.differing(pv.tree_sources(), tagged)


# --- each check fires on a changed copy --------------------------------------


def _relabelled(label: str) -> dict:
    old = pv.tree_label()
    return {
        "label": label,
        "tex": _tex().replace(old, label),
        "docs": {n: t.replace(old, label) for n, t in _docs().items()},
    }


def test_the_blocker_is_reported_when_the_tree_takes_the_tag_s_name():
    """The state before D134: this tree's text under the label `paper-v2.2`."""
    assert "two texts are labelled paper-v2.2" in _problems(**_relabelled("paper-v2.2"))


def test_a_tree_with_the_tag_s_sources_may_carry_its_name():
    recorded = _recorded()
    tagged = recorded["tags"]["paper-v2.2"]["sources"]
    assert not _problems(tree=tagged, **_relabelled("paper-v2.2"))
    one_byte = {**tagged, "refs.bib": pv.blob_id(b"changed")}
    assert "differ in refs.bib" in _problems(tree=one_byte, **_relabelled("paper-v2.2"))


def test_an_untagged_text_without_draft_is_reported():
    assert "is paper-v2.3-draft until the tag is made" in _problems(**_relabelled("paper-v2.3"))


def test_a_draft_of_a_number_already_tagged_is_reported():
    assert "already a tag: take the next number" in _problems(**_relabelled("paper-v2.2-draft"))


def test_a_label_of_another_form_is_reported():
    assert "is neither" in _problems(**_relabelled("paper-v2.3-final"))


def test_a_date_line_with_another_label_is_reported():
    label = pv.tree_label()
    tex = _tex().replace(f"\\texttt{{{label}}}", "\\texttt{paper-v2.2}")
    found = _problems(tex=tex)
    assert f"does not carry the label {label}" in found
    assert "\\date line carries paper-v2.2" in found


@pytest.mark.parametrize("name", DOCS)
def test_a_document_that_does_not_name_the_label_or_calls_it_a_tag_is_reported(name):
    label = pv.tree_label()
    docs = _docs()
    docs[name] = docs[name].replace(label, "the draft")
    assert f"{name} does not name the tree's label" in _problems(docs=docs)
    docs = _docs()
    docs[name] += f"\nThe tag `{label}` marks this text.\n"
    assert f"{name} calls {label} a tag" in _problems(docs=docs)


def test_no_file_says_this_version_of_another_label():
    """D181: the notes of .zenodo.json said "This version, paper-v2.2" under D134's label."""
    texts = pv.stated_texts()
    assert ".zenodo.json notes" in texts and "paper/lacuna-v1.tex" in texts
    found = pv.stated_version_problems(pv.tree_label(), texts)
    assert not found, found
    # The notes do say it, of the tree's label: the check is not passing on silence.
    assert pv.THIS_VERSION.findall(texts[".zenodo.json notes"]) == [pv.tree_label()]
    assert pv.THIS_VERSION.findall(texts["paper/lacuna-v1.tex"]) == [pv.tree_label()]


def test_the_notes_as_they_were_before_d178_are_reported():
    label = pv.tree_label()
    texts = pv.stated_texts()
    texts[".zenodo.json notes"] = texts[".zenodo.json notes"].replace(
        f"This version, {label},", "This version, paper-v2.2,"
    )
    assert pv.stated_version_problems(label, texts) == [
        f".zenodo.json notes says this version is paper-v2.2; the tree is {label}"
    ]


@pytest.mark.parametrize(
    "sentence",
    [
        "This version, paper-v2.2, is of 30 November.",
        "this version (`paper-v2.2`) is a draft",
        "this version 30 November 2026 (\\texttt{paper-v2.2})",
        "This version: paper-v2.3.",
    ],
)
def test_each_way_of_saying_this_version_is_read(sentence):
    label = pv.tree_label()
    assert pv.stated_version_problems(label, {"x": sentence}), sentence


def test_an_earlier_version_named_in_another_sentence_is_not_reported():
    label = pv.tree_label()
    text = (
        f"The version paper-v2.1 is of 23 November. This version, {label}, supersedes paper-v2.1."
    )
    assert not pv.stated_version_problems(label, {"x": text})
