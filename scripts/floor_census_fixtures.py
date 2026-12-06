#!/usr/bin/env python3
"""The records under tests/fixtures/repro/ that hold a coverage, and where their floor is (D269).

The floor census (`scripts/floor_report.py`, D125) reads `artifacts/` and nothing else. Since
D121 records of reruns and of post hoc worlds are kept under `tests/fixtures/repro/`, and some
of them hold coverages: summaries of the kind the census reads, rows with a figure under
another name, and copies of cells of an artifact. D243 and D257 said the census does not look
there and left it. This script settles it one way and holds the tree to it:

**The folder stays out of the census, and every coverage in it is listed here.** The reasons
are in `tests/floor_census_fixtures_rules.json` under `why_not_in_the_census`, and each file
has its own. What is computed here is what the reasons rest on and what would show them
false:

- every figure in the folder (a dict with a number under `coverage` or `cover`, or a row a
  rule names), and for each whether it is a floor row, a figure with the three floor rows
  beside it, or a figure with none beside it;
- for a figure with none beside it, a rule with a reason, and where the rule names an
  artifact, that the artifact's block holds the three floor rows, that the census counts
  every block of that artifact as carrying the floor, and, where the rule says the figure
  is a copy of a cell, that it is one;
- what the census would say if it did read the folder, by the census's own functions, so
  the cost of the other choice is a count and not a guess.

It stops (and `tests/test_floor_census_fixtures.py` fails) on: a file with a figure and no
rule; a rule for a file with none; a figure with no floor beside it and no reason; a reason
that matches no figure, or a figure that has its floor; a rule's artifact that does not hold
what the rule says; a number under a key that says "cover" that no rule knows; a count that
a second walk of the same files, or a count of the files' text, does not give; and the
census reading a file of the folder (the figures would then be counted here and there).

No figure of a coverage is copied into the record: it holds counts, paths and reasons.
Nothing is fitted or drawn, no other file is rewritten, and every reading is post hoc.

Usage:
  uv run python scripts/floor_census_fixtures.py            # write the record and the page
  uv run python scripts/floor_census_fixtures.py --check    # write nothing; fail if stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
import floor_report as report  # noqa: E402

from lacuna import floor  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "repro"
OUT_JSON = FIXTURES / "floor_census_fixtures.json"
OUT_MD = ROOT / "docs" / "FLOOR-CENSUS-FIXTURES.md"
RULES = ROOT / "tests" / "floor_census_fixtures_rules.json"
DECISION = "D269"
# A dict with a number under one of these is a figure. `coverage` is the census's own
# test of a summary; `cover` is the name D232's exact grid stores the same thing under.
FIGURE_KEYS = ("coverage", "cover")
FLOOR_ROW = "floor row"
BESIDE = "method with the floor beside it"
WITHOUT = "figure with no floor beside it"


class Mismatch(SystemExit):
    """A control did not hold. The message says which."""


def stop(msg: str) -> None:
    raise Mismatch(f"floor census of the fixtures: {msg}")


def numeric(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.as_posix()


# --- paths and patterns -------------------------------------------------------------------


def dicts(obj: object, path: str = "", parent: object = None) -> Iterator[tuple[str, dict, object]]:
    """Every dict of a document with its path and what holds it. A path is the keys joined
    by `/`; an item of a list is its index."""
    if isinstance(obj, dict):
        yield path, obj, parent
        for k, v in obj.items():
            yield from dicts(v, f"{path}/{k}", obj)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from dicts(v, f"{path}/{i}", obj)


def pattern(at: str) -> re.Pattern:
    """`*` is one part of a path (it does not cross a `/`); everything else is itself."""
    return re.compile(
        "^" + "/".join("([^/]*)" if s == "*" else re.escape(s) for s in at.split("/")) + "$"
    )


def at_path(doc: object, path: str) -> object:
    for part in [p for p in path.split("/") if p]:
        if isinstance(doc, list):
            doc = doc[int(part)]
        elif isinstance(doc, dict) and part in doc:
            doc = doc[part]
        else:
            return None
    return doc


# --- the figures of one file --------------------------------------------------------------


def floor_names(block: dict, ws: str | None, key: str) -> list[str]:
    """The floor names a block holds for one witness set, each as a figure under `key`."""
    have = []
    for n in floor.FLOOR:
        row = block.get(f"{n}@{ws}") if ws else None
        row = row if row is not None else block.get(n)
        if isinstance(row, dict) and numeric(row.get(key)):
            have.append(n)
    return have


def figures(doc: object, rows: list[dict]) -> list[dict]:
    """Every figure of a document: its path, its shape, and one of FLOOR_ROW, BESIDE, WITHOUT."""
    out = []
    row_rules = [(pattern(r["at"]), r) for r in rows]
    for path, d, parent in dicts(doc):
        for key in FIGURE_KEYS:
            if not numeric(d.get(key)):
                continue
            name = path.rsplit("/", 1)[-1]
            base, _, ws = name.partition("@")
            block = parent if isinstance(parent, dict) else {}
            if base in (*floor.FLOOR, floor.AUDITOR):
                state = FLOOR_ROW
            elif len(floor_names(block, ws or None, key)) == len(floor.FLOOR):
                state = BESIDE
            else:
                state = WITHOUT
            out.append({"path": path, "shape": f"a dict with `{key}`", "state": state})
        for rx, r in row_rules:
            if not rx.match(path):
                continue
            for k in r["figures"]:
                if not numeric(d.get(k)):
                    stop(f"{path}: the rule's figure `{k}` is not a number there")
            inner = d.get("floor") if isinstance(d.get("floor"), dict) else d
            beside = all(numeric(inner.get(n)) for n in floor.FLOOR)
            for k in r["figures"]:
                out.append(
                    {
                        "path": f"{path}/{k}",
                        "shape": "a row with " + " and ".join(f"`{x}`" for x in r["figures"]),
                        "state": BESIDE if beside else WITHOUT,
                    }
                )
    return out


def recount(doc: object) -> dict:
    """The same three counts by a second walk that shares no line with `figures`: a stack
    and not a recursion, the floor names typed here, the block found by keeping each
    dict's holder beside it. Rows named by a rule are not its business."""
    names = ("trust_trace", "union_count", "union_bound")
    counts = {FLOOR_ROW: 0, BESIDE: 0, WITHOUT: 0}
    stack: list[tuple[str, object, object]] = [("", doc, None)]
    while stack:
        key, node, holder = stack.pop()
        if isinstance(node, list):
            stack.extend(("", v, node) for v in node)
            continue
        if not isinstance(node, dict):
            continue
        stack.extend((k, v, node) for k, v in node.items())
        for fig in ("coverage", "cover"):
            v = node.get(fig)
            if type(v) not in (int, float):
                continue
            base = key.split("@")[0]
            suffix = key[len(base) :]
            if base in names or base == "auditor_count":
                counts[FLOOR_ROW] += 1
                continue
            sibs = holder if isinstance(holder, dict) else {}
            got = 0
            for n in names:
                s = sibs.get(n + suffix, sibs.get(n))
                got += isinstance(s, dict) and type(s.get(fig)) in (int, float)
            counts[BESIDE if got == 3 else WITHOUT] += 1
    return counts


