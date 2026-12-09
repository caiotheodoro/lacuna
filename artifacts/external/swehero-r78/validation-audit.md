# Independent adversarial audit — lacuna/SWE-Hero round78 validation

**Audit verdict: ACCEPTED.** The validation can govern publication and interpretation of this run. It independently corroborates the producer's controlled outcome, but that outcome is **negative/inconclusive**, not positive evidence: both intervals cover in all 512 replicates, there are zero discordant replicates, and the exact sign-test rendering is `1/1` with `p_value=1.0`.

This audit was offline and read-only with respect to the measurement tree. No production repository, git state, producer implementation, lane guard, input asset, or measurement artifact was modified. No network, secret, GPU, or paid service was used. No row payload is republished here.

## Audited objects

- Frozen design: `/home/ubuntu/repos/research-unit-campaign/quality940/round78/simple-redesign/lacuna/design-v2.md`
  - bytes `23723`; SHA-256 `1951209a794666e63bde8e1a0da3cc98ad63b590793e0eae021e95b82ba59969`
- Validator source: `/home/ubuntu/research-measurements/round78-lacuna-swehero-impl/validator/lacuna_swehero_validate.py`
  - bytes `55125`; SHA-256 `bcdc62787928272bdefa6868218726a38cf6598896f4e974136c7e1b16ab193e`
- Validation artifact: `/home/ubuntu/research-measurements/round78-lacuna-swehero-impl/run01/VALIDATION.json`
  - bytes `7113`; SHA-256 `cb0287ac4cf866d4da7843a800f35d83b071a928e4dfb8f755cc8c7a6e2eb5d5`
- Validation report: `/home/ubuntu/research-measurements/lacuna-swehero-r78/validation-report.md`
  - bytes `4834`; SHA-256 `91d5111d897c7523b890ef94ea790da671f41496f30a99f5e7ae89ce1ebd44f7`
- Producer source compared only for independence and semantic divergence:
  `/home/ubuntu/research-measurements/round78-lacuna-swehero-impl/producer/lacuna_swehero_measure.py`

## Asset and artifact integrity personally reverified

Read-only byte counts and SHA-256 values were recomputed:

| object | bytes | SHA-256 | audit result |
|---|---:|---|---|
| `asset.parquet` | 140913929 | `936b195ed11b2b9be2e60cf9cb274dfc2f31d07745cbd6144658da988ce295a9` | exact expected bytes/hash |
| `ACQUISITION.json` | 1656 | `77f0e130234bab7c3cb184a8b068ad4ff4d5ed0f8918fbd8044ccbe6cdd64497` | matches validation and summary records |
| `FRAME.json` | 968 | `a3e62fbf77a719d374497c5017d304520d2e76e26fe7da7067f30661258b8289` | matches validation and summary records |
| `REPLICATES.jsonl` | 312210 | `a2f7e329c2dd2f3185d0c04b61648ecdc3048beb2df33482354227b0ffedd277` | matches validation and summary records |
| `SUMMARY.json` | 2572 | `b6dbff718ae0be9f415e450fac604371fd1497586747618922e86d9b7109a52e` | canonical; self-hash absent as expected |

`VALIDATION.json` is canonical UTF-8 JSON: ASCII-only, sorted keys, compact separators, trailing newline, strict finite JSON. The validator's canonicality checks for the four producer artifacts were also consistent with the artifact bytes. `SUMMARY.json` cannot contain its own final hash; the report's `summary hash match None` is therefore not a defect.

The lane guard contains one acquisition-attempt marker for the measured producer hash and one extraction-started marker, both timestamped consistently with the single real run. No additional extraction lane was observed.

## Independence of implementation

The validator is not a copy/rename of the producer:

- It does not import or execute producer code; its only lacuna import is the object under test, `lacuna.estimators.sa_hom`.
- Producer and validator have different architectural decomposition. The producer is acquisition/lane-guard/write-oriented; the validator is recompute/compare/report-oriented.
- The validator is 1314 lines versus 794 producer lines, with distinct function sets and control flow. A raw source similarity check gave a very low whole-file textual similarity (`difflib` ratio about `0.009`). Expected small similarities exist in trivial frozen-spec functions such as lexical path normalization and the loss hash; those algorithms are dictated by the design.
- File timestamps are consistent with the validator source being written after producer artifacts existed (`SUMMARY.json` at 07:20:44 UTC, validator source at 07:31:20 UTC, `VALIDATION.json` at 07:32:49 UTC on 2026-12-09).

