"""Round-6 findings of ``plot_xy`` (user-acceptance round 4).

* F4-4: the labels of vertical lines 25 Hz apart overlapped; they are now staggered in height (then shortened) and never dropped silently.
* E4: with ``x_range`` the automatic y range used all the data, so a small steady-state signal in a zoomed window was flattened by a start-up
  transient outside it; the automatic y range now follows the data inside the window (a given ``y_range`` is kept).
"""

from __future__ import annotations

import json
import math

from eng_toolkit.domains.plot.panels import panels
from eng_toolkit.domains.plot.xy import xy
from tests.plot_testing import elements, ok, plot_data, svg_text

EM = 0.6 * 11  # one ASCII character of an 11 px label, by hand (0.6 em)


def ref_label_boxes(svg: str) -> dict[str, tuple[float, float, float, float]]:
    """Label box (x0, y0, x1, y1) of every 11 px text, from its anchor and baseline: 10 px above, 2 px below, 0.6 em per character."""
    out = {}
    for el in elements(svg, "text"):
        if el.get("font-size") != "11":
            continue
        w = EM * len(el.text)
        x = float(el.get("x"))
        x0 = x - w if el.get("text-anchor") == "end" else x
        y = float(el.get("y"))
        out[el.text] = (x0, y - 10, x0 + w, y + 2)
    return out


def disjoint(boxes: list[tuple[float, float, float, float]]) -> bool:
    return not any(a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1] for i, a in enumerate(boxes) for b in boxes[i + 1:])


def spectrum(n: int = 1501) -> str:
    return json.dumps([{"name": "amp", "x": list(range(n)), "y": [1.0 if i % 100 == 0 else 0.1 for i in range(n)]}])


# ---------------------------------------------------------------------------------------------------------- vertical-line labels


def test_labels_of_lines_25_hz_apart_do_not_overlap_and_none_is_lost():
    # the F4 case: 1x = 24.67 Hz, 2x = 49.33 Hz, mains 50 Hz on a 0..1500 Hz axis (about 0.5 px per Hz: the lines are 12 px and 0.3 px apart)
    r = ok(xy, series=spectrum(), vlines="24.67,1x;49.33,2x;50,50 Hz", x_range="0,1500", format="svg")
    boxes = ref_label_boxes(svg_text(r))
    assert set(boxes) == {"1x", "2x", "50 Hz"}  # all three labels are drawn
    assert disjoint(list(boxes.values()))
    d = plot_data(r)
    info = d["vline_labels"]
    assert [i["shown"] for i in info] == ["1x", "2x", "50 Hz"]
    assert any(i["row"] or i["side"] == "bottom" for i in info)  # at least one label had to leave the first slot
    pa = d["panels"][0]["plot_area"]
    for x0, y0, x1, y1 in boxes.values():
        assert pa["x0"] <= x0 and x1 <= pa["x0"] + pa["width"] and pa["y0"] <= y0 and y1 <= pa["y0"] + pa["height"]


def test_a_label_is_not_struck_through_by_another_line_when_a_free_spot_exists():
    # two lines 25 Hz apart on 0..250 Hz: the label of the first one sits to its left, so the second line does not cross it
    r = ok(xy, series=spectrum(251), vlines="100,aaaa;125,bbbb", x_range="0,250", format="svg")
    svg = svg_text(r)
    boxes = ref_label_boxes(svg)
    xs = sorted(float(el.get("x1")) for el in elements(svg, "line") if el.get("stroke-dasharray") == "6 4")
    assert len(xs) == 2
    for x0, _, x1, _ in boxes.values():
        assert not any(x0 < v < x1 for v in xs)


def test_many_close_lines_with_long_labels_are_staggered_or_shortened_never_dropped():
    lines = ";".join(f"{100 + 5 * k},resonance {k}" for k in range(8))  # 8 lines, 5 Hz apart, 11-character labels
    r = ok(xy, series=spectrum(), vlines=lines, x_range="0,1500", format="svg")
    boxes = ref_label_boxes(svg_text(r))
    assert len(boxes) == 8 and disjoint(list(boxes.values()))
    d = plot_data(r)
    assert all(i["shown"] for i in d["vline_labels"])
    assert any("moved" in w or "shortened" in w for w in r.warnings)  # the tool says what it did
    assert not any("left out" in w for w in r.warnings)


def test_a_lone_label_keeps_its_first_slot_and_says_nothing():
    r = ok(xy, series=spectrum(), vlines="500,cutoff", x_range="0,1500", format="svg")
    info = plot_data(r)["vline_labels"]
    assert info == [{"value": 500.0, "label": "cutoff", "shown": "cutoff", "row": 0, "side": "top"}]
    assert not any("moved" in w or "shortened" in w for w in r.warnings)


