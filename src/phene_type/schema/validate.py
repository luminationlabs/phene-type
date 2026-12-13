"""DESCRIPTION-SPEC §10 validation.

Six rule groups, in the spec's own order:

1. strict schema — the loader's job, enforced when the files are read;
2. graph well-formedness — references exist, node kind matches graph degree,
   ``line`` through-nodes are collinear, ``loop`` edges carry no ``from``/``to``,
   ``via`` appears exactly where it is required;
3. placement — every value parses and every ``$role.param`` is registry-known,
   loop boxes are well ordered, an ``aperture`` counter has exactly one opening;
4. identity — counter counts by type, role multiset (duplicates significant),
   terminal count and inflection count against ``corpus/identity.yaml``;
5. alternate conflicts and genome fit — strong constraints hold, every corpus
   width name exists in the genome, spacing is solvable;
6. budget — the structural-line count, counted on the
   **authored** body (§8.0 / ledger 18: a ``construction:`` glyph
   costs its construction block, not its expansion);
7. the v2 constructs — :mod:`phene_type.schema.validate_constructs`, whose
   rules need only the parsed corpus (the structural centre, is/like,
   well-posedness, the tunable gate, the aperture binding);
8. §10.7's coarse vocabulary — :mod:`phene_type.schema.lint`, wired here
   behind :data:`LINT_GATE_ENABLED`.

Rules that need constructed geometry (the arch blend point relative to an arch
through-node, loop through-node projection distance) are checked by the
resolver, which is where the geometry exists; they raise or warn from there.

Every finding is a :class:`~phene_type.model.errors.Diagnostic`; nothing here
raises until :func:`validate_or_raise` collects them, so one run reports every
problem in a corpus rather than the first.
"""

from __future__ import annotations

from pathlib import Path

from typing import Iterable, Sequence

from phene_type.model.description import (
    Corpus,
    Genome,
    Character,
    NodeRef,
    ParamRegistry,
    Alternate,
    Waypoint,
)
from phene_type.model.errors import Diagnostic, ValidationError
from phene_type.model.placement import PlacementValue
from phene_type.model.placement_constructs import Crossing
from phene_type.schema.envelopes import (check_inside_corner, check_tunables,
                                         generic_name_findings)
from phene_type.schema.validate_constructs import (
    check_v2,
    check_v2_genome,
    pending_expansion,
)

__all__ = [
    "BUDGET_PER_ALTERNATE",
    "BUDGET_ROUND_LETTER",
    "BUDGET_TOTAL_DEFAULTS",
    "COLLINEAR_TOLERANCE",
    "LETTER_LEVEL_AUTHORED_BLOCKS",
    "count_authored_lines",
    "count_structural_lines",
    "effective_alternates",
    "VALIDATION_LEVELS",
    "validate",
    "alternate_candidates",
    "validate_or_raise",
]

#: Character-level blocks the v2 budget counts as authored body (§8.0, ledger 18).
LETTER_LEVEL_AUTHORED_BLOCKS = ("asserts", "construction", "devices")
#: The §10.7 coarse-literal gate (F4).  An off-grid literal with
#: no evidence tag is an ERROR.
LINT_GATE_ENABLED = True
#: The rule the gate runs.  ``"v2"``: a measurement recorded in a YAML COMMENT
#: counts for nothing, which is V2 §2.0 item 18's reading of §10.7.  The
#: comment-exception reading, ``spec-10.7``, is not a gate and is kept only as
#: a calibration.
LINT_RULE = "v2"

#: F10, the no-magnitudes gate.  A description carries
#: structure, relations and named degrees of freedom, and no magnitudes.
#: Both halves run -- the
#: parser's walk of every authored scalar, and the comment-stripped grep
#: sweep that shares no code with it.
MAGNITUDE_GATE_ENABLED = True
#: F12, stage isolation (§5.3).  Grep half: renderers
#: read no shape-stage parameter, and the resolver reads presentation-stage
#: parameters only through the required bridge accessor.  The behavioural
#: half needs two resolved genomes and lives in the suite.
STAGE_GATE_ENABLED = True
#: F13, identity-layer purity (§9): identity carries
#: cardinalities and role names, the residual numeric list of §8 is
#: exhaustive, and a ``universal()`` claim without its INVARIANT row is a
#: ``steering-update`` finding rather than an identity one.
IDENTITY_PURITY_GATE_ENABLED = True
#: F11, observation-ledger integrity (§1.2).  Its shape rules are load errors;
#: what gates here is the corpus-wide half -- orphans, subjects, kind/verdict
#: agreement, control targets -- plus §8's unmeasured-row baseline, which is
#: the marks debt conserved and may not grow.
LEDGER_GATE_ENABLED = True

