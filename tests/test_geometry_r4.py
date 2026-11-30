"""Round 4 of the geometry domain: what the third user-acceptance round found, checked against hand calculations.

* The CNC corner verdict depends on the spindle axis.  ``geometry_check_dfm`` with ``tool_axis`` 'all' counts the corners of
  each axis line; a corner in which the tool leaves less than ``min_uncut_depth`` is info; every corner carries the radius that
  fits; ``data.recommended_tool_radius`` is computed from the narrowest slot.  Expected numbers are construction dimensions and
  the geometry of a round tool in a wedge: a tool of radius r tangent to both flanks of an air wedge of angle w has its centre
  r / sin(w / 2) from the apex, so it leaves r (1 / sin(w / 2) - 1) of material along the bisector.
* ``geometry_make_part`` snaps the arcs of one outline that were meant to be concentric (a bend drawn with via points of
  rounded coordinates), draws a PNG, and says when a part will be drawn lying on its side.
* ``geometry_view`` ``focus='worst'`` frames the highest-severity finding.

Engine tests skip without OCP; the one on a catalogue part skips when KiCad is not installed.
"""

import asyncio
import base64
import glob
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import pytest
from fastmcp import Client
from png_reader import read_png
from timing import budget

from eng_toolkit.contract import ToolResult
from eng_toolkit.domains.geometry import dfm, part
from eng_toolkit.domains.geometry import view as viewer
from eng_toolkit.domains.geometry.tools import check_dfm, make_part, view
from eng_toolkit.gateway.server import gateway

NEED_OCP = "OCP is not installed; run: uv sync --extra cad"
TOL = 1e-6


@pytest.fixture(scope="module")
def ocp():
    return pytest.importorskip("OCP", reason=NEED_OCP)


def call(fn, **kwargs) -> ToolResult:
    result = getattr(fn, "fn", fn)(**kwargs)
    assert isinstance(result, ToolResult) and result.review_status == "unreviewed"
    return result


def dfm_run(path, **kwargs) -> ToolResult:
    result = call(check_dfm, model_path=str(path), max_findings=500, **kwargs)
    assert result.ok, result.error
    return result


def corners(result: ToolResult) -> list[dict]:
    return [f for f in result.data["findings"] if f["rule"] == "cnc.internal_corner_radius"]


def uncut(angle_of_air_deg: float, radius: float) -> float:
    """Material left by a round tool in a sharp wedge of air (see the module docstring)."""
    return radius * (1.0 / math.sin(math.radians(angle_of_air_deg) / 2.0) - 1.0)


def limits(**kwargs) -> str:
    return json.dumps(kwargs)


def kicad_heatsink() -> Path | None:
    roots = [os.environ.get("KICAD10_3DMODEL_DIR", ""), str(Path(os.environ.get("LOCALAPPDATA", "x")) / "Programs/KiCad/10.0/share/kicad/3dmodels")]
    for root in roots:
        hits = sorted(glob.glob(str(Path(root) / "Heatsink.3dshapes" / "Heatsink_S*_32x14mm_2xFixation1.5mm.step"))) if root else []
        if hits:
            return Path(hits[0])
    return None


@pytest.fixture(scope="module")
def models(ocp, tmp_path_factory):
    import cad_fixtures as cad
    import dfm_fixtures as fx

    root = tmp_path_factory.mktemp("r4_models")
    # a 40 x 30 x 10 block with a closed 3 mm wide, 20 mm long slot from the top: four vertical corners of 90 degrees, a floor
    slot = cad.cut(cad.box(length=40, width=30, height=10), cad.box(x=18, y=5, z=2, length=3, width=20, height=9))
    return {
        "slot": cad.write_step(slot, root / "slot.step"),
        "pocket": cad.write_step(fx.pocket_block(0), root / "pocket.step"),
        "pocket_r25": cad.write_step(fx.pocket_block(2.5), root / "pocket_r25.step"),
        "heatsink": cad.write_step(fx.heatsink(), root / "heatsink.step"),
        "clean": cad.write_step(fx.clean_part(), root / "clean.step"),
    }


# --------------------------------------------------------------------------- 1. the verdict depends on the axis


