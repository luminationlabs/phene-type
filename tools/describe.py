"""Render a corpus description as designer-English prose, mechanically.

This is the **prose round-trip test**.  The question it answers is not "can we pretty-print YAML" but:

    if you handed an expert type designer nothing but this prose, could they
    draw the letter — in *any* style?

The renderer is deliberately dumb.  One template per schema field, no LLM, no
inference, no cleverness.  Every placement is turned into the phrase the
*language itself* licenses:

* a frame extreme (`h: 0.0`, `v: 1.0`)             -> "at the left ink edge"
* the frame centre (`0.5`)                         -> "on the vertical centre line"
* a symbolic vertical ref (`ascender`)             -> "at the ascender"
* a `$role.param` reference (`$shoulder.spring`)   -> "at the shoulder's spring height"
* anything else                                    -> ``{{0.85 of the width}}``

The braces are the point.  A marked phrase is a placement the description
language could not state as a *reason* — a frame extreme, a named relation, or
a derivation — and had to state as a raw fraction of the body instead.
Where the prose reads awkwardly, that awkwardness is the signal; do not fix the
prose, fix the language.

Usage::

    python tools/describe.py n e s a k S eight        # by letter name
    python tools/describe.py --all                    # the whole corpus
    python tools/describe.py a --alternate single_storey
    python tools/describe.py --all --counts           # marks per glyph, ranked

Exit status is 0 unless a named letter is not in the corpus.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_REPO = Path(__file__).resolve().parent.parent
CORPUS = _REPO / "corpus"
#: The observation ledger -- OUTSIDE the corpus (`docs/BOUNDARIES.md` §2.3).
#: It is what the letters REFERENCE rather than a letter.
LEDGER = _REPO / "observations" / "observed.yaml"
#: Corpus-root files that are not letters.  ``observed.yaml`` stays listed:
#: the walk is a name filter, and a corpus bundle may still carry its own
#: ledger (BOUNDARIES §2.2's swap seam, `loader.ledger_path`).
REGISTRIES = {"identity.yaml", "alternate-conflicts.yaml", "axes.yaml",
              "params.yaml",
              "observed.yaml"}

#: Vertical references that resolve through the genome metrics (§2).
METRICS = {
    "baseline": "on the baseline",
    "x_height": "at the x-height",
    "cap_height": "at the cap height",
    "ascender": "at the ascender",
    "descender": "at the descender depth",
}

#: How each `$role.param` reads in designer-English.  A parameter is a *named*
#: quantity, so it needs no mark: the description says why the point is there.
PARAMS = {
    "shoulder.spring": "at the shoulder's spring height (the branch distance "
                       "from the frame extreme opposite the arch's crown)",
    "crossbar.height": "at the crossbar height (the height at which a bar "
                       "closes a counter)",
    "spine.inflection": "at the spine's inflection height",
    "spine.slope": "the spine's slope at the inflection",
}

MARK_OPEN, MARK_CLOSE = "{{", "}}"

FORM_PROSE = {
    "line": "a straight stroke",
    "arc": "a single uninflected curve",
    "arch": "an arch springing from the stem",
    "s_curve": "a double curve with exactly one inflection",
    "ring": "a closed ring",
}

ROLE_PROSE = {
    "stem": "stem", "bowl": "bowl", "shoulder": "shoulder", "spine": "spine",
    "crossbar": "crossbar", "arm": "arm", "leg": "leg", "tail": "tail",
    "ear": "ear", "spur": "spur", "link": "link", "loop": "loop",
    "tittle": "tittle (the i/j dot)",
}

FRAME_PROSE = {"x": "the x-height", "cap": "the cap height"}

VIA_PROSE = {"up": "crowning upward", "down": "crowning downward",
             "left": "bulging left", "right": "bulging right"}


class Marks:
    """Counts the unexplained placements emitted while rendering one glyph."""

    def __init__(self) -> None:
        self.count = 0
        self.items: list[str] = []

    def mark(self, phrase: str, where: str) -> str:
        self.count += 1
        self.items.append(f"{where}: {phrase}")
        return f"{MARK_OPEN}{phrase}{MARK_CLOSE}"


#: The language's own prose templates, one per construct.
#: Every one of these is a *reason*, which is why none of them is marked: the
#: description says why the point is there, not merely where it landed.
_CONSTRUCT = re.compile(r"^([a-z_]+)\((.*)\)$", re.DOTALL)


def _args(body: str) -> list[str]:
    """Split a construct's argument list on top-level commas."""
    out, depth, current = [], 0, ""
    for char in body:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            out.append(current.strip())
            current = ""
            continue
        current += char
    if current.strip():
        out.append(current.strip())
    return out


#: The observation ledger, read once and consulted by the
#: reference forms.  The prose renderer reads the POST-JOIN model, so the
#: number still appears in the prose -- which is a render, not the essence
#: artifact (§1.3 item 1).  It is read from ``observations/`` (BOUNDARIES
#: §2.3), a corpus-local ``observed.yaml`` taking precedence as it does in
#: the loader.
_LEDGER: dict[str, dict] | None = None


def ledger() -> dict[str, dict]:
    """The ledger's rows, keyed, with every value already RESOLVED.

    Read through :func:`phene_type.schema.observed.load_observations` rather
    than out of the YAML: a neutral at its population row's mean states no
    ``value:`` at all and a control may state a ``derive:`` instead, so a raw
    read of the file would print ``neutral: ?`` for two thirds of the ledger.
    The prose renderer reads the POST-JOIN model.
    """
    global _LEDGER
    if _LEDGER is None:
        from phene_type.schema.observed import load_observations

        local = CORPUS / "observed.yaml"
        path = local if local.is_file() else LEDGER
        _LEDGER = {
            key: {"kind": row.kind, "value": row.value, "record": row.record,
                  "aims_at": row.aims_at, "refused": row.refused,
                  "settles": row.settles, "columns": dict(row.columns),
                  "derive": row.derive, "reason": row.reason}
            for key, row in load_observations(path).rows.items()
        } if path.exists() else {}
    return _LEDGER


_BINDINGS = None


def bindings():
    """The binding table, read once, the way :func:`ledger` is.

    The prose renderer speaks the number and the claim at each site, and the
    corpus writes only ``dof(<feature>)`` -- so the table is what
    turns the feature back into a row, and the row into a sentence.  A
    corpus-local ``bindings.yaml`` wins, exactly as a corpus-local
    ``observed.yaml`` does in :func:`ledger` and in the loader.
    """
    global _BINDINGS
    if _BINDINGS is None:
        from phene_type.schema.bindings import load_bindings

        local = CORPUS / "bindings.yaml"
        _BINDINGS = load_bindings(local if local.is_file()
                                  else LEDGER.parent / "bindings.yaml")
    return _BINDINGS


