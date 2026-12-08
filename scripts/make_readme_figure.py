#!/usr/bin/env python3
"""Draw the README's mark, hero and coverage figure. Standard library only.

    python scripts/make_readme_figure.py           # rewrite the six SVGs in docs/assets/
    python scripts/make_readme_figure.py --check   # exit 1 if a committed SVG is stale

A light and a dark file of each:

  mark-*.svg          three rings and one dot outside them; no data
  hero-*.svg          an illustration, three logs of one made-up run on a grid; no data
  fig-coverage-*.svg  the coverage each row of the README's Status table leads with

Every number the figure prints is read from MEASUREMENT_CARD.json, which `make card`
builds from the artifacts, and the bar is read from the first hypothesis of the frozen
docs/PRE-REGISTRATION.md. None is typed here, so the figure is as stale as the card and
no staler. A mark is drawn hollow when it does not reach the bar: a share of replicates
under it, or a share of rig runs whose Wilson lower end is under it.

The pattern of rings in the hero is set by hand below. It shows what a capture history
is and measures nothing.

A light and a dark file share every shape and differ in tone, and in the dark file a
stroke is a tenth thinner, since a light line on a dark ground reads heavier.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
CARD = ROOT / "MEASUREMENT_CARD.json"
REGISTRATION = ROOT / "docs" / "PRE-REGISTRATION.md"

# One accent, purple, with a value per ground; docs/brand.md has the roles. `mass` is for a
# large filled area and `rule` for a hairline, so that nothing wide is drawn in `ink`. The
# files carry no ground of their own: `ground` only fills the hollow marks of the figure.
PALETTE = {
    "light": {
        "ink": "#111111",
        "muted": "#666660",
        "mass": "#ecebe0",
        "rule": "#d9d8cb",
        "accent": "#7a3fd6",
        "ground": "#ffffff",
    },
    "dark": {
        "ink": "#fffff5",
        "muted": "#9a9a90",
        "mass": "#212830",
        "rule": "#2f3742",
        "accent": "#b592ff",
        "ground": "#0d1117",
    },
}
# What a stroke's width is multiplied by in each file.
STROKE = {"light": 1.0, "dark": 0.9}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

# The hero's words as outlines of Satoshi Medium at 100 units (lowercase, tracking
# -0.04em), so that no font is needed to draw them and none is in this repository:
# `word: (advance width, path data)`.
WORDS = {
    "trace": (
        211.6,
        "M1.6 52.1H30.2V60H1.6ZM20.6 101H11.2V36.8H20.6ZM62.6 51.7V60.4H58.4"
        "Q51.7 60.4 47.9 64.2Q44 68 44 75.1V101H34.6V52.2H43.4L44.2 62H43.3"
        "Q44.3 57.2 48.1 54.2Q51.9 51.1 57.6 51.1Q58.9 51.1 60 51.3Q61.2 51.4 62.6 51.7Z"
        "M79.7 102.2Q71.9 102.2 67.5 98.2Q63 94 63 87.4Q63 80.7 67.8 76.6Q72.6 72.6 81.2 71.9"
        "L96.7 70.7V69.3Q96.7 65.2 95.1 62.8Q93.6 60.3 91 59.3Q88.4 58.2 85.1 58.2"
        "Q79.2 58.2 75.9 60.7Q72.7 63.1 72.7 67.6H64.5Q64.5 62.5 67.1 58.7"
        "Q69.7 54.9 74.5 52.8Q79.2 50.7 85.5 50.7Q91.6 50.7 96.2 52.9Q100.7 55 103.3 59.4"
        "Q105.8 63.7 105.8 70.3V101H97.8L96.8 93.1Q94.9 97.3 90.2 99.8Q85.6 102.2 79.7 102.2Z"
        "M82.4 94.9Q89.1 94.9 92.9 90.8Q96.7 86.8 96.7 80V77.3L84.2 78.3Q78 78.8 75.2 81.2"
        "Q72.5 83.5 72.5 87.1Q72.5 91 75.2 93Q77.8 94.9 82.4 94.9ZM111.6 76.6"
        "Q111.6 68.9 114.7 63.1Q117.7 57.3 123.1 54Q128.5 50.7 135.6 50.7"
        "Q144.8 50.7 150.9 55.6Q157 60.5 158.2 68.6H148.8Q147.6 63.9 144.1 61.5"
        "Q140.6 59.1 135.9 59.1Q131.5 59.1 128.1 61.2Q124.7 63.4 122.8 67.3"
        "Q120.9 71.2 120.9 76.5Q120.9 81.8 122.7 85.7Q124.5 89.5 127.8 91.7"
        "Q131.1 93.8 135.5 93.8Q140.5 93.8 144.1 91.3Q147.7 88.8 148.9 84.5H158.3"
        "Q157.4 89.8 154.2 93.8Q151.1 97.7 146.2 100Q141.4 102.2 135.5 102.2"
        "Q128.3 102.2 122.9 99Q117.6 95.8 114.6 90.1Q111.6 84.3 111.6 76.6ZM185.3 102.2"
        "Q178.2 102.2 172.7 99Q167.2 95.7 164.1 89.9Q161 84.2 161 76.6Q161 68.9 164 63.1"
        "Q167.1 57.3 172.4 54Q177.8 50.7 184.9 50.7Q191.9 50.7 197 53.7Q202.2 56.7 205.1 62.1"
        "Q207.9 67.5 207.9 74.8V78.3L166 78.4L166.2 72.1H198.5Q198.5 66 194.8 62.3"
        "Q191.1 58.6 184.9 58.6Q180.2 58.6 176.9 60.7Q173.5 62.7 171.8 66.7Q170 70.6 170 76.1"
        "Q170 85 174 89.7Q178 94.4 185.5 94.4Q191 94.4 194.5 92.2Q198 90 199.2 85.8H208"
        "Q206.2 93.6 200.3 97.9Q194.4 102.2 185.3 102.2Z",
    ),
    "gateway": (
        348.8,
        "M3.7 75.3Q3.7 68.4 6.5 62.9Q9.3 57.3 14.5 54Q19.7 50.7 26.8 50.7Q33.4 50.7 38.1 53.8"
        "Q42.8 57 44.8 62.6L43.6 63.9L44.6 52.1H53V99Q53 106.7 50 112.4Q47 118 41.5 121.1"
        "Q36 124.2 28.5 124.2Q18.5 124.2 12.1 118.9Q5.7 113.6 4.3 104.3H13.7"
        "Q14.6 109.7 18.5 112.7Q22.4 115.7 28.5 115.7Q35.4 115.7 39.6 111.5"
        "Q43.7 107.4 43.7 100.4V86.6L44.9 87.9Q43 93.4 38 96.5Q33 99.7 26.4 99.7"
        "Q19.4 99.7 14.3 96.5Q9.2 93.2 6.5 87.7Q3.7 82.2 3.7 75.3ZM13.1 75.2"
        "Q13.1 79.7 14.9 83.4Q16.8 87.1 20.1 89.3Q23.5 91.5 28.1 91.5Q32.8 91.5 36.2 89.4"
        "Q39.6 87.3 41.5 83.6Q43.3 79.9 43.3 75.1Q43.3 70.3 41.5 66.7Q39.7 63.1 36.3 61"
        "Q33 59 28.1 59Q23.4 59 20.1 61.1Q16.7 63.3 14.9 66.9Q13.1 70.6 13.1 75.2ZM76.9 102.2"
        "Q69.1 102.2 64.7 98.2Q60.2 94 60.2 87.4Q60.2 80.7 65 76.6Q69.8 72.6 78.5 71.9"
        "L93.8 70.7V69.3Q93.8 65.2 92.3 62.8Q90.8 60.3 88.2 59.3Q85.6 58.2 82.3 58.2"
        "Q76.4 58.2 73.1 60.7Q69.9 63.1 69.9 67.6H61.7Q61.7 62.5 64.3 58.7"
        "Q66.9 54.9 71.7 52.8Q76.4 50.7 82.7 50.7Q88.8 50.7 93.3 52.9Q97.9 55 100.5 59.4"
        "Q103 63.7 103 70.3V101H95L94 93.1Q92.1 97.3 87.5 99.8Q82.8 102.2 76.9 102.2Z"
        "M79.6 94.9Q86.3 94.9 90.1 90.8Q93.9 86.8 93.9 80V77.3L81.4 78.3Q75.2 78.8 72.4 81.2"
        "Q69.7 83.5 69.7 87.1Q69.7 91 72.4 93Q75 94.9 79.6 94.9ZM106 52.1H134.6V60H106Z"
        "M125 101H115.6V36.8H125ZM159.6 102.2Q152.5 102.2 147 99Q141.5 95.7 138.4 89.9"
        "Q135.3 84.2 135.3 76.6Q135.3 68.9 138.3 63.1Q141.4 57.3 146.7 54"
        "Q152.1 50.7 159.2 50.7Q166.2 50.7 171.3 53.7Q176.5 56.7 179.4 62.1"
        "Q182.2 67.5 182.2 74.8V78.3L140.3 78.4L140.5 72.1H172.8Q172.8 66 169.1 62.3"
        "Q165.4 58.6 159.2 58.6Q154.5 58.6 151.2 60.7Q147.8 62.7 146.1 66.7"
        "Q144.3 70.6 144.3 76.1Q144.3 85 148.3 89.7Q152.3 94.4 159.8 94.4"
        "Q165.3 94.4 168.8 92.2Q172.3 90 173.5 85.8H182.3Q180.5 93.6 174.6 97.9"
        "Q168.7 102.2 159.6 102.2ZM197.5 101 181.5 52.1H191.2L199.3 77.5Q200.2 80.2 200.9 83"
        "Q201.6 85.9 202.3 89.1Q202.7 86.9 203.3 84.9Q203.8 82.8 204.4 81Q205 79.1 205.4 77.5"
        "L213.7 52.1H223.3L231.4 77.5Q231.8 78.4 232.2 79.9Q232.5 81.3 233 82.9"
        "Q233.5 84.5 233.9 86.1Q234.2 87.8 234.6 89.1Q235 87.1 235.5 85.2"
        "Q235.9 83.4 236.5 81.5Q237 79.7 237.7 77.5L245.9 52.1H255.7L239 101H230.1L221.6 74.8"
        "Q220.4 71.1 219.6 68.3Q218.9 65.4 218.5 63.4Q218.1 65.2 217.4 67.9"
        "Q216.6 70.5 215.2 74.9L206.8 101ZM271.9 102.2Q264.1 102.2 259.6 98.2"
        "Q255.2 94 255.2 87.4Q255.2 80.7 260 76.6Q264.8 72.6 273.4 71.9L288.9 70.7V69.3"
        "Q288.9 65.2 287.3 62.8Q285.8 60.3 283.2 59.3Q280.6 58.2 277.3 58.2"
        "Q271.4 58.2 268.1 60.7Q264.9 63.1 264.9 67.6H256.7Q256.7 62.5 259.3 58.7"
        "Q261.9 54.9 266.6 52.8Q271.4 50.7 277.7 50.7Q283.8 50.7 288.4 52.9"
        "Q292.9 55 295.5 59.4Q298 63.7 298 70.3V101H290L289 93.1Q287.1 97.3 282.4 99.8"
        "Q277.8 102.2 271.9 102.2ZM274.6 94.9Q281.3 94.9 285.1 90.8Q288.9 86.8 288.9 80V77.3"
        "L276.4 78.3Q270.2 78.8 267.4 81.2Q264.7 83.5 264.7 87.1Q264.7 91 267.4 93"
        "Q270 94.9 274.6 94.9ZM309.7 52.1 326.9 99.7 321.1 107.7 299.8 52.1ZM301.1 122.9"
        "V115.2H307.4Q309.7 115.2 311.6 114.7Q313.5 114.3 315.1 112.8Q316.7 111.4 317.8 108.3"
        "L338.4 52.1H348.1L324.9 112Q322.5 118.3 318.7 121.1Q314.9 123.9 309.3 123.9"
        "Q307 123.9 305 123.6Q303 123.4 301.1 122.9Z",
    ),
    "env": (
        153.6,
        "M27.9 102.2Q20.8 102.2 15.3 99Q9.8 95.7 6.7 89.9Q3.6 84.2 3.6 76.6Q3.6 68.9 6.6 63.1"
        "Q9.7 57.3 15 54Q20.4 50.7 27.5 50.7Q34.5 50.7 39.6 53.7Q44.8 56.7 47.7 62.1"
        "Q50.5 67.5 50.5 74.8V78.3L8.6 78.4L8.8 72.1H41.1Q41.1 66 37.4 62.3"
        "Q33.7 58.6 27.5 58.6Q22.8 58.6 19.5 60.7Q16.1 62.7 14.3 66.7Q12.6 70.6 12.6 76.1"
        "Q12.6 85 16.6 89.7Q20.6 94.4 28.1 94.4Q33.6 94.4 37.1 92.2Q40.6 90 41.8 85.8H50.6"
        "Q48.8 93.6 42.9 97.9Q37 102.2 27.9 102.2ZM66.4 101H57V52.1H65.5L66.5 59.6"
        "Q68.8 55.4 73.2 53.1Q77.5 50.7 82.7 50.7Q92.3 50.7 96.9 56.2Q101.5 61.7 101.5 71V101"
        "H92.1V73.2Q92.1 65.8 88.9 62.5Q85.7 59.3 80.3 59.3Q73.7 59.3 70 63.6"
        "Q66.4 67.9 66.4 75.1ZM123.2 101 103.5 52.1H113.5L124.2 79.4Q125.5 82.8 126.5 85.8"
        "Q127.5 88.9 128.1 91.1Q128.8 88.6 129.8 85.6Q130.9 82.6 132.2 79.4L143.1 52.1H152.9"
        "L132.5 101Z",
    ),
    "in no log": (
        360.0,
        "M6.8 101V52.1H16.2V101ZM11.4 40.5Q8.9 40.5 7 38.6Q5.2 36.8 5.2 34.3Q5.2 31.7 7 29.9"
        "Q8.9 28.1 11.4 28.1Q14 28.1 15.8 29.9Q17.6 31.7 17.6 34.3Q17.6 36.8 15.8 38.6"
        "Q14 40.5 11.4 40.5ZM35.2 101H25.8V52.1H34.3L35.3 59.6Q37.6 55.4 42 53.1"
        "Q46.3 50.7 51.5 50.7Q61.1 50.7 65.7 56.2Q70.3 61.7 70.3 71V101H60.9V73.2"
        "Q60.9 65.8 57.7 62.5Q54.5 59.3 49.1 59.3Q42.5 59.3 38.8 63.6Q35.2 67.9 35.2 75.1Z"
        "M112 101H102.6V52.1H111.1L112.1 59.6Q114.4 55.4 118.8 53.1Q123.1 50.7 128.3 50.7"
        "Q137.9 50.7 142.5 56.2Q147.1 61.7 147.1 71V101H137.7V73.2Q137.7 65.8 134.5 62.5"
        "Q131.3 59.3 125.9 59.3Q119.3 59.3 115.6 63.6Q112 67.9 112 75.1ZM152.9 76.5"
        "Q152.9 69 156.2 63.2Q159.5 57.4 165.3 54.1Q171.1 50.8 178.4 50.8"
        "Q185.8 50.8 191.5 54.1Q197.2 57.4 200.5 63.2Q203.8 69 203.8 76.5Q203.8 84 200.5 89.8"
        "Q197.2 95.6 191.5 98.9Q185.8 102.2 178.4 102.2Q171.1 102.2 165.3 98.9"
        "Q159.5 95.6 156.2 89.8Q152.9 84 152.9 76.5ZM162.4 76.5Q162.4 81.6 164.4 85.5"
        "Q166.5 89.4 170.1 91.6Q173.7 93.8 178.4 93.8Q183.1 93.8 186.7 91.6"
        "Q190.3 89.4 192.3 85.5Q194.3 81.6 194.3 76.5Q194.3 71.3 192.3 67.5"
        "Q190.3 63.6 186.7 61.4Q183.1 59.2 178.4 59.2Q173.7 59.2 170.1 61.4"
        "Q166.5 63.6 164.4 67.5Q162.4 71.3 162.4 76.5ZM243.1 101H233.7V27.4H243.1ZM249.7 76.5"
        "Q249.7 69 253 63.2Q256.3 57.4 262.1 54.1Q267.9 50.8 275.2 50.8Q282.6 50.8 288.3 54.1"
        "Q294 57.4 297.3 63.2Q300.6 69 300.6 76.5Q300.6 84 297.3 89.8Q294 95.6 288.3 98.9"
        "Q282.6 102.2 275.2 102.2Q267.9 102.2 262.1 98.9Q256.3 95.6 253 89.8"
        "Q249.7 84 249.7 76.5ZM259.2 76.5Q259.2 81.6 261.2 85.5Q263.3 89.4 266.9 91.6"
        "Q270.5 93.8 275.2 93.8Q279.9 93.8 283.5 91.6Q287.1 89.4 289.1 85.5"
        "Q291.1 81.6 291.1 76.5Q291.1 71.3 289.1 67.5Q287.1 63.6 283.5 61.4"
        "Q279.9 59.2 275.2 59.2Q270.5 59.2 266.9 61.4Q263.3 63.6 261.2 67.5"
        "Q259.2 71.3 259.2 76.5ZM303.9 75.3Q303.9 68.4 306.7 62.9Q309.5 57.3 314.7 54"
        "Q319.9 50.7 327 50.7Q333.6 50.7 338.3 53.8Q343 57 345 62.6L343.8 63.9L344.8 52.1"
        "H353.2V99Q353.2 106.7 350.2 112.4Q347.2 118 341.7 121.1Q336.2 124.2 328.7 124.2"
        "Q318.7 124.2 312.3 118.9Q305.9 113.6 304.5 104.3H313.9Q314.8 109.7 318.7 112.7"
        "Q322.6 115.7 328.7 115.7Q335.6 115.7 339.8 111.5Q343.9 107.4 343.9 100.4V86.6"
        "L345.1 87.9Q343.2 93.4 338.2 96.5Q333.2 99.7 326.6 99.7Q319.6 99.7 314.5 96.5"
        "Q309.4 93.2 306.7 87.7Q303.9 82.2 303.9 75.3ZM313.3 75.2Q313.3 79.7 315.1 83.4"
        "Q317 87.1 320.3 89.3Q323.7 91.5 328.2 91.5Q333 91.5 336.4 89.4Q339.9 87.3 341.7 83.6"
        "Q343.5 79.9 343.5 75.1Q343.5 70.3 341.7 66.7Q339.9 63.1 336.5 61Q333.1 59 328.3 59"
        "Q323.6 59 320.3 61.1Q316.9 63.3 315.1 66.9Q313.3 70.6 313.3 75.2Z",
    ),
}

# The hero: one string per log, one character per action in the order the agent took
# them. "o" is an action that log recorded. Made up, to show the idea.
HERO_LOGS = (
    ("trace", "oo.oo.oo.ooo"),
    ("gateway", "o..ooo.o.o.o"),
    ("env", ".o.o.ooo..oo"),
)

# The figure: (label, how to read it, path into the card). A "share" is a coverage the
# card holds as one number. A "runs" cell holds `covered`, `runs` and `wilson95`.
SIMULATED = "loss simulated on complete logs"
RIG = "loss from a real pipeline, one rig"
ROWS = (
    (
        SIMULATED,
        "back-office",
        "share",
        ("precision", "confirm/fin_mid/signature", "ll_bic_coverage"),
    ),
    (SIMULATED, "second environment", "share", ("transfer", "ll_bic_signature_coverage")),
    (SIMULATED, "batch-tool bypass", "share", ("bypass", "ll_bic_coverage")),
    (
        SIMULATED,
        "script lines lost together",
        "share",
        ("study4", "clustered_loss_by_pool", "neutral", "parsed_clustered_loss_coverage"),
    ),
    (
        SIMULATED,
        "a tenth more loss by action",
        "share",
        ("mnar_dose", "op_x1.1", "ll_bic_oracle_coverage"),
    ),
    (
        SIMULATED,
        "a fifth more loss by action",
        "share",
        ("mnar_dose", "op_x1.2", "ll_bic_oracle_coverage"),
    ),
    (SIMULATED, "loss in bursts", "share", ("bursts", "confirm/financial/indep", "w12")),
    (SIMULATED, "loss rate drifts", "share", ("new_loss", "drift/0.4", "oracle", "coverage")),
    (RIG, "runs left", "runs", ("study5", "s1", "ll_sa_hom")),
    (RIG, "all planned runs", "runs", ("study5", "s1", "P1_not_in_test_as_uncovered")),
)


def num(v: float) -> str:
    """A coordinate, short."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def ring(cx: float, cy: float, r: float, w: float) -> str:
    """A ring of mid radius `r` and width `w` as a filled shape: outer edge, then the hole."""
    o, i = r + w / 2, r - w / 2
    return (
        f"M{num(cx - o)} {num(cy)}A{num(o)} {num(o)} 0 1 1 {num(cx + o)} {num(cy)}"
        f"A{num(o)} {num(o)} 0 1 1 {num(cx - o)} {num(cy)}Z"
        f"M{num(cx - i)} {num(cy)}A{num(i)} {num(i)} 0 1 0 {num(cx + i)} {num(cy)}"
        f"A{num(i)} {num(i)} 0 1 0 {num(cx - i)} {num(cy)}Z"
    )