TEXT_FIGURE = re.compile(r'"(?:coverage|cover)":\s*-?[0-9]')


def cover_words(doc: object, known: dict[str, str]) -> list[str]:
    """Numbers with a fraction under a key that says "cover", outside every figure, that no
    rule knows: `path` of each. A whole number is a count and a true/false is one
    interval's verdict; neither can be a coverage."""
    out = []
    for path, d, _parent in dicts(doc):
        if any(numeric(d.get(k)) for k in FIGURE_KEYS):
            continue  # the keys of a figure are its own fields (coverage_mcse)
        for k, v in d.items():
            if "cover" in k.lower() and isinstance(v, float) and k not in known:
                out.append(f"{path}/{k}")
    return out


# --- where a figure's floor is, when it is not beside it ----------------------------------


def floor_in(rule: dict, captures: tuple[str, ...], doc: object, path: str, census: dict) -> str:
    """Hold a rule's `floor_in` for one figure; return the block it names."""
    fi = rule["floor_in"]
    figure = at_path(doc, path)
    art = fi["artifact"]
    block_path = fi["block"]
    for i, c in enumerate(captures, 1):
        block_path = block_path.replace(f"{{{i}}}", c)
    where = f"artifacts/{art}#{block_path}"
    artifact = json.loads((report.ART / art).read_text())
    block = at_path(artifact, block_path)
    if not isinstance(block, dict):
        stop(f"{where}: no such block")
    have = floor_names(block, fi.get("set"), "coverage")
    if len(have) != len(floor.FLOOR):
        stop(f"{where}: holds {have or 'no floor row'}, not the three")
    row = census.get(art)
    if not row or row["with_floor"] != row["blocks"]:
        stop(f"artifacts/{art}: the census does not count every block of it as carrying the floor")
    for field, path in fi.get("same_draw", {}).items():
        if at_path(doc, path) is None or at_path(doc, path) != artifact.get(field):
            stop(f"{where}: the record's `{path}` is not the artifact's `{field}`")
    if "copy_of" in fi and block.get(fi["copy_of"]) != figure:
        stop(f"{where}: `{fi['copy_of']}` is not the figure the rule calls a copy of it")
    return where


