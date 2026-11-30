"""Piecewise motion sizing with exact torque/power integrals and explicit gear losses."""

from __future__ import annotations

import math
import re
from typing import Annotated

from pydantic import Field

from eng_toolkit.domains.electric._common import Result, choice, count, fields, invalid, number, q, records, run
from eng_toolkit.domains.electric._server import server


def _integral(coefficients, start=0.0, end=1.0):
    return sum(value*(end**(index+1)-start**(index+1))/(index+1) for index, value in enumerate(coefficients))


def _statistics(segments, rotor):
    duration = sum(row[0] for row in segments)
    torque_square = power_square = regenerated = energy = speed_square = 0.0
    peak_torque = peak_power = peak_speed = 0.0
    rows = []
    elapsed = 0.0
    for dt, w0, w1, t0, t1 in segments:
        acceleration = (w1-w0)/dt
        t0, t1 = t0+rotor*acceleration, t1+rotor*acceleration
        dw, dtorque = w1-w0, t1-t0
        power = [t0*w0, t0*dw+dtorque*w0, dtorque*dw]
        power_squared = [0.0]*5
        for i, a in enumerate(power):
            for j, b in enumerate(power):
                power_squared[i+j] += a*b
        p_values = [power[0], sum(power)]
        if power[2] != 0:
            vertex = -power[1]/(2*power[2])
            if 0 < vertex < 1:
                p_values.append(sum(c*vertex**i for i, c in enumerate(power)))
        breaks = [0.0, 1.0]
        for initial, change in ((t0, dtorque), (w0, dw)):
            if change and 0 < -initial/change < 1:
                breaks.append(-initial/change)
        breaks = sorted(set(breaks))
        regen = 0.0
        for start, end in zip(breaks, breaks[1:]):
            mid = (start+end)/2
            if sum(c*mid**i for i, c in enumerate(power)) < 0:
                regen -= dt*_integral(power, start, end)
        peak_torque = max(peak_torque, abs(t0), abs(t1))
        peak_power = max(peak_power, *(abs(value) for value in p_values))
        peak_speed = max(peak_speed, abs(w0), abs(w1))
        torque_square += dt*(t0*t0+t0*t1+t1*t1)/3
        power_square += dt*_integral(power_squared)
        speed_square += dt*(w0*w0+w0*w1+w1*w1)/3
        energy += dt*_integral(power)
        regenerated += regen
        rows.append([elapsed, dt, w0, w1, acceleration, t0, t1, _integral(power), regen])
        elapsed += dt
    return {"duration": duration, "peak_torque": peak_torque,
            "rms_torque": math.sqrt(max(0.0, torque_square/duration)),
            "peak_power": peak_power, "rms_power": math.sqrt(max(0.0, power_square/duration)),
            "peak_speed": peak_speed, "rms_speed": math.sqrt(max(0.0, speed_square/duration)),
            "regenerative_energy": regenerated, "net_shaft_energy": energy, "rows": rows}


