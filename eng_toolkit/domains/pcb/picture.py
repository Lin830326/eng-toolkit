"""The PNG of a board: the one-page PDF that kicad-cli wrote from the toolkit's copy of the board, rasterised by PDFium (``drawing/raster.py``).

* kicad-cli's PDF autoscale fits the board's whole bounding box to a page and leaves a wide white margin, so the page is first
  rendered small to find where the ink is, and the final render covers only that area plus a 2 pt margin (``crop``): the board
  fills the picture.  With ``Edge.Cuts`` among the layers the ink is the board outline.
* The final size is 1600 px wide, or less when the long side would pass 4000 px (a tall board).  The pixels are written as an
  8-bit RGB PNG by the encoder of the ``plot`` domain: no text, time or gamma chunks.
* PDFium is the optional ``png`` extra: without it :func:`render` raises ``engine.unavailable`` (:class:`EngineUnavailable`) and the caller
  keeps the PDF.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from eng_toolkit.domains.drawing import raster
from eng_toolkit.domains.plot._png import encode_png_rgb
from eng_toolkit.errors import EngineUnavailable

PNG_WIDTH = 1600
MAX_SIDE_PX = 4000
MARGIN_PT = 2.0  # white border around the ink, in PDF points (1 pt = 0.353 mm)
SURVEY_SIDE_PX = 1500
WHITE_LIMIT = 252  # a pixel with any channel below this has ink on it
_MEDIA_BOX = re.compile(rb"/MediaBox\s*\[\s*(-?[0-9.]+)\s+(-?[0-9.]+)\s+(-?[0-9.]+)\s+(-?[0-9.]+)\s*\]")


@dataclass
class Picture:
    png: bytes
    width: int
    height: int
    page_width_pt: float
    page_height_pt: float
    cropped_to_ink: bool  # False: the page had no ink at all and is shown whole


def available() -> None:
    """Raise ``engine.unavailable`` (with the install command) when pypdfium2 is not installed."""
    raster.require_engine()


def _page_points(pdf: bytes) -> tuple[float, float] | None:
    found = _MEDIA_BOX.search(pdf)
    if found is None:
        return None
    x0, y0, x1, y1 = (float(g) for g in found.groups())
    width, height = x1 - x0, y1 - y0
    return (width, height) if width > 0 and height > 0 else None


def render(pdf: bytes) -> Picture:
    """The PNG of the first page of ``pdf``, cropped to its ink."""
    available()
    size = _page_points(pdf)
    survey_scale = min(2.0, SURVEY_SIDE_PX / max(size)) if size else 1.0
    rgb, w0, h0 = raster.render_rgb(pdf, survey_scale)
    page_w, page_h = w0 / survey_scale, h0 / survey_scale
    ink = (np.frombuffer(rgb, dtype=np.uint8).reshape(h0, w0, 3) < WHITE_LIMIT).any(axis=2)
    rows, cols = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    if rows.size == 0:
        crop = (0.0, 0.0, 0.0, 0.0)
    else:
        pad = max(MARGIN_PT, 1.5 / survey_scale)  # a survey pixel of error, and the margin
        left, right = cols[0] / survey_scale - pad, page_w - (cols[-1] + 1) / survey_scale - pad
        top, bottom = rows[0] / survey_scale - pad, page_h - (rows[-1] + 1) / survey_scale - pad
        crop = (max(left, 0.0), max(bottom, 0.0), max(right, 0.0), max(top, 0.0))
    width_pt, height_pt = page_w - crop[0] - crop[2], page_h - crop[1] - crop[3]
    scale = min(PNG_WIDTH / width_pt, MAX_SIDE_PX / max(width_pt, height_pt)) * (1 - 1e-9)  # PDFium sizes the bitmap with ceil()
    rgb, width, height = raster.render_rgb(pdf, scale, crop)
    return Picture(encode_png_rgb(rgb, width, height), width, height, round(page_w, 2), round(page_h, 2), rows.size > 0)


__all__ = ["EngineUnavailable", "MAX_SIDE_PX", "PNG_WIDTH", "Picture", "available", "render"]
