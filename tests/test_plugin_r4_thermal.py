"""Round-4 text of the thermal skill: the rules it must carry, and its worked example reproduced by an in-process tool call."""

import math
import re
from pathlib import Path

from eng_toolkit.domains.thermal.convection import CORRELATIONS, convection
from tests.thermal_testing import ok, v

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugin" / "skills" / "eng-thermal-check" / "SKILL.md"
COMMAND = ROOT / "plugin" / "commands" / "eng-thermal-check.md"


def text() -> str:
    return SKILL.read_text(encoding="utf-8")


def test_skill_stays_small_and_keeps_a_short_description():
    body = text()
    assert len(body.replace("\r\n", "\n").encode("utf-8")) <= 7 * 1024
    description = re.search(r"^description: (.*)$", body, re.MULTILINE).group(1)
    assert len(description) <= 300


def test_skill_carries_the_round_four_rules():
    body = text()
    for phrase in (
        "surface finish", "0.85 to 0.9", "from memory: check the surface", "paint", "list the options",  # enclosure and emissivity
        "footnote", "optimistic at a lower rise",  # catalogue Rth with an unknown quoted rise
        "not a company rule", "both verdicts",  # a datasheet maximum is not the company limit
        "no paste without an insulation plan",  # the pad is the electrical insulation
        "my arithmetic",  # labelled hand arithmetic
        "junction = Tsink(t) + 7 x 3.2",  # the warm-up formula stays
        'Never write "no fan needed" before limit',
        "asked before any tool call", "never default plastic to 0.9", ", eps 0.9", "Sealed box with a part inside",  # round 5: finish, per-face emissivity, sealed box
        "convection only", "solve_surface_temperature", "natural_horizontal_plate",
    ):
        assert phrase in body, phrase


def test_every_tool_option_the_skill_names_exists():
    body = text()
    assert "natural_horizontal_plate" in CORRELATIONS and "natural_channel" in CORRELATIONS
    for name in ("solve_surface_temperature", "plate_width", "facing", "emissivity", "faces", "property_temperature"):
        assert name in convection.__annotations__, name  # a parameter of the tool
    for name in ("solve_surface_temperature", "plate_width", "facing", "emissivity", "faces", "property_temperature"):
        assert name in body, name  # and the skill names it


def air(k, rho, mu):
    return dict(conductivity=f"{k} W/(m*K)", density=f"{rho} kg/m^3", dynamic_viscosity=f"{mu} Pa*s", specific_heat="1007 J/(kg*K)")


def test_the_enclosure_example_in_the_skill_is_what_the_tool_returns():
    body = text()
    box = dict(solve_surface_temperature=True, power="25 W", ambient_temperature="30 degC", faces="vertical, 50 mm, 0.03 m^2; up, 180 mm x 120 mm")
    bare = ok(convection, **box, emissivity=0.1, property_temperature="58 degC", **air(0.0283, 1.07, 1.94e-5))
    painted = ok(convection, **box, emissivity=0.9, property_temperature="48 degC", **air(0.0277, 1.10, 1.92e-5))
    assert round(v(bare, "surface_temperature"), 1) == 85.4 and round(v(painted, "surface_temperature"), 1) == 65.0
    assert round(100 * v(bare, "convection_share")) == 91 and round(100 * v(painted, "convection_share")) == 51
    for result in (bare, painted):
        assert abs(v(result, "power_residual")) < 1e-6
        assert not any("differs" in w for w in result.warnings)
    # Tj = Ts + P (Rjc + Rcs) with Rjc + Rcs = 1.1 K/W (my arithmetic)
    assert math.isclose(v(bare, "surface_temperature") + 25 * 1.1, 112.9, abs_tol=0.05)
    assert math.isclose(v(painted, "surface_temperature") + 25 * 1.1, 92.5, abs_tol=0.05)
    for number in ("85.4", "65.0", "112.9", "92.5", "91 %", "51 %"):
        assert number in body, number


def test_command_asks_the_finish_and_the_source_of_the_limit():
    body = COMMAND.read_text(encoding="utf-8")
    assert "surface finish and emissivity" in body and "datasheet maximum" in body and "solve_surface_temperature" in body
