"""The index a model reads and the card of the dataset say what the README says of
study 5's interval, and say no more than the artifacts hold.

Post hoc; D211. D183 and D193 were written into the README and `docs/SIM-FINDINGS.md`
(D192 to D194). Two other places a reader meets first were left as they were: `llms.txt`,
whose section on how to read the results named the placebo and not the nominal level, and
the dataset card, which says that what the registered estimator adds on study 5's runs is
its interval and named neither. Both now carry a sentence in words, with no figure;
`llms.txt` points at the pages and the card, which has a word budget, at the README
(D212); this file holds the words to the artifact so that a sentence that stopped being
true would fail here. When this file was written the paper said neither
and `llms.txt` said so; the paper's limitations carry both since D205, the integration
changed the sentence of `llms.txt` to say that, and the test below holds it to the
paper's source.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXACT = ROOT / "artifacts" / "robustness" / "two-list-exact-coverage.json"
PAGES = ("docs/TWO-LIST-EXACT-COVERAGE.md", "docs/TWO-LIST-DEPENDENCE.md")


def _bullet(text: str, start: str) -> str:
    """The list item that begins with `start`, as one line of words."""
    body = text.split(start, 1)[1]
    return " ".join((start + re.split(r"\n- |\n\n", body, maxsplit=1)[0]).split())


def test_the_words_on_the_nominal_level_are_the_artifacts():
    art = json.loads(EXACT.read_text())
    s5 = art["study5"]
    # "every scored run ... had its cutoff widened by a dispersion above one"
    assert s5["world"]["phi_runs_at_1"] == 0
    # "with nothing widened ... covers under its nominal level when its own model is true"
    assert s5["exact"]["phi_1"]["ll_sa_hom"]["coverage"] < art["nominal"]
    curve = art["curve"]["summary"]["ll_sa_hom"]
    assert curve["below_nominal"] == curve["cells"] and curve["max"] < art["nominal"]


def test_llms_txt_says_it_and_points_at_both_pages():
    text = (ROOT / "llms.txt").read_text()
    item = _bullet(text, "- Study 5's interval is not a nominal 95% interval")
    assert "Post hoc, with no criterion" in item
    assert "covers under its nominal level when its own model is true" in item
    assert "The paper's limitations say both" in item
    tex = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    assert "The interval under its own model, and with lists that are not" in tex
    for page in PAGES:
        assert f"`{page}`" in item and f"]({page})" in text and (ROOT / page).exists()
    # words and names of files alone: the index states no measurement
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", item.replace("95%", "")) == []
    # the placebo is still beside it
    assert "Coverage is not placement." in text


def test_the_dataset_card_names_the_placebo_and_the_nominal_level_beside_the_pass():
    """One sentence, in the item marked post hoc, that sends the reader to the README.

    The branch wrote a longer item that also named the two pages and the placebo's file. The
    built card was then over the word budget the validator holds (D66, D72), which the
    branch had not run; the budget is not raised (D212), and the sentence is what fits.
    """
    source = (ROOT / "scripts" / "build_dataset.py").read_text()
    section = source.split("\n## Study 5\n", 1)[1].split("\n## Known caveats\n", 1)[0]
    item = _bullet(section, "- **Post hoc, after the verdicts were read")
    said = (
        "Coverage is not placement, and P1's interval is not a nominal one "
        "(D129, D183, D193; code repository's README)."
    )
    assert item.endswith(said) and " ".join(section.split()).count(said) == 1
    # words alone: no figure and nothing filled in from a file
    assert "{" not in said and re.findall(r"\d+\.\d+", said) == []
    # after the sentence it qualifies
    adds = "so what the registered estimator adds on"
    assert adds in section and section.index(adds) < section.index(
        "Coverage is not placement, and P1's"
    )
    # the README it sends the reader to says both, with the numbers of the same entries
    readme = (ROOT / "README.md").read_text()
    assert "- Coverage is not placement. Post hoc" in readme and "D129" in readme
    assert "That interval is not a nominal interval" in readme
    assert "D183" in readme and "D193" in readme
    # and the files the three entries made are not shipped
    for name in ("study5-posthoc5", "two-list-exact-coverage", "two-list-dependence"):
        assert f'"robustness/{name}.json"' in source.split("NOT_SHIPPED = {", 1)[1]


# --- D208 and D209 are later than the pages the index named, and one qualifies them ------

LATER = ("docs/TWO-LIST-ALT-INTERVALS.md", "docs/TWO-LIST-BLOCKS-MNAR.md")
BLOCKS = ROOT / "artifacts" / "robustness" / "two-list-blocks-mnar.json"


def test_the_readme_says_what_the_later_page_changes_in_the_dependence_page():
    """`docs/TWO-LIST-DEPENDENCE.md` still says blocks and bursts are not listed and that
    the record's dependence does not by itself put the model's figures where the runs'
    shares are. D209 lists the first and qualifies the second and left the page as it was;
    until D224 only a row of the README's table of commands named D209's page."""
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Blocks, bursts and a class both lists lose;")
    assert "Post hoc, no criterion" in item and "`docs/TWO-LIST-BLOCKS-MNAR.md` (D209)" in item
    assert "No estimator, table or verdict changes" in item
    # words alone: the figures are the page's
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", item.replace("D209", "")) == []
    # the two things it says the earlier page says are on that page, unedited
    earlier = (ROOT / "docs" / "TWO-LIST-DEPENDENCE.md").read_text()
    assert "- Blocks, bursts and shared sessions. They are not a multinomial table" in earlier
    assert "does not by itself put the model's figures where the runs' shares are" in earlier
    # and what it says the later page gives is the artifact's
    art = json.loads(BLOCKS.read_text())
    rec, bar = art["record"], art["bar"]
    at_one = next(x for x in rec["at"] if x["psi"] == 1.0)
    assert at_one["chapman"]["where"] == "below"
    lo, hi = rec["conditional_odds_ratio_interval"]
    fits = rec["odds_ratios_that_fit_all_three"]
    assert fits and all(1.0 < psi <= hi for psi in fits) and lo < 1.0 < hi
    dispersion = rec["recorded_dispersion"]
    assert dispersion["runs_above_1"] == rec["runs"]
    assert art["floor"]["blocks_where_union_bound_covers_1"] == art["floor"]["blocks"]
    # "blocks in both lists ... put every interval listed under the bar": at independence,
    # every block size above one, the three intervals that are not scaled by the block
    both = [r for r in art["blocks"]["both_lists"] if r["psi"] == 1.0 and r["block_size"] > 1]
    assert both
    for r in both:
        for name in ("ll_sa_hom", "anchor_g1", "chapman"):
            assert r[name]["coverage"] < bar, (r["block_size"], name)
            assert r[name]["ends_below_the_true_count"] > r[name]["starts_above_the_true_count"]
    # "a small class ... both lists miss": at full strength each interval has a first share
    # of the grid that puts it under the bar
    outright = [v for v in art["mnar"]["tipping"] if v["strength"] == 1.0]
    assert outright and all(v["first_share_under_the_bar"] is not None for v in outright)


def test_llms_txt_names_the_later_pages_and_which_to_read():
    text = (ROOT / "llms.txt").read_text()
    item = _bullet(text, "- [docs/TWO-LIST-ALT-INTERVALS.md]")
    for page in LATER:
        assert f"]({page})" in item and (ROOT / page).exists()
    assert "none adopted" in item and "read the later one" in item
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", item) == []
    # "The paper says neither": no sentence of the paper's source names either entry's work
    assert "The paper says neither." in item
    tex = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    flat = " ".join(tex.split())
    assert "no other interval was tried in these listings" in flat
    assert "bursts and shared sessions are not tables of this kind and are not listed" in flat
    assert "D208" not in tex and "D209" not in tex


# --- D222, D223 and D227 are later again, and two of them qualify what is above them ------

LATER_AGAIN = (
    "docs/TWO-LIST-ALT-DEPENDENCE.md",
    "docs/STUDY5-DISPERSION-LAW.md",
    "docs/TWO-LIST-EXACT-PEAK-AUDIT.md",
)
ROBUSTNESS = ROOT / "artifacts" / "robustness"


def test_the_readme_says_what_the_three_later_records_change_in_the_items_above_it():
    """The wave-10 review's third point: the README's item on D209 says the dispersion
    above one is "stated there as not explained", and D223, merged in the same wave, gives
    a partial account; no item or line of the index pointed at D222's or D223's page. And
    the generated block on D183 prints a listing's figures as found with nothing simulated,
    where D222 had found the listing and the library apart on four tables (D227)."""
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Three things later than the items above.**")
    assert "Post hoc, no criterion" in item and "no estimator, table or verdict changes" in item
    for page, entry in zip(LATER_AGAIN, ("D222", "D223", "D227"), strict=True):
        assert f"`{page}`, {entry})" in item and (ROOT / page).exists()
    # words alone: the figures are the pages'
    bare = re.sub(r"D2\d\d", "", item)
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", bare) == []
    # the sentence it qualifies is still above it, unedited
    assert "is stated there as not explained" in _bullet(readme, "- **Blocks, bursts and a class")
    assert readme.index("is stated there as not explained") < readme.index(item[:40])
    # (a) D223: a burst raises the dispersion at nearly every start and the statistic stays
    # near 1; the page says it is no variance estimate and lists what is unidentified
    law = json.loads((ROBUSTNESS / "study5-dispersion-law.json").read_text())["law"]
    d, st = law["dispersion"], law["statistic"]
    assert d["starts_with_dispersion_above_1"] / d["starts"] > 0.99
    assert abs(st["recorded_less_expected_in_standard_deviations"]) < 2
    page = (ROOT / LATER_AGAIN[1]).read_text()
    assert "The dispersion is not an estimate of the variance of the two-list count." in page
    assert "## Unidentified" in page
    # (b) D222: every interval is under nominal in some dependent world; the floor in none
    dep = json.loads((ROBUSTNESS / "two-list-alt-dependence.json").read_text())
    summ = dep["summary"]
    assert all(0 < v <= summ["dependent_worlds"] for v in summ["below_nominal"].values())
    assert summ["no_phi_of_the_grid_at_nominal"] < summ["dependent_worlds"]
    assert summ["union_bound_lowest_coverage"] == 1.0
    # (c) D227: no figure higher, no count of the block changes, study 5's do not move,
    # the grid's lowest is lower at the four places the block prints
    audit = json.loads((ROBUSTNESS / "two-list-exact-peak-audit.json").read_text())
    assert audit["totals"]["figures_the_library_puts_higher"] == 0
    for part in ("curve", "grid"):
        for s in audit[part]["summary"].values():
            for k in ("below_nominal", "below_the_bar"):
                assert s["listed"][k] == s["corrected"][k]
    for r in audit["study5"]:
        for e in ("ll_sa_hom", "anchor_g1"):
            assert e not in r or r[e]["coverage"] == r[e]["listed_coverage"]
    g = audit["grid"]["summary"]["anchor_g1"]
    assert round(g["corrected"]["min"], 4) < round(g["listed"]["min"], 4)
    assert f"{g['listed']['min']:.4f}" in readme  # the figure the block prints is the listing's
    # the block is the surface script's and is not edited by hand: its own check holds it
    assert "<!-- two-list-exact:begin" in readme


def test_llms_txt_names_the_three_later_pages():
    text = (ROOT / "llms.txt").read_text()
    item = _bullet(text, "- [docs/TWO-LIST-ALT-DEPENDENCE.md]")
    for page in LATER_AGAIN:
        assert f"]({page})" in item and (ROOT / page).exists()
    assert "none adopted" in item and "read the later one" in item
    assert "none of them too low" in item and "what stays unidentified" in item
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", item) == []
    assert "The paper says none of the three." in item
    tex = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    assert not any(entry in tex for entry in ("D222", "D223", "D227"))
    for page in LATER_AGAIN:
        assert Path(page).name not in tex


# --- a table a reader sees is a table ----------------------------------------------------


def _rows_outside_a_table(text: str) -> list[int]:
    """Line numbers where a run of `|` rows begins with no header rule under its first
    row: Markdown prints such rows as a paragraph of bars, not as a table."""
    out, fenced = [], False
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if fenced or not line.startswith("|") or (i and lines[i - 1].startswith("|")):
            continue
        rule = lines[i + 1] if i + 1 < len(lines) else ""
        if not re.match(r"^\|\s*:?-{3,}", rule):
            out.append(i + 1)
    return out


def test_no_row_of_a_table_is_cut_off_from_its_header():
    """Until D224 a blank line stood inside the README's table of what can be rerun, after
    the row D192 added, and the five rows under it (the dependence, alternative-interval
    and blocks checks among them) were printed as running text."""
    assert _rows_outside_a_table("| a | b |\n|---|---|\n| 1 | 2 |\n\n| 3 | 4 |\n") == [5]
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    cut = {p.relative_to(ROOT).as_posix(): _rows_outside_a_table(p.read_text()) for p in pages}
    assert {name: rows for name, rows in cut.items() if rows} == {}
    readme = (ROOT / "README.md").read_text()
    table = readme.split("| Command | What it reruns | Needs |", 1)[1].split("\n\n", 1)[0]
    for target in (
        "two-list-exact-surface-check",
        "two-list-dependence-check",
        "two-list-alt-intervals-check",
        "two-list-blocks-mnar-check",
    ):
        assert f"`make {target}`" in table, target
