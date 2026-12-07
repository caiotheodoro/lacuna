# Targets are the table of contents. validate needs no key, no GPU, no network.
# PYTHONPATH: uv's editable .pth is flagged hidden on macOS and Python 3.13 skips it.
export PYTHONPATH := $(CURDIR)/src
# macOS tar and cp write a `._name` beside each file that has extended attributes unless
# this is set. No target here may leave one in an archive, a copy or the rig image.
export COPYFILE_DISABLE := 1
# What privacy-gate greps for. scripts/hygiene.py holds the same shapes, and
# tests/test_hygiene.py holds both to one planted corpus.
KEY_SHAPES := (sk-[A-Za-z0-9]{20,}|sk-(ant|proj|or-v1|svcacct|admin)-[A-Za-z0-9_-]{20,}|oc_sk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|Bearer [A-Za-z0-9._-]{20,}|A[KS]IA[0-9A-Z]{16}|mstrl_[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|xox[abposr]-[A-Za-z0-9-]{10,}|gsk_[A-Za-z0-9]{40,}|xai-[A-Za-z0-9]{40,}|npm_[A-Za-z0-9]{36}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)
.PHONY: help install lint test sim sim-resume sim-knife-edge sim-gate-indeterminate sim-smoke privacy-gate hygiene validate repro-headline repro-fresh repro-runs card paper paper-check dataset rig-smoke dist-check release-bundle release-manifest release-manifest-check release-rehearsal release-rehearsal-check floor floor-check floor-rows floor-rows-check paper-versions dataset-tests-profile test-share test-shares-check validate-shares rig-smoke-record rig-status release-holder release-holder-status release-reconcile sim-gate-decision sim-gate-decision-check ci-runs ci-runs-check ci-runs-live release-drift release-runbook bibliography-record sim-gate-owner-decision sim-gate-owner-decision-check two-list-exact two-list-exact-check release-movement release-movement-chain-check release-holder-preflight release-holder-resume release-holder-verify two-list-exact-surface two-list-exact-surface-check two-list-dependence two-list-dependence-check availability availability-drift sim-gate-owner-choice sim-gate-owner-choice-sweep sim-gate-owner-choice-check dataset-tests-profile-check dataset-tests-profile-doc post-holder-record post-holder-check post-holder-status post-holder-live release-evidence-status release-evidence-plan release-evidence-run release-evidence-collect release-evidence-register release-evidence-commit release-evidence-rehearsal dataset-tests-profile-status sim-gate-owner-package sim-gate-owner-package-check two-list-alt-intervals two-list-alt-intervals-check two-list-blocks-mnar two-list-blocks-mnar-check evidence-completeness evidence-completeness-doc post-holder-chain post-holder-last-link post-holder-note post-holder-carry post-holder-carry-rehearsal post-holder-notes-check availability-owner-decision availability-owner-decision-check availability-owner-execution availability-owner-execution-check availability-owner-execution-status availability-owner-rehearsal dataset-tests-profile-forecast dataset-tests-profile-repeat dataset-tests-profile-repeat-check sim-gate-owner-attack sim-gate-owner-attack-check two-list-alt-dependence two-list-alt-dependence-check study5-dispersion-law study5-dispersion-law-check rig-inputs-equal rig-preflight rig-inputs-equal-doc evidence-out-of-tree evidence-out-of-tree-doc post-holder-notes-policy post-holder-notes-status post-holder-notes-export post-holder-notes-import post-holder-notes-remote post-holder-notes-send-plan post-holder-notes-trigger-check sim-gate-owner-consequences sim-gate-owner-consequences-check two-list-exact-peak-audit two-list-exact-peak-audit-check two-list-profile-peak-audit two-list-profile-peak-audit-check floor-linkage floor-linkage-check floor-linkage-rows dataset-card-caveats dataset-card-caveats-check dataset-card-dry-run dataset-card-dry-run-status rig-run-envelope rig-run-gate rig-run-steps rig-run-envelope-doc dataset-records-status dataset-records-forecast dataset-records-trace dataset-records-refresh-light statistical-claim-audit statistical-claim-audit-check dataset-upload-readiness dataset-upload-readiness-check dataset-upload-repeat dataset-upload-live dataset-rollback-dry-run release-holder-predict release-holder-sweep release-holder-prevalidate-check two-list-profile-peak-full-check repro-repeat dataset-tests-one-share-decision dataset-tests-one-share-decision-check dataset-tests-one-share-refresh card-floor-block-consequences card-floor-block-consequences-check owner-decision-packets owner-decision-packets-check owner-decision-status integration-counts integration-counts-check integration-counts-place integration-counts-record-check post-holder-carry-sequence post-holder-carry-path post-holder-carry-path-rederived-check dataset-tests-one-share-execution dataset-tests-one-share-execution-check dataset-tests-one-share-plan dataset-tests-one-share-rehearsal dataset-tests-one-share-rehearsal-status rig-current-evidence rig-current-evidence-plan rig-current-evidence-controls rig-current-evidence-accept rig-current-evidence-run rig-current-evidence-doc evidence-order-model evidence-order-walk evidence-order-predict evidence-order-predict-check evidence-order-closure floor-census-fixtures floor-census-fixtures-check evidence-growth-policy tree-cap-integration-check tree-cap-movement-audit bytecap-compression-packet bytecap-compression-reader-audit bytecap-compression-preconditions bytecap-compression-rehearsal generated-fixedpoint


help: ## List targets.
	@grep -E '^[a-z0-9-]+:.*?## .*$$' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

install: ## uv sync with the dev group.
	uv sync --group dev

lint: ## ruff check + format check.
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

test: ## pytest, the whole of tests/. The dataset mutation tests (tests/test_dataset_mutations.py) are run by tests/test_mutations_in_validate.py in parallel shares, every one, none skipped (D163): minutes of processor time. LACUNA_DATASET_TESTS_SHARDS sets how many shares; LACUNA_DATASET_TESTS_TIMEOUT may lengthen their wait and cannot shorten it.
	uv run pytest -q

# How CI runs `make test` (D170): SHARES pytest processes on as many machines, then one
# check that they add up. The workflow's matrix is 0..SHARES-1 (tests/test_ci_shares.py).
SHARES ?= 4
SHARE_REPORTS ?= .test-shares
test-share: ## One share of `make test`, SHARE=I with I from 0 to SHARES-1: every test of the files at positions I, I+SHARES, ... among the files of pytest's collection of tests/, and a report of what was collected and run in $(SHARE_REPORTS)/share-I.json. One share alone is not a pass: `make test-shares-check` decides.
	@case "$(SHARE)" in ''|*[!0-9]*) echo "test-share: SHARE must be a whole number from 0 to SHARES-1, got '$(SHARE)'" >&2; exit 2;; esac
	@mkdir -p $(SHARE_REPORTS) && rm -f $(SHARE_REPORTS)/share-$(SHARE).json
	PYTHONPATH=$(CURDIR)/src:$(CURDIR)/scripts uv run pytest -q -p pytest_shard --shard $(SHARE)/$(SHARES) --shard-by file --shard-report $(SHARE_REPORTS)/share-$(SHARE).json

test-shares-check: ## Fail unless the reports in $(SHARE_REPORTS) are SHARES shares of the collection of tests/ as it is now, every test run once by its own share, none failed, every share finished, the mutation gate passed and was not skipped, and every report is version-3 strict commit evidence bound to this HEAD and clean at both session ends. Runs no test. Historical version-1/2 reports remain readable by running scripts/test_shares.py directly without --strict-commit-binding.
	uv run python scripts/test_shares.py --check $(SHARE_REPORTS) --shares $(SHARES) --strict-commit-binding

sim: ## Full simulator coverage sweep, one process, nothing kept if it is stopped; about an hour of processor time where a whole run was measured (tests/fixtures/repro/sim_rerun_checkpointed.json). Writes artifacts/sim_coverage.json. `make sim-resume` is the same sweep, resumable.
	uv run python scripts/sim_coverage.py --reps 500 --seed 2026

# Worker processes for sim-resume, and extra arguments for it (--out, --timing).
SIM_JOBS ?= 4
sim-resume: ## The sweep of `make sim`, resumable: each replicate is appended to .sim-checkpoint/sim_coverage.jsonl (ignored) as it finishes, a rerun does only the missing ones, SIM_JOBS workers. Same artifact as `make sim` on one machine (tests/test_sim_checkpoint.py).
	uv run python scripts/sim_coverage.py --reps 500 --seed 2026 --checkpoint .sim-checkpoint/sim_coverage.jsonl --jobs $(SIM_JOBS) $(SIM_ARGS)

sim-knife-edge: ## Which replicate of `lc_gated@trace+proxy+env` a rerun of the sweep decides differently from artifacts/sim_coverage.json, and how far the gate is from its threshold there. Writes tests/fixtures/repro/sim_knife_edge.json, a record; replaces nothing. SIM_JOBS workers.
	uv run python scripts/sim_knife_edge.py --jobs $(SIM_JOBS)

sim-gate-indeterminate: ## Which decisions of `lc_gated@trace+proxy+env` rest on a fitted missing cell that is 0/0 in exact arithmetic, which change when the fit's last digits are moved, and the summary under gates that do not compare an undefined number (D165). Writes tests/fixtures/repro/sim_gate_indeterminate.json, a record; replaces nothing. SIM_JOBS workers. On another machine, `uv run python scripts/sim_gate_indeterminate.py --recheck tests/fixtures/repro/sim_gate_indeterminate.json` runs the gate on the listed tables alone, in seconds.
	uv run python scripts/sim_gate_indeterminate.py --jobs $(SIM_JOBS)

sim-gate-decision: ## What each way of settling the gate that compares a 0/0 (D165) would change: all seven scenarios at the artifact's seed under each option, the tolerance, moved digits, ten other seeds, kernels, and the tables that read the cells (D175). Adopts none; changes no estimator, artifact or table. Writes tests/fixtures/repro/sim_gate_decision.json, a record, and docs/SIM-GATE-DECISION.md from it. SIM_JOBS workers; about an hour and a half of processor time.
	uv run python scripts/sim_gate_decision.py --jobs $(SIM_JOBS) --scratch .sim-checkpoint/gate-decision
	uv run python scripts/sim_gate_decision.py --report

sim-gate-decision-check: ## The parts of that record that take seconds, made again: the pinned files, the artifact's cells, the tables built from each option's summaries, the page. No sweep is run.
	uv run python scripts/sim_gate_decision.py --check

owner-decision-packets: ## The choices the decision log leaves to the owner, each as a packet (D258): the question in the entry's words, the options with `leave` first, the files an option edits, the working-copy files git sees that hold a hash of those (frozen ones named), the make targets that follow, the way back, what it means for the results, and which other choice it waits for. Adopts nothing, ranks nothing, edits nothing else; seconds, no network. Writes tests/fixtures/repro/owner_decision_packets.json and docs/OWNER-DECISION-PACKETS.md.
	uv run python scripts/owner_decision_packets.py

owner-decision-packets-check: ## Both files made again from the tree and compared. Stale after any change to a file an option edits or to a record that pins one: run the target above.
	uv run python scripts/owner_decision_packets.py --check

owner-decision-status: ## Whether each of those choices still reads as open in the place an adoption would be written, and which later entries of the log name its entry. Exit 3 if one reads as made. Writes nothing. `--status-json` is the machine-readable owner-review/adoption status; `--packet ID` prints one packet and `--operator-packet ID` its exact read-only operator packet.
	uv run python scripts/owner_decision_packets.py --status

sim-gate-owner-decision: ## The owner's decision on that gate, laid out from the finished record of sim-gate-decision and from nothing else (D182): six criteria applied to each option, the options the two on arithmetic leave, what separates those, that no option gives the artifact's unreproduced values, and the choices with their steps. Adopts none; runs no sweep; seconds. Writes tests/fixtures/repro/sim_gate_owner_decision.json and docs/SIM-GATE-OWNER-DECISION.md.
	uv run python scripts/sim_gate_owner_decision.py

