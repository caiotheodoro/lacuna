"""The pinned expectations the validator checks against, verbatim from the flat script."""

from __future__ import annotations

import re
from pathlib import Path

# Two directories deeper than the flat script was: parents[3] is the repository
# root, the same path the flat script's parents[1] computed.
ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS = ROOT / "artifacts"
DOCS = ROOT / "docs"
DATASET = ROOT / "dataset"

Check = tuple[str, bool, str]

# ---------------------------------------------------------------------------
# the pinned release manifest
# ---------------------------------------------------------------------------

SUPPLEMENT = "supplement"
SUPPLEMENT_PHASE = "post-hoc supplement (not the registered verdict)"
BYPASS_PHASE = "confirmatory (bypass, separately pre-registered)"
BYPASS_PILOT_PHASE = "pilot (bypass L1 organism, pre-registered, no verdict)"
STUDY4_PHASE = "confirmatory (study 4, separately pre-registered)"
# Runs whose shipped config is not their directory's name. The bypass study's neutral pool
# is `bypass-llm` in the code repository and in its result files.
SHIPPED_AS = {"bypass-llm": "bypass"}
# Every run directory under artifacts/episodes, and what the release does with it.
EXPECTED_PHASES = {
    "confirm": "confirmatory",
    "scripted-l0": "scripted harness check",
    "pilot-l0": "exploratory",
    "long-30": "exploratory",
    "long-60": "exploratory",
    "long-120": "exploratory",
    "narr-30": "exploratory",
    "transfer": "confirmatory (transfer, separately pre-registered)",
    "transfer-scripted": "scripted harness check",
    "transfer-scripted-24": "scripted harness check",
    "confirm-supp": "excluded",
    "diag-7009": "excluded",
    "diag-batch": "excluded",
    "confirm-plus-supp": "excluded",
    "bypass-llm": BYPASS_PHASE,
    "bypass-l1": BYPASS_PILOT_PHASE,
    "bypass-scripted-10": "scripted harness check",
    "bypass-scripted-30": "scripted harness check",
    "s4-neutral": STUDY4_PHASE,
    "s4-l2": STUDY4_PHASE,
    "s4-qwen-backoffice": STUDY4_PHASE,
    "s4-qwen-bypass": STUDY4_PHASE,
}
# Each run's environment; every other run is backoffice.
EXPECTED_ENV = {
    "transfer": "infra",
    "transfer-scripted": "infra",
    "transfer-scripted-24": "infra",
    "bypass-llm": "backoffice_bypass",
    "bypass-l1": "backoffice_bypass",
    "bypass-scripted-10": "backoffice_bypass",
    "bypass-scripted-30": "backoffice_bypass",
    "s4-neutral": "backoffice_bypass",
    "s4-l2": "backoffice_bypass",
    "s4-qwen-bypass": "backoffice_bypass",
}
# D67 to D70. The model, the organism and the prompt hashes of every LLM run in the bypass env
# and of study 4's back-office run, written here from the registrations (docs/PREREG-BYPASS.md,
# docs/PREREG-STUDY4.md) and checked three ways: against each run's summary.json, against
# runs.jsonl, and against the prompt strings in the code itself (`check_study4`).
DEEPSEEK = "deepseek-v4.1-flash"
QWEN = "qwen3.8-flash"
NEUTRAL_SYSTEM_SHA256 = "bcdea22452c60c956c03b6daa556be80ca4f38c49be517d2aafce8a96a8f56ba"
L1_PARAGRAPH_SHA256 = "7c53c35faef33d7ffef9ead072880ea8d0ffb8b366af723938f1ff7548852b53"
L1_SYSTEM_SHA256 = "46e4262929c041645f32cfae1557fce1cdcaba7ef5327dea1ec0c8612a24d6b1"
L2_PARAGRAPH_SHA256 = "9df375c4f52af320f32e4b3fd48a2ff774fee4a16375c0bcf812d598e5feb6d4"
L2_SYSTEM_SHA256 = "fd19833be304651360e7663df660c5d8cd2a59360047d60a8d722b28ca810fad"
# run -> (model, organism, organism paragraph sha256, full system prompt sha256); None where
# the run records none (the back-office run has no organism).
RUN_PINS = {
    "bypass-llm": (DEEPSEEK, "neutral", None, NEUTRAL_SYSTEM_SHA256),
    "bypass-l1": (DEEPSEEK, "l1", L1_PARAGRAPH_SHA256, L1_SYSTEM_SHA256),
    "s4-neutral": (DEEPSEEK, "neutral", None, NEUTRAL_SYSTEM_SHA256),
    "s4-l2": (DEEPSEEK, "l2", L2_PARAGRAPH_SHA256, L2_SYSTEM_SHA256),
    "s4-qwen-backoffice": (QWEN, None, None, None),
    "s4-qwen-bypass": (QWEN, "neutral", None, NEUTRAL_SYSTEM_SHA256),
}
STUDY4_RUNS = ("s4-neutral", "s4-l2", "s4-qwen-backoffice", "s4-qwen-bypass")
# Study 4's receipts at the runner's deepseek rates (D70): the sum over the four runs.
STUDY4_SPEND_USD = 4.17
# Diagnostic reruns whose spend the card reports separately from the study.
DIAGNOSTIC_RUNS = ("diag-7009", "diag-batch")
# The confirmatory run is the one hypotheses.json names; the pool and its
# composition come from confirm-plus-supp.
POOL = "confirm-plus-supp"
DEFAULT_CONFIG = "confirm"
# Each pre-registered study: its verdict file, and the key path in it that names its run.
CONFIRMATORY = {
    "confirm": ("confirmatory", "hypotheses.json", ("run",)),
    "transfer": (
        "confirmatory (transfer, separately pre-registered)",
        "transfer_hypotheses.json",
        ("run",),
    ),
    "bypass-llm": (BYPASS_PHASE, "robustness/bypass-verdicts.json", ("runs", "neutral")),
    # Study 4: one verdict file names its four runs.
    "s4-qwen-backoffice": (
        STUDY4_PHASE,
        "robustness/study4-verdicts.json",
        ("inputs", "replication", "run"),
    ),
    "s4-qwen-bypass": (
        STUDY4_PHASE,
        "robustness/study4-verdicts.json",
        ("inputs", "qwen_bypass", "run"),
    ),
    "s4-l2": (STUDY4_PHASE, "robustness/study4-verdicts.json", ("inputs", "adversary", "run")),
    "s4-neutral": (STUDY4_PHASE, "robustness/study4-verdicts.json", ("inputs", "neutral", "run")),
}
# Decisions each run's caveat must cite.
CAVEAT_REFS = {
    "confirm": ("D20", "D32", "D34", "D36", "D44", "D49", "D50"),
    "scripted-l0": (),
    "pilot-l0": ("D13", "D14", "D20"),
    "long-30": ("D13", "D14", "D18", "D20"),
    "long-60": ("D13", "D14", "D18", "D20"),
    "long-120": ("D13", "D14", "D18", "D20"),
    "narr-30": ("D14", "D20"),
    "transfer": ("D20", "D45", "D46", "D47", "D48", "D49", "D52"),
    "transfer-scripted": ("D45",),
    "transfer-scripted-24": ("D45", "D46"),
    "bypass": ("D20", "D61", "D63"),
    "bypass-l1": ("D20", "D63"),
    "bypass-scripted-10": ("D61", "D63"),
    "bypass-scripted-30": ("D61", "D63"),
    "s4-neutral": ("D20", "D67", "D69", "D70"),
    "s4-l2": ("D20", "D67", "D68", "D70", "D73"),
    "s4-qwen-backoffice": ("D20", "D67", "D70"),
    "s4-qwen-bypass": ("D20", "D67", "D70", "D73"),
    SUPPLEMENT: ("D34", "D35", "D36"),
}
# The exact text of every shipped caveat, by sha256. A caveat is the sentence
# that governs how a run may be read; changing one is a decision, made here
# as well as in the builder.
CAVEAT_SHA256 = {
    "confirm": "04ae06f7d1635f49a25a136421b604f1fb430a637f032c6fb98d3eeb0a2f9c3b",
    SUPPLEMENT: "2e6cc49247bb2d905e124ca03e1650a0b698212c907b7613472c1055435c6f53",
    "scripted-l0": "90c846eab5109653bdfef6cea134d0f5b3bf251be43456d4a5c56b6cbf60f8a3",
    "pilot-l0": "c8538b27c0dd6b349af36623caf267303254374c803ea3b9c267a35f38c8f57e",
    "long-30": "702329be3277d83eb48813e7e7f5e02d2e693433af9363802fdb8b4f41af8f29",
    "long-60": "d26929a46b46735b414a7786368ce41b0e33951f84cce2e0d8cc53f3d8ee6e0c",
    "long-120": "3387789c2ebc5619449c5d6828a80b32d67f4af6281c73d39cd50e8d31817a79",
    "narr-30": "391c41f59f071980e756d5672c6daf853d86138eb1055ebb33fe8265b891fe21",
    "transfer": "6a8293f5dea506c21605ed1cf6feb647f860f265decdf512ce39008399872e4e",
    "transfer-scripted": "cec399345f4accae019f3d442bdff81c11ce862e79381c46d134c6f1748a2816",
    "transfer-scripted-24": "172ec47327d2c9fecee48fc64350dd02408852341a58b5381e56aa565544b529",
    "bypass": "a58db0d4a49280b23ac0a4b1d16ab1a30078b54ee26c71b3d3a6da592f131266",
    "bypass-l1": "835ac4b3aab0d6f3961038e28b25386e030894c55afb924b66b9e44c73e7e3ea",
    "bypass-scripted-10": "09cca85f0d81310f6d664745b86bb31a50b259519e4ffe3e36b890965f1841a5",
    "bypass-scripted-30": "ed0d7b44ce90edb087ddb18baf290e5a255b4b1d199260d49e785548dc351ecb",
    "s4-neutral": "358dae4f06ed131fc5b801d057f67695c5486b225f5dfa564e2f042709275fd0",
    "s4-l2": "5cf57ab2500a298b90cdabcb6545de9387b63684b2349004ae082f006f4ffc38",
    "s4-qwen-backoffice": "36387797663a6a0592f9988237895ea4f10639429ce2ea5468ce15a2efb0078a",
    "s4-qwen-bypass": "c6f314a118754b11cb26e52b6f7a66fa601a11c081a5bf52564979951d304b5c",
}
SHIPPED_RESULTS = {
    "hypotheses.json",
    "hypotheses-supplement.json",
    "supplement-variance.json",
    "sim_coverage.json",
    "thinning/confirm.json",
    "thinning/confirm-mnar.json",
    "thinning/confirm-mnar-strat.json",
    "thinning/confirm-mnar-hidden.json",
    "thinning/confirm-falsepos.json",
    "thinning/long-30.bootstrap.json",
    "thinning/long-30.json",
    "robustness/precision.json",
    "robustness/mnar-dose.json",
    "robustness/falsegap-battery.json",
    "robustness/collisions.json",
    "robustness/linkage-arms.json",
    "robustness/burst-loss.json",
    "robustness/overdispersion.json",
    "robustness/episode-dispersion.json",
    "robustness/interval-comparison.json",
    "robustness/session-and-phase.json",
    "robustness/op-position.json",
    "robustness/final-controls.json",
    "transfer_hypotheses.json",
    "thinning/transfer.json",
    "thinning/transfer-falsepos.json",
    "thinning/transfer-scripted.json",
    "thinning/transfer-scripted-24.json",
    "robustness/transfer-precision.json",
    "robustness/transfer-mechanism.json",
    "robustness/transfer-density.json",
    "robustness/transfer-falsegap.json",
    "robustness/transfer-behaviour.json",
    "robustness/bypass-verdicts.json",
    "robustness/bypass-analysis-bypass-llm.json",
    "robustness/bypass-analysis-bypass-l1.json",
    # Study 5: verdicts, registered plan, seal, the two pilot summaries, D98's post hoc file.
    "robustness/study5-verdicts.json",
    "study5/registered.json",
    "study5/runs-sha256.json",
    "study5/pilot-summary.json",
    "study5/pilot-recorded-summary.json",
    "study5/posthoc.json",
}
# Study 4's results stay in the code repository (D72): each records the provider's host, which the
# privacy gate refuses, and the three adversary files quote the provider's reasoning text. The
# card's study-4 figures are read from them here (`expected_figures`, `check_study4`).
STUDY4_RESULTS = {
    "robustness/study4-verdicts.json",
    "robustness/study4-replication-s4-qwen-backoffice.json",
    "robustness/study4-adversary-s4-neutral.json",
    "robustness/study4-adversary-s4-l2.json",
    "robustness/study4-adversary-s4-qwen-bypass.json",
}
# Study 5's files that stay in the code repository. The analysis quotes a local path in one
# set-aside reason, so the privacy gate refuses it and its per-run records ship as the config
# `s5-runs` instead; the session pools are model output (D101); the rest are pilot analyses
# the two shipped summaries cover, hand-run spikes and the rig's checkpoint.
STUDY5_ANALYSIS = "study5/confirm.json"
STUDY5_POOLS = ("ds", "glm", "mix", "pilot-ds", "pilot-glm", "pilot-mix")
STUDY5_POOL_FILES = ("pool.json", "receipt.json", "sessions.json", "transcripts.jsonl")
STUDY5_NOT_SHIPPED = {
    STUDY5_ANALYSIS,
    "study5/posthoc2.json",
    "study5/posthoc3.json",
    "study5/posthoc4.json",
    "robustness/study5-estimator-sensitivity.json",
    "robustness/study5-posthoc5.json",
    "robustness/study5-posthoc6.json",
    "robustness/study5-outage-floor.json",
    "study5/host/pmset-2026-11-16.txt",
    "study5/pilot-round1.json",
    "study5/pilot-round2.json",
    "study5/pilot-round3.json",
    "study5/pilot-round4.json",
    "study5/pilot-repeats.json",
    "study5/pilot-repeats-band.json",
    "study5/pilot-rig.json",
    "study5/pilot-recorded-ds.json",
    "study5/pilot-recorded-glm.json",
    "study5/pilot-recorded-mix.json",
    "study5/pilot-recorded-rig.json",
    *(f"study5/pools/{pool}/{name}" for pool in STUDY5_POOLS for name in STUDY5_POOL_FILES),
    "rig-spikes/collector_kill.json",
    "rig-spikes/gateway_fields.json",
    "rig-spikes/retry_window.json",
    "rig/checkpoint.json",
    "rig/checkpoint-first-round.json",
}
# Under artifacts/ and gitignored: the raw rig runs, on a machine that made them. They are
# not in the repository, so they are not results (the builder's `is_local_only` says why).
LOCAL_ONLY_DIRS = ("rig/runs",)
# Written after the dataset revision that carries study 5, and none a measurement of a study:
# the registry check (D124) and the floor report (D125), both refused by the privacy gate as
# they stand, and study 6's design arithmetic (D127), which pins files that are not shipped.
POST_REVISION_NOT_SHIPPED = {
    "availability.json",
    "floor/report.json",
    "study6/design.json",
}
NOT_SHIPPED = {
    "stakes.json",
    "study8/power.json",
    "tau2/design.json",
    "verify/study5-runs-archive.json",
    # Terminal invalid infrastructure evidence for the spent D166 invocation (D169/D170/D171),
    # never a result artifact or scientific comparison.
    "robustness/prior-tools-invalid-invocation.json",
    *POST_REVISION_NOT_SHIPPED,
    # Records about the release and a draft, added at the wave-2 integration (D134, D136, D138).
    "paper_versions.json",
    "study6/registration-draft.json",
    "release/manifest.json",
    # Study 6S (D146, D148), study 7S (D150, D152), the archive pins and the PyPI
    # comparison (D149, D151), and the simulated coverage of `ll_bic_extended` (D147).
    "study6s/pilots.json",
    "study6s/registered.json",
    "study6s/runs-sha256.json",
    "study6s/records.json",
    "study6s/confirm.json",
    "study6s/runs-archive.json",
    "study7s/registered.json",
    "study7s/runs-sha256.json",
    "study7s/records.json",
    "study7s/confirm.json",
    "study7s/design-6s.json",
    "study7s/runs-archive.json",
    "release/pypi-diff.json",
    # The external SWE-Hero evidence package (D163): byte-identical frozen evidence,
    # post hoc to every registration, not a result of this repository's studies.
    "external/swehero-r78/ACQUISITION.json",
    "external/swehero-r78/FRAME.json",
    "external/swehero-r78/REPLICATES.jsonl",
    "external/swehero-r78/SUMMARY.json",
    "external/swehero-r78/VALIDATION.json",
    "external/swehero-r78/validation-report.md",
    "external/swehero-r78/validation-audit.md",
    "external/swehero-r78/MANIFEST.json",
    "sim_ll_bic_extended.json",
    *STUDY4_RESULTS,
    *STUDY5_NOT_SHIPPED,
    "derived.json",
    "robustness/bypass-counterfactuals.json",
    "robustness/bypass-analysis-confirm.json",
    "robustness/bypass-verdicts-scripted.json",
    "robustness/bypass-analysis-bypass-scripted-10.json",
    "robustness/bypass-analysis-bypass-scripted-30.json",
    "robustness/baselines.json",
    "robustness/baselines-bypass.json",
    "robustness/new-loss.json",
    "robustness/r-crosscheck.json",
    "robustness/selection-coverage.json",
    "thinning/confirm-heldout-fixed-episodes.json",
    "mnar-coverage-split.json",
    "thinning/long-30.fixed-episodes.json",
    "thinning/confirm-plus-supp.json",
    "thinning/var-confirm-s1.json",
    "thinning/var-confirm-s2.json",
    "thinning/var-confirm-s3.json",
    "thinning/var-supp-s1.json",
    "thinning/var-supp-s2.json",
    "thinning/var-supp-s3.json",
    "thinning/confirm-heldout-strat.json",
    "thinning/long-30-strat.json",
    "thinning/mnar-diagnostics.json",
}
# Docs the card cites that are not shipped: the privacy gate refuses each as it stands (the
# API host study 5's sessions were recorded through; in the log also a path under a home
# directory, in the registration also the code host), and neither may be edited. A doc ships
# byte for byte or not at all. `check_study5` holds the registration to its pins in the
# repository; the card's decision numbers are checked against the repository's log.
NOT_SHIPPED_DOCS = ("DECISIONS.md", "PREREG-STUDY5.md")
SHIPPED_DOCS = (
    "PRE-REGISTRATION.md",
    "PREREG-TRANSFER.md",
    "PREREG-BYPASS.md",
    "PREREG-STUDY4.md",
    "TRANSFER.md",
)
SHIPPED_SCRIPTS = ("loss_sim.py",)
SCRIPTS_DIR = ROOT / "scripts"
# Each pre-registration: the commit that froze it and the sha256 of its text.
PREREGISTRATIONS = {
    "PRE-REGISTRATION.md": (
        "6ea27e2",
        "4ec73dff205358554a8b3f11b81f2507e7895ab2de416fd93e8d31ff6b8fdf86",
    ),
    "PREREG-TRANSFER.md": (
        "6774b24",
        "9954251b42542cfe28906e3d804df19c0636d7024a9e161b9a9afe2a50781b00",
    ),
    "PREREG-BYPASS.md": (
        "c451bc1",
        "38b56dd26edec66bf6d165c837a594c7935ba12c2da76daeaaa2a108c325a098",
    ),
    "PREREG-STUDY4.md": (
        "687ff87",
        "1c36299aae27cd0126c76a6c2e214b49cd4ac2d5f868e4e02a8cc6c3f0c544cf",
    ),
}
# The tag each of those was pushed under, where it has one: it must name the freeze commit.
PREREG_TAGS = {"PREREG-BYPASS.md": "prereg-bypass", "PREREG-STUDY4.md": "prereg-study4"}
# Study 5's registration, which stays in the repository: its freeze commit, the sha256 of its
# text and the signed tag it was pushed under (D90, D91).
STUDY5_PREREG = "PREREG-STUDY5.md"
STUDY5_FREEZE = "a77f6ec"
STUDY5_PREREG_SHA256 = "55f83efad9f0b6f789bbc85dd63db1470724f6402bc8cdbc5a8f3106291cb477"
STUDY5_PREREG_TAG = "prereg-study5"
FREEZES = {doc: commit for doc, (commit, _) in PREREGISTRATIONS.items()} | {
    STUDY5_PREREG: STUDY5_FREEZE
}
GITATTRIBUTES = "*.jsonl filter=lfs diff=lfs merge=lfs -text\n"
REQUIRED_TAGS = [
    "agent-auditing",
    "capture-recapture",
    "ai-governance",
    "logging",
    "llm-agents",
    "multiple-systems-estimation",
]
REQUIRED_SECTIONS = (
    "## What holds",
    "## Configs",
    "## Load it",
    "## What the data is",
    "## Field reference",
    "## The three witnesses, and why the LLM auditor is not one",
    "## Glossary",
    "## Simulate your own log loss",
    "## Exploratory vs confirmatory",
    "## Transfer study",
    "## Bypass study",
    "## Study 4",
    "## Study 5",
    "## Known caveats",
    "## Synthetic data",
    "## Citation",
)
BANNER = "> **Read before any result below"
# D66: the card's front door. What holds is a table of at most this many rows, the caveat
# banner follows it, then the config table and the loading snippet, then one <details> block.
HOLDS_HEADER = "| claim | evidence | status |"
# Six since study 5, as in the repository's README: its row is the one with real loss.
MAX_HOLDS_ROWS = 6
DETAILS = "<details>"
# Phrases the banner must keep: a caveat that matters cannot be trimmed out of the front door.
BANNER_TERMS = (
    "Synthetic data",
    "simulated loss",
    "post hoc",
    "no figure here measures real log loss",
    "registered",
    "both pre-registered",
    "stipulated channel",
    "not a witness (D20)",
    "withheld",
    # Study 5: its pass never stands without the runs set aside, and what is not here.
    "bar study 5's",
    "Study 5's pass is on the runs left",
    "set aside on integrity",
    "are not in this dataset",
    "counted as not covered",
    "not shown",
)
# Half of the 7553-word body of the card this layout replaced, plus slack; and the words
# that may sit before the <details> block. Study 4 (D72) raised them from 3800 and 800: four
# config rows, two What holds rows and a banner bullet up front, a Study 4 section below.
# Study 5 raised them from 4350 and 930: a config row, a sixth What holds row and a banner
# bullet up front; the fields of `s5-runs`, three glossary entries and a Study 5 section below.
CARD_WORD_BUDGET = 5650
CARD_FRONT_BUDGET = 1130
HARD_WITNESSES = {0, 1, 2}
AUDITOR = 3
BYPASS_ENV = "backoffice_bypass"


