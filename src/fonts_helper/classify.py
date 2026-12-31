"""Assign a category and style tags to a font family.

Three independent signal sources are combined, and every decision records
which source produced it so the UI can explain itself:

1. family-name tokens  - designers name fonts after their style, so this is
   the strongest single signal in practice;
2. OS/2 panose digits  - present in many fonts, but frequently zeroed or
   plainly wrong, so it never overrides a name token;
3. outline geometry    - the only source for visual qualities nobody records
   in metadata (rounded, pixel, distressed, cut, serifs).
"""

from __future__ import annotations

import re

from .model import Family
from .outlines import ShapeMetrics

# --- style tags (the visual criteria) --------------------------------------
# id -> (English label, Russian label, axis)
STYLE_TAGS: dict[str, tuple[str, str, str]] = {
    # Shape - "Стиль"
    "rounded": ("Rounded", "Округлый", "shape"),
    "square": ("Square", "Квадратный", "shape"),
    "pixel": ("Pixel", "Пиксельный", "shape"),
    "geometric": ("Geometric", "Геометрический", "shape"),
    "high-contrast": ("High contrast", "Контрастный", "shape"),
    # Serifs - "Засечки"
    "serifs": ("Has serifs", "С засечками", "serifs"),
    "no-serifs": ("No serifs", "Без засечек", "serifs"),
    "slab-serifs": ("Slab serifs", "Брусковые засечки", "serifs"),
    # Texture - "Потертости, штрихи, разрезы"
    "distressed": ("Distressed", "Потертый", "texture"),
    "striped": ("Striped / inline", "Штрихи", "texture"),
    "cut": ("Cut / stencil", "Разрезы", "texture"),
    "outlined": ("Outlined", "Контурный", "texture"),
    "shadowed": ("Shadowed", "С тенью", "texture"),
}

TAG_AXES = {
    "shape": ("Style", "Стиль"),
    "serifs": ("Serifs", "Засечки"),
    "texture": ("Texture", "Потертости, штрихи, разрезы"),
}

# --- name tokens -----------------------------------------------------------
# Matched against the family name lowercased with separators removed.
_CATEGORY_TOKENS: list[tuple[str, tuple[str, ...]]] = [
    # Checked in order; the first hit wins, so narrow sets come first.
    ("symbol", (
        "symbol", "icon", "emoji", "dingbat", "wingding", "webding",
        "awesome", "powerline", "braille", "ornament", "glyphs", "bats",
    )),
    ("mono", (
        "mono", "monospace", "console", "terminal", "typewriter", "courier",
        "code", "coding", "teletype", "cousine", "inconsolata", "iosevka",
    )),
    ("script", (
        "script", "handwrit", "hand writ", "handwritten", "brush", "calligr",
        "signature", "cursive", "chancery", "zapfino", "marker", "pen ",
        "written", "handdrawn", "hand drawn", "autograph", "lettering",
    )),
    ("slab", (
        "slab", "rockwell", "clarendon", "memphis", "serifa", "egyptienne",
        "courier new", "zilla", "bitter", "archivo slab",
    )),
    ("serif", (
        "serif", "roman", "times", "georgia", "garamond", "baskerville",
        "caslon", "didot", "bodoni", "minion", "mincho", "ming", "song",
        "sung", "batang", "myeongjo", "antiqua", "schoolbook", "palatino",
        "cambria", "charter", "utopia", "elzevir", "academy", "literaturn",
    )),
    ("sans", (
        "sans", "grotesk", "grotesque", "grotesq", "helvetica", "arial",
        "futura", "univers", "franklin", "akzidenz", "inter", "roboto",
        "gotham", "verdana", "tahoma", "calibri", "lato", "opensans",
        "nunito", "montserrat", "raleway", "mulish", "rubik", "manrope",
    )),
    ("display", (
        "display", "deco", "poster", "headline", "title", "fancy", "decor",
        "funky", "cartoon", "comic", "graffiti", "circus", "western",
        "horror", "halloween", "christmas", "balloon", "bubble",
    )),
]

# "Sans Serif" contains "serif": names are tested for sans before serif.
_SANS_FIRST = re.compile(r"sans[\s_-]*serif|sanserif", re.I)

_TAG_TOKENS: dict[str, tuple[str, ...]] = {
    "pixel": (
        "pixel", "bitmap", "8bit", "8 bit", "arcade", "nes ", "zx ",
        "minecraft", "pressstart", "press start", "dotmatrix", "dot matrix",
        "lcd", "screen", "retro game",
    ),
    "rounded": ("round", "rounded", "comfortaa", "quicksand", "varela", "baloo", "soft"),
    "square": ("square", "eurostile", "bankgothic", "bank gothic", "boxy", "rect"),
    "geometric": ("geometric", "geometr", "orbitron", "futura", "poppins", "jost"),
    "distressed": (
        "grunge", "distress", "rough", "worn", "dirty", "scratch", "crack",
        "destroy", "stamp", "stamper", "rust", "crush", "damaged", "eroded",
        "vintage", "weathered", "sketch", "chalk", "spray",
    ),
    "striped": (
        "inline", "stripe", "striped", "hatch", "lined", "pinstripe",
        "engrav", "groove",
    ),
    "cut": ("stencil", "cutout", "cut out", "sliced", "slice", "split", "broken", "papercut"),
    "outlined": ("outline", "outlined", "hollow", "contour"),
    "shadowed": ("shadow", "shadowed", "3d", "extrude", "relief", "embossed"),
    "slab-serifs": ("slab", "rockwell", "clarendon", "memphis", "serifa"),
    "high-contrast": ("didot", "bodoni", "fatface", "contrast"),
}