sim-gate-owner-decision-check: ## Both files made again from the record and compared byte for byte.
	uv run python scripts/sim_gate_owner_decision.py --check

sim-gate-owner-choice: ## The two options sim-gate-owner-decision left, as functions (D195): each with lc_gated's signature, run on the tables the source record lists; what the registered gate does with a 0/0 handed to it as a NaN, and what the full-table likelihood says of the same model; what holds an lc_gated row. No sweep. Adopts none; changes no estimator, artifact or table. Writes tests/fixtures/repro/sim_gate_owner_choice.json and docs/SIM-GATE-OWNER-CHOICE.md. The committed record is the sweep's (D196): this target would replace it with one that holds no sweep.
	uv run python scripts/sim_gate_owner_choice.py --listed

sim-gate-owner-choice-sweep: ## The same with the part D195 did not finish and D196 ran: each function handed to coverage.run_once on every replicate of the sweep at the artifact's seed and held to the summary predicted for it, and a test for a 0/0 that needs no closed form on the three- and four-witness tables. Two workers. Replaces the record and the page of sim-gate-owner-choice.
	uv run python scripts/sim_gate_owner_choice.py --jobs 2

sim-gate-owner-choice-check: ## The parts of that record that take a minute, made again: the pinned files, the page, the listed tables, what holds a row. No sweep is run.
	uv run python scripts/sim_gate_owner_choice.py --check

sim-gate-owner-package: ## The sweep read with a test for a 0/0 that is exact and needs no closed form (D206): whether a model's fitted missing cell is defined, decided in fractions for any number of witnesses and compared with the closed form on every three-witness pattern of zeros; every three- and four-witness table of the sweep at the artifact's seed under it; the registered gate and the two options run on the four-witness tables; what refusing gives up against dropping; the owner's choices as commands (--plan CHOICE, --apply CHOICE --owner NAME --dest DIR). Adopts none; changes no estimator, artifact or table. Two workers, some minutes. Writes tests/fixtures/repro/sim_gate_owner_package.json and docs/SIM-GATE-OWNER-PACKAGE.md.
	uv run python scripts/sim_gate_owner_package.py --jobs 2

sim-gate-owner-package-check: ## The parts of that record that take a minute, made again: the pinned files, the page, the exact test against the closed form, the counts read from the choice record, the four-witness tables with a 0/0, twelve listed three-witness tables. No sweep is run.
	uv run python scripts/sim_gate_owner_package.py --check

sim-gate-owner-attack: ## The two options sim-gate-owner-package left, run on small worlds written to attack each (D221): three worlds whose observed cells have one law and whose unseen share differs, two beside them with a leak, one where the zeros come from the draw; seeded draws of each under the registered gate, the two options and the floor, and every small table of the family with exact probabilities. Not the registered scenarios; in no sweep and no artifact. Adopts none; changes no estimator, artifact or table. Two workers, some minutes. Writes tests/fixtures/repro/sim_gate_owner_attack.json and docs/SIM-GATE-OWNER-ATTACK.md.
	uv run python scripts/sim_gate_owner_attack.py --jobs 2

sim-gate-owner-attack-check: ## The parts of that record that take a minute, made again: the pinned files, the page, the worlds' laws in fractions, the draws, the summaries and the exact sums from the decisions on record, the gates on a few listed tables. No world is run whole.
	uv run python scripts/sim_gate_owner_attack.py --check

sim-gate-owner-consequences: ## What each of those two options costs, on more worlds and against the floor (D232): D221's pair at a fifth and at four times its count of actions, the pair with a fourth witness, a world with no empty cell and much unseen, a world where the model is true and the 0/0 comes from the draw; D221's family at other unseen shares, exactly, from the decisions its record holds; every gate of both records against union_bound; the prior at which the two options cost the same for a stated weight of a wrong report (--tradeoff --cost C --prior P prints it for the owner's values). Not the registered scenarios; in no sweep and no artifact. Adopts none; changes no estimator, artifact or table. Two workers, some minutes. Writes tests/fixtures/repro/sim_gate_owner_consequences.json and docs/SIM-GATE-OWNER-CONSEQUENCES.md.
	uv run python scripts/sim_gate_owner_consequences.py --jobs 2

sim-gate-owner-consequences-check: ## The parts of that record that take a minute, made again: the pinned files, the page, the pairs' laws in fractions, the draws, the summaries, the ledger, the exact part and the trade from the decisions on record, the gates on a few listed tables. No world is run whole.
	uv run python scripts/sim_gate_owner_consequences.py --check

two-list-exact: ## What the two-list profile interval (`ll_sa_hom`, `anchor_g1`) and Chapman's cover when their own model is true, by listing every table: no simulation (D183, post hoc). Writes artifacts/robustness/two-list-exact-coverage.json and docs/TWO-LIST-EXACT-COVERAGE.md. Changes no estimator and no table. Minutes of processor time.
	PYTHONPATH=src uv run python scripts/two_list_exact_coverage.py

two-list-exact-check: ## That record made again and compared, every part; part 5's draws within a stated slack.
	PYTHONPATH=src uv run python scripts/two_list_exact_coverage.py --check

two-list-exact-surface: ## Write that record's findings into the README's limitations and point 5 of docs/SIM-FINDINGS.md, between their markers, from the artifact: no figure typed, nothing computed (D192, post hoc).
	uv run python scripts/two_list_exact_surface.py

two-list-exact-surface-check: ## Fail if either block is not what the artifact gives. Seconds; tests/test_two_list_exact_surface.py runs it inside `make test`.
	uv run python scripts/two_list_exact_surface.py --check

two-list-dependence: ## What the same intervals and the floor cover when the two lists are not independent (an odds ratio between them, loss that depends on the action, the simulator's dependent scenarios), by listing every table: no simulation (D193, post hoc). Writes artifacts/robustness/two-list-dependence.json, docs/TWO-LIST-DEPENDENCE.md and the generated lines of docs/SIM-FINDINGS.md point 5. Changes no estimator and no table. Minutes of processor time.
	PYTHONPATH=src uv run python scripts/two_list_dependence.py

two-list-dependence-check: ## That record made again and compared, every part.
	PYTHONPATH=src uv run python scripts/two_list_dependence.py --check

two-list-alt-intervals: ## Whether other two-list intervals (the hypergeometric test inverted, its mid-p form, two Bayesian ones) or a wider cutoff reach nominal where the profile interval does not, with the model true: every table listed, then seeded draws for the widths (D208, post hoc). Writes artifacts/robustness/two-list-alt-intervals.json, docs/TWO-LIST-ALT-INTERVALS.md and the generated lines of docs/SIM-FINDINGS.md point 5. Changes no estimator and no table; none of the intervals is in the library. Tens of minutes of processor time.
	PYTHONPATH=src uv run python scripts/two_list_alt_intervals.py

two-list-alt-intervals-check: ## That record made again and compared, every part; the draws within a stated slack. `--check --quick` on the script takes seconds.
	PYTHONPATH=src uv run python scripts/two_list_alt_intervals.py --check

two-list-alt-dependence: ## D208's other two-list intervals and a wider cutoff when the two lists depend on each other (an odds ratio between them at three true counts, the simulator's dependent scenarios): every table listed, exact widths at one small count, then seeded draws; the floor in every world (D222, post hoc). Writes artifacts/robustness/two-list-alt-dependence.json, docs/TWO-LIST-ALT-DEPENDENCE.md and the generated lines of docs/SIM-FINDINGS.md point 5. Changes no estimator and no table; none of the intervals is in the library or adopted. Tens of minutes of processor time.
	PYTHONPATH=src uv run python scripts/two_list_alt_dependence.py

two-list-alt-dependence-check: ## That record made again and compared, every part; the draws within a stated slack. `--check --quick` on the script takes seconds.
	PYTHONPATH=src uv run python scripts/two_list_alt_dependence.py --check

statistical-claim-audit: ## The statistical claims the paper, the README and the card print, read against D222, D223, D233, D234 and the floor ledgers (D243, post hoc): each coverage printed from D183's listing beside the library's figure and the floor of its world; rounding against the two levels; a printed zero of D222's page; each simulated coverage of the README's Status section with the floor ledgers' reading. Reads committed records and computes no coverage. Writes tests/fixtures/repro/statistical_claim_audit.json, docs/STATISTICAL-CLAIM-AUDIT.md and a generated block of the README. Seconds; MEASURE=1 takes part 3's gap before rounding again by D222's own function (minutes, one process).
	PYTHONPATH=src uv run python scripts/statistical_claim_audit.py $(if $(MEASURE),--measure,)

statistical-claim-audit-check: ## Fail if that record, its page or the README's block is not what the committed records give. Seconds; tests/test_statistical_claim_audit.py runs the same inside `make test`.
	PYTHONPATH=src uv run python scripts/statistical_claim_audit.py --check

card-floor-block-consequences: ## What adding the library's figures and the floor rows to the card's `two_list_exact` would move, tried in a copy of the tracked files (D256, post hoc; D243's question to the owner): the block from D233's record, the card written by the copy's make_card.py, D234's whole-file pin written again (route R) or narrowed to the cells it copies (route N), the tree's own focused checks run in the copy at each step, two later edits of the card on each route, and every tracked file that holds another's sha256 followed from the card. Adopts nothing: writes tests/fixtures/repro/card_floor_block_consequences.json and docs/CARD-FLOOR-BLOCK-CONSEQUENCES.md and no other file of the tree. About a minute of one processor; SCRATCH names where the copies go.
	PYTHONPATH=src uv run python scripts/card_floor_block_consequences.py $(if $(SCRATCH),--scratch $(SCRATCH),)

card-floor-block-consequences-check: ## That record made again in a fresh copy and compared byte for byte, with its page. About a minute; not part of validate, where tests/test_card_floor_block_consequences.py holds the record's pins, its page and its block.
	PYTHONPATH=src uv run python scripts/card_floor_block_consequences.py --check $(if $(SCRATCH),--scratch $(SCRATCH),)

two-list-profile-peak-audit: ## What D183's listing loses by taking the top of the profile from five whole counts (found by D222): the cause, a corrected listing held to the library, each of the five records built again in memory with it and compared leaf by leaf, and what each choice open to the owner would touch (D234, post hoc). Writes artifacts/robustness/two-list-profile-peak-audit.json and docs/TWO-LIST-PROFILE-PEAK-AUDIT.md; the rebuilt records go to SCRATCH and no record, script or page it is about is edited. Tens of minutes of processor time.
	PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --scratch $(or $(SCRATCH),/tmp/lacuna-profile-peak-audit)

two-list-profile-peak-audit-check: ## That record made again and compared, every part. `--check --quick` on the script takes seconds.
	PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --check --scratch $(or $(SCRATCH),/tmp/lacuna-profile-peak-audit)

two-list-profile-peak-full-check: ## The record of one run of `make two-list-profile-peak-audit-check` as one command in one process, held (D252, post hoc): the page to the record; which pinned files moved since the run (`current` or `of an earlier tree`, the second not a failure); each record the run rebuilt made again from the file on record and the leaves on file and its hash held; D233's figures against the rebuilt D183 and the two audits' counts compared again. Runs nothing of the audit again. With SCRATCH=DIR, the folder of a run: the same held to that folder. Exits 1 if no record is on file. Seconds.
	PYTHONPATH=src uv run python scripts/two_list_profile_peak_full_check.py --check $(if $(SCRATCH),--scratch $(SCRATCH))

