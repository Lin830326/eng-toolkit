"""Round-4 plugin text for the electric line: what the drive holds while stopped, option studies, converter ask-first."""

from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"


def _text(name):
    return (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")


def _command(name):
    return (PLUGIN / "commands" / f"{name}.md").read_text(encoding="utf-8").replace("\r\n", "\n")


@pytest.mark.parametrize("name", ["eng-motor-drive-sizing", "eng-circuit-sim"])
def test_no_skill_lets_the_assistant_label_a_missing_part_value_as_assumed(name):
    text = _text(name)
    assert 'or label it "assumed"' not in text and 'or label "assumed"' not in text
    assert "ask" in text.lower()


def test_motor_skill_asks_what_the_drive_holds_while_stopped():
    text = _text("eng-motor-drive-sizing")
    assert "what the drive holds or resists while stopped" in text
    for word in ("clamp", "pressure", "gravity", "spring", "brake"):
        assert word in text.split("## 2.")[0], word
    assert "`dwell_load`" in text and "`data.dwell_load_given`" in text


def test_motor_skill_report_rules_for_power_options_and_the_chart():
    text = _text("eng-motor-drive-sizing")
    report = text.split("## 6. Report")[1]
    assert "judge RMS torque, peak torque and speed, not peak power vs rated power" in report and "never call peak power a hard limit" in report
    assert "`strokes_per_cycle`" in report
    assert "never `rotor_inertia` 0" in text and "every candidate with its own rotor inertia" in text
    assert "(start speed, start torque) then (end speed, end torque) per row" in text


def test_circuit_skill_asks_converter_targets_first_and_reports_the_minimum_capacitance():
    text = _text("eng-circuit-sim")
    assert "For a converter ask first: Vin range, output-ripple target" in text and "efficiency target" in text
    assert "assumed" in text  # a value the assistant assumed is never reported as the user's
    assert "report `minimum_output_capacitance` next to the capacitor on hand" in text
    assert "no ripple target" in text


def test_circuit_skill_warns_that_dead_time_compensation_changes_the_duty():
    text = _text("eng-circuit-sim")
    assert "Dead-time compensation changes the effective duty" in text
    assert "`Vin t_d f`" in text and "`D T - (tr + tf)/2`" in text and "`D Vin`" in text


def test_commands_carry_the_new_questions():
    assert "what the drive holds or resists while stopped" in _command("eng-motor-drive-sizing")
    circuit = _command("eng-circuit-sim")
    assert "output-ripple" in circuit and "never invent part values" in circuit
