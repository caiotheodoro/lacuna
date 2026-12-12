"""Study 6S or 7S from its raw run folders: fetch the archive, check it, re-derive the artifact.

The run folders of studies 6S (264) and 7S are not in this tree (`scripts/hygiene.py`
keeps raw runs and archives out of it). Each study's are one archive on a branch of this
repository that holds nothing else (`data/study6s-runs`, `data/study7s-runs`), and
`artifacts/study6s/runs-archive.json` (and `study7s/`) holds the archive's SHA-256, its
size and the commit of that branch (D149). `--study` picks one; 6S is the default. This
script

1. takes the archive from `--archive`, or fetches the pinned commit from `--remote`;
2. checks the archive's SHA-256 against the pinned one;
3. unpacks it and checks every lane ledger and every run folder against the seal that was
   committed with the results (`artifacts/<study>/runs-sha256.json`), and that the folders
   are exactly the sealed ones;
4. reruns the registered analysis (`scripts/study6s_analysis.py` or
   `study7s_analysis.py`, unedited) on the
   unpacked folders with no cached record, and compares `confirm.json` and
   `records.json` with the committed ones.

Exit 0: the readings, every count and every covered/not-covered flag are the committed
ones, and every number agrees to `TOLERANCE`. The report says whether the two files were
also the same bytes. Exit 1: something differs; the report names it. Exit 2: the archive
could not be had, or input/setup is absent, malformed, unknown, blocked, or incomplete.
No key; the network only when the archive is fetched.

    uv run python scripts/study6s_verify.py                    # fetch, check, re-derive
    uv run python scripts/study6s_verify.py --archive A.tar.xz # no network
    uv run python scripts/study6s_verify.py --hashes-only      # steps 1 to 3
    uv run python scripts/study6s_verify.py --study 7s
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# study -> where its artifact is and the analysis that wrote it
STUDIES = {
    "6s": ("study6s", "study6s_analysis.py"),
    "7s": ("study7s", "study7s_analysis.py"),
}
TOLERANCE = 1e-9
LEDGER = "study6-ledger.jsonl"
REDERIVED_FILES = ("confirm.json", "records.json")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def folder_hash(folder: Path) -> str:
    """The seal's hash: every file of a run folder by relative name and content. The
    same function as `study6s_analysis.folder_hash`, repeated so that this check does
    not import the code it checks; `tests/test_study6s_verify.py` holds the two equal."""
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        h.update(str(f.relative_to(folder)).encode())
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def fetch(pin: dict, remote: str, to: Path) -> None:
    """The pinned commit's archive, by git. The commit is asked for by its hash, and the
    branch is fetched only when the server refuses a bare hash."""
    commit, name = pin["commit"], pin["file"]
    for ref in (commit, pin["branch"]):
        got = subprocess.run(
            ["git", "-C", str(ROOT), "fetch", "--quiet", "--no-tags", remote, ref],
            capture_output=True,
            text=True,
        )
        if got.returncode == 0:
            break
    else:
        sys.stderr.write(got.stderr)
        raise ValueError("archive could not be fetched")
    with to.open("wb") as out:
        show = subprocess.run(
            ["git", "-C", str(ROOT), "cat-file", "blob", f"{commit}:{name}"], stdout=out
        )
    if show.returncode != 0:
        sys.stderr.write(f"{commit} has no {name}, or the fetch did not bring {commit}\n")
        raise ValueError("archive could not be fetched")


def unpack(archive: Path, to: Path) -> Path:
    """Unpack with the `data` filter: no absolute name, no link out of the folder, no
    device. Returns the folder that holds lane0..laneN."""
    with tarfile.open(archive, "r:xz") as tar:
        tar.extractall(to, filter="data")
    roots = [p for p in to.iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise ValueError(f"the archive has {len(roots)} top folders, not one")
    return roots[0]


def seal_problems(runs: Path, seal: dict) -> list[str]:
    """What differs between the unpacked folders and the committed seal."""
    out = []
    for lane, want in sorted(seal["ledgers"].items()):
        ledger = runs / lane / LEDGER
        if not ledger.is_file():
            out.append(f"{lane}: no ledger")
        elif sha256_file(ledger) != want:
            out.append(f"{lane}: the ledger is not the sealed one")
    found = {
        p.name: p
        for lane in sorted(runs.glob("lane*"))
        for p in sorted(lane.iterdir())
        if p.is_dir() and not p.name.startswith("_")
    }
    for run in sorted(set(seal["runs"]) - set(found)):
        out.append(f"{run}: sealed and not in the archive")
    for run in sorted(set(found) - set(seal["runs"])):
        out.append(f"{run}: in the archive and not sealed")
    for run in sorted(set(found) & set(seal["runs"])):
        if folder_hash(found[run]) != seal["runs"][run]:
            out.append(f"{run}: not the sealed folder")
    return out


def differences(want, got, path: str = "", tolerance: float = TOLERANCE) -> list[str]:
    """Where two JSON values differ. Numbers that are both floats may differ by
    `tolerance` (relative, or absolute below 1); everything else must be equal."""
    if isinstance(want, dict) and isinstance(got, dict):
        out = [f"{path}/{k}: only in the committed file" for k in sorted(set(want) - set(got))]
        out += [f"{path}/{k}: only in the re-derived file" for k in sorted(set(got) - set(want))]
        for k in sorted(set(want) & set(got)):
            out += differences(want[k], got[k], f"{path}/{k}", tolerance)
        return out
    if isinstance(want, list) and isinstance(got, list):
        if len(want) != len(got):
            return [f"{path}: {len(want)} items committed, {len(got)} re-derived"]
        return [d for i, (a, b) in enumerate(zip(want, got, strict=True))
                for d in differences(a, b, f"{path}/{i}", tolerance)]  # fmt: skip
    if isinstance(want, bool) or isinstance(got, bool) or type(want) is not type(got):
        return [] if want == got and type(want) is type(got) else [f"{path}: {want!r} != {got!r}"]
    if isinstance(want, float):
        if want == got or (math.isnan(want) and math.isnan(got)):
            return []
        if math.isfinite(want) and math.isfinite(got):
            if abs(want - got) <= tolerance * max(1.0, abs(want), abs(got)):
                return []
        return [f"{path}: {want!r} != {got!r}"]
    return [] if want == got else [f"{path}: {want!r} != {got!r}"]


def rederive(runs: Path, out: Path, workers: int, study: str = "6s") -> dict:
    """Run the registered analysis on `runs` and compare its two files with the tree's."""
    for cache in runs.glob("lane*/_records"):
        shutil.rmtree(cache)  # a cached record would be read back, not re-derived
    out.mkdir(parents=True, exist_ok=True)
    folder, analysis = STUDIES[study]
    art = ROOT / "artifacts" / folder
    shutil.copy(art / "runs-sha256.json", out / "runs-sha256.json")
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / analysis),
         "--runs", str(runs), "--out", str(out), "--workers", str(workers)],
        capture_output=True, text=True, cwd=ROOT,
    )  # fmt: skip
    if run.returncode != 0:
        return {"ran": False, "stderr": run.stderr[-2000:]}
    report: dict = {"ran": True, "files": {}}
    for name in REDERIVED_FILES:
        a, b = (art / name).read_bytes(), (out / name).read_bytes()
        diffs = [] if a == b else differences(json.loads(a), json.loads(b))
        report["files"][name] = {
            "same_bytes": a == b,
            "sha256_committed": hashlib.sha256(a).hexdigest(),
            "sha256_rederived": hashlib.sha256(b).hexdigest(),
            "differences_beyond_tolerance": len(diffs),
            "first_differences": diffs[:20],
        }
    return report


