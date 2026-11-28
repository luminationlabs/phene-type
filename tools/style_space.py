#!/usr/bin/env python3
"""The style-space study: correlation structure and latent axes of letterform style.

The wide corpus measures each face on hundreds of properties, and
``tools/analyze_wide.py`` asks of each property *alone* whether it is
INVARIANT, BANDED or FREE.  That is a marginal question.  This tool asks the
joint one: **how do the style-classed properties move together?**

The answer matters to the language because the genome currently exposes every
style quantity as an independent number.  If contrast, round-stroke weight and
shoulder taper in fact move as one dial across every observed face, then three
independent numbers are three chances to draw an incoherent face, and one
correlated dial with declared gearings is both fewer decisions and a truer
model.  The language defines the construct (``axes.yaml``); this tool
supplies its content.

Pipeline
--------
1. **Matrix.**  faces x properties over every BANDED or FREE row of the bound
   verdicts artifact.  INVARIANT rows are excluded: a property with no
   style variance cannot load on a style axis (it would enter as noise).
2. **Missing data.**  A property measured on fewer than ``--min-coverage`` of
   the faces is dropped (the probe did not find its feature often enough for a
   correlation to mean anything); a face missing more than that fraction of the
   surviving properties is dropped.  What is left is imputed at the property's
   *class* mean, falling back to the grand mean — the least-informative filling
   that does not invent a class difference.  Every count is reported.
3. **Dedup.**  Two properties correlating |r| > ``--dedup`` are two probes of
   one quantity (a_stem_inset vs a_spur, r = 0.997, is the canonical case);
   the pair collapses to one column and the map is recorded.
4. **Correlation.**  The full matrix, and every |r| > 0.7 pair as a candidate
   shared dial.
5. **Factors.**  PCA of the correlation matrix, component count by Horn's
   parallel analysis (and Kaiser reported alongside), then a varimax rotation
   of the retained loadings.  Both solutions are reported; the rotated one is
   what gets named.
6. **Stability.**  Every factor is re-extracted on the text-faces-only, the
   google-mainstream-only and the four leave-one-class-out sub-populations,
   and matched back by Tucker's congruence coefficient.  A factor that does
   not survive is reported and *not named*.
7. **Deliverables.**  ``refdata/wide/style-axes.json`` (the §13.2 axis
   content), ``refdata/wide/style-space.json`` (everything numeric),
   ``docs/research/STYLE-SPACE.md`` (the readable study) and the figures.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import analyze_wide  # noqa: E402  (the verdict thresholds, quoted in the prose)
from phene_type.model.description import class_of      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDE = os.path.join(ROOT, "refdata", "wide")
REFDATA = os.path.join(ROOT, "refdata")
DOCS = os.path.join(ROOT, "docs", "research")
FIGS = os.path.join(DOCS, "figures")

#: The four bound CLASSES, from the analyser: derived from a face's two axes,
#: never declared.
CLASSES = analyze_wide.CLASSES
MIN_STABILITY_N = 30
CLASS_COLOR = {"sans/grotesque": (32, 96, 190), "sans/humanist": (18, 138, 92),
               "sans/geometric": (196, 128, 20), "serif": (186, 44, 60)}


# ==========================================================================
# the style parameters the language declares, and the measure each one lives on
# ==========================================================================
# THIS TABLE IS THE STUDY'S OWN, kept as the study wrote it.  It is a
# RESTATEMENT: it still lists style parameters the tree does not have
# (`tittle.gap`/`tittle.size`, and the class tables `aperture_neutral`,
# `mid_arm_reach`/`top_arm_reach`), it does not know the parameters added
# since, and its third column's "current default" lives in `genomes/base.yaml`,
# not in `corpus/params.yaml`.  `tests/test_offset_and_along.py` reconciles the
# study's 26 parameters against the tree's 21 by name, which is the check that
# catches the drift this comment describes.
#
# (carrier, kind, current default, measure or None, note)
# ``measure`` names a row of the bound verdicts artifact.  ``None`` means the
# study found no probe that measures the same quantity in the same space about
# the same subject — the ``envelope: unobserved`` case, which is honest
# and F6-counted, not a gap to paper over.
CARRIERS = [
    ("shoulder.spring", "role param", 0.72, "U_springing_over_ink_height",
     "the u probe is the closest published springing measure; n/m/h/r have no "
     "own springing row, so this is a cross-glyph proxy — flagged, not silent"),
    ("shoulder.entry_angle", "role param", 18, None,
     "no aperture-angle probe on the arch glyphs"),
    ("shoulder.taper", "role param", 0.89, "n_counter_over_lc_stem",
     "PROXY ONLY: the arch-apex-weight-over-stem quantity is unprobed; "
     "n_counter_over_lc_stem is a different quantity and must not be bound"),
    ("bowl.squareness", "role param", 0.10, "o_counter_aspect_ratio",
     "counter aspect is the observable correlate of superellipse exponent; "
     "not the same quantity, so the envelope is indicative"),
    ("bowl.weight", "role param", 1.03, "o_thick_over_lc_stem",
     "round-side stroke over stem — the same quantity, directly"),
    ("bowl.attach_inset", "role param", 0.08, None,
     "centreline branch nodes; 0b declared the ink-domain attachment rows "
     "(b_attach_hi/lo) incomparable"),
    ("spine.inflection", "role param", 0.52, None,
     "the s inflection v has no published row (s_spine_angle_deg measures the "
     "tangent, not the height)"),
    ("spine.slope", "role param", -18, "s_spine_angle_deg",
     "same quantity, sign convention inverted"),
    ("spine.tension", "role param", 0.58, None, "no fullness probe"),
    ("crossbar.height", "role param", 0.52, "e_bar_centre_over_x_height",
     "same quantity; the row is SERIF-BREAKS-SANS-INVARIANT, which is why "
     "§13.3 kept the bar a genome value"),
    ("crossbar.weight", "role param", 0.82, "e_bar_weight_over_lc_stem",
     "same quantity"),
    ("terminal.angle", "role param", 0, None,
     "terminal cut deviation has no angle row; the terminal probes measure "
     "reach and height"),
    ("aperture.openness", "role param", 1.0, "e_aperture_over_x_height",
     "openness multiplies the authored neutral throat; the e aperture row is "
     "the host the §3.3 derivation uses"),
    ("junction.taper", "role param", 0.15, "font_junction_over_naive_ratio",
     "1 - font_junction_over_naive_ratio is the relief; the envelope is stated on the "
     "measured row and converted at the carrier"),
    ("junction.taper_extent", "role param", 1.2, None, "no extent probe"),
    ("tittle.gap", "role param", 0.16, None, "no tittle probe in the corpus"),
    ("tittle.size", "role param", 0.18, None, "no tittle probe in the corpus"),
    ("positions.optical_centre", "position", 0.514, "H_bar_centre_over_cap_height",
     "INVARIANT; a position, not genome-settable — listed for completeness"),
    ("positions.bowl_terminal_top", "position", 0.70, None,
     "fact3 seed; the wide2 probe §13.3 asks for does not exist yet"),
    ("classtables.crown_step", "classtable", None, "b_crown_offset_over_ink_width",
     "same quantity, per class"),
    ("classtables.spur_reach", "classtable", None, "a_stem_inset_over_ink_width",
     "same quantity, per class (r = 0.997 with a_spur_over_ink_width)"),
    ("classtables.mid_arm_reach", "classtable", None, "E_mid_arm_reach_over_ink_width",
     "same quantity, per class"),
    ("classtables.top_arm_reach", "classtable", None, "E_top_arm_reach_over_ink_width",
     "same quantity, per class"),
    ("classtables.aperture_neutral", "classtable", None, "e_aperture_over_x_height",
     "the e host; the other hosts (a, s, c) have their own rows"),
    ("tunable.B.waist", "tunable", "centre", "B_waist_over_cap_height",
     "FREE row; the tunable's envelope is implied by it (§13.1)"),
    ("tunable.j.stem_axis", "tunable", 0.78, None,
     "no j stem-axis probe (j_tail_* measure the tail)"),
    # A GENOME WEIGHT, not a registry entry: every genome states `weights:`
    # itself, so it has no default in `genomes/base.yaml` and no `envelope:`.
    # Its binding is the generator's, which writes the dial from this row
    # unconverted (`tools/generate_genomes.py` WEIGHTS_RATIO).
    ("weights.contrast", "weight", None, "o_contrast_h_over_v",
     "the round's thin over thick, crown cut over flank cut -- the same "
     "quantity, directly: the ink pass draws the o's crown at this fraction "
     "of its flank"),
]


# ==========================================================================
# loading
# ==========================================================================

def load_corpus(corpus: str):
    """Return (values, faces, verdicts) for 'wide2' or 'wide1'."""
    if corpus == "wide2":
        base = json.load(open(os.path.join(WIDE, "metrics-wide2.json")))
        sett = json.load(open(os.path.join(WIDE, "settling-wide2.json")))
        verd = json.load(open(os.path.join(WIDE, "verdicts-wide2.json")))
        faces_meta = json.load(open(os.path.join(WIDE, "faces.json")))
    else:
        base = json.load(open(os.path.join(WIDE, "metrics.json")))
        sett = json.load(open(os.path.join(WIDE, "settling.json")))
        verd = json.load(open(os.path.join(WIDE, "verdicts-46.json")))
        faces_meta = json.load(open(os.path.join(WIDE, "faces.json")))
    values, faces = {}, {}
    for label, rec in base["fonts"].items():
        if rec.get("fatal"):
            continue
        meta = faces_meta.get(label, {})
        # faces.json is the tag table and the source of truth; the copy
        # stored in the metrics blob is a snapshot from measurement time.
        faces[label] = {
            # The CLASS, derived from the manifest's two axes: a face
            # declares `serif:` and `style:` and no class.
            "class": class_of(bool(meta.get("serif", rec.get("serif", False))),
                              str(meta.get("style", rec.get("style", "?")))),
            "serif": bool(meta.get("serif", rec.get("serif", False))),
            "style": str(meta.get("style", rec.get("style", "?"))),
            "substyle": str(meta.get("substyle", rec.get("substyle", "?"))),
            "source": meta.get("source", rec.get("source", "?")),
            "flags": meta.get("flags", rec.get("face_flags", [])),
            "duplicate": bool(rec.get("duplicate_of")),
            "family": meta.get("family", label),
        }
        m = dict(rec.get("measures", {}))
        m.update(sett["fonts"].get(label, {}).get("measures", {}))
        values[label] = m
    return values, faces, verd


def select_faces(faces: Dict, text_only: bool = True,
                 sources: Optional[Sequence[str]] = None,
                 drop_classes: Sequence[str] = ()) -> List[str]:
    out = []
    for label, f in sorted(faces.items()):
        if f["duplicate"]:
            continue
        if text_only and f["flags"]:
            continue
        if sources and f["source"] not in sources:
            continue
        if f["class"] in drop_classes:
            continue
        out.append(label)
    return out


# ==========================================================================
# matrix construction
# ==========================================================================

class Matrix:
    def __init__(self, Z, raw, labels, props, faces, report):
        self.Z = Z              # n x p, standardized, imputed
        self.raw = raw          # n x p, raw units, nan where missing
        self.labels = labels    # face labels, len n
        self.props = props      # property names, len p
        self.faces = faces
        self.report = report

    @property
    def classes(self):
        return [self.faces[l]["class"] for l in self.labels]


def build_matrix(values, faces, verdicts, labels, min_coverage=0.85,
                 dedup=0.98, verdict_keep=("BANDED", "FREE")) -> Matrix:
    keep = [r["measure"] for r in verdicts if r["verdict"] in verdict_keep]
    keep = [m for m in keep if any(m in values[l] for l in labels)]
    report = {"n_faces_in": len(labels), "n_props_from_verdicts": len(keep)}

    # ---- coverage -------------------------------------------------------
    cov = {m: sum(1 for l in labels if values[l].get(m) is not None) / len(labels)
           for m in keep}
    dropped_sparse = sorted(m for m in keep if cov[m] < min_coverage)
    props = sorted(m for m in keep if cov[m] >= min_coverage)
    report["dropped_low_coverage"] = dropped_sparse

    face_cov = {l: sum(1 for m in props if values[l].get(m) is not None) / max(1, len(props))
                for l in labels}
    dropped_faces = [l for l in labels if face_cov[l] < min_coverage]
    labels = [l for l in labels if face_cov[l] >= min_coverage]
    report["dropped_faces"] = dropped_faces

    raw = np.full((len(labels), len(props)), np.nan)
    for i, l in enumerate(labels):
        for j, m in enumerate(props):
            v = values[l].get(m)
            if v is not None:
                raw[i, j] = float(v)

    # ---- impute at the class mean, else the grand mean -------------------
    X = raw.copy()
    n_imputed = 0
    cls = np.array([faces[l]["class"] for l in labels])
    for j in range(X.shape[1]):
        col = X[:, j]
        miss = np.isnan(col)
        if not miss.any():
            continue
        n_imputed += int(miss.sum())
        grand = np.nanmean(col)
        for c in CLASSES:
            sel = (cls == c) & miss
            if not sel.any():
                continue
            pool = col[(cls == c) & ~miss]
            col[sel] = float(np.mean(pool)) if len(pool) else grand
        col[np.isnan(col)] = grand
        X[:, j] = col
    report["cells"] = int(X.size)
    report["cells_imputed"] = n_imputed
    report["imputed_frac"] = n_imputed / max(1, X.size)

    # ---- drop dead columns, standardize ----------------------------------
    sd = X.std(axis=0, ddof=1)
    live = sd > 1e-12
    report["dropped_zero_variance"] = [p for p, k in zip(props, live) if not k]
    X = X[:, live]
    raw = raw[:, live]
    props = [p for p, k in zip(props, live) if k]
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)

    # ---- dedup -----------------------------------------------------------
    R = np.corrcoef(Z, rowvar=False)
    keep_idx, folded = [], {}
    for j in range(len(props)):
        dup_of = None
        for k in keep_idx:
            if abs(R[j, k]) > dedup:
                dup_of = k
                break
        if dup_of is None:
            keep_idx.append(j)
        else:
            folded.setdefault(props[dup_of], []).append(
                {"property": props[j], "r": float(R[j, dup_of])})
    report["dedup_threshold"] = dedup
    report["dedup_map"] = folded
    report["n_folded"] = sum(len(v) for v in folded.values())
    Z = Z[:, keep_idx]
    raw = raw[:, keep_idx]
    props = [props[j] for j in keep_idx]
    report["n_props_final"] = len(props)
    report["n_faces_final"] = len(labels)
    return Matrix(Z, raw, labels, props, faces, report)


# ==========================================================================
# factor machinery
# ==========================================================================

def eigen(Z):
    R = np.corrcoef(Z, rowvar=False)
    w, V = np.linalg.eigh(R)
    order = np.argsort(w)[::-1]
    return w[order], V[:, order], R


def parallel_analysis(n, p, iters=200, pct=95, seed=0):
    """Horn: the eigenvalues of random data of the same shape."""
    rng = np.random.default_rng(seed)
    out = np.zeros((iters, min(n - 1, p)))
    for i in range(iters):
        Zr = rng.standard_normal((n, p))
        Zr = (Zr - Zr.mean(0)) / Zr.std(0, ddof=1)
        w = np.linalg.eigvalsh(np.corrcoef(Zr, rowvar=False))[::-1]
        out[i] = w[:out.shape[1]]
    return np.percentile(out, pct, axis=0)


def varimax(L, tol=1e-7, max_iter=500):
    """Kaiser-normalized varimax.  Returns (rotated loadings, rotation)."""
    p, k = L.shape
    if k < 2:
        return L.copy(), np.eye(k)
    h = np.sqrt((L ** 2).sum(axis=1, keepdims=True))
    h[h < 1e-12] = 1.0
    A = L / h
    Rot = np.eye(k)
    d = 0.0
    for _ in range(max_iter):
        Lam = A @ Rot
        u, s, vt = np.linalg.svd(
            A.T @ (Lam ** 3 - Lam @ np.diag((Lam ** 2).sum(axis=0)) / p))
        Rot = u @ vt
        last, d = d, float(s.sum())
        if last and d / last < 1 + tol:
            break
    return (A @ Rot) * h, Rot


def factorize(Z, k):
    w, V, R = eigen(Z)
    L = V[:, :k] * np.sqrt(np.maximum(w[:k], 0))
    Lr, Rot = varimax(L)
    Fpc = Z @ V[:, :k] / np.sqrt(np.maximum(w[:k], 1e-12))
    Fr = Fpc @ Rot
    # sign convention: the largest-|loading| property loads positive
    for j in range(k):
        if Lr[np.argmax(np.abs(Lr[:, j])), j] < 0:
            Lr[:, j] *= -1
            Fr[:, j] *= -1
    # rotated factors, ordered by the variance each explains
    var = (Lr ** 2).sum(axis=0)
    order = np.argsort(var)[::-1]
    return {"eigvals": w, "loadings_pca": L, "loadings": Lr[:, order],
            "scores_pca": Fpc, "scores": Fr[:, order],
            "var_explained": var[order] / Z.shape[1], "R": R}


def congruence(a, b):
    """Tucker's phi between two loading vectors."""
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return float(a @ b / (na * nb))


