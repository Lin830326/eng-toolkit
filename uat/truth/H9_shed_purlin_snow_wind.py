"""Truth for H9: IPE purlin of a pitched shed roof (18 degrees, 6 m span, 1.5 m spacing along the slope, one sag rod at mid-span)
under dead load, snow and wind suction, working-stress rule 0.6 fy (S235 = 141 MPa), deflection limit span/250 on the resultant.

Independent of eng-toolkit: closed-form beam formulas for the strong axis (simply supported) and a small numpy Euler-Bernoulli
finite-element model for the weak axis (two equal spans, the sag rod is a vertical support in the weak direction). Catalogue
section values are the usual IPE table values (Eurocode section tables), listed below. The wind acts perpendicular to the roof:
the person's belief 'vertical on the roof' is computed too so the difference can be seen.
"""
import json
import math

import numpy as np

SLOPE = math.radians(18.0)
L = 6.0            # m purlin span between frames
S = 1.5            # m spacing measured along the slope
SNOW_PLAN = 0.9    # kN/m2 on the horizontal projection
DEAD_ROOF = 0.25   # kN/m2 of roof surface (sheeting, insulation, fixings), purlin weight separate
WIND_SUCTION = 0.55  # kN/m2 perpendicular to the roof, outward
FY = 235.0
ALLOW = 0.6 * FY   # MPa working stress
E = 210e9
LIMIT = L / 250.0  # m
G = 9.81
# catalogue values: Iy, Iz in cm4, Wy, Wz in cm3 (elastic), mass kg/m
SECTIONS = {"IPE 140": (541.0, 44.9, 77.3, 12.3, 12.9), "IPE 160": (869.0, 68.3, 109.0, 16.7, 15.8),
            "IPE 180": (1317.0, 101.0, 146.0, 22.2, 18.8)}


