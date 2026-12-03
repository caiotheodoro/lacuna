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
    """One sentence, in the item marked post hoc, that sends the reader to a shipped page.

    The branch wrote a longer item that also named the two pages and the placebo's file. The
    built card was then over the word budget the validator holds (D66, D72), which the
    branch had not run; the budget is not raised (D212), and the sentence is what fits.
    Since D236 it names the later entries too and, in place of the README, a page generated
    from their records that ships in the dataset's docs/: two words more, inside the budget.
    """
    source = (ROOT / "scripts" / "build_dataset.py").read_text()
    section = source.split("\n## Study 5\n", 1)[1].split("\n## Known caveats\n", 1)[0]
    item = _bullet(section, "- **Post hoc, after the verdicts were read")
    said = (
        "Coverage is not placement, and P1's interval is not a nominal one "
        "(D129, D183, D193, D208, D209, D222, D223; `docs/DATASET-CAVEATS.md`)."
    )
    assert '"DATASET-CAVEATS.md",' in source.split("SHIPPED_DOCS = (", 1)[1].split("\n)\n", 1)[0]
    assert item.endswith(said) and " ".join(section.split()).count(said) == 1
    # words alone: no figure and nothing filled in from a file
    assert "{" not in said and re.findall(r"\d+\.\d+", said) == []
    # after the sentence it qualifies
    adds = "so what the registered estimator adds on"
    assert adds in section and section.index(adds) < section.index(
        "Coverage is not placement, and P1's"
    )
    # the README says both too, with the numbers of the same entries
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


# --- D222 and D223 are later again, and D223 answers a line the README called open -------

LATEST = ("docs/TWO-LIST-ALT-DEPENDENCE.md", "docs/STUDY5-DISPERSION-LAW.md")
ALT_DEP = ROOT / "artifacts" / "robustness" / "two-list-alt-dependence.json"
LAW = ROOT / "artifacts" / "robustness" / "study5-dispersion-law.json"
OTHERS = ("hyper_exact", "hyper_midp", "bayes_uniform", "bayes_jeffreys")
# Words that would say more than D223's page does. The page gives a reason for one rig and
# lists what it leaves unidentified; none of these may be said of it on a surface.
OVERSTATED = (
    "is explained by",
    "fully explained",
    "is now explained",
    "explains the dispersion",
    "is identified",
    "identifies the",
    "is justified",
    "justifies the",
    "corrects the",
    "is corrected",
    "proves",
    "confirms",
    "is caused by",
    "the cause of",
    "estimates the variance",
    "resolved",
)


def _no_figure(item: str, *entries: str) -> bool:
    for entry in entries:
        item = item.replace(entry, "")
    return re.findall(r"\d+\.\d+|\b\d{2,}\b", item.replace("95%", "")) == []


def _says_no_more(item: str) -> list[str]:
    low = item.lower()
    return [w for w in OVERSTATED if w in low]


def test_the_readme_no_longer_leaves_the_dispersion_as_only_not_explained():
    """D224's item said why the dispersion is above one "is stated there as not
    explained", true of the page it names. D223, merged in the same wave, gives part of a
    reason, and only a row of the table of commands named its page (the wave-10 review's
    third point). The item now sends the reader on, and the item it sends to is the next."""
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Blocks, bursts and a class both lists lose;")
    assert "is stated there as not explained; a page later than that one gives part" in item
    assert "(the next item)" in item
    after = readme.split("- **Blocks, bursts and a class both lists lose;", 1)[1]
    nxt = after.split("\n\n", 1)[1]
    assert nxt.startswith("- **Why the dispersion is above one in every scored run:")
    # the line the earlier page left is on that page still, unedited
    blocks = (ROOT / "docs" / "TWO-LIST-BLOCKS-MNAR.md").read_text()
    assert "- Not explained here: the recorded dispersion is above 1 in" in blocks
    # and the later page says it answers that line
    law = (ROOT / "docs" / "STUDY5-DISPERSION-LAW.md").read_text()
    assert "`docs/TWO-LIST-BLOCKS-MNAR.md` (D209) left one line as not explained" in law
    # nowhere does the README call the matter not explained without the pointer
    flat = " ".join(readme.split())
    assert flat.count("stated there as not explained") == 1


