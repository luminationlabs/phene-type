#!/usr/bin/env python3
"""Generate the shipped genomes from the population.

A shipped genome is generated from the population, with an override allowed
only when it names the row and the reason, and lint counts every override.

The input is a **source spec**, ``genomes/sources/<name>.yaml``: the style
class whose population means fill every class-scoped table, the renderer
plugin, the alternate tags the genome asserts, and its overrides.  The
output is the genome file exactly as today's loader reads it -- no new key,
no schema edit, no version bump -- with the derivation of every dial written
into the file as a comment.

    python tools/generate_genomes.py --check     # regeneration is the identity
    python tools/generate_genomes.py --write     # rewrite the tracked genomes
    python tools/generate_genomes.py --diff      # what would change, per dial

**Why a separate source file and not a ``generate:`` block inside the genome.**
Three reasons, and the first is decisive: the brief is that the output is the
full genome file *as today's loader reads it*, and a ``generate:`` key would
have to be added to ``load_genome``'s allowlist -- a schema edit in service of
bookkeeping.  Second, input and output in one file cannot be compared
byte-for-byte: ``--check`` would have to parse the artifact to find the part of
it that is not the artifact.  Third, the two are different things.  The source
is *intent* -- which class, which renderer, which tags, and what this genome
refuses to take from the population and why -- and it is short enough to read
in one screen; the genome is that intent *expanded* against a population, and
it is 400 lines of numbers.  Keeping them apart is what lets lint count the
overrides from the intent and the audit walk the expansion.

**Why a tool and not a ``phene-type genome generate`` subcommand.**  Generation
reads ``refdata/wide/verdicts.json``, which is reference measurement data and
does not ship in the wheel; every other reader of that artifact is a tool for
the same reason (``record_population_gates.py``, ``select_subset.py``, every
``measure_*``).
A ``phene-type`` subcommand that cannot run from an installed wheel would be
the first one.  The release runner calls tools in order, and this is one of
them.

The derivation rules are stated once, in :data:`RULES` below.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import yaml                                                    # noqa: E402

from phene_type.schema import loader                           # noqa: E402
# R7's body and tolerance live with the reading itself, which tier 1 shares.
from phene_type.build.reach import (                           # noqa: E402
    BODY_RENDERER, REACH_TOLERANCE)
from phene_type.schema.bindings import HELD                    # noqa: E402

SOURCE_ROOT = REPO / "genomes" / "sources"
VERDICTS = REPO / "refdata" / "wide" / "verdicts.json"

#: The four bound CLASSES and the two axes that derive them: one vocabulary,
#: the engine's own.
from phene_type.model.description import (               # noqa: E402
    STYLE_CLASSES, class_of, stem_width,
)


def _mean_stems(entries: list[dict]) -> float | None:
    """The mean of a name's members in lowercase stems, where every member's
    row is in them; ``None`` where any one is not (the name is then a width
    in ems, as it always was)."""
    if not entries or any(e["stems"] is None for e in entries):
        return None
    return sum(e["stems"] for e in entries) / len(entries)

RULES = """\
R0  THE CLASS RULE.  A dial that reads a population row takes the row's own
    style class's mean when the row is BANDED or INVARIANT, or when the four
    class means spread (max - min) further than the row's own tolerance;
    otherwise it takes the row's 72-face population mean.  The row's own
    published tolerance decides -- never a judgement per dial.
R1  A GROUP OF GLYPHS.  A width NAME holding several glyphs takes the mean of
    its members' rows under R0, and EVERY member must have a row: a mean over
    a subset of the members is not the name's mean, so a name one of whose
    members has no row is an override.  A name's members are the glyphs that
    REACH it -- whichever declares the `{cluster:}` or the `dof()`, plus every
    `like()` that chains to it.
R2  GRIDS.  metrics and weights.stem / weights.cap_stem are whole font units;
    weights.contrast, roles and cap_roles are 3 dp; widths are on the table's
    own 0.001 em grid; a tunable delta is 3 dp against the neutral the ledger
    resolves; a dial consumed as a fraction of the em (spacing.word_space,
    kerning.max) is 4 dp, the grid a width already lands on.
R3  TUNABLES.  A tunable's landed value is R0 over its declaration's own
    evidence row; the genome states landed - neutral, where the neutral is the
    ledger's own number for that row.
R4  NO ROW.  A dial the population does not measure is an override carrying
    row: none and a reason that says what a row would have to state.
R5  A MEASUREMENT HOLDS A VALUE.  A dial whose derived value was built and
    measured to break something -- a recorded population bar, a resolver
    diagnostic, an identity -- is an override carrying the row it would have
    read and the measurement that holds it.  Never a preference.
R6  A CORRECTED CONTROL.  A control feature whose binding carries a
    `correction:` takes `tunables.<feature> = correction - neutral`, where the
    correction is that expression evaluated against THIS genome's own dials
    and the population, and the neutral is the ledger's number for the row.
    The delta is stated at 3 dp with its arithmetic written into the file.  It
    is DERIVED, not an override: nothing is authored, and a genome that changes
    a dial the correction reads moves the control with it.  A correction's
    `ledger(<row>)` reads another control row's value FOR THIS GENOME, so
    corrections are evaluated in DEPENDENCY order; a reference to anything but
    a `kind: control` row, and a cycle, are load errors naming the rows.
R7  A WIDTH IS THE BODY.  A width dial is the glyph's BODY -- the box its
    strokes' nominal ink spans (DESCRIPTION-SPEC §1) -- and an ink-width row
    measures the body plus whatever ink a renderer draws past it: the serif
    class's slabs at a stem's foot or head.  So a member's reading under R1
    is its row less the ink THIS genome's own renderer draws past that
    glyph's body, read off the resolved glyph drawn by that renderer, left
    plus right, against the stroke body as the grotesque renderer draws it
    (the body the serif renderer reuses) or against the frame, whichever
    reach is longer, ink within the frame's one-unit tolerance counting as
    none, and only at a side whose strokes span the frame -- whose ink
    stands on the frame's edge or past it: a stem standing centred in a
    wider frame (the I) has a frame its row already made wide enough for
    the slabs, while a stroke reaching past the edge (the y's tail) moves
    with the frame as one standing on it does.  Ink both renderers draw
    past the frame -- a teardrop's disc, which joins the ink after the body
    clamp as a slab does, a tail past the edge -- is reach, read against
    the frame (2026-12-06).
    The renderer's devices are themselves measured dials, so the drawn ink
    lands on the row the class measures.  A renderer that draws nothing
    past the body (grotesque, monoline) subtracts nothing.  The reach is
    read at the widths it produces, to a fixed point.
R8  A NAME HOLDS WHAT ITS CLASS DRAWS ALIKE.  A width name stands for its
    members in a class only while its mean honours each of them: lies within
    the member's own class sd of the member's own reading (R0, R7) -- the
    decision rule every pre-registered probe states.  The member the mean
    misses furthest leaves first and the mean is taken again over the rest,
    until every member left is honoured.  A member that leaves takes its own
    reading as `<glyph>@width`, which the resolver reads in place of the
    name; where the name's own glyph leaves, it keeps the name and the rest
    each take their mean under their own key.  A held name splits nothing.
    A source may state a member's own `<glyph>@width` (an override under R4
    or R5); that member is drawn at it and leaves the name's mean.