#: Degree a declared junction kind implies (ARCHITECTURE §5.1).  Every row is
#: an exact number, never a minimum -- except ``star``, below, which is the
#: one kind whose sentence is a count and not a shape: five or more strokes
#: meeting at one point (the asterisk's five or six spokes).
_JUNCTION_DEGREE = {
    "tangent": 2, "joint": 2, "apex": 2, "vertex": 2,
    "branch": 3, "tee": 3, "cross": 4,
}
#: The one kind stated as a minimum: a ``star`` has at least this many
#: edge-ends at the node.
_STAR_MIN_DEGREE = 5
#: ``line`` through-node collinearity tolerance, fraction of the span (§3.2).
COLLINEAR_TOLERANCE = 0.02
#: Budget caps (DESCRIPTION-SPEC §10.6).
#:
#: The per-alternate cap stops any single glyph from being over-described.
#: 45 is the MINIMUM that fits the corpus's most expensive alternate,
#: `question/plain` (B/plain is next at 42), so it buys room for a measured
#: waypoint and licenses no general sprawl.  Raising it is a deliberate act.
BUDGET_PER_ALTERNATE = 45
BUDGET_ROUND_LETTER = 8
#: The TOTAL cap (DESCRIPTION-SPEC §10.6) is a budget on the corpus's total
#: structural lines, so it moves with the corpus's SIZE or it becomes a cap on
#: how many letters a font may have.  What it is really about is the per-glyph
#: average, which it holds at about 17.7 lines a glyph; the per-alternate cap
#: above is the one that stops any single glyph from being over-described.
#:
#: **1401 -> 1405.**  The grammar that states a meeting's POSITION --
#: `meets: {at:, host:, around:}` -- costs exactly four structural
#: lines: one `meets:` line on each of the four meeting-bearing edges whose
#: block-style body has no line to inline it into (six's `arc`, nine's `arc`,
#: g's `ear`, g's `link`; Q's `tail` is a flow mapping and absorbed its own at
#: no cost, and g's `link` states BOTH its ends in that one line).  The cap is
#: raised by exactly that and no more -- the per-glyph average it is really
#: about goes 17.73 -> 17.78 -- and what the corpus bought with the four lines
#: is FOUR NUMBERS OFF THE LEDGER: the ten crossing seeds spelled six meeting
#: positions in two numbers apiece, and a point on a ring has one degree of
#: freedom.  A cap that may only rise for a construct that pays for itself in
#: the ledger is still a ratchet.
#:
#: **1405 -> 1481.**  Phase 8's batches 1 and 2 add six characters -- the
#: straight double quote, the grave, the low line, the bar, the solidus and
#: its mirror -- costing 71 authored lines between them (28, 15, 8, 8, 8 and
#: `backslash`'s 4, which is its `construction:` block and nothing else),
#: plus the 5 the `devices:` block `apostrophe` now exports costs.  That is
#: 11.8 a character against the corpus's own 17.5 average: every one of them
#: is one stroke, or one stroke welded twice.  The cap rises with the
#: CHARACTER COUNT and not with what any character may spend -- the
#: per-alternate cap above is untouched, and the per-character average FALLS,
#: 17.49 -> 17.15 -- and it rises by exactly the 76 lines they cost, so the
#: ratchet's own headroom over the widest genome's selection (23 lines, the
#: humanist's, which takes the tailed `l` and the single-storey `a`) is
#: where it was.  76 is well under the 106 a strictly proportional rise
#: (1405 x 85 / 79) would have allowed.
#:
#: **1481 -> 1575.**  Phase 8's batch 3 adds six more -- the plus sign, the
#: equals sign, the two angle brackets, the circumflex and the tilde --
#: costing 94 structural lines between them (16, 24, 13, `greater`'s 4, which
#: is its `construction:` block and nothing else, 16 and the tilde's 21 for a
#: curve with three waypoints, each stating its tangent).  That is 15.7 a
#: character against the corpus's own 16.9 average, so the per-character
#: average falls again, 16.93 -> 16.84 over the selected defaults.  The cap
#: rises by exactly the 94 lines they cost -- the per-alternate cap above is
#: untouched and the ratchet's own headroom over the widest genome's
#: selection (23 lines, the humanist's, which takes the tailed `l` and the
#: single-storey `a`) is where it was.
#:
#: **1575 -> 1631.**  Phase 8's batch 4 adds the two fences and their
#: mirrors, costing 56 structural lines: `bracketleft` 19 (a stem and two
#: arms, each arm stating its row at both ends), `braceleft` 29 (two
#: S-curves with one stated waypoint each, written out because a generated
#: half may reflect only about a structural centre and the cusp's height is
#: measured) and the two `construction:` blocks at 4.  Every genome's
#: selection rises by the same 56, so the cap rises by 56 and sits, as it
#: did, exactly on the widest selection, the humanist's.
#:
#: **1631 -> 1682.**  Phase 8's batch 5 adds the number sign (28 structural
#: lines: two leaning uprights, two bars, four crossings and their generated
#: images) and the percent sign (26: two rings' boxes and a diagonal).  The
#: widest shipped selection, the humanist's, reads 1660 by the budget's own
#: total, and the cap sits 22 above it, as it did: that is the room the two
#: test letters `tests/test_transform_alternate.py` adds to the corpus take
#: when they join a selection, and the cap is the bar they are held to too.
#:
#: **1682 -> 1703.**  Phase 8's batch 6 adds the asterisk's default form (21
#: structural lines: a star hub, five spokes and the mirror that generates
#: the left tips); its six-pointed alternate is an alternate and does not
#: join a default selection.  The widest selection with the two
#: transform-alternate test letters reads 1703, and the cap is that.
#:
#: **1703 -> 1731.**  The dollar sign's default form is 23 structural lines
#: (a bar, its three crossings and the s's spine welded in as a device),
#: which takes the widest shipped selection, the humanist's, to 1709; the
#: cap keeps the 22 lines the transform-alternate test letters add to it.
#:
#: **1731 -> 1773.**  The at sign is 42 structural lines: an inner stem with
#: its bowl branching from it at two nodes, and a sweep through four
#: extremes.  The widest shipped selection, the humanist's, reads 1751, and
#: the cap keeps the 22 lines the transform-alternate test letters add.
#:
#: **1773 -> 1800 -> 1803.**  The ampersand is the corpus's most structural
#: glyph: a straight diagonal, the upper loop's two walls, and one bowl that
#: runs on as the arm -- four edges over two crossings, one of them measured
#: (the pinch) and one the resolver finds for itself (`crossing(diagonal,
#: bowl)`, which no member names and so bends none).  Its first landing's
#: five-edge description read 1781 and capped at 1803; the four-edge one read
#: 1778 and the cap followed it down to 1800, because a budget is a guard and
#: a guard that keeps slack it no longer needs is not guarding.  Then the at
#: sign's inner a gained the branch node its foot always had in the
#: population (`bowl.foot`, placed from the skeleton), and the widest shipped
#: selection, the humanist's, reads 1781 by the budget's own total; the cap
#: keeps the 22 lines the transform-alternate test letters add to it.
#:
#: **1803 -> 1826.**  Fourteen free ends declare their swell (`finish:
#: {swell: dof(...)}`, the teardrop terminal, 2026-10): one line per site and
#: a `terminals:` header where the alternate had none, 23 lines on the
#: humanist's selection, which reads 1804; the cap keeps the 22 lines the
#: transform-alternate test letters add, by the same rule as every landing
#: above.
#:
#: **1826 -> 1819.**  Four of those ends -- 6's top, 9's bottom, c's and e's
#: lower ends -- withdrew their swell: the serif class thins them, and the 9
#: drew a ball the population does not draw.  The humanist's selection reads
#: 1797, and the cap follows it down, because a guard that keeps slack it no
#: longer needs is not guarding.
#:
#: **1819 -> 1820.**  The nine's arc states its side's own extreme as a
#: waypoint before its bottom (`nine@arc_widest`, DESCRIPTION-SPEC §3.2), one
#: structural line.  The humanist's selection reads 1798, and the cap keeps
#: the 22 lines the transform-alternate test letters add; signed off on that
#: number (2026-11-24).
#:
#: **1820 -> 1823.**  The c's and e's lower ends declare their swell again,
#: now on class-indexed rows that let the serif class thin them and every
#: sans class not (2026-12-09): the c's plain end one line, the e's plain
#: alternate a `terminals:` header and its end, three structural lines.  The
#: humanist's selection reads 1801, and the cap keeps the 22 lines the
#: transform-alternate test letters add, by the same rule as every landing
#: above.
BUDGET_TOTAL_DEFAULTS = 1823