def disc(cx: float, cy: float, r: float) -> str:
    return (
        f"M{num(cx - r)} {num(cy)}A{num(r)} {num(r)} 0 1 1 {num(cx + r)} {num(cy)}"
        f"A{num(r)} {num(r)} 0 1 1 {num(cx - r)} {num(cy)}Z"
    )


def pill(cx: float, top: float, bottom: float, half: float) -> str:
    """An upright bar with round ends, `half` wide either side of `cx`."""
    return (
        f"M{num(cx - half)} {num(top + half)}A{num(half)} {num(half)} 0 0 1 {num(cx + half)} "
        f"{num(top + half)}V{num(bottom - half)}A{num(half)} {num(half)} 0 0 1 {num(cx - half)} "
        f"{num(bottom - half)}Z"
    )


def svg(width: float, height: float, title: str, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {num(width)} {num(height)}" '
        f'role="img">\n<title>{title}</title>\n' + "\n".join(body) + "\n</svg>\n"
    )


# ---------------------------------------------------------------------------
# mark
# ---------------------------------------------------------------------------


def mark(p: dict[str, str]) -> str:
    """Three rings on three corners of a square, and a dot where the fourth would be."""
    r, w, step, side = 19.2, 2.8, 22.8, 64.0
    at = r + w / 2
    rings = "".join(ring(at + x, at + y, r, w) for x, y in ((0, 0), (step, 0), (0, step)))
    return svg(
        side,
        side,
        "lacuna: three logs as three overlapping rings, and one action outside all of them",
        [
            f'<path fill="{p["ink"]}" d="{rings}"/>',
            f'<path fill="{p["accent"]}" d="{disc(48.7, 48.7, 5.2)}"/>',
        ],
    )