"""


# ---------------------------------------------------------------------------
# the population
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    """One population row of the bound verdicts artifact."""

    measure: str
    verdict: str
    tol: float
    mean: float
    classes: dict
    sd: float = 0.0

    @property
    def spread(self) -> float:
        means = [c["mean"] for c in self.classes.values() if "mean" in c]
        return (max(means) - min(means)) if means else 0.0

    def reading(self, style_class: str) -> tuple[float, str]:
        """R0: the number this row gives a genome of ``style_class``."""
        banded = self.verdict in ("BANDED", "INVARIANT")
        split = self.spread > self.tol
        if banded or split:
            entry = self.classes.get(style_class)
            if entry is None or "mean" not in entry:
                raise KeyError(f"{self.measure}: no {style_class} class mean")
            why = ("BANDED" if banded and not split
                   else f"class spread {self.spread:.4f} > tol {self.tol:g}")
            return float(entry["mean"]), f"{style_class} class mean, {why}"
        return float(self.mean), (f"72-face mean, class spread "
                                  f"{self.spread:.4f} <= tol {self.tol:g}")

    def sd_of(self, style_class: str) -> float:
        """The spread of the faces :meth:`reading` took its mean over."""
        banded = self.verdict in ("BANDED", "INVARIANT")
        if banded or self.spread > self.tol:
            return float(self.classes[style_class].get("sd") or 0.0)
        return float(self.sd)


def population() -> dict[str, Row]:
    blob = json.loads(VERDICTS.read_text())
    return {r["measure"]: Row(measure=r["measure"], verdict=r["verdict"],
                              tol=float(r["tol"]), mean=float(r["mean"]),
                              classes=r.get("classes") or {},
                              sd=float(r.get("sd") or 0.0))
            for r in blob}


# ---------------------------------------------------------------------------
# the dial table
# ---------------------------------------------------------------------------

#: ``metrics``: the row, and what the reading is a fraction OF.
METRICS = (
    ("x_height", "font_x_height_over_em", "upm", +1),
    ("cap_height", "font_cap_height_over_em", "upm", +1),
    ("ascender", "font_ascender_over_em", "upm", +1),
    ("descender", "font_descender_over_em", "upm", -1),
    ("overshoot", "font_overshoot_lc_top_over_x_height", "x_height", +1),
)

#: ``weights``: ``font_lc_stem_pm`` and ``font_cap_stem_pm`` are per-mille of the em.
WEIGHTS_PM = (("stem", "font_lc_stem_pm"), ("cap_stem", "font_cap_stem_pm"))
WEIGHTS_RATIO = (("contrast", "o_contrast_h_over_v"),)
#: the row `weights.stress` is the reading of (the o's fitted stress angle)
STRESS_ROW = "o_stress_deg"

#: Which population row states each glyph's ink width, and in whose units.
#: ``base`` names the genome quantity the row is a fraction of.
WIDTH_ROWS: dict[str, tuple[str, str]] = {
    # capitals and digits
    "A": ("A_ink_width_over_cap_height", "cap_height"),
    "B": ("B_ink_width_over_cap_height", "cap_height"),
    "C": ("C_ink_width_over_cap_height", "cap_height"),
    "D": ("D_ink_width_over_cap_height", "cap_height"),
    "E": ("E_ink_width_over_cap_height", "cap_height"),
    "F": ("F_ink_width_over_cap_height", "cap_height"),
    "G": ("G_width_over_cap_height", "cap_height"),
    "H": ("H_ink_width_over_cap_height", "cap_height"),
    "I": ("I_ink_width_over_cap_height", "cap_height"),
    "J": ("J_width_over_cap_height", "cap_height"),
    "K": ("K_ink_width_over_cap_height", "cap_height"),
    "L": ("L_ink_width_over_cap_height", "cap_height"),
    "M": ("M_width_over_cap_height", "cap_height"),
    "N": ("N_ink_width_over_cap_height", "cap_height"),
    "O": ("O_ink_width_over_cap_height", "cap_height"),
    "P": ("P_ink_width_over_cap_height", "cap_height"),
    "Q": ("Q_ink_width_over_cap_height", "cap_height"),
    "R": ("R_ink_width_over_cap_height", "cap_height"),
    "S": ("S_ink_width_over_cap_height", "cap_height"),
    "T": ("T_ink_width_over_cap_height", "cap_height"),
    "U": ("U_ink_width_over_cap_height", "cap_height"),
    "V": ("V_ink_width_over_cap_height", "cap_height"),
    "W": ("W_ink_width_over_cap_height", "cap_height"),
    "X": ("X_ink_width_over_cap_height", "cap_height"),
    "Y": ("Y_ink_width_over_cap_height", "cap_height"),
    "Z": ("Z_ink_width_over_cap_height", "cap_height"),
    "one": ("one_width_over_cap_height", "cap_height"),
    "zero": ("zero_ink_width_over_cap_height", "cap_height"),
    "two": ("two_ink_width_over_cap_height", "cap_height"),
    "three": ("three_ink_width_over_cap_height", "cap_height"),
    "four": ("four_ink_width_over_cap_height", "cap_height"),
    "five": ("five_ink_width_over_cap_height", "cap_height"),
    "six": ("six_ink_width_over_cap_height", "cap_height"),
    "seven": ("seven_ink_width_over_cap_height", "cap_height"),
    "eight": ("eight_ink_width_over_cap_height", "cap_height"),
    "nine": ("nine_ink_width_over_cap_height", "cap_height"),
    # lowercase
    "a": ("a_ink_width_over_x_height", "x_height"),
    "e": ("e_width_over_x_height", "x_height"),
    "f": ("f_ink_width_over_x_height", "x_height"),
    "m": ("m_ink_width_over_x_height", "x_height"),
    "r": ("r_ink_width_over_x_height", "x_height"),
    "t": ("t_width_over_x_height", "x_height"),
    "v": ("v_ink_width_over_x_height", "x_height"),
    "w": ("w_ink_width_over_x_height", "x_height"),
    "x": ("x_ink_width_over_x_height", "x_height"),
    "y": ("y_width_over_x_height", "x_height"),
    # punctuation
    "period": ("period_dot_width_over_lc_stem", "stem"),
    "comma": ("comma_width_over_lc_stem", "stem"),
    # the semicolon's mark is the comma (semicolon_lower_over_comma_width_ratio
    # 0.9985) and its dot stands within it, so it reads the comma's row
    "semicolon": ("comma_width_over_lc_stem", "stem"),
    "hyphen": ("hyphen_ink_width_over_em", "upm"),
    "endash": ("endash_ink_width_over_em", "upm"),
    "emdash": ("emdash_ink_width_over_em", "upm"),
    "quoteright": ("quoteright_width_over_lc_stem", "stem"),
    "quoteleft": ("quoteright_width_over_lc_stem", "stem"),
    "apostrophe": ("apostrophe_width_over_lc_stem", "stem"),
    "parenleft": ("parenleft_ink_width_over_cap_height", "cap_height"),
    "parenright": ("parenleft_ink_width_over_cap_height", "cap_height"),
    "question": ("question_hook_width_over_cap_height", "cap_height"),
    "grave": ("grave_width_over_lc_stem", "stem"),
    # symbols
    "underscore": ("underscore_ink_width_over_em", "upm"),
    "slash": ("slash_ink_width_over_cap_height", "cap_height"),
    "backslash": ("slash_ink_width_over_cap_height", "cap_height"),
    "plus": ("plus_ink_width_over_cap_height", "cap_height"),
    "equal": ("equal_ink_width_over_cap_height", "cap_height"),
    "less": ("less_ink_width_over_cap_height", "cap_height"),
    "greater": ("less_ink_width_over_cap_height", "cap_height"),
    "asciicircum": ("asciicircum_ink_width_over_cap_height", "cap_height"),
    "asciitilde": ("asciitilde_ink_width_over_cap_height", "cap_height"),
    "bracketleft": ("bracketleft_ink_width_over_cap_height", "cap_height"),
    "bracketright": ("bracketleft_ink_width_over_cap_height", "cap_height"),
    "braceleft": ("braceleft_ink_width_over_cap_height", "cap_height"),
    "braceright": ("braceleft_ink_width_over_cap_height", "cap_height"),
    "numbersign": ("numbersign_ink_width_over_cap_height", "cap_height"),
    "percent": ("percent_ink_width_over_cap_height", "cap_height"),
    "asterisk": ("asterisk_five_ink_width_over_cap_height", "cap_height"),
    "dollar": ("dollar_ink_width_over_cap_height", "cap_height"),
    "at": ("at_ink_width_over_cap_height", "cap_height"),
    "ampersand": ("ampersand_ink_width_over_cap_height", "cap_height"),
}

#: THE TABLE DIALS.  A genome dial
#: with no corpus feature behind it -- no ``dof()``, no ``control:``, no
#: binding -- reaches its population row the same way ``metrics.*`` does: a
#: table here naming the row, read through R0 like every other reading.  Both
#: of these are stated as a fraction of the EM and consumed as ``value x upm``
#: (``build.otf.word_space_advance``, ``spacing.kerning.KerningPolicy.cap``),
#: so the row's reading IS the dial and no frame quantity stands between them.
#: The rows come from ``tools/measure_font_tables.py``.
TABLE_DIALS: tuple[tuple[str, str], ...] = (
    ("spacing.word_space", "space_advance_over_em"),
    ("kerning.max", "kern_max_over_em"),
) + tuple(
    # the spacing table: one absolute multiplier on the area per frame and
    # side class, read off the class's population with the engine's own
    # body-line reading (tools/measure_spacing_multipliers.py, 2026-10-06).
    # A ratio, not a fraction of the em: the row's reading IS the dial here too
    (f"spacing.{frame}_{name}", f"spacing_{frame}_{name}_multiplier")
    for frame in ("x", "cap") for name in ("flat", "round", "diagonal", "open")
) + (
    # a SPANNING side's multiplier -- the open side of a bracket, parenthesis
    # or brace, read over its whole height (sidebearings.spans_frame, 2026-11)
    ("spacing.spanning", "spacing_spanning_multiplier"),
)

#: ``roles`` / ``cap_roles`` entries a population row states.
#:
#: A row here may measure the dial in OTHER TERMS -- the complement, or the
#: same line under another sign convention.  Where it does,
#: ``observations/envelopes.yaml`` states the conversion as that parameter's
#: ``as:`` and :func:`role_conversions` reads it: the reading is pushed
#: through the same expression the band is, so a generated dial and the band
#: it is judged against cannot be in different units.  The conversion is never
#: restated here -- the envelope table is the one statement of it.
ROLE_ROWS = (
    (("roles", "bowl", "weight"), "o_thick_over_lc_stem"),
    # the superellipse exponent off the o's ring skeleton, through the
    # envelope's own `as: (n - 2) / 4`; a `row: none` override until the
    # exponent was measured (tools/measure_exponent.py, 2026-09-23)
    (("roles", "bowl", "squareness"), "o_ring_exponent"),
    # a band bowl's entry into its stem (tools/measure_bowl_entry.py,
    # 2026-11-26): where its centreline crosses the stem's edge, its weight
    # there and the arc it takes to come back to its own
    (("roles", "bowl", "attach_inset"), "b_bowl_entry_v_over_x_height"),
    (("roles", "bowl", "entry_weight"), "b_bowl_entry_weight_over_lc_stem"),
    (("roles", "bowl", "entry_reach"), "b_bowl_entry_reach_over_lc_stem"),
    # the crown's weight, read perpendicular to the ridge (tools/measure_arch_weight.py)
    (("roles", "shoulder", "taper"), "n_arch_weight_at_crown_over_lc_stem"),
    # the springing quadrant the arch's centreline rises in -- its centre and
    # its exponent, fitted on the population's ridge (tools/measure_shoulder_notch.py,
    # 2026-09-28); the exponent through the envelope's `as: (n - 2) / 4`.  The
    # lowercase reads the n's, the cap frame the U's, whose quadrant is a
    # different one (a centre near 0.71 and an exponent near the o's ring)
    (("roles", "shoulder", "spring"), "n_arch_spring_over_x_height"),
    (("roles", "shoulder", "squareness"), "n_arch_spring_exponent"),
    # the column the arch crowns at (tools/measure_arch_crown.py, 2026-12-03);
    # the cap U is symmetric and does not read it
    (("roles", "shoulder", "crown"), "n_arch_crown_column_over_gap"),
    (("cap_roles", "shoulder", "spring"), "U_arch_spring_over_cap_height"),
    (("cap_roles", "shoulder", "squareness"), "U_arch_spring_exponent"),
    (("roles", "crossbar", "height"), "e_bar_centre_over_x_height"),
    (("roles", "crossbar", "weight"), "e_bar_weight_over_lc_stem"),
    # the inflection's tangent off the spine's thinned centreline at its middle
    # (tools/measure_spine_tangent.py, 2026-11-23), through the envelope's
    # `as: row - 180`; it read the ink runs' middles, seven degrees steeper
    (("roles", "spine", "slope"), "s_spine_centreline_angle_deg"),
    # the fullness of the s's bowls, the superellipse exponent of the spine
    # centreline's crown and base quadrants (tools/measure_spine_fullness.py,
    # 2026-11-24), through the envelope's `as: kappa(row)`; a `row: none`
    # value fitted by sweep until it was measured
    (("roles", "spine", "tension"), "s_spine_exponent"),
    (("cap_roles", "crossbar", "weight"), "H_bar_weight_over_cap_stem"),
    # where a limb leaving a bowl roots along its return, from the stem's
    # centreline in capital stems (tools/measure_junction_ink.py, sixth
    # amendment, 2026-12-13); the R's leg is the one such limb
    (("cap_roles", "junction", "bowl_limb_gap"), "R_leg_root_gap_over_cap_stem"),
)


def role_conversions() -> dict[str, str]:
    """``{<role>.<param>: <as: expression>}``, from the envelope table."""
    return {name: envelope.as_
            for name, envelope in loader.load_corpus().envelopes.items()
            if envelope.as_}

#: A width name whose value is arithmetic over ANOTHER width rather than over
#: a width row of its own: the double quote is the single, twice, and the
#: population states it as a ratio.
#:
#: DEAD: the key is `quote_double`, a name no corpus states, so the branch
#: never fires.  It is left keyed to that name, because making it fire again would
#: be a DERIVATION change: the entry computes 2.3047 x the single's width and
#: every genome holds a different number here for the reason its `reason:`
#: states at length (the four `quotedblright_*_control` rows place each mark
#: through the window between the two).  Reported, not repaired.
WIDTH_OF_WIDTH = {
    "quote_double": ("quote", "quotedblright_over_single_width_ratio"),
    # THE LIVE ONE.  The straight double quote is the straight apostrophe's
    # mark twice, and the population states the pair as an ink-width ratio
    # against the single.  Here the derivation is exact rather than
    # load-bearing-and-held: the double's two marks are placed through the
    # window `widths.apostrophe@width / widths.quotedbl@width`, and generating
    # the body AT the population's ratio makes that window the population's
    # own, so the two ledger controls need no `correction:` at all.
    "quotedbl@width": ("apostrophe@width", "quotedbl_over_single_width_ratio"),
}


# ---------------------------------------------------------------------------
# the corpus's own class membership
# ---------------------------------------------------------------------------

def width_members() -> dict[str, list[str]]:
    """``{width name: [glyph, ...]}``, read from the corpus.

    The generator follows the corpus's own partition rather than restating
    it: a letter that changes what it is as wide as changes which rows its
    width averages, with no edit here.  Every alternate of every letter is
    walked, because an alternate may state its own width
    (``Character.width_of``), and a ``like()`` is followed to the name it
    reaches -- which is what makes a relation group derive exactly as the
    ordinal tier it replaces derived (``Corpus.width_members``).
    """
    return loader.load_corpus().width_members()


# ---------------------------------------------------------------------------
# the source spec
# ---------------------------------------------------------------------------

@dataclass
class Override:
    dial: str
    value: object
    row: str
    reason: str
    #: The genome quantity the override's value is a fraction OF, where it is
    #: one.  A held width is a fraction of its own frame -- the measured
    #: cluster mean of cap height, of x-height, of the em -- and stating it
    #: that way is what lets the frame move under it without silently
    #: rescaling the letter.  Absent: the value is the dial's own units.
    of: str = ""


@dataclass
class Source:
    name: str
    #: THE SERIF AXIS and THE STYLE AXIS -- what the source spec declares.
    serif: bool
    style: str
    renderer: str
    version: int
    seed: int
    alternates: list
    target: Path
    derivations: str | None = None
    renderer_params: dict = field(default_factory=dict)
    terminal_roles: dict = field(default_factory=dict)
    overrides: dict = field(default_factory=dict)
    #: ``axes: {contrast: 0.8}`` -- the SHARED KNOBS this genome turns.  Each
    #: one gears several style parameters at once, so the dials it reaches are
    #: written from the axis rather than from a population row of their own.
    axes: dict = field(default_factory=dict)
    note: str = ""
    inherits: str = ""

    @property
    def style_class(self) -> str:
        """The genome's CLASS, derived from its two axes and stored nowhere."""
        return class_of(self.serif, self.style)

    @classmethod
    def _raw(cls, path: Path) -> dict:
        """One spec's body, with its ``extends:`` chain already merged in.

        ``extends:`` is what makes "the two test genomes differ only in
        alternate selection" a STRUCTURAL claim rather than a promise: their
        whole source spec is a name, a tag list and one line saying whose
        overrides they are.  The merge is per dial, and a dial's entry may
        restate only its ``value:`` -- the row and the reason are properties
        of what the population does not measure, which does not change
        because a genome does.
        """
        body = yaml.safe_load(path.read_text())
        parent_name = body.pop("extends", None)
        if parent_name is None:
            return body
        parent = cls._raw(SOURCE_ROOT / f"{parent_name}.yaml")
        merged = dict(parent)
        merged.update({k: v for k, v in body.items() if k != "overrides"})
        overrides = {k: dict(v) for k, v in (parent.get("overrides") or {}).items()}
        for dial, entry in (body.get("overrides") or {}).items():
            if entry is None:                 # `<dial>:` with no body drops it
                overrides.pop(dial, None)
                continue
            overrides.setdefault(dial, {}).update(entry)
        merged["overrides"] = overrides
        merged["inherits"] = parent_name
        return merged

    @classmethod
    def load(cls, path: Path) -> "Source":
        body = cls._raw(path)
        overrides = {}
        for dial, entry in (body.get("overrides") or {}).items():
            overrides[dial] = Override(dial=dial, value=entry["value"],
                                       row=str(entry.get("row", "none")),
                                       reason=str(entry["reason"]),
                                       of=str(entry.get("of", "")))
        return cls(name=body["name"], serif=bool(body["serif"]),
                   style=str(body["style"]),
                   renderer=body["renderer"], version=int(body.get("version", 0)),
                   seed=int(body.get("seed", 0)),
                   alternates=list(body.get("alternates") or []),
                   target=REPO / body["target"],
                   derivations=body.get("derivations"),
                   renderer_params=body.get("renderer_params") or {},
                   terminal_roles=body.get("terminal_roles") or {},
                   overrides=overrides, axes=dict(body.get("axes") or {}),
                   note=body.get("note", ""),
                   inherits=body.get("inherits", ""))


