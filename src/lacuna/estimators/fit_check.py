"""A check of the one thing `ll_sa_hom` assumes that its own table can contradict.

`ll_sa_hom` (`estimators/sa_hom.py`) takes the state to miss actions independently of
the two logs. On the three-witness table (bit 0 and bit 1 the logs, bit 2 the state)
that says: among actions a log recorded, the share the state also shows is the same
whichever logs recorded them, only the first, only the second, or both. The table holds
those three shares, so the assumption has a consequence that can be looked at:

    G2 = 2 * sum over the six cells of observed * ln(observed / fitted),

where `fitted` is (row total) x (column total) / (total) in the 3 x 2 table of
{first log only, second log only, both} by {state shows it, state does not}. The cell
"state only" is fitted exactly by the model and adds nothing. Under the assumption, and
if actions were independent draws, G2 is about chi-square with 2 degrees of freedom;
`THRESHOLD` is its 0.95 point.

What it is not. It cannot see the dependence that matters most: whether the state shows
the actions *no* log recorded at the same rate as the ones a log did. That cell is not
in the table. So a quiet check is not evidence that the estimate is right, and a firing
one says the three groups a log did record differ, which is a reason to doubt that the
fourth resembles them and nothing more. Its record on fresh runs, both ways, is
`docs/STUDY7S.md`; on study 6S, after the fact, it fired on 54% of the runs built to
break the assumption and did not tell the missed ones from the covered ones (D150).

Added after study 6S and designed while looking at its runs: every use on those runs is
post hoc.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

NAME = "sa_hom_fit"
DF = 2
# The 0.95 point of chi-square with 2 degrees of freedom is -2 ln(0.05).
THRESHOLD = -2.0 * math.log(0.05)


@dataclass(frozen=True)
class FitCheck:
    """`fires` is None when the check has nothing to compare (see `reason`)."""

    g2: float | None
    df: int
    threshold: float
    p_value: float | None
    fires: bool | None
    shown_share: dict[str, float | None]
    reason: str | None = None

    def as_dict(self) -> dict:
        return {
            "name": NAME,
            "g2": None if self.g2 is None else round(self.g2, 6),
            "df": self.df,
            "threshold": round(self.threshold, 6),
            "p_value": None if self.p_value is None else round(self.p_value, 6),
            "fires": self.fires,
            "shown_share": {
                k: None if v is None else round(v, 6) for k, v in self.shown_share.items()
            },
            "reason": self.reason,
        }


def sa_hom_fit(pooled: Sequence[float], threshold: float = THRESHOLD) -> FitCheck:
    """The check, on one pooled table of eight cells (cell 0 is ignored).

    A row of the 3 x 2 table with no action is dropped and takes a degree of freedom
    with it; with fewer than two rows left, or a column with no action, there is
    nothing to compare and `fires` is None.
    """
    t = [float(x) for x in pooled]
    if len(t) != 8:
        raise ValueError(f"three witnesses make 8 cells, not {len(t)}")
    if any(x < 0 for x in t):
        raise ValueError("a count below zero")
    names = ("first_log_only", "second_log_only", "both_logs")
    rows = [(t[1], t[5]), (t[2], t[6]), (t[3], t[7])]  # (state does not show, state shows)
    share = {
        name: (shown / (hidden + shown) if hidden + shown else None)
        for name, (hidden, shown) in zip(names, rows, strict=True)
    }
    kept = [r for r in rows if sum(r) > 0]
    cols = [sum(r[j] for r in kept) for j in (0, 1)]
    total = sum(cols)
    if len(kept) < 2 or min(cols) == 0:
        why = "fewer than two of the three groups hold an action" if len(kept) < 2 else (
            "the state shows every action a log recorded, or none"
        )  # fmt: skip
        return FitCheck(None, 0, threshold, None, None, share, why)
    g2 = 0.0
    for r in kept:
        for j in (0, 1):
            if r[j] > 0:
                g2 += r[j] * math.log(r[j] * total / (sum(r) * cols[j]))
    g2 = max(0.0, 2.0 * g2)
    df = len(kept) - 1
    # chi-square survival: exp(-x/2) at 2 df, erfc(sqrt(x/2)) at 1.
    p = math.exp(-g2 / 2.0) if df == 2 else math.erfc(math.sqrt(g2 / 2.0))
    cut = threshold if df == 2 else 3.841458820694124
    return FitCheck(g2, df, cut, p, g2 > cut, share, None)
