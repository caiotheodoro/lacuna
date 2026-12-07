# Reproducing from a clone

What a clone of this repository can regenerate, what it needs, and what a run of it on
record gave. The decision trail on reproduction is D60 and D119 to D121 in
`docs/DECISIONS.md`; this file adds no claim about a result.

## What is needed

| For | Tool | Notes |
|---|---|---|
| everything | `git`, `make`, [`uv`](https://docs.astral.sh/uv/) | `uv` downloads the interpreter and the packages `uv.lock` names. |
| `make paper` | [`tectonic`](https://tectonic-typesetting.github.io/) | Downloads its TeX bundle on the first build. |
| `make paper-check` | `pdftotext` (poppler-utils) | It reads the built PDF; without it the target fails, it does not skip. |
| `make rig-smoke` | `docker` | Not part of any target below. |

No key and no GPU. `make validate` needs no network after `make install`.

The repository does not pin an interpreter: `uv` takes the newest one it finds or can
download that satisfies `requires-python`. CI runs 3.11. To choose, set `UV_PYTHON`
before `make install` (`UV_PYTHON=3.11 make install`). The versions each recorded run
got are in its report, below.

## One command

```bash
make repro-fresh
```

`scripts/fresh_clone_repro.py` clones `HEAD` into an empty temporary directory, so it
starts with the committed tree and nothing else (no `.venv`, no PDF, no ignored file),
and runs there, in order:

| Step | Command | Passes when |
|---|---|---|
| `install` | `make install` | exit 0 and `uv.lock` unchanged |
| `lint`, `test`, `privacy-gate` | the three parts of `make validate` | exit 0 |
| `card` | `make card` | `MEASUREMENT_CARD.json` comes out as committed |
| `tables` | `scripts/paper_tables.py` | every file under `paper/tables` comes out as committed |
| `figures` | `scripts/paper_figures.py` | every file under `paper/figures` comes out as committed |
| `paper` | `make paper` | `paper/lacuna-v1.build.json` comes out as committed: the PDF built here has the SHA-256 recorded there |
| `paper-check` | `make paper-check` | exit 0 |
| `dist-check` | `make dist-check` | exit 0 |
| `repro-headline` | `scripts/repro_headline.py` | exit 0; its own report is embedded |

"Comes out as committed" is `git status --porcelain` printing nothing in the clone after
the step. A step that exits 0 and leaves a difference fails.

A step whose tool is missing is recorded as `unavailable` and the run ends `incomplete`
with exit status 2; it is not counted as passed. `make dataset` is left out by default:
its publish dry-run runs `tests/test_dataset.py` and `tests/test_dataset_mutations.py`
against the built `dataset/` under a time limit of its own
(`scripts/publish_dataset.py`), which is the longest step here. Ask for it with
`make repro-fresh REPRO_FRESH_ARGS="--steps install,dataset"`. Other arguments:
`--python 3.11`, `--ref <commit>`, `--skip <steps>`, `--keep <dir>`, `--report <file>`.

`repro-headline` passing is not an exact reproduction on every machine. The four
estimators that fit a W1:W2 term at `fin_mid_rho100` are held to a declared envelope
(D121), and the embedded report says `envelope` and lists each cell that differs when
they are not identical to the artifact.

It does not pass on every machine either. On GitHub's hosted runners (kernel SkylakeX) it
exited 1 in four jobs of four, with `ll_bic` at `fin_mid_rho100` under signature linkage
outside the envelope; with `OPENBLAS_CORETYPE=Haswell` the same runners gave `envelope` in
three jobs of three, with 28, 28 and 18 differing cells
(`tests/fixtures/repro/hosted_runs.json`, D143, D144). The `repro-headline` workflow reports
both and gates on neither. `make repro-headline` itself pins nothing.

## Supported-path stable reproduction

`make repro-stable` is different from `make repro-headline`. It does not touch the frozen
registered estimators and does not claim bitwise portability. It runs the supported public
path, `ll_bic_extended` through `lacuna.public.estimate_table`, on committed synthetic
boundary and interior tables under `RuntimeWarning` as an error. Exact categorical
structure and integer interval endpoints must match. Only the non-integral point estimate
uses the floating comparison `absolute error <= max(1e-9, 1e-9 * abs(reference))`.
The gate writes nothing unless `--out` names a scratch path, because machine/toolchain
facts and elapsed seconds are volatile and must not dirty a tracked file merely because
validation ran. `artifacts/repro/stable-report.json` is a recorded first-implementation
snapshot, not a file refreshed by every passing gate.

`make validate-fast` is the first-line offline signal. It has Linux wall-clock stage
budgets and contains lint, focused public/numerics/existence/availability/hygiene/CLI
tests, the offline PyPI-diff tests and target, the archive-verifier tests, privacy, and
`repro-stable` to a scratch file. It is not a replacement for full `make validate`.

The canonical validation environment is the declared dev dependency group and nothing
else: `make install` (`uv sync --group dev`) in a clean clone, then `make validate`. In
that environment `tests/test_dataset_mutations.py` skips at its `importorskip` boundary
(PyYAML is in the optional `dataset` group) and the one matplotlib-gated drawing test
skips (matplotlib is in the `paper` group). `uv.lock` is frozen registration evidence —
`artifacts/study6s/registered.json` and `artifacts/study7s/registered.json` record its
SHA-256 and the study tests hold the file to it — so dependency declarations cannot be
edited after the freeze to make a larger environment "declared". The canonical count is
therefore the clean-clone serial count, and a pass count produced in a contaminated
pre-existing environment is not validation evidence and must not be reported as one.

The optional parallel/mutation-inclusive run uses an exact, pinned, ephemeral overlay
that does not edit the lock or the project environment:

```sh
uv run --with pytest-xdist==3.8.0 --with pyyaml==6.0.3 pytest -q -n 4
```

That invocation is reproducible: anyone can run the same pins against the same lock and
tree. It is documented here so that a count reported from it names its exact environment;
it is a convenience accelerant over the same test suite, not a replacement for the
canonical clean-clone gate, and the PyYAML overlay exists because the dataset-mutation
suite is worth running in validation even though PyYAML belongs to the `dataset` group.

The `make paper` tectonic build emits `warning: TeX rerun seems needed, but stopping at
6 passes` together with `warning: internal consistency problem when checking if
lacuna-v1.bbl changed`. This is carried, not solved: bibtex regenerates `lacuna-v1.bbl`
on each pass and tectonic's change detection never quiesces within its pass limit, so
the warning does not prove that TeX reached a converged fixed point. What is known: two
independent `make paper` invocations produce byte-identical PDFs and manifests, so the
output is stable in practice on one host. The warning must not be read as proof of
convergence, and a future correction that makes the bibliography pass quiesce should
retire this paragraph.

`scripts/openblas_dispatch.py` is an auxiliary probe for CI kernels: it checks that an
`OPENBLAS_CORETYPE` value reaches the loaded OpenBLAS corename symbol instead of treating
the environment variable itself as proof. It does not by itself prove the numerical
process used that kernel.

## Runs on record

`tests/fixtures/repro/fresh_clone*.json` are reports this script wrote, one per
interpreter. Each names the commit it cloned, the machine, the interpreter and numpy the
clone got, the versions of `uv`, `tectonic` and `pdftotext`, and each step's command,
exit status and wall-clock seconds (how long the command ran there, not effort). They
are fixtures under `tests/`, not artifacts: no number in the paper or the README is
sourced from them. `tests/test_fresh_clone_repro.py` holds each report to its own
steps: a verdict of `reproduced` with a failed or unavailable step in it fails the test.

A report is about the commit it names. Commits after it that change what a step reads
are not covered until the script is run again.

## Reruns outside `make repro-fresh`, and what stopped (D137)

One Linux x86-64 machine, 2026-11-30 UTC, on the branch `hillclimb/w2/lacuna-repro-completion`.
What passed, what was fixed and what did not finish:

| Target | Outcome | Record |
|---|---|---|
| `make rig-smoke` | passed, integrity ok, at commit `b9da59d` | `tests/fixtures/repro/rig_smoke.json` (`scripts/repro_record.py rig-smoke`) |
| `make repro-headline` | passed as `envelope`, not exact: H1-H4, `fin_mid` and the estimators with no W1:W2 term match; cells at `fin_mid_rho100` differ inside D121's envelope | none committed: the run's report was not kept |
| `make repro-fresh` at `265db20` | `paper` failed: the committed `paper/lacuna-v1.build.json` named an epoch earlier than the merge `b9da59d`, the last commit touching the paper's sources. Fixed in `d2bf463` by recording the build | none committed |
| `make repro-fresh` at `d2bf463` | install, lint, test, privacy-gate, card, tables, figures, paper, paper-check and dist-check passed; `repro-headline` and `dataset` had not finished when the work was stopped | none committed: no report is written until the run ends |
| `make dataset` | the build stopped at three unplaced wave-1 artifacts; fixed in `265db20`. After the fix the build and the release check pass; the publish dry-run's own run of the dataset tests hit its 1800 s limit (`scripts/publish_dataset.py`) with three other jobs on the machine. Not passed | none |
| `make sim` | a rerun at 500 reps, seed 2026 had not finished after about an hour on one core and was not compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | none |

Friction that is the machine's, not the repository's:

- Docker Hub answered 429 to the machine's address. `rig/` pins its images by digest and
  is not edited; the two Docker Hub images were pulled by those digests through the
  `mirror.gcr.io` registry mirror (`registry-mirrors` in the daemon's configuration, then
  `docker pull <image>@sha256:...` before the build). A pull by digest is
  content-addressed, so the images are the pinned ones; the record's image ids are
  checked against `rig/compose.yaml` by `tests/test_repro_record.py`.
- `make paper` uses the explicit epoch pinned in `paper/SOURCE_DATE_EPOCH`, not the
  timestamp of whichever commit last touched the paper sources. The pinned epoch is a
  reproducibility input only; it is not a claim about when the text was written. The
  build manifest records the same epoch, and changing either it or the paper sources
  requires a rebuilt manifest in the same change.

## What a clone cannot regenerate

- The live episodes (`artifacts/episodes/`) and the study-5 rig runs came from models
  and containers; they are recorded, and the replays and analyses read the records.
- The raw rig runs (`artifacts/rig/runs/`) are not in the repository; their summaries
  are.
- The simulator sweep (`make sim`) and the analysis scripts other than the ones above
  are not rerun by `make repro-fresh`. Each writes the artifact its docstring names.
