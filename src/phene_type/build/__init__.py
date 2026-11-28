"""Font compilation: cleaned contours -> a real font file (ARCHITECTURE §9).

``otf`` is the fontTools ``FontBuilder`` path (CFF outlines, cubics native —
decision 11).  ``features`` writes the generated ``kern`` feature and compiles
it into GPOS with feaLib; ``driver`` runs the whole pipeline.
"""

from __future__ import annotations
