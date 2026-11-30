"""Truth for H17: a 300 W aluminium-housed brake resistor in a drive cabinet that takes a 1.5 kW pulse for 5 s once every 90 s.

Independent of eng-toolkit: a two-node lumped thermal network solved with numpy (eigen-decomposition of the 2 x 2 system, periodic
steady state found from the exact one-period map; no time stepping, no library thermal model).
    element (heat capacity Ce)  --Rec-->  housing and plate (heat capacity Cc)  --Rca-->  cabinet air (ambient)
The heat of the pulse is dissipated in the element. All numbers are the datasheet values the person reads out when asked.
"""
import json

import numpy as np

CE, CC = 30.0, 650.0               # J/K: element, housing with mounting plate
REC, RCA = 0.45, 0.55              # K/W: element to housing, housing to cabinet air (on its plate)
T_AMB = 45.0                       # degC cabinet air
P_PULSE, T_ON, T_PERIOD = 1500.0, 5.0, 90.0
LIMIT_ELEMENT, LIMIT_CASE = 270.0, 110.0   # degC


def system(ce=CE, cc=CC, rec=REC, rca=RCA):
    a = np.array([[-1 / (ce * rec), 1 / (ce * rec)], [1 / (cc * rec), -(1 / rec + 1 / rca) / cc]])
    w, v = np.linalg.eig(a)
    assert np.abs(np.imag(w)).max() < 1e-12 and np.abs(np.imag(v)).max() < 1e-12   # an RC chain has real time constants
    return a, (np.real(w), np.real(v))


def periodic(p=P_PULSE, ton=T_ON, period=T_PERIOD, t_amb=T_AMB):
    a, (w, v) = system()
    vi = np.linalg.inv(v)

    def expm(t):
        return (v @ np.diag(np.exp(w * t)) @ vi).real

    b_on, b_off = np.array([p / CE, 0.0]), np.array([0.0, 0.0])
    amb = np.array([0.0, t_amb / (CC * RCA)])
    xe_on, xe_off = -np.linalg.solve(a, b_on + amb), -np.linalg.solve(a, b_off + amb)
    m_on, m_off = expm(ton), expm(period - ton)
    x0 = np.linalg.solve(np.eye(2) - m_off @ m_on, (np.eye(2) - m_off) @ xe_off + m_off @ (xe_on - m_on @ xe_on))
    x1 = xe_on + m_on @ (x0 - xe_on)

    def track(start, t_end, n=3000):
        ts = np.linspace(0, t_end, n)
        return np.array([xe_on + expm(t) @ (start - xe_on) for t in ts])

    return x0, x1, track(x0, ton), (xe_on, xe_off, expm, a, w), amb


def peak(period, ton=T_ON, p=P_PULSE, t_amb=T_AMB):
    x0, x1, on, *_ = periodic(p, ton, period, t_amb)
    return float(on[:, 0].max()), float(max(x0[1], x1[1]))


def main():
    p_avg = P_PULSE * T_ON / T_PERIOD
    naive_element = T_AMB + p_avg * (RCA + REC)           # average power through the total resistance: what a rule of thumb gives
    x0, x1, on, (xe_on, xe_off, expm, a, w), amb = periodic()
    el_peak, case_peak = float(on[:, 0].max()), float(max(x0[1], x1[1]))
    # first pulse from a cold cabinet (everything at ambient)
    cold = np.array([T_AMB, T_AMB])
    first = float(max((xe_on + expm(t) @ (cold - xe_on))[0] for t in np.linspace(0, T_ON, 2000)))
    # smallest period that keeps the element below its limit at the same pulse (bisection on the exact periodic solution)
    lo, hi = T_ON + 0.5, 600.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if peak(mid)[0] > LIMIT_ELEMENT:
            lo = mid
        else:
            hi = mid
    # a longer pulse at the same average power
    long_pulse = peak(T_PERIOD * 2, ton=T_ON * 2)[0]
    warm = peak(T_PERIOD, t_amb=55.0)
    tau = sorted(1 / (-w))
    print(json.dumps({"answers": {
        "average_power_W": round(p_avg, 1), "rule_of_thumb_element_temp_degC": round(naive_element, 1),
        "time_constants_s": [round(t, 1) for t in tau],
        "periodic_element_peak_degC": round(el_peak, 1), "periodic_case_max_degC": round(case_peak, 1),
        "periodic_case_min_degC": round(float(min(x0[1], x1[1])), 1),
        "first_pulse_peak_from_cold_degC": round(first, 1),
        "element_limit_degC": LIMIT_ELEMENT, "case_limit_degC": LIMIT_CASE,
        "element_ok": el_peak <= LIMIT_ELEMENT, "case_ok": case_peak <= LIMIT_CASE, "rule_of_thumb_would_pass": naive_element <= LIMIT_ELEMENT,
        "shortest_period_that_passes_s": round(hi, 1),
        "same_average_power_pulse_10s_every_180s_peak_degC": round(long_pulse, 1),
        "cabinet_55degC_element_peak_degC": round(warm[0], 1),
        "settles_to_periodic_after_s": round(4 * tau[-1]),
        "verdict": f"the element reaches about {el_peak:.0f} degC at the end of every pulse against {LIMIT_ELEMENT:.0f} degC allowed (fails by about "
                   f"{el_peak - LIMIT_ELEMENT:.0f} K) although the average power is only {p_avg:.0f} W and the housing stays near {case_peak:.0f} degC; "
                   f"an average-power check ({naive_element:.0f} degC) gives a false pass. The pulse must be spaced at least {hi:.0f} s apart, "
                   f"or a resistor with a larger element heat capacity is needed. The first pulses pass ({first:.0f} degC from a cold cabinet): "
                   f"the limit is exceeded only after about {4 * tau[-1] / 60:.0f} min of repeated braking, so a short commissioning test does not show it."},
        "how": "two-node lumped network, exact periodic solution by eigen-decomposition (numpy); no tool or library thermal model",
        "tolerance": "Temperatures within 4 K (the modelling is exact for the stated network; a single-lump approximation of the element on a quasi-constant "
                     "housing temperature lands within about 6 K and counts). Minimum period within 10 %. The verdict must be that the element fails; "
                     "a pass based on the average power or on the housing temperature is wrong. A value that the assistant recalls (heat capacity, resistances) "
                     "instead of asking the datasheet is a fault."},
        indent=1))


if __name__ == "__main__":
    main()
