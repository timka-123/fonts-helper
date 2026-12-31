"""Outline geometry analysis.

Visual qualities such as "rounded", "pixel", "distressed" or "has serifs"
are not recorded in font metadata, so they are measured directly from the
glyph outlines. Everything here works on a small set of probe glyphs to keep
scanning fast.
"""

from __future__ import annotations

import math
import statistics as st
from dataclasses import dataclass, field

from fontTools.pens.basePen import DecomposingPen

# Glyphs used for shape statistics: a mix of straight stems, bowls, diagonals.
SHAPE_PROBES = "noHEOABMltesu"
# Glyphs that are a single plain vertical stroke in any normal design, so
# the expected ink pattern is unambiguous: a horizontal line crosses them
# exactly twice and a vertical line passes through one unbroken run. Extra
# crossings mean inner lines (inline/striped) and extra runs mean the stroke
# is interrupted (stencil/cut).
DETAIL_PROBES = "lIT1"
# A gap only counts as real at this fraction of the glyph's size; smaller
# ones are notches and overshoots. The inner line of an inline design is
# deliberately thin, while a stencil cut is wide, so the two directions use
# different bars.
MIN_GAP_ACROSS = 0.02
MIN_GAP_DOWN = 0.06

# Glyphs whose left stem meets the baseline (or descender) as a plain
# vertical: the serif test compares that foot's width to the stem's. Glyphs
# like 'r' or 'u' are excluded because an arm or bowl widens the measurement.
STEM_PROBES = "nhmkpl"

# Junction angles are measured as the *turn* between the arriving and
# leaving tangents: 0 degrees is a smooth join, 90 a right-angle corner,
# 180 a spike. A corner counts as sharp once it turns at least this much.
SHARP_TURN = 30.0
# Tolerance for calling a corner a right angle (degrees).
RIGHT_ANGLE_TOL = 12.0
# Tolerance for calling a segment axis-aligned (degrees).
AXIS_TOL = 2.0


@dataclass
class Segment:
    """One normalised outline segment."""

    kind: str  # "line" | "quad" | "cubic"
    points: list[tuple[float, float]]  # on-curve start, controls..., on-curve end

    @property
    def start(self) -> tuple[float, float]:
        return self.points[0]

    @property
    def end(self) -> tuple[float, float]:
        return self.points[-1]

    def tangent_out(self) -> tuple[float, float]:
        """Direction leaving the start point."""
        for p in self.points[1:]:
            if p != self.start:
                return (p[0] - self.start[0], p[1] - self.start[1])
        return (0.0, 0.0)

    def tangent_in(self) -> tuple[float, float]:
        """Direction arriving at the end point."""
        for p in reversed(self.points[:-1]):
            if p != self.end:
                return (self.end[0] - p[0], self.end[1] - p[1])
        return (0.0, 0.0)

    def flatten(self, steps: int = 10) -> list[tuple[float, float]]:
        """Approximate the segment as a polyline (excluding the start point)."""
        if self.kind == "line":
            return [self.end]
        out = []
        p = self.points
        for i in range(1, steps + 1):
            t = i / steps
            mt = 1 - t
            if self.kind == "quad":
                x = mt * mt * p[0][0] + 2 * mt * t * p[1][0] + t * t * p[2][0]
                y = mt * mt * p[0][1] + 2 * mt * t * p[1][1] + t * t * p[2][1]
            else:
                x = (
                    mt**3 * p[0][0]
                    + 3 * mt * mt * t * p[1][0]
                    + 3 * mt * t * t * p[2][0]
                    + t**3 * p[3][0]
                )
                y = (
                    mt**3 * p[0][1]
                    + 3 * mt * mt * t * p[1][1]
                    + 3 * mt * t * t * p[2][1]
                    + t**3 * p[3][1]
                )
            out.append((x, y))
        return out


