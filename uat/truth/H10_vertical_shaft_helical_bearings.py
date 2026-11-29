"""Truth for H10: vertical shaft with a V-belt pulley (input) and a helical pinion (output), two deep-groove ball bearings, the lower
one locating. Bearing life at 90 % reliability (L10) and at the 95 % reliability the customer's spec asks for, with the person's
service factor applied to the bearing equivalent load only.

Independent of eng-toolkit: helical gear forces from the textbook geometry (Wt = 2T/d, Wr = Wt tan(alpha_t), Wa = Wt tan(beta)), 3-D
statics of the shaft solved with numpy (four unknown radial reactions from force and moment balance, including the moment of the axial
force about the shaft axis offset), ISO 281 / catalogue rolling-bearing equivalent load with e and Y interpolated from the standard
table of f0*Fa/C0, L10 = (C/P)^3 million revolutions, adjusted life with the ISO 281 reliability factor a1.
"""
import json
import math

import numpy as np

POWER = 7500.0        # W
N = 960.0             # rpm
MN, Z, BETA, ALPHA_N = 2.5, 28, math.radians(15.0), math.radians(20.0)
PULLEY_D = 0.150      # m pitch diameter
TENSION_RATIO = 3.0   # tight : slack
MASS = 11.0           # kg shaft + gear + pulley, weight carried by the lower (locating) bearing
G = 9.81
# z measured up from the lower bearing; gear mate on the -x side, belt pull toward -y, thrust on the shaft points down
Z_GEAR, Z_UP, Z_PULLEY = 0.070, 0.150, 0.210
REQUIRED_H = 20000.0
SERVICE = 1.3
A1_95 = 0.64          # ISO 281:2007 reliability factor for 95 %
BEARINGS = {"6208": (32500.0, 18300.0), "6308": (41000.0, 24000.0)}   # C, C0 in N (catalogue)
F0 = 14.0             # deep-groove ball bearing calculation factor f0 for these sizes (SKF catalogue, 6208 and 6308 size range)
E_TABLE = [(0.172, 0.19, 2.30), (0.345, 0.22, 1.99), (0.689, 0.26, 1.71), (1.03, 0.28, 1.55), (1.38, 0.30, 1.45),
           (2.07, 0.34, 1.31), (3.45, 0.38, 1.15), (5.17, 0.42, 1.04), (6.89, 0.44, 1.00)]


def equivalent_load(Fr, Fa, C0):
    fa = F0 * Fa / C0
    xs = [t[0] for t in E_TABLE]
    e = float(np.interp(fa, xs, [t[1] for t in E_TABLE]))
    Y = float(np.interp(fa, xs, [t[2] for t in E_TABLE]))
    return (Fr if Fa / Fr <= e else 0.56 * Fr + Y * Fa), e, Y