# --- the census's own reading, had it read the folder -------------------------------------


def as_the_census_would(docs: dict[str, object]) -> dict:
    files = {}
    order = (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)
    for name, doc in docs.items():
        blocks = report._blocks(doc)
        unknown: dict[str, int] = {}
        for _path, block in floor.floor_cells(doc):
            for key, v in block.items():
                if report._has_coverage(v) and not report.ESTIMATOR.match(key):
                    if not any(rx.match(key) for rx, _kind, _why in report.NOT_READ):
                        unknown[key] = unknown.get(key, 0) + 1
        if not blocks and not unknown:
            continue
        nominal = doc.get("nominal", 0.95) if isinstance(doc, dict) else 0.95
        full = part = none = 0
        tally = dict.fromkeys(order, 0)
        for _path, rows in blocks:
            for sub in floor.split_sets(rows).values():
                gone = floor.missing_floor(sub)
                if not gone:
                    full += 1
                    for m in floor.compare_to_floor(sub, nominal)["methods"].values():
                        tally[m["vs_union_bound"]] += 1
                elif len(gone) < len(floor.FLOOR):
                    part += 1
                else:
                    none += 1
        files[name] = {
            "blocks": full + part + none,
            "with_floor": full,
            "with_part_of_floor": part,
            "without_floor": none,
            "methods_by_the_census_names_against_union_bound": tally,
            "summaries_under_a_key_of_no_kind": sum(unknown.values()),
            "keys_of_no_kind": sorted(unknown),
        }
    keys = sorted({k for f in files.values() for k in f["keys_of_no_kind"]})
    return {
        "note": "By scripts/floor_report.py's own functions (`_blocks`, ESTIMATOR, NOT_READ) and "
        "lacuna.floor's, at the nominal level the file names or the census's default. Not a "
        "reading this entry adopts: it is what the other choice would put in the report.",
        "files_it_would_add": len([f for f in files.values() if f["blocks"]]),
        "blocks_it_would_add": sum(f["blocks"] for f in files.values()),
        "of_them_with_all_three_floor_rows": sum(f["with_floor"] for f in files.values()),
        "methods_by_the_census_names_against_union_bound": {
            k: sum(f["methods_by_the_census_names_against_union_bound"][k] for f in files.values())
            for k in order
        },
        "keys_of_no_kind": keys,
        "summaries_under_a_key_of_no_kind": sum(
            f["summaries_under_a_key_of_no_kind"] for f in files.values()
        ),
        "tests_test_floor_would_fail_on_them": bool(keys),
        "files": files,
    }


# --- the record ---------------------------------------------------------------------------


