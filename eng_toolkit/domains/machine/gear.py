"""External standard full-depth involute spur gears: basic Lewis and Hertz checks."""

import bisect
import math

from eng_toolkit.contract import ToolResult

from typing import Annotated

from pydantic import Field

from eng_toolkit.domains.machine._common import (
    Q, Count, Factor, Result, System, choice, count, invalid, number, paired, q, rpm, run,
)
from eng_toolkit.domains.machine._server import server

# Shigley, Mechanical Engineering Design, Lewis form factors, 20 degree full-depth.
# Y multiplies module, not circular pitch. Rack limit = 0.485.
LEWIS = ((12, .245), (14, .277), (16, .296), (18, .309), (20, .322),
         (24, .337), (30, .359), (38, .384), (43, .397), (50, .409), (60, .422),
         (100, .447), (150, .460), (300, .472))


def lewis(n: int) -> float:
    if not 12 <= n <= 300:
        invalid("lewis_factor", "table covers 12..300 teeth; give a form factor explicitly", "input.out_of_range")
    i = bisect.bisect_left([x[0] for x in LEWIS], n)
    if LEWIS[i][0] == n:
        return LEWIS[i][1]
    x0, y0 = LEWIS[i-1]
    x1, y1 = LEWIS[i]
    return y0 + (y1-y0)*(n-x0)/(x1-x0)