def alternate_candidates(letter: Character, tags: Sequence[str]) -> list[str]:
    """Every alternate of one letter whose ``tags:`` meet the asserted set (§14.4)."""
    asserted = set(tags)
    return sorted(name for name, alternate in letter.alternates.items()
                  if asserted.intersection(alternate.tags))


def effective_alternates(corpus: Corpus, genome: Genome | None) -> dict[str, str]:
    """Alternate selected for each letter, by TAG (§14.4).

    For each letter the candidates are its alternates whose ``tags:`` intersect
    the genome's asserted set: **none** selects the letter's own ``default:``,
    **exactly one** selects it, **more than one** is a validation error
    resolved by asserting a more specific tag.  Ambiguity resolves to the
    default here so the rest of the pipeline has something well-formed to work
    with; :func:`_check_genome` is what reports it.

    Nothing on this path reads a glyph name (§13.0.2, F9b): a genome says what
    kind of house it is, and each letter answers with the form that carries
    the tag.
    """
    tags = tuple(genome.alternates) if genome is not None else ()
    chosen: dict[str, str] = {}
    for name, letter in sorted(corpus.characters.items()):
        candidates = alternate_candidates(letter, tags)
        chosen[name] = candidates[0] if len(candidates) == 1 else letter.default
    return chosen


# ---------------------------------------------------------------------------
# 2. graph well-formedness
# ---------------------------------------------------------------------------

def _check_graph(letter: Character, alternate: Alternate, out: list[Diagnostic]) -> None:
    where = f"{letter.letter}/{alternate.name}"
    node_ids = set(alternate.nodes)
    for edge_id, edge in sorted(alternate.edges.items()):
        edge_where = f"{where}/edges/{edge_id}"
        if edge.form == "ring":
            if edge.from_node is not None or edge.to_node is not None:
                out.append(Diagnostic("error", "loop-endpoints", edge_where,
                                      "a loop edge is closed and must not declare "
                                      "from/to"))
        else:
            if edge.box is not None:
                out.append(Diagnostic("error", "box-on-non-loop", edge_where,
                                      "box is a loop-only field"))
            for field, value in (("from", edge.from_node), ("to", edge.to_node)):
                if value is None:
                    out.append(Diagnostic("error", "missing-endpoint", edge_where,
                                          f"{field} is required for form "
                                          f"{edge.form!r}"))
        for field, value in (("from", edge.from_node), ("to", edge.to_node)):
            if value is not None and value not in node_ids:
                out.append(Diagnostic("error", "unknown-node", edge_where,
                                      f"{field} names unknown node {value!r}"))
        for index, item in enumerate(edge.through):
            if isinstance(item, NodeRef) and item.node not in node_ids:
                out.append(Diagnostic("error", "unknown-node",
                                      f"{edge_where}/through[{index}]",
                                      f"unknown node {item.node!r}"))
        if edge.form == "arc" and edge.via is None and not edge.through:
            out.append(Diagnostic("error", "missing-via", edge_where,
                                  "an arc with no through waypoints needs via to "
                                  "pick a side"))
        if edge.form in ("line", "s_curve", "ring") and edge.via is not None:
            out.append(Diagnostic("error", "unexpected-via", edge_where,
                                  f"via is meaningless on form {edge.form!r}"))
        if edge.ends is not None:
            if edge.form != "s_curve":
                out.append(Diagnostic("error", "ends-not-an-s-curve", edge_where,
                                      f"ends: says how an s_curve's free-end "
                                      f"spans are drawn, and this edge is "
                                      f"form {edge.form!r}"))
            elif not any(node is not None and alternate.degree(node) == 1
                         for node in (edge.from_node, edge.to_node)):
                out.append(Diagnostic("error", "ends-without-a-free-end",
                                      edge_where,
                                      "ends: says how the spans to this "
                                      "edge's free ends are drawn, and both "
                                      "its ends meet another stroke"))
    for node_id, node in sorted(alternate.nodes.items()):
        node_where = f"{where}/nodes/{node_id}"
        degree = alternate.degree(node_id)
        if degree == 0:
            if isinstance(getattr(node.at_h, "form", None), Crossing):
                # A `crossing(a, b)` node is referenced by no edge BECAUSE
                # that is the construct: a node either member named would be
                # a node either member bent to reach, and §3.4a refuses it
                # (`crossing-node-of-its-own-edge`).  Its degree is four all
                # the same -- the resolver cuts both members there, and the
                # four piece-ends meet at it -- so the rule it is exempt from
                # here is the only one that reads the AUTHORED graph.
                continue
            out.append(Diagnostic("error", "orphan-node", node_where,
                                  "node is referenced by no edge"))
            continue
        if degree == 1:
            if node.junction is not None:
                out.append(Diagnostic("error", "junction-on-terminal", node_where,
                                      "junction is forbidden on a degree-1 node"))
            continue
        if node.junction is None:
            out.append(Diagnostic("error", "missing-junction", node_where,
                                  f"a degree-{degree} node must declare a junction "
                                  f"kind"))
            continue
        if node.terminal is not None:
            out.append(Diagnostic("error", "terminal-on-junction", node_where,
                                  "terminal is forbidden on a junction"))
        expected = _JUNCTION_DEGREE.get(node.junction)
        if expected is not None and expected != degree:
            out.append(Diagnostic("error", "degree-mismatch", node_where,
                                  f"junction {node.junction!r} implies degree "
                                  f"{expected}, node has {degree}"))
        if node.junction == "star" and degree < _STAR_MIN_DEGREE:
            out.append(Diagnostic("error", "degree-mismatch", node_where,
                                  f"junction 'star' implies degree "
                                  f"{_STAR_MIN_DEGREE} or more, node has "
                                  f"{degree}"))


