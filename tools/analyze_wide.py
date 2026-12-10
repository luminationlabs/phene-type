#!/usr/bin/env python3
"""Turn refdata/wide/metrics.json into a verdict table (refdata/wide/analysis.md).

Every measured property is labelled

  INVARIANT  the same in every professional face, in every class.  A candidate
             for letter IDENTITY: the description language must fix it.
  BANDED     tight inside a style class, different between classes.  A CLASS
             NORM: the language should expose it as a class-level parameter.
  FREE       varies widely everywhere.  STYLE: a free parameter.

Statistics
----------
For each measure, over the *population* (every corpus font except duplicates
and the narrow-reference copies of families already present):

* ``mean``, ``sd``, ``min``, ``max``
* ``CV = sd / |mean|``
* ``eta2`` — the one-way ANOVA effect size of style class, i.e. the fraction of
  the total sum of squares explained by which class the font belongs to.  This
  is what separates BANDED from FREE: a FREE property varies as much inside a
  class as between classes (low eta2), a BANDED one does not.
* ``max_class_dev`` — the largest |class mean - grand mean| / |grand mean|.
  This is the "no class exception" test for INVARIANT.

Why CV alone is not enough
--------------------------
Several of the most interesting properties are *residuals* whose correct value
is zero (M's vertex depth below the baseline, S's point-symmetry error, 7's
chord bow).  Their mean is near zero, so CV explodes even when every font in
the corpus agrees to within a thousandth of an em.  Each measure therefore also
carries an **absolute tolerance** for its unit — the size of a difference a
reader could see — and a property whose whole range fits inside that tolerance
is INVARIANT regardless of CV.  The unit is inferred from the measure's name
and recorded in the output.

Flags
-----
``CONTRADICTS-3FONT``
    Every face of the NARROW set — the population's drop-in faces, which is
    the set the ``corpus`` headers reasoned from before the wide corpus
    existed — agrees with the others to within the tolerance, which is what
    those headers took as proof that a property is structural; but a quarter
    or more of the wide corpus falls outside the band the narrow set defines.
    The narrow conclusion was a neo-grotesque convention, not a letter fact.

``SERIF-BREAKS-SANS-INVARIANT``
    The three sans classes together are tight (their own range fits the
    tolerance) but the serif class mean sits more than two tolerances outside
    that band.  These are the scope notes: the invariant is real, for sans.

Grains
------
A face carries TWO AXES: the **serif
axis** (``serif: true|false``, whose two answers are spelled *serif* and
*sans*) and the **style axis** (``style:`` — ``grotesque`` / ``humanist`` /
``geometric`` for a sans, ``old-style`` / ``transitional`` / ``slab`` /
``didone`` for a serif).  A population CLASS is a cell of the two, and its key
spells both slots: ``sans/grotesque``, ``serif/old-style``.

The bar can be applied at either GRAIN, and a grain says only how finely the
style slot is resolved **for the serif axis**:

``--grain pooled`` (the default)
    the bound 4-class reading — ``sans/grotesque``, ``sans/humanist``,
    ``sans/geometric``, ``serif``.  A key carries one slot per axis the grain
    RESOLVES, so the pooled serif class is one slot wide: every serif style is
    pooled into it, and the key says so by having no style slot.  This is
    bit-for-bit the arithmetic every bound artifact is computed under.

``--grain split``
    the 6-class reading — the three sans classes are unchanged and the
    serif axis splits on its own
    style axis into ``serif/old-style``, ``serif/transitional``,
    ``serif/slab``.  Split-grain rows are tagged ``"grain": "split"`` and
    carry the pooled-grain ``eta2_pooled`` beside their own, so they can never
    be mistaken for pooled-grain rows.  **NOT ADOPTED**: per-style serif
    norms wait on a confirming population.

``--wide2`` runs over the bound 72-face wide2 text-face population
(``metrics-wide2.json`` + ``settling-wide2.json``, display/condensed faces
excluded) instead of the 46-face ``metrics.json``.  ``--compare``
additionally writes the pooled-vs-split comparison with df-corrected effect
sizes and a seeded permutation null — read its header before citing a
re-qualification, because eta2 is not comparable across grains as it stands.

The official run:

    python tools/analyze_wide.py --wide2 --grain split --compare \\
        --perm 20000 --seed 20260901

**Nothing here writes a bound artifact.**  ``--wide2`` output goes to
``verdicts-<grain>-wide2.json``; ``refdata/wide/verdicts.json`` — the file the
evidence checker resolves citations against — is written only by a deliberate
adoption, never by this tool.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDE = os.path.join(ROOT, "refdata", "wide")
# This checkout's own package ahead of any installed copy: the manifest reader
# below is only as current as the tree the tool is being run against.
for _candidate in (ROOT, os.path.join(ROOT, "src")):
    if _candidate not in sys.path:
        sys.path.insert(0, _candidate)

#: The serif axis's two answers, in the words a class key spells.
SERIF_AXIS = ("sans", "serif")
#: The style axis, per side of the serif axis.
SANS_STYLES = ("grotesque", "humanist", "geometric")
SERIF_STYLES = ("old-style", "transitional", "slab")

#: The BOUND four classes — the pooled-serif grain.  ``serif`` is the serif
#: axis with its style slot unresolved.
CLASSES = ("sans/grotesque", "sans/humanist", "sans/geometric", "serif")
#: The sans classes, as keys (the two SERIF-vs-SANS flags read them).
SANS = ("sans/grotesque", "sans/humanist", "sans/geometric")
#: The pooled serif class's key.
SERIF = "serif"


def _narrow() -> tuple:
    """The NARROW set: the population's drop-in faces, read from the manifest.

    This is the set the ``corpus`` headers used to reason from before the wide
    corpus existed -- the faces a cloner supplies rather than fetches, which
    is a licensing fact and the only thing they have in common.  It is the
    manifest that says who they are, not this file, so the
    ``CONTRADICTS-3FONT`` test below is a test against *whatever* the narrow
    set is rather than against three names.
    """
    from phene_type.model.population import manifest

    return tuple(key for key, entry
                 in sorted(manifest(os.path.join(ROOT, "refdata")).items())
                 if entry.get("drop_in_file"))


NARROW = _narrow()


def _face_ids() -> Dict[str, str]:
    """``{face key: neutral id}``, from the manifest.

    A verdict row records the faces at its two extremes (``argmin`` /
    ``argmax``), and a verdict row is a TRACKED artifact: it writes a face's
    neutral ``id`` and never its key, which is the face's own name
    (:func:`phene_type.model.population.face_ids`).  A label that is not a
    face -- one of our own builds -- is written as it is.
    """
    from phene_type.model.population import face_ids

    return face_ids(os.path.join(ROOT, "refdata"))


FACE_IDS = _face_ids()


def _measure_only() -> frozenset:
    """The keys of the manifest's measure-only faces, by licence
    (:func:`phene_type.model.population.measure_only_keys`)."""
    from phene_type.model.population import measure_only_keys

    return measure_only_keys(os.path.join(ROOT, "refdata"))


#: A row never names one of these as an extreme (``docs/BOUNDARIES.md`` §3).
MEASURE_ONLY_KEYS = _measure_only()

#: The rows the base wide pipeline landed over the first, 46-face
#: population: the rows of the bound artifact that carry no ``batch`` stamp.
#: Every later probe's rows are stamped.  The list is names only, frozen
#: from ``verdicts-46.json`` when that file left the tree (2026-12-09), so
#: that the stamping does not depend on a retired artifact
#: (``measure_settling.classify``, :func:`wide2_rows`).
BASE_ROWS = frozenset((
    "A_apex_centre_over_ink_width",
    "A_apex_flat_over_cap_stem",
    "A_apex_flat_over_ink_width",
    "A_bar_centre_over_cap_height",
    "A_bar_weight_over_cap_stem",
    "A_foot_gap_over_ink_width",
    "B_lower_widest_v_over_ink_height",
    "B_upper_over_lower",
    "B_upper_widest_v_over_ink_height",
    "B_waist_over_ink_height",
    "B_waist_pinch_over_ink_width",
    "C_aperture_over_cap_height",
    "E_bot_arm_reach_over_ink_width",
    "E_mid_arm_reach_over_ink_width",
    "E_midarm_centre_over_cap_height",
    "E_midarm_weight_over_cap_stem",
    "E_top_arm_reach_over_ink_width",
    "G_aperture_over_cap_height",
    "G_bar_bottom_over_cap_height",
    "G_bar_left_over_ink_width",
    "G_bar_top_over_cap_height",
    "G_spur_depth_over_cap_height",
    "G_spur_depth_over_cap_stem",
    "G_width_over_cap_height",
    "H_bar_centre_over_cap_height",
    "H_bar_weight_over_cap_stem",
    "J_depth_over_cap_height",
    "J_tail_left_reach_over_cap_stem",
    "J_tail_left_reach_over_ink_width",
    "J_tail_return_over_cap_height",
    "J_width_over_cap_height",
    "K_arm_angle_deg",
    "K_joint_height_over_body_height",
    "K_joint_ink_trap_over_ink_width",
    "K_joint_x_over_ink_width",
    "K_leg_angle_deg",
    "M_diagonals_meet_over_cap_height",
    "M_left_splay_over_ink_width",
    "M_vertex_over_cap_height",
    "M_width_over_cap_height",
    "O_contrast_h_over_v",
    "O_contrast_perp_thin_over_thick",
    "O_thick_over_lc_stem",
    "S_aperture_over_cap_height",
    "S_base_over_crown",
    "S_base_thickness_over_body_height",
    "S_crown_over_spine",
    "S_crown_thickness_over_body_height",
    "S_mirror_symmetry_defect",
    "S_point_over_mirror_defect",
    "S_point_symmetry_defect",
    "S_point_symmetry_edge_rms_over_ink_width",
    "S_spine_angle_deg",
    "S_spine_over_lc_stem",
    "S_upper_terminal_over_body_height",
    "U_counter_widest_over_ink_height",
    "U_counter_width_over_ink_width",
    "U_mirror_edge_residual_max_over_ink_width",
    "U_mirror_over_point_defect",
    "U_mirror_symmetry_defect",
    "U_point_symmetry_defect",
    "U_springing_over_ink_height",
    "a_aperture_over_x_height",
    "a_spur_over_ink_width",
    "a_spur_over_lc_stem",
    "b_foot_spur_over_lc_stem",
    "c_aperture_over_x_height",
    "digits_height_over_cap_height_median",
    "digits_height_over_cap_height_spread",
    "digits_max_top_over_cap_height",
    "digits_min_bottom_over_cap_height",
    "digits_top_spread_over_cap_height",
    "e_aperture_over_x_height",
    "e_aperture_upper_height_over_x_height",
    "e_bar_centre_over_x_height",
    "e_bar_weight_over_lc_stem",
    "e_terminal_height_over_x_height",
    "e_terminal_reach_over_ink_width",
    "e_width_over_x_height",
    "eight_lower_widest_v_over_ink_height",
    "eight_upper_over_lower",
    "eight_upper_widest_v_over_ink_height",
    "eight_waist_over_ink_height",
    "eight_waist_pinch_over_ink_width",
    "f_bar_centre_over_x_height",
    "f_bar_weight_over_lc_stem",
    "font_ascender_over_cap_height",
    "font_ascender_over_em",
    "font_cap_height_over_em",
    "font_cap_stem_over_lc_stem",
    "font_cap_stem_pm",
    "font_descender_over_em",
    "font_descender_over_x_height",
    "font_junction_mean_ratio",
    "font_junction_over_naive_ratio",
    "font_lc_stem_over_x_height",
    "font_lc_stem_pm",
    "font_overshoot_cap_top_over_cap_height",
    "font_overshoot_lc_bottom_over_x_height",
    "font_overshoot_lc_top_over_x_height",
    "font_x_height_over_cap_height",
    "font_x_height_over_em",
    "four_diagonal_angle_deg",
    "four_diagonal_over_lc_stem",
    "four_stem_over_lc_stem",
    "k_arm_angle_deg",
    "k_joint_height_over_body_height",
    "k_joint_ink_trap_over_ink_width",
    "k_joint_x_over_ink_width",
    "k_leg_angle_deg",
    "l_foot_asymmetry_over_lc_stem",
    "l_foot_left_over_lc_stem",
    "l_foot_right_over_lc_stem",
    "l_width_over_lc_stem",
    "n_counter_over_lc_stem",
    "n_counter_top_over_x_height",
    "n_junction_ratio",
    "nine_ink_height_over_cap_height",
    "nine_terminal_height_over_ink_height",
    "nine_terminal_reach_over_ink_width",
    "o_contrast_h_over_v",
    "o_contrast_perp_thin_over_thick",
    "o_counter_aspect_ratio",
    "o_overshoot_top_over_x_height",
    "o_thick_over_lc_stem",
    "one_width_over_cap_height",
    "q_foot_spur_over_lc_stem",
    "s_aperture_over_x_height",
    "s_base_over_crown",
    "s_base_thickness_over_body_height",
    "s_crown_over_spine",
    "s_crown_thickness_over_body_height",
    "s_mirror_symmetry_defect",
    "s_point_over_mirror_defect",
    "s_point_symmetry_defect",
    "s_point_symmetry_edge_rms_over_ink_width",
    "s_spine_angle_deg",
    "s_spine_over_lc_stem",
    "s_upper_terminal_over_body_height",
    "seven_bow_over_chord",
    "seven_diagonal_angle_deg",
    "six_ink_height_over_cap_height",
    "six_terminal_height_over_ink_height",
    "six_terminal_reach_over_ink_width",
    "t_ascender_over_x_height",
    "t_bar_centre_over_x_height",
    "t_bar_height_over_x_height",
    "t_bar_left_over_ink_width",
    "t_bar_right_over_ink_width",
    "t_bar_weight_over_lc_stem",
    "t_foot_right_over_ink_width",
    "t_stem_centre_over_ink_width",
    "t_width_over_x_height",
    "three_lower_widest_v_over_ink_height",
    "three_upper_over_lower",
    "three_upper_widest_v_over_ink_height",
    "three_waist_over_ink_height",
    "three_waist_pinch_over_ink_width",
    "u_counter_widest_over_ink_height",
    "u_counter_width_over_ink_width",
    "u_mirror_edge_residual_max_over_ink_width",
    "u_mirror_over_point_defect",
    "u_mirror_symmetry_defect",
    "u_point_symmetry_defect",
    "u_springing_over_ink_height",
    "y_depth_over_x_height",
    "y_tail_left_travel_over_x_height",
    "y_width_over_x_height",
))


#: A row names the face at each extreme on its values rounded to this
#: fraction of the row's own ``tol``: two faces closer than that are a tie,
#: and the tie goes to the lower face id.  Without it a field that names a
#: face follows float noise -- ``l_head_slope_deg``'s argmin swapped between
#: two faces that both read 0 to within 4e-13 when the platform's last digit
#: moved (2026-12-08).
EXTREME_QUANTUM_OF_TOL = 1e-3


def _id_order(face: str) -> Tuple[int, int, str]:
    """Sort key for a face's neutral id: ``face-9`` before ``face-10``."""
    head, _, number = face.rpartition("-")
    if head == "face" and number.isdigit():
        return (0, int(number), "")
    return (1, 0, face)


