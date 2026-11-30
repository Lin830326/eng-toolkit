---
name: eng-thermal-check
description: Use FIRST for "fan or heatsink for a transistor, regulator or chip", junction temperature, a box wall as the heatsink, warm-up curve of a hot part, insulated pipe or wall loss, fins, radiation, exchanger duty (thermal_* tools). Catalogue Rth trap, junction limit, pad vs paste, emissivity.
---

# Thermal check workflow (eng-toolkit)

Load `eng-toolkit` too. Unreviewed estimates: constant properties, scatter 10-25 %. Numbers that decide a verdict come from a tool call; hand scaling is labelled "my arithmetic". If a tool does the step, use the tool.

## 1. Pin down the problem (ask BEFORE any verdict)

Heat (W); ambient (air at the part, not room air); every resistance in the path (Rjc, interface pad or paste, heatsink or wall); **the surface finish** (bare, painted, anodised: it sets emissivity); orientation, enclosure, fan data; heatsink geometry (fin gap, height, flow length) and mass.

- **Junction limit.** A limit given as the datasheet maximum is not a company rule. Ask whether the company sets its own, and state both verdicts (datasheet limit and company limit) until it answers.
- **Catalogue Rth** holds only at the temperature rise it is quoted at (footnote, often 50 to 80 K). If the rise is not stated, ask for the footnote or the Rth-versus-rise curve; if nobody knows, say the figure is optimistic at a lower rise.
- Never write "no fan needed" before the limit, Rjc, the interface and the catalogue conditions are confirmed.

## 2. Choose the tool

| Question | Tool |
|---|---|
| Layers in series (wall, pipe plus insulation), heat loss | `thermal_conduction` |
| h of a surface (pipe, plate, cylinder, sphere, natural plate) | `thermal_convection` `correlation` |
| h of a finned heatsink, natural convection | `natural_channel` (`fin_gap`, `fin_height`) |
| h of a top or bottom face | `natural_horizontal_plate` (`length`, `plate_width`, `facing`) |
| Wall temperature when convection AND radiation carry a power | `thermal_convection` `solve_surface_temperature` |
| Straight or pin fin, array of fins with a given h | `thermal_fin` |
| Radiation between surfaces, body in enclosure | `thermal_radiation` |
| Exchanger duty, outlet temperatures, UA, NTU | `thermal_exchanger` |
| Time to a temperature; warm-up CURVE with a heat source | `thermal_transient` `lumped`, `heat_input`, `times` or `t_end` + `points` |
| Pump head, flow, pressure drop | skill `eng-flow-network` |

## 3. Build the inputs

- Fluid properties are inputs (no tables): air at 60 degC `conductivity 0.0285 W/(m*K)`, `density 1.05 kg/m^3`, `dynamic_viscosity 1.95e-5 Pa*s`, `specific_heat 1007 J/(kg*K)`. Use the film temperature (`property_temperature` names where you took them; the solve mode warns at 10 K).
- Absolute temperatures `"80 degC"`; emissivities plain numbers; fins facing each other radiate far less than their full area.
- `natural_channel`: `length` is the distance the air flows along (upright sink: base height, NOT fin height). It returns h per wetted surface. **Every natural result is convection only** and warns so: pass `emissivity` for a radiation hint, or add `thermal_radiation`.

## 4. Recipe: power part on a heatsink (example inputs: 7 W, 35 degC air, Rjc 2.2 K/W, pad 1.0 K/W, catalogue 4.0 K/W at a 70 K rise, fins 75 mm long, 20 mm high, 6.6 mm gap, 85 g, Tj rule 88 degC)