# --- geometry thresholds (calibrated against fonts of known style) --------
# Pixel fonts are axis-aligned rectangles on a coarse grid: unmistakable.
PIXEL_CURVE_MAX = 0.03
PIXEL_RIGHT_MIN = 0.80
PIXEL_AXIS_MIN = 0.90
# Rounded designs have almost no sharp corners but plenty of curve.
ROUNDED_SHARP_MAX = 0.22
ROUNDED_CURVE_MIN = 0.40
# Scripts also lack sharp corners, so rounded requires upright axis-aligned
# construction to tell it apart from handwriting.
ROUNDED_AXIS_MIN = 0.60
# Square designs are dominated by right angles with little curve.
SQUARE_RIGHT_MIN = 0.55
SQUARE_CURVE_MAX = 0.35
# Serif evidence: the stem foot flares well past the stem width. Below the
# lower bound the stem is flat, which is solid evidence of *no* serifs.
SERIF_FLARE_MIN = 1.90
SANS_FLARE_MAX = 1.25
# Distressed art has speckled contours or very dense, jagged outlines.
DISTRESS_CONTOURS_MIN = 5.0
DISTRESS_POINTS_MIN = 90.0
DISTRESS_SHARP_MIN = 0.25
# A plain stroke is one run of ink across; more means inner lines.
STRIPE_CROSSINGS_MIN = 2.0
# A solid stroke is one unbroken run of ink; more means it is interrupted.
CUT_RUNS_MIN = 2.0


def _normalise(name: str) -> str:
    """Lowercase a family name and collapse separators for token matching."""
    return re.sub(r"[_\-]+", " ", name.lower())


_token_cache: dict[str, re.Pattern[str]] = {}


def _token_re(token: str) -> re.Pattern[str]:
    """Match a token only at a word start, so "pen" misses "Open Sans"."""
    pat = _token_cache.get(token)
    if pat is None:
        pat = re.compile(r"\b" + re.escape(token.strip()), re.I)
        _token_cache[token] = pat
    return pat


def _matches(haystack: str, tokens: tuple[str, ...]) -> str | None:
    for tok in tokens:
        if _token_re(tok).search(haystack):
            return tok
    return None


def category_from_name(name: str) -> tuple[str, str] | None:
    """Return (category, matched token) from family-name tokens."""
    n = _normalise(name)
    # Resolve the "sans serif" ambiguity before anything else.
    if _SANS_FIRST.search(n):
        return "sans", "sans serif"
    for cat, tokens in _CATEGORY_TOKENS:
        tok = _matches(n, tokens)
        if tok:
            return cat, tok.strip()
    return None


def category_from_panose(panose: list[int]) -> tuple[str, str] | None:
    """Interpret the OS/2 panose digits."""
    if not panose or len(panose) < 4 or not any(panose):
        return None
    kind, serif_style, _weight, proportion = panose[0], panose[1], panose[2], panose[3]
    if kind == 3:
        return "script", "panose: hand-written"
    if kind == 4:
        return "display", "panose: decorative"
    if kind == 5:
        return "symbol", "panose: symbol"
    if kind == 2:
        if proportion == 9:
            return "mono", "panose: monospaced"
        if 2 <= serif_style <= 10:
            # 5-7 are the squarish/slab cove styles.
            if serif_style in (5, 6, 7):
                return "slab", f"panose: serif style {serif_style}"
            return "serif", f"panose: serif style {serif_style}"
        if 11 <= serif_style <= 15:
            return "sans", f"panose: sans style {serif_style}"
    return None


