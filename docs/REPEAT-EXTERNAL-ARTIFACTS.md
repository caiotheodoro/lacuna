# External artifact references and repeat agreement packets (D295)

This page is the reader-integration design for repeated clone evidence whose full report
artifacts remain outside the tracked tree. It is evidence of no run. The implementation
is `scripts/repeat_external_artifacts.py`; the focused rehearsal is
`tests/test_repeat_external_artifacts.py` on synthetic reports.

## The rule that cannot be weakened

An external artifact reference is an index. It is never evidence by itself, never an
attempt, and never a second run. A repeat agreement packet is process metadata. Neither
one can make `repeated` or `repeated-agree` true.

Those claims are still answered only from artifact bytes:

- `scripts/evidence_completeness.py` reads records committed under the evidence rules;
- `scripts/evidence_out_of_tree.py` reads report files handed to it as `FILE` arguments;
- `scripts/repro_repeat.py` compares the bodies of reports, not references to them.

If the bytes are absent, the answer is not evidence; it is "not shown here".

## What a packet preserves

`make repeat-external-artifacts FILES="A B" OUT=PACKET` reads two or more external clone
reports and writes compact canonical JSON. The load and scheduling criteria of
`repro_repeat` (`--repeat-counts` or the individual flags) are fixed before collection,
stored in the packet, and used again by verification. For every artifact it preserves the name,
byte count and byte SHA-256, canonical JSON digest, measured-value digest, environment
digest, commit and verdict. The packet also preserves the comparison outcome and the
agreements, differences, absences, load section and criteria of `repro_repeat`, while
seconds and condition details are digest-bound rather than copied as evidence.

The continuity block binds four digests: the artifact chain, the full comparison, the
result identity, and the chain id. The packet's own `packet_sha256` is computed with that
field null, so a committed packet can be checked without trusting its filename or its
position in the tree. A `--previous` packet may continue only the same chain; a new run
begins a new chain rather than rewriting continuity.

`make repeat-external-artifacts-verify PACKET=packet FILES="A B"` re-reads the artifact
bytes, recomputes the reference digests and the comparison, and reports any substitution,
missing file, extra file or digest break. Success means continuity was reproduced. It
does not mean the artifacts are evidence, that they came from real runs, or that a claim
moved.

## Placement and reader integration

The packet pattern is `tests/fixtures/repro/repeat_agreement_*.json`. It deliberately
does not overlap `tests/fixtures/repro/fresh_clone*.json`, the run-record pattern. The
writer refuses a run-record path. `scripts/release_evidence.py` classifies the packet
pattern as registration-shaped metadata, not as a record, so a packet in an evidence
commit does not make the records it accompanies stale; registration checks its schema,
self-hash and explicit non-evidence flags. The packet is not in the generated
registration table because it cannot be regenerated from the tree alone: its whole point
is that the payload bytes are outside the tree.

`evidence_completeness` may print committed packets under `repeat_agreement_packets` as
process metadata only. The claims are computed before and independently of that list. A
packet that reads cleanly is still counted for nothing; a malformed packet is a
registration problem, not negative evidence.

`evidence_out_of_tree` needs no reference substitution mode. Its existing `FILE`
interface is the evidence interface: bytes must be supplied again before `repeated`,
exactness or dataset equality can be read. This absence of a mode is deliberate. It
removes the failure mode in which a hash in a small file is treated as a run.

## Limits

Digest continuity is not provenance. It shows that the bytes presented later are the
bytes indexed earlier and that the comparison is reproducible from them. It does not
show who wrote the bytes, that a clone ran, that the machine was quiet, or that the
reports are independent. Those questions remain with the run records, the load and
disclosure fields, and the evidence-order rules.
