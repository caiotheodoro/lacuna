#!/usr/bin/env python3
"""Which records of the dataset are records of this tree, what each one reads, and what
to run, in what order, to have them again (D242).

    (default)          every record below, judged by its own rule at the working tree
    --plan             the commands for the ones that are not current, in order
    --check            as the default, and exit 4 if a record that is asked for is not current
    --trace            what a build of the dataset reads: files, directories listed, git
    --forecast PAT     for each branch `git for-each-ref PAT` lists: which records the
                       files it changed since its merge base with --base would move
    --refresh-light    write again the generated pages and records that take seconds and
                       need no commit, in order, where their own check fails
    --json             the whole answer as JSON

Writes nothing but under --refresh-light, and then only by the scripts that own each file.
No answer is stored: a stored "current" is a claim the next commit can make false (D203).

The records, and the rule each is judged by (none of the rules is this script's):

  caveats-page   docs/DATASET-CAVEATS.md, from six records (D236): the page is what
                 scripts/dataset_card_caveats.py gives now.
  profile        artifacts/dataset_tests/profile.json (D203): every file it holds a hash
                 of is the file it was made with and its commit is an ancestor.
  profile-doc    the lines of docs/REPRODUCE.md on that record: they are the record's.
  one-share      artifacts/dataset_tests/profile_one_share.json: D203's rule. A repeat
                 (D220); a stale one fails nothing and is not asked for. What is done
                 with a stale one is an owner choice, open, with its costs on
                 docs/PROFILE-ONE-SHARE-DECISION.md (D254).
  repeat         artifacts/dataset_tests/repeat.json: what the two records it reads give.
  dry-run        artifacts/dataset_card/dry-run.json (D236): a build of this tree, the
                 card's commit stamp held fixed, is file for file the build recorded.
  release        artifacts/release/manifest.json and rehearsal.json (D148): HEAD is a
                 holder of the commit they name. Every commit of work makes them stale.

What this adds is what lies between them.

1. What a build reads, found and not listed by hand (`trace`). The build is run once in a
   process of its own under an audit hook (seconds): every file opened for reading, every
   directory listed, every command started. The dry-run record depends on exactly these.
   The limits are said with it: a file whose presence is only tested is not seen, a
   command the build starts is named and not followed (git's questions are read by their
   words, GIT_QUESTIONS), and what is read outside the tree is the interpreter and the
   installed packages, counted and not named.
2. The order. A record that a build reads must be written again before the dry run; the
   list is computed from the trace, not typed. The release records come last, and the
   profile and the dry run are each committed after the commit they name.
3. Before the merges (`--forecast`). For each branch, the files it changed are set
   against what each record reads. For the profile this is D203's own rule on the hashed
   files, and each moved Python file is given with the top-level names whose code
   differs: a branch that adds an artifact must place it in the builder's tables, which
   moves a hashed file and no test. That is said, and decides nothing: by D203 the
   record is stale and the profile is run again. For the dry run it is an inference: a
   branch that touches nothing the build read leaves the build as it is; one that does
   may move it, and a build at the merged tree says (`--check` there). The status at the
   final tree alone decides.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dataset_card_caveats as caveats  # noqa: E402
import dataset_card_dry_run as dry  # noqa: E402
import dataset_tests_profile as profile  # noqa: E402
import dataset_tests_profile_doc as profile_doc  # noqa: E402
import dataset_tests_profile_staleness as staleness  # noqa: E402
import evidence_growth_policy as egp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D242"
STALE_EXIT = 4
SCRATCH_PREFIX = ".dataset-build-freshness-"  # .gitignore holds `.dataset-build-*/`
# Not read by a build, and they decide what is installed where one runs.
ENVIRONMENT = ("uv.lock", "pyproject.toml")
RELEASE_PATHS = ("artifacts/release/manifest.json", "artifacts/release/rehearsal.json")

# What the builder asks of git, by the words of the command, and what the answer depends
# on. A question not listed here is `unread`: the forecast then rules nothing out.
GIT_QUESTIONS = {
    ("rev-parse", "--short", "HEAD"): "stamp",
    ("status", "--porcelain"): "stamp",
    ("ls-files",): "tracked",  # then a directory: the files git tracks under it
    ("log", "-1", "--format=%H", "--"): "last-commit",  # then a path: its last commit
}

# The audited build. In a process of its own: an audit hook cannot be taken off again.
_CHILD = r"""
import json, os, sys
from pathlib import Path
scripts, out, report = sys.argv[1:4]
seen = {"read": [], "listed": [], "listed_by_import": [], "ran": [], "errors": []}
def importing():
    f = sys._getframe(2)
    while f is not None:
        if "importlib" in f.f_code.co_filename:
            return True
        f = f.f_back
    return False