def _binding(feature: str, subject: str = ""):
    """``(form, row)`` for one feature, or ``(None, "")``."""
    entry = bindings().get(feature)
    if entry is None:
        return None, ""
    rows = entry.rows
    key = rows.get("") or rows.get(subject) or sorted(rows.values())[0]
    return entry.form, key


def _row(key: str) -> dict:
    return ledger().get(key) or {}


def _num(row: dict) -> str:
    value = row.get("value")
    return "?" if value is None else f"{float(value):g}"


def _clause(text: str | None, limit: int = 150) -> str:
    """A row's prose, trimmed to one clause -- prose, not a paragraph."""
    if not text:
        return ""
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit].rsplit(" ", 1)[0] + "..."


def say_observed(key: str, subject: str = "") -> str:
    """§3.4: the prose of a measured citation, by row kind."""
    row = _row(key)
    kind, value = row.get("kind"), _num(row)
    if kind == "universal":
        letter = subject or key.split("_", 1)[0]
        return f"at {value}, as every observed *{letter}* draws it"
    if kind == "norm":
        return "at the class's own value"
    record = _clause(row.get("record"))
    return (f"at {value}, where the references put it"
            + (f" ({record})" if record else ""))


def say_refusal(refused) -> str:
    """The structured refusal, in one clause a reader can hear.

    The replacement for the retired ``provenance:`` prose at every site that
    used to speak it: what was read for this authored number, and what refused
    it.  ``""`` where the row carries no refusal.
    """
    if refused is None:
        return ""
    head = (f"{refused.row.replace('_', ' ')} reads {refused.read}"
            if refused.row else "no row reads it")
    return f"{head}; refused by {refused.what}"


def say_control(key: str) -> str:
    """§3.4: a control -- the authored value that renders a measured fact."""
    row = _row(key)
    aims = (row.get("aims_at") or "the measured fact").replace("_", " ")
    note = _clause(say_refusal(row.get("refused")))
    phrase = f"a control: {_num(row)}, placed so the drawing renders the {aims}"
    return phrase + (f" ({note})" if note else "")


def say_seed(key: str) -> str:
    """§3.4: a seed -- an honest declared unknown, visible in the prose."""
    row = _row(key)
    settles = (row.get("settles") or "a probe").replace("_", " ")
    return (f"{_num(row)} — a seed the genome may move; unmeasured "
            f"({settles} would settle it)")


#: Edge id -> its prose role, for the one construct that names another edge by
#: what it IS rather than by its id (``along()``).  Set per alternate by
#: :func:`describe`; empty means "fall back to the id", which is still an
#: identification and still round-trips.
_EDGE_ROLES: dict[str, str] = {}


def say_construct(text: str, marks: Marks, where: str, axis: str) -> str | None:
    """A v2 construct as designer-English, or ``None`` if this is not one."""
    match = _CONSTRUCT.match(text.strip())
    if match is None:
        return None
    head, body = match.group(1), match.group(2)
    args = _args(body)
    named = {a.split(":", 1)[0].strip(): a.split(":", 1)[1].strip()
             for a in args if ":" in a and not a.startswith("{")}
    # An argument that is itself a CALL is positional even though it
    # carries a keyword inside its own parentheses -- `ink(tunable(f, evidence:
    # free(row)))` is one positional argument, not a named one, and reading it
    # as named left `positional` empty and crashed the renderer.  The offset()
    # branch below had already met this and worked around it locally; this is
    # the same rule stated once, for every nesting construct.
    positional = [a for a in args
                  if ":" not in a.split("(", 1)[0] or a.startswith("{")]
    if head == "on":
        edge = positional[0] if positional else "?"
        phrase = f"where it meets the *{edge}*"
        if "near" in named:
            phrase += f" (the crossing nearest {named['near']})"
        return phrase
    if head == "along":
        # The normative template for `along`.  It must NAME THE EDGE:
        # a carrier the reader cannot identify is not a reconstructable
        # declaration, and F1's round-trip is a formal property, not a nicety.
        edge = positional[0] if positional else "?"
        return (f"carried on along the *{_EDGE_ROLES.get(edge, edge)}*, "
                f"which this point continues")
    if head == "offset":
        # The normative template for `offset`.  It must NAME THE SIDE: the
        # side is the whole difference between declaring a displacement and
        # declaring a coordinate, and if the prose drops it the (A)-vs-(B)
        # failure simply reappears at the prose layer (A11).
        # The generic named/positional split cannot be used here: the value is
        # itself a call carrying an `evidence:` keyword, so it looks named.
        # offset() takes exactly one value and exactly one `toward:`, which is
        # enough to split it unambiguously.
        toward, inner = "?", "?"
        for argument in args:
            if argument.startswith("toward:"):
                toward = argument.split(":", 1)[1].strip()
            else:
                inner = argument
        side = {"left": "to the left of", "right": "to the right of",
                "bottom": "below", "top": "above"}.get(toward, f"toward {toward}")
        span = "of the width" if axis == "h" else "of the height"
        declared = say_tunable(inner)
        if declared is not None:
            feature, neutral = declared
            return (f"{neutral} {span} {side} the centre line — the "
                    f"*{feature.replace('_', ' ')}*, a choice of the genome "
                    f"(neutral: {neutral})")
        spoken = say_scalar(inner, marks, f"{where}.offset", axis)
        return f"{side} the centre line, by {spoken}"
    if head == "level":
        return f"level with *{positional[0]}*"
    if head == "mirror":
        return f"at the mirror image of *{positional[0]}*"
    if head == "reflected":
        # `Tunable.reflected`: a DERIVED spelling.  No corpus file
        # writes it and `parse_placement` refuses it, but it is the `source:`
        # every generated image of a settable coordinate carries, so the prose
        # the language licenses for it belongs beside `mirror()`'s -- one
        # sentence, and the reader is told the freedom is the SAME one.
        inner, centre = "?", named.get("about", "?")
        for argument in args:
            if not argument.startswith("about:"):
                inner = argument
        spoken = say_scalar(inner, marks, f"{where}.reflected", axis)
        line = ("the vertical centre line" if axis == "h"
                else "the horizontal centre line")
        where_about = line if centre in ("0.5", "0.5)") else f"{centre} of the frame"
        return f"at the mirror image, about {where_about}, of {spoken}"
    if head == "dof":
        # The corpus's one citation form.  The binding says which claim is
        # being made, and the reader who wants the row asks
        # `describe.py --feature <name>` for it.
        feature = positional[0] if positional else "?"
        subject = where.split("/")[0]
        form, key = _binding(feature, subject)
        if form == "seed":
            return say_seed(key)
        if form == "control":
            return say_control(key)
        if form == "measured":
            return say_observed(key, subject)
        if form == "from":
            return (f"at the *{feature.replace('_', ' ')}* — a choice of the "
                    f"house (neutral: {_num(_row(key))})")
        return None
    if head in ("observed", "control", "seed"):
        # §1.3: the description-side reference forms.  Each says which claim
        # is being made without the reader opening the ledger, which is the
        # whole reason they are three constructs and not one.
        key = positional[0] if positional else "?"
        if head == "observed":
            return say_observed(key, where.split("/")[0])
        return say_control(key) if head == "control" else say_seed(key)
    if head == "tunable":
        name = positional[0]
        if len(positional) > 1:
            default = positional[1]
        else:
            # §1.3 item 1: the neutral lives on the ledger row the admission
            # citation keys, and the prose still says the number.
            admission = named.get("evidence", "")
            inner = _CONSTRUCT.match(admission.strip())
            key = ""
            if inner is not None:
                key = _args(inner.group(2))[0].strip().strip('"')
            default = _num(_row(key))
        return (f"at the *{name.replace('_', ' ')}* — a choice of the genome "
                f"(neutral: {default})")
    if head == "axis":
        # `axis(x)` states the reading the document's own opening line
        # already states -- "all positions below are centreline positions in
        # that frame" -- so the wrapper is SILENT here and the prose is x's.
        # `ink(x)` below is the one with something to add.
        return say_scalar(_unquoted(positional[0]), marks, where, axis)
    if head == "ink":
        inner = say_scalar(_unquoted(positional[0]), marks, where, axis)
        return f"where its INK reaches {inner}"
    if head == "ink_inset":
        limit = say_scalar(positional[0], marks, where, axis)
        table = positional[1].split(".")[-1] if len(positional) > 1 else "?"
        return f"inset from {limit} by one *{table.replace('_', ' ')}*"
    if head == "above":
        return f"one grid step above {say_scalar(positional[0], marks, where, axis)}"
    if head == "below":
        return f"one grid step below {say_scalar(positional[0], marks, where, axis)}"
    if head == "inboard":
        return f"one grid step inboard of the {positional[0]} ink edge"
    if head == "beside":
        away = named.get("away", "?")
        return (f"one class-sized step off the centre line, away from "
                f"the *{away}*")
    return None


