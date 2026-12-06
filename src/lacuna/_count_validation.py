"""Exact numeric validation shared by the public API and bootstrap helper.

The important property is that a Python integer is inspected as an integer before any
floating-point conversion can round it across the int64 boundary. Floating inputs are
inspected as exact numerator/denominator pairs in their own representation: finite,
non-negative, whole values below 2**63 are counts; no mixed numpy/Python comparison is
used to decide either fact, because such a comparison can itself overflow or warn.
"""

from __future__ import annotations

import numbers

import numpy as np

INT64_MAX = np.iinfo(np.int64).max


def exact_real_ratio(value: object) -> tuple[int, int] | None:
    """Return an exact numerator/denominator pair for a finite supported real.

    `None` means an infinity. NaN is the caller's concern because it is rejected with a
    different validation error. Python and numpy integers are exact. Python and numpy
    floating types expose `as_integer_ratio`, as do rational numbers such as Fraction;
    those ratios are exact even when a later float64 normalization rounds or underflows
    the value. Real-valued objects without an exact integer-ratio representation are not
    part of the validated numeric contract.
    """
    if isinstance(value, numbers.Integral):
        return int(value), 1
    if isinstance(value, (float, np.floating)):
        if np.isinf(value):
            return None
        numerator, denominator = value.as_integer_ratio()
        return int(numerator), int(denominator)
    if isinstance(value, numbers.Rational):
        numerator = int(value.numerator)
        denominator = int(value.denominator)
        if denominator == 0:
            raise ValueError("value has no exact numeric representation")
        if denominator < 0:
            numerator, denominator = -numerator, -denominator
        return numerator, denominator
    as_ratio = getattr(value, "as_integer_ratio", None)
    if callable(as_ratio):
        try:
            numerator, denominator = as_ratio()
        except (TypeError, ValueError, OverflowError):
            pass
        else:
            if isinstance(numerator, numbers.Integral) and isinstance(
                denominator, numbers.Integral
            ):
                denominator = int(denominator)
                if denominator > 0:
                    return int(numerator), denominator
    raise ValueError("value has no exact numeric representation")


def strict_int64_array(values: object) -> np.ndarray:
    """Return `values` as int64 after element-wise exact validation.

    bools, strings, complex values, decimal-like objects and objects merely implementing
    `__float__` are not counts in this contract. Python and numpy integers are checked
    without rounding. Floating values are checked in their own exact representation: a
    finite whole value below 2**63 converts exactly; 2**63 itself is rejected rather than
    being rounded into the negative int64 end by an invalid cast. numpy scalar object
    elements follow the same path, so validation is warning-clean as well as exact.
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
            ratio = exact_real_ratio(value)
            if ratio is None:  # impossible after the finiteness check, including under -O
                raise ValueError("counts must be finite and non-negative")
            numerator, denominator = ratio
            if numerator < 0:
                raise ValueError("counts must be finite and non-negative")
            if numerator % denominator:
                raise ValueError("counts must be whole numbers")
            exact = numerator // denominator
        else:
            raise ValueError("counts must be real numbers")
        if exact < 0:
            raise ValueError("counts must be finite and non-negative")
        if exact > INT64_MAX:
            raise ValueError("counts must fit in int64")
        out[index] = exact
    return out
