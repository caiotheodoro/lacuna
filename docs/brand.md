# Brand

The README's mark, hero and coverage figure. `scripts/make_readme_figure.py` writes all six
SVGs in `docs/assets/` and none is edited by hand.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | rings, row names, figure marks and labels |
| accent, purple | `#7a3fd6` | `#b592ff` | the actions in no log, and nothing else |
| muted | `#666660` | `#9a9a90` | an action one log missed, the figure's axis and captions |

No file carries a ground. On `#ffffff` and `#0d1117` the two purples measure 5.98:1 and
7.68:1. One accent only. No gradients, shadows or filters.

## The mark

The primitive is a thin ring: something a log saw. Three rings of mid radius 19.2 and
width 2.8 sit on three corners of a square of side 22.8, inside a 64 unit box, so each
overlaps the other two as three logs of one system do. The fourth corner has no ring.
A purple dot sits there, outside all three: the action no log recorded, which is the
count the estimator is after. No letters.

## The hero and the figure

The hero is the same ring, one row per log and one column per action. A ring is an
action that log recorded, so a run of records reads as a chain and a miss breaks it. A
small muted dot is an action that log missed, and where all three miss it the dots are
purple. The pattern is set by hand in the script: an illustration that measures nothing.
The four words are Satoshi Medium, lowercase, stored as outlines; the font is not here.

The figure is a plain chart in a system font stack, ink and muted only. Each number on it
is read from `MEASUREMENT_CARD.json` and the bar from `docs/PRE-REGISTRATION.md`.

## Regenerate

`python scripts/make_readme_figure.py`, standard library only; `--check` exits 1 when a
committed SVG is stale. Run it after `make card` changes the card and commit the SVGs.