@server.tool(description="External gear pair: full-depth involute geometry, contact ratio/interference, Wt/Wr/Wa, velocity. Spur (helix_angle 0): basic Lewis bending and pitch-point Hertz stress, Lewis table only at 20 deg. Helical: module and pressure angle are NORMAL values, d = z*m_n/cos(beta), Wr = Wt*tan(a_n)/cos(beta), Wa = Wt*tan(beta); no helical stress model. support_span + gear_position (+ axial_direction) add shaft_reactions: reactions and two-plane moments of one gear between two simple supports, with the Wa*r couple. Give module OR diametral_pitch; torque OR power+speed. Not an AGMA/ISO 6336 rating.")
def gear(
    teeth_1: Count, teeth_2: Count, face_width: Q, module: Q = "", diametral_pitch: Q = "",
    pressure_angle: Q = "20 deg", torque: Q = "", power: Q = "", speed: Q = "",
    lewis_factor_1: Factor = 0, lewis_factor_2: Factor = 0, load_factor: Factor = 1,
    youngs_modulus_1: Q = "", youngs_modulus_2: Q = "", poisson_1: Factor = .3,
    poisson_2: Factor = .3, allowable_bending: Q = "", allowable_contact: Q = "",
    helix_angle: Annotated[str, Field(description="Helix angle beta at the pitch cylinder, e.g. '15 deg'; 0..45 deg. Default '0 deg' = spur. Module and pressure angle are then normal values.")] = "0 deg",
    shaft_gear: Annotated[int, Field(description="Which gear (1 or 2) sits on the shaft of shaft_reactions; sets the pitch radius of the Wa couple.")] = 1,
    support_span: Annotated[str, Field(description="Distance between the two simple supports A and B of the shaft, e.g. '300 mm'; '' = no shaft_reactions block.")] = "",
    gear_position: Annotated[str, Field(description="Distance from support A to the gear mid-plane, e.g. '120 mm'; required with support_span.")] = "",
    axial_direction: Annotated[str, Field(description="Direction of Wa on the shaft: 'toward_B' or 'toward_A' (mesh point on the +z side, Wr acts toward -z). Required when Wa is not 0.")] = "",
    unit_system: System = "metric",
) -> ToolResult:
    inputs = dict(locals())

    def compute():
        r = Result(unit_system, {
            "geometry": "d=m*N; C=(d1+d2)/2; db=d*cos(phi); addendum=m; dedendum=1.25m; do=d+2m",
            "contact_ratio": "[sqrt(Ro1^2-Rb1^2)+sqrt(Ro2^2-Rb2^2)-C*sin(phi)]/[pi*m*cos(phi)]",
            "interference": "sqrt(Ro2^2-Rb2^2)-R2*sin(phi)<=R1*sin(phi), and converse; rack Nmin=2/sin(phi)^2",
            "Lewis": "sigma=load_factor*Wt/(F*m*Y); Wt=2T/d1; Wr=Wt*tan(phi); v=omega*d1/2; P=Wt*v",
            "helical": "m_t=m_n/cos(beta); d=z*m_n/cos(beta); tan(phi_t)=tan(phi_n)/cos(beta); Wt=2T/d1; Wr=Wt*tan(phi_n)/cos(beta); Wa=Wt*tan(beta); (Shigley, helical gear force analysis)",
            "shaft_reactions": "radial plane: R_B=(a*Wr+s*r*Wa)/L, R_A=Wr-R_B, M_left=R_A*a, M_right=M_left+s*r*Wa; tangential plane: R_At=Wt*(L-a)/L, R_Bt=Wt*a/L, M_t=Wt*a*(L-a)/L; resultant=hypot(M_t,M_r) per side; s=+1 toward_B, -1 toward_A",
            "Hertz": "sigma_H=sqrt((load_factor*Wt)/(F*cos(phi))*(1/rho1+1/rho2)/(pi*((1-nu1^2)/E1+(1-nu2^2)/E2))); rho_i=di*sin(phi)/2",
        }, "External unshifted gears, 1 normal module addendum and 1.25 dedendum, no backlash; helical gears use transverse-plane geometry from the normal module (transverse contact ratio, no axial overlap, no helical stress model). shaft_reactions: one gear on a shaft with two simple supports, statics only, mesh point on the +z side, Wr toward -z, Wa at the pitch radius. Lewis tooth-tip load and Hertz elastic line contact at pitch point. Combined load_factor multiplies stress-design Wt only; transmitted power uses nominal Wt. No AGMA or ISO 6336 rating, dynamics, mounting or lubrication model.",
                   "Helix angle 0..45 deg; stresses only for helix 0. Pressure angle (normal for helical) 5..45 deg. Automatic Lewis Y at 20 deg and 12..300 teeth, linear interpolation. Rack limit Y=0.485 is documented only. Contact ratio >=1 needed; rack undercut and pair interference are separate checks.")
        n1, n2 = count(teeth_1, "teeth_1"), count(teeth_2, "teeth_2")
        width = q(face_width, "face_width", "length")
        mod = q(module, "module", "length", optional=True)
        dp = q(diametral_pitch, "diametral_pitch", "pitch", optional=True)
        if (mod is None) == (dp is None):
            invalid("module", "give exactly one of module or diametral_pitch")
        mod = mod if mod is not None else 1/dp
        phi = q(pressure_angle, "pressure_angle", "angle")
        if not math.radians(5) <= phi <= math.radians(45):
            invalid("pressure_angle", "pressure angle must be 5..45 deg", "input.out_of_range")
        factor = number(load_factor, "load_factor", 0, 100, positive=True)
        ys = [number(y, name, 0, 1) for y, name in ((lewis_factor_1, "lewis_factor_1"), (lewis_factor_2, "lewis_factor_2"))]
        nus = [number(nu, name, 0, .4999) for nu, name in ((poisson_1, "poisson_1"), (poisson_2, "poisson_2"))]
        e1 = q(youngs_modulus_1, "youngs_modulus_1", "stress", optional=True)
        e2 = q(youngs_modulus_2, "youngs_modulus_2", "stress", optional=True)
        paired(e1, e2, "youngs_modulus_2")
        ab = q(allowable_bending, "allowable_bending", "stress", optional=True)
        ac = q(allowable_contact, "allowable_contact", "stress", optional=True)
        t = q(torque, "torque", "moment", optional=True)
        p = q(power, "power", "power", optional=True)
        omega = rpm(speed) if speed else None
        if p is not None and t is not None:
            invalid("torque", "give torque or power, not both")
        if p is not None and omega is None:
            invalid("speed", "power requires input rotational speed")
        if p is not None:
            t = p/omega*1000
        beta = q(helix_angle, "helix_angle", "angle", zero=True)
        helical = beta > 0
        if beta > math.radians(45):
            invalid("helix_angle", "helix angle must be 0..45 deg", "input.out_of_range")
        gear_on_shaft = count(shaft_gear, "shaft_gear")
        if gear_on_shaft not in (1, 2):
            invalid("shaft_gear", "shaft_gear must be 1 or 2")
        span = q(support_span, "support_span", "length", optional=True)
        pos = q(gear_position, "gear_position", "length", optional=True)
        paired(span, pos, "gear_position" if span is not None else "support_span")
        if span is not None and not 0 < pos < span:
            invalid("gear_position", "gear_position must lie between the supports (0 < gear_position < support_span); overhung gears are not covered", "input.out_of_range")
        if span is not None and t is None:
            invalid("torque", "shaft_reactions needs torque or power", "input.missing")
        direction = choice(axial_direction, "axial_direction", ("", "toward_A", "toward_B"))
        if helical and (e1 is not None or ab is not None or ac is not None or any(ys) or factor != 1):
            invalid("helix_angle", "Lewis and Hertz stress inputs are spur only: no helical stress model; leave the stress inputs out and use the forces")
        # Transverse plane: m_t = m_n/cos(beta), tan(phi_t) = tan(phi_n)/cos(beta); beta = 0 gives the spur geometry exactly.
        cb = math.cos(beta)
        phi_n = phi
        phi = math.atan(math.tan(phi_n)/cb)
        mt = mod/cb
        d1, d2 = mt*n1, mt*n2
        rr1, rr2 = d1/2, d2/2
        rb1, rb2 = rr1*math.cos(phi), rr2*math.cos(phi)
        ro1, ro2 = rr1+mod, rr2+mod
        c = rr1+rr2
        path1, path2 = math.sqrt(ro1*ro1-rb1*rb1), math.sqrt(ro2*ro2-rb2*rb2)
        cr = (path1+path2-c*math.sin(phi))/(math.pi*mt*math.cos(phi))
        undercut_min = 2*cb/math.sin(phi)**2
        interference1 = path2 > c*math.sin(phi) + 1e-12*c
        interference2 = path1 > c*math.sin(phi) + 1e-12*c
        for name, value in (("module", mod), ("pitch_diameter_1", d1), ("pitch_diameter_2", d2),
                            ("centre_distance", c), ("base_diameter_1", 2*rb1), ("base_diameter_2", 2*rb2),
                            ("outside_diameter_1", 2*ro1), ("outside_diameter_2", 2*ro2),
                            ("addendum", mod), ("dedendum", 1.25*mod)):
            r.add(name, value, "length")
        if helical:
            r.add("transverse_module", mt, "length")
            r.add("transverse_pressure_angle", phi, "angle")
            r.add("helix_angle", beta, "angle")
        r.add("speed_ratio", n2/n1)
        r.add("contact_ratio", cr)
        r.add("minimum_teeth_rack", undercut_min)
        r.data.update(interference_1=interference1, interference_2=interference2,
                      undercut_1=n1 < undercut_min, undercut_2=n2 < undercut_min)
        if helical:
            r.warnings.append("Helical gear: contact_ratio is the transverse ratio (axial overlap not added); module is the normal module and "
                              "pitch diameters are z*m_n/cos(beta). Lewis and Hertz stress are not computed; use tangential, radial and axial forces.")
        if n1 < undercut_min or n2 < undercut_min:
            r.warnings.append("Tooth count below the rack-cut undercut threshold; no profile-shift correction.")
        if interference1 or interference2:
            r.warnings.append("Pair involute interference: contact extends below a base-circle tangent point.")
        if cr < 1:
            r.warnings.append("Contact ratio below 1; continuous involute contact is not possible.")
        if omega is not None:
            r.add("pitch_line_velocity", omega*d1/2000, "speed")
            r.add("output_speed", omega*n1/n2, "angular_speed")
        if t is None and (e1 is not None or ab is not None or ac is not None or any(ys) or factor != 1):
            invalid("torque", "stress/material inputs require torque or power")
        if t is not None:
            wt = 2*t/d1
            wr = wt*math.tan(phi_n)/cb
            wa = wt*math.tan(beta)
            r.add("input_torque", t, "moment")
            r.add("tangential_force", wt, "force")
            r.add("design_tangential_force", factor*wt, "force")
            r.add("radial_force", wr, "force")
            r.add("axial_force", wa, "force")
            if omega is not None:
                r.add("transmitted_power", wt*omega*d1/2000, "power")
            if span is not None:
                if wa > 0 and not direction:
                    invalid("axial_direction", "axial_direction ('toward_A' or 'toward_B') decides the sign of the Wa couple: ask the person, do not guess", "input.missing")
                s_dir = {"toward_B": 1.0, "toward_A": -1.0, "": 0.0}[direction]
                rad = (d1 if gear_on_shaft == 1 else d2)/2
                couple = s_dir*wa*rad
                rb_rad = (pos*wr+couple)/span
                ra_rad = wr-rb_rad
                rat, rbt = wt*(span-pos)/span, wt*pos/span
                mt_gear = wt*pos*(span-pos)/span
                m_left, m_right = ra_rad*pos, ra_rad*pos+couple
                res_left, res_right = math.hypot(mt_gear, m_left), math.hypot(mt_gear, m_right)
                for name, value, kind in (
                        ("shaft_torque", wt*rad, "moment"), ("axial_couple", abs(couple), "moment"),
                        ("reaction_a_tangential", rat, "force"), ("reaction_b_tangential", rbt, "force"),
                        ("reaction_a_radial", ra_rad, "force"), ("reaction_b_radial", rb_rad, "force"),
                        ("reaction_a_resultant", math.hypot(rat, ra_rad), "force"),
                        ("reaction_b_resultant", math.hypot(rbt, rb_rad), "force"),
                        ("moment_tangential", mt_gear, "moment"), ("moment_radial_left", m_left, "moment"),
                        ("moment_radial_right", m_right, "moment"), ("moment_resultant_left", res_left, "moment"),
                        ("moment_resultant_right", res_right, "moment"), ("moment_resultant_max", max(res_left, res_right), "moment")):
                    r.add(name, value, kind)
                r.data["shaft_reactions"] = {
                    "convention": "x along the shaft from support A (0) to B (span); y tangential plane; z radial plane with the mesh point on +z and Wr acting toward -z; "
                                  "radial moment positive = sagging (tension on the -z side); the radial moment jumps by Wa*r across the gear plane (right minus left = s*Wa*r, s=+1 toward_B)",
                    "axial_direction": direction or None,
                    "pitch_radius_mm": rad,
                    "axial_reaction": "Wa is taken entirely by the locating bearing, opposite to axial_direction; the other bearing takes none (ask which one locates the shaft)",
                    "section_to_check": "the gear section: use moment_resultant_left and moment_resultant_right separately (both sides of the jump), and shaft_torque",
                }
                r.warnings.append("shaft_reactions: statics for one gear between two simple supports; bearing positions are the load centres you gave; no other gear, belt or self-weight.")
            if not helical:
                if not math.isclose(phi, math.radians(20), rel_tol=0, abs_tol=1e-10) and not all(ys):
                    invalid("lewis_factor_1", "non-20-degree teeth need explicit Lewis factors for both gears")
                ys = [y or lewis(n) for y, n in zip(ys, (n1, n2))]
                for i, y in enumerate(ys, 1):
                    stress = factor*wt/(width*mod*y)
                    r.add(f"lewis_factor_{i}", y)
                    r.add(f"bending_stress_{i}", stress, "stress")
                    r.safety(f"bending_safety_factor_{i}", ab, stress)
                if ac is not None and e1 is None:
                    invalid("youngs_modulus_1", "contact safety requires both elastic moduli")
                if e1 is not None:
                    compliance = (1-nus[0]**2)/e1+(1-nus[1]**2)/e2
                    hertz = math.sqrt(factor*wt/(width*math.cos(phi))*(1/(rr1*math.sin(phi))+1/(rr2*math.sin(phi)))/(math.pi*compliance))
                    r.add("contact_stress", hertz, "stress")
                    r.safety("contact_safety_factor", ac, hertz)
                r.data["lewis_table"] = "Shigley, Mechanical Engineering Design, 20 degree full-depth Y (module convention); piecewise linear."
        return r.done("pitch_diameter_1")
    return run("gear", inputs, compute)
