"""Round 4 (UAT round 3, H3 S1 S2 S3 S4): the structural skill carries the rules the tools cannot enforce, and the tools it names exist."""

from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
SKILL = (PLUGIN / "skills" / "eng-structural-check" / "SKILL.md").read_text(encoding="utf-8")
COMMAND = (PLUGIN / "commands" / "eng-structural-check.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("phrase", [
    "conflicts with the physics",           # H3: the person's "vertical" wind is not followed silently
    "show the reactions of both versions",
    "never report a pass from the vertical version",
    "member_pressure",
    "\"No horizontal load\" warning",
    "hold-down force and direction at each support",   # S2-3
    "Recommend a changed section only after the tool re-ran it",   # S4-2
    "otherwise say untested",
    "Answer a yes/no question in the first sentence",  # S2-1
    "a chart title says what the numbers show",        # S2-2
    "load `eng-3d-view` first",                        # S3-1
    "no first pass with handbook values",              # S3-2
    "\"from memory, not a tool result\"",
    "probe='point(x mm, y mm, z mm)'",                 # S3-3
    "shape=angle",                                     # S1
    "compression",                                     # S4-1: a hanging load on a standing column
])
def test_skill_carries_the_round_4_rule(phrase):
    assert phrase in SKILL, phrase


def test_the_command_repeats_the_load_direction_rule():
    assert "conflicts with the physics" in COMMAND and "eng-3d-view" in COMMAND and "yes/no" in COMMAND


def test_every_tool_and_parameter_the_skill_names_exists():
    import inspect

    from eng_toolkit.domains.fem.tools import static
    from eng_toolkit.domains.structures.section import section
    from eng_toolkit.domains.structures.truss import truss

    assert "member_pressure" in inspect.signature(getattr(truss, "fn", truss)).parameters
    assert {"root_radius", "toe_radius"} <= set(inspect.signature(getattr(section, "fn", section)).parameters)
    assert "probe" in inspect.signature(getattr(static, "fn", static)).parameters