def tags_from_geometry(m: ShapeMetrics) -> list[tuple[str, str]]:
    """Derive visual style tags from outline measurements."""
    out: list[tuple[str, str]] = []
    if not m or not m.glyphs_measured:
        return out

    is_pixel = (
        m.curve_ratio <= PIXEL_CURVE_MAX
        and m.right_angle_ratio >= PIXEL_RIGHT_MIN
        and m.axis_aligned_ratio >= PIXEL_AXIS_MIN
    )
    if is_pixel:
        why = f"axis-aligned outlines, no curves"
        if m.grid_quantum:
            why += f", {m.grid_quantum}-unit grid"
        out.append(("pixel", why))

    if (
        not is_pixel
        and m.sharp_corner_ratio <= ROUNDED_SHARP_MAX
        and m.curve_ratio >= ROUNDED_CURVE_MIN
        and m.axis_aligned_ratio >= ROUNDED_AXIS_MIN
    ):
        out.append(("rounded", f"only {m.sharp_corner_ratio:.0%} sharp corners"))

    if (
        not is_pixel
        and m.right_angle_ratio >= SQUARE_RIGHT_MIN
        and m.curve_ratio <= SQUARE_CURVE_MAX
    ):
        out.append(("square", f"{m.right_angle_ratio:.0%} right-angle corners"))

    if m.stem_flare is not None:
        if m.stem_flare >= SERIF_FLARE_MIN:
            out.append(("serifs", f"stem foot {m.stem_flare:.1f}x stem width"))
        elif m.stem_flare <= SANS_FLARE_MAX:
            out.append(("no-serifs", "stem foot is flat"))

    if m.contours_per_glyph >= DISTRESS_CONTOURS_MIN:
        out.append(("distressed", f"{m.contours_per_glyph:.0f} contours per glyph"))
    elif (
        m.points_per_glyph >= DISTRESS_POINTS_MIN
        and m.sharp_corner_ratio >= DISTRESS_SHARP_MIN
    ):
        out.append(("distressed", f"{m.points_per_glyph:.0f} points per glyph, jagged"))

    if m.stroke_crossings >= STRIPE_CROSSINGS_MIN:
        out.append((
            "striped",
            f"a plain stroke splits into {m.stroke_crossings:.0f} parallel parts",
        ))

    if m.stem_runs >= CUT_RUNS_MIN:
        out.append(("cut", f"stroke broken into {m.stem_runs:.0f} parts"))

    return out


def tags_from_name(name: str) -> list[tuple[str, str]]:
    n = _normalise(name)
    out = []
    for tag, tokens in _TAG_TOKENS.items():
        tok = _matches(n, tokens)
        if tok:
            out.append((tag, f'name contains "{tok.strip()}"'))
    return out


def classify(family: Family, metrics: ShapeMetrics | None = None) -> Family:
    """Fill in ``category``, ``confidence``, ``reasons`` and ``tags``."""
    reasons: list[str] = []
    category = "unknown"
    confidence = 0.0

    faces = family.faces
    mono_faces = [f for f in faces if f.spacing >= 90 or f.is_fixed_pitch]

    name_hit = category_from_name(family.name)
    panose_hit = category_from_panose(faces[0].panose if faces else [])

    # fontconfig's monospace flag is set from the font's own metrics and is
    # the most trustworthy single fact available, so it wins outright.
    if mono_faces and len(mono_faces) >= max(1, len(faces) // 2):
        category, confidence = "mono", 0.98
        reasons.append("fontconfig reports fixed-pitch spacing")
    elif name_hit:
        category, confidence = name_hit[0], 0.85
        reasons.append(f'name contains "{name_hit[1]}"')
        if panose_hit and panose_hit[0] == category:
            confidence = 0.95
            reasons.append(panose_hit[1] + " agrees")
    elif panose_hit:
        category, confidence = panose_hit[0], 0.75
        reasons.append(panose_hit[1])

    geom_tags = tags_from_geometry(metrics) if metrics else []
    geom_by_id = dict(geom_tags)

    # Geometry decides serif vs sans when the metadata is silent, and can
    # promote an unlabelled font to a decorative category.
    if category in {"unknown", "display"} and metrics:
        if "serifs" in geom_by_id:
            if category == "unknown":
                category, confidence = "serif", 0.6
                reasons.append(f"outline analysis: {geom_by_id['serifs']}")
        elif "no-serifs" in geom_by_id and category == "unknown":
            category, confidence = "sans", 0.6
            reasons.append("outline analysis: stem foot is flat")
    if category == "unknown" and "pixel" in geom_by_id:
        category, confidence = "display", 0.7
        reasons.append("outline analysis: pixel construction")

    # Merge name-derived and geometry-derived tags; geometry wins the reason
    # text because it is a measurement rather than a guess.
    tag_reasons: dict[str, str] = {}
    for tag, why in tags_from_name(family.name):
        tag_reasons[tag] = why
    for tag, why in geom_tags:
        tag_reasons[tag] = why

    # A serif or slab category implies serifs, and contradicts any
    # "no-serifs" the geometry produced.
    if category in {"serif", "slab"}:
        tag_reasons.pop("no-serifs", None)
        tag_reasons.setdefault("serifs", f"{category} category")
    if category == "slab":
        tag_reasons.setdefault("slab-serifs", "slab category")
    if category == "sans" and "serifs" not in geom_by_id:
        tag_reasons.setdefault("no-serifs", "sans-serif category")

    # Contradictions: never claim both.
    if "serifs" in tag_reasons and "no-serifs" in tag_reasons:
        if metrics and metrics.stem_flare is not None:
            drop = "no-serifs" if metrics.stem_flare >= SERIF_FLARE_MIN else "serifs"
        else:
            drop = "no-serifs"
        tag_reasons.pop(drop, None)

    family.category = category
    family.confidence = confidence
    family.reasons = reasons + [
        f"{STYLE_TAGS[t][0]}: {w}" for t, w in tag_reasons.items() if t in STYLE_TAGS
    ]
    family.tags = sorted(t for t in tag_reasons if t in STYLE_TAGS)
    return family