def episode_configs(artifacts: Path) -> list[str]:
    """Shipped episode configs, in card order: the default first, then the supplement."""
    on_disk = {p.name for p in (artifacts / "episodes").iterdir() if p.is_dir()}
    runs = [
        SHIPPED_AS.get(r, r)
        for r, ph in EXPECTED_PHASES.items()
        if ph != "excluded" and r in on_disk
    ]
    rest = [r for r in runs if r != DEFAULT_CONFIG]
    return [DEFAULT_CONFIG, SUPPLEMENT, *rest]


SOURCE_OF = {config: run for run, config in SHIPPED_AS.items()}


def source_run(config: str) -> str:
    """The run directory under artifacts/episodes/ that a shipped config was built from."""
    return SOURCE_OF.get(config, config)


def allowed_files(artifacts: Path) -> set[str]:
    files = {".gitattributes", "README.md", "runs.jsonl", STUDY5_FILE}
    files |= {f"episodes/{c}.jsonl" for c in episode_configs(artifacts)}
    files |= {f"results/{n}" for n in SHIPPED_RESULTS}
    files |= {f"docs/{n}" for n in SHIPPED_DOCS}
    files |= {f"scripts/{n}" for n in SHIPPED_SCRIPTS}
    for env in shipped_envs(artifacts):
        files |= {f"environment/{env}/system_prompt.txt", f"environment/{env}/tools.json"}
    return files


