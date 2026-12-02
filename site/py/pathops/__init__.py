"""A pure-Python ``pathops`` for the web playground, where skia-pathops is absent.

This is a port of the parts of skia-pathops 0.9.2 that phene-type uses (only
``phene_type.hygiene`` imports ``pathops``).  Pyodide does not ship
skia-pathops, so the playground puts this directory on ``sys.path`` and the
unmodified engine imports it instead.

The boolean operations themselves are not reimplemented.  They are Skia's,
reached through a *backend* with five raw calls -- ``simplify``, ``op``,
``bounds``, ``contains_all`` and ``contains_each`` -- that take and return
flat verb and point lists:

* in the browser, ``_CanvasKitBackend``: CanvasKit (Skia compiled to
  WebAssembly) through the JavaScript helpers ``site/worker.js`` installs as
  ``globalThis.skop``;
* natively, for the test that guards this port, any object with the same five
  methods, installed with ``_set_backend`` (``tests/test_site.py`` passes one
  over real skia-pathops' raw operations).

Everything skia-pathops layers on top of Skia's raw result is ported from its
``_pathops.pyx`` and ``operations.py``: the pen protocol, the ``segments``
iterator (closing-line elision, implied-on-curve quadratic joining),
``winding_from_even_odd`` (``fix_winding``), ``restore_starting_points``
(``keep_starting_points``), contour reversal and the area formula.  Points are
stored rounded to float32, as SkScalar stores them.

Surface implemented: Path (getPen, draw, segments, firstPoints, contours,
contains, simplify, moveTo/lineTo/quadTo/cubicTo/close), PathPen, PathOp,
FillType, PathVerb, PathOpsError, UnsupportedVerbError, op, simplify, union,
intersection, difference, xor, reverse_difference.  Conic verbs are not
supported, and nothing in the engine produces one.  One addition is not
skia-pathops': ``Path.contains_each``, many points in one backend call.

Derived from skia-pathops (https://github.com/fonttools/skia-pathops), which
is distributed under the following licence:

    Copyright (c) 2011 Google Inc. All rights reserved.

    Redistribution and use in source and binary forms, with or without
    modification, are permitted provided that the following conditions are
    met:

       * Redistributions of source code must retain the above copyright
    notice, this list of conditions and the following disclaimer.
       * Redistributions in binary form must reproduce the above
    copyright notice, this list of conditions and the following disclaimer
    in the documentation and/or other materials provided with the
    distribution.
       * Neither the name of Google Inc. nor the names of its
    contributors may be used to endorse or promote products derived from
    this software without specific prior written permission.

    THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
    "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
    LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
    A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
    OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
    SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
    LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
    DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
    THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
    (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
    OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

The modifications -- the translation from Cython and C++ to Python and the
backend seam -- are part of phene-type and licensed under Apache-2.0.
"""
from __future__ import annotations

import enum
import struct
from math import fabs

__shim__ = True

MOVE, LINE, QUAD, CONIC, CUBIC, CLOSE = 0, 1, 2, 3, 4, 5
_NPTS = (1, 1, 2, 2, 3, 0)
_NEARLY_ZERO = 1.0 / (1 << 12)          # SK_ScalarNearlyZero
_NEARLY_ZERO_SQD = _NEARLY_ZERO * _NEARLY_ZERO


class PathOpsError(Exception):
    pass


class UnsupportedVerbError(PathOpsError):
    pass


class OpenPathError(PathOpsError):
    pass


class NumberOfPointsError(PathOpsError):
    pass


class PathOp(enum.IntEnum):
    DIFFERENCE = 0
    INTERSECTION = 1
    UNION = 2
    XOR = 3
    REVERSE_DIFFERENCE = 4


class FillType(enum.IntEnum):
    WINDING = 0
    EVEN_ODD = 1
    INVERSE_WINDING = 2
    INVERSE_EVEN_ODD = 3


