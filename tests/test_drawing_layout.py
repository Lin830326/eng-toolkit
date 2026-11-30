"""drawing_make_views: texts that do not lie on each other, titles that stay in their cell, callouts without overall sizes.

Evidence: UAT round 4 (H14, H7).  A heatsink body 34.92 x 12.7 x 50.8 mm with three vertical holes was drawn with the top
view first, so the X dimension and the x ordinates of the holes sit on the same view; the ordinate "17.46" (the hole at the
middle of the 34.92 wide body) printed on top of "34.92", "6.35" on top of "12.7", and ``layout_warnings`` was empty.

Every check here uses a method the tool does not use: the width of a text is measured with the real Arial font through
ezdxf (the tool uses a table of Arial advances), the position of a text is read from the DXF (the tool also predicts it),
and the boxes are compared pairwise.  Hand numbers in the comments are worked out from the coordinates of the models.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from drawing_fixtures import projection

from eng_toolkit.contract import ToolResult
from eng_toolkit.domains.drawing import callouts as K
from eng_toolkit.domains.drawing import conventions as C
from eng_toolkit.domains.drawing import dxf
from eng_toolkit.domains.drawing import sheet as S
from eng_toolkit.domains.drawing.tools import make_views

ezdxf = pytest.importorskip("ezdxf", reason="ezdxf is not installed; run: uv sync --extra drawing")
pytest.importorskip("pdfminer", reason="pdfminer.six is not installed; run: uv sync --extra drawing")
NEED_OCP = "OCP is not installed; run: uv sync --extra cad"

TITLE_80 = "AAVID EXTRUDED HEATSINK 531202B02500G FOR CNC MILLING IN 7075 ALUMINIUM"  # 71 capitals, digits and spaces


def arial():
    from ezdxf.fonts import fonts

    if not fonts.font_manager.has_font("arial.ttf"):
        pytest.skip("Arial is not installed: the text widths cannot be measured")
    return fonts


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    pytest.importorskip("OCP", reason=NEED_OCP)
    import cad_fixtures as cad

    root = tmp_path_factory.mktemp("layout_models")
    holes = (cad.cylinder(17.46, 6.35, -1.0, 1.5, 60.0), cad.cylinder(29.36, 6.35, -1.0, 1.0, 60.0), cad.cylinder(5.0, 6.35, -1.0, 1.0, 60.0))
    body = cad.cut(cad.box(length=34.92, width=12.7, height=50.8), *holes)
    pins = (cad.cylinder(8.0, 6.35, -3.9, 1.0, 3.9), cad.cylinder(26.0, 6.35, -3.9, 1.0, 3.9))  # separate solids sticking out 3.9 mm below the body
    crowded = cad.cut(cad.box(length=100.0, width=50.0, height=20.0), *(cad.cylinder(40.0 + 0.5 * i, 25.0, -1.0, 0.2, 22.0) for i in range(8)))
    return {
        "heatsink": cad.write_step(body, root / "heatsink.step"),
        "with_pins": cad.write_step(cad.compound(body, *pins), root / "with_pins.step"),
        "crowded": cad.write_step(crowded, root / "crowded.step"),
    }


def run(path, **kwargs) -> ToolResult:
    fn = getattr(make_views, "fn", make_views)
    result = fn(model_path=str(path), **kwargs)
    assert result.ok, result.error
    return result


def dxf_path(result: ToolResult) -> Path:
    return next(Path(a.path) for a in result.artifacts if a.path.endswith("drawing.dxf"))


def measured_boxes(result: ToolResult) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Every text of the DXF as (text, (x0, y0, x1, y1)), the width from the real font: dimension texts are centred, TEXT starts at its baseline."""
    fonts = arial()
    doc = ezdxf.readfile(dxf_path(result))
    out = []
    for e in doc.modelspace():
        if e.dxftype() == "TEXT":
            height, factor = e.dxf.height, e.dxf.get("width", 1.0)
            width = fonts.make_font("arial.ttf", height, 1.0).text_width(e.dxf.text) * factor
            if e.dxf.get("style", "") != C.TEXT_STYLE:  # a CJK fallback font: not measured here
                continue
            out.append((e.dxf.text, (e.dxf.insert[0], e.dxf.insert[1], e.dxf.insert[0] + width, e.dxf.insert[1] + height)))
        elif e.dxftype() == "DIMENSION":
            for v in e.virtual_entities():
                if v.dxftype() != "MTEXT":
                    continue
                text = v.text.replace(",", ".")  # the decimal separator of the dimension style; as wide as the point
                width = fonts.make_font("arial.ttf", v.dxf.char_height, 1.0).text_width(text)
                rotated = abs((v.dxf.get("rotation", 0.0) or 0.0) % 180.0 - 90.0) < 1.0
                hw, hh = (v.dxf.char_height / 2, width / 2) if rotated else (width / 2, v.dxf.char_height / 2)
                cx, cy = v.dxf.insert[0], v.dxf.insert[1]
                out.append((text, (cx - hw, cy - hh, cx + hw, cy + hh)))
    return out


