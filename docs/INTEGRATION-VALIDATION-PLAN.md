# Integration validation plan: red closure through holder validation

This page is an operational plan, not evidence. It exists so integration does not repeat
the wave-19 handoff in which the changed surface was red and the broad suite had not been
run at the final tree. It adds no rule to the release order; `docs/EVIDENCE-ORDER-RUNBOOK.md`
and the holder scripts remain authoritative there.

## Boundary between worker and integration work

A worker lane may run focused tests and static checks only. It must not run the broad
pytest suite, dataset mutation shards, multi-clone reproduction, holder creation, evidence
runs, or release/drift workflows unless that heavy step is the explicitly assigned lane.
An interrupted or mixed-tree run is diagnostic only and is never a pass.

Integration may run the commands below at the merged ordinary-work commit, serially, with a
clean working copy. Stop at the first failure. A repair is ordinary work and makes a new
candidate commit; restart this plan at the first stage for that commit.

## Worker closure surface

The deterministic red closure is checked narrowly before integration spends the broad run:

```sh
uv run python scripts/ci_runs.py --check
uv run pytest -q \
  tests/test_ci_runs.py::test_the_tree_passes_the_check \
  tests/test_hygiene.py::test_the_tree_size_owner_package_is_neutral_and_exact
```

These focused checks are not a substitute for the broad integration run.

## Integration stage I: static and generated-surface gates

Run these before the broad suite so cheap fixedpoint and provenance failures are found first:

```sh
make lint
make privacy-gate
make hygiene
make decision-reference-audit
make owner-decision-packets-check
make dataset-tests-one-share-decision-check
make dataset-tests-one-share-execution-check
make availability-owner-execution-check
uv run python scripts/study6_whatif.py --check
make integration-counts-record-check
make ci-runs-check
make post-holder-check
make post-holder-notes-check
make release-evidence-register REGISTER_ARGS=--check
make evidence-growth-policy
make statistical-claim-audit-check
make floor-census-fixtures-check
make tree-cap-integration-check
```

`make tree-cap-integration-check` is read at the candidate tree itself. Its verdict is not
assumed from any worker lane.

## Integration stage II: broad ordinary-head pytest

At an ordinary-work commit the release manifest belongs to the prior release. The two
release-manifest tip/history tests are therefore expected to fail there by design. They are
controlled for this stage only, not waived: no other deselection is allowed, and the full
unmodified `make validate` is mandatory at each holder.

```sh
uv run pytest -q \
  --deselect tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips \
  --deselect tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds
```

The command must exit zero. Any failure is integration red. Do not broaden the deselection
list, use a skip, edit a test to make the candidate pass, or treat a partial/interrupted run
as evidence. If the manifest tests themselves are the subject of a repair, run that file
separately and record the expected ordinary-head manifest failure honestly rather than hiding
it.

## Integration stage III: pre-holder prediction

Only after stages I and II are green:

```sh
make release-holder-preflight
make release-holder-predict
make evidence-order-predict
```

A refusal or adverse prediction ends the integration at ordinary work. It is not repaired by
creating a holder; the holder cannot repair a test failure that is already present in the
content it would hold.

## Integration stage IV: holder validation

If the pre-holder predictions pass, follow `docs/EVIDENCE-ORDER-RUNBOOK.md` and the emitted
integration endgame commands. In particular, at each holder run the holder verification and
sweep required there, then the complete unmodified:

```sh
make validate
```

No deselection is allowed at a holder. The release-manifest tests that were controlled at the
ordinary-work commit must pass as part of holder validation. Evidence execution,
registration, evidence commit, second holder, push, hosted observation and post-holder notes
then remain in the order and ownership rules of the release runbook. This page authorizes no
push, tag, release upload, owner decision, public claim, or arXiv action.

## Acceptance wording

Integration may say “ordinary-head broad validation is green” only when stage II exited zero
at the final ordinary-work commit with exactly the scoped deselections above. It may say
“holder validation is green” only after the complete `make validate` exits zero at the holder
being described. Never use the first wording for the second state, and never push an
ordinary-work commit merely because stage II passed.
