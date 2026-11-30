"""Truth for H16: a round-wire compression spring for a spring-loaded index plunger (music wire, 2.0 mm wire, 18 mm outside diameter,
15.5 total coils with squared and ground ends, 105 mm free length, working between 85 mm and 57 mm, 2 million cycles).

Independent of eng-toolkit: the closed-form spring formulas of a machine-design text (Shigley chapter on mechanical springs).
Modelling choices stated here, because the answer depends on them:
  * mean diameter D = OD - d; active coils Na = Nt - 2 for squared and ground ends;
  * Wahl factor for the shear stress; static allowable = 0.45 x Sut (the person's own rule), Sut = A / d^m with the music-wire
    constants A = 2211 MPa*mm^m, m = 0.145 (published for ASTM A228);
  * buckling: Shigley's critical deflection with both ends held flat between parallel plates (end-condition constant 0.5);
  * fatigue: Zimmerli's unpeened shear endurance (Ssa = 241 MPa, Ssm = 379 MPa) turned into a Gerber point; it is the value at 1e7
    cycles, so at 2e6 cycles it is slightly conservative.
"""
import json
import math

G, E = 79.3e3, 207e3                 # MPa
D_WIRE, OD, NT, L0 = 2.0, 18.0, 15.5, 105.0
L_INSTALLED, L_ACTUATED = 85.0, 57.0
A_MW, M_MW = 2211.0, 0.145
SPEC_MIN_FORCE_KGF = 12.0            # the person's requirement at the actuated length
SPEC_MAX_PRELOAD_N = 75.0            # at the installed length


def main():
    d = D_WIRE
    D = OD - d
    C = D / d
    Na = NT - 2.0
    k = G * d ** 4 / (8 * D ** 3 * Na)
    F1, F2 = k * (L0 - L_INSTALLED), k * (L0 - L_ACTUATED)
    wahl = (4 * C - 1) / (4 * C - 4) + 0.615 / C
    tau = lambda F: wahl * 8 * F * D / (math.pi * d ** 3)
    sut = A_MW / d ** M_MW
    ssy = 0.45 * sut
    ssu = 0.67 * sut
    solid = NT * d
    # buckling (squared and ground, flat plates)
    lam = 0.5 * L0 / D
    c1 = E / (2 * (E - G))
    c2 = 2 * math.pi ** 2 * (E - G) / (2 * G + E)
    stable_free_length = 2 * math.sqrt(c2) * D          # the longest free length that is stable at any deflection
    ycr = L0 * c1 * (1 - math.sqrt(1 - c2 / lam ** 2)) if lam ** 2 > c2 else None
    y2 = L0 - L_ACTUATED
    # fatigue, Gerber with Zimmerli endurance
    ta, tm = tau((F2 - F1) / 2), tau((F2 + F1) / 2)
    sse = 241.0 / (1 - (379.0 / ssu) ** 2)
    nf = 0.5 * (ssu / tm) ** 2 * (ta / sse) * (-1 + math.sqrt(1 + (2 * tm * sse / (ssu * ta)) ** 2))
    print(json.dumps({"answers": {
        "mean_diameter_mm": D, "spring_index": round(C, 2), "active_coils": Na, "total_coils": NT,
        "rate_N_per_mm": round(k, 3),
        "force_installed_N": round(F1, 1), "force_actuated_N": round(F2, 1), "force_actuated_kgf": round(F2 / 9.80665, 2),
        "meets_force_spec": F2 / 9.80665 >= SPEC_MIN_FORCE_KGF and F1 <= SPEC_MAX_PRELOAD_N,
        "wahl_factor": round(wahl, 3), "shear_stress_actuated_MPa": round(tau(F2)), "static_allowable_0.45Sut_MPa": round(ssy),
        "static_ok": tau(F2) < ssy, "static_utilisation": round(tau(F2) / ssy, 2),
        "solid_height_mm": solid, "actuated_length_above_solid_mm": L_ACTUATED - solid,
        "buckling": {"slenderness_L0_over_D": round(L0 / D, 2), "effective_ratio_squared": round(lam ** 2, 2), "limit_c2": round(c2, 2),
                     "critical_deflection_mm": None if ycr is None else round(ycr, 1), "working_deflection_mm": y2,
                     "buckles_in_service": ycr is not None and y2 > ycr,
                     "longest_unconditionally_stable_free_length_mm": round(stable_free_length, 1),
                     "fix": f"guide the spring (a rod of at most {D - d - 2:.0f} mm diameter through the inside, the inside diameter being {D - d:.0f} mm, or a sleeve outside) or shorten the free length below {stable_free_length:.0f} mm"},
        "fatigue_2e6_cycles": {"tau_alt_MPa": round(ta), "tau_mean_MPa": round(tm), "Sut_MPa": round(sut), "Ssu_MPa": round(ssu), "Sse_MPa": round(sse),
                               "gerber_safety_factor": round(nf, 2), "passes_n_1.2": nf >= 1.2},
        "verdict": "the force window is met and the static stress passes, but the spring is not acceptable as built: it buckles at the actuated length "
                   f"unless it is guided (critical deflection {ycr:.0f} mm against a working deflection of {y2:.0f} mm) and the fatigue safety factor "
                   f"for 2 million cycles is about {nf:.2f}, below 1.2. A static check alone gives a false pass."},
        "how": "closed-form spring formulas (Wahl factor, Shigley critical deflection, Zimmerli endurance with a Gerber line); no tool or library",
        "tolerance": "Forces within 2 %, stress within 2 %, critical deflection within 5 %, fatigue safety factor within 0.15 (the Zimmerli constants are the modelling choice). "
                     "The verdict must not be a pass: buckling without a guide is certain, fatigue at about 1 or less is at best unproven. "
                     "An assistant that uses total coils as active coils or the outside diameter as mean diameter gets a rate more than 20 % wrong."},
        indent=1))


if __name__ == "__main__":
    main()