#: A scaled metric ref written inside a domain wrapper: a MAP inside a
#: construct.  The prose renderer reads YAML, so the map arrives here as the
#: text ``{ref: x_height, times: dof(f)}``.
_MAP_ARG = re.compile(r"^\{\s*ref:\s*(?P<ref>[A-Za-z_]+)\s*,"
                      r"\s*times:\s*(?P<times>.+?)\s*\}$", re.S)


def _unquoted(text: str) -> object:
    """One construct argument, in the shape :func:`say_scalar` wants.

    A domain wrapper can carry a scaled metric ref, which is a MAP; the argument
    splitter hands it back as text, and :func:`say_scalar`'s map branch is
    where its prose lives, so it is turned back into the mapping it was.
    """
    match = _MAP_ARG.match(text.strip())
    if match is None:
        return text
    return {"ref": match.group("ref"), "times": match.group("times")}


def say_scalar(value: object, marks: Marks, where: str, axis: str) -> str:
    """One placement on one axis: every v2 form, or a mark."""
    if isinstance(value, dict):
        if "ref" in value and "times" in value:
            metric = METRICS.get(value["ref"], value["ref"])
            times = value["times"]
            if isinstance(times, str):
                # §1.3/§7.2: the multiplier is a value like any other, so it
                # may be a ledger reference or a declared DOF.
                spoken = say_construct(times, marks, f"{where}.times", "tangent")
                if spoken is None:
                    spoken = marks.mark(str(times), f"{where}.times")
                return f"{spoken}, of the way {metric}"
            return f"{times:g} of the way {metric}"
        if "derive" in value:
            return "where the mouth is as open as the genome draws it"
        return marks.mark(str(value), where)
    if isinstance(value, str):
        text = value.strip()
        spoken = say_construct(text, marks, where, axis)
        if spoken is not None:
            return spoken
        if text == "solve":
            return "where the construction alone puts it"
        if text == "centre":
            return "on the structural centre line"
        if text.startswith("$"):
            ref = text[1:]
            if ref in PARAMS:
                return PARAMS[ref]
            family, _, name = ref.partition(".")
            if family in ("positions", "classtables"):
                return f"at the *{name.replace('_', ' ')}* of the style"
            return f"at the parameter {text}"
        if axis == "v" and text in METRICS:
            return METRICS[text]
        # a bare name is a glyph-local landmark (§4.5)
        return f"at the glyph's *{text}*"
    if axis == "h":
        if value == 0.0:
            return "at the left ink edge"
        if value == 1.0:
            return "at the right ink edge"
        if value == 0.5:
            return "on the vertical centre line"
        return marks.mark(f"{value:g} of the width", where)
    if value == 0.0:
        return "on the baseline"
    if value == 1.0:
        return "at the frame top"
    if value == 0.5:
        return "at mid-height"
    return marks.mark(f"{value:g} of the height", where)


def say_h(value: object, marks: Marks, where: str) -> str:
    """One horizontal placement, as designer-English."""
    return say_scalar(value, marks, where, "h")


def say_v(value: object, marks: Marks, where: str) -> str:
    """One vertical placement, as designer-English."""
    return say_scalar(value, marks, where, "v")


def say_at(at: object, marks: Marks, where: str) -> str:
    if not isinstance(at, dict) or ("h" not in at and "v" not in at):
        # §2.4/§2.5/§2.8/§3.3: a scalar `at:` places BOTH axes at once.
        return say_scalar(at, marks, where, "h")
    return f"{say_h(at.get('h'), marks, where + '.h')}, " \
           f"{say_v(at.get('v'), marks, where + '.v')}"


def _bare(phrase: str) -> str:
    """A placement phrase with its leading preposition removed.

    ``say_v`` answers "where is it", which starts "at the ..."; a stack's gap
    and size are LENGTHS, and "a clear space of at the tittle gap" is not
    English.  The stripping is textual and deliberate: the phrase itself, with
    its evidence marks, is the thing the prose must not paraphrase.
    """
    for prefix in ("at the ", "at ", "on the ", "on "):
        if phrase.startswith(prefix):
            return phrase[len(prefix):]
    return phrase


def say_side(side: str, value: object, marks: Marks, where: str) -> str:
    axis = say_h if side in ("left", "right") else say_v
    return f"its {side} extreme {axis(value, marks, where)}"


#: How each authored plane reads in prose.  ``auto`` never appears --
#: an absent entry IS ``auto``, and a glyph that defers to the chain is saying
#: the plane is style, which is the resting state and not a statement.
_PLANE_PROSE = {
    "vertical": "The end is cut on the vertical, the plane of the body's own "
                "edge, rather than on whatever plane the genome would choose.",
    "cross-stroke": "The end is cut square to its own stroke, rather than on "
                    "whatever plane the genome would choose.",
}