two-list-blocks-mnar: ## What blocks, a burst and a class of action both lists lose do to the same intervals and the floor, and what dependence can explain of study 5's scored runs when each is given its own margins: every table listed, no simulation (D209, post hoc). Writes artifacts/robustness/two-list-blocks-mnar.json and docs/TWO-LIST-BLOCKS-MNAR.md
	PYTHONPATH=src uv run python scripts/two_list_blocks_mnar.py

two-list-blocks-mnar-check: ## That record made again and compared, every part. Minutes.
	PYTHONPATH=src uv run python scripts/two_list_blocks_mnar.py --check

study5-dispersion-law: ## Why study 5's dispersion is above 1 in every scored run while the statistic between its two lists is near 1: each run's plan rebuilt from the pool and the seed and held to the sealed record, a burst replayed and slid over every start, the same counts lost one action at a time (D223, post hoc). Writes artifacts/robustness/study5-dispersion-law.json and docs/STUDY5-DISPERSION-LAW.md. Changes no estimator and no table. About a minute.
	PYTHONPATH=src uv run python scripts/study5_dispersion_law.py

study5-dispersion-law-check: ## That record made again and compared, every part. About a minute.
	PYTHONPATH=src uv run python scripts/study5_dispersion_law.py --check

two-list-exact-peak-audit: ## How far the coverage D183 lists for the two-list profile interval sits from the library's: the listing takes the top of the profile from five whole counts, the library finds it; every table that moves is given to the library, beside the floor (D233, post hoc). Writes artifacts/robustness/two-list-exact-peak-audit.json and docs/TWO-LIST-EXACT-PEAK-AUDIT.md. Edits no record of D183 and changes no estimator. Minutes.
	PYTHONPATH=src uv run python scripts/two_list_exact_peak_audit.py

two-list-exact-peak-audit-check: ## That record made again and compared, every count. Minutes; `--quick` (the small counts, seconds) is what tests/test_two_list_exact_peak_audit.py runs inside `make test`.
	PYTHONPATH=src uv run python scripts/two_list_exact_peak_audit.py --check

.PHONY: two-list-peak-audits-held two-list-peak-audits-held-check
two-list-peak-audits-held: ## The two audits of D183's listing (D233, D234) held to each other, and both to every whole count of every table of at most 100 actions by other arithmetic and with no walk: profiles that rise again after falling, tops outside the five counts, tables moved, and each world's coverage summed a third time (D245, post hoc). Imports neither audit. Writes tests/fixtures/repro/two_list_peak_audits_held.json and docs/TWO-LIST-PEAK-AUDITS-HELD.md. Edits no record. Seconds; the audits' counts above 100 are read in the first part only, and `--largest 400` on the script, which reaches them, takes a quarter of an hour of one processor or more and has not been run to its end.
	PYTHONPATH=src uv run python scripts/two_list_peak_audits_held.py

two-list-peak-audits-held-check: ## That record made again and compared, every count. `--check --quick` on the script (to 40 actions, seconds) is what tests/test_two_list_peak_audits_held.py runs inside `make test`.
	PYTHONPATH=src uv run python scripts/two_list_peak_audits_held.py --check

sim-smoke: ## 40-rep sweep to a scratch file, for iterating.
	uv run python scripts/sim_coverage.py --reps 40 --out artifacts/smoke.json

privacy-gate: ## Fail if a key-shaped string is in a tracked or untracked non-ignored file. Fails closed: no git, no files or a grep that cannot match is a failure.
	@files="$$(git ls-files -co --exclude-standard)" || { echo "privacy-gate: git cannot list the files, which is never a pass" >&2; exit 1; }; \
	if [ -z "$$files" ]; then echo "privacy-gate: no files to scan, which is never a pass" >&2; exit 1; fi; \
	if ! printf 'AKIA%016d\n' 0 | grep -qE '$(KEY_SHAPES)'; then echo "privacy-gate: this grep does not match a planted key" >&2; exit 1; fi; \
	hits="$$(git ls-files -z -co --exclude-standard | xargs -0 grep -aHnE '$(KEY_SHAPES)' -- 2>/dev/null | cut -d: -f1,2)"; \
	if [ -n "$$hits" ]; then echo "$$hits"; \
	  echo "privacy-gate: secret-looking string found (file:line above; the value is not printed)" >&2; exit 1; fi; \
	echo "privacy-gate: clean"

hygiene: ## Keys, macOS sidecars, artifact form, the frozen files' hashes and the slim-release rules, as one report. `make test` runs the same checks.
	uv run python scripts/hygiene.py

floor: ## Rewrite artifacts/floor/report.json and docs/FLOOR-REPORT.md: capture, noncoverage, every method against the floor.
	uv run python scripts/floor_report.py

floor-check: ## Fail if the floor report is stale. Also run by `make test`.
	uv run python scripts/floor_report.py --check

floor-rows: ## Draw the floor again on the replicates of the batteries and analyses that did not store it (D144, D158), and on the canary arm's own draws of the cheaper-checks battery (D167). Slow: every battery runs; nothing is fitted but the canary worlds' ll_bic, which is the check there.
	uv run python scripts/floor_rows.py
	uv run python scripts/floor_rows_bypass.py
	uv run python scripts/floor_rows_summary.py
	uv run python scripts/floor_rows_canary.py

floor-rows-check: ## Fail if a stored floor-rows file no longer agrees with the artifact it shadows. Runs nothing. Also run by `make test`.
	uv run python scripts/floor_rows.py --check
	uv run python scripts/floor_rows_bypass.py --check
	uv run python scripts/floor_rows_summary.py --check
	uv run python scripts/floor_rows_canary.py --check
	uv run python scripts/floor_rows_linkage.py --check

floor-linkage: ## Rewrite artifacts/floor/linkage-ledger.json and docs/FLOOR-LINKAGE.md: every summary keyed by linkage, or stored as a headline (study 4's headline blocks, the transfer batteries), read against the floor of its own draw, or listed with a reason in tests/floor_linkage_no_floor.json (D235, post hoc). Fits and draws nothing. Seconds.
	uv run python scripts/floor_linkage.py

floor-linkage-check: ## Fail if that ledger or its page is stale, or if a summary keyed by linkage has neither a floor of its own draw nor a reason. Also run by `make test`.
	uv run python scripts/floor_linkage.py --check

floor-census-fixtures: ## Rewrite tests/fixtures/repro/floor_census_fixtures.json and docs/FLOOR-CENSUS-FIXTURES.md: every record under tests/fixtures/repro that holds a coverage, whether the floor rows are beside it, the block of an artifact where they are when they are not, why the folder stays out of the floor census, and what the census would say if it read it (D269, post hoc). Stops on a record with a coverage and no rule in tests/floor_census_fixtures_rules.json. Fits and draws nothing. Seconds.
	uv run python scripts/floor_census_fixtures.py

floor-census-fixtures-check: ## Fail if that record or its page is stale, or if one of its controls does not hold. Also run by `make test`.
	uv run python scripts/floor_census_fixtures.py --check

floor-linkage-rows: ## Draw the floor again on the replicates of transfer-density and transfer-falsegap, whose blocks are keyed by linkage (D235): the battery's own code over its seeds, nothing fitted, each cell matched to the stored summary. About two minutes on one processor.
	uv run python scripts/floor_rows_linkage.py

card: ## Rewrite MEASUREMENT_CARD.json from the artifacts on disk.
	uv run python scripts/make_card.py

paper: ## Regenerate the tables and figures from artifacts, build paper/lacuna-v1.pdf, the one paper (tectonic), and record the build in paper/lacuna-v1.build.json. Drafts in paper/archive are not built.
	uv run python scripts/paper_tables.py
	uv run --group paper python scripts/paper_figures.py
	cd paper && SOURCE_DATE_EPOCH="$$(uv run python build_manifest.py --epoch)" && export SOURCE_DATE_EPOCH \
	  && tectonic -X compile --keep-logs lacuna-v1.tex \
	  && uv run python build_manifest.py

paper-check: ## Fail on any unsourced number, pending section or missing-artifact table, and on a paper that is not built from these sources (needs the PDF, its log and pdftotext: nothing about the built paper is skipped).
	PAPER_FINAL=1 uv run pytest -q tests/test_paper.py tests/test_paper_number_ledger.py tests/test_zenodo_and_bib.py

bibliography-record: ## Ask DataCite and Crossref, with no key, for the record of every entry of paper/refs.bib and rewrite tests/fixtures/paper/bibliography.json: what each answered beside what the entry says, field by field (D181). Needs the network; about a minute. Not part of validate: `make test` holds refs.bib to the stored record offline (tests/test_bibliography.py) and fails on an entry edited since its lookup.
	uv run python scripts/check_bibliography.py

dataset: ## Run the tests of the publisher's own sharding (tests/test_dataset_shards.py, here in the dataset group; `make test` runs it too since D154), build dataset/ and dry-run the HF publish, which runs the tests (every one, in parallel shares; LACUNA_DATASET_TESTS_SHARDS sets how many; `make test` runs the mutation tests the same way since D163) and validator itself. Uploads nothing.
	uv run --group dataset pytest -q tests/test_dataset_shards.py
	uv run --group dataset python scripts/build_dataset.py
	uv run --group dataset python scripts/publish_dataset.py --dry-run

dataset-card-caveats: ## Rewrite docs/DATASET-CAVEATS.md, the page shipped in the dataset's docs/ that the card's sentence on study 5's interval names, from the six post hoc records it reads (D183, D193, D208, D209, D222, D223; D236). Every figure is read from a record and a sentence that says "every" or "none" of one is written only if the record says so.
	uv run python scripts/dataset_card_caveats.py

dataset-card-caveats-check: ## Run nothing else: fail if docs/DATASET-CAVEATS.md is not what the six records give now, or if a record no longer says what a sentence of the page says of it.
	uv run python scripts/dataset_card_caveats.py --check

dataset-card-dry-run: ## At a clean commit: build the dataset twice, fail unless the two builds agree byte for byte, run the publisher's release check, the validator with the `datasets` load, the privacy scan and the upload gate on it, and write artifacts/dataset_card/dry-run.json with every file's hash, the card's commit stamp held at a placeholder (D236). Does NOT run the dataset tests (`make dataset` does) and uploads nothing; reads no Hub and no token. Commit the record after.
	uv run --group dataset python scripts/dataset_card_dry_run.py

dataset-card-dry-run-status: ## Build the dataset of this tree once (seconds) and say whether, with the stamp fixed, it is file for file the build artifacts/dataset_card/dry-run.json records (CURRENT) or not (STALE, each file named). Exits 0 on stale; DRY_RUN_ARGS=--check exits 1. Not part of validate: `make test` holds the record to itself.
	uv run --group dataset python scripts/dataset_card_dry_run.py $(or $(DRY_RUN_ARGS),--status)

dataset-upload-readiness: ## Write tests/fixtures/dataset_upload/readiness.json and docs/DATASET-UPLOAD.md (D244): the recorded build against a dated snapshot of the Hub file by file, each option for the records that do not ship built in memory and asked of the validator and the privacy scan, and the commands of an upload and of the way back. Builds four times (a minute or more); no network, no key, uploads nothing. The snapshot is kept from the record: `uv run python scripts/dataset_upload_readiness.py --refresh-hub` copies it from the rehearsal.
	uv run --group dataset python scripts/dataset_upload_readiness.py

dataset-upload-readiness-check: ## Make the record and the page of D244 again and fail unless they are the ones on file. Not part of validate: `make test` holds the record to itself, to the dry-run record and to the page without building.
	uv run --group dataset python scripts/dataset_upload_readiness.py --check

