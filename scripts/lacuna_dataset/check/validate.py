"""Check dataset/ before anything is published. Exits 1 on any failure.

  uv run --group dataset python scripts/validate_dataset.py

The validator does not trust the builder. What ships, under which phase, in
which config, with which schema, is pinned here, apart from
scripts/build_dataset.py, so a decision changed in one place fails until it is
made in both. Rows and runs are checked against the sources the builder read:
each run's summary.json, receipt.json and episodes.jsonl, hypotheses.json, and
the ledgers themselves for any ticket count a summary did not record.

The card is regenerated from the shipped files with the builder's `card()`
and must match README.md exactly; its snippet is run and must print the lines
the card says it prints, and agree with an independent hand-rolled draw.
`datasets` loads every config in a child process (so this process never goes
offline); the loaded schema must match the pinned one, `null` standing for a
column with nothing in it. The privacy gate scans every file. No network.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from lacuna_dataset.check.constants import (
    ARTIFACTS,
    DATASET,
    EPISODE_FEATURES,
    EXPECTED_PHASES,
    FREEZES,
    ROOT,
    RUN_FEATURES,
    S5_FEATURES,
    SCRIPTS_DIR,
    STUDY5_CONFIG,
    Check,
)
from lacuna_dataset.check.figures import check_bypass, check_figures, check_study4
from lacuna_dataset.check.privacy import check_privacy
from lacuna_dataset.check.results import (
    COMMIT_STAMP,
    LOSS_SIM_HEADING,
    LOSS_SIM_OUTPUT,
    _snippet,
    check_card_metadata,
    check_docs_and_environment,
    check_results,
    check_spend,
    receipt_spend,
    split_card,
)
from lacuna_dataset.check.runs import check_configs, check_runs, check_supplement
from lacuna_dataset.check.study5 import check_study5, check_study5_rows
from lacuna_dataset.check.types import check_files, check_release_content, check_types
from lacuna_dataset.check.util import _jsonl, head_commit


def check_card_regenerates(dataset_dir: Path, artifacts: Path) -> Check:
    """README.md must be exactly what the builder's card() makes from the shipped files."""
    # The flat script inserted its own directory here; the entry point sits there now.
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_dataset import card

    text = (dataset_dir / "README.md").read_text()
    stamp = COMMIT_STAMP.search(text)
    sim_output = LOSS_SIM_OUTPUT.search(text)
    if not stamp or not sim_output:
        return ("card regenerates", False, "no commit stamp or no expected snippet output")
    runs = _jsonl(dataset_dir / "runs.jsonl")
    rows = {p.stem: _jsonl(p) for p in sorted((dataset_dir / "episodes").glob("*.jsonl"))}
    excluded = [
        r
        for r, ph in EXPECTED_PHASES.items()
        if ph == "excluded" and (artifacts / "episodes" / r).is_dir()
    ]
    regenerated = card(
        runs,
        rows,
        dataset_dir,
        stamp.group(1),
        any(r.get("transcripts_included") for r in runs),
        excluded,
        receipt_spend(artifacts),
        sim_output.group(1),
        FREEZES,
    )
    head = head_commit()
    if stamp.group(1) != head:
        return ("card regenerates", False, f"the card says commit {stamp.group(1)}, HEAD is {head}")
    if regenerated == text:
        return (
            "card regenerates",
            True,
            f"README.md is exactly card() of the shipped files; stamp {head} is HEAD",
        )
    a, b = text.splitlines(), regenerated.splitlines()
    i = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    shipped = a[i] if i < len(a) else "<end>"
    wanted = b[i] if i < len(b) else "<end>"
    return ("card regenerates", False, f"line {i + 1}: {shipped[:70]!r} != {wanted[:70]!r}")


def _imports(code: str) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


# The hand-rolled draw of the held-out fin_mid loss (each of W1, W2 drops half its lines,
# the env diff sees financial ops only, seed 4242). It is written here, not imported, and
# shares no code with scripts/loss_sim.py; the helper's 0.5 line must agree with it.
REFERENCE_DRAW = """\
import json
import random
from collections import Counter

rng = random.Random(4242)
FINANCIAL = {"issue_refund", "cancel_order", "send_email"}
hist, n_true = Counter(), 0
for line in open("episodes/confirm.jsonl"):
    row = json.loads(line)
    seen = {e["id"]: 0 for e in row["ledger"]}
    for r in row["records"]:
        if r["oracle"] not in seen:
            continue
        if r["witness"] in (0, 1) and rng.random() < 0.5:
            continue
        if r["witness"] == 2 and r["op"] not in FINANCIAL:
            continue
        seen[r["oracle"]] |= 1 << r["witness"]
    hist.update(seen.values())
    n_true += row["n_true"]
print(f"true N {n_true}  unseen by all {hist[0]}")
"""


