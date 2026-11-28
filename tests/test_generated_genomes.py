"""Generated genomes (REPRODUCIBILITY §3.E): regeneration is the identity.

BOUNDARIES §2 rule 7's genome half -- *a shipped genome is generated from the
rows for its class, with any override named, reasoned and counted by lint*.
The load-bearing assertion here: the tracked genome file and the file the
generator writes from the population are the SAME file, byte for byte, so a
number that moves in ``refdata/wide/verdicts.json`` or in a source spec moves
the tracked artifact on the next run instead of leaving it stale.

Nothing here asserts a target.  What is asserted is that the artifact is
derived, that every override says which row it would have read and what
measurement holds it, and that lint's override column and the generator's own
count are one count read twice.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from phene_type import api
from phene_type.schema import loader
from phene_type.schema.lint import genome_override_count

#: A release check, not a per-change one: this file reads the docs, the
#: provenance record or the runner's own identity, none of which a change to
#: a letter or a renderer can move.  `-m release` runs it.
pytestmark = pytest.mark.release

REPO = Path(__file__).resolve().parents[1]
GENERATOR = REPO / "tools" / "generate_genomes.py"
SOURCES = REPO / "genomes" / "sources"


def _run(*args: str) -> subprocess.CompletedProcess:
    env = {"PYTHONPATH": str(REPO / "src")}
    import os
    merged = dict(os.environ)
    merged.update(env)
    return subprocess.run([sys.executable, str(GENERATOR), *args],
                          capture_output=True, text=True, cwd=REPO, env=merged)


def _specs() -> list[Path]:
    return sorted(SOURCES.glob("*.yaml"))


def test_every_shipped_genome_has_a_source_spec():
    """A shipped genome nobody generates is a genome nobody can reproduce."""
    generated = {yaml.safe_load(p.read_text())["name"] for p in _specs()}
    assert set(api.shipped_genomes()) <= generated


def test_regeneration_is_the_identity():
    """``generate --check``: the tracked genomes ARE what the population says."""
    result = _run("--check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_every_override_names_a_row_and_a_reason():
    """Decision 3's whole condition, checked on the spec rather than trusted."""
    for path in _specs():
        body = yaml.safe_load(path.read_text())
        for dial, entry in (body.get("overrides") or {}).items():
            if entry is None:                      # drops an inherited one
                continue
            assert "value" in entry, f"{path.name}/{dial}: no value"
            # `row:` and `reason:` may be inherited through `extends:`; the
            # merged spec is what must carry them, and that is what the
            # generator loads.
            if "extends" not in body:
                assert entry.get("row"), f"{path.name}/{dial}: no row"
                assert entry.get("reason"), f"{path.name}/{dial}: no reason"


def test_the_merged_spec_carries_a_row_and_a_reason_for_every_override():
    """After the ``extends:`` merge, no override is missing either field."""
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import generate_genomes as gen
    finally:
        sys.path.pop(0)
    for source in gen.sources():
        for dial, over in source.overrides.items():
            where = f"{source.name}/{dial}"
            assert over.row, f"{where}: no row"
            assert over.reason and len(over.reason) > 20, f"{where}: no reason"


def test_lint_and_the_generator_count_the_same_overrides():
    """One count, read twice -- lint's column and the generator's own list."""
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import generate_genomes as gen
    finally:
        sys.path.pop(0)
    for source in gen.sources():
        assert genome_override_count(source.name) == len(source.overrides), \
            source.name


def test_the_two_test_genomes_differ_only_in_alternate_selection():
    """REPRODUCIBILITY §3.E's own claim, made structural.

    `test-double-storey` and `test-single-storey` are `neutral-grotesque` with one
    tag asserted.  Their specs say so with `extends:`, and this asserts the
    consequence: the three generated files agree on every scalar dial and
    differ only in `name:` and `alternates:`.
    """
    files = {name: yaml.safe_load((loader.genome_root() / f"{name}.yaml").read_text())
             for name in ("neutral-grotesque", "test-double-storey",
                          "test-single-storey")}
    base = dict(files["neutral-grotesque"])
    for name in ("test-double-storey", "test-single-storey"):
        other = dict(files[name])
        assert other.pop("name") == name
        assert base_without_identity(base) == base_without_identity(other), name
    assert files["test-double-storey"]["alternates"] == ["double_storey"]
    assert files["test-single-storey"]["alternates"] == ["single_storey"]
    assert files["neutral-grotesque"]["alternates"] == []


def base_without_identity(body: dict) -> dict:
    out = dict(body)
    out.pop("name", None)
    out.pop("alternates", None)
    return out


def test_the_demo_genome_is_generated_from_its_axis_and_nothing_else():
    """The shared-knob worked example, asserted rather than described.

    `demo-contrast` is `neutral-grotesque` plus one line of source spec,
    `axes: {contrast: 0.8}`.  What that has to produce: an `axes:` block in
    the generated file, no VALUE for the dials the axis gears (a plain value
    beside an active axis is exactly what the loader refuses), one
    `off-axis()` pin for the dial the parent overrides, and every other dial
    the parent's.
    """
    demo = yaml.safe_load(
        (loader.genome_root() / "demo-contrast.yaml").read_text())
    parent = yaml.safe_load(
        (loader.genome_root() / "neutral-grotesque.yaml").read_text())
    assert demo["axes"] == {"contrast": 0.8}
    assert "axes" not in parent

    genome = api.load_genome("demo-contrast")
    registry = api.load_axes()
    for carrier, drive in registry["contrast"].drives.items():
        #: a genome WEIGHT (`weights.contrast`) is geared in `weights:`,
        #: every other gearing in `roles:`
        if drive.role == "weights":
            stated = demo["weights"]
            mother = parent["weights"]
            geared = genome.weights
        else:
            stated = demo.get("roles", {}).get(drive.role, {})
            mother = parent["roles"].get(drive.role, {})
            geared = genome.roles[drive.role]
        if drive.path in genome.axis_pinned:
            assert stated[drive.param] == f"off-axis({mother[drive.param]})", carrier
            continue
        assert drive.param not in stated, \
            f"{carrier}: geared and also stated outright"
        assert geared[drive.param] == drive.value_at(0.8)

    # everything the axis does not reach is the parent's, to the digit
    untouched = {f"roles.{c}" for c in registry["contrast"].drives}
    for role, entries in parent["roles"].items():
        for param, value in entries.items():
            if f"roles.{role}.{param}" in untouched:
                continue
            assert demo["roles"][role][param] == value, f"{role}.{param}"
    for name, value in parent["weights"].items():
        if f"weights.{name}" not in registry["contrast"].drives:
            assert demo["weights"][name] == value, f"weights.{name}"


@pytest.mark.parametrize("path", _specs(), ids=lambda p: p.stem)
def test_every_source_spec_declares_its_target(path):
    body = yaml.safe_load(path.read_text())
    assert (REPO / body["target"]).is_file(), body["target"]
