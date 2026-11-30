"""Natural convection from a horizontal plate and the combined natural convection + radiation balance of a hot wall.

Used by ``thermal_convection`` (``natural_horizontal_plate`` and ``solve_surface_temperature``).  Formulas (textbook closed forms)

horizontal plate, characteristic length L = A / P (area over perimeter), Ra = g beta dT L^3 rho^2 Pr / mu^2 (McAdams 1954)
* hot surface facing up (or cold surface facing down):  Nu = 0.54 Ra^(1/4)  for 1e4 < Ra < 1e7;  Nu = 0.15 Ra^(1/3)  for 1e7 < Ra < 1e11
* hot surface facing down (or cold surface facing up):  Nu = 0.27 Ra^(1/4)  for 1e5 < Ra < 1e10

surface energy balance, faces i of area A_i exchanging heat with air and surroundings at the ambient temperature Ta:
    P = sum_i A_i (h_conv,i(Ts) + h_rad,i) (Ts - Ta),   h_rad,i = e_i sigma (Ts^2 + Ta^2)(Ts + Ta)   (view factor 1 to the surroundings)
e_i is the face's own emissivity ('eps 0.9' at the end of its entry) or else the default emissivity of the call.
Ts is the root of the bracketed monotone function f(Ts) = sum_i A_i (...) (Ts - Ta) - P, found by bisection.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from eng_toolkit.domains.thermal._common import (
    GRAVITY,
    SIGMA,
    positive_quantity,
    split_list,
)
from eng_toolkit.units import UnitsError

UP_LAMINAR = (1e4, 1e7)  # hot face up: Nu = 0.54 Ra^(1/4)
UP_TURBULENT = (1e7, 1e11)  # hot face up: Nu = 0.15 Ra^(1/3)
DOWN = (1e5, 1e10)  # hot face down: Nu = 0.27 Ra^(1/4)
FACINGS = ("up", "down")
ORIENTATIONS = ("vertical", "up", "down")
MAX_FACES = 12
SURFACE_T_CAP_K = 3000.0  # a wall that would have to be hotter than this to shed the power is refused
RESIDUAL_TOLERANCE = 1e-6  # relative to the power


def rayleigh_number(d_t: float, length: float, beta: float, rho: float, mu: float, pr: float) -> float:
    return GRAVITY * beta * d_t * length**3 * rho * rho * pr / (mu * mu)


def horizontal_plate_nusselt(ra: float, hot_face_up: bool) -> tuple[float, str, str | None]:
    """McAdams horizontal plate: (Nu, regime text, warning if Ra is outside the range of the branch used)."""
    if hot_face_up:
        if ra <= UP_LAMINAR[1]:
            nu, lo, hi, text = 0.54 * ra**0.25, *UP_LAMINAR, "hot surface facing up: Nu = 0.54 Ra^(1/4), 1e4 < Ra < 1e7"
        else:
            nu, lo, hi, text = 0.15 * ra ** (1.0 / 3.0), *UP_TURBULENT, "hot surface facing up: Nu = 0.15 Ra^(1/3), 1e7 < Ra < 1e11"
    else:
        nu, lo, hi, text = 0.27 * ra**0.25, *DOWN, "hot surface facing down: Nu = 0.27 Ra^(1/4), 1e5 < Ra < 1e10"
    warning = None
    if not lo <= ra <= hi:
        warning = f"Ra = {ra:.3g} is outside {lo:g} .. {hi:g}, the range of the McAdams horizontal-plate correlation used here ({text}); treat the result as an extrapolation"
    return nu, text, warning


def rectangle_characteristic_length(a: float, b: float) -> float:
    """L = A / P of a rectangle a x b."""
    return a * b / (2.0 * (a + b))


@dataclass
class Fluid:
    conductivity: float
    density: float
    viscosity: float
    prandtl: float
    beta: float | None  # None = ideal gas, 1 / T_film


@dataclass
class Face:
    orientation: str  # vertical | up | down  (up / down: the hot side faces up / down)
    area: float
    length: float  # vertical: height; horizontal: A / P
    emissivity: float | None = None  # this face's own value; None = the default of the call


_SPLIT_X = re.compile(r"\s+[x×]\s+|\s*\*\s*", re.IGNORECASE)
_FACE_EMISSIVITY = re.compile(r"^(?:eps|emissivity)\s*[:=]?\s*(\S+)$", re.IGNORECASE)


def _face_emissivity(parts: list[str], item: str) -> tuple[list[str], float | None]:
    """Split an optional trailing 'eps 0.9' off the entry's parts."""
    match = _FACE_EMISSIVITY.match(parts[-1]) if len(parts) > 1 else None
    if not match:
        return parts, None
    try:
        value = float(match.group(1))
    except ValueError:
        value = float("nan")
    if not 0.0 < value <= 1.0:
        raise UnitsError("input.invalid", f"a face emissivity must be a number with 0 < e <= 1, got {parts[-1]!r} in {item!r}", {"param": "faces", "received": item})
    return parts[:-1], value