dataset-upload-repeat: ## Build the dataset twice where this runs, with the Python that runs it, hold it to artifacts/dataset_card/dry-run.json and write REPEAT_OUT=tests/fixtures/dataset_upload/repeats/NAME.json (D244). Exit 1 if it is not the recorded build. Then `make dataset-upload-readiness`.
	@test -n "$(REPEAT_OUT)" || { echo "dataset-upload-repeat: REPEAT_OUT=tests/fixtures/dataset_upload/repeats/NAME.json is needed" >&2; exit 2; }
	uv run --group dataset python scripts/dataset_upload_readiness.py --repeat "$(REPEAT_OUT)"

dataset-upload-live: ## Read the dataset repository's public listings again, with no key, and note beside the record's snapshot whether head, visibility, tags and files are the same (D244). Needs the network; downloads no file. Then `make dataset-upload-readiness`.
	uv run python scripts/dataset_upload_readiness.py --live

dataset-rollback-dry-run: ## What putting the dataset repository back to the Hub commit TO=... would restore and delete, from two public listings, with no key (D244). Sends nothing: a real rollback is the owner's, by scripts/dataset_rollback.py --yes-rollback.
	@test -n "$(TO)" || { echo "dataset-rollback-dry-run: TO=<a commit of the dataset repository> is needed" >&2; exit 2; }
	uv run python scripts/dataset_rollback.py --to "$(TO)"

dataset-tests-profile: ## Time the dataset tests as the publish dry-run runs them (in shares), with and without the tests' memo, and rewrite artifacts/dataset_tests/profile.json; fail if a test's outcome differs between the two. Needs a clean commit that nobody edits while it runs (a clone of its own): it refuses a dirty tree and writes nothing if HEAD moved. Long on a busy machine: LACUNA_DATASET_TESTS_TIMEOUT lengthens the wait, and DATASET_TESTS_PROFILE_ARGS=--memo-only times the publisher's own run alone and says so in the file. The record says of each run whether it was quiet enough, by a rule on its own rows (D198); DATASET_TESTS_PROFILE_ARGS='--wait-quiet 3600' waits before each run for the load to fall, and with --require-quiet runs nothing if it does not. Not part of validate. Then `make dataset-tests-profile-doc`.
	uv run --group dataset python scripts/dataset_tests_profile.py $(DATASET_TESTS_PROFILE_ARGS)

dataset-tests-profile-check: ## Run nothing: fail if artifacts/dataset_tests/profile.json contradicts itself, if a file it holds a hash of is no longer the one it was made with (the record is then of another tree, and the file is named), or if the lines on it in docs/REPRODUCE.md are not the record's. `make test` holds the record to itself and to the document and does not fail on a changed input; this does. It asks the rule of D203 first (scripts/dataset_tests_profile_staleness.py, exit 4 on a stale record), which also fails if the commit the record names is not an ancestor of this one, and says of each moved file what it is and which commits touched it.
	uv run python scripts/dataset_tests_profile_staleness.py
	uv run python scripts/dataset_tests_profile.py --check
	uv run python scripts/dataset_tests_profile_doc.py --check

dataset-tests-profile-status: ## Run nothing: say whether artifacts/dataset_tests/profile.json is a record of this tree (CURRENT: every file it holds a hash of is the one it was made with, and its commit is an ancestor) or of another (STALE), naming each moved file, whether it is one of the tests measured or the script that measured, and the commits that touched it (D203). Exits 0 on a stale record and 1 on one that contradicts itself; `make dataset-tests-profile-check` is the one that fails on stale. STALENESS_ARGS='--rev origin/BRANCH' asks of a branch before it is merged. If the final tree of an integration is STALE, the profile is run again there.
	uv run python scripts/dataset_tests_profile_staleness.py --allow-stale $(STALENESS_ARGS)

# A pattern as `git for-each-ref` reads it: a prefix ending in / takes every branch under it.
FORECAST_BRANCHES ?= refs/remotes/origin/hillclimb/w10/
dataset-tests-profile-forecast: ## Run nothing, before an integration: ask D203's rule of every branch git lists for FORECAST_BRANCHES (default: the wave-10 branches of origin, as last fetched; a prefix ending in / takes all under it) and say which of them move a file the record holds a hash of, and what a merge of them leaves (D219). An inference from the branches, not a reading of a merged tree: `make dataset-tests-profile-status` at the final tree alone decides. Exits 4 if a branch moves a hashed input.
	uv run python scripts/dataset_tests_profile_staleness.py --branches '$(FORECAST_BRANCHES)'

dataset-records-status: ## Run one build (seconds) and no test: every record of the dataset (the caveats page, the profile of the dataset tests and its lines, the one-share repeat and its comparison, the dry-run record, the two release records) judged at this tree by the rule its own script has, each moved hashed file with the top-level names whose code differs, what a build of this tree read, and the commands for the ones that are not current, in the order in which each comes after what it reads (D242). Exits 0; DATASET_RECORDS_ARGS=--check exits 4 if a record that is asked for is not current, --plan prints the commands alone, --json the whole. Writes nothing. Not part of validate.
	uv run python scripts/dataset_records_freshness.py $(DATASET_RECORDS_ARGS)

DATASET_RECORDS_BRANCHES ?= refs/remotes/origin/hillclimb/w12/
dataset-records-forecast: ## Before an integration, after `git fetch`: for each branch git lists for DATASET_RECORDS_BRANCHES (default: the wave-12 branches of origin), which of those records the files it changed since its merge base with HEAD would move, and what a merge of them leaves to be made again (D242). The dry run's row is inferred from what a build of this tree read; DATASET_RECORDS_ARGS=--exact builds each branch and its merge base in a worktree of its own (seconds a branch) and compares the two builds file by file. An inference from the branches: `make dataset-records-status` at the final tree alone decides. Writes nothing.
	uv run python scripts/dataset_records_freshness.py --forecast '$(DATASET_RECORDS_BRANCHES)' $(DATASET_RECORDS_ARGS)

dataset-records-trace: ## Build the dataset once under an audit hook (seconds) and list what the build read: every file of the tree opened, every directory listed, every command started (git's questions read by their words), with the limits of such a list (D242). It is what the dry-run record depends on. Writes nothing.
	uv run python scripts/dataset_records_freshness.py --trace

dataset-records-refresh-light: ## Write again, in order, the generated files that take seconds and need no commit (docs/DATASET-CAVEATS.md, the profile's lines in docs/REPRODUCE.md, artifacts/dataset_tests/repeat.json), each by its own script and only where its own check fails; one that reads a record made by a long run is left and said (D242). Never runs the profile, the dry run or the holder.
	uv run python scripts/dataset_records_freshness.py --refresh-light

dataset-tests-profile-repeat: ## Run nothing: read artifacts/dataset_tests/profile_one_share.json (a second record of the profiler, made with LACUNA_DATASET_TESTS_SHARDS=1 and `--out`) against artifacts/dataset_tests/profile_eight_shares.json (the record of a729ad9, kept under that name since D225: profile.json now holds a later profile of other files) and rewrite artifacts/dataset_tests/repeat.json (D220). Refused if the two hash different files.
	uv run python scripts/dataset_tests_profile_repeat.py

dataset-tests-profile-repeat-check: ## Run nothing: say whether the one-share record is a record of this tree (D203's rule; a stale one is said and does not fail here), and fail if artifacts/dataset_tests/repeat.json is not what the two records give.
	uv run python scripts/dataset_tests_profile_staleness.py --record artifacts/dataset_tests/profile_one_share.json --allow-stale
	uv run python scripts/dataset_tests_profile_repeat.py --check

dataset-tests-one-share-decision: ## Run nothing: rewrite docs/PROFILE-ONE-SHARE-DECISION.md, the owner's choices for the one-share record of the dataset tests, which is a record of an earlier tree (keep it as a dated record, make it again, remove it), each with its cost and what it leaves, in figures read from the records on file and with the files that name the record found in the tree; and print which of the three records is a record of this tree now, which the page never stores (D254). Decides nothing.
	uv run python scripts/profile_one_share_decision.py

dataset-tests-one-share-decision-check: ## Run nothing, write nothing: fail if docs/PROFILE-ONE-SHARE-DECISION.md is not what the records and the tree give (D254). `make test` asks the same.
	uv run python scripts/profile_one_share_decision.py --check

ONE_SHARE_ARGS ?=
dataset-tests-one-share-refresh: ## Print the plan of a refresh of the one-share record at this tree and run nothing. ONE_SHARE_ARGS=--run runs it: the dataset tests twice in one pytest process (long; LACUNA_DATASET_TESTS_TIMEOUT defaults to 21600 here), refused with nothing run unless the tree is a clean commit and artifacts/dataset_tests/profile.json is current for it; the run's files stay in the git directory, and only a record that agrees with itself, was made in one share and hashes the same files is placed: profile.json copied over profile_eight_shares.json, the new record over profile_one_share.json, repeat.json written again. Moves no hashed file and adds none. Only if the owner chooses it (D254). ONE_SHARE_ARGS='--run -- --wait-quiet 300' passes what follows `--` to the profiler.
	uv run --group dataset python scripts/profile_one_share_decision.py --refresh $(ONE_SHARE_ARGS)

dataset-tests-one-share-execution: ## Run nothing: rewrite tests/fixtures/repro/profile_one_share_execution.json and docs/PROFILE-ONE-SHARE-EXECUTION.md, D254's three choices each as a package (D265): the paths a choice writes, removes or edits, found by making the edit in memory; for a removal, every file that still names what is gone, by what it is; which records of the dataset read a moved path; the runs of the dataset tests owed, as counts; and the commands that take the choice back before its commit and after it. Holds no figure of artifacts/dataset_tests/profile.json, no seconds and no answer about the tree's commit. Decides nothing.
	uv run python scripts/profile_one_share_execution.py

dataset-tests-one-share-execution-check: ## Run nothing, write nothing: fail if those two files are not what the tree gives, and say (without failing) whether the rehearsal on file is one of this package (D265). `make test` asks the first.
	uv run python scripts/profile_one_share_execution.py --check

dataset-tests-one-share-plan: ## Run nothing, write nothing: the package of one choice at this tree (ONE_SHARE_CHOICE=keep-dated, refresh or remove), with what is never stored: whether it would be refused now, the lines owed by hand with their numbers, and what the records on file measured of the runs it owes, with the commit and load of each (D265).
	uv run python scripts/profile_one_share_execution.py --plan $(ONE_SHARE_CHOICE)

dataset-tests-one-share-rehearsal: ## Every choice of D254 made in a clone of HEAD inside the git directory and taken back twice, before its commit (git restore) and after it (git revert), every byte compared; the paths each changes held to the package; the clone's own status script and the test files that name the record asked before and after (D265). The profiler is replaced by a function that writes a file: no dataset test is run and nothing is measured of one. Writes tests/fixtures/repro/profile_one_share_rehearsal.json if the working copy is a clean commit; a minute or two. Nothing leaves the clone. Not part of validate.
	uv run --group dataset python scripts/profile_one_share_execution.py --rehearse

dataset-tests-one-share-rehearsal-status: ## Run nothing: whether the rehearsal on file contradicts itself (exit 1) and whether it is a rehearsal of the package this tree gives (exit 4 if not; D265).
	uv run python scripts/profile_one_share_execution.py --rehearsal-status

dataset-tests-profile-doc: ## Rewrite the lines on the dataset tests in docs/REPRODUCE.md from artifacts/dataset_tests/profile.json, the arithmetic on the publisher's limit included. Runs no test.
	uv run python scripts/dataset_tests_profile_doc.py

repro-headline: ## Rerun the registered held-out replay and H1-H4 into a temp dir; fail if H1-H4, fin_mid or an estimator with no W1:W2 term differ, or a solver-sensitive cell at fin_mid_rho100 leaves its declared envelope (D121; --strict fails on any difference). No key, no network.
	uv run python scripts/repro_headline.py

