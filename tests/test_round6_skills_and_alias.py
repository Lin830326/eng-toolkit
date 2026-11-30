"""Round 6: the new rules of four skills (PCB margin and drill rows, DFM axis and stock, moving wheel loads, alias report) and the
numbers the alias rule rests on, by hand."""

import inspect
from pathlib import Path

import pytest

from eng_toolkit.domains.dsp.sampling import sampling
from eng_toolkit.domains.pcb.tools import drc
from tests.dsp_testing import ok, v

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"


def skill(name: str) -> str:
    return (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["eng-pcb-review", "eng-dfm-review", "eng-structural-check", "eng-signal-analysis"])
def test_the_four_skills_stay_inside_their_size_and_description_caps(name):
    body = skill(name)
    assert len(body.replace("\r\n", "\n").encode("utf-8")) <= 7 * 1024
    description = next(line for line in body.splitlines() if line.startswith("description: "))
    assert len(description) - len("description: ") <= 300


def test_pcb_skill_passes_every_fab_number_in_and_forbids_repair_recipes():
    body = skill("eng-pcb-review")
    for phrase in ("`min_drill`", "`min_annular_ring`", "`min_copper_edge_clearance`", "0.05 mm above it", "passes with no margin", "Never give a repair recipe"):
        assert phrase in body, phrase
    assert "by hand** and say so" not in body  # the old "compare drill, ring and edge by hand" rule is gone
    parameters = inspect.signature(getattr(drc, "fn", drc)).parameters
    assert {"min_drill", "min_annular_ring", "min_copper_edge_clearance"} <= set(parameters)


def test_dfm_skill_asks_the_axis_in_plain_words_and_names_what_all_hides():
    body = skill("eng-dfm-review")
    for phrase in ("in plain words which end of the bar", "0 errors holds for that axis alone", "redraw with the shop's axis",
                   "how many are `info`", "end with one final size", "pins or bosses"):
        assert phrase in body, phrase


def test_structural_skill_carries_the_wheel_position_rule_and_the_slope_formula():
    body = skill("eng-structural-check")
    for phrase in ("Moving wheel loads", "midway between the load resultant and the nearest wheel", "not the pair centred",
                   "y = y0 + x tan(slope)", "check one member length by hand", "Run only the load cases named"):
        assert phrase in body, phrase


def test_worst_wheel_position_rule_by_hand_statics():
    # two wheels 2.6 m apart, 90 kN each, simply supported span 7.5 m. Resultant 180 kN at the middle of the pair.
    L, a, P = 7.5, 2.6, 90.0
    # centred pair: wheels at L/2 -+ a/2; R = P at each end by symmetry; M under a wheel = R (L/2 - a/2)
    centred = P * (L / 2 - a / 2)
    # the rule: midspan midway between the resultant and the nearest wheel, i.e. the resultant sits a/4 off centre, a wheel at x = L/2 - a/4 ... measured from the left
    d = a / 2                               # resultant to a wheel
    x_wheel = L / 2 - d / 2                 # that wheel sits d/2 left of midspan; the resultant d/2 right of it
    x_resultant = x_wheel + d
    reaction_left = 2 * P * (L - x_resultant) / L
    ruled = reaction_left * x_wheel - 0.0   # nothing to the left of this wheel
    # brute force over positions of the pair: no position gives more than the rule
    best = 0.0
    n = 20000
    for i in range(n + 1):
        x1 = (L - a) * i / n                # left wheel; right wheel at x1 + a
        rl = P * (L - x1) / L + P * (L - x1 - a) / L
        best = max(best, rl * x1, (P * x1 / L + P * (x1 + a) / L) * (L - x1 - a))
    assert ruled == pytest.approx(best, rel=1e-6)
    assert ruled > centred * 1.03             # the centred pair is at least 3 % low here (the audited case was 4 %)


def test_a_line_that_is_a_whole_multiple_of_1x_can_still_be_an_alias():
    fs, resonance, one_x = 10_000.0, 6_300.0, 1480 / 60.0
    r = ok(sampling, operation="alias", frequency=f"{resonance} Hz", sample_rate=f"{fs} Hz")
    assert v(r, "alias_frequency") == pytest.approx(abs(resonance - fs), abs=1e-9)   # 3700 Hz, by hand
    assert 3700.0 / one_x == pytest.approx(150.0, abs=0.01)                           # the coincidence that fooled the order argument
    # the test the skill gives: at another rate a real line stays and an alias moves
    assert v(ok(sampling, operation="alias", frequency="3700 Hz", sample_rate="9 kHz"), "alias_frequency") == pytest.approx(3700.0)
    assert v(ok(sampling, operation="alias", frequency=f"{resonance} Hz", sample_rate="9 kHz"), "alias_frequency") == pytest.approx(2700.0)


def test_signal_skill_writes_undecided_and_the_order_argument_rule():
    body = skill("eng-signal-analysis")
    for phrase in ('write "undecided"', "an order argument never decides it", "guess none", "an alias moves"):
        assert phrase in body, phrase


def test_six_findings_of_one_rule_all_carry_their_id_in_the_picture_but_a_flood_does_not():
    from types import SimpleNamespace

    from eng_toolkit.domains.geometry.view import MARKER_LABELS, _finding_markers

    def findings(count, rule):
        return [SimpleNamespace(severity="error", rule=rule, location_mm=(float(i), 0.0, 0.0)) for i in range(count)]

    six = _finding_markers(findings(6, "corner"))
    assert [m.label for m in six] == [f"D{n}" for n in range(1, 7)]      # the six corners of a small part are all numbered
    flood = _finding_markers(findings(22, "corner"))
    assert sum(1 for m in flood if m.label) == 6 and len(flood) == 22     # 22 corner radii still do not hide the other rules
    mixed = _finding_markers(findings(8, "corner") + findings(8, "wall"))
    assert sum(1 for m in mixed if m.label) == MARKER_LABELS == 12


def test_the_alias_and_pin_rules_are_in_the_skills():
    assert '"no visible alias"' in skill("eng-signal-analysis") and "such a peak is undecided" in skill("eng-signal-analysis")
    dfm = skill("eng-dfm-review")
    assert "`import` with `solid=\"largest\"`" in dfm
