"""What adding the library's figures and the floor rows to the card would move, tried in scratch.

Post hoc; D256. Not registered, no criterion, written knowing every result; no verdict,
table or estimator depends on it. Nothing is adopted: `MEASUREMENT_CARD.json`,
`scripts/make_card.py`, D234's script and record and every other file of the tree are read
and none is written but this script's own record and page.

D243 found that the card's `two_list_exact` block prints D183's listing with no floor row
(rule 5) and no figure of the library's, wrote such a block, and took it out again because
D234's record (`artifacts/robustness/two-list-profile-peak-audit.json`) pins the card whole.
It left the owner a question: whether the card should carry the rows, "with D234's record
made again or its pin narrowed to the cells it copies". This script answers what each
would cost, by doing both in a copy of the tree and running the tree's own checks there.

What it does, in a copy of the tracked files under a scratch folder:

0. Runs the checks below on the unchanged copy. All must pass, or nothing is written.
1. The block. `with_floor_rows` puts a `library_and_floor` block inside `two_list_exact`,
   every figure read from D233's record (`artifacts/robustness/two-list-exact-peak-audit.json`);
   the copy's `make_card.py` gains three lines that call it, and writes the copy's card.
   The card's bytes and figures before and after, and what the checks then say.
2. Route R, the record made again. The one leaf of D234's record that reads the card is
   written again in the copy (the record is not built again: that is tens of minutes; see
   "Not run"), then every dependent that takes seconds is written again by its own script.
3. Route N, the pin narrowed. The copy's D234 script pins a hash of the cells of the card
   it copies in place of the file; the record's leaf is replaced; the same dependents.
4. Two later edits of the card, tried on both routes: one outside the cells D234 copies,
   one inside them.
5. By value: every tracked file that holds the sha256 of another, followed from the card
   until nothing new is reached, with D234's pin as it is and without it.

    PYTHONPATH=src uv run python scripts/card_floor_block_consequences.py           # writes
    PYTHONPATH=src uv run python scripts/card_floor_block_consequences.py --check   # compares

About a minute of one processor, most of it the tree's own focused tests run in the copy.
"""

from __future__ import annotations

import argparse
import copy
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D256"
CARD = "MEASUREMENT_CARD.json"
MAKE_CARD = "scripts/make_card.py"
ME = "scripts/card_floor_block_consequences.py"
D183 = "artifacts/robustness/two-list-exact-coverage.json"
D233 = "artifacts/robustness/two-list-exact-peak-audit.json"
D234 = "artifacts/robustness/two-list-profile-peak-audit.json"
D234_SCRIPT = "scripts/two_list_profile_peak_audit.py"
CLAIMS = "tests/fixtures/repro/statistical_claim_audit.json"
CLAIMS_SCRIPT = "scripts/statistical_claim_audit.py"
CLAIMS_PAGE = "docs/STATISTICAL-CLAIM-AUDIT.md"
CAVEATS = "docs/DATASET-CAVEATS.md"
CAVEATS_SCRIPT = "scripts/dataset_card_caveats.py"
HELD = "tests/fixtures/repro/two_list_peak_audits_held.json"
HELD_SCRIPT = "scripts/two_list_peak_audits_held.py"
README = "README.md"
MANIFEST = "artifacts/release/manifest.json"
# What the record was made from. A change to any of these and the record is made again.
PINNED = (
    CARD, MAKE_CARD, D183, D233, D234, D234_SCRIPT, CLAIMS, CLAIMS_SCRIPT, CLAIMS_PAGE,
    CAVEATS, CAVEATS_SCRIPT, HELD, HELD_SCRIPT,
)  # fmt: skip
OUT = ROOT / "tests" / "fixtures" / "repro" / "card_floor_block_consequences.json"
PAGE = ROOT / "docs" / "CARD-FLOOR-BLOCK-CONSEQUENCES.md"
FLOORS = ("trust_trace", "union_count", "union_bound")
PLACES = 4  # the card's decimals for this block (scripts/make_card.py)
BLOCK = "library_and_floor"

# The tree's own checks, run in the copy. Each is seconds; none builds a dataset, a paper
# or a record of tens of minutes.
SCRIPT_CHECKS = {
    "D234's quick check": [D234_SCRIPT, "--check", "--quick"],
    "D243's check": [CLAIMS_SCRIPT, "--check"],
    "the caveats page's check": [CAVEATS_SCRIPT, "--check"],
    "D245's quick check": [HELD_SCRIPT, "--check", "--quick"],
    "the floor report's check": ["scripts/floor_report.py", "--check"],
}
TEST_FILES = (
    "tests/test_two_list_profile_peak_audit.py",
    "tests/test_statistical_claim_audit.py",
    "tests/test_published_claims.py",
    "tests/test_dataset_card_caveats.py",
    "tests/test_two_list_peak_audits_held.py",
)
CARD_STEP = "`make card` gives the card on file"
# Why a test fails once everything that takes seconds is written again. Typed, from reading
# each test; the record holds which tests fail, and a test not named here is printed as
# not read.
STILL_FAILS = {
    "test_the_card_is_left_as_d234_pins_it": "the test asserts that the card's "
    "`two_list_exact` does not name `union_bound` and that D234's record pins the card "
    "whole. It holds D243's finding in place and has to be rewritten with the block.",
    "test_the_record_of_the_dry_run_holds_to_itself": "`artifacts/dataset_card/dry-run.json` "
    "holds the hash of `docs/DATASET-CAVEATS.md`, which prints the hash of D234's record. "
    "The record is made by building the dataset twice at a clean commit; not done here.",
}


