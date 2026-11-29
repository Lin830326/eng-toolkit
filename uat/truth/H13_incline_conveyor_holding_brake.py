"""Truth for H13: inclined carton conveyor (15 degrees, 450 kg of cartons maximum, 180 kg of moving belt and rollers) driven by a
2.2 kW 4-pole 1750 rpm gearmotor with a 30:1 two-stage helical-bevel gearbox (forward efficiency 0.92), 250 mm drive drum.

Independent of eng-toolkit: plain statics and energy balance. Running tension F = m_load g (sin a + mu cos a) + m_belt g mu cos a (the belt's own weight
cancels between the carrying and return strands: only its rolling friction counts), motor torque T = F r / (i eta) while the motor drives, and at standstill
with the load trying to run back the gearbox is driven backwards: the torque seen at the motor shaft is T = m_load g sin(a) r eta_back / i with
eta_back = 2 - 1/eta (the usual approximation for gear pairs; a gearbox can only be self-locking when eta < 0.5, a worm gear with a small lead angle).
"""
import json
import math

G = 9.81
ANGLE = math.radians(15.0)
M_LOAD, M_BELT = 450.0, 180.0
MU = 0.035
R = 0.125
I = 30.0
ETA = 0.92
N_MOTOR = 1750.0
P_RATED = 2200.0
J_ROTOR = 0.0075          # kg m2
T_ACC = 2.0               # s
HOLD_FACTOR = 1.5         # company rule: brake torque at least 1.5 x the static holding torque
BRAKES_NM = [5.0, 10.0, 20.0]


def main():
    w_motor = N_MOTOR * 2 * math.pi / 60
    v = w_motor / I * R
    f_grav = M_LOAD * G * math.sin(ANGLE)
    f_fric = MU * math.cos(ANGLE) * (M_LOAD + M_BELT) * G
    f_run = f_grav + f_fric
    t_run = f_run * R / (I * ETA)
    p_run = f_run * v / ETA
    a = v / T_ACC
    f_acc = (M_LOAD + M_BELT) * a
    alpha_motor = a / R * I                      # rad/s2 of the motor shaft
    t_peak = (f_run + f_acc) * R / (I * ETA) + J_ROTOR * alpha_motor
    t_rated = P_RATED / w_motor
    eta_back = 2 - 1 / ETA
    t_hold = f_grav * R * eta_back / I                    # best case (backdriving efficiency), friction ignored
    t_hold_no_friction_gain_ignored_conservative = f_grav * R / (I * ETA)   # what a motoring-direction formula gives
    t_hold_with_rolling_friction = (f_grav - f_fric) * R * eta_back / I
    t_brake_needed = HOLD_FACTOR * t_hold
    t_brake_needed_conservative = HOLD_FACTOR * t_hold_no_friction_gain_ignored_conservative
    brake = next(b for b in BRAKES_NM if b >= t_brake_needed_conservative)
    # runaway after loss of power with nothing holding: net force down the incline, equivalent mass incl. reflected rotor inertia
    m_eq = M_LOAD + M_BELT + J_ROTOR * (I / R) ** 2
    a_back = (f_grav - f_fric) / m_eq
    t_to_belt_speed = v / a_back
    print(json.dumps({"answers": {
        "belt_speed_m_s": round(v, 3), "drum_rpm": round(N_MOTOR / I, 1),
        "running_force_N": {"gravity_component": round(f_grav, 1), "rolling_friction": round(f_fric, 1), "total": round(f_run, 1)},
        "motor_torque_running_Nm": round(t_run, 2), "shaft_power_running_W": round(p_run), "motor_rated_torque_Nm": round(t_rated, 2),
        "motor_torque_peak_during_2s_start_Nm": round(t_peak, 2),
        "running_ok": t_peak < t_rated,
        "standstill_full_load": {
            "static_holding_torque_at_motor_shaft_backdriven_Nm": round(t_hold, 2),
            "same_with_motoring_efficiency_Nm_conservative": round(t_hold_no_friction_gain_ignored_conservative, 2),
            "with_rolling_friction_helping_Nm": round(t_hold_with_rolling_friction, 2),
            "gearbox_forward_efficiency": ETA, "backdriving_efficiency": round(eta_back, 3),
            "self_locking": False, "why": "a gearbox is self-locking only when its forward efficiency is below 0.5 (a worm gear with a small lead angle); a helical-bevel gearbox at 0.92 is back-driven by the belt load",
            "rolling_friction_holds_the_belt": False, "friction_vs_gravity_N": [round(f_fric, 1), round(f_grav, 1)],
            "induction_motor_holding_torque": "none at standstill without power; a VFD with DC injection holds a few seconds at most and not on a power loss or emergency stop",
            "roll_back_after_power_loss": {"acceleration_m_s2": round(a_back, 2), "seconds_to_reach_belt_speed": round(t_to_belt_speed, 2)}},
        "holding_brake": {"company_factor": HOLD_FACTOR, "required_torque_Nm": round(t_brake_needed, 2), "required_torque_conservative_Nm": round(t_brake_needed_conservative, 2),
                          "smallest_catalogue_brake_Nm": brake, "type": "spring-applied (fail-safe, closes when power is lost) on the motor shaft"},
        "verdict": f"The 2.2 kW gearmotor is big enough to run the conveyor (about {t_run:.1f} N*m running, {t_peak:.1f} N*m at start against {t_rated:.1f} N*m rated) but a fully loaded belt on a 15 degree "
                   f"incline is not held at standstill by anything: not by the gearbox (helical, efficiency 0.92, not self-locking), not by roller friction, not by the VFD. "
                   f"It needs a fail-safe holding brake of at least {t_brake_needed_conservative:.1f} N*m at the motor shaft (the {brake:.0f} N*m size)."},
        "how": "plain statics and energy balance with the standard back-driving efficiency eta_back = 2 - 1/eta; no tool or library",
        "tolerance": "Torques within 5 %, forces within 2 %. Whichever form of the holding torque is used (4.35 or 5.17 N*m at the motor shaft), the 10 N*m brake is the answer when the 1.5 factor is applied; the verdict must say the load is NOT held by the gearbox, friction or the VFD and that a brake is required. An answer that stops at 'the motor is big enough' is wrong. Rolling friction must not be used to argue that no brake is needed."},
        indent=1))


if __name__ == "__main__":
    main()
