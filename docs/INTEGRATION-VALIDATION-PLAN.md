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
assumed from any worker lane. It is also inside both validate targets, so a tree or owed
growth that crosses the unchanged cap is validation-red rather than silent.

## Integration stage II: broad ordinary-head pytest

At an ordinary-work commit the release manifest belongs to the prior release, but D314
makes the manifest tests lifecycle-aware: they must keep the inherited-manifest mismatch
visible without failing a sound pre-holder tree. This stage therefore runs the whole pytest
suite with no deselection:

```sh
LACUNA_DATASET_TESTS_SHARDS=1 uv run pytest -q
```

The command must exit zero. The one-shard setting makes the mutation-test composition
serial inside the already serial ordinary-head run. Any failure is integration red. Do not
add a deselection, use a
skip, edit a test to make the candidate pass, or treat a partial/interrupted run as evidence.
If the manifest tests themselves are the subject of a repair, run that file separately and
record the reconciliation state honestly rather than hiding it.

A complete green `make validate-shares` composition is useful ordinary integration evidence,
but it is not this stage-II serial command and does not satisfy the endgame's pre-holder
machine gate. The same is true of a hosted four-share run: exact-commit and green, still
compositional rather than the uninterrupted serial suite named above. When preserving its
evidence, call SHA-256s of the extracted `share-I.json` files exactly that; they are not
digests of the outer artifact zip downloads.

When preserving the serial command output or a supplementary local share report, do not leave
the only copy as scattered `.git` residue. Copy the report and its output/log into one
endpoint-custody package and carry the receipt digest with the integration account, for example
`uv run python scripts/endpoint_custody.py write OUT --commit COMMIT --command 'COMMAND'
--artifact share-1.json=share-report --artifact pytest.log=pytest-log`, then
`uv run python scripts/endpoint_custody.py check OUT`. The endgame's ordinary-broad-validation
wrapper writes such a package for its phase log. This is byte custody and endpoint provenance
only; it is not continuous monitoring, holder validation or release evidence.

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
then remain in the order and ownership rules of the release runbook. Ordinary
integration-branch publication is outside that order; this page authorizes no release
publication, tag, release upload, owner decision, public claim, or arXiv action.

## Publication boundary

**Integration publication** is pushing an ordinary-work commit to a worker or integration
branch so review or hosted validation can read that exact commit. The push itself is not
evidence, is not a holder or evidence push, and advances no release stage.

**Release publication** is a release-order or release-surface act: pushing a holder or
evidence commit as part of that order, pushing a tag or notes ref, uploading a dataset or
GitHub release, making a public release claim, or an arXiv action. Only the release runbook
and its owner/evidence order govern that boundary.

## Acceptance wording

Integration may say “ordinary-head broad validation is green” only when stage II exited zero
at the final ordinary-work commit with the full ordinary-head command above. It may say
“holder validation is green” only after the complete `make validate` exits zero at the holder
being described. Never use the first wording for the second state. Stage II green never
authorizes release publication; integration publication never upgrades ordinary-head
validation into holder validation or release readiness.