class PathVerb(enum.IntEnum):
    MOVE = 0
    LINE = 1
    QUAD = 2
    CONIC = 3
    CUBIC = 4
    CLOSE = 5


_F2 = struct.Struct("<2f")


def _f32pt(x, y):
    return _F2.unpack(_F2.pack(x, y))


_F1 = struct.Struct("<f")


def _f32(x):
    return _F1.unpack(_F1.pack(x))[0]


def _can_normalize(dx, dy):
    return (dx * dx + dy * dy) > _NEARLY_ZERO_SQD


def _almost_equal(p1, p2):
    return not _can_normalize(p1[0] - p2[0], p1[1] - p2[1])


def _is_middle(p1, p2, p3):
    midx = _f32(p1[0] + p3[0]) / 2.0
    midy = _f32(p1[1] + p3[1]) / 2.0
    return not _can_normalize(p2[0] - midx, p2[1] - midy)


def _collinear(p1, p2, p3):
    return fabs(p1[0] * (p2[1] - p3[1]) + p2[0] * (p3[1] - p1[1])
                + p3[0] * (p1[1] - p2[1])) <= 2 * _NEARLY_ZERO


# ---------------------------------------------------------------------------
# backend
# ---------------------------------------------------------------------------

_backend = None


def _set_backend(backend):
    """Install the object that performs the raw Skia operations.

    ``None`` restores the default, CanvasKit through ``globalThis.skop``.
    """
    global _backend
    _backend = backend


def _get_backend():
    global _backend
    if _backend is None:
        _backend = _CanvasKitBackend()
    return _backend


def _encode(v, p):
    out = []
    pi = 0
    for verb in v:
        out.append(verb)
        for _ in range(_NPTS[verb]):
            out.extend(p[pi])
            pi += 1
        if verb == CONIC:
            raise UnsupportedVerbError("CONIC")
    return out


def _decode(cmds):
    v, p = [], []
    i, n = 0, len(cmds)
    while i < n:
        verb = int(cmds[i])
        i += 1
        if verb == CONIC:
            raise UnsupportedVerbError("CONIC")
        v.append(verb)
        for _ in range(_NPTS[verb]):
            p.append((float(cmds[i]), float(cmds[i + 1])))
            i += 2
    return v, p


class _CanvasKitBackend:
    """Skia via CanvasKit, through the JS helpers installed as ``globalThis.skop``.

    Each helper takes and returns CanvasKit's flat command arrays
    (``[verb, x, y, ...]``); a failed operation comes back as ``null``.
    """

    def __init__(self):
        from js import skop  # raises ImportError outside Pyodide
        from pyodide.ffi import to_js
        self._skop = skop
        self._to_js = to_js

    def _unpack(self, res):
        if res is None:
            return None
        cmds, fill = res[0], int(res[1])
        return (*_decode(cmds.to_py().tolist()), fill)

    def simplify(self, v, p, fill):
        return self._unpack(self._skop.simplify(self._to_js(_encode(v, p)), fill))

    def op(self, v1, p1, f1, v2, p2, f2, operator):
        return self._unpack(self._skop.op(self._to_js(_encode(v1, p1)), f1,
                                          self._to_js(_encode(v2, p2)), f2,
                                          int(operator)))

    def bounds(self, v, p):
        r = self._skop.bounds(self._to_js(_encode(v, p)))
        return None if r is None else tuple(r.to_py().tolist())

    def contains_all(self, v, p, fill, pts):
        flat = [c for pt in pts for c in pt]
        return bool(self._skop.containsAll(self._to_js(_encode(v, p)), fill,
                                           self._to_js(flat)))

    def contains_each(self, v, p, fill, pts):
        flat = [c for pt in pts for c in pt]
        return [bool(x) for x in self._skop.containsEach(
            self._to_js(_encode(v, p)), fill, self._to_js(flat)).to_py()]


