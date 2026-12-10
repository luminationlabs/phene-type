"""``refdata/fonts.yaml`` — the faces every derivation reads, and their state.

BOUNDARIES §2 rule 7: the
repository ships no font binary, so what it ships instead has to be good
enough that a cloner can put the right file in the right place and every
derivation runs.  That is one tracked manifest — family, version, licence,
source, SHA-256, path, role — plus a fetch tool for the open faces and a
``phene-type fonts check`` that says what is missing and what it would break.

Why the manifest, and not the directory listing
-----------------------------------------------
Taking "the population" to mean *the faces whose files happen to be on disk*
— filtering a probe artifact and dropping any row whose file is not found, or
opening whatever ``faces.json`` names and skipping the rest — is correct on a
complete tree and derives a **quietly different number** on an incomplete one:
a 68-face "population row" is not a falsifiable claim about the 72-face
population, and nothing in the artifact would say which it was.

So membership is declared here, once, and the readers are the ones that have
to complain:

* :func:`Manifest.population` is the bound 72 (the two proprietary faces are
  in it, as required drop-ins);
* :func:`Manifest.consensus` is the 75 faces with a ``refdata/wide`` file,
  which is exactly what :func:`phene_type.evaluate.envelope.load_population`
  rasterises into a consensus map;
* :func:`check` reports every entry as present / missing / mismatched and
  names the derivations each absence would affect.

Two digests, and why
--------------------
Every entry carries ``sha256`` (the file as this tree holds it) and
``content_sha256`` (the same file with the ``head`` table's write-time fields
zeroed — :func:`_neutralised` says which and why).  The second exists because
forty-four of these faces are variable fonts pinned to a static instance, and
``fontTools`` stamps ``head.modified`` with the clock at pinning time: their
whole-file digests record *when the corpus was fetched* and are reproducible
by nobody, the original tool included.  Everything the derivations read is
deterministic, so a re-fetched instance matches on ``content_sha256`` and not
on ``sha256``, and :func:`check` calls that ``rebuilt`` rather than failing
it.  A file that matches on neither is a different face and fails.

Nothing here opens a font.  It reads YAML and hashes bytes, so it is cheap
enough for a probe tool to call at startup and has no fontTools dependency.

An installed wheel has no ``refdata/`` (BOUNDARIES §3 installs only the two
bound aggregates), so :func:`load_manifest` raising ``FileNotFoundError`` is a
normal state and every caller that can degrade — the consensus loader — does.
"""

from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Sequence

import yaml

from phene_type.schema.loader import fonts_root

__all__ = [
    "Fetch",
    "FontEntry",
    "Manifest",
    "FaceStatus",
    "MANIFEST_FILENAME",
    "MEASURE_ONLY",
    "OPEN_LICENCES",
    "AFFECTS",
    "ROLES",
    "check",
    "content_sha256",
    "content_sha256_bytes",
    "load_manifest",
    "manifest_path",
    "population_faces",
    "sha256_of",
]

#: The manifest's filename, beside ``refdata/wide`` rather than inside it: it
#: describes the drop-ins under ``refdata/`` as well as the wide corpus under
#: ``refdata/wide/``, and a file cannot be the source of truth for a directory
#: it lives under.
MANIFEST_FILENAME = "fonts.yaml"

#: The manifest's role vocabulary.  A face may hold more than one: the two
#: proprietary faces are ``population`` *and* ``drop-in``, written down here
#: rather than argued about.  A ``weight-instance`` is another weight of a
#: population face whose download is a variable master: the same file,
#: pinned at another point of its weight axis (``instance_of`` names the
#: population face).  It is outside the population, and no population row,
#: consensus reading or class table reads it.
ROLES = ("population", "consensus-extra", "drop-in", "weight-instance")

