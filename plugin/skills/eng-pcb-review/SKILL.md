---
name: eng-pcb-review
description: Use FIRST for "is this board ready for fab", "which KiCad file is the board", DRC or ERC results, board pictures, gerbers and drill files (pcb_info, pcb_drc, pcb_erc, pcb_export). Real findings vs library noise, fab rules vs DRC rules, yes/no checklist.
---

# KiCad PCB review workflow (eng-toolkit)

Load `eng-toolkit` too. The tools read KiCad 5 to 10 files; `pcb_drc`, `pcb_erc` and `pcb_export` need `kicad-cli` (run `toolkit_doctor`), a board picture also the `png` extra. All results are unreviewed; a clean DRC does not prove the board is manufacturable or correct.

## 1. Pin down the problem (one short list)

- **Which file is which.** `.kicad_pcb` = the board (`pcb_info`, `pcb_drc`, `pcb_export`). `.kicad_sch` = one schematic sheet (`pcb_erc`; sub-sheets in other files are not checked). `.kicad_pro` = project settings (read automatically from next to the board). Libraries (`.kicad_sym`, `.pretty`, `fp-lib-table`) cannot be checked. Files inside KiCad's `share/kicad/demos` or `template` are KiCad's own samples: say so if the user thinks they are a colleague's board.
- **Ask the fab's written capability sheet first**: min track width, clearance, drill, annular ring, board edge clearance, via size, layer count, board size, thickness. Ask before any "can I send this" verdict; with no sheet, give measured values only and say the verdict is open.
- **Facts come from the tools and the file, not from questions.** Layer count: `pcb_info` `copper_layers` (the file's own count; ask the fab only whether it accepts that count). Drill: from KiCad convention, a via or pad drill value in KiCad and in its Excellon file is the finished hole diameter; the fab adds the plating, you subtract nothing, so compare `data.vias.drill_mm` and `data.pads` drills straight with a "finished hole" minimum. If the sheet says only "drill", write the assumption as a caveat.

## 2. Tools

| Question | Tool |
|---|---|
| Layers, outline, parts, nets, track widths, vias, drills, thickness | `pcb_info` (own parser, no KiCad; `max_listed` lists parts) |
| Rule violations, missing connections, smallest gap | `pcb_drc` (`clearance_check`) |
| Schematic electrical errors | `pcb_erc` |
| Fabrication files | `pcb_export` `gerbers` (layers, drill, job file, one zip), `drill`, `pos`, `pdf` / `svg` (`per_layer=true`: one file per layer) |
| A picture of the board | `pcb_export` `export="png"` (fitted to the outline, 1600 px, `layers` selects layers) |

## 3. Inputs that work (KiCad's pic_programmer demo: 2 copper layers, 63 parts, 160.0 x 99.1 mm)

- `pcb_info max_listed=0` gives `copper_layers`, `board_width`, `board_height`, `data.tracks.width_mm` (min 0.35), `data.vias.drill_mm` (min 0.6), `data.board.thickness_mm`.
- `pcb_drc min_clearance="0.2 mm" min_track_width="0.25 mm"` gives 0 errors, 0 unconnected, 63 warnings, all library (`data.violations.library_warnings.count` 63, `design_warnings` 0).
- `pcb_erc` gives 4 errors (`hier_label_mismatch`) and 168 warnings, 164 of them library: real findings next to a clean DRC.
- `pcb_export export="gerbers"` writes the layer files, `.drl`, `.gbrjob` and one `<board>-gerbers.zip` of all 11: the upload for a fab. `In1.Cu` on a 2-layer board is refused with the layer list.

## 4. Read the results

1. **Real findings versus noise.** `data.violations.library_warnings` (`count`, `by_type`) means the libraries were not visible and says nothing about the board; `design_warnings` counts the other warnings. Quote `design_warnings` and the errors by type with positions. `blocking_error_count` (also in `pcb_erc`) = errors that are not library findings.
2. **Capped counts.** kicad-cli lists at most 499 clearance (199 other) violations. `at_kicad_limit` true means "at least that many": quote it so, treat it as systemic. ERC counts are not flagged.
3. **What DRC checked.** `data.rule_set`: source, numbers, `checks_disabled`, `overrides_mm`. Pass the fab's numbers in: `min_clearance`, `min_track_width`, `min_drill` (finished hole), `min_annular_ring` (= (via size - drill) / 2), `min_copper_edge_clearance`; a row DRC checked is a DRC row, not a hand row.
4. **Missing connections.** `unconnected_count` (also `data.unconnected_count`) is NOT in `error_count`. 0 = every net is routed; above 0 = unrouted nets: list the pairs from `data.unconnected`, not ready. Say "no routing" only when `unconnected_count` or `pcb_info` track counts say so.
5. **Measured clearance.** `clearance_check="2 mm"` lists every gap below 2 mm: `data.clearance_check.smallest_gap_mm` is the measured minimum (exact if `at_kicad_limit` is false). Zero violations at the fab's value = that row passes, pad-to-pad gaps included even with no tracks. Never write "clearance not verified" before running it.
6. **What "DRC 0 errors" proves**: the copper, drill and outline items the run's rules check have no violation. It does not prove the board is routed (see 4), that the fab's rules hold (see 3), or that the schematic matches.
7. **ERC.** Run `pcb_erc` when the schematic is given. `power_pin_not_driven` is a design-rule warning to list as a schematic finding, not a fab blocker; real blockers are in `blocking_error_count`.
8. `refill_zones` false uses stored fills (may be stale): set true before a verdict if zones matter.

## 5. Coverage limits (outside the toolkit: say so)

The picture is KiCad's default colours with layers overlaid: no pad or net names, no ratsnest (use `unconnected_count`). Describe it in words and give `data.png_path` as one complete path. Without the `png` extra the call returns the PDF and a warning. No 3D or STEP, signal integrity, impedance, thermal, EMC, BOM, stackup, panel or fab CAM check. Outputs land in the toolkit workspace (`artifacts` paths), not in a folder you choose.

## 6. Report

**A fab verdict is a yes or no against the fab's WRITTEN rules.** Table: fab rule, fab value, measured value, margin, how (DRC or by hand), pass or fail. A fab minimum is inclusive: a measured value equal to it passes (margin 0) when the written minimum includes it; say so in one sentence. Example sheet: min track 0.35 mm, board at most 150 x 100 mm: track 0.35 passes, 160.0 x 99.1 fails.

- **The verdict agrees with your own table**: every row passes = "can send" with the stated caveats; any failing row = "not ready", naming it.
- **Margin.** When a measured value equals the fab minimum, run `pcb_drc` once with the clearance 0.05 mm above it: many violations = the layout sits on the limit, so say "passes with no margin" and advise against enlarging anything.
- **Never give a repair recipe** (find and replace in the board file). No tool edits a board; a passing row needs no repair, and a change goes into KiCad by the board's owner.
- **A question to the fab is a caveat** ("assumes the fab accepts 2 layers"), never a blocker when every checked item passes. Do not invent preconditions that no row needs.
- Add: files used, layers and outline from `pcb_info`, DRC and ERC counts, library warnings as noise, export paths. A qualified engineer and the fab's CAM review come before ordering.