def test_each_axis_line_has_its_own_corner_count_and_all_compares_them(models):
    """The pocket 30 x 20 x 15 deep in a 60 x 40 x 20 block: four vertical corners (axis z) and, in the floor, two edges along
    x (floor meets the walls y = 10 and y = 30) and two along y; no other concave edge exists."""
    r = dfm_run(models["pocket"], limits=limits(tool_radius="1.5 mm"), tool_axis="all")
    rows = {row["axis"]: row for row in r.data["axis_summary"]}
    assert {k: v["internal_corner_errors"] for k, v in rows.items()} == {"z": 4, "x": 2, "y": 2}
    assert rows["z"]["tool_axes"] == ["+z", "-z"] and rows["z"]["sharp_corners"] == 4
    assert r.data["tool_axis_requested"] == "all"
    assert r.data["tool_axis"] == "+x" and r.data["min_error_axis"]["axis"] == "x"  # fewest errors; x and y tie, x comes first
    assert [row["chosen"] for row in r.data["axis_summary"]] == [False, True, False]
    assert len(corners(r)) == 2 and r.data["summary"]["errors"] == 2
    assert any(w.startswith("verdict depends on the setup axis") and "z 4, x 2, y 2" in w for w in r.warnings)
    assert "verdict depends on the setup axis" in r.data["summary"]["headline"]


def test_one_axis_run_still_says_that_the_verdict_depends_on_the_axis(models):
    r = dfm_run(models["pocket"], limits=limits(tool_radius="1.5 mm"), tool_axis="+z")
    assert r.data["tool_axis"] == "+z" and r.data["tool_axis_requested"] == "+z" and r.data["summary"]["errors"] == 4
    (warning,) = [w for w in r.warnings if w.startswith("verdict depends on the setup axis")]
    assert "counts per axis: z 4, x 2, y 2" in warning and "+z" in warning
    assert {row["axis"]: row["internal_corner_errors"] for row in r.data["axis_summary"]} == {"z": 4, "x": 2, "y": 2}


def test_no_axis_warning_when_the_axis_does_not_change_the_verdict(models):
    # the clean slot block checked with a tool small enough that nothing is flagged on any axis: corners leave < min_uncut_depth
    r = dfm_run(models["slot"], limits=limits(tool_radius="0.2 mm", min_wall="0.5 mm"), tool_axis="+z")
    assert not any("depends on the setup axis" in w for w in r.warnings)
    assert {row["errors_total"] for row in r.data["axis_summary"]} == {0}


def test_all_and_auto_are_the_same_and_an_unknown_axis_is_refused_with_the_allowed_values(models):
    a = dfm_run(models["pocket"], tool_axis="all")
    b = dfm_run(models["pocket"], tool_axis="AUTO")
    assert a.data["axis_summary"] == b.data["axis_summary"] and a.data["tool_axis"] == b.data["tool_axis"]
    bad = call(check_dfm, model_path=str(models["pocket"]), tool_axis="w")
    assert not bad.ok and bad.error.details["param"] == "/tool_axis" and "all" in bad.error.details["allowed"]


def test_sheet_metal_has_no_axis_summary(models, tmp_path):
    import cad_fixtures as cad
    import dfm_fixtures as fx

    path = cad.write_step(fx.bent_sheet(), tmp_path / "bent.step")
    r = dfm_run(path, process="sheet_metal", tool_axis="all")
    assert r.data["tool_axis"] is None and r.data["axis_summary"] is None and r.data["recommended_tool_radius"] is None


# --------------------------------------------------------------------------- 2. uncut depth, fitting radius, recommended radius


def test_a_corner_in_which_the_tool_leaves_less_than_min_uncut_depth_is_info(models):
    """The slot's vertical corners are 90 degrees (air 90): a 1.5 mm tool leaves 1.5 (sqrt 2 - 1) = 0.621 mm, a 0.2 mm tool
    0.0828 mm, below the default 0.1 mm."""
    big = dfm_run(models["slot"], limits=limits(tool_radius="1.5 mm"), tool_axis="+z")
    assert {c["severity"] for c in corners(big)} == {"error"} and len(corners(big)) == 4
    assert all(c["details"]["uncut_depth_mm"] == pytest.approx(uncut(90, 1.5), abs=TOL) for c in corners(big))
    small = dfm_run(models["slot"], limits=limits(tool_radius="0.2 mm"), tool_axis="+z")
    assert {c["severity"] for c in corners(small)} == {"info"}
    assert all(c["details"]["uncut_depth_mm"] == pytest.approx(uncut(90, 0.2), abs=TOL) for c in corners(small))
    assert small.data["summary"]["errors"] == 0 and small.data["summary"]["info"] == 4
    assert "less than min_uncut_depth" in corners(small)[0]["message"]


def test_min_uncut_depth_is_a_limit_the_caller_can_set(models):
    r = dfm_run(models["slot"], limits=limits(tool_radius="1.5 mm", min_uncut_depth="0.7 mm"), tool_axis="+z")
    assert {c["severity"] for c in corners(r)} == {"info"}  # 0.621 < 0.7
    assert r.data["limits"]["min_uncut_depth"] == {"value": 0.7, "unit": "millimeter", "source": "caller", "meaning": dfm.LIMIT_DEFAULTS["cnc_milling"]["min_uncut_depth"][2]}
    default = dfm_run(models["slot"], tool_axis="+z")
    assert default.data["limits"]["min_uncut_depth"]["value"] == 0.1 and default.data["limits"]["min_uncut_depth"]["source"] == "default"
    assert "heuristic" in default.data["limits"]["min_uncut_depth"]["meaning"]


