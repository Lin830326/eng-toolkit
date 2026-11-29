"""Round 4: pressure on a sloping member (member_pressure) and the no-horizontal-load warning, against statics done by hand.

Apex truss: A (0,0) pin, B (4,2) apex, C (8,0) roller (vertical reaction only), tie AC.  A pressure p = 3 kN/m acts on the sloping member AB
(length sqrt(20) m) normal to it, pushing down on the roof.  The resultant of a normal pressure on a bar from (0,0) to (dx,dy) is p*(dy,-dx):
(6, -12) kN, acting at the bar's midpoint (2,1) m.  Its moment about A is 2*(-12) - 1*6 = -30 kN*m, so Ry_C = 30/8 = 3.75 kN,
Ry_A = 12 - 3.75 = 8.25 kN and Rx_A = -6 kN.
Joint C then gives bar BC compression 3.75*sqrt(20)/2 = 8.385 kN and tie AC tension 8.385*4/sqrt(20) = 7.5 kN.
"""

import math

import pytest

from eng_toolkit.domains.structures.frame import frame
from eng_toolkit.domains.structures.truss import truss
from tests.structures_testing import FRAME, call, close, ok, quantity

APEX = dict(nodes="A,0 m,0 m;B,4 m,2 m;C,8 m,0 m",
            members="ab,A,B,200 GPa,1000 mm^2;bc,B,C,200 GPa,1000 mm^2;ac,A,C,200 GPa,1000 mm^2",
            supports="A,xy;C,y")


def warned(result):
    return [w for w in result.warnings if w.startswith("No ")]


def reactions(result):
    return {n["id"]: (quantity(n["reaction"]["x"]), quantity(n["reaction"]["y"])) for n in result.data["nodes"]}


def members(result):
    return {m["id"]: quantity(m["axial_force"]) for m in result.data["members"]}


def test_normal_pressure_on_the_sloping_member_matches_hand_statics():
    r = ok(truss, **APEX, member_pressure="ab,3 kN/m,normal,-")
    reaction = reactions(r)
    close(reaction["A"][0], -6000., rel=1e-9)
    close(reaction["A"][1], 8250., rel=1e-9)
    close(reaction["C"][1], 3750., rel=1e-9)
    force = members(r)
    close(force["bc"], -3750. * math.sqrt(20) / 2, rel=1e-9)
    close(force["ac"], 7500., rel=1e-9)
    close(quantity(r.data["applied_total_fx"]), 6000., rel=1e-9)
    close(quantity(r.data["applied_total_fy"]), -12000., rel=1e-9)
    assert not warned(r)
    load = r.data["member_pressure_loads"][0]
    assert load["member"] == "ab" and load["direction"] == "normal" and load["sign"] == "-"
    close(load["unit_vector"][0], 2 / math.sqrt(20), rel=1e-12)
    close(load["unit_vector"][1], -4 / math.sqrt(20), rel=1e-12)


def test_the_opposite_sign_is_suction_and_reverses_the_resultant():
    r = ok(truss, **APEX, member_pressure="ab,3 kN/m,normal,+")
    close(quantity(r.data["applied_total_fx"]), -6000., rel=1e-9)
    close(quantity(r.data["applied_total_fy"]), 12000., rel=1e-9)


def test_vertical_and_horizontal_directions_are_per_member_length():
    r = ok(truss, **APEX, member_pressure="ab,1 kN/m,vertical,-;bc,2 kN/m,horizontal,+")
    length = math.sqrt(20)
    close(quantity(r.data["applied_total_fy"]), -1000. * length, rel=1e-9)
    close(quantity(r.data["applied_total_fx"]), 2000. * length, rel=1e-9)


def test_a_vertical_only_version_of_the_same_load_is_flagged():
    vertical = ok(truss, **APEX, loads="A,0 N,-6 kN;B,0 N,-6 kN")
    notes = warned(vertical)
    assert len(notes) == 1 and "No horizontal load" in notes[0] and "normal to it" in notes[0] and "B" in notes[0]
    close(quantity(vertical.data["applied_total_fx"]), 0., abs=1e-12)
    # the correct version differs: no horizontal reaction is the signature of the missing component
    assert abs(reactions(vertical)["A"][0]) < 1e-6 < abs(reactions(ok(truss, **APEX, member_pressure="ab,3 kN/m,normal,-"))["A"][0])


