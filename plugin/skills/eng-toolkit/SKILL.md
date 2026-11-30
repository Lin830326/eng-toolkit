---
name: eng-toolkit
description: Load before any eng-toolkit tool (mcp__eng-toolkit__*) and for any engineering calculation, simulation or CAD question (structures, machines, fluids, heat, control, signals, circuits, PCB, STEP, tolerances). Unit rules, ask-first, routing to the workflow skills.
---

# eng-toolkit: how to use the engineering tools

The `eng-toolkit` MCP server provides deterministic, unit-aware tools (`mcp__eng-toolkit__<domain>_<tool>`). If it is not connected, say so, give the command from `/eng-toolkit-setup`, guess nothing. The hard rules (units, ask first, arithmetic, skills, PNG, result fields, refusals, premises, verdicts, factors, language) are in the server instructions; this skill holds the lists behind them. Before the first call also load the matching workflow skill from the routing list at the end. A deciding number comes from a tool call (name tool and field); unit scaling and sums of tool outputs are **"my arithmetic"**; a datasheet or standard-table value is **"from memory, not a tool result"**.

## Ask first (hard rule)

If an input that decides the answer is missing, ask BEFORE calculating, in one short list; no verdict ("no fan needed", "shaft OK") and no provisional numbers until it is known. Ask only what cannot be inferred (restate the model you infer and run it), only from the matching list below; never say the person gave an input he did not. Never invent a pump curve, datasheet value, material grade, load, limit temperature, factor or allowable, nor a code or safety factor the person did not give. A service factor, reliability, design factor and limit temperature are numbers to ASK ("light shock" is not one); where it matters ask "does it multiply only the bearing loads, or the shaft too?". Never apply a factor given for one purpose (bearings) to another (shaft). Lists:

- **Shaft, bearing, key, gear**: material grade, reliability, design and service factors, load positions, directions (belt against tooth force), diameters each side of every shoulder.
- **Pressure vessel, bolts**: design (not working) pressure, allowable, joint efficiency, corrosion allowance, end shape, loaded area.
- **Thermal**: temperature limit, datasheet Rjc and interface resistance, conditions behind a catalogue Rth.
- **Electronics**: amplifier: source impedance, coupling/bypass capacitors, load; converter: Vin range, part data.
- **CNC review**: shop limits and the milling spindle axis (default +z, with a warning).
- **Part build** (`geometry_make_part`): hole positions and their datum, thickness, bend and fillet radii, rib size and position, material. Ask before building; a placeholder is marked as one and gets no mass.
- **Control loop**: load inertia or plant data, units of output and feedback, current limit, step size, loop rate and delay, rise time 10-90 % or 63 %.
- **Fits, stack-ups**: where each spacer sits, whether it is selected at assembly, operating temperature, the ring tolerance of a bearing seat.

## Premises, verdicts, limits

- A simplification that changes the physics (wind on a sloped roof given as vertical forces; "no cutting force" for a table that still holds a load) is not followed silently: say what it changes, check it against the workflow skill's rule, run the correct case, show both if the person insists.
- The verdict follows your own checklist: if every checked row passes, say pass first, open points as caveats. A question for a vendor or fab is a caveat, never a blocker you invent. Say which loads and checks a pass includes and leaves out.
- Say you tried something only when a tool call shows it.
- Where no tool applies (nozzle reinforcement, spreading resistance, preloaded-bolt fatigue, code checks), say "outside the toolkit", give the standard method once, labelled **"hand method, not tool-checked"**.

## Rules for every call

1. **Every physical input is a string with a unit**: `"100 mm"`, `"0 N"` (zero too). Pure coefficients (n, nu, Cd, counts) are plain numbers.
2. **Temperature differences use `K`** (or `delta_degC`); `degC` is absolute.
3. **Record lists** (`nodes`, `loads`, ...) are strict text: records split by `;` or newline, fields by `,`, units on every physical field. A refused record is quoted back with the grammar and an example: copy it.
4. **Read the whole result**: `values`, `data`, `warnings`, `artifacts`, `error`. Read `error.message` and `error.details.param`, fix the input, retry once; if still refused, tell the user why.
5. **Read the tool's self-reporting before saying "passed"**: `data.measurements` (`bends: 0` or `smallest_wall_mm` null: that rule did not run), checks not performed, `limits[].source` (`caller` = YOUR assumption, `default` = rule of thumb), lower bounds (`at_kicad_limit`), warnings.
6. **Unreviewed**: never call a result approved, certified or code-compliant. **Sanity-check** against a hand formula or second route (labelled); state `data.assumptions` and yours.
7. Reply in the user's language and script (Traditional vs Simplified Chinese), four significant figures with units, the asked case first.
8. **Charts**: `plot_xy` / `plot_panels` / `plot_bar` only (inline `series` for several results). They write the PNG by default (`format="both"`): give `data.png_path` and describe it in words. Never hand-write SVG, ASCII or plotting code; without a picture, give a table.

## Tool map (`toolkit_list_tools` lists all)

External programs (`toolkit_doctor`): ngspice (`spice_*`), Yosys (`digital_*`), KiCad (`pcb_*`), Gmsh and CalculiX (`fem_*`). `optimize` formulas are plain numbers.

## Workflows (pick by this routing list)

- Beams, frames, trusses, columns, plates: **eng-structural-check**.
- Manufacturability of a STEP/IGES/BREP part: **eng-dfm-review**.
- Fatigue, rainflow, notch, strain-life, cracks: **eng-fatigue-check**.
- Motor and gearbox sizing, converters, transformers, faults: **eng-motor-drive-sizing**.
- Minimising, linear programs, equations, fits, uncertainty, DOE: **eng-optimize**.
- A chart to SEE: **eng-plot-results**. Coloured 3D model of a part, DFM findings or an FEM result: **eng-3d-view**.
- Fan or heatsink, junction temperature, fins, radiation, exchanger: **eng-thermal-check**.
- PI/PID loop, margins, discretising: **eng-control-tuning**.
- Sampled record, spectrum, aliasing, filters: **eng-signal-analysis**.
- Pump and system curve, pipe losses, open channel, water hammer: **eng-flow-network**.
- Drawing of a STEP part (A4 to A0), reading DXF/PDF: **eng-drawing** FIRST.
- KiCad board ready for fab (DRC/ERC, gerbers): **eng-pcb-review**.
- Analog circuit with ngspice: **eng-circuit-sim**.
- Verilog lint, gate counts, equivalence: **eng-digital-synthesis**.
- Shafts, keys, bearings, gears, bolts, springs, welds, belts, pressure vessels: **eng-machine-design**.
- ISO 286 fits, tolerance stack-ups, true position, form error: **eng-tolerancing**.
- Anything else: pick the domain, read the tool description, follow the rules above.

## Report format

Result with units; inputs and assumptions (yours, the tool's, from memory); checks (sanity, warnings); limits ("Unreviewed textbook estimate; not a design-code check" plus validity).
