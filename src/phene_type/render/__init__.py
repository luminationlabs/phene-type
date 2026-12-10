"""Renderers: ResolvedGlyph -> contours (ARCHITECTURE §7).

``base`` carries the plugin API (the :class:`~phene_type.render.base.Renderer`
ABC, the name registry and the :class:`~phene_type.render.base.RenderedGlyph`
and :class:`~phene_type.render.base.EdgeProfile` types), ``profiles`` the shared
exact edge-profile helper of ARCHITECTURE §10, ``geom`` the
geometry the renderers share, ``monoline`` the v0 strategy-A renderer that
strokes centerlines at a uniform width, ``grotesque`` the strategy-B
renderer that builds two independent rails per stroke, and ``serif`` the
strategy-C renderer that reuses that body and adds the serif device.
``noise`` is deterministic noise seeded from a glyph's own geometry, for a
renderer that wants irregularity without reading which glyph it draws.
``broadnib`` is a showcase renderer that writes the skeleton with a broad-edged
pen.  ``deform`` redraws a resolved skeleton through one point mapping, keeping
every record consistent, for a renderer that moves the skeleton before it
strokes it.
``inline`` is a showcase renderer: the ``grotesque`` letter with a white line
engraved down every stroke.  ``handdrawn`` is a showcase renderer that redraws
the skeleton as a marker-pen hand.  ``stencil`` is a showcase renderer: the
``grotesque`` letter cut by bridges so that no counter stays closed.

Importing this package registers every renderer shipped with PheneType, so
``render.base.get("monoline")`` works without the caller naming the module.
"""

from __future__ import annotations

from phene_type.render import (  # noqa: F401
    base, broadnib, deform, geom, grotesque, handdrawn, inline, monoline,
    noise, profiles, serif, stencil,
)
from phene_type.render.base import (
    Contour,
    CubicSegment,
    EdgeProfile,
    Point,
    RenderedGlyph,
    Renderer,
    UnsupportedTerminal,
    registry,
)

__all__ = [
    "Contour",
    "CubicSegment",
    "EdgeProfile",
    "Point",
    "RenderedGlyph",
    "Renderer",
    "UnsupportedTerminal",
    "base",
    "broadnib",
    "deform",
    "geom",
    "grotesque",
    "handdrawn",
    "inline",
    "monoline",
    "noise",
    "profiles",
    "registry",
    "stencil",
]
