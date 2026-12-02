#!/usr/bin/env python3
"""Study 6's runs as a design: sessions no two runs share, and a sequence that survives a stop.

    PYTHONPATH=src uv run python scripts/study6_runs.py --list
    PYTHONPATH=src uv run python scripts/study6_runs.py --needs
    PYTHONPATH=src uv run python scripts/study6_runs.py --check --pools DIR
    PYTHONPATH=src uv run python scripts/study6_runs.py --rehearse --out DIR [--limit N]
    PYTHONPATH=src uv run python scripts/study6_runs.py --status --out DIR
    PYTHONPATH=src uv run python scripts/study6_runs.py --go --pools DIR --out DIR

**Not a registration.** `docs/DESIGN-STUDY6.md` is a design and nothing in it is frozen
(D115, D127). The counts in `COUNTS`, the seeds and the size of a run are placeholders the
owner decides; every one of them can be given on the command line. No run of study 6
exists and this script makes none: `--go` refuses until `artifacts/study6/registered.json`
exists **and is a registration** (`registration_problems`: the frozen text it names, a
signed tag on its commit, every owner decision of `OWNER_DECISIONS` answered by the
owner, the owner's predictions, and a plan the driver can make). An empty or hand-made
file does not open it. Nothing here writes that file. The draft the owner decides on is
`docs/DRAFT-PREREG-STUDY6.md` (`scripts/study6_registration.py`).

What it adds to `scripts/study5_runs.py`, which is not edited:

- **Sessions no two runs share (design, A).** `allocate` deals each pool's sessions to the
  runs of that pool in disjoint blocks, by a seed. `allocation_problems` checks that from
  the result alone, without the code that dealt it. A pool too small to give every run its
  own sessions is a refusal, never a quiet fall back to sharing.
- **The machine's side of a run (design, B).** `host_state` reads the power source, the
  load and three clocks before and after each run. `host_problems` is the rule: a run
  that ended on battery, or across a sleep (the wall clock ran ahead of the clock that
  stops when the machine does), is set aside, with the reason in the ledger. A machine on
  battery, or whose power source cannot be read, does not start a run.
- **A ledger.** `--go` and `--rehearse` append one line to `<out>/study6-ledger.jsonl`
  before a run starts and one when it ends, each flushed to the disk. A sequence that is
  stopped (a signal, a crash, a power cut) is started again with the same command: runs
  with an end line are left alone, and a run with a start line and no end line is closed as
  `interrupted` and is **not made again**. Making it again would let a failure choose
  which runs the study has; study 5's rule that a run is never made twice is kept. A
  run the driver refused before writing anything is recorded as `refused`, stops the
  sequence, and is still to make: nothing of it was seen. A
  run's folder with no line in the ledger stops the sequence: nothing says what made it.

`r2` and `r3` have no schedule in the driver (`lacuna.rig.stress`), which is part of what
study 5 registered and is not changed here. They are in the plan so that their sessions
are counted and allocated; `--check` lists them as not runnable, and `--go` would stop at
the first one. Their schedules are the registration's to write.

`--rehearse` makes real runs of the rig (docker) on scripted sessions that need no model,
under the plan's order and the ledger, into a folder that is not the study's. Its runs are
named `reh-*`, are marked as rehearsal in the ledger, and are evidence about this script
only: no estimate is read from them.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from lacuna.envs.registry import ENVS
from lacuna.rig.manifest import REGISTERED_HASHES, sha256_file
from lacuna.rig.sessions import Session, clashes, dump, load, planned_end, scripted_sessions
from lacuna.rig.stress import misfit
from lacuna.rig.stress import plan as stress_plan

ROOT = Path(__file__).resolve().parents[1]
POOLS_DIR = ROOT / "artifacts" / "study6" / "pools"
RUNS_DIR = ROOT / "artifacts" / "rig" / "runs"
REGISTERED = ROOT / "artifacts" / "study6" / "registered.json"
# The registration's text once it is frozen. It does not exist: the draft is
# `docs/DRAFT-PREREG-STUDY6.md`, under another name so that it is never taken for it.
PREREG = ROOT / "docs" / "PREREG-STUDY6.md"
# What the owner decides before a freeze (`docs/DRAFT-PREREG-STUDY6.md`, "Owner
# decisions"). A registration answers every one; `--go` refuses one that does not.
OWNER_DECISIONS = (
    "OD1-run-size-and-spend",
    "OD2-machine",
    "OD3-conditions-and-counts",
    "OD4-r2-schedule",
    "OD5-r3-definition",
    "OD6-second-layout",
    "OD7-adversary",
    "OD8-earlier-episodes",
    "OD9-head-to-head",
    "OD10-gates-and-set-aside-rules",
    "OD11-models-and-provider",
    "OD12-predictions",
    "OD13-deposit",
    "OD14-freeze",
)
REGISTRATION_KEYS = (
    "commit", "tag", "prereg_sha256", "source_sha256", "driver_sha256", "lock_sha256",
    "configs", "images", "params", "runs", "decisions", "predictions",
)  # fmt: skip
LEDGER = "study6-ledger.jsonl"
SESSION_FILES = "_study6-sessions"

# condition -> (runs, first seed). PLACEHOLDERS: r1's 300 is the design's own example
# (`docs/DESIGN-STUDY6.md`, A); the 60s copy study 5's secondary conditions and are no
# one's decision. The seeds are clear of study 5's (69999 to 72059).
COUNTS: dict[str, tuple[int, int]] = {
    "r0": (60, 80000),
    "r1": (300, 81000),
    "r2": (60, 82000),
    "r3": (60, 83000),
}
# What the driver is asked for. None: the driver has no such schedule.
DRIVER: dict[str, str | None] = {"r0": "s0", "r1": "s1", "r2": None, "r3": None}
POOLS = ("ds", "glm", "mix")
ENV = "backoffice_churn"
SESSIONS = 24
STAGGER = 100.0
ALLOC_SEED = 6
# Seconds the wall clock may run ahead of the clock that stops with the machine before
# the run is read as made across a sleep. A placeholder for the registration to fix.
SLEEP_SLACK_S = 2.0


# The plan ---------------------------------------------------------------------------


def parse_counts(text: str | None) -> dict[str, tuple[int, int]]:
    """`r1=300,r0=60` over `COUNTS`: a condition not named keeps its count, 0 drops it."""
    counts = dict(COUNTS)
    for part in filter(None, (text or "").split(",")):
        name, _, n = part.partition("=")
        if name not in COUNTS or not n.isdigit():
            raise SystemExit(
                f"--runs: {part!r} is not CONDITION=COUNT with one of {sorted(COUNTS)}"
            )
        counts[name] = (int(n), COUNTS[name][1])
    return {k: v for k, v in counts.items() if v[0] > 0}


def runs(counts: dict[str, tuple[int, int]] | None = None, prefix: str = "s6") -> list[dict]:
    """Every run, in the order they are made: conditions interleaved in proportion, as in
    study 5, so that a drift of the machine is not a difference between conditions."""
    out = []
    for condition, (n, seed0) in (COUNTS if counts is None else counts).items():
        for i in range(n):
            out.append(
                {
                    "run": f"{prefix}-{condition}-{i:03d}",
                    "condition": condition,
                    "index": i,
                    "seed": seed0 + i,
                    "pool": POOLS[i % len(POOLS)],
                    "_at": (i + 0.5) / n,
                }
            )
    out.sort(key=lambda r: (r["_at"], r["condition"]))
    return [{k: v for k, v in r.items() if k != "_at"} for r in out]


def needs(plan_runs: list[dict], per_run: int) -> dict[str, int]:
    """Pool -> how many sessions it must hold for every run of it to have its own."""
    out = {p: 0 for p in POOLS}
    for r in plan_runs:
        out[r["pool"]] += per_run
    return out


def allocate(
    plan_runs: list[dict], pools: dict[str, list[str]], per_run: int, seed: int = ALLOC_SEED
) -> dict[str, list[str]]:
    """Run name -> the names of its sessions. No session goes to two runs.

    Each pool's names are sorted, shuffled by `seed` and dealt in blocks of `per_run` to
    that pool's runs in the plan's order, so which sessions a condition gets is chance and
    not the order they were recorded in. Raises `ValueError` if a pool is too small.
    """
    short = {
        p: (len(set(pools.get(p, []))), n)
        for p, n in needs(plan_runs, per_run).items()
        if len(set(pools.get(p, []))) < n
    }
    if short:
        raise ValueError(
            "; ".join(
                f"pool {p} has {have} sessions, the plan needs {n}"
                for p, (have, n) in short.items()
            )
        )
    out: dict[str, list[str]] = {}
    for pool in POOLS:
        names = sorted(set(pools.get(pool, [])))
        random.Random(f"study6/allocate/{pool}/{seed}").shuffle(names)
        mine = [r for r in plan_runs if r["pool"] == pool]
        for i, r in enumerate(mine):
            out[r["run"]] = sorted(names[i * per_run : (i + 1) * per_run])
    return out


def allocation_problems(
    plan_runs: list[dict], allocation: dict[str, list[str]], per_run: int
) -> list[str]:
    """What is wrong with an allocation, from the allocation alone. Empty means nothing:
    every run has `per_run` different sessions and no session is in two runs."""
    out = []
    owner: dict[tuple[str, str], str] = {}
    for r in plan_runs:
        names = allocation.get(r["run"])
        if names is None:
            out.append(f"{r['run']} has no sessions")
            continue
        if len(names) != per_run or len(set(names)) != per_run:
            out.append(f"{r['run']} has {len(set(names))} different sessions, not {per_run}")
        for name in set(names):
            first = owner.setdefault((r["pool"], name), r["run"])
            if first != r["run"]:
                out.append(f"session {name} of pool {r['pool']} is in {first} and in {r['run']}")
    extra = sorted(set(allocation) - {r["run"] for r in plan_runs})
    if extra:
        out.append(f"runs not in the plan have sessions: {', '.join(extra[:5])}")
    return out


def run_sessions(pool: list[Session], names: list[str]) -> list[Session]:
    """Every plane of the named sessions, in the pool's order."""
    keep = set(names)
    return [s for s in pool if s.session in keep]


