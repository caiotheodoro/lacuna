"""The toolchain in the paper's build record (paper/build_manifest.py; D169).

paper/lacuna-v1.build.json names the tectonic that built the recorded PDF and the bundles
in its cache. It is a record and never a condition: these tests hold that a toolchain
alone neither fails the check nor rewrites the manifest of an unchanged build, and that a
manifest written before D169 is still the record of its PDF. No test here runs the real
tectonic: a stand-in script answers for it (shutil.which("sh") is the skip where there is
no shell).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "paper" / "lacuna-v1.build.json"
HEX64 = re.compile(r"[0-9a-f]{64}")

_spec = importlib.util.spec_from_file_location("bm_tool", ROOT / "paper" / "build_manifest.py")
bm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bm)


def _tools(version="0.15.0", digest="a" * 64, sha="b" * 64, platform="Linux x86_64"):
    return {
        "about": bm.TOOLCHAIN_ABOUT,
        "tectonic": {"version": version, "sha256": sha, "platform": platform},
        "bundles": [
            {
                "url": "https://example.invalid/default_bundle_v33.tar",
                "digest": digest,
                "resolved": None,
            }
        ],
    }


def _paper(tmp_path: Path, pdf: bytes = b"%PDF built") -> Path:
    for rel in ("lacuna-v1.tex", "refs.bib", "tables/a.tex", "figures/f.pdf"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text(f"\\input{{tables/a}} \\includegraphics{{figures/f}} {rel}")
    (tmp_path / "lacuna-v1.pdf").write_bytes(pdf)
    return tmp_path


def _cache(tmp_path: Path) -> Path:
    cache = tmp_path / "cache"
    (cache / "urls").mkdir(parents=True)
    (cache / "redirects").mkdir()
    name = "https,58,,47,,47,relay.example.invalid,47,default_bundle_v33.tar"
    (cache / "urls" / name).write_text("c" * 64 + "\n")
    (cache / "redirects" / ("c" * 64 + ".txt")).write_text("https://data.example.invalid/tl.tar")
    return cache


# --- the committed record -------------------------------------------------------


def test_the_committed_manifest_names_its_toolchain():
    tools = json.loads(MANIFEST.read_text())["toolchain"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", tools["tectonic"]["version"])
    assert HEX64.fullmatch(tools["tectonic"]["sha256"])
    assert tools["tectonic"]["platform"]
    assert tools["bundles"], "no bundle is recorded"
    for bundle in tools["bundles"]:
        assert bundle["url"].startswith("https://")
        assert HEX64.fullmatch(bundle["digest"])


def test_the_committed_manifest_holds_no_path_of_a_machine():
    """The cache's place is asked of tectonic and not written down."""
    text = MANIFEST.read_text()
    assert not re.search(r"/home/|/Users/|/root/|\.cache|\\\\Users", text)


# --- reading a toolchain --------------------------------------------------------


def test_the_bundles_are_read_from_the_cache(tmp_path):
    assert bm.cached_bundles(_cache(tmp_path)) == [
        {
            "url": "https://relay.example.invalid/default_bundle_v33.tar",
            "digest": "c" * 64,
            "resolved": "https://data.example.invalid/tl.tar",
        }
    ]
    assert bm.cached_bundles(tmp_path / "no such cache") == []


def test_a_stand_in_for_the_tool_is_read_as_the_tool_is(tmp_path):
    if not shutil.which("sh"):
        pytest.skip("no sh to run a stand-in for tectonic")
    cache = _cache(tmp_path)
    exe = tmp_path / "tectonic"
    exe.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then printf "tectonic 0.15.0Tectonic 0.15.0\\n"; exit 0; fi\n'
        f'if [ "$1" = "-X" ]; then echo note >&2; echo "{cache}"; exit 0; fi\n'
        "exit 2\n"
    )
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    tools = bm.toolchain(str(exe))
    assert tools["tectonic"]["version"] == "0.15.0"
    assert tools["tectonic"]["sha256"] == bm.sha256(exe)
    assert [b["digest"] for b in tools["bundles"]] == ["c" * 64]
    assert str(tmp_path) not in json.dumps(tools)


def test_no_tool_is_no_toolchain(monkeypatch):
    monkeypatch.setattr(bm.shutil, "which", lambda name: None)
    assert bm.toolchain() is None


