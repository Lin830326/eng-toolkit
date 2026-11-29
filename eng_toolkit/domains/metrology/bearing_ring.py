"""Rolling-bearing ring tolerances against a shaft or housing class, with thermal loosening (pure Python, no MCP).

A bearing ring is not an ISO 286 H hole or h shaft: its mean diameter deviation is ``0 / -x`` below the nominal size (ISO 492).
The seat limits are therefore the ISO 286 zone of the mating part against the ring zone, not the table pair ``H7/k5``.

Ring tolerance data
-------------------
ISO 492 radial bearings, tolerance classes Normal (P0) and 6 (P6): the upper deviation of the mean diameter in a single plane is 0 for
bore and outside diameter, the lower deviation (negative, micrometres) is the table below. Only the diameter ranges below are
tabulated, because only those rows were checked against two independent sources (values recalled from catalogue tables and a bearing
maker's published table, the JTEKT bearing-knowledge page). ISO 492 is the authority and the maker's catalogue the practical source: for any other
size, class or ring, the caller supplies ``ring_deviation_upper`` and ``ring_deviation_lower``.

Sizes are lower-exclusive and upper-inclusive (a 30 mm bore belongs to 18-30).
"""

from __future__ import annotations

from dataclasses import dataclass

from eng_toolkit.domains.metrology import iso286
from eng_toolkit.units import UnitsError

STEEL_ALPHA_PER_K = 12e-6  # typical bearing steel, 1/K; the caller can override it

# (over, up to, lower deviation in micrometres) for the mean diameter deviation, upper deviation 0.
INNER_BORE_UM = {
    "P0": ((18, 30, -10.0), (30, 50, -12.0), (50, 80, -15.0), (80, 120, -20.0), (120, 150, -25.0), (150, 180, -25.0)),
    "P6": ((18, 30, -8.0), (30, 50, -10.0), (50, 80, -12.0), (80, 120, -15.0), (120, 150, -18.0), (150, 180, -18.0)),
}
OUTER_DIAMETER_UM = {
    "P0": ((18, 30, -9.0), (30, 50, -11.0), (50, 80, -13.0), (80, 120, -15.0), (120, 150, -18.0), (150, 180, -25.0)),
    "P6": ((18, 30, -8.0), (30, 50, -9.0), (50, 80, -11.0), (80, 120, -13.0), (120, 150, -15.0), (150, 180, -18.0)),
}
CLASS_ALIASES = {"p0": "P0", "normal": "P0", "0": "P0", "p6": "P6", "6": "P6"}
SOURCE_NOTE = (
    "ISO 492 radial bearings, mean diameter deviation in a single plane, class {cls}; rows from memory and cross-checked against one "
    "bearing maker's published table: verify against the catalogue of the actual bearing before a drawing is released"
)


@dataclass(frozen=True)
class RingZone:
    upper_um: float
    lower_um: float
    source: str


def ring_class(name: str) -> str:
    cls = CLASS_ALIASES.get(str(name).strip().lower())
    if cls is None:
        raise UnitsError(
            "input.invalid",
            f"ring_class must be 'P0' (normal) or 'P6', got {name!r}; for another class give ring_deviation_upper and ring_deviation_lower",
            {"param": "/ring_class", "received": str(name)},
        )
    return cls


def table_zone(ring: str, size_mm: float, cls: str) -> RingZone:
    rows = (INNER_BORE_UM if ring == "inner" else OUTER_DIAMETER_UM)[cls]
    for over, upto, lower in rows:
        if over < size_mm <= upto:
            return RingZone(0.0, lower, SOURCE_NOTE.format(cls=cls) + f"; {'bore' if ring == 'inner' else 'outside diameter'} range {over}-{upto} mm")
    raise UnitsError(
        "input.out_of_range",
        f"no checked ISO 492 row for a {size_mm:g} mm ring {'bore' if ring == 'inner' else 'outside diameter'} in class {cls} "
        f"(tabulated: {rows[0][0]} to {rows[-1][1]} mm): give ring_deviation_upper and ring_deviation_lower from the bearing catalogue",
        {"param": "/nominal", "received_mm": size_mm, "supported_range_mm": [rows[0][0], rows[-1][1]]},
    )


def seat_limits(ring: str, size_mm: float, mating: str, ring_zone: RingZone) -> dict:
    """Room-temperature limits (micrometres): clearance = hole - shaft, negative = interference."""
    if ring == "outer":
        hole = iso286.zone_deviations_um(size_mm, mating)  # housing bore
        lo = hole.lower_um - ring_zone.upper_um
        hi = hole.upper_um - ring_zone.lower_um
        mate = hole
    else:
        shaft = iso286.zone_deviations_um(size_mm, mating)  # shaft seat
        lo = ring_zone.lower_um - shaft.upper_um
        hi = ring_zone.upper_um - shaft.lower_um
        mate = shaft
    return {"mating_zone": mate, "min_clearance_um": round(lo, 4), "max_clearance_um": round(hi, 4)}


def fit_type(lo_um: float, hi_um: float) -> str:
    if lo_um >= 0:
        return "clearance"
    if hi_um <= 0:
        return "interference"
    return "transition"


def thermal_change_um(size_mm: float, mating_alpha: float, ring_alpha: float, delta_t_k: float, ring: str) -> float:
    """Change of the seat clearance (micrometres) when both parts warm by ``delta_t_k``: positive = looser.

    Outer ring: (alpha_housing - alpha_ring) D dT. Inner ring: (alpha_ring - alpha_shaft) d dT.
    """
    diff = (mating_alpha - ring_alpha) if ring == "outer" else (ring_alpha - mating_alpha)
    return diff * size_mm * delta_t_k * 1000.0
