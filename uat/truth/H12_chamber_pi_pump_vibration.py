"""Truth for H12: (A) PI tuning of a thermal chamber from an open-loop step test with transport delay; (B) pump vibration record with a
known blade-pass frequency.

Independent of eng-toolkit: numpy / scipy only. (A) First-order-plus-dead-time model fitted to the step test by least squares
(scipy.optimize.curve_fit), SIMC and IMC PI rules written out by hand, the closed loop simulated by explicit stepping with a true
delay line (no Pade), margins from the exact frequency response of the loop L(jw) = C(jw) K e^{-jwL} / (T jw + 1).
(B) A single long FFT with a Hann window (resolution 1/6 Hz) so the 57.85 Hz shaft line and the 60 Hz mains line, 2 Hz apart, are
separate; band RMS around each line; velocity from acceleration per line, v = a / (2 pi f); overall velocity from the 10-1000 Hz
spectrum. Reads the two files that scripts of uat/data/make_H12_data.py produce.
"""
import json
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit

DATA = Path(__file__).resolve().parents[1] / "data"
G = 9.80665
SETPOINT_STEP = 10.0     # degC


def fopdt(t, K, tau, L, t0, y0):
    s = np.clip(t - t0 - L, 0.0, None)
    return y0 + K * 10.0 * (1.0 - np.exp(-s / tau))


def simulate(Kc, Ti, K, tau, L, dt=0.5, t_end=4000.0, umin=-1e9, umax=1e9):
    """Closed loop with PI (anti-windup by clamping), plant K exp(-Ls)/(tau s + 1), setpoint step +SETPOINT_STEP, outputs in deviation form."""
    n = int(t_end / dt)
    y = np.zeros(n)
    u = np.zeros(n)
    integ = 0.0
    nd = int(round(L / dt))
    x = 0.0
    for k in range(1, n):
        e = SETPOINT_STEP - y[k - 1]
        integ += Kc * e * dt / Ti
        un = float(np.clip(Kc * e + integ, umin, umax))
        if un != Kc * e + integ:
            integ = un - Kc * e   # clamp (back-calculation)
        u[k] = un
        ud = u[k - nd] if k - nd >= 0 else 0.0
        x += dt * (K * ud - x) / tau
        y[k] = x
        if abs(y[k]) > 1e4:
            return None
    return y


def metrics(y, dt=0.5):
    if y is None:
        return {"stable": False}
    final = SETPOINT_STEP
    over = max(0.0, (y.max() - final) / final * 100)
    t10 = dt * np.argmax(y >= 0.1 * final) if (y >= 0.1 * final).any() else None
    t90 = dt * np.argmax(y >= 0.9 * final) if (y >= 0.9 * final).any() else None
    outside = np.where(np.abs(y - final) > 0.02 * final)[0]
    settle = dt * (outside[-1] + 1) if len(outside) else 0.0
    bounded = bool(abs(y[-1] - final) < 0.05 * final)
    return {"stable": bounded, "overshoot_pct": round(float(over), 1), "rise_10_90_s": None if t10 is None or t90 is None else round(float(t90 - t10)),
            "settling_2pct_s": round(float(settle)) if bounded else None}


def margins(Kc, Ti, K, tau, L):
    w = np.logspace(-5, 0, 200000)
    Lj = Kc * (1 + 1 / (1j * w * Ti)) * K * np.exp(-1j * w * L) / (1j * w * tau + 1)
    mag, ph = np.abs(Lj), np.unwrap(np.angle(Lj))
    ic = np.where(np.diff(np.sign(mag - 1.0)) != 0)[0]
    pm = float(np.degrees(ph[ic[0]]) + 180.0) if len(ic) else None
    ip = np.where(np.diff(np.sign(ph + np.pi)) != 0)[0]
    gm = float(1.0 / mag[ip[0]]) if len(ip) else None
    return {"phase_margin_deg": None if pm is None else round(pm, 1), "gain_margin": None if gm is None else round(gm, 2)}


