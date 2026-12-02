"""How a showcase renderer reads its options (``docs/RENDERERS.md`` §11).

Every option has two sources: a constructor keyword, and the genome's
``renderer_params`` block for the renderer, which the build driver hands over
as ``glyph.style.renderer_params``.  The four showcase renderers read them the
same way:

* **The constructor wins.**  A keyword given to the constructor is used; a
  keyword left out (``None``) falls back to the genome's block, then to the
  renderer's default.
* **An unknown key is refused**, in either source, with a ``ValueError``
  naming the key and the options the renderer has: a misspelt option would
  otherwise be ignored without a word.
* **A number is a number**: a bool, a string or anything else where a number
  is expected is a ``ValueError``, and so is an infinite or NaN value.  Range
  checks are each renderer's own and are ``ValueError`` too.

The genome schema checks only that ``renderer_params`` maps a renderer's name
to a mapping; it cannot know a renderer's options, so the renderer is the one
place that checks the keys.
"""

from __future__ import annotations

import math
import numbers
from typing import Mapping, Sequence

__all__ = ["check_keys", "number", "read"]


def check_keys(renderer: str, keys, valid: Sequence[str]) -> None:
    """Refuse any key in ``keys`` that is not one of ``valid``."""
    unknown = sorted(str(key) for key in keys if key not in valid)
    if unknown:
        raise ValueError(
            f"{renderer}: unknown option {unknown[0]!r}; the options are "
            f"{', '.join(valid)}")


def read(renderer: str, given: Mapping[str, object | None],
         params: Mapping[str, object]) -> dict[str, object]:
    """Each option's raw value: the constructor's (``given``, ``None`` for
    not given) where set, else the genome's ``params``; options set in
    neither are left out.  ``given``'s keys are the valid options."""
    valid = tuple(given)
    check_keys(renderer, params, valid)
    out: dict[str, object] = {}
    for key in valid:
        value = given[key]
        if value is None:
            value = params.get(key)
        if value is not None:
            out[key] = value
    return out


def number(renderer: str, key: str, value: object, *,
           minimum: float | None = None, maximum: float | None = None,
           above: float | None = None, below: float | None = None,
           whole: bool = False) -> float:
    """``value`` as a finite float, refused unless it is a real number in
    range: ``minimum``/``maximum`` inclusive, ``above``/``below`` exclusive,
    and a whole number where ``whole``."""
    def refuse(why: str) -> ValueError:
        return ValueError(f"{renderer}: {key} must be {why}, not {value!r}")

    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise refuse("a whole number" if whole else "a number")
    try:
        out = float(value)
    except OverflowError:
        raise refuse("a finite number") from None
    if not math.isfinite(out):
        raise refuse("a finite number")
    if whole and out != math.floor(out):
        raise refuse("a whole number")
    if minimum is not None and out < minimum:
        raise refuse(f"at least {minimum:g}")
    if maximum is not None and out > maximum:
        raise refuse(f"at most {maximum:g}")
    if above is not None and not out > above:
        raise refuse(f"greater than {above:g}")
    if below is not None and not out < below:
        raise refuse(f"less than {below:g}")
    return out
