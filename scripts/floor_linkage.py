#!/usr/bin/env python3
"""Every summary keyed by linkage, or stored as a headline, read against the floor (D235).

The floor census (`scripts/floor_report.py`) knows a method by the name of its key. Study
4's headline blocks and three transfer batteries key a summary by how the records were
matched (`callid`, `signature`, `oracle`, `exact ...`) or store it under `headline`, so the
census listed them and read none against the floor (D224, "Not closed by this"), and a
block that holds one such summary alone was not listed at all. This script finds every one
of them, in every artifact the census reads, and gives each exactly one of two things:

- **a floor of its own draw.** A rule names where the three floor rows of the same
  replicates are and what holds the two together: the summary is a copy of a stored cell
  whose floor is stored or was drawn again (study 4), or the floor was drawn again on the
  battery's replicates and matched on fields of the draw (the transfer batteries). The
  summary is then read as every method is (`lacuna.floor.compare_to_floor`), and a loss
  is printed as a loss.
- **no floor, said in words.** An entry of `tests/floor_linkage_no_floor.json` with a
  reason, what would close it and a decision entry. It is printed in the page under its
  own heading and counted; it is never counted as covered by the floor.

A summary with neither stops the script and fails `tests/test_floor_linkage.py`; so does a
rule whose check does not hold, an entry of the list that matches no summary, and an entry
for a summary that a rule does resolve. Nothing is fitted or drawn here, no stored artifact
is rewritten, and every reading is post hoc.

Usage:
  uv run python scripts/floor_linkage.py            # write the ledger and the page
  uv run python scripts/floor_linkage.py --check    # write nothing; fail if either is stale
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import floor_report as report  # noqa: E402

from lacuna import floor  # noqa: E402

ART = ROOT / "artifacts"
OUT_JSON = ART / "floor" / "linkage-ledger.json"
OUT_MD = ROOT / "docs" / "FLOOR-LINKAGE.md"
NO_FLOOR = ROOT / "tests" / "floor_linkage_no_floor.json"
DECISION = "D235"
NOMINAL = 0.95
# The census's own pattern for a key that names a linkage, and the one other name under
# which a summary is stored without an estimator's: `headline`.
LINKAGE = next(rx for rx, kind, _why in report.NOT_READ if kind == "linkage")
HEADLINE = "headline"
ESTIMATOR = "ll_bic"  # every block below is of this method; each rule checks or cites it
HEADLINE_CELL = "fin_mid"  # study 4's headline configuration (scripts/study4_analysis.py CELL)
COPY_FIELDS = ("coverage", "unbounded_rate", "mean_width", "bias", "detects_gap")
MECH_FIELDS = ("reps", "hidden", "mean_union", "mean_w1w2_overlap")


class Unresolved(Exception):
    """A summary keyed by linkage has no floor of its own draw and no entry that says so."""


def _numeric(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_summary(v: object) -> bool:
    return isinstance(v, dict) and _numeric(v.get("coverage"))


def walk(obj: object, path: str = "") -> Iterator[tuple[str, str, dict]]:
    """(path of the parent, key, summary) for every summary stored under a key that names
    a linkage or under `headline`, however many summaries its parent holds."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if is_summary(v) and (LINKAGE.match(k) or k == HEADLINE):
                yield path, k, v
            yield from walk(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")


def artifacts(art: Path) -> list[Path]:
    """The files the floor census reads (`floor_report.artifacts`), under `art`."""
    return [
        p
        for p in sorted(art.rglob("*.json"))
        if p.relative_to(art).parts[0] not in report.SKIP_DIRS and "/host/" not in p.as_posix()
    ]


def found(art: Path) -> list[tuple[str, str, str, dict, dict]]:
    out = []
    for p in artifacts(art):
        try:
            doc = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        rel = p.relative_to(art).as_posix()
        out += [(rel, path, key, s, doc) for path, key, s in walk(doc)]
    return out


def ident(rel: str, path: str, key: str) -> str:
    return f"{rel}#{path}/{key}"


# --- where the floor of a summary's own draw is ---------------------------------------


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _rows(art: Path, rows_rel: str, source_rel: str) -> dict:
    """The `rows` of a floor file, read only if it names `source_rel` as its source and
    that file still has the hash the rows were matched against."""
    p = art / rows_rel
    if not p.exists():
        raise Unresolved(f"artifacts/{rows_rel} does not exist")
    doc = json.loads(p.read_text())
    if doc.get("source") != f"artifacts/{source_rel}" or doc.get("post_hoc") is not True:
        raise Unresolved(f"artifacts/{rows_rel} is not a post hoc draw on {source_rel}")
    if doc.get("source_sha256") != _sha(art / source_rel):
        raise Unresolved(f"artifacts/{source_rel} changed since artifacts/{rows_rel} was drawn")
    return doc["rows"]


def _dig(obj: dict, keys: tuple[str, ...], where: str) -> dict:
    for k in keys:
        if not isinstance(obj, dict) or k not in obj:
            raise Unresolved(f"{where}: no `{k}` on the way to {'/'.join(keys)}")
        obj = obj[k]
    return obj


def _floor_rows(cell: dict, where: str) -> dict:
    gone = [n for n in floor.FLOOR if not is_summary(cell.get(n))]
    if gone or not isinstance(cell.get("draw"), dict):
        raise Unresolved(f"{where}: floor rows missing: {', '.join(gone) or 'draw'}")
    return {n: cell[n] for n in floor.FLOOR}


def _copy_of_cell(
    art: Path, summary: dict, source_rel: str, cell_keys: tuple[str, ...], rows_keys: tuple
) -> dict:
    """A headline summary that is a copy of a stored cell's `ll_bic`: held to it field by
    field, and read with that cell's full summary against the floor drawn on that cell."""
    src = json.loads((art / source_rel).read_text())
    cell = _dig(src, cell_keys, source_rel)
    method = _dig(cell, ("estimators", ESTIMATOR), source_rel)
    held = {f: summary[f] for f in COPY_FIELDS if f in summary and f in method}
    diff = {f: [v, method[f]] for f, v in held.items() if method[f] != v}
    if diff or "coverage" not in held:
        raise Unresolved(f"not a copy of {source_rel} {'/'.join(cell_keys)}: {diff}")
    rows_rel = f"floor/rows/{Path(source_rel).name}"
    drawn = _dig(_rows(art, rows_rel, source_rel), rows_keys, rows_rel)
    draw = drawn.get("draw", {})
    if draw.get("reps") != method["reps"] or draw.get("mean_hidden") != cell["mean_hidden"]:
        raise Unresolved(f"{rows_rel} {'/'.join(rows_keys)} is not the draw of the stored cell")
    return {
        "how": "copy of a stored cell whose floor was drawn again on its replicates",
        "method": method,
        "method_from": f"artifacts/{source_rel} {'/'.join((*cell_keys, 'estimators', ESTIMATOR))}",
        "floor": _floor_rows(drawn, rows_rel),
        "floor_from": f"artifacts/{rows_rel} {'/'.join(rows_keys)}",
        "held": {
            "copied_fields_equal": sorted(held),
            "reps": draw["reps"],
            "mean_hidden": draw["mean_hidden"],
        },
    }


def study4_headline(art, rel, m, key, summary, doc) -> dict:
    arm = "callid" if key == HEADLINE else key  # the adversary's headline is one cell (CELL)
    cell = f"{HEADLINE_CELL}/{arm}"
    return _copy_of_cell(art, summary, rel, ("cells", cell), ("cells", cell))


def study4_control(art, rel, m, key, summary, doc) -> dict:
    keys = (m["control"], "worlds", HEADLINE_CELL, key)
    return _copy_of_cell(art, summary, rel, keys, keys)


def study4_reference(art, rel, m, key, summary, doc) -> dict:
    ref = doc["reference"]
    source = ref["artifact"].removeprefix("artifacts/")
    if ref["artifact_sha256"] != _sha(art / source):
        raise Unresolved(f"{ref['artifact']} changed since {rel} copied its cell")
    cell = f"{HEADLINE_CELL}/{key}"
    return _copy_of_cell(art, summary, source, ("cells", cell), ("cells", cell))


def _drawn(art, rel, rows_rel, keys, summary, fields) -> dict:
    """A summary whose floor was drawn again on the battery's replicates: held to the draw
    on `fields`, which are properties of the draw and of the matching, not of the method."""
    drawn = _dig(_rows(art, rows_rel, rel), keys, rows_rel)
    draw = drawn.get("draw", {})
    diff = {f: [summary.get(f), draw.get(f)] for f in fields if summary.get(f) != draw.get(f)}
    if diff:
        raise Unresolved(f"{rows_rel} {'/'.join(keys)} is not this summary's draw: {diff}")
    return {
        "how": "floor drawn again on the battery's replicates",
        "method": summary,
        "method_from": f"artifacts/{rel} {'/'.join(keys)}",
        "floor": _floor_rows(drawn, rows_rel),
        "floor_from": f"artifacts/{rows_rel} {'/'.join(keys)}",
        "held": {f: draw[f] for f in fields},
    }


def transfer_variants(rows_dir: str) -> Callable:
    def rule(art, rel, m, key, summary, doc) -> dict:
        keys = ("runs", m["run"], "variants", key)
        return _drawn(art, rel, f"floor/{rows_dir}/{Path(rel).name}", keys, summary, MECH_FIELDS)

    return rule


def transfer_density(art, rel, m, key, summary, doc) -> dict:
    keys = ("cells", m["cell"], key)
    return _drawn(art, rel, f"floor/linkage/{Path(rel).name}", keys, summary, ("reps", "hidden"))


# (artifact pattern, pattern of the parent's path, pattern of the key, rule). The first
# that matches is the summary's; a summary no rule matches is unresolved.
RULES: tuple[tuple[str, str, str, Callable], ...] = (
    ("robustness/study4-*.json", r"", r"headline", study4_headline),
    ("robustness/study4-*.json", r"/headline", r"callid|signature|oracle", study4_headline),
    (
        "robustness/study4-*.json",
        r"/(?P<control>parsed_scripts_control|text_parsed_control)/headline",
        r"callid|signature|oracle",
        study4_control,
    ),
    ("robustness/study4-*.json", r"/reference", r"callid|signature|oracle", study4_reference),
    (
        "robustness/transfer-mechanism.json",
        r"/runs/(?P<run>[^/]+)/variants",
        r".+",
        transfer_variants("summary"),
    ),
    (
        "robustness/transfer-falsegap.json",
        r"/runs/(?P<run>[^/]+)/variants",
        r".+",
        transfer_variants("linkage"),
    ),
    (
        "robustness/transfer-density.json",
        r"/cells/(?P<cell>[^/]+)",
        r"signature|oracle",
        transfer_density,
    ),
)


def resolve(art: Path, rel: str, path: str, key: str, summary: dict, doc: dict) -> dict:
    for pattern, path_rx, key_rx, rule in RULES:
        m = re.fullmatch(path_rx, path)
        if fnmatch.fnmatch(rel, pattern) and m and re.fullmatch(key_rx, key):
            return rule(art, rel, m, key, summary, doc)
    raise Unresolved("no rule names a floor for a summary at this place")


# --- the ledger -----------------------------------------------------------------------


def no_floor_entries(path: Path = NO_FLOOR) -> dict[str, dict]:
    entries = json.loads(path.read_text())["no_floor"]
    for name, e in entries.items():
        for field in ("why", "closes", "decision"):
            if not isinstance(e.get(field), str) or not e[field].strip():
                sys.exit(f"{path.name}: `{name}` has no `{field}`")
        if not re.fullmatch(r"D\d+", e["decision"]):
            sys.exit(f"{path.name}: `{name}` names no decision entry")
    return entries


def read(res: dict) -> dict:
    """One resolved summary read against its floor, as the census reads a method."""
    c = floor.compare_to_floor({ESTIMATOR: res["method"], **res["floor"]}, NOMINAL)
    m = c["methods"][ESTIMATOR]
    ub = c["floor"]["union_bound"]
    return {
        "summary": {k: v for k, v in m.items() if k in floor.KEEP},
        "floor": c["floor"],
        "coverage_minus_union_count": m["coverage_minus_union_count"],
        "coverage_minus_union_bound": round(m["coverage"] - ub["coverage"], 4),
        "vs_union_bound": m["vs_union_bound"],
        "vs_union_count_rmse": m["vs_union_count_rmse"],
    }


def build(art: Path = ART, no_floor_path: Path = NO_FLOOR) -> dict:
    exempt = no_floor_entries(no_floor_path)
    rows, without, problems, seen = [], [], [], set()
    for rel, path, key, summary, doc in found(art):
        name = ident(rel, path, key)
        seen.add(name)
        base = {"artifact": f"artifacts/{rel}", "path": path, "key": key}
        try:
            res = resolve(art, rel, path, key, summary, doc)
        except Unresolved as e:
            if name in exempt:
                without.append({**base, "coverage": summary["coverage"], **exempt[name]})
            else:
                problems.append(f"{name}: {e}")
            continue
        if name in exempt:
            problems.append(f"{name}: listed as without a floor, and a rule gives it one")
        rows.append(
            {
                **base,
                "estimator": ESTIMATOR,
                "how": res["how"],
                "method_from": res["method_from"],
                "floor_from": res["floor_from"],
                "held": res["held"],
                **read(res),
            }
        )
    problems += [
        f"{n}: listed as without a floor, and no such summary" for n in exempt if n not in seen
    ]
    if problems:
        raise Unresolved("\n".join(problems))
    by_artifact: dict[str, dict[str, int]] = {}
    total: dict[str, int] = {}
    for r in rows:
        t = by_artifact.setdefault(r["artifact"], {})
        t[r["vs_union_bound"]] = t.get(r["vs_union_bound"], 0) + 1
        total[r["vs_union_bound"]] = total.get(r["vs_union_bound"], 0) + 1
    return {
        "_": "Every summary stored under a key that names a linkage, or under `headline`, in "
        "the artifacts the floor census reads, with the floor of its own draw beside it or a "
        "reason in words for having none (scripts/floor_linkage.py). Post hoc; no number here "
        "is a new estimate, and no verdict of a study is changed.",
        "decision": DECISION,
        "post_hoc": True,
        "nominal": NOMINAL,
        "floor": list(floor.FLOOR),
        "semantics": {
            "floor": "the three floor rows of the same replicates, held to the summary by the "
            "fields under `held`; read with lacuna.floor.compare_to_floor",
            "no_floor": "an entry of tests/floor_linkage_no_floor.json with a reason, what "
            "would close it and a decision entry; listed, counted, and never read as covered",
            "neither": "the script stops and tests/test_floor_linkage.py fails",
        },
        "counts": {
            "summaries": len(rows) + len(without),
            "with_a_floor_of_their_own_draw": len(rows),
            "without_a_floor_said_in_words": len(without),
        },
        "vs_union_bound_tally": total,
        "vs_union_bound_by_artifact": by_artifact,
        "summaries": rows,
        "no_floor": without,
    }


# --- render ---------------------------------------------------------------------------


def _f(x, nd=3) -> str:
    if x is None:
        return "—"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def markdown(r: dict) -> str:
    L: list[str] = []
    w = L.append
    c = r["counts"]
    w("# The floor beside the summaries keyed by linkage")
    w("")
    w(
        "Generated by `scripts/floor_linkage.py` from `artifacts/floor/linkage-ledger.json`; "
        "not hand-typed, and `tests/test_floor_linkage.py` fails if either file is stale. "
        f"Every reading here is post hoc (`docs/DECISIONS.md` {r['decision']}). No number in "
        "it is a new estimate of N, and no verdict of a study is changed by it."
    )
    w("")
    w(
        "Study 4's headline blocks and three transfer batteries store the coverage of "
        f"`{ESTIMATOR}` under a key that names how the records were matched, or under "
        "`headline`, and no floor row. `docs/FLOOR-REPORT.md` section 4 lists such keys as "
        "not read. Here each one is given the floor of its own draw, or a reason in words for "
        "having none. A summary with neither stops the script."
    )
    w("")
    w(f"- summaries found: {c['summaries']}")
    w(f"- with the floor of their own draw: {c['with_a_floor_of_their_own_draw']}")
    w(f"- without a floor, said in words: {c['without_a_floor_said_in_words']}")
    w("")
    w(
        f"A verdict is the floor report's, at nominal {r['nominal']}: `{floor.BEATS}`, "
        f"`{floor.NO_MORE}`, `{floor.NOT_WORSE}`, `{floor.LOSES}` "
        "(`lacuna.floor.against_union_bound`). `union_bound` is `[n, inf)`: it gives no upper "
        "end and is the row a method has to beat. Study 4's registered criterion is a "
        "different figure, stored as `floor` in its headline record, and is not read here."
    )
    w("")
    w("## 1. Verdicts against `union_bound`, by artifact")
    w("")
    order = (floor.BEATS, floor.NO_MORE, floor.NOT_WORSE, floor.LOSES)
    w("| artifact | " + " | ".join(order) + " |")
    w("|---|" + "---|" * len(order))
    for a, t in r["vs_union_bound_by_artifact"].items():
        w(f"| `{a}` | " + " | ".join(str(t.get(k, 0)) for k in order) + " |")
    w("| all | " + " | ".join(str(r["vs_union_bound_tally"].get(k, 0)) for k in order) + " |")
    w("")
    w("## 2. Every summary, with its floor")
    w("")
    w(
        "`hidden` is the mean of N minus the union over the replicates. Where it is zero the "
        "union is the truth, `union_count` covers, and a method that covers less has lost to "
        "a count. `vs count` is on the root mean square error, where both store one."
    )
    current = None
    for s in r["summaries"]:
        if s["artifact"] != current:
            current = s["artifact"]
            w("")
            w(f"### `{current}`")
            w("")
            w(
                "| place | key | coverage | bias | mean width | `trust_trace` | `union_count` "
                "| `union_bound` | hidden | vs `union_bound` | vs count |"
            )
            w("|---|---|---|---|---|---|---|---|---|---|---|")
        fl, m = s["floor"], s["summary"]
        hidden = s["held"].get("hidden", s["held"].get("mean_hidden"))
        w(
            f"| `{s['path'] or '/'}` | `{s['key']}` | {_f(float(m['coverage']))} "
            f"| {_f(m.get('bias'), 2)} | {_f(m.get('mean_width'), 2)} "
            f"| {_f(float(fl['trust_trace']['coverage']))} "
            f"| {_f(float(fl['union_count']['coverage']))} "
            f"| {_f(float(fl['union_bound']['coverage']))} | {_f(hidden, 2)} "
            f"| {s['vs_union_bound']} | {s['vs_union_count_rmse'] or '—'} |"
        )
    lost = [s for s in r["summaries"] if s["vs_union_bound"] == floor.LOSES]
    w("")
    w(f"## 3. The summaries that lose to `union_bound` ({len(lost)})")
    w("")
    w(
        "Under nominal and covering less often than `[n, inf)` does on the same replicates. "
        "Listed apart so that none is lost in the tables above."
    )
    w("")
    for s in lost:
        w(
            f"- `{s['artifact']}` `{s['path'] or '/'}` `{s['key']}`: coverage "
            f"{_f(float(s['summary']['coverage']))}, `union_bound` "
            f"{_f(float(s['floor']['union_bound']['coverage']))}, `union_count` "
            f"{_f(float(s['floor']['union_count']['coverage']))}"
        )
    w("")
    w("## 4. Where each floor comes from")
    w("")
    w("| artifact | place | key | how | summary read from | floor read from | held equal |")
    w("|---|---|---|---|---|---|---|")
    for s in r["summaries"]:
        held = ", ".join(
            f"`{k}`" for k in (s["held"].get("copied_fields_equal") or sorted(s["held"]))
        )
        if "copied_fields_equal" in s["held"]:
            held += "; the draw's `reps` and `mean_hidden`"
        w(
            f"| `{s['artifact']}` | `{s['path'] or '/'}` | `{s['key']}` | {s['how']} "
            f"| `{s['method_from']}` | `{s['floor_from']}` | {held} |"
        )
    w("")
    w(f"## 5. Summaries without a floor ({len(r['no_floor'])})")
    w("")
    w(
        "Each is an entry of `tests/floor_linkage_no_floor.json`. It is not read against the "
        "floor and is in no count of sections 1 to 3."
    )
    w("")
    if r["no_floor"]:
        w("| artifact | place | key | coverage | why | what would close it | decision |")
        w("|---|---|---|---|---|---|---|")
        for s in r["no_floor"]:
            w(
                f"| `{s['artifact']}` | `{s['path'] or '/'}` | `{s['key']}` "
                f"| {_f(float(s['coverage']))} | {s['why']} | {s['closes']} | {s['decision']} |"
            )
    else:
        w("None.")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale")
    args = ap.parse_args(argv)
    try:
        ledger = build()
    except Unresolved as e:
        sys.exit(f"summaries keyed by linkage with no floor and no reason (rule 5):\n{e}")
    js = json.dumps(ledger, indent=1) + "\n"
    md = markdown(ledger)
    if args.check:
        stale = [
            str(p.relative_to(ROOT))
            for p, new in ((OUT_JSON, js), (OUT_MD, md))
            if not p.exists() or p.read_text() != new
        ]
        if stale:
            sys.exit(
                f"linkage floor ledger is stale: {', '.join(stale)}; run scripts/floor_linkage.py"
            )
        print("linkage floor ledger: current")
        return
    OUT_JSON.write_text(js)
    OUT_MD.write_text(md)
    c = ledger["counts"]
    print(
        f"wrote {OUT_JSON.relative_to(ROOT)} and {OUT_MD.relative_to(ROOT)}: "
        f"{c['with_a_floor_of_their_own_draw']} with a floor, "
        f"{c['without_a_floor_said_in_words']} without"
    )


if __name__ == "__main__":
    main()