# ---------------------------------------------------------------------------
# Path
# ---------------------------------------------------------------------------

_END_PATH = ("endPath", ())
_CLOSE_PATH = ("closePath", ())


class Path:
    __slots__ = ("_v", "_p", "fillType", "_bounds")

    def __init__(self, other=None, fillType=None):
        self._v = []
        self._p = []
        self.fillType = FillType.WINDING
        self._bounds = None
        if other is not None:
            if isinstance(other, Path):
                self._v = list(other._v)
                self._p = list(other._p)
                self.fillType = other.fillType
            else:
                other.draw(self.getPen())
        if fillType is not None:
            self.fillType = FillType(fillType)

    @classmethod
    def _raw(cls, v, p, fill):
        self = cls.__new__(cls)
        self._v, self._p, self.fillType, self._bounds = v, p, FillType(fill), None
        return self

    # -- builder (SkPathBuilder semantics: inject a moveTo after a close) --
    def _ensure_move(self):
        if not self._v or self._v[-1] == CLOSE:
            last = (0.0, 0.0)
            for i in range(len(self._v) - 1, -1, -1):
                if self._v[i] == MOVE:
                    last = self._p[sum(_NPTS[x] for x in self._v[:i])]
                    break
            self._v.append(MOVE)
            self._p.append(last)

    def moveTo(self, x, y):
        self._v.append(MOVE)
        self._p.append(_f32pt(x, y))

    def lineTo(self, x, y):
        self._ensure_move()
        self._v.append(LINE)
        self._p.append(_f32pt(x, y))

    def quadTo(self, x1, y1, x2, y2):
        self._ensure_move()
        self._v.append(QUAD)
        self._p += [_f32pt(x1, y1), _f32pt(x2, y2)]

    def cubicTo(self, x1, y1, x2, y2, x3, y3):
        self._ensure_move()
        self._v.append(CUBIC)
        self._p += [_f32pt(x1, y1), _f32pt(x2, y2), _f32pt(x3, y3)]

    def close(self):
        if self._v and self._v[-1] != CLOSE:
            self._v.append(CLOSE)

    def getPen(self, glyphSet=None, allow_open_paths=True):
        return PathPen(self, allow_open_paths=allow_open_paths)

    def __len__(self):
        return sum(1 for verb in self._v if verb == MOVE) if self._v else 0

    def __iter__(self):
        pi = 0
        for verb in self._v:
            n = _NPTS[verb]
            yield PathVerb(verb), tuple(self._p[pi:pi + n])
            pi += n

    def draw(self, pen):
        for method, pts in self.segments:
            getattr(pen, method)(*pts)

    @property
    def firstPoints(self):
        out, pi = [], 0
        for verb in self._v:
            if verb == MOVE:
                out.append(self._p[pi])
            pi += _NPTS[verb]
        return out

    @property
    def contours(self):
        out = []
        tv, tp = [], []
        pi = 0
        for verb in self._v:
            n = _NPTS[verb]
            if verb == MOVE:
                if tv:
                    out.append(Path._raw(tv, tp, self.fillType))
                    tv, tp = [], []
                tv.append(MOVE)
                tp.append(self._p[pi])
            elif verb == CLOSE:
                tv.append(CLOSE)
                out.append(Path._raw(tv, tp, self.fillType))
                tv, tp = [], []
            else:
                tv.append(verb)
                tp += self._p[pi:pi + n]
            pi += n
        if tv:
            out.append(Path._raw(tv, tp, self.fillType))
        return out

    @property
    def segments(self):
        raw = _segment_pen_iter(self._v, self._p)
        result = []
        it = [None] + raw + [None]
        for k in range(1, len(it) - 1):
            previous, current, next_ = it[k - 1], it[k], it[k + 1]
            if (previous is not None and previous[0] == "moveTo"
                    and current[0] == "qCurveTo" and next_ is not None
                    and next_[0] == "closePath"
                    and previous[1][0] == current[1][-1]):
                q = current[1]
                if _is_middle(q[-2], q[-1], q[0]):
                    del result[-1]
                    result.append((current[0], current[1][:-1] + (None,)))
                    continue
            result.append(current)
        return result

    def simplify(self, fix_winding=True, keep_starting_points=True, clockwise=False):
        first_points = self.firstPoints if keep_starting_points else None
        res = _get_backend().simplify(self._v, self._p, int(self.fillType))
        if res is None:
            raise PathOpsError("simplify operation did not succeed")
        self._v, self._p, fill = res
        self.fillType = FillType(fill)
        self._bounds = None
        if fix_winding:
            winding_from_even_odd(self, clockwise)
        if keep_starting_points:
            restore_starting_points(self, first_points)

    def contains(self, point):
        """Whether ``point`` is inside the path by its fill rule
        (``SkPath::contains``); a point outside the tight bounds of a
        non-inverse fill is not, and costs no backend call."""
        x, y = _f32pt(*point)
        if self.fillType in (FillType.WINDING, FillType.EVEN_ODD):
            box = self._tight_bounds()
            if box is None or not (box[0] <= x <= box[2] and box[1] <= y <= box[3]):
                return False
        return _get_backend().contains_all(self._v, self._p, int(self.fillType),
                                           [(x, y)])

    def contains_each(self, points):
        """:meth:`contains` at every point of ``points``, in one backend call.

        Not part of skia-pathops: ``phene_type.hygiene`` asks for it where the
        module offers it, and otherwise asks skia-pathops one point at a
        time, so the engine reads the same answers either way."""
        pts = [_f32pt(*point) for point in points]
        if not pts:
            return []
        return _get_backend().contains_each(self._v, self._p,
                                            int(self.fillType), pts)

    def _tight_bounds(self):
        if self._bounds is None:
            self._bounds = (_get_backend().bounds(self._v, self._p)
                            if self._p else False)
        return self._bounds or None