def check_loss_sim(dataset_dir: Path) -> Check:
    """scripts/loss_sim.py is the repo's file, stdlib only, and the card's snippet runs on it."""
    name = "loss_sim helper"
    shipped = dataset_dir / "scripts" / "loss_sim.py"
    source = SCRIPTS_DIR / "loss_sim.py"
    if not shipped.is_file():
        return (name, False, "scripts/loss_sim.py is not in the dataset")
    if shipped.read_bytes() != source.read_bytes():
        return (name, False, "the shipped scripts/loss_sim.py differs from the repo's")
    outside = _imports(shipped.read_text()) - set(sys.stdlib_module_names)
    if outside:
        return (name, False, f"scripts/loss_sim.py imports outside the stdlib: {sorted(outside)}")
    _, body = split_card((dataset_dir / "README.md").read_text())
    code = _snippet(body, LOSS_SIM_HEADING)
    expected = LOSS_SIM_OUTPUT.search(body)
    if not code or not expected:
        return (name, False, "no loss_sim snippet or no expected output on the card")
    outside = _imports(code) - set(sys.stdlib_module_names) - {"loss_sim"}
    if outside:
        return (name, False, f"the loss_sim snippet imports outside the stdlib: {sorted(outside)}")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-I", "-c", code],
            cwd=dataset_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        return (name, False, "the loss_sim snippet timed out")
    if proc.returncode != 0:
        return (name, False, proc.stderr.strip()[-200:])
    got = proc.stdout.strip()
    if got != expected.group(1):
        return (name, False, f"snippet printed {got!r}, card says {expected.group(1)!r}")
    # The independent check: a hand-rolled draw of the same loss, sharing no code with
    # loss_sim, must find the same unseen count as the helper's 0.5 line.
    ref = subprocess.run(
        [sys.executable, "-B", "-I", "-c", REFERENCE_DRAW],
        cwd=dataset_dir,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    unseen = re.search(r"unseen by all (\d+)", ref.stdout)
    line = next((x for x in got.splitlines() if x.startswith("0.5 ")), "")
    if ref.returncode != 0 or not unseen or not line or line.split()[1] != unseen[1]:
        detail = f"the hand-rolled draw {ref.stdout.strip()!r} != the 0.5 line {line!r}"
        return (name, False, detail)
    return (
        name,
        True,
        f"the repo's file, stdlib only; snippet prints the card's {len(got.splitlines())} lines "
        f"and its 0.5 line agrees with an independent draw ({unseen[1]} unseen)",
    )


def schema_matches(got, want) -> bool:
    """A loaded schema equals the pinned one; a column with nothing in it loads as `null`.

    D66 dropped `dataset_info` from the card, so `datasets` infers the schema from the
    rows. Inference cannot tell a string column that is all null (`model` of a scripted
    run) or an always-empty list from a column with no type, and calls it `null`; that is
    the one thing allowed to differ. Every other dtype, field and nesting must be the pinned
    one, and `check_types` holds every row to the pinned types separately.
    """
    if isinstance(got, dict) and got.get("dtype") == "null":
        return True
    if isinstance(got, dict) and isinstance(want, dict):
        return got.keys() == want.keys() and all(schema_matches(got[k], want[k]) for k in got)
    if isinstance(got, list) and isinstance(want, list):
        return len(got) == len(want) and all(
            schema_matches(g, w) for g, w in zip(got, want, strict=True)
        )
    return got == want


def _load_configs_here(dataset_dir: Path) -> tuple[bool, str]:
    """Child-process half of check_loads. Goes offline, which is why it is a child."""
    import yaml

    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    import datasets

    datasets.disable_progress_bars()
    datasets.logging.set_verbosity_error()
    head, _ = split_card((dataset_dir / "README.md").read_text())
    configs = yaml.safe_load(head)["configs"]
    problems, loaded = [], []
    with tempfile.TemporaryDirectory() as cache:
        for c in configs:
            name = c["config_name"]
            want = sum(len(_jsonl(p)) for p in dataset_dir.glob(c["data_files"]))
            pinned = {"runs": RUN_FEATURES, STUDY5_CONFIG: S5_FEATURES}.get(name, EPISODE_FEATURES)
            try:
                ds = datasets.load_dataset(str(dataset_dir), name, split="train", cache_dir=cache)
            except Exception as exc:  # noqa: BLE001 - any failure here is the finding
                problems.append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
                continue
            if ds.num_rows != want:
                problems.append(f"{name}: {ds.num_rows} rows, expected {want}")
            # _from_yaml_list consumes its argument, and the pinned schema
            # shares one record list between two fields, so give it an
            # unaliased copy.
            want_features = datasets.Features._from_yaml_list(json.loads(json.dumps(pinned)))
            if not schema_matches(ds.features.to_dict(), want_features.to_dict()):
                problems.append(f"{name}: loaded features differ from the pinned schema")
            loaded.append(f"{name}={ds.num_rows}")
    return not problems, "; ".join(problems) or ", ".join(loaded) + "; schema as pinned"


def check_loads(dataset_dir: Path) -> Check:
    """Load every config through `datasets`, offline, in a child process.

    Offline mode is read from the environment when huggingface_hub is
    imported, and stays on for the life of the process. Setting it here would
    make the upload that follows validation in publish_dataset.py fail.
    """
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "validate_dataset.py"),
            "--load-check",
            str(dataset_dir),
        ],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=900,
    )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("{")]
    if proc.returncode not in (0, 1) or not lines:
        err = (proc.stderr.strip().splitlines() or ["no output"])[-1]
        return ("datasets loads every config", False, f"child failed: {err}")
    result = json.loads(lines[-1])
    return ("datasets loads every config", result["ok"], result["detail"])


