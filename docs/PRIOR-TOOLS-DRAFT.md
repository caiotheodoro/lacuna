# Prior capture-recapture tools head-to-head — pre-outcome draft

This is a post hoc protocol draft outside `docs/PREREG-*.md` and outside the
official decision log. It is not a registered protocol and no R/package/container
measurement has run.

## Draft decision-entry text for the future authorized run

"Post hoc: the study tables were already seen; the prior tools' output was
not. Before the first R run this entry fixes the committed tables, tool
versions, package snapshot, arguments, scoring rule, bootstrap seed, decision
rule and existence-agreement comparison. No tool output has been inspected."

The actual entry may be added to `docs/DECISIONS.md` only when the snapshot,
image and asset authorizations are fixed, and before the first R execution.

## Protocol object implemented offline

`scripts/prior_tools_h2h.py` now implements:

- extraction of the committed analysed `s1` tables from studies 5, 6S and 7S;
- byte-preserving copies of committed `ll_sa_hom` rows, never recomputation;
- interval-score pairing, sign-test counting and deterministic paired bootstrap;
- unbounded rows for future tool errors, with infinite interval score;
- coverage rows with the planned-run intention-to-treat denominator beside the
  analysed-run conditional denominator, each explicitly named;
- exact MLE-existence recomputation for the eight identifiable three-witness
  models, using the hierarchical labels already used by the R cross-check;
- deep future-artifact schema validation: exact required keys, scalar types,
  hexadecimal digest forms, pinned package versions and arguments, nonnegative
  count tables with cell zero fixed at zero, interval-row cross-field checks,
  unique `(study, run)` rows, consistent planned counts and boolean existence
  maps;
- `--check` deterministic recomputation of everything derivable offline from
  the per-table rows: committed-input equality and hashes, paired differences,
  seeded bootstrap intervals, sign summaries, coverage rows and every
  table/model existence-agreement row. R-generated per-table tool outputs are
  inputs to that check, never regenerated or invented here;
- Docker/R text generation and a pinned argument manifest without pulling or
  executing anything.

The paired bootstrap uses the repository's linear percentile convention. Its
interpolation is carried out in exact rational arithmetic over finite endpoints,
with extended-real endpoints explicit because an infinite interval-score penalty
is never capped. Interpolation between opposite infinities is undefined rather
than silently ordered. A mean or bootstrap resample containing both positive
and negative infinite differences is likewise undefined, and any undefined
bootstrap draw closes that interval instead of being dropped or ordering the
infinities by implementation accident.

The only runner input fixed here is `--write-estimation-input`: a deterministic
LF-terminated ASCII CSV with header
`study,run,table_index,c0,c1,c2,c3,c4,c5,c6,c7`, one row per committed analysed
table in extraction order, exact integer count formatting, and cell zero copied
in its structurally zero form. The file is **truth-limited, not cryptographically
blind**: it omits truth, union counts, estimator rows, intervals, scores,
coverage, seeds, targets and `ll_sa_hom`, but the public artifacts contain the
source rows. The future runner must therefore receive only this CSV in an
isolated environment and must not have repository access during estimation.
The writer refuses to overwrite an existing output path and reports the exact
bytes' SHA-256 with the row count; assembler, output schema, provenance ancestry
and R invocation semantics remain unfixed until the authorized pre-outcome
entry.

The future artifact's per-table rows carry the committed input fields plus
`tools.{mse,lcmcr,rcapture,dga}` interval rows and
`existence.mse[model]` raw `check_extended_MLE` status integers. In that R
function's status, bit 1 is failure of the Fienberg–Rinaldo existence condition
and bit 2 is the separate rank/identifiability failure, so statuses 0 and 2 are
existence-positive. `readings` carries the derived comparison objects for each
tool; `existence_agreement` is the derived row per table and model, retaining
`mse_status` beside the decoded existence bit. Both derived surfaces are
checked by recomputation, not trusted.

## Blocked before any result

- Pulling/building the R base image, installing CRAN packages and GSL.
- Choosing and verifying the Posit Package Manager snapshot URL.
- Running MultipleSystemsEstimation, LCMCR, Rcapture or dga.
- `artifacts/robustness/prior-tools-h2h.json` and every comparative conclusion.
- R-side `check_extended_MLE` agreement (MultipleSystemsEstimation). Lacuna-side
  recomputation is prepared but cannot be compared until the R output lawfully
  exists.
- The `docs/RELATED-WORK.md` rewrite's artifact-pointing rows.

Trigger: authorization to use pinned public external package/image assets,
then a dated pre-outcome decision entry before the first R run.

## Historical-status note (D169)

This draft remains historical design material and is not live authorization. The
single D166 invocation is terminal invalid infrastructure evidence and supplies no
raw output, tool outcome or comparison. Any future second attempt requires separately
registered owner-authorized pre-outcome governance and is a different measurement;
issue #12 remains open.