WRITES = set("wax+")
def hook(event, args):
    try:
        if event == "open":
            path, mode, flags = args
            if isinstance(path, int):
                return
            if mode is None:
                reading = not (flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
            else:
                reading = not (set(mode) & WRITES)
            if reading:
                seen["read"].append(os.fsdecode(path))
        elif event in ("os.listdir", "os.scandir"):
            path = args[0]
            if not isinstance(path, int):
                key = "listed_by_import" if importing() else "listed"
                seen[key].append(os.fsdecode(path if path is not None else "."))
        elif event == "subprocess.Popen":
            cwd = os.fsdecode(args[2]) if args[2] is not None else "."
            seen["ran"].append({"argv": [os.fsdecode(a) for a in args[1]], "cwd": cwd})
    except Exception as exc:
        seen["errors"].append(f"{event}: {exc!r}")
sys.addaudithook(hook)
sys.path.insert(0, scripts)
import build_dataset
build_dataset.build(out=Path(out))
seen["modules"] = sorted(
    {m.__file__ for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
)
Path(report).write_text(json.dumps(seen))
"""


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _lines(*args: str) -> list[str]:
    got = _git(*args)
    return [ln for ln in got.stdout.splitlines() if ln] if got.returncode == 0 else []


def _source_of(path: Path) -> Path:
    """The .py a cached .pyc was compiled from; any other path as it is."""
    if path.suffix == ".pyc" and path.parent.name == "__pycache__":
        return path.parent.parent / (path.name.split(".")[0] + ".py")
    return path


def git_question(argv: list[str], in_the_build: bool = False) -> dict:
    """One command the build started, read by its words. One started inside the folder
    being built (the card's snippets, run isolated on the build) reads the build."""
    argv = [Path(argv[0]).name, *(a.splitlines()[0][:60] if a else a for a in argv[1:])]
    if in_the_build:
        return {"argv": argv, "kind": "in-the-build", "path": None}
    if not argv or Path(argv[0]).name != "git":
        return {"argv": argv, "kind": "not-git", "path": None}
    rest = tuple(argv[1:])
    for words, kind in GIT_QUESTIONS.items():
        if rest[: len(words)] == words and len(rest) - len(words) == (kind != "stamp"):
            return {"argv": argv, "kind": kind, "path": rest[-1] if kind != "stamp" else None}
    return {"argv": argv, "kind": "unread", "path": None}


def digest_trace(raw: dict, root: Path, scratch: Path) -> dict:
    """The audit's rows as paths of the tree: what was read, listed and asked."""
    root, scratch = root.resolve(), scratch.resolve()
    # The interpreter's own folder may be inside the tree (`uv sync` puts `.venv` there,
    # on the host too). Its files are installed packages, not files of the tree.
    env = Path(sys.prefix).resolve()

    def rel(name: str) -> str | None:
        path = _source_of((root / name).resolve())
        if scratch == path or scratch in path.parents:
            return ""  # the build's own output, read back
        if env != root and root in env.parents and (env == path or env in path.parents):
            return None
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return None

    read, outside = set(), set()
    for name in [*raw["read"], *raw.get("modules", [])]:
        got = rel(name)
        if got is None:
            outside.add(name)
        elif got and not got.startswith(".git/"):
            read.add(got)
    listed = {got for name in raw["listed"] if (got := rel(name)) is not None}
    by_import = {got for name in raw.get("listed_by_import", []) if (got := rel(name))}
    questions = []
    for ran in raw["ran"]:
        cwd = (root / ran["cwd"]).resolve()
        questions.append(git_question(ran["argv"], scratch == cwd or scratch in cwd.parents))
    unique = {json.dumps(q, sort_keys=True): q for q in questions}
    return {
        "files_read": sorted(read),
        "directories_listed": sorted(d for d in listed if d),
        "directories_searched_for_modules": sorted(by_import - listed),
        "commands": [unique[k] for k in sorted(unique)],
        "outside_the_tree": len(outside),
        "limits": [
            "a file whose presence is tested and that is never opened is not seen",
            "a directory Python lists to find a module is kept apart and decides nothing: "
            "a file added there matters only if it takes the name of a module the build "
            "imports, which is not looked for",
            "a command the build starts is named and not followed; git's questions are "
            "read by their words, and one this script does not know is `unread`",
            "what is read outside the tree (the interpreter, installed packages) is "
            "counted, not named: uv.lock and pyproject.toml stand for it",
        ],
    }


def trace(root: Path = ROOT) -> dict:
    """Build the dataset of `root` once under an audit hook and say what it read."""
    scratch = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX, dir=root))
    try:
        report = scratch / "audit.json"
        env = {**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        got = subprocess.run(
            [sys.executable, "-c", _CHILD, str(root / "scripts"), str(scratch / "build"),
             str(report)],
            cwd=root, capture_output=True, text=True, env=env,
        )  # fmt: skip
        if got.returncode != 0 or not report.is_file():
            raise RuntimeError(f"the audited build failed: {got.stderr.strip()[-400:]}")
        raw = json.loads(report.read_text())
        if raw.get("errors"):
            raise RuntimeError(f"the audit lost rows, so it is no list: {raw['errors'][:3]}")
        return digest_trace(raw, root, scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def build_reasons(tr: dict, changes: list[tuple[str, str]], root: Path = ROOT) -> list[dict]:
    """Of `changes` (git's status letter and path), the ones a build of the traced tree
    depends on, each with why. Empty means: the branch touches nothing the build read."""
    read, listed = set(tr["files_read"]), set(tr["directories_listed"])
    asked = [c for c in tr["commands"] if c["kind"] in ("tracked", "last-commit")]
    out = []
    for letter, path in changes:
        why = None
        if path in read:
            why = "read by the build"
        elif path in ENVIRONMENT:
            why = "environment: decides what is installed where a build runs"
        elif letter[:1] in ("A", "D", "R", "C"):
            parent = Path(path).parent
            while parent.as_posix() != "." and not (root / parent).is_dir():
                parent = parent.parent
            if parent.as_posix() in listed:
                why = f"added to or taken from {parent.as_posix()}/, which the build lists"
        for q in asked if why is None else ():
            if q["kind"] == "last-commit" and path == q["path"]:
                why = "the build asks git for this file's last commit"
            elif q["kind"] == "tracked" and letter[:1] != "M" and path.startswith(q["path"] + "/"):
                why = f"the build asks git which files it tracks under {q['path']}/"
        if why:
            out.append({"path": path, "change": letter, "why": why})
    return out


def definitions_moved(old: str | None, new: str | None) -> list[str] | None:
    """The top-level names of a Python file whose code differs between two versions of
    it, comments and layout aside. None where one version is absent or does not parse."""

    def table(src: str) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for node in ast.parse(src).body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [ast.unparse(t) for t in node.targets]
            elif isinstance(node, ast.AnnAssign):
                names = [ast.unparse(node.target)]
            else:
                names = ["<statement>"]
            for name in names:
                out.setdefault(name, []).append(ast.dump(node))
        return out

    if old is None or new is None:
        return None
    try:
        a, b = table(old), table(new)
    except SyntaxError:
        return None
    return sorted(name for name in set(a) | set(b) if a.get(name) != b.get(name))


def _show(rev: str, path: str) -> str | None:
    got = _git("show", f"{rev}:{path}")
    return got.stdout if got.returncode == 0 else None


def _moved_names(path: str, old_rev: str, new_rev: str | None) -> list[str] | None:
    if not path.endswith(".py"):
        return None
    new = _show(new_rev, path) if new_rev else None
    if new_rev is None and (ROOT / path).is_file():
        new = (ROOT / path).read_text()
    return definitions_moved(_show(old_rev, path), new)


# The records ----------------------------------------------------------------------------
#
# `reads` is what a forecast sets a branch's files against; None where it is found by the
# trace (dry-run) or is the whole tree (release). `asked` is False for a record whose
# staleness fails nothing. `after` is what must be current first, beyond what the trace adds.

RECORDS: dict[str, dict] = {
    "caveats-page": {
        "when_stale": "`make test` fails (tests/test_dataset_card_caveats.py)",
        "paths": ("docs/DATASET-CAVEATS.md",),
        "rule": "D236: the page is what the six records give",
        "reads": (
            *(f"artifacts/robustness/{name}" for name, _ in caveats.SOURCES.values()),
            "scripts/dataset_card_caveats.py",
            "docs/DATASET-CAVEATS.md",
        ),
        "refresh": ["make dataset-card-caveats"],
        "cost": "seconds",
        "light": [["scripts/dataset_card_caveats.py"]],
        "asked": True,
        "after": (),
    },
    "profile": {
        "when_stale": "nothing in `make test` fails; `make dataset-tests-profile-check` exits 4",
        "paths": ("artifacts/dataset_tests/profile.json",),
        "rule": "D203: every hashed input is the file it was made with",
        "reads": profile.INPUTS,
        "refresh": [
            "make release-evidence-run KIND=dataset-profile   # in D202's order, which "
            "`make release-evidence-plan` says; or, in a clean clone of the final tree: "
            "make dataset-tests-profile",
            "commit the record after the commit it names (`make release-evidence-commit` "
            "in D202's order)",
        ],
        "cost": "long (the dataset tests twice, in a clean clone nobody edits); integration",
        "light": None,
        "asked": True,
        "after": (),
    },
    "profile-doc": {
        "when_stale": "`make test` fails (tests/test_dataset_profile.py)",
        "paths": ("docs/REPRODUCE.md",),
        "rule": "D197: the generated lines are the record's",
        "reads": (
            "artifacts/dataset_tests/profile.json",
            "scripts/dataset_tests_profile_doc.py",
            "docs/REPRODUCE.md",
        ),
        "refresh": ["make dataset-tests-profile-doc"],
        "cost": "seconds",
        "light": [["scripts/dataset_tests_profile_doc.py"]],
        "asked": True,
        "after": ("profile",),
    },
    "one-share": {
        "when_stale": "nothing fails; whether it is kept as a dated record, made again or "
        "removed is an owner choice that is open (D254: docs/PROFILE-ONE-SHARE-DECISION.md, "
        "`make dataset-tests-one-share-decision`)",
        "paths": ("artifacts/dataset_tests/profile_one_share.json",),
        "rule": "D203, of the repeat (D220): a stale one fails nothing",
        "reads": profile.INPUTS,
        "refresh": [
            "make dataset-tests-one-share-refresh ONE_SHARE_ARGS=--run   # only if the owner "
            "chooses a repeat of this tree (D254); refused unless the tree is a clean commit "
            "and the profile is current for it; it writes the record the repeat is read "
            "against from artifacts/dataset_tests/profile.json",
        ],
        "cost": "long (the dataset tests twice in one share); not asked for",
        "light": None,
        "asked": False,
        "after": (),
    },
    "repeat": {
        "when_stale": "`make test` fails (tests/test_dataset_profile_repeat.py)",
        "paths": ("artifacts/dataset_tests/repeat.json",),
        "rule": "D220: what the two records it reads give",
        "reads": (
            "artifacts/dataset_tests/profile_one_share.json",
            "artifacts/dataset_tests/profile_eight_shares.json",
            "artifacts/dataset_tests/repeat.json",
            "scripts/dataset_tests_profile_repeat.py",
            "scripts/dataset_tests_profile_doc.py",
            "scripts/dataset_tests_profile.py",
        ),
        "refresh": ["make dataset-tests-profile-repeat"],
        "cost": "seconds",
        "light": [["scripts/dataset_tests_profile_repeat.py"]],
        "asked": True,
        "after": ("one-share",),
    },
    "dry-run": {
        "when_stale": "one test of `make test` is skipped with the files named; "
        "`make dataset-card-dry-run-status DRY_RUN_ARGS=--check` exits 1",
        "paths": ("artifacts/dataset_card/dry-run.json",),
        "rule": "D236: a build of this tree, stamp fixed, is the build recorded",
        "reads": None,
        "refresh": [
            "make dataset-card-dry-run   # at a clean commit, with the dataset group",
            "commit the record after the commit it names",
        ],
        "cost": "a minute (two builds, the validator's `datasets` load); needs a clean commit",
        "light": None,
        "asked": True,
        "after": ("caveats-page",),
    },
    "release": {
        "when_stale": "`make test` fails (the release tests), at any commit that is not a holder",
        "paths": RELEASE_PATHS,
        "rule": "D148: HEAD is a holder of the commit the two records name",
        "reads": None,
        "refresh": [
            "make release-holder   # at the last commit of work, after every commit "
            "above; then `make validate` at the holder before it is sent; "
            "`make release-evidence-plan` says the step after it (D202)"
        ],
        "cost": "most of an hour, the network; integration, last",
        "light": None,
        "asked": True,
        "after": ("caveats-page", "profile", "profile-doc", "repeat", "dry-run"),
    },
}


def _records_read(read: set[str]) -> set[str]:
    """The records, the dry run and the release aside, that a build reads a file of."""
    return {
        k for k, rec in RECORDS.items()
        if k not in ("dry-run", "release") and read & set(rec["paths"])
    }  # fmt: skip


def _names(names: list[str] | None) -> str:
    if names is None:
        return ""
    return f"; top-level names whose code differs: {', '.join(names) or 'none'}"


def order(tr: dict | None = None) -> list[str]:
    """The records in an order in which each comes after what it depends on. A record
    whose file a build reads comes before the dry run: that is read from the trace."""
    after = {k: set(v["after"]) for k, v in RECORDS.items()}
    if tr is not None:
        read = set(tr["files_read"])
        for key, rec in RECORDS.items():
            if key not in ("dry-run", "release") and read & set(rec["paths"]):
                after["dry-run"].add(key)
    out: list[str] = []
    while len(out) < len(RECORDS):
        ready = [k for k in RECORDS if k not in out and after[k] <= set(out)]
        if not ready:
            raise RuntimeError(f"the records depend on one another in a circle: {after}")
        out.append(ready[0])
    return out


def _script(*argv: str) -> tuple[int, list[str]]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    got = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True, env=env)
    return got.returncode, [ln for ln in (got.stdout + got.stderr).splitlines() if ln.strip()]


def _judge_profile(path: str) -> dict:
    file = ROOT / path
    if not file.is_file():
        return {"verdict": "absent", "said": [f"{path} is not in the tree"]}
    body = egp.read_json_representation(file)
    answer = staleness.status(body, record=path)
    moved = [
        {**m, "names_moved": _moved_names(m["path"], answer["record_commit"], None)}
        for m in answer["moved_inputs"]
    ]
    return {
        "verdict": answer["verdict"],
        "record_commit": answer["record_commit"],
        "moved": moved,
        "said": answer["reasons"] or [f"a record of {answer['record_commit']}"],
    }


def _judge_caveats() -> dict:
    try:
        text = caveats.page()
    except caveats.CaveatError as exc:
        return {"verdict": "contradicts itself", "said": [str(exc)]}
    same = caveats.PAGE.is_file() and caveats.PAGE.read_text() == text
    return {
        "verdict": "current" if same else "stale",
        "said": [] if same else ["the page is not what the six records give now"],
    }


def _judge_by_check(script: str) -> dict:
    rc, said = _script(f"scripts/{script}", "--check")
    return {"verdict": "current" if rc == 0 else "stale", "said": [] if rc == 0 else said[-3:]}


def _judge_dry_run() -> dict:
    scratch = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX, dir=ROOT))
    try:
        current, said = dry.status(scratch)
    except ImportError as exc:
        return {"verdict": "unknown", "said": [f"a build needs a package not installed: {exc}"]}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if not current and any("contradicts itself" in s for s in said):
        return {"verdict": "contradicts itself", "said": said}
    return {"verdict": "current" if current else "stale", "said": said[:6]}


