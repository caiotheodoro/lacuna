# paper/archive: drafts that are no longer built

The paper is `paper/lacuna-v1.tex`. `make paper` builds that file and nothing here.

| File | What it is |
|---|---|
| `lacuna.tex` | The long report, with the full tables of the studies on recorded episodes. |
| `lacuna-workshop.tex` | The earlier short paper, written before study 5 (`docs/DECISIONS.md`, the entry that introduces `paper/lacuna-v1.tex`). |

Both were moved here with `git mv` and their text is unchanged, so `git log --follow`
gives their history. Statements inside them that name `paper/lacuna.tex` are of the time
they were written.

## What was not moved, and why

The drafts `\input{tables/...}` and `\includegraphics{figures/...}` by paths relative to
`paper/`. Those tables and figures stay in `paper/tables/` and `paper/figures/`:
`scripts/paper_tables.py` and `scripts/paper_figures.py` write every one of them on each
`make paper`, so a moved copy would be written again in its old place. The files
`paper/lacuna-v1.tex` reads are among them and were not touched.

## Rebuilding a draft

The inputs resolve only from `paper/`. Copy the draft back for the build and remove the
copy afterwards:

```bash
cp paper/archive/lacuna.tex paper/ && (cd paper && tectonic -X compile lacuna.tex)
```

or check out the tag `paper-v2.1`, the last where both sat in `paper/`. A PDF built here
or copied here is ignored by `paper/archive/.gitignore`.
