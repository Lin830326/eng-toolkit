# User-acceptance scenarios

A scenario is a realistic piece of engineering work, started by a person who writes the way people write (vague, missing units,
sometimes in Chinese), run against an assistant that has the eng-toolkit plugin and tools. `scripts/uat_run.py` plays the person
with a language model, keeps the transcript and collects every chart, drawing and model the tools produced. A judge then
compares what the person got with an independent answer (`uat/truth/<id>.py`: not our tools; KiCad's own CLI, ngspice, Yosys,
CalculiX, OpenCASCADE, scipy, a textbook formula) and looks at the pictures.

## Sets: development, spent hold-out 1, clean hold-out 2

| Set | Scenarios | Use |
| --- | --- | --- |
| development | the 21 scenarios `C1`..`C4`, `E1`..`E4`, `F1`..`F5`, `M1`..`M4`, `S1`..`S4`, and `H1`..`H7` | Failures found here are fixed in the tools and skills. The round-4 fixes were derived from the failures of `H1`..`H7`, so those seven are development scenarios now (their JSON still says `"set": "holdout"`, their history). The skills and tool descriptions know these problems. |
| hold-out 2 | the 7 scenarios `H8`..`H14` (`"set": "holdout2"`) | Never used to tune anything. They cover other parts and other numbers in the same domain groups, with traps that test general behaviour (ask before computing, a person's simplification that conflicts with physics, a deciding input that is missing, a verdict that must agree with the checklist, a tool limit that must be stated, a picture the person must be able to open). A pass here shows the skills work on a problem they were not written for. |

Rule: **skills, tool descriptions, docs and tests must never quote a hold-out scenario's numbers, part names or answers** (`H8`..`H14`
in particular: never quote their numbers in skills). Each hold-out scenario lists its distinctive names and numbers in `leak_tokens`;
`tests/test_uat_holdout.py` fails when any of them appears under `plugin/` or `docs/`, and for `H8`..`H14` also when one appears in any
other scenario file. After a hold-out run, fix the tool or skill behaviour in general terms (no worked example from the scenario), and
treat the scenario as spent for tuning: if a fix was made because of it, say so and build a new hold-out set for the next round.

The same test file re-runs the in-process tool calls that each `H8`..`H14` `tool_check` describes (pcb reader, drive sizing, bearing life, frame, DFM
counts by spindle axis, spectrum, PI tuning, ...) against the independent truth scripts, so the solvability claim cannot rot; checks that need
KiCad, OpenCASCADE or scipy skip cleanly when they are missing.

