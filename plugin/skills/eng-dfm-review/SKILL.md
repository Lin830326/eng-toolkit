---
name: eng-dfm-review
description: Use FIRST for "can a shop machine or bend this STEP part", weight and size of a part, thin walls, tool access, bend radius, hole near an edge, "mark the problem faces" (geometry_measure, geometry_check_dfm). Shop limits, exact vs heuristic findings.
---

# DFM review workflow (eng-toolkit)

Load the `eng-toolkit` skill too for the unit rules and report format. The DFM rules are the toolkit's own **rules of thumb, not a standard**: say so.

## 1. Scope and inputs

- The file must be a **closed solid** in `.step .stp .iges .igs .brep` (millimetres). Meshes (`.stl`) and surface-only files are refused; ask for a STEP export.
- The process must be `cnc_milling` or `sheet_metal`. Turning, injection molding, casting and additive are **not supported**: say so; general guidance is allowed, marked not tool-checked.
- **Ask for the shop's limits** (or its capability sheet) before judging; a limit you pick yourself is YOUR assumption, never "the tool's rule" or "the shop's rule". Findings depend on them: for milling `tool_radius`, `min_wall`, `min_hole_diameter`, `max_hole_depth_ratio`, spindle axis `tool_axis`; for sheet metal `max_thickness`, `min_bend_radius_ratio`, `min_hole_edge_ratio`. **`tool_radius` is the RADIUS of the smallest end mill, half its diameter**: a 10 mm cutter is `"5 mm"`. A "3 mm end mill" is a diameter: write `"1.5 mm"` and say so; ask only if the person says radius. Limits are JSON with units, e.g. `{"min_wall": "1.5 mm", "tool_radius": "3 mm"}`.

## 2. Measure first

Call `geometry_measure` with no queries: volume, surface area, bounding box, face inventory by kind, hole list (diameter, depth, through/blind). Confirm size and hole count. Pass `density` (e.g. `"2700 kg/m^3"`) for mass. Face ids `F<n>` and hole ids `H<n>` belong to that file: `thickness P(10 mm, 0 mm, 5 mm) +z`, `diameter H2`, `distance F3 H1`.

## 3. Run the checks

**Ask in plain words which end of the bar the shop cuts from (along the length, or from the side: the spindle axis) before `geometry_check_dfm`, or pass `tool_axis="all"`: the corner verdict depends on the axis.** Say in the answer which axis you used and the counts per axis (`data.axis_summary`, the warning "verdict depends on the setup axis"); an axis you picked yourself is "assumed". Without `tool_axis` the tool uses +z and warns "tool_axis defaulted to +z" (`data.tool_axis_defaulted`). It takes `process`, `tool_axis` (`+x -x +y -y +z -z`, or `all`: only the axis with the fewest errors is listed, so 0 errors holds for that axis alone; `geometry_view` paints that axis too: redraw with the shop's axis), `limits`, `max_findings`. On `geometry.time_budget_exceeded` raise `max_seconds` (up to 600) once; if it expires again, say the check was not completed.

## 4. Read the findings correctly

- `limits[].source` says `default` (toolkit rule of thumb) or `caller` (what you passed: your assumption): report which.
- Each finding has rule id, **severity** (`error` an exact rule is violated, must be fixed or justified; `warn` a heuristic rule, review it; `info` advisory), measured value and limit, face/edge ids, a point in model coordinates, and **exact vs heuristic**. Heuristic findings are never `error` (two sheet exceptions). Say "possible" for heuristic, "measured" for exact.
- **Read `data.measurements` before saying a rule passed**: `bends: 0` on a bent part, `smallest_wall_mm` null, `holes_checked_against_edges: 0` mean that rule was not exercised: say "not checked", not "passed". **`errors 0 / warnings 0` does not mean the bends were checked**: `bends` 0 on a bent part means the bend rule did not run (see Sheet metal): fix the model and rerun. Always repeat the **checks NOT performed**.
- **Milling**: concave edges turning by less than `near_tangent_deg` (default 5) are near-tangent kinks, counted in `near_tangent_edges_skipped`, not reported. A corner where the tool leaves less than `min_uncut_depth` (default 0.1 mm, a heuristic) is `info`: a hair of material, say so (`details.uncut_depth_mm`). Give the shop both numbers: sharp corners in all, and how many are `info` (they can stay). **A radius you recommend must be one the tool shows fits**: read `data.recommended_tool_radius` (`corner_radius_range`: at least the tool radius, at most half the narrowest slot) and `max_fitting_radius_mm` of the finding; a fillet above half the slot does not fit. If every finding is an edge parallel to one axis the part is a constant-section profile: name extrusion, wire EDM or milling from the side as options. Walls on tapered faces are found by about 12 normal rays per face: a thin spot between rays can be missed. A warning appears when `2 x tool_radius` exceeds `narrowest_slot_mm`.
- **Sheet metal**: a bend counts only when its inner and outer cylinders share one axis within 0.005 mm (up to 0.05 mm with a `sheet.bend_tolerance` warn). A looser pair is not a bend: its faces are in `unrecognised_bend_faces`, a `sheet.bend_unrecognised` warn says "bend-like faces not evaluated", no radius was checked there: make the arcs concentric and rerun (arcs through `via` points with rounded coordinates are not: build bends with `radius` + `turn`). Cylinder pairs of one bend are one finding; a sharp bend is a heuristic `warn`; ribs, gussets and T-joints are one `sheet.joint` info finding, not bend errors.
- **Thickness query** from a point inside the material returns the wall around it (`start: inside`): read `start` before quoting.
- Verify important findings with `geometry_measure` at the reported point. 

## 5. Recommend, do not overreach

For each issue propose a concrete change with a number (e.g. "move the hole 4 mm further from the edge"). Do not claim the part is "manufacturable" or "DFM approved": say which rules passed under which limits. Stock size = bounding box + allowance per side; say whether pins or bosses that stick out are cut from the bar or fitted later, and end with one final size. Fitted pins or screws in the STEP: `geometry_make_part` `import` with `solid="largest"` first.

## 6. Optional follow-ups

`geometry_view` with `color_by="dfm"` (same process, tool axis and limits) writes a PNG (shown in the reply; give its path) and a GLB coloured by the worst finding (red error, orange warning, blue info), a ring `D<n>` at each finding, `focus="worst"` for a close-up; see `eng-3d-view`. A colour is a flag from a rule of thumb, not a verdict; grey faces were not shown to be fine. For only the confirmed problems use `color_by="highlight"` with named groups, e.g. `highlight="corners: F5,F12; thin wall: F3-F4"` (one colour per group, optional `focus`), and say what each colour means; never script a GLB recolour. `drawing_make_views` makes a sheet for the shop; `geometry_make_part` builds a modified candidate (re-run the same checks, same limits).

## 7. Report

As in `eng-toolkit`. Result: counts by severity, counts per axis, top findings with location. Inputs: file, process, axis, limits (default or user-given). Checks: measured, cross-verified, not performed. Limits: rules of thumb, not a standard; geometry only (no material, tolerance, finish, tooling, cost).