def sources() -> list[Source]:
    return [Source.load(p) for p in sorted(SOURCE_ROOT.glob("*.yaml"))]


# ---------------------------------------------------------------------------
# generation
# ---------------------------------------------------------------------------

@dataclass
class Dial:
    """One generated dial: its value, and the sentence that derived it."""

    path: str
    value: object
    note: str
    overridden: bool = False
    row: str = ""
    #: The axis that geared this dial, when one did.  A geared dial is written
    #: into the genome as a COMMENT: the `axes:` block is the statement, and
    #: repeating the number as a value beside it would be the one thing the
    #: loader refuses (a plain value under an active axis).
    axis: str = ""
    #: The value is already the literal YAML text -- an `off-axis(...)` pin.
    literal: bool = False
    #: A width derived as a MULTIPLE OF THE LOWERCASE STEM: ``k``, and the
    #: genome states it ``stems(<k>)``.  ``value`` is still the em width that
    #: comes to, by the loader's own arithmetic, so every reader of the dial
    #: here sees the number it always saw.
    stems: float | None = None


class Generator:
    def __init__(self, source: Source, rows: dict[str, Row],
                 members: dict[str, list[str]],
                 reach: dict[str, float] | None = None):
        self.source = source
        self.rows = rows
        self.members = members
        #: R7: per glyph, the font units of ink this genome's renderer draws
        #: past the glyph's body, left plus right (:func:`reach_past_body`).
        self.reach = dict(reach or {})
        self.dials: dict[str, Dial] = {}
        self.frame: dict[str, float] = {}
        #: ``ledger(<row>)``'s state: the ledger itself,
        #: the row -> control feature map, the corrected features, and the
        #: memo/visiting pair the recursion runs on.
        self._ledger = None
        self._controls: dict[str, str] = {}
        self._corrected: dict[str, tuple[str, str]] = {}
        self._ledger_cache: dict[str, float] = {}
        self._ledger_visiting: set[str] = set()

    # -- helpers ----------------------------------------------------------
    def _override(self, path: str) -> Override | None:
        return self.source.overrides.get(path)

    def set(self, path: str, value, note: str, row: str = "",
            stems: float | None = None) -> object:
        over = self._override(path)
        if over is not None:
            held, note_ = self._held(over)
            self.dials[path] = Dial(path, held, note_, overridden=True,
                                    row=over.row, stems=self._held_stems(over))
            return held
        self.dials[path] = Dial(path, value, note, row=row,
                                stems=self._stems(path, value, stems))
        return value

    def _stems(self, path: str, value, k: float | None) -> float | None:
        """``k`` when ``stems(<k>)`` states ``value`` exactly, else ``None``.

        The genome states a width derived from the stem as that multiple, and
        the loader turns it back into ems with :func:`stem_width`.  The
        multiple is written to four places where that lands on the same em
        value, and to full precision where it does not; a multiple that
        cannot reproduce the value is a generator error, never a moved
        outline.
        """
        if k is None or not path.startswith("widths."):
            return None
        stem, upm = self.frame["stem"], self.frame["upm"]
        for candidate in (round(k, 4), k):
            if stem_width(candidate, stem, upm) == value:
                return candidate
        raise ValueError(f"{path}: stems({k!r}) at stem {stem:g} is "
                         f"{stem_width(k, stem, upm)} em, not the {value} "
                         f"this generator derived")

    def _held_stems(self, over: "Override") -> float | None:
        """An ``of: stem`` width override's multiple -- the value it states."""
        if over.of != "stem" or not over.dial.startswith("widths.") \
                or over.value == self.OMIT:
            return None
        return float(over.value)

    OMIT = "omit"

    def _held(self, over: "Override") -> tuple[object, str]:
        """An override's value, in the dial's own units.

        With ``of:``, the value is a fraction of a genome quantity this
        generator has already derived, and the frame it is a fraction of is
        the generated one -- so a held width follows the population's own
        frame instead of freezing the frame the value was first measured in.
        """
        if over.value == self.OMIT:
            return self.OMIT, over.reason
        if not over.of:
            return over.value, over.reason
        base = self.frame.get(over.of)
        if base is None:
            raise KeyError(f"{over.dial}: of: {over.of} is not a generated "
                           f"frame quantity ({sorted(self.frame)})")
        if over.dial.startswith("widths."):
            value = round(float(over.value) * base / self.frame["upm"], 4)
        else:
            value = round(float(over.value) * base, 3)
        return value, (f"{over.of} {base:g} x {over.value}; {over.reason}")

    def reading(self, key: str) -> tuple[float, str] | None:
        row = self.rows.get(key)
        if row is None:
            return None
        return row.reading(self.source.style_class)

    # -- blocks -----------------------------------------------------------
    def metrics(self) -> None:
        upm = self.set("metrics.upm", 1000,
                       "the em, a design convention and not a measurement")
        self.frame["upm"] = float(upm)
        for dial, key, base, sign in METRICS:
            got = self.reading(key)
            if got is None:
                value = self.set(f"metrics.{dial}", None, f"no row {key}")
            else:
                frac, why = got
                value = self.set(f"metrics.{dial}",
                                 int(round(sign * frac * self.frame[base])),
                                 f"{key} {frac:.4f} ({why}) x {base} "
                                 f"{self.frame[base]:g}", row=key)
            self.frame[dial] = abs(float(value))

    def weights(self) -> None:
        for dial, key in WEIGHTS_PM:
            got = self.reading(key)
            if got is None:
                value = self.set(f"weights.{dial}", None, f"no row {key}")
            else:
                pm, why = got
                value = self.set(f"weights.{dial}",
                                 int(round(pm * self.frame["upm"] / 1000.0)),
                                 f"{key} {pm:.4f} per mille ({why}) x upm "
                                 f"{self.frame['upm']:g} / 1000", row=key)
            self.frame[dial] = float(value)
        for dial, key in WEIGHTS_RATIO:
            got = self.reading(key)
            if got is None:
                self.set(f"weights.{dial}", None, f"no row {key}")
                continue
            ratio, why = got
            self.set(f"weights.{dial}", round(ratio, 3),
                     f"{key} {ratio:.4f} ({why})", row=key)
        # `weights.stress` is optional (ARCHITECTURE §7.1): its row reads the
        # o's stress by class, and a genome that states none draws the
        # vertical axis, so it is written only where a source states it
        if self._override("weights.stress") is not None:
            self.set("weights.stress", None, "", row=STRESS_ROW)

    def widths(self) -> None:
        #: A width OF a width reads a dial this same pass writes, so the
        #: names that do are taken last, after every name they read.
        order = sorted(self.members,
                       key=lambda name: (name in WIDTH_OF_WIDTH, name))
        for cls in order:
            # A member the source holds under its own key (`widths.<glyph>@width`,
            # the key the resolver reads before the name) is drawn at that
            # value and not at the name, so it is not one of the name's
            # members here: the name's mean is taken over the members it draws.
            glyphs = [g for g in self.members[cls]
                      if f"{g}@width" == cls
                      or f"widths.{g}@width" not in self.source.overrides]
            path = f"widths.{cls}"
            if cls in WIDTH_OF_WIDTH:
                base_cls, ratio_key = WIDTH_OF_WIDTH[cls]
                base_dial = self.dials.get(f"widths.{base_cls}")
                got = self.reading(ratio_key)
                if got is None or base_dial is None or base_dial.value is None:
                    self.set(path, None,
                             f"no row {ratio_key}, or {base_cls} has none")
                    continue
                ratio, why = got
                #: STAYS IN EMS, though its base is a stem multiple: the
                #: product is taken over the base's ROUNDED em value, and the
                #: multiple carried through lands 0.0001 em away on the sans
                #: genomes (0.2606 for 0.2605) -- a moved outline.
                self.set(path, round(float(base_dial.value) * ratio, 4),
                         f"widths.{base_cls} {base_dial.value} x "
                         f"{ratio_key} {ratio:.4f} ({why})", row=ratio_key)
                continue
            missing = [g for g in glyphs if g not in WIDTH_ROWS
                       or WIDTH_ROWS[g][0] not in self.rows]
            if missing:
                self.set(path, None,
                         f"no row for {' '.join(missing)} of the group's "
                         f"{' '.join(glyphs)}: a mean over a subset of a "
                         f"group's members is not the group's mean (R1)")
                continue
            # One entry per ROW: two glyphs on one row are the mirror pair.
            entries: dict[str, dict] = {}
            for g in glyphs:
                key, base = WIDTH_ROWS[g]
                if key in entries:
                    entries[key]["glyphs"].append(g)
                    continue
                frac, why = self.reading(key)
                past = self.reach.get(g, 0.0)
                entries[key] = dict(
                    glyphs=[g], row=key,
                    units=frac * self.frame[base] - past,
                    #: the reading in lowercase stems, where the row is in
                    #: them and nothing is subtracted from it (R7)
                    stems=frac if base == "stem" and not past else None,
                    sd=self.rows[key].sd_of(self.source.style_class)
                    * self.frame[base],
                    note=(f"{key} {frac:.4f} ({why}) x {base} "
                          f"{self.frame[base]:g}"
                          + (f" less {past:.1f} units the "
                             f"{self.source.renderer} renderer draws past "
                             f"the body (R7)" if past else "")))
            kept, left = self._honoured(list(entries.values()),
                                        held=self._override(path) is not None)
            declarer = cls[:-len("@width")] if cls.endswith("@width") else ""
            lead = next((e for e, _m, _z in left if declarer in e["glyphs"]),
                        None)
            if lead is None:
                self._group(path, kept)
            else:
                # The name's own glyph leaves: it keeps the name, and the
                # members still drawn alike each take their mean.
                self._group(path, [lead])
                units = sum(e["units"] for e in kept) / len(kept)
                for e in kept:
                    for g in e["glyphs"]:
                        self.set(f"widths.{g}@width",
                                 round(units / self.frame["upm"], 4),
                                 "; ".join(x["note"] for x in kept)
                                 + f"; mean of {len(kept)} = {units:.2f} "
                                 f"units: {declarer} leaves {cls} and these "
                                 f"stay drawn alike (R8)",
                                 row=" ".join(sorted(x["row"] for x in kept)),
                                 stems=_mean_stems(kept))
            for entry, mean, z in left:
                if entry is lead:
                    continue
                for g in entry["glyphs"]:
                    self.set(f"widths.{g}@width",
                             round(entry["units"] / self.frame["upm"], 4),
                             f"{entry['note']} = {entry['units']:.2f} units; "
                             f"leaves {cls}, whose mean {mean:.2f} "
                             f"units reads {z:+.2f} of this row's class sd "
                             f"{entry['sd']:.2f} from it (R8)",
                             row=entry["row"], stems=entry["stems"])

    def _honoured(self, entries: list[dict], *, held: bool
                  ) -> tuple[list[dict], list[tuple[dict, float, float]]]:
        """R8: the members a name's class mean honours, and those it does not.

        ``(kept, left)``; each of ``left`` is ``(entry, the mean it left,
        the mean's distance from the entry in the entry's own class sd)``.
        A held name (an override) is the authored value for every member and
        splits nothing.
        """
        kept, left = list(entries), []
        while not held and len(kept) > 1:
            mean = sum(e["units"] for e in kept) / len(kept)
            worst = max(kept, key=lambda e: abs(mean - e["units"])
                        / e["sd"] if e["sd"] else 0.0)
            z = (mean - worst["units"]) / worst["sd"] if worst["sd"] else 0.0
            if abs(z) <= HONOURED_SD:
                break
            kept.remove(worst)
            left.append((worst, mean, z))
        return kept, left

    def _group(self, path: str, kept: list[dict]) -> None:
        """R1 over the members a name holds."""
        units = sum(e["units"] for e in kept) / len(kept)
        self.set(path, round(units / self.frame["upm"], 4),
                 "; ".join(e["note"] for e in kept)
                 + (f"; mean of {len(kept)} = {units:.2f} units"
                    if len(kept) > 1 else f" = {units:.2f} units"),
                 row=" ".join(sorted(e["row"] for e in kept)),
                 stems=_mean_stems(kept))

    def roles(self) -> None:
        from phene_type.schema.envelopes import through_derive   # noqa: PLC0415

        conversions = role_conversions()
        for (block, role, name), key in ROLE_ROWS:
            path = f"{block}.{role}.{name}"
            got = self.reading(key)
            if got is None:
                self.set(path, None, f"no row {key}")
                continue
            value, why = got
            note = f"{key} {value:.4f} ({why})"
            convert = conversions.get(f"{role}.{name}", "")
            if convert:
                landed = through_derive(convert, value)
                if landed is None:
                    raise ValueError(
                        f"{path}: observations/envelopes.yaml states "
                        f"`as: {convert}` and this generator cannot evaluate "
                        f"it -- a reading in the row's units is not the dial")
                note = f"{note} through `{convert}` = {landed:.4f}"
                value = landed
            self.set(path, round(value, 3), note, row=key)

    def axes(self) -> None:
        """R7: a shared knob writes every style parameter it gears.

        The source spec states one coordinate per axis; every parameter that
        axis drives takes ``at0 + t * (at1 - at0)`` from the registry
        (``corpus/axes.yaml``), which REPLACES the population reading R0 gave
        it -- that is what a shared knob is for.  A dial the source spec
        overrides is pinned instead, and the pin is spelled ``off-axis(...)``
        so the genome says which of the two it meant.
        """
        if not self.source.axes:
            return
        from phene_type.schema import axes as axes_module          # noqa: PLC0415
        registry = axes_module.registry()
        for name in sorted(self.source.axes):
            t = float(self.source.axes[name])
            if name not in registry:
                raise KeyError(f"{self.source.name}: axes: {name}: no such "
                               f"axis; corpus/axes.yaml states "
                               f"{list(registry.names())}")
            axis = registry[name]
            for carrier in sorted(axis.drives):
                drive = axis.drives[carrier]
                units = (f", the dial's own units through "
                         f"`{drive.as_}`" if drive.as_ else "")
                gear = (f"axis {name} t={t:g} ({_fmt(drive.at0)} .. "
                        f"{_fmt(drive.at1)}{units}, r {drive.r:+.3f}, "
                        f"{drive.measure})")
                over = self._override(drive.path)
                if over is not None:
                    held, note = self._held(over)
                    #: WHY A PIN AND NOT THE GEARING.  An override is a pin by
                    #: rule -- inherited or stated here, a dial the spec holds
                    #: is a dial the axis does not write -- and the note says
                    #: so, because the poles are now in the dial's own units
                    #: and a reader can no longer tell from the numbers alone
                    #: that the override was deliberate rather than a
                    #: convention mismatch.
                    self.dials[drive.path] = Dial(
                        drive.path, f'"off-axis({_fmt(held)})"',
                        f"pinned off-axis against {gear} -- the source spec "
                        f"holds this dial, and a held dial is a pin; {note}",
                        overridden=True, row=over.row, literal=True)
                    continue
                #: NOT ROUNDED.  The comment reports what the loader will
                #: compute, to the digit: a genome's own numbers are on R2's
                #: grid, but a geared value is arithmetic over the registry's
                #: poles and rounding the comment would make the file lie
                #: about the font it builds.
                self.dials[drive.path] = Dial(
                    drive.path, drive.value_at(t), gear, axis=name)

    def table_dials(self) -> None:
        """The dials a face states in its own tables, not in its ink.

        A missing row is an ERROR and not a ``None``: a generator that wrote ``word_space: None`` because the evidence
        artifact had gone stale would produce a genome the loader rejects for
        a reason that names neither the probe nor the row.
        """
        for path, key in TABLE_DIALS:
            got = self.reading(key)
            if got is None:
                raise KeyError(
                    f"{path}: the population row {key} is not in "
                    f"refdata/wide/verdicts.json -- run "
                    f"tools/regenerate_evidence.py (the row is produced by "
                    f"tools/measure_font_tables.py)")
            frac, why = got
            self.set(path, round(frac, 4), f"{key} {frac:.4f} ({why})",
                     row=key)

    # -- R6: a corrected control ------------------------------------------
    def genome_dial(self, path: str) -> float:
        """One already-generated dial of THIS genome, by its dotted path.

        R6's only window into the genome.  A path this generator has not
        reached yet is an error and not a zero: a correction that silently
        read a missing dial would write a plausible number nobody could trace.
        """
        dial = self.dials.get(path)
        if dial is None or not isinstance(dial.value, (int, float)):
            raise KeyError(
                f"genome({path}) is not a numeric dial of "
                f"{self.source.name} at the point the corrections are "
                f"evaluated; the blocks generated so far are metrics, "
                f"weights, widths and roles")
        return float(dial.value)

    def ledger_value(self, key: str, *, where: str) -> float:
        """``ledger(<row>)``: that control row's value FOR THIS GENOME.

        Its neutral -- the ledger's own number for the row -- plus whatever
        this genome does to it, and nothing else:

        * an **R5** override on the control's feature holds a value, so the
          genome value is the neutral plus that held delta;
        * an **R6** ``correction:`` states the genome value outright, and it is
          evaluated here, recursively.  The order is topological
          (:func:`correction_sequence`), so a dependency is already memoised
          by the time its dependant asks; the recursion is the belt to that
          sort's braces and the visiting set is the buckle.
        * otherwise the genome takes the ledger's number whole.

        The head's warrant is the corpus's own
        ``construction: from quoteright``.
        """
        row = None if self._ledger is None else self._ledger.get(key)
        if row is None or not isinstance(row.value, (int, float)):
            raise KeyError(f"{where}: ledger({key}) names no ledger row with "
                           f"a value")
        if key in self._ledger_cache:
            return self._ledger_cache[key]
        if key in self._ledger_visiting:
            raise KeyError(f"{where}: ledger({key}) is reached from its own "
                           f"correction -- a cycle the load check should have "
                           f"refused")
        neutral = float(row.value)
        feature = self._controls.get(key)
        value = neutral
        if feature is not None:
            over = self._override(f"tunables.{feature}")
            expression = (self._corrected.get(feature) or ("", ""))[1]
            if over is not None:
                held, _note = self._held(over)
                # `omit` withdraws the dial rather than setting it, so the
                # genome is back on the ledger's own number.
                if isinstance(held, (int, float)):
                    value = neutral + float(held)
            elif expression and expression != HELD:
                self._ledger_visiting.add(key)
                try:
                    value, _why = self.correct(
                        expression, where=f"tunables.{feature}/correction")
                finally:
                    self._ledger_visiting.discard(key)
        self._ledger_cache[key] = value
        return value

    def correct(self, expression: str, where: str) -> tuple[float, str]:
        """Evaluate a ``correction:`` against this genome.  ``(value, why)``."""
        from phene_type.model.expr import (
            Binary, Call, Name, Number, Unary, parse_arith)

        seen: list[str] = []

        def ev(node) -> float:
            if isinstance(node, Number):
                return float(node.value)
            if isinstance(node, Unary):
                return -ev(node.operand)
            if isinstance(node, Binary):
                a, b = ev(node.left), ev(node.right)
                if node.op == "+":
                    return a + b
                if node.op == "-":
                    return a - b
                if node.op == "*":
                    return a * b
                if b == 0:
                    raise ZeroDivisionError(f"{where}: division by zero")
                return a / b
            if isinstance(node, Call) and node.head in ("min", "max"):
                a, b = ev(node.positional[0]), ev(node.positional[1])
                got = min(a, b) if node.head == "min" else max(a, b)
                seen.append(f"{node.head} {a:.4f} {b:.4f} -> {got:.4f}")
                return got
            if isinstance(node, Call) and isinstance(node.positional[0], Name):
                key = node.positional[0].text
                if node.head == "genome":
                    value = self.genome_dial(key)
                    seen.append(f"genome {key} {value:g}")
                    return value
                if node.head == "row":
                    got = self.reading(key)
                    if got is None:
                        raise KeyError(f"{where}: row({key}) names no "
                                       f"population row")
                    seen.append(f"row {key} {got[0]:.4f} ({got[1]})")
                    return got[0]
                if node.head == "ledger":
                    value = self.ledger_value(key, where=where)
                    seen.append(f"ledger {key} {value:.4f}")
                    return value
            raise KeyError(f"{where}: {node!r} is not a correction leaf")

        value = ev(parse_arith(expression, where=where))
        return value, "; ".join(seen)

    def corrections(self, corrected: dict[str, tuple[str, str]],
                    declared: dict[str, list[tuple[str, str, float]]],
                    ledger, order: tuple[str, ...] = ()) -> set[str]:
        """R6, for every corrected control the corpus actually declares.

        Returns the feature names it handled, so :meth:`tunables` leaves them
        alone -- R6 governs a corrected control and R3 governs every other
        dof, and no feature is ever both.
        """
        done: set[str] = set()
        # DEPENDENCY order, not the alphabet -- a correction that reads
        # ledger(<row>) is evaluated after the correction on that row.  A
        # feature the sort does not name (none today) falls back to its own
        # alphabetical place, so the loop still covers the table.
        ordered = [name for name in (order or ()) if name in corrected]
        ordered += [name for name in sorted(corrected) if name not in ordered]
        for feature in ordered:
            key, expression = corrected[feature]
            if feature not in declared:
                continue          # bound, but no description cites it
            done.add(feature)
            path = f"tunables.{feature}"
            if self._override(path) is not None:
                # R5 still wins over R6, and over R3: a measurement that holds
                # a value holds it whatever the arithmetic says.
                self.set(path, None, "")
                continue
            row = ledger.get(key)
            neutral = None if row is None else row.value
            if neutral is None:
                raise KeyError(f"{path}: the ledger row {key} has no value to "
                               f"stand the correction against")
            if expression == HELD:
                # `correction: genome` with no override is an unset dial, and
                # an unset dial lands the control on the population's own
                # number.  That is a legitimate outcome -- it says this genome
                # takes the population's reading whole -- and it is what the
                # absence of an R5 entry in the source spec MEANS.
                continue
            value, why = self.correct(expression, where=f"{path}/correction")
            delta = round(value - float(neutral), 3)
            if delta == 0:
                continue          # the genome lands where the population does
            self.set(path, delta,
                     f"R6 corrected control: {expression} = {value:.4f} "
                     f"against neutral {float(neutral):.4g} [{why}]",
                     row=key)
        return done

    def tunables(self, declared: dict[str, list[tuple[str, str, float]]],
                 skip: set[str] = frozenset()) -> None:
        """R3.  A tunable the genome does NOT set lands every declarer on its
        own neutral, which since §3.D is that declarer's own population row.
        So the generator states a delta only where R0 picks the *class* mean
        over the grand mean -- an unset dial is already the population's
        answer, and writing +0.000 would say the same thing louder.

        A feature two glyphs declare against DIFFERENT rows cannot be stated
        at all: one delta, two neutrals, two class means.  Those are left
        unset, with the fact recorded, because §13.0.2 forbids the genome the
        per-glyph key that would separate them.
        """
        for feature, entries in sorted(declared.items()):
            if feature in skip:
                continue           # R6 has already stated this one
            path = f"tunables.{feature}"
            keys = {key for _glyph, key, _neutral in entries}
            if self._override(path) is not None:
                self.set(path, None, "")
                continue
            if len(keys) > 1:
                continue           # shared feature, disagreeing rows: unstable
            key = keys.pop()
            got = self.reading(key)
            if got is None:
                continue
            landed, why = got
            if "72-face mean" in why:
                continue           # the unset dial already lands there
            neutral = entries[0][2]
            grand = self.rows[key].mean
            ledger_row = None if self._ledger is None else self._ledger.get(key)
            derive = getattr(ledger_row, "derive", None)
            if derive:
                # R3a: a neutral whose ledger row states a `derive:` over its
                # own row reads the class reading through that expression, as
                # the ledger reads the population mean through it: the two
                # `derive: -row(...)` neutrals (a downward-signed row, a
                # positive multiple of the descender) negate it, and the
                # comma's tail direction turns a cut plane into a heading.
                from phene_type.schema.envelopes import through_derive  # noqa: PLC0415

                mapped = through_derive(derive, landed)
                if mapped is None:
                    raise ValueError(f"tunables.{feature}: the ledger's "
                                     f"derive {derive!r} cannot be evaluated")
                landed, why = mapped, why + f", through the ledger's derive: {derive}"
            elif neutral * grand < 0:
                # R3a's older form: a sign convention with no derive stated.
                landed, why = -landed, why + ", sign as the ledger's derive:"
            delta = round(landed - neutral, 3)
            if delta == 0:
                continue
            self.set(path, delta,
                     f"{key}: neutral {neutral:.4g} -> {landed:.4f} ({why})",
                     row=key)

    def leftovers(self) -> None:
        """Every dial the population does not reach: the source spec's."""
        for dial, over in self.source.overrides.items():
            if dial not in self.dials:
                held, note = self._held(over)
                self.dials[dial] = Dial(dial, held, note, overridden=True,
                                        row=over.row)

    def run(self, declared, corrected=None, ledger=None, controls=None,
            order=()) -> dict[str, Dial]:
        self._ledger = ledger
        self._controls = dict(controls or {})
        self._corrected = dict(corrected or {})
        self._ledger_cache = {}
        self._ledger_visiting = set()
        self.metrics()
        self.weights()
        self.widths()
        self.roles()
        self.axes()
        self.table_dials()
        # R6 before R3: a corrected control's delta is its own arithmetic over
        # this genome's dials, and the dials it reads are the three blocks
        # above.
        skip = (self.corrections(corrected, declared, ledger, order)
                if corrected else set())
        self.tunables(declared, skip)
        self.leftovers()
        return {k: v for k, v in self.dials.items() if v.note != "" or not
                (k.startswith("tunables.") and v.value is None)}