def overlapping(boxes, tolerance=0.05):
    found = []
    for i, (ta, a) in enumerate(boxes):
        for tb, b in boxes[i + 1 :]:
            if min(a[2], b[2]) - max(a[0], b[0]) > tolerance and min(a[3], b[3]) - max(a[1], b[1]) > tolerance:
                found.append((ta, tb))
    return found


# --------------------------------------------------------------------------- no text on another text


def test_the_x_dimension_and_the_x_ordinates_of_one_view_do_not_overprint(models):
    """H14: top view first, so X = 34.92 and the ordinates 17.46, 29.36, 5 are on one view."""
    r = run(models["heatsink"], views="top,front,right", title=TITLE_80, part_number="531202B02500G")
    assert {o["text"] for o in r.data["ordinates"]} >= {"17.46", "29.36", "5"}
    assert {d["text"] for d in r.data["dimensions"]} == {"34.92", "12.7", "50.8"}
    boxes = measured_boxes(r)
    assert {"34.92", "17.46", "29.36"} <= {t for t, _ in boxes}
    assert overlapping(boxes) == []
    assert r.data["layout_warnings"] == []


def test_the_hole_ordinate_in_the_middle_of_the_x_dimension_is_pushed_below_it(models):
    """The text 34.92 is centred on the dimension line; the leader of 17.46 (the middle of the body) must not reach it.

    Hand: at scale s the leader of an ordinate with n characters ends at 8 mm and runs on n * 3.5 mm; "17.46" has 5
    characters, so it reaches 8 + 17.5 = 25.5 mm below the view.  The text of a dimension line lies 2.75 mm above it and is
    3.5 mm high, so its top edge is 4.5 mm above the line: the line must lie at least 25.5 + 4.5 mm below the view."""
    r = run(models["heatsink"], views="top,front,right")
    top = next(v for v in r.data["views"] if v["name"] == "top")
    x_dim = next(d for d in r.data["dimensions"] if d["text"] == "34.92")
    assert x_dim["view"] == "top"
    doc = ezdxf.readfile(dxf_path(r))
    lines = [e for e in doc.modelspace().query("DIMENSION") if (e.dxf.dimtype & 15) == 0 and abs(e.dxf.defpoint2[0] - top["origin_mm"][0]) < 1e-6 and e.dxf.defpoint3[1] == e.dxf.defpoint2[1]]
    (dim,) = lines
    below = top["origin_mm"][1] - dim.dxf.defpoint[1]
    assert below >= 25.5 + 4.5 - 1e-6


