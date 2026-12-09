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
- future artifact schema checks;
- Docker/R text generation and a pinned argument manifest without pulling or
  executing anything.

## Blocked before any result

- Pulling/building the R base image, installing CRAN packages and GSL.
- Choosing and verifying the Posit Package Manager snapshot URL.
- Running MultipleSystemsEstimation, LCMCR, Rcapture or dga.
- `artifacts/robustness/prior-tools-h2h.json` and every comparative conclusion.
- R-side `check_extended_MLE` agreement. Lacuna-side recomputation is prepared
  but cannot be compared until the R output lawfully exists.
- The `docs/RELATED-WORK.md` rewrite's artifact-pointing rows.

Trigger: authorization to use pinned public external package/image assets,
then a dated pre-outcome decision entry before the first R run.
