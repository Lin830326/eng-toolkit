---
name: eng-structural-check
description: Use FIRST for "is this beam, truss, frame, column, pipe or plate strong enough", deflection, buckling, natural frequency, member forces under snow or wind (structures_*, structures3d_*, mech_beam_bending), stress in a FEM part. Model choice, loads on slopes, supports, hand checks.
---

# Structural check workflow (eng-toolkit)

Load `eng-toolkit` too. Unreviewed: linear elastic, small displacement, no P-delta, no design-code check.

## 1. Pin down the problem (ask if it changes the answer)

Geometry, material (E, nu, yield or allowable, density for vibration), supports, loads (type, size, direction, where), and the **criterion**: allowable stress or safety factor, deflection limit (never assume L/360 or a code limit), buckling load factor, or a frequency to avoid. **If the member layout, the load values, the material or the criterion are missing, ask before the first calculation**; never add code load factors; no first pass with handbook values (a recalled E is labelled "from memory, not a tool result"). **For a compression bar ask which safety factor against Euler the person applies before printing a utilisation** (`N / (Pcr / SF)`); if unknown, give `N / Pcr` and the factor, with no pass or fail word.

**When the person's description of a load conflicts with the physics** (wind or snow on a sloped roof "acts vertically"), say so, show the reactions of both versions (vertical only, normal to the surface) and ask which is meant. Never follow it silently; never report a pass from the vertical version. A load hanging from the top of a column that stands on its base is compression.

## 2. Choose the model

| Problem | Tool |
|---|---|
| Single span, one point or uniform load, simply supported or cantilever | `mech_beam_bending` |
| Several spans, frames, hinges, springs, mixed loads, settlement | `structures_frame` (2D) |
| Pin-jointed bars (loads only at joints) | `structures_truss` (2D or 3D) |
| 3D skeleton, torsion, biaxial bending | `structures3d_static` |
| Section properties from dimensions or an outline | `structures_section` first |
| Stress state, principal stresses, von Mises | `structures_stress` |
| Slender compression member | `structures_column` (Euler / Johnson / secant); frames: `structures3d_buckling` |
| Natural frequencies | `structures_modal` (2D) or `structures3d_modal`; both need `density` or `mass_per_length` |
| Plates; beam on elastic foundation | `structures3d_plate`, `structures3d_plate_stability`; `structures3d_foundation` |
| Stress or deflection in a solid part, with a picture | `fem_static`, `fem_view`: load `eng-3d-view` first (Z up, convergence, hand-over) |
| Shafts, gears, welds, vessels, belts, keys | `machine_*` tools |

## 3. Build the inputs carefully

- **Section first.** From dimensions, call `structures_section`: `area`, `Ix`, `Sx_top`/`Sx_bottom`, SI. There is **no catalogue** (IPE, HEA, HEB): a rolled I from dimensions has no root radius (a few percent too flexible); ask for the catalogue A, I, W or label it idealised. **Angle**: `shape=angle` (`width`, `height`, `thickness`, optional `root_radius`, `toe_radius`) gives `principal_I2`; a single-angle strut buckles about it (`r_min = sqrt(I2/A)`), never about Ix.
- **Records** (a refused record is quoted back with its grammar and an example; copy it):
  - `structures_frame`: nodes `id,x,y`; members `id,i,j,E,A,I[,release]` (`none|start|end|both` = pin); supports `node,fixed|pinned|roller_x|roller_y|spring` (`roller_x` restrains x only; `c,spring,kx,ky,krot`); loads `node,Fx,Fy,Mz`; member loads `member,uniform,local|global,qx,qy` or `member,point,local|global,x,Px,Py`.
  - `structures_truss`: nodes `id,x,y[,z]` (`dimension=3`); members `id,i,j,E,A[,I]`; supports `node,xy`; `member_pressure` (2D) `member,value,normal|vertical|horizontal,+|-`.
  - `structures3d_*`: members `id,i,j,E,G,A,Iy,Iz,J`; `Iz` governs displacement along local y, `Iy` along local z: give `orientations` (`e,vector,0,0,1`) for the weak axis.
- **Signs**: x right, y up, counterclockwise moments positive, so a downward load has a **negative** `Fy`/`qy`. Tension is positive.
- **Pressure normal to a sloped surface** (wind, snow-on-slope): both Fx and Fy at every joint (F = p x tributary length x bay spacing; Fx = F sin(slope), Fy = F cos(slope)), or `member_pressure` (`ab,3 kN/m,normal,-`: value = p x spacing per member length; `-` presses onto a roof rising to the right). Dropping the horizontal parts can flip fail to pass. **Load the eave and support joints too (half a panel).** Compare `data.applied_total_fx/fy` and `loaded_nodes` with your hand totals (reactions cannot show a missing load). A "No horizontal load" warning means Fx is missing or the load is truly vertical: ask.
- Self-weight is never included: add it as a member load unless the person says it is included.
- Name members by end coordinates, not node ids. A rigid lateral support is `pinned` (or `roller_x`), not clamped.

## 4. Run, then verify

1. Read `warnings`, `data.stability`, `data.conditioning` and the equilibrium residual (about 1e-9 of the loads).
2. **Hand check** one number (label it): `P L^3/(3 E I)`, `5 w L^4/(384 E I)`, `w L^2/8`, `P L/(E A)`, `M c / I`. A mismatch above ~1 % means wrong input (units, sign, axis); above 20 %, recheck the lever arm before showing it.
3. **Convergence** for modal and buckling: rerun with larger `elements_per_member` (4 -> 10); a change above ~1 % means not converged. A stress in a solid: `fem_static` with `probe='point(x mm, y mm, z mm)'` at two element sizes (supports and sharp corners never converge).
4. Refusals (`ill-conditioned`, `mechanism`, `out of range`, `t/a < 0.1`) are results: say what is missing, fix the model.
5. Quote `structures_frame`'s `values.max_member_deflection`, not `maximum_nodal_displacement`. `structures_modal` returns every frequency in `values` (`frequency_mode_<k>`; `first_frequency` is only the first), effective masses in `data.modes`.
6. A secant (eccentric column) load is a first-yield load: criterion first, secant as one extra line.

## 5. Evaluate and report

`sigma = M / S + N / A` (`structures_stress` for combined states); utilization = demand / allowable; safety factor against yield `Sy / sigma_vm`; buckling load factor `lambda < 1` buckles first; resonance only against frequencies the user supplies.

Answer a yes/no question in the first sentence, ("is wind worse than snow": yes or no first). Report as in `eng-toolkit`: model, supports, loads, signs; hand check, convergence, warnings; limits. Give the reactions of the governing case; for uplift say the hold-down force and direction at each support. Recommend a changed section only after the tool re-ran it; otherwise say untested. A factor within 5 % of the required one is marginal: list the assumptions. Station CSVs are N, N*m, m: chart kN*m and mm with `y_factor=1e-3`, `x_factor=1000` on the CSV (never retype it), unit in the title; give `data.png_path` (eng-plot-results); a chart title says what the numbers show (largest force), not the design conclusion; draw a deflection limit as `hlines`. Say so when utilization is above ~0.8.