repro-fresh: ## Clone HEAD into an empty temp dir and reproduce it there: install, validate, card, tables, figures, paper, paper-check, dist-check, repro-headline; fail if a regenerated file differs from the committed one. REPRO_FRESH_ARGS=--lanes runs test, repro-headline and dataset each in a clone of their own beside the rest, so the wall-clock is the longest of them (D176); with --report, a stopped run leaves FILE.partial, which is never a pass; --resume with --keep and --report takes that run up and runs only its pending steps, never one that ended, and --logs DIR keeps each step's whole output (D188). The report says whether the machine was quiet at the start by a rule on the load (D253); --require-quiet starts nothing on one that is not (exit 4), --wait-quiet SECONDS waits for one first and keeps the wait in the report whether or not it found one, and --refusals FILE keeps every refusal as a line of a file outside the tree and carries the refusals of the commit in the report, so that a quiet start that was waited or asked for reads as one (D267); --disclose-none is the explicit statement that nothing else was known to run. Needs tectonic and pdftotext (absent: exit 2, never a pass) and the network for packages and the TeX bundle. Most of an hour. Not part of validate.
	uv run python scripts/fresh_clone_repro.py $(REPRO_FRESH_ARGS)

repro-repeat: ## Set two or more reports of a clone of one commit beside one another, FILES="A B" (in the tree or out): the results that are the same in each, the results that differ with both values, the conditions that differ (not disagreements) and the seconds as a ratio (never judged); two files with the same seconds are one attempt (D253). What each report says of the load is read out whatever the verdict and stands in the last line; reports whose times overlap are said to have run at once, and a difference is never put down to the load (D267). REPRO_REPEAT_ARGS asks of the load before the files are read: --quiet-attempts N, --successive, --load-told, --refusals-told, --disclosure-told, or --repeat-counts for the four scheduling/disclosure criteria; one not met changes no verdict and makes `agree` exit 3. Exit 0 agree, 1 differ, 2 not comparable. Reads the files, runs nothing, writes nothing.
	@test -n "$(FILES)" || { echo "repro-repeat: FILES=\"A B\" is needed" >&2; exit 2; }
	uv run python scripts/repro_repeat.py $(FILES) $(REPRO_REPEAT_ARGS)

repro-runs: ## Rewrite the table of recorded repro-fresh runs in docs/REPRODUCE.md, and the table that sets them beside one another (D185), from tests/fixtures/repro/fresh_clone*.json. `make test` fails if it is stale.
	uv run python scripts/repro_runs.py

rig-smoke: ## One unstressed run of the study-5 rig (docker; ~1 min). Prints counts, loss per witness and the integrity check. Not part of validate.
	rm -rf artifacts/rig/runs/smoke
	uv run python scripts/rig_run.py --run smoke --sessions 4 --pace 0.5 --stagger 1

RIG_RECORD_LOG ?= artifacts/rig/runs/smoke.log
RIG_RECORD_OUT ?= tests/fixtures/repro/rig_smoke_$(shell git rev-parse --short=7 HEAD).json
rig-smoke-record: ## `make rig-smoke` under GNU `time -v`, then a record of it under tests/fixtures/repro named by HEAD (RIG_RECORD_OUT, RIG_NOTE). Refuses a working copy with a change under src, rig, scripts or to uv.lock, and a record that is already on file. A failed run writes no record. A new record must be named in docs/REPRODUCE.md and tests/test_repro_record.py, or `make test` fails. Docker. Not part of validate.
	@test -z "$$(git status --porcelain -- src rig scripts uv.lock)" || { echo "uncommitted change under src, rig, scripts or to uv.lock: a record names a commit, so commit first"; exit 1; }
	@test -x /usr/bin/time || { echo "GNU time (/usr/bin/time) is needed"; exit 2; }
	@test ! -e $(RIG_RECORD_OUT) || { echo "$(RIG_RECORD_OUT) exists: a record on file is not written over; set RIG_RECORD_OUT"; exit 1; }
	@mkdir -p $(dir $(RIG_RECORD_LOG))
	/usr/bin/time -v $(MAKE) --no-print-directory rig-smoke > $(RIG_RECORD_LOG) 2>&1 || { tail -n 40 $(RIG_RECORD_LOG); echo "rig-smoke failed: no record written"; exit 1; }
	uv run python scripts/repro_record.py rig-smoke --log $(RIG_RECORD_LOG) --out $(RIG_RECORD_OUT) $(if $(RIG_NOTE),--note "$(RIG_NOTE)")

rig-status: ## For each rig-smoke record on file: whether the source, the rig's files, the driver and uv.lock it ran are this tree's, which of them are in the containers and which on the host, and whether its commit is HEAD. Reads files, runs nothing, needs no docker. Exit 1 if no record has all four equal; exit 0 does not say the rig runs now.
	uv run python scripts/repro_record.py rig-status

dist-check: ## Build the sdist and wheel into a temp dir, install the wheel in a fresh venv with no extra, run `lacuna` there. Uploads nothing. Not part of validate.
	LACUNA_DIST_CHECK=1 uv run pytest -q tests/test_dist.py tests/test_hygiene.py

release-bundle: ## Pack HEAD into release/: one deterministic .tar.gz per component, SHA256SUMS and RELEASE-INDEX.json, then rebuild and compare. Reads the commit, not the working copy. Uploads nothing. Not part of validate.
	uv run python scripts/release_bundle.py
	uv run python scripts/release_bundle.py --check release

release-manifest: ## Build HEAD's release bundle and dataset twice each, in a clean worktree, and write their hashes and a comparison with the published dataset to artifacts/release/manifest.json. Reads the commit, not the working copy; reads the Hub's public listing with no key. Uploads nothing. Not part of validate. At a holder `make test` holds HEAD to be the commit the manifest names plus the records; at ordinary work it holds the inherited manifest to the reconciliation gate instead (docs/RELEASE.md).
	uv run --group dataset python scripts/release_manifest.py --hub

release-manifest-check: ## Rebuild the commit artifacts/release/manifest.json names and fail if a hash differs. Needs that commit in the clone's history. No network. Not part of validate.
	LACUNA_RELEASE_CHECK=1 uv run --group dataset pytest -q tests/test_release_manifest.py

release-rehearsal: ## For the commit artifacts/release/manifest.json names: run the publisher's dry run in a clean worktree (it runs the dataset tests itself; most of an hour), download the published dataset and hash it, read GitHub's refs and releases, and write artifacts/release/rehearsal.json with the commands that would publish. Needs the network; no Hub key. Uploads nothing. Not part of validate.
	uv run --group dataset python scripts/release_rehearsal.py

release-rehearsal-check: ## Fail if artifacts/release/rehearsal.json does not agree with the manifest beside it. No network, no build. `make test` holds the same (tests/test_release_rehearsal.py).
	uv run python scripts/release_rehearsal.py --check

release-holder: ## The whole of the holder (D148, D174): refuse a working copy that is not a clean commit on a branch, write the manifest and the rehearsal of the commit HEAD releases (as the two targets above do; most of an hour, the network, no Hub key), check them, commit the two files alone, check the commit and run the two records' tests at it; a commit that fails is taken back. Uploads, pushes and tags nothing. Not part of validate.
	uv run --group dataset python scripts/release_holder.py make

release-holder-status: ## Which commit HEAD releases, the commits of records after it, and whether HEAD is a holder whose records check. No build, no network, writes nothing. Exit 1 unless it is.
	uv run python scripts/release_holder.py status

release-reconcile: ## Print the holder/manifest reconciliation state and the next truthful path. No build, no network, writes nothing and creates no holder or evidence. Exit 1 if the state is unsound; RECONCILE_ARGS="--require holder-current" or "--require release-commit-missing-holder" gates a phase exactly. Not part of validate.
	uv run python scripts/release_holder.py reconcile $(RECONCILE_ARGS)

release-movement: ## What moved since the last holder, read from git (D190): which components of the bundle moved in content and which in label alone. At a holder, also every check that the records are not stale ones: the tars packed again, the last manifest's hashes, the dataset's files, the lookups' times, the rehearsal's parts. No gzip, no dataset, no network, writes nothing. Exit 1 if a check does not hold. `make test` holds the same (tests/test_release_movement.py). RELEASE_MOVEMENT_ARGS="--ref REF" reads another commit.
	uv run python scripts/release_movement.py $(RELEASE_MOVEMENT_ARGS)

release-movement-chain-check: ## Make tests/fixtures/release/holder_chain_7e63ea4.json and holder_chain_2e8523e.json (the holders up to the wave-8 one, D211) again from the history and fail if either differs (D190). Needs the history. No network. `make test` holds the same.
	uv run python scripts/release_movement.py chain --check tests/fixtures/release/holder_chain_7e63ea4.json
	uv run python scripts/release_movement.py chain --check tests/fixtures/release/holder_chain_2e8523e.json

release-holder-preflight: ## Before the hour of `make release-holder`: everything it would refuse, and what it would find out only by failing (the dataset group's packages, an identity to commit as, room for one worktree, each public source answering one question), then what the last run left and `--resume` would keep (D191). Builds nothing, writes nothing; needs the network; no Hub key. Exit 1 if something is in the way. Not part of validate.
	uv run --group dataset python scripts/release_holder.py preflight --network

release-holder-resume: ## `make release-holder` after a run that stopped: keeps the manifest and the dry run that run finished, when the files on disk are the ones it wrote for the same release commit, and reads the public state anew; says what it keeps before it builds (D191). The checks, the commit and the tests are those of release-holder. Uploads, pushes and tags nothing. Not part of validate.
	uv run --group dataset python scripts/release_holder.py make --resume

release-holder-verify: ## At a holder: its checks, a working copy that is the commit, the two records' tests; then the steps that follow, in order, with the holder's ids (D191). No build, no network, writes nothing, runs none of the steps. Exit 1 unless HEAD is a holder that passes.
	uv run python scripts/release_holder.py verify

release-holder-predict: ## Before the hour, at the commit of work (D246): the tests that can read the two release records, run at HEAD and at a made-up holder of it (HEAD's records with the run's own times a day later, committed on no branch in a worktree inside the git directory, removed after). Exit 1 if a test passes at HEAD and fails there: it fails at every holder, and a holder cannot repair it. The made-up records are about the commit a holder would release, from git alone and with nothing built; exit 2, which is not a pass, if the made-up holder fails a check of a real one or the history is cut off (D251). Reads the commit, not the working copy. Minutes. No build, no network; sends, tags and moves nothing. PREVALIDATE_ARGS="--ref REF", --holder-tests, --json, --out FILE. Not part of validate.
	uv run python scripts/release_holder_prevalidate.py predict $(PREVALIDATE_ARGS)

release-holder-sweep: ## At a holder, before it is sent (D246): every committed file that still holds a value the holder superseded in the two records, and the tests that can read the records, run at the holder in a worktree. Exit 1 if one fails: the holder is stale and is not sent. Minutes, and not `make validate`, which is run at the holder after it. No build, no network; sends, tags and moves nothing. PREVALIDATE_ARGS="--ref REF --against OLD", --no-tests, --holder-tests, --json, --out FILE. Not part of validate.
	uv run python scripts/release_holder_prevalidate.py sweep $(PREVALIDATE_ARGS)

release-holder-prevalidate-check: ## Make the part git alone gives of each record under tests/fixtures/release/prevalidate_*.json (written with --out; none may be on file) again and fail if it differs (D246). Needs the history. Runs no test: the outcomes in them are of one run. `make test` holds the same (tests/test_release_holder_prevalidate.py).
	@set -e; for f in tests/fixtures/release/prevalidate_*.json; do [ -e "$$f" ] || { echo "no record on file"; break; }; uv run python scripts/release_holder_prevalidate.py --check "$$f"; done