#: The licences under which a face's own readings may be published: the
#: open font licences the manifest records.  A face under any other licence
#: -- ``proprietary``, or a value this tuple has not been taught -- is
#: MEASURE-ONLY: it is measured locally and enters the tracked tree only
#: through statistics over several faces, never as a value, a row, a column,
#: a key or a label of its own (``docs/BOUNDARIES.md`` §3).  The list is an
#: allow-list on purpose, so that a new licence is withheld until someone
#: decides otherwise.
OPEN_LICENCES = ("Apache-2.0", "Bitstream-Vera", "GUST-FL-1.0", "MIT",
                 "OFL-1.1")

#: What a tracked artifact writes where it would otherwise name a
#: measure-only face -- an extreme held only by such faces, a member of a
#: statistic that draws on two or more of them.  It says which kind of face
#: and never which face.
MEASURE_ONLY = "measure-only"

#: What each absence costs, in the manifest's own words.  ``fonts check``
#: prints these; they are keys of a stated table rather than a guess made at
#: report time, so a new derivation is a line here and not a heuristic.
AFFECTS: Mapping[str, str] = {
    "population-rows":
        "every probe row over the bound 72 (verdicts-wide2.json and friends), "
        "the ledger values derived from them, and the genomes' class tables",
    "consensus-map":
        "the tier-2 ink envelope (phene_type.evaluate.envelope)",
    "population-band":
        "refdata/wide/population-band.json and population-band-classes.json",
    "fit-set":
        "TEST-PLAN §a shape and §c spacing scores, refdata/metrics/*.json, "
        "and the shipped genomes' exam reference",
    "slab-weight":
        "refdata/wide/slab-weight.json (tools/measure_slab_weight.py): how a "
        "slab serif's depth and reach change across a weight axis, which the "
        "serif renderer's held reach and slab depth cite",
}

_WIDE_PREFIX = "refdata/wide/"


