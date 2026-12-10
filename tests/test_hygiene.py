"""The hygiene checks, held to planted faults, and the tree held to the checks.

`make privacy-gate` is a grep in the Makefile; `scripts/hygiene.py` has the same shapes
and the checks a grep cannot make (sidecars, artifact form, the frozen files' hashes, what
a slim release may hold). A gate that has never been seen to fail is not known to work, so
each one is run here on a fault it must refuse: the Makefile's recipe itself, in a scratch
repository, on a planted key of every shape and in the three ways it used to pass with a
key present (a tracked file deleted from the work tree, a name with a space, no git).

Every planted key is built from fragments, so this file does not trip the gate it tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hygiene  # noqa: E402

needs_git_and_make = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("make") is None, reason="needs git and make"
)
building = pytest.mark.skipif(
    os.environ.get("LACUNA_DIST_CHECK") != "1" or shutil.which("uv") is None,
    reason="builds a distribution; run by `make dist-check`",
)

A, D, U = "a" * 40, "0123456789" * 4, "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# One planted key per shape the gate names, keyed by the label in hygiene.KEY_SHAPES.
PLANTED = {
    "sk- key": "sk" + "-" + A[:24],
    "sk- key with a vendor infix": "sk" + "-ant-" + "api03-" + A[:10] + "_" + A[:12],
    "oc_sk_ key": "oc" + "_sk_" + A[:24],
    "hf_ token": "hf" + "_" + A[:34],
    "GitHub token": "gh" + "p_" + A[:36],
    "GitHub fine-grained token": "github" + "_pat_" + D[:22] + "_" + A[:30],
    "GitLab token": "gl" + "pat-" + A[:20],
    "Bearer token": "Bea" + "rer " + A[:24],
    "AWS access key id": "AK" + "IA" + U[:16],
    "mstrl_ key": "mst" + "rl_" + A[:24],
    "Google API key": "AI" + "za" + A[:35],
    "Slack token": "xo" + "xb-" + D[:12] + "-" + A[:12],
    "Groq key": "gs" + "k_" + A[:40],
    "xAI key": "xa" + "i-" + A[:40],
    "npm token": "np" + "m_" + A[:36],
    "JSON web token": "ey" + "J" + A[:12] + "." + "ey" + "J" + A[:12] + "." + A[:12],
    "private key block": "-----BEGIN" + " OPENSSH " + "PRIVATE KEY-----",
}
# Forms that also must be caught: a second vendor infix, a temporary AWS id, another
# GitHub token kind, a PKCS#8 block with no algorithm named.
ALSO = {
    "sk-proj": "sk" + "-proj-" + A[:10] + "-" + A[:14],
    "sk-or-v1": "sk" + "-or-v1-" + A[:30],
    "ASIA": "AS" + "IA" + U[:16],
    "ghs": "gh" + "s_" + A[:36],
    "pkcs8": "-----BEGIN" + " " + "PRIVATE KEY-----",
}
# What must not be flagged: the words these prefixes come from, and hashes.
BENIGN = [
    "scikit-learn sk-learn task-queue risk-averse",
    "the Bearer scheme, a token, an Authorization header",
    "sha256: " + "0f" * 32,
    "hf_hub_download(repo_id)",
    "ghp is a prefix; AKIA is another; npm_config_cache",
    "-----BEGIN CERTIFICATE-----",
    "eyJ is how a JSON object starts in base64",
]


def _git(cwd: Path, *argv: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *argv],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _gate(cwd: Path) -> subprocess.CompletedProcess:
    """The Makefile's own privacy-gate recipe, run in `cwd`."""
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")}
    return subprocess.run(
        ["make", "--no-print-directory", "-f", str(ROOT / "Makefile"), "privacy-gate"],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "ok.txt").write_text("nothing here\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "start")
    return tmp_path


# ---------------------------------------------------------------------------
# keys
# ---------------------------------------------------------------------------


def test_every_shape_has_a_planted_key_and_the_scanner_finds_each():
    assert set(PLANTED) == set(hygiene.KEY_SHAPES)
    for label, key in PLANTED.items():
        assert hygiene.KEY_SHAPES[label].search(key), label
    for name, key in {**PLANTED, **ALSO}.items():
        found = hygiene.key_findings(f'{{"k": "{key}"}}\n', "x.json")
        assert found, name
        assert key not in "\n".join(found), "a finding must not repeat the key"


def test_the_scanner_passes_what_is_not_a_key():
    for text in BENIGN:
        assert hygiene.key_findings(text, "x.md") == [], text


def test_the_makefile_greps_for_exactly_the_scanners_shapes():
    line = next(
        x for x in (ROOT / "Makefile").read_text().splitlines() if x.startswith("KEY_SHAPES := ")
    )
    assert line.removeprefix("KEY_SHAPES := ") == (
        "(" + "|".join(rx.pattern for rx in hygiene.KEY_SHAPES.values()) + ")"
    )


@needs_git_and_make
def test_the_gate_passes_a_clean_repository_and_what_is_not_a_key(repo):
    (repo / "benign.md").write_text("\n".join(BENIGN) + "\n")
    r = _gate(repo)
    assert r.returncode == 0 and "privacy-gate: clean" in r.stdout, r.stdout + r.stderr


@needs_git_and_make
def test_the_gate_refuses_each_planted_key_and_does_not_print_it(repo):
    planted = {**PLANTED, **ALSO}
    for i, key in enumerate(planted.values()):
        (repo / f"f{i:02d}.txt").write_text(f"line one\nvalue = {key}\n")
    r = _gate(repo)
    assert r.returncode != 0 and "secret-looking string found" in r.stderr
    assert r.stdout.split() == [f"f{i:02d}.txt:2" for i in range(len(planted))], r.stdout
    for key in planted.values():
        assert key not in r.stdout + r.stderr, "the gate's output goes to a public CI log"


@needs_git_and_make
@pytest.mark.parametrize("where", ["untracked", "tracked", "a name with a space", "nested/dir"])
def test_the_gate_refuses_a_key_wherever_the_file_is(repo, where):
    path = repo / ("nested/dir/k.txt" if "/" in where else f"{where}.txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PLANTED["sk- key"] + "\n")
    if where == "tracked":
        _git(repo, "add", "-A")
    r = _gate(repo)
    assert r.returncode != 0 and path.name in r.stdout, r.stdout + r.stderr


@needs_git_and_make
def test_the_gate_refuses_a_key_when_a_tracked_file_is_gone_from_the_work_tree(repo):
    # grep exits 2 on the missing file even though it matched in another; a gate that
    # reads the exit status calls that clean.
    (repo / "k.txt").write_text(PLANTED["hf_ token"] + "\n")
    (repo / "ok.txt").unlink()
    r = _gate(repo)
    assert r.returncode != 0 and "k.txt:1" in r.stdout, r.stdout + r.stderr


@needs_git_and_make
def test_the_gate_refuses_a_key_in_a_file_with_a_nul_byte(repo):
    # GNU grep reports a match in such a file on stderr, which the recipe discards.
    (repo / "blob.bin").write_bytes(b"\0\0" + PLANTED["GitHub token"].encode() + b"\n")
    r = _gate(repo)
    assert r.returncode != 0 and "blob.bin" in r.stdout, r.stdout + r.stderr


@needs_git_and_make
def test_the_gate_fails_where_git_cannot_list_the_files(tmp_path):
    (tmp_path / "k.txt").write_text(PLANTED["sk- key"] + "\n")
    env_dir = tmp_path  # no .git here, and none above a pytest tmp_path
    r = _gate(env_dir)
    assert r.returncode != 0 and "never a pass" in r.stderr, r.stdout + r.stderr


@needs_git_and_make
def test_the_gate_fails_on_a_repository_with_no_files(tmp_path):
    _git(tmp_path, "init", "-q")
    r = _gate(tmp_path)
    assert r.returncode != 0 and "no files to scan" in r.stderr, r.stdout + r.stderr


def test_a_home_path_is_a_finding_except_the_known_count_in_the_sealed_file():
    path = "/" + "Users" + "/someone/lacuna/artifacts"
    assert hygiene.key_findings(f"cwd: {path}\n", "artifacts/x.json")
    assert hygiene.key_findings(f"cwd: /{'home'}/someone/x\n", "docs/x.md")
    assert hygiene.HOME_PATHS_KNOWN
    for sealed, known in hygiene.HOME_PATHS_KNOWN.items():
        # Sealed or hash-proved evidence bytes that cannot be edited (D163 for the
        # external package), or the D165 decision-log entry whose exact frozen host
        # command necessarily quotes the shared-VM measurement paths; the allowance
        # is an exact count per file, never a pattern.
        assert sealed.startswith("artifacts/") or sealed == "docs/DECISIONS.md"
        assert hygiene.key_findings(f"{path}\n" * known, sealed) == []
        assert hygiene.key_findings(f"{path}\n" * (known + 1), sealed)
        assert hygiene.key_findings("", sealed), "a stale allowance is a finding too"


def test_the_command_scans_a_folder_that_is_not_a_checkout(tmp_path, capsys):
    assert hygiene.main(["--root", str(tmp_path)]) == 2  # nothing to scan is not a pass
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "logs.jsonl").write_text('{"a": 1}\n')
    assert hygiene.main(["--root", str(tmp_path)]) == 0
    (tmp_path / "run" / "manifest.json").write_text(json.dumps({"h": PLANTED["Bearer token"]}))
    (tmp_path / "run" / "._logs.jsonl").write_bytes(hygiene.APPLEDOUBLE + bytes(216))
    capsys.readouterr()
    assert hygiene.main(["--root", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "Bearer token" in err and "._logs.jsonl" in err and PLANTED["Bearer token"] not in err


# ---------------------------------------------------------------------------
# sidecars
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rel",
    [
        "._README.md",
        "src/lacuna/._cli.py",
        "artifacts/.DS_Store",
        "__MACOSX/paper/lacuna-v1.tex",
        "docs/Thumbs.db",
        "paper/.AppleDouble/x",
        "a/Icon\r",
    ],
)
def test_residue_is_named(rel):
    assert hygiene.junk_part(rel) is not None
    assert hygiene.sidecar_findings(rel, b"")


@pytest.mark.parametrize("rel", ["src/lacuna/_x.py", "docs/a._b.md", ".gitignore", ".env.example"])
def test_what_is_not_residue_is_left_alone(rel):
    assert hygiene.junk_part(rel) is None and hygiene.sidecar_findings(rel, b"# x\n") == []


def test_an_appledouble_file_under_any_name_is_a_finding():
    assert hygiene.sidecar_findings("artifacts/x.json", hygiene.APPLEDOUBLE + bytes(8))


@needs_git_and_make
def test_a_sidecar_forced_past_the_ignore_file_is_refused(repo):
    shutil.copy(ROOT / ".gitignore", repo / ".gitignore")
    (repo / "._ok.txt").write_bytes(hygiene.APPLEDOUBLE + bytes(216))
    (repo / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")
    _git(repo, "add", "-A")
    assert hygiene.scan_keys_and_sidecars(repo, hygiene.git_files(repo)) == []  # ignored: unseen
    _git(repo, "add", "-f", "._ok.txt", ".DS_Store")
    found = hygiene.check_tree(repo)
    assert len([f for f in found["keys and sidecars"] if "._ok.txt" in f]) == 2  # name, magic
    assert any(".DS_Store" in f for f in found["keys and sidecars"])
    assert {f.split(":")[0] for f in found["slim"] if "ignores it" in f} == {
        "._ok.txt",
        ".DS_Store",
    }


def _docker_pattern_matches(pattern: str, path: str) -> bool:
    """The subset of Docker's rooted ignore patterns used in this repository."""
    pattern = pattern.strip("/")
    out = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    return re.fullmatch(out, path) is not None


def _docker_context_includes(path: str, ignore_text: str) -> bool:
    """Whether Docker's ignore rules include `path`, with parent exclusion honoured."""
    rules = []
    for raw in ignore_text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            negated = line.startswith("!")
            rules.append((line[1:] if negated else line, negated))
    included = False
    parts = path.split("/")
    for end in range(1, len(parts) + 1):
        current = "/".join(parts[:end])
        decision = None
        for pattern, negated in rules:
            if _docker_pattern_matches(pattern, current):
                decision = negated
        if decision is not None:
            included = decision
        if not included:
            return False
    return included


REPRO_CONTEXT = {
    "README.md",
    "artifacts/episodes/confirm/episodes.jsonl",
    "artifacts/hypotheses.json",
    "artifacts/thinning/confirm.json",
    "pyproject.toml",
    "scripts/repro_headline.py",
    "scripts/runner_probe.py",
    "scripts/test_hypotheses.py",
    "scripts/thin_episodes.py",
    "src/lacuna/__init__.py",
    "src/lacuna/_count_validation.py",
    "src/lacuna/envs/__init__.py",
    "src/lacuna/envs/base.py",
    "src/lacuna/envs/infra.py",
    "src/lacuna/envs/infra_tasks.py",
    "src/lacuna/envs/infra_tools.py",
    "src/lacuna/envs/kernel.py",
    "src/lacuna/envs/tasks.py",
    "src/lacuna/envs/tools.py",
    "src/lacuna/estimators/__init__.py",
    "src/lacuna/estimators/baselines.py",
    "src/lacuna/estimators/bounds.py",
    "src/lacuna/estimators/diagnostics.py",
    "src/lacuna/estimators/existence.py",
    "src/lacuna/estimators/latent_class.py",
    "src/lacuna/estimators/loglinear.py",
    "src/lacuna/estimators/stratified.py",
    "src/lacuna/histories.py",
    "src/lacuna/linkage.py",
    "src/lacuna/numerics.py",
    "src/lacuna/public.py",
    "src/lacuna/thinning.py",
    "src/lacuna/uncertainty.py",
    "src/lacuna/witnesses.py",
    "uv.lock",
}


def test_the_ignore_files_and_the_makefile_keep_sidecars_out():
    assert hygiene.ignore_findings(ROOT) == []
    # .dockerignore re-includes src/, so the exclusion has to come after it.
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    assert lines.index("**/._*") > lines.index("!src")


def test_the_root_context_is_the_rigs_and_the_repro_context_is_exact():
    root_rules = [
        line
        for line in (ROOT / ".dockerignore").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert root_rules == [
        "*",
        "!src",
        "!rig/requirements.txt",
        "**/__pycache__",
        "**/*.pyc",
        "**/.DS_Store",
        "**/._*",
    ]

    repro_ignore = (ROOT / "repro" / "Dockerfile.dockerignore").read_text()
    repro_rules = [
        line.strip()
        for line in repro_ignore.splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert "!scripts/**" not in repro_rules
    assert "!artifacts/**" not in repro_rules
    assert "!tests" not in repro_rules and "!tests/**" not in repro_rules
    assert "tests/fixtures/repro/container_reference.json" not in repro_rules
    tracked = hygiene.git_files(ROOT)
    included = {p for p in tracked if _docker_context_includes(p, repro_ignore)}
    assert included == REPRO_CONTEXT
    for path in (
        "artifacts/episodes/confirm/receipt.json",
        "artifacts/episodes/confirm/summary.json",
        "artifacts/thinning/confirm-mnar.json",
        "scripts/study5_verify.py",
        "src/lacuna/cli.py",
        "src/lacuna/estimators/sa_hom.py",
        "tests/fixtures/repro/container_reference.json",
    ):
        assert not _docker_context_includes(path, repro_ignore)


def test_a_tree_without_the_ignore_lines_is_a_finding(tmp_path):
    (tmp_path / ".gitignore").write_text(".venv/\n")
    (tmp_path / "Makefile").write_text("all:\n")
    found = hygiene.ignore_findings(tmp_path)
    assert len(found) == 5, found  # two lines in each ignore file, and the export


@building
def test_a_sidecar_beside_the_source_reaches_neither_the_wheel_nor_the_sdist(tmp_path):
    src = tmp_path / "tree"
    src.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE", ".gitignore"):
        shutil.copy(ROOT / name, src / name)
    shutil.copytree(
        ROOT / "src", src / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info")
    )
    (src / "docs").mkdir()
    shutil.copy(ROOT / "docs" / "GUIDE.md", src / "docs" / "GUIDE.md")
    planted = [src / "src/lacuna/._cli.py", src / "src/lacuna/.DS_Store", src / "docs/._GUIDE.md"]
    for p in planted:
        p.write_bytes(hygiene.APPLEDOUBLE + bytes(216))
    drop = ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")
    env = {k: v for k, v in os.environ.items() if k not in drop}
    out = tmp_path / "dist"
    r = subprocess.run(
        ["uv", "build", "--out-dir", str(out)],
        cwd=src,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert r.returncode == 0, r.stderr
    (wheel,) = out.glob("*.whl")
    (sdist,) = out.glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
    with tarfile.open(sdist) as t:
        names += [m.name for m in t.getmembers()]
    assert any(n.endswith("lacuna/cli.py") for n in names)
    assert [n for n in names if hygiene.junk_part(n)] == []


# ---------------------------------------------------------------------------
# artifacts
# ---------------------------------------------------------------------------

GOOD = b'{"a": 1, "b": [1.5, null]}\n'


@pytest.mark.parametrize(
    ("rel", "data", "says"),
    [
        ("artifacts/x.json", b'{"a": 1, "a": 2}\n', "repeats a key"),
        ("artifacts/x.json", b'{"a": {"b": 1, "b": 1}}\n', "repeats a key"),
        ("artifacts/x.json", b'{"a": NaN}\n', "NaN or Infinity"),
        ("artifacts/x.json", b'{"a": -Infinity}\n', "NaN or Infinity"),
        ("artifacts/x.json", b'{"a": 1}', "newline"),
        ("artifacts/x.json", b'{"a": 1}\r\n', "carriage return"),
        ("artifacts/x.json", b'\xef\xbb\xbf{"a": 1}\n', "byte-order mark"),
        ("artifacts/x.json", b'{"a": "\xff"}\n', "not UTF-8"),
        ("artifacts/x.json", b'{"a": 1,}\n', "does not parse"),
        ("artifacts/x.jsonl", b'{"a": 1}\n{"a": \n', "x.jsonl:2: does not parse"),
        ("artifacts/x.jsonl", b'{"a": 1}\n\n{"a": 2}\n', "x.jsonl:2: empty line"),
        ("artifacts/x.jsonl", b'{"a": 1}\n{"a": 1, "a": 1}\n', "repeats a key"),
    ],
)
def test_a_malformed_artifact_is_a_finding(rel, data, says):
    found = hygiene.artifact_findings(rel, data)
    assert any(says in f for f in found), found


def test_a_well_formed_artifact_passes():
    assert hygiene.artifact_findings("artifacts/x.json", GOOD) == []
    assert hygiene.artifact_findings("artifacts/x.jsonl", GOOD * 3) == []


def test_the_non_finite_allowance_is_exact():
    (known, *_) = sorted(hygiene.NONFINITE_KNOWN)
    assert hygiene.artifact_findings(known, b'{"a": NaN}\n') == []
    assert any("take it off" in f for f in hygiene.artifact_findings(known, GOOD))
    for rel in hygiene.NONFINITE_KNOWN:
        assert (ROOT / rel).is_file(), rel


def test_the_no_newline_allowance_is_exact_and_hash_pinned():
    assert hygiene.NO_NEWLINE_PINNED == {"src/lacuna/envs/tau2_retail/data/db.json"}
    (known, *_) = sorted(hygiene.NO_NEWLINE_PINNED)
    assert hygiene.artifact_findings(known, b'{"a": 1}') == []
    assert any("newline" in f for f in hygiene.artifact_findings("artifacts/x.json", b'{"a": 1}'))
    data = ROOT / known
    provenance = json.loads((data.parent / "provenance.json").read_text())
    assert hashlib.sha256(data.read_bytes()).hexdigest() == provenance["files"]["db.json"]


# ---------------------------------------------------------------------------
# frozen files
# ---------------------------------------------------------------------------


def _manifest() -> dict:
    return json.loads(hygiene.FROZEN_MANIFEST.read_text())


def test_the_manifest_names_every_frozen_path_the_rules_name():
    m = _manifest()
    recorded = set(m["sha256"])
    assert m["closed"] == list(hygiene.FROZEN_CLOSED) and m["open"] == list(hygiene.FROZEN_OPEN)
    for must in (
        "docs/PRE-REGISTRATION.md",
        "docs/PREREG-STUDY5.md",
        "docs/PREREG-STUDY4.md",
        "docs/PREREG-BYPASS.md",
        "docs/PREREG-TRANSFER.md",
        "scripts/study5_lib.py",
        "scripts/study5_posthoc3.py",
        "rig/Dockerfile",
        "rig/compose.yaml",
        "artifacts/study5/runs-sha256.json",
        "artifacts/study5/confirm.json",
    ):
        assert must in recorded, must
    assert all(len(d) == 64 and set(d) <= set("0123456789abcdef") for d in m["sha256"].values())
    assert len(m["recorded_at"]) == 40


def test_a_changed_missing_or_added_frozen_file_is_a_finding(tmp_path):
    files = {
        "docs/PRE-REGISTRATION.md": "the protocol\n",
        "rig/compose.yaml": "services: {}\n",
        "scripts/study5_lib.py": "X = 1\n",
        "artifacts/study5/confirm.json": "{}\n",
        "README.md": "not frozen\n",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    manifest = {"sha256": hygiene.frozen_now(tmp_path, list(files))}
    assert set(manifest["sha256"]) == set(files) - {"README.md"}
    assert hygiene.frozen_findings(tmp_path, list(files), manifest) == []
    assert hygiene.frozen_findings(tmp_path, list(files), {}), "an empty manifest is not a pass"

    (tmp_path / "README.md").write_text("edited\n")
    assert hygiene.frozen_findings(tmp_path, list(files), manifest) == []
    (tmp_path / "docs/PRE-REGISTRATION.md").write_text("the protocol.\n")  # one byte
    (found,) = hygiene.frozen_findings(tmp_path, list(files), manifest)
    assert found == "docs/PRE-REGISTRATION.md: frozen, and its bytes changed"
    (tmp_path / "docs/PRE-REGISTRATION.md").write_text(files["docs/PRE-REGISTRATION.md"])

    (found,) = hygiene.frozen_findings(tmp_path, [f for f in files if "rig/" not in f], manifest)
    assert found.startswith("rig/compose.yaml: frozen, and missing")

    for rel in ("rig/new.py", "docs/PREREG-NEW.md", "artifacts/study5/posthoc9.json"):
        (tmp_path / rel).write_text("x\n")
    found = hygiene.frozen_findings(
        tmp_path, [*files, "rig/new.py", "docs/PREREG-NEW.md"], manifest
    )
    assert sorted(f.split(":")[0] for f in found) == ["docs/PREREG-NEW.md", "rig/new.py"]
    # A new post hoc result beside the sealed ones is allowed; changing a sealed one is not.
    more = [*files, "artifacts/study5/posthoc9.json"]
    assert hygiene.frozen_findings(tmp_path, more, manifest) == []


# ---------------------------------------------------------------------------
# slim release
# ---------------------------------------------------------------------------


def test_what_a_slim_release_may_not_hold_is_a_finding(tmp_path):
    made = {
        "src/a.py": b"x = 1\n",
        "artifacts/rig/runs/s5-s1-000/logs.jsonl": b"{}\n",
        "paper/lacuna-v1.zip": b"PK\x03\x04",
        "artifacts/big.json": b"[" + b"1," * (hygiene.MAX_FILE_BYTES // 2) + b"1]\n",
        "src/lacuna/x.pyc": b"\0\0",
        "docs/photo.png": b"\x89PNG\r\n\x1a\n\0\0",
        "docs/media/banner.png": b"\x89PNG\r\n\x1a\n\0\0",
        ".env": b"KEY=\n",
    }
    for rel, data in made.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    (tmp_path / "link").symlink_to("src/a.py")
    found = hygiene.slim_findings(tmp_path, [*made, "link", "gone.txt"])
    bad = {f.split(":")[0] for f in found}
    assert bad == set(made) - {"src/a.py", "docs/media/banner.png"} | {"link"}, found
    assert hygiene.slim_findings(tmp_path, ["src/a.py", "docs/media/banner.png"]) == []


def test_the_sdist_and_the_wheel_are_configured_to_hold_only_the_package():
    import tomllib

    targets = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["hatch"]["build"][
        "targets"
    ]
    assert targets["wheel"]["packages"] == ["src/lacuna"]
    assert targets["sdist"]["only-include"] == [
        "src/lacuna",
        "docs/GUIDE.md",
        "docs/EXTENSIONS.md",
    ]


# ---------------------------------------------------------------------------
# this tree
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
def test_this_tree_passes_every_check():
    if not (ROOT / ".git").exists():
        pytest.skip("not a checkout: git cannot say what is tracked")
    results = hygiene.check_tree(ROOT)
    assert set(results) == {"keys and sidecars", "artifacts", "frozen", "slim"}
    for name, found in results.items():
        assert found == [], f"{name}:\n" + "\n".join(found)


@pytest.mark.skipif(shutil.which("git") is None, reason="no git on this machine")
def test_the_tree_check_scans_what_it_says_it_scans():
    if not (ROOT / ".git").exists():
        pytest.skip("not a checkout")
    tracked = hygiene.git_files(ROOT)
    assert len(tracked) > 400
    assert len([f for f in tracked if f.endswith((".json", ".jsonl"))]) > 150
    assert set(_manifest()["sha256"]) <= set(tracked)
    assert hygiene.main([]) == 0