def extreme_face(values, labels: Sequence[str], tol: float,
                 lowest: bool) -> str:
    """The face at a row's lowest (or highest) value, deterministically.

    Values are compared rounded to ``tol * EXTREME_QUANTUM_OF_TOL``; among
    the faces that tie there, the lowest id of an openly licensed face is
    named.  When only measure-only faces hold the extreme the field reads
    ``measure-only`` and says no more (2026-12-09, ``docs/BOUNDARIES.md``
    §3): the row's ``min`` / ``max`` stay, a statistic over a population
    holding two such faces, but no field ties the value to one of them.
    """
    from phene_type.fonts import MEASURE_ONLY

    quantum = tol * EXTREME_QUANTUM_OF_TOL
    steps = np.round(np.asarray(values, dtype=float) / quantum)
    target = steps.min() if lowest else steps.max()
    held = [labels[int(i)] for i in np.flatnonzero(steps == target)]
    named = [FACE_IDS.get(label, label) for label in held
             if label not in MEASURE_ONLY_KEYS]
    if not named:
        return MEASURE_ONLY
    return min(named, key=_id_order)

#: The 6-class **split-serif taxonomy**.  The three sans classes are unchanged
#: (the sans SUBSTYLES — neo-grotesque, gothic, legibility, humanist — stay
#: descriptive: gothic n = 3 and legibility n = 1 cannot carry a verdict); the
#: serif axis splits on its own style axis.
SPLIT_CLASSES = ("sans/grotesque", "sans/humanist", "sans/geometric",
                 "serif/old-style", "serif/transitional", "serif/slab")