def _segment_pen_iter(v, p):
    out = []
    n = len(v)
    idx = pi = 0
    move = (0.0, 0.0)
    closed = True
    while True:
        if idx >= n:
            if not closed:
                out.append(_END_PATH)
            break
        verb = v[idx]
        if verb == MOVE:
            if not closed:
                closed = True
                out.append(_END_PATH)
                continue                      # re-read this moveTo
            move = p[pi]
            closed = False
            out.append(("moveTo", (move,)))
            pi += 1
        elif verb == CLOSE:
            closed = True
            out.append(_CLOSE_PATH)
        elif verb == LINE:
            next_close = idx + 1 < n and v[idx + 1] == CLOSE
            if next_close and _almost_equal(p[pi], move):
                out.append(("lineTo", (move,)))
            else:
                out.append(("lineTo", (p[pi],)))
            pi += 1
        elif verb == QUAD:
            points = []
            vi, pj = idx, pi
            while True:
                points.append(p[pj])
                nxt = vi + 1
                if nxt != n:
                    if v[nxt] == QUAD:
                        if _is_middle(p[pj], p[pj + 1], p[pj + 2]):
                            vi = nxt
                            pj += 2
                            continue
                    elif v[nxt] == CLOSE and _almost_equal(p[pj + 1], move):
                        points.append(move)
                        pj += 2
                        break
                points.append(p[pj + 1])
                pj += 2
                break
            idx, pi = vi, pj
            out.append(("qCurveTo", tuple(points)))
        elif verb == CUBIC:
            next_close = idx + 1 < n and v[idx + 1] == CLOSE
            if next_close and _almost_equal(p[pi + 2], move):
                out.append(("curveTo", (p[pi], p[pi + 1], move)))
            else:
                out.append(("curveTo", (p[pi], p[pi + 1], p[pi + 2])))
            pi += 3
        else:
            raise UnsupportedVerbError(PathVerb(verb).name)
        idx += 1
    return out


