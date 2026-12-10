"""The v2 construct mini-language: ``head(arg, key: value)`` in a YAML scalar.

The language writes its constructs as function calls -- ``on(stem)``,
``beside(centre, away: stem)``, ``invariant(B_upper_widest_v_over_ink_height, value: 0.75)``.
Most of those are **not valid YAML** as the design document prints them: a
plain scalar may not contain ``": "``, and inside a flow mapping a ``,``
closes the entry.  ``at: on(eye, near: top-right)`` and
``evidence: invariant(m, value: 0.75)`` both die in the YAML scanner before
any PheneType code sees them (verified against pyyaml).

Batch 0a therefore fixes the surface rule, which the design left implicit:

* a v2 construct is a **string scalar**, parsed by this module, never by YAML;
* it may be written bare where YAML permits (``on(stem)``, ``above(centre)``,
  ``solve``) and **must be quoted** where it carries an argument list with
  ``,`` or ``": "`` (``"on(eye, near: top-right)"``,
  ``"invariant(B_upper_widest_v_over_ink_height, value: 0.75)"``).

Quoting is a YAML-level detail, so both spellings reach this parser as the
same text and the ambiguity is closed without changing the design's syntax.

The grammar (closed; there is no arithmetic):

.. code-block:: text

    expr    := call | map | name | number | string
    call    := NAME '(' [args] ')'
    args    := arg (',' arg)*
    arg     := NAME ':' expr | expr
    map     := '{' [NAME ':' expr (',' NAME ':' expr)*] '}'
    NAME    := [A-Za-z_$] [A-Za-z0-9_.$@-]* ('/' NAME)?
    number  := '-'? DIGITS ['.' DIGITS]
    string  := '"' ... '"'

Keyword arguments are order-free and unique; positional arguments keep their
order.  Nothing here knows what a construct *means*: the loader maps heads to
schemas and the validator judges them.

**The arithmetic surface.**  The sentence above --
"there is no arithmetic" -- is a rule about the
CORPUS: :func:`parse_expr` refuses an operator, so no description has one.  The observation ledger's ``derive:``
is a second, opt-in entry point over the same scanner
(:func:`parse_arith`), because a control that says in prose *"the foot is the
top less the height"* should say it in a form the loader can evaluate rather
than in a form a reader has to re-do by hand:

.. code-block:: text

    arith   := sum
    sum     := product (('+' | '-') product)*
    product := unary (('*' | '/') unary)*
    unary   := '-' unary | postfix
    postfix := atom ('.' NAME '(' NAME ')')*
    atom    := number | call | '(' sum ')'

The one postfix form in use is ``row(<key>).class(<style class>)``, a class
column of a population row.  Bare names are deliberately NOT atoms: every
leaf of a ``derive:`` is a number or a call, so an expression cannot quietly
name something the evaluator does not resolve.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from phene_type.model.errors import SchemaError

__all__ = [
    "Attr",
    "Binary",
    "Call",
    "Expr",
    "MapExpr",
    "Name",
    "Number",
    "Text",
    "Unary",
    "call_keys",
    "expect_call",
    "is_construct",
    "parse_arith",
    "parse_expr",
    "single_row_name",
]


@dataclass(frozen=True)
class Name:
    """A bare identifier: ``centre``, ``stem``, ``top-right``, ``$bowl.band``."""

    text: str

    def __str__(self) -> str:
        return self.text


@dataclass(frozen=True)
class Number:
    """A numeric literal inside a construct."""

    value: float

    def __str__(self) -> str:
        return repr(self.value)


@dataclass(frozen=True)
class Text:
    """A double-quoted string literal (evidence prose)."""

    value: str

    def __str__(self) -> str:
        return f'"{self.value}"'


@dataclass(frozen=True)
class MapExpr:
    """A brace map inside a construct: ``near: {h: 0.80, v: -0.05}``."""

    items: Mapping[str, "Expr"]

    def __str__(self) -> str:
        body = ", ".join(f"{k}: {v}" for k, v in self.items.items())
        return "{" + body + "}"


@dataclass(frozen=True)
class Call:
    """``head(positional..., keyword: value...)``."""

    head: str
    positional: tuple["Expr", ...] = ()
    keywords: Mapping[str, "Expr"] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.keywords is None:
            object.__setattr__(self, "keywords", {})

    def __str__(self) -> str:
        parts = [str(item) for item in self.positional]
        parts += [f"{k}: {v}" for k, v in self.keywords.items()]
        return f"{self.head}(" + ", ".join(parts) + ")"


@dataclass(frozen=True)
class Binary:
    """``left <op> right`` for ``op`` in ``+ - * /`` (``derive:`` only)."""

    op: str
    left: "Expr"
    right: "Expr"

    def __str__(self) -> str:
        return f"({self.left} {self.op} {self.right})"


@dataclass(frozen=True)
class Unary:
    """A leading minus (``derive:`` only)."""

    op: str
    operand: "Expr"

    def __str__(self) -> str:
        return f"{self.op}{self.operand}"


@dataclass(frozen=True)
class Attr:
    """``<base>.<name>(<argument>)`` -- in practice ``.class(grotesque)``."""

    base: "Expr"
    name: str
    argument: str

    def __str__(self) -> str:
        return f"{self.base}.{self.name}({self.argument})"


Expr = Name | Number | Text | MapExpr | Call | Binary | Unary | Attr

_NAME_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$")
#: ``@`` joins a glyph to the ALTERNATE a two-subject measure is read on --
#: ``a@double_storey_vs_b_bowl_left_delta`` -- and is the only place it
#: appears.  It is a
#: name BODY character and never a start character, so nothing else in the
#: grammar changes: a bare ``@`` is still not a name.
_NAME_BODY = _NAME_START | set("0123456789.-@")


class _Scanner:
    def __init__(self, text: str, where: str) -> None:
        self.text = text
        self.where = where
        self.pos = 0

    def fail(self, message: str) -> SchemaError:
        return SchemaError(f"{self.where}: {message} in {self.text!r} "
                           f"(column {self.pos + 1})")

    def skip_space(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in " \t\n":
            self.pos += 1

    def peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def take(self, char: str) -> None:
        self.skip_space()
        if self.peek() != char:
            raise self.fail(f"expected {char!r}")
        self.pos += 1

    def name(self) -> str:
        self.skip_space()
        start = self.pos
        if self.peek() not in _NAME_START:
            raise self.fail("expected a name")
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if ch in _NAME_BODY:
                self.pos += 1
                continue
            # A CLASS KEY joins its two axes with a slash --
            # `sans/grotesque`.  `/` is also the division operator, so
            # it joins a name only when the character after it could START a
            # name: `x / 2`, `x/2` and `row(a)/row(b)` still divide, and
            # nothing outside a two-slot class key changes.
            if (ch == "/" and self.pos + 1 < len(self.text)
                    and self.text[self.pos + 1] in _NAME_START):
                self.pos += 2
                continue
            break
        return self.text[start:self.pos]

    def number(self) -> float:
        self.skip_space()
        start = self.pos
        if self.peek() == "-":
            self.pos += 1
        seen_digit = False
        while self.pos < len(self.text) and self.text[self.pos].isdigit():
            self.pos += 1
            seen_digit = True
        if self.peek() == ".":
            self.pos += 1
            while self.pos < len(self.text) and self.text[self.pos].isdigit():
                self.pos += 1
                seen_digit = True
        if not seen_digit:
            raise self.fail("expected a number")
        return float(self.text[start:self.pos])

    def string(self) -> str:
        self.take('"')
        out: list[str] = []
        while True:
            if self.pos >= len(self.text):
                raise self.fail("unterminated string")
            char = self.text[self.pos]
            if char == "\\" and self.pos + 1 < len(self.text):
                out.append(self.text[self.pos + 1])
                self.pos += 2
                continue
            self.pos += 1
            if char == '"':
                break
            out.append(char)
        return "".join(out)

    def expr(self) -> Expr:
        self.skip_space()
        char = self.peek()
        if char == '"':
            return Text(self.string())
        if char == "{":
            return self.brace_map()
        if char == "-" or char.isdigit():
            return Number(self.number())
        name = self.name()
        self.skip_space()
        if self.peek() == "(":
            return self.call(name)
        return Name(name)

    def brace_map(self) -> MapExpr:
        self.take("{")
        items: dict[str, Expr] = {}
        self.skip_space()
        if self.peek() == "}":
            self.pos += 1
            return MapExpr(items)
        while True:
            key = self.name()
            self.take(":")
            if key in items:
                raise self.fail(f"duplicate key {key!r}")
            items[key] = self.expr()
            self.skip_space()
            if self.peek() == ",":
                self.pos += 1
                continue
            self.take("}")
            return MapExpr(items)

    def call(self, head: str) -> Call:
        self.take("(")
        positional: list[Expr] = []
        keywords: dict[str, Expr] = {}
        self.skip_space()
        if self.peek() == ")":
            self.pos += 1
            return Call(head, (), {})
        while True:
            keyword = self._keyword()
            if keyword is None:
                if keywords:
                    raise self.fail("a positional argument may not follow a "
                                    "keyword argument")
                positional.append(self.expr())
            else:
                if keyword in keywords:
                    raise self.fail(f"duplicate keyword {keyword!r}")
                keywords[keyword] = self.expr()
            self.skip_space()
            if self.peek() == ",":
                self.pos += 1
                continue
            self.take(")")
            return Call(head, tuple(positional), keywords)

    # -- the ``derive:`` arithmetic surface ---------------------------------
    # A separate descent, over the same scanner, reached only through
    # ``parse_arith``.  ``expr()`` above is untouched, so no corpus scalar
    # gains an operator.

    def arith(self) -> Expr:
        return self._sum()

    def _sum(self) -> Expr:
        node = self._product()
        while True:
            self.skip_space()
            char = self.peek()
            if char and char in "+-":
                self.pos += 1
                node = Binary(char, node, self._product())
                continue
            return node

    def _product(self) -> Expr:
        node = self._unary()
        while True:
            self.skip_space()
            char = self.peek()
            if char and char in "*/":
                self.pos += 1
                node = Binary(char, node, self._unary())
                continue
            return node

    def _unary(self) -> Expr:
        self.skip_space()
        if self.peek() == "-":
            self.pos += 1
            return Unary("-", self._unary())
        return self._postfix()

    def _postfix(self) -> Expr:
        node = self._atom()
        while True:
            self.skip_space()
            if self.peek() != ".":
                return node
            self.pos += 1
            name = self.name()
            self.take("(")
            argument = self.name()
            self.take(")")
            node = Attr(node, name, argument)

    def _atom(self) -> Expr:
        self.skip_space()
        char = self.peek()
        if char == "(":
            self.pos += 1
            node = self._sum()
            self.take(")")
            return node
        if char.isdigit():
            return Number(self.number())
        head = self.name()
        self.skip_space()
        if self.peek() != "(":
            raise self.fail(f"{head!r} is a bare name; a derive: leaf is a "
                            f"number or a call such as row(<key>)")
        return self._arith_call(head)

    def _arith_call(self, head: str) -> Call:
        """``head(<arith>, ...)`` -- a call whose ARGUMENTS are expressions.

        ``call()`` above reads each argument with :meth:`expr`, the construct
        surface, which admits no operator; inside the arithmetic descent an
        argument may itself be arithmetic, which is what a fold such as
        ``min(row(x), (genome(a) + genome(b)) / genome(c))`` needs.
        No corpus scalar reaches this method: it is
        only ever entered from :meth:`arith`, i.e. through ``parse_arith``.
        """
        self.take("(")
        positional: list[Expr] = []
        self.skip_space()
        if self.peek() == ")":
            self.pos += 1
            return Call(head, (), {})
        while True:
            positional.append(self._argument())
            self.skip_space()
            if self.peek() == ",":
                self.pos += 1
                continue
            self.take(")")
            return Call(head, tuple(positional), {})

    def _argument(self) -> Expr:
        """One argument: a BARE NAME where that is the whole of it, else arith.

        ``row(<key>)``'s argument is a measure name and nothing else, so a
        name followed by ``,`` or ``)`` stays a :class:`Name` and the existing
        leaf checks see exactly what they saw before.  Anything else is an
        arithmetic expression.
        """
        mark = self.pos
        self.skip_space()
        if self.peek() in _NAME_START:
            self.name()
            self.skip_space()
            if self.peek() in (",", ")"):
                end = self.pos
                self.pos = mark
                self.skip_space()
                node = Name(self.name())
                self.pos = end
                return node
        self.pos = mark
        return self._sum()

    def _keyword(self) -> str | None:
        """``name:`` at the cursor, consumed; else ``None`` and no movement."""
        mark = self.pos
        self.skip_space()
        if self.peek() not in _NAME_START:
            self.pos = mark
            return None
        name = self.name()
        self.skip_space()
        if self.peek() == ":":
            self.pos += 1
            return name
        self.pos = mark
        return None


def parse_expr(text: str, *, where: str) -> Expr:
    """Parse one construct scalar; the whole string must be consumed."""
    scanner = _Scanner(text, where)
    value = scanner.expr()
    scanner.skip_space()
    if scanner.pos != len(scanner.text):
        raise scanner.fail("trailing text after the construct")
    return value


def parse_arith(text: str, *, where: str) -> Expr:
    """Parse one ``derive:`` expression; the whole string must be consumed.

    The ledger's second entry point.  It shares the
    scanner with :func:`parse_expr` and adds only the four infix operators, a
    leading minus, parentheses and the ``.class(...)`` postfix -- everything
    a control's retired provenance prose used to say in words.
    """
    scanner = _Scanner(text, where)
    value = scanner.arith()
    scanner.skip_space()
    if scanner.pos != len(scanner.text):
        raise scanner.fail("trailing text after the expression")
    return value


def is_construct(text: str) -> bool:
    """Cheap test: does this scalar look like ``head(...)``?

    Used by the placement parser to separate a v2 construct from a v1 symbolic
    reference without attempting a full parse of every string in the corpus.
    """
    return text.endswith(")") and "(" in text


#: The named conversions an envelope's ``as:`` may apply to its row, each a
#: monotone function of one argument the resolver itself uses to turn the
#: row's quantity into the dial's: ``kappa(n)`` is the control-leg ratio of
#: the cubic matching a superellipse quadrant of exponent ``n``
#: (:func:`phene_type.resolver.curves.kappa`), which is what a curve's
#: ``tension`` is.
CONVERSIONS = ("kappa",)


def single_row_name(text: str, *, where: str) -> str | None:
    """The one population row an arithmetic expression reads, or ``None``.

    The shared half of two questions that are the same question: a ledger
    control's ``derive:`` (:func:`phene_type.model.placement._derived_measure`)
    and an envelope binding's ``as:``
    (:func:`phene_type.schema.envelopes.carrier_ranges`) both take arithmetic
    over exactly ONE ``row(<measure>)``, and both want to push that row's
    ``[min, max]`` through the expression to read the band in the dial's own
    domain.  Anything the push cannot survive answers ``None``: more than one
    row (the band would not be the dial's own), a ``.class(...)`` postfix
    (that reads one column, not the row) or anything else this walk does not
    map.
    """
    try:
        node = parse_arith(text, where=where)
    except Exception:                                         # noqa: BLE001
        return None
    found: list[str] = []

    def walk(item) -> bool:
        if isinstance(item, Number):
            return True
        if isinstance(item, Unary):
            return walk(item.operand)
        if isinstance(item, Binary):
            return walk(item.left) and walk(item.right)
        if isinstance(item, Call) and item.head == "row" \
                and len(item.positional) == 1 \
                and isinstance(item.positional[0], Name):
            found.append(item.positional[0].text)
            return True
        if isinstance(item, Call) and item.head in CONVERSIONS \
                and len(item.positional) == 1 and not item.keywords:
            return walk(item.positional[0])
        return False

    return found[0] if walk(node) and len(found) == 1 else None


def expect_call(value: Expr, *, where: str) -> Call:
    if not isinstance(value, Call):
        raise SchemaError(f"{where}: expected a construct call, got {value!r}")
    return value


def call_keys(call: Call, *, allowed: Sequence[str], required: Sequence[str] = (),
              positional: int = 0, where: str) -> None:
    """Arity and keyword strictness for one construct call."""
    if len(call.positional) != positional:
        raise SchemaError(f"{where}: {call.head}(...) takes {positional} positional "
                          f"argument(s), got {len(call.positional)}")
    unknown = sorted(set(call.keywords) - set(allowed))
    if unknown:
        raise SchemaError(f"{where}: {call.head}(...) has unknown argument(s) "
                          f"{unknown}; allowed are {sorted(allowed)}")
    missing = sorted(set(required) - set(call.keywords))
    if missing:
        raise SchemaError(f"{where}: {call.head}(...) is missing required "
                          f"argument(s) {missing}")
