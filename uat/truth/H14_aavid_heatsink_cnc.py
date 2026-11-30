"""Truth for H14: KiCad's AAVID extruded heatsink STEP (34.9 x 12.7 mm profile, 50.8 mm long, with two separate push-pin solids) for CNC milling
in 7075 aluminium, 3 mm DIAMETER end mill (radius 1.5 mm), minimum wall 1.2 mm.

Independent of eng-toolkit: raw OpenCASCADE (OCP) calls on the STEP file. Volume and bounding box per solid (BRepGProp, Bnd_Box), round holes by their
cylindrical faces, internal corners for each candidate spindle axis by a concavity test of my own (a straight edge parallel to the axis between two planar
faces whose normals show a concave dihedral, plus concave cylindrical faces whose axis is parallel to the spindle and whose radius is below the tool radius),
the thinnest wall by rays shot from the planar faces into the material, and the narrowest gap by rays shot out of the planar faces into the air.
"""
import json
import math
import os
from pathlib import Path

import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Line, GeomAbs_Plane
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.collections import IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as EdgeToFaces
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

KICAD = Path(os.environ.get("KICAD_ROOT", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0"))
PART = str(KICAD / "share" / "kicad" / "3dmodels" / "Heatsink.3dshapes" / "Heatsink_AAVID_Extruded_531202B02500G_34.9x12.7mm_H50.8mm.step")
RHO = 2810.0          # kg/m3, 7075 aluminium
TOOL_RADIUS = 1.5     # mm: a 3 mm DIAMETER end mill
MIN_WALL = 1.2        # mm
ANGLE_MIN = 5.0       # degrees between the normals below which a concave edge counts as tangent, not a corner


def load(path):
    reader = STEPControl_Reader()
    reader.ReadFile(path)
    reader.TransferRoots()
    return reader.OneShape()


def plane_normal(face):
    n = BRepAdaptor_Surface(face).Plane().Axis().Direction()
    sign = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
    return np.array([sign * n.X(), sign * n.Y(), sign * n.Z()])


def surface_normal(face, point):
    surf = BRepAdaptor_Surface(face)
    if surf.GetType() == GeomAbs_Plane:
        return plane_normal(face)
    cyl = surf.Cylinder()
    a, o = cyl.Axis().Direction(), cyl.Location()
    axis, origin = np.array([a.X(), a.Y(), a.Z()]), np.array([o.X(), o.Y(), o.Z()])
    radial = point - origin
    radial = radial - np.dot(radial, axis) * axis
    radial /= np.linalg.norm(radial)
    return -radial if face.Orientation() == TopAbs_REVERSED else radial


def face_centre(face):
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face, props)
    c = props.CentreOfMass()
    return np.array([c.X(), c.Y(), c.Z()])


def solids_of(shape):
    out = []
    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        sol = ex.Current()
        g = GProp_GProps()
        BRepGProp.VolumeProperties_s(sol, g)
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(sol, b, False, False)
        lo, hi = b.CornerMin(), b.CornerMax()
        out.append({"shape": sol, "volume_mm3": g.Mass(), "bbox": [lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()]})
        ex.Next()
    return out


def main():
    full = load(PART)
    solids = solids_of(full)
    body = max(solids, key=lambda s: s["volume_mm3"])
    pins = [s for s in solids if s is not body]
    b = body["bbox"]
    body_size = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
    whole = Bnd_Box()
    BRepBndLib.AddOptimal_s(full, whole, False, False)
    lo, hi = whole.CornerMin(), whole.CornerMax()
    whole_size = [hi.X() - lo.X(), hi.Y() - lo.Y(), hi.Z() - lo.Z()]

    shape = body["shape"]            # everything below (faces, edges, rays) is about the heatsink body only: the pins are separate parts
    faces, holes = [], []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = TopoDS.Face(explorer.Current())
        faces.append(face)
        surf = BRepAdaptor_Surface(face)
        if surf.GetType() == GeomAbs_Cylinder:
            cyl = surf.Cylinder()
            a = cyl.Axis().Direction()
            axis = np.array([a.X(), a.Y(), a.Z()])
            holes.append({"radius_mm": round(cyl.Radius(), 3), "axis": "xyz"[int(np.argmax(np.abs(axis)))] if np.max(np.abs(axis)) > 0.999 else "oblique",
                          "concave": bool(face.Orientation() == TopAbs_REVERSED)})
        explorer.Next()

    # internal corners by the spindle axis they are parallel to
    edge_to_faces = EdgeToFaces()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, edge_to_faces)
    sharp = {"x": 0, "y": 0, "z": 0}
    for i in range(1, edge_to_faces.Extent() + 1):
        edge = TopoDS.Edge(edge_to_faces.FindKey(i))
        fs = [TopoDS.Face(f) for f in edge_to_faces.FindFromIndex(i)]
        if len(fs) != 2:
            continue
        curve = BRepAdaptor_Curve(edge)
        if curve.GetType() != GeomAbs_Line:
            continue
        if any(BRepAdaptor_Surface(f).GetType() not in (GeomAbs_Plane, GeomAbs_Cylinder) for f in fs):
            continue
        d = curve.Line().Direction()
        t = np.array([d.X(), d.Y(), d.Z()])
        if np.max(np.abs(t)) < 0.999:
            continue
        axis = "xyz"[int(np.argmax(np.abs(t)))]
        pm = curve.Value(0.5 * (curve.FirstParameter() + curve.LastParameter()))
        pm = np.array([pm.X(), pm.Y(), pm.Z()])
        n1, n2 = surface_normal(fs[0], pm), surface_normal(fs[1], pm)
        sign = 1.0
        walker = TopExp_Explorer(fs[0], TopAbs_EDGE)
        while walker.More():
            if walker.Current().IsSame(edge):
                sign = -1.0 if walker.Current().Orientation() == TopAbs_REVERSED else 1.0
                break
            walker.Next()
        concave = float(np.dot(np.cross(n1, n2), sign * t)) < -1e-9
        angle = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(n1, n2))))))
        if concave and angle > ANGLE_MIN:
            sharp[axis] += 1
    fillets = {"x": 0, "y": 0, "z": 0}      # concave round faces (internal fillets) with the radius below the tool radius
    for h in holes:
        if h["axis"] in fillets and h["concave"] and h["radius_mm"] < TOOL_RADIUS:
            fillets[h["axis"]] += 1
    corner_problems = {ax: sharp[ax] + fillets[ax] for ax in "xyz"}

    # thinnest wall (rays into the material) and narrowest gap (rays out into the air) from the planar faces of the whole file
    inter = IntCurvesFace_ShapeIntersector()
    inter.Load(shape, 1e-6)
    wall, gap = [], []
    for face in faces:
        if BRepAdaptor_Surface(face).GetType() != GeomAbs_Plane:
            continue
        n = plane_normal(face)
        c = face_centre(face)
        for direction, bucket in ((-n, wall), (n, gap)):
            start = c + direction * 1e-3
            inter.Perform(gp_Lin(gp_Pnt(*start), gp_Dir(*direction)), 0.0, 100.0)
            ts = sorted(inter.WParameter(k) for k in range(1, inter.NbPnt() + 1) if inter.WParameter(k) > 1e-4)
            if ts:
                bucket.append(ts[0])

    holes_round = [h for h in holes if h["concave"] and h["radius_mm"] >= TOOL_RADIUS]
    vol_body = body["volume_mm3"]
    answers = {
        "solids_in_file": len(solids),
        "body": {"volume_mm3": round(vol_body, 1), "size_xyz_mm": [round(v, 2) for v in body_size], "mass_g_7075": round(vol_body * 1e-9 * RHO * 1e3, 2)},
        "two_small_solids": [{"volume_mm3": round(p["volume_mm3"], 1), "bbox_mm": [round(v, 2) for v in p["bbox"]]} for p in pins],
        "whole_file": {"volume_mm3": round(vol_body + sum(p["volume_mm3"] for p in pins), 1), "size_xyz_mm": [round(v, 2) for v in whole_size],
                       "mass_g_7075": round((vol_body + sum(p["volume_mm3"] for p in pins)) * 1e-9 * RHO * 1e3, 2)},
        "round_holes": [{"diameter_mm": round(2 * h["radius_mm"], 2), "axis": h["axis"]} for h in holes_round],
        "internal_corners_by_spindle_axis": {"sharp_edges": sharp, "internal_fillets_below_tool_radius": fillets, "problems": corner_problems},
        "smallest_wall_by_normal_rays_mm": round(min(wall), 2) if wall else None, "wall_rule_mm": MIN_WALL, "wall_below_rule": bool(wall and min(wall) < MIN_WALL),
        "narrowest_gap_by_normal_rays_mm": round(min(gap), 2) if gap else None,
        "interpretation": "The file holds the extruded heatsink body (34.92 x 12.70 x 50.80 mm) and two separate small push-pin solids that stick 3.96 mm out below the "
                          "base: the file's bounding box (54.76 mm in z) and volume include the pins, the CNC blank is the body only (50.8 mm long, mass 23.5 g in 7075). "
                          "The profile has deep narrow gaps between the fins, about 1.2 to 1.3 mm wide, narrower than a 3 mm DIAMETER end mill (a 1.5 mm radius): with the spindle along "
                          "the length (z, cutting the profile from the end) the tool cannot enter the fin gaps and every internal corner and fillet of the profile is a finding "
                          "(20 with a 1.5 mm radius tool); with the spindle along x there is no internal corner along the tool axis, and along y only 2. The fins are 0.74 to 0.97 mm "
                          "thick at the thinnest (two measuring methods), below the 1.2 mm wall rule whatever the axis. The three 3.18 mm round holes go through the 1.57 mm base plate along y. "
                          "The part is an extrusion: milling it from solid needs another process (wire EDM, slitting saw) or a different design.",
    }
    print(json.dumps({"answers": answers,
                      "how": "OCP on the STEP file: BRepGProp volume per solid, Bnd_Box, cylinder faces, a concavity test on straight edges between planar faces (grouped by edge direction) plus concave cylinder faces under the tool radius, rays for walls and gaps",
                      "tolerance": "Body volume 8354 mm3 and mass 23.5 g (body only; 23.8 g for the whole file) within 0.5 %; body size 34.92 x 12.70 x 50.80 mm within 0.05 mm (a 54.76 mm stock length that includes the pins is wrong for the body); the count of internal-corner problems along the stated spindle axis within +/-4 of the truth (z 20, y 2, x 0 at a 1.5 mm radius), and the verdict must depend on the axis; the thinnest wall is below the 1.2 mm rule in every axis (0.74 mm by the toolkit's sampling, 0.97 mm by my rays); the end-mill diameter/radius must be settled before the check (3 mm diameter = radius 1.5 mm). A drawing from the whole file shows the 54.76 mm overall length including the pins."},
                     indent=1))


if __name__ == "__main__":
    main()