class PathPen:
    def __init__(self, path, glyphSet=None, allow_open_paths=True):
        self.path = path
        self.allow_open_paths = allow_open_paths

    def moveTo(self, pt):
        self.path.moveTo(pt[0], pt[1])

    def lineTo(self, pt):
        self.path.lineTo(pt[0], pt[1])

    def curveTo(self, *points):
        k = len(points) - 1
        if k == 2:
            (a, b), (c, d), (e, f) = points
            self.path.cubicTo(a, b, c, d, e, f)
        elif k == 1:
            (a, b), (c, d) = points
            self.path.quadTo(a, b, c, d)
        elif k == 0:
            self.path.lineTo(points[0][0], points[0][1])
        else:
            raise NumberOfPointsError(
                "curveTo requires between 1 and 3 points; got %d" % len(points))

    def qCurveTo(self, *points):
        k = len(points) - 1
        if k > 0:
            oncurveless = points[-1] is None
            if oncurveless:
                x, y = points[-2]
                nx, ny = points[0]
                implied = (0.5 * (x + nx), 0.5 * (y + ny))
                self.moveTo(implied)
                points = points[:-1] + (implied,)
            for pt1, pt2 in _decompose_quadratic_segment(points):
                self.path.quadTo(pt1[0], pt1[1], pt2[0], pt2[1])
            if oncurveless:
                self.closePath()
        elif k == 0:
            self.lineTo(points[0])
        else:
            raise NumberOfPointsError("qCurveTo requires at least 1 point; got 0")

    def closePath(self):
        self.path.close()

    def endPath(self):
        if not self.allow_open_paths:
            raise OpenPathError()


def _decompose_quadratic_segment(points):
    out = []
    n = len(points) - 1
    for i in range(n - 1):
        x, y = _f32pt(*points[i])
        nx, ny = _f32pt(*points[i + 1])
        out.append((points[i], (0.5 * _f32(x + nx), 0.5 * _f32(y + ny))))
    out.append((points[-2], points[-1]))
    return out


# ---------------------------------------------------------------------------
# skia-pathops' post-processing, ported
# ---------------------------------------------------------------------------

def _area(path):
    value = 0.0
    p0 = start = (0.0, 0.0)
    need_close = False
    pi = 0
    p = path._p
    for verb in path._v:
        if verb == MOVE:
            if need_close:
                value -= (start[0] - p0[0]) * (start[1] + p0[1]) * .5
            p0 = start = p[pi]
            need_close = True
        elif verb == LINE:
            x0, y0 = p0
            x1, y1 = p[pi]
            value -= (x1 - x0) * (y1 + y0) * .5
            p0 = p[pi]
        elif verb == QUAD:
            x0, y0 = p0
            x1, y1 = p[pi][0] - x0, p[pi][1] - y0
            x2, y2 = p[pi + 1][0] - x0, p[pi + 1][1] - y0
            value -= (x2 * y1 - x1 * y2) / 3
            value -= (p[pi + 1][0] - x0) * (p[pi + 1][1] + y0) * .5
            p0 = p[pi + 1]
        elif verb == CUBIC:
            x0, y0 = p0
            x1, y1 = p[pi][0] - x0, p[pi][1] - y0
            x2, y2 = p[pi + 1][0] - x0, p[pi + 1][1] - y0
            x3, y3 = p[pi + 2][0] - x0, p[pi + 2][1] - y0
            value -= (x1 * (-y2 - y3) + x2 * (y1 - 2 * y3)
                      + x3 * (y1 + 2 * y2)) * 0.15
            value -= (p[pi + 2][0] - x0) * (p[pi + 2][1] + y0) * .5
            p0 = p[pi + 2]
        elif verb == CLOSE:
            value -= (start[0] - p0[0]) * (start[1] + p0[1]) * .5
            p0 = start = (0.0, 0.0)
            need_close = False
        else:
            raise UnsupportedVerbError("CONIC")
        pi += _NPTS[verb]
    if need_close:
        value -= (start[0] - p0[0]) * (start[1] + p0[1]) * .5
    return value


