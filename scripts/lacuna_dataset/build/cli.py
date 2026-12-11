"""Build the Hugging Face dataset of lacuna's capture histories into dataset/.

  uv run --group dataset python scripts/build_dataset.py
  uv run --group dataset python scripts/build_dataset.py --with-transcripts   # not for release

Reads artifacts/episodes/<run>/{episodes.jsonl,summary.json,receipt.json}, the
derived results, the agent's prompt and tools, the pre-registrations, and for
study 5 the registered plan and the analysis of its rig runs
(artifacts/study5/), and writes dataset/ (gitignored). Uploads nothing: that is
scripts/publish_dataset.py, after scripts/validate_dataset.py.

Every run on disk needs an entry in RUNS. An unknown run fails the build
before anything is written, and the previous build survives. Every result on
the card is read from a file in the build (AGENTS.md rule 2).

A result or a doc ships byte for byte or not at all. What the privacy gate
refuses as it stands is listed with its reason in NOT_SHIPPED or
NOT_SHIPPED_DOCS and stays in the code repository; nothing is redacted to fit.

Transcripts are withheld by default: they hold provider reasoning text that
Apache-2.0 cannot license, and no estimate depends on them. A
--with-transcripts build exists for a later release; the validator and the
publisher both refuse it.
"""

from __future__ import annotations

import argparse

from lacuna_dataset.build.build import build
from lacuna_dataset.build.constants import OUT, ROOT, STUDY5_CONFIG


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--with-transcripts",
        action="store_true",
        help="include transcripts (provider reasoning text); not for release",
    )
    args = ap.parse_args()
    summary = build(with_transcripts=args.with_transcripts)
    for run, n in summary["episodes"].items():
        print(f"  {run:12} {n:4d} episodes")
    if summary["excluded"]:
        print(f"  excluded (accounted, not shipped as runs): {summary['excluded']}")
    if summary["declared_not_on_disk"]:
        print(f"  declared in RUNS, not on disk: {summary['declared_not_on_disk']}")
    print(f"  {STUDY5_CONFIG:12} {summary['s5_runs']:4d} rows (study 5, one per planned run)")
    print(f"  results: {len(summary['results'])} files")
    print(f"wrote {OUT.relative_to(ROOT)}/{' (with transcripts)' if args.with_transcripts else ''}")


if __name__ == "__main__":
    main()