def _numeric(value: PlacementValue, registry: ParamRegistry) -> float | None:
    """Best-effort description-frame number for a placement, BASE values only.

    A static check reads the floor every house stands on -- the base genome,
    ``genomes/base.yaml`` -- and never a house's own overlay, because a
    collinearity that holds only for one genome is not a structural fact.
    """
    if value.kind in ("number", "centre"):
        # "centre" carries its number (0.5): falling through to None here
        # would let a `centre` through-node silently escape the collinearity
        # check that its numeral spelling is subject to.
        return value.number
    if value.kind == "param" and value.ref is not None:
        if registry.has(value.ref.role, value.ref.param):
            from phene_type.schema.loader import base_params   # local: cycle

            base = base_params().get(value.ref.role, {}).get(value.ref.param)
            if isinstance(base, (int, float)) and not isinstance(base, bool):
                return float(base)
    if value.kind == "offset":
        # `offset()` CAN answer -- a structural anchor plus
        # the inner value's neutral, registry-defaults-only, exactly the
        # discipline `param` follows -- and therefore MUST, or an offset()
        # through-node on a line escapes the check its numeral spelling was
        # subject to.  That is the v2.1.1 `centre` defect repeated, and it is
        # closed here rather than left to be rediscovered.
        #
        # `along()` deliberately answers None: it is a DERIVED kind and *is*
        # the line by construction, so there is nothing left to police (§3.1's
        # own rule).  If a later reader is tempted to "fix" that, this is the
        # note saying it is not a hole.
        from phene_type.model.placement_constructs import TOWARD_SIGN

        form = value.form
        if form is None or form.anchor is None:
            return None
        inner = _numeric(form.inner, registry)
        if inner is None and form.inner.kind == "tunable":
            inner = float(form.inner.form.default)
        if inner is None:
            return None
        return float(form.anchor) + TOWARD_SIGN[form.toward] * inner
    return None


def _check_collinearity(letter: Character, alternate: Alternate, registry: ParamRegistry,
                        out: list[Diagnostic]) -> None:
    """``line`` through-nodes must be collinear within 0.02 of the span (§3.2).

    **Retired for derived values** (§3.1): a through-node whose
    component is ``on()``/``solve``/``level()`` *is* the line by construction,
    so there is nothing to police -- the check is a drift detector, and a
    derivation makes drift impossible rather than detectable.  It is retained,
    unchanged, for every node that still authors both axes on a line, which is
    the case §3.1 keeps it for.  An endpoint that solves from a cardinal
    ``angle:`` still gives the line's direction, so the check survives the
    stem-with-a-solved-foot migration instead of falling silent on it.
    """
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.form != "line" or not edge.through:
            continue
        where = f"{letter.letter}/{alternate.name}/edges/{edge_id}"
        if edge.from_node is None or edge.to_node is None:
            continue
        ends = []
        for node_id in (edge.from_node, edge.to_node):
            node = alternate.nodes.get(node_id)
            if node is None:
                continue
            h = _numeric(node.at_h, registry)
            v = _numeric(node.at_v, registry)
            if h is None or v is None:
                continue
            ends.append((h, v))
        if len(ends) == 1 and edge.angle is not None \
                and edge.angle.kind in ("horizontal", "vertical"):
            # a cardinal angle names the line's direction, and both frames
            # agree on the cardinals: 'vertical' is constant h, 'horizontal'
            # constant v.  A numeric angle does not transfer -- the description
            # frame is anisotropic (ARCHITECTURE §4) -- and is skipped.
            h, v = ends[0]
            ends.append((h, v + 1.0) if edge.angle.kind == "vertical"
                        else (h + 1.0, v))
        if len(ends) != 2:
            continue
        (x0, y0), (x1, y1) = ends
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        for index, item in enumerate(edge.through):
            if not isinstance(item, NodeRef):
                continue
            node = alternate.nodes.get(item.node)
            if node is None:
                continue
            h = _numeric(node.at_h, registry)
            v = _numeric(node.at_v, registry)
            if h is None or v is None:
                continue
            if length <= 1e-12:
                deviation = ((h - x0) ** 2 + (v - y0) ** 2) ** 0.5
            else:
                deviation = abs((x1 - x0) * (y0 - v) - (x0 - h) * (y1 - y0)) / length
            if deviation > COLLINEAR_TOLERANCE:
                out.append(Diagnostic(
                    "error", "non-collinear-through",
                    f"{where}/through[{index}]",
                    f"node {item.node!r} lies {deviation:.3f} off the line "
                    f"(tolerance {COLLINEAR_TOLERANCE})"))