@pytest.mark.parametrize("bad", ['"0 mm"', '"-1 mm"', "0.1", '"x"'])
def test_a_bad_min_uncut_depth_is_refused_at_its_key(bad):
    from eng_toolkit.errors import ToolFailure

    with pytest.raises(ToolFailure) as caught:
        dfm.parse_limits("cnc_milling", '{"min_uncut_depth": ' + bad + "}")
    assert caught.value.details["param"] == "/limits/min_uncut_depth"


def test_every_sharp_corner_gets_the_radius_that_fits_it(models):
    """Slot 3 mm wide, 20 mm long: the gap in front of a long wall is 3 mm, in front of an end wall 20 mm, so the slot holds
    half the smaller one, 1.5 mm.  A tool that leaves at most 0.1 mm in a 90 degree corner has radius 0.1 / (sqrt 2 - 1) = 0.2414 mm;
    the radius that fits is the smaller of the two."""
    r = dfm_run(models["slot"], limits=limits(tool_radius="1.5 mm"), tool_axis="+z")
    for c in corners(r):
        d = c["details"]
        assert d["radius_for_min_uncut_mm"] == pytest.approx(0.1 / (math.sqrt(2) - 1), abs=TOL)
        assert d["slot_limit_radius_mm"] == pytest.approx(1.5, rel=1e-3)
        assert d["max_fitting_radius_mm"] == pytest.approx(0.1 / (math.sqrt(2) - 1), abs=TOL)
        assert uncut(90, d["max_fitting_radius_mm"]) == pytest.approx(0.1, abs=1e-6)  # the number is what it claims


def test_a_filleted_corner_leaves_the_depth_of_the_radius_it_does_not_take_up(models):
    """Pocket corners R2.5, 90 degrees turn: a tool of radius r > 2.5 leaves (r - 2.5) (1 / cos 45 degrees - 1)."""
    a = dfm_run(models["pocket_r25"], limits=limits(tool_radius="3 mm"), tool_axis="+z")
    fillets = corners(a)
    assert len(fillets) == 4 and {f["severity"] for f in fillets} == {"error"}
    assert all(f["details"]["uncut_depth_mm"] == pytest.approx(0.5 * (math.sqrt(2) - 1), abs=TOL) for f in fillets)
    b = dfm_run(models["pocket_r25"], limits=limits(tool_radius="2.6 mm"), tool_axis="+z")
    assert {f["severity"] for f in corners(b)} == {"info"}  # 0.1 (sqrt 2 - 1) = 0.041 mm
    assert all(f["details"]["max_fitting_radius_mm"] == pytest.approx(2.5 + 0.1 / (math.sqrt(2) - 1), abs=TOL) for f in corners(b))


def test_the_recommended_tool_radius_is_half_the_narrowest_slot_when_the_tool_does_not_fit(models):
    """A 3 mm slot: the narrowest gap is 3 mm, so no end mill above radius 1.5 mm enters it."""
    small = dfm_run(models["slot"], limits=limits(tool_radius="1 mm"), tool_axis="+z").data["recommended_tool_radius"]
    assert small["value"]["value"] == pytest.approx(1.0) and small["limited_by"] == "tool_radius" and small["tool_fits_narrowest_slot"] is True
    assert small["narrowest_slot"]["value"] == pytest.approx(3.0, rel=1e-3)
    assert small["corner_radius_range"]["min"]["value"] == pytest.approx(1.0)
    assert small["corner_radius_range"]["max"]["value"] == pytest.approx(1.5, rel=1e-3)
    big = dfm_run(models["slot"], limits=limits(tool_radius="2 mm"), tool_axis="+z").data["recommended_tool_radius"]
    assert big["value"]["value"] == pytest.approx(1.5, rel=1e-3) and big["limited_by"] == "narrowest_slot"
    assert big["tool_fits_narrowest_slot"] is False and big["tool_radius_given"]["value"] == pytest.approx(2.0)
    assert big["corner_radius_range"]["min"]["value"] == pytest.approx(big["corner_radius_range"]["max"]["value"])
    assert "heuristic" in big["basis"]


def test_the_recommended_radius_is_in_the_output_unit(models):
    r = dfm_run(models["slot"], limits=limits(tool_radius="1 mm"), tool_axis="+z", output_unit="inch")
    assert r.data["recommended_tool_radius"]["value"] == {"value": pytest.approx(1 / 25.4), "unit": "inch"}


