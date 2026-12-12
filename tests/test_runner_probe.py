"""The runner probe's platform branches and the JSON it emits."""

from __future__ import annotations

import builtins
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runner_probe", ROOT / "scripts" / "runner_probe.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)

CPUINFO = """processor   : 0
model name  : Example CPU 3000
flags       : fpu vme avx2 fma avx512f ht
"""


def test_cpu_on_linux_reads_model_and_vector_flags_from_proc_cpuinfo(monkeypatch):
    real_open = builtins.open

    def fake_open(path, *args, **kwargs):
        if path == "/proc/cpuinfo":
            return io.StringIO(CPUINFO)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(builtins, "open", fake_open)
    out = rp.cpu()
    assert out["model"] == "Example CPU 3000"
    assert out["avx2"] is True
    assert out["fma"] is True
    assert out["avx512f"] is True
    assert set(out) == {"machine", "system", "cpus", "model", "avx2", "fma", "avx512f"}


def test_linux_cpuinfo_without_flags_or_model_reads_absent_values():
    assert rp.linux_cpuinfo("processor\t: 0\n") == {
        "model": None,
        "avx2": False,
        "fma": False,
        "avx512f": False,
    }


def test_cpu_on_macos_uses_sysctl_and_adds_no_linux_flag_fields(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="Apple M-series example\n", stderr="")

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(rp.subprocess, "run", fake_run)
    out = rp.cpu()
    assert calls == [
        (["sysctl", "-n", "machdep.cpu.brand_string"], {"capture_output": True, "text": True})
    ]
    assert out["model"] == "Apple M-series example"
    assert set(out) == {"machine", "system", "cpus", "model"}


def test_cpu_on_macos_reports_no_model_when_sysctl_fails(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="not a model\n", stderr="unknown oid")

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(rp.subprocess, "run", fake_run)
    assert rp.cpu()["model"] is None


def test_main_emits_the_reported_json_shape(capsys):
    assert rp.main([]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"attestation_boundary", "cpu", "env", "numpy_runtime", "toolchain"}
    assert "not proof of physical hardware" in out["attestation_boundary"]
    assert set(out["cpu"]) >= {"machine", "system", "cpus"}
    assert set(out["env"]) == set(rp.THREAD_VARS)
    assert isinstance(out["numpy_runtime"], str)
    assert isinstance(out["toolchain"], dict)
    assert {"python", "numpy", "numpy_build", "portability_scope"} <= set(out["toolchain"])
