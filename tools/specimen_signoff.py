#!/usr/bin/env python3
"""The eye check that can fail: a specimen sheet per shipped build, and the
owner's sign-off on the outlines it shows.

Why this exists
---------------
On 2026-09-27 a dial was solved against one population row and the solve
reached the row by drawing a cap U that read as a V and an n whose crown
turned in one spike.  Both tier gates ROSE while it did: they measure
agreement with a population-mean map, and a shape the eye rejects sat inside
the band.  Nobody looked, because the specimens under ``build/`` were two
weeks stale (d8e2bfa; TEST-PLAN, the eye check).  The gates stay what they are; this adds the
check they cannot make, and makes it one that FAILS.

What it holds
-------------
``tests/fixtures/specimen-signoff.json`` records, per shipped build, the
charstring digest of the outlines the owner last looked at on a sheet and
signed.  ``tests/test_specimen_signoff.py`` (a ``release`` test) fails for
every build whose tracked digest (``tests/fixtures/build-digests.json``,
which the runner verifies against the tree) differs from the signed one.  So
any change to any outline of a shipped build leaves the release red until a
person has looked at the new sheet and signed it.  Sheets are signed once
per release (docs/RELEASING.md): between releases ``tools/rerecord.py`` writes
them after each outline change for review, and the test reads red for every
build that moved, as expected.  The digest is the SAME
recipe ``tests/test_serif.py`` and stage (f) read from that fixture;
nothing new is hashed.

Which builds: exactly the pairs tier 2 records (``population-gates.json``'s
``tier2.pairs``) -- every shipped genome on every ink renderer the release
gates score.  The day a serif genome ships and tier 2 records it, this check
covers it with no edit here.

Usage
-----
    python tools/specimen_signoff.py            # write every sheet, report
    python tools/specimen_signoff.py --check    # fixtures only: exit 1 if unsigned
    python tools/specimen_signoff.py --sign neutral-grotesque/grotesque ... \\
        --by "the owner" [--note "..."]

``--sign`` refuses a build whose sheet was not written from the current
outlines on this machine (``build/signoff/<genome>--<renderer>.digest`` is
the stamp the sheet writer leaves), and refuses when the tree's digest is not
the tracked one (run ``tools/rerecord.py`` first).  A signature is a
statement a person makes; the tool records it and never makes it.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

SIGNOFF = REPO / "tests" / "fixtures" / "specimen-signoff.json"
DIGESTS = REPO / "tests" / "fixtures" / "build-digests.json"
GATES = REPO / "tests" / "fixtures" / "population-gates.json"
OUT = REPO / "build" / "signoff"

#: the text strip under the glyph grid: the arches, the rounds, the
#: diagonals and the figures, each beside the letters it is judged against
TEXT_LINES = (
    "Hamburgefonstiv",
    "nnnnoooouuuu mmhhrr",
    "HHOOUUVV  HOHUHVH",
    "minimum  aluminium",
    "0123456789  vwy kxz",
    "&@?!$%#*()[]{}<>/\\|",
)

SCHEMA_NOTE = (
    "The owner's sign-off on each shipped build's outlines, by charstring "
    "digest.  Written ONLY by tools/specimen_signoff.py --sign, after a person "
    "has looked at the sheet that tool writes; read by "
    "tests/test_specimen_signoff.py (release), which fails for every build "
    "whose tracked digest is not the signed one.  `whole` is the same digest "
    "build-digests.json records.  A signature is a "
    "statement a person makes; nothing here is a threshold.")


def pairs() -> list[str]:
    """``genome/renderer`` for every pair tier 2 records."""
    gates = json.loads(GATES.read_text(encoding="utf-8"))
    tier2 = gates["tier2"]
    return sorted(tier2["pairs"])           # already keyed `genome/renderer`


def tracked_digest(pair: str) -> str:
    return json.loads(DIGESTS.read_text(encoding="utf-8"))["builds"][pair]["whole"]


def load_signoff() -> dict:
    if SIGNOFF.exists():
        return json.loads(SIGNOFF.read_text(encoding="utf-8"))
    return {"$schema_note": SCHEMA_NOTE, "builds": {}}


def unsigned() -> list[tuple[str, str]]:
    """``(pair, why)`` for every pair whose outlines are not the signed ones."""
    signed = load_signoff().get("builds", {})
    out = []
    for pair in pairs():
        entry = signed.get(pair)
        want = tracked_digest(pair)
        if entry is None:
            out.append((pair, "never signed"))
        elif entry.get("whole") != want:
            out.append((pair, f"signed {entry.get('whole', '')[:12]} on "
                              f"{entry.get('date')}, the build is now {want[:12]}"))
    return out


# ---------------------------------------------------------------------------
# the sheet
# ---------------------------------------------------------------------------

def _digest(font) -> str:
    """The ``whole`` digest's recipe, exactly (``tools/f7_report.py``)."""
    charstrings = font["CFF "].cff[0].CharStrings
    digest = hashlib.sha256()
    for name in sorted(charstrings.keys()):
        charstrings[name].decompile()
        digest.update(name.encode())
        digest.update(repr(charstrings[name].program).encode())
    return digest.hexdigest()