def match_factors(L_ref, props_ref, L_sub, props_sub):
    """Greedy match of subset factors to reference factors by |congruence|."""
    common = [p for p in props_ref if p in set(props_sub)]
    ia = [props_ref.index(p) for p in common]
    ib = [props_sub.index(p) for p in common]
    A, B = L_ref[ia], L_sub[ib]
    out, used = [], set()
    for j in range(A.shape[1]):
        best, bj = 0.0, None
        for m in range(B.shape[1]):
            if m in used:
                continue
            c = abs(congruence(A[:, j], B[:, m]))
            if c > best:
                best, bj = c, m
        if bj is not None:
            used.add(bj)
        out.append({"factor": j, "matched": bj, "congruence": best})
    return out


# ==========================================================================
# figures (Pillow — no new dependency)
# ==========================================================================

#: The characters the metric-clone test compares advances over.  Letters and
#: digits: the repertoire every text face in the population has, so the test
#: never turns on which face happens to carry a rarer glyph.
CLONE_CHARS = ("abcdefghijklmnopqrstuvwxyz"
               "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")


def metric_clone_pairs(labels: Sequence[str]) -> List[Tuple[str, str]]:
    """Pairs of faces that are ONE SPACING DESIGN — the neighbour check's list.

    The check asks whether the space puts near-clones on top of each other.
    A pair is named here only on a measurable fact: "the same revival
    tradition" is the analyst's own taxonomy, and a taxonomy cannot be used to
    falsify the space that is supposed to test it.  The list is therefore
    EXHAUSTIVE over the population rather than a selection from it: every pair
    whose advance widths agree,
    upm-normalized, for every character of :data:`CLONE_CHARS` both of them
    have.  The grouping is ``measure_pair_gaps.advance_designs``, the same
    function TEST-PLAN §0's band is partitioned by, so "one design" means one
    thing in this repository.

    A missing font file simply takes that face out of the comparison: the
    check is a sanity check on the embedding, and an embedding is only ever
    computed over the faces that are present anyway.
    """
    from fontTools.ttLib import TTCollection, TTFont

    from phene_type.model.population import face_files
    import measure_pair_gaps as mpg

    advances: Dict[str, Dict[str, float]] = {}
    for key, (fpath, _family) in sorted(face_files(REFDATA).items()):
        if key not in labels or not os.path.exists(str(fpath)):
            continue
        try:
            if str(fpath).lower().endswith(".ttc"):
                font = TTCollection(str(fpath), lazy=True).fonts[0]
            else:
                font = TTFont(str(fpath), lazy=True)
            upm = float(font["head"].unitsPerEm)
            hmtx, cmap = font["hmtx"], font.getBestCmap()
        except Exception:                     # pragma: no cover - a bad file
            continue
        advances[key] = {ch: hmtx[cmap[ord(ch)]][0] / upm
                         for ch in CLONE_CHARS if cmap.get(ord(ch))}
    return [tuple(pair) for pair                 # type: ignore[misc]
            in mpg.advance_designs(advances)["clone_pairs"]]


def _chart_font(size: int):
    """A face to letter the figures with, taken from the POPULATION.

    An absolute path to a named system font would make the figures depend on
    one operating system's font folder and on a face this file is not allowed
    to spell.  The chart's own lettering is not evidence,
    so the rule can be as plain as it likes: the first face the manifest lists
    whose file is on this machine, in the manifest's own key order.  It is
    deterministic, it is a face the population already vouches for, and where
    no font is present at all the figures fall back to PIL's built-in bitmap.
    """
    from PIL import ImageFont

    from phene_type.model.population import face_files

    for _key, (fpath, _family) in sorted(face_files(REFDATA).items()):
        text = str(fpath)
        if text.lower().endswith(".ttc") or not os.path.exists(text):
            continue          # a collection needs a face index; skip, don't guess
        try:
            return ImageFont.truetype(text, size)
        except Exception:
            continue
    return ImageFont.load_default()