def test_the_axis_comparison_costs_one_pass_over_the_facts_already_computed(models, ocp):
    """The three axis lines share the edges, cylinders and one gap ray per face computed once: the pass itself is milliseconds."""
    from eng_toolkit import brep

    solid = brep.read_solid(models["pocket"], param="model_path")
    inv = brep.inventory(solid)
    edges, cylinders = brep.edge_facts(solid), brep.cylinder_facts(solid, inv)
    access = brep.face_access(solid, inv, dfm.AXES)
    lim = dfm.parse_limits("cnc_milling", limits(tool_radius="1.5 mm"))
    started = time.monotonic()
    for _ in range(50):
        for plus in dfm.AXIS_LINES.values():
            dfm._internal_corners(edges, cylinders, set(), access, lim, dfm.AXES[plus])
    assert time.monotonic() - started < budget(2.0)


@pytest.mark.skipif(kicad_heatsink() is None, reason="KiCad 3D models are not installed")
def test_a_catalogue_heatsink_machined_from_the_end_is_not_a_30_error_part_on_every_axis():
    """An extruded profile along z, 28.4 mm long: its 30 sharp corners all run along z, so only the z line has any.  Of them 24
    are 45 degree kinks (air 135 degrees), where a 1 mm tool leaves 0.0824 mm; the other six are 90, 118 and 127 degree corners
    (air 90, 62 and 53 degrees) that leave 0.414, 0.947 and 1.257 mm."""
    path = kicad_heatsink()
    lim = limits(tool_radius="1 mm", min_wall="0.8 mm")
    started = time.monotonic()
    one = dfm_run(path, limits=lim, tool_axis="+z")
    t_one = time.monotonic() - started
    started = time.monotonic()
    every = dfm_run(path, limits=lim, tool_axis="all")
    t_all = time.monotonic() - started
    assert one.data["summary"]["errors"] == 6 and one.data["summary"]["info"] == 24
    by_air = {}
    for c in corners(one):
        by_air.setdefault(round(360 - c["details"]["material_angle_deg"]), []).append(c)
    assert {k: len(v) for k, v in by_air.items()} == {135: 24, 90: 2, 62: 2, 53: 2}
    for air, found in by_air.items():
        assert all(c["details"]["uncut_depth_mm"] == pytest.approx(uncut(air, 1.0), rel=0.02) for c in found)  # the angles are known to a degree
        assert {c["severity"] for c in found} == ({"info"} if air == 135 else {"error"})
    rows = {row["axis"]: row["errors_total"] for row in every.data["axis_summary"]}
    assert rows == {"z": 6, "x": 0, "y": 0} and every.data["tool_axis"] == "+x" and every.data["summary"]["errors"] == 0
    # the three-axis comparison reuses the facts: it costs no more than the single run, within noise
    assert t_all < t_one * 1.6 + budget(5.0)
    # the narrowest slot is the cutter diameter: a 2 mm gap, so the radius that fits is 1 mm and a 1.2 mm fillet does not
    rec = every.data["recommended_tool_radius"]
    assert rec["narrowest_slot"]["value"] == pytest.approx(2.0, rel=1e-3) and rec["corner_radius_range"]["max"]["value"] == pytest.approx(1.0, rel=1e-3)


# --------------------------------------------------------------------------- 3. focus 'worst'


def finding(rule, severity, measured=None, limit=None, test="", **extra):
    return dfm.Finding(rule=rule, severity=severity, exact=True, message=rule, measured=measured, limit=limit, test=test, extra=extra)


def test_worst_is_the_highest_severity_then_the_largest_relative_violation_then_the_most_uncut():
    findings = [
        finding("a", "warn", 0.1, 1.0, "x >= y"),
        finding("b", "error", 0.9, 1.0, "thickness >= min_wall"),  # 10 % short
        finding("c", "error", 0.25, 1.5, "corner radius >= tool_radius", uncut_depth_mm=0.5),  # 83 % short
        finding("d", "error", 0.0, 1.5, "corner radius >= tool_radius", uncut_depth_mm=0.9),  # 100 % short, most uncut
        finding("e", "error", 0.0, 1.5, "corner radius >= tool_radius", uncut_depth_mm=0.2),
        finding("f", "info", 0.0, 1.5, "corner radius >= tool_radius"),
    ]
    assert viewer.worst_finding(findings) == 4
    assert viewer.worst_finding(findings[:3]) == 3
    assert viewer.worst_finding(findings[:1] + findings[5:]) == 1  # a warn beats an info whatever the numbers
    assert viewer.worst_finding([]) is None
    over = [finding("p", "error", 12.0, 10.0, "depth/diameter <= max"), finding("q", "error", 30.0, 10.0, "depth/diameter <= max")]
    assert viewer.worst_finding(over) == 2  # for a maximum the larger ratio is worse


