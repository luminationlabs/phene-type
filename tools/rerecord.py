#!/usr/bin/env python3
"""THE way to re-record: after a change that moves a shape, rewrite every record.

    python tools/rerecord.py                 # re-record against HEAD
    python tools/rerecord.py --before REF    # what moved since another commit
    python tools/rerecord.py --no-images     # skip the sheets and images

A change that moves an outline on purpose leaves a set of tracked files that
a tool writes and nothing else may: the generated genomes, the build digests,
the README's figures and numbers table, the population gates' record and the
table at the top of ``docs/STATUS.md``.  This is the one command that
rewrites all of them, in dependency order, and then shows what moved:

1. **the generated genomes** -- ``tools/generate_genomes.py --write``.  First,
   because every build below reads them.
2. **the build digests** -- every build ``tools/f7_report.py --drafts``
   digests, written into ``tests/fixtures/build-digests.json`` with the note
   stage (f) of ``tools/regenerate_all.py`` writes.  The same builds are taken
   on the BEFORE tree too (``--before``, default ``HEAD``: its tracked files
   exported into a temporary directory with ``git archive``, the current
   ``f7_report.py`` run there on that tree's own sources and genomes), in a
   second process at the same time.
3. **the README's figures** -- ``tools/readme_figures.py``.
4. **the README's numbers** -- ``tools/readme_numbers.py``.
5. **the population gates** -- ``tools/record_population_gates.py``: its
   ``--check`` first, and the record is written only when no recorded bar
   would be lowered (a lowered bar takes a dated decision, TEST-PLAN §"The
   two tier gates"; the drops are printed and the command exits 1).  Tier 2
   needs the reference fonts; without them it is skipped, saying so, and
   tier 1 is still recorded.
6. **the STATUS table** -- ``tools/status_table.py``.
7. **what moved** -- ``tools/f7_report.py --diff`` of the BEFORE builds against
   the new ones: which charstrings moved, per build.
8. **what to look at** -- the specimen sheets of every shipped build
   (``tools/specimen_signoff.py``'s, into ``build/signoff/``) and, for every
   build whose outlines moved, one image of only the moved glyphs, before
   beside after with the two outlines overlaid, into ``build/rerecord/``.
   Both folders are untracked.  Sheets are signed at release
   (``docs/RELEASING.md``); these are what a change is reviewed on.

It exits 0 when every record was written, 1 when a step failed or the
population gates refused a drop.  Run ``tools/regenerate_all.py`` afterwards:
every default stage reads IDENTICAL on a tree this command has re-recorded.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

#: Where the images go: under the gitignored ``build/``.
IMAGES = REPO / "build" / "rerecord"


def _env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    env.setdefault("SOURCE_DATE_EPOCH", "0")
    return env


def _step(title: str) -> None:
    print(f"\n--- {title}", flush=True)


def _run(argv: list[str], *, root: Path = REPO) -> subprocess.CompletedProcess:
    """Run a child in ``root`` with that tree's sources first; echo its tail."""
    done = subprocess.run(argv, cwd=root, env=_env(root), capture_output=True,
                          text=True)
    tail = (done.stdout + done.stderr).strip().splitlines()[-6:]
    for line in tail:
        print(f"    {line}")
    return done


def export_tree(ref: str, into: Path) -> Path:
    """The tracked files at ``ref``, unpacked into ``into``."""
    into.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "-C", str(REPO), "archive", ref],
                             capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(into)], input=archive.stdout,
                   check=True)
    return into


def start_signature(root: Path, out: Path, outlines: Path) -> subprocess.Popen:
    """``f7_report.py --drafts`` on ``root``'s own tree, in the background.

    The CURRENT ``f7_report.py`` is the one that runs, so the BEFORE tree is
    digested by exactly the recipe the AFTER tree is; it is copied into the
    exported tree, so it reads that tree's sources and genomes.
    """
    tool = root / "tools" / "f7_report.py"
    if root != REPO:
        shutil.copyfile(TOOLS / "f7_report.py", tool)
    return subprocess.Popen(
        [sys.executable, str(tool), "--drafts", "--out", str(out),
         "--outlines", str(outlines)],
        cwd=root, env=_env(root), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True)


