"""Round 4 of the pcb domain: a board picture (pcb_export png), blocking_error_count, unconnected_count and clearance_check.

Judges E1-3 / H1-4 (no board picture), H1-1 (no measured minimum clearance, ERC and DRC counts that had to be merged by hand).  Every expected
number below is worked out by hand in a comment; the tests that need kicad-cli or pypdfium2 skip when it is absent.
"""

from __future__ import annotations

import base64
import json
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest
from fastmcp import Client

from eng_toolkit.domains.pcb import compute, picture
from eng_toolkit.gateway.server import gateway
from tests.pcb_testing import call, fixture, kicad_sample, needs_kicad, v

try:  # the optional png extra
    import pypdfium2  # noqa: F401

    HAVE_PDFIUM = True
except ImportError:  # pragma: no cover
    HAVE_PDFIUM = False
needs_pdfium = pytest.mark.skipif(not HAVE_PDFIUM, reason="pypdfium2 (the png extra) is not installed")

NANO = kicad_sample("template", "Arduino_Nano", "Arduino_Nano.kicad_pcb")
needs_nano = pytest.mark.skipif(NANO is None, reason="KiCad's Arduino_Nano template is not installed here")
STICKHUB = kicad_sample("demos", "stickhub", "StickHub.kicad_pcb")
needs_stickhub = pytest.mark.skipif(STICKHUB is None, reason="the KiCad demo board StickHub is not installed here")


# --------------------------------------------------------------------------- helpers


