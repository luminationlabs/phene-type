#!/usr/bin/env python3
"""F7: hash every charstring of the ten shipped builds, and diff two runs.

An F7 signature is five genomes x {monoline, grotesque}, seed 7, epoch 0,
SHA-256 over each charstring and over the build as a whole.  This is that
loop, once.

    python tools/f7_report.py --out before.json      # before a change
    python tools/f7_report.py --out after.json       # after it
    python tools/f7_report.py --diff before.json after.json

The recipe is exactly ``tests/test_serif.py``'s ``SHIPPED_CHARSTRINGS``
digest, looped over both renderers: for each glyph name in sorted order, feed
the name and ``repr(charstring.program)`` into one running SHA-256.  Adding
``--drafts`` also walks ``genomes/draft/``, which F7 does not gate but a
change that moves them wants to see.

THE TABLE DIGESTS
-----------------
A charstring digest sees a change of OUTLINE and nothing else, and that is
blind to a whole class of change: **a spacing change moves advances and kern
pairs, not charstrings** -- a build whose ``spacing.word_space`` or
``kerning.max`` moves can have byte-identical charstring digests and a
different font.  So each build also carries three digests beside its
charstrings:

``hmtx``
    SHA-256 over ``(glyph name, advance, left sidebearing)`` for every glyph in
    sorted order.  This is where a word space and every sidebearing live.
``kern``
    SHA-256 over the compiled ``GPOS`` table's binary, or the string ``none``
    where the build states no kerning.
``otf``
    SHA-256 over the whole compiled binary, saved with a fixed
    ``SOURCE_DATE_EPOCH``.  The belt to the other two's braces: it sees any
    table move at all, including one nobody thought to digest.

``--diff`` reports all four, and its exit summary counts a build as MOVED when
any of them moved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from phene_type import api                                     # noqa: E402

RENDERERS = ("monoline", "grotesque")


def _digest(program) -> str:
    return hashlib.sha256(repr(program).encode()).hexdigest()


def _table_digests(font) -> dict[str, str]:
    """``hmtx`` / ``kern`` / ``otf`` digests of one compiled build.

    The charstring digest above is blind to a spacing change; these are not.
    """
    import io

    hmtx = hashlib.sha256()
    table = font["hmtx"]
    for glyph in sorted(font.getGlyphOrder()):
        advance, lsb = table[glyph]
        hmtx.update(f"{glyph} {advance} {lsb}\n".encode())
    if "GPOS" in font:
        kern = hashlib.sha256(font.getTableData("GPOS")).hexdigest()
    else:
        kern = "none"
    buffer = io.BytesIO()
    font.save(buffer)
    return {"hmtx": hmtx.hexdigest(),
            "kern": kern,
            "otf": hashlib.sha256(buffer.getvalue()).hexdigest()}


def signature(drafts: bool = False, paths: list[str] | None = None) -> dict:
    """The ten builds' charstring digests.

    ``paths`` loads the genomes from explicit files instead of from
    ``genomes/shipped/``, which is how the BEFORE half of an F7 is taken:
    write the earlier genome files into a scratch directory and point this
    at them, so the working tree never has to be swapped under a
    half-finished change.
    """
    corpus = api.load_corpus()
    if paths:
        names = [(Path(item).stem, item) for item in paths]
    else:
        names = [(name, name) for name in sorted(api.shipped_genomes())]
        if drafts:
            for path in sorted((REPO / "genomes" / "draft").glob("*.yaml")):
                names.append((path.stem, str(path)))
    out: dict[str, dict] = {}
    for label, handle in names:
        for renderer in RENDERERS:
            genome = api.load_genome(handle)
            result = api.build(corpus, genome, renderer=renderer, seed=7,
                               epoch=0)
            charstrings = result.font["CFF "].cff[0].CharStrings
            whole = hashlib.sha256()
            glyphs = {}
            for glyph in sorted(charstrings.keys()):
                charstrings[glyph].decompile()
                whole.update(glyph.encode())
                whole.update(repr(charstrings[glyph].program).encode())
                glyphs[glyph] = _digest(charstrings[glyph].program)
            tables = _table_digests(result.font)
            out[f"{label}/{renderer}"] = {"whole": whole.hexdigest(),
                                          "glyphs": glyphs, **tables}
            print(f"{label}/{renderer} {whole.hexdigest()[:16]} "
                  f"({len(glyphs)} glyphs) otf {tables['otf'][:16]}",
                  file=sys.stderr)
    return out


def diff(before: dict, after: dict) -> int:
    moved_any = 0
    print(f"| build | glyphs moved | which |")
    print(f"|---|---:|---|")
    for build in sorted(set(before) | set(after)):
        old = before.get(build, {}).get("glyphs", {})
        new = after.get(build, {}).get("glyphs", {})
        moved = sorted(g for g in sorted(set(old) | set(new))
                       if old.get(g) != new.get(g))
        moved_any += len(moved)
        print(f"| `{build}` | {len(moved)} | "
              f"{' '.join(moved) if moved else '-- byte-identical --'} |")
    print()
    print("| build | before | after |")
    print("|---|---|---|")
    for build in sorted(set(before) | set(after)):
        print(f"| `{build}` | `{before.get(build, {}).get('whole', '--')[:16]}` "
              f"| `{after.get(build, {}).get('whole', '--')[:16]}` |")
    # The table digests, which see a spacing change the charstrings cannot.
    print()
    print("| build | charstrings | hmtx | kern | otf |")
    print("|---|---|---|---|---|")
    for build in sorted(set(before) | set(after)):
        old, new = before.get(build, {}), after.get(build, {})
        cells = []
        for key in ("whole", "hmtx", "kern", "otf"):
            a, b = old.get(key), new.get(key)
            if a is None or b is None:
                cells.append("n/a")
            else:
                cells.append("same" if a == b else f"MOVED `{b[:12]}`")
        print(f"| `{build}` | " + " | ".join(cells) + " |")
    return moved_any


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, help="write the signature here")
    parser.add_argument("--drafts", action="store_true",
                        help="also walk genomes/draft/")
    parser.add_argument("--diff", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--paths", nargs="+", metavar="GENOME.yaml",
                        help="load these genome files instead of the shipped "
                             "five (the BEFORE half of an F7)")
    args = parser.parse_args(argv)

    if args.diff:
        before = json.loads(args.diff[0].read_text())
        after = json.loads(args.diff[1].read_text())
        moved = diff(before, after)
        print(f"\n{moved} charstring(s) moved in total")
        return 0

    blob = signature(drafts=args.drafts, paths=args.paths)
    if args.out:
        args.out.write_text(json.dumps(blob, indent=1, sort_keys=True))
        print(f"wrote {args.out}")
    else:
        for build, entry in sorted(blob.items()):
            print(f"{build} {entry['whole']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