#: grain name -> the ordered class list the statistics are computed over
GRAINS = {"pooled": CLASSES, "split": SPLIT_CLASSES}


def class_of(face: Dict, grain: str = "pooled") -> Optional[str]:
    """The CLASS a face falls in at ``grain``, from its TWO AXES.

    The one place the two axes are crossed, with
    :attr:`phene_type.fonts.FontEntry.style_class` — which is this function
    over a manifest entry.  A face declares ``serif:`` and ``style:``, and
    nothing anywhere stores the cell they name.

    ``None`` means "outside the taxonomy": at ``split`` grain, a serif whose
    style is not one of the three the taxonomy names (a didone, say — only
    reachable with the display faces included).  Such a face is excluded from
    the split-grain statistics and counted in the run's ``ungrouped`` list
    rather than silently folded into a neighbouring class.
    """
    if not face["serif"]:
        return f"sans/{face['style']}"
    if grain == "pooled":
        return SERIF
    style = face.get("style")
    return f"serif/{style}" if style in SERIF_STYLES else None

_AXES: Optional[Dict[str, Dict[str, object]]] = None


def axes_of(label: str) -> Dict[str, object]:
    """The two axes of one manifest face, in the shape a blob face carries.

    Every probe builds its own ``{"fonts": {label: {...,"measures": …}}}``
    blob for :func:`analyse`, and what :func:`class_of` needs off each face
    is the pair ``serif`` / ``style`` — never a class, which is derived.  This
    is the one reader: ``refdata/fonts.yaml`` through the manifest, so a probe
    blob cannot carry a taxonomy the manifest does not.
    """
    global _AXES
    if _AXES is None:
        from phene_type.model.population import manifest

        _AXES = {key: {"serif": bool(entry["serif"]),
                       "style": str(entry["style"]),
                       "substyle": str(entry.get("substyle", "?"))}
                 for key, entry in
                 manifest(os.path.join(ROOT, "refdata")).items()}
    return dict(_AXES[label])


#: absolute tolerance per unit — how big a difference has to be before it is a
#: different letter rather than the same letter drawn twice.
TOL = {
    "frac": 0.030,   # fraction of a reference length (cap, x-height, ink width)
    "ratio": 0.100,  # a ratio of two strokes / two lengths, order 1
    "deg": 3.0,      # degrees
    "pm": 15.0,      # per-mille of the em
    "count": 0.5,    # a count of glyphs
}

#: Measures that are constant by construction rather than by observation, and
#: so say nothing.  ``M_vertex_gap_over_cap_stem`` is the width of M's counter
#: at its narrowest: the probe scans until that white closes, so the answer is
#: always 0 and carries no information about the font.
DEGENERATE = {"M_vertex_gap_over_cap_stem"}

#: a property is INVARIANT only below this CV ...
CV_INVARIANT = 0.05
#: ... and with its whole range inside this many tolerances.  CV alone is too
#: generous for a large proportion: x-height over cap-height has a CV under 5%
#: across the corpus, but its range spans 0.64 to 0.78 — a difference nobody
#: would call the same letter.  Requiring the *absolute* spread to stay small
#: as well is what keeps "invariant" meaning what it says.
RANGE_INVARIANT_TOLS = 2.0
#: ... and with no class mean further than this from the grand mean.
CLASS_DEV_INVARIANT = 0.08
#: a property is BANDED when class explains at least this much of the variance
ETA2_BANDED = 0.55
#: ... and the within-class scatter is at most this fraction of the overall one
WITHIN_OVER_OVERALL_BANDED = 0.70


def unit_of(name: str) -> str:
    """The unit a measure's NAME implies, which fixes its tolerance in TOL.

    The unit is read off the name and nothing else, so a rename is exactly the
    kind of edit that could move a tolerance without moving a number: any
    renaming of a measure has to hold ``unit_of(new) == unit_of(old)``.

    The table below is the whole vocabulary: a ratio-of-two-measured-things
    is marked by the OPERAND it names, and the closed reference words
    (``ink_width``, ``ink_height``, ``cap_height``, ``body_height``) are all
    fractions of a frame quantity, so they fall through to ``frac`` exactly as
    ``width`` / ``height`` / ``cap`` / ``ref`` do.  There is one denominator
    per name: ``over_lc_stem``, never ``over_stem``.
    """
    if name.endswith("_deg"):
        return "deg"
    if name.endswith("_pm"):
        return "pm"
    if name == "digits_with_descender":
        return "count"
    for token in ("over_lc_stem", "over_cap_stem", "over_lower",
                  "_aspect", "over_crown", "over_spine", "_ratio", "over_naive",
                  "asymmetry", "contrast_", "thin_over_thick", "over_v"):
        if token in name:
            return "ratio"
    return "frac"


def cv(vals: Sequence[float]) -> Optional[float]:
    if len(vals) < 2:
        return None
    m = float(np.mean(vals))
    if abs(m) < 1e-9:
        return None
    return float(np.std(vals, ddof=1)) / abs(m)


def eta_squared(groups: Dict[str, List[float]]) -> Optional[float]:
    allv = [v for g in groups.values() for v in g]
    if len(allv) < 4 or len([g for g in groups.values() if len(g) >= 2]) < 2:
        return None
    grand = float(np.mean(allv))
    ss_tot = float(np.sum((np.asarray(allv) - grand) ** 2))
    if ss_tot < 1e-18:
        return 1.0
    ss_bet = sum(len(g) * (float(np.mean(g)) - grand) ** 2
                 for g in groups.values() if g)
    return float(ss_bet / ss_tot)


#: A property measured on fewer faces than this is not classified: the
#: verdict would be a statement about which faces happen to draw the feature.
#: ``tools/measure_settling.py`` relaxes both for the handful of rows whose
#: subject population is inherently a subset of the corpus (the six faces
#: that draw a single-storey a), and flags those rows SUBSET-POPULATION.
MIN_N_ABS = 8
MIN_N_FRAC = 0.5


