"""Round 4: the angle (L) shape of structures_section against hand composites and a grid integration.

Sharp corners: two rectangles, parallel-axis theorem, principal values from the Mohr circle of (Ix, Iy, Ixy).  Rounded corners: a point-in-region
grid sum (a different method from the tool's Green-theorem polygon), with the fillet regions defined analytically.
"""

import math

import numpy as np
import pytest

from eng_toolkit.domains.structures.section import section
from tests.structures_testing import call, close, ok, quantity


def composite(b, h, t):
    """Area, centroid (x, y), Ix, Iy, Ixy about the centroid and principal I1, I2 of a sharp L (heel at the origin), in mm units."""
    parts = [(b, t, b/2, t/2), (t, h-t, t/2, t+(h-t)/2)]          # width, height, centre x, centre y
    area = sum(w*d for w, d, *_ in parts)
    cx = sum(w*d*x for w, d, x, _ in parts)/area
    cy = sum(w*d*y for w, d, _, y in parts)/area
    ix = sum(w*d**3/12+w*d*(y-cy)**2 for w, d, _, y in parts)
    iy = sum(d*w**3/12+w*d*(x-cx)**2 for w, d, x, _ in parts)
    ixy = sum(w*d*(x-cx)*(y-cy) for w, d, x, y in parts)
    mean, radius = (ix+iy)/2, math.hypot((ix-iy)/2, ixy)
    return area, cx, cy, ix, iy, ixy, mean+radius, mean-radius


def test_equal_angle_sharp_matches_the_hand_composite():
    # L 50 x 50 x 5: A = 475 mm^2; centroid 14.342 mm from both outer faces; Ix = Iy; I2 = Ix - |Ixy|
    area, cx, cy, ix, iy, ixy, i1, i2 = composite(50, 50, 5)
    assert area == 475 and cx == pytest.approx(14.3421, abs=1e-4) and cx == pytest.approx(cy)
    r = ok(section, shape="angle", width="50 mm", height="50 mm", thickness="5 mm")
    close(quantity(r.values["area"], "mm^2"), area, rel=1e-12)
    close(quantity(r.values["centroid_x"], "mm"), cx, rel=1e-12)
    close(quantity(r.values["centroid_y"], "mm"), cy, rel=1e-12)
    close(quantity(r.values["Ix"], "mm^4"), ix, rel=1e-10)
    close(quantity(r.values["Iy"], "mm^4"), iy, rel=1e-10)
    close(quantity(r.values["Ixy"], "mm^4"), ixy, rel=1e-9)
    close(quantity(r.values["principal_I1"], "mm^4"), i1, rel=1e-10)
    close(quantity(r.values["principal_I2"], "mm^4"), i2, rel=1e-10)
    assert i2 == pytest.approx(ix-abs(ixy))
    # weak axis of an equal angle is 45 degrees to the legs and its radius of gyration is about 0.2 of the leg length
    assert math.sqrt(i2/area) == pytest.approx(9.8, abs=0.1)


def test_unequal_angle_sharp_matches_the_hand_composite_and_the_axis_angle():
    area, cx, cy, ix, iy, ixy, i1, i2 = composite(100, 65, 9)
    r = ok(section, shape="angle", width="100 mm", height="65 mm", thickness="9 mm")
    close(quantity(r.values["area"], "mm^2"), area, rel=1e-12)
    close(quantity(r.values["principal_I1"], "mm^4"), i1, rel=1e-10)
    close(quantity(r.values["principal_I2"], "mm^4"), i2, rel=1e-10)
    # tan(2 theta) = -2 Ixy / (Ix - Iy)
    theta = 0.5*math.atan2(-2*ixy, ix-iy)
    close(quantity(r.values["principal_angle"], "rad"), theta, rel=1e-9)


