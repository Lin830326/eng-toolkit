---
name: eng-plot-results
description: Use FIRST for "plot it", "draw a chart", Bode, spectrum, S-N, bending-moment diagram, histogram or bar chart from tool results or typed numbers (plot_xy, plot_panels, plot_bar) - PNG for slides and mail, with reading rules.
---

# Plot results workflow (eng-toolkit)

Load `eng-toolkit` too. The plot tools **draw the numbers they are given and check nothing about them**: verify through the numbers the tool reports. Never call a plot tool to test a call.

## 1. Pin down the picture

Which quantity against which (units), source of the numbers, linear or log per axis, the range that matters, reference lines (cutoff, yield, allowable). The PNG is written by default and shown in the reply; `theme="print"` for reports. Not covered: contour, heat map, 3D, polar, pie, horizontal bars, date axes, fitting, PDF, log bars.

## 2. Choose the tool

| Picture | Tool and settings |
|---|---|
| Curves against x | `plot_xy` |
| Bode gain + phase | `plot_panels`, `panels="Gain\|magnitude_db\|Gain (dB);Phase\|phase_deg\|Phase (deg)"`, `x_scale="log"`, `unwrap_phase=true` for a phase table that wraps at +-180 deg |
| Two units, same x | `plot_xy` with `y2_columns` (right axis linear) |
| Shear/moment diagram | `plot_xy`, `fill="zero"`, one member file at a time |
| S-N curve | `plot_xy`, `x_scale="log"`, `y_scale="log"` |
| Spectrum lines / stepped signal | `kind="stem"` (narrow with `x_range`) / `kind="step"` |
| Test points over a curve; pump or system curve with its operating point | `plot_xy` `kind="line,line,scatter"` (one kind per series), or `marker="1200,45.5,duty point"` which rings one point |
| Distribution of one column | `plot_bar`, `mode="histogram"` |
| Compare categories, with a limit | `plot_bar` (grouped/stacked, up to 6 series, `err`, `hlines="250,limit"`) |

`plot_panels` needs 2..6 panels sharing one x.

## 3. Build the inputs

- Give **exactly one** of `data_file` or `series`. `data_file` = a path from the producing tool's `artifacts[]` (`format: "csv"`): `.csv`/`.txt`, header row, comma separated. A wrong column name is refused with the real ones.
- Tables: `filter_response.csv` (`frequency_hz,magnitude_db,phase_deg`); `bode.csv`; `response.csv` (`time_s,input,output`); `sn_curve.csv` (`cycles,amplitude_MPa`); `member_<n>_stations.csv` (`x_m,side,N_N,V_N,M_N_m,...`); `spectrum.csv`; `temperature_vs_time.csv`; `system_curve.csv`; `fit.csv`. Otherwise pass inline `series`.
- `x_column` blank = first column. **`y_columns` blank = every other numeric column**: always name them. A text column (`side`) is refused.
- Inline: `series='[{"name":"gain","x":[1,10],"y":[0,-3]}]'`, plain numbers, equal lengths; bars take text categories in `x` and `"err"`. Inline series suit numbers from several tools.
- **Units**: station CSVs are SI (N, N*m, m). Rescale with `y_factor` / `x_factor` (plotted = factor x column; `y2_factor` right axis; `plot_bar` `y_factor`; a fifth `|1e-3` field per `plot_panels` record): kN*m and mm = `y_factor=1e-3`, `x_factor=1000`; m3/s as m3/h = `x_factor=3600`. Ranges and `hlines` are then in plotted units; the label stays yours ("Moment (kN*m)"). Never retype a column as inline numbers.
- A rise time (10-90 %): `vlines` at t10 and t90, not one line at the target.
- Labels with unit: `x_label="Frequency (Hz)"`. `hlines="250,yield"`, `vlines="1000,cutoff"`, `band="-3,0,passband"`, `x_range`/`y_range="min,max"` and `marker` take plain numbers in axis units (`"-3 dB"` and `"0,10 s"` are refused; the unit goes in the label). `width`/`height` 200..2400 px (PNG 1600 wide).
- **A seconds axis below 1 s gets SI-prefix tick labels** (ms, us), title "Time (s, ticks in ms)". Better: `x_factor=1000`, label "Time (ms)".

## 4. Run, then verify

1. `ok` true; read `warnings` (clipping, padding, decimation, tick unit, scaling, moved or shortened `vlines` labels, unwrapping).
2. `values.points_drawn` vs `points_in` (bars: `bars_drawn`); dense lines are decimated, extremes kept.
3. `data.series[i]`: `y_min`, `y_max`, `points_outside_axes`. Compare extremes with the source tool (max moment vs `w L^2/8`).
4. `data.panels[k].axes.x` and `.y`: `scale`, `min`, `max`. Confirm log axes are log. Fixed ranges count clipped points. With `x_range` the automatic y range follows the window; `y_range` overrides.
5. `unwrap_phase` runs `numpy.unwrap` in data order on every series named `*phase*` (x must ascend); prefer the tool's own unwrapped column (`<signal>.phase_unwrapped_deg` of `spice_simulate`).
6. Histogram: `data.histogram` has `bin_edges`, `counts`, `values`, `below_first_edge`, `above_last_edge`; `sum(counts)` + outside = `values`. Quote edges from `bin_edges`, not ticks.

## 5. Refusals and surprises

- **Log axis with zero or negative data is refused**, naming line and column. The filter table starts at 0 Hz, so a log Bode of it fails: use a linear axis with `x_range`, or `control_frequency` data. Keep dB columns linear.
- The -300 dB floor stretches an automatic gain axis: `y_range="-80,5"`.
- A histogram counts **table rows, not cycles** (the rainflow table merges equal cycles): for cycles use bar mode with `y_columns="weighted_count"`. `plot_bar` fails above 200 categories: use `data.range_histogram` of `fatigue_rainflow` as inline series.
- Bars: same categories in every series; no error bars when stacked. `fill="zero"` needs a linear y axis. **Every bar needs its name**: `plot_bar` widens (default `width` 0) and turns the names 45 or 90 degrees; if a warning says labels were left out, re-plot with fewer categories or a larger `width` before handing over.

## 6. Hand over the picture and report

The default `format="both"` writes `plot.svg` and `plot.png`; the PNG also comes back as an image in the reply (up to 600 kB; `inline_image=false` turns it off). `format="png"` drops the SVG. The PNG path is `data.png_path` (also in `artifacts[]`), size `data.png_width` / `data.png_height`.

1. **Give the full `data.png_path`**, copied exactly, even when the picture shows inline, and say it is a PNG for slides, a report or an email (the file is on the machine of the chat). If they cannot open it: give the folder, the file name and a table.
2. **Say in words what the picture shows**, from the tool's numbers (`data.series[i]`, `data.panels[k].axes`, `data.histogram`, warnings): axes with units and ranges, each curve's start, end and peak, reference lines, the marked point, anything clipped. Quote read-outs from `data.series`, not from the picture; **the title says which case a marked point belongs to** (as installed, or with change X).
3. **Never** hand over only an SVG path, and never write chart code, hand-made SVG, HTML or a text-drawn chart.

If `data.png_path` is null with an `engine.unavailable` warning, the png extra is missing: say so, quote the install command in the warning, give the SVG path and the description. Text outside Latin, Greek and common symbols draws as `?` (a warning counts them).

Report: chart and PNG path; source tool and columns; scales, ranges, labels; checks (points drawn, ranges, extremes vs the source, warnings); limits (picture only, data not checked, unreviewed).
