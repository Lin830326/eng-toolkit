---
name: eng-motor-drive-sizing
description: Use FIRST for "is this servo/motor and gearbox big enough", peak and RMS torque of a move, inertia ratio, induction or PMSM/DC motor points, buck/boost converter sizing and efficiency, transformers, three-phase faults (electric_* tools).
---

# Motor, drive and power workflow (eng-toolkit)

Load `eng-toolkit` too. All six tools: steady-state, linear, unreviewed.

## 1. Pin down the problem (ask)

- **Motion sizing**: the whole cycle (move, **dwell/idle time, return stroke**), **what the drive holds or resists while stopped (clamp or process force, pressure, gravity, spring; a brake or lock?)**, load mass or inertia, pulley radius or lead, **pulley, belt and gearbox inertia**, friction, external force, ratio, efficiency, the candidate's datasheet (never from memory); never fill a missing efficiency, friction, inertia or held load.
- **Induction**: line voltage, frequency, poles, wye or delta, per-phase R1 X1 Xm R2 X2, losses, ONE operating point. **PMSM/BLDC/DC**: bus voltage, R, Ld, Lq, flux, pole pairs, current limit, speed or torque.
- **Converter**: Vin range (L and ripple at maximum Vin), Vout, Iout, frequency, ripple targets; efficiency needs Rds(on), Qg, rise/fall, dead time, inductor DCR and saturation current, capacitor ESR (the person's parts). **Power**: kW, kVA or kvar; line-line V; lead or lag.

## 2. Choose the tool

| Question | Tool |
|---|---|
| Motor + gearbox for a move: peak/RMS torque, speed, margins | `electric_drive_sizing` |
| Induction torque-speed, slip, load point, V/f | `electric_induction_motor` |
| DC, BLDC, PMSM dq, MTPA, voltage-limited envelope | `electric_pm_dc_motor` |
| Buck, boost, buck-boost: duty, L, C, CCM/DCM, losses | `electric_converter` |
| Transformer regulation, efficiency | `electric_transformer` |
| Three-phase P/Q/S, pf, feeder drop, sequence, faults | `electric_power_flow` |

## 3. Build the inputs

- **kVA is not kW.** W/kW/hp real, VA/kVA apparent, var reactive; a wrong family is refused: ask.
- **Speed** is a string, `"1755 rpm"` or `"183.8 rad/s"`; results are in rad/s (rpm = rad/s x 9.549). PMSM speed is mechanical; `poles` (induction), `pole_pairs` (PMSM).
- **drive_sizing**: `gear_ratio` = motor revolutions per output revolution; `efficiency` in (0,1]. `rotary|direct`: `load_inertia`, rad/s, N*m. `belt|rack`: `load_mass`, `radius`; with `gravity_angle` also `non_lifting_mass` (belt, rollers: inertia, no lift; ask if the belt weight lifts the load). `screw`: `load_mass`, `lead`; linear uses m/s and N.
  - `profile` rows `duration,start_speed,end_speed,load_effort` joined by `;`. Units on every field; adjacent speeds match; positive effort resists travel. **`load_effort` is external force only** (friction, process); inertia comes from `load_mass`/`load_inertia`, never also as m*a. The `distance` + `move_time` shortcut models ONE stroke per `cycle_time`: add `cycle_time` (whole period, at least `strokes_per_cycle x move_time`) and `dwell_load` (effort held during the rest; 0 if not given, the tool warns; gravity always acts). **An out-and-back axis needs `strokes_per_cycle=2`** (1..4; the return mirrors speed and load; one stroke understates RMS by up to sqrt 2). A return with another load: `profile` rows, dwell row `10 s,0 m/s,0 m/s,<holding force>`; check `data.cycle`, `data.dwell_load_given`.
  - **Inertia**: `belt|rack` take only `load_mass`: add pulley and belt inertia as mass J/r^2 (my arithmetic). Gearbox input inertia: `rotor_inertia`; blank = zero, peak torque understated. `candidates` rows `name,inertia,rated_torque,max_torque,rated_speed,max_speed` use their own rotor. Vertical axis: `gravity_angle="90 deg"`.
- **Induction**: impedances per winding phase. One of `slip`, `speed`, `load_torque` (none: 0.05). Off base frequency set `frequency` and `base_frequency`.
- **PMSM**: `current_limit` (peak phase) and `speed` required; `torque` OR `d_current`+`q_current`, else the envelope torque. DC/BLDC: `torque` or `speed`, not both.
- **Converter**: `output_voltage` is a positive magnitude. Give `inductance` or `target_current_ripple`; for an output-ripple target `target_output_ripple` (at maximum Vin) plus `capacitor_esr`, and **report `minimum_output_capacitance` next to the person's capacitor**. Synchronous stage, dead time, losses: skill `eng-circuit-sim` section 5. No loss input warns "Ideal" (`data.losses_given` false): no efficiency.
- **Power flow**: P and Q are three-phase totals; fault `R,X` in ohm; unbalanced faults need negative (ground: also zero) sequence.

## 3b. Holding at standstill (gravity)

Ask the drive type. Efficiency above 0.5 is **not self-locking** (only a worm gear can be); a V/f inverter without encoder cannot hold zero speed: never say the motor holds the load. Read `holding_torque_motor_back_driven` (2 - 1/eta), `_conservative` (1/eta), `_with_friction_credit`: friction helps, never adds. Brake = the person's factor x the value they accept, fail-safe, on the motor shaft, next catalogue size up; show the size each value gives.

## 4. Run, then verify

1. Read `warnings`, `data.assumptions`, status.
2. Hand check: accel torque `(J_load alpha + T_ext)/(k eta) + J_rotor k alpha` (k = ratio; braking multiplies by eta/k), RMS `sqrt(sum(T^2 t)/sum t)` over the whole cycle; `n_s = 120 f/poles`; `S = sqrt(3) V I`.
3. Curves: `plot_xy` writes the PNG by default, give `data.png_path`; use the CSV artifact (`induction_motor_curve.csv`: `x_column="speed_rpm"`, `y_columns="electromagnetic_torque_Nm"`). Torque-speed picture: inline series from `drive_profile.csv` in rpm, (start speed, start torque) then (end speed, end torque) per row; `hlines="<rated>,continuous;<peak>,peak"`, `vlines="<rated rpm>,rated;<max rpm>,max"`.

## 5. Interpret (refusals are results)

- `electric.no_solution`: load above the stable maximum torque or speed beyond synchronous. `electric.limit_exceeded`: torque beyond the envelope (rerun without `torque`).
- **Candidates** (`data.candidates`): read each signed margin, not only `status`. Pass or fail: RMS vs rated (continuous) torque, peak vs maximum torque, peak speed vs the MAXIMUM speed. A peak speed above `rated_speed` but within the maximum passes with "above rated speed" and a negative `rated_speed_margin_rad_s`: ask for the datasheet torque-speed curve; never enlarge the motor for that line alone. A pass under 30 % RMS margin warns: confirm stroke count, cycle and held load first.
- **Option studies** (gear ratios): every candidate with its own rotor inertia in `candidates`; never `rotor_inertia` 0.

## 6. Report

As in `eng-toolkit`: the asked case first, then labelled alternatives; peak and RMS torque, peak speed, `load_to_rotor_inertia_ratio` against the datasheet limits; state `strokes_per_cycle`, the cycle and the load held while stopped; recompute after every correction. Rated power is continuous: judge RMS torque, peak torque and speed, not peak power vs rated power; never call peak power a hard limit. A pass covers only rated items (gearbox output torque too): list the open checks. Limits: steady state; no thermal dynamics, saturation, inverter losses, elasticity, harmonics.
