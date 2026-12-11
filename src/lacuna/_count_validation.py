"""Exact numeric validation shared by the public API and bootstrap helper.

The important property is that a Python integer is inspected as an integer before any
floating-point conversion can round it across the int64 boundary. Floating inputs are
inspected as exact numerator/denominator pairs in their own representation: finite,
non-negative, whole values below 2**63 are counts; no mixed numpy/Python comparison is
used to decide either fact, because such a comparison can itself overflow or warn.

Scalar subclasses are canonicalized through base-type slots before validation. Python
and numpy scalar subclasses can override coercion, comparison, ratio and arithmetic
methods; none of those user-controlled methods is part of the validated value. The
stored base scalar is.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any, cast

import numpy as np

INT64_MAX = np.iinfo(np.int64).max

_FRACTION_NUMERATOR = Fraction.__dict__["_numerator"]
_FRACTION_DENOMINATOR = Fraction.__dict__["_denominator"]


def is_concrete_instance(value: object, types: type | tuple[type, ...]) -> bool:
    """Concrete-type test that does not honor an object's spoofed `__class__`."""
    return issubclass(type(value), types)


def canonical_integral_scalar(value: object) -> int:
    """Return the stored integer as a plain Python ``int``, bypassing overrides.

    ``int(subclass_instance)`` and ``numpy.asarray(integer_subclass)`` can invoke a
    user override, so neither is a validation boundary. The base-type slot descriptors
    are: they read the scalar representation stored in the object and return a plain
    Python integer. Objects outside the concrete Python/numpy integer contract are
    rejected rather than being trusted through an ABC registration or ``__int__``.
    """
    if is_concrete_instance(value, (bool, np.bool_)):
        raise ValueError("boolean values are not integer scalars in this contract")
    if is_concrete_instance(value, int):
        return int.__int__(cast(int, value))
    if is_concrete_instance(value, np.integer):
        return np.integer.__int__(cast(np.integer, value))
    raise ValueError("value is not a Python or numpy integer scalar")


def canonical_floating_scalar(value: object) -> Any:
    """Return the base Python/numpy floating scalar, bypassing subclass overrides.

    Python float subclasses can override `__float__` or `as_integer_ratio`; numpy scalar
    subclasses can do the same. The scalar's stored binary value is the input this
    package validates, not a user-controlled coercion result. For Python floats the base
    descriptor reads that stored value exactly. For numpy scalars the base `copy` slot
    descriptor reads the stored representation and returns the concrete base scalar type;
    unlike array construction, no integer conversion or subclass override is involved.
    """
    if is_concrete_instance(value, np.floating):
        return np.floating.copy(cast(np.floating, value))
    if is_concrete_instance(value, float):
        return float.__float__(cast(float, value))
    return value


def _fraction_ratio(value: Fraction) -> tuple[int, int]:
    """Read a Fraction's stored numerator/denominator slots without subclass dispatch."""
    try:
        raw_numerator = _FRACTION_NUMERATOR.__get__(value, type(value))
        raw_denominator = _FRACTION_DENOMINATOR.__get__(value, type(value))
        numerator = canonical_integral_scalar(raw_numerator)
        denominator = canonical_integral_scalar(raw_denominator)
    except (TypeError, ValueError) as e:
        raise ValueError("value has no exact numeric representation") from e
    if denominator == 0:
        raise ValueError("value has no exact numeric representation")
    if denominator < 0:
        numerator, denominator = -numerator, -denominator
    return numerator, denominator


def exact_real_ratio(value: object) -> tuple[int, int] | None:
    """Return an exact numerator/denominator pair for a finite supported real.

    `None` means an infinity. NaN is the caller's concern because it is rejected with a
    different validation error. The exact numeric contract is deliberately narrow:
    Python and numpy integer scalars, Python and numpy floating scalars, and
    `fractions.Fraction` values. Subclasses of those concrete representations are read
    through stored base-type slots, never through overridden coercion, comparison,
    arithmetic or ratio methods. Other rational-looking or integer-looking objects are
    rejected: their methods are user-controlled and cannot be a scalar validation
    boundary. Floating types are inspected before integral types so even a hostile ABC
    registration cannot reclassify a stored float as an integer.
    """
    if is_concrete_instance(value, (float, np.floating)):
        canonical = canonical_floating_scalar(value)
        if np.isinf(canonical):
            return None
        numerator, denominator = canonical.as_integer_ratio()
        return canonical_integral_scalar(numerator), canonical_integral_scalar(denominator)
    if is_concrete_instance(value, (int, np.integer)):
        return canonical_integral_scalar(value), 1
    if is_concrete_instance(value, Fraction):
        return _fraction_ratio(cast(Fraction, value))
    raise ValueError("value has no exact numeric representation")


def strict_int64_array(values: object) -> np.ndarray:
    """Return `values` as int64 after element-wise exact validation.

    bools, strings, complex values, decimal-like objects and objects merely implementing
    `__float__` are not counts in this contract. Python and numpy integers are checked
    without rounding. Floating values are checked in their own exact representation: a
    finite whole value below 2**63 converts exactly; 2**63 itself is rejected rather than
    being rounded into the negative int64 end by an invalid cast. numpy scalar object
    elements follow the same path, so validation is warning-clean as well as exact.
    Integer subclasses are read through their stored base representation: overridden
    `__int__` methods are never invoked and cannot launder either a valid or an
    out-of-domain count.
    """
    arr = np.asarray(values, dtype=object)
    out = np.empty(arr.shape, dtype=np.int64)
    for index, value in np.ndenumerate(arr):
        if is_concrete_instance(value, (bool, np.bool_)):
            raise ValueError("counts must be real numbers")
        if is_concrete_instance(value, (float, np.floating)):
            canonical = canonical_floating_scalar(value)
            if not np.isfinite(canonical):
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
        elif is_concrete_instance(value, (int, np.integer)):
            exact = canonical_integral_scalar(value)
        else:
            raise ValueError("counts must be real numbers")
        if exact < 0:
            raise ValueError("counts must be finite and non-negative")
        if exact > INT64_MAX:
            raise ValueError("counts must fit in int64")
        out[index] = exact
    return out