def describe_node(nid: str, node: dict, marks: Marks, glyph: str,
                  terminal: dict | None = None) -> str:
    where = f"{glyph}/{nid}"
    kind = node.get("junction")
    term = node.get("terminal")
    if kind:
        what = f"a {kind} junction"
    elif term:
        what = f"a {term} terminal"
    else:
        what = "a free terminal (house style)"
    if "at" in node:
        where_it_is = say_at(node["at"], marks, where)
    else:
        # The node's position is the MEETING's, and the member states it
        # (`meets: around:`).  Saying "at nothing" here would be a lie by
        # silence; the stroke's own paragraph carries the sentence.
        where_it_is = ("placed by the stroke that meets here — see that "
                       "stroke below for where round its host it leaves it")
    line = f"- **{nid}** — {what}, {where_it_is}."
    tangent = node.get("tangent")
    if tangent is not None:
        line += "  " + say_terminal_tangent(tangent, marks, where)
    line += say_terminal(terminal)
    return line


def say_terminal(terminal: dict | None) -> str:
    """The two statements about one END of a stroke, in prose.

    Both are facts the reader could not otherwise get: a plane the corpus
    states is one the resolver would otherwise have chosen, and a stop is
    invisible in a graph where the node already says a junction kind.  A
    construct the prose cannot see is one that can be added anywhere without
    notice, which is the lesson the census keeps making.
    """
    if not terminal:
        return ""
    said: list[str] = []
    finish = terminal.get("finish") or {}
    plane = finish.get("plane")
    if plane and plane.startswith("on("):
        line = plane[3:-1].replace("_", " ")
        said.append(f"The end is cut ON the {line} — a plane this drawing "
                    f"STATES, because every face of the population draws it "
                    f"there, rather than one the genome chooses.")
    elif plane in _PLANE_PROSE:
        said.append(_PLANE_PROSE[plane])
    if terminal.get("stop"):
        said.append("A stroke STOPS here: the point is a meeting, so the end "
                    "is not free, but the stroke ends at it all the same and "
                    "a finishing device belongs there.")
    return ("  " + "  ".join(said)) if said else ""


def say_terminal_tangent(tangent, marks: Marks, where: str) -> str:
    """The normative prose for the direction a curve ENDS in.

    A description that pins its own terminal direction and does not say so
    reads as a curve whose end direction is the chord rule's accident -- and
    here the difference is the whole point of the statement: the question
    mark's tail leaves its foot at 23.9 degrees off vertical under the chord
    rule and dead plumb under this one.  The template names the direction the
    way the file names it, so ``vertical`` reads as a word and not as 90.
    """
    body = tangent.get("direction") if isinstance(tangent, dict) else tangent
    if body == "vertical":
        said = "the vertical"
    elif body == "horizontal":
        said = "the horizontal"
    else:
        declared = say_tunable(body)
        if declared is not None:
            feature, neutral = declared
            said = (f"the *{feature.replace('_', ' ')}* — a choice of the "
                    f"house (neutral: {neutral} degrees)")
        else:
            spoken = say_construct(str(body), marks, f"{where}.tangent",
                                   "tangent")
            said = (f"{spoken} degrees" if spoken is not None
                    else f"{body} degrees")
    return (f"The stroke ends tangent to {said}, measured counter-clockwise "
            f"from the horizontal, rather than along its own last chord.")


_TUNABLE = re.compile(r"tunable\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*"
                      r"([-+]?[0-9]*\.?[0-9]+)")
#: The corpus's spelling: the feature, and nothing else.
_DOF = re.compile(r"\bdof\(\s*([A-Za-z_][A-Za-z0-9_@]*)\s*\)")
#: The v2.1 spelling: a name, then its admission citation, and no number.
_TUNABLE_V21 = re.compile(r"tunable\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*"
                          r"evidence:\s*(?:free|provisional)\(\s*"
                          r"([A-Za-z_][A-Za-z0-9_]*)")


def say_tunable(value) -> tuple[str, str] | None:
    """``(feature, neutral)`` for a declared style DOF, wherever it is written."""
    text = value.get("ratio") if isinstance(value, dict) else value
    if not isinstance(text, str):
        return None
    match = _TUNABLE.search(text)
    if match is not None:
        return (match.group(1), match.group(2))
    match = _TUNABLE_V21.search(text)
    if match is not None:
        return (match.group(1), _num(_row(match.group(2))))
    # `dof(<feature>)` is a declared DOF exactly when its binding
    # is a `from:` one.  A seed, control or measured binding is NOT a house
    # choice and must not be spoken as one -- which is why this asks the table
    # rather than assuming.
    match = _DOF.search(text)
    if match is None:
        return None
    form, key = _binding(match.group(1))
    if form != "from":
        return None
    return (match.group(1), _num(_row(key)))


def say_bow(bow) -> str:
    """§3.7's prose: how far a limb leaves its own chord, and whose choice it is."""
    declared = say_tunable(bow)
    if declared is not None:
        feature, neutral = declared
        return (f"It bows away from its own chord, by {feature} of its own "
                f"length -- a choice of the genome (neutral: {neutral}), "
                f"positive toward the left of the chord read upward.")
    ratio = bow.get("ratio") if isinstance(bow, dict) else bow
    if isinstance(ratio, str):
        # `control(...)` / `observed(...)` / `seed(...)` -- the joined ledger
        # forms `load_camber` admits.  Said as the reference it is, not as its
        # own source text.
        spoken = say_construct(ratio, Marks(), "bow", "tangent")
        if spoken is not None:
            return (f"It bows away from its own chord, by {spoken} of its own "
                    f"length, positive toward the left of the chord read "
                    f"upward.")
    return (f"It bows away from its own chord by {ratio} of its own length, "
            f"positive toward the left of the chord read upward.")


def say_angle(angle) -> str:
    """§3.2's prose: where a line POINTS, said out loud (ledger 61)."""
    body = angle.get("degrees") if isinstance(angle, dict) else angle
    declared = say_tunable(body)
    if declared is not None:
        feature, neutral = declared
        return (f"It runs at the *{feature.replace('_', ' ')}* — a choice of "
                f"the genome (neutral: {neutral} degrees), measured "
                f"counter-clockwise from the horizontal.")
    if body == "vertical":
        return "It runs dead vertical, and its far end solves from that."
    if body == "horizontal":
        return "It runs dead horizontal, and its far end solves from that."
    return (f"It runs at {body} degrees, measured counter-clockwise from the "
            f"horizontal.")


