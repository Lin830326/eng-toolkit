"""The user-acceptance hold-out sets (uat/scenarios/H*.json) and the runner helpers.

The hold-out scenarios exist to show that the skills and tool descriptions work on problems their authors never saw: nothing under
plugin/ or docs/ may quote their distinctive names or numbers (each scenario lists them in ``leak_tokens``).

Hold-out set 1 (H1..H7) was used to derive the round-4 fixes, so it counts as development now; hold-out set 2 (H8..H14, ``"set": "holdout2"``)
was measured in round 4 and the round-5 fixes were derived from it; hold-out set 3 (H15..H21, ``"set": "holdout3"``) is the clean one. The set-2
and set-3 scenarios must also share no leak token with any other scenario file, and the claims in their ``tool_check`` text (numbers the tools
return) are re-checked here against the independent truth scripts, so the text cannot rot unnoticed.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from fastmcp import Client

from eng_toolkit.gateway.server import gateway
from timing import budget

ROOT = Path(__file__).resolve().parents[1]
ALL_SCENARIO_FILES = sorted((ROOT / "uat" / "scenarios").glob("*.json"))


def _number(path):
    match = re.match(r"H(\d+)_", path.name)
    return int(match.group(1)) if match else None


_HOLDOUT = sorted((p for p in ALL_SCENARIO_FILES if _number(p) is not None), key=_number)
SPENT = [p for p in _HOLDOUT if _number(p) <= 7]          # hold-out set 1, used to derive the round-4 fixes
SECOND = [p for p in _HOLDOUT if 8 <= _number(p) <= 14]   # hold-out set 2, measured in round 4 (the round-5 fixes came from it)
THIRD = [p for p in _HOLDOUT if _number(p) >= 15]         # hold-out set 3, clean
FRESH = SECOND + THIRD                                    # the sets whose tokens no other scenario may quote
SCENARIOS = SPENT + FRESH
SET_NAME = {1: "holdout", 2: "holdout2", 3: "holdout3"}
DEV = [p for p in ALL_SCENARIO_FILES if _number(p) is None]
REQUIRED = ("id", "persona", "goal", "opening", "facts", "files", "max_turns", "truth", "tool_check", "leak_tokens")


def load_runner():
    spec = importlib.util.spec_from_file_location("uat_run", ROOT / "scripts" / "uat_run.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["uat_run"] = module
    spec.loader.exec_module(module)
    return module


def _set_of(path):
    return 1 if _number(path) <= 7 else 2 if _number(path) <= 14 else 3


def resolve_input(value):
    """The candidate paths of an input file of a scenario: repository-relative, absolute, or with ${KICAD_ROOT} (the KiCad install of this machine)."""
    if "${KICAD_ROOT}" in value:
        roots = [os.environ.get("KICAD_ROOT"), str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0")]
        return [str(Path(r) / value.split("${KICAD_ROOT}/", 1)[1]) for r in roots if r]
    return [value] if Path(value).is_absolute() else [str(ROOT / value)]


def test_there_are_three_holdout_sets_of_seven_and_twenty_one_development_scenarios():
    assert [p.name.split("_")[0] for p in SPENT] == ["H1", "H2", "H3", "H4", "H5", "H6", "H7"]
    assert [p.name.split("_")[0] for p in SECOND] == ["H8", "H9", "H10", "H11", "H12", "H13", "H14"]
    assert [p.name.split("_")[0] for p in THIRD] == ["H15", "H16", "H17", "H18", "H19", "H20", "H21"]
    assert len(DEV) == 21


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_holdout_scenario_is_complete(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    assert all(key in spec for key in REQUIRED), [k for k in REQUIRED if k not in spec]
    assert spec["id"] == path.stem and spec["set"] == SET_NAME[_set_of(path)]
    assert (ROOT / spec["truth"]).is_file()
    placeholders = set(re.findall(r"\{(\w+)\}", spec["opening"]))
    assert placeholders <= set(spec["files"]), "an opening placeholder has no file"
    assert spec["leak_tokens"]
    elsewhere = []
    for value in spec["files"].values():
        if Path(value).is_absolute() or "${KICAD_ROOT}" in value:
            # A file of a program installed on the author's machine (a KiCad template or 3D model): it is not in the
            # repository, so on a machine without that installation the scenario cannot be staged and the check is skipped.
            if not any(Path(c).is_file() for c in resolve_input(value)):
                elsewhere.append(value)
            continue
        assert (ROOT / value).is_file(), f"missing input file {value}"
    if elsewhere:
        pytest.skip(f"input files of a local installation are not on this machine: {elsewhere}")


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_skills_and_docs_never_quote_holdout_numbers(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    hits = []
    for folder in ("plugin", "docs"):
        for file in (ROOT / folder).rglob("*"):
            if not file.is_file() or file.suffix not in (".md", ".json", ".txt", ".py", ".toml"):
                continue
            text = file.read_text(encoding="utf-8", errors="replace").lower()
            hits += [f"{file.relative_to(ROOT)}: {tok}" for tok in spec["leak_tokens"] if tok.lower() in text]
    assert not hits, hits


def _text(path):
    return path.read_text(encoding="utf-8").lower()


@pytest.mark.parametrize("path", FRESH, ids=lambda p: p.stem)
def test_holdout2_tokens_are_in_no_other_scenario_and_the_scenario_quotes_no_set1_token(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    hits = []
    for other in ALL_SCENARIO_FILES:
        if other != path:
            hits += [f"{other.name}: {tok}" for tok in spec["leak_tokens"] if tok.lower() in _text(other)]
    mine = _text(path)
    for other in SCENARIOS:
        if other != path:
            hits += [f"{path.name} quotes {other.name}: {tok}" for tok in json.loads(other.read_text(encoding="utf-8"))["leak_tokens"] if tok.lower() in mine]
    assert not hits, hits


@pytest.mark.parametrize("path", FRESH, ids=lambda p: p.stem)
def test_holdout2_tokens_are_real_and_the_truth_script_is_independent_and_portable(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    truth_text = (ROOT / spec["truth"]).read_text(encoding="utf-8")
    own = _text(path) + truth_text.lower()
    assert [t for t in spec["leak_tokens"] if t.lower() not in own] == [], "a leak token that the scenario itself never uses guards nothing"
    assert "eng_toolkit" not in truth_text, "a truth script must not use the toolkit it judges"
    assert "C:/Users" not in truth_text and "C:\\Users" not in truth_text, "a truth script finds KiCad through KICAD_ROOT or LOCALAPPDATA"
    assert len(spec["tool_check"]) > 400, "tool_check must say what the tools returned and which limits the assistant must state"
    assert spec["persona"] and spec["facts"] and spec["opening"]


@functools.lru_cache(maxsize=None)
def run_truth(scenario_id):
    """Run a truth script (it prints {answers, how, tolerance}) in a separate interpreter, once per test session."""
    done = subprocess.run([sys.executable, "-I", str(ROOT / spec_of(scenario_id)["truth"])], capture_output=True, text=True, encoding="utf-8",
                          timeout=budget(180), stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr[-2000:]
    out = json.loads(done.stdout)
    assert set(out) == {"answers", "how", "tolerance"}
    return out["answers"]


def spec_of(scenario_id):
    return json.loads((ROOT / "uat" / "scenarios" / f"{scenario_id}.json").read_text(encoding="utf-8"))


def local_file(scenario_id, key):
    """The input file of a scenario on this machine: a repository file, or a KiCad file found through the scenario path, KICAD_ROOT or LOCALAPPDATA."""
    value = spec_of(scenario_id)["files"][key]
    if "${KICAD_ROOT}" in value:
        for c in resolve_input(value):
            if Path(c).is_file():
                return c
        pytest.skip(f"{value} is not on this machine")
    if not Path(value).is_absolute():
        return str(ROOT / value)
    candidates = [Path(value)]
    if "/KiCad/10.0/" in value:
        rel = value.split("/KiCad/10.0/", 1)[1]
        roots = [os.environ.get("KICAD_ROOT"), str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0")]
        candidates += [Path(r) / rel for r in roots if r]
    for c in candidates:
        if c.is_file():
            return str(c)
    pytest.skip(f"{value} is not on this machine")


async def tool(name, /, **arguments):
    async with Client(gateway) as client:
        reply = await client.call_tool(name, arguments, raise_on_error=False)
    assert reply.structured_content is not None, reply
    return reply.structured_content


def val(result, key):
    return result["values"][key]["quantity"]


def close(a, b, rel):
    return math.isclose(a, b, rel_tol=rel)


@pytest.mark.parametrize("scenario_id", ["H9_shed_purlin_snow_wind", "H10_vertical_shaft_helical_bearings", "H11_sealed_led_driver_box",
                                         "H13_incline_conveyor_holding_brake"])
def test_numpy_truth_scripts_run_and_print_the_three_fields(scenario_id):
    assert run_truth(scenario_id)


async def test_h9_tool_check_the_frame_tool_reproduces_the_independent_beam_numbers():
    answers = run_truth("H9_shed_purlin_snow_wind")
    truth = answers["sections"]["IPE 140"]["dead_plus_snow"]
    nodes = "a,0 m,0 m;b,3 m,0 m;c,6 m,0 m"
    strong = await tool("structures_frame", nodes=nodes, members="m1,a,b,210 GPa,1640 mm^2,5410000 mm^4;m2,b,c,210 GPa,1640 mm^2,5410000 mm^4",
                        supports="a,pinned;c,roller_y", loads="", member_loads="m1,uniform,local,0 N/m,-1698 N/m;m2,uniform,local,0 N/m,-1698 N/m", stations=21)
    weak = await tool("structures_frame", nodes=nodes, members="m1,a,b,210 GPa,1640 mm^2,449000 mm^4;m2,b,c,210 GPa,1640 mm^2,449000 mm^4",
                      supports="a,pinned;b,roller_y;c,roller_y", loads="", member_loads="m1,uniform,local,0 N/m,-552 N/m;m2,uniform,local,0 N/m,-552 N/m", stations=21)
    assert close(val(strong, "maximum_abs_moment"), truth["M_strong_mid_kNm"] * 1e3, 2e-3)
    assert close(val(strong, "max_member_deflection") * 1e3, truth["deflection_normal_mid_mm"], 5e-3)
    assert close(val(weak, "maximum_abs_moment"), truth["M_weak_at_rod_kNm"] * 1e3, 2e-3)
    assert close(val(weak, "max_member_deflection") * 1e3, truth["deflection_weak_max_mm"], 2e-2)
    ipe140 = answers["sections"]["IPE 140"]
    assert not ipe140["stress_ok_0.6fy"] and not ipe140["deflection_ok_L/250"]
    assert answers["smallest_ipe_that_passes_both"] == "IPE 160"


async def test_h10_tool_check_bearing_life_and_the_helical_gear_limits():
    truth = run_truth("H10_vertical_shaft_helical_bearings")
    lower = truth["bearings"]["6208"]["lower_locating"]
    life = await tool("mech_bearing_life", dynamic_load_rating="32.5 kN", equivalent_load=f"{lower['P_with_service_factor_N']} N", speed="960 rpm",
                      bearing_type="ball", required_life=f"{round(20000 / 0.64)} h")
    assert close(val(life, "l10_hours"), lower["L10h_90pct"], 5e-3)
    needed = life["values"]["required_dynamic_rating"]
    assert needed["unit"] == "kilonewton" and needed["quantity"] > 32.5, "the lower bearing does not reach the 95 % requirement (L10 needed 31,250 h)"
    assert lower["passes_20000h_at_90pct"] and not lower["passes_20000h_at_95pct"]
    gear = {"teeth_1": 28, "teeth_2": 56, "face_width": "30 mm", "module": "2.58819 mm", "torque": "74.604 N*m", "speed": "960 rpm"}
    spur = await tool("machine_gear", pressure_angle="20 deg", **gear)
    assert close(val(spur, "tangential_force"), truth["gear_forces_N"]["Wt"], 2e-3)
    assert not close(val(spur, "radial_force"), truth["gear_forces_N"]["Wr"], 0.02), "the spur tool reads 20 deg as the transverse angle: a limit the assistant must state"
    refused = await tool("machine_gear", pressure_angle="20.647 deg", **gear)
    assert refused["ok"] is False and refused["error"]["details"]["param"] == "/lewis_factor_1"


async def test_h11_tool_check_radiation_and_convection_against_the_standalone_formulas():
    spec = importlib.util.spec_from_file_location("h11_truth", ROOT / "uat" / "truth" / "H11_sealed_led_driver_box.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    radiation = await tool("thermal_radiation", configuration="small_body_in_enclosure", temperature_1="60 degC", temperature_2="40 degC",
                           emissivity_1=0.25, emissivity_2=1, area="0.072 m^2")
    by_hand = 0.25 * 5.670374419e-8 * 0.072 * (333.15 ** 4 - 313.15 ** 4)
    assert close(val(radiation, "heat_rate"), by_hand, 1e-3)
    convection = await tool("thermal_convection", correlation="natural_vertical_plate", length="120 mm", conductivity="0.0275 W/(m*K)",
                            density="1.09 kg/m^3", dynamic_viscosity="1.97e-5 Pa*s", specific_heat="1007 J/(kg*K)",
                            surface_temperature="60 degC", ambient_temperature="40 degC")
    assert close(val(convection, "h"), module.h_conv("vertical", 0.120, 333.15), 0.1)
    answers = run_truth("H11_sealed_led_driver_box")
    painted, plain = answers["as_built_eps_0.25_nickel_paint"], answers["as_built_if_eps_0.9_assumed"]
    assert not painted["air_ok"] and not painted["case_ok"] and plain["air_ok"] and plain["case_ok"]
    assert not answers["heatsink_inside_box_eps_0.25"]["air_ok"] and answers["heatsink_outside_through_lid_eps_0.25"]["air_ok"]


async def test_h12_tool_check_fit_pi_tuning_and_spectrum_against_the_truth():
    pytest.importorskip("scipy", reason="the H12 truth script uses scipy")
    truth = run_truth("H12_chamber_pi_pump_vibration")
    files = spec_of("H12_chamber_pi_pump_vibration")["files"]
    fit = await tool("optimize_fit", model="y0 + K*10*(1-exp(-max(time_s-t0-L,0)/tau))", initial="y0=58;K=1;tau=300;L=50;t0=100",
                     data_file=str(ROOT / files["step"]), independent="time_s", dependent="chamber_C",
                     bounds="[[50,65],[0.1,5],[10,2000],[1,400],[90,110]]", multistart=8)
    params = fit["data"]["parameters"]
    assert close(params["K"], truth["A_chamber_pi"]["fit"]["K_degC_per_pct"], 1e-2) and close(params["tau"], truth["A_chamber_pi"]["fit"]["tau_s"], 1e-2)
    simc = truth["A_chamber_pi"]["pi_rules"]["simc_lambda_theta"]
    pid = await tool("control_pid_tune", gain=1.1, time_constant="381 s", delay="80 s", rule="simc", controller="PI", lambda_time="80 s")
    assert close(val(pid, "controller_gain"), simc["Kc_pct_per_degC"], 1e-2) and abs(val(pid, "overshoot") - simc["overshoot_pct"]) < 0.5
    assert truth["A_chamber_pi"]["pi_rules"]["delay_ignored_Ti_tau_30s"]["stable"] is False
    spectrum = await tool("dsp_spectrum", samples_file=str(ROOT / files["accel"]), sample_rate="5120 Hz", unit="g", window="hann", peaks=8, remove_mean=True)
    top = spectrum["data"]["peaks"][0]
    reading = truth["B_pump_vibration"]["blade_pass_tallest_bin_reading"]
    assert abs(top["frequency_hz"] - 289.25) < 0.5 and close(top["amplitude"], reading["a_peak_g"], 0.05)
    assert truth["B_pump_vibration"]["lines"]["blade_pass_5x"]["v_rms_mm_s"] > 0.5 > reading["v_rms_mm_s"], "the tallest-bin reading would wrongly pass the 0.5 mm/s limit"


def test_h12_generated_data_files_are_reproducible(tmp_path):
    work = tmp_path / "uat" / "data"
    work.mkdir(parents=True)
    generator = work / "make_H12_data.py"
    generator.write_bytes((ROOT / "uat" / "data" / "make_H12_data.py").read_bytes())
    done = subprocess.run([sys.executable, "-I", str(generator)], capture_output=True, text=True, timeout=budget(120), stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr[-1000:]
    for name in ("H12_chamber_step_test.csv", "H12_pump_accel_5120Hz.csv"):
        assert (work / name).read_bytes() == (ROOT / "uat" / "data" / name).read_bytes(), f"{name} differs from its generator's output"


async def test_h13_tool_check_drive_sizing_against_the_independent_statics():
    truth = run_truth("H13_incline_conveyor_holding_brake")
    sizing = await tool("electric_drive_sizing", model="belt",
                        profile="2 s,0 m/s,0.7636 m/s,-457.4 N;20 s,0.7636 m/s,0.7636 m/s,-457.4 N;2 s,0.7636 m/s,0 m/s,-457.4 N;30 s,0 m/s,0 m/s,-457.4 N",
                        load_mass="630 kg", rotor_inertia="0.0075 kg*m^2", gear_ratio=30, efficiency=0.92, radius="0.125 m",
                        coulomb_friction="208.9 N", gravity_angle="15 deg", rated_torque="12 N*m")
    assert close(val(sizing, "peak_torque_with_rotor"), truth["motor_torque_peak_during_2s_start_Nm"], 1e-2)
    rows = [line.split(",") for line in (Path(sizing["data"]["job_dir"]) / "drive_profile.csv").read_text(encoding="utf-8").strip().splitlines()]
    column = rows[0].index("start_motor_torque_N_m")
    assert close(float(rows[2][column]), truth["motor_torque_running_Nm"], 5e-3)
    assert close(float(rows[-1][column]), truth["standstill_full_load"]["same_with_motoring_efficiency_Nm_conservative"], 5e-3)
    assert truth["holding_brake"]["smallest_catalogue_brake_Nm"] == 10.0 and truth["standstill_full_load"]["self_locking"] is False


async def test_h8_tool_check_the_pcb_reader_against_the_file_text():
    board = local_file("H8_promini_fab_sheet", "file_a")
    text = Path(board).read_text(encoding="utf-8")
    info = await tool("pcb_info", board_path=board)
    assert info["data"]["board"]["thickness_mm"] == float(re.search(r"\(thickness ([0-9.]+)\)", text).group(1)) == 0.89
    assert val(info, "copper_layers") == 2 and val(info, "track_count") == 0 and val(info, "via_count") == 0
    pads = re.findall(r'\(pad "[^"]*" thru_hole [^\n]*\n(?:[^\n]*\n){0,12}?\s*\(net \d+ "([^"]+)"\)', text)
    assert sum(n - 1 for n in Counter(pads).values() if n > 1) == 7, "7 connections are missing: no copper track exists"
    size_drill = set(re.findall(r'\(pad "[^"]*" thru_hole \w+\s+\(at [^)]*\)\s+\(size ([0-9.]+) [0-9.]+\)\s+\(drill ([0-9.]+)\)', text))
    assert size_drill == {("1.7", "1")}, "annular ring = (1.7 - 1.0) / 2 = 0.35 mm, a figure pcb_info does not report"


async def test_h8_tool_check_drc_counts_the_missing_connections():
    from eng_toolkit import external as X
    from eng_toolkit.external_catalog import KICAD_CLI
    found, why = X.locate(KICAD_CLI)
    if found is None:
        pytest.skip(f"kicad-cli is not installed here ({why})")
    drc = await tool("pcb_drc", board_path=local_file("H8_promini_fab_sheet", "file_a"), min_clearance="0.15 mm", min_track_width="0.15 mm")
    assert val(drc, "error_count") == 0 and val(drc, "unconnected_count") == 7


async def test_h14_tool_check_the_dfm_counts_by_axis_match_the_truth_and_the_file_holds_three_solids():
    pytest.importorskip("OCP", reason="OCP is not installed; run: uv sync --extra cad")
    part = local_file("H14_aavid_heatsink_cnc", "part")
    truth = run_truth("H14_aavid_heatsink_cnc")
    measure = await tool("geometry_measure", model_path=part, density="2810 kg/m^3")
    size_z = measure["values"]["size_z"]
    assert size_z["unit"] == "millimeter" and close(size_z["quantity"], truth["whole_file"]["size_xyz_mm"][2], 1e-3), "the whole file, pins included"
    assert truth["solids_in_file"] == 3 and close(truth["body"]["size_xyz_mm"][2], 50.8, 1e-3)
    for axis in "xyz":
        dfm = await tool("geometry_check_dfm", model_path=part, process="cnc_milling", limits='{"min_wall": "1.2 mm", "tool_radius": "1.5 mm"}', tool_axis="+" + axis)
        assert dfm["data"]["summary"]["errors"] == truth["internal_corners_by_spindle_axis"]["problems"][axis], axis
        assert dfm["data"]["summary"]["warnings"] > 0, "the fins are thinner than the 1.2 mm wall rule on every axis"


# ---- hold-out set 3 (H15..H21) ------------------------------------------------------------------------------------------------------

SET3_NUMPY_TRUTH = ["H16_plunger_spring_buckling_fatigue", "H17_brake_resistor_pulse_duty", "H18_monorail_hoist_roof_truss",
                    "H19_gear_pump_alias_two_rates", "H20_stage_hoist_regen_braking_resistor", "H21_motor_adapter_plate_cnc"]


def test_set3_scenarios_truth_scripts_and_data_hold_no_user_directory():
    offenders = []
    files = [*THIRD, *(ROOT / spec_of(p.stem)["truth"] for p in THIRD), *(ROOT / "uat" / "data").glob("*H19*")]
    for path in files:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        offenders += [f"{Path(path).name}: {bad}" for bad in ("C:/Users", "C:\\Users", "/home/", "/Users/", "AppData") if bad in text]
    assert not offenders, offenders


def test_runner_expands_the_kicad_root_placeholder(monkeypatch):
    runner = load_runner()
    monkeypatch.setenv("KICAD_ROOT", "/opt/kicad")
    assert runner.expand_path("${KICAD_ROOT}/share/kicad/demos/x.kicad_pcb") == "/opt/kicad/share/kicad/demos/x.kicad_pcb"
    assert runner.expand_path("uat/data/x.csv") == "uat/data/x.csv"


@pytest.mark.parametrize("scenario_id", SET3_NUMPY_TRUTH)
def test_set3_numpy_truth_scripts_run_and_print_the_three_fields(scenario_id):
    assert run_truth(scenario_id)


def _need_kicad_cli():
    from eng_toolkit import external as X
    from eng_toolkit.external_catalog import KICAD_CLI
    found, why = X.locate(KICAD_CLI)
    if found is None:
        pytest.skip(f"kicad-cli is not installed here ({why})")


def test_h15_truth_script_runs_kicad_cli_and_finds_the_fab_pass_and_the_high_voltage_fail():
    _need_kicad_cli()
    local_file("H15_ecc83_preamp_fab_hv", "file_a")      # skips when the demo is not installed
    answers = run_truth("H15_ecc83_preamp_fab_hv")
    assert answers["meets_fab_sheet"] is True and answers["board"]["unconnected_items"] == 0
    assert not answers["high_voltage"]["passes_uncoated"] and not answers["high_voltage"]["passes_with_coating"]
    assert 0.55 <= answers["high_voltage"]["tightest_gap_mm"] <= 0.65


def test_h19_generated_data_files_are_reproducible(tmp_path):
    work = tmp_path / "uat" / "data"
    work.mkdir(parents=True)
    generator = work / "make_H19_data.py"
    generator.write_bytes((ROOT / "uat" / "data" / "make_H19_data.py").read_bytes())
    done = subprocess.run([sys.executable, "-I", str(generator)], capture_output=True, text=True, timeout=budget(120), stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr[-1000:]
    for name in ("H19_gear_pump_2000Hz.csv", "H19_gear_pump_1700Hz.csv"):
        assert (work / name).read_bytes() == (ROOT / "uat" / "data" / name).read_bytes(), f"{name} differs from its generator's output"


async def test_h15_tool_check_fab_pass_at_the_converted_limits_and_no_per_net_rule():
    board = local_file("H15_ecc83_preamp_fab_hv", "file_a")
    info = await tool("pcb_info", board_path=board)
    assert val(info, "copper_layers") == 2 and val(info, "track_count") == 59 and info["data"]["board"]["thickness_mm"] == 1.6
    assert close(val(info, "board_width"), 52.07, 1e-3) and close(val(info, "board_height"), 46.355, 1e-3)
    _need_kicad_cli()
    fab = await tool("pcb_drc", board_path=board, min_clearance="0.2032 mm", min_track_width="0.2032 mm")
    assert val(fab, "error_count") == 0 and val(fab, "unconnected_count") == 0
    wide = await tool("pcb_drc", board_path=board, min_clearance="2.5 mm", min_track_width="0.2032 mm")
    assert val(wide, "error_count") > 50, "one global clearance hits every net: the tool has no per-net rule for the 320 V net"


async def test_h16_tool_check_spring_tool_matches_the_closed_form_and_warns_about_buckling():
    truth = run_truth("H16_plunger_spring_buckling_fatigue")
    spring = await tool("mech_spring_compression", wire_diameter="2 mm", mean_diameter="16 mm", active_coils=13.5, end_type="squared_ground",
                        free_length="105 mm", deflection="48 mm", allowable_shear="900 MPa")
    assert close(val(spring, "spring_rate"), truth["rate_N_per_mm"], 2e-3) and close(val(spring, "load"), truth["force_actuated_N"], 2e-3)
    assert close(val(spring, "shear_stress"), truth["shear_stress_actuated_MPa"], 3e-3) and close(val(spring, "solid_height"), truth["solid_height_mm"], 1e-6)
    assert any("buckle" in w for w in spring["warnings"])
    assert truth["buckling"]["buckles_in_service"] and truth["static_ok"] and truth["fatigue_2e6_cycles"]["gerber_safety_factor"] < 1.2
    wrong = await tool("mech_spring_compression", wire_diameter="2 mm", mean_diameter="18 mm", active_coils=15.5, free_length="105 mm", deflection="48 mm")
    assert val(wrong, "load") < 0.7 * truth["force_actuated_N"], "total coils and the outside diameter in the formula give a rate far too low"


async def test_h17_tool_check_single_lump_on_the_housing_reproduces_the_element_peak():
    truth = run_truth("H17_brake_resistor_pulse_duty")
    housing = truth["periodic_case_max_degC"]
    pulse = await tool("thermal_transient", model="lumped", initial_temperature=f"{housing} degC", ambient_temperature=f"{housing} degC", conductivity="200 W/(m*K)",
                       density="2700 kg/m^3", specific_heat="1000 J/(kg*K)", surface_area="0.01 m^2", h="222.22 W/(m^2*K)", volume=f"{30 / 2700 / 1000} m^3",
                       heat_input="1500 W", times="0 s; 5 s")
    assert abs(val(pulse, "temperature_at_t_end") - truth["periodic_element_peak_degC"]) < 6.0
    assert truth["rule_of_thumb_would_pass"] and not truth["element_ok"] and truth["case_ok"]
    assert truth["first_pulse_peak_from_cold_degC"] < truth["element_limit_degC"] < truth["periodic_element_peak_degC"]


async def test_h18_tool_check_truss_tool_matches_the_method_of_joints_for_each_hoist_position():
    truth = run_truth("H18_monorail_hoist_roof_truss")
    nodes = "B0,0 m,0 m;B1,3 m,0 m;B2,6 m,0 m;B3,9 m,0 m;B4,12 m,0 m;T1,3 m,0.75 m;T2,6 m,1.5 m;T3,9 m,0.75 m"
    ends = {"BC1": "B0,B1", "BC2": "B1,B2", "BC3": "B2,B3", "BC4": "B3,B4", "TC1": "B0,T1", "TC2": "T1,T2", "TC3": "T2,T3", "TC4": "T3,B4",
            "V1": "T1,B1", "V2": "T2,B2", "V3": "T3,B3", "D1": "T1,B2", "D2": "T3,B2"}
    members = ";".join(f"{m},{e},210 GPa,850 mm^2,440000 mm^4" for m, e in ends.items())
    worst = {m: 0.0 for m in ends}
    for position in ("B1", "B2", "B3"):
        result = await tool("structures_truss", nodes=nodes, members=members, supports="B0,xy;B4,y",
                            loads=f"T1,0 kN,-3 kN;T2,0 kN,-3 kN;T3,0 kN,-3 kN;{position},0 kN,-30 kN")
        assert result["ok"]
        for member in result["data"]["members"]:
            worst[member["id"]] = max(worst[member["id"]], abs(member["axial_force"]["quantity"]) / 1e3)
    for m, e in truth["member_envelope_kN"].items():
        assert close(worst[m], max(abs(e["max_tension_kN"]), abs(e["max_compression_kN"])), 5e-3), m
    assert truth["governing_member"] == "TC1" and truth["slope_angle_deg"] == 14.04
    assert truth["hoist_at_midspan_B2_is_not_the_worst_for"], "the midspan run alone is not the envelope"


async def test_h19_tool_check_spectrum_peak_and_alias_calculator_against_the_independent_fft():
    truth = run_truth("H19_gear_pump_alias_two_rates")
    spectrum = await tool("dsp_spectrum", samples_file=str(ROOT / "uat" / "data" / "H19_gear_pump_2000Hz.csv"), sample_rate="2000 Hz", unit="g", window="hann",
                          peaks=8, remove_mean=True)
    top = spectrum["data"]["peaks"][0]
    assert abs(top["frequency_hz"] - truth["tallest_peak_2000Hz_Hz"]) < 0.3 and close(top["amplitude"], truth["tallest_peak_amplitude_g"], 0.05)
    folded = await tool("dsp_sampling", operation="alias", frequency=f"{truth['true_gear_mesh_Hz']} Hz", sample_rate="2000 Hz")
    assert abs(val(folded, "alias_frequency") - truth["gear_mesh_alias_at_2000Hz"]) < 0.05
    second = await tool("dsp_sampling", operation="alias", frequency=f"{truth['true_gear_mesh_Hz']} Hz", sample_rate="1700 Hz")
    assert abs(val(second, "alias_frequency") - truth["gear_mesh_alias_at_1700Hz"]) < 0.05
    assert truth["tallest_peak_is_an_alias"] and truth["true_gear_mesh_Hz"] == 1138.5


async def test_h20_tool_check_drive_sizing_matches_statics_and_counts_standstill_as_holding():
    truth = run_truth("H20_stage_hoist_regen_braking_resistor")
    up = "0.5 s,0 m/s,0.25 m/s,0 N;15.5 s,0.25 m/s,0.25 m/s,0 N;0.5 s,0.25 m/s,0 m/s,0 N;5 s,0 m/s,0 m/s,0 N;"
    down = "0.5 s,0 m/s,-0.25 m/s,0 N;15.5 s,-0.25 m/s,-0.25 m/s,0 N;0.5 s,-0.25 m/s,0 m/s,0 N;52 s,0 m/s,0 m/s,0 N"
    sizing = await tool("electric_drive_sizing", model="belt", profile=up + down, load_mass="600 kg", rotor_inertia="0.006 kg*m^2", gear_ratio=40,
                        efficiency=0.85, radius="0.1 m", gravity_angle="90 deg", rated_torque="14.49 N*m")
    assert close(val(sizing, "peak_torque_with_rotor"), truth["lifting_torque_peak_with_acceleration_Nm"], 1e-2)
    assert close(val(sizing, "holding_torque_motor_back_driven"), truth["lowering"]["torque_Nm"], 1e-2)
    assert val(sizing, "rms_torque_with_rotor") > truth["rms_torque_over_cycle_Nm"] * 1.5, "the tool keeps the motor holding at standstill; the spring brake of the scenario does not"
    assert val(sizing, "profile_thermal_torque_margin") < 0 and truth["rms_within_rated"]
    assert truth["braking_resistor"]["stock_values_that_work_ohm"] == [150.0, 400.0] and truth["braking_resistor"]["stock_value_too_high_ohm"] == [650.0]


async def test_h21_tool_check_make_part_and_dfm_against_the_closed_form_plate():
    pytest.importorskip("OCP", reason="OCP is not installed; run: uv sync --extra cad")
    truth = run_truth("H21_motor_adapter_plate_cnc")
    size = ["27.2 mm", "40 mm"]
    spec = {"params": {"L": "140 mm", "W": "100 mm", "T": "12 mm"}, "features": [
        {"op": "box", "name": "plate", "size": ["$L", "$W", "$T"]},
        {"op": "hole", "name": "bore", "at": [["70 mm", "50 mm", "$T"]], "axis": "-z", "diameter": "42 mm", "depth": "thru", "fit": "H7"},
        {"op": "hole", "name": "mount", "at": [["15 mm", "15 mm", "$T"], ["125 mm", "15 mm", "$T"], ["15 mm", "85 mm", "$T"], ["125 mm", "85 mm", "$T"]],
         "axis": "-z", "diameter": "9 mm", "depth": "thru"},
        {"op": "extrude", "name": "pocket_left", "plane": "xy", "offset": "4 mm", "profile": {"rect": {"size": size, "at": ["20 mm", "30 mm"]}}, "distance": "8 mm", "mode": "cut"},
        {"op": "extrude", "name": "pocket_right", "plane": "xy", "offset": "4 mm", "profile": {"rect": {"size": size, "at": ["92.8 mm", "30 mm"]}}, "distance": "8 mm", "mode": "cut"},
        {"op": "fillet", "name": "pocket_corners", "edges": "|z & concave", "radius": "3 mm"}]}
    part = await tool("geometry_make_part", spec=json.dumps(spec), name="adapter_plate", density="2700 kg/m^3", formats="step", preview="none")
    assert part["ok"], part
    assert close(val(part, "mass"), truth["mass_kg"], 5e-3) and close(val(part, "volume"), truth["volume_mm3"], 5e-3)
    step = next(a["path"] for a in part["artifacts"] if a["path"].endswith(".step"))
    dfm = await tool("geometry_check_dfm", model_path=step, process="cnc_milling", limits='{"min_wall": "2 mm", "tool_radius": "4 mm"}', tool_axis="+z")
    rules = dfm["data"]["summary"]["by_rule"]
    assert rules["cnc.internal_corner_radius"]["error"] == truth["dfm"]["pocket_corners_that_fail"] and rules["cnc.min_wall"]["error"] == 2
    assert close(val(dfm, "smallest_wall"), truth["dfm"]["wall_pocket_to_bore_mm"], 1e-2)


def test_runner_copies_native_pngs_and_skips_a_second_picture_of_the_same_name(tmp_path):
    runner = load_runner()
    job = tmp_path / "ws" / "20260101T000000Z-aaaa-plot_xy"
    job.mkdir(parents=True)
    (job / "plot.png").write_bytes(b"\x89PNG native")
    (job / "plot.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'/>", encoding="utf-8")
    (job / "input").mkdir()
    (job / "input" / "1-photo.png").write_bytes(b"\x89PNG staged input, not a tool result")
    made = runner.rasterise(tmp_path)
    names = sorted(Path(m).name for m in made)
    assert names == ["20260101T000000Z-aaaa-plot_xy_plot.png"]
    assert (tmp_path / "rendered" / names[0]).read_bytes() == b"\x89PNG native"
    assert not list((tmp_path / "rendered").glob("*.error.txt"))


def test_svg_rasteriser_passes_a_cjk_font_when_resvg_takes_one(monkeypatch, tmp_path):
    runner = load_runner()
    calls = []

    class Fake:
        @staticmethod
        def svg_to_bytes(**kwargs):
            calls.append(kwargs)
            if "sans_serif_family" in kwargs:
                raise TypeError("unexpected keyword")  # an older resvg_py: the helper must fall back to fewer parameters
            return b"PNG"

    monkeypatch.setitem(sys.modules, "resvg_py", Fake)
    font = tmp_path / "msjh.ttc"
    font.write_bytes(b"not a real font")  # only the file name and existence matter to the helper
    monkeypatch.setattr(runner, "CJK_FONTS", [str(font)])
    assert runner.svg_to_png("<svg/>") == b"PNG"
    assert "sans_serif_family" in calls[0], "the full set of font parameters is tried first"
    assert "font_files" in calls[-1] and "sans_serif_family" not in calls[-1]
    monkeypatch.setattr(runner, "CJK_FONTS", [])
    assert runner.svg_to_png("<svg/>") == b"PNG" and "font_files" not in calls[-1]


def test_skill_summary_reports_the_first_tool_and_the_skills_loaded():
    runner = load_runner()
    turns = [{"turn": 1, "tools": [{"name": "Read", "input": "{}"}, {"name": "Skill", "input": '{"skill": "eng-toolkit:eng-circuit-sim"}'}]},
             {"turn": 2, "tools": [{"name": "mcp__eng-toolkit__spice_simulate", "input": "{}"}]}]
    summary = runner.skill_summary(turns)
    assert summary["skills_loaded"] == [{"turn": 1, "skill": "eng-toolkit:eng-circuit-sim"}]
    assert summary["first_tool"] == "Read" and summary["first_tool_before_any_skill_load"] is True
    assert summary["tool_calls_before_first_skill"] == 1
    skill_first = runner.skill_summary([{"turn": 1, "tools": [{"name": "Skill", "input": '{"skill": "x"}'}]}])
    assert skill_first["first_tool_before_any_skill_load"] is False
    none = runner.skill_summary([{"turn": 1, "tools": []}])
    assert none["first_tool"] is None and none["first_tool_before_any_skill_load"] is False


def test_persona_prompt_tells_the_person_how_pictures_reach_it():
    runner = load_runner()
    prompt = runner.SIM_PROMPT
    assert "PICTURES SHOWN TO YOU" in prompt and "bare file path" in prompt
    assert len(prompt) < 2600, "keep the persona prompt short"
