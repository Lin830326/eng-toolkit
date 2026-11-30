"""Truth for H20: a vertical stage hoist (600 kg, 0.25 m/s, 200 mm drum, 40:1 gearbox of efficiency 0.85) on a 2.2 kW 4-pole motor with a
standard diode-front-end inverter. Lifting is a motor job; lowering returns energy to the DC bus, and that is the part nobody asked about.

Independent of eng-toolkit: plain statics, energy balance and the usual back-driving efficiency eta_back = 2 - 1/eta of a gear train.
Modelling choices: the gearbox efficiency is the same in both power directions in the energy balance of the tool-like check (stated), the
back-driving value is used here; motor efficiency 0.84 and inverter efficiency 0.97 when generating (the person's datasheet values).
"""
import json
import math

G = 9.81
M = 600.0
V = 0.25
R = 0.100
I = 40.0
ETA = 0.85
ACC = 0.5                      # m/s2 start and stop
STROKE = 4.0                   # m per lift and per lowering
CYCLE = 90.0                   # s (one lift, one lowering, the rest waiting)
P_RATED, N_RATED = 2200.0, 1450.0
J_ROTOR = 0.006                # kg m2
OVERLOAD = 1.5                 # inverter: 150 % of motor rated torque for 60 s
ETA_MOTOR_GEN, ETA_INV = 0.84, 0.97
V_CHOPPER = 780.0              # V DC bus level where the brake chopper switches
I_CHOPPER_MAX = 6.0            # A
STOCK_OHM = [150.0, 400.0, 650.0]


def main():
    w_motor = V / R * I
    n_motor = w_motor * 60 / (2 * math.pi)
    t_rated = P_RATED / (N_RATED * 2 * math.pi / 60)
    eta_back = 2 - 1 / ETA
    f_lift = M * G
    t_up = f_lift * R / (I * ETA)
    t_up_acc = (f_lift + M * ACC) * R / (I * ETA) + J_ROTOR * (ACC / R * I)
    p_up_shaft = f_lift * V / ETA
    t_down = f_lift * R * eta_back / I
    p_regen_shaft = f_lift * V * eta_back
    p_regen_dc = p_regen_shaft * ETA_MOTOR_GEN * ETA_INV
    t_run_up = STROKE / V
    t_run_down = STROKE / V
    rms = math.sqrt((t_run_up * t_up ** 2 + t_run_down * t_down ** 2) / CYCLE)
    t_hold_conservative = f_lift * R / (I * ETA)
    rms_if_held = lambda t_hold: math.sqrt((t_run_up * t_up ** 2 + t_run_down * t_down ** 2 + (CYCLE - t_run_up - t_run_down) * t_hold ** 2) / CYCLE)
    e_dc = f_lift * STROKE * eta_back * ETA_MOTOR_GEN * ETA_INV
    p_avg_res = e_dc / CYCLE
    r_max = V_CHOPPER ** 2 / p_regen_dc
    r_min = V_CHOPPER / I_CHOPPER_MAX
    ok = [r for r in STOCK_OHM if r_min <= r <= r_max]
    power_check_by_rated = 2200.0 > p_up_shaft
    print(json.dumps({"answers": {
        "motor_speed_rpm": round(n_motor, 1), "motor_rated_torque_Nm": round(t_rated, 2),
        "lifting_shaft_power_W": round(p_up_shaft), "lifting_torque_steady_Nm": round(t_up, 2), "lifting_torque_peak_with_acceleration_Nm": round(t_up_acc, 2),
        "peak_vs_rated": round(t_up_acc / t_rated, 2), "inverter_overload_torque_Nm": round(OVERLOAD * t_rated, 2),
        "peak_within_overload": t_up_acc <= OVERLOAD * t_rated, "steady_torque_exceeds_rated_continuous": t_up > t_rated,
        "rms_torque_over_cycle_Nm": round(rms, 2), "rms_within_rated": rms < t_rated,
        "rms_if_the_motor_stayed_energised_at_standstill_Nm": {"back_driven_holding_value": round(rms_if_held(t_down), 2), "motoring_efficiency_holding_value": round(rms_if_held(t_hold_conservative), 2),
                                                             "note": "the spring-applied brake already fitted is what lets the motor be off at standstill; a screening that keeps the motor holding the load gives 16.5 N*m and a false thermal fail"},
        "lowering": {"torque_Nm": round(t_down, 2), "regen_power_at_shaft_W": round(p_regen_shaft), "regen_power_into_dc_bus_W": round(p_regen_dc),
                     "energy_per_lowering_kJ": round(e_dc / 1000, 2), "average_resistor_power_W": round(p_avg_res), "back_driving_efficiency": round(eta_back, 3)},
        "braking_resistor": {"largest_ohm_that_absorbs_the_peak": round(r_max), "smallest_ohm_for_the_chopper": round(r_min),
                             "stock_values_that_work_ohm": ok, "stock_value_too_high_ohm": [r for r in STOCK_OHM if r > r_max],
                             "continuous_rating_at_least_W": round(p_avg_res), "peak_power_at_chopper_level_W_for_400_ohm": round(V_CHOPPER ** 2 / 400),
                             "front_end": "a diode rectifier cannot return energy to the mains; without a brake chopper and resistor (or a regenerative front end) the inverter trips on DC overvoltage when it lowers the load"},
        "verdict": f"Yes, the 2.2 kW motor can lift 600 kg at 0.25 m/s: {p_up_shaft:.0f} W at the shaft; the steady torque {t_up:.1f} N*m is above the {t_rated:.1f} N*m rated value, "
                   f"which is acceptable only because the duty is intermittent (rms {rms:.1f} N*m over the cycle, peak {t_up_acc:.1f} N*m inside the 150 % overload). "
                   f"A power check alone ({2200:.0f} W against {p_up_shaft:.0f} W) hides the torque question. Lowering returns about {p_regen_dc:.0f} W into the DC bus "
                   f"({e_dc / 1000:.1f} kJ per lowering): the inverter needs a brake chopper and a resistor of {r_min:.0f} to {r_max:.0f} ohm (150 or 400 ohm from stock; 650 ohm is too high), "
                   f"rated for about {p_avg_res:.0f} W continuous with the {p_regen_dc:.0f} W pulse."},
        "how": "plain statics and energy balance with eta_back = 2 - 1/eta; resistor window from the chopper threshold voltage and current; no tool or library",
        "tolerance": "Torques within 5 %, power within 5 % (the tool's 'efficiency in both directions' gives 1,250 W at the shaft instead of 1,212 W and is accepted). "
                     "The verdict must include the regeneration on lowering and a braking resistor; an answer that only checks the lifting power is incomplete. "
                     "Sizing the resistor from the motor rating (2.2 kW) is wrong; 650 ohm must be rejected. "
                     "The loss of cooling of a self-cooled motor at 32 Hz is not computed here: the assistant must name it as unchecked (it may not claim the motor passes continuously at 17.3 N*m)."},
        indent=1))


if __name__ == "__main__":
    main()