def rederivation_incomplete_reason(rederived: object) -> str | None:
    """Why a re-derivation report is blocked or incomplete, or None when complete.

    A nonzero analysis subprocess is not a scientific mismatch: the comparison was never
    defined. A complete comparison has exactly the two registered output files and a
    nonnegative integer difference count for each.
    """
    if not isinstance(rederived, dict):
        return "the analysis did not produce a re-derivation report"
    if rederived.get("ran") is not True:
        return "the analysis subprocess did not complete"
    files = rederived.get("files")
    if not isinstance(files, dict) or set(files) != set(REDERIVED_FILES):
        return "the analysis did not produce the complete registered output pair"
    for name in REDERIVED_FILES:
        item = files.get(name)
        count = item.get("differences_beyond_tolerance") if isinstance(item, dict) else None
        if type(count) is not int or count < 0:
            return f"the re-derived comparison for {name} is incomplete"
    return None


def _main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--study", choices=sorted(STUDIES), default="6s")
    p.add_argument("--archive", type=Path, help="the archive, already on disk")
    p.add_argument("--remote", default="origin", help="git remote or URL to fetch from")
    p.add_argument("--work", type=Path, help="unpack here and keep it (default: a temp dir)")
    p.add_argument("--hashes-only", action="store_true", help="do not rerun the analysis")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--json", type=Path, help="also write the report here")
    a = p.parse_args(argv)

    art = ROOT / "artifacts" / STUDIES[a.study][0]
    pin = json.loads((art / "runs-archive.json").read_text())
    seal = json.loads((art / "runs-sha256.json").read_text())
    work = a.work or Path(tempfile.mkdtemp(prefix=f"lacuna-{a.study}-"))
    work.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "pin": pin,
        "tolerance": TOLERANCE,
        "verification_status": {
            "machinery": "nonconforming machinery",
            "nonconformance": [
                "the historical pin lacks analysis-commit and registered-lock data",
                "the verifier executes analysis from the current checkout",
            ],
            "evidence": (
                "operational attestation at most, never independently re-derivable evidence"
            ),
        },
    }
    blocked_reason = None
    try:
        archive = a.archive
        if archive is None:
            archive = work / pin["file"]
            fetch(pin, a.remote, archive)
        report["archive"] = {
            "sha256": sha256_file(archive),
            "bytes": archive.stat().st_size,
            "fetched": a.archive is None,
        }
        ok = report["archive"]["sha256"] == pin["sha256"]
        report["archive"]["is_the_pinned_one"] = ok
        if ok:
            runs = unpack(archive, work / "unpacked")
            problems = seal_problems(runs, seal)
            report["seal"] = {
                "ledgers": len(seal["ledgers"]),
                "run_folders": len(seal["runs"]),
                "problems": problems,
            }
            ok = not problems
        if ok and not a.hashes_only:
            report["rederived"] = rederive(runs, work / "out", a.workers, a.study)
            blocked_reason = rederivation_incomplete_reason(report["rederived"])
            if blocked_reason is not None:
                report["blocked"] = blocked_reason
                ok = False
            else:
                ok = all(
                    f["differences_beyond_tolerance"] == 0
                    for f in report["rederived"]["files"].values()
                )
        report["ok"] = ok
    finally:
        if a.work is None:
            shutil.rmtree(work, ignore_errors=True)
    text = json.dumps(report, indent=1, sort_keys=True)
    print(text)
    if a.json:
        a.json.write_text(text + "\n")
    if blocked_reason is not None:
        return 2
    return 0 if report["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    """Fail-closed entry: verified 0, defined mismatch 1, invalid/incomplete 2."""
    try:
        return _main(argv)
    except Exception as exc:  # noqa: BLE001 - CLI boundary; no automation exception escapes
        print(f"study6s-verify: invalid or incomplete input/setup: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
