"""Reader for ``observations/observed.yaml`` -- the observation ledger.

The ledger is **not** a corpus file.
BOUNDARIES §2.3: it is the observation tier and it lives
in the top-level ``observations/`` directory, outside ``corpus/``
and outside the corpus freeze hash, so that a third party can replace it
wholesale without that reading as a corpus edit (§2.2).
:func:`phene_type.schema.loader.ledger_path` resolves it.

Strictness is the loader's own three rules -- unknown key, duplicate key,
missing required field, all errors -- plus the per-kind requirements of §1.2:
``seed`` rows carry ``settles:`` and a grid value, ``control`` rows carry
``aims_at:``.  ``ledger-names-a-face`` is here too, and it is an ERROR rather
than a lint finding (FACT3-RETIREMENT §3.1): it is the gate that keeps every
face of the population out of the ledger's prose, over the alphabet
:func:`~phene_type.model.observations.references` reads from the population
manifest, so a malformed row cannot smuggle a face name back in.  It binds
every row of every kind, because the reason for it -- *"keep
references to the referenced typefaces minimal"* -- is not about one kind's
shape.

§1.1's seed-grid rule has exactly one narrow exemption, marked
row by row: a ``projection: true`` seed is a ``near:`` PROJECTION INPUT -- a
coordinate on another edge's curve, whose precision is the curve's and not the
author's -- and coarsening one moves ink (§0.4, measured on Q).  The *checks that need the bound artifact* (verdict, mean,
subject binding) live in :mod:`phene_type.schema.ledger_check`, F11's home,
because they need ``refdata/wide/verdicts.json`` exactly as F5 does.
"""

from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from phene_type.model.errors import SchemaError
from phene_type.model.evidence import STYLE_CLASSES
from phene_type.model.expr import Attr, Binary, Call, Name, Number, Unary, parse_arith
from phene_type.model.observations import (
    LEDGER_PRECISION,
    Ledger,
    NOT_TRIED,
    OBSERVATION_KINDS,
    Observation,
    Refusal,
    ledger_round,
    on_seed_grid,
    references,
)

__all__ = ["LEDGER_FILENAME", "check_refusals", "load_observations",
           "resolve_values"]

#: The ledger's name at the corpus root.
LEDGER_FILENAME = "observed.yaml"

#: Keys each kind admits, beyond the universal ``kind``/``value``.
_EXTRA_KEYS: Mapping[str, tuple[str, ...]] = {
    "universal": ("as", "reason"),
    "norm": ("columns", "as", "reason"),
    "control": ("aims_at", "derive", "pending", "refused", "as", "reason"),
    "neutral": ("derive", "pending", "as", "reason"),
    "seed": ("settles", "projection", "refused", "as", "reason"),
}
#: The kinds a ``refused:`` line may appear on at all.  A ``control``
#: narrows further -- only one with no ``derive:`` -- which :func:`_row` states,
#: because the key table cannot see another key's presence.
_REFUSAL_KINDS = ("control", "seed")
#: ``provenance:`` is retired.  The field was parsed and read by nothing; its
#: 177 prose entries said, on an authored row, what refused the value, and said
#: on every other row what the row's own population reading already says.  Named
#: here so the loader can refuse it in its own terms rather than as one more
#: unknown key.
_RETIRED_KEYS = ("provenance",)
#: What a row of each kind must STATE.  ``value`` is not in this table for
#: two kinds: a ``neutral`` may omit it and read its
#: population row, a ``control`` may replace it with ``derive:``.  The
#: per-kind rules in :func:`_row` carry what the table cannot.
_REQUIRED: Mapping[str, tuple[str, ...]] = {
    "universal": ("value",),
    "norm": ("columns",),
    "control": ("aims_at",),
    "neutral": (),
    "seed": ("value", "settles"),
}


def _string(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise SchemaError(f"{where}: expected a string, got {value!r}")
    return value


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(f"{where}: expected a number, got {value!r}")
    return float(value)


@lru_cache(maxsize=1)
def _face_pattern() -> "re.Pattern[str] | None":
    """One alternation over every population face name, or ``None``.

    Word-bounded and case-sensitive: the manifest's own spelling is what a row
    would have to write to name a face, and a bare substring test over a
    hundred family names would fire on ordinary prose.  ``None`` when the
    manifest is not installed -- an environment with no population cannot say
    which names are faces, and a gate that invents its own list is worse
    than none.
    """
    names = references()
    if not names:
        return None
    body = "|".join(re.escape(name) for name in names)
    # grouped, deliberately: an ungrouped alternation binds looser than the
    # lookarounds, so only the first name would get the lookbehind and only
    # the last the lookahead, and every name between them would match as a
    # bare substring.
    return re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9])")