Caveat: organizational independence is partly self-attested. `VALIDATION.json` names the validator as `Devin independent-validator subagent`, but its `producer_implementer` field is `not inspected by validator`, and the report does not provide a unique producer-implementer identifier. This is a provenance-reporting weakness. It does not defeat implementation independence as audited here because the two implementations are structurally distinct and the temporal ordering is consistent.

## Validator correctness against the frozen design

Source review found the required independent recomputation surface present and materially correct:

- verifies retained asset byte count and SHA-256 before extraction;
- projects only the five frozen columns;
- implements structural row eligibility, strict JSON parsing with duplicate-member rejection at all nesting depths, mutation-command schema checks, immediate role-`tool` pairing, first-failure categories, and the first-96-eligible stop rule;
- implements lexical patch/tool-path normalization and exact W3 membership;
- assigns gapless frame-global action ordinals in row/trajectory order;
- implements the exact ASCII loss-domain string, first-eight-byte big-endian hash integer, and rational deletion test `5*x < 2^65`;
- constructs per-row and pooled eight-cell tables with cell zero forced to zero and passes `sa_hom(pooled, per_session)`;
- implements positive-infinity nullable-plus-flag encoding and rejects NaN/negative infinity;
- implements estimator and width-matched comparator coverage as specified;
- implements finite-before-infinite even-count medians over order statistics 255/256;
- implements the exact integer sign-test numerator and denominator;
- reads canonical producer artifacts only after independent recomputation in program order;
- compares frame counts/ordinals, exclusions, replicate indices, pooled tables, per-row-table hashes, unions, coverage bits, boundedness bits, estimator values under `1e-10` absolute-or-relative tolerance, infinite flags, discordance, exact p-value integers, primary verdict, and terminal classification.

The object-under-test tree was independently hashed using the producer's tree algorithm and matches the sealed producer constant:

- producer-algorithm tree SHA-256 `1abbe481c772192bdc09122d96f2383a9c9c3477773b40253371922270cb163b`
- validator-reported validator-algorithm tree SHA-256 `4355855e61aaec2d176f0553f7c6b6f507953b4dff6431f358cfe6b66adec52a`
- pinned commit recorded in both producer summary and validation: `933c27d5a4e0816c56ff614405c540da68c6c037`

The validator uses a different but transparently described tree-hash algorithm and does not itself enforce the producer's sealed-tree constant before import. In this run the venv had no preinstalled `lacuna` module and the physical tree matches the pinned copy, so this is a hardening gap rather than an identity failure in the controlled evidence.

## Personal rerun and independent recomputation

The original validator is deliberately write-once and is not idempotent in place: both `VALIDATION.json` and `validation-report.md` already existed, so direct rerun would have conflicted with the original outputs. I therefore copied the needed tree to `/tmp/lacuna-r78-validation-audit-run`, redirected only scratch path constants in the scratch copy, removed no original file, and ran the copied validator there. It exited `0` and printed `EXACT_AGREEMENT`. The scratch run's independent recomputation section, all agreement requirement booleans, mismatch count (`0`), verdict, terminal status, and fatal-error field were exactly equal to the original validation artifact. Scratch resource use was wall `3.165046617970802` seconds and peak resident `350355456` bytes, below the same caps.

Because rerunning the same source does not prove semantic correctness, I also performed a separate read-only audit recomputation in `/tmp/lacuna-r78-audit-spotcheck.py`:

- independently parsed the first 96 admitted rows without emitting payloads;
- reproduced action count `N=1049` and W3 capture count `0`;
- recomputed all 512 loss/capture tables, union counts, and per-row-table hashes;
- found `0` mismatches among all 512 produced replicate rows;
- spot-invoked the pinned estimator for replicates `0` and `511` and confirmed the encoded positive-infinite point/upper interval and finite lower-bound behavior.

A separate artifact-only arithmetic check recomputed from `REPLICATES.jsonl`:

