"""Read per-file metadata and geometry out of a font binary."""

from __future__ import annotations

import logging
import warnings

from .outlines import ShapeMetrics, measure
from .scripts import detect_scripts

log = logging.getLogger(__name__)

# fontTools reports every spec violation it meets, and third-party fonts are
# full of them. It logs several at ERROR level ("skipping malformed name
# record") even though the font still reads fine, so the bar has to be
# CRITICAL to get a quiet scan. Nothing is lost: a failure that actually
# prevents reading a font is caught below and reported per file as
# ``probe_error``, which the app surfaces.
_FONTTOOLS_LOG_LEVEL = logging.CRITICAL


def silence_fonttools() -> None:
    """Quiet fontTools in this process; each worker sets it for itself."""
    logging.getLogger("fontTools").setLevel(_FONTTOOLS_LOG_LEVEL)
    warnings.filterwarnings("ignore", module="fontTools")


silence_fonttools()

def probe_file(path: str, index: int = 0, with_geometry: bool = True) -> dict:
    """Extract metadata, script coverage and outline metrics from one file.

    Returns a dict of fields to merge onto a :class:`~fonts_helper.model.Face`.
    Never raises: a failure is reported in ``probe_error`` so one bad font
    cannot abort a scan.
    """
    from fontTools.ttLib import TTFont

    out: dict = {}
    try:
        font = TTFont(path, fontNumber=index, lazy=True)
    except Exception as exc:  # unreadable, encrypted, or not a font
        return {"probe_error": f"{type(exc).__name__}: {exc}"[:200]}

    try:
        head = font.get("head")
        upem = int(getattr(head, "unitsPerEm", 1000) or 1000)
        out["units_per_em"] = upem

        os2 = font.get("OS/2")
        if os2 is not None:
            panose = getattr(os2, "panose", None)
            if panose is not None:
                out["panose"] = [
                    int(getattr(panose, attr, 0) or 0)
                    for attr in (
                        "bFamilyType",
                        "bSerifStyle",
                        "bWeight",
                        "bProportion",
                        "bContrast",
                        "bStrokeVariation",
                        "bArmStyle",
                        "bLetterform",
                        "bMidline",
                        "bXHeight",
                    )
                ]
            out["family_class"] = int(getattr(os2, "sFamilyClass", 0) or 0) >> 8

        post = font.get("post")
        if post is not None:
            out["is_fixed_pitch"] = bool(getattr(post, "isFixedPitch", 0))

        maxp = font.get("maxp")
        if maxp is not None:
            out["glyph_count"] = int(getattr(maxp, "numGlyphs", 0) or 0)

        if "fvar" in font:
            out["axes"] = {
                a.axisTag: [float(a.minValue), float(a.defaultValue), float(a.maxValue)]
                for a in font["fvar"].axes
            }
            out["variable"] = True

        name = font.get("name")
        if name is not None:
            for key, nid in (("version", 5), ("designer", 9), ("license", 13)):
                try:
                    rec = name.getDebugName(nid)
                except Exception:
                    rec = None
                if rec:
                    out[key] = str(rec)[:300]

        try:
            cmap = font.getBestCmap()
        except Exception:
            cmap = {}
        if cmap:
            out["codepoints"] = len(cmap)
            out["scripts"] = detect_scripts(set(cmap))

        if with_geometry and cmap:
            try:
                metrics = measure(font.getGlyphSet(), cmap, upem)
                out["stem_flare"] = metrics.stem_flare
                out["_metrics"] = metrics
            except Exception as exc:
                log.debug("geometry failed for %s: %s", path, exc)
    except Exception as exc:
        out["probe_error"] = f"{type(exc).__name__}: {exc}"[:200]
    finally:
        try:
            font.close()
        except Exception:
            pass
    return out


def probe_worker(args: tuple[str, int]) -> tuple[str, int, dict]:
    """Multiprocessing entry point: returns (path, index, fields)."""
    silence_fonttools()
    path, index = args
    fields = probe_file(path, index)
    metrics: ShapeMetrics | None = fields.pop("_metrics", None)
    if metrics is not None:
        fields["_shape"] = metrics.to_dict()
    return path, index, fields
