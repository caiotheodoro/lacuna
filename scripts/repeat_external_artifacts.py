#!/usr/bin/env python3
"""Agreement packets for reports of a clone whose full artifacts stay outside the tree.

  uv run python scripts/repeat_external_artifacts.py collect FILE FILE [FILE ..] [--out PACKET]
  uv run python scripts/repeat_external_artifacts.py verify PACKET FILE FILE [FILE ..]

A packet is a compact, reviewable index to reports already written elsewhere. It is not
evidence: neither the packet nor an external reference in it is an attempt, and neither
can make `repeated` or `repeated-agree` true. Those claims move only when the artifact
bytes are read again by the evidence readers or are committed under the rules of D202.
What the packet preserves is continuity: byte SHA-256 and size, canonical JSON digest,
measured-value digest, environment digest, comparison digest, result digest and chain id.
`verify` re-reads the artifacts and recomputes the comparison; a changed, missing or
substituted artifact breaks continuity. `--previous` on collect continues only the same
chain and refuses a different artifact set.

The default packet name is deliberately outside `tests/fixtures/repro/fresh_clone*.json`,
the record pattern of `scripts/release_evidence.py`. An output path that is a record
pattern is refused. D279.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import repro_repeat as rr  # noqa: E402

SCHEMA = "lacuna-repeat-external-artifact-packet/1"
REF_SCHEMA = "lacuna-external-artifact-ref/1"
DECISION = "D279"
PACKET_PATTERN = "tests/fixtures/repro/repeat_agreement_*.json"
NOT_EVIDENCE = (
    "an external reference is an index to bytes outside the tree, never evidence by itself"
)
CLAIM_EFFECT = (
    "none: the packet is process metadata; `repeated` and `repeated-agree` are still "
    "answered from artifact bytes by their own readers"
)


class PacketError(Exception):
    pass


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(obj: object) -> str:
    return sha256(canonical(obj).encode())


def in_tracked_tree(path: Path, root: Path = ROOT) -> bool:
    """True for a path git tracks in this tree; untracked scratch and `.git` are external."""
    try:
        rel = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return False
    found = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", rel],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return found.returncode == 0


MEASURED = re.compile(r"(seconds|_s|elapsed_wall_clock|written_utc|started_utc|ended_utc)$")
ENVIRONMENT = ("machine", "environment", "python", "python_requested", "tools", "docker_server")
SHA256 = re.compile(r"[0-9a-f]{64}")


def json_digest(value: object) -> str:
    """The digest evidence_out_of_tree gives a JSON value (compact, no final newline)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(text.encode())


