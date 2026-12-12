"""The declared crossings: presentation parameters the resolver reads (§5).

The stage system stands on an honest footing.  A stage
tag names a parameter's **primary locus** -- the stage whose output expresses
its intent -- and it is a classification, not an isolation guarantee.  The
guarantees are carried by an enumerated **bridge list**: the declared
crossings where the resolver legitimately reads presentation-tagged
parameters.  Everything off the bridge list is isolation-guaranteed, and F12
tests exactly that.

Two bridges, both real in the shipped resolver, both named here:

``nominal-ink``
    ARCHITECTURE §7.1's weight law plus the overshoot policy.  Read by the
    resolver's ink fixed point and frame construction because the language
    deliberately states some facts in the ink domain (V2 §3.4-3.6).

``terminal-shear``
    Read by the terminal-inset stage, which shortens centrelines to their cut
    planes: the terminal's *dressing* is rendered ink, so its primary locus is
    still presentation, but the cut plane's position is skeleton work and the
    tag alone must not promise otherwise.  Measured: ``terminal.style`` moves
    resolved skeletons in 50 of 64 glyphs, by up to 47.5 font units on H.

    The trio is read **per terminal**, scoped by the anatomy role of the
    stroke it ends (``Genome.terminal_roles``).  A scope is not a parameter,
    so the same three names cross however many terminals there are, which is
    what keeps the stage crossing countable.

The crossing is therefore **wider than "narrow"**, and this module says so:
ten presentation parameters reach the resolver.  That is not a leak to be
wished away -- it is the measured shape of the three-stage workflow, in which
presentation participates in shape exactly where the description states an
ink-domain fact or a stroke ends at a cut.  The discipline is the
enumeration: **a presentation parameter reaches ``resolver/`` through this
module or not at all, and growing the bridge list is a spec edit, not a
convenience.**

One reading crosses beside the parameters, and is not one: ``Genome.reach``,
the ink the genome's own renderer draws past a glyph's body (R7's reading,
generated, never a dial).  A class crown step is a row read over the INK
width, from the ink centre, and the resolver places in the body, so the step
is converted with that reach (:func:`ink_reach`).  It is read here, like the
parameters, so that every way presentation reaches shape is in one module.

One exemption, stated by name rather than inferred: the resolver's verbatim
copy of the parameter environment into ``StyleSlice`` is how presentation
values *reach* renderers.  That is plumbing, not consumption, and F12 exempts
it explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from phene_type.model.description import Genome

__all__ = [
    "BRIDGES",
    "NOMINAL_INK",
    "TERMINAL_SHEAR",
    "TerminalPolicy",
    "bowl_weight",
    "cap_stem_weight",
    "contrast",
    "crossbar_weight",
    "dot_width",
    "ink_reach",
    "overshoot",
    "shoulder_fall",
    "shoulder_rise",
    "shoulder_taper",
    "stem_weight",
    "stress",
    "terminal_policy",
]

#: The ``nominal-ink`` bridge, enumerated (§5.2).
#:
#: ``dot.width`` belongs here because it declares ``bridge: nominal-ink`` in
#: ``corpus/params.yaml`` and is read by :func:`dot_width`: every parameter
#: the resolver reads must appear, or the list is not the complete one the
#: module docstring promises.
NOMINAL_INK = ("weights.stem", "weights.cap_stem", "weights.contrast",
               "weights.stress", "bowl.weight", "crossbar.weight", "shoulder.taper",
               "metrics.overshoot", "dot.width")
#: The ``terminal-shear`` bridge, enumerated (§5.2, B3).
TERMINAL_SHEAR = ("terminal.style", "terminal.shear_reference", "terminal.angle")
#: The complete bridge list.  Nothing else crosses.
BRIDGES: Mapping[str, tuple[str, ...]] = {"nominal-ink": NOMINAL_INK,
                                          "terminal-shear": TERMINAL_SHEAR}

ParamValue = float | str


# ---------------------------------------------------------------------------
# nominal-ink
# ---------------------------------------------------------------------------

def stem_weight(genome: Genome) -> float:
    """``weights.stem`` -- the weight law's base (ARCHITECTURE §7.1)."""
    return float(genome.weights["stem"])