def decode_png(payload: bytes) -> np.ndarray:
    """RGB pixels (height, width, 3) of a PNG written by this toolkit (8-bit RGB, filter type 0 or 2 on every row), read with zlib and numpy only."""
    assert payload[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", (0, 0)
    while pos < len(payload):
        length = int.from_bytes(payload[pos : pos + 4], "big")
        kind = payload[pos + 4 : pos + 8]
        body = payload[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            size = (int.from_bytes(body[0:4], "big"), int.from_bytes(body[4:8], "big"))
            assert body[8:10] == bytes([8, 2])  # 8 bit, RGB
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height = size
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(height, width * 3 + 1)
    rows = raw[:, 1:].copy()
    for y in range(height):
        if raw[y, 0] == 2 and y > 0:
            rows[y] = rows[y] + rows[y - 1]  # uint8 wraps modulo 256, as the filter requires
        else:
            assert raw[y, 0] in (0, 2)
    return rows.reshape(height, width, 3)


def ink_box(pixels: np.ndarray) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) pixel of the non-white area."""
    ink = (pixels < 245).any(axis=2)
    rows, cols = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    return int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1])


def tiny_pdf(width: float, height: float, rect: tuple[float, float, float, float] | None) -> bytes:
    """A one-page PDF of ``width`` x ``height`` points with one black rectangle ``rect`` = (x, y, w, h) (or an empty page), written by hand."""
    content = b"" if rect is None else f"0 0 0 rg {rect[0]} {rect[1]} {rect[2]} {rect[3]} re f".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Contents 4 0 R /Resources << >> >>".encode(),
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


# --------------------------------------------------------------------------- the picture, without KiCad


@needs_pdfium
def test_the_picture_is_cropped_to_the_ink_plus_a_two_point_margin():
    # a 600 x 400 pt page with a 100 x 50 pt rectangle in it: the picture is the rectangle with 2 pt on each side, 104 x 54 pt, so 1600 px wide
    # and 1600 x 54 / 104 = 830.8 px high
    made = picture.render(tiny_pdf(600, 400, (300, 200, 100, 50)))
    assert made.cropped_to_ink is True
    assert 1596 <= made.width <= 1600
    assert abs(made.height - 1600 * 54 / 104) <= 4
    pixels = decode_png(made.png)
    assert pixels.shape == (made.height, made.width, 3)
    left, top, right, bottom = ink_box(pixels)
    margin_px = 2 * made.width / 104  # 2 pt in pixels
    assert abs(left - margin_px) <= 0.03 * made.width and abs(top - 2 * made.height / 54) <= 0.06 * made.height
    assert abs((made.width - 1 - right) - margin_px) <= 0.03 * made.width
    # the rectangle is black on white: the pixel in the middle is black, the corner is white
    assert tuple(pixels[made.height // 2, made.width // 2]) == (0, 0, 0) and tuple(pixels[0, 0]) == (255, 255, 255)


@needs_pdfium
def test_a_tall_board_is_limited_to_4000_px_on_the_long_side():
    # 10 x 400 pt of ink: 1600 px wide would be 64000 px high, so the height is 4000 px and the width 4000 x 14 / 404 = 138.6 px
    made = picture.render(tiny_pdf(600, 800, (100, 100, 10, 400)))
    assert made.height <= 4000 and made.height >= 3990
    assert abs(made.width - 4000 * 14 / 404) <= 4


@needs_pdfium
def test_a_page_without_ink_is_shown_whole_and_says_so():
    made = picture.render(tiny_pdf(300, 200, None))
    assert made.cropped_to_ink is False and made.width >= 1590
    assert abs(made.height / made.width - 200 / 300) < 0.01


def test_without_pypdfium2_the_picture_refuses_with_the_install_command(monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdfium2", None)
    with pytest.raises(picture.EngineUnavailable) as caught:
        picture.render(tiny_pdf(100, 100, (10, 10, 10, 10)))
    assert caught.value.family == "engine.unavailable" and "uv sync --extra png" in caught.value.details["install"]


# --------------------------------------------------------------------------- layers of a picture (no KiCad)


BOARD = {"layers": {"all": ["F.Cu", "B.Cu", "F.SilkS", "B.SilkS", "F.Mask", "Edge.Cuts"], "copper": ["F.Cu", "B.Cu"]}}
BOARD_NO_SILK = {"layers": {"all": ["F.Cu", "B.Cu", "Edge.Cuts"], "copper": ["F.Cu", "B.Cu"]}}


def test_the_default_layers_of_a_picture_are_copper_front_silk_and_the_outline():
    assert compute._layers("", BOARD, "png")[0] == ["F.Cu", "B.Cu", "F.SilkS", "Edge.Cuts"]
    assert compute._layers("", BOARD_NO_SILK, "png")[0] == ["F.Cu", "B.Cu", "Edge.Cuts"]  # only the layers the board has


def test_the_names_the_editor_shows_are_taken_for_the_names_in_the_file():
    assert compute._layers("F.Cu, F.Silkscreen,Edge.Cuts", BOARD, "png")[0] == ["F.Cu", "F.SilkS", "Edge.Cuts"]
    assert compute._layers("B.Silkscreen", BOARD, "png")[0] == ["B.SilkS"]
    with pytest.raises(compute.ToolFailure) as caught:  # a name the board does not have is still refused, with the board's own list
        compute._layers("F.Courtyard", BOARD, "png")
    assert caught.value.details["param"] == "/layers"


# --------------------------------------------------------------------------- summaries (no KiCad)


def rows(kind, severity, n):
    return [{"type": kind, "severity": severity, "description": "d", "items": []} for _ in range(n)]


def test_blocking_errors_are_the_errors_that_are_not_library_findings():
    s = compute._report_summary(rows("clearance", "error", 3) + rows("lib_footprint_issues", "error", 2) + rows("footprint_link_issues", "warning", 5) + rows("silk_overlap", "warning", 1), 10)
    assert s["errors"] == 5 and s["blocking_error_count"] == 3  # 5 errors, 2 of them about a library
    only_library = compute._report_summary(rows("lib_symbol_issues", "warning", 40), 10)
    assert only_library["errors"] == 0 and only_library["blocking_error_count"] == 0


def test_power_pin_not_driven_is_a_design_finding_not_a_library_one():
    # the ERC type the judges saw promoted to a blocker: it is counted as a design error when the project says error, and it is not a library type
    assert "power_pin_not_driven" not in compute.LIBRARY_TYPES
    s = compute._report_summary(rows("power_pin_not_driven", "error", 2), 10)
    assert s["blocking_error_count"] == 2 and s["library_warnings"]["count"] == 0


# --------------------------------------------------------------------------- clearance_check arguments (no KiCad)


@pytest.mark.asyncio
@pytest.mark.parametrize("value,family", [("0.2", "units.bare_number"), ("101 mm", "input.out_of_range"), ("-1 mm", "input.out_of_range"), ("0.2 kg", None)])
async def test_clearance_check_is_a_length_with_a_unit(value, family):
    r = await call("pcb_drc", board_path=fixture("clean.kicad_pcb"), clearance_check=value)
    assert r.ok is False and r.error.details["param"] == "/clearance_check"
    if family:
        assert r.error.family == family, r.error


# --------------------------------------------------------------------------- the picture, with KiCad


async def export_png(board: str, **extra):
    return await call("pcb_export", board_path=board, export="png", **extra)


def png_of(result) -> Path:
    return Path(next(a.path for a in result.artifacts if a.format == "png"))


@needs_kicad
@needs_pdfium
@pytest.mark.asyncio
async def test_png_of_a_20_mm_square_board_is_cropped_to_its_outline():
    # clean.kicad_pcb, outline (0,0)-(20,20), edge line 0.05 mm: 20.05 mm square plus 2 pt (0.7 mm) on each side = 21.5 mm square
    r = await export_png(fixture("clean.kicad_pcb"))
    assert r.ok, r.error
    path = png_of(r)
    assert r.data["png_path"] == str(path) and path.name == "clean.png" and r.review_status == "unreviewed"
    pixels = decode_png(path.read_bytes())
    height, width = pixels.shape[:2]
    assert (width, height) == (r.data["png"]["width_px"], r.data["png"]["height_px"])
    assert 1590 <= width <= 1600 and abs(height / width - 1.0) < 0.02
    left, top, right, bottom = ink_box(pixels)
    # the outline is the ink: it lies within 4 % of the picture's edges on all four sides (the margin is 0.7 / 21.5 = 3.3 %)
    assert left <= 0.05 * width and top <= 0.05 * height and width - 1 - right <= 0.05 * width and height - 1 - bottom <= 0.05 * height
    # front copper (red) and back copper (blue) are both drawn: the via and the B.Cu track exist only on the back
    red = ((pixels[:, :, 0] > 150) & (pixels[:, :, 1] < 90) & (pixels[:, :, 2] < 90)).sum()
    blue = ((pixels[:, :, 2] > 150) & (pixels[:, :, 0] < 120)).sum()
    assert red > 1000 and blue > 1000
    assert r.data["layers"] == ["F.Cu", "B.Cu", "F.SilkS", "Edge.Cuts"] and v(r, "file_count") == 1


@needs_kicad
@needs_pdfium
@pytest.mark.asyncio
async def test_png_of_a_tall_board_keeps_the_boards_shape(tmp_path):
    text = Path(fixture("clean.kicad_pcb")).read_text(encoding="utf-8")
    tall = tmp_path / "tall_board.kicad_pcb"
    tall.write_text(text.replace("(end 20 20)", "(end 20 60)"), encoding="utf-8")  # 20 x 60 mm
    r = await export_png(str(tall))
    assert r.ok, r.error
    height, width = decode_png(png_of(r).read_bytes()).shape[:2]
    # (60.05 + 1.41) / (20.05 + 1.41) = 2.86 including the 2 pt margins; without them it would be 3.0
    assert 2.7 <= height / width <= 3.0, (width, height)
    assert width >= 1300  # a 20 x 60 mm board is not shrunk to a thumbnail: it is as wide as the 4000 px height allows (4000 / 2.86 = 1400 px)


@needs_kicad
@needs_pdfium
@pytest.mark.asyncio
async def test_png_layers_can_be_chosen_with_the_editors_names():
    both = await export_png(fixture("clean.kicad_pcb"), layers="F.Cu,Edge.Cuts")
    assert both.ok, both.error
    assert both.data["layers"] == ["F.Cu", "Edge.Cuts"]
    pixels = decode_png(png_of(both).read_bytes())
    blue = ((pixels[:, :, 2] > 150) & (pixels[:, :, 0] < 120)).sum()
    assert blue == 0  # nothing on the back is drawn
    named = await export_png(fixture("clean.kicad_pcb"), layers="B.Cu,F.Silkscreen")
    assert named.ok and named.data["layers"] == ["B.Cu", "F.SilkS"]
    refused = await export_png(fixture("clean.kicad_pcb"), layers="In1.Cu")
    assert refused.ok is False and refused.error.details["param"] == "/layers"


@needs_kicad
@needs_pdfium
@pytest.mark.asyncio
async def test_png_comes_back_as_an_image_block_in_the_reply_and_inline_image_false_leaves_it_out():
    async with Client(gateway) as client:
        reply = await client.call_tool("pcb_export", {"board_path": fixture("clean.kicad_pcb"), "export": "png"}, raise_on_error=False)
        plain = await client.call_tool("pcb_export", {"board_path": fixture("clean.kicad_pcb"), "export": "png", "inline_image": False}, raise_on_error=False)
        gerbers = await client.call_tool("pcb_export", {"board_path": fixture("clean.kicad_pcb"), "export": "drill"}, raise_on_error=False)
    assert [b.type for b in reply.content] == ["text", "image"]
    image = reply.content[1]
    assert image.mimeType == "image/png"
    structured = reply.structured_content
    assert base64.b64decode(image.data) == Path(structured["data"]["png_path"]).read_bytes()
    assert [b.type for b in plain.content] == ["text"]
    assert [b.type for b in gerbers.content] == ["text"]  # no picture, no image block


@needs_kicad
@pytest.mark.asyncio
async def test_without_the_png_extra_the_pdf_comes_back_with_a_warning_that_names_the_install_command(monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdfium2", None)
    r = await export_png(fixture("clean.kicad_pcb"))
    assert r.ok, r.error
    assert r.data["png_path"] is None and r.data["png"]["written"] is False
    error = r.data["png"]["error"]
    assert error["code"] == "engine.unavailable" and error["install"] == "uv sync --extra png" and error["module"] == "pypdfium2"
    text = " ".join(r.warnings)
    assert "NO PNG WAS WRITTEN" in text and "uv sync --extra png" in text
    assert [f["name"] for f in r.data["files"]] == ["clean.pdf"] and not any(a.format == "png" for a in r.artifacts)


@needs_kicad
@needs_pdfium
@needs_stickhub
@pytest.mark.asyncio
async def test_png_of_stickhub_fills_the_picture_and_is_small_enough_to_come_inline():
    r = await export_png(str(STICKHUB))
    assert r.ok, r.error
    pixels = decode_png(png_of(r).read_bytes())
    height, width = pixels.shape[:2]
    # StickHub's outline is 16.5 x 40.0 mm (pcb_info): the picture is that shape plus the margin, (40 + 1.4) / (16.5 + 1.4) = 2.31
    assert abs(height / width - 2.31) < 0.15, (width, height)
    left, top, right, bottom = ink_box(pixels)
    assert left <= 0.05 * width and top <= 0.05 * height and width - 1 - right <= 0.05 * width and height - 1 - bottom <= 0.05 * height


# --------------------------------------------------------------------------- counts and clearance_check, with KiCad


@needs_kicad
@pytest.mark.asyncio
async def test_unconnected_items_are_counted_apart_from_the_errors_and_the_summary_says_so():
    r = await call("pcb_drc", board_path=fixture("unconnected.kicad_pcb"))
    assert r.ok, r.error
    # one missing connection (tests/test_pcb_kicad.py), and nothing KiCad calls an error
    assert r.data["unconnected_count"] == 1 and v(r, "unconnected_count") == 1
    assert v(r, "error_count") == 0 and v(r, "blocking_error_count") == 0
    assert "unconnected_count" in r.data["violations"]["blocking_note"]


@needs_kicad
@pytest.mark.asyncio
async def test_blocking_error_count_of_a_board_with_one_clearance_error_is_one():
    r = await call("pcb_drc", board_path=fixture("clearance.kicad_pcb"))
    assert r.ok, r.error
    assert v(r, "error_count") == 1 and v(r, "blocking_error_count") == 1 and r.data["unconnected_count"] == 0
    erc = await call("pcb_erc", schematic_path=fixture("erc_open.kicad_sch"))
    assert erc.ok, erc.error
    assert v(erc, "blocking_error_count") == v(erc, "error_count") - sum(
        row["count"] for row in erc.data["violations"]["library_warnings"]["by_type"] if row["severity"] == "error"
    )


@needs_kicad
@pytest.mark.asyncio
async def test_clearance_check_measures_the_smallest_gap_of_the_clean_board():
    # clean.kicad_pcb: pad 1 of R2 (SIG, 1 x 1 mm at (15,14)) reaches y = 14.5; pad 2 of R2 (GND) is a 1.2 mm circle at (15,16) and reaches y = 16 - 0.6 = 15.4:
    # 15.4 - 14.5 = 0.9 mm.  The same pair at R1 is 1.0 mm (square pads), the SIG track edge (14.125) to the GND pad 1.275 mm: nothing is closer than 0.9 mm
    r = await call("pcb_drc", board_path=fixture("clean.kicad_pcb"), clearance_check="2 mm")
    assert r.ok, r.error
    check = r.data["clearance_check"]
    assert check["clearance_mm"] == 2.0 and check["at_kicad_limit"] is False and check["passes"] is False
    assert check["smallest_gap_mm"] == pytest.approx(0.9, abs=1e-3)
    assert v(r, "clearance_check_violation_count") == check["violations"] >= 1
    assert "smallest" in check["meaning"] and not any("stops listing" in w for w in r.warnings)
    # the main run is unaffected: the board still has no violation at all
    assert v(r, "violation_count") == 0 and v(r, "error_count") == 0
    below = await call("pcb_drc", board_path=fixture("clean.kicad_pcb"), clearance_check="0.85 mm")
    assert below.data["clearance_check"]["passes"] is True and below.data["clearance_check"]["violations"] == 0
    assert below.data["clearance_check"]["smallest_gap_mm"] is None and "at least 0.85 mm" in below.data["clearance_check"]["meaning"]
    above = await call("pcb_drc", board_path=fixture("clean.kicad_pcb"), clearance_check="0.95 mm")
    assert above.data["clearance_check"]["violations"] >= 1


@needs_kicad
@pytest.mark.asyncio
async def test_clearance_check_does_not_mix_in_the_overrides_of_the_call():
    # with min_clearance 5 mm the main run reports clearance errors; the check at 0.85 mm is a separate run and finds none
    r = await call("pcb_drc", board_path=fixture("clean.kicad_pcb"), min_clearance="5 mm", clearance_check="0.85 mm")
    assert r.ok, r.error
    assert v(r, "error_count") >= 1 and r.data["clearance_check"]["passes"] is True


@needs_kicad
@needs_nano
@pytest.mark.asyncio
async def test_the_nano_template_has_no_gap_below_0_8_mm_and_its_smallest_gap_is_0_84_mm():
    # 0.84 mm is the pad-to-pad gap found independently by the round-3 hold-out scenario (the pins are on a 2.54 mm pitch, pads 1.7 mm wide)
    ok = await call("pcb_drc", board_path=str(NANO), clearance_check="0.8 mm")
    assert ok.ok, ok.error
    assert ok.data["clearance_check"]["passes"] is True and ok.data["clearance_check"]["violations"] == 0
    wide = await call("pcb_drc", board_path=str(NANO), clearance_check="2 mm", max_violations=0)
    check = wide.data["clearance_check"]
    assert check["violations"] > 0 and check["at_kicad_limit"] is False
    assert check["smallest_gap_mm"] == pytest.approx(0.84, abs=0.005)
    assert wide.data["unconnected_count"] == 2  # the two pin pairs the template leaves unrouted, and they are not in error_count
    assert v(wide, "error_count") == 0 and v(wide, "blocking_error_count") == 0


@needs_kicad
@needs_stickhub
@pytest.mark.asyncio
async def test_a_clearance_check_at_the_kicad_limit_says_the_count_is_a_lower_bound():
    r = await call("pcb_drc", board_path=str(STICKHUB), clearance_check="0.2 mm", max_violations=0)
    assert r.ok, r.error
    check = r.data["clearance_check"]
    assert check["violations"] in compute.KICAD_REPORT_LIMITS and check["at_kicad_limit"] is True and check["passes"] is False
    assert "or more" in check["meaning"] and any("clearance_check" in w and "at least" in w for w in r.warnings)
    json.dumps(r.model_dump(mode="json"), allow_nan=False)