def build(folder: Path = FIXTURES, rules_path: Path = RULES) -> dict:
    rules = json.loads(rules_path.read_text())
    census = json.loads(report.OUT_JSON.read_text())["census"]
    inside = [rel(p) for p in report.artifacts() if p.resolve().is_relative_to(folder.resolve())]
    if inside:
        stop(f"the census reads {inside[0]}: its figures would be counted here and there")

    docs: dict[str, object] = {}
    texts: dict[str, str] = {}
    for p in sorted(folder.glob("*.json")):
        if p.name == OUT_JSON.name:
            continue  # this script's own record, which holds no figure (a test holds that)
        texts[p.name] = p.read_text()
        docs[p.name] = json.loads(texts[p.name])

    known_words = rules["numbers_that_say_cover_and_are_not_a_coverage"]
    files, seen_rules = {}, set()
    for name, doc in docs.items():
        rule = rules["files"].get(name, {})
        figs = figures(doc, rule.get("rows", []))
        loose = cover_words(doc, known_words)
        if loose:
            stop(f"{name}#{loose[0]}: a number under a key that says cover, and no rule knows it")
        if not figs:
            continue
        if name not in rules["files"]:
            stop(f"{name} holds a figure ({figs[0]['path']}) and has no rule in {rel(rules_path)}")
        seen_rules.add(name)

        keyed = [f for f in figs if f["shape"].startswith("a dict")]
        second = recount(doc)
        first = {s: sum(f["state"] == s for f in keyed) for s in (FLOOR_ROW, BESIDE, WITHOUT)}
        if first != second:
            stop(f"{name}: a second walk counts {second}, the first {first}")
        in_text = len(TEXT_FIGURE.findall(texts[name]))
        if in_text != len(keyed):
            stop(f"{name}: the text holds {in_text} figures, the walk {len(keyed)}")

        reasons = [(pattern(r["at"]), r) for r in rule.get("no_floor_beside", [])]
        used = [0] * len(reasons)
        blocks_named: list[set[str]] = [set() for _ in reasons]
        for f in figs:
            hit = next(
                (
                    (i, rx.match(f["path"]))
                    for i, (rx, _r) in enumerate(reasons)
                    if rx.match(f["path"])
                ),
                None,
            )
            if f["state"] != WITHOUT:
                if hit:
                    stop(
                        f"{name}#{f['path']}: has its floor, and a rule gives a reason it has none"
                    )
                continue
            if not hit:
                stop(f"{name}#{f['path']}: no floor beside it and no reason in {rel(rules_path)}")
            i, m = hit
            used[i] += 1
            if reasons[i][1].get("floor_in"):
                blocks_named[i].add(floor_in(reasons[i][1], m.groups(), doc, f["path"], census))
        for (_rx, r), n in zip(reasons, used, strict=True):
            if not n:
                stop(f"{name}: the reason at `{r['at']}` matches no figure")
        by_shape: dict[str, int] = {}
        for f in figs:
            by_shape[f["shape"]] = by_shape.get(f["shape"], 0) + 1
        files[name] = {
            "kind": rule["kind"],
            "why_not_in_the_census": rule["why_not_in_the_census"],
            "decision": rule["decision"],
            "figures": len(figs),
            "by_shape": by_shape,
            "floor_rows": sum(f["state"] == FLOOR_ROW for f in figs),
            "methods_with_the_floor_beside": sum(f["state"] == BESIDE for f in figs),
            "figures_with_no_floor_beside": sum(f["state"] == WITHOUT for f in figs),
            "no_floor_beside": [
                {
                    "at": r["at"],
                    "figures": n,
                    "what": r["what"],
                    "why": r["why"],
                    "floor_in": (
                        {
                            "artifact": f"artifacts/{r['floor_in']['artifact']}",
                            "blocks": sorted(b.split("#", 1)[1] for b in named),
                            "held": "each block holds the three floor rows, the census "
                            "counts every block of the artifact as carrying the floor, and "
                            "the record's seed and count of replicates are the artifact's"
                            + (
                                f"; the figure is `{r['floor_in']['copy_of']}` of its block, "
                                "field for field"
                                if "copy_of" in r["floor_in"]
                                else ""
                            ),
                        }
                        if r.get("floor_in")
                        else None
                    ),
                }
                for (_rx, r), n, named in zip(reasons, used, blocks_named, strict=True)
            ],
        }
    unused = sorted(set(rules["files"]) - seen_rules)
    if unused:
        stop(f"{rel(rules_path)} has a rule for {unused[0]}, which holds no figure")
    kinds = rules["kinds"]
    for name, f in files.items():
        if f["kind"] not in kinds:
            stop(f"{name}: kind `{f['kind']}` is not one of {rel(rules_path)}'s")

    def total(key: str) -> int:
        return sum(f[key] for f in files.values())

    elsewhere = sum(
        r["figures"] for f in files.values() for r in f["no_floor_beside"] if r["floor_in"]
    )
    return {
        "note": f"Written by scripts/floor_census_fixtures.py ({DECISION}). Post hoc. Which "
        "records of tests/fixtures/repro hold a coverage, whether the floor rows are beside "
        "it, and where they are when they are not. Counts, paths and reasons; no figure of a "
        "coverage is copied here. Adopts nothing and changes no estimator, artifact or table.",
        "decision": DECISION,
        "folder": rel(folder),
        "rules": rel(rules_path),
        "choice": rules["choice"],
        "why_not_in_the_census": rules["why_not_in_the_census"],
        "what_is_a_figure": "a dict with a number under "
        + " or ".join(f"`{k}`" for k in FIGURE_KEYS)
        + ", or a field a rule names in a row; a coverage printed as text, or stored under a "
        "name no rule names, is not seen",
        "kinds": kinds,
        "totals": {
            "files_with_a_figure": len(files),
            "figures": total("figures"),
            "floor_rows": total("floor_rows"),
            "methods_with_the_floor_beside": total("methods_with_the_floor_beside"),
            "figures_with_no_floor_beside": total("figures_with_no_floor_beside"),
            "of_them_with_the_floor_in_an_artifact_the_census_reads": elsewhere,
            "of_them_not_a_coverage_of_an_interval": total("figures_with_no_floor_beside")
            - elsewhere,
            "files_by_kind": {k: sum(f["kind"] == k for f in files.values()) for k in kinds},
        },
        "files": files,
        "numbers_that_say_cover_and_are_not_a_coverage": known_words,
        "if_the_census_read_the_folder": as_the_census_would(docs),
        "controls": [
            "every file of the folder with a figure has a rule, and every rule a file with one",
            "every figure with no floor beside it has a reason, every reason a figure, and no "
            "reason is given for a figure that has its floor",
            "where a reason names an artifact: its block holds the three floor rows, the census "
            "counts every block of the artifact as carrying the floor, the record's seed and "
            "count of replicates are the artifact's, and a figure called a copy of a cell "
            "equals it field for field",
            "a second walk of each file gives the same count of floor rows, of methods with "
            "the floor beside them and of figures without",
            'the count of figures of each file is the count of `"coverage": <number>` and '
            '`"cover": <number>` in its text',
            "no number with a fraction sits under a key that says cover, outside a figure, "
            "unless a rule names the key",
            "the census reads no file of the folder",
        ],
    }