def view_run(path, **kwargs) -> ToolResult:
    result = call(view, model_path=str(path), **kwargs)
    assert result.ok, result.error
    return result


def test_focus_worst_frames_the_worst_finding_of_a_dfm_view(models):
    r = view_run(models["slot"], color_by="dfm", tool_axis="+z", limits=limits(tool_radius="1.5 mm"), focus="worst")
    focus = r.data["focus"]
    assert focus["findings"] == ["D1"] and focus["faces_total"] >= 2
    assert focus["labels_requested"] and r.data["preview"]["focus"] is not None
    first = r.data["findings_coloured"][0]
    assert first["id"] == "D1" and first["severity"] == "error" and set(focus["faces"]) <= set(f"F{i}" for i in first["face_ids"])


def test_focus_worst_with_no_finding_is_a_warning_not_a_refusal(models):
    r = view_run(models["slot"], color_by="dfm", tool_axis="+z", limits=limits(tool_radius="0.2 mm", min_wall="0.5 mm"), focus="worst")
    clean = view_run(models["clean"], color_by="dfm", tool_axis="+z", focus="worst")  # the 4 info findings of the slot are framed; this part has none
    assert r.data["focus"] is not None and r.data["focus"]["findings"] == ["D1"]
    assert clean.data["findings_total"] == 0 and clean.data["focus"] is None
    assert any("focus 'worst'" in w and "no finding" in w for w in clean.warnings)


def test_focus_worst_needs_a_dfm_colouring(models):
    r = call(view, model_path=str(models["slot"]), color_by="face_kind", focus="worst")
    assert not r.ok and r.error.details["param"] == "/focus" and "dfm" in r.error.message


def test_a_dfm_view_accepts_tool_axis_all_and_colours_the_best_axis(models):
    r = view_run(models["pocket"], color_by="dfm", tool_axis="all", limits=limits(tool_radius="1.5 mm"))
    assert r.data["tool_axis"] == "+x" and r.data["findings_total"] == 2
    assert any("verdict depends on the setup axis" in w for w in r.warnings)


# --------------------------------------------------------------------------- 4. make_part: concentric arcs from via points


def c4_spec(*, rounded=True, inner=("3.879 mm", "3.879 mm"), outer=("1.757 mm", "1.757 mm")) -> str:
    """The L bracket of scenario C4: 3 mm plate, inner bend radius 3 (outer 6) about (6, 6) in the xz plane, the two arcs written
    as 3-point arcs.  The exact via points are 6 - 3 cos 45 = 3.8787 and 6 - 6 cos 45 = 1.7574."""
    segments = [
        {"to": ["80 mm", "0 mm"]}, {"to": ["80 mm", "3 mm"]}, {"to": ["6 mm", "3 mm"]},
        {"to": ["3 mm", "6 mm"], "via": list(inner)}, {"to": ["3 mm", "60 mm"]}, {"to": ["0 mm", "60 mm"]},
        {"to": ["0 mm", "6 mm"]}, {"to": ["6 mm", "0 mm"], "via": list(outer)},
    ]
    gusset = lambda name, offset: {"op": "extrude", "name": name, "plane": "xz", "offset": offset, "profile": {"polygon": {"points": [["3 mm", "3 mm"], ["28 mm", "3 mm"], ["3 mm", "28 mm"]]}}, "distance": "3 mm", "mode": "add"}  # noqa: E731
    return json.dumps({
        "params": {},
        "features": [
            {"op": "extrude", "name": "bracket", "plane": "xz", "offset": "0 mm", "profile": {"path": {"start": ["6 mm", "0 mm"], "segments": segments}}, "distance": "40 mm", "mode": "add"},
            gusset("gusset_front", "12 mm"), gusset("gusset_back", "25 mm"),
            {"op": "hole", "name": "base_holes", "at": [["60 mm", "10 mm", "3 mm"], ["60 mm", "30 mm", "3 mm"]], "axis": "-z", "diameter": "5.5 mm", "depth": "thru"},
            {"op": "hole", "name": "leg_holes", "at": [["3 mm", "10 mm", "45 mm"], ["3 mm", "30 mm", "45 mm"]], "axis": "-x", "diameter": "5.5 mm", "depth": "thru"},
        ],
    })


def circumcentre(a, v, b):
    """Centre of the circle through three points: the intersection of two perpendicular bisectors (a linear solve)."""
    (ax, ay), (vx, vy), (bx, by) = a, v, b
    matrix = np.array([[vx - ax, vy - ay], [bx - vx, by - vy]])
    rhs = 0.5 * np.array([vx**2 - ax**2 + vy**2 - ay**2, bx**2 - vx**2 + by**2 - vy**2])
    return np.linalg.solve(matrix, rhs)


