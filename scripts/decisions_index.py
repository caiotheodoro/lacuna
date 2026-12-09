#!/usr/bin/env python3
"""Generate a deterministic index of docs/DECISIONS.md.

The markdown log is append-only.  This script never edits it; it parses entry
headings, derives dates from explicit headings where present and otherwise uses
``docs/decisions-dates.json``.  The cache is generated once from full git
history so generation remains deterministic in shallow clones.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "DECISIONS.md"
INDEX = ROOT / "docs" / "DECISIONS-INDEX.md"
CACHE = ROOT / "docs" / "decisions-dates.json"
OWNER_REVIEW = ROOT / "docs" / "OWNER-REVIEW.md"
ENTRY_RE = re.compile(r"^\*\*D(\d+)\.\s*(.*?)\*\*\s*", re.MULTILINE | re.DOTALL)
DATE_RE = re.compile(r"\((20\d\d-\d\d-\d\d)(?: UTC)?(?:;[^)]*)?\)")
ARTIFACT_RE = re.compile(r"\bartifacts/[\w./*{},\-]+")
CITE_RE = re.compile(r"\bD(\d+)\b")


@dataclass(frozen=True)
class Entry:
    number: int
    title: str
    line: int
    date: str
    date_source: str
    owner_pending: bool
    artifacts: tuple[str, ...]
    cited_by: tuple[int, ...]


def parse_entries(text: str) -> list[Entry]:
    matches = list(ENTRY_RE.finditer(text))
    if not matches:
        raise ValueError("no decision entries found")
    cache = load_cache(write_if_missing=False)
    entries: list[Entry] = []
    for pos, match in enumerate(matches):
        number = int(match.group(1))
        heading = " ".join(match.group(2).strip().split())
        line = text[: match.start()].count("\n") + 1
        explicit = DATE_RE.search(heading)
        if explicit:
            date, source = explicit.group(1), "heading"
        else:
            key = str(number)
            if key not in cache:
                raise ValueError(f"D{number} has no explicit date and no cache entry")
            date, source = cache[key]["date"], "cache"
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(text)
        body = text[match.end() : end]
        # Owner-review status is stated in entries since the AI-written decision
        # era. Absence of the sentence is conservatively not treated as pending.
        pending = "owner has not read" in body.lower()
        artifacts = tuple(sorted(set(ARTIFACT_RE.findall(body))))
        entries.append(Entry(number, heading, line, date, source, pending, artifacts, ()))
    # Compute citations directly from entry bodies in the source slices.
    matches = list(ENTRY_RE.finditer(text))
    bodies: dict[int, str] = {}
    for pos, match in enumerate(matches):
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(text)
        bodies[int(match.group(1))] = text[match.start() : end]
    final: list[Entry] = []
    for entry in entries:
        cited = tuple(
            other.number
            for other in entries
            if other.number > entry.number
            and str(entry.number) in CITE_RE.findall(bodies[other.number])
        )
        final.append(
            Entry(
                entry.number,
                entry.title,
                entry.line,
                entry.date,
                entry.date_source,
                entry.owner_pending,
                entry.artifacts,
                cited,
            )
        )
    return final


def git_introduced_date(number: int) -> str | None:
    """Return first commit date introducing D<number>, or None in shallow/no git."""
    needle = f"**D{number}."
    try:
        shallow = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=ROOT,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        if shallow.returncode != 0 or shallow.stdout.strip() == "true":
            return None
        proc = subprocess.run(
            ["git", "log", "--reverse", "--format=%cs", "-S", needle, "--", "docs/DECISIONS.md"],
            cwd=ROOT,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    rows = [row.strip() for row in proc.stdout.splitlines() if row.strip()]
    return rows[0] if rows else None


def load_cache(*, write_if_missing: bool) -> dict[str, dict[str, str]]:
    if CACHE.exists():
        return json.loads(CACHE.read_text())
    return {}


def regenerate_cache(text: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for match in ENTRY_RE.finditer(text):
        number = int(match.group(1))
        heading = " ".join(match.group(2).strip().split())
        explicit = DATE_RE.search(heading)
        if explicit:
            result[str(number)] = {"date": explicit.group(1), "source": "heading"}
            continue
        found = git_introduced_date(number)
        if found is None:
            # The early log lives under one explicit markdown date heading.
            # Keep that document-derived date rather than depending on history.
            if number <= 74:
                found = "2026-10-17"
            else:
                raise ValueError(f"cannot derive cache date for D{number}; git history unavailable")
        source = (
            "git-first-commit" if git_introduced_date(number) is not None else "document-heading"
        )
        result[str(number)] = {"date": found, "source": source}
    return result


def render(entries: list[Entry]) -> str:
    numbers = [entry.number for entry in entries]
    missing = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
    lines = [
        "# Decision index",
        "",
        "Generated by `scripts/decisions_index.py`; do not edit by hand.",
        "The log itself remains the source of truth. Dates marked `cache` are",
        "first-commit dates preserved in `docs/decisions-dates.json` so shallow",
        "clones generate the same bytes.",
        "",
        f"- Entries: **{len(entries)}**",
        f"- Highest decision: **D{max(numbers)}**",
        "- Numbering gaps: **"
        + (", ".join(f"D{n}" for n in missing) if missing else "none")
        + "**",
        "",
        "| Decision | Date | Source | Line | Owner reading | Artifacts | Cited later by | Heading |",  # noqa: E501
        "|---:|---|---|---:|---|---|---|---|",
    ]
    for entry in entries:
        heading = entry.title.replace("|", "\\|")
        pending = "pending" if entry.owner_pending else "not stated"
        artifact_text = "<br>".join(f"`{a}`" for a in entry.artifacts) or "—"
        lines.append(
            f"| D{entry.number} | {entry.date} | {entry.date_source} | {entry.line} | "
            f"{pending} | {artifact_text} | "
            + (", ".join(f"D{n}" for n in entry.cited_by) or "—")
            + f" | {heading} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_owner_review(entries: list[Entry]) -> str:
    pending_entries = [entry for entry in entries if entry.owner_pending]
    lines = [
        "# Pending owner review",
        "",
        "Generated by `scripts/decisions_index.py`; do not edit by hand.",
        "This is a reading list only. It is not written in the owner's voice and",
        "records no acceptance, rejection or amendment. The owner's own dated",
        "decision entry remains a human action and is pending.",
        "",
        "Entries whose text says the owner has not read relevant material: "
        f"**{len(pending_entries)}**.",
        "",
        "| Decision | Date | Line | Heading | Artifacts named |",
        "|---:|---|---:|---|---|",
    ]
    for entry in pending_entries:
        artifacts = "<br>".join(f"`{a}`" for a in entry.artifacts) or "—"
        heading = entry.title.replace("|", "\\|")
        lines.append(f"| D{entry.number} | {entry.date} | {entry.line} | {heading} | {artifacts} |")
    lines.extend(
        [
            "",
            "## Status",
            "",
            "**Pending.** No owner verdict exists in this file. The owner must read",
            "the entries and write the dated acceptance/rejection/amendment entry in",
            "`docs/DECISIONS.md` in the owner's own words.",
            "",
        ]
    )
    return "\n".join(lines)


def write_outputs(*, check: bool) -> int:
    text = LOG.read_text()
    cache = regenerate_cache(text) if not CACHE.exists() else load_cache(write_if_missing=False)
    cache_bytes = json.dumps(cache, indent=2, sort_keys=True) + "\n"
    if not check:
        CACHE.write_text(cache_bytes)
    entries = parse_entries(text)
    rendered = render(entries)
    owner_rendered = render_owner_review(entries)
    if check:
        ok = INDEX.exists() and INDEX.read_text() == rendered
        ok = ok and CACHE.exists() and CACHE.read_text() == cache_bytes
        ok = ok and OWNER_REVIEW.exists() and OWNER_REVIEW.read_text() == owner_rendered
        if not ok:
            print("decision index or date cache is stale", file=sys.stderr)
            return 1
        print(f"decision index current: {len(entries)} entries")
        return 0
    INDEX.write_text(rendered)
    OWNER_REVIEW.write_text(owner_rendered)
    print(
        f"wrote {INDEX.relative_to(ROOT)}, {CACHE.relative_to(ROOT)} "
        f"and {OWNER_REVIEW.relative_to(ROOT)}: {len(entries)} entries"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if generated files are stale")
    args = parser.parse_args(argv)
    return write_outputs(check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