def write_digests(after: dict) -> list[str]:
    """``build-digests.json`` from a signature; returns what moved."""
    import regenerate_all

    return regenerate_all.write_build_digests(after)


def population_gates() -> bool:
    """Check, then write only when no recorded bar would be lowered."""
    import record_population_gates as gates

    faces, _band = gates.load_faces()
    tier = ["--tier", "both"] if faces else ["--tier", "1"]
    if not faces:
        print("    tier 2 SKIPPED: no reference font on disk "
              "(python tools/fetch_fonts.py fetches the population); tier 1 "
              "is recorded, tier 2's rows are left as they are")
    tool = str(TOOLS / "record_population_gates.py")
    check = _run([sys.executable, tool, "--check", *tier])
    if check.returncode != 0:
        print("    NOT WRITTEN: a recorded bar would be lowered (the DROP "
              "lines above).  Lowering one takes a dated decision in "
              "docs/TEST-PLAN.md; the record does not move to meet the tree.")
        return False
    if "no change" in check.stdout:
        print("    the record is unchanged and is not rewritten")
        return True
    return _run([sys.executable, tool, *tier]).returncode == 0


def what_moved_image(build: str, names: list[str], before: dict, after: dict,
                     out: Path) -> Path:
    """Before | after | both outlines, one row per moved glyph."""
    import numpy as np
    from PIL import Image, ImageDraw

    from phene_type.evaluate.raster import rasterize_contours

    cell = 260
    pad = 20
    label_h = 18
    rows = []
    for name in names:
        old = [[tuple(map(tuple, c)) for c in contour]
               for contour in before.get(name, [])]
        new = [[tuple(map(tuple, c)) for c in contour]
               for contour in after.get(name, [])]
        points = [p for contours in (old, new) for contour in contours
                  for cubic in contour for p in cubic]
        if not points:
            continue
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
        scale = (cell - 2 * pad) / span
        tx = pad - min(xs) * scale + ((cell - 2 * pad) - (max(xs) - min(xs)) * scale) / 2
        ty = pad - min(ys) * scale + ((cell - 2 * pad) - (max(ys) - min(ys)) * scale) / 2

        def fill(contours):
            if not contours:
                return np.zeros((cell, cell))
            return np.clip(rasterize_contours(contours, width=cell,
                                              height=cell, sx=scale,
                                              sy=scale, tx=tx, ty=ty),
                           0.0, 1.0)

        a, b = fill(old), fill(new)
        grey = lambda cov: Image.fromarray(  # noqa: E731
            (255 - 200 * cov).astype("uint8"), "L").convert("RGB")
        both = np.full((cell, cell, 3), 255, dtype="uint8")
        both[..., 0] = (255 - 255 * b).astype("uint8")     # after: blue
        both[..., 1] = (255 - 255 * np.maximum(a, b)).astype("uint8")
        both[..., 2] = (255 - 255 * a).astype("uint8")     # before: red
        row = Image.new("RGB", (3 * cell, cell + label_h), "white")
        row.paste(grey(a), (0, label_h))
        row.paste(grey(b), (cell, label_h))
        row.paste(Image.fromarray(both, "RGB"), (2 * cell, label_h))
        draw = ImageDraw.Draw(row)
        draw.text((4, 2), f"{name}: before", fill=(0, 0, 0))
        draw.text((cell + 4, 2), "after", fill=(0, 0, 0))
        draw.text((2 * cell + 4, 2), "before red, after blue, both black",
                  fill=(0, 0, 0))
        rows.append(row)
    head = 24
    sheet = Image.new("RGB", (3 * cell, head + sum(r.height for r in rows)),
                      "white")
    ImageDraw.Draw(sheet).text(
        (4, 6), f"{build}: {len(names)} glyph(s) moved, seed 7, epoch 0",
        fill=(0, 0, 0))
    y = head
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--before", default="HEAD", metavar="REF",
                    help="the commit the moved glyphs are reported against "
                         "(default: HEAD, the tree before the uncommitted "
                         "change)")
    ap.add_argument("--no-images", action="store_true",
                    help="skip the specimen sheets and the what-moved images")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)

    started = time.time()
    failed: list[str] = []
    py = sys.executable
    tmp = Path(tempfile.mkdtemp(prefix="phene-type-rerecord-"))
    try:
        _step("1. the generated genomes (tools/generate_genomes.py --write)")
        if _run([py, str(TOOLS / "generate_genomes.py"), "--write"]).returncode:
            print("    the genomes did not generate; nothing after them can be "
                  "recorded")
            return 1

        _step(f"2. the build digests (before: {args.before}; after: this tree)")
        before_root = export_tree(args.before, tmp / "before")
        jobs = {
            "before": start_signature(before_root, tmp / "before.json",
                                      tmp / "before-outlines.json"),
            "after": start_signature(REPO, tmp / "after.json",
                                     tmp / "after-outlines.json"),
        }
        for side, job in jobs.items():
            out, _ = job.communicate()
            if job.returncode:
                print(f"    the {side} builds failed:\n" + out[-2000:])
                return 1
        before = json.loads((tmp / "before.json").read_text())
        after = json.loads((tmp / "after.json").read_text())
        moved_digests = write_digests(after)
        if moved_digests:
            print("    tests/fixtures/build-digests.json re-recorded: "
                  + "; ".join(moved_digests))
        else:
            print("    tests/fixtures/build-digests.json: no digest moved")

        _step("3. the README's figures (tools/readme_figures.py)")
        if _run([py, str(TOOLS / "readme_figures.py")]).returncode:
            failed.append("README figures")

        _step("4. the README's numbers (tools/readme_numbers.py)")
        if _run([py, str(TOOLS / "readme_numbers.py")]).returncode:
            failed.append("README numbers")

        _step("5. the population gates (tools/record_population_gates.py)")
        if not population_gates():
            failed.append("population gates")

        _step("6. the STATUS table (tools/status_table.py)")
        if _run([py, str(TOOLS / "status_table.py")]).returncode:
            failed.append("STATUS table")

        _step(f"7. what moved since {args.before} (tools/f7_report.py --diff)")
        import f7_report

        total = f7_report.diff(before, after)
        print(f"\n{total} charstring(s) moved in total")

        if not args.no_images:
            _step("8. the specimen sheets and the what-moved images")
            import specimen_signoff

            for pair, path, digest in specimen_signoff.write_sheets(
                    specimen_signoff.pairs()):
                print(f"    sheet  {pair:34s} {digest[:16]}  "
                      f"{path.relative_to(REPO)}")
            if IMAGES.exists():
                shutil.rmtree(IMAGES)
            old = json.loads((tmp / "before-outlines.json").read_text())
            new = json.loads((tmp / "after-outlines.json").read_text())
            for build in sorted(set(before) & set(after)):
                was = before[build]["glyphs"]
                now = after[build]["glyphs"]
                names = sorted(g for g in set(was) | set(now)
                               if was.get(g) != now.get(g))
                drawn = [g for g in names
                         if old[build].get(g) or new[build].get(g)]
                if not drawn:
                    continue
                path = what_moved_image(
                    build, drawn, old[build], new[build],
                    IMAGES / f"{build.replace('/', '--')}.png")
                print(f"    moved  {build:34s} {len(drawn)} glyph(s)  "
                      f"{path.relative_to(REPO)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nre-recorded in {time.time() - started:.0f}s"
          + (f"; NOT written: {', '.join(failed)}" if failed else
             "; every record written.  `python tools/regenerate_all.py` "
             "reads every default stage IDENTICAL on this tree"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
