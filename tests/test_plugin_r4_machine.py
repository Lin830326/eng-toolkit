"""Round 4 plugin text for the machine, tolerancing and fatigue lines: the rules the UAT round 3 judges asked for,
and the worked numbers of the skills, each recomputed by an in-process call."""

from pathlib import Path

import pytest

from eng_toolkit.domains.machine.gear import gear
from eng_toolkit.domains.machine.key import key
from eng_toolkit.domains.mech.fasteners import bolt_check
from eng_toolkit.domains.metrology.tools import fit_limits
from eng_toolkit.units import ureg

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"


def text(skill: str) -> str:
    return (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")


def run(tool, **kwargs):
    r = getattr(tool, "fn", tool)(**kwargs)
    assert r.ok, r.error
    return r


def val(r, name, unit):
    out = r.values[name]
    return float(ureg.Quantity(out.quantity, out.unit).to(unit).magnitude)


def test_machine_skill_carries_the_h4_and_m1_rules():
    t = text("eng-machine-design")
    for phrase in (
        "L10 (90 %) or another reliability", "Never convert silently", "never turn \"light shock\" into one",
        "multiplies bearing loads only or shaft loads too", "separately", "never a bearing factor to the shaft",
        "`design_factor`", "`helix_angle`", "`support_span`", "Never drop the couple", "never defaulted", "`mech_bolt_check`",
        "Name the section you check",
    ):
        assert phrase in t, phrase
    assert "Bolt fatigue and joint stiffness are not covered" not in t


def test_tolerancing_skill_carries_the_c3_rules():
    t = text("eng-tolerancing")
    for phrase in (
        "`bearing_ring=\"outer\"`", "choose a tighter housing fit than in steel (K7, M7), never looser (H7)", "never assume a temperature",
        "from memory", "confirm in the catalogue", "never recall a deviation yourself", "`P/C`", "housing_alpha",
    ):
        assert phrase in t, phrase


def test_fatigue_skill_sends_the_preloaded_bolt_to_the_tool_and_keeps_the_kf_rule():
    t = text("eng-fatigue-check")
    for phrase in ("mech_bolt_check", "do not apply Kf again", "Never report plain `Se/sa`", "never guess them"):
        assert phrase in t, phrase


def test_machine_skill_worked_numbers_are_what_the_tools_give():
    t = text("eng-machine-design")
    base = dict(teeth_1=58, teeth_2=19, face_width="60 mm", module="3 mm", helix_angle="12 deg", torque="600 N*m", support_span="260 mm", gear_position="100 mm")
    b = run(gear, **base, axial_direction="toward_B")
    a = run(gear, **base, axial_direction="toward_A")
    for number in ("177.89", "6745.8", "2510.1", "1433.9", "127.5", "105.4", "233.0", "415.1", "428.3", "476.0"):
        assert number in t, number
    assert round(val(b, "pitch_diameter_1", "mm"), 2) == 177.89
    assert round(val(b, "tangential_force", "N"), 1) == 6745.8 and round(val(b, "radial_force", "N"), 1) == 2510.1
    assert round(val(b, "axial_force", "N"), 1) == 1433.9 and round(val(b, "axial_couple", "N*m"), 1) == 127.5
    assert (round(val(b, "moment_radial_left", "N*m"), 1), round(val(b, "moment_radial_right", "N*m"), 1)) == (105.4, 233.0)
    assert round(val(b, "moment_tangential", "N*m"), 1) == 415.1
    assert (round(val(b, "moment_resultant_left", "N*m"), 1), round(val(b, "moment_resultant_right", "N*m"), 1)) == (428.3, 476.0)
    assert (round(val(a, "moment_resultant_left", "N*m"), 1), round(val(a, "moment_resultant_right", "N*m"), 1)) == (462.3, 422.0)
    k = run(key, joint_type="key", length="56 mm", torque="600 N*m", shaft_diameter="45 mm", width="14 mm", height="9 mm", yield_strength="450 MPa", design_factor=2)
    assert (round(val(k, "minimum_length_shear", "mm"), 2), round(val(k, "minimum_length_bearing", "mm"), 2)) == (14.67, 26.34)
    assert "14.67" in t and "26.34" in t
    bolt = run(bolt_check, diameter="10 mm", property_class="8.8", preload="25.2 kN", proof_strength="580 MPa", external_load_max="3.4 kN",
               joint_stiffness_ratio=0.3, endurance_limit="120 MPa")
    assert round(val(bolt, "fatigue_safety_factor", "dimensionless"), 2) == 5.42
    assert round(val(bolt, "bolt_alternating_stress", "MPa"), 2) == 8.79 and round(val(bolt, "bolt_mean_stress", "MPa"), 1) == 443.4
    assert round(val(bolt, "separation_load", "kN"), 1) == 36.0
    assert all(n in t for n in ("5.42", "8.79", "443.4", "36.0"))


def test_tolerancing_skill_worked_numbers_are_what_the_tool_gives():
    t = text("eng-tolerancing")
    expected = {"K7": ((-18, 18), (4, 40)), "H7": ((0, 36), (22, 58)), "M7": ((-25, 11), (-3, 33))}
    for fit, (cold, warm) in expected.items():
        r = run(fit_limits, nominal="47 mm", fit=fit, bearing_ring="outer", delta_t="40 K", housing_alpha="23.6e-6 1/K")
        assert (round(val(r, "min_clearance", "um")), round(val(r, "max_clearance", "um"))) == cold
        assert (round(val(r, "min_clearance_warm", "um")), round(val(r, "max_clearance_warm", "um"))) == warm
    assert "K7 -18..+18 um cold, +4..+40 um warm" in t and "H7 0..+36 cold, +22..+58 warm" in t and "M7 -25..+11 cold, -3..+33 warm" in t
    assert round(val(run(fit_limits, nominal="47 mm", fit="K7", bearing_ring="outer", delta_t="40 K", housing_alpha="23.6e-6 1/K"),
                     "thermal_clearance_change", "um")) == 22


def test_machine_skill_asks_the_direction_of_two_transverse_loads_or_runs_both():
    t = text("eng-machine-design")
    for phrase in ("Two or more transverse loads in one plane", "belt or chain pull, gear tooth force, coupling",
                   "run both sign combinations and report the worse", "a sign in a reaction table is not a statement"):
        assert phrase in t, phrase
    assert "belt against tooth force" in text("eng-toolkit")
    from eng_toolkit.gateway.server import INSTRUCTIONS
    assert "A load direction is an input too: ask it, or run both and report the worse." in INSTRUCTIONS


def test_the_rule_matters_belt_pull_and_tooth_force_that_add_load_a_bearing_far_harder_than_when_they_oppose():
    """Independent statics (moments about A) for an overhung pulley beside a gear, new numbers: bearings A at 0 and B at
    200 mm, tooth force 2400 N at 60 mm, belt pull 1100 N at 300 mm. L10 = (C/P)^3 for a ball bearing (hand formula)."""
    from eng_toolkit.domains.mech.bearings import bearing_life

    gear_force, belt, x_gear, x_pulley, span = 2400.0, 1100.0, 60.0, 300.0, 200.0
    rb_add = (gear_force * x_gear + belt * x_pulley) / span
    rb_opp = (gear_force * x_gear - belt * x_pulley) / span
    assert (rb_add, rb_opp) == (2370.0, -930.0)

    def hand_l10h(load):
        return (25000.0 / abs(load)) ** 3 * 1.0e6 / (60.0 * 900.0)

    for load in (rb_add, rb_opp):
        r = run(bearing_life, dynamic_load_rating="25 kN", equivalent_load=f"{abs(load)} N", speed="900 rpm", bearing_type="ball")
        assert val(r, "l10_hours", "hour") == pytest.approx(hand_l10h(load), rel=1e-9)
    assert hand_l10h(rb_opp) / hand_l10h(rb_add) > 16  # the opposing case would call the bearing 16 times better


@pytest.mark.parametrize("name", ["eng-machine-design", "eng-tolerancing", "eng-fatigue-check"])
def test_the_commands_and_skills_are_within_their_budget(name):
    size = len((PLUGIN / "skills" / name / "SKILL.md").read_bytes().replace(bytes([13, 10]), bytes([10])))
    assert size <= 7 * 1024, size