# ---------------------------------------------------------------------------
# the neutrals a tunable's delta is stated against
# ---------------------------------------------------------------------------

def corrected_controls() -> dict[str, tuple[str, str]]:
    """R6's input: ``{feature: (ledger row key, correction expression)}``.

    Read from ``observations/bindings.yaml``: a ``control:`` binding that
    carries a ``correction:`` is a control whose value differs from the
    population's by something only a genome knows, and this is the only place
    in the tree that expression is ever evaluated.
    """
    corpus = loader.load_corpus()
    table = corpus.bindings
    out: dict[str, tuple[str, str]] = {}
    for name, entry in sorted(getattr(table, "features", {}).items()):
        if entry.form == "control" and entry.correction:
            out[name] = (entry.rows[""], entry.correction)
    return out


def control_rows() -> dict[str, str]:
    """``{ledger row key: control feature}`` for EVERY ``control:`` binding.

    What ``ledger(<row>)`` resolves through: the row names a control,
    and the control's genome value is its neutral plus whatever this genome's
    R6 correction or R5 override does to it.  A control row nothing binds --
    or one bound but uncorrected and unheld -- is its ledger value, which is
    the leaf case and the common one.
    """
    table = loader.load_corpus().bindings
    out: dict[str, str] = {}
    for name, entry in sorted(getattr(table, "features", {}).items()):
        if entry.form == "control" and "" in entry.rows:
            out.setdefault(entry.rows[""], name)
    return out


