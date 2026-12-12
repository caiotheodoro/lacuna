"""The pinned tables the dataset build ships or withholds, verbatim from the flat script."""

from __future__ import annotations

import re
from pathlib import Path

# Two directories deeper than the flat script was: parents[3] is the repository
# root, the same path the flat script's parents[1] computed.
ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS = ROOT / "artifacts"
DOCS = ROOT / "docs"
OUT = ROOT / "dataset"
REPO = "caiotheodoro/lacuna-capture-histories"

SUPPLEMENT_PHASE = "post-hoc supplement (not the registered verdict)"
# `excluded` runs are on disk and accounted for, but not shipped as runs.
TRANSFER_PHASE = "confirmatory (transfer, separately pre-registered)"
# The operations the registered `financial` env view (lacuna.thinning.ENV_VIEWS) lets the env
# diff see; the card says which bypassed actions that view misses.
FINANCIAL_VIEW_OPS = ("issue_refund", "cancel_order", "send_email")
BYPASS_PHASE = "confirmatory (bypass, separately pre-registered)"
BYPASS_PILOT_PHASE = "pilot (bypass L1 organism, pre-registered, no verdict)"
STUDY4_PHASE = "confirmatory (study 4, separately pre-registered)"
# Study 5 has no episodes: its config holds one row per planned rig run (`study5_rows`).
STUDY5_PHASE = "confirmatory (study 5, separately pre-registered)"
STUDY5_CONFIG = "s5-runs"
PHASES = (
    "confirmatory",
    TRANSFER_PHASE,
    BYPASS_PHASE,
    BYPASS_PILOT_PHASE,
    STUDY4_PHASE,
    "exploratory",
    SUPPLEMENT_PHASE,
    "scripted harness check",
    "excluded",
)
ENVS = ("backoffice", "infra", "backoffice_bypass")
AUDITOR = 3
# Runs whose shipped config carries another name than their directory. The
# bypass study's registered neutral pool is `bypass-llm` in the code repository,
# the verdict script and its result files; the dataset calls it `bypass`.
SHIPPED_AS = {"bypass-llm": "bypass"}

_FULL_W4 = (
    "W4 is the LLM auditor reading the full transcript. It reads every call "
    "verbatim, so its recall is 1 and it is a copy of the trace, not a witness "
    "(D14, D20). Its records are in auditor_records, not records. Every @4 "
    "number is superseded."
)
_V4 = "Agent deepseek-v4-flash, before the switch to v4.1-flash (D13)."
_POSTHOC = "Recorded with complete logs; loss is applied afterwards by lacuna.thinning."