def sha256_of(path: Path | str, *, chunk: int = 1 << 20) -> str:
    """Hex digest of a file, read in chunks (a .ttc runs to megabytes)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


#: Offsets INSIDE the ``head`` table of the three fields that record when the
#: file was written rather than what it draws: ``checkSumAdjustment`` (which
#: depends on them), ``created`` and ``modified``.
_HEAD_VOLATILE = ((8, 12), (20, 36))


def _neutralised(data: bytes) -> bytes:
    """*data* with the ``head`` table's write-time fields zeroed.

    Forty-four of the manifest's faces are variable fonts pinned to a static
    instance, and ``fontTools`` stamps ``head.modified`` with **the moment of
    the pinning** (``TTFont(recalcTimestamp=True)``, its default, is what
    the fetch tool uses).  So the stored files' whole-file digests
    record when the corpus was fetched, and NOBODY — not a cloner, not the
    original tool run a minute later — can reproduce them.  Everything else
    about the output is deterministic: pinning the same download to the same
    location today gives a file of the same length that differs from the
    stored one in exactly these bytes, and in no others.

    Zeroing them gives a digest over what the file *draws* — outlines,
    metrics, name records, every table but three fields — which is the
    identity every derivation actually depends on.  It is byte surgery on the
    sfnt table directory rather than a parse, so it costs a read and not a
    fontTools round trip.

    A ``.ttc`` carries one ``head`` per face and is returned unchanged: the
    only collection here is a hand-placed drop-in with no rebuild path, so
    there is nothing for the normalisation to buy.
    """
    if len(data) < 12 or data[:4] == b"ttcf":
        return data
    count = struct.unpack(">H", data[4:6])[0]
    if len(data) < 12 + count * 16:
        return data
    for index in range(count):
        record = 12 + index * 16
        if data[record:record + 4] != b"head":
            continue
        offset, length = struct.unpack(">II", data[record + 8:record + 16])
        if length < 36 or offset + length > len(data):
            return data
        out = bytearray(data)
        out[record + 4:record + 8] = b"\0" * 4      # the directory's checksum
        for lo, hi in _HEAD_VOLATILE:
            out[offset + lo:offset + hi] = b"\0" * (hi - lo)
        return bytes(out)
    return data


def content_sha256_bytes(data: bytes) -> str:
    """Digest of an in-memory font's content, blind to its write time.

    The form ``tools/fetch_fonts.py`` needs: it has just built an instance and
    has not written it anywhere yet.
    """
    return hashlib.sha256(_neutralised(data)).hexdigest()


def content_sha256(path: Path | str) -> str:
    """Digest of a font's content, blind to when the file was written.

    See :func:`_neutralised`.  Equal to :func:`sha256_of` for every file that
    carries no ``head`` table to normalise.
    """
    return content_sha256_bytes(Path(path).read_bytes())


# ---------------------------------------------------------------------------
# the manifest's shape
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Fetch:
    """How :mod:`tools.fetch_fonts` obtains one open face.

    ``sha256`` is the digest of *what is downloaded* — for an archive, of the
    extracted member — which is not the stored digest whenever ``instance`` is
    set, because instancing a variable font rewrites the file.
    """

    url: str
    sha256: str
    archive: str | None = None
    member: str | None = None
    instance: Mapping[str, float] | None = None

    @property
    def is_archive(self) -> bool:
        return bool(self.archive)

    def member_pattern(self) -> re.Pattern[str]:
        if not self.member:
            raise ValueError(f"{self.url}: an archive fetch needs a member")
        return re.compile(self.member)


@dataclass(frozen=True)
class FontEntry:
    """One face: what it is, where it goes, and what depends on it."""

    key: str
    family: str
    subfamily: str
    weight: int
    version: str
    licence: str
    path: str
    sha256: str
    content_sha256: str
    size: int
    roles: tuple[str, ...]
    affects: tuple[str, ...]
    #: The SERIF AXIS: does this face have serifs.  One of the two axes a
    #: population class is crossed from.
    serif: bool
    #: The STYLE AXIS: the trade's style word -- ``grotesque`` / ``humanist``
    #: / ``geometric`` for a sans, ``old-style`` / ``transitional`` / ``slab``
    #: / ``didone`` for a serif.
    style: str
    #: The finer style tag the corpus's own labelling carries, descriptive
    #: only: no verdict, no envelope and no class table reads it.
    substyle: str
    source: str
    batch: int
    #: The face's NEUTRAL identifier (``face-NN``).  A tracked artifact names
    #: a face by this and never by :attr:`key`, which is the face's own name.
    id: str = ""
    flags: tuple[str, ...] = ()
    licence_url: str | None = None
    licence_note: str | None = None
    duplicate_of: str | None = None
    fetch: Fetch | None = None
    obtain: Mapping[str, str] | None = None
    #: For a ``weight-instance``: the ``id`` of the population face whose
    #: variable master this file is pinned from.
    instance_of: str | None = None

    @property
    def serif_axis(self) -> str:
        """``"serif"`` or ``"sans"`` -- the serif axis's word, for a key."""
        return "serif" if self.serif else "sans"

    @property
    def style_class(self) -> str:
        """This face's POPULATION CLASS, derived from the two axes.

        The bound artifact's four classes are ``sans/grotesque``,
        ``sans/humanist``, ``sans/geometric`` and ``serif`` -- a key carries
        one slot per axis the grain resolves, and the bound reading pools
        every serif style into one class (per-style serif norms are not
        measured yet).

        NOTHING STORES THIS.  It is derived here and in
        ``tools/analyze_wide.py::class_of`` and nowhere else: the crossing is
        done in one place, in code, and the key it produces spells both axes
        out.
        """
        return f"sans/{self.style}" if not self.serif else "serif"

    @property
    def measure_only(self) -> bool:
        """Whether this face's own readings stay out of every tracked file.

        True for every licence outside :data:`OPEN_LICENCES`.
        """
        return self.licence not in OPEN_LICENCES

    @property
    def is_population(self) -> bool:
        return "population" in self.roles

    @property
    def is_drop_in(self) -> bool:
        return "drop-in" in self.roles

    @property
    def is_weight_instance(self) -> bool:
        return "weight-instance" in self.roles

    @property
    def in_wide(self) -> bool:
        """Does this face live under ``refdata/wide`` — i.e. feed the map?"""
        return self.path.startswith(_WIDE_PREFIX)

    @property
    def filename(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    def why_it_matters(self) -> tuple[str, ...]:
        """One sentence per derivation this face feeds, in manifest order."""
        return tuple(AFFECTS[name] for name in self.affects if name in AFFECTS)


@dataclass(frozen=True)
class Manifest:
    """The parsed ``refdata/fonts.yaml``, and the sets derived from it."""

    path: Path
    root: Path
    entries: tuple[FontEntry, ...]
    version: int = 1
    _by_key: Mapping[str, FontEntry] = field(default_factory=dict, repr=False)

    def __iter__(self) -> Iterator[FontEntry]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, key: object) -> bool:
        return key in self._by_key

    def __getitem__(self, key: str) -> FontEntry:
        try:
            return self._by_key[key]
        except KeyError:
            raise KeyError(f"{self.path}: no such face: {key}") from None

    def get(self, key: str) -> FontEntry | None:
        return self._by_key.get(key)

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(entry.key for entry in self.entries)

    def population(self) -> tuple[FontEntry, ...]:
        """The bound 72 — the faces every probe row is computed over."""
        return tuple(e for e in self.entries if e.is_population)

    def consensus(self) -> tuple[FontEntry, ...]:
        """The 75 with a ``refdata/wide`` file: the consensus map's set."""
        return tuple(e for e in self.entries if e.in_wide)

    def drop_ins(self) -> tuple[FontEntry, ...]:
        return tuple(e for e in self.entries if e.is_drop_in)

    def weight_instances(self) -> tuple[FontEntry, ...]:
        """The other weights of population faces, outside the population."""
        return tuple(e for e in self.entries if e.is_weight_instance)

    def resolve(self, entry: FontEntry) -> Path:
        """Absolute path of *entry*'s file in this checkout."""
        return self.root / entry.path

    def select(self, only: Sequence[str] | None) -> tuple[FontEntry, ...]:
        """*only* as entries, in manifest order; an unknown key is an error.

        A subset is a stated rule (BOUNDARIES §2 rule 6), so a typo in one must
        read as a typo and never as "that face happened to be absent".
        """
        if only is None:
            return self.entries
        unknown = [key for key in only if key not in self._by_key]
        if unknown:
            raise KeyError(f"{self.path}: no such face(s): "
                           f"{', '.join(sorted(unknown))}")
        wanted = set(only)
        return tuple(e for e in self.entries if e.key in wanted)


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------