def test_the_old_layout_would_have_been_caught(models):
    """The check is not blind: put the dimension line back where the old layout had it (16 mm) and it reports both texts."""
    top, front, right = (projection(n, (34.92, 12.7, 50.8)) for n in ("top", "front", "right"))
    from eng_toolkit.brep import HoleInfo

    hole = HoleInfo(id="H1", face_ids=(1,), diameter_mm=3.0, axis=(0.0, 0.0, -1.0), entry_mm=(17.46, 6.35, 50.8), depth_mm=50.8, thru=True)
    names = (top, front, right)
    d = S.compose(names, method="third_angle", dimensions="overall", holes=K.plan(K.group_holes([hole]), names).views)
    assert d.warnings == ()
    view = next(v for v in d.views if v.name == "top")
    (x_dim,) = [dim for dim in d.dims if dim.source == "bbox:x"]
    moved = replace(x_dim, base=(x_dim.base[0], view.box[0][1] - 16.0))
    old = replace(d, dims=tuple(moved if dim is x_dim else dim for dim in d.dims))
    found = S.find_overlaps(S.frames(old), old)
    assert any("'34.92'" in w and "'17.46'" in w and "overlaps" in w for w in found), found


def test_texts_that_cannot_be_moved_apart_are_reported_not_hidden(models):
    """Eight holes 0.5 mm apart (at 1:1: 0.5 mm) need more than the three rows an ordinate side may use."""
    r = run(models["crowded"], scale="1:1")
    found = [w for w in r.data["layout_warnings"] if "overlaps" in w]
    assert found, "the ordinates cannot all be apart and the result must say so"
    assert all(w in r.warnings or f"Layout: {w}" in r.warnings for w in found)
    assert overlapping(measured_boxes(r)), "and the warning is true: the measured boxes do overlap"


def test_the_predicted_text_positions_equal_the_ones_in_the_dxf(models):
    """The layout predicts where the renderer puts each dimension text; the DXF is the ground truth (x, y within 0.01 mm)."""
    pytest.importorskip("OCP", reason=NEED_OCP)
    from eng_toolkit import brep

    solid = brep.read_solid(models["heatsink"], param="model_path")
    projections = [brep.project(solid, name) for name in ("top", "front", "right")]
    plan = K.plan(K.group_holes(brep.inventory(solid).holes), projections)
    d = S.compose(projections, method="third_angle", dimensions="auto", holes=plan.views)
    predicted = S.frames(d)
    truth = S.frames(d, dxf.dimension_texts(d))
    assert len(predicted) == len(truth) > 8
    for a, b in zip(predicted, truth):
        assert a.what == b.what and a.text == b.text
        assert a.box == pytest.approx(b.box, abs=0.01), (a.what, a.text)


# --------------------------------------------------------------------------- the title stays in its cell


def test_a_title_of_capitals_stays_inside_the_title_cell_of_the_title_block(models):
    """80 W's are the widest title the tool accepts: a W is 944/1000 em, a capital 0.716 em high, so the text is 105.4 text heights."""
    r = run(models["heatsink"], title="W" * 80, part_number="531202B02500G")
    doc = ezdxf.readfile(dxf_path(r))
    fonts = arial()
    (title,) = [e for e in doc.modelspace().query("TEXT") if e.dxf.text == "W" * 80]
    width = fonts.make_font("arial.ttf", title.dxf.height, 1.0).text_width(title.dxf.text) * title.dxf.get("width", 1.0)
    sheet_width = r.data["sheet"]["size_mm"][0]
    cell_left, cell_right = sheet_width - 10.0 - 180.0, sheet_width - 10.0 - 60.0  # the title block is 180 wide, the title cell its left 120 mm
    assert title.dxf.insert[0] >= cell_left
    assert title.dxf.insert[0] + width <= cell_right - 1.0 + 1e-6  # 1.5 mm padding in the cell, 0.5 mm of tolerance for the table
    assert (title.dxf.height, title.dxf.get("width", 1.0)) != (5.0, 1.0)  # it was shrunk or narrowed, not left at full size
    assert not any("W" * 10 in w and "overlaps" in w for w in r.data["layout_warnings"])


def test_a_title_the_estimate_used_to_underrate_no_longer_overruns_the_part_number_cell(models):
    r = run(models["heatsink"], title=TITLE_80, part_number="531202B02500G")
    fonts = arial()
    doc = ezdxf.readfile(dxf_path(r))
    (title,) = [e for e in doc.modelspace().query("TEXT") if e.dxf.text == TITLE_80]
    width = fonts.make_font("arial.ttf", title.dxf.height, 1.0).text_width(TITLE_80) * title.dxf.get("width", 1.0)
    cell_right = r.data["sheet"]["size_mm"][0] - 10.0 - 60.0
    assert title.dxf.insert[0] + width <= cell_right - 1.0 + 1e-6