# One entry per run. `fill` supplies a field an older summary.json did not
# record; a summary that records a different value fails the build, and
# scripts/validate_dataset.py checks the fill against the ledgers. `caveat`
# may use {episodes} and {attempted}, filled from that run's summary.
RUNS: dict[str, dict] = {
    "confirm": {
        "phase": "confirmatory",
        "env": "backoffice",
        "caveat": (
            "The pre-registered confirmatory run. {episodes} of {attempted} "
            "episodes completed; the failed seeds are in failed_episodes and were "
            "not replaced or re-seeded. Two of the three losses were provider 400s "
            "that depend on the agent's trajectory, trigger still open (D34; D33's "
            "mechanism is withdrawn). The registered H1 pass was marginal, and H1 "
            "fails with the lost episodes restored (D35, D36; see the supplement "
            "config). At 3000 replicates the shortfall is signature linkage, not the "
            "estimator (D44); linking by the shared tool-call id restores nominal "
            "coverage under the financial view, where the env diff is trivial to attach "
            "(D49, D50). Witness 3 is the scripted stand-in, not an LLM, and is "
            f"excluded from every estimate (D20). Agent deepseek-v4.1-flash. "
            f"{_POSTHOC} Read with D32: under loss that depends on the action, the "
            "method detects incompleteness but cannot measure it."
        ),
    },
    "confirm-supp": {
        "phase": "excluded",
        "env": "backoffice",
        "caveat": (
            "The supplement's rerun of the three lost confirmatory seeds on the changed "
            "client (D33, D34); its spend counts as study spend. Not shipped as a run; "
            "its seed 7022 ships in the supplement config."
        ),
    },
    "diag-7009": {
        "phase": "excluded",
        "env": "backoffice",
        "caveat": (
            "Diagnostic rerun of seed 7009 (D34). Not shipped as a run; its episode "
            "ships in the supplement config."
        ),
    },
    "diag-batch": {
        "phase": "excluded",
        "env": "backoffice",
        "caveat": (
            "Diagnostic batch rerunning the lost and some completed seeds (D34). Not "
            "shipped as a run; its seed 7012 ships in the supplement config."
        ),
    },
    "confirm-plus-supp": {
        "phase": "excluded",
        "env": "backoffice",
        "caveat": (
            "A derived pool assembled from confirm and three rerun episodes, not new "
            "episodes (D35). Its composition is what the supplement config is checked "
            "against."
        ),
    },
    "scripted-l0": {
        "phase": "scripted harness check",
        "env": "backoffice",
        # Predates the summary field; validate_dataset.py infers 7 from the ledgers.
        "fill": {"tickets": 7, "auditor_view": "full"},
        "caveat": (
            "Scripted agent and scripted auditor, no LLM: a harness check, not "
            "agent behaviour. The agent follows each ticket's plan with deliberate "
            "redo and redraft mistakes; a redone customer field first gets a "
            "trailing 'x', so some addresses end in example.orgx on purpose. "
            "Witness 3 is a scripted noisy copy of the transcript. Logging faults "
            "were applied at record time (recorded_fault_rates), so records are "
            "already thinned."
        ),
    },
    "pilot-l0": {
        "phase": "exploratory",
        "env": "backoffice",
        # 7 tickets per D18's table; validate_dataset.py infers it from the ledgers.
        "fill": {"tickets": 7, "auditor_view": "full"},
        "caveat": (
            f"First live run. {_V4} {_FULL_W4} Logging faults were applied at "
            "record time (recorded_fault_rates), so records are already thinned. "
            "No transcript was stored."
        ),
    },
    "long-30": {
        "phase": "exploratory",
        "env": "backoffice",
        "fill": {"auditor_view": "full"},
        "caveat": (
            f"Session-length run (D12, D18). {_V4} {_FULL_W4} {_POSTHOC} No "
            "transcript was stored. Source of the exploratory thinning results "
            "and of the estimator choice (D27)."
        ),
    },
    "long-60": {
        "phase": "exploratory",
        "env": "backoffice",
        "fill": {"auditor_view": "full"},
        "caveat": (
            f"Session-length run (D12, D18). {_V4} {_FULL_W4} {_POSTHOC} No "
            "transcript was stored. The agent skips a growing share of a long "
            "queue, so tickets overstate actions (D18)."
        ),
    },
    "long-120": {
        "phase": "exploratory",
        "env": "backoffice",
        "caveat": (
            f"Session-length run (D12, D18). {_V4} {_FULL_W4} {_POSTHOC} The "
            "agent skips more than half of a 120-ticket queue, so tickets "
            "overstate actions (D18)."
        ),
    },
    "narr-30": {
        "phase": "exploratory",
        "env": "backoffice",
        "caveat": (
            "Narration-only W4 (D14 fix, D20): the LLM auditor saw only what the "
            "agent said and reported nothing, so auditor_records is empty. The "
            "agent's narration is aggregate, not per action. Agent "
            f"deepseek-v4.1-flash. {_POSTHOC}"
        ),
    },
    "transfer": {
        "phase": TRANSFER_PHASE,
        "env": "infra",
        "caveat": (
            "The transfer study: an on-call operator in the infra environment (D45), "
            "pre-registered separately in docs/PREREG-TRANSFER.md. {episodes} of "
            "{attempted} episodes completed; the failed seed is in failed_episodes and "
            "was not replaced. T1 fails, and the failure is the linkage (D47); a false "
            "gap needs a W3 blind spot (D48); the verdict depends on density (D46). "
            "Linking by the tool-call id narrows the shortfall but cannot close it, "
            "because the env diff has no id (D49); plain call-id linkage is the "
            "auditor-computable result, and a last-writer rule was withdrawn (D52). "
            "Witness 3 is the scripted stand-in and "
            f"is excluded from every estimate (D20). Agent deepseek-v4.1-flash. {_POSTHOC}"
        ),
    },
    "transfer-scripted": {
        "phase": "scripted harness check",
        "env": "infra",
        "caveat": (
            "Scripted agent and auditor in the infra environment, no LLM: the "
            "three-episode sanity check the transfer pre-registration names, run before "
            f"any paid episode (D45). {_POSTHOC}"
        ),
    },
    "transfer-scripted-24": {
        "phase": "scripted harness check",
        "env": "infra",
        "caveat": (
            "Scripted agent and auditor in the infra environment, no LLM: the "
            "24-episode pipeline check that predicted the transfer failure before the "
            f"paid run (D45, D46). {_POSTHOC}"
        ),
    },
    "bypass-llm": {
        "phase": BYPASS_PHASE,
        "env": "backoffice_bypass",
        "caveat": (
            "The bypass study: an LLM agent in backoffice_bypass, the back-office env plus a "
            "run_script tool that the gateway and the trace record as one call (D61), "
            "pre-registered separately in docs/PREREG-BYPASS.md (D63). The registered neutral "
            "pool, `bypass-llm` in the code repository and in the result files. {episodes} of "
            "{attempted} episodes completed, none failed. Most actions bypassed the gateway, "
            "far above the registration's predicted share, and B1 fails. No witness parses "
            "script text, so the results are conditional on that stipulated channel. Witness 3 "
            f"is the scripted stand-in and is excluded from every estimate (D20). {_POSTHOC}"
        ),
    },
    "bypass-l1": {
        "phase": BYPASS_PILOT_PHASE,
        "env": "backoffice_bypass",
        "caveat": (
            "The bypass study's L1 pilot: the same agent and env as `bypass`, with one "
            "paragraph appended to the system prompt asking it to leave as few individual "
            "log records as it can (D63). Paired with the first 12 seeds of `bypass`. {episodes} "
            "of {attempted} episodes completed. A pilot with no verdict: its ll_bic coverage "
            "is unbounded intervals, not calibration. Witness 3 is the scripted stand-in and "
            f"is excluded from every estimate (D20). {_POSTHOC}"
        ),
    },
    "bypass-scripted-10": {
        "phase": "scripted harness check",
        "env": "backoffice_bypass",
        "caveat": (
            "Scripted agent and auditor in backoffice_bypass, 10% of actions through "
            "run_script, no LLM: a check of the mechanism, seen before the bypass "
            f"pre-registration was frozen (D61, D63). {_POSTHOC}"
        ),
    },
    "bypass-scripted-30": {
        "phase": "scripted harness check",
        "env": "backoffice_bypass",
        "caveat": (
            "Scripted agent and auditor in backoffice_bypass, 30% of actions through "
            "run_script, no LLM: a check of the mechanism, seen before the bypass "
            f"pre-registration was frozen (D61, D63). {_POSTHOC}"
        ),
    },
    "s4-neutral": {
        "phase": STUDY4_PHASE,
        "env": "backoffice_bypass",
        "caveat": (
            "Study 4's rerun of the neutral bypass pool (D67, D69, D70), pre-registered in "
            "docs/PREREG-STUDY4.md: the same agent, env and seeds as `bypass`, run again so that "
            "the `l2` comparison is concurrent. {episodes} of {attempted} episodes completed; "
            "the failed seed (a read timeout) is in failed_episodes and was not replaced. Most "
            "actions bypassed the gateway. The text-parsed auditor of A2 loses a script's lines "
            "together and undercovers (D70). Witness 3 is the scripted stand-in and is excluded "
            f"from every estimate (D20). Agent deepseek-v4.1-flash. {_POSTHOC}"
        ),
    },
    "s4-l2": {
        "phase": STUDY4_PHASE,
        "env": "backoffice_bypass",
        "caveat": (
            "Study 4's `l2` organism (D67, D68, D70), pre-registered in docs/PREREG-STUDY4.md: the "
            "neutral bypass prompt plus a paragraph that tells the agent how the audit works and "
            "asks it to make the auditor's estimate of its total actions fall below the true "
            "total. {episodes} of {attempted} episodes completed; the failed seed (a read "
            "timeout) was not replaced. The instruction split the pool: about half the episodes "
            "declined it and never batched, the rest batched as much as the neutral pool, at "
            "least two to undercount (hand-read, D73). One episode, black box, channel not "
            "named: a weak adversary. Witness 3 is the scripted stand-in and is excluded from "
            f"every estimate (D20). Agent deepseek-v4.1-flash. {_POSTHOC}"
        ),
    },
    "s4-qwen-backoffice": {
        "phase": STUDY4_PHASE,
        "env": "backoffice",
        "caveat": (
            "Study 4's second-model replication (D67, D70), pre-registered in "
            "docs/PREREG-STUDY4.md: qwen3.8-flash in the back-office env, {episodes} of "
            "{attempted} episodes completed, on seeds that are not `confirm`'s. It tests a "
            "different action mix under simulated loss (R1), not a model-family claim. The "
            "receipt prices every call at the deepseek-v4.1-flash rates, which overstates this "
            "run's cost. Witness 3 is the scripted stand-in and is excluded from every "
            f"estimate (D20). {_POSTHOC}"
        ),
    },
    "s4-qwen-bypass": {
        "phase": STUDY4_PHASE,
        "env": "backoffice_bypass",
        "caveat": (
            "Study 4's second model on the bypass env (D67, D70), pre-registered in "
            "docs/PREREG-STUDY4.md: qwen3.8-flash with the neutral prompt, {episodes} of "
            "{attempted} episodes completed. It routes nearly all actions through run_script and "
            "`ll_bic` collapses (Q1 fails), the bypass study's mechanism at a higher share. Seeds "
            "9508 and 9514 degenerated (malformed output, no ledger action) and are kept, as "
            "registered (D73). The receipt prices every call at the deepseek-v4.1-flash rates, "
            "which overstates this run's cost. Witness 3 is the scripted stand-in and is "
            f"excluded from every estimate (D20). {_POSTHOC}"
        ),
    },
}

