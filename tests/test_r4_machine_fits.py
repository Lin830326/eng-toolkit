"""Round 4 (UAT round 3 judgments M1, M3, C3, H4): key design factor, helical gear forces and shaft reactions,
preloaded-bolt fatigue, the fatigue_sn warning, and the bearing-ring seat with thermal loosening.

Every expected number below is computed in the test from a named formula (hand statics, Shigley bolted-joint fatigue,
ISO 286 / ISO 492 tabulated deviations), never read back from the tool.
"""

import json
import math

import pytest

from eng_toolkit.contract import ToolResult
from eng_toolkit.domains.fatigue.sn import sn
from eng_toolkit.domains.machine.gear import gear
from eng_toolkit.domains.machine.key import key
from eng_toolkit.domains.mech.fasteners import bolt_check
from eng_toolkit.domains.metrology.tools import fit_limits
from eng_toolkit.units import ureg


def call(tool, **kwargs) -> ToolResult:
    result = getattr(tool, "fn", tool)(**kwargs)
    parsed = ToolResult.model_validate(json.loads(result.model_dump_json()))
    assert parsed.review_status == "unreviewed"
    return parsed


def ok(tool, **kwargs) -> ToolResult:
    r = call(tool, **kwargs)
    assert r.ok, r.error
    return r


def val(r, name, unit=None):
    out = r.values[name]
    return float(ureg.Quantity(out.quantity, out.unit).to(unit).magnitude) if unit else out.quantity


def refused(tool, family, param, **kwargs):
    r = call(tool, **kwargs)
    assert not r.ok and r.error.family == family, r.error
    assert r.error.details["param"] == param
    return r


# ----------------------------------------------------------------------------------------------- machine_key design factor
KEY = dict(joint_type="key", length="40 mm", torque="150 N*m", shaft_diameter="30 mm", width="8 mm", height="7 mm", yield_strength="300 MPa")


def test_key_minimum_lengths_scale_with_the_design_factor():
    # shear strength 0.577*300 = 173.1 MPa, crushing strength 300 MPa; T = 150 N*m = 150000 N*mm
    # l_shear = 2 T n/(d b S_s), l_crush = 2 T n/(d t sigma) with t = h/2 (the half height bears in the hub)
    for n in (1.0, 2.0, 2.5):
        r = ok(key, **KEY, design_factor=n)
        assert val(r, "minimum_length_shear", "mm") == pytest.approx(2 * 150000 * n / (30 * 8 * 173.1), rel=1e-9)
        assert val(r, "minimum_length_bearing", "mm") == pytest.approx(2 * 150000 * n / (30 * 3.5 * 300), rel=1e-9)
        assert val(r, "design_factor") == n
        assert r.data["minimum_length_basis"] == f"minimum lengths at design factor {n:g}"
    # the safety factors do not change: strength/stress, no factor built in (the judge's trap: the assistant believed the tool applied 2)
    base, doubled = ok(key, **KEY), ok(key, **KEY, design_factor=2)
    assert val(base, "bearing_safety_factor") == val(doubled, "bearing_safety_factor") == pytest.approx(300 / (4 * 150000 / (30 * 7 * 40)))


def test_key_without_a_design_factor_says_that_none_was_applied():
    r = ok(key, **KEY)
    assert any("No design factor applied" in w and "safety factor 1" in w for w in r.warnings)
    assert "design factor 1" in r.data["minimum_length_basis"]
    assert not any("No design factor applied" in w for w in ok(key, **KEY, design_factor=2).warnings)


def test_key_description_no_longer_calls_the_strengths_allowables():
    r = ok(key, **KEY)
    assert "Strength inputs are allowable stresses" not in r.data["assumptions"]
    assert "not allowables" in r.data["assumptions"]


def test_spline_design_torque_capacity_divides_by_the_factor():
    spline = dict(joint_type="straight_spline", length="30 mm", torque="100 N*m", tooth_count=6, mean_radius="12 mm", tooth_height="3 mm", allowable_pressure="80 MPa")
    r = ok(key, **spline, design_factor=2)
    capacity = 6 * 80 * 30 * 3 * 12 * 0.75 / 1000  # n p L h r f in N*m
    assert val(r, "torque_capacity", "N*m") == pytest.approx(capacity)
    assert val(r, "design_torque_capacity", "N*m") == pytest.approx(capacity / 2)


