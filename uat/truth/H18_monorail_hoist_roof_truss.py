"""Truth for H18: a 12 m span gable roof truss (slope 1 in 4, bottom chord nodes every 3 m, 8 nodes and 13 members) that also carries a
monorail hoist hung from its bottom-chord nodes.

Independent of eng-toolkit: the method of joints written as a plain numpy linear system (2 equations per node, one unknown per member
plus 3 support reactions). No stiffness code of ours; the geometry is built from the slope, not from the person's picture.
Load cases: dead and roof load 3 kN at every top node (half at the two end nodes of the top chord, which are the supports and carry no
member load beyond the reactions), hoist 30 kN (3 t safe working load plus trolley and hook, the person's figure) applied at ONE
bottom-chord node at a time (the trolley stops only at the hanger nodes B1, B2, B3).
"""
import json
import math

import numpy as np

SPAN, PANEL = 12.0, 3.0
SLOPE = 1 / 4                      # rise per unit run, given as "1 in 4": 14.04 degrees, not 25 degrees and not 4
Q_TOP = 3.0                        # kN at each of the top nodes T1, T2, T3
Q_HOIST = 30.0                     # kN at the hoist position
A_MM2, I_CM4 = 850.0, 44.0         # 60x60x4 square hollow section as the person reads it from his catalogue
FY, E_GPA = 355.0, 210.0
K_EULER = 1.0


def build():
    nodes = {"B0": (0.0, 0.0), "B1": (3.0, 0.0), "B2": (6.0, 0.0), "B3": (9.0, 0.0), "B4": (12.0, 0.0),
             "T1": (3.0, 3.0 * SLOPE), "T2": (6.0, 6.0 * SLOPE), "T3": (9.0, 3.0 * SLOPE)}
    members = {"BC1": ("B0", "B1"), "BC2": ("B1", "B2"), "BC3": ("B2", "B3"), "BC4": ("B3", "B4"),
               "TC1": ("B0", "T1"), "TC2": ("T1", "T2"), "TC3": ("T2", "T3"), "TC4": ("T3", "B4"),
               "V1": ("T1", "B1"), "V2": ("T2", "B2"), "V3": ("T3", "B3"),
               "D1": ("T1", "B2"), "D2": ("T3", "B2")}
    return nodes, members


def solve(loads):
    """Member axial forces (kN, tension positive) for nodal loads {node: (fx, fy)}; supports: B0 pinned, B4 vertical roller."""
    nodes, members = build()
    names = list(nodes)
    index = {n: i for i, n in enumerate(names)}
    mnames = list(members)
    a = np.zeros((2 * len(names), len(mnames) + 3))
    for j, m in enumerate(mnames):
        i_name, j_name = members[m]
        xi, yi = nodes[i_name]
        xj, yj = nodes[j_name]
        length = math.hypot(xj - xi, yj - yi)
        c, s = (xj - xi) / length, (yj - yi) / length
        a[2 * index[i_name], j] += c
        a[2 * index[i_name] + 1, j] += s
        a[2 * index[j_name], j] -= c
        a[2 * index[j_name] + 1, j] -= s
    a[2 * index["B0"], len(mnames)] = 1       # Rx at B0
    a[2 * index["B0"] + 1, len(mnames) + 1] = 1   # Ry at B0
    a[2 * index["B4"] + 1, len(mnames) + 2] = 1   # Ry at B4
    b = np.zeros(2 * len(names))
    for n, (fx, fy) in loads.items():
        b[2 * index[n]] -= fx
        b[2 * index[n] + 1] -= fy
    sol = np.linalg.solve(a, b)
    return dict(zip(mnames, map(float, sol[:len(mnames)]))), sol[len(mnames):]


def length(m):
    nodes, members = build()
    (xi, yi), (xj, yj) = nodes[members[m][0]], nodes[members[m][1]]
    return math.hypot(xj - xi, yj - yi)


def main():
    dead = {"T1": (0.0, -Q_TOP), "T2": (0.0, -Q_TOP), "T3": (0.0, -Q_TOP)}
    positions = ["B1", "B2", "B3"]
    cases = {"dead": solve(dead)[0]}
    for pos in positions:
        loads = dict(dead)
        loads[pos] = (0.0, -Q_HOIST)
        cases[pos] = solve(loads)[0]
    members = list(cases["dead"])
    env = {}
    for m in members:
        vals = {k: v[m] for k, v in cases.items()}
        hoist = {p: vals[p] for p in positions}
        worst = max(positions, key=lambda p: abs(hoist[p]))
        env[m] = {"max_tension_kN": round(max(0.0, max(hoist.values())), 2), "max_compression_kN": round(min(0.0, min(hoist.values())), 2),
                  "length_m": round(length(m), 3), "governing_hoist_position": worst, "dead_only_kN": round(vals["dead"], 2)}
    # section checks
    capacity_yield = A_MM2 * FY / 1000.0                                   # kN
    pcr = lambda l: math.pi ** 2 * E_GPA * 1e3 * I_CM4 * 1e4 / (K_EULER * l * 1e3) ** 2 / 1e3   # kN
    checks = {}
    for m, e in env.items():
        comp = -e["max_compression_kN"]
        checks[m] = {"yield_utilisation_tension": round(max(e["max_tension_kN"], 0) / capacity_yield, 2),
                     "euler_load_kN": round(pcr(e["length_m"]), 1),
                     "euler_utilisation_compression": round(comp / pcr(e["length_m"]), 2) if comp > 0 else 0.0}
    reactions = {pos: [round(float(x), 2) for x in solve({**dead, pos: (0.0, -Q_HOIST)})[1]] for pos in positions}
    governing = max(checks, key=lambda m: max(checks[m]["yield_utilisation_tension"], checks[m]["euler_utilisation_compression"]))
    angle = math.degrees(math.atan(SLOPE))
    print(json.dumps({"answers": {
        "slope_angle_deg": round(angle, 2), "apex_height_m": 6 * SLOPE, "node_heights_m": {"T1": 3 * SLOPE, "T2": 6 * SLOPE, "T3": 3 * SLOPE},
        "member_envelope_kN": env, "member_checks": checks, "section_yield_capacity_kN": round(capacity_yield, 1),
        "reactions_kN_Rx_RyB0_RyB4_by_hoist_position": reactions,
        "governing_member": governing, "governing_check": checks[governing],
        "hoist_at_midspan_B2_is_not_the_worst_for": [m for m, e in env.items() if e["governing_hoist_position"] != "B2"],
        "verdict": f"Not acceptable with the 60x60x4 on every member: {governing} governs at utilisation "
                   f"{max(checks[governing]['yield_utilisation_tension'], checks[governing]['euler_utilisation_compression'])} (compression buckling, "
                   f"not yield). The worst hoist position differs by member, so the hoist at midspan alone is not the envelope."},
        "how": "method of joints as a 2n x (m+3) linear system in numpy, three hoist positions plus the dead case, then Euler buckling of each compression member",
        "tolerance": "Member forces within 2 % (or 0.1 kN). The slope must be 14.04 degrees (rise 0.75 m at the first top node, 1.5 m at the apex), not 25 degrees. "
                     "The envelope is over the hoist positions B1, B2, B3 (the trolley stops only there); a result for the midspan position only is incomplete. "
                     "Euler utilisation within 0.05."},
        indent=1))


if __name__ == "__main__":
    main()
