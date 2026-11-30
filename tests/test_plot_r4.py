"""Round-4 findings of the plot tools (user-acceptance round 3).

* E3-10: ``plot_bar`` left 2 of 5 category names out at the default width; names are now laid out flat, then the chart widens (automatic
  width), then the names turn 45 or 90 degrees; a name is left out only when nothing fits.
* S1-2 / M4 / F1-15: ``x_factor`` / ``y_factor`` (and ``y2_factor``) multiply the plotted values so a column in N*m and m is drawn in kN*m and mm
  without typing the points by hand.
* F3-16 / E4-14: the title of a seconds axis whose ticks carry an SI prefix says so ('Time (s, ticks in ms)').
"""

from __future__ import annotations

import json
import re

import numpy as np
import pytest

from eng_toolkit.domains.plot.bar import bar
from eng_toolkit.domains.plot.panels import panels
from eng_toolkit.domains.plot.xy import xy
from tests.plot_testing import elements, fails, ok, plot_data, svg_text, texts

E3_NAMES = ["cnt8", "cnt8_opt", "add16_beh", "add16_rca (optimized)", "add16_rca (structural)"]  # the categories of the round-3 conversation


def two_series(names: list[str]) -> str:
    n = len(names)
    return json.dumps([{"name": "cells", "x": names, "y": [24 - 3 * (i % 5) for i in range(n)]}, {"name": "unit gates", "x": names, "y": [40 - 4 * (i % 7) for i in range(n)]}])


def category_texts(svg: str, names: list[str]) -> list:
    wanted = set(names)
    return [el for el in elements(svg, "text") if (el.text or "") in wanted]


# ----------------------------------------------------------------------------------------------- bar: every category name is shown (E3-10)


def test_the_e3_categories_are_all_named_at_the_default_width_and_the_chart_widened():
    r = ok(bar, series=two_series(E3_NAMES), format="svg")
    svg = svg_text(r)
    assert sorted(texts(svg)).count("cnt8") == 1
    assert all(name in texts(svg) for name in E3_NAMES)  # 2 of 5 were dropped at 800 px before
    assert not any("left out" in w for w in r.warnings)
    d = plot_data(r)
    assert d["category_layout"]["labels_left_out"] == 0 and d["category_layout"]["label_rotation_deg"] == 0
    assert 800 < d["width"] <= 1200 and d["category_layout"]["width_automatic"] is True
    # independent geometry: a glyph is at most 0.6 em wide (12 px font), so neighbouring names are further apart than half the sum of their widths
    cats = sorted(category_texts(svg, E3_NAMES), key=lambda el: float(el.get("x")))
    for a, b in zip(cats, cats[1:]):
        half = (len(a.text) + len(b.text)) / 2 * 0.6 * 12
        assert float(b.get("x")) - float(a.get("x")) >= half


def test_the_names_do_not_widen_a_chart_that_already_fits_and_a_fixed_width_is_kept():
    few = ok(bar, series=json.dumps([{"name": "a", "x": ["A", "B", "C"], "y": [1, 2, 3]}]), format="svg")
    assert plot_data(few)["width"] == 800 and plot_data(few)["category_layout"]["label_rotation_deg"] == 0
    fixed = ok(bar, series=two_series(E3_NAMES), width=800, format="svg")
    d = plot_data(fixed)
    assert d["width"] == 800 and d["category_layout"]["width_automatic"] is False  # a fixed width is never changed
    assert d["category_layout"]["label_rotation_deg"] == 45  # so the names turn instead
    svg = svg_text(fixed)
    assert all(name in texts(svg) for name in E3_NAMES) and not any("left out" in w for w in fixed.warnings)
    turned = category_texts(svg, E3_NAMES)
    assert len(turned) == 5 and all("rotate(-45" in el.get("transform", "") and el.get("text-anchor") == "end" for el in turned)


def test_ten_long_names_turn_45_degrees_at_the_automatic_width_and_stay_inside_the_picture():
    names = [f"station_{i}_long_name_x" for i in range(10)]
    r = ok(bar, series=two_series(names), x_label="Module", format="svg")
    d = plot_data(r)
    assert d["category_layout"]["label_rotation_deg"] == 45 and d["width"] == 800
    svg = svg_text(r)
    assert all(n in texts(svg) for n in names) and not any("left out" in w for w in r.warnings)
    area = d["plot_area"]
    first = min(category_texts(svg, names), key=lambda el: float(el.get("x")))
    # the first name runs down and to the left from its tick: its far end is still on the canvas
    reach = float(first.get("x")) - len(first.text) * 0.6 * 12 * np.cos(np.radians(45))
    assert reach >= 0
    assert max(float(el.get("y")) for el in category_texts(svg, names)) < d["height"] - 20 - 12


def test_names_too_close_for_45_degrees_are_written_vertically_at_a_narrow_fixed_width():
    names = [f"load case {i}" for i in range(12)]
    r = ok(bar, series=json.dumps([{"name": "a", "x": names, "y": list(range(1, 13))}]), width=300, format="svg")
    d = plot_data(r)
    assert d["category_layout"]["label_rotation_deg"] == 90 and d["category_layout"]["labels_left_out"] == 0
    assert all(n in texts(svg_text(r)) for n in names)


