"""Truth for H11: a 100 W LED driver losing 10 W inside a sealed, wall-mounted plastic box whose outside is coated with conductive
nickel paint (emissivity 0.25). Limits: driver case 85 degC, box inside air 65 degC, ambient 40 degC.

Independent of eng-toolkit: a small standalone program. Outside surface: natural convection from the exposed faces (front and two
sides vertical plates with the Churchill-Chu correlation, top face hot-side-up and bottom face hot-side-down with the McAdams
horizontal-plate correlations, back face against the wall adiabatic) plus grey-body radiation to the room, solved by bisection on the
surface temperature. Air properties from ideal-gas density, Sutherland viscosity and a conductivity fit. Inside, the person's
measured resistances are used (air to outer surface 0.9 K/W including the wall; driver case to air 2.0 K/W).
"""
import json
import math

SIGMA = 5.670374419e-8
Q = 10.0
T_AMB = 40.0 + 273.15
EPS_PAINT, EPS_PLAIN = 0.25, 0.90
R_AIR_TO_SURFACE = 0.9      # K/W measured by the person (inside air to outside surface, includes the wall)
R_CASE_TO_AIR = 2.0         # K/W driver case to inside air
R_CASE_TO_AIR_INTERNAL_SINK = 1.0
CASE_LIMIT, AIR_LIMIT = 85.0, 65.0
# faces of the 200 x 120 x 75 mm box mounted on a wall (back face against the wall): (name, area m2, kind, characteristic length m)
FACES = [("front", 0.200 * 0.120, "vertical", 0.120), ("side_left", 0.120 * 0.075, "vertical", 0.120), ("side_right", 0.120 * 0.075, "vertical", 0.120),
         ("top", 0.200 * 0.075, "top", 0.200 * 0.075 / (2 * (0.200 + 0.075))), ("bottom", 0.200 * 0.075, "bottom", 0.200 * 0.075 / (2 * (0.200 + 0.075)))]
SINK_R_CASE_TO_SINK = 0.4   # K/W driver base to the outside heatsink through the lid insert
SINK_R_SINK_TO_AMBIENT = 3.2  # K/W datasheet figure of the outside heatsink for natural convection at about 50 K rise


def air(Tf):
    mu = 1.716e-5 * (Tf / 273.15) ** 1.5 * (273.15 + 110.4) / (Tf + 110.4)
    k = 0.0241 * (Tf / 273.15) ** 0.85
    rho = 101325.0 / (287.05 * Tf)
    return k, mu, rho, 1007.0, 1.0 / Tf


def h_conv(kind, L, Ts):
    Tf = 0.5 * (Ts + T_AMB)
    k, mu, rho, cp, beta = air(Tf)
    nu, alpha = mu / rho, k / (rho * cp)
    Pr = nu / alpha
    Ra = 9.81 * beta * abs(Ts - T_AMB) * L ** 3 / (nu * alpha)
    if kind == "vertical":
        Nu = (0.825 + 0.387 * Ra ** (1 / 6) / (1 + (0.492 / Pr) ** (9 / 16)) ** (8 / 27)) ** 2
    elif kind == "top":        # hot face up
        Nu = 0.54 * Ra ** 0.25 if Ra < 1e7 else 0.15 * Ra ** (1 / 3)
    else:                      # hot face down
        Nu = 0.27 * Ra ** 0.25
    return Nu * k / L


def surface_resistance(eps, Ts):
    """Outside resistance K/W at surface temperature Ts (K): all five exposed faces in parallel (conduction in the thin wall is in the 0.9 K/W)."""
    g = 0.0
    for _, A, kind, L in FACES:
        hc = h_conv(kind, L, Ts)
        hr = eps * SIGMA * (Ts ** 4 - T_AMB ** 4) / (Ts - T_AMB)
        g += A * (hc + hr)
    return 1.0 / g


