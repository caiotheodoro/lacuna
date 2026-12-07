# Public claim diff after studies 6S and 7S

This file is the claim-level correction surface for the public artifacts. It is not a
new result table and it quotes no measurements from memory. The numeric provenance is
`artifacts/study5/`, `artifacts/study6s/`, `artifacts/study7s/`, the generated macros in
`paper/study67_macros.tex`, `MEASUREMENT_CARD.json` and `tests/claims_map.json`.

| public claim surface | corrected reading | binding artifacts/tests |
|---|---|---|
| reliability clearance | **Withdrawn.** The evidence is a boundary and failure map. Study 6S's benign-loss pass did not replicate in study 7S. | `artifacts/study6s/confirm.json`, `artifacts/study7s/confirm.json`, `paper/study67_macros.tex` |
| study 5 live-rig row | Scoped to the registered rig, task family, outage process and integrity exclusions. Coverage is not placement and not external validity. | `artifacts/study5/confirm.json`, `artifacts/robustness/study5-posthoc5.json` |
| fixed-rule comparators | The fixed rules are within-family comparators/heuristics. Their pressure prevents a naive estimator-success reading; they are not validated deployment baselines. | `artifacts/study7s/confirm.json` |
| outage-line/placebo rows | Width-matched and rig-informed descriptions show that coverage alone does not establish estimator skill. | `artifacts/study7s/confirm.json`, `artifacts/robustness/study5-posthoc5.json` |
| quiet fit check | A quiet check is not reassurance; the missed-failure counts stay beside every use of the check. | `artifacts/study7s/confirm.json`, `docs/STUDY7S.md` |
| external validity | None is claimed. EV-1 is blocked protocol plus partial offline prototypes only until its owner, host, operator, cost, licensing, enforcement and power gates are independently evidenced. | `docs/EV1-READINESS.md`, `artifacts/ev1/readiness.json` |
| immutable raw archive | None is claimed. Already-public evidence is governed by licensing, privacy, persistence, supersession and takedown rules. | `docs/ARCHIVE-GOVERNANCE.md`, `scripts/raw_archive_verify.py` |
| corrected release | None is published. The tree remains version 1.0.0 with the not-the-wheel warning; any future 1.0.1 is prepared-not-published until live PyPI verification. | `docs/RELEASE.md`, `scripts/lock_diff.py`, `src/lacuna/__init__.py` |
| reproduction | Registered headline reproduction and supported-path stable reproduction are separate gates. Neither proves bitwise portability nor external validity. | `docs/REPRODUCE.md`, `artifacts/repro/stable-report.json` |

Any public text that uses these rows as a positive reliability, external-validity,
immutable-archive or release claim fails `tests/test_public_coherence.py` or the existing
claim gates. Artifact consistency is not independent truth; it is the minimum coherence
condition. Raw-archive re-verification and independent review remain separate gates.