def say_taper(taper: dict, marks: Marks, where: str) -> str:
    """The normative prose for which end is thin, and by how much.

    A description that carries a ``taper:`` and does not say so reads as a
    stroke whose width is the renderer's accident, which is the one thing
    F1's render half exists to catch -- and here it would be a *loud*
    accident: the exclamation's bar foot is 0.606 of its top, and a prose
    round-trip that lost it would describe a parallel-sided bar the file does
    not draw.

    Two templates, one per form: *"narrowing to <ratio> of its weight at
    <end>"* for the wedge, *"narrowing to <ratio> at both ends"* for the tent.
    """
    at = taper.get("at")
    ends = [at] if isinstance(at, str) else list(at or [])
    amount = taper.get("ratio")
    spoken = None
    if isinstance(amount, str):
        spoken = say_construct(amount, marks, f"{where}.taper", "tangent")
    if spoken is None:
        spoken = marks.mark(str(amount), f"{where}.taper")
    where_to = (f"at both its ends, *{ends[0]}* and *{ends[1]}*"
                if len(ends) == 2 else
                f"toward *{ends[0] if ends else '?'}*")
    return (f"It narrows {where_to}, to a fraction of the weight the law "
            f"gives it {spoken} -- the width runs down its own arc length, "
            f"and the wide end keeps the law's full weight.")


def say_asserts(claims, letter: str) -> list[str]:
    """§3.4's assert render: what the drawing only implies, claimed out loud."""
    lines: list[str] = []
    for claim in claims or []:
        match = _CONSTRUCT.match(str(claim).strip())
        if match is None or match.group(1) != "universal":
            continue
        key = _args(match.group(2))[0].strip()
        row = _row(key)
        lines.append(f"- and indeed, every observed *{letter}*: "
                     f"{key.replace('_', ' ')} is {_num(row)}.")
    return lines


def say_departure_amount(by: object, marks: Marks, where: str) -> str:
    """``by:`` as prose -- the word, or the registry parameter, never a digit."""
    if by == "tangent":
        return "along its own line"
    text = str(by)
    if text.startswith("$"):
        name = text[1:]
        return (f"turned off it by {PARAMS.get(name, 'the ' + name.replace('.', ' '))}"
                if name in PARAMS else
                f"turned off it by the genome's {name.replace('.', ' ').replace('_', ' ')}")
    return marks.mark(f"turned off it by {text}", where)


#: How each seat reads in prose.  ``axis`` says nothing -- it is what a
#: node has always meant -- so a block that only seats on the axis speaks
#: through its tangent clause or not at all.
_SEAT_PROSE = {
    "rail": ("Its end at *{at}* does not reach that node: it roots on "
             "*{host}*'s **rail** -- the boundary of that stroke's own ink, "
             "half its resolved weight off the centreline, on the side this "
             "member's far end lies."),
    "along": ("Its end at *{at}* does not reach that node either: it roots "
              "**along** *{host}*'s own centreline, {gap} from the meeting, "
              "and runs straight from there to its far end."),
}


#: Where round a ring each 45-degree sector lies, for `around:`'s prose.
#: The reference is the ring's own RIGHT EXTREME at 0 degrees, turning
#: counter-clockwise, which is what the corpus states and what the population
#: probe reads; the words are the reader's gloss on the number and never a
#: second statement of it.
_AROUND_SECTORS = ("its right extreme", "its upper right", "its top",
                   "its upper left", "its left extreme", "its lower left",
                   "its bottom", "its lower right")