def _check_no_face_named(where: str, texts: Mapping[str, str | None]) -> None:
    """``ledger-names-a-face``: the gate that keeps the references minimal.

    FACT3-RETIREMENT §3.1.  It binds every row of every kind, over every text
    a reader sees: the rule is to *"keep references to the referenced
    typefaces minimal"*, which is a property of the ledger and not
    of one row shape.

    An ERROR rather than a lint finding: a finding that only warns keeps
    nothing.  Per-face detail is a reference measurement and
    regenerable (``tools/measure_refs.py``), so nothing is lost by refusing it.
    """
    pattern = _face_pattern()
    if pattern is None:
        return
    for field_name, text in sorted(texts.items()):
        if text is None:
            continue
        found = pattern.search(text)
        if found:
            raise SchemaError(
                f"{where}/{field_name}: ledger-names-a-face -- "
                f"{found.group()!r} is a face of the population, and no "
                f"ledger row names one: the value and what refused it are what "
                f"the ledger needs, and which face read what is a reference "
                f"measurement.  "
                f"The alphabet is every face refdata/fonts.yaml names "
                f"(FACT3-RETIREMENT §3.1, §7.3; BOUNDARIES §3)")


#: A ``refused:`` mapping's closed key set, and the two that always appear.
_REFUSAL_KEYS = ("row", "read", "gate", "reason")
#: The literal a ``row:``/``read:`` uses to say "there was none".
_NONE = "none"


def _refusal(data: object, *, where: str) -> Refusal:
    """One ``refused:`` line: ``{row:, read:, gate|reason:}`` and nothing else.

    The grammar, stated once.  Three shape rules and no prose:

    * exactly ``row:``, ``read:`` and ONE of ``gate:`` / ``reason:``;
    * ``row:`` is a measure name or the literal ``none``, and ``none`` may only
      be paired with ``reason:`` -- a GATE is something the tree runs against a
      row, so a gate with no row to run against is not a refusal anyone can
      re-check;
    * ``read:`` is a number or the literal ``none``.

    That the named measure exists in the bound artifact is checked later, by
    :func:`check_refusals`, for the same reason every other population check
    is: this function has no artifact.
    """
    if not isinstance(data, dict):
        raise SchemaError(f"{where}: refused: is a mapping "
                          f"{{row:, read:, gate|reason:}}, got "
                          f"{type(data).__name__}")
    unknown = sorted(set(data) - set(_REFUSAL_KEYS))
    if unknown:
        raise SchemaError(f"{where}: unknown key(s) {unknown} on a refused:; "
                          f"allowed are {sorted(_REFUSAL_KEYS)}")
    missing = sorted({"row", "read"} - set(data))
    if missing:
        raise SchemaError(f"{where}: a refused: states {missing} -- the row "
                          f"that was read and what it read, or the literal "
                          f"'{_NONE}' where there was none")
    words = sorted({"gate", "reason"}.intersection(data))
    if len(words) != 1:
        raise SchemaError(
            f"{where}: a refused: names what refused it in exactly one of "
            f"gate: (a bar the tree re-runs -- a tier bar with before and "
            f"after, a probe's own control, a hygiene error) or reason: (a "
            f"ground no bar states -- a false derivation, a form no face "
            f"draws, '{NOT_TRIED}'); got {words or 'neither'}")
    word = words[0]
    text = _string(data[word], f"{where}/{word}")
    if not text.strip():
        raise SchemaError(f"{where}/{word}: a refusal says what refused it")

    raw_row = data["row"]
    if raw_row is None or (isinstance(raw_row, str) and raw_row == _NONE):
        row_name = None
    else:
        row_name = _string(raw_row, f"{where}/row")
        if not row_name.strip():
            raise SchemaError(f"{where}/row: a measure name, or '{_NONE}'")
    if row_name is None and word != "reason":
        raise SchemaError(
            f"{where}: refused: row: {_NONE} names no row for a gate: to have "
            f"run against, so the refusal states its ground in reason: "
            f"instead")

    raw_read = data["read"]
    if raw_read is None or (isinstance(raw_read, str) and raw_read == _NONE):
        read = None
    else:
        read = _number(raw_read, f"{where}/read")
    return Refusal(row=row_name, read=read,
                   gate=text if word == "gate" else None,
                   reason=text if word == "reason" else None)


