"""fem_static `probe`: the stress and displacement at chosen points, against beam theory on the 100 x 10 x 10 mm cantilever.

Material E = 210000 MPa, nu = 0.3; P = 1 kN along -z at x = 100 mm; I = 10 * 10^3 / 12 = 833.33 mm^4, A = 100 mm^2.
At x = 50 mm the bending moment is M = P * 50 = 50000 N*mm, so the top face (z = 10 mm, c = 5 mm) carries sigma = M c / I = 300 MPa (tension).
At mid-depth (z = 5 mm) the bending stress is zero and the parabolic shear stress is tau = 3 V / (2 A) = 3 * 1000 / 200 = 15 MPa, so von Mises =
sqrt(3) * 15 = 25.98 MPa (a square section is a few percent lower than this narrow-section parabola).  The tip deflection at the neutral axis is Euler-Bernoulli + shear = 1.9193 mm (tests/test_fem_real.py).
Skipped when OCP, Gmsh or CalculiX is absent.
"""

import math

import pytest

pytest.importorskip("OCP", reason="OCP is not installed; run: uv sync --extra cad")

from eng_toolkit import external as X
from eng_toolkit.domains.fem import tools as T
from eng_toolkit.external_catalog import CCX, GMSH
from tests import cad_fixtures as cad

pytestmark = [
    pytest.mark.skipif(X.locate(GMSH)[0] is None, reason="Gmsh is not installed"),
    pytest.mark.skipif(X.locate(CCX)[0] is None, reason="CalculiX is not installed"),
]

FREE_ROOT = "x = 0 mm : ux uz; point(0 mm, 5 mm, 0 mm) : uy; point(0 mm, 5 mm, 10 mm) : uy"
TOP, MIDDLE, TIP = "point(50 mm, 5 mm, 10 mm)", "point(50 mm, 5 mm, 5 mm)", "point(100 mm, 5 mm, 5 mm)"


def cantilever(tmp_path, size="2.5 mm", probe="", name="beam.step"):
    model = str(cad.write_step(cad.box(0, 0, 0, 100, 10, 10), tmp_path / name))
    return T.static(model_path=model, element_size=size, youngs_modulus="210000 MPa", poisson_ratio=0.3, supports=FREE_ROOT,
                    loads="force (0 N, 0 N, -1 kN) on x = 100 mm", probe=probe)


def value(result, name):
    return result.values[name].quantity


def test_probe_reads_the_bending_shear_and_deflection_of_a_cantilever(tmp_path):
    r = cantilever(tmp_path, probe=f"{TOP}; {MIDDLE}; {TIP}")
    assert r.ok, r.error
    top, middle, tip = r.data["probes"]
    # top face: M c / I = 300 MPa, tension; the shear stress is zero on a free face
    assert top["stress_mpa"]["sxx"] == pytest.approx(300.0, rel=0.02)
    assert value(r, "probe_1_von_mises") == pytest.approx(300.0, rel=0.02)
    # mid-depth: no bending stress, tau = 3 V / (2 A) = 15 MPa, von Mises = sqrt(3) tau; that parabola is the narrow-section value, a square
    # section carries about 8 % less at its centre (measured 23.9 MPa), so the tolerance is 12 %
    assert abs(middle["stress_mpa"]["sxx"]) < 10.0
    assert value(r, "probe_2_von_mises") == pytest.approx(math.sqrt(3) * 15.0, rel=0.12)
    # tip, neutral axis: Euler-Bernoulli plus shear (1.9193 mm), the root being free to contract
    assert tip["displacement_mm"][2] == pytest.approx(-1.919333, rel=0.005)
    assert value(r, "probe_3_displacement") == pytest.approx(1.919333, rel=0.005)
    assert r.values["probe_1_von_mises"].unit == "megapascal" and r.values["probe_3_displacement"].unit == "millimeter"
    for item in (top, middle, tip):
        assert item["method"] == "tetrahedron" and item["nearest_distance_mm"] < 2.5
        low, high = item["von_mises_spread_mpa"]
        assert 0 <= low <= high
    assert "probe_note" in r.data and "half the element size" in r.data["probe_note"]


def test_probe_at_two_element_sizes_answers_is_it_converged(tmp_path):
    coarse = cantilever(tmp_path, "5 mm", TOP, "coarse.step")
    fine = cantilever(tmp_path, "2.5 mm", TOP, "fine.step")
    assert coarse.ok and fine.ok
    # the same point, beam theory 300 MPa: both are within 3 %, the finer one is not farther away
    assert abs(value(fine, "probe_1_von_mises") - 300.0) <= abs(value(coarse, "probe_1_von_mises") - 300.0) + 1.0
    assert value(fine, "probe_1_von_mises") == pytest.approx(300.0, rel=0.03)


def test_probe_in_other_units_and_without_probe_adds_nothing(tmp_path):
    model = str(cad.write_step(cad.box(0, 0, 0, 100, 10, 10), tmp_path / "u.step"))
    r = T.static(model_path=model, element_size="5 mm", youngs_modulus="210000 MPa", poisson_ratio=0.3, supports=FREE_ROOT,
                 loads="force (0 N, 0 N, -1 kN) on x = 100 mm", probe=TOP, output_stress_unit="psi", output_length_unit="inch")
    assert r.ok, r.error
    assert r.values["probe_1_von_mises"].unit == "pound_force_per_square_inch"
    assert value(r, "probe_1_von_mises") == pytest.approx(300.0 * 145.0377, rel=0.05)
    plain = cantilever(tmp_path, "5 mm", "", "plain.step")
    assert plain.ok and "probes" not in plain.data and not [k for k in plain.values if k.startswith("probe_")]


@pytest.mark.parametrize("probe,param", [
    ("point(500 mm, 5 mm, 5 mm)", "/probe"),
    ("point(1 mm, 2 mm)", "probe"),
    ("x = 5 mm", "probe"),
    ("point(5 mm, 5 mm, 5 mm); " * 21, "probe"),
])
def test_a_bad_probe_is_refused_with_its_parameter(tmp_path, probe, param):
    r = cantilever(tmp_path, "5 mm", probe)
    assert not r.ok
    assert r.error.details["param"].lstrip("/") == param.lstrip("/")