def _judge_release() -> dict:
    import release_holder as rh

    try:
        head, named = rh.head_of(ROOT), rh.release_commit(ROOT)
        held = bool(rh.holders_of(ROOT))
    except Exception as exc:  # a shallow clone, no git
        return {"verdict": "unknown", "said": [f"git cannot say: {exc}"]}
    if held:
        return {
            "verdict": "current",
            "said": [
                f"HEAD {head[:7]} is a commit of records over {named[:7]}; whether the "
                "records check is `make release-holder-status`, not asked here"
            ],
        }
    return {
        "verdict": "stale",
        "said": [f"HEAD {head[:7]} is a commit of work with no holder over it"],
    }


JUDGES = {
    "caveats-page": _judge_caveats,
    "profile": lambda: _judge_profile(RECORDS["profile"]["paths"][0]),
    "profile-doc": lambda: _judge_by_check("dataset_tests_profile_doc.py"),
    "one-share": lambda: _judge_profile(RECORDS["one-share"]["paths"][0]),
    "repeat": lambda: _judge_by_check("dataset_tests_profile_repeat.py"),
    "dry-run": _judge_dry_run,
    "release": _judge_release,
}


def status(judges: dict | None = None, tr: dict | None = None) -> dict:
    """Every record judged by its own rule at the working tree, in the order of `order`."""
    judges = judges or JUDGES
    if tr is None:
        try:
            tr = trace()
        except RuntimeError as exc:
            tr = None
            failed = str(exc)
    rows = []
    for key in order(tr):
        rec = RECORDS[key]
        rows.append(
            {
                "record": key,
                "paths": list(rec["paths"]),
                "rule": rec["rule"],
                "asked": rec["asked"],
                **judges[key](),
                "refresh": rec["refresh"],
                "cost": rec["cost"],
                "when_stale": rec["when_stale"],
                "light": rec["light"] is not None,
            }
        )
    by = {row["record"]: row for row in rows}
    # A record that is current now and comes after one that will be written again: what
    # the first refresh does to it is known only once it is done.
    for row in rows:
        row["after_not_current"] = [
            k
            for k in sorted(_upstream(row["record"], tr))
            if by[k]["verdict"] != "current" and by[k]["asked"]
        ]
    not_current = [r["record"] for r in rows if r["asked"] and r["verdict"] != "current"]
    return {
        "decision": DECISION,
        "head": (_lines("rev-parse", "--short", "HEAD") or [None])[0],
        "records": rows,
        "not_current": not_current,
        "trace_failed": None if tr is not None else failed,
        "build_reads": None
        if tr is None
        else {
            "files": len(tr["files_read"]),
            "directories_listed": len(tr["directories_listed"]),
            "records_among_them": sorted(
                k for k, rec in RECORDS.items() if set(rec["paths"]) & set(tr["files_read"])
            ),
        },
    }


