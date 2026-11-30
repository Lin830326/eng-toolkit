"""thermal_convection: natural_horizontal_plate (McAdams), solve_surface_temperature (wall balance) and the 'convection only' warning.

Every expected number is computed here from the published formulas with plain ``math`` (a fixed-point hand iteration for the wall
balance, a different method from the bisection in the tool), never from the tool's own output.  The last wall-balance test also
compares with the independent truth script of a user-acceptance scenario when scipy and that file are available.
"""

import importlib.util
import json
import math
from pathlib import Path

import pytest
from fastmcp import Client

from eng_toolkit.contract import ToolResult
from eng_toolkit.domains.thermal.convection import RADIATION_WARNING, convection
from eng_toolkit.gateway.server import gateway
from tests.thermal_testing import fails, ok, v

G = 9.80665
SIGMA = 5.670374419e-8
# air at a film temperature of 30 degC: k 0.0259 W/mK, rho 1.164 kg/m3, mu 1.872e-5 Pa s, cp 1007 J/kgK
AIR30 = dict(conductivity="0.0259 W/(m*K)", density="1.164 kg/m^3", dynamic_viscosity="1.872e-5 Pa*s", specific_heat="1007 J/(kg*K)")
K30, RHO30, MU30, CP30 = 0.0259, 1.164, 1.872e-5, 1007.0


def hand_ra(d_t, length, t_film, k, rho, mu, cp):
    """Ra = g beta dT L^3 rho^2 Pr / mu^2 with beta = 1/T_film (ideal gas) and Pr = cp mu / k."""
    return G * (1.0 / t_film) * d_t * length**3 * rho**2 * (cp * mu / k) / mu**2


# ---------------------------------------------------------------------------------------------- natural_horizontal_plate


