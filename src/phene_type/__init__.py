"""PheneType — algorithmic type engine.

**The public API is :mod:`phene_type.api`** — ``from phene_type import api`` — and
nothing else in this package is a promise.  The stability contract is
``docs/API.md`` and the renderer-author's guide is ``docs/RENDERERS.md``.

This module deliberately imports nothing: ``import phene_type`` costs a version
string, not fontTools, numpy, Pillow and skia-pathops.

The internals it fronts, for orientation only: :mod:`phene_type.evaluate`
(the measurement harness), :mod:`phene_type.model`, :mod:`phene_type.schema`
and :mod:`phene_type.resolver` (descriptions to ResolvedGlyph),
:mod:`phene_type.render`, :mod:`phene_type.hygiene`, :mod:`phene_type.spacing` and
:mod:`phene_type.build` (ResolvedGlyph to a compiled OTF) and
:mod:`phene_type.cli`, with the shipped corpus and genomes as package data.
"""

from __future__ import annotations

__version__ = "0.2.0.dev0"
