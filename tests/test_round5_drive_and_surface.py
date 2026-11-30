"""Round 5: a belt's non-lifting mass and the standstill holding torque (electric_drive_sizing), and a face's own emissivity
(thermal_convection solve_surface_temperature). Every expected number is a hand calculation, not the tool's own output."""

import math

import pytest

from eng_toolkit.domains.electric.drive_sizing import drive_sizing
from eng_toolkit.domains.thermal.convection import convection
from eng_toolkit.units import UnitsError
from tests import electric_testing as el
from tests import thermal_testing as th

G = 9.80665
SIGMA = 5.670374419e-8

# an inclined belt conveyor: 450 kg carried + 180 kg of belt and rollers, 15 deg, 125 mm drum, 30:1, eta 0.92
CONVEYOR = dict(model="belt", load_mass="630 kg", gravity_angle="15 deg", radius="125 mm", gear_ratio=30, efficiency=0.92,
                coulomb_friction="208.9 N", profile="10 s,0.5 m/s,0.5 m/s,0 N")
LIFT_N = 450 * G * math.sin(math.radians(15))        # the carried mass only
ALL_N = 630 * G * math.sin(math.radians(15))         # what the tool used to lift


def test_non_lifting_mass_removes_the_belts_gravity_but_keeps_its_inertia():
    with_belt = el.ok(drive_sizing, **CONVEYOR, non_lifting_mass="180 kg")
    without = el.ok(drive_sizing, **CONVEYOR)
    # steady running at constant speed: T = (lifted weight + friction) r / (k eta)
    expected = (LIFT_N + 208.9) * 0.125 / (30 * 0.92)
    el.close(el.v(with_belt, "peak_torque_without_rotor", "N*m"), expected, rel=1e-9)
    el.close(el.v(without, "peak_torque_without_rotor", "N*m"), (ALL_N + 208.9) * 0.125 / (30 * 0.92), rel=1e-9)
    assert el.v(with_belt, "peak_torque_without_rotor", "N*m") < 0.8 * el.v(without, "peak_torque_without_rotor", "N*m")
    # the inertia still uses the whole 630 kg: reflected mass m r^2 / k^2 (kg*m^2)
    el.close(el.v(with_belt, "reflected_load_inertia", "kg*m^2"), 630 * 0.125**2 / 30**2, rel=1e-12)


def test_a_slope_with_no_non_lifting_mass_warns_that_the_whole_mass_lifts():
    warned = el.ok(drive_sizing, **CONVEYOR)
    assert any("non_lifting_mass" in w and "return strand" in w for w in warned.warnings)
    given = el.ok(drive_sizing, **CONVEYOR, non_lifting_mass="180 kg")
    assert not any("lifts the whole load_mass" in w for w in given.warnings)


def test_holding_torque_at_the_motor_shaft_by_hand_statics():
    r = el.ok(drive_sizing, **CONVEYOR, non_lifting_mass="180 kg")
    to_motor = 0.125 / 30
    eta_back = 2 - 1 / 0.92  # the usual back-driving approximation
    el.close(el.v(r, "holding_torque_motor_back_driven", "N*m"), LIFT_N * to_motor * eta_back, rel=1e-9)
    el.close(el.v(r, "holding_torque_motor_conservative", "N*m"), LIFT_N * to_motor / 0.92, rel=1e-9)
    el.close(el.v(r, "holding_torque_motor_with_friction_credit", "N*m"), (LIFT_N - 208.9) * to_motor * eta_back, rel=1e-9)
    # friction helps: the credited value is the smallest, the 1/eta value the largest
    assert (el.v(r, "holding_torque_motor_with_friction_credit", "N*m") < el.v(r, "holding_torque_motor_back_driven", "N*m")
            < el.v(r, "holding_torque_motor_conservative", "N*m"))
    assert r.data["holding"]["self_locking"] is False
    assert any("V/f inverter" in w and "does not lock" in w for w in r.warnings)


def test_a_worm_like_efficiency_below_one_half_is_self_locking():
    r = el.ok(drive_sizing, **{**CONVEYOR, "efficiency": 0.4}, non_lifting_mass="180 kg")
    assert r.data["holding"]["self_locking"] is True
    assert el.v(r, "holding_torque_motor_back_driven", "N*m") == 0.0  # 2 - 1/0.4 < 0
    assert any("locks when back-driven" in w for w in r.warnings)


def test_friction_larger_than_the_pull_leaves_no_holding_torque_to_credit():
    r = el.ok(drive_sizing, **{**CONVEYOR, "coulomb_friction": "5000 N"}, non_lifting_mass="180 kg")
    assert el.v(r, "holding_torque_motor_with_friction_credit", "N*m") == 0.0


@pytest.mark.parametrize("kwargs, param", [
    (dict(non_lifting_mass="700 kg"), "/non_lifting_mass"),            # more than load_mass
    (dict(non_lifting_mass="180 kg", gravity_angle=""), "/non_lifting_mass"),  # no slope: nothing to cancel
])
def test_non_lifting_mass_is_refused_where_it_means_nothing(kwargs, param):
    r = el.call(drive_sizing, **{**CONVEYOR, **kwargs})
    assert not r.ok and r.error.family == "input.invalid" and r.error.details["param"] == param