def manifest_path() -> Path:
    """Where ``fonts.yaml`` lives for this checkout or this install.

    ``refdata/`` in a checkout, the namespaced ``phene_type_fonts`` package in
    a wheel (:func:`phene_type.schema.loader.fonts_root`).  The manifest DOES
    install, even though nothing it points at does: it is provenance, and the
    ledger's ``ledger-names-a-face`` gate reads its alphabet from it, so a
    wheel without it would carry a weaker gate than the checkout.
    What a wheel still has none of is the
    population itself -- every path in the manifest resolves to nothing.
    """
    return fonts_root() / MANIFEST_FILENAME


_CACHE: dict[tuple[str, int, int], Manifest] = {}

#: A face's neutral identifier: ``face-`` and two or more digits.
_FACE_ID = re.compile(r"face-[0-9]{2,}")


def _entry(raw: Mapping[str, object], where: Path) -> FontEntry:
    def need(name: str):
        if name not in raw:
            raise ValueError(f"{where}: {raw.get('key', '?')}: no {name}:")
        return raw[name]

    fetch_raw = raw.get("fetch")
    fetch = None
    if fetch_raw:
        assert isinstance(fetch_raw, Mapping)
        instance = fetch_raw.get("instance")
        fetch = Fetch(
            url=str(fetch_raw["url"]),
            sha256=str(fetch_raw["sha256"]),
            archive=(str(fetch_raw["archive"]) if fetch_raw.get("archive")
                     else None),
            member=(str(fetch_raw["member"]) if fetch_raw.get("member")
                    else None),
            instance=({str(k): float(v) for k, v in instance.items()}
                      if instance else None),
        )
    roles = tuple(str(r) for r in need("roles"))
    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise ValueError(f"{where}: {raw['key']}: unknown role(s) "
                         f"{', '.join(bad)}; known: {', '.join(ROLES)}")
    affects = tuple(str(a) for a in raw.get("affects", ()))
    unknown = [a for a in affects if a not in AFFECTS]
    if unknown:
        raise ValueError(f"{where}: {raw['key']}: unknown affects entry/-ies "
                         f"{', '.join(unknown)}; known: "
                         f"{', '.join(sorted(AFFECTS))}")
    return FontEntry(
        key=str(need("key")),
        family=str(need("family")),
        subfamily=str(need("subfamily")),
        weight=int(need("weight")),
        version=str(need("version")),
        licence=str(need("licence")),
        path=str(need("path")),
        sha256=str(need("sha256")),
        content_sha256=str(need("content_sha256")),
        size=int(need("bytes")),
        roles=roles,
        affects=affects,
        serif=bool(need("serif")),
        style=str(need("style")),
        substyle=str(raw.get("substyle", "?")),
        source=str(raw.get("source", "?")),
        batch=int(raw.get("batch", 0)),
        id=str(need("id")),
        flags=tuple(str(f) for f in raw.get("flags", ())),
        licence_url=(str(raw["licence_url"]) if raw.get("licence_url")
                     else None),
        licence_note=(str(raw["licence_note"]) if raw.get("licence_note")
                      else None),
        duplicate_of=(str(raw["duplicate_of"]) if raw.get("duplicate_of")
                      else None),
        fetch=fetch,
        obtain=(dict(raw["obtain"]) if raw.get("obtain") else None),
        instance_of=(str(raw["instance_of"]) if raw.get("instance_of")
                     else None),
    )