def _upstream(key: str, tr: dict | None) -> set[str]:
    ordered = order(tr)
    after = {k: set(RECORDS[k]["after"]) for k in RECORDS}
    if tr is not None:
        read = set(tr["files_read"])
        after["dry-run"] |= _records_read(read)
    seen: set[str] = set()
    todo = [key]
    while todo:
        for k in after[todo.pop()]:
            if k not in seen:
                seen.add(k)
                todo.append(k)
    return {k for k in ordered if k in seen}


def status_said(got: dict) -> list[str]:
    out = [f"dataset records at {got['head']} (the working tree), each by its own rule:"]
    for row in got["records"]:
        word = row["verdict"].upper() + ("" if row["asked"] else " (not asked for)")
        out.append(f"  {row['record']:<13}{word:<28}{', '.join(row['paths'])}")
        if row["verdict"] != "current":
            out += [f"      {line}" for line in row["said"]]
            out.append(f"      while it is not current: {row['when_stale']}")
        for m in row.get("moved", []):
            names = m["names_moved"]
            out.append(f"      moved: {m['path']} ({m['kind']}){_names(names)}")
        if row["verdict"] == "current" and row["after_not_current"]:
            out.append(
                f"      current now; ask again once {', '.join(row['after_not_current'])} "
                "is written again"
            )
    if got["build_reads"]:
        b = got["build_reads"]
        out.append(
            f"a build of this tree read {b['files']} files of it and listed "
            f"{b['directories_listed']} directories (`--trace` names them); records among "
            f"the files read: {', '.join(b['records_among_them']) or 'none'}"
        )
    elif got["trace_failed"]:
        out.append(f"the build was not traced: {got['trace_failed']}")
    return out + plan_said(got)


