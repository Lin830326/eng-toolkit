# Electrical machines, power and drives (`electric`)

[All domains (English)](../../README.md#domains) · [全部領域（繁體中文）](../../README.zh-TW.md#領域與工具)

## Electrical machines, power and drives (`electric`)

`electric_transformer`, `electric_induction_motor`, `electric_pm_dc_motor`,
`electric_power_flow`, `electric_drive_sizing` and `electric_converter` calculate
steady-state machines, three-phase phasors/faults, motion-cycle drive requirements
and buck/boost/buck-boost converters. Unit-checked results include model limits,
loss budgets and CSV curves. Uses NumPy and Pint; all estimates are unreviewed.
See [formulas, sources, input formats and verification](../electric/design.md).

`electric_drive_sizing` with the `distance` shortcut models one stroke per `cycle_time` unless `strokes_per_cycle`
(1 to 4, default 1) says otherwise. `2` is an axis that goes out and back: the return stroke mirrors the speed and the
load that resists travel, while gravity and `dwell_load` keep their sign. One stroke understates the RMS torque of an
out-and-back axis by a factor of √2. Every shortcut result states the assumption: `data.cycle` holds
`strokes_per_cycle`, `period_s`, `dwell_per_stroke_s` and `active_fraction`, and a warning names the stroke count. An
explicit `profile` makes no stroke assumption.

A cycle with a standstill needs to say what the drive holds there. If a generated cycle has a dwell (`cycle_time` longer
than the moves) and `dwell_load` is not given, or an explicit `profile` has a zero-speed row with load effort 0 (and no
gravity), the result warns and adds to `data.assumptions`: "dwell load = 0 (nothing held while stopped): give dwell_load
if the drive holds a clamp force, gravity, spring or pressure". A pass with under 30 % RMS margin repeats that in the
thin-margin warning. `data.dwell_load_given` is `true` when the standstill holds a stated load, `false` when it holds
none, and `null` when the cycle has no standstill. A held load is divided by the gear efficiency like a driven load, so
it is conservative against the ideal `T/ratio`; a given `dwell_load` states that in `data.assumptions`.

`electric_drive_sizing` with `gravity_angle` (belt, rack, screw): `load_mass` drives both the inertia and the gravity term.
`non_lifting_mass` is the part of `load_mass` that adds inertia but no lift (belt and rollers on a conveyor: the return
strand comes back down); gravity uses `load_mass - non_lifting_mass`. Without it the tool warns that the whole mass is
lifted. A slope also returns the standstill holding torque at the motor shaft, gravity only and friction ignored:
`holding_torque_motor_back_driven` (back-driving efficiency `2 - 1/eta`, 0 when `eta <= 0.5`, the gearbox then locks),
`holding_torque_motor_conservative` (`1/eta`) and `holding_torque_motor_with_friction_credit` (Coulomb friction subtracted:
friction helps to hold, it never adds). `data.holding` has the gravity force, the back-driving efficiency and
`self_locking`. A warning states that a gearbox with `eta > 0.5` does not lock and that a V/f inverter without encoder
cannot hold a load at zero speed; a mechanical brake on the motor shaft decides.

`electric_converter` warns "no ripple target: minimum output capacitance not computed" when `target_output_ripple` is not
given; give it to get `minimum_output_capacitance` and compare it with the capacitor on hand.
