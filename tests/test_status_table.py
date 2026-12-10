"""The table at the top of `docs/STATUS.md` is generated, and the tracked one is current.

`tools/status_table.py` takes each row's reading -- the corpus, the ledger,
the evidence, the genomes, the renderers, the manifest, the suite's size, the
sign-off and the runner -- and writes the table between two markers.  That
block is a generated file: a fresh run in a NEW process (the corpus is cached
in-process, so a re-read in this one would prove nothing) must find it
unchanged.  A release check: the suite's own size is one of the rows, so a
change that adds a test moves it, and `tools/rerecord.py` rewrites it.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "status_table.py"

pytestmark = pytest.mark.release


def _tool():
    spec = importlib.util.spec_from_file_location("status_table", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_tracked_table_is_what_the_tree_says():
    run = subprocess.run([sys.executable, str(TOOL), "--check"], cwd=ROOT,
                         capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout + run.stderr


def test_a_stale_table_fails_the_check(tmp_path, monkeypatch):
    tool = _tool()
    stale = tmp_path / "STATUS.md"
    text = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
    stale.write_text(text.replace("| corpus | ", "| corpus | 1"),
                     encoding="utf-8")
    monkeypatch.setattr(tool, "STATUS", stale)
    monkeypatch.setattr(tool, "readings", lambda real=tool.readings(): real)
    assert tool.main(["--check"]) == 1
    assert tool.main([]) == 0                       # and a plain run mends it
    assert stale.read_text(encoding="utf-8") == text