def analyse(blob: Dict, min_n_abs: int = MIN_N_ABS,
            min_n_frac: float = MIN_N_FRAC,
            grain: str = "pooled") -> Tuple[List[Dict], Dict]:
    """Verdict rows over ``blob``'s population, classed at ``grain``.

    ``grain="pooled"`` is the 4-class taxonomy every published artifact was
    computed under and is bit-for-bit the original function.  ``grain=
    "split"`` runs the identical bar over the 6-class split-serif taxonomy
    (``SPLIT_CLASSES``); those rows carry the extra keys ``grain``,
    ``groups``, ``eta2_pooled``, ``verdict_pooled`` and ``max_class_gap_class``
    so the two grains can be read side by side.
    """
    if grain not in GRAINS:
        raise ValueError(f"unknown grain {grain!r}; expected one of {list(GRAINS)}")
    buckets = GRAINS[grain]
    fonts = blob["fonts"]
    pop = {k: v for k, v in fonts.items()
           if "duplicate_of" not in v and not v.get("fatal")}
    names = sorted({m for f in pop.values() for m in f["measures"]})

    rows = []
    for name in names:
        vals, labels = [], []
        groups = {c: [] for c in buckets}
        cgroups = {c: [] for c in CLASSES}
        for k, f in pop.items():
            v = f["measures"].get(name)
            if v is None:
                continue
            vals.append(v)
            labels.append(k)
            cgroups[class_of(f, "pooled")].append(v)
            g = class_of(f, grain)
            if g is not None:
                groups[g].append(v)
        n = len(vals)
        if name in DEGENERATE:
            continue
        if n < max(min_n_abs, min_n_frac * len(pop)):
            continue                      # too sparse to classify honestly
        unit = unit_of(name)
        tol = TOL[unit]
        arr = np.asarray(vals, float)
        mean = float(arr.mean())
        sd = float(arr.std(ddof=1))
        rng = float(arr.max() - arr.min())
        overall_cv = cv(vals)
        e2 = eta_squared(groups)

        cls_stats = {}
        for c in buckets:
            g = groups[c]
            cls_stats[c] = {
                "n": len(g),
                "mean": float(np.mean(g)) if g else None,
                "sd": float(np.std(g, ddof=1)) if len(g) > 1 else None,
                "min": float(np.min(g)) if g else None,
                "max": float(np.max(g)) if g else None,
            }
        cls_means = [s["mean"] for s in cls_stats.values()
                     if s["mean"] is not None and s["n"] >= 3]
        max_class_dev = (max(abs(m - mean) for m in cls_means) / abs(mean)
                         if cls_means and abs(mean) > 1e-9 else None)
        max_class_gap = max(cls_means) - min(cls_means) if cls_means else None
        within_sd = float(np.mean([s["sd"] for s in cls_stats.values()
                                   if s["sd"] is not None]))

        # ---- verdict --------------------------------------------------
        # The absolute tolerance has to be scaled to the size of the thing
        # being measured, or it becomes meaningless for small quantities.
        # Overshoot, for instance, is a fraction of x-height in the range
        # 0.006 to 0.032: the whole spread fits inside a flat 0.030 tolerance,
        # yet the largest overshoot in the corpus is five times the smallest.
        # Capping the tolerance at a quarter of the measure's own mean says
        # "the spread must be small compared to the quantity as well as small
        # in absolute terms"; the 0.1x floor keeps a genuine
        # always-zero residual qualifying.
        scale_tol = max(0.10 * tol, min(tol, 0.25 * abs(mean)))
        abs_tight = rng <= scale_tol
        cls_dev_ok = (max_class_dev is not None and
                      max_class_dev <= CLASS_DEV_INVARIANT)
        cls_gap_ok = (max_class_gap is not None and max_class_gap <= tol)

        if abs_tight or (overall_cv is not None and overall_cv < CV_INVARIANT
                         and rng <= RANGE_INVARIANT_TOLS * tol
                         and (cls_dev_ok or cls_gap_ok)):
            verdict = "INVARIANT"
        elif (e2 is not None and e2 >= ETA2_BANDED
              and within_sd <= WITHIN_OVER_OVERALL_BANDED * sd
              and (max_class_gap is None or max_class_gap > tol)):
            verdict = "BANDED"
        else:
            verdict = "FREE"

        # ---- flags ----------------------------------------------------
        flags = []
        narrow = [fonts[k]["measures"].get(name) for k in NARROW
                  if k in fonts and fonts[k]["measures"].get(name) is not None]
        narrow_stat = None
        if NARROW and len(narrow) == len(NARROW):
            nlo, nhi = min(narrow), max(narrow)
            narrow_stat = {"min": nlo, "max": nhi,
                           "mean": float(np.mean(narrow)),
                           "range": nhi - nlo}
            if (nhi - nlo) <= tol:          # the three "agreed"
                lo, hi = nlo - tol, nhi + tol
                outside = sum(1 for v in vals if v < lo or v > hi)
                narrow_stat["outside_frac"] = outside / n
                if outside / n >= 0.25:
                    flags.append("CONTRADICTS-3FONT")

        # The two flags are statements about the *serif AXIS* ("the three
        # sans classes agree, the serif class does not"), so they are always
        # computed at the pooled grain whatever the grain is.
        sans_vals = [v for c in SANS for v in cgroups[c]]
        serif_vals = cgroups[SERIF]
        serif_stat = None
        if len(sans_vals) >= 8 and len(serif_vals) >= 4:
            s_lo, s_hi = min(sans_vals), max(sans_vals)
            serif_mean = float(np.mean(serif_vals))
            sans_mean = float(np.mean(sans_vals))
            serif_stat = {"sans_range": s_hi - s_lo,
                          "sans_mean": sans_mean,
                          "serif_mean": serif_mean,
                          "gap": serif_mean - sans_mean}
            if (s_hi - s_lo) <= 2.5 * tol and abs(serif_mean - sans_mean) > 2 * tol:
                flags.append("SERIF-BREAKS-SANS-INVARIANT")
            # softer, and criterion-free: the average serif is more extreme
            # than *every single* sans face in the corpus.
            if serif_mean < s_lo or serif_mean > s_hi:
                serif_stat["outside_sans_range"] = True
                flags.append("SERIF-OUTSIDE-SANS-RANGE")

        rows.append({
            "measure": name, "unit": unit, "tol": tol, "n": n,
            "min": float(arr.min()), "max": float(arr.max()),
            "mean": mean, "sd": sd, "range": rng, "cv": overall_cv,
            "eta2": e2, "max_class_dev": max_class_dev,
            "max_class_gap": max_class_gap, "within_sd": within_sd,
            "classes": cls_stats, "verdict": verdict, "flags": flags,
            "narrow": narrow_stat, "serif": serif_stat,
            "argmin": extreme_face(arr, labels, tol, lowest=True),
            "argmax": extreme_face(arr, labels, tol, lowest=False),
        })
        if grain != "pooled":
            # Extra provenance so a split row can never be mistaken for a
            # pooled row, and so the two grains read side by side.  The
            # pooled-grain verdict itself is joined on by the caller (it needs
            # the whole pooled-grain run, not just this row's eta2).
            rows[-1]["grain"] = grain
            rows[-1]["groups"] = list(buckets)
            rows[-1]["eta2_pooled"] = eta_squared(cgroups)
            rows[-1]["within_over_overall"] = (
                within_sd / sd if sd > 1e-18 else None)
    return rows, pop


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------

def f(v: Optional[float], p: int = 3) -> str:
    if v is None:
        return "—"
    return f"{v:.{p}f}"


GROUPS = [
    ("Global proportions", lambda n: n.startswith(("x_height", "cap_height",
                                                   "ascender", "descender",
                                                   "lc_stem", "cap_stem"))),
    ("Overshoot", lambda n: n.startswith("overshoot")),
    ("Contrast and round strokes", lambda n: n.startswith(("contrast_", "o_", "O_"))),
    ("Bars and arms", lambda n: n.split("_")[0] in ("H", "E", "A", "e", "t", "f")
     and ("bar" in n or "arm" in n)),
    ("S / s spine and symmetry", lambda n: n.startswith(("S_", "s_"))),
    ("Bowls (B, 3, 8)", lambda n: n.startswith(("B_", "three_", "eight_"))),
    ("A, M", lambda n: n.startswith(("A_", "M_"))),
    ("6 / 9 free terminals", lambda n: n.startswith(("six_", "nine_"))),
    ("J tail", lambda n: n.startswith("J_")),
    ("e aperture and terminal", lambda n: n.startswith("e_") or n.startswith("aperture_")),
    ("U / u symmetry and springing", lambda n: n.startswith(("U_", "u_"))),
    ("t", lambda n: n.startswith("t_")),
    ("K / k knee and limbs", lambda n: n.startswith(("K_", "k_"))),
    ("7 and 4 diagonals", lambda n: n.startswith(("seven_", "four_"))),
    ("G chin and bar", lambda n: n.startswith("G_")),
    ("Spurs and feet", lambda n: "spur" in n or "foot" in n),
    ("l / y tails", lambda n: n.startswith(("l_", "y_"))),
    ("Junction and counters", lambda n: n.startswith(("junction", "n_counter"))),
    ("Digits (figure style)", lambda n: n.startswith(("digit", "one_"))),
]


def assign_groups(rows: List[Dict]) -> List[Tuple[str, List[Dict]]]:
    left = {r["measure"]: r for r in rows}
    out = []
    for title, pred in GROUPS:
        got = [left.pop(m) for m in list(left) if pred(m)]
        if got:
            out.append((title, sorted(got, key=lambda r: r["measure"])))
    if left:
        out.append(("Other", sorted(left.values(), key=lambda r: r["measure"])))
    return out


