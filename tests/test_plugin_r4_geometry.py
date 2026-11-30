"""Round 4 plugin text of the geometry line: eng-dfm-review and eng-3d-view say what the tools of round 4 made possible.

The text is checked for the instructions a reader needs (the axis, the fitting radius, named highlight groups, the Z-up warning,
complete paths), for its size (7 KiB) and for the tool parameters it names, which must exist in the tool schemas.
"""

import asyncio
from pathlib import Path

import pytest
from fastmcp import Client

from eng_toolkit.gateway.server import gateway

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
DFM = (PLUGIN / "skills" / "eng-dfm-review" / "SKILL.md").read_text(encoding="utf-8")
VIEW = (PLUGIN / "skills" / "eng-3d-view" / "SKILL.md").read_text(encoding="utf-8")
DFM_COMMAND = (PLUGIN / "commands" / "eng-dfm-review.md").read_text(encoding="utf-8")
VIEW_COMMAND = (PLUGIN / "commands" / "eng-3d-view.md").read_text(encoding="utf-8")


def test_the_two_skills_stay_within_seven_kibibytes():
    for name, text in (("eng-dfm-review", DFM), ("eng-3d-view", VIEW)):
        assert len(text.encode("utf-8")) <= 7 * 1024, name


@pytest.mark.parametrize(
    "phrase",
    [
        'tool_axis="all"',
        "the corner verdict depends on the axis",
        "data.axis_summary",
        '"assumed"',
        "A radius you recommend must be one the tool shows fits",
        "data.recommended_tool_radius",
        "max_fitting_radius_mm",
        "min_uncut_depth",
        "constant-section profile",
        "wire EDM",
        "a diameter: write",
        "build bends with `radius` + `turn`",
        'focus="worst"',
        "bend rule did not run",
    ],
)
def test_the_dfm_skill_carries_the_instruction(phrase):
    assert phrase in DFM, phrase


@pytest.mark.parametrize(
    "phrase",
    [
        "If the person names features (bends, holes, ribs), use highlight groups",
        "Z is up in the pictures",
        "ask BEFORE the first `fem_static`",
        "`eng-structural-check`",
        "never shortened with `...`",
        "STL and STEP carry none",
        "plasticity, contact, large displacement",
        "do not offer to run them",
        "bend radius, hole positions and their datum",
        '"worst"',
    ],
)
def test_the_view_skill_carries_the_instruction(phrase):
    assert phrase in VIEW, phrase


def test_the_commands_carry_the_new_steps():
    assert 'tool_axis="all"' in DFM_COMMAND and "data.recommended_tool_radius" in DFM_COMMAND and "counts per axis" in DFM_COMMAND
    assert "named `highlight` groups" in VIEW_COMMAND and "complete and absolute" in VIEW_COMMAND


def test_every_tool_parameter_the_skills_name_exists():
    async def read():
        async with Client(gateway) as client:
            return {t.name: t.input_schema["properties"] for t in await client.list_tools()}

    tools = asyncio.run(read())
    assert "all" in tools["geometry_check_dfm"]["tool_axis"]["description"]
    assert {"focus", "color_by", "highlight"} <= set(tools["geometry_view"])
    assert {"preview", "inline_image", "formats", "density"} <= set(tools["geometry_make_part"])
    # the limit the skill names is a limit of the tool
    from eng_toolkit.domains.geometry import dfm

    assert "min_uncut_depth" in dfm.LIMIT_DEFAULTS["cnc_milling"]