def test_top_face_150_by_100_at_20_k_over_ambient_hand_calculation():
    # L = A/P = (0.15 * 0.10) / (2 (0.15 + 0.10)) = 0.015 / 0.5 = 0.030 m ; T_film = 303.15 K ; Pr = 1007 * 1.872e-5 / 0.0259 = 0.72784
    # Ra = 9.80665 / 303.15 * 20 * 0.03^3 * 1.164^2 * 0.72784 / (1.872e-5)^2 = 49157.1 (1e4 < Ra < 1e7: Nu = 0.54 Ra^(1/4))
    # Nu = 0.54 * 49157.1^0.25 = 0.54 * 14.8897 = 8.0406 ; h = Nu k / L = 8.0406 * 0.0259 / 0.03 = 6.9417 W/m2K
    ra = hand_ra(20.0, 0.03, 303.15, K30, RHO30, MU30, CP30)
    assert math.isclose(ra, 49157.15, rel_tol=1e-5)
    nu = 0.54 * ra**0.25
    h = nu * K30 / 0.03
    r = ok(convection, correlation="natural_horizontal_plate", length="150 mm", plate_width="100 mm", facing="up",
           surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    assert math.isclose(v(r, "rayleigh"), ra, rel_tol=1e-9)
    assert math.isclose(v(r, "nusselt"), nu, rel_tol=1e-9)
    assert math.isclose(v(r, "h"), h, rel_tol=1e-9)
    assert math.isclose(h, 6.9417, rel_tol=1e-4)
    assert math.isclose(v(r, "characteristic_length"), 30.0, rel_tol=1e-12)  # millimetre
    assert "0.54 Ra^(1/4)" in r.data["regime"]
    assert not any("outside" in w for w in r.warnings)
    assert RADIATION_WARNING in r.warnings  # no emissivity: convection only


def test_hot_face_down_is_the_0_27_branch_and_warns_below_its_range():
    # same Ra = 49157 (below 1e5, the lower limit of the facing-down correlation): Nu = 0.27 Ra^(1/4) = 4.0203, h = 3.4709 W/m2K
    ra = hand_ra(20.0, 0.03, 303.15, K30, RHO30, MU30, CP30)
    r = ok(convection, correlation="natural_horizontal_plate", length="150 mm", plate_width="100 mm", facing="down",
           surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    assert math.isclose(v(r, "nusselt"), 0.27 * ra**0.25, rel_tol=1e-9)
    assert math.isclose(v(r, "h"), 0.27 * ra**0.25 * K30 / 0.03, rel_tol=1e-9)
    assert any("outside 100000 .. 1e+10" in w or "outside 100000" in w for w in r.warnings)
    assert "0.27 Ra^(1/4)" in r.data["regime"]


def test_large_plate_switches_to_the_one_third_power_law_at_ra_above_1e7():
    # 1 m x 1 m: L = 1/4 m ; dT = 20 K -> Ra = 49157.15 * (0.25/0.03)^3 = 2.845e7 > 1e7: Nu = 0.15 Ra^(1/3)
    ra = hand_ra(20.0, 0.25, 303.15, K30, RHO30, MU30, CP30)
    assert 1e7 < ra < 1e11
    r = ok(convection, correlation="natural_horizontal_plate", length="1 m", plate_width="1 m", facing="up",
           surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    assert math.isclose(v(r, "nusselt"), 0.15 * ra ** (1.0 / 3.0), rel_tol=1e-9)
    assert "0.15 Ra^(1/3)" in r.data["regime"] and not any("outside" in w for w in r.warnings)
    # below 1e4 the laminar branch still answers but warns
    tiny = ok(convection, correlation="natural_horizontal_plate", length="10 mm", plate_width="10 mm", facing="up",
              surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    assert any("outside 10000 .. 1e+07" in w for w in tiny.warnings)


def test_cooled_surface_facing_up_uses_the_hot_facing_down_law():
    # a surface colder than the air: the fluid sinks off an upward face, the flow of a HOT face looking down
    cold_up = ok(convection, correlation="natural_horizontal_plate", length="150 mm", plate_width="100 mm", facing="up",
                 surface_temperature="0 degC", ambient_temperature="20 degC", **AIR30)
    t_film = 283.15
    ra = hand_ra(20.0, 0.03, t_film, K30, RHO30, MU30, CP30)
    assert math.isclose(v(cold_up, "nusselt"), 0.27 * ra**0.25, rel_tol=1e-9)
    assert "colder" in cold_up.data["facing_used"]


def test_horizontal_plate_refusals():
    base = dict(correlation="natural_horizontal_plate", length="150 mm", surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    fails(convection, "input.missing", "plate_width", **base, facing="up")
    fails(convection, "input.missing", "facing", **base, plate_width="100 mm")
    fails(convection, "input.invalid", "facing", **base, plate_width="100 mm", facing="sideways")
    fails(convection, "units.dimension_mismatch", "plate_width", **base, plate_width="100 kg", facing="up")
    fails(convection, "input.missing", "correlation", length="150 mm", **AIR30)
    fails(convection, "input.missing", "length", correlation="gnielinski", **AIR30)
    ignored = ok(convection, correlation="natural_vertical_plate", length="150 mm", plate_width="100 mm", facing="up",
                 surface_temperature="40 degC", ambient_temperature="20 degC", **AIR30)
    assert any("only used by natural_horizontal_plate" in w for w in ignored.warnings)


# ---------------------------------------------------------------------------------------------- convection only: radiation warning


@pytest.mark.parametrize("correlation, extra", [
    ("natural_vertical_plate", {"length": "100 mm"}),
    ("natural_vertical_plate_laminar", {"length": "100 mm"}),
    ("natural_channel", {"length": "100 mm", "fin_gap": "5 mm"}),
    ("natural_horizontal_cylinder", {"length": "30 mm"}),
])
def test_natural_results_say_convection_only_unless_an_emissivity_is_given(correlation, extra):
    args = dict(correlation=correlation, surface_temperature="82 degC", ambient_temperature="45 degC", **AIR30, **extra)
    bare = ok(convection, **args)
    assert RADIATION_WARNING in bare.warnings
    assert "radiation_estimate" not in bare.data
    with_e = ok(convection, **args, emissivity=0.85)
    assert RADIATION_WARNING not in with_e.warnings
    est = with_e.data["radiation_estimate"]
    # h_rad = e sigma (Ts^2 + Ta^2)(Ts + Ta), Ts = 355.15 K, Ta = 318.15 K
    ts, ta = 355.15, 318.15
    assert math.isclose(est["h_radiation_W_per_m2_K"], 0.85 * SIGMA * (ts**2 + ta**2) * (ts + ta), rel_tol=1e-9)
    assert math.isclose(v(with_e, "h"), v(bare, "h"), rel_tol=1e-12)  # h itself stays convection only
    assert est["emissivity"] == 0.85


def test_forced_convection_has_no_radiation_remark_and_ignores_the_emissivity():
    pipe = dict(correlation="gnielinski", length="50 mm", conductivity="0.6 W/(m*K)", density="1000 kg/m^3", dynamic_viscosity="1e-3 Pa*s",
                specific_heat="3000 J/(kg*K)", velocity="1 m/s")
    plain = ok(convection, **pipe)
    assert RADIATION_WARNING not in plain.warnings
    given = ok(convection, **pipe, emissivity=0.9)
    assert any("'emissivity' is only used for natural convection" in w for w in given.warnings)
    fails(convection, "input.invalid", "emissivity", **pipe, emissivity=1.5)
    fails(convection, "input.invalid", "emissivity", **pipe, emissivity=-0.2)


# ---------------------------------------------------------------------------------------------- solve_surface_temperature


def churchill_chu(ra, pr):
    return (0.825 + 0.387 * ra ** (1 / 6) / (1 + (0.492 / pr) ** (9 / 16)) ** (8 / 27)) ** 2


def hand_wall_temperature(power, vertical_height, vertical_area, top_a, top_b, emissivity, t_amb, k, rho, mu, cp):
    """Fixed-point hand iteration: Ts <- Ta + P / sum A (h_conv + h_rad) evaluated at the previous Ts (a different method from the tool's bisection)."""
    pr = cp * mu / k
    top_area = top_a * top_b
    l_top = top_area / (2 * (top_a + top_b))
    ts = t_amb + 30.0
    for _ in range(200):
        t_film = 0.5 * (ts + t_amb)
        ra_v = hand_ra(ts - t_amb, vertical_height, t_film, k, rho, mu, cp)
        ra_t = hand_ra(ts - t_amb, l_top, t_film, k, rho, mu, cp)
        h_v = churchill_chu(ra_v, pr) * k / vertical_height
        nu_t = 0.54 * ra_t**0.25 if ra_t <= 1e7 else 0.15 * ra_t ** (1 / 3)
        h_t = nu_t * k / l_top
        h_r = emissivity * SIGMA * (ts**2 + t_amb**2) * (ts + t_amb)
        new = t_amb + power / (vertical_area * (h_v + h_r) + top_area * (h_t + h_r))
        if abs(new - ts) < 1e-10:
            ts = new
            break
        ts = new
    return ts, dict(h_v=h_v, h_t=h_t, h_r=h_r, q_conv=(vertical_area * h_v + top_area * h_t) * (ts - t_amb), q_rad=(vertical_area + top_area) * h_r * (ts - t_amb))


BOX = dict(faces="vertical, 60 mm, 0.0456 m^2; up, 220 mm x 160 mm", power="48 W", ambient_temperature="40 degC", solve_surface_temperature=True)
# 220 x 160 x 60 mm box standing on a bench: four sides 2 (0.22 + 0.16) 0.06 = 0.0456 m2 (vertical, height 60 mm) and the lid 0.22 x 0.16
# the bottom does not exchange heat.  Air at the film temperature of each case, supplied by the caller.
AIR_BARE = dict(conductivity="0.0300 W/(m*K)", density="0.98 kg/m^3", dynamic_viscosity="2.05e-5 Pa*s", specific_heat="1007 J/(kg*K)")  # about 74 degC
AIR_PAINTED = dict(conductivity="0.0285 W/(m*K)", density="1.05 kg/m^3", dynamic_viscosity="1.95e-5 Pa*s", specific_heat="1007 J/(kg*K)")  # about 60 degC


@pytest.mark.parametrize("emissivity, air, numbers, t_prop", [(0.1, AIR_BARE, (0.0300, 0.98, 2.05e-5), "70 degC"), (0.9, AIR_PAINTED, (0.0285, 1.05, 1.95e-5), "60 degC")], ids=["bare", "painted"])
def test_wall_temperature_against_a_hand_iterated_solution(emissivity, air, numbers, t_prop):
    k, rho, mu = numbers
    ts_hand, parts = hand_wall_temperature(48.0, 0.06, 0.0456, 0.22, 0.16, emissivity, 313.15, k, rho, mu, 1007.0)
    r = ok(convection, **BOX, **air, emissivity=emissivity, property_temperature=t_prop)
    assert math.isclose(v(r, "surface_temperature") + 273.15, ts_hand, abs_tol=1e-4)  # same model, two solution methods
    assert math.isclose(v(r, "temperature_rise"), ts_hand - 313.15, abs_tol=1e-4)
    assert math.isclose(v(r, "heat_convection"), parts["q_conv"], rel_tol=1e-6)
    assert math.isclose(v(r, "heat_radiation"), parts["q_rad"], rel_tol=1e-6)
    assert math.isclose(v(r, "heat_convection") + v(r, "heat_radiation"), 48.0, rel_tol=1e-6)  # the energy balance closes
    assert math.isclose(v(r, "h_radiation"), parts["h_r"], rel_tol=1e-9)
    assert math.isclose(v(r, "convection_share"), parts["q_conv"] / 48.0, rel_tol=1e-6)
    assert abs(v(r, "power_residual")) < 1e-6 and r.data["solver"]["converged"] is True
    assert not any("film temperature" in w and "differs" in w for w in r.warnings)
    top = next(f for f in r.data["faces"] if f["orientation"] == "up")
    assert math.isclose(top["characteristic_length_m"], 0.22 * 0.16 / (2 * 0.38), rel_tol=1e-12)
    assert math.isclose(top["h_convection_W_per_m2_K"], parts["h_t"], rel_tol=1e-6)


def test_paint_lowers_the_wall_temperature_by_radiation_not_by_convection():
    bare = ok(convection, **BOX, **AIR_BARE, emissivity=0.1)
    black = ok(convection, **BOX, **AIR_BARE, emissivity=0.9)  # same air: only the finish differs
    assert v(black, "surface_temperature") < v(bare, "surface_temperature") - 15.0
    assert v(bare, "convection_share") > 0.85 and v(black, "convection_share") < 0.6
    assert v(black, "h_radiation") > 5.0 * v(bare, "h_radiation")


def _truth_module():
    path = Path(__file__).resolve().parents[1] / "uat" / "truth" / "H2_irfp4568_diecast_box.py"
    if not path.is_file():
        pytest.skip("the user-acceptance truth script is not in this checkout")
    pytest.importorskip("scipy")
    spec = importlib.util.spec_from_file_location("uat_truth_box", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("emissivity, air", [(0.1, AIR_BARE), (0.9, AIR_PAINTED)], ids=["bare", "painted"])
def test_wall_temperature_within_the_tolerance_of_an_independent_truth_script(emissivity, air):
    truth = _truth_module()
    rise_truth = truth.surface_temperature(emissivity) - truth.T_AIR  # Sutherland air properties, brentq, McAdams top, Churchill-Chu sides
    r = ok(convection, **BOX, **air, emissivity=emissivity)
    assert math.isclose(v(r, "temperature_rise"), rise_truth, rel_tol=0.05)  # the scenario's own tolerance is 15 %


def test_solve_refusals_and_warnings():
    base = {**BOX, **AIR_PAINTED, "emissivity": 0.9}
    fails(convection, "input.missing", "emissivity", **{**base, "emissivity": 0.0})
    fails(convection, "input.missing", "power", **{**base, "power": ""})
    fails(convection, "input.missing", "faces", **{**base, "faces": ""})
    fails(convection, "input.missing", "ambient_temperature", **{**base, "ambient_temperature": ""})
    fails(convection, "input.invalid", "faces", **{**base, "faces": "slanted, 60 mm, 0.05 m^2"})
    fails(convection, "input.invalid", "faces", **{**base, "faces": "vertical, 60 mm"})
    fails(convection, "input.invalid", "faces", **{**base, "faces": "up, 220 mm"})
    fails(convection, "units.dimension_mismatch", "faces", **{**base, "faces": "vertical, 60 kg, 0.05 m^2"})
    fails(convection, "input.invalid", "power", **{**base, "power": "-5 W"})
    fails(convection, "units.dimension_mismatch", "power", **{**base, "power": "48 m"})
    fails(convection, "input.invalid", "emissivity", **{**base, "emissivity": 1.4})
    # far more power than a small surface can shed below the temperature cap
    fails(convection, "input.out_of_range", "power", **{**base, "power": "1e8 W", "faces": "vertical, 10 mm, 0.0001 m^2"})
    # a film temperature far from the one the properties were taken at is flagged
    far = ok(convection, **base, property_temperature="20 degC")
    assert any("property_temperature" in w and "differs" in w for w in far.warnings)
    unspecified = ok(convection, **base)
    assert any("property_temperature not given" in w for w in unspecified.warnings)
    extra = ok(convection, **base, surface_temperature="90 degC", velocity="1 m/s", correlation="gnielinski")
    assert sum("not used with solve_surface_temperature" in w for w in extra.warnings) == 3
    assert RADIATION_WARNING not in extra.warnings
    # more power, hotter wall; a larger area, a cooler wall
    more = ok(convection, **{**base, "power": "96 W"})
    assert v(more, "surface_temperature") > v(unspecified, "surface_temperature")
    bigger = ok(convection, **{**base, "faces": "vertical, 60 mm, 0.0912 m^2; up, 220 mm x 160 mm"})
    assert v(bigger, "surface_temperature") < v(unspecified, "surface_temperature")
    # a given beta replaces the ideal-gas value
    with_beta = ok(convection, **base, expansion_coefficient="0.003 1/K")
    assert not any("ideal gas" in w for w in with_beta.warnings)


@pytest.mark.asyncio
async def test_solve_mode_over_mcp_returns_strict_json():
    async with Client(gateway) as client:
        tools = {t.name: t for t in await client.list_tools()}
        conv = tools["thermal_convection"]
        assert len(conv.description) < 1000
        assert all(len(p.get("description", "")) < 160 for p in conv.input_schema["properties"].values())
        reply = await client.call_tool("thermal_convection", {**BOX, **AIR_PAINTED, "emissivity": 0.9, "property_temperature": "60 degC"}, raise_on_error=False)
    for block in reply.content:
        json.loads(block.text, parse_constant=lambda name: (_ for _ in ()).throw(AssertionError(name)))
    result = ToolResult.model_validate(reply.structured_content)
    assert result.ok and result.review_status == "unreviewed"
    assert result.value.unit == "degree_Celsius" and 79.0 < result.value.quantity < 83.0