# ---------------------------------------------------------------------------


def validate(
    dataset_dir: Path = DATASET, artifacts: Path = ARTIFACTS, heavy: bool = True
) -> list[Check]:
    """Every check. `heavy=False` skips only the `datasets` load in a child process."""
    layout = [
        dataset_dir / n for n in ("README.md", "runs.jsonl", "episodes", "results", "scripts")
    ]
    missing = [str(p.relative_to(dataset_dir)) for p in layout if not p.exists()]
    if missing:
        return [("layout", False, f"missing {missing}; run scripts/build_dataset.py")]
    checks: list[Check] = []
    # Each check runs whatever the others did, and a check that crashes on a
    # malformed file is a failure with its reason, not a traceback that hides
    # the checks after it.
    steps = [
        ("release content", lambda: [check_release_content(dataset_dir)]),
        ("privacy gate", lambda: [check_privacy(dataset_dir)]),
        ("file allowlist", lambda: [check_files(dataset_dir, artifacts)]),
        ("strict types", lambda: [check_types(dataset_dir)]),
        ("runs", lambda: check_runs(dataset_dir, artifacts)),
        ("supplement", lambda: [check_supplement(dataset_dir, artifacts)]),
        ("config contents", lambda: [check_configs(dataset_dir, artifacts)]),
        ("results", lambda: [check_results(dataset_dir, artifacts)]),
        ("docs and environment", lambda: [check_docs_and_environment(dataset_dir, artifacts)]),
        ("spend agrees", lambda: [check_spend(artifacts)]),
        ("bypass study", lambda: [check_bypass(dataset_dir, artifacts)]),
        ("study 4", lambda: [check_study4(dataset_dir, artifacts)]),
        ("s5-runs rows", lambda: [check_study5_rows(dataset_dir, artifacts)]),
        ("study 5", lambda: [check_study5(dataset_dir, artifacts)]),
        ("card metadata", lambda: [check_card_metadata(dataset_dir, artifacts)]),
        ("card regenerates", lambda: [check_card_regenerates(dataset_dir, artifacts)]),
        ("headline figures", lambda: [check_figures(dataset_dir)]),
        ("loss_sim helper", lambda: [check_loss_sim(dataset_dir)]),
    ]
    if heavy:
        steps.append(("datasets loads every config", lambda: [check_loads(dataset_dir)]))
    for name, step in steps:
        try:
            checks += step()
        except Exception as exc:  # noqa: BLE001 - reported as the failure it is
            checks.append((name, False, f"crashed: {type(exc).__name__}: {str(exc)[:160]}"))
    return checks


def report(checks: list[Check]) -> bool:
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {name:30s}  {detail}")
    if not checks:
        print("  no checks ran, which is never a pass")
        return False
    failed = [c for c in checks if not c[1]]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed.")
    return not failed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset-dir", type=Path, default=DATASET)
    ap.add_argument("--load-check", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.load_check:
        ok, detail = _load_configs_here(args.load_check)
        print(json.dumps({"ok": ok, "detail": detail}))
        return 0 if ok else 1
    return 0 if report(validate(args.dataset_dir)) else 1


if __name__ == "__main__":
    sys.exit(main())