def beam_fe(q, n_el_per_span, spans, EI):
    """Continuous beam on rigid supports at the span ends (numpy FE): returns x, M (sagging positive, kN*m), deflection w (m, +down)."""
    nel = n_el_per_span * len(spans)
    xs = np.concatenate([[0.0]] + [sum(spans[:i]) + np.linspace(0, spans[i], n_el_per_span + 1)[1:] for i in range(len(spans))])
    ndof = 2 * len(xs)
    K = np.zeros((ndof, ndof))
    F = np.zeros(ndof)
    for e in range(nel):
        h = xs[e + 1] - xs[e]
        k = EI / h ** 3 * np.array([[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                                     [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]])
        f = q * h / 2 * np.array([1, h / 6, 1, -h / 6])
        idx = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
        K[np.ix_(idx, idx)] += k
        F[idx] += f
    supports = [0] + [n_el_per_span * (i + 1) for i in range(len(spans))]
    fixed = [2 * s for s in supports]
    free = [d for d in range(ndof) if d not in fixed]
    u = np.zeros(ndof)
    u[free] = np.linalg.solve(K[np.ix_(free, free)], F[free])
    # moment at nodes from the element end forces (sagging positive)
    M = np.zeros(len(xs))
    for e in range(nel):
        h = xs[e + 1] - xs[e]
        idx = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
        k = EI / h ** 3 * np.array([[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                                     [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]])
        f = q * h / 2 * np.array([1, h / 6, 1, -h / 6])
        end = k @ u[idx] - f
        if e == 0:
            M[0] = end[1] * -1.0
        M[e + 1] = end[3]
    return xs, M, u[0::2]


def case(name, I, qn, qt, Iy, Iz, Wy, Wz):
    """qn perpendicular to the roof (strong axis), qt along the slope (weak axis), kN/m, positive downward / down-slope."""
    My = qn * L * L / 8
    dn_mid = 5 * qn * 1e3 * L ** 4 / (384 * E * Iy)
    xs, Mz, wz = beam_fe(qt * 1e3, 60, [L / 2, L / 2], E * Iz)  # N*m
    xs2 = np.linspace(0, L, len(xs))
    Mstrong = qn * xs * (L - xs) / 2
    wn = qn * 1e3 * xs * (L ** 3 - 2 * L * xs ** 2 + xs ** 3) / (24 * E * Iy)
    sigma = np.abs(Mstrong) * 1e3 / Wy / 1e6 + np.abs(Mz) / Wz / 1e6
    res = np.hypot(wn, wz)
    k = int(np.argmax(sigma))
    return {"qn_kN_per_m": round(qn, 3), "qt_kN_per_m": round(qt, 3), "M_strong_mid_kNm": round(My, 3),
            "M_weak_at_rod_kNm": round(float(np.abs(Mz).max()) / 1e3, 3), "M_weak_closed_form_qL2/8_kNm": round(qt * (L / 2) ** 2 / 8, 3),
            "max_corner_stress_MPa": round(float(sigma[k]), 1), "at_x_m": round(float(xs[k]), 2),
            "deflection_normal_mid_mm": round(dn_mid * 1e3, 1), "deflection_weak_max_mm": round(float(wz.max()) * 1e3, 2),
            "deflection_resultant_max_mm": round(float(res.max()) * 1e3, 1)}


def main():
    out = {}
    for name, (Iy_c, Iz_c, Wy_c, Wz_c, mass) in SECTIONS.items():
        Iy, Iz, Wy, Wz = Iy_c * 1e-8, Iz_c * 1e-8, Wy_c * 1e-6, Wz_c * 1e-6
        self_w = mass * G / 1000.0  # kN/m, vertical
        dead_v = DEAD_ROOF * S + self_w
        snow_v = SNOW_PLAN * S * math.cos(SLOPE)   # vertical kN/m (plan width of one purlin bay is S cos a)
        down = dead_v + snow_v
        down_case = case(name, "dead+snow", down * math.cos(SLOPE), down * math.sin(SLOPE), Iy, Iz, Wy, Wz)
        # wind suction case: dead only (no snow with the extreme suction), wind normal outward
        up_qn = dead_v * math.cos(SLOPE) - WIND_SUCTION * S   # negative = net uplift, normal to the roof
        up_qt = dead_v * math.sin(SLOPE)
        up_case = case(name, "dead+wind", up_qn, up_qt, Iy, Iz, Wy, Wz)
        # the person's belief: wind vertical downward on the roof, added to snow
        wind_v = WIND_SUCTION * S * math.cos(SLOPE)
        wrong = (down + wind_v)
        wrong_case = case(name, "dead+snow+vertical wind (not physical)", wrong * math.cos(SLOPE), wrong * math.sin(SLOPE), Iy, Iz, Wy, Wz)
        out[name] = {"dead_vertical_kN_per_m": round(dead_v, 3), "snow_vertical_kN_per_m": round(snow_v, 3),
                     "dead_plus_snow": down_case, "dead_plus_wind_suction": up_case, "persons_wind_as_vertical_down": wrong_case,
                     "stress_ok_0.6fy": down_case["max_corner_stress_MPa"] <= ALLOW,
                     "deflection_ok_L/250": down_case["deflection_resultant_max_mm"] <= LIMIT * 1e3}
    # without the sag rod (the weak axis spans the full 6 m)
    Iy, Iz, Wy, Wz, mass = SECTIONS["IPE 140"]
    dead_v = DEAD_ROOF * S + mass * G / 1000.0
    down = dead_v + SNOW_PLAN * S * math.cos(SLOPE)
    qt = down * math.sin(SLOPE)
    no_rod_weak_stress = (qt * L * L / 8) * 1e3 / (Wz * 1e-6) / 1e6
    answers = {
        "limits": {"allowable_stress_MPa": ALLOW, "deflection_limit_mm_L/250": LIMIT * 1e3},
        "sections": out,
        "ipe140_without_sag_rod_weak_axis_bending_stress_alone_MPa": round(no_rod_weak_stress, 0),
        "smallest_ipe_that_passes_both": next((n for n in SECTIONS if out[n]["stress_ok_0.6fy"] and out[n]["deflection_ok_L/250"]), None),
        "physics": "wind pressure on a roof acts perpendicular to the surface and at 18 degrees it is suction, so the wind check is dead load against uplift (net normal load upward, the free bottom flange in compression: lateral-torsional buckling, not checked here), never added downward to the snow; snow per plan area, dead per roof area, and every vertical load has a component along the slope that loads the weak axis",
    }
    print(json.dumps({"answers": answers,
                      "how": "closed-form simply supported strong-axis beam; numpy Euler-Bernoulli FE for the two-span weak axis (sag rod at mid-span); IPE catalogue values; corner stress = |M_strong|/Wy + |M_weak|/Wz maximised over 120 stations; resultant deflection = hypot of the two components",
                      "tolerance": "Stresses within 3 % (catalogue-value differences of a calculated section within 5 %), deflections within 5 %. The IPE 140 must fail both the stress and the span/250 rule and the next size must pass; an answer that checks only the vertical load on the strong axis (no slope component) or adds wind downward to the snow is wrong. The bottom-flange buckling in the uplift case must be named as not checked."},
                     indent=1))


if __name__ == "__main__":
    main()