def test_the_readme_item_on_the_dispersion_is_the_artifacts_and_claims_no_identification():
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Why the dispersion is above one in every scored run:")
    assert "part of a reason, for this rig" in item
    assert "Post hoc, no criterion" in item and "`docs/STUDY5-DISPERSION-LAW.md` (D223)" in item
    assert "This is an account and not an identification" in item
    assert "no estimator, table or verdict changes" in item
    assert _no_figure(item, "D223") and _says_no_more(item) == []
    art = json.loads(LAW.read_text())
    val, rec, law, ladder = art["validation"], art["record"], art["law"], art["ladder"]
    # "above one in every scored run" of the primary condition, and not of the control
    s1 = rec["dispersion_by_condition"]["s1"]
    s0 = rec["dispersion_by_condition"]["s0"]
    assert s1["dispersion_above_1"] == s1["runs"] and s0["dispersion_above_1"] < s0["runs"]
    # "held to the sealed record in the control and primary conditions; the third
    # condition's runs are not reproduced"
    for cond in ("s0", "s1"):
        v = val[cond]
        assert v["runs_whose_count_of_actions_is_the_plans"] == v["runs"]
        assert v["runs_whose_shown_by_op_is_the_plans"] == v["runs"]
    assert val["s2"]["runs_whose_count_of_actions_is_the_plans"] == 0
    # "a burst puts the dispersion above one at nearly every place it could start":
    # nearly, not every
    disp = law["dispersion"]
    share = disp["starts_with_dispersion_above_1"] / disp["starts"]
    assert 0.99 < share < 1.0
    assert disp["runs_with_dispersion_above_1_at_every_start"] < law["runs"]
    # "the same counts lost one action at a time leave it where the queue alone has it"
    queue = ladder["no_loss"]["dispersion_median"]
    singly = ladder["one_action_at_a_time"]["dispersion_median"]
    burst = ladder["one_burst"]["dispersion_median"]
    assert abs(singly - queue) < 0.1 * (burst - max(singly, queue))
    # "how alike ... actions due close together are, which in these plans is little"
    lo, mid, hi = law["statistic"]["weighted_autocorrelation_quartiles"]
    assert lo < 0.0 < hi and max(abs(lo), abs(mid), abs(hi)) < 0.5
    # "the two figures do not contradict each other": the record's mean square is inside
    # what the burst gives, and the two do not move together across runs
    assert abs(law["statistic"]["recorded_less_expected_in_standard_deviations"]) < 2.0
    key = "rank_correlation_of_the_mean_over_starts_with_the_mean_square_of_the_statistic"
    assert abs(disp[key]) < 0.2
    # each thing the item says stays open is said on the page, which is the script's
    page = " ".join((ROOT / "docs" / "STUDY5-DISPERSION-LAW.md").read_text().split())
    assert "## Unidentified" in page
    for said in (
        "The two are not told apart here",
        "is not what a uniform start gives (0) and is not explained",
        "the choice among placings was made on the fit",
        "An audit has none of these for the lost actions",
        "The dispersion is not an estimate of the variance of the two-list count",
        "a widening that happened to be enough",
        "No interval scaled by the statistic's mean square is built or scored",
        "`s2` is not reproduced by this plan",
    ):
        assert said in page, said
    assert rec["statistic_between_the_lists"]["mean"] != 0.0
    assert law["placing_of_the_actions_one_log_lost"] == "spans_before_access_after"
    assert len(art["replay"]["placings"]) == 3