def load_manifest(path: Path | str | None = None) -> Manifest:
    """Parse the manifest, caching on (path, mtime, size).

    Raises ``FileNotFoundError`` when there is none — see the module docstring
    on why that is a state and not a bug.
    """
    resolved = Path(path) if path is not None else manifest_path()
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    stat = resolved.stat()
    token = (str(resolved.resolve()), stat.st_mtime_ns, stat.st_size)
    cached = _CACHE.get(token)
    if cached is not None:
        return cached
    blob = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
    raw_fonts = blob.get("fonts") or []
    entries = tuple(_entry(row, resolved) for row in raw_fonts)
    seen: dict[str, FontEntry] = {}
    ids: set[str] = set()
    for entry in entries:
        if entry.key in seen:
            raise ValueError(f"{resolved}: duplicate key {entry.key}")
        if not _FACE_ID.fullmatch(entry.id) or entry.id in ids:
            raise ValueError(f"{resolved}: {entry.key}: id {entry.id!r} is "
                             f"not a unique `face-NN`")
        seen[entry.key] = entry
        ids.add(entry.id)
    manifest = Manifest(path=resolved, root=resolved.parent.parent,
                        entries=entries, version=int(blob.get("version", 1)),
                        _by_key=seen)
    _CACHE[token] = manifest
    return manifest


# ---------------------------------------------------------------------------
# the check
# ---------------------------------------------------------------------------

