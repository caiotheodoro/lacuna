# Targets are the table of contents. validate needs no key, no GPU, no network.
# PYTHONPATH: uv's editable .pth is flagged hidden on macOS and Python 3.13 skips it.
export PYTHONPATH := $(CURDIR)/src
.PHONY: help install lint test sim sim-smoke privacy-gate validate repro-headline repro-fresh card paper paper-check dataset rig-smoke dist-check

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

privacy-gate: ## Fail if a key-shaped string is in a tracked or untracked non-ignored file.
	@files="$$(git ls-files -co --exclude-standard)"; \
	if [ -z "$$files" ]; then echo "privacy-gate: no files"; exit 0; fi; \
	if echo "$$files" | xargs grep -nE '(sk-[A-Za-z0-9]{20,}|oc_sk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|Bearer [A-Za-z0-9._-]{20,}|AKIA[0-9A-Z]{16}|mstrl_[A-Za-z0-9_-]{20,})' -- 2>/dev/null; then \
	  echo "privacy-gate: secret-looking string found" >&2; exit 1; fi; \
	echo "privacy-gate: clean"

card: ## Rewrite MEASUREMENT_CARD.json from the artifacts on disk.
	uv run python scripts/make_card.py

paper: ## Regenerate the tables and figures from artifacts, build paper/lacuna-v1.pdf, the one paper (tectonic), and record the build in paper/lacuna-v1.build.json. Drafts in paper/archive are not built.
	uv run python scripts/paper_tables.py
	uv run --group paper python scripts/paper_figures.py
	cd paper && export SOURCE_DATE_EPOCH="$${SOURCE_DATE_EPOCH:-$$(git log -1 --format=%ct -- lacuna-v1.tex refs.bib tables figures 2>/dev/null || echo 0)}" \
	  && tectonic -X compile --keep-logs lacuna-v1.tex \
	  && uv run python build_manifest.py

paper-check: ## Fail on any unsourced number, pending section or missing-artifact table, and on a paper that is not built from these sources (needs the PDF, its log and pdftotext: nothing about the built paper is skipped).
	PAPER_FINAL=1 uv run pytest -q tests/test_paper.py tests/test_zenodo_and_bib.py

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
	LACUNA_DIST_CHECK=1 uv run pytest -q tests/test_dist.py

validate: ## Exit condition.
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) privacy-gate