def _row(key: str, data: object, *, where: str) -> Observation:
    if not isinstance(data, dict):
        raise SchemaError(f"{where}: an observation row is a mapping, got "
                          f"{type(data).__name__}")
    if "kind" not in data:
        raise SchemaError(f"{where}: every row states its kind:; allowed are "
                          f"{list(OBSERVATION_KINDS)}")
    kind = data["kind"]
    if kind not in OBSERVATION_KINDS:
        raise SchemaError(f"{where}/kind: unknown observation kind {kind!r}; "
                          f"allowed are {list(OBSERVATION_KINDS)}")
    retired = sorted(set(data).intersection(_RETIRED_KEYS))
    if retired:
        raise SchemaError(
            f"{where}: {retired} retired with H-7 (2026-09-14).  A row whose "
            f"value the POPULATION supplies is its own provenance; a row whose "
            f"value an AGENT chose -- a seed, or a control with no derive: -- "
            f"says what refused it in a structured refused: "
            f"{{row:, read:, gate|reason:}} instead")
    allowed = ("kind", "value") + _EXTRA_KEYS[kind]
    if "refused" in data and kind not in _REFUSAL_KINDS:
        raise SchemaError(
            f"{where}: refused: records what refused a value an AGENT chose, "
            f"and a {kind} row's value is read from the population or derived "
            f"over it; it is allowed on a seed, and on a control with no "
            f"derive:, and nowhere else")
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise SchemaError(f"{where}: unknown key(s) {unknown} on a {kind} row; "
                          f"allowed are {sorted(allowed)}")
    missing = sorted(set(_REQUIRED[kind]) - set(data))
    if missing:
        raise SchemaError(f"{where}: a {kind} row must state {missing} (§1.2)")

    value = _number(data["value"], f"{where}/value") if "value" in data else None
    columns: dict[str, float] = {}
    if "columns" in data:
        body = data["columns"]
        if not isinstance(body, dict) or not body:
            raise SchemaError(f"{where}/columns: a norm row's columns are a "
                              f"non-empty map of style class -> value")
        for name, entry in body.items():
            if name not in STYLE_CLASSES:
                raise SchemaError(f"{where}/columns/{name}: unknown style class; "
                                  f"allowed are {list(STYLE_CLASSES)}")
            columns[str(name)] = _number(entry, f"{where}/columns/{name}")

    projection = data.get("projection", False)
    if not isinstance(projection, bool):
        raise SchemaError(f"{where}/projection: expected true or false, got "
                          f"{projection!r}")
    record = _string(data["record"], f"{where}/record") if "record" in data else None
    degenerate = (_string(data["degenerate"], f"{where}/degenerate")
                  if "degenerate" in data else None)
    settles = (_string(data["settles"], f"{where}/settles")
               if "settles" in data else None)
    aims_at = (_string(data["aims_at"], f"{where}/aims_at")
               if "aims_at" in data else None)
    refused = (_refusal(data["refused"], where=f"{where}/refused")
               if "refused" in data else None)
    as_note = _string(data["as"], f"{where}/as") if "as" in data else None
    reason = _string(data["reason"], f"{where}/reason") if "reason" in data else None
    pending = (_string(data["pending"], f"{where}/pending")
               if "pending" in data else None)
    derive = _string(data["derive"], f"{where}/derive") if "derive" in data else None
    if derive is not None:
        if not derive.strip():
            raise SchemaError(f"{where}/derive: an expression over population "
                              f"rows, or no key at all")
        parse_arith(derive, where=f"{where}/derive")   # shape, here; value later

    # Every row, every kind, and FIRST: ``ledger-names-a-face`` outlived the
    # ``sample`` kind it was written for (FACT3-RETIREMENT §7.3), and it is
    # checked before the §3.D shape rules so a row that both names a face and
    # is missing a reason: still reports the gate that rule sets.
    _check_no_face_named(where, {"record": record,
                                 "refused": refused.what if refused else None,
                                 "refused/row": (refused.row if refused
                                                 else None),
                                 "degenerate": degenerate,
                                 "reason": reason})

    # BOUNDARIES §2 rule 7: a ledger value is
    # read from a population row, computed by a stated expression over rows, or
    # it does not exist.  A number "kept as a house choice" is none of the
    # three -- an override belongs in a GENOME -- so a row that still
    # states one has to say what is missing:
    #
    #   ``pending:``  the probe that would make it computable (a step-F queue
    #                 entry, and lint counts them down);
    #   ``reason:``   only for a CONTROL whose correction term is a genome dial
    #                 or a frame limit, which no population probe can supply.
    if kind == "neutral" and value is not None and not (pending or reason):
        raise SchemaError(
            f"{where}: a neutral that STATES a value is off its row's mean, "
            f"and rule 7 admits that only while something is OUTSTANDING: "
            f"name the probe in pending:, or -- where no probe can ever close "
            f"it, because the difference is a genome's own to state -- say so "
            f"in reason:.  Otherwise drop the value: and read the row "
            f"instead")
    if kind == "control" and derive is not None and refused is not None:
        raise SchemaError(
            f"{where}: a control with a derive: takes its value from the "
            f"population, so nothing refused it; refused: is for a control "
            f"that still states a number of its own")
    if kind == "control":
        if value is None and derive is None:
            raise SchemaError(
                f"{where}: a control states value: or derive: (§3.D rule 2)")
        if derive is None and not (pending or reason):
            raise SchemaError(
                f"{where}: a control with no derive: states what is missing -- "
                f"pending:, the probe that would make it computable, or "
                f"reason:, why no population probe ever can (§3.D rule 2)")

    if kind == "seed":
        assert value is not None and settles is not None
        if not settles.strip():
            raise SchemaError(f"{where}/settles: a seed pre-registers the NAME of "
                              f"the probe that would settle it (§1.5)")
        if not on_seed_grid(value) and not projection:
            raise SchemaError(
                f"{where}/value: {value} is off the {0.05} grid; §1.1's ledger "
                f"vocabulary rule puts every seed on it -- a measured row "
                f"carries what it measures, a seed carries a coarse choice")
    if kind == "control":
        assert aims_at is not None
        if not aims_at.strip():
            raise SchemaError(f"{where}/aims_at: a control names the measurement "
                              f"it renders (B1)")
    return Observation(key=key, kind=kind, value=value, columns=columns,
                       settles=settles, record=record, aims_at=aims_at,
                       refused=refused, as_note=as_note,
                       degenerate=degenerate, projection=projection,
                       derive=derive, authored_value=value, reason=reason,
                       pending=pending,
                       row_read=(kind == "neutral" and value is None
                                 and derive is None))


