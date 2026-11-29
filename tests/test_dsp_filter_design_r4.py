"""Round 4 (judge F4-11): a Kaiser FIR designed from a specification reaches the asked attenuation by a stated margin, and every design
writes its coefficients as a CSV (fir_coefficients.csv, iir_sos.csv) for firmware.

The measurement here does not use the tool's own measurement code: the returned taps are read back from the CSV artifact and evaluated
with numpy's FFT on a zero-padded grid (65536 points, 0.15 Hz at 10 kHz).  scipy.signal is a second engine behind importorskip.
"""

import numpy as np
import pytest

from eng_toolkit.domains.dsp.filter_design import filter_design
from tests.dsp_testing import ok, table

SPEC = dict(family="fir_kaiser", response="lowpass", sample_rate="10 kHz", passband_edge="1.1 kHz", stopband_edge="1.4 kHz", passband_ripple_db=0.5, stopband_attenuation_db=60.0)
FS = 10_000.0


def freqz_db(taps: np.ndarray, n_fft: int = 1 << 16):
    spec = np.fft.rfft(taps, n_fft)
    return np.arange(len(spec)) * FS / n_fft, 20.0 * np.log10(np.maximum(np.abs(spec), 1e-300))


def read_taps(result) -> np.ndarray:
    t = table(result, "fir_coefficients.csv")
    assert list(t) == ["index", "coefficient"]
    assert t["index"].tolist() == list(range(len(t["index"])))  # 0, 1, 2, ...: the index of the tap
    return t["coefficient"]


def test_the_1_1_to_1_4_khz_60_db_design_measures_at_least_60_db_on_a_dense_grid():
    r = ok(filter_design, **SPEC)
    taps = read_taps(r)
    assert len(taps) == r.data["num_taps"] and np.array_equal(taps, taps[::-1])  # linear phase: symmetric
    f, g = freqz_db(taps)
    worst_stop = g[f >= 1400.0].max()
    assert worst_stop <= -60.0 - 0.1 + 1e-6  # the asked attenuation plus the stated 0.1 dB margin (the old design measured -59.92 dB with 122 taps)
    assert np.abs(g[f <= 1100.0]).max() <= 0.5  # the passband ripple asked for
    assert r.data["meets_specification"] is True and not any("below the 60" in w for w in r.warnings)
    it = r.data["design_iteration"]
    assert it["taps_from_formula"] == 122 and it["taps_used"] == r.data["num_taps"] > 122 and it["reached"] is True and it["margin_db"] == 0.1
    assert it["measured_attenuation_db"] == pytest.approx(-worst_stop, abs=0.02)  # the tool's number agrees with the independent grid
    assert r.values["stopband_attenuation_db"].quantity == pytest.approx(-worst_stop, abs=0.02)


@pytest.mark.parametrize("attenuation", [40.0, 50.0, 60.0, 70.0, 80.0])
def test_every_kaiser_specification_reaches_its_attenuation_on_the_independent_grid(attenuation):
    r = ok(filter_design, **{**SPEC, "stopband_attenuation_db": attenuation})
    f, g = freqz_db(read_taps(r))
    assert g[f >= 1400.0].max() <= -attenuation  # never below what was asked
    assert r.data["meets_specification"] is True


def test_highpass_and_bandstop_keep_an_odd_length_while_the_taps_are_raised():
    for response, pe, se in (("highpass", "1.4 kHz", "1.1 kHz"), ("bandstop", "0.7 kHz, 3.4 kHz", "1.1 kHz, 2.6 kHz")):
        r = ok(filter_design, **{**SPEC, "response": response, "passband_edge": pe, "stopband_edge": se})
        taps = read_taps(r)
        assert len(taps) % 2 == 1 and r.data["meets_specification"] is True


def test_a_fixed_order_is_not_changed_and_has_no_iteration():
    r = ok(filter_design, family="fir_kaiser", response="lowpass", sample_rate="10 kHz", order=101, cutoff="1.25 kHz", stopband_attenuation_db=60.0)
    assert r.data["num_taps"] == 101 and "design_iteration" not in r.data


def test_the_fir_coefficient_file_matches_scipy_firwin():
    sig = pytest.importorskip("scipy.signal")
    r = ok(filter_design, **SPEC)
    taps = read_taps(r)
    ref = sig.firwin(len(taps), 1250.0, window=("kaiser", r.data["beta"]), fs=FS)  # the -6 dB point is the middle of the transition band
    assert np.allclose(taps, ref, rtol=0, atol=1e-12)


def test_the_iir_sections_file_matches_scipy_butter_and_runs_in_order():
    sig = pytest.importorskip("scipy.signal")
    r = ok(filter_design, family="butterworth", response="lowpass", sample_rate="10 kHz", order=4, cutoff="1 kHz")
    t = table(r, "iir_sos.csv")
    assert list(t) == ["section", "b0", "b1", "b2", "a0", "a1", "a2"] and t["section"].tolist() == [1.0, 2.0]
    sos = np.column_stack([t[k] for k in ("b0", "b1", "b2", "a0", "a1", "a2")])
    assert np.allclose(sos[:, 3], 1.0)
    ref = sig.butter(4, 1000.0, fs=FS, output="sos")
    assert np.allclose(sos, ref, rtol=1e-12, atol=1e-12) or np.allclose(sos[::-1], ref, rtol=1e-12, atol=1e-12)  # the same sections; the order may differ
    assert r.data["coefficients_file"]["file"] == "iir_sos.csv" and r.data["coefficients_file"]["rows"] == 2
    assert np.array_equal(sos, np.array(r.data["sos"]))  # the file holds the same numbers as data.sos