# --------------------------------------------------------------------------- no datum ordinate, datum and solids in assumptions


def test_the_datum_gets_no_zero_dimension(models):
    r = run(models["heatsink"])
    assert not any(o["text"] == "0" or o["value_mm"] == 0.0 for o in r.data["ordinates"])
    assert not any(t == "0" for t, _ in measured_boxes(r))  # no text of the DXF, dimension or other, reads 0


def test_the_assumptions_name_the_ordinate_datum_and_the_solids_it_comes_from(models):
    r = run(models["with_pins"])
    joined = " ".join(r.data["assumptions"])
    assert "lower left corner of the visible geometry of the view" in joined
    assert "3 solids" in joined and "bounding box of all of them" in joined  # the body and two pins
    # the datum really is the bounding box of everything: the pins stick out 3.9 mm below the body, so Z is 50.8 + 3.9 = 54.7
    assert {d["text"] for d in r.data["dimensions"]} >= {"54.7"}


def test_a_single_solid_has_no_solid_assumption(models):
    r = run(models["heatsink"])
    assert not any("solids" in a for a in r.data["assumptions"])


# --------------------------------------------------------------------------- callouts without sizes


def test_callouts_only_keeps_the_hole_callouts_and_prints_no_size_with_the_pins(models):
    """H14: dimensions=overall dropped the callouts; auto printed the 54.7 mm of body and pins together."""
    r = run(models["with_pins"], dimensions="callouts_only")
    assert sorted(c["text"] for c in r.data["callouts"]) == ["2× Ø2 THRU", "Ø3 THRU"]  # the holes at x = 29.36 and 5 are one group, the one at 17.46 another
    assert r.data["dimensions"] == [] and r.data["ordinates"] == []
    doc = ezdxf.readfile(dxf_path(r))
    assert list(doc.modelspace().query("DIMENSION")) == []  # no size at all, so no 54.7, no 34.92, no ordinate
    texts = {e.dxf.text for e in doc.modelspace().query("TEXT")}
    assert {"2× Ø2 THRU", "Ø3 THRU"} <= texts
    assert not any("54" in t for t in texts)
    assert r.values["callout_count"].quantity == 2 and r.values["dimension_count"].quantity == 0
    assert any("callouts_only" in a for a in r.data["assumptions"])


def test_overall_and_auto_still_differ_from_callouts_only(models):
    overall = run(models["with_pins"], dimensions="overall")
    assert overall.data["callouts"] == [] and {d["text"] for d in overall.data["dimensions"]} == {"34.92", "12.7", "54.7"}
    auto = run(models["with_pins"], dimensions="auto")
    assert len(auto.data["callouts"]) == 2 and auto.data["ordinates"] and auto.data["dimensions"]


def test_an_unknown_dimension_mode_is_refused_and_names_callouts_only(models):
    fn = getattr(make_views, "fn", make_views)
    r = fn(model_path=str(models["heatsink"]), dimensions="holes")
    assert r.ok is False and r.error.family == "input.invalid"
    assert "callouts_only" in r.error.details["allowed"] and r.error.details["param"].lstrip("/") == "dimensions"


@pytest.mark.asyncio
async def test_the_tool_text_limits_stay_within_the_rules():
    from fastmcp import Client

    from eng_toolkit.domains.drawing.tools import server

    async with Client(server) as client:
        tools = {t.name: t for t in await client.list_tools()}
    tool = tools["make_views"]
    assert len(tool.description) < 1000 and "callouts_only" in tool.description
    properties = tool.input_schema["properties"] if hasattr(tool, "input_schema") else tool.inputSchema["properties"]
    assert all(len(p["description"]) < 140 for p in properties.values())
    assert "callouts_only" in properties["dimensions"]["description"]
