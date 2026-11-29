# geometry_view

`geometry_view` writes a solid 3D CAD file (`.step` `.stp` `.iges` `.igs` `.brep`, read in millimetres) as a **coloured GLB**
for web, AR and CAD viewers (the text-to-cad viewer among them), with colours that carry engineering meaning, and a
`view.json` table that links every face to its colour and to the DFM findings that name it. It is the fifth tool of the
`geometry` domain (5 of 6). Since the user-acceptance round it also writes a **PNG picture** of the same colours (below, "The PNG
preview"), because most people cannot open a GLB, and it can colour several named face groups at once ("Highlight groups").

`geometry_convert` already writes a plain, single-colour GLB. `geometry_view` keeps its conventions (metres, +Y up, the
`(x, y, z) mm -> (x, z, -y) / 1000 m` conversion, read-back of every reported number from the returned bytes, a loss report)
and adds per-face colours and face identity.

## Parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `model_path` | (required) | the solid model; `.stl` is refused (`input.unsupported_format`), as is anything that is not closed solids only (see "Closed solids only") |
| `color_by` | `face_kind` | `none`, `face_kind`, `dfm` or `highlight`; anything else is `input.invalid` at `/color_by` |
| `highlight` | `""` | `color_by="highlight"` only: face ids `F<n>` separated by commas or blanks (`F3,F7`, ranges `F14-F19`), or **named groups with a colour each**, `bends: F5,F12; holes: F3-F4; ribs: F14-F19` (see "Highlight groups"); required there, refused with any other `color_by` |
| `preview` | `png` | `png`: a PNG picture next to the GLB, isometric view plus small front, top and right views, legend and size in mm; `iso`: the isometric view only; `none`: the GLB alone; anything else is `input.invalid` at `/preview` (see "The PNG preview") |
| `inline_image` | `true` | the PNG also comes back as an MCP image block in the reply when it is at most 600 kB (`eng_toolkit/gateway/images.py`, see `docs/plot/design.md`, "PNG output"); `false`: the path only. The structured result is the same either way; a PNG above the limit is not attached and a warning says so |
| `process`, `tool_axis`, `limits` | `cnc_milling`, `""` (= `+z`), `""` | `color_by="dfm"` only, the same values and JSON semantics as `geometry_check_dfm` (`tool_axis` `all` colours the axis with the fewest errors, `data.tool_axis`; the "verdict depends on the setup axis" warning is the same); with another `color_by` they are validated and a warning says they were not used. An empty `tool_axis` is `+z` with the warning "tool_axis defaulted to +z: the shop's setup may differ" and `data.tool_axis_defaulted: true` (cnc_milling and `color_by="dfm"` only) |
| `focus` | `""` | a close-up panel in the PNG, framed on these faces: face ids `F3,F7` (ranges `F14-F19`), the name of a `highlight` group, with `color_by="dfm"` a finding `D2`, or `worst` (the finding to look at first, see "Close-up, rings and flagged share"); no panel when empty; a bad token is `input.invalid` at `/focus` (also `worst` with another `color_by`), a face the model lacks `geometry.unknown_entity` at `/focus`; with `preview="none"` a warning says no picture was made |
| `max_seconds` | 120 | wall-clock budget, 1 to 600 s, `dfm.Deadline` as in `geometry_check_dfm`, checked between steps (read, the triangle estimate, inventory, rules, before every face of the meshing, every edge, write); the faces are meshed one at a time, so the budget is honoured within one face's meshing time, but a running OpenCASCADE call (one face) cannot be interrupted. It applies to every `color_by`, not only `dfm`, because reading, the inventory and the meshing are OpenCASCADE calls too |
| `mesh_deflection` | `0.01 mm` | chord error, 0.001 mm to 100 mm (`geometry_convert`'s parser and range), angular limit 0.5 rad |
| `name` | `view` | stem of the GLB and name of its node: `[A-Za-z0-9_-]{1,64}`; empty = the input file's stem (`geometry_convert`'s rule) |
| `show_edges` | `true` | add the B-rep edges as one `GL_LINES` primitive; the PNG draws the same edges as thin dark lines |

Every refusal carries `details.param` as a JSON pointer (`/model_path`, `/highlight`, `/limits/min_wall`, ...): the tool
wraps its compute and rewrites the parameter names that the shared parsers report (`mesh_deflection` becomes
`/mesh_deflection`; `dfm.parse_limits` already reports `/limits` or `/limits/<key>`); a refusal about the file (not a solid, budget aside) points at `/model_path`, a time-budget refusal
at `/max_seconds`.

## Colours

`baseColorFactor` is linear RGB, so the sRGB colours below are converted with the sRGB transfer function; the legend keeps
both (`color` is sRGB hex, `base_color_factor` is what the material holds). Every material has `metallicFactor` 0.1,
`roughnessFactor` 0.8 and `doubleSided` false.

| `color_by` | Group | sRGB | Meaning |
| --- | --- | --- | --- |
| `none` | `neutral` | `#B4B8BE` | every face, no coding |
| `face_kind` | `plane` | `#56B4E9` | planar face |
| | `cylinder` | `#E69F00` | cylindrical face |
| | `cone` | `#009E73` | conical face |
| | `sphere` | `#CC79A7` | spherical face |
| | `torus` | `#F0E442` | toroidal face |
| | `bspline` | `#0072B2` | B-spline or Bezier surface |
| | `other` | `#7F7F7F` | any other surface (revolution, extrusion, offset) |
| `dfm` | `dfm_error` | `#D62728` | worst finding on the face has severity `error` |
| | `dfm_warn` | `#FF7F0E` | worst finding has severity `warn` |
| | `dfm_info` | `#1F77B4` | worst finding has severity `info` |
| | `neutral` | `#B4B8BE` | no finding names the face |
| `highlight` | `highlight` | `#E6007E` | a face listed in `highlight` |
| | `neutral` | `#B4B8BE` | not listed |
| `highlight`, named groups | the group's name | `#E6007E`, `#E69F00`, `#0072B2`, `#009E73`, `#F0E442`, `#D55E00`, `#56B4E9`, `#7B3FA0` in order of writing | the faces of that group; `neutral`: a face in no group |
| (all, `show_edges`) | `edges` | `#1A1A1A` | the B-rep edges as lines |

The face-kind colours are the Okabe-Ito palette (distinguishable with the common colour-vision deficiencies). `bspline` is
its own group because `geometry_measure` reports it as a kind; the six kinds named in the brief plus this one cover every
kind `geometry_measure` can report.

### DFM colouring

`color_by="dfm"` calls `dfm.parse_limits`, `dfm.run` and `dfm.Deadline` of `geometry_check_dfm` unchanged: no rule,
limit or severity lives in `view.py`. The rules run on the freshly read shape, before the view's own meshing, so they see
exactly what `geometry_check_dfm` sees (the access test samples a mesh of its own); the view's meshing then removes that
triangulation (`BRepTools.Clean`) and meshes at `mesh_deflection`, so the GLB is the same whatever `color_by` is.
Findings are ordered as `geometry_check_dfm` orders them (severity, then rule) and numbered `D1`, `D2`, ...: `D<n>` is
the n-th finding of `geometry_check_dfm` with the same inputs. Each face takes the colour of the worst severity among the
findings whose `face_ids` contain it. Colours follow **severity only**: severity and exactness are independent in
`geometry_check_dfm` (`sheet.thickness_uniform`, a sharp-corner `sheet.min_bend_radius` and a missing `sheet.thickness`
are errors from heuristic checks), so the legend says "error / warn / info finding" and each finding's `check`
(`exact` or `heuristic`) is in `data.findings_*` and in `view.json`.

Findings with no face are listed in `data.findings_not_coloured` and in `view.json` with `"coloured": false`, with a
warning. This happens: `cad_fixtures.probe_part()` checked as `sheet_metal` gives `sheet.thickness` as an error with no
face and no edge (no uniform sheet thickness found) (tested).

A finding may concern more faces than `geometry_check_dfm` lists: `sheet.thickness_uniform` lists the first 50 face ids
in its output and gives the full count in `details.faces_total`. The DFM code keeps the complete list on the in-process
finding (`Finding.full_face_ids`, read through `dfm.all_face_ids`); it is never written into a tool result, so
`geometry_check_dfm`'s output (and its `inputs_hash`) is unchanged. The view colours **every** face of a finding from that
complete list, and `face_ids` in `data.findings_*` and `view.json` is the complete list (its first 50 are the ids
`geometry_check_dfm` lists; `faces_listed_by_geometry_check_dfm` says how many it lists). `faces_named` (faces in the
complete list), `faces_total` and `faces_not_coloured` (faces of the finding that could not be coloured: an id with no such
face in the model, or a total larger than the list) disclose what is left; `data.findings_partly_coloured` lists the
findings with `faces_not_coloured > 0` and a warning names each one. No rule produces such a finding now, so the list is
empty in practice. Example (tested, `tests/test_geometry_gaps.py`): a 200 x 200 x 2 mm plate with an 8 x 8 grid of
3 x 3 x 1 mm bosses as sheet metal: 320 faces off the sheet thickness, all 320 red (before this fix: 50 red, 270 neutral
and disclosed); `geometry_check_dfm` still lists 50 ids and `faces_total` 320.

`highlighted_face_count` is the number of faces singled out by the colouring: the faces named by at least one finding
(`dfm`), the listed faces (`highlight`), 0 for `none` and `face_kind`.

## The GLB

One scene, one node (named `name`), one mesh. The mesh holds one `TRIANGLES` primitive per colour group that has at
least one face, in legend order, each with its own material, `POSITION` and `NORMAL` (float32, VEC3) and `UINT32`
indices, then, with `show_edges`, one `LINES` primitive (positions and indices only). Every accessor has `min` and `max`;
every buffer view starts on a 4-byte boundary and is exactly as long as its accessor; the JSON chunk is padded with
spaces and the binary chunk with zeros. The bytes depend only on the input bytes and parameters (no time stamp, sorted
JSON keys): the same call twice gives the same file.

Vertices are not shared between faces: each face keeps its own nodes, so per-face triangle ranges are exact and the
shading has a crease at every edge. Vertex normals are the area-weighted mean of the triangle normals of the face around
the vertex (smooth inside a curved face, sharp between faces), converted to glTF axes as `(x, z, -y)` and normalised.

### Extras schema

Primitive `extras` (triangles):

```json
{"group": "cylinder", "color": "#E69F00",
 "faces": [{"id": "F3", "first_triangle": 0, "triangle_count": 48}, {"id": "F4", "first_triangle": 48, "triangle_count": 48}]}
```

Triangle `first_triangle .. first_triangle + triangle_count - 1` of the primitive (index triples `3k .. 3k + 2` of its
indices accessor) belong to the face; the ranges of a primitive follow each other and cover it.

Primitive `extras` (lines):

```json
{"group": "edges", "color": "#1A1A1A", "edges": [{"id": "E1", "first_point": 0, "point_count": 2}]}
```

Points `first_point .. first_point + point_count - 1` of the line primitive's `POSITION` accessor are the polyline of edge
`E<n>`; the indices join consecutive points of one polyline (`point_count - 1` segments). The accessor's vertex count is
the total number of polyline points.

Node `extras`:

```json
{"tool": "geometry_view", "tool_version": "...", "color_by": "dfm",
 "legend": [{"group": "dfm_error", "color": "#D62728", "base_color_factor": [0.672443, 0.020289, 0.021219, 1.0], "meaning": "...", "faces": 4}, "..."],
 "units": {"model_unit": "millimetre", "unit": "metre", "up_axis": "+Y", "conversion": "model (x, y, z) mm -> glTF (x, z, -y) / 1000 m"},
 "model_bbox_mm": {"min": [0, 0, 0], "max": [60, 40, 20]},
 "face_ids": "F<n> as in geometry_measure ...", "face_ids_valid_for": "<sha256 of the input>", "mesh_deflection_mm": 0.01}
```

The legend lists every group of the chosen `color_by` (also those with 0 faces) plus `edges`; the bounding box is the
exact B-rep box in model coordinates (millimetres, +Z up), so a viewer can show model coordinates without inverting the
axis conversion.

### view.json

`{tool, tool_version, glb, glb_sha256, face_ids_valid_for, color_by, legend, units, model_bbox_mm, faces, findings}`.
`faces` has one row per face in id order: `id`, `kind`, `group`, `color`, `finding_ids` (`D<n>`), `triangle_count`,
`area_mm2` (exact, from the inventory) and `area_mesh_mm2` (sum of the face's triangles, read back from the GLB bytes).
`findings` lists every DFM finding with its id, rule, severity, check, message, measured value and limit (mm or ratio),
face ids (the complete list) and edge ids, location, `coloured`, `faces_named`, `faces_total`, `faces_not_coloured` and
`faces_listed_by_geometry_check_dfm`.

## Highlight groups (`highlight` with names)

`color_by="highlight"` used to colour one set of faces with one colour; the user-acceptance round asked for "bends, holes and ribs,
each its own colour" in one picture. The `highlight` text now also takes **named groups**:

```
highlight = "bends: F5,F12; holes: F3-F4; ribs: F14-F19"
```

* A text with no colon is what it was: face ids `F3,F7` (commas, semicolons, blanks), one group called `highlight`, colour `#E6007E`, the
  same GLB as before (ranges `F14-F19` now work there too).
* With a colon, every group is `name: ids`; groups are separated by `;`, `|` or a line break; a name is 1 to 32 letters, digits, `_`, `-`
  or blanks (`neutral` and `edges` are taken, names compare without case); ids are `F5`, or ranges `F14-F19` / `F14-19`. Up to 8 groups,
  each with the next colour of `GROUP_COLOURS` (`#E6007E #E69F00 #0072B2 #009E73 #F0E442 #D55E00 #56B4E9 #7B3FA0`; none is the neutral
  grey or the edge colour); a face belongs to at most one group; faces in no group stay `neutral`.
* Each group is one GLB primitive and one material (named like the group), one legend row, one group in `view.json` and one swatch in the
  PNG. `data.highlight_groups` lists `name`, `color`, `faces` and `face_ids` per group; `highlighted_face_count` counts the union.
* Refused at `/highlight`: a name that is missing or not a name, a name used twice or reserved, a face in two groups, a range that ends
  before it starts (`input.invalid`); a group with no ids, no group at all (`input.missing`); more than 8 groups, a range of more than
  20,000 faces (`input.too_large`); an id beyond the face count (`geometry.unknown_entity`, as before). Tests:
  `tests/test_geometry_view_preview.py`.

`geometry_make_part(formats="glb")` writes a GLB of **one colour**; `geometry_view` on the part's STEP is how a part gets colours (and a
PNG). The description of the `formats` parameter says so; the tool's own description, which `tests/test_make_part_eval_specs.py` freezes
as the small-model evaluation saw it, is unchanged.

## The PNG preview (`preview`)

Nobody in the user-acceptance round could open a GLB: people asked for "a picture I can paste into a mail", and assistants spent three or
four turns trying to draw one with matplotlib they did not have. `geometry_view` therefore also writes `<name>.png` next to the GLB
(`preview="png"`, the default; `"iso"` draws the isometric view only; `"none"` writes the GLB alone). The GLB's bytes, `view.json`'s face
table and every number in `data` are the same with or without the picture (tested: same sha256).

**What is in the picture.** A sheet 1200 px wide and about 780 px high (740 for `"iso"`):

* the title (`name`), the file name and what the colour means, in words;
* the **isometric view** large (camera at (+x, -y, +z), Z up, orthographic) with a small X, Y, Z triad (red, green, blue); with `"png"` also
  the small **front** (from -Y: x right, z up), **top** (from +Z: x right, y up) and **right** (from +X: y right, z up) views, so that a
  hole's position and the proportions can be read without a viewer;
* a **legend**: for every colour group that has faces a swatch in the exact GLB colour, the group's name (`plane (flat face)`, `DFM error
  flagged`, `bends`, ...) and its face count; a dark line entry for the edges; the size of the model in mm (`Size X 100 x Y 50 x Z 20 mm`,
  from the tessellation), the triangle count and chord error, for `dfm` the number of findings by severity, and the notes: a face
  colour means "flagged by a rule of thumb" or "of this kind", not a verdict; a grey face is not a checked face; unreviewed.

**Colours.** A face is drawn in the sRGB colour of its legend group, the colour of the GLB's material (`legend[].color`), times one Lambert
factor `0.55 + 0.45 max(0, n . l)` (the smooth vertex normals of the GLB, a fixed light in camera space (-0.25, 0.45, 0.85)), so that the
three faces of a box get three shades and the form can be read. Swatches are the exact colours. Tested: the swatch pixels equal the
legend's hex, and the pixels of each group in the picture are that colour times one factor in [0.5, 1]. The B-rep edges are 1 px lines
in `#1A1A1A` with `show_edges` (the GLB's own edge polylines), depth-tested with a small bias that follows the local slope of the depth
buffer, so edges behind the part do not show (tested: the three hidden edges of a box draw nothing inside the silhouette); with
`show_edges=false` there are none.

**Algorithm (`eng_toolkit/preview.py`, numpy only).** The tessellation made for the GLB (`brep.tessellate_faces`) is projected orthographically
and drawn by a z-buffer rasteriser written for numpy: back-facing triangles are dropped (the meshes are closed, counter-clockwise
outside, exactly what a viewer's back-face culling does with the GLB's single-sided materials); each triangle becomes one horizontal span
per pixel row, computed for all triangles at once, so the cost follows the covered area and not the bounding box of a long sliver;
fragments are resolved per pixel by sorting on (pixel, depth) in chunks of about a million, so memory is bounded whatever the mesh;
the buffers keep only the triangle id and two barycentric weights per pixel, and shading is done once per visible pixel afterwards. The
picture is rendered at 3 x (2 x above 120,000 triangles) the final resolution and averaged down in a gamma-2 space (anti-aliasing; thin
dark lines keep their weight). Text is a 5 x 9 bitmap font defined in the module (ASCII; any other character prints as `?`, a few such as
the micro sign are transliterated), and the PNG is encoded with `zlib` and `struct` (8-bit RGB, filter "Up", no time or text chunk).
Nothing reads a clock, a random number or an installed font: the same inputs give the same bytes (tested), on any machine. The pixels
are checked by an independent reader, `tests/png_reader.py` (`struct` and `zlib`, all five filters, CRCs), and by the hand numbers of
`tests/test_preview.py`: the faces of a box in the isometric view cover `sx sy : sx sz : sy sz` of the picture (`n . t` with
`t = (1, -1, 1) / sqrt 3`); a sphere covers `pi r^2` pixels of its fitted radius to 1 %; the nearer of two overlapping faces wins in either
triangle order.

**No Pillow.** The brief allowed Pillow (HPND) for the PNG and the text if the hand-written route did not stay legible. It does (the
pictures were read), so it is not used: the `png` extra, `licenses.KNOWN`, `pyproject.toml` and the doctor are unchanged, nothing has to
be installed beyond the `cad` extra, and there is no "Pillow missing" case to warn about. `tests/test_preview.py` runs the renderer in a
process in which `PIL`, `matplotlib` and `scipy` cannot be imported and checks that none of them gets imported, and
`tests/test_geometry_view_preview.py` does the same through the tool. (If Pillow happens to be installed, one test uses it to read the
PNG as a second opinion.)

**Cost.** Measured here: the probe part 0.1 s; a UV sphere of 600,000 triangles 0.8 s and of 1,200,000 triangles 1.4 s (about 350 MB
beyond the mesh itself); the whole `geometry_view` of a 120 mm sphere at 0.0014 mm (about 590,000 triangles) takes 15 s, nearly all of
it OpenCASCADE's meshing. The picture has a budget of its own, 60 s (`PREVIEW_SECONDS`), and also honours the tool's `max_seconds`.

**A picture that cannot be drawn is a warning, not a failure.** If the render fails for memory or time (its own 60 s, or the shared
budget running out while drawing) the tool still returns the GLB and `view.json`, adds the warning `The PNG preview was not drawn (...). The
GLB is complete` and sets `data.preview = {"file": null, "reason": ...}` (tested with injected failures).

**`data.preview`:** `file`, `sha256`, `format`, `width`, `height`, `views`, `camera`, `supersampling`, `colours` (how they were made),
`edges_drawn`, `model_size_mm`, `groups` (per colour group with faces: `group`, `color`, `faces`, `share_of_model_in_isometric_view`) and
`rule`. A colour group that no view of the picture can see (a hidden bottom face, say) is named in a warning, so that the hand-over can
say "the picture does not show it, the GLB does". The artifact has format `png`; `view.json` names it under `preview`.

## Close-up, rings and flagged share (round 3, judge items C1-9 / C1-10)

Two things the full-model picture could not show: 22 R0.25 fillets are 2.3e-05 of the isometric view, and a 0.94 mm ligament under
three holes paints the whole bottom face red, so the reader takes the bottom for the part that is wrong.

* **Rings at finding points (`color_by="dfm"`).** A ring is drawn at `location_mm` of every error and warning finding (info findings are
  facts, no ring), at most 30 (errors first). It is the dark ring `MARKER_RGB` (20, 20, 24) with a white halo, 9 px in the isometric panel
  (5 px in the small views), so it shows on a red face. The first 3 rings of each rule, 12 in all, carry the finding id (`D26`); rings
  closer than 9 px share one label (`D1 D26`), and a label that would cover another is dropped. A point that no panel can see (the
  ligament is inside the material, 0.47 mm behind the face; a fillet between two fins) is drawn thin in the isometric panel, labelled,
  and `inside_material` is true. When the isometric and the three small views leave a ring unseen, one more isometric view is added under
  the small views, from the side that shows most of them (`iso_back`, `iso_under`, `iso_under_back`), as `fem_view` already does for its
  extremes. `data.preview.markers` lists, for each ring: `finding`, `rule`, `labelled`, `view`, `x`, `y` (pixel in the PNG), `point_mm`
  and `inside_material`. Tested: the ring colour is found on the circle around that pixel, and three points 12 mm apart in x are
  equally spaced on the screen in the direction the isometric camera gives +x.
* **`focus`: a close-up panel** under the views (768 x 440 px; the sheet grows by 452 px). The panel frames the bounding box of the
  focus faces (taken from their tessellation) with a margin of 20 % of its size on each side, at least 1 % of the model's diagonal
  where the box is flat; the picture-plane scale is `data.focus.scale_px_per_mm` and `zoom` is that over the isometric scale. The
  view is the isometric one, or one of the three others (from behind, from below, from below behind) when it shows 15 % more of
  the focus faces' pixels. Same mesh and colours as the other panels; a **scale bar** of 1, 2 or 5 x 10^k mm (the largest below
  30 % of the panel width), drawn with its length in the picture plane (foreshortened along a model axis); the **face ids** of the 12
  largest focus faces written on a point of each that the view can see (`labels_drawn`, `labels_not_drawn`: a hole wall is
  invisible from outside); rings inside the panel. A finding id `D<n>` frames the finding's small faces and its point, not the large floor it also
  names. The GLB is the same with or without `focus` (tested).