# --- the page -----------------------------------------------------------------------------


def markdown(r: dict) -> str:
    L: list[str] = []
    w = L.append
    t = r["totals"]
    w("# The floor census and the records under `tests/fixtures/repro/`")
    w("")
    w(
        f"Generated by `scripts/floor_census_fixtures.py` from `{rel(OUT_JSON)}`; not "
        "hand-typed, and `tests/test_floor_census_fixtures.py` fails if either is stale "
        f"(`docs/DECISIONS.md` {r['decision']}). Post hoc. This page prints counts, paths and "
        "reasons. It prints no coverage: each is in the record it is counted in."
    )
    w("")
    w("## The choice")
    w("")
    w(r["choice"])
    w("")
    for line in r["why_not_in_the_census"]:
        w(f"- {line}")
    w("")
    w(f"What counts as a figure here: {r['what_is_a_figure']}.")
    w("")
    w("## 1. Every record that holds a figure")
    w("")
    w(
        f"{t['files_with_a_figure']} files, {t['figures']} figures: {t['floor_rows']} are "
        f"floor rows, {t['methods_with_the_floor_beside']} have the three floor rows beside "
        f"them in the same block or row, {t['figures_with_no_floor_beside']} have none beside "
        "them (section 2)."
    )
    w("")
    w("| record | kind | figures | floor rows | floor beside | none beside |")
    w("|---|---|---|---|---|---|")
    for name, f in r["files"].items():
        w(
            f"| `{name}` | {f['kind']} | {f['figures']} | {f['floor_rows']} "
            f"| {f['methods_with_the_floor_beside']} | {f['figures_with_no_floor_beside']} |"
        )
    w("")
    w("Kinds, and how many files are of each:")
    w("")
    for k, why in r["kinds"].items():
        w(f"- **{k}** ({t['files_by_kind'][k]}): {why}")
    w("")
    w("Why each is not in the census:")
    w("")
    for name, f in r["files"].items():
        w(f"- `{name}` ({f['decision']}): {f['why_not_in_the_census']}")
    w("")
    w("## 2. Figures with no floor row beside them")
    w("")
    w(
        f"{t['figures_with_no_floor_beside']} figures. For "
        f"{t['of_them_with_the_floor_in_an_artifact_the_census_reads']} the floor is in an "
        "artifact the census reads, in the block named, and the script holds that the block "
        "has the three rows, that the census counts it and that the record is of the "
        "artifact's seed and count of replicates. The other "
        f"{t['of_them_not_a_coverage_of_an_interval']} are not the coverage of an interval, "
        "for the reason given."
    )
    w("")
    w("| record | where (`*` is one key) | figures | what it is | floor |")
    w("|---|---|---|---|---|")
    for name, f in r["files"].items():
        for row in f["no_floor_beside"]:
            fi = row["floor_in"]
            where = (
                f"`{fi['artifact']}`, {len(fi['blocks'])} "
                f"block{'s' if len(fi['blocks']) != 1 else ''}"
                if fi
                else "none: not a coverage"
            )
            w(f"| `{name}` | `{row['at']}` | {row['figures']} | {row['what']} | {where} |")
    w("")
    for name, f in r["files"].items():
        for row in f["no_floor_beside"]:
            line = f"- `{name}` `{row['at']}`: {row['why']}"
            if row["floor_in"]:
                line += f" Held: {row['floor_in']['held']}."
            w(line)
    w("")
    w("## 3. What the census would say if it read the folder")
    w("")
    c = r["if_the_census_read_the_folder"]
    tally = c["methods_by_the_census_names_against_union_bound"]
    w(c["note"])
    w("")
    w(
        f"It would add {c['files_it_would_add']} files and {c['blocks_it_would_add']} blocks, "
        f"{c['of_them_with_all_three_floor_rows']} of them with all three floor rows. The "
        "methods it knows by name would be read against `union_bound` as: "
        + ", ".join(f"{n} {k}" for k, n in tally.items())
        + f". {c['summaries_under_a_key_of_no_kind']} summaries sit under "
        f"{len(c['keys_of_no_kind'])} keys the census has no kind for ("
        + ", ".join(f"`{k}`" for k in c["keys_of_no_kind"])
        + "); `tests/test_floor.py` fails on such a key"
        + (" and would fail here." if c["tests_test_floor_would_fail_on_them"] else ".")
    )
    w("")
    w(
        "| record | blocks | with all three | with some | with none | "
        + " | ".join(tally)
        + " | summaries under a key of no kind |"
    )
    w("|---|---|---|---|---|" + "---|" * len(tally) + "---|")
    for name, f in c["files"].items():
        ft = f["methods_by_the_census_names_against_union_bound"]
        w(
            f"| `{name}` | {f['blocks']} | {f['with_floor']} | {f['with_part_of_floor']} "
            f"| {f['without_floor']} | "
            + " | ".join(str(ft[k]) for k in tally)
            + f" | {f['summaries_under_a_key_of_no_kind']} |"
        )
    w("")
    w('## 4. Numbers that say "cover" and are not a coverage')
    w("")
    for k, why in r["numbers_that_say_cover_and_are_not_a_coverage"].items():
        w(f"- `{k}`: {why}")
    w("")
    w("## 5. What the script holds")
    w("")
    for line in r["controls"]:
        w(f"- {line[0].upper()}{line[1:]}.")
    w("")
    w(
        "It stops on the first that does not hold and writes nothing. It does not hold that "
        "a figure it cannot see is absent: see what counts as a figure, above."
    )
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale")
    args = ap.parse_args(argv)
    record = build()
    js = egp.dumps_compressed(record)
    md = markdown(record)
    if args.check:
        stale = [
            rel(p)
            for p, new in ((OUT_JSON, js), (OUT_MD, md))
            if not p.exists() or p.read_text() != new
        ]
        if stale:
            sys.exit(
                f"floor census of the fixtures is stale: {', '.join(stale)}; "
                "run scripts/floor_census_fixtures.py"
            )
        t = record["totals"]
        print(
            f"floor census of the fixtures: current; {t['files_with_a_figure']} files, "
            f"{t['figures']} figures, {t['figures_with_no_floor_beside']} with no floor beside "
            "them, each with a reason"
        )
        return
    OUT_JSON.write_text(js)
    OUT_MD.write_text(md)
    print(f"wrote {rel(OUT_JSON)} and {rel(OUT_MD)}")


if __name__ == "__main__":
    main()
