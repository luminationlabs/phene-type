"""The resolver: corpus + genome -> ResolvedGlyph (ARCHITECTURE §6).

Pure, deterministic and seedable; it never learns which renderer will run.
``params`` builds the parameter environment, ``curves`` constructs centerlines,
``split`` cuts edges at their through-nodes, ``aperture`` applies the throat
adjustment and ``resolve`` runs the stages in order.
"""

from __future__ import annotations
