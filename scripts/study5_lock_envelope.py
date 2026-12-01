#!/usr/bin/env python3
"""What separates this tree's `uv.lock` from the one study 5 registered (D169, post hoc).

`artifacts/study5/registered.json` and `docs/PREREG-STUDY5.md` give the SHA-256 of the lock
file at the commit tagged `prereg-study5`. The tree's lock file has another hash since D95
(the project was renamed for packaging), and again since D100 and D163. The registration
and the sealed files are not touched by this script and are not made to agree: the
registered hash stays the study's. What this writes is the difference, read from the two
files, and whether it is inside a declared envelope:

- nothing outside the project's own table differs: every locked package is there on both
  sides with the same version, source, archive hashes and dependencies, and the file's
  header is the same;
- in the project's table, only the name, the version and additions to a dependency group
  differ; the runtime dependencies and the extras are the same;
- a package added to a group was already locked at registration, with the same table;
- the packages an install resolves from (the base, each extra, each group, every marker
  taken together) are the same sets, but for the groups an addition names;
- no registered script, and nothing under `src/lacuna`, imports a module an added package
  provides.

A lock file outside this envelope fails `--check` and `tests/test_study5_lock_envelope.py`,
and needs its own entry in `docs/DECISIONS.md`. A lock file inside it that differs from the
record (another package added to a group) fails too, until the record is made again and
read.

The record carries the lines that differ, so the registered file can be put together again
from the tree's file and the record alone, and its SHA-256 compared with the registered
one. That is how the check runs in a clone with no tags (a clone of one commit); where the
tag is there, the file at the tag is read as well and must be the same bytes.

What this does not say. The lock file names versions for every interpreter it supports and
does not name the interpreter, the BLAS kernel or the machine; D140 and D159 are about
those. It says nothing about the rig's images either: they install from
`rig/requirements.txt`, whose hash the registration holds apart, and are pinned by digest.

    uv run python scripts/study5_lock_envelope.py            # write the record
    uv run python scripts/study5_lock_envelope.py --check    # fail if it is stale or outside
"""

from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "uv.lock"
REGISTERED = ROOT / "artifacts" / "study5" / "registered.json"
PREREG = ROOT / "docs" / "PREREG-STUDY5.md"
OUT = ROOT / "tests" / "fixtures" / "repro" / "study5_lock_envelope.json"
TAG = "prereg-study5"
SCHEMA = "lacuna.study5_lock_envelope/1"

# The project's table: where a difference is allowed, and the entry that made it.
SCALARS_ALLOWED = {
    "name": "D95",
    "version": "D95, D100",
}
# Dependency groups: an addition is allowed where the group and the package are named here.
# The modules are what the package installs for import; a registered script that imports
# one of them would run differently where the group is installed and where it is not.
GROUP_ADDITIONS_ALLOWED = {
    ("dev", "pyyaml"): {"decision": "D163", "modules": ["yaml", "_yaml"]},
}
# The same addition shows in two places of the project's table.
GROUP_PATHS = ("dev-dependencies", "metadata.requires-dev")
# What `make install` syncs, at the tag and now (`uv sync --group dev`).
INSTALLED_BY_MAKE = "group:dev"