def parse_faces(raw: Any) -> list[Face]:
    """``'vertical, 60 mm, 0.0456 m^2; up, 220 mm x 160 mm'``: orientation, then height and area (vertical) or the two sides (horizontal)."""
    items = split_list(raw, name="faces")
    if not items:
        raise UnitsError("input.missing", "'faces' lists the faces that lose heat, e.g. 'vertical, 60 mm, 0.0456 m^2; up, 220 mm x 160 mm'", {"param": "faces"})
    if len(items) > MAX_FACES:
        raise UnitsError("input.invalid", f"'faces' lists {len(items)} faces; at most {MAX_FACES}", {"param": "faces", "received": len(items)})
    faces: list[Face] = []
    for item in items:
        if not isinstance(item, str):
            raise UnitsError("input.invalid", f"each entry of 'faces' must be text like 'vertical, 60 mm, 0.0456 m^2', got {item!r}", {"param": "faces", "received": repr(item)})
        parts = [p.strip() for p in item.split(",")]
        parts, face_eps = _face_emissivity(parts, item)
        kind = parts[0].lower().replace(" ", "_").replace("-", "_")
        if kind not in ORIENTATIONS:
            raise UnitsError("input.invalid", f"face orientation must be one of {list(ORIENTATIONS)}, got {parts[0]!r}", {"param": "faces", "received": item, "allowed": list(ORIENTATIONS)})
        if kind == "vertical":
            if len(parts) != 3:
                raise UnitsError("input.invalid", f"a vertical face is 'vertical, <height>, <area>', got {item!r}", {"param": "faces", "received": item})
            height = positive_quantity(parts[1], name="faces", dimension="length", unit="m", lo=1e-4, hi=100.0)
            area = positive_quantity(parts[2], name="faces", dimension="area", unit="m**2", lo=1e-8, hi=1e4)
            faces.append(Face("vertical", area, height, face_eps))
        else:
            sides = _SPLIT_X.split(parts[1]) if len(parts) == 2 else []
            if len(parts) != 2 or len(sides) != 2:
                raise UnitsError("input.invalid", f"a horizontal face is '{kind}, <length> x <width>' (the hot side faces {kind}), got {item!r}", {"param": "faces", "received": item})
            a = positive_quantity(sides[0], name="faces", dimension="length", unit="m", lo=1e-4, hi=100.0)
            b = positive_quantity(sides[1], name="faces", dimension="length", unit="m", lo=1e-4, hi=100.0)
            faces.append(Face(kind, a * b, rectangle_characteristic_length(a, b), face_eps))
    return faces


