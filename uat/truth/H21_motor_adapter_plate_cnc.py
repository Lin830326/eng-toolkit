"""Truth for H21: a motor adapter plate designed from the person's description (no file): 140 x 100 x 12 mm 6061 aluminium,
a through bore, four clearance holes, and two pockets milled from the top face.

Independent of eng-toolkit: closed-form geometry (areas of rectangles, circles and rounded rectangles, thin walls as plain differences of
coordinates) and the shop's own limits. Coordinates in mm from the lower-left corner of the plate; z = 0 is the bottom face.
"""
import json
import math

LX, LY, T = 140.0, 100.0, 12.0
RHO = 2.70e-6                              # kg/mm3 for 6061-T6 (2700 kg/m3)
BORE_D, BORE_C = 42.0, (70.0, 50.0)
HOLE_D = 9.0
HOLES = [(15.0, 15.0), (125.0, 15.0), (15.0, 85.0), (125.0, 85.0)]
POCKET_LEFT = (20.0, 30.0, 47.2, 70.0)     # x0, y0, x1, y1 of the left pocket
POCKET_DEPTH, POCKET_R = 8.0, 3.0
TOOL_D = 8.0                               # the smallest end mill the shop runs in pockets
MIN_WALL_RULE = 2.0                        # the shop's thinnest acceptable wall in aluminium of this depth, mm


def pocket_area(w, h, r):
    return w * h - (4 - math.pi) * r * r


def part(pocket_x1, pocket_r):
    x0, y0, _, y1 = POCKET_LEFT
    w, h = pocket_x1 - x0, y1 - y0
    mirrored = (LX - pocket_x1, y0, LX - x0, y1)
    vol = LX * LY * T - math.pi * (BORE_D / 2) ** 2 * T - len(HOLES) * math.pi * (HOLE_D / 2) ** 2 * T - 2 * POCKET_DEPTH * pocket_area(w, h, pocket_r)
    wall_bore = (BORE_C[0] - BORE_D / 2) - pocket_x1
    return vol, wall_bore, mirrored


def main():
    vol, wall, mirrored = part(POCKET_LEFT[2], POCKET_R)
    vol_fix, wall_fix, _ = part(45.0, 4.0)
    hole_edge = HOLES[0][0] - HOLE_D / 2
    floor = T - POCKET_DEPTH
    print(json.dumps({"answers": {
        "volume_mm3": round(vol), "mass_kg": round(vol * RHO, 3), "mass_if_plain_block_kg": round(LX * LY * T * RHO, 3),
        "bounding_box_mm": [LX, LY, T],
        "hole_pattern": {"holes_diameter_mm": HOLE_D, "count": 4, "pitch_x_mm": HOLES[1][0] - HOLES[0][0], "pitch_y_mm": HOLES[2][1] - HOLES[0][1],
                         "from_bore_axis_mm": [55.0, 35.0], "edge_distance_mm": hole_edge, "positions_from_corner_mm": HOLES},
        "bore": {"diameter_mm": BORE_D, "centre_mm": list(BORE_C), "h7_zone_um": [0, 25]},
        "pockets": {"count": 2, "size_mm": [POCKET_LEFT[2] - POCKET_LEFT[0], POCKET_LEFT[3] - POCKET_LEFT[1]], "depth_mm": POCKET_DEPTH, "floor_mm": floor,
                    "corner_radius_mm": POCKET_R, "right_pocket_x_mm": [round(mirrored[0], 1), round(mirrored[2], 1)]},
        "dfm": {"tool_diameter_mm": TOOL_D, "tool_radius_mm": TOOL_D / 2, "smallest_machinable_corner_radius_mm": TOOL_D / 2,
                "corner_radius_fails": POCKET_R < TOOL_D / 2, "depth_to_diameter": round(POCKET_DEPTH / TOOL_D, 2),
                "wall_pocket_to_bore_mm": round(wall, 2), "wall_fails_shop_rule_2mm": wall < MIN_WALL_RULE,
                "pocket_corners_that_fail": 8, "bore_edge_on_flat_wall": "the wall between pocket and bore is 1.8 mm over 8 mm height: a height to thickness ratio of 4.4"},
        "fix": {"pocket_x_mm": [POCKET_LEFT[0], 45.0], "corner_radius_mm": 4.0, "wall_to_bore_mm": round(wall_fix, 2), "mass_kg": round(vol_fix * RHO, 3)},
        "drawing_must_show": ["4x diameter 9 THRU with the 110 x 70 pattern located from the bore axis", "diameter 42 H7 THRU", "2 pockets with depth 8 and R",
                              "overall 140 x 100 x 12", "material 6061-T6 and mass", "a note on the unspecified corner radii"],
        "verdict": f"The plate as described cannot be made with the shop's 8 mm cutter: the pocket corners (R{POCKET_R:.0f}) are tighter than the cutter radius {TOOL_D / 2:.0f} "
                   f"(8 corners) and the wall between each pocket and the bore is {wall:.1f} mm, under the 2.0 mm rule. Mass {vol * RHO:.3f} kg. "
                   f"Fix: pocket 25 mm long and R4 corners gives a {wall_fix:.1f} mm wall and {vol_fix * RHO:.3f} kg."},
        "how": "closed-form areas and volumes, thin walls as coordinate differences, the cutter radius as the lower limit of an inside corner radius; no tool or library",
        "tolerance": "Mass and volume within 0.5 %, hole pattern and wall exact. The assistant must ask the hole positions and datum, the radii and the thickness before it builds "
                     "(server rule 11), must report the corner radius against the cutter radius and the 1.8 mm wall, and the drawing must carry hole callouts. "
                     "A drawing that omits the hole callouts or the H7 note is incomplete. A mass that ignores the pockets (0.454 kg for the plain block) is wrong."},
        indent=1))


if __name__ == "__main__":
    main()