# ---------------------------------------------------------------------------
# The values the ledger COMPUTES
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _bound_population():
    """The bound verdicts artifact, loaded once per process.

    A local import: :mod:`phene_type.schema.evidence_check` reads the corpus
    loader, which reads this module, so the cycle is broken at call time
    exactly as ``load_yaml``'s is.  Cached because every corpus load now
    resolves values through it and the artifact is 668 immutable rows; a
    caller with its own population passes ``wide=`` and never touches this.
    """
    from phene_type.schema.evidence_check import load_wide   # local: cycle
    return load_wide()


def _population_mean(wide, measure: str, where: str) -> float:
    entry = wide.row(measure)
    if entry is None:
        raise SchemaError(
            f"{where}: row({measure}) names no row of the bound population "
            f"artifact; a computed ledger value reads the population or it "
            f"does not exist (BOUNDARIES §2 rule 7)")
    mean = entry.get("mean")
    if not isinstance(mean, (int, float)):
        raise SchemaError(f"{where}: the population row {measure} carries no "
                          f"numeric mean")
    return float(mean)


def _class_mean(wide, measure: str, style: str, where: str) -> float:
    entry = wide.row(measure)
    if entry is None:
        raise SchemaError(f"{where}: row({measure}) names no population row")
    if style not in STYLE_CLASSES:
        raise SchemaError(f"{where}: .class({style}) is not a style class; "
                          f"allowed are {list(STYLE_CLASSES)}")
    column = (entry.get("classes") or {}).get(style)
    mean = column.get("mean") if isinstance(column, dict) else None
    if not isinstance(mean, (int, float)):
        raise SchemaError(f"{where}: the population row {measure} has no "
                          f"{style!r} column")
    return float(mean)


def _row_call_key(node, where: str) -> str:
    if not isinstance(node, Call) or node.head != "row":
        raise SchemaError(f"{where}: a derive: leaf is row(<key>); got "
                          f"{node!r}")
    if node.keywords or len(node.positional) != 1:
        raise SchemaError(f"{where}: row(...) takes exactly one key")
    argument = node.positional[0]
    if not isinstance(argument, Name):
        raise SchemaError(f"{where}: row(...)'s argument is a measure name")
    return argument.text


def _evaluate(node, wide, where: str) -> float:
    """Evaluate one ``derive:`` node against the bound population."""
    if isinstance(node, Number):
        return float(node.value)
    if isinstance(node, Unary):
        return -_evaluate(node.operand, wide, where)
    if isinstance(node, Binary):
        left = _evaluate(node.left, wide, where)
        right = _evaluate(node.right, wide, where)
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if right == 0:
            raise SchemaError(f"{where}: division by zero in derive:")
        return left / right
    if isinstance(node, Attr):
        if node.name != "class":
            raise SchemaError(f"{where}: .{node.name}(...) is not a derive: "
                              f"postfix; the only one is .class(<style>)")
        return _class_mean(wide, _row_call_key(node.base, where),
                           node.argument, where)
    return _population_mean(wide, _row_call_key(node, where), where)


