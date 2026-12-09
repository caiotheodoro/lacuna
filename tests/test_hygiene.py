"""Hygiene checks held to planted faults, and this tree held to them.

`make privacy-gate` is a Makefile grep; `scripts/hygiene.py` adds the checks grep cannot
make. Gates are exercised on planted faults: key shapes, a tracked file missing from the
work tree, a name with a space and no git. Planted keys are fragments so this file does
not trip the gate it tests.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_growth_policy as egp  # noqa: E402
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


# keys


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
def test_the_gate_decodes_a_compressed_payload_before_calling_it_private(repo):
    raw = (json.dumps({"k": PLANTED["sk- key"]}, separators=(",", ":")) + "\n").encode()
    (repo / "packed.json").write_text(
        egp.dumps_compressed_exact(raw, egp.JSON_BYTES_SCHEMA, "packed.json")
    )
    r = _gate(repo)
    assert r.returncode != 0
    assert "compressed payload privacy scan" in r.stderr
    assert PLANTED["sk- key"] not in r.stdout + r.stderr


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
    (sealed, known), *rest = hygiene.HOME_PATHS_KNOWN.items()
    assert not rest and sealed.startswith("artifacts/study5/")
    assert hygiene.key_findings(f"{path}\n" * known, sealed) == []
    assert hygiene.key_findings(f"{path}\n" * (known + 1), sealed)
    assert hygiene.key_findings("", sealed), "a stale allowance is a finding too"


def test_a_compressed_payload_cannot_hide_a_key_from_the_hygiene_scan(repo):
    packed = egp.dumps_compressed({"note": PLANTED["GitHub token"]})
    (repo / "packed.json").write_text(packed)
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("packed.json compressed payload" in x and "GitHub token" in x for x in found)
    assert PLANTED["GitHub token"] not in "\n".join(found)


def test_artifact_form_uses_structure_not_a_schema_substring():
    packed = egp.dumps_compressed({"note": "x"})
    hidden = packed.replace(
        '"' + egp.COMPRESSED_SCHEMA + '"',
        '"\\u006c' + egp.COMPRESSED_SCHEMA[1:] + '"',
        1,
    )
    assert any(
        "canonical encoding" in x for x in hygiene.artifact_findings("x.json", hidden.encode())
    )
    nested = egp.canonical({"wrapper": json.loads(packed)})
    assert any(
        "nested or repeated" in x for x in hygiene.artifact_findings("x.json", nested.encode())
    )


def test_a_unicode_escaped_envelope_cannot_hide_a_key_from_the_privacy_scan(repo):
    schema = egp.COMPRESSED_SCHEMA
    packed = egp.dumps_compressed({"note": PLANTED["GitHub token"]})
    hidden = packed.replace('"' + schema + '"', '"\\u006c' + schema[1:] + '"', 1)
    assert hidden != packed
    (repo / "packed.json").write_text(hidden)
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("packed.json compressed payload" in x and "GitHub token" in x for x in found)
    assert PLANTED["GitHub token"] not in "\n".join(found)


def test_a_nested_compressed_payload_is_decoded_for_privacy_even_though_it_is_inadmissible(repo):
    inner = json.loads(egp.dumps_compressed({"note": PLANTED["hf_ token"]}))
    packed = egp.dumps_compressed({"nested": inner})
    (repo / "packed.json").write_text(packed)
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("nested compressed envelope" in x and "hf_ token" in x for x in found)
    assert PLANTED["hf_ token"] not in "\n".join(found)


def test_an_undecodable_compressed_object_is_an_explicit_privacy_opacity_finding(repo):
    broken = json.loads(egp.dumps_compressed({"note": "x"}))
    broken["payload_bytes"] += 1
    (repo / "packed.json").write_text(egp.canonical(broken))
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("cannot be decoded for the privacy scan" in x for x in found)


def test_the_compressed_privacy_scan_fails_closed_at_its_byte_ceiling(repo, monkeypatch):
    (repo / "packed.json").write_text(egp.dumps_compressed({"note": "x"}))
    monkeypatch.setattr(hygiene, "COMPRESSED_PRIVACY_BYTES", 1)
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("byte ceiling" in x and "opacity is not cleared" in x for x in found)


def test_compressed_privacy_scan_fails_closed_at_its_depth_ceiling(repo):
    value = {"note": "x"}
    for _ in range(hygiene.COMPRESSED_PRIVACY_DEPTH + 2):
        value = {"nested": json.loads(egp.dumps_compressed(value))}
    (repo / "packed.json").write_text(egp.dumps_compressed(value))
    found = hygiene.scan_keys_and_sidecars(
        repo, hygiene.git_files(repo, "-co", "--exclude-standard")
    )
    assert any("nesting exceeds depth" in x and "opacity is not cleared" in x for x in found)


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


# sidecars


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


def test_visible_tree_bytes_counts_an_untracked_file_git_sees_and_not_an_ignored_one(repo):
    base = hygiene.visible_tree_bytes(repo)
    (repo / "new-record.json").write_text("{}\n")
    assert hygiene.visible_tree_bytes(repo) == base + 3
    (repo / ".gitignore").write_text("ignored.json\n")
    (repo / "ignored.json").write_text("{}\n")
    # .gitignore itself is visible; the file it ignores is not.
    assert hygiene.visible_tree_bytes(repo) == base + 3 + len("ignored.json\n")


def test_the_ignore_files_and_the_makefile_keep_sidecars_out():
    assert hygiene.ignore_findings(ROOT) == []
    # .dockerignore re-includes src/, so the exclusion has to come after it.
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    assert lines.index("**/._*") > lines.index("!src")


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


# artifacts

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


# frozen files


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


# slim release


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
    assert targets["sdist"]["only-include"] == ["src/lacuna", "docs/GUIDE.md"]


# this tree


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


def test_the_tree_size_owner_package_is_neutral_and_exact(tmp_path, monkeypatch):
    import evidence_growth_policy as egp
    import tree_size_owner_execution as ts

    ev = egp.load_compressed_json((ROOT / ts.EVIDENCE).read_text(), ts.EVIDENCE)
    w = ev["wave15_final"]
    assert ev["chosen"] is None and ev["schema"] == "lacuna-tree-size-owner-evidence/3"
    assert w["headroom_bytes"] == w["limit_bytes"] - w["tree_bytes"]
    w17 = ev["wave17_final"]
    assert w17["headroom_bytes"] == w17["limit_bytes"] - w17["tree_bytes"]
    assert len(ev["rejected_lanes"]) == 5
    assert all(x["positive_bytes"] >= x["net_bytes"] for x in ev["rejected_lanes"])
    assert sum(x["bytes"] for x in ev["carries"]) > w["headroom_bytes"]
    plan = ts.build()
    tree, growth = plan["tree"], plan["growth"]
    assert plan["chosen"] is None
    assert tree["headroom_bytes"] == tree["limit_bytes"] - tree["bytes"]
    assert tree["smallest_observation_record_bytes"] == min(
        x["bytes"] for x in ts.observation_rows(ts.rows(ROOT))
    )
    by_run = {x["run"]: x for x in growth["carries"]}
    assert {x["status"] for x in by_run.values()} <= {"already_in_tree", "not_in_tree"}
    assert sum(x["incremental_bytes"] for x in by_run.values()) == growth["carry_incremental_bytes"]
    for row in by_run.values():
        assert row["headroom_if_carried_alone_bytes"] == (
            tree["headroom_bytes"] - row["incremental_bytes"]
        )
        assert row["fits_alone"] == (row["incremental_bytes"] <= tree["headroom_bytes"])
    assert growth["carry_records_not_in_tree"] == sum(
        x["status"] == "not_in_tree" for x in by_run.values()
    )
    assert growth["carry_evidence_bytes"] == (
        growth["carry_bytes_already_in_tree"] + growth["carry_incremental_bytes"]
    )
    assert growth["total_bytes"] == growth["carry_incremental_bytes"] + growth["pending_bytes"]
    assert growth["headroom_after_it_bytes"] == tree["headroom_bytes"] - growth["total_bytes"]
    for run in (47295978453, 47307839180, 47538098724, 47578773086, 47605493069):
        row = by_run[run]
        data = (ROOT / row["path"]).read_bytes()
        assert row["status"] == "already_in_tree"
        assert len(data) == row["bytes"] and ts.sha256(data) == row["sha256"]
        assert row["incremental_bytes"] == 0
    assert by_run[47605493069]["path"].endswith(
        "53d9d1272003cf27fdcf4bf386584e0c03cab799/47605493069.json"
    )
    # every carry is in the tree now, so no carry line renders in the real plan; the
    # not-in-tree pricing and rendering semantics are unchanged and are checked
    # synthetically here, never against a weakened expectation of the real tree
    untracked = {x["run"]: x for x in ts.carry_states(ROOT, ev, tracked=set())}
    for run in (47578773086, 47605493069):
        assert untracked[run]["status"] == "not_in_tree"
        assert untracked[run]["incremental_bytes"] == untracked[run]["bytes"]
    import copy

    synthetic = copy.deepcopy(plan)
    syn_row = next(x for x in synthetic["growth"]["carries"] if x["run"] == 47605493069)
    syn_row["incremental_bytes"] = syn_row["bytes"]
    assert "carry run 47605493069" in ts.text(synthetic)
    assert "carry run 47605493069" not in ts.text(plan)
    text = ts.text(plan)
    for run, row in by_run.items():
        assert (f"carry run {run}" in text) == bool(row["incremental_bytes"])
    for c in plan["candidates"]:
        assert not c["frozen_intersection"]
        acts = c["actions"]
        assert set(acts) == {
            "remove_with_tombstones",
            "external_substitution",
            "external_substitution_with_expiry",
        }
        costs = [a["metadata_bytes_added"] for a in acts.values()]
        assert costs[0] < costs[1] < costs[2]
        for a in acts.values():
            assert a["net_bytes_freed"] == a["payload_bytes_removed"] - a["metadata_bytes_added"]
            assert a["headroom_after_apply_bytes"] == tree["headroom_bytes"] + a["net_bytes_freed"]
            assert a["headroom_after_growth_bytes"] == (
                a["headroom_after_apply_bytes"] - growth["total_bytes"]
            )
    assert all(x["files_removed"] == x["content_bytes_removed"] == 0 for x in plan["limit_options"])
    assert ts.self_test() == [
        "limit edit is exact",
        "an owner-unread entry is refused",
        "an exact grant applies and a withdrawal revokes it",
        "expiry and external metadata costs are positive and ordered",
    ]
    rollback = ts.rollback_command(ts.ROOT, "floor-report")
    assert rollback.startswith(
        "git restore --source=HEAD --staged --worktree -- artifacts/floor/report.json && rm -- "
    )
    assert "artifacts/evidence-tombstones/" in rollback
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/DECISIONS.md").write_text(
        "**D999. x.**\n"
        + ts.owner_grant_text(
            "external:floor-report", "owner", ("urn:x:{sha256}", "later")
        )
        + "\n"
    )
    for external, expiry in ((False, None), (True, None), (True, "later")):
        obj, data, _, _ = ts.one_metadata(
            ROOT, "artifacts/floor/report.json", 999, "urn:x:{sha256}", expiry, external
        )
        where = egp.tombstone_name("artifacts/floor/report.json")
        assert data == egp.canonical(obj).encode()
        assert not egp.tombstone_findings(json.loads(data), where, tmp_path)
    monkeypatch.setattr(
        ts,
        "carry_states",
        lambda root, ev, tracked=None: [{"run": 1, "status": "path_present_with_other_bytes"}],
    )
    with pytest.raises(ts.Refused, match="other bytes"):
        ts.build()


def test_carry_byte_pricing_refuses_ambiguity_and_untracked_namesakes(tmp_path):
    import tree_size_owner_execution as ts

    rel = f"artifacts/release/observations/{'a' * 40}/12345678901.json"
    payload = b'{"observed":1}\n'
    row = {
        "bytes": len(payload), "path": rel, "release_commit": "a" * 40,
        "run": 12345678901, "sha256": ts.sha256(payload),
    }  # fmt: skip
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    ev = {"carries": [row]}
    (state,) = ts.carry_states(tmp_path, ev, {rel})
    assert (state["status"], state["incremental_bytes"]) == ("already_in_tree", 0)
    (state,) = ts.carry_states(tmp_path, ev, set())
    assert (state["status"], state["incremental_bytes"]) == ("not_in_tree", len(payload))
    target.write_bytes(b"other\n")
    with pytest.raises(ts.Refused, match="tracked with other bytes"):
        ts.carry_states(tmp_path, ev, {rel})
    target.write_bytes(payload)
    other = tmp_path / f"artifacts/release/observations/{'b' * 40}/12345678901.json"
    other.parent.mkdir(parents=True)
    other.write_bytes(payload)
    with pytest.raises(ts.Refused, match="2 tracked observation paths"):
        ts.carry_states(tmp_path, ev, {rel, str(other.relative_to(tmp_path))})
    other.unlink()
    target.unlink()
    other.write_bytes(payload)
    with pytest.raises(ts.Refused, match="not the foretold"):
        ts.carry_states(tmp_path, ev, {str(other.relative_to(tmp_path))})
    other.unlink()
    bad = dict(row, path=rel.replace("a" * 40, "b" * 40))
    with pytest.raises(ts.Refused, match="release commit disagree"):
        ts.carry_states(tmp_path, {"carries": [bad]}, set())


def test_tree_cap_integration_gate_is_exact_and_matches_this_tree():
    import tree_size_owner_execution as ts

    report = ts.integration_report()
    assert report["schema"] == "lacuna-tree-cap-integration-check/1"
    assert report["chosen"] is None
    assert report["headroom_after_growth_bytes"] == (
        report["headroom_bytes"] - report["owed_growth_bytes"]
    )
    assert report["overflow_bytes"] == max(0, -report["headroom_after_growth_bytes"])
    if report["headroom_after_growth_bytes"] >= 0:
        assert report["verdict"] == "within_cap_after_growth"
        assert ts.main(["--integration-check"]) == 0
    else:
        assert report["verdict"] == "refused_cap_unchanged"
        assert report["owed_growth_bytes"] > report["headroom_bytes"]
        assert ts.main(["--integration-check"]) == 3
    assert "never" in report["owner_gate"] and "owner" in report["owner_gate"]
    assert report["owner_packet"].endswith("--owner-packet")
    move = report["smallest_sufficient_cap_move_bytes"]
    assert move is not None and move >= (report["tree_bytes"] + report["owed_growth_bytes"])
    first = report["sufficient_without_cap_move"][0]
    assert first["remove_with_tombstones"]["suffices"] is True
    for row in report["sufficient_without_cap_move"]:
        for key in ("remove_with_tombstones", "external_substitution_with_expiry"):
            assert row[key]["headroom_after_growth_bytes"] == (
                report["headroom_bytes"] + row[key]["net_bytes_freed"] - report["owed_growth_bytes"]
            )


def test_tree_cap_subset_menu_exactness_and_dominance():
    import tree_size_owner_execution as ts

    plan = ts.build()
    menu = ts.subset_menu(ts.ROOT, plan)
    by_id = {c["id"]: set(c["paths"]) for c in plan["candidates"]}
    assert by_id["episodes-jsonl"] < by_id["episodes-all"]
    for row in menu["sufficient_without_cap_move"]:
        ids = row["candidates"]
        assert not ("episodes-jsonl" in ids and "episodes-all" in ids)
        union = sorted(set().union(*(by_id[x] for x in ids)))
        assert row["files"] == len(union)
        assert row["payload_bytes"] == sum(
            r["bytes"] for r in ts.rows(ts.ROOT) if r["path"] in set(union)
        )
        for key in row:
            if key.endswith("tombstones") or key.endswith("expiry"):
                assert row[key]["net_bytes_freed"] < row["payload_bytes"]
    losses = [x["payload_bytes"] for x in menu["sufficient_without_cap_move"]]
    assert losses == sorted(losses)
    assert menu["overflow_bytes"] == max(0, menu["growth_bytes"] - menu["headroom_bytes"])
    singles = [x for x in menu["sufficient_without_cap_move"] if len(x["candidates"]) == 1]
    assert singles, "no single candidate suffices: the menu would be incomplete"
    text = ts.text(dict(plan, owner_menu=menu))
    assert "smallest sufficient cap move" in text and "nothing is chosen" in text


def test_bytecap_compression_packet_is_neutral_and_exact(tmp_path, monkeypatch):
    import tree_size_owner_execution as ts

    target = tmp_path / "tests/fixtures/ci/x.json"
    target.parent.mkdir(parents=True)
    raw = (json.dumps({"a": "x" * 2000}, indent=1) + "\n").encode()
    target.write_bytes(raw)
    row = ts.compression_file_row(tmp_path, "tests/fixtures/ci/x.json")
    assert row["payload_preserved"] == "byte_for_byte"
    assert row["class"] == "process_evidence"
    assert ts.compression_class("tests/fixtures/paper/bibliography.json") == "process_evidence"
    assert ts.compression_class("artifacts/dataset_tests/profile.json") == "process_evidence"
    assert ts.compression_class("artifacts/floor/report.json") == (
        "owner_gated_scientific_or_release_evidence"
    )
    assert ts.compression_class("tests/fixtures/repro/x.json") == (
        "owner_gated_scientific_or_release_evidence"
    )
    assert ts.compression_class("tests/fixtures/repro/study5_dependence2_repeat.json") == (
        "owner_gated_scientific_or_release_evidence"
    )
    mislabeled = row | {
        "path": "tests/fixtures/repro/x.json",
        "class": "process_evidence",
    }
    assert list(ts.compression_class_totals([mislabeled])) == [
        "owner_gated_scientific_or_release_evidence"
    ]
    assert row["plain_bytes"] == len(raw)
    assert row["compressed_envelope_bytes"] < len(raw)
    assert row["net_bytes_freed_before_registration"] == (
        row["plain_bytes"] - row["compressed_envelope_bytes"]
    )
    scan = {
        "schema": "lacuna-exact-byte-compression-scan/3",
        "rows_are_disjoint": True,
        "rows": [row],
        "invalid_files": [],
        "invalid_class_totals": {},
        "positive_and_invalid_rows_disjoint": True,
        "net_bytes_freed_before_registration": row["net_bytes_freed_before_registration"],
        "payload_preservation": "every row round-trips to the exact input bytes",
    }
    monkeypatch.setattr(ts, "compression_scan", lambda root=ts.ROOT: scan)
    packet = ts.compression_packet()
    assert packet["schema"] == "lacuna-bytecap-compression-owner-packet/4"
    assert packet["chosen"] is None
    assert all(option["chosen"] is False for option in packet["owner_options"])
    compression = packet["exact_byte_compression"]
    freed = scan["net_bytes_freed_before_registration"]
    assert compression["metadata_bytes_added"] == compression["content_bytes_removed"] == 0
    assert compression["process_batch"]["gross_bytes_before_required_costs"] == freed
    batch = compression["process_batch"]
    pre_rows = [[row["path"], row["plain_bytes"], row["payload_sha256"]]]
    post_rows = [[row["path"], row["compressed_envelope_bytes"], row["envelope_sha256"]]]
    assert batch["preimage_plan_sha256"] == ts.sha256(egp.canonical(pre_rows).encode())
    assert batch["postimage_plan_sha256"] == ts.sha256(egp.canonical(post_rows).encode())
    assert compression["bankable_net_bytes_freed_now"] == 0
    assert compression["net_bytes_freed_after_required_costs_bytes"] is None
    assert compression[
        "headroom_upper_bound_after_process_compression_before_required_costs_bytes"
    ] == (packet["tree"]["headroom_bytes"] + freed)
    assert compression["registration_cost_bytes"] is None
    boundary = compression["net_cost_boundary"]
    assert boundary["schema"] == "lacuna-compression-net-cost-boundary/1"
    assert boundary["tree_bytes_changed_by_scan_or_packet"] == 0
    assert boundary["tree_files_rewritten_compressed_or_applied_now"] == 0
    assert boundary["tree_bytes_rewritten_compressed_or_applied_now"] == 0
    assert boundary["bankable_net_bytes_freed_now"] == 0
    assert boundary["net_bytes_freed_after_required_costs_bytes"] is None
    assert boundary["process_positive_gross_upper_bound_before_required_costs_bytes"] == freed
    assert {x["item"] for x in boundary["required_costs_unpriced"]} == {
        "owner_decision_log_bytes",
        "migration_registration_bytes",
        "reader_migration_bytes",
        "writer_migration_bytes",
        "fixedpoint_migration_bytes",
        "validation_bytes",
    }
    assert all(x["bytes"] is None for x in boundary["required_costs_unpriced"])
    admission = boundary["exact_json_admission_boundary"]
    assert admission["invalid_gross_bytes_before_required_costs"] == 0
    assert admission["invalid_bankable_net_bytes_freed_now"] == 0
    assert admission["exact_json_refusal_is_integrity_defect"] is False
    assert admission["artifact_form_gate_decides_underlying_integrity"] is True
    owner_boundary = boundary["owner_path_apply_boundary"]
    assert owner_boundary["owner_paths_rewritten_compressed_or_applied"] == 0
    assert owner_boundary["owner_paths_rewritten_compressed_or_applied_bytes"] == 0
    assert "never rewrites" in owner_boundary["rule"]
    assert "compressed or applied representations" in owner_boundary["rule"]
    pre = compression["preconditions"]
    assert pre["preimage_plan"]["status"] == "exact_in_memory_unregistered"
    assert pre["fixedpoint_migration"]["status"] == "unmet_not_rehearsed"
    assert pre["owner_entry"]["status"] == "absent"
    gate = pre["apply_gate"]
    assert gate["apply_permitted_now"] is False
    assert gate["first_unmet_stage"] == "preimage_plan"
    assert gate["unmet_stages"] == list(ts.COMPRESSION_PRECONDITION_ORDER)
    assert gate["owner_entry_necessary_not_sufficient"] is True
    assert "forbidden_even_if" in gate["owner_path_apply"]
    assert "representation-ambiguous" in pre["fixedpoint_migration"]["reason"]
    assert "never counts as in-tree evidence" in " ".join(packet["boundaries"])
    assert "repro rows are never pooled into process-only" in " ".join(packet["boundaries"])
    repair = compression["separate_process_representation_repair"]
    assert repair["schema"] == "lacuna-process-representation-repair-summary/1"
    assert repair["choice"] == ts.PROCESS_REPAIR_CHOICE
    assert repair["paths"] == list(ts.PROCESS_REPAIR_PATHS)
    assert repair["not_the_owner_compression_choice"] is True
    assert repair["owner_path_chosen_adopted_or_applied"] is False
    assert repair["scientific_or_release_rows_touched"] == 0
    assert repair["decision_preimage_plan_sha256"] == ts.PROCESS_REPAIR_PREIMAGE_PLAN_SHA256
    assert repair["decision_postimage_plan_sha256"] == ts.PROCESS_REPAIR_POSTIMAGE_PLAN_SHA256
    state = ts.process_repair_state()
    assert state["findings"] == []
    assert state["preimage_plan_sha256"] == ts.PROCESS_REPAIR_PREIMAGE_PLAN_SHA256
    assert state["postimage_plan_sha256"] == ts.PROCESS_REPAIR_POSTIMAGE_PLAN_SHA256
    compression_option = next(
        x for x in packet["owner_options"] if x["name"] == ts.COMPRESSION_PROCESS_CHOICE
    )
    assert compression_option["scientific_evidence_deleted"] is False
    assert compression_option["external_evidence_created"] is False
    assert (
        compression_option["owner_entry"]["required_terms"] == pre["owner_entry"]["required_terms"]
    )
    science_option = next(
        x for x in packet["owner_options"] if x["name"] == ts.COMPRESSION_SCIENCE_CHOICE
    )
    assert science_option["stored_representation_hash_pins_must_migrate"] is True
    assert packet["dependency_order"]["cross_option"][-1] == "integration_last"


def test_process_repair_write_is_not_recallable_or_owner_apply_machinery():
    import tree_size_owner_execution as ts

    with pytest.raises(ts.Refused, match="decision 352"):
        ts.write_process_repair(ts.ROOT, decision=351)
    with pytest.raises(ts.Refused, match="already compressed"):
        ts.write_process_repair(ts.ROOT, decision=352)
    packet = ts.owner_packet()
    compression = packet["families"]["exact_byte_compression"]
    assert compression["status"] == "priced_only_no_apply_machinery"
    assert compression["apply_machinery_exists"] is False
    assert packet["applied"] is False and packet["chosen"] is None


def test_bytecap_compression_scan_nonfinite_boundary_is_exact_and_zero(tmp_path, monkeypatch):
    import tree_size_owner_execution as ts

    rel = "artifacts/robustness/study4-adversary-s4-qwen-bypass.json"
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    raw = ('{"a": NaN, "padding": "' + "x" * 500 + '"}\n').encode()
    target.write_bytes(raw)
    packed_rel = "tests/fixtures/ci/packed.json"
    plain = (json.dumps({"a": "x" * 500}, indent=1) + "\n").encode()
    packed = egp.dumps_compressed_exact(plain, egp.JSON_BYTES_SCHEMA, packed_rel).encode()
    packed_target = tmp_path / packed_rel
    packed_target.parent.mkdir(parents=True)
    packed_target.write_bytes(packed)
    monkeypatch.setattr(
        ts,
        "rows",
        lambda root: [
            {"path": rel, "bytes": len(raw)},
            {"path": packed_rel, "bytes": len(packed)},
        ],
    )
    monkeypatch.setattr(ts, "frozen", lambda root: set())
    scan = ts.compression_scan(tmp_path)
    assert scan["schema"] == "lacuna-exact-byte-compression-scan/3"
    assert scan["positive_files"] == 0 and scan["rows"] == []
    assert scan["plain_bytes"] == scan["compressed_envelope_bytes"] == 0
    assert scan["net_bytes_freed_before_registration"] == 0
    assert scan["invalid_files_plain_bytes"] == len(raw)
    assert scan["invalid_files_gross_bytes_before_required_costs"] == 0
    assert scan["invalid_files_bankable_net_bytes_freed_now"] == 0
    assert scan["positive_and_invalid_rows_disjoint"] is True
    assert scan["already_compressed_files"] == 1
    assert scan["already_compressed_payload_bytes"] == len(plain)
    assert scan["already_compressed_stored_bytes"] == len(packed)
    assert scan["already_compressed_bytes_not_spent"] == len(plain) - len(packed)
    already = scan["already_compressed_class_totals"]["process_evidence"]
    assert already["files"] == 1 and already["bytes_not_spent"] > 0
    assert scan["already_compressed_decision_totals"]["unregistered"]["files"] == 1
    assert scan["already_compressed_invalid_files"] == []
    assert scan["nested_or_repeated_envelope_files_excluded"] == 0
    totals = scan["invalid_class_totals"]["owner_gated_scientific_or_release_evidence"]
    assert totals["files"] == 1 and totals["plain_bytes"] == len(raw)
    assert totals["gross_bytes_before_required_costs"] == 0
    assert totals["bankable_net_bytes_freed_now"] == totals["tree_bytes_changed"] == 0
    assert totals["nonstandard_json_number_files"] == 1
    (invalid,) = scan["invalid_files"]
    assert invalid["path"] == rel
    assert invalid["plain_bytes"] == len(raw)
    assert invalid["nonstandard_json_number"] == "NaN"
    assert invalid["exact_json_admission"] == "refused"
    assert invalid["class"] == "owner_gated_scientific_or_release_evidence"
    assert invalid["owner_gated"] is True
    assert invalid["known_nonfinite_result_exception"] is True
    assert invalid["gross_bytes_before_required_costs"] == 0
    assert invalid["bankable_net_bytes_freed_now"] == 0
    assert invalid["tree_bytes_changed"] == 0
    empty = ts.compression_batch([])
    boundary = ts.compression_cost_boundary(scan, empty, empty)
    admission = boundary["exact_json_admission_boundary"]
    assert admission["invalid_files"] == 1
    assert admission["invalid_plain_bytes"] == len(raw)
    assert admission["nonstandard_json_number_files"] == [rel]
    assert admission["known_nonfinite_result_exception_files"] == [rel]
    assert admission["frozen_or_sealed_files_excluded_before_admission"] == 0
    assert admission["owner_gated_invalid_files"] == [rel]
    assert admission["invalid_class_totals"] == scan["invalid_class_totals"]
    assert admission["invalid_gross_bytes_before_required_costs"] == 0
    assert admission["invalid_bankable_net_bytes_freed_now"] == 0


def test_bytecap_owner_packet_is_neutral_exact_and_guarded(monkeypatch):
    import copy

    import tree_size_owner_execution as ts

    scan = {
        "schema": "lacuna-exact-byte-compression-scan/3",
        "rows_are_disjoint": True,
        "rows": [],
        "invalid_files": [],
        "invalid_class_totals": {},
        "positive_and_invalid_rows_disjoint": True,
        "net_bytes_freed_before_registration": 0,
    }
    monkeypatch.setattr(ts, "compression_scan", lambda root=ts.ROOT: scan)
    packet = ts.owner_packet()
    assert ts.owner_packet_findings(packet) == []
    assert (packet["chosen"], packet["applied"]) == (None, False)
    assert "not read or adopted" in packet["not_a_resolution"]
    assert set(packet["families"]) == {
        "exact_byte_compression",
        "removal_with_tombstones",
        "external_substitution_with_expiry",
        "cap_move",
    }
    comp = packet["families"]["exact_byte_compression"]
    assert comp["status"] == "priced_only_no_apply_machinery"
    assert comp["apply_machinery_exists"] is False and comp["unmet_preconditions"]
    assert comp["executable_headroom_relief_bytes"] == 0
    assert "theoretical scan only" in comp["priced_scope"]
    scope = packet["candidate_scope_boundary"]
    assert "not permanently sealed non-candidates" in scope and "not mere cache" in scope
    assert comp["unmet_preconditions"]["owner_entry"]["status"] == "absent"
    assert comp["unmet_preconditions"]["apply_gate"]["apply_permitted_now"] is False
    assert comp["owner_entry"]["required_choice"] == ts.COMPRESSION_PROCESS_CHOICE
    assert "stored envelope hash changes" in " ".join(comp["consequences"])
    assert packet["cross_option_dependency_order"][-1] == "integration_last"
    repair = packet["lawful_process_representation_relief"]
    assert repair["choice"] == ts.PROCESS_REPAIR_CHOICE
    assert repair["owner_path_chosen_adopted_or_applied"] is False
    assert repair["scientific_or_release_rows_touched"] == 0
    priced_scope = packet["frozen_scientific_exclusions"]["priced_candidate_scope"]
    assert all(priced_scope[x] for x in ("floor-report", "robustness-json", "repro-fixtures-json"))
    assert "never permission" in packet["frozen_scientific_exclusions"]["candidate_scope_rule"]
    clarity = packet["candidate_scope_clarity"]
    assert clarity["no_candidate_is_frozen_or_sealed"] is True
    assert "owner-removable evidence" in clarity["meaning"]
    rows = packet["pricing"]["externalization_and_removal_accounting"]
    scope = {x["id"]: x["consequence"] for x in rows}
    assert scope["floor-report"] == "recomputable; not frozen/sealed"
    assert scope["robustness-json"] == "recomputable; not frozen/sealed"
    assert scope["repro-fixtures-json"].startswith("mixed:")
    ctl = packet["byte_governance_controls"]
    assert ctl["schema"] == "lacuna-bytecap-governance-controls/1"
    assert ctl["adopts_or_applies_nothing"] is True
    size = {r["path"]: r["bytes"] for r in ts.rows(ts.ROOT)}
    cands = {c[0]: {r for r in size if ts.match(c, r)} for c in ts.CANDIDATES}
    got = {
        tuple(x["candidates"]): (x["shared_files"], x["shared_payload_bytes"])
        for x in ctl["candidate_overlap_pairs"]
    }
    expect = {
        (a, b): (len(s), sum(size[p] for p in s))
        for i, a in enumerate(sorted(cands))
        for b in sorted(cands)[i + 1 :]
        for s in [sorted(cands[a] & cands[b])]
    }
    assert got == expect
    broken = copy.deepcopy(packet)
    broken["families"]["exact_byte_compression"]["unmet_preconditions"] = []
    assert "compression preconditions" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    broken["families"]["exact_byte_compression"]["executable_headroom_relief_bytes"] = 1
    assert "compression relief" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    del broken["candidate_scope_boundary"]
    assert "candidate scope" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    broken["pricing"]["exact_byte_compression"]["bankable_net_bytes_freed_now"] = 1
    assert "compression gross banked" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    broken["pricing"]["exact_byte_compression"]["already_compressed_representation_accounting"][
        "bytes_not_spent"
    ] += 1
    assert "compressed representation accounting" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    compression_boundary = broken["pricing"]["exact_byte_compression"]["net_cost_boundary"]
    compression_boundary["tree_bytes_changed_by_scan_or_packet"] = 1
    assert "compression apply boundary" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    compression_boundary = broken["pricing"]["exact_byte_compression"]["net_cost_boundary"]
    compression_boundary["net_bytes_freed_after_required_costs_bytes"] = 1
    assert "compression net boundary" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    compression_boundary = broken["pricing"]["exact_byte_compression"]["net_cost_boundary"]
    compression_boundary["exact_json_admission_boundary"][
        "exact_json_refusal_is_integrity_defect"
    ] = True
    assert "compression invalid boundary" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    compression_boundary = broken["pricing"]["exact_byte_compression"]["net_cost_boundary"]
    compression_boundary["owner_path_apply_boundary"][
        "owner_paths_rewritten_compressed_or_applied"
    ] = 1
    assert "compression owner path apply" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    broken["pricing"]["exact_byte_compression"]["gross_bytes_before_required_costs"] = 1
    assert "compression classes overlap" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    pre = broken["families"]["exact_byte_compression"]["unmet_preconditions"]
    pre["apply_gate"]["apply_permitted_now"] = True
    assert "compression apply gate" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    boundary = broken["pricing"]["exact_byte_compression"]["net_cost_boundary"]
    boundary["exact_json_admission_boundary"]["positive_and_invalid_rows_disjoint"] = False
    assert "compression invalid boundary" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    pair = broken["byte_governance_controls"]["candidate_overlap_pairs"][0]
    pair["shared_payload_bytes"] = 10**12
    assert "overlap incoherent" in ts.owner_packet_findings(broken)
    broken = copy.deepcopy(packet)
    row = broken["integration_guard"]["sufficient_without_cap_move"][0]
    row["payload_cascade"][-1]["union_payload_bytes_so_far"] += 1
    assert "cascade incoherent" in ts.owner_packet_findings(broken)


def test_tree_cap_guard_prices_undeclared_pending(tmp_path, monkeypatch):
    import tree_size_owner_execution as ts

    f = tmp_path / "x"
    f.write_bytes(b"x")
    p = (str(f),)
    assert ts.build(pending=p)["growth"]["undeclared_bytes"] == 1
    assert ts.build(pending=p, essential=p)["growth"]["undeclared_bytes"] == 0
    assert ts.declared_input("d", ("d/",)) and not ts.declared_input("dx", ("d",))
    monkeypatch.setattr(
        ts, "integration_report", lambda *a, **k: {"verdict": "refused_undeclared_growth"}
    )
    assert ts.main(["--integration-check"]) == 4


def test_owner_authorization_reads_only_active_exact_machine_grants(tmp_path):
    import tree_size_owner_execution as ts

    log = tmp_path / "docs/DECISIONS.md"
    log.parent.mkdir()
    grant = ts.owner_grant_text("65000000", "owner")
    log.write_text(
        "**D5. x.** the owner has not read it.\n" + grant + "\n\n"
        "**D7. y.** The owner decided 65000000.\n\n"
        "**D9. z.**\n" + grant + "\n"
    )
    assert ts.owner_authorization(tmp_path, "65000000") == 9
    assert ts.owner_authorization(tmp_path, "68000000") is None
    with log.open("a") as f:
        f.write("\n**D10. x.**\nowner-apply-withdrawal: D9\n")
    assert ts.owner_authorization(tmp_path, "65000000") is None
    terms = ["a" * 64, "b" * 64]
    batch = {"preimage_plan_sha256": terms[0], "postimage_plan_sha256": terms[1]}
    log.write_text(
        "**D6. x.**\n"
        + ts.owner_grant_text(ts.COMPRESSION_PROCESS_CHOICE, "owner", terms)
        + "\n"
    )
    pre = ts.compression_preconditions(tmp_path, batch)
    assert pre["owner_entry"]["status"] == "present_active_exact_machine_grant"
    assert pre["apply_gate"]["apply_permitted_now"] is False
    assert pre["apply_gate"]["owner_entry_necessary_not_sufficient"] is True
    log.write_text(
        "**D6. x.**\n"
        + ts.owner_grant_text(ts.COMPRESSION_PROCESS_CHOICE, "owner", terms[:1])
        + "\n"
    )
    assert ts.compression_preconditions(tmp_path, batch)["owner_entry"]["status"] == "absent"


def test_cap_movement_audit_detects_ownerless_and_authorized_moves(tmp_path):
    import tree_size_owner_execution as ts

    def run(*args):
        subprocess.run(list(args), cwd=tmp_path, check=True, stdout=subprocess.DEVNULL)

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "docs").mkdir()
    hy = tmp_path / "scripts/hygiene.py"
    hy.write_text("MAX_TREE_BYTES = 64_000_000\n")
    (tmp_path / "docs/DECISIONS.md").write_text("")
    run("git", "add", "-A")
    run("git", "-c", "user.name=r", "-c", "user.email=r@x.invalid", "commit", "-qm", "base")
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tmp_path).decode().strip()
    clean = ts.audit_movement(tmp_path, base)
    assert clean["verdict"] == "clean" and clean["movements"] == []
    hy.write_text("MAX_TREE_BYTES = 65_000_000\n")
    run("git", "add", "-A")
    run("git", "-c", "user.name=r", "-c", "user.email=r@x.invalid", "commit", "-qm", "move")
    found = ts.audit_movement(tmp_path, base)
    assert found["verdict"] == "unauthorized_movement"
    (move,) = found["unauthorized"]
    assert move["kind"] == "cap_move"
    assert (move["from_bytes"], move["to_bytes"]) == (64_000_000, 65_000_000)
    (tmp_path / "docs/DECISIONS.md").write_text(
        "**D9. x.**\n" + ts.owner_grant_text("65000000", "owner") + "\n"
    )
    authorized = ts.audit_movement(tmp_path, base)
    assert authorized["verdict"] == "owner_authorized"
    assert authorized["movements"][0]["authorizing_decision"] == 9