def _leaves(node, at: str = ""):
    if isinstance(node, dict):
        for k in sorted(node):
            yield from _leaves(node[k], f"{at}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _leaves(v, f"{at}[{i}]")
    else:
        yield at, node


def _measured(body: dict) -> str | None:
    found = [(at, v) for at, v in _leaves(body) if MEASURED.search(at) and v is not None]
    return json_digest(found) if found else None


def _environment(body: dict) -> dict:
    return {k: body[k] for k in ENVIRONMENT if body.get(k) is not None}


def read_artifact(path: Path) -> tuple[dict, dict]:
    """Read one external clone report as (reference, body); refuse anything else."""
    if in_tracked_tree(path):
        raise PacketError(
            f"{path} is tracked in this tree: an external reference is outside the tree"
        )
    try:
        raw = path.read_bytes()
    except OSError as e:
        raise PacketError(f"{path}: not read: {e.strerror or type(e).__name__}") from e
    try:
        body = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PacketError(f"{path.name}: not JSON") from e
    if not rr.is_report(body):
        raise PacketError(f"{path.name}: not a report of a clone")
    env = _environment(body)
    ref = {
        "schema": REF_SCHEMA,
        "name": path.name,
        "kind": "repro-fresh",
        "commit": body.get("commit"),
        "verdict": body.get("verdict"),
        "artifact_role": "external-reference",
        "counts_as_evidence": False,
        "counts_as_an_attempt": False,
        "why": NOT_EVIDENCE,
        "byte_sha256": sha256(raw),
        "bytes": len(raw),
        "canonical_sha256": json_digest(body),
        "measured_sha256": _measured(body),
        "environment_sha256": json_digest(env),
    }
    return ref, body


def read_artifacts(paths: list[Path]) -> tuple[list[dict], list[dict]]:
    paths = sorted(paths, key=lambda p: p.name)
    names = [p.name for p in paths]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise PacketError("two artifacts have one name: " + ", ".join(twice))
    found = [read_artifact(p) for p in paths]
    return [r for r, _ in found], [b for _, b in found]


def comparison_summary(comp: dict) -> dict:
    """The comparison's outcome without the seconds. The full comparison is digest-bound."""
    out = {
        "verdict": comp.get("verdict"),
        "why": comp.get("why"),
        "exit_status": rr.exit_status(comp) if comp.get("verdict") in rr.EXIT else None,
        "commit": comp.get("commit"),
        "steps_asked_for": comp.get("steps_asked_for"),
        "not_asked_for_in_any": comp.get("not_asked_for_in_any"),
        "results_same": comp.get("results_same"),
        "results_differ": comp.get("results_differ"),
        "results_absent_in_some": comp.get("results_absent_in_some"),
        "conditions_sha256": digest(
            {
                "same": comp.get("conditions_same"),
                "differ": comp.get("conditions_differ"),
            }
        ),
        "seconds_sha256": digest(comp.get("seconds")),
        "load": comp.get("load"),
        "criteria": comp.get("criteria"),
    }
    return out


def result_identity(comp: dict) -> dict:
    return {
        "verdict": comp.get("verdict"),
        "why": comp.get("why"),
        "commit": comp.get("commit"),
        "steps_asked_for": comp.get("steps_asked_for"),
        "results_same": comp.get("results_same"),
        "results_differ": comp.get("results_differ"),
        "results_absent_in_some": comp.get("results_absent_in_some"),
    }


def artifact_chain(refs: list[dict]) -> list[dict]:
    keys = (
        "name",
        "kind",
        "commit",
        "byte_sha256",
        "bytes",
        "canonical_sha256",
        "measured_sha256",
        "environment_sha256",
    )
    return [{k: r.get(k) for k in keys} for r in refs]


def finalize(packet: dict) -> dict:
    packet = dict(packet)
    packet["packet_sha256"] = None
    packet["packet_sha256"] = digest(packet)
    return packet


def self_hash_ok(packet: dict) -> bool:
    if not isinstance(packet.get("packet_sha256"), str):
        return False
    copy = dict(packet)
    want = copy.pop("packet_sha256")
    copy["packet_sha256"] = None
    return digest(copy) == want


def _previous(path: Path | None) -> tuple[dict | None, str | None]:
    if path is None:
        return None, None
    try:
        body = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PacketError(f"the previous packet is not read as JSON: {path}") from e
    if not isinstance(body, dict) or body.get("schema") != SCHEMA:
        raise PacketError(f"{path} is not a packet of {SCHEMA}")
    if not self_hash_ok(body):
        raise PacketError(f"{path} does not agree with its own packet_sha256")
    return body, sha256(path.read_bytes())


def build_packet(
    refs: list[dict],
    bodies: list[dict],
    previous: tuple[dict | None, str | None] = (None, None),
    wanted: dict | None = None,
) -> dict:
    names = [r["name"] for r in refs]
    comp = rr.compare(list(zip(names, bodies, strict=True)), wanted or {})
    if comp["verdict"] == "not-comparable":
        raise PacketError("not comparable: " + comp["why"])
    chain = artifact_chain(refs)
    chain_id = digest({"commit": comp.get("commit"), "artifacts": chain})
    previous_body, previous_sha = previous
    continuity = {
        "artifact_chain_sha256": digest(chain),
        "comparison_sha256": digest(comp),
        "result_sha256": digest(result_identity(comp)),
        "chain_id": chain_id,
        "previous_packet_sha256": previous_sha,
        "continues_previous": None,
    }
    if previous_body is not None:
        old = (previous_body.get("continuity") or {}).get("chain_id")
        continuity["continues_previous"] = old == chain_id
        if old != chain_id:
            raise PacketError(
                "the previous packet is of another chain: a continuation is the same "
                "commit and artifact digest chain; a new run begins a new chain"
            )
    packet = {
        "schema": SCHEMA,
        "decision": DECISION,
        "kind": "repeat-agreement-packet",
        "meaning": "an in-tree index and comparison summary for artifacts outside the tree",
        "evidence_effect": {
            "packet_counts_as_evidence": False,
            "external_references_count_as_attempts": False,
            "claim_effect": CLAIM_EFFECT,
            "evidence_path": (
                "hand the named artifact bytes to scripts/evidence_out_of_tree.py as FILEs, "
                "or commit them under the rules of scripts/release_evidence.py; the readers "
                "then recompute everything from bytes"
            ),
        },
        "reader_integration": {
            "packet_path_pattern": PACKET_PATTERN,
            "not_a_record_pattern": "tests/fixtures/repro/fresh_clone*.json",
            "release_evidence": "does not scan or collect this path as a run record",
            "evidence_completeness": (
                "may print it as process metadata under repeat_agreement_packets; its claims "
                "are unchanged"
            ),
            "evidence_out_of_tree": (
                "counts FILE arguments alone; a reference inside a packet is never substituted "
                "for a FILE"
            ),
        },
        "commit": comp.get("commit"),
        "criteria_asked": wanted or {},
        "artifacts": refs,
        "comparison": comparison_summary(comp),
        "continuity": continuity,
    }
    return finalize(packet)


def collect(
    paths: list[Path], previous_path: Path | None = None, wanted: dict | None = None
) -> dict:
    if len(paths) < 2:
        raise PacketError("fewer than two artifacts")
    refs, bodies = read_artifacts(paths)
    return build_packet(refs, bodies, _previous(previous_path), wanted or {})


def _packet_record_pattern(path: Path) -> bool:
    import release_evidence as ev

    try:
        rel = path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        rel = path.as_posix()
    return ev.path_class(rel) == "record"


def write_packet(packet: dict, out: Path) -> None:
    if _packet_record_pattern(out):
        raise PacketError(
            f"{out} is a run-record path: a packet is process metadata and never takes one"
        )
    text = canonical(packet)
    if out.exists() and out.read_text() != text:
        raise PacketError(f"{out} exists and is another packet: not written over")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)


