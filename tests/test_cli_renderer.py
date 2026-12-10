"""Which renderer the command line draws a genome with.

Rule (2026-12-07): with no ``--renderer``, ``build --genome`` and ``eval``
draw a genome with the renderer its own file names (``genome.renderer``); an
explicit ``--renderer`` still wins.  The sans genomes name ``grotesque``, so
their builds are what they were; the slab serif names ``serif``.

The build itself is stubbed: the rule is about what the CLI hands to
``api.build``, and a whole font per case would prove nothing more.
"""

from __future__ import annotations

import pytest

from phene_type import api, cli
from phene_type.schema import loader


class Built(Exception):
    """Raised by the stub in place of a build, carrying the renderer."""


@pytest.fixture
def renderer_used(monkeypatch):
    def stub(corpus, genome, *, renderer, **kwargs):
        raise Built(renderer)
    monkeypatch.setattr(api, "build", stub)

    def run(argv):
        with pytest.raises(Built) as caught:
            cli.main(argv)
        return caught.value.args[0]
    return run


SLAB = str(loader.genome_file("serif-slab"))


@pytest.mark.parametrize("command", ["build", "eval"])
def test_no_renderer_given_draws_the_genome_with_its_own(renderer_used, command):
    assert renderer_used([command, "--genome", SLAB, "--no-specimens"]) == "serif"
    assert renderer_used([command, "--genome", "neutral-grotesque",
                          "--no-specimens"]) == "grotesque"


@pytest.mark.parametrize("command", ["build", "eval"])
def test_an_explicit_renderer_still_wins(renderer_used, command):
    assert renderer_used([command, "--genome", SLAB, "--renderer", "grotesque",
                          "--no-specimens"]) == "grotesque"
    assert renderer_used([command, "--genome", "humanist", "--renderer",
                          "monoline", "--no-specimens"]) == "monoline"


def test_every_shipped_sans_genome_names_grotesque():
    """So the default above leaves every sans build where it was."""
    for name in api.shipped_genomes():
        genome = api.load_genome(name)
        if not genome.serif:
            assert genome.renderer == "grotesque", name