def sheet(pair: str):
    """``(image, digest)``: the build's every glyph on a grid with its metric
    lines, and the text strip under it."""
    import numpy as np
    from PIL import Image, ImageDraw

    from phene_type import api
    from phene_type.evaluate.raster import rasterize_contours

    genome_name, renderer = pair.split("/")
    corpus = api.load_corpus()
    genome = api.load_genome(genome_name)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0)
    digest = _digest(result.font)

    names = sorted((n for n in result.resolved if result.outlines.get(n)),
                   key=lambda n: (result.resolved[n].codepoint or 0x110000, n))
    any_glyph = result.resolved[names[0]]
    frame = any_glyph.frame
    upm = float(frame.upm)
    scale = 150.0 / upm                       # 150 px to the em
    ascent, descent = 0.80 * upm, 0.25 * upm
    cell_h = int((ascent + descent) * scale) + 26
    advances = {glyph.name: glyph.advance for glyph in result.compiled}
    # the compiled contours start their ink at x = 0; the font places them
    # at the left sidebearing, and so does the sheet -- what is drawn is
    # what a text engine sets
    sidebearings = {glyph.name: glyph.left_sidebearing for glyph in result.compiled}
    cell_w = int(max(advances.get(n, upm * 0.6) for n in names) * scale) + 16
    per_row = 12
    rows = (len(names) + per_row - 1) // per_row
    grid_w, grid_h = per_row * cell_w, rows * cell_h

    def draw_glyph(canvas, draw, name, x0, y_base):
        contours = result.outlines[name]
        width = int(advances.get(name, upm * 0.6) * scale) + 4
        height = int((ascent + descent) * scale)
        cov = rasterize_contours(contours, width=width, height=height,
                                 sx=scale, sy=scale,
                                 tx=2 + sidebearings.get(name, 0.0) * scale,
                                 ty=descent * scale)
        mask = Image.fromarray((255 * np.clip(cov, 0.0, 1.0)).astype("uint8"), "L")
        canvas.paste(Image.new("L", mask.size, 0),
                     (x0, y_base - int(ascent * scale)), mask)
        return width

    text_scale_rows = len(TEXT_LINES)
    text_h = text_scale_rows * cell_h
    by_char = {chr(result.resolved[n].codepoint): n for n in names
               if result.resolved[n].codepoint is not None}

    def line_width(line):
        return sum(int(0.25 * upm * scale) if c == " "
                   else int(advances.get(by_char.get(c, ""), 0) * scale)
                   for c in line) + 16

    width = max(grid_w, max(line_width(line) for line in TEXT_LINES))
    canvas = Image.new("L", (width, grid_h + text_h + 60), 255)
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 6), f"{pair}   charstrings {digest[:16]}   "
                      f"{_dt.date.today().isoformat()}", fill=0)
    top = 30
    for index, name in enumerate(names):
        col, row = index % per_row, index // per_row
        x0, y0 = col * cell_w, top + row * cell_h
        base = y0 + int(ascent * scale) + 4
        for line, shade in ((0.0, 170), (frame.x_height, 215), (frame.cap_height, 215)):
            y = base - int(line * scale)
            draw.line([(x0 + 2, y), (x0 + cell_w - 2, y)], fill=shade)
        draw_glyph(canvas, draw, name, x0 + 8, base)
        draw.text((x0 + 4, y0 + cell_h - 14), name[:14], fill=120)
    y_text = top + grid_h + 20
    for line in TEXT_LINES:
        base = y_text + int(ascent * scale)
        x = 8
        previous = None
        for char in line:
            if char == " ":
                x += int(0.25 * upm * scale)
                previous = None
                continue
            name = by_char.get(char)
            if name is None:
                continue
            if previous is not None:           # the build's own kerning, as set
                x += int(round(result.kerning.kern(previous, name) * scale))
            x += draw_glyph(canvas, draw, name, x, base) - 4
            previous = name
        y_text += cell_h
    return canvas, digest