* **`data.flagged_area_share`** (per colour group, `dfm` only) and, per finding, `footprint`, `flagged_area_mm2`,
  `flagged_area_share` (per face), also in `view.json`. A finding's footprint on its faces is: `area_bound` when `geometry_check_dfm`
  gives the overlap's upper bound (a plane pair: the smaller face's area; 300 of the 800 mm2 of the wall block's outer face), `whole_faces`
  for the rules about a whole feature (a hole, a bend, a face no tool reaches), `edge` or `point` otherwise (a corner, a wall found
  by a ray: no area). `explanations` says it in words: "F1 is coloured because of D5: at most 300 mm2 of its 800 mm2 (38 %) is
  concerned, at the marked points", or for an edge or point finding "F1 is coloured because of D26, D27, D28 (cnc.min_wall 0.94 mm),
  found at 3 points or edges on it, not over the whole face (area not measured): see the rings". The share is an upper bound and its
  basis is in the data; no footprint is invented for an edge or a point.

Round 4 (judge items C1-9 and S3-1):

* **`focus="worst"`** (with `color_by="dfm"`) frames the finding to look at first, without the caller counting `D<n>`: the highest severity,
  then the largest relative violation of its limit (`1 - measured / limit` for a minimum, `measured / limit - 1` for a maximum; a sharp corner is
  1), then the most `uncut_depth_mm`, then the first in `geometry_check_dfm`'s order (`view.worst_finding`). It is then framed as that `D<n>`
  (`data.focus.findings`); words and ids may be mixed (`worst, F3`). With no finding the picture is made without a close-up and a warning says
  so; with any other `color_by` it is `input.invalid` at `/focus`.