release-evidence-status: ## For each record of a run on file in HEAD (a clone reproduced, the rig, the dataset tests timed, a hosted run): the commit it ran, how that commit's files differ from HEAD's in one word (exact, same-content, evidence-only, inputs-equal, stale, unknown), and its verdict (D202). Exit 1 unless HEAD is a holder, with or without commits of observations of it on top (D201, D214; their files are checked as `make post-holder-check` checks them), and each of the first three has a record that holds here and passed. Reads git, runs nothing, writes nothing, no network. RELEASE_EVIDENCE_ARGS="--ref REF" reads another commit, --json prints the whole. Not part of validate.
	uv run python scripts/release_evidence.py status $(RELEASE_EVIDENCE_ARGS)

release-evidence-plan: ## Where HEAD is in the order of a release (the last commit of work, its holder, the runs, the commit of their records, the second holder, with or without observations on top of a holder) and the step that follows (D202, D214); every attempt in the note of the runs, a stopped one named as stopped; at the last holder, what the tree holds of the hosted run at the tip (D240). Runs nothing, writes nothing.
	uv run python scripts/release_evidence.py plan

release-evidence-run: ## One run at HEAD, KIND=repro-fresh (most of an hour; at a holder only), rig-smoke (docker) or dataset-profile (long), with its record written into the git directory so the working copy stays the commit, and a note of every attempt kept there (D202). A kind that ended is not run again without RELEASE_EVIDENCE_ARGS=--again; a run that stopped is taken up; --dry-run prints the command; --with-dataset, for repro-fresh alone, asks the clone for its dataset step as well (D216). --wait-quiet and --require-quiet are handed to the clone's own gate, every refusal is a line of the refusals file in the git directory (or --refusals FILE), no attempt is written for one, and --disclose-none records the explicit no-other-work statement. Refuses a working copy with any change. Not part of validate.
	@test -n "$(KIND)" || { echo "release-evidence-run: KIND=repro-fresh, rig-smoke or dataset-profile is needed" >&2; exit 2; }
	uv run python scripts/release_evidence.py run $(KIND) $(RELEASE_EVIDENCE_ARGS)

release-evidence-collect: ## Copy the record of the last attempt of each kind from the git directory into the tree, name every attempt not copied, and say what is left to register by hand (D202). A kind `make release-evidence-plan` did not ask for, because a record in HEAD holds there and passed, is named as not run at this tree with that record and its word, and is no failure (D229); RELEASE_EVIDENCE_ARGS=--require-run=rig-smoke makes it one. Runs nothing.
	uv run python scripts/release_evidence.py collect $(RELEASE_EVIDENCE_ARGS)

rig-inputs-equal: ## Run nothing, ask no docker: for each rig-smoke record in HEAD, its word there, and what a run reads that the word `inputs-equal` does not compare, file by file with whether it moved; the target's parameters against the record's; the pinned images against the record's; and five claims, of which run-at-this-holder is no for a record of an earlier release (D229). RIG_INPUTS_EQUAL_ARGS="--ref REF", --json, or --require a,b (exit 1 unless each is true; default record-holds). Not part of validate.
	uv run python scripts/rig_inputs_equal.py status $(RIG_INPUTS_EQUAL_ARGS)

rig-preflight: ## `make rig-inputs-equal`, and what docker on this machine answers to commands that read (version, image inspect, ps): whether the pinned images are here, whether the image tagged lacuna-rig:dev is the one the record ran, whether a rig is up. Starts no container, builds no image, pulls nothing; not a run and not a record of one (D229). RIG_PREFLIGHT_ARGS="--ref REF --out tests/fixtures/repro/rig_preflight_NAME.json". Exit 1 if not ready. Docker. Not part of validate.
	uv run python scripts/rig_inputs_equal.py preflight $(RIG_PREFLIGHT_ARGS)

rig-inputs-equal-doc: ## Write docs/RIG-INPUTS-EQUAL.md from the script's lists, the rig records and the preflights on file (D229). DOC_ARGS=--check compares and writes nothing. Reads files, runs nothing.
	uv run python scripts/rig_inputs_equal.py doc $(DOC_ARGS)

release-evidence-rehearsal: ## The whole order of a release walked once on a toy repository, row by row of docs/EVIDENCE-ORDER-RUNBOOK.md, with three calls stopped on the way (D240). The holder's builders, the three runs and the hosted run are stand-ins: it holds the order and the words, and is not a run of anything. Seconds; no network, no docker.
	uv run pytest -q tests/test_release_evidence_rehearsal.py

rig-run-envelope: ## Run nothing, ask no docker: what a run of the rig reads at HEAD by the byte (the files the image copies once .dockerignore is applied, with their modes; the two recipes and every line of the Makefile all recipes run under; the manifest's four hashes made again from the commit), and each rig-smoke record in HEAD held to the commit it names (D241). RIG_RUN_ENVELOPE_ARGS="--ref REF", --json, or --require a,b (exit 1 unless each is true; default record-of-its-commit). run-at-this-holder is true only of a run. Not part of validate.
	uv run python scripts/rig_run_envelope.py status $(RIG_RUN_ENVELOPE_ARGS)

rig-run-gate: ## Before `make release-evidence-run KIND=rig-smoke`: every reason not to start (a change in the working copy; a file on disk the image would copy that the commit lacks, which git status does not show when .gitignore hides it; a mode that differs; a record of HEAD on file; no GNU time; docker not answering; a rig up), or none (D241). Starts no container, builds and pulls nothing; the docker commands are the three of `make rig-preflight`. Exit 0 go, 1 refused. Docker. Not part of validate.
	uv run python scripts/rig_run_envelope.py gate $(RIG_RUN_GATE_ARGS)

rig-run-steps: ## Print the commands of a run of the rig at a holder, in order, each with what it must leave, and whether a record of this release is on file (D241). Runs none of them.
	uv run python scripts/rig_run_envelope.py steps $(RIG_RUN_STEPS_ARGS)

rig-run-envelope-doc: ## Write docs/RIG-RUN-ENVELOPE.md from the script's lists and the rig records on file (D241). DOC_ARGS=--check compares and writes nothing. Reads git and files, runs nothing.
	uv run python scripts/rig_run_envelope.py doc $(DOC_ARGS)

release-evidence-register: ## Between `make release-evidence-collect` and `make release-evidence-commit`: write again, from the working copy, every file a script writes from the records on file (the tables of docs/REPRODUCE.md, the two pages on the rig records, D254's page, D258's packets and their page), in dependency components iterated to a byte fixedpoint with compressed envelopes read as their payloads (D305), say which moved, and run each script's own check (D261). REGISTER_ARGS=--check writes nothing and exits 1 if a record was copied and a file that reads it was not written again, or if the reports of a clone are a part of a repeat; `make release-evidence-commit` asks the same and refuses. The names in the two test files and the entry in the log stay by hand; run it again after them. Seconds; no network.
	uv run python scripts/release_evidence.py register $(REGISTER_ARGS)

rig-current-evidence: ## Run nothing, ask no docker: for each rig-smoke record in HEAD, the commits, the release manifests written and the days between its commit and HEAD, read from git; whether one is of this release; and why the one read is refused as a run of this release when it is not (D266). No age is a rule: RIG_CURRENT_EVIDENCE_ARGS="--require run-at-this-holder", or "--max-holders N --require within-holders", or "--max-days D --require within-days" (exit 1 unless each is true; default record-holds); --ref REF, --json. Not part of validate.
	uv run python scripts/rig_current_evidence.py age $(RIG_CURRENT_EVIDENCE_ARGS)

rig-current-evidence-plan: ## Where HEAD is in the order of a release (D202) and what a run of the rig is there: at H1 with the other runs it costs nothing more, at the tip a second commit of records and a third holder (D266). `make release-evidence-plan` does not ask for the rig while a record of an earlier release holds. Runs nothing, writes nothing.
	uv run python scripts/rig_current_evidence.py plan

rig-current-evidence-controls: ## The acceptance check of a rig record tried without docker: a record made in memory from HEAD, which it must take, and that record broken one way at a time, each of which it must refuse for the break's own reason (D266). Exit 1 if one control does not hold. The record in memory is a stand-in, is never written, and is evidence of the check alone.
	uv run python scripts/rig_current_evidence.py controls $(RIG_CURRENT_EVIDENCE_ARGS)

rig-current-evidence-accept: ## Every reason FILE is not the record of a run of the rig at HEAD, or none: its commit and release, its verdict, its four hashes against its commit's blobs, its parameters against the recipe, its images against the pinned ones, GNU time's word, a session, the docker version, and that it is no copy of a record on file (D266). Reads a file and git; does not say a run wrote the file.
	@test -n "$(FILE)" || { echo "rig-current-evidence-accept: FILE=path is needed" >&2; exit 2; }
	uv run python scripts/rig_current_evidence.py accept $(FILE) $(RIG_CURRENT_EVIDENCE_ARGS)

rig-current-evidence-run: ## One run of the rig at HEAD, held: `make rig-run-gate`'s reasons, the controls of the acceptance check, `make release-evidence-run KIND=rig-smoke`, then the acceptance check on the file the note of the runs names by its hash (D266). Refuses beside another run of the evidence at this tree (--beside lifts it) and, with --require-quiet, on a loaded machine. RIG_CURRENT_EVIDENCE_ARGS=--dry-run starts nothing; --again is another attempt. Exit 0 taken, 1 ended and not a pass, 2 nothing started, 3 stopped, 4 not quiet. Docker. Not part of validate.
	uv run python scripts/rig_current_evidence.py run $(RIG_CURRENT_EVIDENCE_ARGS)

rig-current-evidence-doc: ## Write docs/RIG-CURRENT-EVIDENCE.md from the script's lists alone: no record and no commit is in it, so a new record of the rig leaves it as it is (D266). DOC_ARGS=--check compares and writes nothing.
	uv run python scripts/rig_current_evidence.py doc $(DOC_ARGS)

release-evidence-commit: ## Commit the records of the runs and the files that register them, and nothing else: refuses any other change, and a record of a commit whose files are not HEAD's; a commit that is not of records alone is taken back (D202); refuses a working copy that is not registered whole, as `make release-evidence-register REGISTER_ARGS=--check` says it (D261). Pushes nothing. Then `make release-holder`.
	uv run python scripts/release_evidence.py commit

evidence-order-model: ## The order of the evidence as a table (the last commit of work, its holder, the runs, the second attempt, the copy, the registration, the commit of records, the second holder, the observation), its eight rules, and whether the table, scripts/release_evidence.py, the registering commands and docs/EVIDENCE-ORDER-RUNBOOK.md say one order (D268). Reads files, runs nothing, writes nothing. `make test` holds the same.
	uv run python scripts/evidence_order.py model

evidence-order-walk: ## The commits of the walk under HEAD by role against the order's grammar, the records each commit of records placed and whether each is of the holder under it, and for each kind whether this walk placed a record; then the tip before this walk: a kind that held there and has no record that holds here is `regressed` (D268). Exit 1 on a problem of order or a regression. EVIDENCE_ORDER_ARGS="--ref REF", "--against OLD", --json. Reads git, runs nothing, writes nothing, no network. Not part of validate.
	uv run python scripts/evidence_order.py walk $(EVIDENCE_ORDER_ARGS)

evidence-order-predict: ## At a commit of work, before the hour of the holder (D268): in a worktree inside the git directory, removed after, place made-up records as `make release-evidence-collect` would (the timing renamed to the commit; a second attempt of the newest report of a clone), run the registering commands, and run the test files that can read a record before and after. Exit 1 if a test passes at the commit and fails with a record placed and no entry says so (OWED in scripts/evidence_order.py), or a registering command changes a path a commit of records may not; exit 2, not a pass, if a record cannot be made up. A made-up record is not a run. Minutes. EVIDENCE_ORDER_ARGS="--depth all" runs every file that reaches a record but the ones it names as left out; --only profile, --json, --out FILE. Reads the commit, not the working copy. Not part of validate.
	uv run python scripts/evidence_order.py predict $(EVIDENCE_ORDER_ARGS)