def arcs_of(path):
    here, found = path.start, []
    for seg in path.segments:
        if seg.via is not None:
            found.append((here, seg.via, seg.to))
        here = seg.to
    return found


def c4_path():
    return part.parse_spec(c4_spec()).features[0].args["profile"]


def test_the_rounded_via_arcs_of_the_bracket_are_not_concentric_as_written():
    inner, outer = (circumcentre(*a) for a in arcs_of(c4_path()))
    assert 1e-3 < np.linalg.norm(inner - outer) < 5e-3  # the micrometres the rounding costs
    assert abs(np.linalg.norm(inner - outer) - 0.00328) < 1e-4


def test_snapped_arcs_share_one_centre_and_keep_their_end_points():
    path, notes = part.snap_concentric_arcs(c4_path())
    (a0, a1, a2), (b0, b1, b2) = arcs_of(path)
    assert np.linalg.norm(circumcentre(a0, a1, a2) - circumcentre(b0, b1, b2)) < 1e-9
    original = arcs_of(c4_path())
    assert [(x[0], x[2]) for x in arcs_of(path)] == [(x[0], x[2]) for x in original]
    (note,) = notes
    assert note.startswith("arc centres snapped by 0.00328 mm") and "prefer radius + turn for bends" in note
    # the radii moved by about the offset, the thickness is now 3 mm to nine digits
    inner_r = math.dist(circumcentre(a0, a1, a2), a0)
    outer_r = math.dist(circumcentre(b0, b1, b2), b0)
    assert abs(outer_r - inner_r - 3.0) < 2e-3


def test_arcs_given_exactly_are_not_touched_and_say_nothing():
    exact = c4_spec(inner=(f"{6 - 3 * math.cos(math.pi / 4):.15f} mm",) * 2, outer=(f"{6 - 6 * math.cos(math.pi / 4):.15f} mm",) * 2)
    path, notes = part.snap_concentric_arcs(part.parse_spec(exact).features[0].args["profile"])
    assert notes == [] and path == part.parse_spec(exact).features[0].args["profile"]


def test_arcs_whose_centres_are_further_apart_than_the_snap_distance_are_two_bends():
    far = c4_spec(inner=("3.879 mm", "3.879 mm"), outer=("1.757 mm", "1.757 mm"))
    path = part.parse_spec(far).features[0].args["profile"]
    assert part.snap_concentric_arcs(path)[1] != []  # 0.003 mm apart: snapped
    # the outer arc written about a centre 0.4 mm away: nothing is snapped
    moved = c4_spec(outer=("1.900 mm", "1.900 mm"))
    path2 = part.parse_spec(moved).features[0].args["profile"]
    assert math.dist(*(circumcentre(*a) for a in arcs_of(path2))) > part.SNAP_CENTRE_MM
    assert part.snap_concentric_arcs(path2) == (path2, [])


def test_an_arc_whose_chord_bisector_misses_the_other_centre_is_left_alone_with_a_warning():
    """Outer end point (0, 6.02) instead of (0, 6): the chord bisector no longer passes through the inner centre, so the arcs
    cannot share a centre without moving an end point."""
    segments = [
        {"to": ["80 mm", "0 mm"]}, {"to": ["80 mm", "3 mm"]}, {"to": ["6 mm", "3 mm"]},
        {"to": ["3 mm", "6 mm"], "via": ["3.879 mm", "3.879 mm"]}, {"to": ["3 mm", "60 mm"]}, {"to": ["0 mm", "60 mm"]},
        {"to": ["0 mm", "6.02 mm"]}, {"to": ["6 mm", "0 mm"], "via": ["1.757 mm", "1.757 mm"]},
    ]
    text = json.dumps({"params": {}, "features": [{"op": "extrude", "name": "b", "plane": "xz", "offset": "0 mm", "profile": {"path": {"start": ["6 mm", "0 mm"], "segments": segments}}, "distance": "40 mm", "mode": "add"}]})
    path = part.parse_spec(text).features[0].args["profile"]
    centres = [circumcentre(*a) for a in arcs_of(path)]
    assert 0 < np.linalg.norm(centres[0] - centres[1]) < part.SNAP_CENTRE_MM
    same, notes = part.snap_concentric_arcs(path)
    assert same == path and len(notes) == 1 and "cannot be made concentric" in notes[0] and "radius + turn" in notes[0]