def correction_sequence(ledger) -> tuple[str, ...]:
    """The corrected features in DEPENDENCY order.

    A correction that reads ``ledger(<row>)`` must be evaluated after the
    correction on that row, so R6 walks this order rather than the alphabet.
    The sort -- and the two load errors it raises, a non-control reference and
    a cycle -- is :func:`phene_type.schema.bindings.correction_order`.
    """
    from phene_type.schema.bindings import correction_order

    return correction_order(loader.load_corpus().bindings, ledger)


def declared_tunables() -> dict[str, list[tuple[str, str, float]]]:
    """``{feature: [(glyph, evidence row, neutral), ...]}``, from the corpus.

    Read from the corpus's own ``dof(<feature>)`` declarations and the row each
    one's binding names, so a ledger value that moves moves the delta the
    generator writes rather than silently changing where the genome lands.
    """
    from phene_type.model.placement_constructs import Tunable
    corpus = loader.load_corpus()
    out: dict[str, set] = {}
    for name, letter in corpus.characters.items():
        _walk_tunables(letter, name, out, set(), Tunable)
    return {feature: sorted(entries) for feature, entries in sorted(out.items())}


def _walk_tunables(obj, glyph, out, memo, Tunable):
    if id(obj) in memo:
        return
    memo.add(id(obj))
    if isinstance(obj, Tunable):
        origin = getattr(obj, "origin", None)
        # The row comes off the ``Origin`` the join already carries: the
        # corpus says ``dof(<feature>)`` and the row is the binding table's,
        # so the field that holds it is the field to read.
        key = getattr(origin, "key", "") or ""
        if key:
            out.setdefault(obj.name, set()).add(
                (glyph, key, float(obj.default)))
    if isinstance(obj, (list, tuple)):
        for item in obj:
            _walk_tunables(item, glyph, out, memo, Tunable)
        return
    if isinstance(obj, dict):
        for item in obj.values():
            _walk_tunables(item, glyph, out, memo, Tunable)
        return
    for slot in getattr(obj, "__dataclass_fields__", {}):
        _walk_tunables(getattr(obj, slot), glyph, out, memo, Tunable)


