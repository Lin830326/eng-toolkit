"""Round 4 plugin text of the pcb line: the rules the round-3 judges found missing from the skill (E1 false failure, H1 clearance and unrouted nets)."""

from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
SKILL = PLUGIN / "skills" / "eng-pcb-review" / "SKILL.md"
COMMAND = PLUGIN / "commands" / "eng-pcb-review.md"

PHRASES = [
    "Facts come from the tools and the file, not from questions",
    "from KiCad convention",  # the drill value is the finished hole: said as a convention, not as a measured fact
    "finished hole diameter",
    "A question to the fab is a caveat",
    "never a blocker",
    "agrees with your own table",
    "can send",
    "equal to it passes",
    "Ask the fab's written capability sheet first",
    "blocking_error_count",
    "unconnected_count",
    "NOT in `error_count`",
    "clearance_check",
    "smallest_gap_mm",
    "power_pin_not_driven",
    "design-rule warning",
    "What \"DRC 0 errors\" proves",
    "does not prove the board is routed",
    'export="png"',
    "png_path",
]


@pytest.mark.parametrize("phrase", PHRASES)
def test_the_skill_carries_the_round_4_rule(phrase):
    assert phrase in SKILL.read_text(encoding="utf-8"), phrase


def test_the_skill_no_longer_says_there_is_no_png_export():
    text = SKILL.read_text(encoding="utf-8")
    assert "No 3D render, STEP or PNG export" not in text and "no PNG export" not in text.lower()


def test_the_command_points_at_the_same_rules():
    text = COMMAND.read_text(encoding="utf-8")
    for phrase in ("written capability sheet", "unconnected_count", 'export="png"', "agrees with your own table"):
        assert phrase in text, phrase