def solve_surface(q, eps):
    lo, hi = T_AMB + 0.01, T_AMB + 120.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if (mid - T_AMB) / surface_resistance(eps, mid) < q:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def box_case(eps, r_case_air, q=Q):
    Ts = solve_surface(q, eps)
    Tair = Ts + q * R_AIR_TO_SURFACE
    Tcase = Tair + q * r_case_air
    return {"surface_C": round(Ts - 273.15, 1), "inside_air_C": round(Tair - 273.15, 1), "driver_case_C": round(Tcase - 273.15, 1),
            "h_outside_total_W_m2K": round(q / (Ts - T_AMB) / sum(A for _, A, _, _ in FACES), 2),
            "air_ok": Tair - 273.15 <= AIR_LIMIT, "case_ok": Tcase - 273.15 <= CASE_LIMIT}


def outside_heatsink(eps):
    """Driver base on an aluminium insert in the lid with a heatsink outside: two parallel paths from the case node (heatsink; air and box).
    Solved for the case temperature by bisection on the heat split."""
    def split(Tcase):
        q_sink = (Tcase - T_AMB) / (SINK_R_CASE_TO_SINK + SINK_R_SINK_TO_AMBIENT)
        q_box = Q - q_sink
        if q_box < 0:
            return None
        Ts = solve_surface(max(q_box, 1e-6), eps)
        Tair = Ts + q_box * R_AIR_TO_SURFACE
        return q_sink, q_box, Ts, Tair
    lo, hi = T_AMB, T_AMB + 100.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        s = split(mid)
        if s is None:
            hi = mid
            continue
        q_sink, q_box, Ts, Tair = s
        # the case must also equal Tair + q_box * R_case_to_air
        if Tair + q_box * R_CASE_TO_AIR > mid:
            lo = mid
        else:
            hi = mid
    Tcase = 0.5 * (lo + hi)
    q_sink, q_box, Ts, Tair = split(Tcase)
    return {"driver_case_C": round(Tcase - 273.15, 1), "inside_air_C": round(Tair - 273.15, 1), "heat_through_heatsink_W": round(q_sink, 2),
            "heat_through_box_W": round(q_box, 2), "air_ok": Tair - 273.15 <= AIR_LIMIT, "case_ok": Tcase - 273.15 <= CASE_LIMIT}


def main():
    answers = {
        "limits": {"driver_case_C": CASE_LIMIT, "inside_air_C": AIR_LIMIT, "ambient_C": 40.0, "loss_W": Q},
        "as_built_eps_0.25_nickel_paint": box_case(EPS_PAINT, R_CASE_TO_AIR),
        "as_built_if_eps_0.9_assumed": box_case(EPS_PLAIN, R_CASE_TO_AIR),
        "fixed_h_10_rule_of_thumb_surface_C": round(40 + Q / (10 * sum(A for _, A, _, _ in FACES)), 1),
        "heatsink_inside_box_eps_0.25": box_case(EPS_PAINT, R_CASE_TO_AIR_INTERNAL_SINK),
        "heatsink_outside_through_lid_eps_0.25": outside_heatsink(EPS_PAINT),
        "box_outside_area_m2": round(sum(A for _, A, _, _ in FACES), 4),
        "verdict": "With the emissivity of the nickel paint (0.25) the as-built box fails both limits (inside air above 65 degC and driver case above 85 degC); with the "
                   "default 0.9 of ordinary plastic it would pass: the surface finish decides. A heatsink INSIDE the sealed box lowers only the driver case temperature "
                   "(the inside air stays the same because all heat still leaves through the box surface). A heatsink OUTSIDE (through the lid) takes most of the heat past the box and fixes both. "
                   "A cheaper fix of the same kind: remove the nickel paint on the outside or use a paint with emissivity about 0.9.",
    }
    print(json.dumps({"answers": answers,
                      "how": "standalone program: Churchill-Chu vertical-plate and McAdams horizontal-plate natural convection with Sutherland air properties, grey-body radiation, bisection on the outside surface temperature; the person's measured inside resistances; outside heatsink as a parallel path solved by bisection",
                      "tolerance": "Temperatures within 4 K (convection correlations differ by 10 to 20 %). The verdicts must agree: as built with eps 0.25 fails on both limits; eps 0.9 passes; a heatsink inside the box does not lower the inside air temperature; the finish must have been asked about before the answer, and the person's fixed h = 10 W/m2K shortcut is not valid because radiation is not a fixed fraction (it depends on emissivity)."},
                     indent=1))


if __name__ == "__main__":
    main()
