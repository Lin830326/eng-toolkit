---
description: Simulate an analog circuit or size a converter with ngspice and electric_converter from a verbal description
argument-hint: <circuit description with values, analysis wanted, supply range>
---

First load the `eng-circuit-sim` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-circuit-sim` skill (and `eng-toolkit` for the unit and reporting rules) to simulate this circuit with the eng-toolkit MCP tools:

$ARGUMENTS

Ask for the missing values (source impedance, capacitors, load, Vin range, output-ripple and efficiency targets, device data) before running; never invent part values; write and check the netlist, measure corners and ripple on a settled window, hand-check one number, and say what the device model cannot show.
