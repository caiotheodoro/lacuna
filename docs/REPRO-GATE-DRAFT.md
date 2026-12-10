# Reproduction gate — pre-evidence decision-entry draft

This is not an official `docs/DECISIONS.md` entry. It must not be added to the
log until the probe facts exist, because the required entry has to report them.

Draft text scaffold:

"Before the first counted container job, this entry fixes the container recipe,
the CPU-probe requirement, and the gate rule: 20 counted hosted container jobs,
all exit 0, all byte-equal to the first counted reference in outcome, failures,
hypothesis mismatches, drift and nonconverged replicates, with at least two CPU
models observed. D121's envelope and `artifacts/thinning/confirm.json` are not
touched. If a counted job differs, the leg stays informational and the entry
recording it says so."

Blocked before the real entry:

- hosted probe jobs and their CPU models;
- pinned public base-image/uv digests;
- the first counted `container_reference.json` produced by the hosted job, with
  its exact path added to `repro/Dockerfile.dockerignore` in the same change (no
  test tree enters the repro context before then, and no reference is fabricated);
- 20 counted jobs across at least two CPU models;
- appending real `hosted_runs.json` rows;
- `enforce: true` and the owner branch-protection setting.

No hosted evidence exists in this branch.

## Informational replay-projection harness

`scripts/repro_gate.py` reads an already written `repro-report.json` and emits a machine-readable regression projection. It does not rerun the replay, write a container reference, change the workflow, or make any leg a gate; counted failures are limited to the registered non-sensitive thinning cells and the H1/H2/H4 passed/detail surfaces.

Coupled-configuration sensitive-estimator mismatches, H3 dependence mismatches, aggregate `all_passed`, and sensitive-estimator nonconvergence stay in the informational inventory with explicit reasons. The harness is pre-owner-decision scaffolding only; it creates no hosted rows, efficacy evidence, numerical-independence evidence, or owner approval.