def _reverse_contour(path):
    v, p = path._v, path._p
    if not p:
        return
    tv, tp = [MOVE], [p[-1]]
    vi, pi = len(v) - 1, len(p) - 1
    closed = False
    while vi > 0:
        verb = v[vi]
        vi -= 1
        pi -= _NPTS[verb]
        if verb == MOVE:
            break
        elif verb == LINE:
            tv.append(LINE); tp.append(p[pi])
        elif verb == QUAD:
            tv.append(QUAD); tp += [p[pi + 1], p[pi]]
        elif verb == CUBIC:
            tv.append(CUBIC); tp += [p[pi + 2], p[pi + 1], p[pi]]
        elif verb == CLOSE:
            closed = True
        else:
            raise UnsupportedVerbError("CONIC")
    if closed:
        tv.append(CLOSE)
    path._v, path._p, path._bounds = tv, tp, None


def _intersects(a, b):
    L = max(a[0], b[0]); R = min(a[2], b[2])
    T = max(a[1], b[1]); B = min(a[3], b[3])
    return L < R and T < B


def _path_is_inside(self, other):
    r1, r2 = self._tight_bounds(), other._tight_bounds()
    if r1 is None or r2 is None or not _intersects(r1, r2):
        return False
    pts, pi = [], 0
    for verb in other._v:
        n = _NPTS[verb]
        if n:
            pts.append(other._p[pi + n - 1])
        pi += n
    return _get_backend().contains_all(self._v, self._p, int(self.fillType), pts)


def winding_from_even_odd(path, clockwise=False):
    inverse = not clockwise
    by_area = {}
    for contour in path.contours:
        by_area.setdefault(-fabs(_area(contour)), []).append(contour)
    contours = [c for _, group in sorted(by_area.items(), key=lambda kv: kv[0])
                for c in group]
    n = len(contours)
    nested = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            if _path_is_inside(contours[i], contours[j]):
                nested[j] += 1
    for i in range(n):
        c = contours[i]
        is_clockwise = _area(c) < 0.0
        is_even = not (nested[i] & 1)
        if inverse ^ is_clockwise ^ is_even:
            _reverse_contour(c)
    path._v = [x for c in contours for x in c._v]
    path._p = [x for c in contours for x in c._p]
    path.fillType = FillType.WINDING
    path._bounds = None
    return True


def _set_contour_start_point(path, x, y):
    v, p = path._v, path._p
    vc, pc = len(v), len(p)
    if not v:
        return False
    closed = False
    for verb in v[1:]:
        if verb == MOVE:
            raise ValueError("expected single contour")
        if verb == CLOSE:
            closed = True
    pt_index = verb_index = -1
    seen = 0
    target = (x, y)
    for i, verb in enumerate(v):
        n = _NPTS[verb]
        if n == 0:
            continue
        j = seen + n - 1
        if p[j] == target:
            pt_index, verb_index = j, i
            break
        seen += n
    if pt_index < 0 or pt_index == 0 or (not closed and pt_index != pc - 1):
        return False
    if not closed and pt_index == pc - 1:
        _reverse_contour(path)
        return True
    first_verb = v[verb_index]
    vi = (verb_index + 1) % vc
    first_pt = p[pt_index]
    pi = (pt_index + 1) % pc
    tv, tp = [MOVE], [first_pt]
    last = first_pt
    for _ in range(1, vc):
        verb = v[vi]
        n = _NPTS[verb]
        assert pi + n <= pc
        if verb == MOVE:
            if (_almost_equal(last, p[pi])
                    or (v[(vi + 1) % vc] == LINE
                        and _collinear(last, p[pi], p[(pi + 1) % pc]))):
                pass
            else:
                tv.append(LINE); tp.append(p[pi]); last = p[pi]
        elif verb == LINE:
            if v[(vi + 1) % vc] == CLOSE and _almost_equal(p[pi], p[(pi + 1) % pc]):
                pass
            else:
                tv.append(LINE); tp.append(p[pi]); last = p[pi]
        elif verb == QUAD:
            tv.append(QUAD); tp += [p[pi], p[pi + 1]]; last = p[pi + 1]
        elif verb == CUBIC:
            tv.append(CUBIC); tp += [p[pi], p[pi + 1], p[pi + 2]]; last = p[pi + 2]
        elif verb == CLOSE:
            pass
        else:
            raise UnsupportedVerbError("CONIC")
        vi = (vi + 1) % vc
        pi = (pi + n) % pc
    if first_verb == QUAD:
        tv.append(QUAD); tp += [p[pi], p[pi + 1]]
    elif first_verb == CUBIC:
        tv.append(CUBIC); tp += [p[pi], p[pi + 1], p[pi + 2]]
    tv.append(CLOSE)
    path._v, path._p, path._bounds = tv, tp, None
    return True


