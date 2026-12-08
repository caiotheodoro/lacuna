# Brand

The README's mark, hero and coverage figure. `scripts/make_readme_figure.py` writes all six
SVGs in `docs/assets/` and none is edited by hand.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | rings, the words "in no log", figure marks and labels |
| muted | `#666660` | `#9a9a90` | log names, an action a log missed, the figure's bar and captions |
| mass | `#ecebe0` | `#212830` | the hero's two column bands, the only large fills |
| rule | `#d9d8cb` | `#2f3742` | the figure's row lines |
| accent, purple | `#7a3fd6` | `#b592ff` | the actions in no log, and nothing else |

No ground in any file. The purples measure 5.98:1 on `#ffffff` and 7.68:1 on `#0d1117`.
A light and a dark file share every shape; a dark stroke is a tenth thinner. No gradients.

## The mark

The primitive is a thin ring: something a log saw. Three rings of mid radius 19.2 and
width 2.8 sit on three corners of a square of side 22.8, inside a 64 unit box, so each
overlaps the other two as three logs of one system do. The fourth corner has no ring.
A purple dot sits there, outside all three: the action no log recorded. No letters.

## The hero and the figure

The hero is the same ring on a grid: one row per log, one column per action, one pitch.
A ring is an action that log recorded and a small muted dot is one it missed. Where all
three miss, a band runs down the column to a last row, "in no log", and the purple dot
sits there. The pattern is set by hand and measures nothing. The four words are Satoshi
Medium, lowercase, on one left edge, stored as outlines; the font is not here.

The figure is a plain chart in a system font stack with no purple. Each number on it is
read from `MEASUREMENT_CARD.json` and the bar from `docs/PRE-REGISTRATION.md`.

## Regenerate

`python scripts/make_readme_figure.py`, standard library only; `--check` exits 1 when a
committed SVG is stale. Run it after `make card` changes the card and commit the SVGs.
