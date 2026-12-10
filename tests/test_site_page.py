"""The playground page's own behaviour: ``site/app.js`` under Node.

``tests/site_page/harness.mjs`` loads the page's script with a small stand-in
DOM and Worker and plays one scenario of requests and answers in an order of
its choosing: a nudge answered after a Reset, a dial moved while a style is
being read, a worker that dies.  Each scenario is one test here.

Node is not a dependency of the project: without ``node`` on PATH these
tests skip, and nothing of the page's behaviour is checked.  The layout is
not checked here at all; that needs a browser.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parent / "site_page" / "harness.mjs"
NODE = shutil.which("node")


def _scenarios() -> list[str]:
    if NODE is None:
        return ["(node is not installed)"]
    listing = subprocess.run([NODE, str(HARNESS), "--list"], check=True,
                             capture_output=True, text=True, timeout=60)
    return listing.stdout.split()


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
@pytest.mark.parametrize("scenario", _scenarios())
def test_the_page(scenario):
    run = subprocess.run([NODE, str(HARNESS), scenario], capture_output=True,
                         text=True, timeout=60)
    assert run.returncode == 0 and run.stdout.strip() == "ok", run.stderr or run.stdout


def test_the_harness_has_scenarios():
    if NODE is None:
        pytest.skip("node is not on PATH")
    assert len(_scenarios()) >= 8