def test_a_via_arc_snaps_to_a_radius_arc_that_it_was_meant_to_share_a_centre_with():
    """The inner arc by radius and turn (exact), the outer by via: the via arc moves, the radius arc does not."""
    segments = [
        {"to": ["80 mm", "0 mm"]}, {"to": ["80 mm", "3 mm"]}, {"to": ["6 mm", "3 mm"]},
        {"to": ["3 mm", "6 mm"], "radius": "3 mm", "turn": "right"}, {"to": ["3 mm", "60 mm"]}, {"to": ["0 mm", "60 mm"]},
        {"to": ["0 mm", "6 mm"]}, {"to": ["6 mm", "0 mm"], "via": ["1.757 mm", "1.757 mm"]},
    ]
    text = json.dumps({"params": {}, "features": [{"op": "extrude", "name": "b", "plane": "xz", "offset": "0 mm", "profile": {"path": {"start": ["6 mm", "0 mm"], "segments": segments}}, "distance": "40 mm", "mode": "add"}]})
    path = part.parse_spec(text).features[0].args["profile"]
    snapped, notes = part.snap_concentric_arcs(path)
    assert len(notes) == 1 and snapped.segments[3] == path.segments[3]
    outer = [a for a in arcs_of(snapped)][0]
    assert np.linalg.norm(circumcentre(*outer) - np.array([6.0, 6.0])) < 1e-9  # the radius arc's centre: exactly (6, 6)


def test_make_part_builds_the_c4_bracket_with_one_warning_and_the_bend_is_recognised_exactly(models, tmp_path):
    r = call(make_part, spec=c4_spec(), name="bracket", preview="none")
    assert r.ok, r.error
    (snap,) = [w for w in r.warnings if "arc centres snapped" in w]
    assert "feature 1 'bracket'" in snap and "prefer radius + turn for bends" in snap
    step = next(a.path for a in r.artifacts if a.path.endswith(".step"))
    d = dfm_run(step, process="sheet_metal")
    assert [f for f in d.data["findings"] if f["rule"] == "sheet.bend_tolerance"] == [], "the bend needs no relaxed tolerance any more"
    assert d.data["summary"]["errors"] == 0 and d.data["summary"]["warnings"] == 0
    # the bend's inner radius is the designed 3 mm to 2e-3 mm (the arcs moved by the rounding, 3.3e-3 mm)
    bends = [f for f in d.data["findings"] if "bend" in f["rule"]]
    for f in bends:
        assert f["measured"]["value"] == pytest.approx(3.0, abs=3e-3)


def test_radius_and_turn_arcs_need_no_snapping_and_no_warning(models):
    segments = [
        {"to": ["80 mm", "0 mm"]}, {"to": ["80 mm", "3 mm"]}, {"to": ["6 mm", "3 mm"]},
        {"to": ["3 mm", "6 mm"], "radius": "3 mm", "turn": "right"}, {"to": ["3 mm", "60 mm"]}, {"to": ["0 mm", "60 mm"]},
        {"to": ["0 mm", "6 mm"]}, {"to": ["6 mm", "0 mm"], "radius": "6 mm", "turn": "left"},
    ]
    text = json.dumps({"params": {}, "features": [{"op": "extrude", "name": "b", "plane": "xz", "offset": "0 mm", "profile": {"path": {"start": ["6 mm", "0 mm"], "segments": segments}}, "distance": "40 mm", "mode": "add"}]})
    r = call(make_part, spec=text, preview="none")
    assert r.ok, r.error
    assert not any("snapped" in w for w in r.warnings)


# --------------------------------------------------------------------------- 5. make_part: a picture, and Z up


L_ALONG_Y = json.dumps({
    "params": {},
    "features": [
        {"op": "box", "name": "base", "size": ["60 mm", "100 mm", "6 mm"], "at": ["0 mm", "0 mm", "0 mm"]},
        {"op": "box", "name": "leg", "size": ["6 mm", "100 mm", "80 mm"], "at": ["0 mm", "0 mm", "0 mm"]},
    ],
})
FLAT_ALONG_Y = json.dumps({"params": {}, "features": [{"op": "box", "name": "plate", "size": ["60 mm", "100 mm", "6 mm"], "at": ["0 mm", "0 mm", "0 mm"]}]})
UPRIGHT_ALONG_Z = json.dumps({"params": {}, "features": [{"op": "box", "name": "post", "size": ["60 mm", "40 mm", "100 mm"], "at": ["0 mm", "0 mm", "0 mm"]}]})
TIE = json.dumps({"params": {}, "features": [{"op": "box", "name": "shaft", "size": ["20 mm", "100 mm", "20 mm"], "at": ["0 mm", "0 mm", "0 mm"]}]})
LIE = "Z is up in the pictures: your part is longer in Y"


@pytest.mark.parametrize(
    "size, warns",
    [((60, 100, 80), True), ((60, 100, 6), False), ((100, 60, 80), False), ((20, 100, 20), False), ((60, 100, 59.5), False), ((60, 100, 60.4), False), ((10, 100, 60), True)],
)
def test_orientation_warning_by_size(size, warns):
    text = viewer.orientation_warning(size)
    assert (text is not None) is warns
    if warns:
        assert text.startswith(LIE) and "build it with Z up if you want it upright" in text


