"""Exact count validation shared by the public API and bootstrap helper.

The important property is that a Python integer is inspected as an integer before any
floating-point conversion can round it across the int64 boundary. Floating inputs are
accepted only when they already represent finite, non-negative, whole values strictly
below 2**63; no conversion is used to decide either fact.
"""

from __future__ import annotations

import numbers

import numpy as np

INT64_EXCLUSIVE_FLOAT_BOUND = 2**63
INT64_MAX = np.iinfo(np.int64).max


def strict_int64_array(values: object) -> np.ndarray:
    """Return `values` as int64 after element-wise exact validation.

    bools, strings, complex values, decimal-like objects and objects merely implementing
    `__float__` are not counts in this contract. Python and numpy integers are checked
    without rounding. Floating values are checked in their own representation: a finite
    whole float below 2**63 converts exactly; 2**63 itself is rejected rather than being
    rounded into the negative int64 end by an invalid cast.
    """
    arr = np.asarray(values, dtype=object)
    out = np.empty(arr.shape, dtype=np.int64)
    for index, value in np.ndenumerate(arr):
        if isinstance(value, (bool, np.bool_)):
            raise ValueError("counts must be real numbers")
        if isinstance(value, numbers.Integral):
            exact = int(value)
        elif isinstance(value, (float, np.floating)):
            if not np.isfinite(value):
                raise ValueError("counts must be finite and non-negative")
            if value < 0:
                raise ValueError("counts must be finite and non-negative")
            if not value.is_integer():
                raise ValueError("counts must be whole numbers")
            if value >= INT64_EXCLUSIVE_FLOAT_BOUND:
                raise ValueError("counts must fit in int64")
            exact = int(value)
        else:
            raise ValueError("counts must be real numbers")
        if exact < 0:
            raise ValueError("counts must be finite and non-negative")
        if exact > INT64_MAX:
            raise ValueError("counts must fit in int64")
        out[index] = exact
    return out
