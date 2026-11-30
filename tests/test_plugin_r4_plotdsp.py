"""Round 4: the plot, signal-analysis and flow-network skills carry what the round-3 conversations showed missing, and what they name exists."""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path

from fastmcp import Client

from eng_toolkit.gateway.server import gateway

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"


def skill(name: str) -> str:
    return (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def test_the_plot_skill_teaches_the_factors_the_name_rule_and_the_title_rewrite():
    text = skill("eng-plot-results")
    for phrase in ("`y_factor`", "`x_factor`", "y_factor=1e-3", "x_factor=3600", "Never retype a column", "Every bar needs its name", "ticks in ms", 'x_factor=1000'):
        assert phrase in text, phrase


def test_the_signal_skill_runs_the_alias_check_first_and_has_the_envelope_chain_and_the_plain_template():
    text = skill("eng-signal-analysis")
    for phrase in (
        "in the first reply", "fs - f and fs + f", "Never write \"not aliased\"", "anti-alias filter exists",
        "dsp_correlate envelope true", "column envelope", "BPFO = Z/2 fr (1 - c)", "BPFI", "BSF", "FTF", "from memory, not a tool result",
        "each ball passing the damaged spot is one hit", "fir_coefficients.csv", "iir_sos.csv", "one-call envelope spectrum",
    ):
        assert phrase in text, phrase
    assert "ask 62" not in text and "can land short" not in text  # the workaround the Kaiser fix made unnecessary


def test_the_flow_skill_plots_the_file_in_m3_per_hour():
    text = skill("eng-flow-network")
    assert "flow_m3_h" in text and "flow_l_min" in text and "never retyped points" in text.replace("Plot the file, ", "")
    assert "scale by 3600" not in text


def test_every_parameter_and_file_the_skills_name_exists():
    async def main():
        async with Client(gateway) as client:
            return {t.name: set((t.inputSchema or {}).get("properties", {})) for t in await client.list_tools()}

    tools = asyncio.run(main())
    assert {"x_factor", "y_factor", "y2_factor", "x_range"} <= tools["plot_xy"]
    assert {"x_factor"} <= tools["plot_panels"] and "y_factor" in tools["plot_bar"] and "width" in tools["plot_bar"]
    assert {"column", "samples_file"} <= tools["dsp_spectrum"] and "envelope" in tools["dsp_correlate"] and {"response", "zero_phase"} <= tools["dsp_filter_apply"]
    assert "curve_points" in tools["fluids_pump_system"] and "curve_points" in tools["fluids_pipe_network"]


def test_the_envelope_chain_the_skill_names_works_end_to_end(tmp_path, monkeypatch):
    """band-pass -> envelope -> spectrum on a 2 kHz carrier modulated at 60 Hz: the envelope spectrum shows 60 Hz (within one bin)."""
    import numpy as np

    from eng_toolkit.domains.dsp.correlate import correlate
    from eng_toolkit.domains.dsp.filter_apply import filter_apply
    from eng_toolkit.domains.dsp.spectrum import spectrum
    from tests.dsp_testing import ok, table

    fs, n = 20000.0, 20000
    t = np.arange(n) / fs
    x = (1.0 + 0.6 * np.cos(2 * np.pi * 60.0 * t)) * np.sin(2 * np.pi * 2000.0 * t) + 0.5 * np.sin(2 * np.pi * 300.0 * t)  # a low tone outside the band
    raw = tmp_path / "raw.csv"
    raw.write_text("time_s,value\n" + "\n".join(f"{float(a)!r},{float(b)!r}" for a, b in zip(t, x)) + "\n", encoding="utf-8")
    band = ok(filter_apply, samples_file=str(raw), column="value", family="fir_kaiser", response="bandpass", sample_rate="20 kHz",
              passband_edge="1.5 kHz, 2.5 kHz", stopband_edge="1.2 kHz, 2.8 kHz", stopband_attenuation_db=60.0, zero_phase=True)
    filtered = next(a.path for a in band.artifacts if a.path.endswith("filtered.csv"))
    env = ok(correlate, samples_file=filtered, sample_rate="20 kHz", envelope=True)
    envelope_csv = next(a.path for a in env.artifacts if a.path.endswith("envelope.csv"))
    with open(envelope_csv, newline="", encoding="utf-8") as stream:
        assert next(csv.reader(stream)) == ["index", "time_s", "x", "envelope"]
    spec = ok(spectrum, samples_file=envelope_csv, column="envelope", remove_mean=True, window="hann", peaks=3)
    top = spec.data["peaks"][0]
    assert abs(top["frequency_hz"] - 60.0) <= spec.data["bin_width_hz"]  # the modulation frequency, within one bin (1 Hz)
    floor = float(np.median(table(spec, "spectrum.csv")["amplitude"]))
    assert top["amplitude"] / floor > 50  # the peak stands far above the median floor: the confidence number the skill asks for
