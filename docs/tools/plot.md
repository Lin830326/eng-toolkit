# Charts (SVG, PNG) (`plot`)

[All domains (English)](../../README.md#domains) · [全部領域（繁體中文）](../../README.zh-TW.md#領域與工具)

## Charts of tables (`plot`, SVG or PNG)

`plot_xy`, `plot_panels` and `plot_bar` turn tables — the CSV artifacts of the other
tools (`filter_response.csv`, frame stations, channel profiles, rainflow cycles) or
inline JSON series — into deterministic, self-contained SVG charts and a PNG (`plot.png`, 1600 px wide, path in
`data.png_path`). `format` is `both` (default), `svg` or `png`; the PNG needs the `png` extra, and without it the tool
returns the SVG with a warning. Chart types: line, scatter,
step and stem plots with log axes, a right axis, reference lines, a shaded band and
fill to zero; 2-6 stacked panels sharing x (Bode magnitude + phase); grouped or
stacked bars and histograms. Every label is escaped plain text, the SVG has no
scripts or external references, and `plot_data.json` records the ticks and the
data-to-pixel mapping. Large series are min/max decimated with extrema kept. NumPy
only; results are unreviewed. See [layout, caps, escaping and limits](../plot/design.md).

The PNG also comes back as an image block in the reply (`inline_image`, default true) when it is at most 600 kB; a larger
PNG is not attached and a warning says so. `geometry_view` and `fem_view` do the same.

`unwrap_phase=true` (`plot_xy`, `plot_panels`; default false) unwraps every series whose name contains `phase`, in data
order, so a Bode phase that passes -180° is drawn without the jump to +180°. A warning names each series with its range
before and after.

Tick labels: a linear axis in seconds whose largest value is below 1 s gets labels in `ms`, `us`, `ns` or `ps`; the data
and the axis range stay in seconds. The drawn axis title then names the tick unit: `Time (s)` becomes `Time (s, ticks in ms)`
(`Time [s]` and `Time, s` likewise; `data.axes.*.title_shown` holds the new title) and a warning says so. A log axis that would mix plain and
exponent labels uses `k`, `M`, `G` instead (`10k, 100k, 1M`).

With `x_range` the automatic y range follows the data inside that window (a start-up transient outside it no longer flattens a
zoomed steady state); `y_range` overrides it. Labels of close `vlines` are placed on different rows (top, bottom, further in) and, if
that is not enough, shortened; a warning says so and `data.vline_labels` lists what was drawn.

`plot_bar` takes `hlines` (`"value,label;..."`, at most 10): dashed limit lines across the bars, for example an allowable
value. With a fixed `y_range`, a line outside the range is not drawn and a warning says so.

`x_factor`, `y_factor` and `y2_factor` (`plot_xy`; default 1) multiply the plotted values: the plotted value is the factor times
the column value, for data files and inline series alike, and the file is not changed. Example: a station table in N*m and m
drawn in kN*m and mm needs `y_factor=1e-3`, `x_factor=1000` and the axis titles `Moment (kN*m)` and `Station (mm)`; a flow
column in m3/s drawn in m3/h needs `x_factor=3600`. The axis titles stay the caller's. `x_range`, `y_range`, `hlines`,
`vlines`, `band` and `marker` are in plotted units; `y_factor` applies to the left axis and `y2_factor` to the series in
`y2_columns`. `plot_panels` takes `x_factor` for the shared x axis and an optional fifth field in each panel record
(`title|y_columns|y_label|y_scale|y_factor`). `plot_bar` takes `y_factor` (values and error bars; bar mode only). A zero,
a non-number or a factor outside 1e-30 to 1e30 is refused at the parameter; `data.scaling` and a warning state what was applied.

`plot_bar` category names are never left out silently. `width` 0 (default) means automatic: 800 px, and wider (up to 1200 px)
when the flat names then fit, else the names turn 45 degrees (vertical when 45 does not fit), with the chart widening up to 1600 px
for many categories. A `width` given by the caller is never changed; the names turn instead. A name is left out only when
nothing fits (more than about 90 categories, or a narrow fixed width), and then the warning lists the names. `data.category_layout`
holds `label_rotation_deg`, `width_px`, `width_automatic` and `labels_left_out`.