class Outside(Exception):
    """The two lock files cannot be compared as the record needs."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canon(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value) -> str:
    return sha256_bytes(canon(value).encode())


# The registered hash --------------------------------------------------------------------


def registered_hashes() -> dict:
    """The lock file's hash and the scripts' hashes, as the registration gives them."""
    reg = json.loads(REGISTERED.read_text())
    listed = dict(
        (path, sha)
        for sha, path in re.findall(r"^\s+([0-9a-f]{64})  (\S+)$", PREREG.read_text(), re.M)
    )
    if listed.get("uv.lock") != reg["lock_sha256"]:
        raise Outside("docs/PREREG-STUDY5.md and artifacts/study5/registered.json disagree")
    return {"lock": reg["lock_sha256"], "listed": listed}


# The lines that differ ------------------------------------------------------------------


def make_patch(registered: str, current: str) -> list[dict]:
    """The runs of lines that differ, placed by their line in the current file (1-based)."""
    a, b = registered.splitlines(keepends=True), current.splitlines(keepends=True)
    head = 0
    while head < min(len(a), len(b)) and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < min(len(a), len(b)) - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    mid_a, mid_b = a[head : len(a) - tail], b[head : len(b) - tail]
    out = []
    matcher = difflib.SequenceMatcher(None, mid_a, mid_b, autojunk=False)
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op != "equal":
            out.append(
                {
                    "current_line": head + b0 + 1,
                    "current": mid_b[b0:b1],
                    "registered": mid_a[a0:a1],
                }
            )
    return out


def apply_patch(current: str, patch: list[dict]) -> str:
    """The registered file, from the current one and the lines that differ."""
    lines = current.splitlines(keepends=True)
    out, at = [], 0
    for hunk in sorted(patch, key=lambda h: h["current_line"]):
        start = hunk["current_line"] - 1
        if start < at or lines[start : start + len(hunk["current"])] != hunk["current"]:
            raise Outside(f"the record's lines at {hunk['current_line']} are not in uv.lock")
        out += lines[at:start] + hunk["registered"]
        at = start + len(hunk["current"])
    return "".join(out + lines[at:])


def at_tag() -> bytes | None:
    """`uv.lock` at the tag, or None where the clone has no such tag or no git."""
    try:
        got = subprocess.run(
            ["git", "-C", str(ROOT), "show", f"{TAG}:uv.lock"], capture_output=True, check=False
        )
    except OSError:
        return None
    return got.stdout if got.returncode == 0 else None


def registered_text(current: str, want: str, record: dict | None) -> tuple[str, str]:
    """The registered lock file and where it came from. Its hash is the registered one."""
    blob = at_tag()
    if blob is not None:
        if sha256_bytes(blob) != want:
            raise Outside(f"uv.lock at {TAG} does not have the registered hash")
        return blob.decode(), f"git show {TAG}:uv.lock"
    if record is None:
        raise Outside(f"no tag {TAG} in this clone and no record to rebuild the file from")
    text = apply_patch(current, record["lines"]["differ"])
    if sha256_bytes(text.encode()) != want:
        raise Outside(
            "uv.lock with the record's lines put back does not have the registered hash: "
            f"the lock file changed; make the record again in a clone that has {TAG}"
        )
    return text, "uv.lock and the record's lines"


# The two files, parsed ------------------------------------------------------------------


def split(lock: dict) -> tuple[dict, dict, dict]:
    """(header, the project's table, the other packages by name and version)."""
    header = {k: v for k, v in lock.items() if k != "package"}
    project = [p for p in lock["package"] if p.get("source") == {"editable": "."}]
    if len(project) != 1:
        raise Outside("the lock file does not hold one editable project")
    others = {}
    for p in lock["package"]:
        if p is not project[0]:
            key = f"{p['name']}=={p.get('version', '')}"
            if key in others:
                raise Outside(f"{key} is locked twice")
            others[key] = p
    return header, project[0], others


def flat(table: dict, prefix: str = "") -> dict:
    """A table as dotted paths to its leaves; a list is a leaf."""
    out = {}
    for key, value in table.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flat(value, path))
        else:
            out[path] = value
    return out


def project_differences(reg: dict, cur: dict) -> list[dict]:
    a, b = flat(reg), flat(cur)
    out = []
    for path in sorted(set(a) | set(b)):
        x, y = a.get(path), b.get(path)
        if x == y:
            continue
        if isinstance(x, list) and isinstance(y, list):
            xs, ys = [canon(i) for i in x], [canon(i) for i in y]
            out.append(
                {
                    "path": path,
                    "added": [json.loads(i) for i in ys if i not in xs],
                    "removed": [json.loads(i) for i in xs if i not in ys],
                    "same_order_otherwise": [i for i in xs if i in ys]
                    == [i for i in ys if i in xs],
                }
            )
        else:
            out.append({"path": path, "registered": x, "current": y})
    return out


def closures(project: dict, others: dict) -> dict:
    """The packages each install draws from: `name==version`, every marker taken together.

    The lock file is universal, so one name can stand at two versions (one per interpreter
    range). Both are kept: this is the set an install on some supported interpreter can
    reach, not what one interpreter installs.
    """
    by_name: dict[str, list[str]] = {}
    for key, p in others.items():
        by_name.setdefault(p["name"], []).append(key)

    def targets(dep: dict) -> list[tuple[str, tuple[str, ...]]]:
        keys = by_name.get(dep["name"])
        if keys is None:
            raise Outside(f"{dep['name']} is depended on and not locked")
        if "version" in dep:
            keys = [k for k in keys if k == f"{dep['name']}=={dep['version']}"]
        return [(k, tuple(dep.get("extra", ()))) for k in keys]

    def walk(deps: list[dict]) -> list[str]:
        seen: set[tuple[str, str]] = set()
        todo = [t for d in deps for t in targets(d)]
        while todo:
            key, extras = todo.pop()
            for extra in ("", *extras):
                if (key, extra) in seen:
                    continue
                seen.add((key, extra))
                p = others[key]
                more = (
                    p.get("optional-dependencies", {}).get(extra, [])
                    if extra
                    else p.get("dependencies", [])
                )
                todo += [t for d in more for t in targets(d)]
        return sorted({key for key, _ in seen})

    base = project.get("dependencies", [])
    out = {"base": walk(base)}
    for extra, deps in sorted(project.get("optional-dependencies", {}).items()):
        out[f"extra:{extra}"] = walk(base + deps)
    for group, deps in sorted(project.get("dev-dependencies", {}).items()):
        out[f"group:{group}"] = walk(base + deps)
    return out