def face_convection(face: Face, ts: float, ta: float, fluid: Fluid, churchill_chu) -> dict[str, Any]:
    """h, Nu, Ra and the regime of one face at the wall temperature ``ts`` (ts > ta)."""
    d_t = ts - ta
    beta = fluid.beta if fluid.beta is not None else 1.0 / (0.5 * (ts + ta))
    ra = rayleigh_number(d_t, face.length, beta, fluid.density, fluid.viscosity, fluid.prandtl)
    if face.orientation == "vertical":
        nu, regime, warning = churchill_chu(ra, fluid.prandtl), "vertical plate: Churchill-Chu, all Ra", (
            f"Ra = {ra:.3g} is above 1e12, beyond the data behind the Churchill-Chu correlation" if ra > 1e12 else None
        )
    else:
        nu, regime, warning = horizontal_plate_nusselt(ra, face.orientation == "up")
    return {"h": nu * fluid.conductivity / face.length, "nusselt": nu, "rayleigh": ra, "regime": regime, "warning": warning}


def radiation_coefficient(emissivity: float, ts: float, ta: float) -> float:
    """Linearised radiation coefficient to surroundings at ``ta`` (view factor 1): e sigma (Ts^2 + Ta^2)(Ts + Ta)."""
    return emissivity * SIGMA * (ts * ts + ta * ta) * (ts + ta)


def solve_surface_balance(power: float, faces: list[Face], ta: float, fluid: Fluid, emissivity: float | None, churchill_chu) -> dict[str, Any]:
    """Wall temperature at which convection plus radiation from ``faces`` carries ``power`` (W) to air and surroundings at ``ta`` (K)."""

    def heat(ts: float) -> tuple[float, float, list[dict[str, Any]]]:
        q_conv = q_rad = 0.0
        rows = []
        for f in faces:
            c = face_convection(f, ts, ta, fluid, churchill_chu)
            e = f.emissivity if f.emissivity is not None else emissivity
            h_rad = radiation_coefficient(e, ts, ta)
            qc, qr = f.area * c["h"] * (ts - ta), f.area * h_rad * (ts - ta)
            q_conv += qc
            q_rad += qr
            rows.append({**c, "orientation": f.orientation, "area": f.area, "length": f.length, "emissivity": e,
                         "h_radiation": h_rad, "heat_convection": qc, "heat_radiation": qr})
        return q_conv, q_rad, rows

    def balance(ts: float) -> float:
        q_conv, q_rad, _ = heat(ts)
        return q_conv + q_rad - power

    lo = ta + 1e-6  # the balance is negative here: almost no temperature difference, almost no heat
    hi = ta + 10.0
    while balance(hi) < 0.0:
        lo = hi
        hi = ta + 2.0 * (hi - ta)
        if hi > SURFACE_T_CAP_K:
            raise UnitsError(
                "input.out_of_range",
                f"the faces cannot shed {power:g} W below {SURFACE_T_CAP_K:g} K: the power is too large for this surface area",
                {"param": "power", "received": power, "max_surface_temperature_K": SURFACE_T_CAP_K},
            )
    bracket = (lo, hi)
    iterations = 0
    while hi - lo > 1e-9 and iterations < 200:
        mid = 0.5 * (lo + hi)
        if balance(mid) < 0.0:
            lo = mid
        else:
            hi = mid
        iterations += 1
    ts = 0.5 * (lo + hi)
    residual = balance(ts)
    if not math.isfinite(residual) or abs(residual) > RESIDUAL_TOLERANCE * power:
        raise UnitsError(
            "numerical.no_convergence",
            f"the wall-temperature balance did not converge: residual {residual:.3g} W after {iterations} bisections",
            {"param": "power", "residual_W": residual, "iterations": iterations},
        )
    q_conv, q_rad, rows = heat(ts)
    return {
        "surface_temperature": ts, "heat_convection": q_conv, "heat_radiation": q_rad, "residual": residual, "iterations": iterations,
        "bracket": bracket, "faces": rows, "h_radiation": q_rad / (sum(f.area for f in faces) * (ts - ta)),
    }