1. Series chain `Tj = Ta + P (Rjc + Rcs + Rsa)`.
2. Scale the catalogue Rsa with the channel model, using the RATIO: `Rsa = 4.0 x h(quoted surface temperature) / h(real surface temperature)`. `natural_channel` `length "75 mm"` `fin_gap "6.6 mm"` `fin_height "20 mm"` gives h = 7.383 at the quoted 105 degC and 5.695 at 71.4 degC. Iterate (surface = 35 + 7 Rsa) to 71.4 degC, Rsa = 5.19 K/W (my arithmetic).
3. Naive `35 + 7 (2.2 + 1.0 + 4.0) = 85.4 degC` passes 88; corrected `35 + 7 (2.2 + 1.0 + 5.19) = 93.7 degC` fails: **a fan or a bigger sink is needed**. The isolated plate (Rsa 4.80, 91.0 degC) overstates h at this gap.
4. A fan decision needs the vendor Rth-versus-airflow curve: ask for it.
5. Cross-check `thermal_fin` (7 fins 20 x 1.5 x 75 mm, h 5.69, base 71.4 degC): 5.19 W, convection only; the catalogue figure also holds radiation.
6. **Silicone pad or paste.** A silicone pad is usually the electrical insulation. Do not suggest paste without an insulation plan (isolation voltage, an isolated sink); offer a thinner or better isolator.

## 5. Enclosure or bare wall as the heatsink

A wall loses heat by convection AND radiation. Bare aluminium has emissivity about 0.1, paint or anodising about 0.85 to 0.9 (from memory, typical: check the surface), so a bare wall radiates almost nothing. Ask the finish before a verdict.

1. `Tj = Ts + P (Rjc + Rcs)`, `Ts` the wall temperature.
2. `thermal_convection solve_surface_temperature true`, `power`, `ambient_temperature`, `emissivity`, `faces` (`vertical, <height>, <area>; up, <l> x <w>`; the face on a bench is left out) and air properties at the film temperature. It returns the wall temperature, both shares, h_conv, h_rad and `power_residual`.
3. Example: 25 W, 30 degC air, a 180 x 120 x 50 mm box on a bench (`vertical, 50 mm, 0.03 m^2; up, 180 mm x 120 mm`). Bare (0.1) wall 85.4 degC, 91 % convection; painted (0.9) 65.0 degC, 51 % convection (air properties at 58 and 48 degC). With Rjc + Rcs = 1.1 K/W Tj is 112.9 versus 92.5 degC.
4. Cheapest fix first: finish (paint), then area, then a fan. A thin wall adds a few K at the source (not modelled).
5. Mark hand-estimated bars "(est.)" in a chart.

## 6. Warm-up curve of the junction

`thermal_transient model lumped heat_input "7 W"`, initial and ambient `"35 degC"`, aluminium, `volume "3.148e-5 m^3"`, `surface_area "0.05 m^2"`, `h "3.854 W/(m^2*K)"` (= 1/(Rsa A), my arithmetic), `times "0 s; 100 s; 200 s; 400 s; 800 s; 1200 s; 2400 s"` returns the SINK: `final_temperature` 71.33 degC, `time_constant` 397 s and `temperature_vs_time.csv` (`time_s,temperature_degC`). `t_end` with `points` gives a dense table.

There is **no two-lump (junction plus sink) model**. The die and pad hold almost no heat: the junction follows the sink and **jumps by `P (Rjc + Rcs)` at once**: `junction = sink + P (Rjc + Rcs)` = `Tsink(t) + 7 x 3.2 = Tsink(t) + 22.4 K` (add it by hand, "my arithmetic").

- **Check before plotting:** Tj at t = 0+ equals `Ta + P (Rjc + Rcs)` = 57.4 degC; the final Tj equals step 4.3 (71.33 + 22.4 = 93.7 degC). A curve that starts at ambient is wrong.
- Plot with `plot_xy` (inline series, `hlines="88,Tj rule"`, give `data.png_path`).

## 7. Other jobs

Insulated pipe: `thermal_conduction cylinder` with `h_outer` (read the critical-radius warning). Exchanger: both mass flows and cp.

## 8. Verify and report

Hand check (labelled): series resistances, `Q = m cp dT`, `tau = rho V cp / (h A)`. Report Tj, Rsa or Ts, margin to the limit (both limits if unconfirmed), fan yes/no; inputs (limit source, quoted rise, finish, pad); checks; limits.

## 9. Outside the toolkit

Fan curves, air inside a closed box, PCB spreading, thermal vias, a two-lump junction model, Rds(on) rising with Tj, phase change, 2D/3D conduction.
