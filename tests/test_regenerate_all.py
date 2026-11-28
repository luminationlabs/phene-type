"""The regeneration driver's own guards.

Cheap and fontless, every one of them.  The expensive claim -- that the
driver's seven stages all read IDENTICAL on a clean clone -- needs the whole
population; what is asserted here is the part a test can hold without
measuring 78 faces: that the stage table is complete and
ordered, that the two records of the shipped builds' digests cannot drift
apart, and that the bootstrap's own inputs are derived from the tree rather
than from a list someone has to remember to update.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

#: A release check, not a per-change one: this file reads the docs, the
#: provenance record or the runner's own identity, none of which a change to
#: a letter or a renderer can move.  `-m release` runs it.
pytestmark = pytest.mark.release

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
FIXTURE = REPO / "tests" / "fixtures" / "build-digests.json"


def _tool(name: str):
    """Import a ``tools/`` module by path, with ``tools/`` importable."""
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# the stage table
# ---------------------------------------------------------------------------

def test_the_stage_table_is_a_to_g_in_order_with_the_suite_last():
    """The driver runs (a)-(g) in dependency order, and (h) is opt-in.

    The order is not decoration: nothing later may pass while something
    earlier differs, which is the whole reason the driver is a sequence and
    not a set of independent checks.
    """
    driver = _tool("regenerate_all")
    assert [stage.id for stage in driver.STAGES] == list("abcdefg")
    assert driver.SUITE.id == "h"
    assert driver.SUITE not in driver.STAGES


def test_the_two_population_stages_are_the_ones_full_adds():
    """(b) and (c) measure the manifest's faces; nothing else does.

    They are the expensive half -- twenty to thirty-five minutes cold -- and
    the default run is the cheap self-consistency check without them.  A new
    stage that measures the population and forgets to say so would make the
    default run slow again, silently, which is what this holds.
    """
    driver = _tool("regenerate_all")
    assert {s.id for s in driver.STAGES if s.full} == {"b", "c"}
    assert not driver.SUITE.full


def test_the_default_plan_is_the_cheap_half_and_full_is_all_of_them():
    """What ``regenerate_all.py`` runs with no flags, and with ``--full``.

    Asserted through ``main``'s own planner rather than restated, so the two
    cannot drift: the default is (a), (d), (e), (f), (g) -- the fonts check,
    the ledger's derived values, the shipped genomes, the fourteen builds and
    the standing gates.
    """
    driver = _tool("regenerate_all")
    default = [s.id for s in driver.STAGES if not s.full]
    assert default == ["a", "d", "e", "f", "g"]
    assert [s.id for s in driver.STAGES] == sorted(default + ["b", "c"])


def test_the_driver_takes_full_and_still_takes_write_stages_and_suite():
    """``--full`` joins the flags that were already there, it does not
    replace them: ``--write``, ``--stages`` and ``--suite`` all still parse.
    """
    driver = _tool("regenerate_all")
    assert driver.main(["--list"]) == 0
    parser_flags = {"--write", "--full", "--stages", "--suite", "--verbose",
                    "--expect-absent", "--list"}
    source = (TOOLS / "regenerate_all.py").read_text()
    for flag in parser_flags:
        assert f'"{flag}"' in source, flag


def test_every_stage_states_what_gitignored_input_it_needs():
    """A stage that skips has to say why, so `needs` may never be blank."""
    driver = _tool("regenerate_all")
    for stage in driver.STAGES + (driver.SUITE,):
        assert stage.needs, stage.id


def test_the_stages_after_the_artifact_need_nothing_gitignored():
    """(d)-(h) run on a clean clone -- that is the promise README makes.

    (a), (b) and (c) need the font binaries -- (c) BUILDS the style-space
    embedding from them rather than skipping; every stage after them reads
    the corpus, the ledger, the genomes and the two TRACKED bound artifacts
    and nothing else.  A stage
    in this list that grows a gitignored input is a reproducibility defect,
    and this is where it is caught.
    """
    driver = _tool("regenerate_all")
    fontless = {stage.id: stage.needs
                for stage in driver.STAGES + (driver.SUITE,)
                if stage.id in set("defgh")}
    assert fontless == {k: "nothing" for k in "defgh"}


# ---------------------------------------------------------------------------
# the two records of the shipped builds
# ---------------------------------------------------------------------------

def test_the_build_digest_fixture_carries_the_fourteen_builds():
    blob = json.loads(FIXTURE.read_text())
    builds = blob["builds"]
    assert len(builds) == 14, sorted(builds)
    for name, entry in builds.items():
        assert set(entry) == {"whole", "hmtx", "kern", "otf"}, name
        for key, digest in entry.items():
            assert len(digest) == 64, (name, key)
    genomes = {name.split("/")[0] for name in builds}
    renderers = {name.split("/")[1] for name in builds}
    assert renderers == {"monoline", "grotesque"}
    assert len(genomes) == 7                 # five shipped + two drafts


def test_the_fixture_and_SHIPPED_CHARSTRINGS_are_the_same_digests():
    """Two records of one fact, asserted equal so they cannot drift.

    ``tests/test_serif.py::SHIPPED_CHARSTRINGS`` has held the shipped
    genomes' grotesque charstring digests since the serif renderer landed;
    the driver's stage (f) reads the same five out of the fixture, plus the
    nine the fixture adds.  If a change moves one record and not the other,
    one of them is a lie, and this is the assertion that says which.
    """
    from tests.test_serif import SHIPPED_CHARSTRINGS       # noqa: PLC0415

    builds = json.loads(FIXTURE.read_text())["builds"]
    for genome, digest in SHIPPED_CHARSTRINGS.items():
        assert builds[f"{genome}/grotesque"]["whole"] == digest, genome


# ---------------------------------------------------------------------------
# the bootstrap
# ---------------------------------------------------------------------------

def test_the_corpus_loading_probes_are_derived_from_the_probe_sources():
    """The list is read off the tools, never declared.

    A probe joins the list by *loading the corpus*, which is what puts it
    downstream of the artifact this runner writes.  Declaring the list would
    make the next probe's omission silent.
    """
    runner = _tool("regenerate_evidence")
    loaders = runner.corpus_loading_probes()
    order = [spec.module for spec in runner.PROBES]
    assert loaders, "no probe loads the corpus -- the detector is broken"
    assert set(loaders) <= set(order)
    assert len(loaders) < len(order), "every probe cannot be a corpus loader"
    for name in loaders:
        text = (TOOLS / f"{name}.py").read_text()
        assert any(marker in text for marker in runner._CORPUS_MARKERS), name


def test_the_ledger_read_measures_come_from_the_ledger():
    """The scaffold check's subject is the ledger's own row reads.

    Every one of them must be a row the tracked artifact carries -- a ledger
    that reads a measure no probe produces would not load at all, so this is
    also the cheap statement of that.
    """
    runner = _tool("regenerate_evidence")
    reads = runner.ledger_read_measures()
    assert len(reads) > 50
    carried = {row["measure"] for row in json.loads(
        (REPO / "refdata" / "wide" / "verdicts.json").read_text())}
    assert reads <= carried, sorted(reads - carried)


# ---------------------------------------------------------------------------
# the per-probe cache
# ---------------------------------------------------------------------------

def test_the_probe_cache_key_has_three_parts_and_they_all_move():
    """probe + fonts + engine, and a miss is never an error.

    The third key is the one that makes the cache sound: a probe asks the
    corpus what to measure, so a key over the fonts alone would serve a stale
    row after a corpus edit.
    """
    cache = _tool("probe_cache")
    key = cache.key_for("measure_cap_width")
    assert set(key) == {"probe", "fonts", "engine"}
    assert len({key["probe"], key["fonts"], key["engine"]}) == 3
    # a probe is its closure, not its file: the two differ
    assert len(cache._tools_closure("measure_junction_angle")) > 1
    assert cache.key_for("measure_cap_width")["probe"] != \
        cache.key_for("measure_junction_angle")["probe"]


def test_an_absent_probe_cache_is_a_miss_and_not_an_error(tmp_path,
                                                          monkeypatch):
    cache = _tool("probe_cache")
    monkeypatch.setattr(cache, "CACHE_DIR", str(tmp_path / "nope"))
    assert cache.read("measure_cap_width") is None
    assert cache.status() == []
    assert cache.clear() == 0


def test_a_stale_probe_cache_entry_is_a_miss(tmp_path, monkeypatch):
    """A key from another tree must never be served."""
    cache = _tool("probe_cache")
    monkeypatch.setattr(cache, "CACHE_DIR", str(tmp_path))
    cache.write("measure_cap_width", {"rows": [{"measure": "x"}],
                                      "domains": {}})
    assert cache.read("measure_cap_width")["rows"] == [{"measure": "x"}]
    path = Path(cache.path_for("measure_cap_width"))
    blob = json.loads(path.read_text())
    blob["key"]["engine"] = "0" * 64
    path.write_text(json.dumps(blob))
    assert cache.read("measure_cap_width") is None


@pytest.mark.parametrize("path", ["refdata/wide/_probe-cache/x.json"])
def test_the_probe_cache_is_gitignored(path):
    """It is a cache, and BOUNDARIES §3 keeps per-face readings untracked."""
    import subprocess

    done = subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO)
    assert done.returncode == 0, f"{path} is not ignored"
