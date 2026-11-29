---
description: Size or check shafts, keys, bearings, gears, bolts, springs, welds, belts and pressure vessels with the machine and mech tools
argument-hint: <element, loads, material, factors, what to find>
---

First load the `eng-machine-design` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-machine-design` skill (and `eng-toolkit` for the unit and reporting rules) to check this machine element with the eng-toolkit MCP tools:

$ARGUMENTS

Ask for the design factor, the numeric service factor (and whether it multiplies bearing loads only), whether the required bearing life is an L10 or another reliability, shaft reliability, material strengths, axial-force direction, head shape, joint efficiency, bolt stiffness ratio and endurance limit before giving a verdict; report shaft and bearing verdicts separately; label every hand step, and say what is outside the toolkit.