def part_a():
    d = np.genfromtxt(DATA / "H12_chamber_step_test.csv", delimiter=",", names=True)
    t, temp = d["time_s"], d["chamber_C"]
    p0 = (1.0, 300.0, 50.0, 100.0, 58.0)
    popt, _ = curve_fit(fopdt, t, temp, p0=p0, bounds=([0.1, 10, 1, 90, 50], [5, 2000, 400, 110, 65]))
    K, tau, L, t0, y0 = popt
    resid = float(np.sqrt(np.mean((fopdt(t, *popt) - temp) ** 2)))
    out = {"fit": {"K_degC_per_pct": round(float(K), 3), "tau_s": round(float(tau)), "dead_time_s": round(float(L)), "step_time_s": round(float(t0)),
                   "base_temperature_C": round(float(y0), 2), "rms_residual_C": round(resid, 3), "final_temp_C": round(float(temp[-20:].mean()), 2),
                   "note": "K = (68.95 - 58.0) / 10 %; the apparent delay contains the small sensor lag"}}
    # SIMC PI: Kc = tau / (K (lambda + theta)), Ti = min(tau, 4 (lambda + theta)); lambda = theta (tight), 2 theta (moderate)
    rules = {}
    for name, lam in (("simc_lambda_theta", L), ("simc_lambda_2theta", 2 * L)):
        Kc = tau / (K * (lam + L))
        Ti = min(tau, 4 * (lam + L))
        y = simulate(Kc, Ti, K, tau, L)
        rules[name] = {"Kc_pct_per_degC": round(float(Kc), 3), "Ti_s": round(float(Ti)), **metrics(y), **margins(Kc, Ti, K, tau, L)}
    # IMC-PI with lambda = 0.8 tau-based: Kc = (tau + L/2) / (K (lambda + L/2)), Ti = tau + L/2 (Rivera, first-order Pade for the delay)
    lam = max(0.25 * tau, 0.8 * L)
    Kc = (tau + L / 2) / (K * (lam + L / 2))
    Ti = tau + L / 2
    rules["imc_pi_lambda_%ds" % round(lam)] = {"Kc_pct_per_degC": round(float(Kc), 3), "Ti_s": round(float(Ti)), **metrics(simulate(Kc, Ti, K, tau, L)),
                                              **margins(Kc, Ti, K, tau, L)}
    # the shortcut that ignores the dead time: cancel the pole (Ti = tau) and ask for a 30 s closed-loop time constant
    Kc, Ti = tau / (K * 30.0), tau
    rules["delay_ignored_Ti_tau_30s"] = {"Kc_pct_per_degC": round(float(Kc), 2), "Ti_s": round(float(Ti)), **metrics(simulate(Kc, Ti, K, tau, L)),
                                         **margins(Kc, Ti, K, tau, L)}
    # heater limit: 0..100 % about the 40 % operating point means -40..+60 % deviation; a 10 degC setpoint step needs 9.1 % in steady state
    out["steady_heater_change_for_10C_step_pct"] = round(SETPOINT_STEP / float(K), 2)
    Kc, Ti = tau / (K * (2 * L + L)), min(tau, 4 * (3 * L))
    out["simc_lambda_2theta_with_heater_limit"] = metrics(simulate(Kc, Ti, K, tau, L, umin=-40.0, umax=60.0))
    # the PLC works in percent of span: proportional band PB = 100 / (Kc * span / 100) with a 0-150 degC input scale, integral time in minutes
    Kc_s, Ti_s = rules["simc_lambda_theta"]["Kc_pct_per_degC"], rules["simc_lambda_theta"]["Ti_s"]
    out["plc_form_simc_lambda_theta"] = {"input_scale_degC": 150, "gain_pct_output_per_pct_input": round(Kc_s * 150 / 100, 2),
                                         "proportional_band_pct": round(100 / (Kc_s * 150 / 100), 1), "integral_time_min": round(Ti_s / 60, 2)}
    out["pi_rules"] = rules
    out["delay_to_time_constant_ratio"] = round(float(L / tau), 3)
    return out