# Who imports an added package -----------------------------------------------------------


def imported_modules(path: Path) -> set[str]:
    """The top-level modules a file imports, anywhere in it."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def import_scan(listed: dict, modules: list[str]) -> dict:
    scripts = sorted(p for p in listed if p.endswith(".py"))
    source = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src" / "lacuna").rglob("*.py"))
    hits = {
        rel: sorted(imported_modules(ROOT / rel) & set(modules))
        for rel in scripts + source
        if imported_modules(ROOT / rel) & set(modules)
    }
    return {
        "modules": sorted(modules),
        "registered_scripts": {
            rel: {
                "registered": listed[rel],
                "this_tree": sha256_bytes((ROOT / rel).read_bytes()),
                "same": listed[rel] == sha256_bytes((ROOT / rel).read_bytes()),
            }
            for rel in scripts
        },
        "files_under_src_lacuna": len(source),
        "files_that_import_one": hits,
    }


# The record -----------------------------------------------------------------------------


def build(current: str, registered: str, hashes: dict) -> dict:
    reg_header, reg_project, reg_others = split(tomllib.loads(registered))
    cur_header, cur_project, cur_others = split(tomllib.loads(current))
    patch = make_patch(registered, current)
    if apply_patch(current, patch) != registered:
        raise Outside("the lines that differ do not give the registered file back")

    changed = sorted(
        k for k in set(reg_others) & set(cur_others) if canon(reg_others[k]) != canon(cur_others[k])
    )
    differences = project_differences(reg_project, cur_project)
    outside, additions = [], []
    for d in differences:
        path = d["path"]
        if "added" not in d:
            if path in SCALARS_ALLOWED:
                d["allowed_by"] = SCALARS_ALLOWED[path]
            else:
                outside.append(f"the project's `{path}` differs")
            continue
        where, _, group = path.rpartition(".")
        if where not in GROUP_PATHS:
            outside.append(f"the project's `{path}` differs")
            continue
        if d["removed"]:
            outside.append(f"`{path}` lost {[i['name'] for i in d['removed']]}")
        if not d["same_order_otherwise"]:
            outside.append(f"`{path}` is in another order")
        by = []
        for item in d["added"]:
            allowed = GROUP_ADDITIONS_ALLOWED.get((group, item["name"]))
            if allowed is None:
                outside.append(f"`{path}` gained {item['name']}, which no entry allows")
                continue
            by.append(allowed["decision"])
            additions.append((group, item["name"]))
        d["allowed_by"] = ", ".join(sorted(set(by))) if by else None

    added_packages = []
    for group, name in sorted(set(additions)):
        keys = sorted(k for k, p in cur_others.items() if p["name"] == name)
        was = all(k in reg_others and canon(reg_others[k]) == canon(cur_others[k]) for k in keys)
        if not keys or not was:
            outside.append(f"{name}, added to `{group}`, was not locked so at registration")
        added_packages.append(
            {
                "group": group,
                "package": name,
                "locked_as": keys,
                "locked_the_same_at_registration": bool(keys) and was,
                "allowed_by": GROUP_ADDITIONS_ALLOWED[(group, name)]["decision"],
                "imports": import_scan(
                    hashes["listed"], GROUP_ADDITIONS_ALLOWED[(group, name)]["modules"]
                ),
            }
        )
    for a in added_packages:
        if a["imports"]["files_that_import_one"]:
            outside.append(f"{a['package']} is imported by {a['imports']['files_that_import_one']}")
    seen = {(g, n) for g, n in additions}
    unused = sorted(f"{g}:{n}" for g, n in GROUP_ADDITIONS_ALLOWED if (g, n) not in seen)
    unused += sorted(
        p for p in SCALARS_ALLOWED if p not in {d["path"] for d in differences if "added" not in d}
    )

    reg_sets, cur_sets = closures(reg_project, reg_others), closures(cur_project, cur_others)
    installs = {}
    for name in sorted(set(reg_sets) | set(cur_sets)):
        a, b = reg_sets.get(name), cur_sets.get(name)
        if a is None or b is None:
            outside.append(f"`{name}` is on one side only")
            a, b = a or [], b or []
        gained, lost = sorted(set(b) - set(a)), sorted(set(a) - set(b))
        group = name.partition(":")[2] if name.startswith("group:") else None
        allowed = {
            k for g, n in additions if g == group for k, p in cur_others.items() if p["name"] == n
        }
        if lost or set(gained) - allowed:
            outside.append(f"`{name}` resolves from other packages: +{gained} -{lost}")
        installs[name] = {
            "registered": {"packages": len(a), "sha256": digest(a)},
            "current": {"packages": len(b), "sha256": digest(b)},
            "same": a == b,
            "gained": gained,
            "lost": lost,
        }

    if reg_header != cur_header:
        outside.append("the lock file's header differs")
    if set(reg_others) != set(cur_others) or changed:
        outside.append("a locked package outside the project differs")

    cur_sha = sha256_bytes(current.encode())
    return {
        "schema": SCHEMA,
        "about": (
            "Written by scripts/study5_lock_envelope.py (D169, post hoc). uv.lock in this tree "
            "against uv.lock at the commit tagged prereg-study5, whose SHA-256 study 5 "
            "registered. Nothing here is measured: both files are read, and the registered "
            "one can be rebuilt from this tree's file and `lines.differ`. No commit, date or "
            "machine is recorded, so the record changes only when uv.lock, a registered "
            "script, the files under src/lacuna that import an added package, or this "
            "script's envelope changes."
        ),
        "registered": {
            "tag": TAG,
            "sha256": hashes["lock"],
            "in": ["artifacts/study5/registered.json", "docs/PREREG-STUDY5.md"],
            "lines": len(registered.splitlines()),
            "packages_outside_the_project": len(reg_others),
            "packages_sha256": digest(reg_others),
        },
        "current": {
            "sha256": cur_sha,
            "same_as_registered": cur_sha == hashes["lock"],
            "lines": len(current.splitlines()),
            "packages_outside_the_project": len(cur_others),
            "packages_sha256": digest(cur_others),
        },
        "lines": {
            "registered_only": sum(len(h["registered"]) for h in patch),
            "current_only": sum(len(h["current"]) for h in patch),
            "differ": patch,
            "registered_rebuilt_from_them": True,
        },
        "header": {"same": reg_header == cur_header, "keys": sorted(cur_header)},
        "packages_outside_the_project": {
            "same": set(reg_others) == set(cur_others) and not changed,
            "added": sorted(set(cur_others) - set(reg_others)),
            "removed": sorted(set(reg_others) - set(cur_others)),
            "changed": changed,
        },
        "project": {"differences": differences, "added_to_a_group": added_packages},
        "installs": installs,
        "installed_by_make_install": INSTALLED_BY_MAKE,
        "envelope": {
            "inside": not outside,
            "outside": outside,
            "allowed_and_not_seen": unused,
        },
    }


def dumps(record: dict) -> str:
    return json.dumps(record, indent=1, ensure_ascii=False) + "\n"


def make(record: dict | None) -> tuple[dict, str]:
    hashes = registered_hashes()
    current = LOCK.read_bytes().decode()
    registered, source = registered_text(current, hashes["lock"], record)
    return build(current, registered, hashes), source


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; fail if stale or outside")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    have = json.loads(args.out.read_text()) if args.out.exists() else None
    try:
        record, source = make(have)
    except Outside as e:
        print(f"study5_lock_envelope: {e}", file=sys.stderr)
        return 1
    print(f"registered lock file read from: {source}")
    for line in record["envelope"]["outside"]:
        print(f"outside the envelope: {line}", file=sys.stderr)
    if args.check:
        if have is None or dumps(have) != dumps(record) or args.out.read_text() != dumps(record):
            print(f"{args.out} is not what this tree gives; make it again", file=sys.stderr)
            return 1
    else:
        args.out.write_text(dumps(record))
        print(f"wrote {args.out}")
    if not record["envelope"]["inside"] or record["envelope"]["allowed_and_not_seen"]:
        return 1
    print(
        f"uv.lock differs from the registered one in {record['lines']['current_only']} lines "
        "of the project's table; inside the envelope"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