def load_packet(path: Path) -> dict:
    try:
        packet = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PacketError(f"{path}: not read as a JSON packet") from e
    if not isinstance(packet, dict) or packet.get("schema") != SCHEMA:
        raise PacketError(f"{path}: not a packet of {SCHEMA}")
    return packet


def verify(packet_path: Path, paths: list[Path]) -> list[str]:
    """Continuity problems. None means the artifacts are those the packet indexes and
    the comparison is reproducible; it never promotes them into evidence."""
    packet = load_packet(packet_path)
    problems = shape_problems(packet)
    if not self_hash_ok(packet):
        problems.append("packet_sha256 does not agree with the packet")
    try:
        refs, bodies = read_artifacts(paths)
    except PacketError as e:
        return [str(e)]
    said = {r["name"]: r for r in packet.get("artifacts") or []}
    now = {r["name"]: r for r in refs}
    for name in sorted(set(said) | set(now)):
        if name not in now:
            problems.append(f"{name}: named by the packet and not given")
        elif name not in said:
            problems.append(f"{name}: given and not named by the packet")
        else:
            for key in (
                "byte_sha256",
                "bytes",
                "canonical_sha256",
                "measured_sha256",
                "environment_sha256",
                "commit",
                "verdict",
            ):
                if said[name].get(key) != now[name].get(key):
                    problems.append(f"{name}: `{key}` is not the packet's")
    comp = rr.compare(
        [(r["name"], b) for r, b in zip(refs, bodies, strict=True)],
        packet.get("criteria_asked") or {},
    )
    continuity = packet.get("continuity") or {}
    want = {
        "artifact_chain_sha256": digest(artifact_chain(refs)),
        "comparison_sha256": digest(comp),
        "result_sha256": digest(result_identity(comp)),
        "chain_id": digest({"commit": comp.get("commit"), "artifacts": artifact_chain(refs)}),
    }
    for key, value in want.items():
        if continuity.get(key) != value:
            problems.append(f"continuity `{key}` is not reproduced")
    if packet.get("commit") != comp.get("commit"):
        problems.append("the comparison commit is not the packet's")
    if (packet.get("comparison") or {}).get("verdict") != comp.get("verdict"):
        problems.append("the comparison verdict is not the packet's")
    return sorted(set(problems))


