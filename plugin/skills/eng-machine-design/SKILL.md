---
name: eng-machine-design
description: Use FIRST for "what diameter shaft", key length, bearing life, gear, bolt, weld, spring, belt or pressure-vessel thickness questions (machine_* and mech_* tools). Says what to ask, what the tools cannot do, hand checks.
---

# Machine element workflow (eng-toolkit)

Load `eng-toolkit` too. Each tool is one textbook formula set (elastic, static or simple fatigue), **not a standard check** (AGMA, ISO 6336, EN 13445, ASME, VDI 2230). A design verdict needs the person's own criteria, so ask before the first verdict.

## 1. Ask first (a wrong guess flips the verdict)

Ask ONLY the items of the matching list; never say the person gave an input they did not. If inputs are missing, stop after the questions: no numbers, not even provisional.

- **Shaft / bearing / key**: material grade with standard minimum `Su`, `Sy` (not recalled), surface, **design factor** (a number), diameters on both sides of every shoulder and the fillet radii, keyway type, bearing positions and which one locates axially, **direction of every axial and transverse load** (the axial one decides the sign of the bending couple), gear position, bearing `C`, `C0`, speed.
- **Two or more transverse loads in one plane** (belt or chain pull, gear tooth force, coupling): ask each direction (or the mesh side) before computing. If unknown, run both sign combinations and report the worse for bearings and sections. State the direction used in words; a sign in a reaction table is not a statement.
- **Three separate questions, never merged**: (a) Is the required bearing life an **L10 (90 %) or another reliability?** Never convert silently (L99 is 0.21 L10); a1 and a_ISO are outside the toolkit. (b) Shaft **reliability** (Marin factor). (c) **Service factor**: ask the number ("what factor does your rule give?"; never turn "light shock" into one) and whether it multiplies bearing loads only or shaft loads too.
- **Report the shaft verdict and the bearing verdict separately**, each with and without the service factor, side by side. Apply a factor only to the part the person named, never a bearing factor to the shaft.
- **Vessel / bolts**: design pressure (relief setting), allowable stress and its source, **joint efficiency**, corrosion allowance, plate under-tolerance, **head shape**, cover or load area, bolt class and `proof_strength` from the standard, tightening, joint stiffness ratio `C`, endurance limit `Se`, load swing.
- **Drives**: duty cycle including dwell and return stroke.

## 2. Tool choice

| Question | Tool |
|---|---|
| Shaft static and fatigue (Goodman, Soderberg, Gerber, ASME), twist, critical speed | `machine_shaft` (one section per call) |
| Gear forces Wt, Wr, Wa, helical geometry; shaft reactions and moments of one gear on two supports | `machine_gear` (`helix_angle`, `support_span`) |
| Lewis bending and Hertz contact (needs both moduli and Poisson ratios) | `machine_gear` (stresses spur only) |
| Key shear and crushing, spline capacity | `machine_key` |
| Bearing L10 life | `mech_bearing_life` |
| Bolt preload, torque, proof utilization, preload fatigue | `mech_bolt_check` |
| Cylinder or sphere wall thickness | `machine_pressure_vessel` |
| Weld group, belt, spring, beam | `machine_weld`, `machine_belt`, `mech_spring_compression`, `mech_beam_bending` |

## 3. Shaft with a helical gear (example: 600 N*m on the wheel shaft)

1. `machine_gear teeth_1=58 teeth_2=19 face_width="60 mm" module="3 mm" helix_angle="12 deg" torque="600 N*m" support_span="260 mm" gear_position="100 mm" axial_direction="toward_B"`. It gives **`d = z mn / cos(beta)`** = 177.89 mm, Wt 6745.8, Wr 2510.1 (`Wt tan(an)/cos(b)`), Wa 1433.9 N, the couple `Wa r` 127.5 N*m, radial-plane moments 105.4 (left of the gear) and 233.0 (right) N*m, tangential 415.1, resultants 428.3 and 476.0. **Ask the direction and run that case**; run both only when unknown and report the worse. Never drop the couple (7 % low here). Positions are bearing load centres; an overhung gear is outside the tool (hand method).
2. `machine_shaft outer_diameter="45 mm" alternating_bending="476.0 N*m" mean_torque="600 N*m" ultimate_strength="800 MPa" yield_strength="550 MPa" kf=1.9 kfs=1.5 surface_finish="machined" reliability=99` gives endurance limit 206.1 MPa, Goodman 1.668. The tool applies the Kf you give; get `Kt` and `q` first (skill `eng-fatigue-check`). With only fatigue loads the static block uses `|mean| + alternating` (warned); `kt`, `kts` multiply the static stresses: keep them 1 for a ductile static check. **Name the section you check** (the smaller side of a shoulder) and show both sides; judge n by the person's criterion (Goodman unless told), the others as information.
3. Bearing: `mech_bearing_life` needs `P = X Fr + Y Fa` with `e, X, Y` from the person's catalogue; a service factor multiplies `P`, never `C`; only the locating bearing takes `Fa`. `dynamic_load_rating="28.1 kN" equivalent_load="4836 N" speed="315 rpm" bearing_type="ball"` gives L10h 10380 h.
4. Key: `machine_key joint_type="key" length="56 mm" torque="600 N*m" shaft_diameter="45 mm" width="14 mm" height="9 mm" yield_strength="450 MPa" design_factor=2` gives minimum lengths 14.67 (shear) and 26.34 mm (crushing). The strengths are material strengths; **the lengths are at the `design_factor` you pass** (1 = none, the tool warns): pass the person's factor, never claim the tool applied it unasked. The key size follows the diameter (key table).

## 4. Vessels, bolts, gears (verified examples)

- `machine_pressure_vessel geometry="cylinder" inner_radius="400 mm" internal_pressure="2.2 MPa" model="thin" allowable_stress="150 MPa" joint_efficiency=0.7 corrosion_allowance="2 mm"` gives 8.381 mm thin, 8.471 mm Lame, `nominal_thickness_lame` 10.47 mm (efficiency multiplies the allowable, the allowance adds to the wall). **`geometry="sphere"` is a true hemisphere only**; a 2:1 or torispherical end is outside the toolkit ("hand method, not tool-checked"). **Hydrotest**: new wall minus under-tolerance, no corrosion allowance, against the code's test allowable (hand method, labelled).
- `mech_bolt_check diameter="10 mm" property_class="8.8" preload="25.2 kN" proof_strength="580 MPa" external_load_max="3.4 kN" joint_stiffness_ratio=0.3 endurance_limit="120 MPa"` gives torque 50.4 N*m, `bolt_alternating_stress` 8.79, `bolt_mean_stress` 443.4 MPa, **Goodman `fatigue_safety_factor` 5.42** (`mean_method="gerber"` for Gerber), separation load 36.0 kN. The preload is a fixed mean: never use plain `Se/sa` or `fatigue_sn` correction for a bolt. **`C` and `Se` are never defaulted: ask them**; a bolt `Se` the person states already includes the thread notch (no Kf). If the joint separates, the tool gives no factor: say so.
- `machine_weld`: `load_x`, `load_y` is where the force acts; hand check the throat 0.707 x leg.

## 5. Limits and report

Outside the toolkit: any standard rating, bearing a1 or a_ISO life, joint stiffness calculation, nozzle openings, creep, shock factors, lubrication, thermal growth. Report as in `eng-toolkit`: result, inputs and the person's factors, hand check (labelled "independent hand check"), limits.