def refusals(run: dict, sessions: list[Session], per_run: int) -> list[str]:
    """Why this run cannot be made, from its sessions and its schedule alone."""
    condition = DRIVER.get(run["condition"])
    if condition is None:
        return [f"condition {run['condition']} has no schedule in the driver"]
    out = list(clashes(sessions))
    if len({s.session for s in sessions}) != per_run:
        out.append(f"it has {len({s.session for s in sessions})} sessions, not {per_run}")
    end = planned_end(sessions, STAGGER)
    late = misfit(stress_plan(condition, run["seed"]), end)
    out += [
        f"{e.service} is killed at {e.at_s} s, the last call is due at {end:.1f} s" for e in late
    ]
    return out


def load_pools(pools_dir: Path) -> dict[str, list[Session]]:
    missing = [p for p in POOLS if not (pools_dir / p / "sessions.json").exists()]
    if missing:
        sys.exit(f"no sessions.json under {pools_dir} for: " + ", ".join(missing))
    return {p: load((pools_dir / p / "sessions.json").read_text()) for p in POOLS}


def check(
    plan_runs: list[dict], pools: dict[str, list[Session]], per_run: int
) -> dict[str, list[str]]:
    """Name -> why, for every pool that is too small and every run that cannot be made."""
    names = {p: sorted({s.session for s in pool}) for p, pool in pools.items()}
    try:
        allocation = allocate(plan_runs, names, per_run)
    except ValueError as e:
        return {"pools": str(e).split("; ")}
    bad: dict[str, list[str]] = {}
    wrong = allocation_problems(plan_runs, allocation, per_run)
    if wrong:
        bad["allocation"] = wrong
    for r in plan_runs:
        why = refusals(r, run_sessions(pools[r["pool"]], allocation[r["run"]]), per_run)
        if why:
            bad[r["run"]] = why
    return bad


