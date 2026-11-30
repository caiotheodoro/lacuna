"""The deposit's metadata and the bibliography say what the paper says.

Three things went wrong before these gates and none was caught by a test:
`.zenodo.json` listed as "cites" four works paper/lacuna-v1.tex never cites; two
`@misc` entries with an arXiv `eprint` rendered with no identifier at all, because
`plainnat` prints neither `eprint` nor `archivePrefix`; and `CITATION.cff` gave the
code's licence for a record whose type is the article.

Nothing here builds the paper. The two checks on the built paper read
paper/lacuna-v1.pdf and a build log only if they are there, and skip otherwise;
under `make paper-check` (PAPER_FINAL=1) their absence is a failure, not a skip.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "paper" / "lacuna-v1.tex"
BIB = ROOT / "paper" / "refs.bib"
ZENODO = ROOT / ".zenodo.json"
CFF = ROOT / "CITATION.cff"
PDF = V1.with_suffix(".pdf")
# Where a LaTeX engine leaves the log of the canonical paper, if it was asked to keep it.
LOGS = (V1.with_suffix(".log"), ROOT / "paper" / "build" / "lacuna-v1.log")

ARXIV_ID = r"\d{4}\.\d{4,5}"
DOI = r"10\.\d{4,9}/[^\s{}\",]+"
# An overfull box wider than this is visible on the page.
OVERFULL_PT = 5.0


def _uncommented(tex: str) -> str:
    return re.sub(r"(?m)(?<!\\)%.*$", "", tex)


def cited_keys(tex: str) -> set[str]:
    """Every key in a \\cite, \\citep, \\citet (starred or with optional arguments) or
    \\nocite of `tex`, comments left out."""
    groups = re.findall(r"\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", _uncommented(tex))
    return {k.strip() for g in groups for k in g.split(",") if k.strip()}


def bib_entries(bib: str) -> dict[str, dict[str, str]]:
    """The entries of a .bib file by key: its type under "@" and each field's raw value,
    read by matching braces so a value that holds braces or commas is whole."""
    entries: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"(?m)^@(\w+)\s*\{\s*([^,\s]+)\s*,", bib):
        depth, i = 1, m.end()
        while depth and i < len(bib):
            depth += {"{": 1, "}": -1}.get(bib[i], 0)
            i += 1
        assert depth == 0, f"unbalanced braces in the entry {m.group(2)}"
        assert m.group(2) not in entries, f"{m.group(2)} is defined twice"
        entries[m.group(2)] = {"@": m.group(1).lower(), **_fields(bib[m.end() : i - 1])}
    return entries


def _fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    i = 0
    while m := re.compile(r"\s*,?\s*([A-Za-z]+)\s*=\s*").match(body, i):
        i = m.end()
        if i < len(body) and body[i] in '{"':
            close = "}" if body[i] == "{" else '"'
            depth, j = 1, i + 1
            while depth and j < len(body):
                if body[j] == "{" and close == "}":
                    depth += 1
                elif body[j] == close and body[j - 1] != "\\":
                    depth -= 1
                j += 1
            value, i = body[i + 1 : j - 1], j
        else:
            j = body.find(",", i)
            j = len(body) if j < 0 else j
            value, i = body[i:j].strip(), j
        fields[m.group(1).lower()] = value
    return fields


def _is_arxiv(entry: dict[str, str]) -> bool:
    return entry.get("archiveprefix", "").strip().lower() == "arxiv"


def _printed(entry: dict[str, str]) -> str:
    """The fields plainnat prints for an entry that hold free text."""
    return " ".join(entry.get(f, "") for f in ("note", "howpublished"))


def identifiers(entry: dict[str, str]) -> set[str]:
    """What a deposit may name an entry by: arXiv ids and DOIs, lower case, from the
    fields that carry them."""
    ids: set[str] = set()
    text = " ".join(entry.get(f, "") for f in ("note", "howpublished", "url", "journal"))
    if _is_arxiv(entry) and entry.get("eprint"):
        ids.add("arxiv:" + entry["eprint"].strip().lower())
    ids |= {"arxiv:" + a for a in re.findall(rf"(?i)arxiv[:\s./a-z]*?({ARXIV_ID})", text)}
    for d in re.findall(DOI, entry.get("doi", "") + " " + text):
        ids.add(d.rstrip(".").lower())
    return ids


def _norm(identifier: str) -> str:
    s = identifier.strip().lower()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s)
    return re.sub(r"^https?://arxiv\.org/abs/", "arxiv:", s)


def _cited_entries() -> dict[str, dict[str, str]]:
    entries = bib_entries(BIB.read_text())
    keys = cited_keys(V1.read_text())
    assert len(keys) >= 10, f"found only these citations in the paper: {sorted(keys)}"
    unknown = sorted(keys - entries.keys())
    assert not unknown, f"cited in lacuna-v1.tex and not in refs.bib (renders [?]): {unknown}"
    return {k: entries[k] for k in keys}


def _zenodo_cites() -> list[dict]:
    related = json.loads(ZENODO.read_text())["related_identifiers"]
    return [r for r in related if r["relation"] == "cites"]


# --- the parsers, on text written here ---------------------------------------


def test_the_bib_reader_keeps_braces_commas_and_bare_values():
    entries = bib_entries(
        "@misc{a2020x,\n  title = {{LLM}s, and {Other} Things},\n  year = 2020,\n"
        "  eprint = {2001.00001},\n  archivePrefix = {arXiv},\n"
        '  note = "arXiv:2001.00001"\n}\n\n'
        "@article{b1999y,\n  doi = {10.2307/1234},\n"
        "  note = {doi:10.5281/zenodo.99. Preprint arXiv:1901.12345v2}\n}\n"
    )
    assert entries["a2020x"]["@"] == "misc" and entries["a2020x"]["year"] == "2020"
    assert entries["a2020x"]["title"] == "{LLM}s, and {Other} Things"
    assert _is_arxiv(entries["a2020x"]) and not _is_arxiv(entries["b1999y"])
    assert identifiers(entries["a2020x"]) == {"arxiv:2001.00001"}
    assert identifiers(entries["b1999y"]) == {
        "10.2307/1234",
        "10.5281/zenodo.99",
        "arxiv:1901.12345",
    }


def test_the_citation_reader_finds_every_form_and_no_comment():
    tex = (
        "a~\\citep{k1,k2} b \\citet*{k3} c \\cite[see][p.~4]{k4}\n"
        "% \\citep{commented}\n 95\\% of \\nocite{k5} \\citeauthor{k6}"
    )
    assert cited_keys(tex) == {"k1", "k2", "k3", "k4", "k5", "k6"}


# --- .zenodo.json -------------------------------------------------------------


def test_zenodo_cites_only_what_the_paper_cites():
    """Every "cites" in the deposit's metadata is an identifier of an entry that
    paper/lacuna-v1.tex cites. An entry that is in refs.bib and not cited does not count."""
    cited = _cited_entries()
    known = {i: key for key, e in cited.items() for i in identifiers(e)}
    cites = _zenodo_cites()
    assert cites, ".zenodo.json lists no work as cited"
    false = [r["identifier"] for r in cites if _norm(r["identifier"]) not in known]
    assert not false, f".zenodo.json cites works lacuna-v1.tex does not cite: {false}"
    seen = [_norm(r["identifier"]) for r in cites]
    assert len(seen) == len(set(seen)), "a work is listed as cited twice"


def test_zenodo_lists_every_arxiv_preprint_the_paper_cites():
    """The other direction, for the preprints: one the paper cites is in the metadata."""
    cited = _cited_entries()
    listed = {_norm(r["identifier"]) for r in _zenodo_cites()}
    absent = sorted(
        f"{key} ({i})"
        for key, e in cited.items()
        for i in identifiers(e)
        if i.startswith("arxiv:") and i not in listed
    )
    assert not absent, f"cited arXiv preprints not in .zenodo.json: {absent}"


def test_zenodo_identifiers_have_the_scheme_they_are_written_in():
    for r in _zenodo_cites():
        ident, scheme = r["identifier"], r["scheme"]
        if scheme == "arxiv":
            assert re.fullmatch(rf"arXiv:{ARXIV_ID}", ident), ident
        elif scheme == "doi":
            assert re.fullmatch(DOI, ident), ident
        else:
            pytest.fail(f"a cited work with scheme {scheme!r}: {ident}")


def test_the_false_cites_gate_fires(monkeypatch, tmp_path):
    """A work in refs.bib that the paper does not cite, put in the metadata, is reported."""
    entries = bib_entries(BIB.read_text())
    uncited = {
        i
        for key in entries.keys() - cited_keys(V1.read_text())
        for i in identifiers(entries[key])
        if i.startswith("arxiv:")
    }
    if not uncited:
        pytest.skip("refs.bib holds no arXiv entry the paper leaves uncited")
    meta = json.loads(ZENODO.read_text())
    ident = "arXiv:" + sorted(uncited)[0].removeprefix("arxiv:")
    meta["related_identifiers"].append(
        {"relation": "cites", "identifier": ident, "scheme": "arxiv"}
    )
    changed = tmp_path / ".zenodo.json"
    changed.write_text(json.dumps(meta))
    monkeypatch.setattr(__import__(__name__), "ZENODO", changed)
    with pytest.raises(AssertionError, match="does not cite"):
        test_zenodo_cites_only_what_the_paper_cites()


# --- paper/refs.bib -----------------------------------------------------------


def _arxiv_without_printed_id(entries: dict[str, dict[str, str]]) -> list[str]:
    return sorted(
        key
        for key, e in entries.items()
        if e["@"] == "misc" and _is_arxiv(e) and e.get("eprint", "").strip() not in _printed(e)
    )


def test_cited_arxiv_entries_print_their_identifier():
    """plainnat prints neither `eprint` nor `archivePrefix`. A cited @misc entry that is
    an arXiv preprint carries its id in `note` or `howpublished`, which it does print."""
    cited = _cited_entries()
    arxiv = [k for k, e in cited.items() if e["@"] == "misc" and _is_arxiv(e)]
    assert arxiv, "the paper cites no @misc arXiv entry; the check has nothing to read"
    no_eprint = sorted(k for k in arxiv if not cited[k].get("eprint", "").strip())
    assert not no_eprint, f"archivePrefix = arXiv with no eprint: {no_eprint}"
    bare = _arxiv_without_printed_id(cited)
    assert not bare, f"arXiv entries that would render with no identifier: {bare}"


def test_the_arxiv_gate_fires_on_an_entry_with_an_eprint_and_no_note():
    entries = bib_entries(
        "@misc{bare2020,\n  title = {T},\n  eprint = {2008.00127},\n"
        "  archivePrefix = {arXiv}\n}\n"
        "@misc{other2020,\n  eprint = {2008.00127},\n  archivePrefix = {arXiv},\n"
        "  note = {arXiv:2407.03539}\n}\n"
        "@misc{fine2020,\n  eprint = {2008.00127},\n  archivePrefix = {arXiv},\n"
        "  howpublished = {arXiv preprint arXiv:2008.00127}\n}\n"
    )
    assert _arxiv_without_printed_id(entries) == ["bare2020", "other2020"]


def test_every_cited_entry_has_what_its_type_must_print():
    """An entry with no author (or editor, or organisation in `key`) or no year renders
    as a fragment; so does an article with no journal, or a paper with no proceedings."""
    need = {"article": "journal", "inproceedings": "booktitle", "book": "publisher"}
    lacking = []
    for key, e in sorted(_cited_entries().items()):
        if not e.get("title", "").strip():
            lacking.append(f"{key}: title")
        if not any(e.get(f, "").strip() for f in ("author", "editor", "key")):
            lacking.append(f"{key}: author")
        if not e.get("year", "").strip():
            lacking.append(f"{key}: year")
        field = need.get(e["@"])
        if field and not e.get(field, "").strip():
            lacking.append(f"{key}: {field}")
    assert not lacking, "cited entries that render incomplete:\n" + "\n".join(lacking)


# --- CITATION.cff -------------------------------------------------------------


def _cff() -> dict[str, str]:
    """The top-level scalar keys of CITATION.cff. The file is flat YAML and the test
    environment has no YAML reader, so this reads `key: value` lines at column 0."""
    pairs = re.findall(r"(?m)^([a-z][\w-]*):[ \t]+(\S.*?)[ \t]*$", CFF.read_text())
    return {k: v.strip("\"'") for k, v in pairs}


def test_citation_cff_gives_the_article_the_paper_s_licence():
    """The record CITATION.cff describes is the paper (its title is the deposit's), and
    the paper is CC BY 4.0, the deposit's licence in .zenodo.json. Apache-2.0 is the
    code's. CFF 1.2.0 allows only `software` or `dataset` as a type, so the check does
    not depend on the type: it used to skip for any type but `article` (D124)."""
    cff = _cff()
    assert cff.get("type") in ("software", "dataset"), f"not a CFF 1.2.0 type: {cff.get('type')}"
    assert cff.get("license") == "CC-BY-4.0", cff.get("license")
    assert json.loads(ZENODO.read_text())["license"].lower() == cff["license"].lower()


def test_citation_cff_and_zenodo_describe_one_record():
    cff, meta = _cff(), json.loads(ZENODO.read_text())
    assert cff["title"] == meta["title"]
    orcid = meta["creators"][0]["orcid"]
    assert f"https://orcid.org/{orcid}" in CFF.read_text()
    if "version" in cff:
        assert cff["version"] == meta["version"]
        assert cff["date-released"] == meta["publication_date"]


# --- the built paper, when it is there ---------------------------------------


def _not_there(why: str):
    """Skip where the paper is not built; under `make paper-check` (PAPER_FINAL=1) that
    is a failure, since a skipped check of the built paper asserts nothing (D121)."""
    if os.environ.get("PAPER_FINAL") == "1":
        pytest.fail(f"{why} (PAPER_FINAL=1: run `make paper` first, with pdftotext installed)")
    pytest.skip(why)


def test_the_built_paper_has_no_unresolved_citation():
    """A citation natbib could not resolve prints as [?] (or (?) in author-year style)."""
    if not PDF.exists():
        _not_there("paper/lacuna-v1.pdf is not built")
    if PDF.stat().st_mtime < max(V1.stat().st_mtime, BIB.stat().st_mtime):
        _not_there("paper/lacuna-v1.pdf is older than its sources; run `make paper`")
    tool = shutil.which("pdftotext")
    if not tool:
        _not_there("pdftotext is not installed")
    text = subprocess.run(
        [tool, "-q", str(PDF), "-"], check=True, capture_output=True, text=True
    ).stdout
    assert len(text) > 10_000, "pdftotext read almost nothing from the paper"
    marks = re.findall(r".{0,40}(?:\[\?(?:,\s*\?)*\]|\(\?\)|\?\?).{0,20}", text)
    assert not marks, "unresolved citations or references in the built paper:\n" + "\n".join(marks)


def overfull_hboxes(log: str) -> list[tuple[float, str]]:
    """Each overfull horizontal box a LaTeX log reports: how far over, and the line."""
    found = re.findall(r"(?m)^(Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\).*)$", log)
    return [(float(pt), line) for line, pt in found]


def test_the_overfull_reader_reads_a_log():
    log = (
        "Overfull \\hbox (3.2pt too wide) in paragraph at lines 10--12\n"
        "Underfull \\hbox (badness 1234) in paragraph at lines 13--14\n"
        "Overfull \\hbox (41.07pt too wide) in alignment at lines 20--30\n"
    )
    assert [pt for pt, _ in overfull_hboxes(log)] == [3.2, 41.07]


def test_the_built_paper_has_no_box_far_over_the_margin():
    logs = [p for p in LOGS if p.exists()]
    if not logs:
        _not_there("no build log of lacuna-v1 is kept (tectonic --keep-logs writes one)")
    log = max(logs, key=lambda p: p.stat().st_mtime)
    if log.stat().st_mtime < V1.stat().st_mtime:
        _not_there(f"{log.name} is older than lacuna-v1.tex")
    wide = [
        line for pt, line in overfull_hboxes(log.read_text(errors="replace")) if pt > OVERFULL_PT
    ]
    assert not wide, f"boxes more than {OVERFULL_PT}pt over the margin:\n" + "\n".join(wide)