def plan_said(got: dict) -> list[str]:
    todo = [r for r in got["records"] if r["asked"] and r["verdict"] != "current"]
    if not todo:
        return ["nothing to run: every record asked for is a record of this tree"]
    out = ["to have records of this tree, in this order:"]
    for n, row in enumerate(todo, 1):
        out.append(f"  {n}. {row['record']} ({row['cost']})")
        out += [f"       {cmd}" for cmd in row["refresh"]]
    waiting = [
        r["record"] for r in got["records"]
        if r["asked"] and r["verdict"] == "current" and r["after_not_current"]
    ]  # fmt: skip
    if waiting:
        out.append(
            f"then ask again (`make dataset-records-status`): {', '.join(waiting)} "
            "may move with what is written above"
        )
    if any(r["light"] for r in todo):
        out.append("`make dataset-records-refresh-light` runs the ones that take seconds")
    return out


# Before the merges ----------------------------------------------------------------------


def changes_of(branch: str, base: str) -> tuple[str | None, list[tuple[str, str]]]:
    """The merge base of a branch with `base`, and what the branch changed since it: git's
    status letter and the path (for a rename, both the old path and the new)."""
    fork = (_lines("merge-base", base, branch) or [None])[0]
    if fork is None:
        return None, []
    out: list[tuple[str, str]] = []
    for line in _lines("diff", "--name-status", "-M", fork, branch):
        letter, *paths = line.split("\t")
        if letter[:1] == "R" and len(paths) == 2:
            out += [("D", paths[0]), ("A", paths[1])]
        else:
            out.append((letter, paths[-1]))
    return fork, out