def test_a_part_built_along_y_that_stands_on_its_side_is_warned_about_in_both_tools(ocp):
    r = call(make_part, spec=L_ALONG_Y, name="onside", preview="none")
    assert r.ok, r.error
    (warning,) = [w for w in r.warnings if w.startswith(LIE)]
    assert "X 60 x Y 100 x Z 80 mm" in warning
    step = next(a.path for a in r.artifacts if a.path.endswith(".step"))
    shown = view_run(step, color_by="none", preview="none")
    assert any(w.startswith(LIE) for w in shown.warnings)
    for text in (FLAT_ALONG_Y, UPRIGHT_ALONG_Z, TIE):
        assert not any(w.startswith(LIE) for w in call(make_part, spec=text, preview="none").warnings)


def png_of(result: ToolResult, name: str):
    (found,) = [a for a in result.artifacts if Path(a.path).name == name]
    return read_png(Path(found.path).read_bytes())


def test_make_part_writes_an_isometric_png_by_default_without_asking_for_a_glb(ocp):
    r = call(make_part, spec=UPRIGHT_ALONG_Z, name="post")
    assert r.ok, r.error
    assert [Path(a.path).name for a in r.artifacts if Path(a.path).name != "inputs.json"] == ["post.step", "post.features.json", "spec.json", "post.png"]
    width, height, image = png_of(r, "post.png")
    assert (width, height) == (r.data["preview"]["width"], r.data["preview"]["height"]) and r.data["preview"]["views"] == ["iso"]
    assert image.shape == (height, width, 3) and len(np.unique(image.reshape(-1, 3), axis=0)) > 10  # a drawn picture, not a blank


def test_preview_png_adds_the_three_small_views_and_none_writes_no_picture(ocp):
    four = call(make_part, spec=UPRIGHT_ALONG_Z, name="post", preview="png")
    assert four.data["preview"]["views"] == ["iso", "front", "top", "right"]
    none = call(make_part, spec=UPRIGHT_ALONG_Z, name="post", preview="none")
    assert none.data["preview"] is None and not any(a.format == "png" for a in none.artifacts)


def test_a_bad_preview_is_refused_at_its_parameter(ocp):
    r = call(make_part, spec=UPRIGHT_ALONG_Z, preview="gif")
    assert not r.ok and r.error.details["param"] == "/preview" and "png" in r.error.details["allowed"]


def test_the_picture_does_not_change_the_part(ocp):
    a, b = call(make_part, spec=L_ALONG_Y, preview="none"), call(make_part, spec=L_ALONG_Y, preview="iso")
    assert a.data["step_sha256"] == b.data["step_sha256"] and a.values == b.values


def test_the_gateway_returns_the_make_part_picture_as_an_image_block(ocp):
    async def go(args):
        async with Client(gateway) as client:
            return await client.call_tool("geometry_make_part", args, raise_on_error=False)

    reply = asyncio.run(go({"spec": UPRIGHT_ALONG_Z, "name": "post"}))
    assert [block.type for block in reply.content] == ["text", "image"]
    result = ToolResult.model_validate(reply.structured_content)
    png = Path(next(a.path for a in result.artifacts if a.format == "png")).read_bytes()
    assert base64.b64decode(reply.content[1].data) == png
    assert [b.type for b in asyncio.run(go({"spec": UPRIGHT_ALONG_Z, "inline_image": False})).content] == ["text"]
    assert [b.type for b in asyncio.run(go({"spec": UPRIGHT_ALONG_Z, "preview": "none"})).content] == ["text"]


def test_the_tool_descriptions_stay_short_and_the_new_parameters_are_described():
    async def read():
        async with Client(gateway) as client:
            return {t.name: t for t in await client.list_tools()}

    tools = asyncio.run(read())
    assert len(tools["geometry_check_dfm"].description) < 1000 and len(tools["geometry_view"].description) < 1000
    touched = {"geometry_check_dfm": ["tool_axis"], "geometry_view": ["tool_axis", "focus"], "geometry_make_part": ["spec", "preview", "inline_image"]}
    for name, params in touched.items():
        for pname in params:
            text = tools[name].input_schema["properties"][pname]["description"]
            assert 15 <= len(text) < 140, (name, pname, len(text))
    assert "all" in tools["geometry_check_dfm"].input_schema["properties"]["tool_axis"]["description"]
    assert "worst" in tools["geometry_view"].input_schema["properties"]["focus"]["description"]
    assert "min_uncut_depth" in tools["geometry_check_dfm"].description
    assert {"preview", "inline_image"} <= set(tools["geometry_make_part"].input_schema["properties"])
