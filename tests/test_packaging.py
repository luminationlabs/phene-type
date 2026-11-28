"""Every file the loader reads from an INSTALLED wheel is one the wheel carries.

`schema/loader.py` resolves each data tier from the checkout first and from a
namespaced sibling package second (`_stratum_root`, `base_genome_path`).  The
second branch never runs in this tree, so a wheel missing a file it reads was
invisible here: `genomes/base.yaml` -- read by every corpus load -- was looked
for at `phene_type_genomes/base.yaml`, which no wheel ever contained, and a
clean install could not run `phene-type validate`.  This pins each installed
location against pyproject's package map, file by file, without building one.
"""

from __future__ import annotations

import fnmatch
import tomllib
from pathlib import Path

import pytest

from phene_type.schema import loader

ROOT = Path(__file__).resolve().parents[1]
SETUPTOOLS = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8")
                           )["tool"]["setuptools"]

#: (installed package, file the loader reads there) -- one row per fallback
#: branch in `schema/loader.py`.
INSTALLED_READS = (
    ("phene_type_genome_base", loader.BASE_GENOME_FILENAME),
    ("phene_type_genomes", "neutral-grotesque.yaml"),
    ("phene_type_preview_genomes", "serif-slab.yaml"),
    ("phene_type_corpus", "axes.yaml"),
    ("phene_type_corpus", "params.yaml"),
    ("phene_type_observations", "observed.yaml"),
    ("phene_type_refdata", "verdicts.json"),
    ("phene_type_refdata", "domains.json"),
    ("phene_type_fonts", "fonts.yaml"),
)


@pytest.mark.parametrize("package,filename", INSTALLED_READS)
def test_the_wheel_carries_what_the_installed_loader_reads(package, filename):
    assert package in SETUPTOOLS["packages"], package
    source = ROOT / SETUPTOOLS["package-dir"][package] / filename
    assert source.is_file(), f"{package} maps to no {filename} ({source})"
    patterns = SETUPTOOLS["package-data"][package]
    assert any(fnmatch.fnmatch(filename, pattern) for pattern in patterns), (
        f"{filename} is not in {package}'s package-data {patterns}")


def test_the_loader_looks_for_the_base_genome_where_the_wheel_puts_it():
    source = (ROOT / "src" / "phene_type" / "schema" / "loader.py").read_text(
        encoding="utf-8")
    assert '"phene_type_genome_base"' in source


def test_the_base_genome_is_not_installed_among_the_shipped_genomes():
    """Inside `phene_type_genomes` it would be listed by `shipped_genomes()`."""
    shipped = ROOT / SETUPTOOLS["package-dir"]["phene_type_genomes"]
    assert not (shipped / loader.BASE_GENOME_FILENAME).exists()
