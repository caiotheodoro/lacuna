# Release prefreeze draft — not a release

This file is preparation text only. It is not an owner decision, not a release
announcement, not a registration, and not evidence of publication. No 1.0.1
version bump, `uv.lock` edit, signed tag, upload, PyPI or TestPyPI publication,
yank, registry refresh or owner approval is claimed here.

## Governance prerequisite that is still open

The registered study-6S and study-7S lock checks remain exact-lock checks in
this lane. The normalization and one-line-diff machinery in
`scripts/lock_normalize.py` is inert rehearsal machinery. It may be activated
only after a dated owner-approved decision entry says that `uv.lock` may differ
from the registered lock only in the root package's version line, with every
dependency unchanged and with a reversal clause. This draft does not make that
decision.

## Offline rehearsal surface

`scratch/fixtures/release-prefreeze/` holds synthetic lock-shaped text files.
The positive fixture pair differs only in the root package version line. The
dependency-change fixture is a negative control and must be rejected. These
files are deliberately not `uv.lock` and do not represent a dependency
resolution.

`make dist-check` remains the packaging validation surface: it builds and
installs a local wheel in a temporary environment and uploads nothing. Passing
it is not a publication claim.

## Draft README replacement — not active text

After the owner, not an agent, publishes a wheel and a live offline-checkable
`pypi-diff` refresh verifies it, the README warning could be replaced with text
of this shape:

> The current PyPI wheel was built from this tree. The comparison artifact was
> refreshed after publication and lists no differing module.

That sentence is a placeholder only. It is false as a description of the
present tree because no such publication or refreshed comparison exists in this
lane, so it is not inserted into `README.md`.

## Draft GUIDE replacement — not active text

After the same owner publication and verification, the GUIDE install section
could say:

> `pip install lacuna-mse` installs the wheel published from this tree.

That sentence is also a placeholder only. It is not inserted into `docs/GUIDE.md` here.

## Cost accounting blanks and triggers

`scratch/fixtures/release-prefreeze/cost-trigger-template.json` is the blank
cost surface. Null means unknown or unauthorized; it is not zero. The L2a
trigger is a frozen, signed, pushed and deposited registration plus explicit
paid-budget authorization before the first call. The frontier trigger is a
dated provider price-page reading that prices the committed confirm tokens
under the plan cap, plus explicit paid-budget authorization and registration.
No live price page was read for this draft.

## Explicit nonclaims

- No paid call was made or prepared for immediate execution.
- No real provider credential was read or required.
- No episode, receipt, analysis artifact or measurement outcome was written.
- `docs/PREREG-L2.md` does not exist and nothing here is frozen or registered.
- The owner still holds every tag, publication, yank, budget and governance
  decision.