def test_key_refuses_a_design_factor_below_one():
    refused(key, "input.invalid", "/design_factor", **KEY, design_factor=0.5)


# ----------------------------------------------------------------------------------------------- machine_gear: helical forces and reactions
# Pinion 21 teeth, wheel 63, normal module 3 mm, normal pressure angle 20 deg, helix 14 deg, pinion torque 320 N*m.
BETA, ALPHA_N, MN = math.radians(14), math.radians(20), 3.0
D1 = 21 * MN / math.cos(BETA)
D2 = 63 * MN / math.cos(BETA)
WT = 2 * 320000 / D1
WR = WT * math.tan(ALPHA_N) / math.cos(BETA)
WA = WT * math.tan(BETA)
HELICAL = dict(teeth_1=21, teeth_2=63, face_width="30 mm", module="3 mm", helix_angle="14 deg", torque="320 N*m")


def test_helical_forces_follow_the_standard_formulas():
    r = ok(gear, **HELICAL)
    assert val(r, "pitch_diameter_1", "mm") == pytest.approx(D1)  # d = z m_n/cos(beta), not z m_n
    assert val(r, "pitch_diameter_2", "mm") == pytest.approx(D2)
    assert val(r, "tangential_force", "N") == pytest.approx(WT)
    assert val(r, "radial_force", "N") == pytest.approx(WR)  # Wt tan(alpha_n)/cos(beta), NOT the spur value Wt tan(alpha_n)
    assert val(r, "axial_force", "N") == pytest.approx(WA)  # Wt tan(beta)
    assert val(r, "radial_force", "N") > WT * math.tan(ALPHA_N)
    # force triangle: the resultant of Wt, Wr, Wa is the normal tooth force Wt/(cos(alpha_n) cos(beta))
    assert math.sqrt(WT**2 + WR**2 + WA**2) == pytest.approx(WT / (math.cos(ALPHA_N) * math.cos(BETA)))
    assert val(r, "transverse_module", "mm") == pytest.approx(MN / math.cos(BETA))
    assert any("Helical gear" in w for w in r.warnings)


def test_spur_is_unchanged_by_the_helix_parameter_default():
    r = ok(gear, teeth_1=21, teeth_2=63, face_width="30 mm", module="3 mm", torque="320 N*m")
    assert val(r, "pitch_diameter_1", "mm") == pytest.approx(63.0)
    assert val(r, "radial_force", "N") == pytest.approx(2 * 320000 / 63 * math.tan(ALPHA_N))
    assert val(r, "axial_force", "N") == 0.0 and "bending_stress_1" in r.values


def test_helical_gear_refuses_stress_inputs_it_cannot_evaluate():
    refused(gear, "input.invalid", "/helix_angle", **HELICAL, allowable_bending="200 MPa")


L, A_POS = 280.0, 95.0


def shaft_hand_statics(direction_sign, radius):
    """Free-body statics of the radial plane (z up, mesh point on +z, Wr toward -z, Wa along +x for 'toward_B')."""
    couple = direction_sign * WA * radius  # moment of Wa about the shaft axis at the mesh point r
    r_a = (WR * (L - A_POS) - couple) / L  # moments about B
    r_b = (WR * A_POS + couple) / L  # moments about A
    assert r_a + r_b == pytest.approx(WR)  # vertical equilibrium
    m_left = r_a * A_POS  # cut just left of the gear, left free body
    m_right = r_b * (L - A_POS)  # cut just right of the gear, right free body
    return r_a, r_b, m_left, m_right, couple