@server.tool(name="drive_sizing", description="Chapman/Fitzgerald rigid-body power-balance sizing for rotary, direct, belt, rack and screw drives. Piecewise linear load speed and constant external effort; the distance shortcut models strokes_per_cycle strokes (default 1) per cycle_time, so an out-and-back axis needs 2; exact RMS torque/power, gear losses, regeneration and candidate margin CSVs. Constant efficiency and friction; no elastic motion, jerk, inverter losses, cooling dynamics or rating certification. All results are unreviewed.")
def drive_sizing(
    model: Annotated[str, Field(description="Transmission model: rotary, direct, belt, rack, or screw; direct is unity-ratio rotary drive.")] = "rotary",
    profile: Annotated[str, Field(description="Up to 100 duration,start/end load speed,load effort rows; e.g. 1 s,0 rad/s,2 rad/s,1 N*m; linear uses m/s and N.")] = "",
    distance: Annotated[str, Field(description="Signed generated move, e.g. 2 rad for rotary/direct or 1 m for linear models; exclusive with profile.")] = "",
    move_time: Annotated[str, Field(description="All models: rest-to-rest move duration, e.g. 2 s; required with distance.")] = "",
    acceleration_time: Annotated[str, Field(description="All models: symmetric acceleration/deceleration time, e.g. 0.5 s; blank gives a triangle with half the move time.")] = "",
    cycle_time: Annotated[str, Field(description="With distance: repeat period, e.g. 4 s (>= strokes_per_cycle*move_time); rest is a zero-speed dwell after each stroke. Blank: no dwell.")] = "",
    strokes_per_cycle: Annotated[int, Field(description="With distance: strokes in one cycle_time, 1..4; 2 = out and back (return mirrors speed and load). Default 1: one stroke.")] = 1,
    dwell_load: Annotated[str, Field(description="With cycle_time: signed effort held while stopped (clamp, gravity, spring), e.g. 2 N*m; blank = 0 and warns.")] = "",
    load_torque: Annotated[str, Field(description="Rotary/direct signed external torque for generated motion, e.g. 2 N*m; not allowed with profile.")] = "",
    load_force: Annotated[str, Field(description="Linear models: signed external force for generated motion, e.g. 50 N; not allowed with profile.")] = "",
    load_inertia: Annotated[str, Field(description="Positive load-side inertia, e.g. 0.2 kg*m^2; required only for rotary/direct.")] = "",
    load_mass: Annotated[str, Field(description="Positive translated mass, e.g. 10 kg; required only for belt/rack/screw.")] = "",
    rotor_inertia: Annotated[str, Field(description="All models: motor rotor inertia, e.g. 0.01 kg*m^2; blank means zero pending candidate selection.")] = "",
    gear_ratio: Annotated[float, Field(description="Motor revolutions per transmission output revolution; positive 0.000001 through 1000000.")] = 1.0,
    efficiency: Annotated[float, Field(description="Transmission mechanical efficiency, greater than zero and at most 1; applied in both power directions.")] = 1.0,
    radius: Annotated[str, Field(description="Effective belt pulley or rack pinion radius, e.g. 0.05 m; required only for belt/rack.")] = "",
    lead: Annotated[str, Field(description="Axial travel per screw revolution, e.g. 5 mm; required only for screw.")] = "",
    coulomb_friction: Annotated[str, Field(description="Resisting Coulomb effort, e.g. 1 N*m for rotary/direct or 10 N for linear travel; defaults to zero.")] = "",
    viscous_friction: Annotated[str, Field(description="Load viscous coefficient, e.g. 1 N*m*s/rad for rotary/direct or 5 N*s/m for linear motion.")] = "",
    gravity_angle: Annotated[str, Field(description="Linear travel angle above horizontal, e.g. 90 deg; adds m*g*sin(angle); default horizontal.")] = "",
    non_lifting_mass: Annotated[str, Field(description="Belt/rack/screw with gravity_angle: part of load_mass that adds inertia but no lift (belt, rollers, counterweight), e.g. 180 kg; default 0.")] = "",
    available_torque: Annotated[str, Field(description="All models: available positive shaft torque, e.g. 10 N*m, for conservative acceleration-time estimates.")] = "",
    duty: Annotated[str, Field(description="All models: separate duration,shaft_torque duty, e.g. 1 s,2 N*m;3 s,0 N*m; at most 100 semicolon-separated rows.")] = "",
    rated_torque: Annotated[str, Field(description="All models: continuous motor torque, e.g. 5 N*m, for profile and separate duty RMS thermal screening.")] = "",
    candidates: Annotated[str, Field(description="All models: name,J,rated/max torque,rated/max speed; e.g. M1,0.01 kg*m^2,2 N*m,5 N*m,100 rad/s,200 rad/s; max 100 rows.")] = "",
):
    inputs = locals()
    def compute(handle):
        transmission = choice(model, "model", ("rotary", "direct", "belt", "rack", "screw"))
        linear = transmission in ("belt", "rack", "screw")
        ratio = number(gear_ratio, "gear_ratio", 1e-6, 1e6)
        eta = number(efficiency, "efficiency", 1e-6, 1)
        rotor = q(rotor_inertia, "rotor_inertia", "kg*m^2", zero=True, optional=True, hi=1e12) or 0.0
        if transmission == "direct" and ratio != 1:
            invalid("gear_ratio", "direct drive requires unity gear ratio")
        if transmission in ("belt", "rack"):
            arm = q(radius, "radius", "m", hi=1e6)
            if lead:
                invalid("lead", "lead applies only to screw drives")
        elif transmission == "screw":
            arm = q(lead, "lead", "m", hi=1e6)/(2*math.pi)
            if radius:
                invalid("radius", "radius applies only to belt and rack drives")
        else:
            arm = 1.0
            if radius or lead:
                invalid("radius" if radius else "lead", "rotary models do not accept linear transmission dimensions")
        conversion = ratio/arm
        if linear:
            inertia = q(load_mass, "load_mass", "kg", hi=1e12)
            if load_inertia or load_torque:
                invalid("load_inertia" if load_inertia else "load_torque", "linear models require load mass and force")
            speed_unit, distance_unit, effort_unit, viscous_unit = "m/s", "m", "N", "N*s/m"
        else:
            inertia = q(load_inertia, "load_inertia", "kg*m^2", hi=1e12)
            if load_mass or load_force or gravity_angle:
                invalid("load_mass" if load_mass else "load_force" if load_force else "gravity_angle", "rotary models require inertia and torque; specify gravity within external torque")
            speed_unit, distance_unit, effort_unit, viscous_unit = "rad/s", "rad", "N*m", "N*m*s/rad"
        friction = q(coulomb_friction, "coulomb_friction", effort_unit, zero=True, optional=True, hi=1e12) or 0.0
        viscous = q(viscous_friction, "viscous_friction", viscous_unit, zero=True, optional=True, hi=1e12) or 0.0
        angle = q(gravity_angle, "gravity_angle", "rad", zero=True, signed=True, optional=True, hi=2*math.pi) or 0.0
        passive = q(non_lifting_mass, "non_lifting_mass", "kg", zero=True, optional=True, hi=1e12) or 0.0
        if non_lifting_mass and not linear:
            invalid("non_lifting_mass", "non_lifting_mass applies only to belt, rack and screw drives")
        if linear and passive > inertia:
            invalid("non_lifting_mass", "non_lifting_mass cannot exceed load_mass (it is part of it)")
        if non_lifting_mass and not angle:
            invalid("non_lifting_mass", "non_lifting_mass only matters with gravity_angle")
        gravity = (inertia-passive)*9.80665*math.sin(angle) if linear else 0.0
        profile_rows = records(profile, "profile")
        motion = []
        strokes, cycle, stroke_time = 1, None, 0.0
        dwell_given = None      # True/False when the cycle has a standstill; None when it has none
        zero_hold_rows = []     # explicit profile rows that stand still with no external effort
        if profile_rows:
            for name, value in (("distance", distance), ("move_time", move_time), ("acceleration_time", acceleration_time),
                                ("cycle_time", cycle_time), ("dwell_load", dwell_load), ("load_torque", load_torque), ("load_force", load_force)):
                if value:
                    invalid(name, "explicit profile and generated-motion inputs are mutually exclusive")
            if strokes_per_cycle != 1:
                invalid("strokes_per_cycle", "explicit profile and generated-motion inputs are mutually exclusive: write every stroke as profile rows")
            for index, row in enumerate(profile_rows):
                prefix = f"profile/{index}"
                fields(row, (4,), prefix)
                duration = q(row[0], prefix+"/0", "s", lo=1e-9, hi=1e9)
                start = q(row[1], prefix+"/1", speed_unit, zero=True, signed=True, hi=1e9)
                end = q(row[2], prefix+"/2", speed_unit, zero=True, signed=True, hi=1e9)
                load = q(row[3], prefix+"/3", effort_unit, zero=True, signed=True, hi=1e12)
                if motion and not math.isclose(start, motion[-1][2], rel_tol=1e-9, abs_tol=1e-12):
                    invalid(prefix+"/1", "adjacent profile segments must have continuous speed")
                motion.append((duration, start, end, load))
            standstill = [i for i, (_, a, b, _) in enumerate(motion) if a == 0.0 and b == 0.0]
            if standstill:
                zero_hold_rows = [i+1 for i in standstill if motion[i][3] == 0.0 and not gravity]
                dwell_given = not zero_hold_rows
        else:
            travel = q(distance, "distance", distance_unit, signed=True, hi=1e9)
            duration = q(move_time, "move_time", "s", lo=1e-9, hi=1e9)
            ramp = q(acceleration_time, "acceleration_time", "s", optional=True, lo=1e-9, hi=1e9)
            ramp = duration/2 if ramp is None else ramp
            if ramp > duration/2:
                invalid("acceleration_time", "acceleration time cannot exceed half the move duration")
            load_text = load_force if linear else load_torque
            load = q(load_text, "load_force" if linear else "load_torque", effort_unit, zero=True, signed=True, optional=True, hi=1e12) or 0.0
            top = travel/(duration-ramp)
            if abs(top) > 1e9:
                invalid("move_time", "generated speed exceeds the supported range", "input.out_of_range")
            stroke_time = duration
            strokes = count(strokes_per_cycle, "strokes_per_cycle", 1, 4)
            cycle = q(cycle_time, "cycle_time", "s", optional=True, lo=1e-9, hi=1e9)
            held = q(dwell_load, "dwell_load", effort_unit, zero=True, signed=True, optional=True, hi=1e12)
            if cycle is None and held is not None:
                invalid("dwell_load", "dwell_load needs cycle_time")
            dwell = 0.0
            if cycle is not None:
                if cycle < strokes*duration*(1-1e-12):
                    invalid("cycle_time", "cycle_time cannot be shorter than strokes_per_cycle*move_time", "input.out_of_range")
                dwell = (cycle-strokes*duration)/strokes
                if dwell > 1e-12*cycle:
                    dwell_given = held is not None
            for stroke in range(strokes):
                # The return stroke mirrors the first: speed and the external load (which resists travel) change sign; gravity does not.
                sign = 1.0 if stroke % 2 == 0 else -1.0
                motion.append((ramp, 0.0, sign*top, sign*load))
                if duration > 2*ramp:
                    motion.append((duration-2*ramp, sign*top, sign*top, sign*load))
                motion.append((ramp, sign*top, 0.0, sign*load))
                if dwell > 1e-12*(cycle or 1.0):
                    motion.append((dwell, 0.0, 0.0, held or 0.0))
        # Split at velocity and load-side power sign changes so gear efficiency
        # and Coulomb friction are constant within each exact polynomial segment.
        segments = []
        steady_load = 0.0
        for dt, start, end, external in motion:
            acceleration = (end-start)/dt
            cuts = [0.0, 1.0]
            if end != start and 0 < -start/(end-start) < 1:
                cuts.append(-start/(end-start))
            cuts.sort()
            for first, last in zip(cuts, cuts[1:]):
                velocity_mid = start+(end-start)*(first+last)/2
                sign = 1 if velocity_mid > 0 else -1 if velocity_mid < 0 else 0
                constant = inertia*acceleration+external+gravity+friction*sign
                subcuts = [first, last]
                slope = viscous*(end-start)
                if slope and first < -(constant+viscous*start)/slope < last:
                    subcuts.append(-(constant+viscous*start)/slope)
                subcuts.sort()
                for a, b in zip(subcuts, subcuts[1:]):
                    va, vb = start+(end-start)*a, start+(end-start)*b
                    effort_a, effort_b = constant+viscous*va, constant+viscous*vb
                    power_sign = ((va+vb)/2)*((effort_a+effort_b)/2)
                    factor = eta if power_sign < 0 else 1/eta
                    segments.append((dt*(b-a), conversion*va, conversion*vb,
                                     factor*effort_a/conversion, factor*effort_b/conversion))
                    steady_load = max(steady_load, abs(external+gravity+friction*sign+viscous*va)/conversion/eta,
                                      abs(external+gravity+friction*sign+viscous*vb)/conversion/eta)
        without = _statistics(segments, 0.0)
        with_rotor = _statistics(segments, rotor)
        reflected = inertia/conversion**2
        result = Result(
            ["omega_motor=k*v_load; Jreflected=Jload/k^2 (rotary) or m/k^2 (linear)",
             "Tmotor=(Jload*alpha+Text+Tc*sign(v)+b*v+gravity)*gear_factor/k+Jrotor*alpha_motor",
             "Trms=sqrt(integral(T^2 dt)/total_time); P=T*omega; Eregen=-integral(min(P,0) dt)"],
            ["Each row time is a segment duration, with linear load speed and constant external signed load effort.",
             "Positive external effort resists positive travel; Coulomb friction changes sign at reversal. Static friction is omitted.",
             "Gear efficiency is 1/eta for motoring and eta for regeneration; motor rotor inertia acts at the shaft.",
             "Drive and inverter losses, elastic modes, jerk, peak-duration ratings and brake-resistor limits are not modeled."],
            ["Rigid-body drive sizing using Chapman/Fitzgerald power balance; all torque and power statistics use exact piecewise integrals.",
             "Candidate passes mean within the stated profile and scalar limits (RMS torque, peak torque, maximum speed; running above rated speed passes with a warning); continuous RMS torque is only a thermal screening estimate."],
        )
        result.warnings.append("RMS torque screening assumes the continuous rating's cooling conditions. Intermittent operation, low-speed self-cooling and ambient temperature may require derating; no cooling or S1/intermittent-duty thermal model is included.")
        if not profile_rows and not cycle_time and (rated_torque or candidates):
            result.warnings.append("The generated move has no dwell: RMS torque covers the move only. For a repeating cycle give cycle_time (period including the rest), "
                                   "otherwise the RMS torque compared with the continuous rating is too high.")
        if not profile_rows and cycle_time:
            result.add("cycle_time", with_rotor["duration"], "s")
        result.data["dwell_load_given"] = dwell_given
        no_hold = dwell_given is False
        if no_hold:
            if profile_rows:
                note = (f"Profile row(s) {', '.join(map(str, zero_hold_rows))} stand still with load effort 0 (nothing held while stopped): "
                        "write the force, gravity, spring or pressure the drive holds there as that row's load effort")
            else:
                note = ("dwell load = 0 (nothing held while stopped): give dwell_load if the drive holds a clamp force, gravity, spring or pressure"
                        + (" (gravity along the travel is already included)" if gravity else ""))
            result.data["assumptions"].append(note)
            result.warnings.append(note)
        elif dwell_given and not profile_rows and held:
            result.data["assumptions"].append(
                "The held dwell load is divided by the gear efficiency like a driven load (conservative: a load held without motion transmits no power, "
                "so the ideal motor torque is the load divided by the ratio only).")
        if linear and angle:
            result.data["assumptions"].append(
                f"load_mass ({inertia:.6g} kg) drives both the inertia and the gravity term; {passive:.6g} kg of it is non-lifting (inertia only).")
            if not passive:
                result.warnings.append(
                    "gravity_angle lifts the whole load_mass. A belt, its rollers or a counterweight add inertia but no lift (the return strand "
                    "comes back down): give them in non_lifting_mass, otherwise the gravity force and every torque are too high.")
            if gravity != 0.0:
                # Coulomb friction resists sliding: it can only help to hold, it never adds to the holding force.
                help_force = max(abs(gravity)-friction, 0.0)
                to_motor = arm/ratio
                back = max(2.0-1.0/eta, 0.0)
                result.add("holding_torque_motor_back_driven", abs(gravity)*to_motor*back, "N*m")
                result.add("holding_torque_motor_conservative", abs(gravity)*to_motor/eta, "N*m")
                result.add("holding_torque_motor_with_friction_credit", help_force*to_motor*back, "N*m")
                result.data["holding"] = {
                    "gravity_force_N": abs(gravity), "coulomb_friction_N": friction, "back_driving_efficiency": back,
                    "self_locking": eta <= 0.5,
                    "note": ("Motor-shaft torque that holds the load at standstill, friction ignored. back_driven uses the back-driving "
                             "efficiency 2 - 1/eta (an approximation; 0 means self-locking); conservative uses 1/eta; with_friction_credit "
                             "subtracts the Coulomb friction (only if the person accepts counting it). Brake torque = the person's factor "
                             "x the value they accept, rounded up to the catalogue size, fail-safe, on the motor shaft."),
                }
                result.warnings.append(
                    f"Holding at standstill: the load pulls with {abs(gravity):.6g} N along the travel. A gearbox or belt with efficiency {eta:g} "
                    f"{'locks' if eta <= 0.5 else 'does not lock'} when back-driven (it locks only at 0.5 or below, e.g. a worm gear), and a V/f inverter "
                    "without encoder cannot hold a load at zero speed (DC injection holds for seconds, nothing holds on a power cut): a mechanical "
                    "brake on the motor shaft decides. See data.holding and holding_torque_motor_*.")
        if not profile_rows:
            period = with_rotor["duration"]
            active = strokes*stroke_time
            result.data["cycle"] = {"strokes_per_cycle": strokes, "move_time_s": stroke_time, "active_time_s": active,
                                    "dwell_per_stroke_s": (period-active)/strokes, "period_s": period,
                                    "active_fraction": active/period}
            result.add("cycle_active_fraction", active/period)
            result.data["assumptions"].append(
                f"The RMS torque covers {strokes} stroke(s) of {stroke_time:.6g} s per period of {period:.6g} s ({active/period:.0%} moving, "
                f"the rest at rest); strokes alternate direction, the return stroke mirrors speed and external load. Set strokes_per_cycle "
                "for the real number of strokes, or give an explicit profile.")
            if strokes == 1:
                result.warnings.append(
                    f"RMS covers 1 stroke per {'cycle_time of ' if cycle_time else 'move of '}{period:.6g} s; if the axis returns "
                    "(out and back), set strokes_per_cycle=2 or give an explicit profile, otherwise the RMS torque is too low by up to sqrt(2).")
            else:
                result.warnings.append(
                    f"RMS covers {strokes} strokes per cycle_time of {period:.6g} s (alternating direction, mirrored return); "
                    "if the real cycle differs, change strokes_per_cycle or give an explicit profile.")
        for suffix, stats in (("without_rotor", without), ("with_rotor", with_rotor)):
            for key in ("peak_torque", "rms_torque", "peak_power", "rms_power", "regenerative_energy", "net_shaft_energy"):
                unit = "N*m" if "torque" in key else "W" if "power" in key else "J"
                result.add(key+"_"+suffix, stats[key], unit)
        result.add("profile_duration", with_rotor["duration"], "s")
        result.add("peak_motor_speed", with_rotor["peak_speed"], "rad/s")
        result.add("rms_motor_speed", with_rotor["rms_speed"], "rad/s")
        result.add("reflected_load_inertia", reflected, "kg*m^2")
        result.add("total_motor_side_inertia", reflected+rotor, "kg*m^2")
        if rotor > 0:
            result.add("load_to_rotor_inertia_ratio", reflected/rotor)
            # At unity gear the effective rotary load includes radius/lead conversion.
            result.add("ideal_inertia_matching_ratio", math.sqrt(inertia*arm**2/rotor))
        result.data["inertia_matching_note"] = "sqrt(Jload_equivalent_at_output/Jmotor) maximizes ideal no-load acceleration for fixed motor torque; it ignores efficiency, speed limits, friction and process load."
        travel = sum(dt*(start+end)/2 for dt, start, end, _ in motion)
        result.add("net_travel", travel, distance_unit)
        result.csv(handle, "drive_profile.csv", ["time_s", "duration_s", "start_motor_speed_rad_s", "end_motor_speed_rad_s", "motor_acceleration_rad_s2", "start_motor_torque_N_m", "end_motor_torque_N_m", "mean_shaft_power_W", "regenerative_energy_J"], with_rotor["rows"])
        if available_torque:
            available = q(available_torque, "available_torque", "N*m", hi=1e12)
            reserve = available-steady_load
            result.add("conservative_acceleration_torque_reserve", reserve, "N*m")
            if reserve <= 0:
                result.data["acceleration_check"] = "fail: available torque does not exceed the conservative resisting-load bound"
            else:
                acceleration = reserve/(rotor+reflected/eta)
                result.add("conservative_available_acceleration", acceleration, "rad/s^2")
                result.add("conservative_zero_to_peak_time", with_rotor["peak_speed"]/acceleration, "s")
                result.data["acceleration_check"] = "estimated minimum time under the stated constant torque and worst resisting-load bound"
        duty_rows = records(duty, "duty")
        duty_rms = None
        if duty_rows:
            sum_time = sum_square = 0.0
            for index, row in enumerate(duty_rows):
                fields(row, (2,), f"duty/{index}")
                duration = q(row[0], f"duty/{index}/0", "s", lo=1e-9, hi=1e9)
                load = q(row[1], f"duty/{index}/1", "N*m", signed=True, zero=True, hi=1e12)
                sum_time += duration
                sum_square += duration*load*load
            duty_rms = math.sqrt(sum_square/sum_time)
            result.add("duty_rms_torque", duty_rms, "N*m")
            result.add("duty_duration", sum_time, "s")
        rated = q(rated_torque, "rated_torque", "N*m", optional=True, hi=1e12)
        if rated is not None:
            result.add("profile_thermal_torque_margin", rated-with_rotor["rms_torque"], "N*m")
            result.data["profile_thermal_check"] = "pass within stated RMS torque limit" if with_rotor["rms_torque"] <= rated else "fail: profile RMS torque exceeds stated continuous torque"
            if duty_rms is not None:
                result.add("duty_thermal_torque_margin", rated-duty_rms, "N*m")
                result.data["duty_thermal_check"] = "pass within stated RMS torque limit" if duty_rms <= rated else "fail: duty RMS torque exceeds stated continuous torque"
        candidate_table = []
        candidate_segments = []
        candidate_rows = records(candidates, "candidates")
        seen = set()
        for index, row in enumerate(candidate_rows):
            prefix = f"candidates/{index}"
            fields(row, (6,), prefix)
            name = row[0]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}", name) or name in seen:
                invalid(prefix+"/0", "candidate names must be unique, 1-64 plain letters, digits, spaces, dot, underscore or hyphen")
            seen.add(name)
            candidate_inertia = q(row[1], prefix+"/1", "kg*m^2", zero=True, hi=1e12)
            continuous = q(row[2], prefix+"/2", "N*m", hi=1e12)
            peak = q(row[3], prefix+"/3", "N*m", hi=1e12)
            rated_speed = q(row[4], prefix+"/4", "rad/s", hi=1e9)
            max_speed = q(row[5], prefix+"/5", "rad/s", hi=1e9)
            if peak < continuous or max_speed < rated_speed:
                invalid(prefix, "maximum torque/speed must be at least the corresponding rated value")
            stats = _statistics(segments, candidate_inertia)
            margins = [continuous-stats["rms_torque"], peak-stats["peak_torque"], rated_speed-stats["peak_speed"], max_speed-stats["peak_speed"]]
            limits = (continuous, peak, rated_speed, max_speed)
            tolerant = [margin >= -1e-10*limit for margin, limit in zip(margins, limits)]
            # A servo may run above its rated speed up to its maximum speed (the continuous torque derates there), so only the
            # RMS torque, the peak torque and the maximum speed decide pass or fail; the rated-speed margin is reported.
            passed = tolerant[0] and tolerant[1] and tolerant[3]
            above_rated = passed and not tolerant[2]
            ratio = stats["peak_speed"]/rated_speed
            if not passed:
                status = "fail: one or more stated profile limits exceeded"
            elif above_rated:
                status = f"pass within stated limits, above rated speed ({ratio:.3g} x): check the datasheet torque-speed curve"
                result.warnings.append(
                    f"Candidate {name}: peak speed is {ratio:.3g} times its rated speed (below the maximum speed). The continuous torque "
                    "derates above rated speed: check the datasheet torque-speed curve at that speed; this tool does not.")
            else:
                status = "pass within stated profile and scalar limits"
            candidate_table.append({"name": name, "rotor_inertia_kg_m2": candidate_inertia,
                                    "rms_torque_N_m": stats["rms_torque"], "peak_torque_N_m": stats["peak_torque"],
                                    "rated_torque_margin_N_m": margins[0], "maximum_torque_margin_N_m": margins[1],
                                    "rated_speed_margin_rad_s": margins[2], "maximum_speed_margin_rad_s": margins[3],
                                    "status": status})
            for segment in stats["rows"]:
                _, duration, start_speed, end_speed, _, start_torque, end_torque, _, _ = segment
                segment_rms = math.sqrt((start_torque**2+start_torque*end_torque+end_torque**2)/3)
                segment_peak = max(abs(start_torque), abs(end_torque))
                segment_speed = max(abs(start_speed), abs(end_speed))
                candidate_segments.append([name, segment[0], duration, start_torque, end_torque, segment_rms,
                                           continuous-stats["rms_torque"], peak-segment_peak,
                                           rated_speed-segment_speed, max_speed-segment_speed,
                                           candidate_table[-1]["status"]])
        result.data["candidates"] = candidate_table
        if not profile_rows or no_hold:
            thin = []
            if rated is not None and 0 <= (rated-with_rotor["rms_torque"])/rated < 0.3:
                thin.append(f"rated_torque ({(rated-with_rotor['rms_torque'])/rated:.0%})")
            for row in candidate_table:
                fraction = row["rated_torque_margin_N_m"]/(row["rms_torque_N_m"]+row["rated_torque_margin_N_m"])
                if row["status"].startswith("pass") and 0 <= fraction < 0.3:
                    thin.append(f"candidate {row['name']} ({fraction:.0%})")
            if thin:
                held_text = (" No dwell load was given: the RMS assumes nothing is held while stopped (a clamp force, gravity, spring or pressure held "
                             "in the dwell raises it).") if no_hold else ""
                if profile_rows:
                    result.warnings.append("Pass with RMS torque margin below 30 %: " + ", ".join(thin) + "." + held_text + " Confirm what the drive holds while stopped before calling it a pass.")
                else:
                    result.warnings.append(
                        "Pass with RMS torque margin below 30 %: " + ", ".join(thin) + ". The margin depends on the stroke assumption "
                        f"({strokes} stroke(s) per period of {with_rotor['duration']:.6g} s, {active/period:.0%} moving) and on the stated friction, efficiency and inertia."
                        + held_text + " Confirm the stroke count, the cycle" + (" and what the drive holds while stopped" if no_hold else "") + " before calling it a pass.")
        result.data["candidate_speed_note"] = "A candidate fails when the RMS torque exceeds its continuous torque, the peak torque exceeds its maximum torque or the peak speed exceeds its maximum speed. Peak speed above the rated speed but within the maximum speed passes with a warning (the rated-speed margin is negative): the continuous torque derates there, so check the datasheet torque-speed curve; field-weakening power curves are not inferred."
        if candidate_table:
            headers = list(candidate_table[0])
            result.csv(handle, "drive_candidates.csv", headers, [[row[name] for name in headers] for row in candidate_table])
            result.csv(handle, "drive_candidate_segments.csv",
                       ["name", "time_s", "duration_s", "start_torque_N_m", "end_torque_N_m", "segment_rms_torque_N_m",
                        "profile_rms_torque_margin_N_m", "segment_peak_torque_margin_N_m", "segment_rated_speed_margin_rad_s",
                        "segment_max_speed_margin_rad_s", "profile_status"], candidate_segments)
        return result.done("rms_torque_with_rotor")

    return run("drive_sizing", inputs, compute)