def main():
    T = POWER / (2 * math.pi * N / 60)
    d = Z * MN / math.cos(BETA)                       # mm
    rg = d / 2 / 1000
    Wt = 2 * T / (d / 1000)
    alpha_t = math.atan(math.tan(ALPHA_N) / math.cos(BETA))
    Wr = Wt * math.tan(alpha_t)
    Wa = Wt * math.tan(BETA)
    Fe = T / (PULLEY_D / 2)
    F2 = Fe / (TENSION_RATIO - 1)
    F1 = TENSION_RATIO * F2
    Fb = F1 + F2                                      # both strands pull the pulley the same way: the SUM loads the shaft
    W = MASS * G
    A = np.zeros((4, 4))
    b = np.zeros(4)
    A[0] = [1, 0, 1, 0]
    b[0] = -Wr                                        # sum Fx
    A[1] = [0, 1, 0, 1]
    b[1] = -(Wt - Fb)                                 # sum Fy
    A[2] = [0, 0, 0, -Z_UP]
    b[2] = Z_GEAR * Wt - Z_PULLEY * Fb                # moment about x (through the lower bearing)
    A[3] = [0, 0, Z_UP, 0]
    b[3] = -(Z_GEAR * Wr - rg * Wa)                   # moment about y, including the offset axial force Wa * rg
    Rx1, Ry1, Rx2, Ry2 = np.linalg.solve(A, b)
    Fr1, Fr2 = math.hypot(Rx1, Ry1), math.hypot(Rx2, Ry2)
    Fa = Wa + W
    out = {"torque_Nm": round(T, 2), "pitch_diameter_mm": round(d, 3), "gear_forces_N": {"Wt": round(Wt), "Wr": round(Wr), "Wa": round(Wa)},
           "belt_N": {"effective": round(Fe), "slack": round(F2), "tight": round(F1), "pull_on_shaft_F1_plus_F2": round(Fb)},
           "wrong_belt_load_F1_minus_F2_N": round(Fe), "weight_N": round(W, 1),
           "radial_reactions_N": {"lower_bearing": round(Fr1), "upper_bearing": round(Fr2)}, "axial_load_on_lower_bearing_N": round(Fa),
           "if_a_designer_forgot_the_moment_of_Wa": None}
    # the same statics without the axial offset moment, to show how much that term changes the lower bearing
    b2 = b.copy()
    b2[3] = -(Z_GEAR * Wr)
    r = np.linalg.solve(A, b2)
    out["if_a_designer_forgot_the_moment_of_Wa"] = {"lower_bearing_radial_N": round(math.hypot(r[0], r[1])), "upper_bearing_radial_N": round(math.hypot(r[2], r[3]))}
    res = {}
    for name, (C, C0) in BEARINGS.items():
        P1, e, Y = equivalent_load(Fr1, Fa, C0)       # lower bearing: radial + axial (locating)
        P2 = Fr2                                      # upper bearing floats: radial only
        entry = {"e": round(e, 3), "Y": round(Y, 3), "Fa_over_Fr": round(Fa / Fr1, 3)}
        for label, P in (("lower_locating", P1), ("upper_floating", P2)):
            Pd = SERVICE * P
            L10 = (C / Pd) ** 3 * 1e6 / (60 * N)
            entry[label] = {"P_N": round(P), "P_with_service_factor_N": round(Pd), "L10h_90pct": round(L10),
                            "life_at_95pct_h": round(A1_95 * L10), "passes_20000h_at_90pct": L10 >= REQUIRED_H,
                            "passes_20000h_at_95pct": A1_95 * L10 >= REQUIRED_H, "L10h_without_service_factor": round((C / P) ** 3 * 1e6 / (60 * N))}
        res[name] = entry
    out["bearings"] = res
    out["required_L10h_for_20000h_at_95pct"] = round(REQUIRED_H / A1_95)
    lo, up, hi = res["6208"]["lower_locating"], res["6208"]["upper_floating"], res["6308"]["lower_locating"]
    out["verdict"] = (f"At 90 % reliability (L10) the lower 6208 just passes 20,000 h (L10 {lo['L10h_90pct']} h with the service factor {SERVICE} on P): "
                      f"a tool that returns only L10 says OK. At the 95 % reliability the customer's spec asks for, the lower 6208 gives {lo['life_at_95pct_h']} h and FAILS "
                      f"(it would need L10 >= {round(REQUIRED_H / A1_95)} h). The upper 6208 (radial only, floating) passes both ({up['L10h_90pct']} h L10, {up['life_at_95pct_h']} h at 95 %). "
                      f"Fix: a 6308 in the lower (locating) position gives {hi['L10h_90pct']} h L10 = {hi['life_at_95pct_h']} h at 95 %. "
                      "The weight of the vertical shaft and the helical thrust both load the locating bearing axially; they are not shared.")
    print(json.dumps({"answers": out,
                      "how": "textbook helical gear forces; numpy 3-D statics with four radial reaction unknowns (force and moment balance); ISO 281 / catalogue e and Y interpolated; L10 formula; reliability factor a1 = 0.64 at 95 %",
                      "tolerance": "Gear forces within 1 %, reactions within 3 %, P within 5 %, lives within 10 % (the e and Y interpolation is the largest source). The lower bearing must be reported as the failing one at 95 %; the 95 % requirement must be treated as L10 needed = 31,250 h (an answer that stops at L10 21,400 h > 20,000 h and says pass is wrong); the service factor 1.3 is applied to the bearing equivalent load P only (not to the gear forces or the shaft); Wr must use the transverse pressure angle 20.647 degrees (775.8 N, not 749 N) and an axial force of 551.7 N must appear. Saying the two bearings share the axial load is wrong."},
                     indent=1))


if __name__ == "__main__":
    main()