@pytest.mark.parametrize("direction, sign", [("toward_B", 1.0), ("toward_A", -1.0)])
def test_shaft_reactions_with_the_axial_couple_match_hand_statics(direction, sign):
    r = ok(gear, **HELICAL, shaft_gear=2, support_span="280 mm", gear_position="95 mm", axial_direction=direction)
    rad = D2 / 2
    r_a, r_b, m_left, m_right, couple = shaft_hand_statics(sign, rad)
    assert val(r, "axial_couple", "N*mm") == pytest.approx(abs(couple))
    assert val(r, "reaction_a_radial", "N") == pytest.approx(r_a)
    assert val(r, "reaction_b_radial", "N") == pytest.approx(r_b)
    assert val(r, "moment_radial_left", "N*mm") == pytest.approx(m_left)
    assert val(r, "moment_radial_right", "N*mm") == pytest.approx(m_right)
    assert val(r, "moment_radial_right", "N*mm") - val(r, "moment_radial_left", "N*mm") == pytest.approx(couple)  # the jump
    # tangential plane: simple span, no couple
    assert val(r, "reaction_a_tangential", "N") == pytest.approx(WT * (L - A_POS) / L)
    assert val(r, "reaction_b_tangential", "N") == pytest.approx(WT * A_POS / L)
    m_t = WT * A_POS * (L - A_POS) / L
    assert val(r, "moment_tangential", "N*mm") == pytest.approx(m_t)
    assert val(r, "moment_resultant_left", "N*mm") == pytest.approx(math.hypot(m_t, m_left))
    assert val(r, "moment_resultant_right", "N*mm") == pytest.approx(math.hypot(m_t, m_right))
    assert val(r, "moment_resultant_max", "N*mm") == pytest.approx(max(math.hypot(m_t, m_left), math.hypot(m_t, m_right)))
    assert val(r, "shaft_torque", "N*mm") == pytest.approx(WT * rad)  # torque carried by the wheel shaft
    assert r.data["shaft_reactions"]["axial_direction"] == direction


def test_the_direction_of_the_couple_changes_the_worse_side():
    to_b = ok(gear, **HELICAL, shaft_gear=2, support_span="280 mm", gear_position="95 mm", axial_direction="toward_B")
    to_a = ok(gear, **HELICAL, shaft_gear=2, support_span="280 mm", gear_position="95 mm", axial_direction="toward_A")
    assert val(to_b, "moment_resultant_max", "N*mm") != pytest.approx(val(to_a, "moment_resultant_max", "N*mm"), rel=0.02)
    # a spur-style hand calculation without the couple underestimates the worse case
    no_couple = math.hypot(WT * A_POS * (L - A_POS) / L, WR * A_POS * (L - A_POS) / L)
    assert max(val(to_b, "moment_resultant_max", "N*mm"), val(to_a, "moment_resultant_max", "N*mm")) > no_couple * 1.1


def test_shaft_reactions_refuse_to_guess_the_axial_direction():
    refused(gear, "input.missing", "/axial_direction", **HELICAL, support_span="280 mm", gear_position="95 mm")
    refused(gear, "input.out_of_range", "/gear_position", **HELICAL, support_span="280 mm", gear_position="300 mm", axial_direction="toward_B")
    refused(gear, "input.invalid", "/gear_position", **HELICAL, support_span="280 mm", axial_direction="toward_B")


def test_spur_shaft_reactions_need_no_direction():
    r = ok(gear, teeth_1=21, teeth_2=63, face_width="30 mm", module="3 mm", torque="320 N*m", support_span="280 mm", gear_position="95 mm")
    wr = 2 * 320000 / 63 * math.tan(ALPHA_N)
    assert val(r, "reaction_b_radial", "N") == pytest.approx(wr * 95 / 280)
    assert val(r, "axial_couple", "N*mm") == 0.0


# ----------------------------------------------------------------------------------------------- mech_bolt_check preload fatigue
# M12 coarse (P = 1.75 mm), class 10.9: Sut = 1000 MPa; preload 45 kN; C = 0.2; Se = 150 MPa (already with the thread notch).
AT = math.pi / 4 * (12 - 0.9382 * 1.75) ** 2
FI, SUT, SE, C = 45000.0, 1000.0, 150.0, 0.2
BOLT = dict(diameter="12 mm", preload="45 kN", property_class="10.9", proof_strength="830 MPa", joint_stiffness_ratio=C, endurance_limit="150 MPa")


