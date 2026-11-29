---
description: Structural check (strength, deflection, buckling, vibration) with the eng-toolkit tools
argument-hint: <describe the structure, supports, loads and what to check>
---

First load the `eng-structural-check` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-structural-check` skill (and `eng-toolkit` for the unit and reporting rules) to analyse this structural problem with the eng-toolkit MCP tools:

$ARGUMENTS

If key inputs are missing (supports, load direction, material, allowable stress or limit), ask for them first; otherwise run the analysis, hand-check one number (for a truss also both summed joint loads, `data.applied_total_fx` and `fy`, against your hand totals), and give the report in the user's language. If the description of a load conflicts with the physics (wind or snow on a slope "acts vertically"), say so, show both versions' reactions and ask which is meant; ask for the material before any FEM run; a FEM picture needs the `eng-3d-view` skill too; answer a yes/no question in the first sentence.