class Refused(SystemExit):
    """The tree is not the one this prototype was written against."""


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def half_up(x: float, places: int) -> str:
    return str(Decimal(repr(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def leaves(x, at=()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, (*at, str(k)))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from leaves(v, (*at, str(i)))
    else:
        yield at, x


# --- 1. the block ------------------------------------------------------------------


def _row(row: dict, method: str) -> dict:
    """One world: the listing's figure, the library's, the three floors, the reading."""
    m = row[method]
    out = {"listed": round(m["listed_coverage"], PLACES), "library": round(m["coverage"], PLACES)}
    for k in ("listed", "library"):
        src = m["listed_coverage" if k == "listed" else "coverage"]
        if float(half_up(src, PLACES)) != out[k]:
            raise Refused(f"{src} rounds two ways at {PLACES} places")
    for f in FLOORS:
        out[f] = round(row[f]["coverage"], PLACES)
    out["union_bound_has_no_upper_end"] = round(row["union_bound"]["unbounded_rate"], PLACES)
    out["against_union_bound"] = row["against_union_bound"][method]
    return out


def _part(peak: dict, part: str) -> dict:
    s = peak[part]["summary"]["ll_sa_hom"]
    at = s["corrected"]["min_at"]
    row = next(
        r for r in peak[part]["rows"] if all(r[k] == at[k] for k in ("n", "p_logs", "p_state"))
    )
    return {
        "cells": s["cells"],
        "below_nominal": s["corrected"]["below_nominal"],
        "below_the_bar": s["corrected"]["below_the_bar"],
        "lose_to_union_bound": s["loses_to_union_bound"],
        "lowest_at": at,
        "lowest": _row(row, "ll_sa_hom"),
    }


def floor_block(peak: dict) -> dict:
    """The block, every figure from D233's record."""
    return {
        "source": D233,
        "note": "Post hoc (D233). `listed` is the figure of this block's siblings, from "
        "D183's listing, which takes the top of the profile from five whole counts; "
        "`library` is the same coverage with the top found by the library's search. The "
        "three floor rows are exact coverages in the same world. `against_union_bound` is "
        "the floor report's rule at the nominal level and is no study's criterion.",
        "study5_primary_condition": {
            "at_dispersion_1": _row(peak["study5"][0], "ll_sa_hom"),
            "at_the_median_dispersion": _row(peak["study5"][1], "ll_sa_hom"),
        },
        "same_rates_other_counts": _part(peak, "curve"),
        "grid_chosen_after_the_results": _part(peak, "grid"),
        "anchor_g1_where_its_assumption_holds": {
            r["scenario"]: _row(r, "anchor_g1") for r in peak["sim_anchor"]
        },
    }


def with_floor_rows(block: dict, peak: dict) -> dict:
    """`two_list_exact` with the new block beside what it has. No leaf it has is changed."""
    if BLOCK in block:
        raise Refused(f"the card's two_list_exact already has `{BLOCK}`")
    new = floor_block(peak)
    s5, old = new["study5_primary_condition"], block["study5_primary_condition"]
    held = [
        (s5["at_dispersion_1"]["listed"], old["ll_sa_hom_at_dispersion_1"]),
        (s5["at_the_median_dispersion"]["listed"], old["ll_sa_hom_at_the_median_dispersion"]),
        *(
            (new[p]["lowest"]["listed"], block[p]["lowest"])
            for p in ("same_rates_other_counts", "grid_chosen_after_the_results")
        ),
        *(
            (new["anchor_g1_where_its_assumption_holds"][s]["listed"], v["exact"])
            for s, v in block["anchor_g1_where_its_assumption_holds"]["by_scenario"].items()
        ),
    ]
    if any(a != b for a, b in held):
        raise Refused("a `listed` figure of the new block is not the card's figure beside it")
    return {**block, BLOCK: new}


# Put before the line of scripts/make_card.py that writes the card, in the copy only.
MAKE_CARD_ANCHOR = "    args.out.parent.mkdir(parents=True, exist_ok=True)\n"
MAKE_CARD_LINES = (
    '    if "two_list_exact" in card:  # the prototype of D256; in a copy of the tree only\n'
    "        import card_floor_block_consequences as _d249\n\n"
    '        _peak = json.loads((rob / "two-list-exact-peak-audit.json").read_text())\n'
    '        card["two_list_exact"] = _d249.with_floor_rows(card["two_list_exact"], _peak)\n'
)

# --- 3. the narrowed pin, as an edit of D234's script in the copy only -------------

NARROW_KEY = "card_cells_pinned"
NARROW_EDITS = (
    # the whole-file pin goes
    (
        '    "src/lacuna/estimators/loglinear.py",\n    "MEASUREMENT_CARD.json",\n)\n',
        '    "src/lacuna/estimators/loglinear.py",\n)\n',
    ),
    # the cells the audit copies, read from the card itself, and their hash
    (
        "def _differs(a: dict, b: dict) -> dict:\n",
        "def card_cells_on_the_card() -> dict:\n"
        '    """What `card_cells` copies, read from the card: the part of it the page reasons\n'
        '    from. Leaves the card has beside these are not read."""\n'
        '    c = json.loads(CARD.read_text())["two_list_exact"]\n'
        '    s5 = c["study5_primary_condition"]\n'
        '    anchor = c["anchor_g1_where_its_assumption_holds"]\n'
        '    keys = card_cells(_on_file("D183"))["grid_chosen_after_the_results"]\n'
        "    return {\n"
        '        "ll_sa_hom_at_dispersion_1": s5["ll_sa_hom_at_dispersion_1"],\n'
        '        "ll_sa_hom_at_the_median_dispersion": s5["ll_sa_hom_at_the_median_dispersion"],\n'
        '        "same_rates_other_counts": {k: c["same_rates_other_counts"][k] for k in keys},\n'
        '        "grid_chosen_after_the_results": {\n'
        '            k: c["grid_chosen_after_the_results"][k] for k in keys\n'
        "        },\n"
        '        "below_nominal": anchor["below_nominal"],\n'
        '        "below_the_bar": anchor["below_the_bar"],\n'
        '        "by_scenario": {k: v["exact"] for k, v in anchor["by_scenario"].items()},\n'
        "    }\n\n\n"
        "def card_cells_pin() -> dict:\n"
        "    cells = card_cells_on_the_card()\n"
        "    text = json.dumps(cells, sort_keys=True, separators=(',', ':'))\n"
        "    return {\n"
        '        "of": "MEASUREMENT_CARD.json, the cells of two_list_exact this audit copies",\n'
        '        "leaves": len(list(_leaves(cells))),\n'
        '        "sha256": hashlib.sha256(text.encode()).hexdigest(),\n'
        "    }\n\n\n"
        "def _differs(a: dict, b: dict) -> dict:\n",
    ),
    # the record holds it
    (
        '        "pinned": {p: sha256(ROOT / p) for p in PINNED},\n'
        '        "window": list(WINDOW),\n',
        '        "pinned": {p: sha256(ROOT / p) for p in PINNED},\n'
        '        "card_cells_pinned": card_cells_pin(),\n'
        '        "window": list(WINDOW),\n',
    ),
    # and the quick check holds the card to it, and to D183's record as the test does
    (
        "    if not PAGE.is_file() or PAGE.read_text() != page(d):\n"
        '        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact\'s page")\n'
        "    look = tl.Lookup(loglinear.CAP_RATIO * SMALL_N + 3)\n",
        '    if d.get("card_cells_pinned") != card_cells_pin():\n'
        '        problems.append("the cells of the card this audit copies changed")\n'
        '    if card_cells_on_the_card() != card_cells(_on_file("D183")):\n'
        '        problems.append("the cells of the card this audit copies are not D183\'s")\n'
        "    if not PAGE.is_file() or PAGE.read_text() != page(d):\n"
        '        problems.append(f"{PAGE.relative_to(ROOT)} is not the artifact\'s page")\n'
        "    look = tl.Lookup(loglinear.CAP_RATIO * SMALL_N + 3)\n",
    ),
)


def edit_once(text: str, old: str, new: str, what: str) -> str:
    if text.count(old) != 1:
        raise Refused(f"{what}: the lines the prototype edits are not there once")
    return text.replace(old, new)


# --- the copy, and the checks run in it --------------------------------------------


def tracked() -> list[str]:
    r = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if r.returncode != 0:
        raise Refused("this needs a git checkout: the copy is of the tracked files")
    return sorted(p for p in r.stdout.split("\0") if p and (ROOT / p).is_file())


def copy_tree(files: list[str], to: Path) -> None:
    for rel in files:
        dst = to / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)
    shutil.copyfile(ROOT / ME, to / ME)  # the copy's make_card.py imports it


def _run(tree: Path, args: list[str]) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "PYTHONPATH": str(tree / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
    }
    return subprocess.run(
        [sys.executable, *args], cwd=tree, env=env, capture_output=True, text=True, check=False
    )


def make_card(tree: Path) -> bytes:
    out = tree / ".card-made-again.json"
    r = _run(tree, [MAKE_CARD, "--out", str(out)])
    if r.returncode != 0:
        raise Refused(f"make_card.py failed in the copy: {r.stderr[-400:]}")
    made = out.read_bytes()
    out.unlink()
    return made


def checks(tree: Path) -> dict:
    """Every check, in the copy as it stands: passes or not, and what it said if not."""
    out = {CARD_STEP: {"passes": make_card(tree) == (tree / CARD).read_bytes()}}
    for name, args in SCRIPT_CHECKS.items():
        r = _run(tree, args)
        said = (r.stderr.strip() or r.stdout.strip()).replace(str(tree) + "/", "")
        out[name] = {"passes": r.returncode == 0}
        if r.returncode != 0:
            out[name]["said"] = sorted(set(said.splitlines()))[:6]
    for rel in TEST_FILES:
        r = _run(tree, ["-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", rel])
        failed = sorted(re.findall(r"^FAILED \S+::(\S+)", r.stdout, re.M))
        if r.returncode not in (0, 1) or (r.returncode == 1 and not failed):
            raise Refused(f"pytest could not run {rel} in the copy: {r.stdout[-400:]}")
        out[rel] = {"passes": r.returncode == 0}
        if failed:
            out[rel]["tests_that_fail"] = failed
    return out


def failing(c: dict) -> list[str]:
    return [k for k, v in c.items() if not v["passes"]]


def delta(before: bytes, after: bytes) -> dict:
    a, b = before.decode().splitlines(), after.decode().splitlines()
    added = removed = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            removed += i2 - i1
            added += j2 - j1
    return {
        "bytes_before": len(before),
        "bytes_after": len(after),
        "lines_removed": removed,
        "lines_added": added,
        "sha256_before": sha_bytes(before),
        "sha256_after": sha_bytes(after),
    }


def changed(tree: Path, files: list[str]) -> dict:
    out = {}
    for rel in files:
        was, now = (ROOT / rel).read_bytes(), (tree / rel).read_bytes()
        if was != now:
            out[rel] = delta(was, now)
    return out


def write_json(path: Path, d: dict, **kw) -> None:
    path.write_text(json.dumps(d, indent=1, **kw) + "\n")


# --- the routes --------------------------------------------------------------------


def write_card(tree: Path) -> None:
    p = tree / MAKE_CARD
    p.write_text(edit_once(p.read_text(), MAKE_CARD_ANCHOR, MAKE_CARD_LINES + MAKE_CARD_ANCHOR, p))
    (tree / CARD).write_bytes(make_card(tree))


def repin_whole(tree: Path) -> None:
    """Route R: the leaf of D234's record that reads the card, and nothing else of it."""
    d = json.loads((tree / D234).read_text())
    d["pinned"][CARD] = sha(tree / CARD)
    write_json(tree / D234, d)


def narrow(tree: Path) -> None:
    """Route N: D234's script pins the cells it copies, and its record says so."""
    p = tree / D234_SCRIPT
    text = p.read_text()
    for old, new in NARROW_EDITS:
        text = edit_once(text, old, new, D234_SCRIPT)
    p.write_text(text)
    r = _run(
        tree,
        ["-c", "import sys, json; sys.path.insert(0, 'scripts'); "
         "import two_list_profile_peak_audit as pa; print(json.dumps(pa.card_cells_pin()))"],
    )  # fmt: skip
    if r.returncode != 0:
        raise Refused(f"the narrowed script does not run in the copy: {r.stderr[-400:]}")
    d, out = json.loads((tree / D234).read_text()), {}
    for k, v in d.items():  # the key goes where the edited `build` puts it
        out[k] = {p: h for p, h in v.items() if p != CARD} if k == "pinned" else v
        if k == "pinned":
            out[NARROW_KEY] = json.loads(r.stdout)
    write_json(tree / D234, out)


def dependents(tree: Path) -> dict:
    """What holds D234's record or the card and takes seconds, written again by its own
    script. D245's record is tens of minutes whole: its one leaf is written here."""
    how = {}
    # D245's leaf before D243's record: since D257 D243's script pins D245's record, and
    # made in the other order its own check calls it stale (the integration's entry, D259).
    d = json.loads((tree / HELD).read_text())
    d["pinned"][D234] = sha(tree / D234)
    write_json(tree / HELD, d)
    for rel, args in ((CAVEATS, [CAVEATS_SCRIPT]), (CLAIMS, [CLAIMS_SCRIPT])):
        r = _run(tree, args)
        if r.returncode != 0:
            raise Refused(f"{args[0]} failed in the copy: {(r.stderr or r.stdout)[-400:]}")
        how[rel] = f"written again by `{args[0]}`"
    how[CLAIMS_PAGE] = how[README] = how[CLAIMS]
    how[HELD] = "one leaf written here (the hash of D234's record); not made again"
    return how


def later_edits(tree: Path) -> dict:
    """Two edits of the card after the route is taken, each tried alone and undone."""
    path = tree / CARD
    kept, out = path.read_bytes(), {}
    card = json.loads(kept)
    outside = copy.deepcopy(card)
    outside["two_list_exact"][BLOCK]["note"] += " (a later edit, outside the copied cells)"
    inside = copy.deepcopy(card)
    grid = inside["two_list_exact"]["grid_chosen_after_the_results"]
    grid["lowest"] = inside["two_list_exact"][BLOCK]["grid_chosen_after_the_results"]["lowest"][
        "library"
    ]
    for name, edited in (
        ("a sentence of the new block's note", outside),
        ("the grid's lowest figure set to the library's", inside),
    ):
        path.write_text(json.dumps(edited, indent=2, sort_keys=True) + "\n")
        r = _run(tree, SCRIPT_CHECKS["D234's quick check"])
        r2 = _run(tree, SCRIPT_CHECKS["D243's check"])
        out[name] = {
            "the_card_differs": path.read_bytes() != kept,
            "D234's quick check passes": r.returncode == 0,
            "D243's check passes": r2.returncode == 0,
        }
    path.write_bytes(kept)
    return out


def route(base: Path, to: Path, files: list[str], first) -> dict:
    shutil.copytree(base, to)
    first(to)
    after_pin = checks(to)
    how = dependents(to)
    end = checks(to)
    moved = changed(to, files)
    return {
        "checks_failing_once_d234s_record_says_it": failing(after_pin),
        "written_again": how,
        "checks_failing_at_the_end": failing(end),
        "checks": {"once_d234s_record_says_it": after_pin, "at_the_end": end},
        "files_that_differ_from_the_tree": moved,
        "later_edits_of_the_card": later_edits(to),
    }


# --- 5. who holds whose hash, by value ---------------------------------------------

_HEX = re.compile(rb"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")


def holders(files: list[str]) -> dict[str, list[str]]:
    """For each tracked file, the tracked files whose bytes hold its sha256. This script's
    own record is left out: its pins are of the files it read, and it is made in a minute."""
    mine_rel = OUT.relative_to(ROOT).as_posix()
    blobs = {rel: (ROOT / rel).read_bytes() for rel in files if rel != mine_rel}
    mine = {sha_bytes(b): rel for rel, b in blobs.items()}
    out: dict[str, set[str]] = {}
    for rel, b in blobs.items():
        for h in set(_HEX.findall(b)):
            of = mine.get(h.decode())
            if of and of != rel:
                out.setdefault(of, set()).add(rel)
    return {k: sorted(v) for k, v in out.items()}


def reach(held_by: dict[str, list[str]], start: str, without: tuple[str, str] | None) -> list:
    """Rounds: files that hold the hash of a file of the round before. A file that holds a
    hash is itself written again when that hash moves, so its own hash moves."""
    seen, rounds, now = {start}, [], [start]
    while now:
        nxt = sorted(
            {g for f in now for g in held_by.get(f, []) if g not in seen and (f, g) != without}
        )
        if nxt:
            rounds.append(nxt)
        seen |= set(nxt)
        now = nxt
    return rounds


# --- the record --------------------------------------------------------------------


def figures(tree_card: dict, peak: dict) -> dict:
    """What the new block prints, and which of its figures the card did not hold."""
    new = tree_card["two_list_exact"][BLOCK]
    rows = [
        ("study 5, cutoff unscaled", new["study5_primary_condition"]["at_dispersion_1"]),
        (
            "study 5, median dispersion",
            new["study5_primary_condition"]["at_the_median_dispersion"],
        ),
        ("lowest of the curve", new["same_rates_other_counts"]["lowest"]),
        ("lowest of the grid", new["grid_chosen_after_the_results"]["lowest"]),
        *new["anchor_g1_where_its_assumption_holds"].items(),
    ]
    counts = {}
    for part, key in (
        ("curve", "same_rates_other_counts"),
        ("grid", "grid_chosen_after_the_results"),
    ):
        s = peak[part]["summary"]["ll_sa_hom"]
        counts[part] = {
            k: {"listed": s["listed"][k], "library": new[key][k]}
            for k in ("below_nominal", "below_the_bar")
        } | {"cells": new[key]["cells"], "lose_to_union_bound": new[key]["lose_to_union_bound"]}
    return {
        "rows": [
            {"world": w, **r, "library_differs_at_the_cards_places": r["listed"] != r["library"]}
            for w, r in rows
        ],
        "worlds": len(rows),
        "library_differs_at_the_cards_places": sum(r["listed"] != r["library"] for _, r in rows),
        "library_above_the_listing": sum(r["library"] > r["listed"] for _, r in rows),
        "lose_to_union_bound": sum(r["against_union_bound"] == "loses" for _, r in rows),
        "counts": counts,
    }


def readme_gate(old: dict, new: dict) -> dict:
    """tests/test_published_claims.py lets the README's Status section state a number found
    anywhere in the card. What the new block adds to that set, by the test's own function."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_published_claims as tp

    before, after = tp._card_values(old, set()), tp._card_values(new, set())
    return {
        "strings_the_gate_allows_before": len(before),
        "strings_the_gate_allows_after": len(after),
        "added": sorted(after - before),
        "removed": sorted(before - after),
    }


def claims_record(tree: Path) -> dict:
    """What D243's record, page and README block say once written again in the copy."""
    was, now = json.loads((ROOT / CLAIMS).read_text()), json.loads((tree / CLAIMS).read_text())
    a, b = dict(leaves(was)), dict(leaves(now))
    moved = {
        "/".join(k): {"on_file": a.get(k), "in_the_copy": b.get(k)}
        for k in sorted(set(a) | set(b))
        if a.get(k) != b.get(k)
    }
    by = now["printed_from_d183"]["by_surface"]["card"]
    typed = {
        README: "its `two_list_exact` still carries the listing's figures and no floor row",
        CLAIMS_PAGE: "so a block of the library's figures and the floors was not added to it",
    }
    return {
        "leaves_that_differ": moved,
        "leaves_that_differ_other_than_hashes": sorted(k for k in moved if "pinned/" not in k),
        "the_record_then_says_the_card_names_union_bound": by["names_union_bound_in_the_same_item"],
        "and_every_floor_row": by["names_every_floor_row"],
        "the_readme_block_differs": (ROOT / README).read_bytes() != (tree / README).read_bytes(),
        # sentences typed in D243's script, which writing its record again does not change
        "typed_sentences_still_printed": {
            rel: " ".join(s.split()) in " ".join((tree / rel).read_text().split())
            for rel, s in typed.items()
        },
        "typed_sentences": typed,
    }


def build(scratch: Path, say=lambda *_: None) -> dict:
    files = tracked()
    peak = json.loads((ROOT / D233).read_text())
    base = scratch / "base"
    copy_tree(files, base)
    say("0. the checks on the unchanged copy")
    start = checks(base)
    if failing(start):
        raise Refused(f"checks fail on the unchanged copy, nothing written: {failing(start)}")
    on_file = (ROOT / D234).read_text()
    say("1. the block, and the card written by the copy's make_card.py")
    write_card(base)
    old_card = json.loads((ROOT / CARD).read_text())
    new_card = json.loads((base / CARD).read_text())
    ob, nb = dict(leaves(old_card["two_list_exact"])), dict(leaves(new_card["two_list_exact"]))
    with_card = checks(base)
    say("2. route R: the record's leaf written again")
    r = route(base, scratch / "r", files, repin_whole)
    say("3. route N: the pin narrowed")
    n = route(base, scratch / "n", files, narrow)
    say("5. who holds whose hash")
    held_by = holders(files)
    d234_holds_card = CARD in json.loads(on_file)["pinned"]
    return {
        "note": (
            f"Post hoc ({DECISION}): not registered, no criterion, no verdict depends on it. "
            "What adding the library's figures and the floor rows to the card's "
            "`two_list_exact` would move, tried in a copy of the tree. Nothing is adopted: "
            "the card, make_card.py, D234's script and record are as they were."
        ),
        "pinned": {p: sha(ROOT / p) for p in PINNED},
        "checks_run_in_the_copy": [CARD_STEP, *SCRIPT_CHECKS, *TEST_FILES],
        "unchanged_copy": {"checks_failing": failing(start)},
        "d234s_pin": {
            "the_record_pins_the_card_whole": d234_holds_card,
            "the_pin_is_the_cards_hash_now": json.loads(on_file)["pinned"].get(CARD)
            == sha(ROOT / CARD),
            "the_record_is_byte_for_byte_its_json": on_file
            == json.dumps(json.loads(on_file), indent=1) + "\n",
            # where the script reads the card or a pin: nowhere but the pins and the quick check
            "lines_of_the_script_that_name_the_card_or_hash_a_file": [
                line.strip()
                for line in (ROOT / D234_SCRIPT).read_text().splitlines()
                if re.search(r"\bCARD\b|sha256\(|\bPINNED\b|\"MEASUREMENT_CARD", line)
                and not line.lstrip().startswith("#")
            ],
        },
        "card": {
            **delta((ROOT / CARD).read_bytes(), (base / CARD).read_bytes()),
            "top_level_blocks": len(new_card),
            "top_level_blocks_that_differ": sorted(
                k for k in set(old_card) | set(new_card) if old_card.get(k) != new_card.get(k)
            ),
            "leaves_of_two_list_exact_before": len(ob),
            "leaves_of_two_list_exact_after": len(nb),
            "leaves_it_had_that_changed_or_went": sorted(
                "/".join(k) for k in ob if nb.get(k, ob) != ob[k] or k not in nb
            ),
            "lines_added_to_make_card": len(MAKE_CARD_LINES.splitlines()),
        },
        "figures": figures(new_card, peak),
        "readme_gate": readme_gate(old_card, new_card),
        "with_the_card_written_and_nothing_else": {
            "checks_failing": failing(with_card),
            "checks": with_card,
        },
        "route_R_the_record_made_again": r,
        "route_N_the_pin_narrowed": n
        | {
            "lines_of_d234s_script": delta(
                (ROOT / D234_SCRIPT).read_bytes(), (scratch / "n" / D234_SCRIPT).read_bytes()
            ),
        },
        "d243s_record_in_the_copy": claims_record(scratch / "r"),
        "held_by_value": {
            "holders_of_the_card": held_by.get(CARD, []),
            "holders_of_d234s_record": held_by.get(D234, []),
            "from_the_card": reach(held_by, CARD, None),
            "from_the_card_without_d234s_pin": reach(held_by, CARD, (CARD, D234)),
            "from_d234s_record": reach(held_by, D234, None),
        },
    }


# --- the page ----------------------------------------------------------------------


def _yn(x: bool) -> str:
    return "yes" if x else "no"


def _names(xs) -> str:
    return ", ".join(f"`{x}`" if "/" in x or "." in x else x for x in xs) if xs else "none"


def _checks_table(states: list[tuple[str, dict]]) -> list[str]:
    L = ["| check, run in the copy | " + " | ".join(n for n, _ in states) + " |"]
    L.append("|---" * (len(states) + 1) + "|")
    for name in states[0][1]:
        cells = []
        for _, c in states:
            v = c[name]
            cells.append(
                "passes"
                if v["passes"]
                else "fails" + (f" ({len(v['tests_that_fail'])})" if "tests_that_fail" in v else "")
            )
        label = f"`{name}`" if name.startswith("tests/") else name
        L.append(f"| {label} | " + " | ".join(cells) + " |")
    return L


def page(d: dict) -> str:
    c, f, g = d["card"], d["figures"], d["readme_gate"]
    r, n = d["route_R_the_record_made_again"], d["route_N_the_pin_narrowed"]
    w, q, h, pin = (
        d["with_the_card_written_and_nothing_else"],
        d["d243s_record_in_the_copy"],
        d["held_by_value"],
        d["d234s_pin"],
    )
    L = [
        "# The card's floor rows: what adding them would move, tried in a copy",
        "",
        f"Generated by `{ME}` from `{OUT.relative_to(ROOT)}`; not typed. Post hoc "
        f"({DECISION}): not registered, no criterion, written knowing every result, and no "
        "verdict depends on it. Written by an AI assistant; the owner has not read it. "
        "Nothing is adopted: `MEASUREMENT_CARD.json`, `scripts/make_card.py`, D234's script "
        "and record and every other file this is about are as they were. Every edit below "
        "was made in a copy of the tracked files, and the checks named were run there.",
        "",
        "## What was asked",
        "",
        "D243 found that the card's `two_list_exact` block prints D183's listing with no "
        "floor row and no figure of the library's, and did not add them: D234's record pins "
        "the card whole. It asked the owner whether the card should carry them, with D234's "
        "record made again or its pin narrowed to the cells it copies. This page says what "
        "each costs, in bytes and in figures.",
        "",
        "## 1. D234's pin",
        "",
        "- D234's record pins the card by the hash of the file: "
        f"{_yn(pin['the_record_pins_the_card_whole'])}; the pin is the card's hash now: "
        f"{_yn(pin['the_pin_is_the_cards_hash_now'])}.",
        "- What the audit uses of the card is a copy of some cells of `two_list_exact`, which "
        "its page reasons from and `tests/test_two_list_profile_peak_audit.py` holds to the "
        "card. The lines of the script that name the card or hash a file, comments left out:",
        "",
        *(f"  - `{x}`" for x in pin["lines_of_the_script_that_name_the_card_or_hash_a_file"]),
        "",
        "  The card's hash therefore reaches one leaf of the record and the quick check, and "
        "no figure, table or line of the page. That is read from the source, not shown by "
        "building the record again.",
        f"- The record on file is byte for byte `json.dumps(record, indent=1)`: "
        f"{_yn(pin['the_record_is_byte_for_byte_its_json'])}. So a record with one leaf "
        "written again is the file the script would write if every other leaf came out as it "
        "is on file. The script's whole check compares numbers at a tolerance; whether another "
        "run gives every other leaf to the last digit is not established here.",
        "",
        "## 2. The block, and the card with it",
        "",
        f"`with_floor_rows` puts one block, `{BLOCK}`, inside `two_list_exact`, every figure "
        f"read from D233's record (`{D233}`) at the card's {PLACES} places. In the copy, "
        f"`scripts/make_card.py` gained {c['lines_added_to_make_card']} lines and wrote the "
        "card.",
        "",
        "| | on file | in the copy |",
        "|---|---|---|",
        f"| bytes | {c['bytes_before']} | {c['bytes_after']} |",
        f"| sha256 | `{c['sha256_before']}` | `{c['sha256_after']}` |",
        f"| leaves of `two_list_exact` | {c['leaves_of_two_list_exact_before']} | "
        f"{c['leaves_of_two_list_exact_after']} |",
        "",
        f"- Lines added: {c['lines_added']}; removed: {c['lines_removed']}.",
        f"- Top-level blocks that differ, of {c['top_level_blocks']}: "
        f"{_names(c['top_level_blocks_that_differ'])}.",
        "- Leaves `two_list_exact` had that changed or went: "
        f"{_names(c['leaves_it_had_that_changed_or_went'])}.",
        "",
        "The figures the block would print. `listed` is the figure the card has now; "
        "the rest are new to the card.",
        "",
        "| world | listed | library | differs | `trust_trace` | `union_count` | `union_bound` | "
        "`union_bound` with no upper end | against `union_bound` |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for x in f["rows"]:
        L.append(
            f"| {x['world']} | {x['listed']:.4f} | {x['library']:.4f} | "
            f"{_yn(x['library_differs_at_the_cards_places'])} | {x['trust_trace']:.4f} | "
            f"{x['union_count']:.4f} | {x['union_bound']:.4f} | "
            f"{x['union_bound_has_no_upper_end']:.4f} | {x['against_union_bound']} |"
        )
    L += [
        "",
        f"- Of {f['worlds']} worlds the library's figure differs from the listing's at the "
        f"card's places in {f['library_differs_at_the_cards_places']}, is above it in "
        f"{f['library_above_the_listing']}, and the interval loses to `union_bound` by the "
        f"floor report's rule in {f['lose_to_union_bound']}. A floor printed as 0.0000 is the "
        "record's figure at these places and need not be a zero.",
    ]
    for part, k in f["counts"].items():
        L.append(
            f"- The {part}, {k['cells']} cells: under nominal {k['below_nominal']['listed']} "
            f"listed and {k['below_nominal']['library']} by the library; under the bar "
            f"{k['below_the_bar']['listed']} and {k['below_the_bar']['library']}; lose to "
            f"`union_bound` {k['lose_to_union_bound']}."
        )
    L += [
        "- `tests/test_published_claims.py` lets the README's Status section state any number "
        "found in the card. By the test's own function the card gives "
        f"{g['strings_the_gate_allows_before']} such strings now and "
        f"{g['strings_the_gate_allows_after']} with the block; "
        f"{len(g['added'])} are added and {len(g['removed'])} removed. The gate is wider by "
        "those, which is a cost of any figure added to the card. Added: "
        + (", ".join(g["added"]) or "none")
        + ".",
        "",
        "## 3. What the tree's checks say",
        "",
        "The first column is the card written and nothing else. Route R writes again the one "
        "leaf of D234's record that reads the card. Route N edits D234's script, in the copy, "
        "to pin a hash of the cells it copies in place of the file, and replaces the leaf. "
        '"Then" is after the dependents that take seconds were written again by their own '
        "scripts.",
        "",
        *_checks_table(
            [
                ("card only", w["checks"]),
                ("R: leaf", r["checks"]["once_d234s_record_says_it"]),
                ("R: then", r["checks"]["at_the_end"]),
                ("N: pin", n["checks"]["once_d234s_record_says_it"]),
                ("N: then", n["checks"]["at_the_end"]),
            ]
        ),
        "",
    ]
    for name, v in w["checks"].items():
        if "tests_that_fail" in v:
            L.append(f"- Card only, `{name}`: {_names(v['tests_that_fail'])}.")
    L += ["", "Tests that still fail at the end of a route, and why:", ""]
    for label, x in (("R", r), ("N", n)):
        for name, v in x["checks"]["at_the_end"].items():
            for t in v.get("tests_that_fail", []):
                why = STILL_FAILS.get(t, "not read by this script")
                L.append(f"- Route {label}, `{name}::{t}`: {why}")
    L += [
        "",
        "Written again in the copy, on either route:",
        "",
        *(f"- `{k}`: {v}" for k, v in r["written_again"].items()),
        "",
        "Files of the copy that differ from the tree at the end:",
        "",
        "| file | route R: lines removed, added | bytes | route N: lines removed, added | bytes |",
        "|---|---|---|---|---|",
    ]
    fr, fn = r["files_that_differ_from_the_tree"], n["files_that_differ_from_the_tree"]
    for rel in sorted(set(fr) | set(fn)):
        cells = []
        for m in (fr.get(rel), fn.get(rel)):
            cells += (
                [
                    f"{m['lines_removed']}, {m['lines_added']}",
                    f"{m['bytes_before']} to {m['bytes_after']}",
                ]
                if m
                else ["same", "same"]
            )
        L.append(f"| `{rel}` | " + " | ".join(cells) + " |")
    L += [
        "",
        "`README.md` is absent from that table when the block D243 generates in it comes out "
        f"as it is; it differs in the copy: {_yn(q['the_readme_block_differs'])}.",
        "",
        "## 4. What D243's record says once written again",
        "",
        f"- Leaves that differ: {len(q['leaves_that_differ'])}; other than hashes: "
        f"{_names(q['leaves_that_differ_other_than_hashes'])}.",
        "- It then says the card names `union_bound` in the item: "
        f"{_yn(q['the_record_then_says_the_card_names_union_bound'])}; all three floor rows: "
        f"{_yn(q['and_every_floor_row'])}.",
        "- Two sentences are typed in `scripts/statistical_claim_audit.py` and are not made "
        "from the record. With the block in the card each would be false, and each is still "
        "printed after the script is run again:",
        "",
        *(
            f'  - `{rel}`: "{q["typed_sentences"][rel]}" (still printed: {_yn(v)})'
            for rel, v in q["typed_sentences_still_printed"].items()
        ),
        "",
        "  Adopting the block therefore needs an edit of that script, not only a run of it. "
        'The same script\'s note on the card ("names none of" the later records) reads the '
        "note `two_list_exact` has now, which the prototype leaves as it is.",
        "",
        "## 5. A later edit of the card, on each route",
        "",
        "Each edit was made alone to the copy's card after the route was taken, the two "
        "checks run, and the card put back.",
        "",
        "| edit | route | D234's quick check | D243's check |",
        "|---|---|---|---|",
    ]
    for label, x in (("R", r), ("N", n)):
        for name, v in x["later_edits_of_the_card"].items():
            a, b = (
                "passes" if v[k] else "fails"
                for k in ("D234's quick check passes", "D243's check passes")
            )
            L.append(f"| {name} | {label} | {a} | {b} |")
    L += [
        "",
        "On route N an edit outside the cells D234 copies no longer reaches D234's record, and "
        "an edit of a copied cell is still refused. D243's record pins the card whole on both "
        "routes; it is made again in seconds.",
        "",
        f"Route N's edit of `{D234_SCRIPT}`, in the copy: "
        f"{n['lines_of_d234s_script']['lines_removed']} lines removed and "
        f"{n['lines_of_d234s_script']['lines_added']} added.",
        "",
        "## 6. Who holds whose hash",
        "",
        "Every tracked file was read for the sha256 of another tracked file (this script's "
        "own record left out). A file that holds a hash is written again when the hash moves, "
        "and then its own hash moves. Followed from the card, round by round, until nothing "
        "new is reached:",
        "",
    ]
    for label, rounds in (
        ("As the tree is", h["from_the_card"]),
        ("With D234's record not holding the card's hash", h["from_the_card_without_d234s_pin"]),
    ):
        L.append(f"- {label}:")
        L += [f"  - round {i}: {_names(xs)}" for i, xs in enumerate(rounds, 1)] or ["  - none"]
    L += [
        "",
        "The first list is what a change of the card costs on route R every time, and on "
        "route N once, when the record's leaf is replaced. The second is what a later change "
        "of the card costs on route N. `docs/DATASET-CAVEATS.md` ships in the dataset, so a "
        "list that holds it means a dataset whose bytes differ, with the dry-run record, the "
        "upload-readiness record and the release manifest made again after it. Those three "
        "were not made again in the copy: each builds the dataset or is a holder's.",
        "",
        "## What this does not show",
        "",
        "- That the block's wording, keys or places are the ones to adopt. They are the "
        "prototype's. The figures are D233's record's, and whatever is wrong there is wrong "
        "here.",
        "- That D234's record made again by its script is the record with one leaf written "
        "again. The script's whole run is tens of minutes and was not started; its whole "
        "check has never been run as one command (D237, D247). Section 1 gives the reading of "
        "the source that says the card reaches one leaf.",
        "- That D245's record made again is the record with one leaf written again; its quick "
        "check passes on it in the copy and its whole run was not started.",
        "- Anything of the dataset, the paper, the release manifest or a holder: none was "
        "built. Section 6 says which of their records hold a hash that would move.",
        "- A third route: leaving the card's bytes as they are and keeping the rows on "
        "`docs/STATISTICAL-CLAIM-AUDIT.md`, where they are now. It moves nothing and leaves "
        "the card's block without a floor row.",
        "",
        "## For the owner",
        "",
        "Whether the card carries the rows; if so, by which route; and whether the two "
        "sentences of section 4 are then rewritten. Until then the card is as D243 left it.",
        "",
    ]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n", 1)[0], formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="make again and compare; write nothing")
    ap.add_argument("--page", action="store_true", help="write the page from the record")
    ap.add_argument("--scratch", type=Path, help="where the copies go (default: a temporary one)")
    ap.add_argument("--keep", action="store_true", help="leave the copies there")
    a = ap.parse_args()
    if a.page:
        PAGE.write_text(page(json.loads(OUT.read_text())))
        print(f"wrote {PAGE.relative_to(ROOT)} from {OUT.relative_to(ROOT)}")
        return 0
    if a.scratch:
        a.scratch.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="card-floor-block-", dir=a.scratch)).resolve()
    if ROOT in scratch.parents and ROOT / ".git" not in (scratch, *scratch.parents):
        shutil.rmtree(scratch)
        ap.error("--scratch must not be inside the working tree")
    try:
        d = build(scratch, lambda s: print(s, file=sys.stderr, flush=True))
    finally:
        if not a.keep:
            shutil.rmtree(scratch, ignore_errors=True)
    text = json.dumps(d, separators=(",", ":")) + "\n"
    if a.check:
        if not OUT.is_file() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale", file=sys.stderr)
            return 1
        if not PAGE.is_file() or PAGE.read_text() != page(d):
            print(f"{PAGE.relative_to(ROOT)} is stale", file=sys.stderr)
            return 1
        print("card floor block consequences: the record and the page are what the copy gives")
        return 0
    OUT.write_text(text)
    PAGE.write_text(page(d))
    print(f"wrote {OUT.relative_to(ROOT)} and {PAGE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