def test_bolt_fatigue_goodman_matches_the_shigley_hand_calculation():
    r = ok(bolt_check, **BOLT, external_load_max="9 kN")
    si = FI / AT
    sa = C * 9000 / (2 * AT)
    sm = si + C * 9000 / (2 * AT)
    assert val(r, "preload_stress", "MPa") == pytest.approx(si)
    assert val(r, "bolt_alternating_stress", "MPa") == pytest.approx(sa)
    assert val(r, "bolt_mean_stress", "MPa") == pytest.approx(sm)
    n = SE * (SUT - si) / (SUT * sa + SE * (sm - si))  # Shigley: n_f = Se (Sut - si)/(Sut sa + Se (sm - si))
    assert val(r, "fatigue_safety_factor") == pytest.approx(n)
    assert 5.5 < n < 5.9
    assert val(r, "separation_load", "N") == pytest.approx(FI / (1 - C))  # P at which the clamped parts separate
    assert val(r, "separation_safety_factor") == pytest.approx(FI / (1 - C) / 9000)
    assert val(r, "peak_bolt_load", "N") == pytest.approx(FI + C * 9000)
    # the trap: plain Se/sa ignores the preload mean and is about 2.5 times the true factor here
    assert SE / sa > 2 * n
    assert "no Kf is applied again" in r.data["preload_fatigue"]["endurance_limit_note"]
    assert r.data["preload_fatigue"]["joint_stiffness_ratio_source"] == "given by the caller (not estimated)"


def goodman_by_load_line(si, sa, d_sigma):
    """n by bisection: the point (si + n d, n sa) of the load line from (si, 0) lies on the Goodman line."""
    lo, hi = 0.0, 1e6
    for _ in range(200):
        mid = (lo + hi) / 2
        inside = (mid * sa) / SE + (si + mid * d_sigma) / SUT < 1
        lo, hi = (mid, hi) if inside else (lo, mid)
    return lo


def test_bolt_fatigue_with_a_minimum_load_uses_the_load_line_from_the_preload():
    r = ok(bolt_check, **BOLT, external_load_min="3 kN", external_load_max="9 kN")
    si = FI / AT
    sa = C * (9000 - 3000) / (2 * AT)
    d_sigma = C * (9000 + 3000) / (2 * AT)
    assert val(r, "bolt_alternating_stress", "MPa") == pytest.approx(sa)
    assert val(r, "bolt_mean_stress", "MPa") == pytest.approx(si + d_sigma)
    assert val(r, "fatigue_safety_factor") == pytest.approx(goodman_by_load_line(si, sa, d_sigma), rel=1e-9)


def test_bolt_fatigue_gerber_matches_shigley_closed_form_and_the_bisection():
    r = ok(bolt_check, **BOLT, external_load_max="9 kN", mean_method="gerber")
    si, sa = FI / AT, C * 9000 / (2 * AT)
    # Shigley closed form for Pmin = 0 (sigma_m - sigma_i = sigma_a): n = [Sut sqrt(Sut^2 + 4 Se (Se + si)) - Sut^2 - 2 si Se]/(2 sa Se)
    closed = (SUT * math.sqrt(SUT**2 + 4 * SE * (SE + si)) - SUT**2 - 2 * si * SE) / (2 * sa * SE)
    assert val(r, "fatigue_safety_factor") == pytest.approx(closed, rel=1e-9)
    goodman = ok(bolt_check, **BOLT, external_load_max="9 kN")
    assert val(r, "fatigue_safety_factor") > val(goodman, "fatigue_safety_factor")  # Gerber is the less conservative curve


def test_bolt_fatigue_reports_a_joint_that_separates_and_gives_no_factor():
    r = ok(bolt_check, **BOLT, external_load_max="60 kN")  # separation load 45/(1-0.2) = 56.25 kN
    assert "fatigue_safety_factor" not in r.values
    assert val(r, "separation_safety_factor") < 1
    assert any("joint opens" in w for w in r.warnings) and r.data["preload_fatigue"]["separates"] is True


def test_bolt_fatigue_never_guesses_the_stiffness_ratio_or_the_endurance_limit():
    base = dict(diameter="12 mm", preload="45 kN", property_class="10.9", external_load_max="9 kN")
    refused(bolt_check, "input.missing", "/joint_stiffness_ratio", **base, endurance_limit="150 MPa")
    refused(bolt_check, "input.missing", "/endurance_limit", **base, joint_stiffness_ratio=0.2)
    refused(bolt_check, "input.missing", "/external_load_max", diameter="12 mm", preload="45 kN", joint_stiffness_ratio=0.2, endurance_limit="150 MPa")
    refused(bolt_check, "input.invalid", "/joint_stiffness_ratio", **base, endurance_limit="150 MPa", joint_stiffness_ratio=1.0)