def test_the_readme_item_on_the_other_intervals_under_dependence_is_the_artifacts():
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Those other intervals where the two lists depend on each other.")
    assert "Post hoc, no criterion" in item and "`docs/TWO-LIST-ALT-DEPENDENCE.md` (D222)" in item
    assert "None is adopted, no table or verdict changes" in item
    assert _no_figure(item, "D222") and _says_no_more(item) == []
    # what it says the earlier page says is on that page, unedited
    earlier = (ROOT / "docs" / "TWO-LIST-ALT-INTERVALS.md").read_text()
    assert "## What this does not show" in earlier
    assert "- Anything where the two lists depend on each other." in earlier
    art = json.loads(ALT_DEP.read_text())
    summary = art["summary"]
    worlds = summary["dependent_worlds"]
    # "an odds ratio between the lists at three true counts, and the simulator's dependent
    # scenarios"
    assert len(art["ladder"]) == 3 and len(art["sim"]) >= 1
    # "Each of the four is under nominal in some ... though in fewer of them than the
    # profile interval is; the inverted test is among them"
    for name in OTHERS:
        assert 0 < summary["below_nominal"][name] < summary["below_nominal"]["profile"], name
    assert summary["below_nominal"]["profile"] <= worlds
    # "at a factor that differs by world, and in some worlds at no factor of the grid"
    assert 0 < summary["no_phi_of_the_grid_at_nominal"] < worlds
    factors = set()
    for rung in art["ladder"]:
        factors |= set(rung["summary"]["profile_scaled"]["smallest_phi_by_psi"].values())
    assert len(factors - {None}) > 1
    # "`union_bound` covers in every one of them"
    assert summary["union_bound_lowest_coverage"] == 1.0
    # after the item it follows, before the one on blocks
    first = readme.index("- **Other two-list intervals, tried and not adopted.**")
    here = readme.index("- **Those other intervals where the two lists depend")
    assert first < here < readme.index("- **Blocks, bursts and a class both lists lose;")


def test_llms_txt_names_the_latest_pages_and_claims_no_identification():
    text = (ROOT / "llms.txt").read_text()
    item = _bullet(text, "- [docs/TWO-LIST-ALT-DEPENDENCE.md]")
    for page in LATEST:
        assert f"]({page})" in item and (ROOT / page).exists()
    assert "post hoc and later again" in item and "none adopted" in item
    assert "part of a reason, for one rig" in item
    assert "an account and not an identification" in item
    assert "lists what stays unidentified" in item and "read the later one" in item
    assert _no_figure(item) and _says_no_more(item) == []
    # in the index after the line on the pages these two follow
    assert text.index("- [docs/TWO-LIST-ALT-INTERVALS.md]") < text.index(
        "- [docs/TWO-LIST-ALT-DEPENDENCE.md]"
    )
    # "The paper says neither": the paper's source names neither entry nor either page
    assert item.endswith("The paper says neither.")
    tex = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    for word in ("D222", "D223", "ALT-DEPENDENCE", "DISPERSION-LAW", "dispersion-law"):
        assert word not in tex, word
    # and how to read it is under how to read the results, beside the nominal level
    how = text.split("## How to read the results", 1)[1].split("\n## ", 1)[0]
    rule = _bullet(how, "- Study 5's dispersion is not explained away")
    assert "Post hoc, with no criterion" in rule and "`docs/STUDY5-DISPERSION-LAW.md`" in rule
    assert "is not a measure of dependence between the lists" in rule
    assert "not an estimate of the variance of the two-list count" in rule
    assert "lists what stays unidentified" in rule and "on one rig" in rule
    assert "Do not write that the widening is justified, identified or corrected by it." in rule
    assert _no_figure(rule)
    said = rule.replace("justified, identified or corrected by it", "")
    assert _says_no_more(said) == []
    assert how.index("- Study 5's interval is not a nominal 95% interval") < how.index(
        "- Study 5's dispersion is not explained away"
    )