evidence-order-predict-check: ## Run no test: fail if a record of a prediction under tests/fixtures/release/evidence_order_predict_*.json does not agree with itself, or the files it ran are not those its commit gives (D268). Needs the history. `make test` holds the same.
	@for f in tests/fixtures/release/evidence_order_predict_*.json; do uv run python scripts/evidence_order.py --check $$f || exit 1; done

evidence-order-closure: ## Between `make release-evidence-collect` and `make release-evidence-commit` (D268): what a partial copy has left out. A change that is not a path of evidence, a record of another tree, no entry in docs/DECISIONS.md, a second attempt without the report it repeats or that is a copy of it, generated lines that do not carry the record (the `--check` of each registering command). Exit 1 if anything is named. Runs no test, writes nothing.
	uv run python scripts/evidence_order.py closure

evidence-completeness: ## What the records of runs at HEAD are complete for, claim by claim (D216): held (what release-evidence-status asks), exact (the runs saw the whole content; never true of records in the tree), clone-dataset-step, dataset-dry-run (the rehearsal's, which stands in for it and is not it), hosted-at-holder, repeated; with what an evidence-only run did not see, the test files among it named, and the step that makes each claim true. EVIDENCE_COMPLETENESS_ARGS="--ref REF", --json, or --require a,b (exit 1 unless each is true; default held). Reads git, runs nothing, writes nothing, no network. Not part of validate.
	uv run python scripts/evidence_completeness.py $(EVIDENCE_COMPLETENESS_ARGS)

evidence-completeness-doc: ## Rewrite the generated block of docs/EVIDENCE-COMPLETENESS.md, which is the output of `make evidence-completeness` at the tip of the first walk of D202's order (D216). Runs nothing. `make test` fails if the block is not the script's.
	uv run python scripts/evidence_completeness.py --doc

tree-cap-integration-check: ## The machine gate integration runs on a candidate tree before accepting growth (D308): owed carry and pending bytes priced exactly against the unchanged cap, verdict within_cap_after_growth or refused_cap_unchanged, the owner actions that suffice priced on union paths, and the smallest sufficient cap move named. Exit 3 is the refusal: integration may execute only after a compliant owner/cap path, and never applies one itself. PENDING=<file-or-directory> prices growth not yet in the tree. Reads git; runs nothing, no network. Not part of validate: the verdict is read at the tree integration stands on, not assumed.
	uv run python scripts/tree_size_owner_execution.py --integration-check $(if $(PENDING),--pending $(PENDING))

tree-cap-movement-audit: ## Every cap move, tombstone or external reference in BASE..HEAD, each owner-authorized by a decision entry or not (D308); exit 2 names unauthorized movement. Nothing is authorized, moved, removed or substituted here. Reads git; no network. Not part of validate.
	uv run python scripts/tree_size_owner_execution.py --audit-movement $(BASE)

bytecap-compression-packet: ## The owner's byte-cap compression/externalization packet (D319): disjoint exact-byte JSON/JSONL compression rows, removal/external substitution and cap accounting, nothing applied or chosen. The scan compresses candidate bytes in memory and can take minutes on the full tree; reads git, no network, writes nothing. Not part of validate.
	uv run python scripts/tree_size_owner_execution.py --compression-packet

bytecap-compression-reader-audit: ## Statically audit executable readers for exact compression rows selected by PATHS="a.json b.jsonl" (default: every positive row; the full scan is expensive). Documentation references are visible but are not reader-gate inputs; dynamic readers remain a disclosed limit. Reads git, no network, writes nothing, applies nothing. Not part of validate.
	uv run python scripts/tree_size_owner_execution.py --compression-reader-audit $(foreach x,$(PATHS),--compression-path $(x))

bytecap-compression-preconditions: ## Print the fail-closed owner gates for PATHS (default: every positive row). DECISION=N OWNER=name YES=1 checks the exact selection token, reader-audit digest, aftercare terms, exclusions and clean tree. Exit 2 means not ready; nothing is applied or chosen. Not part of validate.
	uv run python scripts/tree_size_owner_execution.py --compression-preconditions $(foreach x,$(PATHS),--compression-path $(x)) $(if $(DECISION),--decision $(DECISION)) $(if $(OWNER),--owner $(OWNER)) $(if $(YES),--yes)

bytecap-compression-rehearsal: ## Exercise owner-gated exact-byte compression, pre-commit restore, registration, post-commit reverse-order reverts and byte comparison in a clone that is removed. Writes nothing in this clone, no network, applies nothing here. Not part of validate.
	uv run python scripts/tree_size_owner_execution.py --rehearse-compression

evidence-growth-policy: ## Byte budgets and the retention rules of D279: lossless compressed JSON, external references that never count as in-tree evidence, owner-decided tombstones and expiry, cap-move arithmetic with nothing applied. PENDING=<file-or-directory> prices growth not yet in the tree. Reads git; runs nothing and uses no network. Not part of validate beyond its tests.
	uv run python scripts/evidence_growth_policy.py $(if $(PENDING),--pending $(PENDING)) $(EVIDENCE_GROWTH_ARGS)

evidence-out-of-tree: ## Read reports of runs kept outside the clone (FILES="a.json b.json") with the records in the tree of HEAD (D230): the word each has at the commit, which are two attempts and which one, an attempt on hand that did not pass, a record in the tree that reads as of its own commit (impossible, counted for nothing), and where such a report may be committed. OUT=<a path outside the clone> writes the receipt; EVIDENCE_OUT_OF_TREE_ARGS="--verify RECEIPT" makes one again from the files. A record of the timed dataset tests that names its commit by 7 or more characters is read as of the one commit that begins so and holds the files it hashed, and for no more than `inputs-equal` (D262). Runs no clone, no rig, no test; no network. Exit 1 if a file is refused or a claim asked for with `--require` is not true.
	uv run python scripts/evidence_out_of_tree.py $(FILES) $(if $(OUT),--out $(OUT)) $(EVIDENCE_OUT_OF_TREE_ARGS)

evidence-out-of-tree-doc: ## Rewrite the generated block of docs/EVIDENCE-OUT-OF-TREE.md, which is the output of `make evidence-out-of-tree` at the tip of the tenth wave with no file named (D230). Runs nothing. `make test` fails if the block is not the script's.
	uv run python scripts/evidence_out_of_tree.py --doc

release-drift: ## Read what is public now (the Hub's listings, GitHub's refs and releases) and say what has moved since artifacts/release/rehearsal.json was read (D180). Exit 0 nothing blocks, 1 something does or the records are not of the commit HEAD releases, 2 a lookup did not answer or only degraded cached evidence exists. Rate-limited JSON reads get a bounded backoff; successful public states are cached in git metadata. RELEASE_DRIFT_ARGS can add --record FILE, --offline, --no-cache, --cache FILE or --backoff-seconds N. Cached evidence is typed degraded and is never unmoved. Needs the network unless --offline; no Hub key; downloads no file. Uploads nothing. Not part of validate.
	uv run python scripts/release_drift.py $(RELEASE_DRIFT_ARGS)

release-runbook: ## Write .release-build-runbook/PUBLISH.sh (ignored) from the records HEAD holds, for a release named TAG=...: the rehearsal's commands with every hash in them, in stages check, dataset, github. Refuses unless HEAD is a holder. Runs none of it, reads no network, uploads nothing (D180). Not part of validate.
	@test -n "$(TAG)" || { echo "release-runbook: TAG=<name of the release> is needed" >&2; exit 2; }
	uv run python scripts/release_drift.py --runbook --tag "$(TAG)" $(if $(HUB_TAG),--hub-tag "$(HUB_TAG)")

paper-versions: ## Rewrite artifacts/paper_versions.json from the paper-v* tags (needs git and the tags), then fail if the tree's label names a tag with other sources. Moves no tag. Not part of validate.
	uv run python scripts/paper_versions.py
	uv run python scripts/paper_versions.py --check

availability: ## Ask the public registries (DataCite, doi.org, PyPI, Hugging Face, the Git remote, arXiv; no key) what is available and rewrite artifacts/availability.json, every version DataCite lists under a named DOI included; arXiv is asked by three roads, its search API, DataCite's index of its DOIs and its OAI-PMH endpoint, every request a GET and nothing submitted; a part that every road refuses keeps the file's earlier answer, marked `carried`, and is stale after seven days (D124, D194, D210). Needs the network. Not part of validate.
	uv run python scripts/check_availability.py

availability-drift: ## Ask the same registries again, write nothing, and fail if an answer differs from artifacts/availability.json (exit 1), or if nothing differs and a lookup failed (exit 2); a refusal by arXiv's search API is a note, not a failure, when its records were read by another road and confirmed by arXiv (D210). Run before a deposit, a release or a citation of a row (D194). Needs the network. Not part of validate.
	uv run python scripts/check_availability.py --drift

availability-owner-decision: ## The arXiv record, the citation files and the day on the draft, read from committed files with no network and no git (D218): which text each identifier names, whether the four surfaces that date and label the draft agree, whether their day is the day of the last source change, which roads answered the lookup; and the owner's choices as exact edits (`--option NAME --diff` or `--apply` on the script). Writes tests/fixtures/repro/availability_owner_decision.json and docs/AVAILABILITY-OWNER-DECISION.md. Adopts nothing, edits no citation file and sends nothing to arXiv or Zenodo.
	uv run python scripts/availability_owner_decision.py

availability-owner-decision-check: ## That record and its page made again from the files and compared; writes nothing.
	uv run python scripts/availability_owner_decision.py --check

availability-owner-execution: ## D218's options as plans that can be run and taken back (D227), read from committed files with no network and no git: each plan's patch and the SHA-256 and git blob id of every file before and after it; checks of version and checksum consistency for the tree and for the tree after each plan; what a plan moves, found by reading the tree; how it is undone at each stage; the commands by the service each reaches. Writes tests/fixtures/repro/availability_owner_execution.json, the patches beside it and docs/AVAILABILITY-OWNER-EXECUTION.md. Applies nothing: `--plan NAME --apply` on the script is the owner's, and nothing is sent to arXiv, Zenodo, Hugging Face or GitHub.
	uv run python scripts/availability_owner_execution.py

availability-owner-execution-check: ## That record, its page and its patches made again from the files and compared, and the adoption file held to the citation files; writes nothing.
	uv run python scripts/availability_owner_execution.py --check

availability-owner-execution-status: ## Whether a plan is applied: exit 0 if nothing is adopted and the files are the ones the record was made from, 3 if a plan is applied and its files have the hashes its adoption holds, 1 otherwise. Writes nothing.
	uv run python scripts/availability_owner_execution.py --status

availability-owner-rehearsal: ## Each plan run in a clone of HEAD: applied, the records made again, committed, the paper built where a source moved, taken back with `git revert`, and the tests that fail after each stage written to tests/fixtures/repro/availability_owner_rehearsal.json (D227). Needs git, a clean working copy and tectonic; some minutes. Nothing leaves the clone. Not part of validate.
	uv run python scripts/availability_owner_rehearsal.py

ci-runs: ## Read runs of the workflow from GitHub (RUNS="id id ...", a token with read access in GITHUB_TOKEN; it is written nowhere) into tests/fixtures/ci/runs/<id>.json, one record a run: jobs, steps, the lines of the logs that say what ran, each share's report as counts and times; then write docs/CI-RUNS.md from the records (D178). Needs the network. Not part of validate.
	uv run python scripts/ci_runs.py --fetch $(RUNS) --report