* **Z up.** Every viewer draws Z up, so a part built with its longest side along Y lies on its side. When the longest bounding-box side is Y (more
  than 1 % over X and Z) and the smallest is not Z (a plate lying flat, or X and Z equal, is not warned about), `warnings` has "Z is up in the
  pictures: your part is longer in Y (X 60 x Y 100 x Z 80 mm): build it with Z up if you want it upright". `geometry_make_part` says the same
  (`view.orientation_warning`).

Expected on the KiCad heatsink with `{"min_wall": "1 mm", "tool_radius": "1.5 mm"}`, `tool_axis +z`: 28 rings (22 corner radii, 3 deep
holes, 3 ligaments), the ligaments labelled `D26 D27 D28`; the PNG has the isometric, front/top/right and a "from the back" panel (the
holes' entry points are on the +z end); `focus="F71"` adds the close-up of the first hole. Timing on this machine: the whole call 13.4 s with
the PNG, 14.8 s with a close-up (9.3 s without a PNG: the DFM rules dominate).

## Face-id correspondence

Faces are numbered by the 1-based `TopExp_Explorer` order, the numbering of `brep.inventory` and so of
`geometry_measure` and `geometry_check_dfm`; edges by the 1-based index of `TopExp.MapShapesAndAncestors`, the DFM edge
ids. Both are valid only for the same file bytes and OpenCASCADE version (`face_ids_valid_for` is the input's sha256).
The new helper `brep.tessellate_faces` (module `brep/_view.py`, additive) walks the faces in that same order and records
each face's vertex and triangle range, then takes each edge's polyline from the tessellation of one of its faces
(`BRep_Tool.PolygonOnTriangulation`), so the lines lie exactly on the triangle edges. Seam edges (a periodic face closing
on itself, such as the line along a cylinder) and degenerate edges (a sphere's pole) are not drawn and are counted in
`data.edges`; drawn + seams + degenerate = the edge count of `geometry_measure`.

The test suite checks the correspondence through the gateway: for the probe part it calls `geometry_measure` and
`geometry_view` on the same file and compares, for every face id, the kind (from the colour group) and the area (summed
from the GLB triangles by an independent reader) within the tessellation bound.

## Read-back

After writing, the tool parses its own GLB from the artifact's bytes and reports from that: `triangle_count`, triangles
per group, triangles and mesh area per face, edge points and edges, and the union of the triangle primitives' `POSITION`
`min`/`max` (`data.output.glb.accessor_min_m/max_m`). A difference from what was meant to be written is
`geometry.readback_mismatch`. The tests read the file a second time with `tests/view_readers.py` (plain `struct`/`json`).

## Contract

Primary value `triangle_count`; values `face_count`, `highlighted_face_count`, `finding_count` (all dimensionless). Artifacts: the GLB, the PNG (unless `preview="none"`), `view.json`.
`data` holds the legend, the groups (faces, triangles, the first 200 face ids each), the highlighted faces, the coloured
and not-coloured findings (200 each at most; `view.json` holds all), `findings_partly_coloured`, the edge counts, input facts, output facts (file,
sha256, deflection, exact and mesh area, float32 error bound, accessor bounds) and `losses`:

* `units`: the STEP's declared unit (inch etc.) was converted to millimetres on reading; BREP has no unit; IGES converted.
* `names_colours_structure`: names, the CAD system's colours and materials, layers, PMI and the assembly tree are not read;
  the GLB is one flat mesh and its colours are this tool's coding.
* `exact_surfaces_to_triangles`: chord error up to `mesh_deflection`, angle 0.5 rad; face identity kept.
* `normals`: averaged triangle normals per face, not exact surface normals.
* `coordinate_precision`: float32.
* `glb_axes_and_unit`, `glb_content`, `face_ids`, `edges` (seams and degenerate edges not drawn).

## Caps and refusals

| Case | Family | Pointer |
| --- | --- | --- |
| estimated triangles (before meshing) above 600,000 | `input.out_of_range`; states the estimate, the cap, the memory (about 4 GB) and a coarser `mesh_deflection` that fits (`details.suggested_mesh_deflection_mm`) | `/mesh_deflection` |
| the running count after any face above 600,000 (second line of defence) | `input.too_large`, same message with "reached" | `/mesh_deflection` |
| model diagonal / deflection above 5e6 (meshing time guard of `geometry_convert`) | `input.out_of_range` | `/mesh_deflection` |
| more than 2500 faces with `dfm` (`dfm.MAX_FACES`), more than 20000 otherwise | `input.too_large` | `/model_path` |
| no closed solid with positive volume | `geometry.not_a_solid` (`dfm.require_closed_solids`, the refusal of `geometry_check_dfm`) | `/model_path` |
| a solid with an open shell, or faces outside every solid | `geometry.not_a_solid` with `open_shells`, `free_edges`, `faces_outside_solids`, `loose_face_ids` (the same refusal) | `/model_path` |
| a bad limit (`dfm.parse_limits`, the validator of `geometry_check_dfm`): a value that overflows (a 400-digit number), is infinite or out of range (also after the conversion to mm) | `input.out_of_range` | `/limits/<key>` |
| a limit that is not a positive number or length, a bare number for a length, the wrong dimension, an unknown key | `input.invalid`, `units.bare_number`, `units.parse_error`, `units.dimension_mismatch` | `/limits/<key>` |
| `limits` not a JSON object, not valid JSON, nested too deeply | `input.invalid` | `/limits` |
| `.stl` | `input.unsupported_format` | `/model_path` |
| coordinates beyond 1 km or not finite | `input.out_of_range` | `/model_path` |
| face id above the face count | `geometry.unknown_entity` (lists the unknown ids and the face count) | `/highlight` |
| malformed id, ids with another `color_by`, no ids with `highlight`; group text errors (no name, name used twice or reserved, a face in two groups, a backwards range); a group with no ids | `input.invalid` / `input.missing` | `/highlight` |
| more than 8 highlight groups, a range of more than 20,000 faces | `input.too_large` | `/highlight` |
| `preview` not `png`, `iso` or `none` (the text is not echoed beyond 64 characters) | `input.invalid` | `/preview` |
| `process`, `tool_axis`, `color_by`, `mesh_deflection`, `name` over 64 characters; `highlight`, `limits` over 4096; `model_path` over 1024 | `input.invalid` (the long text is not echoed) | the parameter |
| budget expired | `geometry.time_budget_exceeded` | `/max_seconds` |

Inputs over 100 MB are refused by `JobHandle.input_file` as in `geometry_convert`.

Measured on this machine: a plate with 400 holes (406 faces) at 0.01 mm gives 52,812 triangles and a 2.4 MB GLB in
about 2.7 s (`face_kind`) and 3.9 s (`dfm`).

## Memory and time

OpenCASCADE's mesher (`BRepMesh_IncrementalMesh`) holds about 6.6 kB per triangle while it works (the review measured a
sphere of radius 60 mm at 0.001 mm: 603,802 triangles, 4.1 GB, 26 s). Three guards bound it:

1. **Estimate before meshing** (`brep.estimate_triangles`): per face, one triangle per boundary segment (each edge cut into
   chords spanning `min(0.5 rad, 2 acos(1 - d k))` of its curvature `k`; a straight edge is one segment), plus the
   interior: a plane is its boundary polygon (n - 2); a cylinder is one strip, two triangles per circumferential step; a
   sphere or torus is `6.6 x sum(area / (h1 h2))` over a 5 x 5 grid of UV samples, `h = step / k` in each principal
   direction; a cone, B-spline, surface of revolution or other surface is meshed isotropically, `1.2` (cone), `2.5`
   (revolution) or `5.0` (B-spline and others) `x sum(area / h^2)` with the larger curvature. It costs about 0.5 ms per curved face (12 ms for a 406-face plate). Above 600,000 the call is
   refused before any meshing, with a deflection that should fit (the deflection scaled by 1.2 x estimate / cap; triangle
   counts fall at least as fast as 1 / deflection).
2. **Cap of 600,000 triangles** (about 4 GB), lowered from the 2,000,000 that `geometry_convert` keeps for STL input.
3. **Face-by-face meshing**: each face is meshed by its own serial `BRepMesh_IncrementalMesh` call (edges shared by two
   faces are discretised once and reused, so the faces meet without cracks; the triangle counts were identical to meshing
   the whole shape on every calibration model, and the welded result stays closed). The time budget is checked before every
   face and the triangle count after every face, so both stop within one face's meshing time. One face is one OpenCASCADE
   call: a single huge face (a fine sphere) cannot be interrupted, which is why the estimate is the main guard. The
   price is OpenCASCADE's parallel meshing: on the 2,506-face plate (50 x 50 holes) at 0.01 mm, meshing takes 22 s face
   by face against 12 s for the whole shape in parallel (serial whole-shape: 22 s; the slowest single face, the plate's
   top with 2,500 holes, 10.8 s). The whole call there (STEP read 16 s, meshing, edges) took 48 s, 330,012 triangles,
   with a peak working set of 2.4 GB for the process (0.65 GB before the call); the review measured 4.5 GB before.

Calibration (actual triangles from `tessellate_faces` / estimate; 4 deflections, 1, 0.1, 0.01 and 0.001 mm):

| Model | 1 mm | 0.1 mm | 0.01 mm | 0.001 mm | triangles at 0.001 mm |
| --- | --- | --- | --- | --- | --- |
| sphere r 1 / r 10 / r 60 | 0.88 / 0.88 / 0.96 | 0.88 / 0.92 / 0.95 | 0.92 / 0.97 / 0.96 | 0.97 / 0.97 / 0.97 | 10,108 / 100,520 / 603,802 |
| cylinder r 5 h 100 / r 50 h 10 / r 0.5 h 200 | 1.32 / 1.06 / 1.32 | 1.06 / 0.94 / 1.32 | 0.94 / 0.94 / 1.06 | 0.94 / 0.94 / 0.94 | 888 / 2,808 / 280 |
| torus 50/5 | 1.25 | 0.92 | 0.81 | 0.81 | 328,702 |
| torus 20/15 | 1.70 | 1.05 | 1.06 | 1.07 | 452,760 |
| cone r 20 to 0 h 30 / r 20 to 5 h 30 | 0.60 / 1.23 | 1.08 / 1.05 | 0.75 / 0.77 | 0.53 / 0.50 | 15,379 / 14,562 |
| loft circle to ellipse (B-spline) | 0.17 | 0.92 | 1.03 | 1.06 | 189,442 |
| loft of three sections (B-spline) | 0.34 | 1.02 | 1.12 | 1.21 | 298,926 |
| ellipse revolved (surface of revolution) | 0.36 | 0.86 | 0.96 | 1.00 | 392,170 |
| box with every edge R 5 | 0.95 | 0.93 | 0.92 | 0.97 | 53,316 |
| probe part, clean part, bent sheet | 1.18, 1.17, 1.06 | 1.08, 1.17, 1.06 | 0.96, 0.91, 0.91 | 0.95, 0.93, 0.93 | 1,484, 1,520, 420 |
| box, 20-fin comb | 1.00, 1.00 | 1.00, 1.00 | 1.00, 1.00 | 1.00, 1.00 | 12, 332 |
| plate with 100 holes, plate with 64 bosses | 1.35, 1.14 | 1.35, 1.14 | 0.94, 1.14 | 0.94, 1.14 | 40,412, 1,036 |

The estimate never under-estimates by more than 1.70 x (a coarse torus, 1,352 triangles); at the deflections where the
cap matters (0.01 mm and finer) the worst under-estimate is 1.21 x (the three-section loft). It over-estimates up to
about 6 x on coarse free-form faces with few triangles and 2 x on a fine cone, which can only refuse early near the
cap. The surface-of-revolution factor (2.5) rests on one example; other kinds (extrusions, offsets, Bezier) use the
B-spline factor without a calibration model of their own. The meshing times behind the table: the r 60 sphere at 0.001 mm took 26.6 s and the 20/15
torus 56 s, both single faces (the estimate refuses the sphere; the torus, at 425,000 estimated, is below the cap and is
meshed, which is the price of a 600,000 cap with one-face granularity).

`geometry_convert` uses the same estimate before its B-rep tessellation (STEP/IGES/BREP to STL or GLB) with the same
600,000 cap (`MAX_TESSELLATION_TRIANGLES`, `input.out_of_range` before meshing, `input.too_large` after); it still meshes
the whole shape in one call, so its time is bounded only by the estimate. Its 2,000,000 cap for STL input (pure NumPy,
about 100 bytes per triangle) is unchanged.

## Closed solids only

`mass_properties` reports a volume for any shape holding a solid with positive volume, which also accepts a solid
whose shell is open (a box with five faces, saved as BREP, has a "volume") and a compound of a solid with loose faces
beside it. `brep.closure` checks every shell of every solid for free edges (an edge used by one face of the shell; seams
and degenerate edges excepted) and counts (and numbers, `loose_face_ids`) the faces that lie in no solid. Either refuses
the file with `geometry.not_a_solid`. The refusal is `dfm.require_closed_solids`, shared with `geometry_check_dfm`, which
now refuses the same files with the same details. `geometry_measure` runs the same `brep.closure` but reports instead of
refusing: a solid with an open shell gets no volume or mass (surface area is the primary value), and loose faces beside
closed solids are left out of the volume (`brep.mass_properties(..., volume="solids")`), listed in `data.closure` and
warned about.

## Review fixes (before / after)

| # | Issue | Before | After |
| --- | --- | --- | --- |
| 1 | memory and time before meshing | sphere r 60 mm at 0.001 mm: 603,802 triangles, 4.1 GB, 29.8 s with `max_seconds=5`; r 300 mm: over 23 GB and 10 min | both refused before meshing in well under a second (`input.out_of_range` at `/mesh_deflection`, estimate and a fitting deflection); cap 600,000; budget and count checked per face; `geometry_convert` refuses the same sphere before meshing |
| 2 | DFM legend said error = exact, warn = heuristic | `sheet.thickness_uniform` (error, heuristic) shown as "exact rule violated" | legend says severity only; `check` per finding in `data` and `view.json` |
| 3 | faces beyond a finding's 50 listed ids | 50 red, 270 silently neutral | same colours, plus `faces_named`/`faces_total`/`faces_not_coloured`, `data.findings_partly_coloured` and a warning; later (geometry gaps, below) all 320 coloured |
| 4 | overflowing limit blamed on `/model_path` | `{"min_wall": "<400 nines> mm"}` -> `/model_path` | `/limits/min_wall` (each key parsed on its own first); later moved into `dfm.parse_limits` (geometry gaps, below) |
| 5 | doc claimed no rule gives a faceless finding | false (probe part as sheet metal) | doc corrected, case tested |
| 6 | open shells and loose faces accepted | a box plus a loose face, and an open 5-face shell as a solid, were coloured | refused with `geometry.not_a_solid`; a colour group with no triangles writes no primitive (no empty accessor) |

## Geometry gaps (before / after)

Regression tests in `tests/test_geometry_gaps.py`.

| Gap | Before | After |
| --- | --- | --- |
| closure in `geometry_check_dfm` | an open 5-face box saved as BREP, and a box with a loose 10 x 10 face, were checked | both refused like here (`geometry.not_a_solid`, `/model_path`, same details); one check, `dfm.require_closed_solids` on `brep.closure` |
| closure in `geometry_measure` | the open box: 80000 mm3; box + loose face: 99714.29 mm3 (the face's share of the volume integral) | the open box: no volume or mass, surface area primary, warning; box + loose face: 100000 mm3 (the solid alone), the face in `data.closure.loose_face_ids` and a warning |
| all faces of a finding | 50 of 320 red | 320 of 320 red; `geometry_check_dfm` output unchanged (50 ids, `faces_total` 320) |
| closure in `geometry_convert` | open box: `volume_in` 80000 mm3, and its STEP output failed with `geometry.readback_mismatch`; box + loose face: `volume_in` 99714.29 mm3 | converted to all four formats with no volume claimed, a warning and a `no_volume` loss (`docs/geometry-convert/design.md`) |
| pointers in the other geometry tools | `geometry_check_dfm`, `geometry_measure`, `geometry_convert` named some parameters bare (`max_seconds`) or not at all | every refusal names a JSON pointer, by the rule of `view.pointer` |
| limits | the view's own per-key pre-pass; `geometry_check_dfm` gave `engine.failure` for a 400-digit limit | one validator, `dfm.parse_limits`, for both tools: `/limits/<key>` for every bad key (an unknown key too, before `/limits`), `/limits` for the text |

## Not done

* No assemblies, product names, CAD colours, layers or materials from the STEP: the input is read as one flat shape.
* No textures, UV coordinates, vertex colours, animation, morph targets, scene hierarchy or instancing.
* The PNG is a fixed sheet (one isometric view from (+x, -y, +z), three axis views, and the optional close-up and back view): no choice of camera, no outline round the flagged faces, no perspective. A close-up cannot show the inside of a hole or a wall: a cut view does not exist. It shows only what the tessellation shows (a face with no triangles is absent and warned about), and the picture and the GLB are drawn by different renderers, so shades differ between them; the colours of the legend are the same.
* No FEM or other field results (stress, temperature) as colours; only the four codings above.
* No mesh input (`.stl`): a mesh has no faces to identify.
* No `KHR_materials_unlit` for the edge lines: they use a dark standard material, which viewers light like any other.
* The GLB was checked by the toolkit's own read-back and an independent `struct`/`json` reader, not by the Khronos glTF
  validator (not a dependency) and not by opening it in a viewer in the test suite.