- replicate count `512`;
- estimator coverage count `512`;
- comparator coverage count `512`;
- `w=0`, `l=0`, `d=0`;
- exact numerator/denominator `1/1`;
- union-count coverage count `0`;
- trust-trace and union-bound descriptor counts `512`;
- no nullable/infinite encoding inconsistencies in the produced replicate rows.

## Resource and effort accounting

The original validation ledger reports wall `4.977121053962037` seconds, user CPU `4.01` seconds, system CPU `0.88` seconds, and peak resident `781099008` bytes, within the 30-minute and 2-GiB caps. CPU affinity to one logical processor was successful. Bytes downloaded were zero, consistent with offline validation. Monetary cost, model inferences, and human labels are zero as designed, with electricity/upstream/maintainer/embodied compute labelled exclusions.

`bytes_written` is reported as zero with an explicit scope `before VALIDATION.json write`; the report separately gives final artifact bytes. This circular self-inclusion problem is disclosed rather than hidden. `command_count=0` is best read as no subprocess/command invocations inside the validator, not as a denial that the validator itself was invoked; the frozen design does not define the term more precisely. These are accounting caveats, not evidence of dishonesty.

## Payload audit

No row payload publication was found in `FRAME.json`, `REPLICATES.jsonl`, `SUMMARY.json`, `VALIDATION.json`, or `validation-report.md`. The artifacts contain row ordinals, aggregate counts, capture tables, table hashes, estimator summaries, environment hashes, and effort metadata. The ordinals are explicitly permitted by the design. Recursive key inspection found no embedded instance IDs, repository names, prompts, trajectory/message text, tool arguments or outputs, patch bodies, repository content, benchmark outcomes, or model outputs. The only payload-like key names are exclusion-category labels such as `message shape` and `argument JSON/schema`, not payloads.

## Terminal and verdict interpretation

The report stays within design §8. In particular, it does **not** claim positive evidence. `EXACT_AGREEMENT` and validation terminal `OK` mean only that independent recomputation exactly agreed and completed normally. The controlled scientific result remains:

- `N=1049`
- W3 capture count `0`
- estimator coverage `512/512`
- comparator coverage `512/512`
- discordance `0`
- exact sign-test numerator/denominator `1/1`
- primary verdict `NEGATIVE_OR_INCONCLUSIVE`

Because W3 capture is zero, the pinned estimator is in its unbounded regime throughout this run; the width-matched union-anchored placebo is also unbounded and covers. This is not a rescue analysis and not evidence of estimator superiority. It is exactly the negative/inconclusive fixed-frame outcome the frozen design requires be reported.

## Non-blocking residual observations

1. The validation report does not uniquely identify the producer implementer; independence is partly attestation-based even though implementation comparison strongly corroborates separate construction.
2. The validator does not verify the sealed object-tree hash before import, nor guard against a hypothetical preloaded foreign `lacuna` module. The actual venv had no such module and the tree matches the pinned copy.
3. The validator is write-once/non-idempotent in place. That is compatible with artifact immutability but requires scratch redirection for audit reruns.
4. Deeply recursive argument JSON could raise `RecursionError` outside the validator's row-level parse-failure catch. No such row occurred in the admitted frame, so the controlled result is unaffected.
5. The validator would treat a frame-infeasible or asset-invalid lane as validator-incomplete rather than independently validating a correct negative operational artifact. The actual lane is feasible and byte-verified, so this does not affect this run.
6. Positive/negative infinity flagged values are compared by flag and finite-value tolerance, but the comparison helper does not separately enforce that every infinite-flagged produced value is JSON `null`. The actual artifacts were checked and use the required null-plus-flag encoding.
7. The binary-search boundary use of floating `p_value <= 0.05` is not an exact rational comparison in principle. Here `p=1`, far from the threshold, so the verdict is unaffected.

## Conclusion

No blocking defect was found. The validation artifact and report can govern publication/interpretation of this run, provided the interpretation is the frozen narrow one: independently confirmed exact agreement on a **negative/inconclusive fixed-frame controlled-loss measurement**, with no positive estimator-placement claim and no broader natural-loss, production, benchmark, population, or causal-truth claim.
