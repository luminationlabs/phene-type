#!/usr/bin/env python3
"""Assemble the web playground in ``build/site/``, ready to serve as static files.

    python tools/build_site.py
    python -m http.server -d build/site      # then open http://localhost:8000
    python tools/build_site.py --out DIR     # assemble it somewhere else

The playground is ``site/``: a page, a Web Worker that runs the engine under
Pyodide, and two Python files (``site/py/``).  What it needs beside them is the
engine itself, as a wheel.  This tool builds that wheel from a temporary copy
of the tracked tree -- so nothing is written into the working tree, and the
wheel is the one a clean clone would build -- and writes:

``build/site/``
    the ``site/`` files, ``phene_type-<version>-py3-none-any.whl``, and
    ``engine.json`` naming the wheel and the version for the worker to read.

Pyodide, its packages and CanvasKit come from the jsDelivr CDN at the
versions pinned in ``site/worker.js``; nothing here downloads them.  The
worker runs CanvasKit's two files only if they hash to the digests in
``site/engine-digests.json``, copied here with the rest of ``site/``.  Building
the wheel needs the build backend named in ``pyproject.toml``, which
``python -m build`` fetches into an isolated environment.

``build/`` is gitignored.  The wheel carries no font binary (CI checks that),
and neither does anything else this writes.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SITE = REPO / "site"
OUT = REPO / "build" / "site"
FONT_SUFFIXES = (".ttf", ".ttc", ".otf", ".woff", ".woff2")


def project() -> dict:
    with open(REPO / "pyproject.toml", "rb") as handle:
        return tomllib.load(handle)["project"]


def check_repo_link(homepage: str) -> None:
    """The page links to the repository ``pyproject.toml`` names."""
    page = (SITE / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'id="repo" href="([^"]+)"', page)
    if links != [homepage]:
        sys.exit(f"site/index.html links to {links}, but pyproject.toml's "
                 f"Homepage is {homepage!r}")


def tracked_files() -> list[str]:
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, check=True,
                             capture_output=True).stdout.decode("utf-8")
    return [name for name in listing.split("\0") if name]


def build_wheel(scratch: Path) -> Path:
    """Build the wheel from a copy of the tracked tree; return its path."""
    source = scratch / "source"
    for name in tracked_files():
        origin = REPO / name
        if not origin.is_file():                 # deleted in the working tree
            continue
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
    dist = scratch / "dist"
    subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir",
                    str(dist), str(source)], check=True)
    wheels = sorted(dist.glob("*.whl"))
    if len(wheels) != 1:
        sys.exit(f"expected one wheel, got {[w.name for w in wheels]}")
    return wheels[0]


def assemble(wheel: Path, version: str, out: Path = OUT) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE, out, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", ".DS_Store", *("*" + s for s in FONT_SUFFIXES)))
    shutil.copy2(wheel, out / wheel.name)
    (out / "engine.json").write_text(
        json.dumps({"wheel": wheel.name, "version": version}, indent=2) + "\n",
        encoding="utf-8")


def build(out: Path = OUT) -> None:
    """Build the wheel and assemble the site in ``out``."""
    meta = project()
    version = meta["version"]
    check_repo_link(meta["urls"]["Homepage"])
    with tempfile.TemporaryDirectory(prefix="phene-type-site-") as tmp:
        wheel = build_wheel(Path(tmp))
        expected = f"phene_type-{version}-py3-none-any.whl"
        if wheel.name != expected:
            sys.exit(f"built {wheel.name}, expected {expected}")
        assemble(wheel, version, out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT,
                        help="directory to assemble the site in (default build/site)")
    out = parser.parse_args(argv).out.resolve()
    build(out)
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                   if p.is_file())
    shown = out.relative_to(REPO) if out.is_relative_to(REPO) else out
    print(f"\n{shown.as_posix()}/: {len(files)} files")
    for name in files:
        print(f"  {name}")
    print(f"\nServe it with:\n\n    python -m http.server -d {shown.as_posix()}\n\n"
          "and open http://localhost:8000/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