ci-runs-check: ## Fail unless each record of a CI run agrees with itself and with the older shares_runs.json, docs/CI-RUNS.md is what the records give, and no document cites a run that has no record, a time or a line of a cited run that its record does not hold, or (decision log, from D178) the host's CI with no run or record named. No network. tests/test_ci_runs.py runs the same check inside `make test`.
	uv run python scripts/ci_runs.py --check

post-holder-record: ## At a release holder, after it is sent: read the hosted run RUN="<id>" at it from GitHub (GITHUB_TOKEN, written nowhere), write its record under artifacts/release/observations/<the release commit's id>/ and commit that file alone. The folder is the one the manifest's content hash leaves out for that release commit, so HEAD is a holder of it still (D201). Refuses a run of a commit that is not one of HEAD's commits of records: CARRIED=1 records a run at a holder of an earlier release commit as ordinary work, before the next holder. Needs the network. Not part of validate.
	uv run python scripts/post_holder_record.py record $(RUN) $(if $(CARRIED),--carried)

post-holder-check: ## Fail unless every observation in HEAD's tree is a record in the script's bytes, chained to the one before, of a run at a holder of its folder's release commit, added once after that holder and after the record before it, and never changed, with no key the script does not write and in a clone that reads its own history (D201, D215). No network. tests/test_post_holder_record.py and the tests of the tip run the same inside `make test`.
	uv run python scripts/post_holder_record.py check

post-holder-status: ## The observations in HEAD's tree in order, each run's conclusion and counts, and every problem. No network, writes nothing. `make post-holder-chain` says which link each is of.
	uv run python scripts/post_holder_record.py status

post-holder-live: ## Read every observed run from GitHub again (GITHUB_TOKEN) and fail if a record is not what the host gives now. Only while GitHub keeps the run. Not part of validate.
	uv run python scripts/post_holder_record.py live

post-holder-chain: ## For each release commit with observations, and the one HEAD releases: the commits on top that release it, the runs recorded at each, and one word per link (recorded, noted, open-inherent, open-carriable, open-earlier). The last link of a chain HEAD is on is never recorded in HEAD's tree (D217). No network, writes nothing. JSON=1 for one object on standard output.
	uv run python scripts/post_holder_chain.py chain $(if $(JSON),--json)

post-holder-last-link: ## Ask GitHub (GITHUB_TOKEN) what ran at each last link the tree does not record, and print it. Writes nothing; exit 1 unless each has one run and it succeeded. Not part of validate.
	uv run python scripts/post_holder_chain.py last-link

post-holder-note: ## Keep the hosted run RUN="<id>" at a holder as a git note on the commit it was of (refs/notes/lacuna-post-holder): no commit on the branch, HEAD and the holder unchanged, nothing sent. A note is in no tree, hash or archive (D217).
	uv run python scripts/post_holder_chain.py note $(RUN)

post-holder-carry: ## At a commit of work after the holder: put the noted run RUN="<id>" in the tree as ordinary work (post-holder-record with CARRIED=1, from the note), one commit, alone.
	uv run python scripts/post_holder_chain.py carry $(RUN)

post-holder-carry-rehearsal: ## Before the carry: walk `make post-holder-notes-import` and `make post-holder-carry` for the run RUN="<id>" and the exported note FILE="<path>" in a clone of HEAD that is thrown away, and print the path, SHA-256, byte cost and tree-cap verdict of the record the carry will write (D249). FILE_SHA256 and NOTE_SHA256 hold the file to the two hashes the report of the release names. At a holder it shows the refusal and makes the commit of work in the clone. Writes nothing in this clone, no network. Not part of validate.
	uv run python scripts/post_holder_carry_rehearsal.py $(RUN) --file $(FILE) $(if $(FILE_SHA256),--file-sha256 $(FILE_SHA256)) $(if $(NOTE_SHA256),--note-sha256 $(NOTE_SHA256)) $(if $(JSON),--json)

post-holder-carry-sequence: ## Before several carries owed at once: rehearse each alone (`make post-holder-carry-rehearsal`) and then make them one after another in clones of HEAD that are thrown away, in the order given and in every other, for CARRIES="RUN:FILE:FILE_SHA256:NOTE_SHA256 RUN:FILE:..." (oldest holder first; the hashes are the two the report of the release names and may be left out; a path with no space or colon). Holds each record to the bytes its rehearsal alone foretold whichever carry is made first, and prints each path and SHA-256 and what is owed after all of them (D264). Writes nothing in this clone, no network. Not part of validate.
	uv run python scripts/post_holder_carry_sequence.py $(foreach c,$(CARRIES),--carry $(c)) $(if $(JSON),--json)

post-holder-carry-path: ## The exact carry path of every noted run owed at HEAD, for CARRIES="RUN:FILE:FILE_SHA256:NOTE_SHA256 RUN:FILE:..." (oldest holder first; both hashes required, as the report of the release names them): the sequence rehearsal of D264, every open link covered or named outside the path (the older zero-run holder link with its execution-time `last-link` branch), and the byte price of the records cumulative in the order given against the unchanged tree cap (D301). Exit 3 is the cap refusal: integration may execute only after a compliant owner/cap path. OUT="<path>" writes the distilled artifact. Writes nothing else in this clone, no network. Not part of validate.
	uv run python scripts/post_holder_carry_path.py $(foreach c,$(CARRIES),--carry $(c)) $(if $(JSON),--json) $(if $(OUT),--out $(OUT))

post-holder-carry-path-rederived-check: ## The machine boundary on the wave-19 carry-path rederivation committed in-tree (D313): the exact tracked bytes of its pre-carry head recomputed from git objects, the cumulative arithmetic and verdict rederived, every carry's record held to the pinned SHA-256 and byte count in this tree, the named commits held to exist, the envelope held to the writer's canonical encoding, and the wave-17 artifact held to its distinct head and refusal verdict; the rehearsal walk, export-file pins, visible bytes at build and open-link status are printed as reported provenance, not re-verified. Exit 1 names a problem. Reads git, no network, writes nothing. Not part of validate: the same boundary is a test of the suite.
	uv run python scripts/post_holder_carry_path_rederived.py $(if $(JSON),--json)

post-holder-notes-check: ## Fail unless every note of this clone is the script's bytes, on a holder of the release commit it names, added once, and equal to the tree's record of the same run where there is one. No network. Not part of validate: a holder is not made or unmade by a ref outside its history.
	uv run python scripts/post_holder_chain.py check

post-holder-notes-policy: ## Where a post-holder note lives after the clone that made it: the four choices, the default (nothing is sent) and the owner's choice if one is set in scripts/post_holder_notes.py (D231, docs/POST-HOLDER-NOTES-POLICY.md). No network, writes nothing.
	uv run python scripts/post_holder_notes.py policy

post-holder-notes-status: ## The notes of this clone, whether the tree records each run, and every last link the tree does not record, with the step that pays it. REQUIRE=1 exits 1 if a run can be carried now and is not. No network, writes nothing. Not part of validate.
	uv run python scripts/post_holder_notes.py status $(if $(REQUIRE),--require-carried)

post-holder-notes-export: ## Write the note of the run RUN="<id>" to OUT="<a path outside the working copy>", to be kept beside the report of the release: the way a note reaches a clone that did not make it without a ref on the host (D231). Sends nothing, commits nothing.
	uv run python scripts/post_holder_notes.py export $(RUN) --out $(OUT)

post-holder-notes-import: ## Attach the note in FILE="<a file post-holder-notes-export wrote>" to its commit in this clone, after every check of the file and of the note; `make post-holder-carry` then files it. HEAD and the working copy are unchanged, nothing is sent.
	uv run python scripts/post_holder_notes.py import $(FILE)

post-holder-notes-remote: ## git ls-remote of the notes ref on origin, and one word for how this clone's ref stands to it (absent-both, local-only, remote-only, equal, local-ahead, remote-ahead, diverged, remote-unread). Fetches nothing, sends nothing, writes nothing.
	uv run python scripts/post_holder_notes.py remote

post-holder-notes-send-plan: ## Everything that stops a send of the notes ref to origin (the owner has not chosen it; a note does not check; the send would replace a note), or the one command for a person to run. The script runs no send and has no code that could (D231).
	uv run python scripts/post_holder_notes.py send-plan

post-holder-notes-trigger-check: ## After the notes ref was sent: ask GitHub (GITHUB_TOKEN) whether any workflow ran at a commit of the ref. Exit 0 none, 1 a run did, 2 the host does not hold the ref so an empty answer would say nothing. Writes nothing. Not part of validate.
	uv run python scripts/post_holder_notes.py trigger-check

ci-runs-live: ## Read every recorded run from GitHub again (GITHUB_TOKEN) and fail if a record is not what the host gives now. Only while GitHub keeps the run's logs and the shares' reports (14 days for the reports). Not part of validate.
	uv run python scripts/ci_runs.py --live

decision-reference-audit: ## Compare the committed repo-wide audit of wave-16 renumbered-decision references (D290). Regenerate with `uv run python scripts/decision_reference_audit.py --write`; `--apply` repairs stale mutable references. Reads git; no network.
	uv run python scripts/decision_reference_audit.py --check

integration-counts: ## Print git's generated integration-count block for TIP (default HEAD) over BASE=<ref>, including typed red-holder ancestry (D263) and whether one is inside the counted range (D283). Run after the last commit. Exit 2 for a shallow or non-ancestral count.
	@test -n "$(BASE)" || { echo "integration-counts: BASE=<ref> is needed" >&2; exit 2; }
	@uv run python scripts/integration_counts.py --base $(BASE) --tip $(or $(TIP),HEAD) $(INTEGRATION_COUNTS_ARGS)

integration-counts-place: ## Atomically insert or replace REPORT=<file>'s generated block for BASE and TIP, only if the resulting report passes; then reread and check it. Run after the last commit.
	@test -n "$(BASE)" || { echo "integration-counts-place: BASE=<ref> is needed" >&2; exit 2; }
	@test -n "$(REPORT)" || { echo "integration-counts-place: REPORT=<file> is needed" >&2; exit 2; }
	@uv run python scripts/integration_counts.py --base $(BASE) --tip $(or $(TIP),HEAD) --place "$(REPORT)"

integration-counts-check: ## Hold REPORT=<file>, in the tree or out, to git for BASE and TIP: exit 1 if it has no block, if its block is not byte for byte what git gives now (a block made before the last commit names another tip), if a count typed outside the block in a form read is not git's, or if holder wording hides red ancestry or moves its validate_failed outcome to the final holder (D283). Other mentions of commits are printed and not judged.
	@test -n "$(BASE)" || { echo "integration-counts-check: BASE=<ref> is needed" >&2; exit 2; }
	@test -n "$(REPORT)" || { echo "integration-counts-check: REPORT=<file> is needed" >&2; exit 2; }
	@uv run python scripts/integration_counts.py --base $(BASE) --tip $(or $(TIP),HEAD) --check "$(REPORT)"

integration-counts-record-check: ## The record of past ranges, tests/fixtures/repro/integration_counts.json, counted again from git and compared. A range between two commits does not move, so it is never stale; exit 2 where the history is cut off.
	@uv run python scripts/integration_counts.py --record tests/fixtures/repro/integration_counts.json --check

generated-fixedpoint: ## Rewrite generated inputs before their readers.
	$(MAKE) owner-decision-packets
	$(MAKE) dataset-tests-one-share-execution
	$(MAKE) dataset-tests-one-share-decision
	uv run python scripts/study6_registration.py
	uv run python scripts/study6_decisions.py
	uv run python scripts/study6_whatif.py

validate: ## Exit condition.
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) privacy-gate

validate-shares: ## `make validate` with its test step already run elsewhere in shares (`make test-share`, once per share, on any machines): lint, the check that the shares are the whole of `make test` and green, privacy-gate. What CI's last job runs (D170).
	$(MAKE) lint
	$(MAKE) test-shares-check
	$(MAKE) privacy-gate