def test_differences_name_the_version_the_executable_and_the_bundle():
    same = bm.toolchain_differences(_tools(), _tools())
    assert same == []
    assert bm.toolchain_differences(None, _tools()) == []
    assert bm.toolchain_differences(_tools(), None) == []
    (line,) = bm.toolchain_differences(_tools(), _tools(version="0.16.1", sha="d" * 64))
    assert "0.16.1 here, 0.15.0 recorded" in line
    (line,) = bm.toolchain_differences(_tools(), _tools(sha="d" * 64, platform="Darwin arm64"))
    assert "Darwin arm64" in line and "Linux x86_64" in line
    (line,) = bm.toolchain_differences(_tools(), _tools(digest="e" * 64))
    assert "eeeeeeeeeeee" in line and "aaaaaaaaaaaa" in line


# --- a record, not a condition --------------------------------------------------


def test_a_manifest_from_before_the_toolchain_is_still_the_record_of_its_pdf(tmp_path):
    paper = _paper(tmp_path)
    bm.write(paper, epoch=7, tools=None)
    old = json.loads((paper / "lacuna-v1.build.json").read_text())
    del old["toolchain"]  # as every manifest before D169 was
    (paper / "lacuna-v1.build.json").write_text(json.dumps(old, indent=1) + "\n")
    assert bm.problems(paper, tools=_tools()) == []
    assert bm.recorded_epoch(paper) == 7


def test_the_first_build_since_adds_the_toolchain_and_nothing_else(tmp_path):
    paper = _paper(tmp_path)
    bm.write(paper, epoch=7, tools=None)
    before = json.loads((paper / "lacuna-v1.build.json").read_text())
    assert before["toolchain"] is None
    bm.write(paper, epoch=7, tools=_tools())
    after = json.loads((paper / "lacuna-v1.build.json").read_text())
    assert after.pop("toolchain") == _tools()
    before.pop("toolchain")
    assert after == before


def test_another_toolchain_that_builds_the_recorded_pdf_leaves_the_manifest_alone(tmp_path, capsys):
    paper = _paper(tmp_path)
    out = bm.write(paper, epoch=7, tools=_tools())
    recorded = out.read_bytes()
    other = _tools(version="0.16.1", sha="d" * 64, digest="e" * 64)
    assert bm.problems(paper, tools=other) == []
    assert bm.write(paper, epoch=7, tools=other).read_bytes() == recorded
    assert "0.16.1 here, 0.15.0 recorded" in capsys.readouterr().err
    assert bm.write(paper, epoch=7, tools=None).read_bytes() == recorded


def test_a_build_of_another_pdf_records_the_toolchain_that_made_it(tmp_path):
    paper = _paper(tmp_path)
    bm.write(paper, epoch=7, tools=_tools())
    other = _tools(version="0.16.1", sha="d" * 64)
    (paper / "lacuna-v1.pdf").write_bytes(b"%PDF built by another tectonic")
    (line,) = bm.problems(paper, tools=other)
    assert "is not the file the manifest records" in line
    assert "0.16.1 here, 0.15.0 recorded" in line
    bm.write(paper, epoch=7, tools=other)
    assert json.loads((paper / "lacuna-v1.build.json").read_text())["toolchain"] == other
    assert bm.problems(paper, tools=other) == []
    # Another epoch is another build too, whatever the PDF.
    bm.write(paper, epoch=8, tools=_tools())
    assert json.loads((paper / "lacuna-v1.build.json").read_text())["toolchain"] == _tools()


def test_a_pdf_that_differs_under_the_recorded_toolchain_is_not_blamed_on_it(tmp_path):
    paper = _paper(tmp_path)
    bm.write(paper, epoch=7, tools=_tools())
    (paper / "lacuna-v1.pdf").write_bytes(b"%PDF other")
    assert bm.problems(paper, tools=_tools()) == [
        "lacuna-v1.pdf is not the file the manifest records"
    ]
    (line,) = bm.problems(paper, tools=None)
    assert "toolchain" not in line


def test_the_toolchain_is_never_a_failure_by_itself(tmp_path):
    """Sources and PDF as recorded: nothing the toolchain here can be makes a problem."""
    paper = _paper(tmp_path)
    bm.write(paper, epoch=7, tools=_tools())
    for here in (None, _tools(), _tools(version="9.9.9"), {"tectonic": None, "bundles": []}):
        assert bm.problems(paper, tools=here) == []
