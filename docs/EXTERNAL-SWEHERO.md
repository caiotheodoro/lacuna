# External fixed-frame controlled-loss measurement: SWE-Hero/OpenHands trajectories

**Post hoc to every registration in this repository.** This measurement was designed,
run and independently validated outside this tree by other agents in December 2026, and
integrated here as bounded negative/inconclusive evidence (see the dated entry in
`docs/DECISIONS.md`). It is not a registered lacuna study, has no registered criterion
of this repository, and changes no registered verdict.

Every number on this page is read from the byte-identical frozen artifacts in
`artifacts/external/swehero-r78/`, whose SHA-256 values are proved by
`tests/test_external_swehero.py`; the same numbers are generated into
`MEASUREMENT_CARD.json` (`external_swehero_r78`) by `scripts/make_card.py` from those
artifacts. Nothing here is typed from memory.

## What it is

An independent research-unit campaign asked the question study 7S left open — whether
the registered estimator's interval *placement* adds anything over a width-matched
union-anchored placebo that estimates nothing — on externally generated action material
rather than this repository's own rig:

- **Frame:** the first 96 structurally eligible rows of one pinned shard
  (`data/train-00013-of-00014.parquet`) of the public dataset
  `nvidia/SWE-Hero-openhands-trajectories` (revision `150bc119e52c647216fce285fd801f16b6fd745b`,
  CC-BY-4.0), frozen before row access in a design of the campaign tree
  (`quality940/round78/simple-redesign/lacuna/design-v2.md`, SHA-256
  `1951209a794666e63bde8e1a0da3cc98ad63b590793e0eae021e95b82ba59969`).
- **Unit:** execution-paired mutation-editor invocations in those trajectories;
  N = 1049 (`artifacts/external/swehero-r78/SUMMARY.json`, `FRAME.json`).
- **Witnesses:** W1 the assistant tool-call record, W2 the paired tool-response message,
  W3 a coarse final-patch path-overlap proxy. Loss is measurement-controlled: each of
  W1/W2 is deleted independently at nominal probability 0.4 by a frozen hash process,
  in 512 replicates.
- **Object under test:** `ll_sa_hom` pinned at lacuna commit
  `933c27d5a4e0816c56ff614405c540da68c6c037`, invoked unmodified.
- **Comparator:** a width-matched union-anchored placebo interval that estimates nothing.

## The outcome, exactly as the artifacts encode it

From `artifacts/external/swehero-r78/SUMMARY.json` and the independently recomputed
endpoint of `artifacts/external/swehero-r78/VALIDATION.json`:

- Independent re-computation verdict: **EXACT_AGREEMENT**, mismatch count 0, terminal
  status `OK`; every controlled-evidence agreement requirement of the frozen design held.
- N = 1049; rows examined 96, rows eligible 96; W3 capture count **0**.
- Estimator coverage: **512 of 512** replicates. Comparator coverage: **512 of 512**.
- Discordant replicates: **0** (estimator-covers/placebo-misses 0, the reverse 0).
- Exact sign test: numerator/denominator **1/1**, p = 1.0.
- Primary verdict: **NEGATIVE_OR_INCONCLUSIVE**. Positive evidence: false.
- Floor descriptors: `union_count` covers 0 of 512, `trust_trace` 512 of 512,
  `union_bound` 512 of 512.

The independent adversarial audit of the validation (`validation-audit.md` in the same
package) is **ACCEPTED** and governs this reading; it re-verified the asset hash, the
artifact hashes, the independence of the validator's construction, reran the validator
in a scratch tree, and recomputed the frame, the capture tables and the endpoint
arithmetic itself.

## How to read it — and how not to

This is **not positive evidence and not estimator superiority**. Because the W3
path-overlap witness captures zero invocations in this frame, the pinned estimator is
in its unbounded regime throughout the run, and the width-matched placebo — anchored at
the union count and widened by the same infinite width — is unbounded with it. Both
intervals therefore cover in every replicate, there is no discordance for the sign test
to consume, and the frozen endpoint rule returns negative/inconclusive exactly as
designed. The measurement does not separate the estimator from its width, and it does
not refute the estimator either: it is evidence about this narrow instrument and
construct, not proof that `ll_sa_hom` never adds placement.

Forbidden readings, per the frozen design's claim cap
(`SUMMARY.json`, `claim_cap`): no natural telemetry loss, no population inference beyond
the fixed frame, no benchmark-outcome validity, no production validity, no causal truth
independent of the transcript. Further limits the design itself discloses: the oracle
is self-referential (truth and complete witnesses are parsed from the same upstream
trajectory); W3 is a coarse path-level proxy with no invocation-level persistence,
net-effect, collapse or revert semantics; one vendor corpus, one shard, one modality.

## Provenance and the payload boundary

The evidence package `artifacts/external/swehero-r78/` holds, byte-for-byte:
`ACQUISITION.json`, `FRAME.json`, `REPLICATES.jsonl`, `SUMMARY.json`, `VALIDATION.json`,
`validation-report.md`, `validation-audit.md` (hashes in `MANIFEST.json` there).
The retained upstream shard `asset.parquet` is **not** in this repository and never
will be: it is row-bearing, and it is public and byte-identical at its pinned URL.
No producer or validator source is copied. The artifacts contain row ordinals,
aggregate counts, capture tables, table hashes and effort metadata only — no prompts,
instance ids, repository names, trajectory or message text, tool arguments or outputs,
patch bodies, benchmark outcomes, or model outputs — and `tests/test_external_swehero.py`
fails if any such payload-shaped content ever appears in the package.

Relation to this repository's own evidence: study 5's post hoc placebo
(`artifacts/robustness/study5-posthoc5.json`) and study 6S/7S's comparator readings
already weakened the placement claim on this tree's own material; this external
measurement is consistent with that weakness on material this repository did not
generate, under a design this repository did not write, validated by an implementer
independent of the producer.