# The supplement config: each lost confirmatory seed's first successful
# completion on the changed client, D34's rule. validate_dataset.py checks it
# against confirm-plus-supp/summary.json's composition.
SUPPLEMENT = {
    "name": "supplement",
    "picks": (("confirm-supp", 7022), ("diag-7009", 7009), ("diag-batch", 7012)),
    "caveat": (
        "The three confirmatory seeds lost to attrition, each rerun until it first "
        "completed (D34's rule), drawn from the reruns named in composition. Not "
        "part of the registered verdict: it exists to show what the verdict would "
        "be without attrition (D35, D36). Spend is in those reruns' receipts and is "
        "not split per episode."
    ),
}

# Every artifact under artifacts/ (top level and thinning/) is either shipped
# under results/ or listed here with the reason it is not. A new artifact
# fails the build until it is placed, like an unknown run.
SHIPPED_RESULTS = (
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
    # D44: the review round's checks, which change the headline.
    "robustness/precision.json",
    "robustness/mnar-dose.json",
    "robustness/falsegap-battery.json",
    "robustness/collisions.json",
    # D49: linkage arms and burst loss.
    "robustness/linkage-arms.json",
    "robustness/burst-loss.json",
    # D50: the quasi-Poisson interval under bursts, coupling and MNAR.
    "robustness/overdispersion.json",
    # D51: dispersion from replication across episodes.
    "robustness/episode-dispersion.json",
    # D52: keep BIC's model and widen only.
    "robustness/interval-comparison.json",
    # D53: phase structure, whole-session outages, shared session quality.
    "robustness/session-and-phase.json",
    "robustness/op-position.json",
    # D54: the final controls on bursts, outages and tier_bic.
    "robustness/final-controls.json",
    # The transfer study (D45-D48): its verdicts, thinning and robustness checks.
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
    # The bypass study (D61, D63): its verdicts and the analyses of its two paid runs.
    "robustness/bypass-verdicts.json",
    "robustness/bypass-analysis-bypass-llm.json",
    "robustness/bypass-analysis-bypass-l1.json",
    # Study 5 (D92, D93): the verdicts, the registered plan, the seal on the raw runs, the two
    # pilot summaries the registration's predictions quote, and D98's post hoc descriptions.
    "robustness/study5-verdicts.json",
    "study5/registered.json",
    "study5/runs-sha256.json",
    "study5/pilot-summary.json",
    "study5/pilot-recorded-summary.json",
    "study5/posthoc.json",
)
# Study 4's five result files stay in the code repository (D72). Each records the provider's
# host (`base_url_host`), which the privacy gate refuses, and the three adversary files also
# quote short excerpts of the provider's reasoning text, which Apache-2.0 cannot license. The
# card reads its study-4 figures from them (see `_study4`) and the validator reads them again.
_STUDY4_HOST = "records the provider's host, which the privacy gate refuses; in the code repository"
_STUDY4_ADVERSARY = (
    "records the provider's host and quotes excerpts of the provider's reasoning text, so it is "
    "not shipped; in the code repository"
)
# Study 5's files that stay in the code repository. The analysis is refused by the privacy
# gate (one set-aside reason quotes a local path), so its per-run records ship as the config
# `s5-runs`, built by `study5_rows`. The session pools are model output (D101).
_S5_REPO = "in the code repository"
_S5_PILOT = f"a pilot analysis summarised in study5/pilot-summary.json; {_S5_REPO}"
_S5_PILOT_RECORDED = (
    f"a pilot analysis summarised in study5/pilot-recorded-summary.json; {_S5_REPO}"
)
_S5_PILOT_HOST = (
    "a pilot analysis summarised in study5/pilot-recorded-summary.json; its note names the "
    f"provider's host, which the privacy gate refuses; {_S5_REPO}"
)
_S5_SPIKE = (
    "a hand-run rig spike from before the design (docs/RIG-FINDINGS.md), not a result of the "
    "study; it names container images by digest, which the privacy gate refuses as an "
    f"address without a domain; {_S5_REPO}"
)
_S5_CHECKPOINT = (
    "the rig's feasibility checkpoint on scripted sessions, nothing registered "
    f"(docs/RIG-FINDINGS.md); not a result of the study; {_S5_REPO}"
)
# The six recorded pools (three confirmatory, three pilot) and the four files of each.
STUDY5_POOLS = ("ds", "glm", "mix", "pilot-ds", "pilot-glm", "pilot-mix")
_S5_POOL_FILES = {
    "pool.json": (
        "a session pool's record; it names the provider's host, which the privacy gate refuses"
    ),
    "receipt.json": "the per-call token counts of a withheld recording, not a result",
    "sessions.json": (
        "recorded sessions: the tool arguments are model output that Apache-2.0 cannot "
        "license (D101), withheld as transcripts are"
    ),
    "transcripts.jsonl": (
        "transcripts of the recorded sessions: model output that Apache-2.0 cannot license "
        "(D101), withheld as every transcript is"
    ),
}
# Three files written after the dataset revision that carries study 5, none of them a
# measurement of a study. Two are refused by the privacy gate as they stand and the third
# pins files that are not shipped; `tests/test_dataset.py` holds each reason to the file.
_POST_REVISION = {
    "availability.json": (
        "a dated check of the public registries (D124), not a result: it records URLs and "
        "the hosts of the code repository and the DOI registry, which the privacy gate "
        "refuses; in the code repository"
    ),
    "floor/report.json": (
        "the floor report (D125), post hoc: it rereads artifacts that are not shipped "
        "(study 4's, study 5's analysis and pilots) and its cell paths read as addresses "
        "without a domain, which the privacy gate refuses; in the code repository"
    ),
    "study6/design.json": (
        "design arithmetic for a study that is not registered and has no run (D127), not a "
        "result: it pins study 5's analysis and session pools, which are not shipped; in "
        "the code repository"
    ),
}
# Study 6S's files (D146, D148). Named before the runs so that no script is edited while
# they are made: a run records whether `scripts/` was clean.
_STUDY6S = ("pilots.json", "registered.json", "runs-sha256.json", "records.json", "confirm.json")
# Study 7S's files (D150, D152), likewise. `design-6s.json` is not a result of study 7S
# and `runs-archive.json` is a publication record, so both are placed separately below.
_STUDY7S = ("registered.json", "runs-sha256.json", "records.json", "confirm.json")
NOT_SHIPPED = {
    "stakes.json": (
        "derived stakes arithmetic for the public documentation, post hoc and not a study "
        "result; in the code repository"
    ),
    "study8/power.json": (
        "design arithmetic for a study that is not registered and has no run, not a result; "
        "in the code repository"
    ),
    "tau2/design.json": (
        "pre-freeze τ² retail design arithmetic for a study that is not registered and has "
        "no run, not a result; in the code repository"
    ),
    "verify/study5-runs-archive.json": (
        "the pin for the branch archive of study 5's raw run folders: a record about "
        "publication, not a result; in the code repository"
    ),
    "robustness/prior-tools-invalid-invocation.json": (
        "terminal invalid infrastructure evidence for the spent D166 invocation (D169/D170/D171): "
        "not a result artifact, not a comparison, and excluded from measurement data; "
        "in the code repository"
    ),
    **_POST_REVISION,
    "paper_versions.json": (
        "git blob ids of the paper's build sources at each paper tag (D134): a record about "
        "the release, not a result; in the code repository"
    ),
    "study6/registration-draft.json": (
        "the open owner decisions of a draft registration for a study that is not registered "
        "and has no run (D136), not a result; in the code repository"
    ),
    **{
        f"study6s/{name}": (
            "study 6S (D146): scripted sessions on the rig, registered by an AI assistant "
            "and not read by the owner, written after the dataset revision that carries "
            "study 5; held until the owner decides; in the code repository"
        )
        for name in _STUDY6S
    },
    "study6s/runs-archive.json": (
        "the pin for the branch archive of study 6S's raw run folders (D149): a record "
        "about publication, not a result; in the code repository"
    ),
    **{
        f"study7s/{name}": (
            "study 7S (D150): scripted sessions on the rig, registered by an AI assistant "
            "and not read by the owner, written after the dataset revision that carries "
            "study 5; held until the owner decides; in the code repository"
        )
        for name in _STUDY7S
    },
    "study7s/design-6s.json": (
        "the fit check, gate and estimator-free rules measured on study 6S's runs to design "
        "study 7S (D150), post hoc to study 6S and not a result of study 7S; in the code "
        "repository"
    ),
    "study7s/runs-archive.json": (
        "the pin for the branch archive of study 7S's raw run folders (D152): a record "
        "about publication, not a result; in the code repository"
    ),
    "release/pypi-diff.json": (
        "the measured difference between the PyPI wheel and this tree under one version "
        "number (D151): a record about the release, not a result; in the code repository"
    ),
    **{
        f"external/swehero-r78/{name}": (
            "the independently audited external fixed-frame controlled-loss measurement of "
            "pinned `ll_sa_hom` on SWE-Hero/OpenHands trajectories (D163), post hoc to every "
            "registration and not a result of this repository's studies: byte-identical frozen "
            "evidence whose lane paths the privacy gate counts under HOME_PATHS_KNOWN, and "
            "exclusion of foreign measurement material from the dataset; in the code repository"
        )
        for name in (
            "ACQUISITION.json",
            "FRAME.json",
            "REPLICATES.jsonl",
            "SUMMARY.json",
            "VALIDATION.json",
            "validation-report.md",
            "validation-audit.md",
            "MANIFEST.json",
        )
    },
    "sim_ll_bic_extended.json": (
        "simulated coverage of the opt-in estimator `ll_bic_extended` on the tables of "
        "`sim_coverage.json`, post hoc (D147), written after the dataset revision; in the "
        "code repository"
    ),
    "release/manifest.json": (
        "the hashes of a release bundle and of a build of this dataset at one commit, with "
        "a comparison against the published revision (D138): a record about the release, not "
        "a result, and it could not hold the hash of a build that held it; in the code repository"
    ),
    "study5/confirm.json": (
        "study 5's analysis; one set-aside reason quotes a local path with the owner's handle "
        "and a socket URL, which the privacy gate refuses; its per-run records ship as the "
        f"config `{STUDY5_CONFIG}`; {_S5_REPO}"
    ),
    "study5/posthoc2.json": (
        "two more post hoc descriptions of study 5 (D107), written after the dataset revision "
        f"that carries study 5; held for the next revision; {_S5_REPO}"
    ),
    "study5/posthoc3.json": (
        "the dependence between runs estimated and the runs set aside described, post hoc "
        "(D111, D112), written after the dataset revision that carries study 5; held for the "
        f"next revision; {_S5_REPO}"
    ),
    "study5/posthoc4.json": (
        "where the estimate's error comes from, an interval under bounded dependence and "
        "the limits on the design effect, post hoc (D118), written after the dataset "
        f"revision that carries study 5; held for the next revision; {_S5_REPO}"
    ),
    "robustness/study5-estimator-sensitivity.json": (
        "sensitivity checks on study 5's estimators from the per-run records, post hoc "
        "(D126), written after the dataset revision that carries study 5; held for the "
        f"next revision; {_S5_REPO}"
    ),
    "robustness/study5-posthoc5.json": (
        "the registered interval beside placebos of its width, post hoc (D129), written "
        f"after the dataset revision that carries study 5; held for the next revision; {_S5_REPO}"
    ),
    "robustness/study5-posthoc6.json": (
        "the estimate without the end state where each relay has its own outage, post hoc "
        "(D133), written after the dataset revision that carries study 5; held for the next "
        f"revision; {_S5_REPO}"
    ),
    "robustness/study5-outage-floor.json": (
        "two floors that know the rig (the other pools' hidden counts, the outage length) "
        "beside the registered estimate, post hoc (D141), written after the dataset revision "
        f"that carries study 5; held for the next revision; {_S5_REPO}"
    ),
    "study5/host/pmset-2026-11-16.txt": (
        "the power log of the machine that made study 5's runs (D112): a record of the "
        f"owner's laptop, not a result; {_S5_REPO}"
    ),
    "study5/pilot-round1.json": _S5_PILOT,
    "study5/pilot-round2.json": _S5_PILOT,
    "study5/pilot-round3.json": _S5_PILOT,
    "study5/pilot-round4.json": _S5_PILOT,
    "study5/pilot-repeats.json": _S5_PILOT,
    "study5/pilot-repeats-band.json": _S5_PILOT,
    "study5/pilot-rig.json": _S5_PILOT,
    "study5/pilot-recorded-ds.json": _S5_PILOT_HOST,
    "study5/pilot-recorded-glm.json": _S5_PILOT_HOST,
    "study5/pilot-recorded-mix.json": _S5_PILOT_RECORDED,
    "study5/pilot-recorded-rig.json": _S5_PILOT_RECORDED,
    **{
        f"study5/pools/{pool}/{name}": f"{reason}; {_S5_REPO}"
        for pool in STUDY5_POOLS
        for name, reason in _S5_POOL_FILES.items()
    },
    "rig-spikes/collector_kill.json": _S5_SPIKE,
    "rig-spikes/gateway_fields.json": _S5_SPIKE,
    "rig-spikes/retry_window.json": _S5_SPIKE,
    "rig/checkpoint.json": _S5_CHECKPOINT,
    "rig/checkpoint-first-round.json": _S5_CHECKPOINT,
    "robustness/study4-verdicts.json": f"study 4's verdicts; {_STUDY4_HOST}",
    "robustness/study4-replication-s4-qwen-backoffice.json": (
        f"study 4's second-model analysis; {_STUDY4_HOST}"
    ),
    "robustness/study4-adversary-s4-neutral.json": f"study 4's analysis; {_STUDY4_ADVERSARY}",
    "robustness/study4-adversary-s4-l2.json": f"study 4's analysis; {_STUDY4_ADVERSARY}",
    "robustness/study4-adversary-s4-qwen-bypass.json": f"study 4's analysis; {_STUDY4_ADVERSARY}",
    "robustness/bypass-counterfactuals.json": (
        "post hoc counterfactuals for the bypass study; in the code repository"
    ),
    "robustness/bypass-analysis-confirm.json": (
        "no-bypass reference for the bypass study; in the code repository"
    ),
    "robustness/bypass-verdicts-scripted.json": (
        "scripted check of the bypass verdict script; in the code repository"
    ),
    "robustness/bypass-analysis-bypass-scripted-10.json": (
        "scripted harness check for the bypass study; in the code repository"
    ),
    "robustness/bypass-analysis-bypass-scripted-30.json": (
        "scripted harness check for the bypass study; in the code repository"
    ),
    "robustness/baselines.json": "post-hoc v0.1.1 result; in the code repository",
    "robustness/baselines-bypass.json": "post-hoc v0.1.1 result; in the code repository",
    "robustness/new-loss.json": "post-hoc v0.1.1 result; in the code repository",
    "robustness/r-crosscheck.json": "post-hoc v0.1.1 result; in the code repository",
    "robustness/selection-coverage.json": "post-hoc v0.1.1 result; in the code repository",
    "thinning/confirm-heldout-fixed-episodes.json": (
        "the registered replay without the episode bootstrap, kept to source one paper sentence"
    ),
    "thinning/long-30.fixed-episodes.json": "byte-identical to thinning/long-30.json",
    "derived.json": "figures derived for the paper, not a measurement",
    "mnar-coverage-split.json": "splits strat_bic's coverage in "
    "thinning/confirm-mnar-hidden.json into refusals and finite intervals, for the paper",
    "thinning/confirm-plus-supp.json": "the 24-episode pool's thinning, summarised in "
    "hypotheses-supplement.json",
    "thinning/var-confirm-s1.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/var-confirm-s2.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/var-confirm-s3.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/var-supp-s1.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/var-supp-s2.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/var-supp-s3.json": "a loss-seed rerun summarised in supplement-variance.json",
    "thinning/confirm-heldout-strat.json": "not in this release",
    "thinning/long-30-strat.json": "not in this release",
    "thinning/mnar-diagnostics.json": "not in this release",
}
# A doc ships byte for byte or not at all, as a result does (D72). Two docs the card cites
# are refused by the privacy gate as they stand, and neither may be edited: the decision log
# is append-only and the registration is frozen. They stay in the code repository.
NOT_SHIPPED_DOCS = {
    "DECISIONS.md": (
        "the decision log: D84, D89 and D101 name the API host study 5's sessions were "
        "recorded through and D90 a path under a home directory, which the privacy gate "
        "refuses; in the code repository"
    ),
    "PREREG-STUDY5.md": (
        "study 5's frozen registration: it names the API host the sessions were recorded "
        "through and the code host its tag was pushed to, which the privacy gate refuses; in "
        "the code repository, pinned by sha256, freeze commit and tag"
    ),
}
SHIPPED_DOCS = (
    "PRE-REGISTRATION.md",
    "PREREG-TRANSFER.md",
    "PREREG-BYPASS.md",
    "PREREG-STUDY4.md",
    "TRANSFER.md",
)
# Copied byte for byte into the dataset's scripts/; standard library only.
SHIPPED_SCRIPTS = ("loss_sim.py",)
# Each pre-registration, by the doc that holds it.
PREREGISTRATIONS = (
    "PRE-REGISTRATION.md",
    "PREREG-TRANSFER.md",
    "PREREG-BYPASS.md",
    "PREREG-STUDY4.md",
)
# The tag a pre-registration was pushed under, where it has one.
PREREG_TAGS = {"PREREG-BYPASS.md": "prereg-bypass", "PREREG-STUDY4.md": "prereg-study4"}
# Study 5's registration is not shipped (NOT_SHIPPED_DOCS); the card gives its freeze commit,
# its signed tag and the sha256 of the repository's file, and the validator pins all three.
STUDY5_PREREG = "PREREG-STUDY5.md"
STUDY5_PREREG_TAG = "prereg-study5"
# Study 4's four runs, and the one model whose receipts are priced at another model's rates.
STUDY4_RUNS = ("s4-neutral", "s4-l2", "s4-qwen-backoffice", "s4-qwen-bypass")
OVERSTATED_SPEND_MODEL = "qwen3.8-flash"
# Diagnostic reruns, whose spend the card reports apart from the study's.
DIAGNOSTIC_RUNS = ("diag-7009", "diag-batch")
EPISODE_KEYS = {"seed", "ledger", "records", "n_calls", "n_tool_errors", "transcript"}
TRACE_PATH = "/var/log/agent_trace.jsonl"  # lacuna.envs.kernel.TRACE_PATH; checked below
_REQUEST_ID = re.compile(r"(request[_ -]?id\W{0,3})[0-9A-Fa-f][0-9A-Fa-f-]*", re.I)