def packet_summary(path: str, body: dict) -> dict:
    comp = body.get("comparison") or {}
    continuity = body.get("continuity") or {}
    return {
        "path": path,
        "schema_ok": body.get("schema") == SCHEMA,
        "shape_ok": not shape_problems(body) if isinstance(body, dict) else False,
        "self_hash_ok": self_hash_ok(body) if isinstance(body, dict) else False,
        "commit": body.get("commit"),
        "chain_id": continuity.get("chain_id"),
        "verdict": comp.get("verdict"),
        "artifacts": len(body.get("artifacts") or []),
        "counts_as_evidence": False,
        "reader_rule": NOT_EVIDENCE,
    }


def shape_problems(body: dict) -> list[str]:
    """Structural problems a registration can check without the external bytes."""
    out = []
    if body.get("schema") != SCHEMA:
        out.append(f"schema is not {SCHEMA}")
    effect = body.get("evidence_effect") or {}
    if (
        effect.get("packet_counts_as_evidence") is not False
        or effect.get("external_references_count_as_attempts") is not False
    ):
        out.append("the evidence effect is not explicitly none")
    artifacts = body.get("artifacts")
    if not isinstance(artifacts, list) or len(artifacts) < 2:
        out.append("fewer than two artifact references")
        artifacts = []
    for i, ref in enumerate(artifacts):
        at = f"artifact {i}"
        if not isinstance(ref, dict):
            out.append(f"{at}: not an object")
            continue
        if ref.get("schema") != REF_SCHEMA:
            out.append(f"{at}: schema is not {REF_SCHEMA}")
        if (
            ref.get("counts_as_evidence") is not False
            or ref.get("counts_as_an_attempt") is not False
        ):
            out.append(f"{at}: not marked as counting for nothing")
        for key in ("byte_sha256", "canonical_sha256", "environment_sha256"):
            if not isinstance(ref.get(key), str) or not SHA256.fullmatch(ref[key]):
                out.append(f"{at}: `{key}` is not a SHA-256")
        if ref.get("measured_sha256") is not None and not SHA256.fullmatch(
            str(ref.get("measured_sha256"))
        ):
            out.append(f"{at}: `measured_sha256` is not a SHA-256")
        if not isinstance(ref.get("bytes"), int) or ref.get("bytes", -1) < 0:
            out.append(f"{at}: `bytes` is not a nonnegative integer")
    continuity = body.get("continuity") or {}
    for key in ("artifact_chain_sha256", "comparison_sha256", "result_sha256", "chain_id"):
        if not isinstance(continuity.get(key), str) or not SHA256.fullmatch(continuity[key]):
            out.append(f"continuity `{key}` is not a SHA-256")
    if (body.get("comparison") or {}).get("verdict") not in rr.EXIT:
        out.append("the comparison verdict is not one repro_repeat gives")
    return out