# The machine ------------------------------------------------------------------------


def power_source() -> str:
    """ "ac", "battery" or "unknown". Linux reads /sys; macOS asks pmset."""
    supplies = Path("/sys/class/power_supply")
    if supplies.is_dir():
        mains = []
        for d in supplies.iterdir():
            with contextlib.suppress(OSError):
                if (d / "type").read_text().strip() in ("Mains", "USB"):
                    mains.append((d / "online").read_text().strip() == "1")
        if mains:
            return "ac" if any(mains) else "battery"
        return "unknown"
    if shutil.which("pmset"):
        text = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
        if "AC Power" in text:
            return "ac"
        if "Battery Power" in text:
            return "battery"
    return "unknown"


def host_state() -> dict:
    """The machine now: power, load and three clocks.

    `monotonic` stops while the machine sleeps (Linux and macOS); `wall` does not, so the
    two drifting apart over a run is a sleep. `boottime` (Linux) counts the sleep too.
    """
    state = {
        "wall": round(time.time(), 3),
        "monotonic": round(time.monotonic(), 3),
        "power": power_source(),
    }
    if hasattr(time, "CLOCK_BOOTTIME"):
        state["boottime"] = round(time.clock_gettime(time.CLOCK_BOOTTIME), 3)
    with contextlib.suppress(OSError, AttributeError):
        state["load1"] = round(os.getloadavg()[0], 2)
    return state