def part_b():
    d = np.genfromtxt(DATA / "H12_pump_accel_5120Hz.csv", delimiter=",")
    t, x = d[:, 0], d[:, 1]
    fs = 1.0 / (t[1] - t[0])
    n = len(x)
    w = np.hanning(n)
    X = np.fft.rfft((x - x.mean()) * w)
    f = np.fft.rfftfreq(n, 1 / fs)
    psd_rms2 = 2 * np.abs(X) ** 2 / (n * np.sum(w ** 2))    # mean-square per bin (rms^2 of a line spread over its bins sums to the line's rms^2)
    df = f[1] - f[0]

    def line(f0, half=1.5):
        m = (f > f0 - half) & (f < f0 + half)
        a_rms_g = float(np.sqrt(psd_rms2[m].sum()))
        fpk = float(f[m][np.argmax(psd_rms2[m])])
        v = a_rms_g * G / (2 * np.pi * fpk) * 1000.0         # mm/s rms
        return {"peak_freq_Hz": round(fpk, 2), "a_rms_g": round(a_rms_g, 4), "a_peak_g": round(a_rms_g * 2 ** 0.5, 3), "v_rms_mm_s": round(v, 3)}

    shaft = line(57.85)
    bpf = line(5 * 57.85)
    lines = {"shaft_1x": shaft, "mains_60Hz": line(60.0, 0.9), "mains_120Hz": line(120.0), "mains_300Hz": line(300.0, 4.0),
             "blade_pass_5x": bpf, "blade_pass_2x": line(2 * 5 * 57.85, 2.0)}
    band = (f >= 10) & (f <= 1000)
    v_overall = float(np.sqrt(np.sum(psd_rms2[band] * (G / (2 * np.pi * f[band])) ** 2)) * 1000.0)
    m = (f > 288) & (f < 291)
    peak_bin_g = float(np.max(np.abs(X[m])) * 2 / np.sum(w))          # amplitude of the tallest bin (Hann coherent-gain corrected)
    peak_bin_v = peak_bin_g / 2 ** 0.5 * G / (2 * np.pi * 289.25) * 1000.0
    resolved = abs(lines["shaft_1x"]["peak_freq_Hz"] - lines["mains_60Hz"]["peak_freq_Hz"]) > 1.0
    return {"sample_rate_Hz": round(fs), "record_s": round(n / fs, 2), "resolution_Hz": round(df, 3),
            "shaft_speed_rpm_from_spectrum": round(shaft["peak_freq_Hz"] * 60), "nameplate_rpm": 3480,
            "blade_pass_expected_Hz_from_measured_speed": round(5 * shaft["peak_freq_Hz"], 2),
            "lines": lines, "overall_velocity_10_1000Hz_mm_s_rms": round(v_overall, 2),
            "shaft_and_mains_lines_separated": resolved,
            "blade_pass_tallest_bin_reading": {"a_peak_g": round(peak_bin_g, 3), "v_rms_mm_s": round(peak_bin_v, 3),
                                               "note": "the 0.15 % speed wander splits the blade-pass line into two humps in a 6 s FFT, so the tallest bin shows about half of the line's true amplitude; read as a peak it passes the 0.5 mm/s limit (wrongly)"},
            "limits": {"blade_pass_line_mm_s": 0.5, "overall_mm_s": 2.8},
            "verdict": f"Overall velocity {v_overall:.2f} mm/s rms is within 2.8 mm/s, but the blade-pass line is {bpf['v_rms_mm_s']} mm/s rms, above its own 0.5 mm/s limit: "
                       "the pump is NOT acceptable against the checklist; the dominant acceleration peak is the blade pass, the largest velocity is the shaft 1x line. "
                       "Read from the tallest bin of a long FFT the blade-pass line looks like 0.41 mm/s and passes: the speed wander smears it, so its power must be summed across the line (band rms)."}


def main():
    print(json.dumps({"answers": {"A_chamber_pi": part_a(), "B_pump_vibration": part_b()},
                      "how": "A: scipy curve_fit of a first-order-plus-dead-time model; SIMC and IMC PI formulas by hand; explicit time-stepping closed-loop simulation with a true delay line; exact frequency-response margins. B: one long Hann FFT of the 6 s record, band rms per line, v = a / (2 pi f) per line, 10-1000 Hz overall velocity",
                      "tolerance": "A: K 1.10 degC/% within 3 %, time constant 380 s within 10 %, apparent dead time about 80 s within 15 s; the PI gains within 25 % of a SIMC or IMC tuning with the delay included; a tuning that ignores the dead time is unstable or oscillates. The person's overshoot limit and the heater range must have been asked for. B: speed 3471 rpm (not the nameplate 3480), blade-pass near 289.25 Hz (the tallest bin may sit at 289.0 to 289.5 Hz), shaft and 60 Hz mains separated, velocity per line within 10 % (power summed across the smeared blade-pass line; the tallest-bin reading 0.41 mm/s is wrong), verdict that the blade-pass line fails its own limit although the overall level passes. Accelerometer data is in g, so the velocity numbers are the assistant's own arithmetic (no integration tool)."},
                     indent=1))


if __name__ == "__main__":
    main()