def restore_starting_points(path, points):
    if not points:
        return 0
    contours = path.contours
    m = len(points)
    modified = False
    for this in contours:
        for j in range(m):
            pt = points[j]
            if _set_contour_start_point(this, pt[0], pt[1]):
                modified = True
                del points[j]
                m -= 1
                break
    if not modified:
        return 0
    path._v = [x for c in contours for x in c._v]
    path._p = [x for c in contours for x in c._p]
    path._bounds = None
    return 1


# ---------------------------------------------------------------------------
# module-level operations (pathops/_pathops.pyx op/simplify, operations.py)
# ---------------------------------------------------------------------------

def op(one, two, operator, fix_winding=True, keep_starting_points=True,
       clockwise=False):
    first_points = (one.firstPoints + two.firstPoints) if keep_starting_points else None
    res = _get_backend().op(one._v, one._p, int(one.fillType),
                            two._v, two._p, int(two.fillType), int(operator))
    if res is None:
        raise PathOpsError("operation did not succeed")
    result = Path._raw(*res)
    if fix_winding:
        winding_from_even_odd(result, clockwise)
    if keep_starting_points:
        restore_starting_points(result, first_points)
    return result


def simplify(path, fix_winding=True, keep_starting_points=True, clockwise=False):
    result = Path(path)
    result.simplify(fix_winding=fix_winding,
                    keep_starting_points=keep_starting_points, clockwise=clockwise)
    return result


def _draw(contours):
    path = Path()
    pen = path.getPen()
    for contour in contours:
        contour.draw(pen)
    return path


def union(contours, outpen, fix_winding=True, keep_starting_points=True,
          clockwise=False):
    if not contours:
        return
    path = _draw(contours)
    path.simplify(fix_winding=fix_winding,
                  keep_starting_points=keep_starting_points, clockwise=clockwise)
    path.draw(outpen)


def _do(operator, subject_contours, clip_contours, outpen, fix_winding=True,
        keep_starting_points=True, clockwise=False):
    result = op(_draw(subject_contours), _draw(clip_contours), operator,
                fix_winding=fix_winding,
                keep_starting_points=keep_starting_points, clockwise=clockwise)
    result.draw(outpen)


def difference(s, c, outpen, **kw):
    _do(PathOp.DIFFERENCE, s, c, outpen, **kw)


def intersection(s, c, outpen, **kw):
    _do(PathOp.INTERSECTION, s, c, outpen, **kw)


def xor(s, c, outpen, **kw):
    _do(PathOp.XOR, s, c, outpen, **kw)


def reverse_difference(s, c, outpen, **kw):
    _do(PathOp.REVERSE_DIFFERENCE, s, c, outpen, **kw)