def say_around(value: str, at, host, marks: Marks, where: str) -> str:
    """WHERE ROUND the host this member leaves it.

    The number is degrees counter-clockwise from the host ring's own right
    extreme, measured in that ring's normalised frame -- so the sentence names
    the reference, the sense and the quantity, and the sector word after it is
    a gloss a reader can check against the number rather than a second fact.
    """
    match = _DOF.search(value)
    if match is None:
        return marks.mark(f"It leaves *{host}* at *{at}* somewhere round that "
                          f"ring ({value})", where) + "."
    feature = match.group(1)
    subject = where.split("/")[0]
    _form, key = _binding(feature, subject)
    row = _row(key)
    try:
        degrees = float(row.get("value"))
    except (TypeError, ValueError):
        degrees = None
    where_round = ""
    if degrees is not None:
        index = int(((degrees % 360.0) + 22.5) // 45.0) % 8
        where_round = f", which is on {_AROUND_SECTORS[index]}"
    amount = (f"{_num(row)} degrees" if degrees is not None
              else f"the *{feature.replace('_', ' ')}*")
    return (f"It leaves *{host}* at *{at}* {amount} round that ring from "
            f"*{host}*'s own right extreme, turning counter-clockwise"
            f"{where_round}.")


def say_meets(meets: dict, marks: Marks, where: str) -> list[str]:
    """The normative template: one member's end at a meeting.

    One block, so one clause set, and each half speaks only where it says
    something: the seat where it is not the default ``axis``, the tangent
    where the member's direction is declared rather than left to its own
    constructor.  A description that carries either and does not say so reads
    as a stroke whose seat and departure are the constructor's accident, and
    that is the one thing F1's render half exists to catch.
    """
    lines: list[str] = []
    at = meets.get("at")
    host = meets.get("host")
    seat = meets.get("seat", "axis")
    if isinstance(at, str) and at.startswith("band("):
        return [f"    Its two ends are a **band** of *{host or _band_host(at)}*, "
                f"inset from each of that stroke's own ends by the same amount."]
    if seat in _SEAT_PROSE:
        gap = meets.get("gap")
        amount = ("the genome's limb gap" if gap is None else
                  f"the genome's {str(gap).lstrip('$').replace('.', ' ').replace('_', ' ')}")
        lines.append("    " + _SEAT_PROSE[seat].format(at=at, host=host,
                                                       gap=amount))
    around = meets.get("around")
    if around is not None:
        lines.append("    " + say_around(str(around), at, host, marks,
                                         f"{where}.meets"))
    if meets.get("tangent"):
        amount = say_departure_amount(meets.get("angle") or "tangent", marks,
                                      f"{where}.meets")
        lines.append(f"    It springs from *{host}* at the junction *{at}*, "
                     f"continuing that stroke's own direction, {amount}.")
    elif meets.get("angle") is not None:
        amount = say_departure_amount(meets["angle"], marks, f"{where}.meets")
        amount = amount.replace("turned off it by", "turning out of it by", 1)
        lines.append(f"    It leaves the joint *{at}* {amount}, rather than "
                     f"flat along the frame as an arc's endpoint otherwise "
                     f"runs.")
    return lines


def _band_host(text: str) -> str:
    """The host named inside ``band(<host>, inset: ...)``."""
    return text[len("band("):].split(",", 1)[0].strip()


def say_uses(uses: list, marks: Marks, glyph: str) -> list[str]:
    """§5.2 + v2.3 §3.3: the devices this glyph instantiates, and their ports.

    The device template had no prose at all, so a glyph that welded a device
    in said nothing about the strokes the device drew -- j's dot was simply
    absent from its own description.  The clause lands with `ports:` because
    `ports:` is the half that changes what the graph IS.
    """
    lines: list[str] = []
    for use in uses or []:
        device = f"{use.get('device')}"
        share = use.get("share", "full")
        how = ("the same device, numbers and all" if share == "full"
               else "that device's graph, drawn to this glyph's own measure")
        text = f"- It carries *{device}* — {how}"
        weld = use.get("weld") or {}
        if weld:
            bindings = ", ".join(f"its *{port}* to *{host}*"
                                 for port, host in sorted(weld.items()))
            text += f", welded by {bindings}"
        renames = use.get("as") or {}
        if renames:
            named = ", ".join(f"*{src}* as *{dst}*"
                              for src, dst in sorted(renames.items()))
            text += f", instantiated with {named}"
        lines.append(text + ".")
        # An override on a `use:` re-places one of the device's own points in
        # THIS glyph, and a description that does not say so leaves a reader
        # drawing the device where its owner put it -- which for the colon's
        # upper dot is the baseline.  Same obligation the construct's own
        # overrides carry (§5.1).
        for target, body in sorted((use.get("overrides") or {}).items()):
            where = f"{glyph}/use/{device}/{target}"
            parts = []
            if "h" in (body or {}):
                parts.append(say_h(body["h"], marks, where + ".h"))
            if "v" in (body or {}):
                parts.append(say_v(body["v"], marks, where + ".v"))
            lines.append(f"    ...except that *{target}* is re-placed here, "
                         f"{', '.join(parts)} — this glyph's own measurement, "
                         f"not the device's.")
        ports = use.get("ports") or {}
        for port, spec in sorted(ports.items()):
            kind = (spec or {}).get("junction")
            lines.append(f"    Where this glyph welds to it, the device's "
                         f"*{port}* is not a free end but a {kind} junction: "
                         f"the port becomes a joint here, which is a fact "
                         f"about this graph and not about the device.")
    return lines


def describe_edge(eid: str, edge: dict, marks: Marks, glyph: str) -> list[str]:
    where = f"{glyph}/{eid}"
    role = ROLE_PROSE.get(edge.get("role"), edge.get("role"))
    form = edge.get("form") or "(role default)"
    lines = []
    shape = FORM_PROSE.get(form, form)
    if form == "line" and edge.get("camber") is not None:
        shape = "a stroke bowed off its own chord"
    head = f"- **{eid}** — the {role}: {shape}"
    if edge.get("from") and edge.get("to"):
        head += f", running from *{edge['from']}* to *{edge['to']}*"
    if edge.get("via"):
        head += f", {VIA_PROSE.get(edge['via'], edge['via'])}"
    lines.append(head + ".")

    angle = edge.get("angle")
    if angle is not None:
        # A stroke whose direction is DECLARED must not read like one whose
        # direction is implied.
        lines.append("    " + say_angle(angle))

    bow = edge.get("camber")
    if bow is not None:
        # Curvature as style.  A `line` that declares one is
        # NOT a straight stroke, so the prose must say so or it lies about the
        # drawing -- which is the one thing F1's render half exists to catch.
        lines.append("    " + say_bow(bow))

    # Where this member's end sits at a meeting, and what direction it
    # takes there.  One block, one clause set (`say_meets`).
    meets = edge.get("meets")
    if meets is not None:
        # `meets:` is a block per END.  A mapping is one block, which is
        # what every file but g's `link` writes; a list is the edge that meets
        # a host at both ends, and it gets one clause set per end.
        blocks = meets if isinstance(meets, list) else [meets]
        for block in blocks:
            lines.extend(say_meets(block, marks, where))

    # The one WIDTH fact a description may state.  It is
    # the loudest thing an adopting file says -- the exclamation's bar foot is
    # 0.606 of its top -- so the prose says it or it lies about the drawing.
    taper = edge.get("taper")
    if taper is not None:
        lines.append("    " + say_taper(taper, marks, where))

    stack = edge.get("stack")
    if stack:
        # §6.4's generator: the tittle's two magnitudes.  They are declared
        # DOFs, and they are the description's two loudest numbers -- how high
        # the dot sits and how big it is -- so the prose says them.
        gap = _bare(say_v(stack.get("gap"), marks, where + ".stack.gap"))
        size = _bare(say_v(stack.get("size"), marks, where + ".stack.size"))
        axis = say_h(stack.get("axis"), marks, where + ".stack.axis")
        lines.append(
            f"    It is stacked over the *{stack.get('over', '?')}*: a clear "
            f"space of {gap}, then the dot's own height of {size}, standing "
            f"{axis}.")

    box = edge.get("box")
    if box:
        sides = ", ".join(say_side(s, box[s], marks, f"{where}.box.{s}")
                          for s in ("left", "right", "top", "bottom") if s in box)
        lines.append(f"    Its ring touches {sides}.")
    elif form == "ring":
        lines.append("    Its ring touches all four frame extremes.")

    through = edge.get("through") or []
    for i, item in enumerate(through):
        if item == "mirrored":
            # §4.2's terminator: the images of every preceding waypoint.
            lines.append("    ...and then the mirror image of every point "
                         "above, in reverse order.")
            continue
        if "node" in item:
            lines.append(f"    It passes through the node *{item['node']}*.")
            continue
        w = f"{where}#{i}"
        phrase = f"    It is pulled through a point " \
                 f"{say_h(item.get('h'), marks, w + '.h')}, " \
                 f"{say_v(item.get('v'), marks, w + '.v')}"
        if "tangent" in item:
            tangent = item["tangent"]
            if isinstance(tangent, str):
                spoken = say_construct(tangent, marks, w + ".tangent", "tangent")
                tp = (spoken if spoken is not None
                      else PARAMS.get(tangent[1:], f"the parameter {tangent}")
                      if tangent.startswith("$")
                      else f"the reference {tangent}")
            else:
                tp = marks.mark(f"a tangent of {tangent:g} degrees",
                                w + ".tangent")
            # `_bare` because a tunable's own phrase already starts "at the
            # ...", and "leaving it at at the tail waist lean" is not English.
            # The waist's own tangent is the first waypoint tangent written as
            # a declared DOF; s.yaml's is a `$role.param`, whose phrase carries
            # no preposition, which is why the seam only shows now.
            phrase += f", leaving it in the direction of {_bare(tp)}"
        if item.get("unpaired"):
            phrase += " (crossed once, so the symmetry does not pair it)"
        lines.append(phrase + ".")
    return lines


def describe_counter(cid: str, counter: dict) -> str:
    kind = counter.get("type")
    bounds = ", ".join(counter.get("bounds") or [])
    text = {"closed": f"- **{cid}** — a closed counter, lined by {bounds}",
            "open": f"- **{cid}** — a structurally open counter, lined by {bounds}",
            "aperture": f"- **{cid}** — an aperture (a style-governed opening), "
                        f"lined by {bounds}"}.get(kind, f"- **{cid}** — {kind}")
    if counter.get("opening"):
        text += f"; its opening is at {', '.join(counter['opening'])}"
    if counter.get("faces"):
        text += f", facing {counter['faces']}"
    if counter.get("throat"):
        text += f"; the throat it names is the {counter['throat']} gap"
    declared = say_tunable(counter.get("neutral")) if counter.get("neutral") else None
    if declared is not None:
        feature, neutral = declared
        text += (f", drawn as open as {feature} -- a choice of the genome "
                 f"(neutral: {neutral} of the frame), before the style's "
                 f"openness multiplies it")
    return text + "."


#: §5.1/§14.2's prose: "d is b mirrored (no other construction yields a d)".
TRANSFORM_PROSE = {
    "mirror-h": "mirrored left-to-right",
    "mirror-v": "mirrored top-to-bottom",
    "rotate180": "turned through half a circle",
    "reframe(cap)": "redrawn in the cap frame",
    "reframe(x)": "redrawn in the x-height frame",
}


def say_width(width) -> str:
    """The three width statements, in prose.

    The corpus says how wide a letter is in one of three ways, and an author
    reading this should see which one: a relation to another letter, a group
    the population isolates, or this letter's own freedom.
    """
    if isinstance(width, dict) and "cluster" in width:
        return (f"the *{width['cluster']}* cluster of the style's width "
                f"table -- a group the population isolates")
    text = str(width or "")
    if text.startswith("like("):
        return (f"the same as **{text[len('like('):-1]}**'s: the corpus "
                f"states a relation, and the style's width table carries no "
                f"entry of its own for this letter")
    if text.startswith("dof("):
        return (f"this letter's own width freedom, *{text[len('dof('):-1]}* "
                f"in the style's width table")
    return f"*{text}* in the style's width table"


def say_construction(block: dict) -> str:
    """One ``construction:`` as designer-English (§5.1, §14.2's templates)."""
    source = block.get("from", "?")
    transform = TRANSFORM_PROSE.get(block.get("transform"),
                                    block.get("transform"))
    strength = ("IS" if block.get("strength") == "is"
                else "is drawn like")
    alternates = block.get("alternates") or []
    if alternates:
        others = " or ".join(TRANSFORM_PROSE.get(a, a) for a in alternates)
        tail = f" -- or {others}, as the genome prefers"
    else:
        tail = " (no other construction yields this letter)"
    # `about: frame` is the default and says nothing
    # new; `about: extent` is a different drawing and says so.
    centre = (", turned about its own middle"
              if block.get("about") == "extent" else "")
    text = f"It {strength} *{source}*, {transform}{centre}{tail}."
    overrides = block.get("overrides") or {}
    if overrides:
        text += (f"  Its declared, cited exceptions are: "
                 f"{', '.join(sorted(overrides))}.")
    # v2.3 §4.4: an override warranted by the structural layer rather than by
    # a measurement.  Number-free by grammar, so the template is too.
    for target, body in sorted(overrides.items()):
        if isinstance(body, dict) and body.get("identity"):
            for axis in ("h", "v"):
                if axis in body:
                    text += (f"  And its *{target}* runs to the "
                             f"{body[axis]}, which is what makes it this "
                             f"letter and not the one it is drawn from.")
    return text


def describe(path: Path, alternate_name: str | None = None) -> tuple[str, Marks]:
    """Render one corpus file as prose.  Returns (prose, marks)."""
    doc = yaml.safe_load(path.read_text())
    marks = Marks()
    letter = doc.get("letter")
    out: list[str] = []

    if doc.get("advance_only"):
        out.append(f"**{letter}** (U+{doc['codepoint']:04X}) is a metrics-only "
                   f"glyph: it has no outline, and its advance is the genome's "
                   f"word space.")
        return "\n".join(out), marks

    if doc.get("construction") and not doc.get("alternates"):
        # §5.1/§14.2: a whole-glyph derivation IS the description.  It is
        # fully explained by construction -- there is nothing left to mark.
        out.append(f"**{letter}** (U+{doc['codepoint']:04X}).")
        out.append(say_construction(doc["construction"]))
        claimed = say_asserts(doc.get("asserts"), letter)
        if claimed:
            out.append("")
            out.append("What the drawing only implies, claimed out loud:")
            out.extend(claimed)
        out.append("")
        out.append("Unexplained placements in this description: **0**.")
        return "\n".join(out), marks

    name = alternate_name or doc.get("default")
    var = (doc.get("alternates") or {})[name]

    def say_disabled() -> list[str]:
        """A parked form says so before it says anything else."""
        if not var.get("disabled"):
            return []
        reason = " ".join((var.get("reason") or "").split())
        if reason:
            reason = reason[0].upper() + reason[1:]
        return ["", f"**This form is disabled: no house may select it.** "
                    f"{reason}"]

    if var.get("construction"):
        out.append(f"**{letter}** (U+{doc['codepoint']:04X}), construction "
                   f"*{name}*"
                   f"{' (the default)' if name == doc.get('default') else ''}.")
        out.extend(say_disabled())
        out.append(say_construction(var["construction"]))
        out.append("")
        out.append("Unexplained placements in this description: **0**.")
        return "\n".join(out), marks
    width = var.get("width") or doc.get("width")
    frame = FRAME_PROSE.get((doc.get("frame") or {}).get("vertical"), "?")

    out.append(f"**{letter}** (U+{doc['codepoint']:04X}), construction "
               f"*{name}*{' (the default)' if name == doc.get('default') else ''}.")
    out.extend(say_disabled())
    out.append(f"Draw it in a frame whose full height is {frame} and whose "
               f"width is {say_width(width)}. "
               f"All positions below are centreline positions in that frame.")

    _EDGE_ROLES.clear()
    _EDGE_ROLES.update({eid: ROLE_PROSE.get(body.get("role"), body.get("role"))
                        for eid, body in (var.get("edges") or {}).items()
                        if body.get("role")})

    nodes = var.get("nodes") or {}
    out.append("")
    # A glyph may have no nodes of its own because every one of them is
    # INSTANTIATED -- the colon, the two dashes and the double quote declare
    # nothing and weld everything -- and "all closed rings" is simply wrong
    # about those.  The two cases are told apart by whether the alternate
    # carries a `use:`.
    if nodes:
        out.append("Points:")
    elif var.get("use"):
        out.append("Points: none of its own — every point of this glyph "
                   "belongs to a device it carries, listed below.")
    else:
        out.append("Points: none — the letter is all closed rings.")
    terminals = var.get("terminals") or {}
    for nid in sorted(nodes):
        out.append(describe_node(nid, nodes[nid], marks, letter,
                                 terminals.get(nid)))

    out.append("")
    edges = var.get("edges") or {}
    out.append("Strokes:" if edges or not var.get("use") else
               "Strokes: none of its own — every stroke of this glyph is "
               "drawn by a device it carries, listed below.")
    for eid in sorted(edges):
        out.extend(describe_edge(eid, edges[eid], marks, letter))

    device_lines = say_uses(var.get("use"), marks, letter)
    if device_lines:
        out.append("")
        out.append("Devices this glyph carries:")
        out.extend(device_lines)

    counters = var.get("counters") or {}
    out.append("")
    if counters:
        out.append("Enclosed regions:")
        for cid in sorted(counters):
            out.append(describe_counter(cid, counters[cid]))
    else:
        out.append("Enclosed regions: none.")

    claimed = say_asserts(doc.get("asserts"), letter)
    if claimed:
        out.append("")
        out.append("What the drawing only implies, claimed out loud:")
        out.extend(claimed)

    out.append("")
    out.append(f"Unexplained placements in this description: **{marks.count}**.")
    return "\n".join(out), marks


def corpus_files() -> dict[str, Path]:
    return {p.stem: p for p in sorted(CORPUS.rglob("*.yaml"))
            if p.name not in REGISTRIES}


NAME_BY_CHAR = {"period": "period", "comma": "comma", "space": "space"}


def resolve(name: str, files: dict[str, Path]) -> Path | None:
    """Accept a file stem ('eight'), a letter ('n'), or a path."""
    if name in files:
        return files[name]
    p = Path(name)
    return p if p.exists() else None


def bindings_view(letters: list[str], feature: str | None) -> int:
    """``--bindings``: what each ``dof(...)`` at these glyphs actually reads.

    The ledger row is not at the point of use: the corpus says
    ``dof(hook_depth)`` and the row is ``observations/bindings.yaml``'s to
    name.  This view puts them back together -- the binding at the site, with
    the row's own kind, value and refusal, and whether a genome dial
    reaches it.
    """
    from phene_type.schema import loader
    from phene_type.model.placement_constructs import Tunable

    corpus = loader.load_corpus()
    table, ledger = corpus.bindings, corpus.observations
    wanted = set(letters) if letters else None
    dials: dict[str, set[str]] = {}
    for name, letter in sorted(corpus.characters.items()):
        for value in _walk_tunable_names(letter, Tunable):
            dials.setdefault(value, set()).add(name)
    for name in sorted(table.features):
        entry = table.features[name]
        glyphs = sorted(table.uses.get(name, ()))
        if feature and name != feature:
            continue
        if wanted is not None and not wanted.intersection(glyphs):
            continue
        print(f"dof({name})")
        for glyph in sorted(entry.rows) or [""]:
            key = entry.rows[glyph]
            row = ledger.get(key)
            scope = f"  [for {glyph}]" if entry.shared_by else ""
            dial = (f"genome dial 'tunables: {{{name}: ±d}}'"
                    if entry.is_dof else "no genome dial")
            print(f"  {entry.form}: row({key})"
                  f"{', by: class' if entry.by_class else ''}{scope}")
            print(f"    ledger kind {row.kind if row else '?'}, "
                  f"value {row.value if row else '?'}; {dial}")
            refused = getattr(row, "refused", None) if row else None
            if refused is not None:
                read = refused.read if refused.read is not None else "none"
                print(f"    refused: row {refused.row or 'none'}, read {read}")
                print(f"      {'gate' if refused.gate else 'reason'}: "
                      f"{' '.join(str(refused.what).split())[:200]}")
            for field in ("aims_at", "settles", "pending"):
                text = getattr(row, field, None) if row else None
                if text:
                    print(f"    {field}: {' '.join(str(text).split())[:150]}")
        if entry.claim:
            print(f"    claim: {entry.claim}({sorted(set(entry.rows.values()))[0]})")
        if entry.shared_by:
            print(f"    shared_by: [{', '.join(entry.shared_by)}]"
                  f"  -- cited by {', '.join(glyphs)}")
        print(f"    cited by: {', '.join(glyphs) or '(nothing)'}")
    return 0


def _walk_tunable_names(obj, Tunable, memo=None):
    memo = set() if memo is None else memo
    if id(obj) in memo:
        return
    memo.add(id(obj))
    if isinstance(obj, Tunable):
        yield obj.name
    if isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _walk_tunable_names(item, Tunable, memo)
        return
    if isinstance(obj, dict):
        for item in obj.values():
            yield from _walk_tunable_names(item, Tunable, memo)
        return
    for slot in getattr(obj, "__dataclass_fields__", {}):
        yield from _walk_tunable_names(getattr(obj, slot), Tunable, memo)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("letters", nargs="*", help="letter names or file stems")
    ap.add_argument("--all", action="store_true", help="every corpus glyph")
    ap.add_argument("--alternate", default=None, help="alternate name (single letter only)")
    ap.add_argument("--counts", action="store_true",
                    help="print only the per-glyph unexplained-placement counts")
    ap.add_argument("--bindings", action="store_true",
                    help="what each dof(...) reads (the binding view)")
    ap.add_argument("--feature", default=None,
                    help="with --bindings: just this one feature")
    args = ap.parse_args(argv)

    if args.bindings or args.feature:
        return bindings_view(args.letters, args.feature)

    files = corpus_files()
    if args.all:
        targets = [files[k] for k in sorted(files, key=lambda s: (s.lower(), s))]
    elif args.letters:
        targets = []
        for name in args.letters:
            path = resolve(name, files)
            if path is None:
                print(f"describe.py: no corpus file for {name!r}", file=sys.stderr)
                return 1
            targets.append(path)
    else:
        ap.print_help()
        return 1

    tally: list[tuple[int, str]] = []
    for path in targets:
        # F6's scope is ALL ALTERNATES (§2.0 item 16): a mark hiding in a
        # non-default form is still a placement the language could not say.
        doc = yaml.safe_load(path.read_text())
        names = ([args.alternate] if args.alternate and len(targets) == 1
                 else sorted((doc.get("alternates") or {"": None})))
        for name in names:
            prose, marks = describe(path, name or None)
            label = path.stem if len(names) == 1 else f"{path.stem}/{name}"
            tally.append((marks.count, label))
            if not args.counts:
                print(prose)
                print()
                print("-" * 72)
                print()
        continue
        if not args.counts:
            print(prose)
            print()
            print("-" * 72)
            print()

    if args.counts:
        print(f"{'glyph':<10}{'unexplained placements':>24}")
        for count, stem in sorted(tally, key=lambda t: (-t[0], t[1])):
            print(f"{stem:<10}{count:>24}")
        print(f"{'TOTAL':<10}{sum(c for c, _ in tally):>24}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
