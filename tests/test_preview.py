"""The preview door: a draft genome installed so it can be tried, never shipped.

``serif-slab`` is below the 0.75 bar its serif round set (docs/PLAN.md), and
the bar is not lowered to ship it.  It is offered as a PREVIEW instead
(docs/API.md, "Previews"): listed by ``api.preview_genomes()``, loaded only
through ``api.load_genome(name, preview=True)`` or ``phene-type build
--preview``, and kept out of everything that says "shipped" -- the shipped
list, the owner's specimen sign-off set and the tier gates' record.
``serif-transitional`` stays a draft in the source tree, outside the door.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from fontTools.ttLib import TTFont

from phene_type import api, cli
from phene_type.schema import loader

ROOT = Path(__file__).resolve().parents[1]


def test_the_preview_list_is_the_slab_serif_alone():
    assert api.preview_genomes() == ("serif-slab",)
    assert loader.PREVIEW_GENOMES == ("serif-slab",)


def test_a_preview_is_not_shipped():
    assert not set(api.preview_genomes()) & set(api.shipped_genomes())
    assert "serif-transitional" not in api.preview_genomes()


def test_a_preview_loads_only_when_asked_for_by_its_door():
    genome = api.load_genome("serif-slab", preview=True)
    assert (genome.name, genome.renderer, genome.serif) == ("serif-slab", "serif", True)
    with pytest.raises(FileNotFoundError, match="preview=True"):
        api.load_genome("serif-slab")
    with pytest.raises(FileNotFoundError, match="no preview genome"):
        api.load_genome("serif-transitional", preview=True)
    with pytest.raises(FileNotFoundError, match="no preview genome"):
        api.load_genome("neutral-grotesque", preview=True)


def test_the_preview_door_loads_the_draft_file_byte_for_byte():
    """The door is a location, not a copy: the regenerated draft is what loads."""
    by_door = api.load_genome("serif-slab", preview=True)
    by_path = api.load_genome(ROOT / "genomes" / "draft" / "serif-slab.yaml")
    assert by_door == by_path


def test_the_wheel_installs_the_preview_file_and_nothing_else_from_draft():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    setuptools = meta["tool"]["setuptools"]
    assert "phene_type_preview_genomes" in setuptools["packages"]
    assert setuptools["package-dir"]["phene_type_preview_genomes"] == "genomes/draft"
    files = setuptools["package-data"]["phene_type_preview_genomes"]
    assert files == [f"{name}.yaml" for name in loader.PREVIEW_GENOMES]


def test_no_preview_is_in_the_sign_off_set_or_the_tier_record():
    gates = json.loads((ROOT / "tests" / "fixtures" / "population-gates.json")
                       .read_text(encoding="utf-8"))
    signoff = json.loads((ROOT / "tests" / "fixtures" / "specimen-signoff.json")
                         .read_text(encoding="utf-8"))
    recorded = (set(gates["tier1"]["genomes"])
                | {pair.split("/")[0] for pair in gates["tier2"]["pairs"]}
                | {pair.split("/")[0] for pair in signoff["builds"]})
    assert recorded == set(api.shipped_genomes())


def test_the_cli_builds_a_preview_labelled_as_one(tmp_path, capsys):
    out = tmp_path / "preview.otf"
    assert cli.main(["build", "--preview", "serif-slab", "--out", str(out),
                     "--no-specimens", "--seed", "7"]) == 0
    printed = capsys.readouterr()
    assert "PREVIEW" in printed.err and "renderer serif" in printed.out
    name = TTFont(out)["name"]
    assert name.getDebugName(1) == "PheneType serif-slab Preview"
