#!/usr/bin/env python3
"""Official probe: the at sign.

What this probe is for
----------------------
The at sign is a small single-storey a with a stroke that leaves its stem's
foot and sweeps round it: down, out to the left, over the top and down the
right side, where it ends.  The project decided (2026-09-15) that
it ships a common default plus a tagged alternate, under the rule
(``docs/PLAN.md``) that no character ships with an unmeasured value.
This probe first says which form the population draws -- whether the sweep
ends at the right side or carries on under the bowl -- and then measures
the default form's every placement over the same 72-face bound population
every other probe reads, before the description is written.

What is measured, and why each row exists
-----------------------------------------
* **the form**: ``at_side_ending_share`` is 1 on a face whose sweep ends at
  the side (no ink under the inner bowl between the bowl's bottom and the
  sweep's bottom) and 0 on one whose sweep carries on under it, so its mean
  is the population's share of the side-ending form, which the default
  follows.  The under-sweeping faces are too few for any row of their own
  to land, and that form states a magnitude the default does not (where the
  tail ends), so it is not shipped.
* **the box**: ``at_ink_width_over_cap_height``, ``at_top_`` and
  ``at_foot_over_cap_height`` -- the sweep's ink top and bottom.
* **the inner bowl and stem**, read on the CENTRELINE around the inner
  counter: the bowl's left wall (``at_bowl_left_h_over_ink_width``) at the
  counter's own centre height (``at_bowl_left_v_over_cap_height``), its top
  and bottom walls (``at_bowl_top_v_``/``_bottom_v_over_cap_height``), the
  column its top wall crests at (``at_bowl_crown_h_over_ink_width``), and
  the stem, the counter's right wall (``at_stem_h_over_ink_width``) with
  its ink top (``at_stem_top_over_cap_height``), and where the bowl's top
  wall meets the stem (``at_bowl_attach_top_v_over_cap_height``, the wall's
  centreline just left of the stem).  The bowl's bottom wall runs into the
  stem's foot, which is the bowl's bottom, where the sweep leaves it: no
  row of its own.
* **the sweep's four extremes**, on the centreline: where its left wall is
  leftmost (``at_sweep_left_v_over_cap_height``), its right wall rightmost
  (``at_sweep_right_v_over_cap_height``), its top wall highest
  (``at_sweep_top_h_over_ink_width``) and its bottom wall lowest
  (``at_sweep_bottom_h_over_ink_width``).  The other coordinate of each is
  the ink box's own edge.
* **the tail**: where the sweep's free end is, read from the glyph's
  SKELETON (``tools/skeleton.py``) and not from its ink: the lowest free
  end of the thinned ridge is the tail's tip, its column across the width
  (``at_tail_tip_h_over_ink_width``) and its height
  (``at_tail_tip_v_over_cap_height``).  The two rows the first recipe
  published, ``at_tail_v_over_cap_height`` and ``at_tail_h_over_ink_width``,
  are WITHDRAWN: a scanline near the ink's bottom catches the ring's own
  wall on most faces rather than the tail, so they published 0.946 of the
  width where the skeleton reads 0.754, and a tail drawn at 0.946 lands ON
  the ring and seals the counter the population leaves open.
* **the strokes**: ``at_free_end_count`` and ``at_meeting_count``, the free
  ends and the three-or-more-branch meetings of that same skeleton, counted
  by crossing number.  They are the evidence that the description's topology
  -- the inner a's stem carried on as the ring, ending at the stem's top and
  the tail's tip, meeting the bowl twice -- is the population's; nothing had
  ever measured what ``corpus/identity.yaml`` asserts by hand.
* **the weights**: ``at_sweep_wall_over_lc_stem`` and
  ``at_bowl_wall_over_lc_stem``, the two strokes over the lowercase stem;
  the answer to the roles that draw them, consumed by nothing.

Pre-registration
----------------
``METHOD`` is the pre-registration document, written before the official
run; ``DOMAINS`` types every landed row and ``EXPECTED`` is the
reproduction guard's table over the replication set (one medoid per style
class, addressed by ROLE and never by face name).

    python tools/measure_at.py --check   # reproduction guard
    python tools/measure_at.py           # -> at.json

The rows this probe produces reach ``verdicts.json`` through
``tools/regenerate_evidence.py``, which regenerates that artifact whole from
every probe's ``official_run()``.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import probe                                          # noqa: E402
import measure_wide as mw                             # noqa: E402
import skeleton                                       # noqa: E402
from collections import deque

import numpy as np

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: how many scanlines and columns the extreme searches take.
STEPS = 240

METHOD: Dict[str, str] = {
    "conventions": (
        "Reference geometry is measure_wide.WideProfile's: the ink bounding "
        "box comes from the ORIGINAL outline (a BoundsPen on the uncleaned "
        "glyph) and the scanlines and flattened contours run from the same "
        "cached geometry every other probe reads.  Every quantity is a "
        "within-font ratio -- a length over the face's own cap height or "
        "lowercase stem, or a position over the mark's own ink width.  "
        "Vertical positions are font-unit heights above the BASELINE over "
        "cap height, signed.  A face that does not draw the at sign, draws "
        "it with an empty outline, or draws no inner counter is absent from "
        "every row."),
    "the inner counter": (
        "the flattened contour whose box lies inside another contour's box "
        "is a counter; the largest such box is the inner bowl's counter, and "
        "every inner reading is taken about it."),
    "the form": (
        "a horizontal scanline halfway between the counter's bottom and the "
        "ink bottom, read within the counter's own h span: a run there is "
        "the sweep carrying on under the bowl.  `at_side_ending_share` is 1 "
        "when no run is read and 0 otherwise."),
    "the inner bowl and stem": (
        "on the scanline at the counter's v centre, the nearest run left of "
        "the counter's centre is the bowl's left wall and the nearest run "
        "right of it is the stem; their midpoints over the ink width from the left "
        "edge are `at_bowl_left_h_` and `at_stem_h_over_ink_width`, and the "
        "stem run's width over the lowercase stem is `at_bowl_wall_over_lc_"
        "stem`; that scanline's own height over cap is `at_bowl_left_v_over_"
        "cap_height`, the height the bowl's left extreme is stated at.  On the column at the counter's h centre the nearest run "
        "below the counter's centre and the nearest run above it give "
        "`at_bowl_bottom_v_` and `at_bowl_top_v_over_cap_height` as their "
        "midpoints over cap.  Over 240 columns across the counter's h span "
        "the column whose nearest run above the counter's centre reaches "
        "highest is `at_bowl_crown_h_over_ink_width`.  On the stem's column the run "
        "containing the counter's v centre gives its top as "
        "`at_stem_top_over_cap_height`.  On the column 0.05 of the counter's "
        "width left of its right edge, the counter's own top -- the start of "
        "the nearest run above its centre -- moved up by half the bowl's "
        "top wall (the run above the counter on its centre column), gives "
        "`at_bowl_attach_top_v_over_cap_height`: the top wall's centreline "
        "where it meets the stem.  Read at the counter's edge, not the "
        "run's middle, because the wall there runs into the stem on many "
        "faces.  The bottom wall is not read the same way: the counter's "
        "bottom-right corner sits below the belly on most faces, where the "
        "wall slopes down into the stem's foot, which is a corner and not a "
        "place an arc passes through."),
    "the sweep": (
        "over 240 scanlines across the ink height, the scanline whose "
        "leftmost run starts furthest left gives `at_sweep_left_v_over_cap_"
        "height` as its own height, and the one whose rightmost run ends "
        "furthest right `at_sweep_right_v_over_cap_height`; over 240 columns "
        "across the ink width, the column whose topmost run reaches highest "
        "gives `at_sweep_top_h_over_ink_width` and the one whose bottom run "
        "reaches lowest `at_sweep_bottom_h_over_ink_width`.  The leftmost "
        "run on the left extreme's scanline has its width over the lowercase "
        "stem as `at_sweep_wall_over_lc_stem`."),
    "the tail": (
        "the sweep's free end is read from the glyph's SKELETON "
        "(`tools/skeleton.py`): the shape is thinned to a one-pixel ridge "
        "and the LOWEST free end of that ridge is the tail's tip.  Its "
        "column over the ink width is `at_tail_tip_h_over_ink_width` and "
        "its height over cap `at_tail_tip_v_over_cap_height`.  Read on "
        "every face that draws the mark.  The ink cannot give this "
        "reading: a scanline near the bottom of the ink catches the "
        "ring's own wall on most faces, not the tail, which is what the "
        "first recipe did -- it published 0.946 of the width where the "
        "skeleton reads 0.754, and a tail placed at 0.946 lands ON the "
        "ring and seals the counter the population leaves open.  The two "
        "rows it published (`at_tail_v_over_cap_height` and "
        "`at_tail_h_over_ink_width`) are WITHDRAWN and named here rather "
        "than deleted."),
    "the strokes": (
        "the same skeleton says how many strokes the mark has and where "
        "they meet, which `corpus/identity.yaml` asserts by hand for "
        "every character and nothing has ever measured.  "
        "`at_free_end_count` is the number of free ends the ridge carries "
        "and `at_meeting_count` the number of places three or more "
        "branches meet, each counted by CROSSING NUMBER so a diagonal "
        "staircase is not mistaken for a meeting.  They are the evidence "
        "that the description's own topology is the population's: the at "
        "sign is the inner a's stem carried on as the ring, so its ends "
        "are the stem's top and the tail's tip and its meetings are the "
        "bowl's two."),
    "the attachments": (
        "PRE-REGISTERED on 2026-09-22, the probe's second amendment, after "
        "the character had shipped: WHERE the bowl's two meetings stand.  "
        "On a face whose skeleton carries exactly two meetings, the higher "
        "is where the bowl leaves the stem and the lower is where it "
        "rejoins it, and their heights over cap are "
        "`at_attach_top_skeleton_v_over_cap_height` and "
        "`at_attach_foot_skeleton_v_over_cap_height`.  A face with any "
        "other count is absent from both rows -- twelve faces read one "
        "meeting, their stem's top merging into the bowl, and three read "
        "three.  Only the heights land: a medial-axis fork stands off the "
        "stem's axis along the junction's bisector, so its column is the "
        "junction's geometry and not the stem's, whose column "
        "`at_stem_h_over_ink_width` already states.  These are the "
        "centreline rows the ink twins could not be: "
        "`at_bowl_attach_top_v_over_cap_height` reads the top wall a "
        "twentieth of the counter from the stem, in the fillet, and the "
        "stem's foot was placed at the bowl's FLOOR, which is where the "
        "floor is and not where the bowl branches -- the same reading, one "
        "letter over, that `bowl.attach_inset` was seeded without."),
    "the bowl's extremes": (
        "PRE-REGISTERED on 2026-09-22 with the attachments, before the run: "
        "WHERE the inner bowl's floor is lowest and its left wall leftmost, "
        "on the centreline.  The bowl's three waypoints were read at the "
        "counter's centre lines -- the top and bottom walls on its centre "
        "column, the left wall at its centre height -- and a bowl drawn "
        "through those is a rectangle with rounded corners, because a "
        "leaning oval's floor sits right of its crown and its left extreme "
        "sits low.  Over the counter's own h span, the run below the "
        "counter's centre at each column, required to line the counter "
        "(its top edge within one lowercase stem of the counter box's "
        "bottom, which keeps the outer sweep out at the columns where the "
        "bowl has closed), gives the floor: the column and height of the "
        "lowest run midpoint are `at_bowl_floor_h_over_ink_width` and "
        "`at_bowl_floor_v_over_cap_height`.  Over the counter's v span, the "
        "run left of the counter's centre at each scanline, required to "
        "line the counter the same way, gives the left wall: the leftmost "
        "run midpoint's column and height are "
        "`at_bowl_left_extreme_h_over_ink_width` and "
        "`at_bowl_left_extreme_v_over_cap_height`.  The centre-line rows "
        "stay as evidence of the walls at those lines; the waypoints take "
        "the extremes, which is what a waypoint on an arc IS."),
    "the turn": (
        "PRE-REGISTERED on 2026-09-22, after the attachments and the extremes "
        "had run and before this one: WHERE the sweep bottoms out below the "
        "inner a's foot.  Our build draws a corner where the stem hands "
        "over to the sweep, and the population has none: the stroke keeps "
        "descending past the bowl's foot junction, turns, and rises into the "
        "ring.  On a face whose skeleton carries exactly two meetings, the "
        "ridge is walked from the LOWER meeting (the foot) outward, never "
        "entering the upper meeting's cluster, to the ridge pixel farthest "
        "right (the ring's right extreme); the lowest pixel on that walk's "
        "path back to the foot is the turn, its column and height over cap "
        "`at_sweep_turn_h_over_ink_width` and `at_sweep_turn_v_over_cap_"
        "height`.  Faces with any other meeting count are absent, as for the "
        "attachments.  The turn is an EXTREME of the sweep -- the place its "
        "tangent is horizontal -- and it is placed as the sweep's first "
        "waypoint; the sweep leaves the foot junction along the stem's own "
        "tangent, which is a declaration and not a magnitude."),
    "refusal": (
        "PRE-REGISTERED: a row whose reading the population does not settle "
        "-- fewer than the analyser's minimum n, or a verdict the kind its "
        "consumer needs cannot take -- holds its character back.  The "
        "character is not shipped on a value nothing measured."),
    "verdicts": (
        "tools/analyze_wide.py::analyse, run unmodified at the probe base's "
        "defaults: grain 'class', the tolerance ladder by domain."),
}

LANDED: Tuple[str, ...] = (
    "at_side_ending_share",
    "at_ink_width_over_cap_height",
    "at_top_over_cap_height",
    "at_foot_over_cap_height",
    "at_bowl_left_h_over_ink_width",
    "at_bowl_left_v_over_cap_height",
    "at_bowl_top_v_over_cap_height",
    "at_bowl_bottom_v_over_cap_height",
    "at_bowl_crown_h_over_ink_width",
    "at_stem_h_over_ink_width",
    "at_stem_top_over_cap_height",
    "at_bowl_attach_top_v_over_cap_height",
    "at_sweep_left_v_over_cap_height",
    "at_sweep_right_v_over_cap_height",
    "at_sweep_top_h_over_ink_width",
    "at_sweep_bottom_h_over_ink_width",
    "at_tail_tip_h_over_ink_width",
    "at_tail_tip_v_over_cap_height",
    "at_free_end_count",
    "at_meeting_count",
    "at_sweep_wall_over_lc_stem",
    "at_bowl_wall_over_lc_stem",
    "at_attach_top_skeleton_v_over_cap_height",
    "at_attach_foot_skeleton_v_over_cap_height",
    "at_bowl_floor_h_over_ink_width",
    "at_bowl_floor_v_over_cap_height",
    "at_bowl_left_extreme_h_over_ink_width",
    "at_bowl_left_extreme_v_over_cap_height",
    "at_sweep_turn_h_over_ink_width",
    "at_sweep_turn_v_over_cap_height",
)

_TYPING: Dict[str, Tuple[str, str, str, str, str]] = {
    "at_side_ending_share": (
        "ratio", "ink", "none", "none (a share)",
        "1 on a face whose sweep ends at the right side, 0 on one whose "
        "sweep carries on under the bowl: the population's share of the "
        "side-ending form, which the default follows"),
    "at_ink_width_over_cap_height": (
        "ink-width", "ink", "h", "cap height", "the at sign's ink width"),
    "at_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the at sign's ink top: the sweep's"),
    "at_foot_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the at sign's ink bottom: the sweep's"),
    "at_bowl_left_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width", "the inner bowl's left wall on the centreline"),
    "at_bowl_left_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the inner counter's centre height: where the bowl's left extreme is read"),
    "at_bowl_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the inner bowl's top wall on the centreline"),
    "at_bowl_bottom_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the inner bowl's bottom wall on the centreline: the stem's foot, where the sweep leaves it"),
    "at_bowl_crown_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width", "where the inner bowl's top wall crests"),
    "at_stem_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width", "the inner stem on the centreline"),
    "at_stem_top_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the inner stem's ink top"),
    "at_bowl_attach_top_v_over_cap_height": (
        "v-position", "ink", "v", "cap height", "where the inner bowl's top wall meets the stem, on the centreline"),
    "at_sweep_left_v_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the height at which the sweep is leftmost"),
    "at_sweep_right_v_over_cap_height": (
        "v-position", "ink", "v", "cap height", "the height at which the sweep is rightmost"),
    "at_sweep_top_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width", "where across the width the sweep is highest"),
    "at_sweep_bottom_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width", "where across the width the sweep is lowest"),
    "at_tail_tip_h_over_ink_width": (
        "h-position", "ink", "h", "own ink width",
        "the tail's tip, the lowest free end of the glyph's skeleton"),
    "at_tail_tip_v_over_cap_height": (
        "v-position", "ink", "v", "cap height",
        "the height of that same tip"),
    "at_free_end_count": (
        "count", "ink", "none", "none (a count)",
        "how many free ends the skeleton carries: the evidence that the "
        "description's topology is the population's"),
    "at_meeting_count": (
        "count", "ink", "none", "none (a count)",
        "how many places three or more branches meet on the skeleton"),
    "at_sweep_wall_over_lc_stem": (
        "ratio", "ink", "none", "the lowercase stem",
        "the sweep's stroke over the lowercase stem: the answer to the role that draws it; consumed by nothing"),
    "at_bowl_wall_over_lc_stem": (
        "ratio", "ink", "none", "the lowercase stem",
        "the inner stem's stroke over the lowercase stem: the answer to the role that draws it; consumed by nothing"),
    "at_attach_top_skeleton_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "where the inner bowl LEAVES the stem: the higher of the skeleton's two "
        "meetings, the branch point the ink-fillet twin at_bowl_attach_top_v_ "
        "over_cap_height reads a twentieth of the counter from the stem"),
    "at_attach_foot_skeleton_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "where the inner bowl REJOINS the stem: the lower of the skeleton's two "
        "meetings, above the bowl's floor -- the stem runs on below it into "
        "the sweep"),
    "at_bowl_floor_h_over_ink_width": (
        "h-position", "centreline", "h", "own ink width",
        "the column at which the inner bowl's floor is lowest, on the centreline: "
        "right of the crown's column on a leaning bowl"),
    "at_bowl_floor_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "the height of that lowest point"),
    "at_bowl_left_extreme_h_over_ink_width": (
        "h-position", "centreline", "h", "own ink width",
        "the inner bowl's left wall where it is leftmost, on the centreline"),
    "at_bowl_left_extreme_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "the height at which the left wall is leftmost: below the counter's "
        "centre on a leaning bowl"),
    "at_sweep_turn_h_over_ink_width": (
        "h-position", "centreline", "h", "own ink width",
        "where the sweep bottoms out below the inner a's foot, on the skeleton "
        "ridge from the foot's meeting to the ring's right extreme: the turn "
        "the stroke makes from descending the stem to rising into the ring"),
    "at_sweep_turn_v_over_cap_height": (
        "v-position", "centreline", "v", "cap height",
        "the height of that turn, below the foot's meeting on every face"),
}

DOMAINS: Dict[str, Dict[str, object]] = {
    name: {"axis": axis, "cross_subject": False, "domain": domain, "note": note,
           "reference": reference, "space": space, "subject": "at"}
    for name, (domain, space, axis, reference, note) in _TYPING.items()
}

#: the reproduction guard's table: this module's own `measure_face` over the
#: replication set, addressed by ROLE.  Filled from the first run of this
#: code over that set; it can only change if this code changes, or if the
#: population's own selection rule answers differently.
EXPECTED: Dict[str, Dict[str, float]] = {'at_attach_foot_skeleton_v_over_cap_height': {'geometric-representative': 0.26282,
                                               'grotesque-representative': 0.194174,
                                               'serif-representative': 0.226841},
 'at_attach_top_skeleton_v_over_cap_height': {'geometric-representative': 0.573227,
                                              'grotesque-representative': 0.538631,
                                              'serif-representative': 0.607985},
 'at_bowl_attach_top_v_over_cap_height': {'geometric-representative': 0.600235,
                                          'grotesque-representative': 0.535018,
                                          'humanist-representative': 0.618578,
                                          'serif-representative': 0.943316},
 'at_bowl_bottom_v_over_cap_height': {'geometric-representative': 0.153113,
                                      'grotesque-representative': 0.076272,
                                      'humanist-representative': 0.186192,
                                      'serif-representative': 0.129024},
 'at_bowl_crown_h_over_ink_width': {'geometric-representative': 0.299687,
                                    'grotesque-representative': 0.485883,
                                    'humanist-representative': 0.363316,
                                    'serif-representative': 0.631712},
 'at_bowl_floor_h_over_ink_width': {'geometric-representative': 0.452747,
                                    'grotesque-representative': 0.483355,
                                    'humanist-representative': 0.43429,
                                    'serif-representative': 0.69068},
 'at_bowl_floor_v_over_cap_height': {'geometric-representative': 0.151258,
                                     'grotesque-representative': 0.076187,
                                     'humanist-representative': 0.172767,
                                     'serif-representative': 0.115233},
 'at_bowl_left_extreme_h_over_ink_width': {'geometric-representative': 0.257918,
                                           'grotesque-representative': 0.292683,
                                           'humanist-representative': 0.307309,
                                           'serif-representative': 0.097602},
 'at_bowl_left_extreme_v_over_cap_height': {'geometric-representative': 0.367667,
                                            'grotesque-representative': 0.362051,
                                            'humanist-representative': 0.322684,
                                            'serif-representative': 0.602649},
 'at_bowl_left_h_over_ink_width': {'geometric-representative': 0.260763,
                                   'grotesque-representative': 0.292807,
                                   'humanist-representative': 0.316743,
                                   'serif-representative': 0.310658},
 'at_bowl_left_v_over_cap_height': {'geometric-representative': 0.41994,
                                    'grotesque-representative': 0.35,
                                    'humanist-representative': 0.39672,
                                    'serif-representative': 0.391045},
 'at_bowl_top_v_over_cap_height': {'geometric-representative': 0.685751,
                                   'grotesque-representative': 0.623143,
                                   'humanist-representative': 0.603326,
                                   'serif-representative': 0.644812},
 'at_bowl_wall_over_lc_stem': {'geometric-representative': 0.747853,
                               'grotesque-representative': 0.845755,
                               'humanist-representative': 0.750411,
                               'serif-representative': 0.79537},
 'at_foot_over_cap_height': {'geometric-representative': -0.151057,
                             'grotesque-representative': -0.265101,
                             'humanist-representative': -0.166783,
                             'serif-representative': -0.231343},
 'at_free_end_count': {'geometric-representative': 2.0,
                       'grotesque-representative': 2.0,
                       'humanist-representative': 1.0,
                       'serif-representative': 2.0},
 'at_ink_width_over_cap_height': {'geometric-representative': 1.148036,
                                  'grotesque-representative': 1.163758,
                                  'humanist-representative': 1.0321,
                                  'serif-representative': 1.137313},
 'at_meeting_count': {'geometric-representative': 2.0,
                      'grotesque-representative': 2.0,
                      'humanist-representative': 1.0,
                      'serif-representative': 2.0},
 'at_side_ending_share': {'geometric-representative': 1.0,
                          'grotesque-representative': 1.0,
                          'humanist-representative': 1.0,
                          'serif-representative': 1.0},
 'at_stem_h_over_ink_width': {'geometric-representative': 0.702744,
                              'grotesque-representative': 0.684476,
                              'humanist-representative': 0.644128,
                              'serif-representative': 0.642902},
 'at_stem_top_over_cap_height': {'geometric-representative': 0.719033,
                                 'grotesque-representative': 0.657718,
                                 'humanist-representative': 0.657824,
                                 'serif-representative': 0.680164},
 'at_sweep_bottom_h_over_ink_width': {'geometric-representative': 0.452083,
                                      'grotesque-representative': 0.53125,
                                      'humanist-representative': 0.552083,
                                      'serif-representative': 0.46875},
 'at_sweep_left_v_over_cap_height': {'geometric-representative': 0.360461,
                                     'grotesque-representative': 0.352563,
                                     'humanist-representative': 0.397758,
                                     'serif-representative': 0.303374},
 'at_sweep_right_v_over_cap_height': {'geometric-representative': 0.479418,
                                      'grotesque-representative': 0.429451,
                                      'humanist-representative': 0.481394,
                                      'serif-representative': 0.485836},
 'at_sweep_top_h_over_ink_width': {'geometric-representative': 0.552083,
                                   'grotesque-representative': 0.51875,
                                   'humanist-representative': 0.522917,
                                   'serif-representative': 0.564583},
 'at_sweep_turn_h_over_ink_width': {'geometric-representative': 0.743333,
                                    'grotesque-representative': 0.81338,
                                    'serif-representative': 0.718861},
 'at_sweep_turn_v_over_cap_height': {'geometric-representative': 0.151686,
                                     'grotesque-representative': 0.079356,
                                     'serif-representative': 0.117363},
 'at_sweep_wall_over_lc_stem': {'geometric-representative': 0.493334,
                                'grotesque-representative': 0.927836,
                                'humanist-representative': 0.733902,
                                'serif-representative': 0.723207},
 'at_tail_tip_h_over_ink_width': {'geometric-representative': 0.723333,
                                  'grotesque-representative': 0.735915,
                                  'humanist-representative': 0.863309,
                                  'serif-representative': 0.676157},
 'at_tail_tip_v_over_cap_height': {'geometric-representative': -0.013098,
                                   'grotesque-representative': -0.125678,
                                   'humanist-representative': -0.032966,
                                   'serif-representative': -0.142139},
 'at_top_over_cap_height': {'geometric-representative': 0.990937,
                            'grotesque-representative': 0.965101,
                            'humanist-representative': 0.94836,
                            'serif-representative': 0.985075}}


def _mid(run) -> float:
    return (run[0] + run[1]) / 2.0


def _contour_box(contour):
    xs = [p[0] for p in contour]
    ys = [p[1] for p in contour]
    return min(xs), min(ys), max(xs), max(ys)


def _inner_counter(gg):
    boxes = [_contour_box(c) for c in gg.contours]
    inner = [b for i, b in enumerate(boxes)
             if any(j != i and o[0] <= b[0] and o[1] <= b[1] and o[2] >= b[2] and o[3] >= b[3]
                    for j, o in enumerate(boxes))]
    if not inner:
        return None
    return max(inner, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))


def measure_face(profile) -> Dict[str, float]:
    """One face's readings, ``{measure: value}``."""
    out: Dict[str, float] = {}
    cap, lcs = profile.cap, profile.lc_stem
    gg = profile.g("@")
    if not cap or gg is None or gg.bounds is None:
        return out
    x0, y0, x1, y1 = gg.bounds
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        return out
    counter = _inner_counter(gg)
    if counter is None:
        return out
    cl, cb, cr, ct = counter
    ccx, ccy = (cl + cr) / 2.0, (cb + ct) / 2.0

    under = [r for r in gg.h_runs((cb + y0) / 2.0) if r[1] > cl and r[0] < cr]
    side_ending = not under
    out["at_side_ending_share"] = 1.0 if side_ending else 0.0
    out["at_ink_width_over_cap_height"] = round(width / cap, 6)
    out["at_top_over_cap_height"] = round(y1 / cap, 6)
    out["at_foot_over_cap_height"] = round(y0 / cap, 6)

    # -- the inner bowl and stem --------------------------------------------
    runs = gg.h_runs(ccy)
    left_wall = max((r for r in runs if r[1] <= ccx), key=lambda r: r[1], default=None)
    stem = min((r for r in runs if r[0] >= ccx), key=lambda r: r[0], default=None)
    if left_wall is not None:
        out["at_bowl_left_h_over_ink_width"] = round((_mid(left_wall) - x0) / width, 6)
        out["at_bowl_left_v_over_cap_height"] = round(ccy / cap, 6)
    if stem is not None:
        out["at_stem_h_over_ink_width"] = round((_mid(stem) - x0) / width, 6)
        if lcs:
            out["at_bowl_wall_over_lc_stem"] = round((stem[1] - stem[0]) / lcs, 6)
        column = gg.v_runs(_mid(stem))
        holding = [r for r in column if r[0] <= ccy <= r[1]]
        if holding:
            out["at_stem_top_over_cap_height"] = round(holding[0][1] / cap, 6)
    column = gg.v_runs(ccx)
    below = max((r for r in column if r[1] <= ccy), key=lambda r: r[1], default=None)
    above = min((r for r in column if r[0] >= ccy), key=lambda r: r[0], default=None)
    if below is not None:
        out["at_bowl_bottom_v_over_cap_height"] = round(_mid(below) / cap, 6)
    if above is not None:
        out["at_bowl_top_v_over_cap_height"] = round(_mid(above) / cap, 6)
    near_stem = gg.v_runs(cr - 0.05 * (cr - cl))
    attach_above = min((r for r in near_stem if r[0] >= ccy), key=lambda r: r[0], default=None)
    if attach_above is not None and above is not None:
        out["at_bowl_attach_top_v_over_cap_height"] = round(
            (attach_above[0] + (above[1] - above[0]) / 2.0) / cap, 6)
    # -- the bowl's extremes (METHOD, "the bowl's extremes") ---------------
    floor: Optional[Tuple[float, float]] = None
    for i in range(STEPS):
        x = cl + (cr - cl) * (i + 0.5) / STEPS
        under = max((r for r in gg.v_runs(x) if r[1] <= ccy), key=lambda r: r[1], default=None)
        if under is not None and lcs and under[1] >= cb - lcs and (
                floor is None or _mid(under) < floor[0]):
            floor = (_mid(under), x)
    if floor is not None:
        out["at_bowl_floor_h_over_ink_width"] = round((floor[1] - x0) / width, 6)
        out["at_bowl_floor_v_over_cap_height"] = round(floor[0] / cap, 6)
    leftmost: Optional[Tuple[float, float]] = None
    for i in range(STEPS):
        y = cb + (ct - cb) * (i + 0.5) / STEPS
        wall = max((r for r in gg.h_runs(y) if r[1] <= ccx), key=lambda r: r[1], default=None)
        if wall is not None and lcs and wall[1] >= cl - lcs and (
                leftmost is None or _mid(wall) < leftmost[0]):
            leftmost = (_mid(wall), y)
    if leftmost is not None:
        out["at_bowl_left_extreme_h_over_ink_width"] = round((leftmost[0] - x0) / width, 6)
        out["at_bowl_left_extreme_v_over_cap_height"] = round(leftmost[1] / cap, 6)
    crown: Optional[Tuple[float, float]] = None
    for i in range(STEPS):
        x = cl + (cr - cl) * (i + 0.5) / STEPS
        over = min((r for r in gg.v_runs(x) if r[0] >= ccy), key=lambda r: r[0], default=None)
        if over is not None and (crown is None or over[1] > crown[0]):
            crown = (over[1], x)
    if crown is not None:
        out["at_bowl_crown_h_over_ink_width"] = round((crown[1] - x0) / width, 6)

    # -- the sweep's extremes -----------------------------------------------
    left_v = right_v = None
    left_run = right_run = None
    for i in range(STEPS):
        y = y0 + height * (i + 0.5) / STEPS
        runs = gg.h_runs(y)
        if not runs:
            continue
        if left_v is None or runs[0][0] < left_v[0]:
            left_v = (runs[0][0], y)
            left_run = runs[0]
        if right_v is None or runs[-1][1] > right_v[0]:
            right_v = (runs[-1][1], y)
            right_run = runs[-1]
    top_h = bottom_h = None
    for i in range(STEPS):
        x = x0 + width * (i + 0.5) / STEPS
        column = gg.v_runs(x)
        if not column:
            continue
        if top_h is None or column[-1][1] > top_h[0]:
            top_h = (column[-1][1], x)
        if bottom_h is None or column[0][0] < bottom_h[0]:
            bottom_h = (column[0][0], x)
    if left_v is not None:
        out["at_sweep_left_v_over_cap_height"] = round(left_v[1] / cap, 6)
        if lcs and left_run is not None:
            out["at_sweep_wall_over_lc_stem"] = round((left_run[1] - left_run[0]) / lcs, 6)
    if right_v is not None:
        out["at_sweep_right_v_over_cap_height"] = round(right_v[1] / cap, 6)
    if top_h is not None:
        out["at_sweep_top_h_over_ink_width"] = round((top_h[1] - x0) / width, 6)
    if bottom_h is not None:
        out["at_sweep_bottom_h_over_ink_width"] = round((bottom_h[1] - x0) / width, 6)

    # -- the tail, and the strokes -------------------------------------------
    graph = skeleton.read(gg)
    ends, meetings = graph["ends"], graph["meetings"]
    out["at_free_end_count"] = len(ends)
    out["at_meeting_count"] = len(meetings)
    if len(meetings) == 2:
        (_, low_v), (_, high_v) = sorted(meetings, key=lambda m: m[1])
        out["at_attach_top_skeleton_v_over_cap_height"] = round(
            float(y0 + high_v * height) / cap, 6)
        out["at_attach_foot_skeleton_v_over_cap_height"] = round(
            float(y0 + low_v * height) / cap, 6)
        # -- the turn (METHOD, "the turn"): the ridge from the foot outward --
        skel = graph["skeleton"]
        rows, cols = skel.shape
        clusters = sorted(skeleton.cluster(skeleton.topology(skel)[1], 15),
                          key=lambda m: -m[0])            # lower meeting first
        foot, upper = clusters[0], clusters[1]
        on = set(map(tuple, np.argwhere(skel)))
        near = lambda p, m: (p[0] - m[0]) ** 2 + (p[1] - m[1]) ** 2 <= 15 * 15
        parent = {p: None for p in on if near(p, foot)}
        block = {p for p in on if near(p, upper)}
        queue = deque(parent)
        while queue:
            r, c = queue.popleft()
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    n = (r + dr, c + dc)
                    if n in on and n not in parent and n not in block:
                        parent[n] = (r, c)
                        queue.append(n)
        rightmost = max(parent, key=lambda p: p[1])
        path, p = [], rightmost
        while p is not None:
            path.append(p)
            p = parent[p]
        low = max(path, key=lambda p: p[0])
        out["at_sweep_turn_h_over_ink_width"] = round(low[1] / cols, 6)
        out["at_sweep_turn_v_over_cap_height"] = round(
            float(y0 + (1.0 - low[0] / rows) * height) / cap, 6)
    if ends:
        tip_h, tip_v = min(ends, key=lambda e: e[1])
        out["at_tail_tip_h_over_ink_width"] = round(float(tip_h), 6)
        out["at_tail_tip_v_over_cap_height"] = round(
            float(y0 + tip_v * height) / cap, 6)
    return {k: v for k, v in out.items() if v == v}


class At(probe.Probe):
    """The at sign."""

    module = "measure_at"
    batch = "at"
    out = "at.json"
    landed = LANDED
    order = "landed"
    #: `argmin` / `argmax` are the LABELS of the faces at a row's extremes,
    #: and no landed row may carry a face name (`tests/test_face_names.py`;
    #: a kept pair writes neutral ids).  Nothing reads them: a row's own
    #: `min` and `max` are the numbers.
    no_face_names = True
    method = METHOD
    domains = DOMAINS
    expected = EXPECTED
    round_note = ("the at sign: which form the population draws, and where its "
                  "inner bowl, its stem, its sweep's four extremes and its tail stand")
    population_note = probe.LEDGER_NOTE

    measure_face = staticmethod(measure_face)

    def profile(self, label, klass, path, family):
        """The plainer wide profile: this probe reads boxes and scanlines."""
        return mw.WideProfile(path, label, klass, family)

    def on_face(self, label, klass, face, row):
        print(f"  {label:26s} {klass:10s} {len(row):2d} readings", flush=True)


PROBE = At()
probe.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