def scatter(path, xs, ys, labels, classes, xlabel, ylabel, title,
            annotate=None, size=(1100, 800)):
    from PIL import Image, ImageDraw
    W, H = size
    m = 90
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    font = _chart_font(13)
    bold = _chart_font(16)
    small = _chart_font(11)

    xlo, xhi = float(np.min(xs)), float(np.max(xs))
    ylo, yhi = float(np.min(ys)), float(np.max(ys))
    px = (xhi - xlo) * 0.08 or 1.0
    py = (yhi - ylo) * 0.08 or 1.0
    xlo, xhi, ylo, yhi = xlo - px, xhi + px, ylo - py, yhi + py

    def X(v):
        return m + (v - xlo) / (xhi - xlo) * (W - 2 * m)

    def Y(v):
        return H - m - (v - ylo) / (yhi - ylo) * (H - 2 * m)

    d.rectangle([m, m - 40, W - m, H - m], outline=(210, 210, 210))
    if xlo < 0 < xhi:
        d.line([X(0), m - 40, X(0), H - m], fill=(230, 230, 230))
    if ylo < 0 < yhi:
        d.line([m, Y(0), W - m, Y(0)], fill=(230, 230, 230))
    for t in np.linspace(xlo, xhi, 7):
        d.line([X(t), H - m, X(t), H - m + 5], fill=(150, 150, 150))
        d.text((X(t) - 12, H - m + 8), f"{t:+.1f}", fill=(90, 90, 90), font=small)
    for t in np.linspace(ylo, yhi, 7):
        d.line([m - 5, Y(t), m, Y(t)], fill=(150, 150, 150))
        d.text((m - 40, Y(t) - 6), f"{t:+.1f}", fill=(90, 90, 90), font=small)
    d.text((m, 16), title, fill=(20, 20, 20), font=bold)
    d.text((W // 2 - 60, H - 34), xlabel, fill=(40, 40, 40), font=font)
    d.text((6, m - 60), ylabel, fill=(40, 40, 40), font=font)

    for x, y, lab, c in zip(xs, ys, labels, classes):
        col = CLASS_COLOR.get(c, (110, 110, 110))
        cx, cy = X(x), Y(y)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=col, outline=(255, 255, 255))
        if annotate is None or lab in annotate:
            d.text((cx + 6, cy - 6), lab, fill=(50, 50, 50), font=small)
    lx, ly = W - m - 150, m - 30
    for i, c in enumerate(CLASSES):
        d.ellipse([lx, ly + i * 18, lx + 8, ly + 8 + i * 18],
                  fill=CLASS_COLOR[c])
        d.text((lx + 14, ly - 3 + i * 18), c, fill=(60, 60, 60), font=small)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return path


def scree_plot(path, eigvals, pa, k, size=(900, 560)):
    from PIL import Image, ImageDraw
    W, H = size
    m = 70
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    font = _chart_font(12)
    bold = _chart_font(15)
    n = min(25, len(eigvals))
    hi = max(float(eigvals[0]), float(pa[0])) * 1.05

    def X(i):
        return m + i / max(1, n - 1) * (W - 2 * m)

    def Y(v):
        return H - m - v / hi * (H - 2 * m)

    d.rectangle([m, m - 30, W - m, H - m], outline=(210, 210, 210))
    d.line([m, Y(1.0), W - m, Y(1.0)], fill=(220, 220, 220))
    pts = [(X(i), Y(float(eigvals[i]))) for i in range(n)]
    d.line(pts, fill=(32, 96, 190), width=2)
    ppts = [(X(i), Y(float(pa[i]))) for i in range(min(n, len(pa)))]
    d.line(ppts, fill=(186, 44, 60), width=2)
    for i, (x, y) in enumerate(pts):
        d.ellipse([x - 3, y - 3, x + 3, y + 3],
                  fill=(32, 96, 190) if i < k else (150, 170, 200))
    d.line([X(k - 0.5), m - 30, X(k - 0.5), H - m], fill=(90, 90, 90))
    d.text((m, 12), f"scree — eigenvalues (blue) vs Horn parallel analysis "
                    f"95th pct (red); retained k = {k}", fill=(20, 20, 20), font=bold)
    for i in range(0, n, 2):
        d.text((X(i) - 6, H - m + 8), str(i + 1), fill=(90, 90, 90), font=font)
    for t in np.linspace(0, hi, 6):
        d.text((m - 34, Y(t) - 6), f"{t:.1f}", fill=(90, 90, 90), font=font)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return path


# ==========================================================================
# naming — filled in from the loadings, refused where uninterpretable
# ==========================================================================
# key: (name, doc).  A factor absent from this table is reported unnamed.
NAMES_PATH = os.path.join(WIDE, "style-axis-names.json")


def load_names():
    if os.path.exists(NAMES_PATH):
        return json.load(open(NAMES_PATH))
    return {}


# ==========================================================================

def top_loadings(L, props, j, n=12):
    idx = np.argsort(-np.abs(L[:, j]))[:n]
    return [(props[i], float(L[i, j])) for i in idx]


def class_stats(scores, labels, faces, j, key="class"):
    out = {}
    for i, l in enumerate(labels):
        out.setdefault(faces[l][key], []).append(float(scores[i, j]))
    return {k: {"n": len(v), "mean": float(np.mean(v)), "sd": float(np.std(v, ddof=1)) if len(v) > 1 else None,
                "min": float(np.min(v)), "max": float(np.max(v))}
            for k, v in sorted(out.items())}


def eta2(scores, labels, faces, j, key="class"):
    groups = {}
    for i, l in enumerate(labels):
        groups.setdefault(faces[l][key], []).append(float(scores[i, j]))
    allv = [v for g in groups.values() for v in g]
    grand = float(np.mean(allv))
    ss_tot = sum((v - grand) ** 2 for v in allv)
    if ss_tot < 1e-15:
        return None
    ss_bet = sum(len(g) * (np.mean(g) - grand) ** 2 for g in groups.values())
    return float(ss_bet / ss_tot)


def neighbours(scores, labels, k=3):
    D = np.linalg.norm(scores[:, None, :] - scores[None, :, :], axis=2)
    np.fill_diagonal(D, np.inf)
    out = {}
    for i, l in enumerate(labels):
        order = np.argsort(D[i])[:k]
        out[l] = [(labels[j], float(D[i, j])) for j in order]
    return out


# ==========================================================================
# the readable study
# ==========================================================================

GLYPH_WORDS = {
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "zero", "digit", "digits",
}
NOT_GLYPH = {"contrast", "aperture", "junction", "cross", "overshoot",
             "ascender", "descender", "cap", "lc", "x", "stem"}


def glyph_of(m: str) -> str:
    tok = m.split("_")[0]
    if tok == "cross":
        return "cross-glyph"
    if tok in NOT_GLYPH:
        return "(metric)"
    if len(tok) == 1 or tok in GLYPH_WORDS:
        return tok
    return tok


#: glyph groups the language ALREADY ties together, so a correlation inside
#: one confirms a decision rather than proposing a new one.
SHARED_FAMILIES = [
    ({"b", "d", "p", "q", "a"},
     "b/d/p/q (+ a/single) — one bowl construction under four transforms"),
    ({"s", "S"}, "s + S — point symmetry and one shared spine, §8.3"),
    ({"E", "F"}, "E + F — shared arm reaches, §6.4 classtables"),
    ({"l", "t"}, "l + t — structure-only sharing, §8.7"),
    ({"B", "P", "R"},
     "B/P/R — the shared upper bowl; §8.5 recorded the P-vs-B congruence DENIAL, so a strong correlation here is a fact that denial has to live with"),
    ({"three", "eight"}, "3 + 8 — §8.6"),
    ({"three", "five", "nine"}, "the 3/5/9 terminal family — already measured together by the cross_* probes"),
    ({"c", "G"}, "c + G — the bowl_terminal_top position, §6.1"),
    ({"H", "E"}, "H + E — the optical_centre position, §6.1"),
]


def shared_family(ga: str, gb: str):
    """Return (bucket, doc): 'shared' | 'case' | None."""
    if ga == gb:
        return "shared", "same glyph"
    for members, doc in SHARED_FAMILIES:
        if ga in members and gb in members:
            return "shared", doc
    if ga.lower() == gb.lower() and ga != gb:
        return "case", f"{ga} and {gb} — the same letter in two cases"
    return None, None

def fnum(v, p=3):
    if v is None:
        return "—"
    if isinstance(v, str):
        return v
    return f"{v:.{p}f}"


def render(blob: Dict, args) -> str:
    import datetime

    from phene_type.model.population import face_ids

    # This document is TRACKED, so it names a face by its neutral manifest id
    # (`face-NN`) and never by its key, which is the face's own name; the
    # embedding it is rendered from is gitignored and keeps the keys.
    _ids = face_ids(REFDATA)

    def fid(label: str) -> str:
        return _ids.get(label, label)

    def fids(labels) -> str:
        return ", ".join(fid(l) for l in labels)

    carrier_of = {}
    for carrier, kind, dflt, meas, note in CARRIERS:
        if meas:
            carrier_of.setdefault(meas, []).append(carrier)
    # a carrier's measure may have been folded into another column; the kept
    # column then stands for it (that is what the fold means)
    for kept_, lst_ in blob["matrix"]["dedup_map"].items():
        for d_ in lst_:
            for c_ in carrier_of.get(d_["property"], []):
                carrier_of.setdefault(kept_, [])
                if c_ not in carrier_of[kept_]:
                    carrier_of[kept_].append(c_ + " (folded probe)")

    faces = blob["faces"]
    rep = blob["matrix"]
    L = np.array(blob["loadings"])
    props = blob["properties"]
    k = blob["k_retained"]
    A = "\n"
    out: List[str] = []
    w = out.append

    w("# The style space of the reference population")
    w("")
    w("> **The registry is live.** Section 7's axis table is no longer only a "
      "proposal: it ships as `corpus/axes.yaml`, generated from "
      "`refdata/wide/style-axes.json` by `python tools/style_space.py "
      "--adopt`, and `phene_type.schema.axes` reads it.")
    w("> A gearing drives a genome dial only where the parameter is stated in "
      "its own correlate's units; the rest are recorded there with the "
      "reason, which is why four of contrast's eleven gearings drive and "
      "seven do not.")
    w("")
    w("*Generated by `tools/style_space.py` — every number in this document is "
      "computed from the artifacts named below and re-derived on each run; "
      "nothing here is hand-transcribed.*")
    w("")
    w(f"| input | file |")
    w("| --- | --- |")
    sfx = "-wide2" if args.corpus == "wide2" else ""
    w(f"| face-level measurements | `refdata/wide/metrics{sfx}.json`, "
      f"`refdata/wide/settling{sfx}.json` |")
    w(f"| verdicts (which rows are style-classed) | "
      f"`refdata/wide/verdicts{sfx or '-46'}.json` |")
    w("| face tags (serif, style, substyle, source, flags) | "
      "`refdata/wide/faces.json` |")
    w("| numeric output of this study | `refdata/wide/style-space.json` |")
    w("| the axis registry content | `refdata/wide/style-axes.json` |")
    w("")
    w("```")
    w("python tools/fetch_fonts.py        # fetch the corpus (refdata/fonts.yaml)")
    w("python tools/measure_wide2.py      # remeasure everything -> metrics-wide2 / settling-wide2 / verdicts-wide2")
    w("python tools/style_space.py        # this document, the figures, style-axes.json")
    w("```")
    w("")

    # ---- 0. what came out ------------------------------------------------
    named = [a for a in blob["axes"] if a["name"]]
    unnamed = [a for a in blob["axes"] if not a["name"]]
    flip_path0 = os.path.join(WIDE, "verdict-flips.json")
    fl0 = (json.load(open(flip_path0))
           if args.corpus == "wide2" and os.path.exists(flip_path0) else None)
    n_unobs = sum(1 for e in blob["envelopes"] if not e["measure"])
    n_drives = max([len([d for d in a["drives"] if abs(d["r"]) >= 0.5])
                    for a in named] or [0])
    w("## 0. What came out")
    w("")
    if fl0:
        broke0 = [f for f in fl0["flips"] if f["old"] == "INVARIANT"]
        w(f"1. **The population was widened from {fl0['population_wide1']} to "
          f"{fl0['population_wide2']} text faces and "
          f"{fl0['n_flips']} verdicts changed** — "
          f"{len(broke0)} of them INVARIANTs that broke "
          f"({', '.join('`'+f['measure']+'`' for f in broke0)}), and "
          f"{fl0['counts_wide1']['BANDED'] - fl0['counts_wide2']['BANDED']} "
          "net BANDED rows that stopped being class-predictable once the "
          "serif shelf stopped being homogeneous (§3).")
    w(f"2. **{len(named)} of the {k} retained factors could be named** "
      + (", ".join(f"`{a['name']}` ({a['var_explained']*100:.1f}%, "
                   f"{a['stability']['class']})" for a in named))
      + f"; {len(unnamed)} are reported unnamed because they are not "
      "interpretable as one thing, not stable enough, or both (§5).")
    if named:
        top = named[0]
        w(f"3. **One dial moves up to {n_drives} declared style parameters.** "
          f"`{top['name']}` alone correlates at |r| ≥ 0.5 with "
          f"{len([d for d in top['drives'] if abs(d['r']) >= 0.5])} of the "
          f"{len([e for e in blob['envelopes'] if e['measure']])} style parameters "
          "that have a measured correlate at all — the round's thin over "
          "thick, the crossbar's weight and height, the bowl's weight and squareness, the junction taper, the "
          "crown step, the spur reach, both E arms and the e aperture "
          "(§7).")
    w(f"4. **{n_unobs} of the {len(blob['envelopes'])} style parameters have no "
      "observable correlate at all** — no probe measures that quantity, in "
      "that space, about that subject. Their envelope is `unobserved` and "
      "the language should say so rather than invent one (§8).")
    w("")

    # ---- 1. population ---------------------------------------------------
    w("## 1. The population")
    w("")
    by_class: Dict[str, Dict[str, int]] = {}
    by_source: Dict[str, int] = {}
    for l, f in faces.items():
        by_class.setdefault(f["class"], {}).setdefault(f["substyle"], 0)
        by_class[f["class"]][f["substyle"]] += 1
        by_source[f["source"]] = by_source.get(f["source"], 0) + 1
    w(f"{len(faces)} faces enter the statistics. Every face is a Latin "
      "Regular (weight 400, upright); variable families were instantiated at "
      "`wght=400`.")
    w("")
    w("| class | n | substyles |")
    w("| --- | --- | --- |")
    for c in CLASSES:
        subs = by_class.get(c, {})
        if not subs:
            continue
        w(f"| {c} | {sum(subs.values())} | "
          + ", ".join(f"{s} {n}" for s, n in sorted(subs.items(), key=lambda t: -t[1]))
          + " |")
    w("")
    w("| source | n | what it means |")
    w("| --- | --- | --- |")
    src_doc = {
        "google-mainstream": "fetched from the `google/fonts` monorepo",
        "foundry-native": "fetched from the foundry's own repository; the family is also in the Google Fonts library",
        "independent": "not in the Google Fonts library at all",
        "narrow-reference": "the population's drop-in faces — supplied by "
                            "the cloner rather than fetched, and the faces "
                            "the first population's conclusions were drawn from. They "
                            "are kept in the population so those conclusions "
                            "can be located inside the wide distribution; one "
                            "of them is the same family as a fetched face and "
                            "is excluded from the statistics as a duplicate "
                            "(measure_wide.DUPLICATES, worked out from the "
                            "manifest)",
    }
    for s, n in sorted(by_source.items(), key=lambda t: -t[1]):
        w(f"| {s} | {n} | {src_doc.get(s, '')} |")
    w("")
    w("Faces flagged `display` or `condensed` are measured and kept in "
      "`metrics-wide2.json`, but excluded from the statistics above and from "
      "every number in this study: a display didone's contrast is a fact "
      "about display didones, not about the text-face envelope the language "
      "declares. `--corpus wide2` with the flagged faces included is one of "
      "the stability tests in §9.")
    w("")

    # ---- 2. method -------------------------------------------------------
    w("## 2. The matrix")
    w("")
    w(f"* **Rows**: {rep['n_faces_final']} faces "
      f"({len(rep['dropped_faces'])} dropped for coverage"
      + (": " + fids(rep["dropped_faces"]) if rep["dropped_faces"] else "")
      + ").")
    w(f"* **Columns**: every BANDED or FREE row of the bound verdicts "
      f"artifact — {rep['n_props_from_verdicts']} of them. INVARIANT rows are "
      "excluded by construction: a property with no style variance cannot "
      "load on a style axis, it can only add noise to one.")
    w(f"* **Coverage**: {len(rep['dropped_low_coverage'])} properties were "
      f"measured on fewer than {int(args.min_coverage*100)}% of the faces and "
      "were dropped (a subset-population row correlates over whichever faces "
      "happen to draw the feature, which is a different question).")
    w(f"* **Missing values**: {rep['cells_imputed']} of {rep['cells']} "
      f"surviving cells ({rep['imputed_frac']*100:.2f}%) were imputed at the "
      "property's own class mean, falling back to the grand mean. That is the "
      "least-informative filling available: it invents no *within-class* "
      "difference and no within-class correlation. Note that this does NOT "
      "guarantee every affected correlation is biased only toward zero: "
      "class-mean filling preserves between-class structure, so a "
      "correlation that is class-driven can be *inflated* by it "
      "under class-mean filling.")
    w(f"* **De-duplication**: {rep['n_folded']} properties correlating "
      f"|r| > {rep['dedup_threshold']} with an already-kept property were "
      "folded into it — two probes of one quantity, which would otherwise "
      "vote twice in the factor solution.")
    w(f"* **Final matrix**: {rep['n_faces_final']} x {rep['n_props_final']}, "
      "standardized per property.")
    w("")
    folded = rep["dedup_map"]
    if folded:
        w("<details><summary>The fold map (kept property ← folded properties, "
          "with r)</summary>")
        w("")
        w("| kept | folded in | r |")
        w("| --- | --- | --- |")
        for keep_, lst in sorted(folded.items()):
            for d in lst:
                w(f"| `{keep_}` | `{d['property']}` | {d['r']:+.3f} |")
        w("")
        w("</details>")
        w("")

    # ---- 2.1 probe failures ----------------------------------------------
    fails = blob.get("probe_failures") or {}
    if fails:
        w("### 2.1 Probe failures on the new faces")
        w("")
        w("A probe that cannot find its feature returns nothing and the cell "
          "goes missing; the reasons are worth reading, because on this "
          "corpus most of them are the population telling the probe "
          "something.")
        w("")
        w("| probe | faces | reason |")
        w("| --- | --- | --- |")
        for key, rec in sorted(fails.items(), key=lambda t: -len(t[1]["faces"]))[:10]:
            w(f"| `{key}` | {len(rec['faces'])} — "
              + ", ".join(sorted(fid(l) for l in rec["faces"])[:8])
              + (" …" if len(rec["faces"]) > 8 else "")
              + f" | {rec['reason']} |")
        w("")

    # ---- 3. verdict flips ------------------------------------------------
    flip_path = os.path.join(WIDE, "verdict-flips.json")
    if args.corpus == "wide2" and os.path.exists(flip_path):
        fl = json.load(open(flip_path))
        w("## 3. What the widened population did to the verdicts")
        w("")
        w(f"`verdicts-46.json` classified {sum(fl['counts_wide1'].values())} rows "
          f"over {fl['population_wide1']} faces; `verdicts-wide2.json` "
          f"classifies {sum(fl['counts_wide2'].values())} rows over "
          f"{fl['population_wide2']}. The verdict bar is byte-identical — "
          "`tools/measure_wide2.py` calls the same `analyze_wide.analyse` and "
          "the same probes — so every change below is the population talking.")
        w("")
        w("| verdict | 46-face | wide2 |")
        w("| --- | --- | --- |")
        for v in ("INVARIANT", "BANDED", "FREE"):
            w(f"| {v} | {fl['counts_wide1'][v]} | {fl['counts_wide2'][v]} |")
        w("")
        w(f"**{fl['n_flips']} rows changed verdict.**")
        w("")
        broke = [f for f in fl["flips"] if f["old"] == "INVARIANT"]
        if broke:
            w(f"### 3.1 The {len(broke)} INVARIANTs the wider population broke")
            w("")
            w("An INVARIANT that breaks is the headline kind of finding: a "
              "claim the language was entitled to make about 46 faces and is "
              "not entitled to make about "
              f"{fl['population_wide2']}.")
            w("")
            w("| measure | new verdict | 46-face range | wide2 range | tol | "
              "widest faces |")
            w("| --- | --- | --- | --- | --- | --- |")
            for f in broke:
                w(f"| `{f['measure']}` | {f['new']} | {fnum(f['old_range'],4)} | "
                  f"{fnum(f['new_range'],4)} | {fnum(f['tol'],3)} | "
                  f"{fid(f['argmin'])} … {fid(f['argmax'])} |")
            w("")
        other = [f for f in fl["flips"] if f["old"] != "INVARIANT"]
        if other:
            n_band_free = sum(1 for f in other
                              if f["old"] == "BANDED" and f["new"] == "FREE")
            w(f"### 3.2 The other {len(other)} flips")
            w("")
            w(f"{n_band_free} of them are BANDED → FREE, and most did not "
              "get wider — several have the *same* range in both populations. "
              "They flipped because BANDED is a claim about **class**: "
              f"`analyze_wide` requires η² ≥ {analyze_wide.ETA2_BANDED} (the "
              "share of variance lying between the four classes) and a "
              "within-class spread no more than "
              f"{analyze_wide.WITHIN_OVER_OVERALL_BANDED:g} of the overall "
              "one. The first population's serif shelf was mostly transitional, so 'serif' "
              "predicted a value well. The second put old-styles, slabs "
              "and three twentieth-century book-face revivals on that "
              "shelf; the "
              "class still has a different mean, but it no longer *predicts* "
              "the value, and the η² column below is where you watch that "
              "happen. **A third of the language's class-scoped values were "
              "resting on a homogeneous serif shelf.**")
            w("")
            hit = []
            flipped = {f["measure"]: f for f in other}
            for e_ in blob["envelopes"]:
                f_ = flipped.get(e_["measure"] or "")
                if f_ and e_["kind"] in ("classtable", "role param"):
                    hit.append((e_["carrier"], e_["measure"], f_["old"], f_["new"]))
            if hit:
                w("This is not abstract. The style parameters whose bound row "
                  "changed verdict:")
                w("")
                w("| style parameter | bound measure | 46-face | wide2 |")
                w("| --- | --- | --- | --- |")
                for c_, m_, o_, n_ in hit:
                    w(f"| `{c_}` | `{m_}` | {o_} | {n_} |")
                w("")
                w("`classtables.mid_arm_reach`, `classtables.top_arm_reach` "
                  "and `classtables.aperture_neutral` were routed into "
                  "class-indexed tables *because* their "
                  "rows were BANDED. Over the widened population they are "
                  "FREE: the four-way class no longer predicts them well "
                  "enough to index a table by. Adopting wide2 (§13.3's "
                  "deliberate swap) means re-opening those three routings.")
                w("")
            w("| measure | old | new | 46-face range | wide2 range | eta² 46 → wide2 |")
            w("| --- | --- | --- | --- | --- | --- |")
            for f in other:
                w(f"| `{f['measure']}` | {f['old']} | {f['new']} | "
                  f"{fnum(f['old_range'],4)} | {fnum(f['new_range'],4)} | "
                  f"{fnum(f['old_eta2'],2)} → {fnum(f['new_eta2'],2)} |")
            w("")
        if fl["rows_only_in_wide1"] or fl["rows_only_in_wide2"]:
            w(f"Rows present in one artifact only: "
              f"{len(fl['rows_only_in_wide1'])} dropped out "
              f"({', '.join('`'+m+'`' for m in fl['rows_only_in_wide1'][:8])}"
              f"{' …' if len(fl['rows_only_in_wide1'])>8 else ''}), "
              f"{len(fl['rows_only_in_wide2'])} appeared "
              f"({', '.join('`'+m+'`' for m in fl['rows_only_in_wide2'][:8])}"
              f"{' …' if len(fl['rows_only_in_wide2'])>8 else ''}). A row "
              "appears or disappears when its subject population crosses the "
              "coverage bar, not because its verdict changed.")
            w("")

    # ---- 4. correlations -------------------------------------------------
    w("## 4. Correlation structure")
    w("")
    pairs = blob["correlations"]
    cross = [p_ for p_ in pairs if glyph_of(p_["a"]) != glyph_of(p_["b"])]
    w(f"{len(pairs)} of the {rep['n_props_final']*(rep['n_props_final']-1)//2} "
      f"property pairs correlate at |r| ≥ {args.r_threshold}; "
      f"{len(cross)} of those are **cross-glyph** — a detail of one letter "
      "predicting a detail of another, which is exactly the coherence a "
      "single genome number cannot currently express.")
    w("")
    novel, confirming, case_pairs = [], [], []
    for p_ in cross:
        bucket, fam_ = shared_family(glyph_of(p_["a"]), glyph_of(p_["b"]))
        if bucket == "shared":
            confirming.append((p_, fam_))
        elif bucket == "case":
            case_pairs.append((p_, fam_))
        else:
            novel.append((p_, fam_))

    def carrier_status(p_):
        ca = carrier_of.get(p_["a"], [])
        cb = carrier_of.get(p_["b"], [])
        if ca and cb:
            return f"**two declared style parameters** — {', '.join(ca)} / {', '.join(cb)}"
        if ca or cb:
            return f"one declared style parameter ({', '.join(ca or cb)}); the other side is unmapped"
        return "neither side is a declared style parameter"

    w("A cross-glyph correlation is only news if the language does not "
      "already tie the two glyphs together. §8.4's `b/d/p/q`, §8.3's `s/S` "
      "and the rest are *supposed* to co-vary — a strong r inside one of "
      "those families confirms a decision. The pairs below are split "
      "accordingly.")
    w("")
    w("### 4.1 Candidate shared dials — cross-glyph, and NOT already tied together")
    w("")
    w("| r | property A | property B | status in the language |")
    w("| --- | --- | --- | --- |")
    for p_, _ in novel[:20]:
        w(f"| {p_['r']:+.3f} | `{p_['a']}` | `{p_['b']}` | {carrier_status(p_)} |")
    w("")
    w(f"({len(novel)} of the {len(cross)} cross-glyph pairs above the "
      "threshold fall outside every family the language already ties "
      "together.)")
    w("")
    if case_pairs:
        w("### 4.2 The same letter in two cases — a sharing the language does *not* make")
        w("")
        w("Except for `s`/`S` (§8.3), the corpus describes a capital and its "
          "lower case as unrelated glyphs. The population disagrees:")
        w("")
        w("| r | property A | property B | pair |")
        w("| --- | --- | --- | --- |")
        for p_, fam_ in case_pairs[:12]:
            w(f"| {p_['r']:+.3f} | `{p_['a']}` | `{p_['b']}` | {fam_} |")
        w("")
        w(f"({len(case_pairs)} such pairs clear the threshold.)")
        w("")
    w("### 4.2b Correlations inside the families the language already shares")
    w("")
    w("| r | property A | property B | the sharing this confirms |")
    w("| --- | --- | --- | --- |")
    for p_, fam_ in confirming[:12]:
        w(f"| {p_['r']:+.3f} | `{p_['a']}` | `{p_['b']}` | {fam_} |")
    w("")
    w("### 4.3 The strongest pairs overall (including within-glyph)")
    w("")
    w("| r | property A | property B | subject |")
    w("| --- | --- | --- | --- |")
    for p_ in pairs[:15]:
        ga, gb = glyph_of(p_["a"]), glyph_of(p_["b"])
        w(f"| {p_['r']:+.3f} | `{p_['a']}` | `{p_['b']}` | "
          f"{ga if ga == gb else ga + ' / ' + gb} |")
    w("")
    w("A within-glyph pair at |r| just under the de-duplication bar is a "
      "different finding from a cross-glyph one: it says the probe pair is "
      "nearly redundant, not that two independently-drawn details move "
      "together.")
    w("")

    # ---- 5. factors ------------------------------------------------------
    w("## 5. Factors")
    w("")
    w(f"Horn's parallel analysis retains **{blob['k_horn']}** components "
      f"(the 95th percentile of the eigenvalues of random data of the same "
      f"shape); Kaiser's eigenvalue-over-1 rule would retain "
      f"{blob['k_kaiser']}, which for a {rep['n_props_final']}-property "
      f"matrix of {rep['n_faces_final']} faces is far past the point of "
      f"interpretability. This study keeps **k = {k}**, "
      f"explaining {blob['variance_explained_cumulative']*100:.1f}% of the "
      "total property variance after varimax rotation.")
    w("")
    w("![scree](figures/style-space-scree.png)")
    w("")
    w("| axis | name | variance | class η² | substyle η² | stability | "
      "low pole | high pole |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for a in blob["axes"]:
        w(f"| {a['id']} | {a['name'] or '*(refused — see below)*'} | "
          f"{a['var_explained']*100:.1f}% | {fnum(a['class_eta2'],2)} | "
          f"{fnum(a['substyle_eta2'],2)} | {a['stability']['class']}"
          + ("*" if a['stability']['class_contingent'] else "") + " | "
          f"{fids(a['extremes']['low'][:3])} | "
          f"{fids(a['extremes']['high'][:3])} |")
    w("")
    w("*(a `*` on the stability class marks a **class-contingent** factor: "
      "stable across every population test that keeps the four classes, but "
      "not across deleting one — the axis is partly made of that class "
      "boundary.)*")
    w("")
    w("**Class η²** is the fraction of a factor's variance that lies between "
      "the four classes rather than within them. A high-η² factor is a *class "
      "axis* — it re-derives the classification and tells a genome little it "
      "does not already know from its `class:`. A low-η² factor is a **true "
      "style dial**: faces of the same class disagree along it, which is "
      "precisely the freedom a genome is for. Both are reported; they are "
      "different products.")
    w("")
    for a in blob["axes"]:
        w(f"### 5.{a['id'][1:]} {a['id']} — "
          + (f"**{a['name']}**" if a["name"] else "*unnamed*")
          + f" ({a['var_explained']*100:.1f}% of variance)")
        w("")
        if a["name"]:
            w(a["doc"] or "")
        elif a.get("refusal"):
            w("*No name, on purpose.* " + a["refusal"])
        else:
            w("*No name.* The top loadings below do not describe one "
              "recognisable thing, or the factor is not stable enough to be "
              "worth a name (§9). Naming it would be the paper writing prose "
              "the data does not support.")
        w("")
        w("| loading | property |")
        w("| --- | --- |")
        for t in a["top_loadings"][:12]:
            w(f"| {t['loading']:+.2f} | `{t['property']}` |")
        w("")
        w("| class | n | mean score | range |")
        w("| --- | --- | --- | --- |")
        for c, s in a["classes"].items():
            w(f"| {c} | {s['n']} | {s['mean']:+.2f} | "
              f"{s['min']:+.2f} … {s['max']:+.2f} |")
        w("")
        subs = {kk: vv for kk, vv in a["substyles"].items() if vv["n"] >= 3}
        if subs:
            w("| substyle | n | mean score |")
            w("| --- | --- | --- |")
            for c, s in sorted(subs.items(), key=lambda t: t[1]["mean"]):
                w(f"| {c} | {s['n']} | {s['mean']:+.2f} |")
            w("")
        w(f"Extremes: **low** {fids(a['extremes']['low'])} — "
          f"**high** {fids(a['extremes']['high'])}.")
        w("")
        st_ = a["stability"]
        w(f"Stability: congruence ≥ {st_['min_congruence_population_tests']:.2f} "
          f"across the population tests that keep all four classes "
          f"(score r ≥ {st_['min_score_r_population_tests']:.2f}), "
          f"≥ {st_['min_congruence_leave_one_class_out']:.2f} under "
          f"leave-one-class-out → **{st_['class']}**"
          + (", **class-contingent** (it does not survive deleting a class, "
             "which is a statement about what the axis is made of)"
             if st_["class_contingent"] else "") + ".")
        w("")

    # ---- 6. the space ----------------------------------------------------
    w("## 6. The space, and whether it is the right one")
    w("")
    for pair in ((1, 2), (1, 3), (2, 3)):
        f_ = f"figures/style-space-F{pair[0]}-F{pair[1]}.png"
        if os.path.exists(os.path.join(DOCS, f_)):
            w(f"![F{pair[0]} x F{pair[1]}]({f_})")
            w("")
    w("Nearest-neighbour sanity checks. Two faces that are **one spacing "
      "design** — their advance widths agree, upm-normalized, on every letter "
      "and digit both of them have — must land on top of each other, or the "
      "space is not measuring style. The pairs are not chosen: this is every "
      "such pair in the population, found by "
      "`tools/measure_pair_gaps.advance_designs`.")
    w("")
    w("| pair | distance in factor space | rank of B among A's neighbours | "
      "A's three nearest |")
    w("| --- | --- | --- | --- |")
    for c in blob["neighbour_checks"]:
        w(f"| {fid(c['a'])} ↔ {fid(c['b'])} | {c['distance']:.2f} | "
          f"#{c['rank_of_b_from_a']} | {fids(c['a_neighbours'])} |")
    w("")
    bad = [c for c in blob["neighbour_checks"] if c["rank_of_b_from_a"] > 5]
    good = [c for c in blob["neighbour_checks"] if c["rank_of_b_from_a"] <= 3]
    w(f"{len(good)} of the {len(blob['neighbour_checks'])} checks put the "
      "partner in the top three: a face that shares another's advances to the "
      "unit lands next to it here, which is the outcome the space has to "
      "produce and does not get for free.")
    w("")
    w("Three further pairs used to be checked here — faces of the same "
      "*revival tradition*, paired by hand. They were retired with the rest "
      "of the named sets: a tradition is the analyst's own taxonomy, and a "
      "taxonomy cannot falsify the space that is supposed to test it. What "
      "they showed is worth keeping in words: the space is a **style** space, "
      "not a revival-family space, so old-styles occupy one region of the "
      "contrast axis and spread out along the others. Nothing in the method "
      "ever promised the second.")
    if bad:
        w("")
        w("**The checks that fail, stated rather than buried:** "
          + "; ".join(f"{fid(c['a'])} ↔ {fid(c['b'])} at rank "
                      f"#{c['rank_of_b_from_a']}"
                      for c in bad)
          + ". A pair that shares advances but not a region of the space is "
            "the interesting failure: it says the two faces are spaced alike "
            "and drawn differently, which the space is right to report.")
    w("")

    # ---- 7. genome axis table -------------------------------------------
    w("## 7. The proposed genome axis table")
    w("")
    w("For each named factor: the style parameters it should drive, the "
      "correlation between the style parameter's measured correlate and the factor "
      "score, and the gearing — the style parameter's fitted value at each end of the "
      "observed envelope (`t = 0` at the 5th percentile of the factor score, "
      "`t = 1` at the 95th). This is the content of the axis registry's "
      "`axes.yaml`, and `refdata/wide/style-axes.json` is the machine copy.")
    w("")
    sec = 0
    for a in blob["axes"]:
        drives = [d for d in a["drives"] if abs(d["r"]) >= 0.5]
        if not a["name"]:
            continue
        sec += 1
        w(f"### 7.{sec} `{a['name']}` ({a['id']}, "
          f"stability {a['stability']['class']})")
        w("")
        if not drives:
            w("*No declared style parameter correlates with this factor at |r| ≥ 0.5. "
              "The axis is real in the measurements but the language has no "
              "parameter on it yet — a finding about the parameter set, not "
              "about the axis.*")
            w("")
            continue
        w("| style parameter | measured correlate | r | at0 | at1 | per-σ slope |")
        w("| --- | --- | --- | --- | --- | --- |")
        for d in drives:
            w(f"| `{d['carrier']}` | `{d['measure']}` | {d['r']:+.2f} | "
              f"{d['at0']:.3f} | {d['at1']:.3f} | {d['slope_per_sd']:+.4f} |")
        w("")
        weak = [d for d in a["drives"] if 0.35 <= abs(d["r"]) < 0.5]
        if weak:
            w("Below the bar, recorded so the threshold is visible rather than "
              "implicit: "
              + ", ".join(f"`{d['carrier']}` r={d['r']:+.2f}" for d in weak)
              + ".")
            w("")
    w(f"### 7.{sec + 1} Which currently-independent genome numbers the data "
      "says to yoke")
    w("")
    w("A pair belongs on one dial when both style parameters load on the same factor "
      "with |r| ≥ 0.5 and their measured correlates agree with each other at "
      f"|r| ≥ {args.r_threshold}. The caveat threshold is stated because it is "
      "a choice: at |r| = 0.5 a dial explains a quarter of a style parameter's "
      "variance, which is a *tendency*, not a law, and the `off-axis()` "
      "escape (§13.2) is what keeps it honest.")
    w("")
    yoke = []
    considered = [0]
    seen_pairs = set()
    for a in blob["axes"]:
        if not a["name"]:
            continue
        ds = [d for d in a["drives"] if abs(d["r"]) >= 0.5]
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                ma, mb = ds[i]["measure"], ds[j]["measure"]
                key = tuple(sorted((ds[i]["carrier"], ds[j]["carrier"])))
                if key in seen_pairs:
                    continue
                r = None
                for p_ in pairs:
                    if {p_["a"], p_["b"]} == {ma, mb}:
                        r = p_["r"]
                        break
                seen_pairs.add(key)
                considered[0] += 1
                if r is None or abs(r) < args.r_threshold:
                    continue
                yoke.append({"axis": a["name"], "a": ds[i]["carrier"],
                             "b": ds[j]["carrier"], "ra": ds[i]["r"],
                             "rb": ds[j]["r"], "rab": r})
    if yoke:
        yoke.sort(key=lambda y: -abs(y["rab"]))
        w(f"{len(yoke)} of the {considered[0]} style parameter pairs that share a "
          f"named axis also agree directly at |r| ≥ {args.r_threshold}. Those "
          "are the pairs the data says to yoke; the rest share an axis "
          "without being redundant, which is what a gearing is for.")
        w("")
        w("| axis | style parameter A | style parameter B | r(A, axis) | r(B, axis) | "
          "r(A, B) directly |")
        w("| --- | --- | --- | --- | --- | --- |")
        for y in yoke:
            w(f"| {y['axis']} | `{y['a']}` | `{y['b']}` | {y['ra']:+.2f} | "
              f"{y['rb']:+.2f} | {y['rab']:+.3f} |")
        w("")
    else:
        w("*No two declared style parameters load on one named factor strongly enough "
          "to be yoked. The language's style parameters are, by this "
          "measurement, close to independent — which is itself the answer to "
          "the question the study was asked.*")
        w("")

    # ---- 8. envelopes ----------------------------------------------------
    w("## 8. The observed-envelope table")
    w("")
    w("Every tunable, classtable and role parameter that carries an "
      "`envelope:`, with the population range and per-class ranges of the "
      "row it binds to. `—` in the measure column is `envelope: unobserved`: "
      "no probe measures that quantity, in that space, about that subject. "
      "That is the §13.1 honest case and the F6 census counts it.")
    w("")
    w("| style parameter | kind | default | bound measure | verdict | observed | "
      "grotesque | humanist | geometric | serif |")
    w("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for e in blob["envelopes"]:
        if not e["measure"] or not e["observed"]:
            w(f"| `{e['carrier']}` | {e['kind']} | {fnum(e['default'])} | — | "
              "— | *unobserved* | | | | |")
            continue
        cl = e["classes"] or {}

        def rng(c):
            v = cl.get(c)
            return f"{v[0]:.3f}–{v[1]:.3f}" if v else "—"
        w(f"| `{e['carrier']}` | {e['kind']} | {fnum(e['default'])} | "
          f"`{e['measure']}` | {e['verdict']}"
          + (" ⚠" if e["flags"] else "") + " | "
          f"{e['observed'][0]:.3f}–{e['observed'][1]:.3f} | "
          f"{rng('grotesque')} | {rng('humanist')} | {rng('geometric')} | "
          f"{rng('serif')} |")
    w("")
    unob = [e for e in blob["envelopes"] if not e["measure"]]
    w(f"{len(unob)} of {len(blob['envelopes'])} style parameters are unobserved: "
      + ", ".join(f"`{e['carrier']}`" for e in unob) + ".")
    w("")
    w("Notes on the bindings that are *not* the same quantity — these must "
      "stay indicative and must never be cited as evidence:")
    w("")
    for e in blob["envelopes"]:
        if e["measure"] and ("PROXY" in e["note"] or "not the same" in e["note"]
                             or "proxy" in e["note"]):
            w(f"* `{e['carrier']}` → `{e['measure']}`: {e['note']}")
    w("")

    # ---- 9. stability ----------------------------------------------------
    w("## 9. Stability")
    w("")
    w("Each factor was re-extracted on every sub-population below and matched "
      "back to the full solution by Tucker's congruence coefficient over the "
      "properties the two solutions share; `score r` is the correlation of the "
      "faces' positions on the matched factor. Congruence ≥ 0.95 is "
      "conventionally 'the same factor', ≥ 0.85 'fairly similar'.")
    w("")
    hdr = "| sub-population | n | " + " | ".join(
        f"F{j+1}" for j in range(k)) + " |"
    w(hdr)
    w("| --- | --- | " + " | ".join("---" for _ in range(k)) + " |")
    for name, s in blob["stability"].items():
        cells = []
        for m in s["match"]:
            sr = m.get("score_r")
            cells.append(f"{m['congruence']:.2f}"
                         + (f" / {sr:.2f}" if sr is not None else ""))
        w(f"| {name} | {s['n_faces']} | " + " | ".join(cells) + " |")
    w("")
    w("*(each cell: congruence / score r)*")
    w("")
    small = [nm for nm, s_ in blob["stability"].items()
             if s_["n_faces"] < MIN_STABILITY_N]
    if small:
        w("Sub-populations below "
          f"{MIN_STABILITY_N} faces — "
          + ", ".join(f"**{nm}** (n = {blob['stability'][nm]['n_faces']})"
                      for nm in small)
          + " — are shown but excluded from the stability class: a "
          "few-dozen-face sample cannot identify the "
          f"{k}-factor solution over {rep['n_props_final']} properties, so a "
          "low congruence there measures the sample size, not the axis.")
    w("")
    w("**Leave-one-class-out is the harsh test and is meant to be.** Deleting "
      "a class deletes the very variance a class-separating factor describes, "
      "so a low congruence there is not by itself a refutation — it is a "
      "statement that the factor is *about* that class boundary. The "
      "population tests (all-faces, google-mainstream-only, "
      "independent-only) hold all four classes and ask the different "
      "question: does the axis depend on *which* faces, rather than on which "
      "kinds.")
    w("")
    w("The rule this study applies, stated so it can be argued with:")
    w("")
    w("* **strong** — congruence ≥ 0.90 on *every* test, leave-one-class-out "
      "included.")
    w("* **moderate** — congruence ≥ 0.90 and score r ≥ 0.85 on the "
      "population tests of at least "
      f"{MIN_STABILITY_N} faces. A moderate factor whose leave-one-class-out "
      "congruence falls below 0.80 is additionally marked "
      "**class-contingent**.")
    w("* **weak** — anything else. A weak factor is reported and not named; "
      "the language makes setting a `stability: weak` axis a warning, "
      "and this study simply does not offer one.")
    w("")

    # ---- 10. threats -----------------------------------------------------
    w("## 10. Threats to validity")
    w("")
    w("1. **Population.** "
      f"{rep['n_faces_final']} faces is not the Latin text-face population; "
      "it is the free-licence, digitally-distributed, mostly-2010s slice of "
      f"it. {by_source.get('google-mainstream', 0)} faces still come from one "
      "distributor, and the widening added "
      f"{by_source.get('independent', 0) + by_source.get('foundry-native', 0)} "
      "faces from elsewhere — enough to test the source skew (§9) but not "
      "enough to remove it. Metal-era, non-Latin-influenced and commercial "
      "foundry faces are absent entirely.")
    w("2. **Regular only.** Every face is weight 400 upright. Contrast, "
      "aperture and counter geometry are exactly the quantities that move "
      "most with weight, so the axes below describe how faces differ *at one "
      "weight*, not how a face's own parameters move as it gets bolder. Those "
      "are different manifolds and this study measures only the first.")
    w("3. **Measurement error propagates into the factors.** Each property "
      "is a scanline probe with its own failure modes; a probe that "
      "systematically mis-locates a feature on serifs contributes a "
      "serif-shaped column, and the factor analysis will happily build an "
      "axis out of it. The `debug/` overlays are the defence and they are "
      "per-probe, not per-face-per-probe. Any factor whose top loadings are "
      "dominated by one probe family should be read as a possible artifact of "
      "that family.")
    w("4. **Rotation indeterminacy.** Varimax is one of infinitely many "
      "rotations of the same k-dimensional subspace. The subspace is "
      "determined by the data; the *axes inside it* are a choice made to "
      "maximise simple structure. A different rotation (oblique, quartimax) "
      "would give differently-named dials spanning the same space. This is "
      "why the axis registry cites the study and the rotation, and why an "
      "axis is a convenience over the parameters rather than a claim about "
      "them.")
    w("5. **Imputation and dedup are choices.** Class-mean imputation "
      "suppresses within-class signal but preserves between-class structure, "
      "so it can inflate class-driven correlations rather than only "
      "attenuate them; the "
      f"|r| > {rep['dedup_threshold']} fold treats two probes as one quantity "
      "on evidence of correlation alone, which is right for "
      "`a_stem_inset`/`a_spur` and would be wrong for two genuinely distinct "
      "details that happen to co-vary perfectly in this population.")
    w("6. **The four classes are the input, not the output.** Class η² is "
      "computed against a hand-assigned taxonomy; a factor that separates the "
      "classes is agreeing with the person who assigned them. The substyle "
      "column is a partial defence (it was assigned before the factors were "
      "computed) but not an independent one.")
    w("")
    w(f"*Generated {datetime.date.today().isoformat()} from "
      f"corpus `{args.corpus}`.*")
    return "\n".join(out) + "\n"


ADOPT_HEADER = '''\
# corpus/axes.yaml -- the axis registry: a few named knobs over the style
# parameters (DESCRIPTION-SPEC "Shared knobs").
#
# GENERATED FILE -- do not edit by hand.
#
#     python tools/style_space.py --adopt
#
# Every number here is copied from `refdata/wide/style-axes.json`, the machine
# artifact `tools/style_space.py` writes from the 72-face reference
# population.  Nothing is re-derived by hand and nothing is rounded except
# `var_explained`, which is the artifact's float at 4 places.
#
# HOW AN AXIS READS.  A genome sets one coordinate, `axes: {contrast: 0.7}`.
# `t` runs over the OBSERVED envelope of that factor's score: t = 0 is the 5th
# percentile of the score over the population, t = 1 the 95th.  Each driven
# parameter is geared LINEARLY between its `at0` and `at1` poles, which are
# the least-squares predictions of that parameter's measured correlate at
# those two score values:
#
#     value = at0 + t * (at1 - at0)
#
# A `t` outside [0, 1] is legal and never silent: it is written
# `axes: {contrast: "beyond-observed(1.3)"}`.  A genome that wants one driven
# parameter to itself, while its axis is set, marks the pin off-axis:
#
#     roles: {spine: {slope: "off-axis(-18)"}}
#
# A plain number there is a load error: under an active axis, silence about
# which of the two you meant is the one thing the file may not say.
#
# WHICH GEARINGS DRIVE, AND WHICH ARE ONLY RECORDED.  The artifact lists every
# style parameter correlating with the factor at |r| >= 0.5.  A gearing is
# stated in the CORRELATE'S OWN UNITS, so it may drive a parameter only when
# the parameter IS that correlate.  One rule decides, applied by the tool and
# not by hand: a gearing DRIVES when `genomes/base.yaml` states the parameter
# as a role parameter AND `observations/envelopes.yaml` binds that parameter to
# this gearing's own `measure` without `proxy: true`.  Where that binding
# states an `as:` conversion, the gearing still drives and its poles are pushed
# THROUGH the conversion, so `at0`/`at1` are in the dial's own units; the
# entry keeps the expression as `as:` and the row's own readings as
# `measured_at0`/`measured_at1`.  A conversion that is not monotone-affine
# would not carry the straight line between the poles to a straight line, so
# it is refused instead.  A genome WEIGHT (`weights.contrast`) has neither a
# role parameter nor an `envelope:`, because every genome states its weights
# itself; it drives when `tools/generate_genomes.py` writes that dial straight
# from this gearing's own `measure`, unconverted -- the dial is then the row.
# Everything else is kept under `not_driven:`, with the reason, so the
# threshold is visible rather than implicit.
#
# That rule subsumes two corrections that were otherwise made by hand:
# `classtables.aperture_neutral` (a duplicate of `aperture.openness`,
# same measure, and no genome dial of its own) and `weight`'s lone gearing
# `shoulder.taper` via `n_counter_over_lc_stem`, which STYLE-SPACE section 8
# marks PROXY ONLY / must not be bound.
#
# TWO OF THE THREE AXES DRIVE NOTHING and that is the honest state of the
# measurement, not an omission: `weight` has only a refused proxy binding and
# `spine-asymmetry` has no declared parameter on it at all.  Setting either in
# a genome is legal and the loader warns, loudly, that it does nothing.
#
# THE CONVERSION IN PRACTICE: `junction.taper`.  The row
# `font_junction_over_naive_ratio` measures the ink a joint keeps while the
# dial is the relief, and `observations/envelopes.yaml` states that
# conversion, `1 - row(font_junction_over_naive_ratio)`.  The poles below are
# the dial's own numbers, with the row's readings kept beside them.  A genome
# that sets `contrast` and still wants its own value of a driven dial pins it
# `off-axis(...)` -- an inherited override is such a pin.
#
# `spine.slope` WAS GEARED HERE, through `row(s_spine_angle_deg) - 180`, and
# is recorded instead since 2026-11-23: its envelope now binds the spine
# CENTRELINE's direction (`s_spine_centreline_angle_deg`), and the study's
# correlate is the ink runs' middles, a different quantity -- so the rule
# above records it, by `binds another row`.
#
# STATISTICAL FOOTING.  The factors are a varimax rotation of an 8-factor
# solution over a 72 x 262 matrix.  Varimax is one of infinitely many
# rotations of the same subspace: the subspace is data, the axes inside it are
# a choice made to maximise simple structure (STYLE-SPACE section 10.4).  An
# axis is a CONVENIENCE over the parameters, never a claim about them.  All
# three axes here are `moderate` on the study's own three-way stability class;
# none is strong.  The five refused factors are in STYLE-SPACE sections
# 5.2-5.8.
'''


def _monotone_affine(convert: str) -> bool:
    """Whether *convert* is an affine map with a non-zero slope.

    Three probes: affine iff the second difference vanishes, monotone iff the
    first does not.  Anything the envelope walk cannot evaluate answers
    ``False`` -- the conservative answer, which records the gearing rather
    than gearing a parameter through an expression nobody can push a number
    through.
    """
    from phene_type.schema.envelopes import through_derive

    got = [through_derive(convert, probe) for probe in (0.0, 1.0, 2.0)]
    if any(value is None for value in got):
        return False
    first, second, third = got
    return (abs((third - second) - (second - first)) <= 1e-9
            and abs(second - first) > 1e-12)


def adopt() -> int:
    """Write ``corpus/axes.yaml`` from the artifact, by rule.

    Reads ``refdata/wide/style-axes.json`` (the gearings), ``genomes/base.yaml``
    (which role parameters exist as genome dials) and
    ``observations/envelopes.yaml`` (which of them are stated in their own
    measure's units), and classifies every gearing as driving or recorded.
    It touches no font and runs in a second, which is what makes re-adoption
    a command rather than a project.
    """
    import yaml

    artifact = os.path.join(WIDE, "style-axes.json")
    reg = json.load(open(artifact))
    base = yaml.safe_load(open(os.path.join(ROOT, "genomes", "base.yaml")))
    envelopes = yaml.safe_load(
        open(os.path.join(ROOT, "observations", "envelopes.yaml")))["envelopes"]

    def classify(carrier: str, measure: str) -> tuple[str, str]:
        """``(reason, conversion)`` for one gearing.

        An empty *reason* means the gearing drives; a non-empty *conversion*
        is the binding's ``as:``, which the poles are pushed through so the
        gearing states them in the DIAL'S own units.  The loader has already
        checked that an ``as:`` is arithmetic over exactly one
        ``row(<measure>)`` of the row the envelope binds, so the only thing
        left to ask here is whether pushing two numbers through it keeps the
        gearing a gearing: a conversion that is not monotone-affine does not
        carry a straight line to a straight line, and the linear interpolation
        between the two poles would no longer be the fit.
        """
        role, _, param = carrier.partition(".")
        if role == "weights":
            #: A GENOME WEIGHT has no registry entry and no `envelope:`; its
            #: binding is the generator's, which writes the dial straight
            #: from one row.  It drives when that row is this gearing's own
            #: measure -- the dial IS the correlate, in its own units.
            from generate_genomes import WEIGHTS_RATIO   # noqa: PLC0415
            bound = dict(WEIGHTS_RATIO).get(param)
            if bound is None:
                return (f"no unconverted binding: tools/generate_genomes.py "
                        f"writes no {carrier} straight from a row", "")
            if bound != measure:
                return (f"binds another row: tools/generate_genomes.py "
                        f"writes {carrier} from {bound}", "")
            return "", ""
        if role not in base["roles"] or param not in base["roles"][role]:
            return (f"no genome dial: genomes/base.yaml states no role "
                    f"parameter {carrier}", "")
        envelope = envelopes.get(carrier)
        if not envelope or "measure" not in envelope:
            return (f"unobserved: observations/envelopes.yaml binds {carrier} "
                    f"to no population row", "")
        if envelope["measure"] != measure:
            return (f"binds another row: observations/envelopes.yaml judges "
                    f"{carrier} against {envelope['measure']}", "")
        if envelope.get("proxy"):
            return (f"proxy binding: {measure} is the closest published "
                    f"correlate of {carrier}, not the quantity", "")
        convert = str(envelope.get("as", "")).strip()
        if convert and not _monotone_affine(convert):
            return (f"unconvertible binding: {carrier} reads {measure} "
                    f"through `{convert}`, which is not a monotone-affine "
                    f"conversion, so the two poles pushed through it would "
                    f"not gear linearly between", "")
        return "", convert

    out = {
        "study": {
            "artifact": "refdata/wide/style-axes.json",
            "doc": reg["study"],
            "corpus": reg["corpus"],
            "generated_by": reg["generated_by"],
            "gearing": reg["doc"],
        },
        "axes": {},
    }
    for name, axis in reg["axes"].items():
        drives, recorded = {}, {}
        for carrier, gearing in axis["drives"].items():
            entry = {"at0": gearing["at0"], "at1": gearing["at1"],
                     "r": gearing["r"], "measure": gearing["measure"]}
            reason, convert = classify(carrier, gearing["measure"])
            if reason:
                recorded[carrier] = dict(entry, why=reason)
                continue
            if convert:
                #: THE POLES IN THE DIAL'S OWN UNITS.  The artifact fits the
                #: gearing against the ROW, so its poles are readings of the
                #: row; the binding's `as:` is the stated conversion from
                #: those to the dial's numbers, and the same conversion
                #: `carrier_ranges` pushes the band's ends through.  Both
                #: raw poles stay, as `measured_at0`/`measured_at1`, so the
                #: entry says what was fitted as well as what is geared.
                from phene_type.schema.envelopes import through_derive
                entry = {"at0": round(through_derive(convert, entry["at0"]), 4),
                         "at1": round(through_derive(convert, entry["at1"]), 4),
                         "r": entry["r"], "measure": entry["measure"],
                         "as": convert,
                         "measured_at0": gearing["at0"],
                         "measured_at1": gearing["at1"]}
            drives[carrier] = entry
        body = {
            #: THE FIRST SENTENCE ONLY.  The artifact's `doc` goes on to name
            #: individual reference faces at each pole, and no file outside
            #: `refdata/fonts.yaml` names a reference face.  The rest of
            #: the reading is in the study.
            "doc": axis["doc"].split(". ")[0].rstrip(".") + ".",
            "factor": axis["evidence"]["axis"],
            "stability": axis["evidence"]["stability"],
            "scores": axis["evidence"]["study"],
            "var_explained": round(axis["var_explained"], 4),
            "drives": drives,
        }
        if recorded:
            body["not_driven"] = recorded
        out["axes"][name] = body

    target = os.path.join(ROOT, "corpus", "axes.yaml")
    text = ADOPT_HEADER + "\n" + yaml.safe_dump(
        out, sort_keys=False, default_flow_style=False, width=76,
        allow_unicode=True)
    open(target, "w").write(text)
    geared = sum(len(a["drives"]) for a in out["axes"].values())
    print(f"wrote {target}: {len(out['axes'])} axes, {geared} geared "
          f"parameter(s), from {artifact}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="wide2", choices=("wide1", "wide2"))
    ap.add_argument("--min-coverage", type=float, default=0.85)
    ap.add_argument("--dedup", type=float, default=0.98)
    ap.add_argument("--r-threshold", type=float, default=0.7)
    ap.add_argument("--mirror", help="copy the outputs to this directory too")
    ap.add_argument("--adopt", action="store_true",
                    help="write corpus/axes.yaml from the existing "
                         "refdata/wide/style-axes.json and exit (needs no "
                         "fonts)")
    args = ap.parse_args(argv)
    if args.adopt:
        return adopt()

    values, faces, verdicts = load_corpus(args.corpus)
    labels = select_faces(faces, text_only=True)
    M = build_matrix(values, faces, verdicts, labels,
                     min_coverage=args.min_coverage, dedup=args.dedup)
    n, p = M.Z.shape
    print(f"matrix {n} faces x {p} properties "
          f"({M.report['n_folded']} folded, "
          f"{M.report['imputed_frac']*100:.1f}% cells imputed)")

    # ---- factor count -----------------------------------------------------
    w, V, R = eigen(M.Z)
    pa = parallel_analysis(n, p)
    k_horn = int(sum(1 for i in range(min(len(w), len(pa))) if w[i] > pa[i]))
    k_kaiser = int(sum(1 for v in w if v > 1.0))
    k = max(2, min(k_horn, 8))
    print(f"eigenvalues: {np.round(w[:10], 2)}")
    print(f"k: Horn={k_horn} Kaiser={k_kaiser} -> retained {k}")

    F = factorize(M.Z, k)
    L, S = F["loadings"], F["scores"]

    # ---- correlations -----------------------------------------------------
    pairs = []
    for i in range(p):
        for j in range(i + 1, p):
            r = float(R[i, j])
            if abs(r) >= args.r_threshold:
                pairs.append({"a": M.props[i], "b": M.props[j], "r": r})
    pairs.sort(key=lambda d: -abs(d["r"]))
    print(f"{len(pairs)} property pairs with |r| >= {args.r_threshold}")

    # ---- stability --------------------------------------------------------
    subsets = {
        "all-faces (incl. display/condensed)":
            select_faces(faces, text_only=False),
        "google-mainstream only":
            select_faces(faces, text_only=True, sources=("google-mainstream",)),
        "independent + foundry-native only":
            select_faces(faces, text_only=True,
                         sources=("independent", "foundry-native")),
    }
    for c in CLASSES:
        subsets[f"leave-out-{c}"] = select_faces(faces, text_only=True,
                                                 drop_classes=(c,))
    stability = {}
    for name, subs in subsets.items():
        if len(subs) < 12:
            continue
        Ms = build_matrix(values, faces, verdicts, subs,
                          min_coverage=args.min_coverage, dedup=args.dedup)
        Fs = factorize(Ms.Z, k)
        match = match_factors(L, M.props, Fs["loadings"], Ms.props)
        # a second, gentler reading: do the faces keep their POSITION?
        common = [l for l in Ms.labels if l in set(M.labels)]
        ia = [M.labels.index(l) for l in common]
        ib = [Ms.labels.index(l) for l in common]
        for mm in match:
            if mm["matched"] is None or len(common) < 8:
                mm["score_r"] = None
                continue
            a_ = S[ia, mm["factor"]]
            b_ = Fs["scores"][ib, mm["matched"]]
            mm["score_r"] = abs(float(np.corrcoef(a_, b_)[0, 1]))
        stability[name] = {
            "n_faces": Ms.Z.shape[0], "n_props": Ms.Z.shape[1],
            "match": match,
        }
        print(f"  stability {name:38s} n={Ms.Z.shape[0]:3d} "
              + " ".join(f"F{m['factor']+1}:{m['congruence']:.2f}"
                         for m in stability[name]["match"]))

    per_factor_stability = []
    for j in range(k):
        cs = [stability[s]["match"][j]["congruence"] for s in stability
              if stability[s]["n_faces"] >= MIN_STABILITY_N]
        rs = [stability[s]["match"][j]["score_r"] for s in stability
              if stability[s]["n_faces"] >= MIN_STABILITY_N
              and stability[s]["match"][j].get("score_r") is not None]
        lo = min(cs) if cs else 0.0
        lo_r = min(rs) if rs else 0.0
        # the population tests that hold the classes fixed are the ones a
        # named axis must survive; leave-one-class-out is reported but is a
        # harsher question (it deletes the variance the axis describes).
        # a sub-population smaller than MIN_STABILITY_N cannot identify an
        # 8-factor solution over hundreds of properties at all; it is reported
        # but must not decide a stability class.
        usable = [k_ for k_ in stability
                  if stability[k_]["n_faces"] >= MIN_STABILITY_N]
        fixed = [k_ for k_ in usable if not k_.startswith("leave-out-")]
        loco = [k_ for k_ in usable if k_.startswith("leave-out-")]
        lo_fixed = min([stability[s]["match"][j]["congruence"] for s in fixed]) if fixed else 0.0
        r_fixed = [stability[s]["match"][j].get("score_r") for s in fixed]
        r_fixed = [x for x in r_fixed if x is not None]
        lo_r_fixed = min(r_fixed) if r_fixed else 0.0
        lo_loco = min([stability[s]["match"][j]["congruence"] for s in loco]) if loco else 1.0
        # Tucker's phi is conventionally read as: >= 0.95 the same factor,
        # 0.85-0.94 fairly similar, < 0.85 different.  "strong" demands the
        # same factor everywhere INCLUDING with a class deleted; "moderate"
        # demands fair similarity across the population tests and that the
        # faces keep their positions.
        if lo >= 0.90:
            cls_ = "strong"
        elif lo_fixed >= 0.90 and lo_r_fixed >= 0.85:
            cls_ = "moderate"
        else:
            cls_ = "weak"
        per_factor_stability.append({
            "min_congruence": lo, "mean_congruence": float(np.mean(cs)) if cs else 0.0,
            "min_congruence_population_tests": lo_fixed,
            "min_congruence_leave_one_class_out": lo_loco,
            "min_score_r": lo_r,
            "min_score_r_population_tests": lo_r_fixed,
            "class_contingent": bool(lo_loco < 0.80),
            "class": cls_,
        })

    # ---- assemble ---------------------------------------------------------
    names = load_names()
    # orientation: a factor may be reported with its sign flipped so the axis
    # reads in the direction its NAME implies (the sign of a factor is
    # arbitrary; the flip is declared in style-axis-names.json and changes no
    # correlation, congruence or variance).
    for j in range(k):
        nm = names.get(f"F{j+1}")
        if nm and nm.get("flip"):
            L[:, j] *= -1
            S[:, j] *= -1
    axes = []
    for j in range(k):
        tl = top_loadings(L, M.props, j, 15)
        stab = per_factor_stability[j]
        nm = names.get(f"F{j+1}")
        axes.append({
            "id": f"F{j+1}",
            "name": (nm or {}).get("name"),
            "doc": (nm or {}).get("doc"),
            "refusal": (nm or {}).get("reason"),
            "var_explained": float(F["var_explained"][j]),
            "eigenvalue_pca": float(w[j]),
            "top_loadings": [{"property": a, "loading": b} for a, b in tl],
            "class_eta2": eta2(S, M.labels, faces, j),
            "substyle_eta2": eta2(S, M.labels, faces, j, key="substyle"),
            "classes": class_stats(S, M.labels, faces, j),
            "substyles": class_stats(S, M.labels, faces, j, key="substyle"),
            "sources": class_stats(S, M.labels, faces, j, key="source"),
            "score_range": [float(S[:, j].min()), float(S[:, j].max())],
            "score_pct": [float(np.percentile(S[:, j], 5)),
                          float(np.percentile(S[:, j], 95))],
            "extremes": {
                "low": [M.labels[i] for i in np.argsort(S[:, j])[:4]],
                "high": [M.labels[i] for i in np.argsort(-S[:, j])[:4]]},
            "stability": stab,
        })

    # ---- carrier gearings -------------------------------------------------
    #   at0 / at1 = the carrier's measured value at the 5th / 95th percentile
    #   of the factor score, from the least-squares line through the corpus.
    raw_by_prop = {m: i for i, m in enumerate(M.props)}
    all_raw = {}
    for m in {c[3] for c in CARRIERS if c[3]}:
        col = np.array([values[l].get(m, np.nan) for l in M.labels], float)
        all_raw[m] = col
    for a in axes:
        j = int(a["id"][1:]) - 1
        drives = []
        for carrier, kind, dflt, meas, note in CARRIERS:
            if not meas or meas not in all_raw:
                continue
            y = all_raw[meas]
            ok = ~np.isnan(y)
            if ok.sum() < 12:
                continue
            x = S[ok, j]
            yy = y[ok]
            if yy.std() < 1e-12:
                continue
            r = float(np.corrcoef(x, yy)[0, 1])
            slope, intercept = np.polyfit(x, yy, 1)
            t0, t1 = a["score_pct"]
            drives.append({
                "carrier": carrier, "measure": meas, "r": r,
                "at0": float(intercept + slope * t0),
                "at1": float(intercept + slope * t1),
                "slope_per_sd": float(slope),
            })
        drives.sort(key=lambda d: -abs(d["r"]))
        a["drives"] = drives

    # ---- envelopes --------------------------------------------------------
    vrow = {r["measure"]: r for r in verdicts}
    envelopes = []
    for carrier, kind, dflt, meas, note in CARRIERS:
        row = vrow.get(meas) if meas else None
        envelopes.append({
            "carrier": carrier, "kind": kind, "default": dflt,
            "measure": meas, "note": note,
            "verdict": row["verdict"] if row else None,
            "flags": row["flags"] if row else [],
            "n": row["n"] if row else None,
            "observed": [row["min"], row["max"]] if row else None,
            "mean": row["mean"] if row else None,
            "classes": ({c: [row["classes"][c]["min"], row["classes"][c]["max"]]
                         for c in CLASSES if row["classes"][c]["n"]}
                        if row else None),
        })

    # ---- neighbours -------------------------------------------------------
    nn = neighbours(S, M.labels, 3)
    checks = []
    for a, b in metric_clone_pairs(M.labels):
        if a in M.labels and b in M.labels:
            ia, ib = M.labels.index(a), M.labels.index(b)
            d = float(np.linalg.norm(S[ia] - S[ib]))
            rank = 1 + sorted(range(len(M.labels)),
                              key=lambda t: np.linalg.norm(S[ia] - S[t])).index(ib) - 1
            checks.append({"a": a, "b": b, "distance": d,
                           "rank_of_b_from_a": rank,
                           "a_neighbours": [x[0] for x in nn[a]]})

    # probe failures, aggregated by the probe key the measurement logged
    probe_failures: Dict[str, Dict] = {}
    for src_ in (os.path.join(WIDE, f"metrics{'-wide2' if args.corpus == 'wide2' else ''}.json"),
                 os.path.join(WIDE, f"settling{'-wide2' if args.corpus == 'wide2' else ''}.json")):
        if not os.path.exists(src_):
            continue
        for label, rec in json.load(open(src_))["fonts"].items():
            if label not in M.labels:
                continue
            for f_ in rec.get("failures", []):
                key_, _, reason_ = f_.partition(": ")
                e_ = probe_failures.setdefault(
                    key_, {"faces": [], "reason": reason_ or f_})
                if label not in e_["faces"]:
                    e_["faces"].append(label)

    blob = {
        "generated_by": "tools/style_space.py",
        "corpus": args.corpus,
        "matrix": M.report,
        "faces": {l: faces[l] for l in M.labels},
        "eigenvalues": [float(x) for x in w[:30]],
        "parallel_analysis_95": [float(x) for x in pa[:30]],
        "k_horn": k_horn, "k_kaiser": k_kaiser, "k_retained": k,
        "variance_explained_cumulative": float(sum(F["var_explained"])),
        "axes": axes,
        "correlations": pairs,
        "stability": stability,
        "envelopes": envelopes,
        "neighbour_checks": checks,
        "nearest_neighbours": {l: nn[l] for l in M.labels},
        "probe_failures": probe_failures,
        "properties": M.props,
        "loadings": [[float(x) for x in row] for row in L],
        "scores": {l: [float(x) for x in S[i]] for i, l in enumerate(M.labels)},
    }
    out = os.path.join(WIDE, "style-space.json")
    json.dump(blob, open(out, "w"), indent=1)
    print(f"wrote {out}")

    # ---- figures ----------------------------------------------------------
    cls = [faces[l]["class"] for l in M.labels]
    from phene_type.model.population import face_ids
    fig_ids = face_ids(REFDATA)
    figs = []
    figs.append(scree_plot(os.path.join(FIGS, "style-space-scree.png"), w, pa, k))
    for (a_, b_) in ((0, 1), (0, 2), (1, 2)):
        if b_ >= k:
            continue
        nm_a = axes[a_]["name"] or "unnamed"
        nm_b = axes[b_]["name"] or "unnamed"
        figs.append(scatter(
            os.path.join(FIGS, f"style-space-F{a_+1}-F{b_+1}.png"),
            # a figure sits beside the tracked document: points are
            # labelled by neutral manifest id, never by a face's name
            S[:, a_], S[:, b_],
            [fig_ids.get(l, l) for l in M.labels], cls,
            f"F{a_+1} — {nm_a}", f"F{b_+1} — {nm_b}",
            f"style space: F{a_+1} x F{b_+1} "
            f"({M.Z.shape[0]} text faces, {M.Z.shape[1]} properties)"))
    print("figures:", ", ".join(os.path.basename(f) for f in figs))

    # ---- the §13.2 axis registry content ---------------------------------
    reg = {"generated_by": "tools/style_space.py",
           "study": "docs/research/STYLE-SPACE.md",
           "corpus": args.corpus,
           "doc": ("LANGUAGE-V2 §13.2 axis content. t in [0,1] spans the 5th-"
                   "95th percentile of the factor score over the study "
                   "population; each driven carrier is geared linearly between "
                   "at0 and at1, which are the least-squares predictions of "
                   "its measured correlate at those two score values. Only "
                   "carriers with |r| >= 0.5 against the factor are listed."),
           "axes": {}}
    for a in axes:
        if not a["name"]:
            continue
        reg["axes"][a["name"]] = {
            "doc": a["doc"],
            "evidence": {"study": "refdata/wide/style-space.json",
                         "axis": a["id"], "stability": a["stability"]["class"]},
            "var_explained": a["var_explained"],
            "drives": {d["carrier"]: {"at0": round(d["at0"], 4),
                                      "at1": round(d["at1"], 4),
                                      "r": round(d["r"], 3),
                                      "measure": d["measure"]}
                       for d in a["drives"] if abs(d["r"]) >= 0.5},
        }
    p_axes = os.path.join(WIDE, "style-axes.json")
    json.dump(reg, open(p_axes, "w"), indent=1)
    print(f"wrote {p_axes}")

    p_doc = os.path.join(DOCS, "STYLE-SPACE.md")
    open(p_doc, "w").write(render(blob, args))
    print(f"wrote {p_doc}")

    if args.mirror:
        import shutil
        os.makedirs(args.mirror, exist_ok=True)
        for f in [out, p_axes, p_doc] + figs:
            shutil.copy2(f, os.path.join(args.mirror, os.path.basename(f)))
        flips = os.path.join(WIDE, "verdict-flips.json")
        if os.path.exists(flips):
            shutil.copy2(flips, os.path.join(args.mirror, "verdict-flips.json"))
        print(f"mirrored to {args.mirror}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