def _block_moved(fork: str, branch: str) -> bool:
    """Whether the generated lines of docs/REPRODUCE.md differ between two commits. A
    branch that edits the page elsewhere leaves them, and the record's rule, alone."""
    then, now = _show(fork, "docs/REPRODUCE.md"), _show(branch, "docs/REPRODUCE.md")
    if then is None or now is None:
        return True
    return profile_doc.placed(then) != profile_doc.placed(now)


_BUILD = (
    "import sys; from pathlib import Path; sys.path.insert(0, 'scripts'); "
    "import build_dataset; build_dataset.build(out=Path(sys.argv[1]))"
)


def build_at(rev: str, scratch: Path) -> dict | str:
    """The build of a commit, by that commit's own builder, in a worktree of its own that
    is removed after: each file's size and hash with the stamp fixed, or, where the
    build fails there, the last line it said."""
    sha = _lines("rev-parse", rev)[0]
    tree, out = scratch / f"tree-{sha[:12]}", scratch / f"build-{sha[:12]}"
    added = _git("worktree", "add", "--detach", str(tree), sha)
    if added.returncode != 0:
        return f"no worktree of {sha[:7]}: {added.stderr.strip()[-200:]}"
    try:
        env = {**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        got = subprocess.run(
            [sys.executable, "-c", _BUILD, str(out)],
            cwd=tree, capture_output=True, text=True, env=env,
        )  # fmt: skip
        if got.returncode != 0:
            return (got.stderr.strip().splitlines() or ["the build failed"])[-1][:300]
        return dry.listing(out, fixed=True)
    finally:
        _git("worktree", "remove", "--force", str(tree))
        shutil.rmtree(out, ignore_errors=True)


def exact_build_reasons(fork: str, branch: str, scratch: Path, cache: dict) -> list[dict]:
    """What the build of a branch differs in from the build of its merge base: nothing,
    files named, or a build that fails on one side."""
    for rev in (fork, branch):
        key = _lines("rev-parse", rev)[0]
        if key not in cache:
            cache[key] = build_at(rev, scratch)
    then, now = (cache[_lines("rev-parse", rev)[0]] for rev in (fork, branch))
    if isinstance(now, str):
        return [{"path": "(the build)", "why": f"fails at the branch: {now}"}]
    if isinstance(then, str):
        return [{"path": "(the build)", "why": f"fails at the merge base: {then}"}]
    return [
        {"path": line.split(":")[0], "why": "the built file " + line.split(": ", 1)[1]}
        for line in dry.differences(then, now)
    ]


def branch_row(
    branch: str, base: str, tr: dict, scratch: Path | None = None, cache: dict | None = None
) -> dict:
    fork, changes = changes_of(branch, base)
    paths = {p for _, p in changes}
    moves: dict[str, list] = {}
    for key, rec in RECORDS.items():
        if key == "dry-run" and scratch is not None and fork is not None:
            why = exact_build_reasons(fork, branch, scratch, cache if cache is not None else {})
        elif key == "dry-run":
            own = set(rec["paths"])
            why = [r for r in build_reasons(tr, changes) if r["path"] not in own]
        elif key == "release":
            why = [{"path": "(any file)", "why": "every commit of work"}] if changes else []
        else:
            hashed = key in ("profile", "one-share")
            why = [
                {
                    "path": p,
                    "why": "read by the record's rule",
                    "names_moved": _moved_names(p, fork, branch) if hashed else None,
                }
                for p in sorted(paths & set(rec["reads"]))
                if key != "profile-doc" or p != "docs/REPRODUCE.md" or _block_moved(fork, branch)
            ]
        if why:
            moves[key] = why
    return {
        "branch": branch,
        "commit": (_lines("rev-parse", "--short", branch) or [None])[0],
        "merge_base": fork[:7] if fork else None,
        "files_changed": len(changes),
        "moves": moves,
    }


def forecast(
    refs: list[str], base: str = "HEAD", tr: dict | None = None, exact: bool = False
) -> dict:
    """Each branch against its merge base with `base`. With `exact` the dry run's row is
    not inferred from the trace: each branch and each merge base is built, in a worktree
    of its own, and the two builds are compared file by file (seconds a branch)."""
    tr = tr or trace()
    if exact:
        scratch, cache = Path(tempfile.mkdtemp(prefix=SCRATCH_PREFIX, dir=ROOT)), {}
        try:
            rows = [branch_row(ref, base, tr, scratch, cache) for ref in refs]
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
            _git("worktree", "prune")
    else:
        rows = [branch_row(ref, base, tr) for ref in refs]
    union = sorted({k for row in rows for k in row["moves"]}, key=order(tr).index)
    unread = [c["argv"] for c in tr["commands"] if c["kind"] in ("unread", "not-git")]
    return {
        "decision": DECISION,
        "base": base,
        "branches": rows,
        "records_a_merge_moves": union,
        "branches_by_record": {
            k: [row["branch"] for row in rows if k in row["moves"]] for k in union
        },
        "commands_not_read": unread,
        "dry_run_row": (
            "exact: the build of each branch against the build of its merge base"
            if exact
            else "inferred: a branch that touches what a build of the working tree read "
            "may move the build; --exact builds each branch and says"
        ),
        "what": (
            "an inference from the branches, each against its merge base, with what a "
            "build of the working tree read; not a reading of a merged tree"
        ),
        "then": "at the final tree `make dataset-records-status` alone decides",
    }


def forecast_said(got: dict) -> list[str]:
    out = []
    for row in got["branches"]:
        if row["merge_base"] is None:
            out.append(f"{row['branch']}: no merge base with {got['base']}; nothing is said")
            continue
        asked = {k: v for k, v in row["moves"].items() if k != "release"}
        head = (
            f"{row['branch']} at {row['commit']}: {row['files_changed']} files since "
            f"{row['merge_base']}"
        )
        if not asked:
            out.append(head + "; moves no dataset record but the release records")
            continue
        out.append(head + "; moves " + ", ".join(asked))
        for key, why in asked.items():
            for w in why[:8]:
                names = w.get("names_moved")
                out.append(f"    {key}: {w['path']}: {w['why']}{_names(names)}")
            if len(why) > 8:
                out.append(f"    {key}: and {len(why) - 8} more (--json lists them)")
    if not got["branches"]:
        out.append("git lists no branch for the pattern: nothing is said")
    for key, who in got["branches_by_record"].items():
        if key != "release":
            out.append(
                f"after a merge of these, {key} is to be made again: {len(who)} of the "
                "branches move what it reads"
            )
    if got["commands_not_read"]:
        out.append(
            f"the build starts {len(got['commands_not_read'])} commands this script does not "
            "read; a branch that moves no record above is not thereby known to leave the build"
        )
    out.append(f"the dry run's rows are {got['dry_run_row']}.")
    out.append(f"{got['what']}; {got['then']}.")
    return out


def refresh_light(judges: dict | None = None, run=_script) -> tuple[int, list[str]]:
    """Run, in order, the scripts that write a generated file again in seconds, for each
    such record whose own check fails. A record that waits on a long one is left."""
    got = status(judges)
    by = {r["record"]: r for r in got["records"]}
    said, bad = [], 0
    for row in got["records"]:
        if row["verdict"] == "current" or not row["light"] or not row["asked"]:
            continue
        waits = [k for k in row["after_not_current"] if not by[k]["light"]]
        if waits:
            said.append(f"{row['record']}: left, it reads {', '.join(waits)}, which is made first")
            continue
        for argv in RECORDS[row["record"]]["light"]:
            rc, lines = run(*argv)
            said.append(
                f"{row['record']}: {' '.join(argv)} -> exit {rc}: {lines[-1] if lines else ''}"
            )
            bad += rc != 0
    if not said:
        said.append("nothing that takes seconds is stale")
    return (1 if bad else 0), said


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="only the commands, in order")
    mode.add_argument(
        "--check", action="store_true", help="exit 4 unless every asked record is current"
    )
    mode.add_argument("--trace", action="store_true", help="what a build of this tree reads")
    mode.add_argument(
        "--forecast", metavar="PATTERN", help="judge each branch git lists for PATTERN"
    )
    mode.add_argument("--refresh-light", action="store_true", help="write again what takes seconds")
    ap.add_argument("--base", default="HEAD", help="what a branch is set against (default HEAD)")
    ap.add_argument("--exact", action="store_true", help="with --forecast: build each branch")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.trace:
        tr = trace()
        if args.json:
            print(json.dumps(tr, indent=1))
            return 0
        print(f"a build of this tree read {len(tr['files_read'])} files of it:")
        print("\n".join(f"  {p}" for p in tr["files_read"]))
        print(f"listed {len(tr['directories_listed'])} directories:")
        print("\n".join(f"  {p}/" for p in tr["directories_listed"]))
        print(
            "directories Python listed to find a module, and the build did not: "
            + ", ".join(f"{p}/" for p in tr["directories_searched_for_modules"])
        )
        print("started:")
        print("\n".join(f"  [{c['kind']}] {' '.join(c['argv'])}" for c in tr["commands"]))
        print(f"and read {tr['outside_the_tree']} files outside the tree.")
        print("\n".join(f"limit: {line}" for line in tr["limits"]))
        return 0
    if args.forecast is not None:
        got = forecast(staleness.branches(args.forecast), args.base, exact=args.exact)
        print(json.dumps(got, indent=1) if args.json else "\n".join(forecast_said(got)))
        return 0
    if args.refresh_light:
        rc, said = refresh_light()
        print("\n".join(said))
        return rc
    got = status()
    if args.json:
        print(json.dumps(got, indent=1))
    else:
        print("\n".join(plan_said(got) if args.plan else status_said(got)))
    return STALE_EXIT if args.check and got["not_current"] else 0


if __name__ == "__main__":
    sys.exit(main())