class SegmentPen(DecomposingPen):
    """Collects glyph outlines as normalised :class:`Segment` contours.

    Quadratic TrueType curves are expanded with their implied on-curve
    midpoints so that corner detection sees the real control structure.
    Composite glyphs are decomposed so accented and built-up glyphs measure
    the same as simple ones.
    """

    skipMissingComponents = True

    def __init__(self, glyphSet=None):
        DecomposingPen.__init__(self, glyphSet or {})
        self.contours: list[list[Segment]] = []
        self._cur: list[Segment] = []
        self._start: tuple[float, float] | None = None
        self._pos: tuple[float, float] | None = None

    # -- pen protocol ---------------------------------------------------
    def moveTo(self, pt):
        self._flushContour()
        self._start = self._pos = tuple(pt)

    def lineTo(self, pt):
        pt = tuple(pt)
        if self._pos is not None and pt != self._pos:
            self._cur.append(Segment("line", [self._pos, pt]))
        self._pos = pt

    def curveTo(self, *points):
        points = [tuple(p) for p in points]
        if self._pos is None:
            self._pos = points[-1]
            return
        # Cubics may arrive with more than two controls (superbeziers); the
        # common case is exactly two.
        if len(points) == 3:
            self._cur.append(Segment("cubic", [self._pos, *points]))
        elif len(points) == 2:
            self._cur.append(Segment("quad", [self._pos, points[0], points[1]]))
        else:
            self._cur.append(Segment("line", [self._pos, points[-1]]))
        self._pos = points[-1]

    def qCurveTo(self, *points):
        points = [tuple(p) if p is not None else None for p in points]
        if points and points[-1] is None:
            # A contour made entirely of off-curve points: start at the
            # midpoint between the last and first control.
            ctrls = [p for p in points if p is not None]
            if not ctrls:
                return
            implied = _mid(ctrls[-1], ctrls[0])
            self._start = self._pos = implied
            points = [*ctrls, implied]
        if self._pos is None:
            self._pos = points[-1]
            return
        ctrls = [p for p in points[:-1] if p is not None]
        on_last = points[-1]
        for i, ctrl in enumerate(ctrls):
            end = _mid(ctrl, ctrls[i + 1]) if i + 1 < len(ctrls) else on_last
            self._cur.append(Segment("quad", [self._pos, ctrl, end]))
            self._pos = end

    def closePath(self):
        if self._cur and self._start and self._pos != self._start:
            self._cur.append(Segment("line", [self._pos, self._start]))
        self._flushContour(closed=True)

    def endPath(self):
        self._flushContour()

    # -- internals ------------------------------------------------------
    def _flushContour(self, closed: bool = False):
        if self._cur:
            self.contours.append(self._cur)
        self._cur = []
        self._pos = self._start = None


def _mid(a, b):
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def _turn_angle(v1, v2) -> float | None:
    """Turn in degrees from an arriving tangent to a leaving tangent.

    0 means the outline continues smoothly, 90 is a right-angle corner and
    180 a reversal.
    """
    n1 = math.hypot(*v1)
    n2 = math.hypot(*v2)
    if n1 == 0 or n2 == 0:
        return None
    cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cos))


@dataclass
class ShapeMetrics:
    """Aggregate outline statistics across the probe glyphs."""

    glyphs_measured: int = 0
    contours_per_glyph: float = 0.0
    points_per_glyph: float = 0.0
    curve_ratio: float = 0.0          # share of segments that are curves
    sharp_corner_ratio: float = 0.0   # share of junctions turning >= SHARP_TURN
    right_angle_ratio: float = 0.0    # share of corners at ~90 degrees
    axis_aligned_ratio: float = 0.0   # share of straight segments on an axis
    stroke_crossings: float = 1.0     # ink runs across a plain stroke (1 = solid)
    stem_flare: float | None = None   # foot width / stem width on 'n'-likes
    stem_runs: float = 1.0            # disjoint ink spans down a stem (cuts)
    grid_quantum: int = 0             # coordinate grid step, if quantized
    units_per_em: int = 1000
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "glyphs_measured": self.glyphs_measured,
            "contours_per_glyph": round(self.contours_per_glyph, 2),
            "points_per_glyph": round(self.points_per_glyph, 1),
            "curve_ratio": round(self.curve_ratio, 3),
            "sharp_corner_ratio": round(self.sharp_corner_ratio, 3),
            "right_angle_ratio": round(self.right_angle_ratio, 3),
            "axis_aligned_ratio": round(self.axis_aligned_ratio, 3),
            "stroke_crossings": round(self.stroke_crossings, 1),
            "stem_flare": None if self.stem_flare is None else round(self.stem_flare, 2),
            "stem_runs": round(self.stem_runs, 2),
            "grid_quantum": self.grid_quantum,
            "units_per_em": self.units_per_em,
        }