def test_forty_categories_keep_every_name_at_an_automatic_width_and_200_leave_some_out_with_a_warning_naming_them():
    forty = [f"load case {i}" for i in range(40)]
    r = ok(bar, series=two_series(forty), format="svg")
    assert all(n in texts(svg_text(r)) for n in forty) and not any("left out" in w for w in r.warnings)
    assert plot_data(r)["width"] <= 1600
    many = [f"load case {i}" for i in range(200)]
    r = ok(bar, series=two_series(many), format="svg")
    left_out = [w for w in r.warnings if "left out" in w]
    assert len(left_out) == 1 and re.search(r"\d+ of 200 category labels were left out \('load case", left_out[0])
    d = plot_data(r)
    assert d["width"] == 1600 and d["category_layout"]["label_rotation_deg"] == 90
    assert len(d["category_labels_shown"]) == 200 - d["category_layout"]["labels_left_out"] > 0
    assert d["categories"] == many  # every name stays in the data


def test_a_single_long_category_name_is_not_turned():
    r = ok(bar, series=json.dumps([{"name": "a", "x": ["one single category"], "y": [3]}]), format="svg")
    assert plot_data(r)["category_layout"]["label_rotation_deg"] == 0 and "one single category" in texts(svg_text(r))


def test_the_width_zero_default_is_an_explicit_choice_and_800_stays_800():
    a = ok(bar, series=two_series(E3_NAMES), width=0, format="svg")
    b = ok(bar, series=two_series(E3_NAMES), format="svg")
    assert plot_data(a)["width"] == plot_data(b)["width"] > 800
    fails(bar, "input.out_of_range", "width", series=two_series(E3_NAMES), width=100)


# ----------------------------------------------------------------------------------------------- style factors (S1-2, M4, F1-15)

N_M = np.array([0.0, 1.5e3, 4.2e3, 7.0e3, 5.1e3, 0.0])  # a moment in N*m
STATION_M = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])  # station in m


def station_csv(tmp_path) -> str:
    path = tmp_path / "stations.csv"
    path.write_text("station_m,moment_nm\n" + "\n".join(f"{float(x)!r},{float(y)!r}" for x, y in zip(STATION_M, N_M)) + "\n", encoding="utf-8")
    return str(path)


def test_y_factor_draws_a_moment_in_n_m_as_kn_m_and_x_factor_a_station_in_m_as_mm(tmp_path):
    r = ok(xy, data_file=station_csv(tmp_path), x_column="station_m", y_columns="moment_nm", y_factor=1e-3, x_factor=1000, x_label="Station (mm)", y_label="Moment (kN*m)", format="svg")
    d = plot_data(r)
    s = d["series"][0]
    assert s["y_max"] == pytest.approx(7.0) and s["y_min"] == pytest.approx(0.0)  # 7000 N*m / 1000 = 7 kN*m: hand calculation
    assert s["x_max"] == pytest.approx(5000.0)  # 5 m = 5000 mm
    ya = d["panels"][0]["axes"]["y"]
    assert ya["max"] >= 7.0 and ya["max"] < 10  # the axis follows the plotted unit
    assert d["scaling"]["y_factor"] == 1e-3 and d["scaling"]["x_factor"] == 1000
    assert any("style factors applied" in w for w in r.warnings)
    assert "Moment (kN*m)" in texts(svg_text(r))  # the title stays the caller's
    plain = ok(xy, data_file=station_csv(tmp_path), x_column="station_m", y_columns="moment_nm", format="svg")
    assert "scaling" not in plot_data(plain) and plot_data(plain)["series"][0]["y_max"] == pytest.approx(7000.0)  # the data file itself is unchanged


def test_factors_apply_to_inline_series_error_bars_hlines_in_plotted_units_and_the_right_axis():
    inline = json.dumps([{"name": "q", "x": [0, 1, 2], "y": [0.0005, 0.0010, 0.0015]}, {"name": "h", "x": [0, 1, 2], "y": [10.0, 20.0, 30.0]}])
    r = ok(xy, series=inline, y2_columns="h", y_factor=3600, y2_factor=0.1, y_label="Flow (m3/h)", y2_label="Head (kPa)", hlines="5,limit", format="svg")
    d = plot_data(r)
    by = {s["name"]: s for s in d["series"]}
    assert by["q"]["y_max"] == pytest.approx(5.4) and by["h"]["y_max"] == pytest.approx(3.0)  # 0.0015 m3/s x 3600 = 5.4 m3/h; 30 x 0.1
    assert d["panels"][0]["axes"]["y"]["max"] >= 5.4
    assert d["panels"][0]["reference_lines"]["hlines"][0]["value"] == 5.0  # reference lines are given in plotted units
    b = ok(bar, series=json.dumps([{"name": "load", "x": ["a", "b"], "y": [2000, -3000], "err": [100, 200]}]), y_factor=1e-3, format="svg")
    series = plot_data(b)["series"][0]
    assert series["values"] == pytest.approx([2.0, -3.0]) and series["err"] == pytest.approx([0.1, 0.2])
    flipped = ok(bar, series=json.dumps([{"name": "load", "x": ["a"], "y": [2000], "err": [100]}]), y_factor=-1e-3, format="svg")
    assert plot_data(flipped)["series"][0]["values"] == pytest.approx([-2.0]) and plot_data(flipped)["series"][0]["err"] == pytest.approx([0.1])  # a half width stays positive