# ---------------------------------------------------------------------------
# rendering the file
# ---------------------------------------------------------------------------

def _fmt(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value == int(value) and abs(value) >= 1:
            return f"{value:.1f}"
        text = f"{value:.4f}".rstrip("0")
        return text + "0" if text.endswith(".") else text
    return str(value)


HEADER = """\
# GENERATED FILE -- do not edit by hand.
#
# {name}, generated from the bound 72-face population by
# `python tools/generate_genomes.py --write` from
# `genomes/sources/{stem}.yaml`.  What it overrides, it names and reasons;
# `--check` asserts this file is the identity.
#
# The genome declares three things and nothing else: its place in the trade's
# classification on the TWO AXES (serif: {serif}, style: {style}) -- which
# derive the class `{style_class}`, whose population means fill every
# class-scoped table -- its RENDERER ({renderer}), and the alternate tags it
# asserts ({alternates}).
# Every number below is either a population reading, marked `<- <row>`, or an
# OVERRIDE, marked `OVERRIDE` with the row it would have read and the
# measurement that holds it.  `phene-type lint` counts the overrides.
#
# The derivation rules, stated once (tools/generate_genomes.py's RULES):
{rules}#
# overrides in this file: {n_overrides}
"""


def render(source: Source, dials: dict[str, Dial],
           reach: dict[str, tuple[float, float]] | None = None) -> str:
    # A blank line inside RULES renders as a bare `#`, not as trailing
    # whitespace: the rules block is a comment a person reads.
    rules = "".join(f"#   {line}".rstrip() + "\n"
                    for line in RULES.rstrip().splitlines())
    n_over = sum(1 for d in dials.values() if d.overridden)
    out = [HEADER.format(name=source.name, stem=source.target.stem,
                         serif=str(source.serif).lower(), style=source.style,
                         style_class=source.style_class,
                         renderer=source.renderer,
                         alternates=("none" if not source.alternates
                                   else " ".join(source.alternates)),
                         rules=rules, n_overrides=n_over)]
    out.append(f"name: {source.name}\n")
    out.append(f"version: {source.version}\n")
    out.append(f"seed: {source.seed}\n")
    out.append(f"renderer: {source.renderer}\n")
    out.append(f"serif: {str(source.serif).lower()}\n")
    out.append(f"style: {source.style}\n")
    if source.axes:
        out.append("axes:\n")
        for name in sorted(source.axes):
            geared = sorted(k for k, d in dials.items() if d.axis == name)
            pinned = sorted(k for k, d in dials.items()
                            if d.overridden and "pinned off-axis" in d.note)
            out.append(f"  {name}: {_fmt(source.axes[name])}"
                       f"  # <- source spec; gears {len(geared)} dial(s), "
                       f"{len(pinned)} pinned off-axis\n")

    def emit(block: str, order: list[str] | None = None) -> None:
        keys = [k for k in dials if k.split(".")[0] == block]
        if not keys:
            return
        out.append(f"{block}:\n")
        for key in (order or keys):
            if key not in dials:
                continue
            dial = dials[key]
            leaf = key[len(block) + 1:]
            out.append(_line(leaf, dial, indent=2))

    emit("metrics", [f"metrics.{k}" for k in
                     ("upm", "x_height", "cap_height", "ascender", "descender",
                      "overshoot")])
    emit("weights", [f"weights.{k}" for k in ("stem", "cap_stem", "contrast",
                                              "stress")])
    width_keys = sorted(k for k in dials if k.startswith("widths."))
    out.append("widths:\n")
    for key in width_keys:
        out.append(_line(key[len("widths."):], dials[key], indent=2))

    for block in ("roles", "cap_roles", "terminal_roles",
                  "cap_terminal_roles"):
        keys = sorted(k for k in dials if k.startswith(block + "."))
        if not keys:
            continue
        out.append(f"{block}:\n")
        groups: dict[str, list[str]] = {}
        for key in keys:
            groups.setdefault(key.split(".")[1], []).append(key)
        for role in sorted(groups):
            # A role every one of whose dials an axis geared states NOTHING:
            # its lines are comments, and `crossbar:` with only comments under
            # it is an empty mapping the loader rejects.  The gearing is still
            # written -- above the next role that does state something, or at
            # the end of the block -- so nothing is lost but the empty key.
            body = [_line(key.split(".", 2)[2], dials[key], indent=4)
                    for key in groups[role]]
            if all(dials[key].axis for key in groups[role]):
                out.extend(line.replace("    # ", "  # ", 1) for line in body)
                continue
            out.append(f"  {role}:\n")
            out.extend(body)

    if source.alternates:
        out.append("alternates: [" + ", ".join(source.alternates) + "]\n")
    else:
        out.append("alternates: []\n")
    if source.derivations:
        out.append(f"derivations: {{prefer: {source.derivations}}}\n")

    tun = sorted(k for k in dials if k.startswith("tunables."))
    if tun:
        out.append("tunables:\n")
        for key in tun:
            out.append(_line(key[len("tunables."):], dials[key], indent=2,
                             signed=True))

    for block in ("counters", "spacing", "kerning"):
        keys = [k for k in dials if k.startswith(block + ".")]
        if not keys:
            continue
        out.append(f"{block}:\n")
        for key in sorted(keys, key=_spacing_order):
            out.append(_line(key[len(block) + 1:], dials[key], indent=2))

    if reach:
        # R7's reading for the glyphs a class crown step places: the step's
        # row is an offset over the INK width, from the ink centre, and the
        # resolver converts it into the body frame with this reach.
        out.append("reach:\n")
        for name in sorted(reach):
            left, right = reach[name]
            out.append(f"  {name}: [{_fmt(left)}, {_fmt(right)}]  # font units "
                       f"the {source.renderer} renderer draws past the body, "
                       f"left and right (R7)\n")

    out.append("renderer_params:\n")
    if source.renderer_params:
        for plugin in sorted(source.renderer_params):
            body = dict(source.renderer_params[plugin])
            held: dict[str, str] = {}
            if plugin == "serif":
                # the serif renderer's rule 10: a slab's reach is a length
                # of the style at its own weight, so the genome states the
                # stems its reach dials are read in -- its own weights,
                # which a later change of weight leaves where they are
                for key, path in (("reach_stem", "weights.stem"),
                                  ("cap_reach_stem", "weights.cap_stem")):
                    dial = dials.get(path)
                    if dial is not None and dial.value is not None \
                            and key not in body:
                        body[key] = dial.value
                        held[key] = path
            if not body:
                out.append(f"  {plugin}: {{}}\n")
                continue
            out.append(f"  {plugin}:\n")
            for key in sorted(body):
                note = (f"  # the style's own {held[key]}: the stem its "
                        f"slab reaches are a length of (rule 10)"
                        if key in held else "")
                out.append(f"    {key}: {_fmt(body[key])}{note}\n")
    else:
        out.append(f"  {source.renderer}: {{}}\n")
    return "".join(out)


_SPACING_ORDER = ("method", "area", "depth", "band", "word_space",
                  "x_flat", "x_round", "x_diagonal", "x_open",
                  "cap_flat", "cap_round", "cap_diagonal", "cap_open",
                  "spanning", "model", "max", "tolerance")


def _spacing_order(key: str) -> tuple[int, str]:
    leaf = key.split(".", 1)[1]
    head = leaf.split(".")[0]
    try:
        return (_SPACING_ORDER.index(head), leaf)
    except ValueError:
        return (99, leaf)


def _line(leaf: str, dial: Dial, indent: int, signed: bool = False) -> str:
    pad = " " * indent
    if "." in leaf and leaf.split(".")[-1].isdigit():
        return ""                     # list members are emitted by their head
    value = dial.value
    if dial.axis:
        # A GEARED DIAL IS A COMMENT.  `axes:` above is the statement; writing
        # the number here as well is exactly what the loader refuses, because
        # a genome may not be silent about whether it meant the axis or a pin.
        out = [f"{pad}# {leaf}: {value:.6g}  <- {dial.note}\n"]
        return "".join(out)
    if dial.literal:
        note = f"OVERRIDE {dial.note}"
        lines = _wrap(note, 74 - indent)
        out = [f"{pad}{leaf}: {value}  # {lines[0]}\n"]
        for extra in lines[1:]:
            out.append(f"{pad}{' ' * (len(leaf) + 2)}# {extra}\n")
        return "".join(out)
    if value == "omit":
        # An override may REMOVE a dial: the genome states nothing here, and
        # the reason says why the population's own reading is not stated.
        out = [f"{pad}# {leaf}: NOT STATED (override)\n"]
        for extra in _wrap(dial.note, 72 - indent):
            out.append(f"{pad}#   {extra}\n")
        return "".join(out)
    if dial.stems is not None:
        # A STEM MULTIPLE IS STATED AS ONE, so it stays one when the stem
        # moves; the loader computes the em value the note reports.
        text = f"stems({dial.stems!r})"
    elif isinstance(value, list):
        text = "[" + ", ".join(_fmt(v) for v in value) + "]"
    elif signed and isinstance(value, (int, float)):
        text = ("+" if value >= 0 else "") + _fmt(value)
    else:
        text = _fmt(value)
    body = f"{pad}{leaf}: {text}"
    tag = "OVERRIDE" if dial.overridden else "<-"
    note = dial.note
    if dial.overridden and dial.row and dial.row != "none":
        note = f"row {dial.row}; {note}"
    elif dial.overridden:
        note = f"no row; {note}"
    lines = _wrap(f"{tag} {note}", 74 - indent)
    out = [f"{body}  # {lines[0]}\n"]
    for extra in lines[1:]:
        out.append(f"{pad}{' ' * (len(leaf) + 2)}# {extra}\n")
    return "".join(out)


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

#: R8's bar: a name's mean honours a member when it lies within this many of
#: the member's own class sd of the member's reading -- the decision rule
#: every pre-registered probe here states ("a build honours a row when its
#: reading lies within its class's sd of the class mean").
HONOURED_SD = 1.0
#: R7's fixed point: the reach is re-read at the widths it produced until no
#: glyph's moves by more than the same one frame unit (a stem landing on the
#: other side of a unit's rounding moves it 0.8), or this many passes.
REACH_SETTLED = REACH_TOLERANCE
REACH_PASSES = 6


def reach_past_body(text: str, renderer: str,
                    glyphs: list[str]) -> dict[str, float]:
    """R7: per glyph, the ink ``renderer`` draws past the body, left + right.

    ``text`` is a generated genome; it is loaded, the named glyphs resolved
    and drawn exactly as a build draws them (renderer params injected,
    outlines cleaned), once by ``renderer`` and once by :data:`BODY_RENDERER`,
    and each side's ink beyond the body's own ink, or beyond the frame
    where that ink stands past it, is read
    (:func:`phene_type.build.reach.reach_sides`, which says how).  The body
    is the STROKES' ink, not the frame: a glyph whose one stroke stands
    centred in a wider frame (the I) has slabs past its stem and none past
    its frame.  A side within :data:`REACH_TOLERANCE` reads zero.
    """
    if renderer == BODY_RENDERER:
        return {}
    import tempfile                                     # noqa: PLC0415

    from phene_type import api                          # noqa: PLC0415
    from phene_type.build import reach                  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "genome.yaml"
        path.write_text(text)
        genome = api.load_genome(path)
        resolved = api.resolve(api.load_corpus(), genome, glyphs=glyphs)
    sides = reach.reach_sides(resolved.glyphs, genome, renderer)
    return {name: round(left + right, 1)
            for name, (left, right) in sides.items()}


def crown_step_reach(text: str, renderer: str
                     ) -> dict[str, tuple[float, float]]:
    """R7's reading, side by side, for the glyphs a class crown step places.

    The crown step's row (``b_crown_offset_over_ink_width``) is an offset
    from the INK centre over the INK width; the resolver places the crown in
    the body and converts the row with each such glyph's own reach, left and
    right (``resolve._step``).  ``text`` is a generated genome; the glyphs are
    the ones its drawn alternates place by ``beside()``
    (``resolve.class_step_glyphs``), drawn exactly as a build draws them
    (:func:`phene_type.build.reach.reach_sides`).  Empty for a renderer that
    draws nothing past the body.
    """
    if renderer == BODY_RENDERER:
        return {}
    import tempfile                                     # noqa: PLC0415

    from phene_type import api                          # noqa: PLC0415
    from phene_type.build import reach                  # noqa: PLC0415
    from phene_type.resolver.resolve import class_step_glyphs  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "genome.yaml"
        path.write_text(text)
        genome = api.load_genome(path)
        corpus = api.load_corpus()
        glyphs = list(class_step_glyphs(corpus, genome))
        if not glyphs:
            return {}
        resolved = api.resolve(corpus, genome, glyphs=glyphs)
    sides = reach.reach_sides(resolved.glyphs, genome, renderer)
    return {name: (round(left, 1), round(right, 1))
            for name, (left, right) in sides.items()}


def generate_one(source: Source, rows, members, declared, corrected, ledger,
                 controls, order) -> tuple[dict[str, Dial], str]:
    """One genome, R7's reach read to its fixed point."""
    measured = sorted({g for name, glyphs in members.items()
                       for g in glyphs if g in WIDTH_ROWS
                       and WIDTH_ROWS[g][0] in rows})
    reach: dict[str, float] = {}
    crown: dict[str, tuple[float, float]] = {}
    for _ in range(REACH_PASSES):
        dials = Generator(source, rows, members, reach).run(
            declared, corrected, ledger, controls, order)
        text = render(source, dials, crown)
        again = reach_past_body(text, source.renderer, measured)
        crown_again = crown_step_reach(text, source.renderer)
        if all(abs(again.get(g, 0.0) - reach.get(g, 0.0)) <= REACH_SETTLED
               for g in set(again) | set(reach)) \
                and set(crown_again) == set(crown) \
                and all(abs(a - b) <= REACH_SETTLED
                        for g in crown for a, b in zip(crown[g], crown_again[g])):
            return dials, text
        crown = crown_again
        # Only a reach that moved past the tolerance is taken again; one
        # within it stands as it was read, so a pass another glyph needs
        # does not shift every other glyph's width by its rounding.
        reach = {g: (again.get(g, 0.0)
                     if abs(again.get(g, 0.0) - reach.get(g, 0.0))
                     > REACH_SETTLED else reach[g])
                 for g in set(again) | set(reach)
                 if abs(again.get(g, 0.0) - reach.get(g, 0.0)) > REACH_SETTLED
                 or g in reach}
    raise RuntimeError(f"{source.name}: R7's reach did not settle in "
                       f"{REACH_PASSES} passes")


def generate_all() -> dict[Path, tuple[Source, dict[str, Dial], str]]:
    rows = population()
    members = width_members()
    declared = declared_tunables()
    corrected = corrected_controls()
    ledger = loader.load_corpus().observations
    controls = control_rows()
    order = correction_sequence(ledger)
    out = {}
    for source in sources():
        dials, text = generate_one(source, rows, members, declared,
                                   corrected, ledger, controls, order)
        out[source.target] = (source, dials, text)
    return out


#: The tier -> width-name map, kept here because ``--f7-widths`` is the one
#: thing that has to know both spellings: three groups the population isolates keep a group name, thirteen one-glyph
#: tiers become that glyph's own width dof, and fourteen groups the population
#: does not isolate become a root dof plus a relation per other member.
GR7_WIDTH_NAMES = {
    "cap_body_06": "cap_narrow", "cap_body_07": "cap_upright",
    "cap_body_08": "cap_wide",
    "body_01": "apostrophe@width", "body_02": "i@width",
    "body_03": "period@width", "body_04": "colon@width",
    "body_05": "quoteright@width", "body_06": "j@width",
    "body_07": "parenleft@width", "body_08": "hyphen@width",
    "body_09": "f@width", "body_10": "t@width",
    "body_11": "quotedblright@width", "body_12": "question@width",
    "body_13": "n@width", "body_14": "b@width", "body_15": "a@width",
    "body_16": "endash@width", "body_17": "o@width", "body_18": "m@width",
    "body_19": "emdash@width", "cap_body_01": "I@width",
    "cap_body_02": "one@width", "cap_body_03": "J@width",
    "cap_body_04": "L@width", "cap_body_05": "E@width",
    "cap_body_09": "A@width", "cap_body_10": "M@width",
    "cap_body_11": "W@width",
}


def f7_widths(ref: str = "HEAD") -> int:
    """The F7 condition, asserted per width name and per genome.

    Reads each tracked genome's ``proportions:`` block at ``ref`` out of
    ``git archive <ref>`` -- so the working tree cannot flatter the answer --
    and compares it to what this generator now writes, through
    :data:`GR7_WIDTH_NAMES`, at **exact float equality**.  Not a tolerance:
    the derivation rule did not change, only the name it is keyed by, so any
    difference at all would mean the partition moved.
    """
    import io
    import subprocess
    import tarfile

    blob = subprocess.run(["git", "archive", ref, "genomes"], cwd=REPO,
                          check=True, capture_output=True).stdout
    before: dict[str, dict] = {}
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for member in tar.getmembers():
            if not member.name.endswith(".yaml") or "/sources/" in member.name:
                continue
            body = yaml.safe_load(tar.extractfile(member).read().decode())
            if body and "proportions" in body:
                before[Path(member.name).stem] = body["proportions"]

    bad, checked = [], 0
    for target, (_source, dials, _text) in sorted(generate_all().items()):
        stem = target.stem
        old = before.get(stem)
        if old is None:
            bad.append(f"{stem}: no pre-batch proportions block at {ref}")
            continue
        new = {k[len("widths."):]: d.value
               for k, d in dials.items() if k.startswith("widths.")}
        want = {GR7_WIDTH_NAMES[tier]: value for tier, value in old.items()}
        if set(want) != set(new):
            bad.append(f"{stem}: key sets differ -- only before "
                       f"{sorted(set(want) - set(new))}, only after "
                       f"{sorted(set(new) - set(want))}")
            continue
        for key in sorted(want):
            checked += 1
            if float(want[key]) != float(new[key]):
                bad.append(f"{stem}.{key}: {new[key]!r} != {want[key]!r}")
    print(f"F7 widths: {checked} (genome x width name) pairs compared at "
          f"exact float equality against {ref}")
    if bad:
        print("FAILED:", file=sys.stderr)
        for line in bad:
            print("  " + line, file=sys.stderr)
        return 1
    print("every replacement equals the value it replaces, exactly")
    return 0


def _bootstrap(name: str) -> int:
    """Seed a source spec's ``overrides:`` from the genome it replaces.

    Not part of the derivation: a one-shot scaffold for first writing a
    source spec.  It prints every dial the population does not reach,
    with the value the tracked genome carries and a reason field to fill in --
    which is the point, because a reason is a measurement and a tool cannot
    write one.
    """
    rows = population()
    members = width_members()
    declared = declared_tunables()
    source = next((s for s in sources() if s.name == name), None)
    if source is None:
        print(f"no source spec named {name!r}", file=sys.stderr)
        return 1
    ledger = loader.load_corpus().observations
    dials = Generator(source, rows, members).run(
        declared, corrected_controls(), ledger, control_rows(),
        correction_sequence(ledger))
    tracked = yaml.safe_load(source.target.read_text())

    def flat(node, prefix=""):
        out = {}
        if isinstance(node, dict):
            for key, value in node.items():
                out.update(flat(value, f"{prefix}{key}."))
        elif isinstance(node, list) and node and not isinstance(node[0], dict):
            out[prefix[:-1]] = node
        else:
            out[prefix[:-1]] = node
        return out

    have = flat(tracked)
    skip = {"name", "version", "seed", "renderer", "serif", "style",
            "alternates", "derivations.prefer"}
    print("overrides:")
    for path in sorted(have):
        if path in skip or path.startswith("renderer_params."):
            continue
        dial = dials.get(path)
        if dial is not None and dial.value is not None and not dial.overridden:
            continue
        value = have[path]
        note = (dial.note if dial is not None else
                "the population states no row for this dial")
        print(f"  {path}:")
        print(f"    value: {value!r}")
        print(f"    row: none")
        print(f"    reason: \"TODO -- {note}\"")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="exit 1 unless regeneration is the identity")
    parser.add_argument("--write", action="store_true", help="rewrite them")
    parser.add_argument("--diff", action="store_true",
                        help="per dial, what would change")
    parser.add_argument("--rules", action="store_true",
                        help="print the derivation rules and exit")
    parser.add_argument("--overrides", action="store_true",
                        help="list every override, per genome")
    parser.add_argument("--f7-widths", metavar="REF", nargs="?", const="HEAD",
                        help="assert every width equals the ordinal "
                             "tier it replaced, per genome, against REF")
    parser.add_argument("--bootstrap", metavar="NAME",
                        help="print an overrides: block for NAME, seeded from "
                             "the tracked genome, for every dial the "
                             "population does not reach")
    args = parser.parse_args(argv)

    if args.rules:
        print(RULES)
        return 0

    if args.f7_widths:
        return f7_widths(args.f7_widths)

    if args.bootstrap:
        return _bootstrap(args.bootstrap)

    built = generate_all()

    if args.overrides:
        for target, (source, dials, _text) in sorted(built.items()):
            over = [d for d in dials.values() if d.overridden]
            print(f"== {source.name} ({len(over)} override(s)) ==")
            for dial in sorted(over, key=lambda d: d.path):
                row = dial.row if dial.row and dial.row != "none" else "no row"
                print(f"  {dial.path:<34} {_fmt(dial.value):>10}  [{row}]")
                for line in _wrap(dial.note, 68):
                    print(f"      {line}")
        return 0

    if args.diff:
        import difflib
        bad = 0
        for target, (_source, _dials, text) in sorted(built.items()):
            old = target.read_text() if target.exists() else ""
            if old == text:
                continue
            bad += 1
            print(f"--- {target.relative_to(REPO)}")
            for line in difflib.unified_diff(old.splitlines(True),
                                             text.splitlines(True),
                                             "tracked", "generated"):
                sys.stdout.write(line)
        return 1 if bad else 0

    if args.write:
        for target, (_source, _dials, text) in sorted(built.items()):
            target.write_text(text)
            print(f"wrote {target.relative_to(REPO)}")
        return 0

    stale = []
    for target, (_source, _dials, text) in sorted(built.items()):
        same = target.exists() and target.read_text() == text
        print(f"{'OK  ' if same else 'DIFF'} {target.relative_to(REPO)}")
        if not same:
            stale.append(target)
    if args.check and stale:
        print(f"\ngenerate --check: {len(stale)} genome(s) are not what the "
              f"population and their source spec generate", file=sys.stderr)
        return 1
    if args.check:
        print("\ngenerate --check: every shipped genome regenerates exactly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