def render(rows: List[Dict], pop: Dict, blob: Dict, grain: str = "pooled",
           title: str = "Wide-corpus analysis — identity vs class norm vs style",
           preamble: Sequence[str] = ()) -> str:
    L: List[str] = []
    buckets = GRAINS[grain]
    counts = {v: sum(1 for r in rows if r["verdict"] == v)
              for v in ("INVARIANT", "BANDED", "FREE")}
    census = {c: sum(1 for x in pop.values() if class_of(x, grain) == c)
              for c in buckets}

    L += [f"# {title}", "",
          f"{len(pop)} faces, {len(rows)} measured properties.", ""]
    L += list(preamble)
    L += ["| Class | Faces |",
          "| --- | --- |"]
    for c in buckets:
        L.append(f"| {c} | {census[c]} |")
    L += [f"| **total** | **{len(pop)}** |", "",
          "| Verdict | Properties | Meaning |", "| --- | --- | --- |",
          f"| INVARIANT | {counts['INVARIANT']} | letter identity — the language must fix it |",
          f"| BANDED | {counts['BANDED']} | class norm — expose as a class-level parameter |",
          f"| FREE | {counts['FREE']} | style — a free parameter |", ""]

    L += ["## How to read the table", "",
          "* `CV` is `sd / |mean|` over the whole corpus. It is **not** the",
          "  deciding statistic on its own: several properties are residuals whose",
          "  correct value is zero, and CV explodes there even when every face agrees.",
          "* `range` is `max - min`; `tol` is the absolute tolerance for that",
          "  measure's unit (0.030 of a reference length, 0.100 for a stroke ratio,",
          "  3 degrees, 15 per-mille). A property whose whole range fits inside `tol`",
          "  is INVARIANT whatever its CV; a property with CV < 0.05 also needs its",
          "  range inside 2x`tol` and no class mean more than 8% off the grand mean.",
          "* `eta2` is the fraction of total variance explained by style class.",
          "  BANDED needs `eta2 >= 0.55`, within-class scatter under 70% of the",
          "  overall scatter, and a between-class gap wider than `tol`.",
          "* Angles (`*_angle_deg`) are the direction of the stroke's centreline",
          "  measured counter-clockwise from the positive x-axis, travelling",
          "  **upwards**. A forward-leaning stroke reads between 0 and 90; a",
          "  back-leaning one, such as an S spine, reads between 90 and 180, so",
          "  `S_spine_angle_deg` of 153 is 27 degrees of backward lean. No measure",
          "  wraps across a quadrant boundary within the corpus, so the comparisons",
          "  are valid as they stand.",
          "* `lo@` / `hi@` name the faces at the extremes — the fastest way to see",
          "  whether a wide range is a real spread or one outlier.", ""]

    # flagged sections first: these are the findings
    contra = [r for r in rows if "CONTRADICTS-3FONT" in r["flags"]]
    serifb = [r for r in rows if "SERIF-BREAKS-SANS-INVARIANT" in r["flags"]]

    L += ["## Contradictions of the 3-font conclusions", "",
          f"The {len(NARROW)} faces of the narrow set — the population's",
          "drop-in faces, which the `corpus` headers reasoned from before the",
          "wide corpus existed — agree on each of these to within the",
          "measure's tolerance, the test those headers used to call a number",
          "*structural*. A quarter or more of the wide corpus falls outside",
          "the band they define, so the agreement was a neo-grotesque",
          "convention, not a letter fact.", ""]
    if contra:
        L += ["| Property | 3-font band | corpus min–max | outside the band | verdict |",
              "| --- | --- | --- | --- | --- |"]
        for r in sorted(contra, key=lambda r: -r["narrow"]["outside_frac"]):
            nb = r["narrow"]
            L.append(f"| `{r['measure']}` | {f(nb['min'])} – {f(nb['max'])} | "
                     f"{f(r['min'])} – {f(r['max'])} | "
                     f"{nb['outside_frac']*100:.0f}% of faces | {r['verdict']} |")
    else:
        L.append("_None._")
    L.append("")

    L += ["## Serif faces breaking a sans invariant", "",
          "The three sans classes agree on these; the serif class does not. These",
          "are scope notes for the description language: the invariant is real,",
          "*for sans*.", "",
          "`SERIF-BREAKS-SANS-INVARIANT` is the strict test — the sans range fits",
          "inside 2.5 tolerances and the serif mean sits more than two tolerances",
          "outside it. The longer `SERIF-OUTSIDE-SANS-RANGE` list below is the",
          "criterion-free version: the *average* serif is more extreme than every",
          "single sans face in the corpus.", ""]
    if serifb:
        L += ["| Property | sans mean | sans range | serif mean | gap | tol |",
              "| --- | --- | --- | --- | --- | --- |"]
        for r in sorted(serifb, key=lambda r: -abs(r["serif"]["gap"])):
            s = r["serif"]
            L.append(f"| `{r['measure']}` | {f(s['sans_mean'])} | "
                     f"{f(s['sans_range'])} | {f(s['serif_mean'])} | "
                     f"{s['gap']:+.3f} | {f(r['tol'])} |")
    else:
        L.append("_None._")
    L.append("")

    outside = [r for r in rows if "SERIF-OUTSIDE-SANS-RANGE" in r["flags"]
               and "SERIF-BREAKS-SANS-INVARIANT" not in r["flags"]]
    L += ["### Serif mean outside the entire sans range", "",
          "| Property | sans min–max | serif mean | verdict |",
          "| --- | --- | --- | --- |"]
    for r in sorted(outside, key=lambda r: -abs(r["serif"]["gap"])):
        lo = min(r["classes"][c]["min"] for c in SANS
                 if r["classes"][c]["min"] is not None)
        hi = max(r["classes"][c]["max"] for c in SANS
                 if r["classes"][c]["max"] is not None)
        L.append(f"| `{r['measure']}` | {f(lo)} – {f(hi)} | "
                 f"{f(r['serif']['serif_mean'])} | {r['verdict']} |")
    if not outside:
        L.append("| _none_ | | | |")
    L.append("")

    # full table
    L += ["## Full verdict table", ""]
    abbrev = {"sans/grotesque": "grot", "sans/humanist": "hum",
              "sans/geometric": "geom", "serif": "serif",
              "serif/old-style": "old", "serif/transitional": "trans",
              "serif/slab": "slab"}
    head = " | ".join(abbrev[k] for k in buckets)
    dashes = " | ".join("--:" for _ in buckets)
    eta_head = "eta2(4cls) | eta2 | " if grain != "pooled" else "eta2 | "
    eta_dash = "--: | --: | " if grain != "pooled" else "--: | "
    for sect, group in assign_groups(rows):
        L += [f"### {sect}", "",
              "| Property | n | min | max | mean | sd | range | tol | CV | "
              + eta_head + head + " | verdict | flags |",
              "| --- | --: | --: | --: | --: | --: | --: | --: | --: | "
              + eta_dash + dashes + " | --- | --- |"]
        for r in group:
            c = r["classes"]
            p = 1 if r["unit"] in ("deg", "pm") else 3
            eta_cells = (f"{f(r.get('eta2_pooled'), 2)} | " if grain != "pooled"
                         else "")
            L.append(
                f"| `{r['measure']}` | {r['n']} | {f(r['min'], p)} | {f(r['max'], p)} | "
                f"{f(r['mean'], p)} | {f(r['sd'], p)} | {f(r['range'], p)} | "
                f"{f(r['tol'], p)} | {f(r['cv'], 3)} | " + eta_cells
                + f"{f(r['eta2'], 2)} | "
                + " | ".join(f(c[k]['mean'], p) for k in buckets)
                + f" | **{r['verdict']}** | {' '.join(r['flags'])} |")
        L += ["", "Extremes: " + "; ".join(
            f"`{r['measure']}` lo@{r['argmin']} hi@{r['argmax']}" for r in group), ""]

    # per-font failure log
    L += ["## Per-font probe failures", "",
          "A probe that could not find its feature logs a line and yields no",
          "value; the property is still measured on every other face.", ""]
    any_f = False
    for k in sorted(pop, key=lambda k: FACE_IDS.get(k, k)):
        fl = pop[k].get("failures") or []
        miss = pop[k].get("missing_glyphs") or []
        if not fl and not miss:
            continue
        if k in MEASURE_ONLY_KEYS:      # no entry of its own (BOUNDARIES §3)
            continue
        any_f = True
        L.append(f"* **{FACE_IDS.get(k, k)}** ({class_of(pop[k], grain)})"
                 + (f" — missing glyphs: {''.join(miss)}" if miss else ""))
        for x in fl:
            L.append(f"  * {x}")
    if not any_f:
        L.append("_None._")
    L.append("")

    L += ["## Measurement method", "",
          "Reproduced from `tools/measure_wide.py`; every probe states how it",
          "avoids the serif-specific failure mode it is exposed to.", ""]
    for k, v in blob.get("method", {}).items():
        L.append(f"* **{k}** — {v}")
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------
# the wide2 population — the same merge ``tools/measure_wide2.py`` performs
# --------------------------------------------------------------------------

