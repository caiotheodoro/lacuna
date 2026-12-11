"""Result, document and card-metadata checks, verbatim from the flat validate_dataset.py."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from lacuna_dataset.check.constants import (
    ARTIFACTS,
    BANNER,
    BANNER_TERMS,
    BYPASS_PILOT_PHASE,
    CARD_FRONT_BUDGET,
    CARD_WORD_BUDGET,
    DEFAULT_CONFIG,
    DETAILS,
    DIAGNOSTIC_RUNS,
    DOCS,
    EXPECTED_PHASES,
    GITATTRIBUTES,
    HOLDS_HEADER,
    LOCAL_ONLY_DIRS,
    MAX_HOLDS_ROWS,
    NOT_SHIPPED,
    PREREG_TAGS,
    PREREGISTRATIONS,
    REQUIRED_SECTIONS,
    REQUIRED_TAGS,
    ROOT,
    SHIPPED_DOCS,
    SHIPPED_RESULTS,
    STUDY5_CONFIG,
    STUDY5_FILE,
    STUDY5_MODELS,
    STUDY5_PHASE,
    STUDY5_PLAN,
    Check,
    episode_configs,
    shipped_envs,
)
from lacuna_dataset.check.util import _git, _jsonl, _sha, last_commit, tracked_local_only


def check_results(dataset_dir: Path, artifacts: Path) -> Check:
    # Every file at any depth outside the run directories, so a new directory
    # of results cannot go unplaced. Local logs and the raw rig runs are gitignored:
    # not in the repository, so not results.
    sources = {
        rel: p
        for p in sorted(artifacts.rglob("*"))
        if p.is_file()
        and (rel := p.relative_to(artifacts).as_posix()).split("/")[0] != "episodes"
        and p.suffix != ".log"
        and not any(rel.startswith(d + "/") for d in LOCAL_ONLY_DIRS)
    }
    built = {
        str(p.relative_to(dataset_dir / "results")): p
        for p in (dataset_dir / "results").rglob("*")
        if p.is_file()
    }
    problems = []
    if set(built) != SHIPPED_RESULTS:
        problems.append(
            f"shipped {sorted(set(built) ^ SHIPPED_RESULTS)} differ from the pinned list"
        )
    problems += [f"{n} has no artifact" for n in built if n not in sources]
    problems += [
        f"{n} differs from its artifact"
        for n in built
        if n in sources and _sha(built[n]) != _sha(sources[n])
    ]
    skipped = tracked_local_only()
    if skipped:
        problems.append(f"tracked files are skipped as local only: {skipped[:3]}")
    unplaced = set(sources) - SHIPPED_RESULTS - NOT_SHIPPED
    if unplaced:
        problems.append(f"artifacts placed nowhere: {sorted(unplaced)}")
    groups: dict[str, list[str]] = {}
    for name, p in sources.items():
        groups.setdefault(_sha(p), []).append(name)
    for names in groups.values():
        if sum(n in built for n in names) > 1:
            problems.append(f"identical artifacts {names} ship more than once")
    return (
        "results",
        not problems,
        "; ".join(problems[:4])
        or f"{len(built)} shipped byte for byte; {len(sources) - len(built)} placed, not shipped",
    )


def check_docs_and_environment(dataset_dir: Path, artifacts: Path = ARTIFACTS) -> Check:
    from lacuna.envs.registry import ENVS as REGISTRY

    problems = []
    for name in SHIPPED_DOCS:
        p = dataset_dir / "docs" / name
        if not p.exists() or p.read_bytes() != (DOCS / name).read_bytes():
            problems.append(f"docs/{name} missing or differs from the repo")
            continue
        # And the committed text at HEAD, so an uncommitted or appended edit,
        # made in the repo and the build alike, still fails.
        try:
            committed = subprocess.run(
                ["git", "show", f"HEAD:docs/{name}"], cwd=ROOT, capture_output=True, check=True
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            committed = b""
        if hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(committed).digest():
            problems.append(f"docs/{name} is not the text committed at HEAD")
    # Each pre-registration: the shipped text is the pinned text, and git says
    # it was last touched at the pinned freeze commit.
    for doc, (commit, sha) in PREREGISTRATIONS.items():
        p = dataset_dir / "docs" / doc
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            problems.append(f"docs/{doc} is not the pinned text (sha256 {sha[:12]}...)")
        # Full hashes against the pinned prefix: an abbreviation depends on core.abbrev.
        last = last_commit(f"docs/{doc}")
        if not last.startswith(commit):
            problems.append(
                f"{doc} was last touched at {last[:7] or 'unknown'}, not its freeze {commit}"
            )
        tag = PREREG_TAGS.get(doc)
        if tag:
            tagged = _git("rev-parse", f"{tag}^{{commit}}").strip()
            if not tagged.startswith(commit):
                problems.append(
                    f"tag {tag} is at {tagged[:7] or 'nothing'}, not {doc}'s freeze {commit}"
                )
    for env in shipped_envs(artifacts):
        folder = dataset_dir / "environment" / env
        prompt, tools = folder / "system_prompt.txt", folder / "tools.json"
        if not prompt.exists() or prompt.read_text() != REGISTRY[env].agent_system + "\n":
            problems.append(f"environment/{env}/system_prompt.txt is not that env's prompt")
        if not tools.exists() or json.loads(tools.read_text()) != REGISTRY[env].tools:
            problems.append(f"environment/{env}/tools.json is not that env's tools")
    gitattr = dataset_dir / ".gitattributes"
    if not gitattr.exists() or gitattr.read_text() != GITATTRIBUTES:
        problems.append(".gitattributes differs from the pinned content")
    return (
        "docs and environment",
        not problems,
        "; ".join(problems)
        or "docs match; every pre-registration at its pinned text and freeze; "
        f"prompts and tools match the code for {', '.join(shipped_envs(artifacts))}",
    )


# ---------------------------------------------------------------------------
# card
# ---------------------------------------------------------------------------


def split_card(text: str) -> tuple[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("card has no YAML front matter")
    head, _, body = text[4:].partition("\n---\n")
    return head, body


def size_category(n: int) -> str:
    return "n<1K" if n < 1000 else "1K<n<10K" if n < 10_000 else "10K<n<100K"


CARD_KEYS = ["license", "pretty_name", "language", "tags", "size_categories", "configs"]
CONFIG_HEADER = "| config | env | agent model | episodes | pre-registered or post hoc |"


def config_status(phase: str) -> str:
    """The config table's last column, from the run's pinned phase (written here, not imported)."""
    if phase == BYPASS_PILOT_PHASE:
        return "pre-registered pilot, no verdict"
    if phase.startswith("confirmatory"):
        return "pre-registered"
    if phase == "scripted harness check":
        return "harness check, no LLM"
    return "post hoc"


def table_rows(body: str, start: str, stop: str) -> list[str]:
    """The `|` lines between two markers, the header and separator included."""
    a = body.find(start)
    b = body.find(stop, a + 1)
    if a < 0 or b < 0:
        return []
    return [x.strip() for x in body[a:b].splitlines() if x.startswith("|")]


def front_door_problems(body: str, dataset_dir: Path, configs: list[str]) -> list[str]:
    """D66: summary, What holds, banner, config table, loading snippet, then one <details>."""
    problems = []
    at = {k: body.find(k) for k in ("## What holds", BANNER, "## Configs", "## Load it", DETAILS)}
    order = list(at.values())
    if min(order) < 0 or order != sorted(order):
        problems.append(f"the front door is missing a part or out of order: {at}")
        return problems
    first_verdicts = body.find("| hypothesis | verdict | detail |")
    if 0 <= first_verdicts < at[BANNER]:
        problems.append("a verdict table comes before the caveat banner")
    holds = table_rows(body, "## What holds", BANNER)
    if not holds or holds[0] != HOLDS_HEADER:
        problems.append("the What holds table has the wrong header")
    elif not 1 <= len(holds) - 2 <= MAX_HOLDS_ROWS:
        n = len(holds) - 2
        problems.append(f"the What holds table has {n} rows, not 1 to {MAX_HOLDS_ROWS}")
    elif any(len(r.strip("|").split("|")) != 3 for r in holds):
        problems.append("a What holds row does not have three cells")
    banner = " ".join(body[at[BANNER] :].split("\n\n", 1)[0].replace(">", " ").split())
    gone = [t for t in BANNER_TERMS if t not in banner]
    if gone:
        problems.append(f"the banner lost {gone}")
    runs = {r["run"]: r for r in _jsonl(dataset_dir / "runs.jsonl")}
    want = [CONFIG_HEADER, "|---|---|---|---|---|"]
    for c in configs:
        r = runs[c]
        default = " (default)" if c == DEFAULT_CONFIG else ""
        want.append(
            f"| `{c}`{default} | {r['env']} | {r['model'] or 'scripted'} | {r['episodes']} | "
            f"{config_status(r['phase'])} |"
        )
    want.append(f"| `runs` | n/a | n/a | {len(runs)} rows | one row per run |")
    plan = json.loads((dataset_dir / "results" / STUDY5_PLAN).read_text())
    want.append(
        f"| `{STUDY5_CONFIG}` | {plan['params']['env']} (rig) | {', '.join(STUDY5_MODELS)} "
        f"(recorded, replayed) | {len(_jsonl(dataset_dir / STUDY5_FILE))} rows | "
        f"{config_status(STUDY5_PHASE)} |"
    )
    if table_rows(body, "## Configs", "## Load it") != want:
        problems.append("the config table differs from runs.jsonl")
    words, front = len(body.split()), len(body[: at[DETAILS]].split())
    if words > CARD_WORD_BUDGET:
        problems.append(f"the card body is {words} words, over the {CARD_WORD_BUDGET} budget")
    if front > CARD_FRONT_BUDGET:
        problems.append(f"{front} words before <details>, over the {CARD_FRONT_BUDGET} budget")
    return problems


def check_card_metadata(dataset_dir: Path, artifacts: Path) -> Check:
    import yaml

    text = (dataset_dir / "README.md").read_text()
    try:
        head, body = split_card(text)
        meta = yaml.safe_load(head)
    except (ValueError, yaml.YAMLError) as exc:
        return ("card metadata", False, str(exc))
    problems = []
    configs = episode_configs(artifacts)
    want_configs = [
        {
            "config_name": c,
            "data_files": f"episodes/{c}.jsonl",
            **({"default": True} if c == DEFAULT_CONFIG else {}),
        }
        for c in configs
    ] + [
        {"config_name": "runs", "data_files": "runs.jsonl"},
        {"config_name": STUDY5_CONFIG, "data_files": STUDY5_FILE},
    ]
    n_rows = sum(len(_jsonl(dataset_dir / "episodes" / f"{c}.jsonl")) for c in configs)
    for key, want in (
        ("license", "apache-2.0"),
        ("pretty_name", "lacuna capture histories"),
        ("language", ["en"]),
        ("tags", REQUIRED_TAGS),
        ("size_categories", [size_category(n_rows)]),
        ("configs", want_configs),
    ):
        if meta.get(key) != want:
            problems.append(f"{key} differs from the pinned value")
    if list(meta) != CARD_KEYS:
        # The schema is pinned in this file and enforced on load and per row, not in the YAML.
        problems.append(f"front matter keys are {list(meta)}, not {CARD_KEYS}")
    for section in REQUIRED_SECTIONS:
        if section not in body:
            problems.append(f"missing section {section!r}")
    problems += front_door_problems(body, dataset_dir, configs)
    # The decision log is not shipped (NOT_SHIPPED_DOCS); the card's numbers are the
    # repository's.
    # at HEAD, so a heading that is not committed cannot satisfy a citation.
    decisions = _git("show", "HEAD:docs/DECISIONS.md")
    defined = set(re.findall(r"^\*\*D(\d+)\.", decisions, re.M))
    cited = set(re.findall(r"\bD(\d+)\b", body))
    if cited - defined:
        problems.append(f"cites D{sorted(cited - defined)} not in the repository's DECISIONS.md")
    return (
        "card metadata",
        not problems,
        "; ".join(problems)
        or f"{len(want_configs)} configs, hub keys only, front door in order, "
        f"{len(body.split())} words",
    )


def receipt_totals(artifacts: Path) -> dict[str, float]:
    return {
        p.parent.name: json.loads(p.read_text())["total_usd"]
        for p in sorted((artifacts / "episodes").glob("*/receipt.json"))
    }


def receipt_spend(artifacts: Path) -> dict:
    """Spend from every receipt on disk, split study / diagnostic by the pinned list."""
    per_run = receipt_totals(artifacts)
    diagnostic = sum(v for r, v in per_run.items() if r in DIAGNOSTIC_RUNS)
    total = sum(per_run.values())
    excluded = {r for r, ph in EXPECTED_PHASES.items() if ph == "excluded"}
    return {
        "total": round(total, 6),
        "study": round(total - diagnostic, 6),
        "diagnostic": round(diagnostic, 6),
        "diagnostic_runs": sorted(r for r in per_run if r in DIAGNOSTIC_RUNS),
        # Study spend from runs that are not shipped: confirm-supp, the
        # supplement's rerun (D34).
        # Zero-cost scripted runs carry a receipt but no spend.
        "study_unshipped": sorted(
            r for r in per_run if r in excluded and r not in DIAGNOSTIC_RUNS and per_run[r] > 0
        ),
    }


def check_spend(artifacts: Path) -> Check:
    """Receipt spend must agree with derived.json's split, to the cent the card prints."""
    derived = json.loads((artifacts / "derived.json").read_text())["spend"]
    per_run = receipt_totals(artifacts)
    # derived.json is the paper's figure and is only as new as its last run. It is compared
    # over the runs it lists; a receipt it does not list is named, never dropped silently.
    listed = {r: v for r, v in per_run.items() if r in derived["runs"]}
    newer = sorted(r for r in per_run if r not in derived["runs"])
    gone = sorted(r for r in derived["runs"] if r not in per_run)
    diagnostic = sum(v for r, v in listed.items() if r in DIAGNOSTIC_RUNS)
    pairs = {
        "total": (sum(listed.values()), derived["total_usd"]),
        "study": (sum(listed.values()) - diagnostic, derived["study_usd"]),
        "diagnostic": (diagnostic, derived["diagnostic_usd"]),
    }
    off = {k: v for k, v in pairs.items() if f"{v[0]:.2f}" != f"{v[1]:.2f}"}
    if off or gone:
        return ("spend agrees", False, f"receipts vs derived.json differ: {off}; gone {gone}")
    spend = receipt_spend(artifacts)
    tail = (
        f"; derived.json predates the receipts of {newer}; the card's total over all "
        f"receipts is {spend['total']:.2f}"
        if newer
        else ""
    )
    return (
        "spend agrees",
        True,
        "receipts and derived.json: "
        + ", ".join(f"{k} {v[0]:.2f}" for k, v in pairs.items())
        + tail,
    )


LOSS_SIM_HEADING = "## Simulate your own log loss"
LOSS_SIM_OUTPUT = re.compile(r"Prints, one line per drop rate[^\n]*\n\n```text\n(.*?)\n```", re.S)
COMMIT_STAMP = re.compile(r"from lacuna commit `([^`]+)`")


def _snippet(body: str, heading: str):
    section = body.split(heading, 1)
    if len(section) < 2:
        return None
    m = re.search(r"```python\n(.*?)```", section[1].split("\n## ", 1)[0], re.S)
    return m.group(1) if m else None