def test_the_surfaces_and_the_pages_carry_the_same_entries():
    """A pointer is to a page that says it is of the entry named, and the table of commands
    and the decisions name the same pair."""
    readme = (ROOT / "README.md").read_text()
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    for page, entry, target in (
        (LATEST[0], "D222", "make two-list-alt-dependence-check"),
        (LATEST[1], "D223", "make study5-dispersion-law-check"),
    ):
        head = "\n".join((ROOT / page).read_text().splitlines()[:6])
        assert entry in head and "Post hoc" in head and "do not edit" in head
        assert f"\n**{entry}. " in decisions
        row = next(x for x in readme.splitlines() if x.startswith(f"| `{target}` |"))
        assert f"`{page}`" in row and entry in row and "post hoc" in row
    makefile = (ROOT / "Makefile").read_text()
    assert "two-list-alt-dependence-check:" in makefile
    assert "study5-dispersion-law-check:" in makefile


def test_a_surface_that_overstates_the_account_would_fail():
    """The checks above fire on a changed copy: each sentence here is one a hurried edit
    could write, and each is refused."""
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **Why the dispersion is above one in every scored run:")
    assert _says_no_more(item) == []
    for worse in (
        item.replace(
            "This is an account and not an identification", "The dispersion is identified"
        ),
        item + " The burst is the cause of the dispersion.",
        item + " The widening is justified by it.",
        item + " The dispersion estimates the variance of the count.",
        item + " This is now explained.",
    ):
        assert _says_no_more(worse) != [], worse[-80:]
    assert not _no_figure(item + " The median is 1.7358.", "D223")
    assert not _no_figure(item + " In 277 of the runs.", "D223")


# --- D233 is later again: the generated block's figures are a listing's ------------------
# The branch wrote one README item for D222, D223 and its own audit, and one line of
# llms.txt for the three pages. D228's items above already say the first two, each clause
# held to its artifact, so the integration kept of the branch's item the clause on the
# audit, as an item of its own, and of its test the part that holds that clause.

PEAK_AUDIT_PAGE = "docs/TWO-LIST-EXACT-PEAK-AUDIT.md"
ROBUSTNESS = ROOT / "artifacts" / "robustness"


def test_the_readme_says_the_generated_block_is_a_listing_and_how_it_sits_to_the_library():
    """The generated block on D183 prints a listing's figures as found with nothing
    simulated, where D222 had found the listing and the library apart on four tables
    (D233)."""
    readme = (ROOT / "README.md").read_text()
    item = _bullet(readme, "- **The figures of the generated block above are a listing's.**")
    assert "Post hoc, no criterion" in item and "no estimator, table or verdict changes" in item
    assert f"`{PEAK_AUDIT_PAGE}`, D233)" in item and (ROOT / PEAK_AUDIT_PAGE).exists()
    # words alone: the figures are the page's
    bare = re.sub(r"D2\d\d", "", item)
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", bare) == []
    # it is below the block it reads and below D228's items
    assert readme.index("<!-- two-list-exact:begin") < readme.index(item[:40])
    assert readme.index("- **Why the dispersion is above one in every scored run") < readme.index(
        item[:40]
    )
    # no figure higher, no count of the block changes, study 5's do not move, the grid's
    # lowest is lower at the four places the block prints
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


def test_llms_txt_names_the_audit_of_the_listing():
    text = (ROOT / "llms.txt").read_text()
    item = _bullet(text, "- [docs/TWO-LIST-EXACT-PEAK-AUDIT.md]")
    assert f"]({PEAK_AUDIT_PAGE})" in item and (ROOT / PEAK_AUDIT_PAGE).exists()
    assert "none of them too low" in item and "for the owner" in item
    assert re.findall(r"\d+\.\d+|\b\d{2,}\b", item) == []
    assert "The paper does not say it." in item
    second = "docs/TWO-LIST-PROFILE-PEAK-AUDIT.md"  # D234: the same cause, the records rebuilt
    assert f"]({second})" in item and (ROOT / second).exists()
    readme = (ROOT / "README.md").read_text()
    assert f"`{second}`, D234)" in _bullet(
        readme, "- **The figures of the generated block above are a listing's.**"
    )
    tex = (ROOT / "paper" / "lacuna-v1.tex").read_text()
    assert "D233" not in tex and "D234" not in tex
    assert Path(PEAK_AUDIT_PAGE).name not in tex and Path(second).name not in tex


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