def wide2_blob() -> Dict:
    """metrics-wide2 + settling-wide2, over the bound 72-face text population.

    This reproduces ``tools/measure_wide2.py``'s ``population()`` filter
    (duplicates, fatals and the display/condensed-flagged faces are dropped)
    and ``tools/measure_settling.py``'s merge of the settling measures onto
    the base ones, without importing either — the caller only wants the
    matrix, not the probes.
    """
    base = json.load(open(os.path.join(WIDE, "metrics-wide2.json")))
    sett = json.load(open(os.path.join(WIDE, "settling-wide2.json")))
    fonts = {k: v for k, v in base["fonts"].items()
             if not v.get("duplicate_of") and not v.get("fatal")
             and not v.get("face_flags")}
    merged = json.loads(json.dumps({"fonts": fonts}))
    for label, res in sett["fonts"].items():
        if label in merged["fonts"]:
            merged["fonts"][label]["measures"].update(res["measures"])
    merged["method"] = base.get("method", {})
    return merged


def wide2_rows(grain: str) -> Tuple[List[Dict], Dict, List[str]]:
    """Verdict rows over the wide2 population at ``grain``.

    The two-pass shape (full bar, then a relaxed pass that recovers the
    subset-population rows and flags them) is exactly
    ``tools/measure_settling.classify``'s, so a ``--grain pooled`` run here
    reproduces ``refdata/wide/verdicts-wide2.json`` row for row.
    """
    blob = wide2_blob()
    full_rows, pop = analyse(blob, grain=grain)
    relaxed_rows, _ = analyse(blob, min_n_abs=5, min_n_frac=0.0, grain=grain)
    base_names = BASE_ROWS
    by_name = {r["measure"] for r in full_rows}
    rows = [r for r in full_rows if r["measure"] in base_names]
    seen = set()
    new: List[Dict] = []
    for r in full_rows + relaxed_rows:
        name = r["measure"]
        if name in base_names or name in seen:
            continue
        seen.add(name)
        r = dict(r)
        r["batch"] = "0b"
        if name not in by_name:
            r["flags"] = list(r["flags"]) + ["SUBSET-POPULATION"]
        new.append(r)
    new.sort(key=lambda r: r["measure"])
    rows = rows + new
    rows.sort(key=lambda r: r["measure"])
    for r in rows:
        r["corpus"] = "wide2"
    ungrouped = sorted(k for k, v in pop.items() if class_of(v, grain) is None)
    return rows, pop, ungrouped


# --------------------------------------------------------------------------
# grain comparison — the honest arithmetic for "it re-qualifies split"
# --------------------------------------------------------------------------
#
# eta2 is NOT comparable across grains as it stands.  Splitting one group into
# three can only ever move sum-of-squares from within to between, so a 6-group
# eta2 is mechanically at least the 4-group one on the same data, even when the
# split is random: under random labels E[eta2] = (k-1)/(N-1), which is 0.042 at
# k=4, N=72 and 0.070 at k=6.  Two corrections are therefore reported beside
# every grain comparison:
#
#   * ``omega2`` — the df-corrected effect size,
#     (SS_bet - (k-1)*MS_within) / (SS_tot + MS_within).  It subtracts exactly
#     the group count's free ride.
#   * ``p_perm`` — a label-permutation p-value: the fraction of random
#     regroupings (same group sizes) reaching this eta2 or higher.  Its null
#     mean is the mechanical floor, printed beside it.
#
# Neither changes the verdict bar — the bar is eta2 >= 0.55.  They are the
# caveat column.

#: seed for the permutation null, fixed so the p-values reproduce
PERM_SEED = 20260901
PERM_N = 20000


def _ss(vals: np.ndarray, sizes: Sequence[int]) -> float:
    """between-group sum of squares for ``vals`` cut into consecutive
    blocks of the given sizes (the caller shuffles ``vals``)."""
    grand = vals.mean()
    out = 0.0
    i = 0
    for s in sizes:
        if s:
            out += s * (vals[i:i + s].mean() - grand) ** 2
        i += s
    return float(out)


def effect_sizes(vals: Sequence[float], groups: Sequence[Sequence[float]],
                 n_perm: int = PERM_N,
                 seed: int = PERM_SEED) -> Dict:
    """eta2, omega2 and a permutation p-value for one measure at one grain."""
    arr = np.asarray([v for g in groups for v in g], float)
    sizes = [len(g) for g in groups]
    k = sum(1 for s in sizes if s)
    n = int(arr.size)
    grand = arr.mean()
    ss_tot = float(((arr - grand) ** 2).sum())
    ss_bet = _ss(arr, sizes)
    if ss_tot < 1e-18 or n <= k:
        return {"n": n, "k": k, "eta2": None, "omega2": None,
                "p_perm": None, "eta2_null_mean": None}
    ms_w = (ss_tot - ss_bet) / (n - k)
    eta2 = ss_bet / ss_tot
    omega2 = (ss_bet - (k - 1) * ms_w) / (ss_tot + ms_w)
    rng = np.random.default_rng(seed)
    idx = np.arange(n)
    null = np.empty(n_perm)
    for i in range(n_perm):
        rng.shuffle(idx)
        null[i] = _ss(arr[idx], sizes) / ss_tot
    return {"n": n, "k": k, "eta2": float(eta2), "omega2": float(omega2),
            "p_perm": float(((null >= eta2).sum() + 1) / (n_perm + 1)),
            "eta2_null_mean": float(null.mean())}