# ---------------------------------------------------------------------------
# hero
# ---------------------------------------------------------------------------


def word(text: str, x: float, y: float, size: float, fill: str) -> str:
    """An outlined word from `x`, with the middle of its lowercase letters at height `y`."""
    _, d = WORDS[text]
    k = size / 100
    return (
        f'<path fill="{fill}" transform="translate({num(x)} {num(y - 76.5 * k)}) '
        f'scale({num(k)})" d="{d}"/>'
    )


def hero(p: dict[str, str], stroke: float) -> str:
    """A grid: one row per log, one column per action, and a last row for what no log has."""
    width, margin, edge = 880.0, 24.0, 40.0
    first, pitch_x, pitch_y, gap = 204.0, 56.0, 56.0, 70.0
    r, w, size = 18.0, 4.0 * stroke, 28
    columns = len(HERO_LOGS[0][1])
    in_no_log = [c for c in range(columns) if all(log[c] == "." for _, log in HERO_LOGS)]
    top = margin + 30
    bottom = top + (len(HERO_LOGS) - 1) * pitch_y + gap
    rings, misses, words = [], [], []
    for row, (name, log) in enumerate(HERO_LOGS):
        y = top + row * pitch_y
        words.append(word(name, edge, y, size, p["muted"]))
        for c, seen in enumerate(log):
            x = first + c * pitch_x
            if seen == "o":
                rings.append(ring(x, y, r, w))
            else:
                misses.append(disc(x, y, 4.5))
    words.append(word("in no log", edge, bottom, size, p["ink"]))
    at = [first + c * pitch_x for c in in_no_log]
    bands = "".join(pill(x, top - 30, bottom + 30, 26) for x in at)
    lost = "".join(disc(x, bottom, 10) for x in at)
    return svg(
        width,
        bottom + 30 + margin,
        "Illustration: three logs of one run, a ring where a log recorded an action. "
        "Some actions are in no log.",
        [
            f'<path fill="{p["mass"]}" d="{bands}"/>',
            f'<path fill="{p["muted"]}" d="{"".join(misses)}"/>',
            f'<path fill="{p["ink"]}" d="{"".join(rings)}"/>',
            f'<path fill="{p["accent"]}" d="{lost}"/>',
            *words,
        ],
    )


