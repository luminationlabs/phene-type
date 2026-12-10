"""Every shipped style loads in the browser's engine within a ceiling.

What the page runs on selecting a style -- a ``describe``, then a draw of the
specimen field's text at the style's own settings with its own renderer --
is run through the page's own worker (``site/worker.js``) under Node, with
the Pyodide and CanvasKit it pins (``tests/site_page/worker_load.mjs``), on
the site ``tools/build_site.py`` assembles from this tree.  Each style's two
answers together must come within ``CEILING_SECONDS``.

A native run cannot stand in for this: on 2026-12-08 the slab's description
took about a second natively and minutes under Pyodide, and no other test
saw it.

Beside it, two checks of the pinned CanvasKit digests the worker enforces:
``site/engine-digests.json`` is what ``tools/fetch_site_engine.py --pin``
writes from the fetched engine, and the worker, given ``canvaskit.js`` or
``canvaskit.wasm`` with one byte added, stops before running it.

It needs Node on PATH and the engine fetched by
``python tools/fetch_site_engine.py`` (into ``build/site-engine/``, or the
directory ``PHENE_SITE_ENGINE`` names); without either it skips, saying
which.  CI's ``release-checks`` job supplies both and sets
``PHENE_REQUIRE_SITE_ENGINE=1``, under which a missing engine fails instead
of skipping.  Building the site's wheel fetches the build backend.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.release

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "site_page" / "worker_load.mjs"
NODE = shutil.which("node")
ENGINE = Path(os.environ.get("PHENE_SITE_ENGINE", REPO / "build" / "site-engine"))
REQUIRED = os.environ.get("PHENE_REQUIRE_SITE_ENGINE") == "1"

#: A style's describe and first draw together, in seconds.  Read on
#: 2026-12-09 (Node 24, Apple silicon), all six in one worker on a quiet
#: machine: serif-slab 3.6 - 4.0 s (describe 1.7 - 2.0, draw 1.9 - 2.0),
#: every other style 2.1 s or less.  Under a load average of 150 the slab
#: read 2.6 times its quiet reading before the renderer's readings stopped
#: repeating work the same day (16.2 s against 6.3 s).  The ceiling is five
#: times the quiet reading and about twice a loaded one, so a busy runner
#: passes and a regression to tens of seconds does not.
CEILING_SECONDS = 20.0


def _tool(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _unavailable() -> str | None:
    if NODE is None:
        return "node is not on PATH"
    gaps = _tool("fetch_site_engine").missing(ENGINE)
    if gaps:
        return (f"the browser engine is not in {ENGINE} ({', '.join(gaps)}); "
                f"run python tools/fetch_site_engine.py")
    return None


def test_every_shipped_style_loads_in_the_browsers_engine_within_the_ceiling(tmp_path):
    # One test, so a parallel run reads the engine once and on one worker.
    reason = _unavailable()
    if reason:
        if REQUIRED:
            pytest.fail(f"PHENE_REQUIRE_SITE_ENGINE is set, but {reason}")
        pytest.skip(reason)
    site = tmp_path / "site"
    _tool("build_site").build(site)
    run = subprocess.run([NODE, str(HARNESS), str(site), str(ENGINE / "node_modules")],
                         capture_output=True, text=True, timeout=1800)
    assert run.returncode == 0, run.stderr[-3000:] or run.stdout[-3000:]
    readings = json.loads(run.stdout.strip().splitlines()[-1])
    rows = readings["styles"]

    from phene_type import api
    assert [row["style"] for row in rows] == list(api.shipped_genomes())

    wanted = len(set(readings["specimen"]))
    wrong = {row["style"]: row["errors"] + row.get("refused", []) + row.get("missing", [])
             for row in rows
             if row["errors"] or row.get("refused") or row.get("missing")
             or row.get("glyphs") != wanted}
    assert not wrong, wrong

    table = "\n".join(
        f"  {row['style']:<20} describe {row['describe']:6.2f} s  "
        f"draw {row['draw']:6.2f} s" for row in rows)
    print(f"\nboot {readings['boot']:.2f} s\n{table}")
    slow = [row["style"] for row in rows
            if row["describe"] + row["draw"] > CEILING_SECONDS]
    assert not slow, f"over {CEILING_SECONDS:g} s: {slow}\n{table}"


def test_the_pinned_canvaskit_digests_are_the_fetched_engines():
    """``site/engine-digests.json`` is what ``fetch_site_engine.py --pin``
    writes from the engine the page pins, byte for byte."""
    reason = _unavailable()
    if reason:
        if REQUIRED:
            pytest.fail(f"PHENE_REQUIRE_SITE_ENGINE is set, but {reason}")
        pytest.skip(reason)
    tool = _tool("fetch_site_engine")
    assert tool.DIGESTS.read_text(encoding="utf-8") == tool.digests(ENGINE / "node_modules"), \
        "site/engine-digests.json is stale: run python tools/fetch_site_engine.py --pin"


@pytest.mark.parametrize("file", ["canvaskit.js", "canvaskit.wasm"])
def test_the_worker_refuses_a_canvaskit_file_that_is_not_the_pinned_one(tmp_path, file):
    """One byte added to a CanvasKit file the worker fetches, and the worker
    stops before running it, saying why."""
    reason = _unavailable()
    if reason:
        if REQUIRED:
            pytest.fail(f"PHENE_REQUIRE_SITE_ENGINE is set, but {reason}")
        pytest.skip(reason)
    # The refusal comes before the wheel is read, so the page's own files
    # are site enough.
    site = tmp_path / "site"
    shutil.copytree(REPO / "site", site)
    modules = tmp_path / "node_modules"
    (modules / "canvaskit-wasm" / "bin").mkdir(parents=True)
    (modules / "pyodide").symlink_to(ENGINE / "node_modules" / "pyodide")
    real = ENGINE / "node_modules" / "canvaskit-wasm"
    shutil.copy2(real / "package.json", modules / "canvaskit-wasm" / "package.json")
    for name in ("canvaskit.js", "canvaskit.wasm"):
        data = (real / "bin" / name).read_bytes()
        (modules / "canvaskit-wasm" / "bin" / name).write_bytes(
            data + b"\n" if name == file else data)
    run = subprocess.run([NODE, str(HARNESS), str(site), str(modules)],
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 1, run.stdout[-3000:] or run.stderr[-3000:]
    assert f"{file}: its SHA-384 is not the pinned one; refusing to run it" in run.stderr, \
        run.stderr[-3000:]
