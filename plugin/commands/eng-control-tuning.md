---
description: PI/PID tuning, step response, margins and discretisation of a control loop with the eng-toolkit tools
argument-hint: <describe the plant or datasheet numbers, the spec and the loop rate>
---

First load the `eng-control-tuning` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-control-tuning` skill (and `eng-toolkit` for the unit and reporting rules) to analyse this control loop problem with the eng-toolkit MCP tools:

$ARGUMENTS

If key inputs are missing (plant data and units (V/krpm versus V*s/rad), load inertia and friction, what is the controller output and feedback, rise-time definition, supply voltage and current limit, usual step size, loop rate and delay), ask for them first and give no gains before they are known; otherwise run the analysis (never multiply polynomials by hand; axis titles carry the plotted unit), check the actuator limit by hand, report the phase margin from control_frequency, and give the report in the user's language.