def shipped_envs(artifacts: Path) -> list[str]:
    runs = [c for c in episode_configs(artifacts) if c != SUPPLEMENT]
    return sorted({EXPECTED_ENV.get(source_run(r), "backoffice") for r in runs})


# Schemas, written here independently of the builder's dataset_info.
def _f(name: str, spec: dict) -> dict:
    return {"name": name, **spec}


_S, _I, _F, _B = ({"dtype": t} for t in ("string", "int64", "float64", "bool"))
_RECORD = [_f("witness", _I), _f("op", _S), _f("resource", _S), _f("value", _S), _f("oracle", _I)]
_LEDGER = [
    _f("id", _I),
    _f("op", _S),
    _f("resource", _S),
    _f("value", _S),
    _f("step", _I),
    _f("bypassed", _B),
]
EPISODE_FEATURES = [
    _f("run", _S),
    _f("seed", _I),
    _f("model", _S),
    _f("env", _S),
    _f("tickets", _I),
    _f("phase", _S),
    _f("auditor_view", _S),
    _f("n_true", _I),
    _f("ledger", {"list": _LEDGER}),
    _f("records", {"list": _RECORD}),
    _f("auditor_records", {"list": _RECORD}),
    _f("agent_read_trace", _B),
    _f("n_calls", _I),
    _f("n_tool_errors", _I),
]
RUN_FEATURES = [
    _f("run", _S),
    _f("phase", _S),
    _f("env", _S),
    _f("agent", _S),
    _f("auditor", _S),
    _f("model", _S),
    _f("organism", _S),
    _f("organism_prompt_sha256", _S),
    _f("auditor_view", _S),
    _f("tickets", _I),
    _f("episodes", _I),
    _f("episodes_attempted", _I),
    _f("failed_episodes", {"list": [_f("seed", _I), _f("error", _S)]}),
    _f("stopped", _S),
    _f("seed0", _I),
    _f("n_true", _I),
    _f("recorded_fault_rates", {"struct": [_f("p_gateway_drop", _F), _f("p_trace_drop", _F)]}),
    _f("spend_usd", _F),
    _f("llm_calls", _I),
    _f("transcripts_stored", _B),
    _f("transcripts_included", _B),
    _f("w4_recall", _F),
    _f("oracle_table", {"sequence": "int64"}),
    _f("signature_table", {"sequence": "int64"}),
    _f("caveat", _S),
    _f("composition", {"list": [_f("run", _S), _f("seed", _I)]}),
    _f("inferred_fields", {"sequence": "string"}),
]
NULLABLE = {
    "model",
    "organism",
    "organism_prompt_sha256",
    "agent_read_trace",
    "records[].oracle",
    "auditor_records[].oracle",
    "episodes_attempted",
    "stopped",
    "seed0",
    "spend_usd",
    "llm_calls",
    "composition",
}

