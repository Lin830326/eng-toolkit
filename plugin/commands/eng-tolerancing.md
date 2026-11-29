---
description: ISO 286 fits, bearing seat fits, tolerance stack-ups, true position and form error with the metrology tools
argument-hint: <mating parts, sizes, fit or chain, limits>
---

First load the `eng-tolerancing` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-tolerancing` skill (and `eng-toolkit` for the unit and reporting rules) to analyse this fit or tolerance chain with the eng-toolkit MCP tools:

$ARGUMENTS

For a bearing use `metrology_fit_limits` with `bearing_ring` (ring tolerance, warm limits), not the table fit alone; a light-alloy housing needs a tighter outer-ring fit, never looser; quote result_mean for asymmetric chains; separate calculation from judgement.
