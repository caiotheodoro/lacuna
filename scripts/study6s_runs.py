#!/usr/bin/env python3
"""Study 6S: the runs. Scripted sessions no two runs share, on the study-5 rig, in four lanes.

    PYTHONPATH=src uv run python scripts/study6s_runs.py --list
    PYTHONPATH=src uv run python scripts/study6s_runs.py --pilot --out DIR --lane 0 [--limit N]
    PYTHONPATH=src uv run python scripts/study6s_runs.py --go --out DIR --lane 0
    PYTHONPATH=src uv run python scripts/study6s_runs.py --status --out DIR
    PYTHONPATH=src uv run python scripts/study6s_runs.py --register PILOT_MANIFEST

Study 6S is **not** the owner's study 6 (`docs/DESIGN-STUDY6.md`, `docs/DRAFT-PREREG-STUDY6.md`):
that study replays paid model sessions and waits on fourteen owner decisions. This one takes
the same design (sessions no two runs share, the machine recorded, a ledger under which a
stopped sequence resumes and nothing is made twice) and runs it with sessions that need no
model: `lacuna.rig.sessions.scripted_sessions`, the ones `scripts/study6_runs.py --rehearse`
and study 5's first pilot used. Its registration is `docs/PREREG-STUDY6S.md` (D146).

What a run is. `scripts/rig_run.py`, unedited, with scripted sessions of seeds
`seed0 .. seed0 + SESSIONS - 1`. Run number `k` of the whole plan has
`seed0 = SEED_BASE + SESSIONS * k`, so no seed, and so no session, is in two runs; that is
arithmetic, `plan_problems` checks it from the plan alone, and the analysis checks it again
from the session names in every run's own `sessions.json`.

Lanes. The driver refuses a second run while its compose project exists. Its project name and
kernel port are read from the environment and a flag, so the lanes run side by side as
projects `lacuna-rig-6s0` to `lacuna-rig-6s3` on four ports, with no file of the rig or the
driver changed. Run `k` belongs to lane `k % LANES`. Each lane has its own folder and its own
ledger (`scripts/study6_runs.py`'s `go`, unedited): a run with a start line and no end line
is closed as interrupted, set aside and never made again.

`--go` refuses unless `artifacts/study6s/registered.json` exists, names the commit of
`docs/PREREG-STUDY6S.md`, and the files it hashes are the ones on disk. `--pilot` makes runs
named `p6s-*` from seeds no registered run uses; a pilot run is never analysed as the study's.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import study6_runs as s6  # noqa: E402

REGISTERED = ROOT / "artifacts" / "study6s" / "registered.json"
PREREG = ROOT / "docs" / "PREREG-STUDY6S.md"
ENV = "backoffice_churn"
SESSIONS = 24
LANES = 4
SEED_BASE = 6_000_000  # registered runs; the pilot's are from PILOT_SEED_BASE
PILOT_SEED_BASE = 5_000_000
STRESS_SEED_BASE = 90_000  # clear of study 5's (69999 to 72059) and study 6's placeholders
PILOT_STRESS_SEED_BASE = 95_000
BUILT_KEYS = ("source_sha256", "driver_sha256", "lock_sha256", "configs")
# The driver's default is 6 s. Four lanes that start their originators in the same second
# on a loaded machine did not have them up in 6 s (pilot 3: four runs of eight refused
# by the driver before their start); 20 s is the remedy, tried in pilot 4.
LEAD = 20.0
KERNEL_PORT = 18180  # lane L listens on KERNEL_PORT + L

# condition -> what the driver is asked for. `driver` is a schedule of
# `lacuna.rig.stress.CONDITIONS`, a file study 5 registered and this study does not edit.
CONDITIONS: dict[str, dict] = {
    # no stress: the control
    "q0": {"runs": 18, "driver": "s0", "stagger": 100.0, "tickets": 8, "pace": 1.5},
    # study 5's s1: both relays killed together at 8 to 90 s for 15 to 45 s. Primary.
    "q1": {"runs": 150, "driver": "s1", "stagger": 100.0, "tickets": 8, "pace": 1.5},
    # each relay its own outage (the pilot's `relays`): the relays do not fail together
    "q2": {"runs": 60, "driver": "relays", "stagger": 100.0, "tickets": 8, "pace": 1.5},
    # the assumption made false on purpose: every session starts at once and both relays
    # are down over the later part of all of them (`node-down`), where the end state shows more
    "q3": {"runs": 36, "driver": "node-down", "stagger": 0.0, "tickets": 8, "pace": 2.5},
}
FILES_HASHED = (
    "scripts/study6s_runs.py",
    "scripts/study6s_lib.py",
    "scripts/study6s_analysis.py",
    "scripts/study6_runs.py",
    "scripts/rig_run.py",
    "scripts/study5_lib.py",
    "src/lacuna/rig/stress.py",
    "src/lacuna/rig/sessions.py",
    "src/lacuna/estimators/existence.py",
    "src/lacuna/estimators/loglinear.py",
    "uv.lock",
    "docs/PREREG-STUDY6S.md",
)


def plan(pilot: bool = False, counts: dict[str, int] | None = None) -> list[dict]:
    """Every run in the order of the plan: conditions interleaved in proportion."""
    prefix = "p6s" if pilot else "s6s"
    rows = []
    for condition, spec in CONDITIONS.items():
        n = spec["runs"] if counts is None else counts.get(condition, 0)
        for i in range(n):
            rows.append({"condition": condition, "index": i, "_at": (i + 0.5) / n})
    rows.sort(key=lambda r: (r["_at"], r["condition"]))
    seed_base = PILOT_SEED_BASE if pilot else SEED_BASE
    stress_base = PILOT_STRESS_SEED_BASE if pilot else STRESS_SEED_BASE
    out = []
    for k, r in enumerate(rows):
        out.append(
            {
                "run": f"{prefix}-{r['condition']}-{r['index']:03d}",
                "condition": r["condition"],
                "index": r["index"],
                "k": k,
                "lane": k % LANES,
                "seed0": seed_base + SESSIONS * k,
                "seed": stress_base + k,
                "pool": "scripted",
            }
        )
    return out


def plan_problems(runs: list[dict]) -> list[str]:
    """Why a plan shares a session or a stress seed between runs. Empty: it does not."""
    out = []
    seen: dict[int, str] = {}
    for r in runs:
        for s in range(r["seed0"], r["seed0"] + SESSIONS):
            if s in seen:
                out.append(f"session seed {s} is in {seen[s]} and {r['run']}")
            seen[s] = r["run"]
    if len({r["seed"] for r in runs}) != len(runs):
        out.append("two runs share a stress seed")
    if len({r["run"] for r in runs}) != len(runs):
        out.append("two runs share a name")
    return out


def argv(run: dict, out: Path) -> list[str]:
    spec = CONDITIONS[run["condition"]]
    return [
        sys.executable,
        str(ROOT / "scripts" / "rig_run.py"),
        "--run", run["run"],
        "--out", str(out),
        "--env", ENV,
        "--sessions", str(SESSIONS),
        "--seed0", str(run["seed0"]),
        "--tickets", str(spec["tickets"]),
        "--pace", str(spec["pace"]),
        "--timeline",
        "--stagger", str(spec["stagger"]),
        "--lead", str(LEAD),
        "--condition", spec["driver"],
        "--stress-seed", str(run["seed"]),
        "--kernel-port", str(KERNEL_PORT + run["lane"]),
    ]  # fmt: skip


def built() -> dict:
    """What a run executes, hashed as the driver hashes it into a run's manifest."""
    from lacuna.rig.manifest import config_hashes, sha256_file, tree_hash

    rig = ROOT / "rig"
    src = [f for f in (ROOT / "src").rglob("*")
           if f.is_file() and f.suffix != ".pyc"
           and not {"__pycache__", ".DS_Store"} & set(f.parts)]  # fmt: skip
    return {
        "source_sha256": tree_hash(ROOT, src),
        "driver_sha256": sha256_file(ROOT / "scripts" / "rig_run.py"),
        "lock_sha256": sha256_file(ROOT / "uv.lock"),
        "configs": config_hashes(
            rig, [rig / "compose.yaml", rig / "Dockerfile", rig / "requirements.txt",
                  *rig.glob("config/*")]
        ),
    }  # fmt: skip


