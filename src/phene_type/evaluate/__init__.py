"""Evaluation harness: deterministic rasterization and shape metrics.

``raster`` implements the shared rasterization machinery of ``TEST-PLAN`` §0;
``shape`` implements the per-glyph shape metrics of §a; ``calibration`` runs
both over the reference fonts to produce the inter-reference disagreement band
that §0 requires the gates to be calibrated against.
"""

from __future__ import annotations
