# Structural analysis (`structures`)

[All domains (English)](../../README.md#domains) · [全部領域（繁體中文）](../../README.zh-TW.md#領域與工具)

## Structural analysis (`structures`)

`structures_section`, `structures_truss`, `structures_frame`, `structures_modal`,
`structures_column` and `structures_stress` provide section properties, 2D/3D trusses,
2D frame statics and modes, Euler/Johnson/secant column estimates, and Mohr/Hooke
stress-strain calculations. Inputs carry units; frame stations and mode shapes are
CSV artifacts. Uses NumPy and Pint only. Linear textbook estimates are unreviewed,
with no design-code or P-delta checks. See [formats, formulas and limits](../structures/design.md).

A refusal that points into a record (nodes, members, supports, loads, member loads, releases and so on) names the record
kind and its number, shows the text received, lists the expected fields in order and gives an example.

`structures_truss` returns the sums of the joint loads given, `data.applied_total_fx` / `fy` (and `fz` in 3D), next to
`data.reaction_total_fx` / `fy` / `fz`, the ids of the loaded joints in `data.loaded_nodes`, and a `data.load_check`
sentence. Compare the applied totals with a hand total: a joint left out of `loads` shows there as a shortfall. The
reactions cannot show it, because they always balance what was applied.

`structures_truss` also takes `member_pressure` (2D): records `member,value,normal|vertical|horizontal,+|-`, for example
`ab,3 kN/m,normal,-`, a line load per length of the member (pressure times truss spacing), perpendicular to the member for
`normal`, lumped half and half to its end joints. `+` for `normal` is the member direction turned 90 degrees counterclockwise (up and
away from a roof, so wind pressing onto the roof is `-`). The resultant is added to `data.applied_total_fx/fy`, and
`data.member_pressure_loads` lists each record's unit vector and resultant. When every applied load has a zero horizontal (or
vertical) component although a loaded joint lies on sloping chords, `structures_truss` and `structures_frame` add a warning
"No horizontal load: ...": wind and snow on a slope act normal to it and have both components, so do not follow a description of such
a load as "vertical" silently; run the normal case and compare the horizontal reaction. Worked hand check in
[the design note](../structures/design.md#loads-on-a-sloped-member-pressure-normal-to-the-surface).

`structures_section` has an `angle` shape (equal or unequal L): `width` and `height` are the two leg lengths, `thickness` is uniform,
optional `root_radius` and `toe_radius` round the inner corner and the inner face of the leg ends. The heel is at (0, 0), the legs run
along +x and +y; `principal_I1`, `principal_I2` and `principal_angle` are returned, and a strut buckles about `principal_I2`. There is no
catalogue of rolled sections (IPE, HEA, HEB, standard angles): take A, I and W from the catalogue when they decide the answer.