def test_non_lifting_mass_is_refused_for_a_rotary_drive():
    r = el.call(drive_sizing, model="rotary", load_inertia="1 kg*m^2", profile="1 s,0 rad/s,1 rad/s,0 N*m", non_lifting_mass="1 kg")
    assert not r.ok and r.error.details["param"] == "/non_lifting_mass"


# --- per-face emissivity -------------------------------------------------------------------------------------------------

AIR = dict(conductivity="0.0275 W/(m*K)", density="1.09 kg/m^3", dynamic_viscosity="1.97e-5 Pa*s", prandtl=0.71,
           solve_surface_temperature=True, power="10 W", ambient_temperature="40 degC")
BOX = "vertical, 120 mm, 0.024 m^2; vertical, 120 mm, 0.024 m^2; vertical, 120 mm, 0.015 m^2; vertical, 120 mm, 0.015 m^2; up, 200 mm x 75 mm"


def surface(faces, emissivity=0.0):
    r = th.ok(convection, faces=faces, emissivity=emissivity, **AIR)
    return r, th.v(r, "surface_temperature")


def test_a_face_that_repeats_the_default_changes_nothing():
    _, plain = surface(BOX, 0.25)
    _, same = surface(BOX.replace("0.015 m^2;", "0.015 m^2, eps 0.25;"), 0.25)
    assert same == pytest.approx(plain, abs=1e-9)


def test_per_face_emissivity_balances_the_heat_face_by_face_and_sits_between_the_two_uniform_cases():
    mixed_faces = BOX.replace("0.015 m^2;", "0.015 m^2, eps 0.9;")
    r, mixed = surface(mixed_faces, 0.25)
    _, low = surface(BOX, 0.25)
    _, high = surface(BOX, 0.9)
    assert high < mixed < low  # a part of the box radiates well: cooler than all-nickel, hotter than all-painted
    # independent energy balance from the returned face data: sum of A (h_conv + e sigma (Ts^2+Ta^2)(Ts+Ta)) (Ts - Ta) = P
    ts, ta = th.v(r, "surface_temperature") + 273.15, 313.15
    areas = [0.024, 0.024, 0.015, 0.015, 0.2 * 0.075]
    total = 0.0
    for area, face in zip(areas, r.data["faces"]):
        h_rad = face["emissivity"] * SIGMA * (ts * ts + ta * ta) * (ts + ta)
        assert face["h_radiation_W_per_m2_K"] == pytest.approx(h_rad, rel=1e-9)
        total += area * (face["h_convection_W_per_m2_K"] + h_rad) * (ts - ta)
    assert total == pytest.approx(10.0, rel=1e-6)
    assert [f["emissivity"] for f in r.data["faces"]] == [0.25, 0.25, 0.9, 0.9, 0.25]
    # the reported mean radiation coefficient is the area-weighted one
    mean = sum(a * f["h_radiation_W_per_m2_K"] for a, f in zip(areas, r.data["faces"])) / sum(areas)
    assert th.v(r, "h_radiation") == pytest.approx(mean, rel=1e-9)


def test_every_face_with_its_own_emissivity_needs_no_default():
    own = "; ".join(f"{part}, eps 0.9" for part in BOX.split("; "))
    _, uniform = surface(BOX, 0.9)
    _, solved = surface(own)
    assert solved == pytest.approx(uniform, abs=1e-9)


def test_a_face_without_emissivity_and_no_default_asks_for_the_finish():
    r = th.fails(convection, "input.missing", "emissivity", faces=BOX.replace("0.015 m^2;", "0.015 m^2, eps 0.9;"), **AIR)
    assert "surface finish" in r.error.message


@pytest.mark.parametrize("bad", ["eps 1.5", "eps 0", "eps abc", "emissivity -0.2"])
def test_a_face_emissivity_outside_0_to_1_is_refused(bad):
    th.fails(convection, "input.invalid", "faces", faces=f"vertical, 120 mm, 0.024 m^2, {bad}", emissivity=0.5, **AIR)


def test_parse_faces_reads_the_horizontal_form_too():
    from eng_toolkit.domains.thermal._surface import parse_faces

    faces = parse_faces("up, 200 mm x 75 mm, eps 0.3; vertical, 0.1 m, 0.02 m^2")
    assert [f.emissivity for f in faces] == [0.3, None]
    with pytest.raises(UnitsError):
        parse_faces("up, 200 mm x 75 mm, eps 2")


def test_a_default_emissivity_comes_back_with_a_warning_to_confirm_the_finish():
    r, _ = surface(BOX, 0.9)
    assert any("not a tool result" in w and "do not default plastic to 0.9" in w for w in r.warnings)
    own = "; ".join(f"{part}, eps 0.9" for part in BOX.split("; "))
    r2, _ = surface(own)
    assert not any("not a tool result" in w for w in r2.warnings)  # every face states its own value


def test_server_rule_two_names_the_surface_finish():
    from eng_toolkit.gateway.server import INSTRUCTIONS, MAX_INSTRUCTIONS_BYTES

    assert "surface finish (emissivity)" in INSTRUCTIONS and len(INSTRUCTIONS.encode()) <= MAX_INSTRUCTIONS_BYTES