def made_as_planned(run: dict, folder: Path, reg: dict | None = None) -> list[str]:
    """Why a folder is not the run of the plan, from its own manifest. With a
    registration: also why it is not a run of the registered code and images."""
    try:
        manifest = json.loads((folder / "manifest.json").read_text())
        params = manifest["params"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return ["the driver left no readable manifest"]
    if reg is not None:
        out = [
            f"{k} is not the registered one"
            for k in (*BUILT_KEYS, "images")
            if manifest.get(k) != reg["built"].get(k)
        ]
        if manifest.get("dirty"):
            out.append("src, rig or scripts differed from the commit")
        if out:
            return out
    spec = CONDITIONS[run["condition"]]
    want = {
        "env": ENV, "sessions": SESSIONS, "seed0": run["seed0"], "tickets": spec["tickets"],
        "pace": spec["pace"], "timeline": True, "stagger": spec["stagger"],
        "condition": spec["driver"], "stress_seed": run["seed"], "lead": LEAD,
    }  # fmt: skip
    return [f"{k} is {params.get(k)!r}, not {v!r}" for k, v in want.items() if params.get(k) != v]


def file_hashes() -> dict[str, str]:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FILES_HASHED}


def registration_problems(reg: dict | None) -> list[str]:
    """Why `--go` must not start. Empty: the registration is the tree's."""
    if not isinstance(reg, dict):
        return ["no readable registration"]
    out = []
    if not PREREG.exists():
        out.append(f"{PREREG.name} does not exist")
    now = file_hashes() if PREREG.exists() else {}
    for f, h in (reg.get("files_sha256") or {}).items():
        if now.get(f) != h:
            out.append(f"{f} is not the registered file")
    if set(reg.get("files_sha256") or {}) != set(FILES_HASHED):
        out.append("the registration does not hash the files this script names")
    if {k: (reg.get("built") or {}).get(k) for k in BUILT_KEYS} != built():
        out.append("src, the driver, the lock or the rig's files are not the registered ones")
    if reg.get("plan") != plan():
        out.append("the plan is not the registered one")
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()  # fmt: skip
    frozen = reg.get("prereg_commit")
    if (
        not frozen
        or subprocess.run(
            ["git", "-C", str(ROOT), "merge-base", "--is-ancestor", str(frozen), head]
        ).returncode
    ):
        out.append("the commit that froze the text is not an ancestor of HEAD")
    dirty = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--", "src", "rig", "scripts"],
        capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    if dirty:
        out.append("src, rig or scripts differ from the commit")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--list", action="store_true")
    what.add_argument("--pilot", action="store_true", help="p6s-* runs from pilot seeds")
    what.add_argument("--go", action="store_true", help="the registered runs of one lane")
    what.add_argument("--status", action="store_true")
    what.add_argument(
        "--register",
        metavar="MANIFEST",
        help="write the registration; images are read from this pilot manifest",
    )
    p.add_argument("--out", type=Path)
    p.add_argument("--lane", type=int, choices=range(LANES))
    p.add_argument("--limit", type=int)
    p.add_argument("--runs", help="pilot only: CONDITION=COUNT,...")
    p.add_argument("--of-pilot", action="store_true", help="--status or --list of the pilot")
    a = p.parse_args()

    counts = None
    if a.runs:
        if not (a.pilot or a.of_pilot):
            sys.exit("--runs is for --pilot: the registered counts are not changed")
        counts = {k: int(v) for k, v in (part.split("=") for part in a.runs.split(","))}
    runs = plan(pilot=a.pilot or a.of_pilot, counts=counts)
    wrong = plan_problems(runs)
    if wrong:
        sys.exit("the plan is wrong: " + "; ".join(wrong[:5]))
    if a.list:
        for r in runs:
            print(json.dumps(r))
        return
    if a.register:
        if REGISTERED.exists():
            sys.exit(f"{REGISTERED} exists: a registration is written once")
        tree = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"],
                              capture_output=True, text=True).stdout.strip()  # fmt: skip
        if tree:
            sys.exit("the tree is not clean: the registration names a commit")
        pilot = json.loads(Path(a.register).read_text())
        made = {**built(), "images": pilot["images"]}
        if any(pilot.get(k) != made[k] for k in BUILT_KEYS):
            sys.exit("the pilot manifest is not of this tree's source, driver, lock and rig")
        reg = {
            "study": "6S",
            "prereg_commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                            capture_output=True, text=True).stdout.strip(),
            "files_sha256": file_hashes(),
            "built": made,
            "conditions": CONDITIONS,
            "params": {"env": ENV, "sessions": SESSIONS, "lanes": LANES,
                       "kernel_port": KERNEL_PORT},
            "plan": runs,
        }  # fmt: skip
        REGISTERED.parent.mkdir(parents=True, exist_ok=True)
        REGISTERED.write_text(json.dumps(reg, indent=1, sort_keys=True) + "\n")
        print(f"wrote {REGISTERED}")
        return
    if a.out is None:
        sys.exit("--out is required")
    if a.status:
        print(json.dumps({f"lane{lane}": s6.status([r for r in runs if r["lane"] == lane],
                                                   a.out / f"lane{lane}")
                          for lane in range(LANES)}))  # fmt: skip
        return
    if a.of_pilot:
        sys.exit("--of-pilot is for --status and --list")
    if a.lane is None:
        sys.exit("--lane is required")
    extra: dict = {"pilot": True} if a.pilot else {}
    reg = None
    if a.go:
        try:
            reg = json.loads(REGISTERED.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            reg = None
        not_one = registration_problems(reg)
        if not_one:
            sys.exit("not started: " + "; ".join(not_one))
        extra = {"registered_sha256": hashlib.sha256(REGISTERED.read_bytes()).hexdigest()}
    out = a.out / f"lane{a.lane}"
    env = {**os.environ, "COMPOSE_PROJECT_NAME": f"lacuna-rig-6s{a.lane}"}

    def accept(run: dict, folder: Path) -> list[str]:
        return made_as_planned(run, folder, reg if a.go else None)

    def make(run: dict) -> int:
        proc = subprocess.Popen(argv(run, out), stdout=subprocess.DEVNULL, env=env)
        try:
            return proc.wait()
        except KeyboardInterrupt:
            proc.wait()
            raise

    try:
        sys.exit(
            s6.go(
                [r for r in runs if r["lane"] == a.lane],
                out,
                make,
                accept,
                limit=a.limit,
                unknown_power_ok=True,
                extra=extra,
            )  # fmt: skip
        )
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
