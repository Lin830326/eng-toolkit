---
name: eng-3d-view
description: Use FIRST for "build this part and show me", "colour the problem faces", "stress picture" or "how much does it deflect" of a bracket or STEP part (geometry_make_part, geometry_view, fem_static, fem_view) - PNG plus coloured GLB.
---

# 3D view workflow (eng-toolkit)

Load `eng-toolkit` too. A picture presents numbers, it is not a result; everything is unreviewed. Most people cannot open a GLB, so `geometry_make_part`, `geometry_view` and `fem_view` write a **PNG picture** (`preview`), shown in the reply. Give its path too; never draw a picture with a script.

## 1. Pin down the problem

What must the user SEE: the shape, face kinds, where manufacturability rules complain, a named face group, or where a loaded part is stressed or moves? **Ask before building:** bend radius, hole positions and their datum, rib size and position, material; or build a marked placeholder and give no mass. For FEM, if E, nu, yield, supports or loads are missing, ask BEFORE the first `fem_static` (no first pass with handbook values), and load `eng-structural-check` too.

## 2. Choose the tool

| Goal | Tool |
|---|---|
| Part from a description (volume, area, mass, GLB, PNG) | `geometry_make_part` (`formats="glb"`, `density`; draws an isometric PNG itself), then `geometry_view` on its STEP for colours |
| Existing STEP/IGES/BREP as PNG and coloured GLB | `geometry_view`: `color_by` `face_kind`, `dfm`, `highlight` or `none` |
| Format conversion with a loss report | `geometry_convert` (`.stl` goes to `stl`/`glb` only) |
| Stress or displacement map (PNG with bar, GLB) | `fem_mesh` (optional) -> `fem_static` -> `fem_view` |

Colouring: `face_kind`; `dfm` after a `geometry_check_dfm` review with the same `process`, `tool_axis`, `limits` (`tool_radius` is a RADIUS); every finding gets a ring and a label `D<n>`; `highlight` for faces named by the user (ids `F<n>` as in `geometry_measure`, that file only): `"F3,F7"` is ONE colour; **named groups get one colour each**: `highlight="bends: F5,F12; holes: F3-F4; ribs: F14-F19"` (up to 8 groups, a face in one group only). **If the person names features (bends, holes, ribs), use highlight groups, one per name, from the first picture**; `face_kind` is for "show me the surfaces". `focus` adds a close-up of faces, a group name or a finding (`"D1"`, or `"worst"` for the highest-severity one). Never script a GLB recolour.

`preview`: `png` (`geometry_view` default: isometric plus front, top, right views; `fem_view`: one large view), `iso` (`geometry_make_part` default), `none`.

## 3. Geometry inputs

- **Build parts with Z up** (gravity along -z; sketch a bracket's leg on a plane that contains z, `"plane":"xz"`): every viewer shows Z up, so a part built along y lies on its side: on the warning "Z is up in the pictures", rebuild with Z up. Example: an angle bracket (t 5, width 50, height 70, arm 45 mm): `extrude` on `"plane":"xz"` of the L polygon `[[0,0],[A,0],[A,t],[t,t],[t,H],[0,H]]`, `distance` = width, then `fillet` `"|y & concave"` 5 mm: volume 27768 mm^3 (closed form 27500 + 268). **Look at the PNG: is the part upright?**
- `geometry_make_part(spec=<JSON string>)`: `{"params":{...},"features":[...]}`, unit strings, first feature a body, later `hole`, `fillet`, `pattern`. Check the volume by hand.
- `geometry_view`: closed solids only; `mesh_deflection` sets triangles and time.

## 4. Geometry refusals are answers

- Over 600,000 triangles: `input.out_of_range` at `/mesh_deflection` (`details.suggested_mesh_deflection_mm`). Open shell: `geometry.not_a_solid`. `.stl`: `input.unsupported_format`. Over 2500 faces with `dfm`: `input.too_large`. `geometry.time_budget_exceeded`: raise `max_seconds` once.

## 5. FEM chain

`geometry_make_part` STEP (one solid) -> `fem_mesh` (optional) -> `fem_static(model_path, element_size, youngs_modulus, poisson_ratio, supports, loads)` -> `fem_view(result_dir=<data.job_dir>, field=...)`. Needs Gmsh, CalculiX. **Not possible:** plasticity, contact, large displacement: say so; do not offer to run them with other inputs; the only substitute is a labelled hand estimate.

- Selectors are planes: supports `x = 0 mm` or `x = 0 mm : ux; point(0 mm, 5 mm, 0 mm) : uy`; loads `force (0 N, 0 N, -1 kN) on x = 100 mm` or `pressure 5 MPa on normal +z at z = 10 mm` (positive pushes in). A downward load has negative `Fz`.
- Refusals: `fem.not_constrained` (names the free motions), `fem.empty_selection`, `fem.overlapping_selection`, `input.too_large` (over 60,000 elements; the message names the finest size that passes).
- A fully fixed face stops the Poisson contraction (warned); for tension use `ux` plus point supports.
- **Convergence**: two or three sizes, each HALF the previous (4 -> 2 -> 1 mm), with the location of the maximum (`data.max_von_mises_at_mm`). If the element cap stops the halving, say the peak is not converged. Cantilever 100x10x10 mm, 1 kN (beam theory 1.905 mm): tip uz 1.894, 1.905, 1.906 mm at 10, 2.5, 1.25 mm; max von Mises keeps growing on the clamped edge. A maximum that moves or sits on a clamped face is a **singularity**: it grows with refinement; quote the stress at the feature you care about. `max_displacement` is a magnitude (`data.displacement_note`); the deflection is `values.max_displacement_ux/uy/uz`. Report every other component too.

## 6. Reading the colour map (`fem_view`)

- `field`: `von_mises` and `displacement` are magnitudes (sequential map); `ux uy uz s_xx ... principal_min` are signed (diverging, **light grey = 0**, blue negative, red positive). Signed ranges are symmetric. `range="0 MPa, 250 MPa"` clips (a warning counts them).
- `data.range` has `low`, `high`, unit; `values.field_min/field_max` are over surface nodes. `deformation_scale="auto"` draws the largest displacement at 5 % of the diagonal: state `deformation_factor` when above 1.

## 7. Hand it over (the PNG first)

1. **Give the PNG path first** (`artifacts[].path`; `data.preview.file`), then the GLB; **each path complete and absolute, never shortened with `...`**, and say in words where the file is. Look at the picture before describing it. If `data.preview.file` is null, say so and give the GLB.
2. **Describe it in words**: shape and size (`data.preview.model_size_mm`); which colour means what, how many faces (`data.preview.groups`), with ids; for FEM the field, unit, range, extremes with place, light grey = zero. The view looks from +x, -y, +z.
3. **Mention the GLB** once: same colours, face ids in its extras; `cad_show` (absolute path) opens it. Colour needs the GLB: STL and STEP carry none, never offer them as the coloured hand-over.
4. **Say what a colour means**: a `dfm` face was *flagged by a rule of thumb*, not a verdict, grey is not a checked face; a stress colour is a nodal value of a linear model, not a failure prediction.

## 8. Report

PNG path first, then GLB, numbers with units, the legend in words. Inputs: spec or file, mesh sizes, material, supports, loads. Checks: closed-form volume, beam-theory deflection, convergence, warnings. Limits: colours are a coding; DFM rules are rules of thumb; FEM is linear static, no yield or fatigue judgement.