def test_bolt_check_without_the_block_is_unchanged():
    r = ok(bolt_check, diameter="12 mm", preload="45 kN", property_class="10.9", proof_strength="830 MPa")
    assert "fatigue_safety_factor" not in r.values and "preload_fatigue" not in r.data


# ----------------------------------------------------------------------------------------------- fatigue_sn warning wording
def test_sn_warning_is_one_clear_sentence_and_points_to_the_bolt_tool():
    r = ok(sn, mode="correction", alternating_stress="3 MPa", mean_stress="400 MPa", mean_method="none", endurance_limit="130 MPa")
    warning = next(w for w in r.warnings if "scale together" in w)
    assert warning.startswith("Mean and alternating stress are assumed to scale together")
    assert "preloaded bolts the result is not valid: use mech_bolt_check preload fatigue" in warning
    for banned in ("conservative", "too low", "several times"):
        assert banned not in warning and banned not in r.data["assumptions"]
    assert "mech_bolt_check preload fatigue" in r.data["assumptions"]
    assert "ignores the mean stress" in warning  # mean_method none


# ----------------------------------------------------------------------------------------------- metrology_fit_limits: bearing rings
# ISO 286 deviations for 50-80 mm (hand, micrometres): H7 +30/0, K7 +9/-21, M7 0/-30. ISO 492 normal class outside diameter 50-80: 0/-13.
# 30-50 mm: k5 +13/+2, bore normal 0/-12, class 6 0/-10.
FIT_OUTER = dict(nominal="52 mm", bearing_ring="outer")


def test_outer_ring_seat_limits_against_k7_and_h7():
    k7 = ok(fit_limits, **FIT_OUTER, fit="K7")
    assert val(k7, "min_clearance") * 1000 == pytest.approx(-21)  # EI_housing - es_ring = -21 - 0
    assert val(k7, "max_clearance") * 1000 == pytest.approx(22)  # ES_housing - ei_ring = 9 - (-13)
    assert k7.data["fit_type"] == "transition"
    h7 = ok(fit_limits, **FIT_OUTER, fit="H7")
    assert (val(h7, "min_clearance") * 1000, val(h7, "max_clearance") * 1000) == (pytest.approx(0), pytest.approx(43))
    m7 = ok(fit_limits, **FIT_OUTER, fit="M7")
    assert val(m7, "min_clearance") * 1000 == pytest.approx(-30) and val(m7, "max_clearance") * 1000 == pytest.approx(13)  # tighter than K7
    assert "from memory" in k7.data["ring_tolerance_source"] and "verify against the catalogue" in k7.data["ring_tolerance_source"]


def test_an_aluminium_housing_loosens_the_outer_ring_and_h7_is_the_wrong_direction():
    kwargs = dict(**FIT_OUTER, delta_t="50 K", housing_alpha="23.6e-6 1/K")
    change_um = (23.6e-6 - 12e-6) * 52 * 50 * 1000  # (alpha_housing - alpha_steel) D dT = 30.16 um
    k7, h7, m7 = (ok(fit_limits, **kwargs, fit=fit) for fit in ("K7", "H7", "M7"))
    assert val(k7, "thermal_clearance_change") * 1000 == pytest.approx(change_um)
    assert val(k7, "min_clearance_warm") * 1000 == pytest.approx(-21 + change_um)
    assert val(k7, "max_clearance_warm") * 1000 == pytest.approx(22 + change_um)
    assert val(h7, "min_clearance_warm") * 1000 == pytest.approx(change_um)
    assert val(h7, "max_clearance_warm") * 1000 == pytest.approx(43 + change_um)
    # warm, every class is looser than at assembly, H7 is the loosest and M7 the tightest: choose tighter, never looser
    assert val(h7, "min_clearance_warm") > val(k7, "min_clearance_warm") > val(m7, "min_clearance_warm")
    assert val(m7, "min_clearance_warm") * 1000 == pytest.approx(-30 + change_um)
    assert k7.data["fit_type_warm"] == "clearance" and "(alpha_housing - alpha_ring) * D * dT" in k7.data["thermal_formula"]


