"""The preview door: a draft genome installed so it can be tried, never shipped.

A draft that has not met the bar its own round set may be offered as a
PREVIEW (docs/API.md, "Previews"): listed by ``api.preview_genomes()``,
loaded only through ``api.load_genome(name, preview=True)`` or ``phene-type
build --preview``, and kept out of everything that says "shipped" -- the
shipped list, the owner's specimen sign-off set and the tier gates' record.
The list names the drafts offered (``schema/loader.py``'s
``PREVIEW_GENOMES``), and pyproject.toml installs exactly their files.

The list is empty since 2026-12-07: ``serif-slab``, the one preview, met the
0.75 serif bar (docs/TEST-PLAN.md; held in tests/test_serif_bar.py) and
shipped.  ``serif-transitional`` stays a draft in the source tree, outside
the door.  These tests hold the door shut while the list is empty, and hold
whatever it names later to the same rules.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from phene_type import api, cli
from phene_type.schema import loader

ROOT = Path(__file__).resolve().parents[1]


def test_no_draft_is_offered_as_a_preview():
    assert api.preview_genomes() == ()
    assert loader.PREVIEW_GENOMES == ()


def test_a_preview_is_not_shipped():
    assert not set(api.preview_genomes()) & set(api.shipped_genomes())
    assert "serif-transitional" not in api.preview_genomes()


def test_the_door_refuses_every_name_while_nothing_is_offered():
    for name in ("serif-transitional", "serif-slab", "neutral-grotesque"):
        with pytest.raises(FileNotFoundError, match="no preview genome"):
            api.load_genome(name, preview=True)


def test_the_slab_serif_loads_by_its_bare_name():
    genome = api.load_genome("serif-slab")
    assert (genome.name, genome.renderer, genome.serif) == ("serif-slab", "serif", True)
    assert genome == api.load_genome(ROOT / "genomes" / "shipped" / "serif-slab.yaml")


def test_the_wheel_installs_the_preview_files_and_nothing_else_from_draft():
    """A preview package is listed exactly when there is a preview, and
    carries exactly its files; no other package reaches genomes/draft."""
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    setuptools = meta["tool"]["setuptools"]
    previews = "phene_type_preview_genomes"
    if loader.PREVIEW_GENOMES:
        assert previews in setuptools["packages"]
        assert setuptools["package-dir"][previews] == "genomes/draft"
        assert setuptools["package-data"][previews] == [
            f"{name}.yaml" for name in loader.PREVIEW_GENOMES]
    else:
        assert previews not in setuptools["packages"]
        assert previews not in setuptools["package-dir"]
        assert previews not in setuptools["package-data"]
    assert [package for package, directory in setuptools["package-dir"].items()
            if directory == "genomes/draft" and package != previews] == []


def test_no_preview_is_in_the_sign_off_set_or_the_tier_record():
    """The tier record covers the shipped genomes exactly; the sign-off set
    names none that is not shipped (which shipped builds are signed is the
    release suite's test, tests/test_specimen_signoff.py)."""
    gates = json.loads((ROOT / "tests" / "fixtures" / "population-gates.json")
                       .read_text(encoding="utf-8"))
    signoff = json.loads((ROOT / "tests" / "fixtures" / "specimen-signoff.json")
                         .read_text(encoding="utf-8"))
    shipped = set(api.shipped_genomes())
    assert set(gates["tier1"]["genomes"]) == shipped
    assert {pair.split("/")[0] for pair in gates["tier2"]["pairs"]} == shipped
    assert {pair.split("/")[0] for pair in signoff["builds"]} <= shipped


def test_the_cli_preview_option_refuses_a_name_nothing_offers(capsys):
    with pytest.raises(SystemExit) as caught:
        cli.main(["build", "--preview", "serif-slab", "--no-specimens"])
    assert caught.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_the_door_still_works_for_a_draft_the_list_names(monkeypatch, tmp_path,
                                                         capsys):
    """The mechanism, with the transitional draft standing in for a preview:
    listed, loaded only by the door, built under its own renderer and
    labelled in the font's name and on the console."""
    from fontTools.ttLib import TTFont

    monkeypatch.setattr(loader, "PREVIEW_GENOMES", ("serif-transitional",))
    assert api.preview_genomes() == ("serif-transitional",)
    by_door = api.load_genome("serif-transitional", preview=True)
    assert by_door == api.load_genome(
        ROOT / "genomes" / "draft" / "serif-transitional.yaml")
    with pytest.raises(FileNotFoundError, match="preview=True"):
        api.load_genome("serif-transitional")
    out = tmp_path / "preview.otf"
    assert cli.main(["build", "--preview", "serif-transitional", "--out",
                     str(out), "--no-specimens", "--seed", "7"]) == 0
    printed = capsys.readouterr()
    assert "PREVIEW" in printed.err and "renderer serif" in printed.out
    name = TTFont(out)["name"]
    assert name.getDebugName(1) == "PheneType serif-transitional Preview"