def start_problems(before: dict, unknown_power_ok: bool = False) -> list[str]:
    """Why a run must not start on this machine now."""
    if before.get("power") == "battery":
        return ["the machine is on battery"]
    if before.get("power") != "ac" and not unknown_power_ok:
        return ["the machine's power source cannot be read"]
    return []


def host_problems(before: dict, after: dict, slack_s: float = SLEEP_SLACK_S) -> list[str]:
    """Why a finished run is set aside on the machine's account. Empty: it is not."""
    out = []
    if "battery" in (before.get("power"), after.get("power")):
        out.append("on battery at its start or its end")
    awake = after["monotonic"] - before["monotonic"]
    ahead = after["wall"] - before["wall"] - awake
    if "boottime" in before and "boottime" in after:
        ahead = max(ahead, after["boottime"] - before["boottime"] - awake)
    if ahead > slack_s:
        out.append(f"the machine's clocks ran {ahead:.1f} s ahead of its awake time: a sleep")
    return out


# The ledger -------------------------------------------------------------------------


def append(ledger: Path, entry: dict) -> None:
    """One line, on the disk before this returns."""
    ledger.parent.mkdir(parents=True, exist_ok=True)
    torn = ""
    if ledger.exists():
        text = ledger.read_text()
        torn = text[text.rfind("\n") + 1 :]
    with ledger.open("r+" if torn else "a") as f:
        if torn:
            # A crash cut the last line short. It is taken off the end, so the next line
            # is not joined to it, and kept as an entry of its own, so it is not lost.
            f.truncate(len(text.encode()) - len(torn.encode()))
            f.seek(0, os.SEEK_END)
            f.write(json.dumps({"event": "torn_line", "text": torn}, sort_keys=True) + "\n")
        f.write(json.dumps(entry, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_ledger(ledger: Path) -> list[dict]:
    """Every whole line. A last line cut short by a crash is not an entry and is dropped;
    a broken line anywhere else is an error, since nothing but a crash explains it."""
    if not ledger.exists():
        return []
    lines = ledger.read_text().split("\n")
    out = []
    for i, line in enumerate(lines):
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            if i == len(lines) - 1:
                continue
            raise ValueError(f"{ledger}: line {i + 1} is not JSON") from None
    return out


def states(entries: list[dict]) -> dict[str, str]:
    """Run -> "started", or how it ended: "finished", "set_aside" or "interrupted"."""
    out: dict[str, str] = {}
    for e in entries:
        if e["event"] == "started":
            if e["run"] in out:
                raise ValueError(f"the ledger starts {e['run']} twice")
            out[e["run"]] = "started"
        elif e["event"] == "refused":
            if out.pop(e["run"], None) != "started":
                raise ValueError(f"the ledger refuses {e['run']} without one open start")
        elif e["event"] in ("finished", "interrupted"):
            if out.get(e["run"]) != "started":
                raise ValueError(f"the ledger ends {e['run']} without one open start")
            out[e["run"]] = (
                "interrupted" if e["event"] == "interrupted"
                else "set_aside" if e.get("set_aside") else "finished"
            )  # fmt: skip
    return out


def go(
    plan_runs: list[dict],
    out: Path,
    make: Callable[[dict], int],
    accept: Callable[[dict, Path], list[str]],
    host: Callable[[], dict] = host_state,
    limit: int | None = None,
    say: Callable[[str], None] = print,
    unknown_power_ok: bool = False,
    extra: dict | None = None,
) -> int:
    """Make the runs the ledger does not have. 0 only if nothing stopped the sequence.

    `make(run)` makes one run and returns the driver's exit status. `accept(run, folder)`
    says why the folder is not the run of the plan (empty: it is); a run that is not
    stops everything, as in study 5. A run that fails its integrity check is a run.
    """
    ledger = out / LEDGER
    state = states(read_ledger(ledger))
    made = 0
    for run in plan_runs:
        name, folder = run["run"], out / run["run"]
        if state.get(name) == "started":
            append(
                ledger,
                {
                    "event": "interrupted",
                    "run": name,
                    "found_at": host(),
                    "folder_exists": folder.exists(),
                    "why": "the ledger has its start and no end; it is not made again",
                },
            )
            state[name] = "interrupted"
            say(f"{name} interrupted earlier: set aside, not made again")
        if name in state:
            continue
        if folder.exists():
            say(f"stopped: {folder} exists and the ledger does not have it")
            return 1
        if limit is not None and made >= limit:
            break
        before = host()
        stop = start_problems(before, unknown_power_ok)
        if stop:
            say(f"stopped before {name}: " + "; ".join(stop))
            return 1
        append(
            ledger,
            {
                "event": "started",
                "run": name,
                "condition": run["condition"],
                "seed": run["seed"],
                "pool": run["pool"],
                "host": before,
                **(extra or {}),
            },
        )
        try:
            code = make(run)
        except KeyboardInterrupt:
            append(
                ledger,
                {
                    "event": "interrupted",
                    "run": name,
                    "found_at": host(),
                    "folder_exists": folder.exists(),
                    "why": "the sequence was stopped",
                },
            )
            raise
        after = host()
        if not folder.exists():
            # The driver writes nothing for a run it refuses, so nothing was made and
            # nothing was seen: the run is still to make once the cause is removed.
            append(ledger, {"event": "refused", "run": name, "exit": code, "host": after})
            say(f"stopped: the driver refused {name} (exit={code}) and made nothing")
            return 1
        aside = host_problems(before, after)
        differs = accept(run, folder)
        append(ledger, {"event": "finished", "run": name, "exit": code, "host": after,
                        "set_aside": aside, "not_the_planned_run": differs})  # fmt: skip
        made += 1
        say(f"{name} exit={code}" + (f" set aside: {'; '.join(aside)}" if aside else ""))
        if differs:
            say(f"stopped: {name} is not the run of the plan: " + "; ".join(differs))
            return 1
    return 0


def status(plan_runs: list[dict], out: Path) -> dict:
    state = states(read_ledger(out / LEDGER))
    counts: dict[str, int] = {}
    for r in plan_runs:
        s = state.get(r["run"], "not_made")
        counts[s] = counts.get(s, 0) + 1
    return {"planned": len(plan_runs), **dict(sorted(counts.items()))}


# Making a run -----------------------------------------------------------------------


def argv(run: dict, sessions_file: Path, out: Path, per_run: int) -> list[str]:
    """The driver's arguments. The file holds exactly the run's sessions, so the driver's
    own draw returns it whole and the draw seed chooses nothing."""
    return [
        sys.executable,
        str(ROOT / "scripts" / "rig_run.py"),
        "--run", run["run"],
        "--out", str(out),
        "--env", ENV,
        "--sessions-file", str(sessions_file),
        "--sessions", str(per_run),
        "--draw-seed", str(run["seed"]),
        "--stagger", str(STAGGER),
        "--condition", str(DRIVER[run["condition"]]),
        "--stress-seed", str(run["seed"]),
    ]  # fmt: skip


def write_sessions(out: Path, run: dict, sessions: list[Session]) -> tuple[Path, str]:
    """The run's own sessions file and its hash. Written whole or not at all."""
    text = dump(sessions)
    path = out / SESSION_FILES / f"{run['run']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
    return path, hashlib.sha256(text.encode()).hexdigest()


def made_as_planned(folder: Path, sessions_sha256: str, condition: str | None) -> list[str]:
    """Why a folder is not the run its name says, from its manifest. Not a registration's
    check: that is `registered_problems`, which `--go` applies as well."""
    try:
        manifest = json.loads((folder / "manifest.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return ["the driver left no readable manifest"]
    out = []
    if manifest.get("sessions_sha256") != sessions_sha256:
        out.append("the sessions replayed are not the ones allocated")
    if (manifest.get("params") or {}).get("condition") != condition:
        out.append("the condition is not the plan's")
    return out


def registered_problems(manifest: dict, reg: dict) -> list[str]:
    """How a run's manifest differs from a study-6 registration: what made it (source,
    driver, lock file, configs, images, parameters, a clean tree) and the very sessions.

    Study 5's check of the same name also holds a run to one shared pool file; here a run
    has its own file, so the sessions' hash is the whole of that test.
    """
    out = []
    if manifest.get("dirty") is not False:
        out.append("the run was not made from a clean tree")
    for key in (*REGISTERED_HASHES, "configs", "images"):
        if manifest.get(key) != reg.get(key):
            out.append(f"{key} is not the registered one")
    params = manifest.get("params") or {}
    for k, v in (reg.get("params") or {}).items():
        if params.get(k) != v:
            out.append(f"parameter {k} is {params.get(k)!r}, registered {v!r}")
    planned = (reg.get("runs") or {}).get(manifest.get("run"))
    if planned is None:
        out.append(f"{manifest.get('run')!r} is not a registered run")
    elif manifest.get("sessions_sha256") != planned.get("sessions_sha256"):
        out.append("the sessions replayed are not the registered ones")
    return out


def tag_state(tag: str) -> dict:
    """What git says of a tag: the commit it names and whether it carries a signature.

    Whether the signature verifies against the owner's key is not read here; it is a
    step of the freeze (`docs/DRAFT-PREREG-STUDY6.md`, "The freeze").
    """

    def git(*args: str) -> str | None:
        done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
        return done.stdout if done.returncode == 0 else None

    commit = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    body = git("cat-file", "tag", f"refs/tags/{tag}") or ""
    return {
        "commit": (commit or "").strip() or None,
        "signed": "-----BEGIN SSH SIGNATURE-----" in body
        or "-----BEGIN PGP SIGNATURE-----" in body,
    }


def registration_problems(
    reg: object,
    plan_runs: list[dict],
    prereg: Path = PREREG,
    tag: Callable[[str], dict] = tag_state,
) -> list[str]:
    """Why a file at `REGISTERED` is not a registration of study 6. Empty: it is one.

    A registration is the owner's (D115): a frozen text, a signed tag on the commit it
    was frozen at, an answer of the owner's to every open decision, and predictions
    written before a run. This reads what a file can show of that and refuses the rest;
    it cannot tell who wrote an answer, which is why each names its decision entry.
    """
    if not isinstance(reg, dict):
        return ["it is not a JSON object"]
    out = [f"it has no {k}" for k in REGISTRATION_KEYS if not reg.get(k)]
    if out:
        return out
    if not prereg.exists():
        out.append(f"{prereg.name} does not exist: no text is frozen")
    elif sha256_file(prereg) != reg["prereg_sha256"]:
        out.append(f"{prereg.name} is not the text the registration names")
    state = tag(str(reg["tag"]))
    if state.get("commit") is None:
        out.append(f"the tag {reg['tag']} does not exist")
    else:
        if state["commit"] != reg["commit"]:
            out.append(f"the tag {reg['tag']} is not on the registered commit")
        if not state.get("signed"):
            out.append(f"the tag {reg['tag']} carries no signature")
    decisions = reg["decisions"] if isinstance(reg["decisions"], dict) else {}
    for name in OWNER_DECISIONS:
        d = decisions.get(name)
        if not isinstance(d, dict) or not str(d.get("answer") or "").strip():
            out.append(f"decision {name} has no answer")
        elif d.get("decided_by") != "owner" or not str(d.get("decision_entry") or "").strip():
            out.append(f"decision {name} is not recorded as the owner's, with its entry")
    predictions = reg["predictions"] if isinstance(reg["predictions"], dict) else {}
    runs_of = reg["runs"] if isinstance(reg["runs"], dict) else {}
    if any(not isinstance(r, dict) for r in runs_of.values()):
        return [*out, "a registered run is not an object"]
    conditions = sorted({str((r or {}).get("condition")) for r in runs_of.values()})
    for c in conditions:
        if c not in DRIVER:
            out.append(f"condition {c} is not one this script knows")
        elif DRIVER[c] is None:
            out.append(f"condition {c} has no schedule in the driver")
        if not str(predictions.get(c) or "").strip():
            out.append(f"condition {c} has no prediction")
    planned = {
        r["run"]: {"condition": r["condition"], "seed": r["seed"], "pool": r["pool"]}
        for r in plan_runs
    }
    registered = {
        name: {k: (r or {}).get(k) for k in ("condition", "seed", "pool")}
        for name, r in runs_of.items()
    }
    if planned != registered:
        out.append("the plan asked for is not the registered plan")
    if any(not (r or {}).get("sessions_sha256") for r in runs_of.values()):
        out.append("a registered run has no sessions hash")
    if sha256_file(ROOT / "scripts" / "rig_run.py") != reg["driver_sha256"]:
        out.append("scripts/rig_run.py is not the registered driver")
    if sha256_file(ROOT / "uv.lock") != reg["lock_sha256"]:
        out.append("uv.lock is not the registered lock file")
    return out


def rehearsal_pools(
    plan_runs: list[dict], per_run: int, tickets: int, pace: float
) -> dict[str, list[Session]]:
    """Scripted pools just large enough for the plan: no model, no key, no network."""
    out: dict[str, list[Session]] = {}
    seed = 600000
    for pool, n in needs(plan_runs, per_run).items():
        out[pool] = [
            s
            for k in range(seed, seed + n)
            for s in scripted_sessions(
                k, tickets, ("a", "b"), pace_s=pace, env=ENVS[ENV], timeline=True
            )
        ]
        seed += n
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--list", action="store_true", help="print the plan as JSON lines")
    what.add_argument("--needs", action="store_true", help="sessions each pool must hold")
    what.add_argument("--check", action="store_true", help="say what cannot be made from --pools")
    what.add_argument(
        "--rehearse", action="store_true", help="scripted runs under the ledger (docker)"
    )
    what.add_argument("--status", action="store_true", help="what the ledger under --out says")
    what.add_argument(
        "--go", action="store_true", help="make the registered runs (refuses: none is)"
    )
    p.add_argument("--runs", help="CONDITION=COUNT,... over the placeholders")
    p.add_argument("--sessions-per-run", type=int, default=SESSIONS)
    p.add_argument("--pools", type=Path, default=POOLS_DIR)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--registered", type=Path, default=REGISTERED)
    p.add_argument("--limit", type=int, default=None, help="make at most this many runs")
    p.add_argument("--tickets", type=int, default=4, help="--rehearse: tickets a scripted session")
    p.add_argument("--pace", type=float, default=0.5, help="--rehearse: seconds between calls")
    a = p.parse_args()
    per_run = a.sessions_per_run
    plan_runs = runs(parse_counts(a.runs), "reh" if a.rehearse else "s6")
    if a.rehearse:  # only what the driver can make
        plan_runs = [r for r in plan_runs if DRIVER[r["condition"]] is not None]

    if a.list:
        for r in plan_runs:
            print(json.dumps(r))
        return
    if a.needs:
        by_pool = needs(plan_runs, per_run)
        print(json.dumps({"runs": len(plan_runs), "sessions_a_run": per_run,
                          "sessions": sum(by_pool.values()), "by_pool": by_pool}))  # fmt: skip
        return
    if a.check:
        bad = check(plan_runs, load_pools(a.pools), per_run)
        for name, why in bad.items():
            print(f"{name}: {'; '.join(why)}")
        sys.exit(1 if bad else 0)
    if a.out is None:
        sys.exit("--out is required: the folder the runs and the ledger are in")
    if a.status:
        print(json.dumps(status(plan_runs, a.out)))
        return

    reg = None
    if a.go:
        if not a.registered.exists():
            sys.exit(
                f"not started: {a.registered} does not exist. Study 6 is a design "
                "(docs/DESIGN-STUDY6.md); nothing is registered and no run is made."
            )
        try:
            reg = json.loads(a.registered.read_text())
        except json.JSONDecodeError:
            reg = None
        not_one = registration_problems(reg, plan_runs)
        if not_one:
            sys.exit(
                f"not started: {a.registered} is not a registration of study 6: "
                + "; ".join(not_one)
            )
        pools = load_pools(a.pools)
        bad = check(plan_runs, pools, per_run)
        if bad:
            sys.exit(f"not started: {len(bad)} problems; see --check")
    else:
        if a.out.resolve() == RUNS_DIR.resolve():
            sys.exit("a rehearsal is not made in the study's run folder")
        pools = rehearsal_pools(plan_runs, per_run, a.tickets, a.pace)
        bad = check(plan_runs, pools, per_run)
        if bad:
            sys.exit("not started: " + "; ".join(f"{k}: {v[0]}" for k, v in bad.items()))
    names = {q: sorted({s.session for s in pool}) for q, pool in pools.items()}
    allocation = allocate(plan_runs, names, per_run)
    wrong = allocation_problems(plan_runs, allocation, per_run)
    if wrong:
        sys.exit("the allocation is wrong: " + "; ".join(wrong[:5]))
    hashes: dict[str, str] = {}

    def make(run: dict) -> int:
        path, hashes[run["run"]] = write_sessions(
            a.out, run, run_sessions(pools[run["pool"]], allocation[run["run"]])
        )
        proc = subprocess.Popen(argv(run, path, a.out, per_run), stdout=subprocess.DEVNULL)
        try:
            return proc.wait()
        except KeyboardInterrupt:
            proc.wait()  # the driver got the signal too and is taking the rig down
            raise

    def accept(run: dict, folder: Path) -> list[str]:
        out = made_as_planned(folder, hashes[run["run"]], DRIVER[run["condition"]])
        if reg is not None and not out:
            out = registered_problems(json.loads((folder / "manifest.json").read_text()), reg)
        return out

    extra = (
        {"rehearsal": True}
        if a.rehearse
        else {"driver_sha256": sha256_file(ROOT / "scripts" / "rig_run.py")}
    )
    try:
        sys.exit(go(plan_runs, a.out, make, accept, limit=a.limit,
                    unknown_power_ok=a.rehearse, extra=extra))  # fmt: skip
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