def cap_stem_weight(genome: Genome) -> float | None:
    """``weights.cap_stem``, or ``None`` where the genome does not set one.

    Caps are styled differently in real fonts, so the genome carries a
    cap-only overlay; a genome that does not declare one takes the lowercase
    stem, which is what ``None`` means here.
    """
    if "cap_stem" not in genome.weights:
        return None
    return float(genome.weights["cap_stem"])


def contrast(genome: Genome) -> float:
    """``weights.contrast`` -- the thin/thick law the ink pass consults."""
    return float(genome.weights["contrast"])


def stress(genome: Genome) -> float:
    """``weights.stress`` -- the angle, in degrees, the weight law tilts a
    round's axis by (``model/weight.py``), or 0 where the genome states
    none: 0 is the vertical axis, the identity, and not a style opinion."""
    return float(genome.weights.get("stress", 0.0))


def overshoot(genome: Genome) -> ParamValue:
    """``metrics.overshoot`` -- the overshoot policy, read by frame building.

    Returned **uncoerced**: the policy may be a number or a keyword, and
    reading it through this module may not change a value's type any more
    than it may change its number.
    """
    return genome.metrics["overshoot"]


def bowl_weight(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``bowl.weight`` -- rounds are drawn heavier to look equal."""
    return float(environment["bowl"]["weight"])


def crossbar_weight(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``crossbar.weight`` -- the bar that closes e's eye, against the stem."""
    return float(environment["crossbar"]["weight"])


def dot_width(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``dot.width`` -- the dot device's ink width, in lowercase stems."""
    return float(environment["dot"]["width"])


def shoulder_taper(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``shoulder.taper`` -- weight along the arch, replacing the contrast law."""
    return float(environment["shoulder"]["taper"])


def shoulder_rise(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``shoulder.rise_weight`` -- the arch's weight where it travels straight up."""
    return float(environment["shoulder"]["rise_weight"])


def shoulder_fall(environment: Mapping[str, Mapping[str, ParamValue]]) -> float:
    """``shoulder.fall_weight`` -- the arch's weight where it travels straight down."""
    return float(environment["shoulder"]["fall_weight"])


def ink_reach(genome: Genome, name: str) -> tuple[float, float]:
    """``Genome.reach`` for one glyph: ``(left, right)`` font units of ink the
    genome's own renderer draws past its body, ``(0, 0)`` where none."""
    left, right = genome.reach.get(name, (0.0, 0.0))
    return (float(left), float(right))


# ---------------------------------------------------------------------------
# terminal-shear
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TerminalPolicy:
    """The terminal trio, read once and passed as one thing.

    Three parameters that are never useful apart: a terminal's dressing, the
    plane it is cut on, and the deviation from that plane.  Reading them
    together at one site is what makes the crossing countable: read separately
    they are three or four reads that no enumeration can hold.
    """

    style: str
    shear_reference: str
    angle: float


def terminal_policy(environment: Mapping[str, Mapping[str, ParamValue]],
                    terminal_roles: Mapping[str, Mapping[str, ParamValue]]
                    | None = None,
                    role: str | None = None) -> TerminalPolicy:
    """The ``terminal-shear`` bridge, in one read, for ONE terminal.

    ``terminal_roles`` is the genome's per-stroke-role overlay
    (``Genome.terminal_roles``) and ``role`` the anatomy role
    of the stroke this terminal ends.  The overlay is applied over the
    face-level ``terminal`` block, so an unlisted role -- and every genome
    that declares no overlay at all -- reads exactly what it read before.

    The crossing does not grow: the same three names cross, and ``role`` is a
    *scope*, not a parameter.  It is keyed by anatomy role and never by glyph,
    which is what keeps the resolver letter-blind (§13.0.2, F9).
    """
    block = dict(environment["terminal"])
    if role is not None and terminal_roles:
        block.update(terminal_roles.get(role, {}))
    return TerminalPolicy(style=str(block["style"]),
                          shear_reference=str(block["shear_reference"]),
                          angle=float(block["angle"]))