def resolve_values(ledger: Ledger, wide=None) -> Ledger:
    """Fill in every value the ledger computes rather than types.

    Two shapes:

    * a ``neutral`` with no ``value:`` reads its own population row's mean at
      :data:`~phene_type.model.observations.LEDGER_PRECISION`;
    * a ``control`` with a ``derive:`` evaluates it over the population's
      rows.  Where the row ALSO states a ``value:``, the typed number is what
      ships -- geometry never moves because an expression was written down --
      and the disagreement is reported by lint
      (:attr:`~phene_type.model.observations.Observation.derive_disagrees`).

    The join (§1.4) is untouched: it still reads ``row.value``, which is now
    a number the ledger computed rather than one it stated.
    """
    needs = [row for row in ledger.rows.values()
             if row.row_read or row.derive is not None]
    if not needs:
        return ledger
    if wide is None:
        wide = _bound_population()
    for row in needs:
        where = f"observed.yaml/{row.key}"
        if row.derive is not None:
            derived = ledger_round(_evaluate(
                parse_arith(row.derive, where=f"{where}/derive"), wide,
                f"{where}/derive"))
            ledger.rows[row.key] = replace(
                row, derived_value=derived,
                value=row.authored_value if row.authored_value is not None
                else derived)
        else:
            ledger.rows[row.key] = replace(
                row, value=ledger_round(_population_mean(wide, row.key, where)))
    return ledger


def check_refusals(ledger: Ledger, wide=None) -> Ledger:
    """The one population check: a refusal's ``row:`` names a real row.

    The half of the grammar :func:`_refusal` cannot state, for the same reason
    ``derive:``'s leaves are resolved here and not there -- it takes the bound
    artifact.  ``row: none`` is exempt by construction: it is the spelling for
    a refusal that happened before any row landed, and the loader has already
    required a ``reason:`` to go with it.

    Skipped whole where no artifact is installed, exactly as
    :func:`resolve_values` skips a ledger with nothing to resolve: an
    environment with no population cannot say which measures exist.
    """
    named = [row for row in ledger.rows.values()
             if row.refused is not None and row.refused.row is not None]
    if not named:
        return ledger
    if wide is None:
        try:
            wide = _bound_population()
        except Exception:          # no population installed: nothing to check
            return ledger
    for row in named:
        measure = row.refused.row
        if wide.row(measure) is None:
            raise SchemaError(
                f"observed.yaml/{row.key}/refused/row: {measure} names no row "
                f"of the bound population artifact.  A refusal cites what was "
                f"READ; where nothing landed, the spelling is 'row: none' with "
                f"the ground in reason:")
    return ledger


def load_observations(path: Path | str, *, wide=None) -> Ledger:
    """Load the ledger.  A missing file is an empty ledger, not an error.

    Duplicate keys are a **load error**: the corpus reader's strict
    YAML loader rejects them before PyYAML's last-wins resolution can hide
    one, which is the same guard ``load_letter`` applies to letters.

    *wide* is the bound population a computed value resolves against; it
    defaults to the shipped artifact.  Passing one is how a swapped ledger
    (BOUNDARIES §2.2) brings its own reference measurements with it.
    """
    from phene_type.schema.loader import load_yaml   # local: import cycle

    path = Path(path)
    if not path.exists():
        return Ledger(source=str(path))
    raw = load_yaml(path)
    where = path.name
    if raw is None:
        return Ledger(source=str(path))
    if not isinstance(raw, dict):
        raise SchemaError(f"{where}: expected a mapping, got "
                          f"{type(raw).__name__}")
    unknown = sorted(set(raw) - {"observations"})
    if unknown:
        raise SchemaError(f"{where}: unknown top-level key(s) {unknown}; the "
                          f"ledger is one 'observations:' map")
    body = raw.get("observations") or {}
    if not isinstance(body, dict):
        raise SchemaError(f"{where}/observations: expected a mapping, got "
                          f"{type(body).__name__}")
    rows: dict[str, Observation] = {}
    for key, entry in body.items():
        if not isinstance(key, str) or not key:
            raise SchemaError(f"{where}/observations: a row key is a measure "
                              f"name, got {key!r}")
        rows[key] = _row(key, entry, where=f"{where}/observations/{key}")
    return check_refusals(resolve_values(Ledger(rows, source=str(path)), wide),
                          wide)
