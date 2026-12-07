# Targets are the table of contents. validate needs no key, no GPU, no network.
# PYTHONPATH: uv's editable .pth is flagged hidden on macOS and Python 3.13 skips it.
export PYTHONPATH := $(CURDIR)/src
# macOS tar and cp write a `._name` beside each file that has extended attributes unless
# this is set. No target here may leave one in an archive, a copy or the rig image.
export COPYFILE_DISABLE := 1
# What privacy-gate greps for. scripts/hygiene.py holds the same shapes, and
# tests/test_hygiene.py holds both to one planted corpus.
KEY_SHAPES := (sk-[A-Za-z0-9]{20,}|sk-(ant|proj|or-v1|svcacct|admin)-[A-Za-z0-9_-]{20,}|oc_sk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|Bearer [A-Za-z0-9._-]{20,}|A[KS]IA[0-9A-Z]{16}|mstrl_[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|xox[abposr]-[A-Za-z0-9-]{10,}|gsk_[A-Za-z0-9]{40,}|xai-[A-Za-z0-9]{40,}|npm_[A-Za-z0-9]{36}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY)
.PHONY: help install lint test sim sim-smoke privacy-gate hygiene validate validate-fast repro-stable warning-gate ev1-readiness ev1-power ev1-schema-test ev1-leak-test ev1-smoke-scripted archive-schema-test archive-verify-study5 archive-verify-study6s archive-verify-study7s repro-headline repro-fresh card paper paper-check dataset rig-smoke dist-check release-bundle release-manifest release-manifest-check floor floor-check paper-versions outage-floor outage-floor-check study6s-report study6s-report-check study6s-verify study7s-verify study7s-report study7s-report-check pypi-diff pypi-diff-check

help: ## List targets.
	@grep -E '^[a-z0-9-]+:.*?## .*$$' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

install: ## uv sync with the dev group.
	uv sync --group dev

lint: ## ruff check + format check.
	uv run ruff check src tests scripts
	uv run ruff format --check src tests scripts

test: ## pytest.
	uv run pytest -q

sim: ## Full simulator coverage sweep (~6 min). Writes artifacts/sim_coverage.json.
	uv run python scripts/sim_coverage.py --reps 500 --seed 2026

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

outage-floor: ## Rewrite artifacts/robustness/study5-outage-floor.json and docs/STUDY5-OUTAGE-FLOOR.md from artifacts/study5/confirm.json: two floors that know the rig, beside the registered estimate. Post hoc (D141).
	uv run python scripts/study5_outage_floor.py

outage-floor-check: ## Fail if either is stale. Also run by `make test`.
	uv run python scripts/study5_outage_floor.py --check

study6s-report: ## Rewrite docs/STUDY6S.md from artifacts/study6s/confirm.json (D148). The runs themselves are scripts/study6s_runs.py; see docs/PREREG-STUDY6S.md.
	uv run python scripts/study6s_report.py

study6s-report-check: ## Fail if docs/STUDY6S.md is stale. Also run by `make test`.
	uv run python scripts/study6s_report.py --check

study6s-verify: ## Fetch study 6S's 264 run folders (branch data/study6s-runs), check them against the committed hashes, rerun the registered analysis and compare it with artifacts/study6s (D149). Needs the network; about 9 CPU-minutes.
	uv run python scripts/study6s_verify.py

study7s-verify: ## The same for study 7S's 96 run folders (branch data/study7s-runs).
	uv run python scripts/study6s_verify.py --study 7s

study7s-report: ## Rewrite docs/STUDY7S.md from artifacts/study7s/confirm.json. The runs are scripts/study7s_runs.py; see docs/PREREG-STUDY7S.md.
	uv run python scripts/study7s_report.py

study7s-report-check: ## Fail if docs/STUDY7S.md is stale.
	uv run python scripts/study7s_report.py --check

pypi-diff: ## Download the wheel PyPI serves as 1.0.0 and rewrite artifacts/release/pypi-diff.json: which modules differ from this tree (D151). Needs the network.
	uv run python scripts/pypi_diff.py

pypi-diff-check: ## Fail if artifacts/release/pypi-diff.json is not true of this tree. No network.
	uv run python scripts/pypi_diff.py --check

card: ## Rewrite MEASUREMENT_CARD.json from the artifacts on disk.
	uv run python scripts/make_card.py

paper: ## Regenerate the tables and figures from artifacts, build paper/lacuna-v1.pdf, the one paper (tectonic), and record the build in paper/lacuna-v1.build.json. Drafts in paper/archive are not built.
	uv run python scripts/paper_tables.py
	uv run --group paper python scripts/paper_figures.py
	cd paper && export SOURCE_DATE_EPOCH="$$(cat SOURCE_DATE_EPOCH)" \
	  && tectonic -X compile --keep-logs lacuna-v1.tex \
	  && uv run python build_manifest.py

paper-check: ## Fail on any unsourced number, pending section or missing-artifact table, and on a paper that is not built from these sources (needs the PDF, its log and pdftotext: nothing about the built paper is skipped).
	PAPER_FINAL=1 uv run pytest -q tests/test_paper.py tests/test_paper_number_ledger.py tests/test_zenodo_and_bib.py

dataset: ## Build dataset/ and dry-run the HF publish, which runs the tests and validator itself. Uploads nothing.
	uv run --group dataset python scripts/build_dataset.py
	uv run --group dataset python scripts/publish_dataset.py --dry-run

repro-headline: ## Rerun the registered held-out replay and H1-H4 into a temp dir; fail if H1-H4, fin_mid or an estimator with no W1:W2 term differ, or a solver-sensitive cell at fin_mid_rho100 leaves its declared envelope (D121; --strict fails on any difference). No key, no network.
	uv run python scripts/repro_headline.py

repro-fresh: ## Clone HEAD into an empty temp dir and reproduce it there: install, validate, card, tables, figures, paper, paper-check, dist-check, repro-headline; fail if a regenerated file differs from the committed one. Needs tectonic and pdftotext (absent: exit 2, never a pass) and the network for packages and the TeX bundle. Most of an hour. Not part of validate.
	uv run python scripts/fresh_clone_repro.py $(REPRO_FRESH_ARGS)

rig-smoke: ## One unstressed run of the study-5 rig (docker; ~1 min). Prints counts, loss per witness and the integrity check. Not part of validate.
	rm -rf artifacts/rig/runs/smoke
	uv run python scripts/rig_run.py --run smoke --sessions 4 --pace 0.5 --stagger 1

dist-check: ## Build the sdist and wheel into a temp dir, install the wheel in a fresh venv with no extra, run `lacuna` there. Uploads nothing. Not part of validate.
	LACUNA_DIST_CHECK=1 uv run pytest -q tests/test_dist.py tests/test_hygiene.py

release-bundle: ## Pack HEAD into release/: one deterministic .tar.gz per component, SHA256SUMS and RELEASE-INDEX.json, then rebuild and compare. Reads the commit, not the working copy. Uploads nothing. Not part of validate.
	uv run python scripts/release_bundle.py
	uv run python scripts/release_bundle.py --check release

release-manifest: ## Build HEAD's release bundle and dataset twice each, in a clean worktree, and write their hashes and a comparison with the published dataset to artifacts/release/manifest.json. Reads the commit, not the working copy; reads the Hub's public listing with no key. Uploads nothing. Not part of validate.
	uv run --group dataset python scripts/release_manifest.py --hub

release-manifest-check: ## Rebuild the commit artifacts/release/manifest.json names and fail if a hash differs. Needs that commit in the clone's history. No network. Not part of validate.
	LACUNA_RELEASE_CHECK=1 uv run --group dataset pytest -q tests/test_release_manifest.py

paper-versions: ## Rewrite artifacts/paper_versions.json from the paper-v* tags (needs git and the tags), then fail if the tree's label names a tag with other sources. Moves no tag. Not part of validate.
	uv run python scripts/paper_versions.py
	uv run python scripts/paper_versions.py --check


validate-fast: ## First-line PR gate: lint, focused offline tests and stable supported-path reproduction. Hard caller budget: timeout 300; stage budgets are Linux wall-clock enforcement.
	timeout 60 $(MAKE) lint
	timeout 210 env PYTHONWARNINGS='error::RuntimeWarning' uv run pytest -q \
		tests/test_public_api.py tests/test_numerics.py tests/test_existence.py \
		tests/test_public_coherence.py tests/test_ev1.py tests/test_raw_archive_verify.py \
		tests/test_availability.py tests/test_published_claims.py tests/test_hygiene.py \
		tests/test_dist.py tests/test_cli.py tests/test_lock_diff.py tests/test_pypi_diff.py
	timeout 15 $(MAKE) privacy-gate
	timeout 15 $(MAKE) pypi-diff-check
	tmp="$$(mktemp)"; timeout 90 uv run python scripts/repro_public_path.py --out "$$tmp"; rc=$$?; rm -f "$$tmp"; exit $$rc

warning-gate: ## Supported-estimator tests with RuntimeWarning as an error.
	PYTHONWARNINGS='error::RuntimeWarning' uv run pytest -q \
		tests/test_public_api.py tests/test_numerics.py tests/test_existence.py

repro-stable: ## Stable supported-path numerical gate. Writes nothing unless scripts/repro_public_path.py is given a scratch --out; not the frozen registered estimator reproduction.
	uv run python scripts/repro_public_path.py

ev1-power: ## Rewrite artifacts/ev1/power.json: exact arithmetic only, no measurement.
	uv run python scripts/ev1_power.py

ev1-readiness: ## Rewrite artifacts/ev1/readiness.json. Absent evidence is false; the committed state is BLOCKED.
	uv run python scripts/ev1_readiness.py

ev1-schema-test: ## EV-1 schema, randomization, transformer and readiness tests. No sessions and no statistical pilot.
	uv run pytest -q tests/test_ev1.py

ev1-leak-test: ## Same enforcement surface as the schema test: recursive denied-key, environment and transformer checks.
	uv run pytest -q tests/test_ev1.py -k 'observation or transform or live_harness'

ev1-smoke-scripted: ## Harness-only operational smoke: schemas, blocked live boundary, power/readiness artifacts. Prints no coverage.
	uv run pytest -q tests/test_ev1.py tests/test_public_coherence.py -k 'ev1 or live or readiness or power'

archive-schema-test: ## Synthetic raw-archive verifier tests. Does not claim study archives are present or externally verified.
	uv run pytest -q tests/test_raw_archive_verify.py

validate: ## Exit condition.
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) privacy-gate