# ------------------------------------------------------------------------------------------------------ y range inside the x window


def ramp() -> str:
    return json.dumps([{"name": "r", "x": list(range(11)), "y": [10 * i for i in range(11)]}])  # y = 10 x for x = 0..10


def y_axis(r) -> dict:
    return plot_data(r)["panels"][0]["axes"]["y"]


def span(ax: dict) -> tuple[float, float]:
    return round(ax["min"], 9), round(ax["max"], 9)


def padded_to_ticks(ax: dict, lo: float, hi: float) -> tuple[float, float]:
    step = ax["ticks"][1] - ax["ticks"][0]
    return round(math.floor(lo / step + 1e-9) * step, 9), round(math.ceil(hi / step - 1e-9) * step, 9)


def test_the_automatic_y_range_follows_the_window_including_the_edge_crossings():
    # window 2.5..7.5: points x = 3..7 give y = 30..70; the line crosses the edges at y = 25 and y = 75 (10 x by hand)
    r = ok(xy, series=ramp(), x_range="2.5,7.5", format="svg")
    ax = y_axis(r)
    assert span(ax) == padded_to_ticks(ax, 25.0, 75.0)
    assert ax["max"] < 100 and ax["min"] > 0  # the whole file would give 0..100
    s = plot_data(r)["series"][0]
    assert s["points_outside_y_axis"] == 0 and s["points_outside_x_window"] == 6  # x = 0, 1, 2 and 8, 9, 10
    assert not any("outside the axis range" in w or "outside the y axis" in w for w in r.warnings)


def test_a_small_signal_after_a_transient_is_not_flattened():
    # E4 case in miniature: 1000 for x <= 10 (start-up), then 2 / 3 alternating; window 40..60 holds only 2 and 3
    x = list(range(101))
    y = [1000.0 if i <= 10 else 2.0 + i % 2 for i in x]
    series = json.dumps([{"name": "i", "x": x, "y": y}])
    r = ok(xy, series=series, x_range="40,60", format="svg")
    ax = y_axis(r)
    assert span(ax) == padded_to_ticks(ax, 2.0, 3.0)
    assert ax["max"] <= 3.5
    full = ok(xy, series=series, format="svg")
    assert y_axis(full)["max"] >= 1000  # without a window nothing changes


def test_a_given_y_range_is_kept_exactly_and_clipping_is_counted_inside_the_window_only():
    r = ok(xy, series=ramp(), x_range="2.5,7.5", y_range="0,50", format="svg")
    ax = y_axis(r)
    assert (ax["min"], ax["max"]) == (0.0, 50.0)
    s = plot_data(r)["series"][0]
    assert s["points_outside_y_axis"] == 2  # x = 6, 7 (y = 60, 70) lie inside the window but above 50
    assert any("2 of 11 points" in w and "inside the x range" in w for w in r.warnings)


def test_the_right_axis_and_stacked_panels_follow_the_window_too():
    series = json.dumps([{"name": "a", "x": list(range(11)), "y": [10 * i for i in range(11)]},
                         {"name": "b", "x": list(range(11)), "y": [1000 - 100 * i for i in range(11)]}])
    r = ok(xy, series=series, y2_columns="b", x_range="4,6", format="svg")
    axes = plot_data(r)["panels"][0]["axes"]
    assert span(axes["y"]) == padded_to_ticks(axes["y"], 40.0, 60.0)
    assert span(axes["y2"]) == padded_to_ticks(axes["y2"], 400.0, 600.0)  # 1000 - 100 x at x = 6 and 4


def test_a_window_with_no_data_falls_back_to_all_data_and_says_so():
    r = ok(xy, series=ramp(), x_range="20,30", format="svg")
    assert y_axis(r)["max"] >= 100
    assert any("no data lie inside x_range" in w for w in r.warnings)


def test_plot_panels_follow_the_window_in_every_panel():
    xs = list(range(11))
    series = json.dumps([{"name": "a", "x": xs, "y": [10 * i for i in xs]}, {"name": "c", "x": xs, "y": [i * i for i in xs]}])
    p = ok(panels, series=series, panels="|a;|c", x_range="4,6", format="svg")
    pa = plot_data(p)["panels"]
    assert span(pa[0]["axes"]["y"]) == padded_to_ticks(pa[0]["axes"]["y"], 40.0, 60.0)  # 10 x at x = 4 and 6
    assert span(pa[1]["axes"]["y"]) == padded_to_ticks(pa[1]["axes"]["y"], 16.0, 36.0)  # x squared at x = 4 and 6
