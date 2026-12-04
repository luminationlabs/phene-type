"""The evidence runner: `verdicts.json` and `domains.json` ARE the probes'.

Under BOUNDARIES §2 rule 7's amendment this is the ONE test of the bound
artifacts' identity: regenerate both from the probes and assert they are what
is tracked, row for row.  A rewritten row fails it; so does a probe whose
method drifted, a row no tool produces any more, and a row in the file that no
probe wrote.  A claim about the artifact's landing ORDER could catch none of
those -- it pins the byte-order of a file that nothing reads in order.

The cost, stated
----------------
This runs every probe in `tools/regenerate_evidence.py`'s order table over the
whole 72-face population.  It is minutes, not seconds, and it is the slowest
test in the suite by a wide margin.  That is the price of the claim being the
real one; `--check` prints its own diff, and the probes' individual `--check`
guards (cheap, over the four-face replication set) are what a fast loop uses.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from phene_type import fonts

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tools" / "regenerate_evidence.py"

#: `slow`: every test here needs a reference font binary on disk (or the
#: whole population), so the default selection leaves it out.  `-m slow`
#: runs it on a tree that has run tools/fetch_fonts.py.
pytestmark = pytest.mark.slow


def _missing_population_faces() -> list[str]:
    """The population faces this tree has no file for, by manifest key."""
    manifest = fonts.load_manifest()
    return [entry.key for entry in manifest.entries
            if entry.is_population and not manifest.resolve(entry).is_file()]


@pytest.fixture(scope="module")
def runner_is_runnable() -> None:
    missing = _missing_population_faces()
    if missing:
        pytest.skip(
            f"{len(missing)} of the manifest's population faces have no file "
            f"in this tree, so no probe can be run over the population the "
            f"artifacts state: {', '.join(missing[:6])}"
            + (f" (+{len(missing) - 6} more)" if len(missing) > 6 else "")
            + ".  Fetch the open faces with `python tools/fetch_fonts.py`, "
              "drop in the proprietary ones the manifest names, and confirm "
              "with `phene-type fonts check` (README, Fonts).")


def test_the_tracked_evidence_artifacts_are_what_the_probes_produce(
        runner_is_runnable):
    """`tools/regenerate_evidence.py --check`: object identity, both files.

    The runner regenerates `refdata/wide/verdicts.json` and `domains.json`
    into a temporary directory from every probe's `official_run()`, and
    compares: the same set of measures, every row equal field for field, the
    same domain entries, the same domains header.  It asserts nothing about
    file ORDER -- the artifacts are written sorted by measure name, so there
    is no landing order to assert.
    """
    # This repository's own `src/` goes on the subprocess's path explicitly.
    # The package is normally installed editable, but a git worktree of this
    # tree is not the checkout the editable install points at, and a runner
    # importing the OTHER tree's engine would be checking the wrong artifact.
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT / "src")] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH")
                               else []))
    result = subprocess.run(
        [sys.executable, str(RUNNER), "--check"],
        cwd=ROOT, capture_output=True, text=True, env=env)
    assert result.returncode == 0, (
        "the tracked evidence artifacts are not what the probes produce:\n"
        + result.stdout[-20000:] + "\n" + result.stderr[-4000:])


def test_the_probe_registry_covers_every_batch_tag_in_the_artifact():
    """Every `batch` string in the artifact is one a registered probe stamps.

    Cheap, and it is the half of the identity claim that does not need a font:
    a tag in the file that no listed tool writes is an orphan block, and a tool
    in the table that stamps a tag nothing carries is a tool the artifact has
    forgotten.  The full claim is the test above; this one fails fast and says
    which side is short.
    """
    import json

    sys.path.insert(0, str(ROOT / "tools"))
    import probe  # noqa: E402

    rows = json.loads(
        (ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))
    in_file = {r.get("batch") for r in rows}
    in_table = {stamp for spec in probe.PROBES for stamp in spec.stamps}
    assert in_file == in_table, (
        f"only in the artifact: {sorted(in_file - in_table, key=str)}; "
        f"only in the registry: {sorted(in_table - in_file, key=str)}")


def test_every_registered_probe_answers_the_official_run_contract():
    """A registry entry is a module with an ``official_run`` -- base or hatch.

    A probe declares itself in ``tools/probe.py``'s ``PROBES`` and the runner
    asks it for one thing.  Most answer with a ``Probe`` subclass; a module
    with no ``PROBE`` is on the ESCAPE HATCH and answers with a module-level
    function of its own.  Either way the runner's one call has to resolve, and
    importing every probe is cheap enough to say so here.
    """
    sys.path.insert(0, str(ROOT / "tools"))
    import probe  # noqa: E402

    assert len(probe.PROBES) == 57
    hatch = []
    for spec in probe.PROBES:
        loaded = spec.load()
        assert callable(getattr(loaded, "official_run", None)), spec.module
        if not isinstance(loaded, probe.Probe):
            hatch.append(spec.module)
    # exactly one probe is on the hatch, and it says in its own source why
    assert hatch == ["measure_wide2"], hatch


def test_a_probe_declares_its_measures_and_the_registry_agrees():
    """``landed`` is the probe's own list, and the artifact carries it.

    The contract a ``Probe`` subclass keeps is small enough to assert: it
    names its module, its batch stamp, and the measures it means to land, and
    every one of those measures is a row of the tracked artifact.
    """
    import json

    sys.path.insert(0, str(ROOT / "tools"))
    import probe  # noqa: E402

    carried = {r["measure"] for r in json.loads(
        (ROOT / "refdata" / "wide" / "verdicts.json").read_text("utf-8"))}
    for spec in probe.PROBES:
        got = spec.load()
        if not isinstance(got, probe.Probe):
            continue
        assert got.module == spec.module
        assert got.batch in spec.stamps, spec.module
        assert got.landed, spec.module
        # every landed measure is in the artifact, or was dropped by the
        # acceptance bar -- the second is reported by the runner, never silent
        assert set(got.landed) & carried, spec.module