def grain_compare(n_perm: int = PERM_N, seed: int = PERM_SEED) -> Dict:
    """Every row at both grains, with the caveat columns on the claim surface.

    The permutation null is run only on the rows the adoption package makes a
    claim about — the 35 BANDED -> FREE rows that collapsed when the
    population widened — because those are the rows the re-qualification
    argument rests on, and 35 is the family the multiple-comparison
    correction is over.
    """
    blob = wide2_blob()
    cls_rows, pop, _ = wide2_rows("pooled")
    sub_rows, _, ungrouped = wide2_rows("split")
    cls = {r["measure"]: r for r in cls_rows}
    sub = {r["measure"]: r for r in sub_rows}

    flips = json.load(open(os.path.join(WIDE, "verdict-flips.json")))
    collapsed = sorted(f["measure"] for f in flips["flips"]
                       if f["old"] == "BANDED" and f["new"] == "FREE")

    def values_by(grain, name):
        out = {c: [] for c in GRAINS[grain]}
        for _, fr in sorted(pop.items()):
            v = fr["measures"].get(name)
            if v is None:
                continue
            g = class_of(fr, grain)
            if g is not None:
                out[g].append(v)
        return [out[c] for c in GRAINS[grain]]

    rows = []
    for name in sorted(cls):
        c, s = cls[name], sub[name]
        row = {
            "measure": name, "n": c["n"], "tol": c["tol"], "unit": c["unit"],
            "verdict_pooled": c["verdict"], "verdict_split": s["verdict"],
            "eta2_pooled": c["eta2"], "eta2_split": s["eta2"],
            "within_over_overall_pooled": (c["within_sd"] / c["sd"]
                                           if c["sd"] > 1e-18 else None),
            "within_over_overall_split": (s["within_sd"] / s["sd"]
                                          if s["sd"] > 1e-18 else None),
            "max_class_gap_pooled": c["max_class_gap"],
            "max_class_gap_split": s["max_class_gap"],
            "collapsed_banded_to_free": name in collapsed,
        }
        if name in collapsed:
            for grain, key in (("pooled", "pooled"), ("split", "split")):
                es = effect_sizes([], values_by(grain, name),
                                  n_perm=n_perm, seed=seed)
                row[f"omega2_{key}"] = es["omega2"]
                row[f"p_perm_{key}"] = es["p_perm"]
                row[f"eta2_null_mean_{key}"] = es["eta2_null_mean"]
        rows.append(row)

    # Benjamini-Hochberg over the 35-row family, on the split-grain p
    fam = [r for r in rows if r["collapsed_banded_to_free"]
           and r.get("p_perm_split") is not None]
    fam.sort(key=lambda r: r["p_perm_split"])
    m = len(fam)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        q = fam[i]["p_perm_split"] * m / (i + 1)
        prev = min(prev, q)
        fam[i]["q_bh_split"] = prev

    requalified = sorted(r["measure"] for r in rows
                         if r["collapsed_banded_to_free"]
                         and r["verdict_split"] == "BANDED")
    return {
        "generated_by": "tools/analyze_wide.py --wide2 --grain split --compare",
        "corpus": "wide2",
        "population": len(pop),
        "taxonomy": {"pooled": list(CLASSES), "split": list(SPLIT_CLASSES)},
        "faces_outside_taxonomy": ungrouped,
        "bar": {"eta2_banded": ETA2_BANDED,
                "within_over_overall_banded": WITHIN_OVER_OVERALL_BANDED,
                "gap_must_exceed": "the measure's own tol"},
        "permutation": {"seed": seed, "n_perm": n_perm,
                        "family_size": m,
                        "family": "the 35 BANDED -> FREE rows of verdict-flips.json",
                        "correction": "Benjamini-Hochberg over that family"},
        "counts": {
            "pooled": {v: sum(1 for r in rows if r["verdict_pooled"] == v)
                       for v in ("INVARIANT", "BANDED", "FREE")},
            "split": {v: sum(1 for r in rows if r["verdict_split"] == v)
                      for v in ("INVARIANT", "BANDED", "FREE")},
        },
        "collapsed_rows": collapsed,
        "collapsed_requalified_at_split": requalified,
        "rows": rows,
    }


#: the three §6.4 classtable routings the adoption package triages, with that
#: package's own reimplemented statistics, so the official run can be read
#: against them without anyone having to fetch the package
PACKAGE_CLAIMS = {
    "E_top_arm_reach_over_ink_width": {
        "carrier": "classtables.top_arm_reach",
        "eta2_pooled": 0.50, "eta2_split": 0.661,
        "within": 0.58, "gap": 0.079, "verdict": "passes"},
    "e_aperture_over_x_height": {
        "carrier": "classtables.aperture_neutral",
        "eta2_pooled": 0.55, "eta2_split": 0.625,
        "within": 0.61, "gap": 0.122, "verdict": "passes"},
    "E_mid_arm_reach_over_ink_width": {
        "carrier": "classtables.mid_arm_reach",
        "eta2_pooled": 0.53, "eta2_split": 0.545,
        "within": 0.67, "gap": None, "verdict": "fails"},
}
#: the package's headline count of collapsed rows re-qualifying at split grain
PACKAGE_REQUALIFIED = 23


