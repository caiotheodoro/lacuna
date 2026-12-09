# lacuna/SWE-Hero round78 independent validation report

## Verdict

- Independent re-computation verdict: `EXACT_AGREEMENT`
- Validation terminal status: `OK`
- Mismatch count: `0`
- Fatal validator error type: `None`

## Exact controlled-evidence agreement requirements

- `capture_tables_union_counts_and_coverage_exact`: `True`
- `discordance_and_exact_sign_test_exact`: `True`
- `estimator_values_within_1e10_and_flags_exact`: `True`
- `frame_counts_and_ordinals_exact`: `True`
- `normal_completion_within_budget`: `True`
- `primary_verdict_and_terminal_classification_identical`: `True`

Exact agreement was required for frame ordinals/counts, exclusion counts, integer capture tables, union counts, coverage bits, discordant counts, and the exact sign-test numerator/denominator. Finite estimator point/interval values were required to agree within `1e-10` absolute or relative tolerance, with exact infinite flags, boundedness, and coverage. Validator normal completion within the frozen resource budget was also required.

## Independent endpoint arithmetic

- `N`: `1049`
- estimator coverage count: `512`
- comparator coverage count: `512`
- discordant estimator-covers/placebo-misses `w`: `0`
- discordant comparator-covers/estimator-misses `l`: `0`
- discordance `d`: `0`
- exact sign-test numerator/denominator: `1` / `1`
- primary verdict: `NEGATIVE_OR_INCONCLUSIVE`

## Commands

The validator was invoked offline as:

```sh
PYTHONDONTWRITEBYTECODE=1 /tmp/lacuna-swehero-r78-venv/bin/python /home/ubuntu/research-measurements/round78-lacuna-swehero-impl/validator/lacuna_swehero_validate.py
```

No network, GPU, secret, paid service, or additional measurement run was used. No producer artifact or the retained asset was mutated.

## Hashes

- asset bytes: `140913929`; SHA-256 `936b195ed11b2b9be2e60cf9cb274dfc2f31d07745cbd6144658da988ce295a9`; expected match `True`
- `VALIDATION.json` bytes: `7113`; SHA-256 `cb0287ac4cf866d4da7843a800f35d83b071a928e4dfb8f755cc8c7a6e2eb5d5`
- `ACQUISITION.json` bytes: `1656`; SHA-256 `77f0e130234bab7c3cb184a8b068ad4ff4d5ed0f8918fbd8044ccbe6cdd64497`; canonical `True`; summary hash match `True`
- `FRAME.json` bytes: `968`; SHA-256 `a3e62fbf77a719d374497c5017d304520d2e76e26fe7da7067f30661258b8289`; canonical `True`; summary hash match `True`
- `REPLICATES.jsonl` bytes: `312210`; SHA-256 `a2f7e329c2dd2f3185d0c04b61648ecdc3048beb2df33482354227b0ffedd277`; canonical `True`; summary hash match `True`
- `SUMMARY.json` bytes: `2572`; SHA-256 `b6dbff718ae0be9f415e450fac604371fd1497586747618922e86d9b7109a52e`; canonical `True`; summary hash match `None`
- validator source SHA-256 `bcdc62787928272bdefa6868218726a38cf6598896f4e974136c7e1b16ab193e`
- object-under-test tree SHA-256 `4355855e61aaec2d176f0553f7c6b6f507953b4dff6431f358cfe6b66adec52a` (`SHA256 over sorted relative paths and file bytes with 64-bit length framing; __pycache__ excluded`)

## Resource and effort use

- wall seconds: `4.977121053962037`
- user CPU seconds: `4.01`
- system CPU seconds: `0.88`
- peak resident bytes: `781099008`
- bytes downloaded: `0` (offline validation)
- bytes read: `141231335`
- bytes written before `VALIDATION.json`: `0`
- external monetary cost: `0`
- model inference count: `0`
- human-label count: `0`

## Mismatches

No mismatches were detected.

## Limitations

- This validates agreement for one frozen fixed frame under measurement-controlled witness deletion; it does not validate natural telemetry loss, population inference, benchmark outcomes, production behavior, or causal truth independent of the transcript.
- The oracle is self-referential: truth and complete witnesses are parsed from the same upstream trajectories, as disclosed by the frozen design.
- W3 is only coarse final-patch path-overlap evidence and does not encode invocation-level persistence, successful edits, net effect, collapse, or revert semantics.
- The validation is offline and artifact-bound. It verifies exact recomputation and artifact consistency, not upstream dataset quality or representativeness.
- `bytes_written` inside `VALIDATION.json` is scoped before that artifact's own write; final validation artifact bytes are reported above.

## Independence attestation

This validator was implemented by a separate Devin subagent from the frozen design at `quality940/round78/simple-redesign/lacuna/design-v2.md`. The producer implementation `/home/ubuntu/research-measurements/round78-lacuna-swehero-impl/producer/lacuna_swehero_measure.py` and implementation reports/audits were not opened, read, imported, executed, copied, or adapted. The pinned estimator tree was used only as the object under test. Canonical `ACQUISITION.json`, `FRAME.json`, `REPLICATES.jsonl`, and `SUMMARY.json` were read only after independent recomputation logic was implemented, and solely for comparison.