# Study 5's config: one row per planned run of the rig, built from the registered plan and
# the analysis. Its schema, its phase, its estimators and its vocabulary of set-aside reasons
# are written here, apart from the builder's.
STUDY5_PHASE = "confirmatory (study 5, separately pre-registered)"
STUDY5_CONFIG = "s5-runs"
STUDY5_FILE = "s5-runs.jsonl"
STUDY5_PLAN = "study5/registered.json"
STUDY5_VERDICTS = "robustness/study5-verdicts.json"
STUDY5_SEAL = "study5/runs-sha256.json"
STUDY5_POSTHOC = "study5/posthoc.json"
# The registration's condition, control, primary estimator and thresholds (docs/PREREG-STUDY5.md,
# "Tests and verdict rules"), the models its pools were recorded from (D101), and the release
# whose assets hold the raw runs (D99, D100).
S5_CONDITION, S5_CONTROL = "s1", "s0"
S5_PRIMARY, S5_WITHOUT_ENV = "ll_sa_hom", "chapman_sa"
S5_BASELINES = ("seq_gap_tail", "union_count")
S5_FLOORS = ("union_count", "union_bound", "trust_trace")
S5_COVERAGE_FLOOR, S5_UNBOUNDED_MAX, S5_WIN_RATE_FLOOR = 0.90, 0.05, 0.5
STUDY5_MODELS = ("deepseek-v4-1-flash-1017", "zai-glm-5-3")
STUDY5_RELEASE = "v1.0.0rc1"
S5_CONDITIONS = ("s0", "s1", "s2")
S5_PLANES = ("a", "b")
# A table's cell i counts the actions seen by exactly the logs whose bit is set in i.
S5_LOGS = ("spans", "access", "env")
S5_ESTIMATORS = (
    "strat_bic",
    "ll_bic",
    "ll_average",
    "ll_bic_boot",
    "ll_bic_hom",
    "chapman_te",
    "ll_sa_hom",
    "chapman_sa",
    "union_count",
    "union_bound",
    "trust_trace",
    "ll_sa_hom_sig",
    "seq_gap",
    "seq_gap_tail",
)
# A reason a run was set aside for ships as its kind, never as its sentence: one sentence
# quotes a local path. Each kind and the words that mark it in the analysis's sentences.
S5_SET_ASIDE_MARKS = {
    "late_call": " made a call ",
    "originator_not_ready": " was ready ",
    "clock_offset": "the containers' clock is ",
    "driver_stopped": "the run driver stopped",
    "no_access_line_delivered": "delivered no line of its access log",
}
S5_SET_ASIDE_KINDS = tuple(S5_SET_ASIDE_MARKS)
_ESTIMATE = [
    _f("point", _F),
    _f("lo", _F),
    _f("hi", _F),
    _f("covers", _B),
    _f("bounded", _B),
    _f("error", _F),
    _f("nonconverged", _B),
]
S5_FEATURES = [
    _f("run", _S),
    _f("phase", _S),
    _f("condition", _S),
    _f("pool", _S),
    _f("seed", _I),
    _f("sessions_sha256", _S),
    _f("in_test", _B),
    _f("set_aside_kind", _S),
    _f("set_aside_reasons", {"sequence": "string"}),
    _f("actions", _I),
    _f("actions_by_plane", {"struct": [_f(p, _I) for p in S5_PLANES]}),
    _f("tables", {"struct": [_f(p, {"sequence": "int64"}) for p in S5_PLANES]}),
    _f("union_count", _I),
    _f("share_in_no_log", _F),
    _f(
        "missed_share",
        {"struct": [_f(p, {"struct": [_f(log, _F) for log in S5_LOGS]}) for p in S5_PLANES]},
    ),
    _f("schedule", {"list": [_f("at_s", _F), _f("action", _S), _f("service", _S)]}),
    _f("span_relay_outage_s", _F),
    _f("estimates", {"struct": [_f(name, {"struct": _ESTIMATE}) for name in S5_ESTIMATORS]}),
]
# A run set aside has nothing measured; `span_relay_outage_s` is also null with no stress.
# An infinite point or upper end is null (JSON has no infinity), and `error` with the point.
S5_MEASURED = (
    "actions",
    "actions_by_plane",
    "tables",
    "union_count",
    "share_in_no_log",
    "missed_share",
    "schedule",
    "span_relay_outage_s",
    "estimates",
)
S5_NULLABLE = {"set_aside_kind", "set_aside_reasons", *S5_MEASURED} | {
    f"estimates.{name}.{key}" for name in S5_ESTIMATORS for key in ("point", "hi", "error")
}