def worktree_packet_problems(repo: Path) -> list[str]:
    """Why a packet in the working copy is not clean registration metadata.

    This check reads no external artifact and therefore proves no evidence claim. It is
    the most registration can ask without the bytes: schema, self-hash, and the explicit
    non-evidence flags.
    """
    out = []
    folder = repo / Path(PACKET_PATTERN).parent
    for path in sorted(folder.glob("repeat_agreement_*.json")):
        rel = path.relative_to(repo).as_posix()
        try:
            body = load_packet(path)
        except PacketError as e:
            out.append(f"{rel}: {e}")
            continue
        if not self_hash_ok(body):
            out.append(f"{rel}: packet_sha256 does not agree with the packet")
        out += [f"{rel}: {p}" for p in shape_problems(body)]
    return out


def packets_at(repo: Path, ref: str = "HEAD") -> list[dict]:
    """Packets committed under PACKET_PATTERN, read as metadata only."""
    folder = str(Path(PACKET_PATTERN).parent)
    try:
        names = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", "-z", ref, "--", folder],
            cwd=repo,
            check=True,
            capture_output=True,
            timeout=30,
        ).stdout.decode()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    out = []
    for path in sorted(p for p in names.split("\0") if p):
        if not fnmatchcase(path, PACKET_PATTERN) or path.count("/") != PACKET_PATTERN.count("/"):
            continue
        show = subprocess.run(
            ["git", "show", f"{ref}:{path}"], cwd=repo, capture_output=True, check=False
        )
        try:
            body = json.loads(show.stdout)
        except json.JSONDecodeError:
            body = {}
        out.append(packet_summary(path, body if isinstance(body, dict) else {}))
    return out


def lines(packet: dict) -> list[str]:
    comp = packet["comparison"]
    out = [
        f"repeat-artifacts: {comp['verdict']}: {comp['why']}",
        "repeat-artifacts: NOT EVIDENCE: no external reference counts as an attempt; "
        "`repeated` and `repeated-agree` are unchanged",
        f"repeat-artifacts: chain {packet['continuity']['chain_id']}; "
        f"artifacts {len(packet['artifacts'])}; packet {packet['packet_sha256'][:12]}",
    ]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collect", help="write or print a packet from external reports")
    c.add_argument("files", nargs="+", type=Path, metavar="FILE")
    c.add_argument("--out", type=Path, metavar="PACKET")
    c.add_argument("--previous", type=Path, metavar="PACKET")
    c.add_argument("--quiet-attempts", type=int, metavar="N")
    c.add_argument("--successive", action="store_true")
    c.add_argument("--load-told", action="store_true")
    c.add_argument("--refusals-told", action="store_true")
    c.add_argument("--disclosure-told", action="store_true")
    c.add_argument("--repeat-counts", action="store_true")
    v = sub.add_parser("verify", help="recompute continuity from the artifact bytes")
    v.add_argument("packet", type=Path, metavar="PACKET")
    v.add_argument("files", nargs="+", type=Path, metavar="FILE")
    v.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.command == "collect":
            if args.repeat_counts:
                args.successive = args.load_told = args.refusals_told = args.disclosure_told = True
            wanted = {
                k: v
                for k, v in {
                    "quiet_attempts": args.quiet_attempts,
                    "successive": args.successive,
                    "load_told": args.load_told,
                    "refusals_told": args.refusals_told,
                    "disclosure_told": args.disclosure_told,
                }.items()
                if v not in (None, False)
            }
            packet = collect(args.files, args.previous, wanted)
            if args.out:
                write_packet(packet, args.out)
            text = canonical(packet)
            if args.out:
                for line in lines(packet):
                    print(line)
                print(f"repeat-artifacts: wrote {args.out}")
            else:
                print(text, end="")
            return 0
        problems = verify(args.packet, args.files)
        if args.json:
            print(json.dumps({"problems": problems, "continuity": not problems}, indent=1))
        else:
            for p in problems:
                print(f"repeat-artifacts: BREAKS CONTINUITY: {p}")
            print(
                "repeat-artifacts: continuity "
                + ("reproduced from the artifact bytes; " if not problems else "not reproduced; ")
                + "this is not evidence and changes no claim"
            )
        return 1 if problems else 0
    except PacketError as e:
        print(f"repeat-artifacts: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
