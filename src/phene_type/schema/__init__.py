"""Strict loading and validation of corpus and genome files.

``loader`` turns YAML into the frozen types of :mod:`phene_type.model.description`
and rejects anything malformed — including unknown keys *and* duplicate keys
in both files.  ``validate`` implements the DESCRIPTION-SPEC §10 rule
set on the loaded types.
"""

from __future__ import annotations