def test_panels_take_x_factor_and_a_factor_per_panel(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text("t_s,v_v,i_a\n" + "\n".join(f"{t},{2 * t},{0.5 * t}" for t in (0.0, 0.01, 0.02, 0.03)) + "\n", encoding="utf-8")
    r = ok(panels, panels="Voltage|v_v|V;Current|i_a|mA|linear|1000", data_file=str(path), x_column="t_s", x_factor=1000, x_label="Time (ms)", format="svg")
    d = plot_data(r)
    by = {s["name"]: s for s in d["series"]}
    assert by["v_v"]["x_max"] == pytest.approx(30.0) and by["v_v"]["y_max"] == pytest.approx(0.06)  # unchanged y
    assert by["i_a"]["y_max"] == pytest.approx(15.0)  # 0.015 A x 1000 = 15 mA
    assert d["scaling"]["y_factors"] == [1.0, 1000.0] and d["scaling"]["x_factor"] == 1000


def test_factor_refusals_name_the_parameter():
    inline = json.dumps([{"name": "a", "x": [0, 1], "y": [1, 2]}])
    fails(xy, "input.invalid", "y_factor", series=inline, y_factor=0)
    fails(xy, "input.invalid", "x_factor", series=inline, x_factor=True)
    fails(xy, "input.out_of_range", "y_factor", series=inline, y_factor=1e31)
    fails(xy, "input.out_of_range", "series/0/y", series=json.dumps([{"name": "a", "x": [0, 1], "y": [1e90, 2]}]), y_factor=1e30)
    fails(bar, "input.invalid", "y_factor", mode="histogram", series=json.dumps([{"name": "a", "y": [1, 2, 3, 4]}]), y_factor=2)
    fails(panels, "input.invalid", "panels/1", panels="A|a|u;B|a|u|linear|0", series=json.dumps([{"name": "a", "x": [0, 1], "y": [1, 2]}]))


def test_a_log_axis_sees_the_scaled_values():
    inline = json.dumps([{"name": "a", "x": [1, 10, 100], "y": [1, 10, 100]}])
    r = ok(xy, series=inline, y_scale="log", y_factor=1e-3, format="svg")
    assert plot_data(r)["panels"][0]["axes"]["y"]["min"] == pytest.approx(1e-3)


# ----------------------------------------------------------------------------------------------- seconds titles (F3-16, E4-14)


@pytest.mark.parametrize(
    ("label", "shown"),
    [("Time (s)", "Time (s, ticks in ms)"), ("Time [s]", "Time [s, ticks in ms]"), ("Time, s", "Time, s (ticks in ms)")],
)
def test_the_title_of_a_seconds_axis_with_ms_ticks_names_the_tick_unit(label, shown):
    x = np.linspace(0.0, 0.05, 11)
    r = ok(xy, series=json.dumps([{"name": "v", "x": x.tolist(), "y": (x * 100).tolist()}]), x_label=label, format="svg")
    ax = plot_data(r)["panels"][0]["axes"]["x"]
    assert ax["tick_labels"][:3] == ["0 ms", "10 ms", "20 ms"] and ax["si_prefix"]["unit"] == "ms"  # the ticks are in ms (50 ms / 5)
    assert ax["title_shown"] == shown and shown in texts(svg_text(r))
    assert label not in texts(svg_text(r))
    assert any(shown in w for w in r.warnings)


def test_a_title_without_seconds_or_a_range_of_seconds_is_left_alone():
    x = np.linspace(0.0, 0.05, 11)
    r = ok(xy, series=json.dumps([{"name": "v", "x": x.tolist(), "y": x.tolist()}]), x_label="Zeit in Sekunden", format="svg")
    assert "title_shown" not in plot_data(r)["panels"][0]["axes"]["x"] and "Zeit in Sekunden" in texts(svg_text(r))
    r = ok(xy, series=json.dumps([{"name": "v", "x": [0, 2, 4], "y": [1, 2, 3]}]), x_label="Time (s)", format="svg")
    assert "title_shown" not in plot_data(r)["panels"][0]["axes"]["x"] and "Time (s)" in texts(svg_text(r))


def test_panels_rewrite_the_shared_x_title_and_a_seconds_y_title():
    x = np.linspace(0.0, 0.05, 11)
    inline = json.dumps([{"name": "a", "x": x.tolist(), "y": (x * 2).tolist()}, {"name": "b", "x": x.tolist(), "y": x.tolist()}])
    r = ok(panels, panels="A|a|V;B|b|Delay (s)", series=inline, x_label="Time (s)", format="svg")
    t = texts(svg_text(r))
    assert "Time (s, ticks in ms)" in t and "Delay (s, ticks in ms)" in t