# ---------------------------------------------------------------------------
# 3. placement and counters
# ---------------------------------------------------------------------------

def _placements(alternate: Alternate) -> Iterable[tuple[str, PlacementValue]]:
    for node_id, node in sorted(alternate.nodes.items()):
        yield f"nodes/{node_id}/at/h", node.at_h
        yield f"nodes/{node_id}/at/v", node.at_v
    for edge_id, edge in sorted(alternate.edges.items()):
        for index, item in enumerate(edge.through):
            if isinstance(item, Waypoint):
                yield f"edges/{edge_id}/through[{index}]/h", item.h
                yield f"edges/{edge_id}/through[{index}]/v", item.v
                if item.tangent is not None:
                    yield f"edges/{edge_id}/through[{index}]/tangent", item.tangent
        if edge.box is not None:
            for field in ("left", "right", "top", "bottom"):
                value = getattr(edge.box, field)
                if value is not None:      # §4.3: a same: edge authors no width
                    yield f"edges/{edge_id}/box/{field}", value


def _check_placements(letter: Character, alternate: Alternate, registry: ParamRegistry,
                      out: list[Diagnostic]) -> None:
    prefix = f"{letter.letter}/{alternate.name}"
    for where, value in _placements(alternate):
        if value.kind == "param" and value.ref is not None:
            if not registry.has(value.ref.role, value.ref.param):
                out.append(Diagnostic("error", "unknown-param", f"{prefix}/{where}",
                                      f"{value.ref} is not in the parameter registry"))
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.box is None:
            continue
        where = f"{prefix}/edges/{edge_id}/box"
        left = (None if edge.box.left is None
                else _numeric(edge.box.left, registry))
        right = (None if edge.box.right is None
                 else _numeric(edge.box.right, registry))
        top = _numeric(edge.box.top, registry)
        bottom = _numeric(edge.box.bottom, registry)
        if left is not None and right is not None and not left < right:
            out.append(Diagnostic("error", "box-order", where,
                                  f"left ({left}) must be < right ({right})"))
        if top is not None and bottom is not None and not bottom < top:
            out.append(Diagnostic("error", "box-order", where,
                                  f"bottom ({bottom}) must be < top ({top})"))


def _check_counters(letter: Character, alternate: Alternate, out: list[Diagnostic]) -> None:
    prefix = f"{letter.letter}/{alternate.name}"
    for counter_id, counter in sorted(alternate.counters.items()):
        where = f"{prefix}/counters/{counter_id}"
        for edge_id in counter.bounds:
            if edge_id not in alternate.edges:
                out.append(Diagnostic("error", "unknown-edge", where,
                                      f"bounds names unknown edge {edge_id!r}"))
        if not counter.bounds:
            out.append(Diagnostic("error", "empty-bounds", where,
                                  "a counter must be bounded by at least one edge"))
        for node_id in counter.opening:
            node = alternate.nodes.get(node_id)
            if node is None:
                out.append(Diagnostic("error", "unknown-node", where,
                                      f"opening names unknown node {node_id!r}"))
            elif alternate.degree(node_id) != 1:
                out.append(Diagnostic("error", "opening-not-terminal", where,
                                      f"opening node {node_id!r} is not a terminal "
                                      f"(degree {alternate.degree(node_id)})"))
        if counter.type == "aperture" and len(counter.opening) != 1:
            out.append(Diagnostic("error", "aperture-arity", where,
                                  f"an aperture has exactly one opening terminal, "
                                  f"got {len(counter.opening)}"))
        if counter.type == "open" and not 1 <= len(counter.opening) <= 2:
            out.append(Diagnostic("error", "open-arity", where,
                                  f"an open counter has 1-2 opening terminals, got "
                                  f"{len(counter.opening)}"))
        if counter.type == "closed" and (counter.opening or counter.faces):
            out.append(Diagnostic("error", "closed-has-opening", where,
                                  "a closed counter has no opening and no facing"))
        if counter.type in ("open", "aperture") and counter.faces is None:
            out.append(Diagnostic("error", "missing-faces", where,
                                  f"a {counter.type} counter must declare faces"))


# ---------------------------------------------------------------------------
# 4. identity
# ---------------------------------------------------------------------------

def _check_identity(corpus: Corpus, letter: Character, alternate: Alternate,
                    out: list[Diagnostic]) -> None:
    where = f"{letter.letter}/{alternate.name}"
    rows = corpus.identity.get(letter.letter)
    if rows is None or alternate.name not in rows:
        out.append(Diagnostic("error", "missing-identity-row", where,
                              "identity.yaml has no row for this alternate"))
        return
    row = rows[alternate.name]
    counts = {"closed": 0, "open": 0, "aperture": 0}
    for counter in alternate.counters.values():
        counts[counter.type] += 1
    for kind in ("closed", "open", "aperture"):
        if counts[kind] != getattr(row, kind):
            out.append(Diagnostic("error", "identity-counters", where,
                                  f"{kind} counter count is {counts[kind]}, "
                                  f"identity.yaml says {getattr(row, kind)}"))
    roles = sorted(edge.role for edge in alternate.edges.values())
    if roles != sorted(row.roles):
        out.append(Diagnostic("error", "identity-roles", where,
                              f"role multiset {roles} != identity.yaml "
                              f"{sorted(row.roles)}"))
    terminals = sum(1 for node_id in alternate.nodes if alternate.degree(node_id) == 1)
    if terminals != row.terminals:
        out.append(Diagnostic("error", "identity-terminals", where,
                              f"terminal count is {terminals}, identity.yaml says "
                              f"{row.terminals}"))
    inflections = sum(1 for edge in alternate.edges.values() if edge.form == "s_curve")
    if inflections != row.inflections:
        out.append(Diagnostic("error", "identity-inflections", where,
                              f"inflection count is {inflections} (one per s_curve "
                              f"edge), identity.yaml says {row.inflections}"))


