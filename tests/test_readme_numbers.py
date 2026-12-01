"""The README's numbers table is generated, and the tracked one is current.

`tools/readme_numbers.py` counts the corpus, the ledger, the binding table
and one shipped genome, and writes the table between two markers in
`README.md`.  That block is a generated file: a fresh run in a NEW process
(the corpus is cached in-process, so a re-read in this one would prove
nothing) must find it unchanged.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "readme_numbers.py"


def _tool():
    spec = importlib.util.spec_from_file_location("readme_numbers", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_tracked_table_is_what_the_tree_says():
    run = subprocess.run([sys.executable, str(TOOL), "--check"], cwd=ROOT,
                         capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_ledgers_three_groups_are_the_whole_ledger():
    r = _tool().readings()
    assert r["measured"] + r["computed"] + r["by_hand"] == r["rows"]
    assert r["magnitudes"] == 0
    assert 0 <= r["shared"] <= r["freedoms"]


def test_a_stale_table_fails_the_check(tmp_path, monkeypatch):
    tool = _tool()
    stale = tmp_path / "README.md"
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    stale.write_text(text.replace("| characters described | ",
                                  "| characters described | 1"),
                     encoding="utf-8")
    monkeypatch.setattr(tool, "README", stale)
    assert tool.main(["--check"]) == 1
    assert tool.main([]) == 0                       # and a plain run mends it
    assert stale.read_text(encoding="utf-8") == text
