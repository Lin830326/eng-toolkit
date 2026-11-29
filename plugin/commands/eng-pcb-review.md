---
description: Review a KiCad board and schematic for fabrication with DRC, ERC, board facts, a board picture and gerber and drill export
argument-hint: <path to .kicad_pcb and .kicad_sch, the fab's capability sheet>
---

First load the `eng-pcb-review` skill (and `eng-toolkit`) with the Skill tool, before calling any `mcp__eng-toolkit__` tool.

Use the `eng-pcb-review` skill (and `eng-toolkit` for the unit and reporting rules) to review this KiCad design with the eng-toolkit MCP tools:

$ARGUMENTS

Say which file is the board, the schematic and the project; ask for the fab's written capability sheet first if there is none; take facts (layer count, drill, clearance) from the tools and the file, not from questions; separate real findings from library-visibility noise (`library_warnings`), read a count flagged `at_kicad_limit` as "at least", and never call a missing connection (`unconnected_count`) part of `error_count`; end with a checklist verdict that agrees with your own table (every row passes = can send, questions to the fab are caveats); the gerber export is one zip with drill and job file, and a picture of the board is `pcb_export` with `export="png"`.