def population_faces(manifest: Manifest | None = None, *,
                     require: bool = True
                     ) -> tuple[tuple[str, str, Path, str | None], ...]:
    """``(key, class, path, collection family)`` for the bound population.

    The one shape every probe tool's ``bound_population()`` wants, so that
    "which faces is this row over" is answered in one place rather than
    re-derived, near-identically, by each caller.

    ``require`` is the whole point.  A probe run on an incomplete tree must
    not carry on and write a row that says ``n 72`` about sixty-eight faces:
    it raises, names every face it is short of, and points at ``phene-type
    fonts check``.  Pass ``require=False`` only where a partial answer is
    honest — a preview, a report, never a landed row.

    The fourth element is the family name needed to pick a face out of a
    **collection** and ``None`` otherwise: exactly one manifest face is a
    ``.ttc``, and handing a single-face file a family name would be an
    invitation to match on it.
    """
    manifest = manifest if manifest is not None else load_manifest()
    out: list[tuple[str, str, Path, str | None]] = []
    absent: list[FontEntry] = []
    for entry in manifest.population():
        path = manifest.resolve(entry)
        if not path.is_file():
            absent.append(entry)
            continue
        family = entry.family if path.suffix.lower() == ".ttc" else None
        out.append((entry.key, entry.style_class, path, family))
    if absent and require:
        names = ", ".join(e.key for e in absent)
        raise FileNotFoundError(
            f"{len(absent)} of the {len(manifest.population())} population "
            f"faces are not in this tree ({names}).  A row derived now would "
            f"be a row over {len(out)} faces claiming to be over "
            f"{len(manifest.population())}.  Run `phene-type fonts check` for "
            f"what each absence affects and how to get it.")
    return tuple(out)


#: Every state :func:`check` can return, and what it means.
STATES: Mapping[str, str] = {
    "present": "byte-identical to the file the numbers were derived from",
    "rebuilt": "identical in everything it draws; only the head table's "
               "write-time fields differ (see fonts._neutralised)",
    "missing": "no file at that path",
    "mismatch": "a DIFFERENT face at that path",
}


@dataclass(frozen=True)
class FaceStatus:
    """One manifest entry measured against the tree."""

    entry: FontEntry
    state: str                      # a key of :data:`STATES`
    found_sha256: str | None = None
    found_content_sha256: str | None = None
    found_size: int | None = None

    @property
    def ok(self) -> bool:
        """Will the derivations read the right glyphs out of this file?

        ``rebuilt`` counts as yes.  It is the state of every re-fetched
        variable-font instance, because the stored ones carry the fetch's own
        clock reading in ``head.modified`` and cannot be reproduced by anyone
        — see :func:`_neutralised`.  Nothing downstream reads that field: the
        probes read outlines and metrics, and those are identical byte for
        byte.  Treating it as a failure would mean no cloner could ever have a
        good tree, which would make the check a ritual rather than a gate.
        """
        return self.state in ("present", "rebuilt")

    @property
    def blocking(self) -> bool:
        """Does this state make a derivation's own claim untrue?

        Two cases, and they are different in kind.  A **missing population
        face** means a row computed now is a row over fewer faces than it says
        it is.  A **mismatch anywhere** is worse than an absence: the file at
        that path is not the face the numbers came from, so a derivation that
        reads it produces a wrong number rather than a smaller one, and it
        does so silently.  Both exit 1.
        """
        return self.state == "mismatch" or (
            self.state == "missing" and self.entry.is_population)


def check(manifest: Manifest | None = None, *,
          keys: Iterable[str] | None = None) -> tuple[FaceStatus, ...]:
    """Measure every manifest entry against the tree, in manifest order."""
    manifest = manifest if manifest is not None else load_manifest()
    entries = (manifest.select(list(keys)) if keys is not None
               else manifest.entries)
    out: list[FaceStatus] = []
    for entry in entries:
        path = manifest.resolve(entry)
        if not path.is_file():
            out.append(FaceStatus(entry, "missing"))
            continue
        size = path.stat().st_size
        # Size first: it is a stat(), and a rebuilt instance is always the
        # same length as the stored one, so a length that moved is a different
        # face and there is no point hashing two megabytes to learn it.
        if size != entry.size:
            out.append(FaceStatus(entry, "mismatch", sha256_of(path),
                                  content_sha256(path), size))
            continue
        digest = sha256_of(path)
        if digest == entry.sha256:
            out.append(FaceStatus(entry, "present", digest,
                                  entry.content_sha256, size))
            continue
        content = content_sha256(path)
        state = "rebuilt" if content == entry.content_sha256 else "mismatch"
        out.append(FaceStatus(entry, state, digest, content, size))
    return tuple(out)