def render_compare(cmp: Dict) -> str:
    """The pooled-vs-split comparison section of the split analysis."""
    rows = {r["measure"]: r for r in cmp["rows"]}
    perm = cmp["permutation"]
    L: List[str] = []
    L += ["<!-- BEGIN grain comparison (tools/analyze_wide.py --compare) -->",
          "", "## Pooled-serif grain vs split-serif grain", "",
          f"The identical bar (η² ≥ {ETA2_BANDED}, within-scatter ≤ "
          f"{WITHIN_OVER_OVERALL_BANDED:g} × overall, between-group gap > the "
          "measure's own `tol`) run over the same 72 faces cut two ways: the "
          "bound 4-class pooled-serif reading, and the 6-class split-serif "
          "one.", "",
          "| verdict | 4-class | 6-group |", "| --- | --: | --: |"]
    for v in ("INVARIANT", "BANDED", "FREE"):
        L.append(f"| {v} | {cmp['counts']['pooled'][v]} | "
                 f"{cmp['counts']['split'][v]} |")
    L += ["",
          "### η² is not comparable across grains without a correction", "",
          "Cutting one group into three can only move sum-of-squares from "
          "within to between, so a 6-group η² is mechanically ≥ the 4-group "
          "η² on the same numbers **even when the split is random**. Under "
          "random labels E[η²] = (k−1)/(N−1): 0.042 at k = 4, N = 72 and "
          "0.070 at k = 6. Two columns keep that visible:", "",
          "* **ω²** — the df-corrected effect size, "
          "`(SS_bet − (k−1)·MS_within) / (SS_tot + MS_within)`. It subtracts "
          "the group count's free ride exactly.",
          f"* **p_perm / q** — a label-permutation p-value over "
          f"{perm['n_perm']} regroupings at the same group sizes "
          f"(seed {perm['seed']}), Benjamini-Hochberg-corrected over the "
          f"{perm['family_size']}-row family ({perm['family']}). The floor is "
          f"1/{perm['n_perm'] + 1} = {1 / (perm['n_perm'] + 1):.5f}.", "",
          "**The bar is unchanged.** ω² and q are the caveat columns, not a "
          "new criterion; a row's verdict below is the η² bar's verdict.", "",
          "### The three §6.4 classtable routings — official run vs the "
          "adoption package's reimplementation", "",
          "| style parameter | bound row | grain | η² (package) | η² "
          "(official) | "
          "within/overall (package) | within/overall (official) | "
          "gap (package) | gap (official) | ω² (official) | official verdict "
          "| package disposition | agree? |",
          "| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --- "
          "| --- | --- |"]
    for name, claim in PACKAGE_CLAIMS.items():
        r = rows[name]
        official_passes = r["verdict_split"] == "BANDED"
        agree = ("yes" if (claim["verdict"] == "passes") == official_passes
                 else "**NO**")
        L.append(
            f"| `{claim['carrier']}` | `{name}` | split | "
            f"{claim['eta2_split']:.3f} | {r['eta2_split']:.4f} | "
            f"{claim['within']:.2f} | {r['within_over_overall_split']:.3f} | "
            + (f"{claim['gap']:.3f} | " if claim["gap"] is not None else "— | ")
            + f"{r['max_class_gap_split']:.4f} | "
              f"{r['omega2_split']:.4f} | **{r['verdict_split']}** | "
              f"{claim['verdict']} | {agree} |")
    L += ["",
          "The 4-class column for the same three rows, for reference "
          "(these are the FREE verdicts the bound artifact carries):", "",
          "| bound row | η² 4-class | within/overall | gap | ω² | verdict |",
          "| --- | --: | --: | --: | --: | --- |"]
    for name in PACKAGE_CLAIMS:
        r = rows[name]
        L.append(f"| `{name}` | {r['eta2_pooled']:.4f} | "
                 f"{r['within_over_overall_pooled']:.3f} | "
                 f"{r['max_class_gap_pooled']:.4f} | {r['omega2_pooled']:.4f} | "
                 f"**{r['verdict_pooled']}** |")

    req = cmp["collapsed_requalified_at_split"]
    coll = cmp["collapsed_rows"]
    L += ["", f"### The {len(coll)} collapsed rows, row by row", "",
          f"`verdict-flips.json`'s BANDED → FREE rows — the ones the widened "
          f"population cost. **{len(req)} of {len(coll)}** re-qualify as "
          f"split-BANDED under the official run "
          f"(the adoption package's reimplementation said "
          f"{PACKAGE_REQUALIFIED}).", "",
          "| row | n | η² 4-class | η² 6-group | ω² 6-group | within/overall "
          "6-group | gap | tol | q (BH) | 4-class | 6-group |",
          "| --- | --: | --: | --: | --: | --: | --: | --: | --: | --- | --- |"]
    for name in coll:
        r = rows[name]
        L.append(
            f"| `{name}` | {r['n']} | {r['eta2_pooled']:.3f} | "
            f"{r['eta2_split']:.3f} | {r['omega2_split']:.3f} | "
            f"{r['within_over_overall_split']:.3f} | "
            f"{r['max_class_gap_split']:.3f} | {r['tol']:.3f} | "
            f"{r.get('q_bh_split', float('nan')):.5f} | "
            f"{r['verdict_pooled']} | **{r['verdict_split']}** |")

    # rows the bar decides in the noise: FREE at split grain, but missing
    # by under 2% of the criterion they miss on, and passing everything else
    near = []
    for name in coll:
        r = rows[name]
        if r["verdict_split"] != "FREE":
            continue
        misses = []
        if r["eta2_split"] < ETA2_BANDED:
            misses.append(("eta2", (ETA2_BANDED - r["eta2_split"])
                           / ETA2_BANDED))
        if r["within_over_overall_split"] > WITHIN_OVER_OVERALL_BANDED:
            misses.append(("within/overall",
                           (r["within_over_overall_split"]
                            - WITHIN_OVER_OVERALL_BANDED)
                           / WITHIN_OVER_OVERALL_BANDED))
        if r["max_class_gap_split"] <= r["tol"]:
            misses.append(("gap", 1.0))
        if len(misses) == 1 and misses[0][1] < 0.02:
            near.append((name, misses[0][0], misses[0][1], r))
    if near:
        L += ["", "### Verdicts decided in the noise", "",
              "Collapsed rows that come out FREE at split grain while "
              "passing every criterion but one, and missing that one by "
              "under 2% of its own value. The bar is the bar and these stay "
              "FREE — but a verdict this close is a coin the population "
              "happened to land, and none of these should be cited either "
              "way without saying so.", "",
              "| row | misses on | by | η² 6-group | within/overall | gap | "
              "tol |", "| --- | --- | --: | --: | --: | --: | --: |"]
        for name, crit, by, r in sorted(near, key=lambda x: x[2]):
            L.append(
                f"| `{name}` | {crit} | {by * 100:.5f}% | "
                f"{r['eta2_split']:.4f} | "
                f"{r['within_over_overall_split']:.7f} | "
                f"{r['max_class_gap_split']:.4f} | {r['tol']:.3f} |")

    soft = sorted(r["measure"] for r in cmp["rows"]
                  if r["collapsed_banded_to_free"]
                  and r["verdict_split"] == "BANDED"
                  and r["omega2_split"] < ETA2_BANDED)
    L += ["",
          f"**Read the ω² column before citing a re-qualification.** "
          f"{len(soft)} of the {len(req)} re-qualifying rows clear η² ≥ "
          f"{ETA2_BANDED} but fall under it on ω², i.e. they clear the bar "
          f"only with the group count's free ride included: "
          + ", ".join(f"`{m}`" for m in soft) + ". A citation resting on one "
          "of those is resting on the taxonomy's extra degrees of freedom as "
          "much as on the taxonomy.", "",
          "**Multiple comparisons.** The bar was applied to all "
          f"{len(cmp['rows'])} rows at both grains and this section reports "
          f"the {len(coll)} the adoption package makes a claim about. The "
          "permutation q-values are corrected over that 35-row family only; "
          "the 355-row sweep behind the verdict counts carries no correction "
          "at all, which is the same caveat the published artifact carries "
          "and is stated here rather than fixed here.", "",
          f"**Slab is n = 6.** Every slab column in this run sits under the "
          "SUBSET-POPULATION caution: six faces "
          "cannot carry a group mean the language then indexes a table by.",
          "", "<!-- END grain comparison -->", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default=os.path.join(WIDE, "metrics.json"))
    ap.add_argument("--out", default=os.path.join(WIDE, "analysis.md"))
    ap.add_argument("--grain", choices=sorted(GRAINS), default="pooled",
                    help="how finely the style axis is resolved for the serif "
                         "axis: the bound 4-class 'pooled' reading, or the "
                         "6-class 'split' taxonomy")
    ap.add_argument("--wide2", action="store_true",
                    help="run over the bound 72-face wide2 text-face "
                         "population (metrics-wide2 + settling-wide2) instead "
                         "of the 46-face batch-1 metrics.json")
    ap.add_argument("--verdicts-out", default=None,
                    help="where the verdict rows go (default: verdicts-46.json "
                         "for the batch-1 run, verdicts-<grain>-wide2.json "
                         "for a --wide2 run)")
    ap.add_argument("--compare", action="store_true",
                    help="with --wide2: also write the pooled-vs-split "
                         "comparison (df-corrected effect sizes and a "
                         "permutation null) to split-vs-pooled-wide2.json")
    ap.add_argument("--perm", type=int, default=PERM_N,
                    help=f"permutations for --compare (default {PERM_N})")
    ap.add_argument("--seed", type=int, default=PERM_SEED,
                    help=f"permutation seed (default {PERM_SEED})")
    args = ap.parse_args(argv)

    if args.wide2:
        rows, pop, ungrouped = wide2_rows(args.grain)
        blob = wide2_blob()
        default_out = os.path.join(WIDE, f"analysis-{args.grain}-wide2.md")
        default_verdicts = os.path.join(
            WIDE, f"verdicts-{args.grain}-wide2.json")
        if args.out == os.path.join(WIDE, "analysis.md"):
            args.out = default_out
        title = (f"Wide2 split-grain analysis — the {len(GRAINS[args.grain])}"
                 f"-class taxonomy" if args.grain != "pooled"
                 else "Wide2 analysis — identity vs class norm vs style")
        preamble = [
            f"Grain: **{args.grain}** "
            f"({', '.join(GRAINS[args.grain])}).",
            "",
            "Reproduce with:",
            "",
            "```",
            f"python tools/analyze_wide.py --wide2 --grain {args.grain}"
            + (f" --compare --perm {args.perm} --seed {args.seed}"
               if args.compare else ""),
            "```",
            "",
        ]
        if ungrouped:
            from phene_type.fonts import MEASURE_ONLY
            preamble += [f"Faces outside the taxonomy and therefore outside "
                         f"these statistics: "
                         f"{', '.join(MEASURE_ONLY if k in MEASURE_ONLY_KEYS else FACE_IDS.get(k, k) for k in ungrouped)}"
                         f".", ""]
        body = render(rows, pop, blob, grain=args.grain, title=title,
                      preamble=preamble)
        cmp_blob = None
        if args.compare:
            cmp_blob = grain_compare(n_perm=args.perm, seed=args.seed)
            marker = "## How to read the table"
            section = render_compare(cmp_blob)
            body = body.replace(marker, section + "\n" + marker, 1)
        open(args.out, "w").write(body)
        json.dump(rows, open(args.verdicts_out or default_verdicts, "w"),
                  indent=1)
        counts = {v: sum(1 for r in rows if r["verdict"] == v)
                  for v in ("INVARIANT", "BANDED", "FREE")}
        print(f"{len(pop)} fonts, {len(rows)} properties "
              f"at {args.grain} grain: {counts}")
        print(f"wrote {args.out} and "
              f"{args.verdicts_out or default_verdicts}")
        if cmp_blob is not None:
            cmp_path = os.path.join(WIDE, "split-vs-pooled-wide2.json")
            json.dump(cmp_blob, open(cmp_path, "w"), indent=1)
            print(f"wrote {cmp_path}: "
                  f"{len(cmp_blob['collapsed_requalified_at_split'])} of "
                  f"{len(cmp_blob['collapsed_rows'])} collapsed rows "
                  f"re-qualify at split grain")
        return 0

    blob = json.load(open(args.metrics))
    rows, pop = analyse(blob, grain=args.grain)
    open(args.out, "w").write(render(rows, pop, blob, grain=args.grain))
    json.dump(rows, open(args.verdicts_out
                         or os.path.join(WIDE, "verdicts-46.json"), "w"),
              indent=1)
    counts = {v: sum(1 for r in rows if r["verdict"] == v)
              for v in ("INVARIANT", "BANDED", "FREE")}
    print(f"{len(pop)} fonts, {len(rows)} properties: {counts}")
    print("contradictions:",
          sum(1 for r in rows if "CONTRADICTS-3FONT" in r["flags"]),
          " serif-breaks:",
          sum(1 for r in rows if "SERIF-BREAKS-SANS-INVARIANT" in r["flags"]))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
