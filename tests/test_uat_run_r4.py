"""Round-4 changes of the acceptance runner (scripts/uat_run.py): result summaries, language rule, --only globs. No model is called."""

from __future__ import annotations

import importlib.util
import json
import sys
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_runner():
    spec = importlib.util.spec_from_file_location("uat_run_r4", ROOT / "scripts" / "uat_run.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["uat_run_r4"] = module
    spec.loader.exec_module(module)
    return module


def stream(*events):
    return "\n".join(json.dumps(e) for e in events)


def tool_use(call_id, name):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": call_id, "name": name, "input": {"x": 1}}]}}


def tool_result(call_id, content, **extra):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": call_id, "content": content, **extra}]}}


def test_each_tool_result_records_its_content_types_and_the_first_200_characters_of_text():
    runner = load_runner()
    long_text = "a" * 150 + "b" * 150
    out = stream(
        tool_use("t1", "mcp__eng-toolkit__plot_xy"),
        tool_result("t1", [{"type": "text", "text": long_text}, {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]),
        tool_use("t2", "mcp__eng-toolkit__calc_pump_power"),
        tool_result("t2", "plain string result", is_error=True),
        tool_use("t3", "Skill"),
        {"type": "result", "result": "done"},
    )
    text, tools, _artifacts, _result = runner.parse_stream(out)
    assert text == "done"
    first, second, third = tools
    assert first["result"]["content_types"] == ["text", "image"], "an image block must be visible to the judge"
    assert first["result"]["text_head"] == long_text[:200] and len(first["result"]["text_head"]) == 200
    assert second["result"] == {"content_types": ["text"], "text_head": "plain string result", "is_error": True}
    assert "result" not in third, "a call whose result never arrived has no summary"


def test_a_result_without_a_matching_call_does_not_break_parsing():
    runner = load_runner()
    _text, tools, _a, _r = runner.parse_stream(stream(tool_result("unknown", [{"type": "text", "text": "x"}])))
    assert tools == []


def test_persona_prompt_fixes_the_persons_language_and_stays_short():
    runner = load_runner()
    prompt = runner.SIM_PROMPT
    assert "You write in the language of your persona description and never change language" in prompt
    assert len(prompt) < 2600


def test_the_assistant_gets_no_language_line_of_its_own():
    runner = load_runner()
    args = Namespace(assistant="haiku", no_plugin=False)
    for turn in (0, 1):
        cmd = runner.assistant_command(args, Path("mcp.json"), "session-id", turn, "hello")
        assert cmd[-2:] == ["--", "hello"]
        assert not [c for c in cmd if "system-prompt" in c], "the language rule comes from the server instructions, not the harness"
        assert "Reply in the language" not in " ".join(cmd)
    assert "--session-id" in runner.assistant_command(args, Path("m"), "s", 0, "x")
    assert "--resume" in runner.assistant_command(args, Path("m"), "s", 1, "x")


@pytest.fixture()
def scenario_files(tmp_path):
    names = ["H1_nano_carrier_fab", "H3_runway_beam", "E1_stickhub", "E2_ce_amplifier_bode", "C1_heatsink"]
    folder = tmp_path / "uat" / "scenarios"
    folder.mkdir(parents=True)
    paths = []
    for name in names:
        path = folder / f"{name}.json"
        path.write_text("{}", encoding="utf-8")
        paths.append(path)
    return paths


def stems(paths):
    return [p.stem for p in paths]


def test_only_accepts_ids_prefixes_and_globs(scenario_files):
    runner = load_runner()
    pick = runner.select_scenarios
    assert stems(pick(scenario_files, "H1_nano_carrier_fab")[0]) == ["H1_nano_carrier_fab"]
    assert stems(pick(scenario_files, "H1,E2")[0]) == ["H1_nano_carrier_fab", "E2_ce_amplifier_bode"]
    assert stems(pick(scenario_files, "H*")[0]) == ["H1_nano_carrier_fab", "H3_runway_beam"]
    assert stems(pick(scenario_files, "E[12]_*")[0]) == ["E1_stickhub", "E2_ce_amplifier_bode"]
    assert stems(pick(scenario_files, "*_heatsink")[0]) == ["C1_heatsink"]
    assert stems(pick(scenario_files, "uat/scenarios/H*.json")[0]) == ["H1_nano_carrier_fab", "H3_runway_beam"]
    assert stems(pick(scenario_files, "H1_nano_carrier_fab.json,H1")[0]) == ["H1_nano_carrier_fab"], "a file name, and no duplicates"
    chosen, missing = pick(scenario_files, "H1,X9,Z*")
    assert stems(chosen) == ["H1_nano_carrier_fab"] and missing == ["X9", "Z*"]


def test_only_accepts_windows_separators_in_a_glob(scenario_files):
    runner = load_runner()
    chosen, missing = runner.select_scenarios(scenario_files, "uat\\scenarios\\E*.json")
    assert stems(chosen) == ["E1_stickhub", "E2_ce_amplifier_bode"] and not missing


def test_only_glob_on_disk_adds_files_the_default_list_lacks(tmp_path, monkeypatch):
    runner = load_runner()
    other = tmp_path / "extra" / "Q1_other.json"
    other.parent.mkdir()
    other.write_text("{}", encoding="utf-8")
    chosen, missing = runner.select_scenarios([], (tmp_path / "extra" / "Q*.json").as_posix())
    assert [p.name for p in chosen] == ["Q1_other.json"] and not missing


def test_the_repository_scenarios_can_be_selected_by_glob():
    runner = load_runner()
    files = sorted((ROOT / "uat" / "scenarios").glob("*.json"))
    chosen, missing = runner.select_scenarios(files, "H*")
    assert sorted(p.name.split("_")[0] for p in chosen) == sorted(f"H{i}" for i in range(1, 15)) and not missing


def test_a_run_records_results_in_transcript_json_without_calling_a_model(tmp_path, monkeypatch):
    runner = load_runner()
    scenario = tmp_path / "Z9_fake.json"
    scenario.write_text(json.dumps({"id": "Z9_fake", "persona": "a student, writes in English", "goal": "g", "opening": "hello",
                                    "facts": {}, "files": {}, "max_turns": 2}), encoding="utf-8")
    assistant_out = stream(
        tool_use("t1", "mcp__eng-toolkit__plot_xy"),
        tool_result("t1", [{"type": "text", "text": '{"ok": true}'}, {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]),
        {"type": "result", "result": "here is the chart", "num_turns": 2, "total_cost_usd": 0},
    )
    calls = []

    def fake_run(cmd, timeout, cwd=None):
        calls.append(cmd)
        if "stream-json" in cmd:
            return SimpleNamespace(stdout=assistant_out, stderr="")
        return SimpleNamespace(stdout="<DONE> satisfied", stderr="")

    monkeypatch.setattr(runner, "run", fake_run)
    args = Namespace(out=str(tmp_path / "out"), assistant="haiku", user="sonnet", no_plugin=False, timeout=5, tag="t")
    sid, turns, _renders, _skills = runner.scenario_run(scenario, args)
    assert (sid, turns) == ("Z9_fake", 1)
    saved = json.loads((tmp_path / "out" / "Z9_fake" / "transcript.json").read_text(encoding="utf-8"))
    tool = saved["turns"][0]["tools"][0]
    assert tool["result"]["content_types"] == ["text", "image"] and tool["result"]["text_head"] == '{"ok": true}'
    assert "plot_xy [image]" in (tmp_path / "out" / "Z9_fake" / "transcript.md").read_text(encoding="utf-8")
    persona_call = next(c for c in calls if "stream-json" not in c)
    assert "never change language" in persona_call[-1]
