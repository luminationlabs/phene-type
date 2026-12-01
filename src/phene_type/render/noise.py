"""Deterministic noise for renderers: irregularity without identity.

A renderer that wants a hand-drawn wobble still has to be pure, deterministic
and blind to which character it is drawing (ARCHITECTURE §7.3).  This module
is how it gets both: :func:`geometry_seed` derives a seed from the glyph's own
resolved centrelines, so two glyphs drawn differently wobble differently and
two glyphs drawn alike wobble alike, and :func:`value_noise` /
:func:`value_noise_2d` turn that seed into smooth noise.

Nothing here reads a name, an id, a codepoint or a role, and nothing uses
``random``, the builtin ``hash()`` (salted per process) or a clock: every bit
comes from :mod:`hashlib`, so the same inputs give the same numbers on every
machine and in every process.

The seed is a function of the skeleton and nothing else, so a genome change
that moves a glyph's skeleton at all -- by more than the quantisation below --
reshuffles that glyph's noise entirely.  There is no "a little more wobble in
the same places": a moved glyph draws a fresh pattern.
"""

from __future__ import annotations

import hashlib
import math
import operator

from phene_type.model.resolved import ResolvedGlyph

__all__ = ["geometry_seed", "value_noise", "value_noise_2d"]

#: Coordinates are quantised to this many cells per font unit before hashing,
#: so a last-ulp difference between platforms cannot flip a seed: an integer or
#: quarter-unit coordinate sits at a cell's centre, an eighth of a unit from
#: either edge.
_CELLS_PER_UNIT = 4

#: blake2b personalisation strings (at most 16 bytes): one per stream, so the
#: seed, the 1-D lattice and the 2-D lattice never share a hash input.
_SEED_PERSON = b"phene.geom-seed"
_LATTICE_1D = b"phene.noise-1d"
_LATTICE_2D = b"phene.noise-2d"

_INT_BYTES = 16                 # room for any 64-bit seed, signed or not
_U64_MAX = (1 << 64) - 1


def _int_bytes(value: int) -> bytes:
    return value.to_bytes(_INT_BYTES, "little", signed=True)


def _quantise(value: float) -> int:
    if not math.isfinite(value):
        raise ValueError(f"geometry_seed: non-finite coordinate {value!r}")
    return round(value * _CELLS_PER_UNIT)


def geometry_seed(glyph: ResolvedGlyph, salt: int = 0) -> int:
    """A 64-bit seed read off ``glyph``'s centrelines and nothing else.

    Every segment's centreline is hashed in emission order (``segments`` is
    already in that order), each cubic's eight coordinates quantised to the
    nearest quarter font unit, with the cubic count of each segment so that
    the same points split differently hash differently.  ``salt`` gives a
    renderer independent seeds from one glyph (one per effect, say).

    Two glyphs with the same skeleton get the same seed, whatever they are
    called: that is the identity-neutrality rule, not a collision.
    """
    h = hashlib.blake2b(digest_size=8, person=_SEED_PERSON)
    h.update(_int_bytes(operator.index(salt)))
    h.update(_int_bytes(len(glyph.segments)))
    for segment in glyph.segments:
        h.update(_int_bytes(len(segment.centerline)))
        for cubic in segment.centerline:
            for x, y in cubic:
                h.update(_int_bytes(_quantise(x)))
                h.update(_int_bytes(_quantise(y)))
    return int.from_bytes(h.digest(), "little")


def _lattice(person: bytes, *keys: int) -> float:
    """A value in [-1, 1] fixed by ``keys``, uniform over 2**64 steps."""
    h = hashlib.blake2b(digest_size=8, person=person)
    for key in keys:
        h.update(_int_bytes(key))
    return int.from_bytes(h.digest(), "little") / _U64_MAX * 2.0 - 1.0


def _fade(f: float) -> float:
    """Quintic smoothstep: 0 and 1 at the ends, first and second derivative 0."""
    return f * f * f * (f * (f * 6.0 - 15.0) + 10.0)


def _cell(t: float, name: str) -> tuple[int, float]:
    if not math.isfinite(t):
        raise ValueError(f"value_noise: non-finite {name} {t!r}")
    i = math.floor(t)
    return i, _fade(t - i)


def value_noise(seed: int, channel: int, t: float) -> float:
    """Smooth 1-D noise in [-1, 1] at ``t``.

    Lattice values sit at the integers and are fixed by ``(seed, channel,
    floor(t))``; between them the value runs on a quintic smoothstep, so the
    noise is continuous with continuous first and second derivatives.  Its
    feature size is one unit of ``t``: scale ``t`` for a coarser or finer
    wobble.  ``channel`` is an int that gives independent streams from one
    seed -- one per segment (``Segment.order``), one per axis.
    """
    seed, channel = operator.index(seed), operator.index(channel)
    i, s = _cell(t, "t")
    a = _lattice(_LATTICE_1D, seed, channel, i)
    b = _lattice(_LATTICE_1D, seed, channel, i + 1)
    return a + (b - a) * s


def value_noise_2d(seed: int, channel: int, x: float, y: float) -> float:
    """Smooth 2-D noise in [-1, 1] at ``(x, y)``, for displacement fields.

    The 1-D construction on a square lattice: values at integer points fixed
    by ``(seed, channel, floor(x), floor(y))``, blended by the quintic
    smoothstep along each axis.  Read it twice on two channels for a 2-D
    displacement.
    """
    seed, channel = operator.index(seed), operator.index(channel)
    i, sx = _cell(x, "x")
    j, sy = _cell(y, "y")
    v00 = _lattice(_LATTICE_2D, seed, channel, i, j)
    v10 = _lattice(_LATTICE_2D, seed, channel, i + 1, j)
    v01 = _lattice(_LATTICE_2D, seed, channel, i, j + 1)
    v11 = _lattice(_LATTICE_2D, seed, channel, i + 1, j + 1)
    low = v00 + (v10 - v00) * sx
    high = v01 + (v11 - v01) * sx
    return low + (high - low) * sy