| Hold-out 2 | Domain | Core test (kept general on purpose: the expected answers are in `uat/truth/` and the `tool_check` field only) |
| --- | --- | --- |
| H8 `promini_fab_sheet` | pcb | a KiCad Arduino template board against a fab capability sheet that is read out only when asked: a layer-count assumption, drill and annular ring, a stack-up value against the sheet, a DRC pass that hides an unrouted board |
| H9 `shed_purlin_snow_wind` | structures, plot | a pitched-roof purlin: the person's wind simplification conflicts with physics, two bending directions, a bracing input the person does not volunteer, a deflection limit given only when asked, tool limits (no biaxial combination, no lateral-torsional buckling) |
| H10 `vertical_shaft_helical_bearings` | machine, mech | a vertical shaft with a helical gear and a belt pulley on two bearings: which bearing carries the axial load, 3-D statics, the scope of a service factor, life against the reliability the spec asks for, helical limits of the spur tool |
| H11 `sealed_led_driver_box` | thermal | an LED driver in a sealed plastic box: a surface-finish input asked only when needed, whether an internal heatsink helps, a rule-of-thumb coefficient that hides radiation |
| H12 `chamber_pi_pump_vibration` | control, dsp, plot | two jobs from two data files: PI tuning from a step test with dead time (and the controller's own units), and a pump vibration record with a known blade-pass frequency (resolution, a smeared line, g to velocity by hand) |
| H13 `incline_conveyor_holding_brake` | electric | an inclined conveyor drive: running torque is only half of the question, what holds the load when everything is stopped is the other half; the belt model's single-mass limit |
| H14 `aavid_heatsink_cnc` | geometry, dfm, drawing, 3d-view | a real KiCad STEP heatsink whose file is not what its name suggests: diameter against radius of the end mill, the spindle axis, thin walls, a coloured picture and a drawing request |

Hold-out set 1 (now development):

| Scenario | Domain | Core test |
| --- | --- | --- |
| H1 `nano_carrier_fab` | pcb | KiCad Arduino_Nano template: 0 DRC errors yet unrouted (2 missing connections); 0.2 mm rule, layers, outline, gerber and drill |
| H2 `irfp4568_diecast_box` | thermal, plot | TO-247 MOSFET on a bare die-cast box: surface emissivity decides the junction temperature; a bar chart |
| H3 `runway_beam_and_canopy_truss` | structures | crane runway beam with a wheel pair (worst position is not the centred one, deflection governs); monopitch truss with wind normal to the roof |
| H4 `countershaft_vbelt_spur` | machine, mech | pulley overhang (F1 + F2, not F1 - F2), two planes of bending, keyway and shoulder fatigue, bearing life |
| H5 `fan_motor_bearing_envelope` | dsp, plot | 25.6 kHz accelerometer record: the bearing fault is visible only in the envelope spectrum; defect frequencies from the geometry |
| H6 `indexing_table_servo` | electric, plot | 6-station indexing table: cycle and dwell holding torque decide RMS; '50 per minute' is index moves, not rpm |
| H7 `stonecold_hs132_cnc` | geometry, dfm | real KiCad STEP heatsink: the stated spindle axis flips the DFM verdict; mass, stock size, coloured picture |

## Scenario file (`uat/scenarios/<id>.json`)

```json
{
  "id": "P1_uno_board_review",
  "domains": ["pcb"],
  "persona": "who they are and how they write",
  "goal": "what they want to walk away with",
  "opening": "first message, may use {board} placeholders filled from files",
  "facts": {"anything they know but only tell when asked": "..."},
  "files": {"board": "C:/path/to/real/file or uat/data/relative/file"},
  "max_turns": 4,
  "truth": "uat/truth/P1_uno_board_review.py",
  "expect_picture": true,
  "tool_check": "what calling the tools in-process gave (the solvability check)",
  "set": "holdout2",
  "leak_tokens": ["names and numbers no skill may quote (hold-out only)"]
}
```

A `files` path relative to the repository (for example `uat/data/H12_chamber_step_test.csv`) is copied to the assistant's inbox;
generated data sets have their generator next to them (`uat/data/make_*.py`, deterministic seed; a test regenerates `H12` and compares the bytes).
A file of an installed program (a KiCad template or 3D model) is given by its absolute path on the author's machine; the tests skip when it is
absent, and the truth scripts find KiCad through `KICAD_ROOT` or `LOCALAPPDATA`.

`truth` scripts print one JSON object: `{"answers": {...named numbers/facts with units...}, "how": "what produced them", "tolerance": "how close counts as right"}`.
They never import eng-toolkit.

## Running

```
python scripts/uat_run.py --only H8,H10 --tag r4-holdout2 --out <dir> [--assistant haiku] [--user sonnet] [--workers 3] [--no-plugin]
python scripts/uat_run.py uat/scenarios/E2_ce_amplifier_bode.json --out <dir>
```

* `--only` takes scenario ids, id prefixes (`H1`, `E2_ce_amplifier_bode`) and file globs (`H*`, `E[12]_*`, `uat/scenarios/H*.json`; `/` and `\`
  both work on Windows), comma-separated; without scenario arguments it selects from `uat/scenarios/*.json`. A token that matches nothing stops the run.
* `--tag` is printed in the log and written to `transcript.json` and `transcript.md`.
* Each run directory holds `transcript.md`, `transcript.json` (messages, tool calls, artifacts, `skill_summary`), `ws/` and `rendered/`.
* `rendered/` is what the simulated person could open: the tools' own PNG files (copied, named `<jobdir>_<file>.png`), plus a PNG
  of every SVG, PDF page (3 at most) and GLB that has no PNG of its own. The person is told it sees pictures only through that list;
  a bare file path in the assistant's reply is something it cannot open.
* SVG to PNG uses `resvg-py` (not a project dependency; install it only for this runner). A Windows CJK font (`msjh.ttc`, `kaiu.ttf`,
  `mingliu.ttc`) is passed to it so Chinese text is not garbled. GLB rendering needs matplotlib in the python named by
  `UAT_RENDER_PYTHON`, in the runner's python, or on `PATH`.
* `skill_summary` records which `Skill` calls happened, the first tool call, and whether it came before any skill load.
* Every tool call in `transcript.json` carries `result`: `content_types` (for example `["text", "image"]`: a judge can verify that a
  picture block reached the model, not only that a PNG file exists), `text_head` (the first 200 characters of the result text) and
  `is_error` when the call failed. `transcript.md` marks such a call `[image]`.
* Language: the persona prompt says the person writes in the language of its persona description and never changes language. The
  assistant gets no instruction of its own about language (no system prompt is added); `Reply in the language the person writes in`
  is rule 12 of the server instructions, which is what the runs test. A user-level instruction file on the machine that runs the
  harness (for example a Traditional Chinese reply rule) still reaches the assistant: judge a reply in the wrong language with that in mind.