def test_inner_ring_seat_with_a_class_6_and_a_steel_shaft():
    p0 = ok(fit_limits, nominal="40 mm", bearing_ring="inner", fit="k5")
    assert val(p0, "min_clearance") * 1000 == pytest.approx(-12 - 13)  # ei_ring - es_shaft
    assert val(p0, "max_clearance") * 1000 == pytest.approx(0 - 2)  # es_ring - ei_shaft
    assert p0.data["fit_type"] == "interference"
    p6 = ok(fit_limits, nominal="40 mm", bearing_ring="inner", fit="k5", ring_class="P6")
    assert val(p6, "min_clearance") * 1000 == pytest.approx(-10 - 13)
    # a hotter shaft of a lighter alloy grows more than the ring and tightens the seat: (alpha_ring - alpha_shaft) d dT
    warm = ok(fit_limits, nominal="40 mm", bearing_ring="inner", fit="k5", delta_t="60 K", shaft_alpha="23.6e-6 1/K")
    assert val(warm, "thermal_clearance_change") * 1000 == pytest.approx((12e-6 - 23.6e-6) * 40 * 60 * 1000)


def test_a_size_outside_the_checked_table_needs_the_catalogue_deviations():
    refused(fit_limits, "input.out_of_range", "/nominal", nominal="12 mm", bearing_ring="outer", fit="K7")
    r = ok(fit_limits, nominal="12 mm", bearing_ring="outer", fit="K7", ring_deviation_upper="0 um", ring_deviation_lower="-8 um")
    assert val(r, "min_clearance") * 1000 == pytest.approx(-12) and val(r, "max_clearance") * 1000 == pytest.approx(6 + 8)  # K7 10-18: +6/-12
    assert r.data["ring_tolerance_source"].startswith("caller-supplied")


def test_the_warm_limits_never_assume_a_temperature_rise():
    refused(fit_limits, "input.missing", "/housing_alpha", **FIT_OUTER, fit="K7", delta_t="50 K")
    refused(fit_limits, "input.missing", "/delta_t", **FIT_OUTER, fit="K7", housing_alpha="23.6e-6 1/K")
    refused(fit_limits, "input.invalid", "/delta_t", **FIT_OUTER, fit="K7", delta_t="50 degC", housing_alpha="23.6e-6 1/K")
    refused(fit_limits, "input.invalid", "/shaft_alpha", **FIT_OUTER, fit="K7", delta_t="50 K", shaft_alpha="12e-6 1/K")


def test_bearing_ring_mode_takes_one_class_and_the_plain_pair_mode_refuses_ring_arguments():
    refused(fit_limits, "input.invalid", "/fit", **FIT_OUTER, fit="H7/h6")
    refused(fit_limits, "input.invalid", "/delta_t", nominal="52 mm", fit="H7/h6", delta_t="50 K")
    plain = ok(fit_limits, nominal="52 mm", fit="K7/h6")  # the table pair is unchanged: -21 .. +28
    assert (val(plain, "min_clearance") * 1000, val(plain, "max_clearance") * 1000) == (pytest.approx(-21), pytest.approx(28))


def test_shaft_reactions_agree_with_a_frame_analysis_of_the_same_shaft():
    # Second engine: the moments of this shaft (z 58 wheel, m_n 3, beta 12 deg, 600 N*m, supports 260 mm apart, gear 100 mm from A) were
    # produced earlier by one structures_frame run per plane (pinned/roller supports, nodal force and couple at the gear):
    # tangential 415.1 N*m; radial 203.5 | 76.0 N*m (couple one way) and 105.4 | 232.9 N*m (couple the other way).
    base = dict(teeth_1=58, teeth_2=19, face_width="60 mm", module="3 mm", helix_angle="12 deg", torque="600 N*m", support_span="260 mm", gear_position="100 mm")
    to_a = ok(gear, **base, axial_direction="toward_A")
    to_b = ok(gear, **base, axial_direction="toward_B")
    assert val(to_a, "moment_tangential", "N*m") == pytest.approx(415.1, abs=0.06)
    assert val(to_a, "moment_radial_left", "N*m") == pytest.approx(203.5, abs=0.06) and val(to_a, "moment_radial_right", "N*m") == pytest.approx(76.0, abs=0.06)
    assert val(to_b, "moment_radial_left", "N*m") == pytest.approx(105.4, abs=0.06) and val(to_b, "moment_radial_right", "N*m") == pytest.approx(232.9, abs=0.06)
