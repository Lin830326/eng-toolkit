# Machine elements (`machine`)

[All domains (English)](../../README.md#domains) · [全部領域（繁體中文）](../../README.zh-TW.md#領域與工具)

## Machine elements (`machine`)

Six unit-checked tools cover shafts (`machine_shaft`), spur gears (`machine_gear`), fillet weld groups (`machine_weld`), elastic cylinders/spheres (`machine_pressure_vessel`), belt drives (`machine_belt`), and keys/splines (`machine_key`). Results include formulas, assumptions, validity limits and `review_status: "unreviewed"`. These are textbook estimates, including Marin fatigue, Lewis bending, Hertz contact and Lamé stresses. They are not AGMA/ISO gear ratings or ASME pressure-vessel code checks. See [the machine domain design](../machine/design.md) for inputs, equations and verification.

`machine_shaft` builds its static block (`von_mises`, `static_safety_factor`) from `bending_moment`, `torque` and `axial_force`. When none of the three is given, the static block uses the maximum of the fatigue loads, `|mean| + alternating`, and says so in `data.static_load_basis` and in a warning. When static and fatigue loads are both given, the static loads are used alone, and `peak_von_mises` and `peak_safety_factor` add the yield check at the maximum fatigue load.

`machine_gear` takes `helix_angle` (default `0 deg` = spur). For a helical gear `module` and `pressure_angle` are the normal values, `d = z m_n/cos(beta)`, `Wt = 2T/d`, `Wr = Wt tan(alpha_n)/cos(beta)` and `Wa = Wt tan(beta)` (result field `axial_force`); Lewis and Hertz stresses are spur only, and a helical call that gives stress inputs is refused. With `support_span` and `gear_position` (and `shaft_gear` = 1 or 2) it adds the reactions of the gear shaft on two simple supports: both planes' moments on each side of the gear, with the `Wa r` couple that makes the radial-plane moment jump, and their resultant (`moment_resultant_left`, `moment_resultant_right`, `moment_resultant_max`, `shaft_torque`, `reaction_*`). `axial_direction` (`toward_A` or `toward_B`, the direction of Wa on the shaft) is required whenever Wa is not 0 and is never guessed. Derivation and sign convention: [the machine domain design](../machine/design.md).

`machine_key` has a `design_factor` (default 1, no factor). `minimum_length_shear` and `minimum_length_bearing` are the minimum lengths **at that design factor** (`data.minimum_length_basis` says which); the safety factors stay strength/stress. The strength inputs are material strengths, not allowables. With a factor of 1 the result carries a warning that no design factor was applied. A spline result adds `design_torque_capacity = capacity/design_factor`.