@pytest.mark.parametrize("extra", [dict(loads="A,0 N,-6 kN;B,5 kN,-6 kN"), dict(loads="")])
def test_no_warning_when_a_horizontal_part_exists_or_nothing_is_loaded(extra):
    r = ok(truss, **APEX, **extra)
    assert not warned(r)


def test_ordinary_gravity_gives_no_warning():
    # a tie joint carries a horizontal bar
    assert not warned(ok(truss, **APEX, loads="C,0 N,-1 kN"))
    # a bracket tip: one sloping bar, one vertical bar
    bracket = ok(truss, nodes="a,0 m,0 m;b,2 m,0 m;c,2 m,1 m", members="p,a,b,200 GPa,100 mm^2;q,b,c,200 GPa,100 mm^2;r,a,c,200 GPa,100 mm^2",
                 supports="a,xy;b,y", loads="c,0 N,-1 kN")
    assert not warned(bracket)
    # a flat-topped truss: the loaded top joints carry horizontal chords
    flat = ok(truss, nodes="a,0 m,0 m;b,2 m,0 m;c,4 m,0 m;d,1 m,1 m;e,3 m,1 m",
              members="1,a,b,200 GPa,100 mm^2;2,b,c,200 GPa,100 mm^2;3,d,e,200 GPa,100 mm^2;4,a,d,200 GPa,100 mm^2;5,d,b,200 GPa,100 mm^2;6,b,e,200 GPa,100 mm^2;7,e,c,200 GPa,100 mm^2",
              supports="a,xy;c,y", loads="d,0 N,-1 kN;e,0 N,-1 kN")
    assert not warned(flat)


@pytest.mark.parametrize("bad,pointer", [
    ("zz,3 kN/m,normal,-", "/member_pressure/0/0"),
    ("ab,3 kN/m,sideways,-", "/member_pressure/0/2"),
    ("ab,3 kN/m,normal,x", "/member_pressure/0/3"),
    ("ab,3 kN,normal,-", "/member_pressure/0/1"),
    ("ab,3 kN/m,normal", "/member_pressure/0"),
    ("ab,3,normal,-", "/member_pressure/0/1"),
])
def test_member_pressure_refusals_point_at_the_field(bad, pointer):
    r = call(truss, **APEX, member_pressure=bad)
    assert not r.ok and r.error.details["param"] == pointer


def test_a_line_load_with_an_absurd_resultant_is_out_of_range():
    r = call(truss, **APEX, member_pressure="ab,1e12 N/m,normal,-")
    assert not r.ok and r.error.family == "input.out_of_range" and r.error.details["param"] == "/member_pressure/0/1"


def test_member_pressure_is_two_dimensional_only():
    r = call(truss, nodes="a,0 m,0 m,0 m;b,2 m,0 m,0 m", members="e,a,b,200 GPa,100 mm^2", supports="a,xyz;b,yz",
             dimension=3, member_pressure="e,1 kN/m,vertical,-")
    assert not r.ok and r.error.details["param"] == "/member_pressure"


def test_frame_warns_for_a_vertical_global_load_on_a_sloping_member_and_not_for_a_normal_one():
    base = dict(nodes="a,0 m,0 m;b,4 m,2 m", members="e,a,b,200 GPa,1000 mm^2,1e7 mm^4", supports="a,fixed")
    vertical = ok(frame, **base, member_loads="e,uniform,global,0 N/m,-3 kN/m")
    assert any("No horizontal load" in w for w in vertical.warnings)
    normal = ok(frame, **base, member_loads="e,uniform,local,0 N/m,-3 kN/m")
    assert not warned(normal)
    rafters = dict(nodes="a,0 m,0 m;b,4 m,2 m;c,8 m,0 m", members="e,a,b,200 GPa,1000 mm^2,1e7 mm^4;f,b,c,200 GPa,1000 mm^2,1e7 mm^4",
                   supports="a,pinned;c,roller_y")
    nodal = ok(frame, **rafters, loads="b,0 N,-1 kN,0 N*m")
    assert any("No horizontal load" in w and "'uniform,local'" in w for w in nodal.warnings)


def test_frame_beam_with_vertical_loads_gives_no_warning():
    r = ok(frame, **FRAME, loads="b,0 N,-1000 N,0 N*m")
    assert not warned(r)