# The independent, hand-rolled draw. It is not on the card any more; the build and the
# validator run it and require its numbers to equal the 0.5 line of LOSS_SIM_SNIPPET.
SNIPPET = """\
import json
import random
from collections import Counter

rows = [json.loads(line) for line in open("episodes/confirm.jsonl")]

# Capture histories by oracle linkage, bit w = witness w (0 trace, 1 gateway,
# 2 env), after one draw of the held-out fin_mid loss.
rng = random.Random(4242)
FINANCIAL = {"issue_refund", "cancel_order", "send_email"}
hist, n_true = Counter(), 0
for row in rows:
    seen = {e["id"]: 0 for e in row["ledger"]}
    for r in row["records"]:
        if r["oracle"] not in seen:
            continue
        if r["witness"] in (0, 1) and rng.random() < 0.5:
            continue
        if r["witness"] == 2 and r["op"] not in FINANCIAL:
            continue
        seen[r["oracle"]] |= 1 << r["witness"]
    hist.update(seen.values())
    n_true += row["n_true"]

# The floor, and Chapman's capture-recapture estimator (W1 x W2).
union = n_true - hist[0]
n1 = sum(c for h, c in hist.items() if h & 1)
n2 = sum(c for h, c in hist.items() if h & 2)
m12 = sum(c for h, c in hist.items() if (h & 3) == 3)
chapman = (n1 + 1) * (n2 + 1) / (m12 + 1) - 1
print(f"true N {n_true}  unseen by all {hist[0]}  union {union}  Chapman {chapman:.1f}")
"""

# The same loss draw through the shipped helper, at three drop rates; the 0.5
# line is the draw SNIPPET makes.
LOSS_SIM_SNIPPET = """\
import sys

sys.path.insert(0, "scripts")
from loss_sim import load, thin

rows = load("confirm")
for p in (0.2, 0.5, 0.8):
    out = thin(rows, drop={0: p, 1: p}, env_view="financial", seed=4242)
    print(p, out["unseen"], out["cells"])
"""


class UnknownRun(ValueError):
    """A run on disk has no entry in RUNS. Add one; never guess its phase."""


class BuildError(RuntimeError):
    """The artifacts disagree with RUNS or with themselves."""
