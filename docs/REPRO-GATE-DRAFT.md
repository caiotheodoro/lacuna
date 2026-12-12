# Reproduction evidence boundary — deletion semantics

This is not an official `docs/DECISIONS.md` entry and not a gate design; no owner
action or evidence is implied by it. It records the minimal semantics now implemented by the
lane-owned reproduction machinery.

**No reproduction evidence exists in this repository.** No counted hosted ledger,
fixed-N denominator, first-reference object, replacement-attempt rule, container
reference fixture, canonical-preimage layer, output-digest count, portability claim,
owner approval, external attestation, or upgrade of green CI rows is created or implied.

## Minimal semantics

Reproduction evidence is either externally attestable exact bytes or absent. A
repository file can index or describe such evidence, but copied rows, embedded hashes,
self-reported CPU models, workflow success marks, and artifacts uploaded by the same
job are operational provenance only. They do not prove occurrence, completeness,
hardware truth, byte custody, immutability, or independent retrievability.

`scripts/repro_headline.py` has exactly one deterministic comparison: a rerun against
the already committed registered artifacts `artifacts/thinning/confirm.json` and
`artifacts/hypotheses.json`. There is no privileged reference class. Its verdicts are:

| condition | outcome | exit |
|---|---|---:|
| no failures, no hypothesis mismatches, no drift | `exact` | 0 |
| no failures or hypothesis mismatches, with in-envelope drift | `envelope` | 0 |
| any failure or hypothesis mismatch | `failed` | 1 |
| drift under `--strict` | `failed` | 1 |

Impossible combinations are malformed input, not admissible variants. Every lane-owned
parser or verifier command boundary is fail-closed: pass exits 0; a defined negative
comparison exits 1; absent, malformed, unknown-shaped, incomplete, blocked, or
internally inconsistent input or setup exits 2 without an uncaught automation
exception.

## Operational diagnostics are not evidence

`scripts/repro_gate.py` emits a regression projection from an already written report.
The projection and the informational workflows are diagnostic/regression provenance
only. They create no enforcement, hosted measurement, container execution, counted
target, scientific portability claim, or evidence. Historical workflow rows remain
non-countable diagnostics and are never retroactively upgraded.

The container Dockerfile is unresolved and blocked preparation text only. No input
digest was fetched or fabricated, no output digest exists, and no container run is
authorized by this document. Removing or restructuring the Lane 6-owned `Makefile`
reference dependency remains an interface request for Lane 6/owner governance; this
lane does not edit the Makefile.

## Verification status vocabulary

These statuses are distinct:

- **machinery**: local code can parse, check, compare, and fail closed;
- **nonconforming machinery**: the machinery does not satisfy the pinned-analysis
  requirements for independent verification;
- **operational attestation**: a job- or operator-produced record whose external
  facts are not independently established here;
- **independently re-derivable evidence**: externally retrievable exact input bytes
  and pinned analysis inputs are sufficient for an independent verifier to rederive
  the compared outputs.

Study 5 verification machinery includes an analysis commit and registered lock pin,
but this lane neither fetched the release asset nor produced a verification outcome.
Studies 6S/7S remain **nonconforming machinery**: their historical pins lack analysis
commit/lock data and the verifier executes analysis from the current checkout. Those
pins are not rewritten or hidden here. Study 8 remains an inactive interface shape;
no dependency is satisfied and no raw artifact is fabricated.

The external-attestation boundary is explicit: registry honesty, image build or run
occurrence, hosted-job authenticity, output-byte custody, attempt completeness, CPU
diversity truth, archive retrievability or immutability, and owner branch protection
are not established by local schema validation, hashes copied beside data, or green
CI. Universal cross-hardware portability is not established by any opportunistic
finite sample.