archive-verify-study5: ## BLOCKED unless artifacts/archives/study5-clean.tar.gz is supplied; verifies structure and any raw witness layout present.
	@test -f artifacts/archives/study5-clean.tar.gz || { echo "archive-verify-study5: BLOCKED: cleaned archive not present"; exit 2; }
	uv run python scripts/raw_archive_verify.py artifacts/archives/study5-clean.tar.gz --report artifacts/archives/study5-verify-report.json

archive-verify-study6s: ## BLOCKED unless artifacts/archives/study6s-clean.tar.gz is supplied; verifies structure and exact reconstructed counts/tables.
	@test -f artifacts/archives/study6s-clean.tar.gz || { echo "archive-verify-study6s: BLOCKED: cleaned archive not present"; exit 2; }
	uv run python scripts/raw_archive_verify.py artifacts/archives/study6s-clean.tar.gz --records artifacts/study6s/records.json --report artifacts/archives/study6s-verify-report.json

archive-verify-study7s: ## BLOCKED unless artifacts/archives/study7s-clean.tar.gz is supplied; verifies structure and exact reconstructed counts/tables.
	@test -f artifacts/archives/study7s-clean.tar.gz || { echo "archive-verify-study7s: BLOCKED: cleaned archive not present"; exit 2; }
	uv run python scripts/raw_archive_verify.py artifacts/archives/study7s-clean.tar.gz --records artifacts/study7s/records.json --report artifacts/archives/study7s-verify-report.json