def write_sheets(selected: list[str]) -> list[tuple[str, Path, str]]:
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    for pair in selected:
        image, digest = sheet(pair)
        stem = pair.replace("/", "--")
        path = OUT / f"{stem}.png"
        image.save(path)
        (OUT / f"{stem}.digest").write_text(digest + "\n", encoding="utf-8")
        written.append((pair, path, digest))
    return written


# ---------------------------------------------------------------------------
# the command line
# ---------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="fixtures only: exit 1 if any shipped build is unsigned")
    ap.add_argument("--sign", nargs="+", metavar="GENOME/RENDERER",
                    help="record a person's sign-off on these builds' current sheets")
    ap.add_argument("--by", help="who signs (required with --sign)")
    ap.add_argument("--note", default="", help="what they looked at, in a sentence")
    ap.add_argument("--only", nargs="+", metavar="GENOME/RENDERER",
                    help="write these sheets only")
    args = ap.parse_args(argv)

    if args.check:
        missing = unsigned()
        for pair, why in missing:
            print(f"  UNSIGNED  {pair}: {why}")
        if missing:
            print(f"\n{len(missing)} shipped build(s) not signed off; write the "
                  f"sheets (python tools/specimen_signoff.py), look at them, and "
                  f"sign (--sign ... --by ...)", file=sys.stderr)
            return 1
        print(f"every shipped build's outlines are the signed ones ({len(pairs())})")
        return 0

    if args.sign:
        if not args.by:
            ap.error("--sign needs --by: a signature names who made it")
        record = load_signoff()
        record["$schema_note"] = SCHEMA_NOTE
        known = set(pairs())
        for pair in args.sign:
            if pair not in known:
                ap.error(f"{pair}: not a shipped build tier 2 records ({sorted(known)})")
            stem = pair.replace("/", "--")
            stamp = OUT / f"{stem}.digest"
            sheet_png = OUT / f"{stem}.png"
            if not stamp.exists() or not sheet_png.exists():
                ap.error(f"{pair}: no sheet written on this machine; run the tool "
                         f"without --sign and look at {sheet_png.relative_to(REPO)}")
            seen = stamp.read_text(encoding="utf-8").strip()
            want = tracked_digest(pair)
            if seen != want:
                ap.error(f"{pair}: the sheet shows {seen[:12]} and the tracked build "
                         f"is {want[:12]}; rewrite the sheet (or run "
                         f"tools/rerecord.py) and look again")
            record.setdefault("builds", {})[pair] = {
                "whole": want,
                "sheet": hashlib.sha256(sheet_png.read_bytes()).hexdigest(),
                "signed_by": args.by,
                "date": _dt.date.today().isoformat(),
                "note": args.note,
            }
            print(f"  signed  {pair}  {want[:16]}  by {args.by}")
        record["builds"] = dict(sorted(record["builds"].items()))
        SIGNOFF.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
        print(f"wrote {SIGNOFF.relative_to(REPO)}")
        return 0

    selected = args.only or pairs()
    for pair, path, digest in write_sheets(selected):
        state = "signed" if pair not in dict(unsigned()) else "UNSIGNED"
        print(f"  {state:8s} {pair:36s} {digest[:16]}  {path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