# ---------------------------------------------------------------------------
# 5. genome fit and alternate conflicts
# ---------------------------------------------------------------------------

def _check_genome(corpus: Corpus, genome: Genome, out: list[Diagnostic]) -> None:
    where = f"genome/{genome.name}"
    registry = corpus.registry
    for role, entries in sorted(genome.roles.items()):
        for param, value in sorted(entries.items()):
            if not registry.has(role, param):
                out.append(Diagnostic("error", "unknown-genome-param",
                                      f"{where}/roles/{role}/{param}",
                                      f"${role}.{param} is not in the parameter "
                                      f"registry"))
                continue
            spec = registry.params[role][param]
            if spec.type == "enum":
                if value not in spec.values:
                    out.append(Diagnostic("error", "bad-genome-param",
                                          f"{where}/roles/{role}/{param}",
                                          f"{value!r} is not one of "
                                          f"{list(spec.values)}"))
            elif isinstance(value, str):
                out.append(Diagnostic("error", "bad-genome-param",
                                      f"{where}/roles/{role}/{param}",
                                      f"expected a number, got {value!r}"))
    # `terminal_roles:` overlays the `terminal` block per
    # STROKE ROLE.  The loader has closed the KEY set to the 13 anatomy roles;
    # the values are `terminal`'s own registry entries, checked here so a typo
    # is a `validate` diagnostic and not only a resolve-time raise.
    overlays = [("terminal_roles", role, entries) for role, entries
                in sorted(genome.terminal_roles.items())]
    overlays += [("cap_terminal_roles", role, entries) for role, entries
                 in sorted(genome.cap_terminal_roles.items())]
    for block, role, entries in overlays:
        for param, value in sorted(entries.items()):
            at = f"{where}/{block}/{role}/{param}"
            if not registry.has("terminal", param):
                out.append(Diagnostic("error", "unknown-genome-param", at,
                                      f"$terminal.{param} is not in the "
                                      f"parameter registry"))
                continue
            spec = registry.params["terminal"][param]
            if spec.type == "enum":
                if value not in spec.values:
                    out.append(Diagnostic("error", "bad-genome-param", at,
                                          f"{value!r} is not one of "
                                          f"{list(spec.values)}"))
            elif isinstance(value, str):
                out.append(Diagnostic("error", "bad-genome-param", at,
                                      f"expected a number, got {value!r}"))
    declared = {tag for letter in corpus.characters.values()
                for alternate in letter.alternates.values() for tag in alternate.tags}
    for tag in genome.alternates:
        if tag not in declared:
            out.append(Diagnostic(
                "error", "unknown-alternate-tag", f"{where}/alternates",
                f"no alternate of any letter carries the tag {tag!r}; asserting "
                f"it selects nothing at all, which is a typo wearing a "
                f"style's clothes (declared tags: {sorted(declared)})"))
    chosen = effective_alternates(corpus, genome)
    for name, alternate_name in sorted(chosen.items()):
        letter = corpus.characters[name]
        if letter.advance_only:
            continue                      # metrics-only glyph: no alternates
        if letter.construction is not None:
            continue                      # alternates arrive with expansion
        candidates = alternate_candidates(letter, genome.alternates)
        if len(candidates) > 1:
            out.append(Diagnostic(
                "error", "ambiguous-alternate-tags", f"{where}/alternates",
                f"{name}: the asserted tags select {candidates}; a letter draws "
                f"one form.  Assert a more specific tag -- any alternate may "
                f"carry one, and that is how a per-letter exception is said "
                f"(§14.4)"))
            continue
        # The parked flag, enforced.  A tag that reaches a parked form
        # is a genome asking for a drawing nobody has measured, and it stops
        # the load rather than shipping one.
        if letter.alternates[alternate_name].disabled:
            reason = letter.alternates[alternate_name].disabled_reason or ""
            out.append(Diagnostic(
                "error", "disabled-alternate", f"{where}/alternates",
                f"{name}/{alternate_name} is marked `disabled: true` in the "
                f"corpus and no genome may select it: {reason}"))
            continue
        key = letter.width_key_of(alternate_name)
        if key not in genome.widths:
            out.append(Diagnostic("error", "unknown-width",
                                  f"{name}/{alternate_name}",
                                  f"width {key!r} is not defined by genome "
                                  f"{genome.name!r}"))
    # §14.4: the conflict table is tag-keyed now.  The story-coherence pair is gone --
    # structurally subsumed, because a and g share their story tags, so one
    # assertion moves both and the illegal mixture {a: single_storey,
    # g: double_storey} is INEXPRESSIBLE (asserting both storey tags gives a two
    # candidates, caught above).  What is left is the taste-level advisory.
    asserted = set(genome.alternates)
    for constraint in corpus.constraints:
        if not set(constraint.when).issubset(asserted):
            continue
        clashing = sorted(asserted.intersection(constraint.warns_against))
        if not clashing:
            continue
        severity = "error" if constraint.strength == "strong" else "warning"
        out.append(Diagnostic(severity, "alternate-conflict", f"{where}/alternates",
                              f"{constraint.id}: a house asserting "
                              f"{list(constraint.when)} is warned against "
                              f"{clashing}"))
    spacing = genome.spacing
    if spacing:
        area = spacing.get("area")
        depth = spacing.get("depth")
        band = spacing.get("band")
        if (isinstance(area, (int, float)) and isinstance(depth, (int, float))
                and isinstance(band, Sequence) and len(band) == 2):
            width = abs(float(band[1]) - float(band[0]))
            if not float(area) < float(depth) * width:
                out.append(Diagnostic("error", "spacing-unsolvable",
                                      f"{where}/spacing",
                                      f"area {area} must be < depth x |band| "
                                      f"({depth} x {width:.4f})"))