# ---------------------------------------------------------------------------
# figure
# ---------------------------------------------------------------------------


def dig(card: dict, path: tuple[str, ...]):
    at = card
    for key in path:
        if not isinstance(at, dict) or key not in at:
            raise SystemExit(f"MEASUREMENT_CARD.json has no {'/'.join(path)} (stopped at {key})")
        at = at[key]
    return at


def registered_bar(text: str) -> tuple[float, str]:
    """The coverage H1 registers, as a share and as the text the figure prints."""
    m = re.search(r"\*\*H1 \(recovery\)\.\*\*.{0,90}?at least (\d+)% of\s+replicates", text, re.S)
    if not m:
        raise SystemExit("docs/PRE-REGISTRATION.md: H1's coverage bar was not found")
    return int(m.group(1)) / 100, f"0.{m.group(1)}"


def figure(p: dict[str, str], stroke: float, card: dict, bar: float, bar_text: str) -> str:
    """Coverage by row of the Status table, against the registered bar."""
    width, x0, x1, pitch, size = 780.0, 282.0, 656.0, 29.0, 20
    ink, muted, line = p["ink"], p["muted"], num(2 * stroke)

    def at(share: float) -> float:
        return x0 + share * (x1 - x0)

    def text(x: float, y: float, s: str, fill: str, anchor: str = "start", bold: bool = False):
        weight = ' font-weight="600"' if bold else ""
        return (
            f'<text x="{num(x)}" y="{num(y)}" fill="{fill}" text-anchor="{anchor}"{weight}>'
            f"{s}</text>"
        )

    y = 26.0
    labels, marks, heads, guides = [], [], [], []
    group = None
    for head, label, kind, path in ROWS:
        if head != group:
            y += 0 if group is None else 14
            heads.append(text(0, y, head, muted))
            y += pitch
            group = head
        cell = dig(card, path)
        if kind == "share":
            share, shown, reaches = cell, str(cell), cell >= bar
        else:
            lo, hi = cell["wilson95"]
            share, reaches = cell["covered"] / cell["runs"], lo >= bar
            shown = f"{cell['covered']} of {cell['runs']}"
            marks.append(
                f'<path stroke="{ink}" stroke-width="{line}" fill="none" d="M{num(at(lo))} '
                f"{num(y - 7)}V{num(y + 7)}M{num(at(lo))} {num(y)}H{num(at(hi))}M{num(at(hi))} "
                f'{num(y - 7)}V{num(y + 7)}"/>'
            )
        guides.append(f"M{num(at(0))} {num(y)}H{num(at(1))}")
        if reaches:
            marks.append(f'<circle cx="{num(at(share))}" cy="{num(y)}" r="5.5" fill="{ink}"/>')
        else:
            marks.append(
                f'<circle cx="{num(at(share))}" cy="{num(y)}" r="4.5" fill="{p["ground"]}" '
                f'stroke="{ink}" stroke-width="{line}"/>'
            )
        labels.append(text(0, y + 7, label, ink))
        labels.append(text(width, y + 7, shown, ink, "end", bold=reaches))
        y += pitch
    bottom = y - pitch / 2 + 4
    axis = [
        f'<path stroke="{p["rule"]}" stroke-width="1" fill="none" d="{"".join(guides)}"/>',
        f'<path stroke="{muted}" stroke-width="{line}" d="M{num(at(bar))} 40V{num(bottom)}"/>',
    ]
    ticks = [text(at(v), bottom + 24, f"{v:g}", muted, "middle") for v in (0, 1)]
    ticks.append(text(at(bar), 26, f"bar {bar_text}", muted, "middle"))
    note = text(0, bottom + 56, "coverage; a hollow mark is short of the bar", muted)
    height = bottom + 66
    return svg(
        width,
        height,
        "Coverage by condition against the registered bar; the README's Status table has "
        "the same numbers",
        [
            f'<g font-family="{FONT}" font-size="{size}">',
            *heads,
            *axis,
            *marks,
            *labels,
            *ticks,
            note,
            "</g>",
        ],
    )


# ---------------------------------------------------------------------------


def drawings() -> dict[str, str]:
    card = json.loads(CARD.read_text())
    bar, bar_text = registered_bar(REGISTRATION.read_text())
    out = {}
    for theme, p in PALETTE.items():
        out[f"mark-{theme}.svg"] = mark(p)
        out[f"hero-{theme}.svg"] = hero(p, STROKE[theme])
        out[f"fig-coverage-{theme}.svg"] = figure(p, STROKE[theme], card, bar, bar_text)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT, help="folder to write the SVGs into")
    ap.add_argument(
        "--check", action="store_true", help="write nothing; exit 1 if a file in --out is stale"
    )
    a = ap.parse_args(argv)
    stale = []
    for name, text in drawings().items():
        path = a.out / name
        if a.check:
            if not path.is_file() or path.read_text() != text:
                stale.append(name)
            continue
        a.out.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    if stale:
        print(f"stale, rerun scripts/make_readme_figure.py: {', '.join(stale)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