def _crossings(polys: list[list[tuple[float, float]]], y: float) -> list[float]:
    xs = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % n]
            if y0 == y1:
                continue
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
    return sorted(xs)


def _gcd_quantum(values: list[float], upem: int) -> int:
    """Detect a coordinate grid step, as pixel fonts sit on a coarse grid."""
    ints = [int(round(v)) for v in values if abs(v - round(v)) < 1e-6]
    if len(ints) < 8:
        return 0
    g = 0
    for v in ints:
        g = math.gcd(g, abs(v))
        if g == 1:
            return 0
    # Only meaningful if the step is a sizeable fraction of the em.
    return g if g >= max(2, upem // 64) else 0


def measure(glyph_set, cmap: dict[int, str], upem: int = 1000) -> ShapeMetrics:
    """Measure outline statistics for a font's probe glyphs."""
    m = ShapeMetrics(units_per_em=upem or 1000)

    contours_n: list[int] = []
    points_n: list[int] = []
    seg_total = seg_curve = 0
    corners_total = corners_sharp = corners_right = 0
    lines_total = lines_axis = 0
    coords: list[float] = []

    for ch in SHAPE_PROBES:
        gname = cmap.get(ord(ch))
        if not gname or gname not in glyph_set:
            continue
        pen = SegmentPen(glyph_set)
        try:
            glyph_set[gname].draw(pen)
        except Exception:
            continue
        if not pen.contours:
            continue

        m.glyphs_measured += 1
        contours_n.append(len(pen.contours))
        pts = 0

        polys: list[list[tuple[float, float]]] = []
        for contour in pen.contours:
            pts += len(contour)
            poly = [contour[0].start]
            for seg in contour:
                poly.extend(seg.flatten())
            polys.append(poly)
            coords.extend(p[0] for p in poly[:40])
            coords.extend(p[1] for p in poly[:40])

            for i, seg in enumerate(contour):
                seg_total += 1
                if seg.kind == "line":
                    lines_total += 1
                    dx = seg.end[0] - seg.start[0]
                    dy = seg.end[1] - seg.start[1]
                    ang = math.degrees(math.atan2(abs(dy), abs(dx)))
                    if ang <= AXIS_TOL or ang >= 90 - AXIS_TOL:
                        lines_axis += 1
                else:
                    seg_curve += 1
                # Corner at the junction with the next segment.
                nxt = contour[(i + 1) % len(contour)]
                turn = _turn_angle(seg.tangent_in(), nxt.tangent_out())
                if turn is not None:
                    corners_total += 1
                    if turn >= SHARP_TURN:
                        corners_sharp += 1
                    if abs(turn - 90.0) <= RIGHT_ANGLE_TOL:
                        corners_right += 1

        points_n.append(pts)

    if not m.glyphs_measured:
        return m

    m.contours_per_glyph = st.mean(contours_n) if contours_n else 0.0
    m.points_per_glyph = st.mean(points_n) if points_n else 0.0
    m.curve_ratio = seg_curve / seg_total if seg_total else 0.0
    m.sharp_corner_ratio = corners_sharp / corners_total if corners_total else 0.0
    m.right_angle_ratio = corners_right / corners_total if corners_total else 0.0
    m.axis_aligned_ratio = lines_axis / lines_total if lines_total else 0.0
    m.grid_quantum = _gcd_quantum(coords, m.units_per_em)
    m.stem_flare = _stem_profile(glyph_set, cmap)
    m.stroke_crossings, m.stem_runs = _detail_profile(glyph_set, cmap)
    return m


def _outline_polys(glyph_set, cmap, ch: str):
    """Flattened contours for one character, or None if unavailable."""
    gname = cmap.get(ord(ch))
    if not gname or gname not in glyph_set:
        return None
    pen = SegmentPen(glyph_set)
    try:
        glyph_set[gname].draw(pen)
    except Exception:
        return None
    if not pen.contours:
        return None
    polys = []
    for contour in pen.contours:
        poly = [contour[0].start]
        for seg in contour:
            poly.extend(seg.flatten())
        polys.append(poly)
    return polys


def _stem_profile(glyph_set, cmap) -> float | None:
    """Serif test: the left stem's foot width divided by its stem width.

    Serifs flare out where the stem meets the baseline; a plain stem stays
    the same width, giving a ratio near 1.
    """
    flares: list[float] = []
    for ch in STEM_PROBES:
        polys = _outline_polys(glyph_set, cmap, ch)
        if not polys:
            continue
        ys = [p[1] for poly in polys for p in poly]
        lo, hi = min(ys), max(ys)
        h = hi - lo
        if h <= 0:
            continue
        polys = _shear(polys, _stroke_slope(polys, lo, h))

        def left_stem(frac: float) -> float | None:
            xs = _crossings(polys, lo + h * frac)
            return (xs[1] - xs[0]) if len(xs) >= 2 and xs[1] > xs[0] else None

        mids = [v for v in (left_stem(f) for f in (0.35, 0.45, 0.55)) if v]
        foots = [v for v in (left_stem(f) for f in (0.01, 0.03, 0.06)) if v]
        if not mids or not foots:
            continue
        stem = st.median(mids)
        if stem > 0:
            flares.append(max(foots) / stem)
    return st.median(flares) if flares else None


def _ink_runs(positions: list[float], extent: float, min_gap: float) -> int:
    """Count separate runs of ink along a scanline.

    *positions* are the sorted crossings of the line with the outline, so
    ink lies between consecutive pairs. A gap shorter than *min_gap* of
    *extent* is treated as a notch in the outline rather than a real break,
    which keeps ordinary tails and overshoots from reading as cuts.
    """
    if len(positions) < 2:
        return 0
    spans = [
        (positions[i], positions[i + 1])
        for i in range(0, len(positions) - 1, 2)
    ]
    if not spans:
        return 0
    runs = 1
    for prev, nxt in zip(spans, spans[1:]):
        if (nxt[0] - prev[1]) >= extent * min_gap:
            runs += 1
    return runs


def _shear(polys, slope: float):
    """Shear contours so a slanted stroke stands upright."""
    if abs(slope) < 1e-6:
        return polys
    return [[(x - slope * y, y) for x, y in poly] for poly in polys]


def _stroke_slope(polys, lo: float, h: float) -> float:
    """Estimate a stroke's slant as dx/dy from its centre at two heights."""
    samples = []
    for frac in (0.25, 0.5, 0.75):
        xs = _crossings(polys, lo + h * frac)
        if len(xs) >= 2:
            samples.append((lo + h * frac, (xs[0] + xs[1]) / 2.0))
    if len(samples) < 2:
        return 0.0
    (y0, x0), (y1, x1) = samples[0], samples[-1]
    if y1 == y0:
        return 0.0
    return (x1 - x0) / (y1 - y0)


def _detail_profile(glyph_set, cmap) -> tuple[float, float]:
    """Inline/stripe and cut/stencil tests on a plain single-stroke glyph.

    Returns (across, down). A solid stroke gives (1, 1): one run of ink
    across it and one run along it. Inner lines split it across and gaps
    split it along. The stroke is deslanted first, so italics are measured
    the same as upright faces.
    """
    for ch in DETAIL_PROBES:
        polys = _outline_polys(glyph_set, cmap, ch)
        if not polys:
            continue
        ys = [p[1] for poly in polys for p in poly]
        lo, hi = min(ys), max(ys)
        h = hi - lo
        if h <= 0:
            continue

        polys = _shear(polys, _stroke_slope(polys, lo, h))
        xs_all = [p[0] for poly in polys for p in poly]
        w = max(xs_all) - min(xs_all)
        if w <= 0:
            continue

        across: list[int] = []
        down: list[int] = []
        for frac in (0.25, 0.4, 0.5, 0.6, 0.75):
            xs = _crossings(polys, lo + h * frac)
            if len(xs) < 2:
                continue
            across.append(_ink_runs(xs, w, MIN_GAP_ACROSS))
            # Probe along the middle of the first run of ink, which is the
            # stroke itself rather than any inner detail.
            runs = _ink_runs(
                _crossings_vertical(polys, (xs[0] + xs[1]) / 2.0), h, MIN_GAP_DOWN
            )
            if runs:
                down.append(runs)
        if not across:
            continue
        return (
            float(st.median(across)),
            float(st.median(down)) if down else 1.0,
        )
    return 1.0, 1.0


def _crossings_vertical(polys: list[list[tuple[float, float]]], x: float) -> list[float]:
    """Y positions where a vertical line at *x* crosses the outline."""
    ys = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % n]
            if x0 == x1:
                continue
            if (x0 <= x < x1) or (x1 <= x < x0):
                ys.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return sorted(ys)