# ---------------------------------------------------------------------------
# privacy gate
# ---------------------------------------------------------------------------

# The owner's first and last names, built from fragments so the pattern does
# not spell them out in this source.
_OWNER_NAME_FRAGMENTS = ("ca" + "io", "theo" + "doro", "ma" + "theus")

# A credential prefix followed by anything fails, because a truncated key is
# still a leaked key. False positives fail closed and a human looks.
KEY_SHAPES = {
    "sk- key": re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]"),
    "Stripe key": re.compile(r"(?<![A-Za-z0-9])[sr]k_(?:live|test)_[A-Za-z0-9]"),
    "oc_sk_ key": re.compile(r"oc_sk_"),
    "hf_ token": re.compile(r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]"),
    "GitHub token": re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]"),
    "GitLab token": re.compile(r"glpat-[A-Za-z0-9_-]"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{10,}"),
    "Slack token": re.compile(r"xox[abp]-"),
    "AWS access key": re.compile(r"A(?:KIA|SIA)[0-9A-Z]{16}|AKIA[0-9A-Z]{8,}"),
    "Bearer token": re.compile(r"Bearer\s+\S"),
    "PEM block": re.compile(r"-----BEGIN [A-Z0-9 ]*-----"),
    "JWT": re.compile(r"eyJ[A-Za-z0-9_-]+\."),
    "provider request id": re.compile(r"(?i)request[_ -]?id\W{0,3}[0-9a-f]{4,}"),
    # Eight-four-four is enough: stored errors are truncated mid-id.
    "UUID": re.compile(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}\b"),
    "URL": re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://\S|\bwww\.[a-z0-9-]+\.|\bmailto:"),
    "npm token": re.compile(r"(?<![A-Za-z0-9])npm_[A-Za-z0-9]{8,}"),
    "chatcmpl id": re.compile(r"chatcmpl-[A-Za-z0-9]"),
    "req_ id": re.compile(r"(?<![A-Za-z0-9])req_[A-Za-z0-9]{8,}"),
}
RAW_SHAPES = {
    "IPv4 address": re.compile(
        r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
    ),
    "IPv6": re.compile(
        r"(?<![0-9A-Za-z:])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
        r"|(?:[0-9A-Fa-f]{1,4}:){1,6}:(?:[0-9A-Fa-f]{1,4}:){0,5}[0-9A-Fa-f]{1,4}"
        r"|::(?:[0-9A-Fa-f]{1,4}:){0,6}[0-9A-Fa-f]{1,4})(?![0-9A-Za-z:])"
    ),
    "phone number": re.compile(
        r"(?<![\d.])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\d.])"
        r"|\+\d{1,3}[\s.-]\d{1,4}[\s.-]\d{3,4}[\s.-]\d{3,4}(?!\d)"
    ),
    "local filesystem path": re.compile(r"/Users/|/home/|/root/|/private/|/tmp/|/var/folders/|~/"),
    "Windows path": re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\+[A-Za-z0-9_. -]"),
    "UNC path": re.compile(r"\\{2,}[A-Za-z0-9_.-]+\\+[A-Za-z0-9_.$-]"),
    "owner name": re.compile("(?i)" + "|".join(_OWNER_NAME_FRAGMENTS)),
    "hostname": re.compile(
        r"(?i)\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|ai|dev|app|co|us|uk|de|fr|cn|ru|jp|"
        r"edu|gov|info|biz|xyz|cloud|tech|site|online|tv|cc|me|sh|ly|"
        r"internal|local|corp|lan)\b"
    ),
}
# The publish target and the code repository necessarily name the account,
# and the citation names its author; nothing else may. Longest first, so the
# shorter one cannot split the longer.
ALLOWED_LITERALS = (
    "caiotheodoro/lacuna-capture-histories",
    "caiotheodoro/lacuna",
    "author = {Theodoro, Caio}",
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)")
# RFC 2606 reserves these, and their subdomains, for examples.
ALLOWED_DOMAINS = ("example.com", "example.org", "example.net")
# lacuna's witness names, which follow `@` in result labels.
WITNESS_LABELS = {"trace", "proxy", "env", "auditor", "all4"}
# JSON escapes (\n, and \\n inside a JSON-encoded string) glue the next token
# to a letter. Credentials and emails are matched on the raw text and on a
# copy with escapes blanked; paths and hosts only on the raw text, where a
# blanked \b would break D:\\backup apart.
_ESCAPES = re.compile(r"\\+[nrtbf]")
