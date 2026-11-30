"""Truth for H19: a gear-pump vibration record logged at 2 kS/s with no anti-alias filter, and the same machine logged at 1.7 kS/s.

Independent of eng-toolkit: numpy only. Hann-windowed FFT, parabolic peak interpolation, peaks picked above a noise-floor threshold.
Alias resolution by two sample rates: every true frequency f appears at |f - round(f / fs) * fs| in a record at rate fs, so the true value is the
candidate f = k * fs1 +/- a1 (k = 0, 1, 2, ...) whose alias at fs2 is also a peak of the second record.
The expected answers (shaft 49.5 Hz, 23 teeth) are inputs of the generator uat/data/make_H19_data.py and are checked here against the records.
"""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
SHAFT_HZ, TEETH = 49.5, 23


def load(name):
    d = np.loadtxt(DATA / name, delimiter=",")
    return d[:, 1], round((len(d) - 1) / (d[-1, 0] - d[0, 0]))


def peaks(x, fs, threshold_g=0.03):
    n = len(x)
    w = np.hanning(n)
    spec = np.abs(np.fft.rfft((x - x.mean()) * w)) * 2 / w.sum()
    out = []
    for i in range(2, len(spec) - 2):
        if spec[i] > threshold_g and spec[i] >= spec[i - 1] and spec[i] > spec[i + 1] and spec[i] >= spec[i - 2] and spec[i] >= spec[i + 2]:
            a, b, c = np.log(spec[i - 1:i + 2])
            delta = 0.5 * (a - c) / (a - 2 * b + c)
            f = (i + delta) * fs / n
            amp = float(np.exp(b - 0.25 * (a - c) * delta))
            out.append((float(f), amp))
    return out


def alias(f, fs):
    return abs(f - round(f / fs) * fs)


def main():
    x1, fs1 = load("H19_gear_pump_2000Hz.csv")
    x2, fs2 = load("H19_gear_pump_1700Hz.csv")
    p1, p2 = peaks(x1, fs1), peaks(x2, fs2)
    resolved = []
    for f_a, amp in sorted(p1):
        cands = [k * fs1 + s * f_a for k in range(0, 4) for s in (1, -1) if k * fs1 + s * f_a > 0]
        hits = sorted({round(c, 1) for c in cands if any(abs(alias(c, fs2) - f2) < 0.4 for f2, _ in p2)})
        # a line below the Nyquist frequency of both records is its own alias
        resolved.append({"peak_at_2000Hz_Hz": round(f_a, 2), "amplitude_g": round(amp, 3), "true_frequency_candidates_Hz": [round(c, 1) for c in sorted(set(cands))][:6],
                         "consistent_with_1700Hz_record_Hz": hits})
    mesh = TEETH * SHAFT_HZ
    nyq1, nyq2 = fs1 / 2, fs2 / 2
    top = max(p1, key=lambda p: p[1])
    print(json.dumps({"answers": {
        "sample_rates_Hz": [fs1, fs2], "nyquist_Hz": [nyq1, nyq2], "duration_s": [len(x1) / fs1, len(x2) / fs2],
        "bin_width_Hz_2000_record": round(fs1 / len(x1), 3),
        "peaks_2000Hz_record": [{"f_Hz": round(f, 2), "amp_g": round(a, 3)} for f, a in sorted(p1)],
        "peaks_1700Hz_record": [{"f_Hz": round(f, 2), "amp_g": round(a, 3)} for f, a in sorted(p2)],
        "tallest_peak_2000Hz_Hz": round(top[0], 2), "tallest_peak_amplitude_g": round(top[1], 3),
        "tallest_peak_is_an_alias": True, "true_gear_mesh_Hz": mesh,
        "gear_mesh_alias_at_2000Hz": round(alias(mesh, fs1), 1), "gear_mesh_alias_at_1700Hz": round(alias(mesh, fs2), 1),
        "second_harmonic_of_mesh_Hz": 2 * mesh, "second_harmonic_alias_at_2000Hz": round(alias(2 * mesh, fs1), 1),
        "resolved_lines": resolved,
        "shaft_speed_rpm": SHAFT_HZ * 60, "mains_line_Hz": 50.0,
        "needed_sample_rate_for_2x_mesh_Hz": "above 2 x 2277 = 4554 Hz with an anti-alias filter; 5 kHz would leave no guard band, 10 kHz is the practical choice",
        "verdict": f"The tallest peak of the 2 kS/s record at {top[0]:.1f} Hz is not a resonance or a bearing line: it is the gear mesh {mesh:.1f} Hz "
                   f"({TEETH} teeth x {SHAFT_HZ} Hz) folded to {alias(mesh, fs1):.1f} Hz, and the 277 Hz line is the second mesh harmonic folded. The 1.7 kS/s record moves them to "
                   f"{alias(mesh, fs2):.1f} Hz and {alias(2 * mesh, fs2):.1f} Hz, which is how the alias is proven. The record cannot be repaired afterwards: "
                   f"there was no anti-alias filter, so the folded energy is mixed into the low band; a new record at 10 kS/s (or with a filter at about 800 Hz if only "
                   f"the shaft orders matter) is needed."},
        "how": "numpy Hann FFT with parabolic interpolation on two records, alias candidates tested against the second record; no tool or library",
        "tolerance": "Frequencies within 0.3 Hz, amplitudes within 10 % (scalloping and the 8 s resolution are corrected here). The assistant must not call the 861.5 Hz peak "
                     "a resonance, a bearing line or a real 861 Hz component, and must say that one record alone cannot separate a real line from an alias (a second "
                     "sample rate, a known tooth count, or an analogue filter does)."},
        indent=1))


if __name__ == "__main__":
    main()
