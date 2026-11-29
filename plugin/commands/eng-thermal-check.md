---
description: Heat-transfer check (heatsink and junction temperature, insulation, fins, radiation, exchanger, warm-up) with the eng-toolkit tools
argument-hint: <describe the part, heat load, ambient, datasheet thermal data and the limit to meet>
---

First load the `eng-thermal-check` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-thermal-check` skill (and `eng-toolkit` for the unit and reporting rules) to analyse this thermal problem with the eng-toolkit MCP tools:

$ARGUMENTS

If key inputs are missing (datasheet Rth and the temperature rise it is quoted at, junction or surface limit and whether it is the company's own rule or the datasheet maximum, surface finish and emissivity, ambient at the part, orientation, heatsink geometry and mass, fan data), ask for them first; otherwise run the analysis, hand-check one number, use `natural_channel` for fins (not the isolated-plate h), `solve_surface_temperature` for a wall that loses heat by convection and radiation, say that natural-convection results are convection only unless radiation is added, say what is outside the toolkit (fan curves and airflow, a two-lump junction model), and give the report in the user's language.
