"""The spacing engine (ARCHITECTURE §9).

``sidebearings`` solves per-glyph sidebearings from the profile-area integral;
``kerning`` is the class-residual pair model, whose classes and profiles are
``sidebearings``' own.
"""

from __future__ import annotations

from phene_type.spacing.kerning import (
    DEAD_ZONE,
    RESPONSE,
    KerningPlan,
    KerningPolicy,
    PairResidual,
    pair_clearance,
    pair_residual,
    plan,
)
from phene_type.spacing.sidebearings import (
    CLASS_MULTIPLIERS,
    FRAME_MULTIPLIERS,
    SIDE_CLASSES,
    GlyphSpacing,
    SideProfileFeatures,
    SpacingPolicy,
    check_solvable,
    classify_side,
    frame_span,
    glyph_spacing,
    side_body,
    side_deficits,
    side_features,
    solve_sidebearing,
)

__all__ = [
    "CLASS_MULTIPLIERS",
    "DEAD_ZONE",
    "FRAME_MULTIPLIERS",
    "KerningPlan",
    "KerningPolicy",
    "PairResidual",
    "RESPONSE",
    "pair_clearance",
    "pair_residual",
    "plan",
    "GlyphSpacing",
    "SIDE_CLASSES",
    "SideProfileFeatures",
    "SpacingPolicy",
    "check_solvable",
    "classify_side",
    "frame_span",
    "glyph_spacing",
    "side_body",
    "side_deficits",
    "side_features",
    "solve_sidebearing",
]