# ---------------------------------------------------------------------------
# 6. budget
# ---------------------------------------------------------------------------

def count_structural_lines(letter: Character, alternate_name: str) -> int:
    """Structural lines of one alternate (DESCRIPTION-SPEC §10.6, v0.2 rule).

    Count every non-blank, non-comment line strictly inside the alternate body,
    **except** the alternate-name line itself and ``tags:`` lines (including any
    continuation lines of a block-style tags list).  No line-class judgment
    beyond that: section headers, ``form:`` lines and inline ``nodes: {}``
    all count.  The count is textual by definition — a simplicity score on
    what an author had to write.

    ``disabled:`` and its ``reason:`` are skipped on exactly the same footing
    as ``tags:`` and for the same reason: neither says anything
    about the drawing.  ``tags:`` says which genomes select the form and
    ``disabled:`` says that none may; a score of *structural* simplicity must
    not move because a form was parked.
    """
    lines = letter.source_text.splitlines()

    def indent_of(line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    alternates_indent: int | None = None
    alternate_indent: int | None = None
    inside_alternate = False
    tags_indent: int | None = None
    total = 0
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = indent_of(line)
        if alternates_indent is None:
            if stripped.startswith("alternates:"):
                alternates_indent = indent
            continue
        if not inside_alternate:
            if indent <= alternates_indent:
                break
            if stripped.rstrip() == f"{alternate_name}:":
                alternate_indent = indent
                inside_alternate = True
            continue
        assert alternate_indent is not None
        if indent <= alternate_indent:
            break
        if tags_indent is not None:
            if indent > tags_indent:
                continue                      # continuation of a tags/reason block
            tags_indent = None
        if stripped.split(":", 1)[0] in ("tags", "disabled", "reason"):
            tags_indent = indent
            continue
        total += 1
    return total


def count_letter_level_lines(letter: Character) -> int:
    """Authored lines of a letter's v2 letter-level blocks (§8.0, ledger 18).

    ``construction:``, ``devices:`` and ``asserts:`` are body an author writes,
    so the budget counts them; they are letter-level, so they are counted once
    per letter rather than once per alternate.  Zero for every v1 file, which is
    why the shipped counts do not move.
    """
    lines = letter.source_text.splitlines()

    def indent_of(line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    total = 0
    block_indent: int | None = None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = indent_of(line)
        if block_indent is not None:
            if indent > block_indent:
                total += 1
                continue
            block_indent = None
        if indent == 0 and stripped.split(":", 1)[0] in LETTER_LEVEL_AUTHORED_BLOCKS:
            block_indent = indent
            total += 1
    return total


def count_authored_lines(letter: Character, alternate_name: str) -> int:
    """The budget's unit in v2: the **authored** body, before expansion.

    §8.0: a ``construction:`` glyph costs its construction block,
    not its expansion, because the budget measures author-facing complexity
    and that is what the gate is for.  Every other validation runs on the
    expanded form.  For a file with no letter-level v2 blocks this is exactly
    :func:`count_structural_lines`.
    """
    return count_structural_lines(letter, alternate_name) + \
        count_letter_level_lines(letter)


def _check_budget(corpus: Corpus, genome: Genome | None,
                  out: list[Diagnostic]) -> None:
    chosen = effective_alternates(corpus, genome)
    total = 0
    for name, letter in sorted(corpus.characters.items()):
        if letter.advance_only:
            continue
        for alternate_name in sorted(letter.alternates):
            count = count_authored_lines(letter, alternate_name)
            where = f"{name}/{alternate_name}"
            cap = (BUDGET_ROUND_LETTER if name == "o" else BUDGET_PER_ALTERNATE)
            if count > cap:
                out.append(Diagnostic("error", "budget-overflow", where,
                                      f"{count} structural lines exceeds the cap "
                                      f"of {cap}"))
        if letter.construction is not None:
            count = count_letter_level_lines(letter)
            if count > BUDGET_PER_ALTERNATE:
                out.append(Diagnostic("error", "budget-overflow",
                                      f"{name}/construction",
                                      f"{count} authored lines exceeds the cap of "
                                      f"{BUDGET_PER_ALTERNATE}"))
            total += count
            continue
        total += count_authored_lines(letter, chosen[name])
    if total > BUDGET_TOTAL_DEFAULTS:
        out.append(Diagnostic("error", "budget-total", "corpus",
                              f"{total} structural lines over the selected alternates "
                              f"exceeds the cap of {BUDGET_TOTAL_DEFAULTS}"))


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------

#: The wide-corpus artifact, loaded once per process.  §13.1's envelopes are a
#: readable, provenance-carrying *cache* of a row that is itself the source of
#: truth, so the check re-derives them from the row every time it runs.
_WIDE_CACHE: list[object] = []


def _wide_corpus():
    """``verdicts.json`` for the envelope dimension, or ``None`` if absent."""
    if not _WIDE_CACHE:
        from phene_type.schema.evidence_check import load_wide

        try:
            _WIDE_CACHE.append(load_wide())
        except Exception:                # pragma: no cover - artifact missing
            _WIDE_CACHE.append(None)
    return _WIDE_CACHE[0]


#: The three validation levels.
#:
#: ``"full"``     every rule: the structural ones AND this project's
#:                authorship discipline (no authored magnitudes, an evidence
#:                row behind every degree of freedom, ledger integrity,
#:                identity purity, the coarse-literal lint, the line budget,
#:                stage isolation, the envelope census).
#: ``"structural"`` only the rules that say the description is well formed --
#:                known keys, nodes and edges resolve, the placement grammar
#:                parses, loop boxes are ordered, counters are bounded, the
#:                v2 constructs are well posed, and the genome names
#:                registry-known parameters and widths.  Without these the
#:                resolver crashes or draws nonsense; with them an outside
#:                corpus that keeps none of this project's bookkeeping still
#:                builds.
#: ``"none"``     no static rule at all.  The resolver still raises on input
#:                it genuinely cannot resolve.
VALIDATION_LEVELS = ("full", "structural", "none")


def _validation_level(level: str) -> str:
    if level not in VALIDATION_LEVELS:
        raise ValueError(
            f"validate must be one of {', '.join(VALIDATION_LEVELS)}, "
            f"not {level!r}")
    return level


def validate(corpus: Corpus, genome: Genome | None = None, *,
             level: str = "full") -> tuple[Diagnostic, ...]:
    """Run the static rules of *level*; return all findings, errors and warnings.

    *level* is one of :data:`VALIDATION_LEVELS`; it defaults to ``"full"``,
    which is every rule this project runs on its own corpus.
    """
    if _validation_level(level) == "none":
        return ()
    authorship = level == "full"
    out: list[Diagnostic] = []
    for _, letter in sorted(corpus.characters.items()):
        for _, alternate in sorted(letter.alternates.items()):
            _check_placements(letter, alternate, corpus.registry, out)
            deferred = pending_expansion(alternate)
            if deferred:
                # The v1 structural rules are defined on the *expanded* graph
                # (§4.4/§4.2/§5.2); running them on a description
                # whose generators have not been built yet would report the
                # missing expansion as a defect in the file.
                out.append(Diagnostic(
                    "warning", "v2-expansion-deferred",
                    f"{letter.letter}/{alternate.name}",
                    f"graph, counter and identity checks wait for the "
                    f"expansion of {', '.join(deferred)}"))
                continue
            _check_graph(letter, alternate, out)
            _check_collinearity(letter, alternate, corpus.registry, out)
            _check_counters(letter, alternate, out)
            if authorship:
                _check_identity(corpus, letter, alternate, out)
    out.extend(check_v2(corpus))
    if not authorship:
        if genome is not None:
            _check_genome(corpus, genome, out)
            out.extend(check_v2_genome(corpus, genome))
        return tuple(sorted(out))
    out.extend(generic_name_findings(corpus))     # §14.3's generic-name rule
    if LINT_GATE_ENABLED:
        from phene_type.schema.lint import lint

        out.extend(lint(corpus, gate=True, rule=LINT_RULE).findings)
    # F10 and F11 bind a corpus that HAS an observation ledger -- which is
    # the scope of the rule, not a loophole.  A magnitude is illegal because
    # there is somewhere else for it to live; a corpus with no ledger (a
    # hand-built mechanism fixture, or a pre-v2.1 tree) has nowhere, and
    # gating it would be asking a fixture to relocate into a file it does not
    # have.  The shipped corpus cannot opt out by deleting the ledger: every
    # description references it, so an absent ledger is an `unknown-
    # observation` load error long before validation runs, and §1.1 puts the
    # file inside the corpus freeze hash.
    ledger = getattr(corpus, "observations", None)
    if MAGNITUDE_GATE_ENABLED and ledger is not None and len(ledger):
        from phene_type.schema.magnitudes import check_magnitudes

        out.extend(check_magnitudes(corpus, gate=True))
    if LEDGER_GATE_ENABLED and ledger is not None and len(ledger):
        from phene_type.schema.ledger_check import check_ledger

        out.extend(d for d in check_ledger(corpus, gate_baseline=True)
                   if d.severity != "info")
    if STAGE_GATE_ENABLED:
        import phene_type
        from phene_type.schema.stages import check_stage_isolation

        out.extend(check_stage_isolation(
            corpus.registry, Path(phene_type.__file__).resolve().parent))
    if IDENTITY_PURITY_GATE_ENABLED and ledger is not None and len(ledger):
        from phene_type.schema.purity import check_identity_purity

        root = next((Path(letter.source_path).parent.parent
                     for letter in corpus.characters.values()
                     if letter.source_path), None)
        if root is not None:
            out.extend(check_identity_purity(corpus, root))
    if genome is not None:
        _check_genome(corpus, genome, out)
        out.extend(check_v2_genome(corpus, genome))
        # §13.1/§14.3: the genome's feature-name deltas, checked per declarer
        # against each declaration's own implied envelope.  Labeling only --
        # a marked value resolves exactly as an unmarked one (§13.0.1, F8).
        out.extend(check_tunables(corpus, genome, _wide_corpus()))
        # Decision 2026-12-13: a stated inside corner radius lies within the
        # population's range.
        out.extend(check_inside_corner(genome, _wide_corpus()))
    _check_budget(corpus, genome, out)
    return tuple(sorted(out))


def validate_or_raise(corpus: Corpus, genome: Genome | None = None, *,
                      level: str = "full") -> tuple[Diagnostic, ...]:
    """Validate and raise :class:`ValidationError` if anything is an error.

    Returns the warning diagnostics when validation passes.  *level* is one of
    :data:`VALIDATION_LEVELS`.
    """
    diagnostics = validate(corpus, genome, level=level)
    errors = tuple(d for d in diagnostics if d.severity == "error")
    if errors:
        raise ValidationError(diagnostics)
    return diagnostics