def grid_properties(b, h, t, root, toe, step=0.05):
    xs = np.arange(0, b, step)+step/2
    ys = np.arange(0, h, step)+step/2
    x, y = np.meshgrid(xs, ys)
    inside = (x < b) & (y < h) & ((x < t) | (y < t))
    # root fillet: the square r x r above the inner corner minus the quarter disc centred at (t+r, t+r)
    inside |= (x >= t) & (y >= t) & (x < t+root) & (y < t+root) & ((x-t-root)**2+(y-t-root)**2 >= root**2)
    # toe fillets: remove the corner outside the quarter disc centred at (b-toe, t-toe) and at (t-toe, h-toe)
    inside &= ~((x > b-toe) & (y > t-toe) & (y < t) & ((x-b+toe)**2+(y-t+toe)**2 > toe**2))
    inside &= ~((y > h-toe) & (x > t-toe) & (x < t) & ((x-t+toe)**2+(y-h+toe)**2 > toe**2))
    cell = step*step
    area = inside.sum()*cell
    cx, cy = (x*inside).sum()*cell/area, (y*inside).sum()*cell/area
    ix = (((y-cy)**2)*inside).sum()*cell
    iy = (((x-cx)**2)*inside).sum()*cell
    ixy = (((x-cx)*(y-cy))*inside).sum()*cell
    mean, radius = (ix+iy)/2, math.hypot((ix-iy)/2, ixy)
    return area, cx, cy, ix, iy, mean+radius, mean-radius


@pytest.mark.parametrize("b,h,t,root,toe", [(50, 50, 5, 7, 3.5), (100, 50, 8, 10, 5), (65, 65, 6, 6, 0), (80, 60, 10, 0, 5)])
def test_rounded_angle_matches_a_grid_integration(b, h, t, root, toe):
    area, cx, cy, ix, iy, i1, i2 = grid_properties(b, h, t, root, toe)
    r = ok(section, shape="angle", width=f"{b} mm", height=f"{h} mm", thickness=f"{t} mm", root_radius=f"{root} mm", toe_radius=f"{toe} mm")
    close(quantity(r.values["area"], "mm^2"), area, rel=2e-4)
    close(quantity(r.values["centroid_x"], "mm"), cx, rel=1e-3)
    close(quantity(r.values["centroid_y"], "mm"), cy, rel=1e-3)
    close(quantity(r.values["Ix"], "mm^4"), ix, rel=2e-3)
    close(quantity(r.values["Iy"], "mm^4"), iy, rel=2e-3)
    close(quantity(r.values["principal_I1"], "mm^4"), i1, rel=2e-3)
    close(quantity(r.values["principal_I2"], "mm^4"), i2, rel=3e-3)
    # exact fillet areas: root adds (1 - pi/4) r^2, each of the two toes removes (1 - pi/4) r2^2
    sharp = composite(b, h, t)[0]
    exact = sharp+(1-math.pi/4)*(root**2-2*toe**2)
    close(quantity(r.values["area"], "mm^2"), exact, rel=1e-3)


def test_rounding_the_corners_changes_the_section_values_by_a_few_percent():
    sharp = ok(section, shape="angle", width="50 mm", height="50 mm", thickness="5 mm")
    rolled = ok(section, shape="angle", width="50 mm", height="50 mm", thickness="5 mm", root_radius="7 mm", toe_radius="3.5 mm")
    assert 1.00 < quantity(rolled.values["area"])/quantity(sharp.values["area"]) < 1.03
    # root fillets add material near the heel, toe radii remove it at the leg ends: Ix and I2 change by under 5 %
    for name in ("Ix", "principal_I2"):
        assert 0.95 < quantity(rolled.values[name])/quantity(sharp.values[name]) < 1.05, name


def test_angle_torsion_constant_and_refusals():
    r = ok(section, shape="angle", width="50 mm", height="50 mm", thickness="5 mm")
    close(quantity(r.values["torsion_constant"], "mm^4"), (50+50-5)*5**3/3, rel=1e-12)
    for kwargs, pointer in [
        (dict(width="50 mm", height="50 mm", thickness="50 mm"), "/thickness"),
        (dict(width="50 mm", height="50 mm", thickness="5 mm", toe_radius="6 mm"), "/toe_radius"),
        (dict(width="50 mm", height="50 mm", thickness="5 mm", root_radius="43 mm", toe_radius="3 mm"), "/root_radius"),
        (dict(width="50 mm", height="50 mm"), "/thickness"),
    ]:
        refused = call(section, shape="angle", **kwargs)
        assert not refused.ok and refused.error.details["param"] == pointer, (kwargs, refused.error)
    other = call(section, shape="rectangle", width="50 mm", height="50 mm", root_radius="5 mm")
    assert not other.ok and other.error.details["param"] == "/root_radius"
